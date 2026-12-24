"""T003：策略模式开关与 Conversation 内部字段（guidance-eval 契约 C1）

守住的边界：
  - GUIDANCE_STRATEGY 默认 guided，可被环境变量覆盖（strip + lower 规范化）；
  - Conversation 有内部 guidance 字段，但 to_dict() 绝不外泄；
  - conversation.chat 接受末尾可选 strategy_mode（baseline / guided / None），
    非法值抛 ValueError，None 回读 GUIDANCE_STRATEGY；
  - 公开 /api/chat 不接受客户端 strategy 参数（body 里塞了也无效），
    响应不出现 guidance 字段 —— OpenAPI 契约不变（由 test_openapi_contract.py 另行守住）。

零真实 LLM / 网络副作用：LLM 一律 Fake，router 测试拦截服务层调用。
"""
import importlib
from types import SimpleNamespace

import pytest

# ── Fake LLM（与 test_orchestrator 同款：按剧本回话，零真调用）──


class FakeLLM:

    def __init__(self, extract=None, replies=None):
        self.extract = extract if extract is not None else {}
        self.replies = list(replies or [])

    def json_chat(self, messages, **kw):
        return self.extract

    def chat_raw(self, messages, **kw):
        if self.replies:
            return self.replies.pop(0)
        return SimpleNamespace(content="（默认回复）", tool_calls=None)


@pytest.fixture()
def config_module(monkeypatch):
    """可控的 app.core.config：测试内重载读环境变量，结束后按还原后的 env 重载回去。"""
    import os

    import app.core.config as cfg
    monkeypatch.delenv("GUIDANCE_STRATEGY", raising=False)
    importlib.reload(cfg)
    yield cfg
    # ⚠️ teardown 先清掉本测试可能 setenv 的值再重载：夹具 teardown 早于
    #    monkeypatch 还原执行，不先 pop 的话非法/覆盖值会残留在 config 模块里，
    #    污染同进程后续测试的 chat() 默认策略读取。
    os.environ.pop("GUIDANCE_STRATEGY", None)
    importlib.reload(cfg)


@pytest.fixture(autouse=True)
def _clean_anon():
    from app.services import conversation as convo
    convo._ANON_SESSIONS.clear()
    yield
    convo._ANON_SESSIONS.clear()


# ── T004：GUIDANCE_STRATEGY 配置 ──

def test_guidance_strategy_defaults_to_guided(config_module):
    assert config_module.GUIDANCE_STRATEGY == "guided"


def test_guidance_strategy_reads_env_normalized(config_module, monkeypatch):
    monkeypatch.setenv("GUIDANCE_STRATEGY", "  BASELINE ")
    importlib.reload(config_module)
    assert config_module.GUIDANCE_STRATEGY == "baseline"


# ── T005：Conversation 内部字段 ──

def test_conversation_has_internal_guidance_field():
    from app.services.conversation.models import Conversation
    conv = Conversation(session_id="s1")
    assert conv.guidance is None
    conv.guidance = {"strategy_mode": "guided"}
    assert conv.guidance == {"strategy_mode": "guided"}


def test_conversation_to_dict_excludes_guidance():
    from app.services.conversation.models import Conversation
    conv = Conversation(session_id="s1", turn=1)
    conv.guidance = {"strategy_mode": "guided", "action": "offer_scene_options"}
    d = conv.to_dict()
    assert "guidance" not in d
    # 其余契约字段不受影响
    assert set(d) == {"session_id", "messages", "profile", "turn",
                      "ready", "created_at"}


# ── T006：chat 的 strategy_mode 参数 ──

def test_chat_accepts_strategy_mode_values(seed_beijing):
    """baseline / guided / None 三种取值都能正常走完一轮（行为与改造前一致）"""
    from app.services import conversation as convo

    for mode in (None, "baseline", "guided"):
        fake = FakeLLM(extract={"primary": "恢复/逃离"},
                       replies=[SimpleNamespace(content="好，想放松。", tool_calls=None)])
        conv = convo.chat(None, "太累了想出去走走", llm=fake, strategy_mode=mode)
        assert conv.messages[-1]["role"] == "assistant"
        assert conv.tool_calls == []


def test_chat_invalid_strategy_mode_raises(seed_beijing):
    from app.services import conversation as convo
    fake = FakeLLM()
    with pytest.raises(ValueError):
        convo.chat(None, "你好", llm=fake, strategy_mode="aggressive")
    # 非法模式必须在任何 LLM 调用之前就被拦下
    assert fake.replies == []


@pytest.mark.parametrize("env_value", ["baseline", "guided"])
def test_chat_none_reads_config(config_module, monkeypatch, seed_beijing, env_value):
    """strategy_mode=None 回读 GUIDANCE_STRATEGY；合法配置值不报错"""
    monkeypatch.setenv("GUIDANCE_STRATEGY", env_value)
    importlib.reload(config_module)
    from app.services import conversation as convo
    fake = FakeLLM(extract={}, replies=[SimpleNamespace(content="你好呀", tool_calls=None)])
    conv = convo.chat(None, "你好", llm=fake, strategy_mode=None)
    assert conv.messages[-1]["content"] == "你好呀"


def test_chat_none_with_invalid_config_raises(config_module, monkeypatch, seed_beijing):
    """C1：配置非法值必须明确报错，不允许静默回退 baseline"""
    monkeypatch.setenv("GUIDANCE_STRATEGY", "bogus")
    importlib.reload(config_module)
    from app.services import conversation as convo
    with pytest.raises(ValueError):
        convo.chat(None, "你好", llm=FakeLLM(), strategy_mode=None)


# ── C1：公开 router 不接受客户端 strategy 参数 ──

def test_api_chat_ignores_client_strategy_mode(monkeypatch, tmp_db):
    """/api/chat body 里塞 strategy_mode 不改变服务端模式：
    router 根本不把它传给 conversation.chat，响应也不出现 guidance 字段。
    服务层调用被拦截，不触达真实 LLM 与业务库（tmp_db 只提供 cities 查询的空表）。"""
    from fastapi.testclient import TestClient

    from app.main import app
    import app.routers.chat as chat_router
    from app.services.conversation.models import Conversation

    captured = {}

    def spy_chat(sid, text, **kwargs):
        captured["kwargs"] = kwargs
        conv = Conversation(session_id="t-client-strategy",
                            created_at="2026-01-01T00:00:00")
        conv.messages.append({"role": "user", "content": text})
        conv.messages.append({"role": "assistant", "content": "好的。"})
        conv.turn = 1
        return conv

    monkeypatch.setattr(chat_router.convo_svc, "chat", spy_chat)

    client = TestClient(app)
    resp = client.post("/api/chat", json={
        "text": "你好",
        "session_id": None,
        "strategy_mode": "baseline",   # 客户端想改模式
        "strategy": "guided",
    })
    assert resp.status_code == 200
    # router 没有把任何 strategy 参数转发给服务层
    assert "strategy_mode" not in captured["kwargs"]
    # 响应里也不出现 guidance 决策字段
    assert "guidance" not in resp.json()
