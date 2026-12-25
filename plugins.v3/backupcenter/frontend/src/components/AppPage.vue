<script setup>
import { ref, watch } from 'vue'
import Config from './Config.vue'
import Page from './Page.vue'
import { getPluginConfig, isRequestCancellation, savePluginConfig } from './api'
import { usePluginHost } from '../host.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: 'BackupCenter' },
  sourcePluginId: { type: String, default: '' },
})
const emit = defineEmits(['layout'])
const host = usePluginHost(props, { onBack: closeSettings })

const requestSequences = { openSettings: 0, saveSettings: 0 }
const settingsDialog = ref(false)
const loadingSettings = ref(false)
const savingSettings = ref(false)
const settingsConfig = ref({})
const settingsWidth = ref('76rem')
const pageKey = ref(0)
const snackbar = ref({ show: false, message: '', color: 'success' })

function closeSettings() {
  if (!settingsDialog.value) return false
  if (!savingSettings.value) settingsDialog.value = false
  return true
}

function configLayout(layout) {
  settingsWidth.value = typeof layout?.maxWidth === 'string' && layout.maxWidth.trim() || '76rem'
}

async function openSettings() {
  if (!host.active) return
  const owner = host.capture()
  const sequence = ++requestSequences.openSettings
  const current = () => owner.current() && sequence === requestSequences.openSettings
  loadingSettings.value = true
  try {
    const result = await getPluginConfig(owner.api, owner.pluginId)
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
  if (!host.active || savingSettings.value) return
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
      :refresh-key="pageKey"
      :host-sdk="host.sdk"
      :api="host.api"
      :plugin-id="host.pluginId"
      :source-plugin-id="props.sourcePluginId"
      :nav-key="props.navKey"
      :show-close="false"
      show-settings
      @switch="openSettings"
      @layout="emit('layout', $event)"
    />

    <VDialog v-model="settingsDialog" :max-width="settingsWidth" :persistent="savingSettings || loadingSettings">
      <VCard class="bc-settings-card">
      <Config
        v-if="settingsDialog"
        :host-sdk="host.sdk"
        :api="host.api"
        :plugin-id="host.pluginId"
        :source-plugin-id="props.sourcePluginId"
        :show_switch="false"
        :initial-config="settingsConfig"
        @layout="configLayout"
        @save="saveSettings"
        @close="closeSettings"
      >
        <template #dialog-close><span><VBtn icon="mdi-close" variant="text" size="small" title="关闭" aria-label="关闭" :disabled="savingSettings" @click="closeSettings" /></span></template>
      </Config>
      </VCard>
    </VDialog>

    <VSnackbar v-model="snackbar.show" :color="snackbar.color" timeout="5000">
      {{ snackbar.message }}
    </VSnackbar>
  </main>
</template>

<style scoped>
.bc-app-page { width: 100%; min-width: 0; overflow: hidden; }
</style>
