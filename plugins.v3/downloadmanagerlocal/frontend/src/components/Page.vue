<script setup>
import './history-layout.css'
import './form-layout.css'
import './ui-standard-2.css'
import { ref, onMounted, onBeforeUnmount, computed, watch } from 'vue'
import { getPluginApi, postPluginApi, isApiRequestCancellation, getManagementPermission } from './api'
import HistoryRow from './HistoryRow.vue'
import HistoryPanel from './HistoryPanel.vue'
import { useHistoryPagination } from './historyPagination'
import SyncDeletePane from './SyncDeletePane.vue'
import AutoDeletePane from './AutoDeletePane.vue'
import ReseedTask from './ReseedTask.vue'
import { moduleOverviewStatus } from './overviewStatus'
import { formatHistoryTime } from './historyTime'
import { requestTransferSettings, requestModuleSettings } from './transferSettings'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'DownloadManagerLocal' },
  sourcePluginId: { type: String, default: 'DownloadManagerLocal' },
  show_switch: { type: Boolean, default: true },
})

const canManage = ref(false)
const permissionError = ref('')
const permissionStatus = ref('loading')


const emit = defineEmits(['close', 'switch', 'layout'])
const getApi = (path, options = {}) => getPluginApi(props.api, props.pluginId, path, options)
const postApi = (path, payload = {}, options = {}) => postPluginApi(props.api, props.pluginId, path, payload, options)

const activeTab = ref('overview')
const syncPendingOnly = ref(false)
const syncDeletePane = ref(null)
const autoDeletePane = ref(null)
const reseedPane = ref(null)
const activeLoading = computed(() => {
  if (activeTab.value === 'history') return namingHistory.state.loading
  if (activeTab.value === 'archive') return archiveHistory.state.loading
  if (activeTab.value === 'reseed') return Boolean(reseedPane.value?.refreshing)
  if (activeTab.value === 'sync_delete') return Boolean(syncDeletePane.value?.refreshing)
  if (activeTab.value === 'auto_delete') return Boolean(autoDeletePane.value?.refreshing)
  return loading.value
})
const initialLoading = computed(() => loading.value && !overview.value)
const overview = ref(null)
const namingHistory = useHistoryPagination()
const archiveHistory = useHistoryPagination()
const namingHistoryPanel = ref(null)
const archiveHistoryPanel = ref(null)
const records = computed(() => namingHistory.state.data?.items || [])
const archiveRecords = computed(() => archiveHistory.state.data?.items || [])
const loading = ref(false)
const retrying = ref(false)
const retryingHash = ref('')
const restoringHash = ref('')
const deletingHash = ref('')
const recordAction = ref(null)
const recordDeletionTarget = ref(null)
function requestRecordDeletion(record, archive = false) {
  if (!recordActionDisabled.value) recordDeletionTarget.value = { hash: record.hash, name: record.after_name || record.name || record.original_name || record.hash, archive }
}
async function confirmRecordDeletion() {
  const target = recordDeletionTarget.value
  if (!target || recordActionDisabled.value) return
  const owns = pageActionScope()
  if (target.archive) await deleteArchive(target.hash)
  else await doDelete(target.hash)
  if (owns() && recordDeletionTarget.value === target && actionOk.value) recordDeletionTarget.value = null
}
const recordActionDisabled = computed(() => !canManage.value || Boolean(recordAction.value || retrying.value
  || retryingHash.value || restoringHash.value || deletingHash.value))
const error = ref('')
const actionMsg = ref('')
const actionOk = ref(false)
const OVERVIEW_REFRESH_INTERVAL_MS = 30_000
let overviewRefreshTimer = null
let overviewRefreshPending = false

let pageRequestRevision = 0
let pageDisposed = false
function beginPageRequest() {
  return { revision: ++pageRequestRevision, pluginId: props.pluginId, tab: activeTab.value }
}
function isCurrentPageRequest(request) {
  return !pageDisposed && request.revision === pageRequestRevision
    && request.pluginId === props.pluginId && request.tab === activeTab.value
}

let pageContextRevision = 0
function pageActionScope() {
  const revision = pageContextRevision
  const pluginId = props.pluginId
  const api = props.api
  const tab = activeTab.value
  return () => !pageDisposed && revision === pageContextRevision
    && pluginId === props.pluginId && api === props.api && tab === activeTab.value
}
watch(() => [props.pluginId, props.api, activeTab.value], () => {
  namingHistory.cancel()
  archiveHistory.cancel()
  pageContextRevision++
  pageRequestRevision++
  loading.value = false
  error.value = ''
  actionMsg.value = ''
  retrying.value = false
  retryingHash.value = ''
  restoringHash.value = ''
  deletingHash.value = ''
  recordAction.value = null
  recordDeletionTarget.value = null
}, { flush: 'sync' })
watch(() => [props.pluginId, props.api], () => {
  namingHistory.reset()
  archiveHistory.reset()
  if (activeTab.value === 'history' || activeTab.value === 'archive') void refreshActive()
}, { flush: 'sync' })

const tabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' },
  { key: 'reseed', title: '辅种记录', icon: 'mdi-sprout-outline' },
  { key: 'history', title: '命名记录', icon: 'mdi-history' },
  { key: 'archive', title: '归档记录', icon: 'mdi-archive-outline' },
  { key: 'sync_delete', title: '同步删除', icon: 'mdi-delete-outline' },
  { key: 'auto_delete', title: '自动删除', icon: 'mdi-delete-clock-outline' },
]

const historyTab = computed(() => ['history', 'archive', 'reseed', 'sync_delete', 'auto_delete'].includes(activeTab.value))
const speedMonitor = computed(() => overview.value?.speed_monitor || {})
const speedBaselines = computed(() => speedMonitor.value.baselines || [])
const uploadLimit = computed(() => overview.value?.upload_limit || {})
const uploadLimitDownloaderRows = computed(() => uploadLimit.value.downloaders || [])
const uploadLimitSiteRows = computed(() => uploadLimit.value.sites || [])
const uploadLimitUsage = computed(() => uploadLimitDownloaderRows.value
  .filter(item => Number(item.total_limit_kib) > 0 && Number.isFinite(Number(item.upload_rate_bps)))
  .map(item => {
    const usage = Math.max(0, Number(item.upload_rate_bps)) / (Number(item.total_limit_kib) * 1024) * 100
    return { id: item.id, rate: item.upload_rate_bps, limit: item.total_limit_kib,
      percent: Math.min(100, usage), text: `${Math.round(usage)}%` }
  }))
const speedMonitorDetailsExpanded = ref(false)
const uploadLimitDetailsExpanded = ref(false)
const speedMonitorStatus = computed(() => {
  const status = speedMonitor.value.service_status
  return {
    disabled: { label: '未启用', color: 'default' },
    idle: { label: '空闲', color: 'primary' },
    running: { label: '监控中', color: 'success' },
    error: { label: '状态异常', color: 'error' },
  }[status] || { label: '空闲', color: 'primary' }
})
const uploadLimitStatus = computed(() => {
  const status = uploadLimit.value.service_status
  return {
    disabled: { label: '未启用', color: 'default' },
    starting: { label: '启动中', color: 'info' },
    running: { label: '分配中', color: 'success' },
    degraded: { label: '部分异常', color: 'warning' },
    error: { label: '状态异常', color: 'error' },
  }[status] || { label: '未启用', color: 'default' }
})
const overviewAttentionItems = computed(() => {
  const archive = overview.value?.archive || {}
  const config = overview.value?.config
  const transfer = overview.value?.modules?.find(item => item.key === 'transfer')
  const transferBlockers = config?.enabled && config.transfer_enabled ? transfer?.blockers || [] : []
  const items = transferBlockers.map(blocker => ({
    ...blocker, icon: 'mdi-transfer', color: 'warning', issue: 1, settings: true,
  }))
  if (speedMonitor.value.state_error) {
    items.push({ icon: 'mdi-speedometer-slow', color: 'error', issue: 1, title: '速度监控异常', detail: speedMonitor.value.state_error })
  } else if (speedMonitor.value.service_status === 'error') {
    items.push({ icon: 'mdi-speedometer-slow', color: 'error', issue: 1, title: '速度监控异常', detail: '服务返回异常状态，请展开明细查看运行数据' })
  }
  if (speedMonitor.value.pending_alerts) {
    items.push({ icon: 'mdi-alert-circle-outline', color: 'warning', pending: Number(speedMonitor.value.pending_alerts), title: '速度告警待处理', detail: `${speedMonitor.value.pending_alerts} 个会话等待处置` })
  }
  if (archive.active_failed) {
    const detail = archive.near_archive
      ? `${archive.active_failed} 条记录连续失败，其中 ${archive.near_archive} 条接近归档阈值`
      : `${archive.active_failed} 条记录连续失败`
    items.push({ icon: 'mdi-auto-fix', color: 'warning', pending: Number(archive.active_failed), title: '命名失败待处理', detail, tab: 'history' })
  }
  for (const runtimeError of uploadLimit.value.errors || []) {
    items.push({ icon: 'mdi-upload-network-outline', color: 'error', issue: 1, title: '上传限速异常', detail: runtimeError })
  }
  for (const downloader of uploadLimitDownloaderRows.value.filter(item => item.error)) {
    items.push({ icon: 'mdi-download-network-outline', color: 'warning', issue: 1, title: `${downloader.id} 状态异常`, detail: downloader.error })
  }
  if (['degraded', 'error'].includes(uploadLimit.value.service_status) && !uploadLimit.value.errors?.length && !uploadLimitDownloaderRows.value.some(item => item.error)) {
    items.push({ icon: 'mdi-upload-network-outline', color: 'error', issue: 1, title: '上传限速异常', detail: '服务返回异常状态，请展开明细查看运行数据' })
  }
  for (const module of overview.value?.modules || []) {
    if (!['sync_delete', 'auto_delete'].includes(module.key) || !(module.error || module.state === 'error' || module.pending)) continue
    const failed = Boolean(module.error || module.state === 'error')
    const pending = Number(module.pending || 0)
    const detail = [failed ? module.error || '状态读取失败' : '', pending ? `${pending} 项等待复核或处理` : '']
      .filter(Boolean).join(' · ')
    items.push({ icon: 'mdi-delete-alert-outline', color: failed ? 'error' : 'warning',
      issue: Number(failed), pending, title: `${module.title}需要关注`, detail, tab: module.key })
  }
  return items
})
const overviewAttentionCount = computed(() => overviewAttentionItems.value.reduce((count, item) => count + (item.issue || 0), 0))
const overviewPendingCount = computed(() => overviewAttentionItems.value.reduce((count, item) => count + (item.pending || 0), 0))
const overviewCoreCards = computed(() => {
  const issueTone = overviewAttentionItems.value.some(item => item.issue && item.color === 'error')
    ? 'error' : overviewAttentionCount.value ? 'warning' : 'default'
  return [
    {
      title: '今日成功',
      icon: 'mdi-check-circle-outline',
      tone: 'default',
      value: (overview.value?.cards?.transfer?.today_success || 0) + (overview.value?.cards?.iyuu?.today_success || 0) + (overview.value?.cards?.pieces?.today_success || 0),
      desc: '转种与辅种今日成功次数',
    },
    {
      title: '总上传速率',
      icon: 'mdi-upload-network-outline',
      tone: 'default',
      value: formatUploadRate(uploadLimit.value.upload_rate_bps),
      desc: '当前限速下载器合计上传',
    },
    {
      title: '待关注项',
      icon: 'mdi-bell-alert-outline',
      color: overviewPendingCount.value ? 'warning' : 'success',
      tone: overviewPendingCount.value ? 'warning' : 'default',
      value: overviewPendingCount.value,
      desc: '等待复核或处理的记录',
    },
    {
      title: '异常数量',
      icon: 'mdi-alert-outline',
      tone: issueTone,
      value: overviewAttentionCount.value,
      desc: overviewAttentionCount.value ? '服务异常或配置阻塞' : '当前无服务异常',
    },
  ]
})
const overviewFeatureCards = computed(() => {
  const cards = overview.value?.cards || {}
  const archive = overview.value?.archive || {}
  const modules = overview.value?.modules || []
  const module = key => modules.find(item => item.key === key) || {}
  return [
    {
      title: '转移做种',
      icon: 'mdi-transfer',
      module: 'transfer',
      settings: 'transfer',
      desc: `今日 ${cards.transfer?.today_success || 0} · 兜底 ${cards.transfer?.today_fallback || 0} · 累计 ${Math.max(0, (cards.transfer?.success_total || 0) - (cards.transfer?.today_success || 0))}`,
    },
    {
      title: 'IYUU 辅种',
      tab: 'reseed',
      icon: 'mdi-seed-plus',
      module: 'iyuu',
      desc: `成功 ${cards.iyuu?.today_success || 0} · 失败 ${cards.iyuu?.today_fail || 0} · 累计 ${Math.max(0, (cards.iyuu?.success_total || 0) - (cards.iyuu?.today_success || 0))}`,
    },
    {
      title: '辅种补查',
      tab: 'reseed',
      icon: 'mdi-puzzle-plus-outline',
      status: cards.pieces && moduleOverviewStatus(cards.pieces.enabled ? 'ready' : 'disabled'),
      desc: `成功 ${cards.pieces?.today_success || 0} · 失败 ${cards.pieces?.today_fail || 0} · 累计 ${Math.max(0, (cards.pieces?.success_total || 0) - (cards.pieces?.today_success || 0))}`,
      hint: '仅统计升级后的 Pieces 补查：成功、失败为今日次数，累计为截至昨日的成功数。成功指已添加并登记校验。',
    },
    {
      title: '命名补刀',
      tab: 'history',
      icon: 'mdi-auto-fix',
      module: 'rename',
      desc: `待处理 ${archive.active_failed || 0} 项 · 已归档 ${archive.archived || 0} 条`,
    },
    {
      title: '做种校验',
      icon: 'mdi-check-circle-outline',
      module: 'seed',
      settings: 'seed',
      desc: cards.seed?.skipverify ? '跳过校验' : '按需校验',
    },
    {
      title: '站点标签',
      icon: 'mdi-tag-multiple',
      module: 'tag',
      settings: 'tag',
      desc: `Tracker 映射 ${module('tag').metrics?.['Tracker 映射'] || 0} · 转种、辅种后打标签`,
    },
    {
      title: '同步删除',
      icon: 'mdi-delete-outline',
      module: 'sync_delete',
      desc: `队列 ${module('sync_delete').metrics?.['队列中或处理未完'] || 0} · 待处理 ${module('sync_delete').pending || 0} · 完成 ${module('sync_delete').metrics?.['已完成'] || 0}`,
      tab: 'sync_delete',
    },
    {
      title: '自动删除',
      icon: 'mdi-delete-clock-outline',
      module: 'auto_delete',
      desc: `调试 ${overview.value?.auto_delete?.debug_rules || 0} · 正式 ${overview.value?.auto_delete?.delete_rules || 0} · 待处理 ${module('auto_delete').pending || 0}`,
      tab: 'auto_delete',
    },
  ].map(card => {
    const { state, pending } = module(card.module)
    return { ...card, status: card.status || moduleOverviewStatus(state, pending) }
  })
})

watch(() => `${speedMonitor.value.service_status}|${speedMonitor.value.state_error || ''}`, value => {
  if (value.startsWith('error|')) speedMonitorDetailsExpanded.value = true
})
watch(
  () => `${uploadLimit.value.service_status || ''}|${(uploadLimit.value.errors || []).join('|')}|${uploadLimitDownloaderRows.value.filter(item => item.error).map(item => item.id).join('|')}`,
  value => {
    if (value.startsWith('degraded|') || value.startsWith('error|')) uploadLimitDetailsExpanded.value = true
  },
)

async function loadOverview({ silent = false } = {}) {
  const request = beginPageRequest()
  loading.value = true
  error.value = ''
  try {
    const requestOptions = { feedback: 'silent' }
    const overviewResp = await getApi('overview', requestOptions)
    if (!isCurrentPageRequest(request)) return
    if (overviewResp?.code && overviewResp.code !== 0 && !overviewResp.cards) {
      throw new Error(overviewResp?.msg || '总览加载失败')
    }
    overview.value = { ...(overviewResp || {}), upload_limit: overviewResp?.upload_limit || {} }
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!isCurrentPageRequest(request)) return
    error.value = e?.message || '总览加载失败'
  } finally {
    if (isCurrentPageRequest(request)) loading.value = false
  }
}

function loadHistory(page, scroll = false) {
  return namingHistory.load((index, signal, pageSize) =>
    getApi(`rename_history?page=${index}&page_size=${pageSize}`, { signal, feedback: 'silent' }),
  { page, scroll })
}

function loadArchive(page, scroll = false) {
  return archiveHistory.load((index, signal, pageSize) =>
    getApi(`rename_archive?page=${index}&page_size=${pageSize}`, { signal, feedback: 'silent' }),
  { page, scroll })
}

async function selectTab(key, { pendingOnly = false } = {}) {
  if (pageDisposed) return
  stopOverviewAutoRefresh()
  syncPendingOnly.value = pendingOnly
  activeTab.value = key
  const owns = pageActionScope()
  await refreshActive()
  if (owns()) syncOverviewAutoRefresh()
}

function openSyncReview() {
  void selectTab('sync_delete', { pendingOnly: true })
}

function openTransferSettings() {
  if (!props.show_switch || !canManage.value) return
  requestTransferSettings(props.pluginId)
  emit('switch')
}

function openOverviewModule(tab) {
  if (tab === 'sync_delete') void selectTab(tab, { pendingOnly: Number(overview.value?.modules?.find(item => item.key === 'sync_delete')?.pending || 0) > 0 })
  else if (['auto_delete', 'reseed', 'history'].includes(tab)) void selectTab(tab)
}
function featureCanNavigate(card) {
  return Boolean(card.tab || (card.settings && props.show_switch && canManage.value))
}
function openFeatureCard(card) {
  if (!featureCanNavigate(card)) return
  if (card.tab) openOverviewModule(card.tab)
  else if (requestModuleSettings(props.pluginId, card.settings)) emit('switch')
}

async function refreshActive() {
  if (activeTab.value === 'reseed') return reseedPane.value?.refresh()
  if (activeTab.value === 'sync_delete') return syncDeletePane.value?.refresh()
  if (activeTab.value === 'auto_delete') return autoDeletePane.value?.refresh()
  if (activeTab.value === 'overview') return loadOverview()
  if (activeTab.value === 'history') return loadHistory()
  if (activeTab.value === 'archive') return loadArchive()
}

function formatSpeed(value) {
  const speed = Number(value || 0)
  if (!speed) return '未建立'
  if (speed >= 1024 * 1024) return `${(speed / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(speed / 1024).toFixed(1)} KiB/s`
}

function formatUploadRate(value) {
  const rate = Number(value || 0)
  if (rate >= 1024 * 1024) return `${(rate / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(rate / 1024).toFixed(1)} KiB/s`
}

function dispositionLabel(action) {
  return {
    close: '关闭告警', request_delete: '等待删除确认', cancel_delete: '取消删除',
    confirm_delete: '删除成功', delete_failed: '删除失败', recovered: '速度恢复',
    completed: '任务完成', deleted: '任务删除',
  }[action] || action || '暂无处置'
}

function isOverviewVisible() {
  return !pageDisposed && activeTab.value === 'overview' && document.visibilityState === 'visible'
}

async function refreshVisibleOverview() {
  if (!isOverviewVisible() || overviewRefreshPending || loading.value) return
  overviewRefreshPending = true
  try {
    await loadOverview({ silent: true })
  } finally {
    overviewRefreshPending = false
  }
}

function stopOverviewAutoRefresh() {
  if (!overviewRefreshTimer) return
  window.clearInterval(overviewRefreshTimer)
  overviewRefreshTimer = null
}

function syncOverviewAutoRefresh({ refresh = false } = {}) {
  stopOverviewAutoRefresh()
  if (!isOverviewVisible()) return
  if (refresh) void refreshVisibleOverview()
  overviewRefreshTimer = window.setInterval(refreshVisibleOverview, OVERVIEW_REFRESH_INTERVAL_MS)
}

function handleVisibilityChange() {
  syncOverviewAutoRefresh({ refresh: true })
}

async function doRecovery(hash) {
  if (!hash || recordActionDisabled.value) return
  const owns = pageActionScope()
  recordAction.value = { kind: 'recovery', hash }
  actionMsg.value = ''
  actionOk.value = false
  try {
    const resp = await postApi('recovery_torrent', { hash })
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '恢复成功' : '恢复失败')
    actionOk.value = resp?.code === 0
    if (resp?.code === 0) await loadHistory()
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '恢复失败'
  } finally {
    if (owns()) recordAction.value = null
  }
}

async function doDelete(hash) {
  if (!hash || recordActionDisabled.value) return
  const owns = pageActionScope()
  recordAction.value = { kind: 'delete', hash }
  actionMsg.value = ''
  actionOk.value = false
  try {
    const resp = await postApi('delete_rename_history', { hash })
    if (!owns()) return
    actionOk.value = resp?.code === 0
    actionMsg.value = resp?.msg || '已删除'
    if (resp?.code === 0) await loadHistory()
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '删除失败'
  } finally {
    if (owns()) recordAction.value = null
  }
}

async function doRetryRenames() {
  if (recordActionDisabled.value) return
  const owns = pageActionScope()
  actionMsg.value = ''
  actionOk.value = false
  retrying.value = true
  try {
    const resp = await postApi('retry_renames', {})
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '补刀完成' : '补刀失败')
    actionOk.value = resp?.code === 0
    if (resp?.code === 0) await refreshActive()
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionOk.value = false
    actionMsg.value = e?.message || '补刀失败'
  } finally {
    if (owns()) retrying.value = false
  }
}

async function doRetryRename(hash) {
  if (!hash || recordActionDisabled.value) return
  const fromArchive = activeTab.value === 'archive'
  const owns = pageActionScope()
  actionMsg.value = ''
  actionOk.value = false
  retryingHash.value = hash
  try {
    const resp = await postApi('retry_rename', { hash })
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '补刀完成' : '补刀失败')
    actionOk.value = resp?.code === 0
    if (resp?.code === 0 && !fromArchive) await loadHistory()
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionOk.value = false
    actionMsg.value = e?.message || '补刀失败'
  } finally {
    if (fromArchive && owns()) await loadArchive()
    if (owns()) retryingHash.value = ''
  }
}

async function restoreArchive(hash) {
  if (!hash || recordActionDisabled.value) return
  const owns = pageActionScope()
  actionMsg.value = ''
  actionOk.value = false
  restoringHash.value = hash
  try {
    const resp = await postApi('restore_rename_archive', { hash })
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '已恢复' : '恢复失败')
    actionOk.value = resp?.code === 0
    if (resp?.code === 0) await loadArchive()
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '恢复失败'
  } finally {
    if (owns()) restoringHash.value = ''
  }
}

async function deleteArchive(hash) {
  if (!hash || recordActionDisabled.value) return
  const owns = pageActionScope()
  actionMsg.value = ''
  actionOk.value = false
  deletingHash.value = hash
  try {
    const resp = await postApi('delete_rename_archive', { hash })
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '已删除' : '删除失败')
    actionOk.value = resp?.code === 0
    if (resp?.code === 0) await loadArchive()
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '删除失败'
  } finally {
    if (owns()) deletingHash.value = ''
  }
}

onMounted(() => {
  emit('layout', { maxWidth: '84rem' })
  document.addEventListener('visibilitychange', handleVisibilityChange)
  void loadOverview()
  syncOverviewAutoRefresh()
})
onBeforeUnmount(() => {
  pageDisposed = true
  pageRequestRevision++
  stopOverviewAutoRefresh()
  document.removeEventListener('visibilitychange', handleVisibilityChange)
})

let permissionsRevision = 0
let permissionController = null
async function loadPermissions(refresh = false) {
  const revision = ++permissionsRevision
  permissionController?.abort()
  const controller = new AbortController()
  permissionController = controller
  const api = props.api
  const id = props.pluginId
  const current = () => !pageDisposed && revision === permissionsRevision && api === props.api && id === props.pluginId
  canManage.value = false
  permissionError.value = ''
  permissionStatus.value = 'loading'
  try {
    const value = await getManagementPermission(api, { signal: controller.signal, refresh: refresh === true })
    if (!current()) return
    if (typeof value?.can_manage !== 'boolean') throw new Error('权限接口未返回明确结果')
    canManage.value = value.can_manage
    permissionStatus.value = value.can_manage ? 'granted' : 'denied'
  } catch (reason) {
    if (!current()) return
    permissionStatus.value = 'error'
    permissionError.value = reason?.name === 'PermissionTimeoutError' ? '权限核验超时，请重新检查。' : isApiRequestCancellation(reason) ? '权限核验被中断，请重新检查。' : '当前登录身份核验失败，请重新检查。'
  } finally {
    if (permissionController === controller) permissionController = null
  }
}
watch(() => [props.api, props.pluginId], loadPermissions, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => permissionController?.abort())
function handleBack() {
  if (recordDeletionTarget.value) {
    if (recordAction.value || deletingHash.value) return false
    recordDeletionTarget.value = null
    return true
  }
  return namingHistoryPanel.value?.handleBack?.() === true || archiveHistoryPanel.value?.handleBack?.() === true
    || reseedPane.value?.handleBack?.() === true || syncDeletePane.value?.handleBack?.() === true || autoDeletePane.value?.handleBack?.() === true
}
defineExpose({ handleBack })
</script>

<template>
  <div class="dm-page dm-ui" :class="{ 'dm-page--history': historyTab }">
    <VAlert v-if="permissionStatus === 'denied' || permissionStatus === 'error'" :type="permissionStatus === 'error' ? 'warning' : 'info'" variant="tonal" density="compact" :data-permission-status="permissionStatus">
      {{ permissionStatus === 'denied' ? '当前登录身份没有管理权限，页面为只读模式。' : permissionError }}
      <VBtn size="small" variant="text" class="ml-2" @click="loadPermissions(true)">重新检查</VBtn>
    </VAlert>
    <VToolbar density="comfortable" height="64" class="dm-toolbar">
      <VIcon icon="mdi-download" class="dm-toolbar-brand ms-3 me-2" />
      <div class="dm-toolbar-title">下载中心</div>
      <VSpacer />
      <div class="dm-toolbar-actions">
        <VBtn icon="mdi-refresh" variant="text" size="40" title="刷新" aria-label="刷新" :loading="activeLoading" @click="refreshActive" />
        <VBtn icon="mdi-cog-outline" variant="text" size="40" title="设置" aria-label="设置" v-if="props.show_switch" :disabled="!canManage" @click="emit('switch')" />
        <VBtn icon="mdi-close" variant="text" size="40" title="关闭" aria-label="关闭" @click="emit('close')" />
      </div>
    </VToolbar>
    <VDivider />
    <div class="dm-progress-slot"><VProgressLinear v-show="activeLoading" indeterminate color="primary" height="2" aria-label="正在刷新详情数据" /></div>

    <div class="dm-layout">
      <nav class="dm-side">
        <VList density="compact" nav class="dm-side-list py-2">
          <VListItem v-for="tab in tabs" :key="tab.key" :active="activeTab === tab.key" color="primary" rounded="lg" class="dm-side-item" @click="selectTab(tab.key)">
            <template #prepend><VIcon :icon="tab.icon" /></template>
            <VListItemTitle>{{ tab.title }}</VListItemTitle>
          </VListItem>
        </VList>
      </nav>

      <main class="dm-main" :class="{ 'dm-main--history': historyTab }">
        <VAlert v-if="actionMsg" :type="actionOk ? 'success' : 'error'" variant="tonal" class="mb-3" closable density="compact" @click:close="actionMsg = ''">{{ actionMsg }}</VAlert>
        <VAlert v-if="error" type="error" variant="tonal" class="mb-3" density="compact">{{ error }}</VAlert>
        <div v-if="initialLoading" class="dm-state">
          <VProgressCircular indeterminate color="primary" />
        </div>

        <div v-else-if="activeTab === 'overview' && !overview" class="dm-state dm-overview-unavailable">
          <span>总览数据暂不可用</span>
          <VBtn size="small" variant="tonal" prepend-icon="mdi-refresh" :loading="loading" @click="loadOverview()">重试</VBtn>
        </div>

        <section v-else-if="activeTab === 'overview'" class="dm-pane dm-overview-pane">
          <header class="dm-page-heading"><div class="dm-eyebrow">运行概览</div><h2>运行总览</h2><p>每一条自动化链路，都有清晰的状态与恢复入口。</p></header>
          <div class="dm-overview-stat-grid">
            <article v-for="card in overviewCoreCards" :key="card.title" class="dm-overview-stat dm-sample-card dm-status-surface" :data-tone="card.tone">
                <div class="dm-overview-stat-label">{{ card.title }}<VIcon :icon="card.icon" size="18" /></div>
                <div class="dm-overview-stat-value">{{ card.value }}</div>
                <div class="dm-overview-stat-desc">{{ card.desc }}</div>
            </article>
          </div>

          <section v-if="overviewAttentionItems.length" class="dm-attention-panel mt-3" aria-label="需要关注">
            <div class="dm-section-heading">
              <div>
                <div class="dm-section-title">需要关注</div>
              </div>
              <VChip color="warning" size="small" variant="tonal">{{ overviewAttentionItems.length }} 项</VChip>
            </div>
            <div class="dm-attention-list">
              <div v-for="item in overviewAttentionItems" :key="`${item.title}-${item.detail}`" class="dm-attention-item">
                <VIcon :icon="item.icon" :color="item.color" size="18" />
                <div class="min-w-0">
                  <strong>{{ item.title }}</strong>
                  <div class="text-caption text-medium-emphasis dm-break-text">{{ item.detail }}</div>
                </div>
                <VBtn v-if="item.settings && props.show_switch && canManage" size="small" variant="text" color="primary" class="text-none" @click="openTransferSettings">去设置</VBtn>
                <VBtn v-else-if="item.tab" size="small" variant="text" color="primary" class="text-none" @click="openOverviewModule(item.tab)">查看</VBtn>
              </div>
            </div>
          </section>

          <div class="dm-runtime-grid mt-3">
          <section class="dm-runtime-section" data-runtime-section="speed-monitor">
            <div class="dm-runtime-heading">
              <div>
                <div class="dm-runtime-title">速度监控</div>
              </div>
              <div class="dm-runtime-actions">
                <VChip size="small" :color="speedMonitorStatus.color" variant="tonal">{{ speedMonitorStatus.label }}</VChip>
                <VBtn variant="text" size="small" class="text-none" :append-icon="speedMonitorDetailsExpanded ? 'mdi-chevron-up' : 'mdi-chevron-down'" @click="speedMonitorDetailsExpanded = !speedMonitorDetailsExpanded">
                  {{ speedMonitorDetailsExpanded ? '收起明细' : '展开明细' }}
                </VBtn>
              </div>
            </div>

            <div class="dm-monitor-summary mt-3">
              <div class="dm-monitor-metric"><span>选中下载器</span><strong>{{ speedMonitor.selected_downloaders?.length || 0 }}</strong></div>
              <div class="dm-monitor-metric"><span>活跃会话</span><strong>{{ speedMonitor.active_sessions || 0 }}</strong></div>
              <div class="dm-monitor-metric"><span>待处理告警</span><strong>{{ speedMonitor.pending_alerts || 0 }}</strong></div>
            </div>
            <VAlert v-if="speedMonitor.state_error" type="error" variant="tonal" density="compact" class="mt-3">{{ speedMonitor.state_error }}</VAlert>

            <VExpandTransition>
              <div v-show="speedMonitorDetailsExpanded" class="dm-runtime-details">
                <div class="dm-runtime-subtitle">下载器基准</div>
                <div v-if="speedBaselines.length" class="dm-monitor-baselines">
                  <div v-for="item in speedBaselines" :key="item.downloader_id" class="dm-monitor-baseline">
                    <div class="dm-monitor-baseline-head">
                      <div class="min-w-0">
                        <strong class="text-body-2">{{ item.downloader_id }}</strong>
                        <div class="text-caption text-medium-emphasis">{{ item.status === 'trusted' ? '可信基准' : '校准中' }} · {{ item.sample_count }}/{{ item.min_samples }} 样本</div>
                      </div>
                      <VChip size="x-small" :color="item.status === 'trusted' ? 'success' : 'warning'" variant="tonal">{{ item.status === 'trusted' ? '可信' : '校准中' }}</VChip>
                    </div>
                    <div class="dm-baseline-values">
                      <span>当前参考 <strong>{{ formatSpeed(item.reference_speed_bps) }}</strong></span>
                      <span>可信 <strong>{{ formatSpeed(item.trusted_speed_bps) }}</strong></span>
                      <span>临时 <strong>{{ formatSpeed(item.provisional_speed_bps) }}</strong></span>
                    </div>
                    <div v-if="item.relative_only" class="dm-relative-note">相对基准：未配置绝对保护下限</div>
                  </div>
                </div>
                <div v-else class="dm-monitor-empty">尚无下载器基准数据</div>

                <div class="dm-runtime-subtitle mt-4">最近处置</div>
                <div v-if="speedMonitor.last_disposition" class="dm-disposition">
                  <strong>{{ dispositionLabel(speedMonitor.last_disposition.action) }}</strong>
                  <span>{{ speedMonitor.last_disposition.downloader_id }} · {{ speedMonitor.last_disposition.name || speedMonitor.last_disposition.torrent_hash }}</span>
                  <span v-if="speedMonitor.last_disposition.error" class="text-error dm-break-text">{{ speedMonitor.last_disposition.error }}</span>
                </div>
                <div v-else class="dm-monitor-empty">暂无告警处置记录</div>
              </div>
            </VExpandTransition>
          </section>

          <section class="dm-runtime-section" data-runtime-section="upload-limit">
            <div class="dm-runtime-heading">
              <div>
                <div class="dm-runtime-title">上传限速</div>
              </div>
              <div class="dm-runtime-actions">
                <VChip size="small" :color="uploadLimitStatus.color" variant="tonal">{{ uploadLimitStatus.label }}</VChip>
                <VBtn variant="text" size="small" class="text-none" :append-icon="uploadLimitDetailsExpanded ? 'mdi-chevron-up' : 'mdi-chevron-down'" @click="uploadLimitDetailsExpanded = !uploadLimitDetailsExpanded">
                  {{ uploadLimitDetailsExpanded ? '收起明细' : '展开明细' }}
                </VBtn>
              </div>
            </div>

            <VAlert v-for="runtimeError in uploadLimit.errors || []" :key="runtimeError" type="warning" variant="tonal" density="compact" class="mt-3">
              {{ runtimeError }}
            </VAlert>
            <div class="dm-upload-summary mt-3">
              <div class="dm-monitor-metric"><span title="实际上传流量，不代表分配额度">实时速率</span><strong>{{ formatUploadRate(uploadLimit.upload_rate_bps) }}</strong></div>
              <div class="dm-monitor-metric"><span>受限任务</span><strong>{{ uploadLimit.managed_torrents || 0 }}</strong></div>
              <div class="dm-monitor-metric"><span>宽限任务</span><strong>{{ uploadLimit.grace_torrents || 0 }}</strong></div>
            </div>
            <div v-if="uploadLimitUsage.length" class="dm-upload-usage" aria-label="下载器上传用量">
              <div v-for="item in uploadLimitUsage" :key="item.id" class="dm-upload-usage-row">
                <div class="dm-upload-usage-label"><span>{{ item.id }}</span><span>{{ formatUploadRate(item.rate) }} / {{ item.limit }} KiB/s · {{ item.text }}</span></div>
                <VProgressLinear :model-value="item.percent" height="6" rounded color="primary" :aria-label="item.id + '实时上传占全局上限'" />
              </div>
            </div>

            <VExpandTransition>
              <div v-show="uploadLimitDetailsExpanded" class="dm-runtime-details">
                <div class="dm-runtime-subtitle">下载器状态</div>
                <div v-if="uploadLimitDownloaderRows.length" class="dm-upload-status-grid">
                  <div v-for="item in uploadLimitDownloaderRows" :key="item.id" class="dm-upload-status-card">
                    <div class="dm-upload-status-head">
                      <div class="min-w-0">
                        <strong class="text-body-2">{{ item.id }}</strong>
                        <div class="text-caption text-medium-emphasis">{{ item.type === 'transmission' ? 'Transmission' : 'qBittorrent' }}</div>
                      </div>
                      <VChip size="x-small" :color="item.error ? 'warning' : 'success'" variant="tonal">{{ item.error ? '异常' : '正常' }}</VChip>
                    </div>
                    <div class="dm-upload-values">
                      <span>实时 <strong>{{ formatUploadRate(item.upload_rate_bps) }}</strong></span>
                      <span>{{ item.type === 'transmission' ? 'Session 全局上限' : 'QB 全局上限' }} <strong>{{ item.total_limit_kib }} KiB/s</strong></span>
                      <span>受限任务 <strong>{{ item.managed_torrents || 0 }}</strong></span>
                      <span>宽限任务 <strong>{{ item.grace_torrents || 0 }}</strong></span>
                    </div>
                    <div v-if="item.error" class="text-caption text-warning mt-2 dm-break-text">{{ item.error }}</div>
                  </div>
                </div>
                <div v-else class="dm-monitor-empty">当前没有启用的限速下载器</div>

                <div class="dm-runtime-subtitle mt-4">受限站点</div>
                <div v-if="uploadLimitSiteRows.length" class="dm-upload-site-status">
                  <div v-for="item in uploadLimitSiteRows" :key="item.key" class="dm-upload-site-status-row">
                    <div class="min-w-0">
                      <strong class="text-body-2">{{ item.name }}</strong>
                      <div class="text-caption text-medium-emphasis">{{ item.torrent_count }} 个任务 · {{ item.downloaders?.join('、') }}</div>
                    </div>
                    <span class="text-caption">实时 <strong>{{ formatUploadRate(item.upload_rate_bps) }}</strong></span>
                    <span class="text-caption">站点额度 <strong>{{ item.allocated_kib }} KiB/s</strong></span>
                    <span class="text-caption">站点上限 <strong>{{ item.limit_kib }} KiB/s</strong></span>
                  </div>
                </div>
                <div v-else class="dm-monitor-empty">当前没有填写正数上限的受限站点</div>
              </div>
            </VExpandTransition>
          </section>
          </div>

          <section class="dm-feature-section mt-4">
            <div class="dm-section-heading">
              <div>
                <div class="dm-section-title">功能状态</div>
              </div>
              <span class="dm-eyebrow">8 个模块 · 快速直达</span>
            </div>
            <div class="dm-feature-grid mt-2">
              <div v-for="card in overviewFeatureCards" :key="card.title" :title="card.hint" class="dm-feature-card"
                :class="{ 'dm-feature-card--link': featureCanNavigate(card) }" :role="featureCanNavigate(card) ? 'button' : undefined"
                :tabindex="featureCanNavigate(card) ? 0 : undefined" :aria-label="featureCanNavigate(card) ? '查看' + card.title : undefined"
                @click="openFeatureCard(card)" @keydown.enter="openFeatureCard(card)" @keydown.space.prevent="openFeatureCard(card)">
                <span class="dm-module-icon"><VIcon :icon="card.icon" size="17" /></span>
                <div class="dm-feature-copy">
                  <div class="dm-feature-title">{{ card.title }}</div>
                  <div class="dm-feature-desc" :title="card.desc">{{ card.desc }}</div>
                </div>
                <div class="dm-feature-end">
                  <VChip v-if="card.status" class="dm-feature-status" size="x-small" variant="tonal" :color="card.status.color">{{ card.status.label }}</VChip>
                  <span class="dm-feature-action">
                    <VIcon v-if="featureCanNavigate(card)" icon="mdi-chevron-right" size="18" color="primary" aria-hidden="true" />
                  </span>
                </div>
              </div>
            </div>
          </section>
        </section>

        <section v-else-if="activeTab === 'reseed'" class="dm-history-host">
          <ReseedTask ref="reseedPane" :can-manage="canManage" :api="props.api" :plugin-id="props.pluginId" />
        </section>

        <section v-else-if="activeTab === 'sync_delete'" class="dm-history-host">
          <SyncDeletePane :can-manage="canManage" ref="syncDeletePane" :api="props.api" :plugin-id="props.pluginId" :initial-pending-only="syncPendingOnly" :show-refresh="false" />
        </section>

        <section v-else-if="activeTab === 'auto_delete'" class="dm-history-host">
          <AutoDeletePane ref="autoDeletePane" :can-manage="canManage" :api="props.api" :plugin-id="props.pluginId" mode="history" :show-refresh="false" />
        </section>
        <HistoryPanel v-else-if="activeTab === 'history'" ref="namingHistoryPanel" :pagination="namingHistory.state" label="命名记录" title="命名记录"
          :subtitle="`共 ${namingHistory.state.total} 条记录`"
          @page="loadHistory($event, true)" @retry="namingHistory.retry" @page-size="namingHistory.changePageSize">
          <template #tools><VBtn :disabled="recordActionDisabled" variant="tonal" size="small" prepend-icon="mdi-auto-fix" class="text-none" @click="doRetryRenames" :loading="retrying">批量补刀</VBtn></template>
          <div v-if="namingHistory.state.data && records.length === 0" class="dm-state dm-history-empty">
            <VIcon icon="mdi-history" size="48" color="grey-lighten-1" class="mb-2" />
            <div>暂无命名记录</div>
          </div>
          <div v-else>
            <HistoryRow v-for="r in records" :key="props.pluginId + ':' + r.hash"
              :time="formatHistoryTime(r.time)" :name="r.after_name || r.original_name || r.hash"
              :subtitle="!r.success ? r.reason : r.original_name && r.after_name !== r.original_name ? '原名：' + r.original_name : ''"
              :status="r.success ? '成功' : '失败'" :color="r.success ? 'success' : 'error'">
              <dl class="dm-history-facts">
                <dt>原始名称</dt><dd>{{ r.original_name || '—' }}</dd>
                <dt>命名后</dt><dd>{{ r.after_name || '—' }}</dd>
                <template v-if="!r.success && r.reason"><dt>原因</dt><dd class="text-error">{{ r.reason }}</dd></template>
              </dl>
              <div class="dm-history-actions">
                <VBtn :disabled="recordActionDisabled" size="small" variant="tonal" color="primary" prepend-icon="mdi-auto-fix" @click="doRetryRename(r.hash)" :loading="retryingHash === r.hash">命名补刀</VBtn>
                <VBtn :disabled="recordActionDisabled" v-if="r.success" size="small" variant="tonal" color="warning" prepend-icon="mdi-undo" :loading="recordAction?.kind === 'recovery' && recordAction.hash === r.hash" @click="doRecovery(r.hash)">恢复原名</VBtn>
                <VBtn :disabled="recordActionDisabled" size="small" variant="text" color="error" prepend-icon="mdi-delete-outline" :loading="recordAction?.kind === 'delete' && recordAction.hash === r.hash" @click="requestRecordDeletion(r)">删除记录</VBtn>
              </div>
            </HistoryRow>
          </div>
        </HistoryPanel>

        <HistoryPanel v-else-if="activeTab === 'archive'" ref="archiveHistoryPanel" :pagination="archiveHistory.state" label="归档记录" title="归档记录"
          :subtitle="`共 ${archiveHistory.state.total} 条记录`"
          @page="loadArchive($event, true)" @retry="archiveHistory.retry" @page-size="archiveHistory.changePageSize">
          <div v-if="archiveHistory.state.data && archiveRecords.length === 0" class="dm-state dm-history-empty">
            <VIcon icon="mdi-archive-outline" size="48" color="grey-lighten-1" class="mb-2" />
            <div>暂无归档记录</div>
          </div>
          <div v-else>
            <HistoryRow v-for="r in archiveRecords" :key="props.pluginId + ':' + r.hash"
              :time="formatHistoryTime(r.archived_at || r.last_failed_at)" :name="r.name || r.hash"
              :subtitle="[`失败 ${r.fail_count || 0} 次`, r.archive_reason || r.reason].filter(Boolean).join(' · ')"
              :status="r.category_label || r.category" color="warning">
              <dl class="dm-history-facts">
                <dt>失败次数</dt><dd>{{ r.fail_count || 0 }}</dd>
                <dt>归档原因</dt><dd>{{ r.archive_reason || r.reason || '—' }}</dd>
              </dl>
              <div class="dm-history-actions">
                <VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-auto-fix" @click="doRetryRename(r.hash)" :loading="retryingHash === r.hash" :disabled="recordActionDisabled">命名补刀</VBtn>
                <VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-archive-arrow-up-outline" @click="restoreArchive(r.hash)" :loading="restoringHash === r.hash" :disabled="recordActionDisabled">恢复记录</VBtn>
                <VBtn size="small" variant="text" color="error" prepend-icon="mdi-delete-outline" @click="requestRecordDeletion(r, true)" :loading="deletingHash === r.hash" :disabled="recordActionDisabled">删除记录</VBtn>
              </div>
            </HistoryRow>
          </div>
        </HistoryPanel>
      </main>
    </div>
    <VDialog :model-value="Boolean(recordDeletionTarget)" @update:model-value="!$event && !recordAction && !deletingHash && (recordDeletionTarget = null)" :persistent="Boolean(recordAction || deletingHash)" max-width="560" scrollable>
      <VCard class="dm-ui"><VCardTitle class="dm-dialog-title dm-dialog-heading">确认删除记录<VSpacer /><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="Boolean(recordAction || deletingHash)" @click="recordDeletionTarget = null" /></VCardTitle>
        <VDivider /><VCardText class="dm-dialog-body"><p>{{ recordDeletionTarget?.name }}</p><p>只删除这条{{ recordDeletionTarget?.archive ? '归档' : '命名' }}记录，不删除种子或下载数据。删除无法撤销，这条记录的补刀与恢复入口也会消失。</p><VAlert v-if="actionMsg && !actionOk" type="error" variant="tonal" density="compact">{{ actionMsg }}</VAlert></VCardText><VDivider />
        <VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" :disabled="Boolean(recordAction || deletingHash)" @click="recordDeletionTarget = null">取消</VBtn><VBtn color="error" variant="flat" :disabled="recordActionDisabled" :loading="Boolean(recordAction || deletingHash)" @click="confirmRecordDeletion">确认删除</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </div>
</template>
