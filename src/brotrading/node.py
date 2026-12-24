"""Lancement du nœud Nautilus : journal, wallet, plateformes prêtes, plafond du moteur, stratégie, arrêt.

Un seul `LiveNode` par processus. En papier, l'exécution est celle du simulateur (Sandbox), sans
réconciliation, avec 1 s d'après-arrêt pour les accusés des annulations faites à l'arrêt (D-041).
`--duration` arrête proprement le nœud après ce nombre de secondes ; sinon il tourne jusqu'à Ctrl+C.
L'arrêt attend au plus `STOP_TIMEOUT_SECS` : de quoi couvrir le délai d'après-arrêt puis la déconnexion
des clients les plus lents (Polymarket en live : 30 s et 30 s), avec une marge (D-040, M-4).

SIGTERM et SIGHUP (POSIX), ou Ctrl+Pause (Windows, SIGBREAK), arrêtent proprement à tout moment du
lancement : reçus avant que le nœud tourne, ils sont notés et le lancement s'arrête là (O-107).

À la demande d'arrêt, le webhook TradingView cesse d'accepter (503) avant l'arrêt du nœud : aucune alerte
n'est acceptée puis perdue pendant l'arrêt. Les alertes restées en file sont comptées au journal (D-037).

Coffre du système absent ou en panne : le bot tourne avec les secrets des variables d'environnement
`BROTRADING_<NOM>`, chacun enregistré au masque du journal.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
from pathlib import Path
from typing import TYPE_CHECKING

from brotrading.llm import Budget, FoundryClaude
from brotrading.lock import InstanceLock, LockError, wallet_lock_path
from brotrading.logs import register_secret, setup_logging
from brotrading.research import Research
from brotrading.research.firecrawl import FirecrawlProvider
from brotrading.risk import DailyPnl, KillSwitch
from brotrading.secrets import (
    AZURE_FOUNDRY_API_KEY,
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
from brotrading.stopping import STOPPING
from brotrading.strategies.base import BroServices
from brotrading.updown.rounds import RoundBoard
from brotrading.venues import VenueContext, preflight
from brotrading.venues.polymarket import TIMEOUT_SECS as POLYMARKET_STOP_SECS

if TYPE_CHECKING:
    from brotrading.app import Prepared
    from brotrading.modes import ModeDecision

EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2
# Délai d'après-arrêt puis délai de déconnexion les plus longs posés sur le constructeur du nœud (Polymarket
# en live, `with_delay_post_stop_secs` et `with_timeout_disconnection_secs` ; 10 s chacun par défaut chez
# Nautilus), plus une marge : l'arrêt par `--duration` n'est jamais coupé avant la déconnexion des clients.
STOP_MARGIN_SECS = 30
STOP_TIMEOUT_SECS = 2 * POLYMARKET_STOP_SECS + STOP_MARGIN_SECS
PAPER_POST_STOP_SECS = 1
NAUTILUS_LOG_SPEC = "stdout=Warn;is_colored=false"

log = logging.getLogger("brotrading")


def _load_secrets(store: SecretStore | None) -> dict[str, str]:
    """Enregistre chaque secret présent (coffre ou environnement) pour le masquer dans le journal ; rend les
    adresses du wallet. Un coffre en panne n'arrête pas le bot : l'environnement seul est lu."""
    from brotrading.wallet import WalletError, load_wallet, parse_solana_secret

    failure = None
    for name in KNOWN_SECRETS:
        try:
            _read_secret(store, name)
        except SecretStoreError as exc:
            failure = failure or exc
    if failure is not None:
        log.warning("%s", failure)
    solana = _secret(store, SOLANA_KEY)
    if solana is not None:
        with contextlib.suppress(WalletError):
            register_secret(str(parse_solana_secret(solana)))
    if store is None:
        return {}
    try:
        wallet = load_wallet(store)
    except WalletError as exc:
        log.warning("wallet illisible, ignoré : %s", exc)
        return {}
    except SecretStoreError:
        return {}  # coffre en panne, déjà signalé
    addresses = {}
    if wallet.solana_address:
        addresses["solana"] = wallet.solana_address
    if wallet.evm_address:
        addresses["evm"] = wallet.evm_address
    return addresses


def _read_secret(store: SecretStore | None, name: str) -> str | None:
    """Valeur d'un secret (environnement puis coffre ; l'environnement seul si le coffre manque),
    enregistrée au masque du journal. Lève `SecretStoreError` si le coffre est en panne et que
    l'environnement ne l'a pas."""
    if store is None:
        value = os.environ.get(env_name(name)) or None
    else:
        found = store.get(name)
        value = found.get_secret_value() if found is not None else None
    register_secret(value)
    return value


def _secret(store: SecretStore | None, name: str) -> str | None:
    """Comme `_read_secret`, mais un coffre en panne vaut « secret absent »."""
    try:
        return _read_secret(store, name)
    except SecretStoreError:
        return None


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
    if len(secret.strip()) < MIN_SECRET_LENGTH:
        log.warning(
            "webhook TradingView non démarré : secret trop court, il faut au moins %d caractères. "
            "Changez-le avec %s", MIN_SECRET_LENGTH, command,
        )
        return None
    try:
        server = WebhookServer(hub=hub, secret=secret, host=settings.host, port=settings.port)
        server.start()
    except ValueError as exc:
        log.error("webhook TradingView non démarré : %s", exc)
        return None
    except OSError as exc:
        log.error(
            "webhook TradingView non démarré : impossible d'écouter sur %s:%d (%s). "
            "Port déjà pris ? Changez `tradingview.webhook.port`.",
            settings.host, settings.port, exc.strerror or exc,
        )
        return None
    log.info("webhook TradingView à l'écoute sur %s", server.url)
    log.info("alertes TradingView : essai en papier seulement, le mode réel les refuse")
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
        # 1 s d'après-arrêt (le minimum entier) : à l'échéance, Nautilus cesse de traiter les événements ;
        # à 0, l'accusé d'une annulation faite à l'arrêt pouvait manquer : ordre resté PENDING_CANCEL (D-041).
        builder = builder.with_delay_post_stop_secs(PAPER_POST_STOP_SECS).with_reconciliation(False)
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


class StopTimeout(Exception):
    """Le nœud ne s'est pas arrêté dans `STOP_TIMEOUT_SECS` après la fin de `--duration`."""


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


async def _run(node, duration: float | None, flag: _StopFlag, before_stop=None) -> None:
    """Fait tourner le nœud. À la demande d'arrêt (durée atteinte ou signal), juste avant l'arrêt du nœud,
    et à toute sortie (Ctrl+C, nœud arrêté de lui-même) : le drapeau `STOPPING` est levé, puis `before_stop`
    est appelé (le webhook y cesse d'accepter les alertes). Le nœud ne prévient la stratégie qu'ensuite :
    sans le drapeau, un ordre prêt entre les deux partait encore (U-D16)."""
    handle = node.handle()

    def stopping() -> None:
        STOPPING.set()
        if before_stop is not None:
            with contextlib.suppress(Exception):
                before_stop()

    def stop() -> None:
        stopping()
        handle.stop()

    _on_stop_signals(asyncio.get_running_loop(), stop, flag)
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
        stop()
        try:
            await asyncio.wait_for(task, STOP_TIMEOUT_SECS)
        except TimeoutError:
            raise StopTimeout from None
    finally:
        stopping()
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
    STOPPING.clear()
    if flag.signum is not None:
        return _stopped_early()
    if decision.mode == "live" and config.tradingview.webhook.enabled:
        log.error(
            "mode réel refusé : TradingView sert à valider BroTrading, jamais à le faire trader. Mettez "
            "`tradingview.webhook.enabled: false` (docs/VALIDATION_TRADINGVIEW.md)"
        )
        return EXIT_USAGE
    refusal = prepared.strategy.cls.check_start(decision.mode, prepared.params, config, base)
    if refusal:
        log.error("stratégie %s : %s", prepared.strategy.name, refusal)
        return EXIT_USAGE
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
    if firecrawl.key_problem:
        log.warning("%s", firecrawl.key_problem)
    services = BroServices(
        mode=decision.mode,
        risk=config.risk,
        kill=KillSwitch(base),
        pnl=DailyPnl(base, keep_positions=decision.mode == "live"),
        hub=hub,
        wallet_addresses=addresses,
        data_dir=base,
        declared=tuple(instrument for spec in ready for instrument in spec.known_instruments(ctx)),
        ta=TaProvider.from_config(config.ta),
        research=Research(firecrawl, hub, max_parallel=research_cfg.max_parallel),
        llm=FoundryClaude(
            config.llm,
            _secret(store, AZURE_FOUNDRY_API_KEY),
            Budget(base / "updown" / "llm", config.llm.max_usd_per_day),
        ),
        rounds=ctx.extras.setdefault("rounds", RoundBoard()),
        strategy_name=prepared.strategy.name,
    )
    try:
        return _run_services(prepared, decision, duration, flag, ctx, ready, services, store)
    finally:
        try:
            services.ta.close()
        finally:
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
    # Arrêt demandé pendant la construction du nœud : le webhook n'est pas démarré (m-6).
    webhook = _start_webhook(config, store, services.hub) if flag.signum is None else None
    if duration is None:
        log.info("BroTrading tourne. Ctrl+C pour arrêter ; `brotrading kill` pour couper les ordres.")
    try:
        asyncio.run(_run(node, duration, flag, webhook.stop_accepting if webhook is not None else None))
    except KeyboardInterrupt:
        log.info("arrêt demandé (Ctrl+C)")
    except StopTimeout:
        log.error(
            "le nœud ne s'est pas arrêté dans les %d s prévues : arrêt interrompu, déconnexion des "
            "plateformes non garantie ; vérifiez vos ordres sur les plateformes",
            STOP_TIMEOUT_SECS,
        )
        log.info("arrêt après erreur")
        return EXIT_ERROR
    except Exception as exc:
        log.error("le nœud s'est arrêté sur une erreur : %s: %s", type(exc).__name__, exc)
        log.debug("détail", exc_info=True)
        log.info("arrêt après erreur")
        return EXIT_ERROR
    finally:
        flag.install()  # la boucle a rendu ses gestionnaires : un signal pendant la fermeture reste noté
        if webhook is not None:
            webhook.stop()
            _report_undelivered(services.hub)
    with contextlib.suppress(Exception):
        node.dispose()
    log.info("arrêt propre")
    return EXIT_OK


def _report_undelivered(hub: SignalHub | None) -> None:
    """Alertes acceptées mais jamais livrées à la stratégie (arrêt, ou stratégie suspendue) : comptées au
    journal à l'arrêt."""
    left = hub.pending_signals() if hub is not None else 0
    if left:
        log.warning(
            "webhook TradingView : %d alerte(s) non livrée(s) à la stratégie (arrêt du bot ou stratégie "
            "suspendue)", left,
        )


def _stopped_early() -> int:
    log.info("arrêt demandé (signal) avant le lancement du nœud")
    log.info("arrêt propre")
    return EXIT_OK
