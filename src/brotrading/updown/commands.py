"""Commandes `brotrading updown` : `init`, `check`, `report` et `replay`. Aucune ne passe d'ordre."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

from brotrading import net
from brotrading.llm import Budget, FoundryClaude
from brotrading.secrets import AZURE_FOUNDRY_API_KEY, JUPITER_API_KEY, SOLANA_KEY
from brotrading.updown import clock
from brotrading.updown.consult import consult
from brotrading.updown.decision import LLM, choices, fee_usd
from brotrading.updown.fair import SETTLE_START
from brotrading.updown.flow import flow_path, recorded
from brotrading.updown.ledger import Ledger, LedgerError
from brotrading.updown.prices import DataError, PriceFeed
from brotrading.updown.proof import report
from brotrading.updown.rounds import ROUND_SECS, Quotes, Round, parse_rounds, read_book
from brotrading.updown.snapshot import SCHEMA, SYSTEM

if TYPE_CHECKING:
    from brotrading.config import BroConfig
    from brotrading.strategies.builtin.updown import UpDownParams

Say = Callable[[str], None]
API = "https://api.jup.ag/prediction/v1"
EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2

EXAMPLE = """\
# BroTrading : SOL Up ou Down, 15 minutes, chez Jupiter. Mode d'emploi : docs/UPDOWN.md
# Aucun secret ici : `brotrading secret set azure_foundry_api_key` range la clé dans le coffre de Windows.

mode: paper                  # paper = simulation. live = argent réel, refusé tant que rien n'est prouvé
strategy: updown

strategies:
  updown:
    stake_usd: 5             # mise par pari ; 5 USD est le minimum de Jupiter
    max_bets_per_day: 12
    require_proof: true      # false : passer en réel sans preuve d'avantage, à vos risques

risk:
  max_order_usd: 5
  max_daily_loss_usd: 25

venues:
  jupiter_predict:
    enabled: true
    series: [sol-15m]
    poll_secs: 2

# Modèle Claude déployé dans Microsoft Foundry (portail ai.azure.com : ressource, puis déploiement).
llm:
  resource: ""               # nom de la ressource, ou son adresse https://<nom>.services.ai.azure.com
  deployment: ""             # nom que vous avez donné au déploiement
  effort: medium             # low, medium, high ; null si le modèle refuse ce réglage
  max_usd_per_day: 5
  usd_per_mtok_in: 4         # prix du modèle, en dollars par million de jetons
  usd_per_mtok_out: 20
"""


class Problem(Exception):
    """Ce qui empêche la commande d'aller plus loin, en une phrase."""


def _fr(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _percent(value: float) -> str:
    return f"{value * 100:.0f} %"


def init(path: Path, force: bool, out: Say, err: Say) -> int:
    if path.exists() and not force:
        err(f"erreur : {path} existe déjà (`--force` pour l'écraser)")
        return EXIT_USAGE
    path.write_text(EXAMPLE, encoding="utf-8")
    out(f"configuration écrite : {path} (mode papier)")
    out(f"Suite : remplissez `llm`, rangez la clé avec `brotrading secret set {AZURE_FOUNDRY_API_KEY}`,")
    out(f"puis essayez : brotrading updown check --config {path}")
    return EXIT_OK


# --- préparation commune ------------------------------------------------------------------------------


def _params(config: BroConfig) -> UpDownParams:
    from brotrading.strategies.registry import get, validate_params

    return validate_params(get("updown"), config.strategies.get("updown"))  # type: ignore[return-value]


def _secrets() -> Callable[[str], str | None]:
    """Lecteur de secrets (environnement, puis coffre) ; chaque valeur lue passe au masque de l'affichage."""
    from brotrading.logs import register_secret
    from brotrading.secrets import SecretStore, SecretStoreError

    def read(name: str) -> str | None:
        try:
            found = SecretStore().get(name)
        except SecretStoreError as exc:
            raise Problem(str(exc)) from None
        value = found.get_secret_value() if found is not None else None
        register_secret(value)
        return value

    return read


def _llm(config: BroConfig, base: Path, budget: Budget | None = None) -> FoundryClaude:
    llm = FoundryClaude(
        config.llm,
        _secrets()(AZURE_FOUNDRY_API_KEY),
        budget or Budget(base / "updown" / "llm", config.llm.max_usd_per_day),
    )
    problem = llm.problem()
    if problem:
        raise Problem(problem)
    return llm


def _get(path: str, params: dict[str, str] | None = None) -> Any:
    try:
        with net.client(API, timeout=10) as client:
            response = client.get(path, params=params)
        if response.status_code == 200:
            return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise Problem(f"Jupiter injoignable ({type(exc).__name__})") from None
    raise Problem(f"Jupiter répond HTTP {response.status_code}")


def current_round(now: float) -> Round:
    """Le tour SOL 15 min en cours, lu sans clé. Lève `Problem` s'il n'y en a pas."""
    body = _get("/events/crypto/timed", {"subcategory": "sol", "tags": "15m"})
    rounds, problems = parse_rounds(body.get("data") or [] if isinstance(body, dict) else [])
    found = next((r for r in rounds if r.start <= now < r.end), None)
    if found is None:
        raise Problem(problems[0] if problems else "aucun tour SOL de 15 min en cours chez Jupiter")
    return found


# --- check --------------------------------------------------------------------------------------------


def check(config: BroConfig, base: Path, *, order: bool, out: Say, err: Say) -> int:
    """Tout ce que fait un tour, une fois, sans rien acheter."""
    try:
        return _check(config, base, order, out)
    except (Problem, DataError) as exc:
        err(f"arrêt : {exc}")
        return EXIT_ERROR


def _check(config: BroConfig, base: Path, order: bool, out: Say) -> int:
    from brotrading.strategies.builtin.updown import rule_of

    now = clock.now()
    elapsed = now % ROUND_SECS
    if elapsed > SETTLE_START - 60:
        raise Problem(f"le tour se termine : relancez au prochain tour, dans {ROUND_SECS - elapsed:.0f} s")
    found, rule = current_round(now), rule_of(_params(config))
    out(f"tour trouvé : Up = {found.up}, Down = {found.down}, commencé il y a {elapsed:.0f} s")
    quotes = read_book(_get(f"/orderbook/{found.up}"), config.risk.max_order_usd, now)
    if quotes is None:
        raise Problem("carnet vide ou illisible : aucun prix")
    down = _fr(quotes.ask_down) if quotes.ask_down else "introuvable"
    out(f"prix : Up {_fr(quotes.bid)} à la vente, {_fr(quotes.ask)} à l'achat ; Down à l'achat {down}")
    view = PriceFeed().fetch(now)
    from brotrading.updown.snapshot import build

    snapshot = build(found.start, now, view, quotes, rule.fee_rate)
    out(f"données : {view.source}, SOL {_fr(view.price['SOL'])} $, juste valeur {_percent(snapshot.fair)}")
    reply, model = consult(_llm(config, base), snapshot)
    if "p_up" not in reply:
        raise Problem(f"LLM : {reply['error']}")
    cost, delay = _fr(reply["cost_usd"], 3), _fr(reply["latency_secs"], 1)
    out(f"modèle : {model}, réponse en {delay} s, coût {cost} $")
    out(f"avis : marché {_percent(snapshot.market)}, LLM {_percent(reply['p_up'])} ({reply['confidence']})")
    for reason in reply["reasons"]:
        out(f"  · {reason}")
    choice = choices(rule, snapshot, reply["p_up"], None, quotes)[LLM]
    out(
        f"décision : {'achat ' + choice.side.capitalize() if choice.side else 'abstention'} ({choice.reason})"
    )
    if order:
        _dry_order(found, choice.side or "up", quotes, rule.stake_usd, rule.fee_rate, out)
    out("Tout répond. Ceci est un essai : aucun ordre n'est parti.")
    return EXIT_OK


def _dry_order(found: Round, side: str, quotes: Quotes, stake: float, fee_rate: float, out: Say) -> None:
    """Fait construire un ordre par Jupiter pour lire ses frais et son prix plafond. Jamais signé, jamais
    envoyé : sans signature, il n'engage rien."""
    from brotrading.venues.jupiter_predict.instruments import USDC
    from brotrading.wallet import WalletError, parse_solana_secret

    read = _secrets()
    raw, key = read(SOLANA_KEY), read(JUPITER_API_KEY)
    if not raw or not key:
        raise Problem(
            "`--order` demande le wallet (`brotrading wallet import --solana`) et la clé jupiter_api_key"
        )
    try:
        owner = str(parse_solana_secret(raw).pubkey())
    except WalletError as exc:
        raise Problem(str(exc)) from None
    payload = {
        "ownerPubkey": owner, "marketId": found.market(side), "isYes": True, "isBuy": True,
        "depositAmount": str(round(stake * 1e6)), "depositMint": USDC.mint,
    }  # fmt: skip
    try:
        with net.client(API, headers={"x-api-key": key}, timeout=15) as client:
            response = client.post("/orders", json=payload)
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise Problem(f"Jupiter n'a pas construit l'ordre ({type(exc).__name__})") from None
    if response.status_code != 200:
        raise Problem(f"Jupiter refuse l'ordre : HTTP {response.status_code} {json.dumps(body)[:200]}")
    details = body.get("order") or {}
    ask = quotes.ask_of(side) or 0.0
    expected = fee_usd(stake / ask, ask, fee_rate) if ask else 0.0
    out(f"ordre construit pour {side.capitalize()}, jamais signé ni envoyé :")
    fees = _micro(details.get("estimatedTotalFeeUsd"))
    out(f"  frais annoncés par Jupiter : {fees} $ (notre grille : {_fr(expected)} $)")
    out(f"  prix plafond {_micro(details.get('maxBuyPriceUsd'), 4)} pour un prix demandé de {_fr(ask, 4)}")


def _micro(value: Any, digits: int = 2) -> str:
    try:
        return _fr(int(value) / 1e6, digits)
    except (TypeError, ValueError):
        return "?"


# --- report et replay -----------------------------------------------------------------------------------


def show_report(config: BroConfig, base: Path, out: Say, err: Say) -> int:
    from brotrading.strategies.builtin.updown import ledger_path, settings_key

    settings, live = settings_key(_params(config), config.llm.label), ledger_path(base, "live")
    try:
        paper = Ledger(ledger_path(base, "paper"))
        out(report(paper, settings))
        played = [paper]
        if live.exists():
            out("\n--- ARGENT RÉEL")
            played.append(Ledger(live))
            out(report(played[-1], settings, footer=None))
    except LedgerError as exc:
        err(f"erreur : {exc}")
        return EXIT_ERROR
    decided = {start for ledger in played for start, record in ledger.rounds.items() if record.decision}
    if flow_path(base).exists():
        out(f"\nflux de SOL enregistrés pour {recorded(flow_path(base), decided)} tours sur {len(decided)}")
    return EXIT_OK


def replay(
    config: BroConfig, base: Path, *, rounds: int, max_usd: float, yes: bool, out: Say, err: Say
) -> int:
    from brotrading.strategies.builtin.updown import rule_of, settings_key
    from brotrading.updown.replay import DECIDE_AT, History, drawn, run

    params = _params(config)
    settings, rule = settings_key(params, config.llm.label), rule_of(params)
    try:
        llm = _llm(config, base, Budget(None, max_usd))
        history = History.load()
        ledger = Ledger(base / "updown" / f"replay-{settings}.jsonl", sync=False)
    except (Problem, LedgerError) as exc:
        err(f"arrêt : {exc}")
        return EXIT_ERROR
    if params.decide_at_secs != DECIDE_AT:
        out(
            f"note : les tours livrés sont lus à {DECIDE_AT} s, "
            f"pas à decide_at_secs = {params.decide_at_secs}"
        )
    chosen = drawn(history, rounds)
    todo = [past for past in chosen if not ledger.decided(past.start)]
    if todo:
        size = len(SYSTEM) + len(json.dumps(SCHEMA)) + len(history.snapshot(todo[0], rule.fee_rate).text())
        cost = llm.typical_cost(size) * len(todo)
        out(f"{len(todo)} appels, environ {max(round(cost), 1)} $ facturés par Azure, arrêt à {max_usd:g} $")
        if not yes and not _agreed():
            err("rien n'est lancé : relancez avec --yes pour accepter")
            return EXIT_USAGE
        reason = run(history, todo, llm, rule, settings, ledger, out)
        if reason:
            err(f"arrêt : {reason}")
            if not ledger.rounds:
                return EXIT_ERROR
    out(report(ledger, settings, footer="replay"))
    return EXIT_OK


def _agreed() -> bool:
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    try:
        return input("Continuer ? [o/N] ").strip().lower() in ("o", "oui")
    except (EOFError, KeyboardInterrupt):
        return False
