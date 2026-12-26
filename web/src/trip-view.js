import { node, button, text, renderCard } from './g4-cards.js';
import { createSelection, evidenceFor, makePlan, matchingStops } from './trip-model.js';
import { createTripMap } from './trip-map.js';
import { mountPlaceImage } from './place-images.js';
import { watchPlaceEvidence } from './evidence.js';

export function createTripView({ selectPane, replan }) {
  const $ = s => document.querySelector(s);
  const timeline = $('#timeline');
  const area = $('#result-block');
  const stale = $('#g4-stale');
  const back = $('#g4-return');
  const summary = node('div', 'g4-slot');
  const evidence = node('div', 'g4-slot');
  const rows = new Map();
  let plan, map, images, known, sources, revision = 0;
  const selection = createSelection(changed);

  function jump(el, focus = false) {
    selectPane('trip');
    if (focus) el.focus({ preventScroll: true });
    el.scrollIntoView({ block: 'nearest' });
  }

  function locate(version, id, origin) {
    if (!plan || version !== plan.revision) return;
    const stop = plan.stops.find(s => s.id === id);
    if (!stop) return;
    selection.select(version, id, origin);
    if (stop.coord) jump($('#g4-route'));
    else jump(rows.get(id).firstChild, true);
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
    back.hidden = !current;
    if (current) {
      const stop = plan.stops.find(s => s.id === id);
      back.textContent = '回第 ' + stop.number + ' 站';
      back.onclick = () => jump(current.firstChild, true);
    } else back.onclick = null;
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
          selectPane('trip');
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
    $('#narrative').textContent = text(data.narrative);
    const assessment = $('#assessment');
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
    actions.append(button('查看依据', () => {
      selection.select(version, s.id, 'timeline');
      evidence.scrollIntoView({ block: 'nearest' });
    }));
    if (s.coord) actions.append(button('看地图', () => locate(version, s.id, 'timeline'), 'ghost g4-locate'));
    extra.append(actions);
    row.append(extra);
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
    back.hidden = true;
    rows.clear();
    timeline.replaceChildren();
    evidence.remove();
    if (summary.isConnected) {
      summary.replaceWith(button('行程已更新 · 查看当前行程', open));
    }
    summary.replaceChildren();
    stale.hidden = true;
    stale.replaceChildren();
  }

  function open() {
    if (!plan) return;
    jump($('#g4-title'), true);
    $('#trip').scrollTop = 0;
  }

  function render(data, host, modifying = false) {
    const next = makePlan(data, revision + 1, modifying ? plan : null);
    if (!next) return false;
    clear();
    plan = next;
    revision = next.revision;
    selection.replace(plan);
    images = new AbortController();
    area.classList.remove('hidden');
    $('#g4-title').textContent = (plan.city || '今日') + ' · ' + plan.stops.length + ' 站';
    $('#g4-total').textContent = plan.distance == null ? '' : '约 ' + plan.distance + ' 公里（估算）';
    const empty = plan.stops.length === 0;
    $('#g4-route').hidden = empty;
    $('#btn-share').hidden = empty;
    details(data);
    if (empty) {
      timeline.append(node('p', 'g4-note', '没有可安排的站点，请调整时长或偏好'));
    } else {
      for (const stop of plan.stops) renderStop(stop, revision, images.signal);
      renderCard(summary, 'trip', revision, { plan, select: locate, open });
      host.append(summary);
      map = createTripMap($('#map'), plan, selection);
    }
    syncKnown(known);
    changed(selection.id, 'replace');
    return true;
  }

  $('#g4-skip').onclick = () => jump($('#g4-list-title'), true);
  $('#g4-show-known').onclick = () => jump($('#known-info').parentElement);
  return {
    render, syncKnown, open,
    get plan() { return plan; },
    resize() { map?.resize(); },
    markStale(reason, retry = true) {
      if (!plan) return;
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
