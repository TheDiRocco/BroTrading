"""Ligne de commande `brotrading`."""

from __future__ import annotations

import argparse
import sys

from brotrading import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brotrading",
        description="Bot de trading multi-plateformes (Jupiter, Jupiter Prediction, Polymarket, Kalshi).",
    )
    parser.add_argument("--version", action="version", version=f"brotrading {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(sys.argv[1:] if argv is None else argv)
    parser.print_help()
    return 0
