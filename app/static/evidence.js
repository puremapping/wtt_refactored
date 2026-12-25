/**
 * 来源与交叉验证面板（普通 script IIFE 版本，与 web/src/evidence.js 行为一致）
 * 契约：K4 / K6。所有动态文本经 escapeHtml，链接经 safeUrl。
 */
(function () {
  'use strict';

  var EVIDENCE_ENDPOINT = '/api/evidence';

  var STATUS_LABELS = {
    consistent: '来源一致',
    conflicting: '客观事实冲突',
    divergent_opinion: '主观观点分歧',
    single_source: '单一来源',
    empty: '暂无证据',
  };

  var TIME_BASIS_LABELS = {
    published: '发布时间',
    collected: '采集整理时间',
    effective: '生效时间',
  };

  var EVIDENCE_TYPE_LABELS = {
    objective: '客观事实',
    subjective: '主观观点',
  };

  var CREDIBILITY_LABELS = {
    high: '高',
    medium: '中',
    low: '低',
  };

  function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeUrl(url, isDemo) {
    if (typeof url !== 'string') return '';
    var s = url.trim();
    if (!s) return '';
    if (/[\s\u0000-\u001F\u007F]/.test(s)) return '';
    var lower = s.toLowerCase();
    if (lower.indexOf('http://') === 0 || lower.indexOf('https://') === 0) return s;
    return '';
  }

  function statusLabel(status) {
    if (Object.prototype.hasOwnProperty.call(STATUS_LABELS, status)) {
      return STATUS_LABELS[status];
    }
    return String(status || '');
  }

  function statusBadgeClass(status) {
    var clean = String(status || '').replace(/[^a-z_]/g, '');
    return 'ev-' + clean;
  }

  function renderCitation(citation, feedbackItem) {
    var c = citation && typeof citation === 'object' ? citation : {};
    var parts = [];

    parts.push('<div class="ev-citation-head">');
    parts.push('<span class="ev-source-name">' + escapeHtml(c.source_name) + '</span>');
    if (c.is_demo === true) {
      parts.push('<span class="ev-demo-badge">演示</span>');
    }
    parts.push('</div>');

    parts.push('<div class="ev-citation-meta">');
    if (c.evidence_time) {
      parts.push('<span class="ev-time">' + escapeHtml(c.evidence_time) + '</span>');
    }
    var timeBasisText = TIME_BASIS_LABELS[c.time_basis] || (c.time_basis ? String(c.time_basis) : '');
    if (timeBasisText) {
      parts.push('<span class="ev-time-basis">' + escapeHtml(timeBasisText) + '</span>');
    }
    var typeText = EVIDENCE_TYPE_LABELS[c.evidence_type] || (c.evidence_type ? String(c.evidence_type) : '');
    if (typeText) {
      parts.push('<span class="ev-type">' + escapeHtml(typeText) + '</span>');
    }
    var credText = CREDIBILITY_LABELS[c.credibility] || (c.credibility ? String(c.credibility) : '');
    if (credText) {
      parts.push('<span class="ev-credibility">可信度：' + escapeHtml(credText) + '</span>');
    }
    parts.push('</div>');

    if (c.value_label) {
      parts.push('<div class="ev-value">' + escapeHtml(c.value_label) + '</div>');
    }
    if (c.summary) {
      parts.push('<div class="ev-summary">' + escapeHtml(c.summary) + '</div>');
    }

    var u = safeUrl(c.source_url, c.is_demo);
    if (u) {
      parts.push('<a href="' + escapeHtml(u) + '" target="_blank" rel="noopener noreferrer">出处链接</a>');
      if (c.source_ref) {
        parts.push('<span class="ev-source-ref">' + escapeHtml(c.source_ref) + '</span>');
      }
    } else if (c.source_ref) {
      parts.push('<div class="ev-source-ref">' + escapeHtml(c.source_ref) + '</div>');
    }

    if (feedbackItem !== null && feedbackItem !== undefined) {
      parts.push(renderFeedbackControls(c, feedbackItem));
    }
    return '<div class="ev-citation">' + parts.join('') + '</div>';
  }

  function renderDimensionGroup(group, options) {
    var g = group && typeof group === 'object' ? group : {};
    var parts = [];
    var baseCitations = Array.isArray(g.citations) ? g.citations : [];
    var opts = options && typeof options === 'object' ? options : null;
    var priorityList =
      opts && Array.isArray(opts.priorityCitations) && opts.priorityCitations.length > 0
        ? opts.priorityCitations
        : null;
    var citations = priorityList || baseCitations;
    var feedbackBySource =
      opts && opts.feedbackBySource && typeof opts.feedbackBySource === 'object'
        ? opts.feedbackBySource
        : null;

    parts.push('<div class="ev-group">');
    parts.push('<div class="ev-group-head">');
    if (g.city || g.name) {
      var place = [g.city, g.name]
        .filter(Boolean)
        .map(escapeHtml)
        .join(' · ');
      parts.push('<span class="ev-group-place">' + place + '</span>');
    }
    parts.push('<span class="ev-dimension-label">' + escapeHtml(g.dimension_label || g.dimension) + '</span>');
    parts.push('<span class="ev-badge ' + statusBadgeClass(g.status) + '">' + escapeHtml(statusLabel(g.status)) + '</span>');
    parts.push('</div>');

    var obj = g.objective;
    var sub = g.subjective;
    if (obj && sub && obj.status !== 'empty' && sub.status !== 'empty') {
      var objText = obj.status_label || statusLabel(obj.status);
      var subText = sub.status_label || statusLabel(sub.status);
      parts.push('<div class="ev-sub-labels">');
      parts.push('<span class="ev-sub-label ev-sub-objective">客观口径：' + escapeHtml(objText) + '</span>');
      parts.push('<span class="ev-sub-label ev-sub-subjective">主观口径：' + escapeHtml(subText) + '</span>');
      parts.push('</div>');
    }

    if (g.demo_only === true) {
      parts.push('<div class="ev-demo-note">仅演示数据</div>');
    }

    if (g.status === 'empty' || citations.length === 0) {
      parts.push('<div class="ev-empty-state">暂无来源记录（暂无证据）</div>');
    }

    if (citations.length > 0) {
      var rendered = citations
        .map(function (c) {
          if (!feedbackBySource) return renderCitation(c);
          var sk = sourceKeyFromCitation(c);
          var dim = (c && c.dimension) || g.dimension || '';
          var item = feedbackBySource[sk + '|' + dim] || feedbackBySource[sk] || null;
          return renderCitation(c, item);
        })
        .join('');
      parts.push('<div class="ev-citation-list">' + rendered + '</div>');
    }

    parts.push('</div>');
    return parts.join('');
  }

  function initSourceEvidencePanel() {
    try {
      var panel = document.getElementById('source-evidence-panel');
      if (!panel) return;

      bindFeedbackDelegation(panel);
      panel.innerHTML = '<div class="ev-loading">来源数据加载中…</div>';

      var evidenceReq = fetch('/api/evidence?limit=200', { method: 'GET', credentials: 'include' }).then(
        function (res) {
          if (!res.ok) {
            throw new Error('HTTP ' + res.status);
          }
          return res.json();
        }
      );

      Promise.all([evidenceReq, fetchFeedbackList(), fetchPriorities()])
        .then(function (results) {
          var data = results[0];
          var feedbackData = results[1];
          var prioritiesData = results[2];
          var allGroups = data && Array.isArray(data.groups) ? data.groups : [];
          var feedbackItems =
            feedbackData && Array.isArray(feedbackData.items) ? feedbackData.items : [];
          var hasFeedback = feedbackData !== null && feedbackData !== undefined;
          var priorityGroups =
            prioritiesData && Array.isArray(prioritiesData.groups) ? prioritiesData.groups : [];
          var priorityByKey = {};
          priorityGroups.forEach(function (pg) {
            if (!pg || typeof pg !== 'object') return;
            var key = [pg.city || '', pg.name || '', pg.dimension || ''].join('|');
            if (Array.isArray(pg.priority_citations)) {
              priorityByKey[key] = pg.priority_citations;
            }
          });
          var feedbackBySource = buildFeedbackBySource(feedbackItems, allGroups);

          var filterInput = document.createElement('input');
          filterInput.type = 'search';
          filterInput.className = 'ev-filter-input';
          filterInput.placeholder = '按城市或景点名筛选来源';
          var summaryBox = document.createElement('div');
          summaryBox.className = 'ev-feedback-summary-host';
          summaryBox.innerHTML = renderFeedbackSummary(feedbackItems);
          var listBox = document.createElement('div');
          listBox.className = 'ev-group-list';

          var renderOneGroup = function (g) {
            if (!g) return renderDimensionGroup(g);
            var key = [g.city || '', g.name || '', g.dimension || ''].join('|');
            var pc = priorityByKey[key];
            if (!pc && !hasFeedback) return renderDimensionGroup(g);
            var opts = {};
            if (pc) opts.priorityCitations = pc;
            if (hasFeedback) opts.feedbackBySource = feedbackBySource;
            return renderDimensionGroup(g, opts);
          };

          var renderFiltered = function () {
            var kw = filterInput.value.trim().toLowerCase();
            var filtered = kw
              ? allGroups.filter(function (g) {
                  var hay = [g && g.city, g && g.name, g && g.dimension_label]
                    .filter(Boolean)
                    .join(' ')
                    .toLowerCase();
                  return hay.indexOf(kw) !== -1;
                })
              : allGroups;
            listBox.innerHTML = filtered.length
              ? filtered.map(function (g) {
                  return renderOneGroup(g);
                }).join('')
              : '<div class="ev-empty-state">暂无来源记录</div>';
          };

          filterInput.addEventListener('input', renderFiltered);
          panel.innerHTML = '';
          panel.appendChild(filterInput);
          panel.appendChild(summaryBox);
          panel.appendChild(listBox);
          renderFiltered();
        })
        .catch(function (err) {
          var msg = err && err.message ? String(err.message) : '网络异常';
          panel.innerHTML = '<div class="ev-error">来源数据加载失败：' + escapeHtml(msg) + '</div>';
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

  var ONLINE_SEARCH_ENDPOINT = '/api/evidence/search';
  var ONLINE_IMPORT_ENDPOINT = '/api/evidence/online-import';

  var ONLINE_MAX_RESULTS = 5;

  var ONLINE_CREDIBILITY_LABELS = {
    high: '高可信',
    medium: '中可信',
    low: '低可信',
  };

  var ONLINE_IMPORT_INPUT_KEYS = [
    'title',
    'url',
    'snippet',
    'site_name',
    'published_date',
    'retrieved_at',
  ];

  function credibilityLabel(level) {
    if (level === null || level === undefined) return '';
    var key = String(level);
    if (Object.prototype.hasOwnProperty.call(ONLINE_CREDIBILITY_LABELS, key)) {
      return ONLINE_CREDIBILITY_LABELS[key];
    }
    return key;
  }

  function extractChatSearchQuery(detail) {
    var toolCalls =
      detail && typeof detail === 'object' && Array.isArray(detail.tool_calls)
        ? detail.tool_calls
        : [];
    for (var i = 0; i < toolCalls.length; i += 1) {
      var call = toolCalls[i];
      if (!call || typeof call !== 'object') continue;
      if (call.name !== 'web_search') continue;
      var args = call.args && typeof call.args === 'object' ? call.args : null;
      if (!args || typeof args.query !== 'string') continue;
      var q = args.query.trim();
      if (q) return q;
    }
    return '';
  }

  function formatOnlineTime(value) {
    if (value === null || value === undefined) return '';
    var s = String(value).trim();
    if (!s) return '';
    return s.replace('T', ' ');
  }

  function renderOnlineCitation(citation, index) {
    var c = citation && typeof citation === 'object' ? citation : {};
    var parts = [];

    parts.push('<div class="ev-online-citation">');

    parts.push('<div class="ev-online-citation-head">');
    if (typeof index === 'number' && index > 0) {
      parts.push('<span class="ev-online-index">' + escapeHtml(index) + '</span>');
    }
    parts.push('<span class="ev-online-title">' + escapeHtml(c.title) + '</span>');
    var credText = credibilityLabel(c.credibility);
    if (credText) {
      var credKey = String(c.credibility || '').replace(/[^a-z_]/g, '');
      parts.push(
        '<span class="ev-online-cred ev-online-cred-' + credKey + '">' + escapeHtml(credText) + '</span>'
      );
    }
    parts.push('</div>');

    parts.push('<div class="ev-online-meta">');
    if (c.site_name) {
      parts.push('<span class="ev-online-site">' + escapeHtml(c.site_name) + '</span>');
    }
    var retrieved = formatOnlineTime(c.retrieved_at);
    if (retrieved) {
      parts.push('<span class="ev-online-retrieved">检索于 ' + escapeHtml(retrieved) + '</span>');
    }
    var published =
      c.published_date === null || c.published_date === undefined
        ? ''
        : String(c.published_date).trim();
    if (published) {
      parts.push('<span class="ev-online-published">发布时间：' + escapeHtml(published) + '</span>');
    }
    parts.push('</div>');

    if (c.credibility_reason) {
      parts.push('<div class="ev-online-reason">可信度依据：' + escapeHtml(c.credibility_reason) + '</div>');
    }

    if (c.snippet) {
      parts.push('<div class="ev-online-snippet">' + escapeHtml(c.snippet) + '</div>');
    }

    var matches = Array.isArray(c.rule_matches) ? c.rule_matches : [];
    if (matches.length > 0) {
      var ruleParts = matches
        .map(function (m) {
          var mm = m && typeof m === 'object' ? m : {};
          var label = mm.dimension_label || mm.dimension || '';
          var value = mm.value_label || mm.value || '';
          if (!label && !value) return '';
          return '<span class="ev-online-rule">' + escapeHtml(label) + '：' + escapeHtml(value) + '</span>';
        })
        .filter(Boolean);
      if (ruleParts.length > 0) {
        parts.push('<div class="ev-online-rules">' + ruleParts.join('') + '</div>');
      }
    }

    var u = safeUrl(c.url);
    if (u) {
      parts.push(
        '<a class="ev-online-link" href="' +
          escapeHtml(u) +
          '" target="_blank" rel="noopener noreferrer">查看原文</a>'
      );
    }

    parts.push('</div>');
    return parts.join('');
  }

  function renderOnlineResults(resp) {
    var r = resp && typeof resp === 'object' ? resp : {};
    var parts = [];

    parts.push('<div class="ev-online-result">');

    if (r.ok === false) {
      var degraded = r.degraded && typeof r.degraded === 'object' ? r.degraded : {};
      var msg = degraded.message || '在线搜索暂时不可用，请稍后再试';
      parts.push('<div class="ev-online-degraded">' + escapeHtml(msg) + '</div>');
      parts.push('</div>');
      return parts.join('');
    }

    parts.push('<div class="ev-online-summary">');
    if (r.from_cache === true) {
      parts.push('<span class="ev-online-cache-badge">缓存结果</span>');
    }
    var retrieved = formatOnlineTime(r.retrieved_at);
    if (retrieved) {
      parts.push('<span class="ev-online-retrieved">检索于 ' + escapeHtml(retrieved) + '</span>');
    }
    parts.push('</div>');

    var citations = Array.isArray(r.citations) ? r.citations : [];
    if (citations.length === 0) {
      parts.push('<div class="ev-online-empty">本次未搜到相关公开来源</div>');
      parts.push('</div>');
      return parts.join('');
    }

    parts.push(
      '<div class="ev-online-citation-list">' +
        citations
          .map(function (c, i) {
            return renderOnlineCitation(c, i + 1);
          })
          .join('') +
        '</div>'
    );
    parts.push('</div>');
    return parts.join('');
  }

  function describeOnlineError(data, fallback) {
    var detail = data && typeof data === 'object' ? data.detail : null;
    if (typeof detail === 'string' && detail.trim()) return detail.trim();
    if (Array.isArray(detail) && detail.length > 0) {
      var text = detail
        .map(function (item) {
          if (item && typeof item === 'object') {
            var field = item.field ? String(item.field) : '';
            var msg = item.message ? String(item.message) : '';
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

  function toOnlineImportCitation(citation) {
    var src = citation && typeof citation === 'object' ? citation : {};
    var out = {};
    ONLINE_IMPORT_INPUT_KEYS.forEach(function (key) {
      var value = src[key];
      out[key] = value === null || value === undefined ? '' : String(value);
    });
    return out;
  }

  var onlineSectionNode = null;
  var onlineSearchController = null;
  var chatResultListenerBound = false;

  function buildOnlineSection() {
    var section = document.createElement('div');
    section.className = 'ev-online-section';

    var heading = document.createElement('div');
    heading.className = 'ev-online-heading';
    heading.textContent = '联网查最新来源';
    section.appendChild(heading);

    var hint = document.createElement('div');
    hint.className = 'ev-online-hint';
    hint.textContent = '仅在点击「联网搜索」后才会发起查询（不会自动搜索）。';
    section.appendChild(hint);

    var queryInput = document.createElement('input');
    queryInput.type = 'search';
    queryInput.className = 'ev-online-input ev-online-query';
    queryInput.placeholder = '查询关键词（如：宽窄巷子 门票 预约）';
    queryInput.maxLength = 200;
    section.appendChild(queryInput);

    var cityInput = document.createElement('input');
    cityInput.type = 'text';
    cityInput.className = 'ev-online-input ev-online-city';
    cityInput.placeholder = '城市（保存时必填，如：成都）';
    cityInput.maxLength = 30;
    section.appendChild(cityInput);

    var nameInput = document.createElement('input');
    nameInput.type = 'text';
    nameInput.className = 'ev-online-input ev-online-name';
    nameInput.placeholder = '景点/对象名（保存时必填，如：宽窄巷子）';
    nameInput.maxLength = 100;
    section.appendChild(nameInput);

    var refreshLabel = document.createElement('label');
    refreshLabel.className = 'ev-online-refresh';
    var refreshBox = document.createElement('input');
    refreshBox.type = 'checkbox';
    refreshBox.className = 'ev-online-refresh-box';
    refreshLabel.appendChild(refreshBox);
    refreshLabel.appendChild(document.createTextNode('强制刷新（忽略缓存）'));
    section.appendChild(refreshLabel);

    var actions = document.createElement('div');
    actions.className = 'ev-online-actions';
    var searchBtn = document.createElement('button');
    searchBtn.type = 'button';
    searchBtn.className = 'ev-online-btn ev-online-search-btn';
    searchBtn.textContent = '联网搜索';
    var saveBtn = document.createElement('button');
    saveBtn.type = 'button';
    saveBtn.className = 'ev-online-btn ev-online-save-btn';
    saveBtn.textContent = '保存可判定结论为证据';
    saveBtn.disabled = true;
    actions.appendChild(searchBtn);
    actions.appendChild(saveBtn);
    section.appendChild(actions);

    var statusBox = document.createElement('div');
    statusBox.className = 'ev-online-status';
    section.appendChild(statusBox);

    var resultsBox = document.createElement('div');
    resultsBox.className = 'ev-online-results';
    section.appendChild(resultsBox);

    var lastResponse = null;

    var setStatus = function (text, isError) {
      statusBox.textContent = text || '';
      statusBox.className = isError ? 'ev-online-status ev-online-status-error' : 'ev-online-status';
    };

    var currentCitations = function () {
      if (!lastResponse || lastResponse.ok !== true) return [];
      return Array.isArray(lastResponse.citations) ? lastResponse.citations : [];
    };

    var runSearch = function () {
      var q = queryInput.value.trim();
      if (!q) {
        setStatus('请先填写查询关键词', true);
        return;
      }
      var params = ['q=' + encodeURIComponent(q), 'max_results=' + ONLINE_MAX_RESULTS];
      if (refreshBox.checked) params.push('refresh=1');
      var url = ONLINE_SEARCH_ENDPOINT + '?' + params.join('&');

      setStatus('联网搜索中…', false);
      searchBtn.disabled = true;

      fetch(url, { method: 'GET', credentials: 'include' })
        .then(function (res) {
          return res
            .json()
            .catch(function () {
              return null;
            })
            .then(function (data) {
              return { res: res, data: data };
            });
        })
        .then(function (out) {
          var res = out.res;
          var data = out.data;
          if (!res.ok) {
            throw new Error(describeOnlineError(data, 'HTTP ' + res.status));
          }
          lastResponse = data && typeof data === 'object' ? data : null;
          resultsBox.innerHTML = renderOnlineResults(lastResponse);
          var citations = currentCitations();
          saveBtn.disabled = citations.length === 0;
          if (lastResponse && lastResponse.ok === false) {
            setStatus('在线搜索暂不可用', true);
          } else {
            setStatus(
              lastResponse && lastResponse.from_cache === true
                ? '已获取联网结果（缓存）'
                : '已获取联网结果',
              false
            );
          }
          searchBtn.disabled = false;
        })
        .catch(function (err) {
          lastResponse = null;
          resultsBox.innerHTML = '';
          saveBtn.disabled = true;
          setStatus(
            '联网搜索失败：' + (err && err.message ? String(err.message) : '网络异常'),
            true
          );
          searchBtn.disabled = false;
        });
    };

    var runSave = function () {
      var city = cityInput.value.trim();
      var name = nameInput.value.trim();
      if (!city || !name) {
        setStatus('保存前请先填写城市和对象名', true);
        return;
      }
      var citations = currentCitations();
      if (citations.length === 0) {
        setStatus('当前没有可保存的联网结果', true);
        return;
      }

      var payload = {
        city: city,
        name: name,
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
        .then(function (res) {
          return res
            .json()
            .catch(function () {
              return null;
            })
            .then(function (data) {
              return { res: res, data: data };
            });
        })
        .then(function (out) {
          var res = out.res;
          var data = out.data;
          if (!res.ok) {
            throw new Error(describeOnlineError(data, 'HTTP ' + res.status));
          }
          var r = data && typeof data === 'object' ? data : {};
          var num = function (v) {
            return typeof v === 'number' && isFinite(v) ? v : 0;
          };
          var summary =
            '已保存：生成 ' +
            num(r.count) +
            ' 条证据（新增 ' +
            num(r.inserted) +
            ' / 更新 ' +
            num(r.updated) +
            ' / 未变 ' +
            num(r.unchanged) +
            '），跳过未判定 ' +
            num(r.skipped_unmatched) +
            ' 条';
          setStatus(summary, false);
          saveBtn.disabled = currentCitations().length === 0;
          // 重新拉取 /api/evidence?limit=200 刷新交叉验证区（联网区节点由 MutationObserver 自动复位到顶部）
          initSourceEvidencePanel();
        })
        .catch(function (err) {
          setStatus('保存失败：' + (err && err.message ? String(err.message) : '网络异常'), true);
          saveBtn.disabled = currentCitations().length === 0;
        });
    };

    searchBtn.addEventListener('click', runSearch);
    saveBtn.addEventListener('click', runSave);
    queryInput.addEventListener('keydown', function (ev) {
      if (ev && ev.key === 'Enter') {
        ev.preventDefault();
        runSearch();
      }
    });

    onlineSearchController = {
      searchWithQuery: function (query) {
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
      var query = extractChatSearchQuery(event && event.detail);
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
      var panel = document.getElementById('source-evidence-panel');
      if (!panel) return;
      ensureOnlineSection(panel);
      if (typeof MutationObserver === 'undefined') return;
      // 007 离线面板在加载/刷新时会重写 panel.innerHTML，这里把联网区节点重新挂回顶部
      var observer = new MutationObserver(function () {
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
   * 注意：本节全部使用函数声明（不使用 IIFE 顶层 const/let），避免
   * initSourceEvidencePanel 在脚本求值早期被同步调用时访问未初始化绑定（TDZ）。
   * ========================================================================== */

  function sourceKeyFromCitation(citation) {
    var c = citation && typeof citation === 'object' ? citation : {};
    var url = c.source_url;
    if (typeof url === 'string' && url.trim()) {
      try {
        var parsed = new URL(url.trim());
        var protocol = String(parsed.protocol || '').toLowerCase();
        if ((protocol === 'http:' || protocol === 'https:') && parsed.hostname) {
          var host = String(parsed.hostname).toLowerCase();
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

  function sortCitationsByWeight(citations, weightByEvidenceId) {
    var list = Array.isArray(citations) ? citations : [];
    var weightOf = function (c) {
      if (typeof weightByEvidenceId === 'function') {
        var fw = Number(weightByEvidenceId(c));
        return isFinite(fw) ? fw : 1;
      }
      if (weightByEvidenceId && typeof weightByEvidenceId === 'object' && c) {
        var raw = weightByEvidenceId[c.evidence_id];
        if (raw === null || raw === undefined) return 1;
        var w = Number(raw);
        return isFinite(w) ? w : 1;
      }
      return 1;
    };
    return list
      .map(function (c, i) {
        return [c, i];
      })
      .sort(function (a, b) {
        var wa = weightOf(a[0]);
        var wb = weightOf(b[0]);
        if (wb !== wa) return wb - wa;
        return a[1] - b[1];
      })
      .map(function (pair) {
        return pair[0];
      });
  }

  function preferenceLabel(weight) {
    var w = Number(weight);
    if (!isFinite(w)) return '';
    if (Math.abs(w - 1) < 1e-9) return '';
    if (w > 1) return '偏好提升（权重 ' + w.toFixed(2) + '）';
    return '偏好降低（权重 ' + w.toFixed(2) + '）';
  }

  function timeBasisLabel(basis) {
    if (basis === null || basis === undefined) return '';
    var key = String(basis);
    if (Object.prototype.hasOwnProperty.call(TIME_BASIS_LABELS, key)) {
      return TIME_BASIS_LABELS[key];
    }
    return '';
  }

  function onlineTimeLabel(citation) {
    var c = citation && typeof citation === 'object' ? citation : {};
    var hasValue = function (v) {
      return v !== null && v !== undefined && String(v).trim() !== '';
    };
    if (hasValue(c.published_date)) return '发布时间';
    if (hasValue(c.retrieved_at)) return '检索时间';
    return '';
  }

  function renderFeedbackControls(citation, item) {
    var c = citation && typeof citation === 'object' ? citation : {};
    var it = item && typeof item === 'object' ? item : {};
    var sk = it.source_key ? String(it.source_key) : sourceKeyFromCitation(c);
    var value = it.value === 'up' || it.value === 'down' ? it.value : 'none';
    var escKey = escapeHtml(sk);
    var pref = '';
    if (typeof it.preference_label === 'string' && it.preference_label) {
      pref = it.preference_label;
    } else if (it.weight !== null && it.weight !== undefined && isFinite(Number(it.weight))) {
      pref = preferenceLabel(it.weight);
    }
    var parts = [];
    parts.push('<div class="ev-fb-actions" data-source-key="' + escKey + '">');
    parts.push(
      '<button type="button" class="ev-fb-btn' +
        (value === 'up' ? ' ev-fb-active' : '') +
        '" data-fb-action="up" data-source-key="' +
        escKey +
        '">有用</button>'
    );
    parts.push(
      '<button type="button" class="ev-fb-btn' +
        (value === 'down' ? ' ev-fb-active' : '') +
        '" data-fb-action="down" data-source-key="' +
        escKey +
        '">不靠谱</button>'
    );
    parts.push(
      '<button type="button" class="ev-fb-btn" data-fb-action="clear" data-source-key="' +
        escKey +
        '">撤销反馈</button>'
    );
    if (pref) {
      parts.push('<span class="ev-pref-label">' + escapeHtml(pref) + '</span>');
    }
    parts.push('</div>');
    return parts.join('');
  }

  function getAnonFeedbackId() {
    var key = 'wtt_feedback_anon_id';
    try {
      if (typeof localStorage !== 'undefined') {
        var existing = localStorage.getItem(key);
        if (existing && /^[A-Za-z0-9_-]{8,64}$/.test(existing)) return existing;
      }
    } catch (err) {
      // 读取 localStorage 失败时退回临时 id
    }
    var id = '';
    try {
      if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
        id = crypto.randomUUID();
      }
    } catch (err) {
      // 忽略
    }
    if (!id) {
      id = 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (ch) {
        var r = (Math.random() * 16) | 0;
        var v = ch === 'x' ? r : (r & 0x3) | 0x8;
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
        .then(function (res) {
          return res && res.ok ? res.json() : null;
        })
        .catch(function () {
          return null;
        });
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
        .then(function (res) {
          return res && res.ok ? res.json() : null;
        })
        .catch(function () {
          return null;
        });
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
        .then(function (res) {
          return res && res.ok ? res : null;
        })
        .then(function (res) {
          if (!res) return;
          initSourceEvidencePanel();
        })
        .catch(function () {});
    } catch (err) {
      // 反馈写入失败不影响来源面板
    }
  }

  function buildFeedbackBySource(items, groups) {
    var map = {};
    var list = Array.isArray(items) ? items : [];
    list.forEach(function (item) {
      if (!item || !item.source_key) return;
      var sk = String(item.source_key);
      var dim = item.dimension ? String(item.dimension) : '*';
      map[sk + '|' + dim] = item;
      if (dim === '*') map[sk] = item;
    });
    var groupList = Array.isArray(groups) ? groups : [];
    groupList.forEach(function (g) {
      if (!g) return;
      var citations = Array.isArray(g.citations) ? g.citations : [];
      citations.forEach(function (c) {
        var sk = sourceKeyFromCitation(c);
        var dim = (c && c.dimension) || g.dimension || '';
        if (!map[sk + '|' + dim] && !map[sk]) {
          map[sk + '|' + dim] = {
            source_key: sk,
            value: 'none',
            weight: 1,
            preference_label: '',
          };
        }
      });
    });
    return map;
  }

  function renderFeedbackSummary(items) {
    var list = Array.isArray(items) ? items : [];
    var dirLabels = { up: '我标记为有用', down: '我标记为不靠谱' };
    var parts = [];
    parts.push('<div class="ev-feedback-summary">');
    parts.push('<div class="ev-feedback-summary-head">');
    parts.push('<span class="ev-feedback-summary-title">我的信源偏好</span>');
    if (list.length > 0) {
      parts.push(
        '<button type="button" class="ev-fb-btn ev-fb-reset-all" data-fb-reset-all="1">重置全部</button>'
      );
    }
    parts.push('</div>');
    if (list.length === 0) {
      parts.push('<div class="ev-feedback-empty">暂无信源偏好标记</div>');
    } else {
      list.forEach(function (item) {
        if (!item || typeof item !== 'object') return;
        var sk = item.source_key ? String(item.source_key) : '';
        var val = item.value ? String(item.value) : '';
        var dirLabel = dirLabels[val] || '';
        var pref = '';
        if (typeof item.preference_label === 'string' && item.preference_label) {
          pref = item.preference_label;
        } else if (
          item.weight !== null &&
          item.weight !== undefined &&
          isFinite(Number(item.weight))
        ) {
          pref = preferenceLabel(item.weight);
        }
        var reason = item.reason_label ? String(item.reason_label) : '';
        parts.push('<div class="ev-feedback-row">');
        parts.push('<span class="ev-feedback-source">' + escapeHtml(sk) + '</span>');
        if (dirLabel) {
          parts.push('<span class="ev-feedback-dir">' + escapeHtml(dirLabel) + '</span>');
        }
        if (pref) {
          parts.push('<span class="ev-pref-label">' + escapeHtml(pref) + '</span>');
        }
        if (reason) {
          parts.push('<span class="ev-feedback-reason">' + escapeHtml(reason) + '</span>');
        }
        parts.push(
          '<button type="button" class="ev-fb-btn ev-fb-reset-item" data-fb-reset-source="' +
            escapeHtml(sk) +
            '">重置此项</button>'
        );
        parts.push('</div>');
      });
    }
    parts.push('</div>');
    return parts.join('');
  }

  function bindFeedbackDelegation(panel) {
    if (!panel || panel.__evFbDelegationBound) return;
    panel.__evFbDelegationBound = true;
    panel.addEventListener('click', function (event) {
      try {
        var target = event && event.target;
        if (!target || typeof target.closest !== 'function') return;
        var actionBtn = target.closest('[data-fb-action]');
        if (actionBtn) {
          var action = String(actionBtn.getAttribute('data-fb-action') || '');
          if (action !== 'up' && action !== 'down' && action !== 'clear') return;
          var container = actionBtn.closest('.ev-fb-actions') || actionBtn;
          var sourceKey = String(
            container.getAttribute('data-source-key') ||
              actionBtn.getAttribute('data-source-key') ||
              ''
          );
          if (!sourceKey) return;
          var currentValue = 'none';
          var activeBtn = container.querySelector
            ? container.querySelector('[data-fb-action].ev-fb-active')
            : null;
          if (activeBtn) {
            var activeAction = String(activeBtn.getAttribute('data-fb-action') || '');
            if (activeAction === 'up' || activeAction === 'down') currentValue = activeAction;
          }
          var value = action === 'clear' ? 'clear' : action === currentValue ? 'clear' : action;
          postFeedbackAction('/api/evidence/feedback', {
            source_key: sourceKey,
            value: value,
            reason: '',
          });
          return;
        }
        var resetSourceBtn = target.closest('[data-fb-reset-source]');
        if (resetSourceBtn) {
          var sk = String(resetSourceBtn.getAttribute('data-fb-reset-source') || '');
          postFeedbackAction('/api/evidence/feedback/reset', sk ? { source_key: sk } : {});
          return;
        }
        var resetAllBtn = target.closest('[data-fb-reset-all]');
        if (resetAllBtn) {
          postFeedbackAction('/api/evidence/feedback/reset', {});
        }
      } catch (err) {
        // 反馈交互失败不影响来源面板
      }
    });
  }
})();
