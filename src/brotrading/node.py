"""Lancement du nœud Nautilus : journal, wallet, plateformes prêtes, plafond du moteur, stratégie, arrêt.

Un seul `LiveNode` par processus. En papier, l'exécution est celle du simulateur (Sandbox), sans
réconciliation ni délai d'arrêt. `--duration` arrête proprement le nœud après ce nombre de secondes ;
sinon il tourne jusqu'à Ctrl+C.

SIGTERM et SIGHUP (POSIX), ou Ctrl+Pause (Windows, SIGBREAK), arrêtent proprement à tout moment du
lancement : reçus avant que le nœud tourne, ils sont notés et le lancement s'arrête là (O-107).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
from pathlib import Path
from typing import TYPE_CHECKING

from brotrading.lock import InstanceLock, LockError, wallet_lock_path
from brotrading.logs import register_secret, setup_logging
from brotrading.research import Research
from brotrading.research.firecrawl import FirecrawlProvider
from brotrading.risk import DailyPnl, KillSwitch
from brotrading.secrets import (
    FIRECRAWL_API_KEY,
    KNOWN_SECRETS,
    SOLANA_KEY,
    WEBHOOK_SECRET,
    SecretStore,
    SecretStoreError,
    env_name,
)
from brotrading.signals import SignalHub
from brotrading.signals.ta import TaProvider
from brotrading.strategies.base import BroServices
from brotrading.venues import VenueContext, preflight

if TYPE_CHECKING:
    from brotrading.app import Prepared
    from brotrading.modes import ModeDecision

EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2
STOP_TIMEOUT_SECS = 30
NAUTILUS_LOG_SPEC = "stdout=Warn;is_colored=false"

log = logging.getLogger("brotrading")


def _load_secrets(store: SecretStore | None) -> dict[str, str]:
    """Enregistre chaque secret présent pour le masquer dans le journal ; rend les adresses du wallet."""
    if store is None:
        return {}
    for name in KNOWN_SECRETS:
        try:
            value = store.get(name)
        except SecretStoreError:
            continue
        if value is not None:
            register_secret(value.get_secret_value())
    from brotrading.wallet import WalletError, load_wallet, parse_solana_secret

    solana = store.get(SOLANA_KEY)
    if solana is not None:
        with contextlib.suppress(WalletError):
            register_secret(str(parse_solana_secret(solana.get_secret_value())))
    try:
        wallet = load_wallet(store)
    except WalletError as exc:
        log.warning("wallet illisible, ignoré : %s", exc)
        return {}
    addresses = {}
    if wallet.solana_address:
        addresses["solana"] = wallet.solana_address
    if wallet.evm_address:
        addresses["evm"] = wallet.evm_address
    return addresses


def _secret(store: SecretStore | None, name: str) -> str | None:
    """Valeur d'un secret (environnement puis coffre) ; l'environnement seul si le coffre manque."""
    if store is None:
        return os.environ.get(env_name(name)) or None
    try:
        value = store.get(name)
    except SecretStoreError:
        return None
    return value.get_secret_value() if value is not None else None


def _start_webhook(config, store: SecretStore | None, hub: SignalHub):
    """Démarre le récepteur des alertes TradingView si la config le demande ; None sinon. Le bot tourne
    dans tous les cas (D-033)."""
    from brotrading.signals.webhook import MIN_SECRET_LENGTH, WebhookServer, is_local_host

    settings = config.tradingview.webhook
    if not settings.enabled:
        return None
    command = f"`brotrading secret set {WEBHOOK_SECRET}`"
    secret = _secret(store, WEBHOOK_SECRET)
    if not secret:
        log.warning(
            "webhook TradingView non démarré : aucun secret. Rangez-en un (au moins %d caractères) avec %s",
            MIN_SECRET_LENGTH, command,
        )
        return None
    register_secret(secret)
    if len(secret) < MIN_SECRET_LENGTH:
        log.warning(
            "webhook TradingView non démarré : secret trop court, il faut au moins %d caractères. "
            "Changez-le avec %s", MIN_SECRET_LENGTH, command,
        )
        return None
    server = WebhookServer(hub=hub, secret=secret, host=settings.host, port=settings.port)
    try:
        server.start()
    except OSError as exc:
        log.error(
            "webhook TradingView non démarré : impossible d'écouter sur %s:%d (%s). "
            "Port déjà pris ? Changez `tradingview.webhook.port`.",
            settings.host, settings.port, exc.strerror or exc,
        )
        return None
    log.info("webhook TradingView à l'écoute sur %s", server.url)
    if not is_local_host(settings.host):
        log.warning(
            "webhook TradingView exposé au réseau (%s) : préférez un tunnel HTTPS vers 127.0.0.1",
            settings.host,
        )
    return server


def _open_store() -> SecretStore | None:
    try:
        return SecretStore()
    except SecretStoreError as exc:
        log.warning("coffre du système indisponible : %s", exc)
        return None


def _build_node(prepared: Prepared, mode: str, ready: list, ctx: VenueContext, services: BroServices):
    from nautilus_trader.common import Environment, LoggerConfig
    from nautilus_trader.live import LiveNode, LiveRiskEngineConfig
    from nautilus_trader.model import StrategyId, TraderId
    from nautilus_trader.trading import StrategyConfig

    config = prepared.config
    environment = Environment.SANDBOX if mode == "paper" else Environment.LIVE
    caps = {}
    for spec in ready:
        for instrument in spec.known_instruments(ctx):
            caps[instrument] = config.risk.max_order_usd
    builder = (
        LiveNode.builder("BroTrading", TraderId(config.trader_id), environment)
        .with_logging(LoggerConfig.from_spec(NAUTILUS_LOG_SPEC))
        .with_risk_engine_config(LiveRiskEngineConfig(max_notional_per_order=caps))
    )
    if mode == "paper":
        builder = builder.with_delay_post_stop_secs(0).with_reconciliation(False)
    for spec in ready:
        builder = spec.install(builder, ctx)
    node = builder.build()
    entry = prepared.strategy
    strategy_config = StrategyConfig(strategy_id=StrategyId(f"{entry.name}-001"))
    node.add_strategy(entry.cls(strategy_config, params=prepared.params, services=services))
    return node


def _stop_signals() -> list[int]:
    names = ("SIGBREAK",) if os.name == "nt" else ("SIGTERM", "SIGHUP")
    return [getattr(signal, name) for name in names if hasattr(signal, name)]


class _StopFlag:
    """Signal d'arrêt reçu hors de la boucle du nœud : noté seulement (rien d'autre dans un gestionnaire)."""

    def __init__(self) -> None:
        self.signum: int | None = None

    def __call__(self, signum: int, _frame: object) -> None:
        self.signum = signum

    def install(self) -> dict[int, object]:
        """Pose ce gestionnaire ; rend les précédents. Hors du fil principal, rien n'est posé."""
        previous: dict[int, object] = {}
        for sig in _stop_signals():
            try:
                previous[sig] = signal.signal(sig, self)
            except (ValueError, OSError):
                continue
        return previous


@contextlib.contextmanager
def _stop_flag():
    flag = _StopFlag()
    previous = flag.install()
    try:
        yield flag
    finally:
        for sig, handler in previous.items():
            with contextlib.suppress(ValueError, OSError, TypeError):
                signal.signal(sig, handler if handler is not None else signal.SIG_DFL)


def _on_stop_signals(loop: asyncio.AbstractEventLoop, stop, flag: _StopFlag) -> None:
    """SIGTERM, SIGHUP (POSIX) ou Ctrl+Pause (Windows, SIGBREAK) : arrêt propre, comme à la fin de
    `--duration`."""

    def request(signum: int | None = None, *_args: object) -> None:
        flag.signum = signum or -1
        loop.call_soon_threadsafe(log.info, "arrêt demandé (signal)")
        loop.call_soon_threadsafe(stop)

    for sig in _stop_signals():
        if os.name == "nt":
            with contextlib.suppress(ValueError, OSError):
                signal.signal(sig, request)
            continue
        with contextlib.suppress(NotImplementedError, RuntimeError, ValueError):
            loop.add_signal_handler(sig, request, sig)


async def _run(node, duration: float | None, flag: _StopFlag) -> None:
    handle = node.handle()
    _on_stop_signals(asyncio.get_running_loop(), handle.stop, flag)
    if flag.signum is not None:
        log.info("arrêt demandé (signal) : le nœud n'est pas lancé")
        return
    task = asyncio.create_task(node.run_async())
    waiters = {task}
    timer = None
    if duration is not None:
        timer = asyncio.create_task(asyncio.sleep(duration))
        waiters.add(timer)
    try:
        done, _ = await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        if task in done:
            task.result()
            return
        log.info("durée atteinte (%g s) : arrêt du nœud", duration)
        handle.stop()
        await asyncio.wait_for(task, STOP_TIMEOUT_SECS)
    finally:
        if timer is not None:
            timer.cancel()


def run_node(prepared: Prepared, decision: ModeDecision, base: Path, duration: float | None = None) -> int:
    with _stop_flag() as flag:
        return _run_node(prepared, decision, base, duration, flag)


def _run_node(
    prepared: Prepared, decision: ModeDecision, base: Path, duration: float | None, flag: _StopFlag
) -> int:
    config = prepared.config
    setup_logging(base, config.log_level)
    for warning in decision.warnings:
        log.warning(warning)
    if decision.mode == "paper":
        log.info("mode papier : aucun ordre réel, exécution simulée en local")
    else:
        for line in (decision.banner or "MODE LIVE : ARGENT RÉEL").splitlines():
            log.warning(line)
    entry = prepared.strategy
    log.info("stratégie : %s (%s)", entry.name, entry.origin)

    store = _open_store()
    addresses = _load_secrets(store)
    for chain, address in addresses.items():
        log.info("wallet %s : %s", chain, address)

    wallet_lock = None
    if decision.mode == "live" and addresses:
        # Le coffre est commun à tous les dossiers de données : un seul bot live par wallet (O-041).
        address = addresses.get("solana") or addresses["evm"]
        try:
            wallet_lock = InstanceLock(wallet_lock_path(address), what=f"ce wallet ({address})").acquire()
        except LockError as exc:
            log.error("%s", exc)
            return EXIT_USAGE
    try:
        return _run_ready(prepared, decision, base, duration, store, addresses, flag)
    finally:
        if wallet_lock is not None:
            wallet_lock.release()


def _run_ready(
    prepared: Prepared,
    decision: ModeDecision,
    base: Path,
    duration: float | None,
    store: SecretStore | None,
    addresses: dict[str, str],
    flag: _StopFlag,
) -> int:
    config = prepared.config
    if flag.signum is not None:
        return _stopped_early()
    ctx = VenueContext(config=config, mode=decision.mode, base=base, store=store)
    ready, excluded = preflight(ctx)
    for name, reason in excluded:
        log.warning("plateforme %s exclue : %s", name, reason)
    if not ready:
        log.error(
            "aucune plateforme activée et prête : activez `venues.fake` pour le mode papier, "
            "ou configurez une plateforme (voir `brotrading config check`)"
        )
        return EXIT_USAGE
    log.info("plateformes actives : %s", ", ".join(spec.name for spec in ready))

    hub = SignalHub()
    research_cfg = config.research
    firecrawl = FirecrawlProvider(
        research_cfg.firecrawl_url,
        api_key=_secret(store, FIRECRAWL_API_KEY),
        timeout_secs=research_cfg.timeout_secs,
    )
    services = BroServices(
        mode=decision.mode,
        risk=config.risk,
        kill=KillSwitch(base),
        pnl=DailyPnl(base, keep_positions=decision.mode == "live"),
        hub=hub,
        wallet_addresses=addresses,
        data_dir=base,
        declared=tuple(instrument for spec in ready for instrument in spec.known_instruments(ctx)),
        ta=TaProvider.from_config(config.tradingview.ta),
        research=Research(firecrawl, hub, max_parallel=research_cfg.max_parallel),
    )
    try:
        return _run_services(prepared, decision, duration, flag, ctx, ready, services, store)
    finally:
        services.ta.close()
        services.research.close()


def _run_services(
    prepared: Prepared,
    decision: ModeDecision,
    duration: float | None,
    flag: _StopFlag,
    ctx: VenueContext,
    ready: list,
    services: BroServices,
    store: SecretStore | None,
) -> int:
    config = prepared.config
    if flag.signum is not None:
        return _stopped_early()
    try:
        node = _build_node(prepared, decision.mode, ready, ctx, services)
    except Exception as exc:
        log.error("démarrage impossible : %s: %s", type(exc).__name__, exc)
        log.debug("détail", exc_info=True)
        return EXIT_ERROR
    webhook = _start_webhook(config, store, services.hub)
    if duration is None:
        log.info("BroTrading tourne. Ctrl+C pour arrêter ; `brotrading kill` pour couper les ordres.")
    try:
        asyncio.run(_run(node, duration, flag))
    except KeyboardInterrupt:
        log.info("arrêt demandé (Ctrl+C)")
    except Exception as exc:
        log.error("le nœud s'est arrêté sur une erreur : %s: %s", type(exc).__name__, exc)
        log.debug("détail", exc_info=True)
        log.info("arrêt après erreur")
        return EXIT_ERROR
    finally:
        flag.install()  # la boucle a rendu ses gestionnaires : un signal pendant la fermeture reste noté
        if webhook is not None:
            webhook.stop()
    with contextlib.suppress(Exception):
        node.dispose()
    log.info("arrêt propre")
    return EXIT_OK


def _stopped_early() -> int:
    log.info("arrêt demandé (signal) avant le lancement du nœud")
    log.info("arrêt propre")
    return EXIT_OK
