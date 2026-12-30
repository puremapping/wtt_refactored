# PR #17 外部线审查任务书（Issue #8 · 真实路线距离与耗时离线底座）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/17 （`feat/issue-8` → `main`，作者 `weige881`）
- **任务书副本**：`specs/006-city-data-pack/dispatches/EXT-8.md`
- **CI**：**`verify fail`**（run 51934516348，job 160570907376；第 8 步 `Python tests` failure 67s，第 9 步 `Node tests` skipped，构建与其它步骤 success）。日志下载接口需仓库管理员权限，当前无法直接拉原始失败行。
- **文件**：`app/services/itinerary_flow.py`（+5/−0）、新增 `app/services/route_estimate.py`（+89）、`tests/test_itinerary_endpoint.py`（+42/−0）、新增 `tests/test_route_estimate.py`（+71/−0）。全部在 Issue #8 写域内（未改 `test_itinerary_algo.py`，白名单内可选）。PR 自报本地全量 2002 passed / 0 failed。
- **本地参考文件**（工作区 `feat/010-auto-extract` 分支上 `itinerary.py`/`itinerary_flow.py`/`itinerary.py` 路由与本 PR 的基线一致）：`app/services/itinerary.py`、`app/services/itinerary_flow.py`、`app/routers/itinerary.py`、`app/routers/chat.py`。

## Issue #8 验收判据
1. 定义清晰 `RouteProvider` 接口与路段输入输出结构（距离米、耗时秒、来源标记），默认注入假 provider 即可离线运行。
2. 主流程调用失败、超时、非法响应或 provider 缺失时自动降级到现有直线估算，不抛未处理异常、不改变既有行程响应形状。
3. 确定性单测覆盖成功、超时、HTTP 错误、空结果、超长距离、多路段与降级路径，零真实外网、零密钥、零真实模型调用。
4. `/api/chat` 与 `/api/itinerary` 既有契约与 OpenAPI baseline 完全不变，`data/wtt.db` 测试前后不存在或字节不变。

## 实现与 diff 要点
1. `route_estimate.py`：`RouteLeg(origin, destination)`（tuple 经纬度）、`RouteEstimate(distance_m, duration_s, source)`、`RouteProvider(Protocol).estimate(leg, *, timeout_s)`；`straight_line` 用 `itin.haversine` 和 `int(meters/1000*TRAVEL_MINUTES_PER_KM)*60` 秒；`RouteEstimator` 内 `functools.lru_cache(maxsize=cache_size)` 闭包 `lookup(leg)` 调 `provider.estimate` 并校验 `0 < distance_m <= 1_000_000`、`0 < duration_s <= 86_400`、`source` 非空字符串；异常/非法回退 `straight_line`，失败不缓存（lru_cache 只缓存正常返回）。`apply(plan)`：`_lookup is None` 或站点 <2 直接 return；否则 `clock = START_MINUTES + stops[0].duration_min`，逐段 `estimate` + `math.ceil(duration_s/60)` 更新 `arrive`，超 `START_MINUTES + hours*60` deadline 时 `del plan.stops[index:]` 并 break，最后 `plan.total_distance_km = total_km`、`plan.risks.clear(); itin._assess_risks(plan)`。
2. `itinerary_flow.py`：模块级 `route_estimator = RouteEstimator()`（默认 provider=None），在 `build_itinerary` 后、`it.to_dict()` 与 `nar_svc.narrate` 前调 `route_estimator.apply(it)`（仅 +1 行调用）。
3. 新增测试（在 `tests/test_route_estimate.py` 与 `tests/test_itinerary_endpoint.py` 末尾）：缓存方向性/LRU 容量 1 驱逐/逐 provider 隔离、参数化 14 类异常与非法值回退且不污染缓存、混合路段 arrive/total_km/形状、超预算站点剔除、注入 provider 的 `/api/itinerary` 与 `/api/chat` 契约断言（`stops[1].arrive=="10:20"`、`total_distance_km`、持久化 stops 相等）、provider TimeoutError 与未配置默认的响应逐键相等。

## 必答问题（重点！）
1. **静态分析 CI 失败的最可能根因**（结合本地 `app/routers/itinerary.py`、`app/routers/chat.py`、`app/services/itinerary.py:240-282`、`tests/conftest.py` 与本地 fallback LLM 逻辑推断）：
   - 候选 A：`test_injected_routes_preserve_generation_contract` 对 `/api/chat` 的断言 `body["itinerary"]`、`stops[1].arrive=="10:20"` 是否依赖真实/假 LLM 返回 `generate_itinerary` 工具调用，或 `/api/itinerary` 对 `"北京帮我排一天的行程"` 的默认城市/画像是否稳定产生 ≥2 站点。
   - 候选 B：`test_route_timeout_matches_unconfigured_endpoint` 中 `baseline` 与 `degraded` 是否在所有字段（含 `alternatives`、`narrative`、`risks`、`total_distance_km`）都相等（注意 `nar_svc.narrate` 或 `_assess_risks` 的副作用，如 `risks` 字符串含 `total_distance_km` 四舍五入、`alternatives` 或 stop `order` 未重排）。
   - 候选 C：`test_route_estimate.py` 中 `_plan()` 直接构造 `Stop(...)` 与 `Itinerary` 的字段/计算是否与预期不符（例如 `stops[2].arrive` 的字符串拼接公式）。
   - 候选 D：是否触发了其它既有测试（如 `tests/test_itinerary_algo.py`、`tests/test_itinerary_endpoint.py` 原有断言、会话持久化 `itinerary` JSON 对比）失败。
2. **代码正确性/契约风险**（即便 CI 过也要审）：
   - `apply` 重排后站点 `order` 未重编（如果前面站点被删？目前只 `del plan.stops[index:]` 从尾部截断，order 连续，检查是否成立）。
   - `apply` 重算了 `arrive` 和 `total_distance_km` 但没重算 `alternatives`（原 alternatives 基于未删前候选生成，截断后是否符合预期）。
   - `math.ceil(duration_s/60)` 与 `build_itinerary` 的 `int(add_km*TRAVEL_MINUTES_PER_KM)` 在 haversine 回退时是否等价（`straight_line` 已先取整分钟×60，等价）。
   - `itinerary_flow.py` 模块级共享 `route_estimator` 单例：默认 provider=None 无副作用，但多请求并发注入 provider 时（测试 monkeypatch 单例替换）是否有共享状态风险；`lru_cache` 键为 `RouteLeg`（含 tuple）哈希是否稳定。
3. 明确给出建议：是否**打回要求修 CI**，并在 PR 评论中请作者贴出本地完整失败输出（含失败测试名与断言）。

## 回报格式
结论（通过 / 打回 + 逐条判据 + CI 失败根因推断）→ 证据路径（文件:行号）→ 下一步建议。
