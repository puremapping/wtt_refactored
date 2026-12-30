import { renderWalks } from './walk-view.js';
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

let currentTab = 'walks';
let currentKeyword = '';
let currentPage = 1;
let hasMore = true;
let pending = null;
let me = null;

// ── API ──
async function api(path, opts = {}) {
  const r = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `请求失败 (${r.status})`);
  return d;
}

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s == null ? '' : String(s);
  // 补引号转义（BUG-8）：textContent→innerHTML 不处理引号，
  // 值插入 src="..."/value="..." 等属性时可被引号逃逸
  return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

// ── 卡片 ──

// 014 US3（P11-A · T020）：图片加载失败降级纯文字，不残留裂图。
// 图片地址仍经既有 esc（含引号转义，防 BUG-8）。
const IMG_FALLBACK_TEXT = '图片暂时无法显示';

function imgTag(url) {
  return `<img src="${esc(url)}" alt="" loading="lazy" onerror="this.parentElement.innerHTML='${IMG_FALLBACK_TEXT}'">`;
}

export function coverHTML(p) {
  const isInsp = p.type === 'inspiration';
  const cover = p.cover_url ? imgTag(p.cover_url) : `<div class="no-cover">${isInsp ? '🗺️' : '📷'}</div>`;
  return `<div class="cover">${cover}</div>`;
}

export function galleryHTML(images) {
  const list = Array.isArray(images) ? images : [];
  if (!list.length) return '';
  const figures = list.map(u => `<figure class="detail-photo">${imgTag(u)}</figure>`).join('');
  return `<div class="detail-gallery">${figures}</div>`;
}

function cardHTML(p) {
  const isInsp = p.type === 'inspiration';
  const cover = coverHTML(p);

  const motiv = p.motivation
    ? `<span class="tag">${esc(p.motivation)}</span>` : '';

  const stat = isInsp
    ? `<div class="insp-stat">📍 ${p.stops_count} 站 · ${p.hours || '—'} 小时</div>`
    : '';

  return `
    <article class="card" data-id="${p.id}">
      ${cover}
      <div class="card-body">
        ${stat}
        <h3 class="card-title">${esc(p.title)}</h3>
        ${motiv}
        <div class="card-foot">
          <span class="author">${esc(p.author.name)}</span>
          <span class="like ${p.liked ? 'on' : ''}" data-like="${p.id}">
            ♥ ${p.likes}
          </span>
        </div>
      </div>
    </article>`;
}

// ── 加载 ──
function refresh() {
  pending?.abort();
  pending = null;
  currentPage = 1;
  hasMore = true;
  $('#feed').replaceChildren();
  $('#loading').classList.add('hidden');
  $('#empty').classList.add('hidden');
  $('#retry').hidden = true;
  $('#filter').hidden = !currentKeyword;
  $('#filter span').textContent = `搜索「${currentKeyword}」`;
  for (const b of $$('.tab')) {
    const active = b.dataset.tab === currentTab;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', active);
  }

  const featured = currentTab === 'walks';
  $('#walks').hidden = !featured;
  if (featured) renderWalks(currentKeyword);
  $('#community').hidden = featured && !currentKeyword;
  $('#post-heading').hidden = !featured;
  loadPosts();
}

async function loadPosts() {
  if ($('#community').hidden || pending || !hasMore || !$('#retry').hidden) return;
  const request = new AbortController();
  pending = request;
  $('#loading').classList.remove('hidden');
  $('#empty').classList.add('hidden');

  try {
    const qs = new URLSearchParams({
      tab: currentTab === 'walks' ? 'content' : currentTab, page: currentPage, size: 20,
    });
    if (currentKeyword) qs.set('keyword', currentKeyword);
    const d = await api('/api/posts?' + qs, { signal: request.signal });
    if (request.signal.aborted) return;
    if (!d.items.length && currentPage === 1) {
      $('#empty').textContent = currentKeyword ? '暂时没有相关分享' :
        { hot: '近 24 小时还没有上榜的分享', inspiration: '还没有人分享行程', content: '这里还没有旅行分享' }[currentTab];
      $('#empty').classList.remove('hidden');
    }
    $('#feed').insertAdjacentHTML('beforeend', d.items.map(cardHTML).join(''));
    hasMore = d.has_more;
    currentPage++;
    bindCards();
  } catch (e) {
    if (request.signal.aborted) return;
    $('#empty').textContent = '暂时无法加载社区内容';
    $('#empty').classList.remove('hidden');
    $('#retry').hidden = false;
  } finally {
    if (pending === request) {
      pending = null;
      $('#loading').classList.add('hidden');
    }
  }
}

$('#retry').onclick = () => {
  $('#retry').hidden = true;
  loadPosts();
};

function bindCards() {
  $$('.card').forEach((el) => {
    if (el.dataset.bound) return;
    el.dataset.bound = '1';
    el.addEventListener('click', (e) => {
      if (e.target.dataset.like) return;
      openPost(el.dataset.id);
    });
  });
  $$('[data-like]').forEach((el) => {
    if (el.dataset.boundLike) return;
    el.dataset.boundLike = '1';
    el.addEventListener('click', async (e) => {
      e.stopPropagation();
      if (!me) { location.href = '/login?next=%2F'; return; }
      try {
        const d = await api(`/api/posts/${el.dataset.like}/like`, { method: 'POST' });
        el.classList.toggle('on', d.liked);
        el.textContent = '♥ ' + d.likes;
      } catch (err) { alert(err.message); }
    });
  });
}

// ── 详情 ──
async function openPost(id) {
  try {
    const p = await api(`/api/posts/${id}`);
    const imgs = galleryHTML(p.images);

    const itin = p.itinerary && p.itinerary.stops
      ? `<div class="detail-itin">
           <h4>行程安排</h4>
           ${p.itinerary.stops.map((s, i) =>
             `<div class="stop-row"><b>${i + 1}</b> ${esc(s.name)}
              ${s.arrive ? `<span class="dim">${esc(s.arrive)}</span>` : ''}</div>`
           ).join('')}
         </div>` : '';

    $('#post-body').innerHTML = `
      <h2 class="detail-title">${esc(p.title)}</h2>
      <div class="detail-meta">
        @${esc(p.author.name)} · ${(p.created_at || '').slice(0, 10)}
        ${p.motivation ? `<span class="tag">${esc(p.motivation)}</span>` : ''}
      </div>
      ${imgs}
      ${p.body ? `<p class="detail-text">${esc(p.body)}</p>` : ''}
      ${itin}
      <div class="detail-foot">
        <button class="like-btn ${p.liked ? 'on' : ''}" id="detail-like">
          ♥ ${p.likes}
        </button>
        <span class="dim">${p.views} 次浏览</span>
      </div>
      <div class="comments">
        <h4>评论</h4>
        <div id="comment-list"></div>
        <div class="comment-input">
          <input id="comment-text" placeholder="说点什么…">
          <button id="comment-send" class="primary small">发送</button>
        </div>
      </div>`;

    $('#post-modal').classList.remove('hidden');
    loadComments(id);

    $('#detail-like').onclick = async (e) => {
      if (!me) return;
      const d = await api(`/api/posts/${id}/like`, { method: 'POST' });
      e.target.classList.toggle('on', d.liked);
      e.target.textContent = '♥ ' + d.likes;
    };

    $('#comment-send').onclick = async () => {
      if (!me) { alert('登录后才能评论'); return; }
      const t = $('#comment-text').value.trim();
      if (!t) return;
      await api(`/api/posts/${id}/comments`,
                { method: 'POST', body: JSON.stringify({ content: t }) });
      $('#comment-text').value = '';
      loadComments(id);
    };
  } catch (e) { alert(e.message); }
}

async function loadComments(postId) {
  try {
    const d = await api(`/api/posts/${postId}/comments`);
    $('#comment-list').innerHTML = d.items.length
      ? d.items.map(c => `
          <div class="comment-item">
            <b>${esc(c.author.name)}</b>
            <span>${esc(c.content)}</span>
          </div>`).join('')
      : '<div class="dim">还没有评论</div>';
  } catch (e) { /* 忽略 */ }
}

$('#post-close').onclick = () => $('#post-modal').classList.add('hidden');
$('#post-modal').onclick = (e) => {
  if (e.target.id === 'post-modal') $('#post-modal').classList.add('hidden');
};

// 热榜只支持全站排行，不能把未过滤的榜单当作关键词命中。
$$('.tab').forEach(btn => {
  btn.onclick = () => {
    currentTab = btn.dataset.tab;
    if (currentTab === 'hot') currentKeyword = $('#search-input').value = '';
    refresh();
  };
});

function search(value) {
  currentKeyword = value.trim();
  $('#search-input').value = currentKeyword;
  if (currentTab === 'hot') currentTab = 'walks';
  refresh();
}
$('#search').onsubmit = e => {
  e.preventDefault();
  search($('#search-input').value);
};
$('#search-input').oninput = e => {
  if (currentKeyword && !e.target.value) search('');
};
$('#filter button').onclick = () => search('');
$$('.ideas button').forEach(btn => {
  btn.onclick = () => {
    currentTab = 'walks';
    search(btn.textContent);
  };
});

// 搜索框旁边的 AI 按钮：把词带进对话页
$('#btn-ai').onclick = () => {
  const q = $('#search-input').value.trim();
  location.href = '/chat' + (q ? '?q=' + encodeURIComponent(q) : '');
};

// ── 无限滚动 ──
window.addEventListener('scroll', () => {
  if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 600) {
    loadPosts();
  }
});

// ── 初始化 ──
function renderAuthNav() {
  const el = $('#nav-auth');
  if (!el) return;
  if (me) {
    el.href = '/me';
    el.textContent = me.nickname || '我的';
  } else {
    el.href = '/login?next=%2F';
    el.textContent = '登录';
  }
}

refresh();
(async function init() {
  try { me = (await api('/api/auth/me')).user; } catch (e) { me = null; }
  renderAuthNav();
})();
