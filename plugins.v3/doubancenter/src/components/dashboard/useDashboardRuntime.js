import { useManagementPermissions } from '../useManagementPermissions'
import { rankNames, rankIconColors } from '../rankDisplay'
import { ref, computed, watch, onMounted } from 'vue'
import { getPluginApi, postPluginApi, toPosterThumbnail, openNativeSubscription, isApiRequestCancellation } from '../api'
import { sourceDescriptor } from '../source'
import { useRankMediaActions } from '../useRankMediaActions'
import { useRankDialog } from '../useRankDialog'
import { useRequestScope } from '../useRequestScope'
import { observationProgress, radarLetters } from '../mediaPresentation'


export function useDashboardRuntime(props) {
  const dashboardPluginId = computed(
    () => String(props.pluginId || props.config?.id || 'DoubanCenter').trim() || 'DoubanCenter',
  )

  const { canManage, permissionError } = useManagementPermissions(() => props.api, () => dashboardPluginId.value)

  const config = ref({})
  const rankHistory = ref({})
  const folioData = ref({})
  const loading = ref(false)
  const folioLoading = ref(false)
  const refreshing = ref(false)
  const subscribeResult = ref('')
  const refreshResult = ref('')
  const loadError = ref('')
  const pendingObservations = ref([])
  const showObsDrawer = ref(false)
  const onlyNew = ref(false)
  const activeRankKey = ref('')
  const actionKey = ref('')
  const blacklistDialog = ref(false)
  const blacklistKeyword = ref('')
  const blacklistTarget = ref(null)
  let observationEpoch = 0
  let decisionEpoch = 0
  const dashboardRankKeys = computed(() => Array.isArray(config.value.dashboard_rank_keys)
    ? config.value.dashboard_rank_keys.slice(0, 6) : Object.keys(rankHistory.value).slice(0, 6))
  watch(dashboardRankKeys, keys => {
    if (keys.length > 1) {
      if (activeRankKey.value && !keys.includes(activeRankKey.value)) activeRankKey.value = ''
    } else {
      activeRankKey.value = keys[0] || ''
    }
  }, { immediate: true })
  const allRankItems = computed(() => {
    const keys = dashboardRankKeys.value
    const lists = keys.map(rk => ({ rk, items: rankHistory.value[rk] || [] }))
    const maxLen = lists.reduce((acc, entry) => Math.max(acc, entry.items.length), 0)
    const seen = new Set()
    const merged = []
    for (let i = 0; i < maxLen; i += 1) {
      for (const { rk, items } of lists) {
        const item = items[i]
        if (!item) continue
        const id = (item.media_source && item.media_id)
          ? `${item.media_source}:${item.media_id}`
          : (item.tmdbid || item.tmdb_id)
            ? `tmdb:${item.tmdbid || item.tmdb_id}`
            : item.douban_id
              ? `douban:${item.douban_id}`
              : `${String(item.title || '').trim().toLowerCase()}|${item.year || ''}`
        if (seen.has(id)) continue
        seen.add(id)
        merged.push({ ...item, _rankKey: rk, rank_order: i + 1 })
      }
    }
    return merged
  })
  const activeRankItems = computed(() => {
    const source = activeRankKey.value
      ? (rankHistory.value[activeRankKey.value] || []).map((item, index) => ({ ...item, _rankKey: activeRankKey.value, rank_order: index + 1 }))
      : allRankItems.value
    return source.filter(item => !onlyNew.value || !['in_library', 'subscribed', 'watched'].includes(item.radar_status))
  })
  const { dialogItem, showDialog, dialogResolving, dialogResolveError, dialogResolveToken, showActionDialog } = useRankDialog({
    requestScope: () => requestScope,
    resolveRankMedia: (...args) => resolveRankMedia(...args),
    tmdbIdOf: item => tmdbIdOf(item),
  })

  const timelineImageFailed = ref({})
  let loadEpoch = 0
  let rankEpoch = 0
  let refreshEpoch = 0
  let subscribeEpoch = 0
  const requestScope = useRequestScope(() => [dashboardPluginId.value, props.api, props.hostSdk], () => {
    loadEpoch += 1
    refreshEpoch += 1
    subscribeEpoch += 1
    observationEpoch += 1
    decisionEpoch += 1
    dialogResolveToken.value += 1
    loading.value = false
    folioLoading.value = false
    refreshing.value = false
    dialogResolving.value = false
    showDialog.value = false
    subscribeResult.value = ''
    refreshResult.value = ''
    config.value = {}
    rankHistory.value = {}
    folioData.value = {}
    pendingObservations.value = []
    showObsDrawer.value = false
    blacklistDialog.value = false
    blacklistTarget.value = null
    blacklistKeyword.value = ''
    actionKey.value = ''
  }, load)

  const TIMELINE_MONTH_LIMIT = 3
  const TIMELINE_ITEM_LIMIT = 50
  const INITIAL_LOAD_TIMEOUT_MS = 8000
  const TIMELINE_RETRY_DELAYS_MS = [800, 2500]
  const TIMELINE_RETRY_TIMEOUT_MS = 12000

  function rankColorOf(key) {
    return rankIconColors[key] || rankIconColors.unknown
  }

  function rankIconStyle(key) {
    return { color: rankColorOf(key) }
  }

  function rankNameOf(key, item = null) {
    if (item?.rank_name) return item.rank_name
    const option = (config.value?.rank_options || []).find(entry => entry?.value === key)
    return option?.title || rankNames[key] || key
  }

  const {
    mediaTypeOf,
    normalizeApiData,
    queryString,
    requestRankSubscription,
    resolveRankMedia,
    tmdbIdOf,
  } = useRankMediaActions({
    api: () => props.api,
    pluginId: () => dashboardPluginId.value,
    rankNameOf,
  })

  async function requestFolioData(timeoutMs) {
    const response = await getPluginApi(props.api, dashboardPluginId.value, 'folio_data', { timeoutMs })
    if (response?.success === false) throw new Error(response.message || '追影时间线加载失败')
    return response
  }

  async function loadFolioData() {
    const owner = requestScope.capture()
    const epoch = loadEpoch
    const current = () => owner() && epoch === loadEpoch
    let lastError = null
    for (let attempt = 0; attempt <= TIMELINE_RETRY_DELAYS_MS.length; attempt += 1) {
      if (!current()) return null
      if (attempt > 0) {
        if (!await requestScope.wait(TIMELINE_RETRY_DELAYS_MS[attempt - 1]) || !current()) return null
      }
      try {
        const timeoutMs = attempt === 0 ? INITIAL_LOAD_TIMEOUT_MS : TIMELINE_RETRY_TIMEOUT_MS
        return await requestFolioData(timeoutMs)
      } catch (error) {
        if (!current()) return null
        lastError = error
        if (error?.code === 'PLUGIN_API_TIMEOUT' && attempt > 0) break
      }
    }
    throw lastError || new Error('追影时间线加载失败')
  }

  async function load() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture()
    const epoch = ++loadEpoch
    const rankRequestEpoch = rankEpoch
    const current = () => owner() && epoch === loadEpoch
    loading.value = true
    folioLoading.value = true
    loadError.value = ''
    const errors = []
    const folioRequest = Promise.allSettled([loadFolioData()])
    void loadPendingObservations()
    const coreRequests = [
      { label: '仪表配置', run: getPluginApi(props.api, dashboardPluginId.value, 'config', { timeoutMs: INITIAL_LOAD_TIMEOUT_MS }) },
      { label: '榜单快照', run: getPluginApi(props.api, dashboardPluginId.value, 'rank_history', { timeoutMs: INITIAL_LOAD_TIMEOUT_MS }) },
    ]
    const coreResults = await Promise.allSettled(coreRequests.map(item => item.run))
    if (!current()) return

    coreResults.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        if (result.value?.success === false) {
          errors.push(coreRequests[index].label)
          return
        }
        const data = normalizeApiData(result.value)
        if (index === 0) config.value = data || {}
        else if (rankRequestEpoch === rankEpoch) rankHistory.value = data || {}
        return
      }
      errors.push(coreRequests[index].label)
      console.error(`[DoubanCenter] ${coreRequests[index].label}加载失败`, result.reason)
    })
    loading.value = false

    const [folioResult] = await folioRequest
    if (!current()) return
    if (folioResult.status === 'fulfilled') {
      if (folioResult.value?.success === false) {
        errors.push('追影时间线')
        } else {
          folioData.value = normalizeApiData(folioResult.value) || {}
          timelineImageFailed.value = {}
        }
    } else {
      errors.push('追影时间线')
      console.error('[DoubanCenter] 追影时间线加载失败', folioResult.reason)
    }
    folioLoading.value = false
    loadError.value = errors.length ? `部分数据加载失败：${errors.join('、')}` : ''
  }

  async function refreshDashboard() {
    if (!canManage.value || refreshing.value || !requestScope.isActive()) return
    const owner = requestScope.capture()
    const epoch = ++refreshEpoch
    const current = () => owner() && epoch === refreshEpoch
    refreshing.value = true
    refreshResult.value = ''
    try {
      const res = await postPluginApi(props.api, dashboardPluginId.value, 'refresh_rss', {})
      if (!current()) return
      if (res.success) {
        rankEpoch += 1
        if (res.data) rankHistory.value = res.data
        refreshResult.value = 'RSS 已刷新'
      } else {
        refreshResult.value = res.message || 'RSS 刷新失败'
      }
    } catch (e) {
      if (!current()) return
      refreshResult.value = `刷新失败: ${e}`
    }
    refreshing.value = false
    requestScope.later(() => { if (current()) refreshResult.value = '' }, 3000)
  }

  async function loadPendingObservations(silent = true) {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture()
    const epoch = ++observationEpoch
    try {
      const response = await getPluginApi(props.api, dashboardPluginId.value, 'pending_observations', { feedback: 'silent' })
      if (!owner() || epoch !== observationEpoch) return
      if (response?.success === false) throw new Error(response.message || '观察队列加载失败')
      const data = normalizeApiData(response)
      pendingObservations.value = Array.isArray(data) ? data : []
    } catch (error) {
      if (!silent && owner() && epoch === observationEpoch) throw error
    }
  }

  function openBlacklistDialog(item, index) {
    if (!canManage.value || actionKey.value || !requestScope.isActive()) return
    blacklistTarget.value = { item, index }
    blacklistKeyword.value = item.title || ''
    blacklistDialog.value = true
  }

  async function decideObservation(path, item, index, keyword = '') {
    if (!canManage.value || actionKey.value || !requestScope.isActive()) return
    const owner = requestScope.capture()
    const epoch = ++decisionEpoch
    const current = () => owner() && epoch === decisionEpoch
    actionKey.value = `${path}:${item.unique || index}`
    subscribeResult.value = ''
    try {
      const params = queryString({ unique: item.unique, rank_key: item.rank_key, title: item.title, keyword })
      const response = await postPluginApi(props.api, dashboardPluginId.value, `${path}?${params}`, {})
      if (!current()) return
      if (!response?.success) throw new Error(response?.message || '操作失败')
      subscribeResult.value = response.message || '观察决策已完成'
      blacklistDialog.value = false
      // Supersede the initial snapshot before issuing the post-decision read.
      const rankRequestEpoch = ++rankEpoch
      await Promise.allSettled([loadPendingObservations(false), (async () => {
        const result = await getPluginApi(props.api, dashboardPluginId.value, 'rank_history', { timeoutMs: INITIAL_LOAD_TIMEOUT_MS })
        if (!current() || rankRequestEpoch !== rankEpoch) return
        if (result?.success === false) throw new Error(result.message || '榜单快照加载失败')
        rankHistory.value = normalizeApiData(result) || {}
      })()]).then(results => {
        if (current() && results.some(result => result.status === 'rejected')) subscribeResult.value += '；部分数据刷新失败，请重试'
      })
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) subscribeResult.value = `操作失败：${error?.message || error}`
    } finally {
      if (current()) actionKey.value = ''
    }
  }

  const promoteObservation = (item, index) => decideObservation('promote_observation', item, index)
  const deleteObservation = (item, index) => decideObservation('delete_observation', item, index)
  async function confirmBlacklistObservation() {
    if (!blacklistTarget.value || !blacklistKeyword.value.trim()) return
    const { item, index } = blacklistTarget.value
    await decideObservation('blacklist_observation', item, index, blacklistKeyword.value.trim())
  }

  function markTimelineImageFailed(key) {
    timelineImageFailed.value = { ...timelineImageFailed.value, [key]: true }
  }

  function dialogPoster() {
    const item = dialogItem.value?.item || {}
    return toPosterThumbnail(item.poster || item.poster_path || item.cover)
  }

  async function subscribeViaNativeDialog(rk, item, current) {
    const open = props.nativeSubscribe
    const media = await resolveRankMedia(rk, item)
    if (!current()) return
    await openNativeSubscription(open, media)
    if (!current()) return
    subscribeResult.value = '已打开 MP 原生订阅窗口'
  }

  async function subscribeRankItem(rk, item, current) {
    const res = await requestRankSubscription(rk, item)
    if (!current()) return
    if (!res?.success) throw new Error(res?.message || '订阅失败')
    subscribeResult.value = res?.message || `${item.title || ''} 已添加订阅`
  }

  async function doSubscribe() {
    if (!dialogItem.value || dialogResolving.value) return
    if (!requestScope.isActive()) return
    const owner = requestScope.capture()
    const epoch = ++subscribeEpoch
    const current = () => owner() && epoch === subscribeEpoch
    const { rk, item } = dialogItem.value
    showDialog.value = false
    subscribeResult.value = ''
    try {
      if (props.nativeSubscribe) await subscribeViaNativeDialog(rk, item, current)
      else await subscribeRankItem(rk, item, current)
    } catch (e) {
      if (!current() || isApiRequestCancellation(e)) return
      subscribeResult.value = `订阅失败: ${e?.message || e}`
    }
    if (current()) requestScope.later(() => { if (current()) subscribeResult.value = '' }, 3000)
  }

  function sourceButtonColor() {
    if (!dialogItem.value) return 'primary'
    const { rk, item } = dialogItem.value
    return sourceDescriptor(rk, item, config.value).color
  }

  function sourceButtonIcon() {
    if (!dialogItem.value) return 'mdi-link-variant'
    const { rk, item } = dialogItem.value
    return sourceDescriptor(rk, item, config.value).icon
  }

  function sourceButtonLabel() {
    if (!dialogItem.value) return '详情'
    const { rk, item } = dialogItem.value
    return sourceDescriptor(rk, item, config.value).label
  }

  function sourceButtonUrl() {
    if (!dialogItem.value) return ''
    const { rk, item } = dialogItem.value
    return sourceDescriptor(rk, item, config.value).url
  }

  function sourceButtonAppUrl() {
    if (!dialogItem.value) return ''
    const { rk, item } = dialogItem.value
    return sourceDescriptor(rk, item, config.value).appUrl || ''
  }

  function sourceButtonHref() {
    const webUrl = sourceButtonUrl()
    return sourceButtonAppUrl() || webUrl
  }

  function openSource(event) {
    const appUrl = sourceButtonAppUrl()
    if (!appUrl) {
      showDialog.value = false
      return
    }
    event?.preventDefault?.()
    showDialog.value = false
    window.open(appUrl, '_blank')
  }

  function doOpenTmdb() {
    if (!dialogItem.value) return
    const { rk, item } = dialogItem.value
    const tmdbId = tmdbIdOf(item)
    if (!tmdbId) return
    const mediaType = mediaTypeOf(rk, item)
    const url = mediaType === 'movie' ? `https://www.themoviedb.org/movie/${tmdbId}` : `https://www.themoviedb.org/tv/${tmdbId}`
    showDialog.value = false
    window.open(url, '_blank')
  }

  const timelineGroups = computed(() => {
    const data = folioData.value || {}
    const limitMonth = TIMELINE_MONTH_LIMIT
    const limitNum = TIMELINE_ITEM_LIMIT
    const entries = Object.entries(data)
      .filter(([, v]) => v && typeof v === 'object' && v.timestamp)
      .map(([key, val]) => ({ key, ...val }))
      .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp))
    const groups = []
    let currentGroup = null
    for (const entry of entries) {
      const d = new Date(entry.timestamp)
      const monthKey = `${d.getFullYear()}-${d.getMonth() + 1}`
      if (!currentGroup || currentGroup.monthKey !== monthKey) {
        if (groups.length >= limitMonth) break
        currentGroup = { monthKey, year: d.getFullYear(), month: d.getMonth() + 1, label: `${d.getFullYear()}年${d.getMonth() + 1}月`, items: [] }
        groups.push(currentGroup)
      }
      if (currentGroup.items.length < limitNum) {
        const poster = toPosterThumbnail(entry.poster_path)
        currentGroup.items.push({ key: entry.key, subject_name: entry.display_title || entry.subject_name || entry.key, subject_id: entry.subject_id, poster, type: entry.type })
      }
    }
    return groups
  })

  onMounted(load)

  return {
    pendingObservations, showObsDrawer, onlyNew, activeRankKey, dashboardRankKeys, allRankItems, activeRankItems,
    actionKey, blacklistDialog, blacklistKeyword, blacklistTarget, observationProgress, radarLetters,
    loadPendingObservations, promoteObservation, deleteObservation, openBlacklistDialog, confirmBlacklistObservation,
    rankColorOf,
    rankIconStyle,
    rankNameOf,
    requestFolioData,
    loadFolioData,
    load,
    refreshDashboard,
    showActionDialog,
    markTimelineImageFailed,
    dialogPoster,
    subscribeViaNativeDialog,
    subscribeRankItem,
    doSubscribe,
    sourceButtonColor,
    sourceButtonIcon,
    sourceButtonLabel,
    sourceButtonUrl,
    sourceButtonAppUrl,
    sourceButtonHref,
    openSource,
    doOpenTmdb,
    dashboardPluginId,
    config,
    rankHistory,
    folioData,
    loading,
    folioLoading,
    refreshing,
    subscribeResult,
    refreshResult,
    loadError,
    dialogItem,
    showDialog,
    dialogResolving,
    dialogResolveError,
    dialogResolveToken,
    timelineImageFailed,
    loadEpoch,
    rankEpoch,
    refreshEpoch,
    subscribeEpoch,
    requestScope,
    TIMELINE_MONTH_LIMIT,
    TIMELINE_ITEM_LIMIT,
    INITIAL_LOAD_TIMEOUT_MS,
    TIMELINE_RETRY_DELAYS_MS,
    TIMELINE_RETRY_TIMEOUT_MS,
    timelineGroups,
    canManage,
    permissionError,
    mediaTypeOf,
    normalizeApiData,
    requestRankSubscription,
    resolveRankMedia,
    tmdbIdOf,
  }
}
