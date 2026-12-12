<script setup>
import { computed, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { downloadBackup, getPluginApi, isRequestCancellation, postPluginApi } from './api'
import { usePluginHost } from '../host.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'BackupCenter' },
  sourcePluginId: { type: String, default: '' },
  navKey: { type: String, default: 'main' },
  refreshKey: { type: Number, default: 0 },
  showClose: { type: Boolean, default: true },
  showSettings: { type: Boolean, default: false },
  show_switch: { type: Boolean, default: false },
})
const host = usePluginHost(props, { onResume: refreshAll, onBack: closeTopDialog })
const requestSequences = { loadOverview: 0, loadLogs: 0, createBackup: 0, verifyBackup: 0, deleteBackup: 0, exportBackup: 0, showGuide: 0 }
const emit = defineEmits(['close', 'switch', 'layout'])

const activeTab = ref('overview')
const loading = ref(false)
const logsLoading = ref(false)
const hasLoadedOverview = ref(false)
const hasLoadedLogs = ref(false)
const overviewError = ref('')
const logsError = ref('')
const actionLoading = ref('')
const overview = ref({ backups: [], installed_plugin_ids: [], plugin_options: [] })
const logs = ref([])
const selectedBackupId = ref('')
const preview = ref(null)
const previewTarget = shallowRef(null)
const restoreSubmitting = ref(false)
const guide = ref(null)
const createDialog = ref(false)
const restoreDialog = ref(false)
const guideDialog = ref(false)
const backupDetailDialog = ref(false)
const logDetailDialog = ref(false)
const backupDetail = ref(null)
const logDetail = ref(null)
const feedback = reactive({ show: false, message: '', color: 'success' })
const createForm = reactive({
  target: 'plugin',
  pluginId: '',
  pluginSelection: {
    configuration: false,
    data: false,
  },
  moviepilotSelection: {
    mp_settings: false,
    app_env: false,
    plugin_settings: false,
    cookies: false,
    plugin_data: false,
    plugin_files: false,
  },
})
const restoreForm = reactive({
  password: '',
  pluginIds: [],
  selection: {
    mpSettings: false,
    pluginSettings: false,
    pluginData: false,
  },
})
const pageRoot = ref(null)
const listViewport = ref(null)
const restoreSelect = ref(null)
const listHeight = ref(0)
const containerWidth = ref(Infinity)
const viewportWidth = ref(Infinity)
const fieldWidth = ref(Infinity)
const rowHeight = 54
let observer
let previewRevision = 0
let pageDisposed = false

function invalidateRestorePreview() {
  previewRevision += 1
  preview.value = null
  previewTarget.value = null
  restoreDialog.value = false
  if (actionLoading.value.startsWith('preview:')) actionLoading.value = ''
}

function isCurrentPreview(target) {
  return host.active && !pageDisposed && target?.owner?.current() && target?.revision === previewRevision
    && target.api === host.api && target.pluginId === host.pluginId
    && target.backupId === selectedBackupId.value
}

watch([selectedBackupId, () => host.sdk, () => host.pluginId, () => host.api], invalidateRestorePreview, { flush: 'sync' })

const tabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' },
  { key: 'backups', title: '备份记录', icon: 'mdi-archive-outline' },
  { key: 'restore', title: '恢复中心', icon: 'mdi-database-arrow-left-outline' },
  { key: 'logs', title: '运行日志', icon: 'mdi-text-box-search-outline' },
]
const settingsShortcutVisible = computed(() => props.showSettings || props.show_switch)
const backups = computed(() => overview.value?.backups || [])
const totalSize = computed(() => backups.value.every(item => item.package_size != null)
  ? formatSize(backups.value.reduce((sum, item) => sum + Number(item.package_size), 0)) : '—')
const narrow = computed(() => containerWidth.value <= 760 || viewportWidth.value <= 760)
const selectionLimit = computed(() => fieldWidth.value <= 320 || narrow.value ? 1 : 3)
const hiddenCount = computed(() => Math.max(0, restoreForm.pluginIds.length - selectionLimit.value))
const pageNumbers = reactive({ backups: 1, logs: 1 })
const isHistory = computed(() => activeTab.value === 'backups' || activeTab.value === 'logs')
const historyItems = computed(() => activeTab.value === 'logs' ? logs.value : backups.value)
const pageSize = computed(() => narrow.value ? 10 : Math.max(1, Math.floor(listHeight.value / rowHeight)))
const pageCount = computed(() => Math.max(1, Math.ceil(historyItems.value.length / pageSize.value)))
const pageNumber = computed(() => Math.min(pageNumbers[activeTab.value] || 1, pageCount.value))
const visibleItems = computed(() => {
  if (!isHistory.value) return backups.value.slice(0, 3)
  const start = (pageNumber.value - 1) * pageSize.value
  return historyItems.value.slice(start, start + pageSize.value)
})
function changePage(number) {
  if (!isHistory.value) return
  pageNumbers[activeTab.value] = Math.min(pageCount.value, Math.max(1, number))
  if (listViewport.value) listViewport.value.scrollTop = 0
}
watch([pageCount, activeTab], () => {
  if (isHistory.value) pageNumbers[activeTab.value] = pageNumber.value
})
function measureLayout() {
  if (typeof window !== 'undefined') viewportWidth.value = window.innerWidth
  const width = pageRoot.value?.getBoundingClientRect?.().width
  if (width > 0) containerWidth.value = width
  const height = listViewport.value?.clientHeight
  if (height > 0) listHeight.value = height
  const field = restoreSelect.value?.$el?.querySelector?.('.v-field')
  fieldWidth.value = field?.getBoundingClientRect?.().width || Infinity
}
function observeLayout() {
  observer?.disconnect()
  if (pageDisposed) return
  measureLayout()
  if (typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(measureLayout)
  const field = restoreSelect.value?.$el?.querySelector?.('.v-field')
  for (const element of [pageRoot.value, listViewport.value, field]) if (element) observer.observe(element)
}
watch([pageRoot, listViewport, restoreSelect, activeTab], observeLayout, { flush: 'post' })

function closeTopDialog() {
  if (restoreSubmitting.value || (createDialog.value && actionLoading.value === 'create')) return true
  for (const dialog of [guideDialog, restoreDialog, createDialog, logDetailDialog, backupDetailDialog]) {
    if (!dialog.value) continue
    dialog.value = false
    return true
  }
  return false
}
function openDetail(item) {
  if (activeTab.value === 'logs') {
    logDetail.value = item
    logDetailDialog.value = true
  } else {
    backupDetail.value = item
    backupDetailDialog.value = true
  }
}
const backupOptions = computed(() => backups.value.map(item => ({
  title: backupOptionTitle(item),
  value: item.backup_id,
})))
const selectedBackup = computed(() => (
  backups.value.find(item => item.backup_id === selectedBackupId.value) || null
))
const selectedBackupLabel = computed(() => (
  selectedBackup.value ? backupDisplayName(selectedBackup.value) : selectedBackupId.value
))
const createPluginOptions = computed(() => {
  const options = overview.value?.plugin_options || []
  if (options.length) return options
  return (overview.value?.installed_plugin_ids || []).map(value => ({ title: value, value }))
})
const pluginTitleById = computed(() => new Map(
  createPluginOptions.value.map(item => [item.value, item.title]),
))
const restorePluginOptions = computed(() => (
  (preview.value?.manifest?.selected_plugins || []).length
    ? preview.value.manifest.selected_plugins.map(item => ({
      title: item.name || pluginTitleById.value.get(item.id) || item.id,
      value: item.id,
    }))
    : (preview.value?.manifest?.selected_plugin_ids || []).map(value => ({
      title: pluginTitleById.value.get(value) || value,
      value,
    }))
 ).filter(item => !(preview.value?.excluded_plugin_ids || []).includes(item.value)))
const createSelection = computed(() => (
  createForm.target === 'plugin' ? createForm.pluginSelection : createForm.moviepilotSelection
))
const createScopeCount = computed(() => Object.values(createSelection.value).filter(Boolean).length)
const createReady = computed(() => (
  createScopeCount.value > 0
  && (createForm.target === 'moviepilot' || Boolean(createForm.pluginId))
))
const restoreScopeCount = computed(() => Object.values(restoreForm.selection).filter(Boolean).length)
const restoreNeedsPlugins = computed(() => (
  restoreForm.selection.pluginSettings || restoreForm.selection.pluginData
))
const restoreAvailable = computed(() => {
  const scope = preview.value?.manifest?.scope || {}
  return {
    mpSettings: Boolean(scope.mp_settings),
    pluginSettings: Boolean(scope.plugin_settings),
    pluginData: Boolean(scope.plugin_data || scope.plugin_files),
  }
})
const restoreReady = computed(() => (
  Boolean(preview.value?.online_restore_allowed)
  && isCurrentPreview(previewTarget.value)
  && !restoreSubmitting.value
  && restoreScopeCount.value > 0
  && (!restoreNeedsPlugins.value || restoreForm.pluginIds.length > 0)
))
const restoreDisabledReason = computed(() => {
  if (restoreSubmitting.value) return '恢复正在执行'
  if (!preview.value?.online_restore_allowed) return '主版本不兼容，不能在线恢复'
  if (!isCurrentPreview(previewTarget.value)) return '请重新预检这份备份'
  if (!restoreScopeCount.value) return '请先选择恢复内容'
  if (restoreNeedsPlugins.value && !restoreForm.pluginIds.length) return '请选择要恢复的插件'
  return ''
})

function notify(message, color = 'success') {
  feedback.show = true
  feedback.message = message
  feedback.color = color
}

function formatDate(value) {
  if (value == null || value === '') return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const pad = number => String(number).padStart(2, '0')
  return `${String(date.getFullYear()).padStart(4, '0')}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function formatSize(bytes) {
  if (bytes == null || !Number.isFinite(Number(bytes))) return '—'
  const size = Number(bytes || 0)
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function formatDuration(milliseconds) {
  if (milliseconds == null || !Number.isFinite(Number(milliseconds))) return '—'
  const duration = Number(milliseconds || 0)
  if (duration < 1000) return `${duration} ms`
  if (duration < 60000) return `${(duration / 1000).toFixed(1)} 秒`
  return `${(duration / 60000).toFixed(1)} 分钟`
}

function operationLabel(operation) {
  return {
    automatic_backup: '自动备份',
    manual_backup: '手动备份',
    verify_backup: '备份校验',
    delete_backup: '删除备份',
    restore_logical: '在线恢复',
  }[operation] || '备份中心操作'
}

function backupKindLabel(kind) {
  return {
    automatic: '自动备份',
    emergency: '恢复前应急备份',
    manual: '手动备份',
  }[kind] || '备份'
}

function backupDisplayName(item = {}) {
  const explicitName = String(item.display_name || '').trim()
  return explicitName || `${backupKindLabel(item.backup_kind)} · ${formatDate(item.created_at)}`
}

function backupOptionTitle(item = {}) {
  return backupDisplayName(item)
}

function backupDownloadName(item = {}) {
  return backupDisplayName(item)
}

function scopeLabels(scope = {}) {
  const labels = {
    mp_settings: 'MP 设置',
    plugin_settings: '插件设置',
    plugin_data: '插件数据',
    plugin_files: '插件文件和缓存',
    app_env: '环境变量',
    cookies: '登录 Cookie',
  }
  return Object.entries(scope).filter(([, enabled]) => enabled).map(([key]) => labels[key])
}

async function loadOverview() {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.loadOverview
  const current = () => owner.current() && sequence === requestSequences.loadOverview
  loading.value = true
  overviewError.value = ''
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, 'overview') || {}
    if (!current()) return
    overview.value = result
    hasLoadedOverview.value = true
    if (!selectedBackup.value) selectedBackupId.value = backups.value[0]?.backup_id || ''
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    overviewError.value = error.message || '备份概览加载失败'
  } finally {
    if (!current()) return
    loading.value = false
  }
}

async function loadLogs() {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.loadLogs
  const current = () => owner.current() && sequence === requestSequences.loadLogs
  logsLoading.value = true
  logsError.value = ''
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, 'logs') || {}
    if (!current()) return
    logs.value = Array.isArray(result.logs) ? result.logs : []
    hasLoadedLogs.value = true
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    logsError.value = error.message || '运行日志加载失败'
  } finally {
    if (!current()) return
    logsLoading.value = false
  }
}

async function refreshAll() {
  await Promise.all([loadOverview(), loadLogs()])
}

function openCreate() {
  createForm.target = 'plugin'
  createForm.pluginId = ''
  Object.keys(createForm.pluginSelection).forEach(key => { createForm.pluginSelection[key] = false })
  Object.keys(createForm.moviepilotSelection).forEach(key => { createForm.moviepilotSelection[key] = false })
  createDialog.value = true
}

async function createBackup() {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.createBackup
  const current = () => owner.current() && sequence === requestSequences.createBackup
  if (!createScopeCount.value) {
    notify(createForm.target === 'plugin' ? '至少选择配置或数据中的一项' : '至少选择一项备份内容', 'warning')
    return
  }
  if (createForm.target === 'plugin' && !createForm.pluginId) {
    notify('请选择一个插件', 'warning')
    return
  }
  actionLoading.value = 'create'
  try {
    const result = await postPluginApi(owner.api, owner.pluginId, 'backups', {
      target: createForm.target,
      plugin_ids: createForm.target === 'plugin' ? [createForm.pluginId] : [],
      selection: { ...createSelection.value },
    })
    if (!current()) return
    createDialog.value = false
    selectedBackupId.value = result.backup_id
    notify(result.encrypted ? '加密备份已创建，可校验并下载' : '未加密备份已创建，可校验并下载')
    await loadOverview()
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '创建备份失败', 'error')
  } finally {
    if (!current()) return
    actionLoading.value = ''
    await loadLogs({ silent: true })
  }
}

async function verifyBackup(backupId) {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.verifyBackup
  const current = () => owner.current() && sequence === requestSequences.verifyBackup
  actionLoading.value = `verify:${backupId}`
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, `backups/${encodeURIComponent(backupId)}/verify`)
    if (!current()) return
    notify(`校验通过，共验证 ${result.verified_files?.length || 0} 个文件`)
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '备份校验失败', 'error')
  } finally {
    if (!current()) return
    actionLoading.value = ''
    await loadLogs({ silent: true })
  }
}

async function deleteBackup(backupId) {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.deleteBackup
  const current = () => owner.current() && sequence === requestSequences.deleteBackup
  const item = backups.value.find(backup => backup.backup_id === backupId)
  try {
    if (!await host.confirm(`确认删除“${backupDisplayName(item)}”？此操作不可撤销。`, message => typeof window !== 'undefined' && window.confirm(message))) return
    if (!current()) return
    actionLoading.value = `delete:${backupId}`
    await postPluginApi(owner.api, owner.pluginId, `backups/${encodeURIComponent(backupId)}/delete`)
    if (!current()) return
    if (selectedBackupId.value === backupId) selectedBackupId.value = ''
    if (backupDetail.value?.backup_id === backupId) backupDetailDialog.value = false
    notify('备份已删除')
    await loadOverview()
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '备份删除失败', 'error')
  } finally {
    if (!current()) return
    actionLoading.value = ''
    await loadLogs({ silent: true })
  }
}

async function exportBackup(backupId) {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.exportBackup
  const current = () => owner.current() && sequence === requestSequences.exportBackup
  actionLoading.value = `export:${backupId}`
  try {
    const item = backups.value.find(backup => backup.backup_id === backupId)
    const outcome = await downloadBackup(
      owner.api,
      owner.pluginId,
      encodeURIComponent(backupId),
      backupDownloadName(item || { backup_id: backupId }),
      current,
      owner.sdk,
    )
    if (!current()) return
    if (outcome === 'cancelled' || outcome === 'stale') return
    notify(outcome === 'shared' ? '备份包已交给所选保存或分享目标' : '备份包下载已开始')
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '备份包下载失败', 'error')
  } finally {
    if (!current()) return
    actionLoading.value = ''
  }
}

async function showGuide(backupId) {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.showGuide
  const current = () => owner.current() && sequence === requestSequences.showGuide
  actionLoading.value = `guide:${backupId}`
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, `backups/${encodeURIComponent(backupId)}/guide`)
    if (!current()) return
    guide.value = result
    selectedBackupId.value = backupId
    backupDetailDialog.value = false
    guideDialog.value = true
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '恢复教程读取失败', 'error')
  } finally {
    if (!current()) return
    actionLoading.value = ''
  }
}

async function prepareRestore(backupId) {
  if (!host.active || pageDisposed || restoreSubmitting.value) return
  selectedBackupId.value = backupId
  invalidateRestorePreview()
  const target = { owner: host.capture(), backupId, api: host.api, pluginId: host.pluginId, revision: previewRevision }
  actionLoading.value = `preview:${backupId}`
  try {
    const result = await getPluginApi(target.api, target.pluginId, `backups/${encodeURIComponent(backupId)}/preview`)
    if (!isCurrentPreview(target)) return
    if (result?.manifest?.backup_id !== backupId) throw new Error('备份预检标识不一致，请重新预检')
    preview.value = result
    previewTarget.value = target
    restoreForm.password = ''
    restoreForm.pluginIds = []
    Object.keys(restoreForm.selection).forEach(key => { restoreForm.selection[key] = false })
    backupDetailDialog.value = false
    restoreDialog.value = true
  } catch (error) {
    if (!isCurrentPreview(target) || isRequestCancellation(error)) return
    notify(error.message || '恢复预检失败', 'error')
  } finally {
    if (isCurrentPreview(target)) actionLoading.value = ''
  }
}

async function restoreLogical() {
  if (!host.active || pageDisposed || restoreSubmitting.value) return
  const target = previewTarget.value
  if (!isCurrentPreview(target) || preview.value?.manifest?.backup_id !== target.backupId) {
    notify('备份选择已变化，请重新预检后恢复', 'warning')
    return
  }
  if (!preview.value?.online_restore_allowed) {
    notify('源与目标 MoviePilot 主版本不一致，在线恢复已阻断', 'error')
    return
  }
  if (!restoreScopeCount.value) {
    notify('至少选择一项在线恢复内容', 'warning')
    return
  }
  if (restoreNeedsPlugins.value && !restoreForm.pluginIds.length) {
    notify('请选择要恢复的插件', 'warning')
    return
  }
  restoreSubmitting.value = true
  actionLoading.value = 'restore'
  try {
    const scope = preview.value?.manifest?.scope || {}
    const hasPluginSelection = restoreForm.pluginIds.length > 0
    const result = await postPluginApi(target.api, target.pluginId, 'restore/logical', {
      backup_id: target.backupId,
      password: restoreForm.password,
      plugin_ids: restoreForm.pluginIds,
      selection: {
        mp_settings: restoreForm.selection.mpSettings && Boolean(scope.mp_settings),
        plugin_settings: restoreForm.selection.pluginSettings && hasPluginSelection && Boolean(scope.plugin_settings),
        plugin_data: restoreForm.selection.pluginData && hasPluginSelection && Boolean(scope.plugin_data),
        plugin_files: restoreForm.selection.pluginData && hasPluginSelection && Boolean(scope.plugin_files),
      },
    })
    if (!isCurrentPreview(target)) return
    restoreDialog.value = false
    const reloaded = result.reloaded?.length
      ? `；已重载：${result.reloaded.join('、')}`
      : ''
    const reload = result.reload_required?.length
      ? `；重载失败，请检查：${result.reload_required.join('、')}`
      : ''
    const hostBackup = result.host_database_backup_name
      ? `；宿主恢复点：${result.host_database_backup_name}`
      : ''
    notify(
      `选择性恢复完成，应急备份 ${result.emergency_backup_id}${hostBackup}${reloaded}${reload}`,
      result.reload_required?.length ? 'warning' : 'success',
    )
    await loadOverview()
  } catch (error) {
    if (!isCurrentPreview(target) || isRequestCancellation(error)) return
    notify(error.message || '选择性恢复失败', 'error')
  } finally {
    if (target.owner.current()) restoreSubmitting.value = false
    if (target.owner.current() && !pageDisposed && target.api === host.api && target.pluginId === host.pluginId) {
      if (actionLoading.value === 'restore') actionLoading.value = ''
      await loadLogs({ silent: true })
    }
  }
}

watch(restoreDialog, open => { if (!open) restoreForm.password = '' }, { flush: 'sync' })
watch(() => props.navKey, key => { activeTab.value = tabs.some(item => item.key === key) ? key : 'overview' }, { immediate: true })
watch(() => props.refreshKey, refreshAll)

watch(() => [host.sdk, host.api, host.pluginId], () => {
  invalidateRestorePreview()
  selectedBackupId.value = ''
  overview.value = { backups: [], installed_plugin_ids: [], plugin_options: [] }
  logs.value = []
  hasLoadedOverview.value = hasLoadedLogs.value = false
  overviewError.value = logsError.value = ''
  pageNumbers.backups = pageNumbers.logs = 1
  backupDetailDialog.value = logDetailDialog.value = false
  backupDetail.value = logDetail.value = null
  guide.value = null
  createDialog.value = guideDialog.value = false
  feedback.show = false
  actionLoading.value = ''
  restoreSubmitting.value = loading.value = logsLoading.value = false
  if (host.active) void refreshAll()
}, { flush: 'sync' })

onMounted(() => {
  emit('layout', { maxWidth: '84rem' })
  observeLayout()
  if (typeof window !== 'undefined') window.addEventListener('resize', measureLayout)
  refreshAll()
})

onBeforeUnmount(() => {
  pageDisposed = true
  invalidateRestorePreview()
  observer?.disconnect()
  if (typeof window !== 'undefined') window.removeEventListener('resize', measureLayout)
})
onDeactivated(() => {
  invalidateRestorePreview()
  restoreSubmitting.value = false
  createDialog.value = guideDialog.value = false
  backupDetailDialog.value = logDetailDialog.value = false
  actionLoading.value = ''
})
</script>

<template>
  <div ref="pageRoot" class="bc-page bc-ui" :style="{ '--bc-row-height': `${rowHeight}px` }">
    <VToolbar density="comfortable" height="64" class="bc-toolbar">
      <VIcon icon="mdi-shield-sync-outline" class="bc-toolbar-brand ms-3 me-2" />
      <div class="bc-toolbar-title">备份中心</div>
      <VSpacer />
      <div class="bc-toolbar-actions">
        <VBtn icon="mdi-refresh" variant="text" size="40" title="刷新" aria-label="刷新" :loading="loading || logsLoading" @click="refreshAll" />
        <VBtn v-if="settingsShortcutVisible" icon="mdi-cog-outline" variant="text" size="40" title="打开配置" aria-label="打开配置" @click="emit('switch')" />
        <VBtn v-if="showClose" icon="mdi-close" variant="text" size="40" title="关闭" aria-label="关闭" @click="host.close(() => emit('close'))" />
      </div>
    </VToolbar>
    <VDivider />

    <div class="bc-progress-slot"><VProgressLinear v-show="loading || logsLoading || !!actionLoading" indeterminate height="2" aria-label="正在处理" /></div>
    <div class="bc-body">
      <nav class="bc-nav" aria-label="详情导航"><div class="bc-nav-heading">数据</div>
        <VList density="compact" nav class="bc-nav-list">
          <VListItem v-for="tab in tabs" :key="tab.key" :active="activeTab === tab.key" :title="tab.title" :prepend-icon="tab.icon"
            class="bc-nav-item" rounded="lg" @click="activeTab = tab.key" />
        </VList>
      </nav>
      <main class="bc-content" :class="{ 'bc-content--overview': activeTab === 'overview', 'bc-content--history': isHistory }">
        <header class="bc-heading"><div><small v-if="activeTab === 'overview'">运行概览</small><h2>{{ tabs.find(tab => tab.key === activeTab)?.title }}</h2></div>
          <VBtn v-if="activeTab === 'backups' || activeTab === 'overview'" size="small" variant="flat" color="primary" prepend-icon="mdi-plus" :disabled="!hasLoadedOverview" @click="openCreate">新建备份</VBtn>
          <VBtn v-if="activeTab === 'logs'" icon="mdi-refresh" size="small" variant="text" title="刷新运行日志" aria-label="刷新运行日志" :loading="logsLoading" @click="loadLogs" />
        </header>
        <VAlert v-if="activeTab !== 'logs' && overviewError" type="error" density="compact" variant="tonal" closable @click:close="overviewError = ''">
          {{ overviewError }} <VBtn variant="text" size="small" @click="loadOverview">重试</VBtn>
        </VAlert>
        <VAlert v-if="activeTab === 'logs' && logsError" type="error" density="compact" variant="tonal" closable @click:close="logsError = ''">
          {{ logsError }} <VBtn variant="text" size="small" @click="loadLogs">重试</VBtn>
        </VAlert>
        <div v-if="activeTab === 'logs' ? !hasLoadedLogs : !hasLoadedOverview" class="bc-empty">
          {{ (activeTab === 'logs' ? logsLoading : loading) ? '正在读取…' : '尚未加载，可点击刷新' }}
        </div>
        <template v-else>
          <section v-if="activeTab === 'overview'" class="bc-stat-grid" aria-label="备份统计">
            <div class="bc-stat"><div>本地备份<VIcon icon="mdi-archive-outline" size="18" /></div><strong>{{ overview.backup_count ?? backups.length }} 份</strong><small>累计 {{ totalSize }}</small></div>
            <div class="bc-stat"><div>新建格式<VIcon icon="mdi-shield-key-outline" size="18" /></div><strong>{{ overview.encryption_active ? '已加密' : '未加密' }}</strong><small>{{ overview.encryption_active ? 'AES-256-GCM' : '普通 ZIP' }}</small></div>
            <div class="bc-stat"><div>数据库恢复<VIcon icon="mdi-database-outline" size="18" /></div><strong>主程序托管</strong><small>在线恢复前创建恢复点</small></div>
          </section>
          <VSelect v-if="activeTab === 'restore'" v-model="selectedBackupId" :items="backupOptions" item-title="title" item-value="value" label="选择一份备份" density="compact" variant="outlined" hide-details />
          <template v-if="activeTab === 'overview' || activeTab === 'restore'">
            <h3 v-if="activeTab === 'overview'">恢复路径</h3>
            <section class="bc-route-grid">
              <article><h3><VIcon icon="mdi-cloud-sync-outline" size="18" />在线选择性恢复</h3><p>仅恢复所选配置和数据；写入前先创建宿主恢复点与应急备份。</p>
                <VBtn v-if="activeTab === 'restore'" variant="tonal" color="primary" prepend-icon="mdi-file-search-outline" :disabled="!selectedBackup" :loading="actionLoading === `preview:${selectedBackupId}`" @click="prepareRestore(selectedBackupId)">开始预检</VBtn></article>
              <article><h3><VIcon icon="mdi-database-check-outline" size="18" />宿主数据库恢复点</h3><p>本插件不替换数据库。整库回退须停机，使用 MoviePilot 主程序命令。</p>
                <div v-if="activeTab === 'restore'" class="bc-route-actions"><VBtn variant="outlined" :disabled="!selectedBackup" @click="showGuide(selectedBackupId)">查看说明</VBtn>
                  <VBtn variant="tonal" :disabled="!selectedBackup" @click="exportBackup(selectedBackupId)">下载备份包</VBtn></div></article>
            </section>
          </template>
          <template v-if="activeTab !== 'restore'">
            <div v-if="activeTab === 'overview'" class="bc-heading"><h3>最近备份</h3><VBtn size="small" variant="text" append-icon="mdi-arrow-right" @click="activeTab = 'backups'">全部记录</VBtn></div>
            <div ref="listViewport" :class="{ 'bc-list-viewport': isHistory, 'bc-log-list': activeTab === 'logs' }">
              <div v-if="!visibleItems.length" class="bc-empty">{{ activeTab === 'logs' ? '暂无运行日志' : '暂无备份记录' }}</div>
              <template v-if="activeTab === 'logs'">
                <article v-for="item in visibleItems" :key="item.log_id" class="bc-list-row bc-log-row" role="button" tabindex="0" :aria-label="`日志明细：${operationLabel(item.operation)}`"
                  @click="openDetail(item)" @keydown.enter.self.prevent="openDetail(item)" @keydown.space.self.prevent="openDetail(item)">
                  <strong>{{ operationLabel(item.operation) }}</strong><time>{{ formatDate(item.finished_at) }}</time><span>{{ formatDuration(item.duration_ms) }}</span>
                  <VChip size="small" variant="tonal" :color="item.status === 'success' ? 'success' : 'error'">{{ item.status === 'success' ? '成功' : '失败' }}</VChip>
                </article>
              </template>
              <template v-else>
                <article v-for="item in visibleItems" :key="item.backup_id" class="bc-list-row bc-backup-row" tabindex="0" role="group" :aria-label="`备份明细：${backupDisplayName(item)}`"
                  @click="openDetail(item)" @keydown.enter.self.prevent="openDetail(item)" @keydown.space.self.prevent="openDetail(item)">
                  <strong :title="backupDisplayName(item)">{{ backupDisplayName(item) }}</strong><time>{{ formatDate(item.created_at) }}</time><span>{{ formatSize(item.package_size) }}</span>
                  <VChip size="small" variant="tonal">{{ backupKindLabel(item.backup_kind) }}</VChip>
                  <div class="bc-row-actions">
                    <VBtn icon="mdi-check-decagram-outline" size="x-small" variant="text" title="校验备份" aria-label="校验备份" :loading="actionLoading === `verify:${item.backup_id}`" @click.stop="verifyBackup(item.backup_id)" />
                    <VBtn icon="mdi-download-outline" size="x-small" variant="text" title="下载备份包" aria-label="下载备份包" :loading="actionLoading === `export:${item.backup_id}`" @click.stop="exportBackup(item.backup_id)" />
                    <VBtn icon="mdi-database-arrow-left-outline" size="x-small" variant="text" title="恢复预检" aria-label="恢复预检" :loading="actionLoading === `preview:${item.backup_id}`" @click.stop="prepareRestore(item.backup_id)" />
                    <VBtn icon="mdi-delete-outline" size="x-small" variant="text" color="error" title="删除备份" aria-label="删除备份" :loading="actionLoading === `delete:${item.backup_id}`" @click.stop="deleteBackup(item.backup_id)" />
                  </div>
                </article>
              </template>
            </div>
            <footer v-if="isHistory" class="bc-pager"><small>共 {{ historyItems.length }} 条</small><VSpacer />
              <VBtn icon="mdi-chevron-left" size="small" variant="text" title="上一页" aria-label="上一页" :disabled="pageNumber <= 1" @click="changePage(pageNumber - 1)" />
              <span aria-live="polite">{{ pageNumber }} / {{ pageCount }}</span>
              <VBtn icon="mdi-chevron-right" size="small" variant="text" title="下一页" aria-label="下一页" :disabled="pageNumber >= pageCount" @click="changePage(pageNumber + 1)" />
            </footer>
          </template>
        </template>
      </main>
    </div>

    <VDialog v-model="backupDetailDialog" max-width="720">
      <VCard v-if="backupDetail" class="bc-dialog-card">
        <VCardItem title="备份明细"><template #append><VBtn icon="mdi-close" size="small" variant="text" title="关闭" aria-label="关闭" @click="backupDetailDialog = false" /></template></VCardItem>
        <VDivider /><VCardText class="bc-dialog-scroll"><dl class="bc-facts">
          <dt>显示名称</dt><dd>{{ backupDisplayName(backupDetail) }}</dd><dt>备份 ID</dt><dd>{{ backupDetail.backup_id }}</dd>
          <dt>备份类型</dt><dd>{{ backupKindLabel(backupDetail.backup_kind) }}</dd><dt>创建时间</dt><dd>{{ formatDate(backupDetail.created_at) }}</dd>
          <dt>备份体积</dt><dd>{{ formatSize(backupDetail.package_size) }}</dd><dt>加密状态</dt><dd>{{ backupDetail.encrypted ? '已加密 · AES-256-GCM' : '未加密' }}</dd>
          <dt>备份范围</dt><dd><VChip v-for="label in scopeLabels(backupDetail.scope)" :key="label" size="small" variant="tonal">{{ label }}</VChip></dd>
          <dt>已包含插件</dt><dd>{{ (backupDetail.selected_plugin_ids || []).map(id => pluginTitleById.get(id) || id).join('、') || '无' }}</dd>
        </dl></VCardText><VDivider />
        <VCardActions class="bc-detail-actions"><VSpacer /><VBtn variant="text" @click="verifyBackup(backupDetail.backup_id)">校验</VBtn><VBtn variant="text" @click="showGuide(backupDetail.backup_id)">教程</VBtn>
          <VBtn variant="text" color="error" @click="deleteBackup(backupDetail.backup_id)">删除备份</VBtn><VBtn variant="tonal" @click="exportBackup(backupDetail.backup_id)">下载</VBtn>
          <VBtn variant="tonal" color="primary" @click="prepareRestore(backupDetail.backup_id)">恢复预检</VBtn></VCardActions>
      </VCard>
    </VDialog>
    <VDialog v-model="logDetailDialog" max-width="640">
      <VCard v-if="logDetail" class="bc-dialog-card"><VCardItem title="日志明细"><template #append><VBtn icon="mdi-close" size="small" variant="text" title="关闭" aria-label="关闭" @click="logDetailDialog = false" /></template></VCardItem>
        <VDivider /><VCardText class="bc-dialog-scroll"><dl class="bc-facts">
          <dt>操作</dt><dd>{{ operationLabel(logDetail.operation) }}</dd><dt>状态</dt><dd>{{ logDetail.status === 'success' ? '成功' : '失败' }}</dd>
          <dt>耗时</dt><dd>{{ formatDuration(logDetail.duration_ms) }}</dd><dt>完成时间</dt><dd>{{ formatDate(logDetail.finished_at) }}</dd>
          <dt>关联备份 ID</dt><dd>{{ logDetail.backup_id || '—' }}</dd><dt>完整消息</dt><dd>{{ logDetail.message || '—' }}</dd>
        </dl></VCardText><VDivider /><VCardActions><VSpacer /><VBtn variant="text" @click="logDetailDialog = false">关闭</VBtn></VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="createDialog" max-width="760" :persistent="actionLoading === 'create'">
      <VCard class="bc-dialog-card">
        <VCardItem>
          <template #prepend><VIcon icon="mdi-archive-lock-outline" color="primary" size="26" /></template>
          <VCardTitle>新建备份</VCardTitle>
          <VCardSubtitle>{{ overview.encryption_active ? '将使用配置页保存的口令加密。' : '当前未设置口令，将生成普通 ZIP。' }}</VCardSubtitle>
          <template #append><VBtn icon="mdi-close" variant="text" size="small" title="关闭" aria-label="关闭" :disabled="actionLoading === 'create'" @click="createDialog = false" /></template>
        </VCardItem>
        <VDivider />
        <VCardText class="bc-dialog-scroll">
          <div class="bc-section-label">备份对象<VMenu><template #activator="{ props: help }"><VBtn v-bind="help" icon="mdi-help-circle-outline" size="small" variant="text" title="备份对象说明" aria-label="备份对象说明" /></template>
            <VCard class="pa-3" max-width="320">每份手动备份只打包一个插件，或选择 MoviePilot 的指定内容。默认全部不选；数据库由主程序管理。</VCard></VMenu></div>
          <VBtnToggle v-model="createForm.target" mandatory density="compact" color="primary" variant="outlined" divided class="mb-4">
            <VBtn value="moviepilot" variant="text" prepend-icon="mdi-movie-open-cog-outline">MoviePilot</VBtn>
            <VBtn value="plugin" variant="text" prepend-icon="mdi-puzzle-outline">插件</VBtn>
          </VBtnToggle>
          <template v-if="createForm.target === 'plugin'">
          <VSelect
            v-model="createForm.pluginId"
            :items="createPluginOptions"
            item-title="title"
            item-value="value"
            label="选择一个插件"
            density="compact"
            variant="outlined"
            hide-details
            class="mb-5"
          />
          </template>
          <div class="bc-section-label">备份内容 · 已选 {{ createScopeCount }} 项</div>
          <div v-if="createForm.target === 'plugin'" class="bc-scope-groups">
            <section class="bc-scope-group">
              <div class="bc-scope-group-title">配置</div>
              <VCheckbox v-model="createForm.pluginSelection.configuration" label="插件设置" density="compact" hide-details />
            </section>
            <section class="bc-scope-group">
              <div class="bc-scope-group-title">数据</div>
              <VCheckbox v-model="createForm.pluginSelection.data" label="插件数据" density="compact" hide-details />
            </section>
          </div>
          <div v-else class="bc-scope-groups">
            <section class="bc-scope-group">
              <div class="bc-scope-group-title">配置</div>
              <VCheckbox v-model="createForm.moviepilotSelection.mp_settings" label="MoviePilot 设置" density="compact" hide-details />
              <VCheckbox v-model="createForm.moviepilotSelection.app_env" label="环境变量（app.env）" density="compact" hide-details />
              <VCheckbox v-model="createForm.moviepilotSelection.plugin_settings" label="插件设置" density="compact" hide-details />
              <VCheckbox v-model="createForm.moviepilotSelection.cookies" label="登录 Cookie" density="compact" hide-details />
            </section>
            <section class="bc-scope-group">
              <div class="bc-scope-group-title">数据</div>
              <VCheckbox v-model="createForm.moviepilotSelection.plugin_data" label="插件保存的数据（PluginData）" density="compact" hide-details />
              <VCheckbox v-model="createForm.moviepilotSelection.plugin_files" label="插件文件和缓存" density="compact" hide-details />
            </section>
          </div>
          <VAlert v-if="!overview.encryption_active" type="warning" variant="tonal" density="compact" class="mt-4">
            这份备份不会加密，请妥善保管下载文件。
          </VAlert>
        </VCardText>
        <VDivider />
        <VCardActions>
          <VSpacer />
          <VBtn variant="text" :disabled="actionLoading === 'create'" @click="createDialog = false">取消</VBtn>
          <span :title="!createReady ? '请选择备份对象和至少一项内容' : undefined"><VBtn color="primary" variant="flat" prepend-icon="mdi-archive-plus-outline" :disabled="!createReady" :loading="actionLoading === 'create'" @click="createBackup">创建备份</VBtn></span>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="restoreDialog" max-width="820" :persistent="restoreSubmitting" @after-enter="observeLayout">
      <VCard class="bc-dialog-card">
        <VCardItem>
          <template #prepend><VIcon icon="mdi-database-arrow-left-outline" color="warning" size="26" /></template>
          <VCardTitle>选择性恢复预检</VCardTitle>
          <VCardSubtitle class="bc-dialog-subtitle">{{ selectedBackupLabel }} · {{ selectedBackupId }}</VCardSubtitle>
          <template #append><VBtn icon="mdi-close" variant="text" size="small" title="关闭" aria-label="关闭" :disabled="restoreSubmitting" @click="restoreDialog = false" /></template>
        </VCardItem>
        <VDivider />
        <VCardText class="bc-dialog-scroll">
          <VAlert :type="preview?.online_restore_allowed ? 'success' : 'error'" variant="tonal" density="compact" class="mb-4">
            {{ preview?.online_restore_allowed ? 'MoviePilot 主版本兼容，可执行在线选择性恢复。' : 'MoviePilot 主版本不兼容，在线恢复已阻断。' }}
          </VAlert>
          <div class="bc-preview-grid">
            <div><span>来源版本</span><strong>{{ preview?.manifest?.source_mp_version || '未知' }}</strong></div>
            <div><span>数据库模式</span><strong>{{ preview?.database_restore_mode === 'host_managed' ? '主程序托管' : '历史离线包' }}</strong></div>
            <div><span>外层校验</span><strong>{{ preview?.verified_files?.length || 0 }} 个文件</strong></div>
            <div><span>插件范围</span><strong>{{ preview?.manifest?.selected_plugin_ids?.length || 0 }} 个</strong></div>
          </div>
          <div class="bc-section-label mt-5">在线恢复哪些内容 · 已选 {{ restoreScopeCount }} 项<VMenu><template #activator="{ props: help }"><VBtn v-bind="help" icon="mdi-help-circle-outline" size="small" variant="text" title="恢复范围说明" aria-label="恢复范围说明" /></template>
            <VCard class="pa-3" max-width="340">只能恢复这份备份里实际保存过的内容；可以只选一项，也可以按需多选。系统配置不包含 app.env 和插件安装清单；插件数据包含 PluginData、插件文件和缓存。</VCard></VMenu></div>
          <div class="bc-scope-groups">
            <section class="bc-scope-group">
              <div class="bc-scope-group-title">MoviePilot</div>
              <VCheckbox v-model="restoreForm.selection.mpSettings" label="恢复 MoviePilot 配置" :disabled="!restoreAvailable.mpSettings" density="compact" hide-details />
            </section>
            <section class="bc-scope-group">
              <div class="bc-scope-group-title">插件</div>
              <VCheckbox v-model="restoreForm.selection.pluginSettings" label="恢复插件配置" :disabled="!restoreAvailable.pluginSettings" density="compact" hide-details />
              <VCheckbox v-model="restoreForm.selection.pluginData" label="恢复插件数据" :disabled="!restoreAvailable.pluginData" density="compact" hide-details />
            </section>
          </div>
          <p v-if="preview?.excluded_plugin_ids?.length" class="bc-muted">旧备份中的备份中心及其分身已排除，其他插件仍可选择恢复。</p>
          <VSelect
            ref="restoreSelect"
            v-model="restoreForm.pluginIds"
            :items="restorePluginOptions"
            item-title="title"
            item-value="value"
            label="选择要恢复的插件"
            multiple
            clearable
            density="compact"
            variant="outlined"
            hide-details
            class="bc-multi-select mt-4"
          >
            <template #selection="{ item, index }"><span v-if="index < selectionLimit" class="bc-selection">
              <span class="bc-selection-name" :title="item.title">{{ item.title }}</span>
              <span v-if="index === selectionLimit - 1 && hiddenCount" class="bc-selection-count">+{{ hiddenCount }}</span>
            </span></template>
          </VSelect>
          <VTextField
            v-if="preview?.encrypted"
            v-model="restoreForm.password"
            label="备份口令"
            type="password"
            density="compact"
            variant="outlined"
            hide-details
            autocomplete="current-password"
            class="mt-4"
            placeholder="留空时尝试使用配置页当前保存的口令"
          />
          <VAlert type="warning" variant="tonal" density="compact" class="mt-4">
            恢复时会先创建宿主数据库恢复点，再停用目标插件并自动重载；数据库文件与 app.env 不会在线替换。
          </VAlert>
        </VCardText>
        <VDivider />
        <VCardActions class="bc-restore-actions">
          <VSpacer />
          <VBtn variant="text" :disabled="restoreSubmitting" @click="restoreDialog = false">取消</VBtn>
          <span :title="restoreDisabledReason || undefined"><VBtn class="bc-restore-submit" color="warning" variant="flat" prepend-icon="mdi-shield-alert-outline" :disabled="!restoreReady" :loading="restoreSubmitting" @click="restoreLogical">确认恢复</VBtn></span>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="guideDialog" max-width="900">
      <VCard class="bc-guide-dialog bc-dialog-card">
        <VCardItem>
          <template #prepend><VIcon icon="mdi-book-open-page-variant-outline" color="primary" size="26" /></template>
          <VCardTitle>备份恢复说明</VCardTitle>
          <VCardSubtitle class="bc-dialog-subtitle">{{ selectedBackupLabel }} · {{ selectedBackupId }}</VCardSubtitle>
          <template #append><VBtn icon="mdi-close" variant="text" size="small" title="关闭" aria-label="关闭" @click="guideDialog = false" /></template>
        </VCardItem>
        <VDivider />
        <div class="bc-guide-layout bc-dialog-scroll">
          <section>
            <div class="bc-section-label">恢复教程</div>
            <pre class="bc-guide-text">{{ guide?.guide || '' }}</pre>
          </section>
          <section>
            <div class="bc-section-label">恢复核对清单</div>
            <pre class="bc-guide-text">{{ guide?.checklist || '' }}</pre>
          </section>
        </div>
        <VDivider />
        <VCardActions>
          <VSpacer />
          <VBtn color="primary" variant="flat" prepend-icon="mdi-download-outline" @click="exportBackup(selectedBackupId)">下载备份包</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VSnackbar v-model="feedback.show" :color="feedback.color" timeout="6000">
      {{ feedback.message }}
    </VSnackbar>
  </div>
</template>

<style scoped>
.bc-page { container: bc-ui / inline-size; width: 100%; max-width: 100%; padding: 0; height: min(860px, calc(100dvh - 48px)); display: flex; flex-direction: column; overflow: hidden; background: transparent; }
.bc-page, .bc-dialog-card { --bc-line: rgba(var(--v-theme-on-surface), .07); --bc-tint: rgba(var(--v-theme-on-surface), .02); font-variant-numeric: tabular-nums; }
.bc-page .bc-toolbar.bc-toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; background: transparent; }
.bc-toolbar :deep(.v-toolbar__content) { align-items: center; flex-wrap: nowrap; gap: 8px; padding-block: 0; padding-right: 8px; }
.bc-toolbar-title { min-width: 0; font-size: 18px; font-weight: 600; line-height: 24px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bc-toolbar-actions { display: flex; flex: 0 0 auto; flex-wrap: nowrap; align-items: center; min-height: 40px; gap: 4px; }
.bc-toolbar-actions > :deep(.v-btn) { flex: 0 0 40px; width: 40px; min-width: 40px; height: 40px; }
.bc-progress-slot { height: 2px; flex: 0 0 2px; }
.bc-body { display: flex; flex: 1 1 auto; min-height: 0; }
.bc-nav { width: 160px; flex: 0 0 160px; min-height: 0; overflow-y: auto; border-right: 1px solid var(--bc-line); background: var(--bc-tint); }
.bc-nav-heading { margin: 12px 16px 4px; font-size: 11px; opacity: .62; }
.bc-page .bc-nav-list.bc-nav-list { padding: 6px; background: transparent; overflow: visible; }
.bc-page .bc-nav-item.bc-nav-item { min-height: 40px; height: 40px; margin: 0; }
.bc-content { flex: 1 1 auto; min-width: 0; min-height: 0; padding: 16px 20px; overflow-y: auto; }
.bc-content--overview, .bc-content--history { overflow-y: hidden; }
.bc-content--history { display: flex; flex-direction: column; }
.bc-heading, .bc-pager { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex: 0 0 auto; }
.bc-heading { margin-bottom: 12px; }
.bc-content h2 { font-size: 22px; line-height: 1.4; }
.bc-content h3 { font-size: 15px; font-weight: 600; }
.bc-list-viewport { flex: 1 1 auto; min-height: 0; overflow-y: hidden; }
.bc-nav, .bc-content, .bc-list-viewport, .bc-dialog-scroll { scrollbar-width: none; }
.bc-nav::-webkit-scrollbar, .bc-content::-webkit-scrollbar, .bc-list-viewport::-webkit-scrollbar, .bc-dialog-scroll::-webkit-scrollbar { display: none; }
.bc-stat-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.bc-stat-grid { margin: 12px 0 18px; }
.bc-stat, .bc-route-grid article { min-width: 0; padding: 14px; background: var(--bc-tint); border: 1px solid var(--bc-line); border-radius: 10px; }
.bc-stat { display: flex; flex-direction: column; gap: 6px; }
.bc-stat > div { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 13px; }
.bc-stat strong { font-size: 25px; line-height: 1.35; overflow-wrap: anywhere; }
.bc-page small, .bc-route-grid p { color: rgba(var(--v-theme-on-surface), .65); font-size: 12px; line-height: 1.5; }
.bc-muted { color: rgba(var(--v-theme-on-surface), .62); font-size: 12px; line-height: 1.55; overflow-wrap: anywhere; }
.bc-route-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 8px 0 18px; }
.bc-route-grid h3, .bc-route-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.bc-route-grid p { margin: 6px 0; }
.bc-empty { min-height: 128px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; color: rgba(var(--v-theme-on-surface), .5); }
.bc-list-row { min-width: 0; box-sizing: border-box; height: var(--bc-row-height); display: grid; align-items: center; gap: 8px; padding: 0 5px; border-bottom: 1px solid var(--bc-line); font-size: 12px; cursor: pointer; }
.bc-list-row:hover { background: rgba(var(--v-theme-on-surface), .035); }
.bc-list-row:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: -2px; }
.bc-list-row strong { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.bc-list-row time { white-space: nowrap; }
.bc-list-row :deep(.v-chip) { justify-self: end; }
.bc-backup-row { grid-template-columns: minmax(0, 1fr) 132px 62px 112px 116px; }
.bc-log-row { grid-template-columns: minmax(0, 1fr) 132px 76px 66px; }
.bc-row-actions { display: flex; align-items: center; justify-content: flex-end; gap: 2px; }
.bc-pager { border-top: 1px solid var(--bc-line); padding-top: 6px; font-size: 13px; }
.bc-dialog-card.bc-dialog-card { display: flex; flex-direction: column; overflow: hidden; max-height: min(720px, calc(100dvh - 32px)); }
.bc-dialog-card .bc-dialog-scroll { flex: 1 1 auto; min-height: 0; overflow-y: auto; }
.bc-dialog-card > :deep(.v-card-item), .bc-dialog-card > :deep(.v-card-actions) { flex: 0 0 auto; }
.bc-dialog-card .bc-detail-actions { flex-wrap: wrap; gap: 4px; }
.bc-facts { display: grid; grid-template-columns: 112px minmax(0, 1fr); gap: 10px 12px; }
.bc-facts dt { color: rgba(var(--v-theme-on-surface), .65); }
.bc-facts dd { margin: 0; overflow-wrap: anywhere; white-space: pre-wrap; }
.bc-facts dd :deep(.v-chip) { margin: 0 4px 4px 0; }
.bc-dialog-card .bc-multi-select :deep(.v-field__input) { height: 40px; min-height: 40px; max-height: 40px; flex-wrap: nowrap; overflow: hidden; padding-block: 0; }
.bc-dialog-card .bc-multi-select :deep(.v-select__selection) { flex: 0 1 auto; min-width: 0; max-width: 100%; white-space: nowrap; margin-block: 0; }
.bc-dialog-card .bc-multi-select :deep(.v-select__selection:empty) { display: none; }
.bc-selection { display: inline-flex; align-items: center; gap: 4px; min-width: 0; max-width: 100%; }
.bc-selection-name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bc-selection-count { flex: none; }
.bc-dialog-subtitle { max-width: min(620px, 62vw); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bc-restore-actions { min-height: 76px; align-items: center; padding-block: 10px; }
.bc-restore-actions > :deep(.v-btn) { align-self: center; margin-block: 0; }
.bc-restore-submit.v-btn--disabled.v-btn--variant-flat { opacity: 1; color: rgba(var(--v-theme-warning), .72); background: rgba(var(--v-theme-warning), .12); border: 1px solid rgba(var(--v-theme-warning), .38); }
.bc-restore-submit.v-btn--disabled :deep(.v-btn__overlay) { opacity: 0; }
.bc-section-label { margin-bottom: 8px; color: rgba(var(--v-theme-on-surface), .78); font-size: 13px; font-weight: 650; }
.bc-scope-groups { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.bc-scope-group { min-width: 0; padding: 10px 12px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; }
.bc-scope-group-title { margin-bottom: 4px; font-size: 13px; font-weight: 600; }
.bc-preview-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.bc-preview-grid > div { min-width: 0; padding: 10px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; }
.bc-preview-grid span, .bc-preview-grid strong { display: block; overflow-wrap: anywhere; }
.bc-preview-grid span { color: rgba(var(--v-theme-on-surface), .56); font-size: 11px; }
.bc-preview-grid strong { margin-top: 3px; font-size: 13px; }
.bc-guide-dialog { height: min(720px, calc(100dvh - 24px)); display: flex; flex-direction: column; border-radius: 8px; }
.bc-guide-layout { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); align-content: start; gap: 16px; padding: 16px; }
.bc-guide-text { margin: 0; padding: 12px; border: 1px solid var(--bc-line); border-radius: 8px; background: var(--bc-tint); font: 12px/1.6 ui-monospace, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
@media (max-width: 760px) {
  .bc-page { height: min(860px, calc(100dvh - 16px)); }
  .bc-toolbar-brand, .bc-nav-heading { display: none; }
  .bc-toolbar-title { margin-left: 12px; font-size: 16px; }
  .bc-body { flex-direction: column; }
  .bc-nav { width: 100%; flex: none; overflow-x: auto; overflow-y: hidden; border-right: 0; border-bottom: 1px solid var(--bc-line); }
  .bc-page .bc-nav-list.bc-nav-list { display: flex; flex-wrap: nowrap; min-width: max-content; }
  .bc-content { padding: 12px; }
  .bc-content--overview, .bc-list-viewport { overflow-y: auto; }
  .bc-stat-grid, .bc-route-grid, .bc-scope-groups { grid-template-columns: 1fr; }
  .bc-preview-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .bc-list-row { grid-template-columns: minmax(0, 1fr) auto; height: auto; gap: 6px; padding: 10px; margin-bottom: 6px; border: 1px solid var(--bc-line); border-radius: 8px; }
  .bc-list-row strong { grid-column: 1 / -1; }
  .bc-list-row :deep(.v-chip) { justify-self: start; }
  .bc-row-actions { justify-self: end; }
  .bc-pager small { display: none; }
}
@container bc-ui (max-width: 760px) {
  .bc-toolbar-brand, .bc-nav-heading { display: none; }
  .bc-toolbar-title { margin-left: 12px; font-size: 16px; }
  .bc-body { flex-direction: column; }
  .bc-nav { width: 100%; flex: none; overflow-x: auto; overflow-y: hidden; border-right: 0; border-bottom: 1px solid var(--bc-line); }
  .bc-page .bc-nav-list.bc-nav-list { display: flex; flex-wrap: nowrap; min-width: max-content; }
  .bc-content { padding: 12px; }
  .bc-content--overview, .bc-list-viewport { overflow-y: auto; }
  .bc-stat-grid, .bc-route-grid { grid-template-columns: 1fr; }
  .bc-list-row { grid-template-columns: minmax(0, 1fr) auto; height: auto; gap: 6px; padding: 10px; margin-bottom: 6px; border: 1px solid var(--bc-line); border-radius: 8px; }
  .bc-list-row strong { grid-column: 1 / -1; }
  .bc-list-row :deep(.v-chip) { justify-self: start; }
  .bc-row-actions { justify-self: end; }
  .bc-pager small { display: none; }
}
@media (max-height: 800px) { .bc-content--overview { overflow-y: auto; } }
</style>
