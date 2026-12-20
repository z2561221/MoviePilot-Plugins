<script setup>
import { computed, ref, toRefs } from 'vue'

const props = defineProps({
  form: { type: Object, required: true },
  controlId: { type: String, required: true },
  selectedIdentity: Object,
  selectedProfileId: String,
  availableIdentities: { type: Array, required: true },
  availableLibraries: { type: Object, required: true },
  notificationTypeOptions: { type: Array, required: true },
  librarySelectionLimit: { type: Number, required: true },
  currentEnablement: Object,
})
const { form } = props
const { availableIdentities, availableLibraries, selectedProfileId, selectedIdentity, librarySelectionLimit } = toRefs(props)
const librarySelect = ref(null)
defineExpose({ librarySelect })

const actionOptions = [
  { title: '仅更新榜单', value: 'update' },
  { title: '通知内选择', value: 'notify' },
  { title: '自动订阅', value: 'auto_subscribe' },
]
const serverOptions = computed(() => {
  const names = [...new Set(availableIdentities.value.map(identity => identity.server_name).filter(Boolean))]
  return names.map(name => ({ title: name, value: name }))
})
function selectIdentity(identity) {
  form.emby_identities = identity ? [identity] : []
  form.default_profile_id = identity?.profile_id || ''
  if (identity && !Object.prototype.hasOwnProperty.call(form.emby_library_ids || {}, identity.profile_id)) {
    const libraries = availableLibraries.value[identity.profile_id] || []
    form.emby_library_ids = { ...form.emby_library_ids, [identity.profile_id]: libraries.map(item => item.id) }
  }
}
const selectedServerName = computed({
  get: () => selectedIdentity.value?.server_name || '',
  set: name => selectIdentity(availableIdentities.value.find(item => item.server_name === name)),
})
const userOptions = computed(() => availableIdentities.value
  .filter(identity => identity.server_name === selectedServerName.value)
  .map(identity => ({ title: identity.username, value: identity.profile_id })))
const selectedUserProfileId = computed({
  get: () => selectedProfileId.value,
  set: id => selectIdentity(availableIdentities.value.find(item => item.profile_id === id)),
})
const libraryOptions = computed(() => (availableLibraries.value[selectedProfileId.value] || []).map(item => ({
  title: item.name,
  value: item.id,
})))
const selectedLibraryIds = computed({
  get: () => {
    const profileId = selectedProfileId.value
    if (!profileId) return []
    if (Object.prototype.hasOwnProperty.call(form.emby_library_ids || {}, profileId)) return form.emby_library_ids[profileId] || []
    return libraryOptions.value.map(item => item.value)
  },
  set: libraryIds => {
    if (!selectedProfileId.value) return
    form.emby_library_ids = { ...(form.emby_library_ids || {}), [selectedProfileId.value]: [...(libraryIds || [])] }
  },
})
const selectedLibraryNames = computed(() => selectedLibraryIds.value.map(id => (
  libraryOptions.value.find(item => item.value === id)?.title || id
)))
const selectedLibraryOverflowCount = computed(() => Math.max(0, selectedLibraryIds.value.length - librarySelectionLimit.value))
const selectedLibraries = computed(() => selectedLibraryNames.value
  .slice(0, librarySelectionLimit.value)
  .map((title, index) => ({ title, id: selectedLibraryIds.value[index] })))
</script>

<template>
  <div class="ar-config__pane ar-config__pane--basic">
    <div class="ar-config__section-title">基础设置</div>
    <div class="ar-config__basic-groups">
      <section class="ar-config__basic-group ar-config__basic-group--wide">
        <div class="ar-config__basic-head">
          <VIcon icon="mdi-account-search-outline" size="17" class="ar-config__group-icon" />
          <span>画像来源</span>
          <VMenu location="bottom start" max-width="360">
            <template #activator="{ props: helpProps }">
              <VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="画像来源说明" aria-label="画像来源说明" class="ar-config__help-btn" />
            </template>
            <VCard><VCardText class="text-body-2">Emby 画像身份由媒体库与用户组成；只同步所选用户在所选内容库中的 Playback Reporting 记录。</VCardText></VCard>
          </VMenu>
        </div>
        <VRow class="ar-form-grid">
          <VCol cols="12" md="4" class="ar-form-cell ar-form-cell--4"><VSelect v-model="selectedServerName" :items="serverOptions" label="媒体库" density="compact" variant="outlined" hide-details /></VCol>
          <VCol cols="12" md="4" class="ar-form-cell ar-form-cell--4"><VSelect v-model="selectedUserProfileId" :items="userOptions" label="用户" density="compact" variant="outlined" hide-details :disabled="!selectedServerName" /></VCol>
          <VCol cols="12" md="4" class="ar-form-cell ar-form-cell--4">
            <VSelect v-model="selectedLibraryIds" ref="librarySelect" :items="libraryOptions" item-title="title" item-value="value" label="内容库筛选" multiple clearable density="compact" variant="outlined" hide-details :disabled="!selectedUserProfileId" class="ar-config__library-select">
              <template #selection="{ index: selectionIndex }">
                <span v-if="selectionIndex === 0" class="ar-config__select-summary">
                  <template v-for="(item, index) in selectedLibraries" :key="item.id">
                    <span v-if="index < librarySelectionLimit" class="ar-config__select-summary-primary" :title="item.title">{{ item.title }}</span>
                    <span v-if="index === librarySelectionLimit - 1 && selectedLibraryOverflowCount" class="ar-config__select-summary-count" :title="selectedLibraryNames.slice(librarySelectionLimit).join('、')">+{{ selectedLibraryOverflowCount }}</span>
                  </template>
                </span>
              </template>
            </VSelect>
          </VCol>
        </VRow>
      </section>

      <section class="ar-config__basic-group">
        <div class="ar-config__basic-head">
          <VIcon icon="mdi-calendar-clock" size="17" class="ar-config__group-icon" />
          <span>运行计划</span>
        </div>
        <div class="ar-switch-group">
          <div class="ar-switch-row"><span :id="`${controlId}-onlyonce`">立即运行</span><VSwitch class="ar-config__switch" v-model="form.onlyonce" :aria-labelledby="`${controlId}-onlyonce`" color="primary" density="compact" hide-details inset :disabled="!form.enabled || !form.emby_identities.length || currentEnablement?.allowed === false" /></div>
          <div class="ar-switch-row"><span :id="`${controlId}-schedule`">周期运行</span><VSwitch class="ar-config__switch" v-model="form.schedule_enabled" :aria-labelledby="`${controlId}-schedule`" color="success" density="compact" hide-details inset /></div>
        </div>
        <VCronField v-model="form.cron" label="运行周期" density="compact" variant="outlined" hide-details :disabled="!form.schedule_enabled" class="mt-3" />
      </section>

      <section class="ar-config__basic-group">
        <div class="ar-config__basic-head">
          <VIcon icon="mdi-format-list-checks" size="17" class="ar-config__group-icon" />
          <span>榜单行为</span>
          <VMenu location="bottom start" max-width="360">
            <template #activator="{ props: helpProps }">
              <VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="榜单行为说明" aria-label="榜单行为说明" class="ar-config__help-btn" />
            </template>
            <VCard><VCardText class="text-body-2">订阅门槛只限制通知确认和自动订阅，不过滤榜单；后端始终保留最多 10 项硬保护。</VCardText></VCard>
          </VMenu>
        </div>
        <VRow class="ar-form-grid">
          <VCol cols="12" :md="form.action_mode === 'auto_subscribe' ? 6 : 12" class="ar-form-cell" :class="form.action_mode === 'auto_subscribe' ? 'ar-form-cell--6' : ''"><VSelect v-model="form.action_mode" :items="actionOptions" label="动作模式" density="compact" variant="outlined" hide-details /></VCol>
          <VCol v-if="form.action_mode === 'auto_subscribe'" cols="12" md="6" class="ar-form-cell ar-form-cell--6"><VTextField v-model.number="form.auto_subscribe_top_n" type="number" min="0" max="10" label="订阅数量" suffix="项" density="compact" variant="outlined" hide-details /></VCol>
          <VCol v-if="form.action_mode !== 'update'" cols="12" class="ar-form-cell">
            <div class="ar-config__slider-head"><span>订阅门槛</span><strong>最低支持度 {{ Math.round(form.confidence_threshold * 100) }}%</strong></div>
            <VSlider v-model="form.confidence_threshold" :min="0" :max="1" :step="0.05" color="primary" hide-details thumb-label />
          </VCol>
        </VRow>
      </section>

      <section class="ar-config__basic-group">
        <div class="ar-config__basic-head">
          <VIcon icon="mdi-page-layout-sidebar-left" size="17" class="ar-config__group-icon" />
          <span>页面入口</span>
        </div>
        <div class="ar-switch-group"><div class="ar-switch-row"><span :id="`${controlId}-discovery`">开启发现页</span><VSwitch class="ar-config__switch" v-model="form.discovery_page_enabled" :aria-labelledby="`${controlId}-discovery`" color="success" density="compact" hide-details inset /></div></div>
        <div class="ar-config__hint mt-2">在侧边栏发现区显示 Agent 榜单中心入口。</div>
      </section>

      <section class="ar-config__basic-group">
        <div class="ar-config__basic-head">
          <VIcon icon="mdi-bell-outline" size="17" class="ar-config__group-icon" />
          <span>后台提醒</span>
          <VMenu location="bottom start" max-width="360">
            <template #activator="{ props: helpProps }">
              <VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="后台提醒说明" aria-label="后台提醒说明" class="ar-config__help-btn" />
            </template>
            <VCard><VCardText class="text-body-2">待办事项始终同步发送 Telegram 交互通知；在页面或 Telegram 任一端处理后，原问题会从另一端同步收束。榜单和运行提醒仍按此设置发送。</VCardText></VCard>
          </VMenu>
        </div>
        <div class="ar-config__notify-row">
          <div class="ar-switch-group"><div class="ar-switch-row"><span :id="`${controlId}-notify`">后台提醒</span><VSwitch class="ar-config__switch" v-model="form.notify" :aria-labelledby="`${controlId}-notify`" color="success" density="compact" hide-details inset /></div></div>
          <VSelect v-model="form.notification_type" :items="notificationTypeOptions" label="通知类型" density="compact" variant="outlined" hide-details :disabled="!form.notify" />
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.ar-ui .ar-config__basic-groups.ar-config__basic-groups { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; align-items: stretch; }
.ar-ui .ar-config__basic-group--wide.ar-config__basic-group--wide { grid-column: 1 / -1; }
.ar-config__notify-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 10px; align-items: center; }
.ar-ui .ar-config__library-select.ar-config__library-select { min-height: 40px; height: 40px; max-height: 40px; flex-wrap: nowrap; }
.ar-config__select-summary { display: inline-flex; align-items: center; flex-wrap: nowrap; gap: 2px; min-width: 0; max-width: 100%; overflow: hidden; white-space: nowrap; }
.ar-ui .ar-config__select-summary-primary.ar-config__select-summary-primary { display: block; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.ar-ui .ar-config__select-summary-count.ar-config__select-summary-count { flex: 0 0 auto; margin-left: 6px; color: rgba(var(--v-theme-on-surface), .58); white-space: nowrap; }
.ar-switch-group { border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 8px; background: rgba(var(--v-theme-on-surface), .02); }
.ar-switch-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 16px; padding: 4px 12px; font-size: 13px; }
.ar-switch-row + .ar-switch-row { border-top: 1px solid rgba(var(--v-theme-on-surface), .07); }
.ar-ui .ar-switch-row .ar-config__switch { width: auto; flex: none; justify-self: end; }
@media (max-width: 760px) {
  .ar-ui .ar-config__basic-groups.ar-config__basic-groups, .ar-config__notify-row { grid-template-columns: 1fr; }
}
@container ar-ui (max-width: 760px) {
  .ar-ui .ar-config__basic-groups.ar-config__basic-groups, .ar-config__notify-row { grid-template-columns: 1fr; }
}
</style>
