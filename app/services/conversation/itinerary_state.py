#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话内行程表持久对象（013 US1 / T009）。

按 specs/013-two-repo-integration/data-model.md「行程表」与
contracts/integration-contracts.md §1.1/§1.2 维护会话级状态：
  - session_id / city / stops / time_basis / assumptions / weather_backup
  - user_overrides 时间戳优先级与模型覆盖性提议请示规则
  - 每轮响应必须带 action_result（执行 / 待确认 / 明确未执行及原因），
    绝不允许「仅文本承诺、无动作与说明」

匿名会话仅内存（persist=False），登录用户会话可随 sessions.itinerary 持久化；
本模块不直接读写数据库，也不调用真实模型或外部服务。
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

TIME_BASIS_REFERENCE = "参考值"
PRECISE_ROUTE_BASIS = "精准路线"
INDOOR_OUTDOOR_VALUES = ("indoor", "outdoor", "unknown")

STATE_UNGENERATED = "未生成"
STATE_GENERATED = "已生成"
STATE_USER_MODIFIED = "用户手动修改"
STATE_PENDING_CONFIRMATION = "模型提议待请示"
STATE_REGENERATED = "重新生成"
STATES = (
    STATE_UNGENERATED, STATE_GENERATED, STATE_USER_MODIFIED,
    STATE_PENDING_CONFIRMATION, STATE_REGENERATED,
)

MODE_NON_TASK = "non_task"
MODE_TASK = "task"
MODES = (MODE_NON_TASK, MODE_TASK)
EXPLICIT_TASK_CONFIDENCE_THRESHOLD = 0.6

ACTION_EXECUTED = "executed"
ACTION_PENDING_CONFIRMATION = "pending_confirmation"
ACTION_NOT_EXECUTED = "not_executed"
ACTION_RESULTS = (ACTION_EXECUTED, ACTION_PENDING_CONFIRMATION, ACTION_NOT_EXECUTED)

_EXPLICIT_NON_TASK_MARKERS = (
    "只想聊聊", "纯聊天", "随便聊聊", "聊聊天", "不想出门",
    "不出门", "不安排", "不出行", "今天不玩", "不打算去",
)
_EXPLICIT_TASK_PATTERNS = (
    r"生成.{0,4}行程", r"排\s*[个下]?\s*行程", r"排\s*[个一]?\s*[0-9一二三四五六七八九十两]+\s*(天|日|小时)",
    r"重新生成", r"再来一版", r"换一批", r"安排行程", r"规划行程",
    r"推荐", r"调整顺序", r"改一下顺序", r"出行方案",
)
_PROMISE_PATTERNS = (
    r"我来.{0,8}(生成|排|安排|调整|改|换)",
    r"(帮你|给你|为你).{0,8}(生成|排|安排|调整|改|换)",
    r"(马上|这就|稍后|立刻|接下来).{0,8}(生成|排|安排|调整|改|换)",
    r"会(帮你|给你|为你)?.{0,6}(生成|排|安排|调整|改|换)",
    r"(生成|安排|调整)(一?份|一?条|一下)?行程吧",
)
_SENSITIVE_PATTERNS = (
    r"\b1[3-9]\d{9}\b",                       # 手机号
    r"\b\d{17}[\dXx]\b",                      # 身份证号
    r"\b\d{4}[- ]?\d{2}[- ]?\d{2}\b",         # 出生日期型数字
)


class ItineraryStateError(ValueError):
    """行程表契约或校验违规。"""


def has_promise(text: str) -> bool:
    """识别模型口头承诺生成/调整行程的话术（不依赖模型自觉）。"""
    if not isinstance(text, str) or not text.strip():
        return False
    return any(re.search(p, text) for p in _PROMISE_PATTERNS)


def assert_no_bare_text_promise(reply: str, action_result: str | None,
                                reason: str = "") -> None:
    """契约 §1.2 硬约束：承诺类响应必须带有效 action_result；未执行必须给原因。"""
    if action_result not in ACTION_RESULTS:
        raise ItineraryStateError(
            "响应缺少有效 action_result（执行 / 待确认 / 未执行及原因），存在仅文本承诺风险"
        )
    if action_result == ACTION_NOT_EXECUTED and not str(reason or "").strip():
        raise ItineraryStateError("未执行行程动作时必须明确回报「未执行及原因」")
    if has_promise(reply) and action_result == ACTION_NOT_EXECUTED:
        # 允许口头承诺后被服务端拦截，但必须附可读原因（上一行已校验）
        return


def _timestamp(value: str | datetime | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    if not isinstance(value, str) or not value.strip():
        raise ItineraryStateError("时间戳必须为非空 ISO 字符串或 datetime")
    return value.strip()


def _validate_session_id(session_id: Any, user_id: Any) -> bool:
    if not isinstance(session_id, str) or not session_id.strip():
        raise ItineraryStateError("session_id 必填，用于归属会话内行程表")
    if user_id is None or user_id == "":
        return False  # 匿名会话：仅内存，不静默写入 sessions.itinerary
    if not isinstance(user_id, str) or not user_id.strip():
        raise ItineraryStateError("user_id 非法：登录用户归属必须为非空字符串")
    return True


def validate_time_basis(time_basis: Any, precise_route: Any = None) -> dict | None:
    """用时口径仅允许「参考值」；精准路线须显式来源与标识，不冒充参考值。"""
    if time_basis != TIME_BASIS_REFERENCE:
        raise ItineraryStateError(f"用时口径仅允许「{TIME_BASIS_REFERENCE}」，不得伪装实时路线")
    if precise_route is None:
        return None
    if not isinstance(precise_route, dict):
        raise ItineraryStateError("精准路线信息必须为 dict")
    source = str(precise_route.get("source") or "").strip()
    route_id = str(precise_route.get("route_id") or "").strip()
    if not source:
        raise ItineraryStateError("精准路线接入须显式标记来源 source")
    if not route_id:
        raise ItineraryStateError("精准路线接入须显式标记标识 route_id")
    if precise_route.get("time_basis") == TIME_BASIS_REFERENCE:
        raise ItineraryStateError("精准路线不得冒充「参考值」用时口径")
    route = copy.deepcopy(precise_route)
    route["time_basis"] = str(route.get("time_basis") or PRECISE_ROUTE_BASIS)
    return route


def validate_stops(stops: Any, city: Any, *,
                   expected_city: str | None = None) -> tuple[list[dict], str]:
    """校验站点名称/城市唯一、城市一致、顺序连续正整数、预计用时与室内外属性。"""
    if not isinstance(stops, list) or not stops:
        raise ItineraryStateError("stops 必须为非空有序站点列表")
    normalized: list[dict] = []
    order_values = []
    seen: set[tuple[str, str]] = set()
    for index, raw in enumerate(stops, start=1):
        if not isinstance(raw, dict):
            raise ItineraryStateError(f"第 {index} 个站点必须为 dict")
        name = str(raw.get("name") or "").strip()
        stop_city = str(raw.get("city") or "").strip()
        if not name or not stop_city:
            raise ItineraryStateError("站点名称与城市均为必填，(name, city) 组合标识")
        if city is not None and str(city).strip() != stop_city:
            raise ItineraryStateError(f"站点「{name}」城市与行程表城市不一致，防止跨城串数据")
        if expected_city is not None and expected_city != stop_city:
            raise ItineraryStateError(f"站点「{name}」城市与行程表城市「{expected_city}」不一致")
        key = (name, stop_city)
        if key in seen:
            raise ItineraryStateError(f"站点 ({name}, {stop_city}) 重复")
        seen.add(key)
        order = raw.get("order")
        if type(order) is not int or order <= 0:
            raise ItineraryStateError("stops 顺序必须为连续正整数")
        order_values.append(order)
        duration = raw.get("duration_min")
        if type(duration) not in (int, float) or duration <= 0:
            raise ItineraryStateError("站点预计用时 duration_min 必须为正数（参考值）")
        io = raw.get("indoor_outdoor", "unknown")
        if io not in INDOOR_OUTDOOR_VALUES:
            raise ItineraryStateError(f"indoor_outdoor 仅允许 {INDOOR_OUTDOOR_VALUES}")
        normalized.append({
            "name": name, "city": stop_city, "order": index,
            "duration_min": duration, "indoor_outdoor": io,
        })
    if sorted(order_values) != list(range(1, len(stops) + 1)):
        raise ItineraryStateError("stops 顺序必须为从 1 开始的连续正整数，不得缺号或重复")
    resolved_city = str(city).strip() if city is not None else normalized[0]["city"]
    return normalized, resolved_city


def _default_assumptions() -> list[dict]:
    return [
        {"text": "未提供完整时长与预算，按已有信息给出一份可看的参考行程",
         "confirmed": False, "editable": True},
        {"text": "各站用时与顺序均为静态参考值，非实时导航结果",
         "confirmed": False, "editable": True},
    ]


@dataclass(frozen=True)
class TurnResult:
    """契约 §1.2 每轮响应：mode / action_result / needs_confirmation。"""

    mode: str
    reply: str
    action_result: str
    needs_confirmation: bool = False
    reason: str = ""
    confirmation_prompt: str = ""
    itinerary: dict = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "reply": self.reply,
            "action_result": self.action_result,
            "needs_confirmation": self.needs_confirmation,
            "reason": self.reason,
            "confirmation_prompt": self.confirmation_prompt,
            "itinerary": copy.deepcopy(self.itinerary),
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)


class ItineraryState:
    """对话期间的行程表持久对象（代码负责约束，模型只提供候选与叙述）。"""

    def __init__(self, session_id: str, *, user_id: str | None = None,
                 city: str | None = None, mode: str = MODE_NON_TASK):
        self.persist = _validate_session_id(session_id, user_id)
        self.session_id = session_id
        self.owner_user_id = user_id if self.persist else None
        self.anonymous = not self.persist
        self.city: str | None = str(city).strip() if city else None
        self.mode = mode
        self.state = STATE_UNGENERATED
        self.stops: list[dict] = []
        self.time_basis = TIME_BASIS_REFERENCE
        self.precise_route: dict | None = None
        self.user_overrides: list[dict] = []
        self.assumptions: list[dict] = []
        self.weather_backup: dict | None = None
        self.pending_proposal: dict | None = None
        self.implicit_preferences: list[dict] = []

    # ── 校验与读取 ────────────────────────────────────────────────────

    def _check_city(self, city: str | None) -> str | None:
        if city is not None:
            c = str(city).strip()
            if self.city is not None and self.city != c:
                raise ItineraryStateError(
                    f"目标城市「{c}」与当前行程表城市「{self.city}」不一致"
                )
            return c
        return self.city

    def _validate(self, stops: list[dict], *, city: str | None,
                  time_basis: str = TIME_BASIS_REFERENCE,
                  precise_route: dict | None = None) -> tuple[list[dict], str]:
        route = validate_time_basis(time_basis, precise_route)
        normalized, resolved_city = validate_stops(
            stops, self._check_city(city), expected_city=self.city
        )
        return normalized, resolved_city

    def resolve_strong_intent(self) -> dict | None:
        """同级用户手动强意图以时间戳更近者为准（同时间戳以记录顺序后者为准）。"""
        if not self.user_overrides:
            return None
        return max(
            enumerate(self.user_overrides),
            key=lambda pair: (pair[1]["timestamp"], pair[0]),
        )[1]

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "city": self.city,
            "stops": copy.deepcopy(self.stops),
            "time_basis": self.time_basis,
            "precise_route": copy.deepcopy(self.precise_route),
            "user_overrides": copy.deepcopy(self.user_overrides),
            "assumptions": copy.deepcopy(self.assumptions),
            "weather_backup": copy.deepcopy(self.weather_backup),
            "state": self.state,
            "mode": self.mode,
            "pending_proposal": copy.deepcopy(self.pending_proposal),
            "implicit_preferences": copy.deepcopy(self.implicit_preferences),
            "owner_user_id": self.owner_user_id,
            "anonymous": self.anonymous,
            "persist": self.persist,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ItineraryState":
        """从会话持久化结构恢复（登录用户 sessions.itinerary 使用）。"""
        if not isinstance(data, dict):
            raise ItineraryStateError("行程表快照必须为 dict")
        obj = cls(data.get("session_id", ""), user_id=data.get("owner_user_id"),
                  city=data.get("city"), mode=data.get("mode", MODE_NON_TASK))
        obj.state = data.get("state", STATE_UNGENERATED)
        if obj.state not in STATES:
            raise ItineraryStateError(f"未知行程表状态: {obj.state!r}")
        obj.time_basis = data.get("time_basis", TIME_BASIS_REFERENCE)
        obj.precise_route = copy.deepcopy(data.get("precise_route"))
        if data.get("stops"):
            validated, _ = obj._validate(
                data["stops"], city=obj.city,
                time_basis=obj.time_basis, precise_route=obj.precise_route,
            )
            obj.stops = validated
        obj.user_overrides = copy.deepcopy(data.get("user_overrides") or [])
        obj.assumptions = copy.deepcopy(data.get("assumptions") or [])
        obj.weather_backup = copy.deepcopy(data.get("weather_backup"))
        obj.pending_proposal = copy.deepcopy(data.get("pending_proposal"))
        obj.implicit_preferences = copy.deepcopy(data.get("implicit_preferences") or [])
        return obj

    def _result(self, *, mode: str | None, reply: str = "",
                action_result: str, needs_confirmation: bool = False,
                reason: str = "", confirmation_prompt: str = "") -> TurnResult:
        result = TurnResult(
            mode=mode or self.mode, reply=reply, action_result=action_result,
            needs_confirmation=needs_confirmation, reason=reason,
            confirmation_prompt=confirmation_prompt, itinerary=self.to_dict(),
        )
        assert_no_bare_text_promise(result.reply, result.action_result, result.reason)
        return result

    # ── 假设与偏好 ────────────────────────────────────────────────────

    def set_assumptions(self, texts: list[str], *, confirmed: bool = False) -> None:
        """假设可展示、可修改，不得伪装成已确认事实。"""
        if confirmed:
            raise ItineraryStateError("信息不足所依据的假设不得标记为已确认事实")
        if isinstance(texts, str):
            texts = [texts]
        self.assumptions = [
            {"text": str(t).strip(), "confirmed": False, "editable": True}
            for t in (texts or []) if str(t).strip()
        ]

    def record_implicit_preference(self, text: str, *, timestamp: str | None = None) -> dict:
        """非任务式聊天中隐式记录偏好，不插入追问、不要求逐项审批。"""
        if any(re.search(p, text or "") for p in _SENSITIVE_PATTERNS):
            return {"text": "", "timestamp": _timestamp(timestamp),
                    "source": "implicit_chat", "approval_required": False, "blocked": True}
        pref = {
            "text": str(text or "").strip(),
            "timestamp": _timestamp(timestamp),
            "source": "implicit_chat",
            "approval_required": False,
        }
        if pref["text"]:
            self.implicit_preferences.append(pref)
        return pref

    def detect_mode(self, user_text: str, *, model_mode: str | None = None,
                    model_confidence: float | None = None) -> str:
        """用户显式指令高于模型判断；置信不足兜底非任务式。"""
        text = str(user_text or "")
        if any(m in text for m in _EXPLICIT_NON_TASK_MARKERS):
            self.mode = MODE_NON_TASK
            return MODE_NON_TASK
        if any(re.search(p, text) for p in _EXPLICIT_TASK_PATTERNS):
            self.mode = MODE_TASK
            return MODE_TASK
        if (model_mode in MODES
                and isinstance(model_confidence, (int, float))
                and model_confidence >= EXPLICIT_TASK_CONFIDENCE_THRESHOLD):
            self.mode = model_mode
            return MODE_TASK if model_mode == MODE_TASK else MODE_NON_TASK
        self.mode = MODE_NON_TASK
        return MODE_NON_TASK

    # ── 行程表状态转换 ────────────────────────────────────────────────

    def generate(self, stops: list[dict], *, city: str | None = None,
                 assumptions: list[str] | None = None,
                 time_basis: str = TIME_BASIS_REFERENCE,
                 precise_route: dict | None = None,
                 timestamp: str | None = None,
                 honor_latest_manual: bool = True,
                 mode: str | None = None, reply: str = "",
                 reason: str = "") -> TurnResult:
        """首次生成或按最新手动强意图重新生成（不要求逐项确认覆盖）。"""
        ts = _timestamp(timestamp)
        latest = self.resolve_strong_intent() if honor_latest_manual else None
        chosen = copy.deepcopy(latest["after"]) if latest else stops
        normalized, resolved_city = self._validate(
            chosen, city=city, time_basis=time_basis, precise_route=precise_route
        )
        before = copy.deepcopy(self.stops)
        self.city = resolved_city
        self.stops = normalized
        self.time_basis = TIME_BASIS_REFERENCE
        self.precise_route = precise_route
        self.set_assumptions(assumptions if assumptions is not None else _default_assumptions())
        self.pending_proposal = None
        self.state = STATE_REGENERATED if before else STATE_GENERATED
        if before or self.user_overrides:
            self.user_overrides.append({
                "target": "itinerary", "before": before, "after": copy.deepcopy(normalized),
                "timestamp": ts, "kind": "regenerate",
            })
        return self._result(
            mode=mode, reply=reply, action_result=ACTION_EXECUTED,
            reason=reason or ("按用户最新手动指令重新生成" if latest else ""),
        )

    def apply_manual_override(self, target: str, before: Any, after: list[dict], *,
                              timestamp: str | None = None,
                              kind: str = "manual") -> TurnResult:
        """用户手动拖序/换站/改时长：强意图、记时间戳、清除待请示提议。"""
        ts = _timestamp(timestamp)
        normalized, resolved_city = self._validate(after, city=self.city)
        self.city = resolved_city
        self.stops = normalized
        self.state = STATE_USER_MODIFIED
        self.pending_proposal = None
        self.user_overrides.append({
            "target": target,
            "before": copy.deepcopy(before),
            "after": copy.deepcopy(normalized),
            "timestamp": ts,
            "kind": kind,
        })
        return self._result(
            mode=None, action_result=ACTION_EXECUTED,
            reason="已按用户手动操作更新行程表",
        )

    def propose_model_change(self, stops: list[dict], *, reason: str = "",
                             timestamp: str | None = None,
                             mode: str | None = None,
                             reply: str = "") -> TurnResult:
        """模型覆盖性提议：面对任何 user_overrides 必须进入「待用户确认」，不自动覆盖。"""
        ts = _timestamp(timestamp)
        normalized, resolved_city = self._validate(stops, city=self.city)
        if self.user_overrides:
            self.pending_proposal = {
                "stops": normalized, "city": resolved_city, "reason": reason,
                "created_at": ts,
                "because": "行程表已有用户手动修改标记，模型提议须先请示",
            }
            self.state = STATE_PENDING_CONFIRMATION
            prompt = (
                f"行程表在 {self.resolve_strong_intent()['timestamp']} 有你的手动调整，"
                f"模型提议{reason or '修改顺序或站点'}，是否按新提议替换？"
            )
            return self._result(
                mode=mode, reply=reply, action_result=ACTION_PENDING_CONFIRMATION,
                needs_confirmation=True,
                reason=self.pending_proposal["because"],
                confirmation_prompt=prompt,
            )
        self.stops = normalized
        self.city = resolved_city
        return self._result(
            mode=mode, reply=reply, action_result=ACTION_EXECUTED,
            reason="无用户手动修改标记，模型提议已执行",
        )

    def confirm_proposal(self, *, timestamp: str | None = None) -> TurnResult:
        """用户确认模型提议 → 以确认时间戳记为用户强意图并替换主行程。"""
        if self.pending_proposal is None:
            return self._result(
                mode=None, action_result=ACTION_NOT_EXECUTED,
                reason="当前没有待确认的模型提议",
            )
        pending = self.pending_proposal
        self.pending_proposal = None
        return self.apply_manual_override(
            target="model_proposal", before=self.stops, after=pending["stops"],
            timestamp=timestamp, kind="confirmation",
        )

    def reject_proposal(self) -> TurnResult:
        """用户拒绝模型提议 → 明确回报未执行及原因，主行程不变。"""
        self.pending_proposal = None
        self.state = STATE_USER_MODIFIED if self.user_overrides else STATE_GENERATED
        return self._result(
            mode=None, action_result=ACTION_NOT_EXECUTED,
            reason="用户未确认模型覆盖性提议，主行程保持不变",
        )

    # ── 雨天备选 ──────────────────────────────────────────────────────

    def set_weather_backup(self, preview_stops: list[dict], *,
                           reason: str = "", adopted: bool = False,
                           timestamp: str | None = None) -> TurnResult:
        """雨天备选预览与采纳状态：不采纳则主行程不变。"""
        normalized, resolved_city = self._validate(preview_stops, city=self.city)
        self.weather_backup = {
            "preview_stops": normalized,
            "city": resolved_city,
            "reason": reason,
            "adopted": False,
            "created_at": _timestamp(timestamp),
        }
        if adopted:
            return self.adopt_weather_backup(timestamp=timestamp)
        return self._result(
            mode=None, action_result=ACTION_NOT_EXECUTED,
            reason="雨天备选仅预览，用户采纳后才替换主行程",
        )

    def adopt_weather_backup(self, *, timestamp: str | None = None) -> TurnResult:
        """用户采纳雨天备选 → 替换主行程并记手动强意图时间戳。"""
        if not self.weather_backup:
            return self._result(
                mode=None, action_result=ACTION_NOT_EXECUTED,
                reason="当前没有可采纳的雨天备选预览",
            )
        before = copy.deepcopy(self.stops)
        res = self.apply_manual_override(
            target="weather_backup", before=before,
            after=self.weather_backup["preview_stops"],
            timestamp=timestamp, kind="weather_adopt",
        )
        self.weather_backup["adopted"] = True
        return res

    # ── 每轮编排接缝 ──────────────────────────────────────────────────

    def deterministic_action(self, user_text: str, reply: str = "") -> dict | None:
        """模型只承诺而无动作指令时，服务端按用户明确指令确定性兜底动作。"""
        text = str(user_text or "")
        city_match = re.search(r"(北京|成都|上海|西安|拉萨|杭州|广州|深圳|南京|重庆)", text)
        city = city_match.group(1) if city_match else None
        if re.search(r"重新生成|生成.{0,4}行程|排\s*[个下]?\s*行程|再来一版|换一批|安排行程", text):
            return {"name": "generate_itinerary", "args": {"city": city} if city else {}}
        if self.stops and re.search(r"调整|顺序|换|改|重排", text):
            return {"name": "propose_modify_itinerary", "args": {"action": "reorder"}}
        if has_promise(reply):
            return {"name": "generate_itinerary", "args": {"city": city} if city else {}}
        return None

    def handle_turn(self, *, user_text: str, mode: str, reply: str,
                    model_action: dict | None = None,
                    candidate_stops: list[dict] | None = None,
                    city: str | None = None,
                    assumptions: list[str] | None = None,
                    timestamp: str | None = None) -> TurnResult:
        """执行一轮响应契约：非任务式仅隐式记录；任务式保证执行/请示/未执行说明。"""
        self.mode = mode
        if mode not in MODES:
            raise ItineraryStateError(f"未知对话模式: {mode!r}")
        if mode == MODE_NON_TASK:
            self.record_implicit_preference(user_text, timestamp=timestamp)
            return self._result(
                mode=MODE_NON_TASK, reply=reply, action_result=ACTION_NOT_EXECUTED,
                reason="非任务式聊天模式，不执行行程动作也不追问",
            )

        action = model_action
        if action is None and has_promise(reply):
            action = self.deterministic_action(user_text, reply)
        if not isinstance(action, dict) or not action.get("name"):
            return self._result(
                mode=MODE_TASK, reply=reply, action_result=ACTION_NOT_EXECUTED,
                reason="模型未给出可执行动作且用户未明确要求生成或调整行程",
            )

        name = action["name"]
        args = action.get("args") or {}
        target_city = city or args.get("city")
        stops = candidate_stops or args.get("stops")
        if name == "generate_itinerary":
            if not stops:
                return self._result(
                    mode=MODE_TASK, reply=reply, action_result=ACTION_NOT_EXECUTED,
                    reason=f"缺少{target_city or '目的地'}可用站点参考资料，无法生成行程",
                )
            return self.generate(
                stops, city=target_city, assumptions=assumptions,
                timestamp=timestamp, mode=MODE_TASK, reply=reply,
            )
        if name == "propose_modify_itinerary":
            if not stops:
                return self._result(
                    mode=MODE_TASK, reply=reply, action_result=ACTION_NOT_EXECUTED,
                    reason="缺少可执行的站点变更内容，未修改行程表",
                )
            return self.propose_model_change(
                stops, reason=str(args.get("reason") or "模型建议调整行程"),
                timestamp=timestamp, mode=MODE_TASK, reply=reply,
            )
        return self._result(
            mode=MODE_TASK, reply=reply, action_result=ACTION_NOT_EXECUTED,
            reason=f"未支持的行程动作: {name}",
        )
