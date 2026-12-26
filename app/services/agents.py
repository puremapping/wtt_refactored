#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
文旅局智能体管理（开发页的后端）

设计要点：
  - 智能体**归属团队**（team_id），不是归属个人 —— 一个文旅局多人协作时共享
  - 所有查询强制带 team_id（越权防护，与 sessions 同一套纪律）
  - 暂不接 Coze：external_id 留空。将来接的时候只需填这个字段 + 加同步函数
"""
import uuid
from datetime import datetime
from typing import Optional

from app.core import db
from app.services import agent_testbench
from app.services.agent_protocols import get_protocol
from app.services.agent_runtime import is_valid_endpoint

ENDPOINT_INVALID_MSG = "调用地址仅支持 http/https 且需包含主机名"


def _now():
    return datetime.now().isoformat()


def list_agents(team_id: str) -> list:
    with db.connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM agents WHERE team_id=? AND deleted_at IS NULL "
            "ORDER BY created_at DESC", (team_id,))]
        agent_testbench.attach_status(conn, rows)
    return [_public(r) for r in rows]


def get_agent(agent_id: str, team_id: str) -> Optional[dict]:
    """⚠️ 必须校验归属 —— 不能只按 id 查"""
    with db.connect() as conn:
        r = conn.execute(
            "SELECT * FROM agents WHERE id=? AND team_id=? AND deleted_at IS NULL",
            (agent_id, team_id)).fetchone()
        if not r:
            return None
        row = dict(r)
        agent_testbench.attach_status(conn, [row])
    return _public(row)


def _public(row: dict) -> dict:
    """对外形态：鉴权头脱敏

    `auth` 里是 `Bearer sk-xxx` 这种凭证明文。前端只需要知道「填没填」，
    不需要看到内容 —— 列表页一多，凭证明文就散落在每个渲染分支里了。
    原值仍在库里，转发时由 ExternalAgent 直接读库行，不走这个函数。
    """
    out = dict(row)
    if out.get("auth"):
        out["auth"] = ""                     # 不回传明文
        out["has_auth"] = True
    else:
        out["auth"] = ""
        out["has_auth"] = False
    return out


def create_agent(team_id: str, creator_id: str, name: str,
                 region: str = "", description: str = "",
                 prompt: str = "", kind: str = "builtin",
                 endpoint: str = "", auth: str = "",
                 protocol: str = "generic") -> str:
    """建智能体。

    kind='builtin'  —— 平台内自建，靠 prompt 调 GLM（默认）
    kind='external' —— 外部注册，靠 endpoint 转发（prompt 可空）
    protocol        —— 仅 external 有意义：generic | dify | coze
    """
    if not (name or "").strip():
        raise ValueError("智能体名称不能为空")
    if kind not in ("builtin", "external"):
        raise ValueError(f"未知的智能体类型：{kind}")
    # 非字符串 endpoint（数字/数组/布尔等）按非法地址处理，不得因 AttributeError 变 500
    if endpoint is not None and not isinstance(endpoint, str):
        raise ValueError(ENDPOINT_INVALID_MSG)
    ep = (endpoint or "").strip()
    if kind == "external" and not ep:
        raise ValueError("外部智能体必须填写调用地址")
    if ep and not is_valid_endpoint(ep):
        # 只接受 http/https 且 hostname 非空；错误文本不回显原地址（查询串可能带敏感信息）
        raise ValueError(ENDPOINT_INVALID_MSG)
    auth_text = auth.strip() if isinstance(auth, str) else ""

    proto = (agent_testbench.checked_protocol(protocol) if kind == "external"
             else get_protocol(protocol).key)

    aid = uuid.uuid4().hex[:16]
    now = _now()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO agents "
            "(id,team_id,creator_id,name,region,description,prompt,status,"
            " kind,endpoint,auth,protocol,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (aid, team_id, creator_id, name.strip(), region.strip() or None,
             description.strip() or None, prompt.strip() or None, "draft",
             kind, ep or None, auth_text or None, proto,
             now, now))
    return aid


def update_agent(agent_id: str, team_id: str, **fields) -> bool:
    """更新，只允许改这几个字段

    ⚠️ kind 一旦定了不让改：builtin 和 external 的准入条件不同，
       中途换轨会导致原本合法的记录变成不合法的（比如 external 换回 builtin
       但没填 prompt）。要换轨就删了重建。

    ⚠️ auth 的三态语义（前端依此设计，别改）：
       - 字段**不出现**        → 保持原值（前端留空时的默认行为）
       - 字段出现且非空        → 覆盖
       - 字段出现且为空字符串   → 清空（前端「清除鉴权」勾选框）
    """
    allowed = ("name", "region", "description", "prompt", "endpoint", "auth",
               "protocol")
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return False

    # endpoint 非空时必须是合法 http/https 地址（空串允许，用于清空；发布准入会再拦）
    # 非字符串 endpoint（数字/数组/布尔等）一律判非法，避免 AttributeError → 500
    if "endpoint" in sets:
        ep_val = sets["endpoint"]
        if ep_val is not None and not isinstance(ep_val, str):
            raise ValueError(ENDPOINT_INVALID_MSG)
        if (ep_val or "").strip() and not is_valid_endpoint(ep_val):
            raise ValueError(ENDPOINT_INVALID_MSG)

    # auth 空串 → 存 NULL（库里 empty 和 NULL 都表示「没有」，统一成 NULL）
    if "auth" in sets:
        if not isinstance(sets["auth"], str):
            raise ValueError("鉴权头必须是字符串")
        sets["auth"] = sets["auth"].strip() or None
    if sets.get("region") is not None and not isinstance(sets["region"], str):
        raise ValueError("覆盖地区必须是字符串")

    # protocol 落成已知 key，脏值不写库
    if "protocol" in sets:
        sets["protocol"] = agent_testbench.checked_protocol(sets["protocol"])

    args = list(sets.values()) + [_now(), agent_id, team_id]
    with db.connect() as conn:
        # 在读旧值前取得写锁，防止检查后另一条请求改掉配置或发布状态。
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute(
            "SELECT * FROM agents WHERE id=? AND team_id=? AND deleted_at IS NULL",
            (agent_id, team_id)).fetchone()
        if not current:
            return False
        if current["kind"].strip().lower() == "external" and current["status"] == "published":
            before = dict(current)
            after = {**before, **sets}
            if agent_testbench.fingerprint(before) != agent_testbench.fingerprint(after):
                problems = _publish_problems(after)
                if problems:
                    raise ValueError("、".join(problems))
                agent_testbench.require_pass(conn, after)
        cur = conn.execute(
            "UPDATE agents SET " + ",".join(f"{k}=?" for k in sets) +
            ",updated_at=? WHERE id=? AND team_id=? AND deleted_at IS NULL",
            args)
        return cur.rowcount > 0


def publish_agent(agent_id: str, team_id: str) -> dict:
    """发布。⚠️ 发布前必须过准入检查 —— 否则主智能体没法路由到它，或者路由到了也答不出来

    两条轨的准入条件不同：
      builtin  —— 要 prompt（不然没话术）+ region（不然没法路由）
      external —— 要 endpoint（不然调不动）+ region；prompt 可空（对方自己有人设）
    共同要求：region 必填，这是路由的唯一依据。
    """
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        r = conn.execute(
            "SELECT * FROM agents WHERE id=? AND team_id=? AND deleted_at IS NULL",
            (agent_id, team_id)).fetchone()
        if not r:
            return {"ok": False, "error": "智能体不存在"}
        problems = _publish_problems(dict(r))
        if problems:
            return {"ok": False, "error": "、".join(problems)}
        if r["kind"].strip().lower() == "external":
            try:
                agent_testbench.require_pass(conn, dict(r))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}

        conn.execute("UPDATE agents SET status='published',updated_at=? "
                     "WHERE id=? AND team_id=?", (_now(), agent_id, team_id))
    return {"ok": True}


def _publish_problems(row: dict) -> list:
    """准入检查（纯函数，不碰库 —— 测试可直接调用）"""
    problems = []
    kind = (row.get("kind") or "builtin").strip().lower()

    if not (row.get("region") or "").strip():
        problems.append("缺少覆盖地区（主智能体靠它路由）")

    if kind == "external":
        raw_endpoint = row.get("endpoint")
        if raw_endpoint is None or (isinstance(raw_endpoint, str)
                                    and not raw_endpoint.strip()):
            problems.append("缺少调用地址")
        elif not isinstance(raw_endpoint, str) or not is_valid_endpoint(raw_endpoint):
            # 非字符串脏值安全判为非法，不抛异常、不回显原值
            problems.append(ENDPOINT_INVALID_MSG)
    elif kind == "builtin":
        if not (row.get("prompt") or "").strip():
            problems.append("缺少人设/话术")
    else:
        problems.append(f"未知的智能体类型：{kind}")

    return problems


def delete_agent(agent_id: str, team_id: str) -> bool:
    with db.connect() as conn:
        cur = conn.execute(
            "UPDATE agents SET deleted_at=? WHERE id=? AND team_id=? "
            "AND deleted_at IS NULL", (_now(), agent_id, team_id))
        return cur.rowcount > 0


def published_regions() -> list:
    """所有已发布智能体覆盖的地区（去重，去空）

    给路由层用：城市注册表里没有、但文旅局注册了智能体的地区，
    也要能被用户的提问命中。
    """
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT region FROM agents "
            "WHERE status='published' AND deleted_at IS NULL "
            "AND region IS NOT NULL AND TRIM(region) != ''").fetchall()
    return [r["region"].strip() for r in rows if r["region"]]


def route_agent_by_region(region: str) -> Optional[dict]:
    """主智能体用：按地区找已发布的智能体（返回数据库原始行）

    匹配：region 完全等于，或互相包含（「成都」能匹到「成都市」）

    ⚠️ 多个智能体覆盖同一地区时的选取规则（之前没定，实测踩到）：
       ① 精确匹配优先于互相包含 —— 「成都」选中 region='成都' 的，
          不会因为遍历顺序被 region='成都市' 的抢先
       ② 同级里**最新发布的优先** —— 文旅局发新版换掉旧版，应当立刻生效，
          而不是被库里冲在前面的旧记录顶掉
       加 ORDER BY 之前，选中谁完全看 SQLite 的返回顺序，是不可控的。

    ⚠️ 这是**取数据**。要拿来回答问题的，用 `find_region_agent()` ——
    它返回统一抽象 RegionAgent，两条轨对调用方同形。
    """
    if not region:
        return None
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT a.*, t.name AS team_name FROM agents a "
            "JOIN teams t ON t.id = a.team_id "
            "WHERE a.status='published' AND a.deleted_at IS NULL "
            "ORDER BY a.updated_at DESC, a.created_at DESC").fetchall()

    key = region.strip()
    exact, fuzzy = [], []
    for r in rows:
        rr = (r["region"] or "").strip()
        if not rr:
            continue
        if rr == key:
            exact.append(r)
        elif rr in key or key in rr:
            fuzzy.append(r)

    # rows 已按最新优先排序，两个桶都保持这个顺序
    pick = exact[0] if exact else (fuzzy[0] if fuzzy else None)
    return dict(pick) if pick else None


def find_region_agent(region: str, **kwargs):
    """按地区找已发布智能体，返回**统一抽象**（app/services/agent_runtime.RegionAgent）

    与 route_agent_by_region 的区别：
      - 这个给主对话用，返回值可以直接 `.answer(question)`
      - 数据脏（kind 不认识 / 缺地区）时返回 None，不会把坏对象交出去

    kwargs（llm= / opener=）透传给底层实现，供测试注入。
    """
    from app.services.agent_runtime import build_agent

    row = route_agent_by_region(region)
    if not row:
        return None
    return build_agent(row, **kwargs)
