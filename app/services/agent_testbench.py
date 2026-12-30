"""机构外站测试。只记录限流时间和配置的最新结论，不保存请求或响应正文。"""
import hmac
import json
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from app.core import config, db
from app.services.agent_protocols import (
    CONSENT_FIELDS,
    DEFAULT_PERSONAL_DATA_OPT_IN,
    PERSONAL_DATA_WHITELIST,
    PER_TURN_PREVIEW_ENABLED,
    PROTOCOLS,
    SIMULATION_LABEL,
    SIMULATION_MODES,
)
from app.services.agent_runtime import Answer, ExternalAgent, is_valid_endpoint

# 演示态三态模拟与真实机构白名单严格分开（data-model.md §7 / spec.md FR-021）
DEMO_MODES = SIMULATION_MODES
DEMO_SIMULATION_MARKER = "【演示模拟】"
DEMO_AGENCY = {
    "agency_name": "演示文旅局（合成）",
    "deployer": "平台演示模拟",
    "domain": "demo.invalid",
    "is_simulated": True,
}
DEMO_AGENCIES = (DEMO_AGENCY,)
# 离线态无任何已测通且已授权的真实机构；真实白名单只由真实发布 + 接入测试构成
REAL_AGENCY_WHITELIST = ()
DEMO_DOMAINS = frozenset(a["domain"] for a in DEMO_AGENCIES)


CONFIG_FIELDS = ("endpoint", "protocol", "auth", "region")
_MESSAGES = {
    "passed": "",
    "invalid_endpoint": "调用地址不合法，请填写包含主机名的 HTTP 或 HTTPS 地址",
    "timeout": "外站响应超时（20 秒）",
    "http_error": "外站返回 HTTP 错误，请检查调用地址和鉴权",
    "network_error": "无法连接外站，请检查网络和服务状态",
    "empty_answer": "外站返回了空回答",
    "invalid_response": "外站响应格式与所选协议不符",
    "too_large": "外站响应超过 1 MiB",
}


class ProbeError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def _ensure_results(conn):
    # 也在发布/更新事务中调用，不能用会隐式提交的 executescript。
    conn.execute("""
        CREATE TABLE IF NOT EXISTS agent_test_results (
            team_id TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            attempt_id INTEGER NOT NULL,
            code TEXT NOT NULL,
            elapsed_ms INTEGER NOT NULL,
            tested_at TEXT NOT NULL,
            PRIMARY KEY (team_id, fingerprint)
        )""")


def _reserve_attempt(team_id: str) -> int:
    """所有进程共享同一滚动窗口。在外呼前提交，不占用数据库锁等网络。"""
    limit = int(getattr(config, "AGENT_TEST_RATE_PER_MIN", 20))
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_test_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_id TEXT NOT NULL,
                started REAL NOT NULL
            )""")
        now = time.time()
        conn.execute("DELETE FROM agent_test_attempts WHERE started <= ?", (now - 60,))
        count = conn.execute(
            "SELECT COUNT(*) FROM agent_test_attempts WHERE team_id=?", (team_id,)
        ).fetchone()[0]
        if count >= limit:
            raise ProbeError("rate_limited", "团队测试次数已达上限，请稍后重试", 429)
        return conn.execute(
            "INSERT INTO agent_test_attempts(team_id, started) VALUES (?, ?)", (team_id, now)
        ).lastrowid


def fingerprint(row: dict) -> str:
    """按实际发送的值计算。复用与重新输入同一凭证等价，显式清空则按无凭证计算。"""
    values = {key: (row.get(key) or "").strip() for key in CONFIG_FIELDS}
    values["protocol"] = values["protocol"].lower() or "generic"
    if values["protocol"] == "coze":
        values["external_id"] = row.get("external_id") or ""
    data = json.dumps(["agent-test-v1", row["team_id"], values], sort_keys=True)
    return hmac.digest(getattr(config, "SECRET_KEY").encode(), data.encode(), "sha256").hex()


def checked_protocol(value: str) -> str:
    if not isinstance(value, str) or value.strip().lower() not in PROTOCOLS:
        raise ProbeError("invalid_protocol", "请选择支持的外站协议")
    return value.strip().lower()


def _public_result(code: str, elapsed_ms: int, tested_at: str) -> dict:
    # 旧版或异常记录中的未知值不能当作通过，也不直接回显原始内容。
    return {
        "ok": code == "passed",
        "code": code if code in _MESSAGES else "unknown",
        "error": _MESSAGES.get(code, "无法识别测试结果，请重新测试"),
        "elapsed_ms": elapsed_ms,
        "tested_at": tested_at,
    }


def attach_status(conn, rows: list[dict]) -> None:
    """调用方须先将 rows 限定在同一团队。只附加外站当前配置的结果，不暴露指纹。"""
    external = [r for r in rows if r["kind"] == "external"]
    if not external:
        return
    _ensure_results(conn)
    keys = [fingerprint(r) for r in external]
    statuses = {}
    for start in range(0, len(keys), 500):
        batch = keys[start:start + 500]
        placeholders = ",".join("?" for _ in batch)
        records = conn.execute(
            "SELECT fingerprint, code, elapsed_ms, tested_at FROM agent_test_results "
            f"WHERE team_id=? AND fingerprint IN ({placeholders})",
            (external[0]["team_id"], *batch))
        for key, code, elapsed_ms, tested_at in records:
            statuses[key] = _public_result(code, elapsed_ms, tested_at)
    for row, key in zip(external, keys):
        row["test_status"] = statuses.get(key)


def require_pass(conn, row: dict) -> None:
    """调用方在同一写事务内读取原记录、检查测试结论并更新。"""
    _ensure_results(conn)
    result = conn.execute(
        "SELECT code FROM agent_test_results WHERE team_id=? AND fingerprint=?",
        (row["team_id"], fingerprint(row))).fetchone()
    if not result or result["code"] != "passed":
        raise ValueError("请先在编辑页用当前外站配置完成接入测试并通过")


def _effective_config(team_id: str, body: dict) -> dict:
    row = {"team_id": team_id, "endpoint": "", "protocol": "generic", "region": "", "auth": ""}
    if "agent_id" in body:
        aid = body["agent_id"]
        if not isinstance(aid, str) or not aid.strip():
            raise ProbeError("invalid_agent", "智能体编号不合法")
        with db.connect() as conn:
            saved = conn.execute(
                "SELECT * FROM agents WHERE id=? AND team_id=? AND deleted_at IS NULL",
                (aid, team_id)).fetchone()
        if not saved:
            raise ProbeError("not_found", "不存在或无权限", 404)
        row = dict(saved)
    if row.get("kind", "external") != "external" or body.get("kind", "external") != "external":
        raise ProbeError("invalid_kind", "仅外部智能体可进行接入测试")

    for key in CONFIG_FIELDS:
        # 仅缺省时取库中值。显式 null 不能代表留空或复用。
        value = body.get(key, row.get(key) or "")
        if not isinstance(value, str):
            raise ProbeError(f"invalid_{key}", f"{key} 必须是字符串")
        if key == "auth" and (not value.isprintable() or not value.isascii()):
            raise ProbeError("invalid_auth", "鉴权头包含无效字符")
        row[key] = value.strip()
    if not is_valid_endpoint(row["endpoint"]):
        raise ProbeError("invalid_endpoint", _MESSAGES["invalid_endpoint"])
    row["protocol"] = checked_protocol(row["protocol"])
    return row


def run_test(team_id: str, body: dict) -> dict:
    if not isinstance(body, dict):
        raise ProbeError("invalid_request", "请提交 JSON 对象")
    row = _effective_config(team_id, body)
    question = body.get("question")
    if not isinstance(question, str) or not question.strip() or len(question) > 2000:
        raise ProbeError("invalid_question", "测试问题须为 1 至 2000 字的非空文本")

    key = fingerprint(row)
    attempt_id = _reserve_attempt(team_id)
    started = time.monotonic()
    code = ExternalAgent(row).probe(question.strip())
    elapsed_ms = round((time.monotonic() - started) * 1000)
    tested_at = datetime.now(timezone.utc).isoformat()
    with db.connect() as conn:
        _ensure_results(conn)
        # 慢请求晚返回时，不得用旧成功覆盖后来发起的失败。
        conn.execute("""
            INSERT INTO agent_test_results
                (team_id, fingerprint, attempt_id, code, elapsed_ms, tested_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(team_id, fingerprint) DO UPDATE SET
                attempt_id=excluded.attempt_id, code=excluded.code,
                elapsed_ms=excluded.elapsed_ms, tested_at=excluded.tested_at
            WHERE excluded.attempt_id > agent_test_results.attempt_id
            """, (team_id, key, attempt_id, code, elapsed_ms, tested_at))
    return _public_result(code, elapsed_ms, tested_at)


# ──────────────────────────────────────────────────────────────
# 演示态三态模拟（与真实机构白名单严格分开，零外发、零模型调用）
# ──────────────────────────────────────────────────────────────


def simulate_demo_state(state: str, *, agency_name: str = "",
                        question: str = "") -> Answer:
    """离线模拟机构答复三态：正常 / 空返回 / 超时，答复带模拟标识。"""
    if state not in DEMO_MODES:
        raise ValueError(f"未知演示态: {state}（仅支持 {'/'.join(DEMO_MODES)}）")
    name = agency_name or DEMO_AGENCY["agency_name"]
    source = f"{SIMULATION_LABEL}：{name}"
    if state == "normal":
        text = (f"{DEMO_SIMULATION_MARKER}{name} 的合成演示答复："
                "仅用于离线三态模拟，非真实机构结论，不代表平台官方背书。")
        return Answer(text, source=source, agency_name=name, is_simulated=True)
    reason = (f"{DEMO_SIMULATION_MARKER}空返回" if state == "empty"
              else f"{DEMO_SIMULATION_MARKER}超时")
    return Answer("", degraded=True, reason=reason, source=source,
                  agency_name=name, is_simulated=True)


def run_demo_simulation() -> dict:
    """一次性返回三态模拟结果；模拟机构绝不进入真实机构白名单。"""
    results = {state: simulate_demo_state(state).to_dict() for state in DEMO_MODES}
    return {
        "is_simulated": True,
        "simulation_label": SIMULATION_LABEL,
        "marker": DEMO_SIMULATION_MARKER,
        "modes": results,
        "demo_agencies": [dict(a) for a in DEMO_AGENCIES],
        "real_agency_whitelist": list(REAL_AGENCY_WHITELIST),
        "separated_from_real": True,
        "per_turn_preview_enabled": PER_TURN_PREVIEW_ENABLED,
    }


def real_agency_whitelist(conn=None) -> list[dict]:
    """真实机构白名单：仅已发布外站智能体且当前配置接入测试通过者，排除演示域。"""
    if conn is None:
        with db.connect() as opened:
            return real_agency_whitelist(opened)
    _ensure_results(conn)
    rows = conn.execute(
        "SELECT a.team_id, a.team_name, a.name, a.endpoint FROM agents a "
        "WHERE a.kind='external' AND a.status='published' AND a.deleted_at IS NULL"
    ).fetchall()
    out = []
    passed = {
        r[0] for r in conn.execute(
            "SELECT fingerprint FROM agent_test_results WHERE code='passed'")
    }
    for row in rows:
        item = dict(row)
        host = (urlsplit(item.get("endpoint") or "").hostname or "").lower()
        if not host or host in DEMO_DOMAINS or host.endswith(".invalid"):
            continue
        if fingerprint(item) not in passed:
            continue
        out.append({"agency_name": item.get("team_name") or item.get("name") or "",
                    "domain": host, "is_simulated": False})
    return out


def is_real_agency_allowed(row: dict, conn=None) -> bool:
    """演示机构或未测通机构不得进入真实外发白名单。"""
    domain = (urlsplit((row or {}).get("endpoint") or "").hostname or "").lower()
    if not domain or domain in DEMO_DOMAINS or domain.endswith(".invalid"):
        return False
    return any(item["domain"] == domain for item in real_agency_whitelist(conn))
