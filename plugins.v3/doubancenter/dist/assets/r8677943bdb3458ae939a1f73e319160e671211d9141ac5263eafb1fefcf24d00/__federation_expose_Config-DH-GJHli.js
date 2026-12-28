import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { u as useRequestScope, b as getPluginConfig, i as isApiRequestCancellation, g as getPluginApi, _ as _export_sfc, a as usePluginHost } from './host-D0BJb-ZJ.js';

const {computed,nextTick,onBeforeUnmount,onMounted: onMounted$1,reactive,ref,watch} = await importShared('vue');

const defaults = {
  enabled: false,
  cron: '0 8 * * *',
  notify: false,
  notification_type: 'Plugin',
  proxy: false,
  onlyonce: false,
  rsshub_domain: 'https://rsshub.ddsrem.com',
  rank_configs: {
    coming: { enabled: false, count: 1, wish_count: '', air_days: '', vote: '', year: '', regions: [] },
    tv_real_time: { enabled: false, count: 1, wish_count: '', air_days: '', vote: '', year: '', regions: [] },
    tv_chinese: { enabled: false, count: 1, wish_count: '', air_days: '', vote: '', year: '', regions: [] },
    tv_global: { enabled: false, count: 1, wish_count: '', air_days: '', vote: '', year: '', regions: [] },
    movie_weekly: { enabled: false, count: 1, wish_count: '', air_days: '', vote: '', year: '', regions: [] },
    bangumi: { enabled: false, count: 1, wish_count: '', air_days: '', vote: '', year: '', regions: [] },
  },
  region_filters: [],
  genre_filters: [],
  resolution_filters: [],
  custom_rss_addrs: '',
  custom_ranks: [],
  folio_enabled: true,
  folio_private: true,
  folio_first: true,
  folio_notify: false,
  folio_exclude_live_tv: true,
  folio_user: '',
  folio_exclude: '',
  folio_cookie: '',
  wish_enabled: false,
  wish_cron: '*/30 * * * *',
  wish_user: '',
  wish_notify: false,
  wish_onlyonce: false,
  wish_max_pages: 1,
  wish_days: 7,
  dashboard_rank_keys: [],
  discovery_page_enabled: false,
  blacklist_keywords: '',
  observe_days: 0,
  observe_rank_keys: ['coming', 'tv_real_time'],
};

const dateModeOptions = [
  { title: '提前订阅', value: 'future' },
  { title: '近期上映', value: 'recent' },
];

const builtinRankDefs = [
  { key: 'coming', name: '即将上映', route: '/douban/tv/coming', date_mode: 'future', filters: ['vote', 'wish_count', 'air_days'] },
  { key: 'tv_real_time', name: '实时热门', route: '/douban/list/tv_real_time_hotest', date_mode: 'recent', filters: ['vote', 'year', 'air_days'] },
  { key: 'tv_chinese', name: '华语口碑', route: '/douban/list/tv_chinese_best_weekly', date_mode: 'recent', filters: ['vote', 'year', 'air_days'] },
  { key: 'tv_global', name: '全球口碑', route: '/douban/list/tv_global_best_weekly', date_mode: 'recent', filters: ['vote', 'year', 'air_days'] },
  { key: 'movie_weekly', name: '电影口碑', route: '/douban/list/movie_weekly_best', date_mode: 'recent', filters: ['vote', 'year', 'air_days'] },
  { key: 'bangumi', name: 'BangumiTV', route: '/bangumi.tv/anime/followrank', date_mode: 'recent', filters: ['vote', 'year', 'air_days'] },
];

const mainTabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline', desc: '运行链路、模块状态和待关注事项。' },
  { key: 'rank', title: '榜单订阅', icon: 'mdi-trophy-outline', desc: '内置与自定义榜单统一订阅到豆瓣中心。' },
  { key: 'folio', title: '豆瓣时间', icon: 'mdi-book-clock-outline', desc: '追剧观影自动同步进度到豆瓣时间线。' },
  { key: 'dashboard', title: '仪表显示', icon: 'mdi-view-dashboard-outline', desc: '时间线 + 榜单排行双面板。' },
];

const subTabs = {
  overview: [{ key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' }],
  rank: [
    { key: 'basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'list', title: '榜单列表', icon: 'mdi-format-list-bulleted' },
    { key: 'filter', title: '订阅待定', icon: 'mdi-shield-search' },
  ],
  folio: [
    { key: 'wish', title: '同步想看', icon: 'mdi-heart-plus-outline' },
    { key: 'sync', title: '同步观影', icon: 'mdi-sync' },
  ],
  dashboard: [{ key: 'view', title: '仪表盘选择', icon: 'mdi-view-dashboard-outline' }],
};

function cloneConfig(value) {
  return JSON.parse(JSON.stringify(value ?? {}))
}

function isPlainObject(value) {
  return value && typeof value === 'object' && !Array.isArray(value)
}

function customRankKey() {
  return `custom_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
}

function normalizeDateMode(value) {
  return value === 'future' ? 'future' : 'recent'
}

function normalizeRankCount(value) {
  const count = Number(value);
  return Number.isSafeInteger(count) && count > 0 ? count : 0
}

function validCustomRoute(route) {
  const value = String(route || '').trim();
  if (!value.startsWith('/') || value.startsWith('//') || value.includes('#')) return false
  try {
    return new URL(value, 'https://rsshub.local').origin === 'https://rsshub.local'
  } catch {
    return false
  }
}

function useConfigForm({ api, pluginId, initialConfig, emit, hostSdk = () => null }) {
  let configEpoch = 0;
  let baseline = {};
  let overviewEpoch = 0;
  let notificationOptionsEpoch = 0;
  const form = reactive({});
  const activeMain = ref('overview');
  const activeSub = ref('overview');
  const overview = ref(null);
  const loadingOverview = ref(false);
  const loadingConfig = ref(false);
  const configError = ref('');
  const notificationTypeOptions = ref([{ title: '插件', value: 'Plugin' }]);
  const customRankError = ref('');
  const expandedRankKeys = ref(new Set());
  const deleteTarget = ref(null);
  const deleteDialog = ref(false);
  const nameInputRefs = new Map();

  const rankDefs = computed(() => [
    ...builtinRankDefs,
    ...(Array.isArray(form.custom_ranks) ? form.custom_ranks : []).map(rank => ({
      ...rank,
      model: rank,
      custom: true,
      filters: ['vote', 'year', 'air_days'],
    })),
  ]);
  const currentMain = computed(() => mainTabs.find(item => item.key === activeMain.value) || mainTabs[0]);
  const currentSubs = computed(() => subTabs[activeMain.value] || []);
  const enabledRankCount = computed(() => rankDefs.value.filter(rank => form.rank_configs?.[rank.key]?.enabled).length);
  const customRankCount = computed(() => rankDefs.value.filter(rank => rank.custom).length);
  const overviewCards = computed(() => {
    const cards = overview.value?.cards || {};
    return [
      {
        title: '榜单订阅',
        main: 'rank', sub: 'list',
        icon: 'mdi-rss',
        color: cards.rss?.enabled ? 'success' : 'warning',
        value: `${cards.rss?.enabled || 0}/${cards.rss?.total || rankDefs.value.length}`,
        desc: cards.rss?.last_refresh ? `最近刷新 ${cards.rss.last_refresh}` : '等待 RSS 刷新',
      },
      {
        title: '订阅记录',
        main: 'rank', sub: 'basic',
        icon: 'mdi-playlist-check',
        color: cards.subscribe?.enabled ? 'primary' : 'default',
        value: `${cards.subscribe?.total || 0} 条`,
        desc: `本月新增 ${cards.subscribe?.month_new || 0} 条`,
      },
      {
        title: '订阅待定',
        main: 'rank', sub: 'filter',
        icon: 'mdi-shield-check-outline',
        color: cards.observe?.pending ? 'warning' : 'success',
        value: `${cards.observe?.pending || 0} 条待定`,
        desc: `待定期 ${cards.observe?.days || 0} 天，已忽略 ${cards.observe?.ignored || 0}`,
      },
      {
        title: '豆瓣时间',
        main: 'folio', sub: 'sync',
        icon: 'mdi-book-clock-outline',
        color: cards.folio?.enabled ? 'success' : 'default',
        value: `${cards.folio?.items || 0} 条`,
        desc: cards.folio?.user ? `用户 ${cards.folio.user}` : '未配置用户',
      },
    ]
  });

  function rankDateLabel(rank) {
    return normalizeDateMode(rank?.date_mode) === 'future' ? '提前天数' : '最近天数'
  }

  function rankDateSummary(rank) {
    const days = form.rank_configs?.[rank.key]?.air_days;
    const prefix = normalizeDateMode(rank?.date_mode) === 'future' ? '提前' : '最近';
    return `${prefix} ${Number(days) > 0 ? `${days} 天` : '不限'}`
  }

  function addCustomRank() {
    customRankError.value = '';
    const key = customRankKey();
    form.custom_ranks.push({ key, name: '', route: '', date_mode: 'recent' });
    form.rank_configs[key] = { enabled: false, count: 1, vote: '', year: '', air_days: '', regions: [] };
    expandedRankKeys.value = new Set([...expandedRankKeys.value, key]);
    activeMain.value = 'rank';
    activeSub.value = 'list';
    nextTick(() => nameInputRefs.get(key)?.focus?.());
  }

  function setNameInputRef(key, value) {
    if (value) nameInputRefs.set(key, value);
    else nameInputRefs.delete(key);
  }

  function toggleRank(key) {
    const next = new Set(expandedRankKeys.value);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    expandedRankKeys.value = next;
  }

  function isExpanded(key) {
    return expandedRankKeys.value.has(key)
  }

  function requestRemoveCustomRank(rank) {
    deleteTarget.value = rank;
    deleteDialog.value = true;
  }

  function removeCustomRank(key) {
    customRankError.value = '';
    form.custom_ranks = form.custom_ranks.filter(rank => rank.key !== key);
    delete form.rank_configs[key];
    form.dashboard_rank_keys = (form.dashboard_rank_keys || []).filter(value => value !== key);
    form.observe_rank_keys = (form.observe_rank_keys || []).filter(value => value !== key);
    expandedRankKeys.value = new Set([...expandedRankKeys.value].filter(value => value !== key));
    deleteTarget.value = null;
    deleteDialog.value = false;
  }

  function validateCustomRanks() {
    const seen = new Set(builtinRankDefs.map(rank => rank.key));
    for (const rank of form.custom_ranks || []) {
      const key = String(rank?.key || '').trim();
      if (!key || seen.has(key)) return '自定义榜单标识重复或无效'
      if (!String(rank?.name || '').trim()) return '请填写自定义榜单名称'
      if (!validCustomRoute(rank?.route)) return 'RSSHub 路由必须是以 / 开头的相对路径'
      if (!dateModeOptions.some(item => item.value === rank?.date_mode)) return '请选择自定义榜单的日期方向'
      seen.add(key);
    }
    return ''
  }

  function normalizeInitialConfig(value) {
    const normalized = Object.assign({}, cloneConfig(defaults), cloneConfig(value));
    normalized.custom_ranks = Array.isArray(normalized.custom_ranks)
      ? normalized.custom_ranks.filter(rank => isPlainObject(rank)).map(rank => ({
        key: String(rank.key || ''),
        name: String(rank.name || ''),
        route: String(rank.route || ''),
        date_mode: normalizeDateMode(rank.date_mode),
      }))
      : [];
    if (!isPlainObject(normalized.rank_configs)) normalized.rank_configs = {};
    const allRanks = [...builtinRankDefs, ...normalized.custom_ranks.map(rank => ({ ...rank, filters: ['vote', 'year', 'air_days'] }))];
    for (const rank of allRanks) {
      normalized.rank_configs[rank.key] = {
        ...(defaults.rank_configs[rank.key] || { enabled: false, count: 1, vote: '', year: '' }),
        ...(isPlainObject(normalized.rank_configs[rank.key]) ? normalized.rank_configs[rank.key] : {}),
      };
      const rankConfig = normalized.rank_configs[rank.key];
      rankConfig.regions = Array.isArray(rankConfig.regions)
        ? [...new Set(rankConfig.regions.map(item => String(item || '').trim()).filter(Boolean))]
        : [];
      rankConfig.count = normalizeRankCount(rankConfig.count);
      for (const field of ['vote', 'year', 'wish_count', 'air_days']) {
        if (rankConfig[field] === undefined || rankConfig[field] === null || Number(rankConfig[field]) === 0) rankConfig[field] = '';
      }
      delete rankConfig.media_type;
    }
    if (!Array.isArray(normalized.dashboard_rank_keys)) normalized.dashboard_rank_keys = [];
    normalized.dashboard_rank_keys = [...new Set(normalized.dashboard_rank_keys.map(item => String(item || '').trim()).filter(Boolean))].slice(0, 6);
    if (!Array.isArray(normalized.observe_rank_keys)) normalized.observe_rank_keys = [...defaults.observe_rank_keys];
    return normalized
  }

  function saveConfig() {
    customRankError.value = validateCustomRanks();
    if (customRankError.value) {
      activeMain.value = 'rank';
      activeSub.value = 'list';
      return
    }
    // A submitted draft supersedes every earlier read, even before host readback.
    configEpoch += 1;
    loadingConfig.value = false;
    baseline = cloneConfig(form);
    emit('save', {
      ...cloneConfig(form),
      custom_ranks: (form.custom_ranks || []).map(rank => ({
        key: String(rank.key || '').trim(),
        name: String(rank.name || '').trim(),
        route: String(rank.route || '').trim(),
        date_mode: normalizeDateMode(rank.date_mode),
      })),
      rank_configs: Object.fromEntries(Object.entries(form.rank_configs || {}).map(([key, config]) => [key, {
        ...cloneConfig(config),
        count: normalizeRankCount(config.count),
        regions: Array.isArray(config?.regions) ? [...new Set(config.regions.map(value => String(value || '').trim()).filter(Boolean))] : [],
      }])),
      region_filters: [],
      genre_filters: [],
      resolution_filters: [],
      custom_rss_addrs: '',
    });
  }

  function limitDashboardRanks() {
    form.dashboard_rank_keys = [...new Set((form.dashboard_rank_keys || []).map(value => String(value || '').trim()).filter(Boolean))].slice(0, 6);
  }

  function selectMain(key) {
    if (activeMain.value === key) return
    activeMain.value = key;
    activeSub.value = subTabs[key]?.[0]?.key || '';
    if (key === 'rank') loadNotificationOptions();
  }

  function navigateTo(main, sub) {
    if (!mainTabs.some(item => item.key === main)) return
    selectMain(main);
    if (subTabs[main]?.some(item => item.key === sub)) activeSub.value = sub;
  }

  // Three-way merge protects edited leaves (including nested rank fields); arrays
  // remain atomic so a remote read cannot undo a selection or a custom-rank edit.
  function mergeDraft(current, previous, incoming) {
    if (isPlainObject(current) && isPlainObject(previous) && isPlainObject(incoming)) {
      return Object.fromEntries([...new Set([...Object.keys(current), ...Object.keys(incoming)])]
        .map(key => [key, mergeDraft(current[key], previous[key], incoming[key])])
        .filter(([, value]) => value !== undefined))
    }
    return JSON.stringify(current) !== JSON.stringify(previous) ? current : incoming
  }

  function applyConfig(value, reset = false) {
    const incoming = normalizeInitialConfig(value);
    const next = reset ? incoming : mergeDraft(cloneConfig(form), baseline, incoming);
    Object.keys(form).forEach(key => delete form[key]);
    Object.assign(form, next);
    baseline = cloneConfig(incoming);
  }

  async function loadSavedConfig() {
    if (!requestScope.isActive() || (!hostSdk() && typeof initialConfig()?.enabled === 'boolean')) return
    const owner = requestScope.capture();
    const epoch = ++configEpoch;
    const current = () => owner() && epoch === configEpoch;
    loadingConfig.value = true;
    configError.value = '';
    try {
      const value = await getPluginConfig(api(), pluginId());
      if (current()) applyConfig(value);
    } catch (error) {
      if (current() && !isApiRequestCancellation(error)) configError.value = error?.message || '配置读取失败';
    } finally {
      if (current()) loadingConfig.value = false;
    }
  }

  async function loadNotificationOptions() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture();
    const epoch = ++notificationOptionsEpoch;
    try {
      const response = await getPluginApi(api(), pluginId(), 'config');
      if (!owner() || epoch !== notificationOptionsEpoch) return
      if (response?.success === false) return
      const options = (response?.data ?? response)?.notification_type_options;
      if (Array.isArray(options) && options.length) {
        notificationTypeOptions.value = options.filter(item => typeof item?.title === 'string' && typeof item?.value === 'string');
      }
    } catch (error) {
      if (owner() && epoch === notificationOptionsEpoch) console.error('加载通知分类失败:', error);
    }
  }

  async function loadOverview() {
    if (!requestScope.isActive()) return
    const owner = requestScope.capture();
    const epoch = ++overviewEpoch;
    const current = () => owner() && epoch === overviewEpoch;
    loadingOverview.value = true;
    try {
      const response = await getPluginApi(api(), pluginId(), 'overview');
      if (!current()) return
      if (response?.success === false) throw new Error(response.message || '总览加载失败')
      const data = response?.data ?? response;
      if (data?.code === 0 || data?.cards) overview.value = data;
    } catch (error) {
      if (!current()) return
      console.error('加载豆瓣中心总览失败:', error);
    } finally {
      if (current()) loadingOverview.value = false;
    }
  }

  const requestScope = useRequestScope(() => [pluginId(), api(), hostSdk()], () => {
    configEpoch += 1;
    loadingConfig.value = false;
    overviewEpoch += 1;
    notificationOptionsEpoch += 1;
    notificationTypeOptions.value = [{ title: '插件', value: 'Plugin' }];
    loadingOverview.value = false;
    deleteDialog.value = false;
    overview.value = {};
  }, () => { loadSavedConfig(); loadOverview(); });

  let identity;
  let initialValue;
  watch(() => [pluginId(), api(), hostSdk(), initialConfig()], ([id, client, sdk, value]) => {
    const changed = !identity || identity.some((part, index) => part !== [id, client, sdk][index]);
    applyConfig(changed && identity && value === initialValue ? {} : value, changed);
    if (changed) { expandedRankKeys.value = new Set(); customRankError.value = ''; configError.value = ''; }
    identity = [id, client, sdk];
    initialValue = value;
  }, { immediate: true, deep: true, flush: 'sync' });

  return reactive({
    form,
    activeMain,
    activeSub,
    overview,
    loadingOverview,
    loadingConfig,
    configError,
    loadSavedConfig,
    notificationTypeOptions,
    customRankError,
    deleteTarget,
    deleteDialog,
    rankDefs,
    mainTabs,
    currentMain,
    currentSubs,
    enabledRankCount,
    customRankCount,
    overviewCards,
    dateModeOptions,
    rankDateLabel,
    rankDateSummary,
    addCustomRank,
    setNameInputRef,
    toggleRank,
    isExpanded,
    requestRemoveCustomRank,
    removeCustomRank,
    saveConfig,
    limitDashboardRanks,
    selectMain,
    navigateTo,
    loadOverview,
    loadNotificationOptions,
  })
}

// Shared by the two existing panels; measure the actual field, not the App form row.
function useSingleLineSelection(selected) {
  const select = ref(null);
  const fieldWidth = ref(Infinity);
  const containerWidth = ref(Infinity);
  const viewportWidth = ref(Infinity);
  const selectionLimit = computed(() => fieldWidth.value <= 320 || containerWidth.value <= 760 || viewportWidth.value <= 760 ? 1 : 3);
  const hiddenCount = computed(() => Math.max(0, (selected() || []).length - selectionLimit.value));
  let observer;
  let field;
  let container;
  function measure() {
    viewportWidth.value = window.innerWidth;
    const width = field?.getBoundingClientRect().width;
    const outer = container?.getBoundingClientRect().width;
    if (width > 0) fieldWidth.value = width;
    if (outer > 0) containerWidth.value = outer;
  }
  onMounted$1(() => {
    if (typeof window === 'undefined') return
    field = select.value?.$el?.querySelector?.('.v-field');
    container = select.value?.$el?.closest?.('.dc-ui');
    measure();
    window.addEventListener('resize', measure);
    if (typeof ResizeObserver === 'undefined') return
    observer = new ResizeObserver(measure);
    if (field) observer.observe(field);
    if (container) observer.observe(container);
  });
  onBeforeUnmount(() => { observer?.disconnect(); if (typeof window !== 'undefined') window.removeEventListener('resize', measure); });
  return reactive({ select, selectionLimit, hiddenCount })
}

const {createElementVNode:_createElementVNode$4,createTextVNode:_createTextVNode$4,resolveComponent:_resolveComponent$4,mergeProps:_mergeProps$2,withCtx:_withCtx$3,createVNode:_createVNode$4,unref:_unref$3,renderList:_renderList$4,Fragment:_Fragment$4,openBlock:_openBlock$4,createElementBlock:_createElementBlock$4,toDisplayString:_toDisplayString$4,createCommentVNode:_createCommentVNode$4,vShow:_vShow$3,withDirectives:_withDirectives$3} = await importShared('vue');


const _hoisted_1$4 = { class: "dc-pane" };
const _hoisted_2$4 = { class: "dc-section-heading" };
const _hoisted_3$4 = { class: "dc-switch-group" };
const _hoisted_4$4 = { class: "dc-switch-row" };
const _hoisted_5$4 = ["id"];
const _hoisted_6$4 = {
  key: 0,
  class: "dc-selection"
};
const _hoisted_7$4 = ["title"];
const _hoisted_8$4 = {
  key: 0,
  class: "dc-selection-count"
};

const {useId: useId$3} = await importShared('vue');

const _sfc_main$4 = {
  __name: 'ConfigDashboardPane',
  props: { config: { type: Object, required: true } },
  setup(__props) {

const props = __props;
const controlId = useId$3();
const selection = useSingleLineSelection(() => props.config.form.dashboard_rank_keys);

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent$4("VBtn");
  const _component_VCard = _resolveComponent$4("VCard");
  const _component_VMenu = _resolveComponent$4("VMenu");
  const _component_VSwitch = _resolveComponent$4("VSwitch");
  const _component_VSelect = _resolveComponent$4("VSelect");
  const _component_VCol = _resolveComponent$4("VCol");
  const _component_VRow = _resolveComponent$4("VRow");

  return _withDirectives$3((_openBlock$4(), _createElementBlock$4("div", _hoisted_1$4, [
    _createElementVNode$4("div", _hoisted_2$4, [
      _cache[4] || (_cache[4] = _createElementVNode$4("div", { class: "dc-section-title" }, "仪表盘选择", -1)),
      _createVNode$4(_component_VMenu, { "close-on-content-click": false }, {
        activator: _withCtx$3(({ props: helpProps }) => [
          _createVNode$4(_component_VBtn, _mergeProps$2(helpProps, {
            variant: "text",
            size: "small",
            title: "仪表显示说明",
            "aria-label": "仪表显示说明"
          }), {
            default: _withCtx$3(() => [...(_cache[2] || (_cache[2] = [
              _createTextVNode$4("?", -1)
            ]))]),
            _: 1
          }, 16)
        ]),
        default: _withCtx$3(() => [
          _createVNode$4(_component_VCard, {
            class: "pa-3",
            "max-width": "320"
          }, {
            default: _withCtx$3(() => [...(_cache[3] || (_cache[3] = [
              _createTextVNode$4("仪表盘最多显示 6 个已启用榜单；未启用的已选榜单保留选择。发现页入口在保存配置并刷新 MoviePilot 后生效。", -1)
            ]))]),
            _: 1
          })
        ]),
        _: 1
      })
    ]),
    _createElementVNode$4("div", _hoisted_3$4, [
      _createElementVNode$4("div", _hoisted_4$4, [
        _createElementVNode$4("span", {
          id: _unref$3(controlId) + '-discovery'
        }, "启用发现页面", 8, _hoisted_5$4),
        _createVNode$4(_component_VSwitch, {
          modelValue: __props.config.form.discovery_page_enabled,
          "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((__props.config.form.discovery_page_enabled) = $event)),
          "aria-labelledby": _unref$3(controlId) + '-discovery',
          color: "success",
          density: "compact",
          inset: "",
          "hide-details": "",
          class: "dc-switch-control"
        }, null, 8, ["modelValue", "aria-labelledby"])
      ])
    ]),
    _createVNode$4(_component_VRow, { class: "dc-form-grid" }, {
      default: _withCtx$3(() => [
        _createVNode$4(_component_VCol, {
          cols: "12",
          class: "dc-form-col dc-form-col--full"
        }, {
          default: _withCtx$3(() => [
            _createVNode$4(_component_VSelect, {
              ref: element => _unref$3(selection).select = element,
              modelValue: __props.config.form.dashboard_rank_keys,
              "onUpdate:modelValue": [
                _cache[1] || (_cache[1] = $event => ((__props.config.form.dashboard_rank_keys) = $event)),
                __props.config.limitDashboardRanks
              ],
              label: "仪表盘榜单",
              items: __props.config.rankDefs.filter(rank => __props.config.form.rank_configs?.[rank.key]?.enabled || __props.config.form.dashboard_rank_keys.includes(rank.key)).map(rank => ({ title: rank.name, value: rank.key })),
              multiple: "",
              clearable: "",
              density: "compact",
              variant: "outlined",
              "hide-details": "",
              class: "dc-multi-select"
            }, {
              selection: _withCtx$3(({ index }) => [
                (index === 0)
                  ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_6$4, [
                      (_openBlock$4(true), _createElementBlock$4(_Fragment$4, null, _renderList$4(__props.config.form.dashboard_rank_keys.slice(0, _unref$3(selection).selectionLimit), (key) => {
                        return (_openBlock$4(), _createElementBlock$4("span", {
                          key: key,
                          class: "dc-selection-name",
                          title: __props.config.rankDefs.find(rank => rank.key === key)?.name || key
                        }, _toDisplayString$4(__props.config.rankDefs.find(rank => rank.key === key)?.name || key), 9, _hoisted_7$4))
                      }), 128)),
                      (_unref$3(selection).hiddenCount)
                        ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_8$4, "+" + _toDisplayString$4(_unref$3(selection).hiddenCount), 1))
                        : _createCommentVNode$4("", true)
                    ]))
                  : _createCommentVNode$4("", true)
              ]),
              _: 1
            }, 8, ["modelValue", "items", "onUpdate:modelValue"])
          ]),
          _: 1
        })
      ]),
      _: 1
    })
  ], 512)), [
    [_vShow$3, __props.config.activeSub === 'view']
  ])
}
}

};

const {createElementVNode:_createElementVNode$3,createTextVNode:_createTextVNode$3,resolveComponent:_resolveComponent$3,mergeProps:_mergeProps$1,withCtx:_withCtx$2,createVNode:_createVNode$3,renderList:_renderList$3,Fragment:_Fragment$3,openBlock:_openBlock$3,createElementBlock:_createElementBlock$3,unref:_unref$2,toDisplayString:_toDisplayString$3,createCommentVNode:_createCommentVNode$3,vShow:_vShow$2,withDirectives:_withDirectives$2} = await importShared('vue');


const _hoisted_1$3 = { class: "dc-pane" };
const _hoisted_2$3 = { class: "dc-section-heading" };
const _hoisted_3$3 = { class: "dc-switch-group" };
const _hoisted_4$3 = ["id"];
const _hoisted_5$3 = { class: "dc-wish-status" };
const _hoisted_6$3 = { class: "dc-kv" };
const _hoisted_7$3 = { class: "dc-kv" };
const _hoisted_8$3 = { class: "dc-kv" };
const _hoisted_9$3 = {
  key: 0,
  class: "dc-kv"
};
const _hoisted_10$3 = { class: "dc-wish-error" };
const _hoisted_11$3 = { class: "dc-pane" };
const _hoisted_12$2 = { class: "dc-section-heading" };
const _hoisted_13$2 = { class: "dc-switch-group" };
const _hoisted_14$2 = ["id"];

const {useId: useId$2} = await importShared('vue');


const _sfc_main$3 = {
  __name: 'ConfigFolioPane',
  props: { config: { type: Object, required: true } },
  setup(__props) {


const controlId = useId$2();
const wishSwitches = [ ['wish_enabled', '启用想看同步'], ['wish_notify', '发送结果通知'], ['wish_onlyonce', '保存后运行一次'] ];
const folioSwitches = [ ['folio_enabled', '启用豆瓣时间'], ['folio_notify', '发送结果通知'], ['folio_private', '仅自己可见'], ['folio_first', '跳过首集标记'], ['folio_exclude_live_tv', '排除直播来源'] ];

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent$3("VBtn");
  const _component_VCard = _resolveComponent$3("VCard");
  const _component_VMenu = _resolveComponent$3("VMenu");
  const _component_VSwitch = _resolveComponent$3("VSwitch");
  const _component_VCronField = _resolveComponent$3("VCronField");
  const _component_VCol = _resolveComponent$3("VCol");
  const _component_VTextField = _resolveComponent$3("VTextField");
  const _component_VRow = _resolveComponent$3("VRow");
  const _component_VTextarea = _resolveComponent$3("VTextarea");

  return (_openBlock$3(), _createElementBlock$3(_Fragment$3, null, [
    _withDirectives$2(_createElementVNode$3("div", _hoisted_1$3, [
      _createElementVNode$3("div", _hoisted_2$3, [
        _cache[8] || (_cache[8] = _createElementVNode$3("div", { class: "dc-section-title" }, "同步想看", -1)),
        _createVNode$3(_component_VMenu, { "close-on-content-click": false }, {
          activator: _withCtx$2(({ props: helpProps }) => [
            _createVNode$3(_component_VBtn, _mergeProps$1(helpProps, {
              variant: "text",
              size: "small",
              title: "想看同步说明",
              "aria-label": "想看同步说明"
            }), {
              default: _withCtx$2(() => [...(_cache[6] || (_cache[6] = [
                _createTextVNode$3("?", -1)
              ]))]),
              _: 1
            }, 16)
          ]),
          default: _withCtx$2(() => [
            _createVNode$3(_component_VCard, {
              class: "pa-3",
              "max-width": "360"
            }, {
              default: _withCtx$2(() => [...(_cache[7] || (_cache[7] = [
                _createTextVNode$3("周期使用五段 Cron。用户 ID 支持逗号或换行分隔，留空读取 Cookie 所属账号。登录账号读取想看页，其他账号读取动态 feed。首次成功只建立最近天数内的基线，后续同步新增条目；部分账号失败不影响其他账号。一次性任务在保存配置后按现有调度执行。", -1)
              ]))]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _createElementVNode$3("div", _hoisted_3$3, [
        (_openBlock$3(), _createElementBlock$3(_Fragment$3, null, _renderList$3(wishSwitches, ([key, label]) => {
          return _createElementVNode$3("div", {
            key: key,
            class: "dc-switch-row"
          }, [
            _createElementVNode$3("span", {
              id: _unref$2(controlId) + '-' + key
            }, _toDisplayString$3(label), 9, _hoisted_4$3),
            _createVNode$3(_component_VSwitch, {
              modelValue: __props.config.form[key],
              "onUpdate:modelValue": $event => ((__props.config.form[key]) = $event),
              "aria-labelledby": _unref$2(controlId) + '-' + key,
              color: "success",
              density: "compact",
              inset: "",
              "hide-details": "",
              class: "dc-switch-control"
            }, null, 8, ["modelValue", "onUpdate:modelValue", "aria-labelledby"])
          ])
        }), 64))
      ]),
      _createVNode$3(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$2(() => [
          _createVNode$3(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$2(() => [
              _createVNode$3(_component_VCronField, {
                modelValue: __props.config.form.wish_cron,
                "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((__props.config.form.wish_cron) = $event)),
                label: "同步周期",
                placeholder: "*/30 * * * *",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          }),
          _createVNode$3(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$2(() => [
              _createVNode$3(_component_VTextField, {
                modelValue: __props.config.form.wish_days,
                "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((__props.config.form.wish_days) = $event)),
                modelModifiers: { number: true },
                label: "最近天数",
                suffix: "天",
                type: "number",
                min: "0",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          })
        ]),
        _: 1
      }),
      _createVNode$3(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$2(() => [
          _createVNode$3(_component_VCol, {
            cols: "12",
            class: "dc-form-col dc-form-col--full"
          }, {
            default: _withCtx$2(() => [
              _createVNode$3(_component_VTextarea, {
                modelValue: __props.config.form.wish_user,
                "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((__props.config.form.wish_user) = $event)),
                label: "豆瓣用户",
                placeholder: "用户 ID，以逗号或换行分隔",
                rows: "2",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          })
        ]),
        _: 1
      }),
      _createElementVNode$3("div", _hoisted_5$3, [
        _createElementVNode$3("div", _hoisted_6$3, [
          _cache[9] || (_cache[9] = _createElementVNode$3("span", null, "队列待处理", -1)),
          _createElementVNode$3("strong", null, _toDisplayString$3(__props.config.overview?.cards?.folio?.wish?.queue || 0), 1)
        ]),
        _createElementVNode$3("div", _hoisted_7$3, [
          _cache[10] || (_cache[10] = _createElementVNode$3("span", null, "失败记录", -1)),
          _createElementVNode$3("strong", null, _toDisplayString$3(__props.config.overview?.cards?.folio?.wish?.failed || 0), 1)
        ]),
        _createElementVNode$3("div", _hoisted_8$3, [
          _cache[11] || (_cache[11] = _createElementVNode$3("span", null, "最近运行", -1)),
          _createElementVNode$3("strong", null, _toDisplayString$3(__props.config.overview?.cards?.folio?.wish?.last_run || '尚未运行'), 1)
        ]),
        (__props.config.overview?.cards?.folio?.wish?.last_error)
          ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_9$3, [
              _cache[12] || (_cache[12] = _createElementVNode$3("span", null, "状态错误", -1)),
              _createElementVNode$3("strong", _hoisted_10$3, _toDisplayString$3(__props.config.overview.cards.folio.wish.last_error), 1)
            ]))
          : _createCommentVNode$3("", true)
      ])
    ], 512), [
      [_vShow$2, __props.config.activeSub === 'wish']
    ]),
    _withDirectives$2(_createElementVNode$3("div", _hoisted_11$3, [
      _createElementVNode$3("div", _hoisted_12$2, [
        _cache[15] || (_cache[15] = _createElementVNode$3("div", { class: "dc-section-title" }, "同步观影", -1)),
        _createVNode$3(_component_VMenu, { "close-on-content-click": false }, {
          activator: _withCtx$2(({ props: helpProps }) => [
            _createVNode$3(_component_VBtn, _mergeProps$1(helpProps, {
              variant: "text",
              size: "small",
              title: "观影同步说明",
              "aria-label": "观影同步说明"
            }), {
              default: _withCtx$2(() => [...(_cache[13] || (_cache[13] = [
                _createTextVNode$3("?", -1)
              ]))]),
              _: 1
            }, 16)
          ]),
          default: _withCtx$2(() => [
            _createVNode$3(_component_VCard, {
              class: "pa-3",
              "max-width": "360"
            }, {
              default: _withCtx$2(() => [...(_cache[14] || (_cache[14] = [
                _createTextVNode$3("媒体库用户和路径关键词支持逗号分隔。Cookie 留空从 CookieCloud 获取；首集跳过仅影响豆瓣标记，播放记录仍会保留。", -1)
              ]))]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _createElementVNode$3("div", _hoisted_13$2, [
        (_openBlock$3(), _createElementBlock$3(_Fragment$3, null, _renderList$3(folioSwitches, ([key, label]) => {
          return _createElementVNode$3("div", {
            key: key,
            class: "dc-switch-row"
          }, [
            _createElementVNode$3("span", {
              id: _unref$2(controlId) + '-' + key
            }, _toDisplayString$3(label), 9, _hoisted_14$2),
            _createVNode$3(_component_VSwitch, {
              modelValue: __props.config.form[key],
              "onUpdate:modelValue": $event => ((__props.config.form[key]) = $event),
              "aria-labelledby": _unref$2(controlId) + '-' + key,
              color: "success",
              density: "compact",
              inset: "",
              "hide-details": "",
              class: "dc-switch-control"
            }, null, 8, ["modelValue", "onUpdate:modelValue", "aria-labelledby"])
          ])
        }), 64))
      ]),
      _createVNode$3(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$2(() => [
          _createVNode$3(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$2(() => [
              _createVNode$3(_component_VTextField, {
                modelValue: __props.config.form.folio_user,
                "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((__props.config.form.folio_user) = $event)),
                label: "媒体库用户",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          }),
          _createVNode$3(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$2(() => [
              _createVNode$3(_component_VTextField, {
                modelValue: __props.config.form.folio_exclude,
                "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((__props.config.form.folio_exclude) = $event)),
                label: "路径排除",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          })
        ]),
        _: 1
      }),
      _createVNode$3(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$2(() => [
          _createVNode$3(_component_VCol, {
            cols: "12",
            class: "dc-form-col dc-form-col--full"
          }, {
            default: _withCtx$2(() => [
              _createVNode$3(_component_VTextField, {
                modelValue: __props.config.form.folio_cookie,
                "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((__props.config.form.folio_cookie) = $event)),
                label: "豆瓣 Cookie",
                autocomplete: "off",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          })
        ]),
        _: 1
      })
    ], 512), [
      [_vShow$2, __props.config.activeSub === 'sync']
    ])
  ], 64))
}
}

};
const ConfigFolioPane = /*#__PURE__*/_export_sfc(_sfc_main$3, [['__scopeId',"data-v-b9c6a1b5"]]);

const {createElementVNode:_createElementVNode$2,renderList:_renderList$2,Fragment:_Fragment$2,openBlock:_openBlock$2,createElementBlock:_createElementBlock$2,toDisplayString:_toDisplayString$2,createTextVNode:_createTextVNode$2,resolveComponent:_resolveComponent$2,createBlock:_createBlock$2,createCommentVNode:_createCommentVNode$2,createVNode:_createVNode$2,withModifiers:_withModifiers$1,withKeys:_withKeys} = await importShared('vue');


const _hoisted_1$2 = { class: "dc-pane dc-pane--overview" };
const _hoisted_2$2 = { class: "dc-overview-section mb-3" };
const _hoisted_3$2 = { class: "dc-flow" };
const _hoisted_4$2 = { class: "dc-flow-label" };
const _hoisted_5$2 = {
  key: 0,
  class: "dc-flow-row"
};
const _hoisted_6$2 = { class: "dc-step-number" };
const _hoisted_7$2 = {
  key: 1,
  class: "dc-flow-sub"
};
const _hoisted_8$2 = { class: "dc-flow-sub-label" };
const _hoisted_9$2 = { class: "dc-flow-row dc-flow-row--sub" };
const _hoisted_10$2 = { class: "dc-step-number" };
const _hoisted_11$2 = { class: "dc-stat-grid mb-3" };
const _hoisted_12$1 = ["aria-label", "onClick", "onKeydown"];
const _hoisted_13$1 = { class: "dc-stat-heading" };
const _hoisted_14$1 = { class: "dc-stat-value" };
const _hoisted_15$1 = { class: "dc-stat-footer" };
const _hoisted_16$1 = { class: "dc-overview-grid" };
const _hoisted_17$1 = { class: "dc-overview-section" };
const _hoisted_18$1 = { class: "dc-kv" };
const _hoisted_19$1 = { class: "dc-kv" };
const _hoisted_20$1 = { class: "dc-kv" };
const _hoisted_21$1 = { class: "dc-overview-section" };
const _hoisted_22$1 = { class: "dc-kv" };
const _hoisted_23$1 = { class: "dc-kv" };
const _hoisted_24$1 = { class: "dc-kv" };


const _sfc_main$2 = {
  __name: 'ConfigOverviewPane',
  props: {
  config: { type: Object, required: true },
},
  setup(__props) {



return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent$2("VIcon");

  return (_openBlock$2(), _createElementBlock$2("div", _hoisted_1$2, [
    _cache[9] || (_cache[9] = _createElementVNode$2("header", { class: "dc-overview-heading" }, [
      _createElementVNode$2("div", { class: "dc-overview-eyebrow" }, "运行概览"),
      _createElementVNode$2("h2", null, "运行总览")
    ], -1)),
    _createElementVNode$2("div", _hoisted_2$2, [
      _cache[0] || (_cache[0] = _createElementVNode$2("div", { class: "dc-section-title d-flex align-center" }, [
        _createElementVNode$2("span", null, "运行链路")
      ], -1)),
      _createElementVNode$2("div", _hoisted_3$2, [
        (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2((__props.config.overview?.flows || []), (flow) => {
          return (_openBlock$2(), _createElementBlock$2("div", {
            key: flow.label,
            class: "dc-flow-block"
          }, [
            _createElementVNode$2("div", _hoisted_4$2, _toDisplayString$2(flow.label), 1),
            (flow.steps?.length)
              ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_5$2, [
                  (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(flow.steps, (step, index) => {
                    return (_openBlock$2(), _createElementBlock$2(_Fragment$2, {
                      key: `${flow.label}-${step}`
                    }, [
                      _createElementVNode$2("span", null, [
                        _createElementVNode$2("b", _hoisted_6$2, _toDisplayString$2(String(index + 1).padStart(2, '0')), 1),
                        _createTextVNode$2(_toDisplayString$2(step), 1)
                      ]),
                      (index < flow.steps.length - 1)
                        ? (_openBlock$2(), _createBlock$2(_component_VIcon, {
                            key: 0,
                            icon: "mdi-arrow-right",
                            size: "15"
                          }))
                        : _createCommentVNode$2("", true)
                    ], 64))
                  }), 128))
                ]))
              : (flow.flows?.length)
                ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_7$2, [
                    (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(flow.flows, (subFlow) => {
                      return (_openBlock$2(), _createElementBlock$2("div", {
                        key: `${flow.label}-${subFlow.label}`,
                        class: "dc-flow-sub-block"
                      }, [
                        _createElementVNode$2("div", _hoisted_8$2, _toDisplayString$2(subFlow.label), 1),
                        _createElementVNode$2("div", _hoisted_9$2, [
                          (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(subFlow.steps, (step, index) => {
                            return (_openBlock$2(), _createElementBlock$2(_Fragment$2, {
                              key: `${subFlow.label}-${step}`
                            }, [
                              _createElementVNode$2("span", null, [
                                _createElementVNode$2("b", _hoisted_10$2, _toDisplayString$2(String(index + 1).padStart(2, '0')), 1),
                                _createTextVNode$2(_toDisplayString$2(step), 1)
                              ]),
                              (index < subFlow.steps.length - 1)
                                ? (_openBlock$2(), _createBlock$2(_component_VIcon, {
                                    key: 0,
                                    icon: "mdi-arrow-right",
                                    size: "15"
                                  }))
                                : _createCommentVNode$2("", true)
                            ], 64))
                          }), 128))
                        ])
                      ]))
                    }), 128))
                  ]))
                : _createCommentVNode$2("", true)
          ]))
        }), 128))
      ])
    ]),
    _createElementVNode$2("div", _hoisted_11$2, [
      (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(__props.config.overviewCards, (card) => {
        return (_openBlock$2(), _createElementBlock$2("div", {
          key: card.title,
          class: "dc-stat",
          role: "button",
          tabindex: "0",
          "aria-label": '配置' + card.title,
          onClick: $event => (__props.config.navigateTo(card.main, card.sub)),
          onKeydown: [
            _withKeys(_withModifiers$1($event => (__props.config.navigateTo(card.main, card.sub)), ["prevent"]), ["enter"]),
            _withKeys(_withModifiers$1($event => (__props.config.navigateTo(card.main, card.sub)), ["prevent"]), ["space"])
          ]
        }, [
          _createElementVNode$2("div", _hoisted_13$1, [
            _createElementVNode$2("span", null, _toDisplayString$2(card.title), 1),
            _createVNode$2(_component_VIcon, {
              icon: card.icon,
              size: "17"
            }, null, 8, ["icon"])
          ]),
          _createElementVNode$2("div", _hoisted_14$1, _toDisplayString$2(card.value), 1),
          _createElementVNode$2("div", _hoisted_15$1, [
            _createElementVNode$2("span", null, _toDisplayString$2(card.desc), 1),
            _createVNode$2(_component_VIcon, {
              icon: "mdi-arrow-right",
              size: "16"
            })
          ])
        ], 40, _hoisted_12$1))
      }), 128))
    ]),
    _createElementVNode$2("div", _hoisted_16$1, [
      _createElementVNode$2("div", _hoisted_17$1, [
        _cache[4] || (_cache[4] = _createElementVNode$2("div", { class: "dc-section-title" }, "待关注", -1)),
        _createElementVNode$2("div", _hoisted_18$1, [
          _cache[1] || (_cache[1] = _createElementVNode$2("span", null, "订阅待定", -1)),
          _createElementVNode$2("strong", null, _toDisplayString$2(__props.config.overview?.attention?.pending_observations || 0), 1)
        ]),
        _createElementVNode$2("div", _hoisted_19$1, [
          _cache[2] || (_cache[2] = _createElementVNode$2("span", null, "待定日志", -1)),
          _createElementVNode$2("strong", null, _toDisplayString$2(__props.config.overview?.attention?.anti_cheat_logs || 0), 1)
        ]),
        _createElementVNode$2("div", _hoisted_20$1, [
          _cache[3] || (_cache[3] = _createElementVNode$2("span", null, "黑名命中", -1)),
          _createElementVNode$2("strong", null, _toDisplayString$2(__props.config.overview?.attention?.blacklist_hits || 0), 1)
        ])
      ]),
      _createElementVNode$2("div", _hoisted_21$1, [
        _cache[8] || (_cache[8] = _createElementVNode$2("div", { class: "dc-section-title" }, "治理概况", -1)),
        _createElementVNode$2("div", _hoisted_22$1, [
          _cache[5] || (_cache[5] = _createElementVNode$2("span", null, "忽略条目", -1)),
          _createElementVNode$2("strong", null, _toDisplayString$2(__props.config.overview?.governance?.ignored_observations || 0), 1)
        ]),
        _createElementVNode$2("div", _hoisted_23$1, [
          _cache[6] || (_cache[6] = _createElementVNode$2("span", null, "订阅记录", -1)),
          _createElementVNode$2("strong", null, _toDisplayString$2(__props.config.overview?.governance?.subscribe_records || 0), 1)
        ]),
        _createElementVNode$2("div", _hoisted_24$1, [
          _cache[7] || (_cache[7] = _createElementVNode$2("span", null, "待定日志", -1)),
          _createElementVNode$2("strong", null, _toDisplayString$2(__props.config.overview?.governance?.anti_cheat_logs || 0), 1)
        ])
      ])
    ])
  ]))
}
}

};
const ConfigOverviewPane = /*#__PURE__*/_export_sfc(_sfc_main$2, [['__scopeId',"data-v-ee0a8e39"]]);

const {createElementVNode:_createElementVNode$1,createTextVNode:_createTextVNode$1,resolveComponent:_resolveComponent$1,mergeProps:_mergeProps,withCtx:_withCtx$1,createVNode:_createVNode$1,unref:_unref$1,vShow:_vShow$1,withDirectives:_withDirectives$1,toDisplayString:_toDisplayString$1,openBlock:_openBlock$1,createBlock:_createBlock$1,createCommentVNode:_createCommentVNode$1,renderList:_renderList$1,Fragment:_Fragment$1,createElementBlock:_createElementBlock$1,withModifiers:_withModifiers,Transition:_Transition,normalizeClass:_normalizeClass$1} = await importShared('vue');


const _hoisted_1$1 = { class: "dc-pane" };
const _hoisted_2$1 = { class: "dc-section-heading" };
const _hoisted_3$1 = { class: "dc-switch-group" };
const _hoisted_4$1 = { class: "dc-switch-row" };
const _hoisted_5$1 = ["id"];
const _hoisted_6$1 = { class: "dc-switch-row" };
const _hoisted_7$1 = ["id"];
const _hoisted_8$1 = { class: "dc-pane" };
const _hoisted_9$1 = { class: "dc-rank-list-heading" };
const _hoisted_10$1 = { class: "dc-rank-list-summary text-caption text-medium-emphasis" };
const _hoisted_11$1 = { class: "dc-rank-list-warning text-caption text-warning" };
const _hoisted_12 = {
  class: "dc-rank-warning-icon",
  "aria-hidden": "true"
};
const _hoisted_13 = { class: "dc-rank-list-actions" };
const _hoisted_14 = { class: "dc-rank-list-1col" };
const _hoisted_15 = { class: "dc-rank-card-summary" };
const _hoisted_16 = ["onClick"];
const _hoisted_17 = { class: "dc-rank-summary-title" };
const _hoisted_18 = { class: "dc-rank-summary-meta" };
const _hoisted_19 = { key: 0 };
const _hoisted_20 = { key: 1 };
const _hoisted_21 = { key: 2 };
const _hoisted_22 = { key: 3 };
const _hoisted_23 = { class: "dc-rank-actions" };
const _hoisted_24 = {
  key: 0,
  class: "dc-rank-card-details"
};
const _hoisted_25 = { class: "dc-rank-detail-toolbar" };
const _hoisted_26 = {
  key: 0,
  class: "dc-rank-route-hint text-caption text-medium-emphasis"
};
const _hoisted_27 = {
  key: 0,
  class: "dc-custom-rank-route-row"
};
const _hoisted_28 = { class: "dc-rank-card-body" };
const _hoisted_29 = { class: "dc-rank-field dc-rank-field--count" };
const _hoisted_30 = {
  key: 0,
  class: "dc-rank-field dc-rank-field--vote"
};
const _hoisted_31 = {
  key: 1,
  class: "dc-rank-field dc-rank-field--threshold"
};
const _hoisted_32 = {
  key: 2,
  class: "dc-rank-field dc-rank-field--threshold"
};
const _hoisted_33 = {
  key: 3,
  class: "dc-rank-field dc-rank-field--days"
};
const _hoisted_34 = {
  key: 1,
  class: "dc-custom-ranks-empty text-caption text-medium-emphasis"
};
const _hoisted_35 = { class: "dc-pane" };
const _hoisted_36 = { class: "dc-section-heading" };
const _hoisted_37 = {
  key: 0,
  class: "dc-selection"
};
const _hoisted_38 = ["title"];
const _hoisted_39 = {
  key: 0,
  class: "dc-selection-count"
};

const {useId: useId$1} = await importShared('vue');

const _sfc_main$1 = {
  __name: 'ConfigRankPane',
  props: {
  config: { type: Object, required: true },
},
  setup(__props) {

const props = __props;
const controlId = useId$1();
const selection = useSingleLineSelection(() => props.config.form.observe_rank_keys);

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent$1("VBtn");
  const _component_VCard = _resolveComponent$1("VCard");
  const _component_VMenu = _resolveComponent$1("VMenu");
  const _component_VSwitch = _resolveComponent$1("VSwitch");
  const _component_VCronField = _resolveComponent$1("VCronField");
  const _component_VCol = _resolveComponent$1("VCol");
  const _component_VSelect = _resolveComponent$1("VSelect");
  const _component_VRow = _resolveComponent$1("VRow");
  const _component_VTextField = _resolveComponent$1("VTextField");
  const _component_VIcon = _resolveComponent$1("VIcon");
  const _component_VTooltip = _resolveComponent$1("VTooltip");
  const _component_VAlert = _resolveComponent$1("VAlert");
  const _component_VCheckbox = _resolveComponent$1("VCheckbox");
  const _component_VChip = _resolveComponent$1("VChip");
  const _component_VCombobox = _resolveComponent$1("VCombobox");
  const _component_VCardTitle = _resolveComponent$1("VCardTitle");
  const _component_VCardItem = _resolveComponent$1("VCardItem");
  const _component_VDivider = _resolveComponent$1("VDivider");
  const _component_VCardText = _resolveComponent$1("VCardText");
  const _component_VSpacer = _resolveComponent$1("VSpacer");
  const _component_VCardActions = _resolveComponent$1("VCardActions");
  const _component_VDialog = _resolveComponent$1("VDialog");
  const _component_VTextarea = _resolveComponent$1("VTextarea");

  return (_openBlock$1(), _createElementBlock$1(_Fragment$1, null, [
    _withDirectives$1(_createElementVNode$1("div", _hoisted_1$1, [
      _createElementVNode$1("div", _hoisted_2$1, [
        _cache[14] || (_cache[14] = _createElementVNode$1("div", { class: "dc-section-title" }, "基础设置", -1)),
        _createVNode$1(_component_VMenu, { "close-on-content-click": false }, {
          activator: _withCtx$1(({ props: helpProps }) => [
            _createVNode$1(_component_VBtn, _mergeProps(helpProps, {
              variant: "text",
              size: "small",
              title: "榜单订阅说明",
              "aria-label": "榜单订阅说明"
            }), {
              default: _withCtx$1(() => [...(_cache[12] || (_cache[12] = [
                _createTextVNode$1("?", -1)
              ]))]),
              _: 1
            }, 16)
          ]),
          default: _withCtx$1(() => [
            _createVNode$1(_component_VCard, {
              class: "pa-3",
              "max-width": "360"
            }, {
              default: _withCtx$1(() => [...(_cache[13] || (_cache[13] = [
                _createTextVNode$1("周期使用五段 Cron；一次性任务在保存配置后按现有调度执行。新条目进入订阅待定区时通知，同一待定期不重复发送；Telegram 支持订阅或移除，其他渠道可打开订阅待定区处理。RSSHub 默认 https://rsshub.ddsrem.com，所有榜单共用；订阅用户名统一为「豆瓣中心」。", -1)
              ]))]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _createElementVNode$1("div", _hoisted_3$1, [
        _createElementVNode$1("div", _hoisted_4$1, [
          _createElementVNode$1("span", {
            id: _unref$1(controlId) + '-notify'
          }, "发送订阅待定通知", 8, _hoisted_5$1),
          _createVNode$1(_component_VSwitch, {
            modelValue: __props.config.form.notify,
            "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((__props.config.form.notify) = $event)),
            "aria-labelledby": _unref$1(controlId) + '-notify',
            color: "success",
            density: "compact",
            inset: "",
            "hide-details": "",
            class: "dc-switch-control"
          }, null, 8, ["modelValue", "aria-labelledby"])
        ]),
        _createElementVNode$1("div", _hoisted_6$1, [
          _createElementVNode$1("span", {
            id: _unref$1(controlId) + '-onlyonce'
          }, "保存后运行一次", 8, _hoisted_7$1),
          _createVNode$1(_component_VSwitch, {
            modelValue: __props.config.form.onlyonce,
            "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((__props.config.form.onlyonce) = $event)),
            "aria-labelledby": _unref$1(controlId) + '-onlyonce',
            color: "success",
            density: "compact",
            inset: "",
            "hide-details": "",
            class: "dc-switch-control"
          }, null, 8, ["modelValue", "aria-labelledby"])
        ])
      ]),
      _createVNode$1(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$1(() => [
          _createVNode$1(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCronField, {
                modelValue: __props.config.form.cron,
                "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((__props.config.form.cron) = $event)),
                label: "运行周期",
                placeholder: "0 8 * * *",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          }),
          _createVNode$1(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VSelect, {
                modelValue: __props.config.form.notification_type,
                "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((__props.config.form.notification_type) = $event)),
                items: __props.config.notificationTypeOptions,
                label: "通知类型",
                disabled: !__props.config.form.notify,
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue", "items", "disabled"])
            ]),
            _: 1
          })
        ]),
        _: 1
      }),
      _createVNode$1(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$1(() => [
          _createVNode$1(_component_VCol, {
            cols: "12",
            class: "dc-form-col dc-form-col--full"
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VTextField, {
                modelValue: __props.config.form.rsshub_domain,
                "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((__props.config.form.rsshub_domain) = $event)),
                label: "RSSHub 域名",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          })
        ]),
        _: 1
      })
    ], 512), [
      [_vShow$1, __props.config.activeSub === 'basic']
    ]),
    _withDirectives$1(_createElementVNode$1("div", _hoisted_8$1, [
      _createElementVNode$1("div", _hoisted_9$1, [
        _cache[19] || (_cache[19] = _createElementVNode$1("div", { class: "dc-section-title dc-rank-list-title mb-1" }, "榜单列表", -1)),
        _createElementVNode$1("div", _hoisted_10$1, "已启用 " + _toDisplayString$1(__props.config.enabledRankCount) + " 个 · 自定义 " + _toDisplayString$1(__props.config.customRankCount) + " 个", 1),
        _createElementVNode$1("div", _hoisted_11$1, [
          _createElementVNode$1("span", _hoisted_12, [
            _createVNode$1(_component_VIcon, {
              icon: "mdi-alert-outline",
              size: "16"
            })
          ]),
          _cache[15] || (_cache[15] = _createElementVNode$1("span", null, "部分豆瓣榜单仅有 10 条数据，榜单列表默认展示前 5 条。数量为自动订阅数量，0 表示不自动订阅，请谨慎填写，避免大批量自动订阅。", -1))
        ]),
        _createElementVNode$1("div", _hoisted_13, [
          _createVNode$1(_component_VMenu, { "close-on-content-click": false }, {
            activator: _withCtx$1(({ props: helpProps }) => [
              _createVNode$1(_component_VBtn, _mergeProps(helpProps, {
                variant: "text",
                size: "small",
                title: "榜单筛选说明",
                "aria-label": "榜单筛选说明"
              }), {
                default: _withCtx$1(() => [...(_cache[16] || (_cache[16] = [
                  _createTextVNode$1("?", -1)
                ]))]),
                _: 1
              }, 16)
            ]),
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCard, {
                class: "pa-3",
                "max-width": "360"
              }, {
                default: _withCtx$1(() => [...(_cache[17] || (_cache[17] = [
                  _createTextVNode$1("各榜单独立设置。数量填 2，只从榜单前 2 条中筛选。填 0 或留空时只刷新榜单。其他筛选项留空或填 0 表示不限。即将上映按提前天数筛选，其余按最近天数筛选。自定义榜单可选日期方向，地区支持自行填写。", -1)
                ]))]),
                _: 1
              })
            ]),
            _: 1
          }),
          _createVNode$1(_component_VBtn, {
            icon: "",
            size: "small",
            variant: "tonal",
            color: "primary",
            "aria-label": "新增自定义榜单",
            onClick: __props.config.addCustomRank
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VIcon, {
                icon: "mdi-plus",
                size: "20"
              }),
              _createVNode$1(_component_VTooltip, {
                activator: "parent",
                location: "top"
              }, {
                default: _withCtx$1(() => [...(_cache[18] || (_cache[18] = [
                  _createTextVNode$1("新增自定义榜单", -1)
                ]))]),
                _: 1
              })
            ]),
            _: 1
          }, 8, ["onClick"])
        ])
      ]),
      (__props.config.customRankError)
        ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
            key: 0,
            type: "error",
            variant: "tonal",
            density: "compact",
            class: "mb-2",
            text: __props.config.customRankError
          }, null, 8, ["text"]))
        : _createCommentVNode$1("", true),
      _createElementVNode$1("div", _hoisted_14, [
        (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(__props.config.rankDefs, (rank) => {
          return (_openBlock$1(), _createElementBlock$1("div", {
            key: rank.key,
            class: _normalizeClass$1(["dc-rank-card", { 'dc-rank-card--on': __props.config.form.rank_configs[rank.key]?.enabled, 'dc-rank-card--expanded': __props.config.isExpanded(rank.key) }])
          }, [
            _createElementVNode$1("div", _hoisted_15, [
              _createVNode$1(_component_VBtn, {
                icon: "",
                "aria-label": `${__props.config.isExpanded(rank.key) ? '收起' : '展开'}${rank.name}`,
                variant: "text",
                size: "small",
                class: "dc-rank-expand",
                onClick: $event => (__props.config.toggleRank(rank.key))
              }, {
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VIcon, {
                    icon: __props.config.isExpanded(rank.key) ? 'mdi-chevron-down' : 'mdi-chevron-right',
                    size: "20"
                  }, null, 8, ["icon"])
                ]),
                _: 2
              }, 1032, ["aria-label", "onClick"]),
              _createVNode$1(_component_VCheckbox, {
                modelValue: __props.config.form.rank_configs[rank.key].enabled,
                "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].enabled) = $event),
                color: "primary",
                "hide-details": "",
                density: "compact",
                class: "dc-rank-check",
                "aria-label": `启用${rank.name}`
              }, null, 8, ["modelValue", "onUpdate:modelValue", "aria-label"]),
              _createElementVNode$1("div", {
                class: "dc-rank-summary-main",
                onClick: $event => (__props.config.toggleRank(rank.key))
              }, [
                _createElementVNode$1("div", _hoisted_17, [
                  _createElementVNode$1("span", null, _toDisplayString$1(rank.name), 1),
                  (rank.custom)
                    ? (_openBlock$1(), _createBlock$1(_component_VChip, {
                        key: 0,
                        size: "x-small",
                        color: "primary",
                        variant: "tonal"
                      }, {
                        default: _withCtx$1(() => [...(_cache[20] || (_cache[20] = [
                          _createTextVNode$1("自定义", -1)
                        ]))]),
                        _: 1
                      }))
                    : _createCommentVNode$1("", true)
                ]),
                _createElementVNode$1("div", _hoisted_18, [
                  _createElementVNode$1("span", null, "自动订阅数量 " + _toDisplayString$1(__props.config.form.rank_configs[rank.key]?.count || 0), 1),
                  (rank.filters.includes('vote'))
                    ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_19, "评分 " + _toDisplayString$1(__props.config.form.rank_configs[rank.key]?.vote || '不限'), 1))
                    : _createCommentVNode$1("", true),
                  _createElementVNode$1("span", null, "地区 " + _toDisplayString$1((__props.config.form.rank_configs[rank.key]?.regions || []).join('、') || '不限'), 1),
                  (rank.filters.includes('year'))
                    ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_20, "年份 " + _toDisplayString$1(__props.config.form.rank_configs[rank.key]?.year || '不限'), 1))
                    : _createCommentVNode$1("", true),
                  (rank.filters.includes('wish_count'))
                    ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_21, "想看 " + _toDisplayString$1(__props.config.form.rank_configs[rank.key]?.wish_count || '不限'), 1))
                    : _createCommentVNode$1("", true),
                  (rank.filters.includes('air_days'))
                    ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_22, _toDisplayString$1(__props.config.rankDateSummary(rank)), 1))
                    : _createCommentVNode$1("", true)
                ])
              ], 8, _hoisted_16),
              _createElementVNode$1("div", _hoisted_23, [
                (rank.custom)
                  ? (_openBlock$1(), _createBlock$1(_component_VBtn, {
                      key: 0,
                      icon: "",
                      variant: "text",
                      size: "small",
                      color: "error",
                      class: "dc-delete-rank",
                      "aria-label": `删除${rank.name || '自定义榜单'}`,
                      onClick: _withModifiers($event => (__props.config.requestRemoveCustomRank(rank)), ["stop"])
                    }, {
                      default: _withCtx$1(() => [
                        _createVNode$1(_component_VIcon, {
                          icon: "mdi-delete-outline",
                          size: "20"
                        }),
                        _createVNode$1(_component_VTooltip, {
                          activator: "parent",
                          location: "top"
                        }, {
                          default: _withCtx$1(() => [...(_cache[21] || (_cache[21] = [
                            _createTextVNode$1("删除自定义榜单", -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["aria-label", "onClick"]))
                  : _createCommentVNode$1("", true)
              ])
            ]),
            _createVNode$1(_Transition, { name: "dc-rank-details" }, {
              default: _withCtx$1(() => [
                (__props.config.isExpanded(rank.key))
                  ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_24, [
                      _createElementVNode$1("div", _hoisted_25, [
                        _createVNode$1(_component_VCheckbox, {
                          modelValue: __props.config.form.rank_configs[rank.key].enabled,
                          "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].enabled) = $event),
                          label: "自动订阅",
                          color: "primary",
                          "hide-details": "",
                          density: "compact",
                          class: "dc-rank-detail-enable"
                        }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                        (!rank.custom)
                          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_26, "路由：" + _toDisplayString$1(rank.route), 1))
                          : _createCommentVNode$1("", true)
                      ]),
                      (rank.custom)
                        ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_27, [
                            _createVNode$1(_component_VTextField, {
                              ref_for: true,
                              ref: element => __props.config.setNameInputRef(rank.key, element),
                              modelValue: rank.model.name,
                              "onUpdate:modelValue": $event => ((rank.model.name) = $event),
                              label: "榜单名称",
                              density: "compact",
                              variant: "outlined",
                              "hide-details": "",
                              class: "dc-custom-rank-name"
                            }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                            _createVNode$1(_component_VTextField, {
                              modelValue: rank.model.route,
                              "onUpdate:modelValue": $event => ((rank.model.route) = $event),
                              label: "路由",
                              placeholder: "/example/rsshub/route?foo=bar",
                              density: "compact",
                              variant: "outlined",
                              "hide-details": "",
                              class: "dc-custom-rank-route"
                            }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                            _createVNode$1(_component_VSelect, {
                              modelValue: rank.model.date_mode,
                              "onUpdate:modelValue": $event => ((rank.model.date_mode) = $event),
                              items: __props.config.dateModeOptions,
                              label: "日期方向",
                              density: "compact",
                              variant: "outlined",
                              "hide-details": "",
                              class: "dc-custom-rank-date-mode"
                            }, null, 8, ["modelValue", "onUpdate:modelValue", "items"])
                          ]))
                        : _createCommentVNode$1("", true),
                      _createElementVNode$1("div", _hoisted_28, [
                        _createElementVNode$1("div", _hoisted_29, [
                          _createVNode$1(_component_VTextField, {
                            modelValue: __props.config.form.rank_configs[rank.key].count,
                            "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].count) = $event),
                            modelModifiers: { number: true },
                            label: "数量",
                            placeholder: "0",
                            type: "number",
                            min: "0",
                            step: "1",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            class: "dc-rank-input"
                          }, null, 8, ["modelValue", "onUpdate:modelValue"])
                        ]),
                        (rank.filters.includes('vote'))
                          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_30, [
                              _createVNode$1(_component_VTextField, {
                                modelValue: __props.config.form.rank_configs[rank.key].vote,
                                "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].vote) = $event),
                                modelModifiers: { number: true },
                                label: "评分",
                                placeholder: "0 不限",
                                type: "number",
                                min: "0",
                                max: "10",
                                step: "0.1",
                                density: "compact",
                                variant: "outlined",
                                "hide-details": "",
                                class: "dc-rank-input"
                              }, null, 8, ["modelValue", "onUpdate:modelValue"])
                            ]))
                          : _createCommentVNode$1("", true),
                        _createVNode$1(_component_VCombobox, {
                          modelValue: __props.config.form.rank_configs[rank.key].regions,
                          "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].regions) = $event),
                          items: [],
                          label: "地区",
                          placeholder: "自定义填写",
                          multiple: "",
                          chips: "",
                          "closable-chips": "",
                          clearable: "",
                          "hide-details": "",
                          density: "compact",
                          variant: "outlined",
                          class: "dc-rank-regions"
                        }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                        (rank.filters.includes('year'))
                          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_31, [
                              _createVNode$1(_component_VTextField, {
                                modelValue: __props.config.form.rank_configs[rank.key].year,
                                "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].year) = $event),
                                modelModifiers: { number: true },
                                label: "年份",
                                placeholder: "0 不限",
                                type: "number",
                                min: "0",
                                density: "compact",
                                variant: "outlined",
                                "hide-details": "",
                                class: "dc-rank-input"
                              }, null, 8, ["modelValue", "onUpdate:modelValue"])
                            ]))
                          : _createCommentVNode$1("", true),
                        (rank.filters.includes('wish_count'))
                          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_32, [
                              _createVNode$1(_component_VTextField, {
                                modelValue: __props.config.form.rank_configs[rank.key].wish_count,
                                "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].wish_count) = $event),
                                modelModifiers: { number: true },
                                label: "想看",
                                placeholder: "0 不限",
                                type: "number",
                                min: "0",
                                density: "compact",
                                variant: "outlined",
                                "hide-details": "",
                                class: "dc-rank-input"
                              }, null, 8, ["modelValue", "onUpdate:modelValue"])
                            ]))
                          : _createCommentVNode$1("", true),
                        (rank.filters.includes('air_days'))
                          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_33, [
                              _createVNode$1(_component_VTextField, {
                                modelValue: __props.config.form.rank_configs[rank.key].air_days,
                                "onUpdate:modelValue": $event => ((__props.config.form.rank_configs[rank.key].air_days) = $event),
                                modelModifiers: { number: true },
                                label: __props.config.rankDateLabel(rank),
                                suffix: "天",
                                placeholder: "0 不限",
                                type: "number",
                                min: "0",
                                density: "compact",
                                variant: "outlined",
                                "hide-details": "",
                                class: "dc-rank-input"
                              }, null, 8, ["modelValue", "onUpdate:modelValue", "label"])
                            ]))
                          : _createCommentVNode$1("", true)
                      ])
                    ]))
                  : _createCommentVNode$1("", true)
              ]),
              _: 2
            }, 1024)
          ], 2))
        }), 128))
      ]),
      (!__props.config.form.custom_ranks.length)
        ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_34, "尚未添加自定义榜单"))
        : _createCommentVNode$1("", true),
      _createVNode$1(_component_VDialog, {
        "model-value": __props.config.deleteDialog,
        "max-width": "420",
        "onUpdate:modelValue": _cache[8] || (_cache[8] = $event => (__props.config.deleteDialog = $event))
      }, {
        default: _withCtx$1(() => [
          _createVNode$1(_component_VCard, null, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCardItem, null, {
                append: _withCtx$1(() => [
                  _createVNode$1(_component_VBtn, {
                    icon: "mdi-close",
                    variant: "text",
                    size: "small",
                    title: "关闭",
                    "aria-label": "关闭",
                    onClick: _cache[5] || (_cache[5] = $event => (__props.config.deleteDialog = false))
                  })
                ]),
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VCardTitle, { class: "text-body-1" }, {
                    default: _withCtx$1(() => [...(_cache[22] || (_cache[22] = [
                      _createTextVNode$1("删除自定义榜单", -1)
                    ]))]),
                    _: 1
                  })
                ]),
                _: 1
              }),
              _createVNode$1(_component_VDivider),
              _createVNode$1(_component_VCardText, null, {
                default: _withCtx$1(() => [
                  _createTextVNode$1("确定删除「" + _toDisplayString$1(__props.config.deleteTarget?.name || '未命名榜单') + "」吗？相关订阅、历史和运行条目不会被删除。", 1)
                ]),
                _: 1
              }),
              _createVNode$1(_component_VDivider),
              _createVNode$1(_component_VCardActions, null, {
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VSpacer),
                  _createVNode$1(_component_VBtn, {
                    variant: "text",
                    onClick: _cache[6] || (_cache[6] = $event => (__props.config.deleteDialog = false))
                  }, {
                    default: _withCtx$1(() => [...(_cache[23] || (_cache[23] = [
                      _createTextVNode$1("取消", -1)
                    ]))]),
                    _: 1
                  }),
                  _createVNode$1(_component_VBtn, {
                    color: "error",
                    variant: "flat",
                    onClick: _cache[7] || (_cache[7] = $event => (__props.config.removeCustomRank(__props.config.deleteTarget?.key)))
                  }, {
                    default: _withCtx$1(() => [...(_cache[24] || (_cache[24] = [
                      _createTextVNode$1("确认删除", -1)
                    ]))]),
                    _: 1
                  })
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]),
        _: 1
      }, 8, ["model-value"])
    ], 512), [
      [_vShow$1, __props.config.activeSub === 'list']
    ]),
    _withDirectives$1(_createElementVNode$1("div", _hoisted_35, [
      _createElementVNode$1("div", _hoisted_36, [
        _cache[27] || (_cache[27] = _createElementVNode$1("div", { class: "dc-section-title" }, "订阅待定", -1)),
        _createVNode$1(_component_VMenu, { "close-on-content-click": false }, {
          activator: _withCtx$1(({ props: helpProps }) => [
            _createVNode$1(_component_VBtn, _mergeProps(helpProps, {
              variant: "text",
              size: "small",
              title: "订阅待定说明",
              "aria-label": "订阅待定说明"
            }), {
              default: _withCtx$1(() => [...(_cache[25] || (_cache[25] = [
                _createTextVNode$1("?", -1)
              ]))]),
              _: 1
            }, 16)
          ]),
          default: _withCtx$1(() => [
            _createVNode$1(_component_VCard, {
              class: "pa-3",
              "max-width": "360"
            }, {
              default: _withCtx$1(() => [...(_cache[26] || (_cache[26] = [
                _createTextVNode$1("所选榜单中的候选作品先进入订阅待定区，待定期满后再自动订阅。设为 0 天可跳过待定期。黑名单一行一个，标题包含任一片段则跳过订阅，例如「综艺」会匹配包含它的剧名。", -1)
              ]))]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _createVNode$1(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$1(() => [
          _createVNode$1(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VSelect, {
                ref: element => _unref$1(selection).select = element,
                modelValue: __props.config.form.observe_rank_keys,
                "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((__props.config.form.observe_rank_keys) = $event)),
                items: __props.config.rankDefs.map(rank => ({ title: rank.name, value: rank.key })),
                label: "待定榜单",
                multiple: "",
                clearable: "",
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                class: "dc-multi-select"
              }, {
                selection: _withCtx$1(({ index }) => [
                  (index === 0)
                    ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_37, [
                        (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(__props.config.form.observe_rank_keys.slice(0, _unref$1(selection).selectionLimit), (key) => {
                          return (_openBlock$1(), _createElementBlock$1("span", {
                            key: key,
                            class: "dc-selection-name",
                            title: __props.config.rankDefs.find(rank => rank.key === key)?.name || key
                          }, _toDisplayString$1(__props.config.rankDefs.find(rank => rank.key === key)?.name || key), 9, _hoisted_38))
                        }), 128)),
                        (_unref$1(selection).hiddenCount)
                          ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_39, "+" + _toDisplayString$1(_unref$1(selection).hiddenCount), 1))
                          : _createCommentVNode$1("", true)
                      ]))
                    : _createCommentVNode$1("", true)
                ]),
                _: 1
              }, 8, ["modelValue", "items"])
            ]),
            _: 1
          }),
          _createVNode$1(_component_VCol, {
            cols: "12",
            class: "dc-form-col"
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VTextField, {
                modelValue: __props.config.form.observe_days,
                "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((__props.config.form.observe_days) = $event)),
                modelModifiers: { number: true },
                label: "待定期",
                suffix: "天",
                type: "number",
                min: "0",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          })
        ]),
        _: 1
      }),
      _createVNode$1(_component_VRow, { class: "dc-form-grid" }, {
        default: _withCtx$1(() => [
          _createVNode$1(_component_VCol, {
            cols: "12",
            class: "dc-form-col dc-form-col--full"
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VTextarea, {
                modelValue: __props.config.form.blacklist_keywords,
                "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((__props.config.form.blacklist_keywords) = $event)),
                label: "黑名单关键词",
                placeholder: "一行一个关键词",
                rows: "3",
                density: "compact",
                variant: "outlined",
                "hide-details": ""
              }, null, 8, ["modelValue"])
            ]),
            _: 1
          })
        ]),
        _: 1
      })
    ], 512), [
      [_vShow$1, __props.config.activeSub === 'filter']
    ])
  ], 64))
}
}

};
const ConfigRankPane = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-3a190e77"]]);

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,unref:_unref,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,withCtx:_withCtx,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,normalizeClass:_normalizeClass,vShow:_vShow,withDirectives:_withDirectives} = await importShared('vue');


const _hoisted_1 = { class: "dc-config dc-ui" };
const _hoisted_2 = { class: "dc-toolbar-actions" };
const _hoisted_3 = { class: "dc-toolbar-main-switch" };
const _hoisted_4 = ["id"];
const _hoisted_5 = { class: "dc-progress-slot" };
const _hoisted_6 = { class: "dc-body" };
const _hoisted_7 = { class: "dc-nav" };
const _hoisted_8 = {
  key: 0,
  class: "dc-nav-heading"
};
const _hoisted_9 = { class: "dc-content" };
const _hoisted_10 = {
  key: 0,
  class: "dc-subtabs",
  role: "group",
  "aria-label": "子标签"
};
const _hoisted_11 = ["aria-pressed", "onClick"];

const {onMounted,useId} = await importShared('vue');

const _sfc_main = {
  __name: 'Config',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'DoubanCenter' },
  sourcePluginId: { type: String, default: '' },
  show_switch: { type: Boolean, default: true },
  initialConfig: { type: Object, default: () => ({}) },
},
  emits: ['save', 'close', 'switch', 'layout'],
  setup(__props, { emit: __emit }) {

const props = __props;
const host = usePluginHost(props, { onBack: () => {
    if (config.deleteDialog) { config.deleteDialog = false; return true }
    return false
  } });
const emit = __emit;
const controlId = useId();
const config = useConfigForm({
  api: () => host.api, hostSdk: () => host.sdk, pluginId: () => host.pluginId,
  initialConfig: () => props.initialConfig, emit,
});
onMounted(() => {
  emit('layout', { maxWidth: '76rem' });
  config.loadSavedConfig(); config.loadOverview();
});

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VSwitch = _resolveComponent("VSwitch");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VToolbar = _resolveComponent("VToolbar");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VListItemTitle = _resolveComponent("VListItemTitle");
  const _component_VListItem = _resolveComponent("VListItem");
  const _component_VList = _resolveComponent("VList");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VCard = _resolveComponent("VCard");

  return (_openBlock(), _createElementBlock("div", _hoisted_1, [
    _createVNode(_component_VCard, {
      flat: "",
      class: "dc-card"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VToolbar, {
          density: "comfortable",
          height: "64",
          class: "dc-toolbar"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_VIcon, {
              icon: "mdi-book-open-page-variant-outline",
              size: "20",
              class: "ms-3 me-2 dc-toolbar-brand"
            }),
            _cache[3] || (_cache[3] = _createElementVNode("div", { class: "dc-toolbar-title" }, "豆瓣中心", -1)),
            _createVNode(_component_VSpacer),
            _createElementVNode("div", _hoisted_2, [
              _createElementVNode("div", _hoisted_3, [
                _createElementVNode("span", {
                  id: `${_unref(controlId)}-enabled`,
                  class: "dc-toolbar-switch-label"
                }, "启用插件", 8, _hoisted_4),
                _createVNode(_component_VSwitch, {
                  modelValue: _unref(config).form.enabled,
                  "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((_unref(config).form.enabled) = $event)),
                  "aria-labelledby": `${_unref(controlId)}-enabled`,
                  color: "success",
                  density: "compact",
                  "hide-details": "",
                  inset: "",
                  class: "dc-toolbar-switch"
                }, null, 8, ["modelValue", "aria-labelledby"])
              ]),
              (props.show_switch)
                ? (_openBlock(), _createBlock(_component_VBtn, {
                    key: 0,
                    icon: "mdi-chart-box-outline",
                    variant: "text",
                    size: "40",
                    title: "查看详情",
                    "aria-label": "查看详情",
                    class: "dc-toolbar-action",
                    onClick: _cache[1] || (_cache[1] = $event => (emit('switch')))
                  }))
                : _createCommentVNode("", true)
            ])
          ]),
          _: 1
        }),
        _createVNode(_component_VDivider),
        _createElementVNode("div", _hoisted_5, [
          (_unref(config).loadingOverview || _unref(config).loadingConfig)
            ? (_openBlock(), _createBlock(_component_VProgressLinear, {
                key: 0,
                indeterminate: "",
                color: "primary",
                height: "2",
                "aria-label": "正在读取配置"
              }))
            : _createCommentVNode("", true)
        ]),
        _createElementVNode("div", _hoisted_6, [
          _createElementVNode("nav", _hoisted_7, [
            _createVNode(_component_VList, {
              density: "compact",
              nav: "",
              class: "dc-nav-list"
            }, {
              default: _withCtx(() => [
                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(config).mainTabs, (item, index) => {
                  return (_openBlock(), _createElementBlock(_Fragment, {
                    key: item.key
                  }, [
                    (index <= 1)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_8, _toDisplayString(index === 0 ? '概览' : '业务配置'), 1))
                      : _createCommentVNode("", true),
                    _createVNode(_component_VListItem, {
                      active: _unref(config).activeMain === item.key,
                      color: "primary",
                      rounded: "lg",
                      class: "dc-nav-item",
                      onClick: $event => (_unref(config).selectMain(item.key))
                    }, {
                      prepend: _withCtx(() => [
                        _createVNode(_component_VIcon, {
                          icon: item.icon,
                          class: "dc-nav-icon"
                        }, null, 8, ["icon"])
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_VListItemTitle, { class: "dc-nav-title" }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(item.title), 1)
                          ]),
                          _: 2
                        }, 1024)
                      ]),
                      _: 2
                    }, 1032, ["active", "onClick"])
                  ], 64))
                }), 128))
              ]),
              _: 1
            })
          ]),
          _createElementVNode("section", _hoisted_9, [
            (_unref(config).currentSubs.length > 1)
              ? (_openBlock(), _createElementBlock("div", _hoisted_10, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(config).currentSubs, (sub) => {
                    return (_openBlock(), _createElementBlock("button", {
                      key: sub.key,
                      type: "button",
                      class: _normalizeClass(["dc-subtab", { 'dc-subtab--active': _unref(config).activeSub === sub.key }]),
                      "aria-pressed": _unref(config).activeSub === sub.key,
                      onClick: $event => (_unref(config).activeSub = sub.key)
                    }, [
                      _createVNode(_component_VIcon, {
                        icon: sub.icon,
                        size: "18",
                        class: "mr-1"
                      }, null, 8, ["icon"]),
                      _createTextVNode(_toDisplayString(sub.title), 1)
                    ], 10, _hoisted_11))
                  }), 128))
                ]))
              : _createCommentVNode("", true),
            (_unref(config).currentSubs.length > 1)
              ? (_openBlock(), _createBlock(_component_VDivider, { key: 1 }))
              : _createCommentVNode("", true),
            (_unref(config).configError)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 2,
                  type: "error",
                  variant: "tonal",
                  density: "compact"
                }, {
                  default: _withCtx(() => [
                    _createElementVNode("span", null, _toDisplayString(_unref(config).configError), 1),
                    _createVNode(_component_VBtn, {
                      variant: "text",
                      size: "small",
                      onClick: _unref(config).loadSavedConfig
                    }, {
                      default: _withCtx(() => [...(_cache[4] || (_cache[4] = [
                        _createTextVNode("重试", -1)
                      ]))]),
                      _: 1
                    }, 8, ["onClick"])
                  ]),
                  _: 1
                }))
              : _createCommentVNode("", true),
            _createElementVNode("div", {
              class: _normalizeClass(["dc-window", { 'dc-window--overview': _unref(config).activeMain === 'overview', 'dc-window--list': _unref(config).activeSub === 'list' }])
            }, [
              _withDirectives(_createVNode(ConfigOverviewPane, { config: _unref(config) }, null, 8, ["config"]), [
                [_vShow, _unref(config).activeSub === 'overview']
              ]),
              _createVNode(ConfigRankPane, { config: _unref(config) }, null, 8, ["config"]),
              _createVNode(ConfigFolioPane, { config: _unref(config) }, null, 8, ["config"]),
              _createVNode(_sfc_main$4, { config: _unref(config) }, null, 8, ["config"])
            ], 2)
          ])
        ]),
        _createVNode(_component_VDivider),
        _createVNode(_component_VCardActions, { class: "dc-actions" }, {
          default: _withCtx(() => [
            _createVNode(_component_VSpacer),
            _createVNode(_component_VBtn, {
              variant: "text",
              class: "dc-action-btn",
              onClick: _cache[2] || (_cache[2] = $event => (emit('close')))
            }, {
              default: _withCtx(() => [...(_cache[5] || (_cache[5] = [
                _createTextVNode("取消", -1)
              ]))]),
              _: 1
            }),
            _createVNode(_component_VBtn, {
              color: "primary",
              variant: "flat",
              "prepend-icon": "mdi-content-save-outline",
              class: "dc-action-btn dc-action-btn--save",
              onClick: _unref(config).saveConfig
            }, {
              default: _withCtx(() => [...(_cache[6] || (_cache[6] = [
                _createTextVNode("保存配置", -1)
              ]))]),
              _: 1
            }, 8, ["onClick"])
          ]),
          _: 1
        })
      ]),
      _: 1
    })
  ]))
}
}

};
const Config = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-1908648d"]]);

export { Config as default };
