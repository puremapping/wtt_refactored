"""US2-C（T014）：simulation/replay.py 的 record-replay 行为测试。

约束引用：data-model.md RecordReplayEntry / ReplayMetadata 全部字段；
spec.md FR-014 / SC-005（相同指纹回放零外部调用且结果一致，指纹失配拒绝静默回放）。

全部用假 inner LLM，零真实模型 / 网络调用。
"""
import json
from types import SimpleNamespace

import pytest

from app.services.conversation.simulation.replay import (
    CACHE_VERSION,
    ReplayMismatchError,
    ReplayableLLM,
    canonical_json,
    recording_filename,
    request_hash,
)


# ---------------------------------------------------------------------------
# 假 inner LLM：零外部调用，记录调用次数
# ---------------------------------------------------------------------------
class FakeInnerLLM:
    """可注入的假 LLM，行为确定；任何调用都会被计数。"""

    def __init__(self):
        self.calls = {"json_chat": 0, "chat": 0, "chat_raw": 0}

    def json_chat(self, messages, temperature=0.1):
        self.calls["json_chat"] += 1
        return {
            "message": "周末想去成都吃火锅",
            "disclosures": [{"fact_id": "f1", "evidence_span": "成都"}],
        }

    def chat(self, messages, temperature=0.3, model=None, force_json=False):
        self.calls["chat"] += 1
        return "想去成都玩两天，带家人。"

    def chat_raw(self, messages, temperature=0.3, model=None,
                 tools=None, tool_choice="auto"):
        self.calls["chat_raw"] += 1
        if tools:
            return SimpleNamespace(
                content=None,
                tool_calls=[
                    SimpleNamespace(
                        id="call_1",
                        type="function",
                        function=SimpleNamespace(
                            name="search_attractions",
                            arguments='{"city": "成都"}',
                        ),
                    )
                ],
            )
        return SimpleNamespace(content="你好，想去哪里玩？", tool_calls=None)


def make_metadata(**overrides):
    """符合 ReplayMetadata 全字段约束的合法 metadata（prompt_hash 由实现按请求计算）。"""
    base = {
        "component": "target_llm",
        "persona_id": "g1-family-chengdu",
        "persona_hash": "sha256:" + "a" * 64,
        "strategy_mode": "guided",
        "strategy_version": "guided.v1",
        "model_id": "fake",
        "params": {"temperature": 0.3},
    }
    base.update(overrides)
    return base


MESSAGES = [
    {"role": "system", "content": "你是旅行助手"},
    {"role": "user", "content": "我想周末出去玩"},
]


# ---------------------------------------------------------------------------
# 基础：canonical JSON / 哈希 / 文件名安全规则
# ---------------------------------------------------------------------------
class TestCanonicalHashing:
    def test_canonical_json_is_key_order_independent(self):
        a = {"b": 1, "a": {"d": 2, "c": 3}}
        b = {"a": {"c": 3, "d": 2}, "b": 1}
        assert canonical_json(a) == canonical_json(b)

    def test_request_hash_has_sha256_prefix_and_is_stable(self):
        payload = {"messages": MESSAGES, "temperature": 0.3}
        h1 = request_hash(payload)
        h2 = request_hash({"temperature": 0.3, "messages": MESSAGES})
        assert h1.startswith("sha256:")
        assert len(h1) == len("sha256:") + 64
        assert h1 == h2

    def test_recording_filename_safety_rule(self):
        h = "sha256:abcdef123456"
        assert recording_filename(h) == h.replace(":", "_") + ".json"
        assert ":" not in recording_filename(h)
        assert recording_filename(h).endswith(".json")


# ---------------------------------------------------------------------------
# passthrough 模式：直接透传 inner，不产生录制文件
# ---------------------------------------------------------------------------
class TestPassthroughMode:
    def test_passthrough_returns_inner_response_and_counts_calls(self, tmp_path):
        inner = FakeInnerLLM()
        rllm = ReplayableLLM(inner=inner, mode="passthrough",
                             replay_dir=str(tmp_path / "cache"),
                             metadata=make_metadata())
        assert rllm.json_chat(MESSAGES) == inner.json_chat(MESSAGES)
        assert rllm.chat(MESSAGES, force_json=True) == "想去成都玩两天，带家人。"
        assert inner.calls["json_chat"] == 2  # 第一次是 rllm 转发，第二次是断言取值
        msg = rllm.chat_raw(MESSAGES, tools=[{"type": "function"}])
        assert msg.tool_calls[0].function.name == "search_attractions"
        assert inner.calls["chat_raw"] == 1

    def test_passthrough_writes_no_files(self, tmp_path):
        cache = tmp_path / "cache"
        cache.mkdir()
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="passthrough",
                             replay_dir=str(cache), metadata=make_metadata())
        rllm.json_chat(MESSAGES)
        rllm.chat(MESSAGES)
        rllm.chat_raw(MESSAGES)
        assert list(cache.iterdir()) == []

    def test_passthrough_without_inner_raises(self):
        with pytest.raises(ValueError):
            ReplayableLLM(inner=None, mode="passthrough")


# ---------------------------------------------------------------------------
# record 模式：写 ReplayReplayEntry 全字段，文件名安全，不含 API key
# ---------------------------------------------------------------------------
class TestRecordMode:
    def test_record_writes_entry_with_all_fields(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        rllm.json_chat(MESSAGES)
        rllm.chat(MESSAGES, force_json=True)
        rllm.chat_raw(MESSAGES, tools=[{"type": "function", "function": {}}])

        files = sorted(p.name for p in cache.iterdir())
        assert len(files) == 3
        for name in files:
            assert name.endswith(".json")
            assert ":" not in name
            entry = json.loads((cache / name).read_text(encoding="utf-8"))
            # RecordReplayEntry 全字段
            assert entry["cache_version"] == CACHE_VERSION == "guidance-replay.v1"
            assert entry["request_hash"].startswith("sha256:")
            md = entry["metadata"]
            # ReplayMetadata 全字段
            assert md["component"] == "target_llm"
            assert md["persona_id"] == "g1-family-chengdu"
            assert md["persona_hash"].startswith("sha256:")
            assert md["strategy_mode"] == "guided"
            assert md["strategy_version"] == "guided.v1"
            assert md["prompt_hash"].startswith("sha256:")
            assert md["model_id"] == "fake"
            assert md["params"] == {"temperature": 0.3}
            assert isinstance(entry["response"], dict)

    def test_record_json_chat_response_round_trips_value(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        value = rllm.json_chat(MESSAGES)
        assert value["message"] == "周末想去成都吃火锅"

    def test_record_chat_raw_serializes_tool_calls(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        msg = rllm.chat_raw(MESSAGES, tools=[{"type": "function", "function": {}}])
        assert msg.tool_calls[0].function.name == "search_attractions"  # 返回原始对象

        files = list(cache.iterdir())
        entry = json.loads(files[0].read_text(encoding="utf-8"))
        resp = entry["response"]
        assert resp["kind"] == "chat_raw"
        assert resp["value"]["content"] is None
        tc = resp["value"]["tool_calls"][0]
        assert tc["function"]["name"] == "search_attractions"
        assert json.loads(tc["function"]["arguments"]) == {"city": "成都"}

    def test_record_never_writes_api_key(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(
            inner=FakeInnerLLM(), mode="record", replay_dir=str(cache),
            metadata=make_metadata(params={"temperature": 0.7}),
        )
        rllm.json_chat(MESSAGES)
        for p in cache.iterdir():
            text = p.read_text(encoding="utf-8")
            assert "api_key" not in text.lower()
            assert "GLM_API_KEY" not in text
            assert "test-key-not-real" not in text

    def test_record_rejects_api_key_in_params(self, tmp_path):
        with pytest.raises(ValueError):
            ReplayableLLM(
                inner=FakeInnerLLM(), mode="record",
                replay_dir=str(tmp_path / "cache"),
                metadata=make_metadata(params={"api_key": "sk-secret"}),
            )

    def test_record_rejects_invalid_metadata(self, tmp_path):
        # strategy_mode 必须是 baseline/guided
        with pytest.raises(ValueError):
            ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                          replay_dir=str(tmp_path / "c1"),
                          metadata=make_metadata(strategy_mode="turbo"))
        # strategy_version 非空
        with pytest.raises(ValueError):
            ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                          replay_dir=str(tmp_path / "c2"),
                          metadata=make_metadata(strategy_version=""))
        # component 枚举
        with pytest.raises(ValueError):
            ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                          replay_dir=str(tmp_path / "c3"),
                          metadata=make_metadata(component="other"))

    def test_record_without_inner_raises(self, tmp_path):
        with pytest.raises(ValueError):
            ReplayableLLM(inner=None, mode="record",
                          replay_dir=str(tmp_path / "cache"),
                          metadata=make_metadata())

    def test_record_is_atomic_no_temp_files_left(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        rllm.json_chat(MESSAGES)
        rllm.chat(MESSAGES)
        leftovers = [p.name for p in cache.iterdir()
                     if not p.name.endswith(".json")]
        assert leftovers == []


# ---------------------------------------------------------------------------
# replay 模式：零 inner 调用、响应一致
# ---------------------------------------------------------------------------
class TestReplayMode:
    def _record_all(self, cache):
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        rllm.json_chat(MESSAGES)
        rllm.chat(MESSAGES, force_json=True)
        rllm.chat_raw(MESSAGES, tools=[{"type": "function", "function": {}}])
        return rllm

    def test_replay_returns_identical_responses_with_zero_inner_calls(self, tmp_path):
        cache = tmp_path / "cache"
        self._record_all(cache)

        # inner 若被调用会立刻失败 —— 证明回放零内部模型调用
        def _boom(*a, **k):
            raise AssertionError("replay 模式不得调用 inner LLM")

        inner = SimpleNamespace(json_chat=_boom, chat=_boom, chat_raw=_boom)
        replay = ReplayableLLM(inner=inner, mode="replay",
                               replay_dir=str(cache), metadata=make_metadata())

        v = replay.json_chat(MESSAGES)
        assert v == {
            "message": "周末想去成都吃火锅",
            "disclosures": [{"fact_id": "f1", "evidence_span": "成都"}],
        }
        assert replay.chat(MESSAGES, force_json=True) == "想去成都玩两天，带家人。"
        msg = replay.chat_raw(MESSAGES, tools=[{"type": "function", "function": {}}])
        assert msg.content is None
        assert msg.tool_calls[0].function.name == "search_attractions"
        assert json.loads(msg.tool_calls[0].function.arguments) == {"city": "成都"}

    def test_replay_repeated_calls_are_consistent(self, tmp_path):
        cache = tmp_path / "cache"
        self._record_all(cache)
        replay = ReplayableLLM(inner=None, mode="replay",
                               replay_dir=str(cache), metadata=make_metadata())
        a = replay.json_chat(MESSAGES)
        b = replay.json_chat(MESSAGES)
        assert a == b

    def test_replay_works_without_inner(self, tmp_path):
        cache = tmp_path / "cache"
        self._record_all(cache)
        replay = ReplayableLLM(inner=None, mode="replay",
                               replay_dir=str(cache), metadata=make_metadata())
        assert replay.chat(MESSAGES, force_json=True) == "想去成都玩两天，带家人。"

    def test_replay_chat_raw_without_tool_calls(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        rllm.chat_raw(MESSAGES)  # 无 tools → content 字符串、无 tool_calls
        replay = ReplayableLLM(inner=None, mode="replay",
                               replay_dir=str(cache), metadata=make_metadata())
        msg = replay.chat_raw(MESSAGES)
        assert msg.content == "你好，想去哪里玩？"
        assert not msg.tool_calls


# ---------------------------------------------------------------------------
# 指纹失配：拒绝静默回放
# ---------------------------------------------------------------------------
class TestReplayMismatch:
    def _record(self, cache, metadata=None):
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache),
                             metadata=metadata or make_metadata())
        rllm.json_chat(MESSAGES)
        return rllm

    def _replay(self, cache, metadata=None):
        return ReplayableLLM(inner=None, mode="replay",
                             replay_dir=str(cache),
                             metadata=metadata or make_metadata())

    def test_strategy_mode_mismatch_raises(self, tmp_path):
        cache = tmp_path / "cache"
        self._record(cache)
        with pytest.raises(ReplayMismatchError):
            self._replay(cache, make_metadata(strategy_mode="baseline")).json_chat(MESSAGES)

    def test_strategy_version_mismatch_raises(self, tmp_path):
        cache = tmp_path / "cache"
        self._record(cache)
        with pytest.raises(ReplayMismatchError):
            self._replay(cache, make_metadata(strategy_version="guided.v2")).json_chat(MESSAGES)

    def test_persona_hash_mismatch_raises(self, tmp_path):
        cache = tmp_path / "cache"
        self._record(cache)
        with pytest.raises(ReplayMismatchError):
            self._replay(cache, make_metadata(persona_hash="sha256:" + "b" * 64)).json_chat(MESSAGES)

    def test_persona_id_mismatch_raises(self, tmp_path):
        cache = tmp_path / "cache"
        self._record(cache)
        with pytest.raises(ReplayMismatchError):
            self._replay(cache, make_metadata(persona_id="other-persona")).json_chat(MESSAGES)

    def test_model_id_mismatch_raises(self, tmp_path):
        cache = tmp_path / "cache"
        self._record(cache)
        with pytest.raises(ReplayMismatchError):
            self._replay(cache, make_metadata(model_id="glm-4-flash")).json_chat(MESSAGES)

    def test_params_mismatch_raises(self, tmp_path):
        cache = tmp_path / "cache"
        self._record(cache)
        with pytest.raises(ReplayMismatchError):
            self._replay(cache, make_metadata(params={"temperature": 0.9})).json_chat(MESSAGES)

    def test_changed_prompt_raises_not_returns_old_result(self, tmp_path):
        cache = tmp_path / "cache"
        self._record(cache)
        replay = self._replay(cache)
        with pytest.raises(ReplayMismatchError):
            replay.json_chat([{"role": "user", "content": "换了一个完全不同的提问"}])

    def test_missing_recording_raises_not_silent(self, tmp_path):
        cache = tmp_path / "cache"
        cache.mkdir()
        replay = self._replay(cache)
        with pytest.raises(ReplayMismatchError):
            replay.json_chat(MESSAGES)

    def test_wrong_cache_version_rejected(self, tmp_path):
        import os
        cache = tmp_path / "cache"
        self._record(cache)
        # 篡改 cache_version 模拟旧格式缓存
        for p in cache.iterdir():
            entry = json.loads(p.read_text(encoding="utf-8"))
            entry["cache_version"] = "guidance-replay.v0"
            p.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ReplayMismatchError):
            self._replay(cache).json_chat(MESSAGES)


# ---------------------------------------------------------------------------
# 录制与回放使用同一请求哈希 → 同一文件
# ---------------------------------------------------------------------------
class TestFingerprintStability:
    def test_same_request_maps_to_same_recording(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        rllm.json_chat(MESSAGES, temperature=0.1)
        rllm.json_chat(MESSAGES, temperature=0.1)
        files = list(cache.iterdir())
        assert len(files) == 1  # 同指纹 → 同一个文件，不重复堆积

    def test_different_temperature_maps_to_different_file(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        rllm.json_chat(MESSAGES, temperature=0.1)
        rllm.json_chat(MESSAGES, temperature=0.7)
        assert len(list(cache.iterdir())) == 2

    def test_replay_after_record_is_bit_identical_value(self, tmp_path):
        cache = tmp_path / "cache"
        rllm = ReplayableLLM(inner=FakeInnerLLM(), mode="record",
                             replay_dir=str(cache), metadata=make_metadata())
        recorded = rllm.json_chat(MESSAGES)
        replay = ReplayableLLM(inner=None, mode="replay",
                               replay_dir=str(cache), metadata=make_metadata())
        assert replay.json_chat(MESSAGES) == recorded


# ---------------------------------------------------------------------------
# 模式参数本身
# ---------------------------------------------------------------------------
class TestModeValidation:
    def test_unknown_mode_raises(self, tmp_path):
        with pytest.raises(ValueError):
            ReplayableLLM(inner=None, mode="teleport", replay_dir=str(tmp_path))

    def test_record_and_replay_require_replay_dir(self, tmp_path):
        with pytest.raises(ValueError):
            ReplayableLLM(inner=FakeInnerLLM(), mode="record", replay_dir=None)
        with pytest.raises(ValueError):
            ReplayableLLM(inner=None, mode="replay", replay_dir=None)

    def test_replay_requires_metadata(self, tmp_path):
        with pytest.raises(ValueError):
            ReplayableLLM(inner=None, mode="replay",
                          replay_dir=str(tmp_path / "cache"), metadata=None)
