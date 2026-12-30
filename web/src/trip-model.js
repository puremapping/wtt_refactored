import { text } from './g4-cards.js';

const REFERENCE_LABEL = '用时参考';
const PRECISE_LABEL = '精准路线';

function preciseRoute(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const source = text(raw.source);
  const routeId = text(raw.route_id);
  if (!source && !routeId) return null;
  return {
    source, route_id: routeId,
    id_basis: text(raw.id_basis),
    time_basis: text(raw.time_basis) || PRECISE_LABEL,
  };
}

function timeBasis(data, stops) {
  const raw = data?.time_basis;
  let kind = 'reference';
  let label = '';
  let source = '';
  let marker = '';
  if (typeof raw === 'string') {
    label = text(raw);
    if (label.includes('精准')) kind = 'precise';
  } else if (raw && typeof raw === 'object') {
    if (raw.kind === 'precise') kind = 'precise';
    label = text(raw.label);
    source = text(raw.source);
    marker = text(raw.marker);
  }
  const precise = data?.precise_route;
  if (precise && typeof precise === 'object') {
    if (text(precise.time_basis).includes('精准') ||
        (Array.isArray(precise.legs) && precise.legs.length)) kind = 'precise';
    source = source || text(precise.source);
    marker = marker || text(precise.route_id);
  }
  if (kind === 'precise') {
    const sources = [...new Set(stops.map(s => s.precise_route?.source).filter(Boolean))];
    source = source || sources.join('/');
    return { kind, label: label && !label.includes('参考') ? label : PRECISE_LABEL, source, marker };
  }
  // 默认与降级一律披露为「用时参考」，不把估算值包装成精准导航。
  return { kind: 'reference', label: REFERENCE_LABEL, source: source || 'route_estimate', marker };
}

function project(stop) {
  const { lat, lon } = stop;
  // Leaflet Web Mercator 的投影范围。不把 null 和空字符串转成 0。
  const valid = Number.isFinite(lat) && Math.abs(lat) <= 85.05112878 &&
    Number.isFinite(lon) && Math.abs(lon) <= 180;
  return {
    name: text(stop.name), district: text(stop.district), address: text(stop.address),
    coord: valid ? [lat, lon] : null, arrive: text(stop.arrive) || '时间待定',
    duration: Number.isFinite(stop.duration_min) && stop.duration_min > 0 ? stop.duration_min : null,
    metro: text(stop.metro), level: text(stop.level),
    crowd: Number.isFinite(stop.crowd) ? Math.round(stop.crowd) : null,
    reasons: Array.isArray(stop.reasons) ? stop.reasons.map(text).filter(Boolean) : [],
    precise_route: preciseRoute(stop.precise_route),
  };
}

function key(stop) {
  if (!stop.address && !stop.coord) return null;
  return JSON.stringify([stop.name, stop.district, stop.address, stop.coord]);
}

function unique(stops) {
  const byKey = new Map();
  for (const stop of stops) {
    const k = key(stop);
    if (k) byKey.set(k, byKey.has(k) ? null : stop);
  }
  return byKey;
}

export function makePlan(data, revision, previous = null) {
  if (!Array.isArray(data?.stops) || data.stops.some(s => !text(s?.name))) return null;
  const city = text(data.city);
  const stops = data.stops.map(project);
  const before = unique(city && previous?.city === city ? previous.stops : []);
  const after = unique(stops);
  stops.forEach((stop, i) => {
    const k = key(stop);
    stop.id = (after.get(k) && before.get(k)?.id) || 's' + revision + '-' + i;
    stop.number = i + 1;
  });
  const km = data.total_distance_km;
  return {
    revision, stops, city,
    time_basis: timeBasis(data, stops),
    distance: Number.isFinite(km) && km >= 0 ? km : null,
    hours: Number.isFinite(data.hours) && data.hours > 0 ? data.hours : null,
  };
}

export function routeLayers(stops) {
  const points = new Map();
  const legs = [];
  stops.forEach((s, i) => {
    if (!s.coord) return;
    const k = s.coord.join(',');
    if (!points.has(k)) points.set(k, []);
    points.get(k).push(s);
    const prev = stops[i - 1];
    if (prev?.coord && prev.coord.join(',') !== k) {
      const leg = { to: s.id, path: [prev.coord, s.coord] };
      // 仅实际带有精准路段的站点附上逐段出处，参考段保持原样。
      const p = s.precise_route;
      if (p) Object.assign(leg, {
        source: p.source, route_id: p.route_id, id_basis: p.id_basis, time_basis: p.time_basis,
      });
      legs.push(leg);
    }
  });
  return { points: [...points.values()], legs };
}
export function createSelection(onChange) {
  let plan = null;
  let selectedStopId = null;
  return {
    get id() { return selectedStopId; },
    replace(next) {
      plan = next;
      if (!plan?.stops.some(s => s.id === selectedStopId)) selectedStopId = null;
    },
    select(revision, id, origin) {
      if (!plan || revision !== plan.revision || id === selectedStopId) return;
      if (id !== null && !plan.stops.some(s => s.id === id)) return;
      selectedStopId = id;
      onChange(id, origin);
    },
  };
}

export function matchingStops(plan, view, name) {
  if (!plan?.city || !name) return [];
  const city = view?.groups.find(g => g.field === 'destination')?.value;
  if (city !== plan.city) return [];
  return plan.stops.filter(s => s.name === name);
}

// 只按当前城市、唯一站名与维度取证据。冲突优先，不选择性隐藏不利来源。
export function evidenceFor(plan, stop, groups) {
  if (!plan?.city || !stop || plan.stops.filter(s => s.name === stop.name).length !== 1) return [];
  const statuses = ['conflicting', 'divergent_opinion', 'single_source', 'consistent'];
  const hits = groups.filter(g => g?.city === plan.city && g.name === stop.name && text(g.dimension));
  return hits.filter(g => hits.filter(other => other.dimension === g.dimension).length === 1 &&
    statuses.includes(g.status) && Array.isArray(g.citations) &&
    g.citations.length && g.citations.every(c => c && typeof c === 'object'))
    .sort((a, b) => statuses.indexOf(a.status) - statuses.indexOf(b.status));
}
