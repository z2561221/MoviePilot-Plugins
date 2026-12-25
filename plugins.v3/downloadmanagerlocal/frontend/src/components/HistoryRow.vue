<script setup>
import { computed, ref, inject, onScopeDispose } from 'vue'
import { formatHistoryTime } from './historyTime'

const props = defineProps({
  time: [String, Number],
  name: String,
  subtitle: String,
  status: String,
  color: String,
  detailOpen: { type: Boolean, default: undefined },
})
const emit = defineEmits(['update:detailOpen'])
const localExpanded = ref(false)
const expanded = computed({
  get: () => props.detailOpen ?? localExpanded.value,
  set: value => {
    localExpanded.value = value
    emit('update:detailOpen', value)
  },
})
const timeText = computed(() => formatHistoryTime(props.time))
function handleBack() {
  if (!expanded.value) return false
  expanded.value = false
  return true
}
defineExpose({ handleBack })
const unregisterBack = inject('dm-history-register-back', null)?.(handleBack)
onScopeDispose(() => unregisterBack?.())
</script>

<template>
  <article class="dm-history-row">
    <div class="dm-history-summary" @click="expanded = true">
      <span class="dm-history-time" :title="timeText"><span v-for="(part, index) in timeText.split(' ')" :key="index">{{ part }}</span></span>
      <div v-if="subtitle" class="dm-history-caption">
        <strong class="dm-history-caption-line" :title="name">{{ name || '—' }}</strong>
        <span class="dm-history-caption-line dm-history-caption-reason" :title="subtitle">{{ subtitle }}</span>
      </div>
      <strong v-else class="dm-history-name" :title="name">{{ name || '—' }}</strong>
      <slot name="context" />
      <VChip class="dm-history-status" size="x-small" variant="tonal" :color="color" :title="status">{{ status || '—' }}</VChip>
      <VBtn class="dm-history-toggle" size="small" variant="text" color="primary"
        :aria-expanded="expanded" aria-haspopup="dialog" :aria-label="'查看明细 · ' + (name || '记录')"
        @click.stop="expanded = !expanded">明细</VBtn>
    </div>
    <VDialog v-model="expanded" max-width="720" scrollable>
      <VCard class="dm-history-detail-card dm-ui">
        <VCardTitle class="dm-history-dialog-title dm-dialog-title">记录明细<VSpacer /><VBtn icon="mdi-close" size="small" variant="text" title="关闭记录明细" aria-label="关闭记录明细" @click="expanded = false" /></VCardTitle>
        <VDivider />
        <VCardText class="dm-history-dialog-body dm-dialog-body pa-0"><div class="dm-history-expanded">
          <strong>{{ name || '—' }}</strong>
          <div class="dm-history-entry-meta">{{ timeText }} · {{ status || '—' }}</div>
          <slot />
        </div></VCardText>
        <VDivider />
        <VCardActions class="dm-dialog-actions"><slot name="detail-actions" /><VSpacer /><VBtn variant="text" @click="expanded = false">关闭</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </article>
</template>
