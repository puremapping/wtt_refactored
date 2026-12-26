#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外部机构智能体接入安全校验与异常降级（US3 / T015–T020）

覆盖：
  1. 地址校验：创建/更新接口拒绝非 http/https 与无主机地址（400 且不落库）；
     发布准入 `_publish_problems` 拒绝；运行期存量脏地址直接降级且不调用 opener；
     合法 HTTP:// / HTTPS://、带端口/路径/查询串地址通过。
  2. 响应上限：超过 1 MiB 直接降级、“响应过大”，不解析、不透传原文；刚好 1 MiB 正常解析。
  3. 凭证脱敏：HTTP 错误正文回显 auth 明文时被替换为 `[已脱敏]`；响应过大/解析异常原因也脱敏；
     HTTP 错误正文保持最多 200 字符截断。
  4. 异常降级：超时/网络错误/空响应/解析异常均不抛出；默认 20 秒超时不变；
     generic `{"answer": ""}` 退回原文、Dify 正常响应、Coze “未验证”标签保持。

全程零真实网络：opener 一律注入假货（opener=None 时任何调用都会抛 AssertionError）。
"""
import json
import socket
import sqlite3
from unittest.mock import Mock
import urllib.error

import pytest

from app.services import agent_runtime as runtime
from app.services import agents as agent_svc
from app.services.agent_protocols import (
    CozeProtocol, DifyProtocol, Protocol, protocol_choices,
)
from app.services.agent_runtime import MAX_RESPONSE_BYTES, ExternalAgent, build_agent

SECRET = "Bearer sk-SECRET-US3-TOKEN"


# ──────────────────────────────────────────────────────────────
# 假货与夹具
# ──────────────────────────────────────────────────────────────

class FakeOpener:
    """记录每次调用 (url, payload, headers, timeout)；可按预设返回或抛错。

    never=True 时不希望被调用（运行期脏地址 / 任何合法路径前被拦截的场景）。
    """

    def __init__(self, response=b"", raises=None):
        self.response = response
        self.raises = raises
        self.calls = []

    def __call__(self, url, payload, headers, timeout):
        self.calls.append({"url": url, "payload": payload,
                           "headers": headers, "timeout": timeout})
        if self.raises is not None:
            raise self.raises
        return self.response


def _row_external(**over):
    base = {
        "id": "a2", "team_id": "t2", "team_name": "上海文旅局",
        "name": "上海小助手", "region": "上海", "description": "",
        "prompt": None, "status": "draft", "kind": "external",
        "endpoint": "https://example.com/chat", "auth": None, "protocol": "generic",
        "external_id": None,
    }
    base.update(over)
    return base


def _make_external(opener=None, **over):
    if opener is None:
        opener = FakeOpener(b"")          # 没显式给的用例不应触发真实网络
    return build_agent(_row_external(**over), opener=opener), opener


def _seed_team(conn, team_id="t1", name="成都市文旅局"):
    conn.execute(
        "INSERT OR REPLACE INTO teams (id, name, region, owner_id, created_at) "
        "VALUES (?,?,?,?,datetime('now'))",
        (team_id, name, "成都", "owner-" + team_id))


def _agents_rows(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM agents").fetchall()]
    conn.close()
    return rows


def _mk_user(role="agency", org_id="t1", uid="u1"):
    from app.core import db as db_module
    conn = sqlite3.connect(db_module.DB_PATH)
    conn.execute(
        "INSERT OR REPLACE INTO users "
        "(id,email,password_hash,nickname,created_at,role,org_id) "
        "VALUES (?,?,?,?,datetime('now'),?,?)",
        (uid, f"{uid}@test.local", "x", "测试", role, org_id))
    conn.commit()
    conn.close()


@pytest.fixture()
def agency_client(tmp_db):
    """已登录的文旅局账号（与 test_console_agents 同构，不依赖其私有夹具）。"""
    conn = sqlite3.connect(tmp_db)
    _seed_team(conn)
    conn.commit()
    conn.close()
    _mk_user()

    from app.main import app
    from app.routers import deps
    from fastapi.testclient import TestClient

    fake = {"id": "u1", "role": "agency", "org_id": "t1", "nickname": "测试"}
    app.dependency_overrides[deps.require_user] = lambda: fake
    app.dependency_overrides[deps.current_user_optional] = lambda: fake
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


# ──────────────────────────────────────────────────────────────
# 0. 常量
# ──────────────────────────────────────────────────────────────

def test_max_response_bytes_is_one_mib():
    assert MAX_RESPONSE_BYTES == 1024 * 1024 == 1048576


# ──────────────────────────────────────────────────────────────
# 1a. 服务层创建 / 更新：非法地址抛 ValueError 且不落库
# ──────────────────────────────────────────────────────────────

BAD_ENDPOINTS = [
    "http://127.0.0.1:9000/chat",
    "file:///etc/passwd",
    "ftp://example.com/chat",
    "javascript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "http://",
    "https:///only/path",
    "//example.com/chat",              # 缺协议（无主机可路由）
    "http://:8080/chat",               # 缺主机名
]


@pytest.mark.parametrize("endpoint", BAD_ENDPOINTS)
def test_create_external_rejects_bad_endpoint(tmp_db, endpoint):
    conn = sqlite3.connect(tmp_db)
    _seed_team(conn)
    conn.commit()
    conn.close()

    with pytest.raises(ValueError, match="调用地址"):
        agent_svc.create_agent("t1", "u1", name="坏地址", region="上海",
                               kind="external", endpoint=endpoint)
    assert _agents_rows(tmp_db) == [], "非法地址被落库了"

    # 错误提示不回显完整原地址（尤其查询串可能带敏感信息）
    with pytest.raises(ValueError) as exc:
        agent_svc.create_agent("t1", "u1", name="坏地址", region="上海",
                               kind="external", endpoint=endpoint)
    assert endpoint not in str(exc.value)


@pytest.mark.parametrize("endpoint", BAD_ENDPOINTS)
def test_update_rejects_bad_endpoint_and_keeps_old_value(tmp_db, endpoint):
    conn = sqlite3.connect(tmp_db)
    _seed_team(conn)
    conn.commit()
    conn.close()

    aid = agent_svc.create_agent(
        "t1", "u1", name="外部", region="上海", kind="external",
        endpoint="https://good.example.com/chat")

    with pytest.raises(ValueError, match="调用地址"):
        agent_svc.update_agent(aid, "t1", endpoint=endpoint,
                               name="顺手改的名字")
    rows = _agents_rows(tmp_db)
    assert len(rows) == 1
    assert rows[0]["endpoint"] == "https://good.example.com/chat"
    assert rows[0]["name"] == "外部", "非法更新不应部分落库"


# ──────────────────────────────────────────────────────────────
# 1b. API 层创建 / 更新：400 结构化错误且不落库
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("endpoint", BAD_ENDPOINTS)
def test_api_create_rejects_bad_endpoint(agency_client, tmp_db, endpoint):
    r = agency_client.post("/api/agents", json={
        "name": "坏地址", "region": "上海", "kind": "external",
        "endpoint": endpoint})
    assert r.status_code == 400
    body = r.json()
    assert isinstance(body.get("error"), str) and body["error"]
    assert endpoint not in body["error"]
    assert "调用地址" in body["error"]
    assert _agents_rows(tmp_db) == []


@pytest.mark.parametrize("endpoint", BAD_ENDPOINTS)
def test_api_update_rejects_bad_endpoint(agency_client, tmp_db, endpoint):
    r = agency_client.post("/api/agents", json={
        "name": "外部", "region": "上海", "kind": "external",
        "endpoint": "https://good.example.com/chat"})
    assert r.status_code == 200
    aid = r.json()["id"]

    r = agency_client.post(f"/api/agents/{aid}", json={
        "endpoint": endpoint, "name": "不该生效"})
    assert r.status_code == 400
    body = r.json()
    assert isinstance(body.get("error"), str) and "调用地址" in body["error"]
    assert endpoint not in body["error"]

    rows = _agents_rows(tmp_db)
    assert len(rows) == 1
    assert rows[0]["endpoint"] == "https://good.example.com/chat"
    assert rows[0]["name"] == "外部"


# ──────────────────────────────────────────────────────────────
# 1c. 发布准入 `_publish_problems`
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("endpoint", BAD_ENDPOINTS)
def test_publish_problems_rejects_bad_endpoint(endpoint):
    problems = agent_svc._publish_problems(
        {"kind": "external", "region": "上海", "endpoint": endpoint})
    assert any("调用地址" in p for p in problems), problems
    assert all(endpoint not in p for p in problems), "问题文本不应回显原地址"


@pytest.mark.parametrize("endpoint", [
    "HTTP://Example.com/chat",
    "HTTPS://Example.com:8443/api/chat?token=abc&v=1",
    "http://8.8.8.8:9000/chat",
    "https://example.com",
    "http://example.com/a/b/c?x=1#frag",
])
def test_publish_problems_accepts_legal_endpoint(endpoint):
    assert agent_svc._publish_problems(
        {"kind": "external", "region": "上海", "endpoint": endpoint}) == []


def test_publish_api_rejects_dirty_row_in_db(agency_client, tmp_db):
    """存量脏数据（建完之后手改库）发布时被准入拦下并返回 400。"""
    aid = agent_svc.create_agent("t1", "u1", name="外部", region="上海",
                                 kind="external",
                                 endpoint="https://good.example.com/chat")
    conn = sqlite3.connect(tmp_db)
    conn.execute("UPDATE agents SET endpoint=? WHERE id=?",
                 ("file:///etc/passwd", aid))
    conn.commit()
    conn.close()

    r = agency_client.post(f"/api/agents/{aid}/publish")
    assert r.status_code == 400
    assert "调用地址" in r.json()["error"]
    assert _agents_rows(tmp_db)[0]["status"] == "draft"


# ──────────────────────────────────────────────────────────────
# 1d. 合法地址被创建 / 更新接口接受
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("endpoint", [
    "HTTP://Example.com/chat",
    "HTTPS://Example.com/chat",
    "https://example.com:8443/a/b?x=1&y=2",
    "http://8.8.8.8:9000/chat",
    "  https://example.com/chat  ",        # 前后空白去除后合法
    "https://example.com",
])
def test_api_create_and_update_accept_legal_endpoint(agency_client, tmp_db, endpoint):
    r = agency_client.post("/api/agents", json={
        "name": "合法", "region": "上海", "kind": "external",
        "endpoint": endpoint})
    assert r.status_code == 200, r.text
    aid = r.json()["id"]

    a = agency_client.get(f"/api/agents/{aid}").json()
    assert a["endpoint"] == endpoint.strip()

    r2 = agency_client.post(f"/api/agents/{aid}", json={"endpoint": endpoint})
    assert r2.status_code == 200 and r2.json()["ok"] is True


def test_builtin_create_without_endpoint_kept(agency_client):
    """内置轨不要求调用地址，保持既有行为。"""
    r = agency_client.post("/api/agents", json={
        "name": "内置", "region": "成都", "prompt": "热情", "kind": "builtin"})
    assert r.status_code == 200


def test_builtin_create_with_bad_endpoint_also_rejected(agency_client):
    """非空地址一律校验，脏地址不落库。"""
    r = agency_client.post("/api/agents", json={
        "name": "内置", "region": "成都", "prompt": "热情", "kind": "builtin",
        "endpoint": "file:///weird"})
    assert r.status_code == 400
    assert "调用地址" in r.json()["error"]


# ──────────────────────────────────────────────────────────────
# 1e. 运行期：存量脏地址直接降级，opener 调用次数为 0
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("endpoint", BAD_ENDPOINTS)
def test_runtime_dirty_endpoint_degrades_without_calling_opener(endpoint):
    opener = FakeOpener('{"answer": "不该出现"}'.encode("utf-8"))
    agent, _ = _make_external(opener=opener, endpoint=endpoint)
    res = agent.answer("外滩怎么去？")
    assert res.degraded is True
    assert res.text == ""
    assert "调用地址" in res.reason
    assert opener.calls == [], "脏地址不应发起任何外部调用"


def test_runtime_missing_endpoint_degrades_without_opener():
    opener = FakeOpener('{"answer": "不该出现"}'.encode("utf-8"))
    agent, _ = _make_external(opener=opener, endpoint=None)
    res = agent.answer("外滩怎么去？")
    assert res.degraded is True
    assert "调用地址" in res.reason
    assert opener.calls == []


def test_runtime_dirty_endpoint_does_not_leak_auth():
    opener = FakeOpener(b"")
    agent, _ = _make_external(opener=opener, endpoint="file:///etc/passwd",
                              auth=SECRET)
    res = agent.answer("外滩怎么去？")
    assert res.degraded is True
    assert SECRET not in res.reason
    assert opener.calls == []


# ──────────────────────────────────────────────────────────────
# 2. 响应上限：1 MiB
# ──────────────────────────────────────────────────────────────

def _oversized_answer_json():
    filler = "x" * (MAX_RESPONSE_BYTES + 100)
    return json.dumps({"answer": filler}).encode("utf-8")


def test_response_over_limit_degrades_without_parsing_or_passthrough(monkeypatch):
    raw = _oversized_answer_json()
    assert len(raw) > MAX_RESPONSE_BYTES

    parsed = {"n": 0}
    orig = Protocol.parse_response

    def spy(self, body):
        parsed["n"] += 1
        return orig(self, body)

    monkeypatch.setattr(Protocol, "parse_response", spy)

    agent, _ = _make_external(opener=FakeOpener(raw))
    res = agent.answer("去哪玩")
    assert res.degraded is True
    assert res.text == ""
    assert "响应过大" in res.reason
    assert parsed["n"] == 0, "超限响应不应进入协议解析"
    assert "xxxx" not in res.reason, "超限响应原文不应出现在原因里"


def test_response_over_limit_str_measured_in_utf8_bytes():
    """str 响应按 UTF-8 字节长度计算：字符数不足 1 MiB 但字节数超限也要降级。"""
    # 汉字 3 字节：350000 个汉字 = 1,050,000 字节 > 1 MiB，但字符数 < 1 MiB
    text = "汉" * 350000
    assert len(text) < MAX_RESPONSE_BYTES < len(text.encode("utf-8"))
    agent, _ = _make_external(opener=FakeOpener(text))
    res = agent.answer("去哪玩")
    assert res.degraded is True
    assert res.text == ""
    assert "响应过大" in res.reason
    assert "汉" not in res.reason


def _json_at_limit() -> bytes:
    prefix = '{"answer": "刚好", "pad": "'
    suffix = '"}'
    pad = MAX_RESPONSE_BYTES - len((prefix + suffix).encode("utf-8"))
    raw = (prefix + "a" * pad + suffix).encode("utf-8")
    assert len(raw) == MAX_RESPONSE_BYTES
    return raw


def test_response_at_limit_is_parsed_normally():
    agent, _ = _make_external(opener=FakeOpener(_json_at_limit()))
    res = agent.answer("去哪玩")
    assert res.degraded is False
    assert res.text == "刚好"


def test_response_one_byte_over_limit_degrades():
    agent, _ = _make_external(opener=FakeOpener(_json_at_limit() + b" "))
    res = agent.answer("去哪玩")
    assert res.degraded is True
    assert res.text == ""
    assert "响应过大" in res.reason


# ──────────────────────────────────────────────────────────────
# 3. 凭证脱敏
# ──────────────────────────────────────────────────────────────

class _FakeHTTPErrorBody:
    def __init__(self, body: bytes):
        self._body = body
        self._read = False

    def read(self, *a, **kw):
        if self._read:
            return b""
        self._read = True
        return self._body

    def close(self):
        pass


def _http_error(code=500, body=b""):
    return urllib.error.HTTPError(
        "https://example.com/chat", code, "Err", {}, _FakeHTTPErrorBody(body))


def test_http_error_echoing_auth_is_redacted():
    echoed = f"upstream rejected Authorization: {SECRET}".encode("utf-8")
    agent, _ = _make_external(opener=FakeOpener(raises=_http_error(403, echoed)),
                              auth=SECRET)
    res = agent.answer("你好")
    assert res.degraded is True
    assert res.text == ""
    assert "403" in res.reason
    assert SECRET not in res.reason
    assert "Bearer" not in res.reason
    assert "[已脱敏]" in res.reason


def test_http_error_body_still_truncated_to_200_chars():
    body = ("头部" + "A" * 400 + SECRET).encode("utf-8")
    agent, _ = _make_external(opener=FakeOpener(raises=_http_error(502, body)),
                              auth=SECRET)
    res = agent.answer("你好")
    assert res.degraded is True
    assert "502" in res.reason
    assert SECRET not in res.reason
    # 原因 = "外部智能体返回 502：" + 最多 200 字符正文
    assert len(res.reason) <= len("外部智能体返回 502：") + 200
    assert "A" * 300 not in res.reason


def test_http_error_body_is_private_even_when_short():
    """即使未达到旧的 200 字符上限也不能回显任意错误体。"""
    body = ("B" * 200).encode("utf-8")
    agent, _ = _make_external(opener=FakeOpener(raises=_http_error(500, body)),
                              auth=SECRET)
    res = agent.answer("你好")
    assert res.reason == "外部智能体返回 500：[已脱敏]"


def test_network_timeout_error_echoing_auth_is_redacted():
    exc = TimeoutError(f"timed out while sending {SECRET} to upstream")
    agent, _ = _make_external(opener=FakeOpener(raises=exc), auth=SECRET)
    res = agent.answer("你好")
    assert res.degraded is True
    assert "失败" in res.reason
    assert SECRET not in res.reason
    assert "Bearer" not in res.reason
    assert "[已脱敏]" in res.reason


def test_network_error_degrades_not_raises():
    agent, _ = _make_external(opener=FakeOpener(raises=ConnectionError("connection refused")))
    res = agent.answer("你好")
    assert res.degraded is True
    assert "失败" in res.reason


def test_parse_exception_degrades_and_redacts_auth(monkeypatch):
    def boom(self, raw):
        raise RuntimeError(f"解析炸了，回显 {SECRET}")

    monkeypatch.setattr(DifyProtocol, "parse_response", boom)
    agent, _ = _make_external(opener=FakeOpener(b"{}"), protocol="dify",
                              auth=SECRET)
    res = agent.answer("你好")
    assert res.degraded is True
    assert "解析外部返回失败" in res.reason
    assert SECRET not in res.reason
    assert "[已脱敏]" in res.reason


def test_oversized_response_reason_redacts_auth():
    """极端情况下（配置的 auth 恰与固定提示重叠）原因仍已脱敏。"""
    raw = _oversized_answer_json()
    agent, _ = _make_external(opener=FakeOpener(raw), auth="响应过大")
    res = agent.answer("去哪玩")
    assert res.degraded is True
    assert "响应过大" not in res.reason
    assert "[已脱敏]" in res.reason


def test_auth_redaction_leaves_normal_reason_untouched():
    agent, _ = _make_external(opener=FakeOpener(b"   "), auth=SECRET)
    res = agent.answer("去哪玩")
    assert res.degraded is True
    assert "外部返回内容里没有回答" in res.reason
    assert "[已脱敏]" not in res.reason


# ──────────────────────────────────────────────────────────────
# 4. 既有行为保持（零真实网络）
# ──────────────────────────────────────────────────────────────

def test_timeout_is_still_default_20_seconds():
    assert ExternalAgent.TIMEOUT == 20
    opener = FakeOpener(b'{"answer": "ok"}')
    agent, _ = _make_external(opener=opener)
    agent.answer("去哪玩")
    assert opener.calls[0]["timeout"] == 20


def test_generic_normal_response_kept():
    opener = FakeOpener('{"answer": "熊猫基地必去"}'.encode("utf-8"))
    agent, _ = _make_external(opener=opener, auth=SECRET)
    res = agent.answer("去哪玩", context={"city": "上海"})
    assert res.degraded is False
    assert res.text == "熊猫基地必去"
    assert opener.calls[0]["headers"]["Authorization"] == SECRET
    assert opener.calls[0]["url"] == "https://example.com/chat"


def test_generic_empty_answer_field_falls_through_to_raw_text():
    agent, _ = _make_external(opener=FakeOpener(b'{"answer": ""}'))
    res = agent.answer("去哪玩")
    assert res.degraded is False
    assert res.text == '{"answer": ""}'


def test_dify_normal_response_kept():
    raw = json.dumps({"event": "message", "answer": "武侯祠和杜甫草堂",
                      "conversation_id": "abc"}, ensure_ascii=False).encode("utf-8")
    agent, _ = _make_external(opener=FakeOpener(raw), protocol="dify")
    res = agent.answer("成都有什么好玩的")
    assert res.degraded is False
    assert res.text == "武侯祠和杜甫草堂"


def test_dify_error_response_degrades_not_raises():
    raw = json.dumps({"code": "invalid_param", "message": "inputs is required",
                      "status": 400}).encode("utf-8")
    agent, _ = _make_external(opener=FakeOpener(raw), protocol="dify")
    res = agent.answer("成都有什么好玩的")
    assert res.degraded is True
    assert "解析外部返回失败" in res.reason


def test_empty_response_degrades():
    agent, _ = _make_external(opener=FakeOpener(b"   "))
    res = agent.answer("去哪玩")
    assert res.degraded is True
    assert res.reason == "外部返回内容里没有回答"


def test_empty_question_does_not_call_opener():
    opener = FakeOpener(b'{"answer": "x"}')
    agent, _ = _make_external(opener=opener)
    res = agent.answer("   ")
    assert res.degraded is True
    assert res.reason == "问题为空"
    assert opener.calls == []


def test_coze_still_marked_unverified():
    from app.services.agent_runtime import ExternalAgent
    items = {i["key"]: i for i in protocol_choices()}
    assert "未验证" in items["coze"]["label"]
    assert "未" in items["coze"]["description"]
    agent, _ = _make_external(opener=FakeOpener(b'{"data": [{"role": "assistant", "content": "ok"}]}'),
                              protocol="coze")
    assert isinstance(agent, ExternalAgent)
    assert agent.protocol.key == "coze"
    assert agent.protocol.label == "Coze（未验证）"


# ──────────────────────────────────────────────────────────────
# 5. 非字符串 endpoint/auth 类型守卫（FR-007：不得 500 / 不得崩溃）
# ──────────────────────────────────────────────────────────────

NON_STR_ENDPOINTS = [123, 12.5, ["https://example.com/chat"],
                     {"url": "https://example.com/chat"}, True, False]


def test_create_non_string_endpoint_raises_valueerror(tmp_db):
    conn = sqlite3.connect(tmp_db)
    _seed_team(conn)
    conn.commit()
    conn.close()

    for bad in NON_STR_ENDPOINTS:
        with pytest.raises(ValueError, match="调用地址"):
            agent_svc.create_agent("t1", "u1", name="坏类型", region="上海",
                                   kind="external", endpoint=bad)
    # external 缺地址（None/空串）仍沿用原提示
    with pytest.raises(ValueError, match="必须填写调用地址"):
        agent_svc.create_agent("t1", "u1", name="缺地址", region="上海",
                               kind="external", endpoint=None)
    assert _agents_rows(tmp_db) == []


def test_update_non_string_endpoint_raises_valueerror(tmp_db):
    conn = sqlite3.connect(tmp_db)
    _seed_team(conn)
    conn.commit()
    conn.close()

    aid = agent_svc.create_agent(
        "t1", "u1", name="外部", region="上海", kind="external",
        endpoint="https://good.example.com/chat")
    for bad in NON_STR_ENDPOINTS:
        with pytest.raises(ValueError, match="调用地址"):
            agent_svc.update_agent(aid, "t1", endpoint=bad, name="不该生效")
    rows = _agents_rows(tmp_db)
    assert rows[0]["endpoint"] == "https://good.example.com/chat"
    assert rows[0]["name"] == "外部"


def test_update_none_and_empty_endpoint_keep_clear_semantics(tmp_db):
    conn = sqlite3.connect(tmp_db)
    _seed_team(conn)
    conn.commit()
    conn.close()

    aid = agent_svc.create_agent(
        "t1", "u1", name="外部", region="上海", kind="external",
        endpoint="https://good.example.com/chat")
    assert agent_svc.update_agent(aid, "t1", endpoint="") is True
    assert not _agents_rows(tmp_db)[0]["endpoint"]
    assert agent_svc.update_agent(aid, "t1", endpoint=None) is True
    assert _agents_rows(tmp_db)[0]["endpoint"] is None


@pytest.mark.parametrize("endpoint", NON_STR_ENDPOINTS + [None])
def test_api_create_non_string_endpoint_returns_400(agency_client, tmp_db,
                                                    endpoint):
    r = agency_client.post("/api/agents", json={
        "name": "坏类型", "region": "上海", "kind": "external",
        "endpoint": endpoint})
    assert r.status_code == 400
    body = r.json()
    assert isinstance(body.get("error"), str) and "调用地址" in body["error"]
    assert _agents_rows(tmp_db) == []


@pytest.mark.parametrize("endpoint", NON_STR_ENDPOINTS)
def test_api_update_non_string_endpoint_returns_400(agency_client, tmp_db,
                                                    endpoint):
    r = agency_client.post("/api/agents", json={
        "name": "外部", "region": "上海", "kind": "external",
        "endpoint": "https://good.example.com/chat"})
    aid = r.json()["id"]

    r = agency_client.post(f"/api/agents/{aid}", json={
        "endpoint": endpoint, "name": "不该生效"})
    assert r.status_code == 400
    assert "调用地址" in r.json()["error"]

    rows = _agents_rows(tmp_db)
    assert rows[0]["endpoint"] == "https://good.example.com/chat"
    assert rows[0]["name"] == "外部"


@pytest.mark.parametrize("endpoint", NON_STR_ENDPOINTS + [None])
def test_publish_problems_non_string_endpoint_does_not_raise(endpoint):
    problems = agent_svc._publish_problems(
        {"kind": "external", "region": "上海", "endpoint": endpoint})
    assert any("调用地址" in p for p in problems), problems
    joined = " ".join(problems)
    if isinstance(endpoint, (list, dict)):
        assert str(endpoint) not in joined, "问题文本不应回显原值"
    if isinstance(endpoint, (int, float, bool)):
        assert str(endpoint) not in joined


@pytest.mark.parametrize("endpoint", NON_STR_ENDPOINTS)
def test_runtime_non_string_endpoint_degrades_without_opener(endpoint):
    opener = FakeOpener('{"answer": "不该出现"}'.encode("utf-8"))
    agent, _ = _make_external(opener=opener, endpoint=endpoint)
    res = agent.answer("外滩怎么去？")
    assert res.degraded is True
    assert res.text == ""
    assert "调用地址" in res.reason
    assert opener.calls == []


def test_runtime_non_string_auth_treated_as_empty():
    opener = FakeOpener('{"answer": "ok"}'.encode("utf-8"))
    agent, _ = _make_external(opener=opener, auth=12345)
    assert agent.auth == ""
    res = agent.answer("去哪玩")
    assert res.degraded is False
    assert res.text == "ok"
    assert "Authorization" not in opener.calls[0]["headers"]


def test_api_create_non_string_auth_does_not_500(agency_client, tmp_db):
    """auth 非字符串也不得因 AttributeError 变 500。"""
    r = agency_client.post("/api/agents", json={
        "name": "外部", "region": "上海", "kind": "external",
        "endpoint": "https://good.example.com/chat", "auth": 12345})
    assert r.status_code == 200
    assert _agents_rows(tmp_db)[0]["auth"] is None


@pytest.mark.parametrize("host", [
    "10.0.0.1", "172.16.0.1", "172.31.255.255", "192.168.1.1",
    "127.1.2.3", "169.254.169.254", "localhost.", "[::1]", "[fc00::1]",
    "[::ffff:127.0.0.1]", "[fe80::1]", "0.0.0.0",
])
def test_blocked_literals_never_resolve_or_connect(monkeypatch, host):
    lookup, dial = Mock(), Mock()
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(socket, "socket", dial)
    agent = build_agent(_row_external(endpoint=f"https://{host}/chat"))
    result = agent.answer("你好")
    assert result.degraded and "调用地址不合法" in result.reason
    assert agent.probe("你好") == "invalid_endpoint"
    lookup.assert_not_called()
    dial.assert_not_called()


def _ipv4(ip):
    return socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)


def test_mixed_dns_rejected_before_first_connection(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", Mock(return_value=[
        _ipv4("8.8.8.8"), _ipv4("169.254.169.254")]))
    dial = Mock()
    monkeypatch.setattr(socket, "socket", dial)
    agent = build_agent(_row_external())
    assert agent.probe("你好") == "invalid_endpoint"
    assert "调用地址不合法" in agent.answer("你好").reason
    dial.assert_not_called()


def test_public_https_pins_dns_and_checks_original_tls_name(monkeypatch):
    lookup = Mock(return_value=[_ipv4("8.8.8.8")])
    sock = Mock()
    context = Mock()
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(socket, "socket", Mock(return_value=sock))
    monkeypatch.setattr(runtime.ssl, "create_default_context", Mock(return_value=context))
    from unittest.mock import MagicMock
    conn = MagicMock()
    response = conn.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.read.return_value = b'{"answer":"ok"}'
    monkeypatch.setattr(runtime.http.client, "HTTPSConnection", Mock(return_value=conn))
    agent = build_agent(_row_external(auth=SECRET))
    assert agent.answer("你好").text == "ok"
    lookup.assert_called_once()
    sock.connect.assert_called_once_with(("8.8.8.8", 443))
    context.wrap_socket.assert_called_once_with(sock, server_hostname="example.com")
    assert conn.request.call_args.kwargs["headers"]["Authorization"] == SECRET
    response.read.assert_called_once_with(MAX_RESPONSE_BYTES + 1)


def test_http_error_bounded_read_and_no_config_echo(caplog):
    stream = Mock()
    stream.read.return_value = b'Authorization: Bearer unrelated {"region":"private"}' * 200
    error = urllib.error.HTTPError("https://example.com", 401, "private", {}, stream)
    agent, _ = _make_external(opener=FakeOpener(raises=error), auth=SECRET)
    result = agent.answer("你好")
    stream.read.assert_called_once_with(runtime.MAX_ERROR_BYTES)
    stream.close.assert_called_once()
    assert result.reason == "外部智能体返回 401：[已脱敏]"
    for fragment in ("Authorization", "Bearer", "unrelated", "region", "private", SECRET):
        assert fragment not in result.reason + caplog.text
