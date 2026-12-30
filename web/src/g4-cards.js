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

// 统一呈现转义层：innerHTML 场景只用 escapeHtml，textContent 场景只用原始文本；
// 若上游传入已预转义的呈现字符串，先在 textContent 场景用 unescapeHtml 还原，避免二次转义。
export function escapeHtml(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function unescapeHtml(value) {
  return String(value == null ? '' : value)
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, '&');
}

// textContent 安全文本：兼容预转义呈现字符串，不做 HTML 解析。
export function displayText(value) {
  return unescapeHtml(value == null ? '' : String(value)).trim();
}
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

// ── 014 US1（T007）：常驻生成/重新生成入口与假设说明 ──

// 同级强意图取时间更近者：同一 (kind, target) 只保留 at 最新的一条。
// data-model「行程表呈现对象.user_overrides」：同级取时间更近者，旧指令不覆盖新指令。
function latestOverrides(overrides) {
  const latest = new Map();
  for (const item of Array.isArray(overrides) ? overrides : []) {
    if (!item || typeof item !== 'object') continue;
    const kind = text(item.kind);
    const target = text(item.target);
    const at = Date.parse(item.at);
    if (!kind || !target || Number.isNaN(at)) continue;
    const key = kind + '\u0000' + target;
    const prev = latest.get(key);
    if (!prev || at >= Date.parse(prev.at)) latest.set(key, item);
  }
  return [...latest.values()];
}

// 常驻入口呈现：无行程「生成行程」/ 已有行程「重新生成行程」。
// 重新生成按最新手动强意图执行，不要求逐项确认覆盖旧顺序。
export function generateEntryPresentation({ hasItinerary, itinerary } = {}) {
  if (!hasItinerary) {
    return {
      label: '生成行程',
      action: 'generate',
      use_latest_overrides: false,
      requires_itemized_confirmation: false,
      overrides: [],
    };
  }
  return {
    label: '重新生成行程',
    action: 'regenerate',
    use_latest_overrides: true,
    requires_itemized_confirmation: false,
    overrides: latestOverrides(itinerary && itinerary.user_overrides),
  };
}

function appendChild(parent, ...children) {
  if (typeof parent.append === 'function') parent.append(...children);
  else if (typeof parent.appendChild === 'function') children.forEach(c => parent.appendChild(c));
}

// 渲染常驻入口按钮；点击触发 onTrigger(action, entry)，无回调时禁用避免无效果控件。
export function renderGenerateEntry(host, { hasItinerary, itinerary, onTrigger } = {}) {
  const entry = generateEntryPresentation({ hasItinerary, itinerary });
  const btn = button(entry.label, () => {
    if (typeof onTrigger === 'function') onTrigger(entry.action, entry);
  }, 'primary small');
  btn.dataset.action = entry.action;
  btn.setAttribute('aria-label', entry.label);
  if (typeof onTrigger !== 'function') btn.disabled = true;
  if (host) {
    if (typeof host.replaceChildren === 'function') host.replaceChildren(btn);
    else appendChild(host, btn);
  }
  return btn;
}

// 假设说明呈现：明确标注为「假设」，不伪装成已确认事实；所有文本经 textContent 转义防注入。
// 仅 editable===true 的条目提供「修改假设」入口；onEdit(index, item) 由页面落地。
export function renderAssumptions(host, assumptions, { onEdit } = {}) {
  const box = node('section', 'g4-card g4-assumptions');
  box.setAttribute('aria-label', '假设说明');
  appendChild(box, node('h3', '', '假设说明'));
  const list = Array.isArray(assumptions) ? assumptions : [];
  if (!list.length) {
    appendChild(box, node('p', 'g4-note', '暂无假设说明'));
  } else {
    appendChild(box, node('p', 'g4-note', '以下条目均为信息不全时的假设，可修改后再确认'));
    const ul = node('ul', 'g4-assumption-list');
    list.forEach((item, index) => {
      const value = displayText(item && item.text);
      if (!value) return;
      const li = node('li', 'g4-assumption');
      li.dataset.status = 'assumption';
      appendChild(li,
        node('span', 'g4-assumption-tag', '假设'),
        node('span', 'g4-assumption-text', value));
      if (item && item.editable === true) {
        appendChild(li, node('span', 'g4-note', '· 可修改'));
        if (typeof onEdit === 'function') {
          appendChild(li, button('修改假设', () => onEdit(index, item)));
        }
      }
      appendChild(ul, li);
    });
    appendChild(box, ul);
  }
  if (host) {
    if (typeof host.replaceChildren === 'function') host.replaceChildren(box);
    else appendChild(host, box);
  }
  return box;
}

// 假设的本地编辑表单：输入框只写 value（不经 innerHTML），保存/取消由页面注入。
export function renderAssumptionEditor(host, item, { onSave, onCancel } = {}) {
  const box = node('div', 'g4-assumption-editor');
  const label = node('label', 'g4-note', '修改这条假设');
  const input = node('input', 'g4-assumption-input');
  input.type = 'text';
  input.value = displayText(item && item.text);
  const note = node('p', 'g4-note');
  note.setAttribute('role', 'status');
  const actions = node('div', 'g4-actions');
  const cancel = button('取消', () => {
    if (typeof onCancel === 'function') onCancel();
  });
  const save = button('保存', async () => {
    const next = String(input.value || '').trim();
    if (!next) {
      note.textContent = '假设内容不能为空';
      return;
    }
    if (typeof onSave === 'function') await onSave(next);
  }, 'primary small');
  actions.append(save, cancel);
  box.append(label, input, note, actions);
  if (host) {
    if (typeof host.replaceChildren === 'function') host.replaceChildren(box);
    else appendChild(host, box);
  }
  input.focus?.();
  return box;
}

// ── 014 US2（T015）雨天备选预览与采纳；预报不可用手动晴雨 ──

export const MANUAL_WEATHER_CONDITIONS = ['sunny', 'rainy'];

export function normalizeWeatherBackup(backup) {
  const b = backup && typeof backup === 'object' ? backup : {};
  const previewStops = Array.isArray(b.preview_stops) ? b.preview_stops
    : (Array.isArray(b.stops) ? b.stops : (Array.isArray(b.previewStops) ? b.previewStops : []));
  const originalStops = Array.isArray(b.original_stops) ? b.original_stops
    : (Array.isArray(b.originalStops) ? b.originalStops : (Array.isArray(b.original_stops) ? b.original_stops : []));
  const adopted = b.adopted === true;
  const condition = (b.condition === null || b.condition === undefined) ? null : String(b.condition).trim().toLowerCase() || null;
  const summary = (b.summary !== undefined && b.summary !== null) ? String(b.summary) : (b.reason ? String(b.reason) : '');
  const substitutes = Array.isArray(b.substitutes_used) ? b.substitutes_used
    : (Array.isArray(b.substitutes) ? b.substitutes : []);
  const changed = typeof b.changed === 'boolean' ? b.changed : (previewStops.length > 0 && JSON.stringify(previewStops) !== JSON.stringify(originalStops));
  const decidedAt = b.decided_at || b.adopted_at || b.adoptedAt || null;
  return {
    adopted,
    condition,
    summary,
    reason: b.reason ? String(b.reason) : '',
    previewStops: previewStops.map((s) => (s && typeof s === 'object' ? { ...s } : s)),
    originalStops: originalStops.map((s) => (s && typeof s === 'object' ? { ...s } : s)),
    substitutes,
    changed,
    decidedAt,
    adoptedAt: decidedAt,
    isManual: b.is_manual === true || b.isManual === true,
  };
}

export function normalizeWeatherContext(input) {
  const src = input && typeof input === 'object' ? input : {};
  const backupRaw = (src.weather_backup && typeof src.weather_backup === 'object') ? src.weather_backup
    : ((src.backup && typeof src.backup === 'object') ? src.backup : src);
  const backup = normalizeWeatherBackup(backupRaw && (backupRaw.preview_stops || backupRaw.stops || backupRaw.adopted !== undefined) ? backupRaw : (src.weather_backup || src.backup || null));
  const available = src.available === true;
  const degraded = !available;
  const notice = (src.manual_preview && src.manual_preview.notice)
    ? String(src.manual_preview.notice)
    : (src.reason ? String(src.reason) : '未获取实时天气预报，请手动选择晴/雨以预览行程；不提供未经验证的天气数据。');
  const manualOptions = (src.manual_preview && Array.isArray(src.manual_preview.options))
    ? src.manual_preview.options : [
        { condition: 'sunny', label: '按晴天预览', rainy: false, weather_source: 'manual_input' },
        { condition: 'rainy', label: '按雨天预览', rainy: true, weather_source: 'manual_input' },
      ];
  const isManual = src.is_manual === true || (src.manual_condition != null);
  const condition = (src.condition === null || src.condition === undefined) ? null : String(src.condition).trim().toLowerCase() || null;
  const isRainy = (typeof src.is_rainy === 'boolean') ? src.is_rainy : (condition === 'rainy');
  const label = src.label ? String(src.label) : (condition ? ('用户手动选择：' + (condition === 'rainy' ? '雨天' : '晴天') + '（非实时预报）') : '');
  return {
    available,
    degraded,
    status: src.status || (available ? 'ok' : 'unavailable'),
    reason: src.reason ? String(src.reason) : '',
    notice,
    isManual,
    condition,
    isRainy,
    label,
    manualOptions,
    backup: (backup && (backup.previewStops.length || backup.adopted || backup.condition)) ? backup : normalizeWeatherBackup(src.weather_backup || src.backup || {}),
    raw: src,
  };
}

export function buildManualWeatherQuery(condition) {
  const c = String(condition || '').trim().toLowerCase();
  if (!MANUAL_WEATHER_CONDITIONS.includes(c)) {
    throw new Error('手动晴雨预览仅支持 sunny/rainy: ' + condition);
  }
  return { manual_condition: c };
}

export function manualWeatherView(condition) {
  const c = String(condition || '').trim().toLowerCase();
  if (!MANUAL_WEATHER_CONDITIONS.includes(c)) {
    throw new Error('手动晴雨预览仅支持 sunny/rainy: ' + condition);
  }
  const rainy = c === 'rainy';
  return {
    is_manual: true,
    condition: c,
    is_rainy: rainy,
    label: '用户手动选择：' + (rainy ? '雨天' : '晴天') + '（非实时预报）',
    notice: '手动晴雨预览，不代表实时天气；不提供未经验证的温度或降水概率。',
    high: null,
    low: null,
    precipitation_probability: null,
    weather_code: null,
  };
}

export function buildAdoptBackupPayload(input) {
  const i = input && typeof input === 'object' ? input : {};
  return {
    itinerary: i.itinerary || {},
    backup: i.backup || {},
    weather_backup_adopted: i.adopted === true,
  };
}

export function applyWeatherBackupAdoption(itinerary, backup, adopted, at) {
  const result = JSON.parse(JSON.stringify(itinerary || {}));
  const b = backup && typeof backup === 'object' ? backup : {};
  const norm = normalizeWeatherBackup(b);
  let adoptedFlag = adopted === true;
  if (adopted === undefined || adopted === null) adoptedFlag = norm.adopted === true;
  const requireAdopt = true;
  const effective = adoptedFlag && (norm.previewStops.length > 0);
  let changed = false;
  if (effective) {
    result.stops = JSON.parse(JSON.stringify(norm.previewStops));
    changed = true;
  }
  const record = {
    adopted: effective,
    condition: norm.condition,
    changed,
    preview_stops: JSON.parse(JSON.stringify(norm.previewStops)),
    original_stops: JSON.parse(JSON.stringify(norm.originalStops.length ? norm.originalStops : (itinerary && itinerary.stops) || [])),
    substitutes_used: JSON.parse(JSON.stringify(norm.substitutes)),
    not_adopted_note: effective ? null : '未采纳雨天备选，主行程不变',
    decided_at: at || new Date().toISOString(),
    adopted_at: effective ? (at || new Date().toISOString()) : null,
  };
  result.weather_backup = record;
  return { itinerary: result, adopted: effective, changed, record };
}

export function renderWeatherBackupCard(host, weather, options) {
  const opts = options && typeof options === 'object' ? options : {};
  const w = normalizeWeatherContext(weather && (weather.weather_backup || weather.backup || weather.available !== undefined) ? weather : { weather_backup: weather });
  const itinerary = opts.itinerary;
  if (!host) return null;
  // clear
  if (typeof host.replaceChildren === 'function') host.replaceChildren();
  else { host.children.length = 0; try { host.textContent = ''; } catch (_) {} }

  const box = node('section', 'g4-card g4-weather-backup');
  box.setAttribute('aria-label', '天气与雨天备选');
  appendChild(box, node('h3', '', '天气与雨天备选'));

  const statusText = w.available
    ? (w.label || '天气预报可用')
    : (w.notice || '未获取实时天气预报');
  appendChild(box, node('p', w.available ? 'g4-note' : 'g4-warn', statusText));

  if (w.degraded) {
    appendChild(box, node('p', 'g4-note', '预报不可用时可手动选择晴/雨预览，不编造天气或温度。'));
    const manual = node('div', 'g4-weather-manual');
    for (const opt of w.manualOptions) {
      const cond = opt.condition || (opt.rainy ? 'rainy' : 'sunny');
      const label = opt.label || (cond === 'rainy' ? '按雨天预览' : '按晴天预览');
      const btn = button(label, () => {
        if (typeof opts.onManualCondition === 'function') opts.onManualCondition(cond);
      }, 'ghost small');
      btn.dataset.condition = cond;
      if (typeof opts.onManualCondition !== 'function') btn.disabled = true;
      manual.appendChild(btn);
    }
    box.appendChild(manual);
  }

  const backup = w.backup;
  if (backup && Array.isArray(backup.previewStops) && backup.previewStops.length) {
    appendChild(box, node('p', 'g4-note', backup.summary || (backup.adopted ? '已采纳雨天备选' : '雨天备选预览（采纳前主行程不变）')));
    const list = node('ul', 'g4-weather-preview');
    backup.previewStops.forEach((s) => {
      const name = (s && s.name) ? String(s.name) : '';
      const indoor = (s && s.indoor_outdoor) ? String(s.indoor_outdoor) : '';
      const sub = (s && s.substitute_found === false) ? '（同城市未登记室内备选，未自动替换）' : '';
      const li = node('li', 'g4-weather-preview-item', name + (indoor ? ' · ' + indoor : '') + sub);
      li.dataset.stop = name;
      list.appendChild(li);
    });
    box.appendChild(list);
    if (Array.isArray(backup.substitutes) && backup.substitutes.length) {
      const subs = backup.substitutes.map((x) => (x.from + ' → ' + x.to)).join('，');
      appendChild(box, node('p', 'g4-note', '替代：' + subs));
    }

    const actions = node('div', 'g4-actions');
    if (!backup.adopted) {
      const adopt = button('采纳备选', () => {
        if (typeof opts.onAdopt === 'function') {
          opts.onAdopt(true, { backup, payload: buildAdoptBackupPayload({ itinerary, backup, adopted: true }) });
        }
      }, 'primary small');
      const reject = button('暂不采纳', () => {
        if (typeof opts.onAdopt === 'function') {
          opts.onAdopt(false, { backup, payload: buildAdoptBackupPayload({ itinerary, backup, adopted: false }) });
        }
      }, 'ghost small');
      if (typeof opts.onAdopt !== 'function') { adopt.disabled = true; reject.disabled = true; }
      actions.appendChild(adopt);
      actions.appendChild(reject);
    } else {
      appendChild(actions, node('p', 'g4-note', '已采纳：主行程已替换为备选' + (backup.decidedAt ? '（' + String(backup.decidedAt) + '）' : '')));
    }
    box.appendChild(actions);
  } else if (!w.degraded) {
    appendChild(box, node('p', 'g4-note', '暂无雨天备选'));
  }

  if (host) {
    if (typeof host.appendChild === 'function') host.appendChild(box);
    else host.children.push(box);
  }
  return box;
}

// ── 014 US3（P11-B）：机构首次知情授权弹层 ──
// data-model「机构授权呈现对象」六字段 + contracts §5：
// 一次呈现机构名/部署方/域名级位置/信任询问/隐私说明（协议折叠或外链），
// personal_data_opt_in 默认不勾；拒绝即强意图，继续本地对话、不重复弹窗；
// consent_expires_at 过期或接收方/用途/字段范围/版本变更重问。

export const PERSONAL_DATA_WHITELIST_014 = Object.freeze([
  'destination', 'travel_dates', 'party_size', 'interests', 'budget_level',
]);

const CONSENT_DOMAIN_RE = /^[a-z0-9-]+(\.[a-z0-9-]+)+$/i;

function safeConsentLink(value) {
  const s = String(value == null ? '' : value).trim();
  if (!s) return '';
  // 仅同源相对路径或合法 http(s) 外链，拒绝 javascript:/data: 等协议
  if (/^\/(?!\/)/.test(s)) return s;
  try {
    const u = new URL(s);
    return (u.protocol === 'https:' || u.protocol === 'http:') ? u.href : '';
  } catch { return ''; }
}

export function normalizeAgencyConsentDisclosure(raw) {
  const src = raw && typeof raw === 'object' ? raw : {};
  const pd = src.protocol_disclosure && typeof src.protocol_disclosure === 'object' ? src.protocol_disclosure : {};
  const domain = displayText(src.domain);
  const name = displayText(src.agency_name) || '未命名机构';
  const listed = Array.isArray(src.personal_data_whitelist) && src.personal_data_whitelist.length
    ? src.personal_data_whitelist.filter(f => PERSONAL_DATA_WHITELIST_014.includes(f))
    : [...PERSONAL_DATA_WHITELIST_014];
  return {
    agency_name: name,
    deployer: displayText(src.deployer) || '机构/承建方自部署',
    domain: CONSENT_DOMAIN_RE.test(domain) ? domain.toLowerCase() : '',
    trust_question: displayText(src.trust_question)
      || `是否信任「${name}」（部署于 ${domain || '域名待核验'}）并允许将本轮问题转交该机构智能体？`,
    privacy_notice: displayText(src.privacy_notice)
      || '首次授权一次呈现；未勾选个性化数据时仅发送问题与地区必要上下文；勾选时仅发送白名单结构化字段，不发送整篇画像、原始聊天与编辑记录；拒绝即强意图，继续本地对话且不再弹窗。',
    // 默认不勾选，忽略上游任何真值
    personal_data_opt_in: false,
    personal_data_whitelist: listed,
    shared_fields: Array.isArray(src.shared_fields)
      ? src.shared_fields.filter(f => PERSONAL_DATA_WHITELIST_014.includes(f)) : [],
    protocol_disclosure: {
      collapsed: pd.collapsed !== false,
      external_link: safeConsentLink(pd.external_link || src.privacy_notice_url),
      summary: displayText(pd.summary) || '协议详情默认折叠或外链查看，不展开内部地址与凭据',
    },
    issued_at: displayText(src.issued_at),
    expires_at: displayText(src.expires_at) || displayText(src.consent_expires_at),
    purpose: displayText(src.purpose || src.data_usage || src.expected_use),
    service_version: displayText(src.service_version || src.consent_version || src.protocol_version),
    prompt_required: src.prompt_required !== false,
    already_prompted: src.already_prompted === true,
    local_only: src.local_only === true,
    is_simulated: src.is_simulated === true,
    simulation_label: displayText(src.simulation_label),
    raw: src,
  };
}

export function isAgencyConsentExpired(expiresAt, now) {
  if (!expiresAt) return true;
  const expiry = Date.parse(expiresAt);
  if (Number.isNaN(expiry)) return true;
  const current = typeof now === 'number' ? now
    : (now ? Date.parse(now) : Date.now());
  return !(expiry > (Number.isNaN(current) ? Date.now() : current));
}

// 接收方（机构名/部署方/域名）、用途、字段范围与服务版本共同构成授权指纹；
// 任一变化都必须重新征求知情同意。
export function agencyConsentFingerprint(disclosure) {
  const d = normalizeAgencyConsentDisclosure(disclosure);
  return JSON.stringify({
    agency_name: d.agency_name,
    deployer: d.deployer,
    domain: d.domain,
    purpose: d.purpose,
    service_version: d.service_version,
    fields: [...d.personal_data_whitelist].sort(),
    shared_fields: [...d.shared_fields].sort(),
  });
}

export function shouldPromptAgencyConsent(disclosure, prior, now) {
  const d = normalizeAgencyConsentDisclosure(disclosure);
  if (d.local_only) return false;
  if (prior && (prior.local_only === true || prior.trust_decision === 'rejected')) return false;
  const fp = agencyConsentFingerprint(d);
  if (prior && prior.trust_decision === 'accepted') {
    if (prior.fingerprint && prior.fingerprint !== fp) return true;
    if (isAgencyConsentExpired(d.expires_at || prior.expires_at || prior.consent_expires_at, now)) return true;
    if (isAgencyConsentExpired(prior.expires_at || prior.consent_expires_at || d.expires_at, now)) return true;
    return false;
  }
  if (d.already_prompted && !d.prompt_required) return false;
  return d.prompt_required;
}

export function buildAgencyConsentDecision(disclosure, {
  scope = 'once', personalDataOptIn = false, sharedFields = [],
} = {}) {
  const d = normalizeAgencyConsentDisclosure(disclosure);
  const rejected = scope === 'local_only';
  const optIn = !rejected && personalDataOptIn === true;
  const allowed = optIn
    ? (Array.isArray(sharedFields) && sharedFields.length ? sharedFields : d.personal_data_whitelist)
      .filter(f => PERSONAL_DATA_WHITELIST_014.includes(f))
    : [];
  return {
    trust_decision: rejected ? 'rejected' : 'accepted',
    personal_data_opt_in: optIn,
    shared_fields: [...new Set(allowed)],
    scope: rejected ? 'local_only' : (scope === 'session' ? 'session' : 'once'),
    consent_expires_at: rejected ? null : d.expires_at,
    fingerprint: agencyConsentFingerprint(d),
  };
}

// 所有动态文本一律经 textContent 设置（不拼 innerHTML），外链仅 http(s)/同源相对路径。
export function renderAgencyConsent(host, disclosure, options = {}) {
  const d = normalizeAgencyConsentDisclosure(disclosure);
  const box = node('section', 'g4-card g4-agency-consent');
  box.setAttribute('role', 'dialog');
  box.setAttribute('aria-label', '机构首次知情授权');
  box.dataset.consentFingerprint = agencyConsentFingerprint(d);

  appendChild(box, node('h3', '', '机构首次知情授权'));
  const info = node('dl', 'g4-agency-info');
  for (const [label, value] of [
    ['机构名', d.agency_name],
    ['部署方', d.deployer],
    ['部署位置', d.domain ? '域名：' + d.domain : '域名待核验'],
  ]) {
    const row = node('div', 'g4-agency-info-row');
    appendChild(row, node('dt', 'g4-note', label), node('dd', '', value));
    appendChild(info, row);
  }
  appendChild(box, info);
  appendChild(box, node('p', 'g4-agency-question', d.trust_question));
  appendChild(box, node('p', 'g4-note', '隐私说明：' + d.privacy_notice));

  // 协议详情默认折叠，同时可经安全外链查看；不展开内部完整地址或凭据
  const details = node('details', 'g4-agency-protocol');
  if (d.protocol_disclosure.collapsed === false) details.setAttribute('open', '');
  appendChild(details, node('summary', '', '查看协议详情'));
  appendChild(details, node('p', 'g4-note', d.protocol_disclosure.summary));
  if (d.protocol_disclosure.external_link) {
    const link = node('a', '', '查看协议与隐私说明（新窗口打开）');
    link.setAttribute('href', d.protocol_disclosure.external_link);
    link.setAttribute('target', '_blank');
    link.setAttribute('rel', 'noopener noreferrer');
    appendChild(details, link);
  }
  appendChild(box, details);

  const optInLabel = node('label', 'g4-agency-optin');
  const optIn = node('input');
  optIn.type = 'checkbox';
  optIn.checked = false;
  optIn.dataset.field = 'personal_data_opt_in';
  appendChild(optInLabel, optIn,
    node('span', 'g4-note', `附带白名单结构化个性化数据（${d.personal_data_whitelist.join('、')}；默认不勾，不发整篇画像、原始聊天与编辑记录）`));
  appendChild(box, optInLabel);

  const status = node('p', 'g4-note');
  status.setAttribute('role', 'status');
  const actions = node('div', 'g4-actions');
  let settled = false;
  const decide = (scope) => {
    if (settled) return;
    const decision = buildAgencyConsentDecision(d, {
      scope,
      personalDataOptIn: optIn.checked,
    });
    settled = true;
    for (const btn of actions.querySelectorAll('button')) btn.disabled = true;
    if (typeof options.onDecide === 'function') options.onDecide(decision, d);
  };
  for (const [scope, label] of [
    ['once', '仅这次'],
    ['session', '本次会话信任此机构'],
    ['local_only', '留在本地'],
  ]) {
    const btn = button(label, () => decide(scope), scope === 'local_only' ? 'ghost small' : 'primary small');
    btn.dataset.consent = scope;
    appendChild(actions, btn);
  }
  appendChild(box, status, actions);

  if (host) {
    if (typeof host.replaceChildren === 'function') host.replaceChildren(box);
    else { host.children.length = 0; try { host.textContent = ''; } catch (_) {} appendChild(host, box); }
  }
  return box;
}