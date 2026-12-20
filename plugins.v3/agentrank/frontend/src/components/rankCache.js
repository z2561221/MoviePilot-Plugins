const OPTIONS_CACHE_TTL_MS = 5 * 60 * 1000
const PROFILE_CACHE_TTL_MS = 60 * 1000
const cacheByApi = new WeakMap()
const fallbackCacheByPlugin = new Map()

export function boardNeedsRefreshAfterRun(board, progress) {
  return Boolean(
    progress?.run_id
    && !progress.active
    && board?.run_id !== progress.run_id,
  )
}

function createSharedCache() {
  return {
    options: null,
    optionsUpdatedAt: 0,
    optionsRequest: null,
    profiles: new Map(),
  }
}

export function sharedCacheFor(api, pluginId) {
  api = api?.[Symbol.for('agentrank:api-cache-source')] || api
  const instanceId = String(pluginId || '').trim()
  if (!api || !['object', 'function'].includes(typeof api)) {
    if (!fallbackCacheByPlugin.has(instanceId)) {
      fallbackCacheByPlugin.set(instanceId, createSharedCache())
    }
    return fallbackCacheByPlugin.get(instanceId)
  }
  if (!cacheByApi.has(api)) cacheByApi.set(api, new Map())
  const scopedCaches = cacheByApi.get(api)
  if (!scopedCaches.has(instanceId)) scopedCaches.set(instanceId, createSharedCache())
  return scopedCaches.get(instanceId)
}

function isFresh(updatedAt, ttl) {
  return updatedAt > 0 && Date.now() - updatedAt < ttl
}

export function emptyBoard(profileId, username = '') {
  return {
    profile_id: profileId,
    username,
    run_id: '',
    status: 'idle',
    recommendations: [],
    generated_at: '',
    revision: 0,
    consumption: null,
    message: '尚未生成榜单',
  }
}

export function emptyProfile(profileId, username = '') {
  return {
    profile_id: profileId,
    username,
    summary: '',
    tags: [],
    negative_tags: [],
    playback_count: 0,
    run_id: '',
    generated_at: '',
  }
}

export function emptyRunProgress(profileId, username = '') {
  return {
    profile_id: profileId,
    username,
    run_id: '',
    status: 'idle',
    stage: '',
    stage_index: 0,
    stage_total: 7,
    message: '尚未生成榜单',
    active: false,
    agent_active: false,
    revision: 0,
  }
}

export function clearRankCache(api, pluginId) {
  const cache = sharedCacheFor(api, pluginId)
  cache.options = null
  cache.optionsUpdatedAt = 0
  cache.optionsRequest = null
  cache.profiles.clear()
}

export function createRankCache({
  sharedCache, boardOnly, activeProfileScope, getApi, runOperation, retryForProfile, requireCurrentProfile,
  selectedProfileId, selectedIdentity, identities, ensureSecondaryScope, isDisposed,
  options, overview, board, profile, learningHealth, history, historyMeta, boardHistory, boardHistoryMeta,
}) {
  function invalidateProfileCache(profileId = selectedProfileId.value) {
    if (!profileId) return
    for (const key of [profileId, `board:${profileId}`]) {
      const entry = sharedCache.profiles.get(key)
      if (entry) {
        entry.updatedAt = 0
        entry.generation += 1
      }
    }
  }

  async function refreshProfileAfterMutation(profileId = selectedProfileId.value) {
    invalidateProfileCache(profileId)
    if (isDisposed() || selectedProfileId.value !== profileId) return
    await Promise.allSettled([loadProfileData(profileId, { force: true })])
  }

  function applyOptions(value) {
    options.value = value || options.value
    const candidates = identities.value.map(identity => identity.profile_id)
    if (!candidates.includes(selectedProfileId.value)) {
      const preferred = options.value.default_profile_id || options.value.config?.default_profile_id
      selectedProfileId.value = candidates.includes(preferred) ? preferred : candidates[0] || ''
    }
    ensureSecondaryScope(selectedProfileId.value)
    return options.value
  }

  function fetchOptions() {
    if (!sharedCache.optionsRequest) {
      const request = getApi('config/options', { discover: false })
        .then(value => {
          if (sharedCache.optionsRequest !== request) return value
          sharedCache.options = value
          sharedCache.optionsUpdatedAt = Date.now()
          return value
        })
        .finally(() => {
          if (sharedCache.optionsRequest === request) sharedCache.optionsRequest = null
        })
      sharedCache.optionsRequest = request
    }
    return sharedCache.optionsRequest
  }

  async function loadOptions({ force = false } = {}) {
    if (isDisposed()) return null
    const cached = sharedCache.options
    if (cached) {
      applyOptions(cached)
      if (!force) {
        if (!isFresh(sharedCache.optionsUpdatedAt, OPTIONS_CACHE_TTL_MS)) {
          void runOperation(
            'options',
            async ({ isCurrent }) => {
              const value = await fetchOptions()
              return isCurrent() ? applyOptions(value) : value
            },
            () => loadOptions({ force: true }),
            { globalError: false, throwOnError: false, fallback: cached },
          )
        }
        return cached
      }
    }
    return runOperation(
      'options',
      async ({ isCurrent }) => {
        const value = await fetchOptions()
        return isCurrent() ? applyOptions(value) : value
      },
      () => loadOptions({ force: true }),
      { legacyLoading: cached ? '' : 'options' },
    )
  }

  function profileCacheEntry(profileId) {
    const key = boardOnly ? `board:${profileId}` : profileId
    if (!sharedCache.profiles.has(key)) {
      sharedCache.profiles.set(key, { value: null, updatedAt: 0, request: null, generation: 0 })
    }
    return sharedCache.profiles.get(key)
  }

  function applyProfileData(data, profileId) {
    const username = selectedIdentity.value?.username || ''
    if (boardOnly) {
      board.value = data || emptyBoard(profileId, username)
      return board.value
    }
    const overviewData = data || { profile_id: profileId, username }
    const recentHistory = Array.isArray(overviewData.history)
      ? overviewData.history
      : overviewData.latest_run ? [overviewData.latest_run] : []
    overview.value = overviewData
    board.value = overviewData.board || emptyBoard(profileId, username)
    profile.value = overviewData.profile || emptyProfile(profileId, username)
    learningHealth.value = overviewData.learning_health || null
    // An overview is a preview. Never replace a requested page with its shorter history.
    if (historyRequested) return overviewData
    history.value = recentHistory
    historyMeta.value = {
      total: Number(overviewData.history_total ?? recentHistory.length),
      page: 1,
      page_size: 15,
    }
    return overviewData
  }

  function fetchProfileData(profileId, entry) {
    if (!entry.request) {
      const generation = entry.generation
      const request = getApi(boardOnly ? 'board' : 'overview', { profile_id: profileId })
        .then(value => {
          if (generation !== entry.generation) {
            if (entry.request === request) entry.request = null
            if (isDisposed() && !entry.request) return null
            return fetchProfileData(profileId, entry)
          }
          entry.value = value
          entry.updatedAt = Date.now()
          return value
        })
        .finally(() => {
          if (entry.request === request) entry.request = null
        })
      entry.request = request
    }
    return entry.request
  }

  async function loadProfileData(profileId = selectedProfileId.value, { force = false } = {}) {
    if (!profileId || isDisposed()) return null
    requireCurrentProfile(profileId)
    ensureSecondaryScope(profileId)
    const entry = profileCacheEntry(profileId)
    const cached = entry.value
    if (cached) {
      if (!force || !board.value?.run_id) applyProfileData(cached, profileId)
      if (!force) {
        if (!isFresh(entry.updatedAt, PROFILE_CACHE_TTL_MS)) {
          void runOperation(
            'profile',
            async ({ isCurrent }) => {
              const value = await fetchProfileData(profileId, entry)
              if (isCurrent() && selectedProfileId.value === profileId) applyProfileData(value, profileId)
              return value
            },
            retryForProfile(profileId, () => loadProfileData(profileId, { force: true })),
            { globalError: false, throwOnError: false, fallback: cached },
          )
        }
        return cached
      }
    }
    return runOperation(
      'profile',
      async ({ isCurrent }) => {
        const value = await fetchProfileData(profileId, entry)
        if (!isCurrent() || selectedProfileId.value !== profileId) return value
        return applyProfileData(value, profileId)
      },
      retryForProfile(profileId, () => loadProfileData(profileId, { force: true })),
      { legacyLoading: cached ? '' : 'data' },
    )
  }

  let historyRequested = false
  function resetHistoryRequest() {
    historyRequested = false
  }

  async function loadHistory(page = 1, pageSize = 15) {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return []
    historyRequested = true
    return runOperation(
      'history',
      async ({ isCurrent }) => {
        const result = await getApi('run-history', {
          profile_id: targetProfile,
          page,
          page_size: pageSize,
        })
        if (!isCurrent() || selectedProfileId.value !== targetProfile) return result?.items || []
        history.value = result?.items || []
        historyMeta.value = {
          total: result?.total || 0,
          page: result?.page || page,
          page_size: result?.page_size || pageSize,
        }
        return history.value
      },
      retryForProfile(targetProfile, () => loadHistory(page, pageSize)),
      { globalError: false },
    )
  }

  async function loadBoardHistory(page = 1, pageSize = 10) {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return []
    return runOperation(
      'board-history',
      async ({ isCurrent }) => {
        const result = await getApi('board-history', {
          profile_id: targetProfile,
          page,
          page_size: pageSize,
        })
        if (!isCurrent() || selectedProfileId.value !== targetProfile) return result?.items || []
        boardHistory.value = result?.items || []
        boardHistoryMeta.value = {
          total: result?.total || 0,
          page: result?.page || page,
          page_size: result?.page_size || pageSize,
          notice: result?.notice || '',
          legacy_fallback: Boolean(result?.legacy_fallback),
        }
        return boardHistory.value
      },
      retryForProfile(targetProfile, () => loadBoardHistory(page, pageSize)),
      { globalError: false },
    )
  }

  return {
    invalidateProfileCache, refreshProfileAfterMutation, loadOptions, loadProfileData,
    loadHistory, loadBoardHistory, resetHistoryRequest,
  }
}
