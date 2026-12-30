import { node, button, text, displayText, renderCard } from './g4-cards.js';
import { createSelection, evidenceFor, makePlan, matchingStops } from './trip-model.js';
import { createTripMap } from './trip-map.js';
import { mountPlaceImage } from './place-images.js';
import { watchPlaceEvidence } from './evidence.js';

// ── 014 US1（T008）拖拽改序、等价上下移动、手动强意图回传与确认弹窗 ──

// 文本一律经 textContent 写入；此处仅做类型收敛与控制字符清理，避免注入。
export function escapeText(value) {
  if (value === null || value === undefined) return '';
  return String(value).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '').trim();
}

function clearHost(host) {
  if (!host) return;
  if (typeof host.replaceChildren === 'function') { host.replaceChildren(); return; }
  if (Array.isArray(host.children)) { host.children.length = 0; host.textContent = ''; return; }
  host.textContent = '';
}

function stopCity(itinerary, stop) {
  return escapeText(stop && stop.city) || escapeText(itinerary && itinerary.city);
}

function stopKey(stop) {
  return JSON.stringify([escapeText(stop && stop.name), escapeText(stop && stop.city)]);
}

function defaultAt() {
  return new Date().toISOString();
}

// 拖拽改序结果：按 (名称, 城市) 回传，不串跨城同名；override 带时间戳。
export function buildReorderPayload(itinerary, from, to, at) {
  const stops = Array.isArray(itinerary && itinerary.stops) ? itinerary.stops : [];
  const count = stops.length;
  const fi = Number(from);
  const ti = Number(to);
  if (!Number.isInteger(fi) || !Number.isInteger(ti) || fi < 0 || ti < 0 || fi >= count || ti >= count) {
    throw new RangeError('改序索引超出范围');
  }
  const stamp = typeof at === 'string' && !Number.isNaN(Date.parse(at)) ? at : defaultAt();
  const moved = stops[fi];
  const next = stops.slice();
  next.splice(fi, 1);
  next.splice(ti, 0, moved);
  const city = stopCity(itinerary, moved);
  const override = {
    kind: 'reorder',
    target: escapeText(moved && moved.name),
    before: JSON.stringify({ name: escapeText(moved && moved.name), city, order: fi + 1 }),
    after: JSON.stringify({ name: escapeText(moved && moved.name), city, order: ti + 1 }),
    at: stamp,
  };
  return {
    stops: next.map((s, i) => ({
      name: escapeText(s && s.name),
      city: stopCity(itinerary, s),
      order: i + 1,
    })),
    override,
  };
}

// 等价上下移动：step 为 -1（上移）或 +1（下移）；到边界返回 null。
export function moveStopByStep(itinerary, index, step, at) {
  const stops = Array.isArray(itinerary && itinerary.stops) ? itinerary.stops : [];
  const target = index + step;
  if (step !== 1 && step !== -1) return null;
  if (index < 0 || index >= stops.length || target < 0 || target >= stops.length) return null;
  return buildReorderPayload(itinerary, index, target, at);
}

// 把改序结果应用到行程表呈现对象（返回新对象，不改原对象）。
export function applyReorder(itinerary, payload) {
  if (!itinerary || !payload || !Array.isArray(itinerary.stops)) return itinerary;
  const byKey = new Map();
  for (const s of itinerary.stops) {
    const k = stopKey({ name: s.name, city: stopCity(itinerary, s) });
    if (!byKey.has(k)) byKey.set(k, s);
  }
  const reordered = [];
  for (const item of payload.stops) {
    const orig = byKey.get(stopKey(item));
    if (!orig) return itinerary;
    reordered.push({ ...orig, ...item });
  }
  if (reordered.length !== itinerary.stops.length) return itinerary;
  return {
    ...itinerary,
    stops: reordered.map((s, i) => ({ ...s, order: i + 1 })),
    user_overrides: [...(Array.isArray(itinerary.user_overrides) ? itinerary.user_overrides : []), payload.override],
  };
}

// 模型提议覆盖用户强意图：未确认不改手动顺序；确认后才应用提议。
export function applyNeedsConfirmation(itinerary, pendingState, confirmed) {
  const state = pendingState && typeof pendingState === 'object' ? pendingState : {};
  const needs = state.needs_confirmation || null;
  const proposed = state.proposed_itinerary
    || (needs && needs.proposed_itinerary)
    || state.itinerary
    || null;
  if (confirmed !== true || !proposed || !Array.isArray(proposed.stops) || !proposed.stops.length) {
    return { itinerary, applied: false, needs_confirmation: needs };
  }
  const baseStops = Array.isArray(itinerary && itinerary.stops) ? itinerary.stops : [];
  const baseByKey = new Map();
  for (const s of baseStops) baseByKey.set(stopKey({ name: s.name, city: stopCity(itinerary, s) }), s);
  const baseByName = new Map();
  for (const s of baseStops) if (!baseByName.has(escapeText(s.name))) baseByName.set(escapeText(s.name), s);

  const proposedCity = escapeText(proposed.city) || escapeText(itinerary && itinerary.city);
  let firstChanged = null;
  const stops = proposed.stops.map((raw, i) => {
    const name = escapeText(raw && raw.name);
    const city = escapeText(raw && raw.city) || proposedCity;
    const orig = baseByKey.get(JSON.stringify([name, city])) || baseByName.get(name) || null;
    if (!firstChanged && orig && escapeText(orig.name) !== escapeText(baseStops[i] && baseStops[i].name)) {
      firstChanged = { raw, orig, index: i };
    }
    return { ...(orig || {}), ...raw, name, city, order: i + 1 };
  });

  const existing = Array.isArray(itinerary && itinerary.user_overrides) ? itinerary.user_overrides : [];
  const overrides = existing.slice();
  if (firstChanged) {
    const city = escapeText(firstChanged.raw.city) || proposedCity;
    const oldIndex = baseStops.findIndex((s) => stopKey({ name: s.name, city: stopCity(itinerary, s) })
      === JSON.stringify([firstChanged.orig.name, city]));
    overrides.push({
      kind: 'reorder',
      target: firstChanged.orig.name,
      before: JSON.stringify({ name: firstChanged.orig.name, city, order: oldIndex + 1 }),
      after: JSON.stringify({ name: firstChanged.orig.name, city, order: firstChanged.index + 1 }),
      at: typeof state.changed_at === 'string' && !Number.isNaN(Date.parse(state.changed_at))
        ? state.changed_at : defaultAt(),
    });
  }
  const nextItinerary = {
    ...itinerary,
    ...proposed,
    city: proposedCity || (itinerary && itinerary.city),
    stops,
    user_overrides: overrides,
  };
  return { itinerary: nextItinerary, applied: true, needs_confirmation: null };
}

// 确认弹窗：展示待确认动作与被覆盖的强意图；所有文本走 textContent 防注入。
// 预转义的呈现字符串先还原再写 textContent，避免二次转义。
export function renderConfirmation(host, needs_confirmation, { onConfirm, onCancel } = {}) {
  const dialog = node('div', 'g4-confirm');
  dialog.setAttribute('role', 'dialog');
  dialog.setAttribute('aria-modal', 'true');
  dialog.setAttribute('aria-label', '需要确认');
  // 窄屏友好：以 014 公共变量着色，宽度随视口收缩。
  dialog.style.cssText = 'display:grid;gap:8px;max-width:min(420px,calc(100vw - 24px));width:100%;'
    + 'padding:12px;border:1px solid var(--card-border,var(--line));border-radius:var(--card-radius,12px);'
    + 'background:var(--card-bg,var(--card));color:var(--fg);box-sizing:border-box;';
  dialog.appendChild(node('p', 'g4-confirm-title', '需要你确认'));
  const nc = needs_confirmation && typeof needs_confirmation === 'object' ? needs_confirmation : {};
  const actionDesc = displayText(nc.action_description);
  const overridden = displayText(nc.overridden_intent);
  if (actionDesc) dialog.appendChild(node('p', 'g4-confirm-action', actionDesc));
  if (overridden) dialog.appendChild(node('p', 'g4-confirm-intent', overridden));
  const state = String(nc.state || '').toLowerCase();
  const expired = state === 'expired'
    || (nc.expires_at && !Number.isNaN(Date.parse(nc.expires_at)) && Date.parse(nc.expires_at) < Date.now());
  const actions = node('div', 'g4-confirm-actions');
  actions.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;';
  if (expired) {
    actions.appendChild(node('p', 'g4-warn', '这次请示已过期，手动顺序保持不变，请重新发起。'));
  } else {
    const cancel = button('取消', () => { if (typeof onCancel === 'function') onCancel(); });
    const confirm = button('确认', () => { if (typeof onConfirm === 'function') onConfirm(); }, 'primary');
    actions.appendChild(cancel);
    actions.appendChild(confirm);
  }
  dialog.appendChild(actions);
  dialog.dataset.confirmState = expired ? 'expired' : (state || 'pending');
  if (host) {
    clearHost(host);
    host.appendChild(dialog);
  }
  return dialog;
}

export function createTripView({ selectPane, replan, onReorder } = {}) {
  const $ = s => document.querySelector(s);
  const timeline = $('#timeline') || node('div', 'timeline');
  const area = $('#result-block');
  const stale = $('#g4-stale');
  const back = $('#g4-return');
  const summary = node('div', 'g4-slot');
  const evidence = node('div', 'g4-slot');
  const rows = new Map();
  let plan, map, images, known, sources, revision = 0, dragFrom = null;
  const selection = createSelection(changed);
  const select = typeof selectPane === 'function' ? selectPane : () => {};

  function jump(el, focus = false) {
    select('trip');
    el?.focus?.({ preventScroll: true });
    el?.scrollIntoView?.({ block: 'nearest' });
  }

  function locate(version, id, origin) {
    if (!plan || version !== plan.revision) return;
    const stop = plan.stops.find(s => s.id === id);
    if (!stop) return;
    selection.select(version, id, origin);
    if (stop.coord) jump($('#g4-route'));    else jump(rows.get(id).firstChild, true);
  }

  function changed(id, origin) {
    for (const [key, row] of rows) {
      row.classList.toggle('is-current', key === id);
      if (key === id) row.firstChild.setAttribute('aria-current', 'step');
      else row.firstChild.removeAttribute('aria-current');
    }
    for (const link of summary.querySelectorAll('[data-stop]')) {
      link.setAttribute('aria-pressed', String(link.dataset.stop === id));
    }
    const current = rows.get(id);
    if (back) back.hidden = !current;
    if (back) {
      if (current) {
        const stop = plan.stops.find(s => s.id === id);
        back.textContent = '回第 ' + stop.number + ' 站';
        back.onclick = () => jump(current.firstChild, true);
      } else back.onclick = null;
    }
    map?.highlight(origin !== 'replace');
    renderSources();
    if (origin === 'map' && current) current.firstChild.scrollIntoView({ block: 'nearest' });
  }

  function renderSources() {
    evidence.replaceChildren();
    if (!plan || !sources) return;
    const stop = plan.stops.find(s => s.id === selection.id);
    if (!stop) return;
    const groups = evidenceFor(plan, stop, sources.groups);
    if (!groups.length) {
      evidence.append(node('p', 'g4-note', '该站暂无可核对的证据'));
    }
    if (groups.length) {
      const slot = node('div');
      const source = sources;
      const show = group => renderCard(slot, 'place_evidence', source.revision, {
        group, label: group.label, sources: group.citations,
        open() {
          if (source !== sources || selection.id !== stop.id) return;
          select('trip');
          source.reveal(group);
        },
      });
      if (groups.length > 1) {
        const picker = node('select', 'g4-dimension');
        picker.setAttribute('aria-label', '选择证据维度');
        for (const g of groups) {
          picker.append(node('option', '', (text(g.dimension_label) || g.dimension) + ' · ' + g.label));
        }
        picker.onchange = () => show(groups[picker.selectedIndex]);
        evidence.append(picker);
      }
      show(groups[0]);
      evidence.append(slot);
    }
    rows.get(stop.id)?.append(evidence);
  }
  watchPlaceEvidence(data => { sources = data; renderSources(); });

  // 清单每次重画都会替换节点。按当次的精确字段与站点身份重建关系。
  function syncKnown(state) {
    known = state;
    document.querySelectorAll('[data-location-action]').forEach(el => el.remove());
    if (!plan || !state) return;
    const { revision: version } = plan;
    for (const cell of document.querySelectorAll('#known-info [data-field="avoid"] .ki-cell')) {
      if (!matchingStops(plan, state.view, cell.dataset.value).length) continue;
      const warning = node('span', 'g4-warn', '行程包含这一站，请核对');
      warning.dataset.locationAction = '';
      cell.append(warning);
    }
    for (const cell of document.querySelectorAll('#known-info [data-field="must_see"] .ki-cell')) {
      const hits = matchingStops(plan, state.view, cell.dataset.value);
      if (!hits.length) {
        const hint = node('span', 'g4-note', '本次未匹配');
        hint.dataset.locationAction = '';
        cell.append(hint);
      }
      for (const stop of hits) {
        const label = '定位第 ' + stop.number + ' 站' +
          (hits.length > 1 && stop.district ? ' · ' + stop.district : '');
        const forward = button(label, () => locate(version, stop.id, 'known'));
        forward.dataset.locationAction = '';
        cell.append(forward);
        const toList = button('必去 · 查看清单', () => jump(forward, !state.draft));
        toList.dataset.locationAction = '';
        rows.get(stop.id).querySelector('.g4-row-actions').append(toList);
      }
    }
  }

  function details(data) {
    const narrative = $('#narrative');
    if (narrative) narrative.textContent = text(data.narrative);
    const assessment = $('#assessment');
    if (!assessment) return;
    assessment.replaceChildren();
    const a = data.assessment || {};
    if (['低', '中', '高'].includes(a.intensity)) {
      assessment.append(node('p', '', '整体强度 · ' + a.intensity));
    }
    for (const value of [a.strength, a.suggestion]) {
      if (text(value)) assessment.append(node('p', 'a-line', value));
    }
    if (Array.isArray(data.risks)) {
      data.risks.map(text).filter(Boolean).forEach(r => assessment.append(node('p', 'risk', r)));
    }
  }

  function applyLocalReorder(from, to) {
    const [moved] = plan.stops.splice(from, 1);
    plan.stops.splice(to, 0, moved);
    plan.stops.forEach((s, i) => { s.number = i + 1; });
    rows.clear();
    timeline.replaceChildren();
    images?.abort();
    images = new AbortController();
    for (const stop of plan.stops) renderStop(stop, revision, images.signal);
    map?.destroy();
    map = mountMap();
    summary.replaceChildren();
    renderCard(summary, 'trip', revision, { plan, select: locate, open });
    changed(selection.id, 'replace');
  }

  function mountMap() {
    const host = $('#map');
    if (!host || !host.parentElement?.querySelector?.('.g4-map-tools')) return null;
    try { return createTripMap(host, plan, selection); } catch { return null; }
  }

  // 用户本地拖拽/上下移属强意图，乐观即时生效；回传 /api/itinerary/modify 由页面注入。
  // 本地操作不进入「模型覆盖用户强意图」的确认门。
  function emitReorder(from, to) {
    if (!plan || !Number.isInteger(from) || !Number.isInteger(to) || from === to) return null;
    const it = {
      city: plan.city,
      stops: plan.stops.map((s, i) => ({ name: s.name, city: plan.city, order: i + 1 })),
    };
    let payload;
    try { payload = buildReorderPayload(it, from, to, new Date().toISOString()); } catch { return null; }
    applyLocalReorder(from, to);
    if (typeof onReorder === 'function') onReorder(payload, { from, to });
    return payload;
  }

  function renderStop(s, version, signal) {
    const row = node('article', 'g4-stop');
    const link = button('', () => locate(version, s.id, 'timeline'), 'g4-stop-head');
    const body = node('span', 'g4-stop-body');
    body.append(node('strong', '', s.name), node('span', 'g4-note', [
      s.district, s.duration && '停留约 ' + s.duration + ' 分钟', !s.coord && '未定位',
    ].filter(Boolean).join(' · ')));
    link.append(node('span', 'g4-number', s.number), body, node('time', '', s.arrive));
    row.append(link);
    const info = [s.level, s.metro && s.metro.slice(0, 14), s.crowd != null && '人流 ' + s.crowd];
    const extra = node('div', 'g4-stop-extra');
    if (info.some(Boolean)) extra.append(node('p', 'g4-note', info.filter(Boolean).join(' · ')));
    if (s.reasons.length) extra.append(node('p', '', s.reasons.join('，')));
    const actions = node('div', 'g4-row-actions');
    const index = plan.stops.indexOf(s);
    const up = button('上移', () => emitReorder(index, index - 1));
    if (index <= 0) up.disabled = true;
    const down = button('下移', () => emitReorder(index, index + 1));
    if (index >= plan.stops.length - 1) down.disabled = true;
    actions.append(button('查看依据', () => {
      selection.select(version, s.id, 'timeline');
      evidence.scrollIntoView({ block: 'nearest' });
    }), up, down);
    if (s.coord) actions.append(button('看地图', () => locate(version, s.id, 'timeline'), 'ghost g4-locate'));
    extra.append(actions);
    row.append(extra);
    row.setAttribute('draggable', 'true');
    row.dataset.stopIndex = String(index);
    row.addEventListener('dragstart', event => {
      dragFrom = index;
      event.dataTransfer?.setData?.('text/plain', String(index));
    });
    row.addEventListener('dragover', event => { event.preventDefault?.(); });
    row.addEventListener('drop', event => {
      event.preventDefault?.();
      const raw = dragFrom != null ? dragFrom : Number(event.dataTransfer?.getData?.('text/plain'));
      dragFrom = null;
      if (Number.isInteger(raw) && raw !== index) emitReorder(raw, index);
    });
    if (plan.stops.filter(other => other.name === s.name).length === 1) {
      mountPlaceImage(extra, plan.city, s.name, signal).catch(() => {});
    }
    rows.set(s.id, row);
    timeline.append(row);
  }

  function clear() {
    map?.destroy();
    map = null;
    images?.abort();
    back.onclick = null;
    if (back) back.hidden = true;
    rows.clear();
    timeline.replaceChildren();
    evidence.remove();
    if (summary.isConnected) {
      summary.replaceWith(button('行程已更新 · 查看当前行程', open));
    }
    summary.replaceChildren();
    if (stale) {
      stale.hidden = true;
      stale.replaceChildren();
    }
  }

  function open() {
    if (!plan) return;
    jump($('#g4-title'), true);
    if ($('#trip')) $('#trip').scrollTop = 0;
  }

  function render(data, host, modifying = false) {
    const next = makePlan(data, revision + 1, modifying ? plan : null);
    if (!next) return false;
    clear();
    plan = next;
    plan.assumptions = Array.isArray(data.assumptions) ? data.assumptions : [];
    plan.user_overrides = Array.isArray(data.user_overrides) ? data.user_overrides : [];
    revision = next.revision;
    selection.replace(plan);
    images = new AbortController();
    area?.classList.remove('hidden');
    const title = $('#g4-title');
    if (title) title.textContent = (plan.city || '今日') + ' · ' + plan.stops.length + ' 站';
    const total = $('#g4-total');
    if (total) total.textContent = plan.distance == null ? '' : '约 ' + plan.distance + ' 公里（估算）';
    const empty = plan.stops.length === 0;
    const route = $('#g4-route');
    if (route) route.hidden = empty;
    const share = $('#btn-share');
    if (share) share.hidden = empty;
    details(data);
    if (empty) {
      timeline.append(node('p', 'g4-note', '没有可安排的站点，请调整时长或偏好'));
    } else {
      for (const stop of plan.stops) renderStop(stop, revision, images.signal);
      renderCard(summary, 'trip', revision, { plan, select: locate, open });
      host?.append(summary);
      map = mountMap();
    }
    syncKnown(known);
    changed(selection.id, 'replace');
    return true;
  }

  $('#g4-skip')?.addEventListener('click', () => jump($('#g4-list-title'), true));
  $('#g4-show-known')?.addEventListener('click', () => jump($('#known-info')?.parentElement || $('#g4-list-title')));
  return {
    render, syncKnown, open,
    get plan() { return plan; },
    resize() { map?.resize?.(); },
    markStale(reason, retry = true) {
      if (!plan || !stale) return;
      stale.hidden = false;
      stale.replaceChildren(node('p', '', reason));
      if (retry) stale.append(button('重新安排', replan));
    },
    reset() {
      clear();
      known = plan = null;
      selection.replace(null);
      area.classList.add('hidden');
    },
  };
}

// ── 014 US2（T016）会话级位置：手动为主 + 可选定位授权 + 清空，不长期保存 ──

export const LOCATION_SOURCES = ['manual_input', 'optional_location_grant'];

export function normalizeCoordinates(value) {
  let lon, lat;
  if (value && typeof value === 'object') {
    lon = value.lon !== undefined ? value.lon : value.longitude;
    lat = value.lat !== undefined ? value.lat : value.latitude;
  } else if (Array.isArray(value) && value.length === 2) {
    lon = value[0]; lat = value[1];
  } else {
    throw new Error('坐标必须为含 lon/lat 的对象或二元组');
  }
  const lonF = Number(lon), latF = Number(lat);
  if (!Number.isFinite(lonF) || !Number.isFinite(latF)) throw new Error('坐标必须为有限数值');
  if (lonF < -180 || lonF > 180 || latF < -90 || latF > 90) throw new Error('坐标超出经纬度合法范围');
  return { lat: latF, lon: lonF };
}

export function parseManualLocation(text) {
  const raw = text === undefined || text === null ? '' : String(text).trim();
  if (!raw) return { ok: false, coordinates: null, cityHint: null, error: '位置不能为空' };
  // 尝试 "lat,lon" / "lat lon" / "lat;lon"
  const m = raw.match(/^(-?\d+(?:\.\d+)?)\s*[,\s;]\s*(-?\d+(?:\.\d+)?)$/);
  if (m) {
    const a = Number(m[1]), b = Number(m[2]);
    // 约定 "纬度,经度"；若第一个在 [-90,90]、第二个在 [-180,180] 视为 lat,lon
    if (Math.abs(a) <= 90 && Math.abs(b) <= 180) {
      try {
        const coords = normalizeCoordinates({ lat: a, lon: b });
        return { ok: true, coordinates: coords, cityHint: null, error: null };
      } catch (e) {
        return { ok: false, coordinates: null, cityHint: null, error: String(e.message) };
      }
    }
    // 反向：lon,lat
    if (Math.abs(a) <= 180 && Math.abs(b) <= 90) {
      try {
        const coords = normalizeCoordinates({ lat: b, lon: a });
        return { ok: true, coordinates: coords, cityHint: null, error: null };
      } catch (e) {
        return { ok: false, coordinates: null, cityHint: null, error: String(e.message) };
      }
    }
  }
  // JSON 形式
  try {
    const obj = JSON.parse(raw);
    const coords = normalizeCoordinates(obj);
    return { ok: true, coordinates: coords, cityHint: null, error: null };
  } catch (_) { /* fall through */ }
  // 其余视为城市/地点文本（city_hint），不编造坐标
  return { ok: true, coordinates: null, cityHint: raw, error: null };
}

export function buildSessionCoordinatesPayload(input) {
  const i = input && typeof input === 'object' ? input : {};
  const coords = (i.coordinates === null || i.coordinates === undefined) ? null : normalizeCoordinates(i.coordinates);
  return {
    session_id: String(i.sessionId || i.session_id || '').trim(),
    coordinates: coords,
    source: LOCATION_SOURCES.includes(i.source) ? i.source : 'manual_input',
    city_hint: (i.cityHint === undefined ? i.city_hint : i.cityHint) || null,
  };
}

export function buildWeatherQuery(input) {
  const i = input && typeof input === 'object' ? input : {};
  const q = {};
  if (i.sessionId || i.session_id) q.session_id = String(i.sessionId || i.session_id).trim();
  const coords = i.coordinates;
  if (coords && typeof coords === 'object') {
    if (Number.isFinite(coords.lat)) q.lat = coords.lat;
    if (Number.isFinite(coords.lon)) q.lon = coords.lon;
  }
  const source = i.source;
  if (source) q.source = source;
  const cityHint = i.cityHint !== undefined ? i.cityHint : i.city_hint;
  if (cityHint) q.city_hint = cityHint;
  const manualCondition = i.manualCondition !== undefined ? i.manualCondition : i.manual_condition;
  if (manualCondition) q.manual_condition = String(manualCondition).trim().toLowerCase();
  if (i.date) q.date = String(i.date);
  if (i.city) q.city = String(i.city);
  return { path: '/api/weather', query: q };
}

export function isGrantConsentValid(consentExpiresAt, now) {
  if (!consentExpiresAt) return false;
  const nowMs = typeof now === 'string' ? Date.parse(now) : (now instanceof Date ? now.getTime() : Number(now));
  const expMs = Date.parse(consentExpiresAt);
  if (Number.isNaN(expMs) || Number.isNaN(nowMs)) return false;
  return expMs > nowMs;
}

export function createLocationApi(fetchImpl) {
  const f = typeof fetchImpl === 'function' ? fetchImpl : globalThis.fetch;
  async function call(method, url, body) {
    const init = { method, headers: { 'Content-Type': 'application/json' } };
    if (body !== undefined) init.body = JSON.stringify(body);
    const res = await f(url, init);
    let data = {};
    try { data = await res.json(); } catch (_) { data = {}; }
    if (!res.ok) {
      const err = new Error((data && (data.detail || data.error)) || ('请求失败 (' + res.status + ')'));
      err.status = res.status;
      err.detail = (data && (data.detail || data.error)) || '';
      throw err;
    }
    return data || {};
  }
  return {
    async saveCoordinates(payload) {
      return call('POST', '/api/weather/coordinates', payload);
    },
    async clearCoordinates(payload) {
      const p = payload && typeof payload === 'object' ? payload : {};
      return call('POST', '/api/weather/coordinates', {
        session_id: p.sessionId || p.session_id,
        coordinates: null,
        source: 'manual_input',
        city_hint: null,
      });
    },
    async getCoordinates(sessionId) {
      return call('GET', '/api/weather/coordinates?session_id=' + encodeURIComponent(sessionId));
    },
    async fetchWeather(params) {
      const q = buildWeatherQuery(params || {});
      const url = q.path + '?' + new URLSearchParams(q.query).toString();
      return call('GET', url);
    },
    async adoptBackup(payload) {
      return call('POST', '/api/weather/backup/adopt', payload);
    },
  };
}

export function mountLocationBar(host, options) {
  const opts = options && typeof options === 'object' ? options : {};
  const sessionId = String(opts.sessionId || opts.session_id || '').trim();
  const api = opts.api && typeof opts.api === 'object' ? opts.api : createLocationApi(globalThis.fetch);
  const geolocation = opts.geolocation !== undefined ? opts.geolocation : (typeof navigator !== 'undefined' ? navigator.geolocation : null);
  const nowFn = typeof opts.now === 'function' ? opts.now : () => (opts.now instanceof Date ? opts.now : new Date());
  const ttlMs = Number.isFinite(opts.ttlMs) ? opts.ttlMs : 6 * 3600 * 1000;

  const state = {
    sessionId,
    coordinates: null,
    source: 'manual_input',
    cityHint: null,
    consentExpiresAt: null,
    status: 'idle',
    message: '位置仅用于本次排线与天气，清空或会话结束后不再使用，不会写入画像或长期保存。',
    cleared: false,
  };

  function nowIso() { const d = nowFn(); return d instanceof Date ? d.toISOString() : new Date(d).toISOString(); }

  function clearNode(n) {
    if (!n) return;
    if (typeof n.replaceChildren === 'function') { n.replaceChildren(); return; }
    if (Array.isArray(n.children)) n.children.length = 0;
    try { n.textContent = ''; } catch (_) {}
  }

  function render() {
    if (!host) return;
    clearNode(host);
    const box = node('fieldset', 'g4-location-bar');
    box.setAttribute('aria-label', '会话级位置');
    appendSafe(box, node('legend', '', '本次出发位置（仅本会话）'));

    const input = node('input', 'g4-location-input');
    input.type = 'text';
    input.placeholder = '输入 纬度,经度 或城市/地点（手动为主）';
    input.value = state.cityHint || (state.coordinates ? (state.coordinates.lat + ',' + state.coordinates.lon) : '');
    box.appendChild(input);

    const manualBtn = button('手动设置', async () => {
      const parsed = parseManualLocation(input.value);
      if (!parsed.ok) { state.status = 'error'; state.message = parsed.error || '位置格式不合法'; render(); return; }
      state.coordinates = parsed.coordinates;
      state.cityHint = parsed.cityHint;
      state.source = 'manual_input';
      state.consentExpiresAt = null;
      state.cleared = false;
      state.status = 'saving';
      state.message = '正在保存位置…';
      render();
      try {
        const payload = buildSessionCoordinatesPayload({ sessionId, coordinates: state.coordinates, source: state.source, cityHint: state.cityHint });
        await api.saveCoordinates(payload);
        state.status = 'manual';
        state.message = parsed.coordinates
          ? '已设置手动坐标，仅本次会话使用。'
          : '已设置地点「' + state.cityHint + '」，仅本次会话使用。';
      } catch (err) {
        state.status = 'error';
        state.message = (err && (err.detail || err.message)) || '保存位置失败';
      }
      render();
    }, 'primary small');
    manualBtn.dataset.loc = 'manual';

    const grantBtn = button('使用定位（可选授权）', async () => {
      if (!geolocation || typeof geolocation.getCurrentPosition !== 'function') {
        state.status = 'error';
        state.message = '当前环境不支持定位，可直接手动输入位置；不影响排线与天气预览。';
        render();
        return;
      }
      state.status = 'locating';
      state.message = '正在请求定位授权…';
      render();
      geolocation.getCurrentPosition(
        async (pos) => {
          const coords = { lat: pos.coords.latitude, lon: pos.coords.longitude };
          try {
            state.coordinates = normalizeCoordinates(coords);
            state.cityHint = null;
            state.source = 'optional_location_grant';
            state.consentExpiresAt = new Date(Date.parse(nowIso()) + ttlMs).toISOString();
            state.cleared = false;
            const payload = buildSessionCoordinatesPayload({ sessionId, coordinates: state.coordinates, source: state.source, cityHint: null });
            await api.saveCoordinates(payload);
            state.status = 'granted';
            state.message = '已授权定位，有效期至 ' + state.consentExpiresAt + '，仅本次会话使用。';
          } catch (err) {
            state.status = 'error';
            state.message = (err && (err.detail || err.message)) || '定位保存失败';
          }
          render();
        },
        (err) => {
          state.status = 'denied';
          state.coordinates = null;
          state.cityHint = null;
          state.source = 'manual_input';
          state.consentExpiresAt = null;
          state.message = '定位授权被拒绝，可继续手动输入；不影响排线与天气预览。';
          render();
        }
      );
    }, 'ghost small');
    grantBtn.dataset.loc = 'grant';

    const clearBtn = button('清空', async () => {
      state.status = 'clearing';
      state.message = '正在清空位置…';
      render();
      try {
        await api.clearCoordinates({ sessionId });
      } catch (_) { /* 清空失败也不保留旧坐标 */ }
      state.coordinates = null;
      state.cityHint = null;
      state.source = 'manual_input';
      state.consentExpiresAt = null;
      state.cleared = true;
      state.status = 'cleared';
      state.message = '已清空，后续排线与天气不再使用旧坐标，且不会长期保存。';
      render();
    }, 'ghost small');
    clearBtn.dataset.loc = 'clear';

    const actions = node('div', 'g4-location-actions');
    actions.appendChild(manualBtn);
    actions.appendChild(grantBtn);
    actions.appendChild(clearBtn);
    box.appendChild(actions);

    const status = node('p', 'g4-location-status', state.message);
    status.setAttribute('role', 'status');
    box.appendChild(status);
    appendSafe(box, node('p', 'g4-note', '位置仅用于本次排线与天气，清空或会话结束后不再使用，不会写入画像或长期保存。'));

    if (host) {
      if (typeof host.appendChild === 'function') host.appendChild(box);
      else if (Array.isArray(host.children)) host.children.push(box);
    }
  }

  function appendSafe(parent, child) {
    if (typeof parent.appendChild === 'function') parent.appendChild(child);
    else if (Array.isArray(parent.children)) parent.children.push(child);
  }

  render();
  return {
    getState: () => ({ ...state, coordinates: state.coordinates ? { ...state.coordinates } : null }),
    setManualText: (text) => { /* no-op helper for tests */ },
    grant: async () => { /* tests use button */ },
    clear: async () => { /* tests use button */ },
    root: host,
  };
}
