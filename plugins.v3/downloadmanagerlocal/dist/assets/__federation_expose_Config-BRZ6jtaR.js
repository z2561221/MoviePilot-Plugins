import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { p as postPluginJsonApi, g as getPluginApi, _ as _sfc_main$5, i as isApiRequestCancellation, t as takeModuleSettingsRequest, m as moduleOverviewStatus, S as SyncDeletePane, A as AutoDeletePane, a as getManagementPermission, c as createHostEntry } from './hostEntry-B3xDzVLi.js';

const {onScopeDispose} = await importShared('vue');

function useConfigPane(props) {
  let disposed = false;
  onScopeDispose(() => { disposed = true; });
  function configRequestScope() {
    const revision = props.draftRevision;
    const pluginId = props.pluginId;
    const api = props.api;
    return () => !disposed && revision === props.draftRevision && pluginId === props.pluginId && api === props.api
  }
  const getApi = (path, options = {}) => getPluginApi(props.api, props.pluginId, path, options);
  const postJsonApi = (path, payload = {}, options = {}) => {
    if (!props.canManage || disposed) return Promise.reject(new Error('当前登录身份没有管理权限'))
    return postPluginJsonApi(props.api, props.pluginId, path, payload, options)
  };
  return { getApi, postJsonApi, configRequestScope }
}

const {unref:_unref$3,createElementVNode:_createElementVNode$3,resolveComponent:_resolveComponent$3,createVNode:_createVNode$3,openBlock:_openBlock$3,createBlock:_createBlock$3,createCommentVNode:_createCommentVNode$3,withCtx:_withCtx$3,renderList:_renderList$3,Fragment:_Fragment$3,createElementBlock:_createElementBlock$3,toDisplayString:_toDisplayString$3,createTextVNode:_createTextVNode$3,mergeProps:_mergeProps$2,normalizeClass:_normalizeClass$2,withModifiers:_withModifiers$1,withKeys:_withKeys$1} = await importShared('vue');


const _hoisted_1$3 = { class: "dm-config-pane" };
const _hoisted_2$3 = {
  key: 0,
  class: "dm-pane dm-section-card"
};
const _hoisted_3$3 = { class: "dm-switch-group" };
const _hoisted_4$3 = { class: "dm-switch-row" };
const _hoisted_5$3 = ["id"];
const _hoisted_6$3 = {
  key: 0,
  class: "dm-upload-downloader-list"
};
const _hoisted_7$3 = { class: "dm-upload-config-name" };
const _hoisted_8$3 = { class: "min-w-0" };
const _hoisted_9$3 = { class: "text-caption text-medium-emphasis" };
const _hoisted_10$3 = {
  key: 1,
  class: "dm-monitor-empty"
};
const _hoisted_11$3 = {
  key: 1,
  class: "dm-pane dm-section-card"
};
const _hoisted_12$3 = { class: "dm-form-section-heading" };
const _hoisted_13$3 = { class: "dm-section-heading" };
const _hoisted_14$3 = { class: "dm-upload-toolbar" };
const _hoisted_15$3 = {
  class: "dm-upload-toolbar-actions dm-action-pair",
  role: "group",
  "aria-label": "站点限速策略操作"
};
const _hoisted_16$3 = {
  key: 1,
  class: "dm-upload-site-list mt-4"
};
const _hoisted_17$3 = { class: "dm-upload-site-name" };
const _hoisted_18$3 = { class: "min-w-0" };
const _hoisted_19$3 = { class: "text-body-2" };
const _hoisted_20$3 = { class: "text-caption text-medium-emphasis" };
const _hoisted_21$3 = {
  key: 2,
  class: "dm-monitor-empty mt-3"
};
const _hoisted_22$3 = {
  key: 2,
  class: "dm-pane dm-section-card"
};
const _hoisted_23$3 = { class: "dm-upload-toolbar" };
const _hoisted_24$3 = { class: "d-flex ga-2 flex-wrap justify-end" };
const _hoisted_25$3 = {
  class: "dm-action-pair",
  role: "group",
  "aria-label": "上传限速运行操作"
};
const _hoisted_26$3 = { class: "dm-upload-summary mt-4" };
const _hoisted_27$3 = { class: "dm-monitor-metric" };
const _hoisted_28$3 = { class: "dm-monitor-metric" };
const _hoisted_29$3 = { class: "dm-monitor-metric" };
const _hoisted_30$3 = { class: "dm-monitor-metric" };
const _hoisted_31$3 = {
  key: 1,
  class: "dm-upload-status-grid"
};
const _hoisted_32$2 = { class: "dm-upload-status-head" };
const _hoisted_33$2 = { class: "min-w-0" };
const _hoisted_34$2 = { class: "text-body-2" };
const _hoisted_35$2 = { class: "text-caption text-medium-emphasis" };
const _hoisted_36$2 = { class: "dm-upload-values" };
const _hoisted_37$2 = {
  key: 0,
  class: "text-caption text-warning mt-2 dm-break-text"
};
const _hoisted_38$2 = {
  key: 2,
  class: "dm-monitor-empty"
};
const _hoisted_39$2 = {
  key: 3,
  class: "dm-upload-site-status"
};
const _hoisted_40$2 = { class: "min-w-0" };
const _hoisted_41$2 = { class: "text-body-2" };
const _hoisted_42$2 = { class: "text-caption text-medium-emphasis" };
const _hoisted_43$2 = { class: "text-caption" };
const _hoisted_44$2 = { class: "text-caption" };
const _hoisted_45$2 = { class: "text-caption" };
const _hoisted_46$2 = {
  key: 4,
  class: "dm-monitor-empty"
};

const {computed: computed$3,ref: ref$3,watch: watch$3,onMounted: onMounted$2,onBeforeUnmount: onBeforeUnmount$1,toRefs: toRefs$2,useId: useId$3} = await importShared('vue');
const UPLOAD_STATUS_REFRESH_INTERVAL_MS = 30_000;

const _sfc_main$4 = {
  __name: 'UploadLimitPane',
  props: {
  form: { type: Object, required: true },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
  savedConfig: { type: Object, default: () => ({}) },
  configHydrationReady: { type: Boolean, default: true },
  downloaderItems: { type: Array, default: () => [] },
  overview: { type: Object, default: null },
  activeMain: { type: String, default: '' },
  activeSub: { type: String, default: '' },
  draftRevision: { type: Number, default: 0 },
  refreshOverview: { type: Function, required: true },
},
  emits: ['overview'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const emit = __emit;
const { form, canManage, downloaderItems, overview, activeMain, activeSub } = toRefs$2(props);
const { getApi, postJsonApi, configRequestScope } = useConfigPane(props);
const controlId = useId$3();
const uploadSiteItems = ref$3([]);
const uploadSiteScanErrors = ref$3([]);
const uploadScanningSites = ref$3(false);
const uploadActionRunning = ref$3('');
const uploadMessage = ref$3('');
const uploadMessageStatus = ref$3('info');
const uploadRestoreDialog = ref$3(false);
const uploadClearDialog = ref$3(false);
const uploadSiteRulesDirty = ref$3(false);
const uploadSiteRulesError = ref$3('');
let uploadSiteRulesTimer = null;
let pendingUploadSiteRules = null;
let uploadStatusRefreshTimer = null;
let uploadStatusRefreshPending = false;
let uploadSiteRulesSaveTail = Promise.resolve();
let uploadSiteRulesRevision = 0;
let uploadSiteScanTail = Promise.resolve();
const uploadDownloaderItems = computed$3(() => downloaderItems.value.filter(item => ['qbittorrent', 'transmission'].includes(item.type)));
const uploadSelectedDownloaders = computed$3(() => {
  const selected = new Set(form.value.upload_limit_downloaders || []);
  return uploadDownloaderItems.value.filter(item => selected.has(item.value))
});
const uploadMissingLimits = computed$3(() => uploadSelectedDownloaders.value.filter(
  item => !uploadDownloaderLimit(item.value),
));
const uploadConfigDraftDirty = computed$3(() => {
  const keys = new Set([...Object.keys(form.value || {}), ...Object.keys(props.savedConfig || {})]
    .filter(key => key.startsWith('upload_limit_') && key !== 'upload_limit_site_rules'));
  return [...keys].some(key => JSON.stringify(form.value?.[key]) !== JSON.stringify(props.savedConfig?.[key]))
});
const uploadLimit = computed$3(() => overview.value?.upload_limit || {});
const uploadLimitDownloaderRows = computed$3(() => uploadLimit.value.downloaders || []);
const uploadLimitSiteRows = computed$3(() => uploadLimit.value.sites || []);
const uploadSiteRuleRows = computed$3(() => Object.entries(form.value.upload_limit_site_rules || {})
  .map(([name, rule]) => ({ name, limit_kib: Number(rule?.limit_kib || 0) || null }))
  .sort((left, right) => left.name.localeCompare(right.name, 'zh-CN')));
const uploadLimitStatus = computed$3(() => {
  const status = uploadLimit.value.service_status;
  return {
    disabled: { label: '未启用', color: 'default' },
    starting: { label: '启动中', color: 'info' },
    running: { label: '分配中', color: 'success' },
    degraded: { label: '部分异常', color: 'warning' },
    error: { label: '状态异常', color: 'error' },
  }[status] || { label: '未启用', color: 'default' }
});
function uploadDownloaderLimit(downloaderId) {
  const value = Number(form.value.upload_limit_downloader_limits_kib?.[downloaderId] || 0);
  return value > 0 ? value : null
}

function setUploadDownloaderLimit(downloaderId, value) {
  if (!canManage.value) return
  const mapping = { ...(form.value.upload_limit_downloader_limits_kib || {}) };
  const normalized = Number(value);
  if (Number.isFinite(normalized) && normalized > 0) mapping[downloaderId] = Math.floor(normalized);
  else delete mapping[downloaderId];
  form.value.upload_limit_downloader_limits_kib = mapping;
}

function formatUploadRate(value) {
  const speed = Number(value || 0);
  if (speed >= 1024 * 1024) return `${(speed / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(speed / 1024).toFixed(1)} KiB/s`
}

function cloneUploadSiteRules(rules = form.value.upload_limit_site_rules) {
  return Object.fromEntries(Object.entries(rules || {}).map(([name, rule]) => [name, { ...rule }]))
}

function queueUploadSiteRulesSave(rules) {
  const snapshot = cloneUploadSiteRules(rules);
  const revision = ++uploadSiteRulesRevision;
  const draftRevision = props.draftRevision;
  const pluginId = props.pluginId;
  const api = props.api;
  const ownsContext = configRequestScope();
  const ownsDraft = () => ownsContext() && draftRevision === props.draftRevision && pluginId === props.pluginId && api === props.api && canManage.value;
  uploadSiteRulesSaveTail = uploadSiteRulesSaveTail.catch(() => undefined).then(async () => {
    if (!ownsDraft()) return null
    const response = await postPluginJsonApi(api, pluginId, 'upload_limit_site_rules_update', { rules: snapshot });
    if (!ownsDraft()) return null
    if (response?.code !== 0) throw new Error(response?.msg || '站点策略保存失败')
    if (revision === uploadSiteRulesRevision) {
      uploadSiteRulesError.value = '';
      form.value.upload_limit_site_rules = cloneUploadSiteRules(response?.rules || snapshot);
      uploadMessageStatus.value = 'success';
      uploadMessage.value = response?.msg || '站点策略已立即生效';
    }
    return response
  }).catch(error => {
    if (isApiRequestCancellation(error)) throw error
    if (!ownsDraft()) return null
    if (revision === uploadSiteRulesRevision) {
      uploadSiteRulesError.value = error?.message || '站点策略保存失败';
      uploadMessageStatus.value = 'error';
      uploadMessage.value = error?.message || '站点策略保存失败';
      pendingUploadSiteRules ??= snapshot;
      uploadSiteRulesDirty.value = true;
    }
    throw error
  });
  void uploadSiteRulesSaveTail.catch(() => undefined);
  return uploadSiteRulesSaveTail
}

async function flushUploadSiteRulesSave() {
  const owns = configRequestScope();
  clearTimeout(uploadSiteRulesTimer);
  uploadSiteRulesTimer = null;
  do {
    if (!owns()) return
    if (pendingUploadSiteRules) {
      if (!canManage.value) throw new Error('站点策略未保存：当前登录身份没有管理权限')
      const rules = pendingUploadSiteRules;
      pendingUploadSiteRules = null;
      queueUploadSiteRulesSave(rules);
    }
    const tail = uploadSiteRulesSaveTail;
    await tail;
    if (!owns()) return
    if (tail !== uploadSiteRulesSaveTail) continue
    if (!pendingUploadSiteRules) break
  } while (true)
  uploadSiteRulesDirty.value = false;
  uploadSiteRulesError.value = '';
}

function scheduleUploadSiteRulesSave(rules) {
  if (!canManage.value || busy.value) return
  clearTimeout(uploadSiteRulesTimer);
  pendingUploadSiteRules = cloneUploadSiteRules(rules);
  uploadSiteRulesRevision++;
  uploadSiteRulesDirty.value = true;
  uploadSiteRulesError.value = '';
  uploadSiteRulesTimer = setTimeout(() => { void flushUploadSiteRulesSave().catch(() => undefined); }, 450);
}

function flushFromInput() {
  void flushUploadSiteRulesSave().catch(() => undefined);
}

function setUploadSiteRule(siteName, value) {
  if (!canManage.value || busy.value) return
  const rules = Object.fromEntries(Object.entries(form.value.upload_limit_site_rules || {}).map(([name, rule]) => [name, { ...rule }]));
  const current = rules[siteName] || { limit_kib: 0 };
  const limit = Number(value);
  current.limit_kib = Number.isFinite(limit) && limit > 0 ? Math.floor(limit) : 0;
  rules[siteName] = current;
  form.value.upload_limit_site_rules = rules;
  scheduleUploadSiteRulesSave(rules);
}

function removeUploadSiteRule(siteName) {
  if (!canManage.value || busy.value) return
  const rules = Object.fromEntries(Object.entries(form.value.upload_limit_site_rules || {}).map(([name, rule]) => [name, { ...rule }]));
  delete rules[siteName];
  form.value.upload_limit_site_rules = rules;
  scheduleUploadSiteRulesSave(rules);
}

async function clearUploadSiteRules() {
  if (!canManage.value || busy.value || !uploadClearDialog.value) return
  const owns = configRequestScope();
  uploadActionRunning.value = 'site-rules';
  uploadMessage.value = '';
  const previousRules = Object.fromEntries(Object.entries(form.value.upload_limit_site_rules || {}).map(([name, rule]) => [name, { ...rule }]));
  let clearingRules = false;
  try {
    await flushUploadSiteRulesSave();
    if (!owns() || !canManage.value) return
    form.value.upload_limit_site_rules = {};
    clearingRules = true;
    const response = await queueUploadSiteRulesSave({});
    if (!owns() || !response) return
    form.value.upload_limit_site_rules = {};
    uploadSiteItems.value = [];
    uploadSiteScanErrors.value = [];
    uploadClearDialog.value = false;
    uploadMessageStatus.value = 'success';
    uploadMessage.value = '站点策略已清空并立即生效；所有任务仅受下载器全局上限约束';
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    form.value.upload_limit_site_rules = previousRules;
    if (clearingRules) {
      pendingUploadSiteRules = null;
      uploadSiteRulesDirty.value = false;
      uploadSiteRulesSaveTail = Promise.resolve();
    }
    uploadMessageStatus.value = 'error';
    uploadMessage.value = error?.message || '站点策略清空失败';
  } finally {
    if (owns()) uploadActionRunning.value = '';
  }
}

function applyUploadStatus(response) {
  if (!response || (response.code !== 0 && !response.service_status)) return
  emit('overview', { ...(overview.value || {}), upload_limit: response });
}

async function refreshUploadLimitStatus({ silent = false } = {}) {
  const owns = configRequestScope();
  if (!silent) {
    uploadActionRunning.value = 'refresh';
    uploadMessage.value = '';
  }
  try {
    const response = await getApi(
      'upload_limit_status',
      silent ? { feedback: 'silent' } : {},
    );
    if (!owns()) return
    applyUploadStatus(response);
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    if (silent) console.error('上传限速状态自动刷新失败:', error);
    else {
      uploadMessageStatus.value = 'error';
      uploadMessage.value = error?.message || '状态刷新失败';
    }
  } finally {
    if (!silent && owns()) uploadActionRunning.value = '';
  }
}

function isUploadStatusVisible() {
  return activeMain.value === 'upload'
    && activeSub.value === 'upload_status'
    && document.visibilityState === 'visible'
}

async function refreshVisibleUploadLimitStatus() {
  if (!isUploadStatusVisible() || uploadStatusRefreshPending || uploadActionRunning.value) return
  uploadStatusRefreshPending = true;
  try {
    await refreshUploadLimitStatus({ silent: true });
  } finally {
    uploadStatusRefreshPending = false;
  }
}

function stopUploadStatusAutoRefresh() {
  if (!uploadStatusRefreshTimer) return
  window.clearInterval(uploadStatusRefreshTimer);
  uploadStatusRefreshTimer = null;
}

function syncUploadStatusAutoRefresh() {
  stopUploadStatusAutoRefresh();
  if (!isUploadStatusVisible()) return
  void refreshVisibleUploadLimitStatus();
  uploadStatusRefreshTimer = window.setInterval(refreshVisibleUploadLimitStatus, UPLOAD_STATUS_REFRESH_INTERVAL_MS);
}

watch$3([activeMain, activeSub], syncUploadStatusAutoRefresh, { flush: 'post' });
async function scanUploadSites() {
  const owns = configRequestScope();
  uploadMessage.value = '';
  uploadSiteScanErrors.value = [];
  if (!form.value.upload_limit_downloaders?.length) {
    uploadMessageStatus.value = 'warning';
    uploadMessage.value = '请先选择限速下载器';
    return
  }
  uploadScanningSites.value = true;
  const scanOperation = (async () => {
    await flushUploadSiteRulesSave();
    if (!owns()) return null
    return postJsonApi('upload_limit_site_tags', {
      downloaders: form.value.upload_limit_downloaders,
      rules: cloneUploadSiteRules(),
    })
  })();
  uploadSiteScanTail = scanOperation;
  try {
    const response = await scanOperation;
    if (!owns()) return
    uploadSiteItems.value = response?.items || [];
    uploadSiteScanErrors.value = Array.isArray(response?.errors) ? response.errors : [];
    form.value.upload_limit_site_rules = response?.rules || form.value.upload_limit_site_rules || {};
    uploadMessageStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error');
    uploadMessage.value = response?.msg || `扫描到 ${uploadSiteItems.value.length} 个站点标签，策略已立即生效`;
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    uploadMessageStatus.value = 'error';
    uploadMessage.value = error?.message || '站点扫描失败';
  } finally {
    if (uploadSiteScanTail === scanOperation) uploadSiteScanTail = Promise.resolve();
    if (owns()) uploadScanningSites.value = false;
  }
}

async function reallocateUploadLimits() {
  if (!props.configHydrationReady) {
    uploadMessageStatus.value = 'warning';
    uploadMessage.value = '配置仍在读取，请完成回填后再分配。';
    return
  }
  if (uploadConfigDraftDirty.value) {
    uploadMessageStatus.value = 'warning';
    uploadMessage.value = '上传限速设置有未保存修改，请先保存配置再分配。';
    return
  }
  const owns = configRequestScope();
  uploadActionRunning.value = 'reallocate';
  uploadMessage.value = '';
  try {
    await uploadSiteScanTail;
    await flushUploadSiteRulesSave();
    if (!owns()) return
    const response = await postJsonApi('upload_limit_reallocate', {});
    if (!owns()) return
    applyUploadStatus(response);
    uploadMessageStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error');
    uploadMessage.value = response?.msg || '上传额度已重新分配';
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    uploadMessageStatus.value = 'error';
    uploadMessage.value = error?.message || '重新分配失败';
  } finally {
    if (owns()) uploadActionRunning.value = '';
  }
}

async function disableAndRestoreUploadLimits() {
  const owns = configRequestScope();
  uploadActionRunning.value = 'restore';
  uploadMessage.value = '';
  try {
    const response = await postJsonApi('upload_limit_disable_restore', {});
    if (!owns()) return
    form.value.upload_limit_enabled = false;
    uploadRestoreDialog.value = false;
    await refreshUploadLimitStatus();
    if (!owns()) return
    uploadMessageStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error');
    uploadMessage.value = response?.msg || '上传限速已停用并恢复';
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    uploadMessageStatus.value = 'error';
    uploadMessage.value = error?.message || '停用恢复失败';
  } finally {
    if (owns()) uploadActionRunning.value = '';
  }
}


onMounted$2(() => {
  document.addEventListener('visibilitychange', syncUploadStatusAutoRefresh);
  syncUploadStatusAutoRefresh();
});
onBeforeUnmount$1(() => {
  clearTimeout(uploadSiteRulesTimer);
  stopUploadStatusAutoRefresh();
  document.removeEventListener('visibilitychange', syncUploadStatusAutoRefresh);
});
watch$3(() => [props.draftRevision, props.pluginId, props.api], () => {
  clearTimeout(uploadSiteRulesTimer);
  pendingUploadSiteRules = null;
  uploadSiteRulesDirty.value = false;
  uploadSiteRulesError.value = '';
  uploadSiteRulesRevision++;
  uploadSiteItems.value = [];
  uploadSiteScanErrors.value = [];
  uploadActionRunning.value = '';
  uploadScanningSites.value = false;
  uploadMessage.value = '';
  uploadRestoreDialog.value = false;
  uploadClearDialog.value = false;
}, { flush: 'sync' });
watch$3(canManage, allowed => {
  if (!allowed) clearTimeout(uploadSiteRulesTimer);
}, { flush: 'sync' });
const busy = computed$3(() => Boolean(uploadActionRunning.value || uploadScanningSites.value));
async function flushPendingSave() {
  await uploadSiteScanTail;
  await flushUploadSiteRulesSave();
}
function handleBack() {
  if (busy.value) return false
  for (const dialog of [uploadClearDialog, uploadRestoreDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
__expose({ flushPendingSave, busy, handleBack, dirty: uploadSiteRulesDirty, refresh: refreshUploadLimitStatus });

return (_ctx, _cache) => {
  const _component_VSwitch = _resolveComponent$3("VSwitch");
  const _component_VSelect = _resolveComponent$3("VSelect");
  const _component_VCol = _resolveComponent$3("VCol");
  const _component_VRow = _resolveComponent$3("VRow");
  const _component_VIcon = _resolveComponent$3("VIcon");
  const _component_VTextField = _resolveComponent$3("VTextField");
  const _component_VAlert = _resolveComponent$3("VAlert");
  const _component_VBtn = _resolveComponent$3("VBtn");
  const _component_VCard = _resolveComponent$3("VCard");
  const _component_VMenu = _resolveComponent$3("VMenu");
  const _component_VChip = _resolveComponent$3("VChip");
  const _component_VAvatar = _resolveComponent$3("VAvatar");
  const _component_VCardTitle = _resolveComponent$3("VCardTitle");
  const _component_VCardSubtitle = _resolveComponent$3("VCardSubtitle");
  const _component_VCardItem = _resolveComponent$3("VCardItem");
  const _component_VDivider = _resolveComponent$3("VDivider");
  const _component_VCardText = _resolveComponent$3("VCardText");
  const _component_VSpacer = _resolveComponent$3("VSpacer");
  const _component_VCardActions = _resolveComponent$3("VCardActions");
  const _component_VDialog = _resolveComponent$3("VDialog");

  return (_openBlock$3(), _createElementBlock$3("div", _hoisted_1$3, [
    (_unref$3(activeSub) === 'upload_basic')
      ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_2$3, [
          _cache[15] || (_cache[15] = _createElementVNode$3("div", { class: "dm-form-section-heading" }, [
            _createElementVNode$3("div", { class: "dm-section-title" }, "基础设置")
          ], -1)),
          _createElementVNode$3("div", _hoisted_3$3, [
            _createElementVNode$3("div", _hoisted_4$3, [
              _createElementVNode$3("span", {
                id: `${_unref$3(controlId)}-upload`
              }, "启用上传限速", 8, _hoisted_5$3),
              _createVNode$3(_component_VSwitch, {
                disabled: !_unref$3(canManage),
                modelValue: _unref$3(form).upload_limit_enabled,
                "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((_unref$3(form).upload_limit_enabled) = $event)),
                "aria-labelledby": `${_unref$3(controlId)}-upload`,
                color: "success",
                density: "compact",
                inset: "",
                "hide-details": ""
              }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
            ])
          ]),
          _createVNode$3(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
            default: _withCtx$3(() => [
              _createVNode$3(_component_VCol, {
                cols: "12",
                class: "dm-form-field"
              }, {
                default: _withCtx$3(() => [
                  _createVNode$3(_component_VSelect, {
                    disabled: !_unref$3(canManage),
                    modelValue: _unref$3(form).upload_limit_downloaders,
                    "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((_unref$3(form).upload_limit_downloaders) = $event)),
                    label: "限速下载器",
                    density: "compact",
                    variant: "outlined",
                    items: uploadDownloaderItems.value,
                    multiple: "",
                    clearable: "",
                    "hide-details": "",
                    class: "dm-multiselect"
                  }, {
                    selection: _withCtx$3(({ item, index }) => [
                      (index < 3)
                        ? (_openBlock$3(), _createBlock$3(_sfc_main$5, {
                            key: 0,
                            item: item,
                            index: index,
                            total: _unref$3(form).upload_limit_downloaders.length
                          }, null, 8, ["item", "index", "total"]))
                        : _createCommentVNode$3("", true)
                    ]),
                    _: 1
                  }, 8, ["disabled", "modelValue", "items"])
                ]),
                _: 1
              })
            ]),
            _: 1
          }),
          _cache[16] || (_cache[16] = _createElementVNode$3("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$3("div", { class: "dm-section-title" }, "下载器总上限")
          ], -1)),
          (uploadSelectedDownloaders.value.length)
            ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_6$3, [
                (_openBlock$3(true), _createElementBlock$3(_Fragment$3, null, _renderList$3(uploadSelectedDownloaders.value, (item) => {
                  return (_openBlock$3(), _createElementBlock$3("div", {
                    key: item.value,
                    class: "dm-upload-config-row"
                  }, [
                    _createElementVNode$3("div", _hoisted_7$3, [
                      _createVNode$3(_component_VIcon, {
                        icon: item.type === 'transmission' ? 'mdi-transmission-tower' : 'mdi-download-network-outline',
                        size: "19",
                        class: "text-medium-emphasis"
                      }, null, 8, ["icon"]),
                      _createElementVNode$3("div", _hoisted_8$3, [
                        _createElementVNode$3("strong", null, _toDisplayString$3(item.title), 1),
                        _createElementVNode$3("div", _hoisted_9$3, _toDisplayString$3(item.type === 'transmission' ? 'Transmission Session 上传上限' : 'qBittorrent 普通与备用上传上限'), 1)
                      ])
                    ]),
                    _createVNode$3(_component_VTextField, {
                      disabled: !_unref$3(canManage),
                      "model-value": uploadDownloaderLimit(item.value),
                      "onUpdate:modelValue": $event => (setUploadDownloaderLimit(item.value, $event)),
                      label: "总上限",
                      suffix: "KiB/s",
                      type: "number",
                      min: "1",
                      step: "1",
                      density: "compact",
                      variant: "outlined",
                      placeholder: "正整数 KiB/s，必填",
                      required: "",
                      "hide-details": ""
                    }, null, 8, ["disabled", "model-value", "onUpdate:modelValue"])
                  ]))
                }), 128))
              ]))
            : (_openBlock$3(), _createElementBlock$3("div", _hoisted_10$3, "尚未选择限速下载器")),
          (_unref$3(form).upload_limit_enabled && !uploadSelectedDownloaders.value.length)
            ? (_openBlock$3(), _createBlock$3(_component_VAlert, {
                key: 2,
                type: "warning",
                variant: "tonal",
                density: "compact",
                class: "mt-4"
              }, {
                default: _withCtx$3(() => [...(_cache[14] || (_cache[14] = [
                  _createTextVNode$3(" 请至少选择一个 qBittorrent 或 Transmission 下载器，并设置正整数总上限。 ", -1)
                ]))]),
                _: 1
              }))
            : (_unref$3(form).upload_limit_enabled && uploadMissingLimits.value.length)
              ? (_openBlock$3(), _createBlock$3(_component_VAlert, {
                  key: 3,
                  type: "warning",
                  variant: "tonal",
                  density: "compact",
                  class: "mt-4"
                }, {
                  default: _withCtx$3(() => [
                    _createTextVNode$3(_toDisplayString$3(uploadMissingLimits.value.map(item => item.title).join('、')) + " 尚未设置正整数总上限，保存后上传限速不会启动。 ", 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode$3("", true),
          _cache[17] || (_cache[17] = _createElementVNode$3("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$3("div", { class: "dm-section-title" }, "新种宽限")
          ], -1)),
          _createVNode$3(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
            default: _withCtx$3(() => [
              _createVNode$3(_component_VCol, {
                cols: "12",
                class: "dm-form-field"
              }, {
                default: _withCtx$3(() => [
                  _createVNode$3(_component_VTextField, {
                    disabled: !_unref$3(canManage),
                    modelValue: _unref$3(form).upload_limit_grace_minutes,
                    "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((_unref$3(form).upload_limit_grace_minutes) = $event)),
                    modelModifiers: { number: true },
                    label: "新种宽限",
                    suffix: "分钟",
                    type: "number",
                    min: "0",
                    max: "1440",
                    density: "compact",
                    variant: "outlined",
                    placeholder: "0–1440，默认 30",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]))
      : _createCommentVNode$3("", true),
    (_unref$3(activeSub) === 'upload_filter')
      ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_11$3, [
          _createElementVNode$3("div", _hoisted_12$3, [
            _createElementVNode$3("div", _hoisted_13$3, [
              _cache[20] || (_cache[20] = _createElementVNode$3("div", { class: "dm-section-title" }, "站点策略", -1)),
              _cache[21] || (_cache[21] = _createElementVNode$3("span", { class: "text-caption text-medium-emphasis" }, "修改即时生效", -1)),
              _createVNode$3(_component_VMenu, { "close-on-content-click": false }, {
                activator: _withCtx$3(({ props: helpProps }) => [
                  _createVNode$3(_component_VBtn, _mergeProps$2(helpProps, {
                    size: "small",
                    variant: "text",
                    title: "站点限速生效方式",
                    "aria-label": "站点限速生效方式"
                  }), {
                    default: _withCtx$3(() => [...(_cache[18] || (_cache[18] = [
                      _createTextVNode$3("?", -1)
                    ]))]),
                    _: 1
                  }, 16)
                ]),
                default: _withCtx$3(() => [
                  _createVNode$3(_component_VCard, {
                    class: "dm-help-content pa-3",
                    "max-width": "420"
                  }, {
                    default: _withCtx$3(() => [...(_cache[19] || (_cache[19] = [
                      _createTextVNode$3("站点上限输入停顿 450 毫秒后自动保存并即时生效；离开输入框、按回车、保存配置、扫描站点或立即分配前会同步待保存修改。0 或留空不设独立上限，所有任务仍受下载器全局上限约束。", -1)
                    ]))]),
                    _: 1
                  })
                ]),
                _: 1
              })
            ]),
            (uploadSiteRulesDirty.value || uploadSiteRulesError.value)
              ? (_openBlock$3(), _createElementBlock$3("span", {
                  key: 0,
                  class: _normalizeClass$2(["text-caption", { 'text-error': uploadSiteRulesError.value }]),
                  role: "status",
                  "aria-live": "polite"
                }, _toDisplayString$3(uploadSiteRulesError.value ? '同步失败 · ' + uploadSiteRulesError.value : '策略待同步'), 3))
              : _createCommentVNode$3("", true)
          ]),
          _createElementVNode$3("div", _hoisted_14$3, [
            _createVNode$3(_component_VSelect, {
              disabled: !_unref$3(canManage),
              modelValue: _unref$3(form).upload_limit_downloaders,
              "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((_unref$3(form).upload_limit_downloaders) = $event)),
              class: "dm-cleanup-select dm-multiselect",
              items: uploadDownloaderItems.value,
              label: "限速下载器",
              multiple: "",
              clearable: "",
              density: "compact",
              variant: "outlined",
              "hide-details": ""
            }, {
              selection: _withCtx$3(({ item, index }) => [
                (index < 3)
                  ? (_openBlock$3(), _createBlock$3(_sfc_main$5, {
                      key: 0,
                      item: item,
                      index: index,
                      total: _unref$3(form).upload_limit_downloaders.length
                    }, null, 8, ["item", "index", "total"]))
                  : _createCommentVNode$3("", true)
              ]),
              _: 1
            }, 8, ["disabled", "modelValue", "items"]),
            _createElementVNode$3("div", _hoisted_15$3, [
              _createVNode$3(_component_VBtn, {
                size: "small",
                color: "primary",
                variant: "tonal",
                "prepend-icon": "mdi-radar",
                loading: uploadScanningSites.value,
                disabled: !_unref$3(canManage) || uploadActionRunning.value === 'site-rules' || uploadActionRunning.value === 'reallocate',
                title: "扫描站点标签并更新策略，立即生效",
                onClick: scanUploadSites
              }, {
                default: _withCtx$3(() => [...(_cache[22] || (_cache[22] = [
                  _createTextVNode$3("扫描并更新策略", -1)
                ]))]),
                _: 1
              }, 8, ["loading", "disabled"]),
              _createVNode$3(_component_VBtn, {
                size: "small",
                color: "error",
                variant: "tonal",
                "prepend-icon": "mdi-delete-sweep-outline",
                disabled: !_unref$3(canManage) || !uploadSiteRuleRows.value.length || uploadScanningSites.value || uploadActionRunning.value === 'reallocate',
                loading: uploadActionRunning.value === 'site-rules',
                title: "确认后清空全部站点策略，立即生效",
                onClick: _cache[4] || (_cache[4] = $event => (uploadClearDialog.value = true))
              }, {
                default: _withCtx$3(() => [...(_cache[23] || (_cache[23] = [
                  _createTextVNode$3("清空策略", -1)
                ]))]),
                _: 1
              }, 8, ["disabled", "loading"])
            ])
          ]),
          (uploadMessage.value)
            ? (_openBlock$3(), _createBlock$3(_component_VAlert, {
                key: 0,
                type: uploadMessageStatus.value,
                variant: "tonal",
                density: "compact",
                closable: "",
                class: "mt-3",
                "onClick:close": _cache[5] || (_cache[5] = $event => (uploadMessage.value = ''))
              }, {
                default: _withCtx$3(() => [
                  _createTextVNode$3(_toDisplayString$3(uploadMessage.value), 1)
                ]),
                _: 1
              }, 8, ["type"]))
            : _createCommentVNode$3("", true),
          (uploadSiteRuleRows.value.length)
            ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_16$3, [
                (_openBlock$3(true), _createElementBlock$3(_Fragment$3, null, _renderList$3(uploadSiteRuleRows.value, (row) => {
                  return (_openBlock$3(), _createElementBlock$3("div", {
                    key: row.name,
                    class: "dm-upload-site-row"
                  }, [
                    _createElementVNode$3("div", _hoisted_17$3, [
                      _createVNode$3(_component_VIcon, {
                        icon: "mdi-home-outline",
                        size: "19",
                        class: "text-medium-emphasis"
                      }),
                      _createElementVNode$3("div", _hoisted_18$3, [
                        _createElementVNode$3("strong", _hoisted_19$3, _toDisplayString$3(row.name), 1),
                        _createElementVNode$3("div", _hoisted_20$3, _toDisplayString$3(_unref$3(form).tag_siteprefix || '🏠') + _toDisplayString$3(row.name), 1)
                      ])
                    ]),
                    _createVNode$3(_component_VTextField, {
                      "model-value": row.limit_kib,
                      "onUpdate:modelValue": $event => (setUploadSiteRule(row.name, $event)),
                      onBlur: flushFromInput,
                      onKeydown: _withKeys$1(_withModifiers$1(flushFromInput, ["prevent"]), ["enter"]),
                      label: "合计上限",
                      suffix: "KiB/s",
                      type: "number",
                      min: "0",
                      step: "1",
                      clearable: "",
                      density: "compact",
                      variant: "outlined",
                      disabled: !_unref$3(canManage) || uploadScanningSites.value || uploadActionRunning.value === 'site-rules' || uploadActionRunning.value === 'reallocate',
                      placeholder: "KiB/s，0 或留空不限",
                      "hide-details": ""
                    }, null, 8, ["model-value", "onUpdate:modelValue", "onKeydown", "disabled"]),
                    _createVNode$3(_component_VBtn, {
                      icon: "mdi-delete-outline",
                      size: "small",
                      color: "error",
                      variant: "text",
                      title: "移除站点策略并即时生效，不删除种子或数据",
                      "aria-label": "移除站点策略",
                      disabled: !_unref$3(canManage) || uploadScanningSites.value || uploadActionRunning.value === 'site-rules' || uploadActionRunning.value === 'reallocate',
                      onClick: $event => (removeUploadSiteRule(row.name))
                    }, null, 8, ["disabled", "onClick"])
                  ]))
                }), 128))
              ]))
            : (_openBlock$3(), _createElementBlock$3("div", _hoisted_21$3, "暂无站点策略"))
        ]))
      : _createCommentVNode$3("", true),
    (_unref$3(activeSub) === 'upload_status')
      ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_22$3, [
          _createElementVNode$3("div", _hoisted_23$3, [
            _cache[26] || (_cache[26] = _createElementVNode$3("div", null, [
              _createElementVNode$3("div", { class: "dm-section-title mb-1" }, "运行状态")
            ], -1)),
            _createElementVNode$3("div", _hoisted_24$3, [
              _createVNode$3(_component_VBtn, {
                size: "small",
                variant: "text",
                icon: "mdi-refresh",
                title: "刷新上传限速状态",
                "aria-label": "刷新上传限速状态",
                loading: uploadActionRunning.value === 'refresh',
                onClick: refreshUploadLimitStatus
              }, null, 8, ["loading"]),
              _createElementVNode$3("div", _hoisted_25$3, [
                _createVNode$3(_component_VBtn, {
                  size: "small",
                  color: "primary",
                  variant: "tonal",
                  "prepend-icon": "mdi-call-split",
                  loading: uploadActionRunning.value === 'reallocate',
                  disabled: !_unref$3(canManage) || !uploadLimit.value.enabled || uploadScanningSites.value || uploadActionRunning.value === 'site-rules',
                  onClick: reallocateUploadLimits
                }, {
                  default: _withCtx$3(() => [...(_cache[24] || (_cache[24] = [
                    _createTextVNode$3("立即分配", -1)
                  ]))]),
                  _: 1
                }, 8, ["loading", "disabled"]),
                _createVNode$3(_component_VBtn, {
                  size: "small",
                  color: "warning",
                  variant: "tonal",
                  "prepend-icon": "mdi-backup-restore",
                  title: "停用上传限速并恢复接管前设置",
                  disabled: !_unref$3(canManage) || !uploadLimit.value.active && !uploadLimit.value.enabled,
                  onClick: _cache[6] || (_cache[6] = $event => (uploadRestoreDialog.value = true))
                }, {
                  default: _withCtx$3(() => [...(_cache[25] || (_cache[25] = [
                    _createTextVNode$3("停用恢复", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"])
              ])
            ])
          ]),
          (uploadMessage.value)
            ? (_openBlock$3(), _createBlock$3(_component_VAlert, {
                key: 0,
                type: uploadMessageStatus.value,
                variant: "tonal",
                density: "compact",
                closable: "",
                class: "mt-3",
                "onClick:close": _cache[7] || (_cache[7] = $event => (uploadMessage.value = ''))
              }, {
                default: _withCtx$3(() => [
                  _createTextVNode$3(_toDisplayString$3(uploadMessage.value), 1)
                ]),
                _: 1
              }, 8, ["type"]))
            : _createCommentVNode$3("", true),
          (_openBlock$3(true), _createElementBlock$3(_Fragment$3, null, _renderList$3(uploadLimit.value.errors || [], (error) => {
            return (_openBlock$3(), _createBlock$3(_component_VAlert, {
              key: error,
              type: "warning",
              variant: "tonal",
              density: "compact",
              class: "mt-2"
            }, {
              default: _withCtx$3(() => [
                _createTextVNode$3(_toDisplayString$3(error), 1)
              ]),
              _: 2
            }, 1024))
          }), 128)),
          (_openBlock$3(true), _createElementBlock$3(_Fragment$3, null, _renderList$3(uploadSiteScanErrors.value, (item) => {
            return (_openBlock$3(), _createBlock$3(_component_VAlert, {
              key: item.downloader + ':' + item.message,
              type: "warning",
              variant: "tonal",
              density: "compact",
              class: "mt-2"
            }, {
              default: _withCtx$3(() => [
                _createTextVNode$3(_toDisplayString$3(item.downloader) + " · " + _toDisplayString$3(item.message), 1)
              ]),
              _: 2
            }, 1024))
          }), 128)),
          _createElementVNode$3("div", _hoisted_26$3, [
            _createElementVNode$3("div", _hoisted_27$3, [
              _cache[27] || (_cache[27] = _createElementVNode$3("span", null, "服务", -1)),
              _createElementVNode$3("strong", null, _toDisplayString$3(uploadLimitStatus.value.label), 1)
            ]),
            _createElementVNode$3("div", _hoisted_28$3, [
              _cache[28] || (_cache[28] = _createElementVNode$3("span", null, "实时速率", -1)),
              _createElementVNode$3("strong", null, _toDisplayString$3(formatUploadRate(uploadLimit.value.upload_rate_bps)), 1)
            ]),
            _createElementVNode$3("div", _hoisted_29$3, [
              _cache[29] || (_cache[29] = _createElementVNode$3("span", null, "受限任务", -1)),
              _createElementVNode$3("strong", null, _toDisplayString$3(uploadLimit.value.managed_torrents || 0), 1)
            ]),
            _createElementVNode$3("div", _hoisted_30$3, [
              _cache[30] || (_cache[30] = _createElementVNode$3("span", null, "宽限任务", -1)),
              _createElementVNode$3("strong", null, _toDisplayString$3(uploadLimit.value.grace_torrents || 0), 1)
            ])
          ]),
          _cache[37] || (_cache[37] = _createElementVNode$3("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$3("div", { class: "dm-section-title" }, "下载器状态")
          ], -1)),
          (uploadLimitDownloaderRows.value.length)
            ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_31$3, [
                (_openBlock$3(true), _createElementBlock$3(_Fragment$3, null, _renderList$3(uploadLimitDownloaderRows.value, (item) => {
                  return (_openBlock$3(), _createElementBlock$3("div", {
                    key: item.id,
                    class: "dm-upload-status-card"
                  }, [
                    _createElementVNode$3("div", _hoisted_32$2, [
                      _createElementVNode$3("div", _hoisted_33$2, [
                        _createElementVNode$3("strong", _hoisted_34$2, _toDisplayString$3(item.id), 1),
                        _createElementVNode$3("div", _hoisted_35$2, _toDisplayString$3(item.type === 'transmission' ? 'Transmission' : 'qBittorrent'), 1)
                      ]),
                      _createVNode$3(_component_VChip, {
                        size: "x-small",
                        color: item.error ? 'warning' : 'success',
                        variant: "tonal"
                      }, {
                        default: _withCtx$3(() => [
                          _createTextVNode$3(_toDisplayString$3(item.error ? '异常' : '正常'), 1)
                        ]),
                        _: 2
                      }, 1032, ["color"])
                    ]),
                    _createElementVNode$3("div", _hoisted_36$2, [
                      _createElementVNode$3("span", null, [
                        _cache[31] || (_cache[31] = _createTextVNode$3("实时 ", -1)),
                        _createElementVNode$3("strong", null, _toDisplayString$3(formatUploadRate(item.upload_rate_bps)), 1)
                      ]),
                      _createElementVNode$3("span", null, [
                        _createTextVNode$3(_toDisplayString$3(item.type === 'transmission' ? 'Session 全局上限' : 'qBittorrent 全局上限') + " ", 1),
                        _createElementVNode$3("strong", null, _toDisplayString$3(item.total_limit_kib) + " KiB/s", 1)
                      ]),
                      _createElementVNode$3("span", null, [
                        _cache[32] || (_cache[32] = _createTextVNode$3("受限任务 ", -1)),
                        _createElementVNode$3("strong", null, _toDisplayString$3(item.managed_torrents || 0), 1)
                      ]),
                      _createElementVNode$3("span", null, [
                        _cache[33] || (_cache[33] = _createTextVNode$3("宽限任务 ", -1)),
                        _createElementVNode$3("strong", null, _toDisplayString$3(item.grace_torrents || 0), 1)
                      ])
                    ]),
                    (item.error)
                      ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_37$2, _toDisplayString$3(item.error), 1))
                      : _createCommentVNode$3("", true)
                  ]))
                }), 128))
              ]))
            : (_openBlock$3(), _createElementBlock$3("div", _hoisted_38$2, "当前没有启用的限速下载器")),
          _cache[38] || (_cache[38] = _createElementVNode$3("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$3("div", { class: "dm-section-title" }, "受限站点")
          ], -1)),
          (uploadLimitSiteRows.value.length)
            ? (_openBlock$3(), _createElementBlock$3("div", _hoisted_39$2, [
                (_openBlock$3(true), _createElementBlock$3(_Fragment$3, null, _renderList$3(uploadLimitSiteRows.value, (item) => {
                  return (_openBlock$3(), _createElementBlock$3("div", {
                    key: item.key,
                    class: "dm-upload-site-status-row"
                  }, [
                    _createElementVNode$3("div", _hoisted_40$2, [
                      _createElementVNode$3("strong", _hoisted_41$2, _toDisplayString$3(item.name), 1),
                      _createElementVNode$3("div", _hoisted_42$2, _toDisplayString$3(item.torrent_count) + " 个任务 · " + _toDisplayString$3(item.downloaders?.join('、')), 1)
                    ]),
                    _createElementVNode$3("span", _hoisted_43$2, [
                      _cache[34] || (_cache[34] = _createTextVNode$3("实时 ", -1)),
                      _createElementVNode$3("strong", null, _toDisplayString$3(formatUploadRate(item.upload_rate_bps)), 1)
                    ]),
                    _createElementVNode$3("span", _hoisted_44$2, [
                      _cache[35] || (_cache[35] = _createTextVNode$3("站点额度 ", -1)),
                      _createElementVNode$3("strong", null, _toDisplayString$3(item.allocated_kib) + " KiB/s", 1)
                    ]),
                    _createElementVNode$3("span", _hoisted_45$2, [
                      _cache[36] || (_cache[36] = _createTextVNode$3("站点上限 ", -1)),
                      _createElementVNode$3("strong", null, _toDisplayString$3(item.limit_kib) + " KiB/s", 1)
                    ])
                  ]))
                }), 128))
              ]))
            : (_openBlock$3(), _createElementBlock$3("div", _hoisted_46$2, "当前没有填写正数上限的受限站点"))
        ]))
      : _createCommentVNode$3("", true),
    _createVNode$3(_component_VDialog, {
      modelValue: uploadRestoreDialog.value,
      "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((uploadRestoreDialog).value = $event)),
      "max-width": "560",
      scrollable: "",
      persistent: uploadActionRunning.value === 'restore'
    }, {
      default: _withCtx$3(() => [
        _createVNode$3(_component_VCard, { class: "dm-ui" }, {
          default: _withCtx$3(() => [
            _createVNode$3(_component_VCardItem, null, {
              append: _withCtx$3(() => [
                _createVNode$3(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭",
                  disabled: uploadActionRunning.value === 'restore',
                  onClick: _cache[8] || (_cache[8] = $event => (uploadRestoreDialog.value = false))
                }, null, 8, ["disabled"])
              ]),
              prepend: _withCtx$3(() => [
                _createVNode$3(_component_VAvatar, {
                  color: "warning",
                  variant: "tonal",
                  size: "40",
                  rounded: "lg"
                }, {
                  default: _withCtx$3(() => [
                    _createVNode$3(_component_VIcon, { icon: "mdi-backup-restore" })
                  ]),
                  _: 1
                })
              ]),
              default: _withCtx$3(() => [
                _createVNode$3(_component_VCardTitle, { class: "dm-dialog-title" }, {
                  default: _withCtx$3(() => [...(_cache[39] || (_cache[39] = [
                    _createTextVNode$3("停用并恢复上传限速", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode$3(_component_VCardSubtitle, null, {
                  default: _withCtx$3(() => [...(_cache[40] || (_cache[40] = [
                    _createTextVNode$3("恢复插件接管前的下载器与单种上传设置", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode$3(_component_VDivider),
            _createVNode$3(_component_VCardText, { class: "dm-dialog-body" }, {
              default: _withCtx$3(() => [...(_cache[41] || (_cache[41] = [
                _createTextVNode$3(" 当前值仍等于插件最后写入值时才会恢复；若你后来手工修改过，则保留手工值，不会覆盖。 ", -1)
              ]))]),
              _: 1
            }),
            _createVNode$3(_component_VDivider),
            _createVNode$3(_component_VCardActions, { class: "dm-dialog-actions" }, {
              default: _withCtx$3(() => [
                _createVNode$3(_component_VSpacer),
                _createVNode$3(_component_VBtn, {
                  variant: "text",
                  disabled: uploadActionRunning.value === 'restore',
                  onClick: _cache[9] || (_cache[9] = $event => (uploadRestoreDialog.value = false))
                }, {
                  default: _withCtx$3(() => [...(_cache[42] || (_cache[42] = [
                    _createTextVNode$3("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode$3(_component_VBtn, {
                  disabled: !_unref$3(canManage),
                  color: "warning",
                  variant: "flat",
                  "prepend-icon": "mdi-backup-restore",
                  loading: uploadActionRunning.value === 'restore',
                  onClick: disableAndRestoreUploadLimits
                }, {
                  default: _withCtx$3(() => [...(_cache[43] || (_cache[43] = [
                    _createTextVNode$3("确认恢复", -1)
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
    }, 8, ["modelValue", "persistent"]),
    _createVNode$3(_component_VDialog, {
      modelValue: uploadClearDialog.value,
      "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((uploadClearDialog).value = $event)),
      "max-width": "560",
      scrollable: "",
      persistent: uploadActionRunning.value === 'site-rules'
    }, {
      default: _withCtx$3(() => [
        _createVNode$3(_component_VCard, { class: "dm-ui" }, {
          default: _withCtx$3(() => [
            _createVNode$3(_component_VCardItem, null, {
              append: _withCtx$3(() => [
                _createVNode$3(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭",
                  disabled: uploadActionRunning.value === 'site-rules',
                  onClick: _cache[11] || (_cache[11] = $event => (uploadClearDialog.value = false))
                }, null, 8, ["disabled"])
              ]),
              default: _withCtx$3(() => [
                _createVNode$3(_component_VCardTitle, { class: "dm-dialog-title" }, {
                  default: _withCtx$3(() => [...(_cache[44] || (_cache[44] = [
                    _createTextVNode$3("确认清空站点策略", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode$3(_component_VCardSubtitle, null, {
                  default: _withCtx$3(() => [
                    _createTextVNode$3("清空 " + _toDisplayString$3(uploadSiteRuleRows.value.length) + " 条站点策略", 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode$3(_component_VDivider),
            _createVNode$3(_component_VCardText, { class: "dm-dialog-body" }, {
              default: _withCtx$3(() => [...(_cache[45] || (_cache[45] = [
                _createTextVNode$3("清空后立即生效，所有任务仅受下载器全局上限约束。不会删除种子或数据；原站点上限需重新填写。", -1)
              ]))]),
              _: 1
            }),
            _createVNode$3(_component_VDivider),
            _createVNode$3(_component_VCardActions, { class: "dm-dialog-actions" }, {
              default: _withCtx$3(() => [
                _createVNode$3(_component_VSpacer),
                _createVNode$3(_component_VBtn, {
                  variant: "text",
                  disabled: busy.value,
                  onClick: _cache[12] || (_cache[12] = $event => (uploadClearDialog.value = false))
                }, {
                  default: _withCtx$3(() => [...(_cache[46] || (_cache[46] = [
                    _createTextVNode$3("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode$3(_component_VBtn, {
                  color: "error",
                  variant: "flat",
                  disabled: !_unref$3(canManage) || busy.value,
                  loading: uploadActionRunning.value === 'site-rules',
                  onClick: clearUploadSiteRules
                }, {
                  default: _withCtx$3(() => [...(_cache[47] || (_cache[47] = [
                    _createTextVNode$3("确认清空", -1)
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
    }, 8, ["modelValue", "persistent"])
  ]))
}
}

};

const {unref:_unref$2,createElementVNode:_createElementVNode$2,resolveComponent:_resolveComponent$2,createVNode:_createVNode$2,openBlock:_openBlock$2,createBlock:_createBlock$2,createCommentVNode:_createCommentVNode$2,withCtx:_withCtx$2,createTextVNode:_createTextVNode$2,renderList:_renderList$2,Fragment:_Fragment$2,createElementBlock:_createElementBlock$2,toDisplayString:_toDisplayString$2} = await importShared('vue');


const _hoisted_1$2 = { class: "dm-config-pane" };
const _hoisted_2$2 = {
  key: 0,
  class: "dm-pane dm-section-card"
};
const _hoisted_3$2 = { class: "dm-switch-group" };
const _hoisted_4$2 = { class: "dm-switch-row" };
const _hoisted_5$2 = ["id"];
const _hoisted_6$2 = { class: "dm-switch-row" };
const _hoisted_7$2 = ["id"];
const _hoisted_8$2 = {
  key: 1,
  class: "dm-monitor-speed-list"
};
const _hoisted_9$2 = { class: "dm-monitor-speed-name" };
const _hoisted_10$2 = {
  key: 1,
  class: "dm-pane dm-section-card"
};
const _hoisted_11$2 = { class: "mt-3 dm-threshold-suggestion" };
const _hoisted_12$2 = { class: "dm-threshold-suggestion-head" };
const _hoisted_13$2 = { class: "dm-threshold-suggestion-list" };
const _hoisted_14$2 = { class: "dm-threshold-suggestion-label" };
const _hoisted_15$2 = { class: "dm-threshold-suggestion-current" };
const _hoisted_16$2 = { class: "dm-threshold-suggestion-suggested" };
const _hoisted_17$2 = {
  key: 2,
  class: "dm-pane dm-section-card"
};
const _hoisted_18$2 = { class: "dm-form-section-heading" };
const _hoisted_19$2 = { class: "dm-monitor-summary" };
const _hoisted_20$2 = { class: "dm-monitor-metric" };
const _hoisted_21$2 = { class: "dm-monitor-metric" };
const _hoisted_22$2 = { class: "dm-monitor-metric" };
const _hoisted_23$2 = { class: "dm-monitor-metric" };
const _hoisted_24$2 = {
  key: 2,
  class: "dm-monitor-baselines"
};
const _hoisted_25$2 = { class: "dm-monitor-baseline-head" };
const _hoisted_26$2 = { class: "min-w-0" };
const _hoisted_27$2 = { class: "text-body-2" };
const _hoisted_28$2 = { class: "text-caption text-medium-emphasis" };
const _hoisted_29$2 = { class: "dm-baseline-values" };
const _hoisted_30$2 = {
  key: 0,
  class: "dm-relative-note"
};
const _hoisted_31$2 = {
  key: 3,
  class: "dm-monitor-empty"
};

const {computed: computed$2,ref: ref$2,watch: watch$2,toRefs: toRefs$1,useId: useId$2} = await importShared('vue');

const _sfc_main$3 = {
  __name: 'SpeedMonitorPane',
  props: {
  form: { type: Object, required: true },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
  downloaderItems: { type: Array, default: () => [] },
  overview: { type: Object, default: null },
  activeMain: { type: String, default: '' },
  activeSub: { type: String, default: '' },
  draftRevision: { type: Number, default: 0 },
  refreshOverview: { type: Function, required: true },
},
  emits: ['overview'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const { form, canManage, downloaderItems, overview, activeMain, activeSub } = toRefs$1(props);
const { postJsonApi, configRequestScope } = useConfigPane(props);
const controlId = useId$2();
const refreshOverview = () => props.refreshOverview();
const monitorResetting = ref$2('');
const monitorMessage = ref$2('');
const monitorMessageStatus = ref$2('info');
const monitorDownloaderItems = computed$2(() => downloaderItems.value.filter(item => ['qbittorrent', 'transmission'].includes(item.type)));
const speedMonitor = computed$2(() => overview.value?.speed_monitor || {});
const speedBaselines = computed$2(() => speedMonitor.value.baselines || []);
const speedThresholdSuggestions = computed$2(() => {
  const configured = new Set(form.value.speed_monitor_downloaders || []);
  const selected = speedBaselines.value.filter(
    item => configured.has(item.downloader_id) && item.threshold_suggestion?.ready,
  );
  const tolerance = selected
    .map(item => Number(item.threshold_suggestion.tolerance || 0))
    .filter(value => value > 0);
  const grace = selected
    .map(item => Number(item.threshold_suggestion.grace_minutes || 0))
    .filter(value => value > 0);
  return {
    tolerance: tolerance.length ? Math.max(...tolerance) : null,
    grace_minutes: grace.length ? Math.max(...grace) : null,
  }
});
const speedThresholdSuggestionRows = computed$2(() => {
  const suggestions = speedThresholdSuggestions.value;
  const rows = [
    {
      key: 'speed_monitor_min_samples',
      label: '可信样本门槛',
      currentValue: Number(form.value.speed_monitor_min_samples || 0),
      suggestedValue: 5,
      format: value => `${value} 条`,
    },
    {
      key: 'speed_monitor_grace_minutes',
      label: '启动宽限',
      currentValue: Number(form.value.speed_monitor_grace_minutes || 0),
      suggestedValue: suggestions.grace_minutes,
      format: value => `${value} 分钟`,
    },
    {
      key: 'speed_monitor_tolerance',
      label: '时长倍数',
      currentValue: Number(form.value.speed_monitor_tolerance || 0),
      suggestedValue: suggestions.tolerance,
      format: value => `${Number(value).toFixed(1)} 倍`,
    },
    {
      key: 'speed_monitor_consecutive_abnormal_samples',
      label: '连续异常次数',
      currentValue: Number(form.value.speed_monitor_consecutive_abnormal_samples || 0),
      suggestedValue: 2,
      format: value => `${value} 次`,
    },
    {
      key: 'speed_monitor_interval_seconds',
      label: '扫描间隔',
      currentValue: Number(form.value.speed_monitor_interval_seconds || 0),
      suggestedValue: 30,
      format: value => `${value} 秒`,
    },
  ];
  return rows.map(row => ({
    ...row,
    current: row.format(row.currentValue),
    suggested: row.suggestedValue == null ? '—' : row.format(row.suggestedValue),
    available: row.suggestedValue != null && row.currentValue !== row.suggestedValue,
  }))
});
function applySpeedThresholdSuggestion(row) {
  if (!canManage.value) return
  if (!row?.available) return
  form.value[row.key] = row.suggestedValue;
}
function applyAllSpeedThresholdSuggestions() {
  if (!canManage.value) return
  speedThresholdSuggestionRows.value
    .filter(row => row.available)
    .forEach(applySpeedThresholdSuggestion);
}
const speedMonitorStatus = computed$2(() => {
  const status = speedMonitor.value.service_status;
  return {
    disabled: { label: '未启用', color: 'default' },
    idle: { label: '空闲', color: 'primary' },
    running: { label: '监控中', color: 'success' },
    error: { label: '状态异常', color: 'error' },
  }[status] || { label: '空闲', color: 'primary' }
});
const monitorModeItems = [
  { title: '自动稳健基准', value: 'auto' },
  { title: '手动最低速度', value: 'manual' },
];
function formatSpeed(value) {
  const speed = Number(value || 0);
  if (!speed) return '未建立'
  if (speed >= 1024 * 1024) return `${(speed / 1024 / 1024).toFixed(2)} MiB/s`
  return `${(speed / 1024).toFixed(1)} KiB/s`
}

function speedMiB(mapping, downloaderId) {
  const speed = Number(mapping?.[downloaderId] || 0);
  return speed > 0 ? Number((speed / 1024 / 1024).toFixed(3)) : null
}

function setSpeedMiB(field, downloaderId, value) {
  if (!canManage.value) return
  const mapping = { ...(form.value[field] || {}) };
  const speed = Number(value);
  if (Number.isFinite(speed) && speed > 0 && speed <= 102400) {
    mapping[downloaderId] = speed * 1024 * 1024;
  } else {
    delete mapping[downloaderId];
  }
  form.value[field] = mapping;
}

async function refreshMonitorStatus() {
  if (monitorResetting.value) return
  const owns = configRequestScope();
  monitorResetting.value = 'refresh';
  monitorMessage.value = '';
  try {
    await refreshOverview();
  } catch (error) {
    if (owns() && !isApiRequestCancellation(error)) {
      monitorMessageStatus.value = 'error';
      monitorMessage.value = error?.message || '刷新失败';
    }
  } finally {
    if (owns()) monitorResetting.value = '';
  }
}

async function resetMonitorBaseline(downloaderId) {
  const owns = configRequestScope();
  monitorResetting.value = downloaderId;
  monitorMessage.value = '';
  try {
    const response = await postJsonApi('reset_speed_monitor_baseline', { downloader_id: downloaderId });
    if (!owns()) return
    monitorMessageStatus.value = response?.code === 0 ? 'success' : 'error';
    monitorMessage.value = response?.msg || (response?.code === 0 ? '速度基准已重置' : '重置失败');
    if (response?.code === 0) await refreshOverview();
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    monitorMessageStatus.value = 'error';
    monitorMessage.value = error?.message || '重置失败';
  } finally {
    if (owns()) monitorResetting.value = '';
  }
}


watch$2(() => [props.draftRevision, props.pluginId, props.api], () => { monitorResetting.value = ''; monitorMessage.value = ''; }, { flush: 'sync' });
__expose({ refresh: refreshMonitorStatus });

return (_ctx, _cache) => {
  const _component_VSwitch = _resolveComponent$2("VSwitch");
  const _component_VSelect = _resolveComponent$2("VSelect");
  const _component_VCol = _resolveComponent$2("VCol");
  const _component_VRow = _resolveComponent$2("VRow");
  const _component_VAlert = _resolveComponent$2("VAlert");
  const _component_VIcon = _resolveComponent$2("VIcon");
  const _component_VTextField = _resolveComponent$2("VTextField");
  const _component_VBtn = _resolveComponent$2("VBtn");

  return (_openBlock$2(), _createElementBlock$2("div", _hoisted_1$2, [
    (_unref$2(activeSub) === 'monitor_basic')
      ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_2$2, [
          _cache[12] || (_cache[12] = _createElementVNode$2("div", { class: "dm-form-section-heading" }, [
            _createElementVNode$2("div", { class: "dm-section-title" }, "基础设置")
          ], -1)),
          _createElementVNode$2("div", _hoisted_3$2, [
            _createElementVNode$2("div", _hoisted_4$2, [
              _createElementVNode$2("span", {
                id: `${_unref$2(controlId)}-monitor`
              }, "启用速度监控", 8, _hoisted_5$2),
              _createVNode$2(_component_VSwitch, {
                disabled: !_unref$2(canManage),
                modelValue: _unref$2(form).speed_monitor_enabled,
                "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((_unref$2(form).speed_monitor_enabled) = $event)),
                "aria-labelledby": `${_unref$2(controlId)}-monitor`,
                color: "success",
                density: "compact",
                inset: "",
                "hide-details": ""
              }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
            ]),
            _createElementVNode$2("div", _hoisted_6$2, [
              _createElementVNode$2("span", {
                id: `${_unref$2(controlId)}-monitor-notify`
              }, "发送结果通知", 8, _hoisted_7$2),
              _createVNode$2(_component_VSwitch, {
                disabled: !_unref$2(canManage),
                modelValue: _unref$2(form).speed_monitor_notify,
                "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((_unref$2(form).speed_monitor_notify) = $event)),
                "aria-labelledby": `${_unref$2(controlId)}-monitor-notify`,
                color: "success",
                density: "compact",
                inset: "",
                "hide-details": ""
              }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
            ])
          ]),
          _createVNode$2(_component_VRow, {
            class: "dm-form-grid",
            "data-monitor-basic-grid": ""
          }, {
            default: _withCtx$2(() => [
              _createVNode$2(_component_VCol, {
                cols: "12",
                md: "6",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VSelect, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_downloaders,
                    "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((_unref$2(form).speed_monitor_downloaders) = $event)),
                    label: "监控下载器",
                    density: "compact",
                    variant: "outlined",
                    items: monitorDownloaderItems.value,
                    multiple: "",
                    clearable: "",
                    "hide-details": "",
                    class: "dm-multiselect"
                  }, {
                    selection: _withCtx$2(({ item, index }) => [
                      (index < 3)
                        ? (_openBlock$2(), _createBlock$2(_sfc_main$5, {
                            key: 0,
                            item: item,
                            index: index,
                            total: _unref$2(form).speed_monitor_downloaders.length
                          }, null, 8, ["item", "index", "total"]))
                        : _createCommentVNode$2("", true)
                    ]),
                    _: 1
                  }, 8, ["disabled", "modelValue", "items"])
                ]),
                _: 1
              }),
              _createVNode$2(_component_VCol, {
                cols: "12",
                md: "6",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VSelect, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_mode,
                    "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((_unref$2(form).speed_monitor_mode) = $event)),
                    label: "基准模式",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": "",
                    items: monitorModeItems
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          }),
          _cache[13] || (_cache[13] = _createElementVNode$2("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$2("div", { class: "dm-section-title" }, "每下载器速度")
          ], -1)),
          (!_unref$2(form).speed_monitor_downloaders?.length)
            ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                key: 0,
                type: "warning",
                variant: "tonal",
                density: "compact"
              }, {
                default: _withCtx$2(() => [...(_cache[11] || (_cache[11] = [
                  _createTextVNode$2(" 尚未选择监控下载器。 ", -1)
                ]))]),
                _: 1
              }))
            : (_openBlock$2(), _createElementBlock$2("div", _hoisted_8$2, [
                (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(_unref$2(form).speed_monitor_downloaders, (downloaderId) => {
                  return (_openBlock$2(), _createElementBlock$2("div", {
                    key: downloaderId,
                    class: "dm-monitor-speed-row"
                  }, [
                    _createElementVNode$2("div", _hoisted_9$2, [
                      _createVNode$2(_component_VIcon, {
                        icon: "mdi-download-network-outline",
                        size: "18"
                      }),
                      _createTextVNode$2(_toDisplayString$2(downloaderId), 1)
                    ]),
                    (_unref$2(form).speed_monitor_mode === 'manual')
                      ? (_openBlock$2(), _createBlock$2(_component_VTextField, {
                          key: 0,
                          disabled: !_unref$2(canManage),
                          "model-value": speedMiB(_unref$2(form).speed_monitor_manual_speed_bps, downloaderId),
                          "onUpdate:modelValue": $event => (setSpeedMiB('speed_monitor_manual_speed_bps', downloaderId, $event)),
                          label: "最低速度",
                          suffix: "MiB/s",
                          type: "number",
                          min: "0.01",
                          max: "102400",
                          step: "0.1",
                          required: "",
                          density: "compact",
                          variant: "outlined",
                          placeholder: "0.01–102400，必填",
                          "hide-details": ""
                        }, null, 8, ["disabled", "model-value", "onUpdate:modelValue"]))
                      : (_openBlock$2(), _createBlock$2(_component_VTextField, {
                          key: 1,
                          disabled: !_unref$2(canManage),
                          "model-value": speedMiB(_unref$2(form).speed_monitor_floor_speed_bps, downloaderId),
                          "onUpdate:modelValue": $event => (setSpeedMiB('speed_monitor_floor_speed_bps', downloaderId, $event)),
                          label: "保护下限",
                          suffix: "MiB/s",
                          type: "number",
                          min: "0.01",
                          max: "102400",
                          step: "0.1",
                          clearable: "",
                          density: "compact",
                          variant: "outlined",
                          placeholder: "可留空，与自动基准取较大值",
                          "hide-details": ""
                        }, null, 8, ["disabled", "model-value", "onUpdate:modelValue"]))
                  ]))
                }), 128))
              ])),
          _cache[14] || (_cache[14] = _createElementVNode$2("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$2("div", { class: "dm-section-title" }, "运行调度")
          ], -1)),
          _createVNode$2(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
            default: _withCtx$2(() => [
              _createVNode$2(_component_VCol, {
                cols: "12",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VTextField, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_interval_seconds,
                    "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((_unref$2(form).speed_monitor_interval_seconds) = $event)),
                    modelModifiers: { number: true },
                    label: "扫描间隔",
                    suffix: "秒",
                    type: "number",
                    min: "10",
                    max: "300",
                    density: "compact",
                    variant: "outlined",
                    placeholder: "10–300，默认 30",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]))
      : _createCommentVNode$2("", true),
    (_unref$2(activeSub) === 'monitor_filter')
      ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_10$2, [
          _cache[18] || (_cache[18] = _createElementVNode$2("div", { class: "dm-form-section-heading" }, [
            _createElementVNode$2("div", { class: "dm-section-title" }, "任务范围")
          ], -1)),
          _createVNode$2(_component_VRow, { class: "mb-3 dm-form-grid dm-form-grid--one" }, {
            default: _withCtx$2(() => [
              _createVNode$2(_component_VCol, {
                cols: "12",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VTextField, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_exclude_categories,
                    "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((_unref$2(form).speed_monitor_exclude_categories) = $event)),
                    label: "排除分类关键词",
                    placeholder: "逗号分隔",
                    density: "compact",
                    variant: "outlined",
                    clearable: "",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          }),
          _cache[19] || (_cache[19] = _createElementVNode$2("div", { class: "dm-form-section-heading" }, [
            _createElementVNode$2("div", { class: "dm-section-title" }, "采样与判定")
          ], -1)),
          _createVNode$2(_component_VRow, { class: "dm-form-grid dm-form-grid--four" }, {
            default: _withCtx$2(() => [
              _createVNode$2(_component_VCol, {
                cols: "12",
                sm: "6",
                md: "3",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VTextField, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_min_samples,
                    "onUpdate:modelValue": _cache[6] || (_cache[6] = $event => ((_unref$2(form).speed_monitor_min_samples) = $event)),
                    modelModifiers: { number: true },
                    label: "可信样本门槛",
                    type: "number",
                    min: "1",
                    max: "100",
                    density: "compact",
                    variant: "outlined",
                    placeholder: "1–100，默认 5",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              }),
              _createVNode$2(_component_VCol, {
                cols: "12",
                sm: "6",
                md: "3",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VTextField, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_grace_minutes,
                    "onUpdate:modelValue": _cache[7] || (_cache[7] = $event => ((_unref$2(form).speed_monitor_grace_minutes) = $event)),
                    modelModifiers: { number: true },
                    label: "启动宽限",
                    suffix: "分钟",
                    type: "number",
                    min: "0",
                    max: "1440",
                    density: "compact",
                    variant: "outlined",
                    placeholder: "0–1440",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              }),
              _createVNode$2(_component_VCol, {
                cols: "12",
                sm: "6",
                md: "3",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VTextField, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_tolerance,
                    "onUpdate:modelValue": _cache[8] || (_cache[8] = $event => ((_unref$2(form).speed_monitor_tolerance) = $event)),
                    modelModifiers: { number: true },
                    label: "时长倍数",
                    suffix: "倍",
                    type: "number",
                    min: "1.01",
                    step: "0.1",
                    density: "compact",
                    variant: "outlined",
                    placeholder: "大于 1",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              }),
              _createVNode$2(_component_VCol, {
                cols: "12",
                sm: "6",
                md: "3",
                class: "dm-form-field"
              }, {
                default: _withCtx$2(() => [
                  _createVNode$2(_component_VTextField, {
                    disabled: !_unref$2(canManage),
                    modelValue: _unref$2(form).speed_monitor_consecutive_abnormal_samples,
                    "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((_unref$2(form).speed_monitor_consecutive_abnormal_samples) = $event)),
                    modelModifiers: { number: true },
                    label: "连续异常次数",
                    type: "number",
                    min: "1",
                    max: "10",
                    density: "compact",
                    variant: "outlined",
                    placeholder: "1–10",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          }),
          _createElementVNode$2("section", _hoisted_11$2, [
            _createElementVNode$2("div", _hoisted_12$2, [
              _cache[16] || (_cache[16] = _createElementVNode$2("div", { class: "dm-threshold-suggestion-title" }, "样本建议", -1)),
              _createVNode$2(_component_VBtn, {
                size: "small",
                variant: "tonal",
                color: "primary",
                "prepend-icon": "mdi-check-all",
                disabled: !_unref$2(canManage) || !speedThresholdSuggestionRows.value.some(row => row.available),
                title: "应用全部可用建议",
                onClick: applyAllSpeedThresholdSuggestions
              }, {
                default: _withCtx$2(() => [...(_cache[15] || (_cache[15] = [
                  _createTextVNode$2("批量采用", -1)
                ]))]),
                _: 1
              }, 8, ["disabled"])
            ]),
            _createElementVNode$2("div", _hoisted_13$2, [
              (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(speedThresholdSuggestionRows.value, (row) => {
                return (_openBlock$2(), _createElementBlock$2("div", {
                  key: row.label,
                  class: "dm-threshold-suggestion-row"
                }, [
                  _createElementVNode$2("span", _hoisted_14$2, _toDisplayString$2(row.label), 1),
                  _createElementVNode$2("span", _hoisted_15$2, "当前值 " + _toDisplayString$2(row.current), 1),
                  _createElementVNode$2("strong", _hoisted_16$2, "建议值 " + _toDisplayString$2(row.suggested), 1),
                  _createVNode$2(_component_VBtn, {
                    size: "small",
                    variant: "text",
                    color: "primary",
                    "prepend-icon": "mdi-check-circle-outline",
                    class: "dm-threshold-suggestion-action",
                    disabled: !_unref$2(canManage) || !row.available,
                    onClick: $event => (applySpeedThresholdSuggestion(row))
                  }, {
                    default: _withCtx$2(() => [...(_cache[17] || (_cache[17] = [
                      _createTextVNode$2("采用建议", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled", "onClick"])
                ]))
              }), 128))
            ])
          ])
        ]))
      : _createCommentVNode$2("", true),
    (_unref$2(activeSub) === 'monitor_status')
      ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_17$2, [
          _createElementVNode$2("div", _hoisted_18$2, [
            _cache[21] || (_cache[21] = _createElementVNode$2("div", { class: "dm-section-title" }, "运行状态", -1)),
            _createVNode$2(_component_VBtn, {
              size: "small",
              variant: "text",
              "prepend-icon": "mdi-refresh",
              loading: monitorResetting.value === 'refresh',
              onClick: refreshMonitorStatus
            }, {
              default: _withCtx$2(() => [...(_cache[20] || (_cache[20] = [
                _createTextVNode$2("刷新", -1)
              ]))]),
              _: 1
            }, 8, ["loading"])
          ]),
          (monitorMessage.value)
            ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                key: 0,
                type: monitorMessageStatus.value,
                variant: "tonal",
                density: "compact",
                closable: "",
                class: "mb-3",
                "onClick:close": _cache[10] || (_cache[10] = $event => (monitorMessage.value = ''))
              }, {
                default: _withCtx$2(() => [
                  _createTextVNode$2(_toDisplayString$2(monitorMessage.value), 1)
                ]),
                _: 1
              }, 8, ["type"]))
            : _createCommentVNode$2("", true),
          _createElementVNode$2("div", _hoisted_19$2, [
            _createElementVNode$2("div", _hoisted_20$2, [
              _cache[22] || (_cache[22] = _createElementVNode$2("span", null, "服务", -1)),
              _createElementVNode$2("strong", null, _toDisplayString$2(speedMonitorStatus.value.label), 1)
            ]),
            _createElementVNode$2("div", _hoisted_21$2, [
              _cache[23] || (_cache[23] = _createElementVNode$2("span", null, "选中下载器", -1)),
              _createElementVNode$2("strong", null, _toDisplayString$2(speedMonitor.value.selected_downloaders?.length || 0), 1)
            ]),
            _createElementVNode$2("div", _hoisted_22$2, [
              _cache[24] || (_cache[24] = _createElementVNode$2("span", null, "活跃会话", -1)),
              _createElementVNode$2("strong", null, _toDisplayString$2(speedMonitor.value.active_sessions || 0), 1)
            ]),
            _createElementVNode$2("div", _hoisted_23$2, [
              _cache[25] || (_cache[25] = _createElementVNode$2("span", null, "待处理告警", -1)),
              _createElementVNode$2("strong", null, _toDisplayString$2(speedMonitor.value.pending_alerts || 0), 1)
            ])
          ]),
          (speedMonitor.value.state_error)
            ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                key: 1,
                type: "error",
                variant: "tonal",
                density: "compact",
                class: "mt-3"
              }, {
                default: _withCtx$2(() => [
                  _createTextVNode$2(_toDisplayString$2(speedMonitor.value.state_error), 1)
                ]),
                _: 1
              }))
            : _createCommentVNode$2("", true),
          _cache[30] || (_cache[30] = _createElementVNode$2("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$2("div", { class: "dm-section-title" }, "下载器基准")
          ], -1)),
          (speedBaselines.value.length)
            ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_24$2, [
                (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(speedBaselines.value, (item) => {
                  return (_openBlock$2(), _createElementBlock$2("div", {
                    key: item.downloader_id,
                    class: "dm-monitor-baseline"
                  }, [
                    _createElementVNode$2("div", _hoisted_25$2, [
                      _createElementVNode$2("div", _hoisted_26$2, [
                        _createElementVNode$2("strong", _hoisted_27$2, _toDisplayString$2(item.downloader_id), 1),
                        _createElementVNode$2("div", _hoisted_28$2, _toDisplayString$2(item.status === 'trusted' ? '可信基准' : '校准中') + " · " + _toDisplayString$2(item.sample_count) + "/" + _toDisplayString$2(item.min_samples) + " 样本", 1)
                      ]),
                      (speedMonitor.value.mode === 'auto')
                        ? (_openBlock$2(), _createBlock$2(_component_VBtn, {
                            key: 0,
                            disabled: !_unref$2(canManage),
                            size: "small",
                            variant: "tonal",
                            color: "warning",
                            icon: "mdi-restart",
                            "aria-label": "重置自动基准",
                            loading: monitorResetting.value === item.downloader_id,
                            title: "重置自动基准",
                            onClick: $event => (resetMonitorBaseline(item.downloader_id))
                          }, null, 8, ["disabled", "loading", "onClick"]))
                        : _createCommentVNode$2("", true)
                    ]),
                    _createElementVNode$2("div", _hoisted_29$2, [
                      _createElementVNode$2("span", null, [
                        _cache[26] || (_cache[26] = _createTextVNode$2("当前参考 ", -1)),
                        _createElementVNode$2("strong", null, _toDisplayString$2(formatSpeed(item.reference_speed_bps)), 1)
                      ]),
                      _createElementVNode$2("span", null, [
                        _cache[27] || (_cache[27] = _createTextVNode$2("可信 ", -1)),
                        _createElementVNode$2("strong", null, _toDisplayString$2(formatSpeed(item.trusted_speed_bps)), 1)
                      ]),
                      _createElementVNode$2("span", null, [
                        _cache[28] || (_cache[28] = _createTextVNode$2("临时 ", -1)),
                        _createElementVNode$2("strong", null, _toDisplayString$2(formatSpeed(item.provisional_speed_bps)), 1)
                      ])
                    ]),
                    (item.relative_only)
                      ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_30$2, "相对基准：未配置绝对保护下限"))
                      : _createCommentVNode$2("", true)
                  ]))
                }), 128))
              ]))
            : (_openBlock$2(), _createElementBlock$2("div", _hoisted_31$2, "尚无下载器基准数据")),
          _createVNode$2(_component_VAlert, {
            type: "error",
            variant: "tonal",
            density: "compact",
            class: "mt-4"
          }, {
            default: _withCtx$2(() => [...(_cache[29] || (_cache[29] = [
              _createTextVNode$2(" Telegram 二次确认后会删除种子及全部数据，且不可恢复；关闭告警不会删除任务。 ", -1)
            ]))]),
            _: 1
          })
        ]))
      : _createCommentVNode$2("", true)
  ]))
}
}

};

const {unref:_unref$1,createElementVNode:_createElementVNode$1,createTextVNode:_createTextVNode$1,resolveComponent:_resolveComponent$1,mergeProps:_mergeProps$1,withCtx:_withCtx$1,createVNode:_createVNode$1,openBlock:_openBlock$1,createElementBlock:_createElementBlock$1,createCommentVNode:_createCommentVNode$1,createBlock:_createBlock$1,normalizeClass:_normalizeClass$1,toDisplayString:_toDisplayString$1,renderList:_renderList$1,Fragment:_Fragment$1} = await importShared('vue');


const _hoisted_1$1 = { class: "dm-config-pane" };
const _hoisted_2$1 = {
  key: 0,
  class: "dm-pane dm-section-card"
};
const _hoisted_3$1 = { class: "dm-form-section-heading" };
const _hoisted_4$1 = { class: "dm-section-heading" };
const _hoisted_5$1 = { class: "dm-switch-group" };
const _hoisted_6$1 = { class: "dm-switch-row" };
const _hoisted_7$1 = ["id"];
const _hoisted_8$1 = { class: "dm-switch-group" };
const _hoisted_9$1 = { class: "dm-switch-row" };
const _hoisted_10$1 = ["id"];
const _hoisted_11$1 = {
  key: 1,
  class: "dm-pane dm-section-card"
};
const _hoisted_12$1 = { class: "dm-cleanup-toolbar" };
const _hoisted_13$1 = {
  key: 2,
  class: "dm-cleanup-results mt-4"
};
const _hoisted_14$1 = { class: "dm-cleanup-summary" };
const _hoisted_15$1 = { class: "text-caption text-medium-emphasis" };
const _hoisted_16$1 = {
  class: "dm-action-pair",
  role: "group",
  "aria-label": "补全标签选择操作"
};
const _hoisted_17$1 = { class: "dm-tag-group-head" };
const _hoisted_18$1 = { class: "d-flex align-center ga-2 min-w-0" };
const _hoisted_19$1 = { class: "text-body-2" };
const _hoisted_20$1 = { class: "text-caption text-medium-emphasis" };
const _hoisted_21$1 = {
  key: 0,
  class: "dm-cleanup-empty"
};
const _hoisted_22$1 = {
  key: 1,
  class: "dm-tag-list"
};
const _hoisted_23$1 = { class: "dm-tag-content" };
const _hoisted_24$1 = { class: "dm-tag-line" };
const _hoisted_25$1 = ["title"];
const _hoisted_26$1 = { class: "text-caption text-medium-emphasis" };
const _hoisted_27$1 = ["title"];
const _hoisted_28$1 = { class: "dm-cleanup-actions" };
const _hoisted_29$1 = { class: "text-caption text-medium-emphasis" };
const _hoisted_30$1 = {
  key: 2,
  class: "dm-pane dm-section-card"
};
const _hoisted_31$1 = { class: "dm-cleanup-toolbar" };
const _hoisted_32$1 = {
  key: 1,
  class: "dm-cleanup-results mt-4"
};
const _hoisted_33$1 = { class: "dm-cleanup-summary" };
const _hoisted_34$1 = { class: "text-caption text-medium-emphasis" };
const _hoisted_35$1 = {
  class: "dm-action-pair",
  role: "group",
  "aria-label": "清理标签选择操作"
};
const _hoisted_36$1 = { class: "dm-tag-group-head" };
const _hoisted_37$1 = { class: "d-flex align-center ga-2 min-w-0" };
const _hoisted_38$1 = { class: "text-body-2" };
const _hoisted_39$1 = { class: "text-caption text-medium-emphasis" };
const _hoisted_40$1 = {
  key: 0,
  class: "dm-cleanup-empty"
};
const _hoisted_41$1 = {
  key: 1,
  class: "dm-tag-list"
};
const _hoisted_42$1 = { class: "dm-tag-content" };
const _hoisted_43$1 = { class: "dm-tag-line" };
const _hoisted_44$1 = ["title"];
const _hoisted_45$1 = { class: "text-caption text-medium-emphasis" };
const _hoisted_46$1 = ["title"];
const _hoisted_47$1 = { class: "dm-cleanup-actions" };
const _hoisted_48$1 = { class: "text-caption text-medium-emphasis" };

const {computed: computed$1,ref: ref$1,reactive: reactive$1,watch: watch$1,onMounted: onMounted$1,toRefs,useId: useId$1} = await importShared('vue');

const _sfc_main$2 = {
  __name: 'TagToolsPane',
  props: {
  form: { type: Object, required: true },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  canManage: { type: Boolean, default: false },
  downloaderItems: { type: Array, default: () => [] },
  overview: { type: Object, default: null },
  activeMain: { type: String, default: '' },
  activeSub: { type: String, default: '' },
  draftRevision: { type: Number, default: 0 },
  refreshOverview: { type: Function, required: true },
},
  emits: ['overview'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const { form, canManage, downloaderItems, overview, activeMain, activeSub } = toRefs(props);
const { getApi, postJsonApi, configRequestScope } = useConfigPane(props);
const controlId = useId$1();
const cleanupDownloaders = ref$1([]);
const cleanupScan = ref$1(null);
const cleanupSelected = reactive$1({});
const cleanupScanning = ref$1(false);
const cleanupExecuting = ref$1(false);
const cleanupDialog = ref$1(false);
const cleanupMessage = ref$1('');
const cleanupStatus = ref$1('info');
const completionDownloaders = ref$1([]);
const completionScan = ref$1(null);
const completionKeep = reactive$1({});
const completionScanning = ref$1(false);
const completionExecuting = ref$1(false);
const completionTask = ref$1(null);
const completionDialog = ref$1(false);
const completionMessage = ref$1('');
const completionStatus = ref$1('info');
const tagCleanupDownloaderItems = computed$1(() => downloaderItems.value.filter(item => ['qbittorrent', 'transmission'].includes(item.type)));
const tagCompletionDownloaderItems = computed$1(() => tagCleanupDownloaderItems.value);
const cleanupGroups = computed$1(() => cleanupScan.value?.downloaders || []);
const cleanupAutoRemovedCount = computed$1(() => cleanupScan.value?.auto_removed?.length || 0);
const cleanupRemovals = computed$1(() => {
  const removals = [];
  for (const group of cleanupGroups.value) {
    for (const item of group.tags || []) {
      if (cleanupSelected[tagSelectionKey(group.name, item.tag)]) {
        removals.push({ downloader: group.name, tag: item.tag, hashes: [...(item.hashes || [])] });
      }
    }
  }
  return removals
});
const cleanupRemovalAssociations = computed$1(() => cleanupRemovals.value.reduce((total, item) => total + item.hashes.length, 0));
const completionGroups = computed$1(() => completionScan.value?.downloaders || []);
const completionRepairs = computed$1(() => {
  const repairs = [];
  for (const group of completionGroups.value) {
    for (const item of group.tags || []) {
      if (completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)]) {
        repairs.push({ downloader: group.name, kind: item.kind, tag: item.tag, hashes: [...(item.hashes || [])] });
      }
    }
  }
  return repairs
});
const completionSelections = computed$1(() => completionRepairs.value.map(({ downloader, kind, tag }) => ({ downloader, kind, tag })));
const completionRepairAssociations = computed$1(() => completionRepairs.value.reduce((total, item) => total + item.hashes.length, 0));
function tagSelectionKey(downloader, tag) {
  return `${downloader}\u0000${tag}`
}

function resetCleanupSelection(groups) {
  Object.keys(cleanupSelected).forEach(key => delete cleanupSelected[key]);
  for (const group of groups || []) {
    for (const item of group.tags || []) {
      cleanupSelected[tagSelectionKey(group.name, item.tag)] = false;
    }
  }
}

function setAllCleanupTags(selected) {
  for (const group of cleanupGroups.value) {
    for (const item of group.tags || []) cleanupSelected[tagSelectionKey(group.name, item.tag)] = selected;
  }
}

function cleanupKindMeta(kind) {
  return {
    site: { label: '站点', color: 'primary' },
    managed: { label: '业务', color: 'success' },
    temporary: { label: '临时', color: 'warning' },
    legacy_temporary: { label: '旧临时', color: 'warning' },
    legacy_candidate: { label: '疑似旧临时', color: 'warning' },
    active_temporary: { label: '使用中', color: 'info' },
    other: { label: '其他', color: 'default' },
  }[kind] || { label: '其他', color: 'default' }
}

async function scanCleanupTags() {
  if (!canManage.value || cleanupScanning.value) return
  const owns = configRequestScope();
  cleanupMessage.value = '';
  if (!cleanupDownloaders.value.length) {
    cleanupStatus.value = 'warning';
    cleanupMessage.value = '请先选择下载器';
    return
  }
  cleanupScanning.value = true;
  try {
    const response = await postJsonApi('tag_cleanup_scan', { downloaders: cleanupDownloaders.value });
    if (!owns()) return
    cleanupScan.value = response || null;
    resetCleanupSelection(response?.downloaders || []);
    const errorCount = response?.errors?.length || 0;
    const skippedCount = response?.skipped?.length || 0;
    cleanupStatus.value = response?.code === 0
      ? (errorCount ? 'warning' : 'success')
      : (response?.code === 2 ? 'warning' : 'error');
    cleanupMessage.value = response?.code === 0
      ? `扫描完成 · 自动清理 ${response?.auto_removed?.length || 0} 个临时标签 · ${skippedCount} 项无需处理`
      : (response?.msg || '扫描失败');
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    cleanupStatus.value = 'error';
    cleanupMessage.value = error?.message || '扫描失败';
  } finally {
    if (owns()) cleanupScanning.value = false;
  }
}

function previewCleanupTags() {
  if (!cleanupRemovals.value.length) {
    cleanupStatus.value = 'warning';
    cleanupMessage.value = '没有需要清理的标签';
    return
  }
  cleanupDialog.value = true;
}

async function executeCleanupTags() {
  if (!canManage.value || cleanupExecuting.value || !cleanupDialog.value || !cleanupRemovals.value.length) return
  const owns = configRequestScope();
  cleanupExecuting.value = true;
  try {
    const response = await postJsonApi('tag_cleanup_execute', { removals: cleanupRemovals.value });
    if (!owns()) return
    cleanupDialog.value = false;
    await scanCleanupTags();
    if (!owns()) return
    cleanupStatus.value = response?.code === 0 ? 'success' : (response?.code === 2 ? 'warning' : 'error');
    cleanupMessage.value = response?.msg || '清理完成';
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    cleanupStatus.value = 'error';
    cleanupMessage.value = error?.message || '清理失败';
  } finally {
    if (owns()) cleanupExecuting.value = false;
  }
}

function tagCompletionSelectionKey(downloader, kind, tag) {
  return `${downloader}\u0000${kind}\u0000${tag}`
}

function resetCompletionSelection(groups) {
  Object.keys(completionKeep).forEach(key => delete completionKeep[key]);
  for (const group of groups || []) {
    for (const item of group.tags || []) {
      completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)] = true;
    }
  }
}

function setAllCompletionTags(selected) {
  for (const group of completionGroups.value) {
    for (const item of group.tags || []) {
      completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)] = selected;
    }
  }
}

function completionKindMeta(kind) {
  return {
    official: { label: '官种', color: 'warning' },
    site: { label: '站点', color: 'primary' },
    transfer: { label: '转种', color: 'success' },
    iyuu: { label: 'IYUU 辅种', color: 'info' },
  }[kind] || { label: '其他', color: 'default' }
}

function completionRequestId() {
  return globalThis.crypto?.randomUUID?.()
    || `tag-completion-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function completionTaskIsActive(task) {
  return ['queued', 'running', 'cancelling'].includes(task?.status)
}

function completionTaskText(task) {
  const progress = task?.total ? ` ${task.current}/${task.total}` : '';
  return `${task?.phase || '后台任务运行中'}${progress}`
}

function waitForCompletionDelay() {
  return new Promise(resolve => setTimeout(resolve, 800))
}

async function pollTagCompletionTask(task, owns) {
  let current = task;
  let statusFailures = 0;
  while (completionTaskIsActive(current)) {
    if (!owns()) return null
    completionTask.value = current;
    completionMessage.value = completionTaskText(current);
    try {
      current = await getApi('tag_completion_task', {
        params: { task_id: current.task_id },
        feedback: 'silent',
      });
      statusFailures = 0;
    } catch (error) {
      if (isApiRequestCancellation(error)) return null
      statusFailures += 1;
      if (statusFailures >= 5) {
        const unavailable = new Error('任务仍在后台运行，但状态接口暂时不可用；刷新页面可继续查询，请勿重复提交。');
        unavailable.tagCompletionUnknown = true;
        throw unavailable
      }
    }
    if (!owns()) return null
    if (!current?.found) throw new Error('任务状态已失效；请先重新扫描核对，不要直接重复确认。')
    completionTask.value = current;
    if (completionTaskIsActive(current)) {
      completionMessage.value = completionTaskText(current);
      await waitForCompletionDelay();
    }
  }
  return current
}

async function submitAndWaitTagCompletionTask(path, payload, requestId, owns, onAccepted = null) {
  let accepted;
  try {
    accepted = await postJsonApi(path, payload, { feedback: 'silent' });
  } catch (error) {
    if (isApiRequestCancellation(error)) throw error
    if (Number(error?.response?.status || error?.status) !== 504) throw error
    try {
      accepted = await getApi('tag_completion_task', {
        params: { request_id: requestId },
        feedback: 'silent',
      });
    } catch (statusError) {
      if (isApiRequestCancellation(statusError)) throw statusError
      accepted = null;
    }
    if (!accepted?.found) accepted = await postJsonApi(path, payload, { feedback: 'silent' });
  }
  if (!owns()) return null
  if (accepted?.code !== 0 || !accepted?.task_id) {
    throw new Error(accepted?.msg || '后台任务未能提交')
  }
  onAccepted?.();
  return pollTagCompletionTask(accepted, owns)
}

async function readTagCompletionResult(taskId, owns) {
  let offset = 0;
  let merged = null;
  while (true) {
    const response = await getApi('tag_completion_result', {
      params: { task_id: taskId, offset, limit: 200 },
      feedback: 'silent',
    });
    if (!owns()) return null
    if (response?.code !== 0 || !response?.result) {
      throw new Error(response?.msg || '任务已结束，但结果暂不可读取')
    }
    const page = response.result;
    if (!merged) {
      merged = page;
    } else if (Array.isArray(page.downloaders)) {
      const downloaders = new Map((merged.downloaders || []).map(item => [item.name, item]));
      for (const downloader of page.downloaders) {
        let target = downloaders.get(downloader.name);
        if (!target) {
          target = { ...downloader, tags: [] };
          downloaders.set(downloader.name, target);
          merged.downloaders.push(target);
        }
        const tags = new Map((target.tags || []).map(item => [`${item.kind}\u0000${item.tag}`, item]));
        for (const tag of downloader.tags || []) {
          const key = `${tag.kind}\u0000${tag.tag}`;
          let targetTag = tags.get(key);
          if (!targetTag) {
            targetTag = { ...tag, hashes: [] };
            tags.set(key, targetTag);
            target.tags.push(targetTag);
          }
          targetTag.hashes.push(...(tag.hashes || []));
        }
      }
    } else {
      for (const key of ['added', 'skipped', 'failed']) {
        if (Array.isArray(page[key])) merged[key] = [...(merged[key] || []), ...page[key]];
      }
    }
    if (response.complete !== false) return merged
    const nextOffset = Number(response.next_offset);
    if (!Number.isFinite(nextOffset) || nextOffset <= offset) {
      throw new Error('任务结果分页游标无效，请重新扫描')
    }
    offset = nextOffset;
  }
}

async function applyTagCompletionTaskResult(task, owns) {
  if (!task || !owns()) return
  if (task.operation === 'scan' && ['completed', 'partial'].includes(task.status)) {
    const result = await readTagCompletionResult(task.task_id, owns);
    if (!owns()) return
    completionScan.value = { ...result, task_id: task.task_id };
    resetCompletionSelection(result?.downloaders || []);
    completionStatus.value = result?.code === 0 ? (result?.errors?.length ? 'warning' : 'success') : 'error';
    completionMessage.value = result?.msg || '扫描完成';
    return
  }
  if (task.operation === 'execute' && ['completed', 'partial'].includes(task.status)) {
    const result = await readTagCompletionResult(task.task_id, owns);
    if (!owns()) return
    completionDialog.value = false;
    completionScan.value = null;
    resetCompletionSelection([]);
    completionStatus.value = task.status === 'completed' ? 'success' : 'warning';
    completionMessage.value = `${result?.msg || task.message || '补全完成'}。请重新扫描核对剩余标签。`;
    return
  }
  if (['cancelled', 'interrupted'].includes(task.status)) {
    completionScan.value = null;
    resetCompletionSelection([]);
    completionStatus.value = 'warning';
    completionMessage.value = `${task.message || '任务已停止'}；请重新扫描核对，不要直接重放旧任务。`;
    return
  }
  if (task.status === 'failed') {
    completionScan.value = null;
    completionStatus.value = 'error';
    completionMessage.value = task.message || '标签补全任务失败';
  }
}

async function restoreTagCompletionTask() {
  const owns = configRequestScope();
  try {
    const task = await getApi('tag_completion_task', { feedback: 'silent' });
    if (!owns() || !task?.found) return
    completionTask.value = task;
    if (completionTaskIsActive(task)) {
      completionScanning.value = task.operation === 'scan';
      completionExecuting.value = task.operation === 'execute';
      const completed = await pollTagCompletionTask(task, owns);
      if (completed) await applyTagCompletionTaskResult(completed, owns);
    } else {
      await applyTagCompletionTaskResult(task, owns);
    }
  } catch (error) {
    if (isApiRequestCancellation(error) || !owns()) return
    completionStatus.value = 'warning';
    completionMessage.value = error?.message || '无法恢复标签补全任务状态';
  } finally {
    if (owns()) {
      completionScanning.value = false;
      completionExecuting.value = false;
    }
  }
}

async function scanTagCompletion() {
  const owns = configRequestScope();
  completionMessage.value = '';
  if (!completionDownloaders.value.length) {
    completionStatus.value = 'warning';
    completionMessage.value = '请先选择下载器';
    return
  }
  completionDialog.value = false;
  completionScan.value = null;
  resetCompletionSelection([]);
  completionTask.value = null;
  completionScanning.value = true;
  const requestId = completionRequestId();
  try {
    const task = await submitAndWaitTagCompletionTask(
      'tag_completion_scan',
      { request_id: requestId, downloaders: completionDownloaders.value },
      requestId,
      owns,
    );
    if (!owns()) return
    await applyTagCompletionTaskResult(task, owns);
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    if (error?.tagCompletionUnknown || Number(error?.response?.status || error?.status) === 504) {
      completionTask.value = { status: 'unknown' };
      completionStatus.value = 'warning';
      completionMessage.value = '扫描任务状态暂不可确定；刷新页面可恢复查询。扫描只读，不会写入标签。';
    } else {
      completionStatus.value = 'error';
      completionMessage.value = error?.message || '扫描失败';
    }
  } finally {
    if (owns()) completionScanning.value = false;
  }
}

function previewTagCompletion() {
  if (!completionRepairs.value.length) {
    completionStatus.value = 'warning';
    completionMessage.value = '没有待补全的标签';
    return
  }
  completionDialog.value = true;
}

async function executeTagCompletion() {
  if (!canManage.value || completionExecuting.value || !completionDialog.value || completionTask.value?.status === 'unknown') return
  const owns = configRequestScope();
  const requestId = completionRequestId();
  completionTask.value = null;
  completionExecuting.value = true;
  try {
    const task = await submitAndWaitTagCompletionTask(
      'tag_completion_execute',
      {
        request_id: requestId,
        scan_task_id: completionScan.value?.task_id || '',
        repairs: completionSelections.value,
      },
      requestId,
      owns,
      () => { completionDialog.value = false; },
    );
    if (!owns()) return
    await applyTagCompletionTaskResult(task, owns);
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (!owns()) return
    if (error?.tagCompletionUnknown || Number(error?.response?.status || error?.status) === 504) {
      completionDialog.value = false;
      completionTask.value = { status: 'unknown' };
      completionStatus.value = 'warning';
      completionMessage.value = '补全任务状态暂不可读取；刷新页面可继续查询。请勿重复提交，先核对任务结果。';
    } else {
      completionStatus.value = 'error';
      completionMessage.value = error?.message || '补全失败';
    }
  } finally {
    if (owns()) completionExecuting.value = false;
  }
}

async function cancelTagCompletionTask() {
  const taskId = completionTask.value?.task_id;
  const owns = configRequestScope();
  if (!taskId) return
  try {
    const response = await postJsonApi('tag_completion_cancel', { task_id: taskId }, { feedback: 'silent' });
    if (!owns() || response?.code !== 0) return
    completionTask.value = response;
    completionMessage.value = response.msg || '正在停止标签补全任务';
  } catch (error) {
    if (isApiRequestCancellation(error) || !owns()) return
    completionStatus.value = 'warning';
    completionMessage.value = error?.message || '停止任务失败；请刷新状态后再操作';
  }
}

onMounted$1(() => { void restoreTagCompletionTask(); });


watch$1(() => [props.draftRevision, props.pluginId, props.api], () => {
  cleanupScanning.value = false;
  cleanupExecuting.value = false;
  cleanupDialog.value = false;
  cleanupScan.value = null;
  cleanupMessage.value = '';
  completionScanning.value = false;
  completionExecuting.value = false;
  completionTask.value = null;
  completionDialog.value = false;
  completionScan.value = null;
  completionMessage.value = '';
  resetCleanupSelection([]);
  resetCompletionSelection([]);
  void restoreTagCompletionTask();
}, { flush: 'sync' });
const busy = computed$1(() => cleanupScanning.value || cleanupExecuting.value || completionScanning.value || completionExecuting.value);
function handleBack() {
  if (busy.value) return false
  for (const dialog of [completionDialog, cleanupDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
__expose({ busy, handleBack, refresh: restoreTagCompletionTask });

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent$1("VBtn");
  const _component_VCard = _resolveComponent$1("VCard");
  const _component_VMenu = _resolveComponent$1("VMenu");
  const _component_VSwitch = _resolveComponent$1("VSwitch");
  const _component_VTextField = _resolveComponent$1("VTextField");
  const _component_VCol = _resolveComponent$1("VCol");
  const _component_VRow = _resolveComponent$1("VRow");
  const _component_VTextarea = _resolveComponent$1("VTextarea");
  const _component_VSelect = _resolveComponent$1("VSelect");
  const _component_VProgressLinear = _resolveComponent$1("VProgressLinear");
  const _component_VAlert = _resolveComponent$1("VAlert");
  const _component_VIcon = _resolveComponent$1("VIcon");
  const _component_VCheckboxBtn = _resolveComponent$1("VCheckboxBtn");
  const _component_VChip = _resolveComponent$1("VChip");
  const _component_VAvatar = _resolveComponent$1("VAvatar");
  const _component_VCardTitle = _resolveComponent$1("VCardTitle");
  const _component_VCardSubtitle = _resolveComponent$1("VCardSubtitle");
  const _component_VCardItem = _resolveComponent$1("VCardItem");
  const _component_VDivider = _resolveComponent$1("VDivider");
  const _component_VListItemTitle = _resolveComponent$1("VListItemTitle");
  const _component_VListItemSubtitle = _resolveComponent$1("VListItemSubtitle");
  const _component_VListItem = _resolveComponent$1("VListItem");
  const _component_VList = _resolveComponent$1("VList");
  const _component_VCardText = _resolveComponent$1("VCardText");
  const _component_VSpacer = _resolveComponent$1("VSpacer");
  const _component_VCardActions = _resolveComponent$1("VCardActions");
  const _component_VDialog = _resolveComponent$1("VDialog");

  return (_openBlock$1(), _createElementBlock$1("div", _hoisted_1$1, [
    (_unref$1(activeSub) === 'tag_basic')
      ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_2$1, [
          _createElementVNode$1("div", _hoisted_3$1, [
            _createElementVNode$1("div", _hoisted_4$1, [
              _cache[22] || (_cache[22] = _createElementVNode$1("div", { class: "dm-section-title" }, "基础设置", -1)),
              _createVNode$1(_component_VMenu, { "close-on-content-click": false }, {
                activator: _withCtx$1(({ props: helpProps }) => [
                  _createVNode$1(_component_VBtn, _mergeProps$1(helpProps, {
                    variant: "text",
                    size: "small",
                    title: "标签映射语法",
                    "aria-label": "标签映射语法"
                  }), {
                    default: _withCtx$1(() => [...(_cache[20] || (_cache[20] = [
                      _createTextVNode$1("?", -1)
                    ]))]),
                    _: 1
                  }, 16)
                ]),
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VCard, {
                    class: "dm-help-content pa-3",
                    "max-width": "420"
                  }, {
                    default: _withCtx$1(() => [...(_cache[21] || (_cache[21] = [
                      _createTextVNode$1("Tracker 每行一条：tracker 域名 -> 站点域名。官种每行一站：MP 站名:制作组|制作组；官种按完整制作组后缀识别。", -1)
                    ]))]),
                    _: 1
                  })
                ]),
                _: 1
              })
            ])
          ]),
          _createElementVNode$1("div", _hoisted_5$1, [
            _createElementVNode$1("div", _hoisted_6$1, [
              _createElementVNode$1("span", {
                id: `${_unref$1(controlId)}-tag`
              }, "启用站点标签", 8, _hoisted_7$1),
              _createVNode$1(_component_VSwitch, {
                disabled: !_unref$1(canManage),
                modelValue: _unref$1(form).tag_enabled,
                "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((_unref$1(form).tag_enabled) = $event)),
                "aria-labelledby": `${_unref$1(controlId)}-tag`,
                color: "success",
                density: "compact",
                inset: "",
                "hide-details": ""
              }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
            ])
          ]),
          _createVNode$1(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCol, {
                cols: "12",
                md: "6",
                class: "dm-form-field"
              }, {
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VTextField, {
                    disabled: !_unref$1(canManage),
                    modelValue: _unref$1(form).tag_siteprefix,
                    "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((_unref$1(form).tag_siteprefix) = $event)),
                    label: "站点标签前缀",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          }),
          _createVNode$1(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--one" }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCol, {
                cols: "12",
                class: "dm-form-field"
              }, {
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VTextarea, {
                    disabled: !_unref$1(canManage),
                    modelValue: _unref$1(form).tag_tracker_mappings_str,
                    "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((_unref$1(form).tag_tracker_mappings_str) = $event)),
                    label: "Tracker 映射",
                    placeholder: "每行一条：tracker 域名 -> 站点域名",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": "",
                    rows: "4"
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          }),
          _cache[23] || (_cache[23] = _createElementVNode$1("div", { class: "dm-form-section-heading mt-4" }, [
            _createElementVNode$1("div", { class: "dm-section-title" }, "官种标签设置")
          ], -1)),
          _createElementVNode$1("div", _hoisted_8$1, [
            _createElementVNode$1("div", _hoisted_9$1, [
              _createElementVNode$1("span", {
                id: `${_unref$1(controlId)}-official`
              }, "启用官种标签", 8, _hoisted_10$1),
              _createVNode$1(_component_VSwitch, {
                disabled: !_unref$1(canManage),
                modelValue: _unref$1(form).tag_official_enabled,
                "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((_unref$1(form).tag_official_enabled) = $event)),
                "aria-labelledby": `${_unref$1(controlId)}-official`,
                color: "success",
                density: "compact",
                inset: "",
                "hide-details": ""
              }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
            ])
          ]),
          _createVNode$1(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCol, {
                cols: "12",
                class: "dm-form-field"
              }, {
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VTextField, {
                    disabled: !_unref$1(canManage),
                    modelValue: _unref$1(form).tag_official_prefix,
                    "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((_unref$1(form).tag_official_prefix) = $event)),
                    label: "官种标签前缀",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": ""
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          }),
          _createVNode$1(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--one" }, {
            default: _withCtx$1(() => [
              _createVNode$1(_component_VCol, {
                cols: "12",
                class: "dm-form-field"
              }, {
                default: _withCtx$1(() => [
                  _createVNode$1(_component_VTextarea, {
                    disabled: !_unref$1(canManage),
                    modelValue: _unref$1(form).tag_official_mappings,
                    "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((_unref$1(form).tag_official_mappings) = $event)),
                    label: "官种映射",
                    placeholder: "每行一站：MP 站名:制作组|制作组",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": "",
                    rows: "4"
                  }, null, 8, ["disabled", "modelValue"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]))
      : _createCommentVNode$1("", true),
    (_unref$1(activeSub) === 'tag_repair')
      ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_11$1, [
          _cache[31] || (_cache[31] = _createElementVNode$1("div", { class: "dm-form-section-heading" }, [
            _createElementVNode$1("div", { class: "dm-section-title" }, "补全标签")
          ], -1)),
          _createElementVNode$1("div", _hoisted_12$1, [
            _createVNode$1(_component_VSelect, {
              disabled: !_unref$1(canManage),
              modelValue: completionDownloaders.value,
              "onUpdate:modelValue": _cache[6] || (_cache[6] = $event => ((completionDownloaders).value = $event)),
              label: "下载器",
              density: "compact",
              variant: "outlined",
              "hide-details": "",
              items: tagCompletionDownloaderItems.value,
              multiple: "",
              clearable: "",
              class: "dm-cleanup-select dm-multiselect"
            }, {
              selection: _withCtx$1(({ item, index }) => [
                (index < 3)
                  ? (_openBlock$1(), _createBlock$1(_sfc_main$5, {
                      key: 0,
                      item: item,
                      index: index,
                      total: completionDownloaders.value.length
                    }, null, 8, ["item", "index", "total"]))
                  : _createCommentVNode$1("", true)
              ]),
              _: 1
            }, 8, ["disabled", "modelValue", "items"]),
            _createElementVNode$1("div", {
              class: _normalizeClass$1({ 'dm-action-pair': completionTask.value?.can_cancel }),
              role: "group",
              "aria-label": "标签补全任务操作"
            }, [
              _createVNode$1(_component_VBtn, {
                size: "small",
                color: "primary",
                variant: "tonal",
                "prepend-icon": "mdi-radar",
                loading: completionScanning.value,
                disabled: !_unref$1(canManage) || !completionDownloaders.value.length || completionScanning.value || completionExecuting.value || completionTask.value?.status === 'unknown',
                title: "扫描当前下载器中待补全的标签",
                onClick: scanTagCompletion
              }, {
                default: _withCtx$1(() => [...(_cache[24] || (_cache[24] = [
                  _createTextVNode$1("扫描标签", -1)
                ]))]),
                _: 1
              }, 8, ["loading", "disabled"]),
              (completionTask.value?.can_cancel)
                ? (_openBlock$1(), _createBlock$1(_component_VBtn, {
                    key: 0,
                    size: "small",
                    color: "warning",
                    variant: "tonal",
                    "prepend-icon": "mdi-stop-circle-outline",
                    disabled: !_unref$1(canManage),
                    onClick: cancelTagCompletionTask
                  }, {
                    default: _withCtx$1(() => [...(_cache[25] || (_cache[25] = [
                      _createTextVNode$1("停止任务", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"]))
                : _createCommentVNode$1("", true)
            ], 2)
          ]),
          (completionScanning.value || completionExecuting.value)
            ? (_openBlock$1(), _createBlock$1(_component_VProgressLinear, {
                key: 0,
                "model-value": completionTask.value?.progress || 0,
                color: "primary",
                height: "4",
                rounded: "",
                class: "mt-3"
              }, null, 8, ["model-value"]))
            : _createCommentVNode$1("", true),
          (completionMessage.value)
            ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
                key: 1,
                type: completionStatus.value,
                variant: "tonal",
                density: "compact",
                closable: "",
                class: "mt-3",
                "onClick:close": _cache[7] || (_cache[7] = $event => (completionMessage.value = ''))
              }, {
                default: _withCtx$1(() => [
                  _createTextVNode$1(_toDisplayString$1(completionMessage.value), 1)
                ]),
                _: 1
              }, 8, ["type"]))
            : _createCommentVNode$1("", true),
          (completionScan.value)
            ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_13$1, [
                _createElementVNode$1("div", _hoisted_14$1, [
                  _createElementVNode$1("div", null, [
                    _cache[26] || (_cache[26] = _createElementVNode$1("div", { class: "text-subtitle-2" }, "扫描结果", -1)),
                    _createElementVNode$1("div", _hoisted_15$1, _toDisplayString$1(completionGroups.value.length) + " 个下载器 · 待补 " + _toDisplayString$1(completionRepairAssociations.value) + " 条标签关联 ", 1)
                  ]),
                  _createElementVNode$1("div", _hoisted_16$1, [
                    _createVNode$1(_component_VBtn, {
                      size: "small",
                      variant: "text",
                      "prepend-icon": "mdi-check-all",
                      onClick: _cache[8] || (_cache[8] = $event => (setAllCompletionTags(true)))
                    }, {
                      default: _withCtx$1(() => [...(_cache[27] || (_cache[27] = [
                        _createTextVNode$1("全部选择", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode$1(_component_VBtn, {
                      size: "small",
                      variant: "text",
                      color: "warning",
                      "prepend-icon": "mdi-checkbox-blank-outline",
                      onClick: _cache[9] || (_cache[9] = $event => (setAllCompletionTags(false)))
                    }, {
                      default: _withCtx$1(() => [...(_cache[28] || (_cache[28] = [
                        _createTextVNode$1("取消全选", -1)
                      ]))]),
                      _: 1
                    })
                  ])
                ]),
                (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(completionScan.value.errors || [], (item) => {
                  return (_openBlock$1(), _createBlock$1(_component_VAlert, {
                    key: `${item.downloader}-${item.message}`,
                    type: "warning",
                    variant: "tonal",
                    density: "compact",
                    class: "mb-2"
                  }, {
                    default: _withCtx$1(() => [
                      _createTextVNode$1(_toDisplayString$1(item.downloader) + " · " + _toDisplayString$1(item.message), 1)
                    ]),
                    _: 2
                  }, 1024))
                }), 128)),
                (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(completionGroups.value, (group) => {
                  return (_openBlock$1(), _createElementBlock$1("div", {
                    key: group.name,
                    class: "dm-tag-group"
                  }, [
                    _createElementVNode$1("div", _hoisted_17$1, [
                      _createElementVNode$1("div", _hoisted_18$1, [
                        _createVNode$1(_component_VIcon, {
                          icon: "mdi-download-network-outline",
                          size: "19",
                          class: "text-medium-emphasis"
                        }),
                        _createElementVNode$1("strong", _hoisted_19$1, _toDisplayString$1(group.name), 1)
                      ]),
                      _createElementVNode$1("span", _hoisted_20$1, [
                        _createTextVNode$1(_toDisplayString$1(group.task_count) + " 个任务 · " + _toDisplayString$1(group.missing_count) + " 条待补 ", 1),
                        (group.unmatched_tracker_count)
                          ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 0 }, [
                              _createTextVNode$1(" · " + _toDisplayString$1(group.unmatched_tracker_count) + " 个 tracker 未识别", 1)
                            ], 64))
                          : _createCommentVNode$1("", true)
                      ])
                    ]),
                    (!group.tags.length)
                      ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_21$1, [
                          _createVNode$1(_component_VIcon, {
                            icon: "mdi-tag-check-outline",
                            size: "28",
                            color: "success"
                          }),
                          _cache[29] || (_cache[29] = _createElementVNode$1("span", null, "没有可恢复的缺失标签", -1))
                        ]))
                      : (_openBlock$1(), _createElementBlock$1("div", _hoisted_22$1, [
                          (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(group.tags, (item) => {
                            return (_openBlock$1(), _createElementBlock$1("label", {
                              key: `${group.name}-${item.kind}-${item.tag}`,
                              class: "dm-tag-row"
                            }, [
                              _createVNode$1(_component_VCheckboxBtn, {
                                disabled: !_unref$1(canManage),
                                modelValue: completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)],
                                "onUpdate:modelValue": $event => ((completionKeep[tagCompletionSelectionKey(group.name, item.kind, item.tag)]) = $event),
                                color: "success"
                              }, null, 8, ["disabled", "modelValue", "onUpdate:modelValue"]),
                              _createElementVNode$1("div", _hoisted_23$1, [
                                _createElementVNode$1("div", _hoisted_24$1, [
                                  _createElementVNode$1("span", {
                                    class: "dm-tag-name",
                                    title: item.tag
                                  }, _toDisplayString$1(item.tag), 9, _hoisted_25$1),
                                  _createVNode$1(_component_VChip, {
                                    size: "x-small",
                                    variant: "tonal",
                                    color: completionKindMeta(item.kind).color
                                  }, {
                                    default: _withCtx$1(() => [
                                      _createTextVNode$1(_toDisplayString$1(completionKindMeta(item.kind).label), 1)
                                    ]),
                                    _: 2
                                  }, 1032, ["color"]),
                                  _createElementVNode$1("span", _hoisted_26$1, _toDisplayString$1(item.count) + " 个任务", 1)
                                ]),
                                _createElementVNode$1("div", {
                                  class: "dm-tag-samples",
                                  title: (item.samples || []).join(' · ')
                                }, _toDisplayString$1((item.samples || []).join(' · ')), 9, _hoisted_27$1)
                              ])
                            ]))
                          }), 128))
                        ]))
                  ]))
                }), 128)),
                _createElementVNode$1("div", _hoisted_28$1, [
                  _createElementVNode$1("div", _hoisted_29$1, " 已选 " + _toDisplayString$1(completionRepairs.value.length) + " 个标签组 · " + _toDisplayString$1(completionRepairAssociations.value) + " 条任务关联 ", 1),
                  _createVNode$1(_component_VBtn, {
                    color: "primary",
                    variant: "tonal",
                    "prepend-icon": "mdi-eye-outline",
                    disabled: !_unref$1(canManage) || !completionRepairs.value.length,
                    onClick: previewTagCompletion
                  }, {
                    default: _withCtx$1(() => [...(_cache[30] || (_cache[30] = [
                      _createTextVNode$1("预览补全", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"])
                ])
              ]))
            : _createCommentVNode$1("", true)
        ]))
      : _createCommentVNode$1("", true),
    (_unref$1(activeSub) === 'tag_advanced')
      ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_30$1, [
          _cache[38] || (_cache[38] = _createElementVNode$1("div", { class: "dm-form-section-heading" }, [
            _createElementVNode$1("div", { class: "dm-section-title" }, "手动清理标签")
          ], -1)),
          _cache[39] || (_cache[39] = _createElementVNode$1("p", { class: "text-caption text-medium-emphasis mb-3" }, "扫描会自动清理本插件已失效的临时状态标签，使用中的临时标签保留；其余标签勾选后才进入待清理集合。", -1)),
          _createElementVNode$1("div", _hoisted_31$1, [
            _createVNode$1(_component_VSelect, {
              disabled: !_unref$1(canManage),
              modelValue: cleanupDownloaders.value,
              "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((cleanupDownloaders).value = $event)),
              label: "下载器",
              density: "compact",
              variant: "outlined",
              "hide-details": "",
              items: tagCleanupDownloaderItems.value,
              multiple: "",
              clearable: "",
              class: "dm-cleanup-select dm-multiselect"
            }, {
              selection: _withCtx$1(({ item, index }) => [
                (index < 3)
                  ? (_openBlock$1(), _createBlock$1(_sfc_main$5, {
                      key: 0,
                      item: item,
                      index: index,
                      total: cleanupDownloaders.value.length
                    }, null, 8, ["item", "index", "total"]))
                  : _createCommentVNode$1("", true)
              ]),
              _: 1
            }, 8, ["disabled", "modelValue", "items"]),
            _createVNode$1(_component_VBtn, {
              size: "small",
              color: "primary",
              variant: "tonal",
              "prepend-icon": "mdi-radar",
              loading: cleanupScanning.value,
              disabled: !_unref$1(canManage) || !cleanupDownloaders.value.length || cleanupExecuting.value,
              onClick: scanCleanupTags
            }, {
              default: _withCtx$1(() => [...(_cache[32] || (_cache[32] = [
                _createTextVNode$1("扫描并清理临时标签", -1)
              ]))]),
              _: 1
            }, 8, ["loading", "disabled"])
          ]),
          (cleanupMessage.value)
            ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
                key: 0,
                type: cleanupStatus.value,
                variant: "tonal",
                density: "compact",
                closable: "",
                class: "mt-3",
                "onClick:close": _cache[11] || (_cache[11] = $event => (cleanupMessage.value = ''))
              }, {
                default: _withCtx$1(() => [
                  _createTextVNode$1(_toDisplayString$1(cleanupMessage.value), 1)
                ]),
                _: 1
              }, 8, ["type"]))
            : _createCommentVNode$1("", true),
          (cleanupScan.value)
            ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_32$1, [
                _createElementVNode$1("div", _hoisted_33$1, [
                  _createElementVNode$1("div", null, [
                    _cache[33] || (_cache[33] = _createElementVNode$1("div", { class: "text-subtitle-2" }, "扫描结果", -1)),
                    _createElementVNode$1("div", _hoisted_34$1, _toDisplayString$1(cleanupGroups.value.length) + " 个下载器 · 自动清理 " + _toDisplayString$1(cleanupAutoRemovedCount.value) + " 个临时标签 ", 1)
                  ]),
                  _createElementVNode$1("div", _hoisted_35$1, [
                    _createVNode$1(_component_VBtn, {
                      disabled: !_unref$1(canManage),
                      size: "small",
                      variant: "text",
                      "prepend-icon": "mdi-check-all",
                      onClick: _cache[12] || (_cache[12] = $event => (setAllCleanupTags(true)))
                    }, {
                      default: _withCtx$1(() => [...(_cache[34] || (_cache[34] = [
                        _createTextVNode$1("全选待清理", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"]),
                    _createVNode$1(_component_VBtn, {
                      disabled: !_unref$1(canManage),
                      size: "small",
                      variant: "text",
                      "prepend-icon": "mdi-checkbox-blank-outline",
                      onClick: _cache[13] || (_cache[13] = $event => (setAllCleanupTags(false)))
                    }, {
                      default: _withCtx$1(() => [...(_cache[35] || (_cache[35] = [
                        _createTextVNode$1("取消全选", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"])
                  ])
                ]),
                (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(cleanupScan.value.errors || [], (item) => {
                  return (_openBlock$1(), _createBlock$1(_component_VAlert, {
                    key: `${item.downloader}-${item.message}`,
                    type: "warning",
                    variant: "tonal",
                    density: "compact",
                    class: "mb-2"
                  }, {
                    default: _withCtx$1(() => [
                      _createTextVNode$1(_toDisplayString$1(item.downloader) + " · " + _toDisplayString$1(item.message), 1)
                    ]),
                    _: 2
                  }, 1024))
                }), 128)),
                (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(cleanupGroups.value, (group) => {
                  return (_openBlock$1(), _createElementBlock$1("div", {
                    key: group.name,
                    class: "dm-tag-group"
                  }, [
                    _createElementVNode$1("div", _hoisted_36$1, [
                      _createElementVNode$1("div", _hoisted_37$1, [
                        _createVNode$1(_component_VIcon, {
                          icon: "mdi-download-network-outline",
                          size: "19",
                          class: "text-medium-emphasis"
                        }),
                        _createElementVNode$1("strong", _hoisted_38$1, _toDisplayString$1(group.name), 1)
                      ]),
                      _createElementVNode$1("span", _hoisted_39$1, _toDisplayString$1(group.task_count) + " 个任务 · " + _toDisplayString$1(group.tags.length) + " 个标签", 1)
                    ]),
                    (!group.tags.length)
                      ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_40$1, [
                          _createVNode$1(_component_VIcon, {
                            icon: "mdi-tag-check-outline",
                            size: "28",
                            color: "success"
                          }),
                          _cache[36] || (_cache[36] = _createElementVNode$1("span", null, "没有待选择标签", -1))
                        ]))
                      : (_openBlock$1(), _createElementBlock$1("div", _hoisted_41$1, [
                          (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(group.tags, (item) => {
                            return (_openBlock$1(), _createElementBlock$1("label", {
                              key: `${group.name}-${item.tag}`,
                              class: "dm-tag-row"
                            }, [
                              _createVNode$1(_component_VCheckboxBtn, {
                                disabled: !_unref$1(canManage),
                                modelValue: cleanupSelected[tagSelectionKey(group.name, item.tag)],
                                "onUpdate:modelValue": $event => ((cleanupSelected[tagSelectionKey(group.name, item.tag)]) = $event),
                                color: "warning"
                              }, null, 8, ["disabled", "modelValue", "onUpdate:modelValue"]),
                              _createElementVNode$1("div", _hoisted_42$1, [
                                _createElementVNode$1("div", _hoisted_43$1, [
                                  _createElementVNode$1("span", {
                                    class: "dm-tag-name",
                                    title: item.tag
                                  }, _toDisplayString$1(item.tag), 9, _hoisted_44$1),
                                  _createVNode$1(_component_VChip, {
                                    size: "x-small",
                                    variant: "tonal",
                                    color: cleanupKindMeta(item.kind).color
                                  }, {
                                    default: _withCtx$1(() => [
                                      _createTextVNode$1(_toDisplayString$1(cleanupKindMeta(item.kind).label), 1)
                                    ]),
                                    _: 2
                                  }, 1032, ["color"]),
                                  _createElementVNode$1("span", _hoisted_45$1, _toDisplayString$1(item.count) + " 个任务", 1)
                                ]),
                                _createElementVNode$1("div", {
                                  class: "dm-tag-samples",
                                  title: (item.samples || []).join(' · ')
                                }, _toDisplayString$1((item.samples || []).join(' · ')), 9, _hoisted_46$1)
                              ])
                            ]))
                          }), 128))
                        ]))
                  ]))
                }), 128)),
                _createElementVNode$1("div", _hoisted_47$1, [
                  _createElementVNode$1("div", _hoisted_48$1, " 待清理 " + _toDisplayString$1(cleanupRemovals.value.length) + " 个标签 · " + _toDisplayString$1(cleanupRemovalAssociations.value) + " 条任务关联 ", 1),
                  _createVNode$1(_component_VBtn, {
                    color: "warning",
                    variant: "tonal",
                    "prepend-icon": "mdi-eye-outline",
                    disabled: !_unref$1(canManage) || !cleanupRemovals.value.length,
                    onClick: previewCleanupTags
                  }, {
                    default: _withCtx$1(() => [...(_cache[37] || (_cache[37] = [
                      _createTextVNode$1("预览清理", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"])
                ])
              ]))
            : _createCommentVNode$1("", true)
        ]))
      : _createCommentVNode$1("", true),
    _createVNode$1(_component_VDialog, {
      modelValue: cleanupDialog.value,
      "onUpdate:modelValue": _cache[16] || (_cache[16] = $event => ((cleanupDialog).value = $event)),
      "max-width": "620",
      scrollable: "",
      persistent: cleanupExecuting.value
    }, {
      default: _withCtx$1(() => [
        _createVNode$1(_component_VCard, { class: "dm-ui" }, {
          default: _withCtx$1(() => [
            _createVNode$1(_component_VCardItem, null, {
              append: _withCtx$1(() => [
                _createVNode$1(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭",
                  disabled: cleanupExecuting.value,
                  onClick: _cache[14] || (_cache[14] = $event => (cleanupDialog.value = false))
                }, null, 8, ["disabled"])
              ]),
              prepend: _withCtx$1(() => [
                _createVNode$1(_component_VAvatar, {
                  color: "warning",
                  variant: "tonal",
                  size: "40",
                  rounded: "lg"
                }, {
                  default: _withCtx$1(() => [
                    _createVNode$1(_component_VIcon, { icon: "mdi-tag-remove-outline" })
                  ]),
                  _: 1
                })
              ]),
              default: _withCtx$1(() => [
                _createVNode$1(_component_VCardTitle, { class: "dm-dialog-title" }, {
                  default: _withCtx$1(() => [...(_cache[40] || (_cache[40] = [
                    _createTextVNode$1("确认标签清理", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode$1(_component_VCardSubtitle, null, {
                  default: _withCtx$1(() => [
                    _createTextVNode$1(_toDisplayString$1(cleanupRemovals.value.length) + " 个标签 · " + _toDisplayString$1(cleanupRemovalAssociations.value) + " 条任务关联", 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode$1(_component_VDivider),
            _createVNode$1(_component_VCardText, { class: "dm-dialog-body pa-0" }, {
              default: _withCtx$1(() => [
                _createVNode$1(_component_VList, {
                  density: "compact",
                  class: "dm-cleanup-preview-list"
                }, {
                  default: _withCtx$1(() => [
                    (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(cleanupRemovals.value, (item) => {
                      return (_openBlock$1(), _createBlock$1(_component_VListItem, {
                        key: `${item.downloader}-${item.tag}`
                      }, {
                        prepend: _withCtx$1(() => [
                          _createVNode$1(_component_VIcon, {
                            icon: "mdi-tag-outline",
                            size: "18"
                          })
                        ]),
                        default: _withCtx$1(() => [
                          _createVNode$1(_component_VListItemTitle, null, {
                            default: _withCtx$1(() => [
                              _createTextVNode$1(_toDisplayString$1(item.tag), 1)
                            ]),
                            _: 2
                          }, 1024),
                          _createVNode$1(_component_VListItemSubtitle, null, {
                            default: _withCtx$1(() => [
                              _createTextVNode$1(_toDisplayString$1(item.downloader) + " · " + _toDisplayString$1(item.hashes.length) + " 个任务", 1)
                            ]),
                            _: 2
                          }, 1024)
                        ]),
                        _: 2
                      }, 1024))
                    }), 128))
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode$1(_component_VDivider),
            _createVNode$1(_component_VCardActions, { class: "dm-dialog-actions" }, {
              default: _withCtx$1(() => [
                _createVNode$1(_component_VSpacer),
                _createVNode$1(_component_VBtn, {
                  variant: "text",
                  disabled: cleanupExecuting.value,
                  onClick: _cache[15] || (_cache[15] = $event => (cleanupDialog.value = false))
                }, {
                  default: _withCtx$1(() => [...(_cache[41] || (_cache[41] = [
                    _createTextVNode$1("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode$1(_component_VBtn, {
                  disabled: !_unref$1(canManage) || !cleanupRemovals.value.length,
                  color: "error",
                  variant: "flat",
                  "prepend-icon": "mdi-tag-remove-outline",
                  loading: cleanupExecuting.value,
                  onClick: executeCleanupTags
                }, {
                  default: _withCtx$1(() => [...(_cache[42] || (_cache[42] = [
                    _createTextVNode$1("确认清理", -1)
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
    }, 8, ["modelValue", "persistent"]),
    _createVNode$1(_component_VDialog, {
      modelValue: completionDialog.value,
      "onUpdate:modelValue": _cache[19] || (_cache[19] = $event => ((completionDialog).value = $event)),
      "max-width": "680",
      scrollable: "",
      persistent: completionExecuting.value
    }, {
      default: _withCtx$1(() => [
        _createVNode$1(_component_VCard, { class: "dm-ui" }, {
          default: _withCtx$1(() => [
            _createVNode$1(_component_VCardItem, null, {
              append: _withCtx$1(() => [
                _createVNode$1(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭",
                  disabled: completionExecuting.value,
                  onClick: _cache[17] || (_cache[17] = $event => (completionDialog.value = false))
                }, null, 8, ["disabled"])
              ]),
              prepend: _withCtx$1(() => [
                _createVNode$1(_component_VAvatar, {
                  color: "primary",
                  variant: "tonal",
                  size: "40",
                  rounded: "lg"
                }, {
                  default: _withCtx$1(() => [
                    _createVNode$1(_component_VIcon, { icon: "mdi-tag-plus-outline" })
                  ]),
                  _: 1
                })
              ]),
              default: _withCtx$1(() => [
                _createVNode$1(_component_VCardTitle, { class: "dm-dialog-title" }, {
                  default: _withCtx$1(() => [...(_cache[43] || (_cache[43] = [
                    _createTextVNode$1("确认补全标签", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode$1(_component_VCardSubtitle, null, {
                  default: _withCtx$1(() => [
                    _createTextVNode$1(_toDisplayString$1(completionRepairAssociations.value) + " 条任务标签关联", 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode$1(_component_VDivider),
            _createVNode$1(_component_VCardText, { class: "dm-dialog-body pa-0" }, {
              default: _withCtx$1(() => [
                _cache[44] || (_cache[44] = _createElementVNode$1("div", { class: "pa-4" }, "执行时会重新核验。选中的官种标签将替换该种子的转种或辅种角色标签，其余标签保留；不改名、不转移、不删除种子。", -1)),
                _createVNode$1(_component_VList, {
                  density: "compact",
                  class: "dm-cleanup-preview-list"
                }, {
                  default: _withCtx$1(() => [
                    (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(completionRepairs.value, (item) => {
                      return (_openBlock$1(), _createBlock$1(_component_VListItem, {
                        key: `${item.downloader}-${item.kind}-${item.tag}`
                      }, {
                        prepend: _withCtx$1(() => [
                          _createVNode$1(_component_VIcon, {
                            icon: "mdi-tag-outline",
                            size: "18"
                          })
                        ]),
                        default: _withCtx$1(() => [
                          _createVNode$1(_component_VListItemTitle, null, {
                            default: _withCtx$1(() => [
                              _createTextVNode$1(_toDisplayString$1(item.tag) + " ", 1),
                              _createVNode$1(_component_VChip, {
                                size: "x-small",
                                variant: "tonal",
                                color: completionKindMeta(item.kind).color
                              }, {
                                default: _withCtx$1(() => [
                                  _createTextVNode$1(_toDisplayString$1(completionKindMeta(item.kind).label), 1)
                                ]),
                                _: 2
                              }, 1032, ["color"])
                            ]),
                            _: 2
                          }, 1024),
                          _createVNode$1(_component_VListItemSubtitle, null, {
                            default: _withCtx$1(() => [
                              _createTextVNode$1(_toDisplayString$1(item.downloader) + " · " + _toDisplayString$1(item.hashes.length) + " 个任务", 1)
                            ]),
                            _: 2
                          }, 1024)
                        ]),
                        _: 2
                      }, 1024))
                    }), 128))
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode$1(_component_VDivider),
            _createVNode$1(_component_VCardActions, { class: "dm-dialog-actions" }, {
              default: _withCtx$1(() => [
                _createVNode$1(_component_VSpacer),
                _createVNode$1(_component_VBtn, {
                  variant: "text",
                  disabled: completionExecuting.value,
                  onClick: _cache[18] || (_cache[18] = $event => (completionDialog.value = false))
                }, {
                  default: _withCtx$1(() => [...(_cache[45] || (_cache[45] = [
                    _createTextVNode$1("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode$1(_component_VBtn, {
                  disabled: !_unref$1(canManage) || completionExecuting.value || completionTask.value?.status === 'unknown',
                  color: "primary",
                  variant: "flat",
                  "prepend-icon": "mdi-tag-plus-outline",
                  loading: completionExecuting.value,
                  onClick: executeTagCompletion
                }, {
                  default: _withCtx$1(() => [...(_cache[46] || (_cache[46] = [
                    _createTextVNode$1("确认补全", -1)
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
    }, 8, ["modelValue", "persistent"])
  ]))
}
}

};

const {toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,resolveComponent:_resolveComponent,withCtx:_withCtx,createVNode:_createVNode,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createElementVNode:_createElementVNode,unref:_unref,vShow:_vShow,withDirectives:_withDirectives,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,normalizeClass:_normalizeClass,withKeys:_withKeys,withModifiers:_withModifiers,mergeProps:_mergeProps} = await importShared('vue');


const _hoisted_1 = { class: "dm-config dm-ui" };
const _hoisted_2 = { class: "dm-card" };
const _hoisted_3 = { class: "dm-toolbar-actions" };
const _hoisted_4 = { class: "dm-toolbar-switch" };
const _hoisted_5 = ["id"];
const _hoisted_6 = { class: "dm-progress-slot" };
const _hoisted_7 = ["inert"];
const _hoisted_8 = { class: "dm-nav" };
const _hoisted_9 = {
  key: 0,
  class: "dm-nav-group-title"
};
const _hoisted_10 = { class: "dm-content" };
const _hoisted_11 = {
  key: 0,
  class: "dm-subtabs",
  role: "group",
  "aria-label": "子标签"
};
const _hoisted_12 = ["aria-pressed", "onClick"];
const _hoisted_13 = { class: "dm-page-heading dm-config-heading" };
const _hoisted_14 = { class: "dm-eyebrow" };
const _hoisted_15 = {
  key: 0,
  class: "dm-pane dm-pane--overview"
};
const _hoisted_16 = { class: "dm-overview-section dm-sample-card" };
const _hoisted_17 = {
  class: "dm-pipeline",
  "aria-label": "核心运行链路"
};
const _hoisted_18 = { class: "dm-pipeline-node" };
const _hoisted_19 = { class: "dm-node-number" };
const _hoisted_20 = { class: "dm-pipeline-step" };
const _hoisted_21 = {
  class: "dm-module-grid",
  "aria-label": "模块状态与配置入口"
};
const _hoisted_22 = ["data-tone", "data-module"];
const _hoisted_23 = ["aria-label", "onClick", "onKeydown"];
const _hoisted_24 = { class: "dm-module-head" };
const _hoisted_25 = { class: "dm-module-title" };
const _hoisted_26 = { class: "dm-module-icon" };
const _hoisted_27 = ["title"];
const _hoisted_28 = { class: "dm-module-foot" };
const _hoisted_29 = {
  key: 1,
  class: "dm-module-pending"
};
const _hoisted_30 = { key: 2 };
const _hoisted_31 = {
  key: 1,
  class: "dm-pane dm-section-card"
};
const _hoisted_32 = { class: "dm-form-section-heading dm-transfer-heading" };
const _hoisted_33 = {
  key: 0,
  class: "dm-transfer-status-row",
  role: "status",
  "aria-live": "polite"
};
const _hoisted_34 = {
  key: 0,
  class: "dm-transfer-draft-state"
};
const _hoisted_35 = {
  key: 1,
  class: "dm-transfer-feedback"
};
const _hoisted_36 = {
  key: 2,
  class: "dm-transfer-feedback",
  role: "status"
};
const _hoisted_37 = { class: "dm-switch-group" };
const _hoisted_38 = { class: "dm-switch-row" };
const _hoisted_39 = ["id"];
const _hoisted_40 = { class: "dm-switch-row" };
const _hoisted_41 = ["id"];
const _hoisted_42 = {
  key: 2,
  class: "dm-pane dm-section-card"
};
const _hoisted_43 = { class: "dm-switch-group" };
const _hoisted_44 = { class: "dm-switch-row" };
const _hoisted_45 = ["id"];
const _hoisted_46 = {
  key: 3,
  class: "dm-pane dm-section-card"
};
const _hoisted_47 = { class: "dm-switch-group" };
const _hoisted_48 = { class: "dm-switch-row" };
const _hoisted_49 = ["id"];
const _hoisted_50 = { class: "dm-switch-group" };
const _hoisted_51 = { class: "dm-switch-row" };
const _hoisted_52 = ["id"];
const _hoisted_53 = { class: "dm-switch-row" };
const _hoisted_54 = ["id"];
const _hoisted_55 = { class: "dm-switch-group" };
const _hoisted_56 = { class: "dm-switch-row" };
const _hoisted_57 = ["id"];
const _hoisted_58 = { class: "dm-switch-row" };
const _hoisted_59 = ["id"];
const _hoisted_60 = {
  key: 4,
  class: "dm-pane dm-section-card"
};
const _hoisted_61 = { class: "dm-form-section-heading" };
const _hoisted_62 = {
  key: 0,
  class: "text-caption mb-3"
};
const _hoisted_63 = {
  key: 1,
  class: "text-caption mb-3",
  role: "status"
};
const _hoisted_64 = { class: "dm-switch-group" };
const _hoisted_65 = { class: "dm-switch-row" };
const _hoisted_66 = ["id"];
const _hoisted_67 = { class: "dm-switch-row" };
const _hoisted_68 = ["id"];
const _hoisted_69 = { class: "dm-section-heading mt-4" };
const _hoisted_70 = {
  key: 5,
  class: "dm-pane dm-section-card"
};
const _hoisted_71 = {
  key: 6,
  class: "dm-pane dm-section-card"
};
const _hoisted_72 = { class: "dm-form-section-heading mt-4" };
const _hoisted_73 = { class: "dm-switch-group" };
const _hoisted_74 = { class: "dm-switch-row" };
const _hoisted_75 = ["id"];
const _hoisted_76 = { class: "dm-switch-group" };
const _hoisted_77 = { class: "dm-switch-row" };
const _hoisted_78 = ["id"];
const _hoisted_79 = { class: "dm-form-section-heading mt-4" };
const _hoisted_80 = { class: "dm-switch-group" };
const _hoisted_81 = { class: "dm-switch-row" };
const _hoisted_82 = ["id"];
const _hoisted_83 = { class: "dm-switch-row" };
const _hoisted_84 = ["id"];
const _hoisted_85 = {
  key: 7,
  class: "dm-pane dm-section-card"
};
const _hoisted_86 = { class: "dm-form-section-heading" };
const _hoisted_87 = { class: "dm-section-heading" };
const _hoisted_88 = { class: "dm-switch-group" };
const _hoisted_89 = { class: "dm-switch-row" };
const _hoisted_90 = ["id"];
const _hoisted_91 = {
  key: 8,
  class: "dm-pane dm-section-card"
};
const _hoisted_92 = {
  key: 12,
  class: "dm-pane dm-section-card"
};
const _hoisted_93 = {
  key: 13,
  class: "dm-pane dm-section-card"
};
const _hoisted_94 = {
  key: 14,
  class: "dm-pane dm-section-card"
};
const _hoisted_95 = { class: "dm-switch-group" };
const _hoisted_96 = { class: "dm-switch-row" };
const _hoisted_97 = ["id"];
const _hoisted_98 = { class: "dm-switch-row" };
const _hoisted_99 = ["id"];
const _hoisted_100 = {
  class: "dm-save-buttons dm-action-pair",
  role: "group",
  "aria-label": "配置保存操作"
};
const {reactive,ref,computed,watch,onMounted,onBeforeUnmount,useId} = await importShared('vue');


const _sfc_main$1 = {
  __name: 'Config',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  initialConfig: { type: Object, default: () => ({}) },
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
const controlId = useId();
const resourceLoading = ref(false);
const refreshingOverview = ref(false);
let overviewRequest = 0;
const getApi = (path, options = {}) => getPluginApi(props.api, props.pluginId, path, options);

const form = reactive({});
const editingPiecesCredentials = ref(false);
const piecesGuideExpanded = ref(false);
const showIYUUToken = ref(false);
const iyuuTokenInput = computed({
  get: () => canManage.value ? form.iyuu_token : '',
  set: value => { if (canManage.value) form.iyuu_token = value; },
});
const saving = ref(false);
const configHydrationLoading = ref(false);
const configHydrationError = ref('');
const iyuuSubmitting = ref(false);
const iyuuMessage = ref('');
const iyuuProblem = ref(false);
const savedIYUUDraft = ref({});
const transferStatus = ref(null);
const savedTransferDraft = ref(null);
const transferSubmitting = ref(false);
const transferStatusLoading = ref(false);
const transferMessage = ref('');
const transferProblem = ref(false);
let transferStatusRequest = 0;
let transferStatusTimer = null;
const saveNotice = ref('');
const saveProblem = ref(false);
const savedDraft = ref({});
let resourceVersion = 0;
let configMounted = false;
const activeMain = ref('overview');
const activeSub = ref('overview');
const downloaderItems = ref([]);
const downloaderRequest = ref(null);
const siteItems = ref([]);
const overview = ref(null);
const autoDeletePane = ref(null);
const autoDeleteVisited = ref(false);
const syncDeleteVisited = ref(false);
const reviewDialog = ref(false);
const reviewPane = ref(null);
const uploadPane = ref(null);
const monitorPane = ref(null);
const tagPane = ref(null);
const uploadVisited = ref(false);
const monitorVisited = ref(false);
const tagVisited = ref(false);
const paneRevision = ref(0);
let configDraftRevision = 0;
let configDisposed = false;
let configHydrationController = null;

function cancelConfigHydration() {
  configHydrationController?.abort();
  configHydrationController = null;
}

function configRequestScope() {
  const revision = configDraftRevision;
  const pluginId = props.pluginId;
  const api = props.api;
  return () => !configDisposed && !configHydrationController?.signal.aborted && revision === configDraftRevision
    && pluginId === props.pluginId && api === props.api
}

function resetConfigRequests() {
  cancelConfigHydration();
  configHydrationLoading.value = false;
  configHydrationError.value = '';
  stopTransferStatusPolling();
  transferStatusRequest++;
  transferStatus.value = null;
  savedTransferDraft.value = null;
  transferSubmitting.value = false;
  transferStatusLoading.value = false;
  transferMessage.value = '';
  transferProblem.value = false;
  editingPiecesCredentials.value = false;
  piecesGuideExpanded.value = false;
  showIYUUToken.value = false;
  refreshingOverview.value = false;
  overviewRequest += 1;
  saving.value = false;
  iyuuSubmitting.value = false;
  iyuuMessage.value = '';
  iyuuProblem.value = false;
  saveNotice.value = '';
  reviewDialog.value = false;
  paneRevision.value++;
}

async function refreshOverview() {
  const owns = configRequestScope();
  const request = ++overviewRequest;
  refreshingOverview.value = true;
  try {
    const response = await getApi('overview');
    if (owns() && request === overviewRequest && (response?.code === 0 || response?.cards)) overview.value = response;
  } finally {
    if (owns() && request === overviewRequest) refreshingOverview.value = false;
  }
}

function closeReview() {
  reviewDialog.value = false;
  void refreshOverview().catch(() => {});
}

async function loadConfigResources() {
  const { api, pluginId } = props;
  const version = ++resourceVersion;
  const owns = () => !configDisposed && api === props.api && pluginId === props.pluginId && version === resourceVersion;
  const overviewTicket = ++overviewRequest;
  resourceLoading.value = true;
  const requests = [];
  for (const [path, target] of [['downloaders', downloaderItems], ['sites', siteItems], ['overview', overview]]) {
    const pending = getApi(path, { feedback: 'silent' });
    if (path === 'downloaders') downloaderRequest.value = pending;
    requests.push(pending.then(value => {
      if (owns() && value && (path !== 'overview' || overviewTicket === overviewRequest)) target.value = value;
    }).catch(error => {
      if (owns() && !isApiRequestCancellation(error)) console.error('读取配置页数据失败', path, error);
    }));
  }
  await Promise.allSettled(requests);
  if (owns()) resourceLoading.value = false;
}
onMounted(() => {
  const settingsModule = takeModuleSettingsRequest(props.pluginId);
  if (settingsModule) selectMain(settingsModule);
  emit('layout', { maxWidth: '76rem' });
  configMounted = true;
  loadConfigResources();
  void hydrateStoredConfig();
});

const defaults = {
  sync_delete_mv_enabled: false, sync_delete_mv_host: '', sync_delete_mv_api_key: '',
  sync_delete_enabled: false, sync_delete_servers: [], sync_delete_local_paths: '',
  sync_delete_cloud_paths: '', sync_delete_storage: '115网盘Plus', sync_delete_source_paths: '',
  sync_delete_source_aliases: '',
  sync_delete_exclude_paths: '', sync_delete_source: true, sync_delete_torrents: true,
  sync_delete_cloud: true, sync_delete_records: true, sync_delete_force_cloud: false,
  sync_delete_notify: true, sync_delete_library_deleted: false,
  enabled: false, transfer_enabled: true, delay_minutes: 25, onlyonce: false, notify: false,
  transfer_fallback_enabled: true, transfer_fallback_interval_minutes: 60,
  fromdownloader: '', todownloader: '', frompath: '', topath: '',
  fromtorrentpath: '', nopaths: '', nolabels: '', includelabels: '', includecategory: '',
  transferemptylabel: false, add_torrent_tags: '⏩转种',
  deletesource: false, deleteduplicate: false,
  remainoldcat: false, remainoldtag: false,
  rename_enabled: true,
  rename_movie_format: '[ {{ title }}{% if year %} ({{ year }}){% endif %} ] - {{original_name}}',
  rename_tv_format: '[ {{ title }}{% if year %} ({{ year }}){% endif %}{% if season_episode %} - {{season_episode}}{% endif %} ] - {{original_name}}',
  rename_exclude_dirs: '',
  tag_enabled: true, tag_siteprefix: '🏠', tag_tracker_mappings_str: '',
  tag_official_enabled: false, tag_official_prefix: '🏅',
  tag_official_mappings: [
    '观众:Audies|ADE|ADWeb|ADAudio|ADeBook|ADMusic', '憨憨:HHWEB', '青蛙:FROG|FROGE|FROGWeb|CatEDU',
    '我堡:OurBits|OurTV', '猫站:PTerWEB|PTer|PTerMV|PTerTV', '高清杜比:QHstudIo|Dream', '朋友:FRDS',
    '猪猪:PigoWeb|PigoHD|PigoNF|PigoAD', 'Sunny:Sunny', '馒头:MTeam|MWEB',
  ].join('\n'),
  iyuu_enabled: false, iyuu_notify: true, iyuu_cron: '', iyuu_onlyonce: false,
  iyuu_token: '', iyuu_downloaders: [], iyuu_auto_downloader: '',
  pieces_site_keys: '',
  pieces_torrent_paths: '', reseed_max_additions: 20,
  iyuu_sites: [], iyuu_nolabels: '', iyuu_nopaths: '',
  iyuu_size: 0, iyuu_auto_category: false,
  iyuu_labelsafterseed: '已整理,🌱铺种', iyuu_categoryafterseed: '',
  iyuu_clearcache: false, iyuu_clear_failures: false,
  iyuu_retry_failed: true, iyuu_retry_hours: 24, iyuu_second_retry_days: 3,
  iyuu_permanent_retry_days: 7, iyuu_fourth_retry_days: 30,
  seed_autostart: true, seed_skipverify: false,
  seed_check_interval: 60, seed_max_wait_minutes: 120,
  speed_monitor_enabled: false, speed_monitor_downloaders: [], speed_monitor_mode: 'auto',
  speed_monitor_exclude_categories: '',
  speed_monitor_tolerance: 1.5, speed_monitor_min_samples: 5,
  speed_monitor_interval_seconds: 30, speed_monitor_grace_minutes: 10,
  speed_monitor_consecutive_abnormal_samples: 2,
  speed_monitor_manual_speed_bps: {}, speed_monitor_floor_speed_bps: {},
  speed_monitor_notify: true,
  upload_limit_enabled: false, upload_limit_downloaders: [],
  upload_limit_downloader_limits_kib: {}, upload_limit_site_rules: {},
  upload_limit_grace_minutes: 30,
};

const transferConfigKeys = [
  'enabled', 'transfer_enabled', 'notify', 'onlyonce', 'delay_minutes',
  'transfer_fallback_enabled', 'transfer_fallback_interval_minutes',
  'fromdownloader', 'todownloader', 'frompath', 'topath', 'fromtorrentpath',
  'deletesource', 'deleteduplicate', 'nolabels', 'includelabels', 'includecategory',
  'nopaths', 'transferemptylabel', 'add_torrent_tags', 'remainoldcat', 'remainoldtag',
  ...Object.keys(defaults).filter(key => /^(rename_|tag_|seed_)/.test(key)),
];
const transferDraftDirty = computed(() => savedTransferDraft.value !== null
  && transferConfigKeys.some(key => JSON.stringify(form[key]) !== JSON.stringify(savedTransferDraft.value[key])));
const transferBusy = computed(() => ['queued', 'running', 'stopping'].includes(transferStatus.value?.state));
const transferRunDisabledReason = computed(() => {
  if (!canManage.value) return '需要管理员权限'
  if (saving.value) return '正在保存配置'
  if (transferSubmitting.value || transferBusy.value) return '转移任务已在受理或运行中'
  if (transferStatusLoading.value || savedTransferDraft.value === null || !transferStatus.value) return '等待核验已保存配置与运行状态'
  if (transferDraftDirty.value) return '转移相关设置有未保存修改，请先保存配置'
  if (!transferStatus.value.ready) return transferStatus.value.message || '已保存配置尚不可运行'
  return ''
});
function stopTransferStatusPolling() {
  if (transferStatusTimer !== null) clearInterval(transferStatusTimer);
  transferStatusTimer = null;
}

function syncTransferStatusPolling() {
  stopTransferStatusPolling();
  if (!configDisposed && activeMain.value === 'transfer' && activeSub.value === 'basic' && transferBusy.value) {
    transferStatusTimer = setInterval(() => { void loadTransferStatus(); }, 2000);
  }
}

function validTransferStatus(value) {
  return value && ['idle', 'queued', 'running', 'stopping', 'stopped', 'failed', 'disabled', 'blocked'].includes(value.state)
    && typeof value.ready === 'boolean' && typeof value.plugin_enabled === 'boolean'
    && typeof value.transfer_enabled === 'boolean' && typeof value.task_id === 'string' && typeof value.message === 'string'
}

async function loadTransferStatus(includeConfig = false) {
  if (transferSubmitting.value || transferStatusLoading.value) return
  const owns = configRequestScope();
  const request = ++transferStatusRequest;
  transferStatusLoading.value = true;
  try {
    const [status, stored] = await Promise.all([
      getApi('transfer/status', { feedback: 'silent' }),
      includeConfig ? readStoredConfig() : Promise.resolve(null),
    ]);
    if (!owns() || request !== transferStatusRequest) return
    if (!validTransferStatus(status)) throw new Error('转移状态返回格式无效')
    transferStatus.value = status;
    if (stored) savedTransferDraft.value = configurationDraft(stored);
    transferMessage.value = status.message;
    transferProblem.value = status.state === 'failed';
  } catch (error) {
    if (!owns() || request !== transferStatusRequest || isApiRequestCancellation(error)) return
    transferStatus.value = null;
    transferMessage.value = '无法核验转移运行状态，请重新检查';
    transferProblem.value = true;
  } finally {
    if (owns() && request === transferStatusRequest) {
      transferStatusLoading.value = false;
      syncTransferStatusPolling();
    }
  }
}

async function runTransferOnce() {
  if (transferRunDisabledReason.value) return
  const owns = configRequestScope();
  const { api, pluginId } = props;
  const request = ++transferStatusRequest;
  stopTransferStatusPolling();
  transferSubmitting.value = true;
  transferMessage.value = '';
  transferProblem.value = false;
  try {
    const status = await postPluginJsonApi(api, pluginId, 'transfer/run', {}, { feedback: 'silent' });
    if (!owns() || request !== transferStatusRequest) return
    if (!validTransferStatus(status)) throw new Error('宿主未返回明确的任务受理状态')
    transferStatus.value = status;
    transferMessage.value = status.message;
  } catch (error) {
    if (!owns() || request !== transferStatusRequest || isApiRequestCancellation(error)) return
    transferProblem.value = true;
    transferMessage.value = error?.response?.data?.detail || error?.message || '单次任务受理未确认，请检查运行状态';
  } finally {
    if (owns() && request === transferStatusRequest) {
      transferSubmitting.value = false;
      syncTransferStatusPolling();
    }
  }
}

watch([activeMain, activeSub], () => {
  stopTransferStatusPolling();
  if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true);
}, { flush: 'post' });
onBeforeUnmount(() => { transferStatusRequest++; stopTransferStatusPolling(); });

const mainTabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline', desc: '查看下载中心各模块的完整运行链路。' },
  { key: 'monitor', title: '速度监控', icon: 'mdi-speedometer', desc: '按下载器建立稳健基准，识别未在预计时间内完成的下载任务。' },
  { key: 'transfer', title: '转移做种', icon: 'mdi-transfer', desc: '监听下载完成事件，延迟后自动转移做种到目标下载器。' },
  { key: 'iyuu', title: 'IYUU 辅种', icon: 'mdi-seed-plus', desc: '优先通过 IYUU 匹配，Pieces 按已配置站点补查缺口。' },
  { key: 'rename', title: '命名补刀', icon: 'mdi-rename-box', desc: '转移后自动根据 TMDB 信息命名种子，并支持失败补刀。' },
  { key: 'tag', title: '站点标签', icon: 'mdi-tag-multiple', desc: '转移后自动根据 tracker 域名打站点标签。' },
  { key: 'seed', title: '做种校验', icon: 'mdi-check-circle-outline', desc: '统一控制跳过校验和自动开始做种，按需触发。' },
  { key: 'sync_delete', title: '同步删除', icon: 'mdi-delete-outline', desc: '接收 神医助手深度删除通知，同步清理媒体、源文件和本插件关联种子。' },
  { key: 'auto_delete', title: '自动删除', icon: 'mdi-delete-clock-outline', desc: '按规则先暂停调试，确认后自动删种；支持一个或多个下载器。' },
  { key: 'upload', title: '上传限速', icon: 'mdi-upload-network-outline', desc: '设置下载器全局上传上限，并按需限制指定站点的合计上传速度。' },
];
const navigationGroups = [
  { title: '', keys: ['overview'] },
  { title: '自动化链路', keys: ['transfer', 'rename', 'tag', 'seed', 'iyuu'] },
  { title: '速率调控', keys: ['monitor', 'upload'] },
  { title: '清理维护', keys: ['sync_delete', 'auto_delete'] },
].map(group => ({ ...group, items: group.keys.map(key => mainTabs.find(item => item.key === key)) }));
const moduleSettings = {
  transfer: 'transfer_enabled', iyuu: 'iyuu_enabled', rename: 'rename_enabled',
  tag: 'tag_enabled', seed: 'seed_autostart', monitor: 'speed_monitor_enabled',
  upload: 'upload_limit_enabled', sync_delete: 'sync_delete_enabled', auto_delete: 'auto_delete_enabled',
};
const overviewModules = computed(() => navigationGroups.flatMap(group => group.items)
  .filter(item => item.key !== 'overview').map(item => {
    const runtime = overview.value?.modules?.find(module => module.key === item.key);
    const setting = moduleSettings[item.key];
    const configured = item.key === 'seed' || Boolean(form[setting] || (item.key === 'tag' && form.tag_official_enabled));
    const prefixes = item.key === 'monitor' ? ['speed_monitor_']
      : item.key === 'upload' ? ['upload_limit_'] : item.key === 'iyuu' ? ['iyuu_', 'pieces_', 'reseed_'] : [item.key + '_'];
    const keys = item.key === 'transfer' ? transferConfigKeys : Object.keys(form).filter(key => prefixes.some(prefix => key.startsWith(prefix)));
    const draftChanged = form.enabled !== savedDraft.value.enabled || keys.some(key => JSON.stringify(form[key]) !== JSON.stringify(savedDraft.value[key]))
      || (item.key === 'auto_delete' && autoDeletePane.value?.dirty)
      || (item.key === 'upload' && uploadPane.value?.dirty);
    const pending = Number(runtime?.pending || 0);
    const state = draftChanged ? 'draft' : runtime?.state || (form.enabled && configured ? 'ready' : 'disabled');
    const status = moduleOverviewStatus(state, pending);
    return { ...item, status, pending,
      detail: draftChanged ? '配置草稿待保存，运行状态以已生效配置为准。' : runtime?.detail || item.desc }
  }));
const subTabs = {
  auto_delete: [
    { key: 'auto_delete_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'auto_delete_filter', title: '删种规则', icon: 'mdi-filter-variant' },
    { key: 'auto_delete_advanced', title: '高级选项', icon: 'mdi-tune' },
  ],
  sync_delete: [
    { key: 'sync_delete_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'sync_delete_filter', title: '路径映射', icon: 'mdi-filter-variant' },
  ],
  overview: [{ key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' }],
  upload: [
    { key: 'upload_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'upload_filter', title: '站点策略', icon: 'mdi-filter-variant' },
    { key: 'upload_status', title: '运行状态', icon: 'mdi-pulse' },
  ],
  monitor: [
    { key: 'monitor_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'monitor_filter', title: '条件筛选', icon: 'mdi-filter-variant' },
    { key: 'monitor_status', title: '运行状态', icon: 'mdi-pulse' },
  ],
  transfer: [
    { key: 'basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'filter', title: '条件筛选', icon: 'mdi-filter-variant' },
    { key: 'advanced', title: '高级选项', icon: 'mdi-tune' },
  ],
  iyuu: [
    { key: 'iyuu_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'iyuu_filter', title: '条件筛选', icon: 'mdi-filter-variant' },
    { key: 'iyuu_advanced', title: '高级选项', icon: 'mdi-tune' },
  ],
  rename: [
    { key: 'rename_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'rename_filter', title: '条件筛选', icon: 'mdi-filter-variant' },
  ],
  tag: [
    { key: 'tag_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'tag_repair', title: '补全标签', icon: 'mdi-tag-plus-outline' },
    { key: 'tag_advanced', title: '标签清理', icon: 'mdi-tag-remove-outline' },
  ],
  seed: [
    { key: 'seed_basic', title: '基础设置', icon: 'mdi-tune-variant' },
  ],
};

const currentSubs = computed(() => subTabs[activeMain.value] || []);
const showSubtabs = computed(() => currentSubs.value.length > 1);
const selectedToDownloaderType = computed(() => {
  const selected = downloaderItems.value.find(item => item.value === form.todownloader);
  return selected?.type || ''
});
const runtimeSteps = [
  { title: '速度监控', detail: '基准 / 异常识别' },
  { title: '转移做种', detail: '事件触发 / 延迟执行' },
  { title: '命名 / 标签 / 校验', detail: '入库后处理' },
  { title: 'IYUU 辅种', detail: '匹配优先 / Pieces 补缺' },
];
const syncDeletePending = computed(() => Number(overview.value?.modules?.find(item => item.key === 'sync_delete')?.pending || 0));
function configurationDraft(value) {
  const draft = JSON.parse(JSON.stringify({ ...defaults, ...value }));
  draft.iyuu_second_retry_days = Math.max(Number(draft.iyuu_second_retry_days), Math.ceil(Number(draft.iyuu_retry_hours) / 24));
  draft.iyuu_permanent_retry_days = Math.max(Number(draft.iyuu_permanent_retry_days), draft.iyuu_second_retry_days);
  draft.iyuu_fourth_retry_days = Math.max(Number(draft.iyuu_fourth_retry_days), draft.iyuu_permanent_retry_days);
  delete draft.pieces_sites;
  delete draft.pieces_enabled;
  delete draft.reseed_mode;
  delete draft.speed_monitor_notification_type;
  delete draft.speed_monitor_notify_type;
  if (typeof draft.speed_monitor_notify !== 'boolean') draft.speed_monitor_notify = defaults.speed_monitor_notify;
  for (const key of ['sync_delete_servers', 'speed_monitor_downloaders', 'upload_limit_downloaders']) draft[key] ??= [];
  for (const key of ['speed_monitor_manual_speed_bps', 'speed_monitor_floor_speed_bps', 'upload_limit_downloader_limits_kib', 'upload_limit_site_rules']) draft[key] ??= {};
  draft.pieces_site_keys ??= '';
  return draft
}
watch(() => props.initialConfig, v => {
  if (configMounted) {
    // Late host hydration must retain edited fields and pending pane saves.
    if (saving.value || iyuuSubmitting.value) return
    cancelConfigHydration();
    const next = configurationDraft(v);
    for (const key of new Set([...Object.keys(form), ...Object.keys(next)])) {
      if (JSON.stringify(form[key]) !== JSON.stringify(savedDraft.value[key])) continue
      if (key in next) form[key] = next[key];
      else delete form[key];
    }
    savedDraft.value = JSON.parse(JSON.stringify(next));
    savedIYUUDraft.value = JSON.parse(JSON.stringify(next));
    stopTransferStatusPolling();
    transferStatusRequest++;
    transferStatusLoading.value = false;
    transferStatus.value = null;
    savedTransferDraft.value = null;
    void hydrateStoredConfig();
    if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true);
    return
  }
  configDraftRevision++;
  resetConfigRequests();
  Object.keys(form).forEach(k => delete form[k]);
  Object.assign(form, configurationDraft(v));
  savedDraft.value = JSON.parse(JSON.stringify(form));
  savedIYUUDraft.value = JSON.parse(JSON.stringify(form));
  if (configMounted) {
    void hydrateStoredConfig();
    if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true);
  }
}, { immediate: true, deep: true, flush: 'sync' });
watch(() => [props.pluginId, props.api], () => {
  configDraftRevision++;
  resetConfigRequests();
  overview.value = null;
  downloaderItems.value = [];
  siteItems.value = [];
  if (configMounted) {
    loadConfigResources();
    void hydrateStoredConfig();
    if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true);
  }
}, { flush: 'sync' });

function buildConfigPayload(stored, draft) {
  const payload = { ...stored };
  // The host replaces the whole config. Keep live values for untouched fields,
  // including settings already persisted by the auto-delete and site-rule editors.
  for (const [key, value] of Object.entries(draft)) {
    if (key.startsWith('auto_delete_') || key === 'upload_limit_site_rules') continue
    if (JSON.stringify(value) !== JSON.stringify(savedDraft.value[key]) || (!(key in stored) && key in defaults)) {
      payload[key] = value;
    }
  }
  payload.iyuu_clearcache = Boolean(draft.iyuu_clearcache);
  payload.iyuu_clear_failures = Boolean(draft.iyuu_clear_failures);
  const normalized = configurationDraft(payload);
  for (const key of ['iyuu_retry_hours', 'iyuu_second_retry_days', 'iyuu_permanent_retry_days', 'iyuu_fourth_retry_days']) {
    payload[key] = normalized[key];
  }
  delete payload.pieces_sites;
  delete payload.pieces_enabled;
  delete payload.reseed_mode;
  delete payload.speed_monitor_notification_type;
  delete payload.speed_monitor_notify_type;
  if (typeof payload.speed_monitor_notify !== 'boolean') payload.speed_monitor_notify = defaults.speed_monitor_notify;
  const mappings = value => String(value || '').split('\n').filter(line => line.split('#').some(part => part.trim())).join('\n');
  return {
    ...payload,
    sync_delete_force_cloud: false,
    sync_delete_library_deleted: false,
    sync_delete_local_paths: mappings(payload.sync_delete_local_paths),
    sync_delete_cloud_paths: mappings(payload.sync_delete_cloud_paths),
    sync_delete_source_aliases: mappings(payload.sync_delete_source_aliases),
  }
}

async function readStoredConfig(options = {}) {
  const stored = await getApi('', { feedback: 'silent', ...options });
  if (!stored || typeof stored !== 'object' || Array.isArray(stored)) throw new Error('无法读取当前配置')
  return stored
}

async function hydrateStoredConfig() {
  if (!props.api?.get || !props.hostSdk && typeof props.initialConfig?.enabled === 'boolean') {
    configHydrationLoading.value = false;
    configHydrationError.value = '';
    return
  }
  cancelConfigHydration();
  const controller = new AbortController();
  configHydrationController = controller;
  const owns = configRequestScope();
  const baseline = JSON.parse(JSON.stringify(savedDraft.value));
  configHydrationLoading.value = true;
  configHydrationError.value = '';
  try {
    const stored = await readStoredConfig({ signal: controller.signal });
    if (!owns() || controller.signal.aborted || configHydrationController !== controller || !Object.keys(stored).length) return
    const next = configurationDraft(stored);
    for (const key of new Set([...Object.keys(form), ...Object.keys(next)])) {
      if (JSON.stringify(form[key]) !== JSON.stringify(baseline[key])) continue
      if (key in next) form[key] = next[key];
      else delete form[key];
    }
    savedDraft.value = next;
    savedIYUUDraft.value = next;
  } catch (error) {
    if (!owns() || controller.signal.aborted || isApiRequestCancellation(error)) return
    configHydrationError.value = '配置读取失败，请重试确认后再保存。';
  } finally {
    if (configHydrationController === controller) {
      configHydrationController = null;
      configHydrationLoading.value = false;
    }
  }
}

const iyuuDraftDirty = computed(() => Object.keys(form).some(key => (key === 'enabled' || key === 'reseed_max_additions' || /^(iyuu_|pieces_)/.test(key))
  && JSON.stringify(form[key]) !== JSON.stringify(savedIYUUDraft.value[key])));
const iyuuRunDisabledReason = computed(() => {
  if (!canManage.value) return '需要管理员权限'
  if (saving.value || iyuuSubmitting.value || autoDeletePane.value?.busy) return '正在保存配置或处理任务'
  if (iyuuDraftDirty.value) return '辅种相关设置有未保存修改，请先保存配置'
  if (!form.enabled || !form.iyuu_enabled) return '请先启用插件和 IYUU 辅种'
  if (!String(form.iyuu_token || '').trim()) return '请先填写 IYUU Token'
  if (!Array.isArray(form.iyuu_downloaders) || !form.iyuu_downloaders.length) return '请先选择辅种下载器'
  return ''
});
async function runIYUUOnce() {
  if (iyuuRunDisabledReason.value) return
  cancelConfigHydration();
  const owns = configRequestScope();
  const { api, pluginId } = props;
  iyuuSubmitting.value = true;
  iyuuMessage.value = '';
  iyuuProblem.value = false;
  let accepted = false;
  try {
    const [stored, task] = await Promise.all([readStoredConfig(), getPluginApi(api, pluginId, 'reseed/status', { feedback: 'silent' })]);
    if (!owns() || !canManage.value) return
    if (!stored.enabled || !stored.iyuu_enabled || !String(stored.iyuu_token || '').trim()
      || !Array.isArray(stored.iyuu_downloaders) || !stored.iyuu_downloaders.length) throw new Error('已保存配置尚未启用 IYUU 辅种、缺少 Token 或辅种下载器')
    if (stored.iyuu_onlyonce || stored.onlyonce || ['queued', 'running', 'cancelling'].includes(task?.status)) throw new Error('已有任务等待执行或正在运行，请稍后再试')
    const result = await postPluginJsonApi(api, pluginId, 'reseed/run', {}, { feedback: 'silent' });
    if (!owns()) return
    if (!result?.task_id || !['queued', 'running'].includes(result.status)) throw new Error(result?.message || '宿主未确认运行请求，请检查状态后重试')
    accepted = true;
    iyuuMessage.value = '已请求运行一轮 IYUU 辅种';
    void refreshOverview().catch(() => {});
  } catch (error) {
    if (!owns() || isApiRequestCancellation(error)) return
    iyuuProblem.value = true;
    iyuuMessage.value = accepted ? '运行请求已受理，未能回读最新状态，请查看辅种记录。'
      : error?.message || '运行请求未确认，请检查状态后重试';
  } finally {
    if (owns()) iyuuSubmitting.value = false;
  }
}

async function flushUploadSiteRulesSave() {
  await uploadPane.value?.flushPendingSave?.();
}

async function switchToDetails() {
  if (saving.value || uploadPane.value?.busy || tagPane.value?.busy) return
  const owns = configRequestScope();
  try {
    await flushUploadSiteRulesSave();
    if (owns()) emit('switch');
  } catch {
    if (owns()) {
      saveProblem.value = true;
      saveNotice.value = '站点策略未确认保存，暂不能查看详情。';
    }
  }
}

async function closeConfig() {
  if (saving.value || uploadPane.value?.busy || tagPane.value?.busy) return
  const owns = configRequestScope();
  try {
    await flushUploadSiteRulesSave();
    if (owns()) emit('close');
  } catch {
    if (owns()) { saveProblem.value = true; saveNotice.value = '站点策略未确认保存，请重试后关闭。'; }
  }
}

async function saveConfig() {
  if (configHydrationLoading.value || configHydrationError.value) return
  if (!canManage.value || saving.value || iyuuSubmitting.value || autoDeletePane.value?.busy || tagPane.value?.busy || uploadPane.value?.busy) return
  const retryValues = [form.iyuu_retry_hours, form.iyuu_second_retry_days, form.iyuu_permanent_retry_days, form.iyuu_fourth_retry_days].map(Number);
  const retryHours = retryValues.map((value, index) => index === 0 ? value : value * 24);
  const invalidRetry = retryValues.some((value, index) => !Number.isInteger(value) || value < 1 || value > (index === 0 ? 8760 : 365));
  if (invalidRetry || retryHours.some((value, index) => index > 0 && value < retryHours[index - 1])) {
    saveProblem.value = true;
    saveNotice.value = invalidRetry ? '重试间隔须为整数，小时为 1–8760，天数为 1–365' : '四档重试间隔须依次不减';
    selectMain('iyuu');
    activeSub.value = 'iyuu_advanced';
    return
  }
  cancelConfigHydration();
  stopTransferStatusPolling();
  transferStatusRequest++;
  transferStatusLoading.value = false;
  const owns = configRequestScope();
  const draft = JSON.parse(JSON.stringify(form));
  saving.value = true;
  saveNotice.value = '';
  saveProblem.value = false;
  let autoSaved = false;
  let written = false;
  try {
    if (autoDeletePane.value?.dirty) {
      if (!await autoDeletePane.value.save()) {
        if (!owns()) return
        if (autoDeletePane.value?.missingSourcePaths) {
          selectMain('auto_delete');
          activeSub.value = 'auto_delete_advanced';
        }
        throw new Error(autoDeletePane.value?.error || '自动删除设置未保存')
      }
      autoSaved = true;
    }
    await flushUploadSiteRulesSave();
    if (!owns()) return

    const stored = await readStoredConfig();
    if (!owns() || !canManage.value) return
    const edited = 'pieces_sites' in stored || 'pieces_enabled' in stored
      || ['iyuu_clearcache', 'iyuu_clear_failures'].some(key => Boolean(stored[key]) !== Boolean(draft[key]))
      || Object.keys(draft).some(key => !key.startsWith('auto_delete_')
      && key !== 'upload_limit_site_rules' && JSON.stringify(draft[key]) !== JSON.stringify(savedDraft.value[key]));
    const payload = edited ? buildConfigPayload(stored, draft) : stored;
    const changed = Object.keys(payload).some(key => JSON.stringify(payload[key]) !== JSON.stringify(stored[key]));
    if (changed) {
      const result = await props.api.put(`plugin/${props.pluginId}`, payload, { feedback: 'silent' });
      if (result?.success !== true) throw new Error(result?.message || '宿主未确认保存')
    }
    if (!owns()) return
    written = true;
    if (form.pieces_site_keys === draft.pieces_site_keys) editingPiecesCredentials.value = false;
    // A confirmed one-shot must not be submitted again if readback fails.
    for (const key of ['onlyonce', 'iyuu_onlyonce', 'iyuu_clearcache', 'iyuu_clear_failures']) {
      if (payload[key] && form[key] === draft[key]) form[key] = false;
      if (payload[key]) draft[key] = false;
    }
    // Keep untouched draft values as the comparison base when readback fails.
    // Live values merged into the PUT were not edits made by this page.
    savedDraft.value = JSON.parse(JSON.stringify(draft));
    savedIYUUDraft.value = JSON.parse(JSON.stringify(draft));
    savedTransferDraft.value = JSON.parse(JSON.stringify(draft));
    const latest = changed ? await readStoredConfig() : stored;
    if (!owns()) return
    const refreshed = configurationDraft(latest);
    for (const key of ['iyuu_clearcache', 'iyuu_clear_failures']) {
      if (payload[key]) refreshed[key] = false;
    }
    for (const key of new Set([...Object.keys(draft), ...Object.keys(refreshed)])) {
      if (JSON.stringify(form[key]) !== JSON.stringify(draft[key])) continue
      if (key in refreshed) form[key] = refreshed[key];
      else delete form[key];
    }
    savedDraft.value = JSON.parse(JSON.stringify(refreshed));
    savedIYUUDraft.value = configurationDraft(refreshed);
    savedTransferDraft.value = configurationDraft(latest);
    void loadTransferStatus();
    const pendingDraft = autoDeletePane.value?.dirty || Object.keys(form).some(key => !key.startsWith('auto_delete_')
      && JSON.stringify(form[key]) !== JSON.stringify(savedDraft.value[key]));
    saveNotice.value = pendingDraft ? '配置已保存，还有新修改待保存' : '配置已保存';
    void refreshOverview().catch(() => {});
  } catch (error) {
    if (!owns()) return
    saveProblem.value = true;
    const reason = draft.pieces_site_keys ? '保存未确认，请检查配置后重试。' : error?.message || '保存未确认，请检查后重试。';
    saveNotice.value = written ? '配置已保存，未能回读最新状态。'
      : autoSaved ? `自动删除设置已保存，其他配置未确认：${reason}` : reason;
  } finally {
    if (owns()) saving.value = false;
  }
}

watch(() => autoDeletePane.value?.error, (current, previous) => {
  if (!current && previous && saveProblem.value && saveNotice.value === previous) saveNotice.value = '';
});

function selectMain(key) {
  piecesGuideExpanded.value = false;
  if (activeMain.value === key) return
  if (key === 'upload') uploadVisited.value = true;
  if (key === 'monitor') monitorVisited.value = true;
  if (key === 'tag') tagVisited.value = true;
  if (key === 'auto_delete') autoDeleteVisited.value = true;
  if (key === 'sync_delete') syncDeleteVisited.value = true;
  activeMain.value = key;
  activeSub.value = subTabs[key]?.[0]?.key || '';
}

watch([activeSub, canManage], () => { editingPiecesCredentials.value = false; showIYUUToken.value = false; }, { flush: 'sync' });

let permissionsRevision = 0;
let permissionController = null;
async function loadPermissions(refresh = false) {
  const revision = ++permissionsRevision;
  permissionController?.abort();
  const controller = new AbortController();
  permissionController = controller;
  const api = props.api;
  const id = props.pluginId;
  const current = () => !configDisposed && revision === permissionsRevision && api === props.api && id === props.pluginId;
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
onBeforeUnmount(() => {
  permissionController?.abort();
  configDisposed = true;
  configDraftRevision++;
  cancelConfigHydration();
});
function handleBack() {
  if (uploadPane.value?.handleBack?.() === true || tagPane.value?.handleBack?.() === true
    || reviewPane.value?.handleBack?.() === true || autoDeletePane.value?.handleBack?.() === true) return true
  if (saving.value || uploadPane.value?.busy || tagPane.value?.busy) return true
  for (const dialog of [reviewDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  const owns = configRequestScope();
  return flushUploadSiteRulesSave().then(() => owns() ? false : true).catch(() => {
    if (owns()) {
      saveProblem.value = true;
      saveNotice.value = '站点策略未确认保存，请重试后再返回。';
    }
    return true
  })
}
__expose({ handleBack, refresh: loadConfigResources });

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VSwitch = _resolveComponent("VSwitch");
  const _component_VToolbar = _resolveComponent("VToolbar");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VListItemTitle = _resolveComponent("VListItemTitle");
  const _component_VListItem = _resolveComponent("VListItem");
  const _component_VList = _resolveComponent("VList");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VSelect = _resolveComponent("VSelect");
  const _component_VCol = _resolveComponent("VCol");
  const _component_VRow = _resolveComponent("VRow");
  const _component_VTextField = _resolveComponent("VTextField");
  const _component_VTextarea = _resolveComponent("VTextarea");
  const _component_VCronField = _resolveComponent("VCronField");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VMenu = _resolveComponent("VMenu");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VCardTitle = _resolveComponent("VCardTitle");
  const _component_VCardText = _resolveComponent("VCardText");
  const _component_VDialog = _resolveComponent("VDialog");

  return (_openBlock(), _createElementBlock("div", _hoisted_1, [
    _createElementVNode("div", _hoisted_2, [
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
                default: _withCtx(() => [...(_cache[64] || (_cache[64] = [
                  _createTextVNode("重新检查", -1)
                ]))]),
                _: 1
              })
            ]),
            _: 1
          }, 8, ["type", "data-permission-status"]))
        : _createCommentVNode("", true),
      (configHydrationError.value)
        ? (_openBlock(), _createBlock(_component_VAlert, {
            key: 1,
            type: "warning",
            variant: "tonal",
            density: "compact",
            "data-config-hydration-error": ""
          }, {
            default: _withCtx(() => [
              _createTextVNode(_toDisplayString(configHydrationError.value) + " ", 1),
              _createVNode(_component_VBtn, {
                size: "small",
                variant: "text",
                class: "ml-2",
                loading: configHydrationLoading.value,
                disabled: configHydrationLoading.value,
                onClick: hydrateStoredConfig
              }, {
                default: _withCtx(() => [...(_cache[65] || (_cache[65] = [
                  _createTextVNode("重试读取", -1)
                ]))]),
                _: 1
              }, 8, ["loading", "disabled"])
            ]),
            _: 1
          }))
        : _createCommentVNode("", true),
      _createVNode(_component_VToolbar, {
        density: "comfortable",
        height: "64",
        class: "dm-toolbar",
        inert: saving.value
      }, {
        default: _withCtx(() => [
          _createVNode(_component_VIcon, {
            icon: "mdi-download",
            class: "dm-toolbar-brand ms-3 me-2"
          }),
          _cache[66] || (_cache[66] = _createElementVNode("div", { class: "dm-toolbar-title" }, "下载中心", -1)),
          _createVNode(_component_VSpacer),
          _createElementVNode("div", _hoisted_3, [
            _createElementVNode("div", _hoisted_4, [
              _createElementVNode("span", {
                id: `${_unref(controlId)}-plugin-enabled`
              }, "启用插件", 8, _hoisted_5),
              _createVNode(_component_VSwitch, {
                disabled: !canManage.value,
                modelValue: form.enabled,
                "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((form.enabled) = $event)),
                "aria-labelledby": `${_unref(controlId)}-plugin-enabled`,
                color: "success",
                density: "compact",
                "hide-details": "",
                inset: ""
              }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
            ]),
            (props.show_switch)
              ? (_openBlock(), _createBlock(_component_VBtn, {
                  key: 0,
                  icon: "mdi-chart-box-outline",
                  variant: "text",
                  size: "40",
                  title: "查看详情",
                  "aria-label": "查看详情",
                  disabled: configHydrationLoading.value,
                  onClick: switchToDetails
                }, null, 8, ["disabled"]))
              : _createCommentVNode("", true)
          ])
        ]),
        _: 1
      }, 8, ["inert"]),
      _createVNode(_component_VDivider),
      _createElementVNode("div", _hoisted_6, [
        _withDirectives(_createVNode(_component_VProgressLinear, {
          indeterminate: "",
          color: "primary",
          height: "2",
          "aria-label": "正在刷新配置数据"
        }, null, 512), [
          [_vShow, resourceLoading.value || refreshingOverview.value]
        ])
      ]),
      _createElementVNode("div", {
        class: "dm-body",
        inert: saving.value
      }, [
        _createElementVNode("nav", _hoisted_8, [
          _createVNode(_component_VList, {
            density: "compact",
            nav: "",
            class: "dm-nav-list py-2"
          }, {
            default: _withCtx(() => [
              (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(navigationGroups), (group) => {
                return (_openBlock(), _createElementBlock("div", {
                  key: group.title,
                  class: "dm-nav-group"
                }, [
                  (group.title)
                    ? (_openBlock(), _createElementBlock("div", _hoisted_9, _toDisplayString(group.title), 1))
                    : _createCommentVNode("", true),
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(group.items, (item) => {
                    return (_openBlock(), _createBlock(_component_VListItem, {
                      key: item.key,
                      active: activeMain.value === item.key,
                      color: "primary",
                      rounded: "lg",
                      class: "dm-nav-item",
                      onClick: $event => (selectMain(item.key))
                    }, {
                      prepend: _withCtx(() => [
                        _createVNode(_component_VIcon, {
                          icon: item.icon
                        }, null, 8, ["icon"])
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_VListItemTitle, null, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(item.title), 1)
                          ]),
                          _: 2
                        }, 1024)
                      ]),
                      _: 2
                    }, 1032, ["active", "onClick"]))
                  }), 128))
                ]))
              }), 128))
            ]),
            _: 1
          })
        ]),
        _createElementVNode("section", _hoisted_10, [
          (showSubtabs.value)
            ? (_openBlock(), _createElementBlock("div", _hoisted_11, [
                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(currentSubs.value, (sub) => {
                  return (_openBlock(), _createElementBlock("button", {
                    key: sub.key,
                    type: "button",
                    class: _normalizeClass(["dm-subtab", { 'dm-subtab--active': activeSub.value === sub.key }]),
                    "aria-pressed": activeSub.value === sub.key,
                    onClick: $event => {piecesGuideExpanded.value = false; activeSub.value = sub.key;}
                  }, [
                    _createVNode(_component_VIcon, {
                      icon: sub.icon,
                      size: "18",
                      class: "mr-1"
                    }, null, 8, ["icon"]),
                    _createTextVNode(_toDisplayString(sub.title), 1)
                  ], 10, _hoisted_12))
                }), 128))
              ]))
            : _createCommentVNode("", true),
          (showSubtabs.value)
            ? (_openBlock(), _createBlock(_component_VDivider, { key: 1 }))
            : _createCommentVNode("", true),
          _createElementVNode("div", {
            class: _normalizeClass(["dm-window", { 'dm-window--overview': activeMain.value === 'overview' }])
          }, [
            _createElementVNode("header", _hoisted_13, [
              _createElementVNode("div", _hoisted_14, _toDisplayString(activeMain.value === 'overview' ? '自动化架构' : '模块配置'), 1),
              _createElementVNode("h2", null, _toDisplayString(mainTabs.find(item => item.key === activeMain.value)?.title), 1),
              _createElementVNode("p", null, _toDisplayString(activeMain.value === 'overview' ? '从下载到清理，用一条链路把运行状态看清。' : mainTabs.find(item => item.key === activeMain.value)?.desc), 1)
            ]),
            (activeSub.value === 'overview')
              ? (_openBlock(), _createElementBlock("div", _hoisted_15, [
                  _createElementVNode("section", _hoisted_16, [
                    _cache[67] || (_cache[67] = _createElementVNode("div", { class: "dm-card-head" }, [
                      _createElementVNode("h3", null, "运行链路"),
                      _createElementVNode("span", { class: "dm-eyebrow" }, "事件驱动链路")
                    ], -1)),
                    _createElementVNode("div", _hoisted_17, [
                      (_openBlock(), _createElementBlock(_Fragment, null, _renderList(runtimeSteps, (step, index) => {
                        return (_openBlock(), _createElementBlock(_Fragment, {
                          key: step.title
                        }, [
                          _createElementVNode("div", _hoisted_18, [
                            _createElementVNode("span", _hoisted_19, _toDisplayString(String(index + 1).padStart(2, '0')), 1),
                            _createElementVNode("div", null, [
                              _createElementVNode("strong", _hoisted_20, _toDisplayString(step.title), 1),
                              _createElementVNode("small", null, _toDisplayString(step.detail), 1)
                            ])
                          ]),
                          (index < runtimeSteps.length - 1)
                            ? (_openBlock(), _createBlock(_component_VIcon, {
                                key: 0,
                                class: "dm-pipeline-arrow",
                                icon: "mdi-chevron-right",
                                size: "16"
                              }))
                            : _createCommentVNode("", true)
                        ], 64))
                      }), 64))
                    ]),
                    _cache[68] || (_cache[68] = _createElementVNode("div", { class: "dm-pipeline-branches" }, "旁路调控：上传限速按需调控 · 清理维护：同步删除核验范围 / 自动删除先调试后确认", -1))
                  ]),
                  _createElementVNode("div", _hoisted_21, [
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(overviewModules.value, (item) => {
                      return (_openBlock(), _createElementBlock("article", {
                        key: item.key,
                        class: "dm-module-card dm-sample-card dm-status-surface",
                        "data-tone": item.status?.color,
                        "data-module": item.key
                      }, [
                        _createElementVNode("div", {
                          class: "dm-module-link",
                          role: "button",
                          tabindex: "0",
                          "aria-label": '配置' + item.title,
                          onClick: $event => (selectMain(item.key)),
                          onKeydown: [
                            _withKeys($event => (selectMain(item.key)), ["enter"]),
                            _withKeys(_withModifiers($event => (selectMain(item.key)), ["prevent"]), ["space"])
                          ]
                        }, [
                          _createElementVNode("div", _hoisted_24, [
                            _createElementVNode("span", _hoisted_25, [
                              _createElementVNode("span", _hoisted_26, [
                                _createVNode(_component_VIcon, {
                                  icon: item.icon,
                                  size: "17"
                                }, null, 8, ["icon"])
                              ]),
                              _createElementVNode("h3", null, _toDisplayString(item.title), 1)
                            ]),
                            (item.status)
                              ? (_openBlock(), _createBlock(_component_VChip, {
                                  key: 0,
                                  class: "dm-module-status",
                                  size: "x-small",
                                  variant: "tonal",
                                  color: item.status.color
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode(_toDisplayString(item.status.label), 1)
                                  ]),
                                  _: 2
                                }, 1032, ["color"]))
                              : _createCommentVNode("", true)
                          ]),
                          _createElementVNode("p", {
                            class: "dm-module-description",
                            title: item.detail
                          }, _toDisplayString(item.detail), 9, _hoisted_27)
                        ], 40, _hoisted_23),
                        _createElementVNode("footer", _hoisted_28, [
                          (item.key === 'sync_delete' && syncDeletePending.value)
                            ? (_openBlock(), _createBlock(_component_VBtn, {
                                key: 0,
                                class: "dm-module-review",
                                size: "small",
                                variant: "text",
                                color: "warning",
                                "data-review-module": "sync_delete",
                                onClick: _cache[2] || (_cache[2] = $event => (reviewDialog.value = true))
                              }, {
                                default: _withCtx(() => [
                                  _createTextVNode("待处理 " + _toDisplayString(syncDeletePending.value) + " 项 · 查看", 1)
                                ]),
                                _: 1
                              }))
                            : (item.pending)
                              ? (_openBlock(), _createElementBlock("span", _hoisted_29, "待处理 " + _toDisplayString(item.pending) + " 项", 1))
                              : (_openBlock(), _createElementBlock("span", _hoisted_30, _toDisplayString(item.status?.label), 1)),
                          _createVNode(_component_VIcon, {
                            icon: "mdi-chevron-right",
                            size: "16",
                            "aria-hidden": "true"
                          })
                        ])
                      ], 8, _hoisted_22))
                    }), 128))
                  ])
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'basic')
              ? (_openBlock(), _createElementBlock("div", _hoisted_31, [
                  _createElementVNode("div", _hoisted_32, [
                    _cache[70] || (_cache[70] = _createElementVNode("div", { class: "dm-section-title" }, "基础设置", -1)),
                    _createVNode(_component_VBtn, {
                      size: "small",
                      variant: "tonal",
                      color: "primary",
                      "prepend-icon": "mdi-play-outline",
                      loading: transferSubmitting.value,
                      disabled: Boolean(transferRunDisabledReason.value),
                      title: transferRunDisabledReason.value || '按已保存配置运行一轮转移做种',
                      onClick: runTransferOnce
                    }, {
                      default: _withCtx(() => [...(_cache[69] || (_cache[69] = [
                        _createTextVNode("运行一次", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading", "disabled", "title"])
                  ]),
                  (transferDraftDirty.value || transferProblem.value)
                    ? (_openBlock(), _createElementBlock("div", _hoisted_33, [
                        (transferDraftDirty.value)
                          ? (_openBlock(), _createElementBlock("span", _hoisted_34, "草稿未保存"))
                          : _createCommentVNode("", true),
                        (transferProblem.value)
                          ? (_openBlock(), _createBlock(_component_VBtn, {
                              key: 1,
                              size: "small",
                              variant: "text",
                              loading: transferStatusLoading.value,
                              disabled: transferSubmitting.value,
                              onClick: _cache[3] || (_cache[3] = $event => (loadTransferStatus(true)))
                            }, {
                              default: _withCtx(() => [...(_cache[71] || (_cache[71] = [
                                _createTextVNode("重新检查", -1)
                              ]))]),
                              _: 1
                            }, 8, ["loading", "disabled"]))
                          : _createCommentVNode("", true)
                      ]))
                    : _createCommentVNode("", true),
                  (transferDraftDirty.value)
                    ? (_openBlock(), _createElementBlock("p", _hoisted_35, "转移相关设置有未保存修改，请先保存配置。"))
                    : (transferRunDisabledReason.value)
                      ? (_openBlock(), _createElementBlock("p", _hoisted_36, _toDisplayString(transferRunDisabledReason.value), 1))
                      : _createCommentVNode("", true),
                  (transferMessage.value)
                    ? (_openBlock(), _createElementBlock("p", {
                        key: 3,
                        class: _normalizeClass(["dm-transfer-feedback", { 'text-error': transferProblem.value }])
                      }, _toDisplayString(transferMessage.value), 3))
                    : _createCommentVNode("", true),
                  _createElementVNode("div", _hoisted_37, [
                    _createElementVNode("div", _hoisted_38, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-transfer`
                      }, "启用转移做种", 8, _hoisted_39),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.transfer_enabled,
                        "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((form.transfer_enabled) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-transfer`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode("div", _hoisted_40, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-notify`
                      }, "发送结果通知", 8, _hoisted_41),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.notify,
                        "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((form.notify) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-notify`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VSelect, {
                            disabled: !canManage.value,
                            modelValue: form.fromdownloader,
                            "onUpdate:modelValue": _cache[6] || (_cache[6] = $event => ((form.fromdownloader) = $event)),
                            label: "源下载器",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            items: downloaderItems.value
                          }, null, 8, ["disabled", "modelValue", "items"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VSelect, {
                            disabled: !canManage.value,
                            modelValue: form.todownloader,
                            "onUpdate:modelValue": _cache[7] || (_cache[7] = $event => ((form.todownloader) = $event)),
                            label: "目标下载器",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            items: downloaderItems.value
                          }, null, 8, ["disabled", "modelValue", "items"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  (form.todownloader && selectedToDownloaderType.value === 'transmission')
                    ? (_openBlock(), _createBlock(_component_VAlert, {
                        key: 4,
                        type: "warning",
                        variant: "tonal",
                        density: "compact",
                        class: "mt-2"
                      }, {
                        default: _withCtx(() => [...(_cache[72] || (_cache[72] = [
                          _createTextVNode(" Transmission 当前不支持种子重命名，命名补刀与恢复原名不会生效；转移做种、IYUU 辅种和做种校验不受影响。 ", -1)
                        ]))]),
                        _: 1
                      }))
                    : _createCommentVNode("", true),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.frompath,
                            "onUpdate:modelValue": _cache[8] || (_cache[8] = $event => ((form.frompath) = $event)),
                            label: "源数据文件根路径",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.topath,
                            "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((form.topath) = $event)),
                            label: "目标数据文件根路径",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.delay_minutes,
                            "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((form.delay_minutes) = $event)),
                            modelModifiers: { number: true },
                            label: "延迟时间",
                            suffix: "分钟",
                            type: "number",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'filter')
              ? (_openBlock(), _createElementBlock("div", _hoisted_42, [
                  _cache[73] || (_cache[73] = _createElementVNode("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "条件筛选")
                  ], -1)),
                  _createElementVNode("div", _hoisted_43, [
                    _createElementVNode("div", _hoisted_44, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-emptylabel`
                      }, "转移无标签种子", 8, _hoisted_45),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.transferemptylabel,
                        "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((form.transferemptylabel) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-emptylabel`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.includelabels,
                            "onUpdate:modelValue": _cache[12] || (_cache[12] = $event => ((form.includelabels) = $event)),
                            label: "包含标签",
                            placeholder: "逗号分隔",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.nolabels,
                            "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((form.nolabels) = $event)),
                            label: "排除标签",
                            placeholder: "逗号分隔",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.includecategory,
                            "onUpdate:modelValue": _cache[14] || (_cache[14] = $event => ((form.includecategory) = $event)),
                            label: "包含分类",
                            placeholder: "逗号分隔",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextarea, {
                            disabled: !canManage.value,
                            modelValue: form.nopaths,
                            "onUpdate:modelValue": _cache[15] || (_cache[15] = $event => ((form.nopaths) = $event)),
                            label: "排除目录",
                            placeholder: "每行一个",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            rows: "3"
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'advanced')
              ? (_openBlock(), _createElementBlock("div", _hoisted_46, [
                  _cache[74] || (_cache[74] = _createElementVNode("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "兜底调度")
                  ], -1)),
                  _createElementVNode("div", _hoisted_47, [
                    _createElementVNode("div", _hoisted_48, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-fallback`
                      }, "启用转移做种兜底服务", 8, _hoisted_49),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.transfer_fallback_enabled,
                        "onUpdate:modelValue": _cache[16] || (_cache[16] = $event => ((form.transfer_fallback_enabled) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-fallback`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.transfer_fallback_interval_minutes,
                            "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((form.transfer_fallback_interval_minutes) = $event)),
                            modelModifiers: { number: true },
                            label: "兜底间隔",
                            suffix: "分钟",
                            type: "number",
                            min: "1",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            disabled: !canManage.value || !form.transfer_fallback_enabled
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _cache[75] || (_cache[75] = _createElementVNode("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "种子获取")
                  ], -1)),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.fromtorrentpath,
                            "onUpdate:modelValue": _cache[18] || (_cache[18] = $event => ((form.fromtorrentpath) = $event)),
                            label: "源种子文件路径",
                            placeholder: "BT_backup（可留空）",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _cache[76] || (_cache[76] = _createElementVNode("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "目标后处理")
                  ], -1)),
                  _createElementVNode("div", _hoisted_50, [
                    _createElementVNode("div", _hoisted_51, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-oldcat`
                      }, "保留原分类", 8, _hoisted_52),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.remainoldcat,
                        "onUpdate:modelValue": _cache[19] || (_cache[19] = $event => ((form.remainoldcat) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-oldcat`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode("div", _hoisted_53, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-oldtag`
                      }, "保留原标签", 8, _hoisted_54),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.remainoldtag,
                        "onUpdate:modelValue": _cache[20] || (_cache[20] = $event => ((form.remainoldtag) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-oldtag`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.add_torrent_tags,
                            "onUpdate:modelValue": _cache[21] || (_cache[21] = $event => ((form.add_torrent_tags) = $event)),
                            label: "添加标签",
                            placeholder: "逗号分隔",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _cache[77] || (_cache[77] = _createElementVNode("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "源端清理")
                  ], -1)),
                  _createElementVNode("div", _hoisted_55, [
                    _createElementVNode("div", _hoisted_56, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-deletesource`
                      }, "删除源种子", 8, _hoisted_57),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.deletesource,
                        "onUpdate:modelValue": _cache[22] || (_cache[22] = $event => ((form.deletesource) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-deletesource`,
                        color: "error",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode("div", _hoisted_58, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-deleteduplicate`
                      }, "删除重复种子", 8, _hoisted_59),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.deleteduplicate,
                        "onUpdate:modelValue": _cache[23] || (_cache[23] = $event => ((form.deleteduplicate) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-deleteduplicate`,
                        color: "error",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ])
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'iyuu_basic')
              ? (_openBlock(), _createElementBlock("div", _hoisted_60, [
                  _createElementVNode("div", _hoisted_61, [
                    _cache[79] || (_cache[79] = _createElementVNode("div", { class: "dm-section-title" }, "基础设置", -1)),
                    _createVNode(_component_VBtn, {
                      size: "small",
                      variant: "tonal",
                      color: "primary",
                      "prepend-icon": "mdi-play-outline",
                      loading: iyuuSubmitting.value,
                      disabled: Boolean(iyuuRunDisabledReason.value),
                      title: iyuuRunDisabledReason.value || '按已保存配置安排一轮 IYUU 辅种',
                      onClick: runIYUUOnce
                    }, {
                      default: _withCtx(() => [...(_cache[78] || (_cache[78] = [
                        _createTextVNode("运行一次", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading", "disabled", "title"])
                  ]),
                  (iyuuDraftDirty.value)
                    ? (_openBlock(), _createElementBlock("p", _hoisted_62, "辅种相关设置有未保存修改，请先保存配置。"))
                    : (iyuuRunDisabledReason.value)
                      ? (_openBlock(), _createElementBlock("p", _hoisted_63, _toDisplayString(iyuuRunDisabledReason.value), 1))
                      : _createCommentVNode("", true),
                  (iyuuMessage.value)
                    ? (_openBlock(), _createElementBlock("p", {
                        key: 2,
                        class: _normalizeClass(["text-caption mb-3", { 'text-error': iyuuProblem.value }])
                      }, _toDisplayString(iyuuMessage.value), 3))
                    : _createCommentVNode("", true),
                  _createElementVNode("div", _hoisted_64, [
                    _createElementVNode("div", _hoisted_65, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-iyuu`
                      }, "启用 IYUU 辅种", 8, _hoisted_66),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.iyuu_enabled,
                        "onUpdate:modelValue": _cache[24] || (_cache[24] = $event => ((form.iyuu_enabled) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-iyuu`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode("div", _hoisted_67, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-iyuu-notify`
                      }, "发送结果通知", 8, _hoisted_68),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.iyuu_notify,
                        "onUpdate:modelValue": _cache[25] || (_cache[25] = $event => ((form.iyuu_notify) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-iyuu-notify`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: iyuuTokenInput.value,
                            "onUpdate:modelValue": _cache[27] || (_cache[27] = $event => ((iyuuTokenInput).value = $event)),
                            disabled: !canManage.value,
                            type: showIYUUToken.value && canManage.value ? 'text' : 'password',
                            label: "IYUU Token",
                            placeholder: "iyuu.cn Token",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            autocomplete: "off",
                            spellcheck: "false"
                          }, {
                            "append-inner": _withCtx(() => [
                              (canManage.value)
                                ? (_openBlock(), _createBlock(_component_VBtn, {
                                    key: 0,
                                    size: "small",
                                    variant: "text",
                                    icon: showIYUUToken.value ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
                                    title: showIYUUToken.value ? '隐藏 IYUU Token' : '显示 IYUU Token',
                                    "aria-label": showIYUUToken.value ? '隐藏 IYUU Token' : '显示 IYUU Token',
                                    "aria-pressed": showIYUUToken.value,
                                    onClick: _cache[26] || (_cache[26] = $event => (showIYUUToken.value = !showIYUUToken.value))
                                  }, null, 8, ["icon", "title", "aria-label", "aria-pressed"]))
                                : _createCommentVNode("", true)
                            ]),
                            _: 1
                          }, 8, ["modelValue", "disabled", "type"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VSelect, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_downloaders,
                            "onUpdate:modelValue": _cache[28] || (_cache[28] = $event => ((form.iyuu_downloaders) = $event)),
                            label: "辅种下载器",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            items: downloaderItems.value,
                            multiple: "",
                            clearable: "",
                            class: "dm-multiselect"
                          }, {
                            selection: _withCtx(({ item, index }) => [
                              (index < 3)
                                ? (_openBlock(), _createBlock(_sfc_main$5, {
                                    key: 0,
                                    item: item,
                                    index: index,
                                    total: form.iyuu_downloaders.length
                                  }, null, 8, ["item", "index", "total"]))
                                : _createCommentVNode("", true)
                            ]),
                            _: 1
                          }, 8, ["disabled", "modelValue", "items"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VSelect, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_auto_downloader,
                            "onUpdate:modelValue": _cache[29] || (_cache[29] = $event => ((form.iyuu_auto_downloader) = $event)),
                            label: "主辅分离下载器",
                            placeholder: "可留空",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            items: downloaderItems.value,
                            clearable: ""
                          }, null, 8, ["disabled", "modelValue", "items"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VCronField, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_cron,
                            "onUpdate:modelValue": _cache[30] || (_cache[30] = $event => ((form.iyuu_cron) = $event)),
                            label: "执行周期",
                            placeholder: "0 */6 * * *",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextarea, {
                            disabled: !canManage.value,
                            modelValue: form.pieces_torrent_paths,
                            "onUpdate:modelValue": _cache[31] || (_cache[31] = $event => ((form.pieces_torrent_paths) = $event)),
                            label: "Transmission 种子目录",
                            rows: "2",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            placeholder: "每行一个：下载器名称=/MP 内可读目录"
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createElementVNode("div", _hoisted_69, [
                    _cache[82] || (_cache[82] = _createElementVNode("div", { class: "dm-section-title" }, "辅种补查", -1)),
                    _createVNode(_component_VMenu, {
                      modelValue: piecesGuideExpanded.value,
                      "onUpdate:modelValue": _cache[32] || (_cache[32] = $event => ((piecesGuideExpanded).value = $event)),
                      "close-on-content-click": false
                    }, {
                      activator: _withCtx(({ props: helpProps }) => [
                        _createVNode(_component_VBtn, _mergeProps(helpProps, {
                          variant: "text",
                          size: "small",
                          title: "辅种补查格式",
                          "aria-label": "辅种补查格式"
                        }), {
                          default: _withCtx(() => [...(_cache[80] || (_cache[80] = [
                            _createTextVNode("?", -1)
                          ]))]),
                          _: 1
                        }, 16)
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_VCard, {
                          class: "dm-help-content pa-3",
                          "max-width": "420"
                        }, {
                          default: _withCtx(() => [...(_cache[81] || (_cache[81] = [
                            _createElementVNode("ul", { class: "dm-pieces-guide pl-4" }, [
                              _createElementVNode("li", null, [
                                _createTextVNode("每行一站，英文冒号和逗号。格式为 "),
                                _createElementVNode("code", null, "站名:/查询路径,Passkey[,间隔秒]"),
                                _createTextVNode("。")
                              ]),
                              _createElementVNode("li", null, [
                                _createTextVNode("站名与 MP 一致，查询路径以 "),
                                _createElementVNode("code", null, "/"),
                                _createTextVNode(" 开头。例 "),
                                _createElementVNode("code", null, "青蛙:/api/pieces-hash,你的Passkey"),
                                _createTextVNode("。")
                              ]),
                              _createElementVNode("li", null, [
                                _createElementVNode("code", null, "fxo_"),
                                _createTextVNode(" 令牌须有 "),
                                _createElementVNode("code", null, "crossseed"),
                                _createTextVNode(" 查询和下载权限，间隔默认 1 秒。")
                              ]),
                              _createElementVNode("li", null, "随 IYUU 运行，仅补查已配置站点的匹配缺口。")
                            ], -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["modelValue"])
                  ]),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VBtn, {
                            size: "small",
                            variant: "tonal",
                            disabled: !canManage.value,
                            "aria-expanded": editingPiecesCredentials.value && canManage.value,
                            title: editingPiecesCredentials.value && canManage.value ? '隐藏辅种补查接口与凭据' : '编辑辅种补查接口与凭据',
                            onClick: _cache[33] || (_cache[33] = $event => (editingPiecesCredentials.value = !editingPiecesCredentials.value))
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(editingPiecesCredentials.value && canManage.value ? '隐藏凭据' : '编辑凭据'), 1)
                            ]),
                            _: 1
                          }, 8, ["disabled", "aria-expanded", "title"]),
                          (editingPiecesCredentials.value && canManage.value)
                            ? (_openBlock(), _createBlock(_component_VTextarea, {
                                key: 0,
                                disabled: !canManage.value,
                                modelValue: form.pieces_site_keys,
                                "onUpdate:modelValue": _cache[34] || (_cache[34] = $event => ((form.pieces_site_keys) = $event)),
                                label: "辅种补查配置",
                                density: "compact",
                                variant: "outlined",
                                class: "mt-2",
                                rows: "4",
                                "auto-grow": "",
                                "hide-details": "",
                                autocomplete: "off",
                                spellcheck: "false",
                                placeholder: "青蛙:/api/pieces-hash,你的Passkey\n憨憨:/nexusapi/pieces-hash,你的Passkey"
                              }, null, 8, ["disabled", "modelValue"]))
                            : _createCommentVNode("", true)
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'iyuu_filter')
              ? (_openBlock(), _createElementBlock("div", _hoisted_70, [
                  _cache[83] || (_cache[83] = _createElementVNode("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "条件筛选")
                  ], -1)),
                  _createVNode(_component_VRow, { class: "mb-2 dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VSelect, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_sites,
                            "onUpdate:modelValue": _cache[35] || (_cache[35] = $event => ((form.iyuu_sites) = $event)),
                            label: "IYUU 匹配站点",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            items: siteItems.value,
                            placeholder: "全部站点",
                            multiple: "",
                            clearable: "",
                            class: "dm-multiselect"
                          }, {
                            selection: _withCtx(({ item, index }) => [
                              (index < 3)
                                ? (_openBlock(), _createBlock(_sfc_main$5, {
                                    key: 0,
                                    item: item,
                                    index: index,
                                    total: form.iyuu_sites.length
                                  }, null, 8, ["item", "index", "total"]))
                                : _createCommentVNode("", true)
                            ]),
                            _: 1
                          }, 8, ["disabled", "modelValue", "items"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_nolabels,
                            "onUpdate:modelValue": _cache[36] || (_cache[36] = $event => ((form.iyuu_nolabels) = $event)),
                            label: "排除标签",
                            placeholder: "逗号分隔",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_size,
                            "onUpdate:modelValue": _cache[37] || (_cache[37] = $event => ((form.iyuu_size) = $event)),
                            modelModifiers: { number: true },
                            label: "最小体积",
                            suffix: "GB",
                            type: "number",
                            min: "0",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextarea, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_nopaths,
                            "onUpdate:modelValue": _cache[38] || (_cache[38] = $event => ((form.iyuu_nopaths) = $event)),
                            label: "排除目录",
                            placeholder: "每行一个",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            rows: "3"
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'iyuu_advanced')
              ? (_openBlock(), _createElementBlock("div", _hoisted_71, [
                  _cache[90] || (_cache[90] = _createElementVNode("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "执行限额")
                  ], -1)),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.reseed_max_additions,
                            "onUpdate:modelValue": _cache[39] || (_cache[39] = $event => ((form.reseed_max_additions) = $event)),
                            modelModifiers: { number: true },
                            label: "每轮最多新增任务",
                            type: "number",
                            min: "1",
                            max: "1000",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createElementVNode("div", _hoisted_72, [
                    _cache[86] || (_cache[86] = _createElementVNode("div", { class: "dm-section-title" }, "失败重试", -1)),
                    _createVNode(_component_VMenu, { "close-on-content-click": false }, {
                      activator: _withCtx(({ props: helpProps }) => [
                        _createVNode(_component_VBtn, _mergeProps(helpProps, {
                          variant: "text",
                          size: "small",
                          title: "失败重试说明",
                          "aria-label": "失败重试说明"
                        }), {
                          default: _withCtx(() => [...(_cache[84] || (_cache[84] = [
                            _createTextVNode("?", -1)
                          ]))]),
                          _: 1
                        }, 16)
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_VCard, {
                          class: "dm-help-content pa-3",
                          "max-width": "420"
                        }, {
                          default: _withCtx(() => [...(_cache[85] || (_cache[85] = [
                            _createTextVNode("按四档间隔依次等待，到期后随扫描重试。资源连续 5 次失效，停止重试；临时故障持续，沿用第 4 档；站点认证失败，等待配置更新。清除失败记录后可重新尝试。", -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      _: 1
                    })
                  ]),
                  _createElementVNode("div", _hoisted_73, [
                    _createElementVNode("div", _hoisted_74, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-iyuu-retry`
                      }, "自动重试", 8, _hoisted_75),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.iyuu_retry_failed,
                        "onUpdate:modelValue": _cache[40] || (_cache[40] = $event => ((form.iyuu_retry_failed) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-iyuu-retry`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--four" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.iyuu_retry_hours,
                            "onUpdate:modelValue": _cache[41] || (_cache[41] = $event => ((form.iyuu_retry_hours) = $event)),
                            modelModifiers: { number: true },
                            label: "第1次失败",
                            suffix: "小时",
                            type: "number",
                            min: "1",
                            max: "8760",
                            disabled: !canManage.value || !form.iyuu_retry_failed,
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.iyuu_second_retry_days,
                            "onUpdate:modelValue": _cache[42] || (_cache[42] = $event => ((form.iyuu_second_retry_days) = $event)),
                            modelModifiers: { number: true },
                            label: "第2次失败",
                            suffix: "天",
                            type: "number",
                            min: "1",
                            max: "365",
                            disabled: !canManage.value || !form.iyuu_retry_failed,
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.iyuu_permanent_retry_days,
                            "onUpdate:modelValue": _cache[43] || (_cache[43] = $event => ((form.iyuu_permanent_retry_days) = $event)),
                            modelModifiers: { number: true },
                            label: "第3次失败",
                            suffix: "天",
                            type: "number",
                            min: "1",
                            max: "365",
                            disabled: !canManage.value || !form.iyuu_retry_failed,
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.iyuu_fourth_retry_days,
                            "onUpdate:modelValue": _cache[44] || (_cache[44] = $event => ((form.iyuu_fourth_retry_days) = $event)),
                            modelModifiers: { number: true },
                            label: "第4次失败",
                            suffix: "天",
                            type: "number",
                            min: "1",
                            max: "365",
                            disabled: !canManage.value || !form.iyuu_retry_failed,
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _cache[91] || (_cache[91] = _createElementVNode("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "分类与标签后处理")
                  ], -1)),
                  _createElementVNode("div", _hoisted_76, [
                    _createElementVNode("div", _hoisted_77, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-iyuu-category`
                      }, "复用分类 · qBittorrent", 8, _hoisted_78),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.iyuu_auto_category,
                        "onUpdate:modelValue": _cache[45] || (_cache[45] = $event => ((form.iyuu_auto_category) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-iyuu-category`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_categoryafterseed,
                            "onUpdate:modelValue": _cache[46] || (_cache[46] = $event => ((form.iyuu_categoryafterseed) = $event)),
                            label: "辅种后增加分类",
                            placeholder: "默认 / 兜底分类",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.iyuu_labelsafterseed,
                            "onUpdate:modelValue": _cache[47] || (_cache[47] = $event => ((form.iyuu_labelsafterseed) = $event)),
                            label: "辅种后增加标签",
                            placeholder: "已整理,🌱铺种",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createElementVNode("div", _hoisted_79, [
                    _cache[89] || (_cache[89] = _createElementVNode("div", { class: "dm-section-title" }, "缓存维护", -1)),
                    _createVNode(_component_VMenu, { "close-on-content-click": false }, {
                      activator: _withCtx(({ props: helpProps }) => [
                        _createVNode(_component_VBtn, _mergeProps(helpProps, {
                          variant: "text",
                          size: "small",
                          title: "缓存维护说明",
                          "aria-label": "缓存维护说明"
                        }), {
                          default: _withCtx(() => [...(_cache[87] || (_cache[87] = [
                            _createTextVNode("?", -1)
                          ]))]),
                          _: 1
                        }, 16)
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_VCard, {
                          class: "dm-help-content pa-3",
                          "max-width": "420"
                        }, {
                          default: _withCtx(() => [...(_cache[88] || (_cache[88] = [
                            _createTextVNode("保存时执行一次。清除失败记录保留成功记录，允许失败任务重新尝试。清除全部缓存同时清除成功与失败缓存。", -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      _: 1
                    })
                  ]),
                  _createElementVNode("div", _hoisted_80, [
                    _createElementVNode("div", _hoisted_81, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-iyuu-failures`
                      }, "清除失败记录", 8, _hoisted_82),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value || saving.value,
                        modelValue: form.iyuu_clear_failures,
                        "onUpdate:modelValue": _cache[48] || (_cache[48] = $event => ((form.iyuu_clear_failures) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-iyuu-failures`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode("div", _hoisted_83, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-iyuu-cache`
                      }, "清除全部缓存", 8, _hoisted_84),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value || saving.value,
                        modelValue: form.iyuu_clearcache,
                        "onUpdate:modelValue": _cache[49] || (_cache[49] = $event => ((form.iyuu_clearcache) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-iyuu-cache`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ])
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'rename_basic')
              ? (_openBlock(), _createElementBlock("div", _hoisted_85, [
                  _createElementVNode("div", _hoisted_86, [
                    _createElementVNode("div", _hoisted_87, [
                      _cache[94] || (_cache[94] = _createElementVNode("div", { class: "dm-section-title" }, "基础设置", -1)),
                      _createVNode(_component_VMenu, { "close-on-content-click": false }, {
                        activator: _withCtx(({ props: helpProps }) => [
                          _createVNode(_component_VBtn, _mergeProps(helpProps, {
                            variant: "text",
                            size: "small",
                            title: "命名变量",
                            "aria-label": "命名变量"
                          }), {
                            default: _withCtx(() => [...(_cache[92] || (_cache[92] = [
                              _createTextVNode("?", -1)
                            ]))]),
                            _: 1
                          }, 16)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VCard, {
                            class: "dm-help-content pa-3",
                            "max-width": "420"
                          }, {
                            default: _withCtx(() => [...(_cache[93] || (_cache[93] = [
                              _createElementVNode("div", null, "Jinja2 变量：{{ title }}、{{ year }}、{{ original_name }}；剧集另有 {{ season_episode }}。条件片段使用 {% if year %}…{% endif %}。", -1)
                            ]))]),
                            _: 1
                          })
                        ]),
                        _: 1
                      })
                    ])
                  ]),
                  _createElementVNode("div", _hoisted_88, [
                    _createElementVNode("div", _hoisted_89, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-rename`
                      }, "启用重命名", 8, _hoisted_90),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.rename_enabled,
                        "onUpdate:modelValue": _cache[50] || (_cache[50] = $event => ((form.rename_enabled) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-rename`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextarea, {
                            disabled: !canManage.value,
                            modelValue: form.rename_movie_format,
                            "onUpdate:modelValue": _cache[51] || (_cache[51] = $event => ((form.rename_movie_format) = $event)),
                            label: "电影命名",
                            placeholder: "Jinja2 模板",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            rows: "2"
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid dm-form-grid--one" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextarea, {
                            disabled: !canManage.value,
                            modelValue: form.rename_tv_format,
                            "onUpdate:modelValue": _cache[52] || (_cache[52] = $event => ((form.rename_tv_format) = $event)),
                            label: "剧集命名",
                            placeholder: "Jinja2 模板",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "",
                            rows: "2"
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (activeSub.value === 'rename_filter')
              ? (_openBlock(), _createElementBlock("div", _hoisted_91, [
                  _cache[95] || (_cache[95] = _createElementVNode("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "条件筛选")
                  ], -1)),
                  _createVNode(_component_VTextarea, {
                    disabled: !canManage.value,
                    modelValue: form.rename_exclude_dirs,
                    "onUpdate:modelValue": _cache[53] || (_cache[53] = $event => ((form.rename_exclude_dirs) = $event)),
                    label: "排除目录",
                    placeholder: "每行一个",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": "",
                    rows: "2"
                  }, null, 8, ["disabled", "modelValue"])
                ]))
              : _createCommentVNode("", true),
            (uploadVisited.value)
              ? _withDirectives((_openBlock(), _createBlock(_sfc_main$4, {
                  key: 9,
                  ref_key: "uploadPane",
                  ref: uploadPane,
                  form: form,
                  api: props.api,
                  "plugin-id": props.pluginId,
                  "can-manage": canManage.value,
                  "downloader-items": downloaderItems.value,
                  "saved-config": savedDraft.value,
                  "config-hydration-ready": !configHydrationLoading.value && !configHydrationError.value,
                  overview: overview.value,
                  "active-main": activeMain.value,
                  "active-sub": activeSub.value,
                  "draft-revision": paneRevision.value,
                  "refresh-overview": refreshOverview,
                  onOverview: _cache[54] || (_cache[54] = $event => (overview.value = $event))
                }, null, 8, ["form", "api", "plugin-id", "can-manage", "downloader-items", "saved-config", "config-hydration-ready", "overview", "active-main", "active-sub", "draft-revision"])), [
                  [_vShow, activeMain.value === 'upload']
                ])
              : _createCommentVNode("", true),
            (monitorVisited.value)
              ? _withDirectives((_openBlock(), _createBlock(_sfc_main$3, {
                  key: 10,
                  ref_key: "monitorPane",
                  ref: monitorPane,
                  form: form,
                  api: props.api,
                  "plugin-id": props.pluginId,
                  "can-manage": canManage.value,
                  "downloader-items": downloaderItems.value,
                  overview: overview.value,
                  "active-main": activeMain.value,
                  "active-sub": activeSub.value,
                  "draft-revision": paneRevision.value,
                  "refresh-overview": refreshOverview,
                  onOverview: _cache[55] || (_cache[55] = $event => (overview.value = $event))
                }, null, 8, ["form", "api", "plugin-id", "can-manage", "downloader-items", "overview", "active-main", "active-sub", "draft-revision"])), [
                  [_vShow, activeMain.value === 'monitor']
                ])
              : _createCommentVNode("", true),
            (tagVisited.value)
              ? _withDirectives((_openBlock(), _createBlock(_sfc_main$2, {
                  key: 11,
                  ref_key: "tagPane",
                  ref: tagPane,
                  form: form,
                  api: props.api,
                  "plugin-id": props.pluginId,
                  "can-manage": canManage.value,
                  "downloader-items": downloaderItems.value,
                  overview: overview.value,
                  "active-main": activeMain.value,
                  "active-sub": activeSub.value,
                  "draft-revision": paneRevision.value,
                  "refresh-overview": refreshOverview,
                  onOverview: _cache[56] || (_cache[56] = $event => (overview.value = $event))
                }, null, 8, ["form", "api", "plugin-id", "can-manage", "downloader-items", "overview", "active-main", "active-sub", "draft-revision"])), [
                  [_vShow, activeMain.value === 'tag']
                ])
              : _createCommentVNode("", true),
            (syncDeleteVisited.value)
              ? _withDirectives((_openBlock(), _createElementBlock("div", _hoisted_92, [
                  _createVNode(SyncDeletePane, {
                    "can-manage": canManage.value,
                    api: props.api,
                    "plugin-id": props.pluginId,
                    form: form,
                    mode: "config",
                    section: activeMain.value === 'sync_delete' ? activeSub.value.slice('sync_delete_'.length) : ''
                  }, null, 8, ["can-manage", "api", "plugin-id", "form", "section"])
                ], 512)), [
                  [_vShow, activeMain.value === 'sync_delete' && activeSub.value.startsWith('sync_delete_')]
                ])
              : _createCommentVNode("", true),
            (autoDeleteVisited.value)
              ? _withDirectives((_openBlock(), _createElementBlock("div", _hoisted_93, [
                  _createVNode(AutoDeletePane, {
                    "downloader-request": downloaderRequest.value,
                    ref_key: "autoDeletePane",
                    ref: autoDeletePane,
                    "can-manage": canManage.value,
                    api: props.api,
                    "plugin-id": props.pluginId,
                    mode: "config",
                    section: activeMain.value === 'auto_delete' ? activeSub.value.slice('auto_delete_'.length) : '',
                    active: activeMain.value === 'auto_delete' && activeSub.value.startsWith('auto_delete_'),
                    onSaved: _cache[57] || (_cache[57] = values => { Object.assign(form, values); refreshOverview(); })
                  }, null, 8, ["downloader-request", "can-manage", "api", "plugin-id", "section", "active"])
                ], 512)), [
                  [_vShow, activeMain.value === 'auto_delete' && activeSub.value.startsWith('auto_delete_')]
                ])
              : _createCommentVNode("", true),
            (activeSub.value === 'seed_basic')
              ? (_openBlock(), _createElementBlock("div", _hoisted_94, [
                  _cache[96] || (_cache[96] = _createElementVNode("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode("div", { class: "dm-section-title" }, "基础设置")
                  ], -1)),
                  _createElementVNode("div", _hoisted_95, [
                    _createElementVNode("div", _hoisted_96, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-seed`
                      }, "启用自动开始做种", 8, _hoisted_97),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.seed_autostart,
                        "onUpdate:modelValue": _cache[58] || (_cache[58] = $event => ((form.seed_autostart) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-seed`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode("div", _hoisted_98, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-skipverify`
                      }, "跳过校验 · qBittorrent", 8, _hoisted_99),
                      _createVNode(_component_VSwitch, {
                        disabled: !canManage.value,
                        modelValue: form.seed_skipverify,
                        "onUpdate:modelValue": _cache[59] || (_cache[59] = $event => ((form.seed_skipverify) = $event)),
                        "aria-labelledby": `${_unref(controlId)}-skipverify`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "mt-2 dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.seed_check_interval,
                            "onUpdate:modelValue": _cache[60] || (_cache[60] = $event => ((form.seed_check_interval) = $event)),
                            modelModifiers: { number: true },
                            label: "检查间隔",
                            suffix: "秒",
                            placeholder: "建议 60",
                            type: "number",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            disabled: !canManage.value,
                            modelValue: form.seed_max_wait_minutes,
                            "onUpdate:modelValue": _cache[61] || (_cache[61] = $event => ((form.seed_max_wait_minutes) = $event)),
                            modelModifiers: { number: true },
                            label: "最大等待",
                            suffix: "分钟",
                            type: "number",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true)
          ], 2)
        ])
      ], 8, _hoisted_7),
      _createVNode(_component_VDivider),
      _createVNode(_component_VCardActions, { class: "dm-actions" }, {
        default: _withCtx(() => [
          (saveNotice.value)
            ? (_openBlock(), _createElementBlock("span", {
                key: 0,
                role: "status",
                class: _normalizeClass(["text-caption dm-save-notice", saveProblem.value ? 'text-warning' : 'text-success'])
              }, _toDisplayString(saveNotice.value), 3))
            : _createCommentVNode("", true),
          _createElementVNode("div", _hoisted_100, [
            _createVNode(_component_VBtn, {
              variant: "text",
              disabled: saving.value || Boolean(uploadPane.value?.busy || tagPane.value?.busy),
              onClick: closeConfig
            }, {
              default: _withCtx(() => [...(_cache[97] || (_cache[97] = [
                _createTextVNode("关闭", -1)
              ]))]),
              _: 1
            }, 8, ["disabled"]),
            _createVNode(_component_VBtn, {
              loading: saving.value,
              disabled: saving.value || configHydrationLoading.value || Boolean(configHydrationError.value) || !canManage.value || Boolean(autoDeletePane.value?.busy || tagPane.value?.busy || uploadPane.value?.busy),
              color: "primary",
              variant: "flat",
              "prepend-icon": "mdi-content-save-outline",
              onClick: saveConfig
            }, {
              default: _withCtx(() => [...(_cache[98] || (_cache[98] = [
                _createTextVNode("保存配置", -1)
              ]))]),
              _: 1
            }, 8, ["loading", "disabled"])
          ])
        ]),
        _: 1
      })
    ]),
    _createVNode(_component_VDialog, {
      modelValue: reviewDialog.value,
      "onUpdate:modelValue": [
        _cache[62] || (_cache[62] = $event => ((reviewDialog).value = $event)),
        _cache[63] || (_cache[63] = $event => (!$event && closeReview()))
      ],
      "max-width": "960",
      scrollable: "",
      persistent: Boolean(reviewPane.value?.busy)
    }, {
      default: _withCtx(() => [
        (reviewDialog.value)
          ? (_openBlock(), _createBlock(_component_VCard, {
              key: 0,
              class: "dm-review-dialog dm-ui"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, { class: "dm-review-title dm-dialog-title" }, {
                  default: _withCtx(() => [
                    _cache[99] || (_cache[99] = _createTextVNode("同步删除 · 待处理详情", -1)),
                    _createVNode(_component_VBtn, {
                      icon: "mdi-close",
                      size: "small",
                      variant: "text",
                      title: "关闭待处理详情",
                      disabled: Boolean(reviewPane.value?.busy),
                      "aria-label": "关闭待处理详情",
                      onClick: closeReview
                    }, null, 8, ["disabled"])
                  ]),
                  _: 1
                }),
                _createVNode(_component_VDivider),
                _createVNode(_component_VCardText, { class: "dm-review-content dm-dialog-body" }, {
                  default: _withCtx(() => [
                    _createVNode(SyncDeletePane, {
                      ref_key: "reviewPane",
                      ref: reviewPane,
                      api: props.api,
                      "plugin-id": props.pluginId,
                      "can-manage": canManage.value,
                      "initial-pending-only": true
                    }, null, 8, ["api", "plugin-id", "can-manage"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["modelValue", "persistent"])
  ]))
}
}

};

const _sfc_main = createHostEntry(_sfc_main$1, { closeContainer: false });

export { _sfc_main as default };
