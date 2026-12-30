// 014 I3-B · 聊天页布局调整离线集成测试（反馈第 53/55/56 条 + 54 前端移除）
// 覆盖：① 旅行画像撤出聊天页（画像只留 /me）；② 「生成行程/重新生成行程」入口移右栏 #trip；
// ③ 独立「来源与交叉验证」侧栏移除，AI 回复带来源时消息内行内编号引用 + <details> 来源卡；
// ④ 位置栏撤出聊天页（雨天备选卡保留并继续读同会话坐标）。
// 纯离线：无网络、无模型、无主库；FakeLLM 以路由桩代替。

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makeItineraryPresentation, makeStop, makeCitation } from './helpers-014.js';
import { renderInlineSourceCitations } from '../src/evidence.js';

const HERE = dirname(fileURLToPath(import.meta.url));

// ────────────────────────── 离线 DOM 夹具（与 us2 同构，新增右栏 #trip） ──────────────────────────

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

  // I3-B：右栏 #trip side-pane（生成入口新宿主所在）
  const tripPane = add('aside', 'trip', 'side-pane', layout);
  add('div', 'known-info-block', 'side-block', tripPane);

  // 个人页长term面板（用于证明画像不再挂进聊天页）
  if (opts.longterm) {
    const pane = add('section', 'pane-longterm', 'pane hidden', layout);
    add('div', 'me-content', 'hidden', doc.body);
    add('div', 'ltm-msg', '', pane);
    add('div', 'ltm-list', '', pane);
    add('div', 'ltm-candidates', '', pane);
    add('input', 'ltm-auto-extract', '', pane);
    add('button', 'ltm-btn-refresh', '', pane);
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
  const app = await import('../src/app.js?layout=' + (++appSeq));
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
function findButton(page, pattern, root = page.doc.body) {
  return root.querySelectorAll('button').find(b => pattern.test(b.textContent)) || null;
}
function ancestorWithId(el, id) {
  let cur = el;
  while (cur) { if (cur.getAttribute('id') === id) return cur; cur = cur.parentNode; }
  return null;
}

function chatReply(extra = {}) {
  return {
    session_id: 'sess-layout',
    mode: 'non_task_chat',
    reply: '好的，先从你的偏好聊起。',
    action_result: { status: 'not_executed', action: 'chat.reply', reason: '非任务式聊天，未发起行程动作' },
    needs_confirmation: null,
    known_info: { groups: [], missing: [] },
    profile: {},
    ...extra,
  };
}

// ────────────────────────── ① 画像撤出聊天页（53） ──────────────────────────

test('布局① 画像撤出聊天页：聊天往返后不挂载画像面板，也不读 /api/memories（画像只留 /me）', async (t) => {
  const page = createPage({
    'GET /api/memories': () => ({
      profile_doc: { title: '旅行画像', sections: [{ heading: '偏好', content: '喜欢博物馆' }] },
      edit_log: [],
      strong_intent_constraints: [],
      auto_write_state: null,
    }),
    'POST /api/chat': () => chatReply(),
  }, { longterm: true });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '周末想去成都逛逛');
  assert.match(allText(page), /先从你的偏好聊起/);
  // 多轮微任务后仍不得出现画像宿主（原「动态宿主兜底/归位」语义已反转）
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  assert.equal(page.get('us2-profile-host'), null, '聊天页不得再挂载画像面板宿主');
  assert.equal(page.doc.body.querySelectorAll('.profile-doc-panel').length, 0, '聊天页不得出现画像文档面板');
  assert.equal(page.calls.some(c => c.method === 'GET' && /\/api\/memories/.test(c.url)), false,
    '聊天页不得再经 /api/memories 读取画像');
  // 即便个人页长term面板存在，聊天页也不得把画像挂进去
  assert.ok(page.get('pane-longterm'), '夹具应存在 #pane-longterm');
  assert.equal(page.get('pane-longterm').querySelector('.profile-doc-panel'), null,
    '#pane-longterm 出现后聊天页仍不得挂载画像');
});

// ────────────────────────── ② 生成入口移右栏 #trip（55） ──────────────────────────

test('布局② 生成入口挂右栏 #trip：不在对话流内，文案切换与点击行为不变', async (t) => {
  const itin = makeItineraryPresentation({ session_id: 'sess-layout' });
  const page = createPage({
    // 不带 014 接缝字段（mode/action_result 等）→ 非倾听模式，常驻生成入口正常呈现
    'POST /api/chat': () => ({ session_id: 'sess-layout', reply: '好的，先从你的偏好聊起。' }),
    'POST /api/itinerary': () => ({ ...itin, session_id: 'sess-layout' }),
    'GET /api/weather': () => ({
      available: false, status: 'no_coordinates', reason: '未提供有效坐标',
      manual_preview: { notice: '未获取实时天气预报' }, weather_backup: null,
    }),
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '周末想去成都逛逛');
  const host = await waitFor(() => page.get('g4-generate-entry'), 2500, '生成入口宿主出现');
  assert.ok(host, '生成入口宿主必须存在');
  assert.equal(ancestorWithId(host, 'trip'), page.get('trip'), '生成入口必须挂在右栏 #trip 内');
  assert.equal(page.get('messages').contains(host), false, '生成入口不得再出现在对话流（输入框上方）');
  const genBtn = findButton(page, /^生成行程$/);
  assert.ok(genBtn, '尚无行程时入口文案为「生成行程」');
  genBtn.click();
  await waitFor(() => page.calls.some(c => c.method === 'POST' && c.url === '/api/itinerary'),
    2500, '点击生成入口必须请求 /api/itinerary');
  await waitFor(() => findButton(page, /重新生成行程/), 2500, '行程落定后入口文案切换');
  assert.ok(findButton(page, /重新生成行程/), '已有行程时入口文案为「重新生成行程」');
  assert.equal(ancestorWithId(page.get('g4-generate-entry'), 'trip'), page.get('trip'),
    '文案切换后入口仍在右栏 #trip 内');
});

// ────────────────────────── ③ 来源改回复内可展开引用（56） ──────────────────────────

test('布局③a chat.html 已移除独立来源侧栏；行内引用纯函数输出编号 + <details> 来源卡，冲突并列且转义', () => {
  const html = readFileSync(join(HERE, '..', 'chat.html'), 'utf8');
  assert.equal(html.includes('source-evidence-panel'), false, 'chat.html 不得再含 #source-evidence-panel');
  assert.equal(html.includes('evidence-block'), false, 'chat.html 不得再含独立「来源与交叉验证」侧栏面板');

  // 无来源 → 空串（不渲染空引用区）
  assert.equal(renderInlineSourceCitations({}), '');
  assert.equal(renderInlineSourceCitations(null), '');
  assert.equal(renderInlineSourceCitations({ citations: [] }), '');

  // 带来源 → 行内编号引用 + <details> 来源卡
  const one = renderInlineSourceCitations({ citations: [makeCitation({ source_name: '来源甲' })] });
  assert.match(one, /<details/, '来源卡必须是可展开 <details>');
  assert.match(one, /\[1\]/, '来源必须带行内编号 [1]');
  assert.match(one, /来源甲/, '来源名必须呈现');

  const two = renderInlineSourceCitations({
    citations: [makeCitation({ source_name: '来源甲' }), makeCitation({ source_name: '来源乙' })],
  });
  assert.match(two, /\[1\]/);
  assert.match(two, /\[2\]/, '多来源逐条编号');
  assert.equal((two.match(/<details/g) || []).length >= 3, true, '外层计数折叠 + 每卡一个 <details>');

  // 冲突分组：双方并列可见（复用 renderDimensionGroup 的冲突提示），均不隐藏
  const conflict = renderInlineSourceCitations({
    citation_groups: [{
      city: '成都', name: '宽窄巷子', dimension: 'ticket', dimension_label: '门票',
      status: 'conflicting',
      citations: [
        makeCitation({ source_name: '官方口径来源', source_time: '2026-10-29', cross_validation_status: 'conflicting' }),
        makeCitation({ source_name: '另一口径来源', source_time: '2026-11-01', cross_validation_status: 'conflicting' }),
      ],
    }],
  });
  assert.match(conflict, /官方口径来源/);
  assert.match(conflict, /另一口径来源/, '冲突双方必须并列呈现');
  assert.match(conflict, /并列展示/, '冲突提示必须保留');
  assert.equal(/display:\s*none|hidden[^a-z]/.test(conflict), false, '冲突双方均不得被隐藏');

  // 文本转义：来源名中的 HTML 不得原样注入
  const evil = renderInlineSourceCitations({ citations: [makeCitation({ source_name: '<script>alert(1)</script>' })] });
  assert.equal(evil.includes('<script>alert(1)</script>'), false, '来源名必须转义');
  assert.match(evil, /&lt;script&gt;/);
});

test('布局③b 聊天响应带来源时，AI 消息内渲染行内引用；不带来源时不渲染', async (t) => {
  const page = createPage({
    'POST /api/chat': (req) => {
      if (String(req.body?.text).includes('有来源')) {
        return chatReply({
          reply: '这条回复带来源。',
          citations: [makeCitation({ source_name: '成都文旅局公开名录' })],
        });
      }
      return chatReply({ reply: '这条回复没有来源。' });
    },
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '随便聊聊没来源的');
  assert.equal(page.doc.body.querySelectorAll('.msg-inline-sources').length, 0,
    '回复不带来源时不得渲染行内引用区');

  await sendText(page, '来一条有来源的回复');
  const host = await waitFor(() => {
    const hosts = page.doc.body.querySelectorAll('.msg-inline-sources');
    return hosts.length ? hosts[hosts.length - 1] : null;
  }, 2500, '带来源的回复渲染消息内行内引用');
  assert.ok(host, '带来源的 AI 回复必须在消息内渲染行内引用');
  assert.match(host.innerHTML, /\[1\]/, '行内引用必须带编号');
  assert.match(host.innerHTML, /<details/, '来源卡必须可展开');
  assert.match(host.innerHTML, /成都文旅局公开名录/);
  // 行内引用必须位于某条 assistant 消息内部（不在侧栏/对话流根部）
  assert.ok(ancestorWithId(host, 'conversation-list') || host.closest('.msg'),
    '行内引用必须位于消息内部');
});

// ────────────────────────── ④ 位置条撤下（54 前端部分） ──────────────────────────

test('布局④ 位置栏撤出聊天页：不挂载位置栏、不发坐标请求；雨天备选卡仍读同会话坐标', async (t) => {
  const itin = makeItineraryPresentation({ session_id: 'sess-layout' });
  const page = createPage({
    'POST /api/chat': () => ({
      session_id: 'sess-layout',
      mode: 'task_recommendation',
      reply: '按晴天先给你一版行程。',
      itinerary: itin,
      action_result: { status: 'executed', action: 'itinerary.generate' },
      needs_confirmation: null,
    }),
    'POST /api/weather/coordinates': () => ({ error: '位置栏已撤下，不应再请求' }),
    'GET /api/weather': (req) => ({
      __url: String(req.url),
      available: false, status: 'no_coordinates', reason: '未提供有效坐标',
      manual_preview: { notice: '未获取实时天气预报' },
      weather_backup: {
        summary: '午后有雨，室内备选', adopted: false, condition: 'rainy',
        preview_stops: [makeStop({ name: '四川博物院', order: 1, indoor_outdoor: 'indoor' })],
      },
    }),
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '生成成都一日行程');
  await waitFor(() => page.get('us2-weather-host')?.querySelector('.g4-weather-backup'),
    2500, '行程渲染后雨天备选卡仍挂载');
  // 位置栏撤下：不创建宿主、不渲染位置栏、不发坐标读写请求
  assert.equal(page.get('us2-location-host'), null, '聊天页不得再创建位置栏宿主');
  assert.equal(page.doc.body.querySelectorAll('.g4-location-bar').length, 0, '聊天页不得再渲染位置栏');
  assert.equal(page.calls.some(c => c.method === 'POST' && /\/api\/weather\/coordinates/.test(c.url)), false,
    '聊天页不得再发坐标保存请求');
  assert.equal(page.calls.some(c => c.method === 'GET' && /\/api\/weather\/coordinates/.test(c.url)), false,
    '聊天页不得再发坐标读取请求');
  // 雨天备选卡保留并继续读同会话坐标接口（GET /api/weather 带 session_id）
  const weatherCall = page.calls.find(c => c.method === 'GET' && /\/api\/weather\?/.test(c.url));
  assert.ok(weatherCall, '雨天备选卡必须继续查询 /api/weather');
  assert.match(weatherCall.url, /session_id=sess-layout/, '天气查询必须沿用同会话坐标口径');
});