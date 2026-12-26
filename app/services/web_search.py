#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在线搜索服务底座（008 US1 底座 / US2 在线保存 / US3 对话预算）。

提供：
- 常量与确定性纯函数：``credibility_for`` / ``extract_rule_matches`` / ``normalize_citation``
- 上游适配器：``TavilyProvider``（可注入 ``httpx.Client``，异常统一映射为 ``UpstreamError``）
- 进程内 TTL 缓存与统一入口：``search_with_cache`` / ``clear_search_cache`` / ``can_use_search``
- 降级响应：5 个固定中文 message，不透传上游响应体 / 异常字符串 / Key
- 在线保存：``online_import``（T011）
- 对话搜索预算：``consume_chat_budget`` / ``clear_chat_budget``（T018）

本模块导入期不创建 HTTP 客户端、不连接数据库；零真实网络由注入 provider 或
``httpx.MockTransport`` 保证。本包含 US1 搜索底座、US2 的 ``online_import``（T011）
与 T018 对话预算（``consume_chat_budget`` / ``clear_chat_budget``）。
"""
import copy
import re
import threading
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit, urlunsplit

import httpx

import app.core.config as config
import app.services.evidence as evidence

# ---------------------------------------------------------------------------
# 常量（data-model §1–§5 / K1–K4）
# ---------------------------------------------------------------------------
MAX_QUERY_LEN = 200
MAX_RESULTS_CAP = 10
DEFAULT_RESULTS = 5
SNIPPET_MAX = 300
TITLE_MAX = 200
URL_MAX = 500
SITE_NAME_MAX = 100

LOW_QUALITY_DOMAINS = {"bk.taobao.com"}
AI_MARKERS = ("本文由AI生成", "内容由AI生成", "AI生成", "AI 生成")

FREE_RE = re.compile(
    r"免费开放|无需购票|不需(要)?门票|不收门票|免门票|免费进入|免费参观|免费游览"
)
# R1 修订对齐 data-model §4.1 / K2：去掉裸「收费」（避免「不收费/未收费/停车收费/园内交通收费」误判），
# 以「园中园收费|另行收费」显式覆盖歧义场景；`(?<!无)需(要)?购票` 避免「无需购票」误判。
PAID_RE = re.compile(
    r"门票\s*[¥￥]?\s*\d+|(?<!无)需(要)?购票|购票入园|门票收费|收费开放|园中园收费|另行收费|门票价格"
)
LEVEL_RE = re.compile(r"([1-5])\s*A\s*级", re.IGNORECASE)

DEGRADED_CODES = (
    "not_configured",
    "timeout",
    "rate_limited",
    "upstream_error",
    "invalid_response",
)
DEGRADED_MESSAGES = {
    "not_configured": "未配置在线搜索服务",
    "timeout": "在线搜索超时，请稍后再试",
    "rate_limited": "在线搜索请求过于频繁，请稍后再试",
    "upstream_error": "在线搜索暂时不可用，请稍后再试",
    "invalid_response": "在线搜索返回异常",
}

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# 模块级进程内缓存：key=(query.strip(), max_results)，value={citations, retrieved_at, expires_at}
_CACHE = {}
_CACHE_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# 异常
# ---------------------------------------------------------------------------

class UpstreamError(Exception):
    """上游搜索失败；``code`` ∈ ``DEGRADED_CODES``，message 固定中文短句。"""

    def __init__(self, code):
        if code not in DEGRADED_MESSAGES:
            code = "upstream_error"
        self.code = code
        super().__init__(DEGRADED_MESSAGES[code])


# ---------------------------------------------------------------------------
# 1. 可信度与结论规则（确定性纯函数）
# ---------------------------------------------------------------------------

def _host_of(url):
    """取小写 host，去掉前导 ``www.``；无法解析返回空串。"""
    try:
        host = (urlsplit(url).hostname or "").lower()
    except Exception:
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host


def credibility_for(url, title, snippet):
    """按 data-model §3 顺序返回 ``(credibility, credibility_reason)``。"""
    host = _host_of(url)
    if host == "gov.cn" or host.endswith(".gov.cn") or host.endswith(".gov"):
        return ("high", "官方/政府域名")

    text = f"{title or ''} {snippet or ''}"
    if any(marker in text for marker in AI_MARKERS):
        return ("low", "含 AI 生成标识")

    if host in LOW_QUALITY_DOMAINS:
        return ("low", "低质聚合站点")

    return ("medium", "OTA/媒体/社区站点")


def _rule_match(dimension, value):
    info = evidence.DIMENSIONS[dimension]
    return {
        "dimension": dimension,
        "dimension_label": info["label"],
        "value": value,
        "value_label": info["values"][value],
    }


def extract_rule_matches(title, snippet):
    """抽取 ticket_free / level 两条客观规则（歧义不产出），顺序固定 ticket_free → level。"""
    text = f"{title or ''} {snippet or ''}"
    matches = []

    free_hit = FREE_RE.search(text) is not None
    paid_hit = PAID_RE.search(text) is not None
    if free_hit and not paid_hit:
        matches.append(_rule_match("ticket_free", "free"))
    elif paid_hit and not free_hit:
        matches.append(_rule_match("ticket_free", "paid"))

    levels = set(LEVEL_RE.findall(text))
    if len(levels) == 1:
        level_code = f"{next(iter(levels))}A"
        matches.append(_rule_match("level", level_code))

    return matches


# ---------------------------------------------------------------------------
# 2. 规范化
# ---------------------------------------------------------------------------

def _normalize_published_date(value):
    """合法 ISO 日期/日期时间保留原字符串（strip），否则 ``""``。"""
    if not isinstance(value, str):
        return ""
    s = value.strip()
    if not s:
        return ""
    try:
        if _ISO_DATE_RE.match(s):
            date.fromisoformat(s)
        else:
            datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return ""
    return s


def normalize_citation(raw, retrieved_at=None):
    """把上游单条结果规范化为固定 9 键 OnlineCitation；非法（缺 url/非 http(s)）返回 None。"""
    if not isinstance(raw, dict):
        return None

    raw_url = raw.get("url")
    if not isinstance(raw_url, str):
        return None
    url = raw_url.strip()
    if not url or len(url) > URL_MAX:
        return None

    try:
        parts = urlsplit(url)
    except Exception:
        return None
    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https") or not parts.netloc:
        return None

    # 去 fragment 作为规范化 URL / 去重键
    normalized_url = urlunsplit((scheme, parts.netloc, parts.path, parts.query, ""))
    if len(normalized_url) > URL_MAX:
        return None

    host = (parts.hostname or "").lower()
    if not host:
        return None
    site_name = host[4:] if host.startswith("www.") else host
    site_name = site_name[:SITE_NAME_MAX]
    if not site_name:
        return None

    raw_title = raw.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not title:
        title = site_name
    title = title[:TITLE_MAX]

    raw_content = raw.get("content")
    snippet = raw_content.strip() if isinstance(raw_content, str) else ""
    snippet = snippet[:SNIPPET_MAX]

    published_date = _normalize_published_date(raw.get("published_date"))
    credibility, credibility_reason = credibility_for(normalized_url, title, snippet)
    rule_matches = extract_rule_matches(title, snippet)

    return {
        "title": title,
        "url": normalized_url,
        "snippet": snippet,
        "site_name": site_name,
        "published_date": published_date,
        "retrieved_at": retrieved_at or datetime.now().isoformat(timespec="seconds"),
        "credibility": credibility,
        "credibility_reason": credibility_reason,
        "rule_matches": rule_matches,
    }


def normalize_results(results, max_results=None, retrieved_at=None):
    """逐条规范化、按规范化 URL 去重保留首次、最多 ``max_results`` 条（保持上游顺序）。"""
    if max_results is None:
        max_results = getattr(config, "WEB_SEARCH_MAX_RESULTS", DEFAULT_RESULTS)
    limit = int(max_results)
    if retrieved_at is None:
        retrieved_at = datetime.now().isoformat(timespec="seconds")

    citations = []
    seen_urls = set()
    for raw in results or []:
        if len(citations) >= limit:
            break
        citation = normalize_citation(raw, retrieved_at)
        if citation is None:
            continue
        if citation["url"] in seen_urls:
            continue
        seen_urls.add(citation["url"])
        citations.append(citation)
    return citations


# ---------------------------------------------------------------------------
# 3. 上游适配器（Tavily）
# ---------------------------------------------------------------------------

class TavilyProvider:
    """Tavily REST 适配器；``client`` 可注入（测试用 ``httpx.MockTransport``）。"""

    def __init__(self, client=None):
        self._client = client

    def search(self, query, max_results=None):
        if max_results is None:
            max_results = getattr(config, "WEB_SEARCH_MAX_RESULTS", DEFAULT_RESULTS)
        max_results = int(max_results)

        api_key = str(getattr(config, "TAVILY_API_KEY", "") or "").strip()
        base_url = str(
            getattr(config, "TAVILY_BASE_URL", "https://api.tavily.com") or ""
        ).rstrip("/")
        url = f"{base_url}/search"
        timeout = float(getattr(config, "WEB_SEARCH_TIMEOUT_SECONDS", 10))

        payload = {
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
            "include_answer": False,
            "include_raw_content": False,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        client = self._client
        temp_client = None
        if client is None:
            temp_client = httpx.Client(timeout=timeout, follow_redirects=True)
            client = temp_client

        try:
            last_code = "upstream_error"
            for attempt in range(2):
                retryable = False
                try:
                    resp = client.post(url, json=payload, headers=headers, timeout=timeout)
                except httpx.TimeoutException:
                    last_code = "timeout"
                    retryable = True
                except httpx.TransportError:
                    last_code = "timeout"
                    retryable = True
                except Exception:
                    raise UpstreamError("upstream_error") from None
                else:
                    status = resp.status_code
                    if status == 429:
                        last_code = "rate_limited"
                        retryable = True
                    elif 500 <= status <= 599:
                        last_code = "upstream_error"
                        retryable = True
                    elif 200 <= status < 300:
                        return self._parse_response(resp, max_results)
                    else:
                        # 401/403 及其他非成功状态：不重试
                        raise UpstreamError("upstream_error") from None
                if retryable and attempt == 0:
                    continue
                break
            raise UpstreamError(last_code)
        finally:
            if temp_client is not None:
                temp_client.close()

    def _parse_response(self, resp, max_results):
        try:
            data = resp.json()
        except Exception:
            raise UpstreamError("invalid_response") from None
        if not isinstance(data, dict):
            raise UpstreamError("invalid_response")
        results = data.get("results")
        if not isinstance(results, list):
            raise UpstreamError("invalid_response")
        return normalize_results(results, max_results)


# ---------------------------------------------------------------------------
# 4. 缓存与统一入口
# ---------------------------------------------------------------------------

def can_use_search():
    """``TAVILY_API_KEY`` 非空即可用（动态读 config 属性，便于测试 monkeypatch）。"""
    return bool(str(getattr(config, "TAVILY_API_KEY", "") or "").strip())


def clear_search_cache():
    """清空进程内搜索缓存（测试 fixture 与运维用）。"""
    with _CACHE_LOCK:
        _CACHE.clear()


def is_cache_hit(query, max_results=None, now=None):
    """只读辅助：判断 query 是否命中未过期缓存（不触达上游、不改缓存/预算）。

    query 非字符串 / 空 / 超长时安全返回 ``False``；不抛异常。
    """
    if not isinstance(query, str):
        return False
    normalized_query = query.strip()
    if not normalized_query or len(normalized_query) > MAX_QUERY_LEN:
        return False
    if max_results is None:
        max_results = getattr(config, "WEB_SEARCH_MAX_RESULTS", DEFAULT_RESULTS)
    try:
        effective_max = int(max_results)
    except (TypeError, ValueError):
        return False
    if now is None:
        now = datetime.now()
    cache_key = (normalized_query, effective_max)
    with _CACHE_LOCK:
        entry = _CACHE.get(cache_key)
    if entry is None:
        return False
    try:
        expires_dt = datetime.fromisoformat(entry["expires_at"])
    except (ValueError, TypeError, KeyError):
        return False
    return expires_dt is not None and now < expires_dt


def _success_response(query, citations, from_cache, retrieved_at, expires_at):
    return {
        "ok": True,
        "query": query,
        "from_cache": from_cache,
        "retrieved_at": retrieved_at,
        "expires_at": expires_at,
        "citations": citations,
        "degraded": None,
    }


def _degraded_response(query, code):
    if code not in DEGRADED_MESSAGES:
        code = "upstream_error"
    return {
        "ok": False,
        "query": query,
        "from_cache": False,
        "retrieved_at": None,
        "expires_at": None,
        "citations": [],
        "degraded": {"code": code, "message": DEGRADED_MESSAGES[code]},
    }


def search_with_cache(
    query, max_results=None, force_refresh=False, *, now=None, provider=None
):
    """带 TTL 缓存的搜索入口，返回固定 7 键 SearchResponse。

    空/纯空白或超过 200 字的 query 抛 ``ValueError``；未配置 Key 零网络返回降级。
    """
    if not isinstance(query, str):
        raise ValueError("query 必须是字符串")
    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("query 不能为空")
    if len(normalized_query) > MAX_QUERY_LEN:
        raise ValueError(f"query 长度不能超过 {MAX_QUERY_LEN}")

    if max_results is None:
        max_results = getattr(config, "WEB_SEARCH_MAX_RESULTS", DEFAULT_RESULTS)
    effective_max = int(max_results)

    if not can_use_search():
        return _degraded_response(normalized_query, "not_configured")

    if now is None:
        now = datetime.now()

    cache_key = (normalized_query, effective_max)

    if not force_refresh:
        with _CACHE_LOCK:
            entry = _CACHE.get(cache_key)
        if entry is not None:
            try:
                expires_dt = datetime.fromisoformat(entry["expires_at"])
            except (ValueError, TypeError, KeyError):
                expires_dt = None
            if expires_dt is not None and now < expires_dt:
                return _success_response(
                    normalized_query,
                    copy.deepcopy(entry["citations"]),
                    True,
                    entry["retrieved_at"],
                    entry["expires_at"],
                )

    if provider is None:
        provider = TavilyProvider()

    try:
        raw_citations = provider.search(normalized_query, effective_max)
    except UpstreamError as exc:
        return _degraded_response(normalized_query, getattr(exc, "code", "upstream_error"))
    except Exception:
        return _degraded_response(normalized_query, "upstream_error")

    ttl = int(getattr(config, "WEB_SEARCH_CACHE_TTL_SECONDS", 21600))
    retrieved_at = now.isoformat(timespec="seconds")
    expires_at = (now + timedelta(seconds=ttl)).isoformat(timespec="seconds")

    # F4：注入 now 的检索时间统一回填到 citations，与响应 retrieved_at 口径一致
    citations = [
        dict(c, retrieved_at=retrieved_at) if isinstance(c, dict) else c
        for c in list(raw_citations or [])[:effective_max]
    ]

    entry = {
        "citations": copy.deepcopy(citations),
        "retrieved_at": retrieved_at,
        "expires_at": expires_at,
    }
    with _CACHE_LOCK:
        _CACHE[cache_key] = entry

    return _success_response(normalized_query, citations, False, retrieved_at, expires_at)


# ---------------------------------------------------------------------------
# 5. 在线保存（US2 / T011）：online_import
# ---------------------------------------------------------------------------

MAX_CITY_LEN = 30
MAX_NAME_LEN = 100
MAX_IMPORT_CITATIONS = 10
SUMMARY_MAX = 200

# 校验错误码白名单（data-model §6.1 / §9）
IMPORT_ERROR_CODES = (
    "invalid_body",
    "missing_field",
    "invalid_url",
    "invalid_time",
    "out_of_range",
    "too_many_citations",
    "empty_citations",
)


def _import_error(index, field, code, message):
    return {"index": index, "field": field, "code": code, "message": message}


def _is_import_iso_time(value):
    """校验 YYYY-MM-DD 或合法 ISO 日期时间字符串。"""
    try:
        if _ISO_DATE_RE.match(value):
            date.fromisoformat(value)
        else:
            datetime.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def _validate_import_url(url):
    """校验并规范化 http(s) URL，返回 ``(normalized_url, error_code)``。"""
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return None, "invalid_url"
    try:
        parts = urlsplit(url)
    except Exception:
        return None, "invalid_url"
    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https") or not parts.netloc:
        return None, "invalid_url"
    # 去 fragment 作为规范化 URL（与 normalize_citation 口径一致）
    normalized = urlunsplit((scheme, parts.netloc, parts.path, parts.query, ""))
    if not normalized or len(normalized) > URL_MAX:
        return None, "out_of_range"
    return normalized, None


def _validate_import_citation(raw, index, errors):
    """校验单条 citation 的 6 个输入键，返回规范化 dict；非法项写入 ``errors``。"""
    def add(field, code, message):
        errors.append(_import_error(index, field, code, message))

    if not isinstance(raw, dict):
        add(None, "invalid_body", "citations 每项必须是 JSON 对象（dict）")
        return None

    ok = True

    def text_field(field, max_len, required, length_code):
        nonlocal ok
        if field not in raw or raw[field] is None:
            if required:
                add(field, "missing_field", f"{field} 为必填字段")
                ok = False
                return ""
            return ""
        val = raw[field]
        if not isinstance(val, str):
            add(field, "invalid_body", f"{field} 必须是字符串")
            ok = False
            return ""
        stripped = val.strip()
        if not stripped:
            if required:
                add(field, "missing_field", f"{field} 不能为空")
                ok = False
            return ""
        if len(stripped) > max_len:
            add(field, length_code, f"{field} 长度不能超过 {max_len} 字")
            ok = False
            return ""
        return stripped

    title = text_field("title", TITLE_MAX, True, "out_of_range")
    snippet = text_field("snippet", SNIPPET_MAX, False, "out_of_range")
    site_name = text_field("site_name", SITE_NAME_MAX, False, "out_of_range")

    # url：缺失/类型 → 长度/协议
    url_norm = ""
    if "url" not in raw or raw["url"] is None:
        add("url", "missing_field", "url 为必填字段")
        ok = False
    elif not isinstance(raw["url"], str):
        add("url", "invalid_body", "url 必须是字符串")
        ok = False
    else:
        url_str = raw["url"].strip()
        if not url_str:
            add("url", "missing_field", "url 不能为空")
            ok = False
        elif len(url_str) > URL_MAX:
            add("url", "out_of_range", f"url 长度不能超过 {URL_MAX}")
            ok = False
        else:
            url_norm, url_code = _validate_import_url(url_str)
            if url_code is not None:
                add("url", url_code, "url 必须为合法 http(s) 链接")
                ok = False

    # published_date：可空串；非空须为合法 ISO
    published_date = ""
    if raw.get("published_date") is not None:
        if not isinstance(raw["published_date"], str):
            add("published_date", "invalid_body", "published_date 必须是字符串")
            ok = False
        else:
            candidate = raw["published_date"].strip()
            if candidate:
                if _is_import_iso_time(candidate):
                    published_date = candidate
                else:
                    add("published_date", "invalid_time", f"非法 ISO 日期/时间：{candidate!r}")
                    ok = False

    # retrieved_at：必填 ISO 日期时间
    retrieved_at = ""
    if "retrieved_at" not in raw or raw["retrieved_at"] is None:
        add("retrieved_at", "missing_field", "retrieved_at 为必填字段")
        ok = False
    elif not isinstance(raw["retrieved_at"], str):
        add("retrieved_at", "invalid_body", "retrieved_at 必须是字符串")
        ok = False
    else:
        candidate = raw["retrieved_at"].strip()
        if not candidate:
            add("retrieved_at", "missing_field", "retrieved_at 不能为空")
            ok = False
        elif not _is_import_iso_time(candidate):
            add("retrieved_at", "invalid_time", f"非法 ISO 日期/时间：{candidate!r}")
            ok = False
        else:
            retrieved_at = candidate

    if not ok:
        return None
    return {
        "title": title,
        "url": url_norm,
        "snippet": snippet,
        "site_name": site_name,
        "published_date": published_date,
        "retrieved_at": retrieved_at,
    }


def _validate_import_request(city, name, citations):
    """校验 OnlineImportRequest；返回 ``(city, name, normalized_citations, errors)``。"""
    errors = []

    def check_text(value, field, max_len):
        if not isinstance(value, str):
            errors.append(_import_error(None, field, "invalid_body", f"{field} 必须是字符串"))
            return ""
        stripped = value.strip()
        if not stripped:
            errors.append(_import_error(None, field, "missing_field", f"{field} 不能为空"))
            return ""
        if len(stripped) > max_len:
            errors.append(
                _import_error(None, field, "out_of_range", f"{field} 长度不能超过 {max_len} 字")
            )
            return ""
        return stripped

    city_clean = check_text(city, "city", MAX_CITY_LEN)
    name_clean = check_text(name, "name", MAX_NAME_LEN)

    normalized = []
    if not isinstance(citations, list):
        errors.append(
            _import_error(None, "citations", "invalid_body", "citations 必须是列表")
        )
        return city_clean, name_clean, normalized, errors
    if len(citations) == 0:
        errors.append(
            _import_error(None, "citations", "empty_citations", "citations 不能为空（至少 1 条）")
        )
        return city_clean, name_clean, normalized, errors
    if len(citations) > MAX_IMPORT_CITATIONS:
        errors.append(
            _import_error(
                None,
                "citations",
                "too_many_citations",
                f"citations 最多 {MAX_IMPORT_CITATIONS} 条，当前 {len(citations)} 条",
            )
        )
        return city_clean, name_clean, normalized, errors

    for i, raw in enumerate(citations):
        item = _validate_import_citation(raw, i + 1, errors)
        if item is not None:
            normalized.append(item)

    return city_clean, name_clean, normalized, errors


def _source_name_for(site_name, url):
    """source_name：site_name → url host → url 截断 100。"""
    candidate = (site_name or "").strip()
    if not candidate:
        candidate = _host_of(url)
    if not candidate:
        candidate = url
    return candidate[:SITE_NAME_MAX]


def _build_import_items(city, name, citations):
    """按服务端重算的规则命中生成 evidence items（同批唯一键去重保留首次）。

    返回 ``(items, skipped_unmatched)``；客户端传入的 credibility /
    credibility_reason / rule_matches / dimension / value 一律忽略。
    """
    items = []
    seen_keys = set()
    skipped_unmatched = 0

    for c in citations:
        title, url, snippet = c["title"], c["url"], c["snippet"]
        rule_matches = extract_rule_matches(title, snippet)
        if not rule_matches:
            skipped_unmatched += 1
            continue

        credibility, _reason = credibility_for(url, title, snippet)
        summary_source = snippet.strip() or title.strip()
        summary = summary_source[:SUMMARY_MAX]
        if c["published_date"]:
            evidence_time, time_basis = c["published_date"], "published"
        else:
            evidence_time, time_basis = c["retrieved_at"], "collected"
        source_name = _source_name_for(c["site_name"], url)

        for match in rule_matches:
            key = (city, name, match["dimension"], source_name, url, "")
            if key in seen_keys:
                continue
            seen_keys.add(key)
            items.append(
                {
                    "city": city,
                    "name": name,
                    "dimension": match["dimension"],
                    "value": match["value"],
                    "evidence_type": "objective",
                    "summary": summary,
                    "source_kind": "web",
                    "source_name": source_name,
                    "source_url": url,
                    "source_ref": "",
                    "evidence_time": evidence_time,
                    "time_basis": time_basis,
                    "credibility": credibility,
                    "is_demo": False,
                }
            )

    return items, skipped_unmatched


def _import_result(ok, count, inserted, updated, unchanged, skipped_unmatched, errors):
    return {
        "ok": ok,
        "count": count,
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
        "skipped_unmatched": skipped_unmatched,
        "errors": errors,
    }


def online_import(city, name, citations):
    """在线来源保存：校验 → 服务端重算规则/可信度 → 原子 upsert evidence_records。

    返回固定 7 键 ``{ok, count, inserted, updated, unchanged, skipped_unmatched, errors}``；
    校验失败不触库；``count`` 为生成的 evidence item 条数（== inserted+updated+unchanged）。
    """
    city_clean, name_clean, normalized, errors = _validate_import_request(
        city, name, citations
    )
    if errors:
        return _import_result(False, 0, 0, 0, 0, 0, errors)

    items, skipped_unmatched = _build_import_items(city_clean, name_clean, normalized)
    if not items:
        return _import_result(True, 0, 0, 0, 0, skipped_unmatched, [])

    result = evidence.import_evidence_batch({"version": "1.0", "items": items})
    if not result.get("ok"):
        return _import_result(
            False, 0, 0, 0, 0, skipped_unmatched, list(result.get("errors") or [])
        )

    return _import_result(
        True,
        result["count"],
        result["inserted"],
        result["updated"],
        result["unchanged"],
        skipped_unmatched,
        [],
    )

# ---------------------------------------------------------------------------
# 6. 对话搜索预算（US3 / T018）：consume_chat_budget / clear_chat_budget
# ---------------------------------------------------------------------------

# 进程内预算计数：key = "session:<sid>" 或 "user:<uid>:<YYYY-MM-DD>"，value = 已用次数
_CHAT_BUDGET = {}
_CHAT_BUDGET_LOCK = threading.Lock()


def consume_chat_budget(session_id, user_id=None, *, now=None):
    """尝试消耗一次对话搜索预算，返回是否放行。

    - 会话键 ``session:<session_id>`` 上限动态读 ``config.WEB_SEARCH_CHAT_PER_SESSION``（默认 3）。
    - 登录用户（``user_id`` 非空）追加每日键 ``user:<user_id>:<YYYY-MM-DD>``，
      上限动态读 ``config.WEB_SEARCH_CHAT_PER_USER_DAY``（默认 20）。
    - 任一上限已达 → 返回 False 且不增计数；否则两键各 +1 返回 True。
    - 匿名（``user_id`` 为 None）只查会话档，不写每日档。
    """
    if now is None:
        now = datetime.now()
    day = now.strftime("%Y-%m-%d")

    session_key = f"session:{session_id}"
    session_limit = int(getattr(config, "WEB_SEARCH_CHAT_PER_SESSION", 3))

    user_key = None
    user_limit = None
    if user_id:
        user_key = f"user:{user_id}:{day}"
        user_limit = int(getattr(config, "WEB_SEARCH_CHAT_PER_USER_DAY", 20))

    with _CHAT_BUDGET_LOCK:
        session_used = _CHAT_BUDGET.get(session_key, 0)
        if session_used >= session_limit:
            return False
        if user_key is not None:
            user_used = _CHAT_BUDGET.get(user_key, 0)
            if user_used >= user_limit:
                return False

        _CHAT_BUDGET[session_key] = session_used + 1
        if user_key is not None:
            _CHAT_BUDGET[user_key] = user_used + 1
        return True


def clear_chat_budget():
    """清空进程内对话搜索预算计数（测试 fixture 与运维用）。"""
    with _CHAT_BUDGET_LOCK:
        _CHAT_BUDGET.clear()
