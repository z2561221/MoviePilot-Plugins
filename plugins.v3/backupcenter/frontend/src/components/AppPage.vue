<script setup>
import { ref, watch } from 'vue'
import Config from './Config.vue'
import Page from './Page.vue'
import { getPluginConfig, savePluginConfig } from './api'

import { usePluginHost } from '../host.js'
import { isRequestCancellation } from './api'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: 'BackupCenter' },
})
const host = usePluginHost(props, { onBack: () => { if (settingsDialog.value && !savingSettings.value && !loadingSettings.value) { settingsDialog.value = false; return true }; return false } })

const requestSequences = { openSettings: 0, saveSettings: 0 }
const settingsDialog = ref(false)
const loadingSettings = ref(false)
const savingSettings = ref(false)
const settingsConfig = ref({})
const pageKey = ref(0)
const snackbar = ref({ show: false, message: '', color: 'success' })

async function openSettings() {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.openSettings
  const current = () => owner.current() && sequence === requestSequences.openSettings
  loadingSettings.value = true
  try {
    const result = await getPluginConfig(owner.api, owner.pluginId)
    if (!current()) return
    if (!current()) return
    settingsConfig.value = result
    settingsDialog.value = true
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置加载失败', color: 'error' }
  } finally {
    if (!current()) return
    loadingSettings.value = false
  }
}

async function saveSettings(config) {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.saveSettings
  const current = () => owner.current() && sequence === requestSequences.saveSettings
  savingSettings.value = true
  try {
    await savePluginConfig(owner.api, owner.pluginId, config)
    if (!current()) return
    settingsConfig.value = { ...(config || {}) }
    settingsDialog.value = false
    pageKey.value += 1
    snackbar.value = { show: true, message: '设置已保存', color: 'success' }
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置保存失败', color: 'error' }
  } finally {
    if (!current()) return
    savingSettings.value = false
  }
}
watch(() => [host.sdk, host.api, host.pluginId], () => {
  settingsDialog.value = loadingSettings.value = savingSettings.value = false
  settingsConfig.value = {}
  snackbar.value.show = false
  pageKey.value += 1
}, { flush: 'sync' })
</script>

<template>
  <main class="bc-app-page">
    <Page
      :key="`${host.pluginId}-${props.navKey}-${pageKey}`"
      :host-sdk="host.sdk"
      :api="host.api"
      :plugin-id="host.pluginId"
      :show-close="false"
      show-settings
      @switch="openSettings"
    />

    <VDialog v-model="settingsDialog" max-width="1160" :persistent="savingSettings || loadingSettings">
      <VProgressLinear v-if="loadingSettings" indeterminate color="primary" />
      <Config
        v-if="!loadingSettings"
        :host-sdk="host.sdk"
      :api="host.api"
        :plugin-id="host.pluginId"
        :initial-config="settingsConfig"
        @save="saveSettings"
        @close="settingsDialog = false"
      />
    </VDialog>

    <VSnackbar v-model="snackbar.show" :color="snackbar.color" timeout="5000">
      {{ snackbar.message }}
    </VSnackbar>
  </main>
</template>

<style scoped>
.bc-app-page { width: 100%; min-width: 0; overflow: hidden; }
</style>
