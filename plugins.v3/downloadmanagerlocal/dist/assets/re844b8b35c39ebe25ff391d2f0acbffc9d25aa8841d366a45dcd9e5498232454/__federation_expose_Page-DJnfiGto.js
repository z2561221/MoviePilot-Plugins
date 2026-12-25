import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { b as _export_sfc, u as useHistoryPagination, d as _sfc_main$3, e as _sfc_main$4, f as formatHistoryTime, g as getPluginApi, m as moduleOverviewStatus, S as SyncDeletePane, A as AutoDeletePane, i as isApiRequestCancellation, a as getManagementPermission, r as requestTransferSettings, h as requestModuleSettings, j as postPluginApi, c as createHostEntry } from './hostEntry-DNrZMWwa.js';

const {unref:_unref$1,createTextVNode:_createTextVNode$1,resolveComponent:_resolveComponent$1,withCtx:_withCtx$1,openBlock:_openBlock$1,createBlock:_createBlock$1,createCommentVNode:_createCommentVNode$1,createVNode:_createVNode$1,createElementVNode:_createElementVNode$1,renderList:_renderList$1,Fragment:_Fragment$1,createElementBlock:_createElementBlock$1,toDisplayString:_toDisplayString$1,normalizeClass:_normalizeClass$1,normalizeStyle:_normalizeStyle,createSlots:_createSlots} = await importShared('vue');


const _hoisted_1$1 = ["aria-label"];
const _hoisted_2$1 = { class: "dm-reseed-filters" };
const _hoisted_3$1 = {
  class: "dm-reseed-segments",
  role: "group",
  "aria-label": "处理结果"
};
const _hoisted_4$1 = {
  key: 0,
  class: "dm-reseed-reset"
};
const _hoisted_5$1 = ["title"];
const _hoisted_6$1 = ["title"];
const _hoisted_7$1 = { key: 0 };
const _hoisted_8$1 = { class: "dm-history-facts" };
const _hoisted_9$1 = { class: "dm-reseed-message" };
const _hoisted_10$1 = { class: "dm-history-facts" };
const _hoisted_11$1 = { class: "dm-history-facts" };
const _hoisted_12$1 = { class: "dm-history-count" };
const _hoisted_13$1 = {
  key: 0,
  class: "dm-history-empty"
};
const _hoisted_14$1 = {
  key: 1,
  class: "dm-history-empty"
};
const _hoisted_15$1 = { class: "dm-reseed-date" };
const _hoisted_16$1 = { class: "dm-reseed-body" };
const _hoisted_17$1 = { class: "dm-reseed-results" };
const _hoisted_18$1 = ["onClick"];
const _hoisted_19$1 = { class: "dm-reseed-metrics" };
const _hoisted_20$1 = {
  key: 0,
  class: "dm-reseed-note"
};
const _hoisted_21$1 = {
  key: 0,
  class: "dm-reseed-grid dm-reseed-axis"
};
const _hoisted_22$1 = { class: "dm-reseed-grid dm-reseed-line" };
const _hoisted_23$1 = ["aria-expanded", "onClick"];
const _hoisted_24$1 = ["onClick"];
const _hoisted_25$1 = ["aria-label", "onClick"];
const _hoisted_26$1 = {
  key: 1,
  class: "dm-reseed-cell"
};
const _hoisted_27$1 = ["aria-label", "onClick"];
const _hoisted_28$1 = {
  key: 0,
  class: "dm-reseed-mobile-tiers"
};
const _hoisted_29$1 = {
  key: 1,
  class: "dm-reseed-pre"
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
const historyPanel = ref$1(null);
const task = computed$1(() => history.state.data?.task || {});
const items = computed$1(() => history.state.data?.items || []);
const counts = computed$1(() => history.state.data?.counts || {});
const filter = ref$1('failed');
const tier = ref$1('');
const order = ref$1('desc');
const site = ref$1('');
const keyword = ref$1('');
const reason = ref$1('');
const statisticsOpen = ref$1(false);
const expandedReason = ref$1('');
const activeRecord = ref$1('');
const dateText = formatHistoryTime;
const labels = { added: '添加成功', checking: '校验中', verified: '校验完成', seeding: '已做种',
  failed: '添加失败', verification_failed: '校验失败', skipped: '本轮跳过', pending: '待核实',
  queued: '等待执行', running: '运行中', cancelling: '停止中', cancelled: '已停止',
  completed: '已结束', partial: '部分异常', interrupted: '已中断' };
const label = state => labels[state] || '未知状态';
const color = state => ['failed', 'verification_failed'].includes(state) ? 'error'
  : ['pending', 'partial', 'interrupted'].includes(state) ? 'warning'
    : ['added', 'verified', 'seeding', 'completed'].includes(state) ? 'success'
      : ['running', 'checking', 'queued'].includes(state) ? 'info' : 'default';
const stages = { prepare: '提交前检查', fetch: '获取种子', submission: '提交下载器', postprocess: '添加后处理', verification: '做种校验', run: '运行任务' };
const causes = {
  configuration: { title: '配置待修', color: 'error', explanation: '配置或登录凭据需要修正，检查后再试。' },
  transient: { title: '暂时异常', color: 'warning', explanation: '站点或网络暂时无法正常响应，恢复后再试。' },
  compatibility: { title: '适配异常', color: 'warning', explanation: '站点接口或返回内容与当前适配不一致，需要核对适配。' },
  unknown: { title: '原因待核', color: 'warning', explanation: '现有证据还不足以确定原因，需要结合详细说明核对。' },
  not_applicable: { title: '无法匹配', color: 'default', explanation: '这条候选不满足辅种条件，可能已删种或文件不匹配。' },
  already_present: { title: '无需重复', color: 'default', explanation: '目标任务已存在，无需再次添加。' },
  deferred: { title: '本轮暂缓', color: 'default', explanation: '本轮因缓存、限制或调度暂缓处理，后续再核对。' },
  success: { title: '添加成功', color: 'success', explanation: '下载器已接收任务，校验与做种进度见处理结果。' },
};
const progressStates = new Set(['added', 'checking', 'verified', 'seeding', 'pending', 'queued', 'running', 'cancelling']);
const successfulStates = new Set(['added', 'checking', 'verified', 'seeding']);
const causeInfo = item => causes[item.cause_category] || (successfulStates.has(item.state) ? causes.success : causes.unknown);
const resultLabel = item => labels[item.state] ? label(item.state) : causeInfo(item).title;
const resultColor = item => progressStates.has(item.state) ? color(item.state) : causeInfo(item).color;
const responseKinds = { torrent: '有效种子', html_login: '登录网页', html_waf: '人机验证页',
  html_deleted: '删种提示页', html_other: '普通网页', json_error: '接口业务错误',
  empty: '空响应', invalid_torrent: '非有效种子' };
const responseLabel = kind => responseKinds[kind] || kind;
const hasValue = value => value !== undefined && value !== null && String(value).trim() !== '';

function resultSubtitle(item) {
  let reason = String(item.message || '').trim();
  if (!reason && item.response_kind) reason = `站点返回${responseLabel(item.response_kind)}`;
  if (hasValue(item.http_status) && !/HTTP\s*[:：]?\s*\d{3}\b/i.test(reason)) {
    reason = `${reason}${reason ? ' ' : ''}（HTTP ${item.http_status}）`;
  }
  const hint = String(item.action_hint || '').trim();
  const normalize = text => text.replace(/[\s，。；：、,.!！?？;:]/g, '');
  const normalizedHint = normalize(hint);
  const repeatsExisting = item.cause_category === 'already_present'
    && /^(?:无需重复(?:添加)?|(?:目标任务|目标种子|种子|任务)?已存在(?:无需重复(?:添加)?)?)$/.test(normalizedHint);
  const conciseHint = normalizedHint && normalizedHint !== '无需处理' && !repeatsExisting
    && !normalize(reason).includes(normalizedHint) ? hint : '';
  return [reason, conciseHint].filter(Boolean).join(' · ') || label(item.state)
}

function resultKey(item) {
  const identity = item.result_id || `${item.recorded_at}:${item.provider}:${item.source_downloader}:${item.source_hash}:${item.site}:${item.downloader}:${item.target_hash}`;
  return `${props.pluginId}:${task.value.task_id}:${identity}`
}

function diagnosticFacts(item) {
  return [
    { label: 'HTTP 状态码', value: item.http_status },
    { label: '响应类型', value: responseLabel(item.response_kind) },
    { label: '业务错误码', value: item.business_code },
    { label: '原因码', value: item.reason_code },
    { label: '处理阶段', value: stages[item.stage] || item.stage },
  ].filter(fact => hasValue(fact.value))
}

function retryTime(value) {
  const timestamp = Number(value);
  if (!Number.isFinite(timestamp) || timestamp <= 0) return ''
  const date = new Date(timestamp * 1000);
  if (Number.isNaN(date.getTime())) return ''
  return formatHistoryTime(timestamp)
}

const formatCount = value => (Number(value) || 0).toLocaleString('en-US');
const dateOnly = value => dateText(value).split(' ')[0];
const runOptions = computed$1(() => runs.value.map(run => ({ value: run.task_id, title: dateOnly(run.created_at) })));
const states = ['added', 'failed', 'skipped', 'pending'];
const totalOf = totals => states.reduce((sum, key) => sum + (Number(totals[key]) || 0), 0);
const allCount = computed$1(() => totalOf(counts.value));
const hasBreakdown = computed$1(() => Array.isArray(history.state.data?.breakdown));
const filteredCounts = computed$1(() => history.state.data?.state_counts ?? counts.value);
const resultStates = computed$1(() => states.filter(key => key !== 'pending' || counts.value.pending || filter.value === key));
const metrics = computed$1(() => ['all', ...resultStates.value].map(key => ({ key, title: key === 'all' ? '全部记录' : label(key),
  count: formatCount(key === 'all' ? totalOf(filteredCounts.value) : filteredCounts.value[key]) })));
const hasFilters = computed$1(() => Boolean(site.value || keyword.value || reason.value || tier.value));
const filterSummary = computed$1(() => history.state.data?.filter_summary ?? task.value.filter_summary ?? {});
const prefilterKinds = { unconfigured: '未配置站点', unselected: '未选站点', already_present: '任务已存在',
  success_cache: '成功缓存', failure_cache: '失败缓存' };
const prefilters = computed$1(() => Object.entries(prefilterKinds).flatMap(([key, title]) => {
  const n = filterSummary.value[key + '_items'];
  const sites = filterSummary.value[key + '_sites'];
  const value = [sites > 0 && formatCount(sites) + ' 个', n > 0 && formatCount(n) + ' 条'].filter(Boolean).join(' · ');
  return value ? [{ title, value }] : []
}));
function optionsFor(title, totals, selected) {
  const entries = Object.entries(totals).filter(([name]) => name).sort((a, b) => b[1] - a[1]);
  if (selected && !Object.hasOwn(totals, selected)) entries.push([selected, 0]);
  return [{ title, value: '' }, ...entries.map(([value, n]) => ({ value, title: n == null ? value : value + '　' + formatCount(n) }))]
}
const siteOptions = computed$1(() => optionsFor('全部站点', history.state.data?.site_counts ??
  Object.fromEntries((history.state.data?.sites || []).map(name => [name, null])), site.value));
const groups = computed$1(() => history.state.data?.breakdown ?? history.state.data?.reason_groups ?? []);
const reasonOptions = computed$1(() => {
  const current = history.state.data?.reason_counts;
  if (current) return optionsFor('全部原因', current, reason.value)
  const totals = new Map();
  for (const row of groups.value) {
    if (filter.value === 'all' || filter.value === row.state) totals.set(row.reason, (totals.get(row.reason) || 0) + row.count);
  }
  return optionsFor('全部原因', Object.fromEntries(totals), reason.value)
});
function tierHours(time) {
  const [amount, unit] = time.split(' ');
  return Number(amount) * (unit === '天后' ? 24 : 1) || Number.MAX_SAFE_INTEGER
}
const sections = computed$1(() => ['failed', 'skipped'].flatMap(state => {
  const rows = new Map();
  const tiers = new Set();
  for (const item of groups.value) {
    if (item.state !== state) continue
    const row = rows.get(item.reason) || { state, reason: item.reason, count: 0, cells: new Map() };
    row.count += item.count;
    if (state === 'failed' && item.tier) {
      tiers.add(item.tier);
      row.cells.set(item.tier, item.count);
    }
    rows.set(item.reason, row);
  }
  const ordered = [...tiers].sort((a, b) => tierHours(a) - tierHours(b));
  return rows.size ? [{ state, tiers: ordered, rows: [...rows.values()].sort((a, b) => b.count - a.count) }] : []
}));
const summaryMetrics = computed$1(() => [
  ['扫描任务', formatCount(task.value.scanned)], ['站点候选', formatCount(task.value.matched)], ['处理记录', formatCount(allCount.value)],
  ['新增额度', formatCount(counts.value.added) + (task.value.addition_limit > 0 ? ' / ' + formatCount(task.value.addition_limit) : '')],
]);
const recordIndex = computed$1(() => items.value.findIndex(item => resultKey(item) === activeRecord.value));
const recordOffset = computed$1(() => (history.state.page - 1) * history.state.pageSize + recordIndex.value);
const retryLabels = { scheduled: '等待重试', stopped: '已停止重试', configuration: '等待配置更新', disabled: '自动重试已关闭' };
const runStatus = computed$1(() => {
  const current = task.value;
  if (['running', 'queued', 'cancelling', 'failed', 'cancelled', 'interrupted'].includes(current.status)) {
    return current.message || label(current.status)
  }
  if (!current.scan_pending) return current.status === 'partial' ? current.message || label(current.status) : ''
  return current.addition_limit > 0 && Math.max(current.submission_count || 0, counts.value.added || 0) >= current.addition_limit
    ? '本轮新增已达上限，下轮将从断点继续扫描。' : '已保存扫描进度，下轮将从断点继续扫描。'
});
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
  const selectedTier = tier.value;
  const selectedOrder = order.value;
  const legacy = !hasBreakdown.value;
  const selectedSite = site.value;
  const selectedKeyword = keyword.value.trim();
  const selectedReason = reason.value;
  let run = selected.value;
  let readRuns = refreshRuns;
  return history.load(async (index, signal, pageSize) => {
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
      params: { task_id: run, state, site: selectedSite, keyword: selectedKeyword,
        reason: legacy ? selectedReason : '', reason_label: legacy ? '' : selectedReason, retry_tier: selectedTier,
        order: selectedOrder, offset: (index - 1) * pageSize, limit: pageSize } });
    if (result.task_id !== run) throw new Error('返回的辅种轮次已变化，请重试')
    return result
  }, { page, scroll })
}

async function refresh() {
  await loadResults(undefined, false, true);
}

function selectRun(value) {
  if (!props.canManage || value === selected.value) return
  selected.value = value;
  history.reset();
  clearFilters('failed');
}
function selectFilter(value) {
  if (!props.canManage) return
  filter.value = value;
  selectReason('');
}
function toggleMetricFilter(value) {
  selectFilter(filter.value === value ? 'all' : value);
}
function selectSite(value) {
  if (!props.canManage) return
  site.value = value || '';
  activeRecord.value = '';
  void loadResults(1, true);
}
function search(value) {
  if (!props.canManage) return
  keyword.value = value || '';
  activeRecord.value = '';
  void loadResults(1, true);
}
function selectReason(value, interval = '') {
  if (!props.canManage) return
  reason.value = value || '';
  tier.value = interval;
  activeRecord.value = '';
  void loadResults(1, true);
}
function clearFilters(state = 'all', value = '', interval = '') {
  if (!props.canManage) return
  filter.value = state;
  site.value = '';
  keyword.value = '';
  statisticsOpen.value = false;
  expandedReason.value = '';
  selectReason(value, interval);
}
function sortRows() {
  order.value = order.value === 'desc' ? 'asc' : 'desc';
  activeRecord.value = '';
  void loadResults(1, true);
}
async function moveRecord(direction) {
  if (!props.canManage || history.state.loading || recordIndex.value < 0) return
  const next = recordIndex.value + direction;
  if (next >= 0 && next < items.value.length) {
    activeRecord.value = resultKey(items.value[next]);
    return
  }
  const offset = recordOffset.value + direction;
  if (offset < 0 || offset >= history.state.total) return
  const previous = activeRecord.value;
  const response = await loadResults(history.state.page + direction, true);
  if (!response || previous !== activeRecord.value) return
  const item = direction > 0 ? items.value[0] : items.value.at(-1);
  activeRecord.value = item ? resultKey(item) : '';
}
function handleBack() {
  if (statisticsOpen.value) {
    statisticsOpen.value = false;
    return true
  }
  return historyPanel.value?.handleBack?.() === true
}
watch$1(() => [props.api, props.pluginId, props.canManage], () => {
  clearTimeout(timer);
  history.reset();
  runs.value = [];
  selected.value = '';
  filter.value = 'failed';
  tier.value = '';
  order.value = 'desc';
  site.value = '';
  keyword.value = '';
  reason.value = '';
  activeRecord.value = '';
  statisticsOpen.value = false;
  expandedReason.value = '';
  void refresh();
}, { immediate: true, flush: 'sync' });
watch$1(() => [runs.value, history.state.loading], () => {
  clearTimeout(timer);
  if (!history.state.loading) scheduleRefresh();
});
onBeforeUnmount$1(() => clearTimeout(timer));
__expose({ refresh, refreshing: computed$1(() => history.state.loading), handleBack });

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent$1("VBtn");
  const _component_VIcon = _resolveComponent$1("VIcon");
  const _component_VSelect = _resolveComponent$1("VSelect");
  const _component_VTextField = _resolveComponent$1("VTextField");
  const _component_VChip = _resolveComponent$1("VChip");
  const _component_VAlert = _resolveComponent$1("VAlert");
  const _component_VSpacer = _resolveComponent$1("VSpacer");
  const _component_VCardTitle = _resolveComponent$1("VCardTitle");
  const _component_VDivider = _resolveComponent$1("VDivider");
  const _component_VCardText = _resolveComponent$1("VCardText");
  const _component_VCardActions = _resolveComponent$1("VCardActions");
  const _component_VCard = _resolveComponent$1("VCard");
  const _component_VDialog = _resolveComponent$1("VDialog");

  return (_openBlock$1(), _createBlock$1(_sfc_main$3, {
    ref_key: "historyPanel",
    ref: historyPanel,
    class: "dm-ui dm-reseed",
    pagination: _unref$1(history).state,
    "can-view": __props.canManage,
    label: "辅种记录",
    title: "辅种记录",
    onPage: _cache[11] || (_cache[11] = $event => (loadResults($event, true))),
    onRetry: _unref$1(history).retry,
    onPageSize: _unref$1(history).changePageSize
  }, _createSlots({
    "heading-actions": _withCtx$1(() => [
      (__props.canManage && task.value.task_id)
        ? (_openBlock$1(), _createBlock$1(_component_VBtn, {
            key: 0,
            variant: "tonal",
            color: "primary",
            "prepend-icon": "mdi-chart-bar",
            onClick: _cache[0] || (_cache[0] = $event => {expandedReason.value = ''; statisticsOpen.value = true;})
          }, {
            default: _withCtx$1(() => [...(_cache[12] || (_cache[12] = [
              _createTextVNode$1("本轮统计", -1)
            ]))]),
            _: 1
          }))
        : _createCommentVNode$1("", true)
    ]),
    columns: _withCtx$1(() => [
      _createElementVNode$1("button", {
        type: "button",
        class: "dm-reseed-sort",
        "aria-label": order.value === 'desc' ? '按时间升序' : '按时间降序',
        onClick: sortRows
      }, [
        _cache[13] || (_cache[13] = _createTextVNode$1(" 时间", -1)),
        _createVNode$1(_component_VIcon, {
          icon: order.value === 'desc' ? 'mdi-chevron-down' : 'mdi-chevron-up',
          size: "14"
        }, null, 8, ["icon"])
      ], 8, _hoisted_1$1),
      _cache[14] || (_cache[14] = _createElementVNode$1("span", null, "源任务", -1)),
      _cache[15] || (_cache[15] = _createElementVNode$1("span", null, "目标站点", -1)),
      _cache[16] || (_cache[16] = _createElementVNode$1("span", null, "处理原因", -1)),
      _cache[17] || (_cache[17] = _createElementVNode$1("span", { class: "dm-history-status-heading" }, "处理结果", -1)),
      _cache[18] || (_cache[18] = _createElementVNode$1("span", null, null, -1))
    ]),
    default: _withCtx$1(() => [
      (__props.canManage && task.value.task_id)
        ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 0 }, [
            (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(items.value, (item) => {
              return (_openBlock$1(), _createElementBlock$1("div", {
                key: resultKey(item),
                class: "dm-reseed-entry"
              }, [
                _createVNode$1(_sfc_main$4, {
                  time: _unref$1(dateText)(item.recorded_at || task.value.created_at),
                  name: item.source_name || '旧记录未保存名称',
                  status: resultLabel(item),
                  color: resultColor(item),
                  "detail-open": activeRecord.value === resultKey(item),
                  "onUpdate:detailOpen": value => activeRecord.value = value ? resultKey(item) : ''
                }, {
                  context: _withCtx$1(() => [
                    _createElementVNode$1("span", {
                      class: "dm-reseed-site",
                      title: item.site
                    }, _toDisplayString$1(item.site || '—'), 9, _hoisted_5$1),
                    _createElementVNode$1("span", {
                      class: "dm-reseed-reason",
                      title: item.summary || resultSubtitle(item)
                    }, [
                      _createElementVNode$1("span", null, _toDisplayString$1(item.reason_label || item.summary || resultSubtitle(item)), 1),
                      (item.retry_tier && item.retry_tier !== '未记录')
                        ? (_openBlock$1(), _createElementBlock$1("small", _hoisted_7$1, _toDisplayString$1(item.retry_tier) + _toDisplayString$1(item.retry_tier.endsWith('后') ? '可重试' : ''), 1))
                        : _createCommentVNode$1("", true)
                    ], 8, _hoisted_6$1)
                  ]),
                  "detail-actions": _withCtx$1(() => [
                    _createElementVNode$1("span", _hoisted_12$1, _toDisplayString$1(recordOffset.value + 1) + " / " + _toDisplayString$1(_unref$1(history).state.total), 1),
                    _createVNode$1(_component_VBtn, {
                      variant: "text",
                      disabled: _unref$1(history).state.loading || recordOffset.value <= 0,
                      onClick: _cache[4] || (_cache[4] = $event => (moveRecord(-1)))
                    }, {
                      default: _withCtx$1(() => [...(_cache[36] || (_cache[36] = [
                        _createTextVNode$1("上一条", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"]),
                    _createVNode$1(_component_VBtn, {
                      variant: "text",
                      disabled: _unref$1(history).state.loading || recordOffset.value >= _unref$1(history).state.total - 1,
                      onClick: _cache[5] || (_cache[5] = $event => (moveRecord(1)))
                    }, {
                      default: _withCtx$1(() => [...(_cache[37] || (_cache[37] = [
                        _createTextVNode$1("下一条", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"])
                  ]),
                  default: _withCtx$1(() => [
                    (_unref$1(history).state.error)
                      ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
                          key: 0,
                          type: "error",
                          variant: "tonal",
                          density: "compact"
                        }, {
                          default: _withCtx$1(() => [
                            _createTextVNode$1(_toDisplayString$1(_unref$1(history).state.error), 1)
                          ]),
                          _: 1
                        }))
                      : _createCommentVNode$1("", true),
                    _createElementVNode$1("dl", _hoisted_8$1, [
                      _cache[24] || (_cache[24] = _createElementVNode$1("dt", null, "处理结果", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.summary || label(item.state)), 1),
                      (item.retry_state && retryLabels[item.retry_state])
                        ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 0 }, [
                            _cache[21] || (_cache[21] = _createElementVNode$1("dt", null, "重试状态", -1)),
                            _createElementVNode$1("dd", null, _toDisplayString$1(retryLabels[item.retry_state]), 1)
                          ], 64))
                        : _createCommentVNode$1("", true),
                      (Number(item.failure_count) > 0)
                        ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 1 }, [
                            _cache[22] || (_cache[22] = _createElementVNode$1("dt", null, "连续失败次数", -1)),
                            _createElementVNode$1("dd", null, _toDisplayString$1(item.failure_count) + " 次", 1)
                          ], 64))
                        : _createCommentVNode$1("", true),
                      (retryTime(item.retry_at))
                        ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 2 }, [
                            _cache[23] || (_cache[23] = _createElementVNode$1("dt", null, "最早可重试时间", -1)),
                            _createElementVNode$1("dd", null, _toDisplayString$1(retryTime(item.retry_at)) + "（上海时间）", 1)
                          ], 64))
                        : _createCommentVNode$1("", true),
                      _cache[25] || (_cache[25] = _createElementVNode$1("dt", null, "原因分类", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(causeInfo(item).title) + " · " + _toDisplayString$1(causeInfo(item).explanation), 1),
                      _cache[26] || (_cache[26] = _createElementVNode$1("dt", null, "建议操作", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.action_hint || '未记录'), 1),
                      _cache[27] || (_cache[27] = _createElementVNode$1("dt", null, "详细说明", -1)),
                      _createElementVNode$1("dd", _hoisted_9$1, _toDisplayString$1(item.message || item.summary || '未记录详细说明'), 1)
                    ]),
                    (diagnosticFacts(item).length)
                      ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 1 }, [
                          _cache[28] || (_cache[28] = _createElementVNode$1("div", { class: "dm-reseed-detail-heading" }, "诊断依据", -1)),
                          _createElementVNode$1("dl", _hoisted_10$1, [
                            (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(diagnosticFacts(item), (fact) => {
                              return (_openBlock$1(), _createElementBlock$1(_Fragment$1, {
                                key: fact.label
                              }, [
                                _createElementVNode$1("dt", null, _toDisplayString$1(fact.label), 1),
                                _createElementVNode$1("dd", null, _toDisplayString$1(fact.value), 1)
                              ], 64))
                            }), 128))
                          ])
                        ], 64))
                      : _createCommentVNode$1("", true),
                    _createElementVNode$1("dl", _hoisted_11$1, [
                      _cache[30] || (_cache[30] = _createElementVNode$1("dt", null, "目标站点", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.site || '未记录站点'), 1),
                      _cache[31] || (_cache[31] = _createElementVNode$1("dt", null, "辅种来源", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.provider === 'pieces' ? 'Pieces' : 'IYUU'), 1),
                      _cache[32] || (_cache[32] = _createElementVNode$1("dt", null, "来源下载器", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.source_downloader || '未记录源下载器'), 1),
                      _cache[33] || (_cache[33] = _createElementVNode$1("dt", null, "目标下载器", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.downloader || '未记录目标下载器'), 1),
                      _cache[34] || (_cache[34] = _createElementVNode$1("dt", null, "源种 hash", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.source_hash || '未记录'), 1),
                      _cache[35] || (_cache[35] = _createElementVNode$1("dt", null, "目标 hash", -1)),
                      _createElementVNode$1("dd", null, _toDisplayString$1(item.target_hash || '未记录'), 1),
                      (item.related_result_id)
                        ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 0 }, [
                            _cache[29] || (_cache[29] = _createElementVNode$1("dt", null, "关联原记录 ID", -1)),
                            _createElementVNode$1("dd", null, _toDisplayString$1(item.related_result_id), 1)
                          ], 64))
                        : _createCommentVNode$1("", true)
                    ])
                  ]),
                  _: 2
                }, 1032, ["time", "name", "status", "color", "detail-open", "onUpdate:detailOpen"])
              ]))
            }), 128)),
            (!_unref$1(history).state.loading && !_unref$1(history).state.error && !items.value.length)
              ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_13$1, [
                  _createVNode$1(_component_VIcon, {
                    icon: "mdi-sprout-outline",
                    size: "40"
                  }),
                  _createElementVNode$1("div", null, _toDisplayString$1(filter.value === 'failed' && counts.value.skipped && !counts.value.added && !counts.value.failed && !counts.value.pending
          ? '本轮均为跳过记录' : '没有符合条件的记录'), 1),
                  _createVNode$1(_component_VBtn, {
                    variant: "text",
                    onClick: _cache[6] || (_cache[6] = $event => (clearFilters()))
                  }, {
                    default: _withCtx$1(() => [...(_cache[38] || (_cache[38] = [
                      _createTextVNode$1("清除全部筛选", -1)
                    ]))]),
                    _: 1
                  })
                ]))
              : _createCommentVNode$1("", true)
          ], 64))
        : (__props.canManage && _unref$1(history).state.data && !_unref$1(history).state.loading && !_unref$1(history).state.error)
          ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_14$1, [
              _createVNode$1(_component_VIcon, {
                icon: "mdi-sprout-outline",
                size: "40"
              }),
              _cache[39] || (_cache[39] = _createElementVNode$1("div", null, "暂无辅种记录", -1))
            ]))
          : _createCommentVNode$1("", true),
      (__props.canManage)
        ? (_openBlock$1(), _createBlock$1(_component_VDialog, {
            key: 2,
            modelValue: statisticsOpen.value,
            "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((statisticsOpen).value = $event)),
            "max-width": "700",
            scrollable: ""
          }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCard, { class: "dm-ui dm-history-detail-card dm-reseed-report" }, {
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VCardTitle, { class: "dm-history-dialog-title dm-dialog-title" }, {
                    default: _withCtx$1(() => [
                      _cache[40] || (_cache[40] = _createTextVNode$1("本轮统计 ", -1)),
                      _createElementVNode$1("span", _hoisted_15$1, _toDisplayString$1(dateOnly(task.value.created_at)), 1),
                      _createVNode$1(_component_VSpacer),
                      _createVNode$1(_component_VBtn, {
                        icon: "mdi-close",
                        variant: "text",
                        size: "small",
                        title: "关闭本轮统计",
                        "aria-label": "关闭本轮统计",
                        onClick: _cache[7] || (_cache[7] = $event => (statisticsOpen.value = false))
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode$1(_component_VDivider),
                  _createVNode$1(_component_VCardText, { class: "dm-history-dialog-body dm-dialog-body" }, {
                    default: _withCtx$1(() => [
                      _createElementVNode$1("div", _hoisted_16$1, [
                        _createElementVNode$1("div", _hoisted_17$1, [
                          (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(resultStates.value, (key) => {
                            return (_openBlock$1(), _createElementBlock$1("button", {
                              key: key,
                              type: "button",
                              onClick: $event => (clearFilters(key))
                            }, [
                              _createElementVNode$1("span", null, _toDisplayString$1(label(key)), 1),
                              _createElementVNode$1("strong", {
                                class: _normalizeClass$1('dm-reseed-' + key)
                              }, _toDisplayString$1(formatCount(counts.value[key])), 3)
                            ], 8, _hoisted_18$1))
                          }), 128))
                        ]),
                        _createElementVNode$1("dl", _hoisted_19$1, [
                          (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(summaryMetrics.value, ([name, value]) => {
                            return (_openBlock$1(), _createElementBlock$1("div", { key: name }, [
                              _createElementVNode$1("dt", null, _toDisplayString$1(name), 1),
                              _createElementVNode$1("dd", null, _toDisplayString$1(value), 1)
                            ]))
                          }), 128))
                        ]),
                        (runStatus.value)
                          ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_20$1, [
                              _createVNode$1(_component_VIcon, {
                                icon: task.value.scan_pending ? 'mdi-history' : 'mdi-information-outline',
                                size: "16"
                              }, null, 8, ["icon"]),
                              _createTextVNode$1(_toDisplayString$1(runStatus.value), 1)
                            ]))
                          : _createCommentVNode$1("", true),
                        (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(sections.value, (section) => {
                          return (_openBlock$1(), _createElementBlock$1("section", {
                            key: section.state,
                            class: _normalizeClass$1(["dm-reseed-section", { 'dm-reseed-many': section.tiers.length > 3, 'dm-reseed-timed': section.tiers.length > 0 }]),
                            style: _normalizeStyle({ '--dm-tier-count': section.tiers.length })
                          }, [
                            _createElementVNode$1("h3", null, [
                              _createTextVNode$1(_toDisplayString$1(label(section.state)) + " ", 1),
                              _createElementVNode$1("span", null, _toDisplayString$1(formatCount(counts.value[section.state])) + " 条", 1)
                            ]),
                            (section.tiers.length)
                              ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_21$1, [
                                  _cache[41] || (_cache[41] = _createElementVNode$1("span", null, "失败原因", -1)),
                                  (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(section.tiers, (time) => {
                                    return (_openBlock$1(), _createElementBlock$1("span", { key: time }, _toDisplayString$1(time), 1))
                                  }), 128)),
                                  _cache[42] || (_cache[42] = _createElementVNode$1("span", null, "合计", -1))
                                ]))
                              : _createCommentVNode$1("", true),
                            (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(section.rows, (row) => {
                              return (_openBlock$1(), _createElementBlock$1(_Fragment$1, {
                                key: row.reason
                              }, [
                                _createElementVNode$1("div", _hoisted_22$1, [
                                  (section.tiers.length)
                                    ? (_openBlock$1(), _createElementBlock$1("button", {
                                        key: 0,
                                        type: "button",
                                        class: "dm-reseed-expand",
                                        "aria-expanded": expandedReason.value === row.reason,
                                        onClick: $event => (expandedReason.value = expandedReason.value === row.reason ? '' : row.reason)
                                      }, [
                                        _createTextVNode$1(_toDisplayString$1(row.reason), 1),
                                        _createVNode$1(_component_VIcon, {
                                          icon: expandedReason.value === row.reason ? 'mdi-chevron-up' : 'mdi-chevron-down',
                                          size: "16"
                                        }, null, 8, ["icon"])
                                      ], 8, _hoisted_23$1))
                                    : _createCommentVNode$1("", true),
                                  _createElementVNode$1("button", {
                                    type: "button",
                                    class: _normalizeClass$1(["dm-reseed-why", { 'dm-reseed-fold': section.tiers.length }]),
                                    onClick: $event => (clearFilters(row.state, row.reason))
                                  }, _toDisplayString$1(row.reason), 11, _hoisted_24$1),
                                  (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(section.tiers, (time) => {
                                    return (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: time }, [
                                      (row.cells.has(time))
                                        ? (_openBlock$1(), _createElementBlock$1("button", {
                                            key: 0,
                                            type: "button",
                                            class: "dm-reseed-cell",
                                            "aria-label": row.reason + '，' + time + '，' + row.cells.get(time) + ' 条',
                                            onClick: $event => (clearFilters(row.state, row.reason, time))
                                          }, _toDisplayString$1(formatCount(row.cells.get(time))), 9, _hoisted_25$1))
                                        : (_openBlock$1(), _createElementBlock$1("span", _hoisted_26$1, "—"))
                                    ], 64))
                                  }), 128)),
                                  _createElementVNode$1("button", {
                                    type: "button",
                                    class: "dm-reseed-total",
                                    "aria-label": row.reason + '，共 ' + row.count + ' 条',
                                    onClick: $event => (clearFilters(row.state, row.reason))
                                  }, [
                                    _createTextVNode$1(_toDisplayString$1(formatCount(row.count)), 1),
                                    _createVNode$1(_component_VIcon, {
                                      icon: "mdi-chevron-right",
                                      size: "16"
                                    })
                                  ], 8, _hoisted_27$1)
                                ]),
                                (expandedReason.value === row.reason && row.cells.size)
                                  ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_28$1, [
                                      (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(section.tiers.filter(key => row.cells.has(key)), (time) => {
                                        return (_openBlock$1(), _createBlock$1(_component_VBtn, {
                                          key: time,
                                          size: "small",
                                          variant: "outlined",
                                          onClick: $event => (clearFilters(row.state, row.reason, time))
                                        }, {
                                          default: _withCtx$1(() => [
                                            _createTextVNode$1(_toDisplayString$1(time) + " · " + _toDisplayString$1(formatCount(row.cells.get(time))) + " 条", 1)
                                          ]),
                                          _: 2
                                        }, 1032, ["onClick"]))
                                      }), 128))
                                    ]))
                                  : _createCommentVNode$1("", true)
                              ], 64))
                            }), 128))
                          ], 6))
                        }), 128)),
                        (prefilters.value.length)
                          ? (_openBlock$1(), _createElementBlock$1("details", _hoisted_29$1, [
                              _createElementVNode$1("summary", null, [
                                _cache[43] || (_cache[43] = _createTextVNode$1("前置过滤", -1)),
                                _createVNode$1(_component_VIcon, {
                                  icon: "mdi-chevron-down",
                                  size: "16"
                                })
                              ]),
                              _createElementVNode$1("dl", null, [
                                (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(prefilters.value, (entry) => {
                                  return (_openBlock$1(), _createElementBlock$1(_Fragment$1, {
                                    key: entry.title
                                  }, [
                                    _createElementVNode$1("dt", null, _toDisplayString$1(entry.title), 1),
                                    _createElementVNode$1("dd", null, _toDisplayString$1(entry.value), 1)
                                  ], 64))
                                }), 128))
                              ])
                            ]))
                          : _createCommentVNode$1("", true)
                      ])
                    ]),
                    _: 1
                  }),
                  _createVNode$1(_component_VDivider),
                  _createVNode$1(_component_VCardActions, { class: "dm-dialog-actions" }, {
                    default: _withCtx$1(() => [
                      _createVNode$1(_component_VSpacer),
                      _createVNode$1(_component_VBtn, {
                        variant: "text",
                        color: "primary",
                        onClick: _cache[8] || (_cache[8] = $event => (clearFilters()))
                      }, {
                        default: _withCtx$1(() => [...(_cache[44] || (_cache[44] = [
                          _createTextVNode$1("查看全部记录", -1)
                        ]))]),
                        _: 1
                      }),
                      _createVNode$1(_component_VBtn, {
                        variant: "text",
                        onClick: _cache[9] || (_cache[9] = $event => (statisticsOpen.value = false))
                      }, {
                        default: _withCtx$1(() => [...(_cache[45] || (_cache[45] = [
                          _createTextVNode$1("关闭", -1)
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
          }, 8, ["modelValue"]))
        : _createCommentVNode$1("", true)
    ]),
    _: 2
  }, [
    (__props.canManage)
      ? {
          name: "tools",
          fn: _withCtx$1(() => [
            _createElementVNode$1("div", _hoisted_2$1, [
              _createVNode$1(_component_VSelect, {
                "model-value": selected.value,
                items: runOptions.value,
                "aria-label": "选择日期",
                placeholder: "选择日期",
                "prepend-inner-icon": "mdi-calendar-blank-outline",
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                disabled: !runs.value.length,
                "onUpdate:modelValue": selectRun
              }, null, 8, ["model-value", "items", "disabled"]),
              _createVNode$1(_component_VSelect, {
                "model-value": site.value,
                items: siteOptions.value,
                "aria-label": "目标站点",
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                "onUpdate:modelValue": selectSite
              }, null, 8, ["model-value", "items"]),
              _createVNode$1(_component_VSelect, {
                "model-value": reason.value,
                items: reasonOptions.value,
                "aria-label": "处理原因",
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => (selectReason($event)))
              }, null, 8, ["model-value", "items"]),
              _createVNode$1(_component_VTextField, {
                "model-value": keyword.value,
                "aria-label": "搜索名称或原因",
                placeholder: "搜索名称或原因",
                "prepend-inner-icon": "mdi-magnify",
                clearable: "",
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                "onUpdate:modelValue": search
              }, null, 8, ["model-value"])
            ]),
            _createElementVNode$1("div", _hoisted_3$1, [
              (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(metrics.value, (metric) => {
                return (_openBlock$1(), _createBlock$1(_component_VChip, {
                  key: metric.key,
                  size: "small",
                  variant: filter.value === metric.key ? 'tonal' : 'text',
                  color: filter.value === metric.key ? 'primary' : 'default',
                  "aria-pressed": filter.value === metric.key,
                  role: "button",
                  tabindex: __props.canManage ? 0 : -1,
                  disabled: !__props.canManage,
                  onClick: $event => (toggleMetricFilter(metric.key))
                }, {
                  default: _withCtx$1(() => [
                    _createTextVNode$1(_toDisplayString$1(metric.title) + " ", 1),
                    _createElementVNode$1("strong", null, _toDisplayString$1(metric.count), 1)
                  ]),
                  _: 2
                }, 1032, ["variant", "color", "aria-pressed", "tabindex", "disabled", "onClick"]))
              }), 128))
            ]),
            (hasFilters.value)
              ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_4$1, [
                  (tier.value)
                    ? (_openBlock$1(), _createBlock$1(_component_VChip, {
                        key: 0,
                        size: "small",
                        variant: "outlined",
                        closable: "",
                        "aria-label": "取消重试时间筛选",
                        "onClick:close": _cache[2] || (_cache[2] = $event => (selectReason(reason.value)))
                      }, {
                        default: _withCtx$1(() => [
                          _createTextVNode$1(_toDisplayString$1(tier.value), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode$1("", true),
                  _createVNode$1(_component_VBtn, {
                    variant: "text",
                    size: "small",
                    onClick: _cache[3] || (_cache[3] = $event => (clearFilters(filter.value)))
                  }, {
                    default: _withCtx$1(() => [...(_cache[19] || (_cache[19] = [
                      _createTextVNode$1("重置筛选", -1)
                    ]))]),
                    _: 1
                  })
                ]))
              : _createCommentVNode$1("", true)
          ]),
          key: "0"
        }
      : undefined,
    (!__props.canManage)
      ? {
          name: "summary",
          fn: _withCtx$1(() => [
            _createVNode$1(_component_VAlert, {
              type: "info",
              variant: "tonal",
              density: "compact"
            }, {
              default: _withCtx$1(() => [...(_cache[20] || (_cache[20] = [
                _createTextVNode$1("需要管理员权限查看辅种记录。", -1)
              ]))]),
              _: 1
            })
          ]),
          key: "1"
        }
      : undefined
  ]), 1032, ["pagination", "can-view", "onRetry", "onPageSize"]))
}
}

};
const ReseedTask = /*#__PURE__*/_export_sfc(_sfc_main$2, [['__scopeId',"data-v-0dc84359"]]);

const {toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,resolveComponent:_resolveComponent,withCtx:_withCtx,createVNode:_createVNode,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createElementVNode:_createElementVNode,vShow:_vShow,withDirectives:_withDirectives,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,withKeys:_withKeys,withModifiers:_withModifiers,normalizeClass:_normalizeClass,unref:_unref} = await importShared('vue');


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
  class: "dm-state dm-overview-unavailable"
};
const _hoisted_7 = {
  key: 4,
  class: "dm-pane dm-overview-pane"
};
const _hoisted_8 = { class: "dm-overview-stat-grid" };
const _hoisted_9 = ["data-tone"];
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
const _hoisted_26 = { class: "dm-runtime-details" };
const _hoisted_27 = {
  key: 0,
  class: "dm-monitor-baselines"
};
const _hoisted_28 = { class: "dm-monitor-baseline-head" };
const _hoisted_29 = { class: "min-w-0" };
const _hoisted_30 = { class: "text-body-2" };
const _hoisted_31 = { class: "text-caption text-medium-emphasis" };
const _hoisted_32 = { class: "dm-baseline-values" };
const _hoisted_33 = {
  key: 0,
  class: "dm-relative-note"
};
const _hoisted_34 = {
  key: 1,
  class: "dm-monitor-empty"
};
const _hoisted_35 = {
  key: 2,
  class: "dm-disposition"
};
const _hoisted_36 = {
  key: 0,
  class: "text-error dm-break-text"
};
const _hoisted_37 = {
  key: 3,
  class: "dm-monitor-empty"
};
const _hoisted_38 = {
  class: "dm-runtime-section",
  "data-runtime-section": "upload-limit"
};
const _hoisted_39 = { class: "dm-runtime-heading" };
const _hoisted_40 = { class: "dm-runtime-actions" };
const _hoisted_41 = { class: "dm-upload-summary mt-3" };
const _hoisted_42 = { class: "dm-monitor-metric" };
const _hoisted_43 = { class: "dm-monitor-metric" };
const _hoisted_44 = { class: "dm-monitor-metric" };
const _hoisted_45 = {
  key: 0,
  class: "dm-upload-usage",
  "aria-label": "下载器上传用量"
};
const _hoisted_46 = { class: "dm-upload-usage-label" };
const _hoisted_47 = { class: "dm-runtime-details" };
const _hoisted_48 = {
  key: 0,
  class: "dm-upload-status-grid"
};
const _hoisted_49 = { class: "dm-upload-status-head" };
const _hoisted_50 = { class: "min-w-0" };
const _hoisted_51 = { class: "text-body-2" };
const _hoisted_52 = { class: "text-caption text-medium-emphasis" };
const _hoisted_53 = { class: "dm-upload-values" };
const _hoisted_54 = {
  key: 0,
  class: "text-caption text-warning mt-2 dm-break-text"
};
const _hoisted_55 = {
  key: 1,
  class: "dm-monitor-empty"
};
const _hoisted_56 = {
  key: 2,
  class: "dm-upload-site-status"
};
const _hoisted_57 = { class: "min-w-0" };
const _hoisted_58 = { class: "text-body-2" };
const _hoisted_59 = { class: "text-caption text-medium-emphasis" };
const _hoisted_60 = { class: "text-caption" };
const _hoisted_61 = { class: "text-caption" };
const _hoisted_62 = { class: "text-caption" };
const _hoisted_63 = {
  key: 3,
  class: "dm-monitor-empty"
};
const _hoisted_64 = { class: "dm-feature-section mt-4" };
const _hoisted_65 = { class: "dm-feature-grid mt-2" };
const _hoisted_66 = ["title", "role", "tabindex", "aria-label", "onClick", "onKeydown"];
const _hoisted_67 = { class: "dm-module-icon" };
const _hoisted_68 = { class: "dm-feature-copy" };
const _hoisted_69 = { class: "dm-feature-title" };
const _hoisted_70 = ["title"];
const _hoisted_71 = { class: "dm-feature-end" };
const _hoisted_72 = { class: "dm-feature-action" };
const _hoisted_73 = {
  key: 5,
  class: "dm-history-host"
};
const _hoisted_74 = {
  key: 6,
  class: "dm-history-host"
};
const _hoisted_75 = {
  key: 7,
  class: "dm-history-host"
};
const _hoisted_76 = {
  key: 0,
  class: "dm-state dm-history-empty"
};
const _hoisted_77 = { key: 1 };
const _hoisted_78 = { class: "dm-history-facts" };
const _hoisted_79 = { class: "text-error" };
const _hoisted_80 = { class: "dm-history-actions" };
const _hoisted_81 = {
  key: 0,
  class: "dm-state dm-history-empty"
};
const _hoisted_82 = { key: 1 };
const _hoisted_83 = { class: "dm-history-facts" };
const _hoisted_84 = { class: "dm-history-actions" };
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
const initialLoading = computed(() => loading.value && !overview.value);
const overview = ref(null);
const namingHistory = useHistoryPagination();
const archiveHistory = useHistoryPagination();
const namingHistoryPanel = ref(null);
const archiveHistoryPanel = ref(null);
const records = computed(() => namingHistory.state.data?.items || []);
const archiveRecords = computed(() => archiveHistory.state.data?.items || []);
const loading = ref(false);
const retrying = ref(false);
const retryingHash = ref('');
const restoringHash = ref('');
const deletingHash = ref('');
const recordAction = ref(null);
const recordDeletionTarget = ref(null);
function requestRecordDeletion(record, archive = false) {
  if (!recordActionDisabled.value) recordDeletionTarget.value = { hash: record.hash, name: record.after_name || record.name || record.original_name || record.hash, archive };
}
async function confirmRecordDeletion() {
  const target = recordDeletionTarget.value;
  if (!target || recordActionDisabled.value) return
  const owns = pageActionScope();
  if (target.archive) await deleteArchive(target.hash);
  else await doDelete(target.hash);
  if (owns() && recordDeletionTarget.value === target && actionOk.value) recordDeletionTarget.value = null;
}
const recordActionDisabled = computed(() => !canManage.value || Boolean(recordAction.value || retrying.value
  || retryingHash.value || restoringHash.value || deletingHash.value));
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
  recordAction.value = null;
  recordDeletionTarget.value = null;
}, { flush: 'sync' });
watch(() => [props.pluginId, props.api], () => {
  namingHistory.reset();
  archiveHistory.reset();
  if (activeTab.value === 'history' || activeTab.value === 'archive') void refreshActive();
}, { flush: 'sync' });

const tabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' },
  { key: 'reseed', title: '辅种记录', icon: 'mdi-sprout-outline' },
  { key: 'history', title: '命名记录', icon: 'mdi-history' },
  { key: 'archive', title: '归档记录', icon: 'mdi-archive-outline' },
  { key: 'sync_delete', title: '同步删除', icon: 'mdi-delete-outline' },
  { key: 'auto_delete', title: '自动删除', icon: 'mdi-delete-clock-outline' },
];

const historyTab = computed(() => ['history', 'archive', 'reseed', 'sync_delete', 'auto_delete'].includes(activeTab.value));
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
const overviewAttentionItems = computed(() => {
  const archive = overview.value?.archive || {};
  const config = overview.value?.config;
  const transfer = overview.value?.modules?.find(item => item.key === 'transfer');
  const transferBlockers = config?.enabled && config.transfer_enabled ? transfer?.blockers || [] : [];
  const items = transferBlockers.map(blocker => ({
    ...blocker, icon: 'mdi-transfer', color: 'warning', issue: 1, settings: true,
  }));
  if (speedMonitor.value.state_error) {
    items.push({ icon: 'mdi-speedometer-slow', color: 'error', issue: 1, title: '速度监控异常', detail: speedMonitor.value.state_error });
  } else if (speedMonitor.value.service_status === 'error') {
    items.push({ icon: 'mdi-speedometer-slow', color: 'error', issue: 1, title: '速度监控异常', detail: '服务返回异常状态，请展开明细查看运行数据' });
  }
  if (speedMonitor.value.pending_alerts) {
    items.push({ icon: 'mdi-alert-circle-outline', color: 'warning', pending: Number(speedMonitor.value.pending_alerts), title: '速度告警待处理', detail: `${speedMonitor.value.pending_alerts} 个会话等待处置` });
  }
  if (archive.active_failed) {
    const detail = archive.near_archive
      ? `${archive.active_failed} 条记录连续失败，其中 ${archive.near_archive} 条接近归档阈值`
      : `${archive.active_failed} 条记录连续失败`;
    items.push({ icon: 'mdi-auto-fix', color: 'warning', pending: Number(archive.active_failed), title: '命名失败待处理', detail, tab: 'history' });
  }
  for (const runtimeError of uploadLimit.value.errors || []) {
    items.push({ icon: 'mdi-upload-network-outline', color: 'error', issue: 1, title: '上传限速异常', detail: runtimeError });
  }
  for (const downloader of uploadLimitDownloaderRows.value.filter(item => item.error)) {
    items.push({ icon: 'mdi-download-network-outline', color: 'warning', issue: 1, title: `${downloader.id} 状态异常`, detail: downloader.error });
  }
  if (['degraded', 'error'].includes(uploadLimit.value.service_status) && !uploadLimit.value.errors?.length && !uploadLimitDownloaderRows.value.some(item => item.error)) {
    items.push({ icon: 'mdi-upload-network-outline', color: 'error', issue: 1, title: '上传限速异常', detail: '服务返回异常状态，请展开明细查看运行数据' });
  }
  for (const module of overview.value?.modules || []) {
    if (!['sync_delete', 'auto_delete'].includes(module.key) || !(module.error || module.state === 'error' || module.pending)) continue
    const failed = Boolean(module.error || module.state === 'error');
    const pending = Number(module.pending || 0);
    const detail = [failed ? module.error || '状态读取失败' : '', pending ? `${pending} 项等待复核或处理` : '']
      .filter(Boolean).join(' · ');
    items.push({ icon: 'mdi-delete-alert-outline', color: failed ? 'error' : 'warning',
      issue: Number(failed), pending, title: `${module.title}需要关注`, detail, tab: module.key });
  }
  return items
});
const overviewAttentionCount = computed(() => overviewAttentionItems.value.reduce((count, item) => count + (item.issue || 0), 0));
const overviewPendingCount = computed(() => overviewAttentionItems.value.reduce((count, item) => count + (item.pending || 0), 0));
const overviewCoreCards = computed(() => {
  const issueTone = overviewAttentionItems.value.some(item => item.issue && item.color === 'error')
    ? 'error' : overviewAttentionCount.value ? 'warning' : 'default';
  return [
    {
      title: '今日成功',
      icon: 'mdi-check-circle-outline',
      tone: 'default',
      value: (overview.value?.cards?.transfer?.today_success || 0) + (overview.value?.cards?.iyuu?.today_success || 0) + (overview.value?.cards?.pieces?.today_success || 0),
      desc: '转种与辅种今日成功次数',
    },
    {
      title: '总上传速率',
      icon: 'mdi-upload-network-outline',
      tone: 'default',
      value: formatUploadRate(uploadLimit.value.upload_rate_bps),
      desc: '当前限速下载器合计上传',
    },
    {
      title: '待关注项',
      icon: 'mdi-bell-alert-outline',
      color: overviewPendingCount.value ? 'warning' : 'success',
      tone: overviewPendingCount.value ? 'warning' : 'default',
      value: overviewPendingCount.value,
      desc: '等待复核或处理的记录',
    },
    {
      title: '异常数量',
      icon: 'mdi-alert-outline',
      tone: issueTone,
      value: overviewAttentionCount.value,
      desc: overviewAttentionCount.value ? '服务异常或配置阻塞' : '当前无服务异常',
    },
  ]
});
const overviewFeatureCards = computed(() => {
  const cards = overview.value?.cards || {};
  const archive = overview.value?.archive || {};
  const modules = overview.value?.modules || [];
  const module = key => modules.find(item => item.key === key) || {};
  return [
    {
      title: '转移做种',
      icon: 'mdi-transfer',
      module: 'transfer',
      settings: 'transfer',
      desc: `今日 ${cards.transfer?.today_success || 0} · 兜底 ${cards.transfer?.today_fallback || 0} · 累计 ${Math.max(0, (cards.transfer?.success_total || 0) - (cards.transfer?.today_success || 0))}`,
    },
    {
      title: 'IYUU 辅种',
      tab: 'reseed',
      icon: 'mdi-seed-plus',
      module: 'iyuu',
      desc: `成功 ${cards.iyuu?.today_success || 0} · 失败 ${cards.iyuu?.today_fail || 0} · 累计 ${Math.max(0, (cards.iyuu?.success_total || 0) - (cards.iyuu?.today_success || 0))}`,
    },
    {
      title: '辅种补查',
      tab: 'reseed',
      icon: 'mdi-puzzle-plus-outline',
      status: cards.pieces && moduleOverviewStatus(cards.pieces.enabled ? 'ready' : 'disabled'),
      desc: `成功 ${cards.pieces?.today_success || 0} · 失败 ${cards.pieces?.today_fail || 0} · 累计 ${Math.max(0, (cards.pieces?.success_total || 0) - (cards.pieces?.today_success || 0))}`,
      hint: '仅统计升级后的 Pieces 补查：成功、失败为今日次数，累计为截至昨日的成功数。成功指已添加并登记校验。',
    },
    {
      title: '命名补刀',
      tab: 'history',
      icon: 'mdi-auto-fix',
      module: 'rename',
      desc: `待处理 ${archive.active_failed || 0} 项 · 已归档 ${archive.archived || 0} 条`,
    },
    {
      title: '做种校验',
      icon: 'mdi-check-circle-outline',
      module: 'seed',
      settings: 'seed',
      desc: cards.seed?.skipverify ? '跳过校验' : '按需校验',
    },
    {
      title: '站点标签',
      icon: 'mdi-tag-multiple',
      module: 'tag',
      settings: 'tag',
      desc: `Tracker 映射 ${module('tag').metrics?.['Tracker 映射'] || 0} · 转种、辅种后打标签`,
    },
    {
      title: '同步删除',
      icon: 'mdi-delete-outline',
      module: 'sync_delete',
      desc: `队列 ${module('sync_delete').metrics?.['队列中或处理未完'] || 0} · 待处理 ${module('sync_delete').pending || 0} · 完成 ${module('sync_delete').metrics?.['已完成'] || 0}`,
      tab: 'sync_delete',
    },
    {
      title: '自动删除',
      icon: 'mdi-delete-clock-outline',
      module: 'auto_delete',
      desc: `调试 ${overview.value?.auto_delete?.debug_rules || 0} · 正式 ${overview.value?.auto_delete?.delete_rules || 0} · 待处理 ${module('auto_delete').pending || 0}`,
      tab: 'auto_delete',
    },
  ].map(card => {
    const { state, pending } = module(card.module);
    return { ...card, status: card.status || moduleOverviewStatus(state, pending) }
  })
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
  loading.value = true;
  error.value = '';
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
    error.value = e?.message || '总览加载失败';
  } finally {
    if (isCurrentPageRequest(request)) loading.value = false;
  }
}

function loadHistory(page, scroll = false) {
  return namingHistory.load((index, signal, pageSize) =>
    getApi(`rename_history?page=${index}&page_size=${pageSize}`, { signal, feedback: 'silent' }),
  { page, scroll })
}

function loadArchive(page, scroll = false) {
  return archiveHistory.load((index, signal, pageSize) =>
    getApi(`rename_archive?page=${index}&page_size=${pageSize}`, { signal, feedback: 'silent' }),
  { page, scroll })
}

async function selectTab(key, { pendingOnly = false } = {}) {
  if (pageDisposed) return
  stopOverviewAutoRefresh();
  syncPendingOnly.value = pendingOnly;
  activeTab.value = key;
  const owns = pageActionScope();
  await refreshActive();
  if (owns()) syncOverviewAutoRefresh();
}

function openTransferSettings() {
  if (!props.show_switch || !canManage.value) return
  requestTransferSettings(props.pluginId);
  emit('switch');
}

function openOverviewModule(tab) {
  if (tab === 'sync_delete') void selectTab(tab, { pendingOnly: Number(overview.value?.modules?.find(item => item.key === 'sync_delete')?.pending || 0) > 0 });
  else if (['auto_delete', 'reseed', 'history'].includes(tab)) void selectTab(tab);
}
function featureCanNavigate(card) {
  return Boolean(card.tab || (card.settings && props.show_switch && canManage.value))
}
function openFeatureCard(card) {
  if (!featureCanNavigate(card)) return
  if (card.tab) openOverviewModule(card.tab);
  else if (requestModuleSettings(props.pluginId, card.settings)) emit('switch');
}

async function refreshActive() {
  if (activeTab.value === 'reseed') return reseedPane.value?.refresh()
  if (activeTab.value === 'sync_delete') return syncDeletePane.value?.refresh()
  if (activeTab.value === 'auto_delete') return autoDeletePane.value?.refresh()
  if (activeTab.value === 'overview') return loadOverview()
  if (activeTab.value === 'history') return loadHistory()
  if (activeTab.value === 'archive') return loadArchive()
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
  return !pageDisposed && activeTab.value === 'overview' && document.visibilityState === 'visible'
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
  if (!hash || recordActionDisabled.value) return
  const owns = pageActionScope();
  recordAction.value = { kind: 'recovery', hash };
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
  } finally {
    if (owns()) recordAction.value = null;
  }
}

async function doDelete(hash) {
  if (!hash || recordActionDisabled.value) return
  const owns = pageActionScope();
  recordAction.value = { kind: 'delete', hash };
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
  } finally {
    if (owns()) recordAction.value = null;
  }
}

async function doRetryRenames() {
  if (recordActionDisabled.value) return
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
  if (!hash || recordActionDisabled.value) return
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
  if (!hash || recordActionDisabled.value) return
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
  if (!hash || recordActionDisabled.value) return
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
  emit('layout', { maxWidth: '84rem' });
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
  if (recordDeletionTarget.value) {
    if (recordAction.value || deletingHash.value) return false
    recordDeletionTarget.value = null;
    return true
  }
  return namingHistoryPanel.value?.handleBack?.() === true || archiveHistoryPanel.value?.handleBack?.() === true
    || reseedPane.value?.handleBack?.() === true || syncDeletePane.value?.handleBack?.() === true || autoDeletePane.value?.handleBack?.() === true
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
  const _component_VChip = _resolveComponent("VChip");
  const _component_VExpandTransition = _resolveComponent("VExpandTransition");
  const _component_VCardTitle = _resolveComponent("VCardTitle");
  const _component_VCardText = _resolveComponent("VCardText");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VDialog = _resolveComponent("VDialog");

  return (_openBlock(), _createElementBlock("div", {
    class: _normalizeClass(["dm-page dm-ui", { 'dm-page--history': historyTab.value }])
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
              default: _withCtx(() => [...(_cache[12] || (_cache[12] = [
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
      height: "64",
      class: "dm-toolbar"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VIcon, {
          icon: "mdi-download",
          class: "dm-toolbar-brand ms-3 me-2"
        }),
        _cache[13] || (_cache[13] = _createElementVNode("div", { class: "dm-toolbar-title" }, "下载中心", -1)),
        _createVNode(_component_VSpacer),
        _createElementVNode("div", _hoisted_1, [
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
          : (activeTab.value === 'overview' && !overview.value)
            ? (_openBlock(), _createElementBlock("div", _hoisted_6, [
                _cache[15] || (_cache[15] = _createElementVNode("span", null, "总览数据暂不可用", -1)),
                _createVNode(_component_VBtn, {
                  size: "small",
                  variant: "tonal",
                  "prepend-icon": "mdi-refresh",
                  loading: loading.value,
                  onClick: _cache[4] || (_cache[4] = $event => (loadOverview()))
                }, {
                  default: _withCtx(() => [...(_cache[14] || (_cache[14] = [
                    _createTextVNode("重试", -1)
                  ]))]),
                  _: 1
                }, 8, ["loading"])
              ]))
            : (activeTab.value === 'overview')
              ? (_openBlock(), _createElementBlock("section", _hoisted_7, [
                  _cache[41] || (_cache[41] = _createElementVNode("header", { class: "dm-page-heading" }, [
                    _createElementVNode("div", { class: "dm-eyebrow" }, "运行概览"),
                    _createElementVNode("h2", null, "运行总览"),
                    _createElementVNode("p", null, "每一条自动化链路，都有清晰的状态与恢复入口。")
                  ], -1)),
                  _createElementVNode("div", _hoisted_8, [
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(overviewCoreCards.value, (card) => {
                      return (_openBlock(), _createElementBlock("article", {
                        key: card.title,
                        class: "dm-overview-stat dm-sample-card dm-status-surface",
                        "data-tone": card.tone
                      }, [
                        _createElementVNode("div", _hoisted_10, [
                          _createTextVNode(_toDisplayString(card.title), 1),
                          _createVNode(_component_VIcon, {
                            icon: card.icon,
                            size: "18"
                          }, null, 8, ["icon"])
                        ]),
                        _createElementVNode("div", _hoisted_11, _toDisplayString(card.value), 1),
                        _createElementVNode("div", _hoisted_12, _toDisplayString(card.desc), 1)
                      ], 8, _hoisted_9))
                    }), 128))
                  ]),
                  (overviewAttentionItems.value.length)
                    ? (_openBlock(), _createElementBlock("section", _hoisted_13, [
                        _createElementVNode("div", _hoisted_14, [
                          _cache[16] || (_cache[16] = _createElementVNode("div", null, [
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
                              (item.settings && props.show_switch && canManage.value)
                                ? (_openBlock(), _createBlock(_component_VBtn, {
                                    key: 0,
                                    size: "small",
                                    variant: "text",
                                    color: "primary",
                                    class: "text-none",
                                    onClick: openTransferSettings
                                  }, {
                                    default: _withCtx(() => [...(_cache[17] || (_cache[17] = [
                                      _createTextVNode("去设置", -1)
                                    ]))]),
                                    _: 1
                                  }))
                                : (item.tab)
                                  ? (_openBlock(), _createBlock(_component_VBtn, {
                                      key: 1,
                                      size: "small",
                                      variant: "text",
                                      color: "primary",
                                      class: "text-none",
                                      onClick: $event => (openOverviewModule(item.tab))
                                    }, {
                                      default: _withCtx(() => [...(_cache[18] || (_cache[18] = [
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
                        _cache[19] || (_cache[19] = _createElementVNode("div", null, [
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
                            onClick: _cache[5] || (_cache[5] = $event => (speedMonitorDetailsExpanded.value = !speedMonitorDetailsExpanded.value))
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
                          _cache[20] || (_cache[20] = _createElementVNode("span", null, "选中下载器", -1)),
                          _createElementVNode("strong", null, _toDisplayString(speedMonitor.value.selected_downloaders?.length || 0), 1)
                        ]),
                        _createElementVNode("div", _hoisted_24, [
                          _cache[21] || (_cache[21] = _createElementVNode("span", null, "活跃会话", -1)),
                          _createElementVNode("strong", null, _toDisplayString(speedMonitor.value.active_sessions || 0), 1)
                        ]),
                        _createElementVNode("div", _hoisted_25, [
                          _cache[22] || (_cache[22] = _createElementVNode("span", null, "待处理告警", -1)),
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
                          _withDirectives(_createElementVNode("div", _hoisted_26, [
                            _cache[26] || (_cache[26] = _createElementVNode("div", { class: "dm-runtime-subtitle" }, "下载器基准", -1)),
                            (speedBaselines.value.length)
                              ? (_openBlock(), _createElementBlock("div", _hoisted_27, [
                                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(speedBaselines.value, (item) => {
                                    return (_openBlock(), _createElementBlock("div", {
                                      key: item.downloader_id,
                                      class: "dm-monitor-baseline"
                                    }, [
                                      _createElementVNode("div", _hoisted_28, [
                                        _createElementVNode("div", _hoisted_29, [
                                          _createElementVNode("strong", _hoisted_30, _toDisplayString(item.downloader_id), 1),
                                          _createElementVNode("div", _hoisted_31, _toDisplayString(item.status === 'trusted' ? '可信基准' : '校准中') + " · " + _toDisplayString(item.sample_count) + "/" + _toDisplayString(item.min_samples) + " 样本", 1)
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
                                      _createElementVNode("div", _hoisted_32, [
                                        _createElementVNode("span", null, [
                                          _cache[23] || (_cache[23] = _createTextVNode("当前参考 ", -1)),
                                          _createElementVNode("strong", null, _toDisplayString(formatSpeed(item.reference_speed_bps)), 1)
                                        ]),
                                        _createElementVNode("span", null, [
                                          _cache[24] || (_cache[24] = _createTextVNode("可信 ", -1)),
                                          _createElementVNode("strong", null, _toDisplayString(formatSpeed(item.trusted_speed_bps)), 1)
                                        ]),
                                        _createElementVNode("span", null, [
                                          _cache[25] || (_cache[25] = _createTextVNode("临时 ", -1)),
                                          _createElementVNode("strong", null, _toDisplayString(formatSpeed(item.provisional_speed_bps)), 1)
                                        ])
                                      ]),
                                      (item.relative_only)
                                        ? (_openBlock(), _createElementBlock("div", _hoisted_33, "相对基准：未配置绝对保护下限"))
                                        : _createCommentVNode("", true)
                                    ]))
                                  }), 128))
                                ]))
                              : (_openBlock(), _createElementBlock("div", _hoisted_34, "尚无下载器基准数据")),
                            _cache[27] || (_cache[27] = _createElementVNode("div", { class: "dm-runtime-subtitle mt-4" }, "最近处置", -1)),
                            (speedMonitor.value.last_disposition)
                              ? (_openBlock(), _createElementBlock("div", _hoisted_35, [
                                  _createElementVNode("strong", null, _toDisplayString(dispositionLabel(speedMonitor.value.last_disposition.action)), 1),
                                  _createElementVNode("span", null, _toDisplayString(speedMonitor.value.last_disposition.downloader_id) + " · " + _toDisplayString(speedMonitor.value.last_disposition.name || speedMonitor.value.last_disposition.torrent_hash), 1),
                                  (speedMonitor.value.last_disposition.error)
                                    ? (_openBlock(), _createElementBlock("span", _hoisted_36, _toDisplayString(speedMonitor.value.last_disposition.error), 1))
                                    : _createCommentVNode("", true)
                                ]))
                              : (_openBlock(), _createElementBlock("div", _hoisted_37, "暂无告警处置记录"))
                          ], 512), [
                            [_vShow, speedMonitorDetailsExpanded.value]
                          ])
                        ]),
                        _: 1
                      })
                    ]),
                    _createElementVNode("section", _hoisted_38, [
                      _createElementVNode("div", _hoisted_39, [
                        _cache[28] || (_cache[28] = _createElementVNode("div", null, [
                          _createElementVNode("div", { class: "dm-runtime-title" }, "上传限速")
                        ], -1)),
                        _createElementVNode("div", _hoisted_40, [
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
                            onClick: _cache[6] || (_cache[6] = $event => (uploadLimitDetailsExpanded.value = !uploadLimitDetailsExpanded.value))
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
                      _createElementVNode("div", _hoisted_41, [
                        _createElementVNode("div", _hoisted_42, [
                          _cache[29] || (_cache[29] = _createElementVNode("span", { title: "实际上传流量，不代表分配额度" }, "实时速率", -1)),
                          _createElementVNode("strong", null, _toDisplayString(formatUploadRate(uploadLimit.value.upload_rate_bps)), 1)
                        ]),
                        _createElementVNode("div", _hoisted_43, [
                          _cache[30] || (_cache[30] = _createElementVNode("span", null, "受限任务", -1)),
                          _createElementVNode("strong", null, _toDisplayString(uploadLimit.value.managed_torrents || 0), 1)
                        ]),
                        _createElementVNode("div", _hoisted_44, [
                          _cache[31] || (_cache[31] = _createElementVNode("span", null, "宽限任务", -1)),
                          _createElementVNode("strong", null, _toDisplayString(uploadLimit.value.grace_torrents || 0), 1)
                        ])
                      ]),
                      (uploadLimitUsage.value.length)
                        ? (_openBlock(), _createElementBlock("div", _hoisted_45, [
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(uploadLimitUsage.value, (item) => {
                              return (_openBlock(), _createElementBlock("div", {
                                key: item.id,
                                class: "dm-upload-usage-row"
                              }, [
                                _createElementVNode("div", _hoisted_46, [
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
                          _withDirectives(_createElementVNode("div", _hoisted_47, [
                            _cache[38] || (_cache[38] = _createElementVNode("div", { class: "dm-runtime-subtitle" }, "下载器状态", -1)),
                            (uploadLimitDownloaderRows.value.length)
                              ? (_openBlock(), _createElementBlock("div", _hoisted_48, [
                                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(uploadLimitDownloaderRows.value, (item) => {
                                    return (_openBlock(), _createElementBlock("div", {
                                      key: item.id,
                                      class: "dm-upload-status-card"
                                    }, [
                                      _createElementVNode("div", _hoisted_49, [
                                        _createElementVNode("div", _hoisted_50, [
                                          _createElementVNode("strong", _hoisted_51, _toDisplayString(item.id), 1),
                                          _createElementVNode("div", _hoisted_52, _toDisplayString(item.type === 'transmission' ? 'Transmission' : 'qBittorrent'), 1)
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
                                      _createElementVNode("div", _hoisted_53, [
                                        _createElementVNode("span", null, [
                                          _cache[32] || (_cache[32] = _createTextVNode("实时 ", -1)),
                                          _createElementVNode("strong", null, _toDisplayString(formatUploadRate(item.upload_rate_bps)), 1)
                                        ]),
                                        _createElementVNode("span", null, [
                                          _createTextVNode(_toDisplayString(item.type === 'transmission' ? 'Session 全局上限' : 'QB 全局上限') + " ", 1),
                                          _createElementVNode("strong", null, _toDisplayString(item.total_limit_kib) + " KiB/s", 1)
                                        ]),
                                        _createElementVNode("span", null, [
                                          _cache[33] || (_cache[33] = _createTextVNode("受限任务 ", -1)),
                                          _createElementVNode("strong", null, _toDisplayString(item.managed_torrents || 0), 1)
                                        ]),
                                        _createElementVNode("span", null, [
                                          _cache[34] || (_cache[34] = _createTextVNode("宽限任务 ", -1)),
                                          _createElementVNode("strong", null, _toDisplayString(item.grace_torrents || 0), 1)
                                        ])
                                      ]),
                                      (item.error)
                                        ? (_openBlock(), _createElementBlock("div", _hoisted_54, _toDisplayString(item.error), 1))
                                        : _createCommentVNode("", true)
                                    ]))
                                  }), 128))
                                ]))
                              : (_openBlock(), _createElementBlock("div", _hoisted_55, "当前没有启用的限速下载器")),
                            _cache[39] || (_cache[39] = _createElementVNode("div", { class: "dm-runtime-subtitle mt-4" }, "受限站点", -1)),
                            (uploadLimitSiteRows.value.length)
                              ? (_openBlock(), _createElementBlock("div", _hoisted_56, [
                                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(uploadLimitSiteRows.value, (item) => {
                                    return (_openBlock(), _createElementBlock("div", {
                                      key: item.key,
                                      class: "dm-upload-site-status-row"
                                    }, [
                                      _createElementVNode("div", _hoisted_57, [
                                        _createElementVNode("strong", _hoisted_58, _toDisplayString(item.name), 1),
                                        _createElementVNode("div", _hoisted_59, _toDisplayString(item.torrent_count) + " 个任务 · " + _toDisplayString(item.downloaders?.join('、')), 1)
                                      ]),
                                      _createElementVNode("span", _hoisted_60, [
                                        _cache[35] || (_cache[35] = _createTextVNode("实时 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(formatUploadRate(item.upload_rate_bps)), 1)
                                      ]),
                                      _createElementVNode("span", _hoisted_61, [
                                        _cache[36] || (_cache[36] = _createTextVNode("站点额度 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(item.allocated_kib) + " KiB/s", 1)
                                      ]),
                                      _createElementVNode("span", _hoisted_62, [
                                        _cache[37] || (_cache[37] = _createTextVNode("站点上限 ", -1)),
                                        _createElementVNode("strong", null, _toDisplayString(item.limit_kib) + " KiB/s", 1)
                                      ])
                                    ]))
                                  }), 128))
                                ]))
                              : (_openBlock(), _createElementBlock("div", _hoisted_63, "当前没有填写正数上限的受限站点"))
                          ], 512), [
                            [_vShow, uploadLimitDetailsExpanded.value]
                          ])
                        ]),
                        _: 1
                      })
                    ])
                  ]),
                  _createElementVNode("section", _hoisted_64, [
                    _cache[40] || (_cache[40] = _createElementVNode("div", { class: "dm-section-heading" }, [
                      _createElementVNode("div", null, [
                        _createElementVNode("div", { class: "dm-section-title" }, "功能状态")
                      ]),
                      _createElementVNode("span", { class: "dm-eyebrow" }, "8 个模块 · 快速直达")
                    ], -1)),
                    _createElementVNode("div", _hoisted_65, [
                      (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(overviewFeatureCards.value, (card) => {
                        return (_openBlock(), _createElementBlock("div", {
                          key: card.title,
                          title: card.hint,
                          class: _normalizeClass(["dm-feature-card", { 'dm-feature-card--link': featureCanNavigate(card) }]),
                          role: featureCanNavigate(card) ? 'button' : undefined,
                          tabindex: featureCanNavigate(card) ? 0 : undefined,
                          "aria-label": featureCanNavigate(card) ? '查看' + card.title : undefined,
                          onClick: $event => (openFeatureCard(card)),
                          onKeydown: [
                            _withKeys($event => (openFeatureCard(card)), ["enter"]),
                            _withKeys(_withModifiers($event => (openFeatureCard(card)), ["prevent"]), ["space"])
                          ]
                        }, [
                          _createElementVNode("span", _hoisted_67, [
                            _createVNode(_component_VIcon, {
                              icon: card.icon,
                              size: "17"
                            }, null, 8, ["icon"])
                          ]),
                          _createElementVNode("div", _hoisted_68, [
                            _createElementVNode("div", _hoisted_69, _toDisplayString(card.title), 1),
                            _createElementVNode("div", {
                              class: "dm-feature-desc",
                              title: card.desc
                            }, _toDisplayString(card.desc), 9, _hoisted_70)
                          ]),
                          _createElementVNode("div", _hoisted_71, [
                            (card.status)
                              ? (_openBlock(), _createBlock(_component_VChip, {
                                  key: 0,
                                  class: "dm-feature-status",
                                  size: "x-small",
                                  variant: "tonal",
                                  color: card.status.color
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode(_toDisplayString(card.status.label), 1)
                                  ]),
                                  _: 2
                                }, 1032, ["color"]))
                              : _createCommentVNode("", true),
                            _createElementVNode("span", _hoisted_72, [
                              (featureCanNavigate(card))
                                ? (_openBlock(), _createBlock(_component_VIcon, {
                                    key: 0,
                                    icon: "mdi-chevron-right",
                                    size: "18",
                                    color: "primary",
                                    "aria-hidden": "true"
                                  }))
                                : _createCommentVNode("", true)
                            ])
                          ])
                        ], 42, _hoisted_66))
                      }), 128))
                    ])
                  ])
                ]))
              : (activeTab.value === 'reseed')
                ? (_openBlock(), _createElementBlock("section", _hoisted_73, [
                    _createVNode(ReseedTask, {
                      ref_key: "reseedPane",
                      ref: reseedPane,
                      "can-manage": canManage.value,
                      api: props.api,
                      "plugin-id": props.pluginId
                    }, null, 8, ["can-manage", "api", "plugin-id"])
                  ]))
                : (activeTab.value === 'sync_delete')
                  ? (_openBlock(), _createElementBlock("section", _hoisted_74, [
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
                    ? (_openBlock(), _createElementBlock("section", _hoisted_75, [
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
                          key: 8,
                          ref_key: "namingHistoryPanel",
                          ref: namingHistoryPanel,
                          pagination: _unref(namingHistory).state,
                          label: "命名记录",
                          title: "命名记录",
                          subtitle: `共 ${_unref(namingHistory).state.total} 条记录`,
                          onPage: _cache[7] || (_cache[7] = $event => (loadHistory($event, true))),
                          onRetry: _unref(namingHistory).retry,
                          onPageSize: _unref(namingHistory).changePageSize
                        }, {
                          tools: _withCtx(() => [
                            _createVNode(_component_VBtn, {
                              disabled: recordActionDisabled.value,
                              variant: "tonal",
                              size: "small",
                              "prepend-icon": "mdi-auto-fix",
                              class: "text-none",
                              onClick: doRetryRenames,
                              loading: retrying.value
                            }, {
                              default: _withCtx(() => [...(_cache[42] || (_cache[42] = [
                                _createTextVNode("批量补刀", -1)
                              ]))]),
                              _: 1
                            }, 8, ["disabled", "loading"])
                          ]),
                          default: _withCtx(() => [
                            (_unref(namingHistory).state.data && records.value.length === 0)
                              ? (_openBlock(), _createElementBlock("div", _hoisted_76, [
                                  _createVNode(_component_VIcon, {
                                    icon: "mdi-history",
                                    size: "48",
                                    color: "grey-lighten-1",
                                    class: "mb-2"
                                  }),
                                  _cache[43] || (_cache[43] = _createElementVNode("div", null, "暂无命名记录", -1))
                                ]))
                              : (_openBlock(), _createElementBlock("div", _hoisted_77, [
                                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(records.value, (r) => {
                                    return (_openBlock(), _createBlock(_sfc_main$4, {
                                      key: props.pluginId + ':' + r.hash,
                                      time: _unref(formatHistoryTime)(r.time),
                                      name: r.after_name || r.original_name || r.hash,
                                      subtitle: !r.success ? r.reason : r.original_name && r.after_name !== r.original_name ? '原名：' + r.original_name : '',
                                      status: r.success ? '成功' : '失败',
                                      color: r.success ? 'success' : 'error'
                                    }, {
                                      default: _withCtx(() => [
                                        _createElementVNode("dl", _hoisted_78, [
                                          _cache[45] || (_cache[45] = _createElementVNode("dt", null, "原始名称", -1)),
                                          _createElementVNode("dd", null, _toDisplayString(r.original_name || '—'), 1),
                                          _cache[46] || (_cache[46] = _createElementVNode("dt", null, "命名后", -1)),
                                          _createElementVNode("dd", null, _toDisplayString(r.after_name || '—'), 1),
                                          (!r.success && r.reason)
                                            ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                                                _cache[44] || (_cache[44] = _createElementVNode("dt", null, "原因", -1)),
                                                _createElementVNode("dd", _hoisted_79, _toDisplayString(r.reason), 1)
                                              ], 64))
                                            : _createCommentVNode("", true)
                                        ]),
                                        _createElementVNode("div", _hoisted_80, [
                                          _createVNode(_component_VBtn, {
                                            disabled: recordActionDisabled.value,
                                            size: "small",
                                            variant: "tonal",
                                            color: "primary",
                                            "prepend-icon": "mdi-auto-fix",
                                            onClick: $event => (doRetryRename(r.hash)),
                                            loading: retryingHash.value === r.hash
                                          }, {
                                            default: _withCtx(() => [...(_cache[47] || (_cache[47] = [
                                              _createTextVNode("命名补刀", -1)
                                            ]))]),
                                            _: 1
                                          }, 8, ["disabled", "onClick", "loading"]),
                                          (r.success)
                                            ? (_openBlock(), _createBlock(_component_VBtn, {
                                                key: 0,
                                                disabled: recordActionDisabled.value,
                                                size: "small",
                                                variant: "tonal",
                                                color: "warning",
                                                "prepend-icon": "mdi-undo",
                                                loading: recordAction.value?.kind === 'recovery' && recordAction.value.hash === r.hash,
                                                onClick: $event => (doRecovery(r.hash))
                                              }, {
                                                default: _withCtx(() => [...(_cache[48] || (_cache[48] = [
                                                  _createTextVNode("恢复原名", -1)
                                                ]))]),
                                                _: 1
                                              }, 8, ["disabled", "loading", "onClick"]))
                                            : _createCommentVNode("", true),
                                          _createVNode(_component_VBtn, {
                                            disabled: recordActionDisabled.value,
                                            size: "small",
                                            variant: "text",
                                            color: "error",
                                            "prepend-icon": "mdi-delete-outline",
                                            loading: recordAction.value?.kind === 'delete' && recordAction.value.hash === r.hash,
                                            onClick: $event => (requestRecordDeletion(r))
                                          }, {
                                            default: _withCtx(() => [...(_cache[49] || (_cache[49] = [
                                              _createTextVNode("删除记录", -1)
                                            ]))]),
                                            _: 1
                                          }, 8, ["disabled", "loading", "onClick"])
                                        ])
                                      ]),
                                      _: 2
                                    }, 1032, ["time", "name", "subtitle", "status", "color"]))
                                  }), 128))
                                ]))
                          ]),
                          _: 1
                        }, 8, ["pagination", "subtitle", "onRetry", "onPageSize"]))
                      : (activeTab.value === 'archive')
                        ? (_openBlock(), _createBlock(_sfc_main$3, {
                            key: 9,
                            ref_key: "archiveHistoryPanel",
                            ref: archiveHistoryPanel,
                            pagination: _unref(archiveHistory).state,
                            label: "归档记录",
                            title: "归档记录",
                            subtitle: `共 ${_unref(archiveHistory).state.total} 条记录`,
                            onPage: _cache[8] || (_cache[8] = $event => (loadArchive($event, true))),
                            onRetry: _unref(archiveHistory).retry,
                            onPageSize: _unref(archiveHistory).changePageSize
                          }, {
                            default: _withCtx(() => [
                              (_unref(archiveHistory).state.data && archiveRecords.value.length === 0)
                                ? (_openBlock(), _createElementBlock("div", _hoisted_81, [
                                    _createVNode(_component_VIcon, {
                                      icon: "mdi-archive-outline",
                                      size: "48",
                                      color: "grey-lighten-1",
                                      class: "mb-2"
                                    }),
                                    _cache[50] || (_cache[50] = _createElementVNode("div", null, "暂无归档记录", -1))
                                  ]))
                                : (_openBlock(), _createElementBlock("div", _hoisted_82, [
                                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(archiveRecords.value, (r) => {
                                      return (_openBlock(), _createBlock(_sfc_main$4, {
                                        key: props.pluginId + ':' + r.hash,
                                        time: _unref(formatHistoryTime)(r.archived_at || r.last_failed_at),
                                        name: r.name || r.hash,
                                        subtitle: [`失败 ${r.fail_count || 0} 次`, r.archive_reason || r.reason].filter(Boolean).join(' · '),
                                        status: r.category_label || r.category,
                                        color: "warning"
                                      }, {
                                        default: _withCtx(() => [
                                          _createElementVNode("dl", _hoisted_83, [
                                            _cache[51] || (_cache[51] = _createElementVNode("dt", null, "失败次数", -1)),
                                            _createElementVNode("dd", null, _toDisplayString(r.fail_count || 0), 1),
                                            _cache[52] || (_cache[52] = _createElementVNode("dt", null, "归档原因", -1)),
                                            _createElementVNode("dd", null, _toDisplayString(r.archive_reason || r.reason || '—'), 1)
                                          ]),
                                          _createElementVNode("div", _hoisted_84, [
                                            _createVNode(_component_VBtn, {
                                              size: "small",
                                              variant: "tonal",
                                              color: "primary",
                                              "prepend-icon": "mdi-auto-fix",
                                              onClick: $event => (doRetryRename(r.hash)),
                                              loading: retryingHash.value === r.hash,
                                              disabled: recordActionDisabled.value
                                            }, {
                                              default: _withCtx(() => [...(_cache[53] || (_cache[53] = [
                                                _createTextVNode("命名补刀", -1)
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
                                              disabled: recordActionDisabled.value
                                            }, {
                                              default: _withCtx(() => [...(_cache[54] || (_cache[54] = [
                                                _createTextVNode("恢复记录", -1)
                                              ]))]),
                                              _: 1
                                            }, 8, ["onClick", "loading", "disabled"]),
                                            _createVNode(_component_VBtn, {
                                              size: "small",
                                              variant: "text",
                                              color: "error",
                                              "prepend-icon": "mdi-delete-outline",
                                              onClick: $event => (requestRecordDeletion(r, true)),
                                              loading: deletingHash.value === r.hash,
                                              disabled: recordActionDisabled.value
                                            }, {
                                              default: _withCtx(() => [...(_cache[55] || (_cache[55] = [
                                                _createTextVNode("删除记录", -1)
                                              ]))]),
                                              _: 1
                                            }, 8, ["onClick", "loading", "disabled"])
                                          ])
                                        ]),
                                        _: 2
                                      }, 1032, ["time", "name", "subtitle", "status"]))
                                    }), 128))
                                  ]))
                            ]),
                            _: 1
                          }, 8, ["pagination", "subtitle", "onRetry", "onPageSize"]))
                        : _createCommentVNode("", true)
      ], 2)
    ]),
    _createVNode(_component_VDialog, {
      "model-value": Boolean(recordDeletionTarget.value),
      "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => (!$event && !recordAction.value && !deletingHash.value && (recordDeletionTarget.value = null))),
      persistent: Boolean(recordAction.value || deletingHash.value),
      "max-width": "560",
      scrollable: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, { class: "dm-ui" }, {
          default: _withCtx(() => [
            _createVNode(_component_VCardTitle, { class: "dm-dialog-title dm-dialog-heading" }, {
              default: _withCtx(() => [
                _cache[56] || (_cache[56] = _createTextVNode("确认删除记录", -1)),
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭",
                  disabled: Boolean(recordAction.value || deletingHash.value),
                  onClick: _cache[9] || (_cache[9] = $event => (recordDeletionTarget.value = null))
                }, null, 8, ["disabled"])
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardText, { class: "dm-dialog-body" }, {
              default: _withCtx(() => [
                _createElementVNode("p", null, _toDisplayString(recordDeletionTarget.value?.name), 1),
                _createElementVNode("p", null, "只删除这条" + _toDisplayString(recordDeletionTarget.value?.archive ? '归档' : '命名') + "记录，不删除种子或下载数据。删除无法撤销，这条记录的补刀与恢复入口也会消失。", 1),
                (actionMsg.value && !actionOk.value)
                  ? (_openBlock(), _createBlock(_component_VAlert, {
                      key: 0,
                      type: "error",
                      variant: "tonal",
                      density: "compact"
                    }, {
                      default: _withCtx(() => [
                        _createTextVNode(_toDisplayString(actionMsg.value), 1)
                      ]),
                      _: 1
                    }))
                  : _createCommentVNode("", true)
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, { class: "dm-dialog-actions" }, {
              default: _withCtx(() => [
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  disabled: Boolean(recordAction.value || deletingHash.value),
                  onClick: _cache[10] || (_cache[10] = $event => (recordDeletionTarget.value = null))
                }, {
                  default: _withCtx(() => [...(_cache[57] || (_cache[57] = [
                    _createTextVNode("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode(_component_VBtn, {
                  color: "error",
                  variant: "flat",
                  disabled: recordActionDisabled.value,
                  loading: Boolean(recordAction.value || deletingHash.value),
                  onClick: confirmRecordDeletion
                }, {
                  default: _withCtx(() => [...(_cache[58] || (_cache[58] = [
                    _createTextVNode("确认删除", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled", "loading"])
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["model-value", "persistent"])
  ], 2))
}
}

};

const _sfc_main = createHostEntry(_sfc_main$1, { closeContainer: true });

export { _sfc_main as default };
