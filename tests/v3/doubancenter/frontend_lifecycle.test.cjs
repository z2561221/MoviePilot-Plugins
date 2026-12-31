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
const tick = async () => { await vue.nextTick(); await Promise.resolve(); await Promise.resolve() }
function sdkWith(api, extra = {}) {
  return {apiVersion:1,hostVersion:'test',context:{pluginId:'SdkDouban'},capabilities:['api'],
    supports:()=>false,api,...extra}
}
test('SDK订阅优先，拒绝和取消都不再走旧订阅或后台订阅',async()=>{
 for(const code of ['PERMISSION_DENIED','CANCELLED','HOST_DISPOSED','success']){
  let old=0,opened=0,posted=0
  const api={get:async url=>url.includes('resolve_media')?ok({title:'Lab',tmdbid:1}):ok({}),
    post:async()=>{posted++;return ok({})}}
  const hostSdk=sdkWith(api,{supports:cap=>cap==='subscription.create',
    subscriptions:{create:async()=>{opened++;return code==='success'?{success:true}:{success:false,code,message:'denied'}}}})
  const f=await mount('Dashboard.vue',vue.reactive({hostSdk,nativeSubscribe:async()=>{old++;return{success:true}}}))
  try {
    await f.state.showActionDialog('tv_global',{title:'Lab',tmdbid:1})
    await f.state.doSubscribe()
    assert.equal(opened,1);assert.equal(old,0);assert.equal(posted,0)
    if(code==='success')assert.match(f.state.subscribeResult,/已打开/)
    if(code==='CANCELLED'||code==='HOST_DISPOSED')assert.equal(f.state.subscribeResult,'')
    if(code==='PERMISSION_DENIED')assert.match(f.state.subscribeResult,/denied/)
  } finally {f.app.unmount()}
 }
})
test('SDK动态API切换使仪表旧回包失效并重读当前实例',async()=>{
 const pending=[]
 const first={get:()=>new Promise(r=>{pending.push(r)})}
 const owner=vue.reactive({api:first,id:'First'})
 const sdk=sdkWith(first)
 Object.defineProperty(sdk,'api',{get:()=>owner.api})
 Object.defineProperty(sdk,'context',{get:()=>({pluginId:owner.id})})
 const paths=[]
 const f=await mount('Dashboard.vue',vue.reactive({hostSdk:sdk}),{keepAlive:true})
 try {
  owner.id='Second'
  owner.api={get:async path=>{paths.push(path);return ok(path.endsWith('/rank_history')?{tv_global:[{title:'new'}]}:{})}}
  await tick();await tick()
  pending.forEach(finish=>finish(ok({tv_global:[{title:'old'}]})))
  await tick()
  assert.ok(paths.every(p=>p.includes('/Second/')))
  assert.equal(f.state.rankHistory.tv_global[0].title,'new')
 } finally {f.app.unmount()}
})

async function load(file) {
  const context = vm.createContext({ console, setTimeout, clearTimeout, AbortController, URLSearchParams, URL })
  const cache = new Map()
  const vueModule = new vm.SyntheticModule(Object.keys(vue), function () {
    for (const [key, value] of Object.entries(vue)) this.setExport(key, value)
  }, { context })
  function read(file) {
    if (cache.has(file)) return cache.get(file)
    let code = fs.readFileSync(file, 'utf8')
    if (file.endsWith('.vue')) {
      const { descriptor } = compiler.parse(code, { filename: file })
      code = compiler.compileScript(descriptor, { id: 'dc-lifecycle-test' }).content
    }
    const module = new vm.SourceTextModule(code, { context, identifier: file })
    cache.set(file, module)
    return module
  }
  const module = read(path.join(root, 'src/components', file))
  // Let VM link the complete graph once, including shared panel composables.
  await module.link((name, parent) => {
    if (name === 'vue') return vueModule
    let target = path.resolve(path.dirname(parent.identifier), name)
    if (!path.extname(target)) target += '.js'
    return read(target)
  })
  await module.evaluate()
  return module.namespace
}

async function mount(file, props, { keepAlive = false } = {}) {
  // Authorize the maintenance scenarios without mixing permission probes into
  // their deferred data reads. Permission denial has separate regressions.
  if (props.api) {
    const get = props.api.get?.bind(props.api)
    props.api = { ...props.api, get: url => url.endsWith('/permissions') ? Promise.resolve(ok({ can_manage: true })) : get?.(url) }
  }
  const module = await load(file)
  let state
  const component = { ...module.default, setup(props, context) {
    state = vue.proxyRefs(module.default.setup(props, context))
    return () => null
  } }
  const before = [], after = []
  const register = list => fn => { list.push(fn); return () => list.splice(list.indexOf(fn), 1) }
  const renderer = vue.createRenderer({
    createElement: () => ({}), createText: () => ({}), createComment: () => ({}),
    insert() {}, remove() {}, setText() {}, setElementText() {}, patchProp() {},
    parentNode: () => null, nextSibling: () => null,
  })
  const visible = vue.ref(true)
  const app = renderer.createApp({ render: () => keepAlive
    ? vue.h(vue.KeepAlive, null, { default: () => visible.value ? vue.h(component, props) : null })
    : vue.h(component, props) })
  app.config.globalProperties.$router = { beforeEach: register(before), afterEach: register(after) }
  app.mount({})
  await tick()
  return { state, app, before, after, visible,
    leave: () => [...before].forEach(fn => fn({ path: '/else' }, { path: '/plugin' })),
    finish: failure => Promise.all([...after].map(fn => fn({ path: '/else' }, { path: '/plugin' }, failure))),
  }
}

test('删除旧实例的回执不回写、不刷新新实例且不清除新操作状态', async () => {
  const { usePageRuntime } = await load('page/usePageRuntime.js')
  const id = vue.ref('DoubanCenter'), pending = [], reads = []
  const api = { post: () => new Promise(resolve => pending.push(resolve)), get: url => { reads.push(url); return Promise.resolve(ok(null)) } }
  const scope = vue.effectScope()
  const page = scope.run(() => usePageRuntime({ api: () => api, pluginId: () => id.value, nativeSubscribe: () => null, canManage: () => true }))
  try {
    const old = page.deleteArchive({ id: 'old' }, 0)
    id.value = 'DoubanCenterClone'
    const readsAfterSwitch = reads.length
    const next = page.deleteArchive({ id: 'new' }, 1)
    pending[0](ok(null)); await old
    assert.equal(reads.length, readsAfterSwitch)
    assert.notEqual(page.actionKey, '')
    assert.equal(page.actionMessage, '')
    pending[1](ok(null)); await next
    assert.equal(reads.length, readsAfterSwitch + 6)
    assert.equal(page.actionKey, '')
  } finally { scope.stop() }
})

for (const mode of ['leave', 'unmount', 'switch']) {
  test(`仪表盘识别未返回时 ${mode} 不打开原生订阅`, async () => {
    let resolveMedia, opened = 0
    const props = vue.reactive({ pluginId: 'DoubanCenter', config: {}, nativeSubscribe: async () => { opened++; return { success: true } },
      api: { get: url => url.includes('resolve_media') ? new Promise(r => { resolveMedia = r }) : Promise.resolve(ok({})) } })
    const f = await mount('Dashboard.vue', props)
    try {
      await f.state.showActionDialog('tv_global', { title: 'Old', tmdbid: 1 })
      const request = f.state.doSubscribe()
      await tick()
      if (mode === 'leave') f.leave()
      if (mode === 'unmount') f.app.unmount()
      if (mode === 'switch') { props.pluginId = 'DoubanCenterClone'; await tick() }
      resolveMedia(ok({ title: 'Old', tmdbid: 1 })); await request
      assert.equal(opened, 0)
      assert.equal(f.state.subscribeResult, '')
    } finally { if (mode !== 'unmount') f.app.unmount() }
    assert.equal(f.before.length, 0)
  })
}

test('榜单刷新已发出后离页，不再回写结果或追加刷新', async () => {
  let resolveRefresh, posts = 0
  const props = vue.reactive({ pluginId: 'DoubanCenter', config: {}, api: {
    get: async () => ok({}),
    post: () => { posts++; return new Promise(resolve => { resolveRefresh = resolve }) },
  } })
  const f = await mount('Dashboard.vue', props)
  try {
    const run = f.state.refreshDashboard(); await tick(); f.leave()
    resolveRefresh(ok({ tv_global: [{ title: 'stale' }] })); await run
    assert.equal(posts, 1)
    assert.equal(f.state.refreshing, false)
    assert.equal(f.state.refreshResult, '')
    assert.equal(f.state.rankHistory.tv_global, undefined)
  } finally { f.app.unmount() }
})

test('仪表盘切换到已有 TMDB 的条目不遗留识别锁', async () => {
  let resolveMedia
  const f = await mount('Dashboard.vue', vue.reactive({ pluginId: 'DoubanCenter', api: {
    get: url => url.includes('resolve_media') ? new Promise(r => { resolveMedia = r }) : Promise.resolve(ok({})),
  } }))
  try {
    const first = f.state.showActionDialog('bangumi', { title: 'A' }); await tick()
    f.state.showDialog = false
    await f.state.showActionDialog('tv_global', { title: 'B', tmdbid: 2 })
    resolveMedia(ok({ title: 'A', tmdbid: 1 })); await first
    assert.equal(f.state.dialogResolving, false)
    assert.equal(f.state.dialogItem.item.title, 'B')
  } finally { f.app.unmount() }
})

test('侧栏设置旧响应不能带入新实例，旧保存回执不能关闭新状态', async () => {
  let read, write
  const props = vue.reactive({ pluginId: 'DoubanCenter', api: {
    get: () => new Promise(r => { read = r }), put: () => new Promise(r => { write = r }),
  } })
  const f = await mount('AppPage.vue', props)
  try {
    const opening = f.state.openSettings(); props.pluginId = 'Clone'; await tick()
    read(ok({ secret: 'old-config' })); await opening
    assert.equal(f.state.settingsDialog, false)
    assert.equal(f.state.settingsConfig.secret, undefined)
    const saving = f.state.saveSettings({ enabled: true }); f.leave()
    write(ok(null)); await saving
    assert.equal(f.state.pageKey, 0)
    assert.equal(f.state.snackbar.show, false)
  } finally { f.app.unmount() }
})

test('特别篇季号 0 同时进入识别与订阅请求', async () => {
  const { useRankMediaActions } = await load('useRankMediaActions.js')
  const requests = []
  const api = { get: async url => { requests.push(url); return ok({ title: 'Special', season: 0 }) }, post: async url => { requests.push(url); return ok({}) } }
  const actions = useRankMediaActions({ api, pluginId: 'DoubanCenter', rankNameOf: () => 'TV' })
  await actions.resolveRankMedia('tv_global', { title: 'Special', season: 0 })
  await actions.requestRankSubscription('tv_global', { title: 'Special', season: 0 })
  assert.equal(requests.length, 2)
  assert.ok(requests.every(url => /[?&]season=0(?:&|$)/.test(url)))
})

for (const failure of [undefined, { type: 'aborted' }]) {
  test(`导航${failure ? '取消' : '成功复用'}后恢复新请求，旧回执仍然失效`, async () => {
    const reads = []
    const f = await mount('AppPage.vue', vue.reactive({ pluginId: 'DoubanCenter',
      api: { get: () => new Promise(resolve => reads.push(resolve)) },
    }))
    try {
      const old = f.state.openSettings()
      f.leave(); await f.finish(failure)
      const current = f.state.openSettings()
      assert.equal(reads.length, 2)
      reads[0](ok({ name: 'old' })); await old
      assert.equal(f.state.loadingSettings, true)
      assert.equal(f.state.settingsDialog, false)
      reads[1](ok({ name: 'current' })); await current
      assert.equal(f.state.settingsConfig.name, 'current')
      assert.equal(f.state.loadingSettings, false)
    } finally { f.app.unmount() }
  })
}

test('KeepAlive 失活后其他导航不能复活旧组件，重新激活允许新读取', async () => {
  let reads = 0
  const f = await mount('AppPage.vue', vue.reactive({ pluginId: 'DoubanCenter',
    api: { get: async () => { reads++; return ok({}) } },
  }), { keepAlive: true })
  try {
    f.leave(); f.visible.value = false; await tick(); await f.finish()
    await f.finish({ type: 'aborted' })
    await f.state.openSettings()
    assert.equal(reads, 0)
    f.visible.value = true; await tick()
    await f.state.openSettings()
    assert.equal(reads, 1)
  } finally { f.app.unmount() }
  assert.equal(f.before.length, 0)
  assert.equal(f.after.length, 0)
})

test('请求归属失效时清理等待与延迟反馈，旧代次不因恢复而复活', async () => {
  const { useRequestScope } = await load('useRequestScope.js')
  const scope = vue.effectScope(), id = vue.ref('DoubanCenter')
  const requests = scope.run(() => useRequestScope(() => id.value))
  let callbacks = 0
  const old = requests.capture()
  const waiting = requests.wait(60000)
  requests.later(() => { callbacks++ }, 60000)
  requests.pause()
  assert.equal(await waiting, false)
  requests.resume(); await tick()
  assert.equal(old(), false)
  assert.equal(requests.capture()(), true)
  assert.equal(callbacks, 0)
  scope.stop(); requests.resume()
  assert.equal(requests.isActive(), false)
})

test('配置总览旧实例响应不得覆盖新实例或清除新 loading', async () => {
  const { useConfigForm } = await load('config/useConfigForm.js')
  const scope = vue.effectScope(), id = vue.ref('DoubanCenter'), pending = []
  const client = { get: () => new Promise(r => pending.push(r)) }
  const config = scope.run(() => useConfigForm({ api: () => client,
    pluginId: () => id.value, initialConfig: () => ({}), emit() {},
  }))
  try {
    const old = config.loadOverview()
    id.value = 'Clone'
    const current = config.loadOverview()
    pending[0](ok({ cards: ['old'] })); await old
    assert.equal(config.loadingOverview, true)
    pending[1](ok({ cards: ['current'] })); await current
    assert.equal(config.overview.cards[0], 'current')
    assert.equal(config.loadingOverview, false)
  } finally { scope.stop() }
})

test('榜单数量填零、留空和旧配置反复保存后仍为零，缺省保持默认值', async () => {
  const { useConfigForm } = await load('config/useConfigForm.js')
  const client = {}
  let saved = { enabled: true, rank_configs: {
    coming: { enabled: true, count: '0' },
    movie_weekly: { enabled: true, count: '' },
    tv_real_time: { enabled: true, count: null },
    tv_global: { enabled: true, count: 10 },
  } }
  for (let round = 0; round < 3; round++) {
    const scope = vue.effectScope()
    const initial = saved
    const config = scope.run(() => useConfigForm({
      api: () => client, pluginId: () => 'DoubanCenter', initialConfig: () => initial,
      emit: (event, value) => { if (event === 'save') saved = value },
    }))
    try {
      const ranks = config.form.rank_configs
      assert.equal(ranks.coming.count, 0)
      assert.equal(ranks.movie_weekly.count, 0)
      assert.equal(ranks.tv_real_time.count, 0)
      assert.equal(ranks.bangumi.count, round === 0 ? 1 : 0)
      assert.equal(ranks.tv_chinese.count, round === 0 ? 1 : 0)
      if (round === 0) {
        ranks.bangumi.count = ''
        ranks.tv_chinese.count = 0
      }
      config.saveConfig()
      assert.equal(saved.rank_configs.bangumi.count, 0)
      assert.equal(saved.rank_configs.tv_chinese.count, 0)
      assert.equal(saved.rank_configs.tv_global.count, 10)
    } finally { scope.stop() }
  }
})

test('榜单通知默认关闭，分类按需加载且保留用户草稿', async () => {
  const { useConfigForm } = await load('config/useConfigForm.js')
  const scope = vue.effectScope(), pending = [], emitted = []
  const client = { get: url => new Promise(resolve => pending.push({ url, resolve })) }
  const config = scope.run(() => useConfigForm({
    api: () => client,
    pluginId: () => 'DoubanCenter', initialConfig: () => ({}), emit: (...args) => emitted.push(args),
  }))
  try {
    assert.equal(config.form.notify, false)
    assert.equal(config.form.notification_type, 'Plugin')
    assert.equal(pending.length, 0)
    config.selectMain('rank')
    assert.match(pending[0].url, /DoubanCenter\/config$/)
    config.form.notify = true
    config.form.notification_type = 'Subscribe'
    pending[0].resolve(ok({ notification_type_options: [{ title: '订阅', value: 'Subscribe' }] }))
    await tick()
    assert.equal(config.notificationTypeOptions[0].value, 'Subscribe')
    assert.equal(config.form.notify, true)
    assert.equal(config.form.notification_type, 'Subscribe')
    assert.equal(emitted.length, 0)
    config.saveConfig()
    assert.ok(emitted.some(([, value]) => value.notify === true && value.notification_type === 'Subscribe'))
  } finally { scope.stop() }
})

test('通知分类旧请求不能覆盖新实例，失败保持安全默认项', async () => {
  const { useConfigForm } = await load('config/useConfigForm.js')
  const scope = vue.effectScope(), id = vue.ref('DoubanCenter'), pending = []
  const client = { get: () => new Promise(r => pending.push(r)) }
  const config = scope.run(() => useConfigForm({ api: () => client,
    pluginId: () => id.value, initialConfig: () => ({}), emit() {},
  }))
  try {
    const old = config.loadNotificationOptions()
    id.value = 'Clone'
    const current = config.loadNotificationOptions()
    pending[0](ok({ notification_type_options: [{ title: '旧分类', value: 'Old' }] })); await old
    assert.equal(config.notificationTypeOptions[0].value, 'Plugin')
    pending[1]({ success: false }); await current
    assert.equal(config.notificationTypeOptions[0].value, 'Plugin')
    const cancelled = config.loadNotificationOptions()
    scope.stop()
    pending[2](ok({ notification_type_options: [{ title: '无效', value: 'Invalid' }] })); await cancelled
    assert.equal(config.notificationTypeOptions[0].value, 'Plugin')
  } finally { scope.stop() }
})


test('管理权限随API和实例变化，旧授权及失败均不能开放按钮', async () => {
  const { useManagementPermissions } = await load('useManagementPermissions.js')
  const id = vue.ref('A'), requests = []
  const client = vue.ref({ get: () => new Promise((resolve, reject) => requests.push({ resolve, reject })) })
  const scope = vue.effectScope()
  const access = scope.run(() => useManagementPermissions(() => client.value, () => id.value))
  try {
    id.value = 'B'; await tick()
    requests[0].resolve(ok({ can_manage: true })); await tick()
    assert.equal(access.canManage.value, false)
    requests[1].resolve(ok({ can_manage: true })); await tick()
    assert.equal(access.canManage.value, true)
    client.value = { get: async () => { throw new Error('offline') } }; await tick()
    assert.equal(access.canManage.value, false)
    assert.match(access.permissionError.value, /权限读取失败/)
  } finally { scope.stop() }
})


test('刷新榜单不等待时间线，旧榜单回包不覆盖新结果且时间线仍可完成', async () => {
  let resolveFolio, resolveRank
  const posts = []
  const props = vue.reactive({ pluginId: 'DoubanCenter', config: {}, api: {
    get: url => {
      if (url.endsWith('/folio_data')) return new Promise(resolve => { resolveFolio = resolve })
      if (url.endsWith('/rank_history')) return new Promise(resolve => { resolveRank = resolve })
      return Promise.resolve(ok({ can_manage: true }))
    },
    post: async url => { posts.push(url); return ok({ tv_global: [{ title: 'fresh' }] }) },
  } })
  const f = await mount('Dashboard.vue', props)
  try {
    assert.equal(typeof resolveFolio, 'function')
    const request = f.state.refreshDashboard()
    await tick()
    assert.equal(posts.length, 1)
    assert.match(posts[0], /refresh_rss$/)
    await request
    assert.equal(f.state.rankHistory.tv_global[0].title, 'fresh')
    resolveRank(ok({ tv_global: [{ title: 'stale' }] }))
    resolveFolio(ok({ movie: { timestamp: '2026-11-01 00:00:00', subject_name: 'movie' } }))
    await tick(); await tick()
    assert.equal(f.state.rankHistory.tv_global[0].title, 'fresh')
    assert.equal(f.state.folioData.movie.subject_name, 'movie')
  } finally {
    resolveRank?.(ok({})); resolveFolio?.(ok({}))
    f.app.unmount()
  }
})

test('刷新期间开始的页面读取也不能覆盖已刷新的榜单', async () => {
  let resolveRefresh, defer = false
  const ranks = []
  const props = vue.reactive({ pluginId: 'DoubanCenter', config: {}, api: {
    get: url => defer && url.endsWith('/rank_history')
      ? new Promise(resolve => ranks.push(resolve)) : Promise.resolve(ok({})),
    post: () => new Promise(resolve => { resolveRefresh = resolve }),
  } })
  const f = await mount('Dashboard.vue', props)
  try {
    await tick()
    const refresh = f.state.refreshDashboard()
    defer = true
    const read = f.state.load(); await tick()
    resolveRefresh(ok({ tv_global: [{ title: 'fresh' }] })); await refresh
    ranks[0](ok({ tv_global: [{ title: 'stale' }] })); await read
    assert.equal(f.state.rankHistory.tv_global[0].title, 'fresh')
  } finally { f.app.unmount() }
})

test('刷新失败仍接收正常加载的榜单快照', async () => {
  let resolveRank
  const props = vue.reactive({ pluginId: 'DoubanCenter', config: {}, api: {
    get: url => url.endsWith('/rank_history')
      ? new Promise(resolve => { resolveRank = resolve }) : Promise.resolve(ok({})),
    post: async () => ({ success: false, message: 'offline', data: null }),
  } })
  const f = await mount('Dashboard.vue', props)
  try {
    await f.state.refreshDashboard()
    resolveRank(ok({ tv_global: [{ title: 'cached' }] })); await tick(); await tick()
    assert.equal(f.state.rankHistory.tv_global[0].title, 'cached')
    assert.equal(f.state.refreshResult, 'offline')
  } finally { f.app.unmount() }
})
