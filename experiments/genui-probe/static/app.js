/* wtt_genui_probe — 消息内嵌渲染器
 *
 * 抄自 assistant-ui 的三层设计（代码不用，只抄结构）：
 *   1. 一条消息 = parts[]，界面是其中一种 part，不是右侧持久栏
 *   2. component 名走 ALLOWLIST，白名单即安全边界
 *   3. 未命中 → Fallback，不崩、不整屏空白
 *
 * 零依赖、零构建链、零 LLM。所有 esc() 收口，不裸拼 innerHTML。
 */
'use strict';

function esc(s) {
  // 兜底：对象/数组不许显示成 [object Object]，转成可读 JSON（防数据结构不匹配时的裸字符串）
  if (s != null && typeof s === 'object') {
    if (typeof s.label === 'string') s = s.label;
    else if (typeof s.text === 'string') s = s.text;
    else s = JSON.stringify(s);
  }
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

// ---- 组件实现（业务专属，通用库不会自带）----

const RENDERERS = {
  MotiveCheck(p) {
    const chips = (p.heard || []).map(x => `<span>${esc(x)}</span>`).join('');
    // 并列提问：questions 数组，每个问题一组选项（抄 Layla：多问题×少选项）
    const questions = p.questions || [];
    const blocks = questions.map((q, qi) => {
      const qtext = q.question ? `<div class="q-title">${esc(q.question)}</div>` : '';
      const qchips = (q.heard || []).map(x => `<span>${esc(x)}</span>`).join('');
      // 选项可能是字符串，也可能是 {label, image:{url,author,license,source}}（服务端查的真图）
      const opts = (q.options || []).map(x => {
        const label = typeof x === 'string' ? x : (x.label || '');
        const img = (typeof x === 'object' && x.image) ? x.image : null;
        const credit = img
          ? `<span class="credit">${esc(img.license)} · ${esc(img.author)}</span>` : '';
        const thumb = img
          ? `<img class="opt-img" src="${esc(img.url)}" alt="${esc(label)}" loading="lazy">` : '';
        return `<button class="opt ${img ? 'with-img' : ''}" data-say="${esc(label)}"
          ${img ? `data-src="${esc(img.source)}"` : ''}>
          ${thumb}<span class="opt-label">${esc(label)}</span>${credit}</button>`;
      }).join('');
      return `<div class="q-block" data-q="${qi}">${qtext}
        ${qchips ? `<div class="chips">${qchips}</div>` : ''}
        ${qtext ? '<div class="q-hint">点一下就能回答：</div>' : ''}
        <div class="opts">${opts || '—'}</div></div>`;
    }).join('');

    // 兼容旧格式（单问题，无 questions 数组）
    if (!questions.length) {
      const opts = (p.options || []).map(x => {
        const label = typeof x === 'string' ? x : (x.label || '');
        const img = (typeof x === 'object' && x.image) ? x.image : null;
        const credit = img
          ? `<span class="credit">${esc(img.license)} · ${esc(img.author)}</span>` : '';
        const thumb = img
          ? `<img class="opt-img" src="${esc(img.url)}" alt="${esc(label)}" loading="lazy">` : '';
        return `<button class="opt ${img ? 'with-img' : ''}" data-say="${esc(label)}">
          ${thumb}<span class="opt-label">${esc(label)}</span>${credit}</button>`;
      }).join('');
      return `<h4>听到这些 <span class="gui-type">MotiveCheck</span></h4>
        <div class="chips">${chips}</div>
        <div style="font-size:12px;color:#6b7280;margin-top:6px">点一下就能回答：</div>
        <div class="opts">${opts || '—'}</div>`;
    }

    const nq = questions.length;
    return `<h4>还想了解 ${nq} 件事 <span class="gui-type">MotiveCheck</span></h4>
      ${chips ? `<div class="chips">${chips}</div>` : ''}
      <div class="q-list">${blocks}</div>
      <div class="q-foot">答哪个都行，没答的下轮继续问</div>`;
  },

  SpotCandidate(p) {
    const img = p.image;
    const thumb = img
      ? `<img class="cand-img" src="${esc(img.url)}" alt="${esc(p.name)}" loading="lazy">` : '';
    const credit = img
      ? `<span class="credit">${esc(img.license)} · ${esc(img.author)}</span>` : '';
    const acts = (p.actions || []).map(a =>
      `<button class="opt act-${esc(a.kind)}" data-spot="${esc(p.name)}" data-kind="${esc(a.kind)}">${esc(a.label)}</button>`).join('');
    return `<h4>推荐一个点 <span class="gui-type">SpotCandidate</span></h4>
      <div class="cand">${thumb}<div class="cand-body">
        <strong>${esc(p.name)}</strong>
        <div style="font-size:12px;color:#6b7280">${esc(p.brief || '')}</div>
        <div style="font-size:12px;margin-top:4px">${esc(p.reason)}</div>
        ${credit}</div></div>
      <div class="opts">${acts}</div>`;
  },

  ItineraryCard(p) {
    const rows = (p.stops || []).map(s => {
      const img = s.image;
      const thumb = img
        ? `<img class="stop-img" src="${esc(img.url)}" alt="${esc(s.name)}" loading="lazy">`
        : '';
      const credit = img
        ? `<span class="credit">${esc(img.license)} · ${esc(img.author)}</span>` : '';
      return `<tr><td>${esc(s.arrive)}</td>
        <td>${thumb}<span>${esc(s.name)}</span>${credit}</td>
        <td>${s.crowd == null ? '—' : esc(s.crowd)}</td></tr>`;
    }).join('');
    const risks = (p.risks || []).map(r =>
      `<div style="font-size:12px;color:#8a6d3b;margin-top:6px">⚠ ${esc(r)}</div>`).join('');
    return `<h4>${esc(p.motivation)} · ${esc(p.hours)} 小时 <span class="gui-type">ItineraryCard</span></h4>
      <table><tr><td>到达</td><td>站点</td><td>人流</td></tr>${rows}</table>${risks}`;
  },

  AvoidNote(p) {
    const items = (p.items || []).map(i =>
      `<tr><td>${esc(i.name)}</td><td>${esc(i.reason)}</td>
       <td><code>${esc(i.code)}</code></td></tr>`).join('');
    return `<h4>${esc(p.title || '避开说明')} <span class="gui-type">AvoidNote</span></h4>
      <table>${items}</table>`;
  },

  PaceBar(p) {
    const pct = p.level === '松散' ? 30 : (p.level === '适中' ? 60 : 90);
    return `<h4>节奏 · ${esc(p.level)} <span class="gui-type">PaceBar</span></h4>
      <div class="bar"><i style="width:${pct}%"></i></div>
      <div style="font-size:12px;color:#6b7280;margin-top:6px">
        每站步行约 ${esc(p.walk_min_per_stop)} 分钟 · 同伴：${esc(p.companions)}</div>`;
  },

  CrowdWarning(p) {
    // action.endpoint 必须是后端已注册路由；这里只展示，不真发请求（探针无后端写操作）
    return `<div class="gui warn">
      <h4>拥挤预警 <span class="gui-type">CrowdWarning</span></h4>
      <div>${esc(p.stop)} 饱和指数 ${esc(p.saturation)}</div>
      <button class="act" data-endpoint="${esc(p.action && p.action.endpoint)}"
        disabled>${esc(p.action && p.action.label || '操作')}（探针不发送）</button>
    </div>`;
  },
};

// 白名单 = 安全边界。未知名一律不渲染。
const ALLOWLIST = Object.freeze(Object.keys(RENDERERS));

function renderNode(node) {
  if (node == null || typeof node !== 'object') return esc(node);
  const name = node.component;
  if (!ALLOWLIST.includes(name)) {
    return `<div class="fallback">未知组件 <code>${esc(name)}</code> → 已降级，未渲染任何内容（白名单：${esc(ALLOWLIST.join(', '))}）</div>`;
  }
  // props 只透传，不在这里补/编数据；children 本探针不用（扁平 card）
  return `<div class="gui">${RENDERERS[name](node.props || {})}</div>`;
}

function renderPart(part) {
  switch (part.type) {
    case 'text':
      return `<div class="part-text">${esc(part.text)}</div>`;
    case 'generative-ui': {
      const root = part.spec && part.spec.root;
      if (Array.isArray(root)) return root.map(renderNode).join('');
      return renderNode(root);
    }
    default:
      return `<div class="fallback">未知 part 类型 <code>${esc(part.type)}</code> → 忽略</div>`;
  }
}

function renderMessage(m) {
  const parts = (m.parts || []).map(renderPart).join('');
  const body = parts || '<div class="part-text" style="color:#9aa2ae">（空消息）</div>';
  return `<div class="msg ${m.role === 'user' ? 'user' : 'assistant'}">
    <div class="bubble">${body}</div></div>`;
}

// ---- 状态：一个对话流贯穿探询 / 选点 / 串线 ----
let state = [];
let sessionId = null;
let selected = [];      // 服务端返回的已选景点
let profile = null;     // 服务端返回的画像进度 {status:{维度:done|todo}, done, total}
let seq = 0;
const uid = () => `local-${++seq}`;
const textMsg = (t) => ({id: uid(), role: 'assistant', parts: [{type: 'text', text: t}]});

// 画像维度顺序（与 session_store.DIMENSION_ORDER 对齐）
const DIMENSIONS = ['动机', '目的地', '同伴', '时长', '节奏', '兴趣', '避开'];

// 右侧栏：信息收集进度清单（抄 Layla：用户实时知道自己还差什么）
function renderProfile() {
  const box = document.getElementById('profile');
  if (!box) return;
  if (!profile) {
    box.innerHTML = '<div class="p-empty">开始聊之后，这里会显示还差哪些信息</div>';
    return;
  }
  const status = profile.status || {};
  const done = profile.done || 0;
  const total = profile.total || DIMENSIONS.length;
  const pct = total ? Math.round(done * 100 / total) : 0;
  const rows = DIMENSIONS.map(d => {
    const st = status[d];
    // 后端若给了列表外的维度，也显示出来（前端不硬编码事实，只认后端给的状态）
    if (st === undefined) return '';
    const mark = st === 'done' ? '✓' : '○';
    return `<li class="${st === 'done' ? 'p-done' : 'p-todo'}">
      <span class="p-mark">${mark}</span>${esc(d)}</li>`;
  }).join('');
  const extra = Object.keys(status).filter(d => !DIMENSIONS.includes(d)).map(d => {
    const st = status[d];
    return `<li class="${st === 'done' ? 'p-done' : 'p-todo'}">
      <span class="p-mark">${st === 'done' ? '✓' : '○'}</span>${esc(d)}</li>`;
  }).join('');
  const ready = profile.ready === true;
  const core = profile.core || ['目的地', '同伴', '时长'];
  const coreTodo = core.filter(d => status[d] !== 'done');
  const foot = ready ? '必要信息齐了，可以选点'
    : (coreTodo.length ? '还差：' + coreTodo.join('、') : '继续补充信息');
  box.innerHTML = `
    <div class="p-title">信息收集进度</div>
    <div class="p-count">${done} / ${total}</div>
    <div class="bar"><i style="width:${pct}%"></i></div>
    <ul class="p-list">${rows}${extra}</ul>
    <div class="p-foot">${esc(foot)}</div>`;
}

async function callChat(body) {
  const r = await fetch('/api/chat', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)
  });
  return await r.json();
}

function applyResult(d) {
  if (d.session_id) sessionId = d.session_id;
  if (Array.isArray(d.selected)) selected = d.selected;
  if (d.profile) profile = d.profile;
  if (d.message && Array.isArray(d.message.parts) && d.message.parts.length) {
    state.push(d.message);
  } else {
    // 结构不对时不产生空气泡，把原样回显出来便于排查
    state.push(textMsg('（响应结构异常：' + JSON.stringify(d).slice(0, 160) + '）'));
  }
  renderAll();
}

async function send(text) {
  const t = (text || '').trim();
  if (!t) return;
  state.push({id: uid(), role: 'user', parts: [{type: 'text', text: t}]});
  renderAll();
  try {
    const d = await callChat({session_id: sessionId, text: t, history: state.slice(0, -1)});
    if (d.error) throw new Error(d.error);
    applyResult(d);
  } catch (e) {
    state.push(textMsg('（连接失败：' + e.message + '）'));
    renderAll();
  }
}

async function spotAct(spot, kind) {
  state.push({id: uid(), role: 'user',
    parts: [{type: 'text', text: kind === 'accept' ? ('要这个：' + spot) : '换一个'}]});
  renderAll();
  try {
    const d = await callChat({session_id: sessionId, action: kind, spot,
                              history: state.slice(0, -1)});
    if (d.error) throw new Error(d.error);
    applyResult(d);
  } catch (e) {
    state.push(textMsg('（连接失败：' + e.message + '）'));
    renderAll();
  }
}

async function doRoute() {
  try {
    const d = await callChat({session_id: sessionId, action: 'route', history: state});
    if (d.error) throw new Error(d.error);
    applyResult(d);
  } catch (e) {
    state.push(textMsg('（连接失败：' + e.message + '）'));
    renderAll();
  }
}

function renderAll() {
  const thread = document.getElementById('thread');
  thread.innerHTML = state.map(renderMessage).join('');
  thread.scrollTop = thread.scrollHeight;
  window.scrollTo(0, document.body.scrollHeight);
  const nGui = state.reduce((n, m) => n + (m.parts || []).filter(
    p => p.type === 'generative-ui').length, 0);
  const unknown = state.reduce((n, m) => n + (m.parts || []).filter(
    p => p.type === 'generative-ui' && p.spec && p.spec.root &&
         !ALLOWLIST.includes(p.spec.root.component)).length, 0);
  document.getElementById('meta').textContent =
    `${state.length} 条消息 · ${nGui} 个组件 · 已选 ${selected.length} 个点` +
    (unknown ? ` · ${unknown} 降级` : '');
  // 「排路线」只在选了至少一个点后出现
  document.getElementById('btn-route').classList.toggle('hidden', selected.length === 0);
  renderProfile();
  window.__PROBE__ = {messages: state, allowlist: ALLOWLIST, selected, unknown, profile};
}

function newConversation() {
  state = []; sessionId = null; selected = []; seq = 0; profile = null;
  renderAll();
  document.getElementById('input').focus();
}

async function main() {
  const inp = document.getElementById('input');
  document.getElementById('btn-send').addEventListener('click', () => {
    const v = inp.value; inp.value = ''; send(v);
  });
  inp.addEventListener('keydown', e => {
    if (e.key === 'Enter') { const v = e.target.value; e.target.value = ''; send(v); }
  });
  document.getElementById('btn-new').addEventListener('click', newConversation);
  document.getElementById('btn-route').addEventListener('click', doRoute);

  // 事件委托：景点卡的「要这个/换一个」发 action；普通选项（MotiveCheck）当用户发言
  document.getElementById('thread').addEventListener('click', e => {
    const spotBtn = e.target.closest('[data-spot]');
    if (spotBtn) {
      spotAct(spotBtn.getAttribute('data-spot'), spotBtn.getAttribute('data-kind'));
      return;
    }
    const btn = e.target.closest('.opt');
    if (btn) send(btn.getAttribute('data-say'));
  });

  // 首屏回放示例；点「新对话」开始自己的
  const res = await fetch('/api/messages');
  const data = await res.json();
  state = data.messages.map(m => ({...m, id: m.id || uid()}));
  renderAll();
}

main();
