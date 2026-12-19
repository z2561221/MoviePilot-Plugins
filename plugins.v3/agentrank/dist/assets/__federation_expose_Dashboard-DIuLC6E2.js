import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc, i as isApiRequestCancellation, a as isPluginHostSDK, c as createHostEntry } from './hostEntry-B4H9nPDC.js';
import { u as useAgentRankState, R as RecommendationActions } from './RecommendationActions-B_ME6fxr.js';

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,unref:_unref,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createTextVNode:_createTextVNode,withCtx:_withCtx,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,normalizeClass:_normalizeClass} = await importShared('vue');


const _hoisted_1 = { class: "ar-dashboard__header" };
const _hoisted_2 = ["title"];
const _hoisted_3 = {
  class: "ar-dashboard__hero",
  "aria-label": "今日策展焦点"
};
const _hoisted_4 = { class: "ar-dashboard__hero-top" };
const _hoisted_5 = { class: "ar-dashboard__badges" };
const _hoisted_6 = { class: "ar-dashboard__badges" };
const _hoisted_7 = { class: "ar-dashboard__feature" };
const _hoisted_8 = { class: "ar-dashboard__poster" };
const _hoisted_9 = { class: "ar-dashboard__image-fallback ar-dashboard__poster-error" };
const _hoisted_10 = { class: "ar-dashboard__poster-rank" };
const _hoisted_11 = { class: "ar-dashboard__hero-body" };
const _hoisted_12 = { class: "ar-dashboard__meta" };
const _hoisted_13 = { class: "ar-dashboard__curator" };
const _hoisted_14 = { class: "ar-dashboard__curator-copy" };
const _hoisted_15 = { class: "ar-dashboard__copy text-caption" };
const _hoisted_16 = { class: "ar-dashboard__copy text-caption" };
const _hoisted_17 = { class: "ar-dashboard__controls" };
const _hoisted_18 = { class: "ar-dashboard__badges" };
const _hoisted_19 = {
  class: "ar-dashboard__rail",
  role: "group",
  "aria-label": "速切策展胶片"
};
const _hoisted_20 = ["aria-pressed", "aria-label", "onClick"];
const _hoisted_21 = { class: "ar-dashboard__film-top" };
const {computed,onBeforeUnmount,onMounted,ref,watch} = await importShared('vue');


const _sfc_main$1 = {
  __name: 'Dashboard',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  config: { type: Object, default: () => ({}) },
  allowRefresh: { type: Boolean, default: true },
  nativeSubscribe: { type: Function, default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
},
  setup(__props) {

const props = __props;
const state = useAgentRankState(props.api, props.pluginId, { boardOnly: true });
const snackbar = ref({ show: false, message: '', color: 'success' });
let runProgressTimer = null;
let disposed = false;

const topItems = computed(() => (state.board?.value?.recommendations || []).slice(0, 5));
const selectedIndex = ref(0);
const selectedItem = computed(() => topItems.value[selectedIndex.value] || null);
const heroImage = computed(() => selectedItem.value?.backdrop_path || selectedItem.value?.poster_path || '');
const agentName = computed(() => state.agentDisplayName?.value || '克里斯蒂娜');
watch(() => topItems.value.length, length => {
  selectedIndex.value = Math.max(0, Math.min(selectedIndex.value, length - 1));
}, { flush: 'sync' });
watch(() => state.selectedProfileId?.value, () => { selectedIndex.value = 0; }, { flush: 'sync' });
function selectItem(index) {
  selectedIndex.value = Math.max(0, Math.min(index, topItems.value.length - 1));
}
function itemStatus(item) {
  if (item.in_library) return '已入库'
  if (item.in_library == null) return '库状态未知'
  if (item.subscribed) return '已订阅'
  return item.watch_status === 'partial' ? '部分观看' : '未观看'
}
const fullBoardHref = computed(() => {
  const targetId = String(
    props.pluginId || props.config?.id || props.sourcePluginId || '',
  ).trim();
  return targetId ? `#/plugin-app/${encodeURIComponent(targetId)}/main` : '#'
});
const status = computed(() => state.isRunning.value ? 'running' : (state.board.value?.status || 'idle'));
const generatedAt = computed(() => state.board.value?.generated_at || '');
const statusMeta = computed(() => ({
  idle: { text: '待生成', color: 'default' },
  running: { text: '运行中', color: 'primary' },
  success: { text: '已完成', color: 'success' },
  sample_insufficient: { text: '样本不足', color: 'warning' },
  candidate_insufficient: { text: '候选不足', color: 'warning' },
  recommendation_incomplete: { text: '榜单不足', color: 'warning' },
  recommendation_degraded: { text: '降级榜单', color: 'warning' },
  agent_failed: { text: 'Agent失败', color: 'error' },
  validation_failed: { text: '校验失败', color: 'error' },
  profile_agent_failed: { text: '画像生成失败', color: 'error' },
  profile_validation_failed: { text: '画像校验失败', color: 'error' },
  candidate_failed: { text: '候选采集失败', color: 'error' },
  candidate_filter_failed: { text: '候选过滤失败', color: 'error' },
  candidate_snapshot_failed: { text: '候选快照失败', color: 'error' },
  ranking_agent_failed: { text: '排序生成失败', color: 'error' },
  ranking_validation_failed: { text: '排序校验失败', color: 'error' },
  ranking_save_failed: { text: '榜单保存失败', color: 'error' },
  runtime_exception: { text: '运行异常', color: 'error' },
  subscription_partial_failed: { text: '部分订阅失败', color: 'warning' },
}[status.value] || { text: '运行异常', color: 'error' }));

function formatTime(value) {
  if (!value) return '尚未生成'
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '时间未知' : date.toLocaleString()
}

async function initialize() {
  try {
    await state.loadOptions();
    if (disposed) return
    if (props.config?.default_profile_id && state.identities.value.some(identity => identity.profile_id === props.config.default_profile_id)) {
      state.selectedProfileId.value = props.config.default_profile_id;
    }
    if (state.selectedProfileId.value) {
      await Promise.all([state.loadProfileData(), state.loadRunProgress()]);
      scheduleRunProgressPoll(1000, true);
    }
  } catch (_) { /* 卡片内显示共享错误 */ }
}

async function refreshBoard() {
  try {
    await state.refresh();
    scheduleRunProgressPoll(250);
  } catch (_) { /* 卡片内显示共享错误 */ }
}

function fitScoreText(item) {
  const rawScore = item?.fit_score;
  if (rawScore === null || rawScore === undefined || rawScore === '') return '—'
  const score = Number(rawScore);
  return Number.isFinite(score) && score >= 0 && score <= 100 ? `${Math.round(score)}分` : '—'
}

function stopRunProgressPoll() {
  if (runProgressTimer) window.clearTimeout(runProgressTimer);
  runProgressTimer = null;
}

function scheduleRunProgressPoll(delay = 1000, force = false) {
  stopRunProgressPoll();
  if (disposed || !state.selectedProfileId.value || (!force && !state.runProgress.value?.active)) return
  runProgressTimer = window.setTimeout(pollRunProgress, delay);
}

async function pollRunProgress() {
  stopRunProgressPoll();
  if (disposed) return
  const profileId = state.selectedProfileId.value;
  const wasActive = Boolean(state.runProgress.value?.active);
  try {
    const progress = await state.loadRunProgress(profileId);
    if (disposed) return
    if (wasActive && !progress?.active && state.selectedProfileId.value === profileId) {
      await state.loadProfileData(profileId, { force: true });
    }
  } catch (_) {
    scheduleRunProgressPoll(2000, true);
    return
  }
  scheduleRunProgressPoll();
}

async function runItemAction(action, successMessage) {
  try {
    const result = await action();
    snackbar.value = { show: true, message: result?.message || successMessage, color: 'success' };
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '操作失败', color: 'error' };
  }
}

async function openFullBoard() {
  const sdk = props.hostSdk;
  if (isPluginHostSDK(sdk) && sdk.supports('navigation') && typeof sdk.navigation?.push === 'function') {
    try {
      const result = await sdk.navigation.push({ path: fullBoardHref.value.slice(1) });
      if (disposed) return
      if (result?.success === false && !isApiRequestCancellation(result)) {
        snackbar.value = { show: true, message: result.message || '无法打开完整榜单', color: 'error' };
      }
    } catch (error) {
      if (!disposed && !isApiRequestCancellation(error)) snackbar.value = { show: true, message: error.message || '无法打开完整榜单', color: 'error' };
    }
    return
  }
  window.location.hash = fullBoardHref.value.slice(1);
}

onMounted(initialize);
onBeforeUnmount(() => {
  disposed = true;
  stopRunProgressPoll();
});

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VSkeletonLoader = _resolveComponent("VSkeletonLoader");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VEmptyState = _resolveComponent("VEmptyState");
  const _component_VImg = _resolveComponent("VImg");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VAvatar = _resolveComponent("VAvatar");
  const _component_VCardText = _resolveComponent("VCardText");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VSnackbar = _resolveComponent("VSnackbar");
  const _component_VCard = _resolveComponent("VCard");

  return (_openBlock(), _createBlock(_component_VCard, {
    variant: "flat",
    class: "ar-dashboard"
  }, {
    default: _withCtx(() => [
      _createElementVNode("header", _hoisted_1, [
        _createVNode(_component_VIcon, {
          icon: "mdi-brain",
          size: "22",
          color: "primary"
        }),
        _cache[6] || (_cache[6] = _createElementVNode("strong", { class: "ar-dashboard__heading" }, "Agent榜单中心 · 今日策展", -1)),
        _createElementVNode("time", {
          class: "ar-dashboard__time",
          title: formatTime(generatedAt.value)
        }, _toDisplayString(formatTime(generatedAt.value)), 9, _hoisted_2),
        _createVNode(_component_VBtn, {
          icon: "mdi-refresh",
          variant: "text",
          size: "40",
          class: "ar-dashboard__icon-btn",
          disabled: !__props.allowRefresh || _unref(state).isRunning.value,
          loading: _unref(state).loading.action === 'refresh' || _unref(state).loading.data,
          "aria-label": "刷新仪表板",
          onClick: refreshBoard
        }, null, 8, ["disabled", "loading"])
      ]),
      _createVNode(_component_VDivider),
      _createVNode(_component_VCardText, { class: "ar-dashboard__content" }, {
        default: _withCtx(() => [
          (_unref(state).loading.data && !topItems.value.length)
            ? (_openBlock(), _createBlock(_component_VSkeletonLoader, {
                key: 0,
                type: "image, list-item-two-line"
              }))
            : _createCommentVNode("", true),
          (_unref(state).error.value)
            ? (_openBlock(), _createBlock(_component_VAlert, {
                key: 1,
                type: "error",
                variant: "tonal",
                density: "compact"
              }, {
                default: _withCtx(() => [
                  _createTextVNode(_toDisplayString(_unref(state).error.value.message), 1)
                ]),
                _: 1
              }))
            : _createCommentVNode("", true),
          (!_unref(state).loading.data && !topItems.value.length)
            ? (_openBlock(), _createBlock(_component_VEmptyState, {
                key: 2,
                icon: "mdi-format-list-numbered",
                title: "推荐榜单尚未生成",
                text: "打开完整榜单或点击刷新开始生成。"
              }))
            : _createCommentVNode("", true),
          (selectedItem.value)
            ? (_openBlock(), _createElementBlock(_Fragment, { key: 3 }, [
                _createElementVNode("section", _hoisted_3, [
                  (heroImage.value)
                    ? (_openBlock(), _createBlock(_component_VImg, {
                        key: heroImage.value,
                        src: heroImage.value,
                        alt: selectedItem.value.title + ' 剧照',
                        class: "ar-dashboard__backdrop",
                        width: "100%",
                        height: "100%",
                        cover: "",
                        position: "50% 22%"
                      }, {
                        error: _withCtx(() => [...(_cache[7] || (_cache[7] = [
                          _createElementVNode("div", { class: "ar-dashboard__image-fallback" }, null, -1)
                        ]))]),
                        _: 1
                      }, 8, ["src", "alt"]))
                    : _createCommentVNode("", true),
                  _cache[13] || (_cache[13] = _createElementVNode("div", {
                    class: "ar-dashboard__scrim",
                    "aria-hidden": "true"
                  }, null, -1)),
                  _createElementVNode("div", _hoisted_4, [
                    _createElementVNode("div", _hoisted_5, [
                      _createElementVNode("span", null, "第 " + _toDisplayString(String(selectedItem.value.rank || selectedIndex.value + 1).padStart(2, '0')) + " 名", 1),
                      _createVNode(_component_VChip, {
                        size: "x-small",
                        variant: "tonal",
                        class: "ar-dashboard__fit-score"
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode(_toDisplayString(fitScoreText(selectedItem.value)), 1)
                        ]),
                        _: 1
                      })
                    ]),
                    _createElementVNode("div", _hoisted_6, [
                      (selectedItem.value.in_library)
                        ? (_openBlock(), _createBlock(_component_VChip, {
                            key: 0,
                            class: "ar-dashboard__glass-chip",
                            size: "x-small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [...(_cache[8] || (_cache[8] = [
                              _createTextVNode("已入库", -1)
                            ]))]),
                            _: 1
                          }))
                        : _createCommentVNode("", true),
                      (selectedItem.value.in_library == null)
                        ? (_openBlock(), _createBlock(_component_VChip, {
                            key: 1,
                            class: "ar-dashboard__glass-chip",
                            size: "x-small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [...(_cache[9] || (_cache[9] = [
                              _createTextVNode("库状态未知", -1)
                            ]))]),
                            _: 1
                          }))
                        : _createCommentVNode("", true),
                      (selectedItem.value.subscribed)
                        ? (_openBlock(), _createBlock(_component_VChip, {
                            key: 2,
                            class: "ar-dashboard__glass-chip",
                            size: "x-small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [...(_cache[10] || (_cache[10] = [
                              _createTextVNode("已订阅", -1)
                            ]))]),
                            _: 1
                          }))
                        : _createCommentVNode("", true),
                      (selectedItem.value.watch_status === 'partial')
                        ? (_openBlock(), _createBlock(_component_VChip, {
                            key: 3,
                            class: "ar-dashboard__glass-chip",
                            size: "x-small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [...(_cache[11] || (_cache[11] = [
                              _createTextVNode("部分观看", -1)
                            ]))]),
                            _: 1
                          }))
                        : _createCommentVNode("", true),
                      (selectedItem.value.watch_status === 'unwatched')
                        ? (_openBlock(), _createBlock(_component_VChip, {
                            key: 4,
                            class: "ar-dashboard__glass-chip",
                            size: "x-small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [...(_cache[12] || (_cache[12] = [
                              _createTextVNode("未观看", -1)
                            ]))]),
                            _: 1
                          }))
                        : _createCommentVNode("", true)
                    ])
                  ]),
                  _createElementVNode("div", _hoisted_7, [
                    _createElementVNode("div", _hoisted_8, [
                      (selectedItem.value.poster_path)
                        ? (_openBlock(), _createBlock(_component_VImg, {
                            key: selectedItem.value.poster_path,
                            src: selectedItem.value.poster_path,
                            alt: selectedItem.value.title + ' 海报',
                            class: "ar-dashboard__poster-image",
                            width: "100%",
                            height: "100%",
                            cover: "",
                            position: "50% 22%"
                          }, {
                            error: _withCtx(() => [
                              _createElementVNode("div", _hoisted_9, [
                                _createVNode(_component_VIcon, {
                                  icon: "mdi-image-off-outline",
                                  size: "32"
                                })
                              ])
                            ]),
                            _: 1
                          }, 8, ["src", "alt"]))
                        : (_openBlock(), _createBlock(_component_VIcon, {
                            key: 1,
                            icon: "mdi-movie-open-outline",
                            size: "32"
                          })),
                      _createElementVNode("span", _hoisted_10, "#" + _toDisplayString(String(selectedItem.value.rank || selectedIndex.value + 1).padStart(2, '0')), 1)
                    ]),
                    _createElementVNode("div", _hoisted_11, [
                      _createElementVNode("h2", null, _toDisplayString(selectedItem.value.title), 1),
                      _createElementVNode("div", _hoisted_12, _toDisplayString(selectedItem.value.year || '年份未知') + " · " + _toDisplayString(({ movie: '电影', tv: '剧集', anime: '动漫' })[selectedItem.value.media_type] || '其他类型'), 1),
                      _createElementVNode("div", _hoisted_13, [
                        _createVNode(_component_VAvatar, {
                          size: "28",
                          color: "primary",
                          variant: "flat"
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VIcon, {
                              icon: "mdi-brain",
                              size: "16"
                            })
                          ]),
                          _: 1
                        }),
                        _createElementVNode("div", _hoisted_14, [
                          _createElementVNode("strong", null, _toDisplayString(agentName.value) + " · 策展评语", 1),
                          _createElementVNode("div", _hoisted_15, "推荐：" + _toDisplayString(selectedItem.value.reason || selectedItem.value.summary), 1),
                          _createElementVNode("div", _hoisted_16, "简介：" + _toDisplayString(selectedItem.value.summary), 1)
                        ])
                      ])
                    ])
                  ]),
                  _createElementVNode("div", _hoisted_17, [
                    _createElementVNode("div", _hoisted_18, [
                      (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(selectedItem.value.match_tags || [], (tag) => {
                        return (_openBlock(), _createBlock(_component_VChip, {
                          class: "ar-dashboard__glass-chip",
                          key: tag,
                          size: "x-small",
                          variant: "tonal"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(tag), 1)
                          ]),
                          _: 2
                        }, 1024))
                      }), 128))
                    ]),
                    _createVNode(RecommendationActions, {
                      item: selectedItem.value,
                      "loading-action": _unref(state).loading.action,
                      "native-subscribe": __props.nativeSubscribe,
                      onLike: _cache[0] || (_cache[0] = candidateId => runItemAction(() => _unref(state).reactToRecommendation('like', candidateId), '已记录点赞')),
                      onDislike: _cache[1] || (_cache[1] = candidateId => runItemAction(() => _unref(state).reactToRecommendation('dislike', candidateId), '已记录点踩')),
                      onSubscribe: _cache[2] || (_cache[2] = candidateId => runItemAction(() => _unref(state).subscribe(candidateId), '订阅操作已完成')),
                      onNativeSubscribeOpened: _cache[3] || (_cache[3] = candidateId => runItemAction(() => _unref(state).recordNativeDrawerOpened(candidateId), '已打开订阅设置')),
                      onArchive: _cache[4] || (_cache[4] = candidateId => runItemAction(() => _unref(state).archive(candidateId), '已忽略推荐'))
                    }, null, 8, ["item", "loading-action", "native-subscribe"])
                  ])
                ]),
                _createElementVNode("div", _hoisted_19, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(topItems.value, (item, index) => {
                    return (_openBlock(), _createElementBlock("button", {
                      key: item.candidate_id,
                      type: "button",
                      class: _normalizeClass(["ar-dashboard__film", { 'ar-dashboard__film--selected': selectedIndex.value === index }]),
                      "aria-pressed": selectedIndex.value === index,
                      "aria-label": '第 ' + (index + 1) + ' 名 ' + item.title + '，' + fitScoreText(item),
                      onClick: $event => (selectItem(index))
                    }, [
                      (item.backdrop_path || item.poster_path)
                        ? (_openBlock(), _createBlock(_component_VImg, {
                            key: 0,
                            src: item.backdrop_path || item.poster_path,
                            alt: item.title + ' 缩略图',
                            class: "ar-dashboard__film-image",
                            width: "100%",
                            height: "100%",
                            cover: "",
                            position: "50% 22%"
                          }, {
                            error: _withCtx(() => [...(_cache[14] || (_cache[14] = [
                              _createElementVNode("div", { class: "ar-dashboard__image-fallback" }, null, -1)
                            ]))]),
                            _: 1
                          }, 8, ["src", "alt"]))
                        : _createCommentVNode("", true),
                      _cache[15] || (_cache[15] = _createElementVNode("span", {
                        class: "ar-dashboard__film-scrim",
                        "aria-hidden": "true"
                      }, null, -1)),
                      _createElementVNode("span", _hoisted_21, [
                        _createElementVNode("span", null, _toDisplayString(String(index + 1).padStart(2, '0')), 1),
                        _createElementVNode("span", null, _toDisplayString(fitScoreText(item)), 1)
                      ]),
                      _createElementVNode("strong", null, _toDisplayString(item.title), 1),
                      _createElementVNode("small", null, _toDisplayString(itemStatus(item)), 1)
                    ], 10, _hoisted_20))
                  }), 128))
                ])
              ], 64))
            : _createCommentVNode("", true)
        ]),
        _: 1
      }),
      _createVNode(_component_VDivider),
      _createVNode(_component_VCardActions, { class: "ar-dashboard__footer" }, {
        default: _withCtx(() => [
          _createVNode(_component_VChip, {
            size: "small",
            variant: "tonal",
            color: statusMeta.value.color
          }, {
            default: _withCtx(() => [
              _createTextVNode(_toDisplayString(statusMeta.value.text), 1)
            ]),
            _: 1
          }, 8, ["color"]),
          _createVNode(_component_VSpacer),
          _createVNode(_component_VBtn, {
            variant: "text",
            color: "primary",
            "prepend-icon": "mdi-open-in-new",
            onClick: openFullBoard
          }, {
            default: _withCtx(() => [...(_cache[16] || (_cache[16] = [
              _createTextVNode("完整榜单", -1)
            ]))]),
            _: 1
          })
        ]),
        _: 1
      }),
      _createVNode(_component_VSnackbar, {
        modelValue: snackbar.value.show,
        "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((snackbar.value.show) = $event)),
        color: snackbar.value.color,
        timeout: "4000"
      }, {
        default: _withCtx(() => [
          _createTextVNode(_toDisplayString(snackbar.value.message), 1)
        ]),
        _: 1
      }, 8, ["modelValue", "color"])
    ]),
    _: 1
  }))
}
}

};
const Component = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-b2fb6c54"]]);

const _sfc_main = createHostEntry(Component, { closeContainer: false });

export { _sfc_main as default };
