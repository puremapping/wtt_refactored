"""抽取 prompt 权威标注与暴露面 —— FIX-B3（方案 B 第 3 包）

离线锁定 `_build_extract_messages` 的暴露面与权威声明：
  - 只送权威公开画像（剔除 `_void` 等 `_` 内部键）；
  - 墓碑内部结构（键名/op/field/turn/编码串）绝不进入 prompt；
  - 失效值以纯文本声明「已作废、禁止再抽」；
  - 声明当前画像权威、无新信息返回 `{}`、`origin` 仅在明确出发地时填；
  - 纯函数，不触库、不调 LLM、不改会话状态。

零真实 LLM、零网络、零真实 `data/wtt.db`。
"""
import copy
import json

from app.services.conversation import corrections as corr
from app.services.conversation.models import VOID_KEY, Conversation
from app.services.conversation.prompts import (
    EXTRACT_PROMPT,
    _build_extract_messages,
    _void_value_texts,
)

STEP3_CORRECTIONS = [
    {"field": "destination", "op": "replace", "value": "成都"},
    {"field": "must_see", "op": "remove_value", "value": "兵马俑"},
    {"field": "hours", "op": "clear"},
]


def _conv(corrected: bool = True):
    conv = Conversation(
        session_id="ses_b3_prompt",
        profile={
            "destination": "西安",
            "primary_intensity": 3,
            "secondary": ["美食/感官"],
            "hours": 8,
            "companions": "父母",
            "must_see": ["大雁塔", "兵马俑"],
            "_turns": 1,
        },
        messages=[
            {"role": "user",
             "content": "想去西安和父母一起吃美食，必去兵马俑和大雁塔，玩8小时"},
            {"role": "assistant", "content": "好的，我了解一下。"},
        ],
        turn=1,
        ready=True,
    )
    if corrected:
        corr.apply_profile_corrections(conv, {"corrections": STEP3_CORRECTIONS})
    return conv


def _prompt_text(conv):
    msgs = _build_extract_messages(conv)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "system" and msgs[0]["content"] == EXTRACT_PROMPT
    assert msgs[1]["role"] == "user"
    return msgs[1]["content"]


# ── 1. 权威公开画像与内部键剔除 ──

def test_public_profile_only_no_internal_keys():
    conv = _conv()
    text = _prompt_text(conv)
    assert '"destination": "成都"' in text
    assert '"must_see": ["大雁塔"]' in text
    assert '"hours"' not in text
    assert VOID_KEY not in text
    for key in conv.profile:
        if key.startswith("_"):
            assert key not in text


def test_void_structure_never_exposed():
    """墓碑内部键、op/field/turn 与编码串均不得进入 prompt。"""
    conv = _conv()
    raw = json.dumps(conv.profile[VOID_KEY], ensure_ascii=False)
    text = _prompt_text(conv)
    assert VOID_KEY not in text
    assert raw not in text
    for token in ('"op"', '"old_value"', '"turn"', '"field"', '\\u897f\\u5b89'):
        assert token not in text


def test_unrelated_internal_keys_stripped():
    conv = _conv(corrected=False)
    conv.profile["_delegated_to"] = {"name": "internal"}
    conv.profile["_strategy"] = "guided"
    text = _prompt_text(conv)
    assert "_delegated_to" not in text
    assert "_strategy" not in text
    assert '"destination": "西安"' in text


def test_no_profile_no_authoritative_section():
    conv = Conversation(session_id="ses_empty", profile={}, messages=[
        {"role": "user", "content": "想去北京"}], turn=1)
    text = _prompt_text(conv)
    assert "当前权威画像（用户已确认" not in text
    assert "1. 想去北京" in text


# ── 2. 失效值声明 ──

def test_void_value_texts_decoded_plain_values():
    conv = _conv()
    values = _void_value_texts(conv.profile)
    assert "西安" in values
    assert "兵马俑" in values
    assert "8 小时" in values
    assert all(isinstance(v, str) for v in values)


def test_invalidated_values_declared_as_void():
    conv = _conv()
    text = _prompt_text(conv)
    assert "已作废的失效值" in text
    assert "禁止再抽取" in text
    assert "西安" in text.split("已作废的失效值", 1)[1]
    assert "兵马俑" in text.split("已作废的失效值", 1)[1]
    assert "8 小时" in text.split("已作废的失效值", 1)[1]


def test_no_void_section_without_tombstone():
    conv = _conv(corrected=False)
    assert _void_value_texts(conv.profile) == []
    assert "已作废的失效值" not in _prompt_text(conv)


# ── 3. 权威与 origin / {} 声明 ──

def test_authority_and_empty_object_declarations():
    conv = _conv()
    text = _prompt_text(conv)
    assert "当前权威画像" in text
    assert "以此为准" in text
    assert "没有新信息就返回 {}" in text
    assert "历史中被纠正的旧值作废" in text


def test_origin_only_with_explicit_departure_evidence():
    conv = _conv()
    text = _prompt_text(conv)
    assert "origin 仅在用户明确说" in text
    assert "不得把目的地当作出发地" in text
    assert "没有新信息就直接返回 `{}`" in EXTRACT_PROMPT
    assert "当前权威画像优先于历史发言" in EXTRACT_PROMPT


def test_user_history_retained_with_invalidation_note():
    """保留完整用户原话以提取后轮动机，但标注与权威画像冲突的旧内容已作废。"""
    conv = _conv()
    text = _prompt_text(conv)
    assert "1. 想去西安和父母一起吃美食，必去兵马俑和大雁塔，玩8小时" in text
    assert "与当前权威画像冲突的旧内容已作废" in text
    assert "请综合以上全部内容抽取" not in text


# ── 4. 纯函数与无副作用 ──

def test_build_extract_messages_is_pure():
    conv = _conv()
    snapshot = copy.deepcopy(conv.profile)
    messages_snapshot = copy.deepcopy(conv.messages)
    t1 = _prompt_text(conv)
    t2 = _prompt_text(conv)
    assert t1 == t2
    assert conv.profile == snapshot
    assert conv.messages == messages_snapshot


def test_build_extract_messages_no_db_or_llm(monkeypatch):
    import sqlite3
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod

    def _forbidden(*args, **kwargs):
        raise AssertionError("B3 prompt 构造不得触库或调 LLM")

    monkeypatch.setattr(sqlite3, "connect", _forbidden)
    monkeypatch.setattr(llm_mod, "LLM", _forbidden)
    monkeypatch.setattr(orch, "LLM", _forbidden)
    assert "当前权威画像" in _prompt_text(_conv())
