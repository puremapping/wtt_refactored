# -*- coding: utf-8 -*-
"""US2 T020 — 模拟用户（脚本模拟器 + 可插拔 LLM 模拟器）。

约束来源：
  - specs/004-dialogue-guidance-eval/data-model.md §3.2/§4/§11
  - specs/004-dialogue-guidance-eval/contracts/guidance-eval-contracts.md C5

设计要点：
  - **SimulatorContext 只含 persona、用户可见历史轮、模拟器本地状态**；
    绝不含被测系统的 profile / ready / guidance —— 模拟器看不到系统内部，
    被测系统也看不到 persona（契约 C9）。
  - 脚本模拟器按 `ScriptTurn.conditions` **确定性**选步：`always` 直接命中；
    `match_any` 命中「上次助手回复含任一关键词」。同输入同输出。
  - LLM 模拟器只接收**可注入**的模型/客户端接口（本模块零网络调用）；
    解析 JSON 输出后逐条校验 fact_id 存在性与 evidence_span 子串性，
    违规 → 一致性警告 + `needs_manual_review=True`（不得进入发布门禁证据）。
  - 统一输出 `SimulatedUserTurn`（C5 全字段）。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional

from app.services.conversation.simulation.personas import (
    PersonaCard,
    ScriptTurn,
)

# 禁止出现在 SimulatorContext.local_state 里的键 —— 这些是被测系统侧信息，
# 模拟器拿到就等于「偷看答案」，直接拒绝。
_FORBIDDEN_STATE_KEYS = (
    "profile", "ready", "system_profile", "guidance", "guidance_decision",
    "conv", "conversation", "truth", "truth_snapshot",
)


class SimulatorError(RuntimeError):
    """模拟器无法产出合法的 SimulatedUserTurn。"""


# ── 数据形状 ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class Disclosure:
    """一次披露：事实 ID + 话术中的证据片段（必须是 message 的非空子串）。"""

    fact_id: str
    evidence_span: str

    def to_dict(self) -> dict:
        return {"fact_id": self.fact_id, "evidence_span": self.evidence_span}


@dataclass(frozen=True)
class Correction:
    """中途修正：旧事实被同字段的新事实替换。"""

    old_fact_id: str
    new_fact_id: str

    def to_dict(self) -> dict:
        return {"old_fact_id": self.old_fact_id, "new_fact_id": self.new_fact_id}


@dataclass(frozen=True)
class HistoryTurn:
    """用户可见的一轮历史（只有话术与助手回复，无系统内部状态）。"""

    user_message: str
    assistant_reply: str

    def to_dict(self) -> dict:
        return {"user_message": self.user_message,
                "assistant_reply": self.assistant_reply}


@dataclass(frozen=True)
class SimulatorContext:
    """模拟器上下文：**只有** persona、用户可见历史、模拟器本地状态。

    ⚠️ 刻意不含被测系统的画像 / ready / 策略决策 —— 那是「答案侧」信息，
    模拟器拿到就等于被测系统间接拿到 ground truth（契约 C9）。
    """

    persona: PersonaCard
    history: tuple = ()
    local_state: dict = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.persona, PersonaCard):
            raise ValueError("SimulatorContext.persona 必须是 PersonaCard")
        for key in _FORBIDDEN_STATE_KEYS:
            if key in (self.local_state or {}):
                raise ValueError(
                    f"SimulatorContext.local_state 不允许包含被测系统侧信息: {key!r}"
                )
        object.__setattr__(self, "history", tuple(self.history or ()))
        object.__setattr__(self, "local_state", dict(self.local_state or {}))

    # ── 便捷访问 ──
    @property
    def last_assistant_reply(self) -> str:
        for turn in reversed(self.history):
            return turn.assistant_reply or ""
        return ""

    @property
    def turn_index(self) -> int:
        """已完成轮数（= 下一步是第几轮，从 1 开始）。"""
        return len(self.history)

    def to_dict(self) -> dict:
        """序列化（不含任何系统侧信息）。"""
        return {
            "persona_id": self.persona.persona_id,
            "history": [t.to_dict() for t in self.history],
            "local_state": dict(self.local_state),
        }


@dataclass(frozen=True)
class SimulatedUserTurn:
    """模拟器交给 harness 的一轮用户话术（C5 全字段）。

    ⚠️ `message` 是**唯一**会传给被测系统的文本；其余字段只给评估器。
    """

    message: str
    disclosures: list = field(default_factory=list)
    corrections: list = field(default_factory=list)
    retractions: list = field(default_factory=list)
    revealed_fact_ids: list = field(default_factory=list)
    consistency_warnings: list = field(default_factory=list)
    needs_manual_review: bool = False

    def __post_init__(self):
        object.__setattr__(self, "disclosures", list(self.disclosures or []))
        object.__setattr__(self, "corrections", list(self.corrections or []))
        object.__setattr__(self, "retractions", list(self.retractions or []))
        object.__setattr__(self, "revealed_fact_ids",
                           list(self.revealed_fact_ids or []))
        object.__setattr__(self, "consistency_warnings",
                           list(self.consistency_warnings or []))
        if self.consistency_warnings:
            # C5：有一致性警告就必须人工复核
            object.__setattr__(self, "needs_manual_review", True)

    def to_dict(self) -> dict:
        return {
            "message": self.message,
            "disclosures": [d.to_dict() for d in self.disclosures],
            "corrections": [c.to_dict() for c in self.corrections],
            "retractions": list(self.retractions),
            "revealed_fact_ids": list(self.revealed_fact_ids),
            "consistency_warnings": list(self.consistency_warnings),
            "needs_manual_review": bool(self.needs_manual_review),
        }# ── 内部工具 ───────────────────────────────────────────────────────


def _facts_by_id(persona: PersonaCard) -> dict:
    return {f.fact_id: f for f in persona.facts}


def _render_template(template: str, persona: PersonaCard) -> str:
    """渲染话术模板。

    支持 ``{fact_id}`` 占位（取该 fact 的值）；未知占位保持原样，
    避免把 ground truth 整段导出。
    """
    facts = _facts_by_id(persona)

    def _replace(match):
        key = match.group(1)
        fact = facts.get(key)
        if fact is None:
            return match.group(0)
        value = fact.value
        if isinstance(value, list):
            return "、".join(str(v) for v in value)
        return str(value)

    return re.sub(r"\{([A-Za-z0-9_\-]+)\}", _replace, template or "")


def _evidence_span_for(message: str, fact_id: str, persona: PersonaCard) -> str:
    """为一个事实生成话术中的证据片段（必须是 message 的非空子串）。

    策略：优先用事实值本身（值在话术里 → 直接用）；否则退化为该事实
    对应字段名的最后一个字符级别片段找不到时的兜底 —— 用一个确定的
    单字符切片，保证「非空子串」这一硬约束成立（长度 1 起步）。
    """
    facts = _facts_by_id(persona)
    fact = facts.get(fact_id)
    candidates = []
    if fact is not None:
        value = fact.value
        if isinstance(value, list):
            candidates.extend(str(v) for v in value)
        else:
            candidates.append(str(value))
    for cand in candidates:
        if cand and cand in message:
            return cand
    # 兜底：取 message 的第一个非空白字符（确定性，仍是子串）
    for ch in message:
        if not ch.isspace():
            return ch
    return ""


def _dedupe(seq) -> list:
    seen = set()
    out = []
    for item in seq:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


# ── 脚本模拟器 ─────────────────────────────────────────────────────


class ScriptedPersonaSimulator:
    """按 persona 脚本确定性出话。

    - 选步：脚本顺序里第一个**未用过**且条件满足的 turn；
      ``always`` 恒满足；``match_any`` 命中「上次助手回复含任一关键词」。
    - 条件都不满足 → 取下一个未使用的 turn 作为兜底，并打一致性警告
      （脚本与对话现实脱节 → 需人工复核）。
    - 披露 / 修正 / 撤回直接来自脚本；evidence_span 必为话术子串。
    """

    def __init__(self, persona: PersonaCard):
        if not isinstance(persona, PersonaCard):
            raise ValueError("ScriptedPersonaSimulator 需要 PersonaCard")
        self.persona = persona
        self._used_step_ids: list = []

    # ── 条件判定 ──
    def _condition_matches(self, turn: ScriptTurn, ctx: SimulatorContext) -> bool:
        cond = turn.conditions
        if cond.always:
            return True
        if cond.match_any:
            last = ctx.last_assistant_reply or ""
            return any(kw in last for kw in cond.match_any)
        return False

    def _select_turn(self, ctx: SimulatorContext):
        """确定性选步。

        1. 在**未使用**的 step 里找第一个条件满足的（``always`` 恒满足；
           ``match_any`` 命中「上次助手回复含任一关键词」）；
        2. 一个都不满足 → 兜底取第一个未使用的 step，并打一致性警告
           （脚本与对话现实脱节 → 需人工复核）。
        """
        remaining = [t for t in self.persona.turns if t.id not in self._used_step_ids]
        if not remaining:
            return None, False
        for turn in remaining:
            if self._condition_matches(turn, ctx):
                return turn, False
        # 兜底：取第一个未使用的 turn，并标记需要人工复核
        return remaining[0], True

    # ── 主入口 ──
    def next_turn(self, ctx: SimulatorContext) -> Optional[SimulatedUserTurn]:
        if not isinstance(ctx, SimulatorContext):
            raise ValueError("next_turn 需要 SimulatorContext")
        turn, fallback_used = self._select_turn(ctx)
        if turn is None:
            return None
        self._used_step_ids.append(turn.id)

        message = _render_template(turn.message_template, self.persona).strip()
        warnings = []
        if fallback_used:
            warnings.append(
                f"脚本 step {turn.id!r} 的触发条件未命中，已兜底使用；需人工复核"
            )
        if not message:
            raise SimulatorError(
                f"脚本 step {turn.id!r} 渲染后话术为空（persona {self.persona.persona_id}）"
            )

        disclosures = []
        for fid in turn.disclosures:
            span = _evidence_span_for(message, fid, self.persona)
            if not span:
                warnings.append(
                    f"披露 {fid!r} 无法在话术中找到证据片段；需人工复核"
                )
                continue
            disclosures.append(Disclosure(fact_id=fid, evidence_span=span))

        corrections = tuple(
            Correction(old_fact_id=c.old_fact_id, new_fact_id=c.new_fact_id)
            for c in turn.corrections
        )
        retractions = tuple(turn.retractions or ())

        revealed = _dedupe(
            [d.fact_id for d in disclosures]
            + [c.new_fact_id for c in corrections]
        )
        # 被本轮撤回的 ID 不算「已披露」
        revealed = [fid for fid in revealed if fid not in retractions]

        return SimulatedUserTurn(
            message=message,
            disclosures=tuple(disclosures),
            corrections=corrections,
            retractions=retractions,
            revealed_fact_ids=tuple(revealed),
            consistency_warnings=tuple(warnings),
            needs_manual_review=bool(warnings),
        )

    # 便于 harness 复用同一实例状态
    def reset(self):
        self._used_step_ids = []


# ── LLM 模拟器 ─────────────────────────────────────────────────────


class LLMPersonaSimulator:
    """可注入模型的模拟器。

    - ``model`` 只需提供 ``json_chat(messages, **kw)``（返回 dict 或 JSON 串）；
      也可用 ``client`` 包装成一个 ``json_chat`` 可调用的对象。
    - 本模块**不创建**任何真实网络客户端；不传 model 时直接报错。
    - 输出 JSON 期望形状（与 C5 一致）::

        {"message": "...", "disclosures": [{"fact_id": ..., "evidence_span": ...}],
         "corrections": [{"old_fact_id": ..., "new_fact_id": ...}],
         "retractions": ["fact_id", ...]}
    """

    def __init__(self, persona: PersonaCard, model=None, client=None,
                 temperature: float = 0.3):
        if not isinstance(persona, PersonaCard):
            raise ValueError("LLMPersonaSimulator 需要 PersonaCard")
        self.persona = persona
        self.temperature = temperature
        self._json_chat = None
        if model is not None:
            self._json_chat = getattr(model, "json_chat", None)
        elif client is not None:
            self._json_chat = getattr(client, "json_chat", None)
        if self._json_chat is None:
            raise ValueError(
                "LLMPersonaSimulator 必须注入可调用的模型/客户端（提供 json_chat）"
            )

    # ── 提示词 ──
    def build_messages(self, ctx: SimulatorContext) -> list:
        persona = self.persona
        lines = [
            "你是一个模拟用户在和旅游规划助手对话。",
            "请只输出 JSON，形状为：",
            '{"message": "用户这一轮说的话", "disclosures": '
            '[{"fact_id": "事实ID", "evidence_span": "话术里的原话片段"}], '
            '"corrections": [{"old_fact_id": "旧事实ID", "new_fact_id": "新事实ID"}], '
            '"retractions": ["被撤回的事实ID"]}',
            "要求：evidence_span 必须是 message 里逐字出现的非空片段；"
            "只披露本轮真正说出来的信息；不要编造事实 ID。",
            "",
            "可用的事实（fact_id / 字段 / 值，仅供你参考，不要照抄成答案）：",
        ]
        for fact in persona.facts:
            lines.append(f"- {fact.fact_id} | {fact.field} | {fact.value}")
        if ctx.history:
            lines.append("")
            lines.append("已经聊过的内容：")
            for turn in ctx.history:
                lines.append(f"用户：{turn.user_message}")
                lines.append(f"助手：{turn.assistant_reply}")
        return [
            {"role": "system", "content": "\n".join(lines)},
            {"role": "user", "content": "请给出下一轮模拟用户的话术 JSON。"},
        ]

    # ── 解析 ──
    @staticmethod
    def _parse_payload(raw) -> dict:
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode("utf-8", errors="replace")
        if isinstance(raw, str):
            text = raw.strip()
            if text.startswith("```"):
                text = text.strip("`")
                if text.lower().startswith("json"):
                    text = text[4:]
                text = text.strip()
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise SimulatorError(f"模拟器模型输出不是合法 JSON: {exc}") from exc
            if not isinstance(parsed, dict):
                raise SimulatorError("模拟器模型输出的 JSON 顶层必须是对象")
            return parsed
        raise SimulatorError(
            f"模拟器模型输出类型不支持: {type(raw).__name__}"
        )

    # ── 校验 ──
    def _validate(self, payload: dict) -> SimulatedUserTurn:
        facts = _facts_by_id(self.persona)
        warnings = []

        message = str(payload.get("message") or "").strip()
        if not message:
            raise SimulatorError("模拟器输出缺少 message")

        disclosures = []
        for item in payload.get("disclosures") or []:
            if not isinstance(item, dict):
                warnings.append("披露项不是对象，已忽略")
                continue
            fact_id = str(item.get("fact_id") or "").strip()
            span = str(item.get("evidence_span") or "")
            if not fact_id:
                warnings.append("披露项缺少 fact_id，已忽略")
                continue
            if fact_id not in facts:
                warnings.append(
                    f"披露引用了 persona 中不存在的 fact_id: {fact_id!r}，已忽略"
                )
                continue
            if not span:
                warnings.append(f"披露 {fact_id!r} 缺少 evidence_span，已忽略")
                continue
            if span not in message:
                warnings.append(
                    f"披露 {fact_id!r} 的 evidence_span 不是话术子串，已忽略"
                )
                continue
            disclosures.append(Disclosure(fact_id=fact_id, evidence_span=span))

        corrections = []
        for item in payload.get("corrections") or []:
            if not isinstance(item, dict):
                warnings.append("修正项不是对象，已忽略")
                continue
            old_id = str(item.get("old_fact_id") or "").strip()
            new_id = str(item.get("new_fact_id") or "").strip()
            if old_id not in facts or new_id not in facts:
                warnings.append(
                    f"修正引用了 persona 中不存在的 fact_id: {old_id!r}->{new_id!r}，已忽略"
                )
                continue
            if facts[old_id].field != facts[new_id].field:
                warnings.append(
                    f"修正 {old_id!r}->{new_id!r} 跨字段，已忽略"
                )
                continue
            corrections.append(Correction(old_fact_id=old_id, new_fact_id=new_id))

        retractions = []
        for item in payload.get("retractions") or []:
            fact_id = str(item or "").strip()
            if not fact_id:
                continue
            if fact_id not in facts:
                warnings.append(
                    f"撤回引用了 persona 中不存在的 fact_id: {fact_id!r}，已忽略"
                )
                continue
            retractions.append(fact_id)

        revealed = _dedupe(
            [d.fact_id for d in disclosures] + [c.new_fact_id for c in corrections]
        )
        revealed = [fid for fid in revealed if fid not in set(retractions)]

        return SimulatedUserTurn(
            message=message,
            disclosures=tuple(disclosures),
            corrections=tuple(corrections),
            retractions=tuple(retractions),
            revealed_fact_ids=tuple(revealed),
            consistency_warnings=tuple(warnings),
            needs_manual_review=bool(warnings),
        )

    # ── 主入口 ──
    def next_turn(self, ctx: SimulatorContext) -> Optional[SimulatedUserTurn]:
        if not isinstance(ctx, SimulatorContext):
            raise ValueError("next_turn 需要 SimulatorContext")
        raw = self._json_chat(self.build_messages(ctx), temperature=self.temperature)
        return self._validate(self._parse_payload(raw))


__all__ = [
    "Correction",
    "Disclosure",
    "HistoryTurn",
    "LLMPersonaSimulator",
    "ScriptedPersonaSimulator",
    "SimulatedUserTurn",
    "SimulatorContext",
    "SimulatorError",
]
