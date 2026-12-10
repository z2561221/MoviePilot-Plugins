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
const dateText = formatHistoryTime
const labels = { added: '已添加', checking: '校验中', verified: '校验完成', seeding: '已开始做种',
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
      params: { task_id: run, state, offset: (index - 1) * pageSize, limit: pageSize } })
    if (result.task_id !== run) throw new Error('返回的辅种轮次已变化，请重试')
    return result
  }, { page, scroll })
}

async function refresh() {
  await loadResults(undefined, false, true)
}

function selectRun(value) {
  selected.value = value
  history.reset()
  void loadResults(1, true)
}
function selectFilter(value) {
  if (!props.canManage) return
  filter.value = value
  history.reset()
  void loadResults(1, true)
}
function toggleMetricFilter(value) {
  selectFilter(filter.value === value ? 'important' : value)
}
watch(() => [props.api, props.pluginId, props.canManage], () => {
  clearTimeout(timer)
  history.reset()
  runs.value = []; selected.value = ''; filter.value = 'important'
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
  <HistoryPanel ref="historyPanel" class="dm-reseed" :pagination="history.state" :can-view="canManage" label="辅种记录" title="辅种记录" :subtitle="`共 ${runs.length} 轮`"
    @page="loadResults($event, true)" @retry="history.retry" @page-size="history.changePageSize">
    <template #tools>
      <div v-if="canManage" class="dm-reseed-filters">
      <VSelect :model-value="selected" :items="runOptions" label="执行轮次" density="compact" variant="outlined"
        hide-details :disabled="!runs.length" @update:model-value="selectRun" />
      <VSelect :model-value="filter" :items="filters" label="处理结果" density="compact" variant="outlined"
        hide-details @update:model-value="selectFilter" />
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
        <div v-if="task.message || task.phase || task.resumed" class="dm-history-entry-meta">{{ [task.message || task.phase, task.resumed ? '从上次断点继续' : ''].filter(Boolean).join(' · ') }}</div>
      </template>
    </template>
    <template v-if="task.task_id">
      <div v-for="item in items" :key="`${props.pluginId}:${selected}:${item.recorded_at}:${item.provider}:${item.source_downloader}:${item.source_hash}:${item.site}:${item.downloader}:${item.target_hash}`" class="dm-reseed-entry">
        <HistoryRow :time="dateText(item.recorded_at || task.created_at)" :name="item.source_name || '旧记录未保存名称'"
          :subtitle="[item.site || '本轮任务', item.message].filter(Boolean).join(' · ')" :status="label(item.state)" :color="color(item.state)">
          <dl class="dm-history-facts">
            <dt>来源</dt><dd>{{ item.provider === 'pieces' ? 'Pieces 补缺' : 'IYUU' }} · {{ item.source_downloader || '未记录源下载器' }}</dd>
            <dt>目标</dt><dd>{{ item.site || '未记录站点' }} · {{ item.downloader || '未记录目标下载器' }}</dd>
            <dt>处理阶段</dt><dd>{{ stages[item.stage] || item.stage || '旧记录未保存阶段' }}</dd>
            <dt>处理结果</dt><dd>{{ item.message || '—' }}</dd>
            <dt>源种 hash</dt><dd>{{ item.source_hash || '未记录' }}</dd>
            <dt>目标 hash</dt><dd>{{ item.target_hash || '未记录' }}</dd>
          </dl>
        </HistoryRow>
      </div>
      <div v-if="!history.state.loading && !history.state.error && !items.length" class="dm-history-empty">
        <VIcon icon="mdi-sprout-outline" size="40" />
        <div>{{ filter === 'important' && counts.skipped ? '本轮均为跳过记录，可切换结果筛选查看。' : '当前筛选没有辅种记录' }}</div>
      </div>
    </template>
    <div v-else-if="canManage && history.state.data && !history.state.loading && !history.state.error" class="dm-history-empty">
      <VIcon icon="mdi-sprout-outline" size="40" /><div>暂无辅种记录</div>
    </div>
  </HistoryPanel>
</template>

<style scoped>
.dm-reseed { background: transparent; min-width: 0; }
.dm-reseed-filters { display: flex; flex-wrap: wrap; gap: 8px; flex: 1 1 420px; margin: 0; padding: 0; justify-content: flex-start; }
.dm-reseed-filters > :first-child { flex: 2 1 240px; }
.dm-reseed-filters > :last-child { flex: 1 1 160px; }
.dm-reseed-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px; }
</style>
