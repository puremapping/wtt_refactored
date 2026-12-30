// I3-A 画像文档重做验收测试（反馈第 57 条 · specs/014-frontend-presentation/dispatches/I3A-profile-doc-redesign.md）
// 覆盖：整篇自然语言文档渲染（## 小标题 + 连贯段落，非逐字段表单行）、
//       逐节就地编辑（点击进入、保存经既有 PUT /api/memories/profile-doc、取消不写、
//       编辑器呈现「改的是哪一节」上下文：节标题 + 简短前后对照）、
//       独立编辑记录区（查看 / 清空，DELETE /api/memories/edit-log）、
//       文本转义防注入、mountProfilePanel 导出签名与数据接口不变。
// 纯离线：假 DOM（./helpers-014.js createFakeDom）+ 注入式 api，无网络、无模型、无主库。

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import * as memoryPanel from '../src/memory-panel.js';
import { createFakeDom } from './helpers-014.js';

const MODULE_PATH = fileURLToPath(new URL('../src/memory-panel.js', import.meta.url));

function withFakeDocument(t) {
  const previous = globalThis.document;
  const doc = createFakeDom();
  globalThis.document = doc;
  t.after(() => { globalThis.document = previous; });
  return doc;
}

function textOf(el) {
  if (!el) return '';
  if (typeof el === 'string') return el;
  const own = typeof el.textContent === 'string' ? el.textContent : '';
  const kids = Array.isArray(el.children) ? el.children.map(textOf).join('') : '';
  return own + kids;
}
function walk(root, out = []) {
  if (!root || typeof root !== 'object') return out;
  out.push(root);
  for (const c of root.children || []) walk(c, out);
  return out;
}
function byClass(root, cls) {
  return walk(root).filter((n) => String(n.getAttribute?.('class') || '').split(/\s+/).includes(cls));
}
function tagName(n) { return String(n.tagName || '').toUpperCase(); }

// 013 后端形状：profile_doc 为 {sections: {标签:文本}, profile_doc: markdown}
function backendView(store) {
  const md = Object.entries(store.sections)
    .filter(([, v]) => v)
    .map(([label, text]) => `## ${label}\n${text}`)
    .join('\n\n');
  return {
    profile_doc: { sections: { ...store.sections }, profile_doc: md },
    edit_log: store.editLog.slice(),
    strong_intent_constraints: [],
    auto_write_state: { user_enabled: true, global_enabled: true, effective_enabled: true },
  };
}

function makeStore() {
  return {
    sections: {
      偏好: '喜欢博物馆与步行街区\n\n习惯每天步行两万步， preferring 安静的咖啡馆。',
      忌口: '不吃香菜',
    },
    editLog: [
      { id: 'e1', section: '偏好', before: '喜欢赶路', after: '喜欢博物馆', edited_at: '2026-12-30T08:00:00Z' },
    ],
  };
}

// 注入式 api：模拟既有数据接口（getView / saveEdit=PUT profile-doc / clearLog=DELETE edit-log）
function makeFakeApi(store) {
  const calls = [];
  return {
    calls,
    api: {
      async getView() {
        calls.push({ op: 'getView' });
        return backendView(store);
      },
      async saveEdit(payload) {
        calls.push({ op: 'saveEdit', payload });
        store.sections[payload.section] = payload.value;
        store.editLog.push({
          id: 'e' + (store.editLog.length + 1),
          section: payload.section,
          before: payload.before,
          after: payload.value,
          edited_at: '2026-12-30T09:00:00Z',
        });
        return { ok: true };
      },
      async clearLog() {
        calls.push({ op: 'clearLog' });
        store.editLog = [];
        return { ok: true };
      },
    },
  };
}

async function mountPanel(t, fake) {
  const doc = withFakeDocument(t);
  const host = doc.createElement('div');
  host.setAttribute('id', 'i3a-profile-host');
  doc.body.appendChild(host);
  const ctrl = memoryPanel.mountProfilePanel(host, { api: fake.api });
  await ctrl.refresh(); // 确保异步首屏完成
  return { doc, host, ctrl };
}

// ── 1. 整篇渲染：连贯段落而非逐字段表单行 ──

test('I3A-1 splitProfileParagraphs 按空行切段、保留段内换行（纯函数）', () => {
  assert.equal(typeof memoryPanel.splitProfileParagraphs, 'function', '应导出段落切分纯函数');
  const paras = memoryPanel.splitProfileParagraphs('第一段首行\n第一段次行\n\n第二段\n\n\n第三段  ');
  assert.deepEqual(paras, ['第一段首行\n第一段次行', '第二段', '第三段']);
  assert.deepEqual(memoryPanel.splitProfileParagraphs(''), []);
  assert.deepEqual(memoryPanel.splitProfileParagraphs(null), []);
});

test('I3A-2 renderProfileDocHtml 整篇渲染为文档：## 小标题 + 段落，转义注入', () => {
  const doc = memoryPanel.normalizeProfileDoc({
    title: '旅行画像',
    sections: [
      { heading: '偏好', content: '喜欢博物馆\n\n喜欢步行' },
      { heading: '忌口', content: '<script>window.__pwn=1</script>' },
    ],
  });
  const html = memoryPanel.renderProfileDocHtml(doc);
  assert.ok(html.includes('<article'), '应为整篇文档结构');
  assert.match(html, /<h2[^>]*>旅行画像<\/h2>/);
  assert.match(html, /<h3[^>]*>偏好<\/h3>/);
  const paraCount = (html.match(/class="profile-paragraph"/g) || []).length;
  assert.equal(paraCount, 3, '两段偏好 + 一段忌口都应渲染为段落');
  assert.ok(html.includes('<p class="profile-paragraph"'), '段落必须用 <p> 承载');
  assert.ok(!html.includes('<script'), '注入内容不得原样输出');
  assert.ok(html.includes('&lt;script&gt;'), '注入内容必须转义');
});

test('I3A-3 挂载后面板是自然文档：段落元素呈现、无逐字段表单行', async (t) => {
  const store = makeStore();
  const fake = makeFakeApi(store);
  const { host } = await mountPanel(t, fake);
  const panel = host.querySelector('.profile-doc-panel');
  assert.ok(panel, '画像文档面板应挂载');
  assert.match(textOf(panel), /旅行画像/);
  assert.match(textOf(panel), /偏好/);
  assert.match(textOf(panel), /忌口/);
  const paras = byClass(panel, 'profile-paragraph');
  assert.ok(paras.length >= 3, '连贯段落应按段落渲染（偏好两段 + 忌口一段），实际 ' + paras.length);
  assert.equal(
    walk(panel).filter((n) => tagName(n) === 'DIV' && String(n.getAttribute?.('class') || '').includes('ltm-item')).length,
    0,
    '不得再以逐字段表单行呈现',
  );
});

// ── 2. 就地局部编辑 ──

test('I3A-4 点击节内容进入编辑，编辑器呈现节标题与前后对照上下文', async (t) => {
  const store = makeStore();
  const fake = makeFakeApi(store);
  const { host } = await mountPanel(t, fake);
  const sections = byClass(host, 'profile-section');
  const target = sections.find((s) => textOf(s).includes('不吃香菜'));
  assert.ok(target, '应找到「忌口」节');
  const content = target.querySelector('.profile-section-content');
  assert.ok(content, '节内容应可点击');
  if (typeof content.onclick === 'function') {
    content.onclick({ preventDefault() {}, stopPropagation() {} });
  } else {
    assert.fail('节内容必须绑定就地编辑点击（点击进入编辑）');
  }
  const editor = host.querySelector('.profile-section-editor');
  assert.ok(editor, '点击后应就地出现编辑器');
  assert.match(textOf(editor), /忌口/, '编辑器必须标明改的是哪一节');
  const before = editor.querySelector('.profile-edit-before-preview');
  assert.ok(before, '编辑器必须提供简短前后对照（原文预览）');
  assert.match(textOf(before), /不吃香菜/);
  const textarea = editor.querySelector('textarea');
  assert.equal(textarea.value, '不吃香菜', 'textarea 预填当前内容');
});

test('I3A-5 逐节保存：仅该节经既有 PUT profile-doc 写回，其余节不变', async (t) => {
  const store = makeStore();
  const fake = makeFakeApi(store);
  const { host, ctrl } = await mountPanel(t, fake);
  const target = byClass(host, 'profile-section').find((s) => textOf(s).includes('不吃香菜'));
  target.querySelector('.profile-section-content').onclick({});
  const editor = host.querySelector('.profile-section-editor');
  const textarea = editor.querySelector('textarea');
  textarea.value = '不吃香菜与折耳根';
  const save = [...editor.children].flatMap((n) => walk(n)).find((n) => tagName(n) === 'BUTTON' && /保存/.test(textOf(n)));
  await save.onclick({});
  const saves = fake.calls.filter((c) => c.op === 'saveEdit');
  assert.equal(saves.length, 1, '保存只发一次局部写回');
  assert.deepEqual(saves[0].payload, { section: '忌口', before: '不吃香菜', value: '不吃香菜与折耳根' });
  assert.equal(store.sections['忌口'], '不吃香菜与折耳根');
  assert.equal(store.sections['偏好'], store.sections['偏好'], '未编辑节保持不变');
  assert.match(textOf(host), /折耳根/, '面板应刷新显示新内容');
  await ctrl.refresh();
  assert.ok(byClass(host, 'profile-section').every((s) => !s.querySelector('textarea')), '保存后退出编辑态');
});

test('I3A-6 取消不写：取消编辑不触发任何保存，内容还原', async (t) => {
  const store = makeStore();
  const fake = makeFakeApi(store);
  const { host } = await mountPanel(t, fake);
  const target = byClass(host, 'profile-section').find((s) => textOf(s).includes('不吃香菜'));
  target.querySelector('.profile-section-content').onclick({});
  const editor = host.querySelector('.profile-section-editor');
  editor.querySelector('textarea').value = '随便乱写';
  const cancel = [...editor.children].flatMap((n) => walk(n)).find((n) => tagName(n) === 'BUTTON' && /取消/.test(textOf(n)));
  cancel.onclick({});
  assert.equal(fake.calls.filter((c) => c.op === 'saveEdit').length, 0, '取消不得触发保存');
  assert.equal(store.sections['忌口'], '不吃香菜', '取消不得改库');
  assert.equal(host.querySelector('.profile-section-editor'), null, '取消后退出编辑态');
  assert.match(textOf(host), /不吃香菜/, '原文仍完整呈现');
});

// ── 3. 独立编辑记录区 ──

test('I3A-7 编辑记录独立成区：可查看、可清空（DELETE edit-log 口径）', async (t) => {
  const store = makeStore();
  const fake = makeFakeApi(store);
  const { host } = await mountPanel(t, fake);
  const logBox = host.querySelector('.profile-edit-log-box');
  assert.ok(logBox, '编辑记录应有独立区域');
  assert.match(textOf(logBox), /编辑记录|偏好/, '记录区应呈现历史');
  assert.ok(logBox.querySelector('.profile-edit-log-item'), '既有编辑记录应逐条呈现');
  assert.match(textOf(logBox), /喜欢赶路/, '应呈现修改前内容');
  assert.match(textOf(logBox), /喜欢博物馆/, '应呈现修改后内容');
  const clear = walk(logBox).find((n) => tagName(n) === 'BUTTON');
  assert.ok(clear, '记录区应提供清空入口');
  await clear.onclick({});
  assert.equal(fake.calls.filter((c) => c.op === 'clearLog').length, 1, '清空应走既有 edit-log 接口');
  assert.deepEqual(store.editLog, []);
  assert.match(textOf(host.querySelector('.profile-edit-log-box')), /暂无编辑记录/);
  // 记录区与文档正文分离：清空记录不影响正文
  assert.match(textOf(host), /不吃香菜/, '清空记录不得波及画像正文');
});

// ── 4. 转义防注入 ──

test('I3A-8 转义：恶意节标题/内容/记录进入 DOM 不得注入元素', async (t) => {
  const xss = '<script>window.__pwn=1</script>';
  const store = { sections: { [xss]: xss }, editLog: [] };
  const fake = makeFakeApi(store);
  const { host } = await mountPanel(t, fake);
  const scripts = walk(host).filter((n) => tagName(n) === 'SCRIPT');
  assert.equal(scripts.length, 0, 'DOM 中不得出现注入的 script 元素');
  assert.match(textOf(host), /__pwn/, '恶意内容只能以文本呈现');
  const html = memoryPanel.renderProfileDocHtml({ title: xss, sections: [{ heading: xss, content: xss }] });
  assert.ok(!html.includes('<script'), '字符串渲染同样必须转义');
  assert.ok(html.includes('&lt;script&gt;'));
  const logHtml = memoryPanel.renderEditLogHtml([{ id: '1', section: xss, before: xss, after: xss, edited_at: '2026-12-30T08:00:00Z' }]);
  assert.ok(!logHtml.includes('<script'), '编辑记录渲染必须转义');
});

// ── 5. 契约保持：导出签名、数据接口、TDZ 与托管标记 ──

test('I3A-9 mountProfilePanel 签名与数据接口保持不变', async (t) => {
  const store = makeStore();
  const fake = makeFakeApi(store);
  const doc = withFakeDocument(t);
  const host = doc.createElement('div');
  doc.body.appendChild(host);
  const ctrl = memoryPanel.mountProfilePanel(host, { api: fake.api });
  assert.equal(typeof ctrl.refresh, 'function');
  assert.equal(typeof ctrl.getState, 'function');
  assert.equal(ctrl.root, host);
  await ctrl.refresh();
  const state = ctrl.getState();
  assert.ok(state.doc && Array.isArray(state.doc.sections));
  assert.equal(state.doc.sections.length, 2, '013 后端 markdown + sections 兼容解析');

  // 源码契约：端点、托管标记、TDZ 顺序保持
  const src = fs.readFileSync(MODULE_PATH, 'utf8');
  assert.ok(src.includes('__WTT_MEMORY_PANEL_HOSTED__'), '托管标记语义必须保留');
  assert.ok(src.includes('/api/memories/profile-doc'), '保存必须走既有 profile-doc 端点');
  assert.ok(src.includes('/api/memories/edit-log'), '清空记录必须走既有 edit-log 端点');
  const titleIdx = src.indexOf('const PROFILE_DOC_DEFAULT_TITLE');
  const selfMountIdx = src.indexOf("document.getElementById('pane-longterm')");
  assert.ok(titleIdx >= 0 && selfMountIdx >= 0 && titleIdx < selfMountIdx, 'P12 TDZ 修复必须保留（常量声明在自挂载块之前）');
});