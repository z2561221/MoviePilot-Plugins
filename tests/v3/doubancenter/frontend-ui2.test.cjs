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
    const events = new Map()
    return { type, tagName: type.toUpperCase(), value: '', props: {}, style: {}, children: [], parent: null,
      addEventListener: (name, fn) => events.set(name, fn),
      removeEventListener: name => events.delete(name),
      dispatchEvent(event) { events.get(event.type)?.({ target: this, ...event }) },
      focus() {},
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
  app.component('VDialog', { props: ['modelValue'], setup(props, { attrs, slots }) { return () => vue.h('VDialog', attrs, props.modelValue ? slots.default?.() : []) } })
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
    state: states.get(path.basename(file)), resize() { observers.forEach(observer => observer.targets.length && observer.callback([])); listeners.forEach((_name, fn) => fn()) },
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

test('configuration observation vocabulary uses the shared pending labels', () => {
  const config = source('config/useConfigForm.js')
  const rank = source('config/ConfigRankPane.vue')
  const overview = source('config/ConfigOverviewPane.vue')
  const dashboardOverview = fs.readFileSync(path.join(root, 'service/dashboard_overview.py'), 'utf8')
  for (const text of [config, rank, overview, dashboardOverview]) {
    assert.ok(text.includes('订阅待定'))
    assert.doesNotMatch(text, /订阅观察|观察设置|观察队列|观察治理|待观察|观察榜单|观察期|防刷日志/)
  }
  assert.ok(rank.includes('待定区'))
  assert.ok(rank.includes('待定榜单'))
  assert.ok(rank.includes('待定期'))
  assert.ok(overview.includes('待定日志'))
  assert.ok(config.includes("title: '订阅待定'"))
  assert.ok(config.includes('条待定'))
  assert.ok(config.includes('待定期'))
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
    assert.equal(f.states.get('DiscoveryContent.vue').props.sourcePluginId, 'DoubanCenter')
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

test('eight detail actions have names; production CSS retains high specificity after filtering', () => {
  const page = source('page/PageContent.vue')
  const actions = ['restoreArchive', 'requestDeleteArchive', 'deleteAntiCheatLog', 'deleteObservation', 'deleteSubscribeHistory', 'promoteObservation', 'openBlacklistDialog']
  const buttons = [...page.matchAll(/<VBtn\b[^>]*\/>/g)].map(match => match[0]).filter(tag => actions.some(action => tag.includes('page.' + action + '(')))
  assert.equal(buttons.length, 8)
  buttons.forEach(tag => { assert.match(tag, / title="[^"]+"/); assert.match(tag, / aria-label="[^"]+"/) })
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'dist/federation.json')))
  const css = Object.keys(manifest.files).filter(name => name.endsWith('.css')).map(name => fs.readFileSync(path.join(root, manifest.path, name), 'utf8')).join('\n')
  for (const token of ['.dc-form-grid.dc-form-grid', '[data-no-activator]', '.dc-selection-count', '@container dc-ui', '.dc-toolbar-switch.dc-toolbar-switch']) assert.ok(css.includes(token), token)
  assert.doesNotMatch(source('Config.vue').split('<style scoped>')[1], /\.v-|\.mdi-/)
})

test('Dashboard keeps a compact header and stable progress slot; close clears each alert state', async () => {
  const f = await fixture('Dashboard.vue')
  try {
    const header = f.byClass('dc-dash-header')[0]
    assert.equal(header.children.find(node => node.type === 'VIcon').props.size, '18')
    assert.equal(f.byClass('dc-dash-title')[0].text, '豆瓣中心')
    assert.equal(header.children.some(node => ['VAvatar', 'VCardSubtitle'].includes(node.type)), false)
    const slot = f.byClass('dc-progress-slot')[0], body = f.byClass('dc-dash-body')[0]
    assert.equal(body.props.tabindex, '0')
    for (const state of ['subscribeResult', 'refreshResult']) {
      for (const message of ['首次反馈', '再次反馈']) {
        f.state[state] = message; await tick()
        const alert = f.all(node => node.type === 'VAlert' && node.props.text === message)[0]
        assert.equal(alert.props.closable, '')
        alert.props['onClick:close'](); await tick()
        assert.equal(f.state[state], '')
        assert.equal(f.all(node => node === alert).length, 0)
      }
    }
    for (const state of ['loading', 'folioLoading']) {
      f.state[state] = true; await tick()
      assert.equal(f.byClass('dc-progress-slot')[0], slot)
      assert.equal(f.byClass('dc-dash-body')[0], body)
      f.state[state] = false; await tick()
      assert.equal(f.byClass('dc-progress-slot')[0], slot)
    }
  } finally { f.close() }
})

test('Dashboard radical stream uses container-responsive posters, tabs and hidden scrollbars', () => {
  const text = source('Dashboard.vue'), css = text.split('<style scoped>')[1]
  assert.match(css, /container: dc-dash \/ inline-size/)
  for (const token of ['@container dc-dash', '.dc-rank-tabs', '.dc-poster-strip', 'aspect-ratio: 2 / 3', '.dc-dash-filter-pill', '.dc-obs-drawer']) assert.ok(css.includes(token), token)
  assert.match(css, /\.dc-dash \.dc-dash-body\.dc-dash-body \{[^}]*min-height: 0;[^}]*overflow-y: auto;[^}]*scrollbar-width: none/)
  for (const name of ['dc-dash-body', 'dc-timeline-scroll', 'dc-rank-tabs', 'dc-poster-strip', 'dc-action-dialog']) {
    assert.ok(css.includes('.' + name + '::-webkit-scrollbar { display: none; }'))
  }
  assert.doesNotMatch(css, /\.v-|\.mdi-/)
  assert.match(source('dashboard/useDashboardRuntime.js'), /dashboard_rank_keys\.slice\(0, 6\)/)
  assert.match(text, /@click="showActionDialog\(item\._rankKey \|\| activeRankKey, item\)"/)
  assert.match(css, /\.dc-poster-strip--balanced/)
  assert.match(css, /\.dc-radar \{ bottom: 6px; right: 6px;/)
  assert.match(source('discovery/DiscoveryContent.vue'), /\.dc-status-badge \{ bottom: 7px; right: 7px; \}/)
  assert.ok(text.includes('全部榜单'))
  assert.ok(text.indexOf('追影时间线</div>') < text.indexOf('class="dc-rank-tabs"'))
  for (const token of ['仅看新片', '订阅待定', 'showObsDrawer && pendingObservations.length']) assert.ok(text.includes(token))
})

test('detail keeps six ordered sections, neutral headings and stats, with plugin-owned chip limits', () => {
  const text = source('page/PageContent.vue'), css = text.split('<style scoped>')[1]
  for (const [index, name] of ['rank', 'blacklist', 'observe', 'history', 'logs', 'stats'].entries()) {
    assert.match(css, new RegExp('\\.dc-section--' + name + ' \\{ order: ' + (index + 1)))
  }
  for (const name of ['dc-section-title', 'dc-stat-value']) {
    const rule = css.split('.' + name + ' {')[1].split('}')[0]
    assert.ok(rule.includes('color: rgba(var(--v-theme-on-surface), 0.88)'))
    assert.ok(rule.includes('font-weight: 600'))
  }
  assert.equal((text.match(/size="16" class="dc-section-icon"/g) || []).length, 7)
  assert.doesNotMatch(css, /dc-section-title::before|\.v-|\.mdi-/)
  for (const name of ['dc-section', 'dc-stat-card', 'dc-rank-card']) {
    const rule = css.split('.' + name + ' {')[1].split('}')[0]
    assert.ok(rule.includes('rgba(var(--v-theme-on-surface), 0.02)'))
    assert.ok(rule.includes('1px solid rgba(var(--v-theme-on-surface), 0.07)'))
    assert.ok(rule.includes('border-radius: ' + (name === 'dc-section' ? 10 : 8) + 'px'))
  }
  assert.match(css, /\.dc-stat-value \{[^}]*font-variant-numeric: tabular-nums/)
  assert.doesNotMatch(text, /:style="\{ color: page.rankColorOf\(item.key\) \}"/)
  assert.match(css, /\.dc-history-meta \.dc-rank-chip\.dc-rank-chip, \.dc-history-meta \.dc-meta-chip\.dc-meta-chip \{ max-width: min\(120px, 100%\)/)
  assert.match(text, /class="dc-meta-chip mr-1"/)
  assert.equal((text.match(/class="dc-pagination"/g) || []).length, 2)
  assert.doesNotMatch(source('Page.vue'), /dc-nav|VList/)
  assert.ok(source('Page.vue').includes('@click="emit(\'switch\')"'))
})

test('history and archive icon pagination retain page boundaries and invoke their original actions', async () => {
  const f = await fixture('Page.vue')
  try {
    const page = f.state.page, calls = []
    page.goPage = value => calls.push(['history', value])
    page.goArchivePage = value => calls.push(['archive', value])
    for (const [archive, key, label] of [[false, 'historyData', 'history'], [true, 'archiveData', 'archive']]) {
      page.archivePage = archive
      for (const current of [1, 2, 3]) {
        page[key] = { items: [], total: 25, page: current, total_pages: 3 }; await tick()
        const bar = f.byClass('dc-pagination')[0]
        const buttons = bar.children.filter(node => node.type === 'VBtn')
        assert.equal(f.byClass('dc-pagination-label')[0].text, current + ' / 3')
        assert.deepEqual(buttons.map(node => node.props.icon), ['mdi-chevron-left', 'mdi-chevron-right'])
        assert.deepEqual(buttons.map(node => node.props.disabled), [current === 1, current === 3])
        for (const [index, button] of buttons.entries()) {
          assert.equal(button.props.title, index ? '下一页' : '上一页')
          assert.equal(button.props['aria-label'], button.props.title)
          if (!button.props.disabled) {
            button.props.onClick()
            assert.deepEqual(calls.at(-1), [label, current + (index ? 1 : -1)])
          }
        }
      }
      page[key].total_pages = 1; await tick()
      assert.equal(f.byClass('dc-pagination').length, 0)
    }
  } finally { f.close() }
})

test('both item dialogs keep primary flat subscription, tonal links and identical safe spacing', () => {
  let dashboardDialogCss
  for (const file of ['Dashboard.vue', 'page/PageActionDialog.vue']) {
    const text = source(file), css = text.split('<style scoped>')[1]
    const buttons = [...text.matchAll(/<VBtn\b[^>]*>[\s\S]*?<\/VBtn>/g)].map(match => match[0])
    const subscribe = buttons.find(tag => tag.includes('>订阅</VBtn>'))
    assert.match(subscribe, /variant="flat"/); assert.match(subscribe, /color="primary"/)
    for (const action of ['doOpenTmdb', 'openSource']) assert.match(buttons.find(tag => tag.includes('@click="' + (file.startsWith('page/') ? 'page.' : '') + action + '"')), /variant="tonal"/)
    assert.doesNotMatch(css, /\.v-|\.mdi-/)
    const dialogCss = css.slice(css.indexOf('.dc-action-dialog.dc-action-dialog'), css.indexOf('@media (max-width: 400px)'))
    if (dashboardDialogCss) assert.equal(dialogCss.replaceAll(String.fromCharCode(13), ''), dashboardDialogCss)
    else dashboardDialogCss = dialogCss.replaceAll(String.fromCharCode(13), '')
    assert.ok(css.includes('max-width: min(420px, calc(100vw - 48px))'))
    assert.ok(css.includes('max-height: calc(100dvh - 48px)'))
    assert.ok(css.includes('.dc-action-dialog .dc-dialog-actions.dc-dialog-actions'))
  }
})

test('rebuilt federation CSS retains Dashboard container queries, dialog spacing and detail chip limits', () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'dist/federation.json')))
  const builtCss = Object.keys(manifest.files).filter(name => name.endsWith('.css')).map(name => fs.readFileSync(path.join(root, manifest.path, name), 'utf8')).join('\n')
  for (const token of ['@container dc-dash', '.dc-dash-body.dc-dash-body', '.dc-dialog-title.dc-dialog-title', '.dc-meta-chip.dc-meta-chip', '.dc-pagination-label', '.dc-settings-dialog-card.dc-settings-dialog-card']) assert.ok(builtCss.includes(token), token)
})

test('AppPage wraps Config dialog in an opaque VCard and keeps full-page framing clean', () => {
  const appText = source('AppPage.vue')
  const pageText = source('discovery/DiscoveryContent.vue')
  assert.match(appText, /<VCard class="dc-settings-dialog-card" rounded="lg">/)
  assert.match(appText, /\.dc-app-page \{[^}]*padding: 0;/)
  assert.match(appText, /import DiscoveryContent from '.\/discovery\/DiscoveryContent.vue'/)
  assert.doesNotMatch(appText, /import Page from/)
  assert.match(pageText, /dc-poster-wall/)
  assert.doesNotMatch(appText.split('<style scoped>')[1], /\.v-|\.mdi-/)
  assert.doesNotMatch(pageText.split('<style scoped>')[1], /\.v-|\.mdi-/)
})

// Execute the installed Vuetify component; only CSS imports are inert in Node SSR.


test('Dashboard filters processed posters and executes all three observation decisions with readback', async () => {
  const posts = [], gets = []
  let pending = [{ unique: 'obs', title: '观察 A', rank_key: 'movie_weekly', elapsed_days: 2, observe_days: 5, trend_label: '名次上升 3 位' }]
  const ranks = { movie_weekly: ['new', 'observing', 'subscribed', 'in_library', 'watched'].map((radar_status, i) => ({ title: radar_status, radar_status, tmdbid: i + 1 })) }
  const api = { get: async url => {
    gets.push(url)
    if (url.endsWith('/permissions')) return ok({ can_manage: true })
    if (url.endsWith('/config')) return ok({ dashboard_rank_keys: ['movie_weekly'] })
    if (url.endsWith('/rank_history')) return ok(ranks)
    if (url.endsWith('/pending_observations')) return ok(pending)
    return ok({})
  }, post: async url => { posts.push(url); pending = []; return { ...ok({}), message: '决策完成' } } }
  const f = await fixture('Dashboard.vue', { api })
  try {
    await f.state.load(); await tick()
    assert.equal(f.state.activeRankKey, 'movie_weekly')
    assert.equal(f.byClass('dc-poster-card').length, 5)
    f.byClass('dc-dash-filter-pill')[0].props.onClick(); await tick()
    assert.deepEqual(Array.from(f.state.activeRankItems, item => item.radar_status), ['new', 'observing'])
    assert.equal(f.byClass('dc-poster-card').length, 2)
    f.byClass('dc-dash-obs-pill')[0].props.onClick(); await tick()
    assert.equal(f.byClass('dc-obs-drawer').length, 1)
    assert.equal(f.byClass('dc-obs-trend')[0].text, '名次上升 3 位')
    assert.equal(f.byClass('dc-obs-progress')[0].props['aria-valuenow'], 40)
    for (const [action, path] of [['提前订阅', 'promote_observation'], ['加黑名', 'blacklist_observation'], ['忽略', 'delete_observation']]) {
      pending = [{ unique: 'obs', title: '观察 A', rank_key: 'movie_weekly', observe_days: 5 }]
      await f.state.loadPendingObservations(); await tick()
      const readCount = gets.filter(url => url.endsWith('/rank_history')).length
      const button = f.byClass('dc-obs-actions')[0].children.find(node => node.type === 'VBtn' && node.children.some(child => child.text === action))
      assert.ok(button, action)
      const run = button.props.onClick()
      if (path === 'blacklist_observation') {
        await tick()
        assert.equal(f.state.blacklistDialog, true)
        assert.equal(f.state.blacklistKeyword, '观察 A')
        f.state.blacklistKeyword = '编辑关键词'
        await f.state.confirmBlacklistObservation()
        assert.equal(new URL('https://test/' + posts.at(-1)).searchParams.get('keyword'), '编辑关键词')
      } else await run
      await tick()
      assert.ok(posts.at(-1).includes('/' + path + '?'))
      assert.equal(f.state.pendingObservations.length, 0)
      assert.equal(gets.filter(url => url.endsWith('/rank_history')).length, readCount + 1)
      assert.match(f.state.subscribeResult, /决策完成/)
      assert.equal(f.byClass('dc-obs-drawer').length, 0)
    }
    f.state.rankHistory = { movie_weekly: [{ title: 'old', radar_status: 'watched' }] }; await tick()
    assert.equal(f.byClass('dc-poster-card').length, 0)
    assert.ok(f.byClass('dc-rank-empty').length)
    f.state.canManage = false
    await f.state.promoteObservation({ unique: 'denied' }, 0)
    assert.equal(posts.length, 3)
    f.state.openBlacklistDialog({ title: 'denied' }, 0)
    assert.equal(f.state.blacklistDialog, false)
  } finally { f.close() }
})

test('Dashboard optional pending read cannot delay the core, and late decision receipts cannot cross instances', async () => {
  let finishPending, finishDecision
  const first = { get: url => {
    if (url.endsWith('/permissions')) return Promise.resolve(ok({ can_manage: true }))
    if (url.endsWith('/pending_observations')) return new Promise(resolve => { finishPending = resolve })
    return Promise.resolve(ok(url.endsWith('/config') ? { dashboard_rank_keys: ['a'] } : { a: [{ title: 'current', radar_status: 'new' }] }))
  }, post: () => new Promise(resolve => { finishDecision = resolve }) }
  const f = await fixture('Dashboard.vue', { api: first })
  try {
    await tick()
    assert.equal(f.state.loading, false)
    assert.equal(f.state.activeRankItems[0].title, 'current')
    const request = f.state.promoteObservation({ unique: 'old' }, 0)
    f.props.pluginId = 'Next'; f.props.api = { get: async () => ok({}) }; await tick()
    finishDecision(ok({})); await request
    finishPending(ok([{ title: 'stale' }]))
    await tick()
    assert.equal(f.state.subscribeResult, '')
    assert.equal(f.state.pendingObservations.length, 0)
    assert.equal(f.state.actionKey, '')
  } finally { f.close() }
})

test('Discovery filters ranks/status/type/search and deduplicates aggregate posters before rendering', async () => {
  const paths = [], posts = []
  const duplicate = { title: 'Shared film', year: '2026', media_source: 'tmdb', media_id: '1', media_type: 'movie', radar_status: 'new', tmdbid: 1 }
  const seasonOne = { title: 'Multi-season show', year: '2026', media_source: 'tmdb', media_id: '9', media_type: 'tv', season: 1, radar_status: 'new' }
  const ranks = { first: [duplicate, { title: 'Library TV', type: 'tv', tmdbid: 2, radar_status: 'in_library' }, seasonOne],
    second: [{ ...duplicate }, { ...seasonOne }, { ...seasonOne, season: 2 },
      { title: 'Watching TV', type: 'tv', tmdbid: 3, radar_status: 'observing' }, { title: 'Subscribed film', type: 'movie', tmdbid: 4, radar_status: 'subscribed' }] }
  const f = await fixture('discovery/DiscoveryContent.vue', { sourcePluginId: 'DoubanCenter', api: {
    get: async url => { paths.push(url); return ok(url.endsWith('/permissions') ? { can_manage: true } : url.includes('rank_history?') ? ranks : { rank_options: [{ value: 'first', title: '榜一' }, { value: 'second', title: '榜二' }] }) },
    post: async url => { posts.push(url); return ok({}) },
  } })
  try {
    await f.state.discovery.loadRanks(); await tick()
    const d = f.state.discovery
    assert.equal(f.state.props.sourcePluginId, 'DoubanCenter')
    assert.equal(paths.some(url => url.includes('folio_data')), false)
    assert.ok(paths.some(url => url.endsWith('rank_history?scope=discovery&limit=30')))
    assert.equal(f.byClass('dc-discovery-card').length, 6)
    assert.equal(f.byClass('dc-multi-rank').length, 2)
    assert.equal(d.aggregatedItems.find(item => item.title === 'Shared film').rankKeys.length, 2)
    const tvSeasons = d.aggregatedItems.filter(item => item.media_id === '9')
    assert.deepEqual(Array.from(tvSeasons, item => item.season), [1, 2])
    assert.equal(tvSeasons[0].rankKeys.length, 2)
    d.activeRankKey = 'first'; await tick(); assert.equal(f.byClass('dc-discovery-card').length, 3)
    d.activeRankKey = ''; d.hideProcessed = true; await tick(); assert.equal(f.byClass('dc-discovery-card').length, 4)
    d.statusFilter = 'observing'; await tick(); assert.equal(d.visibleItems[0].title, 'Watching TV')
    d.typeFilter = 'movie'; await tick(); assert.equal(f.byClass('dc-discovery-card').length, 0)
    d.hideProcessed = false; d.statusFilter = ''; d.typeFilter = 'movie'; d.search = 'shared'; await tick()
    assert.equal(d.visibleItems.length, 1)
    f.byClass('dc-search-clear')[0].props.onClick(); await tick(); assert.equal(d.search, '')
    assert.equal(f.byClass('dc-discovery-card').length, 2)
    const item = d.visibleItems[0]
    await d.showActionDialog(item.rankKey, item); await tick()
    assert.equal(d.showDialog, true)
    assert.equal(f.byClass('dc-action-dialog').length, 1)
    assert.equal(d.closeOverlays(), true)
    await d.quickSubscribe(item)
    assert.equal(posts.length, 1); assert.match(posts[0], /subscribe\?/)
  } finally { f.close() }
})

test('Dashboard keeps different seasons distinct but aggregates the same season', async () => {
  const seasonOne = { title: 'Multi-season show', year: '2026', media_source: 'tmdb', media_id: '9', media_type: 'tv', season: 1, radar_status: 'new' }
  const ranks = { first: [seasonOne], second: [{ ...seasonOne }, { ...seasonOne, season: 2 }] }
  const api = { get: async url => {
    if (url.endsWith('/permissions')) return ok({ can_manage: true })
    if (url.endsWith('/config')) return ok({ dashboard_rank_keys: ['first', 'second'] })
    if (url.endsWith('/rank_history')) return ok(ranks)
    return ok({})
  } }
  const f = await fixture('Dashboard.vue', { api })
  try {
    await f.state.load(); await tick()
    const seasons = f.state.allRankItems.filter(item => item.media_id === '9')
    assert.deepEqual(Array.from(seasons, item => item.season), [1, 2])
  } finally { f.close() }
})

test('Discovery archive loads lazily, renders neutral KPIs and monthly walls, filters and opens watched details', async () => {
  const paths = [], now = new Date()
  const currentMonth = String(now.getFullYear()) + '-' + String(now.getMonth() + 1).padStart(2, '0')
  const records = { a: { subject_id: '11', subject_name: 'Film', type: 'movie', timestamp: currentMonth + '-01 12:00:00', watch_status: 'collect' },
    b: { subject_id: '12', subject_name: 'Series', type: 'tv', timestamp: '2020-03-01 10:00:00', watch_status: 'do', origin: { season: 0 } },
    c: { subject_id: '13', subject_name: 'Old Film', type: 'movie', timestamp: '2020-03-02 10:00:00' } }
  const f = await fixture('discovery/DiscoveryContent.vue', { api: { get: async url => {
    paths.push(url)
    return ok(url.endsWith('/permissions') ? { can_manage: true } : url.includes('folio_data?') ? records : {})
  } } })
  try {
    await tick(); assert.equal(paths.some(url => url.includes('folio_data')), false)
    const d = f.state.discovery
    await d.selectTab('archive'); await tick()
    assert.ok(paths.some(url => url.endsWith('folio_data?all_months=true')))
    assert.equal(f.byClass('dc-folio-kpi').length, 4)
    assert.equal(d.archiveKpis.total, 3); assert.equal(d.archiveKpis.month, 1)
    assert.equal(d.archiveKpis.movies, 2); assert.equal(d.archiveKpis.series, 1); assert.equal(d.archiveKpis.months, 2)
    assert.equal(f.byClass('dc-archive-month').length, 2); assert.equal(f.byClass('dc-archive-poster').length, 3)
    assert.equal(d.archiveGroups[0].key, currentMonth)
    d.archiveType = 'tv'; d.archiveSearch = 'series'; await tick()
    assert.equal(f.byClass('dc-archive-poster').length, 1)
    f.byClass('dc-archive-poster')[0].props.onClick(); await tick()
    assert.equal(d.watchedDialog, true); assert.equal(d.watchedItem.origin.season, 0)
    assert.ok(f.byClass('dc-watched-content').length)
    assert.equal(d.closeOverlays(), true)
    await d.selectTab('ranks'); await d.selectTab('archive')
    assert.equal(paths.filter(url => url.includes('folio_data')).length, 1)
    await d.refreshDiscovery()
    assert.equal(paths.filter(url => url.includes('folio_data')).length, 2)
  } finally { f.close() }
})

test('Detail toggles unsubscribed ranks and renders real observation progress, trend and decision flows', async () => {
  const posts = []
  let observations = [{ unique: 'u', title: 'Observe me', rank_key: 'movie_weekly', poster: 'poster.jpg', elapsed_days: 3, observe_days: 5, trend_label: '想看 +120', remaining_days: 2 }]
  const rank = [{ title: 'new', tmdbid: 1, radar_status: 'new' }, { title: 'sub', tmdbid: 2, is_subscribed: true, radar_status: 'subscribed' }, { title: 'lib', tmdbid: 3, in_library: true, radar_status: 'in_library' }]
  const f = await fixture('Page.vue', { api: { get: async url => ok(url.endsWith('/permissions') ? { can_manage: true }
    : url.endsWith('/pending_observations') ? observations : url.endsWith('/rank_history') ? { movie_weekly: rank } : {}),
    post: async url => { posts.push(url); observations = []; return { ...ok({}), message: '完成' } } } })
  try {
    const page = f.state.page
    await page.loadAll(); await tick()
    assert.equal(f.byClass('dc-rank-row').length, 3)
    assert.equal(f.byClass('dc-radar-micro').length, 2)
    f.byClass('dc-unsubscribed-pill')[0].props.onClick(); await tick()
    assert.equal(f.byClass('dc-rank-row').length, 1)
    assert.equal(f.byClass('dc-obs-progress')[0].props['aria-valuenow'], 60)
    assert.equal(f.byClass('dc-trend-chip').length, 1)
    const promote = f.all(node => node.props.title === '提前订阅')[0]
    await promote.props.onClick({ stopPropagation() {} }); await tick()
    assert.match(posts[0], /promote_observation\?/)
    assert.equal(page.pendingObservations.length, 0)
    observations = [{ unique: 'u', title: 'Observe me', rank_key: 'movie_weekly', observe_days: 5 }]
    await page.loadAll(); await tick(); assert.equal(f.byClass('dc-trend-chip').length, 0)
    f.all(node => node.props.title === '提词加黑名')[0].props.onClick({ stopPropagation() {} }); await tick()
    assert.equal(page.blacklistDialog, true); assert.equal(page.blacklistKeyword, 'Observe me')
    page.blacklistKeyword = 'edited term'; await page.confirmBlacklistObservation(); await tick()
    assert.equal(page.blacklistDialog, false)
    assert.equal(new URL('https://test/' + posts[1]).searchParams.get('keyword'), 'edited term')
    assert.equal(page.actionKey, '')
    assert.equal(f.byClass('dc-section--rank').length, 1); assert.equal(f.byClass('dc-section--observe').length, 1)
  } finally { f.close() }
})

test('Read-only Discovery and detail deny management calls and never expose invented observation trends', async () => {
  const posts = []
  const api = { get: async url => ok(url.endsWith('/permissions') ? { can_manage: false } : {}), post: async url => { posts.push(url); return ok({}) } }
  const a = await fixture('discovery/DiscoveryContent.vue', { api }), b = await fixture('Page.vue', { api })
  try {
    const item = { unique: 'denied', title: 'Read only' }
    await a.state.discovery.refreshRss()
    for (const action of ['promoteObservation', 'deleteObservation', 'deleteArchive', 'restoreArchive', 'deleteSubscribeHistory', 'deleteAntiCheatLog']) await b.state.page[action](item, 0)
    b.state.page.openBlacklistDialog(item, 0)
    assert.equal(b.state.page.blacklistDialog, false)
    assert.equal(posts.length, 0)
  } finally { a.close(); b.close() }
})

test('永久删除归档需明确确认；取消不发请求，确认只发一次', async () => {
  const posts = []
  const archive = { id: 'archive-1', title: '归档条目', source: 'observation', record: { title: '归档条目' } }
  const api = {
    get: async url => {
      if (url.endsWith('/permissions')) return ok({ can_manage: true })
      if (url.includes('/archive_records')) return ok({ items: [archive], total: 1, page: 1, page_size: 10, total_pages: 1 })
      if (url.includes('/subscribe_history')) return ok({ items: [], total: 0, page: 1, page_size: 20, total_pages: 0 })
      if (url.endsWith('/anti_cheat_logs') || url.endsWith('/pending_observations')) return ok([])
      return ok({})
    },
    post: async url => { posts.push(url); return ok({ archive_id: 'archive-1' }) },
  }
  const f = await fixture('Page.vue', { api })
  const click = button => button?.props.onClick?.({})
  const byTitle = title => f.all(node => node.type === 'VBtn' && node.props.title === title)[0]
  try {
    const archiveButton = f.all(node => node.type === 'VBtn' && node.props.icon === 'mdi-archive-outline')[0]
    await click(archiveButton); await tick()
    let deleteButton = byTitle('彻底删除')
    assert.ok(deleteButton)
    await click(deleteButton); await tick()
    assert.equal(f.state.page.archiveDeleteDialog, true)
    assert.equal(posts.length, 0)
    await click(byTitle('取消删除')); await tick()
    assert.equal(f.state.page.archiveDeleteDialog, false)
    assert.equal(posts.length, 0)

    deleteButton = byTitle('彻底删除')
    await click(deleteButton); await tick()
    assert.equal(f.state.page.archiveDeleteDialog, true)
    await click(byTitle('确认彻底删除')); await tick(); await tick()
    assert.equal(posts.length, 1)
    assert.equal(posts[0], 'plugin/Clone/delete_archive?archive_id=archive-1')
  } finally { f.close() }
})

test('Discovery 的两个禁用管理按钮说明权限拒绝或权限读取失败', () => {
  const content = source('discovery/DiscoveryContent.vue')
  const runtime = source('discovery/useDiscoveryRuntime.js')
  assert.match(content, /icon="mdi-cog-outline"[^>]*:disabled="!discovery\.canManage"/)
  assert.match(content, /icon="mdi-cog-outline"[^>]*discovery\.permissionError[^>]*设置需要管理员权限/)
  assert.match(content, /prepend-icon="mdi-rss"[^>]*:disabled="!discovery\.canManage"/)
  assert.match(content, /prepend-icon="mdi-rss"[^>]*discovery\.permissionError[^>]*刷新 RSS 需要管理员权限/)
  assert.match(runtime, /canManage, permissionError/)
})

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
