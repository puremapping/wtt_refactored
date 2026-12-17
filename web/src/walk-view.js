import { walks, matchesWalk, planWalk } from './walks.js';
import beihai from './art/beihai.webp';
import teahouse from './art/teahouse.webp';
import hutong from './art/hutong.webp';

const covers = { beihai, teahouse, hutong };
const $ = s => document.querySelector(s);
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#${name}"/></svg>`;

export function renderWalks(query) {
  const results = walks.filter(w => matchesWalk(w, query));
  // 模板只引用仓库内的编辑内容，搜索词不进入 HTML。
  $('#walks').innerHTML = results.map(w => `
    <button class="walk-card" data-walk="${w.id}" aria-haspopup="dialog">
      <span class="picture">
        <img width="960" height="640" src="${covers[w.id]}" alt="">
        <span class="city">${icon('pin')}${w.city}</span>
      </span>
      <span class="walk-info">
        <strong>${w.title}</strong>
        <span class="meta">${icon('time')}2–3 小时 <i></i> ${w.mood}</span>
        <span class="go">${icon('arrow')}</span>
      </span>
    </button>`).join('') || '<p>没有匹配的精选路线，试试换个城市或心情。</p>';
}

const dialog = $('#walk');
let currentWalk;
let plan;

function setDuration(hours) {
  plan = planWalk(currentWalk, hours);
  for (const button of dialog.querySelectorAll('[data-hours]')) {
    button.setAttribute('aria-pressed', Number(button.dataset.hours) === hours);
  }
  $('#schedule').innerHTML = `
    <b>${icon('time')}${plan.range} · ${plan.stops.length} 站</b>
    <ol>${plan.stops.map(s => `
      <li><time>${s.at}</time><div><strong>${s.name}</strong><p>${s.note}</p></div></li>`
    ).join('')}</ol>`;
  $('#customize').href = '/chat?q=' + encodeURIComponent(plan.prompt);
  $('#copy-text').hidden = true;
  $('#copy').textContent = '复制行程';
}

$('#walks').addEventListener('click', e => {
  const button = e.target.closest('[data-walk]');
  if (!button) return;
  currentWalk = walks.find(w => w.id === button.dataset.walk);
  $('#walk-title').textContent = currentWalk.title;
  $('#walk-city').textContent = `${currentWalk.city} · ${currentWalk.mood} · 示例路线`;
  setDuration(3);
  dialog.showModal();
  $('.trip-body').scrollTop = 0;
});

for (const button of dialog.querySelectorAll('[data-hours]')) {
  button.onclick = () => setDuration(Number(button.dataset.hours));
}
$('.close-walk').onclick = () => dialog.close();
dialog.onclick = e => {
  if (e.target === dialog) dialog.close();
};

$('#copy').onclick = async () => {
  const selected = plan;
  try {
    await navigator.clipboard.writeText(selected.text);
    if (plan === selected) $('#copy').textContent = '已复制';
  } catch {
    if (plan !== selected || !dialog.open) return;
    const field = $('#copy-text');
    field.value = selected.text;
    field.hidden = false;
    field.select();
    $('#copy').textContent = '请手动复制';
  }
};
