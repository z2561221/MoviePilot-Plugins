<script setup>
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
    if (showDialog.value) { showDialog.value = false; return true }
    return false
  } })

const {
  rankColorOf,
  rankIconStyle,
  rankNameOf,
  load,
  refreshDashboard,
  showActionDialog,
  markTimelineImageFailed,
  dialogPoster,
  doSubscribe,
  sourceButtonColor,
  sourceButtonIcon,
  sourceButtonLabel,
  sourceButtonUrl,
  sourceButtonAppUrl,
  sourceButtonHref,
  openSource,
  doOpenTmdb,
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
  timelineImageFailed,
  timelineGroups,
  canManage,
  permissionError,
  mediaTypeOf,
  tmdbIdOf,
} = useDashboardRuntime(host.props)
</script>

<template>
  <VCard class="dc-card dc-dash" variant="flat">
    <div class="dc-dash-header">
      <VIcon icon="mdi-book-open-page-variant-outline" size="18" class="dc-dash-icon" />
      <span class="dc-dash-title">豆瓣中心</span>
      <VBtn v-if="props.allowRefresh" variant="text" size="small" prepend-icon="mdi-refresh" class="dc-dash-refresh text-none" :loading="refreshing" :disabled="!canManage" :title="canManage ? '刷新榜单' : permissionError || '刷新榜单需要管理员权限'" aria-label="刷新榜单" @click="refreshDashboard">刷新</VBtn>
    </div>
    <VDivider />
    <div class="dc-progress-slot"><VProgressLinear v-if="loading || folioLoading" indeterminate color="primary" height="2" aria-label="正在刷新" /></div>
    <VCardText class="dc-dash-body" tabindex="0" role="region" aria-label="追影时间线与榜单">
      <VAlert v-if="loadError" type="warning" variant="tonal" density="compact" class="mb-2 dc-load-alert">
        <div class="dc-load-alert__content">
          <span>{{ loadError }}</span>
          <VBtn variant="text" size="small" prepend-icon="mdi-refresh" class="text-none" :loading="loading || folioLoading" @click="load">重试</VBtn>
        </div>
      </VAlert>
      <VAlert v-if="subscribeResult" :type="subscribeResult.includes('失败') ? 'error' : 'success'" variant="tonal" class="mb-2" :text="subscribeResult" density="compact" closable @click:close="subscribeResult = ''" />
      <VAlert v-if="refreshResult" :type="refreshResult.includes('已刷新') ? 'success' : 'error'" variant="tonal" class="mb-2" :text="refreshResult" density="compact" closable @click:close="refreshResult = ''" />

      <div v-if="timelineGroups.length" class="mb-3">
        <div class="dc-rank-grid">
          <div class="dc-rank-cell dc-tl-cell" style="grid-column: 1 / -1">
            <div class="dc-rank-head"><VIcon icon="mdi-timeline-clock-outline" size="14" class="mr-1" />追影时间线</div>
            <div class="dc-rank-body">
              <div class="dc-timeline-scroll">
                <div class="dc-timeline-months">
                  <div v-for="group in timelineGroups" :key="group.monthKey" class="dc-timeline-month">
                    <div class="text-caption text-medium-emphasis mb-1" style="font-size: 11px">{{ group.label }} <VChip size="x-small" variant="tonal">{{ group.items.length }}</VChip></div>
                    <div class="dc-timeline-posters">
                      <a
                        v-for="item in group.items"
                        :key="item.key"
                        :href="doubanDispatchUrl(item.subject_id, item.type)"
                        target="_blank"
                        rel="noopener noreferrer"
                        class="dc-poster"
                        :title="item.subject_name"
                      >
                        <VImg v-if="item.poster && !timelineImageFailed[item.key]" :src="item.poster" width="60" height="90" cover class="rounded" @error="markTimelineImageFailed(item.key)" />
                        <div v-else class="dc-ph"><VIcon icon="mdi-filmstrip" size="14" /></div>
                      </a>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="config.dashboard_rank_keys && config.dashboard_rank_keys.length">
        <div class="dc-rank-grid">
          <div v-for="rk in config.dashboard_rank_keys.slice(0, 6)" :key="rk" class="dc-rank-cell">
            <div class="dc-rank-head"><VIcon icon="mdi-format-list-numbered" size="15" :style="rankIconStyle(rk)" class="mr-1" /><span>{{ rankNameOf(rk, rankHistory[rk]?.[0]) }}</span></div>
            <div class="dc-rank-body">
              <div v-for="(item, i) in (rankHistory[rk] || []).slice(0, 5)" :key="i" class="dc-rank-row" :title="item.title" @click="showActionDialog(rk, item)">
                <VAvatar rounded="sm" class="dc-rank-poster"><VImg v-if="item.poster" :src="toPosterThumbnail(item.poster)" cover /><VIcon v-else icon="mdi-filmstrip" size="13" /></VAvatar>
                <span class="dc-rank-title">{{ item.title }}</span>
                <span v-if="rk === 'coming' && item.wish_count" class="dc-rank-wish">{{ item.wish_count }}</span>
              </div>
              <div v-if="!(rankHistory[rk] || []).length" class="text-center text-medium-emphasis py-2 text-caption">暂无数据</div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="!loading && !folioLoading && !config.dashboard_rank_keys?.length && !timelineGroups.length" class="text-center text-medium-emphasis py-4 text-caption">
        请在配置页「仪表显示」中选择要显示的榜单
      </div>
    </VCardText>
    <VDialog v-model="showDialog" max-width="420">
      <VCard rounded="lg" class="dc-action-dialog">
        <VCardItem class="dc-dialog-header">
          <template #prepend>
            <VAvatar size="36" rounded="md" class="mr-2">
              <VImg v-if="dialogPoster()" :src="dialogPoster()" />
              <VIcon v-else icon="mdi-filmstrip" />
            </VAvatar>
          </template>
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
.dc-dash-header { display: flex; align-items: center; flex: 0 0 44px; gap: 8px; min-width: 0; padding: 0 12px; color: rgba(var(--v-theme-on-surface), 0.88); }
.dc-dash-icon { flex: 0 0 auto; color: rgba(var(--v-theme-on-surface), .5); }
.dc-dash-title { flex: 1 1 auto; min-width: 0; font-size: 15px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dc-dash-refresh { flex: 0 0 auto; }
.dc-progress-slot { height: 2px; flex: 0 0 2px; }
.dc-dash .dc-dash-body.dc-dash-body { flex: 1 1 auto; min-height: 0; min-width: 0; padding: 10px 12px 12px; overflow-x: hidden; overflow-y: auto; scrollbar-width: none; -ms-overflow-style: none; }
.dc-dash-body::-webkit-scrollbar { display: none; }
.dc-dash-body:focus-visible { outline: 2px solid rgba(var(--v-theme-primary), .5); outline-offset: -2px; }
.dc-load-alert__content { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; font-size: 12px; }
.dc-load-alert__content span { min-width: 0; overflow-wrap: anywhere; }
.dc-poster { position: relative; text-decoration: none; transition: transform .15s; display: block; border-radius: 4px; overflow: hidden; }
.dc-poster:hover { transform: translateY(-2px); }
.dc-ph { width: 60px; height: 90px; display: flex; align-items: center; justify-content: center; background: rgba(var(--v-theme-on-surface), .05); color: rgba(var(--v-theme-on-surface), .25); border-radius: 4px; }
.dc-rank-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; width: 100%; max-width: 100%; min-width: 0; overflow-x: hidden; }
.dc-rank-cell { border: 1px solid rgba(var(--v-theme-on-surface), 0.07); border-radius: 8px; padding: 6px; min-width: 0; max-width: 100%; background: rgba(var(--v-theme-on-surface), 0.02); }
.dc-tl-cell { overflow: hidden; max-width: 100%; }
.dc-rank-head { display: flex; align-items: center; gap: 2px; min-width: 0; font-size: 12px; font-weight: 600; margin-bottom: 3px; padding-bottom: 3px; border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.07); color: rgba(var(--v-theme-on-surface), .78); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dc-rank-head > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.dc-rank-body { display: flex; flex-direction: column; gap: 1px; min-width: 0; max-width: 100%; }
.dc-timeline-scroll { width: 100%; max-width: 100%; min-width: 0; overflow-x: auto; overflow-y: hidden; overscroll-behavior-x: contain; overscroll-behavior-y: auto; touch-action: pan-x; scrollbar-width: none; -ms-overflow-style: none; }
.dc-timeline-scroll::-webkit-scrollbar { display: none; }
.dc-timeline-months { display: flex; flex-wrap: nowrap; gap: 8px; width: max-content; min-width: 100%; }
.dc-timeline-month { flex: 0 0 auto; min-width: 0; }
.dc-timeline-posters { display: flex; flex-wrap: nowrap; gap: 3px; }
.dc-rank-row { display: flex; align-items: center; gap: 3px; min-height: 40px; padding: 2px 3px; border-radius: 4px; cursor: pointer; font-size: 12px; line-height: 1.4; transition: background .12s; overflow: hidden; }
.dc-rank-row:hover { background: rgba(var(--v-theme-on-surface), .04); }
.dc-rank-poster { flex: 0 0 24px !important; width: 24px !important; height: 36px !important; min-width: 24px; min-height: 36px; aspect-ratio: 2 / 3; border-radius: 3px !important; background: rgba(var(--v-theme-on-surface), .08); overflow: hidden; }
.dc-rank-title { display: -webkit-box; flex: 1 1 auto; min-width: 0; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; white-space: normal; overflow-wrap: anywhere; }
.dc-rank-wish { flex: 0 0 auto; color: rgba(var(--v-theme-on-surface), .45); font-size: 11px; white-space: nowrap; font-variant-numeric: tabular-nums; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
.dc-action-dialog.dc-action-dialog { width: 100%; max-width: min(420px, calc(100vw - 48px)); max-height: calc(100dvh - 48px); border-radius: 10px; overflow-y: auto; scrollbar-width: none; font-variant-numeric: tabular-nums; }
.dc-action-dialog::-webkit-scrollbar { display: none; }
.dc-action-dialog .dc-dialog-header.dc-dialog-header { padding: 16px; min-width: 0; }
.dc-action-dialog .dc-dialog-title.dc-dialog-title { padding: 0; font-size: 15px; font-weight: 600; line-height: 1.5; white-space: normal; overflow-wrap: anywhere; }
.dc-action-dialog .dc-dialog-subtitle.dc-dialog-subtitle { padding: 0; margin-top: 2px; font-size: 12px; white-space: normal; overflow-wrap: anywhere; }
.dc-action-dialog .dc-dialog-actions.dc-dialog-actions { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; padding: 12px 16px 16px; }
.dc-action-dialog .dc-dialog-action.dc-dialog-action { min-width: 0; min-height: 36px; height: 36px; margin: 0; padding-inline: 8px; font-size: 13px; letter-spacing: normal; }
.dc-dialog-action--tmdb { color: #0288d1 !important; color: color-mix(in srgb, #0288d1 78%, rgb(var(--v-theme-on-surface)) 22%) !important; }
@media (max-width: 960px) { .dc-rank-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 600px) { .dc-rank-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; } }
@media (max-width: 360px) { .dc-rank-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 400px) { .dc-action-dialog .dc-dialog-actions.dc-dialog-actions { grid-template-columns: minmax(0, 1fr); } }
@container dc-dash (max-width: 960px) { .dc-rank-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@container dc-dash (max-width: 600px) { .dc-rank-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } .dc-dash-title { font-size: 14px; } }
@container dc-dash (max-width: 360px) { .dc-rank-grid { grid-template-columns: minmax(0, 1fr); } }
</style>
