// I3-D（014 · 反馈第 54 条前端部分）：出发位置（origin）作为「已获知信息清单」普通条目
// 验收测试：origin 条目渲染（有值/无值空槽位）、就地填写/修改/清空经既有
// /api/session/{sid}/corrections 更正端点（不发明新接口）、清空回显为空、文本转义、
// 会话级语义（不触画像/记忆端点）、键盘焦点 token。
// 夹具模拟 I3-C 的 groups[].field==="origin" / missing[].field==="origin" 契约，
// 不依赖后端并行进度；禁网：所有请求走注入 fetchImpl。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as KI from '../src/known-info.js';

const tick = () => new Promise((r) => setTimeout(r, 0));

// ── 夹具：模拟真实端点形状（K4 GET known-info / K2 POST corrections）──
// 后端 I3-C 语义：origin 有值 → 进 groups；无值 → 进 missing（非阻塞，priority 5）。
function makeSession(initialProfile = {}) {
  const profile = { ...initialProfile };
  let turn = 6;
  const calls = [];
  const LABELS = {
    destination: '目的地', origin: '出发地', hours: '可用时长',
    companions: '同伴', primary: '主动机',
  };
  const SCALARS = ['destination', 'origin', 'hours', 'companions', 'primary'];
  const blank = (v) => v == null || String(v).trim() === '';

  function buildView() {
    const groups = [];
    SCALARS.forEach((field) => {
      if (blank(profile[field])) return;
      groups.push({
        field, label: LABELS[field], kind: 'scalar', value: String(profile[field]),
        editable: true, list_field: false,
      });
    });
    const missing = [];
    SCALARS.forEach((field, i) => {
      if (!blank(profile[field])) return;
      missing.push({
        field, label: LABELS[field],
        priority: field === 'origin' ? 5 : i + 1,
        blocking_ready: field === 'origin' ? false : field === 'destination' ? false : true,
      });
    });
    return { empty: groups.length === 0, ready: true, turn, groups, missing };
  }

  const json = (data, status = 200) => Promise.resolve({
    ok: status >= 200 && status < 300, status, json: () => Promise.resolve(data),
  });

  const fetchImpl = (url, init) => {
    const method = (init && init.method) || 'GET';
    calls.push({ url, method, body: init && init.body ? JSON.parse(init.body) : null });
    const m = /\/api\/session\/([^/]+)\/(known-info|corrections)$/.exec(url);
    if (!m) return json({ detail: '未支持的端点' }, 404);
    const sessionId = decodeURIComponent(m[1]);
    if (m[2] === 'known-info' && method === 'GET') {
      return json(Object.assign({ session_id: sessionId }, buildView()));
    }
    if (m[2] === 'corrections' && method === 'POST') {
      const body = init && init.body ? JSON.parse(init.body) : {};
      const applied = (body.corrections || []).map((op) => {
        if (op.op === 'clear') delete profile[op.field];
        else if (op.op === 'replace') profile[op.field] = op.value;
        else throw new Error(`夹具未实现的 op：${op.op}`);
        return { field: op.field, op: op.op, ok: true };
      });
      turn += 1;
      return json({
        ok: true, session_id: sessionId, profile: { ...profile }, summary: '',
        ready: true, turn, known_info: buildView(), applied,
      });
    }
    return json({ detail: '未支持的端点' }, 404);
  };

  return { fetchImpl, calls, profile };
}

// ── DOM 桩（同 walks.test.js 惯例：仅面板宿主要素）──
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
    textContent: '', _hidden: true,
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

// ── 1. 契约不扩：仍只走既有 K2/K4 端点 ──
test('I3D · 端点契约不扩：复用既有 corrections/known-info 端点', () => {
  assert.equal(KI.CORRECTIONS_PATH, '/api/session/{session_id}/corrections');
  assert.equal(KI.KNOWN_INFO_PATH, '/api/session/{session_id}/known-info');
  assert.deepEqual(KI.OPS, ['replace', 'add', 'remove_value', 'clear']);
});

// ── 2. origin 有值：普通条目与目的地/时长/同伴并列 ──
test('I3D · origin 有值：作为清单普通条目并列渲染并可改/撤回', async () => {
  const srv = makeSession({ destination: '成都', hours: '2天', companions: '父母', origin: '重庆' });
  const ctrl = KI.createController({ sessionId: 'ses_014', fetchImpl: srv.fetchImpl });
  await ctrl.load('ses_014');
  const html = KI.renderPanelMarkup(ctrl.getState());
  assert.ok(html.includes('data-field="origin"'), 'origin 应作为清单条目渲染');
  assert.ok(html.includes('重庆') && html.includes('出发地'));
  // 并列：与目的地同在唯一 .ki-groups 容器内，非独立控件
  assert.equal((html.match(/class="ki-groups"/g) || []).length, 1, '不应出现独立位置容器');
  const gi = html.indexOf('class="ki-groups"');
  const oi = html.indexOf('data-field="origin"');
  const di = html.indexOf('data-field="destination"');
  const mi = html.indexOf('ki-missing');
  assert.ok(gi >= 0 && gi < oi && oi < mi, 'origin 条目应在 .ki-groups 内');
  assert.ok(gi < di && di < mi, '目的地条目同在清单内');
  assert.ok(/data-ki-act="edit"[^>]*data-field="origin"/.test(html), 'origin 应有就地修改入口');
  assert.ok(/data-ki-act="clear"[^>]*data-field="origin"/.test(html), 'origin 应有撤回入口');
});

// ── 3. origin 无值：清单内空槽位（非阻塞、非独立大控件）──
test('I3D · origin 无值：渲染空槽位条目，缺口如实非阻塞', async () => {
  const srv = makeSession({ destination: '成都', hours: '2天', companions: '父母' });
  const ctrl = KI.createController({ sessionId: 'ses_014', fetchImpl: srv.fetchImpl });
  await ctrl.load('ses_014');
  const html = KI.renderPanelMarkup(ctrl.getState());
  assert.ok(html.includes('data-field="origin"'), 'missing origin 应在清单内补空槽位条目');
  assert.ok(html.includes('ki-cell-empty'), '空槽位应有空单元格样式类');
  assert.ok(html.includes('未填写'), '空槽位应如实显示未填写');
  assert.ok(/data-ki-act="edit"[^>]*data-field="origin"[^>]*data-ki-empty="1"/.test(html),
    '空槽位应提供「填」入口（复用 edit/replace 通道）');
  const gi = html.indexOf('class="ki-groups"');
  const oi = html.indexOf('data-field="origin"');
  assert.ok(gi >= 0 && gi < oi, '空槽位应在通用 .ki-groups 容器内，不是独立大控件');
  // 缺口如实：origin 非阻塞，不标「影响行程」
  const gap = html.match(/<li class="ki-gap" data-field="origin"[^>]*>[\s\S]*?<\/li>/);
  assert.ok(gap, 'origin 缺口应如实列出');
  assert.ok(gap[0].includes('data-blocking="0"'), 'origin 缺口非阻塞');
  assert.ok(!gap[0].includes('影响行程'), 'origin 缺口不得标影响行程');
});

// ── 4. 全空清单：origin 空槽位仍呈现（会话级可选项）──
test('I3D · 空清单 + origin 缺失：空槽位与空态提示并存', async () => {
  const srv = makeSession({});
  const ctrl = KI.createController({ sessionId: 'ses_014', fetchImpl: srv.fetchImpl });
  await ctrl.load('ses_014');
  const html = KI.renderPanelMarkup(ctrl.getState());
  assert.ok(html.includes('还没记录到信息'), '空态提示保留');
  assert.ok(html.includes('data-field="origin"') && html.includes('ki-cell-empty'),
    'origin 空槽位应在空清单中呈现');
});

// ── 5. 就地填写：空槽位 → 输入 → 经真实 corrections 端点 replace → 就地刷新 ──
test('I3D · 空槽位填写：经既有 corrections 端点提交并就地刷新', async () => {
  const srv = makeSession({ destination: '成都', hours: '2天', companions: '父母' });
  const dom = makeDom();
  const ctrl = KI.createPanel(dom, { sessionId: 'ses_014', fetchImpl: srv.fetchImpl });
  await ctrl.load('ses_014');
  dom.box.click({
    'data-ki-act': 'edit', 'data-field': 'origin', 'data-label': '出发地',
    'data-value': '', 'data-ki-empty': '1',
  });
  assert.ok(dom.box.innerHTML.includes('data-ki-draft="1"'), '应进入草稿态');
  assert.ok(dom.box.innerHTML.includes('填写「出发地」'), '空槽位草稿文案应为填写');
  dom.input.value = '重庆';
  dom.box.click({ 'data-ki-act': 'confirm' });
  await tick(); await tick();
  const post = srv.calls.find((c) => c.method === 'POST');
  assert.ok(post, '填写必须经 POST corrections 端点');
  assert.ok(post.url.endsWith('/api/session/ses_014/corrections'), '必须走既有更正端点');
  assert.deepEqual(post.body.corrections, [{ field: 'origin', op: 'replace', value: '重庆' }]);
  // 就地刷新：origin 有值显示，空槽位消失
  assert.ok(dom.box.innerHTML.includes('重庆'), '刷新后应显示 origin 值');
  assert.ok(!dom.box.innerHTML.includes('ki-cell-empty'), '填写后空槽位应消失');
  assert.ok(!dom.box.innerHTML.includes('未填写'));
  // 会话级：全程只触会话 known-info/corrections 端点，不触画像/记忆端点
  srv.calls.forEach((c) => {
    assert.ok(/\/api\/session\/ses_014\/(known-info|corrections)$/.test(c.url),
      `不得触及其他端点：${c.url}`);
  });
});

// ── 6. 修改与清空：改→replace；撤回→clear；清空后如实回显为空 ──
test('I3D · origin 修改/清空：clear 后如实回显为空槽位', async () => {
  const srv = makeSession({ destination: '成都', hours: '2天', companions: '父母', origin: '重庆' });
  const ctrl = KI.createController({ sessionId: 'ses_014', fetchImpl: srv.fetchImpl });
  await ctrl.load('ses_014');
  // 修改
  await ctrl.submit([{ field: 'origin', op: 'replace', value: '上海' }]);
  assert.ok(KI.renderPanelMarkup(ctrl.getState()).includes('上海'), '修改后应显示新值');
  // 清空
  await ctrl.submit([{ field: 'origin', op: 'clear' }]);
  const posts = srv.calls.filter((c) => c.method === 'POST');
  assert.deepEqual(posts[1].body.corrections, [{ field: 'origin', op: 'clear' }],
    '清空必须走 clear op');
  const html = KI.renderPanelMarkup(ctrl.getState());
  assert.ok(!html.includes('上海') && !html.includes('重庆'), '清空后旧值不得残留');
  assert.ok(html.includes('ki-cell-empty') && html.includes('未填写'),
    '清空后 origin 应如实回显为空槽位（下次引导可再问）');
});

// ── 7. 转义：origin 值/label 注入不得进入 DOM 结构 ──
test('I3D · 转义：origin 值与 label 的 HTML 注入全部转义', () => {
  const view = {
    empty: false, ready: true, turn: 2,
    groups: [{
      field: 'origin', label: '<script>alert(2)</script>', kind: 'scalar',
      value: '<img src=x onerror=alert(1)>', editable: true, list_field: false,
    }],
    missing: [],
  };
  const html = KI.renderKnownInfoMarkup(view);
  assert.ok(!html.includes('<img'), '值中的 <img 不得原样渲染');
  assert.ok(!html.includes('<script'), 'label 中的 <script 不得原样渲染');
  assert.ok(html.includes('&lt;img src=x onerror=alert(1)&gt;'), '值应完整转义');
  assert.ok(html.includes('&lt;script&gt;'), 'label 应完整转义');
  // 空槽位合成路径的 label 同样来自服务端文本，须转义
  const v2 = KI.normalizeView({
    groups: [],
    missing: [{ field: 'origin', label: '<b>x</b>', priority: 5, blocking_ready: false }],
  });
  const html2 = KI.renderKnownInfoMarkup({ view: v2 });
  assert.ok(!html2.includes('<b>'), '空槽位 label 不得原样渲染');
  assert.ok(html2.includes('&lt;b&gt;x&lt;/b&gt;'), '空槽位 label 应完整转义');
});

// ── 8. normalizeView 单元：合成规则 ──
test('I3D · normalizeView：origin 有组不重复补槽位；missing 含 origin 才补', () => {
  const withGroup = KI.normalizeView({
    groups: [{ field: 'origin', label: '出发地', kind: 'scalar', value: '重庆', editable: true }],
    missing: [{ field: 'origin', label: '出发地', priority: 5, blocking_ready: false }],
  });
  assert.equal(withGroup.groups.filter((g) => g.field === 'origin').length, 1,
    '已有 origin 组时不得重复补空槽位');
  assert.equal(withGroup.groups[0].value, '重庆');

  const gapOnly = KI.normalizeView({
    groups: [],
    missing: [{ field: 'origin', label: '出发地', priority: 5, blocking_ready: false }],
  });
  assert.equal(gapOnly.groups.length, 1, 'missing origin 应补一个空槽位条目');
  assert.equal(gapOnly.groups[0].field, 'origin');
  assert.deepEqual(gapOnly.groups[0].values, []);
  assert.equal(gapOnly.groups[0].editable, true, '空槽位应可就地填写');
  assert.equal(gapOnly.missing.length, 1, '服务端缺口如实保留');

  const noOrigin = KI.normalizeView({
    groups: [],
    missing: [{ field: 'primary', label: '主动机', priority: 1, blocking_ready: true }],
  });
  assert.equal(noOrigin.groups.length, 0, 'missing 不含 origin 时不得凭空补槽位');
});

// ── 9. 样式：空槽位 + 键盘焦点可见沿用全局 token ──
test('I3D · known-info.css：空槽位样式与 :focus-visible 焦点 token', () => {
  const css = readFileSync(new URL('../src/known-info.css', import.meta.url), 'utf8');
  assert.ok(css.includes('ki-cell-empty'), '应提供空槽位单元格样式');
  assert.ok(css.includes(':focus-visible'), '清单控件必须键盘聚焦可见');
  assert.ok(css.includes('var(--focus)'), '聚焦环必须复用全局 --focus token');
  assert.ok(!css.includes('rgba(76, 141, 255') && !css.includes('rgba(76,141,255'),
    '不得引入旧蓝（P12 清零口径）');
});