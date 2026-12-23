<script setup>
import './history-layout.css'
import { computed, ref, watch, onMounted, onBeforeUnmount, nextTick, provide } from 'vue'
import { HISTORY_PAGE_SIZE, historyPageCount, calculateHistoryPageSize } from './historyPagination'

const props = defineProps({
  pagination: { type: Object, required: true },
  label: { type: String, required: true },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  eyebrow: { type: String, default: '活动记录' },
  canView: { type: Boolean, default: true },
})
const emit = defineEmits(['page', 'retry', 'page-size'])
const panel = ref(null)
const body = ref(null)
const desktop = ref(false)
const backHandlers = new Set()
provide('dm-history-register-back', handler => {
  backHandlers.add(handler)
  return () => backHandlers.delete(handler)
})
function handleBack() {
  return [...backHandlers].reverse().some(handler => handler())
}
defineExpose({ handleBack })
const pageSize = computed(() => props.pagination.pageSize || HISTORY_PAGE_SIZE)
const pages = computed(() => historyPageCount(props.pagination.total, pageSize.value))
const range = computed(() => {
  const { page, total } = props.pagination
  if (pages.value === 1) return `共 ${total} 条`
  return `第 ${(page - 1) * pageSize.value + 1}–${Math.min(page * pageSize.value, total)} 条，共 ${total} 条`
})
watch(() => props.pagination.scrollRevision, () => {
  if (body.value) body.value.scrollTop = 0
}, { flush: 'post' })
let observer
let disposed = false
let requestedSize
function recalculatePageSize() {
  if (disposed || !panel.value?.clientWidth || !body.value?.clientHeight) return
  desktop.value = panel.value.clientWidth > 760 && (!window.innerWidth || window.innerWidth > 760)
  if (props.pagination.error) return
  const nextSize = desktop.value ? calculateHistoryPageSize(body.value.clientHeight) : HISTORY_PAGE_SIZE
  if (nextSize === requestedSize && (props.pagination.loading || pageSize.value === nextSize)) return
  requestedSize = nextSize
  if (nextSize !== pageSize.value || props.pagination.loading) emit('page-size', nextSize)
}
onMounted(() => {
  void nextTick(recalculatePageSize)
  if (typeof ResizeObserver === 'function') {
    observer = new ResizeObserver(() => { void nextTick(recalculatePageSize) })
    if (panel.value) observer.observe(panel.value)
    if (body.value) observer.observe(body.value)
  }
  window.addEventListener?.('resize', recalculatePageSize)
})
onBeforeUnmount(() => {
  disposed = true
  observer?.disconnect()
  window.removeEventListener?.('resize', recalculatePageSize)
})
watch(() => props.pagination.data, () => { void nextTick(recalculatePageSize) }, { flush: 'post' })
</script>

<template>
  <section ref="panel" class="dm-history-panel dm-history-surface" :class="{ 'dm-history-panel--desktop': desktop }">
    <header v-if="title" class="dm-page-heading dm-history-heading">
      <div v-if="eyebrow" class="dm-eyebrow">{{ eyebrow }}</div>
      <div v-if="$slots['heading-actions']" class="d-flex align-center justify-space-between ga-2">
        <h2>{{ title }}</h2><slot name="heading-actions" />
      </div>
      <h2 v-else>{{ title }}</h2>
      <p v-if="subtitle">{{ subtitle }}</p>
    </header>
    <div v-if="$slots.tools" class="dm-history-tools"><slot name="tools" /></div>
    <div v-if="$slots.summary" class="dm-history-summary-area"><slot name="summary" /></div>
    <div class="dm-history-progress-slot"><VProgressLinear v-show="pagination.loading" indeterminate color="primary" height="2" aria-label="正在读取记录" /></div>
    <VAlert v-if="pagination.error" type="error" variant="tonal" density="compact" class="mb-3">
      <div class="d-flex align-center justify-space-between ga-2">
        <span>{{ pagination.error }}</span>
        <VBtn size="small" variant="text" @click="emit('retry')">重试</VBtn>
      </div>
    </VAlert>
    <div v-if="canView && (pagination.loading || pagination.total > 0)" class="dm-history-headrow">
      <slot name="columns"><span>记录时间</span><span>任务 / 摘要</span><span class="dm-history-status-heading">状态</span><span></span></slot>
    </div>
    <div ref="body" class="dm-history-scroll" role="region" :aria-label="label" tabindex="0" :aria-busy="pagination.loading">
      <slot />
    </div>
    <footer class="dm-history-pagination">
      <span class="dm-history-count dm-history-range" aria-live="polite">{{ range }}</span>
      <VPagination v-if="pages > 1" class="dm-history-pages" :model-value="pagination.page" :length="pages"
        :total-visible="5" density="compact" :aria-label="label + '分页'"
        previous-aria-label="上一页" next-aria-label="下一页"
        @update:model-value="emit('page', $event)" />
      <span class="dm-history-count dm-history-page-size">{{ pageSize }} 条 / 页</span>
      <nav class="dm-history-mobile-pages" :aria-label="label + '分页'">
        <VBtn icon="mdi-chevron-left" variant="text" size="small" title="上一页" aria-label="上一页"
          :disabled="pagination.page <= 1" @click="emit('page', pagination.page - 1)" />
        <span class="dm-history-count" aria-live="polite">第 {{ pagination.page }} / {{ pages }} 页 · 共 {{ pagination.total }} 条</span>
        <VBtn icon="mdi-chevron-right" variant="text" size="small" title="下一页" aria-label="下一页"
          :disabled="pagination.page >= pages" @click="emit('page', pagination.page + 1)" />
      </nav>
    </footer>
  </section>
</template>
