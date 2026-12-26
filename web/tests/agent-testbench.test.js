import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const html = readFileSync(new URL('../console.html', import.meta.url), 'utf8');
const script = readFileSync(new URL('../src/console.js', import.meta.url), 'utf8');
const pass = {
  ok: true, code: 'passed', error: '', elapsed_ms: 38, tested_at: '2026-12-25T08:09:10Z',
};
const agent = {
  id: 'guide', kind: 'external', name: '成都向导', region: '成都', status: 'published',
  endpoint: 'https://agency.example/chat', has_auth: true, protocol: 'dify', test_status: pass,
};

// 在隔离环境中运行实际页面脚本。仅模拟用到的 DOM 接口，所有请求都在内存中返回。
async function mount(respond = () => pass, item = agent) {
  const posts = [];
  const fields = {};
  for (const [, id] of html.matchAll(/\bid="([^"]+)"/g)) {
    const classes = new Set();
    fields[id] = {
      dataset: {}, focus() {}, scrollIntoView() {},
      classList: {
        add: name => classes.add(name),
        remove: name => classes.delete(name),
        toggle: (name, hide) => hide ? classes.add(name) : classes.delete(name),
        contains: name => classes.has(name),
      },
    };
  }
  const edit = { dataset: { act: 'edit' }, closest: () => ({ dataset: { id: item.id } }) };
  const document = {
    querySelector: selector => fields[selector.slice(1)],
    querySelectorAll: () => [edit],
    createElement: () => ({ get innerHTML() { return this.textContent; } }),
  };
  async function fetch(path, opts) {
    let body;
    if (opts.method === 'POST') {
      const data = JSON.parse(opts.body);
      posts.push({ path, data });
      body = await respond(path, data);
    } else if (path === '/api/auth/me') body = { role: 'agency' };
    else if (path === '/api/agents') body = { items: [{ ...item }] };
    else throw new Error('意外请求 ' + path);
    return { ok: !body.status, status: body.status || 200, json: async () => body };
  }
  runInNewContext(script, { window: {}, document, fetch });
  await new Promise(resolve => setImmediate(resolve));
  const open = () => edit.onclick({ stopPropagation() {} });
  await open();
  return { fields, posts, open };
}

test('新建时可直接测试。问题只随测试发送，草稿使用同一份有效配置', async () => {
  const { fields: f, posts } = await mount();
  f['btn-new'].onclick();
  f['a-kind'].value = 'external';
  f['a-kind'].onchange();
  f['a-region'].value = ' 北京 ';
  f['a-name'].value = '本地向导';
  f['a-endpoint'].value = ' https://agency.example/bj ';
  f['a-auth'].value = ' Bearer test ';
  f['test-question'].value = ' 景点推荐 ';
  await f['agent-test'].onclick();
  const config = {
    region: '北京', endpoint: 'https://agency.example/bj', protocol: 'generic', auth: 'Bearer test',
  };
  assert.deepEqual(posts, [{ path: '/api/agents/test', data: { ...config, question: '景点推荐' } }]);
  assert.match(f['test-outcome'].textContent, /通过/);
  await f['form-save'].onclick();
  assert.deepEqual(posts[1], {
    path: '/api/agents', data: { ...config, name: '本地向导', description: '', kind: 'external' },
  });
  assert.equal(f['a-auth'].value, '');
  assert.equal(f['test-question'].value, '');
});

test('编辑恢复已测结果，改名不失效。留空复用、输入新值、清空分别编码', async () => {
  const { fields: f, posts } = await mount();
  assert.match(f['publish-hint'].textContent, /已发布/);
  assert.match(f['test-meta'].textContent, /38 ms.*2026/);
  f['a-name'].value = '新名称';
  f['a-name'].oninput?.();
  assert.match(f['test-outcome'].textContent, /通过/);
  await f['agent-test'].onclick();
  assert.equal(posts[0].data.agent_id, agent.id);
  assert.equal(posts[0].data.protocol, 'dify');
  assert.ok(!('auth' in posts[0].data));
  f['a-auth'].value = 'Bearer replacement';
  f['a-auth'].oninput();
  assert.equal(f['test-meta'].textContent, '');
  await f['agent-test'].onclick();
  assert.equal(posts[1].data.auth, 'Bearer replacement');
  f['a-auth-clear'].checked = true;
  f['a-auth-clear'].onchange();
  assert.ok(f['a-auth'].disabled);
  await f['agent-test'].onclick();
  await f['form-save'].onclick();
  assert.equal(posts[2].data.auth, '');
  assert.equal(posts[3].data.auth, '');
  assert.equal(posts[3].path, '/api/agents/guide');
});

test('测试中禁止重复提交或保存。等待中更换配置时丢弃旧结果', async () => {
  let finish;
  const { fields: f, posts } = await mount(() => new Promise(resolve => { finish = resolve; }));
  const pending = f['agent-test'].onclick();
  assert.ok(f['agent-test'].disabled && f['form-save'].disabled);
  await f['agent-test'].onclick();
  await f['form-save'].onclick();
  assert.equal(posts.length, 1);
  f['a-region'].value = '杭州';
  f['a-region'].oninput();
  finish(pass);
  await pending;
  assert.match(f['test-outcome'].textContent, /待测试/);
  assert.equal(f['agent-test'].disabled, false);
  assert.equal(f['form-save'].disabled, false);
});

test('关闭后重新打开表单，旧测试返回时不能改写新表单结果或解锁按钮', async () => {
  const finish = [];
  const { fields: f, open } = await mount(() => new Promise(resolve => finish.push(resolve)));
  const first = f['agent-test'].onclick();
  f['agent-close'].onclick();
  await open();
  const second = f['agent-test'].onclick();
  finish[0](pass);
  await first;
  assert.equal(f['agent-test'].disabled, true);
  assert.doesNotMatch(f['test-outcome'].textContent, /通过/);
  finish[1]({ ...pass, ok: false, error: '格式错误' });
  await second;
  assert.match(f['test-outcome'].textContent, /格式错误/);
});

test('外站草稿只有最近测试通过才启用发布按钮，内置智能体不受影响', async () => {
  const draft = { ...agent, status: 'draft' };
  for (const [kind, test_status, blocked] of [
    ['external', null, true], ['external', { ok: false }, true],
    ['external', pass, false], ['builtin', null, false],
  ]) {
    const { fields: f } = await mount(undefined, { ...draft, kind, test_status });
    const card = f['agent-list'].innerHTML;
    assert.match(card, /data-act="publish"/);
    assert.equal(/data-act="publish"[^>]*disabled/.test(card), blocked);
    if (blocked) assert.match(card, /测试通过后再发布/);
  }
});

test('Coze 显示未实测提示，失败原因、耗时、时间和限流提示可见', async () => {
  const { fields: f, posts } = await mount(() => posts.length === 1
    ? { ...pass, ok: false, error: '外站响应超时', code: 'timeout' }
    : { status: 429, error: '测试过于频繁' });
  assert.ok(f['coze-warning'].classList.contains('hidden'));
  f['a-protocol'].value = 'coze';
  f['a-protocol'].onchange();
  assert.ok(!f['coze-warning'].classList.contains('hidden'));
  assert.match(html, /Coze.*未实测/);
  await f['agent-test'].onclick();
  assert.equal(posts[0].data.protocol, 'coze');
  assert.match(f['test-outcome'].textContent, /失败.*超时/);
  assert.match(f['test-meta'].textContent, /38 ms.*2026/);
  await f['agent-test'].onclick();
  assert.match(f['test-outcome'].textContent, /过于频繁/);
  assert.equal(f['agent-test'].disabled, false);
});

test('非法问题、内置智能体不会发送接入测试请求', async () => {
  const { fields: f, posts } = await mount();
  for (const question of ['  ', '测'.repeat(2001)]) {
    f['test-question'].value = question;
    await f['agent-test'].onclick();
    assert.match(f['form-error'].textContent, /2000/);
  }
  f['btn-new'].onclick();
  assert.ok(f['fld-external'].classList.contains('hidden'));
  await f['agent-test'].onclick();
  assert.deepEqual(posts, []);
});
