import { button, node } from './g4-cards.js';
import { routeLayers } from './trip-model.js';

// 不加载远程脚本、瓦片或地名。只有站点的相对位置，不能用于导航。
async function library() {
  const [L, license] = await Promise.all([
    import('leaflet'), import('leaflet/LICENSE?raw'), import('leaflet/dist/leaflet.css'),
  ]);
  document.querySelector('#g4-legal').textContent = license.default;
  return L;
}

function basisNote(plan, stop = null, leg = null) {
  const basis = plan.time_basis || { kind: 'reference', label: '用时参考' };
  const provenance = leg?.source ? leg : (stop?.precise_route?.source ? stop.precise_route : null);
  if (provenance) {
    return '本段来源：' + provenance.source +
      (provenance.time_basis ? '（' + provenance.time_basis + '）' : '');
  }
  // 未选中具体站时给全览口径；选中参考段时只标「用时参考」，不借用精准来源。
  if (basis.kind === 'precise' && !stop) {
    const sources = [...new Set(plan.stops.map(s => s.precise_route?.source).filter(Boolean))];
    const mixed = plan.stops.some(s => !s.precise_route);
    return '逐段来源：' + (sources.join('、') || basis.source || '精准路线') +
      (mixed ? '；其余用时参考' : '');
  }
  return '用时参考';
}

export function fitRoute(map, points) {
  if (points.length === 1) map.setView(points[0][0].coord, 13, { animate: false });
  if (points.length > 1) map.fitBounds(points.map(group => group[0].coord), {
    paddingTopLeft: [32, 32], paddingBottomRight: [66, 44], maxZoom: 16, animate: false,
  });
}

export function createTripMap(host, plan, selection, load = library) {
  const { points, legs } = routeLayers(plan.stops);
  const panel = host.parentElement;
  const tools = panel.querySelector('.g4-map-tools');
  const fit = tools.querySelector('[data-fit]');
  const gesture = tools.querySelector('[data-gesture]');
  const tip = panel.querySelector('.g4-map-note');
  const nearby = panel.querySelector('.g4-nearby');
  let map, L, timer, observer, frame, disposed = false, overview = true, loading = false;
  const lines = [], markers = [];
  const lifetime = new AbortController();
  let controls = new AbortController();
  const listen = (el, event, fn) => el.addEventListener(event, fn, { signal: controls.signal });
  function closePicker() {
    nearby.hidden = true;
    nearby.replaceChildren();
  }

  function select(id) {
    closePicker();
    selection.select(plan.revision, id, 'map');
  }
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  function destroy() {
    disposed = true;
    lifetime.abort();
    controls.abort();
    closePicker();
    observer?.disconnect();
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    map?.remove();
    map = null;
    host.replaceChildren();
    host.classList.remove('leaflet-container');
    tools.hidden = true;
    tip.textContent = '';
  }

  function highlight(center = true) {
    if (!map) return;
    closePicker();
    const id = selection.id;
    const stop = plan.stops.find(s => s.id === id);
    for (const { el, group, marker } of markers) {
      const active = group.some(s => s.id === id);
      el.classList.toggle('is-current', active);
      el.setAttribute('aria-pressed', String(active));
      marker.setZIndexOffset(active ? 1000 : 0);
    }
    for (const { layer, to } of lines) {
      const active = to === id;
      layer.setStyle({ weight: active ? 5 : 3, dashArray: active ? null : '6 6' });
    }
    const leg = legs.find(item => item.to === id);
    tip.textContent = (stop ? stop.number + ' · ' + stop.name +
      (stop.coord ? '　' + stop.arrive : ' · 未定位') : '全览 · ' +
      plan.stops.filter(s => s.coord).length + '/' + plan.stops.length + ' 站已定位') +
      '　' + basisNote(plan, stop, leg) +
      '　访问顺序示意，非导航';
    if (center && stop?.coord && host.clientWidth) {
      overview = false;
      map.panInside(stop.coord, {
        paddingTopLeft: [32, 32], paddingBottomRight: [66, 44],
        animate: !reduced(), duration: 0.16,
      });
    }
  }

  function interaction(enabled) {
    const on = enabled || !matchMedia('(max-width: 900px)').matches;
    for (const handler of [map.dragging, map.touchZoom, map.doubleClickZoom]) {
      if (on) handler.enable(); else handler.disable();
    }
    host.classList.toggle('g4-embedded', !on);
    gesture.textContent = enabled ? '完成' : '操作地图';
    gesture.setAttribute('aria-pressed', String(enabled));
  }

  function activate(group) {
    const center = map.latLngToContainerPoint(group[0].coord);
    const hits = points.filter(other =>
      center.distanceTo(map.latLngToContainerPoint(other[0].coord)) < 30).flat();
    if (hits.length <= 1) { select(group[0].id); return; }
    // 同址或缩小后重叠时，按最终站序给出全部可选到访。
    nearby.replaceChildren(node('p', 'g4-note', '这些站点位置相近，请选择'));
    for (const s of hits.sort((a, b) => a.number - b.number)) {
      nearby.append(button(s.number + ' · ' + s.name, () => {
        select(s.id);
        host.focus({ preventScroll: true });
      }));
    }
    nearby.hidden = false;
    nearby.querySelector('button').focus();
  }

  // 标签只占用空白区域。文字来自纯文本属性，狭窄或相邻处只留编号。
  function labels() {
    const positions = markers.map(({ group }) => map.latLngToContainerPoint(group[0].coord));
    const occupied = positions.map(p => [p.x - 20, p.y - 20, p.x + 20, p.y + 20]);
    markers.forEach(({ el, group }, i) => {
      const { x, y } = positions[i];
      delete el.dataset.label;
      if (group.length !== 1 || y < 16 || y > host.clientHeight - 16) return;
      const space = matchMedia('(max-width: 900px)').matches ? 4 : 60;
      const width = Math.min(110, group[0].name.length * 14 + 16);
      for (const offset of [24, -24 - width]) {
        const left = x + offset, right = left + width;
        if (left < 4 || right > host.clientWidth - space ||
            occupied.some(([l, t, r, b]) => l < right && r > left && t < y + 15 && b > y - 15)) continue;
        el.dataset.label = group[0].name;
        el.classList.toggle('g4-left', offset < 0);
        occupied.push([left, y - 15, right, y + 15]);
        break;
      }
    });
  }

  function mount() {
    if (disposed || !host.clientWidth || !host.clientHeight) return;
    host.replaceChildren();
    map = L.map(host, {
      zoomControl: false, attributionControl: false, minZoom: 1, maxZoom: 18,
      scrollWheelZoom: false, inertia: false, zoomAnimation: false, trackResize: false,
    });
    tools.hidden = false;
    gesture.hidden = false;
    interaction(false);
    map.on('click', () => select(null));
    map.on('dragstart zoomstart', () => { overview = false; closePicker(); });
    listen(gesture, 'click', () => interaction(gesture.getAttribute('aria-pressed') !== 'true'));
    listen(fit, 'click', () => {
      select(null);
      fitRoute(map, points);
      overview = true;
    });
    listen(tools.querySelector('[data-plus]'), 'click', () => map.zoomIn());
    listen(tools.querySelector('[data-minus]'), 'click', () => map.zoomOut());
    listen(panel, 'keydown', e => {
      if (e.key === 'Escape') { interaction(false); select(null); }
    });
    map.invalidateSize({ pan: false, animate: false });
    fitRoute(map, points);
    overview = true;
    for (const leg of legs) {
      const provenance = leg.source ? leg.source + (leg.time_basis ? ' · ' + leg.time_basis : '') : '';
      L.polyline(leg.path, { color: '#fff', weight: 8, interactive: false }).addTo(map);
      const layer = L.polyline(leg.path, { color: '#0b655a', interactive: false }).addTo(map);
      if (provenance && typeof layer.bindTooltip === 'function') {
        layer.bindTooltip(provenance, { sticky: true });
      }
      lines.push({ layer, to: leg.to });
    }
    // 标记按站点最终顺序创建，编号与列表行保持一致。
    for (const group of points) {
      const caption = group[0].number + (group.length > 1 ? '+' : '');
      const el = button('', e => {
        e.stopPropagation();
        activate(group);
      }, 'g4-pin');
      el.append(node('span', '', caption));
      el.title = group.map(s => s.number + ' ' + s.name).join('、') +
        (group.length > 1 ? '，点按选择同址站点' : '');
      el.setAttribute('aria-label', el.title);
      const marker = L.marker(group[0].coord, {
        icon: L.divIcon({ className: 'g4-marker', html: el, iconSize: [44, 44] }),
        keyboard: false, interactive: false,
      }).addTo(map);
      L.DomEvent.disableClickPropagation(el);
      markers.push({ marker, group, el });
    }
    map.on('moveend', labels);
    labels();
    highlight(false);
  }

  async function layout() {
    if (disposed || loading || !host.clientWidth || !host.clientHeight) return;
    if (map) {
      map.invalidateSize({ pan: false, animate: false });
      interaction(gesture.getAttribute('aria-pressed') === 'true');
      if (overview) { fitRoute(map, points); overview = true; }
      return;
    }
    loading = true;
    let timeout;
    try {
      L = await Promise.race([load(), new Promise((_, reject) => {
        timeout = setTimeout(reject, 3000);
      })]);
      mount();
    } catch {
      if (disposed) return;
      map?.remove();
      map = null;
      host.classList.remove('leaflet-container');
      controls.abort();
      controls = new AbortController();
      markers.length = lines.length = 0;
      tools.hidden = true;
      host.replaceChildren(node('span', '', '地图暂时不可用'), button('重试', layout));
    } finally { clearTimeout(timeout); loading = false; }
  }

  tools.hidden = true;
  if (!points.length) {
    host.textContent = '暂无可定位站点';
    return { destroy, highlight, resize() {} };
  }
  host.textContent = '正在准备路线…';
  const resize = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(layout);
  };
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(resize, 150);
    });
    observer.observe(host);
  }
  window.addEventListener('resize', resize, { signal: lifetime.signal });
  resize();
  return { destroy, highlight, resize };
}