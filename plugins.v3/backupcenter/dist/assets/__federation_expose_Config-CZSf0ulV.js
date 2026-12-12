import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc, u as usePluginHost, a as getPluginApi, i as isRequestCancellation, p as postPluginApi } from './_plugin-vue_export-helper-DUhoRlXx.js';

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,unref:_unref,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,renderSlot:_renderSlot,withCtx:_withCtx,vShow:_vShow,withDirectives:_withDirectives,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,withModifiers:_withModifiers,withKeys:_withKeys,mergeProps:_mergeProps} = await importShared('vue');


const _hoisted_1 = { class: "bc-config bc-ui" };
const _hoisted_2 = { class: "bc-card" };
const _hoisted_3 = { class: "bc-toolbar-actions" };
const _hoisted_4 = { class: "bc-main-switch" };
const _hoisted_5 = ["id"];
const _hoisted_6 = { class: "bc-progress-slot" };
const _hoisted_7 = { class: "bc-body" };
const _hoisted_8 = {
  class: "bc-nav",
  "aria-label": "配置导航"
};
const _hoisted_9 = { class: "bc-nav-heading" };
const _hoisted_10 = { class: "bc-content" };
const _hoisted_11 = {
  class: "bc-subtabs",
  role: "group",
  "aria-label": "子标签"
};
const _hoisted_12 = ["aria-pressed", "onClick"];
const _hoisted_13 = { class: "bc-window" };
const _hoisted_14 = { class: "bc-steps" };
const _hoisted_15 = { class: "bc-modules" };
const _hoisted_16 = ["aria-label", "onClick", "onKeydown"];
const _hoisted_17 = { class: "bc-section-heading" };
const _hoisted_18 = { class: "bc-section-heading bc-section-heading--basic" };
const _hoisted_19 = ["title"];
const _hoisted_20 = { class: "bc-switch-group" };
const _hoisted_21 = { class: "bc-switch-row" };
const _hoisted_22 = ["id"];
const _hoisted_23 = { class: "bc-form-grid" };
const _hoisted_24 = { class: "bc-section-heading bc-scope-heading" };
const _hoisted_25 = { class: "bc-form-grid" };
const _hoisted_26 = { class: "bc-section-heading" };
const _hoisted_27 = { class: "bc-form-grid" };
const _hoisted_28 = { class: "bc-secret-actions" };
const _hoisted_29 = { class: "bc-actions" };
const _hoisted_30 = { key: 0 };

const {computed,onDeactivated,onMounted,reactive,ref,useId,watch} = await importShared('vue');


const _sfc_main = {
  __name: 'Config',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: 'BackupCenter' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
  show_switch: { type: Boolean, default: true },
},
  emits: ['save', 'close', 'switch', 'layout'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const host = usePluginHost(props, { onResume: loadSecretStatus });
const controlId = useId();
const activeMain = ref('overview');
const activeSub = ref('overview');
const mainTabs = [
  { key: 'overview', group: '概览', title: '运行总览', icon: 'mdi-view-dashboard-outline' },
  { key: 'settings', group: '策略配置', title: '备份策略', icon: 'mdi-tune-variant' },
];
const subTabs = {
  overview: [{ key: 'overview', title: '运行总览' }],
  settings: [{ key: 'basic', title: '基础设置' }, { key: 'advanced', title: '高级选项' }],
};
const currentSubs = computed(() => subTabs[activeMain.value]);
const scopeGroups = [
  { title: '配置', items: [['mp_settings', 'MoviePilot 设置'], ['app_env', '环境变量（app.env）'], ['plugin_settings', '插件设置'], ['cookies', '登录 Cookie']] },
  { title: '数据', items: [['plugin_data', '插件保存的数据（PluginData）'], ['plugin_files', '插件文件和缓存']] },
];
const defaultScope = { mp_settings: false, plugin_settings: true, plugin_data: true, plugin_files: true, app_env: false, cookies: false };

function persistedFields(value = {}) {
  let cron = value.auto_backup_cron || '0 3 * * 6';
  if (!value.auto_backup_cron && /^([01]\d|2[0-3]):[0-5]\d$/.test(value.auto_backup_time || '')) {
    const [hour, minute] = value.auto_backup_time.split(':');
    cron = `${Number(minute)} ${Number(hour)} * * 6`;
  }
  return {
    enabled: Boolean(value.enabled ?? true), auto_backup_enabled: Boolean(value.auto_backup_enabled),
    auto_backup_cron: cron, retention_count: Number(value.retention_count ?? 5),
    auto_backup_scope: Object.fromEntries(Object.entries(defaultScope).map(([key, fallback]) => [key, Boolean(value.auto_backup_scope?.[key] ?? fallback)])),
  }
}

const form = reactive(persistedFields());
const baseline = ref('');
const isDirty = computed(() => JSON.stringify(form) !== baseline.value);
const autoScopeCount = computed(() => Object.values(form.auto_backup_scope).filter(Boolean).length);
const scheduleText = computed(() => form.auto_backup_cron === '0 3 * * 6' ? '每周六 03:00' : form.auto_backup_cron || '默认每周六 03:00');
const autoEnabled = computed(() => form.enabled && form.auto_backup_enabled);
const secretConfigured = ref(false);
const secret = reactive({ password: '', repeat: '', visible: false });
const secretLoading = ref(false);
const statusLoading = ref(false);
const runLoading = ref(false);
const feedback = reactive({ show: false, message: '', color: 'success' });
let statusRevision = 0;
let draftPluginId;

watch([() => host.pluginId, () => props.initialConfig], ([pluginId, value]) => {
  const incoming = persistedFields(value || {});
  if (draftPluginId !== pluginId || !isDirty.value) Object.assign(form, incoming);
  if (draftPluginId !== pluginId) secretConfigured.value = Boolean(value?.encryption_configured);
  baseline.value = JSON.stringify(incoming);
  draftPluginId = pluginId;
}, { immediate: true, deep: true });

const runOnceDisabledReason = computed(() => {
  if (runLoading.value) return '自动备份正在运行'
  if (isDirty.value) return '请先保存配置'
  if (!form.enabled) return '请先启用插件并保存配置'
  if (!autoScopeCount.value) return '周期备份范围至少选择一项'
  return ''
});
const steps = computed(() => [
  ['01', '定时触发', scheduleText.value], ['02', '收集范围', `已选 ${autoScopeCount.value} 项`],
  ['03', '打包加密', secretConfigured.value ? 'AES-256-GCM' : '普通 ZIP'], ['04', '轮换归档', `保留 ${form.retention_count} 份`],
]);
const modules = computed(() => [
  { key: 'basic', icon: 'mdi-calendar-clock-outline', title: '自动备份策略', active: autoEnabled.value,
    status: autoEnabled.value ? '已启用' : '未启用', summary: `${scheduleText.value} · 保留 ${form.retention_count} 份自动备份`, link: '基础设置' },
  { key: 'advanced', icon: 'mdi-shield-key-outline', title: '加密口令保护', active: secretConfigured.value,
    status: secretConfigured.value ? '已加密' : '未加密', summary: secretConfigured.value ? '新备份使用 AES-256-GCM 加密。' : '新备份保存为普通 ZIP。', link: '高级选项' },
]);

function selectMain(key, sub = subTabs[key][0].key) {
  activeMain.value = key;
  activeSub.value = sub;
}
function notify(message, color = 'success') {
  Object.assign(feedback, { show: true, color, message });
}
async function loadSecretStatus() {
  if (!host.active) return
  const owner = host.capture();
  const revision = ++statusRevision;
  const current = () => owner.current() && revision === statusRevision;
  statusLoading.value = true;
  try {
    const result = await getPluginApi(owner.api, owner.pluginId, 'encryption/status');
    if (current()) secretConfigured.value = Boolean(result?.configured);
  } catch (error) {
    if (current() && !isRequestCancellation(error)) notify(error.message || '口令状态读取失败', 'error');
  } finally {
    if (current()) statusLoading.value = false;
  }
}
async function submitSecret(action) {
  if (!host.active || secretLoading.value) return
  const owner = host.capture();
  if (action === 'set') {
    if (secret.password.length < 4) return notify('备份口令至少需要 4 个字符', 'warning')
    if (secret.password !== secret.repeat) return notify('两次输入的备份口令不一致', 'warning')
  }
  secretLoading.value = true;
  try {
    if (action === 'clear' && !await host.confirm('清除已保存的备份口令？新备份将不再加密，旧加密包仍需原口令。',
      message => typeof window !== 'undefined' && window.confirm(message))) return
    if (!owner.current()) return
    const payload = action === 'set' ? { action, password: secret.password } : { action };
    const result = await postPluginApi(owner.api, owner.pluginId, 'encryption/secret', payload);
    if (!owner.current()) return
    statusRevision++;
    statusLoading.value = false;
    secretConfigured.value = Boolean(result?.configured);
    Object.assign(secret, { password: '', repeat: '', visible: false });
    notify(action === 'set' ? '备份口令已密文保存' : '备份口令已清除');
  } catch (error) {
    if (owner.current() && !isRequestCancellation(error)) notify(error.message || '口令操作失败', 'error');
  } finally {
    if (owner.current()) secretLoading.value = false;
  }
}
async function runAutomaticBackup() {
  if (!host.active || runOnceDisabledReason.value) return
  const owner = host.capture();
  runLoading.value = true;
  try {
    const result = await postPluginApi(owner.api, owner.pluginId, 'run');
    if (owner.current()) notify(`已完成：${result?.backup?.display_name || result?.backup?.backup_id || '自动备份'}`);
  } catch (error) {
    if (owner.current() && !isRequestCancellation(error)) notify(error.message || '自动备份失败', 'error');
  } finally {
    if (owner.current()) runLoading.value = false;
  }
}
function save() {
  if (!autoScopeCount.value) return notify('周期备份范围至少选择一项', 'warning')
  if (!Number.isInteger(Number(form.retention_count)) || form.retention_count < 1 || form.retention_count > 200) {
    return notify('保留数量应为 1 至 200 之间的整数', 'warning')
  }
  const config = persistedFields(form);
  Object.assign(form, config);
  emit('save', persistedFields(config));
}
function resetTransient() {
  Object.assign(secret, { password: '', repeat: '', visible: false });
  secretLoading.value = statusLoading.value = runLoading.value = feedback.show = false;
}
watch([() => host.sdk, () => host.api, () => host.pluginId], () => {
  resetTransient();
  secretConfigured.value = false;
  void loadSecretStatus();
}, { flush: 'sync' });
onMounted(() => {
  emit('layout', { maxWidth: '76rem' });
  void loadSecretStatus();
});
onDeactivated(resetTransient);

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VSwitch = _resolveComponent("VSwitch");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VToolbar = _resolveComponent("VToolbar");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VListItem = _resolveComponent("VListItem");
  const _component_VList = _resolveComponent("VList");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VMenu = _resolveComponent("VMenu");
  const _component_VCronField = _resolveComponent("VCronField");
  const _component_VTextField = _resolveComponent("VTextField");
  const _component_VCheckbox = _resolveComponent("VCheckbox");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("div", _hoisted_1, [
    _createElementVNode("div", _hoisted_2, [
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
          _cache[12] || (_cache[12] = _createElementVNode("div", { class: "bc-toolbar-title" }, "备份中心", -1)),
          _createVNode(_component_VSpacer),
          _createElementVNode("div", _hoisted_3, [
            _createElementVNode("div", _hoisted_4, [
              _createElementVNode("span", {
                id: `${_unref(controlId)}-enabled`
              }, "启用插件", 8, _hoisted_5),
              _createVNode(_component_VSwitch, {
                modelValue: form.enabled,
                "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((form.enabled) = $event)),
                "aria-labelledby": `${_unref(controlId)}-enabled`,
                color: "success",
                density: "compact",
                inset: "",
                "hide-details": ""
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
                  onClick: _cache[1] || (_cache[1] = $event => (emit('switch')))
                }))
              : _createCommentVNode("", true),
            _renderSlot(_ctx.$slots, "dialog-close", {}, undefined, true)
          ])
        ]),
        _: 3
      }),
      _createVNode(_component_VDivider),
      _createElementVNode("div", _hoisted_6, [
        _withDirectives(_createVNode(_component_VProgressLinear, {
          indeterminate: "",
          height: "2",
          "aria-label": "正在处理"
        }, null, 512), [
          [_vShow, secretLoading.value || runLoading.value || statusLoading.value]
        ])
      ]),
      _createElementVNode("div", _hoisted_7, [
        _createElementVNode("nav", _hoisted_8, [
          _createVNode(_component_VList, {
            density: "compact",
            nav: "",
            class: "bc-nav-list"
          }, {
            default: _withCtx(() => [
              (_openBlock(), _createElementBlock(_Fragment, null, _renderList(mainTabs, (item) => {
                return (_openBlock(), _createElementBlock(_Fragment, {
                  key: item.key
                }, [
                  _createElementVNode("div", _hoisted_9, _toDisplayString(item.group), 1),
                  _createVNode(_component_VListItem, {
                    class: "bc-nav-item",
                    active: activeMain.value === item.key,
                    "prepend-icon": item.icon,
                    title: item.title,
                    rounded: "lg",
                    onClick: $event => (selectMain(item.key))
                  }, null, 8, ["active", "prepend-icon", "title", "onClick"])
                ], 64))
              }), 64))
            ]),
            _: 1
          })
        ]),
        _createElementVNode("section", _hoisted_10, [
          (currentSubs.value.length > 1)
            ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                _createElementVNode("div", _hoisted_11, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(currentSubs.value, (sub) => {
                    return (_openBlock(), _createElementBlock("button", {
                      key: sub.key,
                      type: "button",
                      "aria-pressed": activeSub.value === sub.key,
                      onClick: $event => (activeSub.value = sub.key)
                    }, _toDisplayString(sub.title), 9, _hoisted_12))
                  }), 128))
                ]),
                _createVNode(_component_VDivider)
              ], 64))
            : _createCommentVNode("", true),
          _createElementVNode("div", _hoisted_13, [
            (activeMain.value === 'overview')
              ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                  _cache[13] || (_cache[13] = _createElementVNode("header", { class: "bc-heading" }, [
                    _createElementVNode("small", null, "运行概览"),
                    _createElementVNode("h2", null, "运行总览"),
                    _createElementVNode("p", null, "从定时触发到备份留存，核对每一步的策略。")
                  ], -1)),
                  _createElementVNode("ol", _hoisted_14, [
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(steps.value, ([number, title, summary]) => {
                      return (_openBlock(), _createElementBlock("li", { key: number }, [
                        _createElementVNode("small", null, _toDisplayString(number), 1),
                        _createElementVNode("strong", null, _toDisplayString(title), 1),
                        _createElementVNode("span", null, _toDisplayString(summary), 1)
                      ]))
                    }), 128))
                  ]),
                  _createElementVNode("div", _hoisted_15, [
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(modules.value, (item) => {
                      return (_openBlock(), _createElementBlock("article", {
                        key: item.key,
                        role: "button",
                        tabindex: "0",
                        "aria-label": item.title,
                        onClick: $event => (selectMain('settings', item.key)),
                        onKeydown: [
                          _withKeys(_withModifiers($event => (selectMain('settings', item.key)), ["prevent"]), ["enter"]),
                          _withKeys(_withModifiers($event => (selectMain('settings', item.key)), ["prevent"]), ["space"])
                        ]
                      }, [
                        _createElementVNode("div", _hoisted_17, [
                          _createVNode(_component_VIcon, {
                            icon: item.icon,
                            size: "20"
                          }, null, 8, ["icon"]),
                          _createElementVNode("h3", null, _toDisplayString(item.title), 1),
                          _createVNode(_component_VChip, {
                            size: "small",
                            variant: "tonal",
                            color: item.active ? 'success' : undefined
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(item.status), 1)
                            ]),
                            _: 2
                          }, 1032, ["color"])
                        ]),
                        _createElementVNode("p", null, _toDisplayString(item.summary), 1),
                        _createElementVNode("footer", null, [
                          _createTextVNode(_toDisplayString(item.link), 1),
                          _createVNode(_component_VIcon, {
                            icon: "mdi-arrow-right",
                            size: "16"
                          })
                        ])
                      ], 40, _hoisted_16))
                    }), 128))
                  ]),
                  _cache[14] || (_cache[14] = _createElementVNode("p", { class: "bc-boundary" }, "整库备份由 MoviePilot 主程序托管；手动备份在详情页创建。", -1))
                ], 64))
              : (activeSub.value === 'basic')
                ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
                    _createElementVNode("div", _hoisted_18, [
                      _cache[17] || (_cache[17] = _createElementVNode("h3", null, "基础设置", -1)),
                      _createVNode(_component_VMenu, null, {
                        activator: _withCtx(({ props: help }) => [
                          _createVNode(_component_VBtn, _mergeProps(help, {
                            icon: "mdi-help-circle-outline",
                            variant: "text",
                            size: "small",
                            title: "基础设置说明",
                            "aria-label": "基础设置说明"
                          }), null, 16)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VCard, {
                            class: "pa-3",
                            "max-width": "320"
                          }, {
                            default: _withCtx(() => [...(_cache[15] || (_cache[15] = [
                              _createTextVNode("运行一次只按已保存配置执行，不改变定时开关。轮换只清理最旧的自动备份；数据库整库备份由主程序管理。", -1)
                            ]))]),
                            _: 1
                          })
                        ]),
                        _: 1
                      }),
                      _createElementVNode("span", {
                        class: "bc-right",
                        title: runOnceDisabledReason.value || undefined
                      }, [
                        _createVNode(_component_VBtn, {
                          size: "small",
                          variant: "tonal",
                          color: "primary",
                          "prepend-icon": "mdi-play-outline",
                          disabled: !!runOnceDisabledReason.value,
                          loading: runLoading.value,
                          onClick: runAutomaticBackup
                        }, {
                          default: _withCtx(() => [...(_cache[16] || (_cache[16] = [
                            _createTextVNode("运行一次", -1)
                          ]))]),
                          _: 1
                        }, 8, ["disabled", "loading"])
                      ], 8, _hoisted_19)
                    ]),
                    _createElementVNode("div", _hoisted_20, [
                      _createElementVNode("div", _hoisted_21, [
                        _createElementVNode("span", {
                          id: `${_unref(controlId)}-auto`
                        }, "启用自动备份", 8, _hoisted_22),
                        _createVNode(_component_VSwitch, {
                          modelValue: form.auto_backup_enabled,
                          "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((form.auto_backup_enabled) = $event)),
                          "aria-labelledby": `${_unref(controlId)}-auto`,
                          density: "compact",
                          inset: "",
                          "hide-details": "",
                          color: "success"
                        }, null, 8, ["modelValue", "aria-labelledby"])
                      ])
                    ]),
                    _createElementVNode("div", _hoisted_23, [
                      _createVNode(_component_VCronField, {
                        modelValue: form.auto_backup_cron,
                        "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((form.auto_backup_cron) = $event)),
                        label: "运行周期",
                        placeholder: "0 3 * * 6",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": "",
                        disabled: !form.auto_backup_enabled
                      }, null, 8, ["modelValue", "disabled"]),
                      _createVNode(_component_VTextField, {
                        modelValue: form.retention_count,
                        "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((form.retention_count) = $event)),
                        modelModifiers: { number: true },
                        label: "保留数量",
                        suffix: "份",
                        type: "number",
                        min: "1",
                        max: "200",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": ""
                      }, null, 8, ["modelValue"])
                    ]),
                    _createElementVNode("div", _hoisted_24, [
                      _createElementVNode("h3", null, "周期备份范围 · 已选 " + _toDisplayString(autoScopeCount.value) + " 项", 1),
                      _createVNode(_component_VMenu, null, {
                        activator: _withCtx(({ props: help }) => [
                          _createVNode(_component_VBtn, _mergeProps(help, {
                            icon: "mdi-help-circle-outline",
                            variant: "text",
                            size: "small",
                            title: "范围说明",
                            "aria-label": "范围说明"
                          }), null, 16)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VCard, {
                            class: "pa-3",
                            "max-width": "320"
                          }, {
                            default: _withCtx(() => [...(_cache[18] || (_cache[18] = [
                              _createTextVNode("周期范围只影响自动备份。手动备份单独勾选；备份中心及其分身不在插件范围内。", -1)
                            ]))]),
                            _: 1
                          })
                        ]),
                        _: 1
                      })
                    ]),
                    _createElementVNode("div", _hoisted_25, [
                      (_openBlock(), _createElementBlock(_Fragment, null, _renderList(scopeGroups, (group) => {
                        return _createElementVNode("section", {
                          key: group.title,
                          class: "bc-scope-group"
                        }, [
                          _createElementVNode("h3", null, _toDisplayString(group.title), 1),
                          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(group.items, ([key, label]) => {
                            return (_openBlock(), _createBlock(_component_VCheckbox, {
                              key: key,
                              modelValue: form.auto_backup_scope[key],
                              "onUpdate:modelValue": $event => ((form.auto_backup_scope[key]) = $event),
                              label: label,
                              density: "compact",
                              "hide-details": ""
                            }, null, 8, ["modelValue", "onUpdate:modelValue", "label"]))
                          }), 128))
                        ])
                      }), 64))
                    ])
                  ], 64))
                : (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
                    _createElementVNode("div", _hoisted_26, [
                      _cache[20] || (_cache[20] = _createElementVNode("h3", null, "备份加密", -1)),
                      _cache[21] || (_cache[21] = _createElementVNode("small", null, "独立提交 · 即时生效", -1)),
                      _createVNode(_component_VMenu, null, {
                        activator: _withCtx(({ props: help }) => [
                          _createVNode(_component_VBtn, _mergeProps(help, {
                            icon: "mdi-help-circle-outline",
                            size: "small",
                            variant: "text",
                            title: "备份加密说明",
                            "aria-label": "备份加密说明"
                          }), null, 16)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VCard, {
                            class: "pa-3",
                            "max-width": "320"
                          }, {
                            default: _withCtx(() => [...(_cache[19] || (_cache[19] = [
                              _createTextVNode("最低 4 位，建议使用更长口令。不设置口令时生成普通 ZIP；口令单独密文保存，不进入普通配置。", -1)
                            ]))]),
                            _: 1
                          })
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VChip, {
                        class: "bc-right",
                        size: "small",
                        variant: "tonal",
                        color: secretConfigured.value ? 'success' : undefined
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode(_toDisplayString(secretConfigured.value ? '已设置' : '未设置'), 1)
                        ]),
                        _: 1
                      }, 8, ["color"])
                    ]),
                    _createElementVNode("div", _hoisted_27, [
                      _createVNode(_component_VTextField, {
                        modelValue: secret.password,
                        "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((secret.password) = $event)),
                        label: "备份口令",
                        type: secret.visible ? 'text' : 'password',
                        "append-inner-icon": secret.visible ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
                        autocomplete: "new-password",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": "",
                        "onClick:appendInner": _cache[6] || (_cache[6] = $event => (secret.visible = !secret.visible))
                      }, null, 8, ["modelValue", "type", "append-inner-icon"]),
                      _createVNode(_component_VTextField, {
                        modelValue: secret.repeat,
                        "onUpdate:modelValue": _cache[7] || (_cache[7] = $event => ((secret.repeat) = $event)),
                        label: "确认口令",
                        type: secret.visible ? 'text' : 'password',
                        autocomplete: "new-password",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": ""
                      }, null, 8, ["modelValue", "type"])
                    ]),
                    _createElementVNode("div", _hoisted_28, [
                      (secretConfigured.value)
                        ? (_openBlock(), _createBlock(_component_VBtn, {
                            key: 0,
                            color: "error",
                            variant: "text",
                            "prepend-icon": "mdi-key-remove",
                            disabled: secretLoading.value,
                            onClick: _cache[8] || (_cache[8] = $event => (submitSecret('clear')))
                          }, {
                            default: _withCtx(() => [...(_cache[22] || (_cache[22] = [
                              _createTextVNode("清除口令", -1)
                            ]))]),
                            _: 1
                          }, 8, ["disabled"]))
                        : _createCommentVNode("", true),
                      _createVNode(_component_VBtn, {
                        color: "primary",
                        variant: "tonal",
                        "prepend-icon": "mdi-key-change",
                        disabled: secretLoading.value,
                        onClick: _cache[9] || (_cache[9] = $event => (submitSecret('set')))
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode(_toDisplayString(secretConfigured.value ? '更新口令' : '设置口令'), 1)
                        ]),
                        _: 1
                      }, 8, ["disabled"])
                    ])
                  ], 64))
          ])
        ])
      ]),
      _createVNode(_component_VDivider),
      _createElementVNode("footer", _hoisted_29, [
        (isDirty.value)
          ? (_openBlock(), _createElementBlock("small", _hoisted_30, "有未保存的修改"))
          : _createCommentVNode("", true),
        _createVNode(_component_VSpacer),
        _createVNode(_component_VBtn, {
          variant: "text",
          onClick: _cache[10] || (_cache[10] = $event => (emit('close')))
        }, {
          default: _withCtx(() => [...(_cache[23] || (_cache[23] = [
            _createTextVNode("取消", -1)
          ]))]),
          _: 1
        }),
        _createVNode(_component_VBtn, {
          variant: "flat",
          color: "primary",
          "prepend-icon": "mdi-content-save-outline",
          onClick: save
        }, {
          default: _withCtx(() => [...(_cache[24] || (_cache[24] = [
            _createTextVNode("保存配置", -1)
          ]))]),
          _: 1
        })
      ])
    ]),
    _createVNode(_component_VSnackbar, {
      modelValue: feedback.show,
      "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((feedback.show) = $event)),
      color: feedback.color,
      timeout: "5000"
    }, {
      default: _withCtx(() => [
        _createTextVNode(_toDisplayString(feedback.message), 1)
      ]),
      _: 1
    }, 8, ["modelValue", "color"])
  ]))
}
}

};
const Config = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-30d7bc2c"]]);

export { Config as default };
