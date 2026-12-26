# -*- coding: utf-8 -*-
"""US2 T022 — 隔离 Harness：真值跟踪 + 临时库 + 轨迹产出。

约束来源：
  - specs/004-dialogue-guidance-eval/data-model.md §5/§6/§11
  - specs/004-dialogue-guidance-eval/contracts/guidance-eval-contracts.md C5/C9

设计要点：
  - **TruthTracker** 是评估器内部状态（不进被测系统）：按披露 / 修正 /
    撤回维护 current / ever / forbidden / superseded 四组集合。
  - **临时 SQLite 上下文**：只改 ``app.core.db.DB_PATH``（不碰 config），
    ``init_db()`` 建表并写入确定性北京 / 成都支撑行；进出时 invalidate
    ``cities`` 缓存并还原路径 —— 绝不读写仓库 ``data/wtt.db``。
  - 驱动 ``conversation.chat`` 时**只传**用户话术 + ``user_id=None``，
    外加 ``strategy_mode`` 与注入的假模型；persona / fact_id / 披露规则
    一律不出现在调用参数里（契约 C9）。
  - 产出完整 ``SimulationTrace``（含每轮 ``truth_snapshot``）与六种
    ``terminal_reason`` 判定。
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from app.services.conversation.simulation.personas import PersonaCard
from app.services.conversation.simulation.simulators import (
    HistoryTurn,
    ScriptedPersonaSimulator,
    SimulatedUserTurn,
    SimulatorContext,
)

# ── 常量 ───────────────────────────────────────────────────────────

# data-model §6.1：六种终止原因
TERMINAL_REASONS = (
    "ready_proposed",
    "itinerary_tool_generated",
    "patience_exceeded",
    "max_turns_exceeded",
    "unsupported_city_blocked",
    "conversation_error",
)

# baseline 也要有策略版本号（data-model §11：baseline 可用 baseline.v1）
STRATEGY_VERSIONS = {
    "baseline": "baseline.v1",
    "guided": "guided.v1",
}

DEFAULT_MAX_TURNS = 12

# 临时库里写入的确定性支撑行（城市 / 景点 / 交通 / 人流）
# 每行：名称 / 城市 / 等级 / 区 / 经度 / 纬度
_SEED_ATTRACTIONS = (
    ("故宫博物院", "北京", "5A", "东城区", 116.397, 39.918),
    ("天坛公园", "北京", "5A", "东城区", 116.410, 39.882),
    ("景山公园", "北京", "4A", "西城区", 116.394, 39.925),
    ("颐和园", "北京", "5A", "海淀区", 116.275, 39.999),
    ("大熊猫繁育研究基地", "成都", "5A", "成华区", 104.145, 30.733),
    ("武侯祠", "成都", "5A", "武侯区", 104.046, 30.646),
    ("宽窄巷子", "成都", "4A", "青羊区", 104.057, 30.669),
)


# ── 真值跟踪 ───────────────────────────────────────────────────────


class TruthTracker:
    """模拟用户的真值状态（评估器内部，绝不进被测系统）。

    四组状态（data-model §5）：
      - ``current_fact_by_field``：每字段当前有效 fact_id；
      - ``ever_disclosed_fact_ids``：历史披露过的 fact_id；
      - ``ever_disclosed_values_by_field``：历史披露过的值；
      - ``forbidden_values_by_field``：被撤回 / 否定的值；
      - ``superseded_fact_ids``：被修正替换掉的旧 fact_id。
    """

    def __init__(self, persona: PersonaCard):
        if not isinstance(persona, PersonaCard):
            raise ValueError("TruthTracker 需要 PersonaCard")
        self.persona = persona
        self._facts = {f.fact_id: f for f in persona.facts}
        self.current_fact_by_field: dict = {}
        self.ever_disclosed_fact_ids: set = set()
        self.ever_disclosed_values_by_field: dict = {}
        self.forbidden_values_by_field: dict = {}
        self.superseded_fact_ids: set = set()

    # ── 应用一轮 ──
    def apply(self, turn: SimulatedUserTurn) -> None:
        """把一轮模拟用户输出应用到真值状态。"""
        if turn is None:
            return

        # ① 披露：新事实进入 current / ever
        for disclosure in turn.disclosures:
            self._disclose(disclosure.fact_id)

        # ② 修正：旧 fact 被新 fact 替换（字段相同）
        for correction in turn.corrections:
            self._correct(correction.old_fact_id, correction.new_fact_id)

        # ③ 撤回：值进入禁止集合，当前 truth 移除
        for fact_id in turn.retractions:
            self._retract(fact_id)

    def _disclose(self, fact_id: str) -> None:
        fact = self._facts.get(fact_id)
        if fact is None:
            return
        self.ever_disclosed_fact_ids.add(fact_id)
        self.current_fact_by_field[fact.field] = fact_id
        values = self.ever_disclosed_values_by_field.setdefault(fact.field, [])
        if fact.value not in values:
            values.append(fact.value)

    def _correct(self, old_fact_id: str, new_fact_id: str) -> None:
        old = self._facts.get(old_fact_id)
        new = self._facts.get(new_fact_id)
        if old is None or new is None:
            return
        # 旧事实仍算「历史披露过」，但不再是当前 truth
        self.ever_disclosed_fact_ids.add(old_fact_id)
        self.superseded_fact_ids.add(old_fact_id)
        old_values = self.ever_disclosed_values_by_field.setdefault(old.field, [])
        if old.value not in old_values:
            old_values.append(old.value)
        # 新事实接管当前 truth
        self.current_fact_by_field[new.field] = new_fact_id
        self.ever_disclosed_fact_ids.add(new_fact_id)
        new_values = self.ever_disclosed_values_by_field.setdefault(new.field, [])
        if new.value not in new_values:
            new_values.append(new.value)
        # 旧值被替换 → 归入被取代值（污染判定用）
        superseded = self._superseded_values().setdefault(old.field, [])
        if old.value not in superseded:
            superseded.append(old.value)

    def _retract(self, fact_id: str) -> None:
        fact = self._facts.get(fact_id)
        if fact is None:
            return
        forbidden = self.forbidden_values_by_field.setdefault(fact.field, [])
        if fact.value not in forbidden:
            forbidden.append(fact.value)
        # 当前 truth 移除该字段
        if self.current_fact_by_field.get(fact.field) == fact_id:
            self.current_fact_by_field.pop(fact.field, None)

    # ── 快照 ──
    def _superseded_values(self) -> dict:
        out: dict = {}
        for fact_id in sorted(self.superseded_fact_ids):
            fact = self._facts.get(fact_id)
            if fact is None:
                continue
            values = out.setdefault(fact.field, [])
            if fact.value not in values:
                values.append(fact.value)
        return out

    def snapshot(self) -> dict:
        """当前真值快照（data-model §11 ``TruthSnapshot``）。

        - ``current``：field → 当前 truth 值；
        - ``ever_values``：field → 历史披露值列表；
        - ``forbidden_values``：field → 禁止值列表；
        - ``superseded_values``：field → 被修正替换的旧值列表。
        """
        current = {}
        for field, fact_id in sorted(self.current_fact_by_field.items()):
            fact = self._facts.get(fact_id)
            if fact is None:
                continue
            current[field] = fact.value
        ever_values = {
            field: list(values)
            for field, values in sorted(self.ever_disclosed_values_by_field.items())
        }
        forbidden_values = {
            field: list(values)
            for field, values in sorted(self.forbidden_values_by_field.items())
        }
        superseded_values = {
            field: list(values)
            for field, values in sorted(self._superseded_values().items())
        }
        return {
            "current": current,
            "ever_values": ever_values,
            "forbidden_values": forbidden_values,
            "superseded_values": superseded_values,
        }


def trace_truth_snapshot(tracker: TruthTracker) -> dict:
    """从 TruthTracker 取真值快照（独立函数便于评估器复用）。"""
    if not isinstance(tracker, TruthTracker):
        raise ValueError("trace_truth_snapshot 需要 TruthTracker")
    return tracker.snapshot()


def effective_turn_cap(persona: PersonaCard, max_turns: int) -> int:
    """有效轮数上限 = ``min(persona.patience_turns, max_turns)``。"""
    return max(1, min(int(persona.patience_turns), int(max_turns)))


# ── 临时库 ─────────────────────────────────────────────────────────


def _seed_support_rows(db_path: Path) -> None:
    """写入确定性北京 / 成都支撑行（让城市边界与工具路径可跑）。"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        for i, (name, city, level, district, lon, lat) in enumerate(
            _SEED_ATTRACTIONS, start=1
        ):
            conn.execute(
                "INSERT INTO attractions (id,name,city,level,district,lon,lat,ticket_free) "
                "VALUES (?,?,?,?,?,?,?,1)",
                (i, name, city, level, district, lon, lat))
            conn.execute(
                "INSERT INTO transport (attraction_name,city,district,metro) "
                "VALUES (?,?,?,?)",
                (name, city, district, "地铁1号线" if i % 2 else ""))
            conn.execute(
                "INSERT INTO crowd_index (name,city,saturation,ts) VALUES (?,?,?,?)",
                (name, city, 30.0 + i * 5, "2026-01-01T00:00:00"))
        conn.commit()
    finally:
        conn.close()


def _remove_temp_dir(tmp_dir: str) -> bool:
    """删除临时目录（Windows 上 SQLite 文件可能仍被短暂占用 → 重试）。

    返回是否删除成功；失败时留下目录也不影响正确性（只占一点磁盘）。
    """
    import shutil
    import time

    for attempt in range(5):
        if not os.path.isdir(tmp_dir):
            return True
        try:
            shutil.rmtree(tmp_dir)
            return True
        except OSError:
            time.sleep(0.05 * (attempt + 1))
    shutil.rmtree(tmp_dir, ignore_errors=True)
    return not os.path.isdir(tmp_dir)


@contextmanager
def temporary_simulation_db(db_dir: Optional[Path] = None):
    """临时 SQLite 上下文（绝不触碰仓库 ``data/wtt.db``）。

    - 只改 ``app.core.db.DB_PATH``（模块全局），不改 config；
    - ``init_db()`` 建表 + 写入确定性北京 / 成都支撑行；
    - 进出时 invalidate ``cities`` 缓存并还原 DB_PATH；
    - 退出时清理匿名会话（匿名会话只在内存，不落库）与临时目录。

    ``db_dir`` 为 None 时自建临时目录并在退出时删除；显式给出时不删除
    （便于调用方事后查库）。
    """
    import tempfile

    import app.core.db as db_module
    from app.services import cities as cities_svc
    from app.services import conversation as convo

    original_db_path = db_module.DB_PATH
    owns_dir = db_dir is None
    if owns_dir:
        tmp_dir = tempfile.mkdtemp(prefix="guidance-sim-")
    else:
        tmp_dir = str(db_dir)
    db_path = Path(tmp_dir) / "simulation.db"

    db_module.DB_PATH = db_path
    try:
        db_module.init_db()
        _seed_support_rows(db_path)
        cities_svc.invalidate()
        yield db_path
    finally:
        # 还原路径 + 清缓存 + 清匿名会话 + 删临时目录
        db_module.DB_PATH = original_db_path
        cities_svc.invalidate()
        try:
            convo._ANON_SESSIONS.clear()
        except Exception:      # pragma: no cover - 兜底，不掩盖真实错误
            pass
        if owns_dir:
            _remove_temp_dir(tmp_dir)


# ── 终止判定 ───────────────────────────────────────────────────────


def _reply_proposes_itinerary(reply: str) -> bool:
    """助手回复是否**明确提议**看行程 / 生成行程（data-model §6.1）。

    ⚠️ 不能只看「行程」二字 —— 闲聊式提到行程不算提议；
    要求同时命中「行程类对象」与「提议语气」。
    """
    if not reply:
        return False
    subject_markers = ("行程", "路线", "排一条", "给你排")
    propose_markers = ("要不要", "要不", "看看", "看下", "看一眼", "生成",
                       "排一条", "给你排", "安排好", "现在就")
    if not any(m in reply for m in subject_markers):
        return False
    return any(m in reply for m in propose_markers)


def _is_unsupported_city_blocked(reply: str, tool_calls: list) -> bool:
    """是否命中既有「不支持城市」硬拦截话术。

    编排层的数据边界拦截话术固定含「还查不了」（见 orchestrator.chat 的
    blocked 分支）；只有这句话出现才算触发了城市硬拦截。
    """
    if not reply:
        return False
    return "还查不了" in reply


def _public_profile(profile: dict) -> dict:
    """公开画像快照（剔除 ``_`` 前缀内部字段）。"""
    return {k: v for k, v in (profile or {}).items() if not str(k).startswith("_")}


def _compute_run_fingerprint(trace: dict, benchmark_id: str = "") -> str:
    """运行指纹：canonical JSON 的 sha256（data-model §11）。"""
    payload = {
        "benchmark_id": benchmark_id,
        "persona_id": trace.get("persona_id"),
        "style": trace.get("style"),
        "strategy_mode": trace.get("strategy_mode"),
        "strategy_version": trace.get("strategy_version"),
        "turns": [
            {
                "turn": t.get("turn"),
                "user_message": t.get("user_message"),
                "assistant_reply": t.get("assistant_reply"),
                "tool_calls": t.get("tool_calls"),
                "system_profile": t.get("system_profile"),
                "guidance_decision": t.get("guidance_decision"),
                "disclosed_fact_ids": t.get("disclosed_fact_ids"),
                "truth_snapshot": t.get("truth_snapshot"),
            }
            for t in trace.get("turns") or []
        ],
        "terminal_reason": trace.get("terminal_reason"),
        "ready_turn": trace.get("ready_turn"),
        "effective_turn_cap": trace.get("effective_turn_cap"),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _binding_constraint(persona: PersonaCard, max_turns: int) -> str:
    """有效上限由谁决定：``patience``（persona 耐心）还是 ``max_turns``。

    相等时按 ``patience`` 判定 —— persona 的耐心是更具体的原因。
    """
    return "patience" if int(persona.patience_turns) <= int(max_turns) else "max_turns"


def _terminal_for_cap(persona: PersonaCard, max_turns: int) -> str:
    """达到有效轮数上限时的终止原因。"""
    if _binding_constraint(persona, max_turns) == "patience":
        return "patience_exceeded"
    return "max_turns_exceeded"


def _run_in_temporary_db(
    persona: PersonaCard,
    strategy_mode: str,
    target_llm,
    simulator,
    max_turns: int,
    benchmark_id: str = "",
) -> dict:
    """在临时库里跑一次模拟对话（内部实现）。"""
    from app.services import conversation as convo

    tracker = TruthTracker(persona)
    cap = effective_turn_cap(persona, max_turns)

    trace: dict = {
        "persona_id": persona.persona_id,
        "style": persona.style,
        "strategy_mode": strategy_mode,
        "strategy_version": STRATEGY_VERSIONS[strategy_mode],
        "run_fingerprint": "",
        "turns": [],
        "ready_turn": None,
        "terminal_reason": None,
        "effective_turn_cap": cap,
        "needs_manual_review": False,
        "consistency_warnings": [],
    }

    warnings: list = []
    history: list = []
    session_id = None
    turn_no = 0

    for _ in range(max_turns):
        if turn_no >= cap:
            trace["terminal_reason"] = _terminal_for_cap(persona, max_turns)
            break

        ctx = SimulatorContext(persona=persona, history=tuple(history))
        try:
            sim_turn = simulator.next_turn(ctx)
        except Exception as exc:
            warnings.append(f"模拟器异常: {type(exc).__name__}: {exc}")
            trace["terminal_reason"] = "conversation_error"
            trace["needs_manual_review"] = True
            break
        if sim_turn is None:
            # 模拟用户没有更多话可说 → 视为放弃（与耐心上限同一语义）
            trace["terminal_reason"] = "patience_exceeded"
            break

        turn_no += 1
        try:
            # ⚠️ 只传用户话术：persona / fact_id / 披露规则一律不进参数（C9）
            conv = convo.chat(
                session_id,
                sim_turn.message,
                llm=target_llm,
                user_id=None,
                strategy_mode=strategy_mode,
            )
        except Exception as exc:
            warnings.append(f"对话异常: {type(exc).__name__}: {exc}")
            trace["terminal_reason"] = "conversation_error"
            trace["needs_manual_review"] = True
            break

        session_id = conv.session_id
        reply = ""
        for message in reversed(conv.messages):
            if message.get("role") == "assistant":
                reply = message.get("content") or ""
                break

        tracker.apply(sim_turn)
        if sim_turn.consistency_warnings:
            warnings.extend(sim_turn.consistency_warnings)
            trace["needs_manual_review"] = True

        trace_turn = {
            "turn": turn_no,
            "user_message": sim_turn.message,
            "assistant_reply": reply,
            "tool_calls": list(conv.tool_calls or []),
            "system_profile": _public_profile(conv.profile),
            "guidance_decision": conv.guidance,
            "disclosed_fact_ids": list(sim_turn.revealed_fact_ids),
            "truth_snapshot": trace_truth_snapshot(tracker),
        }
        trace["turns"].append(trace_turn)
        history.append(HistoryTurn(user_message=sim_turn.message,
                                   assistant_reply=reply))

        if conv.ready and trace["ready_turn"] is None:
            trace["ready_turn"] = turn_no

        # ── 终止判定（按优先级）──
        tool_names = {tc.get("name") for tc in trace_turn["tool_calls"]
                      if isinstance(tc, dict)}
        if "generate_itinerary" in tool_names:
            trace["terminal_reason"] = "itinerary_tool_generated"
            break
        if _is_unsupported_city_blocked(reply, trace_turn["tool_calls"]):
            trace["terminal_reason"] = "unsupported_city_blocked"
            break
        if conv.ready and _reply_proposes_itinerary(reply):
            trace["terminal_reason"] = "ready_proposed"
            break
    else:
        # for 循环正常跑完（未 break）→ 达到全局上限
        trace["terminal_reason"] = _terminal_for_cap(persona, max_turns)

    if trace["terminal_reason"] is None:
        trace["terminal_reason"] = _terminal_for_cap(persona, max_turns)

    if trace["terminal_reason"] == "conversation_error":
        trace["needs_manual_review"] = True

    trace["consistency_warnings"] = warnings
    trace["run_fingerprint"] = _compute_run_fingerprint(trace, benchmark_id)
    return trace


def run_simulation(
    persona: PersonaCard,
    strategy_mode: str = "guided",
    target_llm=None,
    simulator=None,
    max_turns: int = DEFAULT_MAX_TURNS,
    benchmark_id: str = "g1-personas",
) -> dict:
    """跑一次模拟对话，产出完整 ``SimulationTrace``。

    - ``target_llm``：被测系统的假模型（必须注入；零真实网络）；
    - ``simulator``：模拟用户（默认脚本模拟器）；
    - 全程在**临时库**里跑：只把 ``SimulatedUserTurn.message`` 传给
      ``conversation.chat``，并以 ``user_id=None`` 保证匿名（匿名会话只存
      内存）；退出时还原 DB_PATH、清城市缓存、清匿名会话。
    """
    if not isinstance(persona, PersonaCard):
        raise ValueError("run_simulation 需要 PersonaCard")
    if target_llm is None:
        raise ValueError("run_simulation 必须注入 target_llm（不允许真实模型）")
    if strategy_mode not in STRATEGY_VERSIONS:
        raise ValueError(
            f"未知策略模式: {strategy_mode!r}（只接受 baseline / guided）"
        )

    simulator = simulator or ScriptedPersonaSimulator(persona)
    with temporary_simulation_db():
        return _run_in_temporary_db(
            persona=persona,
            strategy_mode=strategy_mode,
            target_llm=target_llm,
            simulator=simulator,
            max_turns=max_turns,
            benchmark_id=benchmark_id,
        )


__all__ = [
    "DEFAULT_MAX_TURNS",
    "STRATEGY_VERSIONS",
    "TERMINAL_REASONS",
    "TruthTracker",
    "effective_turn_cap",
    "run_simulation",
    "temporary_simulation_db",
    "trace_truth_snapshot",
]
