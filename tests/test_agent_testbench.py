"""机构外站测试台。签名登录、临时 SQLite，外呼只允许本机假站或注入的 opener。"""
import io
import json
import socket
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest
from fastapi.testclient import TestClient

from app.core import config, db
from app.services import agent_runtime, agent_testbench, agents, auth


API = "/api/agents"
TEST = f"{API}/test"
QUESTION = "测试问题不落库：有什么特产？"
SECRET = "Bearer saved-secret"
NEW = "Bearer replacement-secret"
FORM = dict(endpoint="https://external.invalid/chat", protocol="generic",
            auth=SECRET, region="成都")


def login(client, uid):
    client.cookies.clear()
    if uid:
        client.cookies.set(auth.COOKIE_NAME, auth.make_token(uid))


@pytest.fixture()
def client(tmp_db, monkeypatch):
    from app.main import app

    resolve = socket.getaddrinfo

    def local_only(host, *args, **kwargs):
        if host not in ("127.0.0.1", "::1", "localhost"):
            pytest.fail(f"意外外网请求 {host}")
        return resolve(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", local_only)
    monkeypatch.setenv("NO_PROXY", "*")
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO teams(id,name,owner_id,created_at) VALUES (?,?,?,datetime('now'))",
            [("a", "甲局", "alice"), ("b", "乙局", "bob")])
        conn.executemany(
            "INSERT INTO users(id,email,password_hash,created_at,role,org_id) "
            "VALUES (?,? || '@example.invalid','-',datetime('now'),?,?)",
            [(uid, uid, "agency" if team else "person", team)
             for uid, team in [("alice", "a"), ("amy", "a"), ("bob", "b"), ("guest", None)]])
    c = TestClient(app)
    login(c, "alice")
    yield c
    c.close()


@pytest.fixture()
def opener(monkeypatch):
    fake = Mock(return_value=b'{"answer":"ok"}')
    monkeypatch.setattr(agent_runtime, "_default_opener", fake)
    return fake


@pytest.fixture()
def aid(client):
    return agents.create_agent("a", "alice", name="外站", kind="external", **FORM)


def stored(aid):
    with db.connect() as conn:
        return dict(conn.execute("SELECT * FROM agents WHERE id=?", (aid,)).fetchone())


def probe(client, **fields):
    r = client.post(TEST, json={"question": QUESTION, **fields})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["elapsed_ms"] >= 0
    assert datetime.fromisoformat(data["tested_at"]).utcoffset() == timedelta(0)
    assert data["ok"] is (data["code"] == "passed")
    if not data["ok"]:
        assert data["error"]
    return data


@pytest.mark.parametrize("uid,status", [(None, 401), ("guest", 403), ("bob", 404)])
def test_only_own_agency_can_probe(client, aid, opener, uid, status):
    login(client, uid)
    r = client.post(TEST, json=dict(agent_id=aid, team_id="a", question=QUESTION, **FORM))
    assert r.status_code == status
    opener.assert_not_called()


def test_builtin_and_deleted_agents_cannot_be_probed(client, aid, opener):
    builtin = agents.create_agent("a", "alice", name="内置", region="上海", prompt="回答")
    assert agents.publish_agent(builtin, "a")["ok"]
    agents.delete_agent(aid, "a")
    for target, status in [(builtin, 400), (aid, 404)]:
        body = dict(agent_id=target, question=QUESTION, **FORM)
        assert client.post(TEST, json=body).status_code == status
    opener.assert_not_called()


@pytest.mark.parametrize("bad", [
    {"endpoint": "file:///invalid"}, {"endpoint": "http://"}, {"endpoint": 1},
    {"endpoint": "https://bad host/"}, {"endpoint": "https://example.invalid:99999/"},
    {"protocol": "unknown"}, {"protocol": []}, {"question": "  "}, {"question": 1},
    {"question": "问" * 2001}, {"auth": None}, {"auth": False}, {"auth": 0}, {"auth": {}},
])
def test_invalid_input_no_request(client, aid, opener, bad):
    r = client.post(TEST, json={"agent_id": aid, "question": QUESTION, **bad})
    assert r.status_code == 400
    if "endpoint" in bad:
        assert r.json()["code"] == "invalid_endpoint"
    opener.assert_not_called()


def test_unsaved_form_over_real_loopback_http(client, aid, monkeypatch):
    """仅为本例注入固定假站连接，仍检查 HTTP 编码、协议、鉴权及不跟随跳转。"""
    calls = []

    class Site(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(("unexpected GET", self.path))
            self.send_error(405)

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            calls.append((self.path, self.headers["Authorization"], json.loads(body)))
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/other")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"answer":"ok"}')

        def log_message(self, *args):
            pass

    before = stored(aid)
    with TCPServer(("127.0.0.1", 0), Site) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            def connect_fixture(host, port, timeout):
                assert (host, port, timeout) == ("fixture.invalid", 80, 20)
                return socket.create_connection(server.server_address, timeout)

            monkeypatch.setattr(agent_runtime, "_connect_public", connect_fixture)
            base = "http://fixture.invalid"
            edit = dict(agent_id=aid, protocol="dify", auth=NEW, region="上海")
            assert probe(client, endpoint=base + "/chat", **edit)["ok"]
            assert probe(client, endpoint=base + "/redirect", **edit)["code"] == "http_error"
        finally:
            server.shutdown()
            thread.join()
    payload = {"inputs": {"region": "上海"}, "query": QUESTION,
               "response_mode": "blocking", "user": "wtt-platform"}
    assert calls == [("/chat", NEW, payload), ("/redirect", NEW, payload)]
    assert stored(aid) == before
    assert agents.get_agent(aid, "a")["test_status"] is None
    with db.connect() as conn:
        for table in ("sessions", "events"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_coze_uses_offline_protocol_fixture(client, aid, opener):
    opener.return_value = b'{"data":[{"role":"assistant","content":"ok"}]}'
    assert probe(client, agent_id=aid, protocol="coze")["ok"]
    payload = opener.call_args.args[1]
    assert payload["stream"] is False
    assert payload["additional_messages"] == [
        {"role": "user", "content": QUESTION, "content_type": "text"}]


def test_new_form_can_be_tested_before_create_and_reused_after_restart(client, tmp_db, opener):
    result = probe(client, **FORM, question="问" * 2000)
    assert result["ok"]
    opener.assert_called_once_with(
        FORM["endpoint"], {"question": "问" * 2000, "region": "成都", "context": {}},
        {"Content-Type": "application/json", "Authorization": SECRET}, 20)
    assert client.get(API).json()["items"] == []
    aid = client.post(API, json=dict(name="外站", kind="external", **FORM)).json()["id"]
    assert client.get(API).json()["items"][0]["test_status"] == result
    # 新进程复用临时库，排除进程级缓存恰好命中。
    subprocess.run([sys.executable, "-c", """
import sys
from pathlib import Path
from app.core import db
db.DB_PATH = Path(sys.argv[1])
from app.services import agents
assert agents.get_agent(sys.argv[2], 'a')['test_status']['ok']
assert agents.publish_agent(sys.argv[2], 'a')['ok']
""", str(tmp_db), aid], check=True)
    assert stored(aid)["status"] == "published"


def test_auth_states_and_no_credential_or_content_in_results(client, aid, opener, caplog):
    caplog.set_level("INFO")
    opener.return_value = json.dumps({"answer": f"private-answer {SECRET} {NEW}"}).encode()
    for fields, expected in [({}, SECRET), ({"auth": NEW}, NEW), ({"auth": ""}, None)]:
        result = probe(client, agent_id=aid, **fields)
        assert result["ok"]
        assert opener.call_args.args[2].get("Authorization") == expected
        assert "secret" not in str(result)
        assert "private-answer" not in str(result)
    assert stored(aid)["auth"] == SECRET
    with db.connect() as conn:
        results = conn.execute("SELECT * FROM agent_test_results").fetchall()
        assert len(results) == 3
        attempts = conn.execute("SELECT * FROM agent_test_attempts").fetchall()
    traces = str([dict(row) for row in [*results, *attempts]]) + caplog.text
    traces += client.get(API).text + client.get(f"{API}/{aid}").text
    for value in ("saved-secret", "replacement-secret", "private-answer", QUESTION):
        assert value not in traces


@pytest.mark.parametrize("response,code", [
    (TimeoutError(SECRET), "timeout"),
    (URLError(TimeoutError(SECRET)), "timeout"),
    (URLError(SECRET), "network_error"),
    (HTTPError(FORM["endpoint"], 503, SECRET, {}, io.BytesIO(SECRET.encode())), "http_error"),
    (b'{"answer":"  "}', "empty_answer"), (b" ", "empty_answer"),
    (b'{"irrelevant":"value"}', "invalid_response"), (b"\xff", "invalid_response"),
    (b"x" * (1024 * 1024 + 1), "too_large"),
], ids=["timeout", "wrapped-timeout", "network", "http", "blank-answer", "blank-body",
        "wrong-fields", "encoding", "size"])
def test_failed_retest_revokes_previous_pass(client, aid, opener, response, code, caplog):
    caplog.set_level("INFO")
    assert probe(client, agent_id=aid)["ok"]
    if isinstance(response, Exception):
        opener.side_effect = response
    else:
        opener.return_value = response
    failure = probe(client, agent_id=aid)
    assert failure["code"] == code
    assert "saved-secret" not in str(failure) + caplog.text
    assert client.get(f"{API}/{aid}").json()["test_status"] == failure
    assert client.post(f"{API}/{aid}/publish").status_code == 400
    assert stored(aid)["status"] == "draft"


def test_unknown_stored_result_is_safe_and_blocks_publish(client, aid, opener):
    assert probe(client, agent_id=aid)["ok"]
    with db.connect() as conn:
        conn.execute("UPDATE agent_test_results SET code=?", ("unknown-private-value",))
    status = client.get(API).json()["items"][0]["test_status"]
    assert not status["ok"] and status["error"]
    assert status["code"] == "unknown"
    assert client.get(f"{API}/{aid}").json()["test_status"] == status
    assert client.post(f"{API}/{aid}/publish").status_code == 400
    opener.assert_called_once()


def test_slow_earlier_success_cannot_replace_newer_failure(client, aid, opener):
    started, release = threading.Event(), threading.Event()

    def reply(url, payload, headers, timeout):
        if payload["question"] == "先发":
            started.set()
            assert release.wait(10)
            return b"ok"
        return b""

    opener.side_effect = reply
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(agent_testbench.run_test, "a", dict(agent_id=aid, question="先发"))
        try:
            assert started.wait(5)
            latest = probe(client, agent_id=aid)
            assert latest["code"] == "empty_answer"
        finally:
            release.set()
        assert first.result()["ok"]
    assert agents.get_agent(aid, "a")["test_status"] == latest
    assert not agents.publish_agent(aid, "a")["ok"]


def test_rate_limit_shared_by_team_not_by_agent_or_user(client, aid, opener):
    for _ in range(20):
        assert probe(client, agent_id=aid)["ok"]
    login(client, "amy")
    assert client.post(TEST, json=dict(question=QUESTION, **FORM)).status_code == 429
    assert opener.call_count == 20
    login(client, "bob")
    assert probe(client, **FORM)["ok"]
    assert opener.call_count == 21


def test_rate_limit_reads_current_config_and_counts_failed_probes(client, aid, opener, monkeypatch):
    monkeypatch.setattr(config, "AGENT_TEST_RATE_PER_MIN", 1, raising=False)
    opener.side_effect = TimeoutError()
    assert probe(client, agent_id=aid)["code"] == "timeout"
    assert client.post(TEST, json=dict(question=QUESTION, **FORM)).status_code == 429
    opener.assert_called_once()


def test_publish_requires_own_team_pass_and_existing_fields(client, aid, opener):
    url = f"{API}/{aid}/publish"
    assert client.post(url).status_code == 400
    login(client, "bob")
    assert probe(client, **FORM)["ok"]
    login(client, "amy")
    assert client.post(url).status_code == 400
    assert probe(client, agent_id=aid)["ok"]
    agents.update_agent(aid, "a", name="改名", description="新描述")
    assert client.post(url).status_code == 200

    missing = agents.create_agent("a", "amy", name="缺地区", kind="external",
                                  endpoint=FORM["endpoint"])
    assert probe(client, agent_id=missing)["ok"]
    assert "覆盖地区" in agents.publish_agent(missing, "a")["error"]


@pytest.mark.parametrize("change", [
    {"endpoint": "https://external.invalid/other"}, {"protocol": "dify"},
    {"region": "北京"}, {"auth": NEW}, {"auth": ""},
])
def test_each_effective_change_requires_its_own_pass(client, aid, opener, change):
    assert probe(client, agent_id=aid)["ok"]
    assert agents.update_agent(aid, "a", **change)
    assert agents.get_agent(aid, "a")["test_status"] is None
    assert not agents.publish_agent(aid, "a")["ok"]
    assert probe(client, agent_id=aid)["ok"]
    assert agents.publish_agent(aid, "a")["ok"]


def test_published_agent_rejects_entire_edit_until_success(client, aid, opener):
    # 已上线的旧配置没有历史测试记录，仍可改名并照常提供服务。
    with db.connect() as conn:
        conn.execute("UPDATE agents SET status='published' WHERE id=?", (aid,))
    url = f"{API}/{aid}"
    assert client.post(url, json={"name": "旧站", "description": "简介"}).json()["ok"]
    before = stored(aid)
    assert before["status"] == "published" and before["name"] == "旧站"
    edits = dict(name="新站", region="南京", auth="", endpoint="https://new.invalid/chat")
    assert client.post(url, json=edits).status_code == 400
    assert stored(aid) == before
    opener.return_value = b""
    assert not probe(client, agent_id=aid, **edits)["ok"]
    assert client.post(url, json=edits).status_code == 400
    assert stored(aid) == before
    opener.return_value = b"x" * (1024 * 1024)
    assert probe(client, agent_id=aid, **edits)["ok"]
    assert stored(aid) == before
    assert client.post(url, json=edits).json()["ok"]
    live = agents.route_agent_by_region("南京")
    assert live["name"] == "新站" and live["auth"] is None
    assert live["endpoint"] == edits["endpoint"] and live["status"] == "published"
    opener.return_value = b""
    assert not probe(client, agent_id=aid)["ok"]
    assert not agents.publish_agent(aid, "a")["ok"]
    assert agents.route_agent_by_region("南京") == live
