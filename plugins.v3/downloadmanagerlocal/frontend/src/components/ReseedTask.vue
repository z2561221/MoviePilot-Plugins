<script setup>
import './history-layout.css'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getPluginApi } from './api'
import HistoryRow from './HistoryRow.vue'
import HistoryPanel from './HistoryPanel.vue'
import { useHistoryPagination } from './historyPagination'
import { formatHistoryTime } from './historyTime'

const props = defineProps({
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
})
const runs = ref([])
const selected = ref('')
const history = useHistoryPagination()
const historyPanel = ref(null)
const task = computed(() => history.state.data?.task || {})
const items = computed(() => history.state.data?.items || [])
const counts = computed(() => history.state.data?.counts || {})
const filter = ref('important')
const cause = ref('all')
const dateText = formatHistoryTime
const labels = { added: '已添加', checking: '校验中', verified: '校验完成', seeding: '已做种',
  failed: '失败', verification_failed: '校验失败', skipped: '已跳过', pending: '待核实',
  queued: '等待执行', running: '运行中', cancelling: '停止中', cancelled: '已停止',
  completed: '已结束', partial: '部分异常', interrupted: '已中断' }
const label = state => labels[state] || '未知状态'
const color = state => ['failed', 'verification_failed'].includes(state) ? 'error'
  : ['pending', 'partial', 'interrupted'].includes(state) ? 'warning'
    : ['added', 'verified', 'seeding', 'completed'].includes(state) ? 'success'
      : ['running', 'checking', 'queued'].includes(state) ? 'info' : 'default'
const stages = { prepare: '提交前检查', fetch: '获取种子', submission: '提交下载器', postprocess: '添加后处理', verification: '做种校验', run: '运行任务' }
const filters = [{ title: '新增与待关注', value: 'important' }, { title: '全部结果', value: 'all' },
  { title: '已添加', value: 'added' }, { title: '失败', value: 'failed' },
  { title: '待核实', value: 'pending' }, { title: '已跳过', value: 'skipped' }]
const causes = {
  configuration: { title: '配置待修', color: 'error', explanation: '配置或登录凭据需要修正，检查后再试。' },
  transient: { title: '暂时异常', color: 'warning', explanation: '站点或网络暂时无法正常响应，恢复后再试。' },
  compatibility: { title: '适配异常', color: 'warning', explanation: '站点接口或返回内容与当前适配不一致，需要核对适配。' },
  unknown: { title: '原因待核', color: 'warning', explanation: '现有证据还不足以确定原因，需要结合详细说明核对。' },
  not_applicable: { title: '无法匹配', color: 'default', explanation: '这条候选不满足辅种条件，可能已删种或文件不匹配。' },
  already_present: { title: '无需重复', color: 'default', explanation: '目标任务已存在，无需再次添加。' },
  deferred: { title: '本轮暂缓', color: 'default', explanation: '本轮因缓存、限制或调度暂缓处理，后续再核对。' },
  success: { title: '辅种成功', color: 'success', explanation: '已通过添加流程，当前校验与做种进度见处理结果。' },
}
const causeFilters = [{ title: '全部归因', value: 'all' }, { title: '需关注处理', value: 'actionable' },
  ...Object.entries(causes).map(([value, entry]) => ({ title: entry.title, value }))]
const progressStates = new Set(['added', 'checking', 'verified', 'seeding', 'pending', 'queued', 'running', 'cancelling'])
const successfulStates = new Set(['added', 'checking', 'verified', 'seeding'])
const causeInfo = item => causes[item.cause_category] || (successfulStates.has(item.state) ? causes.success : causes.unknown)
const resultLabel = item => progressStates.has(item.state) ? label(item.state) : causeInfo(item).title
const resultColor = item => progressStates.has(item.state) ? color(item.state) : causeInfo(item).color
const responseKinds = { torrent: '有效种子', html_login: '登录网页', html_waf: '人机验证页',
  html_deleted: '删种提示页', html_other: '普通网页', json_error: '接口业务错误',
  empty: '空响应', invalid_torrent: '非有效种子' }
const responseLabel = kind => responseKinds[kind] || kind
const hasValue = value => value !== undefined && value !== null && String(value).trim() !== ''

function resultSubtitle(item) {
  let reason = String(item.message || '').trim()
  if (!reason && item.response_kind) reason = `站点返回${responseLabel(item.response_kind)}`
  if (hasValue(item.http_status) && !/HTTP\s*[:：]?\s*\d{3}\b/i.test(reason)) {
    reason = `${reason}${reason ? ' ' : ''}（HTTP ${item.http_status}）`
  }
  const hint = String(item.action_hint || '').trim()
  const normalize = text => text.replace(/[\s，。；：、,.!！?？;:]/g, '')
  const normalizedHint = normalize(hint)
  const repeatsExisting = item.cause_category === 'already_present'
    && /^(?:无需重复(?:添加)?|(?:目标任务|目标种子|种子|任务)?已存在(?:无需重复(?:添加)?)?)$/.test(normalizedHint)
  const conciseHint = normalizedHint && normalizedHint !== '无需处理' && !repeatsExisting
    && !normalize(reason).includes(normalizedHint) ? hint : ''
  return [item.site || '本轮任务', reason, conciseHint].filter(Boolean).join(' · ')
}

function resultKey(item) {
  const identity = item.result_id || `${item.recorded_at}:${item.provider}:${item.source_downloader}:${item.source_hash}:${item.site}:${item.downloader}:${item.target_hash}`
  return `${props.pluginId}:${task.value.task_id}:${identity}`
}

function diagnosticFacts(item) {
  return [
    { label: 'HTTP 状态码', value: item.http_status },
    { label: '响应类型', value: responseLabel(item.response_kind) },
    { label: '业务错误码', value: item.business_code },
    { label: '原因码', value: item.reason_code },
    { label: '处理阶段', value: stages[item.stage] || item.stage },
  ].filter(fact => hasValue(fact.value))
}

const retryFormatter = new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })
function retryTime(value) {
  const timestamp = Number(value)
  if (!Number.isFinite(timestamp) || timestamp <= 0) return ''
  const date = new Date(timestamp * 1000)
  if (Number.isNaN(date.getTime())) return ''
  const parts = Object.fromEntries(retryFormatter.formatToParts(date).map(part => [part.type, part.value]))
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`
}

const causeCounts = computed(() => history.state.data?.cause_counts ?? task.value.cause_counts ?? {})
const causeSummary = computed(() => Object.entries(causes)
  .filter(([key]) => key !== 'success' && Number(causeCounts.value[key]) > 0)
  .map(([key, entry]) => `${entry.title} ${causeCounts.value[key]}`).join(' · '))
const filterSummary = computed(() => history.state.data?.filter_summary ?? task.value.filter_summary ?? {})
const prefilterKinds = { unconfigured: '未配置站点', unselected: '未选站点', already_present: '已存在',
  success_cache: '成功缓存', failure_cache: '失败缓存' }
const prefilterSummary = computed(() => Object.entries(prefilterKinds).map(([key, title]) => {
  const summary = filterSummary.value
  const itemCount = Number(summary[`${key}_items`]) || 0
  const siteCount = Number(summary[`${key}_sites`]) || 0
  if (siteCount > 0) return `${title} ${siteCount} 个${itemCount > 0 ? `（${itemCount} 条）` : ''}`
  return itemCount > 0 ? `${title} ${itemCount} 条` : ''
}).filter(Boolean).join(' · '))
const runOptions = computed(() => runs.value.map(run => ({ value: run.task_id,
  title: `${dateText(run.created_at)} · ${label(run.status)}` })))
const metrics = computed(() => [{ title: '已添加', key: 'added', color: 'success' },
  { title: '失败', key: 'failed', color: 'error' }, { title: '待核实', key: 'pending', color: 'warning' },
  { title: '跳过', key: 'skipped', color: 'default' }])
let timer

function scheduleRefresh() {
  clearTimeout(timer)
  if (props.canManage && ['queued', 'running', 'cancelling'].includes(runs.value[0]?.status)) {
    timer = setTimeout(() => { void refresh() }, 5000)
  }
}

function loadResults(page, scroll = false, refreshRuns = false) {
  if (!props.canManage || !props.api) return
  const { api, pluginId } = props
  const state = filter.value
  const selectedCause = cause.value
  let run = selected.value
  let readRuns = refreshRuns
  return history.load(async (index, signal, pageSize) => {
    const options = { signal, feedback: 'silent' }
    if (readRuns) {
      const response = await getPluginApi(api, pluginId, 'reseed/history', { ...options, params: { offset: 0, limit: 100 } })
      signal.throwIfAborted()
      runs.value = response.items || []
      readRuns = false
      if (!runs.value.some(item => item.task_id === run)) {
        run = runs.value[0]?.task_id || ''
        selected.value = run
        if (index > 1) return { total: 0 }
      }
    }
    if (!run) return { items: [], total: 0 }
    const result = await getPluginApi(api, pluginId, 'reseed/results', { ...options,
      params: { task_id: run, state, cause: selectedCause, offset: (index - 1) * pageSize, limit: pageSize } })
    if (result.task_id !== run) throw new Error('返回的辅种轮次已变化，请重试')
    return result
  }, { page, scroll })
}

async function refresh() {
  await loadResults(undefined, false, true)
}

function selectRun(value) {
  if (!props.canManage || value === selected.value) return
  selected.value = value
  void loadResults(1, true)
}
function selectFilter(value) {
  if (!props.canManage || value === filter.value) return
  filter.value = value
  void loadResults(1, true)
}
function selectCause(value) {
  if (!props.canManage || value === cause.value) return
  cause.value = value || 'all'
  void loadResults(1, true)
}
function toggleMetricFilter(value) {
  selectFilter(filter.value === value ? 'important' : value)
}
watch(() => [props.api, props.pluginId, props.canManage], () => {
  clearTimeout(timer)
  history.reset()
  runs.value = []; selected.value = ''; filter.value = 'important'; cause.value = 'all'
  void refresh()
}, { immediate: true, flush: 'sync' })
watch(() => [runs.value, history.state.loading], () => {
  clearTimeout(timer)
  if (!history.state.loading) scheduleRefresh()
})
onBeforeUnmount(() => clearTimeout(timer))
defineExpose({ refresh, refreshing: computed(() => history.state.loading), handleBack: () => historyPanel.value?.handleBack?.() === true })
</script>

<template>
  <HistoryPanel ref="historyPanel" class="dm-ui dm-reseed" :pagination="history.state" :can-view="canManage" label="辅种记录" title="辅种记录" :subtitle="`共 ${runs.length} 轮`"
    @page="loadResults($event, true)" @retry="history.retry" @page-size="history.changePageSize">
    <template #tools>
      <div v-if="canManage" class="dm-reseed-filters">
        <VSelect :model-value="selected" :items="runOptions" label="执行轮次" density="compact" variant="outlined"
          hide-details :disabled="!runs.length" @update:model-value="selectRun">
          <template #selection="{ item }"><span class="dm-reseed-selection" :title="item.title">{{ item.title }}</span></template>
        </VSelect>
        <VSelect :model-value="filter" :items="filters" label="处理结果" density="compact" variant="outlined"
          hide-details @update:model-value="selectFilter">
          <template #selection="{ item }"><span class="dm-reseed-selection" :title="item.title">{{ item.title }}</span></template>
        </VSelect>
        <VSelect :model-value="cause" :items="causeFilters" label="归因分类" density="compact" variant="outlined"
          hide-details @update:model-value="selectCause">
          <template #selection="{ item }"><span class="dm-reseed-selection" :title="item.title">{{ item.title }}</span></template>
        </VSelect>
      </div>
    </template>
    <template #summary>
      <VAlert v-if="!canManage" type="info" variant="tonal" density="compact">需要管理员权限查看辅种记录。</VAlert>
      <template v-if="task.task_id">
        <div class="dm-reseed-summary">
          <VChip size="small" variant="tonal" :color="color(task.status)">执行 · {{ label(task.status) }}</VChip>
          <span>扫描 {{ task.scanned || 0 }} · 命中 {{ task.matched || 0 }}</span>
          <VChip v-for="metric in metrics" :key="metric.key" size="small" :variant="filter === metric.key ? 'flat' : 'tonal'" :color="metric.color"
            :aria-pressed="filter === metric.key" role="button" :tabindex="canManage ? 0 : -1" :disabled="!canManage"
            @click="toggleMetricFilter(metric.key)">
            {{ metric.title }} {{ counts[metric.key] || 0 }}
          </VChip>
        </div>
        <div v-if="causeSummary" class="dm-history-entry-meta dm-reseed-distribution" :title="causeSummary">{{ causeSummary }}</div>
        <div v-if="prefilterSummary" class="dm-history-entry-meta dm-reseed-distribution" :title="prefilterSummary">前置过滤 · {{ prefilterSummary }}</div>
        <div v-if="task.message || task.phase || task.resumed" class="dm-history-entry-meta">{{ [task.message || task.phase, task.resumed ? '从上次断点继续' : ''].filter(Boolean).join(' · ') }}</div>
      </template>
    </template>
    <template v-if="task.task_id">
      <div v-for="item in items" :key="resultKey(item)" class="dm-reseed-entry">
        <HistoryRow :time="dateText(item.recorded_at || task.created_at)" :name="item.source_name || '旧记录未保存名称'"
          :subtitle="resultSubtitle(item)" :status="resultLabel(item)" :color="resultColor(item)">
          <dl class="dm-history-facts">
            <dt>处理结果</dt><dd>{{ label(item.state) }}</dd>
            <dt>归因分类</dt><dd>{{ causeInfo(item).title }} · {{ causeInfo(item).explanation }}</dd>
            <dt>建议操作</dt><dd>{{ item.action_hint || '未记录建议，请结合详细说明核对' }}</dd>
            <dt>详细说明</dt><dd class="dm-reseed-message">{{ item.message || '未记录详细说明' }}</dd>
          </dl>
          <template v-if="diagnosticFacts(item).length">
            <div class="dm-reseed-detail-heading">诊断依据</div>
            <dl class="dm-history-facts">
              <template v-for="fact in diagnosticFacts(item)" :key="fact.label">
                <dt>{{ fact.label }}</dt><dd>{{ fact.value }}</dd>
              </template>
            </dl>
          </template>
          <dl class="dm-history-facts">
            <template v-if="retryTime(item.retry_at)"><dt>下次可重试</dt><dd>{{ retryTime(item.retry_at) }}（本地时间）</dd></template>
            <dt>站点</dt><dd>{{ item.site || '未记录站点' }}</dd>
            <dt>辅种来源</dt><dd>{{ item.provider === 'pieces' ? 'Pieces' : 'IYUU' }}</dd>
            <dt>来源下载器</dt><dd>{{ item.source_downloader || '未记录源下载器' }}</dd>
            <dt>目标下载器</dt><dd>{{ item.downloader || '未记录目标下载器' }}</dd>
            <dt>源种 hash</dt><dd>{{ item.source_hash || '未记录' }}</dd>
            <dt>目标 hash</dt><dd>{{ item.target_hash || '未记录' }}</dd>
            <template v-if="item.related_result_id"><dt>关联原记录 ID</dt><dd>{{ item.related_result_id }}</dd></template>
          </dl>
        </HistoryRow>
      </div>
      <div v-if="!history.state.loading && !history.state.error && !items.length" class="dm-history-empty">
        <VIcon icon="mdi-sprout-outline" size="40" />
        <div>{{ cause === 'all' && filter === 'important' && counts.skipped && !counts.added && !counts.failed && !counts.pending && !causeCounts.configuration
          ? '本轮均为跳过记录，可切换结果筛选查看。' : '当前筛选没有辅种记录，可调整结果或归因筛选。' }}</div>
      </div>
    </template>
    <div v-else-if="canManage && history.state.data && !history.state.loading && !history.state.error" class="dm-history-empty">
      <VIcon icon="mdi-sprout-outline" size="40" /><div>暂无辅种记录</div>
    </div>
  </HistoryPanel>
</template>

<style scoped>
.dm-reseed { background: transparent; min-width: 0; }
.dm-ui .dm-reseed-filters { display: grid; grid-template-columns: minmax(0, 1.6fr) repeat(2, minmax(0, 1fr)); gap: 8px; flex: 1 1 100%; min-width: 0; width: 100%; margin: 0; padding: 0; }
.dm-ui .dm-reseed-filters > :deep(.v-input),
.dm-ui .dm-reseed-filters :deep(.v-input__control),
.dm-ui .dm-reseed-filters :deep(.v-field) { min-width: 0; width: 100%; }
.dm-ui .dm-reseed-filters :deep(.v-field__input) { min-width: 0; min-height: 40px; flex-wrap: nowrap; }
.dm-ui .dm-reseed-filters :deep(.v-select__selection) { min-width: 0; max-width: 100%; overflow: hidden; }
.dm-reseed-selection { display: block; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dm-reseed-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px; }
.dm-reseed-distribution { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.dm-reseed-detail-heading { margin-top: 8px; font-size: 12px; font-weight: 600; }
.dm-history-facts .dm-reseed-message { white-space: pre-wrap; }
@container dm-history (max-width: 32rem) {
  .dm-ui .dm-reseed-filters { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .dm-ui .dm-reseed-filters :deep(.v-field__input) { padding-inline: 6px; font-size: 12px; }
}
@media (max-width: 760px) {
  .dm-ui .dm-reseed-filters { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .dm-ui .dm-reseed-filters :deep(.v-field__input) { padding-inline: 6px; font-size: 12px; }
}
</style>
