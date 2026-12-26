# -*- coding: utf-8 -*-
"""T012：Persona 模型与默认基准加载测试（US2）。

约束来源：
  - specs/004-dialogue-guidance-eval/data-model.md §1/§3/§11
  - specs/004-dialogue-guidance-eval/contracts/guidance-eval-contracts.md C4
覆盖：合法校验、四风格枚举、11 个允许画像字段、summary/_ 禁止、
动机七类、时长/强度范围、fact_id 唯一与 turn 披露引用、
非法输入与 extra 字段拒绝、默认基准（24 个 / 每风格 6 个）加载。
"""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.services.conversation.simulation.personas import (
    ALLOWED_PERSONA_FIELDS,
    PersonaCard,
    PersonaFact,
    ScriptCondition,
    ScriptTurn,
    facts_from_attributes,
    load_default_benchmark,
    load_personas,
)

VALID_ATTRIBUTES = {
    "destination": "北京",
    "primary": "恢复/逃离",
    "primary_intensity": 4,
    "hours": 8,
    "companions": "独自",
}


def _valid_card_dict(**overrides) -> dict:
    """构造一个最小合法 PersonaCard dict，便于逐字段破坏测试。

    单独覆盖 ``facts`` 时，默认 turn 的披露自动改为全部 fact_id，
    避免与默认披露列表脱节。
    """
    card = {
        "persona_id": "info_first_01",
        "style": "info_first",
        "attributes": dict(VALID_ATTRIBUTES),
        "facts": [
            {"fact_id": "primary", "field": "primary", "value": "恢复/逃离"},
            {"fact_id": "hours", "field": "hours", "value": 8},
            {"fact_id": "companions", "field": "companions", "value": "独自"},
        ],
        "turns": [
            {
                "id": "t1",
                "message_template": "最近太累了，想一个人去北京待上八小时放松一下。",
                "disclosures": ["primary", "hours", "companions"],
                "conditions": {"always": True},
            }
        ],
        "forbidden_values": {"destination": ["上海"]},
        "acceptance_rules": {"supported_city": True},
        "patience_turns": 6,
        "destination_flexible": False,
        "max_options_per_question": 3,
    }
    card.update(overrides)
    if "facts" in overrides and "turns" not in overrides:
        card["turns"][0]["disclosures"] = [f["fact_id"] for f in card["facts"]]
    return card


# ── 1. 合法 Persona 校验 ──────────────────────────────────────────


class TestValidPersona:
    def test_minimal_valid_card(self):
        card = PersonaCard.model_validate(_valid_card_dict())
        assert card.persona_id == "info_first_01"
        assert card.style == "info_first"
        assert card.patience_turns == 6
        assert card.destination_flexible is False
        assert card.max_options_per_question == 3

    def test_defaults_applied(self):
        data = _valid_card_dict()
        del data["forbidden_values"]
        del data["acceptance_rules"]
        del data["destination_flexible"]
        del data["max_options_per_question"]
        card = PersonaCard.model_validate(data)
        assert card.forbidden_values == {}
        assert card.acceptance_rules == {}
        assert card.destination_flexible is False
        assert card.max_options_per_question == 3

    def test_persona_fact_standalone(self):
        fact = PersonaFact.model_validate(
            {"fact_id": "must_see_0", "field": "must_see", "value": "故宫"}
        )
        assert fact.value == "故宫"

    def test_script_condition_requires_always_or_match_any(self):
        cond = ScriptCondition.model_validate({"always": True})
        assert cond.match_any == []
        cond2 = ScriptCondition.model_validate({"match_any": ["北京"]})
        assert cond2.always is False
        with pytest.raises(ValidationError):
            ScriptCondition.model_validate({"always": False, "match_any": []})

    def test_script_turn_requires_nonempty_message(self):
        with pytest.raises(ValidationError):
            ScriptTurn.model_validate({"id": "t1", "message_template": "", "disclosures": []})


# ── 2. 四个风格枚举 ───────────────────────────────────────────────


class TestStyleEnum:
    STYLES = ["info_first", "drip_feed", "destination_open", "change_or_adversarial"]

    @pytest.mark.parametrize("style", STYLES)
    def test_all_four_styles_accepted(self, style):
        card = PersonaCard.model_validate(_valid_card_dict(style=style))
        assert card.style == style

    @pytest.mark.parametrize("style", ["aggressive", "INFO_FIRST", "", "info-first", None])
    def test_invalid_style_rejected(self, style):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(style=style))


# ── 3. 允许 11 个画像业务字段；禁止 summary / _ 内部字段 ──────────


class TestAllowedFields:
    def test_allowed_fields_constant_has_exactly_11(self):
        assert len(ALLOWED_PERSONA_FIELDS) == 11
        assert set(ALLOWED_PERSONA_FIELDS) == {
            "destination", "origin", "primary", "primary_intensity", "secondary",
            "hours", "companions", "pace", "interests", "avoid", "must_see",
        }

    @pytest.mark.parametrize(
        "field,value",
        [
            ("destination", "西安"),
            ("origin", "上海"),
            ("primary", "美食/感官"),
            ("primary_intensity", 3),
            ("secondary", ["美食/感官", "文化/沉浸"]),
            ("hours", 6),
            ("companions", "父母"),
            ("pace", "松散"),
            ("interests", ["古建筑", "咖啡馆"]),
            ("avoid", ["人多", "购物"]),
            ("must_see", ["兵马俑"]),
        ],
    )
    def test_each_allowed_field_accepted(self, field, value):
        attrs = {field: value}
        facts = [{"fact_id": field, "field": field, "value": value}]
        card = PersonaCard.model_validate(
            _valid_card_dict(attributes=attrs, facts=facts)
        )
        assert card.attributes[field] == value

    def test_summary_field_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(attributes={**VALID_ATTRIBUTES, "summary": "想放松"})
            )

    def test_internal_underscore_field_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(attributes={**VALID_ATTRIBUTES, "_hidden": "x"})
            )

    def test_unknown_attribute_field_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(attributes={**VALID_ATTRIBUTES, "budget": "500"})
            )

    def test_unknown_fact_field_rejected(self):
        with pytest.raises(ValidationError):
            PersonaFact.model_validate({"fact_id": "f", "field": "summary", "value": "x"})
        with pytest.raises(ValidationError):
            PersonaFact.model_validate({"fact_id": "f", "field": "_x", "value": "x"})

    def test_forbidden_values_field_must_be_allowed(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(forbidden_values={"summary": ["坏话"]})
            )
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(forbidden_values={"not_a_field": ["x"]})
            )

    def test_forbidden_values_must_be_nonempty_string_lists(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(forbidden_values={"destination": []}))
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(forbidden_values={"destination": [""]}))
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(forbidden_values={"destination": ["ok", 3]}))


# ── 4. 动机七类 ──────────────────────────────────────────────────


class TestMotivations:
    SEVEN = [
        "恢复/逃离", "连接/关系", "探索/新奇", "表达/展示",
        "成就/完成", "文化/沉浸", "美食/感官",
    ]

    @pytest.mark.parametrize("motivation", SEVEN)
    def test_seven_motivations_accepted(self, motivation):
        card = PersonaCard.model_validate(
            _valid_card_dict(
                attributes={"primary": motivation},
                facts=[{"fact_id": "primary", "field": "primary", "value": motivation}],
            )
        )
        assert card.attributes["primary"] == motivation

    @pytest.mark.parametrize("bad", ["度假", "购物", "relax", ""])
    def test_non_motivation_primary_rejected(self, bad):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(
                    attributes={"primary": bad},
                    facts=[{"fact_id": "primary", "field": "primary", "value": bad}],
                )
            )

    def test_secondary_items_must_be_motivations(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(attributes={"secondary": ["美食/感官", "度假"]})
            )

    def test_placeholder_as_ground_truth_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(attributes={**VALID_ATTRIBUTES, "destination": "未知"})
            )
        with pytest.raises(ValidationError):
            PersonaFact.model_validate(
                {"fact_id": "d", "field": "destination", "value": "随便"}
            )


# ── 5. 时长 / 强度范围 ───────────────────────────────────────────


class TestRanges:
    @pytest.mark.parametrize("hours", [1, 6, 12])
    def test_hours_in_range_accepted(self, hours):
        card = PersonaCard.model_validate(
            _valid_card_dict(
                attributes={**VALID_ATTRIBUTES, "hours": hours},
                facts=[{"fact_id": "primary", "field": "primary", "value": "恢复/逃离"},
                       {"fact_id": "hours", "field": "hours", "value": hours}],
            )
        )
        assert card.attributes["hours"] == hours

    @pytest.mark.parametrize("hours", [0, 13, -1, "8", 8.5, True])
    def test_hours_out_of_range_or_wrong_type_rejected(self, hours):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(attributes={**VALID_ATTRIBUTES, "hours": hours})
            )

    @pytest.mark.parametrize("intensity", [1, 3, 5])
    def test_intensity_in_range_accepted(self, intensity):
        card = PersonaCard.model_validate(
            _valid_card_dict(
                attributes={**VALID_ATTRIBUTES, "primary_intensity": intensity},
            )
        )
        assert card.attributes["primary_intensity"] == intensity

    @pytest.mark.parametrize("intensity", [0, 6, "4", 4.5, True])
    def test_intensity_out_of_range_or_wrong_type_rejected(self, intensity):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(
                    attributes={**VALID_ATTRIBUTES, "primary_intensity": intensity},
                )
            )

    def test_patience_turns_must_be_positive(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(patience_turns=0))
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(patience_turns=-2))
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(patience_turns="6"))

    def test_max_options_per_question_must_be_2_or_3(self):
        assert PersonaCard.model_validate(
            _valid_card_dict(max_options_per_question=2)
        ).max_options_per_question == 2
        for bad in [1, 4, 0, "3"]:
            with pytest.raises(ValidationError):
                PersonaCard.model_validate(_valid_card_dict(max_options_per_question=bad))


# ── 6. fact_id 唯一 + turns 披露引用存在 + 修正/撤回 ──────────────


class TestFactReferences:
    def test_duplicate_fact_id_rejected(self):
        facts = [
            {"fact_id": "primary", "field": "primary", "value": "恢复/逃离"},
            {"fact_id": "primary", "field": "hours", "value": 8},
        ]
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(facts=facts))

    def test_disclosure_referencing_missing_fact_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(
                    facts=[{"fact_id": "primary", "field": "primary", "value": "恢复/逃离"}],
                    turns=[{
                        "id": "t1",
                        "message_template": "太累了。",
                        "disclosures": ["hours"],
                        "conditions": {"always": True},
                    }],
                )
            )

    def test_correction_requires_same_field_and_existing_ids(self):
        facts = [
            {"fact_id": "hours", "field": "hours", "value": 8},
            {"fact_id": "hours_v2", "field": "hours", "value": 4},
        ]
        # 修正的新 fact 必须在本轮 disclosures 里（保证有话术证据），旧 fact 必须之前已披露
        turns = [
            {"id": "t1", "message_template": "大概有八小时。",
             "disclosures": ["hours"], "conditions": {"always": True}},
            {"id": "t2", "message_template": "想了一下，只有四小时。",
             "disclosures": ["hours_v2"],
             "corrections": [{"old_fact_id": "hours", "new_fact_id": "hours_v2"}],
             "conditions": {"always": True}},
        ]
        card = PersonaCard.model_validate(
            _valid_card_dict(facts=facts, turns=turns)
        )
        assert card.turns[1].corrections[0].old_fact_id == "hours"

    def test_correction_field_mismatch_rejected(self):
        facts = [
            {"fact_id": "hours", "field": "hours", "value": 8},
            {"fact_id": "companions", "field": "companions", "value": "朋友"},
        ]
        turns = [
            {"id": "t1", "message_template": "八小时。",
             "disclosures": ["hours"], "conditions": {"always": True}},
            {"id": "t2", "message_template": "和朋友。",
             "disclosures": ["companions"],
             "corrections": [{"old_fact_id": "hours", "new_fact_id": "companions"}],
             "conditions": {"always": True}},
        ]
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(facts=facts, turns=turns))

    def test_correction_of_undisclosed_old_fact_rejected(self):
        facts = [
            {"fact_id": "hours", "field": "hours", "value": 8},
            {"fact_id": "hours_v2", "field": "hours", "value": 4},
        ]
        turns = [
            {"id": "t1", "message_template": "只有四小时。",
             "disclosures": ["hours_v2"],
             "corrections": [{"old_fact_id": "hours", "new_fact_id": "hours_v2"}],
             "conditions": {"always": True}},
        ]
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(facts=facts, turns=turns))

    def test_retraction_must_reference_existing_and_disclosed_fact(self):
        facts = [
            {"fact_id": "must_see_0", "field": "must_see", "value": "故宫"},
        ]
        turns = [
            {"id": "t1", "message_template": "必去故宫。",
             "disclosures": ["must_see_0"], "conditions": {"always": True}},
            {"id": "t2", "message_template": "算了，故宫不去了。",
             "disclosures": [], "retractions": ["must_see_0"],
             "conditions": {"always": True}},
        ]
        card = PersonaCard.model_validate(_valid_card_dict(facts=facts, turns=turns))
        assert card.turns[1].retractions == ["must_see_0"]

    def test_retraction_of_missing_fact_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(
                    turns=[{
                        "id": "t1", "message_template": "算了不去了。",
                        "disclosures": [], "retractions": ["ghost"],
                        "conditions": {"always": True},
                    }]
                )
            )


# ── 7. 非法输入与 extra 字段拒绝 ─────────────────────────────────


class TestForbiddenExtra:
    def test_extra_top_level_field_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(system_prompt="leak"))

    def test_extra_fact_field_rejected(self):
        with pytest.raises(ValidationError):
            PersonaFact.model_validate(
                {"fact_id": "f", "field": "hours", "value": 8, "confidence": 0.9}
            )

    def test_extra_turn_field_rejected(self):
        with pytest.raises(ValidationError):
            ScriptTurn.model_validate(
                {"id": "t", "message_template": "x", "disclosures": [], "weight": 1}
            )

    def test_extra_condition_field_rejected(self):
        with pytest.raises(ValidationError):
            ScriptCondition.model_validate({"always": True, "priority": 1})

    def test_empty_persona_id_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(persona_id=""))

    def test_empty_message_template_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(
                    turns=[{"id": "t1", "message_template": "", "disclosures": []}]
                )
            )

    def test_unknown_acceptance_rule_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(acceptance_rules={"made_up_rule": True})
            )

    def test_non_bool_acceptance_rule_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(
                _valid_card_dict(acceptance_rules={"supported_city": "yes"})
            )

    def test_non_dict_attributes_rejected(self):
        with pytest.raises(ValidationError):
            PersonaCard.model_validate(_valid_card_dict(attributes=["primary"]))


# ── 8. facts_from_attributes 辅助 ────────────────────────────────


class TestFactsFromAttributes:
    def test_scalar_fields_map_to_field_named_facts(self):
        facts = facts_from_attributes({"primary": "恢复/逃离", "hours": 8})
        by_id = {f.fact_id: f for f in facts}
        assert by_id["primary"].field == "primary"
        assert by_id["primary"].value == "恢复/逃离"
        assert by_id["hours"].value == 8

    def test_list_fields_split_into_per_item_facts(self):
        facts = facts_from_attributes({"interests": ["古建筑", "咖啡馆"]})
        assert [f.fact_id for f in facts] == ["interests_0", "interests_1"]
        assert all(f.field == "interests" for f in facts)

    def test_built_facts_pass_in_a_card(self):
        attrs = {"primary": "美食/感官", "hours": 6, "interests": ["夜市"]}
        facts = facts_from_attributes(attrs)
        fact_dicts = [f.model_dump() for f in facts]
        card = PersonaCard.model_validate(
            _valid_card_dict(
                attributes=attrs,
                facts=fact_dicts,
                turns=[{
                    "id": "t1",
                    "message_template": "想吃夜市，大概六小时。",
                    "disclosures": [f["fact_id"] for f in fact_dicts],
                    "conditions": {"always": True},
                }],
            )
        )
        assert len(card.facts) == len(fact_dicts)

    def test_helper_rejects_disallowed_field(self):
        with pytest.raises(ValueError):
            facts_from_attributes({"summary": "x"})
        with pytest.raises(ValueError):
            facts_from_attributes({"_secret": "x"})


# ── 9. 默认基准加载 ──────────────────────────────────────────────


BENCHMARK_PATH = (
    Path(__file__).resolve().parent.parent
    / "app" / "services" / "conversation" / "simulation" / "benchmarks" / "g1_personas.json"
)


class TestDefaultBenchmark:
    def test_load_default_benchmark_returns_24(self):
        personas = load_default_benchmark()
        assert len(personas) == 24

    def test_styles_six_each(self):
        personas = load_default_benchmark()
        counts = {}
        for p in personas:
            counts[p.style] = counts.get(p.style, 0) + 1
        assert counts == {
            "info_first": 6,
            "drip_feed": 6,
            "destination_open": 6,
            "change_or_adversarial": 6,
        }

    def test_all_persona_ids_unique(self):
        personas = load_default_benchmark()
        ids = [p.persona_id for p in personas]
        assert len(ids) == len(set(ids))

    def test_every_card_fully_valid_and_scripted(self):
        personas = load_default_benchmark()
        for p in personas:
            assert p.persona_id
            assert p.patience_turns >= 1
            assert p.turns, f"{p.persona_id} 必须有脚本 turns"
            fact_ids = {f.fact_id for f in p.facts}
            for t in p.turns:
                # 每个有披露的 turn 都引用已存在 fact
                assert all(d in fact_ids for d in t.disclosures)

    def test_coverage_dimensions_present(self):
        personas = load_default_benchmark()
        styles = {p.persona_id: p for p in personas}
        # 目的地开放（缺目的地）
        assert any(
            p.destination_flexible and "destination" not in p.attributes
            for p in personas
        )
        # 缺时长 / 缺同伴
        assert any("hours" not in p.attributes for p in personas)
        assert any("companions" not in p.attributes for p in personas)
        # 必去与避忌
        assert any("must_see" in p.attributes for p in personas)
        assert any("avoid" in p.attributes for p in personas)
        # 中途修正
        assert any(
            any(t.corrections for t in p.turns) for p in personas
        )
        # 撤回
        assert any(
            any(t.retractions for t in p.turns) for p in personas
        )
        # 明确拒答/对抗（change_or_adversarial 层本身即覆盖）
        assert any(p.style == "change_or_adversarial" for p in personas)
        # 目的地开放的 persona 应有 flexible 标记
        open_personas = [p for p in personas if p.style == "destination_open"]
        assert open_personas and all(p.destination_flexible for p in open_personas)

    def test_benchmark_file_exists_with_parent_dir(self):
        assert BENCHMARK_PATH.is_file()
        assert BENCHMARK_PATH.parent.is_dir()

    def test_load_personas_from_list_of_dicts(self):
        raw = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw = raw["personas"]
        personas = load_personas(raw)
        assert len(personas) == 24

    def test_load_personas_rejects_invalid_entry(self):
        bad = [_valid_card_dict(), {"persona_id": "broken", "style": "info_first"}]
        with pytest.raises(ValueError):
            load_personas(bad)

    def test_load_personas_rejects_duplicate_ids(self):
        with pytest.raises(ValueError):
            load_personas([_valid_card_dict(), _valid_card_dict()])
