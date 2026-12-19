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
    <header class="ar-dashboard__header">
      <VIcon icon="mdi-brain" size="22" color="primary" />
      <strong class="ar-dashboard__heading">Agent榜单中心 · 今日策展</strong>
      <time class="ar-dashboard__time" :title="formatTime(generatedAt)">{{ formatTime(generatedAt) }}</time>
      <VBtn icon="mdi-refresh" variant="text" size="40" class="ar-dashboard__icon-btn" :disabled="!allowRefresh || state.isRunning.value" :loading="state.loading.action === 'refresh' || state.loading.data" aria-label="刷新仪表板" @click="refreshBoard" />
    </header>
    <VDivider />
    <VCardText class="ar-dashboard__content">
      <VSkeletonLoader v-if="state.loading.data && !topItems.length" type="image, list-item-two-line" />
      <VAlert v-if="state.error.value" type="error" variant="tonal" density="compact">{{ state.error.value.message }}</VAlert>
      <VEmptyState v-if="!state.loading.data && !topItems.length" icon="mdi-format-list-numbered" title="推荐榜单尚未生成" text="打开完整榜单或点击刷新开始生成。" />
      <template v-if="selectedItem">
        <section class="ar-dashboard__hero" aria-label="今日策展焦点">
          <VImg v-if="heroImage" :key="heroImage" :src="heroImage" :alt="selectedItem.title + ' 剧照'" class="ar-dashboard__backdrop" width="100%" height="100%" cover position="50% 22%">
            <template #error><div class="ar-dashboard__image-fallback" /></template>
          </VImg>
          <div class="ar-dashboard__scrim" aria-hidden="true" />
          <div class="ar-dashboard__hero-top">
            <div class="ar-dashboard__badges">
              <span>第 {{ String(selectedItem.rank || selectedIndex + 1).padStart(2, '0') }} 名</span>
              <VChip size="x-small" variant="tonal" class="ar-dashboard__fit-score">{{ fitScoreText(selectedItem) }}</VChip>
            </div>
            <div class="ar-dashboard__badges">
              <VChip class="ar-dashboard__glass-chip" v-if="selectedItem.in_library" size="x-small" variant="tonal">已入库</VChip>
              <VChip class="ar-dashboard__glass-chip" v-if="selectedItem.in_library == null" size="x-small" variant="tonal">库状态未知</VChip>
              <VChip class="ar-dashboard__glass-chip" v-if="selectedItem.subscribed" size="x-small" variant="tonal">已订阅</VChip>
              <VChip class="ar-dashboard__glass-chip" v-if="selectedItem.watch_status === 'partial'" size="x-small" variant="tonal">部分观看</VChip>
              <VChip class="ar-dashboard__glass-chip" v-if="selectedItem.watch_status === 'unwatched'" size="x-small" variant="tonal">未观看</VChip>
            </div>
          </div>
          <div class="ar-dashboard__feature">
            <div class="ar-dashboard__poster">
              <VImg v-if="selectedItem.poster_path" :key="selectedItem.poster_path" :src="selectedItem.poster_path" :alt="selectedItem.title + ' 海报'" class="ar-dashboard__poster-image" width="100%" height="100%" cover position="50% 22%"><template #error><div class="ar-dashboard__image-fallback ar-dashboard__poster-error"><VIcon icon="mdi-image-off-outline" size="32" /></div></template></VImg>
              <VIcon v-else icon="mdi-movie-open-outline" size="32" />
              <span class="ar-dashboard__poster-rank">#{{ String(selectedItem.rank || selectedIndex + 1).padStart(2, '0') }}</span>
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
          </div>
          <div class="ar-dashboard__controls">
            <div class="ar-dashboard__badges"><VChip class="ar-dashboard__glass-chip" v-for="tag in selectedItem.match_tags || []" :key="tag" size="x-small" variant="tonal">{{ tag }}</VChip></div>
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
            <VImg v-if="item.backdrop_path || item.poster_path" :src="item.backdrop_path || item.poster_path" :alt="item.title + ' 缩略图'" class="ar-dashboard__film-image" width="100%" height="100%" cover position="50% 22%"><template #error><div class="ar-dashboard__image-fallback" /></template></VImg>
            <span class="ar-dashboard__film-scrim" aria-hidden="true" />
            <span class="ar-dashboard__film-top"><span>{{ String(index + 1).padStart(2, '0') }}</span><span>{{ fitScoreText(item) }}</span></span>
            <strong>{{ item.title }}</strong><small>{{ itemStatus(item) }}</small>
          </button>
        </div>
      </template>
    </VCardText>
    <VDivider />
    <VCardActions class="ar-dashboard__footer">
      <VChip size="small" variant="tonal" :color="statusMeta.color">{{ statusMeta.text }}</VChip>
      <VSpacer />
      <VBtn variant="text" color="primary" prepend-icon="mdi-open-in-new" @click="openFullBoard">完整榜单</VBtn>
    </VCardActions>
    <VSnackbar v-model="snackbar.show" :color="snackbar.color" timeout="4000">{{ snackbar.message }}</VSnackbar>
  </VCard>
</template>

<style scoped>
.ar-dashboard.ar-dashboard.ar-dashboard { container: ar-dashboard / size; display: flex; flex-direction: column; width: 100%; max-width: 100%; height: 100%; max-height: 100%; min-height: 0; overflow: hidden; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 16px; background: rgba(var(--v-theme-surface), .72); backdrop-filter: blur(18px) saturate(135%); }
.ar-dashboard__header { display: flex; flex: 0 0 48px; align-items: center; gap: 8px; min-width: 0; padding: 0 10px 0 14px; }
.ar-dashboard__heading { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.ar-dashboard__time { flex: 0 1 auto; font-size: 10px; opacity: .65; white-space: nowrap; font-variant-numeric: tabular-nums; }
.ar-dashboard .ar-dashboard__icon-btn { flex: 0 0 40px; min-width: 40px; min-height: 40px; }
.ar-dashboard .ar-dashboard__content.ar-dashboard__content { flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; gap: 10px; padding: 12px; overflow-x: hidden; overflow-y: auto; scrollbar-width: none; background: transparent; }
.ar-dashboard__content::-webkit-scrollbar, .ar-dashboard__rail::-webkit-scrollbar { display: none; }
.ar-dashboard .ar-dashboard__footer.ar-dashboard__footer { flex: 0 0 auto; min-height: 44px; padding: 4px 12px; gap: 8px; }
.ar-dashboard__hero { position: relative; isolation: isolate; flex: 1 1 auto; min-height: 220px; display: flex; flex-direction: column; justify-content: space-between; gap: 14px; padding: 20px; border-radius: 13px; color: #fff; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .16), 0 12px 32px rgba(0, 0, 0, .24); }
.ar-dashboard .ar-dashboard__backdrop.ar-dashboard__backdrop { position: absolute; inset: 0; z-index: -2; width: 100%; height: 100%; border-radius: inherit; }
.ar-dashboard__image-fallback { width: 100%; height: 100%; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); }
.ar-dashboard__scrim { position: absolute; inset: 0; z-index: -1; border-radius: inherit; background: linear-gradient(90deg, rgba(9, 8, 18, .9), rgba(9, 8, 18, .38) 52%, rgba(9, 8, 18, .08)), linear-gradient(0deg, rgba(9, 8, 18, .92), transparent 72%); }
.ar-dashboard__hero-top, .ar-dashboard__controls { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; min-width: 0; }
.ar-dashboard__badges { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 11px; }
.ar-dashboard .ar-dashboard__glass-chip.ar-dashboard__glass-chip { color: rgba(255, 255, 255, .86); background: rgba(16, 13, 26, .48); border: 1px solid rgba(255, 255, 255, .1); }
.ar-dashboard .ar-dashboard__fit-score.ar-dashboard__fit-score { color: #eee7ff; background: rgba(var(--v-theme-primary), .32); border: 1px solid rgba(var(--v-theme-primary), .6); box-shadow: 0 0 18px rgba(var(--v-theme-primary), .2); }
.ar-dashboard__fit-score { flex: 0 0 auto; margin-left: auto; }
.ar-dashboard__feature { flex: 1 1 auto; display: flex; align-items: center; gap: 22px; min-width: 0; }
.ar-dashboard__poster { position: relative; flex: 0 0 clamp(100px, 17cqw, 178px); aspect-ratio: 2 / 3; display: grid; place-items: center; overflow: hidden; border-radius: 11px; border: 1px solid rgba(255, 255, 255, .24); background: #191326; box-shadow: 0 18px 32px rgba(0, 0, 0, .5), 0 2px 8px rgba(0, 0, 0, .35); }
.ar-dashboard .ar-dashboard__poster-image.ar-dashboard__poster-image, .ar-dashboard .ar-dashboard__film-image.ar-dashboard__film-image { position: absolute; inset: 0; width: 100%; height: 100%; }
.ar-dashboard__poster-error { display: grid; place-items: center; }
.ar-dashboard__poster-rank { position: absolute; top: 8px; left: 8px; padding: 3px 7px; border: 1px solid rgba(255, 255, 255, .22); border-radius: 6px; background: rgba(14, 10, 26, .75); font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-dashboard__hero-body { flex: 1 1 auto; min-width: 0; max-width: 650px; }
.ar-dashboard__hero-body h2 { font-size: clamp(22px, 3cqw, 34px); line-height: 1.25; overflow-wrap: anywhere; text-shadow: 0 2px 14px rgba(0, 0, 0, .35); }
.ar-dashboard__meta { margin-top: 6px; color: rgba(255, 255, 255, .75); font-size: 12px; }
.ar-dashboard__curator { display: flex; align-items: flex-start; gap: 10px; max-width: 560px; margin-top: 14px; padding: 10px 12px; border: 1px solid rgba(255, 255, 255, .12); border-left: 3px solid rgb(var(--v-theme-primary)); border-radius: 10px; background: rgba(18, 14, 30, .52); backdrop-filter: blur(14px); }
.ar-dashboard__curator-copy { min-width: 0; }
.ar-dashboard__curator-copy strong { display: block; margin-bottom: 4px; font-size: 10px; color: rgba(255, 255, 255, .65); }
.ar-dashboard__copy { white-space: normal; overflow-wrap: anywhere; line-height: 1.6; }
.ar-dashboard__copy + .ar-dashboard__copy { margin-top: 5px; color: rgba(255, 255, 255, .65); }
.ar-dashboard__controls :deep(.ar-actions) { max-width: 100%; margin-left: auto; color: #fff; }
.ar-dashboard__rail { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); flex: 0 0 auto; gap: 8px; padding: 3px 0; overflow-x: auto; scrollbar-width: none; }
.ar-dashboard__film { position: relative; isolation: isolate; display: flex; flex-direction: column; min-width: 0; min-height: 96px; padding: 9px; overflow: hidden; text-align: left; color: #fff; font: inherit; cursor: pointer; border: 1px solid rgba(255, 255, 255, .14); border-radius: 10px; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); transition: border-color .18s, box-shadow .18s, transform .18s; }
.ar-dashboard .ar-dashboard__film-image.ar-dashboard__film-image { z-index: -2; }
.ar-dashboard__film-scrim { position: absolute; inset: 0; z-index: -1; background: linear-gradient(0deg, rgba(9, 8, 18, .95), rgba(9, 8, 18, .12)); }
.ar-dashboard__film:hover, .ar-dashboard__film--selected { border-color: rgba(var(--v-theme-primary), .85); box-shadow: 0 3px 14px rgba(var(--v-theme-primary), .24); transform: translateY(-2px); }
.ar-dashboard__film:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: -3px; }
.ar-dashboard__film-top { display: flex; justify-content: space-between; gap: 4px; margin-bottom: auto; font-size: 10px; font-variant-numeric: tabular-nums; }
.ar-dashboard__film strong, .ar-dashboard__film small { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.ar-dashboard__film strong { margin-top: 12px; font-size: 12px; }
.ar-dashboard__film small { margin-top: 3px; font-size: 10px; opacity: .75; }
@container ar-dashboard (max-width: 680px) {
  .ar-dashboard__poster { flex-basis: 104px; }
  .ar-dashboard__feature { gap: 14px; }
  .ar-dashboard__hero { padding: 14px; }
  .ar-dashboard__time { max-width: 86px; overflow: hidden; text-overflow: ellipsis; }
}
@container ar-dashboard (max-width: 520px) or (max-height: 430px) {
  .ar-dashboard__poster { display: none; }
  .ar-dashboard__hero { gap: 8px; padding: 12px; }
  .ar-dashboard__hero-body h2 { font-size: 22px; }
  .ar-dashboard__curator { margin-top: 8px; padding: 8px 10px; }
  .ar-dashboard__rail { grid-template-columns: repeat(5, minmax(105px, 1fr)); }
  .ar-dashboard__film { min-height: 76px; }
}
@container ar-dashboard (max-height: 430px) {
  .ar-dashboard .ar-dashboard__content.ar-dashboard__content { gap: 6px; padding: 8px; }
  .ar-dashboard__hero { gap: 6px; }
  .ar-dashboard__feature { flex-basis: auto; }
}
@media (max-width: 520px) {
  .ar-dashboard__poster { display: none; }
  .ar-dashboard__rail { grid-template-columns: repeat(5, minmax(105px, 1fr)); }
  .ar-dashboard__time { max-width: 86px; overflow: hidden; text-overflow: ellipsis; }
}
@media (prefers-reduced-motion: reduce) {
  .ar-dashboard__film { transition: none; transform: none; }
}
</style>
