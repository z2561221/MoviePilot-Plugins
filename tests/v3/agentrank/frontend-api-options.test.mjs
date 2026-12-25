import assert from 'node:assert/strict'
import test from 'node:test'
import { createRequire } from 'node:module'
import { getPluginApi, postPluginApi } from '../../../plugins.v3/agentrank/frontend/src/components/api.js'
import { useAgentRankState } from '../../../plugins.v3/agentrank/frontend/src/components/useAgentRankState.js'

const frontend = new URL('../../../plugins.v3/agentrank/frontend/', import.meta.url)
const vue = createRequire(new URL('package.json', frontend))('vue')

test('GET and POST plugin API wrappers preserve host request options', async () => {
  const calls = []
  const api = {
    async get(path, options) {
      calls.push({ method: 'get', path, options })
      return { ok: true }
    },
    async post(path, payload, options) {
      calls.push({ method: 'post', path, payload, options })
      return { ok: true }
    },
  }

  await getPluginApi(api, 'AgentRank', 'run-progress', { profile_id: 'A' }, { feedback: 'silent' })
  await postPluginApi(api, 'AgentRank', 'feedback', { kind: 'like' }, { feedback: 'silent' })

  assert.deepEqual(calls, [
    {
      method: 'get',
      path: 'plugin/AgentRank/run-progress',
      options: { feedback: 'silent', params: { profile_id: 'A' } },
    },
    {
      method: 'post',
      path: 'plugin/AgentRank/feedback',
      payload: { kind: 'like' },
      options: { feedback: 'silent' },
    },
  ])
})

test('background progress and conversation-status reads request silent host feedback', async t => {
  const calls = []
  const api = {
    async get(path, options) {
      calls.push({ path, options })
      if (path.endsWith('/run-progress')) return { run_id: 'run-1', active: false }
      if (path.endsWith('/conversation/status')) return { has_pending: false }
      throw new Error('unexpected GET ' + path)
    },
    async post() { throw new Error('unexpected POST') },
  }
  const scope = vue.effectScope()
  const state = scope.run(() => useAgentRankState(api, 'AgentRank'))
  state.selectedProfileId.value = 'A'
  t.after(() => scope.stop())

  await Promise.all([
    state.loadRunProgress(),
    state.loadConversationStatus(),
  ])

  assert.deepEqual(calls.map(({ path, options }) => ({
    route: path.split('/').slice(2).join('/'),
    params: options.params,
    feedback: options.feedback,
  })), [
    { route: 'run-progress', params: { profile_id: 'A' }, feedback: 'silent' },
    { route: 'conversation/status', params: { profile_id: 'A' }, feedback: 'silent' },
  ])
})
