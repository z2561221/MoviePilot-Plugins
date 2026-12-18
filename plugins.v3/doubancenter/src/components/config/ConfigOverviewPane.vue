<script setup>
defineProps({
  config: { type: Object, required: true },
})
</script>

<template>
  <div class="dc-pane dc-pane--overview">
    <header class="dc-overview-heading"><div class="dc-overview-eyebrow">运行概览</div><h2>运行总览</h2></header>
    <div class="dc-overview-section mb-3">
      <div class="dc-section-title d-flex align-center"><span>运行链路</span></div>
      <div class="dc-flow">
        <div v-for="flow in (config.overview?.flows || [])" :key="flow.label" class="dc-flow-block">
          <div class="dc-flow-label">{{ flow.label }}</div>
          <div v-if="flow.steps?.length" class="dc-flow-row">
            <template v-for="(step, index) in flow.steps" :key="`${flow.label}-${step}`">
              <span><b class="dc-step-number">{{ String(index + 1).padStart(2, '0') }}</b>{{ step }}</span><VIcon v-if="index < flow.steps.length - 1" icon="mdi-arrow-right" size="15" />
            </template>
          </div>
          <div v-else-if="flow.flows?.length" class="dc-flow-sub">
            <div v-for="subFlow in flow.flows" :key="`${flow.label}-${subFlow.label}`" class="dc-flow-sub-block">
              <div class="dc-flow-sub-label">{{ subFlow.label }}</div>
              <div class="dc-flow-row dc-flow-row--sub">
                <template v-for="(step, index) in subFlow.steps" :key="`${subFlow.label}-${step}`">
                  <span><b class="dc-step-number">{{ String(index + 1).padStart(2, '0') }}</b>{{ step }}</span><VIcon v-if="index < subFlow.steps.length - 1" icon="mdi-arrow-right" size="15" />
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="dc-stat-grid mb-3">
      <div v-for="card in config.overviewCards" :key="card.title" class="dc-stat" role="button" tabindex="0" :aria-label="'配置' + card.title" @click="config.navigateTo(card.main, card.sub)" @keydown.enter.prevent="config.navigateTo(card.main, card.sub)" @keydown.space.prevent="config.navigateTo(card.main, card.sub)">
        <div class="dc-stat-heading"><span>{{ card.title }}</span><VIcon :icon="card.icon" size="17" /></div>
        <div class="dc-stat-value">{{ card.value }}</div>
        <div class="dc-stat-footer"><span>{{ card.desc }}</span><VIcon icon="mdi-arrow-right" size="16" /></div>
      </div>
    </div>

    <div class="dc-overview-grid">
      <div class="dc-overview-section">
        <div class="dc-section-title">待关注</div>
        <div class="dc-kv"><span>观察队列</span><strong>{{ config.overview?.attention?.pending_observations || 0 }}</strong></div>
        <div class="dc-kv"><span>防刷日志</span><strong>{{ config.overview?.attention?.anti_cheat_logs || 0 }}</strong></div>
        <div class="dc-kv"><span>黑名命中</span><strong>{{ config.overview?.attention?.blacklist_hits || 0 }}</strong></div>
      </div>
      <div class="dc-overview-section">
        <div class="dc-section-title">治理概况</div>
        <div class="dc-kv"><span>忽略条目</span><strong>{{ config.overview?.governance?.ignored_observations || 0 }}</strong></div>
        <div class="dc-kv"><span>订阅记录</span><strong>{{ config.overview?.governance?.subscribe_records || 0 }}</strong></div>
        <div class="dc-kv"><span>防刷日志</span><strong>{{ config.overview?.governance?.anti_cheat_logs || 0 }}</strong></div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dc-pane.dc-pane--overview { min-height: auto; padding: 12px 16px; }
.dc-overview-heading { margin-bottom: 12px; }
.dc-overview-eyebrow { font-size: 11px; color: rgba(var(--v-theme-on-surface), .55); }
.dc-overview-heading h2 { font-size: 22px; line-height: 30px; font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); }
.dc-section-title { font-size: 14px; font-weight: 600; margin-bottom: 8px; color: rgba(var(--v-theme-on-surface), .88); }
.dc-stat-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.dc-stat, .dc-overview-section { border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 8px; padding: 10px; min-width: 0; background: rgba(var(--v-theme-on-surface), .02); }
.dc-stat { display: flex; flex-direction: column; gap: 6px; cursor: pointer; }
.dc-stat:hover { background: rgba(var(--v-theme-on-surface), .04); }
.dc-stat:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: 2px; }
.dc-stat-heading, .dc-stat-footer { display: flex; justify-content: space-between; align-items: center; gap: 6px; font-size: 12px; color: rgba(var(--v-theme-on-surface), .6); }
.dc-stat-value { font-size: 22px; line-height: 30px; font-weight: 600; font-variant-numeric: tabular-nums; }
.dc-stat-footer { margin-top: auto; font-size: 11px; }
.dc-stat-footer span { min-width: 0; overflow-wrap: anywhere; }
.dc-overview-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.dc-flow { display: grid; gap: 8px; }
.dc-flow-block { min-width: 0; }
.dc-flow-label { font-size: 12px; font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); margin-bottom: 5px; }
.dc-flow-sub { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.dc-flow-sub-block { min-width: 0; }
.dc-flow-sub-label { font-size: 11px; font-weight: 600; color: rgba(var(--v-theme-on-surface), .65); margin-bottom: 4px; }
.dc-flow-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; font-size: 11px; color: rgba(var(--v-theme-on-surface), .78); }
.dc-flow-row > span { display: inline-flex; gap: 5px; align-items: center; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 6px; padding: 4px 6px; background: rgba(var(--v-theme-on-surface), .02); }
.dc-step-number { font-weight: 500; color: rgba(var(--v-theme-on-surface), .45); font-variant-numeric: tabular-nums; }
.dc-kv { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 5px 0; font-size: 12px; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .07); }
.dc-kv strong { font-variant-numeric: tabular-nums; }
.dc-kv:last-child { border-bottom: none; }
@container dc-ui (min-width: 761px) and (max-width: 1000px) {
  .dc-stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .dc-stat { gap: 2px; padding: 8px; }
  .dc-flow-sub { grid-template-columns: 1fr; }
}
@media (max-width: 760px) {
  .dc-stat-grid, .dc-overview-grid, .dc-flow-sub { grid-template-columns: 1fr; }
}
@container dc-ui (max-width: 760px) {
  .dc-stat-grid, .dc-overview-grid, .dc-flow-sub { grid-template-columns: 1fr; }
}
</style>
