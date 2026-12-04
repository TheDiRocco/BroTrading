"""Inspection d'une transaction Solana avant que le wallet ne la signe (D-024, O-094 ; D-027).

Le wallet ne signe que ce qu'il comprend. Pour chaque instruction de premier niveau qui reçoit le
wallet parmi ses comptes (seules celles-là peuvent se servir de sa signature, y compris par appel
d'un autre programme) :
- le programme doit être connu, si une liste est donnée (Jupiter Swap) ; sinon, il est seulement
  journalisé (Jupiter Prediction, dont le programme n'est pas documenté : limite admise, D-024) ;
- System : virements et créations de compte payés par le wallet, bornés au total ; tout autre
  usage du wallet (assign, allocate, nonce…) est refusé ;
- Token et Token-2022 : création, synchronisation et fermeture d'un compte vers le wallet seulement ;
  un virement signé par le wallet n'est accepté que depuis le compte associé (ATA) du wallet pour le
  jeton vendu, du mint de ce jeton, vers une destination attendue, et il est borné au total ;
  délégation, changement d'autorité, brûlage et toute autre instruction signée par le wallet refusés.

Si le wallet paie les frais (premier compte du message), les frais de signature (5 000 lamports par
signature) et les frais de priorité décodés du Compute Budget (`SetComputeUnitLimit` ×
`SetComputeUnitPrice`, arrondis au lamport supérieur) comptent dans la sortie SOL ; s'ils dépassent
les frais de priorité annoncés par la plateforme, la transaction est refusée.

Le reste du risque (un programme connu qui débite plus que prévu) n'est couvert que par une
simulation (`simulateTransaction`), travail futur noté au rapport final.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from solders.message import MessageV0
from solders.pubkey import Pubkey
from solders.token.associated import get_associated_token_address

SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105 - adresse publique
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105 - adresse publique
ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
COMPUTE_BUDGET_PROGRAM = "ComputeBudget111111111111111111111111111111"
MEMO_PROGRAMS = ("MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr", "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo")
JUPITER_V6_PROGRAM = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"
JUPITERZ_ORDER_ENGINE = "61DFfeTKM7trxYcPQCM78bJ794ddZprZpAwAnLiwTpYH"

# Programmes qu'une transaction Jupiter Swap peut faire appeler avec le wallet (doc Jupiter, 2026-12).
JUPITER_SWAP_PROGRAMS = frozenset(
    {
        SYSTEM_PROGRAM,
        TOKEN_PROGRAM,
        TOKEN_2022_PROGRAM,
        ATA_PROGRAM,
        COMPUTE_BUDGET_PROGRAM,
        *MEMO_PROGRAMS,
        JUPITER_V6_PROGRAM,
        JUPITERZ_ORDER_ENGINE,
    }
)
# Programmes d'usage courant sur Solana : tout autre programme est signalé (WARNING) la première fois.
STANDARD_PROGRAMS = JUPITER_SWAP_PROGRAMS

# Ce que le wallet peut payer en SOL en plus du montant échangé (lamports) : frais de signature et de
# priorité quand il paie les frais, pourboires, loyers des comptes créés. Comptés au lamport près.
FEE_ALLOWANCE_LAMPORTS = 10_000_000  # 0,01 SOL

LAMPORTS_PER_SIGNATURE = 5_000
MAX_COMPUTE_UNITS = 1_400_000  # plafond d'une transaction ; limite retenue si elle n'est pas fixée
MICRO_LAMPORTS = 1_000_000

_SYSTEM_CREATE, _SYSTEM_TRANSFER, _SYSTEM_CREATE_SEED, _SYSTEM_TRANSFER_SEED = 0, 2, 3, 11
_TOKEN_TRANSFER, _TOKEN_CLOSE, _TOKEN_TRANSFER_CHECKED = 3, 9, 12
_TOKEN_HARMLESS = {1, 16, 17, 18, 22}  # InitializeAccount, InitializeAccount2, SyncNative, 3, ImmutableOwner
_BUDGET_LIMIT, _BUDGET_PRICE = 2, 3
_BUDGET_HARMLESS = {1, 4}  # RequestHeapFrame, SetLoadedAccountsDataSizeLimit


@dataclass
class Inspection:
    problem: str = ""
    programs: list[str] = field(default_factory=list)
    lamports_out: int = 0
    token_units_out: int = 0
    priority_fee: int = 0


@dataclass(frozen=True)
class _TokenRules:
    keys: list[Pubkey]
    wallet: Pubkey
    input_mint: str | None
    destinations: frozenset[str] | None


def _u32(data: bytes, offset: int = 0) -> int:
    if len(data) < offset + 4:
        raise ValueError("données d'instruction trop courtes")
    return int.from_bytes(data[offset : offset + 4], "little")


def _u64(data: bytes, offset: int) -> int:
    if len(data) < offset + 8:
        raise ValueError("données d'instruction trop courtes")
    return int.from_bytes(data[offset : offset + 8], "little")


def _seed_end(data: bytes, offset: int) -> int:
    """Fin d'une chaîne bincode (longueur u64, puis octets) qui commence à `offset`."""
    return offset + 8 + _u64(data, offset)


def _priority_fee(message: MessageV0, keys: list[Pubkey]) -> int:
    """Frais de priorité en lamports : ceil(limite × prix en µlamports / 10^6). `ValueError` si illisible."""
    limit, price = None, 0
    for ix in message.instructions:
        if str(keys[ix.program_id_index]) != COMPUTE_BUDGET_PROGRAM:
            continue
        data = bytes(ix.data)
        if not data:
            raise ValueError("instruction Compute Budget vide")
        if data[0] == _BUDGET_LIMIT:
            limit = max(limit or 0, _u32(data, 1))
        elif data[0] == _BUDGET_PRICE:
            price = max(price, _u64(data, 1))
        elif data[0] not in _BUDGET_HARMLESS:
            raise ValueError(f"instruction Compute Budget n°{data[0]} non prévue")
    units = MAX_COMPUTE_UNITS if limit is None else limit
    return -(-units * price // MICRO_LAMPORTS)


def inspect(
    message: MessageV0,
    wallet: Pubkey,
    *,
    allowed_programs: frozenset[str] | None,
    max_lamports_out: int,
    max_token_units_out: int,
    input_mint: str | None = None,
    token_destinations: frozenset[str] | None = frozenset(),
    announced_priority_fee: int | None = None,
) -> Inspection:
    """Rend l'inspection ; `problem` non vide = ne pas signer.

    `input_mint` : jeton que le wallet vend (None : aucun virement de jeton attendu) ;
    `token_destinations` : comptes où un virement de jeton peut aller (vide : aucun ; None : non vérifié) ;
    `announced_priority_fee` : frais de priorité annoncés par la plateforme, en lamports (None : inconnus).
    """
    keys = list(message.account_keys)
    report = Inspection(programs=[str(keys[ix.program_id_index]) for ix in message.instructions])
    try:
        wallet_index = keys.index(wallet)
    except ValueError:
        return report  # le wallet n'est pas dans la transaction : il ne signe rien de lui-même
    if wallet_index == 0:  # le wallet paie les frais de la transaction
        try:
            report.priority_fee = _priority_fee(message, keys)
        except (ValueError, IndexError) as exc:
            report.problem = f"Compute Budget illisible ({exc}) : refus de signer"
            return report
        if announced_priority_fee is not None and report.priority_fee > announced_priority_fee:
            report.problem = (
                f"frais de priorité de {report.priority_fee} lamports, au-delà des "
                f"{announced_priority_fee} annoncés par la plateforme : refus de signer"
            )
            return report
        signatures = message.header.num_required_signatures
        report.lamports_out += LAMPORTS_PER_SIGNATURE * signatures + report.priority_fee
    rules = _TokenRules(keys, wallet, input_mint, token_destinations)
    for ix in message.instructions:
        accounts = list(ix.accounts)
        if wallet_index not in accounts:
            continue
        program = str(keys[ix.program_id_index])
        data = bytes(ix.data)
        if allowed_programs is not None and program not in allowed_programs:
            report.problem = f"programme inconnu {program} appelé avec le wallet : refus de signer"
            return report
        try:
            if program == SYSTEM_PROGRAM:
                problem = _system(data, accounts, wallet_index, report)
            elif program in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
                problem = _token(data, accounts, wallet_index, report, program, rules)
            else:
                problem = ""
        except (ValueError, IndexError):
            problem = f"instruction {program} illisible : refus de signer"
        if problem:
            report.problem = problem
            return report
    if report.lamports_out > max_lamports_out:
        report.problem = (
            f"la transaction ferait sortir {report.lamports_out} lamports du wallet, frais compris "
            f"(au plus {max_lamports_out} attendus) : refus de signer"
        )
    elif report.token_units_out > max_token_units_out:
        report.problem = (
            f"la transaction ferait virer {report.token_units_out} unités de jeton par le wallet "
            f"(au plus {max_token_units_out} attendues) : refus de signer"
        )
    return report


def _system(data: bytes, accounts: list[int], wallet: int, report: Inspection) -> str:
    kind = _u32(data)
    if kind == _SYSTEM_TRANSFER:
        if accounts[0] == wallet and accounts[1] != wallet:
            report.lamports_out += _u64(data, 4)
        return ""
    if kind == _SYSTEM_CREATE:
        if accounts[0] == wallet:
            report.lamports_out += _u64(data, 4)
        return ""
    if kind == _SYSTEM_CREATE_SEED:
        if accounts[0] == wallet:
            report.lamports_out += _u64(data, _seed_end(data, 4 + 32))
        return ""
    if kind == _SYSTEM_TRANSFER_SEED:
        report.lamports_out += _u64(data, 4)
        return ""
    return f"instruction System n°{kind} sur le wallet : refus de signer"


def _key(rules: _TokenRules, index: int) -> Pubkey:
    if index >= len(rules.keys):
        raise LookupError("compte chargé par une table d'adresses")
    return rules.keys[index]


def _transfer(
    data: bytes, accounts: list[int], program: str, rules: _TokenRules, *, checked: bool, report: Inspection
) -> str:
    """Virement de jeton signé par le wallet : source, mint et destination attendus, montant compté."""
    source_index, dest_index = accounts[0], accounts[2 if checked else 1]
    try:
        source, destination = _key(rules, source_index), _key(rules, dest_index)
        mint = _key(rules, accounts[1]) if checked else None
    except LookupError:
        return "virement de jeton vers ou depuis un compte chargé par une table d'adresses : refus de signer"
    if rules.input_mint is None:
        return "virement de jeton signé par le wallet alors qu'aucun jeton n'est vendu : refus de signer"
    if mint is not None and str(mint) != rules.input_mint:
        return f"virement d'un autre mint ({mint}) que le jeton vendu : refus de signer"
    expected = get_associated_token_address(
        rules.wallet, Pubkey.from_string(rules.input_mint), Pubkey.from_string(program)
    )
    if source != expected:
        return (
            f"virement de jeton depuis une source inattendue ({source}, pas le compte associé du wallet "
            "pour le jeton vendu) : refus de signer"
        )
    if rules.destinations is not None and str(destination) not in rules.destinations:
        return f"virement de jeton vers une destination inattendue ({destination}) : refus de signer"
    report.token_units_out += _u64(data, 1)
    return ""


def _token(
    data: bytes, accounts: list[int], wallet: int, report: Inspection, program: str, rules: _TokenRules
) -> str:
    kind = data[0]
    if kind in _TOKEN_HARMLESS:
        return ""
    if kind == _TOKEN_CLOSE:
        if accounts[1] != wallet:
            return "fermeture d'un compte de jeton au profit d'un tiers : refus de signer"
        return ""
    if kind == _TOKEN_TRANSFER and accounts[2] == wallet:
        return _transfer(data, accounts, program, rules, checked=False, report=report)
    if kind == _TOKEN_TRANSFER_CHECKED and accounts[3] == wallet:
        return _transfer(data, accounts, program, rules, checked=True, report=report)
    names = {
        3: "virement non signé par le wallet",
        12: "virement non signé par le wallet",
        4: "délégation (Approve)",
        13: "délégation (ApproveChecked)",
        6: "changement d'autorité",
        8: "brûlage",
        15: "brûlage",
    }
    label = names.get(kind, "non prévue")
    return f"instruction de jeton n°{kind} ({label}) signée par le wallet : refus de signer"
