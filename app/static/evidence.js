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

  function renderCitation(citation) {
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

    return '<div class="ev-citation">' + parts.join('') + '</div>';
  }

  function renderDimensionGroup(group) {
    var g = group && typeof group === 'object' ? group : {};
    var parts = [];
    var citations = Array.isArray(g.citations) ? g.citations : [];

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
      parts.push(
        '<div class="ev-citation-list">' +
          citations.map(renderCitation).join('') +
          '</div>'
      );
    }

    parts.push('</div>');
    return parts.join('');
  }

  function initSourceEvidencePanel() {
    try {
      var panel = document.getElementById('source-evidence-panel');
      if (!panel) return;

      panel.innerHTML = '<div class="ev-loading">来源数据加载中…</div>';

      fetch('/api/evidence?limit=200', { method: 'GET', credentials: 'include' })
        .then(function (res) {
          if (!res.ok) {
            throw new Error('HTTP ' + res.status);
          }
          return res.json();
        })
        .then(function (data) {
          var allGroups = data && Array.isArray(data.groups) ? data.groups : [];
          var filterInput = document.createElement('input');
          filterInput.type = 'search';
          filterInput.className = 'ev-filter-input';
          filterInput.placeholder = '按城市或景点名筛选来源';
          var listBox = document.createElement('div');
          listBox.className = 'ev-group-list';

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
              ? filtered.map(renderDimensionGroup).join('')
              : '<div class="ev-empty-state">暂无来源记录</div>';
          };

          filterInput.addEventListener('input', renderFiltered);
          panel.innerHTML = '';
          panel.appendChild(filterInput);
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
})();
