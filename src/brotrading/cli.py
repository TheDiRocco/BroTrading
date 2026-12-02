"""Ligne de commande `brotrading`."""

from __future__ import annotations

import argparse
import getpass
import os
import sys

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


def _read_key(prompt: str) -> str:
    if sys.stdin is not None and sys.stdin.isatty():
        return getpass.getpass(prompt)
    return sys.stdin.readline() if sys.stdin is not None else ""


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
        else:
            raw = _read_key("Clé privée EVM exportée de Phantom (rien ne s'affiche) : ")
            address = evm_address_from_key(raw)
            store.set(EVM_KEY, normalize_evm_key(raw))
            _out(f"clé EVM rangée dans le coffre. Adresse : {address}")
    except (WalletError, SecretStoreError) as exc:
        _err(f"erreur : {exc}")
        return EXIT_USAGE
    return EXIT_OK


def cmd_wallet_show(args: argparse.Namespace) -> int:
    from brotrading.secrets import EVM_KEY, SOLANA_KEY, SecretStore, SecretStoreError
    from brotrading.wallet import WalletError, evm_address_from_key, parse_solana_secret

    try:
        store = SecretStore()
        rows = [
            ("Solana", SOLANA_KEY, lambda v: str(parse_solana_secret(v).pubkey())),
            ("EVM", EVM_KEY, evm_address_from_key),
        ]
        for label, name, address_of in rows:
            secret = store.get(name)
            if secret is None:
                _out(f"{label} : non configuré (brotrading wallet import --{label.lower()})")
                continue
            try:
                _out(f"{label} : {address_of(secret.get_secret_value())} ({store.source(name)})")
            except WalletError:
                _out(f"{label} : clé illisible, réimportez-la (brotrading wallet import --{label.lower()})")
    except SecretStoreError as exc:
        _err(f"erreur : {exc}")
        return EXIT_ERROR
    return EXIT_OK


def cmd_wallet_forget(args: argparse.Namespace) -> int:
    from brotrading.secrets import EVM_KEY, SOLANA_KEY, SecretStore, SecretStoreError

    both = not args.solana and not args.evm
    try:
        store = SecretStore()
        if args.solana or both:
            store.delete(SOLANA_KEY)
            _out("clé Solana retirée du coffre")
        if args.evm or both:
            store.delete(EVM_KEY)
            _out("clé EVM retirée du coffre")
    except SecretStoreError as exc:
        _err(f"erreur : {exc}")
        return EXIT_ERROR
    return EXIT_OK


def cmd_kill(args: argparse.Namespace) -> int:
    from brotrading.risk import KillSwitch

    KillSwitch(data_dir()).engage(args.reason or "manuel", flatten=args.flatten)
    _out(f"Kill switch posé (raison : {args.reason or 'manuel'}).")
    _out("Le bot refuse tout nouvel ordre et annule ses ordres ouverts"
         + (" ; il liquide aussi ses positions." if args.flatten else "."))
    _out("Pour reprendre : brotrading unkill")
    return EXIT_OK


def cmd_unkill(args: argparse.Namespace) -> int:
    from brotrading.risk import KillSwitch

    kill = KillSwitch(data_dir())
    if not kill.engaged:
        _out("Kill switch déjà retiré.")
        return EXIT_OK
    kill.release()
    _out("Kill switch retiré : les nouveaux ordres sont de nouveau permis.")
    return EXIT_OK


def _confirm_live(banner: str) -> bool:
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    from brotrading.modes import CONFIRM_WORD

    _out(banner)
    return input(f"Tapez {CONFIRM_WORD} pour confirmer : ").strip() == CONFIRM_WORD


def cmd_run(args: argparse.Namespace) -> int:
    from brotrading.app import prepare
    from brotrading.lock import AlreadyRunning, InstanceLock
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
    decision = resolve_mode(config.mode, args.live, os.environ, _confirm_live if args.live else None, details)
    base = data_dir()
    try:
        lock = InstanceLock(lock_path(base)).acquire()
    except AlreadyRunning as exc:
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
    parser = argparse.ArgumentParser(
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
    p.add_argument("--duration", type=float, help="arrêt propre après ce nombre de secondes")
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

    p = sub.add_parser("kill", help="pose le kill switch : plus aucun nouvel ordre")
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
