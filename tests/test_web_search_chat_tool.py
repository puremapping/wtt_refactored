#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""008 T015：对话助手联网搜索工具闸门/预算测试先行（`tests/test_web_search_chat_tool.py`）。

设计约定（与 D13 任务书 / data-model §10 / 契约 K8 一致）：
- 被测实现尚未就位（`consume_chat_budget` / `clear_chat_budget`、`web_search` 工具、
  `allow_web_search` 参数、`_is_time_sensitive_intent`、`_sanitize_tool_calls` 的
  web_search 分支、`_fallback_reply` 的 web_search 话术、编排层 `can_use_search()` 开关、
  `/api/chat` 的 web_search 执行分支、`/api/evidence/search`）：
  当前阶段应 collect 成功、运行全部 failed。
- 模块统一经 ``_svc()`` / ``_policies()`` / ``_tools_mod()`` 延迟导入，不读 `.env`。
- 假 Key 只用纯文本字面量 ``FAKE_KEY``（与 tests/test_web_search.py 同一假 Key），
  文件内不含任何其他密钥串。
- 零真实网络 / 零真实 LLM：假 LLM + 假 provider；库走 ``tmp_db``，
  绝不产生仓库 ``data/wtt.db``。
- 函数名前缀：``test_budget_*`` / ``test_tools_*`` / ``test_sanitize_*`` /
  ``test_fallback_*`` / ``test_orchestrator_*`` / ``test_chat_api_*``。
"""
import importlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

# 假 Key（仅测试用；文件内不含任何其他 key 串）
FAKE_KEY = "tvly-TEST-SECRET-123"

REPO_ROOT = Path(__file__).resolve().parent.parent

# /api/chat 既有 9 字段集合（K8.3 原契约；3甲：原 9 键全部保留且值不变）
CHAT_RESPONSE_KEYS = {
    "session_id",
    "reply",
    "profile",
    "summary",
    "turn",
    "ready",
    "tool_calls",
    "logged_in",
    "delegated_to",
}

# 013 additive 接缝 5 字段（仅在存在行程承诺/动作或请示时按需附加，允许出现但不要求出现）
CHAT_ADDITIVE_013_KEYS = {
    "mode",
    "action_result",
    "needs_confirmation",
    "reason",
    "confirmation_prompt",
}

# 时效意图文本 / 搜索词（与 K8.2 关键词集合对齐）
TIME_SENSITIVE_TEXT = "宽窄巷子现在要预约吗"
SEARCH_QUERY = "宽窄巷子 现在要预约吗"


# ---------------------------------------------------------------------------
# 延迟导入与公共辅助
# ---------------------------------------------------------------------------


def _svc():
    """延迟导入被测服务模块（模块缺失时 collect 仍成功）。"""
    return importlib.import_module("app.services.web_search")


def _config():
    import app.core.config as config

    return config


def _tools_mod():
    return importlib.import_module("app.services.tools")


def _policies():
    return importlib.import_module("app.services.conversation.policies")


def _tool_names(tools):
    return [t["function"]["name"] for t in (tools or [])]


def _budget_dict(svc):
    budget = getattr(svc, "_CHAT_BUDGET", None)
    assert isinstance(budget, dict), "预算计数应为进程内 dict（_CHAT_BUDGET）"
    return budget


def _budget_count(svc, key):
    """读预算计数（容忍 int 或 {"count": int, ...} 两种条目形状）。"""
    val = _budget_dict(svc).get(key)
    if isinstance(val, dict):
        return val.get("count")
    return val


def _assert_chat_response_shape(body):
    """3甲契约：原有 9 键全部存在（其值由各用例继续断言）+ 仅允许 013 additive 5 字段。

    既不放宽「原 9 键必须在」，也不允许 013 additive 之外的未知字段混入。
    """
    assert isinstance(body, dict)
    assert CHAT_RESPONSE_KEYS <= set(body), (
        f"原 9 键缺失: {CHAT_RESPONSE_KEYS - set(body)}"
    )
    assert set(body) <= CHAT_RESPONSE_KEYS | CHAT_ADDITIVE_013_KEYS, (
        f"出现未授权字段: {set(body) - CHAT_RESPONSE_KEYS - CHAT_ADDITIVE_013_KEYS}"
    )


def _assert_no_repo_db():
    assert not (REPO_ROOT / "data" / "wtt.db").exists(), (
        "测试不得在仓库 data/wtt.db 建库/写字节"
    )


@pytest.fixture(autouse=True)
def _clean_search_state():
    """每个测试前后清空搜索缓存、对话预算与匿名会话（红灯阶段容错）。"""

    def _clear():
        try:
            svc = _svc()
        except Exception:
            return
        for name in ("clear_search_cache", "clear_chat_budget"):
            fn = getattr(svc, name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass

    def _clear_anon():
        try:
            import app.services.conversation as convo

            convo._ANON_SESSIONS.clear()
        except Exception:
            pass

    _clear()
    _clear_anon()
    yield
    _clear()
    _clear_anon()


# ---------------------------------------------------------------------------
# 一、预算：consume_chat_budget / clear_chat_budget
# ---------------------------------------------------------------------------


def test_budget_session_limit_three(monkeypatch):
    """每会话上限 3（WEB_SEARCH_CHAT_PER_SESSION）。"""
    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_SESSION", 3)
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_USER_DAY", 20)

    now = datetime(2026, 12, 25, 14, 0, 0)
    sid = "sess-budget-session-1"
    results = [svc.consume_chat_budget(sid, None, now=now) for _ in range(3)]

    assert results == [True, True, True]
    assert all(isinstance(r, bool) for r in results)
    assert svc.consume_chat_budget(sid, None, now=now) is False


def test_budget_session_exceeded_does_not_increment(monkeypatch):
    """超限返回 False 且不增计数（计数停在 3）。"""
    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_SESSION", 3)

    now = datetime(2026, 12, 25, 15, 0, 0)
    sid = "sess-budget-no-incr"
    for _ in range(3):
        assert svc.consume_chat_budget(sid, None, now=now) is True

    assert svc.consume_chat_budget(sid, None, now=now) is False
    assert svc.consume_chat_budget(sid, None, now=now) is False
    assert _budget_count(svc, f"session:{sid}") == 3


def test_budget_user_daily_limit_twenty_and_next_day_reset(monkeypatch):
    """登录用户每日上限 20（按 now 的 YYYY-MM-DD 日期键），跨日期重置。"""
    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_SESSION", 3)
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_USER_DAY", 20)

    uid = "user-budget-daily-1"
    day1 = datetime(2026, 12, 25, 23, 59, 0)
    # 每个会话只用 1 次，避开每会话上限，只压每日档
    for i in range(20):
        assert svc.consume_chat_budget(f"sess-daily-{i}", uid, now=day1) is True

    assert svc.consume_chat_budget("sess-daily-over", uid, now=day1) is False
    assert _budget_count(svc, f"user:{uid}:2026-12-25") == 20

    # 跨日重置
    day2 = datetime(2026, 12, 26, 0, 1, 0)
    assert svc.consume_chat_budget("sess-daily-nextday", uid, now=day2) is True
    assert _budget_count(svc, f"user:{uid}:2026-12-26") == 1


def test_budget_anonymous_only_session_scoped(monkeypatch):
    """匿名（uid=None）只查会话档，不写每日档、不跨会话计数。"""
    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_SESSION", 3)

    now = datetime(2026, 12, 25, 16, 0, 0)
    # 25 个不同会话（> 每日 20）全部放行 → 证明匿名不查每日档
    for i in range(25):
        assert svc.consume_chat_budget(f"sess-anon-{i}", None, now=now) is True

    sid = "sess-anon-0"
    assert svc.consume_chat_budget(sid, None, now=now) is True
    assert svc.consume_chat_budget(sid, None, now=now) is True
    assert svc.consume_chat_budget(sid, None, now=now) is False

    budget = _budget_dict(svc)
    assert not any(str(k).startswith("user:") for k in budget), (
        "匿名调用不应产生 user:<uid>:<date> 计数键"
    )


def test_budget_clear_chat_budget_resets_counts(monkeypatch):
    """clear_chat_budget() 清空全部计数。"""
    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_SESSION", 3)

    now = datetime(2026, 12, 25, 17, 0, 0)
    sid = "sess-budget-clear"
    for _ in range(3):
        assert svc.consume_chat_budget(sid, None, now=now) is True
    assert svc.consume_chat_budget(sid, None, now=now) is False

    svc.clear_chat_budget()

    assert _budget_count(svc, f"session:{sid}") is None
    assert svc.consume_chat_budget(sid, None, now=now) is True
    assert _budget_count(svc, f"session:{sid}") == 1


# ---------------------------------------------------------------------------
# 二、工具定义与开关：get_tools()
# ---------------------------------------------------------------------------


def test_tools_default_matches_existing_tools():
    """默认不含 web_search，且既有工具逐项不变（has_itinerary 规则保持）。"""
    tools_mod = _tools_mod()

    default = tools_mod.get_tools()
    assert _tool_names(default) == ["generate_itinerary"]
    assert "web_search" not in _tool_names(default)

    with_itin = tools_mod.get_tools(True)
    assert _tool_names(with_itin) == [
        "generate_itinerary", "propose_modify_itinerary"]
    assert "web_search" not in _tool_names(with_itin)

    # 与既有定义逐项一致（未改既有工具的参数结构）
    by_name = {t["function"]["name"]: t for t in tools_mod.TOOLS}
    for t in list(default) + list(with_itin):
        name = t["function"]["name"]
        assert name in by_name, f"工具 {name} 不在 TOOLS"
        assert t == by_name[name]
    gen_params = by_name["generate_itinerary"]["function"]["parameters"]
    assert set(gen_params["properties"]) == {"hours", "reuse_existing"}
    assert gen_params.get("required") == []
    prop_params = by_name["propose_modify_itinerary"]["function"]["parameters"]
    assert set(prop_params.get("required") or []) == {"action", "reason"}
    assert set(prop_params["properties"]["action"]["enum"]) == {
        "replace", "remove", "add", "reorder"}

    # 显式 allow_web_search=False 同样不含
    assert "web_search" not in _tool_names(
        tools_mod.get_tools(True, allow_web_search=False))

    # 仅 allow_web_search=True 时才追加（当前红灯点）
    assert "web_search" in _tool_names(
        tools_mod.get_tools(True, allow_web_search=True))


def test_tools_web_search_schema_requires_query():
    """allow_web_search=True 含 web_search，query 必填且为 string。"""
    tools_mod = _tools_mod()
    tools = tools_mod.get_tools(False, allow_web_search=True)
    ws = [t for t in tools if t["function"]["name"] == "web_search"]
    assert len(ws) == 1
    tool = ws[0]
    assert tool.get("type") == "function"
    fn = tool["function"]
    params = fn["parameters"]
    assert params["type"] == "object"
    assert "query" in params["properties"]
    assert params["properties"]["query"]["type"] == "string"
    assert "query" in (params.get("required") or [])

    desc = fn.get("description") or ""
    # 调用条件写明时效性外部信息
    assert any(k in desc for k in ("现在", "最新", "预约", "门票"))
    # 不调用条件也写明（闲聊/排行程等）
    assert any(k in desc for k in ("不要", "不调用", "无需", "不适用"))


def test_tools_allow_web_search_respects_has_itinerary():
    """开关打开时 has_itinerary 规则仍生效（无行程不给 propose_modify）。"""
    tools_mod = _tools_mod()

    no_itin = _tool_names(
        tools_mod.get_tools(has_itinerary=False, allow_web_search=True))
    assert "web_search" in no_itin
    assert "propose_modify_itinerary" not in no_itin
    assert "generate_itinerary" in no_itin

    with_itin = _tool_names(
        tools_mod.get_tools(has_itinerary=True, allow_web_search=True))
    assert set(with_itin) == {
        "generate_itinerary", "propose_modify_itinerary", "web_search"}
    assert len(with_itin) == len(set(with_itin))


# ---------------------------------------------------------------------------
# 三、服务端闸门：_is_time_sensitive_intent / _sanitize_tool_calls
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["现在要预约吗", "门票多少钱", "最新开放时间"])
def test_sanitize_time_sensitive_intent_positive(text):
    assert _policies()._is_time_sensitive_intent(text) is True


@pytest.mark.parametrize("text", ["我想排行程", "你好"])
def test_sanitize_time_sensitive_intent_negative(text):
    assert _policies()._is_time_sensitive_intent(text) is False


def test_sanitize_time_sensitive_intent_empty_is_false():
    p = _policies()
    assert p._is_time_sensitive_intent("") is False
    assert p._is_time_sensitive_intent(None) is False


def test_sanitize_allows_web_search_with_intent_and_query():
    """allow_web_search=True + 时效意图 + 合法 query → 放行。"""
    p = _policies()
    tc = [{"name": "web_search", "args": {"query": SEARCH_QUERY}}]
    out = p._sanitize_tool_calls(
        tc, TIME_SENSITIVE_TEXT, False, allow_web_search=True)
    assert len(out) == 1
    assert out[0]["name"] == "web_search"
    assert out[0]["args"] == {"query": SEARCH_QUERY}


def test_sanitize_drops_web_search_when_not_allowed():
    """allow_web_search=False（含旧签名默认）→ web_search 被白名单丢弃。"""
    p = _policies()
    tc = [{"name": "web_search", "args": {"query": SEARCH_QUERY}}]
    assert p._sanitize_tool_calls(
        tc, TIME_SENSITIVE_TEXT, False, allow_web_search=False) == []
    assert p._sanitize_tool_calls(tc, TIME_SENSITIVE_TEXT, False) == []


def test_sanitize_drops_web_search_without_time_intent():
    """无时效意图（排行程/闲聊）→ 丢弃。"""
    p = _policies()
    tc = [{"name": "web_search", "args": {"query": "北京 行程"}}]
    for text in ("我想排行程", "你好"):
        assert p._sanitize_tool_calls(
            tc, text, False, allow_web_search=True) == []


@pytest.mark.parametrize(
    "args",
    [
        {"query": ""},
        {"query": "   "},
        {"query": 123},
        {"query": None},
        {"query": ["宽窄巷子"]},
        {},
    ],
)
def test_sanitize_drops_web_search_invalid_query(args):
    """query 空/纯空白/非 str/缺失 → 丢弃。"""
    p = _policies()
    tc = [{"name": "web_search", "args": args}]
    assert p._sanitize_tool_calls(
        tc, "现在门票多少钱", False, allow_web_search=True) == []


def test_sanitize_truncates_long_query_to_200():
    """query >200 字截断为 200。"""
    p = _policies()
    long_query = "宽" * 250
    tc = [{"name": "web_search", "args": {"query": long_query}}]
    out = p._sanitize_tool_calls(
        tc, "最新开放时间", False, allow_web_search=True)
    assert len(out) == 1
    assert len(out[0]["args"]["query"]) == 200
    assert out[0]["args"]["query"] == long_query[:200]


def test_sanitize_keeps_only_one_web_search_per_turn():
    """同轮两个 web_search 只留 1 个（保留首个）。"""
    p = _policies()
    tcs = [
        {"name": "web_search", "args": {"query": "门票 1"}},
        {"name": "web_search", "args": {"query": "门票 2"}},
    ]
    out = p._sanitize_tool_calls(
        tcs, "现在门票多少钱", False, allow_web_search=True)
    assert len(out) == 1
    assert out[0]["args"] == {"query": "门票 1"}


def test_sanitize_generate_itinerary_behavior_unchanged():
    """generate_itinerary 既有行为不变（意图白名单 + 默认签名兼容）。"""
    p = _policies()
    gen = [{"name": "generate_itinerary", "args": {"hours": 8}}]

    assert p._sanitize_tool_calls(
        gen, "帮我排一下行程", False, allow_web_search=True) == gen
    assert p._sanitize_tool_calls(
        gen, "你好", False, allow_web_search=True) == []
    # 默认签名（不传新参数）既有行为一致
    assert p._sanitize_tool_calls(gen, "帮我排一下行程", False) == gen
    assert p._sanitize_tool_calls(gen, "你好", False) == []


# ---------------------------------------------------------------------------
# 四、兜底话术：_fallback_reply
# ---------------------------------------------------------------------------


def test_fallback_web_search_uses_fixed_copy():
    """_fallback_reply 对 web_search 返回固定话术（含「联网」与「来源」）。"""
    from app.services.conversation.models import Conversation

    p = _policies()
    conv = Conversation(session_id="sess-fallback-web-search")
    reply = p._fallback_reply(
        [{"name": "web_search", "args": {"query": "宽窄巷子 预约"}}], conv)
    assert isinstance(reply, str) and reply
    assert "联网" in reply
    assert "来源" in reply
    assert "来源与交叉验证" in reply


# ---------------------------------------------------------------------------
# 五、编排层：orchestrator.chat（假 LLM，零真调用）
# ---------------------------------------------------------------------------


class FakeLLM:
    """按剧本回话：json_chat 走 extract 脚本，chat_raw 走 replies 队列。"""

    def __init__(self, extract=None, replies=None):
        self.extract = extract if extract is not None else {}
        self.replies = list(replies or [])
        self.calls = []                      # (kind, messages, kwargs)

    def json_chat(self, messages, **kw):
        self.calls.append(("extract", messages, kw))
        return self.extract

    def chat_raw(self, messages, **kw):
        self.calls.append(("reply", messages, kw))
        if self.replies:
            return self.replies.pop(0)
        return SimpleNamespace(content="（默认回复）", tool_calls=None)


def _text_msg(content):
    return SimpleNamespace(content=content, tool_calls=None)


def _tool_msg(name, args=None, content=""):
    return SimpleNamespace(
        content=content,
        tool_calls=[SimpleNamespace(
            function=SimpleNamespace(name=name,
                                     arguments=json.dumps(args or {})))],
    )


def _reply_tool_names(call):
    """取某次 chat_raw 调用实际提供给模型的工具名列表。"""
    tools = call[2].get("tools") or []
    return [t["function"]["name"] for t in tools]


def test_orchestrator_web_search_allowed_executes_with_two_llm_calls(
        seed_beijing, monkeypatch):
    """有 Key + 时效意图 → conv.tool_calls 含 web_search，且仍只两次模型调用。"""
    from app.services import conversation as convo

    monkeypatch.setattr(_config(), "TAVILY_API_KEY", FAKE_KEY)
    fake = FakeLLM(extract={}, replies=[
        _tool_msg("web_search", {"query": SEARCH_QUERY})])
    conv = convo.chat(None, TIME_SENSITIVE_TEXT, llm=fake,
                      strategy_mode="baseline")

    assert [tc["name"] for tc in conv.tool_calls] == ["web_search"]
    assert conv.tool_calls[0]["args"] == {"query": SEARCH_QUERY}
    # 不新增第三次模型调用：抽取 + 回复
    assert len(fake.calls) == 2
    assert [k for k, _, _ in fake.calls] == ["extract", "reply"]
    assert "web_search" in _reply_tool_names(fake.calls[1])
    # 模型正文空 → 走联网兜底话术
    assert "联网" in conv.messages[-1]["content"]


def test_orchestrator_no_key_hides_tool_and_reasks_without_tools(
        seed_beijing, monkeypatch):
    """无 Key → 不向模型提供 web_search；模型硬返回也被丢弃并走无 tools 重问。"""
    from app.services import conversation as convo

    cfg = _config()

    # 对照：有 Key 时同一剧本会放行
    monkeypatch.setattr(cfg, "TAVILY_API_KEY", FAKE_KEY)
    fake_ok = FakeLLM(extract={}, replies=[
        _tool_msg("web_search", {"query": SEARCH_QUERY})])
    conv_ok = convo.chat(None, TIME_SENSITIVE_TEXT, llm=fake_ok,
                         strategy_mode="baseline")
    assert [tc["name"] for tc in conv_ok.tool_calls] == ["web_search"]

    # 无 Key：G1 不可用
    monkeypatch.setattr(cfg, "TAVILY_API_KEY", "")
    fake = FakeLLM(extract={}, replies=[
        _tool_msg("web_search", {"query": SEARCH_QUERY}),
        _text_msg("我先用文字回答你。"),
    ])
    conv = convo.chat(None, TIME_SENSITIVE_TEXT, llm=fake,
                      strategy_mode="baseline")

    assert "web_search" not in _reply_tool_names(fake.calls[1])
    # 抽取 + 带 tools 回复 + 无 tools 重问
    assert [k for k, _, _ in fake.calls] == ["extract", "reply", "reply"]
    assert fake.calls[-1][2].get("tools") is None
    assert conv.tool_calls == []
    assert "联网" not in conv.messages[-1]["content"]


def test_orchestrator_blocked_destination_filters_web_search(
        seed_beijing, monkeypatch):
    """blocked（不支持城市）→ web_search 被过滤（与 generate_itinerary 同处理）。"""
    from app.services import conversation as convo

    monkeypatch.setattr(_config(), "TAVILY_API_KEY", FAKE_KEY)

    # 对照：支持城市（北京）放行
    fake_bj = FakeLLM(extract={"destination": "北京"}, replies=[
        _tool_msg("web_search", {"query": "北京故宫 现在门票多少钱"})])
    conv_bj = convo.chat(None, "北京故宫现在门票多少钱", llm=fake_bj,
                         strategy_mode="baseline")
    assert [tc["name"] for tc in conv_bj.tool_calls] == ["web_search"]

    # blocked：上海（无数据覆盖）→ 过滤
    fake_sh = FakeLLM(extract={"destination": "上海"}, replies=[
        _tool_msg("web_search", {"query": "上海 现在门票多少钱"},
                  content="好的，我看看。")])
    conv_sh = convo.chat(None, "上海现在门票多少", llm=fake_sh,
                         strategy_mode="baseline")
    assert conv_sh.tool_calls == []
    assert "还查不了" in conv_sh.messages[-1]["content"]


def test_orchestrator_generate_itinerary_unchanged(
        seed_beijing, monkeypatch):
    """generate_itinerary 行为不变；有 Key 时两个工具都提供给模型。"""
    from app.services import conversation as convo

    monkeypatch.setattr(_config(), "TAVILY_API_KEY", FAKE_KEY)
    fake = FakeLLM(extract={}, replies=[
        _tool_msg("generate_itinerary", {"hours": 8},
                  content="好，我按北京给你排一条。")])
    conv = convo.chat(None, "帮我排一下行程", llm=fake,
                      strategy_mode="baseline")

    assert [tc["name"] for tc in conv.tool_calls] == ["generate_itinerary"]
    assert conv.tool_calls[0]["args"] == {"hours": 8}
    names = _reply_tool_names(fake.calls[1])
    assert "generate_itinerary" in names
    assert "web_search" in names


# ---------------------------------------------------------------------------
# 六、/api/chat 集成（TestClient + 假模型 + 假 provider + tmp_db）
# ---------------------------------------------------------------------------


def _raw_citation(url="https://example.com/kuanzhai", title="宽窄巷子预约公告"):
    return {
        "title": title,
        "url": url,
        "snippet": "宽窄巷子需提前预约，免费开放。",
        "site_name": "example.com",
        "published_date": "2026-12-01",
        "retrieved_at": "2026-12-25T14:32:00",
        "credibility": "medium",
        "credibility_reason": "OTA/媒体/社区站点",
        "rule_matches": [],
    }


class FakeChatLLM:
    """路由层假模型：json_chat 空抽取；chat_raw 按剧本返回。"""

    def __init__(self, replies=None):
        self.replies = list(replies or [])
        self.calls = []

    def json_chat(self, messages, **kw):
        self.calls.append(("extract", kw))
        return {}

    def chat_raw(self, messages, **kw):
        self.calls.append(("reply", kw))
        if self.replies:
            return self.replies.pop(0)
        return _text_msg("（默认回复）")


def _clear_chat_limiters():
    try:
        import app.routers.chat as chat_router
    except Exception:
        return
    for name in ("_anon_limiter", "_user_limiter"):
        lim = getattr(chat_router, name, None)
        hits = getattr(lim, "_hits", None)
        if hits is not None:
            try:
                hits.clear()
            except Exception:
                pass


@pytest.fixture()
def chat_env(tmp_db, monkeypatch):
    """假模型 + 假 provider + 假 Key + 临时库；零真实网络/LLM。"""
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod
    from fastapi.testclient import TestClient

    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "TAVILY_API_KEY", FAKE_KEY)
    monkeypatch.setattr(cfg, "TAVILY_BASE_URL", "https://api.tavily.com")
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_SESSION", 3)
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_USER_DAY", 20)

    provider = {"calls": [], "fail": False}

    class FakeTavilyProvider:
        def __init__(self, client=None):
            self._client = client

        def search(self, query, max_results=None):
            provider["calls"].append(query)
            if provider["fail"]:
                raise svc.UpstreamError("upstream_error")
            return [_raw_citation()]

    monkeypatch.setattr(svc, "TavilyProvider", FakeTavilyProvider)

    llm_holder = {"llm": None}
    monkeypatch.setattr(llm_mod, "LLM", lambda: llm_holder["llm"])
    monkeypatch.setattr(orch, "LLM", lambda: llm_holder["llm"])

    _clear_chat_limiters()
    from app.main import app
    with TestClient(app) as c:
        yield SimpleNamespace(client=c, provider=provider, llm=llm_holder)
    _clear_chat_limiters()


def test_chat_api_web_search_allowed_keeps_response_shape(chat_env):
    """放行：原 9 键全在（允许 013 additive 5 字段）、tool_calls 含 web_search、provider 调用 1 次。"""
    _assert_no_repo_db()
    chat_env.llm["llm"] = FakeChatLLM([
        _tool_msg("web_search", {"query": SEARCH_QUERY})])

    r = chat_env.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert r.status_code == 200, r.text
    body = r.json()

    _assert_chat_response_shape(body)
    ws = [tc for tc in body["tool_calls"] if tc.get("name") == "web_search"]
    assert len(ws) == 1
    assert ws[0]["args"] == {"query": SEARCH_QUERY}
    assert chat_env.provider["calls"] == [SEARCH_QUERY]
    _assert_no_repo_db()


def test_chat_api_search_cache_hit_after_chat(chat_env):
    """随后 GET /api/evidence/search?q=<同词> → from_cache=True，provider 计数仍 1。"""
    _assert_no_repo_db()
    chat_env.llm["llm"] = FakeChatLLM([
        _tool_msg("web_search", {"query": SEARCH_QUERY})])

    r = chat_env.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert r.status_code == 200, r.text
    assert chat_env.provider["calls"] == [SEARCH_QUERY]

    r2 = chat_env.client.get("/api/evidence/search",
                             params={"q": SEARCH_QUERY})
    assert r2.status_code == 200, r2.text
    data = r2.json()
    assert data.get("ok") is True
    assert data.get("query") == SEARCH_QUERY
    assert data.get("from_cache") is True
    assert chat_env.provider["calls"] == [SEARCH_QUERY]
    _assert_no_repo_db()


def test_chat_api_fourth_call_blocked_by_session_budget(chat_env):
    """每会话第 4 次触发预算拦截 → provider 不再调用且 tool_calls 不含该项。"""
    _assert_no_repo_db()
    queries = [f"宽窄巷子 现在要预约吗 {i}" for i in range(4)]
    chat_env.llm["llm"] = FakeChatLLM(
        [_tool_msg("web_search", {"query": q}) for q in queries])

    sid = None
    bodies = []
    for _ in range(4):
        payload = {"text": TIME_SENSITIVE_TEXT}
        if sid:
            payload["session_id"] = sid
        r = chat_env.client.post("/api/chat", json=payload)
        assert r.status_code == 200, r.text
        body = r.json()
        sid = body["session_id"]
        bodies.append(body)

    for i, body in enumerate(bodies[:3]):
        ws = [tc for tc in body["tool_calls"]
              if tc.get("name") == "web_search"]
        assert len(ws) == 1, f"第 {i + 1} 次应放行"
        assert ws[0]["args"] == {"query": queries[i]}

    assert chat_env.provider["calls"] == queries[:3]
    assert not any(tc.get("name") == "web_search"
                   for tc in bodies[3]["tool_calls"])
    _assert_chat_response_shape(bodies[3])
    _assert_no_repo_db()


def test_chat_api_upstream_failure_still_returns_200(chat_env):
    """上游失败不影响回复（200，非 500）。"""
    _assert_no_repo_db()
    chat_env.provider["fail"] = True
    chat_env.llm["llm"] = FakeChatLLM([
        _tool_msg("web_search", {"query": SEARCH_QUERY})])

    r = chat_env.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert r.status_code == 200, r.text
    body = r.json()
    _assert_chat_response_shape(body)
    assert body.get("reply")
    # 闸门通过后确实尝试过上游（失败被吞，不报错）
    assert chat_env.provider["calls"] == [SEARCH_QUERY]
    _assert_no_repo_db()


def test_chat_api_not_configured_does_not_consume_budget(chat_env, monkeypatch):
    """无 Key（not_configured）：/api/chat 的 web_search 不消耗预算、不触达上游。"""
    _assert_no_repo_db()
    from app.services import conversation as convo_mod
    from app.services.conversation.models import Conversation

    cfg = _config()
    svc = _svc()
    monkeypatch.setattr(cfg, "TAVILY_API_KEY", "")

    def fake_chat(sid, text, **kw):
        conv = Conversation(session_id="sess-not-configured")
        conv.messages = [{"role": "assistant", "content": "（降级回复）"}]
        conv.turn = 1
        conv.tool_calls = [
            {"name": "web_search", "args": {"query": SEARCH_QUERY}}]
        return conv

    monkeypatch.setattr(convo_mod, "chat", fake_chat)

    r = chat_env.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert r.status_code == 200, r.text
    body = r.json()
    _assert_chat_response_shape(body)
    assert body["session_id"] == "sess-not-configured"
    # 未配置：零上游、预算 dict 无该会话计数
    assert chat_env.provider["calls"] == []
    assert _budget_dict(svc) == {}
    assert _budget_count(svc, "session:sess-not-configured") is None
    _assert_no_repo_db()


def test_chat_api_cache_hit_does_not_consume_budget(chat_env):
    """缓存命中：不消耗预算，上游 provider 不被再次调用。"""
    _assert_no_repo_db()
    svc = _svc()

    # 预热缓存（不经过 /api/chat，不消耗预算）
    warm = svc.search_with_cache(SEARCH_QUERY, force_refresh=False)
    assert warm["ok"] is True
    assert warm["from_cache"] is False
    assert chat_env.provider["calls"] == [SEARCH_QUERY]
    assert svc.is_cache_hit(SEARCH_QUERY) is True
    assert _budget_dict(svc) == {}

    chat_env.llm["llm"] = FakeChatLLM([
        _tool_msg("web_search", {"query": SEARCH_QUERY})])
    r = chat_env.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert r.status_code == 200, r.text
    body = r.json()
    _assert_chat_response_shape(body)
    sid = body["session_id"]

    # 缓存命中：预算不增、上游不增
    assert chat_env.provider["calls"] == [SEARCH_QUERY]
    assert _budget_count(svc, f"session:{sid}") is None
    assert _budget_dict(svc) == {}
    ws = [tc for tc in body["tool_calls"] if tc.get("name") == "web_search"]
    assert len(ws) == 1
    _assert_no_repo_db()


def test_chat_api_upstream_request_consumes_budget(chat_env):
    """真正触达上游时消耗预算（会话计数 +1）。"""
    _assert_no_repo_db()
    svc = _svc()
    chat_env.llm["llm"] = FakeChatLLM([
        _tool_msg("web_search", {"query": SEARCH_QUERY})])

    r = chat_env.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert r.status_code == 200, r.text
    body = r.json()
    sid = body["session_id"]
    assert chat_env.provider["calls"] == [SEARCH_QUERY]
    assert _budget_count(svc, f"session:{sid}") == 1
    _assert_no_repo_db()


def test_is_cache_hit_helper_safe_and_expiry(monkeypatch):
    """is_cache_hit：非法/空 query 安全返回 False；过期缓存返回 False。"""
    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "TAVILY_API_KEY", FAKE_KEY)
    monkeypatch.setattr(cfg, "WEB_SEARCH_CACHE_TTL_SECONDS", 60)

    class _FakeProvider:
        def __init__(self, client=None):
            pass

        def search(self, query, max_results=None):
            return [_raw_citation()]

    monkeypatch.setattr(svc, "TavilyProvider", _FakeProvider)

    assert svc.is_cache_hit("") is False
    assert svc.is_cache_hit("   ") is False
    assert svc.is_cache_hit(None) is False
    assert svc.is_cache_hit(123) is False
    assert svc.is_cache_hit("字" * 201) is False
    assert svc.is_cache_hit(SEARCH_QUERY) is False

    assert svc.search_with_cache(SEARCH_QUERY)["ok"] is True
    assert svc.is_cache_hit(SEARCH_QUERY) is True
    assert svc.is_cache_hit(SEARCH_QUERY, now=datetime.now() + timedelta(days=1)) is False


# ---------------------------------------------------------------------------
# 七、R3 加固：非 dict args 不得抛异常（FR-015：校验失败只丢弃不报错）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tc",
    [
        {"name": "web_search", "args": ["x"]},
        {"name": "web_search", "args": "x"},
        {"name": "web_search", "args": 123},
        {"name": "generate_itinerary", "args": ["x"]},
        {"name": "generate_itinerary", "args": "x"},
    ],
)
def test_sanitize_non_dict_args_does_not_raise_and_drops(tc):
    """args 为非 dict（list/str/int）→ 不抛异常且该项被丢弃。"""
    p = _policies()
    out = p._sanitize_tool_calls(
        [tc], TIME_SENSITIVE_TEXT, has_itinerary=True, allow_web_search=True)
    assert out == []
    out_gen = p._sanitize_tool_calls(
        [tc], "帮我排一下行程", has_itinerary=False, allow_web_search=True)
    assert out_gen == []


@pytest.mark.parametrize("raw_args", [["x"], "x"])
def test_chat_api_non_dict_args_returns_200_without_web_search(
        chat_env, raw_args):
    """模型返回非 dict args（list/str）→ /api/chat 仍 200 且无 web_search 项。"""
    _assert_no_repo_db()
    chat_env.llm["llm"] = FakeChatLLM([
        _tool_msg("web_search", raw_args),
        _text_msg("我先用文字回答你。"),
    ])

    r = chat_env.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert r.status_code == 200, r.text
    body = r.json()
    _assert_chat_response_shape(body)
    assert not any(tc.get("name") == "web_search"
                   for tc in body["tool_calls"])
    assert chat_env.provider["calls"] == []
    _assert_no_repo_db()
