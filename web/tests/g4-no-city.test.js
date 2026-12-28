import test from 'node:test';
import assert from 'node:assert/strict';
import { createSelection, evidenceFor, makePlan, matchingStops, routeLayers } from '../src/trip-model.js';

const a = { name: '甲', district: '东城', address: '路 1', lon: 116, lat: 39 };
const b = { name: '乙', district: '西城', address: '路 2', lon: 117, lat: 39 };
const c = { name: '丙', district: '海淀', address: '路 3', lon: 117, lat: 40 };

test('/api/itinerary/modify 响应缺 city 时安全降级：清空选中、不跨站关联、站序编号按最终站序', () => {
  const before = makePlan({ city: '北京', stops: [a, b, c] }, 1);
  const changes = [];
  const selection = createSelection((...args) => changes.push(args));
  selection.replace(before);
  const oldSelected = before.stops[1].id;
  selection.select(1, oldSelected, 'timeline');
  assert.equal(selection.id, oldSelected);

  // 真实修改接口载荷不含 city；不得塞 city 掩盖
  const modifyResponse = { session_id: 's', narrative: '已按你的要求调整。', stops: [c, a, b] };
  assert.equal(Object.hasOwn(modifyResponse, 'city'), false);

  const next = makePlan(modifyResponse, 2, before);
  assert.ok(next);
  assert.equal(next.city, '');
  assert.deepEqual(next.stops.map(s => s.name), ['丙', '甲', '乙']);
  assert.deepEqual(next.stops.map(s => s.number), [1, 2, 3]);
  assert.deepEqual(next.stops.map(s => s.id), ['s2-0', 's2-1', 's2-2']);
  assert.deepEqual(routeLayers(next.stops).legs, [
    { to: 's2-1', path: [[40, 117], [39, 116]] },
    { to: 's2-2', path: [[39, 116], [39, 117]] },
  ]);

  // 选中站（selectedStopId）清空，旧站身份不再被接受
  selection.replace(next);
  assert.equal(selection.id, null);
  selection.select(2, oldSelected, 'map');
  assert.equal(selection.id, null);
  assert.deepEqual(changes, [[oldSelected, 'timeline']]);

  // 「必去」定位与 F1 证据关联均不借用画像/上版城市错配到其它站
  const view = { groups: [{ field: 'destination', value: '北京' }], missing: [] };
  const groups = [
    { city: '北京', name: '甲', dimension: '人流', status: 'conflicting', citations: [{ source_name: '来源甲' }] },
    { city: '北京', name: '乙', dimension: '人流', status: 'consistent', citations: [{ source_name: '来源乙' }] },
  ];
  for (const stop of next.stops) {
    assert.deepEqual(matchingStops(next, view, stop.name), []);
    assert.deepEqual(evidenceFor(next, stop, groups), []);
  }

  // 对照：同一组站序带 city 时能正常定位与关联，证明上述为空是缺 city 的安全降级而非夹具失效
  const withCity = makePlan({ ...modifyResponse, city: '北京' }, 3, next);
  assert.deepEqual(matchingStops(withCity, view, '甲').map(s => s.number), [2]);
  assert.equal(evidenceFor(withCity, withCity.stops[1], groups).length, 1);
});
