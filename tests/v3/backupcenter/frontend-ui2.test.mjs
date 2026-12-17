import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import test from 'node:test'
import * as api from '../../../plugins.v3/backupcenter/frontend/src/components/api.js'
import * as host from '../../../plugins.v3/backupcenter/frontend/src/host.js'

const frontend = new URL('../../../plugins.v3/backupcenter/frontend/', import.meta.url)
const require = createRequire(new URL('package.json', frontend))
const vue = require('vue')
const compiler = require('vue/compiler-sfc')
const source = name => readFileSync(new URL(`src/components/${name}.vue`, frontend), 'utf8')
const settle = async () => { await new Promise(resolve => setImmediate(resolve)); await vue.nextTick() }
const scopedActions = [
  ['createBackup', 'create'], ['verifyBackup', 'verify:lab'], ['deleteBackup', 'delete:lab'],
  ['exportBackup', 'export:lab'], ['showGuide', 'guide:lab'],
]
function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

function stub(name) {
  return { inheritAttrs: false, setup(_, { attrs, slots }) {
    return () => {
      if (name === 'VDialog' && !attrs.modelValue) return null
      const children = [slots.activator?.({ props: {} }), slots.prepend?.(), slots.default?.(), slots.append?.(), slots['dialog-close']?.()]
      if (slots.selection) (attrs.modelValue || []).forEach((value, index) => {
        const item = attrs.items.find(option => option.value === value)
        if (item) children.push(slots.selection({ item, index }))
      })
      return vue.h(name, { ...attrs }, children.flat().filter(Boolean))
    }
  } }
}

function mount(name, overrides = {}, sizes = {}) {
  const dimensions = { viewport: 1200, container: 1180, field: 480, list: 216, ...sizes }
  const listeners = new Map(), observers = new Set(), events = [], failures = []
  const viewport = { get innerWidth() { return dimensions.viewport },
    addEventListener: (key, fn) => listeners.set(key, fn), removeEventListener: key => listeners.delete(key) }
  class Observer {
    constructor(callback) { this.callback = callback }
    observe() { observers.add(this) }
    disconnect() { observers.delete(this) }
  }
  const field = { getBoundingClientRect: () => ({ width: dimensions.field }) }
  const element = tag => ({ tag, props: {}, style: {}, children: [], parent: null,
    get clientHeight() { return dimensions.list }, getBoundingClientRect: () => ({ width: dimensions.container }),
    querySelector: selector => tag === 'VSelect' && selector === '.v-field' ? field : null })
  function remove(child) {
    if (child.parent) child.parent.children.splice(child.parent.children.indexOf(child), 1)
    child.parent = null
  }
  function insert(child, parent, anchor) {
    remove(child)
    parent.children.splice(anchor ? parent.children.indexOf(anchor) : parent.children.length, 0, child)
    child.parent = parent
  }
  const renderer = vue.createRenderer({ createElement: element, insert, remove,
    createText: text => ({ ...element('#text'), text }), createComment: () => element('#comment'),
    setText: (node, text) => { node.text = text }, setElementText: (node, text) => { node.text = text; node.children = [] },
    patchProp: (node, key, _, value) => { node.props[key] = value }, parentNode: node => node.parent,
    nextSibling: node => node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
    insertStaticContent: (content, parent, anchor) => { const node = element('#static'); node.text = content; insert(node, parent, anchor); return [node, node] },
  })
  const { descriptor } = compiler.parse(source(name))
  const script = compiler.compileScript(descriptor, { id: name })
  const template = compiler.compileTemplate({ source: descriptor.template.content, id: name,
    filename: `${name}.vue`, compilerOptions: { bindingMetadata: script.bindings } })
  assert.deepEqual(template.errors, [])
  const bindings = { vue, './api': api, '../host.js': host }
  const imports = code => code.replace(/import\s*\{([^}]+)\}\s*from\s*['"]([^'"]+)['"];?/g,
    (_, symbols, from) => `const {${symbols.replace(/\bas\b/g, ':')}} = bindings[${JSON.stringify(from)}];`)
  const setupCode = imports(script.content).replace(/import (\w+) from ['"].*?\.vue['"];?/g, (_, child) => `const ${child} = stub('${child}');`)
  const component = new Function('bindings', 'stub', 'window', 'ResizeObserver', setupCode.replace('export default', 'return'))(bindings, stub, viewport, sizes.noObserver ? undefined : Observer)
  component.render = new Function('bindings', imports(template.code).replace('export function render', 'return function render'))(bindings)
  let state
  const setup = component.setup
  component.setup = (props, context) => { state = setup(props, context); return state }
  const props = vue.shallowReactive({ pluginId: 'LabBackup', api: { get: async () => ({}) }, ...overrides })
  const app = renderer.createApp({ setup: () => () => vue.h(component, { ...props,
    onSave: payload => events.push(['save', payload]), onLayout: layout => events.push(['layout', layout]), onSwitch: () => events.push(['switch']) }) })
  for (const tag of new Set(descriptor.template.content.match(/(?<=<)V[A-Z]\w+/g))) app.component(tag, stub(tag))
  app.config.errorHandler = error => failures.push(error)
  const root = element('root')
  app.mount(root)
  const nodes = (node = root) => [node, ...node.children.flatMap(child => nodes(child))]
  const find = (tag, predicate = () => true) => nodes().find(node => node.tag === tag && predicate(node))
  const text = node => node ? (node.text || '') + node.children.map(text).join('') : ''
  const click = node => { assert.ok(node, 'control is mounted'); assert.ok(!node.props.disabled, 'control is enabled'); return node.props.onClick({ stopPropagation() {} }) }
  const button = label => find('VBtn', node => node.props['aria-label'] === label || text(node) === label)
  return { state, props, events, nodes, find, text, button, click, dimensions, observers, listeners,
    resize: () => { for (const observer of observers) observer.callback(); listeners.get('resize')?.() },
    unmount: () => { app.unmount(); assert.deepEqual(failures, []) } }
}

test('配置导航、单子标签、布局事件与主开关都通过真实模板接线', async () => {
  const view = mount('Config')
  try {
    assert.deepEqual(view.events[0], ['layout', { maxWidth: '76rem' }])
    assert.equal(view.find('div', node => node.props['aria-label'] === '子标签'), undefined)
    const toggle = view.find('VSwitch')
    assert.equal(toggle.props.label, undefined)
    assert.equal(view.text(view.find('span', node => node.props.id === toggle.props['aria-labelledby'])), '启用插件')
    view.click(view.button('查看详情'))
    assert.deepEqual(view.events.at(-1), ['switch'])
    const module = view.find('article', node => node.props['aria-label'] === '自动备份策略')
    for (const handler of [].concat(module.props.onKeydown)) handler({ key: 'Enter', preventDefault() {} })
    await settle()
    assert.equal(view.state.activeSub.value, 'basic')
    assert.equal(view.nodes().filter(node => node.tag === 'button').length, 2)
    assert.ok(view.button('运行一次'))
  } finally { view.unmount() }
})

test('草稿、保存回读、实例切换与运行中的重复点击不会误跑后端旧配置', async () => {
  const running = deferred(), posts = []
  const view = mount('Config', { initialConfig: { retention_count: 7 }, api: {
    get: async () => ({}), post: (path, payload) => { posts.push({ path, payload }); return running.promise },
  } })
  try {
    const { state } = view
    state.selectMain('settings')
    state.form.retention_count = 12
    state.secret.password = 'test-only'
    view.props.initialConfig = { retention_count: 8 }
    await settle()
    assert.equal(state.form.retention_count, 12)
    assert.equal(view.button('运行一次').parent.props.title, '请先保存配置')
    await state.runAutomaticBackup()
    view.click(view.button('保存配置'))
    const [event, saved] = view.events.at(-1)
    assert.equal(event, 'save')
    assert.deepEqual(Object.keys(saved).sort(), ['auto_backup_cron', 'auto_backup_enabled', 'auto_backup_scope', 'enabled', 'retention_count'])
    assert.equal(state.isDirty.value, true)
    assert.deepEqual(posts, [])
    view.props.initialConfig = saved
    await settle()
    assert.equal(state.isDirty.value, false)
    const pending = view.click(view.button('运行一次'))
    await state.runAutomaticBackup()
    assert.deepEqual(posts, [{ path: 'plugin/LabBackup/run', payload: {} }])
    running.resolve({ backup: { display_name: '合成备份' } })
    await pending
    assert.equal(state.runLoading.value, false)
    state.form.retention_count = 25
    view.props.pluginId = 'OtherBackup'
    view.props.initialConfig = { enabled: false, retention_count: 3 }
    await settle()
    assert.equal(state.form.retention_count, 3)
    assert.equal(state.secret.password, '')
    assert.match(state.runOnceDisabledReason.value, /启用插件/)
    view.props.initialConfig = { auto_backup_scope: Object.fromEntries(Object.keys(state.form.auto_backup_scope).map(key => [key, false])) }
    await settle()
    await state.runAutomaticBackup()
    assert.match(state.runOnceDisabledReason.value, /至少选择一项/)
    assert.equal(posts.length, 1)
  } finally { view.unmount() }
})

function sdk(apiClient, options = {}) {
  return { apiVersion: 1, hostVersion: 'test', context: { pluginId: 'LabSdk' }, capabilities: ['api'], api: apiClient,
    supports: cap => cap === 'ui.confirm' || cap === 'navigation.back', ...options }
}
test('清除独立口令须明确确认；取消、异常、旧实例回包均不写入', async () => {
  for (const choice of [false, 'yes', 'reject', 'switch', true]) {
    const decision = deferred(), posts = [], prompts = []
    const sdkApi = { get: async () => ({ configured: true }), post: async (...args) => { posts.push(args); return { configured: false } } }
    const view = mount('Config', { hostSdk: sdk(sdkApi, { ui: { confirm: prompt => { prompts.push(prompt); return decision.promise } } }) })
    try {
      view.state.selectMain('settings', 'advanced')
      await settle()
      const action = view.click(view.button('清除口令'))
      assert.equal(prompts.length, 1)
      if (choice === 'switch') { view.props.hostSdk = sdk(sdkApi, { context: { pluginId: 'Other' } }); await settle() }
      if (choice === 'reject') decision.reject(new Error('denied')); else decision.resolve(choice === 'switch' || choice)
      await action
      assert.equal(posts.length, choice === true ? 1 : 0)
      if (posts.length) assert.deepEqual(posts[0].slice(0, 2), ['plugin/LabSdk/encryption/secret', { action: 'clear' }])
    } finally { view.unmount() }
  }
})

test('已有空总览及日志在刷新中仍挂载，失败可关闭与重试，换实例才清旧数据', async () => {
  let reply = Promise.resolve({ backups: [], logs: [] })
  const view = mount('Page', { api: { get: () => reply } })
  try {
    await settle()
    assert.deepEqual(view.events[0], ['layout', { maxWidth: '84rem' }])
    const stats = view.find('section', node => node.props['aria-label'] === '备份统计')
    const waiting = deferred(); reply = waiting.promise
    const pending = view.state.refreshAll()
    await settle()
    assert.equal(view.find('section', node => node.props['aria-label'] === '备份统计'), stats)
    waiting.reject(new Error('实验错误'))
    await pending; await settle()
    assert.ok(view.find('VAlert'))
    assert.equal(view.find('section', node => node.props['aria-label'] === '备份统计'), stats)
    view.find('VAlert').props['onClick:close']()
    view.state.activeTab.value = 'logs'
    await settle()
    assert.equal(view.state.hasLoadedLogs.value, true)
    reply = Promise.resolve({ logs: [{ log_id: 'one' }] })
    await view.click(view.button('重试')); await settle()
    assert.equal(view.state.logsError.value, '')
    const next = deferred(); reply = next.promise
    view.props.pluginId = 'Other'
    await settle()
    assert.equal(view.state.hasLoadedOverview.value, false)
    assert.equal(view.state.hasLoadedLogs.value, false)
    assert.equal(view.state.logs.value.length, 0)
    next.resolve({ backups: [], logs: [] }); await settle()
  } finally { view.unmount() }
})

test('桌面按实高分页、缩小时夹紧页码，备份与日志整行直达单层明细，返回键消费最上层', async () => {
  const records = Array.from({ length: 23 }, (_, index) => ({ backup_id: `lab-${index}`, log_id: `log-${index}`, status: 'success', message: `日志 ${index}` }))
  let back, removed = false
  const view = mount('Page', { hostSdk: sdk({ get: async path => path.endsWith('/logs') ? { logs: records } : { backups: records } }, {
    navigation: { onBack: handler => { back = handler; return () => { removed = true } } },
  }) })
  try {
    await settle()
    assert.equal(view.state.visibleItems.value.length, 3)
    for (const [tab, dialog] of [['备份记录', 'backupDetailDialog'], ['运行日志', 'logDetailDialog']]) {
      view.click(view.find('VListItem', node => node.props.title === tab)); await settle()
      assert.equal(view.state.pageSize.value, 4)
      view.click(view.button('下一页')); await settle()
      assert.equal(view.state.visibleItems.value[0].backup_id, 'lab-4')
      const row = view.find('article')
      for (const handler of [].concat(row.props.onKeydown)) handler({ key: ' ', target: row, currentTarget: row, preventDefault() {} })
      await settle()
      assert.equal(view.state[dialog].value, true)
      assert.equal(view.nodes().filter(node => node.tag === 'VDialog').length, 1)
      assert.ok(view.find('dl'))
      assert.equal(back(), true); assert.equal(back(), false)
      view.state.changePage(99)
      view.dimensions.list = 540; view.resize(); await settle()
      assert.equal(view.state.pageNumber.value, 3)
      assert.equal(view.state.visibleItems.value.length, 3)
      view.dimensions.container = 760; view.dimensions.list = 216; view.resize(); await settle()
      assert.equal(view.state.pageSize.value, 10)
      view.dimensions.container = 1180; view.resize(); await settle()
    }
    for (const dialog of ['createDialog', 'restoreDialog', 'guideDialog']) {
      view.state[dialog].value = true
      assert.equal(back(), true)
      assert.equal(view.state[dialog].value, false)
    }
    view.state.restoreDialog.value = view.state.restoreSubmitting.value = true
    assert.equal(back(), true); assert.equal(view.state.restoreDialog.value, true)
    assert.equal(view.state.formatDate(new Date(2026, 0, 2, 3, 4, 5)), '2026-01-02 03:04:05')
    assert.equal(view.state.formatDate('invalid'), '—')
  } finally { view.unmount() }
  assert.ok(removed)
  assert.equal(view.observers.size + view.listeners.size, 0)
})

test('行内删除阻止冒泡并等待宿主确认，明细进入教程或预检不叠第二层', async () => {
  const writes = [], prompts = []
  let choice = false
  const client = {
    get: async path => {
      if (path.endsWith('/preview')) return { manifest: { backup_id: 'lab' }, online_restore_allowed: true }
      if (path.endsWith('/guide')) return { guide: '合成教程', checklist: '合成清单' }
      return { backups: [{ backup_id: 'lab', display_name: '样本' }], logs: [] }
    },
    post: async path => { writes.push(path); return {} },
  }
  const view = mount('Page', { hostSdk: sdk(client, { ui: { confirm: async prompt => { prompts.push(prompt); return choice } } }) })
  try {
    await settle()
    let stopped = 0
    const clickDelete = () => view.button('删除备份').props.onClick({ stopPropagation() { stopped++ } })
    await clickDelete()
    assert.equal(stopped, 1); assert.equal(prompts.length, 1)
    assert.deepEqual(writes, []); assert.equal(view.state.backupDetailDialog.value, false)
    for (const [action, dialog] of [['教程', 'guideDialog'], ['恢复预检', 'restoreDialog']]) {
      view.click(view.find('article', node => node.props.role === 'group')); await settle()
      const footerAction = view.find('VBtn', node => view.text(node) === action)
      await view.click(footerAction); await settle()
      assert.equal(view.state[dialog].value, true)
      assert.equal(view.state.backupDetailDialog.value, false)
      assert.equal(view.nodes().filter(node => node.tag === 'VDialog').length, 1)
      assert.equal(view.state.closeTopDialog(), true); await settle()
    }
    choice = true; await clickDelete()
    assert.deepEqual(writes, ['plugin/LabSdk/backups/lab/delete'])
  } finally { view.unmount() }
})

test('恢复选框按实际字段、容器、视口收折，不截断选择；窄屏与无观察器均可更新', async () => {
  for (const noObserver of [false, true]) {
    const ids = ['Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon']
    const view = mount('Page', { api: { get: async path => path.endsWith('/preview')
      ? { online_restore_allowed: true, manifest: { backup_id: 'lab', selected_plugin_ids: ids } } : { backups: [{ backup_id: 'lab' }] } } }, { noObserver })
    try {
      await settle(); await view.state.prepareRestore('lab'); view.state.restoreForm.pluginIds = [...ids]; await settle()
      for (const [field, container, viewport, visible] of [[321, 761, 761, 3], [320, 761, 761, 1], [480, 760, 1100, 1], [480, 1100, 760, 1]]) {
        Object.assign(view.dimensions, { field, container, viewport }); view.resize(); await settle()
        const names = view.nodes().filter(node => node.props.class === 'bc-selection-name')
        assert.deepEqual(names.map(node => node.props.title), ids.slice(0, visible))
        assert.equal(view.text(view.find('span', node => node.props.class === 'bc-selection-count')), `+${ids.length - visible}`)
        assert.deepEqual(view.state.restoreForm.pluginIds, ids)
      }
      const select = view.find('VSelect', node => node.props.label === '选择要恢复的插件')
      assert.ok('clearable' in select.props && !('chips' in select.props) && !('closable-chips' in select.props))
      select.props['onUpdate:modelValue']([]); await settle()
      assert.equal(view.state.hiddenCount.value, 0)
    } finally { view.unmount() }
    assert.equal(view.observers.size + view.listeners.size, 0)
  }
})

test('App 透传详情 layout，仅用 Config layout 改内嵌宽度；配置返回不会重挂详情', async () => {
  let back
  const view = mount('AppPage', { sourcePluginId: 'BackupCenter', hostSdk: sdk({ get: async () => ({}), put: async () => ({}) }, {
    navigation: { onBack: fn => { back = fn; return () => {} } },
  }) })
  try {
    const page = view.find('Page')
    page.props.onLayout({ maxWidth: '84rem' }); await page.props.onSwitch(); await settle()
    assert.deepEqual(view.events, [['layout', { maxWidth: '84rem' }]])
    const config = view.find('Config')
    assert.equal(config.props['source-plugin-id'], 'BackupCenter')
    assert.equal(view.find('VDialog').props['max-width'], '76rem')
    config.props.onLayout({ maxWidth: '72rem' }); await settle()
    assert.equal(view.find('VDialog').props['max-width'], '72rem')
    assert.equal(back(), true); await settle()
    assert.equal(view.find('VDialog'), undefined)
    await page.props.onSwitch(); await settle()
    await view.find('Config').props.onSave({ enabled: true }); await settle()
    assert.equal(view.find('Page'), page)
    assert.equal(page.props['refresh-key'], 1)
  } finally { view.unmount() }
})

test('同源顶栏、侧栏、响应式例外和五个二级弹窗保留完整可访问合同', () => {
  for (const name of ['Config', 'Page']) {
    const { descriptor } = compiler.parse(source(name))
    const markup = descriptor.template.content, css = descriptor.styles[0].content
    assert.ok(descriptor.styles[0].scoped)
    assert.match(markup, /<VToolbar density="comfortable" height="64"/)
    const nav = markup.match(/<nav\b[\s\S]*?<\/nav>/)[0]
    assert.match(nav, /<VList density="compact"/)
    assert.doesNotMatch(nav, /#append|VBadge|VChip|\bdot\b/)
    assert.doesNotMatch(markup, /type="info"|persistent-hint/)
    assert.match(css, /container: bc-ui \/ inline-size/)
    for (const breakpoint of ['@container bc-ui (max-width: 760px)', '@media (max-width: 760px)', '@media (max-height: 800px)']) {
      assert.match(css.split(breakpoint)[1].split(/\n@/)[0], /overflow-y: auto/)
    }
    for (const [tag] of markup.matchAll(/<VBtn\b[^>]*>/g)) {
      assert.match(tag, /\bvariant="(?:flat|tonal|text|outlined)"/)
      if (/\sicon="/.test(tag)) { assert.match(tag, /\btitle="/); assert.match(tag, /\baria-label="/) }
    }
  }
  const dialogs = [...source('Page').matchAll(/<VDialog v-model="(\w+)"[\s\S]*?<\/VDialog>/g)]
  assert.equal(dialogs.length, 5)
  for (const [dialog] of dialogs) assert.match(dialog, /<VBtn (?=[^>]*icon="mdi-close")(?=[^>]*variant="text")(?=[^>]*size="small")/)
})

for (const [first] of scopedActions) {
  for (const [second, secondLoading] of scopedActions) {
    if (first === second) continue
    for (const failFirst of [false, true]) {
      test(`跨动作 loading 归属：${first} ${failFirst ? '失败' : '成功'}不能清除 ${second}`, async () => {
        const requests = [], downloads = []
        const client = {
          get: path => {
            if (path.endsWith('/overview')) return Promise.resolve({ backups: [{ backup_id: 'lab', display_name: '样本' }] })
            if (path.endsWith('/logs')) return Promise.resolve({ logs: [] })
            const pending = deferred()
            requests.push({ ...pending, path })
            return pending.promise
          },
          post: path => {
            const pending = deferred()
            requests.push({ ...pending, path })
            return pending.promise
          },
        }
        const originalDocument = globalThis.document
        globalThis.document = {
          body: { appendChild() {} },
          createElement: () => ({ click() { downloads.push(this.download) }, remove() {} }),
        }
        const view = mount('Page', { hostSdk: sdk(client, { ui: { confirm: async () => true } }) })
        const result = request => request.path.endsWith('/export') ? new Blob(['synthetic ZIP'])
          : { backup_id: 'lab', verified_files: [], guide: '教程', checklist: '清单' }
        try {
          await settle()
          view.state.createForm.pluginId = 'DemoPlugin'
          view.state.createForm.pluginSelection.configuration = true
          const earlier = view.state[first]('lab')
          await settle()
          const later = view.state[second]('lab')
          await settle()
          assert.equal(requests.length, 2)
          assert.equal(view.state.actionLoading.value, secondLoading)
          if (failFirst) requests[0].reject(new Error('earlier failed'))
          else requests[0].resolve(result(requests[0]))
          await earlier
          assert.equal(view.state.actionLoading.value, secondLoading)
          requests[1].resolve(result(requests[1]))
          await later
          assert.equal(view.state.actionLoading.value, '')
          if (second === 'exportBackup' || first === 'exportBackup' && !failFirst) assert.deepEqual(downloads, ['样本.zip'])
        } finally {
          view.unmount()
          if (originalDocument === undefined) delete globalThis.document
          else globalThis.document = originalDocument
        }
      })
    }
  }
}

test('同动作旧回包及预检结束也不能清除当前新动作 loading', async () => {
  const requests = []
  const client = { get: path => {
    if (path.endsWith('/overview')) return Promise.resolve({ backups: [{ backup_id: 'lab' }] })
    if (path.endsWith('/logs')) return Promise.resolve({ logs: [] })
    const pending = deferred()
    requests.push({ ...pending, path })
    return pending.promise
  } }
  const view = mount('Page', { api: client })
  try {
    await settle()
    const first = view.state.verifyBackup('lab'), second = view.state.verifyBackup('lab')
    requests[0].resolve({ verified_files: [] })
    await first
    assert.equal(view.state.actionLoading.value, 'verify:lab')
    requests[1].resolve({ verified_files: [] })
    await second
    const preview = view.state.prepareRestore('lab'), guide = view.state.showGuide('lab')
    requests[2].resolve({ manifest: { backup_id: 'lab' }, online_restore_allowed: true })
    await preview
    assert.equal(view.state.actionLoading.value, 'guide:lab')
    requests[3].resolve({ guide: '教程', checklist: '清单' })
    await guide
    assert.equal(view.state.actionLoading.value, '')
  } finally { view.unmount() }
})
