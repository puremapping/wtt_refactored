import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  escapeHtml,
  safeUrl,
  statusLabel,
  statusBadgeClass,
  renderCitation,
  renderDimensionGroup,
} from '../src/evidence.js';

// K4 SourceCitation：固定 13 键
function makeCitation(overrides = {}) {
  return {
    evidence_id: 1,
    source_name: '四川省文化和旅游厅 A 级景区名录',
    source_kind: 'official',
    source_url: 'https://example.com/a?x=1&y=2',
    source_ref: '官方名录 2026 版第 12 条',
    evidence_time: '2026-10-29',
    time_basis: 'published',
    evidence_type: 'objective',
    value: '4A',
    value_label: '4A 级',
    summary: '官方名录公布等级为 4A',
    credibility: 'high',
    is_demo: false,
    ...overrides,
  };
}

function makeBlock(status, statusLabelText, overrides = {}) {
  const nonEmpty = status !== 'empty';
  return {
    status,
    status_label: statusLabelText,
    distinct_values: nonEmpty ? ['4A'] : [],
    record_count: nonEmpty ? 2 : 0,
    distinct_sources: nonEmpty ? 2 : 0,
    ...overrides,
  };
}

// K4 DimensionCrossCheck
function makeGroup(overrides = {}) {
  return {
    city: '成都',
    name: '示例景区',
    dimension: 'level',
    dimension_label: '景区等级',
    status: 'consistent',
    status_label: '来源一致',
    objective: makeBlock('consistent', '来源一致'),
    subjective: makeBlock('empty', '暂无证据'),
    record_count: 1,
    distinct_sources: 1,
    demo_only: false,
    citations: [makeCitation()],
    ...overrides,
  };
}

test('escapeHtml 转义 &<>"\' 五个字符且不重复转义', () => {
  const escaped = escapeHtml('&<>"\'');
  assert.equal(typeof escaped, 'string');
  assert.ok(!escaped.includes('<') && !escaped.includes('>'));
  assert.ok(!escaped.includes('"') && !escaped.includes("'"));
  assert.ok(escaped.includes('&amp;'));
  assert.ok(escaped.includes('&lt;') && escaped.includes('&gt;'));
  assert.equal(escapeHtml('&lt;'), '&amp;lt;', '必须先转义 &，避免实体被二次解释');
});

test('escapeHtml 处理非字符串输入不抛异常并返回字符串', () => {
  assert.equal(escapeHtml(null), '');
  assert.equal(escapeHtml(undefined), '');
  assert.equal(typeof escapeHtml(123), 'string');
  assert.ok(escapeHtml(123).includes('123'));
  assert.equal(typeof escapeHtml({}), 'string');
});

test('safeUrl 放行 http/https 且拒绝危险协议、大小写绕过与空白控制字符', () => {
  assert.equal(safeUrl('https://example.com/a?x=1'), 'https://example.com/a?x=1');
  assert.equal(safeUrl('http://gov.cn/'), 'http://gov.cn/');
  for (const bad of [
    'javascript:alert(1)',
    'JavaScript:alert(1)',
    'JaVaScRiPt:alert(1)',
    '  JaVaScRiPt:alert(1)  ',
    'data:text/html,x',
    'file:///c/x',
    'demo://abc/1',
    'https://a b.com',
    'https://example.com/a\tb',
    'https://example.com/\u0000x',
    'https://example.com/\npath',
    '',
    '   ',
    null,
    undefined,
    123,
  ]) {
    assert.equal(safeUrl(bad), '', `应拦截非法 URL: ${String(bad)}`);
    assert.equal(safeUrl(bad, true), '', `isDemo=true 也不应放行非 http(s): ${String(bad)}`);
  }
});

test('statusLabel 精确映射 5 种状态中文标签', () => {
  assert.equal(statusLabel('consistent'), '来源一致');
  assert.equal(statusLabel('conflicting'), '客观事实冲突');
  assert.equal(statusLabel('divergent_opinion'), '主观观点分歧');
  assert.equal(statusLabel('single_source'), '单一来源');
  assert.equal(statusLabel('empty'), '暂无证据');
});

test('statusBadgeClass 为 5 种状态返回互不相同的 ev- 前缀非空字符串', () => {
  const statuses = ['consistent', 'conflicting', 'divergent_opinion', 'single_source', 'empty'];
  const classes = statuses.map((s) => statusBadgeClass(s));
  for (const cls of classes) {
    assert.equal(typeof cls, 'string');
    assert.ok(cls.length > 0 && cls.startsWith('ev-'), `CSS class 需以 ev- 开头: ${cls}`);
  }
  assert.equal(new Set(classes).size, statuses.length, '5 个状态 class 不得重复');
});

test('renderCitation 普通安全来源渲染核心字段与 noopener noreferrer 链接', () => {
  const html = renderCitation(makeCitation());
  assert.equal(typeof html, 'string');
  assert.ok(html.includes('四川省文化和旅游厅 A 级景区名录'));
  assert.ok(html.includes('2026-10-29'));
  assert.ok(html.includes('发布时间'), '应包含 time_basis 中文标签');
  assert.ok(html.includes('客观事实'), '应包含 evidence_type 中文标签');
  assert.ok(html.includes('4A 级') || html.includes('官方名录公布等级为 4A'));
  assert.ok(html.includes('高'), '应包含 credibility 中文标签');
  assert.ok(html.includes('<a href="'), '安全 https URL 应生成链接');
  assert.ok(html.includes('href="https://example.com/a?x=1&amp;y=2"'), 'href 中的 & 必须转义');
  assert.ok(html.includes('rel="noopener noreferrer"'), '新窗口链接必须带 noopener noreferrer');
});

test('renderCitation 对 source_name/summary/source_ref 等文本做 XSS 转义', () => {
  const html = renderCitation(makeCitation({
    source_name: '<img src=x onerror=alert(1)>',
    summary: '<script>alert(1)</script>',
    value_label: '<b>加粗值</b>',
    source_ref: '<svg onload=alert(1)>',
  }));
  assert.ok(!html.includes('<img'), '不得输出未转义的 <img');
  assert.ok(!html.includes('<script'), '不得输出未转义的 <script');
  assert.ok(!html.includes('<svg'), '不得输出未转义的 <svg');
  assert.ok(html.includes('&lt;img'), 'source_name 应以转义文本出现');
  assert.ok(html.includes('&lt;script&gt;'), 'summary 应以转义文本出现');
  assert.ok(html.includes('&lt;b&gt;'), 'value_label 也应转义');
});

test('renderCitation 拦截 javascript: 链接与 demo:// 链接并回落出处文本', () => {
  const jsHtml = renderCitation(makeCitation({
    source_url: 'JaVaScRiPt:alert(1)',
    source_ref: '官方文件文号：川文旅〔2026〕1 号',
  }));
  assert.ok(!/href\s*=\s*["']\s*javascript:/i.test(jsHtml), '不得生成 javascript: href');
  assert.ok(!jsHtml.includes('<a '), '危险 URL 不应渲染可点击 <a>');
  assert.ok(jsHtml.includes('官方文件文号：川文旅〔2026〕1 号'), '无安全链接时展示 source_ref');

  const demoHtml = renderCitation(makeCitation({
    source_kind: 'demo',
    is_demo: true,
    source_url: 'demo://abc/1',
    source_ref: 'demo-samples 样本 1',
  }));
  assert.ok(!demoHtml.includes('href="demo://'), 'demo:// 不得生成 href');
  assert.ok(!demoHtml.includes('<a '), 'demo:// 不应渲染可点击 <a>');
});

test('renderCitation 演示标识：is_demo=true 含「演示」，普通来源不带演示徽章', () => {
  const demoHtml = renderCitation(makeCitation({
    source_kind: 'demo',
    is_demo: true,
    source_url: 'https://example.com/demo',
    source_name: '样本来源甲',
    summary: '样本摘要甲',
  }));
  assert.ok(demoHtml.includes('演示'), 'is_demo=true 必须含「演示」文字');

  const normalHtml = renderCitation(makeCitation({ is_demo: false }));
  assert.ok(!normalHtml.includes('演示'), 'is_demo=false 的普通来源不应出现演示徽章文字');
  assert.ok(!normalHtml.includes('ev-demo-badge'), 'is_demo=false 不应输出演示徽章节点');
});

test('renderDimensionGroup 冲突状态保留全部 3 个来源且不截断、转义注入文本', () => {
  const citations = [
    makeCitation({ evidence_id: 1, source_name: '来源甲·文旅厅', value: 'free', value_label: '免费', summary: '结论为免费' }),
    makeCitation({ evidence_id: 2, source_name: '来源乙·票务平台', value: 'paid', value_label: '收费', summary: '结论含注入 <b>x</b>' }),
    makeCitation({ evidence_id: 3, source_name: '来源丙·景区公告', value: 'paid', value_label: '收费', summary: '第三方公告收费' }),
  ];
  const group = makeGroup({
    dimension: 'ticket_free',
    dimension_label: '是否免费',
    status: 'conflicting',
    status_label: '客观事实冲突',
    objective: makeBlock('conflicting', '客观事实冲突', {
      distinct_values: ['free', 'paid'],
      record_count: 3,
      distinct_sources: 3,
    }),
    record_count: 3,
    distinct_sources: 3,
    citations,
  });
  const html = renderDimensionGroup(group);
  assert.ok(html.includes('是否免费') && html.includes('客观事实冲突'));
  for (const name of ['来源甲·文旅厅', '来源乙·票务平台', '来源丙·景区公告']) {
    assert.ok(html.includes(name), `冲突来源不得被截断，缺少：${name}`);
  }
  assert.ok(!html.includes('<b>x</b>'), 'citations 内 summary 的 HTML 标签必须转义');
  assert.ok(html.includes('&lt;b&gt;x&lt;/b&gt;'));
});

test('renderDimensionGroup 主客观双标签同时展示客观一致与主观观点分歧', () => {
  const group = makeGroup({
    status: 'consistent',
    status_label: '来源一致',
    objective: makeBlock('consistent', '来源一致'),
    subjective: makeBlock('divergent_opinion', '主观观点分歧', {
      distinct_values: ['positive', 'negative'],
      record_count: 4,
      distinct_sources: 3,
    }),
  });
  const html = renderDimensionGroup(group);
  assert.ok(html.includes('客观口径'), '应含「客观口径」字样');
  assert.ok(html.includes('主观口径'), '应含「主观口径」字样');
  assert.ok(html.includes('来源一致'));
  assert.ok(html.includes('主观观点分歧'), '主状态取客观时主观分歧仍须可见');
});

test('renderDimensionGroup demo_only=true 时输出含「演示」提示', () => {
  const demoCitation = makeCitation({
    source_kind: 'demo',
    is_demo: true,
    source_url: 'demo://sample/1',
  });
  const group = makeGroup({
    demo_only: true,
    record_count: 1,
    citations: [demoCitation],
  });
  const html = renderDimensionGroup(group);
  assert.ok(html.includes('演示'), 'demo_only=true 应展示演示数据提示');
});

test('renderDimensionGroup empty 状态输出明确空态且不生成链接', () => {
  const group = makeGroup({
    status: 'empty',
    status_label: '暂无证据',
    objective: makeBlock('empty', '暂无证据'),
    subjective: makeBlock('empty', '暂无证据'),
    record_count: 0,
    distinct_sources: 0,
    demo_only: false,
    citations: [],
  });
  const html = renderDimensionGroup(group);
  assert.ok(html.includes('暂无证据') || html.includes('暂无来源记录'), '空组须给出明确空态文案');
  assert.ok(!html.includes('<a href'), '空态不得输出链接');
});

test('renderCitation time_basis=effective 显示「生效时间」', () => {
  const html = renderCitation(makeCitation({ time_basis: 'effective' }));
  assert.ok(html.includes('生效时间'), 'effective 应对应中文标签「生效时间」');
});

test('renderCitation time_basis=collected 显示「采集整理时间」', () => {
  const html = renderCitation(makeCitation({ time_basis: 'collected' }));
  assert.ok(html.includes('采集整理时间'), 'collected 应对应中文标签「采集整理时间」');
});
