// 014 US3 验收测试（P11-A · T018）：证据出处、平台聚合与视频外链呈现
// 覆盖 specs/014-frontend-presentation/spec.md US3 证据/外链验收场景；
// 断言引用 specs/014-frontend-presentation/data-model.md：
//   - 证据与视频外链呈现对象.citations（来源名/时间/出处/客观主观/可信度/演示标识/交叉验证状态，冲突双方并列不隐藏）
//   - 证据与视频外链呈现对象.platform_aggregate（主观口碑与官方数据并列，不冒充官方）
//   - 证据与视频外链呈现对象.video_links（仅 http(s) 外链 + 主观体验标注 + 新窗口，不抓取不嵌入）
//   - browse / place-images 图片失败降级纯文字
//
// 预期实现接缝（供 T019/T020 对齐；测试先行，当前应 FAIL）：
//   web/src/evidence.js
//     renderCitation(citation, feedbackItem?) —— 兼容 014 字段 source_time / subjectivity，
//       渲染演示标识与交叉验证状态（含 divergent「主观观点分歧」）
//     renderDimensionGroup(group, options?) —— conflicting/divergent 时冲突双方并列展示提示
//     renderPlatformAggregate(aggregate, officialData?) —— 平台聚合评分与官方数据并列，标注非官方
//   web/src/place-images.js
//     renderVideoLinks(videoLinks) -> string —— 仅合法 http(s) 外链、主观体验标注、新窗口打开
//     mountPlaceImage(host, ...) —— 图片获取失败降级为纯文字说明
//   web/src/browse.js
//     coverHTML(post) / galleryHTML(images) —— 图片加载失败 onerror 降级纯文字
//
// 纯离线：无真实网络、无模型、无主库；夹具来自 ./helpers-014.js。
// 机构授权弹层（agency_* / trust_decision / personal_data_opt_in / consent_expires_at）
// 归 I2/P11-B 串行包，不在本测试范围内。

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import * as evidence from '../src/evidence.js';
import * as placeImages from '../src/place-images.js';
import {
  createFakeDom,
  installOfflineFetch,
  makeCitation,
  makeEvidencePresentation,
  makeVideoLink,
  validateEvidencePresentation,
} from './helpers-014.js';

const here = fileURLToPath(new URL('.', import.meta.url));
const readSrc = (name) => fs.readFileSync(`${here}../src/${name}`, 'utf8');

// ---------------------------------------------------------------------------
// 0. helpers 夹具（证据与视频外链呈现对象）合法 / 非法边界
// ---------------------------------------------------------------------------

test('证据呈现对象夹具：合法样例通过校验，非法样例被拒', () => {
  const fixture = makeEvidencePresentation();
  const r = validateEvidencePresentation(fixture);
  assert.ok(r.valid, `合法夹具应通过: ${r.errors.join('; ')}`);

  const badAggregate = validateEvidencePresentation(makeEvidencePresentation({
    platform_aggregate: { score: 4.6, scale: 5, basis: '公开评分聚合', subjectivity: 'subjective', official: true },
  }));
  assert.equal(badAggregate.valid, false);
  assert.ok(badAggregate.errors.some((e) => e.includes('官方结论')), '冒充官方必须被拒');

  const badVideo = validateEvidencePresentation(makeEvidencePresentation({
    video_links: [makeVideoLink({ url: 'javascript:alert(1)' })],
  }));
  assert.equal(badVideo.valid, false);
  assert.ok(badVideo.errors.some((e) => e.includes('http(s)')), '非法协议视频外链必须被拒');
});

// ---------------------------------------------------------------------------
// 1. citations：来源名 / 时间 / 出处 / 客观主观 / 可信度 / 演示标识 / 交叉验证状态
// ---------------------------------------------------------------------------

test('renderCitation 展示 014 字段：来源名、时间、出处、客观/主观、可信度、演示标识与交叉验证状态', () => {
  const html = evidence.renderCitation(makeCitation({
    source_name: '成都市文旅局公开名录<script>alert(1)</script>',
    source_time: '2026-10-29',
    source_ref: '公开名录 2026 版第 12 条',
    source_url: 'https://example.com/attractions/12',
    subjectivity: 'objective',
    credibility: 'high',
    is_demo: false,
    cross_validation_status: 'consistent',
  }));
  assert.ok(html.includes('成都市文旅局公开名录'), '来源名应展示');
  assert.ok(!html.includes('<script>'), '脚本必须被转义');
  assert.ok(html.includes('&lt;script&gt;'), '注入文本应转义呈现');
  assert.ok(html.includes('2026-10-29'), '时间应展示');
  assert.ok(html.includes('公开名录 2026 版第 12 条'), '出处说明应展示');
  assert.ok(html.includes('https://example.com/attractions/12'), '出处链接应保留');
  assert.ok(html.includes('客观'), '客观口径应标注');
  assert.ok(html.includes('可信度'), '可信度应标注');
  assert.ok(html.includes('高'), '可信度等级应展示');
  assert.ok(html.includes('来源一致'), '交叉验证状态应展示');
  assert.ok(!html.includes('演示'), '非演示来源不得出现演示标识');
});

test('renderCitation 演示标识与 divergent 交叉验证状态标注', () => {
  const html = evidence.renderCitation(makeCitation({
    source_name: '游客口碑聚合（演示）',
    subjectivity: 'subjective',
    is_demo: true,
    cross_validation_status: 'divergent',
  }));
  assert.ok(html.includes('演示'), '演示标识必须展示');
  assert.ok(html.includes('主观'), '主观口径应标注');
  assert.ok(html.includes('主观观点分歧'), 'divergent 应标注为「主观观点分歧」');
});

test('renderDimensionGroup 冲突双方并列展示，均不隐藏', () => {
  const html = evidence.renderDimensionGroup({
    city: '成都',
    name: '宽窄巷子',
    dimension: 'ticket_policy',
    dimension_label: '门票政策',
    status: 'conflicting',
    citations: [
      makeCitation({ source_name: '来源甲：官方公告', cross_validation_status: 'conflicting' }),
      makeCitation({ source_name: '来源乙：媒体报道', cross_validation_status: 'conflicting' }),
    ],
  });
  assert.ok(html.includes('来源甲：官方公告'), '冲突来源甲必须并列展示');
  assert.ok(html.includes('来源乙：媒体报道'), '冲突来源乙必须并列展示');
  assert.ok(html.includes('客观事实冲突'), '组级冲突状态应标注');
  assert.ok(html.includes('并列'), '冲突并列提示应向用户说明双方均展示');

  const divergent = evidence.renderDimensionGroup({
    city: '成都',
    name: '宽窄巷子',
    dimension: 'atmosphere',
    dimension_label: '氛围评价',
    status: 'divergent',
    citations: [
      makeCitation({ source_name: '观点A', cross_validation_status: 'divergent' }),
      makeCitation({ source_name: '观点B', cross_validation_status: 'divergent' }),
    ],
  });
  assert.ok(divergent.includes('观点A') && divergent.includes('观点B'), '分歧双方并列');
  assert.ok(divergent.includes('主观观点分歧'), 'divergent 状态标注');
});

// ---------------------------------------------------------------------------
// 2. platform_aggregate：与官方数据并列，不冒充官方
// ---------------------------------------------------------------------------

test('renderPlatformAggregate 平台聚合评分标注主观口碑与非官方，并与官方数据并列', () => {
  const pa = makeEvidencePresentation().platform_aggregate;
  const html = evidence.renderPlatformAggregate(pa, { label: '官方核定开放时间', value: '08:00-18:00' });
  assert.ok(html.includes('平台聚合'), '平台聚合应单独标注');
  assert.ok(html.includes('主观口碑'), '必须标注为主观口碑');
  assert.ok(html.includes('非官方') || html.includes('不作为官方结论'), '不得混成官方结论');
  assert.ok(html.includes('4.6'), '评分应展示');
  assert.ok(html.includes('官方数据'), '官方数据应并列展示');
  assert.ok(html.includes('08:00-18:00'), '官方数值应展示');
  // 官方区块与平台区块应为并列的独立节点，不把聚合分放进官方区块
  assert.ok(html.indexOf('官方数据') < html.indexOf('4.6'), '并列结构先官方后聚合或相反，但不得混合');
});

test('renderPlatformAggregate 无官方数据时仍如实标注聚合为主观口碑且非官方', () => {
  const html = evidence.renderPlatformAggregate(makeEvidencePresentation().platform_aggregate, null);
  assert.ok(html.includes('主观口碑'));
  assert.ok(html.includes('非官方') || html.includes('不作为官方结论'));
  assert.ok(!html.includes('官方核定'), '无官方数据不得编造');
  assert.equal(evidence.renderPlatformAggregate(null, null), '');
});

// ---------------------------------------------------------------------------
// 3. video_links：仅 http(s) 外链 + 主观体验标注 + 新窗口，不抓取不嵌入
// ---------------------------------------------------------------------------

test('renderVideoLinks 合法外链带主观体验标注与「新窗口打开」，不嵌入不抓取', () => {
  const html = placeImages.renderVideoLinks([makeVideoLink({
    url: 'https://video.example.com/watch/123',
    platform: 'example_video',
    material_type: 'subjective_experience',
  })]);
  assert.ok(html.includes('https://video.example.com/watch/123'), '外链地址应保留');
  assert.ok(html.includes('target="_blank"'), '必须新窗口打开');
  assert.ok(html.includes('noopener'), '外链必须带 noopener');
  assert.ok(html.includes('新窗口打开'), '入口文案应说明新窗口打开');
  assert.ok(html.includes('example_video'), '平台应标注');
  assert.ok(html.includes('主观'), '主观体验类素材必须标注');
  assert.ok(!/<iframe|<embed|<video/i.test(html), '不得嵌入播放');
  assert.ok(!html.includes('fetch(') && !html.includes('XMLHttpRequest'), '不得抓取');
});

test('renderVideoLinks 仅放行 http(s)，非法协议与空链接被拒绝且不渲染', () => {
  const html = placeImages.renderVideoLinks([
    makeVideoLink({ url: 'javascript:alert(1)' }),
    makeVideoLink({ url: 'data:text/html,<script>' }),
    makeVideoLink({ url: '   ' }),
    null,
  ]);
  assert.equal(html, '', '全部非法时不得渲染任何外链');

  const mixed = placeImages.renderVideoLinks([
    makeVideoLink({ url: 'javascript:alert(1)' }),
    makeVideoLink(),
  ]);
  assert.ok(mixed.includes('https://video.example.com/watch/123'), '合法链接仍应渲染');
  assert.ok(!mixed.includes('javascript:'), '非法协议必须被过滤');
});

test('renderVideoLinks 文本转义防注入', () => {
  const html = placeImages.renderVideoLinks([makeVideoLink({
    platform: 'evil"><script>alert(1)</script>',
    url: 'https://video.example.com/watch/123',
  })]);
  assert.ok(!html.includes('<script>'), '平台名不得注入脚本');
  assert.ok(!html.includes('"><script'), '平台名不得逃逸属性');
});

// ---------------------------------------------------------------------------
// 4. place-images：图片获取失败降级纯文字
// ---------------------------------------------------------------------------

test('mountPlaceImage 图片获取失败时降级为纯文字说明（含标题/作者，无 img）', async () => {
  const doc = createFakeDom();
  const oldDoc = globalThis.document;
  const oldLocation = globalThis.location;
  globalThis.document = doc;
  globalThis.location = { origin: 'https://travel.example' };
  const stub = installOfflineFetch();
  try {
    const item = {
      title: '湖景作品', author: '摄影者', alt: '湖景', changes: '裁剪', placeId: 'p1',
      revision: 'a', assetId: '9', provider: 'fixture', policyVersion: '1', city: '甲市', name: '甲',
      license: 'CC BY 4.0', licenseUrl: 'https://creativecommons.org/licenses/by/4.0/',
      domain: 'travel.example', url: '/assets/places/z.webp', sourcePage: '/assets/credits/z.txt',
      fetchedAt: 0, expiresAt: 48 * 3600000, rightsUntil: 30 * 3600000,
    };
    const host = doc.createElement('div');
    await placeImages.mountPlaceImage(host, '甲市', '甲', new AbortController().signal, [item], { now: () => 1 });
    assert.ok(host.children.length >= 1, '失败时必须降级为纯文字而非静默空白');
    const fig = host.children[0];
    const text = (fig.textContent || '') + host.querySelectorAll('figcaption').map((n) => n.textContent || '').join('');
    assert.ok(text.includes('湖景作品'), '降级文字应保留作品标题');
    assert.ok(text.includes('摄影者'), '降级文字应保留作者署名');
    assert.ok(!host.querySelector('img'), '降级呈现不得残留 img 元素');
    assert.ok(!host.querySelector('figure.g4-photo:not(.g4-photo-fallback) figure, img'), '不得有图片节点');
  } finally {
    stub.restore();
    globalThis.document = oldDoc;
    globalThis.location = oldLocation;
  }
});

// ---------------------------------------------------------------------------
// 5. browse.js：封面与详情图失败降级纯文字（离线源码级断言，browse.js 含浏览器副作用）
// ---------------------------------------------------------------------------

test('browse.js 图片失败降级纯文字且保留既有转义（离线源码断言）', () => {
  const src = readSrc('browse.js');
  assert.ok(src.includes('coverHTML'), '封面渲染应抽为可复用函数');
  assert.ok(src.includes('galleryHTML'), '详情图渲染应抽为可复用函数');
  assert.ok(src.includes('图片暂时无法显示'), '图片失败必须降级为纯文字提示');
  assert.ok(/onerror/.test(src), '图片失败应通过 onerror 触发降级');
  // 既有防注入断言不得删除：esc 与引号转义（BUG-8）必须保留
  assert.ok(src.includes("replace(/\"/g, '&quot;')"), 'esc 的引号转义不得删除');
  assert.ok(/src="\$\{esc\(/.test(src), '图片地址必须经 esc 转义');
  // 降级后不残留裂图：onerror 移除 img 元素
  assert.ok(/onerror=[^>]*(remove|innerHTML\s*=)/.test(src), '降级应清掉失败图片节点');
});

// ---------------------------------------------------------------------------
// 6. 机构首次知情授权弹层（P11-B · US3 剩余）
//    断言引用 specs/014-frontend-presentation/data-model.md「机构授权呈现对象」
//    与 contracts/frontend-presentation-contracts.md §5。
// ---------------------------------------------------------------------------

const { ISO_FUTURE, ISO_PAST, PERSONAL_DATA_WHITELIST, makeAgencyAuthPresentation } = await import('./helpers-014.js');

// 极简离线 DOM（支持 append/replaceChildren/remove/onclick/textContent；纯内存零网络）
class ConsentNode {
  constructor(tag, doc) {
    this.tagName = String(tag).toUpperCase();
    this.doc = doc;
    this.attributes = new Map();
    this.children = [];
    this.parentNode = null;
    this.dataset = {};
    this.style = {};
    this.classList = {
      add: (...names) => this.setAttribute('class', [...new Set([...this.classNames(), ...names])].join(' ')),
      remove: (...names) => this.setAttribute('class', this.classNames().filter(n => !names.includes(n)).join(' ')),
      contains: (n) => this.classNames().includes(n),
    };
    this._text = '';
    this.onclick = null;
    this.onchange = null;
  }
  classNames() { return (this.getAttribute('class') || '').split(/\s+/).filter(Boolean); }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  setAttribute(k, v) { this.attributes.set(String(k), String(v)); }
  removeAttribute(k) { this.attributes.delete(k); }
  get textContent() {
    return this._text + this.children.map(c => c.textContent).join('');
  }
  set textContent(v) { this._text = String(v == null ? '' : v); this.children = []; }
  appendChild(child) {
    if (child.parentNode) child.parentNode.removeChild(child);
    child.parentNode = this;
    this.children.push(child);
    return child;
  }
  append(...nodes) { nodes.forEach(n => this.appendChild(n)); }
  replaceChildren(...nodes) { this.children = []; this._text = ''; this.append(...nodes); }
  removeChild(child) {
    const i = this.children.indexOf(child);
    if (i >= 0) { this.children.splice(i, 1); child.parentNode = null; }
    return child;
  }
  remove() { this.parentNode?.removeChild(this); }
  addEventListener(type, fn) { this[`on_${type}`] = fn; }
  dispatchEvent(ev) {
    if (ev?.type === 'click' && typeof this.onclick === 'function') this.onclick(ev);
    if (ev?.type === 'change' && typeof this.onchange === 'function') this.onchange(ev);
    return true;
  }
  click() { return this.dispatchEvent({ type: 'click' }); }
  focus() {}
  matches(sel) {
    if (sel.startsWith('.')) return this.classList.contains(sel.slice(1));
    if (sel.startsWith('#')) return this.getAttribute('id') === sel.slice(1);
    if (sel.startsWith('[')) {
      const m = sel.match(/^\[([^=\]]+)(?:="([^"]*)")?\]$/);
      if (!m) return false;
      const v = this.getAttribute(m[1]);
      return m[2] === undefined ? v !== null : v === m[2];
    }
    return this.tagName === sel.toUpperCase();
  }
  querySelectorAll(sel) {
    const out = [];
    const walk = (n) => {
      for (const c of n.children) { if (c.matches(sel)) out.push(c); walk(c); }
    };
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  serialize() {
    return `${this.tagName.toLowerCase()}${this.getAttribute('class') ? '.' + this.getAttribute('class') : ''}:${this.textContent}`;
  }
}

function makeConsentDom() {
  const ids = new Map();
  const doc = {
    body: new ConsentNode('body', null),
    ids,
    events: [],
    createElement(tag) { return new ConsentNode(tag, doc); },
    getElementById(id) { return ids.get(String(id)) || doc.body.querySelector(`#${id}`); },
    querySelector(sel) {
      if (sel.startsWith('#')) return ids.get(sel.slice(1)) || doc.body.querySelector(sel);
      return doc.body.querySelector(sel);
    },
    querySelectorAll(sel) { return doc.body.querySelectorAll(sel); },
  };
  doc.body.doc = doc;
  const add = (tag, id, parent = doc.body) => {
    const el = doc.createElement(tag);
    if (id) { el.setAttribute('id', id); ids.set(id, el); }
    parent.appendChild(el);
    return el;
  };
  const layout = add('div', null);
  const paneSwitch = add('div', null, layout);
  const convTab = add('button', 'conv-tab', paneSwitch);
  convTab.setAttribute('aria-controls', 'conversation');
  const chatPane = add('main', null, layout);
  const messages = add('div', 'messages', chatPane);
  add('div', 'welcome', messages);
  add('div', 'conversation-list', messages);
  add('div', 'loading', messages);
  add('span', 'loading-text', messages);
  add('textarea', 'input', chatPane);
  add('button', 'btn-send', chatPane);
  add('div', 'starters', chatPane);
  add('span', 'stats', doc.body);
  add('span', 'user-box', doc.body);
  add('div', 'service-note', doc.body);
  add('button', 'btn-restart', doc.body);
  add('button', 'btn-history', doc.body);
  add('div', 'history-drawer', doc.body);
  add('div', 'history-list', doc.body);
  add('button', 'history-close', doc.body);
  add('div', 'profile', layout);
  add('div', 'cta-block', doc.body);
  add('button', 'btn-itinerary', doc.body);
  add('div', 'g4-status', doc.body);
  add('div', 'g4-stale', doc.body);
  add('button', 'g4-return', doc.body);
  const resultBlock = add('div', 'result-block', layout);
  ['g4-title', 'g4-total', 'g4-route', 'narrative', 'assessment', 'timeline'].forEach(id => add('div', id, resultBlock));
  add('div', 'g4-map-wrap', resultBlock);
  add('button', 'btn-share', resultBlock);
  add('button', 'g4-skip', doc.body);
  add('button', 'g4-show-known', doc.body);
  add('h3', 'g4-list-title', doc.body);
  add('div', 'share-modal', doc.body);
  add('input', 'share-title', doc.body);
  add('textarea', 'share-body', doc.body);
  add('div', 'share-error', doc.body);
  add('button', 'share-close', doc.body);
  add('button', 'share-submit', doc.body);
  return doc;
}

function consentDisclosure(overrides = {}) {
  return {
    agency_name: '成都市文旅公共服务平台',
    deployer: '演示部署方',
    domain: 'agency.example.org',
    trust_question: '是否信任「成都市文旅公共服务平台」并允许转交本轮问题？',
    privacy_notice: '未勾选时仅发送问题与地区上下文；勾选仅附带白名单结构化字段，不发整篇画像、原始聊天与编辑记录；拒绝即继续本地对话。',
    personal_data_opt_in: false,
    personal_data_whitelist: [...PERSONAL_DATA_WHITELIST],
    protocol_disclosure: { collapsed: true, external_link: '/api/agents/protocols', summary: '协议详情默认折叠' },
    issued_at: '2026-12-30T00:00:00Z',
    expires_at: ISO_FUTURE,
    prompt_required: true,
    ...overrides,
  };
}

function useConsentDoc(doc) {
  const old = globalThis.document;
  globalThis.document = doc;
  return () => {
    if (old === undefined) delete globalThis.document;
    else globalThis.document = old;
  };
}

// createFakeDom 的极简元素不拼接子节点 textContent，也不派发 onclick；此处补齐离线读取与点击转发
function consentText(node) {
  return String(node?.textContent || '') + (node?.children || []).map(consentText).join('');
}

function wireConsentClicks(node) {
  if (typeof node?.onclick === 'function') node.addEventListener('click', () => node.onclick());
  for (const c of node?.children || []) wireConsentClicks(c);
}

function consentAttrs(node) {
  const entries = node?.attributes instanceof Map
    ? [...node.attributes.entries()]
    : Object.entries(node?.attributes || {});
  return entries.map(([k, v]) => [k, String(v)]);
}

test('renderAgencyConsent 一次呈现机构名/部署方/域名级位置/信任询问/隐私说明，personal_data_opt_in 默认不勾并提供三种决定', async () => {
  const cards = await import('../src/g4-cards.js');
  assert.equal(typeof cards.renderAgencyConsent, 'function', 'g4-cards.js 应导出 renderAgencyConsent');
  const doc = createFakeDom();
  const restoreDoc = useConsentDoc(doc);
  try {
  const host = doc.createElement('div');
  const decisions = [];
  cards.renderAgencyConsent(host, consentDisclosure(), {
    onDecide: (d) => decisions.push(d),
  });
  wireConsentClicks(host);
  const text = consentText(host);
  for (const fragment of ['成都市文旅公共服务平台', '演示部署方', 'agency.example.org', '是否信任', '白名单', '不发整篇画像']) {
    assert.ok(text.includes(fragment), `弹层应一次呈现「${fragment}」`);
  }
  assert.ok(!/https?:\/\/|internal|8443|password|token/i.test(text), '不得暴露内部完整地址或凭证');
  const checkboxes = host.querySelectorAll('input');
  const optIn = checkboxes.find(i => i.type === 'checkbox');
  assert.ok(optIn, '应提供个性化数据勾选框');
  assert.equal(optIn.checked, false, 'personal_data_opt_in 默认不勾选');
  const labels = host.querySelectorAll('button').map(b => b.textContent);
  assert.ok(labels.some(l => l.includes('仅这次')), '应提供「仅这次」');
  assert.ok(labels.some(l => l.includes('本次会话信任')), '应提供「本次会话信任此机构」');
  assert.ok(labels.some(l => l.includes('留在本地')), '应提供「留在本地」');
  host.querySelectorAll('button').find(b => b.textContent.includes('仅这次')).click();
  assert.equal(decisions.length, 1, '点击应立即回传决定');
  assert.equal(decisions[0].trust_decision, 'accepted');
  assert.equal(decisions[0].personal_data_opt_in, false);
  } finally { restoreDoc(); }
});

test('renderAgencyConsent 接受与勾选仅白名单、拒绝零外发三种决定 payload', async () => {
  const cards = await import('../src/g4-cards.js');
  const doc = createFakeDom();
  const restoreDoc = useConsentDoc(doc);
  try {
  const host = doc.createElement('div');
  const decisions = [];
  cards.renderAgencyConsent(host, consentDisclosure(), { onDecide: (d) => decisions.push(d) });
  wireConsentClicks(host);
  const optIn = host.querySelectorAll('input').find(i => i.type === 'checkbox');
  optIn.checked = true;
  host.querySelectorAll('button').find(b => b.textContent.includes('本次会话信任')).click();
  const accepted = decisions[0];
  assert.equal(accepted.trust_decision, 'accepted');
  assert.equal(accepted.personal_data_opt_in, true);
  assert.ok(Array.isArray(accepted.shared_fields) && accepted.shared_fields.length > 0, '勾选须给出白名单字段');
  for (const f of accepted.shared_fields) assert.ok(PERSONAL_DATA_WHITELIST.includes(f), `仅允许白名单字段: ${f}`);
  for (const forbidden of ['profile_doc', 'raw_chat', 'edit_log']) {
    assert.ok(!accepted.shared_fields.includes(forbidden), `不得发送 ${forbidden}`);
  }
  assert.equal(accepted.scope, 'session');

  const host2 = doc.createElement('div');
  const rejected = [];
  cards.renderAgencyConsent(host2, consentDisclosure(), { onDecide: (d) => rejected.push(d) });
  wireConsentClicks(host2);
  host2.querySelectorAll('button').find(b => b.textContent.includes('留在本地')).click();
  assert.equal(rejected[0].trust_decision, 'rejected');
  assert.equal(rejected[0].personal_data_opt_in, false);
  assert.deepEqual(rejected[0].shared_fields, [], '拒绝零外发，不带任何共享字段');
  } finally { restoreDoc(); }
});

test('renderAgencyConsent 文本转义防注入，协议折叠或安全外链', async () => {
  const cards = await import('../src/g4-cards.js');
  const doc = createFakeDom();
  const restoreDoc = useConsentDoc(doc);
  try {
  const host = doc.createElement('div');
  const evil = '<script>alert(1)</script>" onmouseover="alert(2)';
  cards.renderAgencyConsent(host, consentDisclosure({
    agency_name: evil,
    deployer: evil,
    domain: 'agency.example.org',
    trust_question: evil,
    privacy_notice: evil,
    protocol_disclosure: { collapsed: true, external_link: 'javascript:alert(1)', summary: evil },
    privacy_notice_url: 'javascript:alert(3)',
  }), { onDecide: () => {} });
  wireConsentClicks(host);
  const text = consentText(host);
  const allNodes = [];
  (function walk(n) { for (const c of n.children || []) { allNodes.push(c); walk(c); } })(host);
  assert.equal(host.querySelectorAll('script').length, 0, '不得产生脚本节点');
  assert.ok(!allNodes.some(n => consentAttrs(n).some(([k, v]) => /^on/i.test(k) || /^(javascript|data):/i.test(v))), '不得逃逸属性或注入非法外链');
  assert.ok(text.includes('<script>alert(1)</script>'), '注入文本应以纯文本呈现');
  const details = host.querySelectorAll('details');
  assert.ok(details.length >= 1 || host.querySelectorAll('a[target="_blank"]').length >= 1, '协议详情须折叠或外链');
  const links = host.querySelectorAll('a');
  assert.equal(links.filter(a => /^javascript:|^data:/i.test(a.getAttribute('href') || '')).length, 0, '非法协议外链必须被过滤');
  const okHost = doc.createElement('div');
  cards.renderAgencyConsent(okHost, consentDisclosure(), { onDecide: () => {} });
  const okLinks = okHost.querySelectorAll('a');
  assert.ok(okLinks.some(a => a.getAttribute('href') === '/api/agents/protocols'), '应给出协议外链入口');
  assert.ok(okLinks.every(a => (a.getAttribute('rel') || '').includes('noopener')), '外链须带 noopener');
  } finally { restoreDoc(); }
});

test('机构授权过期或接收方/用途/字段范围/版本变更重问，拒绝后不重复弹窗', async () => {
  const cards = await import('../src/g4-cards.js');
  assert.equal(typeof cards.shouldPromptAgencyConsent, 'function');
  assert.equal(typeof cards.agencyConsentFingerprint, 'function');
  const d = consentDisclosure();
  const fp = cards.agencyConsentFingerprint(d);
  const accepted = { trust_decision: 'accepted', fingerprint: fp, expires_at: ISO_FUTURE };
  assert.equal(cards.isAgencyConsentExpired(ISO_PAST), true, '过期时间应判定为过期');
  assert.equal(cards.shouldPromptAgencyConsent(d, accepted), false, '未过期且披露未变更不重问');
  assert.equal(cards.shouldPromptAgencyConsent({ ...d, expires_at: ISO_PAST }, accepted), true, '过期必须重问');
  assert.equal(cards.shouldPromptAgencyConsent({ ...d, domain: 'other.example.org' }, accepted), true, '接收方域名变更必须重问');
  assert.equal(cards.shouldPromptAgencyConsent({ ...d, purpose: 'personalized_marketing' }, accepted), true, '用途变更必须重问');
  assert.equal(cards.shouldPromptAgencyConsent({ ...d, personal_data_whitelist: ['destination'] }, accepted), true, '字段范围变更必须重问');
  assert.equal(cards.shouldPromptAgencyConsent({ ...d, service_version: 'v2' }, accepted), true, '服务版本变更必须重问');
  const rejected = { trust_decision: 'rejected', fingerprint: fp, local_only: true };
  assert.equal(cards.shouldPromptAgencyConsent({ ...d, prompt_required: true }, rejected), false, '拒绝即强意图，本次会话不再弹窗');
});

test('app.js 机构授权接线：真实披露弹层、接受落地、拒绝零外发不重弹、过期重问', async () => {
  const disclosure = consentDisclosure();
  const calls = [];
  const replies = [];
  const chatHandler = ({ body }) => {
    calls.push({ method: 'POST', url: '/api/chat', body });
    if (body?.trust_decision === 'accepted') {
      return {
        session_id: 'sess-014-p11b',
        reply: '已记录你的信任决定，继续本地对话。',
        trust_decision: 'accepted',
        consent_expires_at: body.__expires || ISO_FUTURE,
        mode: 'non_task_chat',
        action_result: { status: 'not_executed', action: 'chat.reply', reason: '非任务式聊天' },
      };
    }
    if (body?.trust_decision === 'rejected') {
      return {
        session_id: 'sess-014-p11b',
        reply: '已选择留在本地，本会话不再提示机构授权。',
        trust_decision: 'rejected',
        consent_expires_at: null,
        mode: 'non_task_chat',
        action_result: { status: 'not_executed', action: 'chat.reply', reason: '非任务式聊天' },
      };
    }
    return {
      session_id: 'sess-014-p11b',
      reply: '好的，先从你的偏好聊起。',
      consent_disclosure: disclosure,
      mode: 'non_task_chat',
      action_result: { status: 'not_executed', action: 'chat.reply', reason: '非任务式聊天' },
      known_info: { groups: [], missing: [] },
      profile: {},
    };
  };
  const routes = {
    'GET /api/stats': () => ({ chat_configured: true, attractions: 3, crowd_index: 1 }),
    'GET /api/auth/me': () => ({ user: null }),
    'POST /api/chat': chatHandler,
    'GET /api/session/sess-014-p11b/known-info': () => ({ groups: [], missing: [] }),
  };
  const doc = makeConsentDom();
  const saved = ['document', 'window', 'location', 'sessionStorage', 'fetch', 'CustomEvent', 'AbortSignal', 'matchMedia']
    .map(k => [k, globalThis[k]]);
  globalThis.document = doc;
  globalThis.window = {
    location: { search: '' },
    dispatchEvent(ev) { doc.events.push({ type: ev.type, detail: ev.detail }); if (ev.type === 'wtt:chat-result') replies.push(ev.detail); },
  };
  globalThis.location = { search: '' };
  globalThis.sessionStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
  globalThis.fetch = async (url, init = {}) => {
    const method = String(init.method || 'GET').toUpperCase();
    const body = init.body ? (typeof init.body === 'string' ? JSON.parse(init.body) : init.body) : null;
    calls.push({ method, url: String(url), body });
    const key = `${method} ${String(url).split('?')[0]}`;
    const handler = routes[key];
    if (!handler) return { ok: false, status: 404, json: async () => ({ error: 'offline stub 404' }) };
    return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(handler({ url: String(url), body, init }))) };
  };
  if (typeof globalThis.CustomEvent !== 'function') {
    globalThis.CustomEvent = class CustomEvent { constructor(type, opts = {}) { this.type = type; this.detail = opts.detail; } };
  }
  globalThis.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  const app = await import(`../src/app.js?p11b=${Math.random()}`);
  const settle = async (targetDoc = doc) => {
    for (let i = 0; i < 400; i++) {
      if (targetDoc.getElementById('messages')?.getAttribute('aria-busy') === 'false'
        && targetDoc.getElementById('loading')?.classList.contains('hidden')
        && !targetDoc.getElementById('typing')) return;
      await new Promise(r => setImmediate(r));
    }
    throw new Error('聊天流结束超时');
  };
  const send = async (targetDoc, text) => {
    targetDoc.getElementById('input').value = text;
    await targetDoc.getElementById('btn-send').click();
    await settle(targetDoc);
  };
  try {
    await send(doc, '成都有什么好吃的？');
    const consentHost = () => doc.getElementById('us3-agency-consent-host');
    assert.ok(consentHost()?.textContent.includes('成都市文旅公共服务平台'), '真实 consent_disclosure 应触发授权弹层');
    assert.ok(consentHost()?.textContent.includes('agency.example.org'), '应呈现域名级位置');
    const optIn = consentHost().querySelectorAll('input').find(i => i.type === 'checkbox');
    assert.equal(optIn.checked, false, '默认不勾选个性化数据');
    optIn.checked = true;
    consentHost().querySelectorAll('button').find(b => b.textContent.includes('本次会话信任')).click();
    await settle(doc);
    const decisionCall = calls.filter(c => c.url === '/api/chat' && c.body?.trust_decision === 'accepted').at(-1);
    assert.ok(decisionCall, '接受决定须经真实 /api/chat 落地');
    assert.equal(decisionCall.body.personal_data_opt_in, true);
    assert.ok(decisionCall.body.shared_fields.length > 0 && decisionCall.body.shared_fields.every(f => PERSONAL_DATA_WHITELIST.includes(f)), '仅白名单字段可外发');
    assert.ok(!('profile_doc' in decisionCall.body) && !('raw_chat' in decisionCall.body) && !('edit_log' in decisionCall.body), '不得发整篇画像/原始聊天/编辑记录');
    assert.equal(typeof app.buildAgencyConsentSubmitBody, 'function', 'app.js 应导出决定落地辅助');
    assert.equal(typeof app.mountAgencyConsent, 'function', 'app.js 应导出授权挂载辅助');

    // 新的独立会话 / 新页面：拒绝后零外发、继续本地对话且不重复弹窗
    const doc2 = makeConsentDom();
    globalThis.document = doc2;
    await import(`../src/app.js?p11b2=${Math.random()}`);
    const consentHost2 = () => doc2.getElementById('us3-agency-consent-host');
    await send(doc2, '成都景点推荐？');
    assert.ok(consentHost2()?.textContent.includes('留在本地'), '新会话应展示授权弹层');
    assert.equal(consentHost2().querySelectorAll('input').find(i => i.type === 'checkbox').checked, false, '第二次弹层仍默认不勾');
    consentHost2().querySelectorAll('button').find(b => b.textContent.includes('留在本地')).click();
    await settle(doc2);
    const rejectCall = calls.filter(c => c.url === '/api/chat' && c.body?.trust_decision === 'rejected').at(-1);
    assert.ok(rejectCall, '拒绝决定须落地后端以便本会话零外发');
    assert.equal(rejectCall.body.personal_data_opt_in, false);
    assert.equal(rejectCall.body.shared_fields?.length || 0, 0);
    const afterReject = calls.length;
    await send(doc2, '继续本地聊成都的天气');
    const followUps = calls.slice(afterReject).filter(c => c.url === '/api/chat');
    assert.ok(followUps.length >= 1, '拒绝后仍可继续本地对话');
    assert.ok(followUps.every(c => !c.body?.personal_data && !(c.body?.shared_fields?.length)), '拒绝后零外发');
    assert.ok(!consentHost2()?.textContent.includes('留在本地'), '拒绝后本次会话不再弹窗');

    // 过期重问：接受后若 consent_expires_at 已过期应重新弹层
    const expired = consentDisclosure({ expires_at: ISO_PAST, prompt_required: true });
    const state = app.agencyConsentState();
    assert.equal(typeof state, 'object');
    assert.equal(app.shouldPromptAgencyConsent(expired, { trust_decision: 'accepted', fingerprint: app.agencyConsentFingerprint(consentDisclosure()), expires_at: ISO_PAST }), true, '过期须重问');
    // 字段/用途/版本变更重问
    assert.equal(app.shouldPromptAgencyConsent(consentDisclosure({ service_version: 'v2' }), { trust_decision: 'accepted', fingerprint: app.agencyConsentFingerprint(consentDisclosure()), expires_at: ISO_FUTURE }), true, '版本变更须重问');
    assert.equal(app.shouldPromptAgencyConsent(consentDisclosure(), { trust_decision: 'rejected', local_only: true }), false, '拒绝不重弹');
    await new Promise(r => setTimeout(r, 30));
  } finally {
    for (const [k, v] of saved) if (v === undefined) delete globalThis[k]; else globalThis[k] = v;
  }
});
