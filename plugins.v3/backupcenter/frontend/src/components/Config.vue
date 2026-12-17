<script setup>
import { computed, onDeactivated, onMounted, reactive, ref, useId, watch } from 'vue'
import { getPluginApi, isRequestCancellation, postPluginApi } from './api'
import { usePluginHost } from '../host.js'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'BackupCenter' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
  show_switch: { type: Boolean, default: true },
})
const emit = defineEmits(['save', 'close', 'switch', 'layout'])
const host = usePluginHost(props, { onResume: loadSecretStatus })
const controlId = useId()
const activeMain = ref('overview')
const activeSub = ref('overview')
const mainTabs = [
  { key: 'overview', group: '概览', title: '运行总览', icon: 'mdi-view-dashboard-outline' },
  { key: 'settings', group: '策略配置', title: '备份策略', icon: 'mdi-tune-variant' },
]
const subTabs = {
  overview: [{ key: 'overview', title: '运行总览' }],
  settings: [{ key: 'basic', title: '基础设置' }, { key: 'advanced', title: '高级选项' }],
}
const currentSubs = computed(() => subTabs[activeMain.value])
const scopeGroups = [
  { title: '配置', items: [['mp_settings', 'MoviePilot 设置'], ['app_env', '环境变量（app.env）'], ['plugin_settings', '插件设置'], ['cookies', '登录 Cookie']] },
  { title: '数据', items: [['plugin_data', '插件保存的数据（PluginData）'], ['plugin_files', '插件文件和缓存']] },
]
const defaultScope = { mp_settings: false, plugin_settings: true, plugin_data: true, plugin_files: true, app_env: false, cookies: false }

function persistedFields(value = {}) {
  let cron = value.auto_backup_cron || '0 3 * * 6'
  if (!value.auto_backup_cron && /^([01]\d|2[0-3]):[0-5]\d$/.test(value.auto_backup_time || '')) {
    const [hour, minute] = value.auto_backup_time.split(':')
    cron = `${Number(minute)} ${Number(hour)} * * 6`
  }
  return {
    enabled: Boolean(value.enabled ?? true), auto_backup_enabled: Boolean(value.auto_backup_enabled),
    auto_backup_cron: cron, retention_count: Number(value.retention_count ?? 5),
    auto_backup_scope: Object.fromEntries(Object.entries(defaultScope).map(([key, fallback]) => [key, Boolean(value.auto_backup_scope?.[key] ?? fallback)])),
  }
}

const form = reactive(persistedFields())
const baseline = ref('')
const isDirty = computed(() => JSON.stringify(form) !== baseline.value)
const autoScopeCount = computed(() => Object.values(form.auto_backup_scope).filter(Boolean).length)
const scheduleText = computed(() => form.auto_backup_cron === '0 3 * * 6' ? '每周六 03:00' : form.auto_backup_cron || '默认每周六 03:00')
const autoEnabled = computed(() => form.enabled && form.auto_backup_enabled)
const secretConfigured = ref(false)
const secret = reactive({ password: '', repeat: '', visible: false })
const secretLoading = ref(false)
const statusLoading = ref(false)
const runLoading = ref(false)
const feedback = reactive({ show: false, message: '', color: 'success' })
let statusRevision = 0
let draftPluginId

watch([() => host.pluginId, () => props.initialConfig], ([pluginId, value]) => {
  const incoming = persistedFields(value || {})
  if (draftPluginId !== pluginId || !isDirty.value) Object.assign(form, incoming)
  if (draftPluginId !== pluginId) secretConfigured.value = Boolean(value?.encryption_configured)
  baseline.value = JSON.stringify(incoming)
  draftPluginId = pluginId
}, { immediate: true, deep: true })

const runOnceDisabledReason = computed(() => {
  if (runLoading.value) return '自动备份正在运行'
  if (isDirty.value) return '请先保存配置'
  if (!form.enabled) return '请先启用插件并保存配置'
  if (!autoScopeCount.value) return '周期备份范围至少选择一项'
  return ''
})
const steps = computed(() => [
  ['01', '定时触发', scheduleText.value], ['02', '收集范围', `已选 ${autoScopeCount.value} 项`],
  ['03', '打包加密', secretConfigured.value ? 'AES-256-GCM' : '普通 ZIP'], ['04', '轮换归档', `保留 ${form.retention_count} 份`],
])
const modules = computed(() => [
  { key: 'basic', icon: 'mdi-calendar-clock-outline', title: '自动备份策略', active: autoEnabled.value,
    status: autoEnabled.value ? '已启用' : '未启用', summary: `${scheduleText.value} · 保留 ${form.retention_count} 份自动备份`, link: '基础设置' },
  { key: 'advanced', icon: 'mdi-shield-key-outline', title: '加密口令保护', active: secretConfigured.value,
    status: secretConfigured.value ? '已加密' : '未加密', summary: secretConfigured.value ? '新备份使用 AES-256-GCM 加密。' : '新备份保存为普通 ZIP。', link: '高级选项' },
])

function selectMain(key, sub = subTabs[key][0].key) {
  activeMain.value = key
  activeSub.value = sub
}
function notify(message, color = 'success') {
  Object.assign(feedback, { show: true, color, message })
}
async function loadSecretStatus() {
  if (!host.active) return
  const owner = host.capture()
  const revision = ++statusRevision
  const current = () => owner.current() && revision === statusRevision
  statusLoading.value = true
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, 'encryption/status')
    if (current()) secretConfigured.value = Boolean(result?.configured)
  } catch (error) {
    if (current() && !isRequestCancellation(error)) notify(error.message || '口令状态读取失败', 'error')
  } finally {
    if (current()) statusLoading.value = false
  }
}
async function submitSecret(action) {
  if (!host.active || secretLoading.value) return
  const owner = host.capture()
  if (action === 'set') {
    if (secret.password.length < 4) return notify('备份口令至少需要 4 个字符', 'warning')
    if (secret.password !== secret.repeat) return notify('两次输入的备份口令不一致', 'warning')
  }
  secretLoading.value = true
  try {
    if (action === 'clear' && !await host.confirm('清除已保存的备份口令？新备份将不再加密，旧加密包仍需原口令。',
      message => typeof window !== 'undefined' && window.confirm(message))) return
    if (!owner.current()) return
    const payload = action === 'set' ? { action, password: secret.password } : { action }
    const result = await postPluginApi(owner.api, owner.pluginId, 'encryption/secret', payload)
    if (!owner.current()) return
    statusRevision++
    statusLoading.value = false
    secretConfigured.value = Boolean(result?.configured)
    Object.assign(secret, { password: '', repeat: '', visible: false })
    notify(action === 'set' ? '备份口令已密文保存' : '备份口令已清除')
  } catch (error) {
    if (owner.current() && !isRequestCancellation(error)) notify(error.message || '口令操作失败', 'error')
  } finally {
    if (owner.current()) secretLoading.value = false
  }
}
async function runAutomaticBackup() {
  if (!host.active || runOnceDisabledReason.value) return
  const owner = host.capture()
  runLoading.value = true
  try {
    const result = await postPluginApi(owner.api, owner.pluginId, 'run')
    if (owner.current()) notify(`已完成：${result?.backup?.display_name || result?.backup?.backup_id || '自动备份'}`)
  } catch (error) {
    if (owner.current() && !isRequestCancellation(error)) notify(error.message || '自动备份失败', 'error')
  } finally {
    if (owner.current()) runLoading.value = false
  }
}
function save() {
  if (!autoScopeCount.value) return notify('周期备份范围至少选择一项', 'warning')
  if (!Number.isInteger(Number(form.retention_count)) || form.retention_count < 1 || form.retention_count > 200) {
    return notify('保留数量应为 1 至 200 之间的整数', 'warning')
  }
  const config = persistedFields(form)
  Object.assign(form, config)
  emit('save', persistedFields(config))
}
function resetTransient() {
  Object.assign(secret, { password: '', repeat: '', visible: false })
  secretLoading.value = statusLoading.value = runLoading.value = feedback.show = false
}
watch([() => host.sdk, () => host.api, () => host.pluginId], () => {
  resetTransient()
  secretConfigured.value = false
  void loadSecretStatus()
}, { flush: 'sync' })
onMounted(() => {
  emit('layout', { maxWidth: '76rem' })
  void loadSecretStatus()
})
onDeactivated(resetTransient)
</script>

<template>
  <div class="bc-config bc-ui">
    <div class="bc-card">
      <VToolbar density="comfortable" height="64" class="bc-toolbar">
        <VIcon icon="mdi-shield-sync-outline" class="bc-toolbar-brand ms-3 me-2" />
        <div class="bc-toolbar-title">备份中心</div><VSpacer />
        <div class="bc-toolbar-actions">
          <div class="bc-main-switch">
            <span :id="`${controlId}-enabled`">启用插件</span>
            <VSwitch v-model="form.enabled" :aria-labelledby="`${controlId}-enabled`" color="success" density="compact" inset hide-details />
          </div>
          <VBtn v-if="props.show_switch" icon="mdi-chart-box-outline" variant="text" size="40" title="查看详情" aria-label="查看详情" @click="emit('switch')" />
          <slot name="dialog-close" />
        </div>
      </VToolbar>
      <VDivider />
      <div class="bc-progress-slot"><VProgressLinear v-show="secretLoading || runLoading || statusLoading" indeterminate height="2" aria-label="正在处理" /></div>
      <div class="bc-body">
        <nav class="bc-nav" aria-label="配置导航">
          <VList density="compact" nav class="bc-nav-list">
            <template v-for="item in mainTabs" :key="item.key">
              <div class="bc-nav-heading">{{ item.group }}</div>
              <VListItem class="bc-nav-item" :active="activeMain === item.key" :prepend-icon="item.icon" :title="item.title" rounded="lg" @click="selectMain(item.key)" />
            </template>
          </VList>
        </nav>
        <section class="bc-content">
          <template v-if="currentSubs.length > 1">
            <div class="bc-subtabs" role="group" aria-label="子标签">
              <button v-for="sub in currentSubs" :key="sub.key" type="button" :aria-pressed="activeSub === sub.key" @click="activeSub = sub.key">{{ sub.title }}</button>
            </div>
            <VDivider />
          </template>
          <div class="bc-window">
            <template v-if="activeMain === 'overview'">
              <header class="bc-heading"><small>运行概览</small><h2>运行总览</h2><p>从定时触发到备份留存，核对每一步的策略。</p></header>
              <ol class="bc-steps"><li v-for="[number, title, summary] in steps" :key="number">
                <small>{{ number }}</small><strong>{{ title }}</strong><span>{{ summary }}</span>
              </li></ol>
              <div class="bc-modules"><article v-for="item in modules" :key="item.key" role="button" tabindex="0" :aria-label="item.title"
                @click="selectMain('settings', item.key)" @keydown.enter.prevent="selectMain('settings', item.key)" @keydown.space.prevent="selectMain('settings', item.key)">
                <div class="bc-section-heading"><VIcon :icon="item.icon" size="20" /><h3>{{ item.title }}</h3>
                  <VChip size="small" variant="tonal" :color="item.active ? 'success' : undefined">{{ item.status }}</VChip></div>
                <p>{{ item.summary }}</p><footer>{{ item.link }}<VIcon icon="mdi-arrow-right" size="16" /></footer>
              </article></div>
              <p class="bc-boundary">整库备份由 MoviePilot 主程序托管；手动备份在详情页创建。</p>
            </template>
            <template v-else-if="activeSub === 'basic'">
              <div class="bc-section-heading bc-section-heading--basic"><h3>基础设置</h3>
                <VMenu><template #activator="{ props: help }"><VBtn v-bind="help" icon="mdi-help-circle-outline" variant="text" size="small" title="基础设置说明" aria-label="基础设置说明" /></template>
                  <VCard class="pa-3" max-width="320">运行一次只按已保存配置执行，不改变定时开关。轮换只清理最旧的自动备份；数据库整库备份由主程序管理。</VCard></VMenu>
                <span class="bc-right" :title="runOnceDisabledReason || undefined"><VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-play-outline"
                  :disabled="!!runOnceDisabledReason" :loading="runLoading" @click="runAutomaticBackup">运行一次</VBtn></span>
              </div>
              <div class="bc-switch-group"><div class="bc-switch-row"><span :id="`${controlId}-auto`">启用自动备份</span>
                <VSwitch v-model="form.auto_backup_enabled" :aria-labelledby="`${controlId}-auto`" density="compact" inset hide-details color="success" /></div></div>
              <div class="bc-form-grid">
                <VCronField v-model="form.auto_backup_cron" label="运行周期" placeholder="0 3 * * 6" density="compact" variant="outlined" hide-details :disabled="!form.auto_backup_enabled" />
                <VTextField v-model.number="form.retention_count" label="保留数量" suffix="份" type="number" min="1" max="200" density="compact" variant="outlined" hide-details />
              </div>
              <div class="bc-section-heading bc-scope-heading"><h3>周期备份范围 · 已选 {{ autoScopeCount }} 项</h3>
                <VMenu><template #activator="{ props: help }"><VBtn v-bind="help" icon="mdi-help-circle-outline" variant="text" size="small" title="范围说明" aria-label="范围说明" /></template>
                  <VCard class="pa-3" max-width="320">周期范围只影响自动备份。手动备份单独勾选；备份中心及其分身不在插件范围内。</VCard></VMenu>
              </div>
              <div class="bc-form-grid"><section v-for="group in scopeGroups" :key="group.title" class="bc-scope-group"><h3>{{ group.title }}</h3>
                <VCheckbox v-for="[key, label] in group.items" :key="key" v-model="form.auto_backup_scope[key]" :label="label" density="compact" hide-details />
              </section></div>
            </template>
            <template v-else>
              <div class="bc-section-heading"><h3>备份加密</h3><small>独立提交 · 即时生效</small>
                <VMenu><template #activator="{ props: help }"><VBtn v-bind="help" icon="mdi-help-circle-outline" size="small" variant="text" title="备份加密说明" aria-label="备份加密说明" /></template>
                  <VCard class="pa-3" max-width="320">最低 4 位，建议使用更长口令。不设置口令时生成普通 ZIP；口令单独密文保存，不进入普通配置。</VCard></VMenu>
                <VChip class="bc-right" size="small" variant="tonal" :color="secretConfigured ? 'success' : undefined">{{ secretConfigured ? '已设置' : '未设置' }}</VChip>
              </div>
              <div class="bc-form-grid">
                <VTextField v-model="secret.password" label="备份口令" :type="secret.visible ? 'text' : 'password'" :append-inner-icon="secret.visible ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
                  autocomplete="new-password" density="compact" variant="outlined" hide-details @click:append-inner="secret.visible = !secret.visible" />
                <VTextField v-model="secret.repeat" label="确认口令" :type="secret.visible ? 'text' : 'password'" autocomplete="new-password" density="compact" variant="outlined" hide-details />
              </div>
              <div class="bc-secret-actions"><VBtn v-if="secretConfigured" color="error" variant="text" prepend-icon="mdi-key-remove" :disabled="secretLoading" @click="submitSecret('clear')">清除口令</VBtn>
                <VBtn color="primary" variant="tonal" prepend-icon="mdi-key-change" :disabled="secretLoading" @click="submitSecret('set')">{{ secretConfigured ? '更新口令' : '设置口令' }}</VBtn></div>
            </template>
          </div>
        </section>
      </div>
      <VDivider /><footer class="bc-actions"><small v-if="isDirty">有未保存的修改</small><VSpacer />
        <VBtn variant="text" @click="emit('close')">取消</VBtn>
        <VBtn variant="flat" color="primary" prepend-icon="mdi-content-save-outline" @click="save">保存配置</VBtn>
      </footer>
    </div>
    <VSnackbar v-model="feedback.show" :color="feedback.color" timeout="5000">{{ feedback.message }}</VSnackbar>
  </div>
</template>

<style scoped>
.bc-config { container: bc-ui / inline-size; width: 100%; max-width: 100%; padding: 0; background: transparent; }
.bc-card { --bc-line: rgba(var(--v-theme-on-surface), .07); --bc-tint: rgba(var(--v-theme-on-surface), .02); display: flex; flex-direction: column; height: min(860px, calc(100dvh - 48px)); overflow: hidden; background: transparent; }
.bc-config .bc-toolbar.bc-toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; background: transparent; }
.bc-toolbar :deep(.v-toolbar__content) { align-items: center; flex-wrap: nowrap; gap: 8px; padding-block: 0; padding-right: 8px; }
.bc-toolbar-title { min-width: 0; font-size: 18px; font-weight: 600; line-height: 24px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bc-toolbar-actions { display: flex; flex: 0 0 auto; flex-wrap: nowrap; align-items: center; min-height: 40px; gap: 4px; }
.bc-toolbar-actions > :deep(.v-btn) { flex: 0 0 40px; width: 40px; min-width: 40px; height: 40px; }
.bc-main-switch { display: inline-flex; gap: 6px; flex: 0 0 auto; align-items: center; white-space: nowrap; font-size: 13px; }
.bc-config .bc-main-switch > :deep(.v-switch) { width: auto; flex: none; align-self: center; margin-block: 0; padding-block: 0; }
.bc-progress-slot { height: 2px; flex: 0 0 2px; }
.bc-body { display: flex; flex: 1 1 auto; min-height: 0; }
.bc-nav { width: 160px; flex: 0 0 160px; min-height: 0; overflow-y: auto; background: var(--bc-tint); border-right: 1px solid var(--bc-line); }
.bc-config .bc-nav-list.bc-nav-list { padding: 6px; background: transparent; overflow: visible; }
.bc-nav-heading { margin: 12px 10px 4px; font-size: 11px; opacity: .62; }
.bc-config .bc-nav-item.bc-nav-item { min-height: 40px; height: 40px; margin: 0; }
.bc-content { flex: 1 1 auto; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.bc-subtabs { align-self: start; max-width: 100%; flex: none; display: flex; gap: 4px; margin: 8px 12px; padding: 3px; overflow-x: auto; border: 1px solid var(--bc-line); border-radius: 11px; background: var(--bc-tint); }
.bc-subtabs button { padding: 5px 14px; border-radius: 8px; white-space: nowrap; font-size: 13px; }
.bc-subtabs button[aria-pressed=true] { font-weight: 600; background: rgba(var(--v-theme-on-surface), .07); }
.bc-window { flex: 1 1 auto; min-height: 0; overflow-y: hidden; padding: 18px 20px; }
.bc-window, .bc-nav, .bc-subtabs { scrollbar-width: none; }
.bc-window::-webkit-scrollbar, .bc-nav::-webkit-scrollbar, .bc-subtabs::-webkit-scrollbar { display: none; }
.bc-card small, .bc-window p, .bc-steps span { color: rgba(var(--v-theme-on-surface), .65); font-size: 12px; line-height: 1.5; }
.bc-heading h2 { font-size: 22px; line-height: 1.4; }
.bc-window h3 { font-size: 15px; font-weight: 600; }
.bc-steps, .bc-modules { display: grid; gap: 12px; margin: 18px 0; padding: 0; }
.bc-steps { grid-template-columns: repeat(4, minmax(0, 1fr)); list-style: none; }
.bc-modules { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.bc-steps li, .bc-modules article, .bc-switch-group, .bc-scope-group { min-width: 0; padding: 12px; border: 1px solid var(--bc-line); border-radius: 10px; background: var(--bc-tint); }
.bc-steps li { display: grid; gap: 3px; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.bc-steps strong { font-size: 14px; }
.bc-modules article { display: grid; grid-template-rows: auto 1fr auto; gap: 10px; cursor: pointer; }
.bc-modules article:hover { background: rgba(var(--v-theme-on-surface), .04); }
.bc-modules article:focus-visible, .bc-subtabs button:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: -2px; }
.bc-modules footer { display: flex; justify-content: space-between; align-items: center; padding-top: 8px; border-top: 1px solid var(--bc-line); font-size: 12px; }
.bc-section-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.bc-section-heading--basic { gap: 12px; margin-bottom: 18px; }
.bc-modules .bc-section-heading { margin: 0; }
.bc-right, .bc-modules :deep(.v-chip) { margin-inline-start: auto; }
.bc-switch-group { padding: 0; margin-bottom: 18px; }
.bc-switch-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 16px; padding: 8px 14px; }
.bc-switch-row :deep(.v-switch) { justify-self: end; }
.bc-config .bc-form-grid.bc-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; align-items: start; margin: 0; }
.bc-config .bc-form-grid.bc-form-grid + .bc-form-grid { margin-top: 16px; }
.bc-scope-heading { margin-top: 20px; }
.bc-scope-group { align-self: stretch; }
.bc-scope-group h3 { margin-bottom: 4px; }
.bc-secret-actions, .bc-actions { display: flex; justify-content: flex-end; align-items: center; flex-wrap: wrap; gap: 8px; }
.bc-secret-actions { margin-top: 16px; }
.bc-actions { flex: none; padding: 10px 18px; }
@media (max-width: 760px) {
  .bc-card { height: min(860px, calc(100dvh - 16px)); }
  .bc-toolbar-brand, .bc-nav-heading { display: none; }
  .bc-toolbar-title { margin-left: 12px; font-size: 16px; }
  .bc-body { flex-direction: column; }
  .bc-nav { width: 100%; flex: none; overflow-x: auto; overflow-y: hidden; border-right: 0; border-bottom: 1px solid var(--bc-line); }
  .bc-config .bc-nav-list.bc-nav-list { display: flex; flex-wrap: nowrap; min-width: max-content; }
  .bc-window { overflow-y: auto; padding: 14px 12px; }
  .bc-config .bc-form-grid.bc-form-grid, .bc-modules { grid-template-columns: minmax(0, 1fr); }
  .bc-steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container bc-ui (max-width: 760px) {
  .bc-toolbar-brand, .bc-nav-heading { display: none; }
  .bc-toolbar-title { margin-left: 12px; font-size: 16px; }
  .bc-body { flex-direction: column; }
  .bc-nav { width: 100%; flex: none; overflow-x: auto; overflow-y: hidden; border-right: 0; border-bottom: 1px solid var(--bc-line); }
  .bc-config .bc-nav-list.bc-nav-list { display: flex; flex-wrap: nowrap; min-width: max-content; }
  .bc-window { overflow-y: auto; padding: 14px 12px; }
  .bc-config .bc-form-grid.bc-form-grid, .bc-modules { grid-template-columns: minmax(0, 1fr); }
  .bc-steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-height: 800px) { .bc-window { overflow-y: auto; } }
</style>
