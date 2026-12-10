import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc, b as useHistoryPagination, d as _sfc_main$3, e as _sfc_main$4, f as formatHistoryTime, a as getPluginApi, H as HISTORY_PAGE_SIZE, u as useWindowLayout, S as SyncDeletePane, A as AutoDeletePane, i as isApiRequestCancellation, g as getManagementPermission, h as postPluginApi, c as createHostEntry } from './hostEntry-DisG9UIS.js';

const {unref:_unref$1,toDisplayString:_toDisplayString$1,createElementVNode:_createElementVNode$1,createTextVNode:_createTextVNode$1,resolveComponent:_resolveComponent$1,createVNode:_createVNode$1,openBlock:_openBlock$1,createElementBlock:_createElementBlock$1,createCommentVNode:_createCommentVNode$1,withCtx:_withCtx$1,createBlock:_createBlock$1,renderList:_renderList$1,Fragment:_Fragment$1} = await importShared('vue');


const _hoisted_1$1 = { class: "dm-history-toolbar" };
const _hoisted_2$1 = { class: "dm-history-title" };
const _hoisted_3$1 = { class: "dm-history-count" };
const _hoisted_4$1 = {
  key: 0,
  class: "dm-history-tools dm-reseed-filters"
};
const _hoisted_5$1 = { class: "dm-reseed-summary" };
const _hoisted_6$1 = {
  key: 0,
  class: "dm-history-entry-meta mb-3"
};
const _hoisted_7$1 = { class: "dm-history-facts" };
const _hoisted_8$1 = {
  key: 1,
  class: "dm-history-empty"
};
const _hoisted_9$1 = {
  key: 2,
  class: "dm-history-empty"
};
const {computed: computed$1,onBeforeUnmount: onBeforeUnmount$1,ref: ref$1,watch: watch$1} = await importShared('vue');


const _sfc_main$2 = {
  __name: 'ReseedTask',
  props: {
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
},
  setup(__props, { expose: __expose }) {

const props = __props;
const runs = ref$1([]);
const selected = ref$1('');
const history = useHistoryPagination();
const task = computed$1(() => history.state.data?.task || {});
const items = computed$1(() => history.state.data?.items || []);
const counts = computed$1(() => history.state.data?.counts || {});
const filter = ref$1('important');
const dateText = formatHistoryTime;
const labels = { added: '已添加', checking: '校验中', verified: '校验完成', seeding: '已开始做种',
  failed: '失败', verification_failed: '校验失败', skipped: '已跳过', pending: '待核实',
  queued: '等待执行', running: '运行中', cancelling: '停止中', cancelled: '已停止',
  completed: '已结束', partial: '部分异常', interrupted: '已中断' };
const label = state => labels[state] || '未知状态';
const color = state => ['failed', 'verification_failed'].includes(state) ? 'error'
  : ['pending', 'partial', 'interrupted'].includes(state) ? 'warning'
    : ['added', 'verified', 'seeding', 'completed'].includes(state) ? 'success'
      : ['running', 'checking', 'queued'].includes(state) ? 'info' : 'default';
const stages = { prepare: '提交前检查', fetch: '获取种子', submission: '提交下载器', postprocess: '添加后处理', verification: '做种校验', run: '运行任务' };
const filters = [{ title: '新增与待关注', value: 'important' }, { title: '全部结果', value: 'all' },
  { title: '已添加', value: 'added' }, { title: '失败', value: 'failed' },
  { title: '待核实', value: 'pending' }, { title: '已跳过', value: 'skipped' }];
const runOptions = computed$1(() => runs.value.map(run => ({ value: run.task_id,
  title: `${dateText(run.created_at)} · ${label(run.status)}` })));
const metrics = computed$1(() => [{ title: '已添加', key: 'added', color: 'success' },
  { title: '失败', key: 'failed', color: 'error' }, { title: '待核实', key: 'pending', color: 'warning' },
  { title: '跳过', key: 'skipped', color: 'default' }]);
let timer;

function scheduleRefresh() {
  clearTimeout(timer);
  if (props.canManage && ['queued', 'running', 'cancelling'].includes(runs.value[0]?.status)) {
    timer = setTimeout(() => { void refresh(); }, 5000);
  }
}

function loadResults(page, scroll = false, refreshRuns = false) {
  if (!props.canManage || !props.api) return
  const { api, pluginId } = props;
  const state = filter.value;
  let run = selected.value;
  let readRuns = refreshRuns;
  return history.load(async (index, signal) => {
    const options = { signal, feedback: 'silent' };
    if (readRuns) {
      const response = await getPluginApi(api, pluginId, 'reseed/history', { ...options, params: { offset: 0, limit: 100 } });
      signal.throwIfAborted();
      runs.value = response.items || [];
      readRuns = false;
      if (!runs.value.some(item => item.task_id === run)) {
        run = runs.value[0]?.task_id || '';
        selected.value = run;
        if (index > 1) return { total: 0 }
      }
    }
    if (!run) return { items: [], total: 0 }
    const result = await getPluginApi(api, pluginId, 'reseed/results', { ...options,
      params: { task_id: run, state, offset: (index - 1) * HISTORY_PAGE_SIZE, limit: HISTORY_PAGE_SIZE } });
    if (result.task_id !== run) throw new Error('返回的铺种轮次已变化，请重试')
    return result
  }, { page, scroll })
}

async function refresh() {
  await loadResults(undefined, false, true);
}

function selectRun(value) {
  selected.value = value;
  history.reset();
  void loadResults(1, true);
}
function selectFilter(value) {
  filter.value = value;
  history.reset();
  void loadResults(1, true);
}
watch$1(() => [props.api, props.pluginId, props.canManage], () => {
  clearTimeout(timer);
  history.reset();
  runs.value = []; selected.value = ''; filter.value = 'important';
  void refresh();
}, { immediate: true, flush: 'sync' });
watch$1(() => [runs.value, history.state.loading], () => {
  clearTimeout(timer);
  if (!history.state.loading) scheduleRefresh();
});
onBeforeUnmount$1(() => clearTimeout(timer));
__expose({ refresh, refreshing: computed$1(() => history.state.loading) });

return (_ctx, _cache) => {
  const _component_VSelect = _resolveComponent$1("VSelect");
  const _component_VAlert = _resolveComponent$1("VAlert");
  const _component_VChip = _resolveComponent$1("VChip");
  const _component_VIcon = _resolveComponent$1("VIcon");

  return (_openBlock$1(), _createBlock$1(_sfc_main$3, {
    class: "dm-reseed",
    pagination: _unref$1(history).state,
    label: "铺种记录",
    onPage: _cache[0] || (_cache[0] = $event => (loadResults($event, true))),
    onRetry: _unref$1(history).retry
  }, {
    default: _withCtx$1(() => [
      _createElementVNode$1("div", _hoisted_1$1, [
        _createElementVNode$1("h3", _hoisted_2$1, [
          _cache[1] || (_cache[1] = _createTextVNode$1("铺种记录", -1)),
          _createElementVNode$1("span", _hoisted_3$1, "共 " + _toDisplayString$1(runs.value.length) + " 轮", 1)
        ]),
        (__props.canManage)
          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_4$1, [
              _createVNode$1(_component_VSelect, {
                "model-value": selected.value,
                items: runOptions.value,
                label: "执行轮次",
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                disabled: !runs.value.length,
                "onUpdate:modelValue": selectRun
              }, null, 8, ["model-value", "items", "disabled"]),
              _createVNode$1(_component_VSelect, {
                "model-value": filter.value,
                items: filters,
                label: "处理结果",
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                "onUpdate:modelValue": selectFilter
              }, null, 8, ["model-value"])
            ]))
          : _createCommentVNode$1("", true)
      ]),
      (!__props.canManage)
        ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
            key: 0,
            type: "info",
            variant: "tonal",
            density: "compact"
          }, {
            default: _withCtx$1(() => [...(_cache[2] || (_cache[2] = [
              _createTextVNode$1("需要管理员权限查看铺种记录。", -1)
            ]))]),
            _: 1
          }))
        : _createCommentVNode$1("", true),
      (task.value.task_id)
        ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 1 }, [
            _createElementVNode$1("div", _hoisted_5$1, [
              _createVNode$1(_component_VChip, {
                size: "small",
                variant: "tonal",
                color: color(task.value.status)
              }, {
                default: _withCtx$1(() => [
                  _createTextVNode$1("执行 · " + _toDisplayString$1(label(task.value.status)), 1)
                ]),
                _: 1
              }, 8, ["color"]),
              _createElementVNode$1("span", null, "扫描 " + _toDisplayString$1(task.value.scanned || 0) + " · 命中 " + _toDisplayString$1(task.value.matched || 0), 1),
              (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(metrics.value, (metric) => {
                return (_openBlock$1(), _createBlock$1(_component_VChip, {
                  key: metric.key,
                  size: "small",
                  variant: "tonal",
                  color: metric.color
                }, {
                  default: _withCtx$1(() => [
                    _createTextVNode$1(_toDisplayString$1(metric.title) + " " + _toDisplayString$1(counts.value[metric.key] || 0), 1)
                  ]),
                  _: 2
                }, 1032, ["color"]))
              }), 128))
            ]),
            (task.value.message || task.value.phase || task.value.resumed)
              ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_6$1, _toDisplayString$1([task.value.message || task.value.phase, task.value.resumed ? '从上次断点继续' : ''].filter(Boolean).join(' · ')), 1))
              : _createCommentVNode$1("", true),
            (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(items.value, (item) => {
              return (_openBlock$1(), _createElementBlock$1("div", {
                key: `${props.pluginId}:${selected.value}:${item.recorded_at}:${item.provider}:${item.source_downloader}:${item.source_hash}:${item.site}:${item.downloader}:${item.target_hash}`,
                class: "dm-reseed-entry"
              }, [
                _createVNode$1(_sfc_main$4, {
                  time: _unref$1(dateText)(item.recorded_at || task.value.created_at),
                  name: item.source_name || '旧记录未保存名称',
                  subtitle: [item.site || '本轮任务', item.message].filter(Boolean).join(' · '),
                  status: label(item.state),
                  color: color(item.state)
                }, {
                  default: _withCtx$1(() => [
                    _createElementVNode$1("dl", _hoisted_7$1, [
                      _cache[3] || (_cache[3] = _createElementVNode$1("dt", null, "来源", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.provider === 'pieces' ? 'Pieces 补缺' : 'IYUU') + " · " + _toDisplayString$1(item.source_downloader || '未记录源下载器'), 1),
                      _cache[4] || (_cache[4] = _createElementVNode$1("dt", null, "目标", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.site || '未记录站点') + " · " + _toDisplayString$1(item.downloader || '未记录目标下载器'), 1),
                      _cache[5] || (_cache[5] = _createElementVNode$1("dt", null, "处理阶段", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(stages[item.stage] || item.stage || '旧记录未保存阶段'), 1),
                      _cache[6] || (_cache[6] = _createElementVNode$1("dt", null, "处理结果", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.message || '—'), 1),
                      _cache[7] || (_cache[7] = _createElementVNode$1("dt", null, "源种 hash", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.source_hash || '未记录'), 1),
                      _cache[8] || (_cache[8] = _createElementVNode$1("dt", null, "目标 hash", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.target_hash || '未记录'), 1)
                    ])
                  ]),
                  _: 2
                }, 1032, ["time", "name", "subtitle", "status", "color"])
              ]))
            }), 128)),
            (!_unref$1(history).state.loading && !_unref$1(history).state.error && !items.value.length)
              ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_8$1, [
                  _createVNode$1(_component_VIcon, {
                    icon: "mdi-sprout-outline",
                    size: "40"
                  }),
                  _createElementVNode$1("div", null, _toDisplayString$1(filter.value === 'important' && counts.value.skipped ? '本轮均为跳过记录，可切换结果筛选查看。' : '当前筛选没有铺种记录'), 1)
                ]))
              : _createCommentVNode$1("", true)
          ], 64))
        : (__props.canManage && _unref$1(history).state.data && !_unref$1(history).state.loading && !_unref$1(history).state.error)
          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_9$1, [
              _createVNode$1(_component_VIcon, {
                icon: "mdi-sprout-outline",
                size: "40"
              }),
              _cache[9] || (_cache[9] = _createElementVNode$1("div", null, "暂无铺种记录，任务运行后会显示在这里。", -1))
            ]))
          : _createCommentVNode$1("", true)
    ]),
    _: 1
  }, 8, ["pagination", "onRetry"]))
}
}

};
const ReseedTask = /*#__PURE__*/_export_sfc(_sfc_main$2, [['__scopeId',"data-v-47739032"]]);

const {unref:_unref,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,resolveComponent:_resolveComponent,withCtx:_withCtx,createVNode:_createVNode,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createElementVNode:_createElementVNode,vShow:_vShow,withDirectives:_withDirectives,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,normalizeClass:_normalizeClass} = await importShared('vue');


const _hoisted_1 = { class: "dm-toolbar-actions" };
const _hoisted_2 = { class: "dm-progress-slot" };
const _hoisted_3 = { class: "dm-layout" };
const _hoisted_4 = { class: "dm-side" };
const _hoisted_5 = {
  key: 2,
  class: "dm-state"
};
const _hoisted_6 = {
  key: 3,
  class: "dm-pane dm-overview-pane"
};
const _hoisted_7 = { class: "dm-overview-stat-grid" };
const _hoisted_8 = ["data-tone"];
const _hoisted_9 = { class: "dm-overview-stat-content" };
const _hoisted_10 = { class: "dm-overview-stat-label" };
const _hoisted_11 = { class: "dm-overview-stat-value" };
const _hoisted_12 = { class: "dm-overview-stat-desc" };
const _hoisted_13 = {
  key: 0,
  class: "dm-attention-panel mt-3",
  "aria-label": "需要关注"
};
const _hoisted_14 = { class: "dm-section-heading" };
const _hoisted_15 = { class: "dm-attention-list" };
const _hoisted_16 = { class: "min-w-0" };
const _hoisted_17 = { class: "text-caption text-medium-emphasis dm-break-text" };
const _hoisted_18 = { class: "dm-runtime-grid mt-3" };
const _hoisted_19 = {
  class: "dm-runtime-section",
  "data-runtime-section": "speed-monitor"
};
const _hoisted_20 = { class: "dm-runtime-heading" };
const _hoisted_21 = { class: "dm-runtime-actions" };
const _hoisted_22 = { class: "dm-monitor-summary mt-3" };
const _hoisted_23 = { class: "dm-monitor-metric" };
const _hoisted_24 = { class: "dm-monitor-metric" };
const _hoisted_25 = { class: "dm-monitor-metric" };
const _hoisted_26 = { class: "dm-monitor-metric" };
const _hoisted_27 = { class: "dm-runtime-details" };
const _hoisted_28 = {
  key: 0,
  class: "dm-monitor-baselines"
};
const _hoisted_29 = { class: "dm-monitor-baseline-head" };
const _hoisted_30 = { class: "min-w-0" };
const _hoisted_31 = { class: "text-body-2" };
const _hoisted_32 = { class: "text-caption text-medium-emphasis" };
const _hoisted_33 = { class: "dm-baseline-values" };
const _hoisted_34 = {
  key: 0,
  class: "dm-relative-note"
};
const _hoisted_35 = {
  key: 1,
  class: "dm-monitor-empty"
};
const _hoisted_36 = {
  key: 2,
  class: "dm-disposition"
};
const _hoisted_37 = {
  key: 0,
  class: "text-error dm-break-text"
};
const _hoisted_38 = {
  key: 3,
  class: "dm-monitor-empty"
};
const _hoisted_39 = {
  class: "dm-runtime-section",
  "data-runtime-section": "upload-limit"
};
const _hoisted_40 = { class: "dm-runtime-heading" };
const _hoisted_41 = { class: "dm-runtime-actions" };
const _hoisted_42 = { class: "dm-upload-summary mt-3" };
const _hoisted_43 = { class: "dm-monitor-metric" };
const _hoisted_44 = { class: "dm-monitor-metric" };
const _hoisted_45 = { class: "dm-monitor-metric" };
const _hoisted_46 = { class: "dm-monitor-metric" };
const _hoisted_47 = {
  key: 0,
  class: "dm-upload-usage",
  "aria-label": "下载器上传用量"
};
const _hoisted_48 = { class: "dm-upload-usage-label" };
const _hoisted_49 = { class: "dm-runtime-details" };
const _hoisted_50 = {
  key: 0,
  class: "dm-upload-status-grid"
};
const _hoisted_51 = { class: "dm-upload-status-head" };
const _hoisted_52 = { class: "min-w-0" };
const _hoisted_53 = { class: "text-body-2" };
const _hoisted_54 = { class: "text-caption text-medium-emphasis" };
const _hoisted_55 = { class: "dm-upload-values" };
const _hoisted_56 = {
  key: 0,
  class: "text-caption text-warning mt-2 dm-break-text"
};
const _hoisted_57 = {
  key: 1,
  class: "dm-monitor-empty"
};
const _hoisted_58 = {
  key: 2,
  class: "dm-upload-site-status"
};
const _hoisted_59 = { class: "min-w-0" };
const _hoisted_60 = { class: "text-body-2" };
const _hoisted_61 = { class: "text-caption text-medium-emphasis" };
const _hoisted_62 = { class: "text-caption" };
const _hoisted_63 = { class: "text-caption" };
const _hoisted_64 = { class: "text-caption" };
const _hoisted_65 = {
  key: 3,
  class: "dm-monitor-empty"
};
const _hoisted_66 = { class: "dm-feature-section mt-4" };
const _hoisted_67 = { class: "dm-feature-grid mt-2" };
const _hoisted_68 = ["title"];
const _hoisted_69 = { class: "dm-feature-copy" };
const _hoisted_70 = { class: "dm-feature-head" };
const _hoisted_71 = ["title"];
const _hoisted_72 = {
  key: 4,
  class: "dm-history-host"
};
const _hoisted_73 = {
  key: 5,
  class: "dm-history-host"
};
const _hoisted_74 = {
  key: 6,
  class: "dm-history-host"
};
const _hoisted_75 = { class: "dm-history-toolbar" };
const _hoisted_76 = { class: "dm-history-title" };
const _hoisted_77 = { class: "dm-history-count" };
const _hoisted_78 = { class: "dm-history-tools" };
const _hoisted_79 = {
  key: 0,
  class: "dm-state dm-history-empty"
};
const _hoisted_80 = { key: 1 };
const _hoisted_81 = { class: "dm-history-facts" };
const _hoisted_82 = { class: "text-error" };
const _hoisted_83 = { class: "dm-history-actions" };
const _hoisted_84 = { class: "dm-history-toolbar" };
const _hoisted_85 = { class: "dm-history-title" };
const _hoisted_86 = { class: "dm-history-count" };
const _hoisted_87 = {
  key: 0,
  class: "dm-state dm-history-empty"
};
const _hoisted_88 = { key: 1 };
const _hoisted_89 = { class: "dm-history-facts" };
const _hoisted_90 = { class: "dm-history-actions" };
const _hoisted_91 = {
  key: 9,
  class: "dm-pane"
};
const _hoisted_92 = {
  key: 0,
  class: "dm-diagnostics"
};
const _hoisted_93 = { class: "dm-stat-grid mb-3" };
const _hoisted_94 = { class: "dm-stat" };
const _hoisted_95 = { class: "text-subtitle-2" };
const _hoisted_96 = { class: "dm-stat" };
const _hoisted_97 = { class: "text-subtitle-2" };
const _hoisted_98 = { class: "dm-stat" };
const _hoisted_99 = { class: "text-subtitle-2" };
const _hoisted_100 = { class: "dm-stat" };
const _hoisted_101 = { class: "text-subtitle-2" };
const _hoisted_102 = { class: "text-caption" };
const _hoisted_103 = { class: "dm-diagnostics-panel mb-3" };
const _hoisted_104 = { class: "dm-diagnostics-head" };
const _hoisted_105 = { class: "dm-diagnostics-title" };
const _hoisted_106 = { class: "dm-diagnostics-icon" };
const _hoisted_107 = { class: "dm-diagnostics-score" };
const _hoisted_108 = { key: 0 };
const _hoisted_109 = { class: "dm-diagnostics-grid" };
const _hoisted_110 = { class: "dm-diagnostic-state" };
const _hoisted_111 = { class: "dm-diagnostic-content" };
const _hoisted_112 = ["title"];
const _hoisted_113 = ["title"];
const _hoisted_114 = { class: "dm-diagnostic-note" };
const _hoisted_115 = {
  key: 0,
  class: "text-caption text-medium-emphasis py-2"
};
const _hoisted_116 = { key: 1 };
const _hoisted_117 = {
  key: 1,
  class: "dm-state text-center text-medium-emphasis"
};
const {ref,onMounted,onBeforeUnmount,computed,watch} = await importShared('vue');

const OVERVIEW_REFRESH_INTERVAL_MS = 30_000;

const _sfc_main$1 = {
  __name: 'Page',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'DownloadManagerLocal' },
  sourcePluginId: { type: String, default: 'DownloadManagerLocal' },
  show_switch: { type: Boolean, default: true },
},
  emits: ['close', 'switch', 'layout'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;

const canManage = ref(false);
const permissionError = ref('');
const permissionStatus = ref('loading');


const emit = __emit;
const { wide, toggleWide } = useWindowLayout(emit, '84rem');
const getApi = (path, options = {}) => getPluginApi(props.api, props.pluginId, path, options);
const postApi = (path, payload = {}, options = {}) => postPluginApi(props.api, props.pluginId, path, payload, options);

const activeTab = ref('overview');
const syncPendingOnly = ref(false);
const syncDeletePane = ref(null);
const autoDeletePane = ref(null);
const reseedPane = ref(null);
const activeLoading = computed(() => {
  if (activeTab.value === 'history') return namingHistory.state.loading
  if (activeTab.value === 'archive') return archiveHistory.state.loading
  if (activeTab.value === 'reseed') return Boolean(reseedPane.value?.refreshing)
  if (activeTab.value === 'sync_delete') return Boolean(syncDeletePane.value?.refreshing)
  if (activeTab.value === 'auto_delete') return Boolean(autoDeletePane.value?.refreshing)
  return loading.value
});
const initialLoading = computed(() => loading.value && !(activeTab.value === 'overview' ? overview.value : diagnostics.value));
const overview = ref(null);
const diagnostics = ref(null);
const namingHistory = useHistoryPagination();
const archiveHistory = useHistoryPagination();
const records = computed(() => namingHistory.state.data?.items || []);
const archiveRecords = computed(() => archiveHistory.state.data?.items || []);
const loading = ref(false);
const retrying = ref(false);
const retryingHash = ref('');
const restoringHash = ref('');
const deletingHash = ref('');
const error = ref('');
const actionMsg = ref('');
const actionOk = ref(false);
let overviewRefreshTimer = null;
let overviewRefreshPending = false;

let pageRequestRevision = 0;
let pageDisposed = false;
function beginPageRequest() {
  return { revision: ++pageRequestRevision, pluginId: props.pluginId, tab: activeTab.value }
}
function isCurrentPageRequest(request) {
  return !pageDisposed && request.revision === pageRequestRevision
    && request.pluginId === props.pluginId && request.tab === activeTab.value
}

let pageContextRevision = 0;
function pageActionScope() {
  const revision = pageContextRevision;
  const pluginId = props.pluginId;
  const api = props.api;
  const tab = activeTab.value;
  return () => !pageDisposed && revision === pageContextRevision
    && pluginId === props.pluginId && api === props.api && tab === activeTab.value
}
watch(() => [props.pluginId, props.api, activeTab.value], () => {
  namingHistory.cancel();
  archiveHistory.cancel();
  pageContextRevision++;
  pageRequestRevision++;
  loading.value = false;
  error.value = '';
  actionMsg.value = '';
  retrying.value = false;
  retryingHash.value = '';
  restoringHash.value = '';
  deletingHash.value = '';
}, { flush: 'sync' });
watch(() => [props.pluginId, props.api], () => {
  namingHistory.reset();
  archiveHistory.reset();
  if (activeTab.value === 'history' || activeTab.value === 'archive') void refreshActive();
}, { flush: 'sync' });

const tabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' },
  { key: 'reseed', title: '铺种记录', icon: 'mdi-sprout-outline' },
  { key: 'history', title: '命名历史', icon: 'mdi-history' },
  { key: 'archive', title: '归档记录', icon: 'mdi-archive-outline' },
  { key: 'sync_delete', title: '同步删除', icon: 'mdi-delete-outline' },
  { key: 'auto_delete', title: '自动删除', icon: 'mdi-delete-clock-outline' },
  { key: 'diagnostics', title: '运行诊断', icon: 'mdi-stethoscope' },
];

const historyTab = computed(() => ['history', 'archive', 'reseed', 'sync_delete', 'auto_delete'].includes(activeTab.value));
const diagnosticsCards = computed(() => {
  const items = Array.isArray(diagnostics.value?.checks) ? diagnostics.value.checks : [];
  return items.map(item => ({
    ...item,
    statusText: item.status === 'ok' ? '正常' : item.status === 'warn' ? '关注' : '未启用',
    icon: item.status === 'ok'
      ? 'mdi-check-circle-outline'
      : item.status === 'warn'
        ? 'mdi-alert-circle-outline'
        : 'mdi-minus-circle-outline',
  }))
});
const diagnosticsOkCount = computed(() => diagnosticsCards.value.filter(item => item.status === 'ok').length);
const diagnosticsAttentionCount = computed(() => diagnosticsCards.value.filter(item => item.status === 'warn').length);
const speedMonitor = computed(() => overview.value?.speed_monitor || {});
const speedBaselines = computed(() => speedMonitor.value.baselines || []);
const uploadLimit = computed(() => overview.value?.upload_limit || {});
const uploadLimitDownloaderRows = computed(() => uploadLimit.value.downloaders || []);
const uploadLimitSiteRows = computed(() => uploadLimit.value.sites || []);
const uploadLimitUsage = computed(() => uploadLimitDownloaderRows.value
  .filter(item => Number(item.total_limit_kib) > 0 && Number.isFinite(Number(item.upload_rate_bps)))
  .map(item => {
    const usage = Math.max(0, Number(item.upload_rate_bps)) / (Number(item.total_limit_kib) * 1024) * 100;
    return { id: item.id, rate: item.upload_rate_bps, limit: item.total_limit_kib,
      percent: Math.min(100, usage), text: `${Math.round(usage)}%` }
  }));
const speedMonitorDetailsExpanded = ref(false);
const uploadLimitDetailsExpanded = ref(false);
const speedMonitorStatus = computed(() => {
  const status = speedMonitor.value.service_status;
  return {
    disabled: { label: '未启用', color: 'default' },
    idle: { label: '空闲', color: 'primary' },
    running: { label: '监控中', color: 'success' },
    error: { label: '状态异常', color: 'error' },
  }[status] || { label: '空闲', color: 'primary' }
});
const uploadLimitStatus = computed(() => {
  const status = uploadLimit.value.service_status;
  return {
    disabled: { label: '未启用', color: 'default' },
    starting: { label: '启动中', color: 'info' },
    running: { label: '分配中', color: 'success' },
    degraded: { label: '部分异常', color: 'warning' },
    error: { label: '状态异常', color: 'error' },
  }[status] || { label: '未启用', color: 'default' }
});
const overviewAttentionCount = computed(() => {
  const serviceErrors = speedMonitor.value.service_status === 'error' ? 1 : 0;
  const uploadErrors = Array.isArray(uploadLimit.value.errors) ? uploadLimit.value.errors.length : 0;
  const downloaderErrors = uploadLimitDownloaderRows.value.filter(item => item.error).length;
  const uploadStatusErrors = ['degraded', 'error'].includes(uploadLimit.value.service_status) && uploadErrors + downloaderErrors === 0 ? 1 : 0;
  const additional = (overview.value?.modules || []).filter(item => ['sync_delete', 'auto_delete'].includes(item.key) && item.state === 'error').length;
  return serviceErrors + uploadErrors + downloaderErrors + uploadStatusErrors + additional
});
const overviewPendingCount = computed(() => {
  const archive = overview.value?.archive || {};
  const additional = (overview.value?.modules || []).filter(item => ['sync_delete', 'auto_delete'].includes(item.key)).reduce((count, item) => count + Number(item.pending || 0), 0);
  return Number(archive.active_failed || 0) + Number(archive.near_archive || 0) + Number(speedMonitor.value.pending_alerts || 0) + additional
});
const overviewAttentionItems = computed(() => {
  const archive = overview.value?.archive || {};
  const items = [];
  if (speedMonitor.value.state_error) {
    items.push({ icon: 'mdi-speedometer-slow', color: 'error', title: '速度监控异常', detail: speedMonitor.value.state_error });
  } else if (speedMonitor.value.service_status === 'error') {
    items.push({ icon: 'mdi-speedometer-slow', color: 'error', title: '速度监控异常', detail: '服务返回异常状态，请展开明细查看运行数据' });
  }
  if (speedMonitor.value.pending_alerts) {
    items.push({ icon: 'mdi-alert-circle-outline', color: 'warning', title: '速度告警待处理', detail: `${speedMonitor.value.pending_alerts} 个会话等待处置` });
  }
  if (archive.active_failed) {
    items.push({ icon: 'mdi-auto-fix', color: 'warning', title: '命名失败待处理', detail: `${archive.active_failed} 条记录连续失败`, tab: 'history' });
  }
  if (archive.near_archive) {
    items.push({ icon: 'mdi-archive-alert-outline', color: 'warning', title: '接近归档阈值', detail: `${archive.near_archive} 条记录需要关注`, tab: 'history' });
  }
  for (const runtimeError of uploadLimit.value.errors || []) {
    items.push({ icon: 'mdi-upload-network-outline', color: 'error', title: '上传限速异常', detail: runtimeError });
  }
  for (const downloader of uploadLimitDownloaderRows.value.filter(item => item.error)) {
    items.push({ icon: 'mdi-download-network-outline', color: 'warning', title: `${downloader.id} 状态异常`, detail: downloader.error });
  }
  if (['degraded', 'error'].includes(uploadLimit.value.service_status) && !uploadLimit.value.errors?.length && !uploadLimitDownloaderRows.value.some(item => item.error)) {
    items.push({ icon: 'mdi-upload-network-outline', color: 'error', title: '上传限速异常', detail: '服务返回异常状态，请展开明细查看运行数据' });
  }
  for (const module of overview.value?.modules || []) {
    if (['sync_delete', 'auto_delete'].includes(module.key) && (module.error || module.pending)) {
      items.push({ icon: 'mdi-delete-alert-outline', color: module.error ? 'error' : 'warning', title: `${module.title}需要关注`, detail: module.error || `${module.pending} 项等待复核或处理`, tab: module.key });
    }
  }
  return items
});
const overviewCoreCards = computed(() => {
  const archive = overview.value?.archive || {};
  const uploadErrors = Array.isArray(uploadLimit.value.errors) ? uploadLimit.value.errors.length : 0;
  const downloaderErrors = uploadLimitDownloaderRows.value.filter(item => item.error).length;
  const uploadStatusErrors = ['degraded', 'error'].includes(uploadLimit.value.service_status) && uploadErrors + downloaderErrors === 0 ? 1 : 0;
  return [
    {
      title: '速度监控',
      icon: 'mdi-speedometer',
      color: speedMonitorStatus.value.color,
      tone: ['running', 'error'].includes(speedMonitor.value.service_status) ? speedMonitorStatus.value.color : 'default',
      value: speedMonitorStatus.value.label,
      desc: `会话 ${speedMonitor.value.active_sessions || 0} · 告警 ${speedMonitor.value.pending_alerts || 0}`,
    },
    {
      title: '上传限速',
      icon: 'mdi-upload-network-outline',
      color: uploadLimitStatus.value.color,
      tone: ['running', 'degraded', 'error'].includes(uploadLimit.value.service_status) ? uploadLimitStatus.value.color : 'default',
      value: uploadLimitStatus.value.label,
      desc: `受限 ${uploadLimit.value.managed_torrents || 0} · 宽限 ${uploadLimit.value.grace_torrents || 0}`,
    },
    {
      title: '待关注',
      icon: 'mdi-bell-alert-outline',
      color: overviewPendingCount.value ? 'warning' : 'success',
      tone: overviewPendingCount.value ? 'warning' : 'default',
      value: overviewPendingCount.value,
      desc: `命名 ${Number(archive.active_failed || 0) + Number(archive.near_archive || 0)} · 速度 ${speedMonitor.value.pending_alerts || 0} · 删除 ${(overview.value?.modules || []).filter(item => ['sync_delete', 'auto_delete'].includes(item.key)).reduce((count, item) => count + Number(item.pending || 0), 0)}`,
    },
    {
      title: '异常数量',
      icon: 'mdi-alert-outline',
      color: overviewAttentionCount.value ? 'error' : 'success',
      tone: overviewAttentionCount.value ? 'error' : 'default',
      value: overviewAttentionCount.value,
      desc: overviewAttentionCount.value
        ? `监控异常 ${speedMonitor.value.service_status === 'error' ? 1 : 0} · 限速异常 ${uploadErrors + downloaderErrors + uploadStatusErrors} · 删除异常 ${(overview.value?.modules || []).filter(item => ['sync_delete', 'auto_delete'].includes(item.key) && item.state === 'error').length}`
        : '当前无服务异常',
    },
  ]
});
const overviewFeatureCards = computed(() => {
  const cards = overview.value?.cards || {};
  const archive = overview.value?.archive || {};
  const modules = overview.value?.modules || [];
  const label = key => ({ disabled: '未启用', idle: '待触发', running: '处理中', blocked: '配置未就绪', attention: '有待处理项', error: '状态异常', stopping: '停止中' })[modules.find(item => item.key === key)?.state];
  const module = key => modules.find(item => item.key === key) || {};
  const color = key => ({ disabled: 'default', idle: 'primary', running: 'success', blocked: 'warning', attention: 'warning', error: 'error', stopping: 'warning' })[module(key).state] || 'default';
  return [
    {
      title: '转移做种',
      icon: 'mdi-transfer',
      color: cards.transfer?.active ? 'success' : 'warning',
      value: label('transfer') || (cards.transfer?.active ? '待触发' : '未就绪'),
      desc: `今日 ${cards.transfer?.today_success || 0} · 兜底 ${cards.transfer?.today_fallback || 0} · 累计 ${Math.max(0, (cards.transfer?.success_total || 0) - (cards.transfer?.today_success || 0))}`,
    },
    {
      title: 'IYUU铺种',
      tab: 'reseed',
      icon: 'mdi-seed-plus',
      color: cards.iyuu?.enabled ? 'success' : 'default',
      value: cards.iyuu?.enabled ? '已启用' : '未启用',
      desc: `成功 ${cards.iyuu?.today_success || 0} · 失败 ${cards.iyuu?.today_fail || 0} · 累计 ${Math.max(0, (cards.iyuu?.success_total || 0) - (cards.iyuu?.today_success || 0))}`,
    },
    {
      title: '辅助铺种',
      tab: 'reseed',
      icon: 'mdi-puzzle-plus-outline',
      color: cards.pieces?.enabled ? 'success' : 'default',
      value: cards.pieces?.enabled ? '随 IYUU' : cards.pieces?.configured ? '等待 IYUU' : '未配置',
      desc: `成功 ${cards.pieces?.today_success || 0} · 失败 ${cards.pieces?.today_fail || 0} · 累计 ${Math.max(0, (cards.pieces?.success_total || 0) - (cards.pieces?.today_success || 0))}`,
      hint: '仅统计升级后的 Pieces 补查：成功、失败为今日次数，累计为截至昨日的成功数。成功指已添加并登记校验。',
    },
    {
      title: '命名补刀',
      tab: 'history',
      icon: 'mdi-auto-fix',
      color: archive.archived ? 'warning' : 'primary',
      value: `${archive.active_failed || 0} / ${archive.archived || 0}`,
      desc: `待处理 / 已归档，阈值 ${archive.threshold || 3} 次`,
    },
    {
      title: '做种校验',
      icon: 'mdi-check-circle-outline',
      color: cards.seed?.autostart ? 'success' : 'default',
      value: cards.seed?.autostart ? '自动开始' : '仅校验',
      desc: cards.seed?.skipverify ? '跳过校验' : '按需校验',
    },
    {
      title: '站点标签',
      icon: 'mdi-tag-multiple',
      color: color('tag'),
      value: label('tag') || '待获取',
      desc: `Tracker 映射 ${module('tag').metrics?.['Tracker 映射'] || 0} · 转种、辅种后打标签`,
    },
    {
      title: '同步删除',
      icon: 'mdi-delete-outline',
      color: color('sync_delete'),
      value: label('sync_delete') || '待获取',
      desc: `队列 ${module('sync_delete').metrics?.['队列中或处理未完'] || 0} · 待处理 ${module('sync_delete').pending || 0} · 完成 ${module('sync_delete').metrics?.['已完成'] || 0}`,
      tab: 'sync_delete',
    },
    {
      title: '自动删除',
      icon: 'mdi-delete-clock-outline',
      color: color('auto_delete'),
      value: label('auto_delete') || '待获取',
      desc: `调试 ${overview.value?.auto_delete?.debug_rules || 0} · 正式 ${overview.value?.auto_delete?.delete_rules || 0} · 待处理 ${module('auto_delete').pending || 0}`,
      tab: 'auto_delete',
    },
  ]
});

watch(() => `${speedMonitor.value.service_status}|${speedMonitor.value.state_error || ''}`, value => {
  if (value.startsWith('error|')) speedMonitorDetailsExpanded.value = true;
});
watch(
  () => `${uploadLimit.value.service_status || ''}|${(uploadLimit.value.errors || []).join('|')}|${uploadLimitDownloaderRows.value.filter(item => item.error).map(item => item.id).join('|')}`,
  value => {
    if (value.startsWith('degraded|') || value.startsWith('error|')) uploadLimitDetailsExpanded.value = true;
  },
);

async function loadOverview({ silent = false } = {}) {
  const request = beginPageRequest();
  if (!silent) {
    loading.value = true;
    error.value = '';
  }
  try {
    const requestOptions = { feedback: 'silent' };
    const overviewResp = await getApi('overview', requestOptions);
    if (!isCurrentPageRequest(request)) return
    if (overviewResp?.code && overviewResp.code !== 0 && !overviewResp.cards) {
      throw new Error(overviewResp?.msg || '总览加载失败')
    }
    overview.value = { ...(overviewResp || {}), upload_limit: overviewResp?.upload_limit || {} };
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!isCurrentPageRequest(request)) return
    if (silent) console.error('运行总览自动刷新失败:', e);
    else error.value = e?.message || '总览加载失败';
  } finally {
    if (isCurrentPageRequest(request) && !silent) loading.value = false;
  }
}

function loadHistory(page, scroll = false) {
  return namingHistory.load((index, signal) =>
    getApi(`rename_history?page=${index}&page_size=${HISTORY_PAGE_SIZE}`, { signal, feedback: 'silent' }),
  { page, scroll })
}

function loadArchive(page, scroll = false) {
  return archiveHistory.load((index, signal) =>
    getApi(`rename_archive?page=${index}&page_size=${HISTORY_PAGE_SIZE}`, { signal, feedback: 'silent' }),
  { page, scroll })
}

async function loadDiagnostics() {
  const request = beginPageRequest();
  loading.value = true;
  error.value = '';
  try {
    const resp = await getApi('diagnostics');
    if (!isCurrentPageRequest(request)) return
    if (resp?.code && resp.code !== 0) {
      error.value = resp?.msg || '诊断失败';
      return
    }
    diagnostics.value = resp;
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!isCurrentPageRequest(request)) return
    error.value = e?.message || '诊断失败';
  } finally {
    if (isCurrentPageRequest(request)) loading.value = false;
  }
}

async function selectTab(key, { pendingOnly = false } = {}) {
  stopOverviewAutoRefresh();
  syncPendingOnly.value = pendingOnly;
  activeTab.value = key;
  await refreshActive();
  syncOverviewAutoRefresh();
}

function openSyncReview() {
  void selectTab('sync_delete', { pendingOnly: true });
}

function openOverviewModule(tab) {
  if (tab === 'sync_delete') openSyncReview();
  else if (['auto_delete', 'reseed', 'history'].includes(tab)) void selectTab(tab);
}

async function refreshActive() {
  if (activeTab.value === 'reseed') return reseedPane.value?.refresh()
  if (activeTab.value === 'sync_delete') return syncDeletePane.value?.refresh()
  if (activeTab.value === 'auto_delete') return autoDeletePane.value?.refresh()
  if (activeTab.value === 'overview') return loadOverview()
  if (activeTab.value === 'history') return loadHistory()
  if (activeTab.value === 'archive') return loadArchive()
  return loadDiagnostics()
}

function formatSpeed(value) {
  const speed = Number(value || 0);
  if (!speed) return '未建立'
  if (speed >= 1024 * 1024) return `${(speed / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(speed / 1024).toFixed(1)} KiB/s`
}

function formatUploadRate(value) {
  const rate = Number(value || 0);
  if (rate >= 1024 * 1024) return `${(rate / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(rate / 1024).toFixed(1)} KiB/s`
}

function dispositionLabel(action) {
  return {
    close: '关闭告警', request_delete: '等待删除确认', cancel_delete: '取消删除',
    confirm_delete: '删除成功', delete_failed: '删除失败', recovered: '速度恢复',
    completed: '任务完成', deleted: '任务删除',
  }[action] || action || '暂无处置'
}

function isOverviewVisible() {
  return activeTab.value === 'overview' && document.visibilityState === 'visible'
}

async function refreshVisibleOverview() {
  if (!isOverviewVisible() || overviewRefreshPending || loading.value) return
  overviewRefreshPending = true;
  try {
    await loadOverview({ silent: true });
  } finally {
    overviewRefreshPending = false;
  }
}

function stopOverviewAutoRefresh() {
  if (!overviewRefreshTimer) return
  window.clearInterval(overviewRefreshTimer);
  overviewRefreshTimer = null;
}

function syncOverviewAutoRefresh({ refresh = false } = {}) {
  stopOverviewAutoRefresh();
  if (!isOverviewVisible()) return
  if (refresh) void refreshVisibleOverview();
  overviewRefreshTimer = window.setInterval(refreshVisibleOverview, OVERVIEW_REFRESH_INTERVAL_MS);
}

function handleVisibilityChange() {
  syncOverviewAutoRefresh({ refresh: true });
}

async function doRecovery(hash) {
  const owns = pageActionScope();
  actionMsg.value = '';
  actionOk.value = false;
  try {
    const resp = await postApi('recovery_torrent', { hash });
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '恢复成功' : '恢复失败');
    actionOk.value = resp?.code === 0;
    if (resp?.code === 0) await loadHistory();
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '恢复失败';
  }
}

async function doDelete(hash) {
  const owns = pageActionScope();
  actionMsg.value = '';
  actionOk.value = false;
  try {
    const resp = await postApi('delete_rename_history', { hash });
    if (!owns()) return
    actionOk.value = resp?.code === 0;
    actionMsg.value = resp?.msg || '已删除';
    if (resp?.code === 0) await loadHistory();
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '删除失败';
  }
}

async function doRetryRenames() {
  const owns = pageActionScope();
  actionMsg.value = '';
  actionOk.value = false;
  retrying.value = true;
  try {
    const resp = await postApi('retry_renames', {});
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '补刀完成' : '补刀失败');
    actionOk.value = resp?.code === 0;
    if (resp?.code === 0) await refreshActive();
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionOk.value = false;
    actionMsg.value = e?.message || '补刀失败';
  } finally {
    if (owns()) retrying.value = false;
  }
}

async function doRetryRename(hash) {
  if (!hash || retryingHash.value) return
  const fromArchive = activeTab.value === 'archive';
  const owns = pageActionScope();
  actionMsg.value = '';
  actionOk.value = false;
  retryingHash.value = hash;
  try {
    const resp = await postApi('retry_rename', { hash });
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '补刀完成' : '补刀失败');
    actionOk.value = resp?.code === 0;
    if (resp?.code === 0 && !fromArchive) await loadHistory();
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionOk.value = false;
    actionMsg.value = e?.message || '补刀失败';
  } finally {
    if (fromArchive && owns()) await loadArchive();
    if (owns()) retryingHash.value = '';
  }
}

async function restoreArchive(hash) {
  const owns = pageActionScope();
  actionMsg.value = '';
  actionOk.value = false;
  restoringHash.value = hash;
  try {
    const resp = await postApi('restore_rename_archive', { hash });
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '已恢复' : '恢复失败');
    actionOk.value = resp?.code === 0;
    if (resp?.code === 0) await loadArchive();
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '恢复失败';
  } finally {
    if (owns()) restoringHash.value = '';
  }
}

async function deleteArchive(hash) {
  const owns = pageActionScope();
  actionMsg.value = '';
  actionOk.value = false;
  deletingHash.value = hash;
  try {
    const resp = await postApi('delete_rename_archive', { hash });
    if (!owns()) return
    actionMsg.value = resp?.msg || (resp?.code === 0 ? '已删除' : '删除失败');
    actionOk.value = resp?.code === 0;
    if (resp?.code === 0) await loadArchive();
  } catch (e) {
    if (isApiRequestCancellation(e)) return
    if (!owns()) return
    actionMsg.value = e?.message || '删除失败';
  } finally {
    if (owns()) deletingHash.value = '';
  }
}

onMounted(() => {
  document.addEventListener('visibilitychange', handleVisibilityChange);
  void loadOverview();
  syncOverviewAutoRefresh();
});
onBeforeUnmount(() => {
  pageDisposed = true;
  pageRequestRevision++;
  stopOverviewAutoRefresh();
  document.removeEventListener('visibilitychange', handleVisibilityChange);
});

let permissionsRevision = 0;
let permissionController = null;
async function loadPermissions(refresh = false) {
  const revision = ++permissionsRevision;
  permissionController?.abort();
  const controller = new AbortController();
  permissionController = controller;
  const api = props.api;
  const id = props.pluginId;
  const current = () => !pageDisposed && revision === permissionsRevision && api === props.api && id === props.pluginId;
  canManage.value = false;
  permissionError.value = '';
  permissionStatus.value = 'loading';
  try {
    const value = await getManagementPermission(api, { signal: controller.signal, refresh: refresh === true });
    if (!current()) return
    if (typeof value?.can_manage !== 'boolean') throw new Error('权限接口未返回明确结果')
    canManage.value = value.can_manage;
    permissionStatus.value = value.can_manage ? 'granted' : 'denied';
  } catch (reason) {
    if (!current()) return
    permissionStatus.value = 'error';
    permissionError.value = reason?.name === 'PermissionTimeoutError' ? '权限核验超时，请重新检查。' : isApiRequestCancellation(reason) ? '权限核验被中断，请重新检查。' : '当前登录身份核验失败，请重新检查。';
  } finally {
    if (permissionController === controller) permissionController = null;
  }
}
watch(() => [props.api, props.pluginId], loadPermissions, { immediate: true, flush: 'sync' });
onBeforeUnmount(() => permissionController?.abort());
function handleBack() {
  return syncDeletePane.value?.handleBack?.() === true || autoDeletePane.value?.handleBack?.() === true
}
__expose({ handleBack });

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VToolbar = _resolveComponent("VToolbar");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VListItemTitle = _resolveComponent("VListItemTitle");
  const _component_VListItem = _resolveComponent("VListItem");
  const _component_VList = _resolveComponent("VList");
  const _component_VProgressCircular = _resolveComponent("VProgressCircular");
  const _component_VAvatar = _resolveComponent("VAvatar");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VExpandTransition = _resolveComponent("VExpandTransition");

  return (_openBlock(), _createElementBlock("div", {
    class: _normalizeClass(["dm-page", { 'dm-page--history': historyTab.value, 'dm-page--wide': _unref(wide) }])
  }, [
    (permissionStatus.value === 'denied' || permissionStatus.value === 'error')
      ? (_openBlock(), _createBlock(_component_VAlert, {
          key: 0,
          type: permissionStatus.value === 'error' ? 'warning' : 'info',
          variant: "tonal",
          density: "compact",
          "data-permission-status": permissionStatus.value
        }, {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(permissionStatus.value === 'denied' ? '当前登录身份没有管理权限，页面为只读模式。' : permissionError.value) + " ", 1),
            _createVNode(_component_VBtn, {
              size: "small",
              variant: "text",
              class: "ml-2",
              onClick: _cache[0] || (_cache[0] = $event => (loadPermissions(true)))
            }, {
              default: _withCtx(() => [...(_cache[8] || (_cache[8] = [
                _createTextVNode("重新检查", -1)
              ]))]),
              _: 1
            })
          ]),
          _: 1
        }, 8, ["type", "data-permission-status"]))
      : _createCommentVNode("", true),
    _createVNode(_component_VToolbar, {
      density: "comfortable",
      height: "56",
      class: "dm-toolbar"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VIcon, {
          icon: "mdi-download",
          class: "dm-toolbar-brand ms-3 me-2"
        }),
        _cache[9] || (_cache[9] = _createElementVNode("div", { class: "dm-toolbar-title" }, "下载中心", -1)),
        _createVNode(_component_VSpacer),
        _createElementVNode("div", _hoisted_1, [
          _createVNode(_component_VBtn, {
            class: "dm-width-toggle",
            variant: "text",
            size: "40",
            icon: _unref(wide) ? 'mdi-arrow-collapse-horizontal' : 'mdi-arrow-expand-horizontal',
            title: _unref(wide) ? '标准窗口' : '宽屏窗口',
            "aria-label": _unref(wide) ? '标准窗口' : '宽屏窗口',
            "aria-pressed": _unref(wide),
            onClick: _unref(toggleWide)
          }, null, 8, ["icon", "title", "aria-label", "aria-pressed", "onClick"]),
          _createVNode(_component_VBtn, {
            icon: "mdi-refresh",
            variant: "text",
            size: "40",
            title: "刷新",
            "aria-label": "刷新",
            loading: activeLoading.value,
            onClick: refreshActive
          }, null, 8, ["loading"]),
          (props.show_switch)
            ? (_openBlock(), _createBlock(_component_VBtn, {
                key: 0,
                icon: "mdi-cog-outline",
                variant: "text",
                size: "40",
                title: "设置",
                "aria-label": "设置",
                disabled: !canManage.value,
                onClick: _cache[1] || (_cache[1] = $event => (emit('switch')))
              }, null, 8, ["disabled"]))
            : _createCommentVNode("", true),
          _createVNode(_component_VBtn, {
            icon: "mdi-close",
            variant: "text",
            size: "40",
            title: "关闭",
            "aria-label": "关闭",
            onClick: _cache[2] || (_cache[2] = $event => (emit('close')))
          })
        ])
      ]),
      _: 1
    }),
    _createVNode(_component_VDivider),
    _createElementVNode("div", _hoisted_2, [
      _withDirectives(_createVNode(_component_VProgressLinear, {
        indeterminate: "",
        color: "primary",
        height: "2",
        "aria-label": "正在刷新详情数据"
      }, null, 512), [
        [_vShow, activeLoading.value]
      ])
    ]),
    _createElementVNode("div", _hoisted_3, [
      _createElementVNode("nav", _hoisted_4, [
        _createVNode(_component_VList, {
          density: "compact",
          nav: "",
          class: "dm-side-list py-2"
        }, {
          default: _withCtx(() => [
            (_openBlock(), _createElementBlock(_Fragment, null, _renderList(tabs, (tab) => {
              return _createVNode(_component_VListItem, {
                key: tab.key,
                active: activeTab.value === tab.key,
                color: "primary",
                rounded: "lg",
                class: "dm-side-item",
                onClick: $event => (selectTab(tab.key))
              }, {
                prepend: _withCtx(() => [
                  _createVNode(_component_VIcon, {
                    icon: tab.icon
                  }, null, 8, ["icon"])
                ]),
                default: _withCtx(() => [
                  _createVNode(_component_VListItemTitle, null, {
                    default: _withCtx(() => [
                      _createTextVNode(_toDisplayString(tab.title), 1)
                    ]),
                    _: 2
                  }, 1024)
                ]),
                _: 2
              }, 1032, ["active", "onClick"])
            }), 64))
          ]),
          _: 1
        })
      ]),
      _createElementVNode("main", {
        class: _normalizeClass(["dm-main", { 'dm-main--history': historyTab.value }])
      }, [
        (actionMsg.value)
          ? (_openBlock(), _createBlock(_component_VAlert, {
              key: 0,
              type: actionOk.value ? 'success' : 'error',
              variant: "tonal",
              class: "mb-3",
              closable: "",
              density: "compact",
              "onClick:close": _cache[3] || (_cache[3] = $event => (actionMsg.value = ''))
            }, {
              default: _withCtx(() => [
                _createTextVNode(_toDisplayString(actionMsg.value), 1)
              ]),
              _: 1
            }, 8, ["type"]))
          : _createCommentVNode("", true),
        (error.value)
          ? (_openBlock(), _createBlock(_component_VAlert, {
              key: 1,
              type: "error",
              variant: "tonal",
              class: "mb-3",
              density: "compact"
            }, {
              default: _withCtx(() => [
                _createTextVNode(_toDisplayString(error.value), 1)
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (initialLoading.value)
          ? (_openBlock(), _createElementBlock("div", _hoisted_5, [
              _createVNode(_component_VProgressCircular, {
                indeterminate: "",
                color: "primary"
              })
            ]))
          : (activeTab.value === 'overview')
            ? (_openBlock(), _createElementBlock("section", _hoisted_6, [
                _createElementVNode("div", _hoisted_7, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(overviewCoreCards.value, (card) => {
                    return (_openBlock(), _createElementBlock("div", {
                      key: card.title,
                      class: "dm-overview-stat dm-status-surface",
                      "data-tone": card.tone
                    }, [
                      _createVNode(_component_VAvatar, {
                        variant: "tonal",
                        size: "32",
                        rounded: "lg",
                        class: "dm-neutral-icon"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VIcon, {
                            icon: card.icon,
                            size: "18"
                          }, null, 8, ["icon"])
                        ]),
                        _: 2
                      }, 1024),
                      _createElementVNode("div", _hoisted_9, [
                        _createElementVNode("div", _hoisted_10, _toDisplayString(card.title), 1),
                        _createElementVNode("div", _hoisted_11, _toDisplayString(card.value), 1),
                        _createElementVNode("div", _hoisted_12, _toDisplayString(card.desc), 1)
                      ])
                    ], 8, _hoisted_8))
                  }), 128))
                ]),
                (overviewAttentionItems.value.length)
                  ? (_openBlock(), _createElementBlock("section", _hoisted_13, [
                      _createElementVNode("div", _hoisted_14, [
                        _cache[10] || (_cache[10] = _createElementVNode("div", null, [
                          _createElementVNode("div", { class: "dm-section-title" }, "需要关注")
                        ], -1)),
                        _createVNode(_component_VChip, {
                          color: "warning",
                          size: "small",
                          variant: "tonal"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(overviewAttentionItems.value.length) + " 项", 1)
                          ]),
                          _: 1
                        })
                      ]),
                      _createElementVNode("div", _hoisted_15, [
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(overviewAttentionItems.value, (item) => {
                          return (_openBlock(), _createElementBlock("div", {
                            key: `${item.title}-${item.detail}`,
                            class: "dm-attention-item"
                          }, [
                            _createVNode(_component_VIcon, {
                              icon: item.icon,
                              color: item.color,
                              size: "18"
                            }, null, 8, ["icon", "color"]),
                            _createElementVNode("div", _hoisted_16, [
                              _createElementVNode("strong", null, _toDisplayString(item.title), 1),
                              _createElementVNode("div", _hoisted_17, _toDisplayString(item.detail), 1)
                            ]),
                            (item.tab)
                              ? (_openBlock(), _createBlock(_component_VBtn, {
                                  key: 0,
                                  size: "small",
                                  variant: "text",
                                  color: "primary",
                                  class: "text-none",
                                  onClick: $event => (openOverviewModule(item.tab))
                                }, {
                                  default: _withCtx(() => [...(_cache[11] || (_cache[11] = [
                                    _createTextVNode("查看", -1)
                                  ]))]),
                                  _: 1
                                }, 8, ["onClick"]))
                              : _createCommentVNode("", true)
                          ]))
                        }), 128))
                      ])
                    ]))
                  : _createCommentVNode("", true),
                _createElementVNode("div", _hoisted_18, [
                  _createElementVNode("section", _hoisted_19, [
                    _createElementVNode("div", _hoisted_20, [
                      _cache[12] || (_cache[12] = _createElementVNode("div", null, [
                        _createElementVNode("div", { class: "dm-runtime-title" }, "速度监控")
                      ], -1)),
                      _createElementVNode("div", _hoisted_21, [
                        _createVNode(_component_VChip, {
                          size: "small",
                          color: speedMonitorStatus.value.color,
                          variant: "tonal"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(speedMonitorStatus.value.label), 1)
                          ]),
                          _: 1
                        }, 8, ["color"]),
                        _createVNode(_component_VBtn, {
                          variant: "text",
                          size: "small",
                          class: "text-none",
                          "append-icon": speedMonitorDetailsExpanded.value ? 'mdi-chevron-up' : 'mdi-chevron-down',
                          onClick: _cache[4] || (_cache[4] = $event => (speedMonitorDetailsExpanded.value = !speedMonitorDetailsExpanded.value))
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(speedMonitorDetailsExpanded.value ? '收起明细' : '展开明细'), 1)
                          ]),
                          _: 1
                        }, 8, ["append-icon"])
                      ])
                    ]),
                    _createElementVNode("div", _hoisted_22, [
                      _createElementVNode("div", _hoisted_23, [
                        _cache[13] || (_cache[13] = _createElementVNode("span", null, "服务", -1)),
                        _createElementVNode("strong", null, _toDisplayString(speedMonitorStatus.value.label), 1)
                      ]),
                      _createElementVNode("div", _hoisted_24, [
                        _cache[14] || (_cache[14] = _createElementVNode("span", null, "选中下载器", -1)),
                        _createElementVNode("strong", null, _toDisplayString(speedMonitor.value.selected_downloaders?.length || 0), 1)
                      ]),
                      _createElementVNode("div", _hoisted_25, [
                        _cache[15] || (_cache[15] = _createElementVNode("span", null, "活跃会话", -1)),
                        _createElementVNode("strong", null, _toDisplayString(speedMonitor.value.active_sessions || 0), 1)
                      ]),
                      _createElementVNode("div", _hoisted_26, [
                        _cache[16] || (_cache[16] = _createElementVNode("span", null, "待处理告警", -1)),
                        _createElementVNode("strong", null, _toDisplayString(speedMonitor.value.pending_alerts || 0), 1)
                      ])
                    ]),
                    (speedMonitor.value.state_error)
                      ? (_openBlock(), _createBlock(_component_VAlert, {
                          key: 0,
                          type: "error",
                          variant: "tonal",
                          density: "compact",
                          class: "mt-3"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(speedMonitor.value.state_error), 1)
                          ]),
                          _: 1
                        }))
                      : _createCommentVNode("", true),
                    _createVNode(_component_VExpandTransition, null, {
                      default: _withCtx(() => [
                        _withDirectives(_createElementVNode("div", _hoisted_27, [
                          _cache[20] || (_cache[20] = _createElementVNode("div", { class: "dm-runtime-subtitle" }, "下载器基准", -1)),
                          (speedBaselines.value.length)
                            ? (_openBlock(), _createElementBlock("div", _hoisted_28, [
                                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(speedBaselines.value, (item) => {
                                  return (_openBlock(), _createElementBlock("div", {
                                    key: item.downloader_id,
                                    class: "dm-monitor-baseline"
                                  }, [
                                    _createElementVNode("div", _hoisted_29, [
                                      _createElementVNode("div", _hoisted_30, [
                                        _createElementVNode("strong", _hoisted_31, _toDisplayString(item.downloader_id), 1),
                                        _createElementVNode("div", _hoisted_32, _toDisplayString(item.status === 'trusted' ? '可信基准' : '校准中') + " · " + _toDisplayString(item.sample_count) + "/" + _toDisplayString(item.min_samples) + " 样本", 1)
                                      ]),
                                      _createVNode(_component_VChip, {
                                        size: "x-small",
                                        color: item.status === 'trusted' ? 'success' : 'warning',
                                        variant: "tonal"
                                      }, {
                                        default: _withCtx(() => [
                                          _createTextVNode(_toDisplayString(item.status === 'trusted' ? '可信' : '校准中'), 1)
                                        ]),
                                        _: 2
                                      }, 1032, ["color"])
                                    ]),
                                    _createElementVNode("div", _hoisted_33, [
                                      _createElementVNode("span", null, [
                                        _cache[17] || (_cache[17] = _createTextVNode("当前参考 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(formatSpeed(item.reference_speed_bps)), 1)
                                      ]),
                                      _createElementVNode("span", null, [
                                        _cache[18] || (_cache[18] = _createTextVNode("可信 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(formatSpeed(item.trusted_speed_bps)), 1)
                                      ]),
                                      _createElementVNode("span", null, [
                                        _cache[19] || (_cache[19] = _createTextVNode("临时 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(formatSpeed(item.provisional_speed_bps)), 1)
                                      ])
                                    ]),
                                    (item.relative_only)
                                      ? (_openBlock(), _createElementBlock("div", _hoisted_34, "相对基准：未配置绝对保护下限"))
                                      : _createCommentVNode("", true)
                                  ]))
                                }), 128))
                              ]))
                            : (_openBlock(), _createElementBlock("div", _hoisted_35, "尚无下载器基准数据")),
                          _cache[21] || (_cache[21] = _createElementVNode("div", { class: "dm-runtime-subtitle mt-4" }, "最近处置", -1)),
                          (speedMonitor.value.last_disposition)
                            ? (_openBlock(), _createElementBlock("div", _hoisted_36, [
                                _createElementVNode("strong", null, _toDisplayString(dispositionLabel(speedMonitor.value.last_disposition.action)), 1),
                                _createElementVNode("span", null, _toDisplayString(speedMonitor.value.last_disposition.downloader_id) + " · " + _toDisplayString(speedMonitor.value.last_disposition.name || speedMonitor.value.last_disposition.torrent_hash), 1),
                                (speedMonitor.value.last_disposition.error)
                                  ? (_openBlock(), _createElementBlock("span", _hoisted_37, _toDisplayString(speedMonitor.value.last_disposition.error), 1))
                                  : _createCommentVNode("", true)
                              ]))
                            : (_openBlock(), _createElementBlock("div", _hoisted_38, "暂无告警处置记录"))
                        ], 512), [
                          [_vShow, speedMonitorDetailsExpanded.value]
                        ])
                      ]),
                      _: 1
                    })
                  ]),
                  _createElementVNode("section", _hoisted_39, [
                    _createElementVNode("div", _hoisted_40, [
                      _cache[22] || (_cache[22] = _createElementVNode("div", null, [
                        _createElementVNode("div", { class: "dm-runtime-title" }, "上传限速")
                      ], -1)),
                      _createElementVNode("div", _hoisted_41, [
                        _createVNode(_component_VChip, {
                          size: "small",
                          color: uploadLimitStatus.value.color,
                          variant: "tonal"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(uploadLimitStatus.value.label), 1)
                          ]),
                          _: 1
                        }, 8, ["color"]),
                        _createVNode(_component_VBtn, {
                          variant: "text",
                          size: "small",
                          class: "text-none",
                          "append-icon": uploadLimitDetailsExpanded.value ? 'mdi-chevron-up' : 'mdi-chevron-down',
                          onClick: _cache[5] || (_cache[5] = $event => (uploadLimitDetailsExpanded.value = !uploadLimitDetailsExpanded.value))
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(uploadLimitDetailsExpanded.value ? '收起明细' : '展开明细'), 1)
                          ]),
                          _: 1
                        }, 8, ["append-icon"])
                      ])
                    ]),
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(uploadLimit.value.errors || [], (runtimeError) => {
                      return (_openBlock(), _createBlock(_component_VAlert, {
                        key: runtimeError,
                        type: "warning",
                        variant: "tonal",
                        density: "compact",
                        class: "mt-3"
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode(_toDisplayString(runtimeError), 1)
                        ]),
                        _: 2
                      }, 1024))
                    }), 128)),
                    _createElementVNode("div", _hoisted_42, [
                      _createElementVNode("div", _hoisted_43, [
                        _cache[23] || (_cache[23] = _createElementVNode("span", null, "服务", -1)),
                        _createElementVNode("strong", null, _toDisplayString(uploadLimitStatus.value.label), 1)
                      ]),
                      _createElementVNode("div", _hoisted_44, [
                        _cache[24] || (_cache[24] = _createElementVNode("span", null, "实时速率", -1)),
                        _createElementVNode("strong", null, _toDisplayString(formatUploadRate(uploadLimit.value.upload_rate_bps)), 1)
                      ]),
                      _createElementVNode("div", _hoisted_45, [
                        _cache[25] || (_cache[25] = _createElementVNode("span", null, "受限任务", -1)),
                        _createElementVNode("strong", null, _toDisplayString(uploadLimit.value.managed_torrents || 0), 1)
                      ]),
                      _createElementVNode("div", _hoisted_46, [
                        _cache[26] || (_cache[26] = _createElementVNode("span", null, "宽限任务", -1)),
                        _createElementVNode("strong", null, _toDisplayString(uploadLimit.value.grace_torrents || 0), 1)
                      ])
                    ]),
                    (uploadLimitUsage.value.length)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_47, [
                          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(uploadLimitUsage.value, (item) => {
                            return (_openBlock(), _createElementBlock("div", {
                              key: item.id,
                              class: "dm-upload-usage-row"
                            }, [
                              _createElementVNode("div", _hoisted_48, [
                                _createElementVNode("span", null, _toDisplayString(item.id), 1),
                                _createElementVNode("span", null, _toDisplayString(formatUploadRate(item.rate)) + " / " + _toDisplayString(item.limit) + " KiB/s · " + _toDisplayString(item.text), 1)
                              ]),
                              _createVNode(_component_VProgressLinear, {
                                "model-value": item.percent,
                                height: "6",
                                rounded: "",
                                color: "primary",
                                "aria-label": item.id + '实时上传占全局上限'
                              }, null, 8, ["model-value", "aria-label"])
                            ]))
                          }), 128))
                        ]))
                      : _createCommentVNode("", true),
                    _createVNode(_component_VExpandTransition, null, {
                      default: _withCtx(() => [
                        _withDirectives(_createElementVNode("div", _hoisted_49, [
                          _cache[33] || (_cache[33] = _createElementVNode("div", { class: "dm-runtime-subtitle" }, "下载器状态", -1)),
                          (uploadLimitDownloaderRows.value.length)
                            ? (_openBlock(), _createElementBlock("div", _hoisted_50, [
                                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(uploadLimitDownloaderRows.value, (item) => {
                                  return (_openBlock(), _createElementBlock("div", {
                                    key: item.id,
                                    class: "dm-upload-status-card"
                                  }, [
                                    _createElementVNode("div", _hoisted_51, [
                                      _createElementVNode("div", _hoisted_52, [
                                        _createElementVNode("strong", _hoisted_53, _toDisplayString(item.id), 1),
                                        _createElementVNode("div", _hoisted_54, _toDisplayString(item.type === 'transmission' ? 'Transmission' : 'qBittorrent'), 1)
                                      ]),
                                      _createVNode(_component_VChip, {
                                        size: "x-small",
                                        color: item.error ? 'warning' : 'success',
                                        variant: "tonal"
                                      }, {
                                        default: _withCtx(() => [
                                          _createTextVNode(_toDisplayString(item.error ? '异常' : '正常'), 1)
                                        ]),
                                        _: 2
                                      }, 1032, ["color"])
                                    ]),
                                    _createElementVNode("div", _hoisted_55, [
                                      _createElementVNode("span", null, [
                                        _cache[27] || (_cache[27] = _createTextVNode("实时 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(formatUploadRate(item.upload_rate_bps)), 1)
                                      ]),
                                      _createElementVNode("span", null, [
                                        _createTextVNode(_toDisplayString(item.type === 'transmission' ? 'Session 全局上限' : 'QB 全局上限') + " ", 1),
                                        _createElementVNode("strong", null, _toDisplayString(item.total_limit_kib) + " KiB/s", 1)
                                      ]),
                                      _createElementVNode("span", null, [
                                        _cache[28] || (_cache[28] = _createTextVNode("受限任务 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(item.managed_torrents || 0), 1)
                                      ]),
                                      _createElementVNode("span", null, [
                                        _cache[29] || (_cache[29] = _createTextVNode("宽限任务 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(item.grace_torrents || 0), 1)
                                      ])
                                    ]),
                                    (item.error)
                                      ? (_openBlock(), _createElementBlock("div", _hoisted_56, _toDisplayString(item.error), 1))
                                      : _createCommentVNode("", true)
                                  ]))
                                }), 128))
                              ]))
                            : (_openBlock(), _createElementBlock("div", _hoisted_57, "当前没有启用的限速下载器")),
                          _cache[34] || (_cache[34] = _createElementVNode("div", { class: "dm-runtime-subtitle mt-4" }, "受限站点", -1)),
                          (uploadLimitSiteRows.value.length)
                            ? (_openBlock(), _createElementBlock("div", _hoisted_58, [
                                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(uploadLimitSiteRows.value, (item) => {
                                  return (_openBlock(), _createElementBlock("div", {
                                    key: item.key,
                                    class: "dm-upload-site-status-row"
                                  }, [
                                    _createElementVNode("div", _hoisted_59, [
                                      _createElementVNode("strong", _hoisted_60, _toDisplayString(item.name), 1),
                                      _createElementVNode("div", _hoisted_61, _toDisplayString(item.torrent_count) + " 个任务 · " + _toDisplayString(item.downloaders?.join('、')), 1)
                                    ]),
                                    _createElementVNode("span", _hoisted_62, [
                                      _cache[30] || (_cache[30] = _createTextVNode("实时 ", -1)),
                                      _createElementVNode("strong", null, _toDisplayString(formatUploadRate(item.upload_rate_bps)), 1)
                                    ]),
                                    _createElementVNode("span", _hoisted_63, [
                                      _cache[31] || (_cache[31] = _createTextVNode("站点额度 ", -1)),
                                      _createElementVNode("strong", null, _toDisplayString(item.allocated_kib) + " KiB/s", 1)
                                    ]),
                                    _createElementVNode("span", _hoisted_64, [
                                      _cache[32] || (_cache[32] = _createTextVNode("站点上限 ", -1)),
                                      _createElementVNode("strong", null, _toDisplayString(item.limit_kib) + " KiB/s", 1)
                                    ])
                                  ]))
                                }), 128))
                              ]))
                            : (_openBlock(), _createElementBlock("div", _hoisted_65, "当前没有填写正数上限的受限站点"))
                        ], 512), [
                          [_vShow, uploadLimitDetailsExpanded.value]
                        ])
                      ]),
                      _: 1
                    })
                  ])
                ]),
                _createElementVNode("section", _hoisted_66, [
                  _cache[36] || (_cache[36] = _createElementVNode("div", { class: "dm-section-heading" }, [
                    _createElementVNode("div", null, [
                      _createElementVNode("div", { class: "dm-section-title" }, "功能状态")
                    ])
                  ], -1)),
                  _createElementVNode("div", _hoisted_67, [
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(overviewFeatureCards.value, (card) => {
                      return (_openBlock(), _createElementBlock("div", {
                        key: card.title,
                        title: card.hint,
                        class: "dm-feature-card"
                      }, [
                        _createVNode(_component_VAvatar, {
                          variant: "tonal",
                          size: "30",
                          rounded: "lg",
                          class: "dm-neutral-icon"
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VIcon, {
                              icon: card.icon,
                              size: "17"
                            }, null, 8, ["icon"])
                          ]),
                          _: 2
                        }, 1024),
                        _createElementVNode("div", _hoisted_69, [
                          _createElementVNode("div", _hoisted_70, [
                            _createElementVNode("span", null, _toDisplayString(card.title), 1),
                            _createVNode(_component_VChip, {
                              size: "x-small",
                              variant: "tonal",
                              color: card.color
                            }, {
                              default: _withCtx(() => [
                                _createTextVNode(_toDisplayString(card.value), 1)
                              ]),
                              _: 2
                            }, 1032, ["color"])
                          ]),
                          _createElementVNode("div", {
                            class: "dm-feature-desc",
                            title: card.desc
                          }, _toDisplayString(card.desc), 9, _hoisted_71)
                        ]),
                        (card.tab)
                          ? (_openBlock(), _createBlock(_component_VBtn, {
                              key: 0,
                              size: "small",
                              variant: "text",
                              color: "primary",
                              class: "text-none",
                              "aria-label": '查看' + card.title,
                              onClick: $event => (openOverviewModule(card.tab))
                            }, {
                              default: _withCtx(() => [...(_cache[35] || (_cache[35] = [
                                _createTextVNode("查看", -1)
                              ]))]),
                              _: 1
                            }, 8, ["aria-label", "onClick"]))
                          : _createCommentVNode("", true)
                      ], 8, _hoisted_68))
                    }), 128))
                  ])
                ])
              ]))
            : (activeTab.value === 'reseed')
              ? (_openBlock(), _createElementBlock("section", _hoisted_72, [
                  _createVNode(ReseedTask, {
                    ref_key: "reseedPane",
                    ref: reseedPane,
                    "can-manage": canManage.value,
                    api: props.api,
                    "plugin-id": props.pluginId
                  }, null, 8, ["can-manage", "api", "plugin-id"])
                ]))
              : (activeTab.value === 'sync_delete')
                ? (_openBlock(), _createElementBlock("section", _hoisted_73, [
                    _createVNode(SyncDeletePane, {
                      "can-manage": canManage.value,
                      ref_key: "syncDeletePane",
                      ref: syncDeletePane,
                      api: props.api,
                      "plugin-id": props.pluginId,
                      "initial-pending-only": syncPendingOnly.value,
                      "show-refresh": false
                    }, null, 8, ["can-manage", "api", "plugin-id", "initial-pending-only"])
                  ]))
                : (activeTab.value === 'auto_delete')
                  ? (_openBlock(), _createElementBlock("section", _hoisted_74, [
                      _createVNode(AutoDeletePane, {
                        ref_key: "autoDeletePane",
                        ref: autoDeletePane,
                        "can-manage": canManage.value,
                        api: props.api,
                        "plugin-id": props.pluginId,
                        mode: "history",
                        "show-refresh": false
                      }, null, 8, ["can-manage", "api", "plugin-id"])
                    ]))
                  : (activeTab.value === 'history')
                    ? (_openBlock(), _createBlock(_sfc_main$3, {
                        key: 7,
                        pagination: _unref(namingHistory).state,
                        label: "命名历史",
                        onPage: _cache[6] || (_cache[6] = $event => (loadHistory($event, true))),
                        onRetry: _unref(namingHistory).retry
                      }, {
                        default: _withCtx(() => [
                          _createElementVNode("div", _hoisted_75, [
                            _createElementVNode("h3", _hoisted_76, [
                              _cache[37] || (_cache[37] = _createTextVNode("命名历史", -1)),
                              _createElementVNode("span", _hoisted_77, "共 " + _toDisplayString(_unref(namingHistory).state.total) + " 条", 1)
                            ]),
                            _createElementVNode("div", _hoisted_78, [
                              _createVNode(_component_VBtn, {
                                disabled: !canManage.value,
                                variant: "tonal",
                                size: "small",
                                "prepend-icon": "mdi-auto-fix",
                                class: "text-none",
                                onClick: doRetryRenames,
                                loading: retrying.value
                              }, {
                                default: _withCtx(() => [...(_cache[38] || (_cache[38] = [
                                  _createTextVNode("补刀", -1)
                                ]))]),
                                _: 1
                              }, 8, ["disabled", "loading"])
                            ])
                          ]),
                          (_unref(namingHistory).state.data && records.value.length === 0)
                            ? (_openBlock(), _createElementBlock("div", _hoisted_79, [
                                _createVNode(_component_VIcon, {
                                  icon: "mdi-history",
                                  size: "48",
                                  color: "grey-lighten-1",
                                  class: "mb-2"
                                }),
                                _cache[39] || (_cache[39] = _createElementVNode("div", null, "暂无命名记录", -1))
                              ]))
                            : (_openBlock(), _createElementBlock("div", _hoisted_80, [
                                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(records.value, (r) => {
                                  return (_openBlock(), _createBlock(_sfc_main$4, {
                                    key: props.pluginId + ':' + r.hash,
                                    time: _unref(formatHistoryTime)(r.time),
                                    name: r.after_name || r.original_name || r.hash,
                                    status: r.success ? '成功' : '失败',
                                    color: r.success ? 'success' : 'error'
                                  }, {
                                    default: _withCtx(() => [
                                      _createElementVNode("dl", _hoisted_81, [
                                        _cache[41] || (_cache[41] = _createElementVNode("dt", null, "原始名称", -1)),
                                        _createElementVNode("dd", null, _toDisplayString(r.original_name || '—'), 1),
                                        _cache[42] || (_cache[42] = _createElementVNode("dt", null, "命名后", -1)),
                                        _createElementVNode("dd", null, _toDisplayString(r.after_name || '—'), 1),
                                        (!r.success && r.reason)
                                          ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                                              _cache[40] || (_cache[40] = _createElementVNode("dt", null, "原因", -1)),
                                              _createElementVNode("dd", _hoisted_82, _toDisplayString(r.reason), 1)
                                            ], 64))
                                          : _createCommentVNode("", true)
                                      ]),
                                      _createElementVNode("div", _hoisted_83, [
                                        _createVNode(_component_VBtn, {
                                          disabled: !canManage.value,
                                          size: "small",
                                          variant: "tonal",
                                          color: "primary",
                                          "prepend-icon": "mdi-auto-fix",
                                          onClick: $event => (doRetryRename(r.hash)),
                                          loading: retryingHash.value === r.hash
                                        }, {
                                          default: _withCtx(() => [...(_cache[43] || (_cache[43] = [
                                            _createTextVNode("补刀", -1)
                                          ]))]),
                                          _: 1
                                        }, 8, ["disabled", "onClick", "loading"]),
                                        (r.success)
                                          ? (_openBlock(), _createBlock(_component_VBtn, {
                                              key: 0,
                                              disabled: !canManage.value,
                                              size: "small",
                                              variant: "tonal",
                                              color: "warning",
                                              "prepend-icon": "mdi-undo",
                                              onClick: $event => (doRecovery(r.hash))
                                            }, {
                                              default: _withCtx(() => [...(_cache[44] || (_cache[44] = [
                                                _createTextVNode("恢复", -1)
                                              ]))]),
                                              _: 1
                                            }, 8, ["disabled", "onClick"]))
                                          : _createCommentVNode("", true),
                                        _createVNode(_component_VBtn, {
                                          disabled: !canManage.value,
                                          size: "small",
                                          variant: "text",
                                          color: "error",
                                          "prepend-icon": "mdi-delete-outline",
                                          onClick: $event => (doDelete(r.hash))
                                        }, {
                                          default: _withCtx(() => [...(_cache[45] || (_cache[45] = [
                                            _createTextVNode("删除", -1)
                                          ]))]),
                                          _: 1
                                        }, 8, ["disabled", "onClick"])
                                      ])
                                    ]),
                                    _: 2
                                  }, 1032, ["time", "name", "status", "color"]))
                                }), 128))
                              ]))
                        ]),
                        _: 1
                      }, 8, ["pagination", "onRetry"]))
                    : (activeTab.value === 'archive')
                      ? (_openBlock(), _createBlock(_sfc_main$3, {
                          key: 8,
                          pagination: _unref(archiveHistory).state,
                          label: "归档记录",
                          onPage: _cache[7] || (_cache[7] = $event => (loadArchive($event, true))),
                          onRetry: _unref(archiveHistory).retry
                        }, {
                          default: _withCtx(() => [
                            _createElementVNode("div", _hoisted_84, [
                              _createElementVNode("h3", _hoisted_85, [
                                _cache[46] || (_cache[46] = _createTextVNode("归档记录", -1)),
                                _createElementVNode("span", _hoisted_86, "共 " + _toDisplayString(_unref(archiveHistory).state.total) + " 条", 1)
                              ])
                            ]),
                            (_unref(archiveHistory).state.data && archiveRecords.value.length === 0)
                              ? (_openBlock(), _createElementBlock("div", _hoisted_87, [
                                  _createVNode(_component_VIcon, {
                                    icon: "mdi-archive-outline",
                                    size: "48",
                                    color: "grey-lighten-1",
                                    class: "mb-2"
                                  }),
                                  _cache[47] || (_cache[47] = _createElementVNode("div", null, "暂无归档记录", -1))
                                ]))
                              : (_openBlock(), _createElementBlock("div", _hoisted_88, [
                                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(archiveRecords.value, (r) => {
                                    return (_openBlock(), _createBlock(_sfc_main$4, {
                                      key: props.pluginId + ':' + r.hash,
                                      time: _unref(formatHistoryTime)(r.archived_at || r.last_failed_at),
                                      name: r.name || r.hash,
                                      status: r.category_label || r.category,
                                      color: "warning"
                                    }, {
                                      default: _withCtx(() => [
                                        _createElementVNode("dl", _hoisted_89, [
                                          _cache[48] || (_cache[48] = _createElementVNode("dt", null, "失败次数", -1)),
                                          _createElementVNode("dd", null, _toDisplayString(r.fail_count || 0), 1),
                                          _cache[49] || (_cache[49] = _createElementVNode("dt", null, "归档原因", -1)),
                                          _createElementVNode("dd", null, _toDisplayString(r.archive_reason || r.reason || '—'), 1)
                                        ]),
                                        _createElementVNode("div", _hoisted_90, [
                                          _createVNode(_component_VBtn, {
                                            size: "small",
                                            variant: "tonal",
                                            color: "primary",
                                            "prepend-icon": "mdi-auto-fix",
                                            onClick: $event => (doRetryRename(r.hash)),
                                            loading: retryingHash.value === r.hash,
                                            disabled: !canManage.value || !!retryingHash.value || restoringHash.value === r.hash || deletingHash.value === r.hash
                                          }, {
                                            default: _withCtx(() => [...(_cache[50] || (_cache[50] = [
                                              _createTextVNode("补刀", -1)
                                            ]))]),
                                            _: 1
                                          }, 8, ["onClick", "loading", "disabled"]),
                                          _createVNode(_component_VBtn, {
                                            size: "small",
                                            variant: "tonal",
                                            color: "primary",
                                            "prepend-icon": "mdi-archive-arrow-up-outline",
                                            onClick: $event => (restoreArchive(r.hash)),
                                            loading: restoringHash.value === r.hash,
                                            disabled: !canManage.value || retryingHash.value === r.hash
                                          }, {
                                            default: _withCtx(() => [...(_cache[51] || (_cache[51] = [
                                              _createTextVNode("恢复", -1)
                                            ]))]),
                                            _: 1
                                          }, 8, ["onClick", "loading", "disabled"]),
                                          _createVNode(_component_VBtn, {
                                            size: "small",
                                            variant: "text",
                                            color: "error",
                                            "prepend-icon": "mdi-delete-outline",
                                            onClick: $event => (deleteArchive(r.hash)),
                                            loading: deletingHash.value === r.hash,
                                            disabled: !canManage.value || retryingHash.value === r.hash
                                          }, {
                                            default: _withCtx(() => [...(_cache[52] || (_cache[52] = [
                                              _createTextVNode("删除", -1)
                                            ]))]),
                                            _: 1
                                          }, 8, ["onClick", "loading", "disabled"])
                                        ])
                                      ]),
                                      _: 2
                                    }, 1032, ["time", "name", "status"]))
                                  }), 128))
                                ]))
                          ]),
                          _: 1
                        }, 8, ["pagination", "onRetry"]))
                      : (_openBlock(), _createElementBlock("section", _hoisted_91, [
                          (diagnostics.value)
                            ? (_openBlock(), _createElementBlock("div", _hoisted_92, [
                                _createElementVNode("div", _hoisted_93, [
                                  _createElementVNode("div", _hoisted_94, [
                                    _cache[53] || (_cache[53] = _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, "版本", -1)),
                                    _createElementVNode("div", _hoisted_95, _toDisplayString(diagnostics.value?.plugin?.version), 1)
                                  ]),
                                  _createElementVNode("div", _hoisted_96, [
                                    _cache[54] || (_cache[54] = _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, "源下载器", -1)),
                                    _createElementVNode("div", _hoisted_97, _toDisplayString(diagnostics.value?.downloaders?.from?.name || '未配置'), 1),
                                    (diagnostics.value?.downloaders?.from?.message)
                                      ? (_openBlock(), _createBlock(_component_VChip, {
                                          key: 0,
                                          size: "x-small",
                                          class: "dm-diagnostic-chip mt-1",
                                          title: diagnostics.value.downloaders.from.message,
                                          color: diagnostics.value?.downloaders?.from?.available ? 'success' : 'warning',
                                          variant: "tonal"
                                        }, {
                                          default: _withCtx(() => [
                                            _createTextVNode(_toDisplayString(diagnostics.value.downloaders.from.message), 1)
                                          ]),
                                          _: 1
                                        }, 8, ["title", "color"]))
                                      : _createCommentVNode("", true)
                                  ]),
                                  _createElementVNode("div", _hoisted_98, [
                                    _cache[55] || (_cache[55] = _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, "目标下载器", -1)),
                                    _createElementVNode("div", _hoisted_99, _toDisplayString(diagnostics.value?.downloaders?.to?.name || '未配置'), 1),
                                    (diagnostics.value?.downloaders?.to?.message)
                                      ? (_openBlock(), _createBlock(_component_VChip, {
                                          key: 0,
                                          size: "x-small",
                                          class: "dm-diagnostic-chip mt-1",
                                          title: diagnostics.value.downloaders.to.message,
                                          color: diagnostics.value?.downloaders?.to?.available ? 'success' : 'warning',
                                          variant: "tonal"
                                        }, {
                                          default: _withCtx(() => [
                                            _createTextVNode(_toDisplayString(diagnostics.value.downloaders.to.message), 1)
                                          ]),
                                          _: 1
                                        }, 8, ["title", "color"]))
                                      : _createCommentVNode("", true)
                                  ]),
                                  _createElementVNode("div", _hoisted_100, [
                                    _cache[56] || (_cache[56] = _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, "补刀归档", -1)),
                                    _createElementVNode("div", _hoisted_101, _toDisplayString(diagnostics.value?.rename_archive?.archived || 0) + " 条", 1),
                                    _createElementVNode("div", _hoisted_102, "连续失败 " + _toDisplayString(diagnostics.value?.rename_archive?.active_failed || 0) + " · 阈值 " + _toDisplayString(diagnostics.value?.rename_archive?.threshold || 3), 1)
                                  ])
                                ]),
                                _createElementVNode("div", _hoisted_103, [
                                  _createElementVNode("div", _hoisted_104, [
                                    _createElementVNode("div", _hoisted_105, [
                                      _createElementVNode("span", _hoisted_106, [
                                        _createVNode(_component_VIcon, {
                                          icon: "mdi-stethoscope",
                                          size: "20"
                                        })
                                      ]),
                                      _cache[57] || (_cache[57] = _createElementVNode("span", null, "运行诊断", -1))
                                    ]),
                                    _createElementVNode("div", _hoisted_107, [
                                      _createElementVNode("strong", null, _toDisplayString(diagnosticsOkCount.value) + " / " + _toDisplayString(diagnosticsCards.value.length), 1),
                                      _cache[58] || (_cache[58] = _createElementVNode("span", null, "正常", -1)),
                                      (diagnosticsAttentionCount.value)
                                        ? (_openBlock(), _createElementBlock("span", _hoisted_108, "· " + _toDisplayString(diagnosticsAttentionCount.value) + " 项关注", 1))
                                        : _createCommentVNode("", true)
                                    ])
                                  ]),
                                  _createElementVNode("div", _hoisted_109, [
                                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(diagnosticsCards.value, (item) => {
                                      return (_openBlock(), _createElementBlock("div", {
                                        key: item.label,
                                        class: _normalizeClass(["dm-diagnostic-card", `dm-diagnostic-card--${item.status || 'off'}`])
                                      }, [
                                        _createElementVNode("div", _hoisted_110, [
                                          _createVNode(_component_VIcon, {
                                            icon: item.icon,
                                            size: "22"
                                          }, null, 8, ["icon"])
                                        ]),
                                        _createElementVNode("div", _hoisted_111, [
                                          _createElementVNode("div", {
                                            class: "dm-diagnostic-name",
                                            title: item.label
                                          }, _toDisplayString(item.label), 9, _hoisted_112),
                                          _createElementVNode("div", {
                                            class: "dm-diagnostic-value",
                                            title: item.detail
                                          }, _toDisplayString(item.detail), 9, _hoisted_113),
                                          _createElementVNode("div", _hoisted_114, _toDisplayString(item.statusText), 1)
                                        ])
                                      ], 2))
                                    }), 128))
                                  ])
                                ]),
                                _createElementVNode("div", null, [
                                  _cache[59] || (_cache[59] = _createElementVNode("div", { class: "text-subtitle-2 mb-2" }, "最近失败", -1)),
                                  (!diagnostics.value?.rename_history?.recent_failures?.length)
                                    ? (_openBlock(), _createElementBlock("div", _hoisted_115, "暂无失败记录"))
                                    : (_openBlock(), _createElementBlock("div", _hoisted_116, [
                                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(diagnostics.value.rename_history.recent_failures, (item) => {
                                          return (_openBlock(), _createBlock(_sfc_main$4, {
                                            key: props.pluginId + ':' + item.hash,
                                            time: _unref(formatHistoryTime)(item.time),
                                            name: item.name || item.hash,
                                            status: "失败",
                                            color: "error"
                                          }, {
                                            default: _withCtx(() => [
                                              _createElementVNode("div", null, "失败原因 · " + _toDisplayString(item.reason || '—'), 1)
                                            ]),
                                            _: 2
                                          }, 1032, ["time", "name"]))
                                        }), 128))
                                      ]))
                                ])
                              ]))
                            : (_openBlock(), _createElementBlock("div", _hoisted_117, [
                                _createVNode(_component_VIcon, {
                                  icon: "mdi-stethoscope",
                                  size: "48",
                                  color: "grey-lighten-1",
                                  class: "mb-2"
                                }),
                                _cache[60] || (_cache[60] = _createElementVNode("div", null, "点击刷新诊断", -1))
                              ]))
                        ]))
      ], 2)
    ])
  ], 2))
}
}

};
const Component = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-a032be5e"]]);

const _sfc_main = createHostEntry(Component, { closeContainer: true });

export { _sfc_main as default };
