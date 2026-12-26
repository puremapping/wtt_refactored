/* 开发/测试期 mock 传输层（K2 / K4 契约形状）
 * 仅由 web/src/known-info.js 在 ?mock=1 时动态 import，生产默认不加载。
 */
const LABELS = {
  destination: '目的地', origin: '出发地', primary: '动机',
  primary_intensity: '动机强度', secondary: '次要动机', hours: '可用时长',
  companions: '同伴', pace: '节奏', interests: '兴趣',
  avoid: '避开', must_see: '必去', summary: '一句话概括',
};
const LIST_FIELDS = ['secondary', 'interests', 'avoid', 'must_see'];

export function createMockFetch() {
  let session = null;
  let profile = null;

  function viewFromProfile() {
    const groups = [];
    Object.keys(LABELS).forEach((field) => {
      if (field === 'summary') return;
      const value = profile[field];
      if (value === undefined || value === null || value === '') return;
      const listField = LIST_FIELDS.indexOf(field) !== -1;
      if (listField && (!Array.isArray(value) || !value.length)) return;
      groups.push({
        field, label: LABELS[field], kind: listField ? 'list' : 'scalar',
        value, editable: true, list_field: listField,
      });
    });
    // 与 BE-1 build_known_info_view 对齐：primary, hours, companions, destination
    const missing = [];
    if (!profile.primary) missing.push({ field: 'primary', label: '动机', priority: 1, blocking_ready: true });
    if (!profile.hours) missing.push({ field: 'hours', label: '可用时长', priority: 2, blocking_ready: true });
    if (!profile.companions) missing.push({ field: 'companions', label: '同伴', priority: 3, blocking_ready: true });
    if (!profile.destination) missing.push({ field: 'destination', label: '目的地', priority: 4, blocking_ready: false });
    return {
      empty: groups.length === 0,
      ready: !!(profile.primary && (profile.hours || profile.companions)),
      turn: session.turn,
      groups,
      missing,
    };
  }

  function summaryFromProfile() {
    const parts = [];
    if (profile.destination) parts.push(profile.destination);
    if (profile.primary) parts.push(profile.primary);
    if (profile.companions) parts.push('和' + profile.companions + '一起');
    if (profile.must_see && profile.must_see.length) parts.push('必去：' + profile.must_see.join('、'));
    return parts.join(' · ');
  }

  function applyOps(ops) {
    const applied = [];
    ops.forEach((op) => {
      const field = op.field;
      if (op.op === 'clear') delete profile[field];
      else if (op.op === 'add') {
        const vals = op.values || (op.value != null ? [op.value] : []);
        const cur = Array.isArray(profile[field]) ? profile[field].slice() : [];
        vals.forEach((v) => { if (cur.indexOf(v) === -1) cur.push(v); });
        profile[field] = cur;
      } else if (op.op === 'remove_value') {
        const rm = op.values || (op.value != null ? [op.value] : []);
        const list = Array.isArray(profile[field]) ? profile[field] : [];
        profile[field] = list.filter((x) => rm.indexOf(x) === -1);
        if (!profile[field].length) delete profile[field];
      } else if (op.op === 'replace') {
        profile[field] = op.value !== undefined ? op.value : (op.values || []);
      }
      applied.push({ field, op: op.op, ok: true });
    });
    return applied;
  }

  const json = (data, status) => Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(data),
  });

  function initSession(sid) {
    if (session && session.sid === sid) return;
    session = { sid, turn: 6 };
    profile = {
      destination: '成都', primary: '放松', hours: 8, companions: '父母',
      must_see: ['大熊猫基地', '人民公园'], interests: ['喝茶', '散步'],
    };
  }

  return function knownInfoFetch(url, init) {
    const loc = (typeof window !== 'undefined' && window.location)
      || (typeof location !== 'undefined' ? location : { search: '' });
    const params = new URLSearchParams(loc.search || '');
    const forced = Number(params.get('mock_err') || 0);
    const method = (init && init.method) || 'GET';
    const knownInfoMatch = /^\/api\/session\/([^/]+)\/known-info$/.exec(url);
    const correctionsMatch = /^\/api\/session\/([^/]+)\/corrections$/.exec(url);
    if (knownInfoMatch && method === 'GET') {
      if (forced) return json({ detail: `mock error ${forced}` }, forced);
      initSession(decodeURIComponent(knownInfoMatch[1]));
      return json(viewFromProfile(), 200);
    }
    if (correctionsMatch && method === 'POST') {
      if (forced) return json({ detail: `mock error ${forced}` }, forced);
      const sid = decodeURIComponent(correctionsMatch[1]);
      initSession(sid);
      const body = JSON.parse((init && init.body) || '{}');
      const applied = applyOps(body.corrections || []);
      session.turn += 1;
      return json({
        ok: true, session_id: sid, profile: Object.assign({}, profile),
        summary: summaryFromProfile(), ready: viewFromProfile().ready,
        turn: session.turn, known_info: viewFromProfile(), applied,
      }, 200);
    }
    return json({ detail: 'mock: 未支持的端点' }, 404);
  };
}
