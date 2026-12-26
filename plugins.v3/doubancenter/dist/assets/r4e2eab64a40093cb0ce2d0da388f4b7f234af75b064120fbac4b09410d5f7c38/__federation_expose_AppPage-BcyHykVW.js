import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import Config from './__federation_expose_Config-D_iGPkCm.js';
import { u as useRequestScope, i as isApiRequestCancellation, t as toPosterThumbnail, g as getPluginApi, p as postPluginApi, o as openNativeSubscription, _ as _export_sfc, a as usePluginHost, b as getPluginConfig, s as savePluginConfig } from './host-D0BJb-ZJ.js';
import { u as useManagementPermissions, a as useRankDialog, m as mediaIdentity, r as radarLabels, b as rankNames, c as useRankMediaActions, s as sourceDescriptor, d as doubanDispatchUrl } from './mediaPresentation-DF6qNHvw.js';
import { P as PageActionDialog } from './PageActionDialog-lDD7-YV3.js';

const {computed,onMounted,reactive,ref: ref$2} = await importShared('vue');

function useDiscoveryRuntime(props) {
  const config = ref$2({}), rankHistory = ref$2({}), folioData = ref$2({});
  const activeTab = ref$2('ranks'), activeRankKey = ref$2('');
  const search = ref$2(''), hideProcessed = ref$2(false), statusFilter = ref$2(''), typeFilter = ref$2('');
  const archiveSearch = ref$2(''), archiveType = ref$2(''), archiveLoaded = ref$2(false);
  const ranksLoading = ref$2(false), archiveLoading = ref$2(false), refreshing = ref$2(false);
  const loadError = ref$2(''), actionMessage = ref$2(''), actionOk = ref$2(true), subscribing = ref$2(false);
  const watchedItem = ref$2(null), watchedDialog = ref$2(false);
  let ranksEpoch = 0, folioEpoch = 0, subscribeEpoch = 0;
  const { canManage, permissionError } = useManagementPermissions(() => props.api, () => props.pluginId);
  const requestScope = useRequestScope(() => [props.pluginId, props.api, props.hostSdk], () => {
    ranksEpoch++; folioEpoch++; subscribeEpoch++;
    ranksLoading.value = false; archiveLoading.value = false; refreshing.value = false; subscribing.value = false;
    dialog.showDialog.value = false; watchedDialog.value = false; watchedItem.value = null;
    config.value = {}; rankHistory.value = {}; folioData.value = {}; archiveLoaded.value = false;
    loadError.value = ''; actionMessage.value = '';
  }, () => activeTab.value === 'archive' ? loadArchive() : loadRanks());
  function rankNameOf(key, item) {
    return item?.rank_name || (config.value.rank_options || []).find(option => option.value === key)?.title || rankNames[key] || key
  }
  const media = useRankMediaActions({ api: () => props.api, pluginId: () => props.pluginId, rankNameOf });
  const dialog = useRankDialog({ requestScope: () => requestScope, resolveRankMedia: media.resolveRankMedia, tmdbIdOf: media.tmdbIdOf });
  const loading = computed(() => refreshing.value || (activeTab.value === 'archive' ? archiveLoading.value : ranksLoading.value));
  async function read(path) {
    const response = await getPluginApi(props.api, props.pluginId, path, { timeoutMs: 8000 });
    if (response?.success === false) throw new Error(response.message || '数据加载失败')
    return media.normalizeApiData(response) || {}
  }
  async function loadRanks() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture(), epoch = ++ranksEpoch;
    const current = () => owner() && epoch === ranksEpoch;
    ranksLoading.value = true; loadError.value = '';
    const results = await Promise.allSettled([
      read('config').then(value => { if (current()) config.value = value; }),
      read('rank_history?scope=discovery&limit=30').then(value => { if (current()) rankHistory.value = value; }),
    ]);
    if (!current()) return
    loadError.value = results.some(result => result.status === 'rejected') ? '部分选片数据加载失败，请重试' : '';
    ranksLoading.value = false;
  }
  async function loadArchive() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture(), epoch = ++folioEpoch;
    const current = () => owner() && epoch === folioEpoch;
    archiveLoading.value = true; loadError.value = '';
    try {
      const data = await read('folio_data?all_months=true');
      if (!current()) return
      folioData.value = data; archiveLoaded.value = true;
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) loadError.value = error?.message || '追影档案加载失败';
    } finally { if (current()) archiveLoading.value = false; }
  }
  async function selectTab(tab) {
    if (!['ranks', 'archive'].includes(tab) || !requestScope.isActive()) return
    activeTab.value = tab; loadError.value = '';
    if (tab === 'archive' && !archiveLoaded.value && !archiveLoading.value) await loadArchive();
  }
  async function refreshDiscovery() {
    if (activeTab.value === 'archive') await loadArchive();
    else await loadRanks();
  }
  async function refreshRss() {
    if (!canManage.value || refreshing.value || !requestScope.isActive()) return
    const current = requestScope.capture();
    refreshing.value = true;
    try {
      const response = await postPluginApi(props.api, props.pluginId, 'refresh_rss', {});
      if (!current()) return
      if (!response?.success) throw new Error(response?.message || 'RSS 刷新失败')
      await loadRanks();
      if (current()) { actionOk.value = true; actionMessage.value = 'RSS 已刷新'; }
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) { actionOk.value = false; actionMessage.value = error?.message || 'RSS 刷新失败'; }
    } finally { if (current()) refreshing.value = false; }
  }
  const rankOptions = computed(() => [...new Set([...Object.keys(rankHistory.value), ...(config.value.rank_options || []).map(option => option.value)])]
    .filter(Boolean).map(key => ({ key, title: rankNameOf(key, rankHistory.value[key]?.[0]), count: (rankHistory.value[key] || []).length })));
  const aggregatedItems = computed(() => {
    const grouped = new Map();
    const entries = activeRankKey.value ? [[activeRankKey.value, rankHistory.value[activeRankKey.value] || []]] : Object.entries(rankHistory.value);
    for (const [rankKey, items] of entries) {
      if (!Array.isArray(items)) continue
      items.forEach((item, index) => {
        const key = mediaIdentity({ ...item, media_type: media.mediaTypeOf(rankKey, item) });
        const existing = grouped.get(key);
        if (existing) {
          if (!existing.rankKeys.includes(rankKey)) existing.rankKeys.push(rankKey);
          // Keep the most informative radar when ranks differ in completeness.
          const precedence = ['in_library', 'watched', 'subscribed', 'observing', 'new'];
          if (precedence.indexOf(item.radar_status) >= 0 && (precedence.indexOf(existing.radar_status) < 0 || precedence.indexOf(item.radar_status) < precedence.indexOf(existing.radar_status))) existing.radar_status = item.radar_status;
        } else grouped.set(key, { ...item, identity: key, rankKey, rankOrder: index + 1, rankKeys: [rankKey] });
      });
    }
    return [...grouped.values()]
  });
  const visibleItems = computed(() => aggregatedItems.value.filter(item =>
    (!search.value.trim() || String(item.title || '').toLocaleLowerCase().includes(search.value.trim().toLocaleLowerCase())) &&
    (!hideProcessed.value || !['in_library', 'subscribed'].includes(item.radar_status)) &&
    (!statusFilter.value || (item.radar_status || 'new') === statusFilter.value) &&
    (!typeFilter.value || media.mediaTypeOf(item.rankKey, item) === typeFilter.value)));

  // The API already applies timeline identity/season rules. Keep its canonical keys;
  // title-level dedup would erase distinct seasons and unresolved records.
  const archiveRecords = computed(() => Object.entries(folioData.value).filter(([, item]) => item && /^\d{4}-\d{2}-\d{2}/.test(String(item.timestamp || '')))
    .map(([key, item]) => ({ ...item, key, title: item.display_title || item.subject_name || item.title || key }))
    .sort((a, b) => String(b.timestamp).localeCompare(String(a.timestamp))));
  const monthOf = item => String(item.timestamp).slice(0, 7);
  const archiveKpis = computed(() => {
    const records = archiveRecords.value, now = new Date();
    const month = String(now.getFullYear()) + '-' + String(now.getMonth() + 1).padStart(2, '0');
    const movies = records.filter(item => media.mediaTypeOf('', item) === 'movie').length;
    return { month: records.filter(item => monthOf(item) === month).length, total: records.length,
      movies, series: records.length - movies, movieRatio: records.length ? movies / records.length * 100 : 0,
      latest: records[0]?.timestamp || '', months: new Set(records.map(monthOf)).size }
  });
  const archiveGroups = computed(() => {
    const months = new Map();
    archiveRecords.value.filter(item => (!archiveSearch.value.trim() || item.title.toLocaleLowerCase().includes(archiveSearch.value.trim().toLocaleLowerCase())) &&
      (!archiveType.value || media.mediaTypeOf('', item) === archiveType.value)).forEach(item => {
      const key = monthOf(item);
      if (!months.has(key)) months.set(key, { key, label: key.slice(0, 4) + '年' + Number(key.slice(5)) + '月', items: [] });
      months.get(key).items.push(item);
    });
    return [...months.values()]
  });
  function showWatched(item) { if (requestScope.isActive()) { watchedItem.value = item; watchedDialog.value = true; } }
  function closeOverlays() {
    if (watchedDialog.value) { watchedDialog.value = false; return true }
    if (dialog.showDialog.value) { dialog.showDialog.value = false; return true }
    return false
  }
  async function subscribeItem(rankKey, item) {
    if (subscribing.value || !requestScope.isActive()) return
    const owner = requestScope.capture(), epoch = ++subscribeEpoch;
    const current = () => owner() && epoch === subscribeEpoch;
    subscribing.value = true; actionMessage.value = '';
    try {
      if (props.nativeSubscribe) {
        const resolved = await media.resolveRankMedia(rankKey, item);
        if (!current()) return
        await openNativeSubscription(props.nativeSubscribe, resolved);
        if (!current()) return
        actionMessage.value = '已打开 MP 原生订阅窗口';
      } else {
        const result = await media.requestRankSubscription(rankKey, item);
        if (!current()) return
        if (!result?.success) throw new Error(result?.message || '订阅失败')
        actionMessage.value = result.message || '已添加订阅';
        await loadRanks();
      }
      if (current()) actionOk.value = true;
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) { actionOk.value = false; actionMessage.value = error?.message || '订阅失败'; }
    } finally { if (current()) subscribing.value = false; }
  }
  async function doSubscribe() {
    if (!dialog.dialogItem.value || dialog.dialogResolving.value) return
    const { rk, item } = dialog.dialogItem.value;
    dialog.showDialog.value = false;
    await subscribeItem(rk, item);
  }
  const quickSubscribe = item => subscribeItem(item.rankKey, item);
  function descriptor() {
    const value = dialog.dialogItem.value;
    return value ? sourceDescriptor(value.rk, value.item, config.value) : { url: '', appUrl: '', label: '详情', icon: 'mdi-link-variant', color: 'primary' }
  }
  function openSource(event) {
    const entry = descriptor();
    dialog.showDialog.value = false;
    if (entry.appUrl) { event?.preventDefault?.(); window.open(entry.appUrl, '_blank', 'noopener'); }
  }
  function doOpenTmdb() {
    const { rk, item } = dialog.dialogItem.value || {};
    const id = media.tmdbIdOf(item);
    if (!id) return
    dialog.showDialog.value = false;
    window.open('https://www.themoviedb.org/' + media.mediaTypeOf(rk, item) + '/' + id, '_blank', 'noopener');
  }
  onMounted(loadRanks);
  return reactive({ config, rankHistory, activeTab, activeRankKey, search, hideProcessed, statusFilter, typeFilter,
    archiveSearch, archiveType, archiveLoaded, loading, loadError, actionMessage, actionOk, subscribing, refreshing,
    canManage, permissionError, rankOptions, aggregatedItems, visibleItems, archiveKpis, archiveGroups, archiveRecords,
    watchedItem, watchedDialog, showWatched, closeOverlays, rankNameOf, radarLabels, requestScope,
    loadRanks, loadArchive, selectTab, refreshDiscovery, refreshRss, quickSubscribe, ...dialog,
    dialogPoster: () => toPosterThumbnail(dialog.dialogItem.value?.item?.poster), doSubscribe, doOpenTmdb, openSource,
    tmdbIdOf: media.tmdbIdOf, mediaTypeOf: media.mediaTypeOf,
    sourceButtonColor: () => descriptor().color, sourceButtonIcon: () => descriptor().icon,
    sourceButtonLabel: () => descriptor().label, sourceButtonUrl: () => descriptor().url,
    sourceButtonHref: () => descriptor().appUrl || descriptor().url,
  })
}

const {resolveComponent:_resolveComponent$1,createVNode:_createVNode$1,createElementVNode:_createElementVNode$1,unref:_unref$1,withCtx:_withCtx$1,openBlock:_openBlock$1,createBlock:_createBlock$1,createCommentVNode:_createCommentVNode$1,toDisplayString:_toDisplayString$1,createTextVNode:_createTextVNode$1,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock$1,normalizeClass:_normalizeClass,withModifiers:_withModifiers,normalizeStyle:_normalizeStyle} = await importShared('vue');


const _hoisted_1$1 = { class: "dc-discovery" };
const _hoisted_2$1 = {
  class: "dc-seg-tabs",
  role: "tablist",
  "aria-label": "发现视图"
};
const _hoisted_3 = ["aria-selected"];
const _hoisted_4 = ["aria-selected"];
const _hoisted_5 = { class: "dc-discovery-tools" };
const _hoisted_6 = { class: "dc-progress-slot" };
const _hoisted_7 = { class: "dc-load-feedback" };
const _hoisted_8 = { class: "dc-discovery-body" };
const _hoisted_9 = { class: "dc-disc-filters" };
const _hoisted_10 = {
  class: "dc-disc-ranks",
  role: "group",
  "aria-label": "榜单筛选"
};
const _hoisted_11 = ["aria-pressed"];
const _hoisted_12 = ["aria-pressed", "onClick"];
const _hoisted_13 = { class: "dc-disc-controls" };
const _hoisted_14 = { class: "dc-search" };
const _hoisted_15 = ["value"];
const _hoisted_16 = ["aria-pressed"];
const _hoisted_17 = {
  class: "dc-filter-row",
  role: "group",
  "aria-label": "状态筛选"
};
const _hoisted_18 = ["aria-pressed", "onClick"];
const _hoisted_19 = {
  class: "dc-filter-row",
  role: "group",
  "aria-label": "媒体类型筛选"
};
const _hoisted_20 = ["aria-pressed", "onClick"];
const _hoisted_21 = { class: "dc-result-count" };
const _hoisted_22 = {
  key: 0,
  class: "dc-poster-wall"
};
const _hoisted_23 = ["aria-label", "onClick"];
const _hoisted_24 = { class: "dc-disc-art" };
const _hoisted_25 = {
  key: 1,
  class: "dc-disc-placeholder"
};
const _hoisted_26 = { class: "dc-rank-badge" };
const _hoisted_27 = {
  key: 3,
  class: "dc-multi-rank"
};
const _hoisted_28 = { class: "dc-card-title" };
const _hoisted_29 = { class: "dc-card-caption" };
const _hoisted_30 = {
  key: 1,
  class: "dc-discovery-empty"
};
const _hoisted_31 = { class: "dc-folio-kpis" };
const _hoisted_32 = { class: "dc-folio-kpi" };
const _hoisted_33 = { class: "dc-folio-kpi" };
const _hoisted_34 = { class: "dc-folio-kpi" };
const _hoisted_35 = ["aria-label"];
const _hoisted_36 = { class: "dc-folio-kpi" };
const _hoisted_37 = { class: "dc-folio-date" };
const _hoisted_38 = { class: "dc-disc-controls dc-archive-controls" };
const _hoisted_39 = { class: "dc-search" };
const _hoisted_40 = ["value"];
const _hoisted_41 = {
  class: "dc-filter-row",
  role: "group",
  "aria-label": "档案类型筛选"
};
const _hoisted_42 = ["aria-pressed", "onClick"];
const _hoisted_43 = { class: "dc-month-heading" };
const _hoisted_44 = { class: "dc-archive-wall" };
const _hoisted_45 = ["onClick"];
const _hoisted_46 = { class: "dc-disc-art" };
const _hoisted_47 = {
  key: 1,
  class: "dc-disc-placeholder"
};
const _hoisted_48 = { class: "dc-card-title" };
const _hoisted_49 = { class: "dc-card-caption" };
const _hoisted_50 = {
  key: 0,
  class: "dc-discovery-empty"
};

const {ref: ref$1} = await importShared('vue');

const _sfc_main$1 = {
  __name: 'DiscoveryContent',
  props: {
  hostSdk: { type: Object, default: null }, api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'DoubanCenter' }, sourcePluginId: { type: String, default: '' },
  nativeSubscribe: { type: Function, default: null },
},
  emits: ['open-settings'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const emit = __emit;
const host = usePluginHost(props, { onBack: () => discovery.closeOverlays() });
const discovery = useDiscoveryRuntime(host.props);
const searchField = ref$1(null);
const statuses = [{ value: '', label: '全部状态' }, { value: 'new', label: '新片' }, { value: 'observing', label: '待定中' }, { value: 'subscribed', label: '已订阅' }, { value: 'in_library', label: '已入库' }, { value: 'watched', label: '已看过' }];
const types = [{ value: '', label: '全部类型' }, { value: 'movie', label: '电影' }, { value: 'tv', label: '剧集' }];
function openSettings() { if (discovery.canManage) emit('open-settings'); }
__expose({ closeOverlays: () => discovery.closeOverlays() });

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent$1("VIcon");
  const _component_VBtn = _resolveComponent$1("VBtn");
  const _component_VToolbar = _resolveComponent$1("VToolbar");
  const _component_VProgressLinear = _resolveComponent$1("VProgressLinear");
  const _component_VAlert = _resolveComponent$1("VAlert");
  const _component_VImg = _resolveComponent$1("VImg");
  const _component_VChip = _resolveComponent$1("VChip");
  const _component_VCardTitle = _resolveComponent$1("VCardTitle");
  const _component_VCardText = _resolveComponent$1("VCardText");
  const _component_VCardActions = _resolveComponent$1("VCardActions");
  const _component_VCard = _resolveComponent$1("VCard");
  const _component_VDialog = _resolveComponent$1("VDialog");

  return (_openBlock$1(), _createElementBlock$1("div", _hoisted_1$1, [
    _createVNode$1(_component_VToolbar, {
      height: "64",
      density: "comfortable",
      class: "dc-discovery-toolbar"
    }, {
      default: _withCtx$1(() => [
        _createVNode$1(_component_VIcon, {
          icon: "mdi-compass-outline",
          size: "18",
          class: "dc-discovery-icon"
        }),
        _cache[11] || (_cache[11] = _createElementVNode$1("span", { class: "dc-discovery-title" }, "豆瓣中心", -1)),
        _createElementVNode$1("div", _hoisted_2$1, [
          _createElementVNode$1("button", {
            type: "button",
            role: "tab",
            "aria-selected": _unref$1(discovery).activeTab === 'ranks',
            onClick: _cache[0] || (_cache[0] = $event => (_unref$1(discovery).selectTab('ranks')))
          }, "榜单选片厅", 8, _hoisted_3),
          _createElementVNode$1("button", {
            type: "button",
            role: "tab",
            "aria-selected": _unref$1(discovery).activeTab === 'archive',
            onClick: _cache[1] || (_cache[1] = $event => (_unref$1(discovery).selectTab('archive')))
          }, "追影档案墙", 8, _hoisted_4)
        ]),
        _createElementVNode$1("div", _hoisted_5, [
          _createVNode$1(_component_VBtn, {
            icon: "mdi-refresh",
            size: "40",
            variant: "text",
            title: "刷新当前视图",
            "aria-label": "刷新当前视图",
            loading: _unref$1(discovery).loading,
            onClick: _unref$1(discovery).refreshDiscovery
          }, null, 8, ["loading", "onClick"]),
          _createVNode$1(_component_VBtn, {
            icon: "mdi-cog-outline",
            size: "40",
            variant: "text",
            title: _unref$1(discovery).canManage ? '插件设置' : (_unref$1(discovery).permissionError || '设置需要管理员权限'),
            "aria-label": "插件设置",
            disabled: !_unref$1(discovery).canManage,
            onClick: openSettings
          }, null, 8, ["title", "disabled"])
        ])
      ]),
      _: 1
    }),
    _createElementVNode$1("div", _hoisted_6, [
      (_unref$1(discovery).loading)
        ? (_openBlock$1(), _createBlock$1(_component_VProgressLinear, {
            key: 0,
            indeterminate: "",
            color: "primary",
            height: "2",
            "aria-label": "正在刷新"
          }))
        : _createCommentVNode$1("", true)
    ]),
    (_unref$1(discovery).loadError)
      ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
          key: 0,
          type: "warning",
          variant: "tonal",
          density: "compact",
          class: "ma-3"
        }, {
          default: _withCtx$1(() => [
            _createElementVNode$1("div", _hoisted_7, [
              _createElementVNode$1("span", null, _toDisplayString$1(_unref$1(discovery).loadError), 1),
              _createVNode$1(_component_VBtn, {
                variant: "text",
                size: "small",
                onClick: _unref$1(discovery).refreshDiscovery
              }, {
                default: _withCtx$1(() => [...(_cache[12] || (_cache[12] = [
                  _createTextVNode$1("重试", -1)
                ]))]),
                _: 1
              }, 8, ["onClick"])
            ])
          ]),
          _: 1
        }))
      : _createCommentVNode$1("", true),
    (_unref$1(discovery).actionMessage)
      ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
          key: 1,
          type: _unref$1(discovery).actionOk ? 'success' : 'error',
          variant: "tonal",
          density: "compact",
          class: "ma-3",
          closable: "",
          "onClick:close": _cache[2] || (_cache[2] = $event => (_unref$1(discovery).actionMessage = ''))
        }, {
          default: _withCtx$1(() => [
            _createTextVNode$1(_toDisplayString$1(_unref$1(discovery).actionMessage), 1)
          ]),
          _: 1
        }, 8, ["type"]))
      : _createCommentVNode$1("", true),
    _createElementVNode$1("div", _hoisted_8, [
      (_unref$1(discovery).activeTab === 'ranks')
        ? (_openBlock$1(), _createElementBlock$1(_Fragment, { key: 0 }, [
            _createElementVNode$1("div", _hoisted_9, [
              _createElementVNode$1("div", _hoisted_10, [
                _createElementVNode$1("button", {
                  type: "button",
                  class: "dc-filter-pill",
                  "aria-pressed": !_unref$1(discovery).activeRankKey,
                  onClick: _cache[3] || (_cache[3] = $event => (_unref$1(discovery).activeRankKey = ''))
                }, "全部聚合", 8, _hoisted_11),
                (_openBlock$1(true), _createElementBlock$1(_Fragment, null, _renderList(_unref$1(discovery).rankOptions, (rank) => {
                  return (_openBlock$1(), _createElementBlock$1("button", {
                    key: rank.key,
                    type: "button",
                    class: "dc-filter-pill",
                    "aria-pressed": _unref$1(discovery).activeRankKey === rank.key,
                    onClick: $event => (_unref$1(discovery).activeRankKey = rank.key)
                  }, [
                    _createTextVNode$1(_toDisplayString$1(rank.title) + " ", 1),
                    _createElementVNode$1("span", null, _toDisplayString$1(rank.count), 1)
                  ], 8, _hoisted_12))
                }), 128))
              ]),
              _createElementVNode$1("div", _hoisted_13, [
                _createElementVNode$1("div", _hoisted_14, [
                  _createVNode$1(_component_VIcon, {
                    icon: "mdi-magnify",
                    size: "16"
                  }),
                  _createElementVNode$1("input", {
                    ref_key: "searchField",
                    ref: searchField,
                    value: _unref$1(discovery).search,
                    type: "search",
                    class: "dc-search-input",
                    placeholder: "搜索片名 / 剧名...",
                    "aria-label": "搜索片名 / 剧名",
                    onInput: _cache[4] || (_cache[4] = $event => (_unref$1(discovery).search = $event.target.value))
                  }, null, 40, _hoisted_15),
                  (_unref$1(discovery).search)
                    ? (_openBlock$1(), _createElementBlock$1("button", {
                        key: 0,
                        type: "button",
                        class: "dc-search-clear",
                        title: "清除搜索",
                        "aria-label": "清除搜索",
                        onClick: _cache[5] || (_cache[5] = $event => {_unref$1(discovery).search = ''; searchField.value?.focus();})
                      }, "×"))
                    : _createCommentVNode$1("", true)
                ]),
                _createElementVNode$1("button", {
                  type: "button",
                  class: "dc-filter-pill",
                  "aria-pressed": _unref$1(discovery).hideProcessed,
                  onClick: _cache[6] || (_cache[6] = $event => (_unref$1(discovery).hideProcessed = !_unref$1(discovery).hideProcessed))
                }, "隐藏已入库/已订阅", 8, _hoisted_16),
                _createVNode$1(_component_VBtn, {
                  variant: "text",
                  size: "small",
                  "prepend-icon": "mdi-rss",
                  title: _unref$1(discovery).canManage ? '刷新 RSS' : (_unref$1(discovery).permissionError || '刷新 RSS 需要管理员权限'),
                  disabled: !_unref$1(discovery).canManage,
                  loading: _unref$1(discovery).refreshing,
                  onClick: _unref$1(discovery).refreshRss
                }, {
                  default: _withCtx$1(() => [...(_cache[13] || (_cache[13] = [
                    _createTextVNode$1("刷新 RSS", -1)
                  ]))]),
                  _: 1
                }, 8, ["title", "disabled", "loading", "onClick"])
              ]),
              _createElementVNode$1("div", _hoisted_17, [
                (_openBlock$1(), _createElementBlock$1(_Fragment, null, _renderList(statuses, (status) => {
                  return _createElementVNode$1("button", {
                    key: status.value,
                    type: "button",
                    class: "dc-filter-pill",
                    "aria-pressed": _unref$1(discovery).statusFilter === status.value,
                    onClick: $event => (_unref$1(discovery).statusFilter = status.value)
                  }, _toDisplayString$1(status.label), 9, _hoisted_18)
                }), 64))
              ]),
              _createElementVNode$1("div", _hoisted_19, [
                (_openBlock$1(), _createElementBlock$1(_Fragment, null, _renderList(types, (type) => {
                  return _createElementVNode$1("button", {
                    key: type.value,
                    type: "button",
                    class: "dc-filter-pill",
                    "aria-pressed": _unref$1(discovery).typeFilter === type.value,
                    onClick: $event => (_unref$1(discovery).typeFilter = type.value)
                  }, _toDisplayString$1(type.label), 9, _hoisted_20)
                }), 64)),
                _createElementVNode$1("span", _hoisted_21, _toDisplayString$1(_unref$1(discovery).visibleItems.length) + " 部", 1)
              ])
            ]),
            (_unref$1(discovery).visibleItems.length)
              ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_22, [
                  (_openBlock$1(true), _createElementBlock$1(_Fragment, null, _renderList(_unref$1(discovery).visibleItems, (item) => {
                    return (_openBlock$1(), _createElementBlock$1("article", {
                      key: item.identity,
                      class: "dc-discovery-card"
                    }, [
                      _createElementVNode$1("button", {
                        type: "button",
                        class: "dc-poster-open",
                        "aria-label": '查看 ' + item.title,
                        onClick: $event => (_unref$1(discovery).showActionDialog(item.rankKey, item))
                      }, [
                        _createElementVNode$1("div", _hoisted_24, [
                          (item.poster)
                            ? (_openBlock$1(), _createBlock$1(_component_VImg, {
                                key: 0,
                                src: _unref$1(toPosterThumbnail)(item.poster),
                                width: "100%",
                                height: "100%",
                                cover: "",
                                class: "dc-art-img"
                              }, null, 8, ["src"]))
                            : (_openBlock$1(), _createElementBlock$1("div", _hoisted_25, [
                                _createVNode$1(_component_VIcon, {
                                  icon: "mdi-filmstrip",
                                  size: "32"
                                })
                              ])),
                          _createElementVNode$1("span", _hoisted_26, _toDisplayString$1(_unref$1(discovery).activeRankKey ? '#' + item.rankOrder : _unref$1(discovery).rankNameOf(item.rankKey, item)), 1),
                          (_unref$1(discovery).radarLabels[item.radar_status])
                            ? (_openBlock$1(), _createElementBlock$1("span", {
                                key: 2,
                                class: _normalizeClass(["dc-status-badge", 'dc-status--' + item.radar_status])
                              }, _toDisplayString$1(_unref$1(discovery).radarLabels[item.radar_status]), 3))
                            : _createCommentVNode$1("", true),
                          (!_unref$1(discovery).activeRankKey && item.rankKeys.length > 1)
                            ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_27, _toDisplayString$1(item.rankKeys.length) + " 榜上榜", 1))
                            : _createCommentVNode$1("", true)
                        ]),
                        _createElementVNode$1("span", _hoisted_28, _toDisplayString$1(item.title), 1),
                        _createElementVNode$1("span", _hoisted_29, _toDisplayString$1(item.year || '年份待定') + " · " + _toDisplayString$1(item.wish_count ? '想看 ' + item.wish_count : _unref$1(discovery).rankNameOf(item.rankKey, item)), 1)
                      ], 8, _hoisted_23),
                      _createVNode$1(_component_VBtn, {
                        variant: "flat",
                        color: "primary",
                        size: "small",
                        class: "dc-quick-subscribe",
                        loading: _unref$1(discovery).subscribing,
                        disabled: _unref$1(discovery).subscribing,
                        onClick: _withModifiers($event => (_unref$1(discovery).quickSubscribe(item)), ["stop"])
                      }, {
                        default: _withCtx$1(() => [...(_cache[14] || (_cache[14] = [
                          _createTextVNode$1("一键订阅", -1)
                        ]))]),
                        _: 1
                      }, 8, ["loading", "disabled", "onClick"])
                    ]))
                  }), 128))
                ]))
              : (!_unref$1(discovery).loading)
                ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_30, "暂无符合条件的影片"))
                : _createCommentVNode$1("", true)
          ], 64))
        : (_openBlock$1(), _createElementBlock$1(_Fragment, { key: 1 }, [
            _createElementVNode$1("div", _hoisted_31, [
              _createElementVNode$1("div", _hoisted_32, [
                _cache[15] || (_cache[15] = _createElementVNode$1("span", null, "本月已看", -1)),
                _createElementVNode$1("strong", null, _toDisplayString$1(_unref$1(discovery).archiveKpis.month), 1)
              ]),
              _createElementVNode$1("div", _hoisted_33, [
                _cache[16] || (_cache[16] = _createElementVNode$1("span", null, "累计归档观影", -1)),
                _createElementVNode$1("strong", null, _toDisplayString$1(_unref$1(discovery).archiveKpis.total), 1)
              ]),
              _createElementVNode$1("div", _hoisted_34, [
                _cache[17] || (_cache[17] = _createElementVNode$1("span", null, "电影 / 剧集占比", -1)),
                _createElementVNode$1("strong", null, _toDisplayString$1(_unref$1(discovery).archiveKpis.movies) + " / " + _toDisplayString$1(_unref$1(discovery).archiveKpis.series), 1),
                _createElementVNode$1("div", {
                  class: "dc-type-ratio",
                  role: "img",
                  "aria-label": '电影 ' + _unref$1(discovery).archiveKpis.movies + '，剧集 ' + _unref$1(discovery).archiveKpis.series
                }, [
                  _createElementVNode$1("span", {
                    style: _normalizeStyle({ width: _unref$1(discovery).archiveKpis.movieRatio + '%' })
                  }, null, 4)
                ], 8, _hoisted_35)
              ]),
              _createElementVNode$1("div", _hoisted_36, [
                _cache[18] || (_cache[18] = _createElementVNode$1("span", null, "最近同步", -1)),
                _createElementVNode$1("strong", _hoisted_37, _toDisplayString$1(_unref$1(discovery).archiveKpis.latest ? String(_unref$1(discovery).archiveKpis.latest).slice(0, 10) : '暂无记录'), 1),
                _createElementVNode$1("small", null, _toDisplayString$1(_unref$1(discovery).archiveKpis.months) + " 个归档月份", 1)
              ])
            ]),
            _createElementVNode$1("div", _hoisted_38, [
              _createElementVNode$1("div", _hoisted_39, [
                _createVNode$1(_component_VIcon, {
                  icon: "mdi-magnify",
                  size: "16"
                }),
                _createElementVNode$1("input", {
                  value: _unref$1(discovery).archiveSearch,
                  type: "search",
                  class: "dc-search-input",
                  placeholder: "搜索观影档案...",
                  "aria-label": "搜索观影档案",
                  onInput: _cache[7] || (_cache[7] = $event => (_unref$1(discovery).archiveSearch = $event.target.value))
                }, null, 40, _hoisted_40),
                (_unref$1(discovery).archiveSearch)
                  ? (_openBlock$1(), _createElementBlock$1("button", {
                      key: 0,
                      type: "button",
                      class: "dc-search-clear",
                      title: "清除档案搜索",
                      "aria-label": "清除档案搜索",
                      onClick: _cache[8] || (_cache[8] = $event => (_unref$1(discovery).archiveSearch = ''))
                    }, "×"))
                  : _createCommentVNode$1("", true)
              ]),
              _createElementVNode$1("div", _hoisted_41, [
                (_openBlock$1(), _createElementBlock$1(_Fragment, null, _renderList(types, (type) => {
                  return _createElementVNode$1("button", {
                    key: type.value,
                    type: "button",
                    class: "dc-filter-pill",
                    "aria-pressed": _unref$1(discovery).archiveType === type.value,
                    onClick: $event => (_unref$1(discovery).archiveType = type.value)
                  }, _toDisplayString$1(type.value ? type.label : '全部'), 9, _hoisted_42)
                }), 64))
              ])
            ]),
            (_openBlock$1(true), _createElementBlock$1(_Fragment, null, _renderList(_unref$1(discovery).archiveGroups, (group) => {
              return (_openBlock$1(), _createElementBlock$1("section", {
                key: group.key,
                class: "dc-archive-month"
              }, [
                _createElementVNode$1("div", _hoisted_43, [
                  _createElementVNode$1("h2", null, _toDisplayString$1(group.label), 1),
                  _createVNode$1(_component_VChip, {
                    size: "x-small",
                    variant: "tonal"
                  }, {
                    default: _withCtx$1(() => [
                      _createTextVNode$1(_toDisplayString$1(group.items.length) + " 部", 1)
                    ]),
                    _: 2
                  }, 1024)
                ]),
                _createElementVNode$1("div", _hoisted_44, [
                  (_openBlock$1(true), _createElementBlock$1(_Fragment, null, _renderList(group.items, (item) => {
                    return (_openBlock$1(), _createElementBlock$1("button", {
                      key: item.key,
                      type: "button",
                      class: "dc-poster-open dc-archive-poster",
                      onClick: $event => (_unref$1(discovery).showWatched(item))
                    }, [
                      _createElementVNode$1("div", _hoisted_46, [
                        (item.poster_path || item.poster)
                          ? (_openBlock$1(), _createBlock$1(_component_VImg, {
                              key: 0,
                              src: _unref$1(toPosterThumbnail)(item.poster_path || item.poster),
                              width: "100%",
                              height: "100%",
                              cover: "",
                              class: "dc-art-img"
                            }, null, 8, ["src"]))
                          : (_openBlock$1(), _createElementBlock$1("div", _hoisted_47, [
                              _createVNode$1(_component_VIcon, {
                                icon: "mdi-filmstrip",
                                size: "28"
                              })
                            ]))
                      ]),
                      _createElementVNode$1("span", _hoisted_48, _toDisplayString$1(item.title), 1),
                      _createElementVNode$1("span", _hoisted_49, _toDisplayString$1(item.watch_status === 'do' ? '在看' : '看过') + " · " + _toDisplayString$1(String(item.timestamp).slice(0, 10)), 1)
                    ], 8, _hoisted_45))
                  }), 128))
                ])
              ]))
            }), 128)),
            (!_unref$1(discovery).archiveGroups.length && !_unref$1(discovery).loading)
              ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_50, "暂无符合条件的观影档案"))
              : _createCommentVNode$1("", true)
          ], 64))
    ]),
    _createVNode$1(PageActionDialog, { page: _unref$1(discovery) }, null, 8, ["page"]),
    _createVNode$1(_component_VDialog, {
      modelValue: _unref$1(discovery).watchedDialog,
      "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((_unref$1(discovery).watchedDialog) = $event)),
      "max-width": "420"
    }, {
      default: _withCtx$1(() => [
        _createVNode$1(_component_VCard, {
          rounded: "lg",
          class: "dc-action-dialog dc-watched-dialog"
        }, {
          default: _withCtx$1(() => [
            _createVNode$1(_component_VCardTitle, { class: "dc-watched-title" }, {
              default: _withCtx$1(() => [
                _createTextVNode$1(_toDisplayString$1(_unref$1(discovery).watchedItem?.title), 1)
              ]),
              _: 1
            }),
            _createVNode$1(_component_VCardText, { class: "dc-watched-content" }, {
              default: _withCtx$1(() => [
                (_unref$1(discovery).watchedItem?.poster_path || _unref$1(discovery).watchedItem?.poster)
                  ? (_openBlock$1(), _createBlock$1(_component_VImg, {
                      key: 0,
                      src: _unref$1(toPosterThumbnail)(_unref$1(discovery).watchedItem.poster_path || _unref$1(discovery).watchedItem.poster),
                      width: "96",
                      "aspect-ratio": "2/3",
                      cover: ""
                    }, null, 8, ["src"]))
                  : _createCommentVNode$1("", true),
                _createElementVNode$1("dl", null, [
                  _cache[20] || (_cache[20] = _createElementVNode$1("dt", null, "观影日期", -1)),
                  _createElementVNode$1("dd", null, _toDisplayString$1(_unref$1(discovery).watchedItem?.timestamp), 1),
                  _cache[21] || (_cache[21] = _createElementVNode$1("dt", null, "媒体类型", -1)),
                  _createElementVNode$1("dd", null, _toDisplayString$1(_unref$1(discovery).mediaTypeOf('', _unref$1(discovery).watchedItem) === 'movie' ? '电影' : '剧集'), 1),
                  _cache[22] || (_cache[22] = _createElementVNode$1("dt", null, "观看状态", -1)),
                  _createElementVNode$1("dd", null, _toDisplayString$1(_unref$1(discovery).watchedItem?.watch_status === 'do' ? '在看' : '看过'), 1),
                  (_unref$1(discovery).mediaTypeOf('', _unref$1(discovery).watchedItem) === 'tv' && (_unref$1(discovery).watchedItem?.season ?? _unref$1(discovery).watchedItem?.origin?.season) != null)
                    ? (_openBlock$1(), _createElementBlock$1(_Fragment, { key: 0 }, [
                        _cache[19] || (_cache[19] = _createElementVNode$1("dt", null, "季号", -1)),
                        _createElementVNode$1("dd", null, _toDisplayString$1(_unref$1(discovery).watchedItem?.season ?? _unref$1(discovery).watchedItem?.origin?.season), 1)
                      ], 64))
                    : _createCommentVNode$1("", true)
                ])
              ]),
              _: 1
            }),
            _createVNode$1(_component_VCardActions, null, {
              default: _withCtx$1(() => [
                _createVNode$1(_component_VBtn, {
                  variant: "text",
                  size: "small",
                  onClick: _cache[9] || (_cache[9] = $event => (_unref$1(discovery).watchedDialog = false))
                }, {
                  default: _withCtx$1(() => [...(_cache[23] || (_cache[23] = [
                    _createTextVNode$1("关闭", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode$1(_component_VBtn, {
                  variant: "tonal",
                  color: "primary",
                  size: "small",
                  href: _unref$1(discovery).watchedItem?.subject_id ? _unref$1(doubanDispatchUrl)(_unref$1(discovery).watchedItem.subject_id, _unref$1(discovery).watchedItem.type) : undefined,
                  disabled: !_unref$1(discovery).watchedItem?.subject_id,
                  target: "_blank",
                  rel: "noopener noreferrer"
                }, {
                  default: _withCtx$1(() => [...(_cache[24] || (_cache[24] = [
                    _createTextVNode$1("打开豆瓣", -1)
                  ]))]),
                  _: 1
                }, 8, ["href", "disabled"])
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"])
  ]))
}
}

};
const DiscoveryContent = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-da746374"]]);

const {unref:_unref,openBlock:_openBlock,createBlock:_createBlock,resolveComponent:_resolveComponent,createCommentVNode:_createCommentVNode,createElementVNode:_createElementVNode,withCtx:_withCtx,createVNode:_createVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "dc-app-page" };
const _hoisted_2 = { class: "dc-progress-slot" };

const {ref} = await importShared('vue');


const _sfc_main = {
  __name: 'AppPage',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  nativeSubscribe: { type: Function, default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: 'DoubanCenter' },
  sourcePluginId: { type: String, default: '' },
},
  setup(__props) {

const props = __props;
const host = usePluginHost(props, { onBack: () => {
    if (settingsDialog.value) {
      settingsDialog.value = false; return true
    }
    if (discoveryContent.value?.closeOverlays()) return true
    return false
  } });
const discoveryContent = ref(null);
const { canManage } = useManagementPermissions(() => host.api, () => host.pluginId);

const configDialogMaxWidth = ref('76rem');
function onConfigLayout(layout) {
  if (typeof layout?.maxWidth === 'string' && layout.maxWidth.trim()) configDialogMaxWidth.value = layout.maxWidth.trim();
}
const settingsDialog = ref(false);
const loadingSettings = ref(false);
const savingSettings = ref(false);
const settingsConfig = ref({});
const pageKey = ref(0);
const snackbar = ref({ show: false, message: '', color: 'success' });
const requestScope = useRequestScope(() => [host.sdk, host.api, host.pluginId], () => {
  settingsDialog.value = false;
  loadingSettings.value = false;
  savingSettings.value = false;
  snackbar.value.show = false;
  settingsConfig.value = {};
});

async function openSettings() {
  if (!canManage.value || loadingSettings.value || !requestScope.isActive()) return
  const current = requestScope.capture();
  loadingSettings.value = true;
  try {
    const config = await getPluginConfig(host.api, host.pluginId);
    if (!current()) return
    settingsConfig.value = config;
    settingsDialog.value = true;
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置加载失败', color: 'error' };
  } finally {
    if (current()) loadingSettings.value = false;
  }
}

async function saveSettings(config) {
  if (!canManage.value || savingSettings.value || !requestScope.isActive()) return
  const current = requestScope.capture();
  savingSettings.value = true;
  try {
    await savePluginConfig(host.api, host.pluginId, config);
    if (!current()) return
    settingsConfig.value = { ...(config || {}) };
    settingsDialog.value = false;
    pageKey.value += 1;
    snackbar.value = { show: true, message: '设置已保存', color: 'success' };
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置保存失败', color: 'error' };
  } finally {
    if (current()) savingSettings.value = false;
  }
}

return (_ctx, _cache) => {
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("main", _hoisted_1, [
    (_openBlock(), _createBlock(DiscoveryContent, {
      ref_key: "discoveryContent",
      ref: discoveryContent,
      key: `${_unref(host).pluginId}-${props.navKey}-${pageKey.value}`,
      "host-sdk": _unref(host).sdk,
      api: _unref(host).api,
      "plugin-id": _unref(host).pluginId,
      "source-plugin-id": props.sourcePluginId,
      "native-subscribe": _unref(host).nativeSubscribe,
      onOpenSettings: openSettings
    }, null, 8, ["host-sdk", "api", "plugin-id", "source-plugin-id", "native-subscribe"])),
    _createVNode(_component_VDialog, {
      modelValue: settingsDialog.value,
      "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((settingsDialog).value = $event)),
      "max-width": configDialogMaxWidth.value,
      persistent: savingSettings.value || loadingSettings.value
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, {
          class: "dc-settings-dialog-card",
          rounded: "lg"
        }, {
          default: _withCtx(() => [
            _createElementVNode("div", _hoisted_2, [
              (loadingSettings.value)
                ? (_openBlock(), _createBlock(_component_VProgressLinear, {
                    key: 0,
                    indeterminate: "",
                    color: "primary",
                    height: "2"
                  }))
                : _createCommentVNode("", true)
            ]),
            (!loadingSettings.value)
              ? (_openBlock(), _createBlock(Config, {
                  key: 0,
                  "host-sdk": _unref(host).sdk,
                  api: _unref(host).api,
                  "plugin-id": _unref(host).pluginId,
                  "source-plugin-id": props.sourcePluginId,
                  "initial-config": settingsConfig.value,
                  show_switch: false,
                  onLayout: onConfigLayout,
                  onSave: saveSettings,
                  onClose: _cache[0] || (_cache[0] = $event => (settingsDialog.value = false))
                }, null, 8, ["host-sdk", "api", "plugin-id", "source-plugin-id", "initial-config"]))
              : _createCommentVNode("", true)
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue", "max-width", "persistent"]),
    _createVNode(_component_VSnackbar, {
      modelValue: snackbar.value.show,
      "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((snackbar.value.show) = $event)),
      color: snackbar.value.color,
      timeout: "5000"
    }, {
      default: _withCtx(() => [
        _createTextVNode(_toDisplayString(snackbar.value.message), 1)
      ]),
      _: 1
    }, 8, ["modelValue", "color"])
  ]))
}
}

};
const AppPage = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-9e8b6c9b"]]);

export { AppPage as default };
