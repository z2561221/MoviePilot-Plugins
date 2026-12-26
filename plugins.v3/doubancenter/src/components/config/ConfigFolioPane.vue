<script setup>
import { useId } from 'vue'
defineProps({ config: { type: Object, required: true } })
const controlId = useId()
const wishSwitches = [ ['wish_enabled', '启用想看同步'], ['wish_notify', '发送结果通知'], ['wish_onlyonce', '保存后运行一次'] ]
const folioSwitches = [ ['folio_enabled', '启用豆瓣时间'], ['folio_notify', '发送结果通知'], ['folio_private', '仅自己可见'], ['folio_first', '跳过首集标记'], ['folio_exclude_live_tv', '排除直播来源'] ]
</script>
<template>
  <div v-show="config.activeSub === 'wish'" class="dc-pane">
    <div class="dc-section-heading"><div class="dc-section-title">同步想看</div>
      <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="想看同步说明" aria-label="想看同步说明">?</VBtn></template>
        <VCard class="pa-3" max-width="360">周期使用五段 Cron。用户 ID 支持逗号或换行分隔，留空读取 Cookie 所属账号。登录账号读取想看页，其他账号读取动态 feed。首次成功只建立最近天数内的基线，后续同步新增条目；部分账号失败不影响其他账号。一次性任务在保存配置后按现有调度执行。</VCard>
      </VMenu>
    </div>
    <div class="dc-switch-group"><div v-for="[key, label] in wishSwitches" :key="key" class="dc-switch-row">
      <span :id="controlId + '-' + key">{{ label }}</span><VSwitch v-model="config.form[key]" :aria-labelledby="controlId + '-' + key" color="success" density="compact" inset hide-details class="dc-switch-control" />
    </div></div>
    <VRow class="dc-form-grid">
      <VCol cols="12" class="dc-form-col"><VCronField v-model="config.form.wish_cron" label="同步周期" placeholder="*/30 * * * *" density="compact" variant="outlined" hide-details /></VCol>
      <VCol cols="12" class="dc-form-col"><VTextField v-model.number="config.form.wish_days" label="最近天数" suffix="天" type="number" min="0" density="compact" variant="outlined" hide-details /></VCol>
    </VRow>
    <VRow class="dc-form-grid"><VCol cols="12" class="dc-form-col dc-form-col--full"><VTextarea v-model="config.form.wish_user" label="豆瓣用户" placeholder="用户 ID，以逗号或换行分隔" rows="2" density="compact" variant="outlined" hide-details /></VCol></VRow>
    <div class="dc-wish-status">
      <div class="dc-kv"><span>队列待处理</span><strong>{{ config.overview?.cards?.folio?.wish?.queue || 0 }}</strong></div>
      <div class="dc-kv"><span>失败记录</span><strong>{{ config.overview?.cards?.folio?.wish?.failed || 0 }}</strong></div>
      <div class="dc-kv"><span>最近运行</span><strong>{{ config.overview?.cards?.folio?.wish?.last_run || '尚未运行' }}</strong></div>
      <div v-if="config.overview?.cards?.folio?.wish?.last_error" class="dc-kv"><span>状态错误</span><strong class="dc-wish-error">{{ config.overview.cards.folio.wish.last_error }}</strong></div>
    </div>
  </div>
  <div v-show="config.activeSub === 'sync'" class="dc-pane">
    <div class="dc-section-heading"><div class="dc-section-title">同步观影</div>
      <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="观影同步说明" aria-label="观影同步说明">?</VBtn></template>
        <VCard class="pa-3" max-width="360">媒体库用户和路径关键词支持逗号分隔。Cookie 留空从 CookieCloud 获取；首集跳过仅影响豆瓣标记，播放记录仍会保留。</VCard>
      </VMenu>
    </div>
    <div class="dc-switch-group"><div v-for="[key, label] in folioSwitches" :key="key" class="dc-switch-row">
      <span :id="controlId + '-' + key">{{ label }}</span><VSwitch v-model="config.form[key]" :aria-labelledby="controlId + '-' + key" color="success" density="compact" inset hide-details class="dc-switch-control" />
    </div></div>
    <VRow class="dc-form-grid">
      <VCol cols="12" class="dc-form-col"><VTextField v-model="config.form.folio_user" label="媒体库用户" density="compact" variant="outlined" hide-details /></VCol>
      <VCol cols="12" class="dc-form-col"><VTextField v-model="config.form.folio_exclude" label="路径排除" density="compact" variant="outlined" hide-details /></VCol>
    </VRow>
    <VRow class="dc-form-grid"><VCol cols="12" class="dc-form-col dc-form-col--full"><VTextField v-model="config.form.folio_cookie" label="豆瓣 Cookie" autocomplete="off" density="compact" variant="outlined" hide-details /></VCol></VRow>
  </div>
</template>
<style scoped>
.dc-wish-status { margin-top: 16px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 8px; padding: 6px 10px; background: rgba(var(--v-theme-on-surface), .02); }
.dc-wish-status strong { max-width: 70%; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: right; font-variant-numeric: tabular-nums; }
.dc-wish-status .dc-wish-error { white-space: normal; overflow-wrap: anywhere; }
.dc-kv { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 5px 0; font-size: 12px; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .07); }
.dc-kv:last-child { border-bottom: none; }
</style>
