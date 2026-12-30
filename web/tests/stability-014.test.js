// 014 US4（P12）· 稳定性缺陷全修与视觉清零测试（先红后绿，离线无网络）
// 覆盖（specs/014-frontend-presentation/dispatches/P12-us4-stability-visual.md + handovers s4 §3.2 审查清单）：
//   1 严重：重试 host 堆叠可重复发消息（app.js + g4-cards offerChatRetry 接线）
//   2 严重：清单 GET 非超时错误被吞并清 expired（known-info.js load/refreshFromChat + app.js 降级标记）
//   3 必修 TDZ：memory-panel.js 顶层自挂载先于 PROFILE_DOC_DEFAULT_TITLE 声明，真实 me.html 路径抛错
//   4 中等：忙碌守卫收敛 + loadHistory 缺 busy 守卫；超时错误多套风格收敛
//   5 中等：提案失败残留无按钮旧卡；确认锁撤回后不重弹卡
//   6 轻微：#profile / ready 多写入点收敛
//   7 视觉清零：旧蓝/旧灰/独立 :root/缺 :focus-visible/禁用态与输入边界 token

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { makeItineraryPresentation } from './helpers-014.js';

const SRC = (p) => readFileSync(fileURLToPath(new URL(p, import.meta.url)), 'utf-8');

// ────────────────────────── 离线 DOM 夹具（紧凑版，仅覆盖被测能力） ──────────────────────────

class FakeClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set((this.el.getAttribute('class') || '').split(/\s+/).filter(Boolean)); }
  add(...n) { const s = this._set(); n.forEach(x => s.add(x)); this.el.setAttribute('class', [...s].join(' ')); }
  remove(...n) { const s = this._set(); n.forEach(x => s.delete(x)); this.el.setAttribute('class', [...s].join(' ')); }
  contains(n) { return this._set().has(n); }
  toggle(n, force) {
    const s = this._set();
    const on = force === undefined ? !s.has(n) : !!force;
    if (on) s.add(n); else s.delete(n);
    this.el.setAttribute('class', [...s].join(' '));
    return on;
  }
}

function fakeNode(doc, tag, id, className) {
  const el = {
    tagName: String(tag).toUpperCase(),
    doc,
    attributes: new Map(),
    children: [],
    parentNode: null,
    listeners: new Map(),
    dataset: new Proxy({}, {
      set: (_, k, v) => { el.setAttribute('data-' + String(k).replace(/[A-Z]/g, c => '-' + c.toLowerCase()), v); return true; },
      get: (_, k) => el.getAttribute('data-' + String(k).replace(/[A-Z]/g, c => '-' + c.toLowerCase())) ?? undefined,
    }),
    style: {},
    hidden: false,
    disabled: false,
    checked: false,
    value: '',
    type: '',
    scrollTop: 0,
    scrollHeight: 0,
    clientWidth: 100,
    _text: '',
    _html: '',
  };
  el.classList = new FakeClassList(el);
  el.setAttribute = (n, v) => { el.attributes.set(String(n), String(v)); if (String(n) === 'id') doc.ids.set(String(v), el); };
  el.getAttribute = (n) => (el.attributes.has(String(n)) ? el.attributes.get(String(n)) : null);
  el.removeAttribute = (n) => { el.attributes.delete(String(n)); };
  Object.defineProperty(el, 'id', { get: () => el.getAttribute('id') || '', set: (v) => el.setAttribute('id', v) });
  Object.defineProperty(el, 'className', { get: () => el.getAttribute('class') || '', set: (v) => el.setAttribute('class', v) });
  Object.defineProperty(el, 'textContent', {
    get: () => el._text + el.children.map(c => c.textContent).join(''),
    set: (v) => { el._text = v == null ? '' : String(v); el.children = []; },
  });
  Object.defineProperty(el, 'innerHTML', {
    get: () => el._html,
    set: (v) => { el._html = String(v == null ? '' : v); el.children = []; el._text = ''; },
  });
  Object.defineProperty(el, 'firstChild', { get: () => el.children[0] || null });
  el.appendChild = (c) => {
    if (!c || typeof c !== 'object') return c;
    if (c.parentNode) { const i = c.parentNode.children.indexOf(c); if (i >= 0) c.parentNode.children.splice(i, 1); }
    c.parentNode = el; el.children.push(c); return c;
  };
  el.insertBefore = (c, ref) => {
    if (!c || typeof c !== 'object') return c;
    if (c.parentNode) { const i = c.parentNode.children.indexOf(c); if (i >= 0) c.parentNode.children.splice(i, 1); }
    c.parentNode = el;
    const idx = ref ? el.children.indexOf(ref) : -1;
    if (idx >= 0) el.children.splice(idx, 0, c); else el.children.push(c);
    return c;
  };
  el.append = (...items) => {
    for (const it of items) {
      if (it == null) continue;
      if (typeof it === 'string' || typeof it === 'number') {
        const t = fakeNode(doc, '#text'); t._text = String(it); el.appendChild(t);
      } else el.appendChild(it);
    }
  };
  el.remove = () => { if (el.parentNode) { const i = el.parentNode.children.indexOf(el); if (i >= 0) el.parentNode.children.splice(i, 1); el.parentNode = null; } };
  el.replaceChildren = (...items) => { el.children = []; el._text = ''; el.append(...items); };
  el.addEventListener = (t, fn) => { if (!el.listeners.has(t)) el.listeners.set(t, new Set()); el.listeners.get(t).add(fn); };
  el.removeEventListener = (t, fn) => { el.listeners.get(t)?.delete(fn); };
  el.click = () => {
    if (typeof el.onclick === 'function') { el.onclick({ target: el, stopPropagation() {}, preventDefault() {} }); return; }
    for (const fn of el.listeners.get('click') || []) fn({ target: el, stopPropagation() {}, preventDefault() {} });
  };
  const matchOne = (n, sel) => {
    if (sel === '*') return true;
    if (sel.startsWith('#')) return n.getAttribute('id') === sel.slice(1);
    if (sel.startsWith('.')) return n.classList.contains(sel.slice(1));
    if (sel.startsWith('[')) {
      const m = sel.match(/^\[([^=\]]+)(?:="([^"]*)")?\]$/);
      if (!m) return false;
      return m[2] === undefined ? n.getAttribute(m[1]) !== null : n.getAttribute(m[1]) === m[2];
    }
    return n.tagName === sel.toUpperCase();
  };
  el.querySelector = (sel) => el.querySelectorAll(sel)[0] || null;
  el.querySelectorAll = (sel) => {
    const out = [];
    const walk = (n) => { for (const c of n.children) { if (matchOne(c, sel)) out.push(c); walk(c); } };
    walk(el);
    return out;
  };
  el.contains = (other) => {
    for (let n = other; n; n = n.parentNode) if (n === el) return true;
    return false;
  };
  el.closest = (sel) => { for (let n = el; n; n = n.parentNode) if (matchOne(n, sel)) return n; return null; };
  el.scrollIntoView = () => {};
  el.focus = () => {};
  if (id) el.setAttribute('id', id);
  if (className) el.setAttribute('class', className);
  return el;
}

function createDoc() {
  const ids = new Map();
  const doc = {
    ids,
    createElement: (tag) => fakeNode(doc, tag),
    createTextNode: (t) => { const n = fakeNode(doc, '#text'); n._text = String(t); return n; },
    getElementById: (id) => ids.get(id) || null,
  };
  doc.body = fakeNode(doc, 'body');
  doc.body.parentNode = null;
  doc.querySelector = (sel) => doc.body.querySelectorAll(sel)[0] || null;
  doc.querySelectorAll = (sel) => doc.body.querySelectorAll(sel);
  doc.addEventListener = () => {};
  doc.activeElement = null;
  return doc;
}

function buildChatPage() {
  const doc = createDoc();
  const add = (id, cls, parent = doc.body, tag = 'div') => {
    const el = fakeNode(doc, tag, id, cls);
    parent.appendChild(el);
    return el;
  };
  add('stats', '', add('service-note', '', doc.body, 'p'), 'span');
  add('known-info', 'known-info-block');            // 清单面板宿主
  add('known-info-error', 'hidden');                // 清单错误条
  const conversationList = add('conversation-list', '', doc.body);
  const messages = add('messages', '', conversationList);
  const loading = add('loading', 'hidden', doc.body);
  add('loading-text', '', loading, 'p');
  add('welcome', '', doc.body);
  add('starters', '', doc.body);
  add('profile', '', doc.body, 'aside');
  add('g4-status', '', doc.body, 'p');
  add('g4-generate-entry', '', messages);
  add('g4-confirmation-host', '', conversationList);
  // g4 行程区元素（trip-view 渲染/地图挂载需要）
  const result = add('result-block', 'hidden', doc.body);
  add('g4-return', '', result, 'button');
  add('g4-stale', 'hidden', result);
  add('g4-title', '', result, 'h3');
  add('g4-total', '', result, 'span');
  add('g4-route', '', result);
  add('narrative', '', result);
  add('assessment', '', result);
  const timeline = add('timeline', '', result);
  const mapWrap = add('g4-map-wrap', '', result);
  add('map', '', mapWrap);
  const tools = add('g4-map-tools', '', mapWrap);
  add('', '', tools, 'button').setAttribute('data-fit', '');
  add('', '', tools, 'button').setAttribute('data-gesture', '');
  add('', 'g4-map-note', mapWrap, 'p');
  add('g4-nearby', '', mapWrap);
  add('g4-legal', '', mapWrap);
  add('btn-share', '', result, 'button');
  add('g4-skip', '', doc.body, 'button');
  add('g4-show-known', '', doc.body, 'button');
  add('g4-list-title', '', doc.body, 'h3');
  add('btn-send', '', doc.body, 'button');
  add('btn-itinerary', '', doc.body, 'button');
  add('btn-restart', 'hidden', doc.body, 'button');
  add('btn-history', 'hidden', doc.body, 'button');
  add('cta-block', 'hidden', doc.body);
  add('trip-tab', '', doc.body, 'button');
  const input = add('input', '', doc.body, 'textarea');
  input.addEventListener('keydown', () => {});
  input.addEventListener('input', () => {});
  return { doc, messages, get: (id) => doc.getElementById(id) };
}

let appSeq = 0;
async function mountApp(page, routes) {
  const saved = ['document', 'window', 'location', 'sessionStorage', 'fetch', 'CustomEvent', 'matchMedia']
    .map(k => [k, globalThis[k]]);
  const calls = [];
  const handler = (url, init = {}) => {
    const method = String(init.method || 'GET').toUpperCase();
    calls.push({ method, url: String(url), body: init.body ? JSON.parse(init.body) : null });
    const key = `${method} ${String(url).split('?')[0]}`;
    const h = routes[key];
    if (!h) return { ok: false, status: 404, json: async () => ({ detail: 'offline 404' }) };
    return h({ url: String(url), body: init.body ? JSON.parse(init.body) : null });
  };
  globalThis.document = page.doc;
  globalThis.window = {
    location: { search: '' },
    dispatchEvent(ev) { if (ev.type === 'wtt:chat-result') page.chatResults.push(ev.detail); },
  };
  globalThis.location = { search: '' };
  globalThis.sessionStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
  globalThis.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  if (typeof globalThis.CustomEvent !== 'function') {
    globalThis.CustomEvent = class { constructor(type, opts = {}) { this.type = type; this.detail = opts.detail; } };
  }
  globalThis.fetch = async (url, init = {}) => {
    const r = handler(url, init);
    return { ok: r.ok === undefined ? true : !!r.ok, status: r.status || 200, json: async () => (r.json ? r.json() : (r.body ?? {})) };
  };
  const app = await import('../src/app.js?stability=' + (++appSeq));
  return {
    app, calls,
    get: (id) => page.doc.getElementById(id),
    restore() {
      for (const [k, v] of saved) if (v === undefined) delete globalThis[k]; else globalThis[k] = v;
    },
  };
}

async function drain(ms = 60) {
  await new Promise(r => setTimeout(r, ms));
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
}

async function settle(page, timeoutMs = 2500) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const send = page.get('btn-send');
    const busyOff = send && send.disabled === false
      && page.get('messages')?.getAttribute('aria-busy') === 'false'
      && page.get('loading')?.classList.contains('hidden');
    if (busyOff && !page.doc.querySelector('#typing')) return;
    await new Promise(r => setImmediate(r));
  }
  throw new Error('等待聊天流结束超时');
}

async function sendText(page, text) {
  page.get('input').value = text;
  await page.get('btn-send').click();
  await settle(page);
}

const buttons = (page) => page.doc.querySelectorAll('button');
const findButton = (page, re) => buttons(page).find(b => re.test(b.textContent || '')) || null;

// ────────────────────────── 共用响应构造 ──────────────────────────

function knownInfoView(overrides = {}) {
  return {
    empty: false, ready: false, turn: 1,
    groups: [
      { field: 'destination', label: '目的地', kind: 'scalar', value: '成都', editable: true, list_field: false },
    ],
    missing: [{ field: 'primary', label: '动机', priority: 1, blocking_ready: true }],
    ...overrides,
  };
}

function chatLegacyReply(overrides = {}) {
  return {
    session_id: 's1', reply: '好的，先聊聊需求。', profile: {}, summary: '',
    ready: false, turn: 1, known_info: knownInfoView(),
    ...overrides,
  };
}

function correctionResultBody(turn = 2) {
  return {
    ok: true, session_id: 's1',
    profile: { primary: '放松身心' }, summary: '放松身心', ready: false, turn,
    known_info: knownInfoView({
      ready: false, turn,
      groups: [...knownInfoView().groups,
        { field: 'primary', label: '动机', kind: 'scalar', value: '放松身心', editable: true, list_field: false }],
      missing: [],
    }),
    applied: [{ field: 'primary', op: 'replace', ok: true }],
  };
}

async function confirmMotivationCard(page) {
  const radio = page.doc.querySelectorAll('input').find(i => i.type === 'radio');
  assert.ok(radio, '动机卡应渲染单选项');
  radio.onchange();
  const save = findButton(page, /确认选择/);
  assert.ok(save, '动机卡应有确认按钮');
  save.click();
  await settle(page);
}

// ────────────────────────── 1. TDZ：真实 me.html 路径不抛错 ──────────────────────────

test('US4-TDZ 仿真实 me.html 路径直接 import memory-panel 不抛错且面板可用', async () => {
  const doc = createDoc();
  const pane = fakeNode(doc, 'section', 'pane-longterm', 'pane');
  doc.body.appendChild(pane);
  const meContent = fakeNode(doc, 'div', 'me-content');
  doc.body.appendChild(meContent);
  const msgEl = fakeNode(doc, 'div', 'ltm-msg'); pane.appendChild(msgEl);
  const listEl = fakeNode(doc, 'div', 'ltm-list'); pane.appendChild(listEl);
  const candEl = fakeNode(doc, 'div', 'ltm-candidates'); pane.appendChild(candEl);
  const autoToggle = fakeNode(doc, 'input', 'ltm-auto-extract'); pane.appendChild(autoToggle);
  const refreshBtn = fakeNode(doc, 'button', 'ltm-btn-refresh'); pane.appendChild(refreshBtn);
  doc.body.appendChild(fakeNode(doc, 'button', 'tab-longterm'));

  const savedDoc = globalThis.document;
  const savedFetch = globalThis.fetch;
  const savedHosted = globalThis.__WTT_MEMORY_PANEL_HOSTED__;
  delete globalThis.__WTT_MEMORY_PANEL_HOSTED__; // 直接加载路径：无页面适配器托管标记
  const calls = [];
  globalThis.document = {
    ids: doc.ids,
    getElementById: (id) => doc.getElementById(id),
    querySelector: (sel) => doc.querySelector(sel),
    createElement: (tag) => fakeNode(doc, tag),
    body: doc.body,
  };
  globalThis.fetch = async (url, init = {}) => {
    calls.push({ method: String(init.method || 'GET').toUpperCase(), url: String(url) });
    const body = {
      items: [],
      profile_doc: { title: '旅行画像', sections: [{ heading: '偏好', content: '喜欢博物馆' }] },
      edit_log: [], strong_intent_constraints: [], auto_write_state: null,
    };
    return { ok: true, status: 200, json: async () => body };
  };
  try {
    let err = null;
    let mod = null;
    try {
      mod = await import('../src/memory-panel.js?stability-tdz=1');
    } catch (e) { err = e; }
    assert.equal(err, null,
      '真实 me.html 路径（静态 pane + createElement/appendChild）import 不得抛 TDZ 错误: '
      + (err && (err.message || err)));
    assert.equal(typeof mod.normalizeProfileDoc, 'function', '模块导出可用');
    const host = pane.querySelector('#profile-doc-host') || pane.children.find(c => c.id === 'profile-doc-host');
    assert.ok(host, '自挂载必须创建画像面板宿主 #profile-doc-host');
    await new Promise(r => setImmediate(r));
    await new Promise(r => setImmediate(r));
    assert.ok(host.innerHTML.includes('旅行画像') || host.textContent.includes('旅行画像'),
      '面板应经真实接口读取并渲染画像');
    assert.ok(calls.some(c => c.url === '/api/memories?view=013'), '画像应经 /api/memories?view=013 读取');
    assert.ok(calls.some(c => c.url === '/api/memories'), '长期记忆列表应自动加载');
  } finally {
    globalThis.document = savedDoc;
    globalThis.fetch = savedFetch;
    if (savedHosted === undefined) delete globalThis.__WTT_MEMORY_PANEL_HOSTED__;
    else globalThis.__WTT_MEMORY_PANEL_HOSTED__ = savedHosted;
  }
});

// ────────────────────────── 2. 严重①：重试 host 堆叠可重复发消息 ──────────────────────────

test('US4-严重① 接话连续失败只保留一张重试卡，不堆叠出多张可各自重发的卡', async (t) => {
  const page = buildChatPage();
  page.chatResults = [];
  let chatCalls = 0;
  const app = await mountApp(page, {
    'GET /api/stats': () => ({ json: async () => ({ chat_configured: true, attractions: 3, crowd_index: 1 }) }),
    'GET /api/auth/me': () => ({ json: async () => ({ user: null }) }),
    'POST /api/chat': () => {
      chatCalls += 1;
      if (chatCalls === 1) return { json: async () => chatLegacyReply() };
      return { json: async () => ({ session_id: 's1', reply: '' }) }; // 接话与重试都失败
    },
    'POST /api/session/s1/corrections': () => ({ json: async () => correctionResultBody() }),
  });
  t.after(app.restore);
  await sendText(page, '周末想去成都逛逛');
  await confirmMotivationCard(page);
  const retryAfterFirst = buttons(page).filter(b => /重试发送/.test(b.textContent || '')).length;
  assert.equal(retryAfterFirst, 1, '首次接话失败应只有一张重试卡');
  const retryBtn = findButton(page, /重试发送/);
  retryBtn.click();
  await settle(page);
  const retryAfterSecond = buttons(page).filter(b => /重试发送/.test(b.textContent || '')).length;
  assert.equal(retryAfterSecond, 1, '重试再失败不得堆叠第二张重试卡（堆叠=可重复发消息）');
  assert.equal(chatCalls, 3, '重试只重发聊天，不重复提交清单纠正');
  await drain();
});

// ────────────────────────── 3. 严重②：清单 GET 非超时错误不吞、不清 expired ──────────────────────────

test('US4-严重② known-info load：404 置 expired 并如实报错；500 报错不清 expired', async (t) => {
  const { createController } = await import('../src/known-info.js');
  const view = knownInfoView();
  let mode = 'ok';
  const ctrl = createController({
    sessionId: 's1',
    fetchImpl: async () => {
      if (mode === '404') return { ok: false, status: 404, json: async () => ({ detail: 'not found' }) };
      if (mode === '500') return { ok: false, status: 500, json: async () => ({ detail: 'boom' }) };
      if (mode === 'timeout') { const e = new Error('timeout'); e.name = 'TimeoutError'; throw e; }
      return { ok: true, status: 200, json: async () => view };
    },
  });
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, false, '成功读取后 expired 保持 false');
  assert.equal(ctrl.getState().error, '');

  mode = '500';
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, false, 'GET 500 是暂时性错误，不得误置会话不可用');
  assert.ok(ctrl.getState().error.includes('清单'), 'GET 500 必须给出可读错误，不得静默');

  mode = 'timeout';
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, false, 'GET 超时不得置 expired');
  assert.ok(ctrl.getState().error.includes('超时'), '超时错误必须以超时口径提示，不得吞掉');

  mode = '404';
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, true, 'GET 404（会话不可用）必须置 expired，不得吞掉');
  assert.ok(ctrl.getState().error.includes('会话') || ctrl.getState().error.includes('清单'),
    'GET 404 必须给出可读错误，不得静默: ' + ctrl.getState().error);

  mode = '500';
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, true, 'expired 只随成功读取恢复，暂时性错误不得清 expired');

  mode = 'timeout';
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, true, '超时也不得清 expired');

  mode = 'ok';
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, false, '随后成功读取应恢复可用（清 expired）');
  assert.equal(ctrl.getState().error, '');
});

test('US4-严重② refreshFromChat：快照兜底不清 expired，权威清单才清', async (t) => {
  const { createController } = await import('../src/known-info.js');
  const view = knownInfoView();
  let get404 = false;
  const ctrl = createController({
    sessionId: 's1',
    fetchImpl: async () => (get404
      ? { ok: false, status: 404, json: async () => ({ detail: 'not found' }) }
      : { ok: true, status: 200, json: async () => view }),
  });
  await ctrl.load('s1');
  get404 = true;
  await ctrl.load('s1');
  assert.equal(ctrl.getState().expired, true, '前置：404 已置 expired');
  const before = ctrl.getState();
  // app.js 确认路径 GET 失败时会带上快照 + 降级标记
  const out = await ctrl.refreshFromChat({
    session_id: 's1', ready: true, turn: 9, summary: '新摘要',
    known_info: before.view, known_info_degraded: true,
  });
  assert.equal(ctrl.getState().expired, true, '快照兜底不是权威清单，不得清 expired');
  assert.ok(ctrl.getState().error.length > 0, '快照兜底必须如实提示清单读取失败');
  assert.equal(ctrl.getState().ready, before.ready, '快照兜底不得混显新旧 ready');
  // 权威清单（聊天响应自带）才允许清 expired
  get404 = false;
  await ctrl.refreshFromChat({ session_id: 's1', ready: true, turn: 9, known_info: knownInfoView({ ready: true, turn: 9 }) });
  assert.equal(ctrl.getState().expired, false, '权威清单读取成功后清 expired');
  assert.equal(ctrl.getState().error, '');
  void out;
});

// ────────────────────────── 4. 中等：忙碌守卫收敛 + loadHistory 缺 busy 守卫 ──────────────────────────

test('US4-中等① app.js 忙碌守卫收敛为单点 actionBusy，loadHistory 带 busy 守卫', () => {
  const js = SRC('../src/app.js');
  assert.ok(!js.includes('busy || knownState?.busy'),
    '忙碌守卫散落多处，必须收敛为单点判断（actionBusy）');
  const loadStart = js.indexOf('async function loadHistory');
  assert.ok(loadStart > 0, 'loadHistory 存在');
  const loadBody = js.slice(loadStart, loadStart + 400);
  assert.ok(/actionBusy\(\)/.test(loadBody), 'loadHistory 必须带忙碌守卫（当前缺 busy 检查）');
  assert.ok(js.includes('const actionBusy'), '必须存在单一守卫入口 actionBusy');
});

// ────────────────────────── 5. 中等：超时错误多套风格收敛 ──────────────────────────

test('US4-中等② 超时错误风格统一：app.js 单一超时文案，getJSON 超时同样口径', () => {
  const js = SRC('../src/app.js');
  assert.ok(!js.includes("'清单读取超时'"), 'app.js 不得再有一套独立超时文案（应复用统一口径）');
  const occurrences = js.split('TIMEOUT_ERROR_TEXT').length - 1;
  assert.ok(occurrences >= 3, '统一超时文案常量必须声明并在 requestError/getJSON 两处复用');
  assert.ok(js.includes("'等待超时，请先核对当前记录再继续。'"), '统一文案保持既有口径');
  assert.ok((js.match(/等待超时，请先核对当前记录再继续。/g) || []).length === 1,
    '统一超时文案只定义一次');
});

// ────────────────────────── 6. 中等：提案失败残留无按钮旧卡 ──────────────────────────

test('US4-中等③ 提案确认失败后卡片保留按钮可重试，不残留无按钮旧卡', async (t) => {
  const page = buildChatPage();
  page.chatResults = [];
  let chatCalls = 0;
  let modifyCalls = 0;
  const itin = makeItineraryPresentation();
  const app = await mountApp(page, {
    'GET /api/stats': () => ({ json: async () => ({ chat_configured: true, attractions: 3, crowd_index: 1 }) }),
    'GET /api/auth/me': () => ({ json: async () => ({ user: null }) }),
    'POST /api/chat': () => {
      chatCalls += 1;
      if (chatCalls === 1) {
        return { json: async () => chatLegacyReply({
          ready: true, turn: 2,
          itinerary: { ...itin, session_id: 's1' },
          known_info: knownInfoView({ ready: true, turn: 2, missing: [] }),
        }) };
      }
      return { json: async () => chatLegacyReply({
        ready: true, turn: 3,
        proposal: { action: 'remove', target: '宽窄巷子', reason: '临时不想去' },
        known_info: knownInfoView({ ready: true, turn: 3, missing: [] }),
      }) };
    },
    'POST /api/itinerary/modify': () => { modifyCalls += 1; return { ok: false, status: 500, json: async () => ({ detail: 'boom' }) }; },
  });
  t.after(app.restore);
  await sendText(page, '生成一下行程');
  try { await sendText(page, '把宽窄巷子去掉'); } catch (e) {
    console.error('DBG-timeout', e.message);
    console.error('DBG busy', page.get('btn-send').disabled, page.get('messages').getAttribute('aria-busy'),
      JSON.stringify(page.doc.querySelector('#typing') ? 'typing' : 'no-typing'));
    console.error('DBG body', JSON.stringify(page.doc.body.textContent.slice(-300)));
    console.error('DBG calls', JSON.stringify(app.calls));
    throw e;
  }
  const confirmBtn = findButton(page, /确认修改/);
  assert.ok(confirmBtn, '提案卡应出现确认修改按钮');
  confirmBtn.click();
  await settle(page);
  assert.ok(modifyCalls >= 1, '确认修改应发起 /api/itinerary/modify');
  const stillThere = findButton(page, /确认修改/);
  assert.ok(stillThere, '提案失败不得残留无按钮旧卡（按钮必须恢复可重试）');
  const stillDisabled = stillThere.disabled === true;
  assert.equal(stillDisabled, false, '失败后确认按钮必须恢复可用');
  await drain();
});

// ────────────────────────── 7. 中等：确认锁撤回后不重弹卡 ──────────────────────────

test('US4-中等④ 清单撤回 primary 后（视图不再含 primary）应重新弹出动机卡', async (t) => {
  const page = buildChatPage();
  page.chatResults = [];
  let chatCalls = 0;
  let retraced = false; // 第二轮：服务端视图里 primary 已被撤回
  const app = await mountApp(page, {
    'GET /api/stats': () => ({ json: async () => ({ chat_configured: true, attractions: 3, crowd_index: 1 }) }),
    'GET /api/auth/me': () => ({ json: async () => ({ user: null }) }),
    'POST /api/chat': () => {
      chatCalls += 1;
      const info = retraced
        ? knownInfoView({ turn: 3 }) // primary 缺席 = 已被撤回
        : knownInfoView();
      if (chatCalls === 1) return { json: async () => chatLegacyReply({ known_info: info }) };
      return { json: async () => chatLegacyReply({ turn: 3, known_info: info }) }; // 自动接话成功
    },
    'POST /api/session/s1/corrections': () => ({ json: async () => correctionResultBody() }),
  });
  t.after(app.restore);
  await sendText(page, '周末想去成都逛逛');
  await confirmMotivationCard(page); // 确认锁成立
  retraced = true;                    // 用户随后撤回了 primary（服务端视图不再含 primary）
  await sendText(page, '再帮我看看别的');
  const card = page.doc.querySelectorAll('legend').find(l => /这次更想怎么度过？/.test(l.textContent || ''));
  assert.ok(card, '确认锁撤回后（清单不再含 primary）必须重新弹出动机卡，不得被旧确认锁压住');
  await drain();
});

// ────────────────────────── 8. 轻微：#profile / ready 多写入点收敛 ──────────────────────────

test('US4-轻微 #profile 空态与 ready 写入收敛到单点', () => {
  const js = SRC('../src/app.js');
  assert.ok(!js.includes("$('#profile').innerHTML"),
    '#profile 直接 innerHTML 写入点应收敛（统一走渲染入口）');
  assert.equal((js.match(/readyForItinerary = false;/g) || []).length, 1,
    'readyForItinerary = false 只允许出现在声明处，状态翻转一律走 updateReady');
});

// ────────────────────────── 9. 视觉清零 ──────────────────────────

function cssRootVars(file) {
  const css = SRC(file);
  const m = css.match(/:root\s*{([^}]*)}/);
  const vars = {};
  if (m) {
    for (const line of m[1].split(';')) {
      const kv = line.match(/(--[a-z0-9-]+)\s*:\s*([^;]+)/i);
      if (kv) vars[kv[1].trim()] = kv[2].trim();
    }
  }
  return { css, vars };
}

test('US4-视觉 discover.css 独立 :root 清零：色值与 style.css 冻结 token 逐一对齐', () => {
  const style = cssRootVars('../src/style.css');
  const discover = cssRootVars('../src/discover.css');
  assert.ok(discover.vars['--ink'], 'discover.css 仍需定义别名（不新增第三套色值）');
  const map = { '--ink': '--fg', '--teal': '--accent', '--muted': '--fg-mute', '--paper': '--bg', '--rule': '--line' };
  for (const [alias, token] of Object.entries(map)) {
    assert.equal(
      (discover.vars[alias] || '').toLowerCase(),
      (style.vars[token] || '').toLowerCase(),
      `discover.css ${alias} 必须等于 style.css ${token}（单点 token）`);
  }
  assert.ok(!/61726d/i.test(discover.css), '旧灰 #61726d 不得残留');
});

test('US4-视觉 旧蓝旧灰零生效（evidence / known-info / admin）', () => {
  const evidence = SRC('../src/evidence.css');
  for (const bad of ['#6b7280', '#2563eb', '#93c5fd', '#1d4ed8', '#eff6ff', '#d8dee8', '#374151']) {
    assert.ok(!evidence.toLowerCase().includes(bad), `evidence.css 不得残留 ${bad}`);
  }
  const ki = SRC('../src/known-info.css');
  assert.ok(!ki.includes('rgba(76, 141, 255'), 'known-info.css 旧蓝 hover 必须清零');
  assert.ok(!ki.includes('rgba(76,141,255'), 'known-info.css 旧蓝 hover 必须清零（紧凑写法）');
  const admin = SRC('../admin.html');
  for (const bad of ['#777', '#888', '#999', '#666', '#555', '#1a1a1a']) {
    const re = new RegExp(bad.replace('#', '#') + '(?![0-9a-fA-F])', 'i');
    assert.ok(!re.test(admin), `admin.html 中性灰不得残留 ${bad}`);
  }
});

test('US4-视觉 memory-panel.css 补齐 :focus-visible，键盘聚焦可见', () => {
  const css = SRC('../src/memory-panel.css');
  assert.ok(css.includes(':focus-visible'), 'memory-panel.css 必须提供 :focus-visible 聚焦环');
  assert.ok(css.includes('var(--focus)'), '聚焦环必须复用全局 --focus token（有明确用途的焦点蓝）');
});

test('US4-视觉 style.css 禁用态与输入边界收敛到冻结 token；焦点蓝保留', () => {
  const { css, vars } = cssRootVars('../src/style.css');
  assert.ok(/button:disabled\s*{[^}]*var\(--btn-disabled-opacity\)/.test(css),
    '禁用态透明度必须复用 --btn-disabled-opacity token');
  assert.ok(!/border:\s*1px solid var\(--fg-mute\)/.test(css),
    '输入边界不得误用文本色 --fg-mute（应统一走 --line）');
  assert.equal((vars['--fg-mute'] || '').toLowerCase(), '#596b63', '纸色下深绿文本 token 保持 #596B63');
  assert.ok(css.includes('--focus: #2159A6'), '有明确用途的焦点蓝 --focus 必须保留');
});
