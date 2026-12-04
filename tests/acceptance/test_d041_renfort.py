"""D-041 : en papier, les annulations envoyées à l'arrêt sont accusées avant la fin du nœud.

Contrat testé (registre, D-041) : à la fin de `--duration`, BroTrading annule les ordres ouverts de la
stratégie (D-036 B, D-040 m-7) ; en papier comme en live, le nœud laisse aux accusés de ces annulations le
temps d'arriver avant de couper les clients. Un accusé qui arrive 0,3 s après l'annulation (plateforme un peu
lente, machine chargée) est pris en compte : aucun ordre « Residual » (PENDING_CANCEL) au journal de
Nautilus, l'ordre est clos (ANNULE), l'arrêt est propre, code 0.

Banc : un nœud papier FAKE en sous-processus, avec la doublure `tests/fixtures/fake/fake_d041.py` (exécution
qui accepte tout de suite et accuse une annulation 0,3 s plus tard) ; le délai d'après-arrêt est celui que
pose BroTrading en papier, la doublure n'y touche pas.

Aucun appel réseau, aucune clé.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

FAKE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "fake"
sys.path.insert(0, str(FAKE_DIR))

from fake_d041 import read_journal  # noqa: E402

SHUTDOWN = re.compile(r"arrêt : annulation de (\d+) ordre\(s\)", re.IGNORECASE)
FAKE = "DEMO/USD.FAKE"
CANCEL_ACK_SECS = 0.3

REPOS = '''\
from brotrading.strategies import BroStrategy

FAKE = "DEMO/USD.FAKE"


class Repos(BroStrategy):
    name = "repos"

    def on_start(self):
        self.posed = False
        self.watch(FAKE)

    def on_quote(self, quote):
        if not self.posed:
            self.posed = True
            print("POSE", self.limit(FAKE, "BUY", 0.02, 50.0).ok, flush=True)

    def on_order_accepted(self, event):
        print("ACCEPTE", event.client_order_id, flush=True)

    def on_order_canceled(self, event):
        print("ANNULE", event.client_order_id, flush=True)
'''


@pytest.fixture
def slow_cancel_run(bro_home, run_py, tmp_path):
    def _run(duration: float) -> tuple[int, str, list[dict]]:
        (tmp_path / "strategies").mkdir(exist_ok=True)
        (tmp_path / "strategies" / "repos.py").write_text(REPOS, encoding="utf-8")
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(
            "mode: paper\nstrategy: repos\nrisk:\n  max_order_usd: 20\n"
            "paper:\n  starting_balance_usd: 1000\n"
            "venues:\n  fake:\n    enabled: true\n    interval_ms: 250\n",
            encoding="utf-8",
        )
        journal = tmp_path / "fake_exec.jsonl"
        argv = ["run", "--config", str(cfg), "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(FAKE_DIR)!r})\n"
            "from fake_d041 import install_slow_cancel\n"
            f"install_slow_cancel({str(journal)!r}, {CANCEL_ACK_SECS!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        result = run_py(script, timeout=150)
        return result.code, result.text, read_journal(journal)

    return _run


def test_cancel_sent_at_stop_is_acknowledged_before_the_paper_node_ends(slow_cancel_run):
    code, text, entries = slow_cancel_run(4)
    tail = text[-6000:]
    assert code == 0, tail
    assert "POSE True" in text, tail
    submitted = [e["coid"] for e in entries if e["kind"] == "submit"]
    assert len(submitted) == 1, entries
    coid = submitted[0]
    assert f"ACCEPTE {coid}" in text, f"l'ordre n'était pas au repos avant l'arrêt\n{tail}"
    assert [int(m.group(1)) for m in SHUTDOWN.finditer(text)] == [1], tail
    assert text.index("durée atteinte") < SHUTDOWN.search(text).start(), tail
    assert any(e["kind"] in ("cancel", "cancel_all") and e["coid"] == coid for e in entries), entries
    residual = [line for line in text.splitlines() if "Residual" in line]
    assert residual == [], (
        "annulation envoyée à l'arrêt, accusé jamais pris en compte (ordre resté PENDING_CANCEL)\n"
        + "\n".join(residual)
    )
    assert any(e["kind"] == "cancel_ack" and e["coid"] == coid for e in entries), (
        f"accusé d'annulation jamais envoyé avant la déconnexion : {entries}"
    )
    assert "arrêt propre" in text, tail
    assert "Traceback" not in text, tail
