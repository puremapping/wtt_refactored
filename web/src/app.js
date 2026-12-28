/* Where to Travel — 前端（多轮对话版 + 用户系统） */

import { initPanel } from './known-info.js';
import {
  button, confirmMotivation, node, offerChatRetry, preserveChatPrimary, primaryOf, proposalAction,
  renderCard, shouldOfferMotivation, text as cleanText,
} from './g4-cards.js';
import { createTripView } from './trip-view.js';

const $ = (s) => document.querySelector(s);
const show = (el) => el.classList.remove('hidden');
const hide = (el) => el.classList.add('hidden');

let sessionId = null;
let readyForItinerary = false;
let epoch = 0;
let knownState;
let choiceHost;
let proposalHost;
let generateAction;
let lastItinerary = null;
let busy = false;
let chatConfigured = true;
let currentUser = null;      // 登录用户，null = 匿名
// 会话级「已确认主动机」标记：确认过就不再重复弹同一张动机卡
let confirmedPrimary = null;
const tripView = createTripView({ selectPane, replan: () => makeItinerary() });
const knownInfoReady = initPanel(document, {
  blocked: () => busy,
  onState(state) {
    knownState = state;
    tripView.syncKnown(state);
    if (state.expired) expireSession();
    $('#btn-send').disabled = $('#btn-itinerary').disabled = busy || state.busy;
  },
  onCorrected(state) {
    clearActions();
    updateReady(state.ready);
    tripView.markStale('偏好已更新，当前仍是上次行程。');
    $('#g4-status').textContent = state.ready ? '已更新清单，可以查看行程' : '已更新清单';
  },
  onProfile: (p) => renderProfile(p || {}),
});

// ────────── 基础 ──────────

function selectPane(id) {
  $('.layout').classList.toggle('show-trip', id === 'trip');
  for (const button of document.querySelectorAll('.pane-switch button')) {
    button.setAttribute('aria-pressed', button.getAttribute('aria-controls') === id);
  }
  if (id === 'trip') tripView.resize();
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
function expireSession() {
  clearActions();
  updateReady(false);
  tripView.markStale('会话不可用，仍可查看上次行程。', false);
  $('#g4-status').textContent = '这次会话已不可用，请重新开始。';
}

function requestError(error, fallback) {
  if (error?.status === 403 || error?.status === 404) {
    expireSession();
    return '会话不可用，请重新开始。';
  }
  if (error?.status === 429) return '操作过于频繁，请稍后再试。';
  if (error?.name === 'TimeoutError') return '等待超时，请先核对当前记录再继续。';
  return fallback;
}

async function postJSON(url, body) {
  const r = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout?.(90000),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(d.error || '请求失败'), { status: r.status });
  return d;
}

async function getJSON(url, timeoutMs) {
  const controller = timeoutMs ? new AbortController() : null;
  let timer;
  const read = async () => {
    const r = await fetch(url, {
      credentials: 'include', ...(controller ? { signal: controller.signal } : {}),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || `请求失败 (${r.status})`);
    return d;
  };
  try {
    // 不只依赖 abort：即使 fetch/响应体忽略信号，也必须结束等待并释放 busy。
    return await (controller ? Promise.race([
      read(),
      new Promise((_, reject) => {
        timer = setTimeout(() => {
          reject(Object.assign(new Error('清单读取超时'), { name: 'TimeoutError' }));
          controller.abort();
        }, timeoutMs);
      }),
    ]) : read());
  } finally {
    clearTimeout(timer);
  }
}

let loadingTimer;
function loading(on, text) {
  clearTimeout(loadingTimer);
  $('#messages').setAttribute('aria-busy', String(on));
  $('#btn-send').disabled = $('#btn-itinerary').disabled = on || busy || !!knownState?.busy;
  if (generateAction) generateAction.disabled = on;
  if (!on) {
    hide($('#loading'));
    return;
  }
  $('#g4-status').textContent = '';
  loadingTimer = setTimeout(() => {
    $('#loading-text').textContent = text;
    show($('#loading'));
  }, 200);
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
    tag.className = source.kind === 'local' ? 'msg-src src-local' : 'msg-src src-external';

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
  $('#conversation-list').appendChild(div);
  scrollToBottom();
  return div;
}

function addTyping() {
  const div = document.createElement('div');
  div.className = 'msg assistant';
  div.id = 'typing';
  div.innerHTML = '<div class="bubble"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>';
  $('#conversation-list').appendChild(div);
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
  const rows = node('dl', 'pf-list');
  for (const [k, label] of Object.entries(FIELD_LABELS)) {
    if (!label) continue;
    const value = Array.isArray(p[k]) ? p[k].map(cleanText).filter(Boolean).join('、') : p[k];
    if (typeof value !== 'string' && !Number.isFinite(value)) continue;
    if (value === '') continue;
    const intensity = Number.isInteger(p.primary_intensity) && p.primary_intensity >= 1 && p.primary_intensity <= 5;
    const suffix = k === 'primary' && intensity ? ' · ' + p.primary_intensity + '/5' : '';
    rows.append(node('dt', '', label), node('dd', '', String(value) + (k === 'hours' ? ' 小时' : suffix)));
  }
  box.replaceChildren(rows.childElementCount ? rows : node('div', 'empty', '还在了解中…'));
}

function updateReady(ready) {
  readyForItinerary = !!ready;
  const offer = readyForItinerary && !tripView.plan?.stops.length;
  $('#cta-block').classList.toggle('hidden', !offer);
  $('#trip-tab').textContent = offer ? '可生成行程' : '行程';
}

function clearActions() {
  choiceHost?.remove();
  proposalHost?.remove();
  generateAction?.remove();
  choiceHost = proposalHost = generateAction = null;
}

// 只清「提议 / 看行程」按钮，保留动机卡：
// 确认后卡片留在对话流里显示「已选择 · X」，不当成过期动作抹掉。
function clearFollowups() {
  proposalHost?.remove();
  generateAction?.remove();
  proposalHost = generateAction = null;
}

function offerGeneration(stack, version) {
  if (!readyForItinerary || tripView.plan?.stops.length) return;
  generateAction = button('看行程', () => {
    if (version === epoch && readyForItinerary && !tripView.plan?.stops.length) makeItinerary();
  }, 'primary small');
  stack.append(generateAction);
}

/**
 * 一次 /api/chat 往返的共享实现。
 *
 * 手动发送与动机卡「卡片即对话」的自动代发共用这一段：同一端点、同一
 * 会话守卫、同一收尾（打字指示、加载态、清单刷新、提议卡）。
 */
async function exchangeChat(text, confirmed = null) {
  const version = ++epoch;
  $('#welcome').hidden = true;
  show($('#btn-restart'));
  busy = true;
  hide($('#starters'));
  addMessage('user', text);
  addTyping();
  loading(true, '正在理解你的想法……');
  try {
    let d = await postJSON('/api/chat', { text, session_id: sessionId });
    if (version !== epoch) return { ok: false, stale: true };
    if (!cleanText(d?.session_id) || sessionId && d.session_id !== sessionId || !cleanText(d.reply)) {
      throw new Error('没有收到有效的会话回复');
    }
    if (confirmed) {
      // chat 接口通常不携带 known_info，先读最新清单，再在刷新前保留用户确认值。
      if (!Array.isArray(d.known_info?.groups) || !Array.isArray(d.known_info?.missing)) {
        const info = await getJSON('/api/session/' + encodeURIComponent(sessionId) + '/known-info', 10000)
          .catch(error => {
            // 超时保留已确认快照，走现有失败提示与仅重发聊天入口。
            if (error?.name === 'TimeoutError') throw error;
            return null;
          });
        if (version !== epoch) return { ok: false, stale: true };
        d = { ...d, known_info: Array.isArray(info?.groups) && Array.isArray(info?.missing)
          ? info : confirmed.view };
      }
      d = preserveChatPrimary(d, confirmed.view, confirmed.value);
    }
    window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));
    sessionId = d.session_id;
    removeTyping();
    const message = addMessage('assistant', cleanText(d.reply) || '已收到你的消息', d.delegated_to);
    const stack = message.querySelector('.msg-stack');
    renderProfile(d.profile || {});
    updateReady(d.ready);
    const valid = !d.itinerary || renderItinerary(d.itinerary, stack);
    if (d.logged_in === false && d.itinerary && valid && lastItinerary) showLoginHint();
    if (d.action_error) {
      addMessage('assistant', '这次没能生成行程，请调整时长或偏好后重试。');
      tripView.markStale('未能生成新行程，当前显示上次结果。');
    }
    const panel = await knownInfoReady;
    if (version !== epoch) return { ok: false, stale: true };
    const view = panel && await panel.refreshFromChat(d);
    if (version !== epoch) return { ok: false, stale: true };
    if (valid && d.proposal && !d.action_error) showProposal(d.proposal);
    return { ok: true, view, stack, panel, d, version };
  } catch (error) {
    if (version !== epoch) return { ok: false, stale: true };
    removeTyping();
    return { ok: false, error: requestError(error, '这次没有收到有效回复，请稍后再试。') };
  } finally {
    if (version === epoch) {
      busy = false;
      loading(false);
    }
  }
}

/**
 * 把所选动机转成一条自然语言输入，自动发进 /api/chat（卡片即对话）。
 *
 * 失败时不丢已确认的清单值：返回可重试入口，重试只重发、不重复写清单纠正。
 */
async function autoSendMotivation(sentence, confirmed) {
  if (busy || knownState?.busy) return { ok: false, error: '正在处理上一条消息，请稍后再试。' };
  if (!chatConfigured) return { ok: false, error: '本站尚未配置 AI 对话，你可以先整理出行需求。' };
  clearFollowups();
  const result = await exchangeChat(sentence, confirmed);
  if (!result.ok) {
    return result.stale
      ? { ok: false, stale: true }
      : { ok: false, error: result.error };
  }
  const { stack, view, version, d } = result;
  // 同会话已确认 primary 后不再重复弹同一张动机卡
  if (!d.itinerary && !tripView.plan?.stops.length && !d.proposal && !d.action_error) {
    const knownPrimary = confirmedPrimary || primaryOf(view);
    if (!shouldOfferMotivation(view, knownPrimary)) offerGeneration(stack, version);
  }
  scrollToBottom();
  return { ok: true, view, version };
}

function offerMotivation(stack, panel, view, version) {
  const host = node('div');
  choiceHost = host;
  stack.append(host);
  renderCard(host, 'motivation', version, {
    skip: clearActions,
    async confirm(value) {
      const state = panel.getState();
      const sid = sessionId;
      if (busy || state.busy || version !== epoch || host !== choiceHost ||
          state.sessionId !== sid || state.view !== view) return '清单已变化，请查看最新信息';
      if (state.draft) return '请先处理清单里未提交的修改';
      // onCorrected 会 clearActions；先释放动作引用，保留此卡片的选择回执。
      choiceHost = null;
      let saved;
      let continuationVersion = version;
      const current = () => sid === sessionId && continuationVersion === epoch;
      const continueChat = async (sentence) => {
        if (!current()) return { ok: false, stale: true };
        const pending = autoSendMotivation(sentence, saved);
        continuationVersion = epoch;
        return pending;
      };
      const result = await confirmMotivation({
        value,
        submit: ops => panel.submit(ops),
        postChat: continueChat,
        onSaved: key => {
          if (!current()) return;
          confirmedPrimary = key;
          saved = { value: key, view: panel.getState().view };
        },
      });
      if (!current()) return;
      if (!result.submitted) {
        choiceHost = host;
        return result.error;
      }
      if (!result.ok) {
        if (!result.sentence) stack.append(node('p', 'g4-warn', result.error));
        else {
          stack.append(node('p', 'g4-warn', result.error));
          const retryHost = node('div');
          choiceHost = retryHost;
          stack.append(retryHost);
          offerChatRetry(retryHost, { sentence: result.sentence, send: continueChat });
        }
      }
      scrollToBottom();
    },
  });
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
  if (busy || knownState?.busy || !chatConfigured) return;
  const t = (text || $('#input').value).trim();
  if (!t) return;
  clearActions();
  $('#input').value = '';
  $('#input').style.height = 'auto';

  const result = await exchangeChat(t);
  if (!result.ok) {
    if (result.stale) return;
    addMessage('assistant', result.error);
    return;
  }
  const { stack, panel, view, version, d } = result;
  if (!d.itinerary && !tripView.plan?.stops.length && !d.proposal && !d.action_error) {
    // 同会话已确认 primary（或清单里已有 primary）后不再重复弹同一张动机卡
    const knownPrimary = confirmedPrimary || primaryOf(view);
    if (panel && shouldOfferMotivation(view, knownPrimary)) {
      offerMotivation(stack, panel, view, version);
    } else offerGeneration(stack, version);
  }
  scrollToBottom();
  if (document.activeElement === document.body && $('#input').clientWidth) $('#input').focus();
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
  $('#conversation-list').appendChild(box);
  scrollToBottom();
}

// ────────── 修改确认卡片 ──────────

const ACTION_LABELS = {
  replace: '换掉', remove: '去掉', add: '增加一站',
  reorder: '调整顺序', regenerate: '重新生成整条',
};

function showProposal(p) {
  const payload = proposalAction(p, tripView.plan?.stops || []);
  if (!payload || !tripView.plan) {
    addMessage('assistant', '请先核对当前行程和要修改的站点。');
    return;
  }
  const version = epoch;
  const revision = tripView.plan.revision;
  const box = node('section', 'g4-card proposal');
  proposalHost = box;
  const actions = node('div', 'g4-actions');
  const caption = ACTION_LABELS[payload.action] + (payload.target ? '「' + payload.target + '」' : '');
  box.append(node('h3', '', '待确认 · ' + caption), node('p', '', cleanText(p.reason)), actions);
  const yes = button('确认修改', async () => {
    if (version !== epoch || busy || knownState?.busy || proposalHost !== box ||
        tripView.plan?.revision !== revision || yes.disabled) return;
    yes.disabled = no.disabled = true;
    const ok = await requestTrip(payload);
    if (!ok && version === epoch) {
      box.replaceChildren(node('p', '', '未能确认修改结果，请先核对行程再试。'));
    }
  }, 'primary small');
  const no = button('取消', () => {
    box.replaceChildren(node('p', 'g4-note', '已取消修改'));
    proposalHost = null;
  });
  actions.append(yes, no);
  $('#conversation-list').append(box);
}

function makeItinerary() { return requestTrip(null); }

async function requestTrip(modification) {
  if (busy || knownState?.busy || !sessionId) return false;
  const version = epoch;
  busy = true;
  loading(true, modification ? '正在调整行程…' : '正在编排行程…');
  try {
    const url = modification ? '/api/itinerary/modify' : '/api/itinerary';
    const d = await postJSON(url, { session_id: sessionId, ...modification });
    if (version !== epoch) return false;
    if (d?.session_id !== sessionId) throw new Error('会话已变化');
    const message = addMessage('assistant', modification ? '已收到调整结果。' : '这是本次行程。');
    const keepIdentity = modification && modification.action !== 'regenerate';
    if (!renderItinerary(d, message.querySelector('.msg-stack'), keepIdentity)) return false;
    clearActions();
    if (!currentUser && lastItinerary) showLoginHint();
    tripView.open();
    return true;
  } catch (error) {
    if (version !== epoch) return false;
    tripView.markStale('未能确认更新，当前显示上次结果。', !modification);
    addMessage('assistant', requestError(error, '暂时无法编排行程，请核对时间与偏好后重试。'));
    return false;
  } finally {
    if (version === epoch) {
      loading(false);
      busy = false;
    }
  }
}

function renderItinerary(d, stack, modifying = false) {
  if (!tripView.render(d, stack, modifying)) {
    stack.append(node('p', 'g4-warn', '行程信息不完整，暂时无法展示。'));
    tripView.markStale('行程信息不完整，当前显示上次结果。');
    return false;
  }
  lastItinerary = d.stops.length ? d : null;
  updateReady(readyForItinerary);
  if (!lastItinerary) stack.append(node('p', 'g4-note', '暂无可安排的站点，请调整时长或偏好。'));
  scrollToBottom();
  return true;
}

// ────────── 重置 ──────────

function restart() {
  ++epoch;
  busy = false;
  loading(false);
  clearActions();
  tripView.reset();
  $('#g4-status').textContent = '';
  $('#welcome').hidden = false;
  selectPane('conversation');
  $('#trip-tab').textContent = '行程';
  sessionId = null;
  readyForItinerary = false;
  lastItinerary = null;
  confirmedPrimary = null;
  $('#conversation-list').replaceChildren();
  $('#profile').innerHTML = '<div class="empty">还没开始聊</div>';
  knownInfoReady.then((panel) => panel && panel.reset());
  hide($('#cta-block'));
  hide($('#result-block'));
  hide($('#btn-restart'));
  if (chatConfigured) show($('#starters'));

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
      <div class="history-item" data-sid="${esc(it.id)}">
        <div class="hi-main">
          <div class="hi-motiv">${esc(it.motivation || '未定动机')}</div>
          <div class="hi-meta">${esc(fmtTime(it.created_at))} · ${esc(it.turn_count)} 轮${it.has_itinerary ? ' · 有行程' : ''}</div>
        </div>
        <button class="hi-del" data-del="${esc(it.id)}" title="删除">×</button>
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
  if (knownState?.busy) {
    alert('正在保存清单，请稍后打开历史记录。');
    return;
  }
  const request = ++epoch;
  busy = true;
  clearActions();
  removeTyping();
  loading(true, '正在读取行程…');
  try {
    const d = await getJSON('/api/history/' + encodeURIComponent(sid));
    if (request !== epoch) return;
    if (d?.session_id !== sid || !Array.isArray(d.messages)) throw new Error();
    hide($('#history-drawer'));
    restart();
    const version = epoch;
    $('#welcome').hidden = true;
    $('#conversation-list').replaceChildren();
    hide($('#starters'));
    renderProfile(d.profile || {});
    show($('#btn-restart'));
    sessionId = d.session_id;
    const panel = await knownInfoReady;
    if (version !== epoch) return;
    panel?.load(sessionId).then(view => {
      if (epoch === version && view) updateReady(view.ready);
    });
    (d.messages || []).forEach((m) => {
      addMessage(m.role === 'user' ? 'user' : 'assistant', m.content, m.source);
    });
    const message = addMessage('assistant', '已载入 ' + fmtTime(d.created_at) + ' 的对话，可以继续聊。');
    if (d.itinerary) renderItinerary(d.itinerary, message.querySelector('.msg-stack'));
  } catch {
    if (request === epoch) alert('无法加载这条历史记录。');
  } finally {
    if (request === epoch) {
      busy = false;
      loading(false);
    }
  }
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
