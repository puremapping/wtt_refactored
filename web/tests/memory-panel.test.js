/**
 * T011 前端长期记忆/候选纯函数 Node 测试先行
 * 契约：specs/010-memory-candidates/contracts/memory-contracts.md K6
 *       data-model.md §7.1 / §7.3
 *
 * 说明：先用 try/catch 容错动态 import（避免模块不存在时顶层 reject 导致文件级 0 tests），
 * 并在 import 前 stub globalThis.fetch 计数，断言模块加载零 fetch。
 * 每个 test() 通过 need(name) 运行时解析导出，模块未实现时全部干净失败（红灯）。
 */

import { test } from 'node:test';
import assert from 'node:assert/strict';

let fetchCalls = 0;
const origFetch = globalThis.fetch;
globalThis.fetch = (...a) => { fetchCalls++; throw new Error('unexpected fetch'); };

let mod = {};
let loadError = null;
try {
  mod = await import('../src/memory-panel.js');
} catch (e) {
  loadError = e;
}

// 后续纯函数测试也不允许触发 fetch；保留 stub 并在末尾测试中不还原亦可（进程退出即释放）。
void origFetch;

function need(name) {
  if (loadError) {
    assert.fail('memory-panel 模块不存在或加载失败: ' + (loadError && loadError.message));
  }
  const fn = mod[name];
  assert.equal(typeof fn, 'function', '尚未导出函数 ' + name);
  return fn;
}

function makeMemory(overrides = {}) {
  return {
    id: 'm_1',
    field: 'pace',
    field_label: '节奏偏好',
    value: '松散',
    value_text: '松散',
    source_session_id: 'ses_1',
    evidence: '我想松散',
    created_at: '2026-12-26T10:00:00',
    updated_at: '2026-12-26T11:00:00',
    ...overrides,
  };
}

function makeCandidate(overrides = {}) {
  return {
    id: 'mc_1',
    session_id: 'ses_abc',
    field: 'pace',
    field_label: '节奏偏好',
    value: '松散',
    value_text: '松散',
    kind: 'update',
    evidence: '我想松散一点',
    status: 'pending',
    created_at: '2026-12-26T10:00:00',
    decided_at: '',
    ...overrides,
  };
}

// ---------- 1. 导出与加载零 fetch ----------

test('模块加载零 fetch 且 6 个纯函数全部导出为函数', () => {
  assert.equal(fetchCalls, 0, '模块加载时不得发起 fetch');
  if (loadError) {
    assert.fail('memory-panel 模块不存在或加载失败: ' + (loadError && loadError.message));
  }
  const names = [
    'escapeHtml',
    'memoryFieldLabel',
    'formatProvenance',
    'renderMemoryItem',
    'renderCandidateItem',
    'parseMemoryInputValue',
  ];
  for (const name of names) {
    assert.equal(typeof mod[name], 'function', '应导出函数 ' + name);
  }
  assert.equal(fetchCalls, 0, '检查导出过程不得触发 fetch');
});

// ---------- 2. escapeHtml ----------

test('escapeHtml 五字符转义、不重复转义及特殊输入兜底', () => {
  const escapeHtml = need('escapeHtml');
  assert.equal(escapeHtml('&<>"\''), '&amp;&lt;&gt;&quot;&#39;');
  assert.equal(escapeHtml('&'), '&amp;');
  assert.equal(escapeHtml('<'), '&lt;');
  assert.equal(escapeHtml('>'), '&gt;');
  assert.equal(escapeHtml('"'), '&quot;');
  assert.equal(escapeHtml("'"), '&#39;');
  assert.equal(escapeHtml('&lt;'), '&amp;lt;', '先转 & 单次替换，不把 &amp; 重复转成 &amp;amp;');
  assert.equal(escapeHtml('&amp;'), '&amp;amp;');
  assert.equal(escapeHtml(null), '');
  assert.equal(escapeHtml(undefined), '');
  assert.equal(escapeHtml(123), '123');
});

// ---------- 3. memoryFieldLabel ----------

test('memoryFieldLabel 四字段中文精确映射与未知字段字符串回退', () => {
  const memoryFieldLabel = need('memoryFieldLabel');
  assert.equal(memoryFieldLabel('pace'), '节奏偏好');
  assert.equal(memoryFieldLabel('companions'), '常用同伴');
  assert.equal(memoryFieldLabel('interests'), '兴趣点');
  assert.equal(memoryFieldLabel('avoid'), '避免项');
  assert.equal(typeof memoryFieldLabel('unknown_field'), 'string', '未知字段回退为字符串');
});

// ---------- 4. parseMemoryInputValue ----------

test('parseMemoryInputValue 列表字段按 [,，、] 切分并去空白去空段', () => {
  const parseMemoryInputValue = need('parseMemoryInputValue');
  assert.deepEqual(
    parseMemoryInputValue('interests', '古建筑， 咖啡馆、美食  '),
    ['古建筑', '咖啡馆', '美食'],
  );
  assert.deepEqual(
    parseMemoryInputValue('avoid', ' 辣, ， 、拥挤,,  '),
    ['辣', '拥挤'],
    '空段与纯空格段必须被过滤',
  );
  assert.deepEqual(parseMemoryInputValue('interests', '   '), []);
});

test('parseMemoryInputValue 标量字段返回 trim 后的字符串', () => {
  const parseMemoryInputValue = need('parseMemoryInputValue');
  assert.equal(parseMemoryInputValue('pace', ' 适中 '), '适中');
  assert.equal(parseMemoryInputValue('companions', '  朋友  '), '朋友');
  assert.equal(parseMemoryInputValue('pace', null), '');
});

// ---------- 5. formatProvenance ----------

test('formatProvenance 对 Memory 与 Candidate 均返回含会话 id 与时间的字符串', () => {
  const formatProvenance = need('formatProvenance');
  const memText = formatProvenance(makeMemory({ source_session_id: 'ses_abc' }), true);
  assert.equal(typeof memText, 'string');
  assert.ok(memText.includes('ses_abc'), 'Memory 来源文本应包含 source_session_id');

  const candText = formatProvenance(makeCandidate({ session_id: 'ses_abc' }), false);
  assert.equal(typeof candText, 'string');
  assert.ok(candText.includes('ses_abc'), 'Candidate 来源文本应包含 session_id');
});

test('formatProvenance 冻结返回未转义纯文本，由 render 统一转义', () => {
  const formatProvenance = need('formatProvenance');
  const renderMemoryItem = need('renderMemoryItem');
  const mem = makeMemory({ evidence: '我说 <b>想松散</b>' });
  const text = formatProvenance(mem, true);
  assert.equal(typeof text, 'string');
  assert.ok(text.includes('<b>'), 'formatProvenance 返回纯文本，包含原 evidence 字符');
  assert.ok(text.includes('我想松散') || text.includes('想松散'), 'formatProvenance 非空 evidence 应拼接证据片段');

  const html = renderMemoryItem(mem);
  assert.ok(!html.includes('<b>想松散</b>'), 'renderMemoryItem 不得把 evidence 中的标签原样插入 HTML');
  assert.ok(html.includes('&lt;b&gt;'), 'renderMemoryItem 应对 evidence 中的 < > 转义');
});

// ---------- 6. renderMemoryItem ----------

test('renderMemoryItem 含字段标签值文本来源与编辑删除按钮属性', () => {
  const renderMemoryItem = need('renderMemoryItem');
  const html = renderMemoryItem(makeMemory());
  assert.equal(typeof html, 'string');
  assert.ok(html.includes('节奏偏好'), '应含 field_label');
  assert.ok(html.includes('松散'), '应含 value_text');
  assert.ok(html.includes('ses_1'), '应含来源会话 id');
  assert.ok(html.includes('data-mem-edit'), '应含编辑按钮 data-mem-edit');
  assert.ok(html.includes('data-mem-del'), '应含删除按钮 data-mem-del');
  assert.ok(html.includes('data-mem-id'), '应含 data-mem-id 属性');
  assert.ok(html.includes('"m_1"'), '按钮 data-mem-id 应包含 "m_1"');
});

// ---------- 7. renderCandidateItem ----------

test('renderCandidateItem kind 为 update 时含更新偏好文案与确认拒绝按钮', () => {
  const renderCandidateItem = need('renderCandidateItem');
  const html = renderCandidateItem(makeCandidate({ kind: 'update', value_text: '松散' }));
  assert.equal(typeof html, 'string');
  assert.ok(html.includes('更新偏好'), 'kind=update 时应含「更新偏好」提示');
  assert.ok(html.includes('松散'), '应含候选 value_text（如松散）');
  assert.ok(html.includes('data-cand-act="confirm"'), '应含确认按钮 data-cand-act="confirm"');
  assert.ok(html.includes('data-cand-act="reject"'), '应含拒绝按钮 data-cand-act="reject"');
  assert.ok(html.includes('data-cand-id'), '应含 data-cand-id 属性');
});

test('renderCandidateItem kind 为 new 时不含更新偏好且空 evidence 不出现 undefined/null', () => {
  const renderCandidateItem = need('renderCandidateItem');
  const html = renderCandidateItem(makeCandidate({
    kind: 'new',
    evidence: '',
    field: 'interests',
    field_label: '兴趣点',
    value: ['古建筑'],
    value_text: '古建筑',
  }));
  assert.equal(typeof html, 'string');
  assert.ok(!html.includes('更新偏好'), 'kind=new 时不得含「更新偏好」');
  assert.ok(!html.includes('undefined'), '空 evidence 时不得出现 undefined 字样');
  assert.ok(!html.includes('null'), '空 evidence 时不得出现 null 字样');
});

// ---------- 8. XSS 转义 ----------

test('XSS：renderMemoryItem 对 value_text/evidence/field_label/id 全部转义无裸标签与属性逃逸', () => {
  const renderMemoryItem = need('renderMemoryItem');
  const html = renderMemoryItem(makeMemory({
    value_text: '<script>alert(1)</script>',
    evidence: '<img src=x onerror=alert(1)>',
    field_label: '"><b>x</b>',
    id: '"><script>',
  }));
  assert.equal(typeof html, 'string');
  assert.ok(!html.includes('<script>'), '输出不得含 <script>');
  assert.ok(!html.includes('<img '), '输出不得含 <img ');
  assert.ok(!html.includes('"><b>'), '输出不得含未转义的 "><b>');
  assert.ok(html.includes('&lt;script&gt;'), '输出应含转义后的 &lt;script&gt;');
  assert.ok(html.includes('&quot;'), '属性与文本中的双引号应转义为 &quot;');
});

test('XSS：renderCandidateItem 对 value_text/evidence/field_label/id 全部转义无裸标签与属性逃逸', () => {
  const renderCandidateItem = need('renderCandidateItem');
  const html = renderCandidateItem(makeCandidate({
    value_text: '<script>alert(1)</script>',
    evidence: '<img src=x onerror=alert(1)>',
    field_label: '"><b>x</b>',
    id: '"><script>',
  }));
  assert.equal(typeof html, 'string');
  assert.ok(!html.includes('<script>'), '输出不得含 <script>');
  assert.ok(!html.includes('<img '), '输出不得含 <img ');
  assert.ok(!html.includes('"><b>'), '输出不得含未转义的 "><b>');
  assert.ok(html.includes('&lt;script&gt;'), '输出应含转义后的 &lt;script&gt;');
  assert.ok(html.includes('&quot;'), '属性与文本中的双引号应转义为 &quot;');
});

// ---------- 9. T018 XSS/属性注入与输入鲁棒守卫 ----------

test('守卫：renderMemoryItem 恶意字段全转义无属性逃逸', () => {
  const renderMemoryItem = need('renderMemoryItem');
  const parseMemoryInputValue = need('parseMemoryInputValue');
  const h = renderMemoryItem(makeMemory({
    id: '"><script>alert(1)</script>',
    field_label: '<img src=x onerror=alert(1)>',
    value_text: '"><script>alert(2)</script>',
    evidence: '"><b onmouseover=alert(3)>hi</b>',
    source_session_id: '<script>alert(4)</script>',
  }));
  assert.equal(typeof h, 'string');
  assert.ok(!h.includes('<script>'), '输出不得含裸 <script>');
  assert.ok(!h.includes('<img src='), '输出不得含裸 <img src=');
  assert.ok(!h.includes('<b onmouseover='), '输出不得含裸 <b onmouseover=');
  assert.ok(h.includes('&lt;script&gt;'), '输出应含转义后的 &lt;script&gt;');
  assert.ok(h.includes('&quot;&gt;'), '输出应含转义后的 &quot;&gt;');
  assert.ok(h.includes('&quot;'), '双引号应转义为 &quot;');
  assert.doesNotThrow(() => parseMemoryInputValue('interests', null), 'parseMemoryInputValue(interests, null) 不得抛异常');
  assert.deepEqual(parseMemoryInputValue('interests', null), [], 'interests + null 返回空数组');
  assert.doesNotThrow(() => parseMemoryInputValue('pace', 123), 'parseMemoryInputValue(pace, 123) 不得抛异常');
  assert.equal(parseMemoryInputValue('pace', 123), '123', 'pace + 数字按字符串返回');
});

test('守卫：renderCandidateItem 恶意字段全转义且不改公开结构', () => {
  const renderCandidateItem = need('renderCandidateItem');
  const h = renderCandidateItem(makeCandidate({
    id: '"><img src=x onerror=alert(1)>',
    field: 'javascript:alert(1)',
    field_label: '<script>alert(1)</script>',
    value: 'javascript:alert(1)',
    value_text: '"><script>alert(2)</script>',
    evidence: '"><img src=x onerror=alert(3)>',
    session_id: '<script>alert(4)</script>',
  }));
  assert.equal(typeof h, 'string');
  assert.ok(!h.includes('<script>'), '输出不得含裸 <script>');
  assert.equal((h.match(/<img/gi) || []).length, 0, '输出不得生成 <img 标签');
  assert.ok(!h.includes('<a '), '输出不得生成 <a 标签');
  assert.ok(!h.includes('href='), '输出不得含 href 属性承载 javascript: 载荷');
  assert.ok(h.includes('&lt;script&gt;'), '输出应含转义后的 &lt;script&gt;');
  assert.ok(h.includes('&quot;'), '双引号应转义为 &quot;');
  assert.ok(
    h.includes('data-cand-id="&quot;&gt;&lt;img src=x onerror=alert(1)&gt;"'),
    'id 属性值中的引号与标签字符应被转义，不得逃逸出属性',
  );
  assert.ok(h.includes('data-cand-act="confirm"'), '确认按钮结构保留');
  assert.ok(h.includes('data-cand-act="reject"'), '拒绝按钮结构保留');
});

test('守卫：仓库根 data/wtt.db 不存在（测试零落盘副作用）', async () => {
  const fs = await import('node:fs');
  const { fileURLToPath } = await import('node:url');
  const dbPath = fileURLToPath(new URL('../../data/wtt.db', import.meta.url));
  assert.equal(fs.existsSync(dbPath), false, '不应存在 data/wtt.db: ' + dbPath);
});

// ---------- 10. AUTO-2 方案甲：纯查看/编辑 + 自动提取开关 ----------

test('AUTO-2：web/me.html 保留固定节点与文案，移除手填会话 ID 与提取按钮，新增自动提取开关', async () => {
  const fs = await import('node:fs');
  const { fileURLToPath } = await import('node:url');
  const html = fs.readFileSync(fileURLToPath(new URL('../me.html', import.meta.url)), 'utf-8');
  for (const keep of [
    'data-pane="longterm"',
    '<section id="pane-longterm" class="pane hidden">',
    'id="ltm-candidates"',
    'id="ltm-list"',
    'id="ltm-btn-clear-all"',
    'id="ltm-msg"',
    'id="ltm-auto-extract" type="checkbox"',
  ]) {
    assert.ok(html.includes(keep), 'web/me.html 应保留/新增 ' + keep);
  }
  assert.ok(html.includes('对话后自动整理长期记忆候选'), '开关标签文案应明确自动整理');
  const hintMatch = html.match(/<p class="ltm-auto-hint">([^<]+)<\/p>/);
  assert.ok(hintMatch, '应存在唯一常驻提示节点 ltm-auto-hint');
  const hint = hintMatch[1];
  assert.ok(hint.includes('自动'), '常驻提示应含「自动」关键语义');
  assert.ok(hint.includes('确认后'), '常驻提示应含「确认后」关键语义');
  assert.ok(hint.includes('对话后系统会自动整理偏好候选'), '常驻提示应说明默认开启的自动整理');
  assert.ok(hint.includes('只有你点确认或编辑确认后才会记入长期记忆'), '常驻提示应明确确认后才记入长期记忆');
  assert.equal(html.split(hint).length - 1, 1, '常驻提示文案应只在 ltm-auto-hint 出现一次，避免重复漂移');
  for (const removed of ['ltm-session-input', 'ltm-btn-extract', '会话 ID：', '从会话提取偏好候选']) {
    assert.ok(!html.includes(removed), 'web/me.html 不应包含 ' + removed);
  }
  const js = fs.readFileSync(fileURLToPath(new URL('../src/memory-panel.js', import.meta.url)), 'utf-8');
  for (const removed of ['ltm-session-input', 'ltm-btn-extract', "api('/api/memories/candidates', {"]) {
    assert.ok(!js.includes(removed), 'web/src/memory-panel.js 不应包含 ' + removed);
  }
});

// 轻量内存 DOM：仅覆盖 memory-panel.js 实际用到的节点能力，不引入 jsdom/网络依赖
class FakeClassList {
  constructor(classes = []) { this.set = new Set(classes); }
  add(c) { this.set.add(c); }
  remove(c) { this.set.delete(c); }
  contains(c) { return this.set.has(c); }
}

function fakeEl(id, tag = 'div', classes = []) {
  return {
    id,
    tagName: tag.toUpperCase(),
    dataset: {},
    classList: new FakeClassList(classes),
    checked: false,
    disabled: false,
    value: '',
    innerHTML: '',
    textContent: '',
    listeners: {},
    addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
    dispatch(type, evt = {}) {
      for (const fn of this.listeners[type] || []) fn({ target: this, ...evt });
    },
    contains(other) { return other === this; },
    closest() { return null; },
    querySelector() { return null; },
  };
}

async function flush() {
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
}

test('AUTO-2：内存 DOM 下自动加载候选/记忆/开关状态，开关 POST 成功与失败提示', async () => {
  const stubFetch = globalThis.fetch;
  const origDocument = globalThis.document;
  const nodes = {
    'pane-longterm': fakeEl('pane-longterm'),
    'me-content': fakeEl('me-content', 'div', []),
    'ltm-msg': fakeEl('ltm-msg'),
    'ltm-list': fakeEl('ltm-list'),
    'ltm-candidates': fakeEl('ltm-candidates'),
    'ltm-auto-extract': fakeEl('ltm-auto-extract', 'input'),
    'ltm-btn-refresh': fakeEl('ltm-btn-refresh', 'button'),
  };
  const tabBtn = fakeEl('tab-longterm', 'button');
  globalThis.document = {
    getElementById: (id) => nodes[id] || null,
    querySelector: (sel) => (sel === '.me-tab[data-pane="longterm"]' ? tabBtn : null),
  };

  const calls = [];
  const state = { enabled: true, failPost: false };
  globalThis.fetch = async (url, opts = {}) => {
    calls.push({ url, opts });
    let body = {};
    if (url === '/api/memories') {
      body = { items: [makeMemory({ value_text: '慢节奏' })] };
    } else if (url === '/api/memories/candidates') {
      body = { items: [makeCandidate({ value_text: '松散' })] };
    } else if (url === '/api/memories/auto-extract') {
      if (opts.method === 'POST') {
        if (state.failPost) {
          return { ok: false, status: 500, json: async () => ({ detail: '保存失败' }) };
        }
        state.enabled = JSON.parse(opts.body).enabled;
      }
      body = { ok: true, enabled: state.forceDisabled ? false : state.enabled };
    }
    return { ok: true, status: 200, json: async () => body };
  };

  try {
    await import('../src/memory-panel.js?auto2=dom');
    await flush();

    // 初始自动加载：GET 候选、记忆、开关
    const urls = calls.map((c) => c.url);
    assert.ok(urls.includes('/api/memories'), '应自动 GET /api/memories');
    assert.ok(urls.includes('/api/memories/candidates'), '应自动 GET /api/memories/candidates');
    assert.ok(urls.includes('/api/memories/auto-extract'), '应自动 GET /api/memories/auto-extract');
    assert.ok(!calls.some((c) => c.opts.method === 'POST' && c.url === '/api/memories/candidates'),
      '不得 POST /api/memories/candidates 触发提取');
    assert.equal(nodes['ltm-auto-extract'].checked, true, '开关初始状态应来自 GET');
    assert.ok(nodes['ltm-candidates'].innerHTML.includes('松散'), '应渲染 pending 候选');
    assert.ok(nodes['ltm-list'].innerHTML.includes('慢节奏'), '应渲染已确认记忆');

    // 切到长期记忆页签时自动刷新
    const beforeTab = calls.length;
    tabBtn.dispatch('click');
    await flush();
    assert.ok(calls.slice(beforeTab).some((c) => c.url === '/api/memories/candidates'),
      '切页签时应重新 GET 候选');
    assert.ok(calls.slice(beforeTab).some((c) => c.url === '/api/memories/auto-extract'),
      '切页签时应重新 GET 开关');

    // 关闭开关：POST {"enabled": false} 并给出成功提示
    nodes['ltm-auto-extract'].checked = false;
    nodes['ltm-auto-extract'].dispatch('change');
    await flush();
    const postOff = calls.find((c) => c.url === '/api/memories/auto-extract' && c.opts.method === 'POST');
    assert.ok(postOff, '关闭开关应 POST /api/memories/auto-extract');
    assert.deepEqual(JSON.parse(postOff.opts.body), { enabled: false });
    assert.equal(nodes['ltm-auto-extract'].checked, false);
    assert.ok(nodes['ltm-msg'].textContent.includes('已关闭'), '关闭成功应给出提示');

    // 开启开关：POST {"enabled": true}
    nodes['ltm-auto-extract'].checked = true;
    nodes['ltm-auto-extract'].dispatch('change');
    await flush();
    const postOn = [...calls].reverse().find((c) => c.url === '/api/memories/auto-extract' && c.opts.method === 'POST');
    assert.deepEqual(JSON.parse(postOn.opts.body), { enabled: true });
    assert.ok(nodes['ltm-msg'].textContent.includes('已开启'), '开启成功应给出提示');
    assert.ok(nodes['ltm-msg'].textContent.includes('对话后自动整理候选，确认后才会成为长期记忆'),
      '成功提示应明确确认后才成为长期记忆');

    // POST 失败：回滚勾选并给出失败提示
    state.failPost = true;
    nodes['ltm-auto-extract'].checked = false;
    nodes['ltm-auto-extract'].dispatch('change');
    await flush();
    assert.equal(nodes['ltm-auto-extract'].checked, true, 'POST 失败时开关应回滚');
    assert.ok(nodes['ltm-msg'].textContent.includes('自动提取开关设置失败'), '失败应给出提示');
    assert.ok(nodes['ltm-msg'].textContent.includes('保存失败'), '失败提示应包含服务端 detail');

    // POST 成功但服务端返回 enabled:false（如受总开关限制）时，勾选态与提示均按服务端返回值
    state.failPost = false;
    state.forceDisabled = true;
    nodes['ltm-auto-extract'].checked = true;
    nodes['ltm-auto-extract'].dispatch('change');
    await flush();
    assert.equal(nodes['ltm-auto-extract'].checked, false, '服务端返回 false 时勾选态应回写为 false');
    assert.ok(nodes['ltm-msg'].textContent.includes('自动提取未开启'),
      '提示应反映未开启而非误报已开启');
    assert.ok(!nodes['ltm-msg'].textContent.includes('已开启：'), '不得按本地请求值误提示已开启');
  } finally {
    globalThis.document = origDocument;
    globalThis.fetch = stubFetch;
  }
});

test('PR14-FIX-B：GET /api/memories/auto-extract 失败置灰并提示，后续读取成功恢复可用', async () => {
  const stubFetch = globalThis.fetch;
  const origDocument = globalThis.document;
  const nodes = {
    'pane-longterm': fakeEl('pane-longterm'),
    'me-content': fakeEl('me-content', 'div', []),
    'ltm-msg': fakeEl('ltm-msg'),
    'ltm-list': fakeEl('ltm-list'),
    'ltm-candidates': fakeEl('ltm-candidates'),
    'ltm-auto-extract': fakeEl('ltm-auto-extract', 'input'),
    'ltm-btn-refresh': fakeEl('ltm-btn-refresh', 'button'),
  };
  const tabBtn = fakeEl('tab-longterm', 'button');
  globalThis.document = {
    getElementById: (id) => nodes[id] || null,
    querySelector: (sel) => (sel === '.me-tab[data-pane="longterm"]' ? tabBtn : null),
  };

  const state = { getStatus: 500, listDelayMs: 20 };
  globalThis.fetch = async (url, opts = {}) => {
    if (url === '/api/memories/auto-extract' && (!opts.method || opts.method === 'GET')) {
      if (state.getStatus !== 200) {
        return { ok: false, status: state.getStatus, json: async () => ({ detail: '服务端错误' }) };
      }
      return { ok: true, status: 200, json: async () => ({ ok: true, enabled: true }) };
    }
    if (url === '/api/memories' || url === '/api/memories/candidates') {
      if (state.listDelayMs) {
        await new Promise((resolve) => setTimeout(resolve, state.listDelayMs));
      }
      return { ok: true, status: 200, json: async () => ({ items: [] }) };
    }
    throw new Error('unexpected fetch: ' + url);
  };

  try {
    await import('../src/memory-panel.js?fixb=get-fail');
    await flush();
    await new Promise((resolve) => setTimeout(resolve, 30));

    // 初始 GET 500：列表晚于开关返回成功也不应把开关失败提示抹掉
    assert.equal(nodes['ltm-auto-extract'].disabled, true, 'GET 500 后开关 checkbox 应置灰');
    assert.ok(nodes['ltm-msg'].textContent.includes('自动提取开关读取失败'),
      'GET 500 后 ltm-msg 应出现读取失败提示');

    // 重进面板（页签点击）仍失败：保持置灰与提示
    tabBtn.dispatch('click');
    await flush();
    await new Promise((resolve) => setTimeout(resolve, 30));
    assert.equal(nodes['ltm-auto-extract'].disabled, true, '重进面板 GET 仍失败时开关保持置灰');
    assert.ok(nodes['ltm-msg'].textContent.includes('自动提取开关读取失败'), '重进面板失败提示保留');

    // 后续 GET 成功（点刷新触发 loadAll）：恢复可用并清掉失败提示
    state.getStatus = 200;
    nodes['ltm-btn-refresh'].dispatch('click');
    await flush();
    assert.equal(nodes['ltm-auto-extract'].disabled, false, '后续 GET 成功后 checkbox 恢复可用');
    assert.equal(nodes['ltm-auto-extract'].checked, true, '后续 GET 成功后回写服务端开关状态');
    assert.ok(!nodes['ltm-msg'].textContent.includes('自动提取开关读取失败'), '恢复后读取失败提示应清除');

    // 确认/删除等列表刷新不影响正常恢复后的 ltm-msg 行为（refreshAll 成功清空提示）
    assert.equal(nodes['ltm-msg'].textContent, '', '正常恢复后 refreshAll 保持原有清空列表提示逻辑');
  } finally {
    globalThis.document = origDocument;
    globalThis.fetch = stubFetch;
  }
});
