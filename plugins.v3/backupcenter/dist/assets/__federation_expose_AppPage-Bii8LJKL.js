import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import Config from './__federation_expose_Config-CAGjLUqd.js';
import Page from './__federation_expose_Page-qPQJlUmr.js';
import { _ as _export_sfc, u as usePluginHost, g as getPluginConfig, i as isRequestCancellation, s as savePluginConfig } from './_plugin-vue_export-helper-CnVXgG_k.js';

const {unref:_unref,createVNode:_createVNode,resolveComponent:_resolveComponent,createElementVNode:_createElementVNode,withCtx:_withCtx,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "bc-app-page" };

const {ref,watch} = await importShared('vue');


const _sfc_main = {
  __name: 'AppPage',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  navKey: { type: String, default: 'main' },
  pluginId: { type: String, default: 'BackupCenter' },
  sourcePluginId: { type: String, default: '' },
},
  emits: ['layout'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const host = usePluginHost(props, { onBack: closeSettings });

const requestSequences = { openSettings: 0, saveSettings: 0 };
const settingsDialog = ref(false);
const loadingSettings = ref(false);
const savingSettings = ref(false);
const settingsConfig = ref({});
const settingsWidth = ref('76rem');
const pageKey = ref(0);
const snackbar = ref({ show: false, message: '', color: 'success' });

function closeSettings() {
  if (!settingsDialog.value) return false
  if (!savingSettings.value) settingsDialog.value = false;
  return true
}

function configLayout(layout) {
  settingsWidth.value = typeof layout?.maxWidth === 'string' && layout.maxWidth.trim() || '76rem';
}

async function openSettings() {
  if (!host.active) return
  const owner = host.capture();
  const sequence = ++requestSequences.openSettings;
  const current = () => owner.current() && sequence === requestSequences.openSettings;
  loadingSettings.value = true;
  try {
    const result = await getPluginConfig(owner.api, owner.pluginId);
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
  if (!host.active || savingSettings.value) return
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
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("main", _hoisted_1, [
    _createVNode(Page, {
      "refresh-key": pageKey.value,
      "host-sdk": _unref(host).sdk,
      api: _unref(host).api,
      "plugin-id": _unref(host).pluginId,
      "source-plugin-id": props.sourcePluginId,
      "nav-key": props.navKey,
      "show-close": false,
      "show-settings": "",
      onSwitch: openSettings,
      onLayout: _cache[0] || (_cache[0] = $event => (emit('layout', $event)))
    }, null, 8, ["refresh-key", "host-sdk", "api", "plugin-id", "source-plugin-id", "nav-key"]),
    _createVNode(_component_VDialog, {
      modelValue: settingsDialog.value,
      "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((settingsDialog).value = $event)),
      "max-width": settingsWidth.value,
      persistent: savingSettings.value || loadingSettings.value
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, { class: "bc-settings-card" }, {
          default: _withCtx(() => [
            (settingsDialog.value)
              ? (_openBlock(), _createBlock(Config, {
                  key: 0,
                  "host-sdk": _unref(host).sdk,
                  api: _unref(host).api,
                  "plugin-id": _unref(host).pluginId,
                  "source-plugin-id": props.sourcePluginId,
                  show_switch: false,
                  "initial-config": settingsConfig.value,
                  onLayout: configLayout,
                  onSave: saveSettings,
                  onClose: closeSettings
                }, {
                  "dialog-close": _withCtx(() => [
                    _createElementVNode("span", null, [
                      _createVNode(_component_VBtn, {
                        icon: "mdi-close",
                        variant: "text",
                        size: "small",
                        title: "关闭",
                        "aria-label": "关闭",
                        disabled: savingSettings.value,
                        onClick: closeSettings
                      }, null, 8, ["disabled"])
                    ])
                  ]),
                  _: 1
                }, 8, ["host-sdk", "api", "plugin-id", "source-plugin-id", "initial-config"]))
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
const AppPage = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-e85a16a1"]]);

export { AppPage as default };
