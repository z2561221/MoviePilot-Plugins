<script setup>
defineProps({
  page: { type: Object, required: true },
})
</script>

<template>
  <VDialog :model-value="page.showDialog" max-width="420" @update:model-value="page.showDialog = $event">
    <VCard rounded="lg" class="dc-action-dialog">
      <VCardItem class="dc-dialog-header">
        <template #prepend>
          <VAvatar size="36" rounded="md" class="mr-2">
            <VImg v-if="page.dialogPoster()" :src="page.dialogPoster()" />
            <VIcon v-else icon="mdi-filmstrip" />
          </VAvatar>
        </template>
        <VCardTitle class="dc-dialog-title">{{ page.dialogItem?.item?.title || '' }}</VCardTitle>
        <VCardSubtitle class="dc-dialog-subtitle">{{ page.dialogItem?.rk ? page.rankNameOf(page.dialogItem.rk, page.dialogItem.item) : '' }}</VCardSubtitle>
      </VCardItem>
      <VDivider />
      <VAlert v-if="page.dialogResolveError" type="warning" variant="tonal" density="compact" class="mx-3 mt-3" :text="page.dialogResolveError" />
      <VCardActions class="dc-dialog-actions">
        <VBtn variant="flat" color="primary" prepend-icon="mdi-plus-circle-outline" class="dc-dialog-action text-none" :disabled="page.dialogResolving" @click="page.doSubscribe">订阅</VBtn>
        <VBtn variant="tonal" prepend-icon="mdi-movie-open-outline" class="dc-dialog-action dc-dialog-action--tmdb text-none" :loading="page.dialogResolving" :disabled="page.dialogResolving || !page.tmdbIdOf(page.dialogItem?.item)" @click="page.doOpenTmdb">TMDB</VBtn>
        <VBtn :href="page.sourceButtonHref() || undefined" target="_blank" rel="noopener noreferrer" variant="tonal" :color="page.sourceButtonColor()" :prepend-icon="page.sourceButtonIcon()" :disabled="!page.sourceButtonUrl()" class="dc-dialog-action text-none" @click="page.openSource">{{ page.sourceButtonLabel() }}</VBtn>
      </VCardActions>
    </VCard>
  </VDialog>
</template>

<style scoped>
.dc-action-dialog.dc-action-dialog { width: 100%; max-width: min(420px, calc(100vw - 48px)); max-height: calc(100dvh - 48px); border-radius: 10px; overflow-y: auto; scrollbar-width: none; font-variant-numeric: tabular-nums; }
.dc-action-dialog::-webkit-scrollbar { display: none; }
.dc-action-dialog .dc-dialog-header.dc-dialog-header { padding: 16px; min-width: 0; }
.dc-action-dialog .dc-dialog-title.dc-dialog-title { padding: 0; font-size: 15px; font-weight: 600; line-height: 1.5; white-space: normal; overflow-wrap: anywhere; }
.dc-action-dialog .dc-dialog-subtitle.dc-dialog-subtitle { padding: 0; margin-top: 2px; font-size: 12px; white-space: normal; overflow-wrap: anywhere; }
.dc-action-dialog .dc-dialog-actions.dc-dialog-actions { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; padding: 12px 16px 16px; }
.dc-action-dialog .dc-dialog-action.dc-dialog-action { min-width: 0; min-height: 36px; height: 36px; margin: 0; padding-inline: 8px; font-size: 13px; letter-spacing: normal; }
.dc-dialog-action--tmdb { color: #0288d1 !important; color: color-mix(in srgb, #0288d1 78%, rgb(var(--v-theme-on-surface)) 22%) !important; }
@media (max-width: 400px) { .dc-action-dialog .dc-dialog-actions.dc-dialog-actions { grid-template-columns: minmax(0, 1fr); } }
</style>
