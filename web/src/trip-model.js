import { text } from './g4-cards.js';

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
      legs.push({ to: s.id, path: [prev.coord, s.coord] });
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
