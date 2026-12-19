import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { u as useRequestScope, g as getPluginApi, t as toPosterThumbnail, i as isApiRequestCancellation, o as openNativeSubscription, p as postPluginApi, _ as _export_sfc, a as usePluginHost } from './host-DX-69wGq.js';
import { u as useManagementPermissions, a as useRankDialog, e as radarLetters, o as observationProgress, c as useRankMediaActions, s as sourceDescriptor, b as rankNames, f as rankIconColors, d as doubanDispatchUrl } from './mediaPresentation-Mc-6LPWn.js';

const {ref: ref$1,computed,watch: watch$1,onMounted: onMounted$1} = await importShared('vue');


function useDashboardRuntime(props) {
  const dashboardPluginId = computed(
    () => String(props.pluginId || props.config?.id || 'DoubanCenter').trim() || 'DoubanCenter',
  );

  const { canManage, permissionError } = useManagementPermissions(() => props.api, () => dashboardPluginId.value);

  const config = ref$1({});
  const rankHistory = ref$1({});
  const folioData = ref$1({});
  const loading = ref$1(false);
  const folioLoading = ref$1(false);
  const refreshing = ref$1(false);
  const subscribeResult = ref$1('');
  const refreshResult = ref$1('');
  const loadError = ref$1('');
  const pendingObservations = ref$1([]);
  const showObsDrawer = ref$1(false);
  const onlyNew = ref$1(false);
  const activeRankKey = ref$1('');
  const actionKey = ref$1('');
  const blacklistDialog = ref$1(false);
  const blacklistKeyword = ref$1('');
  const blacklistTarget = ref$1(null);
  let observationEpoch = 0;
  let decisionEpoch = 0;
  const dashboardRankKeys = computed(() => Array.isArray(config.value.dashboard_rank_keys)
    ? config.value.dashboard_rank_keys.slice(0, 6) : Object.keys(rankHistory.value).slice(0, 6));
  watch$1(dashboardRankKeys, keys => {
    if (keys.length > 1) {
      if (activeRankKey.value && !keys.includes(activeRankKey.value)) activeRankKey.value = '';
    } else {
      activeRankKey.value = keys[0] || '';
    }
  }, { immediate: true });
  const allRankItems = computed(() => {
    const keys = dashboardRankKeys.value;
    const lists = keys.map(rk => ({ rk, items: rankHistory.value[rk] || [] }));
    const maxLen = lists.reduce((acc, entry) => Math.max(acc, entry.items.length), 0);
    const seen = new Set();
    const merged = [];
    for (let i = 0; i < maxLen; i += 1) {
      for (const { rk, items } of lists) {
        const item = items[i];
        if (!item) continue
        const id = (item.media_source && item.media_id)
          ? `${item.media_source}:${item.media_id}`
          : (item.tmdbid || item.tmdb_id)
            ? `tmdb:${item.tmdbid || item.tmdb_id}`
            : item.douban_id
              ? `douban:${item.douban_id}`
              : `${String(item.title || '').trim().toLowerCase()}|${item.year || ''}`;
        if (seen.has(id)) continue
        seen.add(id);
        merged.push({ ...item, _rankKey: rk, rank_order: i + 1 });
      }
    }
    return merged
  });
  const activeRankItems = computed(() => {
    const source = activeRankKey.value
      ? (rankHistory.value[activeRankKey.value] || []).map((item, index) => ({ ...item, _rankKey: activeRankKey.value, rank_order: index + 1 }))
      : allRankItems.value;
    return source.filter(item => !onlyNew.value || !['in_library', 'subscribed', 'watched'].includes(item.radar_status))
  });
  const { dialogItem, showDialog, dialogResolving, dialogResolveError, dialogResolveToken, showActionDialog } = useRankDialog({
    requestScope: () => requestScope,
    resolveRankMedia: (...args) => resolveRankMedia(...args),
    tmdbIdOf: item => tmdbIdOf(item),
  });

  const timelineImageFailed = ref$1({});
  let loadEpoch = 0;
  let rankEpoch = 0;
  let refreshEpoch = 0;
  let subscribeEpoch = 0;
  const requestScope = useRequestScope(() => [dashboardPluginId.value, props.api, props.hostSdk], () => {
    loadEpoch += 1;
    refreshEpoch += 1;
    subscribeEpoch += 1;
    observationEpoch += 1;
    decisionEpoch += 1;
    dialogResolveToken.value += 1;
    loading.value = false;
    folioLoading.value = false;
    refreshing.value = false;
    dialogResolving.value = false;
    showDialog.value = false;
    subscribeResult.value = '';
    refreshResult.value = '';
    config.value = {};
    rankHistory.value = {};
    folioData.value = {};
    pendingObservations.value = [];
    showObsDrawer.value = false;
    blacklistDialog.value = false;
    blacklistTarget.value = null;
    blacklistKeyword.value = '';
    actionKey.value = '';
  }, load);

  const TIMELINE_MONTH_LIMIT = 3;
  const TIMELINE_ITEM_LIMIT = 50;
  const INITIAL_LOAD_TIMEOUT_MS = 8000;
  const TIMELINE_RETRY_DELAYS_MS = [800, 2500];
  const TIMELINE_RETRY_TIMEOUT_MS = 12000;

  function rankColorOf(key) {
    return rankIconColors[key] || rankIconColors.unknown
  }

  function rankIconStyle(key) {
    return { color: rankColorOf(key) }
  }

  function rankNameOf(key, item = null) {
    if (item?.rank_name) return item.rank_name
    const option = (config.value?.rank_options || []).find(entry => entry?.value === key);
    return option?.title || rankNames[key] || key
  }

  const {
    mediaTypeOf,
    normalizeApiData,
    queryString,
    requestRankSubscription,
    resolveRankMedia,
    tmdbIdOf,
  } = useRankMediaActions({
    api: () => props.api,
    pluginId: () => dashboardPluginId.value,
    rankNameOf,
  });

  async function requestFolioData(timeoutMs) {
    const response = await getPluginApi(props.api, dashboardPluginId.value, 'folio_data', { timeoutMs });
    if (response?.success === false) throw new Error(response.message || '追影时间线加载失败')
    return response
  }

  async function loadFolioData() {
    const owner = requestScope.capture();
    const epoch = loadEpoch;
    const current = () => owner() && epoch === loadEpoch;
    let lastError = null;
    for (let attempt = 0; attempt <= TIMELINE_RETRY_DELAYS_MS.length; attempt += 1) {
      if (!current()) return null
      if (attempt > 0) {
        if (!await requestScope.wait(TIMELINE_RETRY_DELAYS_MS[attempt - 1]) || !current()) return null
      }
      try {
        const timeoutMs = attempt === 0 ? INITIAL_LOAD_TIMEOUT_MS : TIMELINE_RETRY_TIMEOUT_MS;
        return await requestFolioData(timeoutMs)
      } catch (error) {
        if (!current()) return null
        lastError = error;
        if (error?.code === 'PLUGIN_API_TIMEOUT' && attempt > 0) break
      }
    }
    throw lastError || new Error('追影时间线加载失败')
  }

  async function load() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture();
    const epoch = ++loadEpoch;
    const rankRequestEpoch = rankEpoch;
    const current = () => owner() && epoch === loadEpoch;
    loading.value = true;
    folioLoading.value = true;
    loadError.value = '';
    const errors = [];
    const folioRequest = Promise.allSettled([loadFolioData()]);
    void loadPendingObservations();
    const coreRequests = [
      { label: '仪表配置', run: getPluginApi(props.api, dashboardPluginId.value, 'config', { timeoutMs: INITIAL_LOAD_TIMEOUT_MS }) },
      { label: '榜单快照', run: getPluginApi(props.api, dashboardPluginId.value, 'rank_history', { timeoutMs: INITIAL_LOAD_TIMEOUT_MS }) },
    ];
    const coreResults = await Promise.allSettled(coreRequests.map(item => item.run));
    if (!current()) return

    coreResults.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        if (result.value?.success === false) {
          errors.push(coreRequests[index].label);
          return
        }
        const data = normalizeApiData(result.value);
        if (index === 0) config.value = data || {};
        else if (rankRequestEpoch === rankEpoch) rankHistory.value = data || {};
        return
      }
      errors.push(coreRequests[index].label);
      console.error(`[DoubanCenter] ${coreRequests[index].label}加载失败`, result.reason);
    });
    loading.value = false;

    const [folioResult] = await folioRequest;
    if (!current()) return
    if (folioResult.status === 'fulfilled') {
      if (folioResult.value?.success === false) {
        errors.push('追影时间线');
        } else {
          folioData.value = normalizeApiData(folioResult.value) || {};
          timelineImageFailed.value = {};
        }
    } else {
      errors.push('追影时间线');
      console.error('[DoubanCenter] 追影时间线加载失败', folioResult.reason);
    }
    folioLoading.value = false;
    loadError.value = errors.length ? `部分数据加载失败：${errors.join('、')}` : '';
  }

  async function refreshDashboard() {
    if (!canManage.value || refreshing.value || !requestScope.isActive()) return
    const owner = requestScope.capture();
    const epoch = ++refreshEpoch;
    const current = () => owner() && epoch === refreshEpoch;
    refreshing.value = true;
    refreshResult.value = '';
    try {
      const res = await postPluginApi(props.api, dashboardPluginId.value, 'refresh_rss', {});
      if (!current()) return
      if (res.success) {
        rankEpoch += 1;
        if (res.data) rankHistory.value = res.data;
        refreshResult.value = 'RSS 已刷新';
      } else {
        refreshResult.value = res.message || 'RSS 刷新失败';
      }
    } catch (e) {
      if (!current()) return
      refreshResult.value = `刷新失败: ${e}`;
    }
    refreshing.value = false;
    requestScope.later(() => { if (current()) refreshResult.value = ''; }, 3000);
  }

  async function loadPendingObservations(silent = true) {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture();
    const epoch = ++observationEpoch;
    try {
      const response = await getPluginApi(props.api, dashboardPluginId.value, 'pending_observations', { feedback: 'silent' });
      if (!owner() || epoch !== observationEpoch) return
      if (response?.success === false) throw new Error(response.message || '观察队列加载失败')
      const data = normalizeApiData(response);
      pendingObservations.value = Array.isArray(data) ? data : [];
    } catch (error) {
      if (!silent && owner() && epoch === observationEpoch) throw error
    }
  }

  function openBlacklistDialog(item, index) {
    if (!canManage.value || actionKey.value || !requestScope.isActive()) return
    blacklistTarget.value = { item, index };
    blacklistKeyword.value = item.title || '';
    blacklistDialog.value = true;
  }

  async function decideObservation(path, item, index, keyword = '') {
    if (!canManage.value || actionKey.value || !requestScope.isActive()) return
    const owner = requestScope.capture();
    const epoch = ++decisionEpoch;
    const current = () => owner() && epoch === decisionEpoch;
    actionKey.value = `${path}:${item.unique || index}`;
    subscribeResult.value = '';
    try {
      const params = queryString({ unique: item.unique, rank_key: item.rank_key, title: item.title, keyword });
      const response = await postPluginApi(props.api, dashboardPluginId.value, `${path}?${params}`, {});
      if (!current()) return
      if (!response?.success) throw new Error(response?.message || '操作失败')
      subscribeResult.value = response.message || '观察决策已完成';
      blacklistDialog.value = false;
      // Supersede the initial snapshot before issuing the post-decision read.
      const rankRequestEpoch = ++rankEpoch;
      await Promise.allSettled([loadPendingObservations(false), (async () => {
        const result = await getPluginApi(props.api, dashboardPluginId.value, 'rank_history', { timeoutMs: INITIAL_LOAD_TIMEOUT_MS });
        if (!current() || rankRequestEpoch !== rankEpoch) return
        if (result?.success === false) throw new Error(result.message || '榜单快照加载失败')
        rankHistory.value = normalizeApiData(result) || {};
      })()]).then(results => {
        if (current() && results.some(result => result.status === 'rejected')) subscribeResult.value += '；部分数据刷新失败，请重试';
      });
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) subscribeResult.value = `操作失败：${error?.message || error}`;
    } finally {
      if (current()) actionKey.value = '';
    }
  }

  const promoteObservation = (item, index) => decideObservation('promote_observation', item, index);
  const deleteObservation = (item, index) => decideObservation('delete_observation', item, index);
  async function confirmBlacklistObservation() {
    if (!blacklistTarget.value || !blacklistKeyword.value.trim()) return
    const { item, index } = blacklistTarget.value;
    await decideObservation('blacklist_observation', item, index, blacklistKeyword.value.trim());
  }

  function markTimelineImageFailed(key) {
    timelineImageFailed.value = { ...timelineImageFailed.value, [key]: true };
  }

  function dialogPoster() {
    const item = dialogItem.value?.item || {};
    return toPosterThumbnail(item.poster || item.poster_path || item.cover)
  }

  async function subscribeViaNativeDialog(rk, item, current) {
    const open = props.nativeSubscribe;
    const media = await resolveRankMedia(rk, item);
    if (!current()) return
    await openNativeSubscription(open, media);
    if (!current()) return
    subscribeResult.value = '已打开 MP 原生订阅窗口';
  }

  async function subscribeRankItem(rk, item, current) {
    const res = await requestRankSubscription(rk, item);
    if (!current()) return
    if (!res?.success) throw new Error(res?.message || '订阅失败')
    subscribeResult.value = res?.message || `${item.title || ''} 已添加订阅`;
  }

  async function doSubscribe() {
    if (!dialogItem.value || dialogResolving.value) return
    if (!requestScope.isActive()) return
    const owner = requestScope.capture();
    const epoch = ++subscribeEpoch;
    const current = () => owner() && epoch === subscribeEpoch;
    const { rk, item } = dialogItem.value;
    showDialog.value = false;
    subscribeResult.value = '';
    try {
      if (props.nativeSubscribe) await subscribeViaNativeDialog(rk, item, current);
      else await subscribeRankItem(rk, item, current);
    } catch (e) {
      if (!current() || isApiRequestCancellation(e)) return
      subscribeResult.value = `订阅失败: ${e?.message || e}`;
    }
    if (current()) requestScope.later(() => { if (current()) subscribeResult.value = ''; }, 3000);
  }

  function sourceButtonColor() {
    if (!dialogItem.value) return 'primary'
    const { rk, item } = dialogItem.value;
    return sourceDescriptor(rk, item, config.value).color
  }

  function sourceButtonIcon() {
    if (!dialogItem.value) return 'mdi-link-variant'
    const { rk, item } = dialogItem.value;
    return sourceDescriptor(rk, item, config.value).icon
  }

  function sourceButtonLabel() {
    if (!dialogItem.value) return '详情'
    const { rk, item } = dialogItem.value;
    return sourceDescriptor(rk, item, config.value).label
  }

  function sourceButtonUrl() {
    if (!dialogItem.value) return ''
    const { rk, item } = dialogItem.value;
    return sourceDescriptor(rk, item, config.value).url
  }

  function sourceButtonAppUrl() {
    if (!dialogItem.value) return ''
    const { rk, item } = dialogItem.value;
    return sourceDescriptor(rk, item, config.value).appUrl || ''
  }

  function sourceButtonHref() {
    const webUrl = sourceButtonUrl();
    return sourceButtonAppUrl() || webUrl
  }

  function openSource(event) {
    const appUrl = sourceButtonAppUrl();
    if (!appUrl) {
      showDialog.value = false;
      return
    }
    event?.preventDefault?.();
    showDialog.value = false;
    window.open(appUrl, '_blank');
  }

  function doOpenTmdb() {
    if (!dialogItem.value) return
    const { rk, item } = dialogItem.value;
    const tmdbId = tmdbIdOf(item);
    if (!tmdbId) return
    const mediaType = mediaTypeOf(rk, item);
    const url = mediaType === 'movie' ? `https://www.themoviedb.org/movie/${tmdbId}` : `https://www.themoviedb.org/tv/${tmdbId}`;
    showDialog.value = false;
    window.open(url, '_blank');
  }

  const timelineGroups = computed(() => {
    const data = folioData.value || {};
    const limitMonth = TIMELINE_MONTH_LIMIT;
    const limitNum = TIMELINE_ITEM_LIMIT;
    const entries = Object.entries(data)
      .filter(([, v]) => v && typeof v === 'object' && v.timestamp)
      .map(([key, val]) => ({ key, ...val }))
      .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
    const groups = [];
    let currentGroup = null;
    for (const entry of entries) {
      const d = new Date(entry.timestamp);
      const monthKey = `${d.getFullYear()}-${d.getMonth() + 1}`;
      if (!currentGroup || currentGroup.monthKey !== monthKey) {
        if (groups.length >= limitMonth) break
        currentGroup = { monthKey, year: d.getFullYear(), month: d.getMonth() + 1, label: `${d.getFullYear()}年${d.getMonth() + 1}月`, items: [] };
        groups.push(currentGroup);
      }
      if (currentGroup.items.length < limitNum) {
        const poster = toPosterThumbnail(entry.poster_path);
        currentGroup.items.push({ key: entry.key, subject_name: entry.display_title || entry.subject_name || entry.key, subject_id: entry.subject_id, poster, type: entry.type });
      }
    }
    return groups
  });

  onMounted$1(load);

  return {
    pendingObservations, showObsDrawer, onlyNew, activeRankKey, dashboardRankKeys, allRankItems, activeRankItems,
    actionKey, blacklistDialog, blacklistKeyword, blacklistTarget, observationProgress, radarLetters,
    loadPendingObservations, promoteObservation, deleteObservation, openBlacklistDialog, confirmBlacklistObservation,
    rankColorOf,
    rankIconStyle,
    rankNameOf,
    requestFolioData,
    loadFolioData,
    load,
    refreshDashboard,
    showActionDialog,
    markTimelineImageFailed,
    dialogPoster,
    subscribeViaNativeDialog,
    subscribeRankItem,
    doSubscribe,
    sourceButtonColor,
    sourceButtonIcon,
    sourceButtonLabel,
    sourceButtonUrl,
    sourceButtonAppUrl,
    sourceButtonHref,
    openSource,
    doOpenTmdb,
    dashboardPluginId,
    config,
    rankHistory,
    folioData,
    loading,
    folioLoading,
    refreshing,
    subscribeResult,
    refreshResult,
    loadError,
    dialogItem,
    showDialog,
    dialogResolving,
    dialogResolveError,
    dialogResolveToken,
    timelineImageFailed,
    loadEpoch,
    rankEpoch,
    refreshEpoch,
    subscribeEpoch,
    requestScope,
    TIMELINE_MONTH_LIMIT,
    TIMELINE_ITEM_LIMIT,
    INITIAL_LOAD_TIMEOUT_MS,
    TIMELINE_RETRY_DELAYS_MS,
    TIMELINE_RETRY_TIMEOUT_MS,
    timelineGroups,
    canManage,
    permissionError,
    mediaTypeOf,
    normalizeApiData,
    requestRankSubscription,
    resolveRankMedia,
    tmdbIdOf,
  }
}

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,unref:_unref,toDisplayString:_toDisplayString,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,createTextVNode:_createTextVNode,withCtx:_withCtx,createBlock:_createBlock,renderList:_renderList,Fragment:_Fragment,normalizeStyle:_normalizeStyle,normalizeClass:_normalizeClass,withModifiers:_withModifiers,withKeys:_withKeys,isRef:_isRef} = await importShared('vue');


const _hoisted_1 = { class: "dc-dash-header" };
const _hoisted_2 = { class: "dc-dash-controls" };
const _hoisted_3 = ["aria-expanded"];
const _hoisted_4 = ["aria-pressed"];
const _hoisted_5 = { class: "dc-progress-slot" };
const _hoisted_6 = { class: "dc-load-alert__content" };
const _hoisted_7 = {
  key: 3,
  class: "dc-obs-drawer",
  "aria-label": "待决观察速决抽屉"
};
const _hoisted_8 = { class: "dc-obs-poster" };
const _hoisted_9 = { class: "dc-obs-info" };
const _hoisted_10 = ["aria-valuenow"];
const _hoisted_11 = {
  key: 0,
  class: "dc-obs-trend"
};
const _hoisted_12 = { class: "dc-obs-actions" };
const _hoisted_13 = {
  key: 4,
  class: "dc-timeline"
};
const _hoisted_14 = { class: "dc-rank-head" };
const _hoisted_15 = { class: "dc-timeline-months" };
const _hoisted_16 = { class: "text-caption text-medium-emphasis mb-1" };
const _hoisted_17 = { class: "dc-timeline-posters" };
const _hoisted_18 = ["href", "title"];
const _hoisted_19 = {
  key: 1,
  class: "dc-ph"
};
const _hoisted_20 = {
  class: "dc-rank-stream",
  "aria-label": "榜单焦点海报带"
};
const _hoisted_21 = {
  class: "dc-rank-tabs",
  role: "tablist",
  "aria-label": "榜单选择"
};
const _hoisted_22 = ["aria-selected"];
const _hoisted_23 = ["aria-selected", "onClick"];
const _hoisted_24 = ["onClick"];
const _hoisted_25 = { class: "dc-poster-art" };
const _hoisted_26 = {
  key: 1,
  class: "dc-poster-placeholder"
};
const _hoisted_27 = { class: "dc-poster-order" };
const _hoisted_28 = ["title"];
const _hoisted_29 = { class: "dc-poster-info" };
const _hoisted_30 = { class: "dc-poster-title" };
const _hoisted_31 = { class: "dc-poster-meta" };
const _hoisted_32 = {
  key: 1,
  class: "dc-rank-empty"
};
const _hoisted_33 = { class: "dc-keyword-label" };
const _hoisted_34 = ["value"];

const {ref,watch,nextTick,onMounted,onUnmounted} = await importShared('vue');


const _sfc_main = {
  __name: 'Dashboard',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: '' },
  config: { type: Object, default: () => ({}) },
  allowRefresh: { type: Boolean, default: true },
  nativeSubscribe: { type: Function, default: null },
},
  setup(__props) {

const props = __props;
const host = usePluginHost(props, { onBack: () => {
  if (blacklistDialog.value) { blacklistDialog.value = false; return true }
  if (showDialog.value) { showDialog.value = false; return true }
  if (showObsDrawer.value) { showObsDrawer.value = false; return true }
  return false
} });
const {
  rankColorOf, rankNameOf, load, refreshDashboard, showActionDialog, markTimelineImageFailed,
  dialogPoster, doSubscribe, sourceButtonColor, sourceButtonIcon, sourceButtonLabel,
  sourceButtonUrl, sourceButtonHref, openSource, doOpenTmdb, rankHistory, loading, folioLoading, refreshing, subscribeResult, refreshResult, loadError,
  dialogItem, showDialog, dialogResolving, dialogResolveError, timelineImageFailed, timelineGroups,
  canManage, permissionError, tmdbIdOf,
  pendingObservations, showObsDrawer, onlyNew, activeRankKey, dashboardRankKeys, allRankItems, activeRankItems,
  actionKey, blacklistDialog, blacklistKeyword, observationProgress, radarLetters,
  promoteObservation, deleteObservation, openBlacklistDialog, confirmBlacklistObservation,
} = useDashboardRuntime(host.props);

const timelineScroll = ref(null);
const timelineFadeRight = ref(false);
let timelineObserver = null;

function updateTimelineFade() {
  const el = timelineScroll.value;
  timelineFadeRight.value = Boolean(el && (el.scrollWidth - el.clientWidth - el.scrollLeft) > 4);
}

watch(timelineScroll, el => {
  timelineObserver?.disconnect();
  timelineObserver = null;
  if (el && typeof ResizeObserver === 'function') {
    timelineObserver = new ResizeObserver(updateTimelineFade);
    timelineObserver.observe(el);
  }
  nextTick(updateTimelineFade);
});
watch(timelineGroups, () => { nextTick(updateTimelineFade); });
onMounted(() => {
  nextTick(updateTimelineFade);
  if (typeof window !== 'undefined') window.addEventListener?.('resize', updateTimelineFade);
});
onUnmounted(() => {
  timelineObserver?.disconnect();
  timelineObserver = null;
  if (typeof window !== 'undefined') window.removeEventListener?.('resize', updateTimelineFade);
});

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VImg = _resolveComponent("VImg");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VCardText = _resolveComponent("VCardText");
  const _component_VCardTitle = _resolveComponent("VCardTitle");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VAvatar = _resolveComponent("VAvatar");
  const _component_VCardSubtitle = _resolveComponent("VCardSubtitle");
  const _component_VCardItem = _resolveComponent("VCardItem");

  return (_openBlock(), _createBlock(_component_VCard, {
    class: "dc-card dc-dash",
    variant: "flat"
  }, {
    default: _withCtx(() => [
      _createElementVNode("div", _hoisted_1, [
        _createVNode(_component_VIcon, {
          icon: "mdi-book-open-page-variant-outline",
          size: "18",
          class: "dc-dash-icon"
        }),
        _cache[12] || (_cache[12] = _createElementVNode("span", { class: "dc-dash-title" }, "豆瓣中心", -1)),
        _createElementVNode("div", _hoisted_2, [
          (_unref(pendingObservations).length)
            ? (_openBlock(), _createElementBlock("button", {
                key: 0,
                type: "button",
                class: "dc-dash-obs-pill",
                "aria-expanded": _unref(showObsDrawer),
                onClick: _cache[0] || (_cache[0] = $event => (showObsDrawer.value = !_unref(showObsDrawer)))
              }, "待决观察 (" + _toDisplayString(_unref(pendingObservations).length) + ")", 9, _hoisted_3))
            : _createCommentVNode("", true),
          _createElementVNode("button", {
            type: "button",
            class: "dc-dash-filter-pill",
            "aria-pressed": _unref(onlyNew),
            onClick: _cache[1] || (_cache[1] = $event => (onlyNew.value = !_unref(onlyNew)))
          }, "仅看新片", 8, _hoisted_4),
          (props.allowRefresh)
            ? (_openBlock(), _createBlock(_component_VBtn, {
                key: 1,
                variant: "text",
                size: "small",
                "prepend-icon": "mdi-refresh",
                class: "dc-dash-refresh text-none",
                loading: _unref(refreshing),
                disabled: !_unref(canManage),
                title: _unref(canManage) ? '刷新榜单' : _unref(permissionError) || '刷新榜单需要管理员权限',
                "aria-label": "刷新榜单",
                onClick: _unref(refreshDashboard)
              }, {
                default: _withCtx(() => [...(_cache[11] || (_cache[11] = [
                  _createTextVNode("刷新", -1)
                ]))]),
                _: 1
              }, 8, ["loading", "disabled", "title", "onClick"]))
            : _createCommentVNode("", true)
        ])
      ]),
      _createVNode(_component_VDivider),
      _createElementVNode("div", _hoisted_5, [
        (_unref(loading) || _unref(folioLoading))
          ? (_openBlock(), _createBlock(_component_VProgressLinear, {
              key: 0,
              indeterminate: "",
              color: "primary",
              height: "2",
              "aria-label": "正在刷新"
            }))
          : _createCommentVNode("", true)
      ]),
      _createVNode(_component_VCardText, {
        class: "dc-dash-body",
        tabindex: "0",
        role: "region",
        "aria-label": "追影时间线与榜单"
      }, {
        default: _withCtx(() => [
          (_unref(loadError))
            ? (_openBlock(), _createBlock(_component_VAlert, {
                key: 0,
                type: "warning",
                variant: "tonal",
                density: "compact",
                class: "mb-2 dc-load-alert"
              }, {
                default: _withCtx(() => [
                  _createElementVNode("div", _hoisted_6, [
                    _createElementVNode("span", null, _toDisplayString(_unref(loadError)), 1),
                    _createVNode(_component_VBtn, {
                      variant: "text",
                      size: "small",
                      "prepend-icon": "mdi-refresh",
                      class: "text-none",
                      loading: _unref(loading) || _unref(folioLoading),
                      onClick: _unref(load)
                    }, {
                      default: _withCtx(() => [...(_cache[13] || (_cache[13] = [
                        _createTextVNode("重试", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading", "onClick"])
                  ])
                ]),
                _: 1
              }))
            : _createCommentVNode("", true),
          (_unref(subscribeResult))
            ? (_openBlock(), _createBlock(_component_VAlert, {
                key: 1,
                type: _unref(subscribeResult).includes('失败') ? 'error' : 'success',
                variant: "tonal",
                class: "mb-2",
                text: _unref(subscribeResult),
                density: "compact",
                closable: "",
                "onClick:close": _cache[2] || (_cache[2] = $event => (subscribeResult.value = ''))
              }, null, 8, ["type", "text"]))
            : _createCommentVNode("", true),
          (_unref(refreshResult))
            ? (_openBlock(), _createBlock(_component_VAlert, {
                key: 2,
                type: _unref(refreshResult).includes('已刷新') ? 'success' : 'error',
                variant: "tonal",
                class: "mb-2",
                text: _unref(refreshResult),
                density: "compact",
                closable: "",
                "onClick:close": _cache[3] || (_cache[3] = $event => (refreshResult.value = ''))
              }, null, 8, ["type", "text"]))
            : _createCommentVNode("", true),
          (_unref(showObsDrawer) && _unref(pendingObservations).length)
            ? (_openBlock(), _createElementBlock("section", _hoisted_7, [
                _cache[17] || (_cache[17] = _createElementVNode("div", { class: "dc-rank-head" }, "待决观察速决", -1)),
                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(pendingObservations), (item, i) => {
                  return (_openBlock(), _createElementBlock("div", {
                    key: item.unique || i,
                    class: "dc-obs-row"
                  }, [
                    _createElementVNode("div", _hoisted_8, [
                      (item.poster)
                        ? (_openBlock(), _createBlock(_component_VImg, {
                            key: 0,
                            src: _unref(toPosterThumbnail)(item.poster),
                            cover: ""
                          }, null, 8, ["src"]))
                        : (_openBlock(), _createBlock(_component_VIcon, {
                            key: 1,
                            icon: "mdi-clock-outline",
                            size: "18"
                          }))
                    ]),
                    _createElementVNode("div", _hoisted_9, [
                      _createElementVNode("strong", null, _toDisplayString(item.title), 1),
                      _createElementVNode("div", null, _toDisplayString(item.rank_name || _unref(rankNameOf)(item.rank_key, item)) + " · 观察 " + _toDisplayString(item.elapsed_days || 0) + "/" + _toDisplayString(item.observe_days || 0) + " 天", 1),
                      _createElementVNode("div", {
                        class: "dc-obs-progress",
                        role: "progressbar",
                        "aria-label": "观察进度",
                        "aria-valuenow": Math.round(_unref(observationProgress)(item) * 100),
                        "aria-valuemin": "0",
                        "aria-valuemax": "100"
                      }, [
                        _createElementVNode("span", {
                          style: _normalizeStyle({ width: _unref(observationProgress)(item) * 100 + '%' })
                        }, null, 4)
                      ], 8, _hoisted_10),
                      (item.trend_label)
                        ? (_openBlock(), _createElementBlock("span", _hoisted_11, _toDisplayString(item.trend_label), 1))
                        : _createCommentVNode("", true)
                    ]),
                    _createElementVNode("div", _hoisted_12, [
                      _createVNode(_component_VBtn, {
                        variant: "tonal",
                        size: "x-small",
                        color: "primary",
                        disabled: !_unref(canManage) || !!_unref(actionKey),
                        loading: _unref(actionKey) === 'promote_observation:' + (item.unique || i),
                        onClick: $event => (_unref(promoteObservation)(item, i))
                      }, {
                        default: _withCtx(() => [...(_cache[14] || (_cache[14] = [
                          _createTextVNode("提前订阅", -1)
                        ]))]),
                        _: 1
                      }, 8, ["disabled", "loading", "onClick"]),
                      _createVNode(_component_VBtn, {
                        variant: "text",
                        size: "x-small",
                        color: "warning",
                        disabled: !_unref(canManage) || !!_unref(actionKey),
                        loading: _unref(actionKey) === 'blacklist_observation:' + (item.unique || i),
                        onClick: $event => (_unref(openBlacklistDialog)(item, i))
                      }, {
                        default: _withCtx(() => [...(_cache[15] || (_cache[15] = [
                          _createTextVNode("加黑名", -1)
                        ]))]),
                        _: 1
                      }, 8, ["disabled", "loading", "onClick"]),
                      _createVNode(_component_VBtn, {
                        variant: "text",
                        size: "x-small",
                        disabled: !_unref(canManage) || !!_unref(actionKey),
                        loading: _unref(actionKey) === 'delete_observation:' + (item.unique || i),
                        onClick: $event => (_unref(deleteObservation)(item, i))
                      }, {
                        default: _withCtx(() => [...(_cache[16] || (_cache[16] = [
                          _createTextVNode("忽略", -1)
                        ]))]),
                        _: 1
                      }, 8, ["disabled", "loading", "onClick"])
                    ])
                  ]))
                }), 128))
              ]))
            : _createCommentVNode("", true),
          (_unref(timelineGroups).length)
            ? (_openBlock(), _createElementBlock("section", _hoisted_13, [
                _createElementVNode("div", _hoisted_14, [
                  _createVNode(_component_VIcon, {
                    icon: "mdi-timeline-clock-outline",
                    size: "14",
                    class: "mr-1"
                  }),
                  _cache[18] || (_cache[18] = _createTextVNode("追影时间线", -1))
                ]),
                _createElementVNode("div", {
                  ref_key: "timelineScroll",
                  ref: timelineScroll,
                  class: _normalizeClass(["dc-timeline-scroll", { 'dc-fade-right': timelineFadeRight.value }]),
                  onScrollPassive: updateTimelineFade
                }, [
                  _createElementVNode("div", _hoisted_15, [
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(timelineGroups), (group) => {
                      return (_openBlock(), _createElementBlock("div", {
                        key: group.monthKey,
                        class: "dc-timeline-month"
                      }, [
                        _createElementVNode("div", _hoisted_16, [
                          _createTextVNode(_toDisplayString(group.label) + " ", 1),
                          _createVNode(_component_VChip, {
                            size: "x-small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(group.items.length), 1)
                            ]),
                            _: 2
                          }, 1024)
                        ]),
                        _createElementVNode("div", _hoisted_17, [
                          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(group.items, (item) => {
                            return (_openBlock(), _createElementBlock("a", {
                              key: item.key,
                              href: _unref(doubanDispatchUrl)(item.subject_id, item.type),
                              target: "_blank",
                              rel: "noopener noreferrer",
                              class: "dc-poster",
                              title: item.subject_name
                            }, [
                              (item.poster && !_unref(timelineImageFailed)[item.key])
                                ? (_openBlock(), _createBlock(_component_VImg, {
                                    key: 0,
                                    src: item.poster,
                                    width: "60",
                                    height: "90",
                                    cover: "",
                                    class: "rounded",
                                    onError: $event => (_unref(markTimelineImageFailed)(item.key))
                                  }, null, 8, ["src", "onError"]))
                                : (_openBlock(), _createElementBlock("div", _hoisted_19, [
                                    _createVNode(_component_VIcon, {
                                      icon: "mdi-filmstrip",
                                      size: "14"
                                    })
                                  ]))
                            ], 8, _hoisted_18))
                          }), 128))
                        ])
                      ]))
                    }), 128))
                  ])
                ], 34)
              ]))
            : _createCommentVNode("", true),
          _createElementVNode("section", _hoisted_20, [
            _createElementVNode("div", _hoisted_21, [
              (_unref(dashboardRankKeys).length > 1)
                ? (_openBlock(), _createElementBlock("button", {
                    key: 0,
                    type: "button",
                    role: "tab",
                    "aria-selected": !_unref(activeRankKey),
                    class: "dc-rank-tab",
                    onClick: _cache[4] || (_cache[4] = $event => (activeRankKey.value = ''))
                  }, [
                    _cache[19] || (_cache[19] = _createTextVNode("全部榜单 ", -1)),
                    _createElementVNode("span", null, _toDisplayString(_unref(allRankItems).length), 1)
                  ], 8, _hoisted_22))
                : _createCommentVNode("", true),
              (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(dashboardRankKeys), (rk) => {
                return (_openBlock(), _createElementBlock("button", {
                  key: rk,
                  type: "button",
                  role: "tab",
                  "aria-selected": _unref(activeRankKey) === rk,
                  class: "dc-rank-tab",
                  onClick: $event => (activeRankKey.value = rk)
                }, [
                  _createElementVNode("span", {
                    class: "dc-rank-dot",
                    style: _normalizeStyle({ background: _unref(rankColorOf)(rk) })
                  }, null, 4),
                  _createTextVNode(_toDisplayString(_unref(rankNameOf)(rk, _unref(rankHistory)[rk]?.[0])) + " ", 1),
                  _createElementVNode("span", null, _toDisplayString((_unref(rankHistory)[rk] || []).length), 1)
                ], 8, _hoisted_23))
              }), 128))
            ]),
            (_unref(activeRankItems).length)
              ? (_openBlock(), _createElementBlock("div", {
                  key: 0,
                  class: _normalizeClass(["dc-poster-strip", { 'dc-poster-strip--balanced': _unref(activeRankItems).length <= 6 }]),
                  tabindex: "0",
                  role: "region",
                  "aria-label": "榜单海报"
                }, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(activeRankItems), (item, idx) => {
                    return (_openBlock(), _createElementBlock("button", {
                      key: `${item._rankKey || _unref(activeRankKey)}-${item.unique || item.rank_order}-${idx}`,
                      type: "button",
                      class: "dc-poster-card",
                      onClick: $event => (_unref(showActionDialog)(item._rankKey || _unref(activeRankKey), item))
                    }, [
                      _createElementVNode("div", _hoisted_25, [
                        (item.poster)
                          ? (_openBlock(), _createBlock(_component_VImg, {
                              key: 0,
                              src: _unref(toPosterThumbnail)(item.poster),
                              width: "100%",
                              height: "100%",
                              cover: "",
                              class: "dc-art-img"
                            }, null, 8, ["src"]))
                          : (_openBlock(), _createElementBlock("div", _hoisted_26, [
                              _createVNode(_component_VIcon, {
                                icon: "mdi-filmstrip",
                                size: "28"
                              })
                            ])),
                        _createElementVNode("span", _hoisted_27, _toDisplayString(_unref(activeRankKey) ? '#' + item.rank_order : _unref(rankNameOf)(item._rankKey, item)), 1),
                        (_unref(radarLetters)[item.radar_status])
                          ? (_openBlock(), _createElementBlock("span", {
                              key: 2,
                              class: _normalizeClass(["dc-radar", 'dc-radar--' + item.radar_status]),
                              title: item.radar_label
                            }, _toDisplayString(_unref(radarLetters)[item.radar_status]), 11, _hoisted_28))
                          : _createCommentVNode("", true)
                      ]),
                      _createElementVNode("div", _hoisted_29, [
                        _createElementVNode("span", _hoisted_30, _toDisplayString(item.title), 1),
                        _createElementVNode("span", _hoisted_31, [
                          _createTextVNode(_toDisplayString(item.year || '年份待定'), 1),
                          (item.wish_count)
                            ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                                _createTextVNode(" · 想看 " + _toDisplayString(item.wish_count), 1)
                              ], 64))
                            : (!_unref(activeRankKey) && item.rank_order)
                              ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
                                  _createTextVNode(" · #" + _toDisplayString(item.rank_order), 1)
                                ], 64))
                              : _createCommentVNode("", true)
                        ])
                      ])
                    ], 8, _hoisted_24))
                  }), 128))
                ], 2))
              : (_openBlock(), _createElementBlock("div", _hoisted_32, [
                  (!_unref(dashboardRankKeys).length)
                    ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                        _createTextVNode("请在配置页「仪表显示」中选择要显示的榜单")
                      ], 64))
                    : (_unref(onlyNew))
                      ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
                          _cache[21] || (_cache[21] = _createTextVNode("该榜暂无未处理新片 ", -1)),
                          _createVNode(_component_VBtn, {
                            variant: "text",
                            size: "small",
                            onClick: _cache[5] || (_cache[5] = $event => (onlyNew.value = false))
                          }, {
                            default: _withCtx(() => [...(_cache[20] || (_cache[20] = [
                              _createTextVNode("查看全部", -1)
                            ]))]),
                            _: 1
                          })
                        ], 64))
                      : (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
                          _createTextVNode("暂无榜单数据")
                        ], 64))
                ]))
          ])
        ]),
        _: 1
      }),
      _createVNode(_component_VDialog, {
        modelValue: _unref(blacklistDialog),
        "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => (_isRef(blacklistDialog) ? (blacklistDialog).value = $event : null)),
        "max-width": "420"
      }, {
        default: _withCtx(() => [
          _createVNode(_component_VCard, {
            rounded: "lg",
            class: "dc-blacklist-dialog"
          }, {
            default: _withCtx(() => [
              _createVNode(_component_VCardTitle, { class: "dc-blacklist-title" }, {
                default: _withCtx(() => [...(_cache[22] || (_cache[22] = [
                  _createTextVNode("提词加黑名", -1)
                ]))]),
                _: 1
              }),
              _createVNode(_component_VCardText, null, {
                default: _withCtx(() => [
                  _createElementVNode("label", _hoisted_33, [
                    _cache[23] || (_cache[23] = _createTextVNode("黑名单关键词", -1)),
                    _createElementVNode("input", {
                      value: _unref(blacklistKeyword),
                      class: "dc-keyword-input",
                      "aria-label": "黑名单关键词",
                      maxlength: "200",
                      onInput: _cache[6] || (_cache[6] = $event => (blacklistKeyword.value = $event.target.value)),
                      onKeydown: _cache[7] || (_cache[7] = _withKeys(_withModifiers((...args) => (_unref(confirmBlacklistObservation) && _unref(confirmBlacklistObservation)(...args)), ["prevent"]), ["enter"]))
                    }, null, 40, _hoisted_34)
                  ])
                ]),
                _: 1
              }),
              _createVNode(_component_VCardActions, null, {
                default: _withCtx(() => [
                  _createVNode(_component_VBtn, {
                    variant: "text",
                    size: "small",
                    onClick: _cache[8] || (_cache[8] = $event => (blacklistDialog.value = false))
                  }, {
                    default: _withCtx(() => [...(_cache[24] || (_cache[24] = [
                      _createTextVNode("取消", -1)
                    ]))]),
                    _: 1
                  }),
                  _createVNode(_component_VBtn, {
                    variant: "flat",
                    color: "warning",
                    size: "small",
                    disabled: !_unref(canManage) || !_unref(blacklistKeyword).trim() || !!_unref(actionKey),
                    loading: _unref(actionKey).startsWith('blacklist_observation:'),
                    onClick: _unref(confirmBlacklistObservation)
                  }, {
                    default: _withCtx(() => [...(_cache[25] || (_cache[25] = [
                      _createTextVNode("确认加黑名", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled", "loading", "onClick"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]),
        _: 1
      }, 8, ["modelValue"]),
      _createVNode(_component_VDialog, {
        modelValue: _unref(showDialog),
        "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => (_isRef(showDialog) ? (showDialog).value = $event : null)),
        "max-width": "420"
      }, {
        default: _withCtx(() => [
          _createVNode(_component_VCard, {
            rounded: "lg",
            class: "dc-action-dialog"
          }, {
            default: _withCtx(() => [
              _createVNode(_component_VCardItem, { class: "dc-dialog-header" }, {
                prepend: _withCtx(() => [
                  _createVNode(_component_VAvatar, {
                    size: "36",
                    rounded: "md",
                    class: "mr-2"
                  }, {
                    default: _withCtx(() => [
                      (_unref(dialogPoster)())
                        ? (_openBlock(), _createBlock(_component_VImg, {
                            key: 0,
                            src: _unref(dialogPoster)()
                          }, null, 8, ["src"]))
                        : (_openBlock(), _createBlock(_component_VIcon, {
                            key: 1,
                            icon: "mdi-filmstrip"
                          }))
                    ]),
                    _: 1
                  })
                ]),
                default: _withCtx(() => [
                  _createVNode(_component_VCardTitle, { class: "dc-dialog-title" }, {
                    default: _withCtx(() => [
                      _createTextVNode(_toDisplayString(_unref(dialogItem)?.item?.title || ''), 1)
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VCardSubtitle, { class: "dc-dialog-subtitle" }, {
                    default: _withCtx(() => [
                      _createTextVNode(_toDisplayString(_unref(dialogItem)?.rk ? _unref(rankNameOf)(_unref(dialogItem).rk, _unref(dialogItem).item) : ''), 1)
                    ]),
                    _: 1
                  })
                ]),
                _: 1
              }),
              _createVNode(_component_VDivider),
              (_unref(dialogResolveError))
                ? (_openBlock(), _createBlock(_component_VAlert, {
                    key: 0,
                    type: "warning",
                    variant: "tonal",
                    density: "compact",
                    class: "mx-3 mt-3",
                    text: _unref(dialogResolveError)
                  }, null, 8, ["text"]))
                : _createCommentVNode("", true),
              _createVNode(_component_VCardActions, { class: "dc-dialog-actions" }, {
                default: _withCtx(() => [
                  _createVNode(_component_VBtn, {
                    variant: "flat",
                    color: "primary",
                    "prepend-icon": "mdi-plus-circle-outline",
                    class: "dc-dialog-action text-none",
                    disabled: _unref(dialogResolving),
                    onClick: _unref(doSubscribe)
                  }, {
                    default: _withCtx(() => [...(_cache[26] || (_cache[26] = [
                      _createTextVNode("订阅", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled", "onClick"]),
                  _createVNode(_component_VBtn, {
                    variant: "tonal",
                    "prepend-icon": "mdi-movie-open-outline",
                    class: "dc-dialog-action dc-dialog-action--tmdb text-none",
                    loading: _unref(dialogResolving),
                    disabled: _unref(dialogResolving) || !_unref(tmdbIdOf)(_unref(dialogItem)?.item),
                    onClick: _unref(doOpenTmdb)
                  }, {
                    default: _withCtx(() => [...(_cache[27] || (_cache[27] = [
                      _createTextVNode("TMDB", -1)
                    ]))]),
                    _: 1
                  }, 8, ["loading", "disabled", "onClick"]),
                  _createVNode(_component_VBtn, {
                    href: _unref(sourceButtonHref)() || undefined,
                    target: "_blank",
                    rel: "noopener noreferrer",
                    variant: "tonal",
                    color: _unref(sourceButtonColor)(),
                    "prepend-icon": _unref(sourceButtonIcon)(),
                    disabled: !_unref(sourceButtonUrl)(),
                    class: "dc-dialog-action text-none",
                    onClick: _unref(openSource)
                  }, {
                    default: _withCtx(() => [
                      _createTextVNode(_toDisplayString(_unref(sourceButtonLabel)()), 1)
                    ]),
                    _: 1
                  }, 8, ["href", "color", "prepend-icon", "disabled", "onClick"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]),
        _: 1
      }, 8, ["modelValue"])
    ]),
    _: 1
  }))
}
}

};
const Dashboard = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-4deb4f28"]]);

export { Dashboard as default };
