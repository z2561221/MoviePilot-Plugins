const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const { createRequire } = require('node:module')
const frontend = path.resolve(__dirname, '../../../plugins.v3/agentrank/frontend')
const req = createRequire(path.join(frontend, 'package.json'))
const vue = req('vue'), compiler = req('vue/compiler-sfc')
const api = require(path.join(frontend, 'src/components/api.js'))
const read = name => fs.readFileSync(path.join(frontend, 'src/components', name), 'utf8')
const configModel = require(path.join(frontend, 'src/components/configModel.js'))
const { clearRankCache } = require(path.join(frontend, 'src/components/rankCache.js'))
const lf = String.fromCharCode(10)
const config = ['Config.vue', 'ConfigOverview.vue', 'ConfigBasic.vue', 'ConfigPlayback.vue',
  'ConfigAgent.vue', 'ConfigAdvanced.vue', 'configModel.js'].map(read).join(lf)
function deferred() { let resolve; const promise = new Promise(yes => {resolve = yes}); return {promise, resolve} }

// Real complete production setup and Vue reactivity; control only lifecycle and host I/O.
function setup(name, input = {}, extra = {}) {
  const mounted = [], unmounted = [], events = []
  const props = vue.reactive({initialConfig: {}, pluginId: 'AgentRank', ...input})
  const source = read(name).split('<script setup>')[1].split('</script>')[0].replace(/^import .*$/gm, '')
  const exports = name === 'Config.vue'
    ? 'form, defaults, loadRuntime, loading, loadError, activeMain, currentSubTabs, librarySelectionLimit, libraryFieldWidth, configWidth, viewportWidth, configRoot, basicPanel, controlId, selectedProfileId, overview, loadOverview, actionFeedback, syncPlayback, confirmClearProfile, clearProfileLoading, fullResetConfirmation, fullResetPhrase, prepareFullReset, confirmFullReset, fullResetDialog, handleBack, promptEditor, saveConfig'
    : 'configDialogMaxWidth, handleConfigLayout, settingsDialog, savingSettings, saveSettings, pageKey, snackbar'
  const scope = vue.effectScope()
  const ctx = vm.createContext({...vue, ...api, ...configModel, clearRankCache, structuredClone, console,
    useId: () => 'ui2-' + (++setup.serial), defineProps: () => props,
    defineEmits: () => (...args) => events.push(args), defineExpose() {},
    onMounted: fn => mounted.push(fn), onBeforeUnmount: fn => unmounted.push(fn), ...extra})
  scope.run(() => vm.runInContext(source + lf + 'globalThis.view = {' + exports + '}', ctx))
  return {...ctx.view, props, mounted, events, unmount() {unmounted.forEach(fn => fn()); scope.stop()}}
}
setup.serial = 0

test('changed SFC scripts and templates compile with the production Vue compiler', () => {
  for (const name of ['Config.vue', 'AppPage.vue', 'Page.vue', 'Dashboard.vue', 'AgentAnalysisDialog.vue', 'FeedbackCommentDialog.vue']) {
    const {descriptor, errors} = compiler.parse(read(name), {filename: name})
    assert.deepEqual(errors, [], name)
    const script = compiler.compileScript(descriptor, {id: 'ui2-' + name})
    assert.deepEqual(compiler.compileTemplate({source: descriptor.template.content, filename: name,
      id: 'ui2-' + name, compilerOptions: {bindingMetadata: script.bindings}}).errors, [], name)
    for (const style of descriptor.styles) assert.deepEqual(compiler.compileStyle({source: style.content,
      filename: name, id: 'ui2-' + name, scoped: true}).errors, [], name)
  }
})

test('layout widths reach hostEntry and App settings responds with a 76rem fallback', () => {
  const view = setup('Config.vue')
  try {view.mounted[0](); assert.equal(view.events[0][0], 'layout'); assert.equal(view.events[0][1].maxWidth, '76rem')}
  finally {view.unmount()}
  assert.ok(read('Page.vue').includes("emit('layout', { maxWidth: '84rem' })"))
  const app = setup('AppPage.vue')
  try {
    assert.equal(app.configDialogMaxWidth.value, '76rem')
    for (const [payload, expected] of [[{maxWidth: ' 84rem '}, '84rem'], [null, '76rem'], [{maxWidth: ''}, '76rem'], [{maxWidth: 1160}, '76rem']]) {
      app.handleConfigLayout(payload); assert.equal(app.configDialogMaxWidth.value, expected)
    }
  } finally {app.unmount()}
  for (const marker of [':max-width="configDialogMaxWidth"', '@layout="handleConfigLayout"', ':show-switch="false"']) assert.ok(read('AppPage.vue').includes(marker))
  assert.ok(!read('AppPage.vue').includes('max-width="1160"'))
  const source = fs.readFileSync(path.join(frontend, 'src/hostEntry.js'), 'utf8')
    .replace(/^import .*$/gm, '').replace('export function createHostEntry', 'function createHostEntry')
  let childProps
  const ctx = vm.createContext({...vue, defineComponent: value => value, h: (_child, props) => {childProps = props},
    usePluginHost: () => ({active: true, pluginId: 'AgentRank', capture: () => ({api: {}, current: () => true})})})
  vm.runInContext(source + lf + 'globalThis.entry = createHostEntry({props:{}})', ctx)
  for (const event of ['close', 'switch', 'save', 'layout']) assert.ok(ctx.entry.emits.includes(event))
  const events = [], scope = vue.effectScope()
  try {
    const render = scope.run(() => ctx.entry.setup({}, {attrs: {}, emit: (...args) => events.push(args)}))
    render(); childProps.onLayout({maxWidth: '76rem'}, 'retained')
    assert.deepEqual(events, [['layout', {maxWidth: '76rem'}, 'retained']])
  } finally {scope.stop()}
})

test('single profile subtab hides its bar and divider; advanced tabs retain accessible group semantics', () => {
  const view = setup('Config.vue')
  try {for (const [main, count] of [['profile', 1], ['advanced', 3], ['basic', 0]]) {view.activeMain.value = main; assert.equal(view.currentSubTabs.value.length, count)}}
  finally {view.unmount()}
  assert.ok(config.includes('<div v-if="currentSubTabs.length > 1" class="ar-config__subtabs" role="group"'))
  assert.ok(config.includes('<VDivider v-if="currentSubTabs.length > 1"'))
  assert.ok(config.includes(':aria-pressed="subTabActive(item.key)"'))
})

test('missing/partial/failed App options actively read saved config while preserving field drafts', async () => {
  for (const mode of ['missing', 'partial', 'failed', 'status-failed', 'legacy']) {
    const saved = deferred(), calls = []
    const view = setup('Config.vue', {hostSdk: mode === 'legacy' ? null : {}, api: {get: async endpoint => {calls.push(endpoint); return saved.promise}}},
      {getPluginApi: async (_api, _id, endpoint) => {
        if (endpoint === 'status') {if (mode === 'status-failed') throw Error('status offline'); return {}}
        if (mode === 'failed') throw Error('options offline')
        return mode === 'partial' ? {config: {enabled: true}} : {}
      }})
    try {
      const pending = view.loadRuntime(); view.form.cron = 'draft'; view.form.emby_library_ids = {home: ['draft-library']}
      await new Promise(resolve => setImmediate(resolve)); assert.deepEqual(calls, ['plugin/AgentRank'], mode)
      saved.resolve({success: true, message: 'ok', data: {enabled: true, cron: 'saved', history_limit: 72}})
      await pending
      assert.equal(view.form.enabled, true, mode); assert.equal(view.form.history_limit, 72, mode)
      assert.equal(view.form.cron, 'draft', mode); assert.equal(view.form.emby_library_ids.home[0], 'draft-library')
      assert.equal(view.loading.value, false)
    } finally {view.unmount()}
  }
})

test('complete options avoid fallback; saved false, failure and cancellation remain distinct', async () => {
  for (const mode of ['complete', 'saved-false', 'failure', 'cancel']) {
    let calls = 0
    const view = setup('Config.vue', {hostSdk: {}, initialConfig: {enabled: true}, api: {get: async () => {
      calls += 1
      if (mode === 'failure') throw Error('saved config offline')
      if (mode === 'cancel') throw Object.assign(Error('cancelled'), {code: 'ERR_CANCELED'})
      return {enabled: false}
    }}}, {getPluginApi: async (_api, _id, endpoint) => endpoint === 'status' ? {} : mode === 'complete' ? {config: {...view.defaults, enabled: true}} : {}})
    try {
      view.form.cron = 'draft'; await view.loadRuntime()
      assert.equal(calls, mode === 'complete' ? 0 : 1); assert.equal(view.form.enabled, mode !== 'saved-false')
      assert.equal(view.form.cron, 'draft'); assert.equal(view.loading.value, false)
      if (mode === 'failure') assert.equal(view.loadError.value, 'saved config offline')
      if (mode === 'cancel') assert.equal(view.loadError.value, '')
    } finally {view.unmount()}
  }
})

test('late saved config cannot cross unmount, new props, instance changes or newer loads', async () => {
  for (const change of ['unmount', 'props', 'instance', 'newer-load']) {
    const first = deferred(); let calls = 0
    const view = setup('Config.vue', {hostSdk: {}, api: {get: async () => ++calls === 1 ? first.promise : {enabled: false, history_limit: 92}}}, {getPluginApi: async () => ({})})
    try {
      const pending = view.loadRuntime(); await new Promise(resolve => setImmediate(resolve))
      if (change === 'unmount') view.unmount()
      if (change === 'props') {view.props.initialConfig = {enabled: false, history_limit: 83}; await vue.nextTick()}
      if (change === 'instance') view.props.pluginId = 'AgentRank_2'
      if (change === 'newer-load') await view.loadRuntime()
      first.resolve({enabled: true, history_limit: 199}); await pending
      assert.equal(view.form.enabled, false, change)
      assert.equal(view.form.history_limit, change === 'props' ? 83 : change === 'newer-load' ? 92 : 50, change)
    } finally {if (change !== 'unmount') view.unmount()}
  }
})

test('App switches have independent unique labels and use compact grouped controls', () => {
  const first = setup('Config.vue'), second = setup('Config.vue')
  try {assert.notEqual(first.controlId, second.controlId)} finally {first.unmount(); second.unmount()}
  assert.ok(config.includes('v-if="props.show_switch" icon="mdi-chart-box-outline"'))
  for (const tag of config.match(/<VSwitch [^>]*>/g)) {
    assert.ok(!tag.includes(' label='))
    for (const marker of [':aria-labelledby=', 'density="compact"', 'inset', 'hide-details']) assert.ok(tag.includes(marker), tag)
  }
  assert.ok(config.includes('class="ar-switch-group"'))
})

test('single-line selection measures field/container/viewport and disconnects its observer', () => {
  let callback, disconnected = false
  const observed = [], removed = [], field = {}, root = {}
  const view = setup('Config.vue', {}, {window: {innerWidth: 1200, addEventListener() {}, removeEventListener: (...args) => removed.push(args)},
    ResizeObserver: class {constructor(fn) {callback = fn} observe(node) {observed.push(node)} disconnect() {disconnected = true}}})
  try {
    view.configRoot.value = root; view.basicPanel.value = {librarySelect: {$el: vue.markRaw(field)}}
    view.mounted[0](); assert.equal(observed.length, 2)
    callback([{target: view.configRoot.value, contentRect: {width: 1100}}, {target: field, contentRect: {width: 400}}])
    assert.equal(view.librarySelectionLimit.value, 3)
    for (const [target, width] of [[field, 320], [view.configRoot.value, 760]]) {
      callback([{target, contentRect: {width}}]); assert.equal(view.librarySelectionLimit.value, 1)
      view.libraryFieldWidth.value = 400; view.configWidth.value = 1100
    }
    view.viewportWidth.value = 760; assert.equal(view.librarySelectionLimit.value, 1)
  } finally {view.unmount()}
  assert.ok(disconnected); assert.equal(removed[0][0], 'resize')
  callback([{ target: field, contentRect: { width: 42 } }])
  assert.equal(view.libraryFieldWidth.value, 400)
  assert.ok(!config.match(/<VSelect v-model="selectedLibraryIds"[^>]*>/)[0].includes('chips'))
  for (const marker of [':title="item.title"', 'index < librarySelectionLimit', 'index === librarySelectionLimit - 1 && selectedLibraryOverflowCount']) assert.ok(config.includes(marker), marker)
  assert.ok(config.includes('v-if="selectionIndex === 0" class="ar-config__select-summary"'))
  const summaryRule = config.split('.ar-config__select-summary {')[1].split('}')[0]
  for (const property of ['flex-wrap: nowrap;', 'overflow: hidden;', 'white-space: nowrap;']) assert.ok(summaryRule.includes(property), property)
  const fieldRule = config.split('.ar-config__library-select.ar-config__library-select {')[1].split('}')[0]
  for (const property of ['height: 40px;', 'min-height: 40px;', 'max-height: 40px;', 'flex-wrap: nowrap;']) assert.ok(fieldRule.includes(property), property)
})

test('UI 2.0 keeps safety/evidence, removes info clutter, hides scroll tracks and avoids deep button overrides', () => {
  assert.ok(!config.includes('<VAlert type="info"'))
  assert.equal((config.match(/aria-label="[^"]+说明"/g) || []).length, 9)
  for (const marker of ['Playback Reporting 硬依赖未满足', '固定安全规则（只读）', 'confirmation_token', '清空全部数据', 'retrieval_trace', 'container: ar-ui / inline-size', '.ar-ui :deep(.ar-form-grid.ar-form-grid)', '@media (max-width: 760px)', '@media (max-width: 390px)', '@container ar-ui (max-width: 760px)', "agent: '已策划'", "cheap_media_type: '类型不符'", 'function aggregateLabeledCounts(', 'justify-content: flex-start;', 'grid-template-columns: repeat(2, minmax(0, 1fr));']) assert.ok(config.includes(marker), marker)
  assert.ok(!config.includes('交互模式</VExpansionPanelTitle>'))
  assert.ok(!config.includes('scrollbar-width: thin'))
  for (const name of fs.readdirSync(path.join(frontend, 'src/components')).filter(name => name.endsWith('.vue'))) {
    const source = read(name); assert.ok(!source.includes(':deep(.v-btn'))
    for (const tag of source.match(/<VAlert[^>]*>/g) || []) assert.ok(tag.includes('density="compact"'), tag)
    for (const tag of source.match(/<VTextarea[^>]*>/g) || []) {assert.ok(tag.includes('density="compact"')); assert.ok(tag.includes('hide-details'))}
  }
  for (const name of ['Config.vue', 'Page.vue']) assert.ok(read(name).includes('<VToolbar density="comfortable" height="64"'))
  assert.ok(read('Dashboard.vue').includes('size="40" class="ar-dashboard__icon-btn"'))
})

test('full reset and rebuild bind all continuation requests to the initiating profile', async () => {
  for (const action of ['confirmClearProfile', 'confirmFullReset', 'prepareFullReset', 'syncPlayback']) {
    for (const change of ['profile', 'instance', 'unmount']) {
      const pending = deferred(), calls = []
      const input = {
        initialConfig: { default_profile_id: 'first' },
        api: { post(path, payload) { calls.push({ path, payload }); return pending.promise } },
      }
      const view = setup('Config.vue', input)
      try {
        view.fullResetPhrase.value = '清空全部数据'
        view.fullResetConfirmation.value = { confirmation_token: 'confirmed' }
        const first = view[action]()
        await view[action]()
        if (change === 'profile') {
          view.form.default_profile_id = 'second'
          view.form.default_profile_id = 'first'
        } else if (change === 'instance') view.props.pluginId = 'Clone'
        else view.unmount()
        pending.resolve({ confirmation_token: 'stale' })
        await first
        assert.equal(calls.length, 1, action)
        assert.equal(calls[0].payload.profile_id, 'first')
        assert.notEqual(view.fullResetConfirmation.value?.confirmation_token, 'stale')
        assert.equal(view.actionFeedback.show, false)
      } finally { if (change !== 'unmount') view.unmount() }
    }
  }
})

test('interrupted follow-up cannot reuse a consumed full-reset token or misreport deletion', async () => {
  const calls = []
  const view = setup('Config.vue', { initialConfig: { default_profile_id: 'A' }, api: {
    async post(path) {
      calls.push(path)
      if (path.endsWith('/sync')) throw new Error('offline')
      return { reset: 'full' }
    },
  } })
  try {
    view.fullResetDialog.value = true
    view.fullResetPhrase.value = '清空全部数据'
    view.fullResetConfirmation.value = { confirmation_token: 'valid' }
    await view.confirmFullReset()
    await view.confirmFullReset()
    assert.equal(view.fullResetConfirmation.value, null)
    assert.equal(view.fullResetDialog.value, false)
    assert.match(view.actionFeedback.message, /数据已清空.*offline/)
    assert.equal(calls.length, 2)
  } finally { view.unmount() }
})

test('rebuild cancellation is silent and latest overview wins even after A-B-A', async () => {
  const slow = deferred()
  let reads = 0
  const view = setup('Config.vue', { initialConfig: { default_profile_id: 'A' }, api: {
    get: () => ++reads === 1 ? slow.promise : { marker: 'current' },
    post: async () => { throw Object.assign(Error(), { code: 'ERR_CANCELED' }) },
  } })
  try {
    await view.confirmClearProfile()
    assert.equal(view.actionFeedback.show, false)
    assert.equal(view.clearProfileLoading.value, false)
    const first = view.loadOverview()
    view.form.default_profile_id = 'B'
    view.form.default_profile_id = 'A'
    await view.loadOverview()
    slow.resolve({ marker: 'old' })
    await first
    assert.equal(view.overview.value.marker, 'current')
    view.promptEditor.open = true
    assert.equal(view.handleBack(), true)
    assert.equal(view.promptEditor.open, false)
  } finally { view.unmount() }
})

test('App serializes saves, expires the old options cache and ignores obsolete completions', async () => {
  const { sharedCacheFor } = require(path.join(frontend, 'src/components/rankCache.js'))
  for (const change of ['save', 'instance', 'unmount']) {
    const pending = deferred()
    let calls = 0
    const app = setup('AppPage.vue', { api: { put() { calls++; return pending.promise } } })
    const cache = sharedCacheFor(app.props.api, app.props.pluginId)
    cache.options = { config: { enabled: false } }
    app.settingsDialog.value = true
    const first = app.saveSettings({ enabled: true })
    await app.saveSettings({ enabled: false })
    if (change === 'instance') app.props.pluginId = 'other'
    if (change === 'unmount') app.unmount()
    pending.resolve({})
    await first
    assert.equal(calls, 1)
    assert.equal(app.pageKey.value, change === 'save' ? 1 : 0)
    assert.equal(app.snackbar.value.show, change === 'save')
    if (change === 'save') assert.equal(cache.options, null)
    if (change !== 'unmount') app.unmount()
  }
})
