const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const { createRequire } = require('node:module')

const root = path.resolve(__dirname, '../../../plugins.v3/doubancenter')
const requirePlugin = createRequire(path.join(root, 'package.json'))
const vue = requirePlugin('vue')
const compiler = requirePlugin('vue/compiler-sfc')
const ok = data => ({ success: true, message: '', data })
const tick = async () => { for (let i = 0; i < 5; i++) { await Promise.resolve(); await vue.nextTick() } }
const source = name => fs.readFileSync(path.join(root, 'src/components', name), 'utf8')

// Compile production templates, preserving setup state and lifecycle hooks.
async function fixture(file, input = {}, dimensions = {}) {
  const world = { field: 500, container: 1200, viewport: 1400, ...dimensions }
  const listeners = new Map(), observers = [], cache = new Map(), states = new Map()
  const browser = { get innerWidth() { return world.viewport },
    addEventListener: (name, fn) => listeners.set(fn, name),
    removeEventListener: (_name, fn) => listeners.delete(fn) }
  const context = vm.createContext({ console, URL, URLSearchParams, AbortController, setTimeout, clearTimeout,
    window: browser, ResizeObserver: class {
      constructor(callback) { this.callback = callback; this.targets = []; observers.push(this) }
      observe(target) { this.targets.push(target) }
      disconnect() { this.targets = [] }
    } })
  const vueModule = new vm.SyntheticModule(Object.keys(vue), function () {
    for (const [key, value] of Object.entries(vue)) this.setExport(key, value)
  }, { context })
  function load(filePath) {
    if (cache.has(filePath)) return cache.get(filePath)
    let code = fs.readFileSync(filePath, 'utf8')
    if (filePath.endsWith('.vue')) {
      const parsed = compiler.parse(code, { filename: filePath })
      assert.deepEqual(parsed.errors, [])
      const script = compiler.compileScript(parsed.descriptor, { id: 'ui2', genDefaultAs: '__component' })
      const template = compiler.compileTemplate({ source: parsed.descriptor.template.content, filename: filePath,
        id: 'ui2', compilerOptions: { bindingMetadata: script.bindings } })
      assert.deepEqual(template.errors, [])
      code = script.content + '\n' + template.code.replace('export function render', 'function render')
        + '\n__component.render = render; export default __component'
    }
    const module = new vm.SourceTextModule(code, { context, identifier: filePath })
    cache.set(filePath, module)
    return module
  }
  const entry = load(path.join(root, 'src/components', file))
  await entry.link((name, parent) => {
      if (name === 'vue') return vueModule
      let target = path.resolve(path.dirname(parent.identifier), name)
      if (!path.extname(target)) target += '.js'
    return load(target)
  })
  await entry.evaluate()
  for (const [name, module] of cache) {
    if (!name.endsWith('.vue')) continue
    const component = module.namespace.default, setup = component.setup
    component.setup = (props, ctx) => {
      const state = setup(props, ctx)
      states.set(path.basename(name), vue.proxyRefs(state))
      return state
    }
  }
  function element(type) {
    return { type, props: {}, style: {}, children: [], parent: null,
      getBoundingClientRect: () => ({ width: type === 'field' ? world.field : world.container }),
      querySelector: () => element('field'), closest: () => element('container') }
  }
  const renderer = vue.createRenderer({
    createElement: element, createText: text => ({ ...element('#text'), text }),
    createComment: text => ({ ...element('#comment'), text }),
    insert(node, parent, anchor) {
      if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1)
      const index = anchor ? parent.children.indexOf(anchor) : -1
      parent.children.splice(index < 0 ? parent.children.length : index, 0, node); node.parent = parent
    },
    remove(node) { if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1); node.parent = null },
    setText(node, text) { node.text = text }, setElementText(node, text) { node.text = text; node.children = [] },
    patchProp(node, key, _old, value) { node.props[key] = value },
    parentNode: node => node.parent, nextSibling: node => node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
  })
  const props = vue.reactive({ pluginId: 'Clone', initialConfig: { enabled: false },
    api: { get: async url => ok(url.endsWith('/permissions') ? { can_manage: true } : {}) }, ...input })
  const events = [], errors = [], warnings = [], container = element('root')
  const app = renderer.createApp({ render: () => vue.h(entry.namespace.default, { ...props, onLayout: value => events.push(value) }) })
  app.config.errorHandler = error => errors.push(error)
  app.config.warnHandler = message => warnings.push(message)
  for (const name of ['VCard', 'VCardItem', 'VCardTitle', 'VCardSubtitle', 'VCardText', 'VCardActions', 'VToolbar',
    'VSpacer', 'VIcon', 'VSwitch', 'VBtn', 'VDivider', 'VProgressLinear', 'VList', 'VListItem',
    'VListItemTitle', 'VRow', 'VCol', 'VTextField', 'VTextarea', 'VCronField', 'VCheckbox',
    'VChip', 'VAlert', 'VTooltip', 'VSnackbar', 'VCombobox', 'VAvatar', 'VImg']) {
    app.component(name, { inheritAttrs: false, setup(_props, { attrs, slots }) {
      return () => vue.h(name, attrs, Object.values(slots).flatMap(slot => slot({})))
    } })
  }
  app.component('VDialog', { setup(_props, { attrs, slots }) { return () => vue.h('VDialog', attrs, attrs.modelValue ? slots.default?.() : []) } })
  app.component('VMenu', { setup(_props, { slots }) { return () => vue.h('VMenu', {}, slots.activator?.({ props: {} })) } })
  app.component('VSelect', { setup(_props, { attrs, slots }) {
    return () => vue.h('VSelect', attrs, (Array.isArray(attrs.modelValue) ? attrs.modelValue : []).flatMap((value, index) =>
      slots.selection?.({ item: { title: value }, index }) || []))
  } })
  app.mount(container)
  await tick()
  const all = (predicate, node = container) => [...(predicate(node) ? [node] : []), ...node.children.flatMap(child => all(predicate, child))]
  const byClass = name => all(node => (node.props.class || '').split(' ').includes(name))
  return { props, events, errors, warnings, states, all, byClass, world, observers, listeners,
    state: states.get(file), resize() { observers.forEach(observer => observer.targets.length && observer.callback([])); listeners.forEach((_name, fn) => fn()) },
    close() { app.unmount(); assert.deepEqual(errors, []); assert.deepEqual(warnings, []) } }
}

test('Config/Page emit standard widths; thin entries use aligned toolbars and 2px slots', async () => {
  for (const [file, width] of [['Config.vue', '76rem'], ['Page.vue', '84rem']]) {
    const f = await fixture(file)
    try {
      assert.equal(f.events[0].maxWidth, width)
      const toolbar = f.all(node => node.type === 'VToolbar')[0]
      assert.equal(toolbar.props.height, '64'); assert.equal(toolbar.props.density, 'comfortable')
      assert.equal(f.byClass('dc-progress-slot').length, 1)
      assert.ok(source(file).split(/\r?\n/).filter(Boolean).length < (file === 'Config.vue' ? 150 : 130))
      assert.doesNotMatch(source(file), /VAvatar|VCardSubtitle/)
    } finally { f.close() }
  }
})

test('App top switch has independent unique label; sidebar and single-tab navigation stay compact', async () => {
  const a = await fixture('Config.vue'), b = await fixture('Config.vue')
  try {
    const control = a.byClass('dc-toolbar-switch')[0]
    assert.equal(control.props.label, undefined)
    assert.equal(control.props.density, 'compact')
    assert.equal(a.byClass('dc-toolbar-switch-label')[0].props.id, control.props['aria-labelledby'])
    // Vue IDs are unique within a host app; the production control always uses useId.
    assert.match(source('Config.vue'), /const controlId = useId\(\)/)
    const content = a.byClass('dc-content')[0]
    const dividers = () => content.children.filter(node => node.type === 'VDivider').length
    assert.equal(a.byClass('dc-subtabs').length, 0); assert.equal(dividers(), 0)
    a.state.config.selectMain('rank'); await tick()
    assert.equal(a.byClass('dc-subtabs')[0].props.role, 'group'); assert.equal(dividers(), 1)
    a.state.config.selectMain('dashboard'); await tick()
    assert.equal(a.state.config.activeSub, 'view')
    assert.equal(a.byClass('dc-subtabs').length, 0); assert.equal(dividers(), 0)
    assert.doesNotMatch(source('Config.vue'), /mdi-circle|status-dot|nav-dot/)
    assert.equal(a.all(node => node.props.title === '查看详情').length, 1)
    a.props.show_switch = false; await tick()
    assert.equal(a.all(node => node.props.title === '查看详情').length, 0)
  } finally { a.close(); b.close() }
})

test('four overview cards navigate by click, Enter and Space to their real settings', async () => {
  const f = await fixture('Config.vue')
  try {
    const targets = [['rank', 'list'], ['rank', 'basic'], ['rank', 'filter'], ['folio', 'sync']]
    assert.equal(f.byClass('dc-stat').length, 4)
    for (const [index, node] of f.byClass('dc-stat').entries()) {
      assert.equal(node.props.role, 'button'); assert.equal(node.props.tabindex, '0')
      for (const action of [() => node.props.onClick(),
        () => [].concat(node.props.onKeydown).forEach(fn => fn({ key: 'Enter', preventDefault() {} })),
        () => [].concat(node.props.onKeydown).forEach(fn => fn({ key: ' ', preventDefault() {} }))]) {
        f.state.config.selectMain('overview'); action(); await tick()
        assert.equal(f.state.config.activeMain, targets[index][0]); assert.equal(f.state.config.activeSub, targets[index][1])
      }
    }
    assert.match(source('config/ConfigOverviewPane.vue'), /:focus-visible/)
  } finally { f.close() }
})

test('App dialog consumes Config layout and forwards source identity to both pages', async () => {
  const f = await fixture('AppPage.vue', { sourcePluginId: 'DoubanCenter' })
  try {
    assert.equal(f.states.get('Page.vue').props.sourcePluginId, 'DoubanCenter')
    await f.state.openSettings(); await tick()
    assert.equal(f.states.get('Config.vue').props.sourcePluginId, 'DoubanCenter')
    assert.equal(f.states.get('Config.vue').props.show_switch, false)
    assert.equal(f.all(node => node.type === 'VDialog' && typeof node.props.persistent === 'boolean')[0].props['max-width'], '76rem')
    f.state.onConfigLayout({ maxWidth: '80rem' }); await tick()
    assert.equal(f.all(node => node.type === 'VDialog' && typeof node.props.persistent === 'boolean')[0].props['max-width'], '80rem')
    f.state.onConfigLayout({ maxWidth: null }); await tick()
    assert.equal(f.state.configDialogMaxWidth, '80rem')
  } finally { f.close() }
})

test('App read fills untouched fields while protecting top-level, nested and array drafts', async () => {
  const pending = []
  const api = { get: url => url === 'plugin/Clone' ? new Promise(resolve => pending.push(resolve)) : Promise.resolve(ok({})) }
  const sdk = { apiVersion: 1, hostVersion: 'test', context: { pluginId: 'Clone' }, api, capabilities: ['api'], supports: () => false }
  const f = await fixture('Config.vue', { hostSdk: sdk, initialConfig: { enabled: false } })
  try {
    assert.equal(pending.length, 1); assert.equal(f.state.config.loadingConfig, true)
    f.state.config.form.notify = true
    f.state.config.form.rank_configs.coming.vote = 8
    f.state.config.form.observe_rank_keys = ['bangumi']
    pending[0](ok({ enabled: true, notify: false, folio_user: 'server', observe_rank_keys: ['tv_global'], rank_configs: { coming: { vote: 5, year: 2026 } } }))
    await tick()
    const form = f.state.config.form
    assert.equal(form.enabled, true); assert.equal(form.notify, true); assert.equal(form.folio_user, 'server')
    assert.equal(form.rank_configs.coming.vote, 8); assert.equal(form.rank_configs.coming.year, 2026)
    assert.deepEqual(Array.from(form.observe_rank_keys), ['bangumi']); assert.equal(f.state.config.loadingConfig, false)
    f.props.initialConfig = { enabled: false, notify: false, folio_user: 'readback', rank_configs: { coming: { vote: 6, year: 2027 } } }
    await tick()
    assert.equal(form.notify, true); assert.equal(form.rank_configs.coming.vote, 8)
    assert.equal(form.folio_user, 'readback'); assert.equal(form.rank_configs.coming.year, 2027)
  } finally { f.close() }
})

test('missing enabled triggers active read; legacy complete initial config does not', async () => {
  for (const initial of [{}, { enabled: false }]) {
    const paths = []
    const f = await fixture('Config.vue', { initialConfig: initial, api: { get: async url => { paths.push(url); return ok({ enabled: true }) } } })
    try { assert.equal(paths.includes('plugin/Clone'), initial.enabled === undefined) } finally { f.close() }
  }
})

test('switches, saves and unmount invalidate old reads without dropping current loading', async () => {
  const requests = []
  const f = await fixture('Config.vue', { initialConfig: {}, api: { get: url => url.endsWith('/overview') ? Promise.resolve(ok({}))
    : new Promise((resolve, reject) => requests.push({ url, resolve, reject })) } })
  try {
    f.state.config.form.folio_user = 'old draft'
    f.props.pluginId = 'Next'; await tick()
    assert.equal(f.state.config.form.folio_user, ''); assert.equal(requests[1].url, 'plugin/Next')
    requests[0].resolve(ok({ enabled: true, folio_user: 'old' })); await tick()
    assert.equal(f.state.config.loadingConfig, true); assert.equal(f.state.config.form.folio_user, '')
    requests[1].resolve(ok({ enabled: false, folio_user: 'next' })); await tick()
    const late = f.state.config.loadSavedConfig(); f.state.config.form.folio_user = 'saved'; f.state.config.saveConfig()
    requests[2].resolve(ok({ enabled: true, folio_user: 'late' })); await late
    assert.equal(f.state.config.form.folio_user, 'saved'); assert.equal(f.state.config.loadingConfig, false)
    f.props.initialConfig = { folio_user: 'confirmed' }; await tick()
    assert.equal(f.state.config.form.folio_user, 'confirmed')
    const disposed = f.state.config.loadSavedConfig(); f.close()
    requests[3].resolve(ok({ folio_user: 'disposed' })); await disposed
    assert.equal(f.state.config.form.folio_user, 'confirmed')
  } catch (error) { f.close(); throw error }
})

test('failed or cancelled config reads keep the draft and allow a later retry', async () => {
  let mode = 'fail'
  const f = await fixture('Config.vue', { initialConfig: {}, api: { get: async url => {
    if (url.endsWith('/overview')) return ok({})
    if (mode === 'fail') throw new Error('offline')
    if (mode === 'cancel') throw Object.assign(new Error('cancel'), { code: 'ERR_CANCELED' })
    return ok({ enabled: true })
  } } })
  try {
    assert.equal(f.state.config.loadingConfig, false); assert.equal(f.state.config.configError, 'offline')
    f.state.config.form.folio_user = 'draft'; mode = 'cancel'; await f.state.config.loadSavedConfig()
    assert.equal(f.state.config.configError, ''); assert.equal(f.state.config.form.folio_user, 'draft')
    mode = 'ok'; await f.state.config.loadSavedConfig()
    assert.equal(f.state.config.form.enabled, true); assert.equal(f.state.config.form.folio_user, 'draft')
  } finally { f.close() }
})

test('multi-select folds by actual field/container/viewport; names, +N and selected values survive', async () => {
  const keys = ['coming', 'tv_real_time', 'tv_chinese', 'tv_global', 'movie_weekly']
  const f = await fixture('Config.vue', { initialConfig: { enabled: true, observe_rank_keys: keys, dashboard_rank_keys: keys } })
  try {
    for (const file of ['config/ConfigRankPane.vue', 'config/ConfigDashboardPane.vue']) {
      const text = source(file), select = text.split('<VSelect').find(tag => tag.includes('class="dc-multi-select"')).split('</VSelect>')[0]
      assert.doesNotMatch(select, /\bchips\b/); assert.match(select, /\bclearable\b/)
    }
    const panes = ['ConfigRankPane.vue', 'ConfigDashboardPane.vue'].map(name => f.states.get(name))
    for (const pane of panes) { assert.equal(pane.selection.selectionLimit, 3); assert.equal(pane.selection.hiddenCount, 2) }
    for (const [dimension, value] of [['field', 300], ['container', 700], ['viewport', 700]]) {
      Object.assign(f.world, { field: 500, container: 1200, viewport: 1400, [dimension]: value }); f.resize(); await tick()
      for (const pane of panes) { assert.equal(pane.selection.selectionLimit, 1); assert.equal(pane.selection.hiddenCount, 4) }
      assert.ok(f.byClass('dc-selection-name').every(node => node.props.title))
      assert.ok(f.byClass('dc-selection-count').every(node => node.text === '+4'))
    }
    assert.deepEqual(Array.from(f.state.config.form.observe_rank_keys), keys)
    assert.ok(f.observers.every(observer => observer.targets.length === 2))
  } finally { f.close() }
  assert.equal(f.listeners.size, 0); assert.ok(f.observers.every(observer => observer.targets.length === 0))
})

test('six detail actions have names; production CSS retains high specificity after filtering', () => {
  const page = source('page/PageContent.vue')
  const actions = ['restoreArchive', 'deleteArchive', 'deleteAntiCheatLog', 'deleteObservation', 'deleteSubscribeHistory']
  const buttons = [...page.matchAll(/<VBtn\b[^>]*\/>/g)].map(match => match[0]).filter(tag => actions.some(action => tag.includes('page.' + action + '(')))
  assert.equal(buttons.length, 6)
  buttons.forEach(tag => { assert.match(tag, / title="[^"]+"/); assert.match(tag, / aria-label="[^"]+"/) })
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'dist/federation.json')))
  const css = Object.keys(manifest.files).filter(name => name.endsWith('.css')).map(name => fs.readFileSync(path.join(root, manifest.path, name), 'utf8')).join('\n')
  for (const token of ['.dc-form-grid.dc-form-grid', '[data-no-activator]', '.dc-selection-count', '@container dc-ui', '.dc-toolbar-switch.dc-toolbar-switch']) assert.ok(css.includes(token), token)
  assert.doesNotMatch(source('Config.vue').split('<style scoped>')[1], /\.v-|\.mdi-/)
})

// Execute the installed Vuetify component; only CSS imports are inert in Node SSR.
test('installed Vuetify comfortable toolbar renders a 56px content row', async () => {
  const context = vm.createContext({ console, setTimeout, clearTimeout, process })
  const cache = new Map()
  const sharedVue = new vm.SyntheticModule(Object.keys(vue), function () {
    Object.entries(vue).forEach(([key, value]) => this.setExport(key, value))
  }, { context })
  function load(file) {
    if (cache.has(file)) return cache.get(file)
    const module = file.endsWith('.css') ? new vm.SyntheticModule([], () => {}, { context })
      : new vm.SourceTextModule(fs.readFileSync(file, 'utf8'), { context, identifier: file })
    cache.set(file, module)
    return module
  }
  const vuetifyRoot = path.dirname(requirePlugin.resolve('vuetify/package.json'))
  const module = load(requirePlugin.resolve('vuetify/components/VToolbar'))
  const defaultsMod = load(path.join(vuetifyRoot, 'lib/composables/defaults.mjs'))
  const themeMod = load(path.join(vuetifyRoot, 'lib/composables/theme.mjs'))
  const localeMod = load(path.join(vuetifyRoot, 'lib/composables/locale.mjs'))
  const iconsMod = load(path.join(vuetifyRoot, 'lib/composables/icons.mjs'))
  const displayMod = load(path.join(vuetifyRoot, 'lib/composables/display.mjs'))
  const linker = (name, parent) => name === 'vue' ? sharedVue
    : load(name.startsWith('.') ? path.resolve(path.dirname(parent.identifier), name) : requirePlugin.resolve(name))
  for (const mod of [module, defaultsMod, themeMod, localeMod, iconsMod, displayMod]) {
    if (mod.status === 'unlinked') await mod.link(linker)
    if (mod.status === 'linked') await mod.evaluate()
  }
  const { renderToString } = requirePlugin('vue/server-renderer')
  for (const file of ['Config.vue', 'Page.vue']) {
    const tag = source(file).match(/<VToolbar[^>]+>/)[0]
    const height = tag.match(/height="([^"]+)"/)[1]
    const density = tag.match(/density="([^"]+)"/)[1]
    const app = vue.createSSRApp({ render: () => vue.h(module.namespace.VToolbar, { height, density }) })
    app.provide(defaultsMod.namespace.DefaultsSymbol, defaultsMod.namespace.createDefaults())
    app.provide(themeMod.namespace.ThemeSymbol, themeMod.namespace.createTheme({}))
    app.provide(localeMod.namespace.LocaleSymbol, localeMod.namespace.createLocale({}))
    app.provide(iconsMod.namespace.IconSymbol, iconsMod.namespace.createIcons({}))
    app.provide(displayMod.namespace.DisplaySymbol, displayMod.namespace.createDisplay({}, true))
    const html = await renderToString(app)
    assert.match(html, /class="v-toolbar__content"[^>]*height:56px/)
  }
})
