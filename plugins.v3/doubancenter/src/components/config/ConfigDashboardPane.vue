<script setup>
import { useId } from 'vue'
import { useSingleLineSelection } from './useConfigForm'
const props = defineProps({ config: { type: Object, required: true } })
const controlId = useId()
const selection = useSingleLineSelection(() => props.config.form.dashboard_rank_keys)
</script>
<template>
  <div v-show="config.activeSub === 'view'" class="dc-pane">
    <div class="dc-section-heading"><div class="dc-section-title">仪表盘选择</div>
      <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="仪表显示说明" aria-label="仪表显示说明">?</VBtn></template>
        <VCard class="pa-3" max-width="320">仪表盘最多显示 6 个已启用榜单；未启用的已选榜单保留选择。发现页入口在保存配置并刷新 MoviePilot 后生效。</VCard>
      </VMenu>
    </div>
    <div class="dc-switch-group"><div class="dc-switch-row">
      <span :id="controlId + '-discovery'">启用发现页面</span><VSwitch v-model="config.form.discovery_page_enabled" :aria-labelledby="controlId + '-discovery'" color="success" density="compact" inset hide-details class="dc-switch-control" />
    </div></div>
    <VRow class="dc-form-grid"><VCol cols="12" class="dc-form-col dc-form-col--full">
      <VSelect :ref="element => selection.select = element" v-model="config.form.dashboard_rank_keys" label="仪表盘榜单" :items="config.rankDefs.filter(rank => config.form.rank_configs?.[rank.key]?.enabled || config.form.dashboard_rank_keys.includes(rank.key)).map(rank => ({ title: rank.name, value: rank.key }))" multiple clearable density="compact" variant="outlined" hide-details class="dc-multi-select" @update:model-value="config.limitDashboardRanks">
        <template #selection="{ index }"><span v-if="index === 0" class="dc-selection">
          <span v-for="key in config.form.dashboard_rank_keys.slice(0, selection.selectionLimit)" :key="key" class="dc-selection-name" :title="config.rankDefs.find(rank => rank.key === key)?.name || key">{{ config.rankDefs.find(rank => rank.key === key)?.name || key }}</span>
          <span v-if="selection.hiddenCount" class="dc-selection-count">+{{ selection.hiddenCount }}</span>
        </span></template>
      </VSelect>
    </VCol></VRow>
  </div>
</template>
