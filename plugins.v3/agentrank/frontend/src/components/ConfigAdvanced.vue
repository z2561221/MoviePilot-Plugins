<script setup>
import { promptDefinitions, retentionDefinitions } from './configModel.js'

const props = defineProps({
  form: { type: Object, required: true },
  activeAdvanced: { type: String, required: true },
  selectedProfileId: String,
  dataActionLoading: String,
})
const emit = defineEmits(['export', 'reset-learning', 'reset-full', 'edit-prompt'])
const { form } = props

function promptSummary(key) {
  return String(form[key] || '').replace(/\s+/g, ' ').trim() || '尚未设置'
}
</script>

<template>
  <div class="ar-config__pane">
    <template v-if="activeAdvanced === 'runtime'">
      <section class="ar-config__basic-group">
        <div class="ar-config__basic-head">
          <VIcon icon="mdi-cog-outline" size="17" class="ar-config__group-icon" />
          <span>运行参数</span>
          <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="运行参数说明" aria-label="运行参数说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">冻结候选目标可设为 10-15 条；达到目标即停止识别，来源耗尽后至少 10 条才进入 Agent 初赛。</VCardText></VCard></VMenu>
        </div>
        <VRow class="ar-form-grid">
          <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6"><VTextField v-model.number="form.candidate_pool_size" type="number" min="10" max="15" label="冻结候选目标" suffix="条" density="compact" variant="outlined" hide-details /></VCol>
          <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6"><VTextField v-model.number="form.history_limit" type="number" min="1" max="200" label="历史上限" suffix="条" density="compact" variant="outlined" hide-details /></VCol>
        </VRow>
      </section>
    </template>
    <template v-else-if="activeAdvanced === 'data'">
      <section class="ar-config__basic-group mb-3">
        <div class="ar-config__basic-head">
          <VIcon icon="mdi-database-outline" size="17" class="ar-config__group-icon" />
          <span>数据保留</span>
          <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="数据保留说明" aria-label="数据保留说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">保留上限随“保存配置”生效，已有数据会在运行时按前缀安全裁剪。</VCardText></VCard></VMenu>
        </div>
        <div class="ar-config__retention-grid">
          <div v-for="item in retentionDefinitions" :key="item.key" class="ar-config__retention-item">
            <VTextField
              v-model.number="form[item.key]"
              :label="item.title"
              suffix="条"
              type="number"
              min="1"
              :max="item.max"
              density="compact"
              variant="outlined"
              hide-details
            />
            <div class="ar-config__hint">{{ item.hint }}</div>
          </div>
        </div>
      </section>

      <div class="ar-config__section-title ar-config__section-head mb-2">
        <span>数据操作</span>
        <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="数据操作说明" aria-label="数据操作说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">两类重置都不会删除 MoviePilot 订阅、订阅任务或媒体库文件。</VCardText></VCard></VMenu>
      </div>
      <div class="ar-config__data-actions">
        <div class="ar-config__data-row">
          <div class="ar-config__row-badge"><VIcon icon="mdi-download-outline" size="18" /></div>
          <div><strong>导出脱敏数据</strong><small>画像、反馈、记忆、分析、对话和归因</small></div>
          <VBtn variant="tonal" size="small" color="info" prepend-icon="mdi-download-outline" :loading="dataActionLoading === 'export'" :disabled="!selectedProfileId || Boolean(dataActionLoading)" class="ar-config__row-action" @click="emit('export')">导出</VBtn>
        </div>
        <div class="ar-config__data-row">
          <div class="ar-config__row-badge"><VIcon icon="mdi-brain" size="18" /></div>
          <div><strong>重置交互学习</strong><small>清除反馈学习、确认记忆、待办、对话与归因</small></div>
          <VBtn variant="tonal" size="small" color="warning" prepend-icon="mdi-backup-restore" :disabled="!selectedProfileId || Boolean(dataActionLoading)" class="ar-config__row-action" @click="emit('reset-learning')">重置</VBtn>
        </div>
        <div class="ar-config__data-row ar-config__data-row--danger">
          <div class="ar-config__row-badge ar-config__row-badge--danger"><VIcon icon="mdi-delete-alert-outline" size="18" /></div>
          <div><strong>清空全部数据</strong><small>删除当前画像下全部 AgentRank 自有数据并重新初始化</small></div>
          <VBtn variant="tonal" size="small" color="error" prepend-icon="mdi-delete-alert-outline" :disabled="!selectedProfileId || Boolean(dataActionLoading)" class="ar-config__row-action" @click="emit('reset-full')">清空</VBtn>
        </div>
      </div>
    </template>
    <template v-else>
      <div class="ar-config__section-title">提示设置</div>
      <div class="ar-config__prompt-list">
        <div v-for="definition in promptDefinitions" :key="definition.key" class="ar-config__prompt-row">
          <div class="ar-config__row-badge">
            <VIcon :icon="definition.icon" size="18" />
          </div>
          <div class="ar-config__prompt-copy">
            <div class="ar-config__prompt-title">{{ definition.title }}</div>
            <div class="ar-config__prompt-purpose">{{ definition.purpose }}</div>
            <div class="ar-config__prompt-summary">{{ promptSummary(definition.key) }}</div>
          </div>
          <VBtn variant="tonal" color="primary" size="small" prepend-icon="mdi-pencil-outline" class="ar-config__row-action" @click="emit('edit-prompt', definition)">编辑</VBtn>
        </div>
      </div>
      <VExpansionPanels variant="accordion" class="mt-3 ar-config__fixed-rules">
        <VExpansionPanel>
          <VExpansionPanelTitle>
            <VIcon icon="mdi-shield-lock-outline" size="18" class="me-2 ar-config__group-icon" />
            固定安全规则（只读）
          </VExpansionPanelTitle>
          <VExpansionPanelText>
            <ul class="ar-config__rule-list">
              <li>Agent 只能读取本轮受限工具数据，不能订阅、写数据、改配置或调用消息与文件能力。</li>
              <li>已删除标签进入归档，画像和排序不得恢复、引用或换用近义标签规避。</li>
              <li>观看动机只能作为软排序信号；不得推断人格、焦虑、孤独、疾病或创伤，也不得输出心理诊断。</li>
              <li>画像与榜单必须返回插件规定的 JSON Schema，额外字段和非法候选会被拒绝。</li>
              <li>推荐理由和简介必须各自总结为三十字内的完整短句，禁止按字符截断。</li>
              <li>成功生成的最终榜单固定保存五条；排序校验未满时只从冻结候选池安全补位。</li>
            </ul>
          </VExpansionPanelText>
        </VExpansionPanel>
      </VExpansionPanels>
    </template>
  </div>
</template>

<style scoped>
.ar-config__row-badge { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 8px; border: 1px solid rgba(var(--v-theme-on-surface), .08); background: rgba(var(--v-theme-on-surface), .03); color: rgba(var(--v-theme-on-surface), .72); }
.ar-config__row-badge--danger { border-color: rgba(var(--v-theme-error), .25); background: rgba(var(--v-theme-error), .06); color: rgb(var(--v-theme-error)); }
.ar-ui .ar-config__prompt-list.ar-config__prompt-list { display: flex; flex-direction: column; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; overflow: hidden; }
.ar-ui .ar-config__prompt-row.ar-config__prompt-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 12px 14px; }
.ar-ui .ar-config__prompt-row.ar-config__prompt-row + .ar-config__prompt-row { border-top: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-ui .ar-config__prompt-copy.ar-config__prompt-copy { min-width: 0; }
.ar-ui .ar-config__prompt-title.ar-config__prompt-title { font-size: 13px; font-weight: 700; }
.ar-ui .ar-config__prompt-purpose.ar-config__prompt-purpose { margin-top: 2px; color: rgba(var(--v-theme-on-surface), .62); font-size: 12px; line-height: 1.45; }
.ar-ui .ar-config__prompt-summary.ar-config__prompt-summary { display: -webkit-box; margin-top: 5px; overflow: hidden; color: rgba(var(--v-theme-on-surface), .78); font-size: 12px; line-height: 1.45; overflow-wrap: anywhere; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.ar-ui .ar-config__fixed-rules.ar-config__fixed-rules { border-radius: 8px; overflow: hidden; }
.ar-ui .ar-config__rule-list.ar-config__rule-list { margin: 0; padding-left: 20px; color: rgba(var(--v-theme-on-surface), .72); font-size: 12px; line-height: 1.7; }
.ar-ui .ar-config__data-actions.ar-config__data-actions { display: flex; flex-direction: column; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; overflow: hidden; }
.ar-ui .ar-config__data-row.ar-config__data-row + .ar-config__data-row { border-top: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-ui .ar-config__data-row.ar-config__data-row > div { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.ar-ui .ar-config__data-row.ar-config__data-row strong { font-size: 13px; }
.ar-ui .ar-config__data-row.ar-config__data-row small { color: rgba(var(--v-theme-on-surface), .6); font-size: 11px; line-height: 1.4; overflow-wrap: anywhere; }
.ar-ui .ar-config__retention-grid.ar-config__retention-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
.ar-ui .ar-config__retention-item.ar-config__retention-item { min-width: 0; display: flex; flex-direction: column; gap: 5px; }
.ar-ui .ar-config__data-row.ar-config__data-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 12px 14px; }
.ar-ui .ar-config__data-row--danger.ar-config__data-row--danger { background: rgba(var(--v-theme-error), .025); }
@media (max-width: 760px) {
  .ar-ui .ar-config__retention-grid.ar-config__retention-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__prompt-row.ar-config__prompt-row, .ar-ui .ar-config__data-row.ar-config__data-row { grid-template-columns: auto minmax(0, 1fr); }
  .ar-ui .ar-config__prompt-row.ar-config__prompt-row > .ar-config__row-action, .ar-ui .ar-config__data-row.ar-config__data-row > .ar-config__row-action { grid-column: 2; justify-self: end; }
}
@container ar-ui (max-width: 760px) {
  .ar-ui .ar-config__retention-grid.ar-config__retention-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 390px) {
  .ar-ui .ar-config__retention-grid.ar-config__retention-grid { grid-template-columns: 1fr; }
}
</style>
