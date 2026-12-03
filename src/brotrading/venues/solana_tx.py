"""Inspection d'une transaction Solana avant que le wallet ne la signe (D-024, O-094).

Le wallet ne signe que ce qu'il comprend. Pour chaque instruction de premier niveau qui reçoit le
wallet parmi ses comptes (seules celles-là peuvent se servir de sa signature, y compris par appel
d'un autre programme) :
- le programme doit être connu, si une liste est donnée (Jupiter Swap) ; sinon, il est seulement
  journalisé (Jupiter Prediction, dont le programme n'est pas documenté : limite admise, D-024) ;
- System : virements et créations de compte payés par le wallet, bornés au total ; tout autre
  usage du wallet (assign, allocate, nonce…) est refusé ;
- Token et Token-2022 : création, synchronisation et fermeture d'un compte vers le wallet seulement ;
  virements signés par le wallet bornés au total ; délégation, changement d'autorité, brûlage et
  toute autre instruction signée par le wallet refusés.

Le reste du risque (un programme connu qui débite plus que prévu) n'est couvert que par une
simulation (`simulateTransaction`), travail futur noté au rapport final.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from solders.message import MessageV0
from solders.pubkey import Pubkey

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

# Marge en SOL pour les frais, pourboires et loyers payés par le wallet (lamports).
FEE_ALLOWANCE_LAMPORTS = 10_000_000  # 0,01 SOL

_SYSTEM_CREATE, _SYSTEM_TRANSFER, _SYSTEM_CREATE_SEED, _SYSTEM_TRANSFER_SEED = 0, 2, 3, 11
_TOKEN_TRANSFER, _TOKEN_CLOSE, _TOKEN_TRANSFER_CHECKED = 3, 9, 12
_TOKEN_HARMLESS = {1, 16, 17, 18, 22}  # InitializeAccount, InitializeAccount2, SyncNative, 3, ImmutableOwner


@dataclass
class Inspection:
    problem: str = ""
    programs: list[str] = field(default_factory=list)
    lamports_out: int = 0
    token_units_out: int = 0


def _u32(data: bytes, offset: int = 0) -> int:
    return int.from_bytes(data[offset : offset + 4], "little")


def _u64(data: bytes, offset: int) -> int:
    if len(data) < offset + 8:
        raise ValueError("données d'instruction trop courtes")
    return int.from_bytes(data[offset : offset + 8], "little")


def _seed_end(data: bytes, offset: int) -> int:
    """Fin d'une chaîne bincode (longueur u64, puis octets) qui commence à `offset`."""
    return offset + 8 + _u64(data, offset)


def inspect(
    message: MessageV0,
    wallet: Pubkey,
    *,
    allowed_programs: frozenset[str] | None,
    max_lamports_out: int,
    max_token_units_out: int,
) -> Inspection:
    """Rend l'inspection ; `problem` non vide = ne pas signer."""
    keys = list(message.account_keys)
    report = Inspection(programs=[str(keys[ix.program_id_index]) for ix in message.instructions])
    try:
        wallet_index = keys.index(wallet)
    except ValueError:
        return report  # le wallet n'est pas dans la transaction : il ne signe rien de lui-même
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
                problem = _token(data, accounts, wallet_index, report)
            else:
                problem = ""
        except (ValueError, IndexError):
            problem = f"instruction {program} illisible : refus de signer"
        if problem:
            report.problem = problem
            return report
    if report.lamports_out > max_lamports_out:
        report.problem = (
            f"la transaction ferait sortir {report.lamports_out} lamports du wallet "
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


def _token(data: bytes, accounts: list[int], wallet: int, report: Inspection) -> str:
    kind = data[0]
    if kind in _TOKEN_HARMLESS:
        return ""
    if kind == _TOKEN_CLOSE:
        if accounts[1] != wallet:
            return "fermeture d'un compte de jeton au profit d'un tiers : refus de signer"
        return ""
    if kind == _TOKEN_TRANSFER and accounts[2] == wallet:
        report.token_units_out += _u64(data, 1)
        return ""
    if kind == _TOKEN_TRANSFER_CHECKED and accounts[3] == wallet:
        report.token_units_out += _u64(data, 1)
        return ""
    names = {
        4: "délégation (Approve)",
        13: "délégation (ApproveChecked)",
        6: "changement d'autorité",
        8: "brûlage",
        15: "brûlage",
    }
    label = names.get(kind, "non prévue")
    return f"instruction de jeton n°{kind} ({label}) signée par le wallet : refus de signer"
