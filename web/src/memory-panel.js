/* 长期记忆与偏好候选面板
 * 契约：specs/010-memory-candidates/data-model.md §7.1–§7.3、contracts K6
 * 纯函数与 DOM 挂载分离：模块顶层不访问 document / fetch，Node import 零副作用。
 */

const FIELD_LABELS = {
  pace: '节奏偏好',
  companions: '常用同伴',
  interests: '兴趣点',
  avoid: '避免项',
};

const ESC_MAP = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
};

export function escapeHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value).replace(/[&<>"']/g, (ch) => ESC_MAP[ch]);
}

export function memoryFieldLabel(field) {
  if (Object.prototype.hasOwnProperty.call(FIELD_LABELS, field)) {
    return FIELD_LABELS[field];
  }
  return String(field || '');
}

function itemValueText(item) {
  if (item.value_text !== undefined && item.value_text !== null && item.value_text !== '') {
    return String(item.value_text);
  }
  if (Array.isArray(item.value)) return item.value.map((v) => String(v ?? '')).join('、');
  return item.value === undefined || item.value === null ? '' : String(item.value);
}

export function formatProvenance(item, isMemory) {
  if (!item || typeof item !== 'object') return '来源未知';
  const sid = (isMemory || item.source_session_id) ? item.source_session_id : item.session_id;
  const ts = item.updated_at || item.created_at || '';
  const evidence = item.evidence !== undefined && item.evidence !== null ? String(item.evidence).trim() : '';
  const parts = [];
  if (sid) parts.push('来自会话 ' + String(sid));
  if (ts) parts.push(String(ts));
  if (evidence) parts.push('依据：' + evidence);
  return parts.length ? parts.join(' · ') : '来源未知';
}

export function renderMemoryItem(item) {
  const obj = item && typeof item === 'object' ? item : {};
  const id = escapeHtml(obj.id);
  const field = escapeHtml(obj.field);
  const label = escapeHtml(obj.field_label || memoryFieldLabel(obj.field));
  const text = escapeHtml(itemValueText(obj));
  const prov = escapeHtml(formatProvenance(obj, true));
  return `<div class="ltm-item" data-field="${field}">
    <div class="ltm-item-head"><b class="ltm-field">${label}</b><span class="ltm-value">${text}</span></div>
    <div class="ltm-meta dim">${prov}</div>
    <div class="ltm-actions">
      <input type="text" class="ltm-edit-input" data-mem-input="${id}" value="${text}" maxlength="200" placeholder="列表字段用逗号分隔">
      <button type="button" data-mem-edit="1" data-mem-id="${id}">编辑</button>
      <button type="button" data-mem-del="1" data-mem-id="${id}">删除</button>
    </div>
  </div>`;
}

export function renderCandidateItem(item) {
  const obj = item && typeof item === 'object' ? item : {};
  const id = escapeHtml(obj.id);
  const field = escapeHtml(obj.field);
  const label = escapeHtml(obj.field_label || memoryFieldLabel(obj.field));
  const text = escapeHtml(itemValueText(obj));
  const kindBadge = obj.kind === 'update' ? '<span class="ltm-kind">更新偏好</span>' : '';
  const prov = escapeHtml(formatProvenance(obj, false));
  return `<div class="ltm-cand" data-field="${field}" data-orig-value="${text}">
    <div class="ltm-item-head"><b class="ltm-field">${label}</b>${kindBadge}</div>
    <div class="ltm-value-row"><span class="ltm-value">${text}</span></div>
    <div class="ltm-meta dim">${prov}</div>
    <div class="ltm-actions">
      <input type="text" class="ltm-cand-input" value="${text}" maxlength="200" placeholder="列表字段用逗号分隔">
      <button type="button" data-cand-act="confirm" data-cand-id="${id}">记住</button>
      <button type="button" data-cand-act="reject" data-cand-id="${id}">不用了</button>
    </div>
  </div>`;
}

export function parseMemoryInputValue(field, text) {
  const raw = text === undefined || text === null ? '' : String(text);
  if (field === 'interests' || field === 'avoid') {
    return raw.split(/[,，、]/).map((part) => part.trim()).filter(Boolean);
  }
  return raw.trim();
}

if (typeof document !== 'undefined') {
  const pane = document.getElementById('pane-longterm');
  if (pane && pane.dataset.ltmBound !== '1') {
    pane.dataset.ltmBound = '1';

    const msgEl = document.getElementById('ltm-msg');
    const listEl = document.getElementById('ltm-list');
    const candEl = document.getElementById('ltm-candidates');
    const sessionInput = document.getElementById('ltm-session-input');
    const btnExtract = document.getElementById('ltm-btn-extract');
    const btnRefresh = document.getElementById('ltm-btn-refresh');

    function setMsg(text) {
      if (msgEl) msgEl.textContent = text || '';
    }

    function clearLists() {
      if (listEl) listEl.innerHTML = '';
      if (candEl) candEl.innerHTML = '';
    }

    function handleError(err) {
      if (err && err.status === 401) {
        setMsg('请先登录');
        clearLists();
        return;
      }
      setMsg((err && (err.detail || err.message)) || '请求失败');
    }

    async function api(url, opts = {}) {
      const options = Object.assign({ credentials: 'include' }, opts);
      options.headers = Object.assign({}, opts.headers || {});
      if (options.body !== undefined && options.body !== null && typeof options.body !== 'string') {
        options.headers['Content-Type'] = 'application/json';
        options.body = JSON.stringify(options.body);
      }
      const res = await fetch(url, options);
      let data = {};
      try {
        data = await res.json();
      } catch (_) {
        data = {};
      }
      if (!res.ok) {
        const detail = data && data.detail !== undefined ? data.detail : (data && data.error);
        const err = new Error(detail !== undefined ? String(detail) : `请求失败 (${res.status})`);
        err.status = res.status;
        err.detail = detail !== undefined ? String(detail) : '';
        throw err;
      }
      return data || {};
    }

    function renderMemories(items) {
      if (!listEl) return;
      listEl.innerHTML = items && items.length
        ? items.map(renderMemoryItem).join('')
        : '<div class="ltm-empty dim">暂无已记住的长期记忆</div>';
    }

    function renderCandidates(items) {
      if (!candEl) return;
      candEl.innerHTML = items && items.length
        ? items.map(renderCandidateItem).join('')
        : '<div class="ltm-empty dim">暂无待确认的偏好候选</div>';
    }

    async function refreshAll() {
      try {
        const [memData, candData] = await Promise.all([
          api('/api/memories'),
          api('/api/memories/candidates'),
        ]);
        renderMemories(memData.items || []);
        renderCandidates(candData.items || []);
        setMsg('');
        return true;
      } catch (err) {
        handleError(err);
        return false;
      }
    }

    const tabBtn = document.querySelector('.me-tab[data-pane="longterm"]');
    if (tabBtn) {
      tabBtn.addEventListener('click', () => {
        refreshAll();
      });
    }

    if (btnExtract) {
      btnExtract.addEventListener('click', async () => {
        const sessionId = sessionInput ? sessionInput.value.trim() : '';
        if (!sessionId) {
          setMsg('请先输入会话 ID');
          return;
        }
        btnExtract.disabled = true;
        try {
          const data = await api('/api/memories/candidates', {
            method: 'POST',
            body: { session_id: sessionId },
          });
          renderCandidates(data.items || []);
          await refreshAll();
        } catch (err) {
          handleError(err);
        } finally {
          btnExtract.disabled = false;
        }
      });
    }

    if (btnRefresh) {
      btnRefresh.addEventListener('click', () => {
        refreshAll();
      });
    }

    pane.addEventListener('click', async (e) => {
      const origin = e.target;
      if (!origin || typeof origin.closest !== 'function') return;

      const clearBtn = origin.closest('#ltm-btn-clear-all');
      if (clearBtn && pane.contains(clearBtn)) {
        try {
          await api('/api/memories', { method: 'DELETE' });
          await refreshAll();
        } catch (err) {
          handleError(err);
        }
        return;
      }

      const candBtn = origin.closest('[data-cand-act]');
      if (candBtn && pane.contains(candBtn)) {
        const cid = candBtn.getAttribute('data-cand-id') || '';
        const act = candBtn.getAttribute('data-cand-act') || '';
        const row = candBtn.closest('.ltm-cand');
        const field = row ? (row.getAttribute('data-field') || '') : '';
        const input = row ? row.querySelector('.ltm-cand-input') : null;
        const origValue = row ? (row.getAttribute('data-orig-value') || '') : '';
        const body = { action: act };
        if (act === 'confirm' && input) {
          const text = input.value.trim();
          if (text !== origValue.trim()) {
            body.value = parseMemoryInputValue(field, input.value);
          }
        }
        try {
          await api('/api/memories/candidates/' + encodeURIComponent(cid), {
            method: 'POST',
            body,
          });
          await refreshAll();
        } catch (err) {
          handleError(err);
        }
        return;
      }

      const editBtn = origin.closest('[data-mem-edit]');
      if (editBtn && pane.contains(editBtn)) {
        const mid = editBtn.getAttribute('data-mem-id') || '';
        const row = editBtn.closest('.ltm-item');
        const field = row ? (row.getAttribute('data-field') || '') : '';
        const input = row ? row.querySelector('.ltm-edit-input') : null;
        const text = input ? input.value : '';
        try {
          await api('/api/memories/' + encodeURIComponent(mid), {
            method: 'PUT',
            body: { value: parseMemoryInputValue(field, text) },
          });
          await refreshAll();
        } catch (err) {
          handleError(err);
        }
        return;
      }

      const delBtn = origin.closest('[data-mem-del]');
      if (delBtn && pane.contains(delBtn)) {
        const mid = delBtn.getAttribute('data-mem-id') || '';
        try {
          await api('/api/memories/' + encodeURIComponent(mid), { method: 'DELETE' });
          await refreshAll();
        } catch (err) {
          handleError(err);
        }
      }
    });
  }
}
