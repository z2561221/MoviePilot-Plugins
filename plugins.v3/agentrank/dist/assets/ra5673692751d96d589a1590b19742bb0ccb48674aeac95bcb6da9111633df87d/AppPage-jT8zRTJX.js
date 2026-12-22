import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc, s as savePluginConfig, a as clearRankCache, i as isApiRequestCancellation } from './hostEntry-CkMmtxFC.js';
import _sfc_main$2 from './__federation_expose_Config-CHdaWPlo.js';
import _sfc_main$1 from './__federation_expose_Page-BH2yVY6l.js';

const {openBlock:_openBlock,createBlock:_createBlock,createVNode:_createVNode,resolveComponent:_resolveComponent,withCtx:_withCtx,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = ["data-nav-key", "data-plugin-id"];
const {onBeforeUnmount,onMounted,ref} = await importShared('vue');

const hostScrollLockClass = 'ar-app-page-host-lock';

const _sfc_main = {
  __name: 'AppPage',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  nativeSubscribe: { type: Function, default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
},
  setup(__props, { expose: __expose }) {

const props = __props;

const settingsDialog = ref(false);
const configDialogMaxWidth = ref('76rem');
function handleConfigLayout(payload) {
  configDialogMaxWidth.value = typeof payload?.maxWidth === 'string' && payload.maxWidth.trim()
    ? payload.maxWidth.trim() : '76rem';
}
const savingSettings = ref(false);
const settingsConfig = ref({});
const pageKey = ref(0);
const snackbar = ref({ show: false, message: '', color: 'success' });
let hostScrollLocked = false;
let disposed = false;
onBeforeUnmount(() => { disposed = true; });

function lockHostScroll() {
  if (typeof document === 'undefined' || hostScrollLocked) return
  const root = document.documentElement;
  const currentLocks = Number.parseInt(root.dataset.agentRankScrollLocks || '0', 10) || 0;
  root.dataset.agentRankScrollLocks = String(currentLocks + 1);
  root.classList.add(hostScrollLockClass);
  document.body?.classList.add(hostScrollLockClass);
  hostScrollLocked = true;
}

function unlockHostScroll() {
  if (typeof document === 'undefined' || !hostScrollLocked) return
  const root = document.documentElement;
  const currentLocks = Number.parseInt(root.dataset.agentRankScrollLocks || '0', 10) || 0;
  const nextLocks = Math.max(0, currentLocks - 1);
  if (nextLocks > 0) {
    root.dataset.agentRankScrollLocks = String(nextLocks);
  } else {
    delete root.dataset.agentRankScrollLocks;
    root.classList.remove(hostScrollLockClass);
    document.body?.classList.remove(hostScrollLockClass);
  }
  hostScrollLocked = false;
}

onMounted(lockHostScroll);
onBeforeUnmount(unlockHostScroll);

function openSettings(config = {}) {
  settingsConfig.value = { ...(config || {}) };
  settingsDialog.value = true;
}

async function saveSettings(config) {
  if (disposed || savingSettings.value) return
  const owner = { api: props.api, pluginId: props.pluginId, sdk: props.hostSdk };
  const current = () => !disposed && owner.api === props.api && owner.pluginId === props.pluginId && owner.sdk === props.hostSdk;
  savingSettings.value = true;
  try {
    await savePluginConfig(props.api, props.pluginId, config);
    if (!current()) return
    clearRankCache(props.api, props.pluginId);
    settingsConfig.value = { ...(config || {}) };
    settingsDialog.value = false;
    pageKey.value += 1;
    snackbar.value = { show: true, message: '设置已保存', color: 'success' };
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    snackbar.value = {
      show: true,
      message: error?.message || '设置保存失败',
      color: 'error',
    };
  } finally {
    if (!disposed) savingSettings.value = false;
  }
}
function handleBack() {
  if (savingSettings.value) return true
  if (settingsDialog.value) {
    settingsDialog.value = false;
    return true
  }
  return false
}
__expose({ handleBack });

return (_ctx, _cache) => {
  const _component_VCard = _resolveComponent("VCard");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("div", {
    class: "ar-app-page",
    "data-nav-key": __props.navKey,
    "data-plugin-id": __props.pluginId
  }, [
    (_openBlock(), _createBlock(_sfc_main$1, {
      key: pageKey.value,
      surface: 'discovery',
      "host-sdk": __props.hostSdk,
      api: __props.api,
      "native-subscribe": __props.nativeSubscribe,
      "plugin-id": __props.pluginId,
      "source-plugin-id": __props.sourcePluginId,
      "show-close": false,
      onSwitch: openSettings
    }, null, 8, ["host-sdk", "api", "native-subscribe", "plugin-id", "source-plugin-id"])),
    _createVNode(_component_VDialog, {
      modelValue: settingsDialog.value,
      "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((settingsDialog).value = $event)),
      "max-width": configDialogMaxWidth.value,
      persistent: savingSettings.value
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, {
          class: "ar-app-page__settings-card",
          rounded: "lg",
          variant: "flat"
        }, {
          default: _withCtx(() => [
            _createVNode(_sfc_main$2, {
              "host-sdk": __props.hostSdk,
              api: __props.api,
              "plugin-id": __props.pluginId,
              "source-plugin-id": __props.sourcePluginId,
              "initial-config": settingsConfig.value,
              saving: savingSettings.value,
              "show-switch": false,
              onLayout: handleConfigLayout,
              onSave: saveSettings,
              onClose: _cache[0] || (_cache[0] = $event => (!savingSettings.value && (settingsDialog.value = false)))
            }, null, 8, ["host-sdk", "api", "plugin-id", "source-plugin-id", "initial-config", "saving"])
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
  ], 8, _hoisted_1))
}
}

};
const Component = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-36b99a1f"]]);

export { Component as C };
