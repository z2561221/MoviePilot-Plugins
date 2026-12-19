import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import Config from './__federation_expose_Config-CSZu4GUL.js';
import Page from './__federation_expose_Page-CEbxrdoD.js';
import { _ as _export_sfc, u as usePluginHost, a as useRequestScope, g as getPluginConfig, i as isApiRequestCancellation, s as savePluginConfig } from './host-O692z1Ux.js';

const {unref:_unref,openBlock:_openBlock,createBlock:_createBlock,resolveComponent:_resolveComponent,createCommentVNode:_createCommentVNode,withCtx:_withCtx,createVNode:_createVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "dc-app-page" };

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
    if (settingsDialog.value && !savingSettings.value && !loadingSettings.value) {
      settingsDialog.value = false; return true
    }
    return false
  } });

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
});

async function openSettings() {
  if (loadingSettings.value || !requestScope.isActive()) return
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
  if (savingSettings.value || !requestScope.isActive()) return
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
    (_openBlock(), _createBlock(Page, {
      key: `${_unref(host).pluginId}-${props.navKey}-${pageKey.value}`,
      "host-sdk": _unref(host).sdk,
      api: _unref(host).api,
      "plugin-id": _unref(host).pluginId,
      "source-plugin-id": props.sourcePluginId,
      "native-subscribe": _unref(host).nativeSubscribe,
      "app-page": "",
      "show-settings": "",
      onSwitch: openSettings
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
            (loadingSettings.value)
              ? (_openBlock(), _createBlock(_component_VProgressLinear, {
                  key: 0,
                  indeterminate: "",
                  color: "primary",
                  height: "2"
                }))
              : _createCommentVNode("", true),
            (!loadingSettings.value)
              ? (_openBlock(), _createBlock(Config, {
                  key: 1,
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
const AppPage = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-4aeb0a81"]]);

export { AppPage as default };
