"""会话归属感知加载 —— 005 T003/T004

覆盖 data-model §4 / contracts K5 / research R4 的归属边界：

  - 匿名（无登录用户）：只走进程内存 TTL 会话（`_anon_get` / `_ANON_SESSIONS` +
    `ANON_TTL`），**绝不触库**；内存未命中 → None（由上层转 403/404）。
  - 登录用户：按 `user_id` 作用域加载持久化会话并校验归属；不符/不存在 → None
    （统一模糊，不区分「不存在」与「无权」，防探测）。
  - 禁止无归属的盲 `load_session` + `save_session` 跨匿名/库存储写。

零真实 LLM、零网络、零真实 `data/wtt.db`（库走 conftest 的临时库）。
"""
import json
import sqlite3
import time

import pytest

from app.services.conversation import Conversation
from app.services.conversation import store as convo_store


# ── 夹具 ──

@pytest.fixture(autouse=True)
def _clean_anon():
    """匿名会话是进程级内存，测试间必须清干净。"""
    convo_store._ANON_SESSIONS.clear()
    yield
    convo_store._ANON_SESSIONS.clear()


def _mk_conv(sid="ses_anon_1"):
    return Conversation(session_id=sid,
                        profile={"destination": "成都", "primary": "美食/感官"},
                        turn=3, ready=True)


def _insert_db_session(sid, user_id, profile=None, turn=3, ready=True):
    """直接插库造一条持久化会话（绕过 LLM）。"""
    import app.core.db as db_module

    payload = json.dumps({
        "profile": profile if profile is not None else {"destination": "成都"},
        "messages": [{"role": "user", "content": "想去成都"}],
        "turn": turn,
        "ready": ready,
    }, ensure_ascii=False)
    conn = sqlite3.connect(db_module.DB_PATH)
    conn.execute(
        "INSERT INTO sessions (id,user_id,created_at,turn_count,profile,"
        "motivations,itinerary) VALUES (?,?,?,?,?,?,?)",
        (sid, user_id, "2026-12-25T10:00:00", turn, payload, "{}", "{}"))
    conn.commit()
    conn.close()


def _count_db_sessions():
    import app.core.db as db_module

    conn = sqlite3.connect(db_module.DB_PATH)
    n = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    conn.close()
    return n


# ── 匿名：内存 TTL ──

def test_anon_hit_returns_session():
    """匿名：sid 在 `_ANON_SESSIONS` 里 → 命中，返回会话。"""
    conv = _mk_conv()
    convo_store._anon_put(conv)
    got = convo_store.load_session_for_actor("ses_anon_1", None)
    assert got is not None, "匿名内存会话应命中"
    assert got.session_id == "ses_anon_1"
    assert got.profile.get("destination") == "成都"


def test_anon_miss_returns_none():
    """匿名：内存里没有 → None（上层转 403/404）。"""
    assert convo_store.load_session_for_actor("ses_nope", None) is None


def test_anon_expired_session_is_not_served():
    """匿名：超过 ANON_TTL 的会话视为未命中（且不复活）。"""
    conv = _mk_conv("ses_old")
    convo_store._anon_put(conv)
    # 把时间戳推到 TTL 之外
    convo_store._ANON_SESSIONS["ses_old"] = (
        conv, time.time() - convo_store.ANON_TTL - 60)
    assert convo_store.load_session_for_actor("ses_old", None) is None


def test_anon_path_never_touches_db(monkeypatch):
    """匿名路径不得触库（connect 被替换成会炸的桩）。"""
    def _boom(*a, **kw):
        raise AssertionError("匿名路径不得触库")

    monkeypatch.setattr(convo_store, "connect", _boom)
    convo_store._anon_put(_mk_conv("ses_no_db"))
    got = convo_store.load_session_for_actor("ses_no_db", None)
    assert got is not None
    assert convo_store.load_session_for_actor("ses_missing", None) is None


def test_anon_cannot_load_persisted_session(tmp_db):
    """匿名不得把库里的持久化会话当内存会话读（防跨存储盲读）。"""
    _insert_db_session("ses_db_1", "u_owner")
    assert convo_store.load_session_for_actor("ses_db_1", None) is None


# ── 登录：user_id 作用域 ──

def test_owner_login_loads_session(tmp_db):
    """登录且会话归属匹配 → 命中。"""
    _insert_db_session("ses_db_2", "u_owner",
                       profile={"destination": "西安"}, turn=5, ready=True)
    got = convo_store.load_session_for_actor("ses_db_2", {"id": "u_owner"})
    assert got is not None
    assert got.session_id == "ses_db_2"
    assert got.profile.get("destination") == "西安"
    assert got.turn == 5
    assert got.ready is True


def test_other_user_login_returns_none(tmp_db):
    """跨用户：会话属于别人 → None（不泄露存在与否）。"""
    _insert_db_session("ses_db_3", "u_owner")
    assert convo_store.load_session_for_actor("ses_db_3", {"id": "u_other"}) is None


def test_missing_session_returns_none(tmp_db):
    """不存在 → None。"""
    assert convo_store.load_session_for_actor("ses_absent", {"id": "u_owner"}) is None


def test_login_without_user_id_returns_none(tmp_db):
    """登录态但解析不出 user_id → None（不猜、不裸奔）。"""
    _insert_db_session("ses_db_4", "u_owner")
    assert convo_store.load_session_for_actor("ses_db_4", {}) is None
    assert convo_store.load_session_for_actor("ses_db_4", {"id": ""}) is None


def test_login_path_does_not_touch_anon_memory(tmp_db):
    """登录路径不得把匿名内存会话当成自己的持久化会话读。"""
    convo_store._anon_put(_mk_conv("ses_anon_shared"))
    assert convo_store.load_session_for_actor("ses_anon_shared",
                                              {"id": "u_owner"}) is None


# ── 盲 load + save 跨存储写：必须被挡住 ──

def test_blind_load_cannot_cross_store(tmp_db):
    """盲 `load_session(sid)`（无 user_id）读不到库会话 —— 跨存储被挡。"""
    _insert_db_session("ses_db_5", "u_owner")
    assert convo_store.load_session("ses_db_5") is None
    # 归属感知加载才能拿到（且仅限属主）
    assert convo_store.load_session_for_actor("ses_db_5",
                                              {"id": "u_owner"}) is not None


def test_anon_save_never_writes_db(tmp_db):
    """匿名 `save_session` 只进内存，绝不落库（匿名落库 = 0）。"""
    before = _count_db_sessions()
    convo_store.save_session(_mk_conv("ses_anon_save"))
    assert _count_db_sessions() == before, "匿名会话不得落库"
    # 内存里有
    assert convo_store._anon_get("ses_anon_save") is not None


def test_anonymous_cannot_write_owned_session(tmp_db):
    """匿名不得改写别人（登录用户）的持久化会话。"""
    _insert_db_session("ses_db_6", "u_owner", profile={"destination": "成都"})
    conv = convo_store.load_session_for_actor("ses_db_6", {"id": "u_owner"})
    assert conv is not None
    # 匿名路径拿不到 → 拿不到就无从写
    assert convo_store.load_session_for_actor("ses_db_6", None) is None
    # 属主读到的画像没被动过
    again = convo_store.load_session_for_actor("ses_db_6", {"id": "u_owner"})
    assert again.profile.get("destination") == "成都"


def test_owner_save_then_load_roundtrip(tmp_db):
    """属主写库 → 属主能读回；他人读不到。"""
    conv = _mk_conv("ses_db_7")
    convo_store.save_session(conv, user_id="u_owner")
    got = convo_store.load_session_for_actor("ses_db_7", {"id": "u_owner"})
    assert got is not None and got.profile.get("destination") == "成都"
    assert convo_store.load_session_for_actor("ses_db_7",
                                              {"id": "u_other"}) is None


# ── 包导出（additive） ──

def test_package_exports_ownership_loader():
    """`app.services.conversation` additive 导出归属加载。"""
    import app.services.conversation as convo_pkg

    assert hasattr(convo_pkg, "load_session_for_actor")
    assert "load_session_for_actor" in convo_pkg.__all__
    # 既有导出不得消失
    for name in ("load_session", "save_session", "public_profile",
                 "profile_summary", "Conversation"):
        assert hasattr(convo_pkg, name), f"既有导出 {name} 丢失"
