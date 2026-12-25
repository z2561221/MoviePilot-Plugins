import { computed, onScopeDispose, reactive, ref, watch } from 'vue'
import { getPluginApi, postPluginApi, isApiRequestCancellation } from './api.js'
import { createRankCache, sharedCacheFor, emptyBoard, emptyProfile, emptyRunProgress } from './rankCache.js'
import { createRankFeedback } from './rankFeedback.js'
import { createRankConversation, emptyConversation, emptyConversationStatus, emptyPendingCenter } from './rankConversation.js'
import { createRankData, emptyAttribution } from './rankData.js'

const ACTIVITY_LIMIT = 50
const OPERATION_CACHE_LIMIT = 128

/**
 * 统一管理 AgentRank Emby identity 选择、只读数据与变更动作。
 */
export function useAgentRankState(api, pluginId, { boardOnly = false } = {}) {
  const sharedCache = sharedCacheFor(api, pluginId)
  const getApi = (path, params = {}, options = {}) => getPluginApi(api, pluginId, path, params, options)
  const postApi = (path, payload = {}, options = {}) => postPluginApi(api, pluginId, path, payload, options)
  const options = ref({ emby_identities: [], default_profile_id: '', config: {} })
  const selectedProfileId = ref('')
  const overview = ref(null)
  const board = ref(null)
  const profile = ref(null)
  const runProgress = ref(emptyRunProgress(''))
  const history = ref([])
  const historyMeta = ref({ total: 0, page: 1, page_size: 15 })
  const boardHistory = ref([])
  const boardHistoryMeta = ref({
    total: 0,
    page: 1,
    page_size: 10,
    notice: '',
    legacy_fallback: false,
  })
  const loading = reactive({ options: false, data: false, action: '' })
  const error = ref(null)
  const feedback = ref(null)
  const operations = reactive({})
  const analyses = reactive({})
  const activity = ref([])
  const conversation = ref(emptyConversation())
  const conversationStatus = ref(emptyConversationStatus())
  const pendingCenter = ref(emptyPendingCenter())
  const processedCenter = ref({ ...emptyPendingCenter(), view: 'resolved' })
  const attribution = ref(emptyAttribution())
  const learningHealth = ref(null)
  const exportedData = ref(null)
  const fullResetConfirmation = ref(null)
  const secondaryProfileId = ref('')
  const pendingFeedbackRequests = new Map()
  const recordedExposureKeys = new Set()
  let disposed = false

  function trimOperations(protectedKey = '') {
    const keys = Object.keys(operations)
    let excess = keys.length - OPERATION_CACHE_LIMIT
    for (const key of keys) {
      if (excess <= 0) break
      const state = operations[key]
      if (key === protectedKey || state.loading) continue
      state.sequence += 1
      state.retry = null
      state.error = null
      delete operations[key]
      excess -= 1
    }
  }

  onScopeDispose(() => {
    disposed = true
    Object.values(operations).forEach(state => { state.sequence += 1 })
    Object.keys(operations).forEach(key => delete operations[key])
    Object.keys(analyses).forEach(key => delete analyses[key])
    pendingFeedbackRequests.clear()
    recordedExposureKeys.clear()
  })

  const identities = computed(() => {
    const configured = options.value.config?.emby_identities
    return Array.isArray(configured) ? configured : (options.value.emby_identities || [])
  })
  const identityOptions = computed(() => identities.value.map(identity => ({
    title: [identity.username, identity.server_name].filter(Boolean).join(' · '),
    value: identity.profile_id,
  })))
  const selectedIdentity = computed(() => identities.value.find(identity => identity.profile_id === selectedProfileId.value) || null)
  const selectedUsername = computed(() => overview.value?.username || selectedIdentity.value?.username || '')
  const agentDisplayName = computed(() => (
    overview.value?.agent_display_name
    || options.value.config?.agent_display_name
    || '克里斯蒂娜'
  ))
  const isRunning = computed(() => Boolean(runProgress.value?.active) || loading.action === 'refresh')

  function operationState(key) {
    const name = String(key || 'unknown')
    if (!operations[name]) {
      operations[name] = {
        loading: false,
        error: null,
        retry: null,
        updatedAt: 0,
        sequence: 0,
      }
      trimOperations(name)
    }
    return operations[name]
  }

  function clearOperationError(key) {
    const state = operationState(key)
    state.error = null
    state.retry = null
    if (error.value && !Object.values(operations).some(item => item.error === error.value)) {
      error.value = null
    }
  }

  async function retryOperation(key) {
    const retry = operationState(key).retry
    if (typeof retry !== 'function') return null
    return retry()
  }

  async function runOperation(key, task, retry, settings = {}) {
    if (disposed) return null
    const state = operationState(key)
    if (settings.exclusive && state.loading) return null
    const sequence = state.sequence + 1
    state.sequence = sequence
    const legacyLoading = settings.legacyLoading || ''
    const actionKey = settings.actionKey || ''
    state.loading = true
    state.error = null
    state.retry = null
    if (legacyLoading) loading[legacyLoading] = true
    if (actionKey) loading.action = actionKey
    if (settings.globalError !== false) error.value = null
    const isCurrent = () => !disposed && operations[key] === state && state.sequence === sequence
    try {
      const result = await task({ isCurrent, sequence })
      if (!isCurrent()) return null
      state.updatedAt = Date.now()
      return result
    } catch (err) {
      if (isApiRequestCancellation(err)) {
        if (settings.throwOnError === false) return settings.fallback ?? null
        throw err
      }
      if (!isCurrent()) return null
      state.error = err
      state.retry = typeof retry === 'function' ? retry : null
      if (settings.globalError !== false) error.value = err
      if (settings.throwOnError === false) return settings.fallback ?? null
      throw err
    } finally {
      if (isCurrent()) {
        state.loading = false
        if (legacyLoading) loading[legacyLoading] = false
        if (actionKey && loading.action === actionKey) loading.action = ''
        trimOperations(key)
      }
    }
  }

  function recordActivity(kind, result) {
    const entry = {
      kind,
      event: result?.event || null,
      queue_status: result?.queue_status || '',
      queue_job: result?.queue_job || null,
      recorded_at: new Date().toISOString(),
    }
    activity.value = [entry, ...activity.value].slice(0, ACTIVITY_LIMIT)
    return entry
  }

  function ensureSecondaryScope(profileId = selectedProfileId.value) {
    const target = String(profileId || '')
    if (disposed || secondaryProfileId.value === target) return
    secondaryProfileId.value = target
    resetHistoryRequest()
    progressRevision += 1
    Object.entries(operations).forEach(([key, state]) => {
      if (key === 'options') return
      state.sequence += 1
      state.loading = false
      state.error = null
      state.retry = null
      delete operations[key]
    })
    pendingFeedbackRequests.clear()
    recordedExposureKeys.clear()
    loading.data = false
    loading.action = ''
    error.value = null
    feedback.value = null
    const username = identities.value.find(identity => identity.profile_id === target)?.username || ''
    overview.value = null
    board.value = emptyBoard(target, username)
    profile.value = emptyProfile(target, username)
    runProgress.value = emptyRunProgress(target, username)
    history.value = []
    historyMeta.value = { total: 0, page: 1, page_size: 15 }
    boardHistory.value = []
    boardHistoryMeta.value = {
      total: 0,
      page: 1,
      page_size: 10,
      notice: '',
      legacy_fallback: false,
    }
    clearLearningViews()
  }

  function requireCurrentProfile(profileId) {
    if (profileId && selectedProfileId.value === profileId) return profileId
    const scopeError = new Error('画像身份已切换，请在当前身份下重新操作')
    scopeError.code = 'profile_scope_changed'
    throw scopeError
  }

  function activeProfileScope() {
    const target = selectedProfileId.value
    ensureSecondaryScope(target)
    return target
  }

  function retryForProfile(profileId, retry) {
    return () => {
      requireCurrentProfile(profileId)
      return retry()
    }
  }

  let progressRevision = 0
  async function loadRunProgress(profileId = selectedProfileId.value) {
    if (disposed) return null
    if (!profileId) return emptyRunProgress('')
    requireCurrentProfile(profileId)
    ensureSecondaryScope(profileId)
    const revision = ++progressRevision
    const result = await getApi('run-progress', { profile_id: profileId }, { feedback: 'silent' })
    if (disposed || revision !== progressRevision || selectedProfileId.value !== profileId) return null
    runProgress.value = {
      ...emptyRunProgress(profileId, selectedIdentity.value?.username || ''),
      ...(result || {}),
    }
    return runProgress.value
  }

  async function runAction(path, payload, label, loadingKey = path) {
    if (disposed || loading.action) return null
    feedback.value = null
    const execute = async ({ isCurrent }) => {
      const result = await postApi(path, payload)
      if (isCurrent()) feedback.value = { ok: true, message: `${label}已完成`, result }
      return result
    }
    try {
      const retry = () => runAction(path, payload, label, loadingKey)
      return await runOperation(
        loadingKey,
        execute,
        payload?.profile_id ? retryForProfile(payload.profile_id, retry) : retry,
        { actionKey: loadingKey },
      )
    } catch (err) {
      if (operations[loadingKey]?.error === err) {
        feedback.value = { ok: false, message: err?.message || `${label}失败` }
      }
      throw err
    }
  }

  async function refresh() {
    const targetProfile = activeProfileScope()
    if (!targetProfile || isRunning.value) return null
    const result = await runAction('refresh', { profile_id: targetProfile }, '刷新')
    if (result && selectedProfileId.value === targetProfile) {
      progressRevision += 1
      runProgress.value = {
        ...emptyRunProgress(targetProfile, selectedIdentity.value?.username || ''),
        ...result,
      }
    }
    return result
  }

  function requestId(prefix = 'request') {
    if (globalThis.crypto?.randomUUID) return `${prefix}:${globalThis.crypto.randomUUID()}`
    return `${prefix}:${Date.now()}:${Math.random().toString(36).slice(2)}`
  }

  function clearLearningViews() {
    conversationStatus.value = emptyConversationStatus(selectedProfileId.value)
    learningHealth.value = null
    Object.keys(analyses).forEach(key => delete analyses[key])
    activity.value = []
    conversation.value = emptyConversation()
    pendingCenter.value = emptyPendingCenter(selectedProfileId.value)
    processedCenter.value = { ...emptyPendingCenter(selectedProfileId.value), view: 'resolved' }
    attribution.value = emptyAttribution(selectedProfileId.value)
    exportedData.value = null
    fullResetConfirmation.value = null
  }

  const requests = { activeProfileScope, selectedProfileId, getApi, postApi, runOperation, retryForProfile }
  const {
    invalidateProfileCache, refreshProfileAfterMutation, loadOptions, loadProfileData,
    loadHistory, loadBoardHistory, resetHistoryRequest,
  } = createRankCache({
    ...requests, sharedCache, boardOnly, requireCurrentProfile, isDisposed: () => disposed,
    selectedIdentity, identities, ensureSecondaryScope, options, overview, board, profile,
    learningHealth, history, historyMeta, boardHistory, boardHistoryMeta,
  })
  const {
    archive, reactToRecommendation, restore, deleteArchive, clearProfile, updateProfileTag,
    subscribe, recordNativeDrawerOpened, recordBoardExposure, recordRecommendationDetailOpened,
    recordConsumptionInteraction, currentAnalysis, loadAnalysis, commentOnAnalysis,
  } = createRankFeedback({
    ...requests, board, learningHealth, analyses, pendingFeedbackRequests, recordedExposureKeys,
    recordActivity, requestId, runAction, invalidateProfileCache, refreshProfileAfterMutation, loading,
  })
  const {
    loadConversation, loadConversationStatus, sendConversationMessage, retryConversationMessage,
    respondConversationCommand, loadPendingCenter, respondPending,
  } = createRankConversation({
    ...requests, requestId, invalidateProfileCache, conversation, conversationStatus, pendingCenter, processedCenter,
  })
  const {
    loadAttribution, loadLearningHealth, verifyAttribution, loadDataExport,
    resetLearning, prepareFullReset, resetFull,
  } = createRankData({
    ...requests, attribution, learningHealth, exportedData, fullResetConfirmation, sharedCache,
    invalidateProfileCache, refreshProfileAfterMutation, clearLearningViews,
  })

  watch(selectedProfileId, value => ensureSecondaryScope(value), { flush: 'sync' })

  return {
    options,
    identities,
    identityOptions,
    selectedProfileId,
    selectedIdentity,
    selectedUsername,
    agentDisplayName,
    overview,
    board,
    profile,
    runProgress,
    history,
    historyMeta,
    boardHistory,
    boardHistoryMeta,
    loading,
    error,
    feedback,
    operations,
    analyses,
    activity,
    conversation,
    conversationStatus,
    pendingCenter,
    processedCenter,
    attribution,
    learningHealth,
    exportedData,
    fullResetConfirmation,
    isRunning,
    operationState,
    clearOperationError,
    retryOperation,
    loadOptions,
    loadProfileData,
    loadHistory,
    loadBoardHistory,
    loadRunProgress,
    refresh,
    archive,
    reactToRecommendation,
    restore,
    deleteArchive,
    clearProfile,
    updateProfileTag,
    subscribe,
    recordNativeDrawerOpened,
    recordBoardExposure,
    recordRecommendationDetailOpened,
    recordConsumptionInteraction,
    currentAnalysis,
    loadAnalysis,
    commentOnAnalysis,
    loadConversation,
    loadConversationStatus,
    sendConversationMessage,
    retryConversationMessage,
    respondConversationCommand,
    loadPendingCenter,
    respondPending,
    loadAttribution,
    loadLearningHealth,
    verifyAttribution,
    loadDataExport,
    resetLearning,
    prepareFullReset,
    resetFull,
  }
}
