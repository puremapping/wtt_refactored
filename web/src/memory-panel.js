/* 长期记忆与偏好候选面板
 * 契约：specs/010-memory-candidates/data-model.md §7.1–§7.3、contracts K6
 *       specs/010-memory-candidates/dispatches/AUTO-2-frontend.md（自动展示 + 自动提取开关）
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

// 画像文档默认标题。必须声明在下方顶层自挂载块之前：
// 该块在模块求值期同步调用 mountProfilePanel（真实 me.html 的 <script type=module>
// 路径 pane 已存在），声明放在块之后会让 mountProfilePanel 访问到 TDZ 里的本常量。
const PROFILE_DOC_DEFAULT_TITLE = '旅行画像';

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

// 页面适配器（app.js）托管本模块时置 __WTT_MEMORY_PANEL_HOSTED__ = true：
// 跳过下方顶层自挂载副作用（清单/开关自动加载、画像宿主创建），改由
// mountProfilePanel 按页面宿主挂载；真实 me.html 直接 <script type=module>
// 加载本模块时无此标记，自挂载照常执行。
const HOSTED_BY_PAGE_ADAPTER = typeof globalThis !== 'undefined'
  && globalThis.__WTT_MEMORY_PANEL_HOSTED__ === true;

if (typeof document !== 'undefined' && !HOSTED_BY_PAGE_ADAPTER) {
  const pane = document.getElementById('pane-longterm');
  if (pane && pane.dataset.ltmBound !== '1') {
    pane.dataset.ltmBound = '1';

    const msgEl = document.getElementById('ltm-msg');
    const listEl = document.getElementById('ltm-list');
    const candEl = document.getElementById('ltm-candidates');
    const autoToggle = document.getElementById('ltm-auto-extract');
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

    const AUTO_LOAD_FAIL_MSG = '自动提取开关读取失败，请刷新重试';
    let autoLoadFailed = false;

    async function loadAutoExtract() {
      if (!autoToggle) return;
      try {
        const data = await api('/api/memories/auto-extract');
        autoToggle.checked = Boolean(data && data.enabled);
        // 读取成功恢复可用；仅当当前提示仍是本开关读取失败提示时清掉，避免覆盖其它操作结果提示
        autoToggle.disabled = false;
        autoLoadFailed = false;
        if (msgEl && msgEl.textContent === AUTO_LOAD_FAIL_MSG) setMsg('');
      } catch (err) {
        autoToggle.disabled = true;
        if (err && err.status === 401) {
          autoLoadFailed = false;
          handleError(err);
          return;
        }
        autoLoadFailed = true;
        setMsg(AUTO_LOAD_FAIL_MSG);
      }
    }

    async function refreshAll() {
      try {
        const [memData, candData] = await Promise.all([
          api('/api/memories'),
          api('/api/memories/candidates'),
        ]);
        renderMemories(memData.items || []);
        renderCandidates(candData.items || []);
        // 开关读取仍失败时保留其轻提示（防并行 refreshAll 抢先返回把失败提示抹掉）
        if (!autoLoadFailed) setMsg('');
        return true;
      } catch (err) {
        handleError(err);
        return false;
      }
    }

    function loadAll() {
      refreshAll();
      loadAutoExtract();
    }

    const tabBtn = document.querySelector('.me-tab[data-pane="longterm"]');
    if (tabBtn) {
      tabBtn.addEventListener('click', () => {
        loadAll();
      });
    }

    if (autoToggle) {
      autoToggle.addEventListener('change', async () => {
        const enabled = Boolean(autoToggle.checked);
        autoToggle.disabled = true;
        try {
          const data = await api('/api/memories/auto-extract', {
            method: 'POST',
            body: { enabled },
          });
          const actualEnabled = Boolean(data && data.enabled);
          autoToggle.checked = actualEnabled;
          setMsg(actualEnabled
            ? '已开启：对话后自动整理候选，确认后才会成为长期记忆'
            : (enabled
              ? '自动提取未开启（可能受服务端总开关限制）'
              : '已关闭对话后自动整理长期记忆候选'));
        } catch (err) {
          autoToggle.checked = !enabled;
          if (err && err.status === 401) {
            clearLists();
            setMsg('请先登录');
          } else {
            setMsg('自动提取开关设置失败：' + ((err && (err.detail || err.message)) || '请求失败'));
          }
        } finally {
          autoToggle.disabled = false;
        }
      });
    }

    if (btnRefresh) {
      btnRefresh.addEventListener('click', () => {
        loadAll();
      });
    }

    // 面板已可见时自动加载；隐藏时交给页签点击触发，避免未登录用户无谓请求
    const meContent = document.getElementById('me-content');
    if (!meContent || !meContent.classList || !meContent.classList.contains('hidden')) {
      loadAll();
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

    // ── 014 US2（T013）：画像文档整篇渲染 + 局部编辑 + 编辑记录 + 强意图约束 ──
    // 仅在真实浏览器 DOM（具备 createElement/appendChild）下挂载，离线夹具无副作用。
    if (typeof document.createElement === 'function' && typeof pane.appendChild === 'function') {
      const profileHost = document.createElement('div');
      profileHost.id = 'profile-doc-host';
      if (typeof pane.insertBefore === 'function') {
        pane.insertBefore(profileHost, pane.firstChild);
      } else {
        pane.appendChild(profileHost);
      }
      const browserProfileApi = {
        async getView() {
          const data = await api('/api/memories?view=013');
          return {
            profile_doc: data.profile_doc,
            edit_log: data.edit_log,
            strong_intent_constraints: data.strong_intent_constraints,
            auto_write_state: data.auto_write_state,
          };
        },
        async saveEdit(payload) {
          return api('/api/memories/profile-doc', { method: 'PUT', body: payload });
        },
        async clearLog() {
          return api('/api/memories/edit-log', { method: 'DELETE' });
        },
      };
      mountProfilePanel(profileHost, { api: browserProfileApi });
    }
  }
}

// ── 014 US2（T013）画像文档呈现：纯函数 + DOM 面板 ──
// PROFILE_DOC_DEFAULT_TITLE 已上移到顶层自挂载块之前（见文件头部注释），防 TDZ。

export function normalizeProfileDoc(input) {
  // 兼容 data-model 形状 {title, sections:[{heading,content}]}
  // 与 013 后端形状 {profile_doc:"## 标题\\n...", sections:{标题:文本}}
  if (typeof input === 'string') {
    return parseProfileMarkdown(input, PROFILE_DOC_DEFAULT_TITLE);
  }
  if (!input || typeof input !== 'object') {
    return { title: PROFILE_DOC_DEFAULT_TITLE, sections: [] };
  }
  if (Array.isArray(input.sections)) {
    const title = (typeof input.title === 'string' && input.title.trim()) ? input.title.trim() : PROFILE_DOC_DEFAULT_TITLE;
    const sections = input.sections.map((s, i) => {
      const obj = s && typeof s === 'object' ? s : {};
      const heading = String(obj.heading || obj.section || obj.title || '').trim() || ('章节' + (i + 1));
      const content = (obj.content === undefined || obj.content === null) ? '' : String(obj.content);
      return { section: heading, heading, content };
    }).filter((s) => s.heading);
    return { title, sections };
  }
  // 后端形状：sections 为 {标签: 文本}，profile_doc 为 markdown
  if (input.sections && typeof input.sections === 'object') {
    const md = typeof input.profile_doc === 'string' ? input.profile_doc : '';
    const parsed = md ? parseProfileMarkdown(md, PROFILE_DOC_DEFAULT_TITLE) : null;
    if (parsed && parsed.sections.length) {
      // 用 sections 字典校正文案（权威值）
      parsed.sections = parsed.sections.map((s) => ({
        section: s.heading,
        heading: s.heading,
        content: Object.prototype.hasOwnProperty.call(input.sections, s.heading)
          ? String(input.sections[s.heading] ?? '')
          : s.content,
      }));
      return parsed;
    }
    const title = PROFILE_DOC_DEFAULT_TITLE;
    const sections = Object.keys(input.sections).map((k) => ({
      section: String(k),
      heading: String(k),
      content: String(input.sections[k] ?? ''),
    }));
    return { title, sections };
  }
  if (typeof input.profile_doc === 'string') {
    return parseProfileMarkdown(input.profile_doc, PROFILE_DOC_DEFAULT_TITLE);
  }
  return { title: PROFILE_DOC_DEFAULT_TITLE, sections: [] };
}

function parseProfileMarkdown(md, defaultTitle) {
  const lines = String(md || '').split(/\r?\n/);
  const sections = [];
  let title = defaultTitle;
  let current = null;
  for (const raw of lines) {
    const line = raw.trimEnd();
    const h1 = line.match(/^#\s+(.+)$/);
    if (h1) { title = h1[1].trim() || title; continue; }
    const h2 = line.match(/^##\s+(.+)$/);
    if (h2) {
      if (current) sections.push(current);
      current = { section: h2[1].trim(), heading: h2[1].trim(), content: '' };
      continue;
    }
    if (current) {
      current.content = (current.content ? current.content + '\n' : '') + raw;
    }
  }
  if (current) sections.push(current);
  sections.forEach((s) => { s.content = String(s.content).trim(); });
  return { title, sections: sections.filter((s) => s.heading) };
}

export function normalizeEditLog(log) {
  const arr = Array.isArray(log) ? log : [];
  return arr.map((e) => {
    const obj = e && typeof e === 'object' ? e : {};
    return {
      id: obj.id === undefined || obj.id === null ? '' : String(obj.id),
      section: String(obj.section || obj.field || '').trim(),
      before: obj.before === undefined || obj.before === null ? '' : String(obj.before),
      after: obj.after === undefined || obj.after === null ? '' : String(obj.after),
      edited_at: obj.edited_at || obj.timestamp || obj.created_at || '',
      timestamp: obj.timestamp || obj.edited_at || obj.created_at || '',
      strong_intents: Array.isArray(obj.strong_intents) ? obj.strong_intents : [],
    };
  });
}

export function normalizeConstraints(items) {
  const arr = Array.isArray(items) ? items : [];
  return arr.map((c) => {
    const obj = c && typeof c === 'object' ? c : {};
    return {
      id: obj.id === undefined || obj.id === null ? '' : String(obj.id),
      kind: String(obj.kind || '').trim(),
      label: String(obj.label || '').trim(),
      text: String(obj.text || obj.constraint || '').trim(),
      created_at: obj.created_at || obj.timestamp || '',
    };
  });
}

export function buildProfileEditPayload(edit) {
  const e = edit && typeof edit === 'object' ? edit : {};
  return {
    section: String(e.section || e.field || '').trim(),
    before: e.before === undefined || e.before === null ? '' : String(e.before),
    value: e.value === undefined || e.value === null ? '' : String(e.value),
  };
}

export function isProfileConflictError(err) {
  if (!err) return false;
  const status = err.status || err.statusCode || (err.response && err.response.status);
  const msg = String(err.message || err.detail || (err.data && err.data.detail) || '').toLowerCase();
  if (status !== undefined && status !== null && Number(status) !== 400) return false;
  return /已更新|冲突|conflict|过期|stale|version/.test(msg);
}

export function profileViewFromResponse(data) {
  const d = data && typeof data === 'object' ? data : {};
  return {
    doc: normalizeProfileDoc(d.profile_doc),
    editLog: normalizeEditLog(d.edit_log),
    constraints: normalizeConstraints(d.strong_intent_constraints),
    autoWriteState: (d.auto_write_state && typeof d.auto_write_state === 'object') ? d.auto_write_state : null,
    conflict: false,
    message: '',
  };
}

export function splitProfileParagraphs(content) {
  // 画像文档正文按空行切段：段内换行保留，首尾空白去除，空段丢弃。
  const text = content === undefined || content === null ? '' : String(content);
  return text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
}

export function renderProfileDocHtml(doc) {
  const d = doc && typeof doc === 'object' ? doc : normalizeProfileDoc(doc);
  const title = escapeHtml(d.title || PROFILE_DOC_DEFAULT_TITLE);
  const sections = Array.isArray(d.sections) ? d.sections : [];
  const items = sections.map((s) => {
    const heading = escapeHtml(s.heading || s.section);
    const paragraphs = splitProfileParagraphs(s.content);
    const body = paragraphs.length
      ? paragraphs.map((p) => `<p class="profile-paragraph">${escapeHtml(p)}</p>`).join('')
      : '<p class="profile-paragraph-empty">本节暂无内容</p>';
    return `<section class="profile-section" data-section="${escapeHtml(s.section || s.heading)}">
  <h3 class="profile-section-heading">${heading}</h3>
  <div class="profile-section-content">${body}</div>
  <button type="button" class="profile-edit-btn" data-section="${escapeHtml(s.section || s.heading)}">局部修改</button>
</section>`;
  }).join('');
  return `<article class="profile-doc"><h2 class="profile-doc-title">${title}</h2>${items || '<p class="profile-empty">暂无画像内容</p>'}</article>`;
}

export function renderEditLogHtml(entries) {
  const list = normalizeEditLog(entries);
  if (!list.length) return '<div class="profile-edit-log empty">暂无编辑记录</div>';
  const items = list.map((e) => {
    return `<li class="profile-edit-log-item" data-id="${escapeHtml(e.id)}">
  <span class="profile-edit-section">${escapeHtml(e.section)}</span>
  <span class="profile-edit-before">${escapeHtml(e.before)}</span>
  <span class="profile-edit-arrow">→</span>
  <span class="profile-edit-after">${escapeHtml(e.after)}</span>
  <time class="profile-edit-time">${escapeHtml(e.edited_at || e.timestamp)}</time>
</li>`;
  }).join('');
  return `<ul class="profile-edit-log">${items}</ul>`;
}

export function renderConstraintsHtml(items) {
  const list = normalizeConstraints(items);
  if (!list.length) return '<div class="profile-constraints empty">暂无强意图约束</div>';
  const itemsHtml = list.map((c) => {
    return `<li class="profile-constraint" data-id="${escapeHtml(c.id)}">
  <span class="profile-constraint-label">${escapeHtml(c.label || c.kind)}</span>
  <span class="profile-constraint-text">${escapeHtml(c.text)}</span>
</li>`;
  }).join('');
  return `<ul class="profile-constraints">${itemsHtml}</ul>`;
}

// DOM 面板（真实交互）
export function mountProfilePanel(host, options) {
  const opts = options && typeof options === 'object' ? options : {};
  const api = opts.api && typeof opts.api === 'object' ? opts.api : {};
  let state = opts.initial && typeof opts.initial === 'object'
    ? opts.initial : { doc: { title: PROFILE_DOC_DEFAULT_TITLE, sections: [] }, editLog: [], constraints: [], autoWriteState: null, conflict: false, message: '' };
  let editingSection = null;
  let busy = false;

  function h(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.setAttribute('class', className);
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
  }
  function clearNode(node) {
    if (!node) return;
    if (typeof node.replaceChildren === 'function') { node.replaceChildren(); return; }
    if (Array.isArray(node.children)) node.children.length = 0;
    try { node.textContent = ''; } catch (_) {}
  }

  async function loadView() {
    if (typeof api.getView === 'function') {
      const data = await api.getView();
      state = profileViewFromResponse(data);
      editingSection = null;
    }
  }

  async function refresh() {
    try {
      await loadView();
      state.conflict = false;
      state.message = '';
    } catch (err) {
      state.message = (err && (err.detail || err.message)) || '读取画像失败';
    }
    render();
  }

  async function handleSave(section, before, value) {
    if (busy) return;
    busy = true;
    try {
      const payload = buildProfileEditPayload({ section, before, value });
      if (typeof api.saveEdit === 'function') {
        await api.saveEdit(payload);
      }
      await refresh();
      state.message = '已保存局部修改';
    } catch (err) {
      if (isProfileConflictError(err)) {
        state.conflict = true;
        state.message = '画像内容已更新，请刷新后重试';
        await refresh();
      } else {
        state.message = (err && (err.detail || err.message)) || '保存失败';
      }
    } finally {
      busy = false;
      render();
    }
  }

  async function handleClearLog() {
    if (busy) return;
    busy = true;
    try {
      if (typeof api.clearLog === 'function') await api.clearLog();
      await refresh();
      state.message = '已清空编辑记录';
    } catch (err) {
      state.message = (err && (err.detail || err.message)) || '清空失败';
    } finally {
      busy = false;
      render();
    }
  }

  function render() {
    if (!host) return;
    clearNode(host);
    const root = h('section', 'profile-doc-panel');
    const msg = h('p', 'profile-msg', state.message || '');
    msg.setAttribute('role', 'status');
    root.appendChild(msg);

    const doc = state.doc && state.doc.sections ? state.doc : normalizeProfileDoc(state.doc);
    const title = h('h2', 'profile-doc-title', doc.title || PROFILE_DOC_DEFAULT_TITLE);
    root.appendChild(title);

    const sectionList = Array.isArray(doc.sections) ? doc.sections : [];
    for (const sec of sectionList) {
      const heading = sec.heading || sec.section;
      const sectionKey = sec.section || sec.heading;
      const article = h('article', 'profile-section');
      article.setAttribute('data-section', sectionKey);
      article.appendChild(h('h3', 'profile-section-heading', heading));
      const content = h('div', 'profile-section-content');
      content.setAttribute('data-section', sectionKey);
      const paragraphs = splitProfileParagraphs(sec.content);
      if (paragraphs.length) {
        for (const p of paragraphs) {
          content.appendChild(h('p', 'profile-paragraph', p));
        }
      } else {
        content.appendChild(h('p', 'profile-paragraph-empty', '本节暂无内容'));
      }
      // 就地局部编辑：点击节内容即进入该节编辑（自然文档形态，不做整篇覆盖式重写）
      content.onclick = () => { editingSection = sectionKey; render(); };
      article.appendChild(content);

      if (editingSection === sectionKey) {
        const editor = h('div', 'profile-section-editor');
        const label = h('label', 'profile-edit-label', '修改「' + heading + '」');
        editor.appendChild(label);
        // 前后对照：原文预览，让「改的是哪一节、改前是什么」一目了然
        const beforeBox = h('div', 'profile-edit-before-preview');
        beforeBox.appendChild(h('span', 'profile-edit-before-label', '原文'));
        beforeBox.appendChild(h('div', 'profile-edit-before-text', sec.content || '（空）'));
        editor.appendChild(beforeBox);
        const textarea = h('textarea', 'profile-edit-input');
        textarea.value = sec.content;
        editor.appendChild(textarea);
        const note = h('p', 'profile-edit-note', '提交过期内容将提示冲突并刷新');
        editor.appendChild(note);
        const actions = h('div', 'profile-edit-actions');
        const save = h('button', 'primary small', '保存');
        save.type = 'button';
        save.onclick = async () => {
          if (busy) return;
          await handleSave(sectionKey, sec.content, textarea.value);
        };
        const cancel = h('button', 'ghost small', '取消');
        cancel.type = 'button';
        cancel.onclick = () => { editingSection = null; render(); };
        actions.appendChild(save);
        actions.appendChild(cancel);
        editor.appendChild(actions);
        article.appendChild(editor);
      } else {
        const editBtn = h('button', 'ghost small', '局部修改');
        editBtn.type = 'button';
        editBtn.setAttribute('data-section', sectionKey);
        editBtn.className = 'profile-edit-btn';
        editBtn.onclick = () => { editingSection = sectionKey; render(); };
        article.appendChild(editBtn);
      }
      root.appendChild(article);
    }

    // 强意图约束
    const cTitle = h('h3', 'profile-constraints-title', '强意图约束（别记什么 / 不要搞错）');
    root.appendChild(cTitle);
    const cBox = h('div', 'profile-constraints-box');
    const constraints = Array.isArray(state.constraints) ? state.constraints : [];
    if (!constraints.length) {
      cBox.appendChild(h('div', 'profile-constraints empty', '暂无强意图约束'));
    } else {
      const cul = h('ul', 'profile-constraints');
      for (const c of constraints) {
        const li = h('li', 'profile-constraint');
        li.setAttribute('data-id', c.id || '');
        li.appendChild(h('span', 'profile-constraint-label', c.label || c.kind));
        li.appendChild(h('span', 'profile-constraint-text', c.text));
        cul.appendChild(li);
      }
      cBox.appendChild(cul);
    }
    root.appendChild(cBox);

    // 编辑记录：独立一区（标题 + 清空 + 列表自成区域），与文档正文分离
    const logArea = h('section', 'profile-edit-log-area');
    logArea.appendChild(h('h3', 'profile-edit-log-title', '编辑记录'));
    const logBox = h('div', 'profile-edit-log-box');
    const logActions = h('div', 'profile-edit-log-actions');
    const clearBtn = h('button', 'ghost small', '清空编辑记录');
    clearBtn.type = 'button';
    clearBtn.onclick = handleClearLog;
    logActions.appendChild(clearBtn);
    logBox.appendChild(logActions);
    const logs = Array.isArray(state.editLog) ? state.editLog : [];
    if (!logs.length) {
      logBox.appendChild(h('div', 'profile-edit-log empty', '暂无编辑记录'));
    } else {
      const lul = h('ul', 'profile-edit-log');
      for (const e of logs) {
        const li = h('li', 'profile-edit-log-item');
        li.setAttribute('data-id', e.id || '');
        li.appendChild(h('span', 'profile-edit-section', e.section));
        li.appendChild(h('span', 'profile-edit-before', e.before));
        li.appendChild(h('span', 'profile-edit-arrow', '→'));
        li.appendChild(h('span', 'profile-edit-after', e.after));
        li.appendChild(h('time', 'profile-edit-time', e.edited_at || e.timestamp));
        lul.appendChild(li);
      }
      logBox.appendChild(lul);
    }
    logArea.appendChild(logBox);
    root.appendChild(logArea);

    host.appendChild(root);
  }

  if (opts.initial) {
    state = opts.initial && opts.initial.doc ? opts.initial : profileViewFromResponse(opts.initial);
    if (!state.doc) state = profileViewFromResponse({});
  }
  // auto load if api provided
  if (typeof api.getView === 'function' && !opts.initial) {
    // lazy: do not auto-fetch; caller controls refresh
  }
  render();
  if (typeof api.getView === 'function' && !opts.initial) {
    // attempt initial load
    refresh().catch(() => {});
  }
  return { refresh, getState: () => state, root: host };
}
