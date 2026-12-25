import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { useAgentRankState } from '../../../plugins.v3/agentrank/frontend/src/components/useAgentRankState.js'
import { isApiRequestCancellation } from '../../../plugins.v3/agentrank/frontend/src/components/api.js'

const frontend = new URL('../../../plugins.v3/agentrank/frontend/', import.meta.url)
const vue = createRequire(new URL('package.json', frontend))('vue')
const source = readFileSync(new URL('src/components/Page.vue', frontend), 'utf8')
const handlers = source.slice(source.indexOf('async function refreshPageData()'), source.indexOf('async function runAction('))

function fixture(api) {
  const scope = vue.effectScope()
  const state = scope.run(() => useAgentRankState(api, 'AgentRank'))
  state.selectedProfileId.value = 'profile-a'
  const context = {
    state, pageRefreshing: vue.ref(false), snackbar: vue.ref({ show: false }),
    activeTab: vue.ref('board'), historyPage: vue.ref(2), historyPageSize: 15,
    boardHistoryPage: vue.ref(3), boardHistoryPageSize: 10,
    scheduleRunProgressPoll() {}, isApiRequestCancellation,
  }
  const actions = new Function(...Object.keys(context),
    'let pageUnmounted = false; let profileRevision = 0; ' + source.slice(source.indexOf('function captureProfile()'), source.indexOf('const recommendations =')) + '\n' + handlers +
    '\nreturn { refreshPageData, handleRefresh, leave: () => { pageUnmounted = true } }')(...Object.values(context))
  return { ...context, ...actions, stop: () => scope.stop() }
}

function host(overrides = {}) {
  const calls = []
  return { calls, api: {
    get: async (path, options) => {
      calls.push({ method: 'GET', path, options })
      if (overrides.get) await overrides.get(path)
      if (path.endsWith('/options')) return { success: true, message: 'ok', data: {
        config: { emby_identities: [
          { profile_id: 'profile-a', username: '甲' },
          { profile_id: 'profile-b', username: '乙' },
        ] },
      } }
      if (path.endsWith('/overview')) return { success: true, message: 'ok', data: { board: { recommendations: [] } } }
      return { success: true, message: 'ok', data: { active: false, items: [], total: 0 } }
    },
    post: async (path, body) => {
      calls.push({ method: 'POST', path, body })
      if (overrides.post) return overrides.post(path, body)
      return { success: true, message: 'ok', data: { active: true, run_id: 'new-run' } }
    },
  } }
}

test('页面刷新只读取结果并保留当前记录分页；不会生成新榜单', async () => {
  for (const tab of ['board', 'history', 'board-history']) {
    const remote = host(), view = fixture(remote.api)
    try {
      await vue.nextTick()
      view.activeTab.value = tab
      await view.refreshPageData()
      assert.equal(view.snackbar.value.message, '页面数据已刷新')
      assert.equal(view.pageRefreshing.value, false)
      assert.ok(remote.calls.every(call => call.method === 'GET'))
      for (const endpoint of ['options', 'overview', 'run-progress', 'pending', 'conversation/status']) {
        assert.ok(remote.calls.some(call => call.path.endsWith('/' + endpoint)), endpoint)
      }
      if (tab === 'history') assert.ok(remote.calls.some(call => call.path.endsWith('/run-history') && call.options.params.page === 2))
      if (tab === 'board-history') assert.ok(remote.calls.some(call => call.path.endsWith('/board-history') && call.options.params.page === 3))
    } finally { view.stop() }
  }
})

test('生成入口启动原推荐任务，运行中及其他操作忙时不重复提交', async () => {
  const remote = host(), view = fixture(remote.api)
  try {
    await vue.nextTick()
    await view.handleRefresh()
    await view.handleRefresh()
    assert.equal(remote.calls.filter(call => call.method === 'POST').length, 1)
    const call = remote.calls.find(call => call.method === 'POST')
    assert.ok(call.path.endsWith('/refresh'))
    assert.deepEqual(call.body, { profile_id: 'profile-a' })
    assert.equal(view.snackbar.value.message, '榜单生成已开始')
    view.state.runProgress.value.active = false
    view.state.loading.action = 'save'
    await view.handleRefresh()
    assert.equal(remote.calls.filter(call => call.method === 'POST').length, 1)
  } finally { view.stop() }
})

test('刷新重入只请求一次；切换画像或离开后不提示旧请求成功', async () => {
  for (const change of ['profile', 'leave']) {
    let finish
    const remote = host({ get: path => path.endsWith('/options') ? new Promise(resolve => { finish = resolve }) : undefined })
    const view = fixture(remote.api)
    try {
      await vue.nextTick()
      const pending = view.refreshPageData()
      await view.refreshPageData()
      assert.equal(remote.calls.length, 1)
      if (change === 'profile') view.state.selectedProfileId.value = 'profile-b'
      else view.leave()
      finish()
      await pending
      assert.equal(view.snackbar.value.show, false)
      assert.equal(view.pageRefreshing.value, false)
      assert.equal(remote.calls.length, 1)
    } finally { view.stop() }
  }
})

test('普通刷新取消静默，真实错误说明失败，均解除忙状态', async () => {
  for (const cancelled of [true, false]) {
    const error = Object.assign(new Error('offline'), cancelled ? { name: 'AbortError' } : {})
    const remote = host({ get: async () => { throw error } }), view = fixture(remote.api)
    try {
      await vue.nextTick()
      await view.refreshPageData()
      assert.equal(view.snackbar.value.show, !cancelled)
      if (!cancelled) assert.equal(view.snackbar.value.color, 'error')
      assert.equal(view.pageRefreshing.value, false)
    } finally { view.stop() }
  }
})
