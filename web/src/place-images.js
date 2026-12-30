import { node } from './g4-cards.js';
import { escapeHtml, safeUrl } from './evidence.js';

// 只允许人工核准的同源缩略图。真实图源、密钥与服务端代理不在浏览器内配置。
// 目录为空时，连占位图都不请求。作品与站点的绑定不能由聊天响应提供。
const catalogue = [];
const HOUR = 3600000;
const LIMIT = 1024 * 1024;
const licenses = new Map([
  ['CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/'],
  ['CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/'],
]);

export function approvedImage(item, origin, now) {
  if (!item || !['author', 'title', 'alt', 'changes', 'placeId', 'revision', 'assetId',
    'provider', 'policyVersion', 'city', 'name', 'url', 'sourcePage'].every(k => typeof item[k] === 'string' && item[k].trim())) return false;
  if (!licenses.has(item.license) || licenses.get(item.license) !== item.licenseUrl) return false;
  if (!/^\/assets\/places\/[a-z0-9_-]+\.(webp|png|jpe?g)$/i.test(item.url) ||
      !/^\/assets\/credits\/[a-z0-9_-]+\.txt$/i.test(item.sourcePage)) return false;
  let site;
  try { site = new URL(origin); } catch { return false; }
  if (site.protocol !== 'https:' || site.origin !== origin || site.port || site.hostname !== item.domain) return false;
  return Number.isFinite(item.fetchedAt) && item.fetchedAt <= now &&
    [item.expiresAt, item.rightsUntil, item.fetchedAt + 24 * HOUR]
      .every(expiry => Number.isFinite(expiry) && expiry > now);
}

async function thumbnail(item, signal) {
  const response = await fetch(item.url, {
    signal, credentials: 'omit', redirect: 'error', mode: 'same-origin', cache: 'no-store',
  });
  const mime = response.headers.get('content-type')?.split(';')[0];
  if (!response.ok || !['image/jpeg', 'image/png', 'image/webp'].includes(mime) ||
      !response.body || Number(response.headers.get('content-length')) > LIMIT) {
    await response.body?.cancel();
    return null;
  }
  const reader = response.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > LIMIT) { await reader.cancel(); return null; }
    chunks.push(value);
  }
  if (!size) return null;
  const blob = new Blob(chunks, { type: mime });
  const image = await createImageBitmap(blob);
  const valid = image.width * image.height <= 4000000;
  image.close();
  if (!valid || signal.aborted) return null;
  // 无明确缓存许可、要求重验证或禁止存储时，仅服务本次展示。
  const cc = response.headers.get('cache-control') || '';
  const seconds = /no-store|no-cache/i.test(cc) ? 0 : Number(cc.match(/(?:^|,)\s*max-age=(\d+)\s*(?:,|$)/i)?.[1] || 0);
  const age = Number(response.headers.get('age') || 0);
  return { blob, ttl: Math.max(0, seconds - age) * 1000 };
}

export function imageStore({ read = thumbnail, clock = Date.now, max = 200, bytes = 64 * LIMIT, timeout = 3000 } = {}) {
  const cache = new Map(), pending = new Map();
  let used = 0;

  function evict(key) {
    used -= cache.get(key).blob.size;
    cache.delete(key);
  }

  function get(item, origin, signal) {
    if (signal.aborted || !approvedImage(item, origin, clock())) return Promise.resolve(null);
    const key = JSON.stringify([origin, item.provider, item.assetId, item.revision, item.url, item.policyVersion]);
    const hit = cache.get(key);
    if (hit) {
      if (hit.until > clock()) {
        cache.delete(key);
        cache.set(key, hit);
        return Promise.resolve(hit.blob);
      }
      evict(key);
    }
    let job = pending.get(key);
    if (!job) {
      const controller = new AbortController();
      job = { count: 0, controller };
      pending.set(key, job);
      const timer = setTimeout(() => controller.abort(), timeout);
      const stopped = new Promise(resolve => {
        controller.signal.addEventListener('abort', () => resolve(null), { once: true });
      });
      const request = Promise.resolve().then(() =>
        controller.signal.aborted ? null : read(item, controller.signal));
      job.result = Promise.race([request, stopped]).then(result => {
        const now = clock();
        if (controller.signal.aborted || !result?.blob?.size || result.blob.size > LIMIT || !approvedImage(item, origin, now)) return null;
        const { blob, ttl } = result;
        const until = Math.min(now + ttl, now + 6 * HOUR, item.fetchedAt + 24 * HOUR,
          item.expiresAt, item.rightsUntil);
        if (until > now) {
          used += blob.size;
          cache.set(key, { until, blob });
          while (cache.size > max || used > bytes) evict(cache.keys().next().value);
        }
        return blob;
      }).catch(() => null).finally(() => {
        clearTimeout(timer);
        if (pending.get(key) === job) pending.delete(key);
      });
    }
    job.count++;
    const cancel = () => {
      if (--job.count === 0 && pending.get(key) === job) {
        pending.delete(key);
        job.controller.abort();
      }
    };
    signal.addEventListener('abort', cancel, { once: true });
    return job.result.then(blob => {
      signal.removeEventListener('abort', cancel);
      return signal.aborted || !approvedImage(item, origin, clock()) ? null : blob;
    });
  }
  return { get };
}

const images = imageStore();

/* ==========================================================================
 * 014 US3（P11-A · T020）：video_links 视频外链呈现
 * 仅合法 http(s) 外链 + 主观体验类素材标注 + 「新窗口打开」；不抓取、不嵌入、不落库。
 * （014 data-model「证据与视频外链呈现对象.video_links」）
 * ========================================================================== */

/**
 * 渲染视频外链入口。非法协议（非 http/https）一律拒绝且不渲染；
 * 平台与文案经 escapeHtml 防注入；不生成 iframe/embed/video/fetch。
 * @param {Array<{url: string, platform?: string, material_type?: string}>} videoLinks
 * @returns {string} HTML；全部非法时返回空串
 */
export function renderVideoLinks(videoLinks) {
  const list = Array.isArray(videoLinks) ? videoLinks : [];
  const items = [];
  for (const v of list) {
    if (!v || typeof v !== 'object') continue;
    const href = safeUrl(typeof v.url === 'string' ? v.url : '');
    if (!href) continue;
    const platform = typeof v.platform === 'string' ? v.platform.trim() : '';
    const label = `新窗口打开${platform ? '：' + platform : ''}`;
    items.push(
      `<li class="g4-video-item"><a class="g4-video-link" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer" data-video-platform="${escapeHtml(platform)}">${escapeHtml(label)}</a></li>`,
    );
  }
  if (!items.length) return '';
  return (
    '<div class="g4-video-links">'
    + '<span class="g4-video-note">主观体验类视频素材，仅提供外链跳转，不抓取、不嵌入播放</span>'
    + `<ul class="g4-video-list">${items.join('')}</ul>`
    + '</div>'
  );
}

/**
 * 图片获取失败时的纯文字降级说明（含作品标题与作者署名，纯 textContent，不经 innerHTML）。
 */
export function placeImageFallbackText(item) {
  const it = item && typeof item === 'object' ? item : {};
  const parts = ['图片暂时无法显示，已降级为文字说明'];
  if (it.title) parts.push(it.title);
  if (it.author) parts.push(`摄影：${it.author}`);
  if (it.changes) parts.push(it.changes);
  return parts.join(' · ');
}

export async function mountPlaceImage(host, city, name, signal, records = catalogue, options = {}) {
  if (records.length > 500) return;
  const matches = records.filter(r => city && r.city === city && r.name === name);
  if (matches.length !== 1) return;
  const item = matches[0];
  const blob = await images.get(item, location.origin, signal);
  if (signal.aborted) return;
  if (!blob) {
    // 014 US3：图片失败降级纯文字，不静默留白、不残留裂图
    if (!host) return;
    const fallback = node('figure', 'g4-photo g4-photo-fallback');
    fallback.appendChild(node('figcaption', '', placeImageFallbackText(item)));
    host.appendChild(fallback);
    return;
  }
  const url = URL.createObjectURL(blob);
  const figure = node('figure', 'g4-photo');
  const image = node('img');
  const cleanup = () => {
    URL.revokeObjectURL(url);
    figure.remove();
    clearTimeout(timer);
    signal.removeEventListener('abort', cleanup);
  };
  const expiry = Math.min(item.expiresAt, item.rightsUntil, item.fetchedAt + 24 * HOUR);
  const timer = setTimeout(cleanup, Math.max(0, expiry - Date.now()));
  signal.addEventListener('abort', cleanup, { once: true });
  image.alt = item.alt;
  image.src = url;
  image.onerror = cleanup;
  try { await image.decode(); } catch { cleanup(); return; }
  if (signal.aborted || !approvedImage(item, location.origin, Date.now())) { cleanup(); return; }
  const link = (label, href) => {
    const a = node('a', '', label);
    a.href = href;
    a.rel = 'noopener noreferrer';
    a.target = '_blank';
    return a;
  };
  const caption = node('figcaption');
  caption.append(item.title, ' · ', item.author, ' · ', link(item.license, item.licenseUrl),
    ' · ', link('来源页', item.sourcePage), ' · ', item.changes);
  figure.append(image, caption);
  host.append(figure);
}
