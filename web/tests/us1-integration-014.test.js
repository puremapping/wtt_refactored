// 014 US1 · I1 端到端 DOM / 聊天流集成测试（离线，无网络、无模型、无主库）
// 接线目标：web/src/app.js、web/src/g4-cards.js、web/src/trip-view.js
// 覆盖：正常生成、拒绝/取消确认、过期/失败四态、只聊聊不弹卡、
//       onReorder 回传与模型覆盖请示、假设 onEdit、XSS 注入断言。

import test from 'node:test';
import assert from 'node:assert/strict';
import { makeItineraryPresentation, makeStop } from './helpers-014.js';

// ────────────────────────── 离线 DOM 夹具 ──────────────────────────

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
  const parts = selector.split(',').map(s => s.trim()).filter(Boolean);
  return parts.some(part => matchOne(el, part));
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
    // 极简标签解析：任何真实 <img onerror=...> 都会变成 IMG 节点并触发 onerror。
    const re = /<([a-zA-Z][\w-]*)([^>]*?)\/?>([^<]*)(?:<\/\1>)?/g;
    let m;
    while ((m = re.exec(raw))) {
      const el = this.doc.createElement(m[1]);
      const attrRe = /([a-zA-Z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/g;
      let a;
      while ((a = attrRe.exec(m[2]))) {
        const val = a[2] ?? a[3] ?? a[4] ?? '';
        el.setAttribute(a[1], val);
        if (/^on/i.test(a[1]) && typeof val === 'string' && /xss/i.test(val)) {
          this.doc.xssFired.push({ tag: el.tagName, attr: a[1], val });
        }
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
  replaceWith(el) {
    if (this.parentNode) {
      const idx = this.parentNode.children.indexOf(this);
      if (idx >= 0) this.parentNode.children[idx] = el;
      el.parentNode = this.parentNode;
      this.parentNode = null;
    }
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

function createPage(routes) {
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
  const app = await import('../src/app.js?us1i=' + (++appSeq));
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
function fail(status, body) { return { __status: status, body }; }

function baseItinerary(stops = null, overrides = []) {
  const it = makeItineraryPresentation();
  return {
    ...it,
    session_id: 'sess-014-integr',
    stops: stops || it.stops,
    user_overrides: overrides,
    assumptions: [
      { text: '假设出行时段为上午 9 点开始', editable: true, status: 'assumption' },
      { text: '假设各站用时按参考值估算', editable: false, status: 'assumption' },
    ],
  };
}

// ────────────────────────── 1. 正常生成 ──────────────────────────

test('US1 集成① 正常生成：真实聊天流渲染行程、常驻入口、假设说明', async (t) => {
  const itinerary = baseItinerary();
  const page = createPage({
    'POST /api/chat': () => ({
      session_id: 'sess-014-integr',
      mode: 'task_recommendation',
      reply: '按你之前说过的偏好，直接给你一份成都行程。',
      itinerary,
      assumptions: itinerary.assumptions,
      action_result: { status: 'executed', action: 'itinerary.generate' },
      needs_confirmation: null,
    }),
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '生成成都一日行程');
  assert.equal(page.chatResults.length, 1, '真实聊天往返应派发 wtt:chat-result');
  assert.match(allText(page), /按你之前说过的偏好/);
  assert.deepEqual(stopNames(page), ['宽窄巷子', '成都博物馆']);
  assert.ok(findButton(page, /重新生成行程/), '已有行程时挂载重新生成入口');
  if (process.env.US1_DEBUG) console.log('DEBUG1', JSON.stringify({ assumptions: page.doc.body.querySelectorAll('.g4-assumptions').length, hosts: page.doc.body.querySelectorAll('.g4-assumptions-host').length, dl: page.doc.body.querySelectorAll('.g4-assumptions-host').map(h => h.children.map(c => ({ cls: c.getAttribute('class'), kids: c.children.length }))), textTail: allText(page).slice(-300) }));
  const assumptions = page.doc.body.querySelector('.g4-assumptions');
  assert.ok(assumptions, '必须挂载假设说明');
  assert.match(assumptions.textContent, /假设出行时段为上午 9 点开始/);
  assert.match(assumptions.textContent, /假设/);
  assert.equal(assumptions.querySelectorAll('[data-status="assumption"]').length, 2);
});

// ────────────────────────── 2. 只聊聊不弹卡 ──────────────────────────

test('US1 集成② 只聊聊不弹卡不追问、倾听弱化生成入口，下轮转推荐不要求重述', async (t) => {
  const chatQueue = [
    {
      session_id: 'sess-014-integr',
      mode: 'non_task_chat',
      reply: '今天不安排行程，随便聊聊也很好。',
      action_result: { status: 'not_executed', action: 'itinerary.reorder', reason: '非任务式聊天，未发起行程动作' },
      needs_confirmation: null,
      known_info: { groups: [], missing: [{ field: 'primary' }, { field: 'hours' }] },
    },
    {
      session_id: 'sess-014-integr',
      mode: 'task_recommendation',
      reply: '好，按刚才聊的给你排一版成都行程。',
      itinerary: baseItinerary(),
      action_result: { status: 'executed', action: 'itinerary.generate' },
      needs_confirmation: null,
    },
  ];
  const page = createPage({ 'POST /api/chat': () => chatQueue.shift() });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '只想聊聊，不想出门');
  assert.match(allText(page), /随便聊聊也很好/);
  assert.equal(stopNames(page).length, 0, '非任务式不弹行程卡');
  assert.equal(page.get('result-block').classList.contains('hidden'), true);
  assert.equal(page.doc.body.querySelector('.g4-confirm'), null);
  assert.equal(page.doc.body.querySelector('.g4-card.proposal'), null);
  assert.equal(page.doc.body.querySelector('fieldset.g4-card'), null, '不弹动机追问卡');
  assert.equal(page.get('cta-block').classList.contains('hidden'), true, '倾听时弱化生成入口');
  assert.equal(findButton(page, /生成行程/), null, '倾听时不在对话流强推生成按钮');

  await sendText(page, '那就帮我生成成都行程吧');
  assert.deepEqual(stopNames(page), ['宽窄巷子', '成都博物馆']);
  assert.match(allText(page), /按刚才聊的给你排一版/);
  assert.ok(!/重述/.test(allText(page)), '不得要求重述已说过的信息');
});

// ────────────────────────── 3. 拖拽 onReorder 回传 + 模型覆盖请示 ──────────────────────────

test('US1 集成③ 拖拽 onReorder 回传 /api/itinerary/modify；模型覆盖须先确认', async (t) => {
  const initial = baseItinerary();
  const manual = {
    ...initial,
    stops: [initial.stops[1], initial.stops[0]],
    user_overrides: [{
      kind: 'reorder', target: '成都博物馆',
      before: JSON.stringify({ name: '成都博物馆', city: '成都', order: 2 }),
      after: JSON.stringify({ name: '成都博物馆', city: '成都', order: 1 }),
      at: '2026-12-30T11:00:00Z',
    }],
  };
  const proposed = { ...manual, stops: [initial.stops[0], initial.stops[1]] };
  let modifyCount = 0;
  const page = createPage({
    'POST /api/chat': (req) => {
      if (req.body.text.includes('模型提议')) {
        return {
          session_id: 'sess-014-integr',
          mode: 'task_recommendation',
          reply: '想帮你把宽窄巷子调回第一站，需要你确认。',
          action_result: { status: 'pending_confirmation', action: 'itinerary.reorder', description: '将宽窄巷子重新提前到第 1 站' },
          needs_confirmation: {
            required: true,
            action_description: '将宽窄巷子重新提前到第 1 站',
            overridden_intent: '用户手动将成都博物馆排在第 1 站',
          },
          proposed_itinerary: proposed,
        };
      }
      return {
        session_id: 'sess-014-integr',
        mode: 'task_recommendation',
        reply: '先给你一版行程。',
        itinerary: initial,
        action_result: { status: 'executed', action: 'itinerary.generate' },
        needs_confirmation: null,
      };
    },
    'POST /api/itinerary/modify': (req) => {
      modifyCount += 1;
      assert.equal(req.body.action, 'reorder', '拖拽必须走 /api/itinerary/modify 的 reorder 强意图');
      assert.equal(req.body.session_id, 'sess-014-integr');
      assert.equal(req.body.override.kind, 'reorder');
      assert.ok(req.body.override.at, '强意图必须带时间戳');
      assert.ok(req.body.stops.every(s => s.city === '成都'), '按 (名称, 城市) 回传');
      return manual;
    },
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '生成成都一日行程');
  assert.deepEqual(stopNames(page), ['宽窄巷子', '成都博物馆']);

  // 模拟把第 1 站拖到第 2 站（dragstart + drop，index=0 → index=1）
  const rows = page.get('timeline').querySelectorAll('.g4-stop');
  rows[0].dispatchEvent({ type: 'dragstart', dataTransfer: { setData() {} } });
  rows[1].dispatchEvent({
    type: 'drop',
    dataTransfer: { getData: () => '0', setData() {} },
  });
  await settle(page);
  assert.equal(modifyCount, 1, '拖拽必须回传 /api/itinerary/modify');
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子'], '本地乐观改序即时生效');
  assert.equal(page.doc.body.querySelector('.g4-confirm'), null, '本地强意图不进模型覆盖确认门');

  await sendText(page, '模型提议覆盖，请请示');
  const dialog = page.doc.body.querySelector('.g4-confirm');
  assert.ok(dialog, '模型覆盖提议必须弹确认');
  assert.match(dialog.textContent, /将宽窄巷子重新提前到第 1 站/);
  assert.match(dialog.textContent, /用户手动将成都博物馆排在第 1 站/);
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子'], '未确认前手动顺序不变');

  // 取消确认 → 保持手动顺序
  findButton(page, /取消/, dialog).click();
  assert.equal(page.doc.body.querySelector('.g4-confirm'), null);
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子']);
  assert.match(allText(page), /已取消/);
});

// ────────────────────────── 4. 确认后才门控 apply + 拒绝/过期/失败四态 ──────────────────────────

test('US1 集成④ 确认四态：pending 门控、拒绝/取消不应用、过期不应用、失败不应用，确认后才 apply', async (t) => {
  const initial = baseItinerary();
  const manual = {
    ...initial,
    stops: [initial.stops[1], initial.stops[0]],
    user_overrides: [{
      kind: 'reorder', target: '成都博物馆', before: '{"order":2}', after: '{"order":1}',
      at: '2026-12-30T11:00:00Z',
    }],
  };
  const proposed = { ...manual, stops: [initial.stops[0], initial.stops[1]] };
  const nc = {
    required: true,
    action_description: '将宽窄巷子重新提前到第 1 站',
    overridden_intent: '用户手动将成都博物馆排在第 1 站',
  };
  const queue = [
    { session_id: 'sess-014-integr', mode: 'task_recommendation', reply: '初始行程。',
      itinerary: initial, action_result: { status: 'executed', action: 'itinerary.generate' }, needs_confirmation: null },
    { session_id: 'sess-014-integr', mode: 'task_recommendation', reply: '请示覆盖。',
      action_result: { status: 'pending_confirmation', action: 'itinerary.reorder', description: nc.action_description },
      needs_confirmation: { ...nc, state: 'pending' }, proposed_itinerary: proposed },
    { session_id: 'sess-014-integr', mode: 'task_recommendation', reply: '用户拒绝覆盖。',
      action_result: { status: 'not_executed', action: 'itinerary.reorder', reason: '用户拒绝模型覆盖提议' },
      needs_confirmation: { ...nc, state: 'rejected' }, proposed_itinerary: proposed },
    { session_id: 'sess-014-integr', mode: 'task_recommendation', reply: '请示已过期。',
      action_result: { status: 'not_executed', action: 'itinerary.reorder', reason: '请示已过期' },
      needs_confirmation: { ...nc, state: 'expired', expires_at: '2020-01-01T00:00:00Z' }, proposed_itinerary: proposed },
    { session_id: 'sess-014-integr', mode: 'task_recommendation', reply: '确认执行失败。',
      action_result: { status: 'not_executed', action: 'itinerary.reorder', reason: '执行失败' },
      needs_confirmation: { ...nc, state: 'failed' }, proposed_itinerary: proposed },
    { session_id: 'sess-014-integr', mode: 'task_recommendation', reply: '再次请示覆盖。',
      action_result: { status: 'pending_confirmation', action: 'itinerary.reorder', description: nc.action_description },
      needs_confirmation: { ...nc, state: 'pending' }, proposed_itinerary: proposed },
  ];
  const page = createPage({
    'POST /api/chat': () => queue.shift(),
    'POST /api/itinerary/modify': (req) => {
      if (req.body.action === 'reorder') return manual;
      return fail(400, { error: '无法完成该修改' });
    },
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '生成成都一日行程');
  // 本地拖拽建立强意图，不弹确认门
  page.get('timeline').querySelectorAll('.g4-stop')[0].dispatchEvent({
    type: 'dragstart', dataTransfer: { setData() {} },
  });
  page.get('timeline').querySelectorAll('.g4-stop')[1].dispatchEvent({
    type: 'drop', dataTransfer: { getData: () => '0' },
  });
  await settle(page);
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子']);

  // 态 1：pending —— 弹窗但不应用
  await sendText(page, '覆盖请示 1');
  assert.ok(page.doc.body.querySelector('.g4-confirm'));
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子']);

  // 态 2：rejected —— 拒绝后不应用
  await sendText(page, '拒绝覆盖');
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子']);
  assert.match(allText(page), /拒绝|未执行/);

  // 态 3：expired —— 过期请示不弹可确认弹窗、不应用
  await sendText(page, '过期请示');
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子']);
  assert.match(allText(page), /过期/);

  // 态 4：failed —— 失败请示不应用
  await sendText(page, '失败请示');
  assert.deepEqual(stopNames(page), ['成都博物馆', '宽窄巷子']);
  assert.match(allText(page), /失败/);

  // 再次 pending，点「确认」后才门控 apply
  await sendText(page, '覆盖请示 2');
  const dialog = page.doc.body.querySelector('.g4-confirm');
  assert.ok(dialog);
  findButton(page, /^确认$/, dialog).click();
  await settle(page);
  assert.deepEqual(stopNames(page), ['宽窄巷子', '成都博物馆'], '确认后才允许模型提议覆盖手动顺序');
  assert.equal(page.doc.body.querySelector('.g4-confirm'), null);
});

// ────────────────────────── 5. 假设 onEdit 落地 ──────────────────────────

test('US1 集成⑤ 假设「可修改」onEdit 落地，非可修改项不提供编辑', async (t) => {
  const itinerary = baseItinerary();
  const page = createPage({
    'POST /api/chat': (req) => ({
      session_id: 'sess-014-integr',
      mode: 'task_recommendation',
      reply: req.body.text.startsWith('把假设') ? '已记录你对假设的修改。' : '按参考假设生成行程。',
      itinerary: req.body.text.startsWith('把假设')
        ? { ...itinerary, assumptions: [
          { text: '假设出行时段为下午 2 点开始', editable: true, status: 'assumption' },
          itinerary.assumptions[1],
        ] }
        : itinerary,
      assumptions: req.body.text.startsWith('把假设')
        ? [
          { text: '假设出行时段为下午 2 点开始', editable: true, status: 'assumption' },
          itinerary.assumptions[1],
        ]
        : itinerary.assumptions,
      action_result: { status: 'executed', action: 'itinerary.generate' },
      needs_confirmation: null,
    }),
  });
  const { restore } = await mountApp(page);
  t.after(restore);

  await sendText(page, '生成成都一日行程');
  const items = page.doc.body.querySelectorAll('.g4-assumption');
  assert.equal(items.length, 2);
  assert.equal(items[0].querySelectorAll('button').length, 1, '可修改项应提供修改入口');
  assert.equal(items[1].querySelectorAll('button').length, 0, '不可修改项不提供修改入口');

  findButton(page, /修改假设/, items[0]).click();
  const input = page.doc.body.querySelector('.g4-assumption-editor input');
  assert.ok(input, '点击修改假设应出现本地编辑框');
  assert.equal(input.value, '假设出行时段为上午 9 点开始');
  input.value = '假设出行时段为下午 2 点开始';
  findButton(page, /保存|确认/, page.doc.body.querySelector('.g4-assumption-editor')).click();
  await settle(page);
  assert.match(page.doc.body.querySelector('.g4-assumptions').textContent, /假设出行时段为下午 2 点开始/);
  assert.ok(page.calls.some(c => c.method === 'POST' && c.url === '/api/chat'
    && String(c.body.text).includes('假设出行时段为下午 2 点开始')), 'onEdit 必须落地到聊天流');
});

// ────────────────────────── 6. XSS 注入断言（统一转义层，避免二次转义） ──────────────────────────

test('US1 集成⑥ XSS <img onerror=...> 不执行，且 textContent 不二次转义', async (t) => {
  const rawReply = '你好 <img src=x onerror="globalThis.__xss=1"> 这是纯文本';
  const xssDesc = '<img src=x onerror="globalThis.__xss=2">';
  const xssIntent = '<img src=x onerror="globalThis.__xss=3">';
  const xssAssumption = '<img src=x onerror="globalThis.__xss=4">';
  const xssReason = '<img src=x onerror="globalThis.__xss=5">';
  delete globalThis.__xss;
  const itinerary = baseItinerary();
  const page = createPage({
    'POST /api/chat': () => ({
      session_id: 'sess-014-integr',
      mode: 'task_recommendation',
      reply: rawReply,
      itinerary,
      assumptions: [{ text: xssAssumption, editable: true, status: 'assumption' }],
      action_result: { status: 'pending_confirmation', action: 'itinerary.reorder', description: xssDesc },
      needs_confirmation: { required: true, action_description: xssDesc, overridden_intent: xssIntent },
      reason: xssReason,
    }),
  });
  const { app, restore } = await mountApp(page);
  t.after(() => { delete globalThis.__xss; restore(); });

  const turn = app.presentTurn({
    mode: 'task_recommendation',
    reply: rawReply,
    action_result: { status: 'pending_confirmation', action: 'itinerary.reorder', description: xssDesc },
    needs_confirmation: { required: true, action_description: xssDesc, overridden_intent: xssIntent },
    reason: xssReason,
  });
  assert.match(turn.reply, /&lt;img/, 'presentTurn 输出为 HTML 预转义字符串');
  assert.match(turn.needs_confirmation.action_description, /&lt;img/);

  await sendText(page, '生成成都一日行程');
  assert.equal(globalThis.__xss, undefined, 'XSS 载荷绝不能执行');
  assert.equal(page.doc.xssFired.length, 0, '任何 innerHTML 写入不得包含可解析的 <img onerror>');
  assert.equal(page.doc.body.querySelectorAll('img').length, 0, '页面不得生成 IMG 元素');
  assert.ok(page.doc.body.textContent.includes(rawReply), 'reply 展示为原始文本，不得二次转义为 &lt;img');
  const dialog = page.doc.body.querySelector('.g4-confirm');
  assert.ok(dialog);
  assert.ok(dialog.textContent.includes(xssDesc), '确认文案不得二次转义');
  assert.ok(dialog.textContent.includes(xssIntent), '被覆盖意图文案不得二次转义');
  const assumption = page.doc.body.querySelector('.g4-assumption-text');
  assert.ok(assumption && assumption.textContent === xssAssumption, '假设文案不得二次转义');
});
