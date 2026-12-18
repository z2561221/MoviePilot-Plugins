<script setup>
import { onMounted, useId } from 'vue'
import ConfigDashboardPane from './config/ConfigDashboardPane.vue'
import ConfigFolioPane from './config/ConfigFolioPane.vue'
import ConfigOverviewPane from './config/ConfigOverviewPane.vue'
import ConfigRankPane from './config/ConfigRankPane.vue'
import { useConfigForm } from './config/useConfigForm'
import { usePluginHost } from '../host.js'
const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'DoubanCenter' },
  sourcePluginId: { type: String, default: '' },
  show_switch: { type: Boolean, default: true },
  initialConfig: { type: Object, default: () => ({}) },
})
const host = usePluginHost(props, { onBack: () => {
    if (config.deleteDialog) { config.deleteDialog = false; return true }
    return false
  } })
const emit = defineEmits(['save', 'close', 'switch', 'layout'])
const controlId = useId()
const config = useConfigForm({
  api: () => host.api, hostSdk: () => host.sdk, pluginId: () => host.pluginId,
  initialConfig: () => props.initialConfig, emit,
})
onMounted(() => {
  emit('layout', { maxWidth: '76rem' })
  config.loadSavedConfig(); config.loadOverview()
})
</script>
<template>
  <div class="dc-config dc-ui">
    <VCard flat class="dc-card">
      <VToolbar density="comfortable" height="64" class="dc-toolbar">
        <VIcon icon="mdi-book-open-page-variant-outline" size="20" class="ms-3 me-2 dc-toolbar-brand" />
        <div class="dc-toolbar-title">豆瓣中心</div><VSpacer />
        <div class="dc-toolbar-actions">
          <div class="dc-toolbar-main-switch">
            <span :id="`${controlId}-enabled`" class="dc-toolbar-switch-label">启用插件</span>
            <VSwitch v-model="config.form.enabled" :aria-labelledby="`${controlId}-enabled`" color="success" density="compact" hide-details inset class="dc-toolbar-switch" />
          </div>
          <VBtn v-if="props.show_switch" icon="mdi-chart-box-outline" variant="text" size="40" title="查看详情" aria-label="查看详情" class="dc-toolbar-action" @click="emit('switch')" />
        </div>
      </VToolbar>
      <VDivider />
      <div class="dc-progress-slot"><VProgressLinear v-show="config.loadingOverview || config.loadingConfig" indeterminate color="primary" height="2" aria-label="正在读取配置" /></div>
      <div class="dc-body">
        <nav class="dc-nav">
          <VList density="compact" nav class="dc-nav-list">
            <template v-for="(item, index) in config.mainTabs" :key="item.key">
            <div v-if="index <= 1" class="dc-nav-heading">{{ index === 0 ? '概览' : '业务配置' }}</div>
            <VListItem :active="config.activeMain === item.key" color="primary" rounded="lg" class="dc-nav-item" @click="config.selectMain(item.key)">
              <template #prepend><VIcon :icon="item.icon" class="dc-nav-icon" /></template>
              <VListItemTitle class="dc-nav-title">{{ item.title }}</VListItemTitle>
            </VListItem></template>
          </VList>
        </nav>
        <section class="dc-content">
          <div v-if="config.currentSubs.length > 1" class="dc-subtabs" role="group" aria-label="子标签">
            <button v-for="sub in config.currentSubs" :key="sub.key" type="button" class="dc-subtab" :class="{ 'dc-subtab--active': config.activeSub === sub.key }" :aria-pressed="config.activeSub === sub.key" @click="config.activeSub = sub.key"><VIcon :icon="sub.icon" size="18" class="mr-1" />{{ sub.title }}</button>
          </div>
          <VDivider v-if="config.currentSubs.length > 1" />
          <VAlert v-if="config.configError" type="error" variant="tonal" density="compact"><span>{{ config.configError }}</span><VBtn variant="text" size="small" @click="config.loadSavedConfig">重试</VBtn></VAlert>
          <div class="dc-window" :class="{ 'dc-window--overview': config.activeMain === 'overview', 'dc-window--list': config.activeSub === 'list' }">
            <ConfigOverviewPane v-show="config.activeSub === 'overview'" :config="config" />
            <ConfigRankPane :config="config" />
            <ConfigFolioPane :config="config" />
            <ConfigDashboardPane :config="config" />
          </div>
        </section>
      </div>
      <VDivider />
      <VCardActions class="dc-actions"><VSpacer /><VBtn variant="text" class="dc-action-btn" @click="emit('close')">取消</VBtn><VBtn color="primary" variant="flat" prepend-icon="mdi-content-save-outline" class="dc-action-btn dc-action-btn--save" @click="config.saveConfig">保存配置</VBtn></VCardActions>
    </VCard>
  </div>
</template>
<style scoped>
.dc-config.dc-ui { container: dc-ui / inline-size; width: 100%; max-width: 100%; padding: 0; background: transparent; }
.dc-ui .dc-card.dc-card { width: 100%; height: min(860px, calc(100dvh - 48px)); display: flex; flex-direction: column; border-radius: 0; border: 0; overflow: hidden; background: transparent; }
.dc-ui .dc-toolbar.dc-toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; padding-right: 8px; background: transparent; }
.dc-toolbar-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 18px; font-weight: 600; line-height: 24px; }
.dc-toolbar-actions { display: flex; flex: 0 0 auto; flex-wrap: nowrap; align-items: center; gap: 4px; min-height: 40px; }
.dc-toolbar-main-switch { display: inline-flex; align-items: center; gap: 6px; flex: 0 0 auto; white-space: nowrap; }
.dc-toolbar-switch-label { font-size: 13px; }
.dc-ui .dc-toolbar-switch.dc-toolbar-switch { flex: 0 0 auto; width: auto; align-self: center; margin-block: 0; padding-block: 0; }
.dc-ui .dc-toolbar-action.dc-toolbar-action { flex: 0 0 40px; width: 40px; min-width: 40px; height: 40px; }
.dc-progress-slot { height: 2px; flex: 0 0 2px; }
.dc-body { flex: 1 1 auto; min-height: 0; display: flex; }
.dc-nav { width: 160px; flex: 0 0 160px; min-height: 0; overflow-y: auto; border-right: 1px solid rgba(var(--v-theme-on-surface), .07); background: rgba(var(--v-theme-on-surface), .02); }
.dc-nav-heading { padding: 8px 16px 4px; font-size: 10px; color: rgba(var(--v-theme-on-surface), .5); }
.dc-ui .dc-nav-list.dc-nav-list { width: 100%; background: transparent; padding: 4px 0; }
.dc-ui .dc-nav-item.dc-nav-item { min-height: 40px; margin: 2px 8px; }
.dc-nav-title { white-space: nowrap; font-size: 13px; }
.dc-content { flex: 1 1 auto; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.dc-subtabs { flex: 0 0 auto; display: flex; flex-wrap: nowrap; gap: 4px; margin: 8px 12px; padding: 3px; border-radius: 11px; background: rgba(var(--v-theme-on-surface), .02); border: 1px solid rgba(var(--v-theme-on-surface), .07); }
.dc-subtab { display: inline-flex; align-items: center; padding: 6px 14px; border-radius: 8px; font-size: 13px; font-weight: 500; color: rgba(var(--v-theme-on-surface), .7); background: transparent; border: none; cursor: pointer; white-space: nowrap; }
.dc-subtab:hover { background: rgba(var(--v-theme-on-surface), .04); }
.dc-subtab--active { background: rgba(var(--v-theme-on-surface), .06); color: rgba(var(--v-theme-on-surface), .88); font-weight: 600; }
.dc-window { flex: 1 1 auto; min-height: 0; overflow-y: hidden; } .dc-window--list { overflow-y: auto; }
.dc-nav, .dc-window, .dc-subtabs { scrollbar-width: none; }
.dc-nav::-webkit-scrollbar, .dc-window::-webkit-scrollbar, .dc-subtabs::-webkit-scrollbar { display: none; }
.dc-ui .dc-actions.dc-actions { flex: 0 0 auto; padding: 10px 18px; gap: 8px; }
.dc-ui :deep(.dc-pane) { min-height: 100%; padding: 18px 20px; }
.dc-ui :deep(.dc-section-title) { font-size: 14px; font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); }
.dc-ui :deep(.dc-section-heading) { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 18px; }
.dc-ui :deep(.dc-switch-group) { margin-bottom: 18px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); }
.dc-ui :deep(.dc-switch-row) { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 16px; padding: 6px 14px; font-size: 13px; }
.dc-ui :deep(.dc-switch-row + .dc-switch-row) { border-top: 1px solid rgba(var(--v-theme-on-surface), .07); }
.dc-ui :deep(.dc-switch-control.dc-switch-control) { flex: 0 0 auto; width: auto; justify-self: end; margin: 0; padding: 0; }
.dc-ui :deep(.dc-form-grid.dc-form-grid) { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; gap: 16px; margin: 0; }
.dc-ui :deep(.dc-form-grid.dc-form-grid + .dc-form-grid) { margin-top: 16px; }
.dc-ui :deep(.dc-form-grid > .dc-form-col.dc-form-col) { width: auto; max-width: none; min-width: 0; padding: 0; }
.dc-ui :deep(.dc-form-col--full.dc-form-col--full) { grid-column: 1 / -1; }
.dc-ui :deep(.dc-multi-select.dc-multi-select) { min-width: 0; }
.dc-ui :deep(.dc-multi-select.dc-multi-select [data-no-activator]) { height: 40px; min-height: 40px; max-height: 40px; flex-wrap: nowrap; overflow: hidden; padding-block: 0; }
.dc-ui :deep(.dc-multi-select.dc-multi-select [data-no-activator] > div) { min-width: 0; max-width: calc(100% - 2px); margin-block: 0; flex: 0 1 auto; white-space: nowrap; }
.dc-ui :deep(.dc-selection) { display: inline-flex; align-items: center; gap: 4px; min-width: 0; max-width: 100%; height: 40px; white-space: nowrap; }
.dc-ui :deep(.dc-selection-name) { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dc-ui :deep(.dc-selection-count) { flex: 0 0 auto; font-variant-numeric: tabular-nums; }
@media (max-width: 760px) { .dc-ui .dc-card.dc-card { height: min(860px, calc(100dvh - 16px)); } }
@media (max-width: 760px) {
  .dc-toolbar-brand, .dc-nav-heading { display: none; }
  .dc-toolbar-title { margin-left: 12px; font-size: 16px; }
  .dc-body { flex-direction: column; }
  .dc-nav { width: 100%; flex: 0 0 auto; border-right: none; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .07); overflow-x: auto; overflow-y: hidden; }
  .dc-ui .dc-nav-list.dc-nav-list { display: flex; flex-wrap: nowrap; gap: 6px; min-width: max-content; padding: 8px 12px; }
  .dc-ui .dc-nav-item.dc-nav-item { flex: 0 0 auto; min-width: 96px; margin: 0; padding-inline: 10px; }
  .dc-subtabs { overflow-x: auto; overflow-y: hidden; }
  .dc-subtab { flex: 0 0 auto; padding: 6px 12px; }
  .dc-window { overflow-y: auto; }
  .dc-ui :deep(.dc-pane) { padding: 12px; }
  .dc-ui :deep(.dc-form-grid.dc-form-grid) { grid-template-columns: minmax(0, 1fr); gap: 12px; }
}
@container dc-ui (max-width: 760px) {
  .dc-toolbar-brand, .dc-nav-heading { display: none; }
  .dc-toolbar-title { margin-left: 12px; font-size: 16px; }
  .dc-body { flex-direction: column; }
  .dc-nav { width: 100%; flex: 0 0 auto; border-right: none; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .07); overflow-x: auto; overflow-y: hidden; }
  .dc-ui .dc-nav-list.dc-nav-list { display: flex; flex-wrap: nowrap; gap: 6px; min-width: max-content; padding: 8px 12px; }
  .dc-ui .dc-nav-item.dc-nav-item { flex: 0 0 auto; min-width: 96px; margin: 0; padding-inline: 10px; }
  .dc-subtabs { overflow-x: auto; overflow-y: hidden; }
  .dc-subtab { flex: 0 0 auto; padding: 6px 12px; }
  .dc-window { overflow-y: auto; }
  .dc-ui :deep(.dc-pane) { padding: 12px; }
  .dc-ui :deep(.dc-form-grid.dc-form-grid) { grid-template-columns: minmax(0, 1fr); gap: 12px; }
}
@media (max-height: 800px) { .dc-window { overflow-y: auto; } }
</style>
