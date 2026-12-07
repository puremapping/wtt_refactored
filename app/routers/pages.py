#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""页面路由：浏览 / 对话 / 个人主页 / 登录 / 文旅局开发台 / 数据看板

两种模式，自动切换：
  1. web/dist 存在 → 返回构建好的静态 HTML（生产 / 前端独立开发时）
  2. 不存在        → 回落 Jinja2 模板（改完后端不必先构建前端）

页面里的用户信息（console 的机构名、昵称）在构建产物中由 console.js
请求 /api/auth/me 填充；服务端只负责「给哪个页面」的判定。
"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from app.core.config import BASE_DIR
from app.routers.deps import current_user_optional, templates

router = APIRouter(tags=["pages"])

DIST = BASE_DIR / "web" / "dist"


def _serve(request: Request, name: str, ctx: dict | None = None,
           status_code: int = 200):
    """优先返回构建产物；没有构建过就渲染模板。"""
    dist_file = DIST / name
    if dist_file.is_file():
        return FileResponse(str(dist_file), status_code=status_code)
    return templates.TemplateResponse(request, name, ctx or {}, status_code=status_code)


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    """浏览页（内容社区）—— 匿名可访问"""
    return _serve(request, "index.html")


@router.get("/chat", response_class=HTMLResponse)
def chat_page(request: Request, q: str = None):
    """AI 对话页

    ⚠️ `q` 从浏览页搜索框的 AI 按钮带过来，前端填进输入框（不自动发送）
    构建产物模式下由前端读 location.search 取值。
    """
    return _serve(request, "chat.html", {"q": q or ""})


@router.get("/me", response_class=HTMLResponse)
def me_page(request: Request):
    """个人主页"""
    return _serve(request, "me.html")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    """独立的登录 / 注册页

    role 可选：person | agency，用来预选身份（如从「我是文旅局」入口进来）
    next：登录成功后的跳转目标
    构建产物模式下两者由前端从 URL 查询参数读取。
    """
    role = "agency" if request.query_params.get("role") == "agency" else "person"
    nxt = request.query_params.get("next") or "/"
    return _serve(request, "login.html", {"role": role, "next": nxt})


@router.get("/console", response_class=HTMLResponse)
def console_page(request: Request, user=Depends(current_user_optional)):
    """文旅局的智能体开发页

    ⚠️ 只有 agency 身份可访问。个人用户进来会看到提示。
    身份判定留在服务端 —— 前端判断只是体验，不是安全边界。
    """
    if not user:
        if DIST.is_dir():
            return RedirectResponse("/login?role=agency&next=%2Fconsole",
                                    status_code=302)
        return _serve(request, "login.html",
                      {"role": "agency", "next": "/console"}, status_code=200)
    if user.get("role") != "agency":
        return _serve(request, "console_denied.html", {"user": user}, status_code=200)
    return _serve(request, "console.html", {"user": user})


@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    # Starlette 新版签名：TemplateResponse(request, name, context)
    return _serve(request, "admin.html")
