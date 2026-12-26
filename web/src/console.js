/* 文旅局智能体开发页 */
const $ = (s) => document.querySelector(s);

// 页面为静态构建产物，用户信息改由前端拉取（原由服务端注入模板）
let me = window.__ME__ || {};
(async () => {
  try {
    const r = await fetch('/api/auth/me', { credentials: 'include' });
    if (r.ok) {
      const d = await r.json();
      me = d.user || d || {};
      const orgEl = $('#org-name');
      if (orgEl) orgEl.textContent = me.org_name || me.nickname || '';
      const nameLink = document.querySelector('.nav-item[href="/me"]');
      if (nameLink) nameLink.textContent = me.nickname || '我';
    }
  } catch (_) { /* 未登录：保持空白，后续 API 调用会 401 并触发跳转 */ }
})();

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

let editing = null;   // 正在编辑的智能体，null = 新建
let formRequest = null;
let listVersion = 0;

const KIND_LABEL = { builtin: '平台内自建', external: '外部智能体' };

/** 按类型切换表单可见字段 + 提示语 */
function applyKind(kind, isEdit) {
  const k = kind === 'external' ? 'external' : 'builtin';
  $('#fld-builtin').classList.toggle('hidden', k !== 'builtin');
  $('#fld-external').classList.toggle('hidden', k !== 'external');
  $('#kind-hint').textContent = k === 'external'
    ? '外部智能体：你的智能体在别处（Dify / Coze / 自建），我们只负责转发'
    : '平台内自建：零额外部署，填一段人设就能回答';
  // ⚠️ 类型定了不让改（后端 update_agent 也不接受 kind）——
  //    两条轨的准入条件不同，中途换轨会让原本合法的记录变成不合法
  $('#a-kind').disabled = !!isEdit;
  if (isEdit) {
    $('#kind-hint').textContent += '　（类型创建后不可修改）';
  }
}

function card(a) {
  const pub = a.status === 'published';
  const kind = a.kind === 'external' ? 'external' : 'builtin';
  const needsTest = kind === 'external' && !a.test_status?.ok;
  const body = kind === 'external'
    ? `<p class="ag-prompt">🔗 ${esc(a.endpoint || '未填写调用地址')}
         ${a.has_auth ? '　🔑 已设置鉴权' : '　（无鉴权）'}</p>
       <p class="ag-test">${esc(testOutcome(a.test_status))}
         ${!pub && needsTest ? ' · 请在编辑中测试通过后再发布' : ''}</p>`
    : (a.prompt
        ? `<p class="ag-prompt">${esc(a.prompt.slice(0, 90))}${a.prompt.length > 90 ? '…' : ''}</p>`
        : '');
  return `
    <div class="agent-card ${pub ? 'is-pub' : ''}" data-id="${a.id}">
      <div class="ag-head">
        <b class="ag-name">${esc(a.name)}</b>
        <span class="ag-status ${pub ? 'pub' : 'draft'}">
          ${pub ? '已发布' : '草稿'}
        </span>
      </div>
      <div class="ag-region">
        📍 ${esc(a.region || '未设置覆盖地区')}
        <span class="ag-kind kind-${kind}">${KIND_LABEL[kind]}</span>
      </div>
      ${a.description ? `<p class="ag-desc">${esc(a.description)}</p>` : ''}
      ${body}
      <div class="ag-foot">
        <button class="ag-btn" data-act="edit">编辑</button>
        ${pub ? '' : `<button class="ag-btn primary-mini" data-act="publish" ${needsTest ? 'disabled' : ''}>发布</button>`}
        <button class="ag-btn danger" data-act="del">删除</button>
      </div>
    </div>`;
}

async function loadList() {
  const version = ++listVersion;
  const box = $('#agent-list');
  box.innerHTML = '<div class="empty-state">载入中…</div>';
  try {
    const d = await api('/api/agents');
    if (version !== listVersion) return;
    if (!d.items.length) {
      box.innerHTML = `<div class="empty-state">
        还没有智能体。<br>
        点右上角「新建」，先填上<b>覆盖地区</b>和<b>人设话术</b>。
      </div>`;
      return;
    }
    box.innerHTML = d.items.map(card).join('');
    // ⚠️ 存成 id→item 映射，供 bind() 里「编辑」取原始数据用
    window.__AGENTS__ = {};
    d.items.forEach(a => { window.__AGENTS__[a.id] = a; });
    bind();
  } catch (e) {
    if (version !== listVersion) return;
    box.innerHTML = `<div class="empty-state">载入失败：${esc(e.message)}</div>`;
  }
}

function bind() {
  document.querySelectorAll('.ag-btn').forEach((btn) => {
    btn.onclick = async (ev) => {
      ev.stopPropagation();
      const el = btn.closest('.agent-card');
      const id = el.dataset.id;
      const act = btn.dataset.act;
      const item = (window.__AGENTS__ || {})[id];

      if (act === 'edit') openForm(item);
      if (act === 'del') {
        if (!confirm('删除这个智能体？')) return;
        try {
          await api(`/api/agents/${id}`, { method: 'DELETE' });
          loadList();
        } catch (e) { alert(e.message); }
      }
      if (act === 'publish') {
        btn.disabled = true;
        try {
          await api(`/api/agents/${id}/publish`, { method: 'POST' });
          loadList();
        } catch (e) {
          alert(e.message);
          loadList();
        }
      }
    };
  });
}

// 测试与保存共用这组字段。省略 auth 复用原值，空串清除，非空字符串替换。
function externalConfig() {
  const config = {
    endpoint: $('#a-endpoint').value.trim(),
    protocol: $('#a-protocol').value,
    region: $('#a-region').value.trim(),
  };
  const auth = $('#a-auth').value.trim();
  if ($('#a-auth-clear').checked) config.auth = '';
  else if (auth) config.auth = auth;
  return config;
}

function matchesSaved(config) {
  return editing && config.auth === undefined &&
    config.endpoint === (editing.endpoint || '') &&
    config.protocol === (editing.protocol || 'generic') &&
    config.region === (editing.region || '');
}

function testOutcome(result) {
  if (!result) return '当前配置待测试';
  return result.ok ? '接入测试通过' : `测试失败 · ${result.error || '请检查外站响应'}`;
}

function showTest(result, message = '') {
  $('#test-result').dataset.state = result ? (result.ok ? 'pass' : 'fail') : 'idle';
  $('#test-outcome').textContent = message || testOutcome(result);
  $('#test-meta').textContent = result?.tested_at
    ? `耗时 ${result.elapsed_ms} ms · 测试时间 ${new Date(result.tested_at).toLocaleString('zh-CN')}`
    : '';
  $('#generic-hint').classList.toggle('hidden', $('#a-protocol').value !== 'generic');
  $('#coze-warning').classList.toggle('hidden', $('#a-protocol').value !== 'coze');
  $('#publish-hint').textContent = editing?.status === 'published'
    ? '已发布。修改地址、协议、鉴权或覆盖地区后须先测试通过才能保存。仅修改名称或介绍可直接保存。'
    : '可先保存草稿。发布前须填写覆盖地区，并确保当前配置最近一次测试通过。';
}

function configChanged() {
  if ($('#a-kind').value !== 'external') return;
  $('#a-auth').disabled = $('#a-auth-clear').checked;
  $('#form-error').textContent = '';
  if (formRequest?.testing) {
    formRequest.stale = true;
    showTest(null, '正在测试旧配置，结束后请重新测试。');
  } else {
    showTest(matchesSaved(externalConfig()) ? editing.test_status : null);
  }
}

// 只允许当前弹窗的请求更新界面，关闭后到达的响应仍可刷新列表。
function setFormRequest(request) {
  formRequest = request;
  $('#agent-test').disabled = $('#form-save').disabled = !!request;
  $('#agent-test').textContent = request?.testing ? '测试中…' : '测试连接';
  $('#a-kind').disabled = !!editing || !!request;
}

$('#agent-test').onclick = async () => {
  if (formRequest || $('#a-kind').value !== 'external') return;
  const config = externalConfig();
  const question = $('#test-question').value.trim();
  const err = $('#form-error');
  err.textContent = '';
  if (!config.endpoint) { err.textContent = '请填写调用地址'; return; }
  if (!question || [...question].length > 2000) {
    err.textContent = '请输入 1 至 2000 字的测试问题';
    $('#test-question').focus();
    return;
  }
  const request = { testing: true, stale: false };
  const saved = matchesSaved(config);
  setFormRequest(request);
  showTest(null, '正在等待外站响应，最多约 20 秒…');
  try {
    const result = await api('/api/agents/test', {
      method: 'POST',
      body: JSON.stringify({ agent_id: editing?.id, ...config, question }),
    });
    loadList();
    if (formRequest !== request) return;
    if (saved) editing.test_status = result;
    showTest(request.stale ? null : result);
  } catch (e) {
    if (formRequest === request) showTest(null, request.stale ? '' : `未完成测试 · ${e.message}`);
  } finally {
    if (formRequest === request) {
      setFormRequest(null);
      if (!request.stale) $('#test-result').scrollIntoView({ block: 'nearest' });
    }
  }
};

function openForm(item) {
  editing = item || null;
  setFormRequest(null);
  $('#form-title').textContent = item ? '编辑智能体' : '新建智能体';
  $('#a-name').value = item?.name || '';
  $('#a-region').value = item?.region || '';
  $('#a-desc').value = item?.description || '';
  $('#a-prompt').value = item?.prompt || '';
  $('#a-endpoint').value = item?.endpoint || '';
  $('#a-protocol').value = item?.protocol || 'generic';
  $('#test-question').value = '请推荐一处当地景点，并简要说明理由。';
  // 后端不回传 auth 明文。编辑时留空 = 不改；填了才覆盖；勾「清除」才清空
  $('#a-auth').value = '';
  $('#a-auth').disabled = false;
  $('#a-auth-clear').checked = false;
  $('#auth-hint').textContent = item?.has_auth
    ? '留空会将已保存的鉴权发送到当前调用地址。更换地址时请确认接收方可信。'
    : '留空不发送鉴权。保存后不再显示凭证。';
  $('#a-auth').placeholder = item?.has_auth ? '已设置（留空则不修改）' : 'Bearer sk-xxxxx';
  // 只有「原本就有鉴权」时才给清除入口
  $('#auth-clear-row').classList.toggle('hidden', !item?.has_auth);

  const kind = item?.kind === 'external' ? 'external' : 'builtin';
  $('#a-kind').value = kind;
  applyKind(kind, !!item);
  showTest(item?.test_status);

  $('#form-error').textContent = '';
  $('#agent-modal').classList.remove('hidden');
  $('#a-name').focus();
}

function closeForm() {
  setFormRequest(null);
  $('#agent-modal').classList.add('hidden');
  $('#a-auth').value = $('#test-question').value = '';
}

$('#a-kind').onchange = () => {
  applyKind($('#a-kind').value, false);
  configChanged();
};
for (const field of ['#a-endpoint', '#a-auth', '#a-region']) $(field).oninput = configChanged;
$('#a-auth-clear').onchange = $('#a-protocol').onchange = configChanged;

$('#btn-new').onclick = () => openForm(null);
$('#agent-close').onclick = closeForm;
$('#agent-modal').onclick = (e) => {
  if (e.target.id === 'agent-modal') closeForm();
};

$('#form-save').onclick = async () => {
  if (formRequest) return;
  const kind = $('#a-kind').value === 'external' ? 'external' : 'builtin';
  const payload = {
    name: $('#a-name').value.trim(),
    region: $('#a-region').value.trim(),
    description: $('#a-desc').value.trim(),
  };
  const err = $('#form-error');

  if (kind === 'external') {
    Object.assign(payload, externalConfig());
    if (!payload.endpoint) { err.textContent = '外部智能体必须填写调用地址'; return; }
  } else {
    payload.prompt = $('#a-prompt').value.trim();
    if (!payload.prompt) { err.textContent = '人设与话术不能为空'; return; }
  }

  if (!payload.name) { err.textContent = '名称不能为空'; return; }

  const request = { testing: false };
  setFormRequest(request);
  try {
    const result = await api(editing ? `/api/agents/${editing.id}` : '/api/agents', {
      method: 'POST', body: JSON.stringify(editing ? payload : { ...payload, kind }),
    });
    if (!result.ok) throw new Error('保存失败，请刷新后重试');
    if (formRequest === request) closeForm();
    loadList();
  } catch (e) {
    if (formRequest === request) err.textContent = e.message;
  } finally {
    if (formRequest === request) setFormRequest(null);
  }
};

// 启动
loadList();
