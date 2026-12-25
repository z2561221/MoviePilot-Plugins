const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const { createRequire } = require('node:module')

const frontend = path.resolve(__dirname, '../../../plugins.v3/agentrank/frontend')
const req = createRequire(path.join(frontend, 'package.json'))
const vue = req('vue')
const compiler = req('vue/compiler-sfc')
const { useAgentRankState } = require(path.join(frontend, 'src/components/useAgentRankState.js'))
const { isApiRequestCancellation } = require(path.join(frontend, 'src/components/api.js'))
const { evidenceText, evidenceDimension, supportText } = require(path.join(frontend, 'src/components/evidenceText.js'))
const display = require(path.join(frontend, 'src/components/rankDisplay.js'))
const { historyWaterfall } = require(path.join(frontend, 'src/components/historyDisplay.js'))
const read = name => fs.readFileSync(path.join(frontend, 'src/components', name), 'utf8')
const settle = async () => { await vue.nextTick(); await new Promise(resolve => setImmediate(resolve)); await vue.nextTick() }
function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
function items(count = 5) {
  return Array.from({ length: count }, (_, index) => ({
    candidate_id: 'film-' + index, analysis_id: 'analysis-' + index,
    title: '作品' + index, rank: index + 1, fit_score: 95 - index,
    match_tags: index % 2 ? ['动作'] : ['动作', '悬疑'],
  }))
}

// Execute each complete production setup. Vue effects and the shared business state
// are real; lifecycle scheduling and host I/O alone are controlled by this fixture.
function setup(name, input = {}, exports = '', extra = {}) {
  const mounted = [], unmounted = [], events = []
  const props = vue.reactive({ api: { get: async () => ({}), post: async () => ({}) }, config: {}, pluginId: 'AgentRank', ...input })
  const descriptor = compiler.parse(read(name), { filename: name }).descriptor
  const source = descriptor.scriptSetup.content.replace(/^import .*$/gm, '')
  const scope = vue.effectScope()
  const ctx = vm.createContext({ ...vue, ...display, console, useAgentRankState, isApiRequestCancellation, evidenceText, evidenceDimension, supportText,
    defineProps: options => {
      for (const [key, option] of Object.entries(options)) {
        if (!(key in props) && 'default' in option) props[key] = typeof option.default === 'function' && option.type !== Function ? option.default() : option.default
      }
      return props
    },
    defineEmits: () => (...args) => events.push(args), defineExpose() {},
    onMounted: callback => mounted.push(callback), onBeforeUnmount: callback => unmounted.push(callback),
    window: { clearTimeout() {} }, ...extra,
  })
  scope.run(() => vm.runInContext(source + '\nglobalThis.view = {' + exports + '}', ctx))
  return { ...ctx.view, props, mounted, events, unmount() { unmounted.forEach(callback => callback()); scope.stop() } }
}
const pageExports = 'state, viewMode, selectedIndex, selectedItem, heroImage, focusedAnalysis, analysisLoading, analysisError, selectItem, switchView, openWorkbench, activeTab, recommendations, positiveTags, negativeTags, runAction, snackbar, initialize, openEvidenceComment, selectedAnalysisItem, selectedJudgment, commentDialog, analysisDialog, criticDialog, pendingDialog, moreMenu, criticContext, discussSelected, handleFilmstripKey, recommendationCards, observeRecommendationExposure, retryFocusedAnalysis'
function page(input = {}, extra = {}) { return setup('Page.vue', input, pageExports, extra) }
function setBoard(view, list = items(), profileId = 'profile-a') {
  view.state.selectedProfileId.value = profileId
  view.state.board.value = { profile_id: profileId, run_id: 'run-a', revision: 1, recommendations: list }
}

test('all next-generation SFC scripts, templates and scoped styles compile with real Vue', () => {
  for (const name of fs.readdirSync(path.join(frontend, 'src/components')).filter(name => name.endsWith('.vue'))) {
    const { descriptor, errors } = compiler.parse(read(name), { filename: name })
    assert.deepEqual(errors, [], name)
    const script = compiler.compileScript(descriptor, { id: 'nextgen-' + name })
    if (descriptor.template) {
      const template = compiler.compileTemplate({ source: descriptor.template.content, filename: name,
        id: 'nextgen-' + name, compilerOptions: { bindingMetadata: script.bindings } })
      assert.deepEqual(template.errors, [], name)
      assert.deepEqual(template.tips, [], name)
      assert.deepEqual([...template.code.matchAll(/_ctx\.([\w$]+)/g)].map(match => match[1]), [], name)
      const visit = node => {
        const attr = key => node.props?.find(prop => prop.name === key || prop.arg?.content === key)
        if (node.tag === 'VBtn') assert.ok(attr('variant'), name)
        if (node.tag === 'VImg') assert.ok(!attr('eager'), name)
        if (node.tag === 'VAlert') assert.equal(attr('density')?.value.content, 'compact', name)
        for (const child of node.children || []) visit(child)
      }
      visit(descriptor.template.ast)
    }
    for (const style of descriptor.styles) assert.doesNotMatch(style.content, /\.(?:v-|mdi-)/, name)
    for (const style of descriptor.styles) assert.deepEqual(compiler.compileStyle({ source: style.content,
      filename: name, id: 'nextgen-' + name, scoped: style.scoped }).errors, [], name)
  }
})

test('dashboard focus starts at first place, switches through five films and clamps synchronously', () => {
  const view = setup('Dashboard.vue', {}, 'state, selectedIndex, selectedItem, heroImage, selectItem')
  try {
    setBoard(view)
    assert.equal(view.selectedIndex.value, 0)
    for (let index = 1; index < 5; index++) { view.selectItem(index); assert.equal(view.selectedItem.value.candidate_id, 'film-' + index) }
    view.state.board.value.recommendations = items(2)
    assert.equal(view.selectedIndex.value, 1)
    view.state.board.value.recommendations = []
    assert.equal(view.selectedIndex.value, 0); assert.equal(view.selectedItem.value, null)
    view.state.board.value.recommendations = items()
    view.selectItem(3); view.state.selectedProfileId.value = 'profile-b'
    assert.equal(view.selectedIndex.value, 0)
  } finally { view.unmount() }
})

test('dashboard and page use backdrop then poster and retain real image failure fallbacks', () => {
  for (const name of ['Dashboard.vue', 'Page.vue']) {
    const view = setup(name, {}, 'state, selectedItem, heroImage')
    try {
      setBoard(view, [{ ...items(1)[0] }])
      assert.equal(view.heroImage.value, '')
      view.selectedItem.value.poster_path = '/poster.jpg'
      assert.equal(view.heroImage.value, '/poster.jpg')
      view.selectedItem.value.backdrop_path = '/backdrop.jpg'
      assert.equal(view.heroImage.value, '/backdrop.jpg')
      assert.ok(read(name).includes('<template #error><div class="'))
      assert.ok(read(name).includes('radial-gradient('))
      const descriptor = compiler.parse(read(name)).descriptor
      const visit = node => {
        if (node.tag === 'VImg') {
          assert.ok(!node.props.some(prop => prop.name === 'eager' || prop.arg?.content === 'eager'))
          for (const [name, value] of [['width', '100%'], ['height', '100%']]) {
            assert.ok(node.props.some(prop => prop.name === name && prop.value?.content === value), name)
          }
          assert.ok(node.props.some(prop => prop.name === 'cover'))
          assert.ok(node.children.some(child => child.tag === 'template' && child.props.some(prop => prop.name === 'slot' && prop.arg?.content === 'error')))
        }
        for (const child of node.children || []) visit(child)
      }
      visit(descriptor.template.ast)
    } finally { view.unmount() }
  }
})

test('App passes discovery through the host entry and keeps its embedded settings protocol', () => {
  const app = read('AppPage.vue')
  for (const marker of [':surface="\'discovery\'"', ':max-width="configDialogMaxWidth"', '@layout="handleConfigLayout"', ':show-switch="false"', '@save="saveSettings"', 'onMounted(lockHostScroll)', 'onBeforeUnmount(unlockHostScroll)', 'defineExpose({ handleBack })']) assert.ok(app.includes(marker), marker)
  const { createHostEntry } = require(path.join(frontend, 'src/hostEntry.js'))
  let received
  const Child = vue.defineComponent({ props: { surface: String }, setup(props) { received = props; return () => null } })
  const renderer = vue.createRenderer({ createElement: () => ({}), createText: () => ({}), createComment: () => ({}),
    insert() {}, remove() {}, setText() {}, setElementText() {}, patchProp() {}, parentNode: () => null, nextSibling: () => null })
  const instance = renderer.createApp(createHostEntry(Child), { surface: 'discovery', pluginId: 'AgentRank' })
  try { instance.mount({}); assert.equal(received.surface, 'discovery') } finally { instance.unmount() }
})

test('surface selects the initial view and the toolbar switches without losing the selected film', async () => {
  for (const [surface, expected] of [[undefined, 'detail'], ['detail', 'detail'], ['discovery', 'discovery']]) {
    const view = page(surface ? { surface } : {})
    try {
      assert.equal(view.viewMode.value, expected)
      setBoard(view); view.selectItem(3)
      view.switchView(); assert.notEqual(view.viewMode.value, expected)
      assert.equal(view.selectedItem.value.candidate_id, 'film-3')
      view.openWorkbench('profile'); assert.equal(view.viewMode.value, 'detail'); assert.equal(view.activeTab.value, 'profile')
      const nextSurface = view.props.surface === 'discovery' ? 'detail' : 'discovery'
      view.props.surface = nextSurface; await settle(); assert.equal(view.viewMode.value, nextSurface)
      if (nextSurface !== 'discovery') {
        view.props.surface = 'discovery'; await settle(); assert.equal(view.viewMode.value, 'discovery')
      }
    } finally { view.unmount() }
  }
})

test('focused analysis deduplicates revisits, resets on profile change and never presents late evidence', async () => {
  const requests = []
  const view = page({ api: { post: async () => ({}), get: async (url, options) => {
    if (!url.endsWith('/analysis')) return {}
    const pending = deferred(); requests.push({ ...options.params, ...pending }); return pending.promise
  } } })
  try {
    setBoard(view); await settle(); assert.equal(requests.length, 1)
    view.selectItem(1); await settle(); assert.equal(requests.length, 2)
    requests[0].resolve({ reason: '旧片依据' }); await settle(); assert.equal(view.focusedAnalysis.value, null)
    requests[1].resolve({ reason: '第二部依据' }); await settle(); assert.equal(view.focusedAnalysis.value.reason, '第二部依据')
    view.selectItem(0); await settle(); assert.equal(requests.length, 2); assert.equal(view.focusedAnalysis.value.reason, '旧片依据')
    view.selectItem(2); await settle(); const late = requests.at(-1)
    setBoard(view, items(), 'profile-b'); await settle(); assert.equal(view.selectedIndex.value, 0)
    assert.equal(requests.at(-1).profile_id, 'profile-b')
    late.resolve({ reason: '其他画像的迟到依据' }); await settle(); assert.equal(view.focusedAnalysis.value, null)
    requests.at(-1).resolve({ reason: '当前画像依据' }); await settle(); assert.equal(view.focusedAnalysis.value.reason, '当前画像依据')
    const count = requests.length
    view.state.board.value = { ...view.state.board.value, revision: 2 }
    await settle(); assert.equal(requests.length, count)
  } finally { requests.forEach(request => request.resolve(null)); view.unmount(); await settle() }
})

test('missing analysis, cancellation, retries, changed analysis IDs and unmount retain ownership', async () => {
  const requests = []
  const view = page({ api: { post: async () => ({}), get: async (url, options) => {
    if (!url.endsWith('/analysis')) return {}
    const pending = deferred(); requests.push({ ...options.params, ...pending }); return pending.promise
  } } })
  try {
    setBoard(view, [{ ...items(1)[0], analysis_id: '' }]); await settle(); assert.equal(requests.length, 0)
    view.selectedItem.value.analysis_id = 'first'; await settle()
    requests[0].reject(Object.assign(Error('cancelled'), { name: 'AbortError' })); await settle()
    assert.equal(view.analysisError.value, null); assert.equal(view.analysisLoading.value, false)
    view.retryFocusedAnalysis(); await settle(); requests[1].reject(Error('offline')); await settle()
    assert.equal(view.analysisError.value.message, 'offline')
    view.retryFocusedAnalysis(); await settle(); requests[2].resolve({ reason: '重试完成' }); await settle()
    assert.equal(view.focusedAnalysis.value.reason, '重试完成')
    view.selectedItem.value.analysis_id = 'new'; await settle(); assert.equal(requests.at(-1).analysis_id, 'new')
    view.unmount(); requests.at(-1).resolve({ reason: '卸载后迟到' }); await settle()
    assert.equal(view.focusedAnalysis.value, null)
  } finally { requests.forEach(request => request.resolve(null)); view.unmount(); await settle() }
})

test('eight real stage times produce proportional waterfall segments and safely handle zero/missing/invalid times', () => {
  const view = page()
  try {
    const keys = ['probe', 'playback_snapshot', 'policy', 'profile', 'retrieval', 'candidate', 'ranking', 'save']
    const stage_ms = Object.fromEntries(keys.map((key, index) => [key, (index + 1) * 100]))
    const waterfall = historyWaterfall({ metrics: { stage_order: keys, stage_ms } })
    assert.equal(waterfall.length, 8)
    assert.ok(Math.abs(waterfall.reduce((sum, stage) => sum + stage.proportion, 0) - 100) < 1e-9)
    assert.equal(waterfall[7].proportion, 800 / 3600 * 100)
    for (const value of [{}, { metrics: { stage_order: keys, stage_ms: {} } }, { metrics: { stage_order: keys, stage_ms: { probe: -1, policy: 'bad', save: Infinity } } }]) {
      const stages = historyWaterfall(value)
      assert.equal(stages.length, 8); assert.ok(stages.every(stage => stage.proportion === 0))
    }
  } finally { view.unmount() }
})

test('taste spectrum uses exact board hits, keeps unmatched boundaries at zero and never invents weights', () => {
  const view = page()
  try {
    setBoard(view)
    view.state.profile.value = { tags: ['动作', '科幻'], negative_tags: ['悬疑', '爱情'] }
    const profile = setup('ProfilePanel.vue', {
      state: vue.markRaw(view.state), recommendations: view.recommendations.value,
      positiveTags: view.positiveTags.value, negativeTags: view.negativeTags.value, runAction: view.runAction,
    }, 'tasteSpectrum')
    const rows = profile.tasteSpectrum.value
    profile.unmount()
    assert.equal(rows.find(row => row.tag === '动作').count, 5)
    assert.equal(rows.find(row => row.tag === '悬疑').count, 3)
    assert.equal(rows.find(row => row.tag === '悬疑').width, 60)
    assert.equal(rows.find(row => row.tag === '爱情').width, 0)
    assert.equal(rows.find(row => row.tag === '爱情').negative, true)
    assert.equal(rows.find(row => row.tag === '科幻').positive, true)
  } finally { view.unmount() }
})

test('evidence comments carry the selected film and exact judgment; chat opens without submitting anything', () => {
  const view = page()
  try {
    setBoard(view); view.selectItem(2)
    const judgment = { label: '反向证据 1', content: '真实反例完整文案' }
    view.openEvidenceComment(judgment)
    assert.equal(view.selectedAnalysisItem.value.candidate_id, 'film-2')
    assert.equal(view.selectedJudgment.value.content, judgment.content); assert.equal(view.commentDialog.value, true)
    view.discussSelected(); assert.equal(view.criticDialog.value, true); assert.ok(view.criticContext.value.includes('作品2'))
  } finally { view.unmount() }
})

test('filmstrip arrows wrap selection and ignore editors, modifiers, menus and open dialogs', () => {
  const view = page({ surface: 'discovery' })
  try {
    setBoard(view)
    const event = (extra = {}) => ({ key: 'ArrowLeft', preventDefault() { this.prevented = true }, target: { closest: () => false }, ...extra })
    const first = event(); view.handleFilmstripKey(first); assert.equal(view.selectedIndex.value, 4); assert.equal(first.prevented, true)
    view.handleFilmstripKey(event({ key: 'ArrowRight' })); assert.equal(view.selectedIndex.value, 0)
    for (const dialog of [view.analysisDialog, view.commentDialog, view.criticDialog, view.pendingDialog, view.moreMenu]) {
      dialog.value = true; view.handleFilmstripKey(event()); assert.equal(view.selectedIndex.value, 0); dialog.value = false
    }
    for (const extra of [{ ctrlKey: true }, { defaultPrevented: true }, { target: { closest: () => true } }]) {
      const key = event(extra); view.handleFilmstripKey(key); assert.equal(view.selectedIndex.value, 0); assert.equal(key.prevented, undefined)
    }
  } finally { view.unmount() }
})

test('both gallery modes retain exposure observation, with no reporting from a hidden workbench tab', async () => {
  const observed = [], posts = []
  let callback, disconnected = 0
  const view = page({ surface: 'discovery', api: { get: async () => ({}), post: async (url, body) => { posts.push({ url, body }); return {} } } },
    { window: { clearTimeout() {}, IntersectionObserver: class { constructor(fn) { callback = fn } observe(node) { observed.push(node) } disconnect() { disconnected++ } } } })
  try {
    setBoard(view); view.recommendationCards.value = [{ id: 'card' }]; await settle()
    assert.ok(observed.length > 0)
    callback([{ isIntersecting: true, intersectionRatio: .3 }]); await settle()
    assert.ok(posts.some(post => post.url.endsWith('/consumption/exposure') && post.body.candidate_ids.length === 5))
    view.openWorkbench('profile'); await settle(); const count = observed.length
    await view.observeRecommendationExposure(); assert.equal(observed.length, count)
    view.activeTab.value = 'board'; await settle(); assert.ok(observed.length > count)
  } finally { view.unmount(); assert.ok(disconnected > 0) }
})

test('evidence projection keeps real positive/counter facts and uncertainty comments', () => {
  const analysis = { confidence_level: 'medium', support_percentage: 62, positive_evidence: Array.from({ length: 5 }, () => ({ dimension: 'theme', user_value: '悬疑', candidate_value: '推理', user_refs: ['one'] })),
    counter_evidence: [{ dimension: 'year', user_value: '新作', candidate_value: '旧作' }], uncertainties: ['尚无导演偏好证据'] }
  const view = setup('RecommendationEvidence.vue', { analysis, item: items(1)[0] }, 'groups, preview, confidence, support, scoreRatio')
  try {
    assert.equal(view.preview.value.length, 3)
    assert.equal(view.preview.value.at(-1).counter, true)
    assert.equal(view.preview.value[0].content, '题材风格 · 偏好「悬疑」与本片「推理」相符')
    assert.equal(view.groups.value[2].entries[0].content, analysis.uncertainties[0])
    assert.equal(view.confidence.value, '中置信'); assert.equal(view.support.value, '62%')
    view.props.item.fit_score = null; assert.equal(view.scoreRatio.value, 0)
  } finally { view.unmount() }
})

test('both evidence surfaces humanize backend dimensions, media enums and same-value counter facts', () => {
  const cases = [
    [{ dimension: 'type_weight', user_value: ' TV ', candidate_value: 'tv' }, false, '媒体类型 · 命中你常看的「剧集」偏好'],
    [{ dimension: 'theme_weight', user_value: '动画', candidate_value: ' 动画 ' }, true, '题材风格 · 你对「动画」曾有弃看或负向记录'],
    [{ dimension: 'media_type', user_value: 'movie', candidate_value: 'ANIME' }, false, '媒体类型 · 偏好「电影」与本片「动漫」相符'],
    [{ dimension: 'genre', user_value: '悬疑', candidate_value: '喜剧' }, true, '题材风格 · 偏好「悬疑」与本片「喜剧」存在分歧'],
    [{ dimension: 'any', user_value: ' ABC ', candidate_value: 'abc', direction: 'counter' }, true, '偏好特征 · 你对「abc」曾有弃看或负向记录'],
    [{ dimension: '', user_value: 'tv', candidate_value: '剧集' }, false, '偏好特征 · 命中你常看的「剧集」偏好'],
  ]
  for (const [evidence, counter, expected] of cases) {
    assert.equal(evidenceText(evidence, counter), expected)
    const analysis = { [counter ? 'counter_evidence' : 'positive_evidence']: [evidence] }
    const view = setup('RecommendationEvidence.vue', { analysis, item: items(1)[0] }, 'preview')
    try { assert.equal(view.preview.value[0].content, expected) } finally { view.unmount() }
  }
  for (const name of ['RecommendationEvidence.vue', 'AgentAnalysisDialog.vue']) {
    assert.match(read(name), /import .*evidenceText.*from '\.\/evidenceText\.js'/)
  }
  const dialog = setup('AgentAnalysisDialog.vue', { state: { currentAnalysis: () => null, operationState: () => ({}) } }, 'dimensionText',
    { useDisplay: () => ({ smAndDown: vue.ref(false) }) })
  try {
    assert.equal(dialog.dimensionText(['type', 'type_weight', 'media_type', 'theme', 'theme_weight', 'genre', 'tag', 'year_weight', 'rating_weight', 'any', '']),
      '媒体类型、媒体类型、媒体类型、题材风格、题材风格、题材风格、题材风格、年代、评分、偏好特征、偏好特征')
  } finally { dialog.unmount() }
  assert.equal(evidenceText(cases[4][0]), cases[4][2])
})

test('cinema backdrop stays inside its stage, imagery preserves upper framing and discovery removes duplicate score', () => {
  const { descriptor } = compiler.parse(read('Page.vue'))
  let backdropFound = false, podFound = false, duplicateScoreGuarded = false
  const walk = (node, ancestors = []) => {
    const classes = node.props?.find(prop => prop.name === 'class')?.value?.content || ''
    if (classes === 'ar-cinema__backdrop') {
      backdropFound = true
      assert.ok(ancestors.some(parent => parent.tag === 'article'))
    }
    if (classes === 'ar-cinema__pod') {
      podFound = true
      assert.ok(!ancestors.some(parent => parent.tag === 'article'))
    }
    if (classes === 'ar-page__analysis-score') {
      duplicateScoreGuarded = node.props.some(prop => prop.name === 'if' && prop.exp?.content === "viewMode === 'detail'")
    }
    for (const child of node.children || []) walk(child, [...ancestors, node])
  }
  walk(descriptor.template.ast)
  assert.ok(backdropFound && podFound && duplicateScoreGuarded)
  assert.doesNotMatch(descriptor.template.content, /ar-page__hero-rank/)
  for (const name of ['Page.vue', 'Dashboard.vue']) {
    const visit = node => {
      if (node.tag === 'VImg' && node.props.some(prop => prop.name === 'class' && /backdrop|filmstrip|film-image/.test(prop.value?.content))) {
        assert.ok(node.props.some(prop => prop.name === 'position' && prop.value?.content === '50% 22%'))
      }
      for (const child of node.children || []) visit(child)
    }
    visit(compiler.parse(read(name)).descriptor.template.ast)
  }
})


// Inspect parsed CSS declarations/contexts rather than accepting a matching word
// elsewhere in the file. Triple classes must survive Vue's real scoped compiler.
function stylesheet(name) {
  const source = compiler.parse(read(name)).descriptor.styles[0].content
  return compiler.compileStyle({ source, filename: name, id: 'layout-contract', scoped: false }).rawResult.root
}
function ruleIn(css, selector, context = '') {
  const found = []
  css.walkRules(rule => {
    if (rule.selector === selector && (rule.parent.type === 'root' ? context === '' : rule.parent.params === context)) found.push(rule)
  })
  assert.equal(found.length, 1, selector + ' in ' + context)
  return Object.fromEntries(found[0].nodes.filter(node => node.type === 'decl').map(node => [node.prop, node.value]))
}

test('host-sized dashboard keeps a complete flex chain, fixed footer and width/height container fallbacks', () => {
  const css = stylesheet('Dashboard.vue')
  const root = ruleIn(css, '.ar-dashboard.ar-dashboard.ar-dashboard')
  for (const [key, value] of Object.entries({ container: 'ar-dashboard / size', display: 'flex', 'flex-direction': 'column', height: '100%', 'max-height': '100%', 'min-height': '0', overflow: 'hidden' })) assert.equal(root[key], value)
  const content = ruleIn(css, '.ar-dashboard .ar-dashboard__content.ar-dashboard__content')
  for (const [key, value] of Object.entries({ flex: '1 1 auto', display: 'flex', 'min-height': '0', 'overflow-y': 'auto', 'scrollbar-width': 'none' })) assert.equal(content[key], value)
  assert.equal(ruleIn(css, '.ar-dashboard__hero').flex, '1 1 auto')
  assert.equal(ruleIn(css, '.ar-dashboard .ar-dashboard__footer.ar-dashboard__footer').flex, '0 0 auto')
  assert.equal(ruleIn(css, '.ar-dashboard__poster', 'ar-dashboard (max-width: 680px)')['flex-basis'], '104px')
  const compact = 'ar-dashboard (max-width: 520px) or (max-height: 430px)'
  assert.equal(ruleIn(css, '.ar-dashboard__poster', compact).display, 'none')
  assert.equal(ruleIn(css, '.ar-dashboard__rail', compact)['grid-template-columns'], 'repeat(5, minmax(105px, 1fr))')
  assert.equal(ruleIn(css, '.ar-dashboard__rail')['overflow-x'], 'auto')
  const compiled = compiler.compileStyle({ source: compiler.parse(read('Dashboard.vue')).descriptor.styles[0].content, filename: 'Dashboard.vue', id: 'data-v-sizing', scoped: true }).code
  assert.match(compiled, /\.ar-dashboard\.ar-dashboard\.ar-dashboard\[data-v-sizing\]/)
})

test('desktop discovery releases every clipping ancestor while dialog/mobile height remains bounded', () => {
  const css = stylesheet('Page.vue')
  const cinema = ruleIn(css, '.ar-cinema')
  assert.equal(cinema['aspect-ratio'], undefined)
  assert.equal(cinema['grid-template-columns'], 'minmax(0, 1.9fr) minmax(310px, 390px)')
  assert.equal(cinema.background, 'transparent'); assert.equal(cinema.padding, '0')
  const stage = ruleIn(css, '.ar-page__inspector--cinema .ar-page__hero')
  assert.equal(stage['min-height'], 'clamp(430px, 50vh, 520px)')
  assert.equal(stage['align-items'], 'flex-end')
  assert.equal(cinema.height, 'auto'); assert.equal(cinema.overflow, 'visible'); assert.equal(cinema['align-items'], 'stretch')
  const desktop = '(min-width: 761px)'
  assert.equal(ruleIn(css, '.ar-page.ar-page--app', desktop).height, 'auto')
  assert.equal(ruleIn(css, '.ar-page.ar-page--app', desktop).overflow, 'visible')
  assert.equal(ruleIn(css, '.ar-page--app .ar-page__content', desktop).overflow, 'visible')
  assert.equal(ruleIn(css, '.ar-page--app .ar-page__workspace', desktop).flex, '1 1 auto')
  assert.equal(ruleIn(css, '.ar-page').height, 'min(900px, calc(100dvh - 16px))')
  assert.equal(ruleIn(css, '.ar-page.ar-page--app', '(max-width: 760px)').height, 'calc(100dvh - var(--layout-navbar-block-size, 4rem) - 5rem)')
  assert.equal(ruleIn(stylesheet('AppPage.vue'), '.ar-app-page').overflow, 'visible')
  const card = ruleIn(stylesheet('AppPage.vue'), '.ar-app-page__settings-card.ar-app-page__settings-card.ar-app-page__settings-card')
  assert.equal(card.background, 'rgb(var(--v-theme-surface))')
  assert.ok(card.border)
})

test('cinema actions keep two labeled pills, a split feedback pill and a separate archive target on one mobile row', () => {
  const name = 'RecommendationActions.vue'
  const { descriptor } = compiler.parse(read(name))
  const elements = node => node.children.filter(child => child.tag)
  const [bar] = elements(descriptor.template.ast)
  const [subscribe, tmdb, group, archive] = elements(bar)
  assert.deepEqual([subscribe.tag, tmdb.tag, group.tag, archive.tag], ['VTooltip', 'VTooltip', 'div', 'VTooltip'])
  assert.equal(group.props.find(prop => prop.name === 'class').value.content, 'ar-actions__feedback-group')
  const feedback = elements(group)
  assert.deepEqual(feedback.map(child => child.tag), ['VTooltip', 'VTooltip'])
  const buttons = [subscribe, tmdb, ...feedback, archive].map(tooltip => elements(elements(tooltip)[0])[0])
  for (const [index, kind] of ['subscribe', 'tmdb', 'like', 'dislike', 'archive'].entries()) {
    const button = buttons[index]
    assert.equal(button.tag, 'VBtn')
    const classes = button.props.find(prop => prop.name === 'class').value.content.split(' ')
    assert.ok(classes.includes('ar-actions__button--' + kind))
    assert.equal(button.children.length, index < 2 ? 1 : 0)
  }

  const css = stylesheet(name)
  const base = '.ar-actions .ar-actions__button.ar-actions__button'
  const mobile = '(max-width: 520px)'
  assert.equal(ruleIn(css, base)['border-radius'], '999px')
  assert.equal(ruleIn(css, base).width, 'var(--ar-target)')
  assert.equal(ruleIn(css, base).height, 'var(--ar-target)')
  assert.equal(ruleIn(css, '.ar-actions')['--ar-target'], '40px')
  const glass = css.nodes.find(rule => rule.selectors?.includes('.ar-actions__feedback-group')
    && rule.selectors.includes('.ar-actions .ar-actions__button--tmdb'))
  assert.ok(glass)
  assert.equal(ruleIn(css, glass.selector)['border-radius'], '999px')
  assert.equal(ruleIn(css, glass.selector)['backdrop-filter'], 'blur(12px)')
  assert.equal(ruleIn(css, '.ar-actions__feedback-group').display, 'inline-flex')
  assert.equal(ruleIn(css, '.ar-actions__feedback-group::after').width, '1px')
  assert.equal(ruleIn(css, '.ar-actions .ar-actions__button--like[aria-pressed="true"]').color, 'var(--ar-like)')
  assert.equal(ruleIn(css, '.ar-actions .ar-actions__button--dislike[aria-pressed="true"]').color, 'var(--ar-dislike)')
  const row = ruleIn(css, '.ar-actions', mobile)
  const target = parseFloat(row['--ar-target'])
  assert.ok(target >= 38 && target <= 40)
  const labels = ['subscribe', 'tmdb'].map(kind => parseFloat(ruleIn(css, base + '--' + kind, mobile).width))
  const rowWidth = labels[0] + labels[1] + 3 * target + 3 * parseFloat(row.gap)
  // Page reserves 10px on each side of the content and 16px inside the hero.
  assert.ok(rowWidth <= 375 - 2 * (10 + 16))
})

test('cinema surfaces retain glass protection, poster depth, image motion opt-out and no private Vuetify overrides', () => {
  for (const name of ['Dashboard.vue', 'Page.vue', 'AppPage.vue', 'RecommendationActions.vue', 'RecommendationEvidence.vue']) {
    const css = stylesheet(name)
    css.walkRules(rule => assert.doesNotMatch(rule.selector, /\.(?:v-|mdi-)/, name))
    if (['Dashboard.vue', 'Page.vue'].includes(name)) {
      const poster = ruleIn(css, name === 'Dashboard.vue' ? '.ar-dashboard__poster' : '.ar-page__feature-poster')
      assert.equal(poster['aspect-ratio'], '2 / 3'); assert.ok(poster['box-shadow']); assert.ok(poster.border)
      const quote = ruleIn(css, name === 'Dashboard.vue' ? '.ar-dashboard__curator' : '.ar-page__curator')
      assert.equal(quote.background, 'transparent')
      assert.equal(quote['border-left'], (name === 'Page.vue' ? '2.5px' : '3px') + ' solid rgb(var(--v-theme-primary))')
      assert.equal(quote.border, '0'); assert.equal(quote['border-radius'], '0')
    }
  }
  const dashCss = stylesheet('Dashboard.vue')
  assert.equal(ruleIn(dashCss, '.ar-dashboard.ar-dashboard.ar-dashboard').background, 'transparent')
  assert.equal(ruleIn(dashCss, '.ar-dashboard__hero')['justify-content'], 'flex-end')
  const pageCss = stylesheet('Page.vue')
  assert.equal(ruleIn(pageCss, '.ar-filmstrip__card')['backdrop-filter'], 'blur(12px)')
  assert.equal(ruleIn(pageCss, '.ar-taste-ribbon')['backdrop-filter'], 'blur(12px)')
  assert.doesNotMatch(ruleIn(pageCss, '.ar-filmstrip__card').background, /--v-theme-surface/)
  assert.doesNotMatch(ruleIn(pageCss, '.ar-taste-ribbon').background, /--v-theme-surface/)
  assert.equal(ruleIn(pageCss, '.ar-page__copy-label')['white-space'], 'nowrap')
  assert.equal(ruleIn(pageCss, '.ar-page__ranking', 'ar-page (max-width: 760px)')['flex-direction'], 'row')
  assert.equal(ruleIn(pageCss, '.ar-page__hero-content', 'ar-page (max-width: 600px)')['grid-column'], '1 / -1')
  assert.equal(ruleIn(pageCss, '.ar-filmstrip')['grid-column'], '1 / -1')
  assert.equal(ruleIn(pageCss, '.ar-cinema__stage', 'ar-page (max-width: 1050px)').order, '1')
  assert.equal(ruleIn(pageCss, '.ar-filmstrip', 'ar-page (max-width: 1050px)').order, '2')
  assert.equal(ruleIn(pageCss, '.ar-page .ar-cinema__pod.ar-cinema__pod', 'ar-page (max-width: 1050px)').order, '3')
  const pod = ruleIn(stylesheet('RecommendationEvidence.vue'), '.ar-evidence--compact')
  assert.equal(pod['justify-content'], undefined)
  assert.doesNotMatch(pod.background, /--v-theme-surface/)
  const reduced = ruleIn(pageCss, '.ar-page .ar-filmstrip__image.ar-filmstrip__image, .ar-page .ar-filmstrip__card:hover .ar-filmstrip__image.ar-filmstrip__image', '(prefers-reduced-motion: reduce)')
  assert.equal(reduced.transform, 'none'); assert.equal(reduced.transition, 'none')
})

test('compact evidence never exceeds three facts and reserves the counter case without mutating full analysis', () => {
  for (const [positiveCount, counterCount] of [[8, 0], [8, 8], [1, 8], [0, 8], [0, 0]]) {
    const analysis = { positive_evidence: Array.from({ length: positiveCount }, (_, index) => ({ dimension: 'theme', user_value: '偏好' + index, candidate_value: '作品特征' + index })), counter_evidence: Array.from({ length: counterCount }, (_, index) => ({ dimension: 'year', user_value: '新作', candidate_value: '旧作' + index })) }
    const view = setup('RecommendationEvidence.vue', { compact: true, analysis, item: items(1)[0] }, 'groups, preview')
    try {
      assert.equal(view.preview.value.length, Math.min(3, positiveCount + counterCount))
      if (positiveCount) assert.ok(view.preview.value.some(entry => !entry.counter))
      if (counterCount) assert.ok(view.preview.value.some(entry => entry.counter))
      assert.equal(view.groups.value[0].entries.length, positiveCount)
      assert.equal(view.groups.value[1].entries.length, counterCount)
    } finally { view.unmount() }
  }
})

test('old observer callbacks cannot disconnect a newer board or report hidden content', async () => {
  const observers = [], events = []
  class Observer {
    constructor(callback) { this.callback = callback; observers.push(this) }
    observe() {}
    disconnect() { this.disconnected = true }
  }
  const view = page({}, { window: { IntersectionObserver: Observer } })
  view.state.recordBoardExposure = async ids => { events.push(ids) }
  try {
    setBoard(view)
    await settle()
    const old = observers.at(-1)
    view.state.board.value.revision++
    await settle()
    const latest = observers.at(-1)
    assert.notEqual(old, latest)
    old.callback([{ isIntersecting: true, intersectionRatio: 1 }])
    assert.equal(latest.disconnected, undefined)
    view.openWorkbench('profile')
    latest.callback([{ isIntersecting: true, intersectionRatio: 1 }])
    assert.equal(events.length, 0)
  } finally { view.unmount() }
})

test('tag failures, cancellations and concurrent edits preserve the correct draft', async () => {
  const view = page()
  const state = vue.markRaw(view.state)
  const profile = setup('ProfilePanel.vue', { state, runAction: view.runAction }, 'tagDrafts, addProfileTag')
  try {
    for (const error of [new Error('offline'), Object.assign(new Error(), { name: 'AbortError' })]) {
      state.updateProfileTag = async () => { throw error }
      profile.tagDrafts.positive = '保留'
      await profile.addProfileTag('positive')
      assert.equal(profile.tagDrafts.positive, '保留')
    }
    const pending = deferred()
    state.updateProfileTag = () => pending.promise
    const add = profile.addProfileTag('positive')
    profile.tagDrafts.positive = '新输入'
    pending.resolve({ changed: true })
    await add
    assert.equal(profile.tagDrafts.positive, '新输入')
    await profile.addProfileTag('positive')
    assert.equal(profile.tagDrafts.positive, '')
  } finally { profile.unmount(); view.unmount() }
})

const dialogDisplay = { useDisplay: () => ({ smAndDown: vue.ref(false) }) }

test('a pending chat poll cannot restart after close or disposal', async () => {
  for (const close of [true, false]) {
    const timers = new Map(), poll = deferred()
    const host = page()
    const state = vue.markRaw(host.state)
    state.conversation.value = { messages: [{ status: 'queued' }] }
    state.loadPendingCenter = async () => { throw new Error('offline') }
    let reads = 0
    state.loadConversation = async () => ++reads === 1 ? {} : poll.promise
    const chat = setup('CriticChatDialog.vue', { modelValue: true, state }, '', {
      ...dialogDisplay,
      setTimeout(callback) { timers.set(0, callback); return 0 },
      clearTimeout(key) { timers.delete(key) },
    })
    try {
      await settle()
      const callback = timers.get(0)
      timers.delete(0)
      const pending = callback()
      if (close) chat.props.modelValue = false
      else chat.unmount()
      poll.resolve({})
      await pending
      assert.equal(reads, 2)
      assert.equal(timers.size, 0)
    } finally { if (close) chat.unmount(); host.unmount() }
  }
})

test('chat ignores IME confirmation, blocks repeated Enter and keeps text typed during send', async () => {
  const sent = deferred(), calls = []
  const host = page({ api: { post(url, body) { calls.push(body); return sent.promise } } })
  const state = vue.markRaw(host.state)
  const chat = setup('CriticChatDialog.vue', { modelValue: true, state }, 'draft, send, handleEnter', dialogDisplay)
  try {
    chat.draft.value = '第一条'
    chat.handleEnter({ isComposing: true })
    assert.equal(calls.length, 0)
    const first = chat.send()
    await chat.send()
    chat.draft.value = '下一条'
    sent.resolve({ messages: [] })
    await first
    assert.equal(calls.length, 1)
    assert.equal(chat.draft.value, '下一条')
  } finally { chat.unmount(); host.unmount() }
})

test('late comment submission cannot close a new judgment or announce a duplicate success', async () => {
  const post = deferred()
  const host = page({ api: { get: async () => ({}), post: () => post.promise } })
  setBoard(host)
  const state = vue.markRaw(host.state)
  const dialog = setup('FeedbackCommentDialog.vue', { state, modelValue: true, item: items(1)[0] }, 'comment, submit', dialogDisplay)
  try {
    dialog.comment.value = '第一条'
    const first = dialog.submit()
    await dialog.submit()
    dialog.props.judgment = { label: '另一个判断' }
    dialog.comment.value = '新评论'
    post.resolve({ changed: true })
    await first
    assert.equal(dialog.comment.value, '新评论')
    assert.equal(dialog.events.length, 0)
  } finally { dialog.unmount(); host.unmount() }
})
