#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Record-Replay 回放适配器（US2-C，T019）。

为模拟评估提供可注入 LLM 的录制/回放包装：
  - passthrough：直接转发 inner LLM，不写任何文件；
  - record：调用 inner LLM 并把响应按 canonical 请求哈希原子写入回放缓存；
  - replay：零 inner 调用，按相同指纹读取缓存并还原响应。

约束引用（specs/004-dialogue-guidance-eval）：
  - data-model.md RecordReplayEntry / ReplayMetadata 全字段；
  - spec.md FR-014 / SC-005：相同指纹回放零外部调用且结果一致，
    指纹失配必须抛错拒绝静默回放；
  - contracts C8/C9：不写 API key，默认零真实模型/网络调用。

文件名固定为 `request_hash.replace(':', '_') + '.json'`，保证跨平台安全。
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

CACHE_VERSION = "guidance-replay.v1"

VALID_MODES = ("passthrough", "record", "replay")
VALID_COMPONENTS = ("target_llm", "simulator_llm")
VALID_STRATEGY_MODES = ("baseline", "guided")

# metadata.params 只允许公开推理参数；这些键一律拒绝写入
_FORBIDDEN_PARAM_KEYS = {
    "api_key", "apikey", "key", "secret", "token",
    "authorization", "auth", "password", "credential",
}

# ReplayMetadata 必填字段（prompt_hash 由本模块按请求计算，不由调用方传入）
_REQUIRED_METADATA_FIELDS = (
    "component", "persona_id", "persona_hash", "strategy_mode",
    "strategy_version", "model_id", "params",
)


class ReplayMismatchError(RuntimeError):
    """回放缓存指纹失配或缺失：拒绝静默返回旧录制结果。"""


# ---------------------------------------------------------------------------
# canonical JSON / 哈希 / 文件名
# ---------------------------------------------------------------------------
def canonical_json(obj: Any) -> str:
    """键排序、无空白、保留非 ASCII 的确定性 JSON 序列化。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def request_hash(payload: Any) -> str:
    """canonical JSON 的 sha256，带 `sha256:` 前缀。"""
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def prompt_hash(messages: Any) -> str:
    """消息列表的 sha256 指纹，带 `sha256:` 前缀。"""
    return request_hash(messages)


def recording_filename(hash_value: str) -> str:
    """安全文件名：`request_hash.replace(':', '_') + '.json'`。"""
    return hash_value.replace(":", "_") + ".json"


# ---------------------------------------------------------------------------
# chat_raw message 的序列化与还原
# ---------------------------------------------------------------------------
def _get(obj: Any, name: str, default: Any = None) -> Any:
    """兼容 SimpleNamespace / pydantic 对象 / dict 的属性读取。"""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def serialize_message(message: Any) -> dict:
    """把 chat_raw 返回的 message 对象序列化为可 JSON 化的 dict。

    保留 content 与 tool_calls（含 id/type/function.name/function.arguments）。
    """
    tool_calls_raw = _get(message, "tool_calls")
    tool_calls = None
    if tool_calls_raw:
        tool_calls = []
        for tc in tool_calls_raw:
            fn = _get(tc, "function") or {}
            tool_calls.append({
                "id": _get(tc, "id"),
                "type": _get(tc, "type", "function"),
                "function": {
                    "name": _get(fn, "name"),
                    "arguments": _get(fn, "arguments"),
                },
            })
    return {
        "role": _get(message, "role", "assistant"),
        "content": _get(message, "content"),
        "tool_calls": tool_calls,
    }


def restore_message(data: dict) -> SimpleNamespace:
    """把序列化后的 message dict 还原为带 .content / .tool_calls 的对象。"""
    tool_calls = None
    if data.get("tool_calls"):
        tool_calls = [
            SimpleNamespace(
                id=tc.get("id"),
                type=tc.get("type", "function"),
                function=SimpleNamespace(
                    name=(tc.get("function") or {}).get("name"),
                    arguments=(tc.get("function") or {}).get("arguments"),
                ),
            )
            for tc in data["tool_calls"]
        ]
    return SimpleNamespace(
        role=data.get("role", "assistant"),
        content=data.get("content"),
        tool_calls=tool_calls,
    )


# ---------------------------------------------------------------------------
# metadata 校验
# ---------------------------------------------------------------------------
def _validate_metadata(metadata: dict) -> dict:
    if not isinstance(metadata, dict):
        raise ValueError("metadata 必须是 dict（ReplayMetadata 全字段）")
    missing = [f for f in _REQUIRED_METADATA_FIELDS if f not in metadata]
    if missing:
        raise ValueError(f"metadata 缺少字段: {', '.join(missing)}")
    if metadata["component"] not in VALID_COMPONENTS:
        raise ValueError(f"metadata.component 必须是 {VALID_COMPONENTS} 之一")
    if metadata["strategy_mode"] not in VALID_STRATEGY_MODES:
        raise ValueError(f"metadata.strategy_mode 必须是 {VALID_STRATEGY_MODES} 之一")
    if not isinstance(metadata["strategy_version"], str) or not metadata["strategy_version"]:
        raise ValueError("metadata.strategy_version 必须是非空字符串")
    if not isinstance(metadata["model_id"], str) or not metadata["model_id"]:
        raise ValueError("metadata.model_id 必须是非空字符串")
    params = metadata["params"]
    if not isinstance(params, dict):
        raise ValueError("metadata.params 必须是 dict")
    lowered = {str(k).lower() for k in params}
    bad = lowered & _FORBIDDEN_PARAM_KEYS
    if bad:
        raise ValueError(f"metadata.params 不得包含密钥类字段: {', '.join(sorted(bad))}")
    if not isinstance(metadata["persona_id"], str) or not metadata["persona_id"]:
        raise ValueError("metadata.persona_id 必须是非空字符串")
    if not isinstance(metadata["persona_hash"], str) or not metadata["persona_hash"].startswith("sha256:"):
        raise ValueError("metadata.persona_hash 必须是 sha256: 前缀哈希")
    return dict(metadata)


# ---------------------------------------------------------------------------
# 请求载荷构造
# ---------------------------------------------------------------------------
def _base_payload(messages, temperature, model):
    return {
        "messages": messages,
        "temperature": temperature,
        "model": model,
    }


# ---------------------------------------------------------------------------
# ReplayableLLM
# ---------------------------------------------------------------------------
class ReplayableLLM:
    """可注入 LLM 的 record-replay 包装。

    - passthrough：必须提供 inner；直接转发，不写文件。
    - record：必须提供 inner 与 replay_dir；调用 inner 并原子写缓存。
    - replay：不得调用 inner（inner 可为 None）；只读缓存并还原响应。

    metadata 为 ReplayMetadata（不含 prompt_hash —— 按每次请求的消息计算）。
    """

    def __init__(self, inner=None, mode="passthrough", replay_dir=None,
                 metadata=None):
        if mode not in VALID_MODES:
            raise ValueError(f"mode 必须是 {VALID_MODES} 之一，收到: {mode!r}")
        self.mode = mode
        self.inner = inner

        if mode == "passthrough":
            if inner is None:
                raise ValueError("passthrough 模式必须注入 inner LLM")
        else:
            if replay_dir is None:
                raise ValueError(f"{mode} 模式必须提供 replay_dir")
            self.replay_dir = Path(replay_dir)

        if mode in ("record", "replay"):
            if metadata is None:
                raise ValueError(f"{mode} 模式必须提供 metadata")
            self.metadata = _validate_metadata(metadata)
        else:
            self.metadata = None

        if mode == "record" and inner is None:
            raise ValueError("record 模式必须注入 inner LLM")

    # -- 缓存读写 ----------------------------------------------------------
    def _entry_path(self, hash_value: str) -> Path:
        return self.replay_dir / recording_filename(hash_value)

    def _full_metadata(self, messages) -> dict:
        md = dict(self.metadata)
        md["prompt_hash"] = prompt_hash(messages)
        return md

    def _write_entry(self, payload: dict, kind: str, value: Any) -> None:
        hash_value = request_hash(payload)
        entry = {
            "cache_version": CACHE_VERSION,
            "request_hash": hash_value,
            "metadata": self._full_metadata(payload["messages"]),
            "response": {"kind": kind, "value": value},
        }
        self.replay_dir.mkdir(parents=True, exist_ok=True)
        path = self._entry_path(hash_value)
        # 原子写入：先写同目录临时文件，再 os.replace
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.replay_dir), suffix=".tmp", prefix=".replay-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(entry, fh, ensure_ascii=False, sort_keys=True)
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def _load_entry(self, payload: dict) -> dict:
        hash_value = request_hash(payload)
        path = self._entry_path(hash_value)
        if not path.exists():
            raise ReplayMismatchError(
                f"回放缓存缺失: {path}（request_hash={hash_value}）")
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise ReplayMismatchError(f"回放缓存损坏: {path}: {exc}") from exc
        if entry.get("cache_version") != CACHE_VERSION:
            raise ReplayMismatchError(
                f"缓存版本失配: 期望 {CACHE_VERSION}，"
                f"实际 {entry.get('cache_version')!r}")
        if entry.get("request_hash") != hash_value:
            raise ReplayMismatchError("request_hash 与文件内容失配")
        expected_md = self._full_metadata(payload["messages"])
        stored_md = entry.get("metadata")
        if not isinstance(stored_md, dict):
            raise ReplayMismatchError("metadata 缺失或不是 dict")
        if stored_md != expected_md:
            diff = [k for k in sorted(set(stored_md) | set(expected_md))
                    if stored_md.get(k) != expected_md.get(k)]
            raise ReplayMismatchError(
                f"回放指纹失配（拒绝静默返回旧结果），差异字段: {diff}")
        return entry

    # -- LLM 接口 ----------------------------------------------------------
    def json_chat(self, messages, temperature=0.1):
        """要求 JSON 的对话：record/replay 缓存解析后的 JSON 值。"""
        payload = _base_payload(messages, temperature, None)
        if self.mode == "passthrough":
            return self.inner.json_chat(messages, temperature=temperature)
        if self.mode == "replay":
            entry = self._load_entry(payload)
            resp = entry["response"]
            if resp.get("kind") != "json_chat":
                raise ReplayMismatchError(
                    f"响应类型失配: 期望 json_chat，实际 {resp.get('kind')!r}")
            return resp["value"]
        value = self.inner.json_chat(messages, temperature=temperature)
        self._write_entry(payload, "json_chat", value)
        return value

    def chat(self, messages, temperature=0.3, model=None, force_json=False):
        """返回文本的对话：record/replay 缓存字符串。"""
        payload = _base_payload(messages, temperature, model)
        payload["force_json"] = bool(force_json)
        if self.mode == "passthrough":
            return self.inner.chat(messages, temperature=temperature,
                                   model=model, force_json=force_json)
        if self.mode == "replay":
            entry = self._load_entry(payload)
            resp = entry["response"]
            if resp.get("kind") != "chat":
                raise ReplayMismatchError(
                    f"响应类型失配: 期望 chat，实际 {resp.get('kind')!r}")
            return resp["value"]
        value = self.inner.chat(messages, temperature=temperature,
                                model=model, force_json=force_json)
        self._write_entry(payload, "chat", value)
        return value

    def chat_raw(self, messages, temperature=0.3, model=None,
                 tools=None, tool_choice="auto"):
        """返回 message 对象的对话：record/replay 缓存序列化的 content/tool_calls。"""
        payload = _base_payload(messages, temperature, model)
        payload["tools"] = tools
        payload["tool_choice"] = tool_choice
        if self.mode == "passthrough":
            return self.inner.chat_raw(messages, temperature=temperature,
                                       model=model, tools=tools,
                                       tool_choice=tool_choice)
        if self.mode == "replay":
            entry = self._load_entry(payload)
            resp = entry["response"]
            if resp.get("kind") != "chat_raw":
                raise ReplayMismatchError(
                    f"响应类型失配: 期望 chat_raw，实际 {resp.get('kind')!r}")
            return restore_message(resp["value"])
        message = self.inner.chat_raw(messages, temperature=temperature,
                                      model=model, tools=tools,
                                      tool_choice=tool_choice)
        value = serialize_message(message)
        self._write_entry(payload, "chat_raw", value)
        return message
