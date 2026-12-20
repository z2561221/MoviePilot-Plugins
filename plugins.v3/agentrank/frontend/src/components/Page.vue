<script setup>
import { isApiRequestCancellation } from './api'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useAgentRankState } from './useAgentRankState'
import AgentAnalysisDialog from './AgentAnalysisDialog.vue'
import CriticChatDialog from './CriticChatDialog.vue'
import FeedbackCommentDialog from './FeedbackCommentDialog.vue'
import PendingConfirmations from './PendingConfirmations.vue'
import RecommendationActions from './RecommendationActions.vue'
import RecommendationEvidence from './RecommendationEvidence.vue'
import ProfilePanel from './ProfilePanel.vue'
import ArchivePanel from './ArchivePanel.vue'
import RunHistoryPanel from './RunHistoryPanel.vue'
import BoardHistoryPanel from './BoardHistoryPanel.vue'
import { cleanTags, fitScoreText, mediaTypeLabel } from './rankDisplay.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  nativeSubscribe: { type: Function, default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
  showClose: { type: Boolean, default: true },
  show_switch: { type: Boolean, default: true },
  surface: { type: String, default: 'detail' },
})
const emit = defineEmits(['switch', 'close', 'layout'])
const state = useAgentRankState(props.api, props.pluginId)

const activeTab = ref('board')
const viewMode = ref(props.surface === 'discovery' ? 'discovery' : 'detail')
const selectedIndex = ref(0)
const contentPane = ref(null)
const focusedAnalysis = ref(null)
const analysisLoading = ref(false)
const analysisError = ref(null)
const analysisRetry = ref(0)
const analysisRequests = new Map()
const criticContext = ref('')
const moreMenu = ref(false)
const snackbar = ref({ show: false, message: '', color: 'success' })
const historyPage = ref(1)
const boardHistoryPage = ref(1)
const initialized = ref(false)
const pageRefreshing = ref(false)
const analysisDialog = ref(false)
const commentDialog = ref(false)
const criticDialog = ref(false)
const pendingDialog = ref(false)
const selectedAnalysisItem = ref(null)
const selectedJudgment = ref(null)
const historyPageSize = 10
const boardHistoryPageSize = 10
const recommendationCards = ref([])
let conversationStatusTimer = null
let runProgressTimer = null
let exposureObserver = null
let pageUnmounted = false
let profileRevision = 0
function captureProfile() {
  const revision = profileRevision
  return () => !pageUnmounted && profileRevision === revision
}

const recommendations = computed(() => state.board.value?.recommendations?.slice(0, 5) || [])
const selectedItem = computed(() => recommendations.value[selectedIndex.value] || null)
const heroImage = computed(() => selectedItem.value?.backdrop_path || selectedItem.value?.poster_path || '')
const agentName = computed(() => state.agentDisplayName.value || '克里斯蒂娜')
const criticUnreadCount = computed(() => Number(state.conversationStatus.value?.unread_count || 0))
const archiveEntries = computed(() => state.overview.value?.archive?.entries || [])
const positiveTags = computed(() => cleanTags(state.profile.value?.tags))
const negativeTags = computed(() => cleanTags(state.profile.value?.negative_tags))

function selectItem(index) {
  selectedIndex.value = Math.max(0, Math.min(index, recommendations.value.length - 1))
  const item = selectedItem.value
  if (item) void state.recordRecommendationDetailOpened(item.candidate_id)
}
function switchView() {
  viewMode.value = viewMode.value === 'discovery' ? 'detail' : 'discovery'
  if (viewMode.value === 'discovery') activeTab.value = 'board'
  void nextTick(() => { if (contentPane.value) contentPane.value.scrollTop = 0 })
}
function openWorkbench(tab = 'board') {
  viewMode.value = 'detail'
  activeTab.value = tab
  void nextTick(() => { if (contentPane.value) contentPane.value.scrollTop = 0 })
  if (tab === 'board' && selectedItem.value) void state.recordRecommendationDetailOpened(selectedItem.value.candidate_id)
}
function openEvidenceComment(judgment) {
  if (!selectedItem.value?.analysis_id) return
  selectedAnalysisItem.value = selectedItem.value
  openAnalysisComment(judgment)
}
function discussSelected() {
  const item = selectedItem.value
  criticContext.value = item ? '聊聊《' + item.title + '》，为什么把它排在第 ' + (item.rank || selectedIndex.value + 1) + ' 名？' : ''
  criticDialog.value = true
}
function handleFilmstripKey(event) {
  if (viewMode.value !== 'discovery' || !recommendations.value.length || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  if ([analysisDialog, commentDialog, criticDialog, pendingDialog, moreMenu].some(dialog => dialog.value)) return
  if (event.isComposing || event.target?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="dialog"], [role="menu"], [role="combobox"], [role="slider"], [role="listbox"], [role="spinbutton"]')) return
  if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return
  event.preventDefault()
  selectItem((selectedIndex.value + (event.key === 'ArrowRight' ? 1 : -1) + recommendations.value.length) % recommendations.value.length)
  void nextTick(() => {
    const card = recommendationCards.value[selectedIndex.value]
    if (pageUnmounted) return
    if (event.target?.closest?.('.ar-filmstrip')) card?.querySelector?.('button')?.focus({ preventScroll: true })
    if (card?.scrollIntoView) card.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  })
}

const detailStats = computed(() => [
  { label: '榜单条目', value: recommendations.value.length, suffix: '部', icon: 'mdi-format-list-numbered' },
  { label: '画像样本', value: state.profile.value?.playback_count || 0, suffix: '条', icon: 'mdi-account-heart-outline' },
  { label: '忽略归档', value: archiveEntries.value.length, suffix: '部', icon: 'mdi-archive-outline' },
])
const tabs = [
  { key: 'board', title: '推荐榜单', icon: 'mdi-format-list-numbered' },
  { key: 'profile', title: '用户画像', icon: 'mdi-account-heart-outline' },
  { key: 'archive', title: '忽略归档', icon: 'mdi-archive-outline' },
  { key: 'history', title: '运行历史', icon: 'mdi-history' },
  { key: 'board-history', title: '历史榜单', icon: 'mdi-view-list-outline' },
]

async function initialize() {
  try {
    await state.loadOptions()
    if (pageUnmounted) return
    initialized.value = true
    const current = captureProfile()
    if (state.selectedProfileId.value) {
      await Promise.all([
        state.loadProfileData(),
        state.loadRunProgress(),
        state.loadPendingCenter(),
        state.loadConversationStatus(),
      ])
      if (!current()) return
      const progress = state.runProgress.value
      if (!progress?.active && progress?.run_id && state.board.value?.run_id !== progress.run_id) {
        await state.loadProfileData(state.selectedProfileId.value, { force: true })
      }
    }
  } catch (_) {
    // 共享状态承载错误。
  } finally {
    if (!pageUnmounted) initialized.value = true
    scheduleConversationStatusPoll()
    scheduleRunProgressPoll(1000, true)
  }
}

function stopConversationStatusPoll() {
  if (conversationStatusTimer !== null) window.clearTimeout(conversationStatusTimer)
  conversationStatusTimer = null
}

function scheduleConversationStatusPoll() {
  stopConversationStatusPoll()
  if (pageUnmounted || !initialized.value || !state.selectedProfileId.value) return
  const delay = state.conversationStatus.value?.has_pending ? 2000 : 15000
  conversationStatusTimer = window.setTimeout(pollConversationStatus, delay)
}

async function pollConversationStatus() {
  stopConversationStatusPoll()
  const current = captureProfile()
  try { await state.loadConversationStatus() } catch (_) { /* 轻量状态错误不打断主页面。 */ }
  if (current()) scheduleConversationStatusPoll()
}

function stopRunProgressPoll() {
  if (runProgressTimer !== null) window.clearTimeout(runProgressTimer)
  runProgressTimer = null
}

function scheduleRunProgressPoll(delay = 1000, force = false) {
  stopRunProgressPoll()
  if (
    pageUnmounted
    || !initialized.value
    || !state.selectedProfileId.value
    || (!force && !state.runProgress.value?.active)
  ) return
  runProgressTimer = window.setTimeout(pollRunProgress, delay)
}

async function pollRunProgress() {
  stopRunProgressPoll()
  const profileId = state.selectedProfileId.value
  const current = captureProfile()
  const wasActive = Boolean(state.runProgress.value?.active)
  try {
    const progress = await state.loadRunProgress(profileId)
    if (!current() || !progress) return
    if (wasActive && !progress?.active && state.selectedProfileId.value === profileId) {
      await state.loadProfileData(profileId, { force: true })
      if (!current()) return
      if (activeTab.value === 'history') await state.loadHistory(historyPage.value, historyPageSize)
      if (activeTab.value === 'board-history') await state.loadBoardHistory(boardHistoryPage.value, boardHistoryPageSize)
      if (!current()) return
      const completed = ['success', 'recommendation_incomplete', 'recommendation_degraded'].includes(progress?.status)
      snackbar.value = {
        show: true,
        message: progress?.message || (completed ? '榜单生成已完成' : '榜单生成未完成'),
        color: completed ? 'success' : 'error',
      }
    }
  } catch (_) {
    if (current()) scheduleRunProgressPoll(2000, true)
    return
  }
  scheduleRunProgressPoll()
}

async function refreshPageData() {
  if (pageRefreshing.value) return
  const current = captureProfile()
  pageRefreshing.value = true
  const profileId = state.selectedProfileId.value
  try {
    await state.loadOptions({ force: true })
    if (!current() || state.selectedProfileId.value !== profileId) return
    if (profileId) {
      await Promise.all([
        state.loadProfileData(profileId, { force: true }),
        state.loadRunProgress(profileId),
        state.loadPendingCenter(),
        state.loadConversationStatus(),
      ])
      if (!current() || state.selectedProfileId.value !== profileId) return
      if (activeTab.value === 'history') await state.loadHistory(historyPage.value, historyPageSize)
      if (activeTab.value === 'board-history') await state.loadBoardHistory(boardHistoryPage.value, boardHistoryPageSize)
    }
    if (!current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: '页面数据已刷新', color: 'success' }
    scheduleRunProgressPoll()
  } catch (error) {
    if (isApiRequestCancellation(error) || !current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: error?.message || '页面数据刷新失败', color: 'error' }
  } finally {
    pageRefreshing.value = false
  }
}

async function handleRefresh() {
  if (state.isRunning.value || state.loading.action || !state.selectedProfileId.value) return
  const profileId = state.selectedProfileId.value
  const current = captureProfile()
  try {
    const result = await state.refresh()
    if (!result || !current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = {
      show: true,
      message: result?.message || '榜单生成已开始',
      color: 'success',
    }
    scheduleRunProgressPoll(250)
  } catch (error) {
    if (isApiRequestCancellation(error) || !current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: error?.message || '榜单生成启动失败', color: 'error' }
  }
}

async function runAction(action, successMessage) {
  if (pageUnmounted || state.loading.action) return false
  const current = captureProfile()
  try {
    const result = await action()
    if (!result || !current()) return false
    snackbar.value = { show: true, message: result?.message || successMessage, color: 'success' }
    return true
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return false
    snackbar.value = { show: true, message: error?.message || '操作失败', color: 'error' }
  }
}

async function changeHistoryPage(page) {
  historyPage.value = page
  try { await state.loadHistory(page, historyPageSize) } catch (_) { /* 错误已保存 */ }
}

async function changeBoardHistoryPage(page) {
  boardHistoryPage.value = page
  try { await state.loadBoardHistory(page, boardHistoryPageSize) } catch (_) { /* 错误已保存 */ }
}

function openAnalysis(item) {
  void state.recordRecommendationDetailOpened(item?.candidate_id)
  selectedAnalysisItem.value = item
  selectedJudgment.value = null
  analysisDialog.value = true
}

function stopExposureObserver() {
  if (exposureObserver) exposureObserver.disconnect()
  exposureObserver = null
}

async function observeRecommendationExposure() {
  await nextTick()
  stopExposureObserver()
  if (pageUnmounted || (viewMode.value !== 'discovery' && activeTab.value !== 'board') || !recommendations.value.length) return
  const current = captureProfile()
  const runId = state.board.value?.run_id
  const revision = state.board.value?.revision
  const candidateIds = recommendations.value.map(item => item.candidate_id).filter(Boolean)
  if (!candidateIds.length) return
  function reportExposure() {
    if (!current() || state.board.value?.run_id !== runId || state.board.value?.revision !== revision) return
    if (viewMode.value !== 'discovery' && activeTab.value !== 'board') return
    void state.recordBoardExposure(candidateIds).catch(() => { /* 共享状态记录曝光失败，浏览不受影响。 */ })
  }
  if (typeof window === 'undefined' || typeof window.IntersectionObserver !== 'function') {
    reportExposure()
    return
  }
  const observer = new window.IntersectionObserver(entries => {
    if (observer !== exposureObserver) return
    if (!entries.some(entry => entry.isIntersecting && entry.intersectionRatio >= 0.25)) return
    stopExposureObserver()
    reportExposure()
  }, { threshold: [0.25] })
  exposureObserver = observer
  recommendationCards.value.filter(Boolean).forEach(element => observer.observe(element))
}

function openAnalysisComment(judgment) {
  selectedJudgment.value = judgment
  commentDialog.value = true
}

async function refreshPending() {
  try { await state.loadPendingCenter() } catch (_) { /* 待处理面板提供重试。 */ }
}

function showFeedbackResult(message) {
  snackbar.value = { show: true, message, color: 'success' }
}

watch(state.selectedProfileId, async (value, oldValue) => {
  if (!initialized.value || !value || value === oldValue) return
  const current = captureProfile()
  const reads = [state.loadProfileData(value), state.loadRunProgress(value), state.loadPendingCenter(), state.loadConversationStatus()]
  if (activeTab.value === 'history') reads.push(changeHistoryPage(1))
  if (activeTab.value === 'board-history') reads.push(changeBoardHistoryPage(1))
  await Promise.allSettled(reads)
  if (!current()) return
  scheduleConversationStatusPoll()
  scheduleRunProgressPoll(1000, true)
})

watch(activeTab, async value => {
  if (value === 'history') await changeHistoryPage(1)
  if (value === 'board-history') await changeBoardHistoryPage(1)
})
watch(viewMode, () => { void observeRecommendationExposure() })

watch(
  () => `${activeTab.value}:${state.board.value?.run_id || ''}:${state.board.value?.revision || 0}:${recommendations.value.length}`,
  () => { void observeRecommendationExposure() },
  { immediate: true },
)

watch(() => recommendations.value.length, length => {
  selectedIndex.value = Math.max(0, Math.min(selectedIndex.value, length - 1))
}, { flush: 'sync' })
watch(state.selectedProfileId, () => {
  profileRevision += 1
  stopExposureObserver()
  stopRunProgressPoll()
  stopConversationStatusPoll()
  historyPage.value = 1
  boardHistoryPage.value = 1
  snackbar.value.show = false
  selectedIndex.value = 0
  analysisRequests.clear()
  focusedAnalysis.value = null
  analysisError.value = null
  analysisLoading.value = false
  selectedAnalysisItem.value = null
  selectedJudgment.value = null
  criticContext.value = ''
  for (const dialog of [analysisDialog, commentDialog, criticDialog, pendingDialog]) dialog.value = false
}, { flush: 'sync' })
watch(() => props.surface, value => {
  viewMode.value = value === 'discovery' ? 'discovery' : 'detail'
})
watch(
  () => [state.selectedProfileId.value, state.board.value?.run_id, selectedItem.value?.candidate_id, selectedItem.value?.analysis_id, analysisRetry.value],
  async ([profileId, runId, candidateId, analysisId], _old, onCleanup) => {
    let current = true
    onCleanup(() => { current = false })
    focusedAnalysis.value = null
    analysisError.value = null
    analysisLoading.value = false
    if (!profileId || !candidateId || !analysisId || pageUnmounted) return
    const key = JSON.stringify([profileId, runId, candidateId, analysisId])
    analysisLoading.value = true
    try {
      if (!analysisRequests.has(key)) {
        const request = state.loadAnalysis(candidateId, analysisId).catch(error => {
          if (analysisRequests.get(key) === request) analysisRequests.delete(key)
          throw error
        })
        analysisRequests.set(key, request)
        if (analysisRequests.size > 10) analysisRequests.delete(analysisRequests.keys().next().value)
      }
      const result = await analysisRequests.get(key)
      if (!current || pageUnmounted || state.selectedProfileId.value !== profileId) return
      focusedAnalysis.value = result
      if (!result) analysisRequests.delete(key)
    } catch (error) {
      if (!current || pageUnmounted || state.selectedProfileId.value !== profileId) return
      if (!isApiRequestCancellation(error)) analysisError.value = error
    } finally {
      if (current && !pageUnmounted) analysisLoading.value = false
    }
  },
  { immediate: true },
)
function retryFocusedAnalysis() {
  const item = selectedItem.value
  analysisRequests.delete(JSON.stringify([state.selectedProfileId.value, state.board.value?.run_id, item?.candidate_id, item?.analysis_id]))
  analysisRetry.value += 1
}

onMounted(() => {
  emit('layout', { maxWidth: '84rem' })
  pageUnmounted = false
  initialize()
})
onBeforeUnmount(() => {
  pageUnmounted = true
  analysisRequests.clear()
  stopConversationStatusPoll()
  stopRunProgressPoll()
  stopExposureObserver()
})
function handleBack() {
  for (const dialog of [commentDialog, criticDialog, analysisDialog, pendingDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
defineExpose({ handleBack })
</script>

<template>
  <div class="ar-page" :class="{ 'ar-page--app': !showClose }" @keydown="handleFilmstripKey">
    <VToolbar density="comfortable" height="64" class="ar-page__toolbar">
      <VIcon icon="mdi-brain" size="20" class="ms-3 me-2 ar-page__icon" />
      <div class="ar-page__heading">
        <div class="ar-page__title">Agent榜单中心</div>
      </div>
      <VChip v-if="state.selectedProfileId.value" size="small" variant="tonal" class="ar-page__profile-pill">{{ state.selectedIdentity.value?.username || state.selectedProfileId.value }}</VChip>
      <VSpacer />
      <VBtn variant="tonal" size="small" class="ar-page__view-switch" :aria-label="viewMode === 'discovery' ? '切换到双栏工作台视图' : '切换到影院发现视图'" @click="switchView">{{ viewMode === 'discovery' ? '工作台视图' : '影院视图' }}</VBtn>
      <div class="ar-page__toolbar-actions">
        <VBadge :content="criticUnreadCount > 99 ? '99+' : criticUnreadCount" :model-value="!criticDialog && criticUnreadCount > 0" color="error" class="ar-page__critic-badge">
          <VBtn class="ar-page__icon-btn" icon="mdi-forum-outline" variant="text" size="40" :title="'对话 · ' + agentName" :aria-label="criticUnreadCount > 0 ? '打开 ' + agentName + '，' + criticUnreadCount + ' 条未读回复' : '打开 ' + agentName" @click="criticDialog = true" />
        </VBadge>
        <VBadge :content="(state.pendingCenter.value?.total || 0) > 99 ? '99+' : (state.pendingCenter.value?.total || 0)" :model-value="Boolean(state.pendingCenter.value?.total)" color="warning" class="ar-page__pending-badge">
          <VBtn class="ar-page__icon-btn" icon="mdi-inbox-outline" variant="text" size="40" title="待处理" :aria-label="'打开待处理中心，' + (state.pendingCenter.value?.total || 0) + ' 项待处理'" @click="pendingDialog = true" />
        </VBadge>
        <VMenu v-model="moreMenu" location="bottom end" max-width="calc(100vw - 24px)">
          <template #activator="{ props: menuProps }">
            <VBtn class="ar-page__icon-btn" v-bind="menuProps" icon="mdi-dots-horizontal" variant="text" size="40" title="更多" aria-label="更多操作" />
          </template>
          <VList density="compact" min-width="240" aria-label="榜单更多操作">
            <VListItem prepend-icon="mdi-refresh" title="刷新页面数据" :disabled="pageRefreshing" @click="refreshPageData" />
            <VListItem prepend-icon="mdi-auto-fix" title="生成新榜单" :disabled="state.isRunning.value || Boolean(state.loading.action) || !state.selectedProfileId.value" @click="handleRefresh" />
            <VMenu v-if="state.identities.value.length > 1" location="bottom start" max-width="calc(100vw - 24px)">
              <template #activator="{ props: profileMenuProps }">
                <VListItem v-bind="profileMenuProps" prepend-icon="mdi-account-switch-outline" :title="'切换画像 · ' + (state.selectedIdentity.value?.username || '当前用户')" append-icon="mdi-chevron-down" />
              </template>
              <VList density="compact" aria-label="切换 Emby 画像身份">
                <VListItem v-for="identity in state.identityOptions.value" :key="identity.value" :title="identity.title" :active="identity.value === state.selectedProfileId.value" @click="state.selectedProfileId.value = identity.value" />
              </VList>
            </VMenu>
            <VListItem v-if="props.show_switch" prepend-icon="mdi-cog-outline" title="插件设置" @click="emit('switch', state.options.value?.config || {})" />
          </VList>
        </VMenu>
        <VBtn class="ar-page__icon-btn" v-if="showClose" icon="mdi-close" variant="text" size="40" title="关闭" aria-label="关闭详情" @click="emit('close')" />
      </div>
    </VToolbar>
    <div class="ar-progress-slot"><VProgressLinear v-if="pageRefreshing || state.loading.data" indeterminate color="primary" height="2" /></div>
    <VDivider />

    <div v-if="viewMode === 'detail' || state.runProgress.value?.active" class="ar-page__summary-bar">
      <div v-for="stat in detailStats" :key="stat.label" class="ar-page__stat">
        <VIcon :icon="stat.icon" color="primary" size="20" />
        <div>
          <div class="ar-page__stat-value">{{ stat.value }}<span>{{ stat.suffix }}</span></div>
          <div class="ar-page__stat-label">{{ stat.label }}</div>
        </div>
      </div>
      <div
        v-if="state.runProgress.value?.active"
        class="ar-page__progress"
        :class="{ 'ar-page__progress--agent': state.runProgress.value?.agent_active }"
        aria-live="polite"
      >
        <VProgressCircular indeterminate color="primary" size="22" width="2" />
        <div class="ar-page__progress-copy">
          <div class="ar-page__progress-title">{{ agentName }}</div>
          <div class="ar-page__progress-message">{{ state.runProgress.value?.message || '正在生成榜单' }}</div>
        </div>
      </div>
      <VChip
        v-if="state.isRunning.value"
        color="primary"
        variant="tonal"
        size="small"
        prepend-icon="mdi-loading"
        class="ar-page__runtime-chip"
      >
        {{ state.runProgress.value?.stage_index ? `${state.runProgress.value.stage_index}/${state.runProgress.value.stage_total}` : '准备中' }}
      </VChip>
    </div>

    <div class="ar-page__workspace" :class="{ 'ar-page__workspace--discovery': viewMode === 'discovery' }">
    <nav class="ar-page__tabs" v-if="viewMode === 'detail'" aria-label="详情视图">
      <VList density="compact" nav class="ar-page__tab-list">
      <VListItem
        v-for="tab in tabs"
        :key="tab.key"
        :active="activeTab === tab.key"
        color="primary"
        rounded="lg"
        class="ar-page__tab"
        :aria-current="activeTab === tab.key ? 'page' : undefined"
        @click="activeTab = tab.key"
      >
        <template #prepend><VIcon :icon="tab.icon" size="18" /></template>
        <VListItemTitle>{{ tab.title }}</VListItemTitle>
      </VListItem>
      </VList>
    </nav>

    <div ref="contentPane" class="ar-page__content">
      <VAlert density="compact" v-if="state.error.value" type="error" variant="tonal" class="mb-3">
        {{ state.error.value.message }}
        <template #append><VBtn size="small" variant="text" :loading="pageRefreshing" @click="refreshPageData">重试读取</VBtn></template>
      </VAlert>
      <VSkeletonLoader class="ar-page__skeleton" v-if="state.loading.data && !recommendations.length" type="list-item-avatar-three-line@5" />

      <template v-else>
        <section v-show="viewMode === 'discovery' || activeTab === 'board'" class="ar-page__pane">
          <div class="ar-page__section-head">
            <div>
              <div class="ar-page__section-title">{{ viewMode === 'discovery' ? '今日私人影院' : '个性推荐榜单' }}</div>
              <div class="ar-page__section-desc">{{ viewMode === 'discovery' ? '从你的口味出发，挑一部值得看的作品。' : '选一部作品，展开它的推荐依据。' }}</div>
            </div>
            <VChip size="small" variant="tonal">{{ recommendations.length }} 部</VChip>
          </div>
          <VEmptyState class="ar-page__empty" v-if="!recommendations.length" icon="mdi-format-list-numbered" title="推荐榜单尚未生成" text="在更多菜单中生成新榜单，开始本轮策展。" />
          <div v-else :class="viewMode === 'discovery' ? 'ar-cinema' : 'ar-master-detail'">
            <div v-if="viewMode === 'detail'" class="ar-page__ranking" role="group" aria-label="推荐选片">
              <article v-for="(item, index) in recommendations" ref="recommendationCards" :key="item.candidate_id" class="ar-page__rank-item" :class="{ 'ar-page__rank-item--selected': selectedIndex === index }">
                <button type="button" class="ar-page__pick" :aria-pressed="selectedIndex === index" :aria-label="'选择第 ' + (index + 1) + ' 名 ' + item.title" @click="selectItem(index)">
                  <span class="ar-page__poster">
                    <VImg width="100%" height="100%" v-if="item.poster_path" :src="item.poster_path" :alt="item.title + ' 海报'" cover><template #error><div class="ar-page__poster-error"><VIcon icon="mdi-image-off-outline" size="24" /></div></template></VImg>
                    <VIcon v-else icon="mdi-image-off-outline" size="24" />
                    <span class="ar-page__poster-rank">{{ String(index + 1).padStart(2, '0') }}</span>
                  </span>
                  <span class="ar-page__rank-main">
                    <strong class="ar-page__media-title">{{ item.title }}</strong>
                    <span class="ar-page__meta-row">
                      <VChip v-if="item.in_library" size="x-small" variant="tonal">已入库</VChip>
                      <VChip v-if="item.in_library == null" size="x-small" variant="tonal">库状态未知</VChip>
                      <VChip v-if="item.subscribed" size="x-small" variant="tonal">已订阅</VChip>
                      <VChip v-if="item.in_library && item.watch_status === 'unwatched'" size="x-small" variant="tonal">未观看</VChip>
                      <VChip v-if="item.watch_status === 'partial'" size="x-small" variant="tonal">部分观看</VChip>
                    </span>
                    <span class="ar-page__preview">{{ item.reason || item.summary }}</span>
                  </span>
                  <strong class="ar-page__pick-score">{{ fitScoreText(item) }}</strong>
                </button>
              </article>
            </div>
            <article v-if="selectedItem" class="ar-page__inspector" :class="{ 'ar-page__inspector--cinema ar-cinema__stage': viewMode === 'discovery' }">
              <div class="ar-page__hero">
                <template v-if="viewMode === 'discovery'">
                  <VImg width="100%" height="100%" v-if="heroImage" :key="heroImage" :src="heroImage" :alt="selectedItem.title + ' 剧照'" position="50% 22%" cover class="ar-cinema__backdrop"><template #error><div class="ar-page__image-fallback" /></template></VImg>
                  <div class="ar-cinema__scrim" aria-hidden="true" />
                </template>
                <VImg width="100%" height="100%" v-if="viewMode === 'detail' && heroImage" :key="heroImage" :src="heroImage" :alt="selectedItem.title + ' 剧照'" position="50% 22%" cover class="ar-page__hero-backdrop"><template #error><div class="ar-page__image-fallback" /></template></VImg>
                <div v-if="viewMode === 'detail'" class="ar-page__hero-scrim" aria-hidden="true" />
                <div class="ar-page__hero-feature">
                  <div class="ar-page__feature-poster">
                    <VImg v-if="selectedItem.poster_path" :key="selectedItem.poster_path" :src="selectedItem.poster_path" :alt="selectedItem.title + ' 海报'" position="50% 22%" width="100%" height="100%" cover class="ar-page__feature-image"><template #error><div class="ar-page__poster-error"><VIcon icon="mdi-image-off-outline" size="32" /></div></template></VImg>
                    <VIcon v-else icon="mdi-movie-open-outline" size="32" />
                    <span class="ar-page__poster-rank">#{{ String(selectedItem.rank || selectedIndex + 1).padStart(2, '0') }}</span>
                  </div>
                  <div class="ar-page__hero-head">
                    <h2>{{ selectedItem.title }}</h2>
                    <div class="ar-page__hero-meta">{{ selectedItem.year || '年份未知' }} · {{ mediaTypeLabel(selectedItem.media_type) }}<span v-for="tag in cleanTags(selectedItem.match_tags)" :key="tag"> · {{ tag }}</span></div>
                    <div class="ar-page__hero-badges">
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.in_library" size="x-small" variant="tonal">已入库</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.in_library == null" size="x-small" variant="tonal">库状态未知</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.subscribed" size="x-small" variant="tonal">已订阅</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.watch_status === 'partial'" size="x-small" variant="tonal">部分观看</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.watch_status === 'unwatched'" size="x-small" variant="tonal">未观看</VChip>
                    </div>
                  </div>
                  <div class="ar-page__hero-content">
                    <div class="ar-page__curator">
                      <div class="ar-page__curator-body">
                        <div class="ar-page__curator-head"><strong>{{ agentName }} · 本轮策展评语</strong><VBtn variant="text" size="small" class="ar-page__discuss" @click="discussSelected">聊聊这部</VBtn></div>
                        <div class="ar-page__curator-copy"><span class="ar-page__copy-label">推荐：</span><span class="ar-page__copy-text ar-page__copy-text--reason">{{ selectedItem.reason || selectedItem.summary || '等待 Agent 补充推荐理由' }}</span></div>
                      </div>
                    </div>
                    <div class="ar-page__intro"><span class="ar-page__copy-label">简介：</span><span class="ar-page__copy-text ar-page__copy-text--intro">{{ selectedItem.summary || '暂无简介' }}</span></div>
                    <div class="ar-page__rank-actions">
                      <div v-if="viewMode === 'detail'" class="ar-page__analysis-score">
                        <VBtn icon="mdi-text-box-search-outline" variant="text" size="small" :aria-label="'查看 ' + selectedItem.title + ' 的 Agent 分析'" :disabled="!selectedItem.analysis_id" @click="openAnalysis(selectedItem)" />
                        <VChip size="x-small" variant="outlined" class="ar-page__fit-score">{{ fitScoreText(selectedItem) }}</VChip>
                      </div>
                      <RecommendationActions
                        :item="selectedItem"
                        :loading-action="state.loading.action"
                        :native-subscribe="nativeSubscribe"
                        size="small"
                        @like="candidateId => runAction(() => state.reactToRecommendation('like', candidateId), '已记录点赞')"
                        @dislike="candidateId => runAction(() => state.reactToRecommendation('dislike', candidateId), '已记录点踩')"
                        @subscribe="candidateId => runAction(() => state.subscribe(candidateId), '订阅操作已完成')"
                        @native-subscribe-opened="candidateId => runAction(() => state.recordNativeDrawerOpened(candidateId), '已打开订阅设置')"
                        @archive="candidateId => runAction(() => state.archive(candidateId), '已忽略推荐')"
                      />
                    </div>
                  </div>
                </div>
              </div>
              <RecommendationEvidence v-if="viewMode === 'detail'" :analysis="focusedAnalysis" :item="selectedItem" :score-text="fitScoreText(selectedItem)" :agent-name="agentName" :loading="analysisLoading" :error="analysisError" @comment="openEvidenceComment" @retry="retryFocusedAnalysis" />
            </article>
            <RecommendationEvidence v-if="viewMode === 'discovery' && selectedItem" compact :analysis="focusedAnalysis" :item="selectedItem" :score-text="fitScoreText(selectedItem)" :agent-name="agentName" :loading="analysisLoading" :error="analysisError" class="ar-cinema__pod" @comment="openEvidenceComment" @retry="retryFocusedAnalysis" @detail="openWorkbench('board')" />
            <div v-if="viewMode === 'discovery'" class="ar-filmstrip" role="group" aria-label="本轮精选前 5 名，方向键可切换">
              <article v-for="(item, index) in recommendations" ref="recommendationCards" :key="item.candidate_id" class="ar-filmstrip__card" :class="{ 'ar-filmstrip__card--selected': selectedIndex === index }">
                <button type="button" :aria-pressed="selectedIndex === index" :aria-label="'选择 ' + item.title" @click="selectItem(index)">
                  <span class="ar-filmstrip__thumb">
                    <VImg width="100%" height="100%" v-if="item.backdrop_path || item.poster_path" :src="item.backdrop_path || item.poster_path" :alt="item.title + ' 剧照'" position="50% 22%" cover class="ar-filmstrip__image"><template #error><div class="ar-page__image-fallback" /></template></VImg>
                    <span class="ar-filmstrip__rank">{{ String(index + 1).padStart(2, '0') }}</span><span class="ar-filmstrip__score">{{ fitScoreText(item) }}</span>
                  </span>
                  <span class="ar-filmstrip__info"><strong>{{ item.title }}</strong><small>{{ cleanTags(item.match_tags || []).slice(0, 2).join(' · ') || mediaTypeLabel(item.media_type) }}</small></span>
                </button>
              </article>
            </div>
          </div>
          <div v-if="viewMode === 'discovery'" class="ar-taste-ribbon">
            <strong>你的口味 DNA</strong>
            <div class="ar-taste-ribbon__tags"><VChip v-for="tag in positiveTags.slice(0, 5)" :key="'positive-' + tag" size="small" variant="tonal">{{ tag }}</VChip><VChip v-for="tag in negativeTags.slice(0, 3)" :key="'negative-' + tag" size="small" variant="outlined">避雷：{{ tag }}</VChip><span v-if="!positiveTags.length && !negativeTags.length">尚无画像标签</span></div>
            <VBtn variant="tonal" size="small" append-icon="mdi-arrow-right" @click="openWorkbench('profile')">调整画像标签</VBtn>
          </div>
        </section>
        <ProfilePanel
          v-show="viewMode === 'detail' && activeTab === 'profile'" :key="state.selectedProfileId.value"
          :state="state" :recommendations="recommendations" :positive-tags="positiveTags"
          :negative-tags="negativeTags" :run-action="runAction"
        />
        <ArchivePanel
          v-show="viewMode === 'detail' && activeTab === 'archive'"
          :state="state" :archive-entries="archiveEntries" :run-action="runAction"
        />
        <RunHistoryPanel
          v-show="viewMode === 'detail' && activeTab === 'history'" :key="'runs:' + state.selectedProfileId.value"
          :state="state" :page="historyPage" :page-size="historyPageSize" @change="changeHistoryPage"
        />
        <BoardHistoryPanel
          v-show="viewMode === 'detail' && activeTab === 'board-history'" :key="'boards:' + state.selectedProfileId.value"
          :state="state" :page="boardHistoryPage" :page-size="boardHistoryPageSize" @change="changeBoardHistoryPage"
        />
      </template>
    </div>

    </div>

    <AgentAnalysisDialog v-model="analysisDialog" :state="state" :item="selectedAnalysisItem" @comment="openAnalysisComment" />
    <FeedbackCommentDialog
      v-model="commentDialog"
      :state="state"
      :item="selectedAnalysisItem"
      :judgment="selectedJudgment"
      @submitted="showFeedbackResult('评论已记录，Agent 将异步重新理解')"
    />
    <CriticChatDialog :key="'chat:' + state.selectedProfileId.value" v-model="criticDialog" :state="state" :initial-message="criticContext" @pending-change="refreshPending" />
    <PendingConfirmations :key="'pending:' + state.selectedProfileId.value" v-model="pendingDialog" :state="state" @changed="showFeedbackResult('待处理项目已更新')" />

    <VSnackbar v-model="snackbar.show" :color="snackbar.color">{{ snackbar.message }}</VSnackbar>
  </div>
</template>

<style scoped>
.ar-page { width: 100%; max-width: none; box-sizing: border-box; height: min(900px, calc(100dvh - 16px)); display: flex; flex-direction: column; overflow: hidden; background: transparent; container: ar-page / inline-size; }
.ar-page .ar-page__toolbar.ar-page__toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; background: transparent; }
.ar-page .ar-page__icon-btn { min-width: 40px; min-height: 40px; width: 40px; height: 40px; flex: 0 0 40px; }
.ar-page .ar-progress-slot { flex: 0 0 2px; height: 2px; overflow: hidden; }
.ar-page .ar-page__empty.ar-page__empty, .ar-page .ar-page__skeleton.ar-page__skeleton { background: transparent; }
.ar-page__icon { flex: 0 0 auto; }
.ar-page__heading { flex: 0 1 auto; min-width: 0; }
.ar-page__title { color: rgb(var(--v-theme-on-surface)); font-size: 18px; font-weight: 600; line-height: 24px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-page__toolbar-actions { display: flex; flex: 0 0 auto; flex-wrap: nowrap; align-items: center; gap: 4px; }
.ar-page .ar-page__profile-pill { max-width: 160px; flex: 0 1 auto; overflow: hidden; }
.ar-page .ar-page__view-switch { flex: 0 0 auto; }
.ar-page__summary-bar { flex: 0 0 auto; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px 14px; background: transparent; }
.ar-page__stat { min-width: 0; display: flex; align-items: center; gap: 8px; padding: 0 14px; border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-page__stat-value { font-size: 16px; font-weight: 700; font-variant-numeric: tabular-nums; }
.ar-page__stat-value span { margin-left: 3px; font-size: 10px; opacity: .65; }
.ar-page__stat-label { font-size: 10px; opacity: .65; }
.ar-page__progress { display: flex; flex: 1 1 190px; align-items: center; gap: 8px; padding: 4px 10px; }
.ar-page__progress-copy { min-width: 0; }
.ar-page__progress-title { font-size: 11px; font-weight: 600; }
.ar-page__progress-message { font-size: 12px; overflow-wrap: anywhere; }
.ar-page__runtime-chip { flex: 0 0 auto; }
.ar-page__workspace { display: grid; grid-template-columns: 160px minmax(0, 1fr); flex: 1 1 0; min-height: 0; }
.ar-page__workspace--discovery { grid-template-columns: minmax(0, 1fr); }
.ar-page__tabs { min-height: 0; overflow-y: auto; border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); background: transparent; scrollbar-width: none; }
.ar-page__tabs::-webkit-scrollbar { display: none; }
.ar-page .ar-page__tab-list { display: flex; flex-direction: column; gap: 4px; padding: 10px 8px; background: transparent; }
.ar-page .ar-page__tab { flex: 0 0 auto; min-width: 112px; min-height: 40px; margin: 0; padding-inline: 10px; font-size: 13px; }
.ar-page__content { min-width: 0; min-height: 0; overflow-y: auto; padding: 16px; background: transparent; scrollbar-width: none; overscroll-behavior: contain; }
.ar-page__content::-webkit-scrollbar { display: none; }
.ar-page__pane { min-height: 100%; }
.ar-page :deep(.ar-page__empty.ar-page__empty) { background: transparent; }
:deep(.ar-page__section-head) { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 12px; }
:deep(.ar-page__section-title) { font-size: 15px; font-weight: 600; }
:deep(.ar-page__section-desc) { margin-top: 3px; font-size: 12px; line-height: 1.5; opacity: .65; }
.ar-master-detail { display: grid; grid-template-columns: minmax(0, .38fr) minmax(0, .62fr); align-items: start; gap: 16px; }
.ar-page__ranking, :deep(.ar-page__archive-list) { display: flex; flex-direction: column; gap: 8px; }
.ar-page__rank-item { min-width: 0; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 12px; background: rgba(var(--v-theme-on-surface), .035); backdrop-filter: blur(12px); transition: border-color .18s, background .18s, box-shadow .18s; }
.ar-page__rank-item:hover, .ar-page__rank-item--selected { border-color: rgba(var(--v-theme-primary), .58); background: rgba(var(--v-theme-primary), .09); box-shadow: 0 4px 16px rgba(var(--v-theme-primary), .14); }
.ar-page__pick { display: grid; grid-template-columns: 50px minmax(0, 1fr) auto; gap: 10px; align-items: center; width: 100%; padding: 10px; color: inherit; font: inherit; text-align: left; cursor: pointer; border-radius: inherit; }
.ar-page__pick:focus-visible, .ar-filmstrip__card button:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: -3px; }
.ar-page__poster { position: relative; width: 50px; height: 75px; display: grid; place-items: center; overflow: hidden; border-radius: 7px; background: rgba(var(--v-theme-on-surface), .05); }
.ar-page__poster-error { width: 100%; height: 100%; display: grid; place-items: center; }
.ar-page__poster-rank { position: absolute; top: 3px; left: 3px; padding: 1px 5px; font-size: 10px; color: #fff; background: rgba(15, 12, 24, .85); border-radius: 4px; }
.ar-page__rank-main { min-width: 0; }
.ar-page__media-title { display: block; font-size: 13px; font-weight: 700; overflow-wrap: anywhere; }
.ar-page__meta-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; margin-top: 5px; font-size: 11px; }
.ar-page__preview { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; margin-top: 5px; font-size: 11px; line-height: 1.5; opacity: .7; }
.ar-page__pick-score { font-size: 16px; color: rgb(var(--v-theme-primary)); font-variant-numeric: tabular-nums; white-space: nowrap; }
.ar-page__inspector { min-width: 0; overflow: hidden; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 16px; background: rgba(var(--v-theme-on-surface), .035); backdrop-filter: blur(12px); }
.ar-page__hero { position: relative; isolation: isolate; overflow: hidden; min-height: 360px; display: flex; align-items: flex-end; padding: 24px; border-radius: 16px; box-shadow: inset 0 1px 0 rgba(255, 255, 255, .16); color: #fff; background: #141020; }
.ar-page .ar-page__hero-backdrop.ar-page__hero-backdrop, .ar-page .ar-cinema__backdrop.ar-cinema__backdrop { position: absolute; inset: 0; width: 100%; height: 100%; min-height: 100%; z-index: -2; border-radius: inherit; }
.ar-page__image-fallback { width: 100%; height: 100%; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); }
.ar-page__hero-scrim, .ar-cinema__scrim { position: absolute; inset: 0; z-index: -1; border-radius: inherit; background: linear-gradient(180deg, rgba(16, 12, 26, .16) 0%, rgba(16, 12, 26, .42) 44%, rgba(20, 16, 32, .92) 76%, #141020 100%), linear-gradient(90deg, rgba(16, 12, 26, .34), transparent 68%); }
.ar-page__hero-head, .ar-page__hero-content { position: relative; min-width: 0; }
.ar-page__hero-badges { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 9px; }
.ar-page__hero h2 { font-size: clamp(24px, 3vw, 38px); font-weight: 800; line-height: 1.25; overflow-wrap: anywhere; text-shadow: 0 2px 12px rgba(0, 0, 0, .5); }
.ar-page__hero-meta { overflow-wrap: anywhere; margin-top: 7px; color: rgba(255, 255, 255, .82); font-size: 12px; text-shadow: 0 1px 8px rgba(0, 0, 0, .5); }
.ar-page__copy-label { flex: 0 0 auto; white-space: nowrap; font-size: 11px; font-weight: 600; color: rgba(255, 255, 255, .74); }
.ar-page__copy-text,
.ar-page__copy-text--reason,
.ar-page__copy-text--intro { display: block; overflow: visible; -webkit-line-clamp: initial; min-width: 0; overflow-wrap: anywhere; white-space: pre-line; }
.ar-page__curator { display: flex; align-items: flex-start; gap: 10px; margin-top: 10px; padding: 2px 0 2px 12px; border: 0; border-left: 2.5px solid rgb(var(--v-theme-primary)); border-radius: 0; background: transparent; }
.ar-page__curator-body { min-width: 0; flex: 1 1 auto; display: flex; flex-direction: column; gap: 3px; }
.ar-page__curator-head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.ar-page__curator-head strong { flex: 0 1 auto; font-size: 11px; color: rgba(255, 255, 255, .74); overflow-wrap: anywhere; }
.ar-page__curator-copy { display: flex; align-items: baseline; gap: 4px; min-width: 0; font-size: 13px; line-height: 1.55; text-shadow: 0 1px 8px rgba(0, 0, 0, .55); overflow-wrap: anywhere; }
.ar-page__intro { display: flex; align-items: baseline; gap: 4px; margin-top: 8px; color: rgba(255, 255, 255, .82); font-size: 12px; line-height: 1.55; text-shadow: 0 1px 8px rgba(0, 0, 0, .55); overflow-wrap: anywhere; }
.ar-page .ar-page__discuss { flex: 0 0 auto; color: #ddd6fe; }
.ar-page__rank-actions { min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 16px; }
.ar-page__analysis-score { display: flex; flex: 0 0 auto; align-items: center; gap: 4px; }
.ar-page .ar-page__glass-chip.ar-page__glass-chip { color: rgba(255, 255, 255, .86); background: rgba(16, 13, 26, .48); border: 1px solid rgba(255, 255, 255, .1); }
.ar-page__fit-score { flex: 0 0 auto; }
.ar-page__rank-actions :deep(.ar-actions) { flex: 0 1 auto; justify-content: flex-start; color: #fff; }

.ar-cinema { display: grid; grid-template-columns: minmax(0, 1.9fr) minmax(310px, 390px); align-items: stretch; gap: 18px; height: auto; padding: 0; overflow: visible; background: transparent; box-shadow: none; }

.ar-page__inspector--cinema { min-width: 0; display: flex; border-radius: 18px; overflow: hidden; border: 1px solid rgba(255, 255, 255, .14); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .18), 0 18px 40px rgba(0, 0, 0, .28); }
.ar-page__inspector--cinema .ar-page__hero { width: 100%; min-height: clamp(430px, 50vh, 520px); padding: 26px 28px; border-radius: inherit; display: flex; align-items: flex-end; }
.ar-page .ar-cinema__pod.ar-cinema__pod { position: relative; align-self: stretch; min-width: 0; }
.ar-filmstrip { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; padding: 4px 0; overflow-x: auto; scrollbar-width: none; }
.ar-filmstrip::-webkit-scrollbar { display: none; }
.ar-filmstrip__card { min-width: 0; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 12px; overflow: hidden; background: rgba(var(--v-theme-on-surface), .04); backdrop-filter: blur(12px); transition: border-color .18s, box-shadow .18s, transform .18s; }
.ar-filmstrip__card--selected { border-color: rgba(var(--v-theme-primary), .85); box-shadow: 0 5px 20px rgba(var(--v-theme-primary), .24), inset 0 1px 0 rgba(255, 255, 255, .16); transform: translateY(-2px); }
.ar-filmstrip__card button { display: block; width: 100%; height: 100%; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.ar-filmstrip__thumb { position: relative; display: block; aspect-ratio: 16 / 9; isolation: isolate; overflow: hidden; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); }
.ar-page .ar-filmstrip__image.ar-filmstrip__image { position: absolute; inset: 0; height: 100%; width: 100%; z-index: -1; transition: transform .3s ease; }
.ar-filmstrip__thumb::after { content: ''; position: absolute; inset: 0; z-index: -1; background: linear-gradient(0deg, rgba(13, 10, 23, .8), transparent); }
.ar-filmstrip__rank, .ar-filmstrip__score { position: absolute; padding: 2px 7px; color: #fff; font-size: 11px; font-variant-numeric: tabular-nums; border-radius: 5px; background: rgba(15, 12, 24, .78); }
.ar-filmstrip__rank { top: 7px; left: 7px; }
.ar-filmstrip__score { bottom: 7px; right: 7px; }
.ar-filmstrip__info { display: block; padding: 10px; }
.ar-filmstrip__info strong, .ar-filmstrip__info small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-filmstrip__info strong { font-size: 13px; }
.ar-filmstrip__info small { margin-top: 4px; font-size: 11px; opacity: .65; }
.ar-taste-ribbon { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 16px; padding: 12px 14px; border-radius: 12px; background: rgba(var(--v-theme-on-surface), .04); backdrop-filter: blur(12px); border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); font-size: 12px; }
.ar-taste-ribbon__tags { display: flex; flex: 1 1 240px; flex-wrap: wrap; gap: 6px; }
:deep(.ar-page__history-time) { min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 12px; }
:deep(.ar-page__history-time strong) { font-size: 13px; }
:deep(.ar-page__history-time span) { color: rgba(var(--v-theme-on-surface), .55); font-size: 11px; }

@media (min-width: 761px) {
  .ar-page.ar-page--app { height: auto; min-height: 0; overflow: visible; }
  .ar-page--app .ar-page__workspace { flex: 1 1 auto; min-height: 0; overflow: visible; }
  .ar-page--app .ar-page__content { overflow: visible; }
  .ar-page--app .ar-page__pane { min-height: 0; }
}
.ar-page--app .ar-page__toolbar.ar-page__toolbar,
.ar-page--app :deep(.ar-page__section-head) { background: transparent; border: 0; border-radius: 0; }
.ar-page--app :deep(.ar-page__section-head) { padding: 0 2px; }
.ar-page__hero-feature { display: grid; grid-template-columns: 132px minmax(0, 1fr); align-items: end; column-gap: 20px; row-gap: 4px; width: 100%; min-width: 0; }
.ar-page__feature-poster { position: relative; grid-column: 1; grid-row: 1 / 3; width: 100%; aspect-ratio: 2 / 3; display: grid; place-items: center; overflow: hidden; border-radius: 11px; border: 1px solid rgba(255, 255, 255, .24); background: #191326; box-shadow: 0 18px 32px rgba(0, 0, 0, .5), 0 2px 8px rgba(0, 0, 0, .35); }
.ar-page__hero-head { grid-column: 2; grid-row: 1; }
.ar-page__hero-content { grid-column: 2; grid-row: 2; }
.ar-page .ar-page__feature-image.ar-page__feature-image { position: absolute; inset: 0; width: 100%; height: 100%; }
.ar-page .ar-page__fit-score.ar-page__fit-score { color: #eee7ff; background: rgba(var(--v-theme-primary), .32); border: 1px solid rgba(var(--v-theme-primary), .6); box-shadow: 0 0 18px rgba(var(--v-theme-primary), .2); }
.ar-page .ar-filmstrip__card:hover .ar-filmstrip__image.ar-filmstrip__image { transform: scale(1.03); }
@container ar-page (max-width: 1050px) {
  .ar-page__hero-feature { grid-template-columns: 116px minmax(0, 1fr); }
}
@container ar-page (max-width: 600px) {
  .ar-page__hero-feature { grid-template-columns: 78px minmax(0, 1fr); column-gap: 12px; row-gap: 12px; align-items: end; }
  .ar-page__feature-poster { grid-row: 1; }
  .ar-page__hero-head { grid-column: 2; grid-row: 1; align-self: end; }
  .ar-page__hero-content { grid-column: 1 / -1; grid-row: 2; }
  .ar-page__hero h2 { font-size: 22px; }
  .ar-page__hero { min-height: 0; padding: 16px; }
  .ar-page .ar-page__hero-backdrop.ar-page__hero-backdrop, .ar-page .ar-cinema__backdrop.ar-cinema__backdrop { height: 220px; min-height: 0; bottom: auto; }
  .ar-page__hero-scrim, .ar-cinema__scrim { background: linear-gradient(180deg, rgba(16, 12, 26, .28) 0%, rgba(16, 12, 26, .66) 140px, #141020 218px, #141020 100%); }
}
@container ar-page (max-width: 760px) {
  .ar-page__ranking { flex-direction: row; overflow-x: auto; gap: 8px; padding-bottom: 2px; scrollbar-width: none; scroll-snap-type: x proximity; }
  .ar-page__ranking::-webkit-scrollbar { display: none; }
  .ar-page__rank-item { flex: 0 0 168px; scroll-snap-align: start; }
  .ar-page__pick { grid-template-columns: 38px minmax(0, 1fr); column-gap: 8px; row-gap: 2px; padding: 7px 8px; }
  .ar-page__poster { width: 38px; height: 56px; grid-row: 1 / 3; }
  .ar-page__meta-row, .ar-page__preview { display: none; }
  .ar-page__media-title { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 12px; }
  .ar-page__pick-score { grid-column: 2; justify-self: start; font-size: 12px; }
}

@container ar-page (max-width: 1050px) {
  .ar-master-detail { grid-template-columns: minmax(0, 1fr); }
  .ar-cinema { grid-template-columns: minmax(0, 1fr); }
  .ar-cinema__stage { order: 1; }
  .ar-filmstrip { order: 2; }
  .ar-page .ar-cinema__pod.ar-cinema__pod { order: 3; }
  .ar-page .ar-page__profile-pill { display: none; }
}
@container ar-page (max-width: 760px) {
  .ar-page__workspace { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
  .ar-page__workspace--discovery { grid-template-rows: minmax(0, 1fr); }
  .ar-page__tabs { min-height: 40px; overflow-x: auto; overflow-y: hidden; border-right: 0; border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
  .ar-page .ar-page__tab-list { width: max-content; min-width: max-content; flex-wrap: nowrap; flex-direction: row; padding: 4px 8px; }
  .ar-filmstrip { grid-template-columns: repeat(5, minmax(132px, 1fr)); gap: 8px; }
  .ar-filmstrip__info { padding: 7px 8px; }
  .ar-page__icon { display: none; }
}
@media (max-width: 760px) {
  .ar-page { height: min(900px, calc(100dvh - 12px)); }
  .ar-page.ar-page--app { height: calc(100dvh - var(--layout-navbar-block-size, 4rem) - 5rem); }
  .ar-page__icon { display: none; }
  .ar-page__heading { margin-left: 10px; }
  .ar-page__title { font-size: 16px; }
  .ar-page .ar-page__view-switch { min-width: 0; padding-inline: 8px; font-size: 11px; }
  .ar-page__summary-bar { gap: 5px; padding: 6px 8px; }
  .ar-page__stat { flex: 1 1 auto; gap: 5px; padding-inline: 6px; }
  .ar-page__progress { flex-basis: 100%; }
  .ar-page__runtime-chip { display: none; }
  .ar-page__content { padding: 12px 10px; }
  .ar-page__hero { padding: 16px; }
  .ar-cinema { padding: 0; gap: 18px; }
  .ar-page__inspector--cinema .ar-page__hero { padding: 20px 16px; }
  .ar-page__curator-body { flex-wrap: wrap; }
  .ar-page__analysis-score { order: 1; }
  .ar-page__rank-actions :deep(.ar-actions) { order: 2; flex: 1 0 100%; justify-content: flex-start; }
}
@media (prefers-reduced-motion: reduce) {
  .ar-page__rank-item, .ar-filmstrip__card, .ar-filmstrip__card:hover { transition: none; transform: none; }
  .ar-page .ar-filmstrip__image.ar-filmstrip__image, .ar-page .ar-filmstrip__card:hover .ar-filmstrip__image.ar-filmstrip__image { transition: none; transform: none; }
}
</style>
