<script setup>
import { ref } from 'vue'
import { toPosterThumbnail } from '../api'
import { doubanDispatchUrl } from '../source'
import { usePluginHost } from '../../host.js'
import { useDiscoveryRuntime } from './useDiscoveryRuntime'
import PageActionDialog from '../page/PageActionDialog.vue'
const props = defineProps({
  hostSdk: { type: Object, default: null }, api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'DoubanCenter' }, sourcePluginId: { type: String, default: '' },
  nativeSubscribe: { type: Function, default: null },
})
const emit = defineEmits(['open-settings'])
const host = usePluginHost(props, { onBack: () => discovery.closeOverlays() })
const discovery = useDiscoveryRuntime(host.props)
const searchField = ref(null)
const statuses = [{ value: '', label: '全部状态' }, { value: 'new', label: '新片' }, { value: 'observing', label: '观察中' }, { value: 'subscribed', label: '已订阅' }, { value: 'in_library', label: '已入库' }, { value: 'watched', label: '已看过' }]
const types = [{ value: '', label: '全部类型' }, { value: 'movie', label: '电影' }, { value: 'tv', label: '剧集' }]
function openSettings() { if (discovery.canManage) emit('open-settings') }
defineExpose({ closeOverlays: () => discovery.closeOverlays() })
</script>

<template>
  <div class="dc-discovery">
    <VToolbar height="64" density="comfortable" class="dc-discovery-toolbar">
      <VIcon icon="mdi-compass-outline" size="18" class="dc-discovery-icon" />
      <span class="dc-discovery-title">豆瓣中心</span>
      <div class="dc-seg-tabs" role="tablist" aria-label="发现视图">
        <button type="button" role="tab" :aria-selected="discovery.activeTab === 'ranks'" @click="discovery.selectTab('ranks')">榜单选片厅</button>
        <button type="button" role="tab" :aria-selected="discovery.activeTab === 'archive'" @click="discovery.selectTab('archive')">追影档案墙</button>
      </div>
      <div class="dc-discovery-tools">
        <VBtn icon="mdi-refresh" size="40" variant="text" title="刷新当前视图" aria-label="刷新当前视图" :loading="discovery.loading" @click="discovery.refreshDiscovery" />
        <VBtn icon="mdi-cog-outline" size="40" variant="text" :title="discovery.canManage ? '插件设置' : (discovery.permissionError || '设置需要管理员权限')" aria-label="插件设置" :disabled="!discovery.canManage" @click="openSettings" />
      </div>
    </VToolbar>
    <div class="dc-progress-slot"><VProgressLinear v-if="discovery.loading" indeterminate color="primary" height="2" aria-label="正在刷新" /></div>
    <VAlert v-if="discovery.loadError" type="warning" variant="tonal" density="compact" class="ma-3"><div class="dc-load-feedback"><span>{{ discovery.loadError }}</span><VBtn variant="text" size="small" @click="discovery.refreshDiscovery">重试</VBtn></div></VAlert>
    <VAlert v-if="discovery.actionMessage" :type="discovery.actionOk ? 'success' : 'error'" variant="tonal" density="compact" class="ma-3" closable @click:close="discovery.actionMessage = ''">{{ discovery.actionMessage }}</VAlert>
    <div class="dc-discovery-body">
      <template v-if="discovery.activeTab === 'ranks'">
        <div class="dc-disc-filters">
          <div class="dc-disc-ranks" role="group" aria-label="榜单筛选">
            <button type="button" class="dc-filter-pill" :aria-pressed="!discovery.activeRankKey" @click="discovery.activeRankKey = ''">全部聚合</button>
            <button v-for="rank in discovery.rankOptions" :key="rank.key" type="button" class="dc-filter-pill" :aria-pressed="discovery.activeRankKey === rank.key" @click="discovery.activeRankKey = rank.key">{{ rank.title }} <span>{{ rank.count }}</span></button>
          </div>
          <div class="dc-disc-controls">
            <div class="dc-search"><VIcon icon="mdi-magnify" size="16" /><input ref="searchField" :value="discovery.search" type="search" class="dc-search-input" placeholder="搜索片名 / 剧名..." aria-label="搜索片名 / 剧名" @input="discovery.search = $event.target.value" /><button v-if="discovery.search" type="button" class="dc-search-clear" title="清除搜索" aria-label="清除搜索" @click="discovery.search = ''; searchField?.focus()">×</button></div>
            <button type="button" class="dc-filter-pill" :aria-pressed="discovery.hideProcessed" @click="discovery.hideProcessed = !discovery.hideProcessed">隐藏已入库/已订阅</button>
            <VBtn variant="text" size="small" prepend-icon="mdi-rss" :title="discovery.canManage ? '刷新 RSS' : (discovery.permissionError || '刷新 RSS 需要管理员权限')" :disabled="!discovery.canManage" :loading="discovery.refreshing" @click="discovery.refreshRss">刷新 RSS</VBtn>
          </div>
          <div class="dc-filter-row" role="group" aria-label="状态筛选"><button v-for="status in statuses" :key="status.value" type="button" class="dc-filter-pill" :aria-pressed="discovery.statusFilter === status.value" @click="discovery.statusFilter = status.value">{{ status.label }}</button></div>
          <div class="dc-filter-row" role="group" aria-label="媒体类型筛选"><button v-for="type in types" :key="type.value" type="button" class="dc-filter-pill" :aria-pressed="discovery.typeFilter === type.value" @click="discovery.typeFilter = type.value">{{ type.label }}</button><span class="dc-result-count">{{ discovery.visibleItems.length }} 部</span></div>
        </div>
        <div v-if="discovery.visibleItems.length" class="dc-poster-wall">
          <article v-for="item in discovery.visibleItems" :key="item.identity" class="dc-discovery-card">
            <button type="button" class="dc-poster-open" :aria-label="'查看 ' + item.title" @click="discovery.showActionDialog(item.rankKey, item)">
              <div class="dc-disc-art">
                <VImg v-if="item.poster" :src="toPosterThumbnail(item.poster)" width="100%" height="100%" cover class="dc-art-img" />
                <div v-else class="dc-disc-placeholder"><VIcon icon="mdi-filmstrip" size="32" /></div>
                <span class="dc-rank-badge">{{ discovery.activeRankKey ? '#' + item.rankOrder : discovery.rankNameOf(item.rankKey, item) }}</span>
                <span v-if="discovery.radarLabels[item.radar_status]" class="dc-status-badge" :class="'dc-status--' + item.radar_status">{{ discovery.radarLabels[item.radar_status] }}</span>
                <span v-if="!discovery.activeRankKey && item.rankKeys.length > 1" class="dc-multi-rank">{{ item.rankKeys.length }} 榜上榜</span>
              </div>
              <span class="dc-card-title">{{ item.title }}</span>
              <span class="dc-card-caption">{{ item.year || '年份待定' }} · {{ item.wish_count ? '想看 ' + item.wish_count : discovery.rankNameOf(item.rankKey, item) }}</span>
            </button>
            <VBtn variant="flat" color="primary" size="small" class="dc-quick-subscribe" :loading="discovery.subscribing" :disabled="discovery.subscribing" @click.stop="discovery.quickSubscribe(item)">一键订阅</VBtn>
          </article>
        </div>
        <div v-else-if="!discovery.loading" class="dc-discovery-empty">暂无符合条件的影片</div>
      </template>
      <template v-else>
        <div class="dc-folio-kpis">
          <div class="dc-folio-kpi"><span>本月已看</span><strong>{{ discovery.archiveKpis.month }}</strong></div>
          <div class="dc-folio-kpi"><span>累计归档观影</span><strong>{{ discovery.archiveKpis.total }}</strong></div>
          <div class="dc-folio-kpi"><span>电影 / 剧集占比</span><strong>{{ discovery.archiveKpis.movies }} / {{ discovery.archiveKpis.series }}</strong><div class="dc-type-ratio" role="img" :aria-label="'电影 ' + discovery.archiveKpis.movies + '，剧集 ' + discovery.archiveKpis.series"><span :style="{ width: discovery.archiveKpis.movieRatio + '%' }" /></div></div>
          <div class="dc-folio-kpi"><span>最近同步</span><strong class="dc-folio-date">{{ discovery.archiveKpis.latest ? String(discovery.archiveKpis.latest).slice(0, 10) : '暂无记录' }}</strong><small>{{ discovery.archiveKpis.months }} 个归档月份</small></div>
        </div>
        <div class="dc-disc-controls dc-archive-controls">
          <div class="dc-search"><VIcon icon="mdi-magnify" size="16" /><input :value="discovery.archiveSearch" type="search" class="dc-search-input" placeholder="搜索观影档案..." aria-label="搜索观影档案" @input="discovery.archiveSearch = $event.target.value" /><button v-if="discovery.archiveSearch" type="button" class="dc-search-clear" title="清除档案搜索" aria-label="清除档案搜索" @click="discovery.archiveSearch = ''">×</button></div>
          <div class="dc-filter-row" role="group" aria-label="档案类型筛选"><button v-for="type in types" :key="type.value" type="button" class="dc-filter-pill" :aria-pressed="discovery.archiveType === type.value" @click="discovery.archiveType = type.value">{{ type.value ? type.label : '全部' }}</button></div>
        </div>
        <section v-for="group in discovery.archiveGroups" :key="group.key" class="dc-archive-month">
          <div class="dc-month-heading"><h2>{{ group.label }}</h2><VChip size="x-small" variant="tonal">{{ group.items.length }} 部</VChip></div>
          <div class="dc-archive-wall">
            <button v-for="item in group.items" :key="item.key" type="button" class="dc-poster-open dc-archive-poster" @click="discovery.showWatched(item)">
              <div class="dc-disc-art"><VImg v-if="item.poster_path || item.poster" :src="toPosterThumbnail(item.poster_path || item.poster)" width="100%" height="100%" cover class="dc-art-img" /><div v-else class="dc-disc-placeholder"><VIcon icon="mdi-filmstrip" size="28" /></div></div>
              <span class="dc-card-title">{{ item.title }}</span><span class="dc-card-caption">{{ item.watch_status === 'do' ? '在看' : '看过' }} · {{ String(item.timestamp).slice(0, 10) }}</span>
            </button>
          </div>
        </section>
        <div v-if="!discovery.archiveGroups.length && !discovery.loading" class="dc-discovery-empty">暂无符合条件的观影档案</div>
      </template>
    </div>
    <PageActionDialog :page="discovery" />
    <VDialog v-model="discovery.watchedDialog" max-width="420">
      <VCard rounded="lg" class="dc-action-dialog dc-watched-dialog">
        <VCardTitle class="dc-watched-title">{{ discovery.watchedItem?.title }}</VCardTitle>
        <VCardText class="dc-watched-content">
          <VImg v-if="discovery.watchedItem?.poster_path || discovery.watchedItem?.poster" :src="toPosterThumbnail(discovery.watchedItem.poster_path || discovery.watchedItem.poster)" width="96" aspect-ratio="2/3" cover />
          <dl><dt>观影日期</dt><dd>{{ discovery.watchedItem?.timestamp }}</dd><dt>媒体类型</dt><dd>{{ discovery.mediaTypeOf('', discovery.watchedItem) === 'movie' ? '电影' : '剧集' }}</dd><dt>观看状态</dt><dd>{{ discovery.watchedItem?.watch_status === 'do' ? '在看' : '看过' }}</dd><template v-if="discovery.mediaTypeOf('', discovery.watchedItem) === 'tv' && (discovery.watchedItem?.season ?? discovery.watchedItem?.origin?.season) != null"><dt>季号</dt><dd>{{ discovery.watchedItem?.season ?? discovery.watchedItem?.origin?.season }}</dd></template></dl>
        </VCardText>
        <VCardActions><VBtn variant="text" size="small" @click="discovery.watchedDialog = false">关闭</VBtn><VBtn variant="tonal" color="primary" size="small" :href="discovery.watchedItem?.subject_id ? doubanDispatchUrl(discovery.watchedItem.subject_id, discovery.watchedItem.type) : undefined" :disabled="!discovery.watchedItem?.subject_id" target="_blank" rel="noopener noreferrer">打开豆瓣</VBtn></VCardActions>
      </VCard>
    </VDialog>
  </div>
</template>

<style scoped>
.dc-discovery { container: dc-discovery / inline-size; width: 100%; min-width: 0; background: transparent; color: rgba(var(--v-theme-on-surface), 0.88); font-variant-numeric: tabular-nums; }
.dc-discovery .dc-discovery-toolbar.dc-discovery-toolbar { background: transparent; min-height: 56px; padding-block: 0; padding-inline: 12px 4px; justify-content: center; }
.dc-discovery-icon { margin-right: 8px; flex-shrink: 0; }
.dc-discovery-title { font-size: 18px; font-weight: 600; line-height: 24px; white-space: nowrap; }
.dc-discovery-tools { display: flex; flex: 0 0 auto; flex-wrap: nowrap; gap: 4px; margin-left: auto; }
.dc-discovery-tools .dc-tool.dc-tool { width: 40px; height: 40px; }
.dc-seg-tabs { display: flex; min-width: 0; margin-inline: 20px; border-radius: 8px; gap: 2px; padding: 3px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.dc-seg-tabs button { padding: 4px 10px; border-radius: 5px; font-size: 12px; white-space: nowrap; color: rgba(var(--v-theme-on-surface), .6); }
.dc-seg-tabs button[aria-selected="true"] { background: rgba(var(--v-theme-on-surface), .07); color: rgba(var(--v-theme-on-surface), .88); font-weight: 600; }
.dc-progress-slot { height: 2px; flex: 0 0 2px; }
.dc-discovery-body { padding: 16px; min-width: 0; }
.dc-disc-filters { display: grid; gap: 10px; margin-bottom: 20px; }
.dc-disc-ranks { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; -ms-overflow-style: none; }
.dc-disc-ranks::-webkit-scrollbar { display: none; }
.dc-disc-controls, .dc-filter-row { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; min-width: 0; }
.dc-filter-pill { border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 999px; padding: 4px 9px; white-space: nowrap; font-size: 12px; color: rgba(var(--v-theme-on-surface), .64); background: transparent; cursor: pointer; flex-shrink: 0; }
.dc-filter-pill[aria-pressed="true"] { color: rgb(var(--v-theme-primary)); border-color: rgba(var(--v-theme-primary), .25); background: rgba(var(--v-theme-primary), .07); }
.dc-search { display: flex; align-items: center; gap: 6px; min-width: 0; width: min(280px, 100%); border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; padding: 5px 8px; }
.dc-search-input { width: 100%; min-width: 0; font-size: 12px; color: rgba(var(--v-theme-on-surface), .88); outline: none; }
.dc-search-input::placeholder { color: rgba(var(--v-theme-on-surface), .45); }
.dc-search:focus-within { outline: 2px solid rgba(var(--v-theme-primary), .4); }
.dc-search-clear { font-size: 18px; line-height: 20px; padding-inline: 4px; }
.dc-result-count { margin-left: auto; font-size: 12px; color: rgba(var(--v-theme-on-surface), .5); }
.dc-poster-wall, .dc-archive-wall { display: grid; grid-template-columns: repeat(auto-fill, minmax(148px, 1fr)); gap: 20px 14px; }
.dc-discovery-card { position: relative; min-width: 0; }
.dc-poster-open { display: block; padding: 0; width: 100%; text-align: left; cursor: pointer; color: inherit; }
.dc-disc-art { position: relative; aspect-ratio: 2 / 3; overflow: hidden; border-radius: 10px; background: rgba(var(--v-theme-on-surface), .055); }
.dc-art-img.dc-art-img { position: absolute; inset: 0; width: 100%; height: 100%; }
.dc-disc-placeholder { height: 100%; display: grid; place-items: center; color: rgba(var(--v-theme-on-surface), .3); }
.dc-card-title { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; min-height: 36px; overflow: hidden; margin-top: 7px; font-size: 13px; font-weight: 600; line-height: 18px; overflow-wrap: anywhere; }
.dc-card-caption { display: block; font-size: 11px; color: rgba(var(--v-theme-on-surface), .55); overflow-wrap: anywhere; }
.dc-rank-badge, .dc-status-badge, .dc-multi-rank { position: absolute; padding: 3px 6px; font-size: 10px; border-radius: 5px; background: rgb(var(--v-theme-surface)); border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.dc-rank-badge { top: 7px; left: 7px; max-width: calc(100% - 14px); overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.dc-status-badge { bottom: 7px; right: 7px; }
.dc-status--in_library { color: rgb(var(--v-theme-info)); }
.dc-status--subscribed { color: rgb(var(--v-theme-primary)); }
.dc-status--observing { color: rgb(var(--v-theme-warning)); }
.dc-multi-rank { bottom: 7px; left: 7px; }
.dc-discovery-card .dc-quick-subscribe.dc-quick-subscribe { position: absolute; top: 50%; left: 10px; right: 10px; transform: translateY(-50%); opacity: 0; pointer-events: none; transition: opacity .15s; box-shadow: 0 4px 14px rgba(0, 0, 0, .35); }
.dc-discovery-card:hover .dc-quick-subscribe, .dc-discovery-card:focus-within .dc-quick-subscribe { opacity: 1; pointer-events: auto; }
.dc-folio-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 18px; }
.dc-folio-kpi { display: flex; flex-direction: column; gap: 7px; padding: 14px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); }
.dc-folio-kpi > span, .dc-folio-kpi small { font-size: 11px; color: rgba(var(--v-theme-on-surface), .55); }
.dc-folio-kpi strong { font-size: 26px; font-weight: 600; color: rgba(var(--v-theme-on-surface), 0.88); font-variant-numeric: tabular-nums; }
.dc-folio-kpi .dc-folio-date { font-size: 17px; }
.dc-type-ratio { height: 3px; border-radius: 3px; overflow: hidden; background: rgba(var(--v-theme-on-surface), .13); }
.dc-type-ratio span { display: block; height: 100%; background: rgba(var(--v-theme-primary), .6); }
.dc-archive-controls { margin-bottom: 20px; }
.dc-archive-month { margin-bottom: 28px; }
.dc-month-heading { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.dc-month-heading h2 { font-size: 15px; font-weight: 600; color: rgba(var(--v-theme-on-surface), 0.88); }
.dc-discovery-empty { padding: 50px 12px; text-align: center; font-size: 13px; color: rgba(var(--v-theme-on-surface), .6); }
.dc-action-dialog.dc-action-dialog { background: rgb(var(--v-theme-surface)); max-height: calc(100dvh - 48px); overflow-y: auto; scrollbar-width: none; -ms-overflow-style: none; }
.dc-action-dialog::-webkit-scrollbar { display: none; }
.dc-watched-title.dc-watched-title { white-space: normal; overflow-wrap: anywhere; font-size: 16px; }
.dc-watched-content.dc-watched-content { display: flex; align-items: flex-start; gap: 16px; }
.dc-watched-content dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 8px; font-size: 12px; }
.dc-watched-content dt { color: rgba(var(--v-theme-on-surface), .55); }
.dc-watched-content dd { margin: 0; overflow-wrap: anywhere; }
.dc-load-feedback { display: flex; justify-content: space-between; align-items: center; }
button:focus-visible { outline: 2px solid rgba(var(--v-theme-primary), .5); outline-offset: -2px; }
@media (hover: none) { .dc-discovery-card .dc-quick-subscribe.dc-quick-subscribe { position: static; transform: none; box-shadow: none; opacity: 1; pointer-events: auto; width: 100%; margin-top: 6px; } }
@container dc-discovery (max-width: 640px) { .dc-discovery-title, .dc-discovery-icon { display: none; } .dc-seg-tabs { margin-inline: 0 4px; } .dc-seg-tabs button { padding-inline: 6px; font-size: 11px; } .dc-discovery-body { padding: 12px; } .dc-folio-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } .dc-poster-wall, .dc-archive-wall { grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 14px 10px; } }
@container dc-discovery (max-width: 300px) { .dc-poster-wall, .dc-archive-wall { grid-template-columns: repeat(2, minmax(0, 1fr)); } .dc-seg-tabs button { padding-inline: 3px; font-size: 10px; } .dc-discovery .dc-discovery-toolbar.dc-discovery-toolbar { padding-inline: 2px; } }
</style>

