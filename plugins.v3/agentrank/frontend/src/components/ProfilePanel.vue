<script setup>
import { computed, reactive } from 'vue'
import { cleanTags, formatTime } from './rankDisplay.js'

const props = defineProps({
  state: { type: Object, required: true },
  recommendations: { type: Array, required: true },
  positiveTags: { type: Array, required: true },
  negativeTags: { type: Array, required: true },
  runAction: { type: Function, required: true },
})
const { state, runAction } = props
const tagDrafts = reactive({ positive: '', negative: '' })
const archivedProfileTags = computed(() => {
  const tags = state.profile.value?.archived_profile_tags
  return Array.isArray(tags) ? tags.filter(item => item?.tag?.trim?.()) : []
})
const questioningStateMeta = computed(() => ({
  exploring: { text: '探索中', color: 'info', icon: 'mdi-compass-outline' },
  stabilizing: { text: '趋于稳定', color: 'primary', icon: 'mdi-chart-timeline-variant-shimmer' },
  low_interruption: { text: '低打扰', color: 'success', icon: 'mdi-bell-sleep-outline' },
}[state.profile.value?.questioning_state] || { text: '探索中', color: 'info', icon: 'mdi-compass-outline' }))
const profileStats = computed(() => [
  { label: '播放样本', value: state.profile.value?.playback_count || 0, suffix: '条', icon: 'mdi-database-check-outline' },
  { label: '偏好标签', value: props.positiveTags.length, suffix: '个', icon: 'mdi-heart-outline' },
  { label: '避雷标签', value: props.negativeTags.length, suffix: '个', icon: 'mdi-shield-alert-outline' },
])
const boardMatchTags = computed(() => {
  const counts = new Map()
  props.recommendations.forEach(item => {
    const tags = cleanTags(item.match_tags || [])
    tags.forEach(tag => counts.set(tag, (counts.get(tag) || 0) + 1))
  })
  return [...counts.entries()]
    .sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
    .slice(0, 10)
    .map(([tag, count]) => ({ tag, count }))
})
const profileRunId = computed(() => String(state.profile.value?.run_id || '').slice(0, 8) || '—')
const tasteSpectrum = computed(() => {
  const hits = new Map(boardMatchTags.value.map(item => [item.tag, item.count]))
  const tags = [...new Set([...props.positiveTags, ...props.negativeTags, ...hits.keys()])]
  const maxCount = Math.max(1, ...hits.values())
  return tags.map(tag => ({
    tag, count: hits.get(tag) || 0,
    width: (hits.get(tag) || 0) / maxCount * 100,
    negative: props.negativeTags.includes(tag),
    positive: props.positiveTags.includes(tag),
  }))
})
function healthCoverageText(health) {
  return ({ none: '尚无归因样本', partial: '部分阶段已覆盖', complete: '链路已覆盖' }[health?.attribution_coverage] || '归因状态未评估')
}

async function addProfileTag(kind) {
  const draft = tagDrafts[kind]
  const tag = draft.trim()
  if (!tag) return
  const applied = await runAction(
    () => state.updateProfileTag(kind, 'add', tag),
    kind === 'positive' ? '偏好标签已添加' : '避雷标签已添加',
  )
  if (applied && draft === tagDrafts[kind]) tagDrafts[kind] = ''
}

async function removeProfileTag(kind, tag) {
  await runAction(
    () => state.updateProfileTag(kind, 'remove', tag),
    kind === 'positive' ? '偏好标签已归档' : '避雷标签已归档',
  )
}

async function restoreProfileTag(item) {
  await runAction(
    () => state.updateProfileTag(item.kind, 'restore', item.tag),
    item.kind === 'positive' ? '偏好标签已恢复' : '避雷标签已恢复',
  )
}
</script>

<template>
  <section class="ar-page__pane">
    <div class="ar-page__section-head">
      <div>
        <div class="ar-page__section-title">用户画像</div>
        <div class="ar-page__section-desc">用播放样本描述偏好、避雷方向与本轮榜单命中。</div>
      </div>
      <div class="d-flex align-center ga-2 flex-wrap justify-end">
        <VChip :color="questioningStateMeta.color" size="small" variant="tonal" :prepend-icon="questioningStateMeta.icon">{{ questioningStateMeta.text }}</VChip>
        <VChip size="small" variant="tonal" prepend-icon="mdi-clock-outline">{{ formatTime(state.profile.value?.generated_at) }}</VChip>
      </div>
    </div>

    <VCard variant="outlined" class="ar-page__section-card">
      <VCardItem class="ar-page__profile-head">
        <template #prepend>
          <VAvatar color="primary" variant="tonal" size="44"><VIcon icon="mdi-account-heart-outline" /></VAvatar>
        </template>
        <VCardTitle class="text-subtitle-1 font-weight-bold">画像摘要</VCardTitle>
        <VCardSubtitle>Emby 用户 {{ state.selectedUsername.value || '—' }} · 运行 {{ profileRunId }}</VCardSubtitle>
      </VCardItem>
      <VDivider />
      <VCardText class="ar-page__profile-body">
        <section class="ar-page__dna">
          <h3>口味 DNA 权重分布</h3>
          <p>条长按本轮命中次数相对最多标签绘制，标签保留真实偏好与避雷方向。</p>
          <div v-for="item in tasteSpectrum" :key="item.tag" class="ar-page__spectrum-row" :class="{ 'ar-page__spectrum-row--negative': item.negative }">
            <span>{{ item.tag }}<small>{{ item.negative ? '避雷' : item.positive ? '偏好' : '本轮命中' }}</small></span>
            <div class="ar-page__spectrum-track" role="img" :aria-label="item.tag + '，本轮命中 ' + item.count + ' 部'"><span :style="{ width: item.width + '%' }" /></div>
            <strong>{{ item.count }} 部</strong>
          </div>
          <span v-if="!tasteSpectrum.length" class="text-caption text-medium-emphasis">尚无画像标签或本轮命中</span>
        </section>
        <div class="ar-page__profile-summary-panel">
          <div class="ar-page__profile-label"><VIcon icon="mdi-text-box-search-outline" size="18" />口味摘要</div>
          <div class="ar-page__profile-summary">{{ state.profile.value?.summary || '尚未生成用户画像' }}</div>
        </div>

        <div class="ar-page__profile-metrics">
          <div v-for="stat in profileStats" :key="stat.label" class="ar-page__profile-metric">
            <VIcon :icon="stat.icon" color="primary" size="19" />
            <div><strong>{{ stat.value }}<span>{{ stat.suffix }}</span></strong><small>{{ stat.label }}</small></div>
          </div>
        </div>

        <div class="ar-page__learning-health">
          <div class="ar-page__profile-label"><VIcon icon="mdi-chart-timeline-variant" size="18" />学习健康度</div>
          <div class="ar-page__health-grid">
            <div><strong>{{ state.learningHealth.value?.short_term_signal_count || 0 }}</strong><small>短期信号</small></div>
            <div><strong>{{ state.learningHealth.value?.confirmed_memory_count || 0 }}</strong><small>确认记忆</small></div>
            <div><strong>{{ state.learningHealth.value?.pending_count || 0 }}</strong><small>待确认</small></div>
            <div><strong>{{ state.learningHealth.value?.processed_count || 0 }}</strong><small>已处理</small></div>
            <div><strong>{{ state.learningHealth.value?.exposure_count || 0 }}</strong><small>有效曝光</small></div>
          </div>
          <div class="ar-page__health-footer">
            <span>{{ healthCoverageText(state.learningHealth.value) }}</span>
            <span v-if="state.learningHealth.value?.last_effective_feedback_at">最近有效反馈 {{ formatTime(state.learningHealth.value.last_effective_feedback_at) }}</span>
            <VChip v-if="state.learningHealth.value?.attention_required" size="x-small" color="warning" variant="tonal">{{ state.learningHealth.value.attention_reason || '建议检查反馈归因' }}</VChip>
          </div>
        </div>

        <div class="ar-page__profile-groups">
          <div class="ar-page__profile-group">
            <div class="ar-page__profile-label"><VIcon icon="mdi-heart-outline" size="18" />偏好标签</div>
            <div class="ar-page__chips">
              <VChip v-for="tag in positiveTags" :key="tag" color="primary" variant="tonal" size="small" closable :model-value="true" @click:close="removeProfileTag('positive', tag)">{{ tag }}</VChip>
              <span v-if="!positiveTags.length" class="text-caption text-medium-emphasis">暂无偏好标签</span>
            </div>
            <div class="ar-page__tag-editor">
              <VTextField v-model="tagDrafts.positive" label="添加偏好标签" density="compact" variant="outlined" hide-details maxlength="20" @keyup.enter="addProfileTag('positive')" />
              <VBtn color="primary" variant="tonal" size="small" :loading="state.loading.action === 'profile/tags'" @click="addProfileTag('positive')">添加</VBtn>
            </div>
          </div>
          <div class="ar-page__profile-group">
            <div class="ar-page__profile-label ar-page__profile-label--negative"><VIcon icon="mdi-shield-alert-outline" size="18" />避雷标签</div>
            <div class="ar-page__chips">
              <VChip v-for="tag in negativeTags" :key="tag" color="error" variant="tonal" size="small" closable :model-value="true" @click:close="removeProfileTag('negative', tag)">{{ tag }}</VChip>
              <span v-if="!negativeTags.length" class="text-caption text-medium-emphasis">暂无避雷标签</span>
            </div>
            <div class="ar-page__tag-editor">
              <VTextField v-model="tagDrafts.negative" label="添加避雷标签" density="compact" variant="outlined" hide-details maxlength="20" @keyup.enter="addProfileTag('negative')" />
              <VBtn color="error" variant="tonal" size="small" :loading="state.loading.action === 'profile/tags'" @click="addProfileTag('negative')">添加</VBtn>
            </div>
          </div>
          <div class="ar-page__profile-group">
            <div class="ar-page__profile-label"><VIcon icon="mdi-target-account" size="18" />本轮命中</div>
            <div class="ar-page__chips">
              <VChip v-for="item in boardMatchTags" :key="item.tag" color="info" variant="tonal" size="small">
                {{ item.tag }}<span v-if="item.count > 1" class="ar-page__tag-count">×{{ item.count }}</span>
              </VChip>
              <span v-if="!boardMatchTags.length" class="text-caption text-medium-emphasis">暂无命中标签</span>
            </div>
          </div>
          <div class="ar-page__profile-group ar-page__profile-group--archived">
            <div class="ar-page__profile-label ar-page__profile-label--archived"><VIcon icon="mdi-archive-outline" size="18" />归档标签</div>
            <div class="ar-page__chips">
              <div v-for="item in archivedProfileTags" :key="`${item.kind}:${item.tag}`" class="ar-page__archived-tag">
                <VChip :color="item.kind === 'negative' ? 'error' : 'primary'" variant="outlined" size="small">
                  {{ item.tag }} · {{ item.kind === 'negative' ? '避雷' : '偏好' }}
                </VChip>
                <VTooltip text="恢复标签">
                  <template #activator="{ props: tooltipProps }">
                    <VBtn v-bind="tooltipProps" icon="mdi-restore" variant="text" size="x-small" aria-label="恢复标签" :loading="state.loading.action === 'profile/tags'" @click="restoreProfileTag(item)" />
                  </template>
                </VTooltip>
              </div>
              <span v-if="!archivedProfileTags.length" class="text-caption text-medium-emphasis">暂无归档标签</span>
            </div>
          </div>
        </div>
      </VCardText>
    </VCard>
  </section>
</template>

<style scoped>
.ar-page__dna { grid-column: 1 / -1; display: grid; gap: 10px; padding: 16px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 12px; }
.ar-page__dna h3 { font-size: 14px; }
.ar-page__dna p { font-size: 11px; opacity: .65; }
.ar-page__spectrum-row { display: grid; grid-template-columns: minmax(100px, 1fr) minmax(0, 2fr) 40px; align-items: center; gap: 12px; font-size: 12px; }
.ar-page__spectrum-row > span { overflow-wrap: anywhere; }
.ar-page__spectrum-row small { margin-left: 5px; font-size: 10px; opacity: .6; }
.ar-page__spectrum-row strong { font-size: 11px; font-variant-numeric: tabular-nums; text-align: right; }
.ar-page__spectrum-track { height: 8px; border-radius: 10px; overflow: hidden; background: rgba(var(--v-theme-on-surface), .06); }
.ar-page__spectrum-track span { display: block; height: 100%; border-radius: inherit; background: rgba(var(--v-theme-primary), .65); }
.ar-page__spectrum-row--negative .ar-page__spectrum-track span { background: rgba(var(--v-theme-error), .65); }
.ar-page .ar-page__section-card { border-radius: 10px; background: transparent; }
.ar-page .ar-page__profile-head { padding: 14px 16px; }
.ar-page .ar-page__profile-body { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(270px, .65fr); gap: 12px; padding: 14px; }
.ar-page__profile-summary-panel, .ar-page__profile-metrics, .ar-page__profile-group { border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .72)); border-radius: 9px; background: transparent; }
.ar-page__profile-summary-panel { min-height: 118px; padding: 12px 14px; }
.ar-page__profile-summary { overflow-wrap: anywhere; margin-top: 8px; font-size: 14px; line-height: 1.7; }
.ar-page__profile-label { display: flex; align-items: center; gap: 6px; color: rgb(var(--v-theme-primary)); font-size: 12px; font-weight: 700; }
.ar-page__profile-label--negative { color: rgb(var(--v-theme-error)); }
.ar-page__profile-label--archived { color: rgba(var(--v-theme-on-surface), .62); }
.ar-page__profile-metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; overflow: hidden; }
.ar-page__profile-metric { min-width: 0; display: flex; align-items: center; gap: 8px; padding: 10px; border-right: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .62)); }
.ar-page__profile-metric:last-child { border-right: 0; }
.ar-page__profile-metric strong { display: block; font-size: 17px; line-height: 1.2; }
.ar-page__profile-metric strong span { margin-left: 2px; color: rgba(var(--v-theme-on-surface), .48); font-size: 10px; font-weight: 500; }
.ar-page__profile-metric small { display: block; margin-top: 2px; color: rgba(var(--v-theme-on-surface), .55); font-size: 10px; white-space: nowrap; }
.ar-page__learning-health { grid-column: 1 / -1; padding: 10px 12px; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .7)); border-radius: 9px; background: rgba(var(--v-theme-primary), .025); }
.ar-page__health-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; margin-top: 8px; }
.ar-page__health-grid > div { min-width: 0; display: grid; gap: 2px; }
.ar-page__health-grid strong { font-size: 16px; }
.ar-page__health-grid small, .ar-page__health-footer { color: rgba(var(--v-theme-on-surface), .58); font-size: 11px; }
.ar-page__health-footer { display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: center; margin-top: 8px; }
.ar-page__profile-groups { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.ar-page__profile-group { min-height: 108px; padding: 11px 12px; }
.ar-page__profile-group--archived { grid-column: 1 / -1; min-height: 74px; }
.ar-page__chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
.ar-page__archived-tag { display: inline-flex; align-items: center; gap: 2px; }
.ar-page__tag-editor { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; align-items: center; margin-top: 10px; }
.ar-page__tag-count { margin-left: 3px; opacity: .66; font-size: 10px; }
@container ar-page (max-width: 760px) {
  .ar-page .ar-page__profile-body { grid-template-columns: minmax(0, 1fr); }
  .ar-page__profile-groups { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 760px) {
  .ar-page .ar-page__profile-body { padding: 12px; }
  .ar-page__profile-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .ar-page__profile-metric { justify-content: center; padding: 9px 6px; }
  .ar-page__profile-group--archived { grid-column: auto; }
  .ar-page__health-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .ar-page__spectrum-row { gap: 7px; grid-template-columns: minmax(75px, 1fr) minmax(0, 1.2fr) 35px; }
}
</style>
