<script setup>
import { computed, ref, watch, toRefs, useId } from 'vue'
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
const monitorResetting = ref('')
const monitorMessage = ref('')
const monitorMessageStatus = ref('info')
const monitorDownloaderItems = computed(() => downloaderItems.value.filter(item => ['qbittorrent', 'transmission'].includes(item.type)))
const speedMonitor = computed(() => overview.value?.speed_monitor || {})
const speedBaselines = computed(() => speedMonitor.value.baselines || [])
const speedThresholdSuggestions = computed(() => {
  const configured = new Set(form.value.speed_monitor_downloaders || [])
  const selected = speedBaselines.value.filter(
    item => configured.has(item.downloader_id) && item.threshold_suggestion?.ready,
  )
  const tolerance = selected
    .map(item => Number(item.threshold_suggestion.tolerance || 0))
    .filter(value => value > 0)
  const grace = selected
    .map(item => Number(item.threshold_suggestion.grace_minutes || 0))
    .filter(value => value > 0)
  return {
    tolerance: tolerance.length ? Math.max(...tolerance) : null,
    grace_minutes: grace.length ? Math.max(...grace) : null,
  }
})
const speedThresholdSuggestionRows = computed(() => {
  const suggestions = speedThresholdSuggestions.value
  const rows = [
    {
      key: 'speed_monitor_min_samples',
      label: '可信样本门槛',
      currentValue: Number(form.value.speed_monitor_min_samples || 0),
      suggestedValue: 5,
      format: value => `${value} 条`,
    },
    {
      key: 'speed_monitor_grace_minutes',
      label: '启动宽限',
      currentValue: Number(form.value.speed_monitor_grace_minutes || 0),
      suggestedValue: suggestions.grace_minutes,
      format: value => `${value} 分钟`,
    },
    {
      key: 'speed_monitor_tolerance',
      label: '时长倍数',
      currentValue: Number(form.value.speed_monitor_tolerance || 0),
      suggestedValue: suggestions.tolerance,
      format: value => `${Number(value).toFixed(1)} 倍`,
    },
    {
      key: 'speed_monitor_consecutive_abnormal_samples',
      label: '连续异常次数',
      currentValue: Number(form.value.speed_monitor_consecutive_abnormal_samples || 0),
      suggestedValue: 2,
      format: value => `${value} 次`,
    },
    {
      key: 'speed_monitor_interval_seconds',
      label: '扫描间隔',
      currentValue: Number(form.value.speed_monitor_interval_seconds || 0),
      suggestedValue: 30,
      format: value => `${value} 秒`,
    },
  ]
  return rows.map(row => ({
    ...row,
    current: row.format(row.currentValue),
    suggested: row.suggestedValue == null ? '—' : row.format(row.suggestedValue),
    available: row.suggestedValue != null && row.currentValue !== row.suggestedValue,
  }))
})
function applySpeedThresholdSuggestion(row) {
  if (!canManage.value) return
  if (!row?.available) return
  form.value[row.key] = row.suggestedValue
}
function applyAllSpeedThresholdSuggestions() {
  if (!canManage.value) return
  speedThresholdSuggestionRows.value
    .filter(row => row.available)
    .forEach(applySpeedThresholdSuggestion)
}
const speedMonitorStatus = computed(() => {
  const status = speedMonitor.value.service_status
  return {
    disabled: { label: '未启用', color: 'default' },
    idle: { label: '空闲', color: 'primary' },
    running: { label: '监控中', color: 'success' },
    error: { label: '状态异常', color: 'error' },
  }[status] || { label: '空闲', color: 'primary' }
})
const monitorModeItems = [
  { title: '自动稳健基准', value: 'auto' },
  { title: '手动最低速度', value: 'manual' },
]
function formatSpeed(value) {
  const speed = Number(value || 0)
  if (!speed) return '未建立'
  if (speed >= 1024 * 1024) return `${(speed / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(speed / 1024).toFixed(1)} KiB/s`
}

function speedMiB(mapping, downloaderId) {
  const speed = Number(mapping?.[downloaderId] || 0)
  return speed > 0 ? Number((speed / 1024 / 1024).toFixed(3)) : null
}

function setSpeedMiB(field, downloaderId, value) {
  if (!canManage.value) return
  const mapping = { ...(form.value[field] || {}) }
  const speed = Number(value)
  if (Number.isFinite(speed) && speed > 0 && speed <= 102400) {
    mapping[downloaderId] = speed * 1024 * 1024
  } else {
    delete mapping[downloaderId]
  }
  form.value[field] = mapping
}

async function refreshMonitorStatus() {
  if (monitorResetting.value) return
  const owns = configRequestScope()
  monitorResetting.value = 'refresh'
  monitorMessage.value = ''
  try {
    await refreshOverview()
  } catch (error) {
    if (owns() && !isApiRequestCancellation(error)) {
      monitorMessageStatus.value = 'error'
      monitorMessage.value = error?.message || '刷新失败'
    }
  } finally {
    if (owns()) monitorResetting.value = ''
  }
}

async function resetMonitorBaseline(downloaderId) {
  const owns = configRequestScope()
  monitorResetting.value = downloaderId
  monitorMessage.value = ''
  try {
    const response = await postJsonApi('reset_speed_monitor_baseline', { downloader_id: downloaderId })
    if (!owns()) return
    monitorMessageStatus.value = response?.code === 0 ? 'success' : 'error'
    monitorMessage.value = response?.msg || (response?.code === 0 ? '速度基准已重置' : '重置失败')
    if (response?.code === 0) await refreshOverview()
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    monitorMessageStatus.value = 'error'
    monitorMessage.value = error?.message || '重置失败'
  } finally {
    if (owns()) monitorResetting.value = ''
  }
}


watch(() => [props.draftRevision, props.pluginId, props.api], () => { monitorResetting.value = ''; monitorMessage.value = '' }, { flush: 'sync' })
defineExpose({ refresh: refreshMonitorStatus })
</script>
<template>
  <div class="dm-config-pane">
            <!-- ═══ 速度监控 · 基础设置 ═══ -->
            <div v-if="activeSub === 'monitor_basic'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
                <div class="dm-section-title">基础设置</div>
              </div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-monitor`">启用速度监控</span><VSwitch :disabled="!canManage" v-model="form.speed_monitor_enabled" :aria-labelledby="`${controlId}-monitor`" color="success" density="compact" inset hide-details /></div>
                <div class="dm-switch-row"><span :id="`${controlId}-monitor-notify`">发送结果通知</span><VSwitch :disabled="!canManage" v-model="form.speed_monitor_notify" :aria-labelledby="`${controlId}-monitor-notify`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="dm-form-grid" data-monitor-basic-grid>
                <VCol cols="12" md="6" class="dm-form-field">
                  <VSelect :disabled="!canManage" v-model="form.speed_monitor_downloaders" label="监控下载器" density="compact" variant="outlined"
                    :items="monitorDownloaderItems" multiple clearable hide-details class="dm-multiselect">
                    <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="form.speed_monitor_downloaders.length" /></template>
                  </VSelect>
                </VCol>
                <VCol cols="12" md="6" class="dm-form-field">
                  <VSelect :disabled="!canManage" v-model="form.speed_monitor_mode" label="基准模式" density="compact" variant="outlined" hide-details
                    :items="monitorModeItems" />
                </VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">每下载器速度</div></div>
              <VAlert v-if="!form.speed_monitor_downloaders?.length" type="warning" variant="tonal" density="compact">
                尚未选择监控下载器。
              </VAlert>
              <div v-else class="dm-monitor-speed-list">
                <div v-for="downloaderId in form.speed_monitor_downloaders" :key="downloaderId" class="dm-monitor-speed-row">
                  <div class="dm-monitor-speed-name"><VIcon icon="mdi-download-network-outline" size="18" />{{ downloaderId }}</div>
                  <VTextField :disabled="!canManage" v-if="form.speed_monitor_mode === 'manual'"
                    :model-value="speedMiB(form.speed_monitor_manual_speed_bps, downloaderId)"
                    @update:model-value="setSpeedMiB('speed_monitor_manual_speed_bps', downloaderId, $event)"
                    label="最低速度" suffix="MiB/s" type="number" min="0.01" max="102400" step="0.1" required
                    density="compact" variant="outlined" placeholder="0.01–102400，必填" hide-details />
                  <VTextField :disabled="!canManage" v-else
                    :model-value="speedMiB(form.speed_monitor_floor_speed_bps, downloaderId)"
                    @update:model-value="setSpeedMiB('speed_monitor_floor_speed_bps', downloaderId, $event)"
                    label="保护下限" suffix="MiB/s" type="number" min="0.01" max="102400" step="0.1" clearable
                    density="compact" variant="outlined" placeholder="可留空，与自动基准取较大值" hide-details />
                </div>
              </div>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">运行调度</div></div>
              <VRow class="dm-form-grid dm-form-grid--single-number">
                <VCol cols="12" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.speed_monitor_interval_seconds" label="扫描间隔" suffix="秒" type="number" min="10" max="300"
                    density="compact" variant="outlined" placeholder="10–300，默认 30" hide-details />
                </VCol>
              </VRow>
            </div>

            <!-- ═══ 速度监控 · 阈值策略 ═══ -->
            <div v-if="activeSub === 'monitor_filter'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">任务范围</div></div>
              <VRow class="mb-3 dm-form-grid dm-form-grid--one"><VCol cols="12" class="dm-form-field"><VTextField :disabled="!canManage" v-model="form.speed_monitor_exclude_categories" label="排除分类关键词" placeholder="逗号分隔" density="compact" variant="outlined" clearable hide-details /></VCol></VRow>
              <div class="dm-form-section-heading"><div class="dm-section-title">采样与判定</div></div>
              <VRow class="dm-form-grid dm-form-grid--four">
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.speed_monitor_min_samples" label="可信样本门槛" type="number" min="1" max="100"
                    density="compact" variant="outlined" placeholder="1–100，默认 5" hide-details />
                </VCol>
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.speed_monitor_grace_minutes" label="启动宽限" suffix="分钟" type="number" min="0" max="1440"
                    density="compact" variant="outlined" placeholder="0–1440" hide-details />
                </VCol>
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.speed_monitor_tolerance" label="时长倍数" suffix="倍" type="number" min="1.01" step="0.1"
                    density="compact" variant="outlined" placeholder="大于 1" hide-details />
                </VCol>
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.speed_monitor_consecutive_abnormal_samples" label="连续异常次数" type="number" min="1" max="10"
                    density="compact" variant="outlined" placeholder="1–10" hide-details />
                </VCol>
              </VRow>

              <section class="mt-3 dm-threshold-suggestion">
                <div class="dm-threshold-suggestion-head">
                  <div class="dm-threshold-suggestion-title">样本建议</div>
                  <VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-check-all"
                    :disabled="!canManage || !speedThresholdSuggestionRows.some(row => row.available)"
                    title="应用全部可用建议" @click="applyAllSpeedThresholdSuggestions">批量采用</VBtn>
                </div>
                <div class="dm-threshold-suggestion-list">
                  <div v-for="row in speedThresholdSuggestionRows" :key="row.label" class="dm-threshold-suggestion-row">
                    <span class="dm-threshold-suggestion-label">{{ row.label }}</span>
                    <span class="dm-threshold-suggestion-current">当前值 {{ row.current }}</span>
                    <strong class="dm-threshold-suggestion-suggested">建议值 {{ row.suggested }}</strong>
                    <VBtn size="small" variant="text" color="primary" prepend-icon="mdi-check-circle-outline"
                      class="dm-threshold-suggestion-action" :disabled="!canManage || !row.available"
                      @click="applySpeedThresholdSuggestion(row)">采用建议</VBtn>
                  </div>
                </div>
              </section>

            </div>

            <!-- ═══ 速度监控 · 运行状态 ═══ -->
            <div v-if="activeSub === 'monitor_status'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
                <div class="dm-section-title">运行状态</div>
                <VBtn size="small" variant="text" prepend-icon="mdi-refresh" :loading="monitorResetting === 'refresh'"
                  @click="refreshMonitorStatus">刷新</VBtn>
              </div>
              <VAlert v-if="monitorMessage" :type="monitorMessageStatus" variant="tonal" density="compact" closable class="mb-3"
                @click:close="monitorMessage = ''">{{ monitorMessage }}</VAlert>
              <div class="dm-monitor-summary">
                <div class="dm-monitor-metric"><span>服务</span><strong>{{ speedMonitorStatus.label }}</strong></div>
                <div class="dm-monitor-metric"><span>选中下载器</span><strong>{{ speedMonitor.selected_downloaders?.length || 0 }}</strong></div>
                <div class="dm-monitor-metric"><span>活跃会话</span><strong>{{ speedMonitor.active_sessions || 0 }}</strong></div>
                <div class="dm-monitor-metric"><span>待处理告警</span><strong>{{ speedMonitor.pending_alerts || 0 }}</strong></div>
              </div>
              <VAlert v-if="speedMonitor.state_error" type="error" variant="tonal" density="compact" class="mt-3">{{ speedMonitor.state_error }}</VAlert>

              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">下载器基准</div></div>
              <div v-if="speedBaselines.length" class="dm-monitor-baselines">
                <div v-for="item in speedBaselines" :key="item.downloader_id" class="dm-monitor-baseline">
                  <div class="dm-monitor-baseline-head">
                    <div class="min-w-0">
                      <strong class="text-body-2">{{ item.downloader_id }}</strong>
                      <div class="text-caption text-medium-emphasis">{{ item.status === 'trusted' ? '可信基准' : '校准中' }} · {{ item.sample_count }}/{{ item.min_samples }} 样本</div>
                    </div>
                    <VBtn :disabled="!canManage" v-if="speedMonitor.mode === 'auto'" size="small" variant="tonal" color="warning" icon="mdi-restart" aria-label="重置自动基准"
                      :loading="monitorResetting === item.downloader_id" title="重置自动基准" @click="resetMonitorBaseline(item.downloader_id)" />
                  </div>
                  <div class="dm-baseline-values">
                    <span>当前参考 <strong>{{ formatSpeed(item.reference_speed_bps) }}</strong></span>
                    <span>可信 <strong>{{ formatSpeed(item.trusted_speed_bps) }}</strong></span>
                    <span>临时 <strong>{{ formatSpeed(item.provisional_speed_bps) }}</strong></span>
                  </div>
                  <div v-if="item.relative_only" class="dm-relative-note">相对基准：未配置绝对保护下限</div>
                </div>
              </div>
              <div v-else class="dm-monitor-empty">尚无下载器基准数据</div>


              <VAlert type="error" variant="tonal" density="compact" class="mt-4">
                Telegram 二次确认后会删除种子及全部数据，且不可恢复；关闭告警不会删除任务。
              </VAlert>
            </div>

  </div>
</template>
