<script setup>
import './history-layout.css'
import './form-layout.css'
import './ui-standard-2.css'
import { computed, onBeforeUnmount, ref, watch, useId } from 'vue'
import { getPluginApi, postPluginJsonApi, isApiRequestCancellation } from './api'
import HistoryRow from './HistoryRow.vue'
import HistoryPanel from './HistoryPanel.vue'
import { useHistoryPagination } from './historyPagination'
import SyncDeleteDetails from './SyncDeleteDetails.vue'
import MultiSelectSelection from './MultiSelectSelection.vue'
import { formatHistoryTime } from './historyTime'

const props = defineProps({
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  form: { type: Object, default: null },
  mode: { type: String, default: 'history' },
  section: { type: String, default: 'basic' },
  canManage: { type: Boolean, default: false },
  initialPendingOnly: { type: Boolean, default: false },
  showRefresh: { type: Boolean, default: true },
})
const servers = ref([])
const controlId = useId()
const history = useHistoryPagination()
const historyPanel = ref(null)
const rows = computed(() => history.state.data?.items || [])
const dismissibleCount = computed(() => history.state.data?.dismissible_count || 0)
const enabled = computed(() => Boolean(history.state.data?.enabled))
const loading = ref(false)
const error = ref('')
const notice = ref('')
const retryId = ref('')
const pendingOnly = ref(Boolean(props.initialPendingOnly))
const actionDialog = ref(false)
const ignoreDialog = ref(false)
const ignoreJob = ref(null)
const dismissAllDialog = ref(false)
const actionKind = ref('')
const actionJob = ref(null)
const actionError = ref('')
const expandedMappings = ref({})
const mappingRows = value => String(value || '').split('\n').filter(line => line.trim()).map(line => line.split('#'))
const cloudMappings = computed(() => mappingRows(props.form?.sync_delete_cloud_paths))
const localMappings = computed(() => mappingRows(props.form?.sync_delete_local_paths))
const mappingGroups = computed(() => [
  { field: 'sync_delete_local_paths', title: '本地媒体库', icon: 'mdi-folder-outline', columns: 2, rows: localMappings.value,
    inputs: [{ column: 0, label: 'Emby 媒体目录' }, { column: 1, label: 'MP 本地媒体目录' }] },
  { field: 'sync_delete_cloud_paths', title: 'STRM 媒体库', icon: 'mdi-cloud-outline', columns: 4, rows: cloudMappings.value,
    inputs: [{ column: 0, label: 'Emby STRM 目录' }, { column: 1, label: 'MP STRM 目录' },
      { column: 3, label: '本地整理目录（可选）' }, { column: 2, label: '网盘目录' }] },
])
const sourceRoots = computed(() => String(props.form?.sync_delete_source_paths || '').split('\n').map(line => line.trim()).filter(Boolean))
const mappingTitle = row => String(row[0] || '').trim().split(/[\\/]/).filter(Boolean).at(-1) || '新映射'
function toggleMapping(field, index) {
  expandedMappings.value = { ...expandedMappings.value, [field]: expandedMappings.value[field] === index ? -1 : index }
}
function editMapping(field, index, column, value) {
  if (!props.canManage) return
  const rows = mappingRows(props.form[field])
  rows[index] ||= Array(field === 'sync_delete_cloud_paths' ? 4 : 2).fill('')
  rows[index][column] = String(value || '').replace(/[\r\n]/g, '')
  props.form[field] = rows.map(row => row.join('#')).join('\n')
}
function addMapping(field, columns) {
  if (!props.canManage) return
  const rows = mappingRows(props.form[field])
  rows.push(Array(columns).fill(''))
  props.form[field] = rows.map(row => row.join('#')).join('\n')
  expandedMappings.value = { ...expandedMappings.value, [field]: rows.length - 1 }
}
function removeMapping(field, index) {
  if (!props.canManage) return
  const rows = mappingRows(props.form[field])
  props.form[field] = rows.filter((_, i) => i !== index).map(row => row.join('#')).join('\n')
  const opened = expandedMappings.value[field] ?? -1
  expandedMappings.value = { ...expandedMappings.value, [field]: opened === index ? -1 : opened > index ? opened - 1 : opened }
}
let revision = 0
let loadRevision = 0
let retryRevision = 0
let disposed = false
const labels = { retry_wait: '自动重试等待', queued: '等待执行', running: '处理中', failed: '待处理', completed: '完成', skipped: '无需处理', dismissed: '已忽略', pending: '待执行', deleted: '已删除', absent: '已不存在', removed: '已移除', paused: '保留并暂停' }
const label = state => labels[state] || state
const color = state => ['completed', 'skipped'].includes(state) ? 'success' : state === 'failed' ? 'warning' : state === 'dismissed' ? 'default' : 'info'
const dateText = formatHistoryTime
const current = (ticket, id) => !disposed && revision === ticket && props.pluginId === id

async function load() {
  if (props.mode === 'history') return loadHistory()
  const ticket = revision
  const request = ++loadRevision
  const id = props.pluginId
  const owns = () => current(ticket, id) && request === loadRevision
  loading.value = true
  error.value = ''
  try {
    const result = await getPluginApi(props.api, id, 'sync_delete/options', { feedback: 'silent' })
    if (owns()) servers.value = result?.servers || []
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) error.value = cause?.message || '读取失败，请重试'
  } finally {
    if (owns()) loading.value = false
  }
}

function loadHistory(page, scroll = false) {
  const { api, pluginId } = props
  const pending = pendingOnly.value
  return history.load((index, signal, pageSize) => getPluginApi(api, pluginId,
    `sync_delete/history?page=${index}&page_size=${pageSize}&pending_only=${pending}`,
    { signal, feedback: 'silent' }), { page, scroll })
}

async function retry(job) {
  if (!props.canManage || !enabled.value || retryId.value || job.review?.retry_allowed === false) return false
  const ticket = revision
  const request = ++retryRevision
  const id = props.pluginId
  const owns = () => current(ticket, id) && request === retryRevision
  retryId.value = job.id
  error.value = ''
  notice.value = ''
  try {
    const result = await postPluginJsonApi(props.api, id, 'sync_delete/retry', { job_id: job.id }, { feedback: 'silent' })
    if (owns() && result?.accepted) {
      notice.value = '已加入执行队列，请刷新查看实际结果。'
      await load()
      return owns()
    }
    if (owns()) error.value = '重试未受理，请刷新记录后再试。'
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) error.value = cause?.message || '重试未受理'
  } finally {
    if (owns()) retryId.value = ''
  }
  return false
}

function filterHistory() {
  history.reset()
  void loadHistory(1, true)
}

function requestAction(kind, job) {
  if (!props.canManage || retryId.value) return
  if (kind !== 'retry' || !enabled.value || job.review?.retry_allowed === false) return
  actionKind.value = kind
  actionJob.value = job
  actionError.value = ''
  actionDialog.value = true
}

async function confirmAction() {
  const job = actionJob.value
  if (!props.canManage || !job || retryId.value) return
  const ticket = revision, id = props.pluginId
  const accepted = await retry(job)
  if (current(ticket, id) && accepted) actionDialog.value = false
  else if (current(ticket, id)) actionError.value = error.value || '重试未受理'
}

async function confirmDismissAll() {
  const snapshot = history.state.data?.dismissible_revisions || {}
  if (!props.canManage || !Object.keys(snapshot).length || retryId.value) return
  const ticket = revision, id = props.pluginId
  const request = ++retryRevision
  const owns = () => current(ticket, id) && request === retryRevision
  retryId.value = 'dismiss-all'
  actionError.value = ''
  try {
    const result = await postPluginJsonApi(props.api, id, 'sync_delete/dismiss_all',
      { expected_revisions: snapshot }, { feedback: 'silent' })
    if (!owns()) return
    notice.value = '已忽略 ' + (result?.dismissed || 0) + ' 条；' + (result?.skipped || 0) + ' 条仍需核验。'
    dismissAllDialog.value = false
    await load()
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) actionError.value = cause?.message || '批量忽略失败，请刷新后重试'
  } finally {
    if (owns()) retryId.value = ''
  }
}

function requestIgnore(job) {
  if (!props.canManage || retryId.value || !job.review?.dismiss_allowed) return
  ignoreJob.value = job
  actionError.value = ''
  ignoreDialog.value = true
}

async function confirmIgnore() {
  const job = ignoreJob.value
  if (!props.canManage || !job || retryId.value || !job.review?.dismiss_allowed) return
  const ticket = revision, id = props.pluginId
  const request = ++retryRevision
  const owns = () => current(ticket, id) && request === retryRevision
  retryId.value = job.id
  actionKind.value = 'ignore'
  error.value = ''
  notice.value = ''
  try {
    const result = await postPluginJsonApi(props.api, id, 'sync_delete/dismiss', {
      job_id: job.id, expected_revision: job.review.revision,
    }, { feedback: 'silent' })
    if (owns()) {
      if (result?.state !== 'dismissed') throw new Error('忽略未确认，请刷新记录')
      notice.value = '已忽略，历史记录保留。'
      ignoreDialog.value = false
      ignoreJob.value = null
      await load()
    }
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) {
      error.value = cause?.message || '忽略失败，请刷新后重试'
      actionError.value = error.value
    }
  } finally { if (owns()) retryId.value = '' }
}

watch(() => [props.pluginId, props.mode, props.api], () => {
  revision++
  history.reset()
  servers.value = []
  expandedMappings.value = {}
  notice.value = ''
  retryId.value = ''
  pendingOnly.value = Boolean(props.initialPendingOnly)
  actionDialog.value = false
  ignoreDialog.value = false
  ignoreJob.value = null
  dismissAllDialog.value = false
  actionJob.value = null
  actionError.value = ''
  load()
}, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => { disposed = true; revision++ })
watch(() => props.initialPendingOnly, value => {
  pendingOnly.value = Boolean(value)
  if (props.mode === 'history') filterHistory()
})
function handleBack() {
  if (historyPanel.value?.handleBack?.() === true) return true
  if (ignoreDialog.value && !retryId.value) { ignoreDialog.value = false; ignoreJob.value = null; return true }
  if (dismissAllDialog.value && !retryId.value) { dismissAllDialog.value = false; return true }
  if (actionDialog.value && !retryId.value) { actionDialog.value = false; return true }
  return false
}
defineExpose({ refresh: load, refreshing: computed(() => loading.value || history.state.loading), busy: computed(() => Boolean(retryId.value)), handleBack })
</script>

<template>
  <component :is="mode === 'history' ? HistoryPanel : 'div'" ref="historyPanel" class="dm-sync"
    v-bind="mode === 'history' ? { pagination: history.state, canView: canManage, label: '同步删除记录', title: showRefresh ? '' : '同步删除', subtitle: `共 ${history.state.total} 条记录` } : {}"
    @page="loadHistory($event, true)" @retry="history.retry" @page-size="history.changePageSize">
    <template v-if="mode === 'history'" #tools>
      <span v-if="history.state.data" class="dm-history-enabled">{{ enabled ? '同步删除已启用' : '同步删除未启用' }}</span>
      <VSwitch v-model="pendingOnly" label="仅待处理" density="compact" hide-details inset @update:model-value="filterHistory" />
      <VBtn v-if="canManage && dismissibleCount" size="small" variant="text" :disabled="Boolean(retryId) || history.state.loading" title="仅关闭符合安全条件的失败提醒" @click="actionError = ''; dismissAllDialog = true">一键忽略可忽略项（{{ dismissibleCount }}）</VBtn>
      <VBtn v-if="showRefresh" size="small" variant="text" icon="mdi-refresh" title="刷新同步删除记录" :loading="history.state.loading" aria-label="刷新同步删除记录" @click="load" />
    </template>
    <template v-if="mode === 'history'" #summary>
      <VAlert v-if="error" type="warning" variant="tonal" density="compact" class="mb-3">{{ error }}</VAlert>
      <VAlert v-if="notice" type="info" variant="tonal" density="compact" class="mb-3">{{ notice }}</VAlert>
    </template>
    <VAlert v-if="mode !== 'history' && error" type="warning" variant="tonal" density="compact" class="mb-3">{{ error }}</VAlert>
    <VAlert v-if="mode !== 'history' && notice" type="info" variant="tonal" density="compact" class="mb-3">{{ notice }}</VAlert>
    <template v-if="mode === 'config' && form">
      <section v-if="section === 'basic'" data-config-section="basic">
        <div class="dm-form-section-heading">
          <h3 class="dm-section-title">基础设置</h3>
        </div>
        <div class="dm-switch-group">
          <div class="dm-switch-row"><span :id="`${controlId}-enabled`">启用同步删除</span><VSwitch :disabled="!canManage" v-model="form.sync_delete_enabled" :aria-labelledby="`${controlId}-enabled`" color="success" density="compact" inset hide-details /></div>
          <div class="dm-switch-row"><span :id="`${controlId}-notify`">发送结果通知</span><VSwitch :disabled="!canManage" v-model="form.sync_delete_notify" :aria-labelledby="`${controlId}-notify`" color="success" density="compact" inset hide-details /></div>
          <div class="dm-switch-row"><span :id="`${controlId}-mv`">启用 MV 联动</span><VSwitch :disabled="!canManage" v-model="form.sync_delete_mv_enabled" :aria-labelledby="`${controlId}-mv`" color="success" density="compact" inset hide-details /></div>
        </div>
        <VRow class="dm-form-grid" :class="form.sync_delete_mv_enabled && canManage ? 'dm-form-grid--three' : 'dm-form-grid--one'">
          <VCol cols="12" class="dm-form-field"><VSelect :disabled="!canManage" v-model="form.sync_delete_servers" :items="servers" multiple clearable class="dm-multiselect" label="Emby 服务器" density="compact" variant="outlined" hide-details>
            <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="form.sync_delete_servers.length" /></template>
          </VSelect></VCol>
          <template v-if="form.sync_delete_mv_enabled && canManage">
            <VCol cols="12" class="dm-form-field">
              <VTextField v-model="form.sync_delete_mv_host" label="MV 地址" placeholder="留空复用 MP 媒体服务器地址" density="compact" variant="outlined" hide-details />
            </VCol>
            <VCol cols="12" class="dm-form-field">
              <VTextField v-model="form.sync_delete_mv_api_key" label="MV API Key" type="password" autocomplete="new-password" placeholder="留空复用 MP 媒体服务器密钥" density="compact" variant="outlined" hide-details />
            </VCol>
          </template>
        </VRow>
        <div class="dm-form-section-heading mt-4"><h3 class="dm-section-title">删除对象与动作</h3></div>
        <div class="dm-switch-group">
          <div v-if="!form.sync_delete_mv_enabled" class="dm-switch-row"><span :id="`${controlId}-cloud`">删除网盘文件</span><VSwitch :disabled="!canManage" v-model="form.sync_delete_cloud" :aria-labelledby="`${controlId}-cloud`" color="error" density="compact" inset hide-details /></div>
          <div class="dm-switch-row"><span :id="`${controlId}-source`">删除下载源文件</span><VSwitch :disabled="!canManage" v-model="form.sync_delete_source" :aria-labelledby="`${controlId}-source`" color="error" density="compact" inset hide-details /></div>
          <div class="dm-switch-row"><span :id="`${controlId}-torrents`">移除源种、转种和辅种</span><VSwitch :disabled="!canManage" v-model="form.sync_delete_torrents" :aria-labelledby="`${controlId}-torrents`" color="error" density="compact" inset hide-details /></div>
          <div class="dm-switch-row"><span :id="`${controlId}-records`">清理整理记录</span><VSwitch :disabled="!canManage" v-model="form.sync_delete_records" :aria-labelledby="`${controlId}-records`" color="error" density="compact" inset hide-details /></div>
        </div>
      </section>
      <section v-if="section === 'filter'" data-config-section="filter">
        <div class="dm-form-section-heading"><h3 class="dm-section-title">路径映射</h3></div>
        <section v-for="group in mappingGroups" :key="group.field" class="dm-sync-group">
          <div class="dm-sync-group-head">
            <div class="dm-sync-group-title"><VIcon :icon="group.icon" size="19" /><h3>{{ group.title }}</h3><span class="dm-sync-count">{{ group.rows.length }}</span></div>
            <VBtn :disabled="!canManage" size="small" variant="text" color="primary" prepend-icon="mdi-plus" :aria-label="`添加${group.title}映射`" @click="addMapping(group.field, group.columns)">添加映射</VBtn>
          </div>
          <div v-if="!group.rows.length" class="dm-sync-empty">尚未配置{{ group.title }}映射</div>
          <div v-else class="dm-sync-mapping-list">
            <details v-for="(row, index) in group.rows" :key="index" class="dm-sync-mapping" :open="expandedMappings[group.field] === index">
              <summary class="dm-sync-mapping-summary" @click.prevent="toggleMapping(group.field, index)">
                <span class="dm-sync-index">{{ String(index + 1).padStart(2, '0') }}</span>
                <span class="dm-sync-mapping-label"><strong :title="mappingTitle(row)">{{ mappingTitle(row) }}</strong><span :title="row[0]">{{ row[0] || '填写目录，建立路径对应关系' }}</span></span>
                <VIcon class="dm-sync-chevron" icon="mdi-chevron-down" size="20" />
              </summary>
              <div v-if="expandedMappings[group.field] === index" class="dm-sync-mapping-editor">
                <VTextarea :disabled="!canManage" v-for="input in group.inputs" :key="input.column" :model-value="row[input.column] || ''" :label="input.label" class="dm-sync-directory" rows="2" auto-grow density="compact" variant="outlined" hide-details spellcheck="false" @update:model-value="editMapping(group.field, index, input.column, $event)" />
                <div class="dm-sync-editor-footer"><VBtn :disabled="!canManage" size="small" variant="text" color="error" prepend-icon="mdi-delete-outline" @click="removeMapping(group.field, index)">移除映射</VBtn></div>
              </div>
            </details>
          </div>
        </section>
        <details open class="my-4 dm-sync-scope">
          <summary>允许删除范围<span v-if="sourceRoots.length">（{{ sourceRoots.length }} 个源目录）</span><span v-else-if="form.sync_delete_source || form.sync_delete_torrents" class="text-warning">（请填写源目录）</span><VIcon class="dm-sync-chevron" icon="mdi-chevron-down" size="20" /></summary>
          <div class="dm-sync-scope-body">
            <VAlert type="warning" variant="tonal" density="compact">删除动作仅在允许范围内生效，保护目录与仍被新下载引用的文件保留。</VAlert>
            <VTextarea :disabled="!canManage" v-model="form.sync_delete_source_paths" label="允许删除的下载源目录" rows="3" auto-grow density="compact" variant="outlined" hide-details placeholder="每行一个 MP 容器内下载目录" />
            <VTextarea :disabled="!canManage" v-model="form.sync_delete_source_aliases" label="历史源路径映射" rows="3" auto-grow density="compact" variant="outlined" hide-details placeholder="每行一条：历史目录#当前 MP 容器目录" />
            <VTextarea :disabled="!canManage" v-model="form.sync_delete_exclude_paths" label="保护目录" rows="2" density="compact" variant="outlined" hide-details placeholder="每行一个路径" />
          </div>
        </details>
      </section>
    </template>
    <template v-else>
      <div v-if="history.state.data && !rows.length" class="dm-history-empty">{{ pendingOnly ? '暂无待处理记录，可关闭筛选查看全部记录。' : '暂无同步删除记录' }}</div>
      <HistoryRow v-for="job in rows" :key="props.pluginId + ':' + job.id" :data-sync-record="job.id"
        :time="dateText(job.updated_at)" :name="job.event?.name || job.event?.paths?.[0] || '媒体删除'"
        :subtitle="job.error || job.mv_result || job.skip_reason || job.plan?.skip_reason || job.event?.paths?.[0] || ''"
        :status="label(job.state)" :color="color(job.state)">
        <div v-if="job.error" :class="job.state === 'dismissed' ? 'text-medium-emphasis' : 'text-warning'">{{ job.state === 'dismissed' ? '原失败原因：' : '' }}{{ job.error }}</div>
        <div v-if="job.state === 'skipped'" class="text-medium-emphasis">{{ job.skip_reason || job.plan?.skip_reason }}</div>
        <SyncDeleteDetails :data-sync-detail="job.id" :job="job" />
        <div v-if="job.state === 'failed'" class="mt-3">
          <div v-if="job.review?.retry_reason" class="text-caption text-medium-emphasis">无法重试：{{ job.review.retry_reason }}</div>
          <div v-if="job.review?.dismiss_reason" class="text-caption text-medium-emphasis">{{ job.review.dismiss_reason }}</div>
          <div v-if="job.review?.dismiss_allowed" class="text-caption text-medium-emphasis">忽略后不再提醒，历史保留。</div>
          <div class="dm-sync-actions dm-history-actions">
            <VBtn color="warning" variant="tonal" size="small" title="按原有范围重新核验，确认后继续重试" :loading="retryId === job.id && actionKind === 'retry'" :disabled="!props.canManage || !enabled || Boolean(retryId) || job.review?.retry_allowed === false" @click="requestAction('retry', job)">核验重试</VBtn>
            <VBtn v-if="job.review?.dismiss_allowed" variant="text" size="small" title="忽略本条失败记录，不再提醒，历史保留" :loading="retryId === job.id && actionKind === 'ignore'" :disabled="!props.canManage || Boolean(retryId)" @click="requestIgnore(job)">忽略记录</VBtn>
          </div>
        </div>
      </HistoryRow>
    <VDialog v-model="actionDialog" max-width="560" scrollable :persistent="Boolean(retryId)">
        <VCard class="dm-ui">
          <VCardTitle class="dm-dialog-title dm-dialog-heading">确认重新执行<VSpacer /><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="Boolean(retryId)" @click="actionDialog = false" /></VCardTitle>
          <VDivider />
          <VCardText class="dm-dialog-body">
            <div class="font-weight-medium mb-3">{{ actionJob?.event?.name || '媒体删除' }}</div>
            <div v-if="actionJob?.event?.channel === 'muvyo'">将核验新版和旧资源归属，确认后清理旧资源。已发出的删除请求只回读结果。</div>
            <div v-else>将按这条记录原有范围重新核验，并可能继续删除文件、移除种子或清理记录。请先确认关联明细及失败原因已经处理。</div>
            <VAlert v-if="actionError" type="warning" variant="tonal" density="compact" class="mt-3">{{ actionError }}</VAlert>
          </VCardText>
          <VDivider />
          <VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" :disabled="Boolean(retryId)" @click="actionDialog = false">取消</VBtn>
            <VBtn color="error" variant="flat" :loading="Boolean(retryId)" :disabled="!props.canManage || Boolean(retryId)" @click="confirmAction">确认重试</VBtn>
          </VCardActions>
        </VCard>
      </VDialog>
    </template>
      <VDialog v-model="ignoreDialog" max-width="520" scrollable :persistent="Boolean(retryId)">
        <VCard class="dm-ui">
          <VCardTitle class="dm-dialog-title">确认忽略记录<VSpacer /><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="Boolean(retryId)" @click="ignoreDialog = false; ignoreJob = null" /></VCardTitle>
          <VDivider />
          <VCardText class="dm-dialog-body">
            <div class="font-weight-medium mb-3">{{ ignoreJob?.event?.name || '媒体删除' }}</div>
            <div>忽略后不再提醒，历史记录保留；不会删除文件或种子。</div>
            <VAlert v-if="ignoreJob?.error" type="warning" variant="tonal" density="compact" class="mt-3">{{ ignoreJob.error }}</VAlert>
            <VAlert v-if="ignoreJob?.review?.dismiss_reason" type="info" variant="tonal" density="compact" class="mt-3">{{ ignoreJob.review.dismiss_reason }}</VAlert>
            <VAlert v-if="actionError" type="warning" variant="tonal" density="compact" class="mt-3">{{ actionError }}</VAlert>
          </VCardText>
          <VDivider />
          <VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" :disabled="Boolean(retryId)" @click="ignoreDialog = false; ignoreJob = null">取消</VBtn>
            <VBtn color="warning" variant="tonal" :loading="retryId === ignoreJob?.id && actionKind === 'ignore'" :disabled="!props.canManage || Boolean(retryId)" @click="confirmIgnore">确认忽略记录</VBtn>
          </VCardActions>
        </VCard>
      </VDialog>
      <VDialog v-model="dismissAllDialog" max-width="520" scrollable :persistent="Boolean(retryId)">
        <VCard class="dm-ui">
          <VCardTitle class="dm-dialog-title">忽略可忽略项<VSpacer /><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="Boolean(retryId)" @click="dismissAllDialog = false" /></VCardTitle>
          <VDivider />
          <VCardText class="dm-dialog-body">
            <div>将忽略当前 {{ dismissibleCount }} 条符合安全条件的记录。</div>
            <div class="mt-3">仅关闭提醒与待处理标记，不删除任何文件或种子；已有执行计划或保护标记的记录会保留。</div>
            <VAlert v-if="actionError" type="warning" variant="tonal" density="compact" class="mt-3">{{ actionError }}</VAlert>
          </VCardText>
          <VDivider />
          <VCardActions class="dm-dialog-actions"><VSpacer /><VBtn variant="text" :disabled="Boolean(retryId)" @click="dismissAllDialog = false">取消</VBtn>
            <VBtn variant="tonal" :loading="retryId === 'dismiss-all'" :disabled="!canManage || !dismissibleCount || Boolean(retryId)" @click="confirmDismissAll">确认忽略 {{ dismissibleCount }} 条</VBtn>
          </VCardActions>
        </VCard>
      </VDialog>
  </component>
</template>

<style scoped>
.dm-sync { background: transparent; min-width: 0; }
.dm-history-enabled { flex: 1 1 auto; color: rgba(var(--v-theme-on-surface), .6); font-size: 12px; }
.dm-sync summary { cursor: pointer; }
.dm-sync details { border: 1px solid rgba(var(--v-theme-on-surface), .09); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .018); }
.dm-sync details > summary { padding: 12px 14px; min-height: 48px; font-size: 13px; font-weight: 500; }
.dm-sync-scope > summary { display: flex; align-items: center; gap: 6px; list-style: none; transition: background .15s; }
.dm-sync-scope > summary::-webkit-details-marker { display: none; }
.dm-sync-scope > summary:hover { background: rgba(var(--v-theme-primary), .04); }
.dm-sync-scope > summary .dm-sync-chevron { margin-inline-start: auto; }
.dm-sync-scope[open] > summary .dm-sync-chevron { transform: rotate(180deg); }
.dm-sync-scope-body { display: grid; gap: 16px; padding: 14px; border-top: 1px solid rgba(var(--v-theme-on-surface), .09); }
.dm-sync-group { margin-top: 20px; min-width: 0; }
.dm-sync-group:first-of-type { margin-top: 0; }
.dm-sync-group-head, .dm-sync-group-title { display: flex; align-items: center; gap: 8px; min-width: 0; }
.dm-sync-group-head { justify-content: space-between; margin-bottom: 10px; }
.dm-sync-group-title > .v-icon { color: rgba(var(--v-theme-on-surface), .6); }
.dm-sync-group-title h3 { margin: 0; font-size: 14px; font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); }
.dm-sync-count { min-width: 22px; padding: 1px 6px; border-radius: 6px; background: rgba(var(--v-theme-on-surface), .06); color: rgba(var(--v-theme-on-surface), .6); font-size: 11px; text-align: center; }
.dm-sync-empty { padding: 14px; border: 1px dashed rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 9px; text-align: center; color: rgba(var(--v-theme-on-surface), .48); font-size: 12px; }
.dm-sync-mapping-list { display: grid; gap: 8px; }
.dm-sync-mapping { min-width: 0; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; }
.dm-sync-mapping[open] { border-color: rgba(var(--v-theme-primary), .35); }
.dm-sync-mapping-summary { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 10px; list-style: none; transition: background .15s; }
.dm-sync-mapping-summary:hover { background: rgba(var(--v-theme-on-surface), .025); }
.dm-sync-mapping-summary:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: 2px; }
.dm-sync-mapping-summary::-webkit-details-marker { display: none; }
.dm-sync-index { flex: 0 0 28px; width: 28px; height: 28px; display: grid; place-items: center; color: rgba(var(--v-theme-on-surface), .6); background: rgba(var(--v-theme-on-surface), .04); border-radius: 7px; font-size: 11px; font-variant-numeric: tabular-nums; }
.dm-sync-mapping-label { display: grid; min-width: 0; flex: 1; gap: 3px; }
.dm-sync-mapping-label strong { font-size: 13px; font-weight: 500; }
.dm-sync-mapping-label > span { font-size: 11px; color: rgba(var(--v-theme-on-surface), .5); }
.dm-sync-mapping-label > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dm-sync-chevron { flex: 0 0 auto; color: rgba(var(--v-theme-on-surface), .45); transition: transform .15s; }
.dm-sync-mapping[open] > summary .dm-sync-chevron { transform: rotate(180deg); }
.dm-sync-mapping-editor { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; padding: 18px 16px 10px; border-top: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.dm-sync-directory { min-width: 0; }
.dm-sync-directory :deep(textarea) { overflow-wrap: anywhere; font-size: 13px; line-height: 1.6; }
.dm-sync-editor-footer { display: flex; align-items: center; justify-content: flex-end; gap: 8px; }
@media (max-width: 480px) { .dm-sync-mapping-summary { padding: 11px; gap: 9px; } .dm-sync-mapping-editor { padding-inline: 12px; } }
</style>
