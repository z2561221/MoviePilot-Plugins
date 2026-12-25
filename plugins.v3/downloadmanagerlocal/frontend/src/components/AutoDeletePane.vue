<script setup>
import './form-layout.css'
import './history-layout.css'
import './ui-standard-2.css'
import { ref, computed, watch, onBeforeUnmount, useId } from 'vue'
import { getPluginApi, postPluginJsonApi, isApiRequestCancellation } from './api'
import HistoryRow from './HistoryRow.vue'
import HistoryPanel from './HistoryPanel.vue'
import { useHistoryPagination } from './historyPagination'
import AutoDeleteCron from './AutoDeleteCron.vue'
import MultiSelectSelection from './MultiSelectSelection.vue'
import { formatHistoryTime } from './historyTime'

const props = defineProps({
  api: { type: [Object, Function], default: null }, pluginId: { type: String, required: true }, canManage: Boolean,
  mode: { type: String, default: 'history' }, section: { type: String, default: 'basic' },
  active: { type: Boolean, default: true },
  downloaderRequest: { type: Object, default: null },
  showRefresh: { type: Boolean, default: true },
})
const emit = defineEmits(['saved'])
const controlId = useId()
const settings = ref(null)
const revision = ref(0)
const saved = ref('')
const downloaders = ref([])
const downloadersReady = ref(false)
const status = ref({})
const history = useHistoryPagination()
const historyPanel = ref(null)
const records = computed(() => history.state.data?.items || [])
const filterState = ref('')
const filterRule = ref('')
const filterDownloader = ref('')
const previewResult = ref(null)
const busy = ref('')
const refreshing = ref(false)
const message = ref('')
const error = ref('')
const confirmRule = ref(null)
const confirmJobs = ref([])
const confirmPage = ref(1)
const confirmTotal = ref(0)
const confirmEvidence = ref({})
const selectedJobs = ref([])
const acceptHistory = ref(false)
const deletingRule = ref(null)
let context = 0
let loadRevision = 0
let disposed = false
let timer = null
let polling = false
const dirty = computed(() => settings.value && JSON.stringify(settings.value) !== saved.value)
const scanning = computed(() => ['running', 'accepted'].includes(status.value.state) || Boolean(status.value.once_pending))
const runDisabledReason = computed(() => !props.canManage ? '当前登录身份没有管理权限'
  : busy.value || scanning.value ? '任务正在运行，请等待当前轮次结束'
  : dirty.value ? '自动删除设置有未保存修改，请先保存配置'
  : !status.value.active ? '自动删除尚未启用或配置未就绪' : '')
function removeRule() {
  if (!props.canManage || busy.value || !deletingRule.value) return
  settings.value.rules = settings.value.rules.filter(rule => rule.id !== deletingRule.value.id)
  deletingRule.value = null
}
const needsSourcePaths = computed(() => settings.value?.rules.some(rule => rule.enabled && rule.action === 'data'))
const missingSourcePaths = computed(() => needsSourcePaths.value && !settings.value.source_paths.length)
const sourcePathMessage = '请填写「允许删除的下载目录」。选择删除下载数据时，至少需要一个 MP 容器内的下载目录。'
const ruleIdMessage = '无法生成规则编号，未添加规则'
const regexFields = [
  ['name_include', '种子名称包含正则'], ['name_exclude', '种子名称排除正则'],
  ['path_include', '保存路径包含正则'], ['path_exclude', '保存路径排除正则'],
  ['tracker_include', 'Tracker 包含正则'], ['tracker_exclude', 'Tracker 排除正则'],
  ['tag_include', '标签包含正则'], ['tag_exclude', '标签排除正则'],
  ['tracker_error', 'Tracker 状态/报错正则'], ['category', '分类正则'],
]
const numberFields = [['ratio_min', '最小分享率', ''], ['ratio_max', '最大分享率', ''],
  ['size_gib_min', '最小体积', 'GiB'], ['size_gib_max', '最大体积', 'GiB'],
  ['seed_hours_min', '最少做种', '小时'], ['added_hours_min', '最少添加', '小时'], ['upload_kib_max', '最大上传', 'KiB/s']]
const stateItems = [{ title: '全部结果', value: '' }, { title: '已暂停', value: 'paused' }, { title: '等待正式处理', value: 'approved' },
  { title: '待复核', value: 'review' }, { title: '已移除种子', value: 'removed' }, { title: '已删除种子及数据', value: 'deleted' }, { title: '已解除保护', value: 'released' }]
const protectedStates = new Set(['paused', 'review', 'approved'])
const getApi = path => getPluginApi(props.api, props.pluginId, path, { feedback: 'silent' })
const postApi = (path, body = {}) => postPluginJsonApi(props.api, props.pluginId, path, body, { feedback: 'silent' })
function copy(value) { return JSON.parse(JSON.stringify(value)) }
const timeText = formatHistoryTime
function stateText(value) { return stateItems.find(item => item.value === value)?.title || ({ prepared: '准备中', removing: '移除中', deleting: '删除文件中', absent: '原任务已不存在' })[value] || value }
function recordColor(value) { return value === 'review' ? 'warning' : ['removed', 'deleted', 'released', 'absent'].includes(value) ? 'success' : 'info' }
function owns(revisionAtStart) { return !disposed && revisionAtStart === context }
function formatError(reason) {
  const payload = reason?.payload ?? reason?.response?.data
  const issues = Array.isArray(payload?.data) ? payload.data : payload?.detail
  if (Array.isArray(issues)) {
    const messages = issues.map(issue => {
      const message = issue?.message || issue?.msg
      if (!message) return ''
      const path = (issue.location || issue.loc || []).filter(part => !['body', 'settings'].includes(part)).join('.')
      const detail = message.replace(/^Value error,\s*/i, '')
      return path ? `${path}：${detail}` : detail
    }).filter(Boolean)
    if (messages.length) return messages.join('；')
  }
  return (typeof issues === 'string' && issues) || payload?.message || reason?.message || '请求失败'
}

async function load({ all = false } = {}) {
  const current = context
  const request = ++loadRevision
  refreshing.value = true
  const tasks = [getApi('auto_delete/status').then(value => {
    if (owns(current) && request === loadRevision) status.value = value
  })]
  if (props.mode === 'history') tasks.push(loadHistory())
  if (all) {
    tasks.push(getApi('auto_delete/config').then(value => {
      if (!owns(current) || dirty.value || request !== loadRevision && settings.value) return
      settings.value = copy(value.settings)
      saved.value = JSON.stringify(settings.value)
      revision.value = value.revision
    }))
    tasks.push((props.downloaderRequest || getApi('downloaders')).then(value => {
      if (owns(current)) {
        downloaders.value = (value || []).filter(item => ['qbittorrent', 'transmission'].includes(item.type))
        downloadersReady.value = true
      }
    }))
  }
  const results = await Promise.allSettled(tasks)
  if (!owns(current) || request !== loadRevision) return
  refreshing.value = false
  const failed = results.find(item => item.status === 'rejected' && !isApiRequestCancellation(item.reason))
  if (failed) error.value = formatError(failed.reason)
}

function loadHistory(page, scroll = false) {
  const { api, pluginId } = props
  const filters = { state: filterState.value, rule_id: filterRule.value, downloader: filterDownloader.value }
  return history.load((index, signal, pageSize) => {
    const query = new URLSearchParams({ ...filters, page: String(index), page_size: String(pageSize) })
    return getPluginApi(api, pluginId, `auto_delete/history?${query}`, { signal, feedback: 'silent' })
  }, { page, scroll })
}

async function action(name, callback) {
  if (busy.value || !props.canManage) return false
  const current = context
  busy.value = name
  error.value = ''
  message.value = ''
  try {
    await callback(current)
    if (owns(current)) await load()
    return owns(current)
  } catch (reason) {
    if (owns(current) && !isApiRequestCancellation(reason)) {
      error.value = formatError(reason)
      if (reason?.payload?.data?.items?.length) await load()
    }
    return false
  } finally { if (owns(current)) busy.value = '' }
}

function createRuleId() {
  const usedIds = new Set(settings.value.rules.map(rule => rule.id))
  const bytes = new Uint8Array(16)
  for (let attempt = 0; attempt < 5; attempt++) {
    try { globalThis.crypto.getRandomValues(bytes) } catch { return null }
    bytes[6] = (bytes[6] & 0x0f) | 0x40
    bytes[8] = (bytes[8] & 0x3f) | 0x80
    const id = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
    if (!usedIds.has(id)) return id
  }
  return null
}
function appendRule(makeRule) {
  const id = createRuleId()
  if (!id) { error.value = ruleIdMessage; return }
  settings.value.rules.push(makeRule(id))
  if (error.value === ruleIdMessage) error.value = ''
}
function newRule(id) {
  return { id, name: '新规则', revision: 1, enabled: false, mode: 'debug', action: 'torrent',
    downloaders: [], ignore_case: true, consecutive: 2, conditions: Object.fromEntries([...regexFields.map(([key]) => [key, '']), ...numberFields.map(([key]) => [key, null])]) }
}
function addRule() { appendRule(newRule) }
function duplicate(rule) {
  appendRule(id => ({ ...copy(rule), id, name: `${rule.name} 副本`, revision: 1, mode: 'debug', enabled: false }))
}
function numberValue(rule, key, value) {
  rule.conditions[key] = value === '' || value === null ? null : Number(value)
}
function setPaths(key, value) { settings.value[key] = String(value || '').split('\n').map(item => item.trim()).filter(Boolean) }
function checkedDraft() {
  if (missingSourcePaths.value) throw new Error(sourcePathMessage)
  for (const rule of settings.value.rules) {
    for (const [key, label] of numberFields) {
      const value = rule.conditions[key]
      if (value !== null && value !== undefined && (!Number.isFinite(value) || value < 0)) throw new Error(`${rule.name}：${label} 必须是非负数或留空`)
    }
  }
  return copy(settings.value)
}
function publishSettings(response) {
  settings.value = copy(response.settings)
  revision.value = response.revision
  saved.value = JSON.stringify(settings.value)
  emit('saved', { ...Object.fromEntries(Object.entries(settings.value).map(([key, value]) => ['auto_delete_' + key, copy(value)])), auto_delete_config_revision: response.revision })
}
async function save() {
  const expected = revision.value
  return action('save', async current => {
    const draft = checkedDraft()
    const response = await postApi('auto_delete/config', { expected_revision: expected, settings: draft })
    if (!owns(current)) return
    if (JSON.stringify(settings.value) === JSON.stringify(draft)) publishSettings(response)
    else {
      revision.value = response.revision
      saved.value = JSON.stringify(response.settings)
      emit('saved', { ...Object.fromEntries(Object.entries(response.settings).map(([key, value]) => ['auto_delete_' + key, copy(value)])), auto_delete_config_revision: response.revision })
    }
    previewResult.value = null
    message.value = '设置已保存。修改关键条件后，相关规则自动回到暂停调试。'
  })
}
async function preview(rule = null) {
  await action('preview', async current => {
    const draft = checkedDraft()
    const previewDraft = rule ? { ...draft, rules: draft.rules.filter(item => item.id === rule.id) } : draft
    const response = await postApi('auto_delete/preview', { settings: previewDraft })
    if (owns(current) && JSON.stringify(settings.value) === JSON.stringify(draft)) previewResult.value = response
  })
}
async function run() {
  if (!status.value.active || dirty.value || scanning.value) return
  await action('run', async current => { const response = await postApi('auto_delete/run'); if (owns(current)) message.value = response.message || '扫描已受理，请查看自动删除记录。' })
}
async function stop() {
  await action('stop', async current => {
    const response = await postApi('auto_delete/stop')
    if (!owns(current)) return
    revision.value = response.revision
    if (!dirty.value) {
      settings.value = copy(response.settings)
      saved.value = JSON.stringify(settings.value)
      emit('saved', { ...Object.fromEntries(Object.entries(settings.value).map(([key, value]) => ['auto_delete_' + key, copy(value)])), auto_delete_config_revision: response.revision })
    }
    message.value = '自动删除已停止，原有暂停保护继续保留。'
  })
}
async function beginConfirm(rule) {
  if (dirty.value) { error.value = '请先保存规则，再确认当前生效配置。'; return }
  await action('confirm-load', async current => {
    const response = await getApi(`auto_delete/history?page=1&page_size=100&state=paused,review&rule_id=${encodeURIComponent(rule.id)}`)
    if (!owns(current)) return
    confirmRule.value = rule
    confirmPage.value = 1
    confirmTotal.value = response.total || 0
    confirmJobs.value = (response.items || []).filter(item => ['paused', 'approved'].includes(item.stage) && !item.interfered && !item.files?.some(file => file.deleted))
    confirmEvidence.value = Object.fromEntries(confirmJobs.value.map(item => [item.id, item.evidence_fingerprint]))
    selectedJobs.value = []
    acceptHistory.value = false
  })
}
async function loadConfirmPage(value) {
  confirmPage.value = value
  const ruleId = confirmRule.value?.id
  if (!ruleId) return
  await action('confirm-load', async current => {
    const response = await getApi(`auto_delete/history?page=${value}&page_size=100&state=paused,review&rule_id=${encodeURIComponent(ruleId)}`)
    if (!owns(current) || confirmRule.value?.id !== ruleId || confirmPage.value !== value) return
    confirmTotal.value = response.total || 0
    confirmJobs.value = (response.items || []).filter(item => ['paused', 'approved'].includes(item.stage) && !item.interfered && !item.files?.some(file => file.deleted))
    confirmEvidence.value = { ...confirmEvidence.value, ...Object.fromEntries(confirmJobs.value.map(item => [item.id, item.evidence_fingerprint])) }
  })
}
async function activate() {
  const body = { expected_revision: revision.value, rule_id: confirmRule.value.id, job_ids: [...selectedJobs.value],
    evidence_versions: Object.fromEntries(selectedJobs.value.map(id => [id, confirmEvidence.value[id]])),
    accept_history: acceptHistory.value }
  await action('activate', async current => {
    const response = await postApi('auto_delete/activate', body)
    if (owns(current)) { publishSettings(response); confirmRule.value = null; message.value = '规则正式启用。所选暂停任务等下一轮或手动运行处理。' }
  })
}
async function release(record, restore) {
  await action('release', async current => {
    await postApi('auto_delete/release', { job_ids: [record.id], restore })
    if (owns(current)) message.value = restore ? '已按原运行状态处理恢复；原本暂停的任务保持暂停。' : '已解除本任务保护，任务继续保持原状态。'
  })
}
watch(() => [props.pluginId, props.api, props.mode], async () => {
  context++
  status.value = {}
  downloaders.value = []
  downloadersReady.value = false
  settings.value = null
  previewResult.value = null
  error.value = ''
  busy.value = ''
  confirmRule.value = null
  deletingRule.value = null
  history.reset()
  filterState.value = ''
  filterRule.value = ''
  filterDownloader.value = ''
  await load({ all: true })
}, { immediate: true, flush: 'sync' })
watch(() => [filterState.value, filterRule.value, filterDownloader.value], () => {
  if (props.mode !== 'history') return
  history.reset()
  void loadHistory(1, true)
})
watch(() => props.active, active => { if (!active && !busy.value) { confirmRule.value = null; deletingRule.value = null } })
watch(settings, () => {
  previewResult.value = null
  if (error.value === sourcePathMessage && !missingSourcePaths.value) error.value = ''
}, { deep: true })
timer = setInterval(async () => {
  if (disposed || !props.active || busy.value || polling || history.state.loading || document.visibilityState !== 'visible') return
  polling = true
  try { await load() } finally { polling = false }
}, 30000)
onBeforeUnmount(() => { disposed = true; context++; clearInterval(timer) })
function handleBack() {
  if (historyPanel.value?.handleBack?.() === true) return true
  if (!busy.value && deletingRule.value) { deletingRule.value = null; return true }
  if (!busy.value && confirmRule.value) { confirmRule.value = null; return true }
  return false
}
defineExpose({ refresh: () => load(), refreshing: computed(() => refreshing.value || history.state.loading), save, dirty, busy, error, missingSourcePaths, handleBack })
</script>

<template>
  <component :is="mode === 'history' ? HistoryPanel : 'section'" ref="historyPanel" class="dm-auto-delete"
    v-bind="mode === 'history' ? { pagination: history.state, canView: canManage, label: '自动删除记录', title: '自动删除', subtitle: `共 ${history.state.total} 条记录` } : {}"
    @page="loadHistory($event, true)" @retry="history.retry" @page-size="history.changePageSize">
    <template v-if="mode === 'history'" #tools>
      <VBtn v-if="showRefresh" size="small" variant="text" prepend-icon="mdi-refresh" :loading="refreshing" @click="load()">刷新</VBtn>
      <div class="dm-action-pair" role="group" aria-label="自动删除运行操作">
        <VBtn :disabled="!canManage || !status.active || scanning || Boolean(busy) || dirty" :loading="busy === 'run'" size="small" color="primary" variant="tonal" prepend-icon="mdi-play-outline" title="按已保存配置扫描一轮，不改变定时安排" @click="run">运行一次</VBtn>
        <VBtn :disabled="!canManage || !status.enabled || Boolean(busy)" :loading="busy === 'stop'" size="small" color="warning" variant="tonal" prepend-icon="mdi-stop" title="停用自动删除并停止后续处置，保留现有暂停保护" @click="stop">停止运行</VBtn>
      </div>
    </template>
    <template v-if="mode === 'history'" #summary>
      <div class="text-caption text-medium-emphasis mb-3">{{ status.debug_rules || 0 }} 条调试 / {{ status.delete_rules || 0 }} 条正式规则 · 最近扫描 {{ timeText(status.last_scan) }} · 下次运行 {{ timeText(status.next_run) }} · 保护 {{ status.protected || 0 }} · 待复核 {{ status.pending || 0 }}</div>
      <VAlert v-if="['running','accepted'].includes(status.state) || status.once_pending" type="info" density="compact" variant="tonal" class="mb-3">扫描{{ status.once_pending ? '等待执行' : '正在进行' }} · {{ status.stage }} · 任务 {{ status.run_id }}</VAlert>
      <VAlert v-for="item in status.errors || []" :key="item" type="warning" density="compact" variant="tonal" class="mb-2">{{ item }}</VAlert>
      <div v-if="Object.keys(status.capabilities || {}).length" class="text-caption text-medium-emphasis mb-3">
        <div v-for="(capability, name) in status.capabilities" :key="name">{{ name }} · 做种时间 {{ capability.seed_seconds === null ? '尚未确认' : capability.seed_seconds ? '可用' : '部分缺失' }} · 分类 {{ capability.category === null ? '尚未确认' : capability.category ? '可用' : '不可用或部分缺失' }} · Tracker {{ capability.trackers === null ? '尚未查询' : capability.trackers ? '可用' : '不可用或部分缺失' }}</div>
      </div>
      <VAlert v-if="error || status.error" type="error" variant="tonal" density="compact" class="mb-3">{{ error || status.error }}</VAlert>
      <VAlert v-if="message" type="info" variant="tonal" density="compact" class="mb-3">{{ message }}</VAlert>
      <VProgressLinear v-if="!settings && !error" color="primary" indeterminate height="2" class="mb-3" />
      <div class="dm-history-tools dm-auto-history-filters">
        <VSelect v-model="filterState" :items="stateItems" density="compact" variant="outlined" hide-details label="结果" class="dm-auto-filter" />
        <VSelect v-model="filterRule" :items="[{title:'全部规则',value:''}, ...(settings?.rules || []).map(rule => ({title:rule.name,value:rule.id}))]" density="compact" variant="outlined" hide-details label="规则" class="dm-auto-filter" />
        <VSelect v-model="filterDownloader" :items="[{title:'全部下载器',value:''}, ...downloaders]" density="compact" variant="outlined" hide-details label="下载器" class="dm-auto-filter" />
      </div>
    </template>
    <template v-if="mode !== 'history'">
    <div v-if="section === 'basic'" class="dm-form-section-heading">
      <div class="dm-section-heading">
        <h3 class="dm-section-title">基础设置</h3>
        <VMenu v-if="settings?.schedule_type === 'cron'" :close-on-content-click="false">
          <template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="Cron 五段说明" aria-label="Cron 五段说明">?</VBtn></template>
          <VCard class="dm-help-content pa-3" max-width="360">五段依次为分、时、日、月、周。按上海时间执行，周一为 0；例如 0 3 * * * 表示每天 03:00。</VCard>
        </VMenu>
      </div>
      <div class="dm-heading-actions" role="group" aria-label="自动删除运行操作">
        <VBtn :disabled="!canManage || !status.active || scanning || Boolean(busy) || dirty" :loading="busy === 'run'" size="small" color="primary" variant="tonal" prepend-icon="mdi-play-outline" title="按已保存配置扫描一轮，不改变定时安排" @click="run">运行一次</VBtn>
        <VBtn v-if="scanning" :disabled="!canManage || !status.enabled || Boolean(busy)" :loading="busy === 'stop'" size="small" color="warning" variant="tonal" prepend-icon="mdi-stop" title="停用自动删除并停止后续处置，保留现有暂停保护" @click="stop">停止运行</VBtn>
      </div>
    </div>
    <p v-if="section === 'basic' && runDisabledReason" class="text-caption mb-3" role="status">{{ runDisabledReason }}</p>
    <VAlert v-if="['running','accepted'].includes(status.state) || status.once_pending" type="info" density="compact" variant="tonal" class="mb-3">扫描{{ status.once_pending ? '等待执行' : '正在进行' }} · {{ status.stage }} · 任务 {{ status.run_id }}</VAlert>
    <VAlert v-for="item in status.errors || []" :key="item" type="warning" density="compact" variant="tonal" class="mb-2">{{ item }}</VAlert>
    <VAlert v-if="error || status.error" type="error" variant="tonal" density="compact" class="mb-3">{{ error || status.error }}</VAlert>
    <VAlert v-if="message" type="info" variant="tonal" density="compact" class="mb-3">{{ message }}</VAlert>
    <VProgressLinear v-if="!settings && !error" color="primary" indeterminate class="mb-3" />
    </template>
    <template v-if="mode === 'config' && settings">
      <section v-if="section === 'basic'" data-config-section="basic">
        <div class="dm-switch-group">
          <div class="dm-switch-row"><span :id="`${controlId}-enabled`">启用自动删除</span><VSwitch v-model="settings.enabled" :disabled="!canManage" :aria-labelledby="`${controlId}-enabled`" density="compact" hide-details color="success" inset /></div>
          <div class="dm-switch-row"><span :id="`${controlId}-notify`">发送结果通知</span><VSwitch v-model="settings.notify" :disabled="!canManage" :aria-labelledby="`${controlId}-notify`" density="compact" hide-details color="success" inset /></div>
        </div>
        <VRow class="dm-form-grid">
          <VCol cols="12" md="6" class="dm-form-field"><VSelect v-model="settings.schedule_type" :disabled="!canManage" label="运行方式" :items="[{title:'固定间隔',value:'interval'},{title:'Cron 定时',value:'cron'}]" density="compact" variant="outlined" hide-details /></VCol>
          <VCol v-if="settings.schedule_type === 'interval'" cols="12" md="6" class="dm-form-field"><VTextField v-model.number="settings.interval_minutes" :disabled="!canManage" label="扫描间隔" suffix="分钟" type="number" min="1" density="compact" variant="outlined" hide-details /></VCol>
          <VCol v-else cols="12" md="6" class="dm-form-field"><AutoDeleteCron v-model="settings.cron" :disabled="!canManage" /></VCol>
        </VRow>
      </section>
      <section v-if="section === 'advanced'" data-config-section="advanced">
        <div class="dm-form-section-heading"><h3 class="dm-section-title">执行限额与采样</h3></div>
        <VRow class="dm-form-grid">
          <VCol cols="12" md="6" class="dm-form-field"><VTextField v-model.number="settings.max_tasks" :disabled="!canManage" label="单轮上限" title="每轮最多处置任务" suffix="个任务" type="number" min="1" max="1000" density="compact" variant="outlined" hide-details /></VCol>
          <VCol cols="12" md="6" class="dm-form-field"><VTextField v-model.number="settings.sample_minutes" :disabled="!canManage || settings.schedule_type === 'interval'" label="采样间隔" title="有效采样间隔" suffix="分钟" type="number" min="1" density="compact" variant="outlined" hide-details /></VCol>
        </VRow>
        <div class="dm-form-section-heading mt-4"><h3 class="dm-section-title">删除数据范围</h3></div>
        <VAlert type="warning" variant="tonal" density="compact" class="mb-3">只有选择「删除种子及下载数据」的规则会删除文件。允许目录、路径映射或规则关键条件变化后，需要重新调试确认。</VAlert>
        <VRow class="dm-form-grid">
          <VCol cols="12" md="6" class="dm-form-field"><VTextarea :model-value="settings.source_paths.join('\n')" @update:model-value="setPaths('source_paths', $event)" :disabled="!canManage" label="允许删除的下载目录" placeholder="每行一个 MP 容器内绝对目录" :required="needsSourcePaths" :error-messages="missingSourcePaths ? sourcePathMessage : ''" rows="3" auto-grow density="compact" variant="outlined" hide-details="auto" /></VCol>
          <VCol cols="12" md="6" class="dm-form-field"><VTextarea :model-value="settings.exclude_paths.join('\n')" @update:model-value="setPaths('exclude_paths', $event)" :disabled="!canManage" label="保护目录" placeholder="每行一个目录" rows="3" auto-grow density="compact" variant="outlined" hide-details /></VCol>
        </VRow>
        <div class="dm-form-section-heading mt-4"><h3 class="dm-section-title">调试证据与正式确认</h3></div>
        <div v-if="Object.keys(status.capabilities || {}).length" class="text-caption text-medium-emphasis mb-3">
          <div v-for="(capability, name) in status.capabilities" :key="name">{{ name }} · 做种时间 {{ capability.seed_seconds === null ? '尚未确认' : capability.seed_seconds ? '可用' : '部分缺失' }} · 分类 {{ capability.category === null ? '尚未确认' : capability.category ? '可用' : '不可用或部分缺失' }} · Tracker {{ capability.trackers === null ? '尚未查询' : capability.trackers ? '可用' : '不可用或部分缺失' }}</div>
        </div>
        <div v-if="!settings.rules.length" class="dm-auto-empty">暂无规则</div>
        <div class="dm-auto-confirm-list">
          <section v-for="rule in settings.rules" :key="rule.id" class="dm-auto-confirm-row">
              <div class="dm-auto-confirm-name"><strong>{{ rule.name }}</strong><VChip size="x-small" variant="tonal" :color="rule.mode === 'delete' ? 'warning' : 'info'">{{ rule.enabled ? rule.mode === 'delete' ? '正式删种' : '暂停调试' : '停用' }}</VChip></div>
              <div class="dm-auto-toolbar">
                <div :class="{ 'dm-action-pair': rule.mode === 'delete' }" role="group" aria-label="自动删除规则确认">
                  <VBtn v-if="rule.mode === 'delete'" :disabled="!canManage || Boolean(busy)" color="info" variant="tonal" size="small" title="切回暂停调试，保存后生效" @click="rule.mode = 'debug'">暂停调试</VBtn>
                  <VBtn :disabled="!canManage || !rule.enabled || dirty || Boolean(busy)" color="warning" variant="tonal" size="small" :title="rule.mode === 'delete' ? '核对并确认暂停任务清单' : '核对命中依据后确认正式启用'" @click="beginConfirm(rule)">{{ rule.mode === 'delete' ? '确认清单' : '正式启用' }}</VBtn>
                </div>
              </div>
          </section>
        </div>
        <div class="dm-form-section-heading mt-4"><h3 class="dm-section-title">记录保留</h3></div>
        <VRow class="dm-form-grid dm-form-grid--single-number"><VCol cols="12" md="6" class="dm-form-field"><VTextField v-model.number="settings.history_days" :disabled="!canManage" label="记录保留" suffix="天" type="number" min="1" density="compact" variant="outlined" hide-details /></VCol></VRow>
      </section>
      <section v-if="section === 'filter'" data-config-section="filter">
      <div class="dm-form-section-heading">
        <h3 class="dm-section-title">删种规则</h3>
        <div class="dm-heading-actions" role="group" aria-label="自动删除规则操作">
          <VBtn :disabled="!canManage" size="small" color="primary" variant="tonal" prepend-icon="mdi-plus" @click="addRule">添加规则</VBtn>
        </div>
      </div>
      <div v-if="!settings.rules.length" class="dm-auto-empty">暂无规则</div>
      <VExpansionPanels multiple>
        <VExpansionPanel v-for="(rule, index) in settings.rules" :key="rule.id">
          <VExpansionPanelTitle>{{ rule.name }} <VChip size="x-small" class="ml-2" :color="rule.mode === 'delete' ? 'warning' : 'info'">{{ rule.enabled ? rule.mode === 'delete' ? '正式删种' : '暂停调试' : '停用' }}</VChip></VExpansionPanelTitle>
          <VExpansionPanelText>
            <div class="dm-switch-group">
              <div class="dm-switch-row"><span :id="`${controlId}-${rule.id}-enabled`">启用规则</span><VSwitch v-model="rule.enabled" :disabled="!canManage" :aria-labelledby="`${controlId}-${rule.id}-enabled`" density="compact" hide-details color="success" inset /></div>
              <div class="dm-switch-row"><span :id="`${controlId}-${rule.id}-case`">忽略大小写</span><VSwitch v-model="rule.ignore_case" :disabled="!canManage" :aria-labelledby="`${controlId}-${rule.id}-case`" density="compact" hide-details color="success" inset /></div>
            </div>
            <VRow class="dm-form-grid"><VCol cols="12" md="6" class="dm-form-field"><VTextField v-model="rule.name" :disabled="!canManage" label="规则名称" density="compact" variant="outlined" hide-details /></VCol>
              <VCol cols="12" md="6" class="dm-form-field"><VSelect v-model="rule.downloaders" :disabled="!canManage || !downloadersReady" label="作用下载器" placeholder="可选一个或多个" :items="downloaders" multiple clearable class="dm-multiselect" density="compact" variant="outlined" hide-details>
                <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="rule.downloaders.length" /></template>
              </VSelect></VCol></VRow>
            <div class="dm-section-title mt-4">正则条件 · 排除优先</div><VRow class="dm-form-grid">
              <VCol v-for="[key, label] in regexFields.slice(0, -2)" :key="key" cols="12" md="6" class="dm-form-field"><VTextField v-model="rule.conditions[key]" :disabled="!canManage" :label="label" density="compact" variant="outlined" hide-details /></VCol>
            </VRow>
            <VRow v-for="[key, label] in regexFields.slice(-2)" :key="key" class="dm-form-grid dm-form-grid--one">
              <VCol cols="12" class="dm-form-field"><VTextField v-model="rule.conditions[key]" :disabled="!canManage" :label="label" density="compact" variant="outlined" hide-details /></VCol>
            </VRow>
            <div class="dm-section-title mt-4">数值条件</div><VRow class="dm-form-grid">
              <VCol v-for="[key, label, suffix] in numberFields.slice(0, -1)" :key="key" cols="12" md="6" class="dm-form-field"><VTextField :model-value="rule.conditions[key]" @update:model-value="numberValue(rule, key, $event)" :disabled="!canManage" :label="label" :suffix="suffix" placeholder="留空不限" type="number" min="0" step="any" density="compact" variant="outlined" hide-details /></VCol>
            </VRow>
            <VRow class="dm-form-grid dm-form-grid--single-number">
              <VCol cols="12" class="dm-form-field"><VTextField :model-value="rule.conditions.upload_kib_max" @update:model-value="numberValue(rule, 'upload_kib_max', $event)" :disabled="!canManage" label="最大上传" suffix="KiB/s" placeholder="留空不限" type="number" min="0" step="any" density="compact" variant="outlined" hide-details /></VCol>
            </VRow>
            <div class="dm-section-title mt-4">连续采样</div>
            <VRow class="dm-form-grid dm-form-grid--single-number">
              <VCol cols="12" class="dm-form-field"><VTextField v-model.number="rule.consecutive" :disabled="!canManage" label="连续采样" title="连续有效采样次数" suffix="次" type="number" min="1" max="20" density="compact" variant="outlined" hide-details /></VCol>
            </VRow>
            <div class="dm-section-title mt-4">删除动作</div>
            <VRow class="dm-form-grid dm-form-grid--one">
              <VCol cols="12" class="dm-form-field"><VSelect v-model="rule.action" :disabled="!canManage" label="删除动作" title="正式删除动作" :items="[{title:'仅删种，保留数据',value:'torrent'},{title:'删除种子及下载数据',value:'data'}]" density="compact" variant="outlined"
                :error-messages="rule.enabled && rule.action === 'data' && missingSourcePaths ? sourcePathMessage : ''" hide-details="auto" /></VCol>
            </VRow>
            <div class="dm-auto-toolbar mt-3"><VBtn :disabled="!canManage || Boolean(busy)" :loading="busy === 'preview'" size="small" color="primary" variant="tonal" prepend-icon="mdi-magnify" title="只预览本条规则命中，不暂停或删除任务" @click="preview(rule)">预览命中</VBtn></div>
            <div class="dm-auto-toolbar mt-3"><VBtn :disabled="!canManage" size="small" variant="text" @click="duplicate(rule)">复制规则</VBtn><VBtn :disabled="!canManage || index === 0" size="small" variant="text" @click="[settings.rules[index - 1], settings.rules[index]] = [rule, settings.rules[index - 1]]">上移规则</VBtn><VBtn :disabled="!canManage || Boolean(busy)" size="small" color="error" variant="text" @click="deletingRule = rule">删除规则</VBtn></div>
          </VExpansionPanelText>
        </VExpansionPanel>
      </VExpansionPanels>
      </section>
      <p v-if="dirty" class="text-caption my-3">有未保存的修改</p>
      <section v-if="section === 'filter'">
      <VAlert v-if="previewResult" type="info" variant="tonal" density="compact" class="mb-3">预览 · 扫描 {{ previewResult.summary?.scanned || 0 }}，匹配 {{ previewResult.matches_total || 0 }}。{{ previewResult.truncated ? '显示前 500 个候选。' : '' }}</VAlert>
      <VAlert v-for="item in previewResult?.errors || []" :key="item" type="warning" variant="tonal" density="compact" class="mb-2">{{ item }}</VAlert>
      <div v-for="item in (previewResult?.matches || []).filter(row => row.rules.some(rule => rule.status !== 'no_match'))" :key="item.snapshot.downloader + item.snapshot.hash" class="dm-auto-preview mb-2">
        <strong>{{ item.snapshot.downloader }} · {{ item.snapshot.name }}</strong><div class="text-caption">{{ item.snapshot.save_path }} · 添加 {{ timeText(item.snapshot.added_at) }}</div>
        <div v-for="rule in item.rules.filter(rule => rule.status !== 'no_match')" :key="rule.rule_id" class="text-caption mt-1">{{ rule.rule_name }} · {{ rule.status === 'match' ? '条件匹配' : '无法判断' }} · 有效采样 {{ item.samples[rule.rule_id] || 0 }}/{{ item.required_samples[rule.rule_id] || 1 }}：{{ rule.reasons.join('；') }}</div>
        <div v-if="item.protected" class="text-caption text-warning">任务已有保护，正式规则不会越过它。</div><div v-if="item.limit_interference?.length" class="text-caption text-warning">受本插件上传限速影响，低速规则跳过自动处置。</div>
      </div>
      </section>
    </template>
    <section v-if="mode === 'history'" data-execution-history class="dm-history-surface">
      <div v-if="history.state.data && !records.length" class="dm-history-empty">暂无自动删除记录</div>
    <div v-else>
      <HistoryRow v-for="record in records" :key="props.pluginId + ':' + record.id"
        :time="timeText(record.created_at)" :name="record.name || record.torrent_hash"
        :subtitle="[record.rule_name, record.downloader, record.error].filter(Boolean).join(' · ')"
        :status="stateText(record.state)" :color="recordColor(record.state)">
        <dl class="dm-history-facts">
          <dt>规则</dt><dd>{{ record.rule_name || '—' }}</dd>
          <dt>下载器</dt><dd>{{ record.downloader || '—' }}</dd>
            <dt>命中依据</dt><dd><div v-for="reason in record.evidence || []" :key="reason">{{ reason }}</div><span v-if="!record.evidence?.length">未记录</span></dd>
            <dt>采样时间</dt><dd>{{ timeText(record.created_at) }}</dd>
            <dt>种子 hash</dt><dd>{{ record.torrent_hash || '—' }}</dd>
            <dt>保存路径</dt><dd>{{ record.snapshot?.save_path || '—' }}</dd>
          <template v-if="record.error"><dt>原因</dt><dd class="text-error">{{ record.error }}</dd></template>
        </dl>
        <div class="dm-history-actions">
          <div v-if="protectedStates.has(record.state)" class="dm-action-pair" role="group" aria-label="暂停保护处置">
            <VBtn :disabled="!canManage || Boolean(busy)" size="small" color="warning" variant="tonal" @click="release(record, false)">解除保护</VBtn>
            <VBtn :disabled="!canManage || Boolean(busy)" size="small" color="primary" variant="tonal" title="解除保护并恢复暂停前状态" @click="release(record, true)">恢复状态</VBtn>
          </div>
        </div>
      </HistoryRow>
    </div>
    </section>
    <VDialog :model-value="Boolean(confirmRule)" @update:model-value="value => { if (!value && !busy) confirmRule = null }" :persistent="Boolean(busy)" max-width="720" scrollable><VCard class="dm-ui"><VCardTitle class="dm-dialog-title dm-dialog-heading">确认正式启用 · {{ confirmRule?.name }}<VSpacer /><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="Boolean(busy)" @click="confirmRule = null" /></VCardTitle><VDivider /><VCardText class="dm-dialog-body">
      <VAlert v-if="error" type="error" variant="tonal" density="compact" class="mb-3">{{ error }}</VAlert>
      <p>确认已保存规则后，未来命中任务会自动执行 {{ confirmRule?.action === 'data' ? '删除种子及下载数据' : '仅删种、保留数据' }}。此按钮只保存确认，实际处置等下一个周期或手动运行。</p>
      <p class="text-caption">已有暂停任务可单独勾选。未选任务继续受保护；勾选表示接受暂停前的指标，不把当前零上传速度作为低速依据。</p>
      <div v-for="record in confirmJobs" :key="record.id"><VCheckbox v-model="selectedJobs" :value="record.id" :label="`${record.name} · ${timeText(record.created_at)}`" hide-details /><div class="text-caption ml-8 mb-2">{{ record.evidence.join('；') }}</div></div>
      <VPagination v-if="confirmTotal > 100" :model-value="confirmPage" :length="Math.ceil(confirmTotal / 100)" :disabled="Boolean(busy)" density="compact" @update:model-value="loadConfirmPage" />
      <VCheckbox v-if="selectedJobs.length" v-model="acceptHistory" label="我已核对所选任务的暂停前采样证据，并接受这批历史命中依据" />
      <VAlert v-if="!confirmJobs.length" type="info" variant="tonal" density="compact">本页没有可选暂停任务；只启用后续规则。零命中不等于已有实际命中样本。</VAlert>
    </VCardText><VDivider /><VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" :disabled="Boolean(busy)" @click="confirmRule = null">取消</VBtn><VBtn :disabled="!canManage || Boolean(busy) || (selectedJobs.length > 0 && !acceptHistory)" color="warning" variant="flat" @click="activate">确认正式启用</VBtn></VCardActions></VCard></VDialog>
    <VDialog :model-value="Boolean(deletingRule)" @update:model-value="!$event && (deletingRule = null)" max-width="560" scrollable>
      <VCard class="dm-ui"><VCardTitle class="dm-dialog-title dm-dialog-heading">确认删除规则<VSpacer /><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" @click="deletingRule = null" /></VCardTitle>
        <VDivider /><VCardText class="dm-dialog-body">将从草稿移除「{{ deletingRule?.name }}」，保存配置后生效；不会删除种子、下载数据或既有历史。保存前重新加载可撤销草稿修改，保存后需重新创建规则。</VCardText><VDivider />
        <VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" @click="deletingRule = null">取消</VBtn><VBtn color="error" variant="flat" :disabled="!canManage || Boolean(busy)" @click="removeRule">删除规则</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </component>
</template>

<style scoped>
.dm-auto-delete { min-width: 0; background: transparent; }
.dm-auto-empty { padding: 16px; text-align: center; font-size: 13px; color: rgba(var(--v-theme-on-surface), .6); }
.dm-auto-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.dm-auto-confirm-list { display: grid; gap: 8px; }
.dm-auto-confirm-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: 12px 14px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; }
.dm-auto-confirm-name { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-width: 0; overflow-wrap: anywhere; }
.dm-auto-preview { padding: 12px; border: 1px solid rgba(var(--v-theme-on-surface), .12); border-radius: 8px; overflow-wrap: anywhere; }
.dm-auto-filter { max-width: 240px; min-width: 180px; }
.dm-auto-history-filters { margin-bottom: 0; }
@container dm-history (max-width: 32rem) { .dm-auto-history-filters :deep(.v-input) { min-width: 0; max-width: none; } }
@media (max-width: 760px) { .dm-auto-filter { max-width: none; min-width: 0; } }
.dm-auto-delete :deep(.v-expansion-panels) { gap: 8px; }
.dm-auto-delete :deep(.v-expansion-panel) { background: rgba(var(--v-theme-on-surface), .02); border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 12px; }
.dm-auto-delete :deep(.v-expansion-panel__shadow) { display: none; }
.dm-auto-delete :deep(.v-expansion-panel-title) { min-height: 48px; padding: 12px 14px; font-size: 13px; font-weight: 500; }
.dm-auto-delete :deep(.v-expansion-panel-text__wrapper) { padding: 14px 16px; border-top: 1px solid rgba(var(--v-theme-on-surface), .07); }
</style>
