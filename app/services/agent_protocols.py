#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外部智能体的协议适配

## 为什么需要这一层

平台对外的统一协议是：

    POST {"question": "...", "region": "...", "context": {...}}
    返回 {"answer": "..."} 或纯文本

但现成的智能体平台各有一套自己的格式。最典型的是 Dify：

    POST {"inputs": {...}, "query": "...", "response_mode": "blocking", "user": "..."}
    返回 {"answer": "...", "conversation_id": "...", ...}

如果让主流程去分辨对方是哪种，`ExternalAgent` 会迅速变成一堆 if。
所以把「怎么构造请求 / 怎么读响应」抽成协议对象，
`ExternalAgent` 只管转发和容错。

## 加一种新协议

写一个 `Protocol` 子类，注册进 `PROTOCOLS`，其余代码零改动。
不需要改 `ExternalAgent`、不需要改数据库 schema（`protocol` 是文本字段）。

## 为什么不自动嗅探

看 URL 里有没有 `/v1/chat-messages` 之类能猜个八九不离十，但换个部署路径
或加个反代前缀就失效，而且失效时表现为「对方答非所问」而不是报错 —— 很难查。
所以协议**显式存库**，由文旅局在表单里选。
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Optional

# ── 013 机构首次知情授权与协议契约常量 ─────────────────────────────
# data-model.md「机构授权决定.*」：一次呈现、默认不勾选、短期有效。
CONSENT_FIELDS = (
    "agency_name", "deployer", "domain", "trust_decision",
    "personal_data_opt_in", "issued_at", "expires_at",
)
DEFAULT_PERSONAL_DATA_OPT_IN = False
# 勾选个性化数据时仅允许发送的白名单结构化字段（短标签/枚举，不含自由文本全文）
PERSONAL_DATA_WHITELIST = (
    "preferred_cities", "pace", "companion_type",
    "indoor_outdoor", "avoid_crowds", "accessibility",
)
# 明确禁止外发的字段：整篇画像、原始聊天与编辑记录、强意图约束与凭据
PERSONAL_DATA_FORBIDDEN_FIELDS = (
    "profile_doc", "edit_log", "raw_chat", "messages", "chat_history",
    "history", "strong_intent_constraints", "auth", "endpoint",
)
PERSONAL_DATA_MAX_VALUE_LEN = 120
PERSONAL_DATA_MAX_ITEMS = 10

# 演示态三态模拟（与真实机构白名单严格分开）
SIMULATION_MODES = DEMO_MODES = ("normal", "empty", "timeout")
SIMULATION_LABEL = "演示模拟"
# 逐次起始消息预览已去掉：一次授权，不再逐次预览
PER_TURN_PREVIEW_ENABLED = False

# 未测通形态显式标注未支持（research.md R9 / 部署协议调研 §6.3）
UNSUPPORTED_FORMS = {
    "streaming_sse": "SSE 流式传输未测通，显式标注未支持，不冒充已落地",
    "openai_compatible": "通用模型接口（OpenAI 兼容 Chat Completions）未测通，显式标注未支持",
    "coze_async_lifecycle": "Coze /v3/chat 非流式仅返回任务元数据，缺状态查询与消息获取生命周期，未支持",
    "mcp_chat": "MCP 仅作工具/数据接口接入，不作为聊天主协议，未支持",
    "per_turn_preview": "逐次起始消息预览已去掉，不在本契约内",
}


class Protocol:
    """协议适配基类

    子类实现两件事：把内部统一入参转成对方的请求体，把对方的响应转成文本。
    """

    key = "generic"
    label = "通用（平台统一协议）"
    description = "我们定义的格式：发 {question, region, context}，收 {answer} 或纯文本"
    supported = True
    transport = "blocking_json"
    resource_kind = "agent_app"
    streaming = False
    unsupported_reason = ""

    def build_payload(self, *, question: str, region: str,
                      context: dict, agent_id: str = "",
                      user_id: str = "") -> dict:
        return {"question": question, "region": region, "context": context}

    def parse_response(self, raw: Any, *, strict: bool = False) -> Optional[str]:
        """正式对话保留原文兜底。接入测试用 strict 区分格式错误和空回答。"""
        text, _ = self.parse_response_meta(raw, strict=strict)
        return text

    def parse_response_meta(self, raw: Any, *, strict: bool = False):
        """返回 (answer, meta)：修现有契约「只抽字符串、丢引用与会话标识」的问题。

        显式错误契约：{"error": ...} / {"code": ..., "message": ...} 不能当答案返回。
        """
        text = _as_text(raw, strict)
        if text is None:
            return None, {}

        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            # 通用协议也支持纯文本，但不能让损坏的 JSON 或 HTML 错误页测通。
            if strict and text.startswith(("{", "[", '"', "<")):
                raise ValueError("响应格式错误") from None
            return text, {}

        if isinstance(obj, dict):
            answer_keys = ("answer", "text", "content", "reply", "output")
            empty = False
            for key in answer_keys:
                v = obj.get(key)
                if isinstance(v, str):
                    if v.strip():
                        meta = {
                            "conversation_id": obj.get("conversation_id"),
                            "citations": obj.get("citations") or obj.get("references"),
                        }
                        return v.strip(), {k: v for k, v in meta.items() if v}
                    empty = True
            # 显式错误载荷：不退回原文，避免把错误 JSON 当答案
            if obj.get("error") or obj.get("errors") or (
                obj.get("code") and obj.get("message")
            ):
                if strict:
                    raise ValueError("响应包含错误")
                return None, {}
            if strict and empty:
                return None, {}
        elif isinstance(obj, str):
            if obj.strip() or strict:
                return obj.strip() or None, {}

        if strict:
            raise ValueError("响应缺少文本字段")
        return text, {}


class DifyProtocol(Protocol):
    """Dify Service API

    端点：POST {base}/v1/chat-messages
    鉴权：Authorization: Bearer app-xxxxx  （应用级 API key，不是账号 token）

    ⚠️ 三个必填/必给字段，缺一个 400：
       - response_mode: blocking（我们要同步拿结果，不能走 streaming）
       - user: Dify 用来区分终端用户，同一 user 共享会话上下文。
               这里用固定的平台标识，避免用户 A 的上下文串到用户 B。
       - inputs: 必须存在，即使为空对象。Start 节点没定义变量时是 {}。
    """

    key = "dify"
    label = "Dify"
    description = "Dify Service API：发 {inputs, query, response_mode, user}，收 {answer}；流式 SSE 未支持"
    supported = True
    transport = "blocking_json"
    resource_kind = "agent_app"
    streaming = False
    unsupported_reason = "仅支持 blocking；流式 SSE 与引用/会话续接未测通，显式标注未支持"

    # Dify 用 user 字段划分会话上下文。默认固定成平台标识，
    # 不传访客标识时保持既有行为；显式传 user_id 时按访客隔离。
    USER = "wtt-platform"

    def build_payload(self, *, question: str, region: str,
                      context: dict, agent_id: str = "",
                      user_id: str = "") -> dict:
        # Dify 的 inputs 对应 Start 节点声明的变量。
        # 我们的 region / context 原样塞进去，用同名变量接收。
        inputs = {}
        if region:
            inputs["region"] = region
        if context:
            inputs["context"] = (json.dumps(context, ensure_ascii=False)
                                 if not isinstance(context, str) else context)

        # 契约修复：访客隔离与会话续接（不暴露完整内部地址或凭据）
        visitor = user_id or (context.get("visitor_id") if isinstance(context, dict) else "")
        user = _safe_short_text(visitor) if isinstance(visitor, str) and visitor.strip() else self.USER
        payload = {
            "inputs": inputs,
            "query": question,
            "response_mode": "blocking",
            "user": user,
        }
        conversation_id = (context.get("conversation_id")
                           if isinstance(context, dict) else None)
        if isinstance(conversation_id, str) and conversation_id.strip():
            payload["conversation_id"] = _safe_short_text(conversation_id)
        return payload

    def parse_response(self, raw: Any, *, strict: bool = False) -> Optional[str]:
        answer, _ = self.parse_response_meta(raw, strict=strict)
        return answer

    def parse_response_meta(self, raw: Any, *, strict: bool = False):
        text = _as_text(raw, strict)
        if text is None:
            return None, {}

        obj = _try_json(text)
        if strict and (not isinstance(obj, dict) or not isinstance(obj.get("answer"), str)):
            raise ValueError("Dify 响应格式错误")
        if isinstance(obj, dict):
            # Dify 出错时返回 {"code": "...", "message": "...", "status": 4xx}
            if obj.get("code") and obj.get("message") and not obj.get("answer"):
                raise RuntimeError(f"Dify 返回错误: {obj.get('code')} "
                                   f"{obj.get('message')}")
            ans = obj.get("answer")
            if isinstance(ans, str) and ans.strip():
                meta = {
                    "conversation_id": obj.get("conversation_id"),
                    "citations": obj.get("metadata") or obj.get("citations"),
                }
                return ans.strip(), {k: v for k, v in meta.items() if v}
            return None, {}

        return None, {}


class CozeProtocol(Protocol):
    """扣子（Coze）开放平台 /v3/chat

    ⚠️ 未实测 —— 这条是照着官方文档写的形状，没有跑通过。
       真要用请先验证，别当成能用的实现。
    """

    key = "coze"
    label = "Coze（未验证）"
    description = ("扣子 /v3/chat 非流式只返回任务元数据，缺状态查询与消息获取生命周期；"
                   "未实测、未支持，使用前请自行验证")
    supported = False
    transport = "unverified"
    resource_kind = "agent_app"
    streaming = False
    unsupported_reason = UNSUPPORTED_FORMS["coze_async_lifecycle"]

    def build_payload(self, *, question: str, region: str,
                      context: dict, agent_id: str = "") -> dict:
        return {
            "bot_id": agent_id,
            "user_id": "wtt-platform",
            "stream": False,
            "additional_messages": [
                {"role": "user", "content": question, "content_type": "text"}
            ],
        }

    def parse_response(self, raw: Any, *, strict: bool = False) -> Optional[str]:
        text = _as_text(raw, strict)
        if text is None:
            return None
        obj = _try_json(text)
        if strict and (not isinstance(obj, dict) or not isinstance(obj.get("data"), list)):
            raise ValueError("Coze 响应格式错误")
        if isinstance(obj, dict):
            msgs = obj.get("data") or []
            if isinstance(msgs, list):
                for m in reversed(msgs):
                    if strict and (not isinstance(m, dict) or not isinstance(m.get("role"), str)):
                        raise ValueError("Coze 消息格式错误")
                    if isinstance(m, dict) and m.get("role") == "assistant":
                        c = m.get("content")
                        if strict and not isinstance(c, str):
                            raise ValueError("Coze 回答格式错误")
                        if isinstance(c, str) and c.strip():
                            return c.strip()
        return None


# ──────────────────────────────────────────────────────────────
# 工具函数
# ──────────────────────────────────────────────────────────────


def _as_text(raw: Any, strict: bool = False) -> Optional[str]:
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            if strict:
                raise
            return None
    if not isinstance(raw, str):
        if strict:
            raise ValueError("外站响应必须为文本")
        return None
    text = raw.strip()
    return text or None


def _try_json(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _safe_short_text(value: Any, limit: int = PERSONAL_DATA_MAX_VALUE_LEN) -> str:
    """只接受短标量文本；拒绝长篇自由文本（整篇画像/原始聊天/编辑记录）。"""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    return text if text and len(text) <= limit else ""


def sanitize_personal_data(personal_data: Any) -> dict:
    """个性化数据白名单过滤器。

    勾选 personal_data_opt_in 时，只允许白名单结构化短字段；
    整篇画像、原始聊天、编辑记录与凭据一律不发，未知字段也不发。
    """
    if not isinstance(personal_data, dict):
        return {}
    out = {}
    for key in PERSONAL_DATA_WHITELIST:
        if key in PERSONAL_DATA_FORBIDDEN_FIELDS or key not in personal_data:
            continue
        value = personal_data[key]
        if isinstance(value, str):
            clean = _safe_short_text(value)
            if clean:
                out[key] = clean
        elif isinstance(value, (int, float, bool)) and not isinstance(value, bool):
            out[key] = value
        elif isinstance(value, bool):
            out[key] = value
        elif isinstance(value, (list, tuple)):
            items = [_safe_short_text(x) for x in value[:PERSONAL_DATA_MAX_ITEMS]]
            items = [x for x in items if x]
            if items:
                out[key] = items
    return out


def build_outbound_context(*, region: str = "", personal_data: Any = None,
                           personal_data_opt_in: bool = DEFAULT_PERSONAL_DATA_OPT_IN) -> dict:
    """构造发往机构的最小必要上下文。

    未勾选：只带地区必要上下文；勾选：叠加白名单结构化字段。
    任意情况下都不携带整篇画像、原始聊天、编辑记录或凭据。
    """
    context = {"region": region} if region else {}
    if personal_data_opt_in is True:
        clean = sanitize_personal_data(personal_data)
        if clean:
            context["personal_data"] = clean
    return context


def protocol_capabilities() -> dict:
    """协议支持矩阵：已测通形态与未测通（未支持）形态严格分开。"""
    return {
        "supported": [
            {
                "key": p.key, "label": p.label,
                "transport": p.transport, "resource_kind": p.resource_kind,
                "streaming": p.streaming,
            }
            for p in PROTOCOLS.values() if p.supported
        ],
        "unsupported": [
            {"key": key, "reason": reason, "status": "unsupported"}
            for key, reason in UNSUPPORTED_FORMS.items()
        ],
        "unsupported_protocols": [
            {"key": p.key, "label": p.label, "reason": p.unsupported_reason}
            for p in PROTOCOLS.values() if not p.supported
        ],
        "consent_fields": list(CONSENT_FIELDS),
        "personal_data_opt_in_default": DEFAULT_PERSONAL_DATA_OPT_IN,
        "personal_data_whitelist": list(PERSONAL_DATA_WHITELIST),
        "protocol_disclosure": "collapsed_or_external_link",
        "per_turn_preview_enabled": PER_TURN_PREVIEW_ENABLED,
        "simulation_modes": list(SIMULATION_MODES),
        "simulation_label": SIMULATION_LABEL,
    }


PROTOCOLS = {p.key: p() for p in (Protocol, DifyProtocol, CozeProtocol)}


def get_protocol(key: Optional[str]) -> Protocol:
    """按 key 取协议实例；不认识的一律退回通用协议

    ⚠️ 不抛异常：库里存了个不知道的协议名（手工改库/版本回退），
       宁可按通用协议试一次，也不要让整条智能体不可用。
    """
    return PROTOCOLS.get((key or "generic").strip().lower(), PROTOCOLS["generic"])


def protocol_choices() -> list:
    """给前端下拉用：[{key, label, description}, ...]"""
    return [{"key": p.key, "label": p.label, "description": p.description}
            for p in PROTOCOLS.values()]


def new_user_id() -> str:
    """预留：将来要按访客区分 Dify 会话时用"""
    return uuid.uuid4().hex[:16]
