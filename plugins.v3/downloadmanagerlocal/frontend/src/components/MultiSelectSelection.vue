<script setup>
defineProps({
  item: { type: Object, required: true },
  index: { type: Number, required: true },
  total: { type: Number, required: true },
})
</script>

<template>
  <span class="dm-select-selection">
    <VChip class="dm-select-chip" size="small" variant="tonal" :title="item.title">{{ item.title }}</VChip>
    <span v-if="index === 0 && total > 1" class="dm-select-more dm-select-more--narrow" :aria-label="`另有 ${total - 1} 项已选`">+{{ total - 1 }}</span>
    <span v-if="index === 2 && total > 3" class="dm-select-more dm-select-more--wide" :aria-label="`另有 ${total - 3} 项已选`">+{{ total - 3 }}</span>
  </span>
</template>
