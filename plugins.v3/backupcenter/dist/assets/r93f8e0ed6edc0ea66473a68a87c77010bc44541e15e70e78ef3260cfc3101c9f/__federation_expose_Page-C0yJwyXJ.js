import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc, u as usePluginHost, a as getPluginApi, i as isRequestCancellation, d as downloadBackup, p as postPluginApi } from './_plugin-vue_export-helper-DUhoRlXx.js';

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,unref:_unref,withCtx:_withCtx,vShow:_vShow,withDirectives:_withDirectives,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,withModifiers:_withModifiers,withKeys:_withKeys,normalizeClass:_normalizeClass,mergeProps:_mergeProps,normalizeStyle:_normalizeStyle} = await importShared('vue');


const _hoisted_1 = { class: "bc-toolbar-actions" };
const _hoisted_2 = { class: "bc-progress-slot" };
const _hoisted_3 = { class: "bc-body" };
const _hoisted_4 = {
  class: "bc-nav",
  "aria-label": "详情导航"
};
const _hoisted_5 = { class: "bc-heading" };
const _hoisted_6 = { key: 0 };
const _hoisted_7 = {
  key: 2,
  class: "bc-empty"
};
const _hoisted_8 = {
  key: 0,
  class: "bc-stat-grid",
  "aria-label": "备份统计"
};
const _hoisted_9 = { class: "bc-stat" };
const _hoisted_10 = { class: "bc-stat" };
const _hoisted_11 = { class: "bc-stat" };
const _hoisted_12 = { key: 0 };
const _hoisted_13 = { class: "bc-route-grid" };
const _hoisted_14 = {
  key: 0,
  class: "bc-route-actions"
};
const _hoisted_15 = {
  key: 0,
  class: "bc-heading"
};
const _hoisted_16 = {
  key: 0,
  class: "bc-empty"
};
const _hoisted_17 = ["aria-label", "onClick", "onKeydown"];
const _hoisted_18 = ["aria-label", "onClick", "onKeydown"];
const _hoisted_19 = ["title"];
const _hoisted_20 = { class: "bc-row-actions" };
const _hoisted_21 = {
  key: 1,
  class: "bc-pager"
};
const _hoisted_22 = { "aria-live": "polite" };
const _hoisted_23 = { class: "bc-facts" };
const _hoisted_24 = { class: "bc-facts" };
const _hoisted_25 = { class: "bc-section-label" };
const _hoisted_26 = { class: "bc-section-label" };
const _hoisted_27 = {
  key: 1,
  class: "bc-scope-groups"
};
const _hoisted_28 = { class: "bc-scope-group" };
const _hoisted_29 = { class: "bc-scope-group" };
const _hoisted_30 = {
  key: 2,
  class: "bc-scope-groups"
};
const _hoisted_31 = { class: "bc-scope-group" };
const _hoisted_32 = { class: "bc-scope-group" };
const _hoisted_33 = ["title"];
const _hoisted_34 = { class: "bc-preview-grid" };
const _hoisted_35 = { class: "bc-section-label mt-5" };
const _hoisted_36 = { class: "bc-scope-groups" };
const _hoisted_37 = { class: "bc-scope-group" };
const _hoisted_38 = { class: "bc-scope-group" };
const _hoisted_39 = {
  key: 0,
  class: "bc-muted"
};
const _hoisted_40 = {
  key: 0,
  class: "bc-selection"
};
const _hoisted_41 = ["title"];
const _hoisted_42 = {
  key: 0,
  class: "bc-selection-count"
};
const _hoisted_43 = ["title"];
const _hoisted_44 = { class: "bc-guide-layout bc-dialog-scroll" };
const _hoisted_45 = { class: "bc-guide-text" };
const _hoisted_46 = { class: "bc-guide-text" };

const {computed,onBeforeUnmount,onDeactivated,onMounted,reactive,ref,shallowRef,watch} = await importShared('vue');

const rowHeight = 54;

const _sfc_main = {
  __name: 'Page',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'BackupCenter' },
  sourcePluginId: { type: String, default: '' },
  navKey: { type: String, default: 'main' },
  refreshKey: { type: Number, default: 0 },
  showClose: { type: Boolean, default: true },
  showSettings: { type: Boolean, default: false },
  show_switch: { type: Boolean, default: false },
},
  emits: ['close', 'switch', 'layout'],
  setup(__props, { emit: __emit }) {

const props = __props;
const host = usePluginHost(props, { onResume: refreshAll, onBack: closeTopDialog });
const requestSequences = { loadOverview: 0, loadLogs: 0, createBackup: 0, verifyBackup: 0, deleteBackup: 0, exportBackup: 0, showGuide: 0 };
const emit = __emit;

const activeTab = ref('overview');
const loading = ref(false);
const logsLoading = ref(false);
const hasLoadedOverview = ref(false);
const hasLoadedLogs = ref(false);
const overviewError = ref('');
const logsError = ref('');
const actionLoading = ref('');
const overview = ref({ backups: [], installed_plugin_ids: [], plugin_options: [] });
const logs = ref([]);
const selectedBackupId = ref('');
const preview = ref(null);
const previewTarget = shallowRef(null);
const restoreSubmitting = ref(false);
const guide = ref(null);
const createDialog = ref(false);
const restoreDialog = ref(false);
const guideDialog = ref(false);
const backupDetailDialog = ref(false);
const logDetailDialog = ref(false);
const backupDetail = ref(null);
const logDetail = ref(null);
const feedback = reactive({ show: false, message: '', color: 'success' });
const createForm = reactive({
  target: 'plugin',
  pluginId: '',
  pluginSelection: {
    configuration: false,
    data: false,
  },
  moviepilotSelection: {
    mp_settings: false,
    app_env: false,
    plugin_settings: false,
    cookies: false,
    plugin_data: false,
    plugin_files: false,
  },
});
const restoreForm = reactive({
  password: '',
  pluginIds: [],
  selection: {
    mpSettings: false,
    pluginSettings: false,
    pluginData: false,
  },
});
const pageRoot = ref(null);
const listViewport = ref(null);
const restoreSelect = ref(null);
const listHeight = ref(0);
const containerWidth = ref(Infinity);
const viewportWidth = ref(Infinity);
const fieldWidth = ref(Infinity);
let observer;
let previewRevision = 0;
let pageDisposed = false;

function invalidateRestorePreview() {
  previewRevision += 1;
  preview.value = null;
  previewTarget.value = null;
  restoreDialog.value = false;
  if (actionLoading.value.startsWith('preview:')) actionLoading.value = '';
}

function isCurrentPreview(target) {
  return host.active && !pageDisposed && target?.owner?.current() && target?.revision === previewRevision
    && target.api === host.api && target.pluginId === host.pluginId
    && target.backupId === selectedBackupId.value
}

watch([selectedBackupId, () => host.sdk, () => host.pluginId, () => host.api], invalidateRestorePreview, { flush: 'sync' });

const tabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' },
  { key: 'backups', title: '备份记录', icon: 'mdi-archive-outline' },
  { key: 'restore', title: '恢复中心', icon: 'mdi-database-arrow-left-outline' },
  { key: 'logs', title: '运行日志', icon: 'mdi-text-box-search-outline' },
];
const settingsShortcutVisible = computed(() => props.showSettings || props.show_switch);
const backups = computed(() => overview.value?.backups || []);
const totalSize = computed(() => backups.value.every(item => item.package_size != null)
  ? formatSize(backups.value.reduce((sum, item) => sum + Number(item.package_size), 0)) : '—');
const narrow = computed(() => containerWidth.value <= 760 || viewportWidth.value <= 760);
const selectionLimit = computed(() => fieldWidth.value <= 320 || narrow.value ? 1 : 3);
const hiddenCount = computed(() => Math.max(0, restoreForm.pluginIds.length - selectionLimit.value));
const pageNumbers = reactive({ backups: 1, logs: 1 });
const isHistory = computed(() => activeTab.value === 'backups' || activeTab.value === 'logs');
const historyItems = computed(() => activeTab.value === 'logs' ? logs.value : backups.value);
const pageSize = computed(() => narrow.value ? 10 : Math.max(1, Math.floor(listHeight.value / rowHeight)));
const pageCount = computed(() => Math.max(1, Math.ceil(historyItems.value.length / pageSize.value)));
const pageNumber = computed(() => Math.min(pageNumbers[activeTab.value] || 1, pageCount.value));
const visibleItems = computed(() => {
  if (!isHistory.value) return backups.value.slice(0, 3)
  const start = (pageNumber.value - 1) * pageSize.value;
  return historyItems.value.slice(start, start + pageSize.value)
});
function changePage(number) {
  if (!isHistory.value) return
  pageNumbers[activeTab.value] = Math.min(pageCount.value, Math.max(1, number));
  if (listViewport.value) listViewport.value.scrollTop = 0;
}
watch([pageCount, activeTab], () => {
  if (isHistory.value) pageNumbers[activeTab.value] = pageNumber.value;
});
function measureLayout() {
  if (typeof window !== 'undefined') viewportWidth.value = window.innerWidth;
  const width = pageRoot.value?.getBoundingClientRect?.().width;
  if (width > 0) containerWidth.value = width;
  const height = listViewport.value?.clientHeight;
  if (height > 0) listHeight.value = height;
  const field = restoreSelect.value?.$el?.querySelector?.('.v-field');
  fieldWidth.value = field?.getBoundingClientRect?.().width || Infinity;
}
function observeLayout() {
  observer?.disconnect();
  if (pageDisposed) return
  measureLayout();
  if (typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(measureLayout);
  const field = restoreSelect.value?.$el?.querySelector?.('.v-field');
  for (const element of [pageRoot.value, listViewport.value, field]) if (element) observer.observe(element);
}
watch([pageRoot, listViewport, restoreSelect, activeTab], observeLayout, { flush: 'post' });

function closeTopDialog() {
  if (restoreSubmitting.value || (createDialog.value && actionLoading.value === 'create')) return true
  for (const dialog of [guideDialog, restoreDialog, createDialog, logDetailDialog, backupDetailDialog]) {
    if (!dialog.value) continue
    dialog.value = false;
    return true
  }
  return false
}
function openDetail(item) {
  if (activeTab.value === 'logs') {
    logDetail.value = item;
    logDetailDialog.value = true;
  } else {
    backupDetail.value = item;
    backupDetailDialog.value = true;
  }
}
const backupOptions = computed(() => backups.value.map(item => ({
  title: backupOptionTitle(item),
  value: item.backup_id,
})));
const selectedBackup = computed(() => (
  backups.value.find(item => item.backup_id === selectedBackupId.value) || null
));
const selectedBackupLabel = computed(() => (
  selectedBackup.value ? backupDisplayName(selectedBackup.value) : selectedBackupId.value
));
const createPluginOptions = computed(() => {
  const options = overview.value?.plugin_options || [];
  if (options.length) return options
  return (overview.value?.installed_plugin_ids || []).map(value => ({ title: value, value }))
});
const pluginTitleById = computed(() => new Map(
  createPluginOptions.value.map(item => [item.value, item.title]),
));
const restorePluginOptions = computed(() => (
  (preview.value?.manifest?.selected_plugins || []).length
    ? preview.value.manifest.selected_plugins.map(item => ({
      title: item.name || pluginTitleById.value.get(item.id) || item.id,
      value: item.id,
    }))
    : (preview.value?.manifest?.selected_plugin_ids || []).map(value => ({
      title: pluginTitleById.value.get(value) || value,
      value,
    }))
 ).filter(item => !(preview.value?.excluded_plugin_ids || []).includes(item.value)));
const createSelection = computed(() => (
  createForm.target === 'plugin' ? createForm.pluginSelection : createForm.moviepilotSelection
));
const createScopeCount = computed(() => Object.values(createSelection.value).filter(Boolean).length);
const createReady = computed(() => (
  createScopeCount.value > 0
  && (createForm.target === 'moviepilot' || Boolean(createForm.pluginId))
));
const restoreScopeCount = computed(() => Object.values(restoreForm.selection).filter(Boolean).length);
const restoreNeedsPlugins = computed(() => (
  restoreForm.selection.pluginSettings || restoreForm.selection.pluginData
));
const restoreAvailable = computed(() => {
  const scope = preview.value?.manifest?.scope || {};
  return {
    mpSettings: Boolean(scope.mp_settings),
    pluginSettings: Boolean(scope.plugin_settings),
    pluginData: Boolean(scope.plugin_data || scope.plugin_files),
  }
});
const restoreReady = computed(() => (
  Boolean(preview.value?.online_restore_allowed)
  && isCurrentPreview(previewTarget.value)
  && !restoreSubmitting.value
  && restoreScopeCount.value > 0
  && (!restoreNeedsPlugins.value || restoreForm.pluginIds.length > 0)
));
const restoreDisabledReason = computed(() => {
  if (restoreSubmitting.value) return '恢复正在执行'
  if (!preview.value?.online_restore_allowed) return '主版本不兼容，不能在线恢复'
  if (!isCurrentPreview(previewTarget.value)) return '请重新预检这份备份'
  if (!restoreScopeCount.value) return '请先选择恢复内容'
  if (restoreNeedsPlugins.value && !restoreForm.pluginIds.length) return '请选择要恢复的插件'
  return ''
});

function notify(message, color = 'success') {
  feedback.show = true;
  feedback.message = message;
  feedback.color = color;
}

function formatDate(value) {
  if (value == null || value === '') return '—'
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—'
  const pad = number => String(number).padStart(2, '0');
  return `${String(date.getFullYear()).padStart(4, '0')}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function formatSize(bytes) {
  if (bytes == null || !Number.isFinite(Number(bytes))) return '—'
  const size = Number(bytes || 0);
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function formatDuration(milliseconds) {
  if (milliseconds == null || !Number.isFinite(Number(milliseconds))) return '—'
  const duration = Number(milliseconds || 0);
  if (duration < 1000) return `${duration} ms`
  if (duration < 60000) return `${(duration / 1000).toFixed(1)} 秒`
  return `${(duration / 60000).toFixed(1)} 分钟`
}

function operationLabel(operation) {
  return {
    automatic_backup: '自动备份',
    manual_backup: '手动备份',
    verify_backup: '备份校验',
    delete_backup: '删除备份',
    restore_logical: '在线恢复',
  }[operation] || '备份中心操作'
}

function backupKindLabel(kind) {
  return {
    automatic: '自动备份',
    emergency: '恢复前应急备份',
    manual: '手动备份',
  }[kind] || '备份'
}

function backupDisplayName(item = {}) {
  const explicitName = String(item.display_name || '').trim();
  return explicitName || `${backupKindLabel(item.backup_kind)} · ${formatDate(item.created_at)}`
}

function backupOptionTitle(item = {}) {
  return backupDisplayName(item)
}

function backupDownloadName(item = {}) {
  return backupDisplayName(item)
}

function scopeLabels(scope = {}) {
  const labels = {
    mp_settings: 'MP 设置',
    plugin_settings: '插件设置',
    plugin_data: '插件数据',
    plugin_files: '插件文件和缓存',
    app_env: '环境变量',
    cookies: '登录 Cookie',
  };
  return Object.entries(scope).filter(([, enabled]) => enabled).map(([key]) => labels[key])
}

async function loadOverview() {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.loadOverview;
  const current = () => owner.current() && sequence === requestSequences.loadOverview;
  loading.value = true;
  overviewError.value = '';
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, 'overview') || {};
    if (!current()) return
    overview.value = result;
    hasLoadedOverview.value = true;
    if (!selectedBackup.value) selectedBackupId.value = backups.value[0]?.backup_id || '';
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    overviewError.value = error.message || '备份概览加载失败';
  } finally {
    if (!current()) return
    loading.value = false;
  }
}

async function loadLogs() {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.loadLogs;
  const current = () => owner.current() && sequence === requestSequences.loadLogs;
  logsLoading.value = true;
  logsError.value = '';
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, 'logs') || {};
    if (!current()) return
    logs.value = Array.isArray(result.logs) ? result.logs : [];
    hasLoadedLogs.value = true;
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    logsError.value = error.message || '运行日志加载失败';
  } finally {
    if (!current()) return
    logsLoading.value = false;
  }
}

async function refreshAll() {
  await Promise.all([loadOverview(), loadLogs()]);
}

function openCreate() {
  createForm.target = 'plugin';
  createForm.pluginId = '';
  Object.keys(createForm.pluginSelection).forEach(key => { createForm.pluginSelection[key] = false; });
  Object.keys(createForm.moviepilotSelection).forEach(key => { createForm.moviepilotSelection[key] = false; });
  createDialog.value = true;
}

async function createBackup() {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.createBackup;
  const current = () => owner.current() && sequence === requestSequences.createBackup;
  if (!createScopeCount.value) {
    notify(createForm.target === 'plugin' ? '至少选择配置或数据中的一项' : '至少选择一项备份内容', 'warning');
    return
  }
  if (createForm.target === 'plugin' && !createForm.pluginId) {
    notify('请选择一个插件', 'warning');
    return
  }
  actionLoading.value = 'create';
  try {
    const result = await postPluginApi(owner.api, owner.pluginId, 'backups', {
      target: createForm.target,
      plugin_ids: createForm.target === 'plugin' ? [createForm.pluginId] : [],
      selection: { ...createSelection.value },
    });
    if (!current()) return
    createDialog.value = false;
    selectedBackupId.value = result.backup_id;
    notify(result.encrypted ? '加密备份已创建，可校验并下载' : '未加密备份已创建，可校验并下载');
    await loadOverview();
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '创建备份失败', 'error');
  } finally {
    if (!current()) return
    actionLoading.value = '';
    await loadLogs();
  }
}

async function verifyBackup(backupId) {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.verifyBackup;
  const current = () => owner.current() && sequence === requestSequences.verifyBackup;
  actionLoading.value = `verify:${backupId}`;
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, `backups/${encodeURIComponent(backupId)}/verify`);
    if (!current()) return
    notify(`校验通过，共验证 ${result.verified_files?.length || 0} 个文件`);
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '备份校验失败', 'error');
  } finally {
    if (!current()) return
    actionLoading.value = '';
    await loadLogs();
  }
}

async function deleteBackup(backupId) {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.deleteBackup;
  const current = () => owner.current() && sequence === requestSequences.deleteBackup;
  const item = backups.value.find(backup => backup.backup_id === backupId);
  try {
    if (!await host.confirm(`确认删除“${backupDisplayName(item)}”？此操作不可撤销。`, message => typeof window !== 'undefined' && window.confirm(message))) return
    if (!current()) return
    actionLoading.value = `delete:${backupId}`;
    await postPluginApi(owner.api, owner.pluginId, `backups/${encodeURIComponent(backupId)}/delete`);
    if (!current()) return
    if (selectedBackupId.value === backupId) selectedBackupId.value = '';
    if (backupDetail.value?.backup_id === backupId) backupDetailDialog.value = false;
    notify('备份已删除');
    await loadOverview();
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '备份删除失败', 'error');
  } finally {
    if (!current()) return
    actionLoading.value = '';
    await loadLogs();
  }
}

async function exportBackup(backupId) {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.exportBackup;
  const current = () => owner.current() && sequence === requestSequences.exportBackup;
  actionLoading.value = `export:${backupId}`;
  try {
    const item = backups.value.find(backup => backup.backup_id === backupId);
    const outcome = await downloadBackup(
      owner.api,
      owner.pluginId,
      encodeURIComponent(backupId),
      backupDownloadName(item || { backup_id: backupId }),
      current,
      owner.sdk,
    );
    if (!current()) return
    if (outcome === 'cancelled' || outcome === 'stale') return
    notify(outcome === 'shared' ? '备份包已交给所选保存或分享目标' : '备份包下载已开始');
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '备份包下载失败', 'error');
  } finally {
    if (!current()) return
    actionLoading.value = '';
  }
}

async function showGuide(backupId) {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.showGuide;
  const current = () => owner.current() && sequence === requestSequences.showGuide;
  actionLoading.value = `guide:${backupId}`;
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, `backups/${encodeURIComponent(backupId)}/guide`);
    if (!current()) return
    guide.value = result;
    selectedBackupId.value = backupId;
    backupDetailDialog.value = false;
    guideDialog.value = true;
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    notify(error.message || '恢复教程读取失败', 'error');
  } finally {
    if (!current()) return
    actionLoading.value = '';
  }
}

async function prepareRestore(backupId) {
  if (!host.active || pageDisposed || restoreSubmitting.value) return
  selectedBackupId.value = backupId;
  invalidateRestorePreview();
  const target = { owner: host.capture(), backupId, api: host.api, pluginId: host.pluginId, revision: previewRevision };
  actionLoading.value = `preview:${backupId}`;
  try {
    const result = await getPluginApi(target.api, target.pluginId, `backups/${encodeURIComponent(backupId)}/preview`);
    if (!isCurrentPreview(target)) return
    if (result?.manifest?.backup_id !== backupId) throw new Error('备份预检标识不一致，请重新预检')
    preview.value = result;
    previewTarget.value = target;
    restoreForm.password = '';
    restoreForm.pluginIds = [];
    Object.keys(restoreForm.selection).forEach(key => { restoreForm.selection[key] = false; });
    backupDetailDialog.value = false;
    restoreDialog.value = true;
  } catch (error) {
    if (!isCurrentPreview(target) || isRequestCancellation(error)) return
    notify(error.message || '恢复预检失败', 'error');
  } finally {
    if (isCurrentPreview(target)) actionLoading.value = '';
  }
}

async function restoreLogical() {
  if (!host.active || pageDisposed || restoreSubmitting.value) return
  const target = previewTarget.value;
  if (!isCurrentPreview(target) || preview.value?.manifest?.backup_id !== target.backupId) {
    notify('备份选择已变化，请重新预检后恢复', 'warning');
    return
  }
  if (!preview.value?.online_restore_allowed) {
    notify('源与目标 MoviePilot 主版本不一致，在线恢复已阻断', 'error');
    return
  }
  if (!restoreScopeCount.value) {
    notify('至少选择一项在线恢复内容', 'warning');
    return
  }
  if (restoreNeedsPlugins.value && !restoreForm.pluginIds.length) {
    notify('请选择要恢复的插件', 'warning');
    return
  }
  restoreSubmitting.value = true;
  actionLoading.value = 'restore';
  try {
    const scope = preview.value?.manifest?.scope || {};
    const hasPluginSelection = restoreForm.pluginIds.length > 0;
    const result = await postPluginApi(target.api, target.pluginId, 'restore/logical', {
      backup_id: target.backupId,
      password: restoreForm.password,
      plugin_ids: restoreForm.pluginIds,
      selection: {
        mp_settings: restoreForm.selection.mpSettings && Boolean(scope.mp_settings),
        plugin_settings: restoreForm.selection.pluginSettings && hasPluginSelection && Boolean(scope.plugin_settings),
        plugin_data: restoreForm.selection.pluginData && hasPluginSelection && Boolean(scope.plugin_data),
        plugin_files: restoreForm.selection.pluginData && hasPluginSelection && Boolean(scope.plugin_files),
      },
    });
    if (!isCurrentPreview(target)) return
    restoreDialog.value = false;
    const reloaded = result.reloaded?.length
      ? `；已重载：${result.reloaded.join('、')}`
      : '';
    const reload = result.reload_required?.length
      ? `；重载失败，请检查：${result.reload_required.join('、')}`
      : '';
    const hostBackup = result.host_database_backup_name
      ? `；宿主恢复点：${result.host_database_backup_name}`
      : '';
    notify(
      `选择性恢复完成，应急备份 ${result.emergency_backup_id}${hostBackup}${reloaded}${reload}`,
      result.reload_required?.length ? 'warning' : 'success',
    );
    await loadOverview();
  } catch (error) {
    if (!isCurrentPreview(target) || isRequestCancellation(error)) return
    notify(error.message || '选择性恢复失败', 'error');
  } finally {
    if (target.owner.current()) restoreSubmitting.value = false;
    if (target.owner.current() && !pageDisposed && target.api === host.api && target.pluginId === host.pluginId) {
      if (actionLoading.value === 'restore') actionLoading.value = '';
      await loadLogs();
    }
  }
}

watch(restoreDialog, open => { if (!open) restoreForm.password = ''; }, { flush: 'sync' });
watch(() => props.navKey, key => { activeTab.value = tabs.some(item => item.key === key) ? key : 'overview'; }, { immediate: true });
watch(() => props.refreshKey, refreshAll);

watch(() => [host.sdk, host.api, host.pluginId], () => {
  invalidateRestorePreview();
  selectedBackupId.value = '';
  overview.value = { backups: [], installed_plugin_ids: [], plugin_options: [] };
  logs.value = [];
  hasLoadedOverview.value = hasLoadedLogs.value = false;
  overviewError.value = logsError.value = '';
  pageNumbers.backups = pageNumbers.logs = 1;
  backupDetailDialog.value = logDetailDialog.value = false;
  backupDetail.value = logDetail.value = null;
  guide.value = null;
  createDialog.value = guideDialog.value = false;
  feedback.show = false;
  actionLoading.value = '';
  restoreSubmitting.value = loading.value = logsLoading.value = false;
  if (host.active) void refreshAll();
}, { flush: 'sync' });

onMounted(() => {
  emit('layout', { maxWidth: '84rem' });
  observeLayout();
  if (typeof window !== 'undefined') window.addEventListener('resize', measureLayout);
  refreshAll();
});

onBeforeUnmount(() => {
  pageDisposed = true;
  invalidateRestorePreview();
  observer?.disconnect();
  if (typeof window !== 'undefined') window.removeEventListener('resize', measureLayout);
});
onDeactivated(() => {
  invalidateRestorePreview();
  restoreSubmitting.value = false;
  createDialog.value = guideDialog.value = false;
  backupDetailDialog.value = logDetailDialog.value = false;
  actionLoading.value = '';
});

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VToolbar = _resolveComponent("VToolbar");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VListItem = _resolveComponent("VListItem");
  const _component_VList = _resolveComponent("VList");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VSelect = _resolveComponent("VSelect");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VCardItem = _resolveComponent("VCardItem");
  const _component_VCardText = _resolveComponent("VCardText");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VCardTitle = _resolveComponent("VCardTitle");
  const _component_VCardSubtitle = _resolveComponent("VCardSubtitle");
  const _component_VMenu = _resolveComponent("VMenu");
  const _component_VBtnToggle = _resolveComponent("VBtnToggle");
  const _component_VCheckbox = _resolveComponent("VCheckbox");
  const _component_VTextField = _resolveComponent("VTextField");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("div", {
    ref_key: "pageRoot",
    ref: pageRoot,
    class: "bc-page bc-ui",
    style: _normalizeStyle({ '--bc-row-height': `${rowHeight}px` })
  }, [
    _createVNode(_component_VToolbar, {
      density: "comfortable",
      height: "64",
      class: "bc-toolbar"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VIcon, {
          icon: "mdi-shield-sync-outline",
          class: "bc-toolbar-brand ms-3 me-2"
        }),
        _cache[46] || (_cache[46] = _createElementVNode("div", { class: "bc-toolbar-title" }, "备份中心", -1)),
        _createVNode(_component_VSpacer),
        _createElementVNode("div", _hoisted_1, [
          _createVNode(_component_VBtn, {
            icon: "mdi-refresh",
            variant: "text",
            size: "40",
            title: "刷新",
            "aria-label": "刷新",
            loading: loading.value || logsLoading.value,
            onClick: refreshAll
          }, null, 8, ["loading"]),
          (settingsShortcutVisible.value)
            ? (_openBlock(), _createBlock(_component_VBtn, {
                key: 0,
                icon: "mdi-cog-outline",
                variant: "text",
                size: "40",
                title: "打开配置",
                "aria-label": "打开配置",
                onClick: _cache[0] || (_cache[0] = $event => (emit('switch')))
              }))
            : _createCommentVNode("", true),
          (__props.showClose)
            ? (_openBlock(), _createBlock(_component_VBtn, {
                key: 1,
                icon: "mdi-close",
                variant: "text",
                size: "40",
                title: "关闭",
                "aria-label": "关闭",
                onClick: _cache[1] || (_cache[1] = $event => (_unref(host).close(() => emit('close'))))
              }))
            : _createCommentVNode("", true)
        ])
      ]),
      _: 1
    }),
    _createVNode(_component_VDivider),
    _createElementVNode("div", _hoisted_2, [
      _withDirectives(_createVNode(_component_VProgressLinear, {
        indeterminate: "",
        height: "2",
        "aria-label": "正在处理"
      }, null, 512), [
        [_vShow, loading.value || logsLoading.value || !!actionLoading.value]
      ])
    ]),
    _createElementVNode("div", _hoisted_3, [
      _createElementVNode("nav", _hoisted_4, [
        _cache[47] || (_cache[47] = _createElementVNode("div", { class: "bc-nav-heading" }, "数据", -1)),
        _createVNode(_component_VList, {
          density: "compact",
          nav: "",
          class: "bc-nav-list"
        }, {
          default: _withCtx(() => [
            (_openBlock(), _createElementBlock(_Fragment, null, _renderList(tabs, (tab) => {
              return _createVNode(_component_VListItem, {
                key: tab.key,
                active: activeTab.value === tab.key,
                title: tab.title,
                "prepend-icon": tab.icon,
                class: "bc-nav-item",
                rounded: "lg",
                onClick: $event => (activeTab.value = tab.key)
              }, null, 8, ["active", "title", "prepend-icon", "onClick"])
            }), 64))
          ]),
          _: 1
        })
      ]),
      _createElementVNode("main", {
        class: _normalizeClass(["bc-content", { 'bc-content--overview': activeTab.value === 'overview', 'bc-content--history': isHistory.value }])
      }, [
        _createElementVNode("header", _hoisted_5, [
          _createElementVNode("div", null, [
            (activeTab.value === 'overview')
              ? (_openBlock(), _createElementBlock("small", _hoisted_6, "运行概览"))
              : _createCommentVNode("", true),
            _createElementVNode("h2", null, _toDisplayString(tabs.find(tab => tab.key === activeTab.value)?.title), 1)
          ]),
          (activeTab.value === 'backups' || activeTab.value === 'overview')
            ? (_openBlock(), _createBlock(_component_VBtn, {
                key: 0,
                size: "small",
                variant: "flat",
                color: "primary",
                "prepend-icon": "mdi-plus",
                disabled: !hasLoadedOverview.value,
                onClick: openCreate
              }, {
                default: _withCtx(() => [...(_cache[48] || (_cache[48] = [
                  _createTextVNode("新建备份", -1)
                ]))]),
                _: 1
              }, 8, ["disabled"]))
            : _createCommentVNode("", true),
          (activeTab.value === 'logs')
            ? (_openBlock(), _createBlock(_component_VBtn, {
                key: 1,
                icon: "mdi-refresh",
                size: "small",
                variant: "text",
                title: "刷新运行日志",
                "aria-label": "刷新运行日志",
                loading: logsLoading.value,
                onClick: loadLogs
              }, null, 8, ["loading"]))
            : _createCommentVNode("", true)
        ]),
        (activeTab.value !== 'logs' && overviewError.value)
          ? (_openBlock(), _createBlock(_component_VAlert, {
              key: 0,
              type: "error",
              density: "compact",
              variant: "tonal",
              closable: "",
              "onClick:close": _cache[2] || (_cache[2] = $event => (overviewError.value = ''))
            }, {
              default: _withCtx(() => [
                _createTextVNode(_toDisplayString(overviewError.value) + " ", 1),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  size: "small",
                  onClick: loadOverview
                }, {
                  default: _withCtx(() => [...(_cache[49] || (_cache[49] = [
                    _createTextVNode("重试", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (activeTab.value === 'logs' && logsError.value)
          ? (_openBlock(), _createBlock(_component_VAlert, {
              key: 1,
              type: "error",
              density: "compact",
              variant: "tonal",
              closable: "",
              "onClick:close": _cache[3] || (_cache[3] = $event => (logsError.value = ''))
            }, {
              default: _withCtx(() => [
                _createTextVNode(_toDisplayString(logsError.value) + " ", 1),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  size: "small",
                  onClick: loadLogs
                }, {
                  default: _withCtx(() => [...(_cache[50] || (_cache[50] = [
                    _createTextVNode("重试", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (activeTab.value === 'logs' ? !hasLoadedLogs.value : !hasLoadedOverview.value)
          ? (_openBlock(), _createElementBlock("div", _hoisted_7, _toDisplayString((activeTab.value === 'logs' ? logsLoading.value : loading.value) ? '正在读取…' : '尚未加载，可点击刷新'), 1))
          : (_openBlock(), _createElementBlock(_Fragment, { key: 3 }, [
              (activeTab.value === 'overview')
                ? (_openBlock(), _createElementBlock("section", _hoisted_8, [
                    _createElementVNode("div", _hoisted_9, [
                      _createElementVNode("div", null, [
                        _cache[51] || (_cache[51] = _createTextVNode("本地备份", -1)),
                        _createVNode(_component_VIcon, {
                          icon: "mdi-archive-outline",
                          size: "18"
                        })
                      ]),
                      _createElementVNode("strong", null, _toDisplayString(overview.value.backup_count ?? backups.value.length) + " 份", 1),
                      _createElementVNode("small", null, "累计 " + _toDisplayString(totalSize.value), 1)
                    ]),
                    _createElementVNode("div", _hoisted_10, [
                      _createElementVNode("div", null, [
                        _cache[52] || (_cache[52] = _createTextVNode("新建格式", -1)),
                        _createVNode(_component_VIcon, {
                          icon: "mdi-shield-key-outline",
                          size: "18"
                        })
                      ]),
                      _createElementVNode("strong", null, _toDisplayString(overview.value.encryption_active ? '已加密' : '未加密'), 1),
                      _createElementVNode("small", null, _toDisplayString(overview.value.encryption_active ? 'AES-256-GCM' : '普通 ZIP'), 1)
                    ]),
                    _createElementVNode("div", _hoisted_11, [
                      _createElementVNode("div", null, [
                        _cache[53] || (_cache[53] = _createTextVNode("数据库恢复", -1)),
                        _createVNode(_component_VIcon, {
                          icon: "mdi-database-outline",
                          size: "18"
                        })
                      ]),
                      _cache[54] || (_cache[54] = _createElementVNode("strong", null, "主程序托管", -1)),
                      _cache[55] || (_cache[55] = _createElementVNode("small", null, "在线恢复前创建恢复点", -1))
                    ])
                  ]))
                : _createCommentVNode("", true),
              (activeTab.value === 'restore')
                ? (_openBlock(), _createBlock(_component_VSelect, {
                    key: 1,
                    modelValue: selectedBackupId.value,
                    "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((selectedBackupId).value = $event)),
                    items: backupOptions.value,
                    "item-title": "title",
                    "item-value": "value",
                    label: "选择一份备份",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": ""
                  }, null, 8, ["modelValue", "items"]))
                : _createCommentVNode("", true),
              (activeTab.value === 'overview' || activeTab.value === 'restore')
                ? (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
                    (activeTab.value === 'overview')
                      ? (_openBlock(), _createElementBlock("h3", _hoisted_12, "恢复路径"))
                      : _createCommentVNode("", true),
                    _createElementVNode("section", _hoisted_13, [
                      _createElementVNode("article", null, [
                        _createElementVNode("h3", null, [
                          _createVNode(_component_VIcon, {
                            icon: "mdi-cloud-sync-outline",
                            size: "18"
                          }),
                          _cache[56] || (_cache[56] = _createTextVNode("在线选择性恢复", -1))
                        ]),
                        _cache[58] || (_cache[58] = _createElementVNode("p", null, "仅恢复所选配置和数据；写入前先创建宿主恢复点与应急备份。", -1)),
                        (activeTab.value === 'restore')
                          ? (_openBlock(), _createBlock(_component_VBtn, {
                              key: 0,
                              variant: "tonal",
                              color: "primary",
                              "prepend-icon": "mdi-file-search-outline",
                              disabled: !selectedBackup.value,
                              loading: actionLoading.value === `preview:${selectedBackupId.value}`,
                              onClick: _cache[5] || (_cache[5] = $event => (prepareRestore(selectedBackupId.value)))
                            }, {
                              default: _withCtx(() => [...(_cache[57] || (_cache[57] = [
                                _createTextVNode("开始预检", -1)
                              ]))]),
                              _: 1
                            }, 8, ["disabled", "loading"]))
                          : _createCommentVNode("", true)
                      ]),
                      _createElementVNode("article", null, [
                        _createElementVNode("h3", null, [
                          _createVNode(_component_VIcon, {
                            icon: "mdi-database-check-outline",
                            size: "18"
                          }),
                          _cache[59] || (_cache[59] = _createTextVNode("宿主数据库恢复点", -1))
                        ]),
                        _cache[62] || (_cache[62] = _createElementVNode("p", null, "本插件不替换数据库。整库回退须停机，使用 MoviePilot 主程序命令。", -1)),
                        (activeTab.value === 'restore')
                          ? (_openBlock(), _createElementBlock("div", _hoisted_14, [
                              _createVNode(_component_VBtn, {
                                variant: "outlined",
                                disabled: !selectedBackup.value,
                                onClick: _cache[6] || (_cache[6] = $event => (showGuide(selectedBackupId.value)))
                              }, {
                                default: _withCtx(() => [...(_cache[60] || (_cache[60] = [
                                  _createTextVNode("查看说明", -1)
                                ]))]),
                                _: 1
                              }, 8, ["disabled"]),
                              _createVNode(_component_VBtn, {
                                variant: "tonal",
                                disabled: !selectedBackup.value,
                                onClick: _cache[7] || (_cache[7] = $event => (exportBackup(selectedBackupId.value)))
                              }, {
                                default: _withCtx(() => [...(_cache[61] || (_cache[61] = [
                                  _createTextVNode("下载备份包", -1)
                                ]))]),
                                _: 1
                              }, 8, ["disabled"])
                            ]))
                          : _createCommentVNode("", true)
                      ])
                    ])
                  ], 64))
                : _createCommentVNode("", true),
              (activeTab.value !== 'restore')
                ? (_openBlock(), _createElementBlock(_Fragment, { key: 3 }, [
                    (activeTab.value === 'overview')
                      ? (_openBlock(), _createElementBlock("div", _hoisted_15, [
                          _cache[64] || (_cache[64] = _createElementVNode("h3", null, "最近备份", -1)),
                          _createVNode(_component_VBtn, {
                            size: "small",
                            variant: "text",
                            "append-icon": "mdi-arrow-right",
                            onClick: _cache[8] || (_cache[8] = $event => (activeTab.value = 'backups'))
                          }, {
                            default: _withCtx(() => [...(_cache[63] || (_cache[63] = [
                              _createTextVNode("全部记录", -1)
                            ]))]),
                            _: 1
                          })
                        ]))
                      : _createCommentVNode("", true),
                    _createElementVNode("div", {
                      ref_key: "listViewport",
                      ref: listViewport,
                      class: _normalizeClass({ 'bc-list-viewport': isHistory.value, 'bc-log-list': activeTab.value === 'logs' })
                    }, [
                      (!visibleItems.value.length)
                        ? (_openBlock(), _createElementBlock("div", _hoisted_16, _toDisplayString(activeTab.value === 'logs' ? '暂无运行日志' : '暂无备份记录'), 1))
                        : _createCommentVNode("", true),
                      (activeTab.value === 'logs')
                        ? (_openBlock(true), _createElementBlock(_Fragment, { key: 1 }, _renderList(visibleItems.value, (item) => {
                            return (_openBlock(), _createElementBlock("article", {
                              key: item.log_id,
                              class: "bc-list-row bc-log-row",
                              role: "button",
                              tabindex: "0",
                              "aria-label": `日志明细：${operationLabel(item.operation)}`,
                              onClick: $event => (openDetail(item)),
                              onKeydown: [
                                _withKeys(_withModifiers($event => (openDetail(item)), ["self","prevent"]), ["enter"]),
                                _withKeys(_withModifiers($event => (openDetail(item)), ["self","prevent"]), ["space"])
                              ]
                            }, [
                              _createElementVNode("strong", null, _toDisplayString(operationLabel(item.operation)), 1),
                              _createElementVNode("time", null, _toDisplayString(formatDate(item.finished_at)), 1),
                              _createElementVNode("span", null, _toDisplayString(formatDuration(item.duration_ms)), 1),
                              _createVNode(_component_VChip, {
                                size: "small",
                                variant: "tonal",
                                color: item.status === 'success' ? 'success' : 'error'
                              }, {
                                default: _withCtx(() => [
                                  _createTextVNode(_toDisplayString(item.status === 'success' ? '成功' : '失败'), 1)
                                ]),
                                _: 2
                              }, 1032, ["color"])
                            ], 40, _hoisted_17))
                          }), 128))
                        : (_openBlock(true), _createElementBlock(_Fragment, { key: 2 }, _renderList(visibleItems.value, (item) => {
                            return (_openBlock(), _createElementBlock("article", {
                              key: item.backup_id,
                              class: "bc-list-row bc-backup-row",
                              tabindex: "0",
                              role: "group",
                              "aria-label": `备份明细：${backupDisplayName(item)}`,
                              onClick: $event => (openDetail(item)),
                              onKeydown: [
                                _withKeys(_withModifiers($event => (openDetail(item)), ["self","prevent"]), ["enter"]),
                                _withKeys(_withModifiers($event => (openDetail(item)), ["self","prevent"]), ["space"])
                              ]
                            }, [
                              _createElementVNode("strong", {
                                title: backupDisplayName(item)
                              }, _toDisplayString(backupDisplayName(item)), 9, _hoisted_19),
                              _createElementVNode("time", null, _toDisplayString(formatDate(item.created_at)), 1),
                              _createElementVNode("span", null, _toDisplayString(formatSize(item.package_size)), 1),
                              _createVNode(_component_VChip, {
                                size: "small",
                                variant: "tonal"
                              }, {
                                default: _withCtx(() => [
                                  _createTextVNode(_toDisplayString(backupKindLabel(item.backup_kind)), 1)
                                ]),
                                _: 2
                              }, 1024),
                              _createElementVNode("div", _hoisted_20, [
                                _createVNode(_component_VBtn, {
                                  icon: "mdi-check-decagram-outline",
                                  size: "x-small",
                                  variant: "text",
                                  title: "校验备份",
                                  "aria-label": "校验备份",
                                  loading: actionLoading.value === `verify:${item.backup_id}`,
                                  onClick: _withModifiers($event => (verifyBackup(item.backup_id)), ["stop"])
                                }, null, 8, ["loading", "onClick"]),
                                _createVNode(_component_VBtn, {
                                  icon: "mdi-download-outline",
                                  size: "x-small",
                                  variant: "text",
                                  title: "下载备份包",
                                  "aria-label": "下载备份包",
                                  loading: actionLoading.value === `export:${item.backup_id}`,
                                  onClick: _withModifiers($event => (exportBackup(item.backup_id)), ["stop"])
                                }, null, 8, ["loading", "onClick"]),
                                _createVNode(_component_VBtn, {
                                  icon: "mdi-database-arrow-left-outline",
                                  size: "x-small",
                                  variant: "text",
                                  title: "恢复预检",
                                  "aria-label": "恢复预检",
                                  loading: actionLoading.value === `preview:${item.backup_id}`,
                                  onClick: _withModifiers($event => (prepareRestore(item.backup_id)), ["stop"])
                                }, null, 8, ["loading", "onClick"]),
                                _createVNode(_component_VBtn, {
                                  icon: "mdi-delete-outline",
                                  size: "x-small",
                                  variant: "text",
                                  color: "error",
                                  title: "删除备份",
                                  "aria-label": "删除备份",
                                  loading: actionLoading.value === `delete:${item.backup_id}`,
                                  onClick: _withModifiers($event => (deleteBackup(item.backup_id)), ["stop"])
                                }, null, 8, ["loading", "onClick"])
                              ])
                            ], 40, _hoisted_18))
                          }), 128))
                    ], 2),
                    (isHistory.value)
                      ? (_openBlock(), _createElementBlock("footer", _hoisted_21, [
                          _createElementVNode("small", null, "共 " + _toDisplayString(historyItems.value.length) + " 条", 1),
                          _createVNode(_component_VSpacer),
                          _createVNode(_component_VBtn, {
                            icon: "mdi-chevron-left",
                            size: "small",
                            variant: "text",
                            title: "上一页",
                            "aria-label": "上一页",
                            disabled: pageNumber.value <= 1,
                            onClick: _cache[9] || (_cache[9] = $event => (changePage(pageNumber.value - 1)))
                          }, null, 8, ["disabled"]),
                          _createElementVNode("span", _hoisted_22, _toDisplayString(pageNumber.value) + " / " + _toDisplayString(pageCount.value), 1),
                          _createVNode(_component_VBtn, {
                            icon: "mdi-chevron-right",
                            size: "small",
                            variant: "text",
                            title: "下一页",
                            "aria-label": "下一页",
                            disabled: pageNumber.value >= pageCount.value,
                            onClick: _cache[10] || (_cache[10] = $event => (changePage(pageNumber.value + 1)))
                          }, null, 8, ["disabled"])
                        ]))
                      : _createCommentVNode("", true)
                  ], 64))
                : _createCommentVNode("", true)
            ], 64))
      ], 2)
    ]),
    _createVNode(_component_VDialog, {
      modelValue: backupDetailDialog.value,
      "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((backupDetailDialog).value = $event)),
      "max-width": "720"
    }, {
      default: _withCtx(() => [
        (backupDetail.value)
          ? (_openBlock(), _createBlock(_component_VCard, {
              key: 0,
              class: "bc-dialog-card"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_VCardItem, { title: "备份明细" }, {
                  append: _withCtx(() => [
                    _createVNode(_component_VBtn, {
                      icon: "mdi-close",
                      size: "small",
                      variant: "text",
                      title: "关闭",
                      "aria-label": "关闭",
                      onClick: _cache[11] || (_cache[11] = $event => (backupDetailDialog.value = false))
                    })
                  ]),
                  _: 1
                }),
                _createVNode(_component_VDivider),
                _createVNode(_component_VCardText, { class: "bc-dialog-scroll" }, {
                  default: _withCtx(() => [
                    _createElementVNode("dl", _hoisted_23, [
                      _cache[65] || (_cache[65] = _createElementVNode("dt", null, "显示名称", -1)),
                      _createElementVNode("dd", null, _toDisplayString(backupDisplayName(backupDetail.value)), 1),
                      _cache[66] || (_cache[66] = _createElementVNode("dt", null, "备份 ID", -1)),
                      _createElementVNode("dd", null, _toDisplayString(backupDetail.value.backup_id), 1),
                      _cache[67] || (_cache[67] = _createElementVNode("dt", null, "备份类型", -1)),
                      _createElementVNode("dd", null, _toDisplayString(backupKindLabel(backupDetail.value.backup_kind)), 1),
                      _cache[68] || (_cache[68] = _createElementVNode("dt", null, "创建时间", -1)),
                      _createElementVNode("dd", null, _toDisplayString(formatDate(backupDetail.value.created_at)), 1),
                      _cache[69] || (_cache[69] = _createElementVNode("dt", null, "备份体积", -1)),
                      _createElementVNode("dd", null, _toDisplayString(formatSize(backupDetail.value.package_size)), 1),
                      _cache[70] || (_cache[70] = _createElementVNode("dt", null, "加密状态", -1)),
                      _createElementVNode("dd", null, _toDisplayString(backupDetail.value.encrypted ? '已加密 · AES-256-GCM' : '未加密'), 1),
                      _cache[71] || (_cache[71] = _createElementVNode("dt", null, "备份范围", -1)),
                      _createElementVNode("dd", null, [
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(scopeLabels(backupDetail.value.scope), (label) => {
                          return (_openBlock(), _createBlock(_component_VChip, {
                            key: label,
                            size: "small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(label), 1)
                            ]),
                            _: 2
                          }, 1024))
                        }), 128))
                      ]),
                      _cache[72] || (_cache[72] = _createElementVNode("dt", null, "已包含插件", -1)),
                      _createElementVNode("dd", null, _toDisplayString((backupDetail.value.selected_plugin_ids || []).map(id => pluginTitleById.value.get(id) || id).join('、') || '无'), 1)
                    ])
                  ]),
                  _: 1
                }),
                _createVNode(_component_VDivider),
                _createVNode(_component_VCardActions, { class: "bc-detail-actions" }, {
                  default: _withCtx(() => [
                    _createVNode(_component_VSpacer),
                    _createVNode(_component_VBtn, {
                      variant: "text",
                      onClick: _cache[12] || (_cache[12] = $event => (verifyBackup(backupDetail.value.backup_id)))
                    }, {
                      default: _withCtx(() => [...(_cache[73] || (_cache[73] = [
                        _createTextVNode("校验", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_VBtn, {
                      variant: "text",
                      onClick: _cache[13] || (_cache[13] = $event => (showGuide(backupDetail.value.backup_id)))
                    }, {
                      default: _withCtx(() => [...(_cache[74] || (_cache[74] = [
                        _createTextVNode("教程", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_VBtn, {
                      variant: "text",
                      color: "error",
                      onClick: _cache[14] || (_cache[14] = $event => (deleteBackup(backupDetail.value.backup_id)))
                    }, {
                      default: _withCtx(() => [...(_cache[75] || (_cache[75] = [
                        _createTextVNode("删除备份", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_VBtn, {
                      variant: "tonal",
                      onClick: _cache[15] || (_cache[15] = $event => (exportBackup(backupDetail.value.backup_id)))
                    }, {
                      default: _withCtx(() => [...(_cache[76] || (_cache[76] = [
                        _createTextVNode("下载", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_VBtn, {
                      variant: "tonal",
                      color: "primary",
                      onClick: _cache[16] || (_cache[16] = $event => (prepareRestore(backupDetail.value.backup_id)))
                    }, {
                      default: _withCtx(() => [...(_cache[77] || (_cache[77] = [
                        _createTextVNode("恢复预检", -1)
                      ]))]),
                      _: 1
                    })
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_VDialog, {
      modelValue: logDetailDialog.value,
      "onUpdate:modelValue": _cache[20] || (_cache[20] = $event => ((logDetailDialog).value = $event)),
      "max-width": "640"
    }, {
      default: _withCtx(() => [
        (logDetail.value)
          ? (_openBlock(), _createBlock(_component_VCard, {
              key: 0,
              class: "bc-dialog-card"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_VCardItem, { title: "日志明细" }, {
                  append: _withCtx(() => [
                    _createVNode(_component_VBtn, {
                      icon: "mdi-close",
                      size: "small",
                      variant: "text",
                      title: "关闭",
                      "aria-label": "关闭",
                      onClick: _cache[18] || (_cache[18] = $event => (logDetailDialog.value = false))
                    })
                  ]),
                  _: 1
                }),
                _createVNode(_component_VDivider),
                _createVNode(_component_VCardText, { class: "bc-dialog-scroll" }, {
                  default: _withCtx(() => [
                    _createElementVNode("dl", _hoisted_24, [
                      _cache[78] || (_cache[78] = _createElementVNode("dt", null, "操作", -1)),
                      _createElementVNode("dd", null, _toDisplayString(operationLabel(logDetail.value.operation)), 1),
                      _cache[79] || (_cache[79] = _createElementVNode("dt", null, "状态", -1)),
                      _createElementVNode("dd", null, _toDisplayString(logDetail.value.status === 'success' ? '成功' : '失败'), 1),
                      _cache[80] || (_cache[80] = _createElementVNode("dt", null, "耗时", -1)),
                      _createElementVNode("dd", null, _toDisplayString(formatDuration(logDetail.value.duration_ms)), 1),
                      _cache[81] || (_cache[81] = _createElementVNode("dt", null, "完成时间", -1)),
                      _createElementVNode("dd", null, _toDisplayString(formatDate(logDetail.value.finished_at)), 1),
                      _cache[82] || (_cache[82] = _createElementVNode("dt", null, "关联备份 ID", -1)),
                      _createElementVNode("dd", null, _toDisplayString(logDetail.value.backup_id || '—'), 1),
                      _cache[83] || (_cache[83] = _createElementVNode("dt", null, "完整消息", -1)),
                      _createElementVNode("dd", null, _toDisplayString(logDetail.value.message || '—'), 1)
                    ])
                  ]),
                  _: 1
                }),
                _createVNode(_component_VDivider),
                _createVNode(_component_VCardActions, null, {
                  default: _withCtx(() => [
                    _createVNode(_component_VSpacer),
                    _createVNode(_component_VBtn, {
                      variant: "text",
                      onClick: _cache[19] || (_cache[19] = $event => (logDetailDialog.value = false))
                    }, {
                      default: _withCtx(() => [...(_cache[84] || (_cache[84] = [
                        _createTextVNode("关闭", -1)
                      ]))]),
                      _: 1
                    })
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_VDialog, {
      modelValue: createDialog.value,
      "onUpdate:modelValue": _cache[33] || (_cache[33] = $event => ((createDialog).value = $event)),
      "max-width": "760",
      persistent: actionLoading.value === 'create'
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, { class: "bc-dialog-card" }, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, null, {
              prepend: _withCtx(() => [
                _createVNode(_component_VIcon, {
                  icon: "mdi-archive-lock-outline",
                  color: "primary",
                  size: "26"
                })
              ]),
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  title: "关闭",
                  "aria-label": "关闭",
                  disabled: actionLoading.value === 'create',
                  onClick: _cache[21] || (_cache[21] = $event => (createDialog.value = false))
                }, null, 8, ["disabled"])
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, null, {
                  default: _withCtx(() => [...(_cache[85] || (_cache[85] = [
                    _createTextVNode("新建备份", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_VCardSubtitle, null, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(overview.value.encryption_active ? '将使用配置页保存的口令加密。' : '当前未设置口令，将生成普通 ZIP。'), 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardText, { class: "bc-dialog-scroll" }, {
              default: _withCtx(() => [
                _createElementVNode("div", _hoisted_25, [
                  _cache[87] || (_cache[87] = _createTextVNode("备份对象", -1)),
                  _createVNode(_component_VMenu, null, {
                    activator: _withCtx(({ props: help }) => [
                      _createVNode(_component_VBtn, _mergeProps(help, {
                        icon: "mdi-help-circle-outline",
                        size: "small",
                        variant: "text",
                        title: "备份对象说明",
                        "aria-label": "备份对象说明"
                      }), null, 16)
                    ]),
                    default: _withCtx(() => [
                      _createVNode(_component_VCard, {
                        class: "pa-3",
                        "max-width": "320"
                      }, {
                        default: _withCtx(() => [...(_cache[86] || (_cache[86] = [
                          _createTextVNode("每份手动备份只打包一个插件，或选择 MoviePilot 的指定内容。默认全部不选；数据库由主程序管理。", -1)
                        ]))]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]),
                _createVNode(_component_VBtnToggle, {
                  modelValue: createForm.target,
                  "onUpdate:modelValue": _cache[22] || (_cache[22] = $event => ((createForm.target) = $event)),
                  mandatory: "",
                  density: "compact",
                  color: "primary",
                  variant: "outlined",
                  divided: "",
                  class: "mb-4"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_VBtn, {
                      value: "moviepilot",
                      variant: "text",
                      "prepend-icon": "mdi-movie-open-cog-outline"
                    }, {
                      default: _withCtx(() => [...(_cache[88] || (_cache[88] = [
                        _createTextVNode("MoviePilot", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_VBtn, {
                      value: "plugin",
                      variant: "text",
                      "prepend-icon": "mdi-puzzle-outline"
                    }, {
                      default: _withCtx(() => [...(_cache[89] || (_cache[89] = [
                        _createTextVNode("插件", -1)
                      ]))]),
                      _: 1
                    })
                  ]),
                  _: 1
                }, 8, ["modelValue"]),
                (createForm.target === 'plugin')
                  ? (_openBlock(), _createBlock(_component_VSelect, {
                      key: 0,
                      modelValue: createForm.pluginId,
                      "onUpdate:modelValue": _cache[23] || (_cache[23] = $event => ((createForm.pluginId) = $event)),
                      items: createPluginOptions.value,
                      "item-title": "title",
                      "item-value": "value",
                      label: "选择一个插件",
                      density: "compact",
                      variant: "outlined",
                      "hide-details": "",
                      class: "mb-5"
                    }, null, 8, ["modelValue", "items"]))
                  : _createCommentVNode("", true),
                _createElementVNode("div", _hoisted_26, "备份内容 · 已选 " + _toDisplayString(createScopeCount.value) + " 项", 1),
                (createForm.target === 'plugin')
                  ? (_openBlock(), _createElementBlock("div", _hoisted_27, [
                      _createElementVNode("section", _hoisted_28, [
                        _cache[90] || (_cache[90] = _createElementVNode("div", { class: "bc-scope-group-title" }, "配置", -1)),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.pluginSelection.configuration,
                          "onUpdate:modelValue": _cache[24] || (_cache[24] = $event => ((createForm.pluginSelection.configuration) = $event)),
                          label: "插件设置",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"])
                      ]),
                      _createElementVNode("section", _hoisted_29, [
                        _cache[91] || (_cache[91] = _createElementVNode("div", { class: "bc-scope-group-title" }, "数据", -1)),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.pluginSelection.data,
                          "onUpdate:modelValue": _cache[25] || (_cache[25] = $event => ((createForm.pluginSelection.data) = $event)),
                          label: "插件数据",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"])
                      ])
                    ]))
                  : (_openBlock(), _createElementBlock("div", _hoisted_30, [
                      _createElementVNode("section", _hoisted_31, [
                        _cache[92] || (_cache[92] = _createElementVNode("div", { class: "bc-scope-group-title" }, "配置", -1)),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.moviepilotSelection.mp_settings,
                          "onUpdate:modelValue": _cache[26] || (_cache[26] = $event => ((createForm.moviepilotSelection.mp_settings) = $event)),
                          label: "MoviePilot 设置",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"]),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.moviepilotSelection.app_env,
                          "onUpdate:modelValue": _cache[27] || (_cache[27] = $event => ((createForm.moviepilotSelection.app_env) = $event)),
                          label: "环境变量（app.env）",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"]),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.moviepilotSelection.plugin_settings,
                          "onUpdate:modelValue": _cache[28] || (_cache[28] = $event => ((createForm.moviepilotSelection.plugin_settings) = $event)),
                          label: "插件设置",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"]),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.moviepilotSelection.cookies,
                          "onUpdate:modelValue": _cache[29] || (_cache[29] = $event => ((createForm.moviepilotSelection.cookies) = $event)),
                          label: "登录 Cookie",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"])
                      ]),
                      _createElementVNode("section", _hoisted_32, [
                        _cache[93] || (_cache[93] = _createElementVNode("div", { class: "bc-scope-group-title" }, "数据", -1)),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.moviepilotSelection.plugin_data,
                          "onUpdate:modelValue": _cache[30] || (_cache[30] = $event => ((createForm.moviepilotSelection.plugin_data) = $event)),
                          label: "插件保存的数据（PluginData）",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"]),
                        _createVNode(_component_VCheckbox, {
                          modelValue: createForm.moviepilotSelection.plugin_files,
                          "onUpdate:modelValue": _cache[31] || (_cache[31] = $event => ((createForm.moviepilotSelection.plugin_files) = $event)),
                          label: "插件文件和缓存",
                          density: "compact",
                          "hide-details": ""
                        }, null, 8, ["modelValue"])
                      ])
                    ])),
                (!overview.value.encryption_active)
                  ? (_openBlock(), _createBlock(_component_VAlert, {
                      key: 3,
                      type: "warning",
                      variant: "tonal",
                      density: "compact",
                      class: "mt-4"
                    }, {
                      default: _withCtx(() => [...(_cache[94] || (_cache[94] = [
                        _createTextVNode(" 这份备份不会加密，请妥善保管下载文件。 ", -1)
                      ]))]),
                      _: 1
                    }))
                  : _createCommentVNode("", true)
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, null, {
              default: _withCtx(() => [
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  disabled: actionLoading.value === 'create',
                  onClick: _cache[32] || (_cache[32] = $event => (createDialog.value = false))
                }, {
                  default: _withCtx(() => [...(_cache[95] || (_cache[95] = [
                    _createTextVNode("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createElementVNode("span", {
                  title: !createReady.value ? '请选择备份对象和至少一项内容' : undefined
                }, [
                  _createVNode(_component_VBtn, {
                    color: "primary",
                    variant: "flat",
                    "prepend-icon": "mdi-archive-plus-outline",
                    disabled: !createReady.value,
                    loading: actionLoading.value === 'create',
                    onClick: createBackup
                  }, {
                    default: _withCtx(() => [...(_cache[96] || (_cache[96] = [
                      _createTextVNode("创建备份", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled", "loading"])
                ], 8, _hoisted_33)
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue", "persistent"]),
    _createVNode(_component_VDialog, {
      modelValue: restoreDialog.value,
      "onUpdate:modelValue": _cache[41] || (_cache[41] = $event => ((restoreDialog).value = $event)),
      "max-width": "820",
      persistent: restoreSubmitting.value,
      onAfterEnter: observeLayout
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, { class: "bc-dialog-card" }, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, null, {
              prepend: _withCtx(() => [
                _createVNode(_component_VIcon, {
                  icon: "mdi-database-arrow-left-outline",
                  color: "warning",
                  size: "26"
                })
              ]),
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  title: "关闭",
                  "aria-label": "关闭",
                  disabled: restoreSubmitting.value,
                  onClick: _cache[34] || (_cache[34] = $event => (restoreDialog.value = false))
                }, null, 8, ["disabled"])
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, null, {
                  default: _withCtx(() => [...(_cache[97] || (_cache[97] = [
                    _createTextVNode("选择性恢复预检", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_VCardSubtitle, { class: "bc-dialog-subtitle" }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(selectedBackupLabel.value) + " · " + _toDisplayString(selectedBackupId.value), 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardText, { class: "bc-dialog-scroll" }, {
              default: _withCtx(() => [
                _createVNode(_component_VAlert, {
                  type: preview.value?.online_restore_allowed ? 'success' : 'error',
                  variant: "tonal",
                  density: "compact",
                  class: "mb-4"
                }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(preview.value?.online_restore_allowed ? 'MoviePilot 主版本兼容，可执行在线选择性恢复。' : 'MoviePilot 主版本不兼容，在线恢复已阻断。'), 1)
                  ]),
                  _: 1
                }, 8, ["type"]),
                _createElementVNode("div", _hoisted_34, [
                  _createElementVNode("div", null, [
                    _cache[98] || (_cache[98] = _createElementVNode("span", null, "来源版本", -1)),
                    _createElementVNode("strong", null, _toDisplayString(preview.value?.manifest?.source_mp_version || '未知'), 1)
                  ]),
                  _createElementVNode("div", null, [
                    _cache[99] || (_cache[99] = _createElementVNode("span", null, "数据库模式", -1)),
                    _createElementVNode("strong", null, _toDisplayString(preview.value?.database_restore_mode === 'host_managed' ? '主程序托管' : '历史离线包'), 1)
                  ]),
                  _createElementVNode("div", null, [
                    _cache[100] || (_cache[100] = _createElementVNode("span", null, "外层校验", -1)),
                    _createElementVNode("strong", null, _toDisplayString(preview.value?.verified_files?.length || 0) + " 个文件", 1)
                  ]),
                  _createElementVNode("div", null, [
                    _cache[101] || (_cache[101] = _createElementVNode("span", null, "插件范围", -1)),
                    _createElementVNode("strong", null, _toDisplayString(preview.value?.manifest?.selected_plugin_ids?.length || 0) + " 个", 1)
                  ])
                ]),
                _createElementVNode("div", _hoisted_35, [
                  _createTextVNode("在线恢复哪些内容 · 已选 " + _toDisplayString(restoreScopeCount.value) + " 项", 1),
                  _createVNode(_component_VMenu, null, {
                    activator: _withCtx(({ props: help }) => [
                      _createVNode(_component_VBtn, _mergeProps(help, {
                        icon: "mdi-help-circle-outline",
                        size: "small",
                        variant: "text",
                        title: "恢复范围说明",
                        "aria-label": "恢复范围说明"
                      }), null, 16)
                    ]),
                    default: _withCtx(() => [
                      _createVNode(_component_VCard, {
                        class: "pa-3",
                        "max-width": "340"
                      }, {
                        default: _withCtx(() => [...(_cache[102] || (_cache[102] = [
                          _createTextVNode("只能恢复这份备份里实际保存过的内容；可以只选一项，也可以按需多选。系统配置不包含 app.env 和插件安装清单；插件数据包含 PluginData、插件文件和缓存。", -1)
                        ]))]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]),
                _createElementVNode("div", _hoisted_36, [
                  _createElementVNode("section", _hoisted_37, [
                    _cache[103] || (_cache[103] = _createElementVNode("div", { class: "bc-scope-group-title" }, "MoviePilot", -1)),
                    _createVNode(_component_VCheckbox, {
                      modelValue: restoreForm.selection.mpSettings,
                      "onUpdate:modelValue": _cache[35] || (_cache[35] = $event => ((restoreForm.selection.mpSettings) = $event)),
                      label: "恢复 MoviePilot 配置",
                      disabled: !restoreAvailable.value.mpSettings,
                      density: "compact",
                      "hide-details": ""
                    }, null, 8, ["modelValue", "disabled"])
                  ]),
                  _createElementVNode("section", _hoisted_38, [
                    _cache[104] || (_cache[104] = _createElementVNode("div", { class: "bc-scope-group-title" }, "插件", -1)),
                    _createVNode(_component_VCheckbox, {
                      modelValue: restoreForm.selection.pluginSettings,
                      "onUpdate:modelValue": _cache[36] || (_cache[36] = $event => ((restoreForm.selection.pluginSettings) = $event)),
                      label: "恢复插件配置",
                      disabled: !restoreAvailable.value.pluginSettings,
                      density: "compact",
                      "hide-details": ""
                    }, null, 8, ["modelValue", "disabled"]),
                    _createVNode(_component_VCheckbox, {
                      modelValue: restoreForm.selection.pluginData,
                      "onUpdate:modelValue": _cache[37] || (_cache[37] = $event => ((restoreForm.selection.pluginData) = $event)),
                      label: "恢复插件数据",
                      disabled: !restoreAvailable.value.pluginData,
                      density: "compact",
                      "hide-details": ""
                    }, null, 8, ["modelValue", "disabled"])
                  ])
                ]),
                (preview.value?.excluded_plugin_ids?.length)
                  ? (_openBlock(), _createElementBlock("p", _hoisted_39, "旧备份中的备份中心及其分身已排除，其他插件仍可选择恢复。"))
                  : _createCommentVNode("", true),
                _createVNode(_component_VSelect, {
                  ref_key: "restoreSelect",
                  ref: restoreSelect,
                  modelValue: restoreForm.pluginIds,
                  "onUpdate:modelValue": _cache[38] || (_cache[38] = $event => ((restoreForm.pluginIds) = $event)),
                  items: restorePluginOptions.value,
                  "item-title": "title",
                  "item-value": "value",
                  label: "选择要恢复的插件",
                  multiple: "",
                  clearable: "",
                  density: "compact",
                  variant: "outlined",
                  "hide-details": "",
                  class: "bc-multi-select mt-4"
                }, {
                  selection: _withCtx(({ item, index }) => [
                    (index < selectionLimit.value)
                      ? (_openBlock(), _createElementBlock("span", _hoisted_40, [
                          _createElementVNode("span", {
                            class: "bc-selection-name",
                            title: item.title
                          }, _toDisplayString(item.title), 9, _hoisted_41),
                          (index === selectionLimit.value - 1 && hiddenCount.value)
                            ? (_openBlock(), _createElementBlock("span", _hoisted_42, "+" + _toDisplayString(hiddenCount.value), 1))
                            : _createCommentVNode("", true)
                        ]))
                      : _createCommentVNode("", true)
                  ]),
                  _: 1
                }, 8, ["modelValue", "items"]),
                (preview.value?.encrypted)
                  ? (_openBlock(), _createBlock(_component_VTextField, {
                      key: 1,
                      modelValue: restoreForm.password,
                      "onUpdate:modelValue": _cache[39] || (_cache[39] = $event => ((restoreForm.password) = $event)),
                      label: "备份口令",
                      type: "password",
                      density: "compact",
                      variant: "outlined",
                      "hide-details": "",
                      autocomplete: "current-password",
                      class: "mt-4",
                      placeholder: "留空时尝试使用配置页当前保存的口令"
                    }, null, 8, ["modelValue"]))
                  : _createCommentVNode("", true),
                _createVNode(_component_VAlert, {
                  type: "warning",
                  variant: "tonal",
                  density: "compact",
                  class: "mt-4"
                }, {
                  default: _withCtx(() => [...(_cache[105] || (_cache[105] = [
                    _createTextVNode(" 恢复时会先创建宿主数据库恢复点，再停用目标插件并自动重载；数据库文件与 app.env 不会在线替换。 ", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, { class: "bc-restore-actions" }, {
              default: _withCtx(() => [
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  disabled: restoreSubmitting.value,
                  onClick: _cache[40] || (_cache[40] = $event => (restoreDialog.value = false))
                }, {
                  default: _withCtx(() => [...(_cache[106] || (_cache[106] = [
                    _createTextVNode("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createElementVNode("span", {
                  title: restoreDisabledReason.value || undefined
                }, [
                  _createVNode(_component_VBtn, {
                    class: "bc-restore-submit",
                    color: "warning",
                    variant: "flat",
                    "prepend-icon": "mdi-shield-alert-outline",
                    disabled: !restoreReady.value,
                    loading: restoreSubmitting.value,
                    onClick: restoreLogical
                  }, {
                    default: _withCtx(() => [...(_cache[107] || (_cache[107] = [
                      _createTextVNode("确认恢复", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled", "loading"])
                ], 8, _hoisted_43)
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue", "persistent"]),
    _createVNode(_component_VDialog, {
      modelValue: guideDialog.value,
      "onUpdate:modelValue": _cache[44] || (_cache[44] = $event => ((guideDialog).value = $event)),
      "max-width": "900"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, { class: "bc-guide-dialog bc-dialog-card" }, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, null, {
              prepend: _withCtx(() => [
                _createVNode(_component_VIcon, {
                  icon: "mdi-book-open-page-variant-outline",
                  color: "primary",
                  size: "26"
                })
              ]),
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  title: "关闭",
                  "aria-label": "关闭",
                  onClick: _cache[42] || (_cache[42] = $event => (guideDialog.value = false))
                })
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, null, {
                  default: _withCtx(() => [...(_cache[108] || (_cache[108] = [
                    _createTextVNode("备份恢复说明", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_VCardSubtitle, { class: "bc-dialog-subtitle" }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(selectedBackupLabel.value) + " · " + _toDisplayString(selectedBackupId.value), 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createElementVNode("div", _hoisted_44, [
              _createElementVNode("section", null, [
                _cache[109] || (_cache[109] = _createElementVNode("div", { class: "bc-section-label" }, "恢复教程", -1)),
                _createElementVNode("pre", _hoisted_45, _toDisplayString(guide.value?.guide || ''), 1)
              ]),
              _createElementVNode("section", null, [
                _cache[110] || (_cache[110] = _createElementVNode("div", { class: "bc-section-label" }, "恢复核对清单", -1)),
                _createElementVNode("pre", _hoisted_46, _toDisplayString(guide.value?.checklist || ''), 1)
              ])
            ]),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, null, {
              default: _withCtx(() => [
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  color: "primary",
                  variant: "flat",
                  "prepend-icon": "mdi-download-outline",
                  onClick: _cache[43] || (_cache[43] = $event => (exportBackup(selectedBackupId.value)))
                }, {
                  default: _withCtx(() => [...(_cache[111] || (_cache[111] = [
                    _createTextVNode("下载备份包", -1)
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
    }, 8, ["modelValue"]),
    _createVNode(_component_VSnackbar, {
      modelValue: feedback.show,
      "onUpdate:modelValue": _cache[45] || (_cache[45] = $event => ((feedback.show) = $event)),
      color: feedback.color,
      timeout: "6000"
    }, {
      default: _withCtx(() => [
        _createTextVNode(_toDisplayString(feedback.message), 1)
      ]),
      _: 1
    }, 8, ["modelValue", "color"])
  ], 4))
}
}

};
const Page = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-3a35529d"]]);

export { Page as default };
