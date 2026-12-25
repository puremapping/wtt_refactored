/* Where to Travel — 前端（多轮对话版 + 用户系统） */

import { initPanel } from './known-info.js';

const $ = (s) => document.querySelector(s);
const show = (el) => el.classList.remove('hidden');
const hide = (el) => el.classList.add('hidden');

let sessionId = null;
let readyForItinerary = false;
let map = null;
let mapLayer = null;
let lastItinerary = null;
let busy = false;
let chatConfigured = true;
let currentUser = null;      // 登录用户，null = 匿名
const knownInfoReady = initPanel(document, {
  onProfile: (p) => renderProfile(p || {}),
});

// ────────── 基础 ──────────

function selectPane(id) {
  $('.layout').classList.toggle('show-trip', id === 'trip');
  for (const button of document.querySelectorAll('.pane-switch button')) {
    button.setAttribute('aria-pressed', button.getAttribute('aria-controls') === id);
  }
  if (id === 'trip') map?.invalidateSize();
}

for (const button of document.querySelectorAll('.pane-switch button')) {
  button.onclick = () => selectPane(button.getAttribute('aria-controls'));
}

async function loadStats() {
  try {
    const d = await getJSON('/api/stats');
    if (d.chat_configured === false || d.attractions === 0) {
      $('#service-note span').textContent = d.chat_configured === false
        ? '本站尚未配置 AI 对话。你可以先整理出行需求，复制后留用。'
        : '景区库还没有数据，暂时无法按景区自动编排行程。';
      show($('#service-note'));
    }
    if (d.chat_configured === false) {
      chatConfigured = false;
      hide($('#starters'));
      $('#input').placeholder = '写下目的地、出发时间和你的偏好…';
      $('#btn-send').textContent = '复制';
      $('#btn-send').onclick = copyDraft;
    }
    $('#stats').textContent =
      `${d.attractions} 个景区 · ${d.crowd_index} 条人流`;
  } catch (e) { /* 忽略 */ }
}

// ⚠️ 所有请求都要带 cookie（credentials），否则后端认不出登录用户
async function postJSON(url, body) {
  const r = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `请求失败 (${r.status})`);
  return d;
}

async function getJSON(url) {
  const r = await fetch(url, { credentials: 'include' });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `请求失败 (${r.status})`);
  return d;
}

function loading(on, text) {
  const el = $('#loading');
  if (text) $('#loading-text').textContent = text;
  on ? show(el) : hide(el);
}

function scrollToBottom() {
  const box = $('#messages');
  box.scrollTop = box.scrollHeight;
}

// ────────── 消息渲染 ──────────

/**
 * @param role    'user' | 'assistant'
 * @param text    正文
 * @param source  谁在答：{name, team, region, kind}
 *                kind='local' 是平台自己的引擎，其余是文旅局智能体
 *
 * ⚠️ 用户必须有身份标识：同一句问话，走本地引擎和走「成都文旅局」的
 *    智能体，答案的性质完全不同（前者是平台推荐，后者是官方口径）。
 *    不分清，用户没法判断该不该信。
 */
function addMessage(role, text, source) {
  const div = document.createElement('div');
  div.className = `msg ${role}`;

  const stack = document.createElement('div');
  stack.className = 'msg-stack';

  if (role !== 'user' && source && source.name) {
    const tag = document.createElement('div');
    tag.className = `msg-src src-${source.kind || 'local'}`;

    const nm = document.createElement('span');
    nm.className = 'src-name';
    nm.textContent = source.name;
    tag.appendChild(nm);

    // 机构名和智能体名重复时不再重复显示
    if (source.team && source.team !== source.name) {
      const tm = document.createElement('span');
      tm.className = 'src-team';
      tm.textContent = source.team;
      tag.appendChild(tm);
    }

    stack.appendChild(tag);
  }

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = text;
  stack.appendChild(bubble);

  div.appendChild(stack);
  $('#messages').appendChild(div);
  scrollToBottom();
  return div;
}

function addTyping() {
  const div = document.createElement('div');
  div.className = 'msg assistant';
  div.id = 'typing';
  div.innerHTML = '<div class="bubble"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>';
  $('#messages').appendChild(div);
  scrollToBottom();
  return div;
}

function removeTyping() {
  const t = $('#typing');
  if (t) t.remove();
}

// ────────── 画像面板 ──────────

const FIELD_LABELS = {
  primary: '动机',
  primary_intensity: null,      // 跟 primary 合并显示
  secondary: '次要',
  hours: '时长',
  companions: '同伴',
  pace: '节奏',
  interests: '兴趣',
  avoid: '避开',
  must_see: '必去',
};

function renderProfile(p) {
  const box = $('#profile');
  const keys = Object.keys(FIELD_LABELS).filter(k => p[k] !== undefined && p[k] !== null && p[k] !== '');
  if (!keys.length) {
    box.innerHTML = '<div class="empty">还在了解中……</div>';
    return;
  }

  let html = '';
  // 主动机单独突出
  if (p.primary) {
    const inten = p.primary_intensity || 3;
    html += `
      <div class="pf-primary">
        <span class="pf-main">${p.primary}</span>
        <span class="pf-inten">${inten}/5</span>
      </div>
      <div class="bar"><i style="width:${inten * 20}%"></i></div>`;
  }

  const rows = [];
  if (p.secondary && p.secondary.length) rows.push(['次要', p.secondary.join('、')]);
  if (p.hours) rows.push(['时长', `约 ${p.hours} 小时`]);
  if (p.companions) rows.push(['同伴', p.companions]);
  if (p.pace) rows.push(['节奏', p.pace]);
  if (p.interests && p.interests.length) rows.push(['兴趣', p.interests.join('、')]);
  if (p.avoid && p.avoid.length) rows.push(['避开', p.avoid.join('、')]);
  if (p.must_see && p.must_see.length) rows.push(['必去', p.must_see.join('、')]);

  if (rows.length) {
    html += '<dl class="pf-list">';
    for (const [k, v] of rows) {
      html += `<dt>${k}</dt><dd>${v}</dd>`;
    }
    html += '</dl>';
  }
  box.innerHTML = html;
}

// ────────── 发送 ──────────

async function copyDraft() {
  const field = $('#input');
  if (!field.value.trim()) { field.focus(); return; }
  try {
    await navigator.clipboard.writeText(field.value);
    $('#btn-send').textContent = '已复制';
  } catch {
    field.select();
    $('#btn-send').textContent = '请手动复制';
  }
}

async function send(text) {
  if (busy || !chatConfigured) return;
  const t = (text || $('#input').value).trim();
  if (!t) return;

  busy = true;
  $('#input').value = '';
  $('#input').style.height = 'auto';
  hide($('#starters'));

  addMessage('user', t);
  addTyping();
  loading(true, '正在理解你的想法……');

  try {
    const d = await postJSON('/api/chat', { text: t, session_id: sessionId });
    window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));

    sessionId = d.session_id;
    removeTyping();
    addMessage('assistant', d.reply, d.delegated_to);
    renderProfile(d.profile || {});
    knownInfoReady.then((panel) => panel && panel.refreshFromChat(d));

    // 匿名用户第一次生成行程后，提示登录
    if (d.logged_in === false && d.itinerary) {
      showLoginHint();
    }

    readyForItinerary = !!d.ready;
    $('#cta-block').classList.toggle('hidden', !readyForItinerary || !!lastItinerary);
    $('#trip-tab').textContent = readyForItinerary && !lastItinerary ? '可生成行程' : '行程';
    show($('#btn-restart'));

    // AI 直接生成了行程
    if (d.itinerary) renderItinerary(d.itinerary);

    // AI 提议修改 → 显示确认卡片
    if (d.proposal) {
      showProposal(d.proposal);
    }

    if (d.action_error) {
      addMessage('assistant', `（${d.action_error}）`);
    }
  } catch (e) {
    removeTyping();
    addMessage('assistant', `抱歉，出了点问题：${e.message}`);
  } finally {
    loading(false);
    busy = false;
    $('#input').focus();
  }
}

// 匿名用户看到行程后 → 提示登录可保存（不强制）
function showLoginHint() {
  if (currentUser || document.getElementById('login-hint')) return;
  const box = document.createElement('div');
  box.className = 'msg assistant';
  box.id = 'login-hint';
  box.innerHTML = `
    <div class="bubble hint-bubble">
      这一版行程只在当前页面，<b>刷新就没了</b>。
      <a href="/login?next=%2Fchat" class="hint-login">登录</a>后可以保存到账号，以后能翻回来。
    </div>`;
  $('#messages').appendChild(box);
  scrollToBottom();
}

// ────────── 修改确认卡片 ──────────

const ACTION_LABELS = {
  replace: '换掉', remove: '去掉', add: '增加一站',
  reorder: '调整顺序', regenerate: '重新生成整条',
};

function showProposal(p) {
  const label = ACTION_LABELS[p.action] || '调整';
  const box = document.createElement('div');
  box.className = 'msg assistant';
  box.innerHTML = `
    <div class="bubble proposal">
      <div class="proposal-title">待确认的修改</div>
      <div class="proposal-body">
        ${label}${p.target ? `「${p.target}」` : ''}
        ${p.reason ? `<div class="proposal-reason">${p.reason}</div>` : ''}
      </div>
      <div class="proposal-actions">
        <button class="primary small" data-act="yes">确认修改</button>
        <button class="ghost small" data-act="no">取消</button>
      </div>
    </div>`;
  $('#messages').appendChild(box);
  scrollToBottom();

  box.querySelector('[data-act="yes"]').onclick = () => {
    box.querySelector('.proposal-actions').innerHTML = '<span class="ok-text">已确认</span>';
    applyModification(p);
  };
  box.querySelector('[data-act="no"]').onclick = () => {
    box.querySelector('.proposal-actions').innerHTML = '<span class="dim-text">已取消</span>';
    addMessage('assistant', '好的，那就不改。还有什么想调整的吗？');
  };
}

async function applyModification(p) {
  if (busy) return;
  busy = true;
  loading(true, '正在调整行程……');
  try {
    const d = await postJSON('/api/itinerary/modify', {
      session_id: sessionId,
      action: p.action,
      target: p.target,
    });

    renderItinerary(d);
    addMessage('assistant', '已经改好了，看看现在还合适吗？');
  } catch (e) {
    addMessage('assistant', `改不动：${e.message}`);
  } finally {
    loading(false);
    busy = false;
  }
}

// ────────── 生成行程 ──────────

async function makeItinerary() {
  if (busy) return;
  busy = true;
  loading(true, '正在编排行程……');

  try {
    const d = await postJSON('/api/itinerary', { session_id: sessionId });

    renderItinerary(d);

    if (!currentUser) showLoginHint();
  } catch (e) {
    alert('生成失败：' + e.message);
  } finally {
    loading(false);
    busy = false;
  }
}

function renderItinerary(d) {
  lastItinerary = d;
  hide($('#cta-block'));
  show($('#result-block'));
  $('#trip-tab').textContent = '行程';
  selectPane('trip');
  $('#narrative').textContent = d.narrative || '（未生成叙述）';

  const a = d.assessment || {};
  $('#assessment').innerHTML = `
    <div>整体强度：<span class="lvl ${a.intensity || ''}">${a.intensity || '—'}</span></div>
    ${a.strength ? `<div class="a-line">${a.strength}</div>` : ''}
    ${a.suggestion ? `<div class="a-line accent">建议：${a.suggestion}</div>` : ''}
    ${(d.risks || []).map(r => `<div class="risk">${r}</div>`).join('')}
  `;

  const stops = d.stops || [];
  $('#timeline').innerHTML = stops.map(s => {
    let crowd = '';
    if (s.crowd !== null && s.crowd !== undefined) {
      const cls = s.crowd >= 60 ? 'crowd-high' : (s.crowd <= 10 ? 'crowd-low' : '');
      crowd = `<span class="badge ${cls}">人流 ${s.crowd.toFixed(0)}</span>`;
    }
    const metro = s.metro
      ? `<span class="badge">${String(s.metro).slice(0, 14)}</span>` : '';
    const reasons = (s.reasons && s.reasons.length)
      ? `<div class="stop-reasons">${s.reasons.join('；')}</div>` : '';
    return `
      <div class="stop">
        <div class="stop-head">
          <span class="stop-time">${s.arrive}</span>
          <span class="stop-name">${s.name}</span>
          <span class="badge">${s.level || '—'}</span>
          ${crowd}${metro}
        </div>
        <div class="stop-meta">${s.district || ''} · 停留约 ${s.duration_min} 分钟</div>
        ${reasons}
      </div>`;
  }).join('') + `<div class="stop-meta total">
      全程约 ${d.total_distance_km} 公里（直线估算）</div>`;

  renderMap(stops);
  $('#result-block').scrollIntoView({ block: 'start' });
}

function renderMap(stops) {
  const valid = stops.filter(s => s.lat != null && s.lon != null);
  if (!valid.length || !window.L) {
    map?.remove();
    map = mapLayer = null;
    $('#map').textContent = valid.length ? '地图暂时无法加载' : '无坐标数据';
    return;
  }
  if (!map) {
    $('#map').replaceChildren();
    map = L.map('map').setView([valid[0].lat, valid[0].lon], 11);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18, attribution: '&copy; OpenStreetMap',
    }).addTo(map);
  }
  if (mapLayer) map.removeLayer(mapLayer);
  mapLayer = L.layerGroup().addTo(map);

  const coords = [];
  valid.forEach((s, i) => {
    coords.push([s.lat, s.lon]);
    L.marker([s.lat, s.lon])
      .bindPopup(`<b>${i + 1}. ${s.name}</b><br>${s.arrive} · ${s.district || ''}`)
      .addTo(mapLayer);
  });
  if (coords.length > 1) {
    L.polyline(coords, { color: '#4c8dff', weight: 2.5, opacity: 0.85 }).addTo(mapLayer);
    map.fitBounds(coords, { padding: [30, 30] });
  } else {
    map.setView(coords[0], 13);
  }
  requestAnimationFrame(() => map?.invalidateSize());
}

// ────────── 重置 ──────────

function restart() {
  selectPane('conversation');
  $('#trip-tab').textContent = '行程';
  sessionId = null;
  readyForItinerary = false;
  lastItinerary = null;
  $('#messages').innerHTML = '';
  $('#profile').innerHTML = '<div class="empty">还没开始聊</div>';
  knownInfoReady.then((panel) => panel && panel.reset());
  hide($('#cta-block'));
  hide($('#result-block'));
  hide($('#btn-restart'));
  if (chatConfigured) show($('#starters'));
  if (mapLayer && map) { map.removeLayer(mapLayer); mapLayer = null; }
  if (chatConfigured) greet();
  $('#input').focus();
}

function greet() {
  addMessage('assistant',
    '这次出发，你最想留点时间做什么？\n\n可以说说和谁一起去、能玩多久，或是想避开什么。',
    { name: '平台助手', team: 'Where to Travel', region: '', kind: 'local' });
}

// ────────── 用户系统 ──────────

async function refreshUser() {
  try {
    const d = await getJSON('/api/auth/me');
    currentUser = d.user;
  } catch (e) {
    currentUser = null;
  }
  renderUserBox();
}

function renderUserBox() {
  const box = $('#user-box');
  if (!box) return;
  if (currentUser) {
    const tag = currentUser.role === 'agency'
      ? `<span class="role-badge">文旅局</span>` : '';
    const org = currentUser.org_name
      ? `<span class="org-name">${esc(currentUser.org_name)}</span>` : '';
    box.innerHTML = `${tag}${org}<span class="user-name">${esc(currentUser.nickname || currentUser.email)}</span>
      ${currentUser.role === 'agency' ? '<a href="/console">开发台</a>' : ''}
      <a href="#" id="btn-logout">退出</a>`;
    $('#btn-logout').onclick = async (e) => {
      e.preventDefault();
      await postJSON('/api/auth/logout', {});
      currentUser = null;
      renderUserBox();
      addMessage('assistant', '已退出登录。当前对话仍在页面上，但刷新后就没了。');
    };
    show($('#btn-history'));
  } else {
    // ⚠️ 登录入口不放在本页 —— 跳独立登录页，登录后回到对话
    box.innerHTML = `<a href="/login?next=%2Fchat" id="btn-login">登录</a>`;
    hide($('#btn-history'));
  }
}

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s == null ? '' : String(s);
  // 补引号转义（BUG-8）：textContent→innerHTML 不处理引号，
  // 值插入 src="..."/value="..." 等属性时可被引号逃逸
  return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

// 登录/注册统一走独立页 /login（本页不再内嵌弹窗）。
// 需要用户主动登录的场景（分享、看历史）一律跳转，并带 next 回跳地址。
function gotoLogin(nextPath) {
  location.href = '/login?next=' + encodeURIComponent(nextPath || '/chat');
}

async function openHistory() {
  show($('#history-drawer'));
  const list = $('#history-list');
  list.innerHTML = '<div class="empty">载入中……</div>';
  try {
    const d = await getJSON('/api/history');
    if (!d.items.length) {
      list.innerHTML = '<div class="empty">还没有保存的行程。</div>';
      return;
    }
    list.innerHTML = d.items.map((it) => `
      <div class="history-item" data-sid="${it.id}">
        <div class="hi-main">
          <div class="hi-motiv">${esc(it.motivation || '未定动机')}</div>
          <div class="hi-meta">${fmtTime(it.created_at)} · ${it.turn_count} 轮${it.has_itinerary ? ' · 有行程' : ''}</div>
        </div>
        <button class="hi-del" data-del="${it.id}" title="删除">×</button>
      </div>`).join('');

    list.querySelectorAll('.history-item').forEach((el) => {
      el.onclick = (e) => {
        if (e.target.dataset.del) return;
        loadHistory(el.dataset.sid);
      };
    });
    list.querySelectorAll('.hi-del').forEach((el) => {
      el.onclick = async (e) => {
        e.stopPropagation();
        if (!confirm('删除这次记录？')) return;
        try {
          await fetch(`/api/history/${el.dataset.del}`, {
            method: 'DELETE', credentials: 'include',
          });
          el.closest('.history-item').remove();
        } catch (err) { alert(err.message); }
      };
    });
  } catch (e) {
    list.innerHTML = `<div class="empty">载入失败：${esc(e.message)}</div>`;
  }
}

async function loadHistory(sid) {
  try {
    const d = await getJSON(`/api/history/${sid}`);
    hide($('#history-drawer'));
    restart();
    $('#messages').replaceChildren();
    hide($('#starters'));
    renderProfile(d.profile || {});
    show($('#btn-restart'));
    sessionId = d.session_id;
    knownInfoReady.then((panel) => panel && panel.load(sessionId));
    (d.messages || []).forEach((m) => {
      addMessage(m.role === 'user' ? 'user' : 'assistant', m.content, m.source);
    });
    if (d.itinerary?.stops?.length) {
      renderItinerary(d.itinerary);
    }
    addMessage('assistant', `（已载入 ${fmtTime(d.created_at)} 的对话，继续聊会接着这个会话。）`);
  } catch (e) { alert(e.message); }
}

function fmtTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d)) return iso.slice(0, 16);
  return `${d.getMonth() + 1}月${d.getDate()}日 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

// ────────── 事件绑定 ──────────

$('#btn-send').onclick = () => send();
$('#btn-itinerary').onclick = makeItinerary;
$('#btn-restart').onclick = restart;

$('#input').addEventListener('keydown', (e) => {
  if (chatConfigured && e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send();
  }
});

// 自动调整高度
$('#input').addEventListener('input', function () {
  if (!chatConfigured) $('#btn-send').textContent = '复制';
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 140) + 'px';
});

document.querySelectorAll('button.st').forEach(btn => {
  btn.onclick = () => send(btn.textContent);
});

// 历史抽屉
$('#btn-history').onclick = openHistory;
$('#history-close').onclick = () => hide($('#history-drawer'));

// ────────── 启动 ──────────

loadStats();
greet();
refreshUser();
$('#input').focus();

// ────────── 分享行程 ──────────

(function initShare() {
  const btn = document.getElementById('btn-share');
  const modal = document.getElementById('share-modal');
  if (!btn || !modal) return;

  btn.onclick = () => {
    if (!lastItinerary) { alert('先生成一条行程再分享'); return; }
    if (!currentUser) {
      // ⚠️ 匿名会话刷新即丢 —— 先把行程暂存到浏览器，登录回来再接上
      try {
        sessionStorage.setItem('pending_share',
          JSON.stringify({ itinerary: lastItinerary, at: Date.now() }));
      } catch (e) { /* 存不下就算了 */ }
      gotoLogin('/chat');
      return;
    }
    openShareForm(lastItinerary);
  };

  function openShareForm(itin) {
    const mot = (itin.motivation || '').trim();
    document.getElementById('share-title').value =
      mot ? `${mot} · 一日行程` : '我的一日行程';
    document.getElementById('share-body').value = '';
    document.getElementById('share-error').textContent = '';
    modal.classList.remove('hidden');
  }
  window.__openShareForm = openShareForm;

  // 登录后若有待分享的行程，自动弹出
  (function resumePendingShare() {
    let raw = null;
    try { raw = sessionStorage.getItem('pending_share'); } catch (e) {}
    if (!raw) return;
    try {
      const p = JSON.parse(raw);
      // 30 分钟内有效
      if (!p.itinerary || Date.now() - (p.at || 0) > 30 * 60 * 1000) {
        sessionStorage.removeItem('pending_share');
        return;
      }
      sessionStorage.removeItem('pending_share');
      lastItinerary = p.itinerary;
      const wait = setInterval(() => {
        if (currentUser) {
          clearInterval(wait);
          openShareForm(p.itinerary);
          addMessage('assistant', '欢迎回来。接着把刚才那条行程分享出去吧。');
        }
      }, 400);
      setTimeout(() => clearInterval(wait), 15000);
    } catch (e) { sessionStorage.removeItem('pending_share'); }
  })();

  document.getElementById('share-close').onclick =
    () => modal.classList.add('hidden');
  modal.onclick = (e) => {
    if (e.target === modal) modal.classList.add('hidden');
  };

  document.getElementById('share-submit').onclick = async () => {
    const title = document.getElementById('share-title').value.trim();
    const body = document.getElementById('share-body').value.trim();
    const err = document.getElementById('share-error');
    if (!title) { err.textContent = '给行程起个名字吧'; return; }

    const btnS = document.getElementById('share-submit');
    btnS.disabled = true;
    try {
      await postJSON('/api/posts', {
        title,
        body,
        type: 'inspiration',
        itinerary: lastItinerary,
        motivation: lastItinerary.motivation || null,
        cover_url: null,
      });
      modal.classList.add('hidden');
      addMessage('assistant',
        `已发布到「旅游灵感」：**${title}**。去首页能看到它。`);
    } catch (e) {
      err.textContent = e.message;
    } finally {
      btnS.disabled = false;
    }
  };
})();

// ────────── 从浏览页带词进来 ──────────
// /chat?q=成都  → 填进输入框，不自动发送（让用户补全意图）
(function fillQuery() {
  const q = new URLSearchParams(location.search).get('q');
  if (!q) return;
  const input = document.getElementById('input');
  if (input) {
    hide($('#starters'));
    input.value = q;
    input.focus();
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 140) + 'px';
  }
})();
