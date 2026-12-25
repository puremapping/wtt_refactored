/**
 * T011 前端反馈纯函数 Node 测试先行（信源反馈与优先级学习）
 * 契约：specs/009-source-feedback/contracts/evidence-feedback-contracts.md K6
 *       data-model.md §6.1（6 个新纯函数）/ §6.2（既有渲染函数可选第二参数）/ §7
 *
 * 说明：使用命名空间导入 + 运行时解析导出（need），保证 `web/src/evidence.js`
 * 尚未导出 sourceKeyFromCitation / sortCitationsByWeight / preferenceLabel /
 * timeBasisLabel / onlineTimeLabel / renderFeedbackControls 时，每个 test() 都真实执行
 * 并因「尚未导出函数」断言失败（干净红灯，而不是 ESM 链接期崩溃导致 0 tests）。
 * 其中「单参/第二参 null 逐字相等」两条为旧兼容守卫，只依赖既有导出。
 */

import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as mod from '../src/evidence.js';

function need(name) {
  const fn = mod[name];
  assert.equal(typeof fn, 'function', '尚未导出函数 ' + name);
  return fn;
}

// K4 SourceCitation fixture（与 web/tests/evidence.test.js 同形）
function makeCitation(overrides = {}) {
  return {
    evidence_id: 1,
    source_name: '四川省文化和旅游厅 A 级景区名录',
    source_kind: 'official',
    source_url: 'https://www.example.com/a?x=1',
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

// K4 DimensionCrossCheck fixture
function makeGroup(overrides = {}) {
  return {
    city: '成都',
    name: '示例景区',
    dimension: 'ticket_free',
    dimension_label: '是否免费',
    status: 'consistent',
    status_label: '来源一致',
    objective: { status: 'consistent', status_label: '来源一致' },
    subjective: { status: 'empty', status_label: '暂无证据' },
    record_count: 2,
    distinct_sources: 2,
    demo_only: false,
    citations: [],
    ...overrides,
  };
}

// 取带某个 data-fb-action 的完整标签（属性顺序无关）
function actionTag(html, action) {
  const re = new RegExp('<[^>]*data-fb-action="' + action + '"[^>]*>');
  const m = html.match(re);
  assert.ok(m, '应存在 data-fb-action="' + action + '" 的标签');
  return m[0];
}

// ---------- sourceKeyFromCitation ----------

test('sourceKeyFromCitation http(s) 去 www. 取小写 hostname 加 domain: 前缀', () => {
  const sourceKeyFromCitation = need('sourceKeyFromCitation');
  assert.equal(
    sourceKeyFromCitation({
      source_url: 'https://www.example.com/a?x=1',
      source_kind: 'web',
      source_name: 'Example',
    }),
    'domain:example.com',
  );
});

test('sourceKeyFromCitation 大写 hostname 小写化且不含端口', () => {
  const sourceKeyFromCitation = need('sourceKeyFromCitation');
  assert.equal(
    sourceKeyFromCitation({
      source_url: 'https://EXAMPLE.com:8443/x',
      source_kind: 'web',
      source_name: 'Example',
    }),
    'domain:example.com',
  );
  assert.equal(
    sourceKeyFromCitation({
      source_url: 'https://WLT.SC.GOV.CN/list',
      source_kind: 'official',
      source_name: '四川省文旅厅',
    }),
    'domain:wlt.sc.gov.cn',
  );
});

test('sourceKeyFromCitation 非 http(s) 回退 kind:<source_kind>:<trim(source_name)>', () => {
  const sourceKeyFromCitation = need('sourceKeyFromCitation');
  assert.equal(
    sourceKeyFromCitation({
      source_url: 'demo://x',
      source_kind: 'official',
      source_name: '四川文旅厅 ',
    }),
    'kind:official:四川文旅厅',
  );
});

test('sourceKeyFromCitation 空 source_url 与非法 URL 走 fallback 键', () => {
  const sourceKeyFromCitation = need('sourceKeyFromCitation');
  assert.equal(
    sourceKeyFromCitation({
      source_url: '',
      source_kind: 'web',
      source_name: 'Example',
    }),
    'kind:web:Example',
  );
  assert.equal(
    sourceKeyFromCitation({
      source_url: 'javascript:alert(1)',
      source_kind: 'web',
      source_name: 'Bad',
    }),
    'kind:web:Bad',
  );
});

// ---------- sortCitationsByWeight ----------

test('sortCitationsByWeight 权重降序且同权重保持原相对顺序（稳定排序）', () => {
  const sortCitationsByWeight = need('sortCitationsByWeight');
  const citations = [
    makeCitation({ evidence_id: 1 }),
    makeCitation({ evidence_id: 2 }),
    makeCitation({ evidence_id: 3 }),
  ];
  const sorted = sortCitationsByWeight(citations, { 1: 1.0, 2: 1.5, 3: 1.5 });
  assert.deepEqual(
    sorted.map((c) => c.evidence_id),
    [2, 3, 1],
    '同权重 2 应排在 3 前（原索引升序），1.0 权重垫底',
  );
  assert.equal(sorted.length, citations.length, '返回新数组长度不变');
});

test('sortCitationsByWeight 纯函数：不改原数组且返回数组 !== 原数组', () => {
  const sortCitationsByWeight = need('sortCitationsByWeight');
  const citations = [
    makeCitation({ evidence_id: 1 }),
    makeCitation({ evidence_id: 2 }),
    makeCitation({ evidence_id: 3 }),
  ];
  const sorted = sortCitationsByWeight(citations, { 1: 1.0, 2: 1.5, 3: 1.5 });
  assert.notEqual(sorted, citations, '必须返回新数组');
  assert.deepEqual(
    citations.map((c) => c.evidence_id),
    [1, 2, 3],
    '原数组顺序不得被修改',
  );
  // 权重缺省按 1.0 处理，不抛异常
  const noWeight = sortCitationsByWeight(citations, {});
  assert.deepEqual(noWeight.map((c) => c.evidence_id), [1, 2, 3]);
});

// ---------- preferenceLabel ----------

test('preferenceLabel 三档精确字符串（提升 / 降低 / 中性空串）', () => {
  const preferenceLabel = need('preferenceLabel');
  assert.equal(preferenceLabel(1.2), '偏好提升（权重 1.20）');
  assert.equal(preferenceLabel(0.8), '偏好降低（权重 0.80）');
  assert.equal(preferenceLabel(1), '');
  assert.equal(preferenceLabel(1.0000000001), '', '|w-1|<1e-9 视为中性');
});

// ---------- timeBasisLabel ----------

test('timeBasisLabel 四档精确映射（published / collected / effective / 未知）', () => {
  const timeBasisLabel = need('timeBasisLabel');
  assert.equal(timeBasisLabel('published'), '发布时间');
  assert.equal(timeBasisLabel('collected'), '采集整理时间');
  assert.equal(timeBasisLabel('effective'), '生效时间');
  assert.equal(timeBasisLabel('x'), '');
});

// ---------- onlineTimeLabel ----------

test('onlineTimeLabel 有 published_date 时返回「发布时间」', () => {
  const onlineTimeLabel = need('onlineTimeLabel');
  assert.equal(
    onlineTimeLabel({ published_date: '2026-01-02', retrieved_at: '2026-12-26T10:00:00' }),
    '发布时间',
  );
});

test('onlineTimeLabel 无 published_date 时只认检索时间，绝不误标「发布时间」', () => {
  const onlineTimeLabel = need('onlineTimeLabel');
  const onlyRetrieved = onlineTimeLabel({ retrieved_at: '2026-12-26T10:00:00' });
  assert.equal(onlyRetrieved, '检索时间');
  assert.notEqual(onlyRetrieved, '发布时间', '仅有 retrieved_at 时不得标成发布时间');
  assert.equal(onlineTimeLabel({}), '');
});

// ---------- renderFeedbackControls ----------

test('renderFeedbackControls 输出 up/down/clear 三动作、选中态与偏好 label', () => {
  const renderFeedbackControls = need('renderFeedbackControls');
  const c = makeCitation({
    source_url: 'https://a.com/x',
    source_name: '<img src=x onerror=1>',
  });
  const item = {
    source_key: 'domain:a.com',
    value: 'up',
    preference_label: '偏好提升（权重 1.10）',
  };
  const html = renderFeedbackControls(c, item);
  assert.equal(typeof html, 'string');
  assert.ok(html.includes('data-fb-action="up"'), '应含 data-fb-action="up"');
  assert.ok(html.includes('data-fb-action="down"'), '应含 data-fb-action="down"');
  assert.ok(html.includes('data-fb-action="clear"'), '应含 data-fb-action="clear"');
  assert.match(html, /data-source-key=["']domain:a\.com["']/, '应带 data-source-key 属性');
  assert.ok(
    actionTag(html, 'up').includes('ev-fb-active'),
    '当前 value=up 时 up 按钮应带 ev-fb-active 选中类',
  );
  assert.ok(
    !actionTag(html, 'down').includes('ev-fb-active'),
    '未选中的 down 按钮不应带 ev-fb-active',
  );
  assert.ok(html.includes('偏好提升（权重 1.10）'), '应含 preference_label 文本');
  assert.ok(!html.includes('<img'), 'source_name 注入文本不得以裸标签出现');
});

test('renderFeedbackControls 对含引号的 source_key 转义，不产生属性注入', () => {
  const renderFeedbackControls = need('renderFeedbackControls');
  const c = makeCitation({
    source_url: 'https://a.com/x',
    source_name: '<img src=x onerror=1>',
  });
  const item = {
    source_key: 'domain:a.com" onmouseover="alert(1)',
    value: 'down',
    preference_label: '偏好降低（权重 0.90）',
  };
  const html = renderFeedbackControls(c, item);
  assert.equal(typeof html, 'string');
  assert.ok(!html.includes('" onmouseover="'), 'source_key 中的裸引号不得逃出属性值');
  assert.ok(!html.includes('<img'), 'source_name 注入文本不得以裸标签出现');
  assert.ok(html.includes('data-fb-action="down"'), '控件仍应正常渲染三动作');
  assert.ok(
    actionTag(html, 'down').includes('ev-fb-active'),
    '当前 value=down 时 down 按钮应带 ev-fb-active 选中类',
  );
});

// ---------- 旧单参兼容性守卫（只依赖既有导出，应 pass） ----------

test('renderCitation 单参 与 第二参 null 输出逐字相等且不含 data-fb-action', () => {
  const renderCitation = need('renderCitation');
  const c = makeCitation();
  const one = renderCitation(c);
  const withNull = renderCitation(c, null);
  assert.equal(typeof one, 'string');
  assert.equal(withNull, one, 'renderCitation(c, null) 必须与 renderCitation(c) 逐字相等');
  assert.ok(!one.includes('data-fb-action'), '单参渲染不得出现反馈控件');
});

test('renderDimensionGroup 单参 与 第二参 null 输出逐字相等且不含 data-fb-action', () => {
  const renderDimensionGroup = need('renderDimensionGroup');
  const g = makeGroup({
    citations: [
      makeCitation({ evidence_id: 1, source_name: '来源甲·官网', source_url: 'https://www.example.com/1' }),
      makeCitation({ evidence_id: 3, source_name: '来源丙·公告', source_url: 'https://gov.cn/3' }),
    ],
  });
  const one = renderDimensionGroup(g);
  const withNull = renderDimensionGroup(g, null);
  assert.equal(typeof one, 'string');
  assert.equal(withNull, one, 'renderDimensionGroup(g, null) 必须与 renderDimensionGroup(g) 逐字相等');
  assert.ok(!one.includes('data-fb-action'), '单参渲染不得出现反馈控件');
});

// ---------- 既有渲染函数传第二参数：追加控件 / 按优先级排序 ----------

test('renderCitation(c, item) 追加反馈控件且保留 evidence_time 与「可信度：」', () => {
  const renderCitation = need('renderCitation');
  const c = makeCitation({ evidence_time: '2026-10-29', credibility: 'high' });
  const item = {
    source_key: 'domain:example.com',
    value: 'up',
    preference_label: '偏好提升（权重 1.20）',
  };
  const html = renderCitation(c, item);
  assert.equal(typeof html, 'string');
  assert.ok(html.includes('data-fb-action'), '传入 feedbackItem 时应渲染反馈控件');
  assert.ok(html.includes('data-fb-action="up"'));
  assert.ok(html.includes('2026-10-29'), '原 evidence_time 仍须保留');
  assert.ok(html.includes('可信度：'), '原「可信度：」标签仍须保留');
  assert.ok(html.includes('可信度：高'), 'credibility 标签按现有格式输出');
  assert.ok(html.includes('偏好提升（权重 1.20）'), '应含偏好 label');
});

test('renderDimensionGroup(g, options) 按 priorityCitations 顺序渲染全部来源并带控件', () => {
  const renderDimensionGroup = need('renderDimensionGroup');
  const c1 = makeCitation({
    evidence_id: 1,
    source_name: '来源甲·官网',
    source_url: 'https://www.example.com/1',
  });
  const c3 = makeCitation({
    evidence_id: 3,
    source_name: '来源丙·公告',
    source_url: 'https://gov.cn/3',
  });
  const g = makeGroup({
    dimension: 'ticket_free',
    citations: [c1, c3],
  });
  // 两种键都放一份（sourceKey|dimension 与全局 sourceKey），确保命中
  const feedbackBySource = {
    'domain:gov.cn|ticket_free': {
      source_key: 'domain:gov.cn',
      value: 'up',
      preference_label: '偏好提升（权重 1.20）',
    },
    'domain:gov.cn': {
      source_key: 'domain:gov.cn',
      value: 'up',
      preference_label: '偏好提升（权重 1.20）',
    },
    'domain:example.com|ticket_free': {
      source_key: 'domain:example.com',
      value: 'down',
      preference_label: '偏好降低（权重 0.80）',
    },
    'domain:example.com': {
      source_key: 'domain:example.com',
      value: 'down',
      preference_label: '偏好降低（权重 0.80）',
    },
  };
  const html = renderDimensionGroup(g, {
    priorityCitations: [c3, c1],
    feedbackBySource,
  });
  assert.equal(typeof html, 'string');
  assert.ok(html.includes(c3.source_name), '来源丙 必须出现（全量不截断）');
  assert.ok(html.includes(c1.source_name), '来源甲 必须出现（全量不截断）');
  assert.ok(
    html.indexOf(c3.source_name) < html.indexOf(c1.source_name),
    'priorityCitations=[c3, c1] 时 c3 必须先于 c1 出现',
  );
  assert.ok(html.includes('data-fb-action'), '传 options 后每条来源应渲染反馈控件');
  assert.ok(html.includes('偏好提升（权重 1.20）'), '应渲染命中的偏好 label');
});

// ---------- T018 时间口径防误标守卫（末尾追加，不改动以上任何已有行） ----------

test('守卫：timeBasisLabel 全矩阵精确映射', () => {
  const timeBasisLabel = need('timeBasisLabel');
  const matrix = [
    ['published', '发布时间'],
    ['collected', '采集整理时间'],
    ['effective', '生效时间'],
    ['bogus', ''],
    ['', ''],
  ];
  for (const [basis, expected] of matrix) {
    assert.equal(
      timeBasisLabel(basis),
      expected,
      'timeBasisLabel(' + JSON.stringify(basis) + ') 必须严格等于 ' + JSON.stringify(expected),
    );
  }
});

test('守卫：onlineTimeLabel 无发布时间绝不标发布时间', () => {
  const onlineTimeLabel = need('onlineTimeLabel');
  const cases = [
    [{ published_date: '2026-01-02', retrieved_at: '2026-12-26T10:00:00' }, '发布时间'],
    [{ retrieved_at: '2026-12-26T10:00:00' }, '检索时间'],
    [{ published_date: '', retrieved_at: '2026-12-26T10:00:00' }, '检索时间'],
    [{ published_date: null, retrieved_at: '2026-12-26T10:00:00' }, '检索时间'],
    [{}, ''],
  ];
  for (const [c, expected] of cases) {
    assert.equal(
      onlineTimeLabel(c),
      expected,
      'onlineTimeLabel(' + JSON.stringify(c) + ') 期望 ' + expected,
    );
  }
  for (const [c] of cases) {
    if (!c.published_date) {
      assert.notEqual(
        onlineTimeLabel(c),
        '发布时间',
        '无 published_date 时不得标成发布时间：' + JSON.stringify(c),
      );
    }
  }
});

test('守卫：renderCitation 对 collected 时间标签不含发布时间', () => {
  const renderCitation = need('renderCitation');
  const c = {
    source_name: '在线资讯',
    source_url: 'https://a.com/x',
    time_basis: 'collected',
    evidence_time: '2026-12-26',
    evidence_type: 'objective',
    credibility: 'medium',
    value_label: '免费',
    summary: '摘要',
    is_demo: false,
  };
  const html = renderCitation(c);
  assert.equal(typeof html, 'string');
  assert.ok(
    html.includes('<span class="ev-time-basis">采集整理时间</span>'),
    'collected 必须渲染 ev-time-basis=采集整理时间',
  );
  assert.ok(!html.includes('>发布时间<'), 'collected 渲染结果不得出现「发布时间」标签');
  assert.ok(!html.includes('ev-time-basis">发布时间'), 'ev-time-basis 不得为发布时间');
});

test('守卫：data/wtt.db 不得存在于仓库 data 目录（与进程 cwd 无关）', async () => {
  const fs = await import('node:fs');
  const { fileURLToPath } = await import('node:url');
  // 本文件在 web/tests/，上两级即仓库根；用 import.meta.url 解析，不依赖 process.cwd()
  const repoRoot = fileURLToPath(new URL('../../', import.meta.url));
  const dbPath = fileURLToPath(new URL('../../data/wtt.db', import.meta.url));
  assert.ok(
    fs.existsSync(fileURLToPath(new URL('../../web/src/evidence.js', import.meta.url))),
    '解析出的仓库根应含 web/src/evidence.js，实际仓库根：' + repoRoot,
  );
  assert.ok(
    /[\\/]data[\\/]wtt\.db$/.test(dbPath) && dbPath.startsWith(repoRoot),
    '守卫路径必须落在仓库根 data/wtt.db，实际：' + dbPath,
  );
  assert.ok(
    !/[\\/]web[\\/]tests[\\/]data[\\/]wtt\.db$/.test(dbPath),
    '守卫路径不得落在 web/tests 下，实际：' + dbPath,
  );
  assert.equal(fs.existsSync(dbPath), false, 'data/wtt.db 不应存在（真实库不入库）：' + dbPath);
});
