import { computed, onMounted, reactive, ref } from 'vue'
import { getPluginApi, postPluginApi, toPosterThumbnail, openNativeSubscription, isApiRequestCancellation } from '../api'
import { useRequestScope } from '../useRequestScope'
import { useManagementPermissions } from '../useManagementPermissions'
import { useRankMediaActions } from '../useRankMediaActions'
import { useRankDialog } from '../useRankDialog'
import { rankNames } from '../rankDisplay'
import { mediaIdentity, radarLabels } from '../mediaPresentation'
import { sourceDescriptor } from '../source'

export function useDiscoveryRuntime(props) {
  const config = ref({}), rankHistory = ref({}), folioData = ref({})
  const activeTab = ref('ranks'), activeRankKey = ref('')
  const search = ref(''), hideProcessed = ref(false), statusFilter = ref(''), typeFilter = ref('')
  const archiveSearch = ref(''), archiveType = ref(''), archiveLoaded = ref(false)
  const ranksLoading = ref(false), archiveLoading = ref(false), refreshing = ref(false)
  const loadError = ref(''), actionMessage = ref(''), actionOk = ref(true), subscribing = ref(false)
  const watchedItem = ref(null), watchedDialog = ref(false)
  let ranksEpoch = 0, folioEpoch = 0, subscribeEpoch = 0
  const { canManage, permissionError } = useManagementPermissions(() => props.api, () => props.pluginId)
  const requestScope = useRequestScope(() => [props.pluginId, props.api, props.hostSdk], () => {
    ranksEpoch++; folioEpoch++; subscribeEpoch++
    ranksLoading.value = false; archiveLoading.value = false; refreshing.value = false; subscribing.value = false
    dialog.showDialog.value = false; watchedDialog.value = false; watchedItem.value = null
    config.value = {}; rankHistory.value = {}; folioData.value = {}; archiveLoaded.value = false
    loadError.value = ''; actionMessage.value = ''
  }, () => activeTab.value === 'archive' ? loadArchive() : loadRanks())
  function rankNameOf(key, item) {
    return item?.rank_name || (config.value.rank_options || []).find(option => option.value === key)?.title || rankNames[key] || key
  }
  const media = useRankMediaActions({ api: () => props.api, pluginId: () => props.pluginId, rankNameOf })
  const dialog = useRankDialog({ requestScope: () => requestScope, resolveRankMedia: media.resolveRankMedia, tmdbIdOf: media.tmdbIdOf })
  const loading = computed(() => refreshing.value || (activeTab.value === 'archive' ? archiveLoading.value : ranksLoading.value))
  async function read(path) {
    const response = await getPluginApi(props.api, props.pluginId, path, { timeoutMs: 8000 })
    if (response?.success === false) throw new Error(response.message || '数据加载失败')
    return media.normalizeApiData(response) || {}
  }
  async function loadRanks() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture(), epoch = ++ranksEpoch
    const current = () => owner() && epoch === ranksEpoch
    ranksLoading.value = true; loadError.value = ''
    const results = await Promise.allSettled([
      read('config').then(value => { if (current()) config.value = value }),
      read('rank_history?scope=discovery&limit=30').then(value => { if (current()) rankHistory.value = value }),
    ])
    if (!current()) return
    loadError.value = results.some(result => result.status === 'rejected') ? '部分选片数据加载失败，请重试' : ''
    ranksLoading.value = false
  }
  async function loadArchive() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture(), epoch = ++folioEpoch
    const current = () => owner() && epoch === folioEpoch
    archiveLoading.value = true; loadError.value = ''
    try {
      const data = await read('folio_data?all_months=true')
      if (!current()) return
      folioData.value = data; archiveLoaded.value = true
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) loadError.value = error?.message || '追影档案加载失败'
    } finally { if (current()) archiveLoading.value = false }
  }
  async function selectTab(tab) {
    if (!['ranks', 'archive'].includes(tab) || !requestScope.isActive()) return
    activeTab.value = tab; loadError.value = ''
    if (tab === 'archive' && !archiveLoaded.value && !archiveLoading.value) await loadArchive()
  }
  async function refreshDiscovery() {
    if (activeTab.value === 'archive') await loadArchive()
    else await loadRanks()
  }
  async function refreshRss() {
    if (!canManage.value || refreshing.value || !requestScope.isActive()) return
    const current = requestScope.capture()
    refreshing.value = true
    try {
      const response = await postPluginApi(props.api, props.pluginId, 'refresh_rss', {})
      if (!current()) return
      if (!response?.success) throw new Error(response?.message || 'RSS 刷新失败')
      await loadRanks()
      if (current()) { actionOk.value = true; actionMessage.value = 'RSS 已刷新' }
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) { actionOk.value = false; actionMessage.value = error?.message || 'RSS 刷新失败' }
    } finally { if (current()) refreshing.value = false }
  }
  const rankOptions = computed(() => [...new Set([...Object.keys(rankHistory.value), ...(config.value.rank_options || []).map(option => option.value)])]
    .filter(Boolean).map(key => ({ key, title: rankNameOf(key, rankHistory.value[key]?.[0]), count: (rankHistory.value[key] || []).length })))
  const aggregatedItems = computed(() => {
    const grouped = new Map()
    const entries = activeRankKey.value ? [[activeRankKey.value, rankHistory.value[activeRankKey.value] || []]] : Object.entries(rankHistory.value)
    for (const [rankKey, items] of entries) {
      if (!Array.isArray(items)) continue
      items.forEach((item, index) => {
        const key = mediaIdentity({ ...item, media_type: media.mediaTypeOf(rankKey, item) })
        const existing = grouped.get(key)
        if (existing) {
          if (!existing.rankKeys.includes(rankKey)) existing.rankKeys.push(rankKey)
          // Keep the most informative radar when ranks differ in completeness.
          const precedence = ['in_library', 'watched', 'subscribed', 'observing', 'new']
          if (precedence.indexOf(item.radar_status) >= 0 && (precedence.indexOf(existing.radar_status) < 0 || precedence.indexOf(item.radar_status) < precedence.indexOf(existing.radar_status))) existing.radar_status = item.radar_status
        } else grouped.set(key, { ...item, identity: key, rankKey, rankOrder: index + 1, rankKeys: [rankKey] })
      })
    }
    return [...grouped.values()]
  })
  const visibleItems = computed(() => aggregatedItems.value.filter(item =>
    (!search.value.trim() || String(item.title || '').toLocaleLowerCase().includes(search.value.trim().toLocaleLowerCase())) &&
    (!hideProcessed.value || !['in_library', 'subscribed'].includes(item.radar_status)) &&
    (!statusFilter.value || (item.radar_status || 'new') === statusFilter.value) &&
    (!typeFilter.value || media.mediaTypeOf(item.rankKey, item) === typeFilter.value)))

  // The API already applies timeline identity/season rules. Keep its canonical keys;
  // title-level dedup would erase distinct seasons and unresolved records.
  const archiveRecords = computed(() => Object.entries(folioData.value).filter(([, item]) => item && /^\d{4}-\d{2}-\d{2}/.test(String(item.timestamp || '')))
    .map(([key, item]) => ({ ...item, key, title: item.display_title || item.subject_name || item.title || key }))
    .sort((a, b) => String(b.timestamp).localeCompare(String(a.timestamp))))
  const monthOf = item => String(item.timestamp).slice(0, 7)
  const archiveKpis = computed(() => {
    const records = archiveRecords.value, now = new Date()
    const month = String(now.getFullYear()) + '-' + String(now.getMonth() + 1).padStart(2, '0')
    const movies = records.filter(item => media.mediaTypeOf('', item) === 'movie').length
    return { month: records.filter(item => monthOf(item) === month).length, total: records.length,
      movies, series: records.length - movies, movieRatio: records.length ? movies / records.length * 100 : 0,
      latest: records[0]?.timestamp || '', months: new Set(records.map(monthOf)).size }
  })
  const archiveGroups = computed(() => {
    const months = new Map()
    archiveRecords.value.filter(item => (!archiveSearch.value.trim() || item.title.toLocaleLowerCase().includes(archiveSearch.value.trim().toLocaleLowerCase())) &&
      (!archiveType.value || media.mediaTypeOf('', item) === archiveType.value)).forEach(item => {
      const key = monthOf(item)
      if (!months.has(key)) months.set(key, { key, label: key.slice(0, 4) + '年' + Number(key.slice(5)) + '月', items: [] })
      months.get(key).items.push(item)
    })
    return [...months.values()]
  })
  function showWatched(item) { if (requestScope.isActive()) { watchedItem.value = item; watchedDialog.value = true } }
  function closeOverlays() {
    if (watchedDialog.value) { watchedDialog.value = false; return true }
    if (dialog.showDialog.value) { dialog.showDialog.value = false; return true }
    return false
  }
  async function subscribeItem(rankKey, item) {
    if (subscribing.value || !requestScope.isActive()) return
    const owner = requestScope.capture(), epoch = ++subscribeEpoch
    const current = () => owner() && epoch === subscribeEpoch
    subscribing.value = true; actionMessage.value = ''
    try {
      if (props.nativeSubscribe) {
        const resolved = await media.resolveRankMedia(rankKey, item)
        if (!current()) return
        await openNativeSubscription(props.nativeSubscribe, resolved)
        if (!current()) return
        actionMessage.value = '已打开 MP 原生订阅窗口'
      } else {
        const result = await media.requestRankSubscription(rankKey, item)
        if (!current()) return
        if (!result?.success) throw new Error(result?.message || '订阅失败')
        actionMessage.value = result.message || '已添加订阅'
        await loadRanks()
      }
      if (current()) actionOk.value = true
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) { actionOk.value = false; actionMessage.value = error?.message || '订阅失败' }
    } finally { if (current()) subscribing.value = false }
  }
  async function doSubscribe() {
    if (!dialog.dialogItem.value || dialog.dialogResolving.value) return
    const { rk, item } = dialog.dialogItem.value
    dialog.showDialog.value = false
    await subscribeItem(rk, item)
  }
  const quickSubscribe = item => subscribeItem(item.rankKey, item)
  function descriptor() {
    const value = dialog.dialogItem.value
    return value ? sourceDescriptor(value.rk, value.item, config.value) : { url: '', appUrl: '', label: '详情', icon: 'mdi-link-variant', color: 'primary' }
  }
  function openSource(event) {
    const entry = descriptor()
    dialog.showDialog.value = false
    if (entry.appUrl) { event?.preventDefault?.(); window.open(entry.appUrl, '_blank', 'noopener') }
  }
  function doOpenTmdb() {
    const { rk, item } = dialog.dialogItem.value || {}
    const id = media.tmdbIdOf(item)
    if (!id) return
    dialog.showDialog.value = false
    window.open('https://www.themoviedb.org/' + media.mediaTypeOf(rk, item) + '/' + id, '_blank', 'noopener')
  }
  onMounted(loadRanks)
  return reactive({ config, rankHistory, activeTab, activeRankKey, search, hideProcessed, statusFilter, typeFilter,
    archiveSearch, archiveType, archiveLoaded, loading, loadError, actionMessage, actionOk, subscribing, refreshing,
    canManage, permissionError, rankOptions, aggregatedItems, visibleItems, archiveKpis, archiveGroups, archiveRecords,
    watchedItem, watchedDialog, showWatched, closeOverlays, rankNameOf, radarLabels, requestScope,
    loadRanks, loadArchive, selectTab, refreshDiscovery, refreshRss, quickSubscribe, ...dialog,
    dialogPoster: () => toPosterThumbnail(dialog.dialogItem.value?.item?.poster), doSubscribe, doOpenTmdb, openSource,
    tmdbIdOf: media.tmdbIdOf, mediaTypeOf: media.mediaTypeOf,
    sourceButtonColor: () => descriptor().color, sourceButtonIcon: () => descriptor().icon,
    sourceButtonLabel: () => descriptor().label, sourceButtonUrl: () => descriptor().url,
    sourceButtonHref: () => descriptor().appUrl || descriptor().url,
  })
}

