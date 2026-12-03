"""`brotrading polymarket setup` (IT-19, D-029) : identifiants L2 Polymarket, par le SDK officiel.

Avec la clé EVM du wallet (`brotrading wallet import --evm`) :
1. une seule confirmation (« oui »), avant tout appel : la création des identifiants L2
   (`POST /auth/api-key`, repli `GET /auth/derive-api-key`) est une écriture distante, signée ;
2. `SecureClient.create(private_key, wallet=…)` : Deposit Wallet par défaut (le SDK le trouve depuis le
   signataire), le signataire en `eoa`, le `--funder` donné en `proxy` ou `safe` ;
3. identifiants rangés dans le coffre, jamais affichés ; funder et type affichés avec l'extrait de
   config ; état des approbations de trading lu et affiché.

D-036 : si le SDK classe le signataire en **clé de session** (un `--funder` qui ne dérive pas de ce
signataire), la commande s'arrête sans rien ranger ni afficher d'extrait : BroTrading signe toujours en
propriétaire (`Owner`), et ses ordres seraient refusés. Une variable `BROTRADING_POLYMARKET_*` posée
masque le coffre : elle est nommée dans un avertissement (jamais sa valeur).

Ni déploiement du Deposit Wallet ni envoi d'approbations : le SDK les ferait par le relais sans gaz,
qui exige une clé Builder ; polymarket.com les fait à la première connexion du wallet et à l'activation
du trading. Un wallet non déployé arrête donc la commande avant que rien ne soit rangé.
"""

from __future__ import annotations

import sys
from collections.abc import Callable

from brotrading.secrets import (
    EVM_KEY,
    POLYMARKET_API_KEY,
    POLYMARKET_API_SECRET,
    POLYMARKET_PASSPHRASE,
    SecretStore,
    SecretStoreError,
)

CONFIRM = "oui"
WALLET_TYPES = {"DEPOSIT_WALLET": "deposit", "EOA": "eoa", "POLY_PROXY": "proxy", "GNOSIS_SAFE": "safe"}
WALLET_LABELS = {
    "deposit": "Deposit Wallet",
    "eoa": "le signataire lui-même (EOA)",
    "proxy": "portefeuille proxy Polymarket",
    "safe": "Safe Polymarket",
}
HINT = (
    "Connectez ce wallet sur polymarket.com et activez le trading (le Deposit Wallet s'y déploie et les "
    "approbations s'y donnent), puis relancez `brotrading polymarket setup`."
)


def _ask(prompt: str) -> str:
    print(prompt, end="", flush=True)
    line = sys.stdin.readline() if sys.stdin is not None else ""
    return line.strip()


def run_setup(
    signature_type: str,
    funder: str | None,
    out: Callable[[str], None],
    err: Callable[[str], None],
    ask: Callable[[str], str] = _ask,
) -> int:
    from brotrading.config import EVM_ADDRESS
    from brotrading.logs import mask, register_secret
    from brotrading.redact import mask_secrets
    from brotrading.wallet import WalletError, evm_address_from_key, normalize_evm_key

    def clean(text: object) -> str:
        return mask(mask_secrets(str(text)))

    if funder is not None and not EVM_ADDRESS.fullmatch(funder):
        err("erreur : --funder : adresse EVM attendue (0x + 40 hexadécimaux)")
        return 2
    if signature_type in ("proxy", "safe") and funder is None:
        err(
            f"erreur : --funder exigé en `--signature-type {signature_type}` : l'adresse du portefeuille "
            "Polymarket (profil sur polymarket.com)"
        )
        return 2
    try:
        store = SecretStore()
        secret = store.get(EVM_KEY)
    except SecretStoreError as exc:
        err(f"erreur : {exc}")
        return 1
    if secret is None:
        err("erreur : clé privée EVM absente : lancez d'abord `brotrading wallet import --evm`")
        return 2
    try:
        private_key = "0x" + normalize_evm_key(secret.get_secret_value())
        signer = evm_address_from_key(private_key)
    except WalletError as exc:
        err(f"erreur : {exc}")
        return 2
    for value in (secret.get_secret_value(), private_key, private_key[2:]):
        register_secret(value)
    if signature_type == "eoa":
        if funder is not None and funder.lower() != signer.lower():
            err(f"erreur : en `--signature-type eoa`, le funder est le signataire ({signer})")
            return 2
        wallet: str | None = signer
    else:
        wallet = funder  # None en deposit : le SDK prend le Deposit Wallet du signataire

    out(f"Polymarket : signataire {signer}, type {signature_type}.")
    out(
        "Cette commande crée (ou retrouve) vos identifiants d'API L2 chez Polymarket : une écriture "
        "signée par votre clé sur clob.polymarket.com."
    )
    out("Rien d'autre n'est envoyé : ni déploiement de wallet, ni approbation.")
    try:
        answer = ask(f"Tapez {CONFIRM} pour continuer : ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    out("")
    if answer.strip().lower() != CONFIRM:
        err("abandon : rien n'a été envoyé ni rangé.")
        return 1

    from polymarket import (
        PolymarketError,
        RequestRejectedError,
        SecureClient,
        TransportError,
        UserInputError,
    )

    try:
        client = SecureClient.create(private_key=private_key, wallet=wallet)
    except RequestRejectedError as exc:
        why = " (accès restreint, par exemple dans votre région)" if exc.status == 403 else ""
        err(f"erreur : Polymarket refuse les identifiants (HTTP {exc.status}){why} : {clean(exc)}")
        err("Rien n'a été rangé.")
        return 1
    except UserInputError as exc:
        text = str(exc)
        if "Gasless" in text or "does not exist" in text:
            err(
                "erreur : le portefeuille Polymarket de ce signataire n'est pas encore déployé (le SDK le "
                "déploierait par le relais sans gaz, ce que BroTrading ne fait pas)."
            )
        else:
            err(f"erreur : wallet Polymarket pas prêt : {clean(exc)}")
        err(HINT)
        err("Rien n'a été déployé ni rangé.")
        return 1
    except TransportError as exc:
        err(f"erreur : Polymarket injoignable ({type(exc).__name__}) : {clean(exc)}")
        return 1
    except PolymarketError as exc:
        err(f"erreur : Polymarket : {type(exc).__name__} : {clean(exc)}")
        return 1
    try:
        if _signer_type(client) == "SESSION_KEY":
            err(
                "erreur : le SDK classe ce signataire en clé de session du portefeuille "
                f"{client.wallet} : ce funder ne dérive pas de la clé importée. BroTrading signe en "
                "propriétaire, et ses ordres seraient refusés."
            )
            err(
                "Vérifiez --funder (adresse du profil polymarket.com de ce wallet) ou importez la clé du "
                "propriétaire (`brotrading wallet import --evm`). Rien n'a été rangé."
            )
            return 1
        return _store_and_report(client, store, signature_type, out, err, clean)
    finally:
        client.close()


def _signer_type(client) -> str | None:  # noqa: ANN001
    """Type de signataire vu par le SDK (« OWNER » ou « SESSION_KEY ») ; le SDK 0.20.0 ne l'expose que
    dans son contexte."""
    value = getattr(client, "signer_type", None)
    if value is None:
        value = getattr(getattr(client, "_ctx", None), "signer_type", None)
    return str(value) if value is not None else None


def _store_and_report(client, store, requested, out, err, clean) -> int:  # noqa: ANN001
    credentials = client.credentials
    values = {
        POLYMARKET_API_KEY: credentials.key,
        POLYMARKET_API_SECRET: credentials.secret,
        POLYMARKET_PASSPHRASE: credentials.passphrase,
    }
    from brotrading.logs import register_secret

    for value in values.values():
        register_secret(value)
    try:
        for name, value in values.items():
            store.set(name, value)
    except (SecretStoreError, ValueError) as exc:
        for name in values:
            try:
                store.delete(name)
            except SecretStoreError:
                pass
        err(f"erreur : identifiants impossibles à ranger dans le coffre : {clean(exc)}")
        return 1
    funder = str(client.wallet)
    kind = WALLET_TYPES.get(str(client.wallet_type), requested)
    out(f"Identifiants L2 rangés dans le coffre ({', '.join(values)}), jamais affichés.")
    _warn_masking_variables(values, err)
    out(f"Portefeuille Polymarket (funder) : {funder} ({WALLET_LABELS.get(kind, kind)}).")
    if kind != requested:
        out(f"Attention : type demandé {requested}, type reconnu par le SDK {kind} ; l'extrait suit le SDK.")
    out("")
    out("Ajoutez dans brotrading.yaml :")
    out("  venues:")
    out("    polymarket:")
    out("      enabled: true")
    out(f"      signature_type: {kind}")
    out(f'      funder: "{funder}"')
    out("      instruments: []  # `brotrading markets polymarket <recherche>` les donne")
    out("")
    _report_approvals(client, out, clean)
    return 0


def _warn_masking_variables(names, err) -> None:  # noqa: ANN001
    """Une variable d'environnement posée l'emporte sur le coffre : la nommer, jamais sa valeur."""
    import os

    from brotrading.secrets import env_name

    for name in names:
        variable = env_name(name)
        if os.environ.get(variable):
            err(
                f"attention : la variable {variable} est définie ; elle l'emporte sur le coffre tant "
                "qu'elle existe, et les identifiants qui viennent d'être rangés ne serviront pas. "
                "Retirez-la."
            )


def _report_approvals(client, out, clean) -> None:  # noqa: ANN001
    try:
        state = client.get_trading_approvals_state()
    except Exception as exc:  # noqa: BLE001 - lecture seule : les identifiants restent rangés
        out(f"Approbations de trading : état illisible ({type(exc).__name__} : {clean(exc)}).")
        out("Vérifiez sur polymarket.com que le trading est activé.")
        return
    if state.is_fully_approved:
        out("Approbations de trading : complètes. Le wallet peut trader une fois approvisionné en pUSD.")
        return
    out("Approbations de trading : incomplètes.")
    for approval in state.missing.erc20:
        out(f"  manquante : ERC-20 {approval.token_address} pour {approval.spender}")
    for approval in state.missing.erc1155:
        out(f"  manquante : ERC-1155 {approval.token_address} pour {approval.operator}")
    out("Elles se donnent sur polymarket.com (activation du trading) ; BroTrading ne les envoie pas.")
