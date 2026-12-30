// 014 US1 验收测试（T006 / P4 测试先行）
// 覆盖 specs/014-frontend-presentation/spec.md US1 五个验收场景；
// 断言引用 specs/014-frontend-presentation/data-model.md：
//   - 行程表呈现对象.stops / 行程表呈现对象.user_overrides
//   - 模式与动作呈现状态.mode / 模式与动作呈现状态.needs_confirmation
//
// 预期实现接缝（供 T007/T008/T009 对齐；测试先行，当前应 FAIL）：
//   web/src/g4-cards.js
//     generateEntryPresentation({ hasItinerary, itinerary })
//       -> { label:'生成行程'|'重新生成行程', action:'generate'|'regenerate',
//            use_latest_overrides, requires_itemized_confirmation, overrides }
//     renderGenerateEntry(host, { hasItinerary, itinerary, onTrigger }) -> button
//     renderAssumptions(host, assumptions) -> 将假设条目以「假设」呈现（不伪装已确认事实）
//   web/src/trip-view.js
//     buildReorderPayload(itinerary, from, to, at)
//       -> { stops:[{name,city,order}], override:{kind:'reorder',target,before,after,at} }
//     applyNeedsConfirmation(itinerary, pendingState, confirmed)
//       -> { itinerary, applied, needs_confirmation }
//     renderConfirmation(host, needs_confirmation, { onConfirm, onCancel }) -> 确认弹窗
//   web/src/app.js
//     presentTurn(payload, prev) -> {
//       mode, reply, action_result, needs_confirmation, itinerary,
//       show_itinerary_card, ask_followup, requires_restate, mode_error }
//
// 纯离线：无真实网络、无模型；夹具来自 ./helpers-014.js。

import test from 'node:test';
import assert from 'node:assert/strict';
import * as cards from '../src/g4-cards.js';
import * as tripView from '../src/trip-view.js';
import {
  createFakeDom,
  installOfflineFetch,
  makeItineraryPresentation,
  makeModeActionState,
  makeStop,
  validateItineraryPresentation,
  validateModeActionState,
} from './helpers-014.js';

function textOf(el) {
  if (!el) return '';
  if (typeof el === 'string') return el;
  const own = typeof el.textContent === 'string' ? el.textContent : '';
  const kids = Array.isArray(el.children) ? el.children.map(textOf).join('') : '';
  return own + kids;
}

function findButtons(root, out = []) {
  if (!root || typeof root !== 'object') return out;
  if (String(root.tagName || '').toUpperCase() === 'BUTTON') out.push(root);
  for (const c of root.children || []) findButtons(c, out);
  return out;
}

function press(el) {
  if (typeof el.onclick === 'function') return el.onclick({ preventDefault() {}, stopPropagation() {} });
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

// ── 极简假 DOM：仅用于动态加载 app.js 并调用其导出的 presentTurn ──
class FakeElement {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.tag = tag;
    this.children = [];
    this.parentElement = null;
    this.className = '';
    this.textContent = '';
    this.innerHTML = '';
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.style = {};
    this.dataset = {};
    this.attributes = new Map();
    this.listeners = new Map();
    this.classList = {
      add: () => {}, remove: () => {}, toggle: () => {}, contains: () => false,
    };
  }
  append(...items) {
    for (const item of items) {
      if (item && typeof item === 'object') {
        item.parentElement = this;
        this.children.push(item);
      }
    }
  }
  appendChild(el) { this.append(el); return el; }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  remove() {
    if (this.parentElement) {
      this.parentElement.children = this.parentElement.children.filter((c) => c !== this);
    }
  }
  setAttribute(name, value) { this.attributes.set(String(name), String(value)); }
  getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
  removeAttribute(name) { this.attributes.delete(name); }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set());
    this.listeners.get(type).add(fn);
  }
  removeEventListener(type, fn) { this.listeners.get(type)?.delete(fn); }
  focus() {}
  scrollIntoView() {}
  querySelector() { return null; }
  querySelectorAll() { return []; }
  get firstChild() { return this.children[0] || null; }
}

async function loadAppModule(t) {
  const keys = ['document', 'window', 'location', 'sessionStorage', 'fetch'];
  const saved = Object.fromEntries(keys.map((k) => [k, globalThis[k]]));
  const nodes = new Map();
  const get = (id) => {
    if (!nodes.has(id)) nodes.set(id, new FakeElement('div'));
    return nodes.get(id);
  };
  const nullIds = ['known-info', 'known-info-error', 'user-box', 'btn-share', 'share-modal'];
  globalThis.document = {
    body: new FakeElement('body'),
    activeElement: null,
    readyState: 'complete',
    createElement: (tag) => new FakeElement(tag),
    querySelector: (sel) => {
      if (sel === '#typing') return null;
      const id = String(sel).replace(/^#/, '');
      if (nullIds.includes(id)) return null;
      return get(id);
    },
    querySelectorAll: () => [],
    getElementById: (id) => (nullIds.includes(id) ? null : get(id)),
  };
  globalThis.window = { location: { search: '' }, dispatchEvent() {} };
  globalThis.location = { search: '' };
  globalThis.sessionStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
  globalThis.fetch = async (url) => {
    const u = String(url);
    if (u === '/api/stats') {
      return { ok: true, status: 200, json: async () => ({ chat_configured: true, attractions: 1, crowd_index: 0 }) };
    }
    if (u === '/api/auth/me') {
      return { ok: true, status: 200, json: async () => ({ user: null }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };
  t.after(() => { Object.assign(globalThis, saved); });
  return import('../src/app.js?actions014=' + Math.random());
}

// ───────────────────────────────────────────────────────────────────────────
// US1 场景 1：信息不全时要求生成 → 给出可看的行程并标明假设，不拒绝不反问
// ───────────────────────────────────────────────────────────────────────────
test('US1① 信息不全也生成行程并标明假设（行程表呈现对象.assumptions）', (t) => {
  const doc = withFakeDocument(t);
  const entry = cards.generateEntryPresentation({ hasItinerary: false, itinerary: null });
  assert.equal(entry.label, '生成行程');
  assert.equal(entry.action, 'generate');

  const host = doc.createElement('div');
  let triggered = null;
  const rendered = cards.renderGenerateEntry(host, {
    hasItinerary: false,
    itinerary: null,
    onTrigger: (action) => { triggered = action; },
  });
  const btn = rendered && String(rendered.tagName).toUpperCase() === 'BUTTON'
    ? rendered : findButtons(host)[0];
  assert.ok(btn, '必须渲染可点击的常驻生成入口');
  assert.equal(btn.textContent, '生成行程');
  press(btn);
  assert.equal(triggered, 'generate', '点击必须真实触发对应动作');

  // 信息不全生成的行程带可展示、可修改的假设说明，且不伪装成已确认事实
  const assumptions = [
    { text: '假设出行时段为上午 9 点开始', editable: true, status: 'assumption' },
    { text: '假设同行 2 人', editable: true, status: 'assumption' },
  ];
  const incomplete = makeItineraryPresentation({ assumptions });
  assert.equal(validateItineraryPresentation(incomplete).valid, true);

  const box = doc.createElement('div');
  cards.renderAssumptions(box, incomplete.assumptions);
  const visible = textOf(box);
  assert.match(visible, /假设出行时段为上午 9 点开始/);
  assert.match(visible, /假设同行 2 人/);
  assert.match(visible, /假设/, '必须明确标注为假设');
  assert.ok(!/已确认事实/.test(visible), '假设不得伪装成已确认事实');
});

// ───────────────────────────────────────────────────────────────────────────
// US1 场景 2：已有行程时入口文案为重新生成，按最新手动指令执行，不逐项确认
// ───────────────────────────────────────────────────────────────────────────
test('US1② 已有行程时入口文案为「重新生成行程」并按最新手动指令执行', (t) => {
  const doc = withFakeDocument(t);
  const itinerary = makeItineraryPresentation();
  const entry = cards.generateEntryPresentation({ hasItinerary: true, itinerary });

  assert.equal(entry.label, '重新生成行程');
  assert.equal(entry.action, 'regenerate');
  assert.equal(entry.use_latest_overrides, true, '必须按用户最新手动指令重新生成');
  assert.equal(entry.requires_itemized_confirmation, false, '不得要求逐项确认覆盖旧顺序');

  // user_overrides 同级取时间更近者：09:12 的指令生效，09:10 的旧指令不覆盖
  const overrides = entry.overrides || [];
  assert.ok(overrides.some((o) => o.kind === 'reorder' && o.at === '2026-12-30T09:12:00Z'),
    '重新生成必须采用最新手动指令');
  assert.ok(!overrides.some((o) => o.at === '2026-12-30T09:10:00Z'),
    '旧的手动指令不得覆盖最新手动指令');
  assert.equal(overrides[0]?.target, '宽窄巷子');

  const host = doc.createElement('div');
  let triggered = null;
  const rendered = cards.renderGenerateEntry(host, {
    hasItinerary: true,
    itinerary,
    onTrigger: (action) => { triggered = action; },
  });
  const btn = rendered && String(rendered.tagName).toUpperCase() === 'BUTTON'
    ? rendered : findButtons(host)[0];
  assert.ok(btn, '已有行程时仍必须渲染可点击入口');
  assert.equal(btn.textContent, '重新生成行程');
  press(btn);
  assert.equal(triggered, 'regenerate');
});

// ───────────────────────────────────────────────────────────────────────────
// US1 场景 3：拖拽改序 → 按 (名称, 城市) 回传；模型提议覆盖须先确认，未确认不改
// ───────────────────────────────────────────────────────────────────────────
test('US1③ 拖拽改序回传强意图，模型覆盖提议未确认前手动顺序不变', (t) => {
  const doc = withFakeDocument(t);
  const original = makeItineraryPresentation();

  // 拖拽改序：把第 2 站「成都博物馆」拖到第 1 站
  const moved = tripView.buildReorderPayload(original, 1, 0, '2026-12-30T11:00:00Z');
  assert.deepEqual(moved.stops.map((s) => s.name), ['成都博物馆', '宽窄巷子']);
  assert.deepEqual(moved.stops.map((s) => s.order), [1, 2]);
  assert.ok(moved.stops.every((s) => s.city === '成都'), '回传站点需带城市，防止跨城同名串数据');
  assert.equal(moved.override.kind, 'reorder');
  assert.equal(moved.override.target, '成都博物馆');
  assert.equal(moved.override.at, '2026-12-30T11:00:00Z');
  assert.match(String(moved.override.before), /成都博物馆/);
  assert.match(String(moved.override.before), /成都/);
  assert.match(String(moved.override.after), /成都/);

  const manual = {
    ...original,
    stops: moved.stops.map((s, i) => ({
      ...makeStop(),
      ...original.stops.find((o) => o.name === s.name),
      ...s,
      order: i + 1,
    })),
    user_overrides: [...original.user_overrides, moved.override],
  };
  assert.equal(validateItineraryPresentation(manual).valid, true,
    '拖拽改序后的行程表呈现对象必须合法');

  // 系统后续提议再次改变行程（模型覆盖用户手动结果）→ 必须先请示
  const pending = makeModeActionState({
    mode: 'task_recommendation',
    action_result: {
      status: 'pending_confirmation',
      action: 'itinerary.reorder',
      description: '将宽窄巷子重新提前到第 1 站',
    },
    needs_confirmation: {
      required: true,
      action_description: '将宽窄巷子重新提前到第 1 站',
      overridden_intent: '用户手动将成都博物馆排在第 1 站',
    },
    proposed_itinerary: {
      ...manual,
      stops: [
        { ...manual.stops[1], order: 1 },
        { ...manual.stops[0], order: 2 },
      ],
    },
  });
  assert.equal(validateModeActionState(pending).valid, true);

  // 未确认：先弹确认，手动顺序保持不变
  const box = doc.createElement('div');
  let confirmed = 0;
  let canceled = 0;
  tripView.renderConfirmation(box, pending.needs_confirmation, {
    onConfirm: () => { confirmed += 1; },
    onCancel: () => { canceled += 1; },
  });
  const promptText = textOf(box);
  assert.match(promptText, /将宽窄巷子重新提前到第 1 站/, '弹窗需展示待确认动作描述');
  assert.match(promptText, /用户手动将成都博物馆排在第 1 站/, '弹窗需说明被覆盖的强意图');
  const promptButtons = findButtons(box);
  const yes = promptButtons.find((b) => /确认/.test(b.textContent));
  const no = promptButtons.find((b) => /取消/.test(b.textContent));
  assert.ok(yes && no, '确认弹窗需提供确认/取消入口');
  press(no);
  assert.deepEqual([confirmed, canceled], [0, 1]);

  const notConfirmed = tripView.applyNeedsConfirmation(manual, pending, false);
  assert.equal(notConfirmed.applied, false);
  assert.deepEqual(notConfirmed.itinerary.stops.map((s) => s.name), ['成都博物馆', '宽窄巷子'],
    '用户未确认前手动顺序不得被改变');
  assert.ok(notConfirmed.needs_confirmation, '未确认时必须保留请示状态');

  // 确认后才应用提议
  press(yes);
  assert.equal(confirmed, 1);
  const applied = tripView.applyNeedsConfirmation(manual, pending, true);
  assert.equal(applied.applied, true);
  assert.deepEqual(applied.itinerary.stops.map((s) => s.name), ['宽窄巷子', '成都博物馆']);
  assert.deepEqual(applied.itinerary.stops.map((s) => s.order), [1, 2]);
});

// ───────────────────────────────────────────────────────────────────────────
// US1 场景 4：非任务式聊天 → 自然回应、不追问、不弹行程卡，不阻止后续推荐
// ───────────────────────────────────────────────────────────────────────────
test('US1④ 非任务式聊天不追问不弹行程卡（模式与动作呈现状态.mode）', async (t) => {
  const app = await loadAppModule(t);
  assert.equal(typeof app.presentTurn, 'function', 'app.js 需导出 presentTurn 呈现每轮模式与动作');

  const payload = {
    session_id: 'sess-014-demo',
    mode: 'non_task_chat',
    reply: '好呀，不想出门也可以随便聊聊。',
    action_result: {
      status: 'not_executed',
      action: 'itinerary.reorder',
      reason: '非任务式聊天，不发起行程动作',
    },
    needs_confirmation: null,
    // 即便信息不全，也不应在非任务式聊天里追问/弹卡
    known_info: { missing: [{ field: 'primary' }, { field: 'hours' }] },
  };
  assert.equal(validateModeActionState({
    mode: payload.mode,
    action_result: payload.action_result,
    needs_confirmation: payload.needs_confirmation,
  }).valid, true);

  const turn = app.presentTurn(payload);
  assert.equal(turn.mode, 'non_task_chat');
  assert.equal(turn.reply, payload.reply, '普通聊天需保持自然回应');
  assert.equal(turn.action_result.status, 'not_executed');
  assert.equal(turn.action_result.reason, '非任务式聊天，不发起行程动作');
  assert.equal(turn.needs_confirmation, null);
  assert.equal(turn.show_itinerary_card, false, '非任务式聊天不得弹行程卡片');
  assert.equal(turn.ask_followup, false, '非任务式聊天不得追问信息');
  assert.equal(turn.requires_restate, false);
  assert.equal(turn.mode_error, false, '不得把聊天响应当成错误');
  assert.equal(validateModeActionState({
    mode: turn.mode,
    action_result: turn.action_result,
    needs_confirmation: turn.needs_confirmation,
  }).valid, true);

  // 保持既有普通聊天响应键集合（不额外改造普通回复）
  assert.ok(Object.hasOwn(turn, 'reply'));
});

// ───────────────────────────────────────────────────────────────────────────
// US1 场景 5：先闲聊、后一轮转要推荐 → 直接给出推荐/行程，不要求重述
// ───────────────────────────────────────────────────────────────────────────
test('US1⑤ 先闲聊后转推荐直接给出行程，不要求重述已说过的信息', async (t) => {
  const app = await loadAppModule(t);
  assert.equal(typeof app.presentTurn, 'function', 'app.js 需导出 presentTurn 呈现每轮模式与动作');

  const first = app.presentTurn({
    session_id: 'sess-014-demo',
    mode: 'non_task_chat',
    reply: '今天想随便聊聊也不错。',
    action_result: { status: 'not_executed', action: 'itinerary.reorder', reason: '非任务式聊天' },
    needs_confirmation: null,
  });
  assert.equal(first.mode, 'non_task_chat');
  assert.equal(first.show_itinerary_card, false);

  const itinerary = makeItineraryPresentation();
  assert.equal(validateItineraryPresentation(itinerary).valid, true);

  const second = app.presentTurn({
    session_id: 'sess-014-demo',
    mode: 'task_recommendation',
    reply: '按你之前说的，直接给你一份成都行程。',
    itinerary,
    action_result: { status: 'executed', action: 'itinerary.generate' },
    needs_confirmation: null,
  }, first);

  assert.equal(second.mode, 'task_recommendation');
  assert.equal(second.requires_restate, false, '不得要求用户重述已说过的信息');
  assert.equal(second.ask_followup, false, '转为任务式后应直接给出结果');
  assert.equal(second.show_itinerary_card, true, '显式要推荐时必须立即给出推荐/行程');
  assert.ok(second.itinerary && Array.isArray(second.itinerary.stops));
  assert.deepEqual(second.itinerary.stops.map((s) => s.name), ['宽窄巷子', '成都博物馆']);
  assert.equal(validateItineraryPresentation(second.itinerary).valid, true);
  assert.equal(second.action_result.status, 'executed');
  assert.equal(validateModeActionState({
    mode: second.mode,
    action_result: second.action_result,
    needs_confirmation: second.needs_confirmation,
  }).valid, true);

  // 离线 fetch 桩可用且不发起真实网络（测试自证离线）
  const stub = installOfflineFetch();
  try {
    const res = await globalThis.fetch('/api/chat', { method: 'POST', body: JSON.stringify({ text: '推荐一下' }) });
    assert.equal(res.ok, true);
    const body = await res.json();
    assert.equal(validateModeActionState(body).valid, true);
    assert.equal(stub.calls.length, 1);
  } finally {
    stub.restore();
  }
});
