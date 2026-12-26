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
