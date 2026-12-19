<script setup>
import { isPluginHostSDK } from '../sdk/moviepilot/v1/index.js'
import { isApiRequestCancellation } from './api'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useAgentRankState } from './useAgentRankState'
import RecommendationActions from './RecommendationActions.vue'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  config: { type: Object, default: () => ({}) },
  allowRefresh: { type: Boolean, default: true },
  nativeSubscribe: { type: Function, default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
})
const state = useAgentRankState(props.api, props.pluginId, { boardOnly: true })
const snackbar = ref({ show: false, message: '', color: 'success' })
let runProgressTimer = null
let disposed = false

const topItems = computed(() => (state.board?.value?.recommendations || []).slice(0, 5))
const selectedIndex = ref(0)
const selectedItem = computed(() => topItems.value[selectedIndex.value] || null)
const heroImage = computed(() => selectedItem.value?.backdrop_path || selectedItem.value?.poster_path || '')
const agentName = computed(() => state.agentDisplayName?.value || '克里斯蒂娜')
watch(() => topItems.value.length, length => {
  selectedIndex.value = Math.max(0, Math.min(selectedIndex.value, length - 1))
}, { flush: 'sync' })
watch(() => state.selectedProfileId?.value, () => { selectedIndex.value = 0 }, { flush: 'sync' })
function selectItem(index) {
  selectedIndex.value = Math.max(0, Math.min(index, topItems.value.length - 1))
}
function itemStatus(item) {
  if (item.in_library) return '已入库'
  if (item.in_library == null) return '库状态未知'
  if (item.subscribed) return '已订阅'
  return item.watch_status === 'partial' ? '部分观看' : '未观看'
}
const fullBoardHref = computed(() => {
  const targetId = String(
    props.pluginId || props.config?.id || props.sourcePluginId || '',
  ).trim()
  return targetId ? `#/plugin-app/${encodeURIComponent(targetId)}/main` : '#'
})
const status = computed(() => state.isRunning.value ? 'running' : (state.board.value?.status || 'idle'))
const generatedAt = computed(() => state.board.value?.generated_at || '')
const statusMeta = computed(() => ({
  idle: { text: '待生成', color: 'default' },
  running: { text: '运行中', color: 'primary' },
  success: { text: '已完成', color: 'success' },
  sample_insufficient: { text: '样本不足', color: 'warning' },
  candidate_insufficient: { text: '候选不足', color: 'warning' },
  recommendation_incomplete: { text: '榜单不足', color: 'warning' },
  recommendation_degraded: { text: '降级榜单', color: 'warning' },
  agent_failed: { text: 'Agent失败', color: 'error' },
  validation_failed: { text: '校验失败', color: 'error' },
  profile_agent_failed: { text: '画像生成失败', color: 'error' },
  profile_validation_failed: { text: '画像校验失败', color: 'error' },
  candidate_failed: { text: '候选采集失败', color: 'error' },
  candidate_filter_failed: { text: '候选过滤失败', color: 'error' },
  candidate_snapshot_failed: { text: '候选快照失败', color: 'error' },
  ranking_agent_failed: { text: '排序生成失败', color: 'error' },
  ranking_validation_failed: { text: '排序校验失败', color: 'error' },
  ranking_save_failed: { text: '榜单保存失败', color: 'error' },
  runtime_exception: { text: '运行异常', color: 'error' },
  subscription_partial_failed: { text: '部分订阅失败', color: 'warning' },
}[status.value] || { text: '运行异常', color: 'error' }))

function formatTime(value) {
  if (!value) return '尚未生成'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '时间未知' : date.toLocaleString()
}

async function initialize() {
  try {
    await state.loadOptions()
    if (disposed) return
    if (props.config?.default_profile_id && state.identities.value.some(identity => identity.profile_id === props.config.default_profile_id)) {
      state.selectedProfileId.value = props.config.default_profile_id
    }
    if (state.selectedProfileId.value) {
      await Promise.all([state.loadProfileData(), state.loadRunProgress()])
      scheduleRunProgressPoll(1000, true)
    }
  } catch (_) { /* 卡片内显示共享错误 */ }
}

async function refreshBoard() {
  try {
    await state.refresh()
    scheduleRunProgressPoll(250)
  } catch (_) { /* 卡片内显示共享错误 */ }
}

function fitScoreText(item) {
  const rawScore = item?.fit_score
  if (rawScore === null || rawScore === undefined || rawScore === '') return '—'
  const score = Number(rawScore)
  return Number.isFinite(score) && score >= 0 && score <= 100 ? `${Math.round(score)}分` : '—'
}

function stopRunProgressPoll() {
  if (runProgressTimer) window.clearTimeout(runProgressTimer)
  runProgressTimer = null
}

function scheduleRunProgressPoll(delay = 1000, force = false) {
  stopRunProgressPoll()
  if (disposed || !state.selectedProfileId.value || (!force && !state.runProgress.value?.active)) return
  runProgressTimer = window.setTimeout(pollRunProgress, delay)
}

async function pollRunProgress() {
  stopRunProgressPoll()
  if (disposed) return
  const profileId = state.selectedProfileId.value
  const wasActive = Boolean(state.runProgress.value?.active)
  try {
    const progress = await state.loadRunProgress(profileId)
    if (disposed) return
    if (wasActive && !progress?.active && state.selectedProfileId.value === profileId) {
      await state.loadProfileData(profileId, { force: true })
    }
  } catch (_) {
    scheduleRunProgressPoll(2000, true)
    return
  }
  scheduleRunProgressPoll()
}

async function runItemAction(action, successMessage) {
  try {
    const result = await action()
    snackbar.value = { show: true, message: result?.message || successMessage, color: 'success' }
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '操作失败', color: 'error' }
  }
}

async function openFullBoard() {
  const sdk = props.hostSdk
  if (isPluginHostSDK(sdk) && sdk.supports('navigation') && typeof sdk.navigation?.push === 'function') {
    try {
      const result = await sdk.navigation.push({ path: fullBoardHref.value.slice(1) })
      if (disposed) return
      if (result?.success === false && !isApiRequestCancellation(result)) {
        snackbar.value = { show: true, message: result.message || '无法打开完整榜单', color: 'error' }
      }
    } catch (error) {
      if (!disposed && !isApiRequestCancellation(error)) snackbar.value = { show: true, message: error.message || '无法打开完整榜单', color: 'error' }
    }
    return
  }
  window.location.hash = fullBoardHref.value.slice(1)
}

onMounted(initialize)
onBeforeUnmount(() => {
  disposed = true
  stopRunProgressPoll()
})
</script>

<template>
  <VCard variant="flat" class="ar-dashboard">
    <VCardItem>
      <template #prepend><VAvatar color="primary" variant="tonal" size="38"><VIcon icon="mdi-brain" /></VAvatar></template>
      <VCardTitle class="text-subtitle-1 font-weight-bold">Agent榜单中心 · 今日策展</VCardTitle>
      <VCardSubtitle>{{ formatTime(generatedAt) }} · {{ statusMeta.text }}</VCardSubtitle>
      <template #append>
        <VBtn icon="mdi-refresh" variant="text" size="40" class="ar-dashboard__icon-btn" :disabled="!allowRefresh || state.isRunning.value" :loading="state.loading.action === 'refresh' || state.loading.data" aria-label="刷新仪表板" @click="refreshBoard" />
      </template>
    </VCardItem>
    <VDivider />
    <VCardText class="ar-dashboard__content">
      <VSkeletonLoader v-if="state.loading.data && !topItems.length" type="image, list-item-two-line" />
      <VAlert v-if="state.error.value" type="error" variant="tonal" density="compact">{{ state.error.value.message }}</VAlert>
      <VEmptyState v-if="!state.loading.data && !topItems.length" icon="mdi-format-list-numbered" title="推荐榜单尚未生成" text="打开完整榜单或点击刷新开始生成。" />
      <template v-if="selectedItem">
        <section class="ar-dashboard__hero" aria-label="今日策展焦点">
          <VImg v-if="heroImage" :key="heroImage" :src="heroImage" :alt="selectedItem.title + ' 剧照'" class="ar-dashboard__backdrop" cover>
            <template #error><div class="ar-dashboard__image-fallback" /></template>
          </VImg>
          <div class="ar-dashboard__scrim" aria-hidden="true" />
          <div class="ar-dashboard__hero-top">
            <div class="ar-dashboard__badges">
              <span>第 {{ String(selectedItem.rank || selectedIndex + 1).padStart(2, '0') }} 名</span>
              <VChip size="x-small" color="white" variant="outlined" class="ar-dashboard__fit-score">{{ fitScoreText(selectedItem) }}</VChip>
            </div>
            <div class="ar-dashboard__badges">
              <VChip v-if="selectedItem.in_library" size="x-small" variant="outlined">已入库</VChip>
              <VChip v-if="selectedItem.in_library == null" size="x-small" variant="outlined">库状态未知</VChip>
              <VChip v-if="selectedItem.subscribed" size="x-small" variant="outlined">已订阅</VChip>
              <VChip v-if="selectedItem.watch_status === 'partial'" size="x-small" variant="outlined">部分观看</VChip>
              <VChip v-if="selectedItem.watch_status === 'unwatched'" size="x-small" variant="outlined">未观看</VChip>
            </div>
          </div>
          <div class="ar-dashboard__hero-body">
            <h2>{{ selectedItem.title }}</h2>
            <div class="ar-dashboard__meta">{{ selectedItem.year || '年份未知' }} · {{ ({ movie: '电影', tv: '剧集', anime: '动漫' })[selectedItem.media_type] || '其他类型' }}</div>
            <div class="ar-dashboard__curator">
              <VAvatar size="28" color="primary" variant="flat"><VIcon icon="mdi-brain" size="16" /></VAvatar>
              <div class="ar-dashboard__curator-copy">
                <strong>{{ agentName }} · 策展评语</strong>
                <div class="ar-dashboard__copy text-caption">推荐：{{ selectedItem.reason || selectedItem.summary }}</div>
                <div class="ar-dashboard__copy text-caption">简介：{{ selectedItem.summary }}</div>
              </div>
            </div>
          </div>
          <div class="ar-dashboard__controls">
            <div class="ar-dashboard__badges"><VChip v-for="tag in selectedItem.match_tags || []" :key="tag" size="x-small" variant="outlined">{{ tag }}</VChip></div>
            <RecommendationActions
              :item="selectedItem"
              :loading-action="state.loading.action"
              :native-subscribe="nativeSubscribe"
              @like="candidateId => runItemAction(() => state.reactToRecommendation('like', candidateId), '已记录点赞')"
              @dislike="candidateId => runItemAction(() => state.reactToRecommendation('dislike', candidateId), '已记录点踩')"
              @subscribe="candidateId => runItemAction(() => state.subscribe(candidateId), '订阅操作已完成')"
              @native-subscribe-opened="candidateId => runItemAction(() => state.recordNativeDrawerOpened(candidateId), '已打开订阅设置')"
              @archive="candidateId => runItemAction(() => state.archive(candidateId), '已忽略推荐')"
            />
          </div>
        </section>
        <div class="ar-dashboard__rail" role="group" aria-label="速切策展胶片">
          <button v-for="(item, index) in topItems" :key="item.candidate_id" type="button" class="ar-dashboard__film" :class="{ 'ar-dashboard__film--selected': selectedIndex === index }" :aria-pressed="selectedIndex === index" :aria-label="'第 ' + (index + 1) + ' 名 ' + item.title + '，' + fitScoreText(item)" @click="selectItem(index)">
            <span class="ar-dashboard__film-top"><span>{{ String(index + 1).padStart(2, '0') }}</span><span>{{ fitScoreText(item) }}</span></span>
            <strong>{{ item.title }}</strong><small>{{ itemStatus(item) }}</small>
          </button>
        </div>
      </template>
    </VCardText>
    <VDivider />
    <VCardActions>
      <VChip size="small" variant="tonal" :color="statusMeta.color">{{ statusMeta.text }}</VChip>
      <VSpacer />
      <VBtn variant="text" color="primary" prepend-icon="mdi-open-in-new" @click="openFullBoard">完整榜单</VBtn>
    </VCardActions>
    <VSnackbar v-model="snackbar.show" :color="snackbar.color" timeout="4000">{{ snackbar.message }}</VSnackbar>
  </VCard>
</template>

<style scoped>
.ar-dashboard.ar-dashboard { container: ar-dashboard / inline-size; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 14px; overflow: hidden; background: transparent; }
.ar-dashboard .ar-dashboard__icon-btn { min-width: 40px; min-height: 40px; }
.ar-dashboard .ar-dashboard__content { min-height: 260px; padding: 0; background: transparent; }
.ar-dashboard__hero { position: relative; isolation: isolate; display: grid; gap: 18px; min-height: 290px; padding: 18px; color: #fff; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); }
.ar-dashboard .ar-dashboard__backdrop { position: absolute; inset: 0; z-index: -2; width: 100%; height: 100%; }
.ar-dashboard__image-fallback { width: 100%; height: 100%; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); }
.ar-dashboard__scrim { position: absolute; inset: 0; z-index: -1; background: linear-gradient(95deg, rgba(13, 10, 23, .94), rgba(13, 10, 23, .55)), linear-gradient(0deg, rgba(13, 10, 23, .95), transparent); }
.ar-dashboard__hero-top, .ar-dashboard__controls { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; min-width: 0; }
.ar-dashboard__badges { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 12px; }
.ar-dashboard__fit-score { flex: 0 0 auto; margin-left: auto; }
.ar-dashboard__hero-body { min-width: 0; }
.ar-dashboard__hero-body h2 { font-size: 24px; line-height: 1.25; overflow-wrap: anywhere; }
.ar-dashboard__meta { margin-top: 4px; color: rgba(255, 255, 255, .78); font-size: 12px; }
.ar-dashboard__curator { display: flex; align-items: flex-start; gap: 10px; margin-top: 12px; padding: 12px; border: 1px solid rgba(255, 255, 255, .16); border-radius: 12px; background: rgba(22, 17, 35, .66); backdrop-filter: blur(12px); }
.ar-dashboard__curator-copy { min-width: 0; }
.ar-dashboard__curator-copy strong { display: block; margin-bottom: 4px; font-size: 11px; color: rgba(255, 255, 255, .76); }
.ar-dashboard__copy { white-space: normal; overflow-wrap: anywhere; line-height: 1.6; }
.ar-dashboard__copy + .ar-dashboard__copy { margin-top: 5px; color: rgba(255, 255, 255, .82); }
.ar-dashboard__controls :deep(.ar-actions) { max-width: 100%; margin-left: auto; color: #fff; }
.ar-dashboard__controls :deep(.ar-actions__button) { color: inherit; background: rgba(255, 255, 255, .12); }
.ar-dashboard__rail { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; padding: 12px; overflow-x: auto; scrollbar-width: none; }
.ar-dashboard__rail::-webkit-scrollbar { display: none; }
.ar-dashboard__film { min-width: 0; padding: 9px; text-align: left; color: inherit; font: inherit; cursor: pointer; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); transition: border-color .18s, background .18s; }
.ar-dashboard__film:hover, .ar-dashboard__film--selected { border-color: rgba(var(--v-theme-primary), .55); background: rgba(var(--v-theme-primary), .08); }
.ar-dashboard__film--selected { box-shadow: 0 4px 14px rgba(var(--v-theme-primary), .12); }
.ar-dashboard__film:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: -3px; }
.ar-dashboard__film-top { display: flex; justify-content: space-between; gap: 4px; font-size: 10px; font-variant-numeric: tabular-nums; }
.ar-dashboard__film strong, .ar-dashboard__film small { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.ar-dashboard__film strong { margin-top: 5px; font-size: 12px; }
.ar-dashboard__film small { margin-top: 4px; font-size: 10px; opacity: .65; }
@container ar-dashboard (max-width: 520px) {
  .ar-dashboard__rail { grid-template-columns: repeat(5, minmax(105px, 1fr)); }
  .ar-dashboard__hero { padding: 14px; }
}
@media (max-width: 520px) {
  .ar-dashboard__rail { grid-template-columns: repeat(5, minmax(105px, 1fr)); }
}
@media (prefers-reduced-motion: reduce) {
  .ar-dashboard__film { transition: none; }
}
</style>
