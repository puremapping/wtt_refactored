#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 对话路由：多轮对话入口 + 会话取回（含限流）"""
import asyncio
import os

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

import app.core.config as config
from app.core.ratelimit import SlidingWindowLimiter
from app.routers.deps import current_user_optional
from app.services import agents as agent_svc
from app.services import analytics as ana
from app.services import conversation as convo_svc
from app.services import itinerary_flow as flow
from app.services import long_term_memory as memory_svc
from app.services.conversation.routing import should_delegate
from app.services.conversation.corrections import latest_user_override, save_itinerary_seam
from app.services.agent_runtime import CONSENT_STORE

router = APIRouter(tags=["chat"])

# 限流器（BUG-7）：匿名严、登录宽；阈值可从 .env 调整
_anon_limiter = SlidingWindowLimiter(
    int(os.environ.get("RATE_LIMIT_ANON_PER_MIN", "20")), 60)
_user_limiter = SlidingWindowLimiter(
    int(os.environ.get("RATE_LIMIT_USER_PER_MIN", "60")), 60)

# 对话后自动提取的独立限流（不消耗对话/记忆业务配额）
_auto_extract_limiter = SlidingWindowLimiter(
    int(getattr(config, "MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN", 10)), 60)


def reset_memory_auto_extract_limiter():
    """按当前 config 阈值重置自动提取限流器并清空计数（供测试）。"""
    _auto_extract_limiter.max_events = int(
        getattr(config, "MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN", 10)
    )
    _auto_extract_limiter._hits.clear()


@router.post("/api/chat")
async def chat(request: Request, user=Depends(current_user_optional)):
    """多轮对话入口

    用户说一句 → 返回 AI 回复 + 更新后的画像 + 可能的工具调用。
    AI 可以请求生成行程或提议修改，真正的执行由服务端做。

    ⚠️ 匿名（未登录）会话不落库，刷新即丢。
    ⚠️ 限流（BUG-7）：每次对话真实消耗 GLM 费用，超配额返回 429。
       阈值可用 .env 的 RATE_LIMIT_ANON_PER_MIN / RATE_LIMIT_USER_PER_MIN 调整。
    """
    # 限流（先于任何 LLM 调用）
    limiter = _user_limiter if user else _anon_limiter
    limit_key = user["id"] if user else (
        request.client.host if request.client else "unknown")
    if not limiter.allow(limit_key):
        return JSONResponse({"error": "请求太频繁，请稍后再试"}, status_code=429)

    body = await request.json()
    text = (body.get("text") or "").strip()
    sid = body.get("session_id") or None
    if not text:
        return JSONResponse({"error": "说点什么吧"}, status_code=400)

    uid = user["id"] if user else None

    # 取当前行程（让 AI 看得见右侧）
    # chat 内部会从对应存储（DB / 内存）载入 conv，但也需要单独传给 LLM
    current_itinerary = flow.load_itinerary(sid, uid) if sid else None

    # 授权决定只绑定服务端曾呈现的机构，客户端不能注入机构地址/身份。
    consent_result = None
    pending_conv = convo_svc.load_session(sid, uid) if sid else None
    if "trust_decision" in body:
        pending_region = (pending_conv.profile.get("_consent_region")
                          if pending_conv else None)
        if not pending_region:
            return JSONResponse({"error": "当前没有待授权机构"}, status_code=400)
        try:
            pending_agent = agent_svc.find_region_agent(pending_region)
            row = getattr(pending_agent, "row", None)
            if not isinstance(row, dict):
                raise ValueError("机构不可用")
            consent_result = CONSENT_STORE.decide(
                sid, row, body["trust_decision"],
                personal_data_opt_in=body.get("personal_data_opt_in") is True)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    # 找本轮的文旅局智能体（P1 第 2 步）
    # ⚠️ 这里只做「按地区查」+ 容错。要不要交给它由编排层的 _try_delegate 决定。
    # 任何异常都吞掉 —— 智能体是增强功能，挂了不能影响基础对话。
    region_agent = None
    region = should_delegate(text)
    if consent_result and consent_result.trust_decision == "accepted" and not region:
        region = pending_conv.profile.get("_consent_region")
    if region:
        try:
            region_agent = agent_svc.find_region_agent(region)
        except Exception:
            region_agent = None

    try:
        conv = convo_svc.chat(sid, text, current_itinerary=current_itinerary,
                              user_id=uid, region_agent=region_agent)
    except Exception as e:
        return JSONResponse({"error": f"对话失败: {e}"}, status_code=500)

    sid = conv.session_id

    # 记录行为事件（登录用户才记）
    ana.track(ana.EV_MESSAGE_SENT, sid, uid,
              turn=conv.turn, text_len=len(text))
    if conv.turn == 1:
        ana.track(ana.EV_SESSION_START, sid, uid)

    result = {
        "session_id": sid,
        "reply": conv.messages[-1]["content"],
        "profile": convo_svc.public_profile(conv.profile),
        "summary": convo_svc.profile_summary(conv.profile),
        "turn": conv.turn,
        "ready": conv.ready,
        "tool_calls": list(conv.tool_calls),
        "logged_in": bool(uid),
    }

    # §1.2 additive 接缝字段：仅在存在行程承诺/动作或请示时暴露，
    # 普通纯聊天轮次严格保持既有 9 字段响应集合。
    from app.services.conversation.itinerary_state import has_promise
    seam_needed = (
        bool(conv.tool_calls)
        or getattr(conv, "needs_confirmation", False)
        or has_promise(result["reply"])
    )
    if seam_needed:
        result.update({
            "mode": getattr(conv, "mode", "non_task"),
            "action_result": getattr(conv, "action_result", "not_executed"),
            "needs_confirmation": getattr(conv, "needs_confirmation", False),
            "reason": getattr(conv, "reason", "本轮未执行行程动作"),
            "confirmation_prompt": getattr(conv, "confirmation_prompt", ""),
        })
    disclosure = getattr(conv, "consent_disclosure", None)
    if disclosure:
        result["consent_disclosure"] = disclosure
        conv.profile["_consent_region"] = region
        convo_svc.save_session(conv, uid)
    if consent_result:
        result["trust_decision"] = consent_result.trust_decision
        result["consent_expires_at"] = consent_result.expires_at

    # 本轮是否由文旅局智能体回答（前端据此显示「谁在答」）
    delegated_to = conv.profile.get("_delegated_to")
    if delegated_to:
        result["delegated_to"] = delegated_to
    else:
        # 显式给本地引擎一个身份，前端才能一致地显示来源
        result["delegated_to"] = {
            "name": "平台助手",
            "team": "Where to Travel",
            "region": "",
            "kind": "local",
        }

    # 处理工具调用
    from app.services import web_search as web_search_svc
    for tc in list(conv.tool_calls):
        name = tc.get("name")
        args = tc.get("args") or {}

        if name == "generate_itinerary":
            from app.services.conversation.policies import _is_generate_intent
            latest = latest_user_override(current_itinerary or {})
            if latest and not _is_generate_intent(text):
                result.update(action_result="pending_confirmation", needs_confirmation=True,
                              reason="行程已有用户手动调整，模型覆盖提议尚未执行",
                              proposal={"action": "regenerate", "reason": "是否替换现有行程？"})
                continue
            try:
                exclude = flow.regen_exclude(text, args, current_itinerary)
                d = flow.generate_itinerary(sid, args.get("hours"),
                                            exclude=exclude, user_id=uid)
                if latest and not any(k in text for k in ("换一批", "都不想去", "换几个")):
                    d["stops"] = latest["after"]
                d = save_itinerary_seam(sid, uid, d, previous=current_itinerary, manual=True)
                result["itinerary"] = d
                result["action"] = "generate"
                result.update(action_result="executed", needs_confirmation=False, reason="")
                ana.track(ana.EV_ITINERARY_GENERATED, sid, uid,
                          stops_count=len(d.get("stops", [])),
                          motivation=d.get("motivation"),
                          hours=d.get("hours"))
            except Exception as e:
                result["action_error"] = f"生成失败: {e}"
                result.update(action_result="not_executed", needs_confirmation=False,
                              reason=result["action_error"])

        elif name == "propose_modify_itinerary":
            # 只是提议 → 前端展示确认按钮，等用户点
            result.update(action_result="pending_confirmation", needs_confirmation=True,
                          reason="模型修改提议待用户确认，主行程未改变")
            result["proposal"] = {
                "action": args.get("action"),
                "target": args.get("target"),
                "reason": args.get("reason"),
            }

        elif name == "web_search":
            # 对话预算闸门（每会话 / 登录用户每日）只在确认会触达上游时扣：
            # - 未配置 Key（not_configured）：不扣预算、不触达上游；
            # - 缓存命中（未过期）：不扣预算，只走缓存；
            # - 否则先 consume_chat_budget，超限直接移除该工具调用，
            #   不触达上游、不报错；预算通过则在线程池执行搜索。
            # 搜索任何异常都吞掉，不影响回复与既有 9 字段响应结构。
            query = args.get("query")
            if not web_search_svc.can_use_search():
                continue
            try:
                cache_hit = web_search_svc.is_cache_hit(query)
            except Exception:
                cache_hit = False
            if not cache_hit:
                if not web_search_svc.consume_chat_budget(sid, uid):
                    result["tool_calls"] = [t for t in result["tool_calls"]
                                            if t is not tc]
                    continue
            try:
                await asyncio.to_thread(
                    web_search_svc.search_with_cache,
                    query, force_refresh=False)
            except Exception:
                pass

    # 对话后自动提取 pending 候选（方案甲：绝不自动确认，不改长期记忆/会话画像/事件）
    # 匿名零触发、零库写；共用一次自动提取限流判定，两个刷新路径各自隔离异常，
    # 并放到工作线程执行（内部每次新建 sqlite 连接），不阻塞事件循环、不影响 9 字段响应。
    if uid:
        try:
            should_auto_extract = (
                getattr(config, "MEMORY_AUTO_EXTRACT_ENABLED", True)
                and await asyncio.to_thread(memory_svc.auto_extract_enabled, uid)
                and _auto_extract_limiter.allow(str(uid))
            )
        except Exception:
            should_auto_extract = False
        if should_auto_extract:
            try:
                await asyncio.to_thread(
                    memory_svc.refresh_candidates, {"id": uid}, sid
                )
            except Exception:
                pass
            try:
                await asyncio.to_thread(
                    memory_svc.refresh_explicit_memory_intents, {"id": uid}, sid
                )
            except Exception:
                pass

    return result


@router.get("/api/session/{session_id}")
def get_session(session_id: str):
    """取回会话（刷新页面后续聊）

    ⚠️ 只读匿名内存会话，不触达数据库会话 —— 无越权面（加固-2 复核记录）。
    """
    conv = convo_svc.load_session(session_id)
    if not conv:
        return JSONResponse({"error": "会话不存在"}, status_code=404)
    return {
        "session_id": conv.session_id,
        "messages": conv.messages,
        "profile": convo_svc.public_profile(conv.profile),
        "summary": convo_svc.profile_summary(conv.profile),
        "turn": conv.turn,
        "ready": conv.ready,
    }
