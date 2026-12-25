<script setup>
import { computed, ref } from 'vue'
import { formatTime, statusMetaFor, fitScoreText, mediaTypeLabel } from './rankDisplay.js'
import {
  historyTriggerText,
} from './historyDisplay.js'

const props = defineProps({
  state: { type: Object, required: true },
  page: { type: Number, required: true },
  pageSize: { type: Number, required: true },
})
const emit = defineEmits(['change'])
const { state } = props
const operation = computed(() => state.operations['board-history'])
const boardHistoryPages = computed(() => Math.max(1, Math.ceil((state.boardHistoryMeta.value.total || 0) / props.pageSize)))
const expandedBoardHistoryKeys = ref(new Set())

function boardHistoryKey(item) {
  const board = item?.board || {}
  return `${board.run_id || ''}:${board.generated_at || ''}`
}
function boardHistoryBoard(item) { return item?.board || {} }
function boardHistoryRun(item) { return item?.run || {} }
function isBoardHistoryExpanded(item) { return expandedBoardHistoryKeys.value.has(boardHistoryKey(item)) }
function toggleBoardHistory(item) {
  const key = boardHistoryKey(item)
  const next = new Set(expandedBoardHistoryKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedBoardHistoryKeys.value = next
}
</script>

<template>
  <section class="ar-page__pane">
    <div class="ar-page__section-head">
      <div>
        <div class="ar-page__section-title">历史榜单</div>
        <div class="ar-page__section-desc">只读查看每一轮生成时的完整前5名，保留当时的理由与评分。</div>
      </div>
      <VChip size="small" variant="tonal">{{ state.boardHistoryMeta.value.total || 0 }} 轮</VChip>
    </div>

    <VAlert density="compact" v-if="state.boardHistoryMeta.value.notice" type="info" variant="tonal" class="mb-3">
      {{ state.boardHistoryMeta.value.notice }}
    </VAlert>
    <VAlert v-if="operation?.error" type="error" density="compact" variant="tonal" class="mb-3">
      {{ operation.error.message }}
      <template #append><VBtn variant="text" size="small" @click="emit('change', page)">重试</VBtn></template>
    </VAlert>
    <VEmptyState class="ar-page__empty"
      v-if="!state.boardHistory.value.length"
      icon="mdi-view-list-outline"
      title="暂无历史榜单"
      text="榜单生成后，这里会保存每一轮的完整内容。"
    />
    <template v-else>
      <div class="ar-page__board-history-list">
        <article
          v-for="entry in state.boardHistory.value"
          :key="boardHistoryKey(entry)"
          class="ar-page__board-history-item"
        >
          <div class="ar-page__board-history-head">
            <div class="ar-page__history-time">
              <VIcon icon="mdi-clock-outline" size="17" color="primary" />
              <strong>{{ formatTime(boardHistoryRun(entry).finished_at || boardHistoryBoard(entry).generated_at) }}</strong>
              <span>新推荐 {{ entry.new_count ?? 0 }} 条</span>
              <span>上轮重合 {{ entry.overlap_count ?? 0 }} 条</span>
              <span>回归 {{ entry.return_count ?? entry.returning_count ?? 0 }} 条</span>
            </div>
            <VChip size="small" :color="statusMetaFor(boardHistoryBoard(entry).status || boardHistoryRun(entry).status).color" variant="tonal">
              {{ statusMetaFor(boardHistoryBoard(entry).status || boardHistoryRun(entry).status).text }}
            </VChip>
          </div>
          <div class="ar-page__board-history-summary">
            <span>{{ boardHistoryBoard(entry).recommendations?.length || 0 }} 条推荐</span>
            <span v-if="boardHistoryBoard(entry).message">{{ boardHistoryBoard(entry).message }}</span>
            <VBtn class="ar-page__history-toggle" size="x-small" variant="text" :aria-expanded="isBoardHistoryExpanded(entry)" :append-icon="isBoardHistoryExpanded(entry) ? 'mdi-chevron-up' : 'mdi-chevron-down'" @click="toggleBoardHistory(entry)">
              {{ isBoardHistoryExpanded(entry) ? '收起榜单' : '展开榜单' }}
            </VBtn>
          </div>
          <div class="ar-page__board-history-metrics">
            <span>触发：{{ historyTriggerText(entry) }}</span>
            <span>重合率 {{ Math.round(Number(entry.previous_overlap_rate || 0) * 100) }}%</span>
            <span>近五轮均值 {{ Math.round(Number(entry.recent_average_overlap_rate || 0) * 100) }}%</span>
            <span v-if="entry.exposed">已曝光 {{ entry.exposure_count || 0 }} 次{{ entry.interacted ? ' · 有操作' : ' · 无操作' }}</span>
            <span v-else>未确认曝光</span>
          </div>
          <div v-if="isBoardHistoryExpanded(entry)" class="ar-page__board-history-detail">
            <div
              v-for="item in (boardHistoryBoard(entry).recommendations || []).slice(0, 5)"
              :key="`${boardHistoryKey(entry)}:${item.candidate_id}`"
              class="ar-page__board-history-rank"
            >
              <div class="ar-page__rank" :class="{ 'ar-page__rank--top': item.rank <= 3 }">{{ item.rank }}</div>
              <div class="ar-page__poster ar-page__poster--history">
                <VImg width="100%" height="100%" v-if="item.poster_path" :src="item.poster_path" :alt="`${item.title} 海报`" cover>
                  <template #error><div class="ar-page__poster-error"><VIcon icon="mdi-image-off-outline" size="22" /></div></template>
                </VImg>
                <VIcon v-else icon="mdi-image-off-outline" size="22" />
              </div>
              <div class="ar-page__board-history-copy">
                <div class="ar-page__title-row">
                  <div class="ar-page__media-title">{{ item.title || '未命名作品' }}</div>
                  <VChip size="x-small" variant="tonal">{{ mediaTypeLabel(item.media_type) }}</VChip>
                  <VChip v-if="item.history_state === 'new'" size="x-small" color="success" variant="tonal">本轮新入榜</VChip>
                  <VChip v-else size="x-small" variant="outlined">历史再推荐</VChip>
                  <VChip v-if="item.selection_source === 'returning'" size="x-small" color="info" variant="tonal">回归推荐</VChip>
                </div>
                <div class="ar-page__meta-row"><span>{{ item.year || '年份未知' }}</span></div>
                <div class="ar-page__rank-copy">
                  <span class="ar-page__copy-label">推荐：</span>
                  <span class="ar-page__copy-text">{{ item.reason || item.summary || '暂无推荐理由' }}</span>
                </div>
                <div class="ar-page__rank-copy ar-page__rank-copy--muted">
                  <span class="ar-page__copy-text">{{ fitScoreText(item) }}</span>
                </div>
              </div>
            </div>
          </div>
        </article>
      </div>
      <VPagination :model-value="page" :length="boardHistoryPages" density="compact" total-visible="7" class="mt-3" @update:model-value="emit('change', $event)" />
    </template>
  </section>
</template>

<style scoped>
.ar-page__poster { position: relative; width: 50px; height: 75px; display: grid; place-items: center; overflow: hidden; border-radius: 7px; background: rgba(var(--v-theme-on-surface), .05); }
.ar-page__poster-error { width: 100%; height: 100%; display: grid; place-items: center; }
.ar-page__rank { display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; font-size: 12px; background: rgba(var(--v-theme-on-surface), .06); }
.ar-page__rank--top { color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .1); }
.ar-page__media-title { display: block; font-size: 13px; font-weight: 700; overflow-wrap: anywhere; }
.ar-page__meta-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; margin-top: 5px; font-size: 11px; }
.ar-page__title-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.ar-page__rank-copy { display: grid; grid-template-columns: 34px minmax(0, 1fr); gap: 5px; margin-top: 10px; font-size: 13px; line-height: 1.65; }
.ar-page__rank-copy--muted { color: inherit; opacity: .82; }
.ar-page__copy-label { flex: 0 0 auto; white-space: nowrap; font-size: 11px; font-weight: 600; color: rgba(255, 255, 255, .74); }
.ar-page__copy-text { display: block; overflow: visible; -webkit-line-clamp: initial; min-width: 0; overflow-wrap: anywhere; white-space: pre-line; }
.ar-page__board-history-item::before { content: ''; position: absolute; top: 22px; left: -23px; width: 8px; height: 8px; border-radius: 50%; background: rgb(var(--v-theme-primary)); box-shadow: 0 0 0 4px rgba(var(--v-theme-primary), .08); }
.ar-page__board-history-list { display: flex; flex-direction: column; gap: 16px; padding-left: 18px; border-left: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-page__board-history-item { position: relative; padding: 12px 14px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; background: transparent; }
.ar-page__board-history-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.ar-page__board-history-summary { display: flex; align-items: center; gap: 10px; margin-top: 7px; color: rgba(var(--v-theme-on-surface), .6); font-size: 11px; }
.ar-page__board-history-summary > span:nth-child(2) { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-page .ar-page__history-toggle.ar-page__history-toggle { margin-left: auto; }
.ar-page__board-history-metrics { display: flex; flex-wrap: wrap; gap: 5px 12px; margin-top: 7px; color: rgba(var(--v-theme-on-surface), .58); font-size: 11px; line-height: 1.45; }
.ar-page__board-history-metrics span { overflow-wrap: anywhere; }
.ar-page__board-history-detail { display: grid; gap: 7px; margin-top: 8px; padding-top: 9px; border-top: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .62)); }
.ar-page__board-history-rank { display: grid; grid-template-columns: 30px 44px minmax(0, 1fr); gap: 9px; align-items: center; min-width: 0; padding: 7px 8px; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .68)); border-radius: 8px; background: transparent; }
.ar-page__poster--history { width: 44px; height: 66px; }
.ar-page__board-history-copy { min-width: 0; }
.ar-page__board-history-copy .ar-page__title-row { flex-wrap: wrap; }
.ar-page__board-history-copy .ar-page__media-title { font-size: 13px; }
.ar-page__board-history-copy .ar-page__rank-copy { margin-top: 4px; }
@container ar-page (max-width: 760px) {
  .ar-page__poster { width: 38px; height: 56px; grid-row: 1 / 3; }
  .ar-page__meta-row { display: none; }
  .ar-page__media-title { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 12px; }
}
@media (max-width: 760px) {
  .ar-page__rank-copy { grid-template-columns: 34px minmax(0, 1fr); }
  .ar-page__board-history-head, .ar-page__board-history-summary { align-items: flex-start; }
  .ar-page__board-history-item { padding: 10px; }
}
</style>
