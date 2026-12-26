<script setup>
import { ref } from 'vue'
import Config from './Config.vue'
import DiscoveryContent from './discovery/DiscoveryContent.vue'
import { useManagementPermissions } from './useManagementPermissions'
import { getPluginConfig, savePluginConfig, isApiRequestCancellation } from './api'
import { useRequestScope } from './useRequestScope'

import { usePluginHost } from '../host.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  nativeSubscribe: { type: Function, default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: 'DoubanCenter' },
  sourcePluginId: { type: String, default: '' },
})
const host = usePluginHost(props, { onBack: () => {
    if (settingsDialog.value) {
      settingsDialog.value = false; return true
    }
    if (discoveryContent.value?.closeOverlays()) return true
    return false
  } })
const discoveryContent = ref(null)
const { canManage } = useManagementPermissions(() => host.api, () => host.pluginId)

const configDialogMaxWidth = ref('76rem')
function onConfigLayout(layout) {
  if (typeof layout?.maxWidth === 'string' && layout.maxWidth.trim()) configDialogMaxWidth.value = layout.maxWidth.trim()
}
const settingsDialog = ref(false)
const loadingSettings = ref(false)
const savingSettings = ref(false)
const settingsConfig = ref({})
const pageKey = ref(0)
const snackbar = ref({ show: false, message: '', color: 'success' })
const requestScope = useRequestScope(() => [host.sdk, host.api, host.pluginId], () => {
  settingsDialog.value = false
  loadingSettings.value = false
  savingSettings.value = false
  snackbar.value.show = false
  settingsConfig.value = {}
})

async function openSettings() {
  if (!canManage.value || loadingSettings.value || !requestScope.isActive()) return
  const current = requestScope.capture()
  loadingSettings.value = true
  try {
    const config = await getPluginConfig(host.api, host.pluginId)
    if (!current()) return
    settingsConfig.value = config
    settingsDialog.value = true
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置加载失败', color: 'error' }
  } finally {
    if (current()) loadingSettings.value = false
  }
}

async function saveSettings(config) {
  if (!canManage.value || savingSettings.value || !requestScope.isActive()) return
  const current = requestScope.capture()
  savingSettings.value = true
  try {
    await savePluginConfig(host.api, host.pluginId, config)
    if (!current()) return
    settingsConfig.value = { ...(config || {}) }
    settingsDialog.value = false
    pageKey.value += 1
    snackbar.value = { show: true, message: '设置已保存', color: 'success' }
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置保存失败', color: 'error' }
  } finally {
    if (current()) savingSettings.value = false
  }
}
</script>

<template>
  <main class="dc-app-page">
    <DiscoveryContent
      ref="discoveryContent"
      :key="`${host.pluginId}-${props.navKey}-${pageKey}`"
      :host-sdk="host.sdk"
      :api="host.api"
      :plugin-id="host.pluginId"
      :source-plugin-id="props.sourcePluginId"
      :native-subscribe="host.nativeSubscribe"
      @open-settings="openSettings"
    />

    <VDialog v-model="settingsDialog" :max-width="configDialogMaxWidth" :persistent="savingSettings || loadingSettings">
      <VCard class="dc-settings-dialog-card" rounded="lg">
        <div class="dc-progress-slot"><VProgressLinear v-if="loadingSettings" indeterminate color="primary" height="2" /></div>
        <Config
          v-if="!loadingSettings"
          :host-sdk="host.sdk"
          :api="host.api"
          :plugin-id="host.pluginId"
          :source-plugin-id="props.sourcePluginId"
          :initial-config="settingsConfig"
          :show_switch="false"
          @layout="onConfigLayout"
          @save="saveSettings"
          @close="settingsDialog = false"
        />
      </VCard>
    </VDialog>

    <VSnackbar v-model="snackbar.show" :color="snackbar.color" timeout="5000">
      {{ snackbar.message }}
    </VSnackbar>
  </main>
</template>

<style scoped>
.dc-app-page { width: 100%; min-width: 0; padding: 0; background: transparent; }
.dc-settings-dialog-card.dc-settings-dialog-card { background: rgb(var(--v-theme-surface)); overflow: hidden; border: 1px solid rgba(var(--v-theme-on-surface), 0.08); }
.dc-progress-slot { height: 2px; flex: 0 0 2px; }
</style>
