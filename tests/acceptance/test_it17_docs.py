"""IT-17 (lot 8, CA-11, CA-12) : la documentation suffit pour installer et lancer BroTrading sur Windows.

- `README.md` en français couvre : installation Windows (`scripts/install.ps1`, Python 3.13,
  `uv sync --locked`), mode papier, changement de stratégie, wallet Phantom, passage en live (trois
  consentements), kill switch, TradingView (webhook avec tunnel HTTPS, analyse technique), recherche
  Firecrawl, `doctor` et les sondes, et les limites connues.
- Chaque commande `brotrading …` citée existe ; chaque secret cité est un nom connu ; chaque config
  complète citée est valide ; l'exemple de stratégie maison du README tourne vraiment en papier.
- Matrice API > CLI > MCP par plateforme, avec la CLI `jup` et le MCP `mcp.jup.ag` cités.
- Renvoi à l'audit open source et à la base retenue (NautilusTrader).
- `scripts/install.ps1` existe et installe par `uv sync --locked` en Python 3.13.
"""

from __future__ import annotations

import re
import shlex
import textwrap
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
INSTALL = ROOT / "scripts" / "install.ps1"

FENCE = re.compile(r"```([A-Za-z0-9_-]*)[^\n]*\n(.*?)```", re.S)


def _readme() -> str:
    assert README.exists(), "README.md absent"
    text = README.read_text(encoding="utf-8")
    assert len(text) > 3000, "README.md trop court pour guider une installation"
    return text


def _blocks(lang: str | None = None) -> list[str]:
    found = []
    for tag, body in FENCE.findall(_readme()):
        if lang is None or tag.lower() == lang:
            found.append(body)
    return found


def _commands() -> list[list[str]]:
    """Commandes `brotrading …` des blocs de code (préfixe `uv run` accepté), découpées en mots."""
    commands = []
    for body in _blocks():
        for raw in body.splitlines():
            line = raw.strip()
            if line.startswith("uv run "):
                line = line[len("uv run "):]
            if not line.startswith("brotrading "):
                continue
            line = line.split(" #", 1)[0]
            try:
                words = shlex.split(line, posix=True)
            except ValueError:
                words = line.split()
            commands.append(words[1:])
    return commands


def _section(text: str, title_words: tuple[str, ...]) -> str:
    """Texte d'une section de titre `#…` contenant l'un des mots, jusqu'au titre de même niveau."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"(#+)\s+(.*)", line)
        if match and any(word in match.group(2).lower() for word in title_words):
            level = len(match.group(1))
            body = []
            for other in lines[index + 1:]:
                deeper = re.match(r"(#+)\s+", other)
                if deeper and len(deeper.group(1)) <= level:
                    break
                body.append(other)
            return "\n".join(body)
    return ""


# --- Langue et couverture ------------------------------------------------------------------------


def test_readme_is_written_in_french():
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿœ']+", _readme().lower())
    french = sum(words.count(w) for w in ("les", "des", "une", "pour", "est", "avec", "dans", "vous"))
    english = sum(words.count(w) for w in ("the", "and", "with", "your", "this", "you"))
    assert french > 60, french
    assert english * 5 < french, (french, english)


@pytest.mark.parametrize(
    "words",
    [
        ("installation",),
        ("papier",),
        ("stratégie",),
        ("phantom", "wallet"),
        ("live",),
        ("kill",),
        ("tradingview",),
        ("firecrawl", "recherche"),
        ("doctor", "diagnostic"),
        ("limites connues",),
        ("matrice",),
    ],
    ids=lambda words: words[0],
)
def test_readme_has_a_section_for_each_topic(words):
    assert _section(_readme(), words).strip(), f"aucune section de titre contenant {words}"


def test_windows_installation_is_described():
    text = _readme()
    install = _section(text, ("installation",))
    assert "install.ps1" in install
    assert "ExecutionPolicy" in install  # PowerShell refuse un script non signé sans ce réglage
    assert "3.13" in install
    assert "uv sync --locked" in text
    assert INSTALL.exists(), "scripts/install.ps1 absent"
    script = INSTALL.read_text(encoding="utf-8")
    assert "uv sync --locked" in script
    assert "3.13" in script
    assert "brotrading" in script.lower()


# --- Commandes, secrets et configs cités ---------------------------------------------------------

EXPECTED_COMMANDS = {
    ("init",), ("config", "check"), ("run",), ("strategies", "list"), ("wallet", "import"),
    ("wallet", "show"), ("secret", "set"), ("markets",), ("kill",), ("unkill",),
    ("polymarket", "setup"), ("doctor",), ("probe", "kalshi"), ("probe", "polymarket"),
}


def _head(words: list[str]) -> tuple[str, ...]:
    head = []
    for word in words:
        if word.startswith(("-", "<", "[", "{")) or len(head) == 2:
            break
        head.append(word)
    return tuple(head)


def test_every_documented_command_exists(cli):
    commands = _commands()
    assert len(commands) >= 15, f"{len(commands)} commandes citées"
    heads = {_head(words) for words in commands}
    for expected in EXPECTED_COMMANDS:
        documented = any(head[: len(expected)] == expected for head in heads)
        assert documented, f"commande non documentée : {expected}"
    for head in sorted(heads):
        result = cli(*head, "--help")
        assert result.code == 0, f"`brotrading {' '.join(head)}` n'existe pas : {result.text[-500:]}"


def test_documented_secret_names_are_known():
    from brotrading.secrets import KNOWN_SECRETS

    names = [words[2] for words in _commands() if words[:2] == ["secret", "set"] and len(words) > 2]
    assert len(names) >= 4, names
    for name in names:
        assert name in KNOWN_SECRETS, f"secret inconnu dans le README : {name}"


def test_complete_configs_in_readme_are_valid_and_paper_first():
    from brotrading.config import BroConfig

    complete = []
    for body in _blocks("yaml"):
        data = yaml.safe_load(body)
        if isinstance(data, dict) and "strategy" in data:
            complete.append(data)
            BroConfig(**data)  # lève si la config citée est invalide
    assert complete, "aucune config complète (avec `strategy:`) dans le README"
    assert complete[0].get("mode", "paper") == "paper", "la première config citée doit être en papier"


def test_example_config_written_by_init_is_paper_and_valid(bro_home, cli, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    assert cli("init", "--config", str(cfg)).code == 0
    assert yaml.safe_load(cfg.read_text(encoding="utf-8"))["mode"] == "paper"
    result = cli("config", "check", "--config", str(cfg))
    assert result.code == 0, result.text


# --- Live, kill switch, limites --------------------------------------------------------------------


def test_live_section_names_the_three_consents():
    from brotrading.modes import CONFIRM_WORD, CONSENT_ENV

    live = _section(_readme(), ("live",))
    assert "mode: live" in live
    assert "--live" in live
    assert CONFIRM_WORD in live and CONSENT_ENV in live


def test_kill_switch_section():
    kill = _section(_readme(), ("kill",))
    assert "brotrading kill" in kill and "--flatten" in kill and "brotrading unkill" in kill


def test_known_limits_are_stated():
    limits = _section(_readme(), ("limites connues",)).lower()
    for needle in ("console", "tunnel", "non officiel", "plafond", "papier"):
        assert needle in limits, f"limite non dite : {needle}"


def test_tradingview_section_explains_the_tunnel_and_the_alert_message():
    tv = _section(_readme(), ("tradingview",))
    assert "/webhook/tradingview" in tv
    assert "tunnel" in tv.lower() and "https" in tv.lower()
    assert "tradingview_webhook_secret" in tv
    assert "16" in tv
    messages = re.findall(r"\{[^{}]*\"secret\"[^{}]*\}", tv)
    assert messages, "aucun exemple de message d'alerte JSON"
    assert all('"action"' in m and ('"instrument"' in m or '"symbol"' in m) for m in messages)
    assert "self.ta.latest" in _readme()


def test_research_section_points_to_the_local_firecrawl():
    research = _section(_readme(), ("firecrawl", "recherche"))
    assert "http://localhost:3002" in research
    assert "on_research" in research and "self.research" in research


# --- Matrice, audit, base ------------------------------------------------------------------------


def test_matrix_api_cli_mcp_per_platform():
    matrix = _section(_readme(), ("matrice",))
    rows = [line for line in matrix.splitlines() if line.strip().startswith("|")]
    for platform in ("Jupiter", "Polymarket", "Kalshi", "TradingView", "Firecrawl"):
        assert any(platform in row and "API" in row for row in rows), f"ligne absente : {platform}"
    assert "mcp.jup.ag" in matrix
    assert re.search(r"`jup`|CLI jup", matrix), "CLI `jup` non citée"


def test_audit_and_base_are_referenced():
    text = _readme()
    assert "NautilusTrader" in text
    links = re.findall(r"\]\(([^)]*AUDIT_FONDATION\.md)\)", text)
    assert links, "aucun lien vers AUDIT_FONDATION.md"
    assert (ROOT / links[0]).exists(), links[0]


# --- L'exemple de stratégie maison tourne -----------------------------------------------------------


def test_custom_strategy_example_from_the_readme_runs_in_paper(bro_home, uv_cli, tmp_path):
    examples = [body for body in _blocks("python") if "BroStrategy" in body and "name =" in body]
    assert examples, "aucun exemple de stratégie maison dans le README"
    source = textwrap.dedent(examples[0])
    name = re.search(r"name\s*=\s*[\"']([a-z0-9_]+)[\"']", source).group(1)
    (tmp_path / "strategies").mkdir()
    (tmp_path / "strategies" / f"{name}.py").write_text(source, encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        f"mode: paper\nstrategy: {name}\nvenues:\n  fake:\n    enabled: true\n    interval_ms: 200\n",
        encoding="utf-8",
    )
    listed = uv_cli("strategies", "list", "--config", str(cfg))
    assert listed.code == 0 and name in listed.text, listed.text[-2000:]
    result = uv_cli("run", "--config", str(cfg), "--duration", "4")
    assert result.code == 0, result.text[-3000:]
    assert "Traceback" not in result.text
    assert "erreur de stratégie" not in result.text.lower()
