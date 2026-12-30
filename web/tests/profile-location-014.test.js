// 014 US2 验收测试（P10 · T012）：画像、位置与天气呈现
// 覆盖 specs/014-frontend-presentation/spec.md US2 六个验收场景；
// 断言引用 specs/014-frontend-presentation/data-model.md：
//   - 画像文档呈现对象.profile_doc / .edit_log / .strong_intent_constraints / .auto_write_state
//   - 会话级位置呈现对象.coordinates / .source / .consent_expires_at
//   - 行程表呈现对象.weather_backup
//
// 预期实现接缝（供 T013/T014/T015/T016 对齐；测试先行，当前应 FAIL）：
//   web/src/memory-panel.js
//     normalizeProfileDoc(input) -> { title, sections:[{section,heading,content}] }
//     normalizeEditLog(log) -> [{id,section,before,after,edited_at}]
//     normalizeConstraints(items) -> [{id,kind,label,text,created_at}]
//     buildProfileEditPayload({section,before,value}) -> {section,before,value}
//     isProfileConflictError(err) -> boolean
//     profileViewFromResponse(data) -> {doc,editLog,constraints,autoWriteState}
//     renderProfileDocHtml(doc) / renderEditLogHtml(entries) / renderConstraintsHtml(items) -> string
//     mountProfilePanel(host,{api,initial}) -> controller {refresh,getState,root}
//   web/src/me.js
//     presentAutoWriteState(state) -> {userEnabled,globalEnabled,effectiveEnabled,globalOff,rows,summary}
//     autoWriteStateHtml(state) -> string
//     renderAutoWriteState(host,state) -> element
//     mountAutoWriteState(host,{load}) -> controller {refresh}
//   web/src/g4-cards.js
//     normalizeWeatherBackup(backup) -> {adopted,condition,previewStops,originalStops,...}
//     normalizeWeatherContext(input) -> {available,degraded,notice,manualOptions,backup}
//     buildManualWeatherQuery(condition) -> {manual_condition}
//     manualWeatherView(condition) -> {is_manual,condition,is_rainy,label,notice,high,low,precipitation_probability}
//     buildAdoptBackupPayload({itinerary,backup,adopted}) -> {itinerary,backup,weather_backup_adopted}
//     applyWeatherBackupAdoption(itinerary,backup,adopted,at) -> {itinerary,adopted,changed,record}
//     renderWeatherBackupCard(host,weather,{onAdopt,onManualCondition}) -> element
//   web/src/trip-view.js
//     parseManualLocation(text) -> {ok,coordinates,cityHint,error}
//     normalizeCoordinates(value) -> {lat,lon}
//     buildSessionCoordinatesPayload({sessionId,coordinates,source,cityHint})
//     buildWeatherQuery(params) -> {path,query}
//     isGrantConsentValid(consentExpiresAt,now)
//     createLocationApi(fetchImpl) -> {saveCoordinates,clearCoordinates,getCoordinates,fetchWeather,adoptBackup}
//     mountLocationBar(host,{sessionId,api,geolocation,now,ttlMs}) -> controller {getState,setManualText,grant,clear,root}
//
// 纯离线：无真实网络、无模型、无主库；夹具来自 ./helpers-014.js。

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import * as memoryPanel from '../src/memory-panel.js';
import * as me from '../src/me.js';
import * as cards from '../src/g4-cards.js';
import * as tripView from '../src/trip-view.js';
import {
  createFakeDom,
  createFakeElement,
  installOfflineFetch,
  makeItineraryPresentation,
  makeStop,
  makeProfileDocPresentation,
  makeLocationPresentation,
  ISO_FUTURE,
  ISO_PAST,
} from './helpers-014.js';

function textOf(el) {
  if (!el) return '';
  if (typeof el === 'string') return el;
  const own = typeof el.textContent === 'string' ? el.textContent : '';
  const kids = Array.isArray(el.children) ? el.children.map(textOf).join('') : '';
  return own + kids;
}
function walk(root, out = []) {
  if (!root || typeof root !== 'object') return out;
  out.push(root);
  for (const c of root.children || []) walk(c, out);
  return out;
}
function buttons(root) { return walk(root).filter((n) => String(n.tagName).toUpperCase() === 'BUTTON'); }
function inputs(root) { return walk(root).filter((n) => { const t = String(n.tagName).toUpperCase(); return t === 'INPUT' || t === 'TEXTAREA'; }); }
function findButton(root, re) { return buttons(root).find((b) => re.test(textOf(b))); }
function findAll(root, reText) { return walk(root).filter((n) => reText.test(textOf(n))); }
function press(el, evt) {
  if (!el) throw new Error('点击目标不存在');
  if (typeof el.onclick === 'function') return el.onclick(evt || { preventDefault() {}, stopPropagation() {} });
  if (typeof el.click === 'function') return el.click();
  throw new Error('元素不可点击');
}
function withFakeDocument(t) {
  const previous = globalThis.document;
  const doc = createFakeDom();
  globalThis.document = doc;
  t.after(() => { globalThis.document = previous; });
  return doc;
}
function clone(v) { return JSON.parse(JSON.stringify(v)); }

// ── 后端形态画像视图夹具 ──
function backendProfileView(overrides = {}) {
  return {
    profile_doc: {
      user_id: 'u-014',
      sections: { '节奏偏好': '喜欢慢节奏', '忌口': '不吃香菜', '兴趣点': '博物馆' },
      profile_doc: '## 节奏偏好\n喜欢慢节奏\n\n## 忌口\n不吃香菜\n\n## 兴趣点\n博物馆',
      auto_write_enabled: true,
    },
    edit_log: [
      { id: 'pe_1', section: '节奏偏好', before: '喜欢赶路', after: '喜欢慢节奏', timestamp: '2026-12-30T08:00:00Z', strong_intents: [{ kind: 'do_not_misunderstand', text: '节奏偏好不要搞错：应为喜欢慢节奏' }] },
    ],
    strong_intent_constraints: [
      { id: 'psi_1', kind: 'do_not_misunderstand', label: '不要搞错', text: '节奏偏好不要搞错：应为喜欢慢节奏', source: 'edit_log', created_at: '2026-12-30T08:00:00Z' },
    ],
    auto_write_state: { user_enabled: true, global_enabled: false, effective_enabled: false },
    ...overrides,
  };
}

// ── US2① 画像整篇渲染 + 局部编辑 + 编辑记录 + 转义 ──
test('US2① 画像文档整篇渲染、局部编辑只发 section/before/value、记录留痕且强意图保留', async (t) => {
  const doc = withFakeDocument(t);
  const view = backendProfileView();
  const state = memoryPanel.profileViewFromResponse(view);
  assert.ok(state.doc && Array.isArray(state.doc.sections), '应归一化为结构化 sections');
  assert.equal(state.doc.sections.length, 3, '应整篇渲染全部小标题');
  assert.deepEqual(state.doc.sections.map((s) => s.heading), ['节奏偏好', '忌口', '兴趣点']);
  assert.equal(state.editLog.length, 1);
  assert.equal(state.constraints.length, 1);

  // HTML 字符串渲染转义：注入 payload 不得逃逸
  const xss = '<img src=x onerror="window.__xss=1">';
  const xssView = backendProfileView();
  xssView.profile_doc.sections['忌口'] = xss;
  xssView.profile_doc.profile_doc = '## 忌口\n' + xss;
  const xssState = memoryPanel.profileViewFromResponse(xssView);
  const html = memoryPanel.renderProfileDocHtml(xssState.doc);
  assert.ok(!html.includes('<img'), '画像渲染必须转义尖括号，不得出现 img 标签');
  assert.ok(html.includes('&lt;img'), '恶意文本应以转义形式出现');

  const host = doc.createElement('div');
  const api = {
    calls: [],
    async getView() { this.calls.push({ m: 'GET' }); return clone(view); },
    async saveEdit(payload) {
      this.calls.push({ m: 'PUT', payload });
      const current = view.profile_doc.sections[payload.section];
      if (payload.before !== current) {
        const e = new Error('画像内容已更新，请刷新后重试'); e.status = 400; e.detail = e.message; throw e;
      }
      view.profile_doc.sections[payload.section] = payload.value;
      view.profile_doc.profile_doc = view.profile_doc.profile_doc.replace(current, payload.value);
      view.edit_log = [...view.edit_log, { id: 'pe_2', section: payload.section, before: payload.before, after: payload.value, timestamp: '2026-12-30T09:00:00Z', strong_intents: [] }];
      return { ok: true };
    },
    async clearLog() { this.calls.push({ m: 'DELETE' }); view.edit_log = []; return { ok: true, cleared: 1 }; },
  };
  const controller = memoryPanel.mountProfilePanel(host, { api, initial: state });
  await controller.refresh();
  const editBtn = findButton(host, /局部修改|修改/);
  assert.ok(editBtn, '每个小标题应提供局部修改入口');
  await press(editBtn);
  const textarea = inputs(host).find((n) => String(n.tagName).toUpperCase() === 'TEXTAREA');
  assert.ok(textarea, '局部编辑应提供输入框');
  assert.equal(textarea.value, '喜欢慢节奏', '编辑器应预填当前内容');
  textarea.value = '只喜欢安静博物馆';
  const saveBtn = findButton(host, /保存/);
  assert.ok(saveBtn, '应提供保存按钮');
  await press(saveBtn);
  const putCall = api.calls.find((c) => c.m === 'PUT');
  assert.ok(putCall, '保存必须触发 PUT');
  assert.deepEqual(Object.keys(putCall.payload).sort(), ['before', 'section', 'value'],
    '局部编辑请求体不得包含整篇画像');
  assert.equal(putCall.payload.section, '节奏偏好');
  assert.equal(putCall.payload.before, '喜欢慢节奏');
  assert.equal(putCall.payload.value, '只喜欢安静博物馆');
  const refreshed = host.textContent + walk(host).map(textOf).join('');
  assert.match(textOf(host), /只喜欢安静博物馆/, '编辑后应重新渲染新值');
  assert.match(textOf(host), /喜欢慢节奏/, '编辑记录应保留改前改后');
  // 强意图约束仍呈现
  assert.match(textOf(host), /节奏偏好不要搞错/, '强意图约束应保留');
});

test('US2① 过期 before 提示冲突并刷新，不覆盖新值', async (t) => {
  const doc = withFakeDocument(t);
  const view = backendProfileView();
  const state = memoryPanel.profileViewFromResponse(view);
  const host = doc.createElement('div');
  const api = {
    calls: [],
    async getView() { this.calls.push({ m: 'GET' }); return clone(view); },
    async saveEdit(payload) {
      this.calls.push({ m: 'PUT', payload });
      const e = new Error('画像内容已更新，请刷新后重试'); e.status = 400; e.detail = e.message; throw e;
    },
    async clearLog() { return { ok: true }; },
  };
  const controller = memoryPanel.mountProfilePanel(host, { api, initial: state });
  await controller.refresh();
  const editBtn = findButton(host, /局部修改|修改/);
  await press(editBtn);
  const textarea = inputs(host).find((n) => String(n.tagName).toUpperCase() === 'TEXTAREA');
  textarea.value = '被拒绝的编辑';
  const saveBtn = findButton(host, /保存/);
  await press(saveBtn);
  assert.ok(api.calls.some((c) => c.m === 'GET' && api.calls.indexOf(c) > api.calls.findIndex((x) => x.m === 'PUT')),
    '冲突后必须刷新内容');
  // 旧值仍展示，未覆盖
  assert.match(textOf(host), /喜欢慢节奏/, '冲突后应刷新并保留服务端新值');
  assert.ok(memoryPanel.isProfileConflictError({ status: 400, message: '画像内容已更新，请刷新后重试' }),
    'isProfileConflictError 应识别冲突');
  assert.equal(memoryPanel.isProfileConflictError({ status: 404, message: 'not found' }), false);
});

// ── US2② 清空编辑记录：画像与约束保留，仅历史清除 ──
test('US2② 清空编辑记录后画像内容与强意图约束保留，仅历史记录清除', async (t) => {
  const doc = withFakeDocument(t);
  const view = backendProfileView();
  const state = memoryPanel.profileViewFromResponse(view);
  const host = doc.createElement('div');
  const api = {
    calls: [],
    async getView() { this.calls.push({ m: 'GET' }); return clone(view); },
    async saveEdit() { return { ok: true }; },
    async clearLog() {
      this.calls.push({ m: 'DELETE' });
      view.edit_log = [];
      return { ok: true, cleared: 1 };
    },
  };
  const controller = memoryPanel.mountProfilePanel(host, { api, initial: state });
  await controller.refresh();
  assert.match(textOf(host), /喜欢慢节奏/, '清空前画像内容应展示');
  assert.match(textOf(host), /节奏偏好不要搞错/, '清空前约束应展示');
  const clearBtn = findButton(host, /清空.*记录|清空编辑记录/);
  assert.ok(clearBtn, '应提供清空编辑记录入口');
  await press(clearBtn);
  assert.ok(api.calls.some((c) => c.m === 'DELETE'), '清空必须调用 DELETE');
  assert.match(textOf(host), /喜欢慢节奏/, '清空后画像内容仍保留');
  assert.match(textOf(host), /节奏偏好不要搞错/, '清空后强意图约束仍保留');
  assert.ok(!textOf(host).includes('喜欢赶路 → 喜欢慢节奏') && !textOf(host).includes('喜欢赶路'),
    '清空后历史记录应清除');
  const clearedState = memoryPanel.profileViewFromResponse(backendProfileView({ edit_log: [] }));
  assert.equal(clearedState.editLog.length, 0);
  assert.equal(clearedState.doc.sections.length, 3);
  assert.equal(clearedState.constraints.length, 1);
});

// ── US2③ 自动记录三态如实显示（总闸关不宣称开） ──
test('US2③ auto_write_state 三值分别显示，总闸关闭时如实显示不宣称已开启', (t) => {
  const doc = withFakeDocument(t);
  const offState = { user_enabled: true, global_enabled: false, effective_enabled: false };
  const vm = me.presentAutoWriteState(offState);
  assert.equal(vm.userEnabled, true);
  assert.equal(vm.globalEnabled, false);
  assert.equal(vm.effectiveEnabled, false);
  assert.equal(vm.globalOff, true);
  assert.equal(vm.effectiveEnabled, vm.userEnabled && vm.globalEnabled, 'effective 必须等于 user && global');
  const html = me.autoWriteStateHtml(offState);
  assert.match(html, /用户选择|用户级/);
  assert.match(html, /平台总闸|平台/);
  assert.match(html, /实际生效|生效/);
  assert.match(html, /关闭|未开启|不会/, '总闸关闭时必须如实显示关闭');
  assert.ok(!/已开启自动记录|自动记录已开启|已生效/.test(html), '总闸关闭不得宣称已开启/已生效');
  assert.ok(!html.includes('<script'), '自动记录 HTML 必须转义');

  // 全开启状态
  const onState = { user_enabled: true, global_enabled: true, effective_enabled: true };
  const htmlOn = me.autoWriteStateHtml(onState);
  assert.match(htmlOn, /已开启/);
  assert.match(htmlOn, /已生效|生效/);

  const host = doc.createElement('div');
  const el = me.renderAutoWriteState(host, offState);
  assert.ok(el || host.innerHTML.length > 0, '应渲染自动记录状态');
  const rendered = textOf(host) + (host.innerHTML || '');
  assert.match(rendered, /总闸|平台/);
  assert.match(rendered, /关闭|未开启|不会/);
});

test('US2③ me.js mountAutoWriteState 从 GET view=013 读取三态并渲染', async (t) => {
  const doc = withFakeDocument(t);
  const host = doc.createElement('div');
  const stub = installOfflineFetch({
    'GET /api/memories': () => backendProfileView(),
  });
  // helper routes key includes query string? installOfflineFetch strips query. Our URL has ?view=013 -> key 'GET /api/memories'.
  const controller = await me.mountAutoWriteState(host, {
    load: async () => {
      const r = await fetch('/api/memories?view=013');
      const d = await r.json();
      return d.auto_write_state;
    },
  });
  await controller.refresh();
  const rendered = textOf(host) + (host.innerHTML || '');
  assert.match(rendered, /平台|总闸/);
  assert.match(rendered, /关闭|未开启|不会/, '总闸关闭时页面不得宣称已开启');
  stub.restore();
});

// ── US2④ 会话级位置：手动为主 + 可选定位 + 清空，不长期保存 ──
test('US2④ 手动输入坐标、清空、拒绝定位与过期授权', async (t) => {
  const doc = withFakeDocument(t);
  const host = doc.createElement('div');
  const apiCalls = [];
  const api = {
    async saveCoordinates(payload) { apiCalls.push({ m: 'POST', payload }); return { session_id: payload.session_id, coordinates: payload.coordinates, source: payload.source, city_hint: payload.city_hint, cleared: payload.coordinates == null && payload.city_hint == null, updated_at: '2026-12-30T09:00:00Z' }; },
    async clearCoordinates(p) { apiCalls.push({ m: 'POST', payload: { ...p, coordinates: null, city_hint: null } }); return { session_id: p.session_id, coordinates: null, source: 'manual_input', city_hint: null, cleared: true }; },
    async getCoordinates(sid) { return null; },
  };
  const controller = tripView.mountLocationBar(host, { sessionId: 'sess-014-demo', api, now: new Date('2026-12-30T00:00:00Z'), ttlMs: 6 * 3600 * 1000 });
  // 手动输入坐标
  const input = inputs(host)[0];
  assert.ok(input, '应提供手动输入框');
  input.value = '30.6586, 104.0648';
  const manualBtn = findButton(host, /手动设置|设置位置/);
  assert.ok(manualBtn, '应提供手动设置入口');
  await press(manualBtn);
  assert.equal(controller.getState().source, 'manual_input', '手动输入来源应为 manual_input');
  assert.deepEqual(controller.getState().coordinates, { lat: 30.6586, lon: 104.0648 });
  assert.ok(apiCalls.some((c) => c.m === 'POST' && c.payload.coordinates && c.payload.coordinates.lat === 30.6586),
    '手动坐标应写入会话级坐标端点');
  // 解析城市/地点文本
  const parsed = tripView.parseManualLocation('成都');
  assert.equal(parsed.ok, true);
  assert.equal(parsed.coordinates, null);
  assert.equal(parsed.cityHint, '成都');
  const parsedCoord = tripView.parseManualLocation('30.5,104.1');
  assert.equal(parsedCoord.ok, true);
  assert.deepEqual(parsedCoord.coordinates, { lat: 30.5, lon: 104.1 });
  assert.equal(tripView.parseManualLocation('').ok, false, '空输入应拒绝');
  // 清空
  const clearBtn = findButton(host, /清空/);
  assert.ok(clearBtn, '应提供清空入口');
  await press(clearBtn);
  assert.equal(controller.getState().coordinates, null, '清空后坐标应为 null');
  assert.equal(controller.getState().cleared, true);
  const q = tripView.buildWeatherQuery({ sessionId: 'sess-014-demo', coordinates: controller.getState().coordinates, source: controller.getState().source, cityHint: controller.getState().cityHint });
  assert.ok(!('lat' in (q.query || {})) && !('lon' in (q.query || {})), '清空后天气查询不得复用旧坐标');
  // 不长期保存：所有调用仅指向 weather 坐标端点
  assert.ok(apiCalls.every((c) => c.m === 'POST'), '位置写入只走 POST 坐标端点');
  assert.ok(!apiCalls.some((c) => /memories|profile/i.test(JSON.stringify(c))), '位置不得写入画像/记忆端点');

  // 可选定位授权：拒绝
  let deniedMsg = '';
  const geo = {
    getCurrentPosition: (_success, error) => { const e = new Error('User denied Geolocation'); e.code = 1; error(e); },
  };
  const host2 = doc.createElement('div');
  const ctrl2 = tripView.mountLocationBar(host2, { sessionId: 'sess-014-demo', api, geolocation: geo, now: new Date('2026-12-30T00:00:00Z') });
  const grantBtn = findButton(host2, /定位|授权/);
  assert.ok(grantBtn, '应提供定位授权入口');
  await press(grantBtn);
  assert.equal(ctrl2.getState().status, 'denied', '拒绝定位应进入 denied 状态');
  assert.match(textOf(host2), /拒绝|手动输入|不影响/, '拒绝定位应提示可手动输入且不阻断');
  assert.equal(ctrl2.getState().coordinates, null, '拒绝定位不应写入坐标');

  // 授权成功 + 过期判定
  const future = ISO_FUTURE;
  assert.equal(tripView.isGrantConsentValid(future, '2026-12-30T00:00:00Z'), true);
  assert.equal(tripView.isGrantConsentValid(ISO_PAST, '2026-12-30T00:00:00Z'), false);
  const geoOk = {
    getCurrentPosition: (success) => success({ coords: { latitude: 30.67, longitude: 104.06 } }),
  };
  const host3 = doc.createElement('div');
  const ctrl3 = tripView.mountLocationBar(host3, { sessionId: 'sess-014-demo', api, geolocation: geoOk, now: new Date('2026-12-30T00:00:00Z'), ttlMs: 1000 });
  const grantBtn3 = findButton(host3, /定位|授权/);
  await press(grantBtn3);
  assert.equal(ctrl3.getState().source, 'optional_location_grant');
  assert.deepEqual(ctrl3.getState().coordinates, { lat: 30.67, lon: 104.06 });
  assert.ok(ctrl3.getState().consentExpiresAt, '授权应记录有效期');
  // 清空后新实例不复用旧坐标（不长期保存）
  const host4 = doc.createElement('div');
  const ctrl4 = tripView.mountLocationBar(host4, { sessionId: 'sess-014-demo', api, now: new Date('2026-12-30T00:00:00Z') });
  assert.equal(ctrl4.getState().coordinates, null, '新实例不应复用旧坐标（仅会话级）');
});

test('US2④ createLocationApi 仅调用天气坐标端点，不触碰画像', async (t) => {
  const stub = installOfflineFetch({
    'POST /api/weather/coordinates': () => ({ session_id: 's', coordinates: { lat: 1, lon: 2 }, source: 'manual_input', cleared: false }),
    'GET /api/weather/coordinates': () => ({ session_id: 's', coordinates: { lat: 1, lon: 2 }, source: 'manual_input' }),
    'POST /api/weather/backup/adopt': () => ({ weather_backup: { adopted: true }, stops: [] }),
  });
  const api = tripView.createLocationApi(globalThis.fetch);
  const saved = await api.saveCoordinates({ sessionId: 's', coordinates: { lat: 1, lon: 2 }, source: 'manual_input' });
  assert.equal(saved.ok !== false, true);
  assert.equal(stub.calls.length, 1);
  assert.equal(stub.calls[0].method, 'POST');
  assert.match(stub.calls[0].url, /\/api\/weather\/coordinates/);
  const q = tripView.buildSessionCoordinatesPayload({ sessionId: 's', coordinates: { lat: 1, lon: 2 }, source: 'manual_input', cityHint: null });
  assert.equal(q.session_id, 's');
  assert.deepEqual(q.coordinates, { lat: 1, lon: 2 });
  stub.restore();
});

// ── US2⑤ 雨天备选预览与采纳 ──
test('US2⑤ 雨天备选先预览，未采纳不改行程，采纳后才替换', async (t) => {
  const doc = withFakeDocument(t);
  const itinerary = makeItineraryPresentation(); // stops 宽窄巷子、成都博物馆
  const originalNames = itinerary.stops.map((s) => s.name);
  const backup = {
    adopted: false, condition: 'rainy', reason: '雨天室内备选预览，需用户采纳后才替换主行程',
    original_stops: clone(itinerary.stops),
    preview_stops: [makeStop({ name: '四川博物院', order: 1, indoor_outdoor: 'indoor' }), makeStop({ name: '成都博物馆', order: 2, indoor_outdoor: 'indoor' })],
    changed: true, substitutes_used: [{ from: '宽窄巷子', to: '四川博物院', city: '成都' }],
  };
  const ctx = { available: true, status: 'ok', weather_backup: backup, manual_preview: { notice: '手动晴雨预览入口' } };
  const weather = cards.normalizeWeatherContext(ctx);
  assert.equal(weather.degraded, false);
  assert.equal(weather.backup.adopted, false);
  assert.equal(weather.backup.previewStops.length, 2);
  assert.deepEqual(itinerary.stops.map((s) => s.name), originalNames, '预览阶段不得改主行程');

  const host = doc.createElement('div');
  let adoptedCalls = 0;
  let lastAdopted = null;
  const onAdopt = (adopted, info) => { adoptedCalls += 1; lastAdopted = adopted; return info && info.payload; };
  const card = cards.renderWeatherBackupCard(host, weather, { itinerary, onAdopt });
  assert.ok(card, '应渲染雨天备选卡');
  const previewText = textOf(host);
  assert.match(previewText, /四川博物院/, '预览应展示备选站点');
  assert.match(previewText, /宽窄巷子/, '应保留原行程信息或替代说明');
  // 采纳前主行程仍不变
  assert.deepEqual(itinerary.stops.map((s) => s.name), originalNames);

  const adoptBtn = findButton(host, /采纳备选|采纳/);
  const rejectBtn = findButton(host, /暂不采纳|不采纳|取消/);
  assert.ok(adoptBtn && rejectBtn, '应提供采纳与暂不采纳入口');
  await press(rejectBtn);
  assert.equal(lastAdopted, false, '暂不采纳应回传 adopted=false');
  assert.deepEqual(itinerary.stops.map((s) => s.name), originalNames, '不采纳时主行程不变');

  await press(adoptBtn);
  assert.equal(lastAdopted, true, '采纳应回传 adopted=true');
  const payload = cards.buildAdoptBackupPayload({ itinerary, backup, adopted: true });
  assert.equal(payload.weather_backup_adopted, true);
  const applied = cards.applyWeatherBackupAdoption(itinerary, backup, true, '2026-12-30T10:00:00Z');
  assert.equal(applied.adopted, true);
  assert.equal(applied.changed, true);
  assert.deepEqual(applied.itinerary.stops.map((s) => s.name), ['四川博物院', '成都博物馆'],
    '采纳后主行程才替换为备选');
  assert.equal(applied.record.adopted, true);
  assert.ok(applied.record.adopted_at || applied.record.decided_at, '采纳应记录时间');
  // 原行程对象不被原地修改
  assert.deepEqual(itinerary.stops.map((s) => s.name), originalNames, 'apply 不得原地修改传入行程');
});

test('US2⑤ 预报不可用时提供手动晴雨预览，不编造天气', async (t) => {
  const doc = withFakeDocument(t);
  const itinerary = makeItineraryPresentation();
  const ctx = {
    available: false, status: 'no_coordinates', reason: '未提供有效坐标',
    manual_preview: {
      is_manual: true, available: false, condition: null, notice: '未获取实时天气预报，请手动选择晴/雨以预览行程；不提供未经验证的天气数据。',
      options: [
        { condition: 'sunny', label: '按晴天预览', rainy: false, weather_source: 'manual_input' },
        { condition: 'rainy', label: '按雨天预览', rainy: true, weather_source: 'manual_input' },
      ],
    },
    weather_backup: {
      adopted: false, condition: null, is_manual: true, reason: '未提供有效坐标，且无可用城市代表点',
      preview_stops: clone(itinerary.stops), changed: false, substitutes_used: [],
    },
  };
  const weather = cards.normalizeWeatherContext(ctx);
  assert.equal(weather.available, false);
  assert.equal(weather.degraded, true);
  assert.match(weather.notice, /未获取实时天气预报|手动选择晴\/雨/);
  assert.equal(weather.manualOptions.length, 2);
  // 手动晴雨视图不编造温度/降水
  const rainyView = cards.manualWeatherView('rainy');
  assert.equal(rainyView.is_manual, true);
  assert.equal(rainyView.condition, 'rainy');
  assert.equal(rainyView.is_rainy, true);
  assert.equal(rainyView.high, null);
  assert.equal(rainyView.low, null);
  assert.equal(rainyView.precipitation_probability, null);
  assert.match(rainyView.label, /雨天/);
  assert.match(rainyView.notice, /非实时|不提供/);

  const host = doc.createElement('div');
  let manualCalls = [];
  const card = cards.renderWeatherBackupCard(host, weather, {
    itinerary,
    onManualCondition: (cond) => { manualCalls.push(cond); },
  });
  assert.ok(card, '预报不可用仍应渲染备选卡');
  const text = textOf(host);
  assert.match(text, /未获取实时天气预报|手动选择晴\/雨/, '应显示手动预览入口与 honest notice');
  assert.ok(!/25°|°C|降水概率\s*\d/.test(text), '不得编造温度或降水概率');
  const sunnyBtn = findButton(host, /按晴天预览|晴天/);
  const rainyBtn = findButton(host, /按雨天预览|雨天/);
  assert.ok(sunnyBtn && rainyBtn, '应提供手动晴雨预览按钮');
  await press(rainyBtn);
  assert.deepEqual(manualCalls, ['rainy'], '手动选择应回传条件供重新查询');
  // 无效条件构建查询抛错
  assert.throws(() => cards.buildManualWeatherQuery('foggy'), /仅支持|sunny|rainy/);
  assert.deepEqual(cards.buildManualWeatherQuery('sunny'), { manual_condition: 'sunny' });
});

// ── US2⑥ data-model 形状兼容与转义 ──
test('US2⑥ normalizeProfileDoc 兼容 data-model 形状与后端 markdown 形状', (t) => {
  const dm = makeProfileDocPresentation();
  const n1 = memoryPanel.normalizeProfileDoc(dm.profile_doc);
  assert.equal(n1.title, '旅行画像');
  assert.deepEqual(n1.sections.map((s) => s.heading), ['偏好', '忌口']);
  assert.equal(n1.sections[0].section, '偏好');
  assert.equal(n1.sections[0].content, '喜欢博物馆与步行街区');

  const n2 = memoryPanel.normalizeProfileDoc(backendProfileView().profile_doc);
  assert.equal(n2.sections.length, 3);
  assert.equal(n2.sections[0].heading, '节奏偏好');
  assert.equal(n2.sections[0].content, '喜欢慢节奏');

  // 编辑记录归一化
  const el = memoryPanel.normalizeEditLog(backendProfileView().edit_log);
  assert.equal(el.length, 1);
  assert.equal(el[0].section, '节奏偏好');
  assert.equal(el[0].before, '喜欢赶路');
  assert.equal(el[0].after, '喜欢慢节奏');
  assert.ok(el[0].edited_at || el[0].timestamp, '应保留编辑时间');

  // 约束归一化
  const c = memoryPanel.normalizeConstraints(backendProfileView().strong_intent_constraints);
  assert.equal(c.length, 1);
  assert.equal(c[0].text, '节奏偏好不要搞错：应为喜欢慢节奏');

  // HTML 渲染转义
  const xss = '<script>alert(1)</script>';
  const html = memoryPanel.renderEditLogHtml([{ id: '1', section: xss, before: xss, after: 'ok', edited_at: '2026-12-30T08:00:00Z' }]);
  assert.ok(!html.includes('<script>'), '编辑记录渲染必须转义');
  assert.ok(html.includes('&lt;script&gt;'));
  const chtml = memoryPanel.renderConstraintsHtml([{ id: '1', kind: 'k', label: 'l', text: xss, created_at: '2026-12-30T08:00:00Z' }]);
  assert.ok(!chtml.includes('<script>'));
});

test('US2⑥ buildProfileEditPayload 仅含 section/before/value，不含整篇画像', () => {
  const p = memoryPanel.buildProfileEditPayload({ section: '偏好', before: '旧', value: '新' });
  assert.deepEqual(Object.keys(p).sort(), ['before', 'section', 'value']);
  assert.equal(p.section, '偏好');
});

test('US2⑥ mountLocationBar createLocationApi 与 normalizeCoordinates 边界', () => {
  assert.deepEqual(tripView.normalizeCoordinates({ lat: 1, lon: 2 }), { lat: 1, lon: 2 });
  assert.deepEqual(tripView.normalizeCoordinates({ latitude: 1.5, longitude: 2.5 }), { lat: 1.5, lon: 2.5 });
  assert.throws(() => tripView.normalizeCoordinates({ lat: 200, lon: 0 }), /范围|lat/);
  const b = tripView.buildWeatherQuery({ sessionId: 's', coordinates: { lat: 1, lon: 2 }, source: 'manual_input', cityHint: null, manualCondition: 'rainy' });
  assert.equal(b.path, '/api/weather');
  assert.equal(b.query.session_id, 's');
  assert.equal(b.query.lat, 1);
  assert.equal(b.query.lon, 2);
  assert.equal(b.query.manual_condition, 'rainy');
  const b2 = tripView.buildWeatherQuery({ sessionId: 's', coordinates: null, source: 'manual_input', cityHint: '成都', manualCondition: null });
  assert.equal(b2.query.city_hint, '成都');
  assert.ok(!('lat' in b2.query) && !('lon' in b2.query));
});

test('US2⑥ renderWeatherBackupCard 未提供回调时按钮禁用，不显示无效果控件', (t) => {
  const doc = withFakeDocument(t);
  const host = doc.createElement('div');
  const backup = { adopted: false, condition: 'rainy', preview_stops: [makeStop({ name: '四川博物院', order: 1, indoor_outdoor: 'indoor' })], original_stops: [], changed: true };
  const card = cards.renderWeatherBackupCard(host, { available: true, weather_backup: backup });
  assert.ok(card);
  const adoptBtn = findButton(host, /采纳/);
  if (adoptBtn) assert.equal(adoptBtn.disabled, true, '无回调时采纳按钮应禁用');
});
