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
const tier = ref('')
const order = ref('desc')
const site = ref('')
const keyword = ref('')
const reason = ref('')
const statisticsOpen = ref(false)
const expandedReason = ref('')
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

const formatCount = value => (Number(value) || 0).toLocaleString('en-US')
const dateOnly = value => dateText(value).split(' ')[0]
const runOptions = computed(() => runs.value.map(run => ({ value: run.task_id, title: dateOnly(run.created_at) })))
const states = ['added', 'failed', 'skipped', 'pending']
const totalOf = totals => states.reduce((sum, key) => sum + (Number(totals[key]) || 0), 0)
const allCount = computed(() => totalOf(counts.value))
const hasBreakdown = computed(() => Array.isArray(history.state.data?.breakdown))
const filteredCounts = computed(() => history.state.data?.state_counts ?? counts.value)
const resultStates = computed(() => states.filter(key => key !== 'pending' || counts.value.pending || filter.value === key))
const metrics = computed(() => ['all', ...resultStates.value].map(key => ({ key, title: key === 'all' ? '全部记录' : label(key),
  count: formatCount(key === 'all' ? totalOf(filteredCounts.value) : filteredCounts.value[key]) })))
const hasFilters = computed(() => Boolean(site.value || keyword.value || reason.value || tier.value))
const filterSummary = computed(() => history.state.data?.filter_summary ?? task.value.filter_summary ?? {})
const prefilterKinds = { unconfigured: '未配置站点', unselected: '未选站点', already_present: '任务已存在',
  success_cache: '成功缓存', failure_cache: '失败缓存' }
const prefilters = computed(() => Object.entries(prefilterKinds).flatMap(([key, title]) => {
  const n = filterSummary.value[key + '_items']
  const sites = filterSummary.value[key + '_sites']
  const value = [sites > 0 && formatCount(sites) + ' 个', n > 0 && formatCount(n) + ' 条'].filter(Boolean).join(' · ')
  return value ? [{ title, value }] : []
}))
function optionsFor(title, totals, selected) {
  const entries = Object.entries(totals).filter(([name]) => name).sort((a, b) => b[1] - a[1])
  if (selected && !Object.hasOwn(totals, selected)) entries.push([selected, 0])
  return [{ title, value: '' }, ...entries.map(([value, n]) => ({ value, title: n == null ? value : value + '　' + formatCount(n) }))]
}
const siteOptions = computed(() => optionsFor('全部站点', history.state.data?.site_counts ??
  Object.fromEntries((history.state.data?.sites || []).map(name => [name, null])), site.value))
const groups = computed(() => history.state.data?.breakdown ?? history.state.data?.reason_groups ?? [])
const reasonOptions = computed(() => {
  const current = history.state.data?.reason_counts
  if (current) return optionsFor('全部原因', current, reason.value)
  const totals = new Map()
  for (const row of groups.value) {
    if (filter.value === 'all' || filter.value === row.state) totals.set(row.reason, (totals.get(row.reason) || 0) + row.count)
  }
  return optionsFor('全部原因', Object.fromEntries(totals), reason.value)
})
function tierHours(time) {
  const [amount, unit] = time.split(' ')
  return Number(amount) * (unit === '天后' ? 24 : 1) || Number.MAX_SAFE_INTEGER
}
const sections = computed(() => ['failed', 'skipped'].flatMap(state => {
  const rows = new Map()
  const tiers = new Set()
  for (const item of groups.value) {
    if (item.state !== state) continue
    const row = rows.get(item.reason) || { state, reason: item.reason, count: 0, cells: new Map() }
    row.count += item.count
    if (state === 'failed' && item.tier) {
      tiers.add(item.tier)
      row.cells.set(item.tier, item.count)
    }
    rows.set(item.reason, row)
  }
  const ordered = [...tiers].sort((a, b) => tierHours(a) - tierHours(b))
  return rows.size ? [{ state, tiers: ordered, rows: [...rows.values()].sort((a, b) => b.count - a.count) }] : []
}))
const summaryMetrics = computed(() => [
  ['扫描任务', formatCount(task.value.scanned)], ['站点候选', formatCount(task.value.matched)], ['处理记录', formatCount(allCount.value)],
  ['新增额度', formatCount(counts.value.added) + (task.value.addition_limit > 0 ? ' / ' + formatCount(task.value.addition_limit) : '')],
])
const recordIndex = computed(() => items.value.findIndex(item => resultKey(item) === activeRecord.value))
const recordOffset = computed(() => (history.state.page - 1) * history.state.pageSize + recordIndex.value)
const retryLabels = { scheduled: '等待重试', stopped: '已停止重试', configuration: '等待配置更新', disabled: '自动重试已关闭' }
const runStatus = computed(() => {
  const current = task.value
  if (['running', 'queued', 'cancelling', 'failed', 'cancelled', 'interrupted'].includes(current.status)) {
    return current.message || label(current.status)
  }
  if (!current.scan_pending) return current.status === 'partial' ? current.message || label(current.status) : ''
  return current.addition_limit > 0 && Math.max(current.submission_count || 0, counts.value.added || 0) >= current.addition_limit
    ? '本轮新增已达上限，下轮将从断点继续扫描。' : '已保存扫描进度，下轮将从断点继续扫描。'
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
  const selectedTier = tier.value
  const selectedOrder = order.value
  const legacy = !hasBreakdown.value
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
      params: { task_id: run, state, site: selectedSite, keyword: selectedKeyword,
        reason: legacy ? selectedReason : '', reason_label: legacy ? '' : selectedReason, retry_tier: selectedTier,
        order: selectedOrder, offset: (index - 1) * pageSize, limit: pageSize } })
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
  history.reset()
  clearFilters('failed')
}
function selectFilter(value) {
  if (!props.canManage) return
  filter.value = value
  selectReason('')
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
function selectReason(value, interval = '') {
  if (!props.canManage) return
  reason.value = value || ''
  tier.value = interval
  activeRecord.value = ''
  void loadResults(1, true)
}
function clearFilters(state = 'all', value = '', interval = '') {
  if (!props.canManage) return
  filter.value = state
  site.value = ''
  keyword.value = ''
  statisticsOpen.value = false
  expandedReason.value = ''
  selectReason(value, interval)
}
function sortRows() {
  order.value = order.value === 'desc' ? 'asc' : 'desc'
  activeRecord.value = ''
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
  return historyPanel.value?.handleBack?.() === true
}
watch(() => [props.api, props.pluginId, props.canManage], () => {
  clearTimeout(timer)
  history.reset()
  runs.value = []
  selected.value = ''
  filter.value = 'failed'
  tier.value = ''
  order.value = 'desc'
  site.value = ''
  keyword.value = ''
  reason.value = ''
  activeRecord.value = ''
  statisticsOpen.value = false
  expandedReason.value = ''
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
    <template #heading-actions>
      <VBtn v-if="canManage && task.task_id" variant="tonal" color="primary" prepend-icon="mdi-chart-bar"
        @click="expandedReason = ''; statisticsOpen = true">本轮统计</VBtn>
    </template>
    <template #columns>
      <button type="button" class="dm-reseed-sort" :aria-label="order === 'desc' ? '按时间升序' : '按时间降序'" @click="sortRows">
        时间<VIcon :icon="order === 'desc' ? 'mdi-chevron-down' : 'mdi-chevron-up'" size="14" />
      </button>
      <span>源任务</span><span>目标站点</span><span>处理原因</span><span class="dm-history-status-heading">处理结果</span><span></span>
    </template>
    <template v-if="canManage" #tools>
      <div class="dm-reseed-filters">
        <VSelect :model-value="selected" :items="runOptions" aria-label="选择日期" placeholder="选择日期" prepend-inner-icon="mdi-calendar-blank-outline"
          density="compact" variant="outlined" hide-details :disabled="!runs.length" @update:model-value="selectRun" />
        <VSelect :model-value="site" :items="siteOptions" aria-label="目标站点" density="compact" variant="outlined" hide-details @update:model-value="selectSite" />
        <VSelect :model-value="reason" :items="reasonOptions" aria-label="处理原因" density="compact" variant="outlined" hide-details @update:model-value="selectReason($event)" />
        <VTextField :model-value="keyword" aria-label="搜索名称或原因" placeholder="搜索名称或原因" prepend-inner-icon="mdi-magnify" clearable
          density="compact" variant="outlined" hide-details @update:model-value="search" />
      </div>
      <div class="dm-reseed-segments" role="group" aria-label="处理结果">
        <VChip v-for="metric in metrics" :key="metric.key" size="small" :variant="filter === metric.key ? 'tonal' : 'text'"
          :color="filter === metric.key ? 'primary' : 'default'" :aria-pressed="filter === metric.key" role="button"
          :tabindex="canManage ? 0 : -1" :disabled="!canManage" @click="toggleMetricFilter(metric.key)">
          {{ metric.title }} <strong>{{ metric.count }}</strong>
        </VChip>
      </div>
      <div v-if="hasFilters" class="dm-reseed-reset">
        <VChip v-if="tier" size="small" variant="outlined" closable aria-label="取消重试时间筛选" @click:close="selectReason(reason)">{{ tier }}</VChip>
        <VBtn variant="text" size="small" @click="clearFilters(filter)">重置筛选</VBtn>
      </div>
    </template>
    <template v-if="!canManage" #summary>
      <VAlert type="info" variant="tonal" density="compact">需要管理员权限查看辅种记录。</VAlert>
    </template>
    <template v-if="canManage && task.task_id">
      <div v-for="item in items" :key="resultKey(item)" class="dm-reseed-entry">
        <HistoryRow :time="dateText(item.recorded_at || task.created_at)" :name="item.source_name || '旧记录未保存名称'"
          :status="resultLabel(item)" :color="resultColor(item)"
          :detail-open="activeRecord === resultKey(item)" @update:detail-open="value => activeRecord = value ? resultKey(item) : ''">
          <template #context>
            <span class="dm-reseed-site" :title="item.site">{{ item.site || '—' }}</span>
            <span class="dm-reseed-reason" :title="item.summary || resultSubtitle(item)">
              <span>{{ item.reason_label || item.summary || resultSubtitle(item) }}</span>
              <small v-if="item.retry_tier && item.retry_tier !== '未记录'">{{ item.retry_tier }}{{ item.retry_tier.endsWith('后') ? '可重试' : '' }}</small>
            </span>
          </template>
          <VAlert v-if="history.state.error" type="error" variant="tonal" density="compact">{{ history.state.error }}</VAlert>
          <dl class="dm-history-facts">
            <dt>处理结果</dt><dd>{{ item.summary || label(item.state) }}</dd>
            <template v-if="item.retry_state && retryLabels[item.retry_state]"><dt>重试状态</dt><dd>{{ retryLabels[item.retry_state] }}</dd></template>
            <template v-if="Number(item.failure_count) > 0"><dt>连续失败次数</dt><dd>{{ item.failure_count }} 次</dd></template>
            <template v-if="retryTime(item.retry_at)"><dt>最早可重试时间</dt><dd>{{ retryTime(item.retry_at) }}（上海时间）</dd></template>
            <dt>原因分类</dt><dd>{{ causeInfo(item).title }} · {{ causeInfo(item).explanation }}</dd>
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
        <VBtn variant="text" @click="clearFilters()">清除全部筛选</VBtn>
      </div>
    </template>
    <div v-else-if="canManage && history.state.data && !history.state.loading && !history.state.error" class="dm-history-empty">
      <VIcon icon="mdi-sprout-outline" size="40" /><div>暂无辅种记录</div>
    </div>
    <VDialog v-if="canManage" v-model="statisticsOpen" max-width="700" scrollable>
      <VCard class="dm-ui dm-history-detail-card dm-reseed-report">
        <VCardTitle class="dm-history-dialog-title dm-dialog-title">本轮统计
          <span class="dm-reseed-date">{{ dateOnly(task.created_at) }}</span><VSpacer />
          <VBtn icon="mdi-close" variant="text" size="small" title="关闭本轮统计" aria-label="关闭本轮统计" @click="statisticsOpen = false" />
        </VCardTitle>
        <VDivider />
        <VCardText class="dm-history-dialog-body dm-dialog-body">
          <div class="dm-reseed-body">
            <div class="dm-reseed-results">
              <button v-for="key in resultStates" :key="key" type="button" @click="clearFilters(key)">
                <span>{{ label(key) }}</span><strong :class="'dm-reseed-' + key">{{ formatCount(counts[key]) }}</strong>
              </button>
            </div>
            <dl class="dm-reseed-metrics">
              <div v-for="[name, value] in summaryMetrics" :key="name"><dt>{{ name }}</dt><dd>{{ value }}</dd></div>
            </dl>
            <p v-if="runStatus" class="dm-reseed-note"><VIcon :icon="task.scan_pending ? 'mdi-history' : 'mdi-information-outline'" size="16" />{{ runStatus }}</p>
            <section v-for="section in sections" :key="section.state" class="dm-reseed-section"
              :class="{ 'dm-reseed-many': section.tiers.length > 3, 'dm-reseed-timed': section.tiers.length > 0 }" :style="{ '--dm-tier-count': section.tiers.length }">
              <h3>{{ label(section.state) }} <span>{{ formatCount(counts[section.state]) }} 条</span></h3>
              <div v-if="section.tiers.length" class="dm-reseed-grid dm-reseed-axis">
                <span>失败原因</span><span v-for="time in section.tiers" :key="time">{{ time }}</span><span>合计</span>
              </div>
              <template v-for="row in section.rows" :key="row.reason">
                <div class="dm-reseed-grid dm-reseed-line">
                  <button v-if="section.tiers.length" type="button" class="dm-reseed-expand" :aria-expanded="expandedReason === row.reason"
                    @click="expandedReason = expandedReason === row.reason ? '' : row.reason">
                    {{ row.reason }}<VIcon :icon="expandedReason === row.reason ? 'mdi-chevron-up' : 'mdi-chevron-down'" size="16" />
                  </button>
                  <button type="button" class="dm-reseed-why" :class="{ 'dm-reseed-fold': section.tiers.length }"
                    @click="clearFilters(row.state, row.reason)">{{ row.reason }}</button>
                  <template v-for="time in section.tiers" :key="time">
                    <button v-if="row.cells.has(time)" type="button" class="dm-reseed-cell" :aria-label="row.reason + '，' + time + '，' + row.cells.get(time) + ' 条'"
                      @click="clearFilters(row.state, row.reason, time)">{{ formatCount(row.cells.get(time)) }}</button>
                    <span v-else class="dm-reseed-cell">—</span>
                  </template>
                  <button type="button" class="dm-reseed-total" :aria-label="row.reason + '，共 ' + row.count + ' 条'"
                    @click="clearFilters(row.state, row.reason)">{{ formatCount(row.count) }}<VIcon icon="mdi-chevron-right" size="16" /></button>
                </div>
                <div v-if="expandedReason === row.reason && row.cells.size" class="dm-reseed-mobile-tiers">
                  <VBtn v-for="time in section.tiers.filter(key => row.cells.has(key))" :key="time" size="small" variant="outlined"
                    @click="clearFilters(row.state, row.reason, time)">{{ time }} · {{ formatCount(row.cells.get(time)) }} 条</VBtn>
                </div>
              </template>
            </section>
            <details v-if="prefilters.length" class="dm-reseed-pre">
              <summary>前置过滤<VIcon icon="mdi-chevron-down" size="16" /></summary>
              <dl><template v-for="entry in prefilters" :key="entry.title"><dt>{{ entry.title }}</dt><dd>{{ entry.value }}</dd></template></dl>
            </details>
          </div>
        </VCardText>
        <VDivider />
        <VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" color="primary" @click="clearFilters()">查看全部记录</VBtn>
          <VBtn variant="text" @click="statisticsOpen = false">关闭</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </HistoryPanel>
</template>

<style scoped>
.dm-reseed { --dm-history-status-track: 5rem; --dm-history-columns: 72px minmax(0, 1fr) minmax(76px, 13%) minmax(150px, 21%) var(--dm-history-status-track) 4em; min-width: 0; }
.dm-reseed :deep(.dm-history-heading) { margin-bottom: 0; }
.dm-reseed :deep(.dm-history-tools) { gap: 12px 8px; margin-bottom: 12px; }
.dm-reseed :deep(.dm-history-summary) { grid-template-areas: "time name site reason status action"; }
.dm-reseed :deep(.dm-history-time span:first-child:not(:only-child)) { display: none; }
.dm-reseed :deep(.dm-history-headrow) { align-items: center; }
.dm-reseed :deep(.dm-history-headrow > span), .dm-reseed-sort { font-size: 12px; }
.dm-reseed-sort { display: flex; align-items: center; gap: 4px; color: inherit; }
.dm-reseed-site { grid-area: site; }
.dm-reseed-reason { grid-area: reason; min-width: 0; }
.dm-reseed-site, .dm-reseed-reason { font-size: 12px; line-height: 1.45; color: rgba(var(--v-theme-on-surface), .72); }
.dm-reseed-site, .dm-reseed-reason > * { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dm-reseed-reason small { font-size: 11px; color: rgba(var(--v-theme-on-surface), .58); }
.dm-reseed-detail-heading { margin-top: 8px; font-size: 12px; font-weight: 600; }
.dm-history-facts .dm-reseed-message { white-space: pre-wrap; }
.dm-ui .dm-reseed-filters { display: grid; grid-template-columns: 216px minmax(128px, .85fr) minmax(162px, 1fr) minmax(195px, 1.5fr); gap: 10px; flex: 1 1 100%; min-width: 0; width: 100%; }
.dm-ui .dm-reseed-filters > :deep(.v-input), .dm-ui .dm-reseed-filters :deep(.v-input__control),
.dm-ui .dm-reseed-filters :deep(.v-field) { min-width: 0; width: 100%; }
.dm-ui .dm-reseed-filters :deep(.v-field__input) { min-width: 0; min-height: 40px; flex-wrap: nowrap; }
.dm-reseed-filters :deep(.v-select__selection), .dm-reseed-filters :deep(.v-select__selection-text) { min-width: 0; max-width: 100%; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.dm-reseed-segments, .dm-reseed-reset { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; min-width: 0; }
.dm-reseed-reset { margin-left: auto; }
.dm-reseed-segments :deep(.v-chip) { min-height: 32px; padding-inline: 12px; }
.dm-reseed-segments :deep(.v-chip__content) { gap: 8px; font-size: 13px; font-variant-numeric: tabular-nums; }
.dm-reseed-report { --dm-muted: rgba(var(--v-theme-on-surface), .68); --dm-rule: 1px solid rgba(var(--v-theme-on-surface), .09); --dm-hover: rgba(var(--v-theme-on-surface), .045); font-variant-numeric: tabular-nums; }
.dm-reseed-date { color: var(--dm-muted); margin-left: 14px; font-weight: 400; font-size: 13px; }
.dm-reseed-body { padding: 16px 24px 20px; }
.dm-reseed-results, .dm-reseed-metrics { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); text-align: center; margin: 0; }
.dm-reseed-results button, .dm-reseed-metrics > div { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; padding: 6px 0; border-radius: 8px; }
.dm-reseed-results button + button::before, .dm-reseed-metrics > div + div::before { content: ''; border-left: var(--dm-rule); position: absolute; left: 0; top: 22%; bottom: 22%; }
.dm-reseed-results span, .dm-reseed-metrics dt, .dm-reseed-note, .dm-reseed-section h3 span, .dm-reseed-axis, .dm-reseed-pre { color: var(--dm-muted); }
.dm-reseed-results strong { font-size: 28px; line-height: 1.2; font-weight: 600; }
.dm-reseed-added { color: rgb(var(--v-theme-success)); }
.dm-reseed-failed { color: rgb(var(--v-theme-error)); }
.dm-reseed-pending { color: rgb(var(--v-theme-warning)); }
.dm-reseed-metrics { margin-top: 12px; padding-block: 4px; border: var(--dm-rule); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); }
.dm-reseed-metrics dt { font-size: 12px; }
.dm-reseed-metrics dd { font-size: 16px; font-weight: 600; margin: 0; line-height: 1.4; }
.dm-reseed-note { margin: 12px 0 0; display: flex; align-items: center; gap: 7px; }
.dm-reseed-section { margin-top: 18px; }
.dm-reseed-section h3 { font-size: 14px; font-weight: 600; margin: 0 0 5px; }
.dm-reseed-section h3 span { margin-left: 6px; font-size: 13px; font-weight: 400; }
.dm-reseed-grid { display: grid; grid-template-columns: minmax(0,1fr) 92px; align-items: stretch; text-align: right; }
.dm-reseed-section.dm-reseed-timed .dm-reseed-grid { grid-template-columns: minmax(0, 1fr) repeat(var(--dm-tier-count), minmax(90px, 16%)) 92px; }
.dm-reseed-axis { font-size: 12px; padding: 4px 0; }
.dm-reseed-axis > :first-child { text-align: left; }
.dm-reseed-axis > :last-child { padding-right: 28px; }
.dm-reseed-line { border-bottom: var(--dm-rule); min-height: 36px; }
.dm-reseed-line > button { padding-block: 5px; border-radius: 5px; overflow-wrap: anywhere; }
.dm-reseed-line .dm-reseed-why, .dm-reseed-line .dm-reseed-expand { text-align: left; }
.dm-reseed-cell { display: flex; align-items: center; justify-content: end; }
span.dm-reseed-cell { color: var(--dm-muted); }
.dm-reseed-total, .dm-reseed-pre summary { display: flex; gap: 12px; align-items: center; }
.dm-reseed-total { justify-content: flex-end; font-weight: 600; }
.dm-reseed-total :deep(.v-icon) { color: var(--dm-muted); }
.dm-reseed-body button:hover, .dm-reseed-pre summary:hover { background: var(--dm-hover); }
.dm-reseed-body button:focus-visible, .dm-reseed-pre summary:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: -2px; }
.dm-reseed-pre { margin-top: 12px; }
.dm-reseed-pre summary { justify-content: space-between; min-height: 36px; list-style: none; cursor: pointer; }
.dm-reseed-pre summary::-webkit-details-marker { display: none; }
.dm-reseed-pre[open] summary :deep(.v-icon) { transform: rotate(180deg); }
.dm-reseed-pre dl { display: grid; grid-template-columns: 1fr auto; gap: 8px; margin-top: 6px; }
.dm-reseed-pre dd { margin: 0; text-align: right; }
.dm-reseed-expand, .dm-reseed-mobile-tiers { display: none; }
.dm-reseed-many .dm-reseed-axis, .dm-reseed-many .dm-reseed-cell, .dm-reseed-many .dm-reseed-fold { display: none; }
.dm-reseed-section.dm-reseed-many .dm-reseed-line.dm-reseed-grid { grid-template-columns: minmax(0, 1fr) 72px; }
.dm-reseed-many .dm-reseed-expand, .dm-reseed-many .dm-reseed-mobile-tiers { display: flex; align-items: center; gap: 6px; }
.dm-reseed-mobile-tiers { flex-wrap: wrap; margin-top: 6px; }
@container dm-history (max-width: 760px) {
  .dm-ui .dm-reseed-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .dm-reseed-filters :deep(.v-field__input) { font-size: 13px; }
  .dm-reseed-segments { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); width: 100%; }
  .dm-reseed-segments :deep(.v-chip) { justify-content: center; padding-inline: 0; height: 48px; border-radius: 9px; }
  .dm-reseed-segments :deep(.v-chip__content) { flex-direction: column; gap: 1px; font-size: 12px; }
  .dm-reseed :deep(.dm-history-headrow) { display: none; }
  .dm-reseed :deep(.dm-history-row) { height: auto; min-height: 82px; }
  .dm-reseed :deep(.dm-history-summary) { grid-template-columns: minmax(0,1fr) auto auto auto; grid-template-areas: "name name name name" "reason reason reason reason" "site time status action"; padding: 10px 2px; gap: 5px 10px; }
  .dm-reseed-reason { display: flex; align-items: center; gap: 8px; }
  .dm-reseed-reason small { flex: none; }
}
@container dm-history (max-width: 560px) {
  .dm-reseed-body { padding: 12px 14px 14px; }
  .dm-reseed-results strong { font-size: 22px; }
  .dm-reseed-results span, .dm-reseed-note { font-size: 12px; }
  .dm-reseed-metrics dt { font-size: 11px; }
  .dm-reseed-metrics dd { font-size: 14px; }
  .dm-reseed-section .dm-reseed-axis, .dm-reseed-section .dm-reseed-cell, .dm-reseed-section .dm-reseed-fold { display: none; }
  .dm-reseed-section .dm-reseed-line.dm-reseed-grid { grid-template-columns: minmax(0, 1fr) 72px; min-height: 42px; }
  .dm-reseed-expand, .dm-reseed-mobile-tiers { display: flex; gap: 6px; align-items: center; }
}
@container dm-history (max-width: 390px) {
  .dm-reseed-filters :deep(.v-field__prepend-inner) { display: none; }
  .dm-reseed-segments :deep(.v-chip__content) { font-size: 11px; }
}
</style>
