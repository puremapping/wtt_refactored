"""US2-E：CLI 离线、报告一致性与隔离契约。"""
import json
import socket
import tempfile
from pathlib import Path

import pytest

from app.scripts import run_guidance_eval as cli
from app.services.conversation.simulation.metrics import LAYER_KEYS, render_markdown

REAL_DB = Path(__file__).resolve().parents[1] / "data" / "wtt.db"


@pytest.fixture(autouse=True)
def no_live_calls(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("离线 CLI 不得发起网络或创建真实模型")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    from app.services.llm import LLM
    monkeypatch.setattr(LLM, "__init__", blocked)


def test_report_pairing_rendering_and_privacy(tmp_path, monkeypatch, capsys):
    from app.services import conversation
    original = conversation.chat
    calls = []
    def spy(*args, **kwargs):
        calls.append(kwargs["strategy_mode"])
        assert kwargs["user_id"] is None
        return original(*args, **kwargs)
    monkeypatch.setattr(conversation, "chat", spy)
    canary = "cli-canary-secret-123"
    monkeypatch.setenv("GLM_API_KEY", canary)
    before = REAL_DB.read_bytes() if REAL_DB.exists() else None
    assert cli.main(["--output-dir", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["report_version"] == "guidance-eval.v1"
    assert report["benchmark_id"] == "g1-personas"
    assert report["evidence_level"] == "scripted_logic"
    assert report["strategies"] == ["baseline", "guided"]
    assert report["personas"] == {"total": 24, "by_style": dict.fromkeys(LAYER_KEYS[1:], 6)}
    assert len(report["run_fingerprint"]) == 71
    assert report["run_fingerprint"].startswith("sha256:")
    assert report["created_at"]
    assert report["failed_scenario_ids"] == []
    assert isinstance(report["warnings"], list)
    for mode in report["strategies"]:
        assert mode in calls
        assert set(report["metrics"][mode]) == set(LAYER_KEYS)
        for layer, metrics in report["metrics"][mode].items():
            assert metrics["persona_count"] == metrics["scenario_count"] == (24 if layer == "overall" else 6)
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert markdown == render_markdown(report)
    output = capsys.readouterr()
    combined = json.dumps(report) + markdown + output.out + output.err
    for secret in (canary, ".env", "Bearer ", "Authorization:"):
        assert secret not in combined
    assert before == (REAL_DB.read_bytes() if REAL_DB.exists() else None)


def test_default_output_uses_system_temp(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert cli.main(["--strategies", "baseline"]) == 0
    reports = list(tmp_path.glob("guidance-eval-*/report.json"))
    assert len(reports) == 1
    assert str(reports[0].parent) in capsys.readouterr().out
    assert json.loads(reports[0].read_text(encoding="utf-8"))["strategies"] == ["baseline"]


@pytest.mark.parametrize("args", [
    ["--strategies", "bogus"], ["--strategies", ""],
    ["--strategies", "baseline,bogus"], ["--strategies", "baseline,"],
    ["--strategies", "baseline,baseline"], ["--benchmark", "missing"],
    ["--record"], ["--allow-live"], ["--unknown"],
])
def test_invalid_arguments_return_nonzero(args, capsys):
    assert cli.main(args) != 0
    assert capsys.readouterr().err.strip()


def test_fingerprint_is_repeatable(tmp_path):
    fingerprints = []
    for name in ("a", "b"):
        out = tmp_path / name
        assert cli.main(["--strategies", "baseline", "--output-dir", str(out)]) == 0
        fingerprints.append(json.loads((out / "report.json").read_text(encoding="utf-8"))["run_fingerprint"])
    assert fingerprints[0] == fingerprints[1]


def test_record_replay_stays_offline(tmp_path):
    cache = tmp_path / "cache"
    for name, flags in (("record", ["--record", "--allow-live"]), ("replay", [])):
        out = tmp_path / name
        assert cli.main(["--strategies", "baseline", "--replay-dir", str(cache),
                         "--output-dir", str(out), *flags]) == 0
    a = json.loads((tmp_path / "record/report.json").read_text(encoding="utf-8"))
    b = json.loads((tmp_path / "replay/report.json").read_text(encoding="utf-8"))
    assert a["run_fingerprint"] == b["run_fingerprint"]
    assert list(cache.rglob("*.json"))


def test_missing_replay_fails_without_report(tmp_path, capsys):
    out = tmp_path / "out"
    assert cli.main(["--replay-dir", str(tmp_path / "missing"), "--output-dir", str(out)]) != 0
    assert not (out / "report.json").exists()
    assert capsys.readouterr().err
