/* 已获知信息清单（KnownInfoView）与纠正（CorrectionOp）—— Vite 对话页模块
 *
 * 契约来源：specs/005-known-info-list/contracts/known-info-contracts.md
 *  - K4 KnownInfoView: empty / ready / turn / groups[] / missing[]
 *  - K2 POST /api/session/{session_id}/corrections
 *  - K3 CorrectionOp: { field, op, value?, values? }，
 *      op ∈ replace | add | remove_value | clear
 *
 * 边界：缺口/ready 一律取服务端 missing/ready；服务端文本转义后渲染；
 *      生产默认走真实端点，mock 仅 ?mock=1 显式开启（动态 import，生产不打包加载）。
 *
 * 014 I3-D（反馈第 54 条）：origin（出发地）为会话级可选条目——groups/missing
 *      契约 field==="origin"；有值并列渲染、无值由 normalizeView 合成空槽位，
 *      就地填写/修改/清空复用 K2 corrections 通道；不进长期画像展示口径。
 */
export const OPS = ['replace', 'add', 'remove_value', 'clear'];
export const CORRECTIONS_PATH = '/api/session/{session_id}/corrections';
export const KNOWN_INFO_PATH = '/api/session/{session_id}/known-info';

const ERROR_PREFIX = {
  400: '这次修改没通过校验',
  422: '这次修改的内容不合法',
  403: '没有权限修改这次会话',
  404: '会话不存在或已过期',
  429: '操作太频繁，请稍后再试',
};

export function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

const toText = (v) => (v == null ? '' : String(v));
const nonEmpty = (s) => s !== '';

export function isDisplayField(field) {
  if (typeof field !== 'string' || !/^[A-Za-z][A-Za-z0-9_]*$/.test(field)) return false;
  if (field.charAt(0) === '_') return false;
  if (/^(guidance|strategy)|_remove$|key|secret|token|password/i.test(field)) return false;
  return true;
}

export function isEditableField(field) {
  return isDisplayField(field) && field !== 'summary';
}

function endpoint(template, sid) {
  return template.replace('{session_id}', encodeURIComponent(toText(sid)));
}

export function normalizeView(raw) {
  const v = raw && typeof raw === 'object' ? raw : {};
  const groups = Array.isArray(v.groups) ? v.groups : [];
  const missing = Array.isArray(v.missing) ? v.missing : [];
  const out = {
    empty: v.empty === true,
    ready: v.ready === true,
    turn: typeof v.turn === 'number' ? v.turn : 0,
    groups: [],
    missing: [],
  };
  groups.forEach((g) => {
    if (!g || typeof g !== 'object' || !isDisplayField(g.field)) return;
    const kind = g.kind === 'list' ? 'list' : 'scalar';
    const listField = g.list_field === true || kind === 'list';
    const values = listField
      ? (Array.isArray(g.value)
        ? g.value.map(toText).map((s) => s.trim()).filter(nonEmpty)
        : (g.value != null && toText(g.value).trim() ? [toText(g.value).trim()] : []))
      : (g.value != null && toText(g.value).trim() ? [toText(g.value).trim()] : []);
    if (!values.length) return;
    out.groups.push({
      field: g.field,
      label: toText(g.label || g.field),
      kind,
      value: listField ? values : values[0],
      editable: g.editable !== false && isEditableField(g.field),
      list_field: listField,
      values,
    });
  });
  // 只按服务端 priority 排序，不重算缺口集合
  missing.forEach((m) => {
    if (!m || typeof m !== 'object' || !isDisplayField(m.field)) return;
    out.missing.push({
      field: m.field,
      label: toText(m.label || m.field),
      priority: typeof m.priority === 'number' ? m.priority : 99,
      blocking_ready: m.blocking_ready === true,
    });
  });
  out.missing.sort((a, b) => a.priority - b.priority);
  // 014 I3-D（反馈第 54 条）：origin（出发地）是会话级可选项，按普通清单条目并列呈现。
  // 服务端 missing 含 origin 且 groups 无 origin 时补一个空槽位条目：有值显示、
  // 无值如实空位，就地填写/修改/清空复用既有 corrections 通道；非阻塞、不进长期画像。
  const hasOriginGroup = out.groups.some((g) => g.field === 'origin');
  const originGap = out.missing.find((m) => m.field === 'origin');
  if (!hasOriginGroup && originGap) {
    out.groups.push({
      field: 'origin',
      label: toText(originGap.label || '出发地'),
      kind: 'scalar',
      value: '',
      editable: isEditableField('origin'),
      list_field: false,
      values: [],
      empty_slot: true,
    });
  }
  return out;
}

export function buildViewModel(view, summary) {
  const v = normalizeView(view);
  return {
    empty: v.empty,
    ready: v.ready,
    turn: v.turn,
    summary: toText(summary || ''),
    groups: v.groups,
    missing: v.missing,
  };
}

function renderGroupMarkup(g) {
  const field = esc(g.field);
  const label = esc(g.label);
  // 空槽位（014 I3-D：origin 无值时由 normalizeView 合成）：如实显示未填写，
  // 提供「填」入口，复用既有 edit/replace 草稿通道，不做独立大控件。
  const isEmpty = !g.values.length;
  let actions = '';
  if (g.editable) {
    if (isEmpty) {
      actions = `<button type="button" class="ki-btn" data-ki-act="edit" data-field="${field}" data-label="${label}" data-value="" data-ki-empty="1">填</button>`;
    } else if (g.list_field) {
      actions += `<button type="button" class="ki-btn" data-ki-act="add" data-field="${field}" data-label="${label}">新增</button>` +
        `<button type="button" class="ki-btn ki-retract" data-ki-act="clear" data-field="${field}" data-label="${label}">撤回</button>`;
    } else {
      actions += `<button type="button" class="ki-btn" data-ki-act="edit" data-field="${field}" data-label="${label}" data-value="${esc(g.value)}">改</button>` +
        `<button type="button" class="ki-btn ki-retract" data-ki-act="clear" data-field="${field}" data-label="${label}">撤回</button>`;
    }
  } else {
    actions = '<span class="ki-readonly">只读</span>';
  }
  // 多值字段按值分列：每个值独立一个 .ki-cell；空槽位渲染一个如实的空单元格
  const cells = g.values.length
    ? g.values.map((val) => {
        const del = (g.editable && g.list_field)
          ? `<button type="button" class="ki-btn ki-del" data-ki-act="remove_value" data-field="${field}" data-label="${label}" data-value="${esc(val)}">删</button>`
          : '';
        return `<div class="ki-cell" data-value="${esc(val)}"><span class="ki-value">${esc(val)}</span>${del}</div>`;
      }).join('')
    : '<div class="ki-cell ki-cell-empty"><span class="ki-value ki-placeholder">未填写</span></div>';
  return `<div class="ki-group" data-field="${field}" data-kind="${esc(g.kind)}" data-list="${g.list_field ? '1' : '0'}" data-empty="${isEmpty ? '1' : '0'}">` +
    `<div class="ki-group-head"><span class="ki-label">${label}</span>${actions}</div>` +
    `<div class="ki-values">${cells}</div></div>`;
}

function renderMissingMarkup(missing) {
  if (!missing.length) return '<div class="ki-gap-none">信息已齐</div>';
  const items = missing.map((m) =>
    `<li class="ki-gap" data-field="${esc(m.field)}" data-priority="${esc(m.priority)}" data-blocking="${m.blocking_ready ? '1' : '0'}">` +
    `${esc(m.label)}${m.blocking_ready ? '<em class="ki-block">影响行程</em>' : ''}</li>`).join('');
  return `<div class="ki-missing"><div class="ki-missing-title">还缺这些</div><ul>${items}</ul></div>`;
}

export function renderDraftMarkup(draft) {
  if (!draft) return '';
  return '<div class="ki-draft" data-ki-draft="1">' +
    `<span class="ki-draft-text">${esc(draft.text)}</span>` +
    (draft.needsInput
      ? `<input class="ki-input" data-ki-input="1" type="text" maxlength="120" value="${esc(draft.value || '')}">`
      : '') +
    '<button type="button" class="ki-btn ki-ok" data-ki-act="confirm">确认</button>' +
    '<button type="button" class="ki-btn" data-ki-act="cancel">取消</button></div>';
}

export function renderKnownInfoMarkup(model) {
  const m = buildViewModel(model && model.view ? model.view : model, model && model.summary);
  let out = `<div class="ki-meta">第 ${esc(m.turn)} 轮 · ${m.ready ? '信息够生成行程' : '信息还差一点'}</div>`;
  if (m.summary) out += `<div class="ki-summary">${esc(m.summary)}</div>`;
  if (m.empty || !m.groups.length) {
    out += '<div class="ki-empty">还没记录到信息，先说说这次为什么想出门……</div>';
  }
  // 空态提示与清单条目可并存（014 I3-D：全空清单仍呈现 origin 空槽位）
  if (m.groups.length) {
    out += `<div class="ki-groups">${m.groups.map(renderGroupMarkup).join('')}</div>`;
  }
  out += renderMissingMarkup(m.missing);
  return out;
}

export function renderPanelMarkup(state) {
  const s = state || {};
  return renderKnownInfoMarkup(s) + renderDraftMarkup(s.draft);
}

export function buildCorrectionBatch(sessionId, ops) {
  const sid = toText(sessionId).trim();
  if (!sid || sid.length > 128 || /[/?#\s]/.test(sid)) {
    return { error: '会话不存在，请重新开始对话' };
  }
  if (!Array.isArray(ops) || !ops.length) return { error: '没有待提交的修改' };
  const corrections = [];
  for (const op of ops) {
    if (!op || OPS.indexOf(op.op) === -1) return { error: '不支持的修改类型' };
    const field = toText(op.field).trim();
    if (!isEditableField(field)) return { error: '这一项不能修改（只读或内部字段）' };
    const item = { field, op: op.op };
    if (op.op === 'clear') {
      // 显式撤回整组/单字段，不带值
    } else if (op.op === 'add') {
      if (Array.isArray(op.values)) {
        const vals = op.values.map(toText).map((s) => s.trim()).filter(nonEmpty);
        if (!vals.length) return { error: '新增内容不能为空' };
        item.values = vals;
      } else if (toText(op.value).trim()) {
        item.value = toText(op.value).trim();
      } else {
        return { error: '新增内容不能为空' };
      }
    } else if (op.op === 'remove_value') {
      if (toText(op.value).trim()) item.value = toText(op.value).trim();
      else if (Array.isArray(op.values) && op.values.length) item.values = op.values.map(toText);
      else return { error: '要删掉的内容不能为空' };
    } else if (op.op === 'replace') {
      if (toText(op.value).trim() !== '') {
        item.value = Array.isArray(op.value) ? op.value.map(toText) : toText(op.value).trim();
      } else if (Array.isArray(op.values) && op.values.length) {
        item.value = op.values.map(toText);
      } else {
        return { error: '修改后的内容不能为空' };
      }
    }
    corrections.push(item);
  }
  return { batch: { session_id: sid, corrections } };
}

export function applyCorrectionResult(state, result) {
  // K2：仅 ok=true 且带回 known_info 才允许就地刷新，避免部分更新脏画像
  if (!result || result.ok !== true || !result.known_info ||
    typeof result.known_info !== 'object') return null;
  const next = Object.assign({}, state || {});
  if (result.profile && typeof result.profile === 'object') next.profile = result.profile;
  if (typeof result.summary === 'string') next.summary = result.summary;
  if (typeof result.ready === 'boolean') next.ready = result.ready;
  if (typeof result.turn === 'number') next.turn = result.turn;
  next.view = normalizeView(result.known_info);
  return next;
}

export function describeError(status, body) {
  const prefix = ERROR_PREFIX[status] || '这次修改没成功，请稍后再试';
  let detail = '';
  if (body && typeof body === 'object') {
    const d = body.detail || body.error || body.message || '';
    detail = (Array.isArray(d)
      ? d.map((it) => (it && it.msg ? toText(it.msg) : toText(it))).join('；')
      : toText(d)).trim().slice(0, 160);
  }
  if (status === 429) return `${prefix}（当前显示未改动）`;
  if (status === 403 || status === 404) return `${prefix}，当前显示未改动`;
  return detail ? `${prefix}：${detail}（当前显示未改动）` : `${prefix}（当前显示未改动）`;
}

function defaultFetch() {
  return (url, init) => fetch(url, init);
}

export function createController(opts) {
  const o = opts || {};
  const fetchImpl = o.fetchImpl || defaultFetch();
  const state = {
    sessionId: o.sessionId || null,
    view: normalizeView(null),
    profile: null,
    summary: '',
    ready: false,
    turn: 0,
    draft: null,
    error: '',
    busy: false,
  };

  let generation = 0;
  let expired = false;
  function getState() {
    return {
      sessionId: state.sessionId,
      view: state.view,
      known_info: state.view,
      profile: state.profile,
      summary: state.summary,
      ready: state.ready,
      turn: state.turn,
      draft: state.draft,
      error: state.error,
      busy: state.busy, expired,
      empty: state.view.empty && state.view.groups.length === 0,
    };
  }

  function emit() {
    if (typeof o.onRender === 'function') o.onRender(getState());
  }

  function setError(msg) {
    state.error = toText(msg);
    emit();
  }

  function startDraft(draft) {
    state.draft = draft;
    state.error = '';
    emit();
  }

  function updateDraftValue(value) {
    // 同步用户实际输入，失败重绘时保留草稿内容
    if (state.draft) state.draft.value = toText(value);
  }

  function cancel() {
    state.draft = null;
    state.error = '';
    emit();
  }

  function load(sid) {
    const id = toText(sid || state.sessionId).trim();
    if (!id || state.busy) return Promise.resolve(null);
    state.sessionId = id;
    const version = ++generation;
    return fetchImpl(endpoint(KNOWN_INFO_PATH, id), {
      credentials: 'include', signal: AbortSignal.timeout?.(10000),
    })
      .then((res) => {
        if (version !== generation) return null;
        if (!res.ok) {
          // 非超时失败不再吞掉：403/404 视为会话不可用（置 expired 拦后续提交），
          // 其余状态码如实提示并整组保留当前显示，不清 expired。
          const gone = res.status === 403 || res.status === 404;
          if (gone) expired = true;
          state.error = gone
            ? '清单读不出来，会话可能已失效（当前显示未改动）'
            : '清单暂时读不出来，已保留上次完整显示（当前显示未改动）';
          emit();
          return null;
        }
        return res.json();
      })
      .then((data) => {
        if (version !== generation || !Array.isArray(data?.groups) || !Array.isArray(data.missing) ||
            (data.session_id && data.session_id !== id)) return null;
        expired = false;
        state.view = normalizeView(data);
        if (typeof data.summary === 'string') state.summary = data.summary;
        if (typeof data.ready === 'boolean') state.ready = data.ready;
        if (typeof data.turn === 'number') state.turn = data.turn;
        state.error = ''; // 成功读取清掉此前读取失败的提示
        emit();
        return state.view;
      })
      .catch((err) => {
        if (version !== generation) return null;
        // 超时与其它失败分开表述（统一句式），均不清 expired、不冒充会话不可用
        state.error = err && err.name === 'TimeoutError'
          ? '清单读取超时，已保留上次完整显示（当前显示未改动）'
          : '清单暂时读不出来，已保留上次完整显示（当前显示未改动）';
        emit();
        return null;
      });
  }

  function refreshFromChat(payload) {
    if (state.busy) return Promise.resolve(null);
    generation++;
    const d = payload || {};
    if (d.session_id) state.sessionId = d.session_id;
    // app.js 确认路径 GET 失败时带 known_info_degraded 标记：快照兜底不是权威清单，
    // 不得清 expired，整组保留当前显示并如实提示（同 GET 失败回退口径）。
    if (d.known_info_degraded === true) {
      setError('清单暂时读不出来，已保留上次完整显示（当前显示未改动）');
      return Promise.resolve(null);
    }
    if (Array.isArray(d.known_info?.groups) && Array.isArray(d.known_info.missing)) {
      expired = false;
      state.view = normalizeView(d.known_info);
      if (d.profile && typeof d.profile === 'object') state.profile = d.profile;
      if (typeof d.summary === 'string') state.summary = d.summary;
      if (typeof d.ready === 'boolean') state.ready = d.ready;
      if (typeof d.turn === 'number') state.turn = d.turn;
      state.error = '';
      emit();
      return Promise.resolve(state.view);
    }
    if (!state.sessionId) return Promise.resolve(null);
    const pending = load(state.sessionId);
    const version = generation;
    return pending.then((view) => {
      if (version !== generation) return null;
      if (view) {
        // GET 成功才一次性对齐整组状态，不混显新旧 ready/turn 与 groups/missing
        if (d.profile && typeof d.profile === 'object') state.profile = d.profile;
        if (typeof d.summary === 'string') state.summary = d.summary;
        if (typeof view.ready === 'boolean') state.ready = view.ready;
        if (typeof view.turn === 'number') state.turn = view.turn;
        state.error = '';
        emit();
        return view;
      }
      // GET 失败：setError 并回退/保留整组状态
      setError('清单暂时读不出来，已保留上次完整显示（当前显示未改动）');
      return null;
    }, () => {
      if (version !== generation) return null;
      setError('清单暂时读不出来，已保留上次完整显示（当前显示未改动）');
      return null;
    });
  }

  function submit(ops) {
    if (state.busy || expired || o.blocked?.()) return Promise.resolve(null);
    const built = buildCorrectionBatch(state.sessionId, ops);
    if (built.error) {
      setError(built.error);
      return Promise.resolve(null);
    }
    const version = ++generation;
    state.busy = true;
    emit();
    return fetchImpl(endpoint(CORRECTIONS_PATH, state.sessionId), {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(built.batch),
      signal: AbortSignal.timeout?.(15000),
    }).then((res) => res.json().catch(() => ({})).then((body) => {
      if (version !== generation) return null;
      if (!res.ok) {
        // 失败：仅给可读提示，已展示画像与清单保持原样，草稿值已同步保留
        expired = res.status === 403 || res.status === 404;
        setError(describeError(res.status, body));
        return null;
      }
      const info = body?.known_info;
      const complete = body?.session_id === state.sessionId &&
        Array.isArray(info?.groups) && Array.isArray(info?.missing) &&
        typeof info.ready === 'boolean' && Number.isInteger(info.turn) &&
        typeof body.ready === 'boolean' && info.turn === body.turn;
      const next = complete ? applyCorrectionResult(getState(), body) : null;
      if (!next) {
        setError('服务端没有返回最新清单，当前显示未改动');
        return null;
      }
      state.view = next.view;
      state.profile = next.profile;
      state.summary = next.summary;
      state.ready = next.ready;
      state.turn = next.turn;
      state.draft = null;
      state.error = '';
      emit();
      o.onCorrected?.(getState());
      return body;
    })).catch(() => {
      if (version !== generation) return null;
      setError('暂时无法确认修改结果，请先核对清单。当前显示未改动');
      return null;
    }).then((result) => {
      if (version !== generation) return null;
      state.busy = false;
      emit();
      return result;
    });
  }

  function reset() {
    generation++;
    expired = false;
    state.sessionId = null;
    state.view = normalizeView(null);
    state.profile = null;
    state.summary = '';
    state.ready = false;
    state.turn = 0;
    state.draft = null;
    state.error = '';
    state.busy = false;
    emit();
  }

  return {
    getState, render: emit, setError, startDraft, updateDraftValue,
    cancel, load, refreshFromChat, submit, reset,
  };
}

/** 同步挂载面板（供测试注入 DOM / fetch 使用） */
export function createPanel(dom, opts) {
  const o = opts || {};
  const d = dom || (typeof document !== 'undefined' ? document : null);
  if (!d) return null;
  const box = d.getElementById('known-info');
  if (!box) return null;
  const errBox = d.getElementById('known-info-error');
  const ctrl = createController({
    sessionId: o.sessionId || null,
    fetchImpl: o.fetchImpl || defaultFetch(),
    onCorrected: o.onCorrected,
    blocked: o.blocked,
    onRender: (state) => {
      box.innerHTML = renderPanelMarkup(state);
      o.onState?.(state);
      if (errBox) {
        errBox.textContent = state.error || '';
        if (state.error) errBox.classList.remove('hidden');
        else errBox.classList.add('hidden');
      }
      if (state.profile && typeof o.onProfile === 'function') o.onProfile(state.profile);
    },
  });

  box.addEventListener('click', (ev) => {
    const btn = ev.target && ev.target.closest ? ev.target.closest('[data-ki-act]') : null;
    if (!btn || !box.contains(btn)) return;
    const act = btn.getAttribute('data-ki-act');
    const field = btn.getAttribute('data-field') || '';
    const label = btn.getAttribute('data-label') || field;
    let value = btn.getAttribute('data-value') || '';
    if (act === 'cancel') return ctrl.cancel();
    if (act === 'confirm') {
      const draft = ctrl.getState().draft;
      if (!draft) return;
      if (draft.needsInput) {
        const input = box.querySelector('[data-ki-input]');
        value = input ? input.value.trim() : '';
        ctrl.updateDraftValue(value);
      }
      if (!value && draft.op !== 'clear') {
        ctrl.cancel();
        ctrl.setError('内容不能为空，这次修改已取消');
        return;
      }
      const op = { field: draft.field, op: draft.op };
      if (draft.op === 'remove_value') op.value = draft.value;
      else if (draft.op === 'add') {
        op.values = value.split(/[、,，]/).map((s) => s.trim()).filter(nonEmpty);
      } else if (draft.op === 'replace') op.value = value;
      return ctrl.submit([op]);
    }
    if (act === 'edit') {
      // 空槽位（014 I3-D origin 等会话级可选项）：文案为「填写」，仍走 replace 通道
      const emptySlot = btn.getAttribute('data-ki-empty') === '1';
      return ctrl.startDraft({
        field, op: 'replace', label, value,
        text: emptySlot ? `填写「${label}」` : `修改「${label}」`, needsInput: true,
      });
    }
    if (act === 'add') {
      return ctrl.startDraft({
        field, op: 'add', label, value: '',
        text: `为「${label}」新增（多个用顿号分隔）`, needsInput: true,
      });
    }
    if (act === 'remove_value') {
      return ctrl.startDraft({
        field, op: 'remove_value', label, value,
        text: `删除「${label}」里的「${value}」？`, needsInput: false,
      });
    }
    if (act === 'clear') {
      return ctrl.startDraft({
        field, op: 'clear', label, value: '',
        text: `撤回「${label}」这一项？`, needsInput: false,
      });
    }
  });

  ctrl.render();
  return ctrl;
}

/** 对话页入口：仅 ?mock=1 时动态加载 mock 传输层，生产默认走真实端点 */
export async function initPanel(dom, opts) {
  const o = opts || {};
  let fetchImpl = o.fetchImpl || null;
  if (!fetchImpl && typeof window !== 'undefined' &&
      new URLSearchParams(window.location.search).get('mock') === '1') {
    const { createMockFetch } = await import('./known-info-mock.js');
    fetchImpl = createMockFetch();
  }
  return createPanel(dom, Object.assign({}, o, { fetchImpl: fetchImpl || undefined }));
}
