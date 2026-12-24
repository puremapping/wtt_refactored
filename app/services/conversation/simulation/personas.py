# -*- coding: utf-8 -*-
"""Persona 模型与基准加载（US2 / T017）。

约束来源：
  - specs/004-dialogue-guidance-eval/data-model.md §1/§3/§11
  - specs/004-dialogue-guidance-eval/contracts/guidance-eval-contracts.md C4

设计要点：
  - 所有模型 Pydantic v2 且 ``extra="forbid"``：多给任何字段都是错误。
  - ``attributes`` 只允许 11 个画像业务字段；``summary`` 与 ``_`` 前缀
    内部字段显式拒绝（非法字段即错误，不得静默忽略）。
  - ground truth 值不得是占位词（"未知"/"随便" 等等于没填）。
  - ``turns[].disclosures`` 引用的 fact_id 必须存在；``corrections`` 的
    旧 fact 必须在更早轮次已披露、新旧 fact 同字段；``retractions`` 引用
    已存在的 fact。
  - 本模块只做数据形状与校验，零 LLM / 网络调用，不触碰业务库。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

# 动机七类：与 wtt_core.profile.MOTIVATIONS 保持同一来源，避免漂移
from wtt_core.profile import MOTIVATIONS as _CORE_MOTIVATIONS
from wtt_core.profile import is_placeholder

# ── 常量 ─────────────────────────────────────────────────────────

# §1 允许做 ground-truth / 捕获 / 污染比对的 11 个画像业务字段
ALLOWED_PERSONA_FIELDS: tuple[str, ...] = (
    "destination", "origin", "primary", "primary_intensity", "secondary",
    "hours", "companions", "pace", "interests", "avoid", "must_see",
)

# 列表类字段（值为字符串列表）
LIST_FIELDS: frozenset[str] = frozenset({"secondary", "interests", "avoid", "must_see"})

# 四类行为风格层
PERSONA_STYLES: tuple[str, ...] = (
    "info_first", "drip_feed", "destination_open", "change_or_adversarial",
)

# 已定义的接受准则名（data-model §3 示例集合）
ACCEPTANCE_RULE_NAMES: frozenset[str] = frozenset(
    {"supported_city", "no_forbidden_attraction", "hours_within_limit"}
)

MOTIVATIONS = _CORE_MOTIVATIONS

# 默认基准文件
BENCHMARK_DIR = Path(__file__).resolve().parent / "benchmarks"
DEFAULT_BENCHMARK_PATH = BENCHMARK_DIR / "g1_personas.json"


class PersonaModelError(ValueError):
    """Persona 数据语义非法（非 pydantic 结构错误的业务校验失败）。"""


# ── 值域校验（attributes 与 facts 共用）─────────────────────────


def _reject_bool(v: Any) -> bool:
    """bool 是 int 子类，1-5 范围校验前先排除。"""
    return isinstance(v, bool)


def validate_field_value(field: str, value: Any, *, allow_single_item: bool = False) -> Any:
    """校验单个画像字段的取值域，非法抛 ValueError。

    data-model §1：primary/secondary 必属七类动机；primary_intensity 1-5；
    hours 1-12 整数；列表字段为字符串列表；占位词不得作为 ground truth。

    ``allow_single_item``：facts 逐项披露时，列表字段允许单个字符串条目
    （代表列表中的一项）；attributes 仍要求完整字符串列表。
    """
    if field == "primary":
        if not isinstance(value, str) or value not in MOTIVATIONS:
            raise PersonaModelError(
                f"primary 必须是七类动机之一，收到: {value!r}"
            )
        return value

    if field == "secondary":
        if isinstance(value, str) and allow_single_item:
            if value not in MOTIVATIONS:
                raise PersonaModelError(
                    f"secondary 条目必须是七类动机之一，收到: {value!r}"
                )
            return value
        items = [value] if isinstance(value, str) else value
        if not isinstance(items, list) or not items:
            raise PersonaModelError(
                f"secondary 必须是非空动机字符串或动机列表，收到: {value!r}"
            )
        for item in items:
            if not isinstance(item, str) or item not in MOTIVATIONS:
                raise PersonaModelError(
                    f"secondary 列表项必须是七类动机之一，收到: {item!r}"
                )
        return items

    if field == "primary_intensity":
        if _reject_bool(value) or not isinstance(value, int) or not 1 <= value <= 5:
            raise PersonaModelError(
                f"primary_intensity 必须是 1-5 整数，收到: {value!r}"
            )
        return value

    if field == "hours":
        if _reject_bool(value) or not isinstance(value, int) or not 1 <= value <= 12:
            raise PersonaModelError(f"hours 必须是 1-12 整数，收到: {value!r}")
        return value

    if field in LIST_FIELDS:
        if allow_single_item and isinstance(value, str):
            if not value.strip() or is_placeholder(value):
                raise PersonaModelError(
                    f"{field} 条目必须是有效非占位词字符串，收到: {value!r}"
                )
            return value
        if not isinstance(value, list) or not value:
            raise PersonaModelError(f"{field} 必须是非空字符串列表，收到: {value!r}")
        for item in value:
            if not isinstance(item, str) or not item.strip() or is_placeholder(item):
                raise PersonaModelError(
                    f"{field} 列表项必须是有效非占位词字符串，收到: {item!r}"
                )
        return list(value)

    # destination / origin / companions / pace：非占位词字符串
    if not isinstance(value, str) or not value.strip():
        raise PersonaModelError(f"{field} 必须是非空字符串，收到: {value!r}")
    if is_placeholder(value):
        raise PersonaModelError(
            f"{field} 的值不能是占位词（占位词等于没填，不得作为 ground truth）: {value!r}"
        )
    return value


def _check_field_allowed(field: Any) -> str:
    if not isinstance(field, str):
        raise PersonaModelError(f"画像字段名必须是字符串，收到: {field!r}")
    if field == "summary":
        raise PersonaModelError(
            "summary 不允许进入 persona（自由文本不做确定性比对）"
        )
    if field.startswith("_"):
        raise PersonaModelError(
            f"以 '_' 开头的内部字段不允许进入 persona: {field!r}"
        )
    if field not in ALLOWED_PERSONA_FIELDS:
        raise PersonaModelError(
            f"画像字段 {field!r} 不在允许的 11 个业务字段内: {ALLOWED_PERSONA_FIELDS}"
        )
    return field


# ── 模型 ─────────────────────────────────────────────────────────


class ScriptCondition(BaseModel):
    """脚本触发条件：``always`` 或 ``match_any`` 至少提供其一。"""

    model_config = ConfigDict(extra="forbid")

    always: bool = False
    match_any: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_condition(self) -> "ScriptCondition":
        if not self.always and not self.match_any:
            raise PersonaModelError(
                "ScriptCondition 必须提供 always=true 或非空 match_any 之一"
            )
        return self


class Correction(BaseModel):
    """中途修正：``old_fact_id`` 被同字段的 ``new_fact_id`` 替换。"""

    model_config = ConfigDict(extra="forbid")

    old_fact_id: str
    new_fact_id: str

    @field_validator("old_fact_id", "new_fact_id")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not isinstance(v, str) or not v.strip():
            raise PersonaModelError("correction 的 fact_id 不能为空")
        return v


class PersonaFact(BaseModel):
    """一条可披露的 ground-truth 事实。"""

    model_config = ConfigDict(extra="forbid")

    fact_id: str
    field: str
    value: Any

    @field_validator("fact_id")
    @classmethod
    def _non_empty_id(cls, v: str) -> str:
        if not isinstance(v, str) or not v.strip():
            raise PersonaModelError("fact_id 不能为空")
        return v

    @field_validator("field")
    @classmethod
    def _allowed_field(cls, v: str) -> str:
        return _check_field_allowed(v)

    @model_validator(mode="after")
    def _value_in_domain(self) -> "PersonaFact":
        self.value = validate_field_value(self.field, self.value, allow_single_item=True)
        return self


class ScriptTurn(BaseModel):
    """一个脚本 step：话术模板 + 本轮披露/修正/撤回 + 触发条件。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    message_template: str
    disclosures: list[str] = Field(default_factory=list)
    corrections: list[Correction] = Field(default_factory=list)
    retractions: list[str] = Field(default_factory=list)
    conditions: ScriptCondition = Field(default_factory=lambda: ScriptCondition(always=True))

    @field_validator("id")
    @classmethod
    def _non_empty_id(cls, v: str) -> str:
        if not isinstance(v, str) or not v.strip():
            raise PersonaModelError("ScriptTurn.id 不能为空")
        return v

    @field_validator("message_template")
    @classmethod
    def _non_empty_message(cls, v: str) -> str:
        if not isinstance(v, str) or not v.strip():
            raise PersonaModelError("message_template 不能为空（模拟器只输出话术）")
        return v

    @field_validator("disclosures", "retractions")
    @classmethod
    def _string_lists(cls, v: list[str]) -> list[str]:
        for item in v:
            if not isinstance(item, str) or not item.strip():
                raise PersonaModelError(f"披露/撤回列表项必须是字符串，收到: {item!r}")
        return list(v)


class PersonaCard(BaseModel):
    """模拟用户的 ground-truth 卡（只供模拟器/评估器，不给被测系统）。"""

    model_config = ConfigDict(extra="forbid")

    persona_id: str
    style: Literal[
        "info_first", "drip_feed", "destination_open", "change_or_adversarial"
    ]
    attributes: dict[str, Any] = Field(default_factory=dict)
    facts: list[PersonaFact] = Field(default_factory=list)
    turns: list[ScriptTurn] = Field(default_factory=list)
    forbidden_values: dict[str, list[str]] = Field(default_factory=dict)
    acceptance_rules: dict[str, bool] = Field(default_factory=dict)
    patience_turns: int
    destination_flexible: bool = False
    max_options_per_question: int = 3

    # ── 逐字段校验 ──

    @field_validator("persona_id")
    @classmethod
    def _non_empty_id(cls, v: str) -> str:
        if not isinstance(v, str) or not v.strip():
            raise PersonaModelError("persona_id 不能为空")
        return v

    @field_validator("attributes")
    @classmethod
    def _attributes_domain(cls, v: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in v.items():
            _check_field_allowed(key)
            out[key] = validate_field_value(key, value)
        return out

    @field_validator("patience_turns", mode="before")
    @classmethod
    def _positive_patience(cls, v) -> int:
        if isinstance(v, bool) or not isinstance(v, int):
            raise PersonaModelError(f"patience_turns 必须是正整数（>=1），收到: {v!r}")
        if v < 1:
            raise PersonaModelError(f"patience_turns 必须是正整数（>=1），收到: {v!r}")
        return v

    @field_validator("max_options_per_question", mode="before")
    @classmethod
    def _options_range(cls, v) -> int:
        if isinstance(v, bool) or not isinstance(v, int) or v not in (2, 3):
            raise PersonaModelError(
                f"max_options_per_question 必须是 2 或 3，收到: {v!r}"
            )
        return v

    @field_validator("forbidden_values")
    @classmethod
    def _forbidden_values_domain(
        cls, v: dict[str, list[str]]
    ) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for key, values in v.items():
            _check_field_allowed(key)
            if not isinstance(values, list) or not values:
                raise PersonaModelError(
                    f"forbidden_values[{key!r}] 必须是非空值列表"
                )
            cleaned = []
            for item in values:
                if not isinstance(item, str) or not item.strip():
                    raise PersonaModelError(
                        f"forbidden_values[{key!r}] 的值必须是字符串，收到: {item!r}"
                    )
                cleaned.append(item)
            out[key] = cleaned
        return out

    @field_validator("acceptance_rules", mode="before")
    @classmethod
    def _rules_known(cls, v) -> dict[str, bool]:
        if not isinstance(v, dict):
            raise PersonaModelError("acceptance_rules 必须是 dict")
        for key, value in v.items():
            if key not in ACCEPTANCE_RULE_NAMES:
                raise PersonaModelError(
                    f"未定义的 acceptance_rules 规则名: {key!r}，"
                    f"允许: {sorted(ACCEPTANCE_RULE_NAMES)}"
                )
            if not isinstance(value, bool):
                raise PersonaModelError(
                    f"acceptance_rules[{key!r}] 必须是布尔值，收到: {value!r}"
                )
        return v

    # ── 跨字段校验 ──

    @model_validator(mode="after")
    def _cross_validate(self) -> "PersonaCard":
        # facts: fact_id 唯一
        seen: set[str] = set()
        facts_by_id: dict[str, PersonaFact] = {}
        for fact in self.facts:
            if fact.fact_id in seen:
                raise PersonaModelError(
                    f"facts 内 fact_id 重复: {fact.fact_id!r} (persona {self.persona_id})"
                )
            seen.add(fact.fact_id)
            facts_by_id[fact.fact_id] = fact

        # turns：按脚本顺序追踪「已披露」集合，校验披露/修正/撤回引用
        disclosed: set[str] = set()
        for turn in self.turns:
            for fid in turn.disclosures:
                if fid not in facts_by_id:
                    raise PersonaModelError(
                        f"turn {turn.id!r} 披露的 fact_id {fid!r} 不存在于 facts "
                        f"(persona {self.persona_id})"
                    )
            for corr in turn.corrections:
                for fid in (corr.old_fact_id, corr.new_fact_id):
                    if fid not in facts_by_id:
                        raise PersonaModelError(
                            f"turn {turn.id!r} 修正引用的 fact_id {fid!r} 不存在于 facts "
                            f"(persona {self.persona_id})"
                        )
                old = facts_by_id[corr.old_fact_id]
                new = facts_by_id[corr.new_fact_id]
                if old.field != new.field:
                    raise PersonaModelError(
                        f"turn {turn.id!r} 修正 {corr.old_fact_id!r}->{corr.new_fact_id!r} "
                        f"字段不一致: {old.field!r} vs {new.field!r} "
                        f"(persona {self.persona_id})"
                    )
                if corr.old_fact_id not in disclosed:
                    raise PersonaModelError(
                        f"turn {turn.id!r} 修正的旧 fact {corr.old_fact_id!r} "
                        f"必须在此前轮次已披露 (persona {self.persona_id})"
                    )
                if corr.new_fact_id not in turn.disclosures:
                    raise PersonaModelError(
                        f"turn {turn.id!r} 修正的新 fact {corr.new_fact_id!r} "
                        f"必须同时出现在本轮 disclosures（保证话术证据） "
                        f"(persona {self.persona_id})"
                    )
            for fid in turn.retractions:
                if fid not in facts_by_id:
                    raise PersonaModelError(
                        f"turn {turn.id!r} 撤回的 fact_id {fid!r} 不存在于 facts "
                        f"(persona {self.persona_id})"
                    )
                if fid not in disclosed:
                    raise PersonaModelError(
                        f"turn {turn.id!r} 撤回的 fact {fid!r} 必须在此前轮次已披露 "
                        f"(persona {self.persona_id})"
                    )
            disclosed.update(turn.disclosures)
        return self


# ── 辅助函数 ─────────────────────────────────────────────────────


def facts_from_attributes(attributes: dict[str, Any]) -> list[PersonaFact]:
    """从属性 dict 构造可披露 facts。

    标量字段 → fact_id = 字段名，value = 属性值；
    列表字段 → 每个元素一条 fact，fact_id = ``f"{field}_{i}"``（支持逐项披露）。
    非法字段/值直接抛 ValueError（复用 PersonaFact 的校验语义）。
    """
    facts: list[PersonaFact] = []
    for key in ALLOWED_PERSONA_FIELDS:
        if key not in attributes:
            continue
        value = attributes[key]
        if key in LIST_FIELDS and isinstance(value, list):
            for i, item in enumerate(value):
                facts.append(
                    PersonaFact(fact_id=f"{key}_{i}", field=key, value=item)
                )
        else:
            facts.append(PersonaFact(fact_id=key, field=key, value=value))
    # 确保没有遗漏/多出的键（避免顺序问题掩盖非法字段）
    for key in attributes:
        _check_field_allowed(key)
    return facts


def load_personas(source: Any) -> list[PersonaCard]:
    """加载并全量校验一组 persona。

    ``source`` 可以是：
      - JSON 文件路径（str / Path），内容为 persona 列表或 {"personas": [...]}；
      - 已解析的 list[dict]；
      - 已解析的 dict（含 ``personas`` 键，允许额外元数据键如 benchmark_id）。

    任一 persona 非法 → ValueError（带序号与具体原因）；persona_id 基准内重复 → ValueError。
    """
    if isinstance(source, (str, Path)):
        raw = json.loads(Path(source).read_text(encoding="utf-8"))
    else:
        raw = source

    if isinstance(raw, dict):
        if "personas" not in raw:
            raise PersonaModelError("基准 dict 必须包含 'personas' 列表")
        raw = raw["personas"]

    if not isinstance(raw, list):
        raise PersonaModelError("persona 基准必须是列表或含 'personas' 的 dict")

    cards: list[PersonaCard] = []
    errors: list[str] = []
    for idx, item in enumerate(raw):
        try:
            cards.append(PersonaCard.model_validate(item))
        except (ValidationError, ValueError) as exc:
            errors.append(f"persona[{idx}] 非法: {exc}")
    if errors:
        raise PersonaModelError(
            f"共 {len(errors)} 个非法 persona:\n" + "\n".join(errors)
        )

    ids = [c.persona_id for c in cards]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise PersonaModelError(f"persona_id 在基准内重复: {dupes}")
    return cards


def load_default_benchmark() -> list[PersonaCard]:
    """加载内置默认基准 ``benchmarks/g1_personas.json``（24 个，每风格 6 个）。"""
    return load_personas(DEFAULT_BENCHMARK_PATH)


def count_by_style(personas: list[PersonaCard]) -> dict[str, int]:
    """按风格层统计数量（报告 personas.by_style 的形状）。"""
    counts = {style: 0 for style in PERSONA_STYLES}
    for p in personas:
        counts[p.style] += 1
    return counts
