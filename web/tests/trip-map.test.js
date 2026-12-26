import test from 'node:test';
import assert from 'node:assert/strict';
import { createSelection, makePlan } from '../src/trip-model.js';
import { createTripMap } from '../src/trip-map.js';

class Element extends EventTarget {
  dataset = {};
  children = [];
  attrs = new Map();
  classList = { toggle() {}, remove() {} };
  nodes = new Map();
  setAttribute(key, value) { this.attrs.set(key, value); }
  getAttribute(key) { return this.attrs.get(key); }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  querySelector(key) {
    if (!this.nodes.has(key)) this.nodes.set(key, new Element());
    return this.nodes.get(key);
  }
}

function scene(t) {
  const panel = new Element(), host = new Element();
  const frames = new Map();
  let sequence = 0;
  const globals = {
    document: { createElement: () => new Element() }, window: new EventTarget(),
    matchMedia: () => ({ matches: true }),
    requestAnimationFrame(callback) { frames.set(++sequence, callback); return sequence; },
    cancelAnimationFrame(id) { frames.delete(id); },
  };
  Object.assign(globalThis, globals);
  t.after(() => { for (const key in globals) delete globalThis[key]; });
  host.clientWidth = 0;
  host.clientHeight = 260;
  host.parentElement = panel;
  const frame = async () => {
    const callbacks = [...frames.values()];
    frames.clear();
    await Promise.all(callbacks.map(fn => fn()));
  };
  const markers = [], bounds = [], lines = [], calls = [];
  const gesture = { enable() {}, disable() {} };
  const map = {
    dragging: gesture, touchZoom: gesture, doubleClickZoom: gesture,
    on() {}, invalidateSize() { calls.push('resize'); }, fitBounds(p) { bounds.push(p); },
    remove() { calls.push('remove'); }, panInside(p) { calls.push(p); },
    latLngToContainerPoint([y, x]) { return { x, y, distanceTo: p => Math.hypot(p.x - x, p.y - y) }; },
  };
  const layer = { addTo() { return this; }, setStyle() {}, setZIndexOffset() {} };
  const api = {
    map() { calls.push('create'); return map; },
    divIcon: ({ html }) => html, DomEvent: { disableClickPropagation() {} },
    marker(coord, { icon }) { markers.push(icon); return layer; },
    polyline(path) { lines.push(path); return layer; },
    tileLayer() { calls.push('unexpected external layer'); },
  };
  const plan = makePlan({ city: '甲市', stops: [
    { name: '甲', lat: 45, lon: 120 }, { name: '乙', lat: 12, lon: 93 },
  ] }, 1);
  const selected = createSelection(() => view.highlight());
  selected.replace(plan);
  let view;
  const draw = (load = async () => api) => {
    view = createTripMap(host, plan, selected, load);
    return view;
  };
  return { panel, host, api, frame, draw, markers, bounds, lines, calls, selected, plan };
}

test('零宽不挂载，可见后只挂载一次，重排尺寸不重复建层，平移和销毁不发选择', async t => {
  const { host, frame, draw, markers, bounds, lines, calls, selected, plan, panel } = scene(t);
  const view = draw();
  await frame();
  assert.deepEqual(calls, []);
  host.clientWidth = 330;
  view.resize();
  view.resize();
  await frame();
  assert.equal(markers.length, 2);
  assert.deepEqual(bounds, [[[45, 120], [12, 93]]]);
  assert.deepEqual(lines, [bounds[0], bounds[0]]);
  assert.deepEqual(calls, ['create', 'resize']);
  window.dispatchEvent(new Event('resize'));
  await frame();
  assert.equal(bounds.length, 2);
  markers[1].onclick(new Event('click'));
  assert.equal(selected.id, plan.stops[1].id);
  view.resize();
  await frame();
  assert.equal(bounds.length, 2);
  assert.equal(markers[1].getAttribute('aria-pressed'), 'true');
  assert.deepEqual(calls, ['create', 'resize', 'resize', [12, 93], 'resize']);
  view.destroy();
  window.dispatchEvent(new Event('resize'));
  panel.querySelector('.g4-map-tools').querySelector('[data-fit]').dispatchEvent(new Event('click'));
  await frame();
  assert.equal(selected.id, plan.stops[1].id);
  assert.equal(calls.at(-1), 'remove');
  assert.equal(host.children.length, 0);
});

test('库加载失败可以手动重试，销毁后晚到的加载结果不触碰新地图', async t => {
  const { host, frame, draw, api, calls, markers } = scene(t);
  host.clientWidth = 320;
  let complete;
  const old = draw(() => new Promise(resolve => { complete = resolve; }));
  const pending = frame();
  old.destroy();
  let attempt = 0;
  const view = draw(async () => {
    if (!attempt++) throw Error('unavailable');
    return api;
  });
  await frame();
  assert.match(host.children[0].textContent, /暂时不可用/);
  await host.children[1].onclick();
  complete(api);
  await pending;
  assert.deepEqual(calls, ['create', 'resize']);
  assert.equal(markers.length, 2);
  view.destroy();
});
