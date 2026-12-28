// 卡片只引用页面内当前业务快照。模型不能指定组件、链接或执行动作。
export function node(tag, kind, label) {
  const el = document.createElement(tag);
  if (kind) el.className = kind;
  if (label != null) el.textContent = label;
  return el;
}

export function button(label, action, kind = 'ghost small') {
  const el = node('button', kind, label);
  el.type = 'button';
  el.onclick = action;
  return el;
}

export const text = value => typeof value === 'string' ? value.trim() : '';
const motivations = [
  ['恢复/逃离', '放松身心'], ['文化/沉浸', '感受人文'], ['连接/关系', '陪伴家人朋友'],
  ['探索/新奇', '探索新鲜事'], ['表达/展示', '拍照分享'], ['成就/完成', '完成心愿'],
  ['美食/感官', '品尝美食'],
];

// 卡片可见文案（motivations 的第二项）与「自动接话」的承接语分开：
// 卡片文案里的「家人/朋友/陪」等词会被后端当成用户手工填的同伴偏好，
// 自动代发的句子必须避开这类词。
const AUTO_HINTS = new Map([
  ['恢复/逃离', '想歇一歇'],
  ['文化/沉浸', '想感受人文'],
  ['连接/关系', '想有人同行'],
  ['探索/新奇', '想探索新鲜事'],
  ['表达/展示', '想拍照记录'],
  ['成就/完成', '想完成心愿'],
  ['美食/感官', '想品尝美食'],
]);

// 后端「显式记忆捕获」的触发词（app/services/long_term_memory.py 的
// _REMEMBER_TRIGGER_RE / _NEG_PREFIX_RE / _POS_PREFIX_RE）。
// 自动代发的文本会以「用户消息」落进会话，命中任一触发词就可能被当成
// 用户在手工下指令 —— 前端直接拦下不发（只改措辞与门控，不改后端）。
const EXPLICIT_MEMORY_TRIGGERS = new RegExp([
  '你记住', '记住我', '记住', '别忘了', '别忘',
  '千万别', '千万不要', '别再给我', '别给我', '别再安排', '别再推荐',
  '别安排', '别推荐', '别去', '不喜欢', '最讨厌', '讨厌', '受不了',
  '不要', '不爱吃', '不爱', '不吃', '不去',
  '我特别喜欢', '我非常喜欢', '我很喜欢', '我超爱', '我喜欢',
].join('|'));

// 「卡片即对话」：把动机选择转成一句自然语言用户输入（不是只发枚举 key）
export function motivationSentence(value) {
  const key = typeof value === 'string' ? value.trim() : '';
  const hint = AUTO_HINTS.get(key);
  if (!key || !hint) return '';
  return `我刚才在卡片里选了「${key}」，${hint}，请据此继续了解我的出行需求。`;
}

// 自动代发文本的安全闸：不得命中显式记忆捕获关键词
export function isSafeAutoText(text) {
  if (typeof text !== 'string' || !text.trim()) return false;
  return !EXPLICIT_MEMORY_TRIGGERS.test(text);
}

// 清单里当前的 primary 值（没有则 null）
export function primaryOf(view) {
  const groups = Array.isArray(view?.groups) ? view.groups : [];
  const group = groups.find(g => g && g.field === 'primary');
  if (!group) return null;
  const current = Array.isArray(group.value) ? group.value[0] : group.value;
  return typeof current === 'string' && current.trim() ? current.trim() : null;
}

// 清单里的 primary 是否仍是刚确认的值（未被模型覆盖或清空）
export function primaryPreserved(view, value) {
  if (!value || typeof value !== 'string') return false;
  return primaryOf(view) === value.trim();
}

// 同会话已确认 primary 后，不再重复弹同一张动机卡
export function shouldOfferMotivation(view, confirmedPrimary) {
  if (confirmedPrimary) return false;
  return !!view?.missing?.some(m => m && m.field === 'primary');
}

// 自动接话只接收用户已确认的动机；刷新前合并权威 primary，不能先显示旧值。
// 不重复提交纠正，也不改动其它字段或服务端 ready 判据。
export function preserveChatPrimary(payload, view, value) {
  const primary = view?.groups?.find(g => g.field === 'primary' && g.value === value);
  if (!primary) throw new Error('缺少已确认的动机快照');
  const info = payload.known_info || view;
  return {
    ...payload,
    profile: { ...payload.profile, primary: value },
    known_info: {
      ...info,
      empty: false,
      groups: [...info.groups.filter(g => g.field !== 'primary'), primary],
      missing: info.missing.filter(m => m.field !== 'primary'),
    },
  };
}

/**
 * 动机卡确认后的「卡片即对话」编排。
 *
 * 顺序：① 清单纠正先落库 → ② 组装自然语言输入 → ③ 自动发一次 /api/chat。
 * postChat 由页面的共享发送链承接，刷新前用 preserveChatPrimary 保留用户确认值。
 * 依赖全部注入（submit / postChat），因此可离线测试（假 fetch、零真实网络）。
 *
 * 返回：{ ok, stage, submitted, sentence, view, chat }
 *   stage: 'value' | 'submit' | 'text' | 'chat'
 */
export async function confirmMotivation({
  value, submit, postChat, sentenceOf = motivationSentence, onSaved,
}) {
  const key = typeof value === 'string' ? value.trim() : '';
  if (!key || typeof submit !== 'function' || typeof postChat !== 'function') {
    return { ok: false, stage: 'value', error: '这次选择无效，请重新选一次' };
  }
  // ① 清单纠正必须先成功落库，否则不自动接话（不把没保存的选择说出去）
  const response = await submit([{ field: 'primary', op: 'replace', value: key }]);
  if (!response) {
    return { ok: false, stage: 'submit', error: '未能确认保存结果，请在已知清单核对后重试' };
  }
  if (typeof onSaved === 'function') onSaved(key);
  const sentence = sentenceOf(key);
  if (!sentence || !isSafeAutoText(sentence)) {
    return { ok: false, stage: 'text', submitted: true,
      error: '这次没能生成接话的句子，请手动补充一句' };
  }
  // ② 自动接话：只发一次
  const result = await postChat(sentence);
  if (!result || !result.ok) {
    return { ok: false, stage: 'chat', submitted: true, sentence, chat: result,
      error: (result && result.error) || '这次没有收到有效回复，请稍后再试。' };
  }
  return { ok: true, submitted: true, sentence, view: result.view, chat: result };
}

// 接话失败后的重试入口：清单值已保留，只重试发送（不重复写清单纠正）
export function offerChatRetry(host, { sentence, send }) {
  const box = node('div', 'g4-card');
  const note = node('p', 'g4-warn', '刚才没能把这次选择接上话，你的选择已经记在清单里了。');
  const actions = node('div', 'g4-actions');
  const retry = button('重试发送', async () => {
    if (retry.disabled) return;
    retry.disabled = true;
    note.textContent = '正在重试……';
    try {
      const result = await send(sentence);
      if (result?.ok) {
        box.replaceChildren(node('p', 'g4-note', '已接上话。'));
        return;
      }
    } catch { /* 请求异常也必须恢复重试按钮 */ }
    retry.disabled = false;
    note.textContent = '未能接上对话，清单选择仍保留，可以重试。';
  }, 'primary small');
  actions.append(retry);
  box.append(note, actions);
  host.append(box);
  return box;
}

function motivationCard({ confirm, skip }) {
  const box = node('fieldset', 'g4-card');
  const legend = node('legend', '', '这次更想怎么度过？');
  const choices = node('div', 'g4-options');
  const more = button('更多动机', () => {
    more.remove();
    for (const label of choices.children) label.hidden = false;
    choices.children[2].firstChild.focus();
  });
  const note = node('p', 'g4-note');
  note.setAttribute('role', 'status');
  const save = button('确认选择', async () => {
    if (!choice || box.disabled) return;
    box.disabled = true;
    note.textContent = '正在更新清单…';
    let error;
    try {
      error = await confirm(choice);
    } catch {
      error = '未能保存，请重试';
    }
    if (error) {
      note.textContent = error;
      box.disabled = false;
    } else {
      box.replaceChildren(node('p', '', '已选择 · ' + choice));
    }
  }, 'primary small');
  save.disabled = true;
  let choice;
  // 独立 form 限制同名 radio 的作用域。
  const form = node('form');
  form.onsubmit = e => e.preventDefault();
  motivations.forEach(([value, title], i) => {
    const label = node('label');
    const input = node('input');
    input.type = 'radio';
    input.name = 'primary';
    input.onchange = () => { choice = value; save.disabled = false; };
    label.append(input, title);
    label.hidden = i >= 2;
    choices.append(label);
  });
  choices.append(more);
  const actions = node('div', 'g4-actions');
  actions.append(save, button('跳过', skip));
  box.append(legend, choices, note, actions);
  form.append(box);
  return form;
}

function evidenceCard({ group, label, sources, open }) {
  const box = node('section', 'g4-card');
  const warn = ['conflicting', 'divergent_opinion'].includes(group.status);
  box.append(node('h3', '', group.name + ' · ' + (text(group.dimension_label) || group.dimension)),
    node('p', warn ? 'g4-warn' : 'g4-note', label + ' · ' + group.citations.length + ' 条记录'));
  for (const c of sources.slice(0, 2)) {
    const basis = { published: '发布', collected: '采集', effective: '生效' };
    const when = text(c.evidence_time);
    box.append(node('p', 'g4-note', [
      c.is_demo ? '演示' : '', text(c.source_name) || '来源待核对',
      when ? (Object.hasOwn(basis, c.time_basis) ? basis[c.time_basis] : '时间') + ' ' + when : '',
    ].filter(Boolean).join(' · ')));
  }
  box.append(button('核对出处', open));
  return box;
}

function tripCard({ plan, select, open }) {
  const box = node('section', 'g4-card g4-summary');
  const { stops, city, hours, distance } = plan;
  box.append(node('h3', '', (city || '今日') + ' · ' + stops.length + ' 站'));
  const meta = [hours && '可用 ' + hours + ' 小时', distance != null && '约 ' + distance + ' 公里（估算）'];
  if (meta.some(Boolean)) box.append(node('p', 'g4-note', meta.filter(Boolean).join(' · ')));
  stops.slice(0, 3).forEach(s => {
    const link = button('', () => select(plan.revision, s.id, 'summary'), 'g4-jump');
    link.append(node('span', 'g4-number', s.number), node('span', '', s.name));
    if (s.arrive) link.append(node('time', '', s.arrive));
    link.dataset.stop = s.id;
    box.append(link);
  });
  if (stops.length > 3) box.append(node('p', 'g4-note', '另 ' + (stops.length - 3) + ' 站'));
  box.append(button('查看行程', open, 'primary small'));
  return box;
}

const renderers = new Map([
  ['motivation', motivationCard], ['trip', tripCard], ['place_evidence', evidenceCard],
]);

function exact(obj, keys) {
  return obj && typeof obj === 'object' && !Array.isArray(obj) &&
    Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj, k));
}

export function resolveCards(spec, refs) {
  if (!exact(spec, ['v', 'cards']) || spec.v !== 1 || !Array.isArray(spec.cards) ||
      spec.cards.length > 3 || new TextEncoder().encode(JSON.stringify(spec)).length > 4096) return [];
  const seen = new Set();
  return spec.cards.map(card => {
    if (!exact(card, ['type', 'ref', 'revision'])) return null;
    const { type, ref, revision } = card;
    if (!renderers.has(type) || seen.has(type) || typeof ref !== 'string' ||
        !/^[a-zA-Z0-9]{1,32}$/.test(ref) || !Number.isSafeInteger(revision) || revision < 1) return null;
    const item = refs.get(ref);
    if (!item || item.type !== type || item.revision !== revision) return null;
    seen.add(type);
    return item;
  });
}

// 仅页面适配器创建本地引用表，引用不进入持久化历史。
export function renderCard(host, type, revision, data) {
  const ref = 'r' + revision;
  const item = { type, revision, data };
  const spec = { v: 1, cards: [{ type, revision, ref }] };
  try {
    const [entry] = resolveCards(spec, new Map([[ref, item]]));
    if (entry) {
      host.replaceChildren(renderers.get(entry.type)(entry.data));
      return;
    }
  } catch { /* 单卡失败仍可读原始回复与文字时间线 */ }
  host.replaceChildren(node('p', 'g4-note', '暂时无法展示，仍可查看文字说明'));
}

export function proposalAction(proposal, stops) {
  const { action, target } = proposal || {};
  if (['add', 'regenerate', 'reorder'].includes(action)) return { action };
  if (['remove', 'replace'].includes(action) && text(target) &&
      stops.filter(s => s.name === target).length === 1) return { action, target };
  return null;
}
