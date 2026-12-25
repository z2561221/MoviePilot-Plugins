<script setup>
import { computed } from 'vue'
import { formatDateTime, playbackConfidenceLabel, playbackSourceLabel, playbackStatusText } from './configModel.js'

const props = defineProps({
  form: { type: Object, required: true },
  selectedIdentity: Object,
  selectedProfileId: String,
  currentPlayback: Object,
  currentEnablement: Object,
  loading: Boolean,
  clearProfileLoading: Boolean,
})
const emit = defineEmits(['sync', 'rebuild'])
const { form } = props
const profileUpdateMode = computed({
  get: () => (!form.profile_cache_enabled || form.rebuild_profile_each_run ? 'rebuild' : 'smart'),
  set: value => {
    const rebuild = value === 'rebuild'
    form.profile_cache_enabled = true
    form.rebuild_profile_each_run = rebuild
  },
})
</script>

<template>
  <div class="ar-config__pane">
    <div class="ar-config__section-head ar-config__section-head--between mb-3">
      <div class="ar-config__section-head">
        <div class="ar-config__section-title mb-0">播放画像</div>
        <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="播放来源说明" aria-label="播放来源说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">播放样本只来自 Playback Reporting；未就绪时插件保持停用，不会切换到其他画像来源。</VCardText></VCard></VMenu>
      </div>
      <VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-sync" :loading="loading" :disabled="!form.enabled || !selectedProfileId" @click="emit('sync')">同步数据</VBtn>
    </div>

    <section class="ar-config__basic-group mb-3">
      <VAlert
        v-if="currentEnablement?.allowed === false"
        density="compact"
        type="error"
        variant="tonal"
        class="mb-3"
      >
        <div class="d-flex align-center flex-wrap ga-2">
          <strong>{{ playbackStatusText(currentPlayback) }}</strong>
          <VChip v-if="currentPlayback?.source" size="x-small" variant="outlined">{{ playbackSourceLabel(currentPlayback.source) }}</VChip>
        </div>
        <div class="mt-1">{{ currentEnablement?.message || currentPlayback?.message || 'Playback Reporting 是硬依赖；未安装或无权限时插件无法开启。' }}</div>
      </VAlert>
      <div v-else class="ar-config__playback-strip mb-3">
        <VIcon :icon="['ready', 'cached'].includes(currentPlayback?.status) ? 'mdi-check-circle-outline' : 'mdi-information-outline'" :color="['ready', 'cached'].includes(currentPlayback?.status) ? 'success' : undefined" size="18" class="ar-config__playback-icon" />
        <div class="ar-config__playback-copy">
          <div class="ar-config__playback-head">
            <strong>{{ playbackStatusText(currentPlayback) }}</strong>
            <VChip v-if="currentPlayback?.source" size="x-small" variant="outlined">{{ playbackSourceLabel(currentPlayback.source) }}</VChip>
            <VChip v-if="currentPlayback?.confidence" size="x-small" variant="outlined">置信度 {{ playbackConfidenceLabel(currentPlayback.confidence) }}</VChip>
            <span class="ar-config__playback-msg">{{ currentEnablement?.message || currentPlayback?.message || 'Playback Reporting 已就绪' }}</span>
          </div>
          <div v-if="currentPlayback?.synced_at" class="ar-config__playback-meta">最近同步：{{ formatDateTime(currentPlayback.synced_at) }} · 样本 {{ currentPlayback.sample_count || 0 }} · 已映射 {{ currentPlayback.mapped_count || 0 }} · 未映射 {{ currentPlayback.unmapped_count || 0 }}</div>
        </div>
      </div>
      <VRow class="ar-form-grid">
        <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.playback_recent_days" type="number" min="1" max="3650" label="回溯天数" suffix="天" density="compact" variant="outlined" hide-details /></VCol>
        <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.playback_abandon_minutes" type="number" min="1" max="240" label="弃看分钟" suffix="分钟" density="compact" variant="outlined" hide-details /></VCol>
        <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.playback_cache_days" type="number" min="1" max="30" label="快照天数" suffix="天" density="compact" variant="outlined" hide-details /></VCol>
        <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.minimum_samples" type="number" min="1" max="100" label="最少样本" suffix="条" density="compact" variant="outlined" hide-details /></VCol>
        <VCol cols="12" class="ar-form-cell ar-form-cell--12">
          <div class="ar-config__slider-head"><span>完播阈值</span><strong>{{ Math.round(form.playback_completion_threshold * 100) }}%</strong></div>
          <VSlider v-model="form.playback_completion_threshold" :min="0.5" :max="1" :step="0.05" color="primary" hide-details thumb-label />
        </VCol>
      </VRow>
    </section>

    <section class="ar-config__basic-group">
      <div class="ar-config__basic-head">
        <VIcon icon="mdi-refresh-auto" size="17" class="ar-config__group-icon" />
        <span>画像更新</span>
        <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="画像更新说明" aria-label="画像更新说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">智能更新只在播放记录、人工标签或画像规则变化时重建；每轮重建会增加 Agent 调用，仅用于调试或特殊需求。</VCardText></VCard></VMenu>
      </div>
      <VBtnToggle v-model="profileUpdateMode" color="primary" variant="text" mandatory class="ar-config__mode-toggle">
        <VBtn variant="text" class="ar-config__mode-btn" value="smart" prepend-icon="mdi-auto-fix">智能更新</VBtn>
        <VBtn variant="text" class="ar-config__mode-btn" value="rebuild" prepend-icon="mdi-refresh">每轮重建</VBtn>
      </VBtnToggle>
      <div class="ar-config__danger-row mt-3">
        <div>
          <div class="ar-config__danger-title">重建画像</div>
          <div class="ar-config__hint">清除“{{ selectedIdentity?.username || '未选择' }}”的画像与当前榜单，并立即按现有播放记录重新生成；确认记忆、人工标签和归档继续保留。</div>
        </div>
        <VBtn color="warning" variant="tonal" size="small" prepend-icon="mdi-account-sync-outline" :loading="clearProfileLoading" :disabled="!form.enabled || !selectedProfileId" @click="emit('rebuild')">重建画像</VBtn>
      </div>
    </section>
  </div>
</template>

<style scoped>
.ar-config__playback-strip { display: flex; align-items: flex-start; gap: 10px; padding: 8px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .08); border-radius: 8px; background: rgba(var(--v-theme-on-surface), .025); }
.ar-config__playback-icon { flex: 0 0 auto; margin-top: 2px; }
.ar-config__playback-copy { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.ar-config__playback-head { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 12px; }
.ar-config__playback-msg { color: rgba(var(--v-theme-on-surface), .68); font-size: 12px; }
.ar-config__playback-meta { color: rgba(var(--v-theme-on-surface), .56); font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__danger-row.ar-config__danger-row { display: flex; align-items: center; justify-content: space-between; gap: 18px; padding: 12px 14px; border: 1px solid rgba(var(--v-theme-error), .32); border-radius: 10px; background: rgba(var(--v-theme-error), .045); }
.ar-ui .ar-config__danger-title.ar-config__danger-title { color: rgb(var(--v-theme-error)); font-size: 13px; font-weight: 700; }
.ar-config__section-head--between { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
@media (max-width: 760px) {
  .ar-ui .ar-config__danger-row.ar-config__danger-row { align-items: flex-start; flex-direction: column; }
}
</style>
