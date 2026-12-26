"""US1 行程叙述防幻觉校验与失败安全降级（离线：注入假 LLM，零真实调用）"""
import pytest

from app.services.narrative import _verify_narrative, narrate

STOPS = [{"name": "故宫博物院"}, {"name": "天坛公园"}]


# ── _verify_narrative：虚构地点检测 ──

def test_detects_fake_next_to_real_same_sentence():
    """真实站名与虚构后缀地点同句相邻 → 必须报告虚构地点"""
    ok, suspects = _verify_narrative("上午去天坛公园和中山公园。", STOPS)
    assert not ok
    assert any("中山" in s for s in suspects), suspects


def test_detects_fake_after_real_with_connector():
    """「天坛公园附近的中山公园」不能被真实站名整体放行"""
    ok, suspects = _verify_narrative("天坛公园附近的中山公园也值得一去。", STOPS)
    assert not ok
    assert any("中山" in s for s in suspects), suspects


def test_detects_fake_before_real_same_sentence():
    ok, suspects = _verify_narrative("顺路逛了北海公园，然后去故宫博物院。", STOPS)
    assert not ok
    assert any("北海" in s for s in suspects), suspects


def test_detects_pure_fake():
    ok, suspects = _verify_narrative("下午顺路去中山公园散步。", STOPS)
    assert not ok
    assert any("中山" in s for s in suspects)


def test_clean_narrative_real_full_names():
    """BUG-10 回归：真实全称 + 上下文粘连不得误报"""
    ok, suspects = _verify_narrative(
        "上午九点到达故宫博物院，之后前往天坛公园，傍晚从天坛公园离开。", STOPS)
    assert ok
    assert suspects == []


def test_clean_narrative_real_short_names():
    """合理简称（故宫 / 天坛）不得误报"""
    ok, suspects = _verify_narrative("先到故宫，再到天坛公园。", STOPS)
    assert ok
    assert suspects == []
    ok, suspects = _verify_narrative("先到故宫，再去天坛。", STOPS)
    assert ok
    assert suspects == []


@pytest.mark.parametrize("text", [
    "到达故宫博物院。",
    "游故宫博物院吧。",
    "前往天坛公园。",
    "到达故宫。",
])
def test_clean_real_suffix_words_not_flagged(text):
    ok, suspects = _verify_narrative(text, STOPS)
    assert ok, suspects
    assert suspects == []


def test_empty_text_returns_pass():
    assert _verify_narrative("", STOPS) == (True, [])


def test_suspects_capped_at_five():
    text = "".join(f"去{a}公园，" for a in "甲乙丙丁戊己庚辛")
    ok, suspects = _verify_narrative(text, STOPS)
    assert not ok
    assert len(suspects) == 5


def test_stops_with_empty_or_duplicate_names_do_not_crash():
    stops = [{"name": ""}, {"name": None}, {"name": "故宫博物院"}, {"name": "故宫博物院"}]
    ok, suspects = _verify_narrative("上午到达故宫博物院。", stops)
    assert ok and suspects == []
    ok, suspects = _verify_narrative("下午去中山公园。", stops)
    assert not ok


# ── narrate：假 LLM + 安全降级 ──

def _itin():
    return {
        "stops": [
            {"name": "故宫博物院", "arrive": "09:00", "hours": 3,
             "level": "5A", "district": "东城区", "crowd": 3.0},
            {"name": "天坛公园", "arrive": "13:00", "hours": 2,
             "level": "5A", "district": "东城区", "crowd": 2.0},
        ],
        "hours": 6,
        "total_distance_km": 8.5,
        "risks": [],
    }


class FakeLLM:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def chat(self, messages, **kwargs):
        self.calls.append(messages)
        if not self.outputs:
            raise AssertionError("LLM 调用次数超出预期")
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def test_narrate_first_pass_ok_calls_once():
    llm = FakeLLM(["上午到达故宫博物院，之后前往天坛公园，节奏从容。"])
    out = narrate(_itin(), "放松", llm=llm)
    assert out == "上午到达故宫博物院，之后前往天坛公园，节奏从容。"
    assert len(llm.calls) == 1


def test_narrate_retry_ok_returns_rewrite_with_two_calls():
    llm = FakeLLM([
        "上午到达故宫博物院，顺路去中山公园。",
        "上午到达故宫博物院，之后前往天坛公园。",
    ])
    out = narrate(_itin(), "放松", llm=llm)
    assert out == "上午到达故宫博物院，之后前往天坛公园。"
    assert len(llm.calls) == 2


def test_narrate_retry_still_bad_returns_safe_fallback():
    llm = FakeLLM([
        "上午到达故宫博物院，再去中山公园。",
        "上午到达天坛公园附近的中山公园。",
    ])
    out = narrate(_itin(), "放松", llm=llm)
    assert isinstance(out, str)
    assert len(llm.calls) == 2
    assert "中山公园" not in out
    assert "故宫博物院" in out and "天坛公园" in out
    assert "09:00" in out and "13:00" in out
    assert "6" in out
    assert "放松" in out
    ok, suspects = _verify_narrative(out, _itin()["stops"])
    assert ok, suspects


def test_narrate_first_empty_retry_empty_returns_safe_fallback():
    llm = FakeLLM(["   ", ""])
    out = narrate(_itin(), "放松", llm=llm)
    assert isinstance(out, str) and out.strip()
    assert len(llm.calls) == 2
    assert "故宫博物院" in out and "天坛公园" in out
    assert "放松" in out


def test_narrate_first_empty_retry_ok_returns_rewrite():
    llm = FakeLLM(["", "上午到达故宫博物院，之后前往天坛公园。"])
    out = narrate(_itin(), "放松", llm=llm)
    assert out == "上午到达故宫博物院，之后前往天坛公园。"
    assert len(llm.calls) == 2


def test_narrate_retry_empty_after_bad_first_returns_fallback():
    llm = FakeLLM(["上午到达故宫博物院，再去中山公园。", "  "])
    out = narrate(_itin(), "放松", llm=llm)
    assert len(llm.calls) == 2
    assert "中山公园" not in out
    assert "故宫博物院" in out


def test_narrate_retry_raises_returns_fallback():
    llm = FakeLLM(["上午到达故宫博物院，再去中山公园。", RuntimeError("boom")])
    out = narrate(_itin(), "放松", llm=llm)
    assert len(llm.calls) == 2
    assert isinstance(out, str) and out.strip()
    assert "中山公园" not in out
    assert "故宫博物院" in out and "天坛公园" in out


def test_narrate_fallback_without_stops_is_readable():
    llm = FakeLLM(["", ""])
    out = narrate({"stops": [], "hours": 0, "total_distance_km": 0}, "放松", llm=llm)
    assert isinstance(out, str) and out.strip()
    assert len(llm.calls) == 2
