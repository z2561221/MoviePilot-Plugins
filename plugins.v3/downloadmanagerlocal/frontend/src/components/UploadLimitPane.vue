<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount, toRefs, useId } from 'vue'
import { isApiRequestCancellation, postPluginJsonApi } from './api'
import { useConfigPane } from './useConfigPane'
import MultiSelectSelection from './MultiSelectSelection.vue'
const props = defineProps({
  form: { type: Object, required: true },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
  savedConfig: { type: Object, default: () => ({}) },
  configHydrationReady: { type: Boolean, default: true },
  downloaderItems: { type: Array, default: () => [] },
  overview: { type: Object, default: null },
  activeMain: { type: String, default: '' },
  activeSub: { type: String, default: '' },
  draftRevision: { type: Number, default: 0 },
  refreshOverview: { type: Function, required: true },
})
const emit = defineEmits(['overview'])
const { form, canManage, downloaderItems, overview, activeMain, activeSub } = toRefs(props)
const { getApi, postJsonApi, configRequestScope } = useConfigPane(props)
const controlId = useId()
const refreshOverview = () => props.refreshOverview()
const uploadSiteItems = ref([])
const uploadSiteScanErrors = ref([])
const uploadScanningSites = ref(false)
const uploadActionRunning = ref('')
const uploadMessage = ref('')
const uploadMessageStatus = ref('info')
const uploadRestoreDialog = ref(false)
const uploadClearDialog = ref(false)
const uploadSiteRulesDirty = ref(false)
const uploadSiteRulesError = ref('')
let uploadSiteRulesTimer = null
let pendingUploadSiteRules = null
const UPLOAD_STATUS_REFRESH_INTERVAL_MS = 30_000
let uploadStatusRefreshTimer = null
let uploadStatusRefreshPending = false
let uploadSiteRulesSaveTail = Promise.resolve()
let uploadSiteRulesRevision = 0
let uploadSiteScanTail = Promise.resolve()
const uploadDownloaderItems = computed(() => downloaderItems.value.filter(item => ['qbittorrent', 'transmission'].includes(item.type)))
const uploadSelectedDownloaders = computed(() => {
  const selected = new Set(form.value.upload_limit_downloaders || [])
  return uploadDownloaderItems.value.filter(item => selected.has(item.value))
})
const uploadMissingLimits = computed(() => uploadSelectedDownloaders.value.filter(
  item => !uploadDownloaderLimit(item.value),
))
const uploadConfigDraftDirty = computed(() => {
  const keys = new Set([...Object.keys(form.value || {}), ...Object.keys(props.savedConfig || {})]
    .filter(key => key.startsWith('upload_limit_') && key !== 'upload_limit_site_rules'))
  return [...keys].some(key => JSON.stringify(form.value?.[key]) !== JSON.stringify(props.savedConfig?.[key]))
})
const uploadLimit = computed(() => overview.value?.upload_limit || {})
const uploadLimitDownloaderRows = computed(() => uploadLimit.value.downloaders || [])
const uploadLimitSiteRows = computed(() => uploadLimit.value.sites || [])
const uploadSiteRuleRows = computed(() => Object.entries(form.value.upload_limit_site_rules || {})
  .map(([name, rule]) => ({ name, limit_kib: Number(rule?.limit_kib || 0) || null }))
  .sort((left, right) => left.name.localeCompare(right.name, 'zh-CN')))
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
function uploadDownloaderLimit(downloaderId) {
  const value = Number(form.value.upload_limit_downloader_limits_kib?.[downloaderId] || 0)
  return value > 0 ? value : null
}

function setUploadDownloaderLimit(downloaderId, value) {
  if (!canManage.value) return
  const mapping = { ...(form.value.upload_limit_downloader_limits_kib || {}) }
  const normalized = Number(value)
  if (Number.isFinite(normalized) && normalized > 0) mapping[downloaderId] = Math.floor(normalized)
  else delete mapping[downloaderId]
  form.value.upload_limit_downloader_limits_kib = mapping
}

function formatUploadRate(value) {
  const speed = Number(value || 0)
  if (speed >= 1024 * 1024) return `${(speed / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(speed / 1024).toFixed(1)} KiB/s`
}

function cloneUploadSiteRules(rules = form.value.upload_limit_site_rules) {
  return Object.fromEntries(Object.entries(rules || {}).map(([name, rule]) => [name, { ...rule }]))
}

function queueUploadSiteRulesSave(rules) {
  const snapshot = cloneUploadSiteRules(rules)
  const revision = ++uploadSiteRulesRevision
  const draftRevision = props.draftRevision
  const pluginId = props.pluginId
  const api = props.api
  const ownsContext = configRequestScope()
  const ownsDraft = () => ownsContext() && draftRevision === props.draftRevision && pluginId === props.pluginId && api === props.api && canManage.value
  uploadSiteRulesSaveTail = uploadSiteRulesSaveTail.catch(() => undefined).then(async () => {
    if (!ownsDraft()) return null
    const response = await postPluginJsonApi(api, pluginId, 'upload_limit_site_rules_update', { rules: snapshot })
    if (!ownsDraft()) return null
    if (response?.code !== 0) throw new Error(response?.msg || '站点策略保存失败')
    if (revision === uploadSiteRulesRevision) {
      uploadSiteRulesError.value = ''
      form.value.upload_limit_site_rules = cloneUploadSiteRules(response?.rules || snapshot)
      uploadMessageStatus.value = 'success'
      uploadMessage.value = response?.msg || '站点策略已立即生效'
    }
    return response
  }).catch(error => {
    if (isApiRequestCancellation(error)) throw error
    if (!ownsDraft()) return null
    if (revision === uploadSiteRulesRevision) {
      uploadSiteRulesError.value = error?.message || '站点策略保存失败'
      uploadMessageStatus.value = 'error'
      uploadMessage.value = error?.message || '站点策略保存失败'
      pendingUploadSiteRules ??= snapshot
      uploadSiteRulesDirty.value = true
    }
    throw error
  })
  void uploadSiteRulesSaveTail.catch(() => undefined)
  return uploadSiteRulesSaveTail
}

async function flushUploadSiteRulesSave() {
  const owns = configRequestScope()
  clearTimeout(uploadSiteRulesTimer)
  uploadSiteRulesTimer = null
  do {
    if (!owns()) return
    if (pendingUploadSiteRules) {
      if (!canManage.value) throw new Error('站点策略未保存：当前登录身份没有管理权限')
      const rules = pendingUploadSiteRules
      pendingUploadSiteRules = null
      queueUploadSiteRulesSave(rules)
    }
    const tail = uploadSiteRulesSaveTail
    await tail
    if (!owns()) return
    if (tail !== uploadSiteRulesSaveTail) continue
    if (!pendingUploadSiteRules) break
  } while (true)
  uploadSiteRulesDirty.value = false
  uploadSiteRulesError.value = ''
}

function scheduleUploadSiteRulesSave(rules) {
  if (!canManage.value || busy.value) return
  clearTimeout(uploadSiteRulesTimer)
  pendingUploadSiteRules = cloneUploadSiteRules(rules)
  uploadSiteRulesRevision++
  uploadSiteRulesDirty.value = true
  uploadSiteRulesError.value = ''
  uploadSiteRulesTimer = setTimeout(() => { void flushUploadSiteRulesSave().catch(() => undefined) }, 450)
}

function flushFromInput() {
  void flushUploadSiteRulesSave().catch(() => undefined)
}

function setUploadSiteRule(siteName, value) {
  if (!canManage.value || busy.value) return
  const rules = Object.fromEntries(Object.entries(form.value.upload_limit_site_rules || {}).map(([name, rule]) => [name, { ...rule }]))
  const current = rules[siteName] || { limit_kib: 0 }
  const limit = Number(value)
  current.limit_kib = Number.isFinite(limit) && limit > 0 ? Math.floor(limit) : 0
  rules[siteName] = current
  form.value.upload_limit_site_rules = rules
  scheduleUploadSiteRulesSave(rules)
}

function removeUploadSiteRule(siteName) {
  if (!canManage.value || busy.value) return
  const rules = Object.fromEntries(Object.entries(form.value.upload_limit_site_rules || {}).map(([name, rule]) => [name, { ...rule }]))
  delete rules[siteName]
  form.value.upload_limit_site_rules = rules
  scheduleUploadSiteRulesSave(rules)
}

async function clearUploadSiteRules() {
  if (!canManage.value || busy.value || !uploadClearDialog.value) return
  const owns = configRequestScope()
  uploadActionRunning.value = 'site-rules'
  uploadMessage.value = ''
  const previousRules = Object.fromEntries(Object.entries(form.value.upload_limit_site_rules || {}).map(([name, rule]) => [name, { ...rule }]))
  let clearingRules = false
  try {
    await flushUploadSiteRulesSave()
    if (!owns() || !canManage.value) return
    form.value.upload_limit_site_rules = {}
    clearingRules = true
    const response = await queueUploadSiteRulesSave({})
    if (!owns() || !response) return
    form.value.upload_limit_site_rules = {}
    uploadSiteItems.value = []
    uploadSiteScanErrors.value = []
    uploadClearDialog.value = false
    uploadMessageStatus.value = 'success'
    uploadMessage.value = '站点策略已清空并立即生效；所有任务仅受下载器全局上限约束'
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    form.value.upload_limit_site_rules = previousRules
    if (clearingRules) {
      pendingUploadSiteRules = null
      uploadSiteRulesDirty.value = false
      uploadSiteRulesSaveTail = Promise.resolve()
    }
    uploadMessageStatus.value = 'error'
    uploadMessage.value = error?.message || '站点策略清空失败'
  } finally {
    if (owns()) uploadActionRunning.value = ''
  }
}

function applyUploadStatus(response) {
  if (!response || (response.code !== 0 && !response.service_status)) return
  emit('overview', { ...(overview.value || {}), upload_limit: response })
}

async function refreshUploadLimitStatus({ silent = false } = {}) {
  const owns = configRequestScope()
  if (!silent) {
    uploadActionRunning.value = 'refresh'
    uploadMessage.value = ''
  }
  try {
    const response = await getApi(
      'upload_limit_status',
      silent ? { feedback: 'silent' } : {},
    )
    if (!owns()) return
    applyUploadStatus(response)
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    if (silent) console.error('上传限速状态自动刷新失败:', error)
    else {
      uploadMessageStatus.value = 'error'
      uploadMessage.value = error?.message || '状态刷新失败'
    }
  } finally {
    if (!silent && owns()) uploadActionRunning.value = ''
  }
}

function isUploadStatusVisible() {
  return activeMain.value === 'upload'
    && activeSub.value === 'upload_status'
    && document.visibilityState === 'visible'
}

async function refreshVisibleUploadLimitStatus() {
  if (!isUploadStatusVisible() || uploadStatusRefreshPending || uploadActionRunning.value) return
  uploadStatusRefreshPending = true
  try {
    await refreshUploadLimitStatus({ silent: true })
  } finally {
    uploadStatusRefreshPending = false
  }
}

function stopUploadStatusAutoRefresh() {
  if (!uploadStatusRefreshTimer) return
  window.clearInterval(uploadStatusRefreshTimer)
  uploadStatusRefreshTimer = null
}

function syncUploadStatusAutoRefresh() {
  stopUploadStatusAutoRefresh()
  if (!isUploadStatusVisible()) return
  void refreshVisibleUploadLimitStatus()
  uploadStatusRefreshTimer = window.setInterval(refreshVisibleUploadLimitStatus, UPLOAD_STATUS_REFRESH_INTERVAL_MS)
}

watch([activeMain, activeSub], syncUploadStatusAutoRefresh, { flush: 'post' })
async function scanUploadSites() {
  const owns = configRequestScope()
  uploadMessage.value = ''
  uploadSiteScanErrors.value = []
  if (!form.value.upload_limit_downloaders?.length) {
    uploadMessageStatus.value = 'warning'
    uploadMessage.value = '请先选择限速下载器'
    return
  }
  uploadScanningSites.value = true
  const scanOperation = (async () => {
    await flushUploadSiteRulesSave()
    if (!owns()) return null
    return postJsonApi('upload_limit_site_tags', {
      downloaders: form.value.upload_limit_downloaders,
      rules: cloneUploadSiteRules(),
    })
  })()
  uploadSiteScanTail = scanOperation
  try {
    const response = await scanOperation
    if (!owns()) return
    uploadSiteItems.value = response?.items || []
    uploadSiteScanErrors.value = Array.isArray(response?.errors) ? response.errors : []
    form.value.upload_limit_site_rules = response?.rules || form.value.upload_limit_site_rules || {}
    uploadMessageStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error')
    uploadMessage.value = response?.msg || `扫描到 ${uploadSiteItems.value.length} 个站点标签，策略已立即生效`
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    uploadMessageStatus.value = 'error'
    uploadMessage.value = error?.message || '站点扫描失败'
  } finally {
    if (uploadSiteScanTail === scanOperation) uploadSiteScanTail = Promise.resolve()
    if (owns()) uploadScanningSites.value = false
  }
}

async function reallocateUploadLimits() {
  if (!props.configHydrationReady) {
    uploadMessageStatus.value = 'warning'
    uploadMessage.value = '配置仍在读取，请完成回填后再分配。'
    return
  }
  if (uploadConfigDraftDirty.value) {
    uploadMessageStatus.value = 'warning'
    uploadMessage.value = '上传限速设置有未保存修改，请先保存配置再分配。'
    return
  }
  const owns = configRequestScope()
  uploadActionRunning.value = 'reallocate'
  uploadMessage.value = ''
  try {
    await uploadSiteScanTail
    await flushUploadSiteRulesSave()
    if (!owns()) return
    const response = await postJsonApi('upload_limit_reallocate', {})
    if (!owns()) return
    applyUploadStatus(response)
    uploadMessageStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error')
    uploadMessage.value = response?.msg || '上传额度已重新分配'
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    uploadMessageStatus.value = 'error'
    uploadMessage.value = error?.message || '重新分配失败'
  } finally {
    if (owns()) uploadActionRunning.value = ''
  }
}

async function disableAndRestoreUploadLimits() {
  const owns = configRequestScope()
  uploadActionRunning.value = 'restore'
  uploadMessage.value = ''
  try {
    const response = await postJsonApi('upload_limit_disable_restore', {})
    if (!owns()) return
    form.value.upload_limit_enabled = false
    uploadRestoreDialog.value = false
    await refreshUploadLimitStatus()
    if (!owns()) return
    uploadMessageStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error')
    uploadMessage.value = response?.msg || '上传限速已停用并恢复'
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    uploadMessageStatus.value = 'error'
    uploadMessage.value = error?.message || '停用恢复失败'
  } finally {
    if (owns()) uploadActionRunning.value = ''
  }
}


onMounted(() => {
  document.addEventListener('visibilitychange', syncUploadStatusAutoRefresh)
  syncUploadStatusAutoRefresh()
})
onBeforeUnmount(() => {
  clearTimeout(uploadSiteRulesTimer)
  stopUploadStatusAutoRefresh()
  document.removeEventListener('visibilitychange', syncUploadStatusAutoRefresh)
})
watch(() => [props.draftRevision, props.pluginId, props.api], () => {
  clearTimeout(uploadSiteRulesTimer)
  pendingUploadSiteRules = null
  uploadSiteRulesDirty.value = false
  uploadSiteRulesError.value = ''
  uploadSiteRulesRevision++
  uploadSiteItems.value = []
  uploadSiteScanErrors.value = []
  uploadActionRunning.value = ''
  uploadScanningSites.value = false
  uploadMessage.value = ''
  uploadRestoreDialog.value = false
  uploadClearDialog.value = false
}, { flush: 'sync' })
watch(canManage, allowed => {
  if (!allowed) clearTimeout(uploadSiteRulesTimer)
}, { flush: 'sync' })
const busy = computed(() => Boolean(uploadActionRunning.value || uploadScanningSites.value))
async function flushPendingSave() {
  await uploadSiteScanTail
  await flushUploadSiteRulesSave()
}
function handleBack() {
  if (busy.value) return false
  for (const dialog of [uploadClearDialog, uploadRestoreDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
defineExpose({ flushPendingSave, busy, handleBack, dirty: uploadSiteRulesDirty, refresh: refreshUploadLimitStatus })
</script>
<template>
  <div class="dm-config-pane">
            <!-- ═══ 上传限速 · 基础设置 ═══ -->
            <div v-if="activeSub === 'upload_basic'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
                <div class="dm-section-title">基础设置</div>
              </div>
              <div class="dm-switch-group"><div class="dm-switch-row"><span :id="`${controlId}-upload`">启用上传限速</span><VSwitch :disabled="!canManage" v-model="form.upload_limit_enabled" :aria-labelledby="`${controlId}-upload`" color="success" density="compact" inset hide-details /></div></div>
              <VRow class="dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VSelect :disabled="!canManage" v-model="form.upload_limit_downloaders" label="限速下载器" density="compact" variant="outlined"
                    :items="uploadDownloaderItems" multiple clearable hide-details class="dm-multiselect">
                    <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="form.upload_limit_downloaders.length" /></template>
                  </VSelect>
                </VCol>
              </VRow>

              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">下载器总上限</div></div>
              <div v-if="uploadSelectedDownloaders.length" class="dm-upload-downloader-list">
                <div v-for="item in uploadSelectedDownloaders" :key="item.value" class="dm-upload-config-row">
                  <div class="dm-upload-config-name">
                    <VIcon :icon="item.type === 'transmission' ? 'mdi-transmission-tower' : 'mdi-download-network-outline'" size="19" class="text-medium-emphasis" />
                    <div class="min-w-0">
                      <strong>{{ item.title }}</strong>
                      <div class="text-caption text-medium-emphasis">
                        {{ item.type === 'transmission' ? 'Transmission Session 上传上限' : 'qBittorrent 普通与备用上传上限' }}
                      </div>
                    </div>
                  </div>
                  <VTextField :disabled="!canManage" :model-value="uploadDownloaderLimit(item.value)"
                    @update:model-value="setUploadDownloaderLimit(item.value, $event)"
                    label="总上限" suffix="KiB/s" type="number" min="1" step="1" density="compact" variant="outlined"
                    placeholder="正整数 KiB/s，必填" required hide-details />
                </div>
              </div>
              <div v-else class="dm-monitor-empty">尚未选择限速下载器</div>

              <VAlert v-if="form.upload_limit_enabled && !uploadSelectedDownloaders.length" type="warning" variant="tonal" density="compact" class="mt-4">
                请至少选择一个 qBittorrent 或 Transmission 下载器，并设置正整数总上限。
              </VAlert>
              <VAlert v-else-if="form.upload_limit_enabled && uploadMissingLimits.length" type="warning" variant="tonal" density="compact" class="mt-4">
                {{ uploadMissingLimits.map(item => item.title).join('、') }} 尚未设置正整数总上限，保存后上传限速不会启动。
              </VAlert>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">新种宽限</div></div>
              <VRow class="dm-form-grid dm-form-grid--single-number">
                <VCol cols="12" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.upload_limit_grace_minutes" label="新种宽限" suffix="分钟" type="number" min="0" max="1440"
                    density="compact" variant="outlined" placeholder="0–1440，默认 30" hide-details />
                </VCol>
              </VRow>
            </div>

            <!-- ═══ 上传限速 · 站点策略 ═══ -->
            <div v-if="activeSub === 'upload_filter'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
                <div class="dm-section-heading"><div class="dm-section-title">站点策略</div><span class="text-caption text-medium-emphasis">修改即时生效</span>
                  <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" size="small" variant="text" title="站点限速生效方式" aria-label="站点限速生效方式">?</VBtn></template>
                    <VCard class="dm-help-content pa-3" max-width="420">站点上限输入停顿 450 毫秒后自动保存并即时生效；离开输入框、按回车、保存配置、扫描站点或立即分配前会同步待保存修改。0 或留空不设独立上限，所有任务仍受下载器全局上限约束。</VCard>
                  </VMenu>
                </div>
                <span v-if="uploadSiteRulesDirty || uploadSiteRulesError" class="text-caption" :class="{ 'text-error': uploadSiteRulesError }" role="status" aria-live="polite">{{ uploadSiteRulesError ? '同步失败 · ' + uploadSiteRulesError : '策略待同步' }}</span>
              </div>
              <div class="dm-upload-toolbar">
                <VSelect :disabled="!canManage" v-model="form.upload_limit_downloaders" class="dm-cleanup-select dm-multiselect" :items="uploadDownloaderItems" label="限速下载器" multiple clearable density="compact" variant="outlined" hide-details>
                  <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="form.upload_limit_downloaders.length" /></template>
                </VSelect>
                <div class="dm-upload-toolbar-actions dm-action-pair" role="group" aria-label="站点限速策略操作">
                  <VBtn size="small" color="primary" variant="tonal" prepend-icon="mdi-radar" :loading="uploadScanningSites"
                    :disabled="!canManage || uploadActionRunning === 'site-rules' || uploadActionRunning === 'reallocate'"
                    title="扫描站点标签并更新策略，立即生效" @click="scanUploadSites">扫描并更新策略</VBtn>
                  <VBtn size="small" color="error" variant="tonal" prepend-icon="mdi-delete-sweep-outline"
                    :disabled="!canManage || !uploadSiteRuleRows.length || uploadScanningSites || uploadActionRunning === 'reallocate'"
                    :loading="uploadActionRunning === 'site-rules'"
                    title="确认后清空全部站点策略，立即生效" @click="uploadClearDialog = true">清空策略</VBtn>
                </div>
              </div>


              <VAlert v-if="uploadMessage" :type="uploadMessageStatus" variant="tonal" density="compact" closable class="mt-3"
                @click:close="uploadMessage = ''">{{ uploadMessage }}</VAlert>

              <div v-if="uploadSiteRuleRows.length" class="dm-upload-site-list mt-4">
                <div v-for="row in uploadSiteRuleRows" :key="row.name" class="dm-upload-site-row">
                  <div class="dm-upload-site-name">
                    <VIcon icon="mdi-home-outline" size="19" class="text-medium-emphasis" />
                    <div class="min-w-0">
                      <strong class="text-body-2">{{ row.name }}</strong>
                      <div class="text-caption text-medium-emphasis">{{ form.tag_siteprefix || '🏠' }}{{ row.name }}</div>
                    </div>
                  </div>
                  <VTextField :model-value="row.limit_kib" @update:model-value="setUploadSiteRule(row.name, $event)"
                    @blur="flushFromInput" @keydown.enter.prevent="flushFromInput"
                    label="合计上限" suffix="KiB/s" type="number" min="0" step="1" clearable density="compact" variant="outlined"
                    :disabled="!canManage || uploadScanningSites || uploadActionRunning === 'site-rules' || uploadActionRunning === 'reallocate'"
                    placeholder="KiB/s，0 或留空不限" hide-details />
                  <VBtn icon="mdi-delete-outline" size="small" color="error" variant="text" title="移除站点策略并即时生效，不删除种子或数据" aria-label="移除站点策略"
                    :disabled="!canManage || uploadScanningSites || uploadActionRunning === 'site-rules' || uploadActionRunning === 'reallocate'"
                    @click="removeUploadSiteRule(row.name)" />
                </div>
              </div>
              <div v-else class="dm-monitor-empty mt-3">暂无站点策略</div>
            </div>

            <!-- ═══ 上传限速 · 运行状态 ═══ -->
            <div v-if="activeSub === 'upload_status'" class="dm-pane dm-section-card">
              <div class="dm-upload-toolbar">
                <div>
                  <div class="dm-section-title mb-1">运行状态</div>
                </div>
                <div class="d-flex ga-2 flex-wrap justify-end">
                  <VBtn size="small" variant="text" icon="mdi-refresh" title="刷新上传限速状态" aria-label="刷新上传限速状态" :loading="uploadActionRunning === 'refresh'"
                    @click="refreshUploadLimitStatus" />
                  <div class="dm-action-pair" role="group" aria-label="上传限速运行操作">
                  <VBtn size="small" color="primary" variant="tonal" prepend-icon="mdi-call-split"
                    :loading="uploadActionRunning === 'reallocate'"
                    :disabled="!canManage || !uploadLimit.enabled || uploadScanningSites || uploadActionRunning === 'site-rules'"
                    @click="reallocateUploadLimits">立即分配</VBtn>
                  <VBtn size="small" color="warning" variant="tonal" prepend-icon="mdi-backup-restore"
                    title="停用上传限速并恢复接管前设置" :disabled="!canManage || !uploadLimit.active && !uploadLimit.enabled" @click="uploadRestoreDialog = true">停用恢复</VBtn>
                  </div>
                </div>
              </div>

              <VAlert v-if="uploadMessage" :type="uploadMessageStatus" variant="tonal" density="compact" closable class="mt-3"
                @click:close="uploadMessage = ''">{{ uploadMessage }}</VAlert>
              <VAlert v-for="error in uploadLimit.errors || []" :key="error" type="warning" variant="tonal" density="compact" class="mt-2">
                {{ error }}
              </VAlert>

              <VAlert v-for="item in uploadSiteScanErrors" :key="item.downloader + ':' + item.message"
                type="warning" variant="tonal" density="compact" class="mt-2">
                {{ item.downloader }} · {{ item.message }}
              </VAlert>

              <div class="dm-upload-summary mt-4">
                <div class="dm-monitor-metric"><span>服务</span><strong>{{ uploadLimitStatus.label }}</strong></div>
                <div class="dm-monitor-metric"><span>实时速率</span><strong>{{ formatUploadRate(uploadLimit.upload_rate_bps) }}</strong></div>
                <div class="dm-monitor-metric"><span>受限任务</span><strong>{{ uploadLimit.managed_torrents || 0 }}</strong></div>
                <div class="dm-monitor-metric"><span>宽限任务</span><strong>{{ uploadLimit.grace_torrents || 0 }}</strong></div>
              </div>

              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">下载器状态</div></div>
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
                        <span>{{ item.type === 'transmission' ? 'Session 全局上限' : 'qBittorrent 全局上限' }} <strong>{{ item.total_limit_kib }} KiB/s</strong></span>
                    <span>受限任务 <strong>{{ item.managed_torrents || 0 }}</strong></span>
                    <span>宽限任务 <strong>{{ item.grace_torrents || 0 }}</strong></span>
                  </div>
                  <div v-if="item.error" class="text-caption text-warning mt-2 dm-break-text">{{ item.error }}</div>
                </div>
              </div>
              <div v-else class="dm-monitor-empty">当前没有启用的限速下载器</div>

              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">受限站点</div></div>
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

    <VDialog v-model="uploadRestoreDialog" max-width="560" scrollable :persistent="uploadActionRunning === 'restore'">
      <VCard class="dm-ui">
        <VCardItem>
          <template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="uploadActionRunning === 'restore'" @click="uploadRestoreDialog = false" /></template>
          <template #prepend>
            <VAvatar color="warning" variant="tonal" size="40" rounded="lg"><VIcon icon="mdi-backup-restore" /></VAvatar>
          </template>
          <VCardTitle class="dm-dialog-title">停用并恢复上传限速</VCardTitle>
          <VCardSubtitle>恢复插件接管前的下载器与单种上传设置</VCardSubtitle>
        </VCardItem>
        <VDivider />
        <VCardText class="dm-dialog-body">
          当前值仍等于插件最后写入值时才会恢复；若你后来手工修改过，则保留手工值，不会覆盖。
        </VCardText>
        <VDivider />
        <VCardActions class="dm-dialog-actions">
          <VSpacer />
          <VBtn variant="text" :disabled="uploadActionRunning === 'restore'" @click="uploadRestoreDialog = false">取消</VBtn>
          <VBtn :disabled="!canManage" color="warning" variant="flat" prepend-icon="mdi-backup-restore" :loading="uploadActionRunning === 'restore'"
            @click="disableAndRestoreUploadLimits">确认恢复</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>
    <VDialog v-model="uploadClearDialog" max-width="560" scrollable :persistent="uploadActionRunning === 'site-rules'">
      <VCard class="dm-ui">
        <VCardItem>
          <VCardTitle class="dm-dialog-title">确认清空站点策略</VCardTitle>
          <VCardSubtitle>清空 {{ uploadSiteRuleRows.length }} 条站点策略</VCardSubtitle>
          <template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="uploadActionRunning === 'site-rules'" @click="uploadClearDialog = false" /></template>
        </VCardItem>
        <VDivider /><VCardText class="dm-dialog-body">清空后立即生效，所有任务仅受下载器全局上限约束。不会删除种子或数据；原站点上限需重新填写。</VCardText><VDivider />
        <VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" :disabled="busy" @click="uploadClearDialog = false">取消</VBtn><VBtn color="error" variant="flat" :disabled="!canManage || busy" :loading="uploadActionRunning === 'site-rules'" @click="clearUploadSiteRules">确认清空</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </div>
</template>
