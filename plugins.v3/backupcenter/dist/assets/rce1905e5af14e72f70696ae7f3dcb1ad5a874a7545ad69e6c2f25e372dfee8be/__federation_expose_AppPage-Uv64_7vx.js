import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import Config from './__federation_expose_Config-Cofbvb9t.js';
import Page from './__federation_expose_Page-C0yexMrU.js';
import { _ as _export_sfc, u as usePluginHost, g as getPluginConfig, i as isRequestCancellation, s as savePluginConfig } from './_plugin-vue_export-helper-DUhoRlXx.js';

const {unref:_unref,openBlock:_openBlock,createBlock:_createBlock,resolveComponent:_resolveComponent,createCommentVNode:_createCommentVNode,withCtx:_withCtx,createVNode:_createVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "bc-app-page" };

const {ref,watch} = await importShared('vue');


const _sfc_main = {
  __name: 'AppPage',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: 'BackupCenter' },
},
  setup(__props) {

const props = __props;
const host = usePluginHost(props, { onBack: () => { if (settingsDialog.value && !savingSettings.value && !loadingSettings.value) { settingsDialog.value = false; return true } return false } });

const requestSequences = { openSettings: 0, saveSettings: 0 };
const settingsDialog = ref(false);
const loadingSettings = ref(false);
const savingSettings = ref(false);
const settingsConfig = ref({});
const pageKey = ref(0);
const snackbar = ref({ show: false, message: '', color: 'success' });

async function openSettings() {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.openSettings;
  const current = () => owner.current() && sequence === requestSequences.openSettings;
  loadingSettings.value = true;
  try {
    const result = await getPluginConfig(owner.api, owner.pluginId);
    if (!current()) return
    if (!current()) return
    settingsConfig.value = result;
    settingsDialog.value = true;
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置加载失败', color: 'error' };
  } finally {
    if (!current()) return
    loadingSettings.value = false;
  }
}

async function saveSettings(config) {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.saveSettings;
  const current = () => owner.current() && sequence === requestSequences.saveSettings;
  savingSettings.value = true;
  try {
    await savePluginConfig(owner.api, owner.pluginId, config);
    if (!current()) return
    settingsConfig.value = { ...(config || {}) };
    settingsDialog.value = false;
    pageKey.value += 1;
    snackbar.value = { show: true, message: '设置已保存', color: 'success' };
  } catch (error) {
    if (!current() || isRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '设置保存失败', color: 'error' };
  } finally {
    if (!current()) return
    savingSettings.value = false;
  }
}
watch(() => [host.sdk, host.api, host.pluginId], () => {
  settingsDialog.value = loadingSettings.value = savingSettings.value = false;
  settingsConfig.value = {};
  snackbar.value.show = false;
  pageKey.value += 1;
}, { flush: 'sync' });

return (_ctx, _cache) => {
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("main", _hoisted_1, [
    (_openBlock(), _createBlock(Page, {
      key: `${_unref(host).pluginId}-${props.navKey}-${pageKey.value}`,
      "host-sdk": _unref(host).sdk,
      api: _unref(host).api,
      "plugin-id": _unref(host).pluginId,
      "show-close": false,
      "show-settings": "",
      onSwitch: openSettings
    }, null, 8, ["host-sdk", "api", "plugin-id"])),
    _createVNode(_component_VDialog, {
      modelValue: settingsDialog.value,
      "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((settingsDialog).value = $event)),
      "max-width": "1160",
      persistent: savingSettings.value || loadingSettings.value
    }, {
      default: _withCtx(() => [
        (loadingSettings.value)
          ? (_openBlock(), _createBlock(_component_VProgressLinear, {
              key: 0,
              indeterminate: "",
              color: "primary"
            }))
          : _createCommentVNode("", true),
        (!loadingSettings.value)
          ? (_openBlock(), _createBlock(Config, {
              key: 1,
              "host-sdk": _unref(host).sdk,
              api: _unref(host).api,
              "plugin-id": _unref(host).pluginId,
              "initial-config": settingsConfig.value,
              onSave: saveSettings,
              onClose: _cache[0] || (_cache[0] = $event => (settingsDialog.value = false))
            }, null, 8, ["host-sdk", "api", "plugin-id", "initial-config"]))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["modelValue", "persistent"]),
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
const AppPage = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-1b9ea3a4"]]);

export { AppPage as default };
