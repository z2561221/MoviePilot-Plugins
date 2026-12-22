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
const filter = ref('failed')
const cause = ref('all')
const site = ref('')
const keyword = ref('')
const reason = ref('')
const statisticsOpen = ref(false)
const moreFiltersOpen = ref(false)
const activeRecord = ref('')
const dateText = formatHistoryTime
const labels = { added: '添加成功', checking: '校验中', verified: '校验完成', seeding: '已做种',
  failed: '添加失败', verification_failed: '校验失败', skipped: '本轮跳过', pending: '待核实',
  queued: '等待执行', running: '运行中', cancelling: '停止中', cancelled: '已停止',
  completed: '已结束', partial: '部分异常', interrupted: '已中断' }
const label = state => labels[state] || '未知状态'
const color = state => ['failed', 'verification_failed'].includes(state) ? 'error'
  : ['pending', 'partial', 'interrupted'].includes(state) ? 'warning'
    : ['added', 'verified', 'seeding', 'completed'].includes(state) ? 'success'
      : ['running', 'checking', 'queued'].includes(state) ? 'info' : 'default'
const stages = { prepare: '提交前检查', fetch: '获取种子', submission: '提交下载器', postprocess: '添加后处理', verification: '做种校验', run: '运行任务' }
const filters = [{ title: '新增与待关注', value: 'important' }, { title: '全部记录', value: 'all' },
  { title: '添加成功', value: 'added' }, { title: '添加失败', value: 'failed' },
  { title: '待核实', value: 'pending' }, { title: '本轮跳过', value: 'skipped' }]
const causes = {
  configuration: { title: '配置待修', color: 'error', explanation: '配置或登录凭据需要修正，检查后再试。' },
  transient: { title: '暂时异常', color: 'warning', explanation: '站点或网络暂时无法正常响应，恢复后再试。' },
  compatibility: { title: '适配异常', color: 'warning', explanation: '站点接口或返回内容与当前适配不一致，需要核对适配。' },
  unknown: { title: '原因待核', color: 'warning', explanation: '现有证据还不足以确定原因，需要结合详细说明核对。' },
  not_applicable: { title: '无法匹配', color: 'default', explanation: '这条候选不满足辅种条件，可能已删种或文件不匹配。' },
  already_present: { title: '无需重复', color: 'default', explanation: '目标任务已存在，无需再次添加。' },
  deferred: { title: '本轮暂缓', color: 'default', explanation: '本轮因缓存、限制或调度暂缓处理，后续再核对。' },
  success: { title: '添加成功', color: 'success', explanation: '下载器已接收任务，校验与做种进度见处理结果。' },
}
const causeFilters = [{ title: '全部归因', value: 'all' }, { title: '需关注处理', value: 'actionable' },
  ...Object.entries(causes).map(([value, entry]) => ({ title: entry.title, value }))]
const progressStates = new Set(['added', 'checking', 'verified', 'seeding', 'pending', 'queued', 'running', 'cancelling'])
const successfulStates = new Set(['added', 'checking', 'verified', 'seeding'])
const causeInfo = item => causes[item.cause_category] || (successfulStates.has(item.state) ? causes.success : causes.unknown)
const resultLabel = item => labels[item.state] ? label(item.state) : causeInfo(item).title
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
  return [reason, conciseHint].filter(Boolean).join(' · ') || label(item.state)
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

function retryTime(value) {
  const timestamp = Number(value)
  if (!Number.isFinite(timestamp) || timestamp <= 0) return ''
  const date = new Date(timestamp * 1000)
  if (Number.isNaN(date.getTime())) return ''
  return formatHistoryTime(timestamp)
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
const metrics = computed(() => [{ title: '添加成功', key: 'added', color: 'success' },
  { title: '添加失败', key: 'failed', color: 'error' }, { title: '本轮跳过', key: 'skipped', color: 'default' },
  { title: '全部记录', key: 'all', color: 'default' }])
const allCount = computed(() => ['added', 'failed', 'pending', 'skipped'].reduce((total, key) => total + (Number(counts.value[key]) || 0), 0))
const siteOptions = computed(() => [{ title: '全部站点', value: '' }, ...[...new Set([
  ...(history.state.data?.sites || []), site.value,
].filter(Boolean))].map(value => ({ title: value, value }))])
const reasonGroups = computed(() => [...(history.state.data?.reason_groups || [])].sort((a, b) =>
  ['failed', 'pending', 'added', 'skipped'].indexOf(a.state) - ['failed', 'pending', 'added', 'skipped'].indexOf(b.state) || b.count - a.count))
const recordIndex = computed(() => items.value.findIndex(item => resultKey(item) === activeRecord.value))
const recordOffset = computed(() => (history.state.page - 1) * history.state.pageSize + recordIndex.value)
const retryLabels = { scheduled: '等待重试', stopped: '已停止重试', configuration: '等待配置更新', disabled: '自动重试已关闭' }
const runStatus = computed(() => {
  if (!task.value.scan_pending) return label(task.value.status)
  return task.value.addition_limit > 0 && task.value.submission_count >= task.value.addition_limit
    ? '本轮名额已满，下轮继续扫描' : '已保存进度，下轮继续扫描'
})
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
  const selectedSite = site.value
  const selectedKeyword = keyword.value.trim()
  const selectedReason = reason.value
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
      params: { task_id: run, state, cause: selectedCause, site: selectedSite, keyword: selectedKeyword, reason: selectedReason,
        order: 'desc', offset: (index - 1) * pageSize, limit: pageSize } })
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
  activeRecord.value = ''
  site.value = ''
  keyword.value = ''
  reason.value = ''
  cause.value = 'all'
  filter.value = 'failed'
  statisticsOpen.value = false
  void loadResults(1, true)
}
function selectFilter(value) {
  if (!props.canManage || value === filter.value) return
  filter.value = value
  activeRecord.value = ''
  reason.value = ''
  void loadResults(1, true)
}
function selectCause(value) {
  if (!props.canManage || value === cause.value) return
  cause.value = value || 'all'
  activeRecord.value = ''
  void loadResults(1, true)
}
function toggleMetricFilter(value) {
  selectFilter(filter.value === value ? 'all' : value)
}
function selectSite(value) {
  if (!props.canManage) return
  site.value = value || ''
  activeRecord.value = ''
  void loadResults(1, true)
}
function search(value) {
  if (!props.canManage) return
  keyword.value = value || ''
  activeRecord.value = ''
  void loadResults(1, true)
}
function selectReason(group) {
  if (!props.canManage) return
  filter.value = group.state
  reason.value = group.reason
  site.value = ''
  keyword.value = ''
  cause.value = 'all'
  activeRecord.value = ''
  statisticsOpen.value = false
  void loadResults(1, true)
}
function clearFilters() {
  if (!props.canManage) return
  filter.value = 'all'
  cause.value = 'all'
  site.value = ''
  keyword.value = ''
  reason.value = ''
  activeRecord.value = ''
  statisticsOpen.value = false
  moreFiltersOpen.value = false
  void loadResults(1, true)
}
async function moveRecord(direction) {
  if (!props.canManage || history.state.loading || recordIndex.value < 0) return
  const next = recordIndex.value + direction
  if (next >= 0 && next < items.value.length) {
    activeRecord.value = resultKey(items.value[next])
    return
  }
  const offset = recordOffset.value + direction
  if (offset < 0 || offset >= history.state.total) return
  const previous = activeRecord.value
  const response = await loadResults(history.state.page + direction, true)
  if (!response || previous !== activeRecord.value) return
  const item = direction > 0 ? items.value[0] : items.value.at(-1)
  activeRecord.value = item ? resultKey(item) : ''
}
function handleBack() {
  if (statisticsOpen.value) {
    statisticsOpen.value = false
    return true
  }
  if (moreFiltersOpen.value) {
    moreFiltersOpen.value = false
    return true
  }
  return historyPanel.value?.handleBack?.() === true
}
watch(() => [props.api, props.pluginId, props.canManage], () => {
  clearTimeout(timer)
  history.reset()
  runs.value = []
  selected.value = ''
  filter.value = 'failed'
  cause.value = 'all'
  site.value = ''
  keyword.value = ''
  reason.value = ''
  activeRecord.value = ''
  statisticsOpen.value = false
  moreFiltersOpen.value = false
  void refresh()
}, { immediate: true, flush: 'sync' })
watch(() => [runs.value, history.state.loading], () => {
  clearTimeout(timer)
  if (!history.state.loading) scheduleRefresh()
})
onBeforeUnmount(() => clearTimeout(timer))
defineExpose({ refresh, refreshing: computed(() => history.state.loading), handleBack })
</script>

<template>
  <HistoryPanel ref="historyPanel" class="dm-ui dm-reseed" :pagination="history.state" :can-view="canManage" label="辅种记录" title="辅种记录"
    @page="loadResults($event, true)" @retry="history.retry" @page-size="history.changePageSize">
    <template #columns><span>记录时间</span><span>源任务 / 处理结果</span><span>目标站点</span><span class="dm-history-status-heading">状态</span><span></span></template>
    <template #tools>
      <div v-if="canManage" class="dm-reseed-round">
        <VSelect :model-value="selected" :items="runOptions" label="执行轮次" density="compact" variant="outlined"
          hide-details :disabled="!runs.length" @update:model-value="selectRun" />
        <div v-if="task.task_id" class="dm-reseed-run-summary">
          <span>已扫描 {{ task.scanned || 0 }} 个源任务</span><span>找到 {{ task.matched || 0 }} 条站点候选</span>
          <VChip size="small" variant="tonal" :color="color(task.status)">{{ runStatus }}</VChip>
          <VBtn variant="text" size="small" append-icon="mdi-chevron-right" @click="statisticsOpen = true">本轮统计</VBtn>
        </div>
      </div>
      <div v-if="canManage" class="dm-reseed-filters">
        <div class="dm-reseed-segments" role="group" aria-label="处理结果">
          <VChip v-for="metric in metrics" :key="metric.key" size="small" :variant="filter === metric.key ? 'flat' : 'tonal'" :color="metric.color"
            :aria-pressed="filter === metric.key" role="button" :tabindex="canManage ? 0 : -1" :disabled="!canManage"
            @click="toggleMetricFilter(metric.key)">
            {{ metric.title }} {{ metric.key === 'all' ? allCount : counts[metric.key] || 0 }}
          </VChip>
        </div>
        <VSelect :model-value="site" :items="siteOptions" label="目标站点" density="compact" variant="outlined" hide-details @update:model-value="selectSite" />
        <VTextField :model-value="keyword" label="搜索名称或原因" prepend-inner-icon="mdi-magnify" clearable
          density="compact" variant="outlined" hide-details @update:model-value="search" />
        <VMenu v-model="moreFiltersOpen" :close-on-content-click="false">
          <template #activator="{ props: menuProps }"><VBtn v-bind="menuProps" icon="mdi-filter-variant" variant="text" size="small"
            title="更多筛选" aria-label="更多筛选" /></template>
          <VCard class="dm-ui pa-3" width="300">
            <VSelect :model-value="filter" :items="filters" label="处理结果" density="compact" variant="outlined" hide-details @update:model-value="selectFilter" />
            <VSelect :model-value="cause" :items="causeFilters" class="mt-3" label="归因分类" density="compact" variant="outlined" hide-details @update:model-value="selectCause" />
          </VCard>
        </VMenu>
      </div>
    </template>
    <template #summary>
      <VAlert v-if="!canManage" type="info" variant="tonal" density="compact">需要管理员权限查看辅种记录。</VAlert>
      <div v-if="canManage && (reason || cause !== 'all' || filter === 'pending' || filter === 'important')" class="dm-reseed-summary">
        <span>{{ reason || filters.find(item => item.value === filter)?.title }}</span>
        <span v-if="cause !== 'all'">{{ causeFilters.find(item => item.value === cause)?.title }}</span>
        <VBtn variant="text" size="small" @click="clearFilters">清除全部筛选</VBtn>
      </div>
    </template>
    <template v-if="canManage && task.task_id">
      <div v-for="item in items" :key="resultKey(item)" class="dm-reseed-entry">
        <HistoryRow :time="dateText(item.recorded_at || task.created_at)" :name="item.source_name || '旧记录未保存名称'"
          :subtitle="item.summary || resultSubtitle(item)" :status="resultLabel(item)" :color="resultColor(item)"
          :detail-open="activeRecord === resultKey(item)" @update:detail-open="value => activeRecord = value ? resultKey(item) : ''">
          <template #context><span class="dm-reseed-site" :title="item.site">{{ item.site || '—' }}</span></template>
          <VAlert v-if="history.state.error" type="error" variant="tonal" density="compact">{{ history.state.error }}</VAlert>
          <dl class="dm-history-facts">
            <dt>处理结果</dt><dd>{{ item.summary || label(item.state) }}</dd>
            <template v-if="item.retry_state && retryLabels[item.retry_state]"><dt>重试状态</dt><dd>{{ retryLabels[item.retry_state] }}</dd></template>
            <template v-if="Number(item.failure_count) > 0"><dt>连续失败次数</dt><dd>{{ item.failure_count }} 次</dd></template>
            <template v-if="retryTime(item.retry_at)"><dt>最早可重试时间</dt><dd>{{ retryTime(item.retry_at) }}（上海时间）</dd></template>
            <dt>归因分类</dt><dd>{{ causeInfo(item).title }} · {{ causeInfo(item).explanation }}</dd>
            <dt>建议操作</dt><dd>{{ item.action_hint || '未记录' }}</dd>
            <dt>详细说明</dt><dd class="dm-reseed-message">{{ item.message || item.summary || '未记录详细说明' }}</dd>
          </dl>
          <template v-if="diagnosticFacts(item).length">
            <div class="dm-reseed-detail-heading">诊断依据</div>
            <dl class="dm-history-facts">
              <template v-for="fact in diagnosticFacts(item)" :key="fact.label"><dt>{{ fact.label }}</dt><dd>{{ fact.value }}</dd></template>
            </dl>
          </template>
          <dl class="dm-history-facts">
            <dt>目标站点</dt><dd>{{ item.site || '未记录站点' }}</dd>
            <dt>辅种来源</dt><dd>{{ item.provider === 'pieces' ? 'Pieces' : 'IYUU' }}</dd>
            <dt>来源下载器</dt><dd>{{ item.source_downloader || '未记录源下载器' }}</dd>
            <dt>目标下载器</dt><dd>{{ item.downloader || '未记录目标下载器' }}</dd>
            <dt>源种 hash</dt><dd>{{ item.source_hash || '未记录' }}</dd>
            <dt>目标 hash</dt><dd>{{ item.target_hash || '未记录' }}</dd>
            <template v-if="item.related_result_id"><dt>关联原记录 ID</dt><dd>{{ item.related_result_id }}</dd></template>
          </dl>
          <template #detail-actions>
            <span class="dm-history-count">{{ recordOffset + 1 }} / {{ history.state.total }}</span>
            <VBtn variant="text" :disabled="history.state.loading || recordOffset <= 0" @click="moveRecord(-1)">上一条</VBtn>
            <VBtn variant="text" :disabled="history.state.loading || recordOffset >= history.state.total - 1" @click="moveRecord(1)">下一条</VBtn>
          </template>
        </HistoryRow>
      </div>
      <div v-if="!history.state.loading && !history.state.error && !items.length" class="dm-history-empty">
        <VIcon icon="mdi-sprout-outline" size="40" />
        <div>{{ filter === 'failed' && counts.skipped && !counts.added && !counts.failed && !counts.pending
          ? '本轮均为跳过记录' : '没有符合条件的记录' }}</div>
        <VBtn variant="text" @click="clearFilters">清除全部筛选</VBtn>
      </div>
    </template>
    <div v-else-if="canManage && history.state.data && !history.state.loading && !history.state.error" class="dm-history-empty">
      <VIcon icon="mdi-sprout-outline" size="40" /><div>暂无辅种记录</div>
    </div>
    <VDialog v-if="canManage" v-model="statisticsOpen" max-width="720" scrollable>
      <VCard class="dm-ui dm-history-detail-card">
        <VCardTitle class="dm-history-dialog-title dm-dialog-title">本轮统计<VSpacer />
          <VBtn icon="mdi-close" variant="text" size="small" title="关闭本轮统计" aria-label="关闭本轮统计" @click="statisticsOpen = false" />
        </VCardTitle>
        <VDivider />
        <VCardText class="dm-history-dialog-body dm-dialog-body">
          <dl class="dm-history-facts">
            <dt>执行轮次</dt><dd>{{ dateText(task.created_at) }}</dd>
            <dt>扫描源任务</dt><dd>{{ task.scanned || 0 }} 个</dd>
            <dt>站点候选</dt><dd>{{ task.matched || 0 }} 条</dd>
            <dt>处理记录</dt><dd>{{ allCount }} 条</dd>
            <dt>本轮新增</dt><dd>{{ counts.added || 0 }} 条<template v-if="task.addition_limit > 0">，上限 {{ task.addition_limit }} 条</template></dd>
            <template v-if="typeof task.scan_pending === 'boolean'"><dt>下轮扫描</dt><dd>{{ task.scan_pending ? '从未完成的批次继续' : '从头开始' }}</dd></template>
            <template v-if="task.message || task.phase"><dt>执行状态</dt><dd>{{ task.message || task.phase }}</dd></template>
            <template v-if="task.resumed"><dt>扫描进度</dt><dd>从上次断点继续</dd></template>
          </dl>
          <div v-if="causeSummary" class="dm-history-entry-meta">{{ causeSummary }}</div>
          <div v-if="prefilterSummary" class="dm-history-entry-meta">前置过滤 · {{ prefilterSummary }}</div>
          <div class="dm-reseed-breakdown">
            <VBtn v-for="group in reasonGroups" :key="group.state + ':' + group.reason" class="dm-reseed-reason" variant="text" @click="selectReason(group)">
              <VChip size="small" variant="tonal" :color="color(group.state)">{{ label(group.state) }}</VChip>
              <span class="dm-reseed-breakdown-reason">{{ group.reason }}</span><strong>{{ group.count }} 条</strong><VIcon icon="mdi-chevron-right" />
            </VBtn>
          </div>
        </VCardText>
        <VDivider /><VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" @click="clearFilters">查看全部记录</VBtn><VBtn variant="text" @click="statisticsOpen = false">关闭</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </HistoryPanel>
</template>

<style scoped>
.dm-reseed { --dm-history-status-track: 6rem; --dm-history-columns: 120px minmax(0, 1fr) 100px var(--dm-history-status-track) 4em; background: transparent; min-width: 0; }
.dm-reseed :deep(.dm-history-summary) { grid-template-areas: "time name site status action"; }
.dm-reseed-site { grid-area: site; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: rgba(var(--v-theme-on-surface), .6); font-size: 12px; }
.dm-reseed-round { display: flex; align-items: center; gap: 16px; width: 100%; min-width: 0; }
.dm-reseed-round > :deep(.v-input) { flex: 0 1 280px; min-width: 0; }
.dm-reseed-run-summary { display: flex; flex: 1; align-items: center; flex-wrap: wrap; gap: 8px 14px; font-size: 12px; color: rgba(var(--v-theme-on-surface), .6); font-variant-numeric: tabular-nums; }
.dm-reseed-run-summary > :deep(.v-btn) { margin-left: auto; }
.dm-ui .dm-reseed-filters { display: grid; grid-template-columns: auto minmax(120px, 1fr) minmax(180px, 1.5fr) auto; gap: 8px; align-items: center; flex: 1 1 100%; min-width: 0; width: 100%; margin: 6px 0 0; padding: 0; }
.dm-ui .dm-reseed-filters > :deep(.v-input),
.dm-ui .dm-reseed-filters :deep(.v-input__control),
.dm-ui .dm-reseed-filters :deep(.v-field) { min-width: 0; width: 100%; }
.dm-ui .dm-reseed-filters :deep(.v-field__input) { min-width: 0; min-height: 40px; flex-wrap: nowrap; }
.dm-reseed-segments { display: flex; gap: 4px; align-items: center; min-width: 0; }
.dm-reseed-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; }
.dm-reseed-detail-heading { margin-top: 8px; font-size: 12px; font-weight: 600; }
.dm-history-facts .dm-reseed-message { white-space: pre-wrap; }
.dm-reseed-breakdown { display: grid; gap: 4px; margin-top: 16px; }
.dm-reseed-reason { height: auto; min-height: 36px; padding-block: 8px; text-transform: none; }
.dm-reseed-breakdown :deep(.v-btn__content) { display: grid; width: 100%; grid-template-columns: auto minmax(0, 1fr) auto auto; gap: 10px; }
.dm-reseed-breakdown-reason { white-space: normal; overflow-wrap: anywhere; text-align: left; font-size: 12px; }
@container dm-history (max-width: 930px) {
  .dm-ui .dm-reseed-filters { grid-template-columns: minmax(120px, 1fr) minmax(180px, 1.5fr) auto; }
  .dm-reseed-segments { grid-column: 1 / -1; }
}
@container dm-history (max-width: 760px) {
  .dm-reseed-round { flex-wrap: wrap; gap: 8px; }
  .dm-reseed-round > :deep(.v-input) { flex: 1 1 100%; }
  .dm-reseed-segments { justify-content: space-between; gap: 2px; }
  .dm-reseed-segments > :deep(.v-chip) { font-size: 11px; padding-inline: 6px; }
}
@container dm-history (max-width: 32rem) {
  .dm-reseed :deep(.dm-history-summary) { grid-template-columns: minmax(0, 1fr) minmax(0, .7fr) var(--dm-history-status-track) 4em; grid-template-areas: "name name name name" "time site status action"; }
}
@media (max-width: 760px) {
  .dm-reseed-round { flex-wrap: wrap; gap: 8px; }
  .dm-reseed-round > :deep(.v-input) { flex: 1 1 100%; }
  .dm-ui .dm-reseed-filters { grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr) auto; }
  .dm-reseed-segments { grid-column: 1 / -1; justify-content: space-between; gap: 2px; }
  .dm-reseed-segments > :deep(.v-chip) { font-size: 11px; padding-inline: 6px; }
}
</style>
