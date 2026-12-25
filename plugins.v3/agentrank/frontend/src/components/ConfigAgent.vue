<script setup>
import { computed } from 'vue'

const props = defineProps({ form: { type: Object, required: true } })
const { form } = props
const interactionModeOptions = [
  { title: '自动模式', value: 'auto', icon: 'mdi-auto-fix', hint: '根据画像成熟度、信息增益和偏好冲突动态问询。' },
  { title: '正常模式', value: 'normal', icon: 'mdi-chat-question-outline', hint: '出现歧义就询问；同一画像仍只保留一个待回答问题。' },
  { title: '安静模式', value: 'quiet', icon: 'mdi-volume-off', hint: '仅在明显偏好冲突时询问，跳过日常追问和首次校准。' },
]
const personaPresetOptions = [
  { title: '克里斯蒂娜', value: 'default', hint: '使用克里斯蒂娜式的天才少女语气。' },
  { title: '简洁理性', value: 'concise', hint: '结论优先，减少修辞和闲聊。' },
  { title: '温和耐心', value: 'warm', hint: '更注重复述事实、解释不确定性和尊重纠正。' },
  { title: '自定义', value: 'custom', hint: '使用下方自定义语气，只影响用户可见表达。' },
]
const selectedInteractionMode = computed(() => (
  interactionModeOptions.find(item => item.value === form.interaction_mode) || interactionModeOptions[0]
))
const selectedPersonaPreset = computed(() => (
  personaPresetOptions.find(item => item.value === form.persona_preset) || personaPresetOptions[0]
))
</script>

<template>
  <div class="ar-config__pane">
    <div class="ar-config__section-title ar-config__section-head">
      <VIcon icon="mdi-account-voice" size="19" color="primary" />
      <span>Agent设定</span>
      <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="Agent设定说明" aria-label="Agent设定说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">名称和语气只影响页面、通知与回复的用户可见表达，不改变 Agent 的内部角色、权限、事实证据或存储标识。</VCardText></VCard></VMenu>
    </div>
    <section class="ar-config__basic-group mb-3">
      <div class="ar-config__basic-head">
        <VIcon icon="mdi-card-account-details-outline" size="17" class="ar-config__group-icon" />
        <span>角色与语气</span>
      </div>
      <VRow class="ar-form-grid">
        <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6">
          <VTextField v-model="form.agent_display_name" label="显示名称" maxlength="64" counter density="compact" variant="outlined" hide-details="auto" prepend-inner-icon="mdi-account-voice" />
        </VCol>
        <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6">
          <VSelect v-model="form.persona_preset" :items="personaPresetOptions" item-title="title" item-value="value" label="人设预设" density="compact" variant="outlined" hide-details />
        </VCol>
      </VRow>
      <div class="ar-config__hint mt-2">{{ selectedPersonaPreset.hint }}</div>
      <div v-if="form.persona_preset === 'custom'" class="mt-3">
        <VTextarea v-model="form.persona_prompt" label="自定义语气" rows="6" maxlength="4000" counter density="compact" variant="outlined" hide-details="auto" />
        <div class="ar-config__hint mt-2">只描述说话方式、称呼和表达节奏；不要写入权限、工具、事实或确认规则。</div>
      </div>
    </section>
    <section class="ar-config__basic-group">
      <div class="ar-config__basic-head">
        <VIcon icon="mdi-chat-processing-outline" size="17" class="ar-config__group-icon" />
        <span>交互模式</span>
      </div>
      <VBtnToggle v-model="form.interaction_mode" color="primary" variant="text" mandatory class="ar-config__mode-toggle">
        <VBtn v-for="item in interactionModeOptions" :key="item.value" :value="item.value" :prepend-icon="item.icon" variant="text" class="ar-config__mode-btn">{{ item.title }}</VBtn>
      </VBtnToggle>
      <div class="ar-config__hint mt-2">{{ selectedInteractionMode.hint }}</div>
    </section>
  </div>
</template>
