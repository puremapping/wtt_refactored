/* Where to Travel — 前端（多轮对话版 + 用户系统） */

import { initPanel } from './known-info.js';
import {
  button, confirmMotivation, node, offerChatRetry, preserveChatPrimary, primaryOf, proposalAction,
  renderAssumptions, renderAssumptionEditor, renderCard, renderGenerateEntry,
  renderWeatherBackupCard, shouldOfferMotivation, escapeHtml, unescapeHtml, text as cleanText,
} from './g4-cards.js';
import {
  applyNeedsConfirmation, createLocationApi, createTripView, renderConfirmation,
} from './trip-view.js';
// 014 I3-B（反馈 56）：来源改消息内行内引用（独立侧栏面板已移除）
import { renderInlineSourceCitations } from './evidence.js';

const $ = (s) => document.querySelector(s);
const show = (el) => el?.classList.remove('hidden');
const hide = (el) => el?.classList.add('hidden');
const conversationHost = () => $('#conversation-list') || $('#messages') || document.body;

function ensureHost(id, parent) {
  let el = document.getElementById(id);
  if (!el) {
    el = document.createElement('div');
    el.setAttribute('id', id);
    (parent || $('#messages') || document.body).appendChild(el);
  }
  return el;
}
// 014 I3-B（反馈 55）：生成/重新生成入口宿主从聊天输入框上方移到右栏 #trip 侧边栏；
// 右栏缺失时（夹具/旧页面）退回 #messages，行为与文案切换不变。
const generateEntryHost = () => ensureHost('g4-generate-entry', $('#trip'));
const confirmationHost = () => ensureHost('g4-confirmation-host', conversationHost());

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
// 忙碌守卫单点：发消息/生成/确认/重试/载入历史共用同一判断，不再散落多处
const actionBusy = () => busy || !!knownState?.busy;
let currentUser = null;      // 登录用户，null = 匿名
// 会话级「已确认主动机」标记：确认过就不再重复弹同一张动机卡
let confirmedPrimary = null;
let listeningMode = false;       // 非任务式倾听：不追问、不弹卡、弱化生成入口
let pendingConfirmation = null;  // 模型覆盖用户强意图的待确认状态
const tripView = createTripView({
  selectPane,
  replan: () => makeItinerary(),
  onReorder: (payload) => submitReorder(payload),
});
const knownInfoReady = initPanel(document, {
  blocked: () => busy,
  onState(state) {
    knownState = state;
    tripView.syncKnown(state);
    // 确认锁单一真相源：清单撤回 primary（视图不再含 primary）后清本地锁，
    // 让下一次发送重新弹出动机卡，不被旧确认锁压住。
    if (confirmedPrimary && !primaryOf(state.view)) confirmedPrimary = null;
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
  $('.layout')?.classList.toggle('show-trip', id === 'trip');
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
      const note = $('#service-note span');
      if (note) note.textContent = d.chat_configured === false
        ? '本站尚未配置 AI 对话。你可以先整理出行需求，复制后留用。'
        : '景区库还没有数据，暂时无法按景区自动编排行程。';
      show($('#service-note'));
    }
    if (d.chat_configured === false) {
      chatConfigured = false;
      hide($('#starters'));
      if ($('#input')) $('#input').placeholder = '写下目的地、出发时间和你的偏好…';
      if ($('#btn-send')) $('#btn-send').textContent = '复制';
      if ($('#btn-send')) $('#btn-send').onclick = copyDraft;
    }
    if ($('#stats')) $('#stats').textContent =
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

// 超时文案单一口径：requestError 与 getJSON 共用，不再各自一套说法
const TIMEOUT_ERROR_TEXT = '等待超时，请先核对当前记录再继续。';

function requestError(error, fallback) {
  if (error?.status === 403 || error?.status === 404) {
    expireSession();
    return '会话不可用，请重新开始。';
  }
  if (error?.status === 429) return '操作过于频繁，请稍后再试。';
  if (error?.name === 'TimeoutError') return TIMEOUT_ERROR_TEXT;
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
          reject(Object.assign(new Error(TIMEOUT_ERROR_TEXT), { name: 'TimeoutError' }));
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
  $('#messages')?.setAttribute?.('aria-busy', String(on));
  if ($('#btn-send')) {
    $('#btn-send').disabled = on || actionBusy();
    if ($('#btn-itinerary')) $('#btn-itinerary').disabled = $('#btn-send').disabled;
  }
  if (generateAction) generateAction.disabled = on;
  if (!on) {
    hide($('#loading'));
    return;
  }
  if ($('#g4-status')) $('#g4-status').textContent = '';
  loadingTimer = setTimeout(() => {
    if ($('#loading-text')) $('#loading-text').textContent = text;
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
  conversationHost().appendChild(div);
  scrollToBottom();
  return div;
}

function addTyping() {
  const div = document.createElement('div');
  div.className = 'msg assistant';
  div.id = 'typing';
  div.innerHTML = '<div class="bubble"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>';
  conversationHost().appendChild(div);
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

// #profile 空态统一写入口：不再各处直接 innerHTML 拼写
function setProfileMessage(text) {
  const box = $('#profile');
  if (box) box.innerHTML = '<div class="empty">' + escapeHtml(text) + '</div>';
}

function updateReady(ready) {
  readyForItinerary = !!ready;
  const offer = readyForItinerary && !tripView.plan?.stops.length && !listeningMode;
  $('#cta-block')?.classList.toggle('hidden', !offer);
  const tab = $('#trip-tab');
  if (tab) tab.textContent = offer ? '可生成行程' : '行程';
}

function clearActions() {
  choiceHost?.remove();
  proposalHost?.remove();
  generateAction?.remove();
  choiceHost = proposalHost = generateAction = null;
  pendingConfirmation = null;
  const host = document.getElementById('g4-confirmation-host');
  if (host) host.replaceChildren();
}

// 只清「提议 / 看行程」按钮，保留动机卡：
// 确认后卡片留在对话流里显示「已选择 · X」，不当成过期动作抹掉。
function clearFollowups() {
  proposalHost?.remove();
  generateAction?.remove();
  proposalHost = generateAction = null;
}

function offerGeneration(stack, version) {
  if (!readyForItinerary || tripView.plan?.stops.length || listeningMode) return;
  generateAction = button('看行程', () => {
    if (version === epoch && readyForItinerary && !tripView.plan?.stops.length) makeItinerary();
  }, 'primary small');
  stack.append(generateAction);
}

// 014 US1：常驻生成/重新生成入口。倾听模式（非任务式且尚无行程）弱化入口，
// 不额外追问；已有行程时按最新手动强意图重新生成。
function refreshGenerateEntry() {
  const host = generateEntryHost();
  const has = !!tripView.plan?.stops?.length;
  if (listeningMode && !has) {
    host.replaceChildren();
    host.hidden = true;
    return;
  }
  host.hidden = false;
  renderGenerateEntry(host, {
    hasItinerary: has,
    itinerary: has ? tripView.plan : null,
    onTrigger(action) {
      if (actionBusy() || !sessionId) return;
      makeItinerary(action === 'regenerate' ? { regenerate: true } : null);
    },
  });
}

/**
 * 一次 /api/chat 往返的共享实现。
 *
 * 手动发送与动机卡「卡片即对话」的自动代发共用这一段：同一端点、同一
 * 会话守卫、同一收尾（打字指示、加载态、清单刷新、提议卡）。
 */
async function exchangeChat(text, confirmed = null) {
  const version = ++epoch;
  let knownInfoDegraded = false; // 确认路径清单 GET 非超时失败 → 快照兜底需标记降级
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
        const infoOk = Array.isArray(info?.groups) && Array.isArray(info?.missing);
        d = { ...d, known_info: infoOk ? info : confirmed.view };
        knownInfoDegraded = !infoOk;
      }
      d = preserveChatPrimary(d, confirmed.view, confirmed.value);
    }
    window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));
    // 清单 GET 非超时失败：在事件派发后打降级标记，不污染对外 detail 的既有字段
    if (knownInfoDegraded) d.known_info_degraded = true;
    void mountAgencyConsent(d, { triggerText: text, version });
    sessionId = d.session_id;
    removeTyping();
    const turn = presentTurn(d);
    // 014 接缝字段（mode / action_result / needs_confirmation）显式声明非任务式时倾听；
    // 旧 013 纯聊天响应不带这些字段，保持既有动机卡与追问行为不退化。
    const has014Seam = MODES_014.includes(d.mode)
      || d.action_result != null || d.needs_confirmation != null
      || d.proposed_itinerary != null;
    const isTask = MODES_014.includes(d.mode)
      ? d.mode === 'task_recommendation'
      : !!(d.itinerary || d.proposal || d.needs_confirmation
        || d.action_result === 'pending_confirmation' || d.action_result?.status === 'pending_confirmation');
    listeningMode = has014Seam && !isTask;
    const message = addMessage('assistant', unescapeHtml(turn.reply) || '已收到你的消息', d.delegated_to);
    const stack = message.querySelector('.msg-stack') || message;
    // 014 I3-B（反馈 56）：AI 回复带来源时，消息内行内编号引用 + <details> 来源卡；
    // 无来源字段时不渲染。冲突来源双方并列（renderInlineSourceCitations 保证）。
    const inlineSources = renderInlineSourceCitations(d);
    if (inlineSources) {
      const srcHost = node('div', 'msg-inline-sources');
      srcHost.innerHTML = inlineSources;
      stack.appendChild(srcHost);
    }
    renderProfile(d.profile || {});
    updateReady(d.ready);
    let valid = true;
    // 非任务式不弹行程卡；模型覆盖待确认时不渲染 proposed_itinerary（门控 apply）
    if (turn.show_itinerary_card && isTask && d.itinerary
        && turn.action_result.status !== 'pending_confirmation') {
      valid = renderItinerary(d.itinerary, stack);
    }
    if (d.logged_in === false && turn.show_itinerary_card && valid && lastItinerary) showLoginHint();
    if (d.action_error) {
      addMessage('assistant', '这次没能生成行程，请调整时长或偏好后重试。');
      tripView.markStale('未能生成新行程，当前显示上次结果。');
    }
    const panel = await knownInfoReady;
    if (version !== epoch) return { ok: false, stale: true };
    const view = panel && await panel.refreshFromChat(d);
    if (version !== epoch) return { ok: false, stale: true };
    const nc = normalizeNeedsConfirmation(d, turn);
    if (isTask && nc) {
      handleNeedsConfirmation(d, nc, stack, version);
    } else if (isTask && d.proposal && !d.action_error) {
      showProposal(d.proposal);
    }
    const assumptions = Array.isArray(d.assumptions)
      ? d.assumptions
      : (Array.isArray(d.itinerary?.assumptions) ? d.itinerary.assumptions : []);
    if (isTask && assumptions.length) mountAssumptions(stack, assumptions, version);
    refreshGenerateEntry();
    // 014 I3-B（反馈 53）：画像撤出聊天页（只留个人页 /me）；设置面板三态随聊天往返挂载
    void mountAutoWritePanel();
    return { ok: true, view, stack, panel, d, version, turn };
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

// 014 结构化 needs_confirmation 与 013 布尔/字符串接缝统一成确认对象（HTML 预转义）
function normalizeNeedsConfirmation(d, turn) {
  let nc = turn.needs_confirmation;
  const raw = d.needs_confirmation;
  const pending = raw === true || d.action_result === 'pending_confirmation'
    || d.action_result?.status === 'pending_confirmation';
  if (!nc && pending) {
    nc = {
      required: true,
      action_description: escapeHtml(d.confirmation_prompt || d.reason || '等待你确认后执行行程动作'),
      overridden_intent: escapeHtml('用户已确认的手动安排'),
    };
  }
  if (!nc) return null;
  const src = raw && typeof raw === 'object' ? raw : {};
  return {
    ...nc,
    state: src.state || d.confirmation_state || nc.state || 'pending',
    expires_at: src.expires_at || d.confirmation_expires_at || nc.expires_at || null,
  };
}

// 模型提议覆盖用户强意图：未确认不得渲染/应用 proposed_itinerary。
function handleNeedsConfirmation(d, nc, stack, version) {
  const state = String(nc.state || 'pending').toLowerCase();
  const expired = state === 'expired'
    || (nc.expires_at && !Number.isNaN(Date.parse(nc.expires_at)) && Date.parse(nc.expires_at) < Date.now());
  const rejected = state === 'rejected' || state === 'cancelled' || state === 'canceled';
  const failed = state === 'failed';
  const host = confirmationHost();
  clearActions();
  if (expired) {
    pendingConfirmation = { nc, state: 'expired', version };
    host.replaceChildren(node('p', 'g4-warn', '这次请示已过期，手动顺序保持不变，请重新发起。'));
    return;
  }
  if (rejected || failed) {
    pendingConfirmation = { nc, state, version };
    stack.append(node('p', 'g4-note', rejected
      ? '已拒绝这次覆盖，手动顺序保持不变。'
      : '这次覆盖未能执行，手动顺序保持不变。'));
    return;
  }
  pendingConfirmation = {
    nc, d, version, stack, state: 'pending',
    proposed: d.proposed_itinerary || d.action_result?.proposed_itinerary || null,
    proposal: d.proposal || null,
    planRevision: tripView.plan?.revision ?? null,
  };
  renderConfirmation(host, nc, {
    onConfirm: () => confirmPendingConfirmation(version),
    onCancel: () => cancelPendingConfirmation(version),
  });
  host.scrollIntoView?.({ block: 'nearest' });
}

function cancelPendingConfirmation(version) {
  const pending = pendingConfirmation;
  if (!pending || version !== epoch) return;
  pendingConfirmation = null;
  confirmationHost().replaceChildren();
  pending.stack?.append(node('p', 'g4-note', '已取消这次覆盖，手动顺序保持不变。'));
}

async function confirmPendingConfirmation(version) {
  const pending = pendingConfirmation;
  if (!pending || version !== epoch || actionBusy()) return;
  const host = confirmationHost();
  host.replaceChildren();
  pendingConfirmation = null;
  // 会话/行程已变化则视为过期，绝不覆盖用户当前手动顺序
  if (pending.planRevision != null && tripView.plan?.revision !== pending.planRevision) {
    host.replaceChildren(node('p', 'g4-warn', '这次请示已过期，手动顺序保持不变，请重新发起。'));
    return;
  }
  if (pending.proposal && !pending.proposed) {
    const payload = proposalAction(pending.proposal, tripView.plan?.stops || []);
    if (!payload) {
      host.replaceChildren(node('p', 'g4-warn', '没有可应用的行程提议，手动顺序保持不变。'));
      return;
    }
    const ok = await requestTrip(payload);
    if (!ok && version === epoch) {
      host.replaceChildren(node('p', 'g4-warn', '这次修改未能执行，请先核对行程再试。'));
    }
    return;
  }
  if (!pending.proposed) {
    host.replaceChildren(node('p', 'g4-warn', '没有可应用的行程提议，手动顺序保持不变。'));
    return;
  }
  const applied = applyNeedsConfirmation(tripView.plan, {
    needs_confirmation: pending.nc,
    proposed_itinerary: pending.proposed,
    itinerary: pending.proposed,
    changed_at: pending.d.changed_at || new Date().toISOString(),
  }, true);
  if (!applied.applied || !applied.itinerary) {
    host.replaceChildren(node('p', 'g4-warn', '这次覆盖未能执行，手动顺序保持不变。'));
    return;
  }
  const message = addMessage('assistant', '已按你的确认更新行程。');
  const ok = renderItinerary(applied.itinerary, message.querySelector('.msg-stack') || message, true);
  if (!ok) host.replaceChildren(node('p', 'g4-warn', '行程信息不完整，手动顺序保持不变。'));
  refreshGenerateEntry();
}

// 假设「可修改」的 onEdit 落地：本地编辑后记录到聊天流（不伪装成已确认事实）
function mountAssumptions(stack, assumptions, version) {
  const host = node('div', 'g4-assumptions-host');
  stack.append(host);
  const render = () => renderAssumptions(host, assumptions, {
    onEdit(index, item) {
      if (version !== epoch || item?.editable !== true) return;
      const editor = node('div', 'g4-assumption-editor-host');
      host.append(editor);
      renderAssumptionEditor(editor, item, {
        onCancel() { editor.remove(); },
        onSave(next) {
          const previous = assumptions[index].text;
          assumptions[index] = { ...assumptions[index], text: next, status: 'assumption' };
          if (Array.isArray(tripView.plan?.assumptions)) tripView.plan.assumptions = assumptions;
          render();
          editor.remove();
          stack.append(node('p', 'g4-note', '已记录这条假设的修改。'));
          if (sessionId && chatConfigured) send(`把假设「${previous}」改为「${next}」`);
        },
      });
    },
  });
  render();
  return host;
}

// 用户本地拖拽/上下移强意图：回传 /api/itinerary/modify，但不进入模型覆盖确认门。
// 服务端回执仅同步元数据，保留用户本地乐观顺序。
async function submitReorder(payload) {
  if (!sessionId || !payload?.override) return;
  try {
    await postJSON('/api/itinerary/modify', {
      session_id: sessionId,
      action: 'reorder',
      target: payload.override.target,
      stops: payload.stops,
      override: payload.override,
    });
  } catch {
    tripView.markStale('拖拽已在本页生效，但未能同步到服务端。', false);
  }
}

/**
 * 把所选动机转成一条自然语言输入，自动发进 /api/chat（卡片即对话）。
 *
 * 失败时不丢已确认的清单值：返回可重试入口，重试只重发、不重复写清单纠正。
 */
async function autoSendMotivation(sentence, confirmed) {
  if (actionBusy()) return { ok: false, error: '正在处理上一条消息，请稍后再试。' };
  if (!chatConfigured) return { ok: false, error: '本站尚未配置 AI 对话，你可以先整理出行需求。' };
  clearFollowups();
  const result = await exchangeChat(sentence, confirmed);
  if (!result.ok) {
    return result.stale
      ? { ok: false, stale: true }
      : { ok: false, error: result.error };
  }
  const { stack, view, version, d } = result;
  // 同会话已确认 primary 后不再重复弹同一张动机卡；倾听模式不追问
  if (!listeningMode && !d.itinerary && !tripView.plan?.stops.length
      && !d.proposal && !d.action_error && !pendingConfirmation) {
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
      let retryWrap = null; // 单一重试宿主：失败重画时替换内容，不堆叠重试卡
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
          // 单一重试宿主：失败重试仍失败时替换旧卡（含旧警告），不堆叠出
          // 多张可各自重发的卡（重试 host 堆叠可重复发消息）。
          if (!retryWrap) {
            retryWrap = node('div');
            stack.append(retryWrap);
          }
          retryWrap.replaceChildren(node('p', 'g4-warn', result.error));
          choiceHost = retryWrap;
          offerChatRetry(retryWrap, { sentence: result.sentence, send: continueChat });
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
  if (actionBusy() || !chatConfigured) return;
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
  if (!listeningMode && !d.itinerary && !tripView.plan?.stops.length
      && !d.proposal && !d.action_error && !pendingConfirmation) {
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
  conversationHost().appendChild(box);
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
    if (version !== epoch || actionBusy() || proposalHost !== box ||
        tripView.plan?.revision !== revision || yes.disabled) return;
    yes.disabled = no.disabled = true;
    const ok = await requestTrip(payload);
    if (!ok && version === epoch) {
      // 失败不残留无按钮旧卡：恢复标题/说明/按钮并给出可读提示，可再次确认或取消
      yes.disabled = no.disabled = false;
      box.replaceChildren(
        node('h3', '', '待确认 · ' + caption),
        node('p', '', cleanText(p.reason)),
        node('p', 'g4-warn', '未能确认修改结果，请先核对行程再试。'),
        actions,
      );
    }
  }, 'primary small');
  const no = button('取消', () => {
    box.replaceChildren(node('p', 'g4-note', '已取消修改'));
    proposalHost = null;
  });
  actions.append(yes, no);
  conversationHost().append(box);
}

let regenerateOverrides = null;
function makeItinerary(entry = null) {
  regenerateOverrides = entry && entry.action === 'regenerate'
    ? (tripView.plan?.user_overrides || []) : null;
  return requestTrip(null);
}

async function requestTrip(modification) {
  if (actionBusy() || !sessionId) return false;
  const version = epoch;
  busy = true;
  loading(true, modification ? '正在调整行程…' : '正在编排行程…');
  try {
    const url = modification ? '/api/itinerary/modify' : '/api/itinerary';
    const body = modification
      ? { session_id: sessionId, ...modification }
      : { session_id: sessionId, ...(regenerateOverrides ? { user_overrides: regenerateOverrides } : {}) };
    const d = await postJSON(url, body);
    if (version !== epoch) return false;
    if (d?.session_id !== sessionId) throw new Error('会话已变化');
    const message = addMessage('assistant', modification ? '已收到调整结果。' : '这是本次行程。');
    const keepIdentity = modification && modification.action !== 'regenerate';
    if (!renderItinerary(d, message.querySelector('.msg-stack'), keepIdentity)) return false;
    clearActions();
    if (!currentUser && lastItinerary) showLoginHint();
    tripView.open();
    listeningMode = false;
    refreshGenerateEntry();
    if (Array.isArray(d.assumptions) && d.assumptions.length) {
      const stack = message.querySelector('.msg-stack') || message;
      mountAssumptions(stack, d.assumptions, version);
    }
    return true;
  } catch (error) {
    if (version !== epoch) return false;
    tripView.markStale('未能确认更新，当前显示上次结果。', !modification);
    addMessage('assistant', requestError(error, '暂时无法编排行程，请核对时间与偏好后重试。'));
    return false;
  } finally {
    regenerateOverrides = null;
    if (version === epoch) {
      busy = false; // 先释放忙碌再收加载态，与其余收尾一致（否则发送按钮滞留禁用）
      loading(false);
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
  // 014 US2（I2）：行程落定后挂载/刷新天气与雨天备选卡（真实接口查询）
  void refreshWeatherBackupCard();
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
  if ($('#g4-status')) $('#g4-status').textContent = '';
  if ($('#welcome')) $('#welcome').hidden = false;
  selectPane('conversation');
  if ($('#trip-tab')) $('#trip-tab').textContent = '行程';
  sessionId = null;
  updateReady(false); // ready 翻转一律走 updateReady 单点
  lastItinerary = null;
  confirmedPrimary = null;
  listeningMode = false;
  conversationHost().replaceChildren();
  setProfileMessage('还没开始聊');
  knownInfoReady.then((panel) => panel && panel.reset());
  hide($('#cta-block'));
  hide($('#result-block'));
  hide($('#btn-restart'));
  refreshGenerateEntry();
  // 014 I3-B（反馈 54 前端部分）：位置栏已撤出聊天页，重置后仅同步天气卡（会话已清空 → 隐藏）
  void refreshWeatherBackupCard();
  if (chatConfigured) show($('#starters'));

  if (chatConfigured) greet();
  $('#input')?.focus();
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

// 统一转义层别名：所有 innerHTML 与 presentTurn 预转义共用 escapeHtml
const esc = escapeHtml;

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
  if (actionBusy()) {
    alert('正在处理上一条消息，请稍后再打开历史记录。');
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

if ($('#btn-send')) $('#btn-send').onclick = () => send();
if ($('#btn-itinerary')) $('#btn-itinerary').onclick = () => makeItinerary();
if ($('#btn-restart')) $('#btn-restart').onclick = restart;

$('#input')?.addEventListener('keydown', (e) => {
  if (chatConfigured && e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send();
  }
});

// 自动调整高度
$('#input')?.addEventListener('input', function () {
  if (!chatConfigured && $('#btn-send')) $('#btn-send').textContent = '复制';
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 140) + 'px';
});

document.querySelectorAll('button.st').forEach(btn => {
  btn.onclick = () => send(btn.textContent);
});

// 历史抽屉
if ($('#btn-history')) $('#btn-history').onclick = openHistory;
if ($('#history-close')) $('#history-close').onclick = () => hide($('#history-drawer'));

// ────────── 014 I3-B：P10 组件挂载调整 ──────────
// 反馈 53：旅行画像撤出聊天页（mountProfilePanel 只留个人页 /me，本页不再动态挂载/预热）；
// 反馈 54（前端部分）：位置栏撤出聊天页（mountLocationBar 导出保留在 trip-view.js，待清理）；
// 雨天备选卡保留：继续经 locationApi 读同会话坐标接口（/api/weather 带 session_id）。
// mountAutoWriteState → 设置面板（三态如实，总闸关闭不自动写）保持不变。

const locationApi = createLocationApi((url, init) => fetch(url, init));
let autoWritePanel = null;
let weatherCardToken = 0;

// 设置面板「画像自动记录」三态（总闸关闭如实显示）；无设置面板则不挂载。
// me.js 是个人页脚本，动态导入避免其页面初始化副作用跑在聊天页。
async function mountAutoWritePanel() {
  const pane = document.getElementById('pane-settings');
  if (!pane) return null;
  let host = document.getElementById('us2-auto-write-host');
  if (!host) {
    host = document.createElement('div');
    host.setAttribute('id', 'us2-auto-write-host');
    pane.appendChild(host);
  }
  if (host.dataset.us2AutoWriteBound === '1') return autoWritePanel;
  host.dataset.us2AutoWriteBound = '1';
  try {
    const meModule = await import('./me.js');
    if (typeof meModule?.mountAutoWriteState !== 'function') return null;
    autoWritePanel = await meModule.mountAutoWriteState(host, {
      load: async () => (await getJSON('/api/memories?view=013')).auto_write_state ?? null,
    });
  } catch { /* 设置页脚本不可导入时如实留空，不伪造状态 */ }
  return autoWritePanel;
}

// 聊天页天气与雨天备选卡：真实 /api/weather 查询（不编造天气）；
// 采纳必须显式经 POST /api/weather/backup/adopt 后才替换主行程
async function refreshWeatherBackupCard(manualCondition = null) {
  const host = ensureHost('us2-weather-host', $('#messages'));
  if (!sessionId || !lastItinerary) {
    host.replaceChildren();
    host.hidden = true;
    return null;
  }
  const token = ++weatherCardToken;
  host.hidden = false;
  let context = null;
  try {
    context = await locationApi.fetchWeather({
      sessionId,
      city: lastItinerary.city,
      ...(manualCondition ? { manualCondition } : {}),
    }) || null;
  } catch { context = null; }
  if (token !== weatherCardToken) return null;
  const itinBackup = lastItinerary.weather_backup || null;
  const ctxBackup = context && context.weather_backup;
  const backup = (ctxBackup && Array.isArray(ctxBackup.preview_stops) && ctxBackup.preview_stops.length)
    ? ctxBackup
    : (itinBackup && (Array.isArray(itinBackup.preview_stops) || Array.isArray(itinBackup.stops))
      ? itinBackup : null);
  const weather = context
    ? { ...context, weather_backup: backup }
    : { weather_backup: backup, available: false };
  renderWeatherBackupCard(host, weather, {
    itinerary: lastItinerary,
    onManualCondition(condition) { void refreshWeatherBackupCard(condition); },
    onAdopt(adopted, extra) {
      // 卡片给出的是规范化（camelCase）备选；采纳接口按 snake_case 契约读取，
      // 这里在 app.js 内完成形状转换，不改 g4-cards/trip-view。
      let payload = extra && extra.payload ? extra.payload : null;
      if (payload && payload.backup && typeof payload.backup === 'object') {
        payload = {
          ...payload,
          backup: {
            ...payload.backup,
            preview_stops: payload.backup.previewStops ?? payload.backup.preview_stops ?? [],
            original_stops: payload.backup.originalStops ?? payload.backup.original_stops
              ?? (lastItinerary ? lastItinerary.stops : []),
            substitutes_used: payload.backup.substitutes ?? payload.backup.substitutes_used ?? [],
          },
        };
      }
      void adoptWeatherBackup(adopted, payload);
    },
  });
  return weather;
}

async function adoptWeatherBackup(adopted, payload) {
  if (!sessionId || actionBusy()) return;
  if (!adopted) {
    // 暂不采纳：主行程不变，不发任何请求
    refreshWeatherBackupCard().catch(() => {});
    return;
  }
  if (!payload) return;
  const version = epoch;
  busy = true;
  loading(true, '正在采纳雨天备选…');
  try {
    const d = await locationApi.adoptBackup(payload);
    if (version !== epoch) return;
    if (!d || !Array.isArray(d.stops)) throw new Error('采纳结果无效');
    clearActions();
    const message = addMessage('assistant', '已采纳雨天备选，主行程已更新。');
    if (!renderItinerary(d, message.querySelector('.msg-stack') || message, true)) {
      throw new Error('采纳结果无效');
    }
    tripView.open();
    listeningMode = false;
    refreshGenerateEntry();
  } catch (error) {
    if (version !== epoch) return;
    tripView.markStale('未能采纳雨天备选，当前显示上次结果。', false);
    addMessage('assistant', requestError(error, '这次没能采纳雨天备选，主行程保持不变。'));
  } finally {
    if (version === epoch) {
      busy = false;
      loading(false);
    }
    void refreshWeatherBackupCard();
  }
}

// ────────── 启动 ──────────

refreshGenerateEntry();
loadStats();
greet();
refreshUser();
$('#input')?.focus();
// 014 I3-B（反馈 53）：画像面板不再在聊天页预热/挂载（只留个人页 /me）。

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

// ────────── 014 模式与动作呈现（T009 / P7） ──────────

const MODES_014 = ['non_task_chat', 'task_recommendation'];
const ACTION_STATUSES_014 = ['executed', 'pending_confirmation', 'not_executed'];

const escapePresentationText = escapeHtml;

/**
 * 每轮模式与动作呈现（data-model.md「模式与动作呈现状态」）。
 * 纯函数：不触碰 DOM/网络；普通聊天保持既有自然回应与响应键，
 * 不追问、不弹行程卡；显式推荐/行程立即按任务式给出结果；
 * 涉及行程动作时如实呈现「已执行 / 待确认 / 明确未执行及原因」。
 * 注意：所有展示文本按 HTML 转义，防注入；普通纯文本不受影响。
 */
export function presentTurn(payload, prev) {
  const p = payload && typeof payload === 'object' ? payload : {};
  const itinerary = p.itinerary && typeof p.itinerary === 'object' ? p.itinerary : null;
  const rawMode = p.mode;
  const validMode = MODES_014.includes(rawMode) ? rawMode : null;
  // 缺模式判断不视为错误：按本轮是否带行程自然推断，不报错。
  const mode = validMode || (itinerary ? 'task_recommendation' : 'non_task_chat');
  const mode_error = false;

  const rawAr = p.action_result && typeof p.action_result === 'object' ? p.action_result : null;
  const rawStatus = rawAr && ACTION_STATUSES_014.includes(rawAr.status)
    ? rawAr.status
    : (itinerary ? 'executed' : 'not_executed');
  const action = (rawAr && typeof rawAr.action === 'string' && rawAr.action.trim())
    ? rawAr.action
    : (itinerary ? 'itinerary.generate' : 'chat.reply');

  const action_result = { status: rawStatus, action };
  if (rawStatus === 'not_executed') {
    // 未执行必须给出原因
    action_result.reason = escapePresentationText(
      (rawAr && typeof rawAr.reason === 'string' && rawAr.reason.trim())
        ? rawAr.reason
        : '本轮未发起行程动作',
    );
  } else if (rawStatus === 'pending_confirmation') {
    action_result.description = escapePresentationText(
      (rawAr && typeof rawAr.description === 'string' && rawAr.description.trim())
        ? rawAr.description
        : '等待你确认后执行行程动作',
    );
  } else if (rawAr && typeof rawAr.description === 'string' && rawAr.description.trim()) {
    action_result.description = escapePresentationText(rawAr.description);
  }
  if (rawAr && typeof rawAr.reason === 'string' && rawAr.reason.trim() && rawStatus !== 'not_executed') {
    action_result.reason = escapePresentationText(rawAr.reason);
  }

  const rawNc = p.needs_confirmation && typeof p.needs_confirmation === 'object'
    ? p.needs_confirmation
    : null;
  let needs_confirmation = null;
  if (rawNc) {
    needs_confirmation = {
      required: true,
      action_description: escapePresentationText(
        rawNc.action_description || action_result.description || '等待你确认的行程动作',
      ),
      overridden_intent: escapePresentationText(
        rawNc.overridden_intent || '用户已确认的手动安排',
      ),
    };
  } else if (rawStatus === 'pending_confirmation') {
    // 待确认动作必须同时给出 needs_confirmation
    needs_confirmation = {
      required: true,
      action_description: action_result.description || '等待你确认的行程动作',
      overridden_intent: '用户已确认的手动安排',
    };
  }

  const replySource = typeof p.reply === 'string'
    ? p.reply
    : (prev && typeof prev.reply === 'string' ? prev.reply : '');
  const reply = escapePresentationText(replySource);

  const isTask = mode === 'task_recommendation';
  const show_itinerary_card = isTask && !!itinerary;
  const missingCount = Array.isArray(p.known_info?.missing) ? p.known_info.missing.length : 0;
  // 非任务式聊天绝不追问、绝不弹行程卡；任务式有结果时直接给结果。
  const ask_followup = !isTask
    ? false
    : (!itinerary && rawStatus !== 'pending_confirmation' && missingCount > 0);

  return {
    mode,
    reply,
    action_result,
    needs_confirmation,
    itinerary,
    show_itinerary_card,
    ask_followup,
    requires_restate: false,
    mode_error,
  };
}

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

// ────────── 014 US3（P11-B）：机构首次知情授权接线 ──────────
// 接 /api/chat 真实 consent_disclosure 披露字段；决定经 /api/chat 落地。
// 拒绝即强意图：零外发、继续本地对话、本会话不再弹窗；
// consent_expires_at 过期或接收方/用途/字段范围/版本变更重问。

import {
  agencyConsentFingerprint as consentFingerprint,
  normalizeAgencyConsentDisclosure as normalizeConsentDisclosure,
  renderAgencyConsent as renderConsent,
  shouldPromptAgencyConsent as cardShouldPromptConsent,
} from './g4-cards.js';

const agencyConsentHost = () => ensureHost('us3-agency-consent-host', $('#messages'));
let currentAgencyConsent = {
  trust_decision: null,
  local_only: false,
  fingerprint: null,
  expires_at: null,
};

export function agencyConsentState() { return { ...currentAgencyConsent }; }

export const agencyConsentFingerprint = consentFingerprint;

export function shouldPromptAgencyConsent(disclosure, prior = currentAgencyConsent, now) {
  return cardShouldPromptConsent(disclosure, prior, now);
}

// 决定落地体：只回传决定与触发文本，不注入机构地址/凭据，也不夹带画像或原始聊天。
export function buildAgencyConsentSubmitBody(disclosure, decision, text, sid) {
  const d = normalizeConsentDisclosure(disclosure);
  const optIn = decision && decision.personal_data_opt_in === true
    && decision.trust_decision === 'accepted';
  const fields = optIn && Array.isArray(decision.shared_fields)
    ? decision.shared_fields.filter(f => d.personal_data_whitelist.includes(f))
    : [];
  return {
    text: cleanText(text) || '确认机构授权决定',
    session_id: sid || sessionId,
    trust_decision: decision?.trust_decision === 'rejected' ? 'rejected' : 'accepted',
    personal_data_opt_in: optIn,
    shared_fields: [...new Set(fields)],
  };
}

function clearAgencyConsentHost() {
  const host = document.getElementById('us3-agency-consent-host');
  if (!host) return;
  if (typeof host.replaceChildren === 'function') host.replaceChildren();
  else { host.children.length = 0; try { host.textContent = ''; } catch (_) {} }
  host.hidden = true;
}

export function mountAgencyConsent(response, { triggerText = '', version = null } = {}) {
  const raw = response && (response.consent_disclosure
    || (response.agency_name ? response : null));
  if (!raw) { clearAgencyConsentHost(); return false; }
  const disclosure = normalizeConsentDisclosure(raw);
  if (!cardShouldPromptConsent(disclosure, currentAgencyConsent)) {
    clearAgencyConsentHost();
    return false;
  }
  const host = agencyConsentHost();
  host.hidden = false;
  return renderConsent(host, disclosure, {
    onDecide(decision, d) {
      void submitAgencyConsent(decision, d, triggerText, version);
    },
  });
}

async function submitAgencyConsent(decision, disclosure, triggerText, version) {
  const body = buildAgencyConsentSubmitBody(disclosure, decision, triggerText, sessionId);
  clearAgencyConsentHost();
  if (decision.trust_decision === 'rejected') {
    currentAgencyConsent = {
      trust_decision: 'rejected',
      local_only: true,
      fingerprint: consentFingerprint(disclosure),
      expires_at: null,
    };
    // 登记拒绝意图，保证后续本地对话零外发（不携带任何共享字段或机构地址）
    try { await postJSON('/api/chat', body); } catch { /* 拒绝状态本地仍生效 */ }
    return { ok: true, local_only: true };
  }
  try {
    const d = await postJSON('/api/chat', body);
    sessionId = cleanText(d?.session_id) || sessionId;
    currentAgencyConsent = {
      trust_decision: 'accepted',
      local_only: false,
      personal_data_opt_in: body.personal_data_opt_in,
      shared_fields: [...body.shared_fields],
      fingerprint: consentFingerprint(disclosure),
      expires_at: cleanText(d?.consent_expires_at) || disclosure.expires_at,
    };
    void version;
    return { ok: true, response: d };
  } catch (err) {
    // 落地失败不误记为已授权：重新呈现由用户再决定
    mountAgencyConsent({ consent_disclosure: disclosure }, { triggerText, version });
    return { ok: false, error: requestError(err, '未能保存授权决定，请再试一次。') };
  }
}
