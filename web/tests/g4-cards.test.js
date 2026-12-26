import test from 'node:test';
import assert from 'node:assert/strict';
import { proposalAction, renderCard, resolveCards } from '../src/g4-cards.js';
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
