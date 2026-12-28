import test from 'node:test';
import assert from 'node:assert/strict';
import { approvedImage, imageStore, mountPlaceImage } from '../src/place-images.js';

const origin = 'https://travel.example';
const hour = 3600000;
const entry = {
  title: '测试作品', author: '测试作者', alt: '湖景', changes: '缩放', placeId: 'p1',
  revision: 'a', assetId: '1', provider: 'fixture', policyVersion: '1', city: '甲市', name: '甲',
  license: 'CC BY 4.0', licenseUrl: 'https://creativecommons.org/licenses/by/4.0/',
  domain: 'travel.example', url: '/assets/places/a.webp', sourcePage: '/assets/credits/a.txt',
  fetchedAt: 0, expiresAt: 48 * hour, rightsUntil: 30 * hour,
};
const result = { blob: new Blob(['ok']), ttl: 10 * hour };
const get = (store, item = entry, sub = new AbortController()) => store.get(item, origin, sub.signal);

test('空目录不取图，署名或审核元数据不全、不在白名单或失效均零请求', async () => {
  const store = imageStore({ clock: () => 1, read: () => assert.fail() });
  assert.ok(approvedImage(entry, origin, 1));
  for (const change of [
    { author: ' ' }, { sourcePage: '' }, { url: [entry.url] }, { domain: 'x.travel.example' },
    { url: '//elsewhere.example/a.webp' }, { url: '/assets/places/a.svg' },
    { url: '/assets/places/a.webp?q=1' }, { licenseUrl: origin }, { license: '未知' },
    { expiresAt: 1 }, { rightsUntil: 0 }, { fetchedAt: 2 }, { policyVersion: '' },
  ]) {
    const item = { ...entry, ...change };
    assert.equal(approvedImage(item, origin, 1), false);
    assert.equal(await get(store, item), null);
  }
  assert.equal(approvedImage(entry, origin, 24 * hour), false);
  assert.equal(approvedImage(entry, 'http://travel.example', 1), false);
  await mountPlaceImage(null, entry.city, entry.name, new AbortController().signal);
});

test('同作品共用在途请求，最后一人离开才取消，迟到的成功不能回填', async () => {
  const requests = [];
  const store = imageStore({
    clock: () => 1,
    read: (item, signal) => new Promise(resolve => requests.push({ signal, resolve })),
  });
  const first = new AbortController(), second = new AbortController();
  const a = get(store, entry, first), b = get(store, entry, second);
  await Promise.resolve();
  assert.equal(requests.length, 1);
  first.abort();
  assert.equal(requests[0].signal.aborted, false);
  second.abort();
  assert.equal(requests[0].signal.aborted, true);
  assert.deepEqual(await Promise.all([a, b]), [null, null]);
  requests[0].resolve(result);
  const again = get(store);
  await Promise.resolve();
  assert.equal(requests.length, 2);
  requests[1].resolve(result);
  assert.equal(await again, result.blob);
});

test('并发去重，缩略图最长六小时，命中仍校验权利与策略版本', async () => {
  let now = 0, n = 0;
  const store = imageStore({ clock: () => now, read: () => { n++; return result; } });
  await Promise.all([get(store), get(store)]);
  now = 6 * hour - 1;
  assert.equal(await get(store), result.blob);
  assert.equal(await get(store, { ...entry, rightsUntil: now }), null);
  assert.equal(n, 1);
  now++;
  await get(store);
  await get(store, { ...entry, policyVersion: '2' });
  assert.equal(n, 3);
});

test('按张数和总字节逐出最久未用项，不缓存失败、超时、禁止存储响应', async () => {
  for (const limits of [{ max: 2 }, { bytes: 4 }]) {
    let n = 0;
    const store = imageStore({ ...limits, clock: () => 1, read: () => { n++; return result; } });
    for (const assetId of ['1', '2', '1', '3', '1', '2']) await get(store, { ...entry, assetId });
    assert.equal(n, 4);
  }
  let n = 0;
  const store = imageStore({ timeout: 10, clock: () => 1, read: () => {
    n++;
    if (n === 1) return new Promise(() => {});
    if (n === 2) throw Error();
    if (n === 3) return { ...result, ttl: 0 };
    return result;
  } });
  assert.equal(await get(store), null);
  assert.equal(await get(store), null);
  assert.equal(await get(store), result.blob);
  assert.equal(await get(store), result.blob);
  assert.equal(n, 4);
});

test('仅接受可解码的小图，HTTP 错误、空体、超限和伪图片均回退', async t => {
  const oldFetch = globalThis.fetch, oldDecode = globalThis.createImageBitmap;
  t.after(() => { globalThis.fetch = oldFetch; globalThis.createImageBitmap = oldDecode; });
  let response, request, decoded;
  globalThis.fetch = async (path, init) => { request = { path, init }; return response; };
  globalThis.createImageBitmap = async () => decoded;
  const store = imageStore({ clock: () => 1 });
  const headers = { 'Content-Type': 'image/webp', 'Cache-Control': 'no-store' };
  for (response of [
    ...[404, 429, 503].map(status => new Response('err', { status, headers })),
    new Response('', { headers }), new Response('err', { headers: { 'Content-Type': 'text/html' } }),
    new Response(new Uint8Array(1048577), { headers }), new Response('invalid', { headers }),
  ]) assert.equal(await get(store), null);
  decoded = { width: 3000, height: 2000, close() {} };
  response = new Response('too large', { headers });
  assert.equal(await get(store), null);
  decoded.width = 100;
  response = new Response('ok', { headers });
  assert.equal((await get(store)).size, 2);
  assert.equal(request.path, entry.url);
  assert.equal(request.init.redirect, 'error');
  assert.equal(request.init.credentials, 'omit');
  assert.equal(request.init.mode, 'same-origin');
  response = new Response('', { headers });
  assert.equal(await get(store), null);
});
