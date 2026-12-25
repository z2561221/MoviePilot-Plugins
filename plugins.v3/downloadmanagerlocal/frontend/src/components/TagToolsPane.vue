<script setup>
import { computed, ref, reactive, watch, onMounted, toRefs, useId } from 'vue'
import { isApiRequestCancellation } from './api'
import { useConfigPane } from './useConfigPane'
import MultiSelectSelection from './MultiSelectSelection.vue'
const props = defineProps({
  form: { type: Object, required: true },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
  downloaderItems: { type: Array, default: () => [] },
  overview: { type: Object, default: null },
  activeMain: { type: String, default: '' },
  activeSub: { type: String, default: '' },
  draftRevision: { type: Number, default: 0 },
  refreshOverview: { type: Function, required: true },
})
const emit = defineEmits(['overview'])
const { form, canManage, downloaderItems, overview, activeMain, activeSub } = toRefs(props)
const { getApi, postJsonApi, configRequestScope } = useConfigPane(props)
const controlId = useId()
const refreshOverview = () => props.refreshOverview()
const cleanupDownloaders = ref([])
const cleanupScan = ref(null)
const cleanupSelected = reactive({})
const cleanupScanning = ref(false)
const cleanupExecuting = ref(false)
const cleanupDialog = ref(false)
const cleanupMessage = ref('')
const cleanupStatus = ref('info')
const completionDownloaders = ref([])
const completionScan = ref(null)
const completionKeep = reactive({})
const completionScanning = ref(false)
const completionExecuting = ref(false)
const completionTask = ref(null)
const completionDialog = ref(false)
const completionMessage = ref('')
const completionStatus = ref('info')
const tagCleanupDownloaderItems = computed(() => downloaderItems.value.filter(item => ['qbittorrent', 'transmission'].includes(item.type)))
const tagCompletionDownloaderItems = computed(() => tagCleanupDownloaderItems.value)
const cleanupGroups = computed(() => cleanupScan.value?.downloaders || [])
const cleanupAutoRemovedCount = computed(() => cleanupScan.value?.auto_removed?.length || 0)
const cleanupRemovals = computed(() => {
  const removals = []
  for (const group of cleanupGroups.value) {
    for (const item of group.tags || []) {
      if (cleanupSelected[tagSelectionKey(group.name, item.tag)]) {
        removals.push({ downloader: group.name, tag: item.tag, hashes: [...(item.hashes || [])] })
      }
    }
  }
  return removals
})
const cleanupRemovalAssociations = computed(() => cleanupRemovals.value.reduce((total, item) => total + item.hashes.length, 0))
const completionGroups = computed(() => completionScan.value?.downloaders || [])
const completionRepairs = computed(() => {
  const repairs = []
  for (const group of completionGroups.value) {
    for (const item of group.tags || []) {
      if (completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)]) {
        repairs.push({ downloader: group.name, kind: item.kind, tag: item.tag, hashes: [...(item.hashes || [])] })
      }
    }
  }
  return repairs
})
const completionSelections = computed(() => completionRepairs.value.map(({ downloader, kind, tag }) => ({ downloader, kind, tag })))
const completionRepairAssociations = computed(() => completionRepairs.value.reduce((total, item) => total + item.hashes.length, 0))
function tagSelectionKey(downloader, tag) {
  return `${downloader}\u0000${tag}`
}

function resetCleanupSelection(groups) {
  Object.keys(cleanupSelected).forEach(key => delete cleanupSelected[key])
  for (const group of groups || []) {
    for (const item of group.tags || []) {
      cleanupSelected[tagSelectionKey(group.name, item.tag)] = false
    }
  }
}

function setAllCleanupTags(selected) {
  for (const group of cleanupGroups.value) {
    for (const item of group.tags || []) cleanupSelected[tagSelectionKey(group.name, item.tag)] = selected
  }
}

function cleanupKindMeta(kind) {
  return {
    site: { label: '站点', color: 'primary' },
    managed: { label: '业务', color: 'success' },
    temporary: { label: '临时', color: 'warning' },
    legacy_temporary: { label: '旧临时', color: 'warning' },
    legacy_candidate: { label: '疑似旧临时', color: 'warning' },
    active_temporary: { label: '使用中', color: 'info' },
    other: { label: '其他', color: 'default' },
  }[kind] || { label: '其他', color: 'default' }
}

async function scanCleanupTags() {
  if (!canManage.value || cleanupScanning.value) return
  const owns = configRequestScope()
  cleanupMessage.value = ''
  if (!cleanupDownloaders.value.length) {
    cleanupStatus.value = 'warning'
    cleanupMessage.value = '请先选择下载器'
    return
  }
  cleanupScanning.value = true
  try {
    const response = await postJsonApi('tag_cleanup_scan', { downloaders: cleanupDownloaders.value })
    if (!owns()) return
    cleanupScan.value = response || null
    resetCleanupSelection(response?.downloaders || [])
    const errorCount = response?.errors?.length || 0
    const skippedCount = response?.skipped?.length || 0
    cleanupStatus.value = response?.code === 0
      ? (errorCount ? 'warning' : 'success')
      : (response?.code === 2 ? 'warning' : 'error')
    cleanupMessage.value = response?.code === 0
      ? `扫描完成 · 自动清理 ${response?.auto_removed?.length || 0} 个临时标签 · ${skippedCount} 项无需处理`
      : (response?.msg || '扫描失败')
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    cleanupStatus.value = 'error'
    cleanupMessage.value = error?.message || '扫描失败'
  } finally {
    if (owns()) cleanupScanning.value = false
  }
}

function previewCleanupTags() {
  if (!cleanupRemovals.value.length) {
    cleanupStatus.value = 'warning'
    cleanupMessage.value = '没有需要清理的标签'
    return
  }
  cleanupDialog.value = true
}

async function executeCleanupTags() {
  if (!canManage.value || cleanupExecuting.value || !cleanupDialog.value || !cleanupRemovals.value.length) return
  const owns = configRequestScope()
  cleanupExecuting.value = true
  try {
    const response = await postJsonApi('tag_cleanup_execute', { removals: cleanupRemovals.value })
    if (!owns()) return
    cleanupDialog.value = false
    await scanCleanupTags()
    if (!owns()) return
    cleanupStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error')
    cleanupMessage.value = response?.msg || '清理完成'
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    cleanupStatus.value = 'error'
    cleanupMessage.value = error?.message || '清理失败'
  } finally {
    if (owns()) cleanupExecuting.value = false
  }
}

function tagCompletionSelectionKey(downloader, kind, tag) {
  return `${downloader}\u0000${kind}\u0000${tag}`
}

function resetCompletionSelection(groups) {
  Object.keys(completionKeep).forEach(key => delete completionKeep[key])
  for (const group of groups || []) {
    for (const item of group.tags || []) {
      completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)] = true
    }
  }
}

function setAllCompletionTags(selected) {
  for (const group of completionGroups.value) {
    for (const item of group.tags || []) {
      completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)] = selected
    }
  }
}

function completionKindMeta(kind) {
  return {
    official: { label: '官种', color: 'warning' },
    site: { label: '站点', color: 'primary' },
    transfer: { label: '转种', color: 'success' },
    iyuu: { label: 'IYUU 辅种', color: 'info' },
  }[kind] || { label: '其他', color: 'default' }
}

function completionRequestId() {
  return globalThis.crypto?.randomUUID?.()
    || `tag-completion-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function completionTaskIsActive(task) {
  return ['queued', 'running', 'cancelling'].includes(task?.status)
}

function completionTaskText(task) {
  const progress = task?.total ? ` ${task.current}/${task.total}` : ''
  return `${task?.phase || '后台任务运行中'}${progress}`
}

function waitForCompletionDelay() {
  return new Promise(resolve => setTimeout(resolve, 800))
}

async function pollTagCompletionTask(task, owns) {
  let current = task
  let statusFailures = 0
  while (completionTaskIsActive(current)) {
    if (!owns()) return null
    completionTask.value = current
    completionMessage.value = completionTaskText(current)
    try {
      current = await getApi('tag_completion_task', {
        params: { task_id: current.task_id },
        feedback: 'silent',
      })
      statusFailures = 0
    } catch (error) {
      if (isApiRequestCancellation(error)) return null
      statusFailures += 1
      if (statusFailures >= 5) {
        const unavailable = new Error('任务仍在后台运行，但状态接口暂时不可用；刷新页面可继续查询，请勿重复提交。')
        unavailable.tagCompletionUnknown = true
        throw unavailable
      }
    }
    if (!owns()) return null
    if (!current?.found) throw new Error('任务状态已失效；请先重新扫描核对，不要直接重复确认。')
    completionTask.value = current
    if (completionTaskIsActive(current)) {
      completionMessage.value = completionTaskText(current)
      await waitForCompletionDelay()
    }
  }
  return current
}

async function submitAndWaitTagCompletionTask(path, payload, requestId, owns, onAccepted = null) {
  let accepted
  try {
    accepted = await postJsonApi(path, payload, { feedback: 'silent' })
  } catch (error) {
    if (isApiRequestCancellation(error)) throw error
    if (Number(error?.response?.status || error?.status) !== 504) throw error
    try {
      accepted = await getApi('tag_completion_task', {
        params: { request_id: requestId },
        feedback: 'silent',
      })
    } catch (statusError) {
      if (isApiRequestCancellation(statusError)) throw statusError
      accepted = null
    }
    if (!accepted?.found) accepted = await postJsonApi(path, payload, { feedback: 'silent' })
  }
  if (!owns()) return null
  if (accepted?.code !== 0 || !accepted?.task_id) {
    throw new Error(accepted?.msg || '后台任务未能提交')
  }
  onAccepted?.()
  return pollTagCompletionTask(accepted, owns)
}

async function readTagCompletionResult(taskId, owns) {
  let offset = 0
  let merged = null
  while (true) {
    const response = await getApi('tag_completion_result', {
      params: { task_id: taskId, offset, limit: 200 },
      feedback: 'silent',
    })
    if (!owns()) return null
    if (response?.code !== 0 || !response?.result) {
      throw new Error(response?.msg || '任务已结束，但结果暂不可读取')
    }
    const page = response.result
    if (!merged) {
      merged = page
    } else if (Array.isArray(page.downloaders)) {
      const downloaders = new Map((merged.downloaders || []).map(item => [item.name, item]))
      for (const downloader of page.downloaders) {
        let target = downloaders.get(downloader.name)
        if (!target) {
          target = { ...downloader, tags: [] }
          downloaders.set(downloader.name, target)
          merged.downloaders.push(target)
        }
        const tags = new Map((target.tags || []).map(item => [`${item.kind}\u0000${item.tag}`, item]))
        for (const tag of downloader.tags || []) {
          const key = `${tag.kind}\u0000${tag.tag}`
          let targetTag = tags.get(key)
          if (!targetTag) {
            targetTag = { ...tag, hashes: [] }
            tags.set(key, targetTag)
            target.tags.push(targetTag)
          }
          targetTag.hashes.push(...(tag.hashes || []))
        }
      }
    } else {
      for (const key of ['added', 'skipped', 'failed']) {
        if (Array.isArray(page[key])) merged[key] = [...(merged[key] || []), ...page[key]]
      }
    }
    if (response.complete !== false) return merged
    const nextOffset = Number(response.next_offset)
    if (!Number.isFinite(nextOffset) || nextOffset <= offset) {
      throw new Error('任务结果分页游标无效，请重新扫描')
    }
    offset = nextOffset
  }
}

async function applyTagCompletionTaskResult(task, owns) {
  if (!task || !owns()) return
  if (task.operation === 'scan' && ['completed', 'partial'].includes(task.status)) {
    const result = await readTagCompletionResult(task.task_id, owns)
    if (!owns()) return
    completionScan.value = { ...result, task_id: task.task_id }
    resetCompletionSelection(result?.downloaders || [])
    completionStatus.value = result?.code === 0 ? (result?.errors?.length ? 'warning' : 'success') : 'error'
    completionMessage.value = result?.msg || '扫描完成'
    return
  }
  if (task.operation === 'execute' && ['completed', 'partial'].includes(task.status)) {
    const result = await readTagCompletionResult(task.task_id, owns)
    if (!owns()) return
    completionDialog.value = false
    completionScan.value = null
    resetCompletionSelection([])
    completionStatus.value = task.status === 'completed' ? 'success' : 'warning'
    completionMessage.value = `${result?.msg || task.message || '补全完成'}。请重新扫描核对剩余标签。`
    return
  }
  if (['cancelled', 'interrupted'].includes(task.status)) {
    completionScan.value = null
    resetCompletionSelection([])
    completionStatus.value = 'warning'
    completionMessage.value = `${task.message || '任务已停止'}；请重新扫描核对，不要直接重放旧任务。`
    return
  }
  if (task.status === 'failed') {
    completionScan.value = null
    completionStatus.value = 'error'
    completionMessage.value = task.message || '标签补全任务失败'
  }
}

async function restoreTagCompletionTask() {
  const owns = configRequestScope()
  try {
    const task = await getApi('tag_completion_task', { feedback: 'silent' })
    if (!owns() || !task?.found) return
    completionTask.value = task
    if (completionTaskIsActive(task)) {
      completionScanning.value = task.operation === 'scan'
      completionExecuting.value = task.operation === 'execute'
      const completed = await pollTagCompletionTask(task, owns)
      if (completed) await applyTagCompletionTaskResult(completed, owns)
    } else {
      await applyTagCompletionTaskResult(task, owns)
    }
  } catch (error) {
    if (isApiRequestCancellation(error) || !owns()) return
    completionStatus.value = 'warning'
    completionMessage.value = error?.message || '无法恢复标签补全任务状态'
  } finally {
    if (owns()) {
      completionScanning.value = false
      completionExecuting.value = false
    }
  }
}

async function scanTagCompletion() {
  const owns = configRequestScope()
  completionMessage.value = ''
  if (!completionDownloaders.value.length) {
    completionStatus.value = 'warning'
    completionMessage.value = '请先选择下载器'
    return
  }
  completionDialog.value = false
  completionScan.value = null
  resetCompletionSelection([])
  completionTask.value = null
  completionScanning.value = true
  const requestId = completionRequestId()
  try {
    const task = await submitAndWaitTagCompletionTask(
      'tag_completion_scan',
      { request_id: requestId, downloaders: completionDownloaders.value },
      requestId,
      owns,
    )
    if (!owns()) return
    await applyTagCompletionTaskResult(task, owns)
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    if (error?.tagCompletionUnknown || Number(error?.response?.status || error?.status) === 504) {
      completionTask.value = { status: 'unknown' }
      completionStatus.value = 'warning'
      completionMessage.value = '扫描任务状态暂不可确定；刷新页面可恢复查询。扫描只读，不会写入标签。'
    } else {
      completionStatus.value = 'error'
      completionMessage.value = error?.message || '扫描失败'
    }
  } finally {
    if (owns()) completionScanning.value = false
  }
}

function previewTagCompletion() {
  if (!completionRepairs.value.length) {
    completionStatus.value = 'warning'
    completionMessage.value = '没有待补全的标签'
    return
  }
  completionDialog.value = true
}

async function executeTagCompletion() {
  if (!canManage.value || completionExecuting.value || !completionDialog.value || completionTask.value?.status === 'unknown') return
  const owns = configRequestScope()
  const requestId = completionRequestId()
  completionTask.value = null
  completionExecuting.value = true
  try {
    const task = await submitAndWaitTagCompletionTask(
      'tag_completion_execute',
      {
        request_id: requestId,
        scan_task_id: completionScan.value?.task_id || '',
        repairs: completionSelections.value,
      },
      requestId,
      owns,
      () => { completionDialog.value = false },
    )
    if (!owns()) return
    await applyTagCompletionTaskResult(task, owns)
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    if (error?.tagCompletionUnknown || Number(error?.response?.status || error?.status) === 504) {
      completionDialog.value = false
      completionTask.value = { status: 'unknown' }
      completionStatus.value = 'warning'
      completionMessage.value = '补全任务状态暂不可读取；刷新页面可继续查询。请勿重复提交，先核对任务结果。'
    } else {
      completionStatus.value = 'error'
      completionMessage.value = error?.message || '补全失败'
    }
  } finally {
    if (owns()) completionExecuting.value = false
  }
}

async function cancelTagCompletionTask() {
  const taskId = completionTask.value?.task_id
  const owns = configRequestScope()
  if (!taskId) return
  try {
    const response = await postJsonApi('tag_completion_cancel', { task_id: taskId }, { feedback: 'silent' })
    if (!owns() || response?.code !== 0) return
    completionTask.value = response
    completionMessage.value = response.msg || '正在停止标签补全任务'
  } catch (error) {
    if (isApiRequestCancellation(error) || !owns()) return
    completionStatus.value = 'warning'
    completionMessage.value = error?.message || '停止任务失败；请刷新状态后再操作'
  }
}

onMounted(() => { void restoreTagCompletionTask() })


watch(() => [props.draftRevision, props.pluginId, props.api], () => {
  cleanupScanning.value = false
  cleanupExecuting.value = false
  cleanupDialog.value = false
  cleanupScan.value = null
  cleanupMessage.value = ''
  completionScanning.value = false
  completionExecuting.value = false
  completionTask.value = null
  completionDialog.value = false
  completionScan.value = null
  completionMessage.value = ''
  resetCleanupSelection([])
  resetCompletionSelection([])
  void restoreTagCompletionTask()
}, { flush: 'sync' })
const busy = computed(() => cleanupScanning.value || cleanupExecuting.value || completionScanning.value || completionExecuting.value)
function handleBack() {
  if (busy.value) return false
  for (const dialog of [completionDialog, cleanupDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
defineExpose({ busy, handleBack, refresh: restoreTagCompletionTask })
</script>
<template>
  <div class="dm-config-pane">
            <!-- ═══ 站点标签 · Tracker 映射 ═══ -->
            <div v-if="activeSub === 'tag_basic'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
              <div class="dm-section-heading"><div class="dm-section-title">基础设置</div>
                  <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="标签映射语法" aria-label="标签映射语法">?</VBtn></template>
                    <VCard class="dm-help-content pa-3" max-width="420">Tracker 每行一条：tracker 域名 -&gt; 站点域名。官种每行一站：MP 站名:制作组|制作组；官种按完整制作组后缀识别。</VCard>
                  </VMenu>
                </div>
              </div>
              <div class="dm-switch-group"><div class="dm-switch-row"><span :id="`${controlId}-tag`">启用站点标签</span><VSwitch :disabled="!canManage" v-model="form.tag_enabled" :aria-labelledby="`${controlId}-tag`" color="success" density="compact" inset hide-details /></div></div>
              <VRow class="dm-form-grid dm-form-grid--single-number">
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.tag_siteprefix" label="站点标签前缀" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <VRow class="mt-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextarea :disabled="!canManage" v-model="form.tag_tracker_mappings_str" label="Tracker 映射" placeholder="每行一条：tracker 域名 -> 站点域名" density="compact" variant="outlined" hide-details rows="4" />
                </VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">官种标签设置</div></div>
              <div class="dm-switch-group"><div class="dm-switch-row"><span :id="`${controlId}-official`">启用官种标签</span><VSwitch :disabled="!canManage" v-model="form.tag_official_enabled" :aria-labelledby="`${controlId}-official`" color="success" density="compact" inset hide-details /></div></div>
              <VRow class="dm-form-grid dm-form-grid--single-number">
                <VCol cols="12" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.tag_official_prefix" label="官种标签前缀" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <VRow class="mt-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextarea :disabled="!canManage" v-model="form.tag_official_mappings" label="官种映射" placeholder="每行一站：MP 站名:制作组|制作组" density="compact" variant="outlined" hide-details rows="4" />
                </VCol>
              </VRow>
            </div>

            <!-- ═══ 站点标签 · 补全标签 ═══ -->
            <div v-if="activeSub === 'tag_repair'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">补全标签</div></div>
              <div class="dm-cleanup-toolbar">
                <VSelect :disabled="!canManage" v-model="completionDownloaders" label="下载器" density="compact" variant="outlined" hide-details
                  :items="tagCompletionDownloaderItems" multiple clearable class="dm-cleanup-select dm-multiselect">
                  <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="completionDownloaders.length" /></template>
                </VSelect>
                <div :class="{ 'dm-action-pair': completionTask?.can_cancel }" role="group" aria-label="标签补全任务操作">
                <VBtn size="small" color="primary" variant="tonal" prepend-icon="mdi-radar" :loading="completionScanning"
                  :disabled="!canManage || !completionDownloaders.length || completionScanning || completionExecuting || completionTask?.status === 'unknown'"
                  title="扫描当前下载器中待补全的标签" @click="scanTagCompletion">扫描标签</VBtn>
                <VBtn v-if="completionTask?.can_cancel" size="small" color="warning" variant="tonal" prepend-icon="mdi-stop-circle-outline"
                  :disabled="!canManage" @click="cancelTagCompletionTask">停止任务</VBtn>
                </div>
              </div>

              <VProgressLinear v-if="completionScanning || completionExecuting" :model-value="completionTask?.progress || 0"
                color="primary" height="4" rounded class="mt-3" />

              <VAlert v-if="completionMessage" :type="completionStatus" variant="tonal" density="compact" closable class="mt-3"
                @click:close="completionMessage = ''">{{ completionMessage }}</VAlert>

              <div v-if="completionScan" class="dm-cleanup-results mt-4">
                <div class="dm-cleanup-summary">
                  <div>
                    <div class="text-subtitle-2">扫描结果</div>
                    <div class="text-caption text-medium-emphasis">
                      {{ completionGroups.length }} 个下载器 · 待补 {{ completionRepairAssociations }} 条标签关联
                    </div>
                  </div>
                  <div class="dm-action-pair" role="group" aria-label="补全标签选择操作">
                    <VBtn size="small" variant="text" prepend-icon="mdi-check-all" @click="setAllCompletionTags(true)">全部选择</VBtn>
                    <VBtn size="small" variant="text" color="warning" prepend-icon="mdi-checkbox-blank-outline"
                      @click="setAllCompletionTags(false)">取消全选</VBtn>
                  </div>
                </div>

                <VAlert v-for="item in completionScan.errors || []" :key="`${item.downloader}-${item.message}`"
                  type="warning" variant="tonal" density="compact" class="mb-2">
                  {{ item.downloader }} · {{ item.message }}
                </VAlert>

                <div v-for="group in completionGroups" :key="group.name" class="dm-tag-group">
                  <div class="dm-tag-group-head">
                    <div class="d-flex align-center ga-2 min-w-0">
                      <VIcon icon="mdi-download-network-outline" size="19" class="text-medium-emphasis" />
                      <strong class="text-body-2">{{ group.name }}</strong>
                    </div>
                    <span class="text-caption text-medium-emphasis">
                      {{ group.task_count }} 个任务 · {{ group.missing_count }} 条待补
                      <template v-if="group.unmatched_tracker_count"> · {{ group.unmatched_tracker_count }} 个 tracker 未识别</template>
                    </span>
                  </div>

                  <div v-if="!group.tags.length" class="dm-cleanup-empty">
                    <VIcon icon="mdi-tag-check-outline" size="28" color="success" />
                    <span>没有可恢复的缺失标签</span>
                  </div>
                  <div v-else class="dm-tag-list">
                    <label v-for="item in group.tags" :key="`${group.name}-${item.kind}-${item.tag}`" class="dm-tag-row">
                      <VCheckboxBtn :disabled="!canManage" v-model="completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)]" color="success" />
                      <div class="dm-tag-content">
                        <div class="dm-tag-line">
                          <span class="dm-tag-name" :title="item.tag">{{ item.tag }}</span>
                          <VChip size="x-small" variant="tonal" :color="completionKindMeta(item.kind).color">
                            {{ completionKindMeta(item.kind).label }}
                          </VChip>
                          <span class="text-caption text-medium-emphasis">{{ item.count }} 个任务</span>
                        </div>
                        <div class="dm-tag-samples" :title="(item.samples || []).join(' · ')">{{ (item.samples || []).join(' · ') }}</div>
                      </div>
                    </label>
                  </div>
                </div>

                <div class="dm-cleanup-actions">
                  <div class="text-caption text-medium-emphasis">
                    已选 {{ completionRepairs.length }} 个标签组 · {{ completionRepairAssociations }} 条任务关联
                  </div>
                  <VBtn color="primary" variant="tonal" prepend-icon="mdi-eye-outline"
                    :disabled="!canManage || !completionRepairs.length" @click="previewTagCompletion">预览补全</VBtn>
                </div>
              </div>
            </div>

            <!-- ═══ 站点标签 · 标签清理 ═══ -->
            <div v-if="activeSub === 'tag_advanced'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">手动清理标签</div></div>
              <p class="text-caption text-medium-emphasis mb-3">扫描会自动清理本插件已失效的临时状态标签，使用中的临时标签保留；其余标签勾选后才进入待清理集合。</p>
              <div class="dm-cleanup-toolbar">
                <VSelect :disabled="!canManage" v-model="cleanupDownloaders" label="下载器" density="compact" variant="outlined" hide-details
                  :items="tagCleanupDownloaderItems" multiple clearable class="dm-cleanup-select dm-multiselect">
                  <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="cleanupDownloaders.length" /></template>
                </VSelect>
                <VBtn size="small" color="primary" variant="tonal" prepend-icon="mdi-radar" :loading="cleanupScanning"
                  :disabled="!canManage || !cleanupDownloaders.length || cleanupExecuting" @click="scanCleanupTags">扫描并清理临时标签</VBtn>
              </div>

              <VAlert v-if="cleanupMessage" :type="cleanupStatus" variant="tonal" density="compact" closable class="mt-3"
                @click:close="cleanupMessage = ''">{{ cleanupMessage }}</VAlert>

              <div v-if="cleanupScan" class="dm-cleanup-results mt-4">
                <div class="dm-cleanup-summary">
                  <div>
                    <div class="text-subtitle-2">扫描结果</div>
                    <div class="text-caption text-medium-emphasis">
                      {{ cleanupGroups.length }} 个下载器 · 自动清理 {{ cleanupAutoRemovedCount }} 个临时标签
                    </div>
                  </div>
                  <div class="dm-action-pair" role="group" aria-label="清理标签选择操作">
                    <VBtn :disabled="!canManage" size="small" variant="text" prepend-icon="mdi-check-all" @click="setAllCleanupTags(true)">全选待清理</VBtn>
                    <VBtn :disabled="!canManage" size="small" variant="text" prepend-icon="mdi-checkbox-blank-outline"
                      @click="setAllCleanupTags(false)">取消全选</VBtn>
                  </div>
                </div>

                <VAlert v-for="item in cleanupScan.errors || []" :key="`${item.downloader}-${item.message}`"
                  type="warning" variant="tonal" density="compact" class="mb-2">
                  {{ item.downloader }} · {{ item.message }}
                </VAlert>

                <div v-for="group in cleanupGroups" :key="group.name" class="dm-tag-group">
                  <div class="dm-tag-group-head">
                    <div class="d-flex align-center ga-2 min-w-0">
                      <VIcon icon="mdi-download-network-outline" size="19" class="text-medium-emphasis" />
                      <strong class="text-body-2">{{ group.name }}</strong>
                    </div>
                    <span class="text-caption text-medium-emphasis">{{ group.task_count }} 个任务 · {{ group.tags.length }} 个标签</span>
                  </div>

                  <div v-if="!group.tags.length" class="dm-cleanup-empty">
                    <VIcon icon="mdi-tag-check-outline" size="28" color="success" />
                    <span>没有待选择标签</span>
                  </div>
                  <div v-else class="dm-tag-list">
                    <label v-for="item in group.tags" :key="`${group.name}-${item.tag}`" class="dm-tag-row">
                      <VCheckboxBtn :disabled="!canManage" v-model="cleanupSelected[tagSelectionKey(group.name, item.tag)]" color="warning" />
                      <div class="dm-tag-content">
                        <div class="dm-tag-line">
                          <span class="dm-tag-name" :title="item.tag">{{ item.tag }}</span>
                          <VChip size="x-small" variant="tonal" :color="cleanupKindMeta(item.kind).color">
                            {{ cleanupKindMeta(item.kind).label }}
                          </VChip>
                          <span class="text-caption text-medium-emphasis">{{ item.count }} 个任务</span>
                        </div>
                        <div class="dm-tag-samples" :title="(item.samples || []).join(' · ')">{{ (item.samples || []).join(' · ') }}</div>
                      </div>
                    </label>
                  </div>
                </div>

                <div class="dm-cleanup-actions">
                  <div class="text-caption text-medium-emphasis">
                    待清理 {{ cleanupRemovals.length }} 个标签 · {{ cleanupRemovalAssociations }} 条任务关联
                  </div>
                  <VBtn color="warning" variant="tonal" prepend-icon="mdi-eye-outline"
                    :disabled="!canManage || !cleanupRemovals.length" @click="previewCleanupTags">预览清理</VBtn>
                </div>
              </div>
            </div>

    <VDialog v-model="cleanupDialog" max-width="620" scrollable :persistent="cleanupExecuting">
      <VCard class="dm-ui">
        <VCardItem>
          <template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="cleanupExecuting" @click="cleanupDialog = false" /></template>
          <template #prepend>
            <VAvatar color="warning" variant="tonal" size="40" rounded="lg"><VIcon icon="mdi-tag-remove-outline" /></VAvatar>
          </template>
          <VCardTitle class="dm-dialog-title">确认标签清理</VCardTitle>
          <VCardSubtitle>{{ cleanupRemovals.length }} 个标签 · {{ cleanupRemovalAssociations }} 条任务关联</VCardSubtitle>
        </VCardItem>
        <VDivider />
        <VCardText class="dm-dialog-body pa-0">
        <VList density="compact" class="dm-cleanup-preview-list">
          <VListItem v-for="item in cleanupRemovals" :key="`${item.downloader}-${item.tag}`">
            <template #prepend><VIcon icon="mdi-tag-outline" size="18" /></template>
            <VListItemTitle>{{ item.tag }}</VListItemTitle>
            <VListItemSubtitle>{{ item.downloader }} · {{ item.hashes.length }} 个任务</VListItemSubtitle>
          </VListItem>
        </VList>
        </VCardText>
        <VDivider />
        <VCardActions class="dm-dialog-actions">
          <VSpacer />
          <VBtn variant="text" :disabled="cleanupExecuting" @click="cleanupDialog = false">取消</VBtn>
          <VBtn :disabled="!canManage || !cleanupRemovals.length" color="error" variant="flat" prepend-icon="mdi-tag-remove-outline" :loading="cleanupExecuting"
            @click="executeCleanupTags">确认清理</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="completionDialog" max-width="680" scrollable :persistent="completionExecuting">
      <VCard class="dm-ui">
        <VCardItem>
          <template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭" :disabled="completionExecuting" @click="completionDialog = false" /></template>
          <template #prepend>
            <VAvatar color="primary" variant="tonal" size="40" rounded="lg"><VIcon icon="mdi-tag-plus-outline" /></VAvatar>
          </template>
          <VCardTitle class="dm-dialog-title">确认补全标签</VCardTitle>
          <VCardSubtitle>{{ completionRepairAssociations }} 条任务标签关联</VCardSubtitle>
        </VCardItem>
        <VDivider />
        <VCardText class="dm-dialog-body pa-0">
          <div class="pa-4">执行时会重新核验。选中的官种标签将替换该种子的转种或辅种角色标签，其余标签保留；不改名、不转移、不删除种子。</div>
        <VList density="compact" class="dm-cleanup-preview-list">
          <VListItem v-for="item in completionRepairs" :key="`${item.downloader}-${item.kind}-${item.tag}`">
            <template #prepend><VIcon icon="mdi-tag-outline" size="18" /></template>
            <VListItemTitle>
              {{ item.tag }} <VChip size="x-small" variant="tonal" :color="completionKindMeta(item.kind).color">{{ completionKindMeta(item.kind).label }}</VChip>
            </VListItemTitle>
            <VListItemSubtitle>{{ item.downloader }} · {{ item.hashes.length }} 个任务</VListItemSubtitle>
          </VListItem>
        </VList>
        </VCardText>
        <VDivider />
        <VCardActions class="dm-dialog-actions">
          <VSpacer />
          <VBtn variant="text" :disabled="completionExecuting" @click="completionDialog = false">取消</VBtn>
          <VBtn :disabled="!canManage || completionExecuting || completionTask?.status === 'unknown'" color="primary" variant="flat" prepend-icon="mdi-tag-plus-outline" :loading="completionExecuting"
            @click="executeTagCompletion">确认补全</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

  </div>
</template>
