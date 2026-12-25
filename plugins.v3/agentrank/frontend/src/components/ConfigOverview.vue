<script setup>
import { computed, toRefs } from 'vue'
import { formatDateTime, playbackStatusText } from './configModel.js'
import { cleanTags } from './rankDisplay.js'

const props = defineProps({
  overview: Object,
  status: { type: Object, required: true },
  selectedIdentity: Object,
  currentPlayback: Object,
  currentEnablement: Object,
  loadError: String,
})
const emit = defineEmits(['retry'])
const { overview, status, currentPlayback } = toRefs(props)
const profileTags = computed(() => cleanTags(overview.value?.profile?.tags))
const latestMetrics = computed(() => overview.value?.latest_run?.metrics || {})
const runtimeStateText = computed(() => ({ ready: '运行中', blocked: '已阻断', stopped: '已停用' })[status.value.state] || '未知状态')
const runtimeStateColor = computed(() => ({ ready: 'success', blocked: 'error', stopped: 'default' })[status.value.state] || 'warning')
const playbackMappingRate = computed(() => {
  const mapped = Number(currentPlayback.value?.mapped_count || 0)
  const total = mapped + Number(currentPlayback.value?.unmapped_count || 0)
  return total ? `${Math.round((mapped / total) * 100)}%` : '-'
})
function aggregateLabeledCounts(rawMap, labelFn, { onlyPositive = false } = {}) {
  const counts = new Map()
  for (const [key, rawValue] of Object.entries(rawMap || {})) {
    const value = Number(rawValue || 0)
    if (onlyPositive && !(value > 0)) continue
    const label = labelFn(key)
    counts.set(label, (counts.get(label) || 0) + value)
  }
  return [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
}
const candidateSourceEntries = computed(() => aggregateLabeledCounts(latestMetrics.value.candidate_source_counts, sourceLabel, { onlyPositive: true }))
const candidateExclusionEntries = computed(() => aggregateLabeledCounts(latestMetrics.value.candidate_exclusion_counts, exclusionLabel, { onlyPositive: true }))
const sourceErrorEntries = computed(() => Object.entries(latestMetrics.value.source_errors || {}))
const sourceErrorsText = computed(() => sourceErrorEntries.value.map(([key, value]) => `${sourceLabel(key)}：${value}`).join('；'))
const retrievalPlan = computed(() => latestMetrics.value.retrieval_trace || {})
const retrievalActionEntries = computed(() => (retrievalPlan.value.actions || []).map(action => (
  `${sourceLabel(action.tool)} · ${retrievalPurposeLabel(action.purpose)}`
)))
const retrievalConstraintEntries = computed(() => retrievalPlan.value.hard_constraints || [])
const retrievalSignalEntries = computed(() => (retrievalPlan.value.soft_signals || []).slice(0, 8))
const retrievalRelaxationEntries = computed(() => retrievalPlan.value.relaxation_order || [])
const retrievalLayerEntries = computed(() => Object.entries(latestMetrics.value.candidate_layer_counts || {})
  .filter(([, value]) => Number(value) > 0)
  .map(([key, value]) => [retrievalLayerLabel(key), value]))
const retrievalProcessingEntries = computed(() => {
  const counts = latestMetrics.value.candidate_processing_counts || {}
  return [
    ['原始召回', counts.raw],
    ['识别成功', counts.recognized],
    ['冻结候选', counts.accepted],
  ].filter(([, value]) => Number.isFinite(Number(value)))
})
const boardRecommendations = computed(() => overview.value?.board?.recommendations || [])
const judgmentDimensionEntries = computed(() => countedBoardValues(item => (
  item.support?.positive_dimensions || []
), evidenceDimensionLabel))
const judgmentSourceEntries = computed(() => countedBoardValues(item => item.sources || [], sourceLabel))
const judgmentTagEntries = computed(() => countedBoardValues(item => item.match_tags || [], value => value).slice(0, 8))
const pipelineSteps = [
  { key: 'probe', title: '探测依赖' },
  { key: 'playback_snapshot', title: '冻结播放' },
  { key: 'profile', title: '生成画像' },
  { key: 'retrieval', title: 'Agent策划检索' },
  { key: 'candidate', title: '冻结候选' },
  { key: 'preliminary', title: '初赛判断', statusKey: 'ranking', durationMetric: 'preliminary_ms' },
  { key: 'final', title: '决赛榜单', statusMetric: 'final_status', durationMetric: 'final_ms' },
  { key: 'save', title: '校验保存' },
]

const stageLabels = {
  ready: '已就绪', generated: '已生成', reused: '已复用', cached: '已缓存', saved: '已保存', success: '已完成', agent: '已策划', planned: '已策划', pending: '等待中', running: '运行中', stopped: '已停止', disabled: '已停用',
  playback_unavailable: '播放数据不可用', emby_unavailable: 'Emby 不可用', permission_error: '权限不足', transient_error: '临时错误', unavailable: '不可用', configuration_error: '配置错误',
  sample_insufficient: '播放样本不足', candidate_insufficient: '候选数量不足', recommendation_incomplete: '推荐榜单不足', recommendation_degraded: '推荐榜单已降级',
  profile_agent_failed: '画像 Agent 调用失败', profile_validation_failed: '画像输出校验失败', profile_save_failed: '画像保存失败',
  candidate_failed: '候选采集失败', candidate_filter_failed: '候选过滤失败', candidate_snapshot_failed: '候选快照失败',
  ranking_agent_failed: '排序 Agent 调用失败', ranking_validation_failed: '排序输出校验失败', ranking_save_failed: '榜单保存失败',
  subscription_partial_failed: '部分订阅失败', validation_failed: '输出校验失败', agent_failed: 'Agent 调用失败', runtime_exception: '运行异常', failed: '失败', blocked: '已阻断',
}
const sourceLabels = { douban: '豆瓣发现', tmdb: 'TMDB', tmdb_recommend: 'TMDB 推荐', tmdb_movies: 'TMDB 电影', tmdb_tv: 'TMDB 剧集', bangumi: 'Bangumi', anilist: 'AniList' }
const exclusionLabels = { invalid_or_unrecognized: '无效或未识别', cheap_media_type: '类型不符', cheap_year: '年代不符', previous_board: '近期已推', watched: '已观看', watched_completed: '已看完', library: '已入库', subscribed: '已订阅', disliked: '已点踩', archived: '已忽略', negative_keyword: '避雷命中', ambiguous_playback_count: '播放次数误写为看完次数', unsupported_playback_claim: '观看经历无法回溯' }
const retrievalPurposeLabels = { trend: '趋势探索', adjacent: '相邻兴趣', directed_search: '定向搜索', new_release: '新作探索', related: '相关推荐', discovery: '发现探索' }
const retrievalLayerLabels = { exact: '精确条件', relaxed: '已放宽', adjacent: '相邻兴趣', public_recommend: '相关推荐' }
const evidenceDimensionLabels = { type_weight: '媒体类型', theme_weight: '题材主题', actor_weight: '演员偏好', director_weight: '导演偏好', region_weight: '地区偏好', year_weight: '年代偏好', rating_weight: '口碑评分', heat_weight: '当前热度', freshness_weight: '新鲜程度', similarity_weight: '内容相似' }
function sourceLabel(value) { return sourceLabels[value] || '其他来源' }
function exclusionLabel(value) { return exclusionLabels[value] || '其他排除原因' }
function retrievalPurposeLabel(value) { return retrievalPurposeLabels[value] || '定向检索' }
function retrievalLayerLabel(value) { return retrievalLayerLabels[value] || value }
function evidenceDimensionLabel(value) { return evidenceDimensionLabels[value] || String(value || '').replace(/_weight$/, '') || '其他证据' }
function countedBoardValues(readValues, labelValue) {
  const counts = new Map()
  boardRecommendations.value.forEach(item => {
    const values = cleanTags(readValues(item))
    values.forEach(value => counts.set(labelValue(value), (counts.get(labelValue(value)) || 0) + 1))
  })
  return [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
}
function stageStatus(step) {
  const value = step.statusMetric
    ? latestMetrics.value[step.statusMetric]
    : latestMetrics.value.stage_status?.[step.statusKey || step.key] || ''
  return stageLabels[value] || '未记录'
}

function stageDuration(step) {
  const raw = step.durationMetric
    ? latestMetrics.value[step.durationMetric]
    : latestMetrics.value.stage_ms?.[step.key]
  if (raw == null || !String(raw).trim()) return ''
  const value = Number(raw)
  if (!Number.isFinite(value) || value < 0) return ''
  if (value < 1000) return `${Math.round(value)} 毫秒`
  return `${(value / 1000).toFixed(value < 10000 ? 1 : 0)} 秒`
}

function runStatusText(value) { return stageLabels[value] || '运行异常' }
</script>

<template>
  <div class="ar-config__pane ar-config__pane--overview">
    <div class="ar-config__section-title ar-config__overview-title"><span>运行链路步骤</span><VChip :color="runtimeStateColor" variant="tonal" size="x-small">{{ runtimeStateText }}</VChip></div>
    <div class="ar-config__pipeline">
      <div v-for="(step, index) in pipelineSteps" :key="step.key" class="ar-config__step">
        <span class="ar-config__step-number">{{ index + 1 }}</span>
        <div class="ar-config__step-copy">
          <span>{{ step.title }}</span>
          <small>{{ stageStatus(step) || '待运行' }}<template v-if="stageDuration(step)"> · {{ stageDuration(step) }}</template></small>
        </div>
      </div>
    </div>
    <VAlert
      v-if="currentEnablement && !currentEnablement.allowed && currentEnablement.status !== 'disabled'"
      type="error"
      variant="tonal"
      density="compact"
      class="mt-3"
      icon="mdi-alert-octagon-outline"
    >
      <strong>Playback Reporting 硬依赖未满足</strong>：{{ currentEnablement.message || '插件无法启用' }}
    </VAlert>
    <div class="ar-config__overview-grid">
      <div class="ar-config__overview-panel">
        <div class="ar-config__panel-head">
          <span>播放样本</span>
          <VChip :color="['ready', 'cached'].includes(currentPlayback?.status) ? 'success' : 'warning'" variant="tonal" size="x-small">{{ playbackStatusText(currentPlayback) }}</VChip>
        </div>
        <div class="ar-config__stats">
          <span>样本 <strong>{{ currentPlayback?.sample_count || 0 }}</strong></span>
          <span>映射 <strong>{{ currentPlayback?.mapped_count || 0 }}</strong></span>
          <span>映射率 <strong>{{ playbackMappingRate }}</strong></span>
          <span>未映射 <strong>{{ currentPlayback?.unmapped_count || 0 }}</strong></span>
        </div>
        <div class="ar-config__hint">{{ selectedIdentity?.username || '未选择用户' }} · {{ formatDateTime(currentPlayback?.synced_at) }}</div>
      </div>
      <div class="ar-config__overview-panel">
        <div class="ar-config__panel-head"><span>画像版本</span><VChip size="x-small" variant="outlined">结构 {{ overview?.profile?.schema_version || '-' }}</VChip></div>
        <div class="ar-config__hint">播放证据 {{ overview?.profile?.playback_count || 0 }} 条 · 本轮检索由 Agent 临时策划</div>
        <div class="ar-config__tag-row">
          <VChip v-for="tag in profileTags" :key="tag" size="x-small" variant="tonal" >{{ tag }}</VChip>
          <span v-if="!profileTags.length" class="ar-config__empty">暂无稳定偏好标签</span>
        </div>
      </div>
      <div class="ar-config__overview-panel ar-config__overview-panel--wide">
        <div class="ar-config__panel-head"><span>本轮检索轨迹</span><small>{{ retrievalActionEntries.length }} 项动作</small></div>
        <div class="ar-config__metric-list">
          <span v-if="retrievalPlan.goal" class="ar-config__metric-wide"><b>目标</b>{{ retrievalPlan.goal }}</span>
          <span v-if="!retrievalActionEntries.length" class="ar-config__empty">等待下一轮 Agent 策划</span>
        </div>
        <div v-if="retrievalActionEntries.length" class="ar-config__trace-grid">
          <div>
            <small>实际调用</small>
            <span v-for="action in retrievalActionEntries" :key="action">{{ action }}</span>
          </div>
          <div>
            <small>明确限制</small>
            <span v-for="constraint in retrievalConstraintEntries" :key="constraint">{{ constraint }}</span>
            <span v-if="!retrievalConstraintEntries.length" class="ar-config__empty">本轮无额外硬限制</span>
          </div>
          <div>
            <small>放宽轨迹</small>
            <span v-for="([key, value]) in retrievalLayerEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
            <span v-if="!retrievalLayerEntries.length" class="ar-config__empty">本轮未记录放宽层次</span>
          </div>
          <div>
            <small>候选处理</small>
            <span v-for="([key, value]) in retrievalProcessingEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
          </div>
        </div>
        <div v-if="retrievalRelaxationEntries.length" class="ar-config__trace-sequence">
          <small>受控放宽顺序</small>
          <span v-for="(item, index) in retrievalRelaxationEntries" :key="item">{{ index + 1 }}. {{ item }}</span>
        </div>
      </div>
      <div class="ar-config__overview-panel">
        <div class="ar-config__panel-head"><span>冻结候选</span><small>{{ latestMetrics.candidate_count || 0 }} 项</small></div>
        <div class="ar-config__metric-columns">
          <div>
            <small>候选来源</small>
            <span v-for="([key, value]) in candidateSourceEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
            <span v-if="!candidateSourceEntries.length" class="ar-config__empty">暂无统计</span>
          </div>
          <div>
            <small>排除统计</small>
            <span v-for="([key, value]) in candidateExclusionEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
            <span v-if="!candidateExclusionEntries.length" class="ar-config__empty">本轮未触发排除</span>
          </div>
        </div>
        <div v-if="sourceErrorEntries.length" class="ar-config__source-errors">
          <VIcon icon="mdi-alert-circle-outline" size="15" color="warning" />
          <span>{{ sourceErrorsText }}</span>
        </div>
      </div>
      <div class="ar-config__overview-panel">
        <div class="ar-config__panel-head"><span>本轮判断依据</span><small>{{ boardRecommendations.length }} 项推荐</small></div>
        <div class="ar-config__metric-columns">
          <div>
            <small>主要证据维度</small>
            <span v-for="([key, value]) in judgmentDimensionEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
            <span v-if="!judgmentDimensionEntries.length" class="ar-config__empty">暂无已核验证据</span>
          </div>
          <div>
            <small>候选事实来源</small>
            <span v-for="([key, value]) in judgmentSourceEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
            <span v-if="!judgmentSourceEntries.length" class="ar-config__empty">暂无来源记录</span>
          </div>
        </div>
        <div v-if="judgmentTagEntries.length" class="ar-config__judgment-tags">
          <VChip v-for="([key, value]) in judgmentTagEntries" :key="key" size="x-small" variant="tonal" >{{ key }} · {{ value }}</VChip>
        </div>
        <div v-if="retrievalSignalEntries.length" class="ar-config__trace-sequence ar-config__trace-sequence--signals">
          <small>Agent 本轮软信号</small>
          <span v-for="item in retrievalSignalEntries" :key="item">{{ item }}</span>
        </div>
      </div>
    </div>
    <VAlert density="compact" v-if="loadError" type="error" variant="tonal" class="mt-3">
      {{ loadError }}
      <template #append><VBtn size="small" variant="text" @click="emit('retry')">重试</VBtn></template>
    </VAlert>
    <VAlert density="compact" v-if="status.validation_errors?.length" type="warning" variant="tonal" class="mt-3">
      <div v-for="item in status.validation_errors" :key="item">{{ item }}</div>
    </VAlert>
    <div class="ar-config__overview-foot">
      <VIcon icon="mdi-shield-refresh-outline" size="16" class="ar-config__muted-icon" />
      <span>Agent、候选或保存失败时保留旧画像与旧榜单，不执行订阅。</span>
      <VChip class="ar-config__last-run" v-if="overview?.latest_run?.status" size="x-small" variant="outlined">最近运行 {{ runStatusText(overview.latest_run.status) }}</VChip>
    </div>
  </div>
</template>

<style scoped>
.ar-ui .ar-config__pipeline.ar-config__pipeline { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; padding: 10px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); }
.ar-ui .ar-config__step.ar-config__step { display: flex; align-items: center; gap: 7px; min-width: 0; font-size: 12px; font-weight: 500; }
.ar-ui .ar-config__step-copy.ar-config__step-copy { min-width: 0; display: flex; flex-direction: column; line-height: 1.25; }
.ar-ui .ar-config__step-copy.ar-config__step-copy span, .ar-config__step-copy small { overflow-wrap: anywhere; white-space: normal; }
.ar-ui .ar-config__step-copy.ar-config__step-copy small { color: rgba(var(--v-theme-on-surface), .55); font-size: 10px; font-weight: 400; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__overview-grid.ar-config__overview-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 8px; }
.ar-ui .ar-config__overview-panel.ar-config__overview-panel { min-width: 0; padding: 10px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); }
.ar-ui .ar-config__overview-panel--wide.ar-config__overview-panel--wide { grid-column: 1 / -1; }
.ar-ui .ar-config__panel-head.ar-config__panel-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; font-size: 13px; font-weight: 600; }
.ar-ui .ar-config__panel-head.ar-config__panel-head small { color: rgba(var(--v-theme-on-surface), .55); font-size: 11px; font-weight: 400; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__stats.ar-config__stats { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 4px; font-size: 12px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__stats.ar-config__stats strong { color: inherit; }
.ar-ui .ar-config__tag-row.ar-config__tag-row { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; max-height: 46px; overflow: hidden; }
.ar-ui .ar-config__metric-list.ar-config__metric-list { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 11px; }
.ar-ui .ar-config__metric-list.ar-config__metric-list span { display: inline-flex; gap: 4px; min-width: 0; overflow-wrap: anywhere; white-space: normal; }
.ar-ui .ar-config__metric-list.ar-config__metric-list b { color: rgba(var(--v-theme-on-surface), .62); font-weight: 500; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns > div { display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns > div + div { padding-left: 12px; border-left: 1px solid rgba(var(--v-theme-on-surface), .07); }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns small { color: rgba(var(--v-theme-on-surface), .55); margin-bottom: 2px; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns span { display: flex; justify-content: space-between; gap: 8px; overflow-wrap: anywhere; }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 8px; }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid > div { min-width: 0; display: flex; flex-direction: column; gap: 3px; font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid > div + div { padding-left: 12px; border-left: 1px solid rgba(var(--v-theme-on-surface), .07); }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid small, .ar-config__trace-sequence small { color: rgba(var(--v-theme-on-surface), .55); }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid span { display: flex; justify-content: space-between; gap: 6px; overflow-wrap: anywhere; }
.ar-ui .ar-config__trace-sequence.ar-config__trace-sequence { display: flex; flex-wrap: wrap; gap: 3px 10px; margin-top: 8px; font-size: 10px; line-height: 1.4; }
.ar-ui .ar-config__trace-sequence.ar-config__trace-sequence small { flex: 0 0 100%; }
.ar-ui .ar-config__trace-sequence.ar-config__trace-sequence span { overflow-wrap: anywhere; }
.ar-ui .ar-config__trace-sequence--signals.ar-config__trace-sequence--signals span { color: rgba(var(--v-theme-on-surface), .72); }
.ar-ui .ar-config__judgment-tags.ar-config__judgment-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.ar-ui .ar-config__empty.ar-config__empty { color: rgba(var(--v-theme-on-surface), .48); font-size: 11px; }
.ar-ui .ar-config__source-errors.ar-config__source-errors { display: flex; align-items: flex-start; gap: 5px; margin-top: 6px; color: rgb(var(--v-theme-warning)); font-size: 10px; line-height: 1.35; }
.ar-ui .ar-config__overview-foot.ar-config__overview-foot { display: flex; align-items: center; gap: 7px; margin-top: 8px; color: rgba(var(--v-theme-on-surface), .62); font-size: 11px; }
.ar-ui .ar-config__overview-foot.ar-config__overview-foot .ar-config__last-run { margin-left: auto; }
.ar-config__muted-icon { color: rgba(var(--v-theme-on-surface), .58); }
.ar-config__overview-title { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.ar-config__step-number { display: grid; place-items: center; flex: 0 0 24px; height: 24px; border: 1px solid rgba(var(--v-theme-on-surface), .12); border-radius: 50%; font-size: 11px; font-variant-numeric: tabular-nums; }
@media (max-width: 760px) {
  .ar-ui .ar-config__pipeline.ar-config__pipeline { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__overview-grid.ar-config__overview-grid { grid-template-columns: 1fr; }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid > div + div, .ar-ui .ar-config__metric-columns.ar-config__metric-columns > div + div { padding-left: 0; border-left: 0; }
}
@container ar-ui (max-width: 760px) {
  .ar-ui .ar-config__pipeline.ar-config__pipeline { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__overview-grid.ar-config__overview-grid { grid-template-columns: 1fr; }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid > div + div, .ar-ui .ar-config__metric-columns.ar-config__metric-columns > div + div { padding-left: 0; border-left: 0; }
}
@media (max-width: 390px) {
  .ar-ui .ar-config__metric-columns.ar-config__metric-columns, .ar-ui .ar-config__trace-grid.ar-config__trace-grid { grid-template-columns: 1fr; }
}
</style>
