#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""地区智能体统一抽象（双轨架构的「插座」）

## 为什么要有这一层

智能体有两个来源：

  轨道 A｜builtin  —— 文旅局在我们平台 `/console` 只填了名称/地区/提示词
  轨道 B｜external —— 文旅局自己用 Dify/Coze 做好了，只给一个调用地址

主对话不该知道有两条轨。它只认一个契约：

    agent.region           覆盖地区（路由用）
    agent.answer(question) -> str

本模块把两种来源各自包成同一个契约。**加第三轨（比如接某个开源编排引擎）
只需要再写一个 RegionAgent 子类 + 在 build_agent 里加一个分支，主对话零改动。**

## 纪律

- 本模块**不碰数据库**。它只接收一行 agents 记录（dict），产出可调用对象。
  读写库仍是 `app/services/agents.py` 的事。
- `answer()` 失败不抛异常，返回兜底文案 —— 一个外站智能体挂掉不该拖垮主对话。
  但会在返回体里带上 `degraded=True`，让上层决定怎么向用户解释。
"""
from __future__ import annotations

import http.client
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.parse
from contextlib import closing, suppress
from typing import Any, Optional

# 外部智能体响应体上限（1 MiB）。超过直接降级，不解析、不透传原文。
MAX_RESPONSE_BYTES = 1024 * 1024

_ALLOWED_SCHEMES = ("http", "https")
MAX_ERROR_BYTES = 512


class _BlockedAddress(ValueError):
    pass


def _public_ip(address):
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def _allowed_host(host):
    host = host.rstrip(".").lower()
    if not host or "%" in host or host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        return _public_ip(host)
    except ValueError:
        # 域名只在真正外呼时解析，创建、保存和列表校验不触发 DNS。
        return ":" not in host


def is_valid_endpoint(endpoint: Any) -> bool:
    """外部智能体调用地址校验（纯函数，不碰网络/数据库）。

    只允许 http/https 且 hostname 非空 —— 地址由机构用户可控、服务端转发，
    放行 `file:` / `ftp:` / `javascript:` / `data:` 或无主机地址会形成
    本地文件读取或访问非预期资源的通道。

    大小写协议（HTTP:// / HTTPS://）与带端口/路径/查询串地址按标准 URL 解析后允许。
    """
    url = (endpoint or "").strip() if isinstance(endpoint, str) else ""
    if not url or "\\" in url or any(c.isspace() or not c.isprintable() for c in url):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
        # urlsplit 本身不校验端口，读取 .port 才会检查数字及范围。
        return (parsed.scheme in _ALLOWED_SCHEMES and bool(parsed.hostname)
                and _allowed_host(parsed.hostname)
                and parsed.username is None and parsed.port != 0
                and not parsed.netloc.endswith(":"))
    except ValueError:
        return False

# ──────────────────────────────────────────────────────────────
# 抽象
# ──────────────────────────────────────────────────────────────


class Answer:
    """一次智能体回答的结果

    degraded=True 表示这个智能体本该回答但没能回答（超时/报错/空回），
    上层据此决定：是拿这段兜底文案回复用户，还是退回本地逻辑重跑。
    """

    __slots__ = ("text", "degraded", "reason")

    def __init__(self, text: str, degraded: bool = False, reason: str = ""):
        self.text = text
        self.degraded = degraded
        self.reason = reason

    def __repr__(self):
        return (f"Answer(degraded={self.degraded}, reason={self.reason!r}, "
                f"text={self.text[:40]!r})")


class RegionAgent:
    """地区智能体的统一契约 —— 两种实现，对调用方完全同形"""

    kind = "unknown"

    def __init__(self, row: dict):
        self.row = row
        self.id: str = row.get("id") or ""
        self.name: str = row.get("name") or ""
        self.region: str = (row.get("region") or "").strip()
        self.team_id: str = row.get("team_id") or ""
        self.team_name: str = row.get("team_name") or ""
        self.description: str = row.get("description") or ""

    def answer(self, question: str, context: Optional[dict] = None) -> Answer:
        raise NotImplementedError

    def __repr__(self):
        return f"<{type(self).__name__} {self.name!r} region={self.region!r}>"


# ──────────────────────────────────────────────────────────────
# 轨道 A：平台内自建（调 GLM）
# ──────────────────────────────────────────────────────────────


class BuiltinAgent(RegionAgent):
    """用 agents.prompt 当人设，直接调 GLM 回答

    零额外部署：文旅局在后台填一段话，平台就用自家模型跑。
    """

    kind = "builtin"

    def __init__(self, row: dict, llm=None):
        """llm 可注入 —— 测试时传 fake，生产时传 app.services.llm.LLM()"""
        super().__init__(row)
        self.prompt = row.get("prompt") or ""
        self._llm = llm

    @property
    def llm(self):
        # 延迟构造：没配 GLM_API_KEY 时不该在 import 期就炸
        if self._llm is None:
            from app.services.llm import LLM
            self._llm = LLM()
        return self._llm

    def answer(self, question: str, context: Optional[dict] = None) -> Answer:
        q = (question or "").strip()
        if not q:
            return Answer("", degraded=True, reason="问题为空")
        if not self.prompt:
            return Answer("", degraded=True, reason="缺少人设/话术")

        # 查本地景点事实（平台手上有官方名录，不该让模型自由发挥）
        facts_text = self._facts_block(q)

        system = (
            f"你是{self.team_name or '地方文旅部门'}的智能体「{self.name}」，"
            f"负责回答关于{self.region or '本地'}的问题。\n"
            f"{self.prompt}\n\n"
        )
        if facts_text:
            system += (
                f"{facts_text}\n\n"
                "⚠️ 硬性要求：提到具体景区时**只能用上面清单里的名字**。\n"
                "清单里没有的地方，即使你知道也不要说 —— 说明你没查到即可。\n"
                "不要编造门票价格、开放时间、预约规则这类清单里没有的信息。\n\n"
            )
        system += (
            "要求：\n"
            "- 只谈你负责的地区，超出范围就直说不知道，不要编\n"
            "- 回答简洁，2-4 句，不要罗列长清单\n"
            "- 不要暴露你是被平台调用的，就当自己是这个文旅局的助手"
        )
        msgs = [{"role": "system", "content": system},
                {"role": "user", "content": q}]
        try:
            text = self.llm.chat(msgs, temperature=0.6) or ""
        except Exception as e:                       # 模型/网络异常都不该拖垮主对话
            return Answer("", degraded=True, reason=f"模型调用失败: {e}")

        text = text.strip()
        if not text:
            return Answer("", degraded=True, reason="模型返回空")
        return Answer(text)

    def _facts_block(self, question: str) -> str:
        """取本地区景点清单，格式化成 prompt 片段

        ⚠️ 查库失败不该让整个回答失败 —— 没有事实块时智能体退化成
           「自由发挥」模式，跟以前一样能答，只是不受名录约束。
           摆烂和崩溃要分开：这里选摆烂。
        """
        try:
            from app.services.agent_facts import fetch_facts, format_facts
            facts = fetch_facts(self.region, question)
            base = format_facts(facts)
        except Exception:
            return ""
        try:
            from app.services import evidence as ev_mod
            ev = ev_mod.build_prompt_evidence_text(self.region)
        except Exception:
            ev = ""
        if base and ev:
            return base + "\n\n" + ev
        return ev or base


# ──────────────────────────────────────────────────────────────
# 轨道 B：外部智能体注册（HTTP 转发）
# ──────────────────────────────────────────────────────────────


class ExternalAgent(RegionAgent):
    """把问题 POST 到外部地址，拿回答案

    只做**转发**，不打包对方的运行时 —— 对方用什么引擎与我们无关。

    请求体与响应格式由 `protocol` 字段决定（见 app/services/agent_protocols.py）：
      generic —— 本项目统一协议 {"question","region","context"}
      dify    —— Dify Service API {"inputs","query","response_mode","user"}
    留空/不认识的一律按 generic 处理。

    鉴权放在 agents.auth 里，格式 `Bearer xxx` / `Token xxx`，
    原样塞进 Authorization 头。留空则不带。
    """

    kind = "external"
    TIMEOUT = 20         # 秒。Dify 走大模型可能要十几秒，8 秒会误判超时
    MAX_RESPONSE_BYTES = MAX_RESPONSE_BYTES   # 1 MiB；单实例可被行内配置覆盖

    def __init__(self, row: dict, opener=None):
        """opener 可注入（测试用）—— 签名 (url, data, headers, timeout) -> bytes"""
        super().__init__(row)
        # 类型守卫：非字符串（手改库/脏数据）按缺失处理，不因 .strip() 崩溃
        raw_endpoint = row.get("endpoint")
        self.endpoint = raw_endpoint.strip() if isinstance(raw_endpoint, str) else ""
        raw_auth = row.get("auth")
        self.auth = raw_auth.strip() if isinstance(raw_auth, str) else ""

        from app.services.agent_protocols import get_protocol
        self.protocol = get_protocol(row.get("protocol"))

        limit = row.get("max_response_bytes")
        if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
            self.max_response_bytes = min(limit, self.MAX_RESPONSE_BYTES)
        else:
            self.max_response_bytes = self.MAX_RESPONSE_BYTES

        self._opener = opener or _default_opener

    def _redact(self, reason: str) -> str:
        """把配置的鉴权凭证明文从降级原因里抹掉（上游错误正文可能回显）。

        完整 `auth`（如 `Bearer sk-xxx`）与其中的凭证段都替换为 `[已脱敏]`；
        先替换更长的串，避免先替换凭证段后留下 `Bearer ` 残片。
        """
        if not reason or not self.auth:
            return reason
        secrets = {self.auth}
        parts = self.auth.split()
        if len(parts) > 1 and len(parts[-1]) >= 4:
            secrets.add(parts[-1])
        for secret in sorted(secrets, key=len, reverse=True):
            if secret:
                reason = reason.replace(secret, "[已脱敏]")
        return reason

    def _degrade(self, reason: str) -> Answer:
        return Answer("", degraded=True, reason=self._redact(reason))

    def _response_size(self, raw: Any) -> Optional[int]:
        if isinstance(raw, str):
            return len(raw.encode("utf-8"))
        if isinstance(raw, (bytes, bytearray)):
            return len(raw)
        return None

    def _request(self, question: str, context: Optional[dict] = None) -> bytes:
        """正式对话与接入测试共用同一协议、鉴权和超时。"""
        payload = self.protocol.build_payload(
            question=question,
            region=self.region,
            context=context or {},
            agent_id=self.row.get("external_id") or "",
        )
        headers = {"Content-Type": "application/json"}
        if self.auth:
            headers["Authorization"] = self.auth
        return self._opener(self.endpoint, payload, headers, self.TIMEOUT)

    def probe(self, question: str) -> str:
        """只返回固定结果码。上游可能在回答、异常或错误正文中回显鉴权。"""
        if not is_valid_endpoint(self.endpoint):
            return "invalid_endpoint"
        try:
            raw = self._request(question.strip())
        except _BlockedAddress:
            return "invalid_endpoint"
        except urllib.error.HTTPError as exc:
            with suppress(Exception):
                exc.close()
            return "http_error"
        except TimeoutError:
            return "timeout"
        except urllib.error.URLError as exc:
            return "timeout" if isinstance(exc.reason, TimeoutError) else "network_error"
        except Exception:
            return "network_error"

        try:
            size = self._response_size(raw)
            if size is None:
                return "invalid_response"
            if size > self.max_response_bytes:
                return "too_large"
            answer = self.protocol.parse_response(raw, strict=True)
        except Exception:
            return "invalid_response"
        return "passed" if answer else "empty_answer"

    def answer(self, question: str, context: Optional[dict] = None) -> Answer:
        q = (question or "").strip()
        if not q:
            return Answer("", degraded=True, reason="问题为空")
        if not self.endpoint:
            return Answer("", degraded=True, reason="缺少调用地址")
        if not is_valid_endpoint(self.endpoint):
            # 存量脏数据（手改库/旧版本写入）：调用前直接降级，不发起任何外部请求
            return self._degrade("调用地址不合法（仅支持 http/https 且需包含主机名）")

        try:
            raw = self._request(q, context)
        except _BlockedAddress:
            return self._degrade("调用地址不合法（仅支持公网地址）")
        except urllib.error.HTTPError as e:
            # 任意错误体都可能夹带未知凭证，禁止将截断内容或异常文本拼入原因。
            with suppress(Exception), closing(e):
                e.read(MAX_ERROR_BYTES)
            return self._degrade(f"外部智能体返回 {e.code}：[已脱敏]")
        except Exception:
            return self._degrade("外部智能体调用失败：[已脱敏]")

        size = self._response_size(raw)
        if size is not None and size > self.max_response_bytes:
            # 超限：不解析、不透传原文，也不把原文写进原因
            return self._degrade(
                f"外部智能体响应过大（超过 {self.max_response_bytes} 字节）")

        try:
            text = self.protocol.parse_response(raw)
        except Exception:
            return self._degrade("解析外部返回失败：[已脱敏]")

        if not text:
            return self._degrade("外部返回内容里没有回答")
        return Answer(text)


def _connect_public(host, port, timeout):
    """先检查所有解析结果，再直连已检查的 sockaddr，避免二次解析或代理改写。"""
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses or not all(_public_ip(info[4][0]) for info in addresses):
        raise _BlockedAddress()
    for family, kind, proto, _, address in addresses:
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout)
            sock.connect(address)
            return sock
        except OSError as exc:
            sock.close()
            last_error = exc
    raise last_error


def _default_opener(url: str, payload: dict, headers: dict, timeout: int) -> bytes:
    if not is_valid_endpoint(url):
        raise _BlockedAddress()
    parsed = urllib.parse.urlsplit(url)
    secure = parsed.scheme == "https"
    host = parsed.hostname
    port = parsed.port or (443 if secure else 80)
    target = urllib.parse.urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    connection = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    with closing(connection(host, port, timeout=timeout)) as conn:
        # 只替换底层 TCP 连接。HTTP Host、TLS SNI 和证书验证均使用原主机名。
        with closing(_connect_public(host, port, timeout)) as sock:
            conn.sock = (ssl.create_default_context().wrap_socket(sock, server_hostname=host)
                         if secure else sock)
            conn.request("POST", target, body=body, headers=headers)
            with conn.getresponse() as resp:
                if not 200 <= resp.status < 300:
                    # 不跟随跳转，绝不向其他主机转发 Authorization。
                    raise urllib.error.HTTPError(url, resp.status, "HTTP error", {}, None)
                return resp.read(MAX_RESPONSE_BYTES + 1)


# ──────────────────────────────────────────────────────────────
# 工厂
# ──────────────────────────────────────────────────────────────

_KINDS = {"builtin": BuiltinAgent, "external": ExternalAgent}


def build_agent(row: dict, **kwargs) -> Optional[RegionAgent]:
    """把一行 agents 记录变成可调用对象

    返回 None 表示这条记录不该参与路由：
      - 缺 id / region（没有地区就无从路由）
      - kind 不认识（数据脏了，宁可跳过也不要瞎猜）

    kwargs（llm= / opener=）透传给具体实现，供测试注入。
    """
    if not row or not (row.get("id") or ""):
        return None
    if not (row.get("region") or "").strip():
        return None

    kind = (row.get("kind") or "builtin").strip().lower()
    cls = _KINDS.get(kind)
    if cls is None:
        return None

    accept = {"llm": "llm", "opener": "opener"}
    pass_kwargs = {accept[k]: v for k, v in kwargs.items() if k in accept}
    return cls(row, **pass_kwargs)
