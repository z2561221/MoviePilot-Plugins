<script setup>
import { isApiRequestCancellation } from './api'
import { computed, onBeforeUnmount, onMounted, reactive, ref, useId, watch } from 'vue'
import { getPluginApi, postPluginApi, unwrapResponse } from './api'
import { deliverFile } from '../deliverFile'
import ConfigOverview from './ConfigOverview.vue'
import ConfigBasic from './ConfigBasic.vue'
import ConfigPlayback from './ConfigPlayback.vue'
import ConfigAgent from './ConfigAgent.vue'
import ConfigAdvanced from './ConfigAdvanced.vue'
import { cloneConfig, configPayload, defaults, formatDateTime, normalizeIncomingConfig, promptDefinitions, validPrompt } from './configModel.js'
import { clearRankCache } from './rankCache.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
  saving: Boolean,
  initialConfig: { type: Object, default: () => ({}) },
  show_switch: { type: Boolean, default: true },
})
const emit = defineEmits(['save', 'close', 'switch', 'layout'])
const controlId = useId()
const configRoot = ref(null)
const basicPanel = ref(null)
const libraryFieldWidth = ref(Infinity)
const configWidth = ref(Infinity)
const viewportWidth = ref(Infinity)
const librarySelectionLimit = computed(() => (
  libraryFieldWidth.value <= 320 || configWidth.value <= 760 || viewportWidth.value <= 760 ? 1 : 3
))
let layoutObserver
function measureViewport() { viewportWidth.value = window.innerWidth }
onMounted(() => {
  emit('layout', { maxWidth: '76rem' })
  if (typeof window === 'undefined') return
  measureViewport()
  window.addEventListener('resize', measureViewport)
  const field = basicPanel.value?.librarySelect?.$el
  if (typeof ResizeObserver === 'undefined') return
  layoutObserver = new ResizeObserver(entries => {
    if (disposed) return
    for (const entry of entries) {
      if (entry.target === configRoot.value) configWidth.value = entry.contentRect.width
      if (entry.target === field) libraryFieldWidth.value = entry.contentRect.width
    }
  })
  if (configRoot.value) layoutObserver.observe(configRoot.value)
  if (field) layoutObserver.observe(field)
})
onBeforeUnmount(() => {
  layoutObserver?.disconnect()
  if (typeof window !== 'undefined') window.removeEventListener('resize', measureViewport)
})
const getApi = (path, params = {}) => getPluginApi(
  props.api,
  props.pluginId,
  path,
  params,
)
const postApi = (path, payload = {}) => postPluginApi(
  props.api,
  props.pluginId,
  path,
  payload,
)

const form = reactive(structuredClone(defaults))
let lastAppliedConfig = cloneConfig(defaults)
let runtimeRequest = 0
let disposed = false
const activeMain = ref('overview')
const activeProfile = ref('playback')
const activeAdvanced = ref('runtime')
const runtimeLoading = ref(false)
const syncing = ref(false)
const loading = computed(() => runtimeLoading.value || syncing.value)
const status = ref({ state: 'stopped', validation_errors: [], playback: null, enablement: null })
const overview = ref(null)
const availableIdentities = ref([])
const availableLibraries = ref({})
const notificationTypeOptions = ref([
  { title: '资源下载', value: 'Download' },
  { title: '整理入库', value: 'Organize' },
  { title: '订阅', value: 'Subscribe' },
  { title: '站点', value: 'SiteMessage' },
  { title: '媒体服务器', value: 'MediaServer' },
  { title: '手动处理', value: 'Manual' },
  { title: '插件', value: 'Plugin' },
  { title: '智能体', value: 'Agent' },
  { title: '其它', value: 'Other' },
])
const loadError = ref('')
const runtimeDefaults = ref(structuredClone(defaults))
const clearProfileDialog = ref(false)
const clearProfileLoading = ref(false)
const actionFeedback = reactive({ show: false, message: '', color: 'success' })
const promptEditor = reactive({ open: false, key: '', draft: '' })
const dataActionLoading = ref('')
const learningResetDialog = ref(false)
const fullResetDialog = ref(false)
const fullResetStage = ref('prepare')
const fullResetPhrase = ref('')
const fullResetConfirmation = ref(null)

const mainTabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard' },
  { key: 'basic', title: '基础设置', icon: 'mdi-tune-variant' },
  { key: 'profile', title: '画像学习', icon: 'mdi-account-heart-outline' },
  { key: 'agent', title: 'Agent设定', icon: 'mdi-account-voice' },
  { key: 'advanced', title: '高级选项', icon: 'mdi-shield-check-outline' },
]

const profileTabs = [
  { key: 'playback', title: '播放画像', icon: 'mdi-play-circle-outline' },
]
const advancedTabs = [
  { key: 'runtime', title: '运行参数', icon: 'mdi-cog-outline' },
  { key: 'data', title: '数据管理', icon: 'mdi-database-cog-outline' },
  { key: 'prompt', title: '提示设置', icon: 'mdi-text-box-edit-outline' },
]
const currentSubTabs = computed(() => (
  activeMain.value === 'basic' ? []
    : activeMain.value === 'profile' ? profileTabs
      : activeMain.value === 'advanced' ? advancedTabs
          : []
))
const activePromptDefinition = computed(() => promptDefinitions.find(item => item.key === promptEditor.key) || promptDefinitions[0])
const selectedProfileId = computed(() => form.default_profile_id || form.emby_identities[0]?.profile_id || '')
let exportRevision = 0
const selectedIdentity = computed(() => form.emby_identities.find(identity => identity.profile_id === selectedProfileId.value) || null)
const currentPlayback = computed(() => overview.value?.playback || status.value.playback || null)
const currentEnablement = computed(() => overview.value?.enablement || status.value.enablement || null)
function subTabActive(key) {
  if (activeMain.value === 'profile') return activeProfile.value === key
  return activeAdvanced.value === key
}

function selectSubTab(key) {
  if (activeMain.value === 'profile') activeProfile.value = key
  else activeAdvanced.value = key
}

function applyConfig(value) {
  const incoming = normalizeIncomingConfig(value)
  const draft = cloneConfig(form)
  for (const key of new Set([...Object.keys(draft), ...Object.keys(incoming)])) {
    if (JSON.stringify(draft[key]) !== JSON.stringify(lastAppliedConfig[key])) continue
    if (Object.prototype.hasOwnProperty.call(incoming, key)) form[key] = incoming[key]
    else delete form[key]
  }
  lastAppliedConfig = cloneConfig(incoming)
}

watch(() => props.initialConfig, value => {
  runtimeRequest += 1
  runtimeLoading.value = false
  applyConfig(value)
}, { immediate: true, deep: true })
onBeforeUnmount(() => { disposed = true; runtimeRequest += 1 })
let overviewRequest = 0


function captureAction() {
  const revision = exportRevision
  return () => !disposed && revision === exportRevision
}

watch([selectedProfileId, () => props.api, () => props.pluginId, () => props.hostSdk], () => {
  exportRevision += 1
  syncing.value = false
  overviewRequest += 1
  overview.value = null
  fullResetConfirmation.value = null
  fullResetDialog.value = false
  fullResetPhrase.value = ''
  learningResetDialog.value = false
  clearProfileDialog.value = false
  clearProfileLoading.value = false
  actionFeedback.show = false
  if (dataActionLoading.value !== 'export') dataActionLoading.value = ''
}, { flush: 'sync' })

watch(selectedProfileId, () => {
  if (!runtimeLoading.value) void loadOverview()
})

async function loadOverview(profileId = selectedProfileId.value, current = captureAction()) {
  if (disposed || !props.api?.get || !profileId) return
  const request = ++overviewRequest
  const ownsRequest = () => current() && request === overviewRequest && profileId === selectedProfileId.value
  try {
    const result = await getApi('overview', { profile_id: profileId })
    if (ownsRequest()) overview.value = result
  } catch (error) {
    if (ownsRequest() && !isApiRequestCancellation(error)) loadError.value = error?.message || '运行总览加载失败'
  }
}

async function loadRuntime() {
  if (disposed || !props.api?.get) return
  const request = ++runtimeRequest
  overviewRequest += 1
  const owner = { api: props.api, id: props.pluginId, sdk: props.hostSdk }
  const current = () => !disposed && request === runtimeRequest && owner.api === props.api
    && owner.id === props.pluginId && owner.sdk === props.hostSdk
  runtimeLoading.value = true
  loadError.value = ''
  try {
    const [statusResult, optionsResult] = await Promise.allSettled([
      getApi('status'),
      getApi('config/options'),
    ])
    if (!current()) return
    for (const result of [statusResult, optionsResult]) {
      if (result.status === 'rejected' && isApiRequestCancellation(result.reason)) return
    }
    const statusData = statusResult.status === 'fulfilled' ? statusResult.value : null
    const optionsData = optionsResult.status === 'fulfilled' ? optionsResult.value : null
    status.value = statusData || status.value
    availableIdentities.value = Array.isArray(optionsData?.emby_identities) ? optionsData.emby_identities : []
    availableLibraries.value = optionsData?.emby_libraries && typeof optionsData.emby_libraries === 'object' ? optionsData.emby_libraries : {}
    if (Array.isArray(optionsData?.notification_type_options) && optionsData.notification_type_options.length) {
      notificationTypeOptions.value = optionsData.notification_type_options
    }
    runtimeDefaults.value = { ...structuredClone(defaults), ...(optionsData?.defaults || {}) }
    let incoming = optionsData?.config
    const complete = incoming && Object.keys(defaults).every(key => Object.prototype.hasOwnProperty.call(incoming, key))
    if ((props.hostSdk || typeof props.initialConfig?.enabled !== 'boolean') && !complete) {
      try {
        const saved = unwrapResponse(await props.api.get(`plugin/${encodeURIComponent(props.pluginId)}`))
        if (!current()) return
        if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
          incoming = { ...(props.initialConfig || {}), ...(incoming || {}), ...saved }
        }
      } catch (error) {
        if (!current() || isApiRequestCancellation(error)) return
        loadError.value = error?.message || '已保存配置加载失败'
      }
    }
    if (!current()) return
    applyConfig({ ...(props.initialConfig || {}), ...(incoming || {}) })
    const failed = [statusResult, optionsResult].find(result => result.status === 'rejected')
    if (failed && !loadError.value) loadError.value = failed.reason?.message || '运行信息加载失败'
    await loadOverview(selectedProfileId.value, current)
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (current()) loadError.value = error?.message || '运行信息加载失败'
  } finally {
    if (!disposed && request === runtimeRequest) runtimeLoading.value = false
  }
}

function saveConfig() {
  if (!props.saving && !loading.value) emit('save', configPayload(form))
}

function showActionFeedback(color, message) {
  actionFeedback.color = color
  actionFeedback.message = message
  actionFeedback.show = true
}

async function exportProfileData() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  const owner = { api: props.api, id: props.pluginId, sdk: props.hostSdk, profile: selectedProfileId.value, revision: exportRevision }
  const current = () => !disposed && owner.api === props.api && owner.id === props.pluginId
    && owner.sdk === props.hostSdk && owner.profile === selectedProfileId.value && owner.revision === exportRevision
  const label = String(selectedIdentity.value?.username || owner.profile).replace(/[^A-Za-z0-9._-]+/g, '_')
  dataActionLoading.value = 'export'
  try {
    const data = await getApi('data/export', { profile_id: owner.profile })
    if (!current()) return
    const content = JSON.stringify(data, null, 2)
    const blob = new Blob([content], { type: 'application/json;charset=utf-8' })
    const outcome = await deliverFile(blob, `agentrank-${label || 'profile'}-${new Date().toISOString().slice(0, 10)}.json`, owner.sdk, current)
    if (!current() || outcome === 'cancelled' || outcome === 'stale') return
    showActionFeedback('success', outcome === 'shared' ? '脱敏数据已交给所选保存或分享目标' : '脱敏数据下载已开始')
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '数据导出失败')
  } finally {
    if (!disposed && dataActionLoading.value === 'export') dataActionLoading.value = ''
  }
}

async function confirmLearningReset() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  const current = captureAction()
  const profileId = selectedProfileId.value
  dataActionLoading.value = 'learning'
  try {
    await postApi('data/reset/learning', { profile_id: profileId, confirm: true })
    if (!current()) return
    clearRankCache(props.api, props.pluginId)
    learningResetDialog.value = false
    await loadOverview(profileId)
    if (current()) showActionFeedback('success', '交互学习已重置，播放记录、榜单、归档和人工标签已保留')
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '重置交互学习失败')
  } finally {
    if (current()) dataActionLoading.value = ''
  }
}

function openFullReset() {
  fullResetStage.value = 'prepare'
  fullResetPhrase.value = ''
  fullResetConfirmation.value = null
  fullResetDialog.value = true
}

function closeFullReset() {
  if (dataActionLoading.value) return
  fullResetDialog.value = false
  fullResetStage.value = 'prepare'
  fullResetPhrase.value = ''
  fullResetConfirmation.value = null
}

async function prepareFullReset() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  const current = captureAction()
  dataActionLoading.value = 'full-prepare'
  try {
    const confirmation = await postApi('data/reset/full/prepare', { profile_id: selectedProfileId.value })
    if (!current()) return
    if (!confirmation?.confirmation_token) throw new Error('未收到清空确认令牌，请重试')
    fullResetConfirmation.value = confirmation
    fullResetStage.value = 'confirm'
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '无法准备清空全部数据')
  } finally {
    if (current()) dataActionLoading.value = ''
  }
}

async function confirmFullReset() {
  if (fullResetPhrase.value !== '清空全部数据' || !fullResetConfirmation.value?.confirmation_token || dataActionLoading.value) return
  const current = captureAction()
  const profileId = selectedProfileId.value
  dataActionLoading.value = 'full-reset'
  let cleared = false
  try {
    await postApi('data/reset/full', {
      profile_id: profileId,
      confirmation_token: fullResetConfirmation.value.confirmation_token,
    })
    if (!current()) return
    cleared = true
    clearRankCache(props.api, props.pluginId)
    overview.value = null
    fullResetDialog.value = false
    fullResetStage.value = 'prepare'
    fullResetPhrase.value = ''
    fullResetConfirmation.value = null
    const snapshot = await postApi('playback/sync', { profile_id: profileId })
    if (!current()) return
    status.value = { ...status.value, playback: snapshot }
    await postApi('refresh', { profile_id: profileId })
    if (!current()) return
    await loadOverview(profileId)
    if (current()) showActionFeedback('success', '全部数据已重置，正在重新同步播放记录并生成画像')
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    const reason = error?.message || '请求失败'
    showActionFeedback('error', cleared ? '数据已清空，后续同步或生成失败：' + reason : '清空全部数据失败：' + reason)
  } finally {
    if (current()) dataActionLoading.value = ''
  }
}

async function syncPlayback() {
  if (!props.api?.post || !selectedProfileId.value || loading.value || dataActionLoading.value || clearProfileLoading.value) return
  const current = captureAction()
  syncing.value = true
  try {
    const snapshot = await postApi('playback/sync', { profile_id: selectedProfileId.value })
    if (!current()) return
    status.value = { ...status.value, playback: snapshot }
    await loadOverview(selectedProfileId.value)
    if (!current()) return
    const ready = snapshot?.status === 'ready' || snapshot?.status === 'cached'
    showActionFeedback(ready ? 'success' : 'warning', snapshot?.message || '播放画像同步完成')
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '播放画像同步失败')
  } finally {
    if (current()) syncing.value = false
  }
}

function openPromptEditor(definition) {
  promptEditor.key = definition.key
  promptEditor.draft = String(form[definition.key] || defaults[definition.key] || '')
  promptEditor.open = true
}

function restorePromptEditor() {
  const key = promptEditor.key
  promptEditor.draft = String(runtimeDefaults.value[key] || defaults[key] || '')
}

function cancelPromptEditor() {
  promptEditor.open = false
  promptEditor.key = ''
  promptEditor.draft = ''
}

function applyPromptEditor() {
  const value = promptEditor.draft.trim()
  if (!validPrompt(value)) return
  form[promptEditor.key] = value
  cancelPromptEditor()
}

function requestClearProfile() {
  if (!selectedProfileId.value) {
    actionFeedback.show = true
    actionFeedback.color = 'warning'
    actionFeedback.message = '请先选择默认 Emby 画像身份'
    return
  }
  clearProfileDialog.value = true
}

function cancelClearProfile() {
  clearProfileDialog.value = false
}

async function confirmClearProfile() {
  if (!selectedProfileId.value || clearProfileLoading.value || loading.value || dataActionLoading.value) return
  const current = captureAction()
  const profileId = selectedProfileId.value
  clearProfileLoading.value = true
  let cleared = false
  try {
    await postApi('profile/clear', { profile_id: profileId, confirm: true })
    if (!current()) return
    cleared = true
    clearRankCache(props.api, props.pluginId)
    overview.value = null
    await postApi('refresh', { profile_id: profileId })
    if (!current()) return
    await loadOverview(profileId)
    if (current()) showActionFeedback('success', (selectedIdentity.value?.username || profileId) + ' 的画像正在重新生成')
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    const reason = error?.message || '请求失败'
    showActionFeedback('error', cleared ? '画像已清除，重新生成失败：' + reason : '重建画像失败：' + reason)
  } finally {
    if (current()) {
      clearProfileLoading.value = false
      clearProfileDialog.value = false
    }
  }
}

onMounted(loadRuntime)
function handleBack() {
  if (promptEditor.open) {
    cancelPromptEditor()
    return true
  }
  if (clearProfileLoading.value || dataActionLoading.value) return true
  if (fullResetDialog.value) {
    closeFullReset()
    return true
  }
  for (const dialog of [learningResetDialog, clearProfileDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
defineExpose({ handleBack })
</script>

<template>
  <div ref="configRoot" class="ar-config ar-ui">
    <VCard flat class="ar-config__card">
      <VToolbar density="comfortable" height="64" class="ar-config__toolbar">
        <VIcon icon="mdi-brain" size="20" class="ms-3 me-2 ar-config__icon" />
        <div class="ar-config__toolbar-title">Agent榜单中心</div>
        <VSpacer />
        <div class="ar-config__toolbar-actions">
          <div class="ar-toolbar-switch-group">
            <span :id="`${controlId}-enabled`" class="ar-toolbar-switch-label">启用插件</span>
            <VSwitch v-model="form.enabled" :aria-labelledby="`${controlId}-enabled`" color="success" density="compact" hide-details inset class="ar-toolbar-switch" />
          </div>
          <VBtn v-if="props.show_switch" icon="mdi-chart-box-outline" variant="text" size="40" title="查看详情" aria-label="查看详情" class="ar-config__icon-btn" @click="emit('switch')" />
        </div>
      </VToolbar>
      <div class="ar-progress-slot"><VProgressLinear v-if="loading" indeterminate color="primary" height="2" /></div>
      <VDivider />

      <div class="ar-config__body">
        <nav class="ar-config__nav" aria-label="Agent榜单配置导航">
          <VList density="compact" nav class="ar-config__nav-list">
            <template v-for="(item, index) in mainTabs" :key="item.key">
              <div v-if="index <= 1" class="ar-nav-heading">{{ index === 0 ? '概览' : '插件配置' }}</div>
              <VListItem
                :active="activeMain === item.key"
                color="primary"
                rounded="lg"
                class="ar-config__nav-item"
                @click="activeMain = item.key"
              >
                <template #prepend><VIcon :icon="item.icon" /></template>
                <VListItemTitle>{{ item.title }}</VListItemTitle>
              </VListItem>
            </template>
          </VList>
        </nav>

        <section class="ar-config__content">
          <div v-if="currentSubTabs.length > 1" class="ar-config__subtabs" role="group" aria-label="子标签">
            <button
              v-for="item in currentSubTabs"
              :key="item.key"
              class="ar-config__subtab"
              :class="{ 'ar-config__subtab--active': subTabActive(item.key) }"
              type="button"
              :aria-pressed="subTabActive(item.key)"
              @click="selectSubTab(item.key)"
            >
              <VIcon :icon="item.icon" size="18" class="mr-1" />{{ item.title }}
            </button>
          </div>
          <VDivider v-if="currentSubTabs.length > 1" />

          <div class="ar-config__window" :class="{ 'ar-config__window--overview': activeMain === 'overview' }">
            <ConfigOverview
              v-show="activeMain === 'overview'" :status="status" :overview="overview"
              :selected-identity="selectedIdentity" :current-playback="currentPlayback"
              :current-enablement="currentEnablement" :load-error="loadError" @retry="loadRuntime"
            />
            <ConfigBasic
              v-show="activeMain === 'basic'" ref="basicPanel" :form="form" :control-id="controlId"
              :selected-identity="selectedIdentity" :selected-profile-id="selectedProfileId"
              :available-identities="availableIdentities" :available-libraries="availableLibraries"
              :notification-type-options="notificationTypeOptions" :current-enablement="currentEnablement"
              :library-selection-limit="librarySelectionLimit"
            />
            <ConfigPlayback
              v-show="activeMain === 'profile' && activeProfile === 'playback'" :form="form"
              :selected-identity="selectedIdentity" :selected-profile-id="selectedProfileId"
              :current-playback="currentPlayback" :current-enablement="currentEnablement"
              :loading="loading" :clear-profile-loading="clearProfileLoading"
              @sync="syncPlayback" @rebuild="requestClearProfile"
            />
            <ConfigAgent v-show="activeMain === 'agent'" :form="form" />
            <ConfigAdvanced
              v-show="activeMain === 'advanced'" :form="form" :active-advanced="activeAdvanced"
              :selected-profile-id="selectedProfileId" :data-action-loading="dataActionLoading"
              @export="exportProfileData" @reset-learning="learningResetDialog = true"
              @reset-full="openFullReset" @edit-prompt="openPromptEditor"
            />
          </div>
        </section>
      </div>

      <VDivider />
      <VCardActions class="ar-config__actions">
        <VProgressCircular v-if="loading" indeterminate size="20" width="2" color="primary" />
        <VSpacer />
        <VBtn variant="text" :disabled="saving" @click="emit('close')">取消</VBtn>
        <VBtn color="primary" variant="flat" prepend-icon="mdi-content-save-outline" :loading="saving" :disabled="loading" @click="saveConfig">保存配置</VBtn>
      </VCardActions>
    </VCard>

    <VDialog v-model="promptEditor.open" width="min(720px, calc(100vw - 24px))" persistent>
      <VCard class="ar-config__prompt-dialog">
        <VCardItem>
          <template #prepend>
            <VAvatar color="primary" variant="tonal" size="40" rounded="lg">
              <VIcon :icon="activePromptDefinition.icon" size="21" />
            </VAvatar>
          </template>
          <VCardTitle>{{ activePromptDefinition.title }}</VCardTitle>
          <VCardSubtitle class="ar-config__prompt-dialog-subtitle">{{ activePromptDefinition.purpose }}</VCardSubtitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭提示词编辑器" @click="cancelPromptEditor" /></template>
        </VCardItem>
        <VDivider />
        <VCardText class="ar-config__prompt-dialog-body">
          <VTextarea density="compact"
            v-model="promptEditor.draft"
            label="提示词内容"
            variant="outlined"
            rows="12"
            counter="4000"
            maxlength="4000"
            auto-grow
            hide-details="auto"
          />
          <div class="ar-config__prompt-dialog-hint">应用后只更新当前表单，点击配置页“保存配置”后才会持久化。</div>
        </VCardText>
        <VDivider />
        <VCardActions>
          <VBtn variant="text" prepend-icon="mdi-restore" @click="restorePromptEditor">恢复默认</VBtn>
          <VSpacer />
          <VBtn variant="text" @click="cancelPromptEditor">取消</VBtn>
          <VBtn color="primary" variant="flat" :disabled="!validPrompt(promptEditor.draft)" @click="applyPromptEditor">应用</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="clearProfileDialog" max-width="480" persistent>
      <VCard class="ar-config__dialog">
        <VCardItem><VCardTitle>重建用户画像？</VCardTitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭确认框" :disabled="clearProfileLoading" @click="cancelClearProfile" /></template></VCardItem><VDivider />
        <VCardText>
          将清除“{{ selectedIdentity?.username || selectedProfileId }}”的画像与当前榜单，并立即重新生成。确认记忆、人工标签、忽略归档、MoviePilot 订阅和媒体库不会被删除。
        </VCardText>
        <VDivider />
        <VCardActions>
          <VSpacer />
          <VBtn variant="text" :disabled="clearProfileLoading" @click="cancelClearProfile">取消</VBtn>
          <VBtn color="warning" variant="flat" :loading="clearProfileLoading" @click="confirmClearProfile">确认重建</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="learningResetDialog" max-width="520" persistent>
      <VCard class="ar-config__dialog">
        <VCardItem><VCardTitle>重置交互学习？</VCardTitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭确认框" :disabled="dataActionLoading === 'learning'" @click="learningResetDialog = false" /></template></VCardItem><VDivider />
        <VCardText>
          将清除“{{ selectedIdentity?.username || selectedProfileId }}”的反馈学习、已确认记忆、待处理项、CinePilot Agent 对话和结果归因。当前画像、榜单、忽略归档、人工标签与播放记录会保留。
        </VCardText>
        <VDivider />
        <VCardActions>
          <VSpacer />
          <VBtn variant="text" :disabled="dataActionLoading === 'learning'" @click="learningResetDialog = false">取消</VBtn>
          <VBtn color="warning" variant="flat" :loading="dataActionLoading === 'learning'" @click="confirmLearningReset">确认重置学习</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="fullResetDialog" max-width="540" persistent>
      <VCard class="ar-config__dialog">
        <VCardItem><VCardTitle>清空 AgentRank 全部数据</VCardTitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭确认框" :disabled="Boolean(dataActionLoading)" @click="closeFullReset" /></template></VCardItem><VDivider />
        <VCardText v-if="fullResetStage === 'prepare'">
          第一步将为当前 MoviePilot 用户签发一次性短时确认令牌。继续后仍需输入确认词，期间不会删除任何数据。
        </VCardText>
        <VCardText v-else>
          <VAlert type="error" variant="tonal" density="compact" class="mb-4">
            此操作会删除“{{ selectedIdentity?.username || selectedProfileId }}”下的画像、榜单、归档、反馈、记忆、分析、对话、归因和运行历史，且无法撤销。
          </VAlert>
          <VTextField
            v-model="fullResetPhrase"
            label="输入“清空全部数据”确认"
            density="compact"
            variant="outlined"
            autocomplete="off"
            hide-details
          />
          <div class="ar-config__hint mt-2">确认令牌有效至 {{ formatDateTime(fullResetConfirmation?.expires_at) }}，且仅限当前登录用户使用。</div>
        </VCardText>
        <VDivider />
        <VCardActions>
          <VBtn variant="text" :disabled="Boolean(dataActionLoading)" @click="closeFullReset">取消</VBtn>
          <VSpacer />
          <VBtn
            v-if="fullResetStage === 'prepare'"
            color="error"
            variant="tonal"
            :loading="dataActionLoading === 'full-prepare'"
            @click="prepareFullReset"
          >继续</VBtn>
          <VBtn
            v-else
            color="error"
            variant="flat"
            :loading="dataActionLoading === 'full-reset'"
            :disabled="fullResetPhrase !== '清空全部数据'"
            @click="confirmFullReset"
          >确认清空</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>
    <VSnackbar v-model="actionFeedback.show" :color="actionFeedback.color">{{ actionFeedback.message }}</VSnackbar>
  </div>
</template>

<style scoped>

.ar-ui .ar-config__body.ar-config__body { flex: 1 1 auto; min-height: 0; display: flex; }
.ar-ui .ar-config__nav.ar-config__nav { width: 160px; flex: 0 0 160px; border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); background: rgba(var(--v-theme-on-surface), .02); min-height: 0; overflow-y: auto; scrollbar-width: none; }
.ar-ui .ar-config__nav-list.ar-config__nav-list { width: 100%; padding: 4px 0; background: transparent; }
.ar-nav-heading { padding: 8px 16px 4px; font-size: 10px; color: rgba(var(--v-theme-on-surface), .5); }
.ar-ui .ar-config__nav-item.ar-config__nav-item { margin: 2px 8px; min-height: 40px; height: 40px; }
.ar-ui .ar-config__content.ar-config__content { flex: 1 1 auto; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.ar-ui .ar-config__subtabs.ar-config__subtabs { flex: 0 0 auto; display: flex; padding: 3px; scrollbar-width: none; overscroll-behavior-inline: contain; -webkit-overflow-scrolling: touch; align-self: flex-start; max-width: calc(100% - 24px); margin: 8px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .03); }
.ar-ui .ar-config__subtabs.ar-config__subtabs::-webkit-scrollbar { display: none; }
.ar-ui .ar-config__subtab.ar-config__subtab { display: inline-flex; align-items: center; padding: 6px 14px; border: 0; border-radius: 8px; background: transparent; color: rgba(var(--v-theme-on-surface), .68); font-size: 13px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.ar-ui .ar-config__subtab--active.ar-config__subtab--active { background: rgba(var(--v-theme-on-surface), .08); color: rgba(var(--v-theme-on-surface), .92); }
.ar-ui .ar-config__window.ar-config__window { flex: 1 1 auto; min-height: 0; overflow-y: auto; scrollbar-width: none; overscroll-behavior: contain; -webkit-overflow-scrolling: touch; }
.ar-ui .ar-config__window.ar-config__window::-webkit-scrollbar { display: none; }
.ar-ui .ar-config__pane.ar-config__pane { min-height: 100%; padding: 14px 18px; }
.ar-ui .ar-config__pane--overview.ar-config__pane--overview { padding: 12px 16px; }
.ar-config__prompt-dialog.ar-config__prompt-dialog { display: flex; flex-direction: column; max-height: min(760px, calc(100dvh - 24px)); overflow: hidden; }
.ar-config__prompt-dialog-subtitle { white-space: normal; overflow-wrap: anywhere; }
.ar-config__prompt-dialog-body.ar-config__prompt-dialog-body { min-height: 0; overflow-y: auto; }
.ar-config__prompt-dialog-hint { margin-top: 8px; color: rgba(var(--v-theme-on-surface), .6); font-size: 12px; line-height: 1.5; }
.ar-ui .ar-config__actions.ar-config__actions { flex: 0 0 auto; padding: 10px 18px; }

.ar-config.ar-ui { container: ar-ui / inline-size; width: 100%; max-width: 100%; height: min(860px, calc(100dvh - 48px)); box-sizing: border-box; padding: 0; background: transparent; overflow: hidden; }
.ar-ui .ar-config__card.ar-config__card { width: 100%; height: 100%; min-height: 0; display: flex; flex-direction: column; overflow: hidden; border: 0; border-radius: 0; background: transparent; }
.ar-ui .ar-config__toolbar.ar-config__toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; background: transparent; }
.ar-config__toolbar-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 18px; font-weight: 600; line-height: 24px; }
.ar-config__toolbar-actions { padding-right: 8px; display: flex; align-items: center; flex: 0 0 auto; gap: 4px; flex-wrap: nowrap; }
.ar-ui .ar-config__icon-btn.ar-config__icon-btn { flex: 0 0 40px; width: 40px; min-width: 40px; height: 40px; }
.ar-toolbar-switch-group { display: inline-flex; align-items: center; flex: 0 0 auto; gap: 6px; white-space: nowrap; }
.ar-toolbar-switch-label { font-size: 12px; }
.ar-ui .ar-toolbar-switch.ar-toolbar-switch { flex: 0 0 auto; width: auto; align-self: center; margin-block: 0; padding-block: 0; }
.ar-progress-slot { height: 2px; flex: 0 0 2px; overflow: hidden; }
.ar-config__prompt-dialog-body, .ar-ui .ar-config__nav.ar-config__nav, .ar-ui .ar-config__window.ar-config__window { scrollbar-width: none; }
.ar-config__prompt-dialog-body::-webkit-scrollbar, .ar-config__nav::-webkit-scrollbar, .ar-config__window::-webkit-scrollbar { display: none; }

@media (max-width: 760px) {
  .ar-config.ar-ui { height: min(860px, calc(100dvh - 16px)); }
  .ar-config__icon, .ar-nav-heading { display: none; }
  .ar-config__toolbar-title { margin-left: 12px; font-size: 16px; }
  .ar-ui .ar-config__body.ar-config__body { flex-direction: column; }
  .ar-ui .ar-config__nav.ar-config__nav { width: 100%; flex: 0 0 auto; border-right: 0; border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); overflow-x: auto; overflow-y: hidden; }
  .ar-ui .ar-config__nav-list.ar-config__nav-list { display: flex; flex-wrap: nowrap; gap: 4px; min-width: max-content; padding: 4px 8px; }
  .ar-ui .ar-config__nav-item.ar-config__nav-item { flex: 0 0 auto; min-width: 96px; margin: 0; padding-inline: 10px; }
  .ar-ui .ar-config__subtabs.ar-config__subtabs { overflow-x: auto; }
  .ar-ui .ar-config__window.ar-config__window { overflow-y: auto; }
}
@container ar-ui (max-width: 760px) {
  .ar-ui .ar-config__body.ar-config__body { flex-direction: column; }
  .ar-ui .ar-config__nav.ar-config__nav { width: 100%; flex: 0 0 auto; border-right: 0; border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); overflow-x: auto; overflow-y: hidden; }
  .ar-ui .ar-config__nav-list.ar-config__nav-list { display: flex; flex-wrap: nowrap; gap: 4px; min-width: max-content; padding: 4px 8px; }
  .ar-ui .ar-config__nav-item.ar-config__nav-item { flex: 0 0 auto; min-width: 96px; margin: 0; padding-inline: 10px; }
  .ar-ui .ar-config__subtabs.ar-config__subtabs { overflow-x: auto; }
  .ar-ui .ar-config__window.ar-config__window { overflow-y: auto; }
  .ar-config__icon, .ar-nav-heading { display: none; }
  .ar-config__toolbar-title { margin-left: 12px; font-size: 16px; }
}
@media (max-width: 390px) {
  .ar-ui .ar-config__pane.ar-config__pane { padding: 12px; }
  .ar-ui .ar-config__actions.ar-config__actions { padding-inline: 12px; }
}
@media (max-height: 800px) { .ar-ui .ar-config__window.ar-config__window { overflow-y: auto; } }
.ar-config__dialog.ar-config__dialog, .ar-config__prompt-dialog.ar-config__prompt-dialog { background: rgb(var(--v-theme-surface)); }
.ar-ui :deep(.ar-config__section-title.ar-config__section-title) { color: rgba(var(--v-theme-on-surface), .88); font-size: 14px; font-weight: 600; margin-bottom: 10px; }
.ar-ui :deep(.ar-config__basic-group.ar-config__basic-group) { padding: 12px 14px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); min-width: 0; }
.ar-ui :deep(.ar-config__basic-head.ar-config__basic-head) { display: flex; align-items: center; gap: 6px; margin-bottom: 10px; font-size: 13px; font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); }
:deep(.ar-config__group-icon) { color: rgba(var(--v-theme-on-surface), .58); }
.ar-ui :deep(.ar-config__help-btn.ar-config__help-btn) { width: 26px; min-width: 26px; height: 26px; color: rgba(var(--v-theme-on-surface), .52); }
:deep(.ar-config__slider-head) { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 2px; font-size: 12px; color: rgba(var(--v-theme-on-surface), .68); }
:deep(.ar-config__slider-head strong) { font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); font-variant-numeric: tabular-nums; }
.ar-ui :deep(.ar-config__mode-toggle.ar-config__mode-toggle) { display: flex; width: 100%; height: 40px; min-height: 40px; padding: 3px; gap: 4px; border: 1px solid rgba(var(--v-theme-on-surface), .1); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .03); }
.ar-ui :deep(.ar-config__hint.ar-config__hint) { color: rgba(var(--v-theme-on-surface), .62); font-size: 12px; line-height: 1.5; }
.ar-ui :deep(.ar-form-grid.ar-form-grid) { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 12px; margin: 0; align-items: start; }
.ar-ui :deep(.ar-form-cell.ar-form-cell) { padding: 0; min-width: 0; width: auto; max-width: 100%; flex: none; grid-column: span 12; }
.ar-ui :deep(.ar-form-cell.ar-form-cell--3) { grid-column: span 3; }
.ar-ui :deep(.ar-form-cell.ar-form-cell--4) { grid-column: span 4; }
.ar-ui :deep(.ar-form-cell.ar-form-cell--6) { grid-column: span 6; }
:deep(.ar-config__section-head) { display: flex; align-items: center; justify-content: flex-start; gap: 6px; }
.ar-ui :deep(.ar-config__mode-btn.ar-config__mode-btn) { flex: 1 1 0; min-width: 0; height: 32px; min-height: 32px; border-radius: 7px; }
@media (max-width: 760px) {
  .ar-ui :deep(.ar-form-cell.ar-form-cell) { grid-column: span 12; }
  .ar-ui :deep(.ar-config__mode-toggle.ar-config__mode-toggle) { flex-direction: row; }
}
@container ar-ui (max-width: 760px) {
  .ar-ui :deep(.ar-form-cell.ar-form-cell) { grid-column: span 12; }
}
</style>
