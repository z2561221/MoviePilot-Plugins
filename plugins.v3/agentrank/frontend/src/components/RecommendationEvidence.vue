<script setup>
import { computed } from 'vue'

const props = defineProps({
  analysis: { type: Object, default: null },
  item: { type: Object, required: true },
  loading: { type: Boolean, default: false },
  error: { type: Object, default: null },
  compact: { type: Boolean, default: false },
  scoreText: { type: String, default: '—' },
  agentName: { type: String, default: '克里斯蒂娜' },
})
const emit = defineEmits(['comment', 'retry', 'detail'])
const dimensions = { type: '类型', theme: '题材', actor: '演员', director: '主创', region: '地区', year: '年代', rating: '评分', heat: '热度', freshness: '新鲜感', similarity: '相似性' }
const confidence = computed(() => props.analysis
  ? ({ high: '高置信', medium: '中置信', exploration: '探索推荐' }[props.analysis.confidence_level] || '探索推荐')
  : '尚无分析')
const scoreRatio = computed(() => {
  const raw = props.item.fit_score
  const score = Number(raw)
  return raw !== null && raw !== undefined && raw !== '' && Number.isFinite(score) && score >= 0 && score <= 100 ? score : 0
})
const groups = computed(() => [
  { key: 'positive', label: '正向证据', entries: (props.analysis?.positive_evidence || []).map((value, index) => project(value, index, false)) },
  { key: 'counter', label: '反向证据', entries: (props.analysis?.counter_evidence || []).map((value, index) => project(value, index, true)) },
  { key: 'uncertainty', label: '不确定点', entries: (props.analysis?.uncertainties || []).map((content, index) => ({ label: '不确定点 ' + (index + 1), content: String(content), refs: null })) },
])
// Reserve a row for counter evidence and cap the compact pod at three facts.
const preview = computed(() => {
  const positive = groups.value[0].entries, counter = groups.value[1].entries
  const positiveCount = Math.min(positive.length, counter.length ? 2 : 3)
  return [...positive.slice(0, positiveCount), ...counter.slice(0, 3 - positiveCount)]
})
const support = computed(() => {
  const raw = props.analysis?.support_percentage
  const value = Number(raw)
  return raw !== null && raw !== undefined && raw !== '' && Number.isFinite(value) ? value + '%' : '—'
})
function project(value, index, counter) {
  const label = (counter ? '反向证据 ' : '匹配证据 ') + (index + 1)
  const dimension = dimensions[value?.dimension] || '内容特征'
  const content = dimension + '：' + (value?.user_value || '偏好未注明') + ' 与 ' + (value?.candidate_value || '作品特征未注明') + (counter ? ' 存在冲突' : ' 具体匹配')
  return { label, content, refs: Array.isArray(value?.user_refs) ? value.user_refs.length : 0, counter }
}
</script>

<template>
  <section class="ar-evidence" :class="{ 'ar-evidence--compact': compact }" :aria-label="item.title + ' 的推荐依据'" :aria-busy="loading">
    <div class="ar-evidence__heading">
      <div class="ar-evidence__ring" role="img" :aria-label="'匹配分 ' + scoreText">
        <svg viewBox="0 0 60 60" aria-hidden="true">
          <circle cx="30" cy="30" r="25" fill="none" class="ar-evidence__ring-track" stroke-width="4" />
          <circle cx="30" cy="30" r="25" fill="none" class="ar-evidence__ring-value" stroke-width="4" pathLength="100" :stroke-dasharray="scoreRatio + ' 100'" stroke-linecap="round" />
        </svg>
        <strong>{{ scoreText }}</strong>
      </div>
      <div><h3>{{ compact ? '证据透视玻璃舱' : '实时证据解剖' }}</h3><small>{{ analysis ? (analysis.evidence_count ?? 0) + ' 项证据' : '等待可溯源依据' }} · {{ confidence }}</small></div>
    </div>
    <VSkeletonLoader v-if="loading" type="list-item-three-line@2" class="ar-evidence__skeleton" />
    <VAlert v-else-if="error" density="compact" type="error" variant="tonal">
      {{ error.message || '分析读取失败' }}
      <template #append><VBtn variant="text" size="small" @click="emit('retry')">重试</VBtn></template>
    </VAlert>
    <div v-else-if="!analysis" class="ar-evidence__empty">{{ item.analysis_id ? '当前分析尚未返回，可重试读取。' : '本轮未保存分析，仍可浏览作品和使用榜单操作。' }}<VBtn v-if="item.analysis_id" variant="text" size="small" @click="emit('retry')">重试</VBtn></div>
    <template v-else>
      <div v-if="!compact" class="ar-evidence__metrics">
        <div><strong>{{ analysis.evidence_count ?? 0 }}</strong><small>证据数量</small></div>
        <div><strong>{{ analysis.evidence_dimension_count ?? 0 }}</strong><small>证据维度</small></div>
        <div><strong>{{ analysis.counter_evidence_count ?? 0 }}</strong><small>反证数量</small></div>
        <div><strong>{{ confidence }}</strong><small>置信等级</small></div>
      </div>
      <div v-if="!compact" class="ar-evidence__support" title="正向贡献减去反向贡献，占当前可用证据贡献的比例；不是绝对匹配概率。">净支持比例 {{ support }}</div>
      <template v-if="compact">
        <button v-for="entry in preview" :key="entry.label" type="button" class="ar-evidence__entry" :title="entry.content" @click="emit('comment', entry)">
          <span><span class="ar-evidence__entry-copy">{{ entry.content }}</span><small>{{ entry.refs }} 项引用 · 点击纠正</small></span><span class="ar-evidence__direction">{{ entry.counter ? '反向' : '正向' }}</span>
        </button>
        <div v-if="!preview.length" class="ar-evidence__empty">当前没有可展示的正反证据。</div>
      </template>
      <template v-else>
        <div class="ar-evidence__section-title">{{ agentName }} · 推荐判断</div>
        <button type="button" class="ar-evidence__entry" @click="emit('comment', { label: '推荐判断', content: analysis.reason || analysis.summary || item.reason || item.summary })"><span>{{ analysis.reason || analysis.summary || item.reason || item.summary }}</span><VIcon icon="mdi-comment-edit-outline" size="18" /></button>
        <section v-for="group in groups" :key="group.key" class="ar-evidence__group">
          <h4>{{ group.label }}</h4>
          <button v-for="entry in group.entries" :key="entry.label" type="button" class="ar-evidence__entry" :title="entry.content" @click="emit('comment', entry)"><span>{{ entry.content }}<small v-if="entry.refs !== null">{{ entry.refs }} 项引用</small></span><VIcon icon="mdi-comment-edit-outline" size="18" /></button>
          <small v-if="!group.entries.length">本轮未记录{{ group.label }}。</small>
        </section>
        <div class="ar-evidence__provenance"><span>策略：{{ analysis.policy_version || '未记录' }}</span><span>记忆版本：{{ analysis.memory_revision ?? '未记录' }}</span><span>数据来源：{{ (analysis.data_sources || []).join('、') || '未记录' }}</span></div>
      </template>
    </template>
    <VBtn v-if="compact" variant="text" size="small" class="ar-evidence__detail" append-icon="mdi-arrow-top-right" @click="emit('detail')">完整剖析</VBtn>
  </section>
</template>

<style scoped>
.ar-evidence { display: grid; align-content: start; gap: 10px; padding: 18px; min-width: 0; background: transparent; }
.ar-evidence--compact { border: 1px solid rgba(255, 255, 255, .16); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .16), 0 12px 28px rgba(0, 0, 0, .2); border-radius: 18px; background: rgba(18, 14, 30, .52); backdrop-filter: blur(22px) saturate(130%); color: #fff; }
.ar-evidence__heading { display: flex; align-items: center; gap: 12px; }
.ar-evidence__heading h3 { font-size: 14px; font-weight: 600; }
.ar-evidence__heading small, .ar-evidence__empty, .ar-evidence__support { font-size: 11px; opacity: .78; line-height: 1.6; }
.ar-evidence__ring { position: relative; flex: 0 0 60px; width: 60px; height: 60px; display: grid; place-items: center; }
.ar-evidence__ring svg { position: absolute; inset: 0; width: 60px; height: 60px; transform: rotate(-90deg); }
.ar-evidence__ring strong { font-size: 13px; font-variant-numeric: tabular-nums; }
.ar-evidence__ring-track { stroke: currentColor; opacity: .12; }
.ar-evidence__ring-value { stroke: rgb(var(--v-theme-primary)); }
.ar-evidence--compact .ar-evidence__ring { filter: drop-shadow(0 0 10px rgba(var(--v-theme-primary), .4)); }
.ar-evidence--compact .ar-evidence__ring-value { stroke: #c4b5fd; }
.ar-evidence--compact .ar-evidence__entry { padding: 8px 10px; }
.ar-evidence--compact .ar-evidence__entry-copy { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.ar-evidence__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.ar-evidence__metrics > div { padding: 9px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 9px; min-width: 0; }
.ar-evidence__metrics strong, .ar-evidence__metrics small { display: block; overflow-wrap: anywhere; }
.ar-evidence__metrics strong { font-size: 14px; }
.ar-evidence__metrics small, .ar-evidence__entry small, .ar-evidence__group > small { margin-top: 4px; font-size: 11px; opacity: .72; }
.ar-evidence__entry { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 11px 12px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; text-align: left; font: inherit; font-size: 12px; line-height: 1.6; color: inherit; background: rgba(var(--v-theme-on-surface), .02); cursor: pointer; }
.ar-evidence__entry > span { min-width: 0; overflow-wrap: anywhere; white-space: pre-line; }
.ar-evidence__entry small { display: block; }
.ar-evidence--compact .ar-evidence__entry { background: rgba(255, 255, 255, .06); border-color: rgba(255, 255, 255, .14); }
.ar-evidence__entry:hover { border-color: rgba(var(--v-theme-primary), .55); }
.ar-evidence__entry:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: 2px; }
.ar-evidence__direction { flex: 0 0 auto; font-size: 10px; opacity: .8; }
.ar-evidence__group { display: grid; gap: 7px; }
.ar-evidence__group h4, .ar-evidence__section-title { font-size: 12px; font-weight: 600; }
.ar-evidence__provenance { display: flex; flex-wrap: wrap; gap: 5px 14px; font-size: 10px; opacity: .7; }
.ar-evidence .ar-evidence__detail.ar-evidence__detail { justify-self: end; color: inherit; }
.ar-evidence .ar-evidence__skeleton { background: transparent; }
@media (max-width: 760px) {
  .ar-evidence { padding: 14px; }
  .ar-evidence__metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
