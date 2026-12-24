/* 开发/测试期 mock 端点（K2 / K4 契约形状）
 *
 * ⚠️ 仅当对话页 URL 带 ?mock=1 时由 Jinja 模板条件加载；
 *    生产默认路径不引入本脚本，也不展示任何 mock 数据。
 * 契约来源：specs/005-known-info-list/contracts/known-info-contracts.md
 *  - K4 KnownInfoView: empty / ready / turn / groups[] / missing[]
 *  - K2 POST /api/session/{sid}/corrections 请求与 CorrectionResult 响应
 */
(function (root) {
  'use strict';
  if (!root) return;

  var LABELS = {
    destination: '目的地', origin: '出发地', primary: '动机',
    primary_intensity: '动机强度', secondary: '次要动机', hours: '可用时长',
    companions: '同伴', pace: '节奏', interests: '兴趣',
    avoid: '避开', must_see: '必去', summary: '一句话概括'
  };
  var LIST_FIELDS = ['secondary', 'interests', 'avoid', 'must_see'];

  var session = null;
  var profile = null;

  function viewFromProfile() {
    var groups = [];
    Object.keys(LABELS).forEach(function (field) {
      if (field === 'summary') return;
      var value = profile[field];
      if (value === undefined || value === null || value === '') return;
      var listField = LIST_FIELDS.indexOf(field) !== -1;
      if (listField && (!Array.isArray(value) || !value.length)) return;
      groups.push({
        field: field,
        label: LABELS[field],
        kind: listField ? 'list' : 'scalar',
        value: value,
        editable: true,
        list_field: listField
      });
    });
    var missing = [];
    if (!profile.primary) missing.push({ field: 'primary', label: '动机', priority: 1, blocking_ready: true });
    if (!profile.hours) missing.push({ field: 'hours', label: '可用时长', priority: 2, blocking_ready: true });
    if (!profile.companions) missing.push({ field: 'companions', label: '同伴', priority: 3, blocking_ready: true });
    if (!profile.destination) missing.push({ field: 'destination', label: '目的地', priority: 4, blocking_ready: false });
    return {
      empty: groups.length === 0,
      ready: !!(profile.primary && (profile.hours || profile.companions)),
      turn: session.turn,
      groups: groups,
      missing: missing
    };
  }

  function summaryFromProfile() {
    var parts = [];
    if (profile.destination) parts.push(profile.destination);
    if (profile.primary) parts.push(profile.primary);
    if (profile.companions) parts.push('和' + profile.companions + '一起');
    if (profile.must_see && profile.must_see.length) parts.push('必去：' + profile.must_see.join('、'));
    return parts.join(' · ');
  }

  function applyOps(ops) {
    var applied = [];
    ops.forEach(function (op) {
      var field = op.field;
      if (op.op === 'clear') {
        delete profile[field];
      } else if (op.op === 'add') {
        var vals = op.values || (op.value != null ? [op.value] : []);
        var cur = Array.isArray(profile[field]) ? profile[field].slice() : [];
        vals.forEach(function (v) { if (cur.indexOf(v) === -1) cur.push(v); });
        profile[field] = cur;
      } else if (op.op === 'remove_value') {
        var rm = op.values || (op.value != null ? [op.value] : []);
        var list = Array.isArray(profile[field]) ? profile[field] : [];
        profile[field] = list.filter(function (x) { return rm.indexOf(x) === -1; });
        if (!profile[field].length) delete profile[field];
      } else if (op.op === 'replace') {
        profile[field] = op.value !== undefined ? op.value : (op.values || []);
      }
      applied.push({ field: field, op: op.op, ok: true });
    });
    return applied;
  }

  function json(data, status) {
    return Promise.resolve({
      ok: status >= 200 && status < 300,
      status: status,
      json: function () { return Promise.resolve(data); }
    });
  }

  function initSession(sid) {
    if (session && session.sid === sid) return;
    session = { sid: sid, turn: 6 };
    profile = {
      destination: '成都',
      primary: '放松',
      hours: 8,
      companions: '父母',
      must_see: ['大熊猫基地', '人民公园'],
      interests: ['喝茶', '散步']
    };
  }

  root.KnownInfoFetch = function (url, init) {
    var params = new URLSearchParams(root.location.search);
    var forced = Number(params.get('mock_err') || 0);
    var method = (init && init.method) || 'GET';
    var knownInfoMatch = /^\/api\/session\/([^/]+)\/known-info$/.exec(url);
    var correctionsMatch = /^\/api\/session\/([^/]+)\/corrections$/.exec(url);

    if (knownInfoMatch && method === 'GET') {
      if (forced) return json({ detail: 'mock error ' + forced }, forced);
      initSession(decodeURIComponent(knownInfoMatch[1]));
      return json(viewFromProfile(), 200);
    }
    if (correctionsMatch && method === 'POST') {
      if (forced) return json({ detail: 'mock error ' + forced }, forced);
      var sid = decodeURIComponent(correctionsMatch[1]);
      initSession(sid);
      var body = JSON.parse((init && init.body) || '{}');
      var applied = applyOps(body.corrections || []);
      session.turn += 1;
      return json({
        ok: true,
        session_id: sid,
        profile: Object.assign({}, profile),
        summary: summaryFromProfile(),
        ready: viewFromProfile().ready,
        turn: session.turn,
        known_info: viewFromProfile(),
        applied: applied
      }, 200);
    }
    return json({ detail: 'mock: 未支持的端点' }, 404);
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
