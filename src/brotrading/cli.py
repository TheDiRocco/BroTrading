"""Ligne de commande `brotrading`."""

from __future__ import annotations

import argparse
import getpass
import math
import os
import sys
from typing import NoReturn

from brotrading import __version__
from brotrading.config import ConfigError, load_config, strategies_dir, write_example
from brotrading.paths import DEFAULT_CONFIG, data_dir, lock_path

EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2


def _out(text: str = "") -> None:
    print(text, file=sys.stdout, flush=True)


def _err(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _utf8_console() -> None:
    """Console Windows en cp1252/cp850 : forcer UTF-8 pour les accents."""
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


_ARGPARSE_FR = {
    "unrecognized arguments": "arguments inconnus",
    "the following arguments are required": "arguments obligatoires manquants",
    "invalid choice": "choix invalide",
    "choose from": "choix possibles :",
    "expected one argument": "une valeur attendue",
    "not allowed with argument": "incompatible avec",
    "invalid float value": "nombre invalide",
    "invalid int value": "nombre entier invalide",
    "one of the arguments": "un des arguments",
    "is required": "est obligatoire",
}


class BroArgumentParser(argparse.ArgumentParser):
    """Erreurs d'usage en français, et jamais une valeur qui ressemble à un secret (O-036)."""

    def error(self, message: str) -> NoReturn:
        from brotrading.redact import mask_secrets

        for english, french in _ARGPARSE_FR.items():
            message = message.replace(english, french)
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog} : erreur : {mask_secrets(message)}\n")


# --- Commandes -------------------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    try:
        path = write_example(args.config, force=args.force)
    except ConfigError as exc:
        _err(f"erreur : {exc}")
        return EXIT_USAGE
    _out(f"configuration d'exemple écrite : {path} (mode papier)")
    _out("Vérifiez-la avec : brotrading config check, puis lancez : brotrading run")
    return EXIT_OK


def cmd_config_check(args: argparse.Namespace) -> int:
    from brotrading.app import prepare

    try:
        prepared = prepare(args.config, args.strategy)
    except ConfigError as exc:
        _err(f"erreur : {exc}")
        return EXIT_USAGE
    config = prepared.config
    _out(f"configuration valide : {args.config}")
    _out(f"  mode : {'papier' if config.mode == 'paper' else 'live (exige --live et une confirmation)'}")
    _out(f"  stratégie : {prepared.strategy.name} ({prepared.strategy.origin})")
    _out(f"  plateformes activées : {', '.join(config.venues.enabled()) or 'aucune'}")
    return EXIT_OK


def cmd_strategies_list(args: argparse.Namespace) -> int:
    from brotrading.strategies.registry import discover

    user_dir = None
    if os.path.exists(args.config):
        try:
            user_dir = strategies_dir(load_config(args.config), args.config)
        except ConfigError as exc:
            _err(f"attention : {exc}")
    if user_dir is None:
        user_dir = os.path.join(os.path.dirname(os.path.abspath(args.config)), "strategies")
    found = discover(user_dir)
    _out("Stratégies disponibles (à mettre dans `strategy:` ou `--strategy`) :")
    for name, entry in sorted(found.items(), key=lambda kv: (kv[1].origin != "intégrée", kv[0])):
        if entry.error:
            _out(f"  {entry.name:<14} ({entry.origin}, invalide) : {entry.error}")
        else:
            _out(f"  {name:<14} ({entry.origin}) : {entry.description}")
    _out(f"Stratégies maison : fichiers .py dans {user_dir}")
    return EXIT_OK


class InputCancelled(Exception):
    """Saisie interrompue au clavier (Ctrl+C) ou entrée fermée (Ctrl+D, Ctrl+Z) : rien n'est fait."""


def _read_key(prompt: str) -> str:
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            return getpass.getpass(prompt)
        return sys.stdin.readline() if sys.stdin is not None else ""
    except (KeyboardInterrupt, EOFError):
        raise InputCancelled from None


def _cancelled(what: str) -> int:
    _out("")  # l'invite reste ouverte (« ^C ») : le message part sur sa propre ligne
    _err(f"{what} annulé : rien n'a été envoyé ni rangé.")
    return EXIT_ERROR


def _env_override_note(name: str, label: str) -> None:
    from brotrading.secrets import env_name

    if os.environ.get(env_name(name)):
        _out(f"attention : la variable {env_name(name)} est définie ; elle l'emporte sur le coffre "
             f"pour la clé {label} tant qu'elle existe")


def cmd_wallet_import(args: argparse.Namespace) -> int:
    from brotrading.secrets import EVM_KEY, SOLANA_KEY, SecretStore, SecretStoreError
    from brotrading.wallet import WalletError, evm_address_from_key, normalize_evm_key, parse_solana_secret

    try:
        store = SecretStore()
        if args.solana:
            prompt = "Clé privée Solana exportée de Phantom (rien ne s'affiche) : "
            keypair = parse_solana_secret(_read_key(prompt))
            store.set(SOLANA_KEY, str(keypair))
            _out(f"clé Solana rangée dans le coffre. Adresse : {keypair.pubkey()}")
            _env_override_note(SOLANA_KEY, "Solana")
        else:
            raw = _read_key("Clé privée EVM exportée de Phantom (rien ne s'affiche) : ")
            address = evm_address_from_key(raw)
            store.set(EVM_KEY, normalize_evm_key(raw))
            _out(f"clé EVM rangée dans le coffre. Adresse : {address}")
            _env_override_note(EVM_KEY, "EVM")
    except InputCancelled:
        return _cancelled("import")
    except (WalletError, SecretStoreError) as exc:
        _err(f"erreur : {exc}")
        return EXIT_USAGE
    return EXIT_OK


def cmd_wallet_show(args: argparse.Namespace) -> int:
    from brotrading.secrets import EVM_KEY, SOLANA_KEY, SecretStore, SecretStoreError, env_name
    from brotrading.wallet import WalletError, evm_address_from_key, parse_solana_secret

    rows = [
        ("Solana", SOLANA_KEY, lambda v: str(parse_solana_secret(v).pubkey())),
        ("EVM", EVM_KEY, evm_address_from_key),
    ]
    failures = 0
    try:
        store = SecretStore()
    except SecretStoreError as exc:
        _err(f"erreur : {exc}")
        return EXIT_ERROR
    for label, name, address_of in rows:
        flag = f"--{label.lower()}"
        try:
            secret = store.get(name)
            source = store.source(name) if secret is not None else None
        except SecretStoreError as exc:
            _out(f"{label} : coffre illisible ({exc})")
            failures += 1
            continue
        if secret is None:
            _out(f"{label} : non configuré (brotrading wallet import {flag})")
            continue
        try:
            _out(f"{label} : {address_of(secret.get_secret_value())} ({source})")
        except WalletError:
            if source == "environnement":
                _out(f"{label} : clé illisible dans la variable {env_name(name)} : corrigez-la ou retirez-la")
            else:
                _out(f"{label} : clé illisible, réimportez-la (brotrading wallet import {flag})")
    return EXIT_ERROR if failures == len(rows) else EXIT_OK


def cmd_wallet_forget(args: argparse.Namespace) -> int:
    from brotrading.secrets import EVM_KEY, SOLANA_KEY, SecretStore, SecretStoreError, env_name

    both = not args.solana and not args.evm
    try:
        store = SecretStore()
        for wanted, name, label in ((args.solana, SOLANA_KEY, "Solana"), (args.evm, EVM_KEY, "EVM")):
            if wanted or both:
                store.delete(name)
                _out(f"clé {label} retirée du coffre")
                if os.environ.get(env_name(name)):
                    _out(f"attention : la variable {env_name(name)} reste définie et fournit encore la clé")
    except SecretStoreError as exc:
        _err(f"erreur : {exc}")
        return EXIT_ERROR
    return EXIT_OK


def cmd_markets(args: argparse.Namespace) -> int:
    from brotrading import markets

    return markets.run(args.venue, args.query, _out)


def cmd_secret_set(args: argparse.Namespace) -> int:
    from brotrading.secrets import (
        EVM_KEY,
        KNOWN_SECRETS,
        SOLANA_KEY,
        SecretStore,
        SecretStoreError,
        SecretTooLong,
    )

    if args.name not in KNOWN_SECRETS or args.name in (SOLANA_KEY, EVM_KEY):
        names = ", ".join(n for n in KNOWN_SECRETS if n not in (SOLANA_KEY, EVM_KEY))
        _err(f"erreur : secret inconnu « {args.name} » (noms possibles : {names} ; clés du wallet : "
             "`brotrading wallet import`)")
        return EXIT_USAGE
    try:
        value = _read_key(f"Valeur de {args.name} (rien ne s'affiche) : ").strip()
        if not value:
            _err("erreur : valeur vide, rien n'est rangé")
            return EXIT_USAGE
        SecretStore().set(args.name, value)
    except InputCancelled:
        return _cancelled("enregistrement")
    except (SecretStoreError, SecretTooLong) as exc:
        _err(f"erreur : {exc}")
        return EXIT_USAGE
    _out(f"{args.name} rangé dans le coffre")
    _env_override_note(args.name, args.name)
    return EXIT_OK


def cmd_secret_list(args: argparse.Namespace) -> int:
    from brotrading.secrets import KNOWN_SECRETS, SecretStore, SecretStoreError

    try:
        store = SecretStore()
        for name in KNOWN_SECRETS:
            source = store.source(name)
            _out(f"{name} : {source or 'absent'}")
    except SecretStoreError as exc:
        _err(f"erreur : {exc}")
        return EXIT_ERROR
    return EXIT_OK


def cmd_secret_forget(args: argparse.Namespace) -> int:
    from brotrading.secrets import KNOWN_SECRETS, SecretStore, SecretStoreError, env_name

    if args.name not in KNOWN_SECRETS:
        _err(f"erreur : secret inconnu « {args.name} »")
        return EXIT_USAGE
    try:
        SecretStore().delete(args.name)
    except SecretStoreError as exc:
        _err(f"erreur : {exc}")
        return EXIT_ERROR
    _out(f"{args.name} retiré du coffre")
    if os.environ.get(env_name(args.name)):
        _out(f"attention : la variable {env_name(args.name)} reste définie et fournit encore la valeur")
    return EXIT_OK


def _duration(value: str) -> float:
    try:
        seconds = float(value)
    except ValueError:
        seconds = math.nan
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError(
            f"--duration attend un nombre de secondes fini et positif, pas {value!r}"
        )
    return seconds


def _usd(value: str) -> float:
    try:
        amount = float(value.replace(",", "."))
    except ValueError:
        amount = 0.0
    if not math.isfinite(amount) or amount <= 0:
        raise argparse.ArgumentTypeError("montant positif en dollars attendu")
    return amount


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("nombre entier d'au moins 1 attendu")
    return number


def cmd_kill(args: argparse.Namespace) -> int:
    from brotrading.risk import KillSwitch

    kill = KillSwitch(data_dir())
    try:
        kill.engage(args.reason or "manuel", flatten=args.flatten)
    except OSError as exc:
        _err(f"erreur : kill switch impossible à poser ({kill.path}) : {exc.strerror or exc}")
        _err("Arrêtez le bot (Ctrl+C) si vous ne pouvez pas libérer ce fichier.")
        return EXIT_ERROR
    _out(f"Kill switch posé (raison : {args.reason or 'manuel'}).")
    _out("Le bot refuse tout achat et annule ses ordres ouverts"
         + (" ; il liquide aussi ses positions." if args.flatten else "."))
    _out("Les ventes qui réduisent une position restent permises.")
    _out("Pour reprendre : brotrading unkill")
    return EXIT_OK


def cmd_unkill(args: argparse.Namespace) -> int:
    from brotrading.risk import KillSwitch

    kill = KillSwitch(data_dir())
    if not kill.engaged:
        _out("Kill switch déjà retiré.")
        return EXIT_OK
    try:
        kill.release()
    except OSError as exc:
        _err(f"erreur : kill switch impossible à retirer ({kill.path}) : {exc.strerror or exc}")
        return EXIT_ERROR
    _out("Kill switch retiré : les achats sont de nouveau permis.")
    return EXIT_OK


def cmd_polymarket_setup(args: argparse.Namespace) -> int:
    from brotrading.venues.polymarket.setup import run_setup

    return run_setup(args.signature_type, args.funder, _out, _err)


def cmd_doctor(args: argparse.Namespace) -> int:
    from brotrading.doctor import run_doctor

    return run_doctor(args.config, args.deep, _out, _err)


def cmd_updown_init(args: argparse.Namespace) -> int:
    from pathlib import Path

    from brotrading.updown.commands import init

    return init(Path(args.config), args.force, _out, _err)


def cmd_updown(args: argparse.Namespace) -> int:
    from brotrading.updown import commands

    try:
        config = load_config(args.config)
        base = data_dir()
        if args.action == "check":
            return commands.check(config, base, order=args.order, out=_out, err=_err)
        if args.action == "report":
            return commands.show_report(config, base, _out, _err)
        return commands.replay(
            config, base, rounds=args.rounds, max_usd=args.max_usd, yes=args.yes, out=_out, err=_err
        )
    except ValueError as exc:  # configuration, stratégie ou paramètres refusés
        _err(f"erreur : {exc}")
        return EXIT_USAGE


def cmd_validate(args: argparse.Namespace) -> int:
    from pathlib import Path

    from brotrading import validation
    from brotrading.strategies.builtin.updown import ledger_path

    if not args.export:
        return validation.on_screen(args.symbol or "COINBASE:SOLUSD", args.interval, _out, _err)
    paths = [Path(name) for name in args.export]
    ledger = ledger_path(data_dir(), "paper")
    return validation.validate(paths, args.symbol, ledger, not args.offline, _out, _err)


def cmd_probe_kalshi(args: argparse.Namespace) -> int:
    from brotrading.probe import run_probe_kalshi

    return run_probe_kalshi(args.config, args.ticker, _out, _err)


def cmd_probe_polymarket(args: argparse.Namespace) -> int:
    from brotrading.probe import run_probe_polymarket

    return run_probe_polymarket(args.config, _out, _err)


def _confirm_live(banner: str) -> bool:
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    from brotrading.modes import CONFIRM_WORD

    _out(banner)
    try:
        answer = input(f"Tapez {CONFIRM_WORD} pour confirmer : ")
    except (KeyboardInterrupt, EOFError):
        raise InputCancelled from None
    return answer.strip() == CONFIRM_WORD


def cmd_run(args: argparse.Namespace) -> int:
    from brotrading.app import prepare
    from brotrading.lock import InstanceLock, LockError
    from brotrading.modes import resolve_mode

    try:
        prepared = prepare(args.config, args.strategy)
    except ConfigError as exc:
        _err(f"erreur : {exc}")
        return EXIT_USAGE
    config = prepared.config
    enabled = config.venues.enabled()
    details = (f"Plateformes : {', '.join(enabled) or 'aucune'} ; stratégie : {prepared.strategy.name} ; "
               f"plafond par ordre : {config.risk.max_order_usd} USD")
    try:
        decision = resolve_mode(
            config.mode, args.live, os.environ, _confirm_live if args.live else None, details
        )
    except InputCancelled:
        _out("")
        _err("confirmation du live annulée : rien n'est lancé.")
        return EXIT_ERROR
    base = data_dir()
    try:
        lock = InstanceLock(lock_path(base)).acquire()
    except LockError as exc:
        _err(f"erreur : {exc}")
        return EXIT_USAGE
    try:
        from brotrading.node import run_node

        return run_node(prepared, decision, base, duration=args.duration)
    finally:
        lock.release()


# --- Analyseur -------------------------------------------------------------------------------------


def _add_config(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config", default=DEFAULT_CONFIG, help=f"fichier de configuration (défaut : {DEFAULT_CONFIG})"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = BroArgumentParser(
        prog="brotrading",
        description="Bot de trading multi-plateformes (Jupiter, Jupiter Prediction, Polymarket, Kalshi).",
    )
    parser.add_argument("--version", action="version", version=f"brotrading {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<commande>")

    p = sub.add_parser("init", help="écrit une configuration d'exemple (mode papier)")
    _add_config(p)
    p.add_argument("--force", action="store_true", help="écrase un fichier existant")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("config", help="configuration")
    config_sub = p.add_subparsers(dest="config_command", metavar="<action>", required=True)
    q = config_sub.add_parser("check", help="valide la configuration")
    _add_config(q)
    q.add_argument("--strategy", help="valide avec cette stratégie à la place de `strategy:`")
    q.set_defaults(func=cmd_config_check)

    p = sub.add_parser("run", help="lance le bot (papier par défaut)")
    _add_config(p)
    p.add_argument("--strategy", help="stratégie à lancer à la place de `strategy:`")
    p.add_argument(
        "--live", action="store_true", help="argent réel (exige aussi `mode: live` et une confirmation)"
    )
    p.add_argument("--duration", type=_duration, help="arrêt propre après ce nombre de secondes")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("strategies", help="stratégies")
    strat_sub = p.add_subparsers(dest="strategies_command", metavar="<action>", required=True)
    q = strat_sub.add_parser("list", help="liste les stratégies intégrées et maison")
    _add_config(q)
    q.set_defaults(func=cmd_strategies_list)

    p = sub.add_parser("wallet", help="clés du wallet Phantom (coffre du système)")
    wallet_sub = p.add_subparsers(dest="wallet_command", metavar="<action>", required=True)
    q = wallet_sub.add_parser("show", help="affiche les adresses (jamais les clés)")
    q.set_defaults(func=cmd_wallet_show)
    q = wallet_sub.add_parser("import", help="range une clé privée exportée de Phantom (lue sur l'entrée)")
    group = q.add_mutually_exclusive_group(required=True)
    group.add_argument("--solana", action="store_true", help="clé Solana (base58 ou tableau JSON)")
    group.add_argument("--evm", action="store_true", help="clé EVM / Polygon (hexadécimal), pour Polymarket")
    q.set_defaults(func=cmd_wallet_import)
    q = wallet_sub.add_parser("forget", help="retire les clés du coffre")
    q.add_argument("--solana", action="store_true")
    q.add_argument("--evm", action="store_true")
    q.set_defaults(func=cmd_wallet_forget)

    p = sub.add_parser("markets", help="cherche ce qu'on peut trader sur une plateforme")
    p.add_argument("venue", help="plateforme (jupiter, jupiter-predict, kalshi, polymarket)")
    p.add_argument("query", help="symbole, nom, adresse ou mot du titre")
    p.set_defaults(func=cmd_markets)

    p = sub.add_parser("polymarket", help="Polymarket : préparation du compte pour le live")
    poly_sub = p.add_subparsers(dest="polymarket_command", metavar="<action>", required=True)
    q = poly_sub.add_parser(
        "setup",
        help="crée ou retrouve les identifiants L2 (confirmation demandée), affiche funder et approbations",
    )
    q.add_argument(
        "--signature-type",
        choices=("deposit", "eoa", "proxy", "safe"),
        default="deposit",
        help="type de compte Polymarket (défaut : deposit, les comptes ouverts depuis mai 2026)",
    )
    q.add_argument("--funder", help="adresse du portefeuille Polymarket (exigée en proxy et safe)")
    q.set_defaults(func=cmd_polymarket_setup)

    p = sub.add_parser(
        "doctor", help="diagnostic en lecture seule : config, wallet, Firecrawl, webhook, plateformes"
    )
    _add_config(p)
    p.add_argument(
        "--deep",
        action="store_true",
        help="ajoute une signature à blanc chez Jupiter (ordre demandé, inspecté, signé, jamais envoyé)",
    )
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser(
        "probe", help="sondes de bout en bout d'un compte (Kalshi en démo, Polymarket en lecture)"
    )
    probe_sub = p.add_subparsers(dest="probe_command", metavar="<plateforme>", required=True)
    q = probe_sub.add_parser(
        "kalshi",
        help="démo seulement : solde, puis, après « oui », un ordre d'1 contrat à 0,01 $ relu et annulé",
    )
    _add_config(q)
    q.add_argument("--ticker", help="marché à utiliser (défaut : le premier de venues.kalshi.markets)")
    q.set_defaults(func=cmd_probe_kalshi)
    q = probe_sub.add_parser(
        "polymarket", help="lecture seule : funder, solde pUSD, approbations et ordres ouverts"
    )
    _add_config(q)
    q.set_defaults(func=cmd_probe_polymarket)

    p = sub.add_parser("updown", help="SOL Up ou Down 15 min chez Jupiter, décidé par un LLM")
    updown_sub = p.add_subparsers(dest="updown_command", metavar="<action>", required=True)

    def _updown(name: str, text: str) -> argparse.ArgumentParser:
        found = updown_sub.add_parser(name, help=text)
        found.add_argument("--config", default="updown.yaml", help="configuration (défaut : updown.yaml)")
        found.set_defaults(func=cmd_updown, action=name)
        return found

    q = _updown("init", "écrit une configuration prête à remplir (mode papier)")
    q.add_argument("--force", action="store_true", help="écrase un fichier existant")
    q.set_defaults(func=cmd_updown_init)
    q = _updown("check", "joue un tour à blanc : données, LLM, décision ; aucun ordre")
    q.add_argument(
        "--order", action="store_true",
        help="fait aussi construire un ordre par Jupiter pour lire ses frais ; jamais signé",
    )
    _updown("report", "bilan des paris, du LLM et de la porte du réel")
    q = _updown("replay", "fait décider le LLM sur des tours passés (appels facturés par Azure)")
    q.add_argument("--rounds", type=_positive_int, default=300, help="nombre de tours (défaut : 300)")
    q.add_argument("--max-usd", type=_usd, default=15, help="dépense maximale de la commande (défaut : 15)")
    q.add_argument("--yes", action="store_true", help="accepte le coût annoncé sans question")

    p = sub.add_parser(
        "validate",
        help="compare nos formules et les tours joués à TradingView, à la main ; le bot, lui, s'en passe",
    )
    p.add_argument("export", nargs="*",
                   help="export(s) CSV d'un graphique TradingView ; sans fichier : nos valeurs, à lire en "
                   "face de l'écran")  # fmt: skip
    p.add_argument("--symbol", help="symbole TradingView (défaut : celui du fichier, ou COINBASE:SOLUSD)")
    p.add_argument("--interval", default="15m", choices=("1m", "5m", "15m", "30m", "1h", "2h", "4h", "1d"),
                   help="durée des bougies, sans fichier (défaut : 15m)")  # fmt: skip
    p.add_argument("--offline", action="store_true", help="ne relit pas les prix à la bourse")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("secret", help="clés d'API (coffre du système)")
    secret_sub = p.add_subparsers(dest="secret_command")
    q = secret_sub.add_parser("set", help="range une clé d'API (lue sur l'entrée, jamais affichée)")
    q.add_argument("name", help="nom du secret, par exemple jupiter_api_key")
    q.set_defaults(func=cmd_secret_set)
    q = secret_sub.add_parser("list", help="dit quels secrets sont présents (jamais leur valeur)")
    q.set_defaults(func=cmd_secret_list)
    q = secret_sub.add_parser("forget", help="retire un secret du coffre")
    q.add_argument("name")
    q.set_defaults(func=cmd_secret_forget)

    p = sub.add_parser(
        "kill",
        help="pose le kill switch : plus aucun achat (les ventes qui réduisent une position restent "
        "permises)",
    )
    p.add_argument("--reason", help="raison, gardée dans le fichier KILL")
    p.add_argument("--flatten", action="store_true", help="liquide aussi les positions")
    p.set_defaults(func=cmd_kill)

    p = sub.add_parser("unkill", help="retire le kill switch")
    p.set_defaults(func=cmd_unkill)
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return EXIT_OK
    return int(args.func(args) or 0)
