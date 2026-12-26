"""FIX-C3：「排行程」类明确指令应命中 _is_generate_intent 白名单

背景：R2 真实 GLM 对照中「别问了，直接给我排行程吧」在 baseline/guided
均未触发 generate_itinerary——白名单含「排个/排一下/安排」等，但不含
「排行程 / 排下行程 / 排行程单」这类口语指令。

边界：不放宽成裸「排」单字（防「排队/排练」误触），且只认明确指令语境，
不认一般疑问句（「你在排行程吗」「你想让我排行程吗」）。
"""
import pytest

from app.services.conversation.policies import _is_generate_intent


@pytest.mark.parametrize("text", [
    "别问了，直接给我排行程吧",
    "帮我排行程",
    "排个行程",
    "给我排下行程",
    "排行程单",
])
def test_pai_xingcheng_imperative_triggers(text):
    assert _is_generate_intent(text) is True


@pytest.mark.parametrize("text", [
    "排队",
    "排练",
    "排队要多久",
    "排练一下",
    "你在排行程吗",
    "你想让我排行程吗",
    "排行程吗？",
])
def test_pai_does_not_over_trigger(text):
    assert _is_generate_intent(text) is False


@pytest.mark.parametrize("text", [
    "生成",
    "安排",
    "规划",
    "北京帮我排一天的行程",
    "帮我排一下",
])
def test_existing_triggers_no_regression(text):
    assert _is_generate_intent(text) is True
