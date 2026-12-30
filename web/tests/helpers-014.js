// 014 前端呈现离线测试夹具（T004 / P2）
// 覆盖 specs/014-frontend-presentation/data-model.md 六类呈现对象：
// 1) 行程表呈现对象  2) 模式与动作呈现状态  3) 画像文档呈现对象
// 4) 会话级位置呈现对象  5) 证据与视频外链呈现对象  6) 机构授权呈现对象
// 纯离线：无网络、无模型、无外部依赖。可作为模块导入，也可直接运行自检：
//   node web/tests/helpers-014.js

import { pathToFileURL } from 'node:url';

export const ISO_FUTURE = '2099-12-31T23:59:59Z';
export const ISO_PAST = '2020-01-01T00:00:00Z';
export const NOW_REF = Date.parse('2026-12-30T00:00:00Z');

// ---------------------------------------------------------------------------
// 通用校验小工具
// ---------------------------------------------------------------------------

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const isStr = (v) => typeof v === 'string' && v.trim().length > 0;
const isIsoDate = (v) => typeof v === 'string' && !Number.isNaN(Date.parse(v));

function result(errors) {
  return { valid: errors.length === 0, errors };
}

// ---------------------------------------------------------------------------
// 1. 行程表呈现对象
// ---------------------------------------------------------------------------

export function makeStop(overrides = {}) {
  return {
    name: '宽窄巷子',
    city: '成都',
    order: 1,
    estimated_minutes: 90,
    indoor_outdoor: 'outdoor',
    ...overrides,
  };
}

export function makeItineraryPresentation(overrides = {}) {
  return {
    session_id: 'sess-014-demo',
    city: '成都',
    stops: [
      makeStop({ name: '宽窄巷子', order: 1, estimated_minutes: 90 }),
      makeStop({ name: '成都博物馆', order: 2, estimated_minutes: 120, indoor_outdoor: 'indoor' }),
    ],
    time_basis: { kind: 'reference', label: '用时参考', source: 'route_estimate' },
    user_overrides: [
      { kind: 'reorder', target: '宽窄巷子', before: '1', after: '2', at: '2026-12-30T09:10:00Z' },
      { kind: 'reorder', target: '宽窄巷子', before: '2', after: '1', at: '2026-12-30T09:12:00Z' },
    ],
    assumptions: [
      { text: '假设出行时段为上午 9 点开始', editable: true, status: 'assumption' },
    ],
    weather_backup: {
      summary: '午后有雨，室内备选',
      adopted: false,
      stops: [makeStop({ name: '四川博物院', order: 1, indoor_outdoor: 'indoor' })],
    },
    ...overrides,
  };
}

export function validateItineraryPresentation(obj) {
  const errors = [];
  if (!isObj(obj)) return result(['行程表呈现对象必须为对象']);
  if (!isStr(obj.city)) errors.push('city 必填且为非空字符串');
  if (!Array.isArray(obj.stops) || obj.stops.length === 0) {
    errors.push('stops 必须为非空有序列表');
  } else {
    const names = new Set();
    obj.stops.forEach((s, i) => {
      if (!isObj(s)) { errors.push(`stops[${i}] 必须为对象`); return; }
      if (!isStr(s.name)) errors.push(`stops[${i}].name 必填`);
      if (!isStr(s.city)) errors.push(`stops[${i}].city 必填`);
      if (s.city !== obj.city) errors.push(`stops[${i}].city 与 city 不一致（防跨城串数据）`);
      if (s.order !== i + 1) errors.push(`stops[${i}].order 必须为连续正整数`);
      if (typeof s.estimated_minutes !== 'number' || !(s.estimated_minutes > 0)) {
        errors.push(`stops[${i}].estimated_minutes 必须为正数`);
      }
      if (!['indoor', 'outdoor', 'mixed'].includes(s.indoor_outdoor)) {
        errors.push(`stops[${i}].indoor_outdoor 非法`);
      }
      const key = `${s.name}|${s.city}`;
      if (names.has(key)) errors.push(`stops 存在重复 (名称, 城市): ${key}`);
      names.add(key);
    });
  }
  const tb = obj.time_basis;
  if (!isObj(tb)) errors.push('time_basis 必须为对象');
  else {
    if (!['reference', 'precise'].includes(tb.kind)) errors.push('time_basis.kind 非法');
    if (!isStr(tb.label)) errors.push('time_basis.label 必填');
    if (tb.kind === 'precise') {
      if (!isStr(tb.source)) errors.push('精准路线必须显式标注 time_basis.source');
      if (!isStr(tb.marker)) errors.push('精准路线必须显式标注 time_basis.marker');
    }
    if (tb.kind === 'reference' && typeof tb.label === 'string' && tb.label.includes('精准')) {
      errors.push('参考值不得冒充精准导航');
    }
  }
  if (!Array.isArray(obj.user_overrides)) errors.push('user_overrides 必须为数组');
  else {
    obj.user_overrides.forEach((o, i) => {
      if (!isObj(o)) { errors.push(`user_overrides[${i}] 必须为对象`); return; }
      if (!['reorder', 'swap_stop', 'duration', 'regenerate'].includes(o.kind)) {
        errors.push(`user_overrides[${i}].kind 非法`);
      }
      if (!isStr(o.target)) errors.push(`user_overrides[${i}].target 必填`);
      if (!('before' in o) || !('after' in o)) errors.push(`user_overrides[${i}] 需含 before/after`);
      if (!isIsoDate(o.at)) errors.push(`user_overrides[${i}].at 必须为合法时间`);
    });
  }
  if (!Array.isArray(obj.assumptions)) errors.push('assumptions 必须为数组');
  else {
    obj.assumptions.forEach((a, i) => {
      if (!isObj(a) || !isStr(a.text)) errors.push(`assumptions[${i}].text 必填`);
      else if (a.status !== 'assumption') errors.push(`assumptions[${i}] 不得伪装成已确认事实`);
    });
  }
  if (obj.weather_backup !== null && obj.weather_backup !== undefined) {
    const wb = obj.weather_backup;
    if (!isObj(wb)) errors.push('weather_backup 必须为对象或 null');
    else {
      if (typeof wb.adopted !== 'boolean') errors.push('weather_backup.adopted 必须为布尔值');
      if (!Array.isArray(wb.stops) || wb.stops.length === 0) {
        errors.push('weather_backup.stops 必须为非空预览列表');
      }
      if (wb.adopted === true && !isIsoDate(wb.adopted_at)) {
        errors.push('weather_backup 采纳后必须记录 adopted_at');
      }
    }
  }
  return result(errors);
}

// 同级强意图取时间更近者（data-model「同级取时间更近者」）
export function latestOverride(overrides, kind, target) {
  const list = (overrides || []).filter((o) => o.kind === kind && o.target === target);
  if (!list.length) return null;
  return list.reduce((a, b) => (Date.parse(b.at) >= Date.parse(a.at) ? b : a));
}

// 拖拽改序后按 (名称, 城市) 回传，不串跨城同名
export function reorderPayload(stops, from, to, at) {
  const next = stops.slice();
  const [moved] = next.splice(from, 1);
  next.splice(to, 0, moved);
  return {
    stops: next.map((s, i) => ({ name: s.name, city: s.city, order: i + 1 })),
    override: {
      kind: 'reorder',
      target: moved.name,
      before: JSON.stringify({ name: moved.name, city: moved.city, order: from + 1 }),
      after: JSON.stringify({ name: moved.name, city: moved.city, order: to + 1 }),
      at,
    },
  };
}

// ---------------------------------------------------------------------------
// 2. 模式与动作呈现状态
// ---------------------------------------------------------------------------

export function makeModeActionState(overrides = {}) {
  return {
    mode: 'non_task_chat',
    action_result: { status: 'not_executed', action: 'itinerary.reorder', reason: '非任务式聊天，未发起行程动作' },
    needs_confirmation: null,
    ...overrides,
  };
}

export function validateModeActionState(obj) {
  const errors = [];
  if (!isObj(obj)) return result(['模式与动作呈现状态必须为对象']);
  // 缺模式判断允许（不把缺模式显示为错误）
  if (obj.mode !== undefined && obj.mode !== null) {
    if (!['non_task_chat', 'task_recommendation'].includes(obj.mode)) {
      errors.push('mode 非法');
    }
  }
  const ar = obj.action_result;
  if (!isObj(ar)) errors.push('action_result 必须为对象');
  else {
    if (!['executed', 'pending_confirmation', 'not_executed'].includes(ar.status)) {
      errors.push('action_result.status 非法');
    }
    if (!isStr(ar.action)) errors.push('action_result.action 必填');
    if (ar.status === 'not_executed' && !isStr(ar.reason)) {
      errors.push('未执行必须给出原因');
    }
    if (ar.status === 'pending_confirmation' && !isStr(ar.description)) {
      errors.push('待确认必须附待确认动作描述');
    }
  }
  const nc = obj.needs_confirmation;
  if (nc !== null && nc !== undefined) {
    if (!isObj(nc)) errors.push('needs_confirmation 必须为对象或 null');
    else {
      if (nc.required !== true) errors.push('needs_confirmation.required 必须为 true');
      if (!isStr(nc.action_description)) errors.push('needs_confirmation.action_description 必须附待确认动作描述');
      if (!isStr(nc.overridden_intent)) errors.push('needs_confirmation.overridden_intent 必须说明被覆盖的强意图');
    }
  }
  if (ar && ar.status === 'pending_confirmation' && !isObj(nc)) {
    errors.push('待确认动作必须同时给出 needs_confirmation');
  }
  return result(errors);
}

// ---------------------------------------------------------------------------
// 3. 画像文档呈现对象
// ---------------------------------------------------------------------------

export function makeProfileDocPresentation(overrides = {}) {
  return {
    profile_doc: {
      title: '旅行画像',
      sections: [
        { heading: '偏好', content: '喜欢博物馆与步行街区' },
        { heading: '忌口', content: '不吃香菜' },
      ],
    },
    edit_log: [
      { field: '偏好', before: '喜欢博物馆', after: '喜欢博物馆与步行街区', edited_at: '2026-12-30T08:00:00Z' },
    ],
    strong_intent_constraints: [
      { constraint: '不要记香菜以外的口味偏好', created_at: '2026-12-30T08:01:00Z' },
    ],
    auto_write_state: { user_enabled: true, global_enabled: true, effective_enabled: true },
    ...overrides,
  };
}

export function validateProfileDocPresentation(obj) {
  const errors = [];
  if (!isObj(obj)) return result(['画像文档呈现对象必须为对象']);
  const pd = obj.profile_doc;
  if (!isObj(pd) || !isStr(pd.title) || !Array.isArray(pd.sections) || pd.sections.length === 0) {
    errors.push('profile_doc 必须为单一结构化文档（title + 非空 sections）');
  } else {
    pd.sections.forEach((s, i) => {
      if (!isObj(s) || !isStr(s.heading) || typeof s.content !== 'string') {
        errors.push(`profile_doc.sections[${i}] 需含 heading/content`);
      }
    });
  }
  if (!Array.isArray(obj.edit_log)) errors.push('edit_log 必须为数组');
  else {
    obj.edit_log.forEach((e, i) => {
      if (!isObj(e)) { errors.push(`edit_log[${i}] 必须为对象`); return; }
      if (!isStr(e.field)) errors.push(`edit_log[${i}].field 必填`);
      if (!('before' in e) || !('after' in e)) errors.push(`edit_log[${i}] 需含改前改后`);
      if (!isIsoDate(e.edited_at)) errors.push(`edit_log[${i}].edited_at 必须为合法时间`);
    });
  }
  if (!Array.isArray(obj.strong_intent_constraints)) {
    errors.push('strong_intent_constraints 必须为数组');
  } else {
    obj.strong_intent_constraints.forEach((c, i) => {
      if (!isObj(c) || !isStr(c.constraint)) {
        errors.push(`strong_intent_constraints[${i}].constraint 必填`);
      }
    });
  }
  const aw = obj.auto_write_state;
  if (!isObj(aw)) errors.push('auto_write_state 必须为对象');
  else {
    for (const k of ['user_enabled', 'global_enabled', 'effective_enabled']) {
      if (typeof aw[k] !== 'boolean') errors.push(`auto_write_state.${k} 必须为布尔值`);
    }
    if (typeof aw.user_enabled === 'boolean' && typeof aw.global_enabled === 'boolean'
      && aw.effective_enabled !== (aw.user_enabled && aw.global_enabled)) {
      errors.push('auto_write_state.effective_enabled 必须等于 user_enabled && global_enabled（总闸关闭如实显示）');
    }
  }
  return result(errors);
}

// 局部编辑只记录改前改后，不把整篇画像送入模型
export function buildProfileEditPayload(edit) {
  return {
    field: edit.field,
    before: edit.before,
    after: edit.after,
    edited_at: edit.edited_at,
  };
}

// ---------------------------------------------------------------------------
// 4. 会话级位置呈现对象
// ---------------------------------------------------------------------------

export function makeLocationPresentation(overrides = {}) {
  return {
    coordinates: { lat: 30.6586, lon: 104.0648 },
    source: 'optional_location_grant',
    consent_expires_at: ISO_FUTURE,
    ...overrides,
  };
}

export function validateLocationPresentation(obj, now = NOW_REF) {
  const errors = [];
  if (!isObj(obj)) return result(['会话级位置呈现对象必须为对象']);
  const c = obj.coordinates;
  if (!isObj(c)) errors.push('coordinates 必须为对象');
  else {
    if (typeof c.lat !== 'number' || c.lat < -90 || c.lat > 90) errors.push('coordinates.lat 超出范围');
    if (typeof c.lon !== 'number' || c.lon < -180 || c.lon > 180) errors.push('coordinates.lon 超出范围');
  }
  if (!['manual_input', 'optional_location_grant'].includes(obj.source)) {
    errors.push('source 仅允许 manual_input / optional_location_grant');
  }
  if (obj.source === 'optional_location_grant') {
    if (!isIsoDate(obj.consent_expires_at)) {
      errors.push('optional_location_grant 必须给出 consent_expires_at');
    } else if (Date.parse(obj.consent_expires_at) <= now) {
      errors.push('授权已过期，不再复用旧坐标');
    }
  } else if (obj.consent_expires_at !== null && obj.consent_expires_at !== undefined && !isIsoDate(obj.consent_expires_at)) {
    errors.push('consent_expires_at 若非空必须为合法时间');
  }
  return result(errors);
}

export function isLocationUsable(obj, now = NOW_REF) {
  if (!obj || !obj.coordinates) return false;
  return validateLocationPresentation(obj, now).valid;
}

// ---------------------------------------------------------------------------
// 5. 证据与视频外链呈现对象
// ---------------------------------------------------------------------------

export function makeCitation(overrides = {}) {
  return {
    source_name: '成都市文化广电旅游局公开名录',
    source_time: '2026-10-29',
    source_ref: '公开名录 2026 版第 12 条',
    source_url: 'https://example.com/attractions/12',
    subjectivity: 'objective',
    credibility: 'high',
    is_demo: false,
    cross_validation_status: 'consistent',
    ...overrides,
  };
}

export function makeVideoLink(overrides = {}) {
  return {
    url: 'https://video.example.com/watch/123',
    platform: 'example_video',
    material_type: 'subjective_experience',
    ...overrides,
  };
}

export function makeEvidencePresentation(overrides = {}) {
  return {
    citations: [
      makeCitation(),
      makeCitation({
        source_name: '游客口碑聚合（演示）',
        source_time: '2026-12-01',
        source_ref: '平台公开评分聚合',
        source_url: 'https://example.com/reviews/summary',
        subjectivity: 'subjective',
        credibility: 'medium',
        is_demo: true,
        cross_validation_status: 'divergent',
      }),
    ],
    platform_aggregate: {
      score: 4.6,
      scale: 5,
      basis: '公开评分聚合',
      subjectivity: 'subjective',
      official: false,
    },
    video_links: [makeVideoLink()],
    ...overrides,
  };
}

export function validateEvidencePresentation(obj) {
  const errors = [];
  if (!isObj(obj)) return result(['证据与视频外链呈现对象必须为对象']);
  if (!Array.isArray(obj.citations) || obj.citations.length === 0) {
    errors.push('citations 必须为非空数组');
  } else {
    obj.citations.forEach((c, i) => {
      if (!isObj(c)) { errors.push(`citations[${i}] 必须为对象`); return; }
      if (!isStr(c.source_name)) errors.push(`citations[${i}].source_name 必填`);
      if (!isIsoDate(c.source_time)) errors.push(`citations[${i}].source_time 必须为合法时间`);
      if (!isStr(c.source_ref) && !isStr(c.source_url)) {
        errors.push(`citations[${i}] 链接与出处说明至少一项非空`);
      }
      if (!['objective', 'subjective'].includes(c.subjectivity)) {
        errors.push(`citations[${i}].subjectivity 仅允许 objective/subjective`);
      }
      if (!['high', 'medium', 'low'].includes(c.credibility)) {
        errors.push(`citations[${i}].credibility 非法`);
      }
      if (typeof c.is_demo !== 'boolean') errors.push(`citations[${i}].is_demo 必须为布尔值`);
      if (!['consistent', 'conflicting', 'divergent', 'single_source', 'empty'].includes(c.cross_validation_status)) {
        errors.push(`citations[${i}].cross_validation_status 非法`);
      }
      if (c.source_url && !/^https?:\/\//i.test(c.source_url)) {
        errors.push(`citations[${i}].source_url 仅允许 http(s) 外链`);
      }
    });
  }
  const pa = obj.platform_aggregate;
  if (pa !== null && pa !== undefined) {
    if (!isObj(pa)) errors.push('platform_aggregate 必须为对象或 null');
    else {
      if (typeof pa.score !== 'number') errors.push('platform_aggregate.score 必须为数字');
      if (pa.subjectivity !== 'subjective') errors.push('platform_aggregate 必须标注为主观口碑');
      if (pa.official !== false) errors.push('platform_aggregate 不得混成官方结论');
      if (!isStr(pa.basis)) errors.push('platform_aggregate.basis 必填');
    }
  }
  if (!Array.isArray(obj.video_links)) errors.push('video_links 必须为数组');
  else {
    obj.video_links.forEach((v, i) => {
      if (!isObj(v)) { errors.push(`video_links[${i}] 必须为对象`); return; }
      if (!isStr(v.url) || !/^https?:\/\//i.test(v.url)) {
        errors.push(`video_links[${i}].url 仅允许合法 http(s) 外链`);
      }
      if (!isStr(v.platform)) errors.push(`video_links[${i}].platform 必填`);
      if (v.material_type !== 'subjective_experience') {
        errors.push(`video_links[${i}].material_type 必须标注 subjective_experience`);
      }
      if ('embedded' in v && v.embedded !== false) errors.push(`video_links[${i}] 不得嵌入播放`);
      if ('fetched' in v && v.fetched !== false) errors.push(`video_links[${i}] 不得抓取内容`);
    });
  }
  return result(errors);
}

// ---------------------------------------------------------------------------
// 6. 机构授权呈现对象
// ---------------------------------------------------------------------------

export const PERSONAL_DATA_WHITELIST = Object.freeze([
  'destination',
  'travel_dates',
  'party_size',
  'interests',
  'budget_level',
]);

export function makeAgencyAuthPresentation(overrides = {}) {
  return {
    agency_name: '成都市文旅公共服务平台',
    deployer: '演示部署方',
    domain: 'agency.example.org',
    trust_decision: null,
    personal_data_opt_in: false,
    shared_fields: [],
    privacy_notice_url: 'https://agency.example.org/privacy',
    consent_expires_at: ISO_FUTURE,
    ...overrides,
  };
}

export function validateAgencyAuthPresentation(obj) {
  const errors = [];
  if (!isObj(obj)) return result(['机构授权呈现对象必须为对象']);
  for (const k of ['agency_name', 'deployer']) {
    if (!isStr(obj[k])) errors.push(`${k} 必填`);
  }
  if (!isStr(obj.domain) || !/^[a-z0-9-]+(\.[a-z0-9-]+)+$/i.test(obj.domain)) {
    errors.push('domain 必须为域名级部署位置（不含协议、端口、路径或凭证）');
  }
  if (![null, undefined, 'accepted', 'rejected'].includes(obj.trust_decision)) {
    errors.push('trust_decision 仅允许 accepted / rejected');
  }
  if (typeof obj.personal_data_opt_in !== 'boolean') {
    errors.push('personal_data_opt_in 必须为布尔值');
  }
  if (obj.personal_data_opt_in === true) {
    const fields = obj.shared_fields;
    if (!Array.isArray(fields) || fields.length === 0) {
      errors.push('勾选个性化数据时必须给出白名单 shared_fields');
    } else {
      for (const f of fields) {
        if (!PERSONAL_DATA_WHITELIST.includes(f)) {
          errors.push(`shared_fields 含非白名单字段: ${f}`);
        }
      }
    }
    for (const forbidden of ['profile_doc', 'raw_chat', 'edit_log']) {
      if (fields && fields.includes(forbidden)) {
        errors.push(`不得发送 ${forbidden}`);
      }
    }
  }
  if (!isIsoDate(obj.consent_expires_at)) {
    errors.push('consent_expires_at 必须为合法时间');
  }
  return result(errors);
}

// ---------------------------------------------------------------------------
// 合法 / 非法样例集合（六类实体，字段名与 data-model 一致）
// ---------------------------------------------------------------------------

export const fixtures = {
  itinerary: {
    valid: [
      {
        name: '手动改序后的已生成行程',
        value: makeItineraryPresentation(),
      },
      {
        name: '精准路线显式标注来源',
        value: makeItineraryPresentation({
          time_basis: { kind: 'precise', label: '精准路线', source: 'amap', marker: 'amap_route_v1' },
        }),
      },
      {
        name: '采纳雨天备选并记录时间',
        value: makeItineraryPresentation({
          weather_backup: {
            summary: '午后有雨',
            adopted: true,
            adopted_at: '2026-12-30T10:00:00Z',
            stops: [makeStop({ name: '四川博物院', order: 1, indoor_outdoor: 'indoor' })],
          },
        }),
      },
    ],
    invalid: [
      {
        name: '站点城市与行程城市不一致（跨城串数据）',
        value: makeItineraryPresentation({
          stops: [makeStop({ name: '宽窄巷子', city: '重庆', order: 1 })],
        }),
        expectError: '与 city 不一致',
      },
      {
        name: '站序非连续正整数',
        value: makeItineraryPresentation({
          stops: [makeStop({ name: 'A', order: 2 }), makeStop({ name: 'B', order: 2 })],
        }),
        expectError: 'order',
      },
      {
        name: '参考值冒充精准导航',
        value: makeItineraryPresentation({
          time_basis: { kind: 'reference', label: '精准导航', source: 'route_estimate' },
        }),
        expectError: '参考值不得冒充精准导航',
      },
      {
        name: '精准路线缺来源标识',
        value: makeItineraryPresentation({
          time_basis: { kind: 'precise', label: '精准路线' },
        }),
        expectError: 'source',
      },
      {
        name: '假设伪装成已确认事实',
        value: makeItineraryPresentation({
          assumptions: [{ text: '用户上午 9 点出发', editable: true, status: 'confirmed_fact' }],
        }),
        expectError: '不得伪装成已确认事实',
      },
      {
        name: '手动强意图缺时间戳',
        value: makeItineraryPresentation({
          user_overrides: [{ kind: 'reorder', target: '宽窄巷子', before: '1', after: '2' }],
        }),
        expectError: 'at',
      },
    ],
  },
  modeAction: {
    valid: [
      { name: '普通聊天（未执行并说明原因）', value: makeModeActionState() },
      {
        name: '缺模式字段不视为错误',
        value: makeModeActionState({ mode: null }),
      },
      {
        name: '模型覆盖强意图时待用户确认',
        value: makeModeActionState({
          mode: 'task_recommendation',
          action_result: {
            status: 'pending_confirmation',
            action: 'itinerary.reorder',
            description: '将成都博物馆提前到第 1 站',
          },
          needs_confirmation: {
            required: true,
            action_description: '将成都博物馆提前到第 1 站',
            overridden_intent: '用户手动将宽窄巷子排在第 1 站',
          },
        }),
      },
    ],
    invalid: [
      {
        name: '未执行但无原因',
        value: makeModeActionState({
          action_result: { status: 'not_executed', action: 'itinerary.reorder' },
        }),
        expectError: '原因',
      },
      {
        name: '待确认缺 needs_confirmation',
        value: makeModeActionState({
          action_result: { status: 'pending_confirmation', action: 'itinerary.reorder', description: '改序' },
          needs_confirmation: null,
        }),
        expectError: 'needs_confirmation',
      },
      {
        name: 'needs_confirmation 缺动作描述',
        value: makeModeActionState({
          mode: 'task_recommendation',
          action_result: { status: 'pending_confirmation', action: 'itinerary.reorder', description: '改序' },
          needs_confirmation: { required: true },
        }),
        expectError: 'action_description',
      },
      {
        name: 'mode 非法值',
        value: makeModeActionState({ mode: 'unknown_mode' }),
        expectError: 'mode',
      },
    ],
  },
  profileDoc: {
    valid: [
      { name: '完整画像文档与编辑记录', value: makeProfileDocPresentation() },
      {
        name: '总闸关闭时 effective_enabled 如实为 false',
        value: makeProfileDocPresentation({
          auto_write_state: { user_enabled: true, global_enabled: false, effective_enabled: false },
        }),
      },
    ],
    invalid: [
      {
        name: '总闸关闭但 effective 仍为 true（误导）',
        value: makeProfileDocPresentation({
          auto_write_state: { user_enabled: true, global_enabled: false, effective_enabled: true },
        }),
        expectError: 'effective_enabled',
      },
      {
        name: '编辑记录缺时间',
        value: makeProfileDocPresentation({
          edit_log: [{ field: '偏好', before: 'a', after: 'b' }],
        }),
        expectError: 'edited_at',
      },
      {
        name: '画像文档不是结构化小标题文档',
        value: makeProfileDocPresentation({
          profile_doc: '纯文本一整段，不是结构化文档',
        }),
        expectError: 'profile_doc',
      },
      {
        name: '强意图约束缺 constraint',
        value: makeProfileDocPresentation({ strong_intent_constraints: [{ created_at: '2026-12-30T08:00:00Z' }] }),
        expectError: 'constraint',
      },
    ],
  },
  location: {
    valid: [
      {
        name: '手动输入会话级坐标',
        value: makeLocationPresentation({
          source: 'manual_input',
          consent_expires_at: null,
        }),
      },
      { name: '可选定位授权未过期', value: makeLocationPresentation() },
      {
        name: '已清空位置（无坐标）',
        value: { coordinates: null, source: null, consent_expires_at: null },
        skipValidation: true,
      },
    ],
    invalid: [
      {
        name: '坐标越界',
        value: makeLocationPresentation({ coordinates: { lat: 200, lon: 104 } }),
        expectError: 'lat',
      },
      {
        name: '来源非法',
        value: makeLocationPresentation({ source: 'always_on_gps' }),
        expectError: 'source',
      },
      {
        name: '定位授权缺有效期',
        value: makeLocationPresentation({ consent_expires_at: null }),
        expectError: 'consent_expires_at',
      },
      {
        name: '定位授权已过期',
        value: makeLocationPresentation({ consent_expires_at: ISO_PAST }),
        expectError: '已过期',
      },
    ],
  },
  evidence: {
    valid: [
      { name: '客观与主观来源并列 + 平台聚合 + 视频外链', value: makeEvidencePresentation() },
      {
        name: '冲突双方并列',
        value: makeEvidencePresentation({
          citations: [
            makeCitation({ cross_validation_status: 'consistent', source_name: '来源甲' }),
            makeCitation({ cross_validation_status: 'conflicting', source_name: '来源乙' }),
          ],
        }),
      },
      {
        name: '无不实聚合与视频外链',
        value: makeEvidencePresentation({ platform_aggregate: null, video_links: [] }),
      },
    ],
    invalid: [
      {
        name: '平台聚合冒充官方结论',
        value: makeEvidencePresentation({
          platform_aggregate: { score: 4.6, scale: 5, basis: '公开评分聚合', subjectivity: 'subjective', official: true },
        }),
        expectError: '官方结论',
      },
      {
        name: '来源缺出处与链接',
        value: makeEvidencePresentation({
          citations: [makeCitation({ source_ref: '', source_url: '' })],
        }),
        expectError: '至少一项非空',
      },
      {
        name: '视频外链非法协议',
        value: makeEvidencePresentation({
          video_links: [makeVideoLink({ url: 'javascript:alert(1)' })],
        }),
        expectError: 'http(s)',
      },
      {
        name: '视频被嵌入播放',
        value: makeEvidencePresentation({
          video_links: [makeVideoLink({ embedded: true })],
        }),
        expectError: '不得嵌入',
      },
      {
        name: '演示标识缺失',
        value: makeEvidencePresentation({ citations: [{ ...makeCitation(), is_demo: 'yes' }] }),
        expectError: 'is_demo',
      },
    ],
  },
  agencyAuth: {
    valid: [
      { name: '首次授权展示（未决定、默认不勾选）', value: makeAgencyAuthPresentation() },
      {
        name: '接受且不附带个性化数据',
        value: makeAgencyAuthPresentation({ trust_decision: 'accepted', personal_data_opt_in: false }),
      },
      {
        name: '拒绝即强意图',
        value: makeAgencyAuthPresentation({ trust_decision: 'rejected' }),
      },
      {
        name: '勾选仅附带白名单结构化字段',
        value: makeAgencyAuthPresentation({
          trust_decision: 'accepted',
          personal_data_opt_in: true,
          shared_fields: ['destination', 'travel_dates'],
        }),
      },
    ],
    invalid: [
      {
        name: 'domain 暴露完整内部地址',
        value: makeAgencyAuthPresentation({ domain: 'https://internal.local:8443/agency/api' }),
        expectError: 'domain',
      },
      {
        name: 'trust_decision 非法值',
        value: makeAgencyAuthPresentation({ trust_decision: 'maybe' }),
        expectError: 'trust_decision',
      },
      {
        name: '勾选个性化数据发送非白名单字段',
        value: makeAgencyAuthPresentation({
          personal_data_opt_in: true,
          shared_fields: ['destination', 'profile_doc'],
        }),
        expectError: '白名单',
      },
      {
        name: '勾选但未提供 shared_fields',
        value: makeAgencyAuthPresentation({ personal_data_opt_in: true, shared_fields: [] }),
        expectError: 'shared_fields',
      },
      {
        name: '授权缺有效期',
        value: makeAgencyAuthPresentation({ consent_expires_at: null }),
        expectError: 'consent_expires_at',
      },
    ],
  },
};

// ---------------------------------------------------------------------------
// 离线 DOM / 事件夹具（极简假 DOM，不依赖 jsdom）
// ---------------------------------------------------------------------------

class FakeClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set((this.el.getAttribute('class') || '').split(/\s+/).filter(Boolean)); }
  _save(set) { this.el.setAttribute('class', [...set].join(' ')); }
  add(...names) { const s = this._set(); names.forEach((n) => s.add(n)); this._save(s); }
  remove(...names) { const s = this._set(); names.forEach((n) => s.delete(n)); this._save(s); }
  contains(n) { return this._set().has(n); }
}

export function createFakeElement(tag, options = {}) {
  const el = {
    tagName: String(tag).toUpperCase(),
    attributes: new Map(),
    children: [],
    parentNode: null,
    textContent: options.text ?? '',
    innerHTML: '',
    dataset: {},
    style: {},
    listeners: new Map(),
    getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; },
    setAttribute(name, value) { this.attributes.set(String(name), String(value)); },
    removeAttribute(name) { this.attributes.delete(name); },
    appendChild(child) {
      if (child.parentNode) {
        const idx = child.parentNode.children.indexOf(child);
        if (idx >= 0) child.parentNode.children.splice(idx, 1);
      }
      child.parentNode = this;
      this.children.push(child);
      return child;
    },
    addEventListener(type, fn) {
      if (!this.listeners.has(type)) this.listeners.set(type, new Set());
      this.listeners.get(type).add(fn);
    },
    removeEventListener(type, fn) {
      this.listeners.get(type)?.delete(fn);
    },
    dispatchEvent(event) {
      const evt = { type: event.type, target: this, currentTarget: this, detail: event.detail, defaultPrevented: false,
        preventDefault() { this.defaultPrevented = true; } };
      for (const fn of this.listeners.get(evt.type) || []) fn(evt);
      return !evt.defaultPrevented;
    },
    click() { this.dispatchEvent({ type: 'click' }); },
    querySelectorAll(selector) {
      const out = [];
      const match = (node) => {
        if (selector.startsWith('.')) return node.classList.contains(selector.slice(1));
        if (selector.startsWith('#')) return node.getAttribute('id') === selector.slice(1);
        if (selector.startsWith('[')) {
          const m = selector.match(/^\[([^=\]]+)(?:="([^"]*)")?\]$/);
          if (!m) return false;
          const val = node.getAttribute(m[1]);
          return m[2] === undefined ? val !== null : val === m[2];
        }
        return node.tagName === selector.toUpperCase();
      };
      const walk = (n) => {
        for (const c of n.children) {
          if (match(c)) out.push(c);
          walk(c);
        }
      };
      walk(this);
      return out;
    },
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; },
  };
  el.classList = new FakeClassList(el);
  if (options.id) el.setAttribute('id', options.id);
  if (options.className) el.setAttribute('class', options.className);
  if (options.attrs) Object.entries(options.attrs).forEach(([k, v]) => el.setAttribute(k, v));
  if (options.dataset) Object.assign(el.dataset, options.dataset);
  return el;
}

export function createFakeDom() {
  const body = createFakeElement('body');
  const events = [];
  const doc = {
    body,
    events,
    createElement(tag, options) {
      const el = createFakeElement(tag, options);
      const orig = el.dispatchEvent.bind(el);
      el.dispatchEvent = (event) => {
        events.push({ type: event.type, tag: el.tagName, id: el.getAttribute('id'), detail: event.detail });
        return orig(event);
      };
      return el;
    },
    getElementById(id) {
      return body.querySelector(`#${id}`);
    },
    querySelector(selector) { return body.querySelector(selector); },
    querySelectorAll(selector) { return body.querySelectorAll(selector); },
  };
  return doc;
}

// ---------------------------------------------------------------------------
// 离线假后端（fetch 桩，无真实网络）
// ---------------------------------------------------------------------------

export class FakeResponse {
  constructor(payload, { status = 200, headers = {} } = {}) {
    this.status = status;
    this.ok = status >= 200 && status < 300;
    this.headers = headers;
    this._payload = payload;
  }
  async json() { return JSON.parse(JSON.stringify(this._payload)); }
  async text() { return typeof this._payload === 'string' ? this._payload : JSON.stringify(this._payload); }
}

export const fakeBackendRoutes = Object.freeze({
  'POST /api/itinerary/generate': () => makeItineraryPresentation(),
  'POST /api/itinerary/modify': () => ({
    session_id: 'sess-014-demo',
    narrative: '已按你的雨天备选调整。',
    city: '成都',
    stops: makeItineraryPresentation().stops,
    action_result: { status: 'executed', action: 'itinerary.modify' },
    needs_confirmation: null,
  }),
  'POST /api/chat': () => ({
    mode: 'non_task_chat',
    reply: '好的，已了解你的偏好。',
    action_result: { status: 'not_executed', action: 'itinerary.reorder', reason: '非任务式聊天' },
  }),
  'GET /api/me/profile-doc': () => makeProfileDocPresentation(),
  'GET /api/weather': () => ({
    city: '成都',
    weather_context: { summary: '午后有阵雨', backup_available: true },
    degraded: false,
  }),
  'GET /api/agency/auth': () => makeAgencyAuthPresentation(),
});

/**
 * 安装离线 fetch 桩。仅命中给定路由，未命中直接返回 404，不发起真实网络请求。
 * @returns {{ calls: Array<{method:string,url:string,body:any}>, restore: () => void, fetch: Function }}
 */
export function installOfflineFetch(routes = fakeBackendRoutes, target = globalThis) {
  const calls = [];
  const previous = target.fetch;
  const fetchImpl = async (url, init = {}) => {
    const method = String(init.method || 'GET').toUpperCase();
    const body = init.body ? (typeof init.body === 'string' ? safeJson(init.body) : init.body) : null;
    calls.push({ method, url: String(url), body });
    const key = `${method} ${String(url).split('?')[0]}`;
    const handler = routes[key];
    if (!handler) return new FakeResponse({ detail: 'offline stub: route not found' }, { status: 404 });
    try {
      const payload = typeof handler === 'function' ? await handler({ url: String(url), method, body, init }) : handler;
      return new FakeResponse(payload);
    } catch (err) {
      return new FakeResponse({ detail: String(err && err.message ? err.message : err) }, { status: 500 });
    }
  };
  target.fetch = fetchImpl;
  return { calls, fetch: fetchImpl, restore() { target.fetch = previous; } };
}

function safeJson(text) {
  try { return JSON.parse(text); } catch { return text; }
}

// ---------------------------------------------------------------------------
// 自检（直接运行 node web/tests/helpers-014.js）
// ---------------------------------------------------------------------------

export function runSelfCheck() {
  const validators = {
    itinerary: validateItineraryPresentation,
    modeAction: validateModeActionState,
    profileDoc: validateProfileDocPresentation,
    location: (v) => validateLocationPresentation(v, NOW_REF),
    evidence: validateEvidencePresentation,
    agencyAuth: validateAgencyAuthPresentation,
  };
  const lines = [];
  const failures = [];
  let validCount = 0;
  let invalidCount = 0;

  for (const [entity, group] of Object.entries(fixtures)) {
    const validate = validators[entity];
    if (!validate) { failures.push(`缺少校验器: ${entity}`); continue; }
    for (const sample of group.valid) {
      if (sample.skipValidation) { lines.push(`[跳过] ${entity} / ${sample.name}`); continue; }
      const r = validate(sample.value);
      if (!r.valid) failures.push(`合法样例被拒 ${entity}/${sample.name}: ${r.errors.join('; ')}`);
      else validCount += 1;
      lines.push(`[合法✓] ${entity} / ${sample.name}`);
    }
    for (const sample of group.invalid) {
      const r = validate(sample.value);
      if (r.valid) {
        failures.push(`非法样例未被拒 ${entity}/${sample.name}`);
      } else if (sample.expectError && !r.errors.some((e) => e.includes(sample.expectError))) {
        failures.push(`非法样例拒绝原因不符 ${entity}/${sample.name}: 期望含「${sample.expectError}」，实际 ${r.errors.join('; ')}`);
      } else {
        invalidCount += 1;
      }
      lines.push(`[非法✓] ${entity} / ${sample.name} -> ${r.errors[0] || '无错误'}`);
    }
  }

  // 辅助夹具自检
  const itinerary = makeItineraryPresentation();
  const latest = latestOverride(itinerary.user_overrides, 'reorder', '宽窄巷子');
  if (!latest || latest.at !== '2026-12-30T09:12:00Z') failures.push('latestOverride 未取时间更近者');
  const payload = reorderPayload(itinerary.stops, 0, 1, '2026-12-30T11:00:00Z');
  if (payload.stops[0].name !== '成都博物馆' || payload.override.target !== '宽窄巷子') failures.push('reorderPayload 夹具异常');

  // DOM / 事件夹具自检
  const doc = createFakeDom();
  const btn = doc.createElement('button', { id: 'confirm-btn', text: '确认' });
  btn.setAttribute('data-action', 'confirm');
  doc.body.appendChild(btn);
  let clicked = 0;
  btn.addEventListener('click', () => { clicked += 1; });
  btn.click();
  if (clicked !== 1 || doc.getElementById('confirm-btn') !== btn || doc.events.length !== 1) {
    failures.push('离线 DOM/事件夹具异常');
  }
  if (doc.body.querySelector('[data-action="confirm"]') !== btn) failures.push('querySelector 属性选择器异常');

  const summary = `014 夹具自检: 合法样例 ${validCount} 通过, 非法样例 ${invalidCount} 通过, 失败 ${failures.length}`;
  return { ok: failures.length === 0, validCount, invalidCount, failures, lines, summary };
}

export async function runSelfCheckAsync() {
  const base = runSelfCheck();
  const failures = [...base.failures];

  // 假后端路由自检：全部命中且不发起真实网络
  const stub = installOfflineFetch();
  try {
    const gen = await globalThis.fetch('/api/itinerary/generate', { method: 'POST', body: JSON.stringify({ city: '成都' }) });
    const genBody = await gen.json();
    if (!gen.ok || !validateItineraryPresentation(genBody).valid) failures.push('假后端 /api/itinerary/generate 响应非法');
    const chat = await globalThis.fetch('/api/chat', { method: 'POST', body: JSON.stringify({ message: '你好' }) });
    const chatBody = await chat.json();
    if (!chat.ok || !validateModeActionState(chatBody).valid) failures.push('假后端 /api/chat 响应非法');
    const profile = await globalThis.fetch('/api/me/profile-doc');
    if (!profile.ok || !validateProfileDocPresentation(await profile.json()).valid) failures.push('假后端 /api/me/profile-doc 响应非法');
    const agency = await globalThis.fetch('/api/agency/auth');
    if (!agency.ok || !validateAgencyAuthPresentation(await agency.json()).valid) failures.push('假后端 /api/agency/auth 响应非法');
    const missing = await globalThis.fetch('/api/not-stubbed');
    if (missing.status !== 404) failures.push('未命中路由应返回离线 404');
    if (stub.calls.length !== 5) failures.push(`假后端调用计数异常: ${stub.calls.length}`);
  } finally {
    stub.restore();
  }

  const summary = `014 夹具自检: 合法样例 ${base.validCount} 通过, 非法样例 ${base.invalidCount} 通过, 失败 ${failures.length}`;
  return { ...base, ok: failures.length === 0, failures, summary };
}

const isMain = process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url;
if (isMain) {
  const r = await runSelfCheckAsync();
  for (const line of r.lines) console.log(line);
  console.log(r.summary);
  if (!r.ok) {
    for (const f of r.failures) console.error(`FAIL: ${f}`);
    process.exit(1);
  }
  process.exit(0);
}
