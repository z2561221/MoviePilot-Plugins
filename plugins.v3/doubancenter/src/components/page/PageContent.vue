<script setup>
defineProps({
  canManage: { type: Boolean, default: false },
  page: { type: Object, required: true },
})
</script>

<template>
  <template v-if="page.archivePage">
    <div class="dc-section dc-section--archive">
      <div class="dc-section-title mb-2"><VIcon icon="mdi-archive-outline" size="16" class="dc-section-icon" />归档记录 <span class="text-caption font-weight-regular text-medium-emphasis">（共 {{ page.archiveData.total || 0 }} 条）</span></div>
      <div v-if="page.archiveData.items && page.archiveData.items.length" class="dc-history-list">
        <div v-for="(item, i) in page.archiveData.items" :key="item.id || i" class="dc-history-row dc-archive-row">
          <VAvatar rounded="sm" class="dc-history-poster mr-2 flex-shrink-0" :color="page.archiveColor(item)" variant="tonal">
            <VImg v-if="page.archivePoster(item)" :src="page.archivePoster(item)" cover />
            <VIcon v-else :icon="page.archiveIcon(item)" size="14" />
          </VAvatar>
          <div class="dc-history-info">
            <div class="dc-history-title">{{ page.archiveTitle(item) }}</div>
            <div class="dc-history-meta">
              <VChip size="x-small" :color="page.archiveColor(item)" variant="tonal" class="dc-meta-chip mr-1">{{ page.archiveSourceName(item) }}</VChip>
              <VChip v-if="page.archiveRankName(item)" size="x-small" :style="page.rankChipStyle(page.archiveRankKey(item))" variant="tonal" class="dc-rank-chip mr-1">{{ page.archiveRankName(item) }}</VChip>
              <span class="text-caption text-medium-emphasis">{{ page.archiveTime(item) ? page.archiveTime(item).split(' ')[0] : '' }}</span>
              <span v-if="item.archived_at" class="text-caption text-medium-emphasis">归档 {{ item.archived_at.split(' ')[0] }}</span>
            </div>
          </div>
          <VChip size="x-small" :color="page.archiveColor(item)" variant="tonal" class="dc-row-status">{{ page.archiveStatus(item) }}</VChip>
          <VBtn :disabled="!canManage" icon="mdi-restore" variant="text" size="x-small" color="primary" class="dc-row-action" :loading="page.actionKey === page.rowKey('archive-restore', item, i)" @click="page.restoreArchive(item, i)" title="恢复归档" aria-label="恢复归档" />
          <VBtn :disabled="!canManage" icon="mdi-delete-outline" variant="text" size="x-small" color="error" class="dc-row-action" :loading="page.actionKey === page.rowKey('archive-delete', item, i)" @click="page.requestDeleteArchive(item, i)" title="彻底删除" aria-label="彻底删除" />
        </div>
      </div>
      <div v-else-if="!page.loading" class="text-center text-medium-emphasis py-4 text-caption">暂无归档记录</div>
      <div v-if="page.archiveData.total_pages > 1" class="dc-pagination">
        <VBtn icon="mdi-chevron-left" variant="text" size="small" title="上一页" aria-label="上一页" :disabled="page.archiveData.page <= 1" @click="page.goArchivePage(page.archiveData.page - 1)" />
        <span class="dc-pagination-label">{{ page.archiveData.page }} / {{ page.archiveData.total_pages }}</span>
        <VBtn icon="mdi-chevron-right" variant="text" size="small" title="下一页" aria-label="下一页" :disabled="page.archiveData.page >= page.archiveData.total_pages" @click="page.goArchivePage(page.archiveData.page + 1)" />
      </div>
    </div>
  </template>

  <template v-else>
    <div v-if="page.stats" class="dc-section dc-section--stats">
      <div class="dc-section-title mb-2"><VIcon icon="mdi-chart-box-outline" size="16" class="dc-section-icon" />订阅统计</div>
      <div class="dc-stats-grid">
        <div class="dc-stat-card"><div class="dc-stat-value">{{ page.stats.total || 0 }}</div><div class="dc-stat-label">总订阅数</div></div>
        <div class="dc-stat-card"><div class="dc-stat-value">{{ page.stats.month_new || 0 }}</div><div class="dc-stat-label">本月新增</div></div>
        <div v-for="item in (page.stats.rank_stats || [])" :key="item.key" class="dc-stat-card">
          <div class="dc-stat-value" >{{ item.count }}</div>
          <div class="dc-stat-label">{{ item.name || page.rankNameOf(item.key) }}</div>
        </div>
      </div>
    </div>

    <div v-if="page.rankHistory && Object.keys(page.rankHistory).length" class="dc-section dc-section--rank">
      <div class="dc-section-title mb-2"><VIcon icon="mdi-format-list-numbered" size="16" class="dc-section-icon" />榜单快照 <button type="button" class="dc-unsubscribed-pill" :aria-pressed="page.onlyUnsubscribed" @click="page.onlyUnsubscribed = !page.onlyUnsubscribed">仅看未订</button> <span class="text-caption font-weight-regular text-medium-emphasis">（点击条目订阅或打开来源）</span></div>
      <div class="dc-rank-grid dc-rank-grid--snapshot">
        <div v-for="[key, items] in Object.entries(page.rankHistory)" :key="key" class="dc-rank-card">
          <div class="dc-rank-head"><VIcon icon="mdi-format-list-numbered" size="15" :style="page.rankIconStyle(key)" class="mr-1" /><span>{{ page.rankNameOf(key, items?.[0]) }}</span></div>
          <template v-if="page.visibleRankItems(items).length">
            <div v-for="(item, i) in page.visibleRankItems(items)" :key="`${key}-${i}`" class="dc-rank-row" title="订阅 / 打开详情" @click="page.showActionDialog(key, item)">
              <VAvatar rounded="sm" class="dc-rank-poster"><VImg v-if="item.poster" :src="page.toPosterThumbnail(item.poster)" cover /><VIcon v-else icon="mdi-filmstrip" size="13" /></VAvatar>
              <span class="dc-rank-title">{{ item.title || '' }}</span>
              <span v-if="page.radarLetters[item.radar_status]" class="dc-radar-micro" :title="item.radar_label">{{ page.radarLetters[item.radar_status] }}</span>
              <span v-if="key === 'coming' && item.wish_count" class="dc-rank-wish">{{ item.wish_count }}</span>
            </div>
          </template>
          <div v-else class="dc-rank-empty">{{ page.onlyUnsubscribed ? '该榜暂无未订条目' : '暂无榜单数据' }}</div>
        </div>
      </div>
    </div>

    <div class="dc-section dc-section--blacklist">
      <div class="dc-section-title mb-2 dc-title-with-chips">
        <VIcon icon="mdi-block-helper" size="16" class="dc-section-icon" />黑名拦截
        <span class="text-caption font-weight-regular text-medium-emphasis">（关键词 {{ page.blacklistKeywords.length }} 个，最近命中 {{ page.blacklistEntries.length }} 条）</span>
        <VChip v-for="(word, i) in page.blacklistKeywords" :key="`${word}-${i}`" size="x-small" color="error" variant="tonal" class="dc-blacklist-chip">{{ word }}</VChip>
      </div>
      <div v-if="page.blacklistEntries && page.blacklistEntries.length" class="dc-history-list">
        <div v-for="(item, i) in page.blacklistEntries" :key="i" class="dc-history-row dc-status-row">
          <VAvatar size="28" class="mr-2 flex-shrink-0" color="error" variant="tonal"><VIcon icon="mdi-block-helper" size="14" /></VAvatar>
          <div class="dc-history-info"><div class="dc-history-title">{{ item.title || '未命名条目' }}</div><div class="dc-history-meta"><span class="text-caption text-medium-emphasis">{{ item.time || '' }}</span></div></div>
          <VChip size="x-small" color="error" variant="tonal" class="dc-row-status">{{ item.detail || item.reason || '黑名拦截' }}</VChip>
          <VBtn :disabled="!canManage" icon="mdi-delete-outline" variant="text" size="x-small" color="error" class="dc-row-action" :loading="page.actionKey === page.rowKey('log', item, i)" @click="page.deleteAntiCheatLog(item, i)" title="删除黑名记录" aria-label="删除黑名记录" />
        </div>
      </div>
      <div v-else-if="!page.loading" class="text-center text-medium-emphasis py-4 text-caption">暂无被黑名单筛选的条目</div>
    </div>

    <div class="dc-section dc-section--observe">
      <div class="dc-section-title mb-2"><VIcon icon="mdi-clock-outline" size="16" class="dc-section-icon" />订阅待定 <span class="text-caption font-weight-regular text-medium-emphasis">（待自动订阅 {{ page.pendingObservations.length }} 条）</span></div>
      <div v-if="page.pendingObservations && page.pendingObservations.length" class="dc-history-list">
        <div v-for="(item, i) in page.pendingObservations" :key="item.unique || i" class="dc-history-row dc-observation-row dc-history-row--clickable" @click="page.showActionDialog(item.rank_key, item)">
          <div class="dc-observation-poster"><VImg v-if="item.poster" :src="page.toPosterThumbnail(item.poster)" cover /><VIcon v-else icon="mdi-clock-outline" size="18" /></div>
          <div class="dc-history-info">
            <div class="dc-history-title">{{ item.title }}</div>
            <div class="dc-history-meta"><VChip size="x-small" :style="page.rankChipStyle(item.rank_key)" variant="tonal" class="dc-rank-chip mr-1">{{ item.rank_name || page.rankNameOf(item.rank_key, item) }}</VChip><span class="dc-observation-days">待定期 {{ item.elapsed_days || 0 }} / {{ item.observe_days || 0 }} 天</span></div>
            <div class="dc-obs-progress" role="progressbar" aria-label="待定进度" :aria-valuenow="Math.round(page.observationProgress(item) * 100)" aria-valuemin="0" aria-valuemax="100"><span :class="{ 'dc-obs-progress--ready': page.observationProgress(item) >= 1 }" :style="{ width: page.observationProgress(item) * 100 + '%' }" /></div>
            <div class="dc-observation-trends"><VChip v-if="item.trend_label" size="x-small" variant="tonal" class="dc-trend-chip">{{ item.trend_label }}</VChip><VChip size="x-small" color="warning" variant="tonal">剩余 {{ item.remaining_days || 0 }} 天</VChip></div>
          </div>
          <div class="dc-observation-actions">
            <VBtn :disabled="!canManage || !!page.actionKey" icon="mdi-rocket-launch-outline" variant="text" size="x-small" color="primary" :loading="page.actionKey === page.rowKey('obs-promote', item, i)" @click.stop="page.promoteObservation(item, i)" title="提前订阅" aria-label="提前订阅" />
            <VBtn :disabled="!canManage || !!page.actionKey" icon="mdi-block-helper" variant="text" size="x-small" color="warning" :loading="page.actionKey === page.rowKey('obs-blacklist', item, i)" @click.stop="page.openBlacklistDialog(item, i)" title="提词加黑名" aria-label="提词加黑名" />
            <VBtn :disabled="!canManage" icon="mdi-delete-outline" variant="text" size="x-small" color="error" :loading="page.actionKey === page.rowKey('obs', item, i)" @click.stop="page.deleteObservation(item, i)" title="忽略" aria-label="忽略" />
          </div>
        </div>
      </div>
      <div v-else-if="!page.loading" class="text-center text-medium-emphasis py-4 text-caption">暂无订阅待定条目</div>
    </div>

    <div class="dc-section dc-section--history">
      <div class="dc-section-title mb-2"><VIcon icon="mdi-history" size="16" class="dc-section-icon" />订阅历史 <span class="text-caption font-weight-regular text-medium-emphasis">（共 {{ page.historyData.total }} 条）</span></div>
      <div v-if="page.historyData.items && page.historyData.items.length" class="dc-history-list">
        <div v-for="(item, i) in page.historyData.items" :key="i" class="dc-history-row dc-status-row">
          <VAvatar rounded="sm" class="dc-history-poster mr-2 flex-shrink-0"><VImg v-if="item.poster" :src="page.toPosterThumbnail(item.poster)" cover /><VIcon v-else icon="mdi-filmstrip" size="14" /></VAvatar>
          <div class="dc-history-info">
            <div class="dc-history-title">{{ item.title }}</div>
            <div class="dc-history-meta"><VChip size="x-small" :style="page.rankChipStyle(item.rank_key)" variant="tonal" class="dc-rank-chip mr-1">{{ item.rank_name || page.rankNameOf(item.rank_key, item) }}</VChip><span class="text-caption text-medium-emphasis">{{ item.time ? item.time.split(' ')[0] : '' }}</span></div>
          </div>
          <VChip size="x-small" :color="item.status === 'failed' ? 'error' : 'success'" variant="tonal" class="dc-row-status">{{ item.status === 'failed' ? '订阅失败' : '订阅成功' }}</VChip>
          <VBtn :disabled="!canManage" icon="mdi-delete-outline" variant="text" size="x-small" color="error" class="dc-row-action" :loading="page.actionKey === page.rowKey('sub', item, i)" @click="page.deleteSubscribeHistory(item, i)" title="删除订阅历史" aria-label="删除订阅历史" />
        </div>
      </div>
      <div v-else-if="!page.loading" class="text-center text-medium-emphasis py-4 text-caption">暂无订阅记录</div>
      <div v-if="page.historyData.total_pages > 1" class="dc-pagination">
        <VBtn icon="mdi-chevron-left" variant="text" size="small" title="上一页" aria-label="上一页" :disabled="page.historyData.page <= 1" @click="page.goPage(page.historyData.page - 1)" />
        <span class="dc-pagination-label">{{ page.historyData.page }} / {{ page.historyData.total_pages }}</span>
        <VBtn icon="mdi-chevron-right" variant="text" size="small" title="下一页" aria-label="下一页" :disabled="page.historyData.page >= page.historyData.total_pages" @click="page.goPage(page.historyData.page + 1)" />
      </div>
    </div>

    <div class="dc-section dc-section--logs">
      <div class="dc-section-title mb-2"><VIcon icon="mdi-text-box-search-outline" size="16" class="dc-section-icon" />待定日志 <span class="text-caption font-weight-regular text-medium-emphasis">（最近 {{ page.cheatLogs.length }} 条）</span></div>
      <div v-if="page.cheatLogs && page.cheatLogs.length" class="dc-history-list">
        <div v-for="(log, i) in page.cheatLogs.slice().reverse()" :key="i" class="dc-history-row dc-status-row">
          <VAvatar rounded="sm" class="dc-history-poster mr-2 flex-shrink-0"><VImg v-if="log.poster" :src="page.toPosterThumbnail(log.poster)" cover /><VIcon v-else icon="mdi-filmstrip" size="14" /></VAvatar>
          <div class="dc-history-info"><div class="dc-history-title">{{ log.title }}</div><div class="dc-history-meta"><VChip size="x-small" :style="page.rankChipStyle(log.rank_key)" variant="tonal" class="dc-rank-chip mr-1">{{ log.rank_name || log.rank_key || '待定日志' }}</VChip><span class="text-caption text-medium-emphasis">{{ log.time ? log.time.split(' ')[0] : '' }}</span></div></div>
          <VChip size="x-small" color="warning" variant="tonal" class="dc-row-status">{{ log.reason || '待定日志' }}</VChip>
          <VBtn :disabled="!canManage" icon="mdi-delete-outline" variant="text" size="x-small" color="error" class="dc-row-action" :loading="page.actionKey === page.rowKey('log', log, i)" @click="page.deleteAntiCheatLog(log, i)" title="删除待定日志" aria-label="删除待定日志" />
        </div>
      </div>
      <div v-else-if="!page.loading" class="text-center text-medium-emphasis py-4 text-caption">暂无待定日志</div>
    </div>
  </template>

  <VDialog v-model="page.archiveDeleteDialog" max-width="420" @update:model-value="value => { if (!value) page.cancelDeleteArchive() }">
    <VCard>
      <VCardTitle>彻底删除归档</VCardTitle>
      <VCardText>确定永久删除「{{ page.archiveDeleteTarget?.item ? page.archiveTitle(page.archiveDeleteTarget.item) : '该条归档' }}」吗？此操作不可撤销。</VCardText>
      <VCardActions>
        <VSpacer />
        <VBtn variant="text" title="取消删除" @click="page.cancelDeleteArchive">取消</VBtn>
        <VBtn color="error" variant="flat" title="确认彻底删除" :disabled="!canManage || !!page.actionKey" :loading="page.actionKey.startsWith('archive-delete:')" @click="page.confirmDeleteArchive">确认彻底删除</VBtn>
      </VCardActions>
    </VCard>
  </VDialog>
</template>

<style scoped>
.dc-unsubscribed-pill { border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 999px; padding: 3px 8px; font-size: 11px; font-weight: 400; color: rgba(var(--v-theme-on-surface), .65); background: transparent; cursor: pointer; }
.dc-unsubscribed-pill[aria-pressed="true"] { color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .08); }
.dc-radar-micro { flex-shrink: 0; padding: 1px 4px; font-size: 10px; border-radius: 4px; color: rgba(var(--v-theme-on-surface), .65); background: rgba(var(--v-theme-on-surface), .06); }
.dc-observation-row.dc-observation-row { grid-template-columns: 28px minmax(0, 1fr) auto; gap: 8px; }
.dc-observation-poster { aspect-ratio: 2 / 3; overflow: hidden; border-radius: 4px; display: grid; place-items: center; background: rgba(var(--v-theme-on-surface), .04); }
.dc-observation-days { font-size: 11px; white-space: nowrap; color: rgba(var(--v-theme-on-surface), .6); }
.dc-obs-progress { height: 4px; margin-block: 5px; border-radius: 4px; overflow: hidden; background: rgba(var(--v-theme-on-surface), .08); }
.dc-obs-progress span { display: block; height: 100%; background: rgba(var(--v-theme-warning), .7); }
.dc-obs-progress .dc-obs-progress--ready { background: rgba(var(--v-theme-primary), .7); }
.dc-observation-trends { display: flex; flex-wrap: wrap; gap: 4px; }
.dc-observation-actions { display: flex; flex-wrap: nowrap; }
@media (max-width: 480px) { .dc-observation-actions { grid-column: 2 / -1; justify-content: flex-end; } .dc-observation-row .dc-history-meta { flex-wrap: wrap; } }

.dc-section { border: 1px solid rgba(var(--v-theme-on-surface), 0.07); border-radius: 10px; padding: 12px; margin-bottom: 0; background: rgba(var(--v-theme-on-surface), 0.02); min-width: 0; }
.dc-section--archive { order: 0; grid-column: 1 / -1; }
.dc-section--rank { order: 1; grid-column: 1 / -1; }
.dc-section--blacklist { order: 2; }
.dc-section--observe { order: 3; }
.dc-section--history { order: 4; }
.dc-section--logs { order: 5; }
.dc-section--stats { order: 6; grid-column: 1 / -1; }
.dc-section-title { display: flex; align-items: center; gap: 6px; min-height: 28px; padding-bottom: 8px; margin-bottom: 8px !important; border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.07); font-size: 14px; font-weight: 600; color: rgba(var(--v-theme-on-surface), 0.88); line-height: 1.25; flex-wrap: wrap; }
.dc-section-icon { flex: 0 0 16px; color: rgba(var(--v-theme-on-surface), .5); }
.dc-title-with-chips { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
.dc-blacklist-chip { max-width: 120px; }
.dc-stats-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(112px, 1fr)); gap: 8px; }
.dc-stat-card { border: 1px solid rgba(var(--v-theme-on-surface), 0.07); border-radius: 8px; padding: 9px 8px; text-align: center; background: rgba(var(--v-theme-on-surface), 0.02); }
.dc-stat-value { font-size: 18px; font-weight: 600; color: rgba(var(--v-theme-on-surface), 0.88); font-variant-numeric: tabular-nums; }
.dc-stat-label { font-size: 11px; color: rgba(var(--v-theme-on-surface), .5); margin-top: 2px; }
.dc-rank-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; }
.dc-rank-card { border: 1px solid rgba(var(--v-theme-on-surface), 0.07); border-radius: 8px; padding: 6px; min-width: 0; background: rgba(var(--v-theme-on-surface), 0.02); }
.dc-rank-head { display: flex; align-items: center; font-size: 13px; font-weight: 600; margin-bottom: 5px; }
.dc-rank-row { display: flex; align-items: center; gap: 4px; min-width: 0; min-height: 42px; padding: 3px 4px; border-radius: 6px; cursor: pointer; }
.dc-rank-row:hover { background: rgba(var(--v-theme-on-surface), .04); }
.dc-rank-poster, .dc-history-poster { flex: 0 0 24px !important; width: 24px !important; height: 36px !important; min-width: 24px; min-height: 36px; aspect-ratio: 2 / 3; border-radius: 3px !important; background: rgba(var(--v-theme-on-surface), .08); overflow: hidden; }
.dc-rank-title { display: -webkit-box; flex: 1 1 auto; min-width: 0; font-size: 12px; font-weight: 500; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; white-space: normal; overflow-wrap: anywhere; }
.dc-rank-wish { flex: 0 0 auto; color: rgba(var(--v-theme-on-surface), .45); font-size: 11px; white-space: nowrap; font-variant-numeric: tabular-nums; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
.dc-rank-empty { font-size: 12px; color: rgba(var(--v-theme-on-surface), .5); padding: 8px; text-align: center; }
.dc-history-list { display: flex; flex-direction: column; gap: 4px; }
.dc-history-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; column-gap: 4px; min-height: 40px; padding: 5px 6px; border-radius: 6px; transition: background .12s; }
.dc-archive-row { grid-template-columns: auto minmax(0, 1fr) auto auto auto; }
.dc-status-row { grid-template-columns: auto minmax(0, 1fr) auto auto; }
.dc-history-row--clickable { cursor: pointer; }
.dc-history-row:hover { background: rgba(var(--v-theme-on-surface), .04); }
.dc-history-info { min-width: 0; }
.dc-history-title { font-size: 13px; font-weight: 500; line-height: 1.25; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dc-history-meta { display: flex; align-items: center; gap: 4px; margin-top: 1px; min-width: 0; overflow: hidden; font-variant-numeric: tabular-nums; }
.dc-pagination { display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 32px; margin-top: 8px; }
.dc-pagination-label { min-width: 48px; text-align: center; font-size: 12px; color: rgba(var(--v-theme-on-surface), .62); font-variant-numeric: tabular-nums; }
.dc-rank-chip.dc-rank-chip, .dc-meta-chip.dc-meta-chip { min-width: 0; max-width: 100%; }
.dc-rank-chip { border: 1px solid; font-weight: 600; }
.dc-row-status.dc-row-status { max-width: 160px; height: auto; min-height: 20px; white-space: normal; overflow-wrap: anywhere; justify-self: end; font-variant-numeric: tabular-nums; }
.dc-row-action { flex: 0 0 auto; }
@media (max-width: 760px) {
  .dc-section { grid-column: 1 / -1; padding: 10px; }
  .dc-section--blacklist, .dc-section--observe, .dc-section--history, .dc-section--logs { grid-column: 1 / -1; }
  .dc-rank-grid { grid-template-columns: minmax(0, 1fr); overflow-x: visible; padding-bottom: 0; }
  .dc-rank-card { width: 100%; }
  .dc-rank-grid--snapshot { display: flex; flex-wrap: nowrap; gap: 8px; overflow-x: auto; overflow-y: hidden; padding-bottom: 4px; scrollbar-width: none; -ms-overflow-style: none; touch-action: pan-x; overscroll-behavior-x: contain; }
  .dc-rank-grid--snapshot::-webkit-scrollbar { display: none; }
  .dc-rank-grid--snapshot .dc-rank-card { flex: 0 0 calc((100% - 8px) / 2); width: calc((100% - 8px) / 2); }
  .dc-history-row { grid-template-columns: auto minmax(0, 1fr) auto; column-gap: 4px; padding: 4px 6px; }
  .dc-archive-row { grid-template-columns: auto minmax(0, 1fr) auto auto auto; }
  .dc-status-row { grid-template-columns: auto minmax(0, 1fr) auto auto; }
  .dc-row-status.dc-row-status { max-width: 96px; }
  .dc-history-meta .dc-rank-chip.dc-rank-chip, .dc-history-meta .dc-meta-chip.dc-meta-chip { max-width: min(120px, 100%); }
  .dc-history-row span.text-caption { display: none; }
}
@media (max-width: 360px) {
  .dc-rank-grid--snapshot .dc-rank-card { flex-basis: 100%; width: 100%; }
}
</style>
