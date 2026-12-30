// 014 US2 · I2 组件挂载到真实页面集成测试（离线，无网络、无模型、无主库）
// 接线目标：web/src/app.js（唯一写者）——把 P10 组件接进真实聊天/个人页：
//   mountProfilePanel → 已随 I3-B（反馈 53）撤出聊天页，画像只留个人页 /me（用例①②语义反转）
//   mountAutoWriteState → 设置面板（三态如实，总闸关闭零自动写）
//   mountLocationBar → 已随 I3-B（反馈 54 前端部分）撤出聊天页（用例④语义反转）；
//   renderWeatherBackupCard → 聊天页动态宿主保留，继续读同会话坐标接口
// 数据一律经既有真实接口读写：/api/memories*、/api/weather*、/api/chat。

import test from 'node:test';
import assert from 'node:assert/strict';
import { makeItineraryPresentation, makeStop } from './helpers-014.js';

// ────────────────────────── 离线 DOM 夹具（与 us1 同构，扩展 pane 元素） ──────────────────────────

class FakeClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set((this.el.getAttribute('class') || '').split(/\s+/).filter(Boolean)); }
  _save(s) { this.el.setAttribute('class', [...s].join(' ')); }
  add(...n) { const s = this._set(); n.forEach(x => s.add(x)); this._save(s); }
  remove(...n) { const s = this._set(); n.forEach(x => s.delete(x)); this._save(s); }
  contains(n) { return this._set().has(n); }
  toggle(n, force) {
    const s = this._set();
    const on = force === undefined ? !s.has(n) : !!force;
    if (on) s.add(n); else s.delete(n);
    this._save(s);
    return on;
  }
}

function matches(el, selector) {
  return selector.split(',').map(s => s.trim()).filter(Boolean).some(part => matchOne(el, part));
}

function matchOne(el, part) {
  const segs = part.trim().split(/\s+/);
  const last = segs[segs.length - 1];
  if (!matchSimple(el, last)) return false;
  let cur = el.parentNode;
  for (let i = segs.length - 2; i >= 0; i--) {
    while (cur && !matchSimple(cur, segs[i])) cur = cur.parentNode;
    if (!cur) return false;
    cur = cur.parentNode;
  }
  return true;
}

function matchSimple(el, sel) {
  if (sel === '*') return true;
  if (sel.startsWith('#')) return el.getAttribute('id') === sel.slice(1);
  if (sel.startsWith('.')) return el.classList.contains(sel.slice(1));
  if (sel.startsWith('[')) {
    const m = sel.match(/^\[([^=\]]+)(?:="([^"]*)")?\]$/);
    if (!m) return false;
    const v = el.getAttribute(m[1]);
    return m[2] === undefined ? v !== null : v === m[2];
  }
  return el.tagName === sel.toUpperCase();
}

class FakeNode {
  constructor(tag, doc, { id, className, text } = {}) {
    this.tagName = String(tag).toUpperCase();
    this.doc = doc;
    this.attributes = new Map();
    this.children = [];
    this.parentNode = null;
    this.listeners = new Map();
    this.dataset = new Proxy({}, {
      set: (_, k, v) => {
        const attr = 'data-' + String(k).replace(/[A-Z]/g, c => '-' + c.toLowerCase());
        this.setAttribute(attr, v);
        return true;
      },
      get: (_, k) => {
        const attr = 'data-' + String(k).replace(/[A-Z]/g, c => '-' + c.toLowerCase());
        return this.getAttribute(attr) ?? undefined;
      },
    });
    this.style = {};
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.type = '';
    this.draggable = false;
    this.clientWidth = 0;
    this.clientHeight = 0;
    this.scrollTop = 0;
    this.scrollHeight = 0;
    this.classList = new FakeClassList(this);
    this.onclick = null;
    this._text = '';
    if (id) this.setAttribute('id', id);
    if (className) this.setAttribute('class', className);
    if (text != null) this._text = String(text);
  }
  get textContent() {
    return this._text + this.children.map(c => c.textContent).join('');
  }
  set textContent(v) {
    this._text = v == null ? '' : String(v);
    this.children = [];
  }
  get innerHTML() { return this._html || ''; }
  set innerHTML(html) {
    const raw = String(html == null ? '' : html);
    this.doc.htmlWrites.push({ tag: this.tagName, id: this.getAttribute('id'), html: raw });
    this._html = raw;
    this.children = [];
    this._text = '';
    const re = /<([a-zA-Z][\w-]*)([^>]*?)\/?>([^<]*)(?:<\/\1>)?/g;
    let m;
    while ((m = re.exec(raw))) {
      const el = this.doc.createElement(m[1]);
      const attrRe = /([a-zA-Z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/g;
      let a;
      while ((a = attrRe.exec(m[2]))) {
        const val = a[2] ?? a[3] ?? a[4] ?? '';
        el.setAttribute(a[1], val);
      }
      if (m[3]) el._text = m[3];
      this.appendChild(el);
    }
  }
  get id() { return this.getAttribute('id') || ''; }
  set id(v) { this.setAttribute('id', v); }
  get className() { return this.getAttribute('class') || ''; }
  set className(v) { this.setAttribute('class', v); }
  get firstChild() { return this.children[0] || null; }
  get parentElement() { return this.parentNode; }
  setAttribute(name, value) {
    this.attributes.set(String(name), String(value));
    if (String(name) === 'id') this.doc.ids.set(String(value), this);
  }
  getAttribute(name) { return this.attributes.has(String(name)) ? this.attributes.get(String(name)) : null; }
  removeAttribute(name) { this.attributes.delete(String(name)); }
  append(...items) {
    for (const item of items) {
      if (item == null) continue;
      if (typeof item === 'string' || typeof item === 'number') {
        const t = this.doc.createElement('#text');
        t._text = String(item);
        this.appendChild(t);
      } else {
        this.appendChild(item);
      }
    }
  }
  appendChild(el) {
    if (!el || typeof el !== 'object') return el;
    if (el.parentNode) {
      const idx = el.parentNode.children.indexOf(el);
      if (idx >= 0) el.parentNode.children.splice(idx, 1);
    }
    el.parentNode = this;
    this.children.push(el);
    return el;
  }
  replaceChildren(...items) {
    for (const c of this.children) {
      c.parentNode = null;
      const cid = c.getAttribute('id');
      if (cid && this.doc?.ids?.get(cid) === c) this.doc.ids.delete(cid);
    }
    this.children = [];
    this._text = '';
    this.append(...items);
  }
  remove() {
    if (this.parentNode) {
      const idx = this.parentNode.children.indexOf(this);
      if (idx >= 0) this.parentNode.children.splice(idx, 1);
      this.parentNode = null;
    }
    const id = this.getAttribute('id');
    if (id && this.doc?.ids?.get(id) === this) this.doc.ids.delete(id);
  }
  contains(el) {
    if (el === this) return true;
    return this.children.some(c => c.contains(el));
  }
  closest(sel) {
    let cur = this;
    while (cur) { if (matchSimple(cur, sel)) return cur; cur = cur.parentNode; }
    return null;
  }
  querySelectorAll(selector) {
    const out = [];
    const walk = (n) => {
      for (const c of n.children) {
        if (matches(c, selector)) out.push(c);
        walk(c);
      }
    };
    walk(this);
    return out;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set());
    this.listeners.get(type).add(fn);
  }
  removeEventListener(type, fn) { this.listeners.get(type)?.delete(fn); }
  dispatchEvent(ev) {
    const event = {
      type: ev?.type || String(ev),
      target: this, currentTarget: this,
      detail: ev?.detail, dataTransfer: ev?.dataTransfer,
      defaultPrevented: false,
      preventDefault() { this.defaultPrevented = true; },
      stopPropagation() {},
    };
    for (const fn of this.listeners.get(event.type) || []) fn(event);
    if (event.type === 'click' && typeof this.onclick === 'function') this.onclick(event);
    return !event.defaultPrevented;
  }
  click() { return this.dispatchEvent({ type: 'click' }); }
  focus() {}
  scrollIntoView() {}
}

function createPage(routes, opts = {}) {
  const ids = new Map();
  const doc = {
    body: new FakeNode('body', null),
    ids,
    htmlWrites: [],
    xssFired: [],
    activeElement: null,
    readyState: 'complete',
    events: [],
    createElement(tag) { return new FakeNode(tag, doc); },
    getElementById(id) { return ids.get(String(id)) || null; },
    querySelector(sel) {
      if (sel.startsWith('#')) return ids.get(sel.slice(1)) || doc.body.querySelector(sel);
      return doc.body.querySelector(sel);
    },
    querySelectorAll(sel) { return doc.body.querySelectorAll(sel); },
  };
  doc.body.doc = doc;

  const add = (tag, id, className, parent = doc.body) => {
    const el = doc.createElement(tag);
    if (id) el.setAttribute('id', id);
    if (className) el.setAttribute('class', className);
    parent.appendChild(el);
    return el;
  };
  const layout = add('div', null, 'layout');
  const paneSwitch = add('div', null, 'pane-switch', layout);
  const cta = add('button', 'conv-tab', '', paneSwitch);
  cta.setAttribute('aria-controls', 'conversation');
  const tripTab = add('button', 'trip-tab', '', paneSwitch);
  tripTab.setAttribute('aria-controls', 'trip');
  const chatPane = add('main', null, 'chat-pane', layout);
  const messages = add('div', 'messages', 'messages', chatPane);
  add('div', 'welcome', '', messages);
  add('div', 'conversation-list', '', messages);
  add('div', 'loading', 'hidden', messages);
  add('span', 'loading-text', '', messages);
  add('textarea', 'input', '', chatPane);
  add('button', 'btn-send', '', chatPane);
  add('div', 'starters', '', chatPane);
  const st = add('button', null, 'st', doc.body);
  st.textContent = '生成成都一日行程';
  add('span', 'stats', '', doc.body);
  add('span', 'user-box', '', doc.body);
  add('div', 'service-note', 'hidden', doc.body);
  add('button', 'btn-restart', 'hidden', doc.body);
  add('button', 'btn-history', 'hidden', doc.body);
  add('div', 'history-drawer', 'hidden', doc.body);
  add('div', 'history-list', '', doc.body);
  add('button', 'history-close', '', doc.body);
  add('div', 'profile', '', layout);
  add('div', 'cta-block', 'hidden', layout);
  add('button', 'btn-itinerary', '', doc.body);
  add('div', 'g4-status', '', doc.body);
  add('div', 'g4-stale', 'hidden', doc.body);
  add('button', 'g4-return', 'hidden', doc.body);
  const result = add('div', 'result-block', 'hidden', layout);
  add('h3', 'g4-title', '', result);
  add('span', 'g4-total', '', result);
  add('div', 'g4-route', '', result);
  add('div', 'narrative', '', result);
  add('div', 'assessment', '', result);
  add('div', 'timeline', '', result);
  const mapWrap = add('div', 'g4-map-wrap', '', result);
  const map = add('div', 'map', '', mapWrap);
  const tools = add('div', 'g4-map-tools', '', mapWrap);
  add('button', null, '', tools).setAttribute('data-fit', '');
  add('button', null, '', tools).setAttribute('data-gesture', '');
  add('p', null, 'g4-map-note', mapWrap);
  add('div', null, 'g4-nearby', mapWrap);
  add('div', 'g4-legal', '', mapWrap);
  add('button', 'btn-share', '', result);
  add('button', 'g4-skip', '', doc.body);
  add('button', 'g4-show-known', '', doc.body);
  add('h3', 'g4-list-title', '', doc.body);
  add('div', 'share-modal', 'hidden', doc.body);
  add('input', 'share-title', '', doc.body);
  add('textarea', 'share-body', '', doc.body);
  add('div', 'share-error', '', doc.body);
  add('button', 'share-close', '', doc.body);
  add('button', 'share-submit', '', doc.body);
  void map; void cta;

  // 014 US2 页面元素：个人页长term面板 / 设置面板
  if (opts.longterm) {
    const pane = add('section', 'pane-longterm', 'pane hidden', layout);
    add('div', 'me-content', 'hidden', doc.body);
    add('div', 'ltm-msg', '', pane);
    add('div', 'ltm-list', '', pane);
    add('div', 'ltm-candidates', '', pane);
    add('input', 'ltm-auto-extract', '', pane);
    add('button', 'ltm-btn-refresh', '', pane);
  }
  if (opts.settings) {
    const pane = add('section', 'pane-settings', 'pane hidden', layout);
    add('div', 'need-login', 'hidden', doc.body);
    add('button', 'set-save', '', pane);
    add('button', 'btn-logout', '', pane);
    add('button', 'btn-gologin', '', pane);
    add('button', 'btn-ai', '', pane);
  }

  const calls = [];
  const handlerMap = {
    'GET /api/stats': () => ({ chat_configured: true, attractions: 3, crowd_index: 1 }),
    'GET /api/auth/me': () => ({ user: null }),
    ...routes,
  };
  const fetchImpl = async (url, init = {}) => {
    const method = String(init.method || 'GET').toUpperCase();
    const body = init.body ? (typeof init.body === 'string' ? JSON.parse(init.body) : init.body) : null;
    calls.push({ method, url: String(url), body });
    const key = `${method} ${String(url).split('?')[0]}`;
    if (!Object.hasOwn(handlerMap, key)) {
      return { ok: false, status: 404, json: async () => ({ error: 'offline stub: 404' }) };
    }
    const value = handlerMap[key];
    const payload = typeof value === 'function' ? await value({ method, url: String(url), body, init }) : value;
    if (payload && payload.__status) {
      const status = payload.__status;
      return { ok: status >= 200 && status < 300, status, json: async () => payload.body };
    }
    return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(payload)) };
  };

  const chatResults = [];
  const windowStub = {
    location: { search: '' },
    dispatchEvent(ev) {
      doc.events.push({ type: ev.type, detail: ev.detail });
      if (ev.type === 'wtt:chat-result') chatResults.push(ev.detail);
    },
  };
  return { doc, calls, chatResults, fetchImpl, window: windowStub, get: (id) => doc.getElementById(id) };
}

let appSeq = 0;
async function mountApp(page) {
  const saved = ['document', 'window', 'location', 'sessionStorage', 'fetch', 'CustomEvent', 'AbortSignal', 'matchMedia']
    .map(k => [k, globalThis[k]]);
  globalThis.document = page.doc;
  globalThis.window = page.window;
  globalThis.location = { search: '' };
  globalThis.sessionStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
  globalThis.fetch = page.fetchImpl;
  if (typeof globalThis.CustomEvent !== 'function') {
    globalThis.CustomEvent = class CustomEvent {
      constructor(type, opts = {}) { this.type = type; this.detail = opts.detail; }
    };
  }
  globalThis.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  const app = await import('../src/app.js?us2i=' + (++appSeq));
  return {
    app,
    restore() { for (const [k, v] of saved) if (v === undefined) delete globalThis[k]; else globalThis[k] = v; },
  };
}

async function settle(page, timeoutMs = 2500) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    if (page.get('messages')?.getAttribute('aria-busy') === 'false'
        && page.get('loading')?.classList.contains('hidden')
        && !page.doc.getElementById('typing')) return;
    await new Promise(r => setImmediate(r));
  }
  throw new Error('等待聊天流结束超时');
}

async function sendText(page, text) {
  page.get('input').value = text;
  await page.get('btn-send').click();
  await settle(page);
}

async function waitFor(fn, timeoutMs = 2500, label = '条件') {
  const start = Date.now();
  for (;;) {
    const v = fn();
    if (v) return v;
    if (Date.now() - start > timeoutMs) throw new Error('等待超时: ' + label);
    await new Promise(r => setImmediate(r));
  }
}

function allText(page) { return page.doc.body.textContent; }
function buttons(page, root = page.doc.body) { return root.querySelectorAll('button'); }
function findButton(page, pattern, root = page.doc.body) {
  return buttons(page, root).find(b => pattern.test(b.textContent)) || null;
}
function stopNames(page) {
  return page.get('timeline').querySelectorAll('.g4-stop').map(row => {
    return row.querySelector('.g4-stop-body strong')?.textContent || '';
  });
}

function chatReply() {
  return {
    session_id: 'sess-us2',
    mode: 'non_task_chat',
    reply: '好的，先从你的偏好聊起。',
    action_result: { status: 'not_executed', action: 'chat.reply', reason: '非任务式聊天，未发起行程动作' },
    needs_confirmation: null,
    known_info: { groups: [], missing: [] },
    profile: {},
  };
}

function baseItinerary() {
  const it = makeItineraryPresentation();
  return {
    ...it,
    session_id: 'sess-us2',
    weather_backup: {
      summary: '午后有雨，室内备选',
      adopted: false,
      condition: 'rainy',
      stops: [makeStop({ name: '四川博物院', order: 1, indoor_outdoor: 'indoor' })],
    },
  };
}

// ────────────────────────── 1. 画像撤出聊天页（I3-B 反馈 53，语义反转） ──────────────────────────

test('US2 集成① 聊天页不再挂载画像面板（画像只留个人页 /me），聊天全程不读 /api/memories', async (t) => {
  const store = {
    sections: { 偏好: '喜欢博物馆与步行街区', 忌口: '不吃香菜' },
    editLog: [],
  };
  const page = createPage({
    'GET /api/memories': () => ({
      profile_doc: {
        title: '旅行画像',
        sections: Object.entries(store.sections).map(([heading, content]) => ({ heading, content })),
      },
      edit_log: store.editLog,
      strong_intent_constraints: [{ constraint: '不要记与行程无关的健康信息', created_at: '2026-12-30T08:00:00Z' }],
      auto_write_state: { user_enabled: true, global_enabled: true, effective_enabled: true },
    }),
    'PUT /api/memories/profile-doc': (req) => {
      assert.equal(typeof req.body.section, 'string');
      store.sections[req.body.section] = req.body.value;
      store.editLog.push({
        id: 'edit-' + (store.editLog.length + 1),
        section: req.body.section, before: req.body.before, after: req.body.value,
        edited_at: '2026-12-30T09:00:00Z',
      });
      return { ok: true };
    },
    'POST /api/chat': () => chatReply(),
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  // 长term面板是个人页元素；I3-B 后聊天页即使出现该面板也不得挂载画像。
  const pane = page.doc.createElement('section');
  pane.setAttribute('id', 'pane-longterm');
  pane.setAttribute('class', 'pane hidden');
  page.doc.body.querySelector('.layout')?.appendChild(pane);

  // 真实聊天流往返后：画像面板不挂载、不归位、不经接口读取（语义反转）
  await sendText(page, '周末想去成都逛逛');
  assert.match(allText(page), /先从你的偏好聊起/);
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  assert.equal(page.get('us2-profile-host'), null, '聊天页不得再创建画像动态宿主（I3-B 撤下）');
  assert.equal(page.doc.body.querySelectorAll('.profile-doc-panel').length, 0, '聊天页不得出现画像文档面板');
  assert.equal(page.calls.some(c => c.method === 'GET' && /\/api\/memories/.test(c.url)), false,
    '聊天页不得再经 /api/memories 读取画像');
  assert.equal(pane.querySelector('.profile-doc-panel'), null,
    '#pane-longterm 出现后聊天页仍不得挂载画像（画像只留个人页）');
  assert.equal(page.calls.some(c => c.method === 'PUT' && /\/api\/memories\/profile-doc/.test(c.url)), false,
    '聊天页零画像写请求');
});

// ────────────────────────── 2. 缺失 #pane-longterm 时同样不挂载（语义反转） ──────────────────────────

test('US2 集成② 无长term面板时聊天页同样不挂载画像（无动态宿主兜底）', async (t) => {
  const page = createPage({
    'GET /api/memories': () => ({
      profile_doc: { title: '旅行画像', sections: [{ heading: '偏好', content: '喜欢安静' }] },
      edit_log: [],
      strong_intent_constraints: [],
      auto_write_state: null,
    }),
    'POST /api/chat': () => chatReply(),
  });
  const { restore } = await mountApp(page);
  t.after(restore);
  await sendText(page, '随便聊聊');
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  assert.equal(page.get('us2-profile-host'), null, 'I3-B 后聊天页不得再有画像动态宿主兜底');
  assert.equal(page.doc.body.querySelectorAll('.profile-doc-panel').length, 0, '聊天页不得渲染画像文档面板');
  assert.equal(page.calls.some(c => /\/api\/memories/.test(c.url)), false, '聊天页不得读取 /api/memories');
});

// ────────────────────────── 3. 设置面板三态如实（总闸关闭）+ 零自动写 ──────────────────────────

test('US2 集成③ 设置面板三态如实显示总闸关闭，聊天全程零自动写', async (t) => {
  const page = createPage({
    'GET /api/memories': () => ({
      profile_doc: { title: '旅行画像', sections: [{ heading: '偏好', content: 'x' }] },
      edit_log: [],
      strong_intent_constraints: [],
      auto_write_state: { user_enabled: true, global_enabled: false, effective_enabled: false },
    }),
    'POST /api/chat': () => chatReply(),
  }, { settings: true });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '随便聊聊今天的心情');
  assert.match(allText(page), /先从你的偏好聊起/);
  const host = await waitFor(() => {
    const h = page.get('us2-auto-write-host');
    return (h && h.querySelector('.auto-write-state')) ? h : null;
  }, 2500, '设置面板挂载自动记录三态');
  const section = host.querySelector('.auto-write-state');
  assert.equal(section.getAttribute('data-global'), 'off', '总闸关闭如实标注');
  assert.equal(section.getAttribute('data-effective'), 'off', '实际不生效如实标注');
  const values = host.querySelectorAll('.aw-value').map(el => el.textContent);
  assert.deepEqual(values, ['已开启', '已关闭', '已关闭'], '用户开启 / 总闸关闭 / 实际不生效三态如实');
  const note = host.querySelectorAll('.aw-note').map(el => el.textContent).join('');
  assert.match(note, /总闸当前关闭/, '总闸关闭必须显著提示');

  const autoWrites = page.calls.filter(c => c.method !== 'GET' && /\/api\/memories/.test(c.url));
  assert.deepEqual(autoWrites, [], '总闸关闭时前端零自动写（无任何 memories 写请求）');
});

// ────────────────────────── 4. 位置栏撤出聊天页（I3-B 反馈 54 前端部分，语义反转） ──────────────────────────

test('US2 集成④ 聊天页不再挂载位置栏：无位置栏宿主、零坐标读写请求（天气卡坐标口径不变）', async (t) => {
  const saved = [];
  const page = createPage({
    'POST /api/chat': () => chatReply(),
    'GET /api/weather': () => ({
      available: false, status: 'no_coordinates', reason: '未提供有效坐标',
      manual_preview: { notice: '未获取实时天气预报' }, weather_backup: null,
    }),
    'POST /api/weather/coordinates': (req) => {
      saved.push(req.body);
      return {
        session_id: req.body.session_id, coordinates: req.body.coordinates,
        source: req.body.source, city_hint: req.body.city_hint,
        cleared: req.body.coordinates === null,
      };
    },
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '周末想去成都逛逛');
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  // I3-B 后位置栏撤出聊天页：不创建宿主、不渲染位置栏、不发任何坐标读写请求
  assert.equal(page.get('us2-location-host'), null, '聊天页不得再创建位置栏宿主（I3-B 撤下）');
  assert.equal(page.doc.body.querySelectorAll('.g4-location-bar').length, 0, '聊天页不得再渲染位置栏');
  assert.deepEqual(saved, [], '聊天页零坐标保存请求');
  assert.equal(page.calls.some(c => c.method === 'GET' && /\/api\/weather\/coordinates/.test(c.url)), false,
    '聊天页零坐标读取请求');
});

// ────────────────────────── 5. 雨天备选：手动预览与采纳经真实接口，不破坏 I1 ──────────────────────────

test('US2 集成⑤ 天气卡：降级如实提示，雨天手动预览与采纳都经真实接口，采纳后主行程替换', async (t) => {
  const base = baseItinerary();
  const rainyPreview = {
    summary: '按雨天预览的室内备选',
    adopted: false,
    condition: 'rainy',
    preview_stops: [makeStop({ name: '四川博物院', order: 1, indoor_outdoor: 'indoor' })],
    original_stops: base.stops,
  };
  const page = createPage({
    'POST /api/chat': () => ({
      session_id: 'sess-us2',
      mode: 'task_recommendation',
      reply: '按晴天先给你一版行程。',
      itinerary: base,
      action_result: { status: 'executed', action: 'itinerary.generate' },
      needs_confirmation: null,
    }),
    'GET /api/weather': (req) => {
      if (String(req.url).includes('manual_condition=rainy')) {
        return {
          available: false, is_manual: true, condition: 'rainy',
          label: '用户手动选择：雨天（非实时预报）',
          manual_preview: { notice: '手动晴雨预览' },
          weather_backup: rainyPreview,
        };
      }
      return {
        available: false, status: 'no_coordinates', reason: '未提供有效坐标',
        manual_preview: { notice: '未获取实时天气预报' }, weather_backup: null,
      };
    },
    'POST /api/weather/backup/adopt': (req) => {
      assert.equal(req.body.weather_backup_adopted, true, '采纳必须显式 weather_backup_adopted=true');
      return {
        ...base,
        stops: rainyPreview.preview_stops,
        weather_backup: {
          ...rainyPreview,
          adopted: true, changed: true,
          adopted_at: '2026-12-30T10:00:00Z', decided_at: '2026-12-30T10:00:00Z',
        },
      };
    },
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '生成成都一日行程');
  assert.deepEqual(stopNames(page), ['宽窄巷子', '成都博物馆']);
  const host = page.get('us2-weather-host');
  await waitFor(() => host && host.querySelector('.g4-weather-backup'), 2500, '行程渲染后挂载天气备选卡');
  assert.match(host.textContent, /未获取实时天气预报|手动晴雨预览/, '降级如实提示，不编造天气');
  assert.ok(host.querySelector('.g4-weather-preview-item'), '雨天备选预览来自行程数据');

  // 暂不采纳：不发任何采纳请求
  host.querySelectorAll('button').find(b => /暂不采纳/.test(b.textContent)).click();
  await waitFor(() => page.calls.filter(c => c.method === 'GET' && /\/api\/weather\?/.test(c.url)).length >= 2,
    2500, '暂不采纳后卡片按当前数据重渲染');
  assert.equal(page.calls.some(c => c.url === '/api/weather/backup/adopt'), false, '暂不采纳不发采纳请求');

  // 手动雨天预览 → 真实天气接口
  const rainyBtn = host.querySelectorAll('button').find(b => /按雨天预览/.test(b.textContent));
  assert.ok(rainyBtn, '降级时提供手动晴雨预览');
  rainyBtn.click();
  await waitFor(() => page.calls.some(c => c.method === 'GET' && /manual_condition=rainy/.test(c.url)),
    2500, '手动雨天预览必须走真实天气接口');
  await waitFor(() => /室内备选/.test(host.textContent)
    && host.querySelectorAll('button').some(b => /采纳备选/.test(b.textContent)),
    2500, '雨天预览渲染出采纳入口');

  host.querySelectorAll('button').find(b => /采纳备选/.test(b.textContent)).click();
  await waitFor(() => page.calls.some(c => c.method === 'POST' && c.url === '/api/weather/backup/adopt'),
    2500, '采纳必须经真实接口');
  await waitFor(() => stopNames(page).join() === '四川博物院', 2500, '采纳后主行程替换为备选');
  await waitFor(() => /已采纳/.test(host.textContent), 2500, '采纳状态如实显示');

  const adoptCall = page.calls.find(c => c.method === 'POST' && c.url === '/api/weather/backup/adopt');
  assert.ok(Array.isArray(adoptCall.body.backup.preview_stops) && adoptCall.body.backup.preview_stops.length,
    '采纳载荷携带备选预览');
  assert.equal(adoptCall.body.itinerary.stops.length, 2, '采纳载荷携带原行程');

  // 与 I1 已收口逻辑不冲突：确认弹窗未启用、重新生成入口仍在
  assert.equal(page.doc.body.querySelector('.g4-confirm'), null, '采纳流程不进 I1 确认门');
  assert.ok(findButton(page, /重新生成行程/), 'I1 常驻重新生成入口仍在');
});
