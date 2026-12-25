"""证据导入 CLI 与示例批次合规测试（D04 / T006）。

约束引用 contracts K1/K2/K3/K7（CLI 节）：
- 进程内测试一律使用 tmp_db 临时库，绝不触碰仓库 data/wtt.db。
- CLI 模块与服务模块均在测试函数体内通过 importlib 延迟导入，
  未实现时运行时失败（failed）而非 collection error。
- subprocess 只测 --check-only（不触库）。
"""
import importlib
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_DB = REPO_ROOT / "data" / "wtt.db"
DEMO_SAMPLES = REPO_ROOT / "data" / "evidence" / "demo-samples.json"


def _valid_item(index: int = 1, **overrides) -> dict:
    item = {
        "city": "成都",
        "name": f"测试景区{index}",
        "dimension": "ticket_free",
        "evidence_type": "objective",
        "value": "free",
        "summary": f"测试门票证据摘要 {index}",
        "source_kind": "official",
        "source_name": f"测试官方来源{index}",
        "source_url": f"https://example.com/evidence/{index}",
        "source_ref": f"测试出处说明 {index}",
        "evidence_time": "2026-12-01",
        "time_basis": "published",
        "credibility": "high",
        "is_demo": False,
    }
    item.update(overrides)
    return item


def _write_batch(tmp_path: Path, items: list[dict], filename: str = "batch.json") -> Path:
    path = tmp_path / filename
    path.write_text(
        json.dumps({"version": "1.0", "items": items}, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def _count_evidence_rows(db_path) -> int:
    with closing(sqlite3.connect(str(db_path))) as conn:
        return conn.execute("SELECT COUNT(*) FROM evidence_records").fetchone()[0]


def test_import_main_and_idempotent(tmp_db, tmp_path):
    """进程内导入 4 条合法 item → 0 且行数一致；再导一次幂等不增行。"""
    mod = importlib.import_module("app.scripts.import_evidence")
    items = [
        _valid_item(1),
        _valid_item(2, value="paid", summary="测试门票证据摘要 2（收费）"),
        _valid_item(
            3,
            name="测试景区等级对象",
            dimension="level",
            value="4A",
            summary="测试等级证据摘要 3",
        ),
        _valid_item(
            4,
            name="测试体验对象",
            dimension="experience",
            evidence_type="subjective",
            value="positive",
            source_kind="manual",
            summary="测试主观体验摘要 4",
        ),
    ]
    assert 3 <= len(items) <= 5
    f = _write_batch(tmp_path, items)

    rc_first = mod.main(["--file", str(f)])
    assert rc_first == 0
    assert _count_evidence_rows(tmp_db) == len(items)

    rc_second = mod.main(["--file", str(f)])
    assert rc_second == 0
    assert _count_evidence_rows(tmp_db) == len(items)
    assert not REPO_DB.exists()


def test_check_only_valid_returns_0_and_writes_nothing(tmp_db, tmp_path, capsys):
    """--check-only 合法批次返回 0，临时库零写入。"""
    mod = importlib.import_module("app.scripts.import_evidence")
    f = _write_batch(tmp_path, [_valid_item(i) for i in range(1, 5)])

    rc = mod.main(["--file", str(f), "--check-only"])
    capsys.readouterr()

    assert rc == 0
    assert _count_evidence_rows(tmp_db) == 0
    assert not REPO_DB.exists()


@pytest.mark.parametrize(
    "bad_override,expected_code",
    [
        (
            {"name": "错配等级景区", "dimension": "level", "value": "free"},
            "invalid_enum",
        ),
        (
            {"source_kind": "official", "is_demo": True},
            "inconsistent_demo_flag",
        ),
    ],
)
def test_check_only_invalid_returns_1_and_writes_nothing(
    tmp_db, tmp_path, capsys, bad_override, expected_code
):
    """--check-only 坏 item（value 错配或 is_demo 冲突）返回 1、零写库且打印错误信息。"""
    mod = importlib.import_module("app.scripts.import_evidence")
    items = [_valid_item(1), _valid_item(2, **bad_override)]
    f = _write_batch(tmp_path, items, filename="bad_batch.json")

    rc = mod.main(["--file", str(f), "--check-only"])
    out = capsys.readouterr().out

    assert rc == 1
    assert _count_evidence_rows(tmp_db) == 0
    assert "ok=False" in out or expected_code in out
    assert not REPO_DB.exists()


@pytest.mark.parametrize("case", ["missing", "broken_json", "non_object"])
def test_bad_input_files_return_1_without_raising(tmp_db, tmp_path, capsys, case):
    """文件不存在 / 非法 JSON / 顶层非对象：main 返回 1 且不抛裸异常、不写库。"""
    mod = importlib.import_module("app.scripts.import_evidence")
    if case == "missing":
        target = tmp_path / "not_exists_evidence.json"
        assert not target.exists()
    elif case == "broken_json":
        target = tmp_path / "broken.json"
        target.write_text("{broken", encoding="utf-8")
    else:
        target = tmp_path / "non_object.json"
        target.write_text("[1,2]", encoding="utf-8")

    rc = mod.main(["--file", str(target)])
    capsys.readouterr()

    assert rc == 1
    assert _count_evidence_rows(tmp_db) == 0
    assert not REPO_DB.exists()


def test_subprocess_check_only_does_not_touch_repo_db(tmp_path):
    """subprocess 仅跑 --check-only：合法 0、坏 JSON/坏批次 1，data/wtt.db 始终不存在。"""
    good_file = _write_batch(tmp_path, [_valid_item(1), _valid_item(2)], "good.json")
    broken_file = tmp_path / "broken.json"
    broken_file.write_text("{broken", encoding="utf-8")
    bad_batch_file = _write_batch(
        tmp_path,
        [_valid_item(1, dimension="level", value="free")],
        "bad_batch.json",
    )

    assert not REPO_DB.exists(), "subprocess 运行前仓库 data/wtt.db 不应存在"
    cmd_base = [
        sys.executable,
        "-m",
        "app.scripts.import_evidence",
        "--file",
    ]

    ok_proc = subprocess.run(
        [*cmd_base, str(good_file), "--check-only"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert not REPO_DB.exists(), "合法 --check-only 后不得创建 data/wtt.db"
    assert ok_proc.returncode == 0, (
        f"合法文件 --check-only 应退出 0，实际 {ok_proc.returncode}\n"
        f"stdout={ok_proc.stdout}\nstderr={ok_proc.stderr}"
    )

    broken_proc = subprocess.run(
        [*cmd_base, str(broken_file), "--check-only"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert broken_proc.returncode == 1, (
        f"非法 JSON --check-only 应退出 1，实际 {broken_proc.returncode}\n"
        f"stdout={broken_proc.stdout}\nstderr={broken_proc.stderr}"
    )
    assert not REPO_DB.exists()

    bad_proc = subprocess.run(
        [*cmd_base, str(bad_batch_file), "--check-only"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert bad_proc.returncode == 1
    assert not REPO_DB.exists()


def test_demo_samples_file_passes_validation():
    """示例文件 data/evidence/demo-samples.json 合规且条数在 20..40。"""
    ev = importlib.import_module("app.services.evidence")
    data = json.loads(DEMO_SAMPLES.read_text(encoding="utf-8-sig"))

    result = ev.validate_evidence_batch(data)
    assert result["ok"] is True, f"示例批次校验失败: {result.get('errors')}"
    assert data["version"] == "1.0"
    assert 20 <= len(data["items"]) <= 40
