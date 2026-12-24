/* 已获知信息清单（KnownInfoView）与纠正（CorrectionOp）前端逻辑
 *
 * 契约来源：specs/005-known-info-list/contracts/known-info-contracts.md
 *  - 只读视图 K4：KnownInfoView = groups[] / missing[] / empty / ready / turn
 *  - 纠正写 K2：POST /api/session/{session_id}/corrections
 *  - 操作 K3：CorrectionOp = { field, op, value?, values? }，
 *      op ∈ replace | add | remove_value | clear
 *
 * 边界：
 *  - 缺口与 ready 一律取服务端 missing/ready，前端不按画像规则重算
 *  - 所有服务端文本一律转义后渲染，不把模型 HTML / 内联脚本注入页面
 *  - 生产默认走真实端点；mock 仅由独立 dev 脚本显式开启
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.KnownInfoUI = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var OPS = ['replace', 'add', 'remove_value', 'clear'];
  var CORRECTIONS_PATH = '/api/session/{session_id}/corrections';
  var KNOWN_INFO_PATH = '/api/session/{session_id}/known-info';
  var ERROR_PREFIX = {
    400: '这次修改没通过校验',
    422: '这次修改的内容不合法',
    403: '没有权限修改这次会话',
    404: '会话不存在或已过期',
    429: '操作太频繁，请稍后再试'
  };

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function toText(v) {
    return v == null ? '' : String(v);
  }

  function nonEmpty(s) {
    return s !== '';
  }

  // K4：视图是 public_profile 的投影，_ 前缀 / guidance / 策略 / 密钥域不可出现
  function isDisplayField(field) {
    if (typeof field !== 'string' || !/^[A-Za-z][A-Za-z0-9_]*$/.test(field)) return false;
    if (field.charAt(0) === '_') return false;
    if (/^(guidance|strategy)|_remove$|key|secret|token|password/i.test(field)) return false;
    return true;
  }

  // K3：summary 是派生概括，只读；其余公开结构化字段可纠正
  function isEditableField(field) {
    return isDisplayField(field) && field !== 'summary';
  }

  function endpoint(template, sid) {
    return template.replace('{session_id}', encodeURIComponent(toText(sid)));
  }

  function normalizeView(raw) {
    var v = raw && typeof raw === 'object' ? raw : {};
    var groups = Array.isArray(v.groups) ? v.groups : [];
    var missing = Array.isArray(v.missing) ? v.missing : [];
    var out = {
      empty: v.empty === true,
      ready: v.ready === true,
      turn: typeof v.turn === 'number' ? v.turn : 0,
      groups: [],
      missing: []
    };
    groups.forEach(function (g) {
      if (!g || typeof g !== 'object' || !isDisplayField(g.field)) return;
      var kind = g.kind === 'list' ? 'list' : 'scalar';
      var listField = g.list_field === true || kind === 'list';
      var values = listField
        ? (Array.isArray(g.value) ? g.value.map(toText).map(function (s) { return s.trim(); }).filter(nonEmpty)
          : (g.value != null && toText(g.value).trim() ? [toText(g.value).trim()] : []))
        : (g.value != null && toText(g.value).trim() ? [toText(g.value).trim()] : []);
      if (!values.length) return;
      out.groups.push({
        field: g.field,
        label: toText(g.label || g.field),
        kind: kind,
        value: listField ? values : values[0],
        editable: g.editable !== false && isEditableField(g.field),
        list_field: listField,
        values: values
      });
    });
    // 只按服务端 priority 排序，不重算缺口集合
    missing.forEach(function (m) {
      if (!m || typeof m !== 'object' || !isDisplayField(m.field)) return;
      out.missing.push({
        field: m.field,
        label: toText(m.label || m.field),
        priority: typeof m.priority === 'number' ? m.priority : 99,
        blocking_ready: m.blocking_ready === true
      });
    });
    out.missing.sort(function (a, b) { return a.priority - b.priority; });
    return out;
  }

  function buildViewModel(view, summary) {
    var v = normalizeView(view);
    return {
      empty: v.empty,
      ready: v.ready,
      turn: v.turn,
      summary: toText(summary || ''),
      groups: v.groups,
      missing: v.missing
    };
  }

  function renderGroupMarkup(g) {
    var field = esc(g.field);
    var label = esc(g.label);
    var actions = '';
    if (g.editable) {
      if (g.list_field) {
        actions += '<button type="button" class="ki-btn" data-ki-act="add" data-field="' + field +
          '" data-label="' + label + '">新增</button>' +
          '<button type="button" class="ki-btn ki-retract" data-ki-act="clear" data-field="' + field +
          '" data-label="' + label + '">撤回</button>';
      } else {
        actions += '<button type="button" class="ki-btn" data-ki-act="edit" data-field="' + field +
          '" data-label="' + label + '" data-value="' + esc(g.value) + '">改</button>' +
          '<button type="button" class="ki-btn ki-retract" data-ki-act="clear" data-field="' + field +
          '" data-label="' + label + '">撤回</button>';
      }
    } else {
      actions = '<span class="ki-readonly">只读</span>';
    }
    // 多值字段按值分列：每个值独立一个 .ki-cell
    var cells = g.values.map(function (val) {
      var del = (g.editable && g.list_field)
        ? '<button type="button" class="ki-btn ki-del" data-ki-act="remove_value" data-field="' +
          field + '" data-label="' + label + '" data-value="' + esc(val) + '">删</button>'
        : '';
      return '<div class="ki-cell" data-value="' + esc(val) + '">' +
        '<span class="ki-value">' + esc(val) + '</span>' + del + '</div>';
    }).join('');
    return '<div class="ki-group" data-field="' + field + '" data-kind="' + esc(g.kind) +
      '" data-list="' + (g.list_field ? '1' : '0') + '">' +
      '<div class="ki-group-head"><span class="ki-label">' + label + '</span>' + actions + '</div>' +
      '<div class="ki-values">' + cells + '</div></div>';
  }

  function renderMissingMarkup(missing) {
    if (!missing.length) return '<div class="ki-gap-none">信息已齐</div>';
    var items = missing.map(function (m) {
      return '<li class="ki-gap" data-field="' + esc(m.field) + '" data-priority="' +
        esc(m.priority) + '" data-blocking="' + (m.blocking_ready ? '1' : '0') + '">' +
        esc(m.label) + (m.blocking_ready ? '<em class="ki-block">影响行程</em>' : '') + '</li>';
    }).join('');
    return '<div class="ki-missing"><div class="ki-missing-title">还缺这些</div><ul>' +
      items + '</ul></div>';
  }

  function renderDraftMarkup(draft) {
    if (!draft) return '';
    return '<div class="ki-draft" data-ki-draft="1">' +
      '<span class="ki-draft-text">' + esc(draft.text) + '</span>' +
      (draft.needsInput
        ? '<input class="ki-input" data-ki-input="1" type="text" maxlength="120" value="' +
          esc(draft.value || '') + '">'
        : '') +
      '<button type="button" class="ki-btn ki-ok" data-ki-act="confirm">确认</button>' +
      '<button type="button" class="ki-btn" data-ki-act="cancel">取消</button></div>';
  }

  function renderKnownInfoMarkup(model) {
    var m = buildViewModel(model && model.view ? model.view : model, model && model.summary);
    var out = '<div class="ki-meta">第 ' + esc(m.turn) + ' 轮 · ' +
      (m.ready ? '信息够生成行程' : '信息还差一点') + '</div>';
    if (m.summary) out += '<div class="ki-summary">' + esc(m.summary) + '</div>';
    if (m.empty || !m.groups.length) {
      out += '<div class="ki-empty">还没记录到信息，先说说这次为什么想出门……</div>';
    } else {
      out += '<div class="ki-groups">' + m.groups.map(renderGroupMarkup).join('') + '</div>';
    }
    out += renderMissingMarkup(m.missing);
    return out;
  }

  function renderPanelMarkup(state) {
    var s = state || {};
    return renderKnownInfoMarkup(s) + renderDraftMarkup(s.draft);
  }

  function buildCorrectionBatch(sessionId, ops) {
    var sid = toText(sessionId).trim();
    if (!sid || sid.length > 128 || /[/?#\s]/.test(sid)) {
      return { error: '会话不存在，请重新开始对话' };
    }
    if (!Array.isArray(ops) || !ops.length) return { error: '没有待提交的修改' };
    var corrections = [];
    for (var i = 0; i < ops.length; i++) {
      var op = ops[i];
      if (!op || OPS.indexOf(op.op) === -1) return { error: '不支持的修改类型' };
      var field = toText(op.field).trim();
      if (!isEditableField(field)) return { error: '这一项不能修改（只读或内部字段）' };
      var item = { field: field, op: op.op };
      if (op.op === 'clear') {
        // 显式撤回整组/单字段，不带值
      } else if (op.op === 'add') {
        if (Array.isArray(op.values)) {
          var vals = op.values.map(toText).map(function (s) { return s.trim(); }).filter(nonEmpty);
          if (!vals.length) return { error: '新增内容不能为空' };
          item.values = vals;
        } else if (toText(op.value).trim()) {
          item.value = toText(op.value).trim();
        } else {
          return { error: '新增内容不能为空' };
        }
      } else if (op.op === 'remove_value') {
        if (toText(op.value).trim()) {
          item.value = toText(op.value).trim();
        } else if (Array.isArray(op.values) && op.values.length) {
          item.values = op.values.map(toText);
        } else {
          return { error: '要删掉的内容不能为空' };
        }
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
    return { batch: { session_id: sid, corrections: corrections } };
  }

  function applyCorrectionResult(state, result) {
    // K2：仅 ok=true 且带回 known_info 才允许就地刷新，避免部分更新脏画像
    if (!result || result.ok !== true || !result.known_info ||
      typeof result.known_info !== 'object') return null;
    var next = Object.assign({}, state || {});
    if (result.profile && typeof result.profile === 'object') next.profile = result.profile;
    if (typeof result.summary === 'string') next.summary = result.summary;
    if (typeof result.ready === 'boolean') next.ready = result.ready;
    if (typeof result.turn === 'number') next.turn = result.turn;
    next.view = normalizeView(result.known_info);
    return next;
  }

  function describeError(status, body) {
    var prefix = ERROR_PREFIX[status] || '这次修改没成功，请稍后再试';
    var detail = '';
    if (body && typeof body === 'object') {
      var d = body.detail || body.error || body.message || '';
      if (Array.isArray(d)) {
        detail = d.map(function (it) {
          return it && it.msg ? toText(it.msg) : toText(it);
        }).join('；');
      } else {
        detail = toText(d);
      }
      detail = detail.trim().slice(0, 160);
    }
    if (status === 429) return prefix + '（当前显示未改动）';
    if (status === 403 || status === 404) return prefix + '，当前显示未改动';
    return detail ? prefix + '：' + detail + '（当前显示未改动）'
      : prefix + '（当前显示未改动）';
  }

  function defaultFetch() {
    if (root.KnownInfoFetch) return root.KnownInfoFetch;
    return function (url, init) {
      return root.fetch.call(root, url, init);
    };
  }

  function createController(opts) {
    var o = opts || {};
    var fetchImpl = o.fetchImpl || defaultFetch();
    var state = {
      sessionId: o.sessionId || null,
      view: normalizeView(null),
      profile: null,
      summary: '',
      ready: false,
      turn: 0,
      draft: null,
      error: '',
      busy: false
    };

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
        busy: state.busy,
        empty: state.view.empty && state.view.groups.length === 0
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
      // 同步用户在输入框里的实际输入：失败重绘时保留草稿内容（D1）
      if (state.draft) state.draft.value = toText(value);
    }

    function cancel() {
      state.draft = null;
      state.error = '';
      emit();
    }

    function load(sid) {
      var id = toText(sid || state.sessionId).trim();
      if (!id) return Promise.resolve(null);
      state.sessionId = id;
      return fetchImpl(endpoint(KNOWN_INFO_PATH, id), { credentials: 'include' })
        .then(function (res) {
          if (!res.ok) return null;
          return res.json();
        })
        .then(function (data) {
          if (!data || typeof data !== 'object') return null;
          state.view = normalizeView(data);
          if (typeof data.summary === 'string') state.summary = data.summary;
          if (typeof data.ready === 'boolean') state.ready = data.ready;
          if (typeof data.turn === 'number') state.turn = data.turn;
          emit();
          return state.view;
        })
        .catch(function () { return null; });
    }

    function refreshFromChat(payload) {
      var d = payload || {};
      if (d.session_id) state.sessionId = d.session_id;
      if (d.known_info && typeof d.known_info === 'object') {
        // 服务端随 chat 给出完整清单 → 整组刷新
        state.view = normalizeView(d.known_info);
        if (d.profile && typeof d.profile === 'object') state.profile = d.profile;
        if (typeof d.summary === 'string') state.summary = d.summary;
        if (typeof d.ready === 'boolean') state.ready = d.ready;
        if (typeof d.turn === 'number') state.turn = d.turn;
        state.error = '';
        emit();
        return Promise.resolve(state.view);
      }
      if (!state.sessionId) {
        // 无会话可拉清单：整组状态原样保留，不混显 chat 的新 ready/turn
        return Promise.resolve(null);
      }
      return load(state.sessionId).then(function (view) {
        if (view) {
          // GET 成功才一次性对齐整组状态（ready/turn/summary 与 groups/missing 同源）
          if (d.profile && typeof d.profile === 'object') state.profile = d.profile;
          if (typeof d.summary === 'string') state.summary = d.summary;
          if (typeof view.ready === 'boolean') state.ready = view.ready;
          if (typeof view.turn === 'number') state.turn = view.turn;
          state.error = '';
          emit();
          return view;
        }
        // D3：GET /known-info 失败 → 可读提示并回退/保留整组状态，
        // 绝不把 chat 的新 ready/turn 与旧 groups/missing 混显
        setError('清单暂时读不出来，已保留上次完整显示（当前显示未改动）');
        return null;
      }, function () {
        setError('清单暂时读不出来，已保留上次完整显示（当前显示未改动）');
        return null;
      });
    }

    function submit(ops) {
      var built = buildCorrectionBatch(state.sessionId, ops);
      if (built.error) {
        setError(built.error);
        return Promise.resolve(null);
      }
      state.busy = true;
      emit();
      return fetchImpl(endpoint(CORRECTIONS_PATH, state.sessionId), {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(built.batch)
      }).then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (body) {
          if (!res.ok) {
            // 失败：仅给可读提示，已展示画像与清单保持原样
            setError(describeError(res.status, body));
            return null;
          }
          var next = applyCorrectionResult(getState(), body);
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
          return body;
        });
      }).catch(function () {
        setError('网络开小差了，这次修改没保存，当前显示未改动');
        return null;
      }).then(function (result) {
        state.busy = false;
        emit();
        return result;
      });
    }

    function reset() {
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
      getState: getState,
      render: emit,
      setError: setError,
      startDraft: startDraft,
      updateDraftValue: updateDraftValue,
      cancel: cancel,
      load: load,
      refreshFromChat: refreshFromChat,
      submit: submit,
      reset: reset
    };
  }

  function initPanel(dom, opts) {
    var o = opts || {};
    var d = dom || (typeof document !== 'undefined' ? document : null);
    if (!d) return null;
    var box = d.getElementById('known-info');
    if (!box) return null;
    var errBox = d.getElementById('known-info-error');
    var ctrl = createController({
      sessionId: o.sessionId || null,
      fetchImpl: o.fetchImpl || defaultFetch(),
      onRender: function (state) {
        box.innerHTML = renderPanelMarkup(state);
        if (errBox) {
          errBox.textContent = state.error || '';
          if (state.error) errBox.classList.remove('hidden');
          else errBox.classList.add('hidden');
        }
        if (state.profile && typeof o.onProfile === 'function') o.onProfile(state.profile);
      }
    });

    box.addEventListener('click', function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest('[data-ki-act]') : null;
      if (!btn || !box.contains(btn)) return;
      var act = btn.getAttribute('data-ki-act');
      var field = btn.getAttribute('data-field') || '';
      var label = btn.getAttribute('data-label') || field;
      var value = btn.getAttribute('data-value') || '';
      if (act === 'cancel') return ctrl.cancel();
      if (act === 'confirm') {
        var draft = ctrl.getState().draft;
        if (!draft) return;
        if (draft.needsInput) {
          var input = box.querySelector('[data-ki-input]');
          value = input ? input.value.trim() : '';
          ctrl.updateDraftValue(value);
        }
        if (!value && draft.op !== 'clear') {
          // D1：文案称已取消，就必须真的撤掉草稿条
          ctrl.cancel();
          ctrl.setError('内容不能为空，这次修改已取消');
          return;
        }
        var op = { field: draft.field, op: draft.op };
        if (draft.op === 'remove_value') {
          op.value = draft.value;
        } else if (draft.op === 'add') {
          op.values = value.split(/[、,，]/).map(function (s) { return s.trim(); }).filter(nonEmpty);
        } else if (draft.op === 'replace') {
          op.value = value;
        }
        return ctrl.submit([op]);
      }
      if (act === 'edit') {
        return ctrl.startDraft({
          field: field, op: 'replace', label: label, value: value,
          text: '修改「' + label + '」', needsInput: true
        });
      }
      if (act === 'add') {
        return ctrl.startDraft({
          field: field, op: 'add', label: label, value: '',
          text: '为「' + label + '」新增（多个用顿号分隔）', needsInput: true
        });
      }
      if (act === 'remove_value') {
        return ctrl.startDraft({
          field: field, op: 'remove_value', label: label, value: value,
          text: '删除「' + label + '」里的「' + value + '」？', needsInput: false
        });
      }
      if (act === 'clear') {
        return ctrl.startDraft({
          field: field, op: 'clear', label: label, value: '',
          text: '撤回「' + label + '」这一项？', needsInput: false
        });
      }
    });

    ctrl.render();
    return ctrl;
  }

  return {
    OPS: OPS,
    CORRECTIONS_PATH: CORRECTIONS_PATH,
    KNOWN_INFO_PATH: KNOWN_INFO_PATH,
    esc: esc,
    isEditableField: isEditableField,
    normalizeView: normalizeView,
    buildViewModel: buildViewModel,
    renderKnownInfoMarkup: renderKnownInfoMarkup,
    renderDraftMarkup: renderDraftMarkup,
    renderPanelMarkup: renderPanelMarkup,
    buildCorrectionBatch: buildCorrectionBatch,
    applyCorrectionResult: applyCorrectionResult,
    describeError: describeError,
    createController: createController,
    initPanel: initPanel,
    updateDraftValue: function (ctrl, value) { return ctrl.updateDraftValue(value); }
  };
});
