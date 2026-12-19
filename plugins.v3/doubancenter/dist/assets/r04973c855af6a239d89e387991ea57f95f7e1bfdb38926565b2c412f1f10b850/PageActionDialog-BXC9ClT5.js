import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc } from './host-DX-69wGq.js';

const {resolveComponent:_resolveComponent,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,withCtx:_withCtx,createVNode:_createVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,withModifiers:_withModifiers,withKeys:_withKeys,createElementVNode:_createElementVNode,Fragment:_Fragment,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "dc-keyword-label" };
const _hoisted_2 = ["value"];


const _sfc_main = {
  __name: 'PageActionDialog',
  props: {
  page: { type: Object, required: true },
},
  setup(__props) {



return (_ctx, _cache) => {
  const _component_VImg = _resolveComponent("VImg");
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VAvatar = _resolveComponent("VAvatar");
  const _component_VCardTitle = _resolveComponent("VCardTitle");
  const _component_VCardSubtitle = _resolveComponent("VCardSubtitle");
  const _component_VCardItem = _resolveComponent("VCardItem");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VCardText = _resolveComponent("VCardText");

  return (_openBlock(), _createElementBlock(_Fragment, null, [
    _createVNode(_component_VDialog, {
      "model-value": __props.page.showDialog,
      "max-width": "420",
      "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => (__props.page.showDialog = $event))
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, {
          rounded: "lg",
          class: "dc-action-dialog"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, { class: "dc-dialog-header" }, {
              prepend: _withCtx(() => [
                _createVNode(_component_VAvatar, {
                  size: "36",
                  rounded: "md",
                  class: "mr-2"
                }, {
                  default: _withCtx(() => [
                    (__props.page.dialogPoster())
                      ? (_openBlock(), _createBlock(_component_VImg, {
                          key: 0,
                          src: __props.page.dialogPoster()
                        }, null, 8, ["src"]))
                      : (_openBlock(), _createBlock(_component_VIcon, {
                          key: 1,
                          icon: "mdi-filmstrip"
                        }))
                  ]),
                  _: 1
                })
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, { class: "dc-dialog-title" }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(__props.page.dialogItem?.item?.title || ''), 1)
                  ]),
                  _: 1
                }),
                _createVNode(_component_VCardSubtitle, { class: "dc-dialog-subtitle" }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(__props.page.dialogItem?.rk ? __props.page.rankNameOf(__props.page.dialogItem.rk, __props.page.dialogItem.item) : ''), 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            (__props.page.dialogResolveError)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 0,
                  type: "warning",
                  variant: "tonal",
                  density: "compact",
                  class: "mx-3 mt-3",
                  text: __props.page.dialogResolveError
                }, null, 8, ["text"]))
              : _createCommentVNode("", true),
            _createVNode(_component_VCardActions, { class: "dc-dialog-actions" }, {
              default: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  variant: "flat",
                  color: "primary",
                  "prepend-icon": "mdi-plus-circle-outline",
                  class: "dc-dialog-action text-none",
                  disabled: __props.page.dialogResolving,
                  onClick: __props.page.doSubscribe
                }, {
                  default: _withCtx(() => [...(_cache[5] || (_cache[5] = [
                    _createTextVNode("订阅", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled", "onClick"]),
                _createVNode(_component_VBtn, {
                  variant: "tonal",
                  "prepend-icon": "mdi-movie-open-outline",
                  class: "dc-dialog-action dc-dialog-action--tmdb text-none",
                  loading: __props.page.dialogResolving,
                  disabled: __props.page.dialogResolving || !__props.page.tmdbIdOf(__props.page.dialogItem?.item),
                  onClick: __props.page.doOpenTmdb
                }, {
                  default: _withCtx(() => [...(_cache[6] || (_cache[6] = [
                    _createTextVNode("TMDB", -1)
                  ]))]),
                  _: 1
                }, 8, ["loading", "disabled", "onClick"]),
                _createVNode(_component_VBtn, {
                  href: __props.page.sourceButtonHref() || undefined,
                  target: "_blank",
                  rel: "noopener noreferrer",
                  variant: "tonal",
                  color: __props.page.sourceButtonColor(),
                  "prepend-icon": __props.page.sourceButtonIcon(),
                  disabled: !__props.page.sourceButtonUrl(),
                  class: "dc-dialog-action text-none",
                  onClick: __props.page.openSource
                }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(__props.page.sourceButtonLabel()), 1)
                  ]),
                  _: 1
                }, 8, ["href", "color", "prepend-icon", "disabled", "onClick"])
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["model-value"]),
    (__props.page.blacklistDialog !== undefined)
      ? (_openBlock(), _createBlock(_component_VDialog, {
          key: 0,
          "model-value": __props.page.blacklistDialog,
          "max-width": "420",
          "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => (__props.page.blacklistDialog = $event))
        }, {
          default: _withCtx(() => [
            _createVNode(_component_VCard, {
              rounded: "lg",
              class: "dc-blacklist-dialog"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, { class: "dc-blacklist-title" }, {
                  default: _withCtx(() => [...(_cache[7] || (_cache[7] = [
                    _createTextVNode("提词加黑名", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_VCardText, null, {
                  default: _withCtx(() => [
                    _createElementVNode("label", _hoisted_1, [
                      _cache[8] || (_cache[8] = _createTextVNode("黑名单关键词", -1)),
                      _createElementVNode("input", {
                        value: __props.page.blacklistKeyword,
                        class: "dc-keyword-input",
                        "aria-label": "黑名单关键词",
                        maxlength: "200",
                        onInput: _cache[1] || (_cache[1] = $event => (__props.page.blacklistKeyword = $event.target.value)),
                        onKeydown: _cache[2] || (_cache[2] = _withKeys(_withModifiers((...args) => (__props.page.confirmBlacklistObservation && __props.page.confirmBlacklistObservation(...args)), ["prevent"]), ["enter"]))
                      }, null, 40, _hoisted_2)
                    ])
                  ]),
                  _: 1
                }),
                _createVNode(_component_VCardActions, null, {
                  default: _withCtx(() => [
                    _createVNode(_component_VBtn, {
                      variant: "text",
                      size: "small",
                      onClick: _cache[3] || (_cache[3] = $event => (__props.page.blacklistDialog = false))
                    }, {
                      default: _withCtx(() => [...(_cache[9] || (_cache[9] = [
                        _createTextVNode("取消", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_VBtn, {
                      variant: "flat",
                      color: "warning",
                      size: "small",
                      disabled: !__props.page.canManage() || !__props.page.blacklistKeyword.trim() || !!__props.page.actionKey,
                      loading: __props.page.actionKey.startsWith('obs-blacklist:'),
                      onClick: __props.page.confirmBlacklistObservation
                    }, {
                      default: _withCtx(() => [...(_cache[10] || (_cache[10] = [
                        _createTextVNode("确认加黑名", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled", "loading", "onClick"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        }, 8, ["model-value"]))
      : _createCommentVNode("", true)
  ], 64))
}
}

};
const PageActionDialog = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-6050d463"]]);

export { PageActionDialog as P };
