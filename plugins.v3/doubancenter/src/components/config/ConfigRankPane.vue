<script setup>
import { useId } from 'vue'
import { useSingleLineSelection } from './useConfigForm'
const props = defineProps({
  config: { type: Object, required: true },
})
const controlId = useId()
const selection = useSingleLineSelection(() => props.config.form.observe_rank_keys)
</script>

<template>
  <div v-show="config.activeSub === 'basic'" class="dc-pane">
    <div class="dc-section-heading"><div class="dc-section-title">基础设置</div>
      <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="榜单订阅说明" aria-label="榜单订阅说明">?</VBtn></template>
        <VCard class="pa-3" max-width="360">周期使用五段 Cron；一次性任务在保存配置后按现有调度执行。新条目进入订阅待定区时通知，同一待定期不重复发送；Telegram 支持订阅或移除，其他渠道可打开订阅待定区处理。RSSHub 默认 https://rsshub.ddsrem.com，所有榜单共用；订阅用户名统一为「豆瓣中心」。</VCard>
      </VMenu>
    </div>
    <div class="dc-switch-group">
      <div class="dc-switch-row"><span :id="controlId + '-notify'">发送订阅待定通知</span><VSwitch v-model="config.form.notify" :aria-labelledby="controlId + '-notify'" color="success" density="compact" inset hide-details class="dc-switch-control" /></div>
      <div class="dc-switch-row"><span :id="controlId + '-onlyonce'">保存后运行一次</span><VSwitch v-model="config.form.onlyonce" :aria-labelledby="controlId + '-onlyonce'" color="success" density="compact" inset hide-details class="dc-switch-control" /></div>
    </div>
    <VRow class="dc-form-grid">
      <VCol cols="12" class="dc-form-col"><VCronField v-model="config.form.cron" label="运行周期" placeholder="0 8 * * *" density="compact" variant="outlined" hide-details /></VCol>
      <VCol cols="12" class="dc-form-col"><VSelect v-model="config.form.notification_type" :items="config.notificationTypeOptions" label="通知类型" :disabled="!config.form.notify" density="compact" variant="outlined" hide-details /></VCol>
    </VRow>
    <VRow class="dc-form-grid"><VCol cols="12" class="dc-form-col dc-form-col--full"><VTextField v-model="config.form.rsshub_domain" label="RSSHub 域名" density="compact" variant="outlined" hide-details /></VCol></VRow>
  </div>

  <div v-show="config.activeSub === 'list'" class="dc-pane">
    <div class="dc-rank-list-heading">
      <div class="dc-section-title dc-rank-list-title mb-1">榜单列表</div>
      <div class="dc-rank-list-summary text-caption text-medium-emphasis">已启用 {{ config.enabledRankCount }} 个 · 自定义 {{ config.customRankCount }} 个</div>
      <div class="dc-rank-list-warning text-caption text-warning">
        <span class="dc-rank-warning-icon" aria-hidden="true"><VIcon icon="mdi-alert-outline" size="16" /></span>
        <span>部分豆瓣榜单仅有 10 条数据，榜单列表默认展示前 5 条。数量为自动订阅数量，0 表示不自动订阅，请谨慎填写，避免大批量自动订阅。</span>
      </div>
      <div class="dc-rank-list-actions">
        <VMenu :close-on-content-click="false">
          <template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="榜单筛选说明" aria-label="榜单筛选说明">?</VBtn></template>
          <VCard class="pa-3" max-width="360">各榜单独立设置。数量填 2，只从榜单前 2 条中筛选。填 0 或留空时只刷新榜单。其他筛选项留空或填 0 表示不限。即将上映按提前天数筛选，其余按最近天数筛选。自定义榜单可选日期方向，地区支持自行填写。</VCard>
        </VMenu>
        <VBtn icon size="small" variant="tonal" color="primary" aria-label="新增自定义榜单" @click="config.addCustomRank">
          <VIcon icon="mdi-plus" size="20" /><VTooltip activator="parent" location="top">新增自定义榜单</VTooltip>
        </VBtn>
      </div>
    </div>
    <VAlert v-if="config.customRankError" type="error" variant="tonal" density="compact" class="mb-2" :text="config.customRankError" />
    <div class="dc-rank-list-1col">
      <div v-for="rank in config.rankDefs" :key="rank.key" class="dc-rank-card" :class="{ 'dc-rank-card--on': config.form.rank_configs[rank.key]?.enabled, 'dc-rank-card--expanded': config.isExpanded(rank.key) }">
        <div class="dc-rank-card-summary">
          <VBtn icon :aria-label="`${config.isExpanded(rank.key) ? '收起' : '展开'}${rank.name}`" variant="text" size="small" class="dc-rank-expand" @click="config.toggleRank(rank.key)">
            <VIcon :icon="config.isExpanded(rank.key) ? 'mdi-chevron-down' : 'mdi-chevron-right'" size="20" />
          </VBtn>
          <VCheckbox v-model="config.form.rank_configs[rank.key].enabled" color="primary" hide-details density="compact" class="dc-rank-check" :aria-label="`启用${rank.name}`" />
          <div class="dc-rank-summary-main" @click="config.toggleRank(rank.key)">
            <div class="dc-rank-summary-title"><span>{{ rank.name }}</span><VChip v-if="rank.custom" size="x-small" color="primary" variant="tonal">自定义</VChip></div>
            <div class="dc-rank-summary-meta">
              <span>自动订阅数量 {{ config.form.rank_configs[rank.key]?.count || 0 }}</span>
              <span v-if="rank.filters.includes('vote')">评分 {{ config.form.rank_configs[rank.key]?.vote || '不限' }}</span>
              <span>地区 {{ (config.form.rank_configs[rank.key]?.regions || []).join('、') || '不限' }}</span>
              <span v-if="rank.filters.includes('year')">年份 {{ config.form.rank_configs[rank.key]?.year || '不限' }}</span>
              <span v-if="rank.filters.includes('wish_count')">想看 {{ config.form.rank_configs[rank.key]?.wish_count || '不限' }}</span>
              <span v-if="rank.filters.includes('air_days')">{{ config.rankDateSummary(rank) }}</span>
            </div>
          </div>
          <div class="dc-rank-actions">
            <VBtn v-if="rank.custom" icon variant="text" size="small" color="error" class="dc-delete-rank" :aria-label="`删除${rank.name || '自定义榜单'}`" @click.stop="config.requestRemoveCustomRank(rank)">
              <VIcon icon="mdi-delete-outline" size="20" /><VTooltip activator="parent" location="top">删除自定义榜单</VTooltip>
            </VBtn>
          </div>
        </div>
        <Transition name="dc-rank-details">
          <div v-if="config.isExpanded(rank.key)" class="dc-rank-card-details">
            <div class="dc-rank-detail-toolbar">
              <VCheckbox v-model="config.form.rank_configs[rank.key].enabled" label="自动订阅" color="primary" hide-details density="compact" class="dc-rank-detail-enable" />
              <div v-if="!rank.custom" class="dc-rank-route-hint text-caption text-medium-emphasis">路由：{{ rank.route }}</div>
            </div>
            <div v-if="rank.custom" class="dc-custom-rank-route-row">
              <VTextField :ref="element => config.setNameInputRef(rank.key, element)" v-model="rank.model.name" label="榜单名称" density="compact" variant="outlined" hide-details class="dc-custom-rank-name" />
              <VTextField v-model="rank.model.route" label="路由" placeholder="/example/rsshub/route?foo=bar" density="compact" variant="outlined" hide-details class="dc-custom-rank-route" />
              <VSelect v-model="rank.model.date_mode" :items="config.dateModeOptions" label="日期方向" density="compact" variant="outlined" hide-details class="dc-custom-rank-date-mode" />
            </div>
            <div class="dc-rank-card-body">
              <div class="dc-rank-field dc-rank-field--count"><VTextField v-model.number="config.form.rank_configs[rank.key].count" label="数量" placeholder="0" type="number" min="0" step="1" density="compact" variant="outlined" hide-details class="dc-rank-input" /></div>
              <div v-if="rank.filters.includes('vote')" class="dc-rank-field dc-rank-field--vote"><VTextField v-model.number="config.form.rank_configs[rank.key].vote" label="评分" placeholder="0 不限" type="number" min="0" max="10" step="0.1" density="compact" variant="outlined" hide-details class="dc-rank-input" /></div>
              <VCombobox v-model="config.form.rank_configs[rank.key].regions" :items="[]" label="地区" placeholder="自定义填写" multiple chips closable-chips clearable hide-details density="compact" variant="outlined" class="dc-rank-regions" />
              <div v-if="rank.filters.includes('year')" class="dc-rank-field dc-rank-field--threshold"><VTextField v-model.number="config.form.rank_configs[rank.key].year" label="年份" placeholder="0 不限" type="number" min="0" density="compact" variant="outlined" hide-details class="dc-rank-input" /></div>
              <div v-if="rank.filters.includes('wish_count')" class="dc-rank-field dc-rank-field--threshold"><VTextField v-model.number="config.form.rank_configs[rank.key].wish_count" label="想看" placeholder="0 不限" type="number" min="0" density="compact" variant="outlined" hide-details class="dc-rank-input" /></div>
              <div v-if="rank.filters.includes('air_days')" class="dc-rank-field dc-rank-field--days"><VTextField v-model.number="config.form.rank_configs[rank.key].air_days" :label="config.rankDateLabel(rank)" suffix="天" placeholder="0 不限" type="number" min="0" density="compact" variant="outlined" hide-details class="dc-rank-input" /></div>
            </div>
          </div>
        </Transition>
      </div>
    </div>
    <div v-if="!config.form.custom_ranks.length" class="dc-custom-ranks-empty text-caption text-medium-emphasis">尚未添加自定义榜单</div>
    <VDialog :model-value="config.deleteDialog" max-width="420" @update:model-value="config.deleteDialog = $event">
      <VCard>
        <VCardItem><VCardTitle class="text-body-1">删除自定义榜单</VCardTitle><template #append><VBtn icon="mdi-close" variant="text" size="small" title="关闭" aria-label="关闭" @click="config.deleteDialog = false" /></template></VCardItem>
        <VDivider />
        <VCardText>确定删除「{{ config.deleteTarget?.name || '未命名榜单' }}」吗？相关订阅、历史和运行条目不会被删除。</VCardText>
        <VDivider /><VCardActions><VSpacer /><VBtn variant="text" @click="config.deleteDialog = false">取消</VBtn><VBtn color="error" variant="flat" @click="config.removeCustomRank(config.deleteTarget?.key)">确认删除</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </div>

  <div v-show="config.activeSub === 'filter'" class="dc-pane">
    <div class="dc-section-heading"><div class="dc-section-title">订阅待定</div>
      <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="订阅待定说明" aria-label="订阅待定说明">?</VBtn></template>
        <VCard class="pa-3" max-width="360">所选榜单中的候选作品先进入订阅待定区，待定期满后再自动订阅。设为 0 天可跳过待定期。黑名单一行一个，标题包含任一片段则跳过订阅，例如「综艺」会匹配包含它的剧名。</VCard>
      </VMenu>
    </div>
    <VRow class="dc-form-grid">
      <VCol cols="12" class="dc-form-col"><VSelect :ref="element => selection.select = element" v-model="config.form.observe_rank_keys" :items="config.rankDefs.map(rank => ({ title: rank.name, value: rank.key }))" label="待定榜单" multiple clearable density="compact" variant="outlined" hide-details class="dc-multi-select">
        <template #selection="{ index }"><span v-if="index === 0" class="dc-selection">
          <span v-for="key in config.form.observe_rank_keys.slice(0, selection.selectionLimit)" :key="key" class="dc-selection-name" :title="config.rankDefs.find(rank => rank.key === key)?.name || key">{{ config.rankDefs.find(rank => rank.key === key)?.name || key }}</span>
          <span v-if="selection.hiddenCount" class="dc-selection-count">+{{ selection.hiddenCount }}</span>
        </span></template>
      </VSelect></VCol>
      <VCol cols="12" class="dc-form-col"><VTextField v-model.number="config.form.observe_days" label="待定期" suffix="天" type="number" min="0" density="compact" variant="outlined" hide-details /></VCol>
    </VRow>
    <VRow class="dc-form-grid"><VCol cols="12" class="dc-form-col dc-form-col--full"><VTextarea v-model="config.form.blacklist_keywords" label="黑名单关键词" placeholder="一行一个关键词" rows="3" density="compact" variant="outlined" hide-details /></VCol></VRow>
  </div>
</template>

<style scoped>
.dc-pane { min-height: 100%; padding: 18px 20px; }
.dc-section-title { font-size: 14px; font-weight: 600; margin-bottom: 8px; color: rgba(var(--v-theme-on-surface), .88); }
.dc-rank-list-heading {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  grid-template-areas:
    "title   title   actions"
    "summary warning actions";
  align-items: start;
  column-gap: 12px;
  margin-bottom: 10px;
}
.dc-rank-list-title { grid-area: title; }
.dc-rank-list-summary { grid-area: summary; }
.dc-rank-list-warning { grid-area: warning; display: flex; align-items: flex-start; gap: 4px; min-width: 0; overflow-wrap: anywhere; }
.dc-rank-warning-icon { display: flex; align-items: center; flex: none; height: 1lh; }
.dc-rank-list-actions { grid-area: actions; align-self: center; display: flex; align-items: center; gap: 4px; }
.dc-rank-list-1col { display: flex; flex-direction: column; gap: 4px; }
.dc-rank-card { display: block; min-width: 0; padding: 0; overflow: hidden; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; background: rgba(var(--v-theme-on-surface), .02); transition: border-color .2s, background .2s; }
.dc-rank-card--on { border-color: rgba(var(--v-theme-on-surface), .88); background: rgba(var(--v-theme-primary), .04); }
.dc-rank-card-summary { display: grid; grid-template-columns: 36px 34px minmax(0, 1fr) 42px; align-items: center; gap: 4px; min-height: 50px; padding: 6px 8px; }
.dc-rank-expand { justify-self: center; }
.dc-rank-summary-main { min-width: 0; cursor: pointer; }
.dc-rank-summary-title { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; min-width: 0; font-size: 13px; font-weight: 600; line-height: 1.25; }
.dc-rank-summary-title > span { min-width: 0; overflow-wrap: anywhere; }
.dc-rank-summary-meta { display: flex; flex-wrap: wrap; gap: 4px 10px; margin-top: 3px; color: rgba(var(--v-theme-on-surface), .58); font-size: 11px; line-height: 1.25; }
.dc-rank-actions { display: flex; align-items: center; justify-content: flex-end; min-width: 36px; }
.dc-rank-card-details { display: grid; gap: 10px; padding: 9px 12px 12px; border-top: 1px solid rgba(var(--v-border-color), .45); min-width: 0; }
.dc-rank-detail-toolbar { min-height: 30px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.dc-rank-detail-enable { flex: 0 0 auto; min-width: 0; min-height: 30px; margin-left: -8px; }
.dc-pane .dc-rank-card-body.dc-rank-card-body { display: grid; grid-template-columns: 80px 80px minmax(150px, 1fr) 92px 108px; align-items: start; gap: 8px; min-width: 0; }
.dc-rank-field { min-width: 0; width: 100%; }
.dc-rank-field--count { grid-column: 1; }
.dc-rank-field--vote { grid-column: 2; }
.dc-rank-regions { grid-column: 3; min-width: 0; width: 100%; }
.dc-rank-field--threshold { grid-column: 4; }
.dc-rank-field--days { grid-column: 5; }
.dc-rank-input { width: 100%; max-width: none; }
.dc-pane .dc-custom-rank-route-row.dc-custom-rank-route-row { display: grid; grid-template-columns: minmax(0, .9fr) minmax(0, 1.5fr) minmax(120px, .55fr); gap: 8px; align-items: start; min-width: 0; }
.dc-custom-rank-name, .dc-custom-rank-route, .dc-custom-rank-date-mode { min-width: 0; }
.dc-rank-route-hint { overflow-wrap: anywhere; }
.dc-custom-ranks-empty { border: 1px dashed rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; padding: 12px; text-align: center; }
.dc-rank-details-enter-active, .dc-rank-details-leave-active { transition: opacity .15s ease, transform .15s ease; will-change: opacity, transform; }
.dc-rank-details-enter-from, .dc-rank-details-leave-to { opacity: 0; transform: translateY(-4px); }
@media (max-width: 760px) {
  .dc-rank-list-heading {
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas: "title actions" "summary actions" "warning warning";
  }
  .dc-rank-list-warning { margin-top: 6px; }
  .dc-pane { padding: 12px; }
  .dc-section-title { margin-bottom: 6px; }
  .dc-rank-card-summary { grid-template-columns: 34px 34px minmax(0, 1fr) 40px; padding: 6px 4px; }
  .dc-rank-summary-meta { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3px 8px; }
  .dc-rank-card-details { padding: 9px 10px 12px; }
  .dc-rank-detail-toolbar { align-items: flex-start; flex-direction: column; gap: 2px; }
  .dc-pane .dc-rank-card-body.dc-rank-card-body { grid-template-columns: 1fr; gap: 8px; }
  .dc-rank-detail-enable, .dc-rank-regions { min-width: 0; width: 100%; }
  .dc-rank-field, .dc-rank-field--count, .dc-rank-field--vote, .dc-rank-regions, .dc-rank-field--threshold, .dc-rank-field--days { grid-column: 1; }
  .dc-pane .dc-custom-rank-route-row.dc-custom-rank-route-row { grid-template-columns: 1fr; }
}
@container dc-ui (max-width: 760px) {
  .dc-rank-list-heading {
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas: "title actions" "summary actions" "warning warning";
  }
  .dc-rank-list-warning { margin-top: 6px; }
  .dc-pane { padding: 12px; }
  .dc-section-title { margin-bottom: 6px; }
  .dc-rank-card-summary { grid-template-columns: 34px 34px minmax(0, 1fr) 40px; padding: 6px 4px; }
  .dc-rank-summary-meta { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3px 8px; }
  .dc-rank-card-details { padding: 9px 10px 12px; }
  .dc-rank-detail-toolbar { align-items: flex-start; flex-direction: column; gap: 2px; }
  .dc-pane .dc-rank-card-body.dc-rank-card-body { grid-template-columns: 1fr; gap: 8px; }
  .dc-rank-detail-enable, .dc-rank-regions { min-width: 0; width: 100%; }
  .dc-rank-field, .dc-rank-field--count, .dc-rank-field--vote, .dc-rank-regions, .dc-rank-field--threshold, .dc-rank-field--days { grid-column: 1; }
  .dc-pane .dc-custom-rank-route-row.dc-custom-rank-route-row { grid-template-columns: 1fr; }
}
</style>
