/* 插件 / 技能库 / 工具库面板。HUD（/）和新版控制台（/console）共用。
   文字一律用 textContent 写入：插件信息来自第三方，不能当 HTML 解析。 */
window.createPluginPanel = function (root, { api, toast }) {
  'use strict';
  const state = { tab: 'plugins', query: '', open: '', adding: false, draft: {}, plugins: [], skills: { enabled: true, skills: [] }, tools: { mode: 'auto', tools: [] } };
  const STATUS = { running: '运行中', disabled: '已停用', error: '出错', pending: '未加载' };
  const TYPES = { string: '文字', number: '数字', integer: '整数', boolean: '开关', array: '列表', object: 'JSON' };

  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === false) continue;
      if (key === 'class') node.className = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else if (key === 'value') node.value = value;
      else node.setAttribute(key, value === true ? '' : value);
    }
    node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false && c !== ''));
    return node;
  }
  const pill = (text, kind = '') => el('span', { class: 'pp-pill ' + kind }, text);
  const button = (text, onclick, kind = '') => el('button', { type: 'button', class: 'pp-btn ' + kind, onclick }, text);

  // 执行一次操作：期间锁住按钮，失败时提示并恢复显示
  async function run(control, task) {
    if (control) control.disabled = true;
    try { await task(); }
    catch (error) { toast(error.message || '操作失败', true); }
    render();
  }
  function toggle(label, on, change, disabled = false) {
    const node = el('button', { type: 'button', role: 'switch', class: 'pp-switch', 'aria-checked': String(!!on), 'aria-label': label, disabled }, el('i'));
    node.addEventListener('click', () => change(node, node.getAttribute('aria-checked') !== 'true'));
    return node;
  }
  const path = (kind, name, action) => `/api/${kind}/${encodeURIComponent(name)}/${action}`;
  const matches = (...texts) => texts.join(' ').toLowerCase().includes(state.query.trim().toLowerCase());
  const replacePlugin = (info) => { state.plugins = state.plugins.map((p) => (p.id === info.id ? info : p)); };

  async function refresh() {
    const [plugins, skills, tools] = await Promise.all([api('/api/plugins'), api('/api/skills'), api('/api/tools')]);
    Object.assign(state, { plugins, skills, tools });
    render();
  }

  // ---------- 插件 ----------
  function pluginSwitch(p) {
    return toggle(`启用 ${p.display_name}`, p.enabled, (node, enabled) => run(node, async () => {
      const info = await api(path('plugins', p.id, 'enabled'), { json: { enabled } });
      replacePlugin(info);
      if (enabled && info.status !== 'running') toast(info.error || '插件没有启动', true);
      else toast(`${p.display_name} 已${enabled ? '启用' : '停用'}`);
    }), p.protected);
  }
  function openPlugin(id) { state.open = id; state.draft = {}; render(); root.scrollIntoView({ block: 'nearest' }); }

  function pluginCard(p) {
    return el('article', { class: 'pp-card is-' + p.status },
      el('div', { class: 'pp-card-head' },
        el('div', {}, el('h3', {}, p.display_name), el('code', {}, p.id + (p.version ? ' · v' + p.version : ''))),
        pluginSwitch(p)),
      el('p', { class: 'pp-desc' }, p.description || '作者没有写说明'),
      p.error && el('p', { class: 'pp-error' }, p.error),
      el('div', { class: 'pp-card-foot' },
        pill(STATUS[p.status], p.status), p.protected && pill('核心'),
        p.commands.length > 0 && pill(`${p.commands.length} 个命令`), p.has_event_handler && pill('监听消息'), p.has_schedule && pill('定时任务'),
        el('span', { class: 'pp-space' }), button(p.config_schema ? '配置' : '详情', () => openPlugin(p.id))));
  }

  function addBox() {
    const file = el('input', { type: 'file', accept: '.zip', 'aria-label': '插件 ZIP' });
    const name = el('input', { type: 'text', placeholder: '插件 id，如 my_plugin', 'aria-label': '插件 id' });
    const added = async (id, message) => { state.adding = false; toast(message); await refresh(); openPlugin(id); };
    return el('div', { class: 'pp-add' },
      el('div', {}, el('h3', {}, '安装 ZIP'), el('p', {}, '插件会以本机权限运行，只装信得过的来源。装好后默认停用。'), file,
        button('安装', (e) => run(e.currentTarget, async () => {
          if (!file.files[0]) throw new Error('请先选择 ZIP 文件');
          const body = new FormData(); body.append('file', file.files[0]);
          const d = await api('/api/plugins/upload', { method: 'POST', body });
          await added(d.plugin, d.message);
        }), 'primary')),
      el('div', {}, el('h3', {}, '新建插件'), el('p', {}, '生成一个带清单和示例命令的文件夹，格式见 docs/PLUGIN_SPEC.md。'), name,
        button('生成', (e) => run(e.currentTarget, async () => {
          const d = await api('/api/plugins/scaffold', { json: { name: name.value.trim() } });
          await added(d.plugin, '已生成 ' + d.path);
        }))));
  }

  // ---------- 插件配置页 ----------
  const show = (value, prop) => (prop.type === 'array' && isTextList(prop) ? (value || []).join('\n')
    : prop.type === 'array' || prop.type === 'object' ? JSON.stringify(value ?? (prop.type === 'array' ? [] : {}), null, 2) : String(value ?? ''));
  const isTextList = (prop) => prop.items && prop.items.type === 'string';

  function parse(prop, raw, label) {
    if (prop.type === 'number' || prop.type === 'integer') {
      if (raw.trim() === '' || !Number.isFinite(Number(raw))) throw new Error(`「${label}」要填数字`);
      return Number(raw);
    }
    if (prop.type === 'array' && isTextList(prop)) return raw.split('\n').map((s) => s.trim()).filter(Boolean);
    if (prop.type === 'array' || prop.type === 'object') {
      try { return JSON.parse(raw); } catch { throw new Error(`「${label}」不是正确的 JSON`); }
    }
    return raw;
  }

  function fieldRow(p, key, prop, changed) {
    const label = prop.title || key, id = `pp-${p.id}-${key}`;
    const value = key in state.draft ? state.draft[key] : p.config[key];
    const edit = (next) => { state.draft[key] = next; changed(); };
    const onText = (e) => edit(e.target.value);
    let input;
    if (prop.type === 'boolean') {
      input = toggle(label, value, (node, on) => { node.setAttribute('aria-checked', String(on)); edit(on); });
    } else if (prop.enum) {
      const known = prop.enum.includes(value);
      input = el('select', { id, onchange: (e) => edit(prop.enum[Number(e.target.value)]) },
        !known && el('option', { value: '', disabled: true, selected: true }, '请选择'),
        prop.enum.map((v, i) => el('option', { value: String(i), selected: v === value }, String(v))));
    } else {
      const text = key in state.draft ? state.draft[key] : show(value, prop);
      const long = prop.type === 'array' || prop.type === 'object' || prop.format === 'textarea';
      const number = prop.type === 'number' || prop.type === 'integer';
      input = el(long ? 'textarea' : 'input', {
        id, value: text, oninput: onText, rows: long ? 4 : undefined, min: prop.minimum, max: prop.maximum, maxlength: prop.maxLength,
        step: number ? (prop.type === 'integer' ? 1 : 'any') : undefined, autocomplete: 'off',
        type: long ? undefined : number ? 'number' : prop.format === 'password' ? 'password' : 'text',
      });
    }
    const fallback = p.config_defaults[key];
    const hints = [];
    if (prop.type === 'array' && isTextList(prop)) hints.push('每行一项');
    if (prop.minimum !== undefined || prop.maximum !== undefined) hints.push(`范围 ${prop.minimum ?? '不限'} ~ ${prop.maximum ?? '不限'}`);
    if (prop.format === 'password') hints.push('已保存的内容显示为 ********，不改就保持原值');
    else if (fallback !== undefined) hints.push('默认：' + (prop.type === 'boolean' ? (fallback ? '开' : '关') : show(fallback, prop).replace(/\n/g, '、') || '空'));
    return el('div', { class: 'pp-field' + (prop.type === 'boolean' ? ' inline' : '') },
      el('div', {}, el('label', { for: prop.type === 'boolean' ? undefined : id }, label, (p.config_schema.required || []).includes(key) && el('b', {}, ' *')),
        prop.description && el('p', {}, prop.description), hints.length > 0 && el('small', {}, hints.join(' · '))),
      input);
  }

  function configForm(p) {
    const props = p.config_schema ? p.config_schema.properties : {};
    if (!Object.keys(props).length) return el('p', { class: 'pp-empty' }, '这个插件没有可以调整的配置。');
    const save = button('保存配置', (e) => run(e.currentTarget, async () => {
      const body = {};
      for (const [key, value] of Object.entries(state.draft)) {
        const prop = props[key];
        body[key] = typeof value === 'string' && !prop.enum ? parse(prop, value, prop.title || key) : value;
      }
      const d = await api(path('plugins', p.id, 'config'), { json: body });
      replacePlugin(d.plugin); state.draft = {};
      toast(p.status === 'running' ? '已保存并生效' : '已保存，启用插件后生效');
    }), 'primary');
    const hint = el('small');
    const changed = () => { const n = Object.keys(state.draft).length; save.disabled = !n; hint.textContent = n ? `${n} 项还没保存` : ''; };
    const reset = button('填入默认值', () => {
      for (const [key, prop] of Object.entries(props)) {
        const value = p.config_defaults[key];
        if (value === undefined || prop.format === 'password') continue;
        state.draft[key] = prop.type === 'boolean' || prop.enum ? value : show(value, prop);
      }
      render();
    });
    const form = el('div', {}, Object.entries(props).map(([key, prop]) => fieldRow(p, key, prop, changed)),
      el('div', { class: 'pp-actions' }, save, reset, hint));
    changed();
    return form;
  }

  function pluginPage(p) {
    const back = () => { if (!Object.keys(state.draft).length || confirm('有修改还没保存，确定离开？')) openPlugin(''); };
    const missing = p.requirements.filter((r) => !r.installed);
    const facts = [['作者', p.author], ['许可证', p.license], ['处理顺序', String(p.priority)],
      ['格式', { package: '文件夹插件', single: '单文件插件', legacy: '旧格式（没有清单）' }[p.kind]]].filter((f) => f[1]);
    return el('div', {},
      el('div', { class: 'pp-page-head' }, button('← 返回', back),
        el('div', {}, el('h3', {}, p.display_name), el('code', {}, p.id + (p.version ? ' · v' + p.version : ''))),
        pill(STATUS[p.status], p.status), el('span', { class: 'pp-space' }),
        !p.protected && p.enabled && button(p.status === 'running' ? '重载' : '加载', (e) => run(e.currentTarget, async () => {
          const info = await api(path('plugins', p.id, 'reload'), { json: {} });
          replacePlugin(info); toast(info.status === 'running' ? '已重新加载' : info.error || '加载失败', info.status !== 'running');
        })), pluginSwitch(p)),
      p.error && el('p', { class: 'pp-error' }, p.error),
      el('div', { class: 'pp-page' },
        el('section', {}, el('h4', {}, '配置'), configForm(p)),
        el('aside', {}, el('h4', {}, '说明'), el('p', {}, p.description || '作者没有写说明'),
          p.homepage && el('a', { href: p.homepage, target: '_blank', rel: 'noopener noreferrer' }, '打开插件主页'),
          el('dl', {}, facts.map(([k, v]) => [el('dt', {}, k), el('dd', {}, v)])),
          p.commands.length > 0 && [el('h4', {}, '命令'), el('ul', {}, p.commands.map((c) => el('li', {}, el('code', {}, c.name), ' ', c.description)))],
          p.requirements.length > 0 && [el('h4', {}, '依赖'), el('ul', {}, p.requirements.map((r) => el('li', {}, el('code', {}, r.spec), r.installed ? ' 已安装' : ' 未安装')))],
          missing.length > 0 && el('p', { class: 'pp-error' }, '缺少依赖，请在 MyBot 的 Python 环境里安装后重载插件。'))));
  }

  // ---------- 技能库 / 工具库 ----------
  function skillCard(s) {
    return el('article', { class: 'pp-card ' + (s.enabled && state.skills.enabled ? 'is-running' : 'is-disabled') },
      el('div', { class: 'pp-card-head' }, el('h3', {}, s.name), toggle(`启用技能 ${s.name}`, s.enabled, (node, enabled) => run(node, async () => {
        state.skills = await api(path('skills', s.name, 'enabled'), { json: { enabled } });
        toast(`技能 ${s.name} 已${enabled ? '开启' : '关闭'}`);
      }))),
      el('p', { class: 'pp-desc' }, s.description),
      s.tools.length > 0 && el('div', { class: 'pp-card-foot' }, '用到', s.tools.map((t) => pill(t.title + (t.enabled ? '' : '（已关闭）'), t.enabled ? '' : 'error'))),
      el('details', {}, el('summary', {}, '查看步骤'), el('pre', {}, s.content)));
  }
  function skillView() {
    const list = state.skills.skills.filter((s) => matches(s.name, s.description));
    return [el('div', { class: 'pp-bar' }, el('div', {}, el('b', {}, '技能总开关'), el('p', {}, '技能是写好的办事步骤，AI 遇到对应任务时会照着做。')),
      toggle('技能总开关', state.skills.enabled, (node, enabled) => run(node, async () => {
        state.skills = await api('/api/skills/enabled', { json: { enabled } });
        state.tools = await api('/api/tools'); toast(`技能已${enabled ? '开启' : '关闭'}`);
      }))),
      list.length ? el('div', { class: 'pp-grid' }, list.map(skillCard)) : empty()];
  }
  function toolRow(t) {
    return el('div', { class: 'pp-tool' + (t.enabled ? '' : ' off') },
      el('div', {}, el('h3', {}, t.title, ' ', el('code', {}, t.name)), el('p', {}, t.description), t.note && el('small', {}, '当前来源：' + t.note),
        el('div', { class: 'pp-card-foot' }, t.admin_only && pill('仅管理员'), pill(t.in_chat ? '聊天时可用' : '由互动流程调用')),
        t.parameters.length > 0 && el('details', {}, el('summary', {}, `${t.parameters.length} 个参数`), el('ul', {}, t.parameters.map((a) =>
          el('li', {}, el('code', {}, a.name), ` ${TYPES[a.type] || a.type}${a.required ? '，必填' : ''} `, a.description, a.enum.length > 0 && ` 可选：${a.enum.join('、')}`))))),
      toggle(`启用工具 ${t.title}`, t.enabled, (node, enabled) => run(node, async () => {
        await api(path('tools', t.name, 'enabled'), { json: { enabled } });
        [state.tools, state.skills] = await Promise.all([api('/api/tools'), api('/api/skills')]);
        toast(`${t.title} 已${enabled ? '开启' : '关闭'}`);
      })));
  }
  function toolView() {
    const list = state.tools.tools.filter((t) => matches(t.name, t.title, t.description, t.group));
    const groups = [...new Set(list.map((t) => t.group))];
    return [state.tools.mode === 'off' && el('p', { class: 'pp-error' }, '普通聊天的工具调用已在配置里关闭（tools.chat.mode），下面的开关暂时只影响其他流程。'),
      groups.length ? groups.map((g) => el('section', { class: 'pp-group' }, el('h4', {}, g), list.filter((t) => t.group === g).map(toolRow))) : empty()];
  }
  const empty = () => el('p', { class: 'pp-empty' }, state.query ? '没有符合的结果' : '这里还没有内容');

  function pluginView() {
    const open = state.plugins.find((p) => p.id === state.open);
    if (open) return pluginPage(open);
    const rank = { error: 0, running: 1, pending: 2, disabled: 3 };
    const list = state.plugins.filter((p) => matches(p.id, p.display_name, p.description)).sort((a, b) => rank[a.status] - rank[b.status]);
    return [state.adding && addBox(), list.length ? el('div', { class: 'pp-grid' }, list.map(pluginCard)) : empty()];
  }

  // ---------- 外框：搜索框不随内容重建，输入时不会丢焦点 ----------
  const tabs = el('div', { class: 'pp-tabs', role: 'tablist' });
  const search = el('input', { type: 'text', class: 'pp-search', placeholder: '搜索名称或说明', 'aria-label': '搜索', oninput: (e) => { state.query = e.target.value; render(); } });
  const add = button('安装 / 新建', () => { state.adding = !state.adding; render(); });
  const tools = el('div', { class: 'pp-tools' }, search, add, button('刷新', (e) => { const b = e.currentTarget; run(b, refresh).then(() => { b.disabled = false; }); }));
  const body = el('div', { class: 'pp-body' }, el('p', { class: 'pp-empty' }, '正在读取…'));
  root.classList.add('pp');
  root.replaceChildren(el('div', { class: 'pp-head' }, tabs, tools), body);

  function render() {
    const on = (list, test) => `${list.filter(test).length}/${list.length}`;
    const defs = [['plugins', '插件', on(state.plugins, (p) => p.status === 'running')],
      ['skills', '技能库', on(state.skills.skills, (s) => s.enabled && state.skills.enabled)], ['tools', '工具库', on(state.tools.tools, (t) => t.enabled)]];
    tabs.replaceChildren(...defs.map(([id, label, count]) => el('button', {
      type: 'button', role: 'tab', 'aria-selected': String(state.tab === id),
      onclick: () => {
        if (Object.keys(state.draft).length && !confirm('有修改还没保存，确定离开？')) return;
        Object.assign(state, { tab: id, open: '', draft: {} }); render();
      },
    }, label, el('span', {}, count))));
    tools.hidden = state.tab === 'plugins' && !!state.open;
    add.hidden = state.tab !== 'plugins';
    const view = { plugins: pluginView, skills: skillView, tools: toolView }[state.tab]();
    body.replaceChildren(...[view].flat(3).filter(Boolean));
  }
  function fail(message) { body.replaceChildren(el('p', { class: 'pp-empty' }, message)); }
  return { refresh, fail };
};
