import test from 'node:test';
import assert from 'node:assert/strict';
import { walks, matchesWalk, planWalk } from '../src/walks.js';

const find = query => walks.filter(w => matchesWalk(w, query)).map(w => w.id);

test('空筛选保留所有路线，城市、心情和站名可组合搜索', () => {
  assert.deepEqual(find('  '), walks.map(w => w.id));
  assert.deepEqual(find('  北京   摄影 '), ['hutong']);
  assert.deepEqual(find('成都 爸妈'), ['teahouse']);
  assert.deepEqual(find('濠濮间'), ['beihai']);
  assert.deepEqual(find('成都 鼓楼'), []);
});

for (const walk of walks) {
  test(walk.title + ' · 调整时长同步更新文案、时间和提问，不改变原路线', () => {
    const full = planWalk(walk, 3);
    const short = planWalk(walk, 2);
    assert.equal(full.stops.length, 3);
    assert.deepEqual(short.stops, full.stops.slice(0, 2));
    assert.equal(short.range, short.stops[0].at + '–' + full.stops[2].at);
    for (const text of [short.text, short.prompt]) {
      assert.ok(text.includes(walk.city) && text.includes(short.range));
      for (const stop of short.stops) assert.ok(text.includes(stop.name));
      assert.ok(!text.includes(full.stops[2].name));
    }
    assert.ok(short.prompt.includes(walk.intent));
    assert.deepEqual(planWalk(walk, 3), full);
  });
}
