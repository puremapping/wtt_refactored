#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T018：对话模型喂料来源块测试先行（US3，Dispatch D16）。

依据 ``specs/007-source-evidence/contracts/evidence-contracts.md`` K7 与
``specs/007-source-evidence/research.md`` R6。

约定：
- A 组 ``test_prompt_text_`` 只测 ``ev.build_prompt_evidence_text``；
  顶层仅导入模块对象 ``ev``，在测试体内取属性，使未实现时以 ``AttributeError``
  失败而非 collection error，供 D17 用 ``-k prompt_text`` 单独跑绿；
- B 组 ``test_facts_block_`` 测 ``BuiltinAgent._facts_block`` 与 ``answer`` 集成，
  供 D18 汇合验证；
- 构造方式严格对齐 ``tests/test_agent_facts.py`` 的 ``build_agent`` + ``FakeLLM``，
  全部使用 ``tmp_db`` 临时库，零真实 LLM、零网络、绝不触碰 ``data/wtt.db``。
"""
import re
import sqlite3

from app.services import agent_facts
from app.services import evidence as ev
from app.services.agent_runtime import BuiltinAgent, build_agent


class FakeLLM:
    """与 tests/test_agent_facts.py 相同的假 LLM 写法。"""

    def __init__(self, reply="好"):
        self.reply = reply
        self.calls = []

    def chat(self, messages, temperature=0.3, model=None, force_json=False):
        self.calls.append(messages)
        return self.reply


_AUTO_ID = 0


def _item(value="free", source_name="源A", **overrides):
    """构造可通过 K1 校验的 ``EvidenceInput`` dict（每次生成唯一 source_url）。"""
    global _AUTO_ID
    _AUTO_ID += 1
    is_demo = overrides.get("is_demo", False)
    item = {
        "city": "成都",
        "name": "武侯祠",
        "dimension": "ticket_free",
        "evidence_type": "objective",
        "value": value,
        "summary": f"{source_name} 证据摘要 {value}",
        "source_kind": "demo" if is_demo else "official",
        "source_name": source_name,
        "source_url": f"https://example.com/evidence-prompt/{_AUTO_ID}",
        "source_ref": "",
        "evidence_time": "2026-10-01",
        "time_basis": "published",
        "credibility": "high",
        "is_demo": is_demo,
    }
    item.update(overrides)
    return item


def _import_items(items):
    res = ev.import_evidence_batch({"version": "1.0", "items": items})
    assert res["ok"] is True, f"测试前置导入失败：{res['errors']}"
    assert res["inserted"] == len(items), res
    return res


def _seed_attractions(db_path, city, rows):
    conn = sqlite3.connect(db_path)
    for name, level, district, ticket_free in rows:
        conn.execute(
            "INSERT INTO attractions (name, level, district, city, ticket_free) "
            "VALUES (?,?,?,?,?)", (name, level, district, city, ticket_free))
    conn.commit()
    conn.close()


def _make_agent(city, llm=None, team_name="成都市文旅局"):
    if llm is None:
        llm = FakeLLM("宽窄巷子和武侯祠都不错。")
    agent = build_agent({
        "id": "a1", "team_id": "t1", "team_name": team_name,
        "name": f"{city}小助手", "region": city, "prompt": "热情",
        "status": "published", "kind": "builtin",
    }, llm=llm)
    assert isinstance(agent, BuiltinAgent)
    return agent, llm


# ---------------------------------------------------------------------------
# A 组：build_prompt_evidence_text（供 D17 用 -k prompt_text 单独跑）
# ---------------------------------------------------------------------------

def test_prompt_text_empty_city_returns_empty(tmp_db):
    """空证据表或空城市名 → 返回空字符串。"""
    assert ev.build_prompt_evidence_text("成都") == ""
    assert ev.build_prompt_evidence_text("") == ""


def test_prompt_text_contains_real_sources_and_rules(tmp_db):
    """非空证据块含标题、真实来源名/时间/可信度标签、演示标记与防编造约束。"""
    official_time = "2026-09-15"
    demo_time = "2026-10-05"
    _import_items([
        _item(
            value="4A", dimension="level", name="武侯祠",
            source_name="成都市文广旅局等级公告", evidence_time=official_time,
            credibility="high", source_kind="official",
            summary="武侯祠获评国家4A级旅游景区",
        ),
        _item(
            value="free", dimension="ticket_free", name="宽窄巷子",
            source_name="演示样本平台评价", evidence_time=demo_time,
            credibility="medium", is_demo=True, source_kind="demo",
            summary="演示样本称宽窄巷子免费进入",
        ),
    ])

    text = ev.build_prompt_evidence_text("成都")

    assert isinstance(text, str) and text
    assert "【多源证据与来源" in text
    assert "成都市文广旅局等级公告" in text
    assert "演示样本平台评价" in text
    assert official_time in text
    assert demo_time in text
    assert "高" in text  # credibility=high 的中文标签
    demo_lines = [line for line in text.splitlines() if "演示样本平台评价" in line]
    assert demo_lines and all("演示" in line for line in demo_lines), \
        "包含演示来源的行必须带「演示」字样"
    assert "不得编造链接、日期或来源" in text


def test_prompt_text_conflict_includes_both_values_and_no_fake_url(tmp_db):
    """冲突组同时给出来源与两种说法；不伪造库内不存在的链接。"""
    url_a = "https://alpha-official.example.cn/notice/1"
    url_b = "https://beta-media.example.cn/post/2"
    _import_items([
        _item(
            value="free", source_name="来源甲文旅局",
            summary="来源甲免费说明", source_url=url_a,
        ),
        _item(
            value="paid", source_name="来源乙点评站",
            summary="来源乙收费说明", source_url=url_b,
        ),
    ])

    text = ev.build_prompt_evidence_text("成都")

    assert text
    assert "来源甲文旅局" in text
    assert "来源乙点评站" in text
    assert "免费" in text
    assert "收费" in text
    assert "javascript:" not in text.lower()
    assert "http://fake" not in text
    # 若文本中出现 URL，只允许是库内真实导入的 URL，不允许伪造域名
    urls_in_text = re.findall(r"https?://[^\s，。；、）)]+", text)
    assert set(urls_in_text) <= {url_a, url_b}, f"出现伪造 URL：{urls_in_text}"


def test_prompt_text_city_isolation(tmp_db):
    """成都的证据文本不含北京专属来源名。"""
    _import_items([
        _item(city="成都", source_name="成都专属来源甲"),
        _item(city="北京", name="故宫", source_name="北京专属来源乙"),
    ])

    text = ev.build_prompt_evidence_text("成都")

    assert "成都专属来源甲" in text
    assert "北京专属来源乙" not in text


# ---------------------------------------------------------------------------
# B 组：BuiltinAgent._facts_block / answer 集成（供 D18 汇合验证）
# ---------------------------------------------------------------------------

def test_facts_block_unchanged_when_no_evidence(tmp_db):
    """无 evidence_records 时 _facts_block 与原 format_facts(fetch_facts(...)) 字节一致。"""
    _seed_attractions(tmp_db, "北京", [
        ("故宫博物院", "5A", "东城区", 0),
        ("天坛公园", "5A", "东城区", 0),
        ("景山公园", "4A", "西城区", 1),
    ])
    agent, _ = _make_agent("北京", team_name="北京市文旅局")

    base = agent_facts.format_facts(agent_facts.fetch_facts("北京", "有什么"))
    block = agent._facts_block("有什么")

    assert base, "测试前置：北京应有非空官方名录"
    assert block == base


def test_facts_block_appends_sources_and_keeps_base(tmp_db):
    """有证据时 _facts_block 保留原 facts 并追加真实来源；answer 仍只调 1 次 LLM。"""
    _seed_attractions(tmp_db, "成都", [
        ("武侯祠", "4A", "武侯区", 0),
        ("宽窄巷子", "3A", "青羊区", 1),
    ])
    source_name = "成都文旅官方核验来源"
    _import_items([
        _item(value="free", name="宽窄巷子", source_name=source_name),
    ])
    llm = FakeLLM("推荐武侯祠与宽窄巷子。")
    agent, llm = _make_agent("成都", llm=llm)

    base = agent_facts.format_facts(agent_facts.fetch_facts("成都", "成都有什么"))
    assert base, "测试前置：成都应有非空官方名录"
    block = agent._facts_block("成都有什么")

    assert block.startswith(base) or all(
        line in block for line in base.splitlines() if line
    ), "原官方名录行必须保留在 _facts_block 中"
    assert source_name in block

    res = agent.answer("成都有什么")
    assert res.degraded is False
    assert len(llm.calls) == 1, "追加证据来源不得新增模型调用次数"
    system = llm.calls[0][0]["content"]
    assert "只能用上面清单" in system
    assert source_name in system


def test_facts_block_survives_evidence_error(tmp_db, monkeypatch):
    """证据来源函数抛异常时，_facts_block 不抛错且原样返回原 facts 文本。"""
    import app.services.agent_runtime as runtime_mod

    _seed_attractions(tmp_db, "成都", [
        ("武侯祠", "4A", "武侯区", 0),
        ("杜甫草堂博物馆", "4A", "青羊区", 0),
    ])

    def boom(*args, **kwargs):
        raise RuntimeError("证据库查询炸了")

    # raising=False：当前 build_prompt_evidence_text 尚未实现时也能挂载补丁
    monkeypatch.setattr(ev, "build_prompt_evidence_text", boom, raising=False)
    if hasattr(runtime_mod, "build_prompt_evidence_text"):
        monkeypatch.setattr(runtime_mod, "build_prompt_evidence_text", boom)

    agent, _ = _make_agent("成都")
    base = agent_facts.format_facts(agent_facts.fetch_facts("成都", "成都有什么"))
    block = agent._facts_block("成都有什么")

    assert base
    assert block == base


def test_facts_block_when_facts_empty_but_evidence_exists(tmp_db):
    """无匹配景点名录但有该城证据时，_facts_block 不崩溃且返回证据来源名（ev or base）。"""
    source_name = "锦城多源证据官方号"
    _import_items([
        _item(
            city="成都", name="人民公园", value="free",
            source_name=source_name, summary="人民公园免费开放",
        ),
    ])
    agent, _ = _make_agent("成都")

    base = agent_facts.format_facts(agent_facts.fetch_facts("成都", "成都有什么"))
    assert base == "", "测试前置：未插入 attractions 时官方名录应为空"

    block = agent._facts_block("成都有什么")
    assert isinstance(block, str)
    assert source_name in block

