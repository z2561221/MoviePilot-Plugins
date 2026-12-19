<script setup>
import { ref, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { toPosterThumbnail } from './api'
import { doubanDispatchUrl } from './source'
import { useDashboardRuntime } from './dashboard/useDashboardRuntime'
import { usePluginHost } from '../host.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: '' },
  config: { type: Object, default: () => ({}) },
  allowRefresh: { type: Boolean, default: true },
  nativeSubscribe: { type: Function, default: null },
})
const host = usePluginHost(props, { onBack: () => {
  if (blacklistDialog.value) { blacklistDialog.value = false; return true }
  if (showDialog.value) { showDialog.value = false; return true }
  if (showObsDrawer.value) { showObsDrawer.value = false; return true }
  return false
} })
const {
  rankColorOf, rankIconStyle, rankNameOf, load, refreshDashboard, showActionDialog, markTimelineImageFailed,
  dialogPoster, doSubscribe, sourceButtonColor, sourceButtonIcon, sourceButtonLabel,
  sourceButtonUrl, sourceButtonAppUrl, sourceButtonHref, openSource, doOpenTmdb, config, rankHistory, folioData,
  loading, folioLoading, refreshing, subscribeResult, refreshResult, loadError,
  dialogItem, showDialog, dialogResolving, dialogResolveError, timelineImageFailed, timelineGroups,
  canManage, permissionError, mediaTypeOf, tmdbIdOf,
  pendingObservations, showObsDrawer, onlyNew, activeRankKey, dashboardRankKeys, allRankItems, activeRankItems,
  actionKey, blacklistDialog, blacklistKeyword, observationProgress, radarLetters,
  loadPendingObservations, promoteObservation, deleteObservation, openBlacklistDialog, confirmBlacklistObservation,
} = useDashboardRuntime(host.props)

const timelineScroll = ref(null)
const timelineFadeRight = ref(false)
let timelineObserver = null

function updateTimelineFade() {
  const el = timelineScroll.value
  timelineFadeRight.value = Boolean(el && (el.scrollWidth - el.clientWidth - el.scrollLeft) > 4)
}

watch(timelineScroll, el => {
  timelineObserver?.disconnect()
  timelineObserver = null
  if (el && typeof ResizeObserver === 'function') {
    timelineObserver = new ResizeObserver(updateTimelineFade)
    timelineObserver.observe(el)
  }
  nextTick(updateTimelineFade)
})
watch(timelineGroups, () => { nextTick(updateTimelineFade) })
onMounted(() => {
  nextTick(updateTimelineFade)
  if (typeof window !== 'undefined') window.addEventListener?.('resize', updateTimelineFade)
})
onUnmounted(() => {
  timelineObserver?.disconnect()
  timelineObserver = null
  if (typeof window !== 'undefined') window.removeEventListener?.('resize', updateTimelineFade)
})
</script>

<template>
  <VCard class="dc-card dc-dash" variant="flat">
    <div class="dc-dash-header">
      <VIcon icon="mdi-book-open-page-variant-outline" size="18" class="dc-dash-icon" />
      <span class="dc-dash-title">豆瓣中心</span>
      <div class="dc-dash-controls">
        <button v-if="pendingObservations.length" type="button" class="dc-dash-obs-pill" :aria-expanded="showObsDrawer" @click="showObsDrawer = !showObsDrawer">待决观察 ({{ pendingObservations.length }})</button>
        <button type="button" class="dc-dash-filter-pill" :aria-pressed="onlyNew" @click="onlyNew = !onlyNew">仅看新片</button>
        <VBtn v-if="props.allowRefresh" variant="text" size="small" prepend-icon="mdi-refresh" class="dc-dash-refresh text-none" :loading="refreshing" :disabled="!canManage" :title="canManage ? '刷新榜单' : permissionError || '刷新榜单需要管理员权限'" aria-label="刷新榜单" @click="refreshDashboard">刷新</VBtn>
      </div>
    </div>
    <VDivider />
    <div class="dc-progress-slot"><VProgressLinear v-if="loading || folioLoading" indeterminate color="primary" height="2" aria-label="正在刷新" /></div>
    <VCardText class="dc-dash-body" tabindex="0" role="region" aria-label="追影时间线与榜单">
      <VAlert v-if="loadError" type="warning" variant="tonal" density="compact" class="mb-2 dc-load-alert">
        <div class="dc-load-alert__content"><span>{{ loadError }}</span><VBtn variant="text" size="small" prepend-icon="mdi-refresh" class="text-none" :loading="loading || folioLoading" @click="load">重试</VBtn></div>
      </VAlert>
      <VAlert v-if="subscribeResult" :type="subscribeResult.includes('失败') ? 'error' : 'success'" variant="tonal" class="mb-2" :text="subscribeResult" density="compact" closable @click:close="subscribeResult = ''" />
      <VAlert v-if="refreshResult" :type="refreshResult.includes('已刷新') ? 'success' : 'error'" variant="tonal" class="mb-2" :text="refreshResult" density="compact" closable @click:close="refreshResult = ''" />
      <section v-if="showObsDrawer && pendingObservations.length" class="dc-obs-drawer" aria-label="待决观察速决抽屉">
        <div class="dc-rank-head">待决观察速决</div>
        <div v-for="(item, i) in pendingObservations" :key="item.unique || i" class="dc-obs-row">
          <div class="dc-obs-poster"><VImg v-if="item.poster" :src="toPosterThumbnail(item.poster)" cover /><VIcon v-else icon="mdi-clock-outline" size="18" /></div>
          <div class="dc-obs-info">
            <strong>{{ item.title }}</strong>
            <div>{{ item.rank_name || rankNameOf(item.rank_key, item) }} · 观察 {{ item.elapsed_days || 0 }}/{{ item.observe_days || 0 }} 天</div>
            <div class="dc-obs-progress" role="progressbar" aria-label="观察进度" :aria-valuenow="Math.round(observationProgress(item) * 100)" aria-valuemin="0" aria-valuemax="100"><span :style="{ width: observationProgress(item) * 100 + '%' }" /></div>
            <span v-if="item.trend_label" class="dc-obs-trend">{{ item.trend_label }}</span>
          </div>
          <div class="dc-obs-actions">
            <VBtn variant="tonal" size="x-small" color="primary" :disabled="!canManage || !!actionKey" :loading="actionKey === 'promote_observation:' + (item.unique || i)" @click="promoteObservation(item, i)">提前订阅</VBtn>
            <VBtn variant="text" size="x-small" color="warning" :disabled="!canManage || !!actionKey" :loading="actionKey === 'blacklist_observation:' + (item.unique || i)" @click="openBlacklistDialog(item, i)">加黑名</VBtn>
            <VBtn variant="text" size="x-small" :disabled="!canManage || !!actionKey" :loading="actionKey === 'delete_observation:' + (item.unique || i)" @click="deleteObservation(item, i)">忽略</VBtn>
          </div>
        </div>
      </section>
      <section v-if="timelineGroups.length" class="dc-timeline">
        <div class="dc-rank-head"><VIcon icon="mdi-timeline-clock-outline" size="14" class="mr-1" />追影时间线</div>
        <div ref="timelineScroll" class="dc-timeline-scroll" :class="{ 'dc-fade-right': timelineFadeRight }" @scroll.passive="updateTimelineFade">
          <div class="dc-timeline-months">
            <div v-for="group in timelineGroups" :key="group.monthKey" class="dc-timeline-month">
              <div class="text-caption text-medium-emphasis mb-1">{{ group.label }} <VChip size="x-small" variant="tonal">{{ group.items.length }}</VChip></div>
              <div class="dc-timeline-posters">
                <a v-for="item in group.items" :key="item.key" :href="doubanDispatchUrl(item.subject_id, item.type)" target="_blank" rel="noopener noreferrer" class="dc-poster" :title="item.subject_name">
                  <VImg v-if="item.poster && !timelineImageFailed[item.key]" :src="item.poster" width="60" height="90" cover class="rounded" @error="markTimelineImageFailed(item.key)" />
                  <div v-else class="dc-ph"><VIcon icon="mdi-filmstrip" size="14" /></div>
                </a>
              </div>
            </div>
          </div>
        </div>
      </section>
      <section class="dc-rank-stream" aria-label="榜单焦点海报带">
        <div class="dc-rank-tabs" role="tablist" aria-label="榜单选择">
          <button v-if="dashboardRankKeys.length > 1" type="button" role="tab" :aria-selected="!activeRankKey" class="dc-rank-tab" @click="activeRankKey = ''">全部榜单 <span>{{ allRankItems.length }}</span></button>
          <button v-for="rk in dashboardRankKeys" :key="rk" type="button" role="tab" :aria-selected="activeRankKey === rk" class="dc-rank-tab" @click="activeRankKey = rk"><span class="dc-rank-dot" :style="{ background: rankColorOf(rk) }" />{{ rankNameOf(rk, rankHistory[rk]?.[0]) }} <span>{{ (rankHistory[rk] || []).length }}</span></button>
        </div>
        <div v-if="activeRankItems.length" class="dc-poster-strip" :class="{ 'dc-poster-strip--balanced': activeRankItems.length <= 6 }" tabindex="0" role="region" aria-label="榜单海报">
          <button v-for="(item, idx) in activeRankItems" :key="`${item._rankKey || activeRankKey}-${item.unique || item.rank_order}-${idx}`" type="button" class="dc-poster-card" @click="showActionDialog(item._rankKey || activeRankKey, item)">
            <div class="dc-poster-art">
              <VImg v-if="item.poster" :src="toPosterThumbnail(item.poster)" width="100%" height="100%" cover class="dc-art-img" />
              <div v-else class="dc-poster-placeholder"><VIcon icon="mdi-filmstrip" size="28" /></div>
              <span class="dc-poster-order">{{ activeRankKey ? '#' + item.rank_order : rankNameOf(item._rankKey, item) }}</span>
              <span v-if="radarLetters[item.radar_status]" class="dc-radar" :class="'dc-radar--' + item.radar_status" :title="item.radar_label">{{ radarLetters[item.radar_status] }}</span>
            </div>
            <div class="dc-poster-info">
              <span class="dc-poster-title">{{ item.title }}</span>
              <span class="dc-poster-meta">{{ item.year || '年份待定' }}<template v-if="item.wish_count"> · 想看 {{ item.wish_count }}</template><template v-else-if="!activeRankKey && item.rank_order"> · #{{ item.rank_order }}</template></span>
            </div>
          </button>
        </div>
        <div v-else class="dc-rank-empty">
          <template v-if="!dashboardRankKeys.length">请在配置页「仪表显示」中选择要显示的榜单</template>
          <template v-else-if="onlyNew">该榜暂无未处理新片 <VBtn variant="text" size="small" @click="onlyNew = false">查看全部</VBtn></template>
          <template v-else>暂无榜单数据</template>
        </div>
      </section>
    </VCardText>
    <VDialog v-model="blacklistDialog" max-width="420">
      <VCard rounded="lg" class="dc-blacklist-dialog">
        <VCardTitle class="dc-blacklist-title">提词加黑名</VCardTitle>
        <VCardText><label class="dc-keyword-label">黑名单关键词<input :value="blacklistKeyword" class="dc-keyword-input" aria-label="黑名单关键词" maxlength="200" @input="blacklistKeyword = $event.target.value" @keydown.enter.prevent="confirmBlacklistObservation" /></label></VCardText>
        <VCardActions>
          <VBtn variant="text" size="small" @click="blacklistDialog = false">取消</VBtn>
          <VBtn variant="flat" color="warning" size="small" :disabled="!canManage || !blacklistKeyword.trim() || !!actionKey" :loading="actionKey.startsWith('blacklist_observation:')" @click="confirmBlacklistObservation">确认加黑名</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>
    <VDialog v-model="showDialog" max-width="420">
      <VCard rounded="lg" class="dc-action-dialog">
        <VCardItem class="dc-dialog-header">
          <template #prepend><VAvatar size="36" rounded="md" class="mr-2"><VImg v-if="dialogPoster()" :src="dialogPoster()" /><VIcon v-else icon="mdi-filmstrip" /></VAvatar></template>
          <VCardTitle class="dc-dialog-title">{{ dialogItem?.item?.title || '' }}</VCardTitle>
          <VCardSubtitle class="dc-dialog-subtitle">{{ dialogItem?.rk ? rankNameOf(dialogItem.rk, dialogItem.item) : '' }}</VCardSubtitle>
        </VCardItem>
        <VDivider />
        <VAlert v-if="dialogResolveError" type="warning" variant="tonal" density="compact" class="mx-3 mt-3" :text="dialogResolveError" />
        <VCardActions class="dc-dialog-actions">
          <VBtn variant="flat" color="primary" prepend-icon="mdi-plus-circle-outline" class="dc-dialog-action text-none" :disabled="dialogResolving" @click="doSubscribe">订阅</VBtn>
          <VBtn variant="tonal" prepend-icon="mdi-movie-open-outline" class="dc-dialog-action dc-dialog-action--tmdb text-none" :loading="dialogResolving" :disabled="dialogResolving || !tmdbIdOf(dialogItem?.item)" @click="doOpenTmdb">TMDB</VBtn>
          <VBtn :href="sourceButtonHref() || undefined" target="_blank" rel="noopener noreferrer" variant="tonal" :color="sourceButtonColor()" :prepend-icon="sourceButtonIcon()" :disabled="!sourceButtonUrl()" class="dc-dialog-action text-none" @click="openSource">{{ sourceButtonLabel() }}</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>
  </VCard>
</template>

<style scoped>
.dc-dash.dc-card.dc-card { container: dc-dash / inline-size; display: flex; flex-direction: column; width: 100%; max-width: 100%; height: 100%; max-height: 100%; min-height: 0; border-radius: 16px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); background: transparent; overflow: hidden; font-variant-numeric: tabular-nums; }
.dc-dash-header { display: flex; align-items: center; flex: 0 0 auto; min-height: 44px; gap: 8px; min-width: 0; padding: 4px 12px; flex-wrap: wrap; color: rgba(var(--v-theme-on-surface), 0.88); }
.dc-dash-icon { flex: 0 0 auto; color: rgba(var(--v-theme-on-surface), .5); }
.dc-dash-title { flex: 1 1 auto; font-size: 15px; font-weight: 600; white-space: nowrap; }
.dc-dash-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; margin-left: auto; }
.dc-dash-filter-pill, .dc-dash-obs-pill, .dc-rank-tab { color: rgba(var(--v-theme-on-surface), .72); font: inherit; font-size: 11px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 999px; padding: 4px 8px; cursor: pointer; background: rgba(var(--v-theme-on-surface), .035); white-space: nowrap; }
.dc-dash-filter-pill[aria-pressed="true"], .dc-rank-tab[aria-selected="true"] { color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .09); border-color: rgba(var(--v-theme-primary), .28); }
.dc-dash-obs-pill { color: rgb(var(--v-theme-warning)); background: rgba(var(--v-theme-warning), .09); }
.dc-progress-slot { height: 2px; flex: 0 0 2px; }
.dc-dash .dc-dash-body.dc-dash-body { flex: 1 1 auto; min-height: 0; min-width: 0; padding: 10px 12px 12px; overflow-x: hidden; overflow-y: auto; scrollbar-width: none; -ms-overflow-style: none; }
.dc-dash-body::-webkit-scrollbar { display: none; }
.dc-load-alert__content { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; }
.dc-rank-head { display: flex; align-items: center; font-size: 12px; font-weight: 600; margin-bottom: 6px; color: rgba(var(--v-theme-on-surface), 0.88); }
.dc-timeline { min-width: 0; margin-bottom: 12px; }
.dc-timeline-scroll { overflow-x: auto; overflow-y: hidden; overscroll-behavior-x: contain; scrollbar-width: none; -ms-overflow-style: none; }
.dc-timeline-scroll::-webkit-scrollbar { display: none; }
.dc-fade-right { -webkit-mask-image: linear-gradient(to right, #000 0, #000 calc(100% - 32px), transparent 100%); mask-image: linear-gradient(to right, #000 0, #000 calc(100% - 32px), transparent 100%); }
.dc-timeline-months, .dc-timeline-posters { display: flex; flex-wrap: nowrap; gap: 4px; width: max-content; }
.dc-timeline-months { gap: 12px; }
.dc-poster { display: block; flex: 0 0 60px; border-radius: 5px; overflow: hidden; }
.dc-ph { width: 60px; height: 90px; display: grid; place-items: center; color: rgba(var(--v-theme-on-surface), .35); background: rgba(var(--v-theme-on-surface), .06); }
.dc-rank-tabs { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 10px; scrollbar-width: none; -ms-overflow-style: none; }
.dc-rank-tabs::-webkit-scrollbar { display: none; }
.dc-rank-tab { display: flex; align-items: center; gap: 5px; }
.dc-rank-dot { width: 5px; height: 5px; border-radius: 50%; flex-shrink: 0; }
.dc-poster-strip { --dc-cols: 10; --dc-gap: 10px; display: flex; gap: var(--dc-gap); overflow-x: auto; scroll-behavior: smooth; scroll-snap-type: x proximity; padding-bottom: 4px; scrollbar-width: none; -ms-overflow-style: none; }
.dc-poster-strip::-webkit-scrollbar { display: none; }
.dc-poster-card { flex: 0 0 calc((100% - (var(--dc-cols) - 1) * var(--dc-gap)) / var(--dc-cols)); width: calc((100% - (var(--dc-cols) - 1) * var(--dc-gap)) / var(--dc-cols)); min-width: 0; padding: 0; text-align: left; cursor: pointer; background: transparent; border: 0; color: rgba(var(--v-theme-on-surface), 0.88); scroll-snap-align: start; }
.dc-poster-art { position: relative; aspect-ratio: 2 / 3; border-radius: 9px; overflow: hidden; background: rgba(var(--v-theme-on-surface), .05); transition: transform .15s; }
.dc-art-img.dc-art-img { position: absolute; inset: 0; width: 100%; height: 100%; }
.dc-poster-card:hover .dc-poster-art { transform: translateY(-2px); }
.dc-poster-placeholder { height: 100%; display: grid; place-items: center; color: rgba(var(--v-theme-on-surface), .3); }
.dc-poster-info { min-width: 0; }
.dc-poster-title { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 36px; margin-top: 6px; font-size: 12px; font-weight: 600; line-height: 18px; overflow-wrap: anywhere; }
.dc-poster-meta { display: block; font-size: 10px; color: rgba(var(--v-theme-on-surface), .55); }
.dc-poster-order, .dc-radar { position: absolute; padding: 2px 6px; border-radius: 5px; font-size: 11px; font-weight: 600; background: rgb(var(--v-theme-surface)); border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.dc-poster-order { top: 6px; left: 6px; max-width: calc(100% - 12px); overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.dc-radar { bottom: 6px; right: 6px; color: rgba(var(--v-theme-on-surface), .78); }
.dc-radar--in_library { color: rgb(var(--v-theme-info)); }
.dc-radar--subscribed { color: rgb(var(--v-theme-primary)); }
.dc-radar--observing { color: rgb(var(--v-theme-warning)); }
.dc-rank-empty { padding: 20px 4px; font-size: 12px; color: rgba(var(--v-theme-on-surface), .6); text-align: center; }
.dc-obs-drawer { border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); background: rgba(var(--v-theme-on-surface), .025); border-radius: 10px; padding: 10px; margin-bottom: 12px; }
.dc-obs-row { display: grid; grid-template-columns: 28px minmax(0, 1fr) auto; gap: 8px; align-items: center; padding-block: 6px; }
.dc-obs-poster { aspect-ratio: 2 / 3; display: grid; place-items: center; overflow: hidden; border-radius: 4px; }
.dc-obs-info { min-width: 0; font-size: 10px; color: rgba(var(--v-theme-on-surface), .6); }
.dc-obs-info strong { display: block; font-size: 12px; color: rgba(var(--v-theme-on-surface), .88); overflow-wrap: anywhere; }
.dc-obs-progress { height: 3px; border-radius: 3px; background: rgba(var(--v-theme-on-surface), .1); margin-block: 4px; overflow: hidden; }
.dc-obs-progress span { display: block; height: 100%; background: rgba(var(--v-theme-warning), .7); }
.dc-obs-actions { display: flex; flex-wrap: wrap; gap: 2px; }
.dc-blacklist-dialog.dc-blacklist-dialog { background: rgb(var(--v-theme-surface)); padding: 8px; }
.dc-blacklist-title.dc-blacklist-title { font-size: 16px; color: rgba(var(--v-theme-on-surface), .88); }
.dc-keyword-label { display: grid; gap: 8px; font-size: 12px; }
.dc-keyword-input { width: 100%; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 7px; padding: 8px; color: rgba(var(--v-theme-on-surface), .88); background: rgb(var(--v-theme-surface)); }
button:focus-visible, input:focus-visible, [tabindex]:focus-visible { outline: 2px solid rgba(var(--v-theme-primary), .6); outline-offset: -2px; }
@container dc-dash (min-width: 840px) {
  .dc-poster-strip--balanced { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; overflow-x: visible; }
  .dc-poster-strip--balanced .dc-poster-card { width: auto; flex: none; display: grid; grid-template-columns: 74px minmax(0, 1fr); gap: 10px; align-items: center; padding: 8px; border-radius: 10px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); background: rgba(var(--v-theme-on-surface), .025); }
  .dc-poster-strip--balanced .dc-poster-card:hover { background: rgba(var(--v-theme-on-surface), .05); }
  .dc-poster-strip--balanced .dc-poster-title { margin-top: 0; min-height: 0; font-size: 13px; }
  .dc-poster-strip--balanced .dc-poster-meta { margin-top: 4px; font-size: 11px; }
}
@container dc-dash (min-width: 1800px) { .dc-poster-strip { --dc-cols: 12; } }
@container dc-dash (max-width: 1440px) { .dc-poster-strip { --dc-cols: 9; } }
@container dc-dash (max-width: 1280px) { .dc-poster-strip { --dc-cols: 8; } }
@container dc-dash (max-width: 1120px) { .dc-poster-strip { --dc-cols: 7; } }
@container dc-dash (max-width: 960px) { .dc-poster-strip { --dc-cols: 6; } }
@container dc-dash (max-width: 800px) { .dc-poster-strip { --dc-cols: 5; } }
@container dc-dash (max-width: 640px) { .dc-poster-strip { --dc-cols: 4; } }
@container dc-dash (max-width: 600px) { .dc-obs-actions { grid-column: 2 / -1; } }
@container dc-dash (max-width: 460px) { .dc-poster-strip { --dc-cols: 3; } }
@container dc-dash (max-width: 360px) { .dc-dash-title { font-size: 14px; } }
@container dc-dash (max-width: 320px) { .dc-poster-strip { --dc-cols: 2; } }
.dc-action-dialog.dc-action-dialog { width: 100%; max-width: min(420px, calc(100vw - 48px)); max-height: calc(100dvh - 48px); border-radius: 10px; background: rgb(var(--v-theme-surface)); overflow-y: auto; scrollbar-width: none; -ms-overflow-style: none; font-variant-numeric: tabular-nums; }
.dc-action-dialog::-webkit-scrollbar { display: none; }
.dc-action-dialog .dc-dialog-header.dc-dialog-header { padding: 16px; min-width: 0; }
.dc-action-dialog .dc-dialog-title.dc-dialog-title { padding: 0; font-size: 15px; font-weight: 600; line-height: 1.5; white-space: normal; overflow-wrap: anywhere; }
.dc-action-dialog .dc-dialog-subtitle.dc-dialog-subtitle { padding: 0; margin-top: 2px; font-size: 12px; white-space: normal; overflow-wrap: anywhere; }
.dc-action-dialog .dc-dialog-actions.dc-dialog-actions { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; padding: 12px 16px 16px; }
.dc-action-dialog .dc-dialog-action.dc-dialog-action { min-width: 0; min-height: 36px; height: 36px; margin: 0; padding-inline: 8px; font-size: 13px; letter-spacing: normal; }
.dc-dialog-action--tmdb { color: rgb(var(--v-theme-info)); }
@media (max-width: 400px) { .dc-action-dialog .dc-dialog-actions.dc-dialog-actions { grid-template-columns: minmax(0, 1fr); } }
</style>
