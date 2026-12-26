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
