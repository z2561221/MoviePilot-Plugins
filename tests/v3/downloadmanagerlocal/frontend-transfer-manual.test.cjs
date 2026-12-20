const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { createRequire } = require('node:module')

const frontend = resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const requireFrontend = createRequire(resolve(frontend, 'package.json'))
const vue = requireFrontend('vue')
const compiler = requireFrontend('vue/compiler-sfc')
const helpers = requireFrontend('./src/components/api.js')
const statusHelpers = requireFrontend('./src/components/overviewStatus.js')
const source = readFileSync(resolve(frontend, 'src/components/Config.vue'), 'utf8')
const settle = async () => { await vue.nextTick(); await new Promise(resolve => setImmediate(resolve)); await vue.nextTick() }
const saved = () => ({ enabled: true, transfer_enabled: true, fromdownloader: 'source', todownloader: 'target', fromtorrentpath: '/mock/torrents', notify: false })
const status = (state = 'idle', extra = {}) => ({ state, task_id: state === 'idle' ? '' : 'mock-task', plugin_enabled: true, transfer_enabled: true, ready: true, message: '', ...extra })
const deferred = () => { let resolve, reject; const promise = new Promise((yes, no) => { resolve = yes; reject = no }); return { promise, resolve, reject } }

function fixture(options = {}) {
  const reads = [], writes = [], timers = new Map(), errors = []
  let timerId = 0
  const client = {
    async get(path) {
      reads.push(path)
      if (options.get) {
        const response = options.get(path)
        if (response !== undefined) return response
      }
      if (path === 'user/current') return { is_active: true, is_superuser: options.admin !== false }
      if (path.endsWith('/transfer/status')) return status()
      if (path.endsWith('/overview')) return { cards: {}, modules: [] }
      if (path.endsWith('/downloaders') || path.endsWith('/sites')) return []
      return options.stored || saved()
    },
    async post(path, body, requestOptions) {
      writes.push({ path, body, requestOptions })
      return options.post ? options.post(path, body) : { success: true, message: '已受理', data: status('queued', { message: '已受理，等待执行' }) }
    },
    async put(path, body) {
      writes.push({ path, body, method: 'put' })
      return options.put ? options.put(path, body) : { success: true }
    },
  }
  const input = source.replace('defineExpose({ handleBack, refresh: loadConfigResources })',
    'defineExpose({ handleBack, refresh: loadConfigResources, form, activeMain, activeSub, runTransferOnce, loadTransferStatus, transferStatus, transferSubmitting, transferDraftDirty, transferRunDisabledReason, saveConfig, savedDraft, savedTransferDraft, paneRevision, runIYUUOnce, iyuuRunDisabledReason, iyuuMessage, iyuuProblem })')
  const descriptor = compiler.parse(input).descriptor
  const script = compiler.compileScript(descriptor, { id: 'transfer-manual-test', inlineTemplate: true }).content
    .replace(/import\s*\{([\s\S]*?)\}\s*from\s*["']vue["'];?/g, (_match, names) => `const { ${names.replace(/\bas\b/g, ':')} } = vue`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/api['"];?/g, (_match, names) => `const { ${names} } = helpers`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/overviewStatus['"];?/g, (_match, names) => `const { ${names} } = statusHelpers`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/transferSettings['"];?/g, (_match, names) => `const { ${names} } = transferSettings`)
    .replace(/import (\w+) from ['"]\.\/(\w+)\.vue['"];?/g, (_match, local) => `const ${local} = emptyComponent`)
    .replace(/^import ['"]\.\/[^'"]+\.css['"];?$/gm, '')
    .replace('export default', 'return')
  const emptyComponent = { render: () => null }
  const component = new Function('vue', 'helpers', 'statusHelpers', 'transferSettings', 'emptyComponent', script)(
    vue, helpers, statusHelpers, { takeModuleSettingsRequest: () => 'transfer' }, emptyComponent)
  const element = type => ({ type, props: {}, children: [], parent: null, style: {} })
  const renderer = vue.createRenderer({
    createElement: element, createText: text => ({ ...element('#text'), text }), createComment: text => ({ ...element('#comment'), text }),
    insert(node, parent, anchor) {
      if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1)
      const index = anchor ? parent.children.indexOf(anchor) : -1
      parent.children.splice(index < 0 ? parent.children.length : index, 0, node)
      node.parent = parent
    },
    remove(node) { if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1) },
    setText(node, text) { node.text = text }, setElementText(node, text) { node.text = text; node.children = [] },
    patchProp(node, key, _old, value) { node.props[key] = value; if (key === 'style' && value) Object.assign(node.style, value) },
    parentNode: node => node.parent, nextSibling: node => node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
  })
  const container = element('root'), instance = vue.ref(null)
  const props = vue.reactive({ api: client, pluginId: 'InstanceA', initialConfig: options.initialConfig || options.stored || saved() })
  const app = renderer.createApp({ render: () => vue.h(component, { ...props, ref: instance }) })
  for (const name of new Set([...source.matchAll(/<(V\w+)\b/g)].map(match => match[1]))) {
    app.component(name, { inheritAttrs: false, setup: (_props, { attrs, slots }) => () => vue.h(name, attrs,
      name === 'VDialog' && !attrs.modelValue ? [] : Object.values(slots).flatMap(slot => slot())) })
  }
  const previous = { document: global.document, setInterval: global.setInterval, clearInterval: global.clearInterval }
  global.document = { visibilityState: 'visible', addEventListener() {}, removeEventListener() {} }
  global.setInterval = callback => { timers.set(++timerId, callback); return timerId }
  global.clearInterval = id => timers.delete(id)
  app.config.warnHandler = () => {}
  app.config.errorHandler = error => errors.push(error)
  app.mount(container)
  const all = (predicate, node = container) => [...(predicate(node) ? [node] : []), ...node.children.flatMap(child => all(predicate, child))]
  const text = (node = container) => node.type === '#comment' ? '' : String(node.text || '') + node.children.map(text).join('')
  const runButton = () => all(node => node.type === 'VBtn' && text(node) === '运行一次')[0]
  return { props, reads, writes, timers, errors, all, text, runButton, get vm() { return instance.value },
    close() { app.unmount(); Object.assign(global, previous) } }
}

test('actual template keeps run action in heading and two aligned switch rows in one group', async () => {
  const view = fixture()
  try {
    await settle()
    const button = view.runButton()
    assert(button.parent.props.class.includes('dm-transfer-heading'))
    assert.equal(button.props.size, 'small')
    assert.equal(button.props.variant, 'tonal')
    assert.equal(button.props.disabled, false)
    const rows = view.all(node => node.props.class === 'dm-switch-row' && /启用转移做种|发送结果通知/.test(view.text(node)))
    assert.equal(rows.length, 2)
    assert.equal(rows[0].parent, rows[1].parent)
    assert(rows.every(row => row.children.length === 2 && row.children[1].type === 'VSwitch'))
    assert.equal(view.all(node => node.type === 'VSwitch' && /-onlyonce$/.test(node.props['aria-labelledby'] || '')).length, 0)
    assert.equal(view.all(node => node.props.class === 'dm-transfer-status-row').length, 0)
    assert.equal(view.errors.length, 0)
  } finally { view.close() }
})

test('draft enabled switch never claims runtime enabled and transfer drafts disable running', async () => {
  const view = fixture({ get: path => path.endsWith('/transfer/status') ? status('disabled', { ready: false, transfer_enabled: false }) : undefined,
    stored: { ...saved(), transfer_enabled: false } })
  try {
    await settle()
    view.vm.form.transfer_enabled = true
    await settle()
    assert.equal(view.vm.transferStatus.transfer_enabled, false)
    assert(view.text().includes('草稿未保存'))
    assert(view.runButton().props.disabled)
    await view.vm.runTransferOnce()
    assert.equal(view.writes.length, 0)
  } finally { view.close() }
})

test('all transfer and shared postprocess drafts block but unrelated module drafts remain untouched', async () => {
  const view = fixture()
  try {
    await settle()
    for (const field of ['fromdownloader', 'notify', 'deletesource', 'rename_enabled', 'tag_enabled', 'seed_autostart', 'onlyonce']) {
      const before = view.vm.form[field]
      view.vm.form[field] = typeof before === 'boolean' ? !before : 'changed'
      await settle()
      assert(view.runButton().props.disabled, field)
      await view.vm.runTransferOnce()
      assert.equal(view.writes.length, 0, field)
      view.vm.form[field] = before
    }
    view.vm.form.iyuu_enabled = true
    view.vm.form.auto_delete_enabled = true
    await settle()
    assert.equal(view.runButton().props.disabled, false)
    await view.vm.runTransferOnce()
    assert.equal(view.writes.length, 1)
    assert.deepEqual(view.writes[0].body, {})
    assert.equal(view.writes[0].path, 'plugin/InstanceA/transfer/run')
    assert.equal(view.vm.form.iyuu_enabled, true)
    assert.equal(view.vm.form.auto_delete_enabled, true)
    assert(view.text().includes('等待执行'))
    assert(!view.text().includes('运行完成'))
  } finally { view.close() }
})

test('repeated clicks share in-flight guard and queued status is polled only while visible', async () => {
  const pending = deferred()
  const view = fixture({ post: () => pending.promise })
  try {
    await settle()
    const first = view.vm.runTransferOnce()
    await settle()
    assert.equal(view.runButton().props.loading, true)
    assert.equal(view.runButton().props.disabled, true)
    await view.vm.runTransferOnce()
    assert.equal(view.writes.length, 1)
    pending.resolve({ success: true, message: '已受理', data: status('queued', { message: '等待执行' }) })
    await first
    await settle()
    assert.equal(view.runButton().props.disabled, true)
    assert.equal(view.timers.size, 1)
    await view.vm.loadTransferStatus()
    assert.equal(view.vm.transferStatus.state, 'idle')
    assert.equal(view.timers.size, 0)
    assert.equal(view.runButton().props.disabled, false)
    view.vm.activeMain = 'overview'
    await settle()
    assert.equal(view.timers.size, 0)
  } finally { view.close() }
})

test('management denied and malformed or failed state reads fail closed', async () => {
  for (const options of [{ admin: false }, { get: path => path.endsWith('/transfer/status') ? {} : undefined },
    { get: path => path.endsWith('/transfer/status') ? Promise.reject(new Error('offline')) : undefined }]) {
    const view = fixture(options)
    try {
      await settle()
      assert(view.runButton().props.disabled)
      await view.vm.runTransferOnce()
      assert.equal(view.writes.length, 0)
    } finally { view.close() }
  }
})

test('business and network failures are inline even when notification is disabled', async () => {
  for (const failure of [{ success: false, message: '任务已在运行', data: null }, new Error('mock offline')]) {
    const view = fixture({ post: () => failure instanceof Error ? Promise.reject(failure) : failure })
    try {
      await settle()
      assert.equal(view.vm.form.notify, false)
      await view.vm.runTransferOnce()
      await settle()
      assert(view.text().includes(failure.message))
      assert.equal(view.runButton().props.loading, false)
      assert.equal(view.writes.length, 1)
    } finally { view.close() }
  }
})

test('instance and API switches discard stale success, failure, and final loading writes', async () => {
  for (const change of ['pluginId', 'api']) {
    for (const outcome of ['success', 'failure']) {
      const old = deferred(), current = deferred()
      let requests = 0
      const view = fixture({ post: () => ++requests === 1 ? old.promise : current.promise })
      try {
        await settle()
        const previous = view.vm.runTransferOnce()
        if (change === 'pluginId') view.props.pluginId = 'InstanceB'
        else view.props.api = { ...view.props.api }
        await settle()
        const next = view.vm.runTransferOnce()
        assert.equal(view.vm.transferSubmitting, true)
        if (outcome === 'success') old.resolve({ success: true, message: 'old accepted', data: status('queued', { message: 'old accepted' }) })
        else old.reject(new Error('old failure'))
        await previous
        await settle()
        assert.equal(view.vm.transferSubmitting, true)
        assert(!view.text().includes('old accepted'))
        assert(!view.text().includes('old failure'))
        current.resolve({ success: true, message: 'new accepted', data: status('queued', { message: 'new accepted' }) })
        await next
        assert.equal(view.vm.transferSubmitting, false)
        assert.equal(view.vm.transferStatus.message, 'new accepted')
      } finally { view.close() }
    }
  }
})

test('host config refresh reloads visible transfer status and discards stale state', async () => {
  const stale = deferred()
  const previous = status('queued', { message: '旧任务等待执行' })
  const current = status('idle', { message: '已核验新配置' })
  let statusReads = 0
  const view = fixture({ get: path => {
    if (!path.endsWith('/transfer/status')) return undefined
    return ++statusReads === 1 ? stale.promise : current
  } })
  try {
    await settle()
    assert.equal(statusReads, 1)
    assert.equal(view.runButton().props.disabled, true)
    view.props.initialConfig = { ...saved(), iyuu_enabled: true }
    await settle()
    assert.equal(statusReads, 2)
    assert.equal(view.vm.form.iyuu_enabled, true)
    assert.equal(view.vm.transferStatus.message, current.message)
    assert.equal(view.runButton().props.disabled, false)
    stale.resolve(previous)
    await settle()
    assert.equal(view.vm.transferStatus.message, current.message)
    assert.equal(view.runButton().props.disabled, false)
    assert.equal(view.timers.size, 0)
    assert.equal(view.writes.length, 0)
  } finally { view.close() }
})

test('unmount closes response write window and polling timers', async () => {
  const pending = deferred(), view = fixture({ post: () => pending.promise })
  await settle()
  const instance = view.vm, request = instance.runTransferOnce()
  view.close()
  pending.resolve({ success: true, message: 'late accepted', data: status('queued') })
  await request
  assert.equal(instance.transferStatus.state, 'idle')
  assert.equal(view.timers.size, 0)
})

test('late host configuration preserves edited fields and the upload pane draft owner', async () => {
  const view = fixture()
  try {
    await settle()
    view.vm.form.delay_minutes = 41
    view.vm.form.upload_limit_site_rules = { local: { limit_kib: 25 } }
    const revision = view.vm.paneRevision
    view.props.initialConfig = { ...saved(), delay_minutes: 30, notify: true }
    await settle()
    assert.equal(view.vm.form.delay_minutes, 41)
    assert.equal(view.vm.form.notify, true)
    assert.deepEqual(view.vm.form.upload_limit_site_rules, { local: { limit_kib: 25 } })
    assert.equal(view.vm.paneRevision, revision)
    assert.equal(view.vm.savedDraft.delay_minutes, 30)
  } finally { view.close() }
})

test('confirmed save with failed readback cannot turn an untouched field into a rollback edit', async () => {
  let stored = { ...saved(), notify: true }, configReads = 0
  const view = fixture({ get: path => {
    if (path !== 'plugin/InstanceA') return undefined
    if (++configReads === 3) throw new Error('readback unavailable')
    return { ...stored }
  }, put: (_path, body) => { stored = { ...body }; return { success: true } } })
  try {
    await settle()
    view.vm.form.delay_minutes = 41
    await view.vm.saveConfig()
    assert.equal(stored.delay_minutes, 41)
    assert.equal(stored.notify, true)
    view.vm.form.delay_minutes = 42
    await view.vm.saveConfig()
    assert.equal(stored.notify, true)
    assert.equal(stored.delay_minutes, 42)
  } finally { view.close() }
})

test('IYUU run requires selected downloaders and rejects the cancelling state', async () => {
  for (const [downloaders, taskStatus] of [[[], 'idle'], [['QB'], 'cancelling']]) {
    const config = { ...saved(), iyuu_enabled: true, iyuu_token: 'mock-token', iyuu_downloaders: downloaders }
    const view = fixture({ stored: config, get: path => path.endsWith('/reseed/status') ? { status: taskStatus } : undefined })
    try { await settle(); await view.vm.runIYUUOnce(); assert.equal(view.writes.length, 0) }
    finally { view.close() }
  }
})

test('IYUU run uses the dedicated request and never writes a whole configuration', async () => {
  const config = { ...saved(), iyuu_enabled: true, iyuu_token: 'mock-token', iyuu_downloaders: ['QB'] }
  const view = fixture({ stored: config,
    get: path => path.endsWith('/reseed/status') ? { status: 'idle' } : undefined,
    post: () => ({ success: true, message: '已受理', data: { task_id: 'mock-reseed', status: 'queued' } }) })
  try {
    await settle(); await view.vm.runIYUUOnce()
    assert.equal(view.writes.length, 1)
    assert.equal(view.writes[0].path, 'plugin/InstanceA/reseed/run')
    assert.deepEqual(view.writes[0].body, {})
    assert.notEqual(view.writes[0].method, 'put')
    assert.equal(view.vm.iyuuProblem, false)
  } finally { view.close() }
})
