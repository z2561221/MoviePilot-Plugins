<script setup>
import './history-layout.css'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getPluginApi, isApiRequestCancellation } from './api'
import HistoryRow from './HistoryRow.vue'

const props = defineProps({
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
})
const runs = ref([])
const selected = ref('')
const task = ref({})
const items = ref([])
const counts = ref({})
const total = ref(0)
const page = ref(1)
const filter = ref('important')
const error = ref('')
const loading = ref(false)
const loaded = ref(false)
const retention = ref({ retention_days: 30, max_runs: 100 })
const pageSize = 15
const pages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const dateText = value => value ? new Date(value * 1000).toLocaleString() : '—'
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
let revision = 0
let controller
let timer
let disposed = false

function invalidate() {
  revision++
  controller?.abort()
  clearTimeout(timer)
}

async function refresh() {
  invalidate()
  if (!props.canManage || !props.api || disposed) return
  const ticket = revision
  const id = props.pluginId
  const api = props.api
  const owns = () => !disposed && ticket === revision && id === props.pluginId && api === props.api
  controller = new AbortController()
  const options = { signal: controller.signal, feedback: 'silent' }
  loading.value = true
  error.value = ''
  try {
    const history = await getPluginApi(api, id, 'reseed/history', { ...options, params: { offset: 0, limit: 100 } })
    if (!owns()) return
    runs.value = history.items || []
    retention.value = history
    if (!runs.value.some(run => run.task_id === selected.value)) {
      selected.value = runs.value[0]?.task_id || ''
      page.value = 1
    }
    if (!selected.value) {
      task.value = {}; items.value = []; counts.value = {}; total.value = 0
    } else {
      const result = await getPluginApi(api, id, 'reseed/results', { ...options,
        params: { task_id: selected.value, state: filter.value, offset: (page.value - 1) * pageSize, limit: pageSize } })
      if (!owns() || result.task_id !== selected.value) return
      task.value = result.task
      items.value = result.items || []
      counts.value = result.counts || {}
      total.value = result.total || 0
      if (page.value > pages.value) { page.value = pages.value; return refresh() }
    }
    loaded.value = true
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) error.value = cause?.message || '读取铺种记录失败，请刷新重试'
  } finally {
    if (owns()) {
      loading.value = false
      if (['queued', 'running', 'cancelling'].includes(runs.value[0]?.status)) timer = setTimeout(refresh, 5000)
    }
  }
}

function selectRun(value) {
  selected.value = value
  page.value = 1
  items.value = []; task.value = {}; counts.value = {}; total.value = 0
  void refresh()
}
function selectFilter(value) {
  filter.value = value
  page.value = 1
  items.value = []
  void refresh()
}
watch(() => [props.api, props.pluginId, props.canManage], () => {
  invalidate()
  runs.value = []; selected.value = ''; task.value = {}; items.value = []; counts.value = {}; total.value = 0
  page.value = 1; filter.value = 'important'; error.value = ''; loaded.value = false; loading.value = false
  void refresh()
}, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => { disposed = true; invalidate() })
defineExpose({ refresh })
</script>

<template>
  <div class="dm-reseed dm-history-surface">
    <div class="dm-history-toolbar">
      <h3 class="dm-history-title">铺种记录<span class="dm-history-count">共 {{ runs.length }} 轮</span></h3>
      <span class="dm-history-count">保留最近 {{ retention.retention_days }} 天，最多 {{ retention.max_runs }} 轮</span>
    </div>
    <div v-if="canManage" class="dm-history-tools dm-reseed-filters">
      <VSelect :model-value="selected" :items="runOptions" label="执行轮次" density="compact" variant="outlined"
        hide-details :disabled="!runs.length" @update:model-value="selectRun" />
      <VSelect :model-value="filter" :items="filters" label="处理结果" density="compact" variant="outlined"
        hide-details @update:model-value="selectFilter" />
    </div>
    <VAlert v-if="!canManage" type="info" variant="tonal" density="compact">需要管理员权限查看铺种记录。</VAlert>
    <VAlert v-if="error" type="error" variant="tonal" density="compact" class="mb-3">{{ error }}</VAlert>
    <VProgressLinear v-if="loading" indeterminate color="primary" class="mb-3" aria-label="读取铺种记录" />
    <template v-if="task.task_id">
      <div class="dm-reseed-summary">
        <VChip size="small" variant="tonal" :color="color(task.status)">执行 · {{ label(task.status) }}</VChip>
        <span>扫描 {{ task.scanned || 0 }} · 命中 {{ task.matched || 0 }}</span>
        <VChip v-for="metric in metrics" :key="metric.key" size="small" variant="tonal" :color="metric.color">
          {{ metric.title }} {{ counts[metric.key] || 0 }}
        </VChip>
      </div>
      <div class="dm-history-entry-meta mb-3">{{ task.message || task.phase }}<span v-if="task.resumed"> · 从上次断点继续</span> · 结果包含后续确认回执</div>
      <div v-for="(item, index) in items" :key="`${props.pluginId}:${selected}:${page}:${index}`" class="dm-reseed-entry">
        <HistoryRow :time="dateText(item.recorded_at || task.created_at)" :name="item.source_name || '旧记录未保存名称'"
          :subtitle="`${item.site || '本轮任务'} · ${item.message}`" :status="label(item.state)" :color="color(item.state)">
          <div>来源 · {{ item.provider === 'pieces' ? 'Pieces 补缺' : 'IYUU' }} · {{ item.source_downloader || '未记录源下载器' }}</div>
          <div>目标 · {{ item.site || '未记录站点' }} · {{ item.downloader || '未记录目标下载器' }}</div>
          <div>处理阶段 · {{ stages[item.stage] || item.stage || '旧记录未保存阶段' }}</div>
          <div>处理结果 · {{ item.message }}</div>
          <div>源种 hash · {{ item.source_hash || '未记录' }}</div>
          <div>目标 hash · {{ item.target_hash || '未记录' }}</div>
        </HistoryRow>
      </div>
      <div v-if="!loading && !error && !items.length" class="dm-history-empty">
        <VIcon icon="mdi-sprout-outline" size="40" />
        <div>{{ filter === 'important' && counts.skipped ? '本轮均为跳过记录，可切换结果筛选查看。' : '当前筛选没有铺种记录' }}</div>
      </div>
      <div v-if="total > pageSize" class="dm-history-pagination">
        <VPagination v-model="page" :length="pages" :total-visible="5" density="compact" @update:model-value="refresh" />
        <span class="dm-history-count">共 {{ total }} 条</span>
      </div>
    </template>
    <div v-else-if="canManage && loaded && !loading && !error" class="dm-history-empty">
      <VIcon icon="mdi-sprout-outline" size="40" /><div>暂无铺种记录，任务运行后会显示在这里。</div>
    </div>
  </div>
</template>

<style scoped>
.dm-reseed { background: transparent; min-width: 0; }
.dm-reseed-filters { margin-bottom: 16px; }
.dm-reseed-filters > :first-child { flex: 2 1 260px; }
.dm-reseed-filters > :last-child { flex: 1 1 170px; }
.dm-reseed-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px; }
</style>
