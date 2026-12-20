<script setup>
import { isApiRequestCancellation } from './api'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { clearRankCache } from './rankCache.js'
import Config from './HostConfig.vue'
import Page from './HostPage.vue'
import { savePluginConfig } from './api'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  nativeSubscribe: { type: Function, default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
})

const settingsDialog = ref(false)
const configDialogMaxWidth = ref('76rem')
function handleConfigLayout(payload) {
  configDialogMaxWidth.value = typeof payload?.maxWidth === 'string' && payload.maxWidth.trim()
    ? payload.maxWidth.trim() : '76rem'
}
const savingSettings = ref(false)
const settingsConfig = ref({})
const pageKey = ref(0)
const snackbar = ref({ show: false, message: '', color: 'success' })
const hostScrollLockClass = 'ar-app-page-host-lock'
let hostScrollLocked = false
let disposed = false
onBeforeUnmount(() => { disposed = true })

function lockHostScroll() {
  if (typeof document === 'undefined' || hostScrollLocked) return
  const root = document.documentElement
  const currentLocks = Number.parseInt(root.dataset.agentRankScrollLocks || '0', 10) || 0
  root.dataset.agentRankScrollLocks = String(currentLocks + 1)
  root.classList.add(hostScrollLockClass)
  document.body?.classList.add(hostScrollLockClass)
  hostScrollLocked = true
}

function unlockHostScroll() {
  if (typeof document === 'undefined' || !hostScrollLocked) return
  const root = document.documentElement
  const currentLocks = Number.parseInt(root.dataset.agentRankScrollLocks || '0', 10) || 0
  const nextLocks = Math.max(0, currentLocks - 1)
  if (nextLocks > 0) {
    root.dataset.agentRankScrollLocks = String(nextLocks)
  } else {
    delete root.dataset.agentRankScrollLocks
    root.classList.remove(hostScrollLockClass)
    document.body?.classList.remove(hostScrollLockClass)
  }
  hostScrollLocked = false
}

onMounted(lockHostScroll)
onBeforeUnmount(unlockHostScroll)

function openSettings(config = {}) {
  settingsConfig.value = { ...(config || {}) }
  settingsDialog.value = true
}

async function saveSettings(config) {
  if (disposed || savingSettings.value) return
  const owner = { api: props.api, pluginId: props.pluginId, sdk: props.hostSdk }
  const current = () => !disposed && owner.api === props.api && owner.pluginId === props.pluginId && owner.sdk === props.hostSdk
  savingSettings.value = true
  try {
    await savePluginConfig(props.api, props.pluginId, config)
    if (!current()) return
    clearRankCache(props.api, props.pluginId)
    settingsConfig.value = { ...(config || {}) }
    settingsDialog.value = false
    pageKey.value += 1
    snackbar.value = { show: true, message: '设置已保存', color: 'success' }
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    snackbar.value = {
      show: true,
      message: error?.message || '设置保存失败',
      color: 'error',
    }
  } finally {
    if (!disposed) savingSettings.value = false
  }
}
function handleBack() {
  if (savingSettings.value) return true
  if (settingsDialog.value) {
    settingsDialog.value = false
    return true
  }
  return false
}
defineExpose({ handleBack })
</script>

<template>
  <div class="ar-app-page" :data-nav-key="navKey" :data-plugin-id="pluginId">
    <Page
      :key="pageKey"
      :surface="'discovery'"
      :host-sdk="hostSdk"
      :api="api"
      :native-subscribe="nativeSubscribe"
      :plugin-id="pluginId"
      :source-plugin-id="sourcePluginId"
      :show-close="false"
      @switch="openSettings"
    />

    <VDialog v-model="settingsDialog" :max-width="configDialogMaxWidth" :persistent="savingSettings">
      <VCard class="ar-app-page__settings-card" rounded="lg" variant="flat">
        <Config
          :host-sdk="hostSdk"
          :api="api"
          :plugin-id="pluginId"
          :source-plugin-id="sourcePluginId"
          :initial-config="settingsConfig"
          :saving="savingSettings"
          :show-switch="false"
          @layout="handleConfigLayout"
          @save="saveSettings"
          @close="!savingSettings && (settingsDialog = false)"
        />
      </VCard>
    </VDialog>

    <VSnackbar v-model="snackbar.show" :color="snackbar.color" timeout="5000">
      {{ snackbar.message }}
    </VSnackbar>
  </div>
</template>

<style scoped>
.ar-app-page {
  width: 100%;
  min-width: 0;
  overflow: visible;
}

.ar-app-page__settings-card.ar-app-page__settings-card.ar-app-page__settings-card {
  background: rgb(var(--v-theme-surface));
  border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
  min-height: 0;
  overflow: hidden;
}

@media (max-width: 760px) {
  :global(.ar-app-page-host-lock) {
    overflow-y: hidden !important;
    overscroll-behavior-y: none;
  }

  :global(.ar-app-page-host-lock .layout-footer) {
    display: none !important;
  }
}
</style>
