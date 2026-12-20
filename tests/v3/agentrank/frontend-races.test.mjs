import test from 'node:test'
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { useAgentRankState } from '../../../plugins.v3/agentrank/frontend/src/components/useAgentRankState.js'
import { boardNeedsRefreshAfterRun } from '../../../plugins.v3/agentrank/frontend/src/components/rankCache.js'
import { cleanTags, fitScoreText } from '../../../plugins.v3/agentrank/frontend/src/components/rankDisplay.js'
import { formatDuration } from '../../../plugins.v3/agentrank/frontend/src/components/historyDisplay.js'
import { supportText } from '../../../plugins.v3/agentrank/frontend/src/components/evidenceText.js'

const frontend = new URL('../../../plugins.v3/agentrank/frontend/', import.meta.url)
const vue = createRequire(new URL('package.json', frontend))('vue')

const fields = [
  'options', 'identities', 'identityOptions', 'selectedProfileId', 'selectedIdentity',
  'selectedUsername', 'agentDisplayName', 'overview', 'board', 'profile', 'runProgress', 'history',
  'historyMeta', 'boardHistory', 'boardHistoryMeta', 'loading', 'error', 'feedback', 'operations',
  'analyses', 'activity', 'conversation', 'conversationStatus', 'pendingCenter', 'processedCenter',
  'attribution', 'learningHealth', 'exportedData', 'fullResetConfirmation', 'isRunning',
]
const methods = [
  'operationState', 'clearOperationError', 'retryOperation', 'loadOptions', 'loadProfileData',
  'loadHistory', 'loadBoardHistory', 'loadRunProgress', 'refresh', 'archive',
  'reactToRecommendation', 'restore', 'deleteArchive', 'clearProfile', 'updateProfileTag',
  'subscribe', 'recordNativeDrawerOpened', 'recordBoardExposure',
  'recordRecommendationDetailOpened', 'recordConsumptionInteraction', 'currentAnalysis',
  'loadAnalysis', 'commentOnAnalysis', 'loadConversation', 'loadConversationStatus',
  'sendConversationMessage', 'retryConversationMessage', 'respondConversationCommand',
  'loadPendingCenter', 'respondPending', 'loadAttribution', 'loadLearningHealth',
  'verifyAttribution', 'loadDataExport', 'resetLearning', 'prepareFullReset', 'resetFull',
]

function fixture(t, api = {}) {
  const scope = vue.effectScope()
  const state = scope.run(() => useAgentRankState(api, 'AgentRank'))
  state.selectedProfileId.value = 'A'
  t.after(() => scope.stop())
  return { state, stop: () => scope.stop() }
}

test('shared state retains its complete public surface and reactive types', t => {
  const { state } = fixture(t)
  assert.deepEqual(Object.keys(state), [...fields, ...methods])
  for (const key of fields) {
    const check = ['loading', 'operations', 'analyses'].includes(key) ? vue.isReactive : vue.isRef
    assert.ok(check(state[key]), key)
  }
  for (const key of methods) assert.equal(typeof state[key], 'function', key)
})

test('dashboard refreshes a cached board only after a different completed run', () => {
  const board = { run_id: 'run-old' }
  assert.equal(boardNeedsRefreshAfterRun(board, { run_id: 'run-new', active: false }), true)
  assert.equal(boardNeedsRefreshAfterRun(board, { run_id: 'run-new', active: true }), false)
  assert.equal(boardNeedsRefreshAfterRun(board, { run_id: 'run-old', active: false }), false)
  assert.equal(boardNeedsRefreshAfterRun(board, { active: false }), false)
})

test('late progress cannot overwrite newer reads, a new run, A-B-A or a stopped scope', async t => {
  const requests = []
  const { state, stop } = fixture(t, {
    get: () => new Promise(resolve => requests.push(resolve)),
    post: async () => ({ active: true, run_id: 'started' }),
  })
  for (const change of ['read', 'refresh', 'profile', 'unmount']) {
    const pending = state.loadRunProgress()
    const release = requests.shift()
    if (change === 'read') {
      const next = state.loadRunProgress()
      requests.shift()({ run_id: 'latest', active: false })
      await next
    } else if (change === 'refresh') await state.refresh()
    else if (change === 'profile') {
      state.selectedProfileId.value = 'B'
      state.selectedProfileId.value = 'A'
    } else stop()
    const before = state.runProgress.value
    release({ run_id: 'late', active: true })
    await pending
    assert.equal(state.runProgress.value, before, change)
  }
})

test('a delayed overview cannot replace a paginated run history, including after refresh', async t => {
  const slow = Promise.withResolvers()
  const { state } = fixture(t, { get: path => path.endsWith('/overview')
    ? slow.promise : { items: [{ run_id: 'page-2' }], total: 23, page: 2, page_size: 10 } })
  const pending = state.loadProfileData()
  await state.loadHistory(2, 10)
  slow.resolve({ history: [{ run_id: 'preview' }] })
  await pending
  await state.loadProfileData('A', { force: true })
  assert.equal(state.history.value[0].run_id, 'page-2')
  assert.equal(state.historyMeta.value.page, 2)
  state.selectedProfileId.value = 'B'
  await state.loadProfileData()
  assert.equal(state.history.value[0].run_id, 'preview')
})

test('concurrent exposure is submitted once and old consumption cannot cross board revisions', async t => {
  const pending = Promise.withResolvers()
  let posts = 0
  const { state } = fixture(t, { post() { posts += 1; return pending.promise } })
  state.board.value = { run_id: 'r1', revision: 1 }
  const reads = [state.recordBoardExposure(['one']), state.recordBoardExposure(['one']),
    state.recordRecommendationDetailOpened('one'), state.recordConsumptionInteraction('like', 'one')]
  assert.equal(posts, 3)
  state.board.value.revision = 2
  pending.resolve({ consumption: 'prior', learning_health: { old: true } })
  await Promise.all(reads)
  assert.equal(state.board.value.consumption, undefined)
  assert.equal(state.learningHealth.value, null)
  await state.recordBoardExposure(['one'])
  await state.recordBoardExposure(['one'])
  assert.equal(posts, 4)
  assert.equal(state.board.value.consumption, 'prior')
})

test('duplicate sends and stale conversation or unread reads cannot undo a submitted message', async t => {
  const read = Promise.withResolvers(), send = Promise.withResolvers()
  let calls = 0
  const { state } = fixture(t, {
    get: () => read.promise,
    post() { calls += 1; return send.promise },
  })
  const pending = [state.loadConversation(), state.loadConversationStatus()]
  const first = state.sendConversationMessage('one')
  await state.sendConversationMessage('one')
  assert.equal(calls, 1)
  send.resolve({ messages: [{ content: 'one' }] })
  await first
  read.resolve({ messages: [], has_pending: false })
  await Promise.all(pending)
  assert.equal(state.conversation.value.messages[0].content, 'one')
  assert.equal(state.conversationStatus.value.has_pending, true)
})

test('commands, answers and resets do not reenter or start follow-up reads after A-B-A', async t => {
  for (const submit of [
    state => state.respondConversationCommand('first', 'confirm'),
    state => state.respondPending({ item_type: 'question', item_id: 'q' }, 'close'),
    state => state.resetFull('confirmation'),
    state => state.resetLearning(true),
    state => state.archive('one'),
  ]) {
    const pending = Promise.withResolvers()
    let reads = 0, posts = 0
    const { state } = fixture(t, {
      get() { reads += 1; return {} },
      post() { posts += 1; return pending.promise },
    })
    const responses = [submit(state), submit(state)]
    state.selectedProfileId.value = 'B'
    state.selectedProfileId.value = 'A'
    state.conversation.value = { messages: ['new'] }
    pending.resolve({ changed: true })
    await Promise.all(responses)
    assert.equal(posts, 1)
    assert.equal(reads, 0)
    assert.deepEqual(state.conversation.value.messages, ['new'])
    assert.equal(state.feedback.value, null)
  }
})

test('zero scores, empty values, duplicate tags and missing durations stay distinguishable', () => {
  for (const value of [0, '0']) {
    assert.equal(fitScoreText({ fit_score: value }), '0分')
    assert.equal(supportText(value), '0%')
    assert.equal(formatDuration(value), '0毫秒')
  }
  for (const value of [null, undefined, '', '  ', 'invalid', Infinity]) {
    assert.equal(fitScoreText({ fit_score: value }), '—')
    assert.equal(supportText(value), '—')
    assert.equal(formatDuration(value), '—')
  }
  assert.deepEqual(cleanTags([' 科幻 ', '科幻', '  ', false, null, '冒险']), ['科幻', '冒险'])
  assert.deepEqual(cleanTags('invalid'), [])
})
