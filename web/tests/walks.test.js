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

// ── 005 已获知信息清单：只读视图 + 纠正控件走查（additive） ──
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const KnownInfoUI = require('../../app/static/known-info.js');

function mockFetch(handler) {
  return (url, init) => {
    const call = {
      url,
      method: (init && init.method) || 'GET',
      body: init && init.body ? JSON.parse(init.body) : null,
    };
    return Promise.resolve(handler(call)).then((res) => {
      const status = res.status || 200;
      return {
        ok: status >= 200 && status < 300,
        status,
        json: () => Promise.resolve(res.body || {}),
      };
    });
  };
}

// K4 KnownInfoView
function knownInfoView(overrides) {
  return Object.assign({
    empty: false,
    ready: false,
    turn: 6,
    groups: [
      { field: 'destination', label: '目的地', kind: 'scalar', value: '成都', editable: true, list_field: false },
      { field: 'must_see', label: '必去', kind: 'list', value: ['大熊猫基地', '人民公园'], editable: true, list_field: true },
    ],
    missing: [
      { field: 'hours', label: '可用时长', priority: 2, blocking_ready: true },
    ],
  }, overrides || {});
}

// K2 CorrectionResult
function correctionResult(overrides) {
  return Object.assign({
    ok: true,
    session_id: 'ses_mock_1',
    profile: { destination: '西安', must_see: ['大熊猫基地'] },
    summary: '西安 · 放松',
    ready: true,
    turn: 7,
    known_info: knownInfoView({
      ready: true,
      turn: 7,
      groups: [
        { field: 'destination', label: '目的地', kind: 'scalar', value: '西安', editable: true, list_field: false },
        { field: 'must_see', label: '必去', kind: 'list', value: ['大熊猫基地'], editable: true, list_field: true },
      ],
      missing: [],
    }),
    applied: [{ field: 'destination', op: 'replace', ok: true }],
  }, overrides || {});
}

function controllerWith(handler) {
  const ctrl = KnownInfoUI.createController({
    sessionId: 'ses_mock_1',
    fetchImpl: mockFetch(handler),
  });
  return ctrl.load('ses_mock_1').then((loaded) => ({ ctrl, loaded }));
}

test('已知信息清单 · 只读渲染：按服务端 groups 展示标签与值，多值字段按值分列', async () => {
  const view = knownInfoView();
  const { ctrl } = await controllerWith(() => ({ body: view }));
  const html = KnownInfoUI.renderPanelMarkup(ctrl.getState());
  assert.ok(html.includes('第 6 轮') && html.includes('信息还差一点'));
  assert.ok(html.includes('目的地') && html.includes('成都'));
  assert.ok(html.includes('必去') && html.includes('大熊猫基地') && html.includes('人民公园'));
  // 多值字段按值分列：每个值独立一个 .ki-cell
  assert.equal((html.match(/class="ki-cell"/g) || []).length, 3);
  assert.ok(html.includes('还缺这些') && html.includes('可用时长') && html.includes('影响行程'));
  assert.ok(html.includes('data-ki-act="edit"') && html.includes('data-ki-act="add"'));
  assert.ok(html.includes('data-ki-act="remove_value"') && html.includes('data-ki-act="clear"'));
});

test('已知信息清单 · 空态：empty=true 显示可读空态，缺口与 ready 全部取服务端值', async () => {
  const view = knownInfoView({
    empty: true, ready: true, turn: 3, groups: [],
    missing: [{ field: 'primary', label: '动机', priority: 1, blocking_ready: true }],
  });
  const { ctrl } = await controllerWith(() => ({ body: view }));
  const state = ctrl.getState();
  assert.equal(state.empty, true);
  assert.equal(state.ready, true); // 服务端 ready 为准，不按 groups 重算
  assert.deepEqual(state.view.missing.map((m) => m.field), ['primary']); // 服务端 missing 为准
  const html = KnownInfoUI.renderPanelMarkup(state);
  assert.ok(html.includes('还没记录到信息'));
  assert.ok(!html.includes('class="ki-group"'));
  assert.ok(html.includes('信息够生成行程') && html.includes('动机'));
});

test('已知信息清单 · 纠正提交：replace/add/remove_value/clear 按 K2/K3 组装 CorrectionOp 批次', () => {
  const batch = KnownInfoUI.buildCorrectionBatch('ses_mock_1', [
    { field: 'destination', op: 'replace', value: '成都' },
    { field: 'interests', op: 'add', values: ['咖啡馆', '古建筑'] },
    { field: 'must_see', op: 'remove_value', value: '博物馆' },
    { field: 'hours', op: 'clear' },
  ]);
  assert.deepEqual(batch.batch, {
    session_id: 'ses_mock_1',
    corrections: [
      { field: 'destination', op: 'replace', value: '成都' },
      { field: 'interests', op: 'add', values: ['咖啡馆', '古建筑'] },
      { field: 'must_see', op: 'remove_value', value: '博物馆' },
      { field: 'hours', op: 'clear' },
    ],
  });
  assert.ok(KnownInfoUI.buildCorrectionBatch('ses_mock_1', [{ field: 'summary', op: 'clear' }]).error);
  assert.ok(KnownInfoUI.buildCorrectionBatch('ses_mock_1', [{ field: '_turns', op: 'clear' }]).error);
  assert.ok(KnownInfoUI.buildCorrectionBatch('ses_mock_1', [{ field: 'must_see_remove', op: 'clear' }]).error);
  assert.ok(KnownInfoUI.buildCorrectionBatch('ses_mock_1', [{ field: 'destination', op: 'unsupported' }]).error);
});

test('已知信息清单 · 纠正成功刷新：用返回的 profile/summary/ready/turn/known_info 就地刷新', async () => {
  const view = knownInfoView();
  let posted = null;
  const { ctrl } = await controllerWith((call) => {
    if (call.method === 'POST') {
      posted = call;
      return { body: correctionResult() };
    }
    return { body: view };
  });
  ctrl.startDraft({ field: 'destination', op: 'replace', label: '目的地', value: '西安', text: '修改「目的地」', needsInput: true });
  const res = await ctrl.submit([{ field: 'destination', op: 'replace', value: '西安' }]);
  assert.equal(res.ok, true);
  assert.equal(posted.url, '/api/session/ses_mock_1/corrections');
  assert.deepEqual(posted.body, {
    session_id: 'ses_mock_1',
    corrections: [{ field: 'destination', op: 'replace', value: '西安' }],
  });
  const state = ctrl.getState();
  assert.equal(state.sessionId, 'ses_mock_1'); // 不重开会话
  assert.equal(state.summary, '西安 · 放松');
  assert.equal(state.ready, true);
  assert.equal(state.turn, 7);
  assert.equal(state.view.groups[0].value, '西安');
  assert.deepEqual(state.view.missing, []);
  assert.equal(state.draft, null);
  const html = KnownInfoUI.renderPanelMarkup(state);
  assert.ok(html.includes('西安') && html.includes('第 7 轮') && html.includes('信息够生成行程'));
  assert.ok(!html.includes('>成都<'));
});

test('已知信息清单 · 撤回：clear 整组与 remove_value 单值分别提交对应 op', async () => {
  const view = knownInfoView();
  const posts = [];
  const { ctrl } = await controllerWith((call) => {
    if (call.method === 'POST') {
      posts.push(call.body);
      const afterRemove = knownInfoView({
        turn: 7,
        groups: [view.groups[0], {
          field: 'must_see', label: '必去', kind: 'list',
          value: ['大熊猫基地'], editable: true, list_field: true,
        }],
      });
      const afterClear = knownInfoView({
        turn: 8,
        groups: [view.groups[0]],
        missing: [{ field: 'hours', label: '可用时长', priority: 2, blocking_ready: true }],
      });
      const result = posts.length === 1
        ? correctionResult({ turn: 7, known_info: afterRemove, applied: [{ field: 'must_see', op: 'remove_value', ok: true }] })
        : correctionResult({ turn: 8, known_info: afterClear, applied: [{ field: 'must_see', op: 'clear', ok: true }] });
      return { body: result };
    }
    return { body: view };
  });
  await ctrl.submit([{ field: 'must_see', op: 'remove_value', value: '人民公园' }]);
  await ctrl.submit([{ field: 'must_see', op: 'clear' }]);
  assert.equal(posts.length, 2);
  assert.deepEqual(posts[0].corrections, [{ field: 'must_see', op: 'remove_value', value: '人民公园' }]);
  assert.deepEqual(posts[1].corrections, [{ field: 'must_see', op: 'clear' }]);
  assert.equal(ctrl.getState().view.groups.length, 1);
  assert.ok(!KnownInfoUI.renderPanelMarkup(ctrl.getState()).includes('大熊猫基地'));
});

test('已知信息清单 · 失败提示：400/422/403/404/429 可读且不改脏已展示画像', async () => {
  const view = knownInfoView();
  const beforeMarkup = KnownInfoUI.renderPanelMarkup(KnownInfoUI.normalizeView(view));
  for (const status of [400, 422, 403, 404, 429]) {
    const { ctrl } = await controllerWith((call) => {
      if (call.method === 'POST') return { status, body: { detail: `校验未通过 (${status})` } };
      return { body: view };
    });
    const beforeState = ctrl.getState();
    await ctrl.submit([{ field: 'destination', op: 'replace', value: '西安' }]);
    const after = ctrl.getState();
    assert.ok(after.error && /未改动/.test(after.error), `status ${status} 应有可读提示`);
    assert.ok(/校验|权限|不存在|频繁/.test(after.error), `status ${status} 提示应说明原因`);
    assert.deepEqual(after.view, beforeState.view);
    assert.deepEqual(after.profile, beforeState.profile);
    assert.equal(after.summary, beforeState.summary);
    assert.equal(after.ready, beforeState.ready);
    assert.equal(after.turn, beforeState.turn);
    assert.equal(KnownInfoUI.renderPanelMarkup(after), beforeMarkup);
  }
});

test('已知信息清单 · 只读防护：转义模型文本，不渲染 HTML/内联脚本', () => {
  const view = knownInfoView({
    groups: [
      { field: 'destination', label: '目的地', kind: 'scalar', value: '<script>alert(1)</script>', editable: true, list_field: false },
      { field: '_turns', label: '内部', kind: 'scalar', value: '99', editable: true, list_field: false },
      { field: 'guidance', label: '策略', kind: 'scalar', value: 'x', editable: true, list_field: false },
      { field: 'summary', label: '一句话概括', kind: 'scalar', value: '派生文本', editable: false, list_field: false },
    ],
  });
  const html = KnownInfoUI.renderKnownInfoMarkup({ view, summary: '<img src=x onerror=alert(1)>' });
  assert.ok(!html.includes('<script>') && !html.includes('<img '));
  assert.ok(html.includes('&lt;script&gt;alert(1)&lt;/script&gt;'));
  assert.ok(!html.includes('内部') && !html.includes('策略'));
  assert.ok(html.includes('只读'));
});

// ── FE-2：Vite 对话页清单路径 + D1/D2/D3 修复（additive） ──
import * as ViteKnownInfo from '../src/known-info.js';
import { createMockFetch } from '../src/known-info-mock.js';

function makeDom() {
  const listeners = {};
  const input = { value: '' };
  const box = {
    innerHTML: '',
    addEventListener(type, fn) { listeners[type] = fn; },
    contains() { return true; },
    querySelector(sel) { return sel === '[data-ki-input]' ? input : null; },
    click(attrs) {
      const btn = { getAttribute: (k) => attrs[k] || '' };
      listeners.click({ target: { closest: () => btn } });
    },
  };
  const errBox = {
    textContent: '',
    _hidden: true,
    classList: {
      add(c) { if (c === 'hidden') errBox._hidden = true; },
      remove(c) { if (c === 'hidden') errBox._hidden = false; },
    },
  };
  return {
    getElementById(id) {
      return id === 'known-info' ? box : (id === 'known-info-error' ? errBox : null);
    },
    box, errBox, input,
  };
}

test('已知信息清单 · Vite 路径：模块暴露 K2/K4 契约端点并渲染清单与多值分列', async () => {
  assert.equal(ViteKnownInfo.CORRECTIONS_PATH, '/api/session/{session_id}/corrections');
  assert.equal(ViteKnownInfo.KNOWN_INFO_PATH, '/api/session/{session_id}/known-info');
  assert.deepEqual(ViteKnownInfo.OPS, ['replace', 'add', 'remove_value', 'clear']);
  const view = knownInfoView();
  const ctrl = ViteKnownInfo.createController({
    sessionId: 'ses_mock_1',
    fetchImpl: mockFetch(() => ({ body: view })),
  });
  await ctrl.load('ses_mock_1');
  const html = ViteKnownInfo.renderPanelMarkup(ctrl.getState());
  assert.equal((html.match(/class="ki-cell"/g) || []).length, 3);
  assert.ok(html.includes('目的地') && html.includes('成都'));
  assert.ok(html.includes('大熊猫基地') && html.includes('人民公园'));
  assert.ok(html.includes('还缺这些') && html.includes('可用时长'));
  assert.ok(html.includes('data-ki-act="confirm"') === false); // 未进入草稿态
});

test('已知信息清单 · Vite 路径：纠正成功用 CorrectionResult 就地刷新，失败不改脏', async () => {
  const view = knownInfoView();
  let failNext = false;
  let posted = null;
  const ctrl = ViteKnownInfo.createController({
    sessionId: 'ses_mock_1',
    fetchImpl: mockFetch((call) => {
      if (call.method === 'POST') {
        posted = call.body;
        if (failNext) return { status: 429, body: { detail: '限流' } };
        return { body: correctionResult() };
      }
      return { body: view };
    }),
  });
  await ctrl.load('ses_mock_1');
  const before = ctrl.getState();
  failNext = true;
  await ctrl.submit([{ field: 'destination', op: 'replace', value: '西安' }]);
  assert.ok(ctrl.getState().error.includes('操作太频繁'));
  assert.deepEqual(ctrl.getState().view, before.view);
  assert.equal(ctrl.getState().ready, before.ready);
  failNext = false;
  const res = await ctrl.submit([{ field: 'destination', op: 'replace', value: '西安' }]);
  assert.equal(res.ok, true);
  assert.deepEqual(posted.corrections, [{ field: 'destination', op: 'replace', value: '西安' }]);
  assert.equal(ctrl.getState().sessionId, 'ses_mock_1');
  assert.equal(ctrl.getState().summary, '西安 · 放松');
  assert.equal(ctrl.getState().ready, true);
  assert.equal(ctrl.getState().turn, 7);
  assert.equal(ctrl.getState().view.groups[0].value, '西安');
});

test('已知信息清单 · D1：空输入确认取消草稿并提示；失败保留已输入的草稿值', async () => {
  const view = knownInfoView();
  const dom = makeDom();
  const ctrl = ViteKnownInfo.createPanel(dom, {
    sessionId: 'ses_mock_1',
    fetchImpl: mockFetch((call) => (call.method === 'POST'
      ? { status: 422, body: { detail: '内容不合法' } }
      : { body: view })),
  });
  await ctrl.load('ses_mock_1');
  dom.box.click({ 'data-ki-act': 'edit', 'data-field': 'destination', 'data-label': '目的地', 'data-value': '成都' });
  assert.ok(dom.box.innerHTML.includes('data-ki-draft="1"'));
  dom.input.value = '   ';
  dom.box.click({ 'data-ki-act': 'confirm' });
  assert.ok(!dom.box.innerHTML.includes('data-ki-draft="1"'), '空输入确认后草稿条必须消失');
  assert.ok(dom.errBox.textContent.includes('已取消'));
  assert.equal(dom.errBox._hidden, false);

  dom.box.click({ 'data-ki-act': 'add', 'data-field': 'must_see', 'data-label': '必去' });
  dom.input.value = '新景点';
  dom.box.click({ 'data-ki-act': 'confirm' });
  await new Promise((r) => setTimeout(r, 0));
  assert.ok(dom.errBox.textContent.includes('内容不合法'));
  assert.ok(dom.box.innerHTML.includes('data-ki-draft="1"'), '失败后草稿条应保留');
  assert.ok(dom.box.innerHTML.includes('value="新景点"'), '失败后已输入草稿值不得被重绘清空');
  assert.ok(dom.box.innerHTML.includes('成都'));
  dom.box.click({ 'data-ki-act': 'cancel' });
  assert.ok(!dom.box.innerHTML.includes('data-ki-draft="1"'));
  assert.equal(dom.errBox.textContent, '');
});

test('已知信息清单 · D2：mock missing 与 BE-1 build_known_info_view 对齐', async () => {
  const MockUI = require('../../app/static/known-info-mock.js');
  const prevLocation = globalThis.location;
  const prevFetch = globalThis.KnownInfoFetch;
  globalThis.location = { search: '' };
  try {
    const clearBody = {
      session_id: 'ses_mock_1',
      corrections: ['primary', 'hours', 'companions', 'destination'].map((field) => ({ field, op: 'clear' })),
    };
    await globalThis.KnownInfoFetch('/api/session/ses_mock_1/corrections', {
      method: 'POST', body: JSON.stringify(clearBody),
    });
    const res = await globalThis.KnownInfoFetch('/api/session/ses_mock_1/known-info', {});
    const view = await res.json();
    assert.deepEqual(view.missing.map((m) => m.field), ['primary', 'hours', 'companions', 'destination']);
    assert.equal(view.missing[3].priority, 4);
    assert.equal(view.missing[3].blocking_ready, false);
    assert.deepEqual(view.missing.slice(0, 3).map((m) => m.blocking_ready), [true, true, true]);
    const viteMock = createMockFetch();
    await viteMock('/api/session/ses_mock_1/corrections', {
      method: 'POST', body: JSON.stringify(clearBody),
    });
    const viteView = await (await viteMock('/api/session/ses_mock_1/known-info', {})).json();
    assert.deepEqual(viteView.missing, view.missing);
  } finally {
    globalThis.location = prevLocation;
    globalThis.KnownInfoFetch = prevFetch;
    void MockUI;
  }
});

test('已知信息清单 · D3：refreshFromChat 的 GET 失败时整组回退，不混显新旧 ready/turn', async () => {
  const view = knownInfoView();
  let failGet = false;
  const fetchImpl = mockFetch((call) => {
    if (call.method === 'GET' && failGet) return { status: 404, body: { detail: 'not found' } };
    return { body: view };
  });
  for (const mod of [KnownInfoUI, ViteKnownInfo]) {
    const ctrl = mod.createController({ sessionId: 'ses_mock_1', fetchImpl });
    await ctrl.load('ses_mock_1');
    const before = ctrl.getState();
    failGet = true;
    await ctrl.refreshFromChat({
      session_id: 'ses_mock_1', ready: true, turn: 9,
      summary: '新摘要', profile: { destination: '西安' },
    });
    const after = ctrl.getState();
    assert.ok(after.error.includes('清单暂时读不出来'));
    assert.equal(after.ready, before.ready);
    assert.equal(after.turn, before.turn);
    assert.equal(after.summary, before.summary);
    assert.deepEqual(after.view, before.view);
    const html = mod.renderPanelMarkup(after);
    assert.ok(html.includes('成都') && html.includes('第 6 轮'));
    assert.ok(!html.includes('新摘要') && !html.includes('第 9 轮'));
    // 成功时整组刷新，ready/turn/groups/missing 同源
    failGet = false;
    await ctrl.refreshFromChat({ session_id: 'ses_mock_1', ready: true, turn: 9, known_info: knownInfoView({ ready: true, turn: 9, groups: [], missing: [] }) });
    assert.equal(ctrl.getState().ready, true);
    assert.equal(ctrl.getState().turn, 9);
    assert.equal(ctrl.getState().error, '');
  }
});


