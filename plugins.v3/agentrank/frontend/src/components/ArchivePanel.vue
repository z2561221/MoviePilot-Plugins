<script setup>
import { formatTime } from './rankDisplay.js'

defineProps({
  state: { type: Object, required: true },
  archiveEntries: { type: Array, required: true },
  runAction: { type: Function, required: true },
})
</script>

<template>
  <section class="ar-page__pane">
    <div class="ar-page__section-head">
      <div>
        <div class="ar-page__section-title">忽略归档</div>
        <div class="ar-page__section-desc">保留被忽略条目的原排名，可随时恢复推荐。</div>
      </div>
      <VChip size="small" variant="tonal">{{ archiveEntries.length }} 部</VChip>
    </div>

    <VEmptyState class="ar-page__empty" v-if="!archiveEntries.length" icon="mdi-archive-outline" title="暂无忽略记录" text="榜单中点击忽略后，条目会出现在这里。" />
    <div v-else class="ar-page__archive-list">
      <VCard v-for="entry in archiveEntries" :key="entry.candidate_id" variant="outlined" class="ar-page__archive-card">
        <VCardItem>
          <template #prepend>
            <div class="ar-page__archive-rank">#{{ entry.original_rank }}</div>
          </template>
          <VCardTitle class="text-subtitle-2 font-weight-bold">{{ entry.recommendation?.title || entry.candidate_id }}</VCardTitle>
          <VCardSubtitle>忽略于 {{ formatTime(entry.archived_at) }}</VCardSubtitle>
          <template #append>
            <VBtn size="small" variant="tonal" color="primary" class="mr-1" prepend-icon="mdi-backup-restore" :disabled="Boolean(state.loading.action)" @click="runAction(() => state.restore(entry.candidate_id), '推荐已恢复')">恢复</VBtn>
            <VBtn icon="mdi-delete-outline" size="small" variant="text" color="error" :aria-label="`删除归档 ${entry.candidate_id}`" :disabled="Boolean(state.loading.action)" @click="runAction(() => state.deleteArchive(entry.candidate_id), '归档记录已删除')" />
          </template>
        </VCardItem>
        <VCardText v-if="entry.recommendation?.summary" class="ar-page__archive-summary">{{ entry.recommendation.summary }}</VCardText>
      </VCard>
    </div>
  </section>
</template>

<style scoped>
.ar-page .ar-page__archive-card { border-radius: 10px; background: transparent; }
.ar-page__archive-rank { min-width: 38px; height: 32px; display: grid; place-items: center; border-radius: 8px; color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .1); font-size: 12px; font-weight: 700; }
.ar-page .ar-page__archive-summary { padding-top: 0; color: rgba(var(--v-theme-on-surface), .62); font-size: 12px; }
</style>
