"""API 契约测试 —— 守住前后端并行开发的接口边界

为什么需要：
    前后端由不同的人/agent 并行开发时，后端改一个端点就会让前端静默失效。
    `tests/baseline/openapi-baseline.json` 是双方共同依赖的契约；
    本测试保证「当前的 OpenAPI 与 baseline 一致」，不一致即失败并打印差异。

比什么：
    只比契约实质 —— 路径、方法、请求体字段、响应结构、必填项、类型。
    不比描述文案（summary/description/title），那些改了不该让测试红。

怎么更新 baseline（确实要改接口时）：
    .venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py --update-baseline
    然后把 baseline 的 diff 一起提交，并在 docs/decisions.md 记一条（若属难逆决策）。
"""
import json
import os
import sys
from pathlib import Path

import pytest

BASELINE = Path(__file__).resolve().parent / "baseline" / "openapi-baseline.json"

# 生成 spec 时不需要真实 DB / key，但要先注入环境变量（config 在 import 时读取）
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("GLM_API_KEY", "test-key-not-real")
os.environ.setdefault("ADMIN_TOKEN", "test-admin-token")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _current_spec() -> dict:
    from app.main import app
    return app.openapi()


def _contract_view(spec: dict) -> dict:
    """抽取契约实质，剔掉文案类字段。

    保留：paths → method → (parameters 的 name/in/required/schema,
                            requestBody 的 content→schema,
                            responses 的 status→content→schema)
    剔除：summary / description / title / operationId / tags / example
    """
    DROP = {"summary", "description", "title", "operationId", "tags", "examples", "example"}

    def strip_schema(node):
        if isinstance(node, dict):
            return {k: strip_schema(v) for k, v in node.items() if k not in DROP}
        if isinstance(node, list):
            return [strip_schema(x) for x in node]
        return node

    out = {}
    for path, methods in sorted(spec.get("paths", {}).items()):
        out[path] = {}
        for method, op in sorted(methods.items()):
            entry = {}
            params = op.get("parameters")
            if params:
                entry["parameters"] = sorted(
                    [
                        {
                            "name": p.get("name"),
                            "in": p.get("in"),
                            "required": p.get("required", False),
                            "schema": strip_schema(p.get("schema", {})),
                        }
                        for p in params
                    ],
                    key=lambda x: (x["in"] or "", x["name"] or ""),
                )
            body = op.get("requestBody")
            if body:
                entry["requestBody"] = {
                    "required": body.get("required", False),
                    "content": strip_schema(body.get("content", {})),
                }
            responses = op.get("responses", {})
            entry["responses"] = {
                str(status): {
                    "content": strip_schema(resp.get("content", {}))
                }
                for status, resp in sorted(responses.items())
            }
            out[path][method] = entry
    return out


def _diff_lines(expected: dict, actual: dict, path="") -> list[str]:
    """生成人能读的差异列表。"""
    diffs = []

    def walk(a, b, where):
        if type(a) is not type(b):
            diffs.append(f"{where}: 类型变了 {type(a).__name__} → {type(b).__name__}")
            return
        if isinstance(a, dict):
            for k in sorted(set(a) | set(b)):
                if k not in a:
                    diffs.append(f"{where}/{k}: 新增 {b[k]!r}"[:200])
                elif k not in b:
                    diffs.append(f"{where}/{k}: 删除（原为 {a[k]!r}）"[:200])
                else:
                    walk(a[k], b[k], f"{where}/{k}")
        elif isinstance(a, list):
            if len(a) != len(b):
                diffs.append(f"{where}: 列表长度 {len(a)} → {len(b)}")
            else:
                for i, (x, y) in enumerate(zip(a, b)):
                    walk(x, y, f"{where}[{i}]")
        elif a != b:
            diffs.append(f"{where}: {a!r} → {b!r}"[:200])

    walk(expected, actual, path or "<root>")
    return diffs


def test_openapi_matches_baseline(request):
    """当前 OpenAPI 的契约实质必须与 baseline 一致。"""
    actual = _contract_view(_current_spec())

    if request.config.getoption("--update-baseline", default=False):
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        spec = _current_spec()
        BASELINE.write_text(
            json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        pytest.skip(f"已更新 baseline：{BASELINE}")

    assert BASELINE.exists(), (
        f"baseline 不存在：{BASELINE}\n"
        f"首次生成：pytest tests/test_openapi_contract.py --update-baseline"
    )

    expected = _contract_view(json.loads(BASELINE.read_text(encoding="utf-8")))
    diffs = _diff_lines(expected, actual)
    assert not diffs, (
        "API 契约与 baseline 不一致（前端依赖这份契约，改接口须同步更新 baseline 并提交）：\n  "
        + "\n  ".join(diffs[:40])
        + (f"\n  …另有 {len(diffs) - 40} 处" if len(diffs) > 40 else "")
        + "\n\n确认要改接口时：pytest tests/test_openapi_contract.py --update-baseline"
    )


def test_no_unexpected_http_methods():
    """防止误把内部函数注册成公开端点（每个 path 只允许标准 HTTP 方法）。"""
    allowed = {"get", "post", "put", "delete", "patch", "head", "options"}
    bad = []
    for path, methods in _current_spec().get("paths", {}).items():
        for m in methods:
            if m not in allowed:
                bad.append(f"{path}: {m}")
    assert not bad, "非标准 HTTP 方法注册到路由：" + ", ".join(bad)
