import test from 'node:test';
import assert from 'node:assert/strict';
import {
  confirmMotivation, isSafeAutoText, motivationSentence, offerChatRetry,
  preserveChatPrimary, primaryOf, primaryPreserved, proposalAction, renderCard, resolveCards,
  shouldOfferMotivation,
} from '../src/g4-cards.js';
import { createController } from '../src/known-info.js';
import { createSelection, makePlan, matchingStops, evidenceFor, routeLayers } from '../src/trip-model.js';
import { projectEvidence } from '../src/evidence.js';
import { fitRoute } from '../src/trip-map.js';

const card = { type: 'trip', revision: 1, ref: 'p1' };
const refs = new Map([['p1', card]]);
const spec = (...cards) => ({ v: 1, cards });

test('卡片协议只允许白名单类型及同版引用，坏卡不影响相邻卡', () => {
  for (const fail of [
    { ...card, type: 'constructor' }, { ...card, type: 'html' },
    { ...card, ref: 'p2' }, { ...card, revision: 2 }, { type: 'trip' },
    { ...card, type: 'place_evidence' }, { ...card, onclick: 'doSomething()' },
  ]) assert.deepEqual(resolveCards(spec(fail, card), refs), [null, card]);
  assert.deepEqual(resolveCards(spec(card, card), refs), [card, null]);
  for (const fail of [
    null, { v: 2, cards: [card] }, { ...spec(card), extra: true },
    spec(card, card, card, card), spec({ ...card, ref: '名'.repeat(1500) }),
  ]) assert.deepEqual(resolveCards(fail, refs), []);
});

test('卡片只写文本节点，未知类型回退，不运行附带标记', t => {
  class Element {
    constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; }
    append(...items) { this.children.push(...items); }
    replaceChildren(...items) { this.children = items; }
    set innerHTML(_) { assert.fail('不应拼接 HTML'); }
  }
  t.after(() => { delete globalThis.document; });
  globalThis.document = { createElement: tag => new Element(tag) };
  const host = new Element('div');
  renderCard(host, 'html', 1, {});
  assert.match(host.children[0].textContent, /无法展示/);
  renderCard(host, 'trip', 1, { plan: { stops: [{ number: 1, id: 's', name: '<b>站名</b>' }] } });
  const jump = host.children[0].children.find(c => c.className === 'g4-jump');
  assert.equal(jump.children[1].textContent, '<b>站名</b>');
});

test('提议不能透传自定义工具或含糊目标', () => {
  const stops = [{ name: '甲' }, { name: '乙' }, { name: '乙' }];
  for (const target of ['乙', '丙', null]) {
    assert.equal(proposalAction({ action: 'remove', target }, stops), null);
  }
  assert.equal(proposalAction({ action: 'fetch' }, stops), null);
  assert.deepEqual(proposalAction({ action: 'add', target: '乙' }, stops), { action: 'add' });
  assert.deepEqual(proposalAction({ action: 'replace', target: '甲', url: 'x' }, stops),
    { action: 'replace', target: '甲' });
});

const a = { name: '甲', lon: 116, lat: 39 };
const b = { name: '乙', lon: 117, lat: 39 };
const c = { name: '丙', lon: 117, lat: 40 };
const trip = (stops, revision = 1, previous) => makePlan({ city: '北京', stops }, revision, previous);

test('计划按最终顺序编号，重排保留唯一身份，删站和预算截断后不保留旧边', () => {
  const old = trip([a, b, c]);
  const selected = old.stops[1].id;
  const next = trip([b, a, c], 2, old);
  assert.equal(next.stops[0].id, selected);
  assert.deepEqual(next.stops.map(s => s.number), [1, 2, 3]);
  const trunc = trip([b, a], 3, next);
  assert.deepEqual(routeLayers(trunc.stops).legs, [{ to: old.stops[0].id, path: [[39, 117], [39, 116]] }]);
  const added = trip([c, b, a], 4, trunc);
  assert.equal(added.stops[1].id, selected);
  assert.notEqual(added.stops[0].id, old.stops[2].id);
  assert.equal(makePlan({ stops: [b] }, 5, added).stops[0].id, 's5-0');
  assert.equal(trip([null]), null);
  assert.equal(trip([{}]), null);
  assert.deepEqual(trip([]).stops, []);
});

test('缺失、字符串和无效坐标不强转，不跨缺口连线或错号', () => {
  for (const lat of [null, undefined, '39', NaN, Infinity, 94]) {
    const layers = routeLayers(trip([a, { ...b, lat }, c]).stops);
    assert.deepEqual(layers.points.map(g => g[0].number), [1, 3]);
    assert.deepEqual(layers.legs, []);
  }
  const repeated = trip([a, a], 2, trip([a]));
  assert.notEqual(repeated.stops[0].id, repeated.stops[1].id);
  assert.deepEqual(routeLayers(repeated.stops).legs, []);
  assert.equal(routeLayers(repeated.stops).points[0].length, 2);
});

test('清单、地图、摘要和时间线共享选择，同值不循环，过期版本不生效', () => {
  const first = trip([a, b, c]);
  const changes = [];
  const selection = createSelection((...args) => changes.push(args));
  selection.replace(first);
  const id = first.stops[1].id;
  selection.select(1, id, 'map');
  selection.select(1, id, 'summary');
  selection.replace(trip([b, c], 2, first));
  selection.select(1, null, 'timeline');
  selection.select(2, 'missing', 'known');
  assert.equal(selection.id, id);
  assert.deepEqual(changes, [[id, 'map']]);
  selection.replace(trip([a, c], 3, first));
  assert.equal(selection.id, null);
});

test('地图全览使用假容器，单点设中心，多点重算，不访问瓦片', () => {
  const calls = [];
  const map = { setView: p => calls.push(p), fitBounds: ps => calls.push(ps) };
  for (const stops of [[], [a], [c, b], [b, a, c]]) fitRoute(map, routeLayers(trip(stops).stops).points);
  assert.deepEqual(calls, [[39, 116], [[40, 117], [39, 117]], [[39, 117], [39, 116], [40, 117]]]);
});

test('目的地不匹配和证据歧义不猜，冲突在前', () => {
  const plan = trip([a, b]);
  const groups = [{ field: 'destination', value: '成都' }];
  assert.deepEqual(matchingStops(plan, { groups }, '甲'), []);
  groups[0].value = '北京';
  assert.deepEqual(matchingStops(plan, { groups }, '甲'), [plan.stops[0]]);
  const g = { name: '甲', city: '北京', dimension: 'a', status: 'consistent', citations: [{}] };
  const conflict = { ...g, dimension: 'b', status: 'conflicting' };
  assert.deepEqual(evidenceFor(plan, a, [g, conflict]), [conflict, g]);
  assert.deepEqual(evidenceFor(plan, a, [g, g]), []);
  assert.deepEqual(evidenceFor(trip([a, a]), a, [g]), []);
  assert.deepEqual(evidenceFor(plan, a, [{ ...g, city: '成都' }]), []);
});

test('纠正提交单飞，重开后旧 GET 和 POST 结果均不回写', async () => {
  let resolve, count = 0;
  const controller = createController({
    sessionId: 's', fetchImpl: () => new Promise(r => { count++; resolve = r; }),
  });
  const view = { groups: [], missing: [], ready: true, turn: 3 };
  const read = controller.load('s');
  controller.reset();
  resolve({ ok: true, json: async () => view });
  assert.equal(await read, null);
  const op = [{ field: 'primary', op: 'replace', value: '文化/沉浸' }];
  controller.refreshFromChat({ session_id: 's', known_info: view });
  const write = controller.submit(op);
  assert.equal(await controller.submit(op), null);
  assert.equal(count, 2);
  controller.reset();
  resolve({ ok: true, json: async () => ({ ok: true, session_id: 's', known_info: view }) });
  assert.equal(await write, null);
  assert.equal(controller.getState().sessionId, null);
  assert.equal(controller.getState().ready, false);
});

test('证据只读投影按原优先级排序，保留演示标识和时间口径，排除原文和 URL', () => {
  const demo = { source_name: '乙', is_demo: true, evidence_time: '周一', time_basis: 'collected' };
  const other = { source_name: '甲', evidence: '原文', source_url: 'https://travel.example' };
  const group = { city: '北京', name: '桥', dimension: '人流', status: 'consistent', citations: [other, demo] };
  const [entry] = projectEvidence([group], { '北京|桥|人流': [demo, other] });
  assert.deepEqual(entry.citations[0], demo);
  assert.equal(entry.citations[1].source_name, '甲');
  assert.equal(entry.citations[1].is_demo, false);
  assert.doesNotMatch(JSON.stringify(entry), /原文|travel.example/);
  assert.throws(() => { entry.citations[0].is_demo = false; }, TypeError);
  const fallback = projectEvidence([{ ...group, demo_only: true }], {});
  assert.equal(fallback[0].citations[0].source_name, '甲');
  assert.equal(fallback[0].citations[0].is_demo, true);
});

test('纠正失败、错会话、残缺或不一致的快照不得清除输入草稿', async () => {
  const known_info = { ready: true, turn: 3, groups: [], missing: [] };
  const success = { ok: true, session_id: 's', ready: true, turn: 3, known_info };
  let response, saved = 0;
  const controller = createController({
    sessionId: 's', onCorrected: () => saved++,
    fetchImpl: async () => ({ ok: true, json: async () => response }),
  });
  controller.startDraft({ field: 'primary', value: '文化/沉浸' });
  const ops = [{ field: 'primary', op: 'replace', value: '文化/沉浸' }];
  for (const changes of [{ ok: false }, { session_id: 'other' }, { known_info: {} }, { turn: 2 }]) {
    response = { ...success, ...changes };
    assert.equal(await controller.submit(ops), null);
    assert.equal(controller.getState().draft.value, '文化/沉浸');
    assert.equal(saved, 0);
  }
  response = success;
  await controller.submit(ops);
  assert.equal(saved, 1);
  assert.equal(controller.getState().draft, null);
  assert.equal(controller.getState().ready, true);
});

// ────────── T-G4-02：动机卡「卡片即对话，接模型追问」 ──────────

// 假 DOM：只实现 g4-cards.js 用到的最小元素接口（零真实浏览器、零网络）
class FakeElement {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.className = '';
    this.textContent = '';
    this.hidden = false;
    this.disabled = false;
    this.dataset = {};
    this.type = '';
    this.onclick = null;
    this.onchange = null;
    this.parentElement = null;
  }
  append(...items) {
    for (const item of items) {
      if (item && typeof item === 'object') item.parentElement = this;
      this.children.push(item);
    }
  }
  replaceChildren(...items) {
    this.children = [];
    this.append(...items);
  }
  remove() { this.removed = true; }
  setAttribute() {}
  getAttribute() { return null; }
  addEventListener() {}
  focus() {}
  querySelector() { return null; }
  get firstChild() { return this.children[0] || null; }
  get text() {
    return this.children.map(c => (c && c.textContent) || '').join('');
  }
}

function withFakeDom(t, fn) {
  const orig = globalThis.document;
  globalThis.document = { createElement: tag => new FakeElement(tag) };
  t.after(() => { globalThis.document = orig; });
  return fn();
}

// 假 fetch：记录每次调用，按脚本返回响应（零真实网络）
// 与页面 postJSON 语义一致：!ok 抛错并带 status。
function fakeFetch(responses) {
  const calls = [];
  const impl = async (url, init = {}) => {
    calls.push({ url, init, body: init.body ? JSON.parse(init.body) : null });
    const next = responses.shift();
    if (!next) throw new Error('fakeFetch: 没有可用的响应');
    if (next.throw) throw next.throw;
    const ok = next.ok !== false;
    const body = next.body || {};
    if (!ok) throw Object.assign(new Error(body.error || '请求失败'), { status: next.status || 500 });
    return { ok, status: next.status || 200, json: async () => body };
  };
  impl.calls = calls;
  return impl;
}

test('T-G4-02① 动机卡确认后按预期自然语言文本发出且仅发出一次 /api/chat', async () => {
  const sentence = motivationSentence('文化/沉浸');
  assert.ok(sentence.includes('文化/沉浸'), '必须带上所选动机，不能只发枚举 key');
  assert.ok(sentence.length > 8, '必须是一句自然语言，不是裸 key');
  assert.ok(isSafeAutoText(sentence), '自动代发文本不得命中显式记忆捕获关键词');

  const fetchImpl = fakeFetch([
    { body: { ok: true, session_id: 's', ready: false, turn: 3,
      known_info: { empty: false, ready: false, turn: 3,
        groups: [{ field: 'primary', kind: 'scalar', value: '文化/沉浸',
          editable: true, list_field: false }],
        missing: [{ field: 'hours', label: '时长', priority: 2, blocking_ready: true }] } } },
  ]);

  let sent = null;
  const result = await confirmMotivation({
    value: '文化/沉浸',
    submit: async () => ({ ok: true }),
    postChat: async (text) => {
      sent = text;
      const d = await fetchImpl('/api/chat', {
        method: 'POST', body: JSON.stringify({ text, session_id: 's' }),
      });
      return { ok: true, view: d.known_info };
    },
  });

  assert.equal(result.ok, true);
  assert.equal(sent, sentence, '必须发预期的那句自然语言');
  assert.equal(fetchImpl.calls.length, 1, '/api/chat 必须恰好发一次');
  assert.equal(fetchImpl.calls[0].url, '/api/chat');
  assert.equal(fetchImpl.calls[0].body.text, sentence);
  // 自动代发文本不得触发显式记忆捕获关键词
  for (const word of ['你记住', '记住', '别再安排', '不喜欢', '别忘']) {
    assert.ok(!sentence.includes(word), `自动代发文本不得含「${word}」`);
  }
});

test('T-G4-02② 模型返回后刚确认的 primary 不被覆盖，且不再重复弹动机卡', async () => {
  const confirmed = '文化/沉浸';
  // 模型把 primary 覆盖成了别的值（服务端返回的 known_info 与刚确认的不一致）
  const overwritten = { empty: false, ready: false, turn: 4,
    groups: [{ field: 'primary', kind: 'scalar', value: '美食/感官',
      editable: true, list_field: false }],
    missing: [{ field: 'hours', label: '时长', priority: 2, blocking_ready: true }] };

  const submits = [];
  const snapshot = { groups: [{ field: 'primary', value: confirmed }], missing: [] };
  const controller = createController({ sessionId: 's' });
  const result = await confirmMotivation({
    value: confirmed,
    submit: async (ops) => {
      submits.push(ops);
      return { ok: true };
    },
    postChat: async () => {
      const d = preserveChatPrimary({ session_id: 's', known_info: overwritten }, snapshot, confirmed);
      return { ok: true, view: await controller.refreshFromChat(d) };
    },
  });

  assert.equal(result.ok, true);
  assert.equal(primaryOf(controller.getState().view), confirmed, '刷新前保留用户确认值');
  assert.equal(submits.length, 1, '不能重复写纠正');
  assert.deepEqual(submits[0], [{ field: 'primary', op: 'replace', value: confirmed }]);
  assert.equal(primaryPreserved(overwritten, confirmed), false, '原始载荷没有被修改');

  // 清单里的 primary 仍是刚确认的值 → 视为保留，不重复弹卡
  const kept = { groups: [{ field: 'primary', value: confirmed }], missing: [] };
  assert.equal(primaryPreserved(kept, confirmed), true);
  assert.equal(primaryOf(kept), confirmed);
  assert.equal(primaryOf({ groups: [], missing: [] }), null);

  // 已确认 primary 的会话不再弹同一张卡
  const gap = { groups: [], missing: [{ field: 'primary', priority: 1, blocking_ready: true }] };
  assert.equal(shouldOfferMotivation(gap, null), true, '仍缺 primary 时应弹卡');
  assert.equal(shouldOfferMotivation(gap, confirmed), false, '已确认后不得重复弹同一张卡');
  assert.equal(shouldOfferMotivation({ groups: [], missing: [] }, null), false);
});

test('T-G4-02④ 七类动机的自动代发文本都避开显式记忆与画像证据关键词', () => {
  // 后端 app/services/long_term_memory.py 的显式捕获触发词
  const memoryTriggers = ['你记住', '记住我', '记住', '别忘了', '别忘',
    '别再给我', '别给我', '别再安排', '别再推荐', '别安排', '别推荐', '别去',
    '不喜欢', '最讨厌', '讨厌', '受不了', '不要', '不爱吃', '不爱', '不吃', '不去',
    '我特别喜欢', '我非常喜欢', '我很喜欢', '我超爱', '我喜欢'];
  // 后端 app/services/conversation/profile.py 的 _FIELD_EVIDENCE（companions/pace）
  const evidenceWords = ['一个人', '独自', '自己', '单独', '爸妈', '父母', '爸', '妈',
    '女朋友', '男朋友', '对象', '老婆', '老公', '朋友', '同事', '孩子', '娃', '家人',
    '全家', '情侣', '带', '陪', '跟', '和', '赶', '紧凑', '慢', '松', '悠闲', '不赶', '轻松'];

  for (const key of ['恢复/逃离', '文化/沉浸', '连接/关系', '探索/新奇',
    '表达/展示', '成就/完成', '美食/感官']) {
    const sentence = motivationSentence(key);
    assert.ok(sentence.includes(key), `${key} 的句子必须带上动机`);
    assert.equal(isSafeAutoText(sentence), true, `${key} 的句子命中了显式捕获关键词`);
    for (const word of memoryTriggers) {
      assert.ok(!sentence.includes(word), `${key} 的句子不得含「${word}」`);
    }
    for (const word of evidenceWords) {
      assert.ok(!sentence.includes(word),
        `${key} 的句子不得含「${word}」（会被当成用户手工填的偏好）`);
    }
  }
  // 未知动机不产生句子（不得凭空编造）
  assert.equal(motivationSentence('不存在/动机'), '');
  assert.equal(motivationSentence(''), '');
  assert.equal(motivationSentence(null), '');
});

test('T-G4-02③ /api/chat 失败时清单值保留，按钮恢复可重试且重试不重复提交纠正', async t => {
  const fetchImpl = fakeFetch([
    { ok: false, status: 500, body: { error: '对话失败' } },
  ]);

  const submits = [];
  const submit = async (ops) => {
    submits.push(ops);
    return { ok: true };
  };

  const failed = await confirmMotivation({
    value: '探索/新奇',
    submit,
    postChat: async (text) => {
      try {
        await fetchImpl('/api/chat', { method: 'POST', body: JSON.stringify({ text }) });
      } catch (e) {
        return { ok: false, error: e.message };
      }
      return { ok: true };
    },
  });

  assert.equal(failed.ok, false);
  assert.equal(failed.stage, 'chat');
  assert.equal(failed.submitted, true, '清单纠正已落库');
  assert.equal(submits.length, 1, '失败时清单纠正只提交一次');
  assert.deepEqual(submits[0], [{ field: 'primary', op: 'replace', value: '探索/新奇' }]);

  // 重试入口：清单值保留，只重试发送（不重复写纠正）
  await withFakeDom(t, async () => {
    const host = new FakeElement('div');
    const sent = [];
    const box = offerChatRetry(host, {
      sentence: failed.sentence,
      send: async (text) => {
        sent.push(text);
        return { ok: true };
      },
    });
    const retry = box.children[1].children[0];
    assert.equal(retry.textContent, '重试发送');
    assert.equal(retry.disabled, false, '重试按钮必须可点');
    await retry.onclick();
    assert.deepEqual(sent, [failed.sentence], '重试只重发接话');
    assert.equal(submits.length, 1, '重试不得重复提交清单纠正');
    assert.equal(retry.disabled, true, '成功后按钮不再可点');
  });

  // 重试仍失败 → 按钮恢复可重试
  await withFakeDom(t, async () => {
    const host = new FakeElement('div');
    const box = offerChatRetry(host, {
      sentence: failed.sentence,
      send: async () => ({ ok: false, error: '还是不行' }),
    });
    const retry = box.children[1].children[0];
    await retry.onclick();
    assert.equal(retry.disabled, false, '失败后按钮必须恢复可重试');
  });
});

// 页面集成测试：运行真实 app.js + known-info.js，只替换 DOM/fetch，禁止真实网络。
async function mountChat(t, scenario = {}) {
  const savedGlobals = Object.fromEntries(['document', 'window', 'location', 'sessionStorage', 'fetch']
    .map(k => [k, globalThis[k]]));
  class Element extends FakeElement {
    constructor(tag) {
      super(tag);
      this.style = {};
      this.value = '';
      this.classList = { add() {}, remove() {}, toggle() {} };
    }
    appendChild(el) { this.append(el); return el; }
    remove() {
      if (this.parentElement) this.parentElement.children = this.parentElement.children.filter(c => c !== this);
    }
    querySelector(sel) {
      return all(this).find(e => sel.startsWith('.') && e.className.split(' ').includes(sel.slice(1))) || null;
    }
    querySelectorAll() { return []; }
  }
  const nodes = new Map();
  const get = id => {
    if (!nodes.has(id)) nodes.set(id, new Element('div'));
    return nodes.get(id);
  };
  globalThis.document = {
    body: new Element('body'), activeElement: null,
    createElement: tag => new Element(tag),
    querySelector: sel => {
      if (sel === '#typing') return all(get('conversation-list')).find(e => e.id === 'typing') || null;
      return get(sel.replace(/^#/, ''));
    },
    querySelectorAll: () => [],
    getElementById: id => ['btn-share', 'user-box'].includes(id) ? null : get(id),
  };
  globalThis.window = { location: { search: '' }, dispatchEvent() {} };
  globalThis.location = { search: '' };
  globalThis.sessionStorage = { getItem: () => null };
  const missing = { empty: true, ready: false, turn: 1, groups: [], missing: [{ field: 'primary' }] };
  const kept = { empty: false, ready: false, turn: 1,
    groups: [{ field: 'primary', value: '文化/沉浸' }], missing: [{ field: 'hours' }] };
  const calls = [];
  let chats = 0;
  globalThis.fetch = async (url, init = {}) => {
    const body = init.body ? JSON.parse(init.body) : null;
    calls.push({ url, body });
    let data;
    if (url === '/api/stats') data = { chat_configured: true, attractions: 1 };
    else if (url === '/api/auth/me') data = { user: null };
    else if (url.endsWith('/corrections')) data = { ok: true, session_id: 's',
      profile: { primary: '文化/沉浸' }, ready: false, turn: 1, known_info: kept };
    else if (url.endsWith('/known-info')) {
      // 故意忽略 AbortSignal：验证页面自己的截止时间，而非假造 TimeoutError。
      if (chats === 2 && scenario.knownInfoGate) await scenario.knownInfoGate;
      data = scenario.stale
        ? { ...missing, groups: [{ field: 'primary', value: '美食/感官' }] } : kept;
    }
    else if (url === '/api/chat') {
      chats++;
      if (chats === 2 && scenario.gate) await scenario.gate;
      if (chats === 1) data = { session_id: 's', reply: '这次想获得什么？', known_info: missing };
      else if (chats === 2 && scenario.error) throw scenario.error;
      else if (chats === 2 && scenario.invalid) data = { session_id: 's', reply: null };
      else data = { session_id: 's', reply: '明白，文化体验。大概能空出多久？',
        profile: { primary: scenario.stale ? '美食/感官' : '文化/沉浸' } };
    } else assert.fail('禁止未声明的网络请求：' + url);
    return { ok: true, status: 200, json: async () => data };
  };
  t.after(() => Object.assign(globalThis, savedGlobals));
  await import('../src/app.js?tg402=' + Math.random());
  await flushChat();
  get('input').value = '先聊聊';
  await get('btn-send').onclick();
  const fieldset = all(get('conversation-list')).find(e => e.tag === 'fieldset');
  assert.ok(fieldset, '首轮缺 primary，应出现动机卡');
  const radios = all(fieldset).filter(e => e.type === 'radio');
  radios[1].onchange();
  const confirm = all(fieldset).find(e => e.textContent === '确认选择');
  return { get, calls, fieldset, confirm };
}
function all(root) {
  return [root, ...(root?.children || []).filter(c => c && typeof c === 'object').flatMap(all)];
}
async function flushChat() { await new Promise(r => setImmediate(r)); }

test('页面① 确认经真实 send 共享链发一次 chat，对话中显示输入和模型追问，重复点击不重发', async t => {
  const { get, calls, confirm } = await mountChat(t);
  const pending = confirm.onclick();
  await confirm.onclick();
  await pending;
  const chats = calls.filter(c => c.url === '/api/chat');
  assert.equal(chats.length, 2, '首轮 + 自动代发一轮');
  assert.deepEqual(chats[1].body, { session_id: 's', text: motivationSentence('文化/沉浸') });
  assert.equal(calls.filter(c => c.url.endsWith('/corrections')).length, 1);
  const messages = all(get('conversation-list')).map(e => e.textContent).join('\n');
  assert.ok(messages.includes(motivationSentence('文化/沉浸')));
  assert.ok(messages.includes('大概能空出多久'));
  assert.equal(get('btn-send').disabled, false, '发送按钮与 busy 一起恢复');
});

test('页面② chat 及 GET 旧快照均不能覆盖已确认 primary，不再重复弹动机卡', async t => {
  const { get, calls, confirm } = await mountChat(t, { stale: true });
  await confirm.onclick();
  assert.ok(get('known-info').innerHTML.includes('文化/沉浸'));
  assert.ok(!get('known-info').innerHTML.includes('美食/感官'));
  assert.equal(all(get('conversation-list')).filter(e => e.tag === 'fieldset').length, 1);
  assert.equal(calls.filter(c => c.url.endsWith('/corrections')).length, 1, '刷新保护不得再写纠正');
});

test('页面③ 网络失败、超时与无效回复均保留 primary，恢复发送按钮；重试不重写纠正', async t => {
  for (const scenario of [
    { error: new Error('网络失败') },
    { error: Object.assign(new Error('超时'), { name: 'TimeoutError' }) },
    { invalid: true },
  ]) {
    await t.test(scenario.error?.name || 'invalid', async st => {
      const { get, calls, confirm } = await mountChat(st, scenario);
      await confirm.onclick();
      assert.ok(get('known-info').innerHTML.includes('文化/沉浸'));
      assert.equal(get('btn-send').disabled, false);
      const retry = all(get('conversation-list')).find(e => e.textContent === '重试发送');
      assert.ok(retry);
      assert.equal(retry.disabled, false);
      await retry.onclick();
      assert.equal(calls.filter(c => c.url.endsWith('/corrections')).length, 1);
      assert.equal(calls.filter(c => c.url === '/api/chat').length, 3);
      assert.ok(get('known-info').innerHTML.includes('文化/沉浸'));
    });
  }
});

test('页面④ 清单 GET 永不返回时自动接话有界结束，恢复按钮且只重试聊天', async t => {
  let releaseKnownInfo;
  const knownInfoGate = new Promise(resolve => { releaseKnownInfo = resolve; });
  const { get, calls, confirm } = await mountChat(t, { knownInfoGate });
  const pending = confirm.onclick();
  await flushChat();
  assert.equal(calls.filter(c => c.url.endsWith('/known-info')).length, 1);
  assert.equal(get('btn-send').disabled, true, '悬挂期间保持忙碌态');

  const started = Date.now();
  await pending;
  assert.ok(Date.now() - started >= 9000, '必须真实等待截止时间，而不是立即抛造超时');
  assert.equal(get('btn-send').disabled, false, '超时后必须释放发送按钮');
  assert.ok(get('known-info').innerHTML.includes('文化/沉浸'), '超时后、重试前保留已确认 primary');
  assert.ok(all(get('conversation-list')).some(e =>
    e.textContent.includes('等待超时，请先核对当前记录再继续。')), '展示现有超时提示');
  assert.equal(calls.filter(c => c.url.endsWith('/corrections')).length, 1, '超时不重复纠正');
  assert.equal(calls.filter(c => c.url === '/api/chat').length, 2, '超时前自动聊天只发送一次');
  const retry = all(get('conversation-list')).find(e => e.textContent === '重试发送');
  assert.ok(retry, '保留现有聊天重试入口');
  assert.equal(retry.disabled, false);

  await retry.onclick();
  assert.equal(calls.filter(c => c.url.endsWith('/corrections')).length, 1, '重试仅重发聊天');
  assert.equal(calls.filter(c => c.url === '/api/chat').length, 3);
  assert.ok(get('known-info').innerHTML.includes('文化/沉浸'), '仅重发聊天后 primary 仍保留');

  releaseKnownInfo();
  await flushChat();
  assert.equal(calls.filter(c => c.url.endsWith('/corrections')).length, 1, '迟到 GET 不触发新纠正');
  assert.equal(calls.filter(c => c.url === '/api/chat').length, 3, '迟到 GET 不串发新会话');
});

test('页面⑤ 挂起清单 GET 后重开会话，旧 GET 迟到不改变新会话清单、画像或对话', async t => {
  let releaseKnownInfo;
  const knownInfoGate = new Promise(resolve => { releaseKnownInfo = resolve; });
  const { get, calls, confirm } = await mountChat(t, { knownInfoGate, stale: true });
  const pending = confirm.onclick();
  await flushChat();
  assert.equal(calls.filter(c => c.url === '/api/chat').length, 2, '自动聊天 POST 已完成');
  assert.equal(calls.filter(c => c.url.endsWith('/known-info')).length, 1, '挂起的是后续清单 GET');
  assert.equal(get('btn-send').disabled, true);

  get('btn-restart').onclick();
  await flushChat();
  // 同时比较标记和文本节点，覆盖假 DOM 中两种页面渲染方式。
  const snapshot = () => Object.fromEntries(['known-info', 'profile', 'conversation-list'].map(id =>
    [id, { html: get(id).innerHTML, texts: all(get(id)).map(e => e.textContent) }]));
  const fresh = snapshot();
  assert.ok(!get('known-info').innerHTML.includes('文化/沉浸'), '新会话不应保留旧 primary');
  assert.ok(get('profile').innerHTML.includes('还没开始聊'), '新会话画像已重置');
  assert.ok(!all(get('conversation-list')).some(e => e.textContent.includes('重试发送')));

  releaseKnownInfo();
  await pending;
  await flushChat();
  assert.deepEqual(snapshot(), fresh, '旧 GET 到达后新会话清单、画像和对话内容必须完全不变');
  assert.ok(!all(get('conversation-list')).some(e => e.textContent.includes('重试发送')), '不得追加旧重试入口');
  assert.ok(!get('known-info').innerHTML.includes('美食/感官'), '旧 GET 的覆盖值不得进入新清单');
  assert.equal(get('btn-send').disabled, false);
  assert.equal(calls.filter(c => c.url.endsWith('/corrections')).length, 1, '旧结果不得重复纠正');
});

test('页面⑥ 自动接话过程中重开会话，晚到回复不刷新清单、不追加重试入口', async t => {
  let release;
  const gate = new Promise(r => { release = r; });
  const { get, calls, confirm } = await mountChat(t, { gate });
  const pending = confirm.onclick();
  await flushChat();
  assert.equal(calls.filter(c => c.url === '/api/chat').length, 2);
  get('btn-restart').onclick();
  release();
  await pending;
  const content = all(get('conversation-list')).map(e => e.textContent).join('\n');
  assert.ok(!content.includes('重试发送'));
  assert.ok(!content.includes('文化体验。大概'));
  assert.ok(!get('known-info').innerHTML.includes('文化/沉浸'));
  assert.equal(get('btn-send').disabled, false);
});
