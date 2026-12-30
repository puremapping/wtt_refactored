/**
 * 来源与交叉验证面板（ES module 版本）
 * 契约：K4 / K6。所有动态文本经 escapeHtml，链接经 safeUrl。
 */

export const EVIDENCE_ENDPOINT = '/api/evidence';

const STATUS_LABELS = {
  consistent: '来源一致',
  conflicting: '客观事实冲突',
  divergent_opinion: '主观观点分歧',
  divergent: '主观观点分歧',
  single_source: '单一来源',
  empty: '暂无证据',
};

const TIME_BASIS_LABELS = {
  published: '发布时间',
  collected: '采集整理时间',
  effective: '生效时间',
};

const EVIDENCE_TYPE_LABELS = {
  objective: '客观事实',
  subjective: '主观观点',
};

const CREDIBILITY_LABELS = {
  high: '高',
  medium: '中',
  low: '低',
};

export function escapeHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function safeUrl(url, isDemo) {
  if (typeof url !== 'string') return '';
  const s = url.trim();
  if (!s) return '';
  if (/[\s\u0000-\u001F\u007F]/.test(s)) return '';
  const lower = s.toLowerCase();
  if (lower.startsWith('http://') || lower.startsWith('https://')) return s;
  return '';
}

export function statusLabel(status) {
  if (Object.prototype.hasOwnProperty.call(STATUS_LABELS, status)) {
    return STATUS_LABELS[status];
  }
  return String(status || '');
}

export function statusBadgeClass(status) {
  const clean = String(status || '').replace(/[^a-z_]/g, '');
  return 'ev-' + clean;
}

export function renderCitation(citation, feedbackItem) {
  const c = citation && typeof citation === 'object' ? citation : {};
  const parts = [];

  parts.push('<div class="ev-citation-head">');
  parts.push(`<span class="ev-source-name">${escapeHtml(c.source_name)}</span>`);
  if (c.is_demo === true) {
    parts.push('<span class="ev-demo-badge">演示</span>');
  }
  parts.push('</div>');

  parts.push('<div class="ev-citation-meta">');
  // 014 data-model「证据与视频外链呈现对象.citations」：兼容 source_time / subjectivity 字段名
  const citationTime = c.evidence_time !== null && c.evidence_time !== undefined && String(c.evidence_time).trim() !== ''
    ? c.evidence_time
    : c.source_time;
  if (citationTime) {
    parts.push(`<span class="ev-time">${escapeHtml(citationTime)}</span>`);
  }
  const timeBasisText = TIME_BASIS_LABELS[c.time_basis] || (c.time_basis ? String(c.time_basis) : '');
  if (timeBasisText) {
    parts.push(`<span class="ev-time-basis">${escapeHtml(timeBasisText)}</span>`);
  }
  const typeRaw = c.evidence_type || c.subjectivity;
  const typeText = EVIDENCE_TYPE_LABELS[typeRaw] || (typeRaw ? String(typeRaw) : '');
  if (typeText) {
    parts.push(`<span class="ev-type">${escapeHtml(typeText)}</span>`);
  }
  const credText = CREDIBILITY_LABELS[c.credibility] || (c.credibility ? String(c.credibility) : '');
  if (credText) {
    parts.push(`<span class="ev-credibility">可信度：${escapeHtml(credText)}</span>`);
  }
  // 014：交叉验证状态逐条展示（一致/冲突/分歧/单一来源/暂无记录），不隐藏
  if (c.cross_validation_status) {
    parts.push(
      `<span class="ev-xv ${statusBadgeClass(c.cross_validation_status)}">交叉验证：${escapeHtml(statusLabel(c.cross_validation_status))}</span>`,
    );
  }
  parts.push('</div>');

  if (c.value_label) {
    parts.push(`<div class="ev-value">${escapeHtml(c.value_label)}</div>`);
  }
  if (c.summary) {
    parts.push(`<div class="ev-summary">${escapeHtml(c.summary)}</div>`);
  }

  const u = safeUrl(c.source_url, c.is_demo);
  if (u) {
    parts.push(`<a href="${escapeHtml(u)}" target="_blank" rel="noopener noreferrer">出处链接</a>`);
    if (c.source_ref) {
      parts.push(`<span class="ev-source-ref">${escapeHtml(c.source_ref)}</span>`);
    }
  } else if (c.source_ref) {
    parts.push(`<div class="ev-source-ref">${escapeHtml(c.source_ref)}</div>`);
  }

  if (feedbackItem !== null && feedbackItem !== undefined) {
    parts.push(renderFeedbackControls(c, feedbackItem));
  }
  return `<div class="ev-citation">${parts.join('')}</div>`;
}

export function renderDimensionGroup(group, options) {
  const g = group && typeof group === 'object' ? group : {};
  const parts = [];
  const baseCitations = Array.isArray(g.citations) ? g.citations : [];
  const opts = options && typeof options === 'object' ? options : null;
  const priorityList =
    opts && Array.isArray(opts.priorityCitations) && opts.priorityCitations.length > 0
      ? opts.priorityCitations
      : null;
  const citations = priorityList || baseCitations;
  const feedbackBySource =
    opts && opts.feedbackBySource && typeof opts.feedbackBySource === 'object'
      ? opts.feedbackBySource
      : null;

  parts.push('<div class="ev-group">');
  parts.push('<div class="ev-group-head">');
  if (g.city || g.name) {
    const place = [g.city, g.name].filter(Boolean).map(escapeHtml).join(' · ');
    parts.push(`<span class="ev-group-place">${place}</span>`);
  }
  parts.push(`<span class="ev-dimension-label">${escapeHtml(g.dimension_label || g.dimension)}</span>`);
  parts.push(`<span class="ev-badge ${statusBadgeClass(g.status)}">${escapeHtml(statusLabel(g.status))}</span>`);
  parts.push('</div>');

  const obj = g.objective;
  const sub = g.subjective;
  if (obj && sub && obj.status !== 'empty' && sub.status !== 'empty') {
    const objText = obj.status_label || statusLabel(obj.status);
    const subText = sub.status_label || statusLabel(sub.status);
    parts.push('<div class="ev-sub-labels">');
    parts.push(`<span class="ev-sub-label ev-sub-objective">客观口径：${escapeHtml(objText)}</span>`);
    parts.push(`<span class="ev-sub-label ev-sub-subjective">主观口径：${escapeHtml(subText)}</span>`);
    parts.push('</div>');
  }

  if (g.demo_only === true) {
    parts.push('<div class="ev-demo-note">仅演示数据</div>');
  }

  // 014 contracts §5：冲突/分歧双方并列展示，均不隐藏
  if (g.status === 'conflicting' || g.status === 'divergent' || g.status === 'divergent_opinion') {
    parts.push('<div class="ev-conflict-note">以下为冲突或分歧双方来源，并列展示、均不隐藏，请自行比对判断</div>');
  }

  if (g.status === 'empty' || citations.length === 0) {
    parts.push('<div class="ev-empty-state">暂无来源记录（暂无证据）</div>');
  }

  if (citations.length > 0) {
    const rendered = citations
      .map(function (c) {
        if (!feedbackBySource) return renderCitation(c);
        const sk = sourceKeyFromCitation(c);
        const dim = (c && c.dimension) || g.dimension || '';
        const item = feedbackBySource[sk + '|' + dim] || feedbackBySource[sk] || null;
        return renderCitation(c, item);
      })
      .join('');
    parts.push(`<div class="ev-citation-list">${rendered}</div>`);
  }

  parts.push('</div>');
  return parts.join('');
}

/* ==========================================================================
 * 014 US3（P11-A · T019）：platform_aggregate 主观口碑与官方数据并列呈现
 * 纯追加，不改变 007/008/009 既有逻辑与导出。
 * ========================================================================== */

/**
 * 平台聚合评分与官方数据并列展示；聚合分按既有公开评分规则标注为主观口碑，
 * 显式标注「非官方」，不冒充官方结论（014 data-model「证据与视频外链呈现对象.platform_aggregate」）。
 * @param {object|null} aggregate 后端 platform_aggregate（score/scale/basis/subjectivity/official）
 * @param {object|null} officialData 官方数据（{label, value}），可为空
 * @returns {string} HTML
 */
export function renderPlatformAggregate(aggregate, officialData) {
  const pa = aggregate && typeof aggregate === 'object' ? aggregate : null;
  const of = officialData && typeof officialData === 'object' ? officialData : null;
  if (!pa && !of) return '';
  const parts = [];
  parts.push('<div class="ev-aggregate">');
  if (of) {
    parts.push('<div class="ev-official-row">');
    parts.push('<span class="ev-official-badge">官方数据</span>');
    const officialText = [of.label, of.value === null || of.value === undefined ? '' : String(of.value)]
      .filter(Boolean)
      .map(escapeHtml)
      .join('：');
    if (officialText) {
      parts.push(`<span class="ev-official-value">${officialText}</span>`);
    }
    parts.push('</div>');
  }
  if (pa) {
    const scaleSuffix = typeof pa.scale === 'number' && pa.scale > 0 ? ` / ${pa.scale}` : '';
    parts.push('<div class="ev-platform-row">');
    parts.push('<span class="ev-platform-badge">平台聚合评分（主观口碑）</span>');
    parts.push(`<span class="ev-platform-value">${escapeHtml(pa.score)}${escapeHtml(scaleSuffix)}</span>`);
    if (pa.basis) {
      parts.push(`<span class="ev-platform-basis">依据：${escapeHtml(pa.basis)}</span>`);
    }
    // 聚合分不得混成官方结论：official !== true 时一律标注非官方
    if (pa.official !== true) {
      parts.push('<span class="ev-not-official">非官方，不作为官方结论</span>');
    }
    parts.push('</div>');
  }
  parts.push('</div>');
  return parts.join('');
}

// 行程卡只订阅已加载的公开元数据，不复制原文、不二次搜索。
let evidenceVersion = 0;
let snapshot = Object.freeze({ groups: Object.freeze([]), revision: 0 });
const observers = new Set();

export function watchPlaceEvidence(listener) {
  observers.add(listener);
  listener(snapshot);
  return () => observers.delete(listener);
}

export function projectEvidence(groups, priorities) {
  const summaries = groups.filter(Boolean).map(g => {
    const key = [g.city || '', g.name || '', g.dimension || ''].join('|');
    const selected = priorities[key];
    const list = selected?.length ? selected : g.citations;
    return {
      city: g.city, name: g.name, dimension: g.dimension, dimension_label: g.dimension_label,
      status: g.status, label: statusLabel(g.status),
      citations: Array.isArray(list) ? list.filter(Boolean).map(c => ({
        source_name: c.source_name, is_demo: !!(g.demo_only || c.is_demo), time_basis: c.time_basis,
        evidence_time: c.evidence_time,
      })) : [],
    };
  });
  for (const group of summaries) {
    group.citations.forEach(Object.freeze);
    Object.freeze(group.citations);
    Object.freeze(group);
  }
  return Object.freeze(summaries);
}

function publishEvidence(groups, priorities, reveal) {
  snapshot = Object.freeze({
    groups: projectEvidence(groups, priorities), revision: ++evidenceVersion, reveal,
  });
  for (const listener of observers) listener(snapshot);
}

function initSourceEvidencePanel() {
  try {
    const panel = document.getElementById('source-evidence-panel');
    if (!panel) return;

    bindFeedbackDelegation(panel);
    publishEvidence([], {}, null);
    const version = evidenceVersion;
    panel.innerHTML = '<div class="ev-loading">来源数据加载中…</div>';

    const evidenceReq = fetch('/api/evidence?limit=200', { method: 'GET', credentials: 'include' })
      .then((res) => {
        if (!res.ok) {
          throw new Error('HTTP ' + res.status);
        }
        return res.json();
      });

    Promise.all([evidenceReq, fetchFeedbackList(), fetchPriorities()])
      .then((results) => {
        if (version !== evidenceVersion) return;
        const data = results[0];
        const feedbackData = results[1];
        const prioritiesData = results[2];
        const allGroups = data && Array.isArray(data.groups) ? data.groups : [];
        const feedbackItems =
          feedbackData && Array.isArray(feedbackData.items) ? feedbackData.items : [];
        const hasFeedback = feedbackData !== null && feedbackData !== undefined;
        const priorityGroups =
          prioritiesData && Array.isArray(prioritiesData.groups) ? prioritiesData.groups : [];
        const priorityByKey = {};
        priorityGroups.forEach((pg) => {
          if (!pg || typeof pg !== 'object') return;
          const key = [pg.city || '', pg.name || '', pg.dimension || ''].join('|');
          if (Array.isArray(pg.priority_citations)) {
            priorityByKey[key] = pg.priority_citations;
          }
        });
        const feedbackBySource = buildFeedbackBySource(feedbackItems, allGroups);

        const filterInput = document.createElement('input');
        filterInput.type = 'search';
        filterInput.className = 'ev-filter-input';
        filterInput.placeholder = '按城市或景点名筛选来源';
        const summaryBox = document.createElement('div');
        summaryBox.className = 'ev-feedback-summary-host';
        summaryBox.innerHTML = renderFeedbackSummary(feedbackItems);
        const listBox = document.createElement('div');
        listBox.className = 'ev-group-list';

        const renderOneGroup = (g) => {
          if (!g) return renderDimensionGroup(g);
          const key = [g.city || '', g.name || '', g.dimension || ''].join('|');
          const pc = priorityByKey[key];
          if (!pc && !hasFeedback) return renderDimensionGroup(g);
          const opts = {};
          if (pc) opts.priorityCitations = pc;
          if (hasFeedback) opts.feedbackBySource = feedbackBySource;
          return renderDimensionGroup(g, opts);
        };

        const renderFiltered = () => {
          const kw = filterInput.value.trim().toLowerCase();
          const filtered = kw
            ? allGroups.filter((g) => {
                const hay = [g && g.city, g && g.name, g && g.dimension_label]
                  .filter(Boolean)
                  .join(' ')
                  .toLowerCase();
                return hay.indexOf(kw) !== -1;
              })
            : allGroups;
          listBox.innerHTML = filtered.length
            ? filtered.map((g) => renderOneGroup(g)).join('')
            : '<div class="ev-empty-state">暂无来源记录</div>';
        };

        filterInput.addEventListener('input', renderFiltered);
        panel.innerHTML = '';
        panel.appendChild(filterInput);
        panel.appendChild(summaryBox);
        panel.appendChild(listBox);
        renderFiltered();
        publishEvidence(allGroups, priorityByKey, group => {
          const index = allGroups.findIndex(g => g?.city === group.city &&
            g.name === group.name && g.dimension === group.dimension);
          if (index < 0) return;
          const container = panel.closest('details');
          if (container) container.open = true;
          filterInput.value = '';
          renderFiltered();
          const row = listBox.children[index];
          if (row) {
            row.tabIndex = -1;
            row.focus({ preventScroll: true });
            row.scrollIntoView({ block: 'nearest' });
          }
        });
      })
      .catch((err) => {
        if (version !== evidenceVersion) return;
        const msg = err && err.message ? String(err.message) : '网络异常';
        panel.innerHTML = `<div class="ev-error">来源数据加载失败：${escapeHtml(msg)}</div>`;
      });
  } catch (err) {
    // 面板初始化失败不影响页面其余功能
  }
}

if (typeof document !== 'undefined' && typeof window !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initSourceEvidencePanel, { once: true });
  } else {
    initSourceEvidencePanel();
  }
}

/* ==========================================================================
 * 008 来源检索：联网查最新来源（K6 / data-model §2、§5.2、§8）
 * 以下为纯追加，不改变 007 离线面板既有逻辑与导出。
 * ========================================================================== */

export const ONLINE_SEARCH_ENDPOINT = '/api/evidence/search';
export const ONLINE_IMPORT_ENDPOINT = '/api/evidence/online-import';

const ONLINE_MAX_RESULTS = 5;

const ONLINE_CREDIBILITY_LABELS = {
  high: '高可信',
  medium: '中可信',
  low: '低可信',
};

const ONLINE_IMPORT_INPUT_KEYS = [
  'title',
  'url',
  'snippet',
  'site_name',
  'published_date',
  'retrieved_at',
];

export function credibilityLabel(level) {
  if (level === null || level === undefined) return '';
  const key = String(level);
  if (Object.prototype.hasOwnProperty.call(ONLINE_CREDIBILITY_LABELS, key)) {
    return ONLINE_CREDIBILITY_LABELS[key];
  }
  return key;
}

export function extractChatSearchQuery(detail) {
  const toolCalls =
    detail && typeof detail === 'object' && Array.isArray(detail.tool_calls)
      ? detail.tool_calls
      : [];
  for (const call of toolCalls) {
    if (!call || typeof call !== 'object') continue;
    if (call.name !== 'web_search') continue;
    const args = call.args && typeof call.args === 'object' ? call.args : null;
    if (!args || typeof args.query !== 'string') continue;
    const q = args.query.trim();
    if (q) return q;
  }
  return '';
}

function formatOnlineTime(value) {
  if (value === null || value === undefined) return '';
  const s = String(value).trim();
  if (!s) return '';
  return s.replace('T', ' ');
}

export function renderOnlineCitation(citation, index) {
  const c = citation && typeof citation === 'object' ? citation : {};
  const parts = [];

  parts.push('<div class="ev-online-citation">');

  parts.push('<div class="ev-online-citation-head">');
  if (typeof index === 'number' && index > 0) {
    parts.push(`<span class="ev-online-index">${escapeHtml(index)}</span>`);
  }
  parts.push(`<span class="ev-online-title">${escapeHtml(c.title)}</span>`);
  const credText = credibilityLabel(c.credibility);
  if (credText) {
    const credKey = String(c.credibility || '').replace(/[^a-z_]/g, '');
    parts.push(`<span class="ev-online-cred ev-online-cred-${credKey}">${escapeHtml(credText)}</span>`);
  }
  parts.push('</div>');

  parts.push('<div class="ev-online-meta">');
  if (c.site_name) {
    parts.push(`<span class="ev-online-site">${escapeHtml(c.site_name)}</span>`);
  }
  const retrieved = formatOnlineTime(c.retrieved_at);
  if (retrieved) {
    parts.push(`<span class="ev-online-retrieved">检索于 ${escapeHtml(retrieved)}</span>`);
  }
  const published = c.published_date === null || c.published_date === undefined
    ? ''
    : String(c.published_date).trim();
  if (published) {
    parts.push(`<span class="ev-online-published">发布时间：${escapeHtml(published)}</span>`);
  }
  parts.push('</div>');

  if (c.credibility_reason) {
    parts.push(`<div class="ev-online-reason">可信度依据：${escapeHtml(c.credibility_reason)}</div>`);
  }

  if (c.snippet) {
    parts.push(`<div class="ev-online-snippet">${escapeHtml(c.snippet)}</div>`);
  }

  const matches = Array.isArray(c.rule_matches) ? c.rule_matches : [];
  if (matches.length > 0) {
    const ruleParts = matches
      .map((m) => {
        const mm = m && typeof m === 'object' ? m : {};
        const label = mm.dimension_label || mm.dimension || '';
        const value = mm.value_label || mm.value || '';
        if (!label && !value) return '';
        return `<span class="ev-online-rule">${escapeHtml(label)}：${escapeHtml(value)}</span>`;
      })
      .filter(Boolean);
    if (ruleParts.length > 0) {
      parts.push(`<div class="ev-online-rules">${ruleParts.join('')}</div>`);
    }
  }

  const u = safeUrl(c.url);
  if (u) {
    parts.push(
      `<a class="ev-online-link" href="${escapeHtml(u)}" target="_blank" rel="noopener noreferrer">查看原文</a>`,
    );
  }

  parts.push('</div>');
  return parts.join('');
}

export function renderOnlineResults(resp) {
  const r = resp && typeof resp === 'object' ? resp : {};
  const parts = [];

  parts.push('<div class="ev-online-result">');

  if (r.ok === false) {
    const degraded = r.degraded && typeof r.degraded === 'object' ? r.degraded : {};
    const msg = degraded.message || '在线搜索暂时不可用，请稍后再试';
    parts.push(`<div class="ev-online-degraded">${escapeHtml(msg)}</div>`);
    parts.push('</div>');
    return parts.join('');
  }

  parts.push('<div class="ev-online-summary">');
  if (r.from_cache === true) {
    parts.push('<span class="ev-online-cache-badge">缓存结果</span>');
  }
  const retrieved = formatOnlineTime(r.retrieved_at);
  if (retrieved) {
    parts.push(`<span class="ev-online-retrieved">检索于 ${escapeHtml(retrieved)}</span>`);
  }
  parts.push('</div>');

  const citations = Array.isArray(r.citations) ? r.citations : [];
  if (citations.length === 0) {
    parts.push('<div class="ev-online-empty">本次未搜到相关公开来源</div>');
    parts.push('</div>');
    return parts.join('');
  }

  parts.push(
    `<div class="ev-online-citation-list">${citations
      .map((c, i) => renderOnlineCitation(c, i + 1))
      .join('')}</div>`,
  );
  parts.push('</div>');
  return parts.join('');
}

function describeOnlineError(data, fallback) {
  const detail = data && typeof data === 'object' ? data.detail : null;
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  if (Array.isArray(detail) && detail.length > 0) {
    const text = detail
      .map((item) => {
        if (item && typeof item === 'object') {
          const field = item.field ? String(item.field) : '';
          const msg = item.message ? String(item.message) : '';
          return [field, msg].filter(Boolean).join('：');
        }
        return String(item);
      })
      .filter(Boolean)
      .join('；');
    if (text) return text;
  }
  return fallback;
}

export function onlineImportErrorMessage(status, data) {
  if (status === 401) return '保存证据需先登录';
  return describeOnlineError(data, `HTTP ${status}`);
}

function toOnlineImportCitation(citation) {
  const src = citation && typeof citation === 'object' ? citation : {};
  const out = {};
  ONLINE_IMPORT_INPUT_KEYS.forEach((key) => {
    const value = src[key];
    out[key] = value === null || value === undefined ? '' : String(value);
  });
  return out;
}

let onlineSectionNode = null;
let onlineSearchController = null;
let chatResultListenerBound = false;

function buildOnlineSection() {
  const section = document.createElement('div');
  section.className = 'ev-online-section';

  const heading = document.createElement('div');
  heading.className = 'ev-online-heading';
  heading.textContent = '联网查最新来源';
  section.appendChild(heading);

  const hint = document.createElement('div');
  hint.className = 'ev-online-hint';
  hint.textContent = '仅在点击「联网搜索」后才会发起查询（不会自动搜索）。';
  section.appendChild(hint);

  const queryInput = document.createElement('input');
  queryInput.type = 'search';
  queryInput.className = 'ev-online-input ev-online-query';
  queryInput.placeholder = '查询关键词（如：宽窄巷子 门票 预约）';
  queryInput.maxLength = 200;
  section.appendChild(queryInput);

  const cityInput = document.createElement('input');
  cityInput.type = 'text';
  cityInput.className = 'ev-online-input ev-online-city';
  cityInput.placeholder = '城市（保存时必填，如：成都）';
  cityInput.maxLength = 30;
  section.appendChild(cityInput);

  const nameInput = document.createElement('input');
  nameInput.type = 'text';
  nameInput.className = 'ev-online-input ev-online-name';
  nameInput.placeholder = '景点/对象名（保存时必填，如：宽窄巷子）';
  nameInput.maxLength = 100;
  section.appendChild(nameInput);

  const refreshLabel = document.createElement('label');
  refreshLabel.className = 'ev-online-refresh';
  const refreshBox = document.createElement('input');
  refreshBox.type = 'checkbox';
  refreshBox.className = 'ev-online-refresh-box';
  refreshLabel.appendChild(refreshBox);
  refreshLabel.appendChild(document.createTextNode('强制刷新（忽略缓存）'));
  section.appendChild(refreshLabel);

  const actions = document.createElement('div');
  actions.className = 'ev-online-actions';
  const searchBtn = document.createElement('button');
  searchBtn.type = 'button';
  searchBtn.className = 'ev-online-btn ev-online-search-btn';
  searchBtn.textContent = '联网搜索';
  const saveBtn = document.createElement('button');
  saveBtn.type = 'button';
  saveBtn.className = 'ev-online-btn ev-online-save-btn';
  saveBtn.textContent = '保存可判定结论为证据';
  saveBtn.disabled = true;
  actions.appendChild(searchBtn);
  actions.appendChild(saveBtn);
  section.appendChild(actions);

  const statusBox = document.createElement('div');
  statusBox.className = 'ev-online-status';
  section.appendChild(statusBox);

  const resultsBox = document.createElement('div');
  resultsBox.className = 'ev-online-results';
  section.appendChild(resultsBox);

  let lastResponse = null;

  const setStatus = (text, isError) => {
    statusBox.textContent = text || '';
    statusBox.className = isError ? 'ev-online-status ev-online-status-error' : 'ev-online-status';
  };

  const currentCitations = () => {
    if (!lastResponse || lastResponse.ok !== true) return [];
    return Array.isArray(lastResponse.citations) ? lastResponse.citations : [];
  };

  const runSearch = () => {
    const q = queryInput.value.trim();
    if (!q) {
      setStatus('请先填写查询关键词', true);
      return;
    }
    const params = [`q=${encodeURIComponent(q)}`, `max_results=${ONLINE_MAX_RESULTS}`];
    if (refreshBox.checked) params.push('refresh=1');
    const url = `${ONLINE_SEARCH_ENDPOINT}?${params.join('&')}`;

    setStatus('联网搜索中…', false);
    searchBtn.disabled = true;

    fetch(url, { method: 'GET', credentials: 'include' })
      .then((res) =>
        res
          .json()
          .catch(() => null)
          .then((data) => ({ res, data })),
      )
      .then(({ res, data }) => {
        if (!res.ok) {
          throw new Error(describeOnlineError(data, `HTTP ${res.status}`));
        }
        lastResponse = data && typeof data === 'object' ? data : null;
        resultsBox.innerHTML = renderOnlineResults(lastResponse);
        const citations = currentCitations();
        saveBtn.disabled = citations.length === 0;
        if (lastResponse && lastResponse.ok === false) {
          setStatus('在线搜索暂不可用', true);
        } else {
          setStatus(
            lastResponse && lastResponse.from_cache === true
              ? '已获取联网结果（缓存）'
              : '已获取联网结果',
            false,
          );
        }
        searchBtn.disabled = false;
      })
      .catch((err) => {
        lastResponse = null;
        resultsBox.innerHTML = '';
        saveBtn.disabled = true;
        setStatus(`联网搜索失败：${err && err.message ? String(err.message) : '网络异常'}`, true);
        searchBtn.disabled = false;
      });
  };

  const runSave = () => {
    const city = cityInput.value.trim();
    const name = nameInput.value.trim();
    if (!city || !name) {
      setStatus('保存前请先填写城市和对象名', true);
      return;
    }
    const citations = currentCitations();
    if (citations.length === 0) {
      setStatus('当前没有可保存的联网结果', true);
      return;
    }

    const payload = {
      city,
      name,
      citations: citations.map(toOnlineImportCitation),
    };

    setStatus('保存中…', false);
    saveBtn.disabled = true;

    fetch(ONLINE_IMPORT_ENDPOINT, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
      .then((res) =>
        res
          .json()
          .catch(() => null)
          .then((data) => ({ res, data })),
      )
      .then(({ res, data }) => {
        if (!res.ok) {
          throw new Error(onlineImportErrorMessage(res.status, data));
        }
        const r = data && typeof data === 'object' ? data : {};
        const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : 0);
        const summary =
          `已保存：生成 ${num(r.count)} 条证据（新增 ${num(r.inserted)} / 更新 ${num(r.updated)}` +
          ` / 未变 ${num(r.unchanged)}），跳过未判定 ${num(r.skipped_unmatched)} 条`;
        setStatus(summary, false);
        saveBtn.disabled = currentCitations().length === 0;
        // 重新拉取 /api/evidence?limit=200 刷新交叉验证区（联网区节点由 MutationObserver 自动复位到顶部）
        initSourceEvidencePanel();
      })
      .catch((err) => {
        const msg = err && err.message ? String(err.message) : '网络异常';
        setStatus(msg === '保存证据需先登录' ? msg : `保存失败：${msg}`, true);
        saveBtn.disabled = currentCitations().length === 0;
      });
  };

  searchBtn.addEventListener('click', runSearch);
  saveBtn.addEventListener('click', runSave);
  queryInput.addEventListener('keydown', (ev) => {
    if (ev && ev.key === 'Enter') {
      ev.preventDefault();
      runSearch();
    }
  });

  onlineSearchController = {
    searchWithQuery(query) {
      queryInput.value = query;
      runSearch();
    },
  };

  return section;
}

function ensureOnlineSection(panel) {
  if (!panel) return null;
  if (!onlineSectionNode) {
    onlineSectionNode = buildOnlineSection();
  }
  if (panel.firstChild !== onlineSectionNode) {
    panel.insertBefore(onlineSectionNode, panel.firstChild || null);
  }
  return onlineSectionNode;
}

function handleChatResult(event) {
  try {
    const query = extractChatSearchQuery(event && event.detail);
    if (!query) return;
    // 面板尚未挂载时忽略（不发起查询，也不自动保存）
    if (!onlineSearchController) return;
    onlineSearchController.searchWithQuery(query);
  } catch (err) {
    // 事件联动失败不影响聊天与来源面板
  }
}

function bindChatResultListener() {
  if (chatResultListenerBound) return;
  if (typeof window === 'undefined' || typeof window.addEventListener !== 'function') return;
  window.addEventListener('wtt:chat-result', handleChatResult);
  chatResultListenerBound = true;
}

function initOnlineSearchPanel() {
  bindChatResultListener();
  try {
    const panel = document.getElementById('source-evidence-panel');
    if (!panel) return;
    ensureOnlineSection(panel);
    if (typeof MutationObserver === 'undefined') return;
    // 007 离线面板在加载/刷新时会重写 panel.innerHTML，这里把联网区节点重新挂回顶部
    const observer = new MutationObserver(() => {
      ensureOnlineSection(panel);
    });
    observer.observe(panel, { childList: true });
  } catch (err) {
    // 联网区挂载失败不影响 007 离线来源面板
  }
}

if (typeof document !== 'undefined' && typeof window !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initOnlineSearchPanel, { once: true });
  } else {
    initOnlineSearchPanel();
  }
}

/* ==========================================================================
 * 009 信源反馈（防茧房）：纯函数、反馈控件与「我的信源偏好」区块
 * 以下为纯追加，不改变 007/008 既有逻辑与导出。
 * 注意：本节全部使用函数声明（不使用模块级 const/let），避免 initSourceEvidencePanel
 * 在模块求值早期被同步调用时访问未初始化绑定（TDZ）。
 * ========================================================================== */

export function sourceKeyFromCitation(citation) {
  const c = citation && typeof citation === 'object' ? citation : {};
  const url = c.source_url;
  if (typeof url === 'string' && url.trim()) {
    try {
      const parsed = new URL(url.trim());
      const protocol = String(parsed.protocol || '').toLowerCase();
      if ((protocol === 'http:' || protocol === 'https:') && parsed.hostname) {
        let host = String(parsed.hostname).toLowerCase();
        if (host.indexOf('www.') === 0) host = host.slice(4);
        if (host) return 'domain:' + host;
      }
    } catch (err) {
      // 非法 URL 走 fallback 键
    }
  }
  return (
    'kind:' +
    String(c.source_kind || '').trim() +
    ':' +
    String(c.source_name || '').trim()
  );
}

export function sortCitationsByWeight(citations, weightByEvidenceId) {
  const list = Array.isArray(citations) ? citations : [];
  const weightOf = (c) => {
    if (typeof weightByEvidenceId === 'function') {
      const w = Number(weightByEvidenceId(c));
      return isFinite(w) ? w : 1;
    }
    if (weightByEvidenceId && typeof weightByEvidenceId === 'object' && c) {
      const raw = weightByEvidenceId[c.evidence_id];
      if (raw === null || raw === undefined) return 1;
      const w = Number(raw);
      return isFinite(w) ? w : 1;
    }
    return 1;
  };
  return list
    .map((c, i) => [c, i])
    .sort((a, b) => {
      const wa = weightOf(a[0]);
      const wb = weightOf(b[0]);
      if (wb !== wa) return wb - wa;
      return a[1] - b[1];
    })
    .map((pair) => pair[0]);
}

export function preferenceLabel(weight) {
  const w = Number(weight);
  if (!isFinite(w)) return '';
  if (Math.abs(w - 1) < 1e-9) return '';
  if (w > 1) return '偏好提升（权重 ' + w.toFixed(2) + '）';
  return '偏好降低（权重 ' + w.toFixed(2) + '）';
}

export function timeBasisLabel(basis) {
  if (basis === null || basis === undefined) return '';
  const key = String(basis);
  if (Object.prototype.hasOwnProperty.call(TIME_BASIS_LABELS, key)) {
    return TIME_BASIS_LABELS[key];
  }
  return '';
}

export function onlineTimeLabel(citation) {
  const c = citation && typeof citation === 'object' ? citation : {};
  const hasValue = (v) => v !== null && v !== undefined && String(v).trim() !== '';
  if (hasValue(c.published_date)) return '发布时间';
  if (hasValue(c.retrieved_at)) return '检索时间';
  return '';
}

export function renderFeedbackControls(citation, item) {
  const c = citation && typeof citation === 'object' ? citation : {};
  const it = item && typeof item === 'object' ? item : {};
  const sk = it.source_key ? String(it.source_key) : sourceKeyFromCitation(c);
  const value = it.value === 'up' || it.value === 'down' ? it.value : 'none';
  const escKey = escapeHtml(sk);
  let pref = '';
  if (typeof it.preference_label === 'string' && it.preference_label) {
    pref = it.preference_label;
  } else if (it.weight !== null && it.weight !== undefined && isFinite(Number(it.weight))) {
    pref = preferenceLabel(it.weight);
  }
  const parts = [];
  parts.push(`<div class="ev-fb-actions" data-source-key="${escKey}">`);
  parts.push(
    `<button type="button" class="ev-fb-btn${value === 'up' ? ' ev-fb-active' : ''}" data-fb-action="up" data-source-key="${escKey}">有用</button>`,
  );
  parts.push(
    `<button type="button" class="ev-fb-btn${value === 'down' ? ' ev-fb-active' : ''}" data-fb-action="down" data-source-key="${escKey}">不靠谱</button>`,
  );
  parts.push(
    `<button type="button" class="ev-fb-btn" data-fb-action="clear" data-source-key="${escKey}">撤销反馈</button>`,
  );
  if (pref) {
    parts.push(`<span class="ev-pref-label">${escapeHtml(pref)}</span>`);
  }
  parts.push('</div>');
  return parts.join('');
}

function getAnonFeedbackId() {
  const key = 'wtt_feedback_anon_id';
  try {
    if (typeof localStorage !== 'undefined') {
      const existing = localStorage.getItem(key);
      if (existing && /^[A-Za-z0-9_-]{8,64}$/.test(existing)) return existing;
    }
  } catch (err) {
    // 读取 localStorage 失败时退回临时 id
  }
  let id = '';
  try {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
      id = crypto.randomUUID();
    }
  } catch (err) {
    // 忽略
  }
  if (!id) {
    id = 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
      const r = (Math.random() * 16) | 0;
      const v = ch === 'x' ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }
  try {
    if (typeof localStorage !== 'undefined') localStorage.setItem(key, id);
  } catch (err) {
    // 忽略
  }
  return id;
}

function fetchFeedbackList() {
  try {
    return fetch('/api/evidence/feedback', {
      method: 'GET',
      credentials: 'include',
      headers: { 'X-Feedback-Anon-Id': getAnonFeedbackId() },
    })
      .then((res) => (res && res.ok ? res.json() : null))
      .catch(() => null);
  } catch (err) {
    return Promise.resolve(null);
  }
}

function fetchPriorities() {
  try {
    return fetch('/api/evidence/priorities?limit=200', {
      method: 'GET',
      credentials: 'include',
      headers: { 'X-Feedback-Anon-Id': getAnonFeedbackId() },
    })
      .then((res) => (res && res.ok ? res.json() : null))
      .catch(() => null);
  } catch (err) {
    return Promise.resolve(null);
  }
}

function postFeedbackAction(url, payload) {
  try {
    fetch(url, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        'X-Feedback-Anon-Id': getAnonFeedbackId(),
      },
      body: JSON.stringify(payload || {}),
    })
      .then((res) => (res && res.ok ? res : null))
      .then((res) => {
        if (!res) return;
        initSourceEvidencePanel();
      })
      .catch(() => {});
  } catch (err) {
    // 反馈写入失败不影响来源面板
  }
}

function buildFeedbackBySource(items, groups) {
  const map = {};
  const list = Array.isArray(items) ? items : [];
  list.forEach((item) => {
    if (!item || !item.source_key) return;
    const sk = String(item.source_key);
    const dim = item.dimension ? String(item.dimension) : '*';
    map[sk + '|' + dim] = item;
    if (dim === '*') map[sk] = item;
  });
  const groupList = Array.isArray(groups) ? groups : [];
  groupList.forEach((g) => {
    if (!g) return;
    const citations = Array.isArray(g.citations) ? g.citations : [];
    citations.forEach((c) => {
      const sk = sourceKeyFromCitation(c);
      const dim = (c && c.dimension) || g.dimension || '';
      if (!map[sk + '|' + dim] && !map[sk]) {
        map[sk + '|' + dim] = { source_key: sk, value: 'none', weight: 1, preference_label: '' };
      }
    });
  });
  return map;
}

function renderFeedbackSummary(items) {
  const list = Array.isArray(items) ? items : [];
  const dirLabels = { up: '我标记为有用', down: '我标记为不靠谱' };
  const parts = [];
  parts.push('<div class="ev-feedback-summary">');
  parts.push('<div class="ev-feedback-summary-head">');
  parts.push('<span class="ev-feedback-summary-title">我的信源偏好</span>');
  if (list.length > 0) {
    parts.push(
      '<button type="button" class="ev-fb-btn ev-fb-reset-all" data-fb-reset-all="1">重置全部</button>',
    );
  }
  parts.push('</div>');
  if (list.length === 0) {
    parts.push('<div class="ev-feedback-empty">暂无信源偏好标记</div>');
  } else {
    list.forEach((item) => {
      if (!item || typeof item !== 'object') return;
      const sk = item.source_key ? String(item.source_key) : '';
      const val = item.value ? String(item.value) : '';
      const dirLabel = dirLabels[val] || '';
      let pref = '';
      if (typeof item.preference_label === 'string' && item.preference_label) {
        pref = item.preference_label;
      } else if (
        item.weight !== null &&
        item.weight !== undefined &&
        isFinite(Number(item.weight))
      ) {
        pref = preferenceLabel(item.weight);
      }
      const reason = item.reason_label ? String(item.reason_label) : '';
      parts.push('<div class="ev-feedback-row">');
      parts.push(`<span class="ev-feedback-source">${escapeHtml(sk)}</span>`);
      if (dirLabel) {
        parts.push(`<span class="ev-feedback-dir">${escapeHtml(dirLabel)}</span>`);
      }
      if (pref) {
        parts.push(`<span class="ev-pref-label">${escapeHtml(pref)}</span>`);
      }
      if (reason) {
        parts.push(`<span class="ev-feedback-reason">${escapeHtml(reason)}</span>`);
      }
      parts.push(
        `<button type="button" class="ev-fb-btn ev-fb-reset-item" data-fb-reset-source="${escapeHtml(sk)}">重置此项</button>`,
      );
      parts.push('</div>');
    });
  }
  parts.push('</div>');
  return parts.join('');
}

/* ==========================================================================
 * 014 I3-B（反馈 56）：消息内行内编号引用 + <details> 可展开来源卡
 * 纯追加：复用既有 renderCitation / renderDimensionGroup，不改旧导出。
 * 独立「来源与交叉验证」侧栏面板已从 chat.html 移除，来源改随 AI 回复呈现。
 * ========================================================================== */

/**
 * 聊天响应带来源时，渲染消息内行内编号引用与可展开来源卡。
 * 接受两种来源形状（均为 additive 可选字段，缺失即无来源）：
 *   - citations：扁平引用数组，逐条编号 [1]、[2]…，每卡一个 <details>；
 *   - citation_groups / evidence_groups：维度分组，复用 renderDimensionGroup，
 *     冲突/分歧双方并列可见（沿用其 ev-conflict-note 提示），整组一个 <details>。
 * 所有动态文本经 escapeHtml / safeUrl（由既有渲染函数保证）。
 * @param {object|null} payload 聊天响应（或仅含来源字段的对象）
 * @returns {string} HTML；无来源时返回空串（不渲染空引用区）
 */
export function renderInlineSourceCitations(payload) {
  const p = payload && typeof payload === 'object' ? payload : {};
  const citations = Array.isArray(p.citations) ? p.citations.filter(Boolean) : [];
  const rawGroups = Array.isArray(p.citation_groups) ? p.citation_groups
    : (Array.isArray(p.evidence_groups) ? p.evidence_groups : []);
  const groups = rawGroups.filter(Boolean);
  if (citations.length === 0 && groups.length === 0) return '';

  const cards = [];
  let n = 0;
  for (const c of citations) {
    n += 1;
    cards.push(
      '<details class="ev-inline-source-card">'
      + `<summary><span class="ev-inline-index">[${n}]</span> ${escapeHtml(c.source_name)}</summary>`
      + renderCitation(c)
      + '</details>',
    );
  }
  for (const g of groups) {
    n += 1;
    const label = [g.city, g.name].filter(Boolean).join(' · ')
      || g.dimension_label || g.dimension || '来源分组';
    cards.push(
      '<details class="ev-inline-source-card ev-inline-source-group">'
      + `<summary><span class="ev-inline-index">[${n}]</span> ${escapeHtml(label)}</summary>`
      + renderDimensionGroup(g)
      + '</details>',
    );
  }
  return (
    '<details class="ev-inline-sources">'
    + `<summary>来源与交叉验证（${n}）</summary>`
    + `<div class="ev-inline-source-list">${cards.join('')}</div>`
    + '</details>'
  );
}

function bindFeedbackDelegation(panel) {
  if (!panel || panel.__evFbDelegationBound) return;
  panel.__evFbDelegationBound = true;
  panel.addEventListener('click', (event) => {
    try {
      const target = event && event.target;
      if (!target || typeof target.closest !== 'function') return;
      const actionBtn = target.closest('[data-fb-action]');
      if (actionBtn) {
        const action = String(actionBtn.getAttribute('data-fb-action') || '');
        if (action !== 'up' && action !== 'down' && action !== 'clear') return;
        const container = actionBtn.closest('.ev-fb-actions') || actionBtn;
        const sourceKey = String(
          container.getAttribute('data-source-key') ||
            actionBtn.getAttribute('data-source-key') ||
            '',
        );
        if (!sourceKey) return;
        let currentValue = 'none';
        const activeBtn = container.querySelector
          ? container.querySelector('[data-fb-action].ev-fb-active')
          : null;
        if (activeBtn) {
          const activeAction = String(activeBtn.getAttribute('data-fb-action') || '');
          if (activeAction === 'up' || activeAction === 'down') currentValue = activeAction;
        }
        const value = action === 'clear' ? 'clear' : action === currentValue ? 'clear' : action;
        postFeedbackAction('/api/evidence/feedback', {
          source_key: sourceKey,
          value: value,
          reason: '',
        });
        return;
      }
      const resetSourceBtn = target.closest('[data-fb-reset-source]');
      if (resetSourceBtn) {
        const sk = String(resetSourceBtn.getAttribute('data-fb-reset-source') || '');
        postFeedbackAction('/api/evidence/feedback/reset', sk ? { source_key: sk } : {});
        return;
      }
      const resetAllBtn = target.closest('[data-fb-reset-all]');
      if (resetAllBtn) {
        postFeedbackAction('/api/evidence/feedback/reset', {});
      }
    } catch (err) {
      // 反馈交互失败不影响来源面板
    }
  });
}
