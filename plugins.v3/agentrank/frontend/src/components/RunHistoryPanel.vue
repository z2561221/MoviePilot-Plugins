<script setup>
import { computed, ref } from 'vue'
import { formatTime, statusMetaFor } from './rankDisplay.js'
import {
  formatDuration, historyStages, translateHistoryError, historyErrorText, historySourceText,
  historyExclusionText, historyPlaybackStatus, historyCandidateTimingText,
  historyCandidateProcessingText, historyProfileCacheText, historyPolicyText,
  historyAgentCalls, historyModelText, historyRankingText, historyValidationDropText,
  historySelectionSourceText, historyTournamentText, historyTournamentTimingText,
  historyRepairText, historyAgentOutcomeText, historyDegradeSourceText, historyWaterfall,
} from './historyDisplay.js'

const props = defineProps({
  state: { type: Object, required: true },
  page: { type: Number, required: true },
  pageSize: { type: Number, required: true },
})
const emit = defineEmits(['change'])
const { state } = props
const operation = computed(() => state.operations['history'])
const historyPages = computed(() => Math.max(1, Math.ceil((state.historyMeta.value.total || 0) / props.pageSize)))
const expandedHistoryKeys = ref(new Set())

function historyKey(run) { return `${run?.run_id || ''}:${run?.finished_at || run?.started_at || ''}` }
function isHistoryExpanded(run) { return expandedHistoryKeys.value.has(historyKey(run)) }
function toggleHistory(run) {
  const key = historyKey(run)
  const next = new Set(expandedHistoryKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedHistoryKeys.value = next
}
</script>

<template>
  <section class="ar-page__pane">
    <div class="ar-page__section-head">
      <div>
        <div class="ar-page__section-title">运行历史</div>
        <div class="ar-page__section-desc">按结果、耗时、阶段和候选统计查看每次运行。</div>
      </div>
      <VChip size="small" variant="tonal">{{ state.historyMeta.value.total || 0 }} 次</VChip>
    </div>

    <VAlert v-if="operation?.error" type="error" density="compact" variant="tonal" class="mb-3">
      {{ operation.error.message }}
      <template #append><VBtn variant="text" size="small" @click="emit('change', page)">重试</VBtn></template>
    </VAlert>
    <VEmptyState class="ar-page__empty" v-if="!state.history.value.length" icon="mdi-history" title="暂无运行记录" text="榜单生成后，这里会记录每次执行结果。" />
    <template v-else>
      <div class="ar-page__history-list">
        <article v-for="run in state.history.value" :key="historyKey(run)" class="ar-page__history-item">
          <div class="ar-page__history-head">
            <div class="ar-page__history-time">
              <VIcon icon="mdi-clock-outline" size="17" color="primary" />
              <strong>{{ formatTime(run.finished_at || run.started_at) }}</strong>
              <span v-if="run.metrics?.elapsed_ms != null">耗时 {{ formatDuration(run.metrics.elapsed_ms) }}</span>
            </div>
            <VChip size="small" :color="statusMetaFor(run.status).color" variant="tonal">
              {{ statusMetaFor(run.status).text }}
            </VChip>
          </div>
          <div class="ar-page__history-message"><span class="ar-page__history-message-label">结果：</span>{{ translateHistoryError(run.message || '本轮运行已记录') }}</div>
          <div class="ar-page__history-metrics">
            <div><strong>{{ run.metrics?.candidate_count ?? 0 }}</strong><span>候选条目</span></div>
            <div><strong>{{ run.metrics?.final_count ?? 0 }}</strong><span>安全推荐</span></div>
            <div><strong class="ar-page__history-model">{{ historyModelText(run) }}</strong><span>供应商 / 模型</span></div>
            <div><strong>{{ run.metrics?.subscription_success_count ?? 0 }}</strong><span>自动订阅</span></div>
          </div>
          <div v-if="historyStages(run).length" class="ar-page__waterfall" role="img" aria-label="各阶段实际耗时占比">
            <span v-for="stage in historyWaterfall(run)" :key="stage.key" :style="{ width: stage.proportion + '%', '--ar-stage-index': stage.index }" :title="stage.title + ' · ' + stage.duration + ' · ' + stage.proportion.toFixed(1) + '%'" />
          </div>
          <div v-if="historyStages(run).length" class="ar-page__history-pipeline">
            <div v-for="stage in historyStages(run)" :key="stage.key" class="ar-page__history-stage" :class="{ 'ar-page__history-stage--failed': stage.failed }">
              <VIcon :icon="stage.failed ? 'mdi-alert-circle-outline' : 'mdi-check-circle-outline'" :color="stage.failed ? 'error' : 'success'" size="17" />
              <div><strong>{{ stage.title }}</strong><small>{{ stage.status }} · {{ stage.duration }}</small></div>
            </div>
          </div>
          <div class="ar-page__history-error" :class="{ 'ar-page__history-error--ok': !run.errors?.length && run.status === 'success' }">
            <VIcon :icon="run.errors?.length ? 'mdi-alert-outline' : 'mdi-information-outline'" size="16" />
            <span>{{ historyErrorText(run) }}</span>
          </div>
          <div class="ar-page__history-footer">
            <span>来源：{{ historySourceText(run) }}</span>
            <VBtn size="x-small" variant="text" :aria-expanded="isHistoryExpanded(run)" :append-icon="isHistoryExpanded(run) ? 'mdi-chevron-up' : 'mdi-chevron-down'" @click="toggleHistory(run)">
              {{ isHistoryExpanded(run) ? '收起细节' : '查看细节' }}
            </VBtn>
          </div>
          <div v-if="isHistoryExpanded(run)" class="ar-page__history-details">
            <div><span>运行编号</span><code>{{ run.run_id || '—' }}</code></div>
            <div><span>模型调用</span><span>{{ run.metrics?.model_call_count ?? run.metrics?.agent_calls ?? 0 }} 次；画像任务 {{ run.metrics?.profile_agent_calls ?? 0 }} 次；排序任务 {{ run.metrics?.ranking_agent_calls ?? 0 }} 次</span></div>
            <div v-if="historyAgentCalls(run).length" class="ar-page__history-call-row">
              <span>调用明细</span>
              <div class="ar-page__history-agent-calls">
                <div v-for="call in historyAgentCalls(run)" :key="call.key" class="ar-page__history-agent-call" :class="{ 'ar-page__history-agent-call--failed': call.failed }">
                  <div class="ar-page__history-agent-head">
                    <strong>{{ call.stage }} · 第 {{ call.attempt }} 次</strong>
                    <span>{{ call.status }}</span>
                  </div>
                  <div>{{ call.provider }} · {{ call.model }}</div>
                  <small>{{ call.source }} · {{ call.duration }} · 模型调用 {{ call.modelCalls }} 次</small>
                  <small v-if="call.failureClass || call.repairKind || call.repairRecovered">
                    {{ call.failureClass ? `原因：${call.failureClass}` : '' }}{{ call.repairKind ? `；${call.repairKind}` : '' }}{{ call.repairRecovered ? '；已恢复' : '' }}
                  </small>
                  <small v-if="call.failure" class="ar-page__history-agent-error">{{ call.failure }}</small>
                </div>
              </div>
            </div>
            <div><span>画像缓存</span><span>{{ historyProfileCacheText(run) }}</span></div>
            <div><span>排序策略</span><code>{{ historyPolicyText(run) }}</code></div>
            <div><span>播放快照</span><span>{{ run.metrics?.playback_count ?? 0 }} 条，{{ historyPlaybackStatus(run.metrics?.playback_status) }}</span></div>
            <div><span>候选耗时</span><span>{{ historyCandidateTimingText(run) }}</span></div>
            <div><span>候选处理</span><span>{{ historyCandidateProcessingText(run) }}</span></div>
            <div><span>初赛批次</span><span>{{ historyTournamentText(run) }}</span></div>
            <div><span>阶段耗时</span><span>{{ historyTournamentTimingText(run) }}</span></div>
            <div><span>修正次数</span><span>{{ historyRepairText(run) }}</span></div>
            <div><span>Agent结果</span><span>{{ historyAgentOutcomeText(run) }}</span></div>
            <div><span>降级来源</span><span>{{ historyDegradeSourceText(run) }}</span></div>
            <div><span>排序校验</span><span>{{ historyRankingText(run) }}</span></div>
            <div><span>校验丢弃</span><span>{{ historyValidationDropText(run) }}</span></div>
            <div><span>选择来源</span><span>{{ historySelectionSourceText(run) }}</span></div>
            <div><span>候选排除</span><span>{{ historyExclusionText(run) }}</span></div>
          </div>
        </article>
      </div>
      <VPagination :model-value="page" :length="historyPages" density="compact" total-visible="7" class="mt-3" @update:model-value="emit('change', $event)" />
    </template>
  </section>
</template>

<style scoped>
.ar-page__waterfall { display: flex; height: 12px; margin-top: 12px; overflow: hidden; border-radius: 8px; background: rgba(var(--v-theme-on-surface), .05); }
.ar-page__waterfall > span { flex: 0 0 auto; background: hsl(calc(170 + var(--ar-stage-index) * 23) 42% 58%); }
.ar-page__history-list { display: flex; flex-direction: column; gap: 10px; }
.ar-page__history-item { padding: 12px 14px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; background: transparent; }
.ar-page__history-head, .ar-page__history-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.ar-page__history-footer { color: rgba(var(--v-theme-on-surface), .55); font-size: 11px; }
.ar-page__history-message { overflow-wrap: anywhere; margin-top: 5px; color: rgba(var(--v-theme-on-surface), .78); font-size: 12px; line-height: 1.55; }
.ar-page__history-message-label { color: rgb(var(--v-theme-primary)); font-weight: 600; }
.ar-page__history-metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin-top: 10px; overflow: hidden; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .68)); border-radius: 8px; }
.ar-page__history-metrics > div { min-width: 0; display: flex; flex-wrap: wrap; align-items: baseline; justify-content: center; gap: 4px; padding: 8px; border-right: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .58)); }
.ar-page__history-metrics > div:last-child { border-right: 0; }
.ar-page__history-metrics strong { font-size: 15px; }
.ar-page__history-metrics .ar-page__history-model { max-width: 100%; overflow-wrap: anywhere; text-align: center; font-size: 12px; }
.ar-page__history-metrics span { color: rgba(var(--v-theme-on-surface), .6); font-size: 11px; }
.ar-page__history-pipeline { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin-top: 10px; overflow-x: auto; }
.ar-page__history-stage { min-width: 0; display: flex; align-items: center; gap: 6px; padding: 7px 8px; border-radius: 8px; background: rgba(var(--v-theme-success), .055); }
.ar-page__history-stage--failed { background: rgba(var(--v-theme-error), .07); }
.ar-page__history-stage strong, .ar-page__history-stage small { display: block; white-space: nowrap; }
.ar-page__history-stage strong { font-size: 11px; }
.ar-page__history-stage small { margin-top: 2px; color: rgba(var(--v-theme-on-surface), .58); font-size: 10px; }
.ar-page__history-error { display: flex; align-items: flex-start; gap: 6px; margin-top: 9px; padding: 7px 9px; border-radius: 8px; color: rgb(var(--v-theme-error)); background: rgba(var(--v-theme-error), .065); font-size: 11px; line-height: 1.45; overflow-wrap: anywhere; }
.ar-page__history-error--ok { color: rgba(var(--v-theme-on-surface), .62); background: rgba(var(--v-theme-on-surface), .035); }
.ar-page__history-footer { margin-top: 6px; }
.ar-page__history-footer > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-page__history-details { display: grid; gap: 6px; margin-top: 7px; padding-top: 8px; border-top: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .62)); font-size: 11px; }
.ar-page__history-details > div { display: grid; grid-template-columns: 72px minmax(0, 1fr); gap: 8px; }
.ar-page__history-details > div > span:first-child { color: rgba(var(--v-theme-on-surface), .55); }
.ar-page__history-details code { overflow-wrap: anywhere; white-space: normal; }
.ar-page__history-call-row { align-items: start; }
.ar-page__history-agent-calls { display: grid; gap: 6px; }
.ar-page__history-agent-call { min-width: 0; padding: 7px 8px; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .58)); border-radius: 8px; background: rgba(var(--v-theme-success), .035); line-height: 1.45; overflow-wrap: anywhere; }
.ar-page__history-agent-call--failed { background: rgba(var(--v-theme-error), .045); }
.ar-page__history-agent-head { display: flex; justify-content: space-between; gap: 8px; }
.ar-page__history-agent-head span, .ar-page__history-agent-call small { color: rgba(var(--v-theme-on-surface), .58); }
.ar-page__history-agent-call small { display: block; margin-top: 2px; }
.ar-page__history-agent-error { color: rgb(var(--v-theme-error)) !important; }
@media (max-width: 760px) {
  .ar-page__history-item { padding: 10px; }
  .ar-page__history-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-page__history-metrics > div:nth-child(2) { border-right: 0; }
  .ar-page__history-metrics > div:nth-child(-n + 2) { border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
  .ar-page__history-pipeline { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-page__history-stage strong, .ar-page__history-stage small { white-space: normal; overflow-wrap: anywhere; }
  .ar-page__history-footer { align-items: flex-start; }
}
</style>
