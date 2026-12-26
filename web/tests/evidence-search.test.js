/**
 * T009 前端纯函数 Node 测试先行（在线多源搜索）
 * 契约：specs/008-source-search/contracts/evidence-search-contracts.md K6 / data-model.md §2、§5.2、§8
 *
 * 说明：使用命名空间导入 + 运行时解析导出，保证在 `web/src/evidence.js` 尚未导出
 * credibilityLabel / renderOnlineCitation / renderOnlineResults 时，每个 test() 都真实执行
 * 并因「函数未导出」断言失败（干净红灯，而不是 ESM 链接期崩溃导致 0 tests）。
 */

import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as evidenceModule from '../src/evidence.js';

function requireExport(name) {
  const value = evidenceModule[name];
  assert.equal(
    typeof value,
    'function',
    `web/src/evidence.js 尚未导出函数 ${name}（K6 要求 export 供 Node 测试导入）`,
  );
  return value;
}

const credibilityLabel = (...args) => requireExport('credibilityLabel')(...args);
const renderOnlineCitation = (...args) => requireExport('renderOnlineCitation')(...args);
const renderOnlineResults = (...args) => requireExport('renderOnlineResults')(...args);

// OnlineCitation：固定 9 键（data-model §2）
function makeOnlineCitation(overrides = {}) {
  return {
    title: '宽窄巷子景区门票预约指南',
    url: 'https://example.com/kuanzhai?x=1&y=2',
    snippet: '宽窄巷子免费开放，无需购票，建议提前预约。',
    site_name: 'example.com',
    published_date: '2026-01-15',
    retrieved_at: '2026-12-25T14:32:00',
    credibility: 'high',
    credibility_reason: '官方/政府域名',
    rule_matches: [
      {
        dimension: 'ticket_free',
        dimension_label: '是否免费',
        value: 'free',
        value_label: '免费',
      },
      {
        dimension: 'level',
        dimension_label: '景区等级',
        value: '4A',
        value_label: '4A',
      },
    ],
    ...overrides,
  };
}

// SearchResponse：固定 7 键（data-model §5.2）
function makeSearchResponse(overrides = {}) {
  return {
    ok: true,
    query: '宽窄巷子 门票 预约',
    from_cache: false,
    retrieved_at: '2026-12-25T14:32:00',
    expires_at: '2026-12-25T20:32:00',
    citations: [makeOnlineCitation()],
    degraded: null,
    ...overrides,
  };
}

// ---------- credibilityLabel ----------

test('credibilityLabel 三档映射为「高可信 / 中可信 / 低可信」', () => {
  assert.equal(credibilityLabel('high'), '高可信');
  assert.equal(credibilityLabel('medium'), '中可信');
  assert.equal(credibilityLabel('low'), '低可信');
});

test('credibilityLabel 未知等级回退原值（不误报高可信）', () => {
  assert.equal(credibilityLabel('unknown'), 'unknown');
  assert.equal(credibilityLabel('weird_level'), 'weird_level');
});

// ---------- renderOnlineCitation ----------

test('renderOnlineCitation 渲染标题、site_name、摘要、可信度与理由、规则中文标签', () => {
  const html = renderOnlineCitation(makeOnlineCitation(), 1);
  assert.equal(typeof html, 'string');
  assert.ok(html.includes('宽窄巷子景区门票预约指南'), '应含标题');
  assert.ok(html.includes('example.com'), '应含 site_name');
  assert.ok(html.includes('宽窄巷子免费开放，无需购票，建议提前预约。'), '应含 snippet');
  assert.ok(html.includes('高可信'), '应含 credibilityLabel(high) = 高可信');
  assert.ok(html.includes('官方/政府域名'), '应含 credibility_reason');
  assert.ok(/是否免费\s*[：:]\s*免费/.test(html), 'rule_matches 应显示「是否免费：免费」');
  assert.ok(/景区等级\s*[：:]\s*4A/.test(html), 'rule_matches 应显示「景区等级：4A」');
});

test('renderOnlineCitation 展示 retrieved_at 与 published_date', () => {
  const html = renderOnlineCitation(makeOnlineCitation(), 1);
  assert.ok(html.includes('2026-12-25'), '应展示 retrieved_at 日期部分');
  assert.ok(html.includes('14:32'), '应展示 retrieved_at 时间部分');
  assert.ok(html.includes('2026-01-15'), '有 published_date 时应展示');
});

test('renderOnlineCitation 缺失 published_date 时不输出空发布时间字段', () => {
  const html = renderOnlineCitation(makeOnlineCitation({ published_date: '' }), 1);
  assert.ok(!html.includes('发布时间'), 'published_date 为空时不应出现「发布时间」字段');
  assert.ok(!/发布时间\s*[：:]/.test(html), '不得输出空的「发布时间：」');
  assert.ok(html.includes('14:32'), 'retrieved_at 仍须展示');
});

test('renderOnlineCitation 对 title/snippet/site_name/credibility_reason 做 XSS 转义', () => {
  const html = renderOnlineCitation(
    makeOnlineCitation({
      title: '<img src=x onerror=alert(1)>',
      snippet: '<script>alert(1)</script>',
      site_name: '<b>站点</b>',
      credibility_reason: '<svg onload=alert(1)>',
    }),
    1,
  );
  assert.ok(!html.includes('<img'), '不得出现未转义 <img');
  assert.ok(!html.includes('<script'), '不得出现未转义 <script');
  assert.ok(!html.includes('<b>'), '不得出现未转义 <b>');
  assert.ok(!html.includes('<svg'), '不得出现未转义 <svg');
  assert.ok(html.includes('&lt;img'), '标题应以转义文本出现');
  assert.ok(html.includes('&lt;script&gt;'), '摘要应以转义文本出现');
});

test('renderOnlineCitation 拦截 javascript:/data:/demo:// 链接，不生成 <a href>', () => {
  for (const bad of [
    'javascript:alert(1)',
    'JaVaScRiPt:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'demo://sample/1',
  ]) {
    const html = renderOnlineCitation(makeOnlineCitation({ url: bad }), 1);
    assert.ok(!/<a\s/i.test(html), `危险 URL 不得生成 <a>：${bad}`);
    assert.ok(!/href\s*=/i.test(html), `危险 URL 不得生成 href：${bad}`);
  }
});

test('renderOnlineCitation 安全 http(s) 链接带 rel="noopener noreferrer" 且 href 转义', () => {
  const html = renderOnlineCitation(
    makeOnlineCitation({ url: 'https://example.com/a?x=1&y=2' }),
    1,
  );
  assert.ok(html.includes('<a '), '安全 https URL 应生成链接');
  assert.ok(
    html.includes('href="https://example.com/a?x=1&amp;y=2"'),
    'href 中的 & 必须转义为 &amp;',
  );
  assert.ok(html.includes('rel="noopener noreferrer"'), '外链必须带 rel="noopener noreferrer"');
  assert.ok(html.includes('target="_blank"'), '外链必须新窗口打开');
});

test('renderOnlineCitation 渲染多条 rule_matches（是否免费 + 景区等级）', () => {
  const html = renderOnlineCitation(
    makeOnlineCitation({
      rule_matches: [
        {
          dimension: 'ticket_free',
          dimension_label: '是否免费',
          value: 'paid',
          value_label: '收费',
        },
        {
          dimension: 'level',
          dimension_label: '景区等级',
          value: '5A',
          value_label: '5A',
        },
      ],
    }),
    2,
  );
  assert.ok(/是否免费\s*[：:]\s*收费/.test(html));
  assert.ok(/景区等级\s*[：:]\s*5A/.test(html));
});

// ---------- renderOnlineResults ----------

test('renderOnlineResults from_cache=true 显示「缓存结果」与检索时间', () => {
  const html = renderOnlineResults(
    makeSearchResponse({ from_cache: true, retrieved_at: '2026-12-25T14:32:00' }),
  );
  assert.ok(html.includes('缓存结果'), 'from_cache=true 必须显示「缓存结果」');
  assert.ok(html.includes('14:32'), '应显示检索时间（HH:MM）');
});

test('renderOnlineResults from_cache=false 不显示缓存标注', () => {
  const html = renderOnlineResults(makeSearchResponse({ from_cache: false }));
  assert.ok(!html.includes('缓存结果'), 'from_cache=false 不应出现「缓存结果」');
});

test('renderOnlineResults ok=false 显示 degraded.message 降级文案', () => {
  const html = renderOnlineResults(
    makeSearchResponse({
      ok: false,
      from_cache: false,
      retrieved_at: null,
      expires_at: null,
      citations: [],
      degraded: { code: 'not_configured', message: '未配置在线搜索服务' },
    }),
  );
  assert.ok(html.includes('未配置在线搜索服务'), 'ok=false 必须显示 degraded.message');
});

test('renderOnlineResults 空 citations 显示「本次未搜到相关公开来源」', () => {
  const html = renderOnlineResults(makeSearchResponse({ ok: true, citations: [] }));
  assert.ok(html.includes('本次未搜到相关公开来源'), '空结果必须显示指定空态文案');
  assert.ok(!/<a\s/i.test(html), '空结果不得生成链接');
});

test('renderOnlineResults 正常结果渲染全部 citations 不截断', () => {
  const titles = ['来源甲·文旅厅', '来源乙·票务平台', '来源丙·景区公告', '来源丁·媒体', '来源戊·社区', '来源己·补充'];
  const citations = titles.map((title, i) =>
    makeOnlineCitation({
      title,
      url: `https://example.com/source/${i + 1}`,
      site_name: `site${i + 1}.example.com`,
    }),
  );
  const html = renderOnlineResults(makeSearchResponse({ citations }));
  assert.equal(typeof html, 'string');
  for (const title of titles) {
    assert.ok(html.includes(title), `不得截断 citations，缺少：${title}`);
  }
  assert.ok(html.includes('本次未搜到相关公开来源') === false, '有结果时不应显示空态文案');
});

// ---------- onlineImportErrorMessage（B1：401 明确提示） ----------

const onlineImportErrorMessage = (...args) => requireExport('onlineImportErrorMessage')(...args);

test('onlineImportErrorMessage 401 时返回「保存证据需先登录」', () => {
  assert.equal(
    onlineImportErrorMessage(401, { detail: '请先登录' }),
    '保存证据需先登录',
  );
  assert.equal(onlineImportErrorMessage(401, null), '保存证据需先登录');
});

test('onlineImportErrorMessage 非 401 时沿用 detail 或 HTTP 状态兜底', () => {
  assert.equal(
    onlineImportErrorMessage(400, { detail: [{ field: 'city', message: '城市必填' }] }),
    'city：城市必填',
  );
  assert.equal(onlineImportErrorMessage(429, { detail: '请求太频繁，请稍后再试' }), '请求太频繁，请稍后再试');
  assert.equal(onlineImportErrorMessage(500, null), 'HTTP 500');
});

// ---------- extractChatSearchQuery（T016 / K8.4 前端事件联动） ----------

const extractChatSearchQuery = (...args) => requireExport('extractChatSearchQuery')(...args);

test('extractChatSearchQuery 含 web_search tool_call 时返回其 args.query', () => {
  const detail = {
    tool_calls: [{ name: 'web_search', args: { query: '宽窄巷子 预约' } }],
  };
  assert.equal(extractChatSearchQuery(detail), '宽窄巷子 预约');
});

test('extractChatSearchQuery 无 tool_calls 时返回空字符串', () => {
  assert.equal(extractChatSearchQuery({}), '');
  assert.equal(extractChatSearchQuery({ tool_calls: [] }), '');
});

test('extractChatSearchQuery 只有 generate_itinerary 等非 web_search 工具时返回空字符串', () => {
  const detail = {
    tool_calls: [
      { name: 'generate_itinerary', args: { city: '成都', days: 3 } },
      { name: 'get_weather', args: { city: '成都' } },
    ],
  };
  assert.equal(extractChatSearchQuery(detail), '');
});

test('extractChatSearchQuery query 为空/空白/非字符串时返回空字符串', () => {
  for (const bad of ['', '   ', '\t\n', null, undefined, 123, { q: '宽窄巷子' }, ['宽窄巷子']]) {
    const detail = { tool_calls: [{ name: 'web_search', args: { query: bad } }] };
    assert.equal(extractChatSearchQuery(detail), '', `非法 query 必须回退空串：${JSON.stringify(bad)}`);
  }
  assert.equal(extractChatSearchQuery({ tool_calls: [{ name: 'web_search', args: {} }] }), '');
  assert.equal(extractChatSearchQuery({ tool_calls: [{ name: 'web_search' }] }), '');
});

test('extractChatSearchQuery 多个 web_search 时取第一个非空 query', () => {
  const firstEmpty = {
    tool_calls: [
      { name: 'web_search', args: { query: '' } },
      { name: 'web_search', args: { query: '宽窄巷子 预约' } },
      { name: 'web_search', args: { query: '成都 门票' } },
    ],
  };
  assert.equal(extractChatSearchQuery(firstEmpty), '宽窄巷子 预约');

  const bothValid = {
    tool_calls: [
      { name: 'web_search', args: { query: '成都 门票' } },
      { name: 'web_search', args: { query: '宽窄巷子 预约' } },
    ],
  };
  assert.equal(extractChatSearchQuery(bothValid), '成都 门票');
});
