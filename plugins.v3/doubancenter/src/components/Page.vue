<script setup>
import { useManagementPermissions } from './useManagementPermissions'
import { onMounted } from 'vue'
import PageActionDialog from './page/PageActionDialog.vue'
import PageContent from './page/PageContent.vue'
import { usePageRuntime } from './page/usePageRuntime'

import { usePluginHost } from '../host.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'DoubanCenter' },
  sourcePluginId: { type: String, default: '' },
  nativeSubscribe: { type: Function, default: null },
  appPage: { type: Boolean, default: false },
  showSettings: { type: Boolean, default: false },
  show_switch: { type: Boolean, default: true },
})
const host = usePluginHost(props, { onBack: () => {
    if (page.blacklistDialog) { page.blacklistDialog = false; return true }
    if (page.showDialog) { page.showDialog = false; return true }
    if (page.archivePage) { page.closeArchivePage(); return true }
    return false
  } })
const { canManage, permissionError } = useManagementPermissions(() => host.api, () => host.pluginId || 'DoubanCenter')

const emit = defineEmits(['close', 'switch', 'layout'])

const page = usePageRuntime({
  api: () => host.api,
  hostSdk: () => host.sdk,
  pluginId: () => host.pluginId,
  nativeSubscribe: () => host.nativeSubscribe,
  canManage: () => canManage.value,
})

onMounted(() => { emit('layout', { maxWidth: '84rem' }); page.loadAll() })
</script>

<template>
  <VCard flat class="dc-page" :class="{ 'dc-page--app': props.appPage, 'dc-page--archive': page.archivePage }">
    <VToolbar density="comfortable" height="64" class="dc-page-toolbar">
      <VIcon icon="mdi-book-open-page-variant-outline" size="20" class="ms-3 me-2 dc-page-icon" />
      <div class="dc-page-heading">{{ page.archivePage ? '豆瓣中心 · 归档记录' : (props.appPage ? '豆瓣中心' : '豆瓣中心 · 运行详情') }}</div>
      <VSpacer />
      <div class="dc-page-toolbar-actions">
        <VBtn :icon="page.archivePage ? 'mdi-arrow-left' : 'mdi-archive-outline'" variant="text" size="40" class="dc-toolbar-action" :title="page.archivePage ? '返回' : '归档'" :aria-label="page.archivePage ? '返回' : '归档'" :color="page.archivePage ? 'primary' : undefined" @click="page.archivePage ? page.closeArchivePage() : page.openArchivePage()" />
        <VBtn icon="mdi-refresh" variant="text" size="40" class="dc-toolbar-action" title="刷新" aria-label="刷新" :loading="page.loading" @click="page.archivePage ? page.loadArchive() : page.loadAll()" />
        <VBtn v-if="props.show_switch && (props.showSettings || !props.appPage)" icon="mdi-cog-outline" variant="text" size="40" class="dc-toolbar-action" title="设置" aria-label="设置" :disabled="!canManage" @click="emit('switch')" />
        <VBtn v-if="!props.appPage" icon="mdi-close" variant="text" size="40" class="dc-toolbar-action" title="关闭" aria-label="关闭" @click="host.close(() => emit('close'))" />
      </div>
    </VToolbar>
    <VDivider />
    <div class="dc-progress-slot"><VProgressLinear v-if="page.loading" indeterminate color="primary" height="2" aria-label="正在刷新" /></div>
    <VCardText class="pa-3 dc-flow">
      <VAlert v-if="!canManage" type="info" variant="tonal" density="compact" class="dc-load-alert">{{ permissionError || '当前为只读模式，记录维护需要管理员权限。' }}</VAlert>
      <VAlert v-if="page.loadError" type="warning" variant="tonal" density="compact" class="dc-load-alert">
        <div class="dc-load-alert__content"><span>{{ page.loadError }}</span><VBtn variant="text" size="small" prepend-icon="mdi-refresh" class="text-none" :loading="page.loading" @click="page.archivePage ? page.loadArchive() : page.loadAll()">重试</VBtn></div>
      </VAlert>
      <div v-if="page.actionMessage" class="dc-action-message" :class="page.actionOk ? 'text-success' : 'text-error'">{{ page.actionMessage }}</div>
      <PageContent :page="page" :can-manage="canManage" />
    </VCardText>
    <PageActionDialog :page="page" />
  </VCard>
</template>

<style scoped>
.dc-page { container: dc-page / inline-size; background: transparent; width: 100%; border-radius: 16px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); overflow: hidden; font-variant-numeric: tabular-nums; }
.dc-page.dc-page.dc-page { background: transparent; }
.dc-page--app { min-height: calc(100dvh - 104px); border-radius: 12px; border: 1px solid rgba(var(--v-theme-on-surface), 0.07); }
.dc-page.dc-page--app.dc-page--app { border-radius: 12px; border: 1px solid rgba(var(--v-theme-on-surface), 0.07); }
.dc-page--archive { height: clamp(640px, calc(100dvh - 48px), 860px); max-height: calc(100dvh - 16px); display: flex; flex-direction: column; }
.dc-page--app.dc-page--archive { height: calc(100dvh - 104px); max-height: none; min-height: 0; }
.dc-page .dc-page-toolbar.dc-page-toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; background: transparent; padding-right: 8px; }
.dc-progress-slot { height: 2px; flex: 0 0 2px; }
.dc-page-heading { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 18px; font-weight: 600; line-height: 24px; color: rgba(var(--v-theme-on-surface), 0.88); }
.dc-page-toolbar-actions { display: flex; align-items: center; flex: 0 0 auto; flex-wrap: nowrap; gap: 4px; }
.dc-page .dc-toolbar-action.dc-toolbar-action { flex: 0 0 40px; width: 40px; min-width: 40px; height: 40px; }
.dc-flow { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.dc-page--archive .dc-flow { flex: 1 1 auto; min-height: 0; overflow-y: auto; align-content: start; scrollbar-width: none; -ms-overflow-style: none; }
.dc-page--archive .dc-flow::-webkit-scrollbar { display: none; }
.dc-action-message { grid-column: 1 / -1; border: 1px solid currentColor; border-radius: 8px; padding: 7px 10px; margin-bottom: 0; font-size: 12px; background: rgba(var(--v-theme-on-surface), .018); }
.dc-load-alert { grid-column: 1 / -1; }
.dc-load-alert__content { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; font-size: 12px; }
.dc-load-alert__content span { min-width: 0; overflow-wrap: anywhere; }
@media (max-width: 760px) {
  .dc-page-toolbar { min-height: 56px; padding-inline: 4px; }
  .dc-page-icon { display: none; }
  .dc-page-heading { flex: 1 1 auto; max-width: none; font-size: 16px; }
  .dc-flow { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 360px) {
  .dc-flow { grid-template-columns: 1fr; }
}
</style>
