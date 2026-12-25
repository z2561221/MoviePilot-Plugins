const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { createRequire } = require('node:module')

const frontend = resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const load = createRequire(resolve(frontend, 'package.json'))
const vue = load('vue'), compiler = load('vue/compiler-sfc')
const api = load('./src/components/api.js')
const historyPagination = load('./src/components/historyPagination.js')
const historyTime = load('./src/components/historyTime.js')
const overviewStatus = load('./src/components/overviewStatus.js')
const transferSettings = load('./src/components/transferSettings.js')
const source = readFileSync(resolve(frontend, 'src/components/Page.vue'), 'utf8')
const settle = async () => { await vue.nextTick(); await new Promise(resolve => setImmediate(resolve)); await vue.nextTick() }

function fixture(get) {
  const strippedSource = source
    .replace(/<template>[\s\S]*?<\/template>/, '<template><div /></template>')
    .replace(/defineExpose\(\{[^}]*\}\)/,
      'defineExpose({ selectTab, syncOverviewAutoRefresh, refreshVisibleOverview, activeTab })')
  const descriptor = compiler.parse(strippedSource).descriptor
  const script = compiler.compileScript(descriptor, { id: 'b3-page', inlineTemplate: true }).content
    .replace(/import\s*\{([\s\S]*?)\}\s*from\s*["']vue["'];?/g, (_match, names) => 'const { ' + names.replace(/\bas\b/g, ':') + ' } = vue')
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/api['"];?/g, (_match, names) => 'const { ' + names + ' } = api')
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/historyPagination['"];?/g, (_match, names) => 'const { ' + names + ' } = historyPagination')
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/historyTime['"];?/g, (_match, names) => 'const { ' + names + ' } = historyTime')
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/overviewStatus['"];?/g, (_match, names) => 'const { ' + names + ' } = overviewStatus')
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/transferSettings['"];?/g, (_match, names) => 'const { ' + names + ' } = transferSettings')
    .replace(/import (\w+) from ['"]\.\/(\w+)\.vue['"];?/g, (_match, name) => 'const ' + name + ' = emptyComponent')
    .replace(/^import ['"]\.\/[^'"]+\.css['"];?$/gm, '').replace('export default', 'return')
  const component = new Function('vue', 'api', 'historyPagination', 'historyTime', 'overviewStatus', 'transferSettings', 'emptyComponent', script)(
    vue, api, historyPagination, historyTime, overviewStatus, transferSettings, { render: () => null })
  const renderer = vue.createRenderer({ createElement: () => ({}), createText: () => ({}), createComment: () => ({}),
    insert() {}, remove() {}, setText() {}, setElementText() {}, patchProp() {}, parentNode: () => null, nextSibling: () => null })
  const timers = new Map(), reads = []
  let nextTimer = 0
  const previous = { document: global.document, window: global.window }
  global.document = { visibilityState: 'visible', addEventListener() {}, removeEventListener() {} }
  global.window = { setInterval: callback => { timers.set(++nextTimer, callback); return nextTimer }, clearInterval: id => timers.delete(id) }
  const instance = vue.ref(null)
  const client = { async get(path) {
    reads.push(path)
    if (path === 'user/current') return { is_active: true, is_superuser: true }
    return get(path)
  } }
  const app = renderer.createApp({ render: () => vue.h(component, { api: client, ref: instance }) })
  app.config.warnHandler = () => {}
  app.mount({})
  return { get vm() { return instance.value }, reads, timers, unmount: () => app.unmount(), restore: () => Object.assign(global, previous) }
}

test('late selectTab completion cannot restart polling after Page unmount', async () => {
  let finish, overviewReads = 0
  const pending = new Promise(resolve => { finish = resolve })
  const view = fixture(() => ++overviewReads === 1 ? { cards: {}, modules: [] } : pending)
  try {
    await settle()
    const vm = view.vm, selection = vm.selectTab('overview')
    view.unmount()
    assert.equal(view.timers.size, 0)
    finish({ cards: {}, modules: [] })
    await selection
    assert.equal(view.timers.size, 0)
    const reads = view.reads.length
    vm.syncOverviewAutoRefresh({ refresh: true })
    await vm.refreshVisibleOverview()
    await vm.selectTab('overview')
    assert.equal(view.timers.size, 0)
    assert.equal(view.reads.length, reads)
  } finally { view.restore() }
})
