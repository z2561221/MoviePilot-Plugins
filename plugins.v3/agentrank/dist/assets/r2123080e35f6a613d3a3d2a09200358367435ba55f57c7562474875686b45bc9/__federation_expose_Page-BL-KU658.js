import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc, i as isApiRequestCancellation, b as cleanTags, f as formatTime, d as statusMetaFor, m as mediaTypeLabel, e as fitScoreText, c as createHostEntry } from './hostEntry-By6LMxRc.js';
import { u as useAgentRankState, R as RecommendationActions } from './RecommendationActions-fBk2sumw.js';

const dimensionLabels = {
  type: '媒体类型', type_weight: '媒体类型', media_type: '媒体类型',
  theme: '题材风格', theme_weight: '题材风格', genre: '题材风格', tag: '题材风格',
  actor: '演员', director: '主创', region: '地区',
  year: '年代', year_weight: '年代', rating: '评分', rating_weight: '评分',
  heat: '热度', freshness: '新鲜感', similarity: '相似性', any: '偏好特征',
};

function evidenceDimension(value) {
  return dimensionLabels[String(value ?? '').trim().toLowerCase()] || '偏好特征'
}

function mediaValue(value, fallback) {
  const text = String(value ?? '').trim();
  return ({ tv: '剧集', movie: '电影', anime: '动漫' })[text.toLowerCase()] || text || fallback
}

function evidenceText(evidence, counter = evidence?.direction === 'counter') {
  const dimension = evidenceDimension(evidence?.dimension);
  const user = mediaValue(evidence?.user_value, '偏好未注明');
  const candidate = mediaValue(evidence?.candidate_value, '作品特征未注明');
  const same = user.toLowerCase() === candidate.toLowerCase();
  if (same) return `${dimension} · ${counter ? `你对「${candidate}」曾有弃看或负向记录` : `命中你常看的「${candidate}」偏好`}`
  return `${dimension} · 偏好「${user}」与本片「${candidate}」${counter ? '存在分歧' : '相符'}`
}

function supportText(raw) {
  if (!['number', 'string'].includes(typeof raw) || !String(raw).trim()) return '—'
  const value = Number(raw);
  return Number.isFinite(value) ? value + '%' : '—'
}

const {unref:_unref$8,resolveComponent:_resolveComponent$9,createVNode:_createVNode$9,createElementVNode:_createElementVNode$9,toDisplayString:_toDisplayString$9,createTextVNode:_createTextVNode$9,mergeProps:_mergeProps$2,withCtx:_withCtx$9,openBlock:_openBlock$9,createBlock:_createBlock$9,createCommentVNode:_createCommentVNode$9,createElementBlock:_createElementBlock$8,withModifiers:_withModifiers$2,renderList:_renderList$8,Fragment:_Fragment$8} = await importShared('vue');


const _hoisted_1$9 = { class: "ar-analysis__heading" };
const _hoisted_2$9 = { class: "ar-analysis__subtitle" };
const _hoisted_3$9 = {
  key: 0,
  class: "ar-analysis__state"
};
const _hoisted_4$9 = {
  key: 3,
  class: "ar-analysis__sections"
};
const _hoisted_5$7 = { class: "ar-analysis__evidence-overview" };
const _hoisted_6$7 = {
  class: "ar-analysis__support-note",
  role: "note"
};
const _hoisted_7$7 = { class: "ar-analysis__section-head" };
const _hoisted_8$7 = { class: "ar-analysis__section-copy" };
const _hoisted_9$7 = {
  key: 0,
  class: "ar-analysis__list"
};
const _hoisted_10$7 = ["onClick"];
const _hoisted_11$6 = { class: "ar-analysis__row-main" };
const _hoisted_12$6 = { class: "ar-analysis__row-meta" };
const _hoisted_13$6 = {
  key: 1,
  class: "ar-analysis__empty"
};
const _hoisted_14$6 = {
  key: 0,
  class: "ar-analysis__list"
};
const _hoisted_15$5 = ["onClick"];
const _hoisted_16$5 = { class: "ar-analysis__row-main" };
const _hoisted_17$5 = {
  key: 1,
  class: "ar-analysis__empty"
};
const _hoisted_18$4 = {
  key: 0,
  class: "ar-analysis__list"
};
const _hoisted_19$4 = ["onClick"];
const _hoisted_20$3 = { class: "ar-analysis__row-main" };
const _hoisted_21$3 = {
  key: 1,
  class: "ar-analysis__empty"
};
const _hoisted_22$2 = { class: "ar-analysis__provenance" };

const {computed: computed$8,watch: watch$4} = await importShared('vue');

const {useDisplay: useDisplay$3} = await importShared('vuetify');


const _sfc_main$a = {
  __name: 'AgentAnalysisDialog',
  props: {
  modelValue: { type: Boolean, default: false },
  state: { type: Object, required: true },
  item: { type: Object, default: null },
},
  emits: ['update:modelValue', 'comment'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const { smAndDown } = useDisplay$3();

const candidateId = computed$8(() => String(props.item?.candidate_id || ''));
const analysis = computed$8(() => {
  const value = props.state.currentAnalysis(candidateId.value);
  if (value?.analysis_id && value.analysis_id !== props.item?.analysis_id) return null
  return value
});
const support = computed$8(() => supportText(analysis.value?.support_percentage));
const operation = computed$8(() => props.state.operationState(`analysis:${candidateId.value}`));

const confidenceLabels = { high: '高置信', medium: '中置信', exploration: '探索推荐' };

function close() {
  emit('update:modelValue', false);
}

function dimensionText(values) {
  return (values || []).map(evidenceDimension).join('、') || '未记录'
}

function selectionText(value) {
  return ({ agent: 'Agent主选', safe_fallback: '安全补位', returning: '回归推荐' }[value] || '历史来源')
}

function requestComment(label, content) {
  emit('comment', { label, content: String(content || '').trim() });
}

async function load() {
  if (!props.modelValue || !candidateId.value || !props.item?.analysis_id) return
  try {
    await props.state.loadAnalysis(candidateId.value, props.item.analysis_id);
  } catch (_) {
    // 共享状态保存可见错误和重试动作。
  }
}

watch$4(
  () => [props.modelValue, candidateId.value, props.item?.analysis_id],
  ([open]) => { if (open) load(); },
  { immediate: true },
);

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent$9("VIcon");
  const _component_VSpacer = _resolveComponent$9("VSpacer");
  const _component_VChip = _resolveComponent$9("VChip");
  const _component_VTooltip = _resolveComponent$9("VTooltip");
  const _component_VBtn = _resolveComponent$9("VBtn");
  const _component_VToolbar = _resolveComponent$9("VToolbar");
  const _component_VDivider = _resolveComponent$9("VDivider");
  const _component_VProgressCircular = _resolveComponent$9("VProgressCircular");
  const _component_VAlert = _resolveComponent$9("VAlert");
  const _component_VEmptyState = _resolveComponent$9("VEmptyState");
  const _component_VCardText = _resolveComponent$9("VCardText");
  const _component_VCard = _resolveComponent$9("VCard");
  const _component_VDialog = _resolveComponent$9("VDialog");

  return (_openBlock$9(), _createBlock$9(_component_VDialog, {
    "model-value": __props.modelValue,
    fullscreen: _unref$8(smAndDown),
    "max-width": "780",
    scrollable: "",
    "onUpdate:modelValue": _cache[2] || (_cache[2] = value => emit('update:modelValue', value))
  }, {
    default: _withCtx$9(() => [
      _createVNode$9(_component_VCard, { class: "ar-analysis" }, {
        default: _withCtx$9(() => [
          _createVNode$9(_component_VToolbar, {
            density: "compact",
            class: "ar-analysis__toolbar"
          }, {
            default: _withCtx$9(() => [
              _createVNode$9(_component_VIcon, {
                icon: "mdi-text-box-search-outline",
                color: "primary",
                class: "ms-4 me-3"
              }),
              _createElementVNode$9("div", _hoisted_1$9, [
                _cache[3] || (_cache[3] = _createElementVNode$9("div", { class: "ar-analysis__title" }, "Agent分析", -1)),
                _createElementVNode$9("div", _hoisted_2$9, _toDisplayString$9(__props.item?.title || '当前推荐'), 1)
              ]),
              _createVNode$9(_component_VSpacer),
              (analysis.value)
                ? (_openBlock$9(), _createBlock$9(_component_VTooltip, {
                    key: 0,
                    location: "bottom",
                    text: "正向贡献减去反向贡献后，占当前可用证据贡献的比例；不是绝对匹配概率。"
                  }, {
                    activator: _withCtx$9(({ props: tooltipProps }) => [
                      _createVNode$9(_component_VChip, _mergeProps$2(tooltipProps, {
                        size: "small",
                        color: "primary",
                        variant: "tonal",
                        class: "ar-analysis__support-chip me-1",
                        "aria-label": `净支持比例 ${support.value}`
                      }), {
                        default: _withCtx$9(() => [
                          _createTextVNode$9(" 净支持比例 " + _toDisplayString$9(support.value), 1)
                        ]),
                        _: 1
                      }, 16, ["aria-label"])
                    ]),
                    _: 1
                  }))
                : _createCommentVNode$9("", true),
              _createVNode$9(_component_VBtn, {
                icon: "mdi-close",
                variant: "text",
                "aria-label": "关闭 Agent 分析",
                onClick: close
              })
            ]),
            _: 1
          }),
          _createVNode$9(_component_VDivider),
          _createVNode$9(_component_VCardText, { class: "ar-analysis__body" }, {
            default: _withCtx$9(() => [
              (operation.value.loading)
                ? (_openBlock$9(), _createElementBlock$8("div", _hoisted_3$9, [
                    _createVNode$9(_component_VProgressCircular, {
                      indeterminate: "",
                      color: "primary"
                    })
                  ]))
                : (operation.value.error)
                  ? (_openBlock$9(), _createBlock$9(_component_VAlert, {
                      key: 1,
                      density: "compact",
                      type: "error",
                      variant: "tonal"
                    }, {
                      append: _withCtx$9(() => [
                        _createVNode$9(_component_VBtn, {
                          variant: "text",
                          size: "small",
                          onClick: load
                        }, {
                          default: _withCtx$9(() => [...(_cache[4] || (_cache[4] = [
                            _createTextVNode$9("重试", -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      default: _withCtx$9(() => [
                        _createTextVNode$9(_toDisplayString$9(operation.value.error.message) + " ", 1)
                      ]),
                      _: 1
                    }))
                  : (!analysis.value)
                    ? (_openBlock$9(), _createBlock$9(_component_VEmptyState, {
                        key: 2,
                        icon: "mdi-text-box-remove-outline",
                        title: "分析暂不可用"
                      }))
                    : (_openBlock$9(), _createElementBlock$8("div", _hoisted_4$9, [
                        _createElementVNode$9("div", _hoisted_5$7, [
                          _createElementVNode$9("div", null, [
                            _createElementVNode$9("strong", null, _toDisplayString$9(analysis.value.evidence_count || 0), 1),
                            _cache[5] || (_cache[5] = _createElementVNode$9("span", null, "证据数量", -1))
                          ]),
                          _createElementVNode$9("div", null, [
                            _createElementVNode$9("strong", null, _toDisplayString$9(analysis.value.evidence_dimension_count || 0), 1),
                            _cache[6] || (_cache[6] = _createElementVNode$9("span", null, "证据维度", -1))
                          ]),
                          _createElementVNode$9("div", null, [
                            _createElementVNode$9("strong", null, _toDisplayString$9(analysis.value.counter_evidence_count || 0), 1),
                            _cache[7] || (_cache[7] = _createElementVNode$9("span", null, "反证数量", -1))
                          ]),
                          _createElementVNode$9("div", null, [
                            _createElementVNode$9("strong", null, _toDisplayString$9(confidenceLabels[analysis.value.confidence_level] || '探索推荐'), 1),
                            _cache[8] || (_cache[8] = _createElementVNode$9("span", null, "置信等级", -1))
                          ])
                        ]),
                        _createElementVNode$9("div", _hoisted_6$7, [
                          _createVNode$9(_component_VIcon, {
                            class: "ar-analysis__info-icon",
                            icon: "mdi-information-outline",
                            size: "16"
                          }),
                          _cache[9] || (_cache[9] = _createElementVNode$9("span", null, "净支持比例是正向贡献减去反向贡献后，占当前可用证据贡献的比例；不是绝对匹配概率。", -1))
                        ]),
                        _createElementVNode$9("section", {
                          class: "ar-analysis__summary",
                          onClick: _cache[1] || (_cache[1] = $event => (requestComment('推荐判断', analysis.value.reason || analysis.value.summary)))
                        }, [
                          _createElementVNode$9("div", _hoisted_7$7, [
                            _createElementVNode$9("div", null, [
                              _cache[10] || (_cache[10] = _createElementVNode$9("div", { class: "ar-analysis__section-title" }, "推荐判断", -1)),
                              _createElementVNode$9("div", _hoisted_8$7, _toDisplayString$9(analysis.value.reason || analysis.value.summary), 1)
                            ]),
                            _createVNode$9(_component_VTooltip, { text: "评论这条判断" }, {
                              activator: _withCtx$9(({ props: tooltipProps }) => [
                                _createVNode$9(_component_VBtn, _mergeProps$2(tooltipProps, {
                                  icon: "mdi-comment-edit-outline",
                                  variant: "text",
                                  "aria-label": "评论推荐判断",
                                  onClick: _cache[0] || (_cache[0] = _withModifiers$2($event => (requestComment('推荐判断', analysis.value.reason || analysis.value.summary)), ["stop"]))
                                }), null, 16)
                              ]),
                              _: 1
                            })
                          ])
                        ]),
                        _createElementVNode$9("section", null, [
                          _cache[11] || (_cache[11] = _createElementVNode$9("div", { class: "ar-analysis__section-title" }, "匹配证据", -1)),
                          (analysis.value.positive_evidence?.length)
                            ? (_openBlock$9(), _createElementBlock$8("div", _hoisted_9$7, [
                                (_openBlock$9(true), _createElementBlock$8(_Fragment$8, null, _renderList$8(analysis.value.positive_evidence, (evidence, index) => {
                                  return (_openBlock$9(), _createElementBlock$8("div", {
                                    key: `positive-${index}`,
                                    class: "ar-analysis__row",
                                    onClick: $event => (requestComment(`匹配证据 ${index + 1}`, _unref$8(evidenceText)(evidence)))
                                  }, [
                                    _createVNode$9(_component_VIcon, {
                                      icon: "mdi-check-circle-outline",
                                      color: "success",
                                      size: "20"
                                    }),
                                    _createElementVNode$9("div", _hoisted_11$6, [
                                      _createElementVNode$9("div", null, _toDisplayString$9(_unref$8(evidenceText)(evidence)), 1),
                                      _createElementVNode$9("div", _hoisted_12$6, "贡献 " + _toDisplayString$9(evidence?.contribution_units) + " · 证据 " + _toDisplayString$9(evidence?.user_refs?.length || 0) + " 项", 1)
                                    ]),
                                    _createVNode$9(_component_VTooltip, { text: "评论这条证据" }, {
                                      activator: _withCtx$9(({ props: tooltipProps }) => [
                                        _createVNode$9(_component_VBtn, _mergeProps$2({ ref_for: true }, tooltipProps, {
                                          icon: "mdi-comment-edit-outline",
                                          variant: "text",
                                          size: "small",
                                          "aria-label": `评论匹配证据 ${index + 1}`,
                                          onClick: _withModifiers$2($event => (requestComment(`匹配证据 ${index + 1}`, _unref$8(evidenceText)(evidence))), ["stop"])
                                        }), null, 16, ["aria-label", "onClick"])
                                      ]),
                                      _: 2
                                    }, 1024)
                                  ], 8, _hoisted_10$7))
                                }), 128))
                              ]))
                            : (_openBlock$9(), _createElementBlock$8("div", _hoisted_13$6, "没有足够的正向具体证据。"))
                        ]),
                        _createElementVNode$9("section", null, [
                          _cache[12] || (_cache[12] = _createElementVNode$9("div", { class: "ar-analysis__section-title" }, "反向证据", -1)),
                          (analysis.value.counter_evidence?.length)
                            ? (_openBlock$9(), _createElementBlock$8("div", _hoisted_14$6, [
                                (_openBlock$9(true), _createElementBlock$8(_Fragment$8, null, _renderList$8(analysis.value.counter_evidence, (evidence, index) => {
                                  return (_openBlock$9(), _createElementBlock$8("div", {
                                    key: `counter-${index}`,
                                    class: "ar-analysis__row",
                                    onClick: $event => (requestComment(`反向证据 ${index + 1}`, _unref$8(evidenceText)(evidence, true)))
                                  }, [
                                    _createVNode$9(_component_VIcon, {
                                      icon: "mdi-alert-circle-outline",
                                      color: "warning",
                                      size: "20"
                                    }),
                                    _createElementVNode$9("div", _hoisted_16$5, _toDisplayString$9(_unref$8(evidenceText)(evidence, true)), 1),
                                    _createVNode$9(_component_VTooltip, { text: "评论这条证据" }, {
                                      activator: _withCtx$9(({ props: tooltipProps }) => [
                                        _createVNode$9(_component_VBtn, _mergeProps$2({ ref_for: true }, tooltipProps, {
                                          icon: "mdi-comment-edit-outline",
                                          variant: "text",
                                          size: "small",
                                          "aria-label": `评论反向证据 ${index + 1}`,
                                          onClick: _withModifiers$2($event => (requestComment(`反向证据 ${index + 1}`, _unref$8(evidenceText)(evidence, true))), ["stop"])
                                        }), null, 16, ["aria-label", "onClick"])
                                      ]),
                                      _: 2
                                    }, 1024)
                                  ], 8, _hoisted_15$5))
                                }), 128))
                              ]))
                            : (_openBlock$9(), _createElementBlock$8("div", _hoisted_17$5, "未发现需要特别提示的反向证据。"))
                        ]),
                        _createElementVNode$9("section", null, [
                          _cache[13] || (_cache[13] = _createElementVNode$9("div", { class: "ar-analysis__section-title" }, "不确定点", -1)),
                          (analysis.value.uncertainties?.length)
                            ? (_openBlock$9(), _createElementBlock$8("div", _hoisted_18$4, [
                                (_openBlock$9(true), _createElementBlock$8(_Fragment$8, null, _renderList$8(analysis.value.uncertainties, (uncertainty, index) => {
                                  return (_openBlock$9(), _createElementBlock$8("div", {
                                    key: `uncertainty-${index}`,
                                    class: "ar-analysis__row",
                                    onClick: $event => (requestComment(`不确定点 ${index + 1}`, uncertainty))
                                  }, [
                                    _createVNode$9(_component_VIcon, {
                                      icon: "mdi-help-circle-outline",
                                      color: "info",
                                      size: "20"
                                    }),
                                    _createElementVNode$9("div", _hoisted_20$3, _toDisplayString$9(uncertainty), 1),
                                    _createVNode$9(_component_VTooltip, { text: "评论这条判断" }, {
                                      activator: _withCtx$9(({ props: tooltipProps }) => [
                                        _createVNode$9(_component_VBtn, _mergeProps$2({ ref_for: true }, tooltipProps, {
                                          icon: "mdi-comment-edit-outline",
                                          variant: "text",
                                          size: "small",
                                          "aria-label": `评论不确定点 ${index + 1}`,
                                          onClick: _withModifiers$2($event => (requestComment(`不确定点 ${index + 1}`, uncertainty)), ["stop"])
                                        }), null, 16, ["aria-label", "onClick"])
                                      ]),
                                      _: 2
                                    }, 1024)
                                  ], 8, _hoisted_19$4))
                                }), 128))
                              ]))
                            : (_openBlock$9(), _createElementBlock$8("div", _hoisted_21$3, "当前没有额外不确定点。"))
                        ]),
                        _createElementVNode$9("div", _hoisted_22$2, [
                          _createElementVNode$9("span", null, "选择来源：" + _toDisplayString$9(selectionText(analysis.value.selection_source)), 1),
                          _createElementVNode$9("span", null, "正向维度：" + _toDisplayString$9(dimensionText(analysis.value.positive_dimensions)), 1),
                          _createElementVNode$9("span", null, "反向维度：" + _toDisplayString$9(dimensionText(analysis.value.counter_dimensions)), 1),
                          _createElementVNode$9("span", null, "数据来源：" + _toDisplayString$9((analysis.value.data_sources || []).join('、') || '未记录'), 1),
                          _createElementVNode$9("span", null, "策略：" + _toDisplayString$9(analysis.value.policy_version), 1),
                          _createElementVNode$9("span", null, "记忆版本：" + _toDisplayString$9(analysis.value.memory_revision), 1)
                        ])
                      ]))
            ]),
            _: 1
          })
        ]),
        _: 1
      })
    ]),
    _: 1
  }, 8, ["model-value", "fullscreen"]))
}
}

};
const AgentAnalysisDialog = /*#__PURE__*/_export_sfc(_sfc_main$a, [['__scopeId',"data-v-9a191277"]]);

const {unref:_unref$7,resolveComponent:_resolveComponent$8,createVNode:_createVNode$8,withCtx:_withCtx$8,toDisplayString:_toDisplayString$8,createElementVNode:_createElementVNode$8,openBlock:_openBlock$8,createBlock:_createBlock$8,createCommentVNode:_createCommentVNode$8,createTextVNode:_createTextVNode$8,createElementBlock:_createElementBlock$7,renderList:_renderList$7,Fragment:_Fragment$7,normalizeClass:_normalizeClass$5,withModifiers:_withModifiers$1,withKeys:_withKeys$2} = await importShared('vue');


const _hoisted_1$8 = { class: "ar-chat__heading" };
const _hoisted_2$8 = { class: "ar-chat__title" };
const _hoisted_3$8 = { class: "ar-chat__subtitle" };
const _hoisted_4$8 = {
  key: 1,
  class: "ar-chat__empty"
};
const _hoisted_5$6 = { class: "ar-chat__content" };
const _hoisted_6$6 = { class: "ar-chat__meta" };
const _hoisted_7$6 = { key: 0 };
const _hoisted_8$6 = { key: 1 };
const _hoisted_9$6 = { key: 2 };
const _hoisted_10$6 = {
  key: 0,
  class: "ar-chat__failure"
};
const _hoisted_11$5 = {
  key: 2,
  class: "ar-chat__commands"
};
const _hoisted_12$5 = { class: "ar-chat__command-main" };
const _hoisted_13$5 = { class: "ar-chat__command-actions" };
const _hoisted_14$5 = { class: "ar-chat__composer" };
const {computed: computed$7,nextTick: nextTick$2,onBeforeUnmount: onBeforeUnmount$3,ref: ref$5,watch: watch$3} = await importShared('vue');

const {useDisplay: useDisplay$2} = await importShared('vuetify');



const _sfc_main$9 = {
  __name: 'CriticChatDialog',
  props: {
  modelValue: { type: Boolean, default: false },
  state: { type: Object, required: true },
  initialMessage: { type: String, default: '' },
},
  emits: ['update:modelValue', 'pending-change'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const { smAndDown } = useDisplay$2();
const draft = ref$5('');
const localError = ref$5('');
const messageList = ref$5(null);
let pollTimer = null;
let session = 0;
let pollRevision = 0;

function captureSession() {
  const revision = session;
  return () => props.modelValue && revision === session
}

const messages = computed$7(() => props.state.conversation.value?.messages || []);
const commands = computed$7(() => props.state.conversation.value?.commands || []);
const pendingCommands = computed$7(() => commands.value.filter(item => item.status === 'pending_confirmation'));
const conversationOperation = computed$7(() => props.state.operationState('conversation'));
const sendOperation = computed$7(() => props.state.operationState('conversation:send'));
const agentName = computed$7(() => props.state.agentDisplayName?.value || '克里斯蒂娜');
const canSend = computed$7(() => draft.value.trim().length > 0 && !sendOperation.value.loading);
const hasPendingMessages = computed$7(() => messages.value.some(item => ['queued', 'processing'].includes(item.status)));

function stopPolling() {
  pollRevision += 1;
  if (pollTimer !== null) clearTimeout(pollTimer);
  pollTimer = null;
}

function startPolling(delay = 500) {
  stopPolling();
  if (!hasPendingMessages.value || !props.modelValue) return
  const revision = pollRevision;
  pollTimer = setTimeout(async () => {
    if (revision !== pollRevision || !props.modelValue) return
    pollTimer = null;
    try { await props.state.loadConversation({ markRead: true }); } catch (_) { /* 共享状态提供重试。 */ }
    if (revision !== pollRevision || !props.modelValue) return
    if (hasPendingMessages.value) startPolling(1500);
    else await scrollToEnd();
  }, delay);
}

function close() {
  emit('update:modelValue', false);
}

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString()
}

async function scrollToEnd() {
  const current = captureSession();
  await nextTick$2();
  if (current() && messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight;
}

async function load() {
  const current = captureSession();
  stopPolling();
  await Promise.allSettled([props.state.loadConversation({ markRead: true }), props.state.loadPendingCenter()]);
  if (!current()) return
  startPolling();
  await scrollToEnd();
}

function handleEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault();
  void send();
}

async function send() {
  if (!canSend.value || !props.modelValue) return
  const text = draft.value;
  await submitMessage(() => props.state.sendConversationMessage(text.trim()), text);
}

async function retryMessage(messageId) {
  if (props.state.operationState(`conversation:retry:${messageId}`).loading) return
  await submitMessage(() => props.state.retryConversationMessage(messageId));
}

async function submitMessage(submit, text) {
  const current = captureSession();
  localError.value = '';
  try {
    const result = await submit();
    if (!current() || !result) return
    if (text === draft.value) draft.value = '';
    emit('pending-change');
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    localError.value = error?.message || (text ? '消息发送失败，草稿已保留' : '重试失败');
    try { await props.state.loadConversation({ markRead: true }); } catch (_) { /* 对话读取错误由共享状态展示。 */ }
    if (!current()) return
  }
  startPolling();
  await scrollToEnd();
}

async function respondCommand(command, action) {
  const current = captureSession();
  if (props.state.operationState(`conversation-command:${command.command_id}`).loading) return
  localError.value = '';
  try {
    const result = await props.state.respondConversationCommand(command.command_id, action);
    if (current() && result) emit('pending-change');
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    localError.value = error?.message || '待执行操作失败';
  }
}

watch$3(() => props.modelValue, open => {
  session += 1;
  stopPolling();
  if (!open) return
  localError.value = '';
  if (!draft.value.trim() && props.initialMessage) draft.value = props.initialMessage;
  void load();
}, { immediate: true, flush: 'sync' });
watch$3(() => messages.value.length, () => { if (props.modelValue) void scrollToEnd(); });
onBeforeUnmount$3(() => {
  session += 1;
  stopPolling();
});

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent$8("VIcon");
  const _component_VAvatar = _resolveComponent$8("VAvatar");
  const _component_VSpacer = _resolveComponent$8("VSpacer");
  const _component_VBadge = _resolveComponent$8("VBadge");
  const _component_VBtn = _resolveComponent$8("VBtn");
  const _component_VToolbar = _resolveComponent$8("VToolbar");
  const _component_VDivider = _resolveComponent$8("VDivider");
  const _component_VAlert = _resolveComponent$8("VAlert");
  const _component_VTextarea = _resolveComponent$8("VTextarea");
  const _component_VCard = _resolveComponent$8("VCard");
  const _component_VDialog = _resolveComponent$8("VDialog");

  return (_openBlock$8(), _createBlock$8(_component_VDialog, {
    "model-value": __props.modelValue,
    fullscreen: _unref$7(smAndDown),
    "max-width": "820",
    "content-class": "ar-chat-dialog",
    scrollable: "",
    "onUpdate:modelValue": _cache[1] || (_cache[1] = value => emit('update:modelValue', value))
  }, {
    default: _withCtx$8(() => [
      _createVNode$8(_component_VCard, { class: "ar-chat" }, {
        default: _withCtx$8(() => [
          _createVNode$8(_component_VToolbar, {
            density: "compact",
            class: "ar-chat__toolbar"
          }, {
            default: _withCtx$8(() => [
              _createVNode$8(_component_VAvatar, {
                color: "primary",
                variant: "tonal",
                size: "34",
                class: "ms-3 me-3"
              }, {
                default: _withCtx$8(() => [
                  _createVNode$8(_component_VIcon, { icon: "mdi-forum-outline" })
                ]),
                _: 1
              }),
              _createElementVNode$8("div", _hoisted_1$8, [
                _createElementVNode$8("div", _hoisted_2$8, _toDisplayString$8(agentName.value), 1),
                _createElementVNode$8("div", _hoisted_3$8, _toDisplayString$8(props.state.selectedUsername.value || '当前画像'), 1)
              ]),
              _createVNode$8(_component_VSpacer),
              (pendingCommands.value.length)
                ? (_openBlock$8(), _createBlock$8(_component_VBadge, {
                    key: 0,
                    content: pendingCommands.value.length,
                    color: "warning",
                    inline: ""
                  }, {
                    default: _withCtx$8(() => [
                      _createVNode$8(_component_VIcon, {
                        icon: "mdi-inbox-outline",
                        size: "20"
                      })
                    ]),
                    _: 1
                  }, 8, ["content"]))
                : _createCommentVNode$8("", true),
              _createVNode$8(_component_VBtn, {
                icon: "mdi-refresh",
                variant: "text",
                "aria-label": `刷新 ${agentName.value} 对话`,
                loading: conversationOperation.value.loading,
                onClick: load
              }, null, 8, ["aria-label", "loading"]),
              _createVNode$8(_component_VBtn, {
                icon: "mdi-close",
                variant: "text",
                "aria-label": `关闭 ${agentName.value} 对话`,
                onClick: close
              }, null, 8, ["aria-label"])
            ]),
            _: 1
          }),
          _createVNode$8(_component_VDivider),
          _createElementVNode$8("div", {
            ref_key: "messageList",
            ref: messageList,
            class: "ar-chat__messages"
          }, [
            (conversationOperation.value.error)
              ? (_openBlock$8(), _createBlock$8(_component_VAlert, {
                  key: 0,
                  type: "error",
                  variant: "tonal",
                  density: "compact",
                  class: "mb-3"
                }, {
                  append: _withCtx$8(() => [
                    _createVNode$8(_component_VBtn, {
                      variant: "text",
                      size: "small",
                      onClick: load
                    }, {
                      default: _withCtx$8(() => [...(_cache[2] || (_cache[2] = [
                        _createTextVNode$8("重试", -1)
                      ]))]),
                      _: 1
                    })
                  ]),
                  default: _withCtx$8(() => [
                    _createTextVNode$8(_toDisplayString$8(conversationOperation.value.error.message) + " ", 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode$8("", true),
            (!messages.value.length && !conversationOperation.value.loading)
              ? (_openBlock$8(), _createElementBlock$7("div", _hoisted_4$8, [
                  _createVNode$8(_component_VIcon, {
                    icon: "mdi-forum-outline",
                    size: "34",
                    color: "primary"
                  }),
                  _cache[3] || (_cache[3] = _createElementVNode$8("span", null, "还没有对话记录", -1))
                ]))
              : _createCommentVNode$8("", true),
            (_openBlock$8(true), _createElementBlock$7(_Fragment$7, null, _renderList$7(messages.value, (message) => {
              return (_openBlock$8(), _createElementBlock$7("div", {
                key: message.message_id,
                class: _normalizeClass$5(["ar-chat__message", `ar-chat__message--${message.role}`])
              }, [
                _createElementVNode$8("div", {
                  class: _normalizeClass$5(["ar-chat__bubble", { 'ar-chat__bubble--failed': ['failed', 'retryable_failed'].includes(message.status) }])
                }, [
                  _createElementVNode$8("div", _hoisted_5$6, _toDisplayString$8(message.content), 1),
                  _createElementVNode$8("div", _hoisted_6$6, [
                    _createElementVNode$8("span", null, _toDisplayString$8(formatTime(message.created_at)), 1),
                    (message.role === 'assistant' && (message.provider || message.model))
                      ? (_openBlock$8(), _createElementBlock$7("span", _hoisted_7$6, _toDisplayString$8([message.provider, message.model].filter(Boolean).join(' · ')), 1))
                      : _createCommentVNode$8("", true),
                    (message.role === 'user' && message.status === 'queued')
                      ? (_openBlock$8(), _createElementBlock$7("span", _hoisted_8$6, "已受理"))
                      : (message.role === 'user' && message.status === 'processing')
                        ? (_openBlock$8(), _createElementBlock$7("span", _hoisted_9$6, "处理中"))
                        : _createCommentVNode$8("", true)
                  ]),
                  (['failed', 'retryable_failed'].includes(message.status))
                    ? (_openBlock$8(), _createElementBlock$7("div", _hoisted_10$6, [
                        _createElementVNode$8("span", null, _toDisplayString$8(message.error_message || '消息处理失败'), 1),
                        _createVNode$8(_component_VBtn, {
                          size: "x-small",
                          variant: "text",
                          "prepend-icon": "mdi-refresh",
                          onClick: $event => (retryMessage(message.message_id))
                        }, {
                          default: _withCtx$8(() => [...(_cache[4] || (_cache[4] = [
                            _createTextVNode$8("重试", -1)
                          ]))]),
                          _: 1
                        }, 8, ["onClick"])
                      ]))
                    : _createCommentVNode$8("", true)
                ], 2)
              ], 2))
            }), 128)),
            (pendingCommands.value.length)
              ? (_openBlock$8(), _createElementBlock$7("div", _hoisted_11$5, [
                  _cache[7] || (_cache[7] = _createElementVNode$8("div", { class: "ar-chat__commands-title" }, "待执行操作", -1)),
                  (_openBlock$8(true), _createElementBlock$7(_Fragment$7, null, _renderList$7(pendingCommands.value, (command) => {
                    return (_openBlock$8(), _createElementBlock$7("div", {
                      key: command.command_id,
                      class: "ar-chat__command"
                    }, [
                      _createElementVNode$8("div", _hoisted_12$5, [
                        _createElementVNode$8("strong", null, _toDisplayString$8(command.title), 1),
                        _createElementVNode$8("span", null, _toDisplayString$8(command.preview), 1)
                      ]),
                      _createElementVNode$8("div", _hoisted_13$5, [
                        _createVNode$8(_component_VBtn, {
                          size: "small",
                          variant: "text",
                          onClick: $event => (respondCommand(command, 'reject'))
                        }, {
                          default: _withCtx$8(() => [...(_cache[5] || (_cache[5] = [
                            _createTextVNode$8("拒绝执行", -1)
                          ]))]),
                          _: 1
                        }, 8, ["onClick"]),
                        _createVNode$8(_component_VBtn, {
                          size: "small",
                          color: "primary",
                          variant: "tonal",
                          disabled: command.requires_superuser,
                          onClick: $event => (respondCommand(command, 'confirm'))
                        }, {
                          default: _withCtx$8(() => [...(_cache[6] || (_cache[6] = [
                            _createTextVNode$8("确认执行", -1)
                          ]))]),
                          _: 1
                        }, 8, ["disabled", "onClick"])
                      ])
                    ]))
                  }), 128))
                ]))
              : _createCommentVNode$8("", true)
          ], 512),
          _createVNode$8(_component_VDivider),
          _createElementVNode$8("div", _hoisted_14$5, [
            _createVNode$8(_component_VTextarea, {
              modelValue: draft.value,
              "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((draft).value = $event)),
              label: `给 ${agentName.value} 发消息`,
              density: "compact",
              variant: "outlined",
              rows: "2",
              "auto-grow": "",
              "max-rows": "5",
              maxlength: "1000",
              "hide-details": "",
              onKeydown: _withKeys$2(_withModifiers$1(handleEnter, ["exact"]), ["enter"])
            }, null, 8, ["modelValue", "label", "onKeydown"]),
            _createVNode$8(_component_VBtn, {
              icon: "mdi-send",
              color: "primary",
              variant: "flat",
              "aria-label": "发送消息",
              loading: sendOperation.value.loading,
              disabled: !canSend.value,
              onClick: send
            }, null, 8, ["loading", "disabled"])
          ]),
          (localError.value || sendOperation.value.error)
            ? (_openBlock$8(), _createBlock$8(_component_VAlert, {
                key: 0,
                type: "error",
                variant: "tonal",
                density: "compact",
                class: "ar-chat__composer-error"
              }, {
                default: _withCtx$8(() => [
                  _createTextVNode$8(_toDisplayString$8(localError.value || sendOperation.value.error?.message), 1)
                ]),
                _: 1
              }))
            : _createCommentVNode$8("", true)
        ]),
        _: 1
      })
    ]),
    _: 1
  }, 8, ["model-value", "fullscreen"]))
}
}

};
const CriticChatDialog = /*#__PURE__*/_export_sfc(_sfc_main$9, [['__scopeId',"data-v-f3339889"]]);

const {unref:_unref$6,resolveComponent:_resolveComponent$7,createVNode:_createVNode$7,createElementVNode:_createElementVNode$7,toDisplayString:_toDisplayString$7,withCtx:_withCtx$7,withModifiers:_withModifiers,withKeys:_withKeys$1,createTextVNode:_createTextVNode$7,openBlock:_openBlock$7,createBlock:_createBlock$7,createCommentVNode:_createCommentVNode$7} = await importShared('vue');


const _hoisted_1$7 = { class: "ar-comment__heading" };
const _hoisted_2$7 = { class: "ar-comment__subtitle" };
const _hoisted_3$7 = { class: "ar-comment__label" };
const _hoisted_4$7 = { class: "ar-comment__judgment" };
const {computed: computed$6,onBeforeUnmount: onBeforeUnmount$2,ref: ref$4,watch: watch$2} = await importShared('vue');

const {useDisplay: useDisplay$1} = await importShared('vuetify');



const _sfc_main$8 = {
  __name: 'FeedbackCommentDialog',
  props: {
  modelValue: { type: Boolean, default: false },
  state: { type: Object, required: true },
  item: { type: Object, default: null },
  judgment: { type: Object, default: null },
},
  emits: ['update:modelValue', 'submitted'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const { smAndDown } = useDisplay$1();
let session = 0;
onBeforeUnmount$2(() => { session += 1; });
const comment = ref$4('');
const localError = ref$4('');

const candidateId = computed$6(() => String(props.item?.candidate_id || ''));
const operation = computed$6(() => props.state.operationState(`analysis-comment:${candidateId.value}`));
const canSubmit = computed$6(() => comment.value.trim().length >= 2 && !operation.value.loading);

watch$2(
  () => [props.modelValue, props.judgment, props.item?.candidate_id, props.item?.analysis_id],
  ([open]) => {
    session += 1;
    if (!open) return
    comment.value = '';
    localError.value = '';
    props.state.clearOperationError(`analysis-comment:${candidateId.value}`);
  },
  { flush: 'sync' },
);

function close() {
  emit('update:modelValue', false);
}

async function submit(event) {
  if (!props.modelValue || event?.isComposing || operation.value.loading) return
  const revision = session;
  const draft = comment.value;
  localError.value = '';
  const value = comment.value.trim();
  if (value.length < 2) {
    localError.value = '请写下需要纠正的具体内容';
    return
  }
  const label = String(props.judgment?.label || 'Agent判断');
  try {
    const result = await props.state.commentOnAnalysis(candidateId.value, `【${label}】${value}`);
    if (!result || revision !== session) return
    emit('submitted', result);
    if (draft === comment.value) close();
  } catch (error) {
    if (revision !== session || isApiRequestCancellation(error)) return
    localError.value = error?.message || '评论提交失败';
  }
}

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent$7("VIcon");
  const _component_VSpacer = _resolveComponent$7("VSpacer");
  const _component_VBtn = _resolveComponent$7("VBtn");
  const _component_VToolbar = _resolveComponent$7("VToolbar");
  const _component_VDivider = _resolveComponent$7("VDivider");
  const _component_VTextarea = _resolveComponent$7("VTextarea");
  const _component_VAlert = _resolveComponent$7("VAlert");
  const _component_VCardText = _resolveComponent$7("VCardText");
  const _component_VCardActions = _resolveComponent$7("VCardActions");
  const _component_VCard = _resolveComponent$7("VCard");
  const _component_VDialog = _resolveComponent$7("VDialog");

  return (_openBlock$7(), _createBlock$7(_component_VDialog, {
    "model-value": __props.modelValue,
    fullscreen: _unref$6(smAndDown),
    "max-width": "620",
    "onUpdate:modelValue": _cache[1] || (_cache[1] = value => emit('update:modelValue', value))
  }, {
    default: _withCtx$7(() => [
      _createVNode$7(_component_VCard, { class: "ar-comment" }, {
        default: _withCtx$7(() => [
          _createVNode$7(_component_VToolbar, {
            density: "compact",
            class: "ar-comment__toolbar"
          }, {
            default: _withCtx$7(() => [
              _createVNode$7(_component_VIcon, {
                icon: "mdi-comment-edit-outline",
                color: "primary",
                class: "ms-4 me-3"
              }),
              _createElementVNode$7("div", _hoisted_1$7, [
                _cache[2] || (_cache[2] = _createElementVNode$7("div", { class: "ar-comment__title" }, "评论 Agent 判断", -1)),
                _createElementVNode$7("div", _hoisted_2$7, _toDisplayString$7(__props.item?.title || '当前推荐'), 1)
              ]),
              _createVNode$7(_component_VSpacer),
              _createVNode$7(_component_VBtn, {
                icon: "mdi-close",
                variant: "text",
                "aria-label": "关闭评论窗口",
                onClick: close
              })
            ]),
            _: 1
          }),
          _createVNode$7(_component_VDivider),
          _createVNode$7(_component_VCardText, { class: "ar-comment__body" }, {
            default: _withCtx$7(() => [
              _createElementVNode$7("div", _hoisted_3$7, _toDisplayString$7(__props.judgment?.label || 'Agent判断'), 1),
              _createElementVNode$7("div", _hoisted_4$7, _toDisplayString$7(__props.judgment?.content || '当前判断内容未返回'), 1),
              _createVNode$7(_component_VTextarea, {
                "hide-details": "auto",
                modelValue: comment.value,
                "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((comment).value = $event)),
                label: "你的评论",
                placeholder: "指出哪里不准确，并写下你真实的偏好或原因",
                density: "compact",
                variant: "outlined",
                rows: "4",
                "auto-grow": "",
                maxlength: "1000",
                counter: "",
                class: "mt-4",
                onKeydown: _withKeys$1(_withModifiers(submit, ["ctrl","prevent"]), ["enter"])
              }, null, 8, ["modelValue", "onKeydown"]),
              (localError.value || operation.value.error)
                ? (_openBlock$7(), _createBlock$7(_component_VAlert, {
                    key: 0,
                    type: "error",
                    variant: "tonal",
                    density: "compact",
                    class: "mt-2"
                  }, {
                    default: _withCtx$7(() => [
                      _createTextVNode$7(_toDisplayString$7(localError.value || operation.value.error?.message), 1)
                    ]),
                    _: 1
                  }))
                : _createCommentVNode$7("", true)
            ]),
            _: 1
          }),
          _createVNode$7(_component_VDivider),
          _createVNode$7(_component_VCardActions, { class: "ar-comment__actions" }, {
            default: _withCtx$7(() => [
              _createVNode$7(_component_VSpacer),
              _createVNode$7(_component_VBtn, {
                variant: "text",
                onClick: close
              }, {
                default: _withCtx$7(() => [...(_cache[3] || (_cache[3] = [
                  _createTextVNode$7("取消", -1)
                ]))]),
                _: 1
              }),
              _createVNode$7(_component_VBtn, {
                color: "primary",
                variant: "flat",
                "prepend-icon": "mdi-send-outline",
                loading: operation.value.loading,
                disabled: !canSubmit.value,
                onClick: submit
              }, {
                default: _withCtx$7(() => [...(_cache[4] || (_cache[4] = [
                  _createTextVNode$7("提交评论", -1)
                ]))]),
                _: 1
              }, 8, ["loading", "disabled"])
            ]),
            _: 1
          })
        ]),
        _: 1
      })
    ]),
    _: 1
  }, 8, ["model-value", "fullscreen"]))
}
}

};
const FeedbackCommentDialog = /*#__PURE__*/_export_sfc(_sfc_main$8, [['__scopeId',"data-v-53e9b357"]]);

const {unref:_unref$5,resolveComponent:_resolveComponent$6,createVNode:_createVNode$6,createElementVNode:_createElementVNode$6,toDisplayString:_toDisplayString$6,withCtx:_withCtx$6,createTextVNode:_createTextVNode$6,openBlock:_openBlock$6,createBlock:_createBlock$6,createCommentVNode:_createCommentVNode$6,createElementBlock:_createElementBlock$6,renderList:_renderList$6,Fragment:_Fragment$6} = await importShared('vue');


const _hoisted_1$6 = { class: "ar-pending__subtitle" };
const _hoisted_2$6 = { class: "ar-pending__content" };
const _hoisted_3$6 = {
  key: 2,
  class: "ar-pending__state"
};
const _hoisted_4$6 = {
  key: 4,
  class: "ar-pending__list"
};
const _hoisted_5$5 = { class: "ar-pending__item-head" };
const _hoisted_6$5 = { class: "ar-pending__item-title" };
const _hoisted_7$5 = { class: "ar-pending__summary" };
const _hoisted_8$5 = {
  key: 0,
  class: "ar-pending__details"
};
const _hoisted_9$5 = {
  key: 2,
  class: "ar-pending__answer"
};
const _hoisted_10$5 = { class: "ar-pending__actions" };
const {computed: computed$5,nextTick: nextTick$1,onBeforeUnmount: onBeforeUnmount$1,reactive: reactive$1,ref: ref$3,watch: watch$1} = await importShared('vue');

const {useDisplay} = await importShared('vuetify');



const _sfc_main$7 = {
  __name: 'PendingConfirmations',
  props: {
  modelValue: { type: Boolean, default: false },
  state: { type: Object, required: true },
},
  emits: ['update:modelValue', 'changed'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const { smAndDown } = useDisplay();
const answers = reactive$1({});
const localError = ref$3('');
const activeView = ref$3('pending');
const bodyRef = ref$3(null);
const loadedViews = reactive$1({ pending: false, resolved: false });
let visibilityTimer = null;
let viewRevision = 0;
function captureView() {
  const revision = viewRevision;
  return () => props.modelValue && revision === viewRevision
}

const center = computed$5(() => activeView.value === 'resolved'
  ? props.state.processedCenter.value
  : props.state.pendingCenter.value);
const items = computed$5(() => center.value?.items || []);
const operation = computed$5(() => props.state.operationState(`pending:${activeView.value}`));
const typeLabels = { proposal: '偏好提案', question: '偏好问询', command: '执行确认' };
const statusLabels = {
  pending_confirmation: '待确认', pending: '待回答', confirmed: '已采纳', rejected: '已拒绝',
  answered: '已回答', dismissed: '已关闭', expired: '已过期', failed: '执行失败', superseded: '已替代',
};

function statusText(item) {
  if (item.item_type === 'command' && item.status === 'confirmed') return '已执行'
  if (item.item_type === 'command' && item.status === 'rejected') return '未执行'
  if (item.item_type === 'proposal' && item.status === 'confirmed') return '已采纳'
  if (item.item_type === 'proposal' && item.status === 'rejected') return '未采纳'
  return statusLabels[item.status] || item.status
}

function close() {
  emit('update:modelValue', false);
}

function answerState(item) {
  if (!answers[item.item_id]) {
    answers[item.item_id] = {
      optionId: item.selected_option_id || '',
      customAnswer: item.selected_option_id ? '' : (item.answer_text || ''),
    };
  }
  return answers[item.item_id]
}

function itemOperation(item) {
  return props.state.operationState(`pending:${item.item_type}:${item.item_id}`)
}

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString()
}

async function load(view = activeView.value) {
  if (!props.modelValue || operation.value.loading) return
  const current = captureView();
  if (view === activeView.value) localError.value = '';
  try {
    const result = await props.state.loadPendingCenter(view);
    if (result && current()) loadedViews[view] = true;
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    if (view === activeView.value) {
      localError.value = error?.message || '待处理项目读取失败';
    }
  }
}

function resetBodyScroll() {
  const element = bodyRef.value?.$el || bodyRef.value;
  if (element) element.scrollTop = 0;
}

async function switchView(value) {
  if (activeView.value === value) return
  activeView.value = value;
  viewRevision += 1;
  const current = captureView();
  await nextTick$1();
  if (!current()) return
  resetBodyScroll();
  void load(value);
}

async function respond(item, action, options = {}) {
  if (!props.modelValue || itemOperation(item).loading) return
  const current = captureView();
  localError.value = '';
  try {
    const result = await props.state.respondPending(item, action, options);
    if (!current() || !result) return
    delete answers[item.item_id];
    emit('changed');
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    localError.value = error?.message || '待处理操作失败';
  }
}

function answerQuestion(item) {
  const answer = answerState(item);
  const customAnswer = (answer.customAnswer || '').trim();
  if (!answer.optionId && !customAnswer) {
    localError.value = '请选择一个答案或填写自定义回答';
    return
  }
  respond(item, 'answer', { optionId: customAnswer ? '' : answer.optionId, customAnswer });
}

function reopenQuestion(item) {
  respond(item, 'reopen');
}

function stopVisibilityHeartbeat() {
  if (visibilityTimer !== null) window.clearInterval(visibilityTimer);
  visibilityTimer = null;
}

watch$1(() => props.modelValue, open => {
  viewRevision += 1;
  stopVisibilityHeartbeat();
  if (!open) return
  void nextTick$1(resetBodyScroll);
  load(activeView.value);
  visibilityTimer = window.setInterval(() => {
    if (activeView.value === 'pending') load('pending');
  }, 15000);
}, { immediate: true });
onBeforeUnmount$1(() => {
  viewRevision += 1;
  stopVisibilityHeartbeat();
});

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent$6("VIcon");
  const _component_VSpacer = _resolveComponent$6("VSpacer");
  const _component_VBtn = _resolveComponent$6("VBtn");
  const _component_VToolbar = _resolveComponent$6("VToolbar");
  const _component_VDivider = _resolveComponent$6("VDivider");
  const _component_VTab = _resolveComponent$6("VTab");
  const _component_VTabs = _resolveComponent$6("VTabs");
  const _component_VProgressLinear = _resolveComponent$6("VProgressLinear");
  const _component_VAlert = _resolveComponent$6("VAlert");
  const _component_VProgressCircular = _resolveComponent$6("VProgressCircular");
  const _component_VEmptyState = _resolveComponent$6("VEmptyState");
  const _component_VChip = _resolveComponent$6("VChip");
  const _component_VRadio = _resolveComponent$6("VRadio");
  const _component_VRadioGroup = _resolveComponent$6("VRadioGroup");
  const _component_VTextField = _resolveComponent$6("VTextField");
  const _component_VCardText = _resolveComponent$6("VCardText");
  const _component_VCard = _resolveComponent$6("VCard");
  const _component_VDialog = _resolveComponent$6("VDialog");

  return (_openBlock$6(), _createBlock$6(_component_VDialog, {
    "model-value": __props.modelValue,
    fullscreen: _unref$5(smAndDown),
    height: _unref$5(smAndDown) ? undefined : 760,
    "max-width": "820",
    scrollable: "",
    "onUpdate:modelValue": _cache[1] || (_cache[1] = value => emit('update:modelValue', value))
  }, {
    default: _withCtx$6(() => [
      _createVNode$6(_component_VCard, { class: "ar-pending" }, {
        default: _withCtx$6(() => [
          _createVNode$6(_component_VToolbar, {
            density: "compact",
            class: "ar-pending__toolbar"
          }, {
            default: _withCtx$6(() => [
              _createVNode$6(_component_VIcon, {
                icon: "mdi-inbox-outline",
                color: "primary",
                class: "ms-4 me-3"
              }),
              _createElementVNode$6("div", null, [
                _cache[2] || (_cache[2] = _createElementVNode$6("div", { class: "ar-pending__title" }, "待办中心", -1)),
                _createElementVNode$6("div", _hoisted_1$6, _toDisplayString$6(activeView.value === 'pending' ? `${items.value.length} 项待办` : `${items.value.length} 条记录`), 1)
              ]),
              _createVNode$6(_component_VSpacer),
              _createVNode$6(_component_VBtn, {
                icon: "mdi-refresh",
                variant: "text",
                "aria-label": "刷新待处理项目",
                loading: operation.value.loading,
                onClick: _cache[0] || (_cache[0] = $event => (load(activeView.value)))
              }, null, 8, ["loading"]),
              _createVNode$6(_component_VBtn, {
                icon: "mdi-close",
                variant: "text",
                "aria-label": "关闭待处理窗口",
                onClick: close
              })
            ]),
            _: 1
          }),
          _createVNode$6(_component_VDivider),
          _createVNode$6(_component_VTabs, {
            class: "ar-pending__tabs",
            "model-value": activeView.value,
            density: "compact",
            color: "primary",
            grow: "",
            "onUpdate:modelValue": switchView
          }, {
            default: _withCtx$6(() => [
              _createVNode$6(_component_VTab, { value: "pending" }, {
                default: _withCtx$6(() => [...(_cache[3] || (_cache[3] = [
                  _createTextVNode$6("待办事项", -1)
                ]))]),
                _: 1
              }),
              _createVNode$6(_component_VTab, { value: "resolved" }, {
                default: _withCtx$6(() => [...(_cache[4] || (_cache[4] = [
                  _createTextVNode$6("处理记录", -1)
                ]))]),
                _: 1
              })
            ]),
            _: 1
          }, 8, ["model-value"]),
          _createVNode$6(_component_VDivider),
          _createVNode$6(_component_VCardText, {
            ref_key: "bodyRef",
            ref: bodyRef,
            class: "ar-pending__body",
            "aria-busy": operation.value.loading
          }, {
            default: _withCtx$6(() => [
              _createElementVNode$6("div", _hoisted_2$6, [
                (operation.value.loading && loadedViews[activeView.value])
                  ? (_openBlock$6(), _createBlock$6(_component_VProgressLinear, {
                      key: 0,
                      indeterminate: "",
                      color: "primary",
                      height: "2",
                      class: "ar-pending__refresh-progress"
                    }))
                  : _createCommentVNode$6("", true),
                (localError.value || operation.value.error)
                  ? (_openBlock$6(), _createBlock$6(_component_VAlert, {
                      key: 1,
                      type: "error",
                      variant: "tonal",
                      density: "compact",
                      class: "mb-3"
                    }, {
                      default: _withCtx$6(() => [
                        _createTextVNode$6(_toDisplayString$6(localError.value || operation.value.error?.message), 1)
                      ]),
                      _: 1
                    }))
                  : _createCommentVNode$6("", true),
                (operation.value.loading && !loadedViews[activeView.value])
                  ? (_openBlock$6(), _createElementBlock$6("div", _hoisted_3$6, [
                      _createVNode$6(_component_VProgressCircular, {
                        indeterminate: "",
                        color: "primary"
                      })
                    ]))
                  : (!items.value.length)
                    ? (_openBlock$6(), _createBlock$6(_component_VEmptyState, {
                        key: 3,
                        class: "ar-pending__state",
                        icon: "mdi-check-all",
                        title: activeView.value === 'pending' ? '当前没有待办事项' : '当前没有处理记录'
                      }, null, 8, ["title"]))
                    : (_openBlock$6(), _createElementBlock$6("div", _hoisted_4$6, [
                        (_openBlock$6(true), _createElementBlock$6(_Fragment$6, null, _renderList$6(items.value, (item) => {
                          return (_openBlock$6(), _createElementBlock$6("section", {
                            key: `${item.item_type}:${item.item_id}`,
                            class: "ar-pending__item"
                          }, [
                            _createElementVNode$6("div", _hoisted_5$5, [
                              _createVNode$6(_component_VChip, {
                                size: "x-small",
                                color: "primary",
                                variant: "tonal"
                              }, {
                                default: _withCtx$6(() => [
                                  _createTextVNode$6(_toDisplayString$6(typeLabels[item.item_type] || '待处理'), 1)
                                ]),
                                _: 2
                              }, 1024),
                              _createElementVNode$6("span", null, _toDisplayString$6(formatTime(item.created_at)), 1),
                              (activeView.value === 'resolved')
                                ? (_openBlock$6(), _createBlock$6(_component_VChip, {
                                    key: 0,
                                    size: "x-small",
                                    variant: "outlined"
                                  }, {
                                    default: _withCtx$6(() => [
                                      _createTextVNode$6(_toDisplayString$6(statusText(item)), 1)
                                    ]),
                                    _: 2
                                  }, 1024))
                                : _createCommentVNode$6("", true),
                              _createVNode$6(_component_VSpacer)
                            ]),
                            _createElementVNode$6("div", _hoisted_6$5, _toDisplayString$6(item.title), 1),
                            _createElementVNode$6("div", _hoisted_7$5, _toDisplayString$6(item.summary), 1),
                            (item.detail_lines?.length)
                              ? (_openBlock$6(), _createElementBlock$6("ul", _hoisted_8$5, [
                                  (_openBlock$6(true), _createElementBlock$6(_Fragment$6, null, _renderList$6(item.detail_lines, (line) => {
                                    return (_openBlock$6(), _createElementBlock$6("li", { key: line }, _toDisplayString$6(line), 1))
                                  }), 128))
                                ]))
                              : _createCommentVNode$6("", true),
                            (activeView.value === 'resolved' && item.result_message)
                              ? (_openBlock$6(), _createBlock$6(_component_VAlert, {
                                  key: 1,
                                  density: "compact",
                                  variant: "tonal",
                                  type: "info",
                                  class: "mt-2"
                                }, {
                                  default: _withCtx$6(() => [
                                    _createTextVNode$6(_toDisplayString$6(item.result_message), 1)
                                  ]),
                                  _: 2
                                }, 1024))
                              : _createCommentVNode$6("", true),
                            (item.item_type === 'question' && (activeView.value === 'pending' || item.status === 'answered'))
                              ? (_openBlock$6(), _createElementBlock$6("div", _hoisted_9$5, [
                                  _createVNode$6(_component_VRadioGroup, {
                                    modelValue: answerState(item).optionId,
                                    "onUpdate:modelValue": [$event => ((answerState(item).optionId) = $event), $event => (answerState(item).customAnswer = '')],
                                    density: "compact",
                                    "hide-details": ""
                                  }, {
                                    default: _withCtx$6(() => [
                                      (_openBlock$6(true), _createElementBlock$6(_Fragment$6, null, _renderList$6(item.options || [], (option) => {
                                        return (_openBlock$6(), _createBlock$6(_component_VRadio, {
                                          key: option.option_id,
                                          label: option.label,
                                          value: option.option_id
                                        }, null, 8, ["label", "value"]))
                                      }), 128))
                                    ]),
                                    _: 2
                                  }, 1032, ["modelValue", "onUpdate:modelValue"]),
                                  (item.allow_custom_answer)
                                    ? (_openBlock$6(), _createBlock$6(_component_VTextField, {
                                        key: 0,
                                        modelValue: answerState(item).customAnswer,
                                        "onUpdate:modelValue": [$event => ((answerState(item).customAnswer) = $event), value => { if (value) answerState(item).optionId = ''; }],
                                        label: "自定义回答",
                                        density: "compact",
                                        variant: "outlined",
                                        "hide-details": "",
                                        maxlength: "1000",
                                        class: "mt-2"
                                      }, null, 8, ["modelValue", "onUpdate:modelValue"]))
                                    : _createCommentVNode$6("", true)
                                ]))
                              : _createCommentVNode$6("", true),
                            _createElementVNode$6("div", _hoisted_10$5, [
                              (activeView.value === 'pending' && item.item_type === 'question')
                                ? (_openBlock$6(), _createBlock$6(_component_VBtn, {
                                    key: 0,
                                    size: "small",
                                    variant: "text",
                                    disabled: itemOperation(item).loading,
                                    onClick: $event => (respond(item, 'close'))
                                  }, {
                                    default: _withCtx$6(() => [...(_cache[5] || (_cache[5] = [
                                      _createTextVNode$6("关闭问询", -1)
                                    ]))]),
                                    _: 1
                                  }, 8, ["disabled", "onClick"]))
                                : (activeView.value === 'pending')
                                  ? (_openBlock$6(), _createBlock$6(_component_VBtn, {
                                      key: 1,
                                      size: "small",
                                      variant: "text",
                                      color: "error",
                                      disabled: itemOperation(item).loading,
                                      onClick: $event => (respond(item, 'reject'))
                                    }, {
                                      default: _withCtx$6(() => [
                                        _createTextVNode$6(_toDisplayString$6(item.item_type === 'proposal' ? '拒绝采纳' : '拒绝执行'), 1)
                                      ]),
                                      _: 2
                                    }, 1032, ["disabled", "onClick"]))
                                  : _createCommentVNode$6("", true),
                              (activeView.value === 'pending' && item.item_type === 'question')
                                ? (_openBlock$6(), _createBlock$6(_component_VBtn, {
                                    key: 2,
                                    size: "small",
                                    color: "primary",
                                    variant: "tonal",
                                    loading: itemOperation(item).loading,
                                    onClick: $event => (answerQuestion(item))
                                  }, {
                                    default: _withCtx$6(() => [...(_cache[6] || (_cache[6] = [
                                      _createTextVNode$6("提交回答", -1)
                                    ]))]),
                                    _: 1
                                  }, 8, ["loading", "onClick"]))
                                : (activeView.value === 'pending')
                                  ? (_openBlock$6(), _createBlock$6(_component_VBtn, {
                                      key: 3,
                                      size: "small",
                                      color: "primary",
                                      variant: "tonal",
                                      loading: itemOperation(item).loading,
                                      disabled: item.requires_superuser,
                                      onClick: $event => (respond(item, 'confirm'))
                                    }, {
                                      default: _withCtx$6(() => [
                                        _createTextVNode$6(_toDisplayString$6(item.item_type === 'proposal' ? '确认采纳' : '确认执行'), 1)
                                      ]),
                                      _: 2
                                    }, 1032, ["loading", "disabled", "onClick"]))
                                  : (activeView.value === 'resolved' && item.item_type === 'question')
                                    ? (_openBlock$6(), _createElementBlock$6(_Fragment$6, { key: 4 }, [
                                        _createVNode$6(_component_VBtn, {
                                          size: "small",
                                          variant: "text",
                                          loading: itemOperation(item).loading,
                                          onClick: $event => (reopenQuestion(item))
                                        }, {
                                          default: _withCtx$6(() => [
                                            _createTextVNode$6(_toDisplayString$6(item.status === 'answered' ? '撤销回答' : '重新打开'), 1)
                                          ]),
                                          _: 2
                                        }, 1032, ["loading", "onClick"]),
                                        (item.status === 'answered')
                                          ? (_openBlock$6(), _createBlock$6(_component_VBtn, {
                                              key: 0,
                                              size: "small",
                                              color: "primary",
                                              variant: "tonal",
                                              loading: itemOperation(item).loading,
                                              onClick: $event => (answerQuestion(item))
                                            }, {
                                              default: _withCtx$6(() => [...(_cache[7] || (_cache[7] = [
                                                _createTextVNode$6("更新回答", -1)
                                              ]))]),
                                              _: 1
                                            }, 8, ["loading", "onClick"]))
                                          : _createCommentVNode$6("", true)
                                      ], 64))
                                    : _createCommentVNode$6("", true)
                            ])
                          ]))
                        }), 128))
                      ]))
              ])
            ]),
            _: 1
          }, 8, ["aria-busy"])
        ]),
        _: 1
      })
    ]),
    _: 1
  }, 8, ["model-value", "fullscreen", "height"]))
}
}

};
const PendingConfirmations = /*#__PURE__*/_export_sfc(_sfc_main$7, [['__scopeId',"data-v-8add15bd"]]);

const {createElementVNode:_createElementVNode$5,openBlock:_openBlock$5,createElementBlock:_createElementBlock$5,toDisplayString:_toDisplayString$5,resolveComponent:_resolveComponent$5,createBlock:_createBlock$5,createCommentVNode:_createCommentVNode$5,createTextVNode:_createTextVNode$5,withCtx:_withCtx$5,createVNode:_createVNode$5,renderList:_renderList$5,Fragment:_Fragment$5,normalizeClass:_normalizeClass$4} = await importShared('vue');


const _hoisted_1$5 = ["aria-label", "aria-busy"];
const _hoisted_2$5 = { class: "ar-evidence__heading" };
const _hoisted_3$5 = ["aria-label"];
const _hoisted_4$5 = {
  viewBox: "0 0 60 60",
  "aria-hidden": "true"
};
const _hoisted_5$4 = ["stroke-dasharray"];
const _hoisted_6$4 = {
  key: 2,
  class: "ar-evidence__empty"
};
const _hoisted_7$4 = {
  key: 0,
  class: "ar-evidence__metrics"
};
const _hoisted_8$4 = {
  key: 1,
  class: "ar-evidence__support",
  title: "正向贡献减去反向贡献，占当前可用证据贡献的比例；不是绝对匹配概率。"
};
const _hoisted_9$4 = ["title", "onClick"];
const _hoisted_10$4 = { class: "ar-evidence__entry-copy" };
const _hoisted_11$4 = { class: "ar-evidence__direction" };
const _hoisted_12$4 = {
  key: 0,
  class: "ar-evidence__empty"
};
const _hoisted_13$4 = { class: "ar-evidence__section-title" };
const _hoisted_14$4 = ["title", "onClick"];
const _hoisted_15$4 = { key: 0 };
const _hoisted_16$4 = { key: 0 };
const _hoisted_17$4 = { class: "ar-evidence__provenance" };

const {computed: computed$4} = await importShared('vue');


const _sfc_main$6 = {
  __name: 'RecommendationEvidence',
  props: {
  analysis: { type: Object, default: null },
  item: { type: Object, required: true },
  loading: { type: Boolean, default: false },
  error: { type: Object, default: null },
  compact: { type: Boolean, default: false },
  scoreText: { type: String, default: '—' },
  agentName: { type: String, default: '克里斯蒂娜' },
},
  emits: ['comment', 'retry', 'detail'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const confidence = computed$4(() => props.analysis
  ? ({ high: '高置信', medium: '中置信', exploration: '探索推荐' }[props.analysis.confidence_level] || '探索推荐')
  : '尚无分析');
const scoreRatio = computed$4(() => {
  const raw = props.item.fit_score;
  if (!['string', 'number'].includes(typeof raw)) return 0
  const score = Number(raw);
  return raw !== null && raw !== undefined && raw !== '' && Number.isFinite(score) && score >= 0 && score <= 100 ? score : 0
});
const groups = computed$4(() => [
  { key: 'positive', label: '正向证据', entries: (props.analysis?.positive_evidence || []).map((value, index) => project(value, index, false)) },
  { key: 'counter', label: '反向证据', entries: (props.analysis?.counter_evidence || []).map((value, index) => project(value, index, true)) },
  { key: 'uncertainty', label: '不确定点', entries: (props.analysis?.uncertainties || []).map((content, index) => ({ label: '不确定点 ' + (index + 1), content: String(content), refs: null })) },
]);
// Reserve a row for counter evidence and cap the compact pod at three facts.
const preview = computed$4(() => {
  const positive = groups.value[0].entries, counter = groups.value[1].entries;
  const positiveCount = Math.min(positive.length, counter.length ? 2 : 3);
  return [...positive.slice(0, positiveCount), ...counter.slice(0, 3 - positiveCount)]
});
const support = computed$4(() => supportText(props.analysis?.support_percentage));
function project(value, index, counter) {
  const label = (counter ? '反向证据 ' : '匹配证据 ') + (index + 1);
  const content = evidenceText(value, counter);
  return { label, content, refs: Array.isArray(value?.user_refs) ? value.user_refs.length : 0, counter }
}

return (_ctx, _cache) => {
  const _component_VSkeletonLoader = _resolveComponent$5("VSkeletonLoader");
  const _component_VBtn = _resolveComponent$5("VBtn");
  const _component_VAlert = _resolveComponent$5("VAlert");
  const _component_VIcon = _resolveComponent$5("VIcon");

  return (_openBlock$5(), _createElementBlock$5("section", {
    class: _normalizeClass$4(["ar-evidence", { 'ar-evidence--compact': __props.compact }]),
    "aria-label": __props.item.title + ' 的推荐依据',
    "aria-busy": __props.loading
  }, [
    _createElementVNode$5("div", _hoisted_2$5, [
      _createElementVNode$5("div", {
        class: "ar-evidence__ring",
        role: "img",
        "aria-label": '匹配分 ' + __props.scoreText
      }, [
        (_openBlock$5(), _createElementBlock$5("svg", _hoisted_4$5, [
          _cache[4] || (_cache[4] = _createElementVNode$5("circle", {
            cx: "30",
            cy: "30",
            r: "25",
            fill: "none",
            class: "ar-evidence__ring-track",
            "stroke-width": "4"
          }, null, -1)),
          _createElementVNode$5("circle", {
            cx: "30",
            cy: "30",
            r: "25",
            fill: "none",
            class: "ar-evidence__ring-value",
            "stroke-width": "4",
            pathLength: "100",
            "stroke-dasharray": scoreRatio.value + ' 100',
            "stroke-linecap": "round"
          }, null, 8, _hoisted_5$4)
        ])),
        _createElementVNode$5("strong", null, _toDisplayString$5(__props.scoreText), 1)
      ], 8, _hoisted_3$5),
      _createElementVNode$5("div", null, [
        _createElementVNode$5("h3", null, _toDisplayString$5(__props.compact ? '证据透视玻璃舱' : '实时证据解剖'), 1),
        _createElementVNode$5("small", null, _toDisplayString$5(__props.analysis ? (__props.analysis.evidence_count ?? 0) + ' 项证据' : '等待可溯源依据') + " · " + _toDisplayString$5(confidence.value), 1)
      ])
    ]),
    (__props.loading)
      ? (_openBlock$5(), _createBlock$5(_component_VSkeletonLoader, {
          key: 0,
          type: "list-item-three-line@2",
          class: "ar-evidence__skeleton"
        }))
      : (__props.error)
        ? (_openBlock$5(), _createBlock$5(_component_VAlert, {
            key: 1,
            density: "compact",
            type: "error",
            variant: "tonal"
          }, {
            append: _withCtx$5(() => [
              _createVNode$5(_component_VBtn, {
                variant: "text",
                size: "small",
                onClick: _cache[0] || (_cache[0] = $event => (emit('retry')))
              }, {
                default: _withCtx$5(() => [...(_cache[5] || (_cache[5] = [
                  _createTextVNode$5("重试", -1)
                ]))]),
                _: 1
              })
            ]),
            default: _withCtx$5(() => [
              _createTextVNode$5(_toDisplayString$5(__props.error.message || '分析读取失败') + " ", 1)
            ]),
            _: 1
          }))
        : (!__props.analysis)
          ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_6$4, [
              _createTextVNode$5(_toDisplayString$5(__props.item.analysis_id ? '当前分析尚未返回，可重试读取。' : '本轮未保存分析，仍可浏览作品和使用榜单操作。'), 1),
              (__props.item.analysis_id)
                ? (_openBlock$5(), _createBlock$5(_component_VBtn, {
                    key: 0,
                    variant: "text",
                    size: "small",
                    onClick: _cache[1] || (_cache[1] = $event => (emit('retry')))
                  }, {
                    default: _withCtx$5(() => [...(_cache[6] || (_cache[6] = [
                      _createTextVNode$5("重试", -1)
                    ]))]),
                    _: 1
                  }))
                : _createCommentVNode$5("", true)
            ]))
          : (_openBlock$5(), _createElementBlock$5(_Fragment$5, { key: 3 }, [
              (!__props.compact)
                ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_7$4, [
                    _createElementVNode$5("div", null, [
                      _createElementVNode$5("strong", null, _toDisplayString$5(__props.analysis.evidence_count ?? 0), 1),
                      _cache[7] || (_cache[7] = _createElementVNode$5("small", null, "证据数量", -1))
                    ]),
                    _createElementVNode$5("div", null, [
                      _createElementVNode$5("strong", null, _toDisplayString$5(__props.analysis.evidence_dimension_count ?? 0), 1),
                      _cache[8] || (_cache[8] = _createElementVNode$5("small", null, "证据维度", -1))
                    ]),
                    _createElementVNode$5("div", null, [
                      _createElementVNode$5("strong", null, _toDisplayString$5(__props.analysis.counter_evidence_count ?? 0), 1),
                      _cache[9] || (_cache[9] = _createElementVNode$5("small", null, "反证数量", -1))
                    ]),
                    _createElementVNode$5("div", null, [
                      _createElementVNode$5("strong", null, _toDisplayString$5(confidence.value), 1),
                      _cache[10] || (_cache[10] = _createElementVNode$5("small", null, "置信等级", -1))
                    ])
                  ]))
                : _createCommentVNode$5("", true),
              (!__props.compact)
                ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_8$4, "净支持比例 " + _toDisplayString$5(support.value), 1))
                : _createCommentVNode$5("", true),
              (__props.compact)
                ? (_openBlock$5(), _createElementBlock$5(_Fragment$5, { key: 2 }, [
                    (_openBlock$5(true), _createElementBlock$5(_Fragment$5, null, _renderList$5(preview.value, (entry) => {
                      return (_openBlock$5(), _createElementBlock$5("button", {
                        key: entry.label,
                        type: "button",
                        class: "ar-evidence__entry",
                        title: entry.content,
                        onClick: $event => (emit('comment', entry))
                      }, [
                        _createElementVNode$5("span", null, [
                          _createElementVNode$5("span", _hoisted_10$4, _toDisplayString$5(entry.content), 1),
                          _createElementVNode$5("small", null, _toDisplayString$5(entry.refs) + " 项引用 · 点击纠正", 1)
                        ]),
                        _createElementVNode$5("span", _hoisted_11$4, _toDisplayString$5(entry.counter ? '反向' : '正向'), 1)
                      ], 8, _hoisted_9$4))
                    }), 128)),
                    (!preview.value.length)
                      ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_12$4, "当前没有可展示的正反证据。"))
                      : _createCommentVNode$5("", true)
                  ], 64))
                : (_openBlock$5(), _createElementBlock$5(_Fragment$5, { key: 3 }, [
                    _createElementVNode$5("div", _hoisted_13$4, _toDisplayString$5(__props.agentName) + " · 推荐判断", 1),
                    _createElementVNode$5("button", {
                      type: "button",
                      class: "ar-evidence__entry",
                      onClick: _cache[2] || (_cache[2] = $event => (emit('comment', { label: '推荐判断', content: __props.analysis.reason || __props.analysis.summary || __props.item.reason || __props.item.summary })))
                    }, [
                      _createElementVNode$5("span", null, _toDisplayString$5(__props.analysis.reason || __props.analysis.summary || __props.item.reason || __props.item.summary), 1),
                      _createVNode$5(_component_VIcon, {
                        icon: "mdi-comment-edit-outline",
                        size: "18"
                      })
                    ]),
                    (_openBlock$5(true), _createElementBlock$5(_Fragment$5, null, _renderList$5(groups.value, (group) => {
                      return (_openBlock$5(), _createElementBlock$5("section", {
                        key: group.key,
                        class: "ar-evidence__group"
                      }, [
                        _createElementVNode$5("h4", null, _toDisplayString$5(group.label), 1),
                        (_openBlock$5(true), _createElementBlock$5(_Fragment$5, null, _renderList$5(group.entries, (entry) => {
                          return (_openBlock$5(), _createElementBlock$5("button", {
                            key: entry.label,
                            type: "button",
                            class: "ar-evidence__entry",
                            title: entry.content,
                            onClick: $event => (emit('comment', entry))
                          }, [
                            _createElementVNode$5("span", null, [
                              _createTextVNode$5(_toDisplayString$5(entry.content), 1),
                              (entry.refs !== null)
                                ? (_openBlock$5(), _createElementBlock$5("small", _hoisted_15$4, _toDisplayString$5(entry.refs) + " 项引用", 1))
                                : _createCommentVNode$5("", true)
                            ]),
                            _createVNode$5(_component_VIcon, {
                              icon: "mdi-comment-edit-outline",
                              size: "18"
                            })
                          ], 8, _hoisted_14$4))
                        }), 128)),
                        (!group.entries.length)
                          ? (_openBlock$5(), _createElementBlock$5("small", _hoisted_16$4, "本轮未记录" + _toDisplayString$5(group.label) + "。", 1))
                          : _createCommentVNode$5("", true)
                      ]))
                    }), 128)),
                    _createElementVNode$5("div", _hoisted_17$4, [
                      _createElementVNode$5("span", null, "策略：" + _toDisplayString$5(__props.analysis.policy_version || '未记录'), 1),
                      _createElementVNode$5("span", null, "记忆版本：" + _toDisplayString$5(__props.analysis.memory_revision ?? '未记录'), 1),
                      _createElementVNode$5("span", null, "数据来源：" + _toDisplayString$5((__props.analysis.data_sources || []).join('、') || '未记录'), 1)
                    ])
                  ], 64))
            ], 64)),
    (__props.compact)
      ? (_openBlock$5(), _createBlock$5(_component_VBtn, {
          key: 4,
          variant: "text",
          size: "small",
          class: "ar-evidence__detail",
          "append-icon": "mdi-arrow-top-right",
          onClick: _cache[3] || (_cache[3] = $event => (emit('detail')))
        }, {
          default: _withCtx$5(() => [...(_cache[11] || (_cache[11] = [
            _createTextVNode$5("完整剖析", -1)
          ]))]),
          _: 1
        }))
      : _createCommentVNode$5("", true)
  ], 10, _hoisted_1$5))
}
}

};
const RecommendationEvidence = /*#__PURE__*/_export_sfc(_sfc_main$6, [['__scopeId',"data-v-43a99812"]]);

const {createElementVNode:_createElementVNode$4,toDisplayString:_toDisplayString$4,createTextVNode:_createTextVNode$4,resolveComponent:_resolveComponent$4,withCtx:_withCtx$4,createVNode:_createVNode$4,unref:_unref$4,renderList:_renderList$4,Fragment:_Fragment$4,openBlock:_openBlock$4,createElementBlock:_createElementBlock$4,normalizeStyle:_normalizeStyle$1,normalizeClass:_normalizeClass$3,createCommentVNode:_createCommentVNode$4,createBlock:_createBlock$4,withKeys:_withKeys,mergeProps:_mergeProps$1} = await importShared('vue');


const _hoisted_1$4 = { class: "ar-page__pane" };
const _hoisted_2$4 = { class: "ar-page__section-head" };
const _hoisted_3$4 = { class: "d-flex align-center ga-2 flex-wrap justify-end" };
const _hoisted_4$4 = { class: "ar-page__dna" };
const _hoisted_5$3 = ["aria-label"];
const _hoisted_6$3 = {
  key: 0,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_7$3 = { class: "ar-page__profile-summary-panel" };
const _hoisted_8$3 = { class: "ar-page__profile-label" };
const _hoisted_9$3 = { class: "ar-page__profile-summary" };
const _hoisted_10$3 = { class: "ar-page__profile-metrics" };
const _hoisted_11$3 = { class: "ar-page__learning-health" };
const _hoisted_12$3 = { class: "ar-page__profile-label" };
const _hoisted_13$3 = { class: "ar-page__health-grid" };
const _hoisted_14$3 = { class: "ar-page__health-footer" };
const _hoisted_15$3 = { key: 0 };
const _hoisted_16$3 = { class: "ar-page__profile-groups" };
const _hoisted_17$3 = { class: "ar-page__profile-group" };
const _hoisted_18$3 = { class: "ar-page__profile-label" };
const _hoisted_19$3 = { class: "ar-page__chips" };
const _hoisted_20$2 = {
  key: 0,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_21$2 = { class: "ar-page__tag-editor" };
const _hoisted_22$1 = { class: "ar-page__profile-group" };
const _hoisted_23$1 = { class: "ar-page__profile-label ar-page__profile-label--negative" };
const _hoisted_24$1 = { class: "ar-page__chips" };
const _hoisted_25$1 = {
  key: 0,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_26$1 = { class: "ar-page__tag-editor" };
const _hoisted_27$1 = { class: "ar-page__profile-group" };
const _hoisted_28$1 = { class: "ar-page__profile-label" };
const _hoisted_29$1 = { class: "ar-page__chips" };
const _hoisted_30$1 = {
  key: 0,
  class: "ar-page__tag-count"
};
const _hoisted_31$1 = {
  key: 0,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_32$1 = { class: "ar-page__profile-group ar-page__profile-group--archived" };
const _hoisted_33$1 = { class: "ar-page__profile-label ar-page__profile-label--archived" };
const _hoisted_34$1 = { class: "ar-page__chips" };
const _hoisted_35$1 = {
  key: 0,
  class: "text-caption text-medium-emphasis"
};

const {computed: computed$3,reactive} = await importShared('vue');


const _sfc_main$5 = {
  __name: 'ProfilePanel',
  props: {
  state: { type: Object, required: true },
  recommendations: { type: Array, required: true },
  positiveTags: { type: Array, required: true },
  negativeTags: { type: Array, required: true },
  runAction: { type: Function, required: true },
},
  setup(__props) {

const props = __props;
const { state, runAction } = props;
const tagDrafts = reactive({ positive: '', negative: '' });
const archivedProfileTags = computed$3(() => {
  const tags = state.profile.value?.archived_profile_tags;
  return Array.isArray(tags) ? tags.filter(item => item?.tag?.trim?.()) : []
});
const questioningStateMeta = computed$3(() => ({
  exploring: { text: '探索中', color: 'info', icon: 'mdi-compass-outline' },
  stabilizing: { text: '趋于稳定', color: 'primary', icon: 'mdi-chart-timeline-variant-shimmer' },
  low_interruption: { text: '低打扰', color: 'success', icon: 'mdi-bell-sleep-outline' },
}[state.profile.value?.questioning_state] || { text: '探索中', color: 'info', icon: 'mdi-compass-outline' }));
const profileStats = computed$3(() => [
  { label: '播放样本', value: state.profile.value?.playback_count || 0, suffix: '条', icon: 'mdi-database-check-outline' },
  { label: '偏好标签', value: props.positiveTags.length, suffix: '个', icon: 'mdi-heart-outline' },
  { label: '避雷标签', value: props.negativeTags.length, suffix: '个', icon: 'mdi-shield-alert-outline' },
]);
const boardMatchTags = computed$3(() => {
  const counts = new Map();
  props.recommendations.forEach(item => {
    const tags = cleanTags(item.match_tags || []);
    tags.forEach(tag => counts.set(tag, (counts.get(tag) || 0) + 1));
  });
  return [...counts.entries()]
    .sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
    .slice(0, 10)
    .map(([tag, count]) => ({ tag, count }))
});
const profileRunId = computed$3(() => String(state.profile.value?.run_id || '').slice(0, 8) || '—');
const tasteSpectrum = computed$3(() => {
  const hits = new Map(boardMatchTags.value.map(item => [item.tag, item.count]));
  const tags = [...new Set([...props.positiveTags, ...props.negativeTags, ...hits.keys()])];
  const maxCount = Math.max(1, ...hits.values());
  return tags.map(tag => ({
    tag, count: hits.get(tag) || 0,
    width: (hits.get(tag) || 0) / maxCount * 100,
    negative: props.negativeTags.includes(tag),
    positive: props.positiveTags.includes(tag),
  }))
});
function healthCoverageText(health) {
  return ({ none: '尚无归因样本', partial: '部分阶段已覆盖', complete: '链路已覆盖' }[health?.attribution_coverage] || '归因状态未评估')
}

async function addProfileTag(kind) {
  const draft = tagDrafts[kind];
  const tag = draft.trim();
  if (!tag) return
  const applied = await runAction(
    () => state.updateProfileTag(kind, 'add', tag),
    kind === 'positive' ? '偏好标签已添加' : '避雷标签已添加',
  );
  if (applied && draft === tagDrafts[kind]) tagDrafts[kind] = '';
}

async function removeProfileTag(kind, tag) {
  await runAction(
    () => state.updateProfileTag(kind, 'remove', tag),
    kind === 'positive' ? '偏好标签已归档' : '避雷标签已归档',
  );
}

async function restoreProfileTag(item) {
  await runAction(
    () => state.updateProfileTag(item.kind, 'restore', item.tag),
    item.kind === 'positive' ? '偏好标签已恢复' : '避雷标签已恢复',
  );
}

return (_ctx, _cache) => {
  const _component_VChip = _resolveComponent$4("VChip");
  const _component_VIcon = _resolveComponent$4("VIcon");
  const _component_VAvatar = _resolveComponent$4("VAvatar");
  const _component_VCardTitle = _resolveComponent$4("VCardTitle");
  const _component_VCardSubtitle = _resolveComponent$4("VCardSubtitle");
  const _component_VCardItem = _resolveComponent$4("VCardItem");
  const _component_VDivider = _resolveComponent$4("VDivider");
  const _component_VTextField = _resolveComponent$4("VTextField");
  const _component_VBtn = _resolveComponent$4("VBtn");
  const _component_VTooltip = _resolveComponent$4("VTooltip");
  const _component_VCardText = _resolveComponent$4("VCardText");
  const _component_VCard = _resolveComponent$4("VCard");

  return (_openBlock$4(), _createElementBlock$4("section", _hoisted_1$4, [
    _createElementVNode$4("div", _hoisted_2$4, [
      _cache[6] || (_cache[6] = _createElementVNode$4("div", null, [
        _createElementVNode$4("div", { class: "ar-page__section-title" }, "用户画像"),
        _createElementVNode$4("div", { class: "ar-page__section-desc" }, "用播放样本描述偏好、避雷方向与本轮榜单命中。")
      ], -1)),
      _createElementVNode$4("div", _hoisted_3$4, [
        _createVNode$4(_component_VChip, {
          color: questioningStateMeta.value.color,
          size: "small",
          variant: "tonal",
          "prepend-icon": questioningStateMeta.value.icon
        }, {
          default: _withCtx$4(() => [
            _createTextVNode$4(_toDisplayString$4(questioningStateMeta.value.text), 1)
          ]),
          _: 1
        }, 8, ["color", "prepend-icon"]),
        _createVNode$4(_component_VChip, {
          size: "small",
          variant: "tonal",
          "prepend-icon": "mdi-clock-outline"
        }, {
          default: _withCtx$4(() => [
            _createTextVNode$4(_toDisplayString$4(_unref$4(formatTime)(_unref$4(state).profile.value?.generated_at)), 1)
          ]),
          _: 1
        })
      ])
    ]),
    _createVNode$4(_component_VCard, {
      variant: "outlined",
      class: "ar-page__section-card"
    }, {
      default: _withCtx$4(() => [
        _createVNode$4(_component_VCardItem, { class: "ar-page__profile-head" }, {
          prepend: _withCtx$4(() => [
            _createVNode$4(_component_VAvatar, {
              color: "primary",
              variant: "tonal",
              size: "44"
            }, {
              default: _withCtx$4(() => [
                _createVNode$4(_component_VIcon, { icon: "mdi-account-heart-outline" })
              ]),
              _: 1
            })
          ]),
          default: _withCtx$4(() => [
            _createVNode$4(_component_VCardTitle, { class: "text-subtitle-1 font-weight-bold" }, {
              default: _withCtx$4(() => [...(_cache[7] || (_cache[7] = [
                _createTextVNode$4("画像摘要", -1)
              ]))]),
              _: 1
            }),
            _createVNode$4(_component_VCardSubtitle, null, {
              default: _withCtx$4(() => [
                _createTextVNode$4("Emby 用户 " + _toDisplayString$4(_unref$4(state).selectedUsername.value || '—') + " · 运行 " + _toDisplayString$4(profileRunId.value), 1)
              ]),
              _: 1
            })
          ]),
          _: 1
        }),
        _createVNode$4(_component_VDivider),
        _createVNode$4(_component_VCardText, { class: "ar-page__profile-body" }, {
          default: _withCtx$4(() => [
            _createElementVNode$4("section", _hoisted_4$4, [
              _cache[8] || (_cache[8] = _createElementVNode$4("h3", null, "口味 DNA 权重分布", -1)),
              _cache[9] || (_cache[9] = _createElementVNode$4("p", null, "条长按本轮命中次数相对最多标签绘制，标签保留真实偏好与避雷方向。", -1)),
              (_openBlock$4(true), _createElementBlock$4(_Fragment$4, null, _renderList$4(tasteSpectrum.value, (item) => {
                return (_openBlock$4(), _createElementBlock$4("div", {
                  key: item.tag,
                  class: _normalizeClass$3(["ar-page__spectrum-row", { 'ar-page__spectrum-row--negative': item.negative }])
                }, [
                  _createElementVNode$4("span", null, [
                    _createTextVNode$4(_toDisplayString$4(item.tag), 1),
                    _createElementVNode$4("small", null, _toDisplayString$4(item.negative ? '避雷' : item.positive ? '偏好' : '本轮命中'), 1)
                  ]),
                  _createElementVNode$4("div", {
                    class: "ar-page__spectrum-track",
                    role: "img",
                    "aria-label": item.tag + '，本轮命中 ' + item.count + ' 部'
                  }, [
                    _createElementVNode$4("span", {
                      style: _normalizeStyle$1({ width: item.width + '%' })
                    }, null, 4)
                  ], 8, _hoisted_5$3),
                  _createElementVNode$4("strong", null, _toDisplayString$4(item.count) + " 部", 1)
                ], 2))
              }), 128)),
              (!tasteSpectrum.value.length)
                ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_6$3, "尚无画像标签或本轮命中"))
                : _createCommentVNode$4("", true)
            ]),
            _createElementVNode$4("div", _hoisted_7$3, [
              _createElementVNode$4("div", _hoisted_8$3, [
                _createVNode$4(_component_VIcon, {
                  icon: "mdi-text-box-search-outline",
                  size: "18"
                }),
                _cache[10] || (_cache[10] = _createTextVNode$4("口味摘要", -1))
              ]),
              _createElementVNode$4("div", _hoisted_9$3, _toDisplayString$4(_unref$4(state).profile.value?.summary || '尚未生成用户画像'), 1)
            ]),
            _createElementVNode$4("div", _hoisted_10$3, [
              (_openBlock$4(true), _createElementBlock$4(_Fragment$4, null, _renderList$4(profileStats.value, (stat) => {
                return (_openBlock$4(), _createElementBlock$4("div", {
                  key: stat.label,
                  class: "ar-page__profile-metric"
                }, [
                  _createVNode$4(_component_VIcon, {
                    icon: stat.icon,
                    color: "primary",
                    size: "19"
                  }, null, 8, ["icon"]),
                  _createElementVNode$4("div", null, [
                    _createElementVNode$4("strong", null, [
                      _createTextVNode$4(_toDisplayString$4(stat.value), 1),
                      _createElementVNode$4("span", null, _toDisplayString$4(stat.suffix), 1)
                    ]),
                    _createElementVNode$4("small", null, _toDisplayString$4(stat.label), 1)
                  ])
                ]))
              }), 128))
            ]),
            _createElementVNode$4("div", _hoisted_11$3, [
              _createElementVNode$4("div", _hoisted_12$3, [
                _createVNode$4(_component_VIcon, {
                  icon: "mdi-chart-timeline-variant",
                  size: "18"
                }),
                _cache[11] || (_cache[11] = _createTextVNode$4("学习健康度", -1))
              ]),
              _createElementVNode$4("div", _hoisted_13$3, [
                _createElementVNode$4("div", null, [
                  _createElementVNode$4("strong", null, _toDisplayString$4(_unref$4(state).learningHealth.value?.short_term_signal_count || 0), 1),
                  _cache[12] || (_cache[12] = _createElementVNode$4("small", null, "短期信号", -1))
                ]),
                _createElementVNode$4("div", null, [
                  _createElementVNode$4("strong", null, _toDisplayString$4(_unref$4(state).learningHealth.value?.confirmed_memory_count || 0), 1),
                  _cache[13] || (_cache[13] = _createElementVNode$4("small", null, "确认记忆", -1))
                ]),
                _createElementVNode$4("div", null, [
                  _createElementVNode$4("strong", null, _toDisplayString$4(_unref$4(state).learningHealth.value?.pending_count || 0), 1),
                  _cache[14] || (_cache[14] = _createElementVNode$4("small", null, "待确认", -1))
                ]),
                _createElementVNode$4("div", null, [
                  _createElementVNode$4("strong", null, _toDisplayString$4(_unref$4(state).learningHealth.value?.processed_count || 0), 1),
                  _cache[15] || (_cache[15] = _createElementVNode$4("small", null, "已处理", -1))
                ]),
                _createElementVNode$4("div", null, [
                  _createElementVNode$4("strong", null, _toDisplayString$4(_unref$4(state).learningHealth.value?.exposure_count || 0), 1),
                  _cache[16] || (_cache[16] = _createElementVNode$4("small", null, "有效曝光", -1))
                ])
              ]),
              _createElementVNode$4("div", _hoisted_14$3, [
                _createElementVNode$4("span", null, _toDisplayString$4(healthCoverageText(_unref$4(state).learningHealth.value)), 1),
                (_unref$4(state).learningHealth.value?.last_effective_feedback_at)
                  ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_15$3, "最近有效反馈 " + _toDisplayString$4(_unref$4(formatTime)(_unref$4(state).learningHealth.value.last_effective_feedback_at)), 1))
                  : _createCommentVNode$4("", true),
                (_unref$4(state).learningHealth.value?.attention_required)
                  ? (_openBlock$4(), _createBlock$4(_component_VChip, {
                      key: 1,
                      size: "x-small",
                      color: "warning",
                      variant: "tonal"
                    }, {
                      default: _withCtx$4(() => [
                        _createTextVNode$4(_toDisplayString$4(_unref$4(state).learningHealth.value.attention_reason || '建议检查反馈归因'), 1)
                      ]),
                      _: 1
                    }))
                  : _createCommentVNode$4("", true)
              ])
            ]),
            _createElementVNode$4("div", _hoisted_16$3, [
              _createElementVNode$4("div", _hoisted_17$3, [
                _createElementVNode$4("div", _hoisted_18$3, [
                  _createVNode$4(_component_VIcon, {
                    icon: "mdi-heart-outline",
                    size: "18"
                  }),
                  _cache[17] || (_cache[17] = _createTextVNode$4("偏好标签", -1))
                ]),
                _createElementVNode$4("div", _hoisted_19$3, [
                  (_openBlock$4(true), _createElementBlock$4(_Fragment$4, null, _renderList$4(__props.positiveTags, (tag) => {
                    return (_openBlock$4(), _createBlock$4(_component_VChip, {
                      key: tag,
                      color: "primary",
                      variant: "tonal",
                      size: "small",
                      closable: "",
                      "model-value": true,
                      "onClick:close": $event => (removeProfileTag('positive', tag))
                    }, {
                      default: _withCtx$4(() => [
                        _createTextVNode$4(_toDisplayString$4(tag), 1)
                      ]),
                      _: 2
                    }, 1032, ["onClick:close"]))
                  }), 128)),
                  (!__props.positiveTags.length)
                    ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_20$2, "暂无偏好标签"))
                    : _createCommentVNode$4("", true)
                ]),
                _createElementVNode$4("div", _hoisted_21$2, [
                  _createVNode$4(_component_VTextField, {
                    modelValue: tagDrafts.positive,
                    "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((tagDrafts.positive) = $event)),
                    label: "添加偏好标签",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": "",
                    maxlength: "20",
                    onKeyup: _cache[1] || (_cache[1] = _withKeys($event => (addProfileTag('positive')), ["enter"]))
                  }, null, 8, ["modelValue"]),
                  _createVNode$4(_component_VBtn, {
                    color: "primary",
                    variant: "tonal",
                    size: "small",
                    loading: _unref$4(state).loading.action === 'profile/tags',
                    onClick: _cache[2] || (_cache[2] = $event => (addProfileTag('positive')))
                  }, {
                    default: _withCtx$4(() => [...(_cache[18] || (_cache[18] = [
                      _createTextVNode$4("添加", -1)
                    ]))]),
                    _: 1
                  }, 8, ["loading"])
                ])
              ]),
              _createElementVNode$4("div", _hoisted_22$1, [
                _createElementVNode$4("div", _hoisted_23$1, [
                  _createVNode$4(_component_VIcon, {
                    icon: "mdi-shield-alert-outline",
                    size: "18"
                  }),
                  _cache[19] || (_cache[19] = _createTextVNode$4("避雷标签", -1))
                ]),
                _createElementVNode$4("div", _hoisted_24$1, [
                  (_openBlock$4(true), _createElementBlock$4(_Fragment$4, null, _renderList$4(__props.negativeTags, (tag) => {
                    return (_openBlock$4(), _createBlock$4(_component_VChip, {
                      key: tag,
                      color: "error",
                      variant: "tonal",
                      size: "small",
                      closable: "",
                      "model-value": true,
                      "onClick:close": $event => (removeProfileTag('negative', tag))
                    }, {
                      default: _withCtx$4(() => [
                        _createTextVNode$4(_toDisplayString$4(tag), 1)
                      ]),
                      _: 2
                    }, 1032, ["onClick:close"]))
                  }), 128)),
                  (!__props.negativeTags.length)
                    ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_25$1, "暂无避雷标签"))
                    : _createCommentVNode$4("", true)
                ]),
                _createElementVNode$4("div", _hoisted_26$1, [
                  _createVNode$4(_component_VTextField, {
                    modelValue: tagDrafts.negative,
                    "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((tagDrafts.negative) = $event)),
                    label: "添加避雷标签",
                    density: "compact",
                    variant: "outlined",
                    "hide-details": "",
                    maxlength: "20",
                    onKeyup: _cache[4] || (_cache[4] = _withKeys($event => (addProfileTag('negative')), ["enter"]))
                  }, null, 8, ["modelValue"]),
                  _createVNode$4(_component_VBtn, {
                    color: "error",
                    variant: "tonal",
                    size: "small",
                    loading: _unref$4(state).loading.action === 'profile/tags',
                    onClick: _cache[5] || (_cache[5] = $event => (addProfileTag('negative')))
                  }, {
                    default: _withCtx$4(() => [...(_cache[20] || (_cache[20] = [
                      _createTextVNode$4("添加", -1)
                    ]))]),
                    _: 1
                  }, 8, ["loading"])
                ])
              ]),
              _createElementVNode$4("div", _hoisted_27$1, [
                _createElementVNode$4("div", _hoisted_28$1, [
                  _createVNode$4(_component_VIcon, {
                    icon: "mdi-target-account",
                    size: "18"
                  }),
                  _cache[21] || (_cache[21] = _createTextVNode$4("本轮命中", -1))
                ]),
                _createElementVNode$4("div", _hoisted_29$1, [
                  (_openBlock$4(true), _createElementBlock$4(_Fragment$4, null, _renderList$4(boardMatchTags.value, (item) => {
                    return (_openBlock$4(), _createBlock$4(_component_VChip, {
                      key: item.tag,
                      color: "info",
                      variant: "tonal",
                      size: "small"
                    }, {
                      default: _withCtx$4(() => [
                        _createTextVNode$4(_toDisplayString$4(item.tag), 1),
                        (item.count > 1)
                          ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_30$1, "×" + _toDisplayString$4(item.count), 1))
                          : _createCommentVNode$4("", true)
                      ]),
                      _: 2
                    }, 1024))
                  }), 128)),
                  (!boardMatchTags.value.length)
                    ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_31$1, "暂无命中标签"))
                    : _createCommentVNode$4("", true)
                ])
              ]),
              _createElementVNode$4("div", _hoisted_32$1, [
                _createElementVNode$4("div", _hoisted_33$1, [
                  _createVNode$4(_component_VIcon, {
                    icon: "mdi-archive-outline",
                    size: "18"
                  }),
                  _cache[22] || (_cache[22] = _createTextVNode$4("归档标签", -1))
                ]),
                _createElementVNode$4("div", _hoisted_34$1, [
                  (_openBlock$4(true), _createElementBlock$4(_Fragment$4, null, _renderList$4(archivedProfileTags.value, (item) => {
                    return (_openBlock$4(), _createElementBlock$4("div", {
                      key: `${item.kind}:${item.tag}`,
                      class: "ar-page__archived-tag"
                    }, [
                      _createVNode$4(_component_VChip, {
                        color: item.kind === 'negative' ? 'error' : 'primary',
                        variant: "outlined",
                        size: "small"
                      }, {
                        default: _withCtx$4(() => [
                          _createTextVNode$4(_toDisplayString$4(item.tag) + " · " + _toDisplayString$4(item.kind === 'negative' ? '避雷' : '偏好'), 1)
                        ]),
                        _: 2
                      }, 1032, ["color"]),
                      _createVNode$4(_component_VTooltip, { text: "恢复标签" }, {
                        activator: _withCtx$4(({ props: tooltipProps }) => [
                          _createVNode$4(_component_VBtn, _mergeProps$1({ ref_for: true }, tooltipProps, {
                            icon: "mdi-restore",
                            variant: "text",
                            size: "x-small",
                            "aria-label": "恢复标签",
                            loading: _unref$4(state).loading.action === 'profile/tags',
                            onClick: $event => (restoreProfileTag(item))
                          }), null, 16, ["loading", "onClick"])
                        ]),
                        _: 2
                      }, 1024)
                    ]))
                  }), 128)),
                  (!archivedProfileTags.value.length)
                    ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_35$1, "暂无归档标签"))
                    : _createCommentVNode$4("", true)
                ])
              ])
            ])
          ]),
          _: 1
        })
      ]),
      _: 1
    })
  ]))
}
}

};
const ProfilePanel = /*#__PURE__*/_export_sfc(_sfc_main$5, [['__scopeId',"data-v-11a8718d"]]);

const {createElementVNode:_createElementVNode$3,toDisplayString:_toDisplayString$3,createTextVNode:_createTextVNode$3,resolveComponent:_resolveComponent$3,withCtx:_withCtx$3,createVNode:_createVNode$3,openBlock:_openBlock$3,createBlock:_createBlock$3,createCommentVNode:_createCommentVNode$3,renderList:_renderList$3,Fragment:_Fragment$3,createElementBlock:_createElementBlock$3,unref:_unref$3} = await importShared('vue');


const _hoisted_1$3 = { class: "ar-page__pane" };
const _hoisted_2$3 = { class: "ar-page__section-head" };
const _hoisted_3$3 = {
  key: 1,
  class: "ar-page__archive-list"
};
const _hoisted_4$3 = { class: "ar-page__archive-rank" };


const _sfc_main$4 = {
  __name: 'ArchivePanel',
  props: {
  state: { type: Object, required: true },
  archiveEntries: { type: Array, required: true },
  runAction: { type: Function, required: true },
},
  setup(__props) {



return (_ctx, _cache) => {
  const _component_VChip = _resolveComponent$3("VChip");
  const _component_VEmptyState = _resolveComponent$3("VEmptyState");
  const _component_VCardTitle = _resolveComponent$3("VCardTitle");
  const _component_VCardSubtitle = _resolveComponent$3("VCardSubtitle");
  const _component_VBtn = _resolveComponent$3("VBtn");
  const _component_VCardItem = _resolveComponent$3("VCardItem");
  const _component_VCardText = _resolveComponent$3("VCardText");
  const _component_VCard = _resolveComponent$3("VCard");

  return (_openBlock$3(), _createElementBlock$3("section", _hoisted_1$3, [
    _createElementVNode$3("div", _hoisted_2$3, [
      _cache[0] || (_cache[0] = _createElementVNode$3("div", null, [
        _createElementVNode$3("div", { class: "ar-page__section-title" }, "忽略归档"),
        _createElementVNode$3("div", { class: "ar-page__section-desc" }, "保留被忽略条目的原排名，可随时恢复推荐。")
      ], -1)),
      _createVNode$3(_component_VChip, {
        size: "small",
        variant: "tonal"
      }, {
        default: _withCtx$3(() => [
          _createTextVNode$3(_toDisplayString$3(__props.archiveEntries.length) + " 部", 1)
        ]),
        _: 1
      })
    ]),
    (!__props.archiveEntries.length)
      ? (_openBlock$3(), _createBlock$3(_component_VEmptyState, {
          key: 0,
          class: "ar-page__empty",
          icon: "mdi-archive-outline",
          title: "暂无忽略记录",
          text: "榜单中点击忽略后，条目会出现在这里。"
        }))
      : (_openBlock$3(), _createElementBlock$3("div", _hoisted_3$3, [
          (_openBlock$3(true), _createElementBlock$3(_Fragment$3, null, _renderList$3(__props.archiveEntries, (entry) => {
            return (_openBlock$3(), _createBlock$3(_component_VCard, {
              key: entry.candidate_id,
              variant: "outlined",
              class: "ar-page__archive-card"
            }, {
              default: _withCtx$3(() => [
                _createVNode$3(_component_VCardItem, null, {
                  prepend: _withCtx$3(() => [
                    _createElementVNode$3("div", _hoisted_4$3, "#" + _toDisplayString$3(entry.original_rank), 1)
                  ]),
                  append: _withCtx$3(() => [
                    _createVNode$3(_component_VBtn, {
                      size: "small",
                      variant: "tonal",
                      color: "primary",
                      class: "mr-1",
                      "prepend-icon": "mdi-backup-restore",
                      disabled: Boolean(__props.state.loading.action),
                      onClick: $event => (__props.runAction(() => __props.state.restore(entry.candidate_id), '推荐已恢复'))
                    }, {
                      default: _withCtx$3(() => [...(_cache[1] || (_cache[1] = [
                        _createTextVNode$3("恢复", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled", "onClick"]),
                    _createVNode$3(_component_VBtn, {
                      icon: "mdi-delete-outline",
                      size: "small",
                      variant: "text",
                      color: "error",
                      "aria-label": `删除归档 ${entry.candidate_id}`,
                      disabled: Boolean(__props.state.loading.action),
                      onClick: $event => (__props.runAction(() => __props.state.deleteArchive(entry.candidate_id), '归档记录已删除'))
                    }, null, 8, ["aria-label", "disabled", "onClick"])
                  ]),
                  default: _withCtx$3(() => [
                    _createVNode$3(_component_VCardTitle, { class: "text-subtitle-2 font-weight-bold" }, {
                      default: _withCtx$3(() => [
                        _createTextVNode$3(_toDisplayString$3(entry.recommendation?.title || entry.candidate_id), 1)
                      ]),
                      _: 2
                    }, 1024),
                    _createVNode$3(_component_VCardSubtitle, null, {
                      default: _withCtx$3(() => [
                        _createTextVNode$3("忽略于 " + _toDisplayString$3(_unref$3(formatTime)(entry.archived_at)), 1)
                      ]),
                      _: 2
                    }, 1024)
                  ]),
                  _: 2
                }, 1024),
                (entry.recommendation?.summary)
                  ? (_openBlock$3(), _createBlock$3(_component_VCardText, {
                      key: 0,
                      class: "ar-page__archive-summary"
                    }, {
                      default: _withCtx$3(() => [
                        _createTextVNode$3(_toDisplayString$3(entry.recommendation.summary), 1)
                      ]),
                      _: 2
                    }, 1024))
                  : _createCommentVNode$3("", true)
              ]),
              _: 2
            }, 1024))
          }), 128))
        ]))
  ]))
}
}

};
const ArchivePanel = /*#__PURE__*/_export_sfc(_sfc_main$4, [['__scopeId',"data-v-ba7baf32"]]);

const historyStageLabels = {
  probe: '依赖探测',
  playback_snapshot: '冻结播放',
  policy: '确定策略',
  profile: '生成画像',
  retrieval: 'Agent策划检索',
  candidate: '冻结候选',
  ranking: 'Agent排序',
  save: '保存榜单',
};
const historyStageStatusLabels = {
  ready: '完成', generated: '已生成', reused: '复用', cached: '使用缓存', saved: '已保存',
  success: '成功', pending: '等待', running: '进行中', stopped: '停止', failed: '失败',
  sample_insufficient: '样本不足', candidate_insufficient: '候选不足',
  recommendation_incomplete: '榜单不足', agent_failed: 'Agent失败',
  recommendation_degraded: '降级榜单',
  validation_failed: '校验失败', subscription_partial_failed: '部分订阅失败',
  profile_agent_failed: '画像生成失败', profile_validation_failed: '画像校验失败',
  policy_failed: '策略生成失败',
  policy_superseded: '偏好已更新，请重新生成',
  candidate_failed: '候选采集失败', candidate_filter_failed: '候选过滤失败',
  candidate_snapshot_failed: '候选快照失败', ranking_agent_failed: '排序生成失败',
  ranking_validation_failed: '排序校验失败', ranking_save_failed: '榜单保存失败', runtime_exception: '运行异常',
};
const historySourceLabels = {
  douban: '豆瓣', tmdb: 'TMDB', tmdb_movies: 'TMDB电影', tmdb_tv: 'TMDB剧集',
  tmdb_recommend: 'TMDB相关', bangumi: 'Bangumi', anilist: 'AniList',
};
const historyExclusionLabels = {
  invalid_or_unrecognized: '未识别', watched: '已观看', watched_completed: '已看完', library: '已入库',
  subscribed: '已订阅', disliked: '已点踩', archived: '已忽略', negative_keyword: '排除词',
  ambiguous_playback_count: '播放次数误写为看完次数',
  unsupported_playback_claim: '观看经历无法回溯',
};
const profileCacheReasonLabels = {
  disabled: '缓存已关闭',
  forced_rebuild: '本轮强制重建',
  missing: '没有可复用画像',
  profile_schema_changed: '画像结构已升级',
  retrieval_resolution_changed: '检索规则已升级',
  playback_changed: '播放记录已变化',
};
const rankingFallbackReasonLabels = {
  ranking_agent_failed: '排序调用失败',
  ranking_validation_failed: '排序格式失败',
  refill_agent_failed: '补选调用失败',
  refill_validation_failed: '补选格式失败',
  refill_insufficient: '补选数量不足',
  ranking_insufficient: '排序数量不足',
};
const historyValidationDropLabels = {
  unknown_candidate: '候选不在冻结池',
  duplicate_candidate: '候选重复',
  disliked_candidate: '已点踩',
  archived_candidate: '已忽略',
  subscribed_candidate: '已订阅',
  legacy_evidence_schema: '仍使用旧支持度字段',
  invalid_confidence: '支持度无效',
  summary_too_long: '简介超过30字',
  reason_too_long: '推荐理由超过30字',
  invalid_summary: '简介语义不完整',
  invalid_reason: '推荐理由不可信',
  ambiguous_playback_count: '播放次数误写为看完次数',
  unsupported_playback_claim: '观看经历无法回溯',
  unsupported_candidate_claim: '作品信息无法回溯',
  insufficient_match_evidence: '具体匹配证据不足',
  insufficient_verified_evidence: '可验证正向证据不足',
  missing_counter_evidence: '遗漏已存在的主要反证',
  process_or_generic_reason: '理由仍是过程描述或宽泛分类',
};
const historyAgentStageLabels = {
  profile: '画像',
  retrieval: '检索策划',
  ranking: '排序',
  refill: '补选',
};
const historyAgentStatusLabels = {
  completed: '完成',
  validation_failed: '校验失败',
  failed: '调用失败',
  pending: '未完成',
};
const historyAgentFailureClassLabels = {
  upstream_reasoning: '上游思考回传',
  upstream_http_not_found: '上游接口404',
  tool_choice_unsupported: '工具选择不兼容',
  repeated_context_read: '重复读取上下文',
  schema_validation: '结构校验',
  submission_required: '缺少提交',
  agent_output_missing: '缺少有效输出',
  host_lifecycle: '宿主生命周期',
  agent_execution: 'Agent执行',
};
const historyAgentRepairKindLabels = {
  transport: '传输修正',
  protocol: '协议修正',
  schema: '结构修正',
  submission: '提交修正',
  output: '输出修正',
};
const historyAgentSourceLabels = {
  agent_tokens: 'Agent Tokens',
  moviepilot_system: 'MoviePilot 系统',
  mixed: '混合来源',
  unknown: '来源未返回',
};
const historyTriggerLabels = {
  manual: '手动刷新',
  schedule: '周期运行',
  startup: '启动补偿',
  feedback: '反馈变化',
  exposure: '曝光后轮换',
  unknown: '未记录',
  legacy_snapshot: '历史兼容快照',
};

function formatDuration(value) {
  if (value == null || !String(value).trim()) return '—'
  const ms = Number(value);
  if (!Number.isFinite(ms) || ms < 0) return '—'
  if (ms < 1000) return `${Math.round(ms)}毫秒`
  const totalSeconds = Math.round(ms / 1000);
  if (totalSeconds < 60) return `${totalSeconds}秒`
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return seconds ? `${minutes}分${seconds}秒` : `${minutes}分钟`
}
function historyStages(run) {
  const metrics = run?.metrics || {};
  return (Array.isArray(metrics.stage_order) && metrics.stage_order.length ? metrics.stage_order : Object.keys(historyStageLabels)).map(key => ({
    key,
    title: historyStageLabels[key] || '其他阶段',
    status: historyStageStatusLabels[metrics.stage_status?.[key]] || '未记录',
    duration: formatDuration(metrics.stage_ms?.[key]),
    failed: /failed|error|insufficient|validation/i.test(String(metrics.stage_status?.[key] || '')),
  }))
}
function translateHistoryError(value) {
  let text = String(value || '');
  text = text
    .replace(/^playback probe:/i, '播放探测：')
    .replace(/^playback:/i, '播放快照：')
    .replace(/^profile:/i, '画像阶段：')
    .replace(/^candidate:/i, '候选阶段：')
    .replace(/^ranking:/i, '排序阶段：')
    .replace(/^refill:/i, '补选阶段：')
    .replace(/Agent output must be one JSON object:\s*Expecting value/gi, 'Agent 输出不是有效的 JSON 对象：内容为空或格式错误')
    .replace(/Agent output must be one JSON object/gi, 'Agent 输出不是有效的 JSON 对象')
    .replace(/Agent output must be text/gi, 'Agent 输出不是文本')
    .replace(/Expecting value/gi, '内容为空或格式错误')
    .replace(/Extra data/gi, '存在多余内容')
    .replace(/Invalid control character/gi, '包含无效控制字符')
    .replace(/Unterminated string/gi, '字符串未闭合')
    .replace(/profile_validation_failed/gi, '画像校验失败')
    .replace(/policy_superseded/gi, '偏好已更新，请重新生成')
    .replace(/ranking_validation_failed/gi, '排序校验失败')
    .replace(/candidate_insufficient/gi, '候选不足')
    .replace(/recommendation_incomplete/gi, '榜单不足')
    .replace(/ambiguous_playback_count/gi, '播放次数误写为看完次数')
    .replace(/unsupported_playback_claim/gi, '观看经历无法回溯')
    .replace(/Agent did not produce a JSON object/gi, 'Agent 输出不是有效的 JSON 对象')
    .replace(/Agent did not produce text output/gi, 'Agent 输出不是文本');
  return text
}
function historyErrorText(run) {
  const errors = Array.isArray(run?.errors) ? run.errors : [];
  if (errors.length) {
    return errors.map(error => translateHistoryError(String(error)
      .replace(/^profile attempt\s+(\d+):/i, '画像第 $1 次：')
      .replace(/^refill attempt\s+(\d+):/i, '补选第 $1 次：')
      .replace(/^attempt\s+(\d+):/i, '排序第 $1 次：')
      .replace(/^profile:/i, '画像阶段：')
      .replace(/^candidate:/i, '候选阶段：')
      .replace(/^ranking:/i, '排序阶段：')
      .replace(/^refill:/i, '补选阶段：'))).join('；')
  }
  return translateHistoryError(run?.message || '本轮没有错误')
}
function historySourceText(run) {
  const sources = run?.metrics?.candidate_source_counts || run?.metrics?.fetched_source_counts || {};
  return Object.entries(sources).map(([key, value]) => `${historySourceLabels[key] || '其他来源'} ${value}`).join('、') || '无来源统计'
}
function historyExclusionText(run) {
  const exclusions = run?.metrics?.candidate_exclusion_counts || {};
  return Object.entries(exclusions).map(([key, value]) => `${historyExclusionLabels[key] || '其他排除原因'} ${value}`).join('、') || '无'
}
function historyPlaybackStatus(value) {
  return ({ ready: '已就绪', cached: '使用缓存', disabled: '已停用', error: '失败', transient_error: '临时错误' })[value] || '状态未知'
}
function historyCandidateTimingText(run) {
  const metrics = run?.metrics || {};
  const parts = [
    ['召回', metrics.candidate_recall_ms],
    ['标准化', metrics.candidate_normalize_ms],
    ['识别', metrics.candidate_recognition_ms],
    ['筛选', metrics.candidate_filter_ms],
    ['快照', metrics.candidate_snapshot_ms],
  ].filter(([, value]) => Number.isFinite(Number(value)));
  return parts.length ? parts.map(([label, value]) => `${label} ${formatDuration(value)}`).join('；') : '未记录'
}
function historyCandidateProcessingText(run) {
  const counts = run?.metrics?.candidate_processing_counts || {};
  const parts = [
    ['召回', counts.raw],
    ['识别输入', counts.recognition_input],
    ['识别成功', counts.recognized],
    ['最终入选', counts.accepted],
  ].filter(([, value]) => Number.isFinite(Number(value)));
  return parts.length ? parts.map(([label, value]) => `${label} ${value} 条`).join('；') : '未记录'
}
function historyProfileCacheText(run) {
  const metrics = run?.metrics || {};
  if (metrics.profile_cache_status === 'hit') return '命中，复用现有画像'
  const reason = profileCacheReasonLabels[metrics.profile_cache_miss_reason];
  if (reason) return `未命中，${reason}`
  return metrics.profile_cache_status ? '未命中，原因未记录' : '未记录'
}
function historyPolicyText(run) {
  const metrics = run?.metrics || {};
  const version = String(metrics.policy_version || '').trim();
  if (!version) return '未记录'
  return `${version}；记忆版本 ${Number(metrics.policy_memory_revision || 0)}；证据 ${Number(metrics.policy_evidence_count || 0)} 项`
}
function historyAgentCalls(run) {
  const calls = Array.isArray(run?.metrics?.agent_provenance) ? run.metrics.agent_provenance : [];
  return calls.map((item, index) => {
    const provider = String(item?.selected_provider_name || item?.provider || '').trim();
    const model = String(item?.model || '').trim();
    const source = String(item?.source || 'unknown').trim();
    const status = String(item?.status || 'pending').trim();
    const failureClass = String(item?.failure_class || '').trim();
    const repairKind = String(item?.repair_kind || '').trim();
    const attempt = Number(item?.attempt || 1);
    const modelCalls = Number(item?.model_call_count || 0);
    return {
      key: `${item?.stage || item?.role || 'agent'}:${item?.attempt || index + 1}:${index}`,
      stage: historyAgentStageLabels[item?.stage] || historyAgentStageLabels[item?.role] || 'Agent',
      attempt: Number.isFinite(attempt) ? Math.max(1, attempt) : 1,
      provider: provider || (source === 'moviepilot_system' ? 'MoviePilot 系统' : source === 'agent_tokens' ? 'Agent Tokens' : '供应商未返回'),
      model: model && model !== 'unknown' ? model : '模型来源未返回',
      source: historyAgentSourceLabels[source] || '来源未返回',
      duration: formatDuration(item?.duration_ms),
      modelCalls: Number.isFinite(modelCalls) ? Math.max(0, modelCalls) : 0,
      status: historyAgentStatusLabels[status] || '状态未返回',
      failed: status === 'failed' || status === 'validation_failed',
      failure: item?.failure_reason ? translateHistoryError(item.failure_reason) : '',
      failureClass: historyAgentFailureClassLabels[failureClass] || failureClass,
      repairKind: historyAgentRepairKindLabels[repairKind] || repairKind,
      repairRecovered: item?.repair_recovered === true,
    }
  })
}
function historyModelText(run) {
  const callLabels = historyAgentCalls(run)
    .filter(item => item.model !== '模型来源未返回')
    .map(item => `${item.provider} · ${item.model}`);
  const uniqueCallLabels = [...new Set(callLabels)];
  if (uniqueCallLabels.length) return uniqueCallLabels.join(' / ')
  const provider = String(run?.metrics?.agent_provider || '').trim();
  const model = String(run?.metrics?.agent_model || '').trim();
  if (model && model !== 'unknown') return provider ? `${provider} · ${model}` : model
  return '模型来源未返回'
}
function historyRankingText(run) {
  const metrics = run?.metrics || {};
  const valid = Number(metrics.ranking_valid_count);
  const reserve = Number(metrics.ranking_reserve_count);
  const refill = Number(metrics.refill_agent_calls || 0);
  const fallback = Number(metrics.ranking_fallback_count || 0);
  const fallbackReason = rankingFallbackReasonLabels[metrics.ranking_fallback_reason] || '安全候选补位';
  if (!Number.isFinite(valid)) return '未记录'
  return `校验通过 ${valid} 条；备用 ${Number.isFinite(reserve) ? reserve : 0} 条；补选 ${refill} 次${fallback ? `；保底 ${fallback} 条（${fallbackReason}）` : ''}`
}
function historyValidationDropText(run) {
  const summarize = values => {
    if (!Array.isArray(values) || !values.length) return ''
    const counts = new Map();
    values.forEach(value => {
      const code = String(value || '').trim();
      if (code) counts.set(code, (counts.get(code) || 0) + 1);
    });
    return [...counts.entries()]
      .map(([code, count]) => `${historyValidationDropLabels[code] || '其他校验原因'} ${count}`)
      .join('、')
  };
  const initial = summarize(run?.metrics?.validation_drops);
  const refill = summarize(run?.metrics?.refill_drops);
  const parts = [];
  if (initial) parts.push(`首轮：${initial}`);
  if (refill) parts.push(`补选：${refill}`);
  return parts.join('；') || '无'
}
function historySelectionSourceText(run) {
  const metrics = run?.metrics || {};
  const counts = metrics.selection_source_counts || {};
  const agent = Number(metrics.agent_selected_count ?? counts.agent ?? 0);
  const fallback = Number(metrics.safe_fallback_selected_count ?? counts.safe_fallback ?? 0);
  return `Agent 选择 ${agent} 条；安全补位 ${fallback} 条`
}
function historyTriggerText(entry) {
  const value = String(entry?.trigger_reason || '').trim();
  return historyTriggerLabels[value] || value || '未记录'
}
function historyTournamentText(run) {
  const metrics = run?.metrics || {};
  const batches = Number(metrics.preliminary_batch_count || 0);
  const cacheHits = Number(metrics.judgment_card_cache_hit_count ?? metrics.preliminary_cache_hit_count ?? 0);
  const failed = Number(metrics.preliminary_failed_count || 0);
  return `初赛 ${batches} 批；缓存命中 ${cacheHits} 批；失败 ${failed} 批`
}
function historyTournamentTimingText(run) {
  const metrics = run?.metrics || {};
  return `初赛 ${formatDuration(metrics.preliminary_ms)}；决赛 ${formatDuration(metrics.final_ms)}`
}
function historyRepairText(run) {
  const metrics = run?.metrics || {};
  const repairs = Number(metrics.agent_repair_count || 0);
  const finalRetries = Number(metrics.final_retry_count || 0);
  return `结构修正 ${repairs} 次；决赛重试 ${finalRetries} 次`
}
function historyAgentOutcomeText(run) {
  const metrics = run?.metrics || {};
  const firstPass = Number(metrics.agent_first_pass_success_count || 0);
  const repaired = Number(metrics.agent_repair_success_count || 0);
  const failed = Number(metrics.agent_terminal_failure_count || 0);
  return `首轮成功 ${firstPass} 次；修正成功 ${repaired} 次；终止失败 ${failed} 次`
}
function historyDegradeSourceText(run) {
  const metrics = run?.metrics || {};
  const fallbackCount = Number(metrics.ranking_fallback_count || 0);
  const failedBatches = Number(metrics.preliminary_failed_count || 0);
  const safeFillCount = Number(metrics.preliminary_safe_fill_count || 0);
  if (fallbackCount > 0 || run?.status === 'recommendation_degraded') {
    const reason = rankingFallbackReasonLabels[metrics.ranking_fallback_reason] || '安全候选补位';
    return `安全降级：${reason}`
  }
  if (failedBatches > 0 || safeFillCount > 0) {
    return `部分成功：失败批次补位 ${safeFillCount} 条`
  }
  const inputSource = metrics.final_input_source === 'cached_judgments' ? '复用判断卡' : '本轮判断卡';
  return `完整成功：${inputSource}`
}

function historyWaterfall(run) {
  const stages = historyStages(run);
  const durations = stages.map(stage => {
    const ms = Number(run?.metrics?.stage_ms?.[stage.key]);
    return Number.isFinite(ms) && ms > 0 ? ms : 0
  });
  const total = durations.reduce((sum, ms) => sum + ms, 0);
  return stages.map((stage, index) => ({ ...stage, proportion: total > 0 ? durations[index] / total * 100 : 0, index }))
}

const {createElementVNode:_createElementVNode$2,unref:_unref$2,toDisplayString:_toDisplayString$2,createTextVNode:_createTextVNode$2,resolveComponent:_resolveComponent$2,withCtx:_withCtx$2,createVNode:_createVNode$2,openBlock:_openBlock$2,createBlock:_createBlock$2,createCommentVNode:_createCommentVNode$2,renderList:_renderList$2,Fragment:_Fragment$2,createElementBlock:_createElementBlock$2,normalizeStyle:_normalizeStyle,normalizeClass:_normalizeClass$2} = await importShared('vue');


const _hoisted_1$2 = { class: "ar-page__pane" };
const _hoisted_2$2 = { class: "ar-page__section-head" };
const _hoisted_3$2 = { class: "ar-page__history-list" };
const _hoisted_4$2 = { class: "ar-page__history-head" };
const _hoisted_5$2 = { class: "ar-page__history-time" };
const _hoisted_6$2 = { key: 0 };
const _hoisted_7$2 = { class: "ar-page__history-message" };
const _hoisted_8$2 = { class: "ar-page__history-metrics" };
const _hoisted_9$2 = { class: "ar-page__history-model" };
const _hoisted_10$2 = {
  key: 0,
  class: "ar-page__waterfall",
  role: "img",
  "aria-label": "各阶段实际耗时占比"
};
const _hoisted_11$2 = ["title"];
const _hoisted_12$2 = {
  key: 1,
  class: "ar-page__history-pipeline"
};
const _hoisted_13$2 = { class: "ar-page__history-footer" };
const _hoisted_14$2 = {
  key: 2,
  class: "ar-page__history-details"
};
const _hoisted_15$2 = {
  key: 0,
  class: "ar-page__history-call-row"
};
const _hoisted_16$2 = { class: "ar-page__history-agent-calls" };
const _hoisted_17$2 = { class: "ar-page__history-agent-head" };
const _hoisted_18$2 = { key: 0 };
const _hoisted_19$2 = {
  key: 1,
  class: "ar-page__history-agent-error"
};

const {computed: computed$2,ref: ref$2} = await importShared('vue');


const _sfc_main$3 = {
  __name: 'RunHistoryPanel',
  props: {
  state: { type: Object, required: true },
  page: { type: Number, required: true },
  pageSize: { type: Number, required: true },
},
  emits: ['change'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const { state } = props;
const operation = computed$2(() => state.operations['history']);
const historyPages = computed$2(() => Math.max(1, Math.ceil((state.historyMeta.value.total || 0) / props.pageSize)));
const expandedHistoryKeys = ref$2(new Set());

function historyKey(run) { return `${run?.run_id || ''}:${run?.finished_at || run?.started_at || ''}` }
function isHistoryExpanded(run) { return expandedHistoryKeys.value.has(historyKey(run)) }
function toggleHistory(run) {
  const key = historyKey(run);
  const next = new Set(expandedHistoryKeys.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  expandedHistoryKeys.value = next;
}

return (_ctx, _cache) => {
  const _component_VChip = _resolveComponent$2("VChip");
  const _component_VBtn = _resolveComponent$2("VBtn");
  const _component_VAlert = _resolveComponent$2("VAlert");
  const _component_VEmptyState = _resolveComponent$2("VEmptyState");
  const _component_VIcon = _resolveComponent$2("VIcon");
  const _component_VPagination = _resolveComponent$2("VPagination");

  return (_openBlock$2(), _createElementBlock$2("section", _hoisted_1$2, [
    _createElementVNode$2("div", _hoisted_2$2, [
      _cache[2] || (_cache[2] = _createElementVNode$2("div", null, [
        _createElementVNode$2("div", { class: "ar-page__section-title" }, "运行历史"),
        _createElementVNode$2("div", { class: "ar-page__section-desc" }, "按结果、耗时、阶段和候选统计查看每次运行。")
      ], -1)),
      _createVNode$2(_component_VChip, {
        size: "small",
        variant: "tonal"
      }, {
        default: _withCtx$2(() => [
          _createTextVNode$2(_toDisplayString$2(_unref$2(state).historyMeta.value.total || 0) + " 次", 1)
        ]),
        _: 1
      })
    ]),
    (operation.value?.error)
      ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
          key: 0,
          type: "error",
          density: "compact",
          variant: "tonal",
          class: "mb-3"
        }, {
          append: _withCtx$2(() => [
            _createVNode$2(_component_VBtn, {
              variant: "text",
              size: "small",
              onClick: _cache[0] || (_cache[0] = $event => (emit('change', __props.page)))
            }, {
              default: _withCtx$2(() => [...(_cache[3] || (_cache[3] = [
                _createTextVNode$2("重试", -1)
              ]))]),
              _: 1
            })
          ]),
          default: _withCtx$2(() => [
            _createTextVNode$2(_toDisplayString$2(operation.value.error.message) + " ", 1)
          ]),
          _: 1
        }))
      : _createCommentVNode$2("", true),
    (!_unref$2(state).history.value.length)
      ? (_openBlock$2(), _createBlock$2(_component_VEmptyState, {
          key: 1,
          class: "ar-page__empty",
          icon: "mdi-history",
          title: "暂无运行记录",
          text: "榜单生成后，这里会记录每次执行结果。"
        }))
      : (_openBlock$2(), _createElementBlock$2(_Fragment$2, { key: 2 }, [
          _createElementVNode$2("div", _hoisted_3$2, [
            (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(_unref$2(state).history.value, (run) => {
              return (_openBlock$2(), _createElementBlock$2("article", {
                key: historyKey(run),
                class: "ar-page__history-item"
              }, [
                _createElementVNode$2("div", _hoisted_4$2, [
                  _createElementVNode$2("div", _hoisted_5$2, [
                    _createVNode$2(_component_VIcon, {
                      icon: "mdi-clock-outline",
                      size: "17",
                      color: "primary"
                    }),
                    _createElementVNode$2("strong", null, _toDisplayString$2(_unref$2(formatTime)(run.finished_at || run.started_at)), 1),
                    (run.metrics?.elapsed_ms != null)
                      ? (_openBlock$2(), _createElementBlock$2("span", _hoisted_6$2, "耗时 " + _toDisplayString$2(_unref$2(formatDuration)(run.metrics.elapsed_ms)), 1))
                      : _createCommentVNode$2("", true)
                  ]),
                  _createVNode$2(_component_VChip, {
                    size: "small",
                    color: _unref$2(statusMetaFor)(run.status).color,
                    variant: "tonal"
                  }, {
                    default: _withCtx$2(() => [
                      _createTextVNode$2(_toDisplayString$2(_unref$2(statusMetaFor)(run.status).text), 1)
                    ]),
                    _: 2
                  }, 1032, ["color"])
                ]),
                _createElementVNode$2("div", _hoisted_7$2, [
                  _cache[4] || (_cache[4] = _createElementVNode$2("span", { class: "ar-page__history-message-label" }, "结果：", -1)),
                  _createTextVNode$2(_toDisplayString$2(_unref$2(translateHistoryError)(run.message || '本轮运行已记录')), 1)
                ]),
                _createElementVNode$2("div", _hoisted_8$2, [
                  _createElementVNode$2("div", null, [
                    _createElementVNode$2("strong", null, _toDisplayString$2(run.metrics?.candidate_count ?? 0), 1),
                    _cache[5] || (_cache[5] = _createElementVNode$2("span", null, "候选条目", -1))
                  ]),
                  _createElementVNode$2("div", null, [
                    _createElementVNode$2("strong", null, _toDisplayString$2(run.metrics?.final_count ?? 0), 1),
                    _cache[6] || (_cache[6] = _createElementVNode$2("span", null, "安全推荐", -1))
                  ]),
                  _createElementVNode$2("div", null, [
                    _createElementVNode$2("strong", _hoisted_9$2, _toDisplayString$2(_unref$2(historyModelText)(run)), 1),
                    _cache[7] || (_cache[7] = _createElementVNode$2("span", null, "供应商 / 模型", -1))
                  ]),
                  _createElementVNode$2("div", null, [
                    _createElementVNode$2("strong", null, _toDisplayString$2(run.metrics?.subscription_success_count ?? 0), 1),
                    _cache[8] || (_cache[8] = _createElementVNode$2("span", null, "自动订阅", -1))
                  ])
                ]),
                (_unref$2(historyStages)(run).length)
                  ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_10$2, [
                      (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(_unref$2(historyWaterfall)(run), (stage) => {
                        return (_openBlock$2(), _createElementBlock$2("span", {
                          key: stage.key,
                          style: _normalizeStyle({ width: stage.proportion + '%', '--ar-stage-index': stage.index }),
                          title: stage.title + ' · ' + stage.duration + ' · ' + stage.proportion.toFixed(1) + '%'
                        }, null, 12, _hoisted_11$2))
                      }), 128))
                    ]))
                  : _createCommentVNode$2("", true),
                (_unref$2(historyStages)(run).length)
                  ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_12$2, [
                      (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(_unref$2(historyStages)(run), (stage) => {
                        return (_openBlock$2(), _createElementBlock$2("div", {
                          key: stage.key,
                          class: _normalizeClass$2(["ar-page__history-stage", { 'ar-page__history-stage--failed': stage.failed }])
                        }, [
                          _createVNode$2(_component_VIcon, {
                            icon: stage.failed ? 'mdi-alert-circle-outline' : 'mdi-check-circle-outline',
                            color: stage.failed ? 'error' : 'success',
                            size: "17"
                          }, null, 8, ["icon", "color"]),
                          _createElementVNode$2("div", null, [
                            _createElementVNode$2("strong", null, _toDisplayString$2(stage.title), 1),
                            _createElementVNode$2("small", null, _toDisplayString$2(stage.status) + " · " + _toDisplayString$2(stage.duration), 1)
                          ])
                        ], 2))
                      }), 128))
                    ]))
                  : _createCommentVNode$2("", true),
                _createElementVNode$2("div", {
                  class: _normalizeClass$2(["ar-page__history-error", { 'ar-page__history-error--ok': !run.errors?.length && run.status === 'success' }])
                }, [
                  _createVNode$2(_component_VIcon, {
                    icon: run.errors?.length ? 'mdi-alert-outline' : 'mdi-information-outline',
                    size: "16"
                  }, null, 8, ["icon"]),
                  _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyErrorText)(run)), 1)
                ], 2),
                _createElementVNode$2("div", _hoisted_13$2, [
                  _createElementVNode$2("span", null, "来源：" + _toDisplayString$2(_unref$2(historySourceText)(run)), 1),
                  _createVNode$2(_component_VBtn, {
                    size: "x-small",
                    variant: "text",
                    "aria-expanded": isHistoryExpanded(run),
                    "append-icon": isHistoryExpanded(run) ? 'mdi-chevron-up' : 'mdi-chevron-down',
                    onClick: $event => (toggleHistory(run))
                  }, {
                    default: _withCtx$2(() => [
                      _createTextVNode$2(_toDisplayString$2(isHistoryExpanded(run) ? '收起细节' : '查看细节'), 1)
                    ]),
                    _: 2
                  }, 1032, ["aria-expanded", "append-icon", "onClick"])
                ]),
                (isHistoryExpanded(run))
                  ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_14$2, [
                      _createElementVNode$2("div", null, [
                        _cache[9] || (_cache[9] = _createElementVNode$2("span", null, "运行编号", -1)),
                        _createElementVNode$2("code", null, _toDisplayString$2(run.run_id || '—'), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[10] || (_cache[10] = _createElementVNode$2("span", null, "模型调用", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(run.metrics?.model_call_count ?? run.metrics?.agent_calls ?? 0) + " 次；画像任务 " + _toDisplayString$2(run.metrics?.profile_agent_calls ?? 0) + " 次；排序任务 " + _toDisplayString$2(run.metrics?.ranking_agent_calls ?? 0) + " 次", 1)
                      ]),
                      (_unref$2(historyAgentCalls)(run).length)
                        ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_15$2, [
                            _cache[11] || (_cache[11] = _createElementVNode$2("span", null, "调用明细", -1)),
                            _createElementVNode$2("div", _hoisted_16$2, [
                              (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(_unref$2(historyAgentCalls)(run), (call) => {
                                return (_openBlock$2(), _createElementBlock$2("div", {
                                  key: call.key,
                                  class: _normalizeClass$2(["ar-page__history-agent-call", { 'ar-page__history-agent-call--failed': call.failed }])
                                }, [
                                  _createElementVNode$2("div", _hoisted_17$2, [
                                    _createElementVNode$2("strong", null, _toDisplayString$2(call.stage) + " · 第 " + _toDisplayString$2(call.attempt) + " 次", 1),
                                    _createElementVNode$2("span", null, _toDisplayString$2(call.status), 1)
                                  ]),
                                  _createElementVNode$2("div", null, _toDisplayString$2(call.provider) + " · " + _toDisplayString$2(call.model), 1),
                                  _createElementVNode$2("small", null, _toDisplayString$2(call.source) + " · " + _toDisplayString$2(call.duration) + " · 模型调用 " + _toDisplayString$2(call.modelCalls) + " 次", 1),
                                  (call.failureClass || call.repairKind || call.repairRecovered)
                                    ? (_openBlock$2(), _createElementBlock$2("small", _hoisted_18$2, _toDisplayString$2(call.failureClass ? `原因：${call.failureClass}` : '') + _toDisplayString$2(call.repairKind ? `；${call.repairKind}` : '') + _toDisplayString$2(call.repairRecovered ? '；已恢复' : ''), 1))
                                    : _createCommentVNode$2("", true),
                                  (call.failure)
                                    ? (_openBlock$2(), _createElementBlock$2("small", _hoisted_19$2, _toDisplayString$2(call.failure), 1))
                                    : _createCommentVNode$2("", true)
                                ], 2))
                              }), 128))
                            ])
                          ]))
                        : _createCommentVNode$2("", true),
                      _createElementVNode$2("div", null, [
                        _cache[12] || (_cache[12] = _createElementVNode$2("span", null, "画像缓存", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyProfileCacheText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[13] || (_cache[13] = _createElementVNode$2("span", null, "排序策略", -1)),
                        _createElementVNode$2("code", null, _toDisplayString$2(_unref$2(historyPolicyText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[14] || (_cache[14] = _createElementVNode$2("span", null, "播放快照", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(run.metrics?.playback_count ?? 0) + " 条，" + _toDisplayString$2(_unref$2(historyPlaybackStatus)(run.metrics?.playback_status)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[15] || (_cache[15] = _createElementVNode$2("span", null, "候选耗时", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyCandidateTimingText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[16] || (_cache[16] = _createElementVNode$2("span", null, "候选处理", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyCandidateProcessingText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[17] || (_cache[17] = _createElementVNode$2("span", null, "初赛批次", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyTournamentText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[18] || (_cache[18] = _createElementVNode$2("span", null, "阶段耗时", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyTournamentTimingText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[19] || (_cache[19] = _createElementVNode$2("span", null, "修正次数", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyRepairText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[20] || (_cache[20] = _createElementVNode$2("span", null, "Agent结果", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyAgentOutcomeText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[21] || (_cache[21] = _createElementVNode$2("span", null, "降级来源", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyDegradeSourceText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[22] || (_cache[22] = _createElementVNode$2("span", null, "排序校验", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyRankingText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[23] || (_cache[23] = _createElementVNode$2("span", null, "校验丢弃", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyValidationDropText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[24] || (_cache[24] = _createElementVNode$2("span", null, "选择来源", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historySelectionSourceText)(run)), 1)
                      ]),
                      _createElementVNode$2("div", null, [
                        _cache[25] || (_cache[25] = _createElementVNode$2("span", null, "候选排除", -1)),
                        _createElementVNode$2("span", null, _toDisplayString$2(_unref$2(historyExclusionText)(run)), 1)
                      ])
                    ]))
                  : _createCommentVNode$2("", true)
              ]))
            }), 128))
          ]),
          _createVNode$2(_component_VPagination, {
            "model-value": __props.page,
            length: historyPages.value,
            density: "compact",
            "total-visible": "7",
            class: "mt-3",
            "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => (emit('change', $event)))
          }, null, 8, ["model-value", "length"])
        ], 64))
  ]))
}
}

};
const RunHistoryPanel = /*#__PURE__*/_export_sfc(_sfc_main$3, [['__scopeId',"data-v-27302058"]]);

const {createElementVNode:_createElementVNode$1,unref:_unref$1,toDisplayString:_toDisplayString$1,createTextVNode:_createTextVNode$1,resolveComponent:_resolveComponent$1,withCtx:_withCtx$1,createVNode:_createVNode$1,openBlock:_openBlock$1,createBlock:_createBlock$1,createCommentVNode:_createCommentVNode$1,renderList:_renderList$1,Fragment:_Fragment$1,createElementBlock:_createElementBlock$1,normalizeClass:_normalizeClass$1} = await importShared('vue');


const _hoisted_1$1 = { class: "ar-page__pane" };
const _hoisted_2$1 = { class: "ar-page__section-head" };
const _hoisted_3$1 = { class: "ar-page__board-history-list" };
const _hoisted_4$1 = { class: "ar-page__board-history-head" };
const _hoisted_5$1 = { class: "ar-page__history-time" };
const _hoisted_6$1 = { class: "ar-page__board-history-summary" };
const _hoisted_7$1 = { key: 0 };
const _hoisted_8$1 = { class: "ar-page__board-history-metrics" };
const _hoisted_9$1 = { key: 0 };
const _hoisted_10$1 = { key: 1 };
const _hoisted_11$1 = {
  key: 0,
  class: "ar-page__board-history-detail"
};
const _hoisted_12$1 = { class: "ar-page__poster ar-page__poster--history" };
const _hoisted_13$1 = { class: "ar-page__poster-error" };
const _hoisted_14$1 = { class: "ar-page__board-history-copy" };
const _hoisted_15$1 = { class: "ar-page__title-row" };
const _hoisted_16$1 = { class: "ar-page__media-title" };
const _hoisted_17$1 = { class: "ar-page__meta-row" };
const _hoisted_18$1 = { class: "ar-page__rank-copy" };
const _hoisted_19$1 = { class: "ar-page__copy-text" };
const _hoisted_20$1 = { class: "ar-page__rank-copy ar-page__rank-copy--muted" };
const _hoisted_21$1 = { class: "ar-page__copy-text" };

const {computed: computed$1,ref: ref$1} = await importShared('vue');


const _sfc_main$2 = {
  __name: 'BoardHistoryPanel',
  props: {
  state: { type: Object, required: true },
  page: { type: Number, required: true },
  pageSize: { type: Number, required: true },
},
  emits: ['change'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const { state } = props;
const operation = computed$1(() => state.operations['board-history']);
const boardHistoryPages = computed$1(() => Math.max(1, Math.ceil((state.boardHistoryMeta.value.total || 0) / props.pageSize)));
const expandedBoardHistoryKeys = ref$1(new Set());

function boardHistoryKey(item) {
  const board = item?.board || {};
  return `${board.run_id || ''}:${board.generated_at || ''}`
}
function boardHistoryBoard(item) { return item?.board || {} }
function boardHistoryRun(item) { return item?.run || {} }
function isBoardHistoryExpanded(item) { return expandedBoardHistoryKeys.value.has(boardHistoryKey(item)) }
function toggleBoardHistory(item) {
  const key = boardHistoryKey(item);
  const next = new Set(expandedBoardHistoryKeys.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  expandedBoardHistoryKeys.value = next;
}

return (_ctx, _cache) => {
  const _component_VChip = _resolveComponent$1("VChip");
  const _component_VAlert = _resolveComponent$1("VAlert");
  const _component_VBtn = _resolveComponent$1("VBtn");
  const _component_VEmptyState = _resolveComponent$1("VEmptyState");
  const _component_VIcon = _resolveComponent$1("VIcon");
  const _component_VImg = _resolveComponent$1("VImg");
  const _component_VPagination = _resolveComponent$1("VPagination");

  return (_openBlock$1(), _createElementBlock$1("section", _hoisted_1$1, [
    _createElementVNode$1("div", _hoisted_2$1, [
      _cache[2] || (_cache[2] = _createElementVNode$1("div", null, [
        _createElementVNode$1("div", { class: "ar-page__section-title" }, "历史榜单"),
        _createElementVNode$1("div", { class: "ar-page__section-desc" }, "只读查看每一轮生成时的完整前5名，保留当时的理由与评分。")
      ], -1)),
      _createVNode$1(_component_VChip, {
        size: "small",
        variant: "tonal"
      }, {
        default: _withCtx$1(() => [
          _createTextVNode$1(_toDisplayString$1(_unref$1(state).boardHistoryMeta.value.total || 0) + " 轮", 1)
        ]),
        _: 1
      })
    ]),
    (_unref$1(state).boardHistoryMeta.value.notice)
      ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
          key: 0,
          density: "compact",
          type: "info",
          variant: "tonal",
          class: "mb-3"
        }, {
          default: _withCtx$1(() => [
            _createTextVNode$1(_toDisplayString$1(_unref$1(state).boardHistoryMeta.value.notice), 1)
          ]),
          _: 1
        }))
      : _createCommentVNode$1("", true),
    (operation.value?.error)
      ? (_openBlock$1(), _createBlock$1(_component_VAlert, {
          key: 1,
          type: "error",
          density: "compact",
          variant: "tonal",
          class: "mb-3"
        }, {
          append: _withCtx$1(() => [
            _createVNode$1(_component_VBtn, {
              variant: "text",
              size: "small",
              onClick: _cache[0] || (_cache[0] = $event => (emit('change', __props.page)))
            }, {
              default: _withCtx$1(() => [...(_cache[3] || (_cache[3] = [
                _createTextVNode$1("重试", -1)
              ]))]),
              _: 1
            })
          ]),
          default: _withCtx$1(() => [
            _createTextVNode$1(_toDisplayString$1(operation.value.error.message) + " ", 1)
          ]),
          _: 1
        }))
      : _createCommentVNode$1("", true),
    (!_unref$1(state).boardHistory.value.length)
      ? (_openBlock$1(), _createBlock$1(_component_VEmptyState, {
          key: 2,
          class: "ar-page__empty",
          icon: "mdi-view-list-outline",
          title: "暂无历史榜单",
          text: "榜单生成后，这里会保存每一轮的完整内容。"
        }))
      : (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 3 }, [
          _createElementVNode$1("div", _hoisted_3$1, [
            (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(_unref$1(state).boardHistory.value, (entry) => {
              return (_openBlock$1(), _createElementBlock$1("article", {
                key: boardHistoryKey(entry),
                class: "ar-page__board-history-item"
              }, [
                _createElementVNode$1("div", _hoisted_4$1, [
                  _createElementVNode$1("div", _hoisted_5$1, [
                    _createVNode$1(_component_VIcon, {
                      icon: "mdi-clock-outline",
                      size: "17",
                      color: "primary"
                    }),
                    _createElementVNode$1("strong", null, _toDisplayString$1(_unref$1(formatTime)(boardHistoryRun(entry).finished_at || boardHistoryBoard(entry).generated_at)), 1),
                    _createElementVNode$1("span", null, "新推荐 " + _toDisplayString$1(entry.new_count ?? 0) + " 条", 1),
                    _createElementVNode$1("span", null, "上轮重合 " + _toDisplayString$1(entry.overlap_count ?? 0) + " 条", 1),
                    _createElementVNode$1("span", null, "回归 " + _toDisplayString$1(entry.return_count ?? entry.returning_count ?? 0) + " 条", 1)
                  ]),
                  _createVNode$1(_component_VChip, {
                    size: "small",
                    color: _unref$1(statusMetaFor)(boardHistoryBoard(entry).status || boardHistoryRun(entry).status).color,
                    variant: "tonal"
                  }, {
                    default: _withCtx$1(() => [
                      _createTextVNode$1(_toDisplayString$1(_unref$1(statusMetaFor)(boardHistoryBoard(entry).status || boardHistoryRun(entry).status).text), 1)
                    ]),
                    _: 2
                  }, 1032, ["color"])
                ]),
                _createElementVNode$1("div", _hoisted_6$1, [
                  _createElementVNode$1("span", null, _toDisplayString$1(boardHistoryBoard(entry).recommendations?.length || 0) + " 条推荐", 1),
                  (boardHistoryBoard(entry).message)
                    ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_7$1, _toDisplayString$1(boardHistoryBoard(entry).message), 1))
                    : _createCommentVNode$1("", true),
                  _createVNode$1(_component_VBtn, {
                    class: "ar-page__history-toggle",
                    size: "x-small",
                    variant: "text",
                    "aria-expanded": isBoardHistoryExpanded(entry),
                    "append-icon": isBoardHistoryExpanded(entry) ? 'mdi-chevron-up' : 'mdi-chevron-down',
                    onClick: $event => (toggleBoardHistory(entry))
                  }, {
                    default: _withCtx$1(() => [
                      _createTextVNode$1(_toDisplayString$1(isBoardHistoryExpanded(entry) ? '收起榜单' : '展开榜单'), 1)
                    ]),
                    _: 2
                  }, 1032, ["aria-expanded", "append-icon", "onClick"])
                ]),
                _createElementVNode$1("div", _hoisted_8$1, [
                  _createElementVNode$1("span", null, "触发：" + _toDisplayString$1(_unref$1(historyTriggerText)(entry)), 1),
                  _createElementVNode$1("span", null, "重合率 " + _toDisplayString$1(Math.round(Number(entry.previous_overlap_rate || 0) * 100)) + "%", 1),
                  _createElementVNode$1("span", null, "近五轮均值 " + _toDisplayString$1(Math.round(Number(entry.recent_average_overlap_rate || 0) * 100)) + "%", 1),
                  (entry.exposed)
                    ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_9$1, "已曝光 " + _toDisplayString$1(entry.exposure_count || 0) + " 次" + _toDisplayString$1(entry.interacted ? ' · 有操作' : ' · 无操作'), 1))
                    : (_openBlock$1(), _createElementBlock$1("span", _hoisted_10$1, "未确认曝光"))
                ]),
                (isBoardHistoryExpanded(entry))
                  ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_11$1, [
                      (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1((boardHistoryBoard(entry).recommendations || []).slice(0, 5), (item) => {
                        return (_openBlock$1(), _createElementBlock$1("div", {
                          key: `${boardHistoryKey(entry)}:${item.candidate_id}`,
                          class: "ar-page__board-history-rank"
                        }, [
                          _createElementVNode$1("div", {
                            class: _normalizeClass$1(["ar-page__rank", { 'ar-page__rank--top': item.rank <= 3 }])
                          }, _toDisplayString$1(item.rank), 3),
                          _createElementVNode$1("div", _hoisted_12$1, [
                            (item.poster_path)
                              ? (_openBlock$1(), _createBlock$1(_component_VImg, {
                                  key: 0,
                                  width: "100%",
                                  height: "100%",
                                  src: item.poster_path,
                                  alt: `${item.title} 海报`,
                                  cover: ""
                                }, {
                                  error: _withCtx$1(() => [
                                    _createElementVNode$1("div", _hoisted_13$1, [
                                      _createVNode$1(_component_VIcon, {
                                        icon: "mdi-image-off-outline",
                                        size: "22"
                                      })
                                    ])
                                  ]),
                                  _: 1
                                }, 8, ["src", "alt"]))
                              : (_openBlock$1(), _createBlock$1(_component_VIcon, {
                                  key: 1,
                                  icon: "mdi-image-off-outline",
                                  size: "22"
                                }))
                          ]),
                          _createElementVNode$1("div", _hoisted_14$1, [
                            _createElementVNode$1("div", _hoisted_15$1, [
                              _createElementVNode$1("div", _hoisted_16$1, _toDisplayString$1(item.title || '未命名作品'), 1),
                              _createVNode$1(_component_VChip, {
                                size: "x-small",
                                variant: "tonal"
                              }, {
                                default: _withCtx$1(() => [
                                  _createTextVNode$1(_toDisplayString$1(_unref$1(mediaTypeLabel)(item.media_type)), 1)
                                ]),
                                _: 2
                              }, 1024),
                              (item.history_state === 'new')
                                ? (_openBlock$1(), _createBlock$1(_component_VChip, {
                                    key: 0,
                                    size: "x-small",
                                    color: "success",
                                    variant: "tonal"
                                  }, {
                                    default: _withCtx$1(() => [...(_cache[4] || (_cache[4] = [
                                      _createTextVNode$1("本轮新入榜", -1)
                                    ]))]),
                                    _: 1
                                  }))
                                : (_openBlock$1(), _createBlock$1(_component_VChip, {
                                    key: 1,
                                    size: "x-small",
                                    variant: "outlined"
                                  }, {
                                    default: _withCtx$1(() => [...(_cache[5] || (_cache[5] = [
                                      _createTextVNode$1("历史再推荐", -1)
                                    ]))]),
                                    _: 1
                                  })),
                              (item.selection_source === 'returning')
                                ? (_openBlock$1(), _createBlock$1(_component_VChip, {
                                    key: 2,
                                    size: "x-small",
                                    color: "info",
                                    variant: "tonal"
                                  }, {
                                    default: _withCtx$1(() => [...(_cache[6] || (_cache[6] = [
                                      _createTextVNode$1("回归推荐", -1)
                                    ]))]),
                                    _: 1
                                  }))
                                : _createCommentVNode$1("", true)
                            ]),
                            _createElementVNode$1("div", _hoisted_17$1, [
                              _createElementVNode$1("span", null, _toDisplayString$1(item.year || '年份未知'), 1)
                            ]),
                            _createElementVNode$1("div", _hoisted_18$1, [
                              _cache[7] || (_cache[7] = _createElementVNode$1("span", { class: "ar-page__copy-label" }, "推荐：", -1)),
                              _createElementVNode$1("span", _hoisted_19$1, _toDisplayString$1(item.reason || item.summary || '暂无推荐理由'), 1)
                            ]),
                            _createElementVNode$1("div", _hoisted_20$1, [
                              _createElementVNode$1("span", _hoisted_21$1, _toDisplayString$1(_unref$1(fitScoreText)(item)), 1)
                            ])
                          ])
                        ]))
                      }), 128))
                    ]))
                  : _createCommentVNode$1("", true)
              ]))
            }), 128))
          ]),
          _createVNode$1(_component_VPagination, {
            "model-value": __props.page,
            length: boardHistoryPages.value,
            density: "compact",
            "total-visible": "7",
            class: "mt-3",
            "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => (emit('change', $event)))
          }, null, 8, ["model-value", "length"])
        ], 64))
  ]))
}
}

};
const BoardHistoryPanel = /*#__PURE__*/_export_sfc(_sfc_main$2, [['__scopeId',"data-v-6c2e7684"]]);

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,unref:_unref,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,withCtx:_withCtx,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,mergeProps:_mergeProps,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,normalizeClass:_normalizeClass,vShow:_vShow,withDirectives:_withDirectives} = await importShared('vue');


const _hoisted_1 = { class: "ar-page__toolbar-actions" };
const _hoisted_2 = { class: "ar-progress-slot" };
const _hoisted_3 = {
  key: 0,
  class: "ar-page__summary-bar"
};
const _hoisted_4 = { class: "ar-page__stat-value" };
const _hoisted_5 = { class: "ar-page__stat-label" };
const _hoisted_6 = { class: "ar-page__progress-copy" };
const _hoisted_7 = { class: "ar-page__progress-title" };
const _hoisted_8 = { class: "ar-page__progress-message" };
const _hoisted_9 = {
  key: 0,
  class: "ar-page__tabs",
  "aria-label": "详情视图"
};
const _hoisted_10 = { class: "ar-page__pane" };
const _hoisted_11 = { class: "ar-page__section-head" };
const _hoisted_12 = { class: "ar-page__section-title" };
const _hoisted_13 = { class: "ar-page__section-desc" };
const _hoisted_14 = {
  key: 0,
  class: "ar-page__ranking",
  role: "group",
  "aria-label": "推荐选片"
};
const _hoisted_15 = ["aria-pressed", "aria-label", "onClick"];
const _hoisted_16 = { class: "ar-page__poster" };
const _hoisted_17 = { class: "ar-page__poster-error" };
const _hoisted_18 = { class: "ar-page__poster-rank" };
const _hoisted_19 = { class: "ar-page__rank-main" };
const _hoisted_20 = { class: "ar-page__media-title" };
const _hoisted_21 = { class: "ar-page__meta-row" };
const _hoisted_22 = { class: "ar-page__preview" };
const _hoisted_23 = { class: "ar-page__pick-score" };
const _hoisted_24 = { class: "ar-page__hero" };
const _hoisted_25 = {
  key: 2,
  class: "ar-page__hero-scrim",
  "aria-hidden": "true"
};
const _hoisted_26 = { class: "ar-page__hero-feature" };
const _hoisted_27 = { class: "ar-page__feature-poster" };
const _hoisted_28 = { class: "ar-page__poster-error" };
const _hoisted_29 = { class: "ar-page__poster-rank" };
const _hoisted_30 = { class: "ar-page__hero-head" };
const _hoisted_31 = { class: "ar-page__hero-meta" };
const _hoisted_32 = { class: "ar-page__hero-badges" };
const _hoisted_33 = { class: "ar-page__hero-content" };
const _hoisted_34 = { class: "ar-page__curator" };
const _hoisted_35 = { class: "ar-page__curator-body" };
const _hoisted_36 = { class: "ar-page__curator-head" };
const _hoisted_37 = { class: "ar-page__curator-copy" };
const _hoisted_38 = { class: "ar-page__copy-text ar-page__copy-text--reason" };
const _hoisted_39 = { class: "ar-page__intro" };
const _hoisted_40 = { class: "ar-page__copy-text ar-page__copy-text--intro" };
const _hoisted_41 = { class: "ar-page__rank-actions" };
const _hoisted_42 = {
  key: 0,
  class: "ar-page__analysis-score"
};
const _hoisted_43 = {
  key: 3,
  class: "ar-filmstrip",
  role: "group",
  "aria-label": "本轮精选前 5 名，方向键可切换"
};
const _hoisted_44 = ["aria-pressed", "aria-label", "onClick"];
const _hoisted_45 = { class: "ar-filmstrip__thumb" };
const _hoisted_46 = { class: "ar-filmstrip__rank" };
const _hoisted_47 = { class: "ar-filmstrip__score" };
const _hoisted_48 = { class: "ar-filmstrip__info" };
const _hoisted_49 = {
  key: 2,
  class: "ar-taste-ribbon"
};
const _hoisted_50 = { class: "ar-taste-ribbon__tags" };
const _hoisted_51 = { key: 0 };
const {computed,nextTick,onBeforeUnmount,onMounted,ref,watch} = await importShared('vue');

const historyPageSize = 10;
const boardHistoryPageSize = 10;

const _sfc_main$1 = {
  __name: 'Page',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  nativeSubscribe: { type: Function, default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
  showClose: { type: Boolean, default: true },
  show_switch: { type: Boolean, default: true },
  surface: { type: String, default: 'detail' },
},
  emits: ['switch', 'close', 'layout'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const emit = __emit;
const state = useAgentRankState(props.api, props.pluginId);

const activeTab = ref('board');
const viewMode = ref(props.surface === 'discovery' ? 'discovery' : 'detail');
const selectedIndex = ref(0);
const contentPane = ref(null);
const focusedAnalysis = ref(null);
const analysisLoading = ref(false);
const analysisError = ref(null);
const analysisRetry = ref(0);
const analysisRequests = new Map();
const criticContext = ref('');
const moreMenu = ref(false);
const snackbar = ref({ show: false, message: '', color: 'success' });
const historyPage = ref(1);
const boardHistoryPage = ref(1);
const initialized = ref(false);
const pageRefreshing = ref(false);
const analysisDialog = ref(false);
const commentDialog = ref(false);
const criticDialog = ref(false);
const pendingDialog = ref(false);
const selectedAnalysisItem = ref(null);
const selectedJudgment = ref(null);
const recommendationCards = ref([]);
let conversationStatusTimer = null;
let runProgressTimer = null;
let exposureObserver = null;
let pageUnmounted = false;
let profileRevision = 0;
function captureProfile() {
  const revision = profileRevision;
  return () => !pageUnmounted && profileRevision === revision
}

const recommendations = computed(() => state.board.value?.recommendations?.slice(0, 5) || []);
const selectedItem = computed(() => recommendations.value[selectedIndex.value] || null);
const heroImage = computed(() => selectedItem.value?.backdrop_path || selectedItem.value?.poster_path || '');
const agentName = computed(() => state.agentDisplayName.value || '克里斯蒂娜');
const criticUnreadCount = computed(() => Number(state.conversationStatus.value?.unread_count || 0));
const archiveEntries = computed(() => state.overview.value?.archive?.entries || []);
const positiveTags = computed(() => cleanTags(state.profile.value?.tags));
const negativeTags = computed(() => cleanTags(state.profile.value?.negative_tags));

function selectItem(index) {
  selectedIndex.value = Math.max(0, Math.min(index, recommendations.value.length - 1));
  const item = selectedItem.value;
  if (item) void state.recordRecommendationDetailOpened(item.candidate_id);
}
function switchView() {
  viewMode.value = viewMode.value === 'discovery' ? 'detail' : 'discovery';
  if (viewMode.value === 'discovery') activeTab.value = 'board';
  void nextTick(() => { if (contentPane.value) contentPane.value.scrollTop = 0; });
}
function openWorkbench(tab = 'board') {
  viewMode.value = 'detail';
  activeTab.value = tab;
  void nextTick(() => { if (contentPane.value) contentPane.value.scrollTop = 0; });
  if (tab === 'board' && selectedItem.value) void state.recordRecommendationDetailOpened(selectedItem.value.candidate_id);
}
function openEvidenceComment(judgment) {
  if (!selectedItem.value?.analysis_id) return
  selectedAnalysisItem.value = selectedItem.value;
  openAnalysisComment(judgment);
}
function discussSelected() {
  const item = selectedItem.value;
  criticContext.value = item ? '聊聊《' + item.title + '》，为什么把它排在第 ' + (item.rank || selectedIndex.value + 1) + ' 名？' : '';
  criticDialog.value = true;
}
function handleFilmstripKey(event) {
  if (viewMode.value !== 'discovery' || !recommendations.value.length || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  if ([analysisDialog, commentDialog, criticDialog, pendingDialog, moreMenu].some(dialog => dialog.value)) return
  if (event.isComposing || event.target?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="dialog"], [role="menu"], [role="combobox"], [role="slider"], [role="listbox"], [role="spinbutton"]')) return
  if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return
  event.preventDefault();
  selectItem((selectedIndex.value + (event.key === 'ArrowRight' ? 1 : -1) + recommendations.value.length) % recommendations.value.length);
  void nextTick(() => {
    const card = recommendationCards.value[selectedIndex.value];
    if (pageUnmounted) return
    if (event.target?.closest?.('.ar-filmstrip')) card?.querySelector?.('button')?.focus({ preventScroll: true });
    if (card?.scrollIntoView) card.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });
}

const detailStats = computed(() => [
  { label: '榜单条目', value: recommendations.value.length, suffix: '部', icon: 'mdi-format-list-numbered' },
  { label: '画像样本', value: state.profile.value?.playback_count || 0, suffix: '条', icon: 'mdi-account-heart-outline' },
  { label: '忽略归档', value: archiveEntries.value.length, suffix: '部', icon: 'mdi-archive-outline' },
]);
const tabs = [
  { key: 'board', title: '推荐榜单', icon: 'mdi-format-list-numbered' },
  { key: 'profile', title: '用户画像', icon: 'mdi-account-heart-outline' },
  { key: 'archive', title: '忽略归档', icon: 'mdi-archive-outline' },
  { key: 'history', title: '运行历史', icon: 'mdi-history' },
  { key: 'board-history', title: '历史榜单', icon: 'mdi-view-list-outline' },
];

async function initialize() {
  try {
    await state.loadOptions();
    if (pageUnmounted) return
    initialized.value = true;
    const current = captureProfile();
    if (state.selectedProfileId.value) {
      await Promise.all([
        state.loadProfileData(),
        state.loadRunProgress(),
        state.loadPendingCenter(),
        state.loadConversationStatus(),
      ]);
      if (!current()) return
      const progress = state.runProgress.value;
      if (!progress?.active && progress?.run_id && state.board.value?.run_id !== progress.run_id) {
        await state.loadProfileData(state.selectedProfileId.value, { force: true });
      }
    }
  } catch (_) {
    // 共享状态承载错误。
  } finally {
    if (!pageUnmounted) initialized.value = true;
    scheduleConversationStatusPoll();
    scheduleRunProgressPoll(1000, true);
  }
}

function stopConversationStatusPoll() {
  if (conversationStatusTimer !== null) window.clearTimeout(conversationStatusTimer);
  conversationStatusTimer = null;
}

function scheduleConversationStatusPoll() {
  stopConversationStatusPoll();
  if (pageUnmounted || !initialized.value || !state.selectedProfileId.value) return
  const delay = state.conversationStatus.value?.has_pending ? 2000 : 15000;
  conversationStatusTimer = window.setTimeout(pollConversationStatus, delay);
}

async function pollConversationStatus() {
  stopConversationStatusPoll();
  const current = captureProfile();
  try { await state.loadConversationStatus(); } catch (_) { /* 轻量状态错误不打断主页面。 */ }
  if (current()) scheduleConversationStatusPoll();
}

function stopRunProgressPoll() {
  if (runProgressTimer !== null) window.clearTimeout(runProgressTimer);
  runProgressTimer = null;
}

function scheduleRunProgressPoll(delay = 1000, force = false) {
  stopRunProgressPoll();
  if (
    pageUnmounted
    || !initialized.value
    || !state.selectedProfileId.value
    || (!force && !state.runProgress.value?.active)
  ) return
  runProgressTimer = window.setTimeout(pollRunProgress, delay);
}

async function pollRunProgress() {
  stopRunProgressPoll();
  const profileId = state.selectedProfileId.value;
  const current = captureProfile();
  const wasActive = Boolean(state.runProgress.value?.active);
  try {
    const progress = await state.loadRunProgress(profileId);
    if (!current() || !progress) return
    if (wasActive && !progress?.active && state.selectedProfileId.value === profileId) {
      await state.loadProfileData(profileId, { force: true });
      if (!current()) return
      if (activeTab.value === 'history') await state.loadHistory(historyPage.value, historyPageSize);
      if (activeTab.value === 'board-history') await state.loadBoardHistory(boardHistoryPage.value, boardHistoryPageSize);
      if (!current()) return
      const completed = ['success', 'recommendation_incomplete', 'recommendation_degraded'].includes(progress?.status);
      snackbar.value = {
        show: true,
        message: progress?.message || (completed ? '榜单生成已完成' : '榜单生成未完成'),
        color: completed ? 'success' : 'error',
      };
    }
  } catch (_) {
    if (current()) scheduleRunProgressPoll(2000, true);
    return
  }
  scheduleRunProgressPoll();
}

async function refreshPageData() {
  if (pageRefreshing.value) return
  const current = captureProfile();
  pageRefreshing.value = true;
  const profileId = state.selectedProfileId.value;
  try {
    await state.loadOptions({ force: true });
    if (!current() || state.selectedProfileId.value !== profileId) return
    if (profileId) {
      await Promise.all([
        state.loadProfileData(profileId, { force: true }),
        state.loadRunProgress(profileId),
        state.loadPendingCenter(),
        state.loadConversationStatus(),
      ]);
      if (!current() || state.selectedProfileId.value !== profileId) return
      if (activeTab.value === 'history') await state.loadHistory(historyPage.value, historyPageSize);
      if (activeTab.value === 'board-history') await state.loadBoardHistory(boardHistoryPage.value, boardHistoryPageSize);
    }
    if (!current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: '页面数据已刷新', color: 'success' };
    scheduleRunProgressPoll();
  } catch (error) {
    if (isApiRequestCancellation(error) || !current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: error?.message || '页面数据刷新失败', color: 'error' };
  } finally {
    pageRefreshing.value = false;
  }
}

async function handleRefresh() {
  if (state.isRunning.value || state.loading.action || !state.selectedProfileId.value) return
  const profileId = state.selectedProfileId.value;
  const current = captureProfile();
  try {
    const result = await state.refresh();
    if (!result || !current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = {
      show: true,
      message: result?.message || '榜单生成已开始',
      color: 'success',
    };
    scheduleRunProgressPoll(250);
  } catch (error) {
    if (isApiRequestCancellation(error) || !current() || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: error?.message || '榜单生成启动失败', color: 'error' };
  }
}

async function runAction(action, successMessage) {
  if (pageUnmounted || state.loading.action) return false
  const current = captureProfile();
  try {
    const result = await action();
    if (!result || !current()) return false
    snackbar.value = { show: true, message: result?.message || successMessage, color: 'success' };
    return true
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return false
    snackbar.value = { show: true, message: error?.message || '操作失败', color: 'error' };
  }
}

async function changeHistoryPage(page) {
  historyPage.value = page;
  try { await state.loadHistory(page, historyPageSize); } catch (_) { /* 错误已保存 */ }
}

async function changeBoardHistoryPage(page) {
  boardHistoryPage.value = page;
  try { await state.loadBoardHistory(page, boardHistoryPageSize); } catch (_) { /* 错误已保存 */ }
}

function openAnalysis(item) {
  void state.recordRecommendationDetailOpened(item?.candidate_id);
  selectedAnalysisItem.value = item;
  selectedJudgment.value = null;
  analysisDialog.value = true;
}

function stopExposureObserver() {
  if (exposureObserver) exposureObserver.disconnect();
  exposureObserver = null;
}

async function observeRecommendationExposure() {
  await nextTick();
  stopExposureObserver();
  if (pageUnmounted || (viewMode.value !== 'discovery' && activeTab.value !== 'board') || !recommendations.value.length) return
  const current = captureProfile();
  const runId = state.board.value?.run_id;
  const revision = state.board.value?.revision;
  const candidateIds = recommendations.value.map(item => item.candidate_id).filter(Boolean);
  if (!candidateIds.length) return
  function reportExposure() {
    if (!current() || state.board.value?.run_id !== runId || state.board.value?.revision !== revision) return
    if (viewMode.value !== 'discovery' && activeTab.value !== 'board') return
    void state.recordBoardExposure(candidateIds).catch(() => { /* 共享状态记录曝光失败，浏览不受影响。 */ });
  }
  if (typeof window === 'undefined' || typeof window.IntersectionObserver !== 'function') {
    reportExposure();
    return
  }
  const observer = new window.IntersectionObserver(entries => {
    if (observer !== exposureObserver) return
    if (!entries.some(entry => entry.isIntersecting && entry.intersectionRatio >= 0.25)) return
    stopExposureObserver();
    reportExposure();
  }, { threshold: [0.25] });
  exposureObserver = observer;
  recommendationCards.value.filter(Boolean).forEach(element => observer.observe(element));
}

function openAnalysisComment(judgment) {
  selectedJudgment.value = judgment;
  commentDialog.value = true;
}

async function refreshPending() {
  try { await state.loadPendingCenter(); } catch (_) { /* 待处理面板提供重试。 */ }
}

function showFeedbackResult(message) {
  snackbar.value = { show: true, message, color: 'success' };
}

watch(state.selectedProfileId, async (value, oldValue) => {
  if (!initialized.value || !value || value === oldValue) return
  const current = captureProfile();
  const reads = [state.loadProfileData(value), state.loadRunProgress(value), state.loadPendingCenter(), state.loadConversationStatus()];
  if (activeTab.value === 'history') reads.push(changeHistoryPage(1));
  if (activeTab.value === 'board-history') reads.push(changeBoardHistoryPage(1));
  await Promise.allSettled(reads);
  if (!current()) return
  scheduleConversationStatusPoll();
  scheduleRunProgressPoll(1000, true);
});

watch(activeTab, async value => {
  if (value === 'history') await changeHistoryPage(1);
  if (value === 'board-history') await changeBoardHistoryPage(1);
});
watch(viewMode, () => { void observeRecommendationExposure(); });

watch(
  () => `${activeTab.value}:${state.board.value?.run_id || ''}:${state.board.value?.revision || 0}:${recommendations.value.length}`,
  () => { void observeRecommendationExposure(); },
  { immediate: true },
);

watch(() => recommendations.value.length, length => {
  selectedIndex.value = Math.max(0, Math.min(selectedIndex.value, length - 1));
}, { flush: 'sync' });
watch(state.selectedProfileId, () => {
  profileRevision += 1;
  stopExposureObserver();
  stopRunProgressPoll();
  stopConversationStatusPoll();
  historyPage.value = 1;
  boardHistoryPage.value = 1;
  snackbar.value.show = false;
  selectedIndex.value = 0;
  analysisRequests.clear();
  focusedAnalysis.value = null;
  analysisError.value = null;
  analysisLoading.value = false;
  selectedAnalysisItem.value = null;
  selectedJudgment.value = null;
  criticContext.value = '';
  for (const dialog of [analysisDialog, commentDialog, criticDialog, pendingDialog]) dialog.value = false;
}, { flush: 'sync' });
watch(() => props.surface, value => {
  viewMode.value = value === 'discovery' ? 'discovery' : 'detail';
});
watch(
  () => [state.selectedProfileId.value, state.board.value?.run_id, selectedItem.value?.candidate_id, selectedItem.value?.analysis_id, analysisRetry.value],
  async ([profileId, runId, candidateId, analysisId], _old, onCleanup) => {
    let current = true;
    onCleanup(() => { current = false; });
    focusedAnalysis.value = null;
    analysisError.value = null;
    analysisLoading.value = false;
    if (!profileId || !candidateId || !analysisId || pageUnmounted) return
    const key = JSON.stringify([profileId, runId, candidateId, analysisId]);
    analysisLoading.value = true;
    try {
      if (!analysisRequests.has(key)) {
        const request = state.loadAnalysis(candidateId, analysisId).catch(error => {
          if (analysisRequests.get(key) === request) analysisRequests.delete(key);
          throw error
        });
        analysisRequests.set(key, request);
        if (analysisRequests.size > 10) analysisRequests.delete(analysisRequests.keys().next().value);
      }
      const result = await analysisRequests.get(key);
      if (!current || pageUnmounted || state.selectedProfileId.value !== profileId) return
      focusedAnalysis.value = result;
      if (!result) analysisRequests.delete(key);
    } catch (error) {
      if (!current || pageUnmounted || state.selectedProfileId.value !== profileId) return
      if (!isApiRequestCancellation(error)) analysisError.value = error;
    } finally {
      if (current && !pageUnmounted) analysisLoading.value = false;
    }
  },
  { immediate: true },
);
function retryFocusedAnalysis() {
  const item = selectedItem.value;
  analysisRequests.delete(JSON.stringify([state.selectedProfileId.value, state.board.value?.run_id, item?.candidate_id, item?.analysis_id]));
  analysisRetry.value += 1;
}

onMounted(() => {
  emit('layout', { maxWidth: '84rem' });
  pageUnmounted = false;
  initialize();
});
onBeforeUnmount(() => {
  pageUnmounted = true;
  analysisRequests.clear();
  stopConversationStatusPoll();
  stopRunProgressPoll();
  stopExposureObserver();
});
function handleBack() {
  for (const dialog of [commentDialog, criticDialog, analysisDialog, pendingDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
__expose({ handleBack });

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VBadge = _resolveComponent("VBadge");
  const _component_VListItem = _resolveComponent("VListItem");
  const _component_VList = _resolveComponent("VList");
  const _component_VMenu = _resolveComponent("VMenu");
  const _component_VToolbar = _resolveComponent("VToolbar");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VProgressCircular = _resolveComponent("VProgressCircular");
  const _component_VListItemTitle = _resolveComponent("VListItemTitle");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VSkeletonLoader = _resolveComponent("VSkeletonLoader");
  const _component_VEmptyState = _resolveComponent("VEmptyState");
  const _component_VImg = _resolveComponent("VImg");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("div", {
    class: _normalizeClass(["ar-page", { 'ar-page--app': !__props.showClose }]),
    onKeydown: handleFilmstripKey
  }, [
    _createVNode(_component_VToolbar, {
      density: "comfortable",
      height: "64",
      class: "ar-page__toolbar"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VIcon, {
          icon: "mdi-brain",
          size: "20",
          class: "ms-3 me-2 ar-page__icon"
        }),
        _cache[20] || (_cache[20] = _createElementVNode("div", { class: "ar-page__heading" }, [
          _createElementVNode("div", { class: "ar-page__title" }, "Agent榜单中心")
        ], -1)),
        (_unref(state).selectedProfileId.value)
          ? (_openBlock(), _createBlock(_component_VChip, {
              key: 0,
              size: "small",
              variant: "tonal",
              class: "ar-page__profile-pill"
            }, {
              default: _withCtx(() => [
                _createTextVNode(_toDisplayString(_unref(state).selectedIdentity.value?.username || _unref(state).selectedProfileId.value), 1)
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        _createVNode(_component_VSpacer),
        _createVNode(_component_VBtn, {
          variant: "tonal",
          size: "small",
          class: "ar-page__view-switch",
          "aria-label": viewMode.value === 'discovery' ? '切换到双栏工作台视图' : '切换到影院发现视图',
          onClick: switchView
        }, {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(viewMode.value === 'discovery' ? '工作台视图' : '影院视图'), 1)
          ]),
          _: 1
        }, 8, ["aria-label"]),
        _createElementVNode("div", _hoisted_1, [
          _createVNode(_component_VBadge, {
            content: criticUnreadCount.value > 99 ? '99+' : criticUnreadCount.value,
            "model-value": !criticDialog.value && criticUnreadCount.value > 0,
            color: "error",
            class: "ar-page__critic-badge"
          }, {
            default: _withCtx(() => [
              _createVNode(_component_VBtn, {
                class: "ar-page__icon-btn",
                icon: "mdi-forum-outline",
                variant: "text",
                size: "40",
                title: '对话 · ' + agentName.value,
                "aria-label": criticUnreadCount.value > 0 ? '打开 ' + agentName.value + '，' + criticUnreadCount.value + ' 条未读回复' : '打开 ' + agentName.value,
                onClick: _cache[0] || (_cache[0] = $event => (criticDialog.value = true))
              }, null, 8, ["title", "aria-label"])
            ]),
            _: 1
          }, 8, ["content", "model-value"]),
          _createVNode(_component_VBadge, {
            content: (_unref(state).pendingCenter.value?.total || 0) > 99 ? '99+' : (_unref(state).pendingCenter.value?.total || 0),
            "model-value": Boolean(_unref(state).pendingCenter.value?.total),
            color: "warning",
            class: "ar-page__pending-badge"
          }, {
            default: _withCtx(() => [
              _createVNode(_component_VBtn, {
                class: "ar-page__icon-btn",
                icon: "mdi-inbox-outline",
                variant: "text",
                size: "40",
                title: "待处理",
                "aria-label": '打开待处理中心，' + (_unref(state).pendingCenter.value?.total || 0) + ' 项待处理',
                onClick: _cache[1] || (_cache[1] = $event => (pendingDialog.value = true))
              }, null, 8, ["aria-label"])
            ]),
            _: 1
          }, 8, ["content", "model-value"]),
          _createVNode(_component_VMenu, {
            modelValue: moreMenu.value,
            "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((moreMenu).value = $event)),
            location: "bottom end",
            "max-width": "calc(100vw - 24px)"
          }, {
            activator: _withCtx(({ props: menuProps }) => [
              _createVNode(_component_VBtn, _mergeProps({ class: "ar-page__icon-btn" }, menuProps, {
                icon: "mdi-dots-horizontal",
                variant: "text",
                size: "40",
                title: "更多",
                "aria-label": "更多操作"
              }), null, 16)
            ]),
            default: _withCtx(() => [
              _createVNode(_component_VList, {
                density: "compact",
                "min-width": "240",
                "aria-label": "榜单更多操作"
              }, {
                default: _withCtx(() => [
                  _createVNode(_component_VListItem, {
                    "prepend-icon": "mdi-refresh",
                    title: "刷新页面数据",
                    disabled: pageRefreshing.value,
                    onClick: refreshPageData
                  }, null, 8, ["disabled"]),
                  _createVNode(_component_VListItem, {
                    "prepend-icon": "mdi-auto-fix",
                    title: "生成新榜单",
                    disabled: _unref(state).isRunning.value || Boolean(_unref(state).loading.action) || !_unref(state).selectedProfileId.value,
                    onClick: handleRefresh
                  }, null, 8, ["disabled"]),
                  (_unref(state).identities.value.length > 1)
                    ? (_openBlock(), _createBlock(_component_VMenu, {
                        key: 0,
                        location: "bottom start",
                        "max-width": "calc(100vw - 24px)"
                      }, {
                        activator: _withCtx(({ props: profileMenuProps }) => [
                          _createVNode(_component_VListItem, _mergeProps(profileMenuProps, {
                            "prepend-icon": "mdi-account-switch-outline",
                            title: '切换画像 · ' + (_unref(state).selectedIdentity.value?.username || '当前用户'),
                            "append-icon": "mdi-chevron-down"
                          }), null, 16, ["title"])
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VList, {
                            density: "compact",
                            "aria-label": "切换 Emby 画像身份"
                          }, {
                            default: _withCtx(() => [
                              (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(state).identityOptions.value, (identity) => {
                                return (_openBlock(), _createBlock(_component_VListItem, {
                                  key: identity.value,
                                  title: identity.title,
                                  active: identity.value === _unref(state).selectedProfileId.value,
                                  onClick: $event => (_unref(state).selectedProfileId.value = identity.value)
                                }, null, 8, ["title", "active", "onClick"]))
                              }), 128))
                            ]),
                            _: 1
                          })
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode("", true),
                  (props.show_switch)
                    ? (_openBlock(), _createBlock(_component_VListItem, {
                        key: 1,
                        "prepend-icon": "mdi-cog-outline",
                        title: "插件设置",
                        onClick: _cache[2] || (_cache[2] = $event => (emit('switch', _unref(state).options.value?.config || {})))
                      }))
                    : _createCommentVNode("", true)
                ]),
                _: 1
              })
            ]),
            _: 1
          }, 8, ["modelValue"]),
          (__props.showClose)
            ? (_openBlock(), _createBlock(_component_VBtn, {
                key: 0,
                class: "ar-page__icon-btn",
                icon: "mdi-close",
                variant: "text",
                size: "40",
                title: "关闭",
                "aria-label": "关闭详情",
                onClick: _cache[4] || (_cache[4] = $event => (emit('close')))
              }))
            : _createCommentVNode("", true)
        ])
      ]),
      _: 1
    }),
    _createElementVNode("div", _hoisted_2, [
      (pageRefreshing.value || _unref(state).loading.data)
        ? (_openBlock(), _createBlock(_component_VProgressLinear, {
            key: 0,
            indeterminate: "",
            color: "primary",
            height: "2"
          }))
        : _createCommentVNode("", true)
    ]),
    _createVNode(_component_VDivider),
    (viewMode.value === 'detail' || _unref(state).runProgress.value?.active)
      ? (_openBlock(), _createElementBlock("div", _hoisted_3, [
          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(detailStats.value, (stat) => {
            return (_openBlock(), _createElementBlock("div", {
              key: stat.label,
              class: "ar-page__stat"
            }, [
              _createVNode(_component_VIcon, {
                icon: stat.icon,
                color: "primary",
                size: "20"
              }, null, 8, ["icon"]),
              _createElementVNode("div", null, [
                _createElementVNode("div", _hoisted_4, [
                  _createTextVNode(_toDisplayString(stat.value), 1),
                  _createElementVNode("span", null, _toDisplayString(stat.suffix), 1)
                ]),
                _createElementVNode("div", _hoisted_5, _toDisplayString(stat.label), 1)
              ])
            ]))
          }), 128)),
          (_unref(state).runProgress.value?.active)
            ? (_openBlock(), _createElementBlock("div", {
                key: 0,
                class: _normalizeClass(["ar-page__progress", { 'ar-page__progress--agent': _unref(state).runProgress.value?.agent_active }]),
                "aria-live": "polite"
              }, [
                _createVNode(_component_VProgressCircular, {
                  indeterminate: "",
                  color: "primary",
                  size: "22",
                  width: "2"
                }),
                _createElementVNode("div", _hoisted_6, [
                  _createElementVNode("div", _hoisted_7, _toDisplayString(agentName.value), 1),
                  _createElementVNode("div", _hoisted_8, _toDisplayString(_unref(state).runProgress.value?.message || '正在生成榜单'), 1)
                ])
              ], 2))
            : _createCommentVNode("", true),
          (_unref(state).isRunning.value)
            ? (_openBlock(), _createBlock(_component_VChip, {
                key: 1,
                color: "primary",
                variant: "tonal",
                size: "small",
                "prepend-icon": "mdi-loading",
                class: "ar-page__runtime-chip"
              }, {
                default: _withCtx(() => [
                  _createTextVNode(_toDisplayString(_unref(state).runProgress.value?.stage_index ? `${_unref(state).runProgress.value.stage_index}/${_unref(state).runProgress.value.stage_total}` : '准备中'), 1)
                ]),
                _: 1
              }))
            : _createCommentVNode("", true)
        ]))
      : _createCommentVNode("", true),
    _createElementVNode("div", {
      class: _normalizeClass(["ar-page__workspace", { 'ar-page__workspace--discovery': viewMode.value === 'discovery' }])
    }, [
      (viewMode.value === 'detail')
        ? (_openBlock(), _createElementBlock("nav", _hoisted_9, [
            _createVNode(_component_VList, {
              density: "compact",
              nav: "",
              class: "ar-page__tab-list"
            }, {
              default: _withCtx(() => [
                (_openBlock(), _createElementBlock(_Fragment, null, _renderList(tabs, (tab) => {
                  return _createVNode(_component_VListItem, {
                    key: tab.key,
                    active: activeTab.value === tab.key,
                    color: "primary",
                    rounded: "lg",
                    class: "ar-page__tab",
                    "aria-current": activeTab.value === tab.key ? 'page' : undefined,
                    onClick: $event => (activeTab.value = tab.key)
                  }, {
                    prepend: _withCtx(() => [
                      _createVNode(_component_VIcon, {
                        icon: tab.icon,
                        size: "18"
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
                  }, 1032, ["active", "aria-current", "onClick"])
                }), 64))
              ]),
              _: 1
            })
          ]))
        : _createCommentVNode("", true),
      _createElementVNode("div", {
        ref_key: "contentPane",
        ref: contentPane,
        class: "ar-page__content"
      }, [
        (_unref(state).error.value)
          ? (_openBlock(), _createBlock(_component_VAlert, {
              key: 0,
              density: "compact",
              type: "error",
              variant: "tonal",
              class: "mb-3"
            }, {
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  size: "small",
                  variant: "text",
                  loading: pageRefreshing.value,
                  onClick: refreshPageData
                }, {
                  default: _withCtx(() => [...(_cache[21] || (_cache[21] = [
                    _createTextVNode("重试读取", -1)
                  ]))]),
                  _: 1
                }, 8, ["loading"])
              ]),
              default: _withCtx(() => [
                _createTextVNode(_toDisplayString(_unref(state).error.value.message) + " ", 1)
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (_unref(state).loading.data && !recommendations.value.length)
          ? (_openBlock(), _createBlock(_component_VSkeletonLoader, {
              key: 1,
              class: "ar-page__skeleton",
              type: "list-item-avatar-three-line@5"
            }))
          : (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
              _withDirectives(_createElementVNode("section", _hoisted_10, [
                _createElementVNode("div", _hoisted_11, [
                  _createElementVNode("div", null, [
                    _createElementVNode("div", _hoisted_12, _toDisplayString(viewMode.value === 'discovery' ? '今日私人影院' : '个性推荐榜单'), 1),
                    _createElementVNode("div", _hoisted_13, _toDisplayString(viewMode.value === 'discovery' ? '从你的口味出发，挑一部值得看的作品。' : '选一部作品，展开它的推荐依据。'), 1)
                  ]),
                  _createVNode(_component_VChip, {
                    size: "small",
                    variant: "tonal"
                  }, {
                    default: _withCtx(() => [
                      _createTextVNode(_toDisplayString(recommendations.value.length) + " 部", 1)
                    ]),
                    _: 1
                  })
                ]),
                (!recommendations.value.length)
                  ? (_openBlock(), _createBlock(_component_VEmptyState, {
                      key: 0,
                      class: "ar-page__empty",
                      icon: "mdi-format-list-numbered",
                      title: "推荐榜单尚未生成",
                      text: "在更多菜单中生成新榜单，开始本轮策展。"
                    }))
                  : (_openBlock(), _createElementBlock("div", {
                      key: 1,
                      class: _normalizeClass(viewMode.value === 'discovery' ? 'ar-cinema' : 'ar-master-detail')
                    }, [
                      (viewMode.value === 'detail')
                        ? (_openBlock(), _createElementBlock("div", _hoisted_14, [
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(recommendations.value, (item, index) => {
                              return (_openBlock(), _createElementBlock("article", {
                                ref_for: true,
                                ref_key: "recommendationCards",
                                ref: recommendationCards,
                                key: item.candidate_id,
                                class: _normalizeClass(["ar-page__rank-item", { 'ar-page__rank-item--selected': selectedIndex.value === index }])
                              }, [
                                _createElementVNode("button", {
                                  type: "button",
                                  class: "ar-page__pick",
                                  "aria-pressed": selectedIndex.value === index,
                                  "aria-label": '选择第 ' + (index + 1) + ' 名 ' + item.title,
                                  onClick: $event => (selectItem(index))
                                }, [
                                  _createElementVNode("span", _hoisted_16, [
                                    (item.poster_path)
                                      ? (_openBlock(), _createBlock(_component_VImg, {
                                          key: 0,
                                          width: "100%",
                                          height: "100%",
                                          src: item.poster_path,
                                          alt: item.title + ' 海报',
                                          cover: ""
                                        }, {
                                          error: _withCtx(() => [
                                            _createElementVNode("div", _hoisted_17, [
                                              _createVNode(_component_VIcon, {
                                                icon: "mdi-image-off-outline",
                                                size: "24"
                                              })
                                            ])
                                          ]),
                                          _: 1
                                        }, 8, ["src", "alt"]))
                                      : (_openBlock(), _createBlock(_component_VIcon, {
                                          key: 1,
                                          icon: "mdi-image-off-outline",
                                          size: "24"
                                        })),
                                    _createElementVNode("span", _hoisted_18, _toDisplayString(String(index + 1).padStart(2, '0')), 1)
                                  ]),
                                  _createElementVNode("span", _hoisted_19, [
                                    _createElementVNode("strong", _hoisted_20, _toDisplayString(item.title), 1),
                                    _createElementVNode("span", _hoisted_21, [
                                      (item.in_library)
                                        ? (_openBlock(), _createBlock(_component_VChip, {
                                            key: 0,
                                            size: "x-small",
                                            variant: "tonal"
                                          }, {
                                            default: _withCtx(() => [...(_cache[22] || (_cache[22] = [
                                              _createTextVNode("已入库", -1)
                                            ]))]),
                                            _: 1
                                          }))
                                        : _createCommentVNode("", true),
                                      (item.in_library == null)
                                        ? (_openBlock(), _createBlock(_component_VChip, {
                                            key: 1,
                                            size: "x-small",
                                            variant: "tonal"
                                          }, {
                                            default: _withCtx(() => [...(_cache[23] || (_cache[23] = [
                                              _createTextVNode("库状态未知", -1)
                                            ]))]),
                                            _: 1
                                          }))
                                        : _createCommentVNode("", true),
                                      (item.subscribed)
                                        ? (_openBlock(), _createBlock(_component_VChip, {
                                            key: 2,
                                            size: "x-small",
                                            variant: "tonal"
                                          }, {
                                            default: _withCtx(() => [...(_cache[24] || (_cache[24] = [
                                              _createTextVNode("已订阅", -1)
                                            ]))]),
                                            _: 1
                                          }))
                                        : _createCommentVNode("", true),
                                      (item.in_library && item.watch_status === 'unwatched')
                                        ? (_openBlock(), _createBlock(_component_VChip, {
                                            key: 3,
                                            size: "x-small",
                                            variant: "tonal"
                                          }, {
                                            default: _withCtx(() => [...(_cache[25] || (_cache[25] = [
                                              _createTextVNode("未观看", -1)
                                            ]))]),
                                            _: 1
                                          }))
                                        : _createCommentVNode("", true),
                                      (item.watch_status === 'partial')
                                        ? (_openBlock(), _createBlock(_component_VChip, {
                                            key: 4,
                                            size: "x-small",
                                            variant: "tonal"
                                          }, {
                                            default: _withCtx(() => [...(_cache[26] || (_cache[26] = [
                                              _createTextVNode("部分观看", -1)
                                            ]))]),
                                            _: 1
                                          }))
                                        : _createCommentVNode("", true)
                                    ]),
                                    _createElementVNode("span", _hoisted_22, _toDisplayString(item.reason || item.summary), 1)
                                  ]),
                                  _createElementVNode("strong", _hoisted_23, _toDisplayString(_unref(fitScoreText)(item)), 1)
                                ], 8, _hoisted_15)
                              ], 2))
                            }), 128))
                          ]))
                        : _createCommentVNode("", true),
                      (selectedItem.value)
                        ? (_openBlock(), _createElementBlock("article", {
                            key: 1,
                            class: _normalizeClass(["ar-page__inspector", { 'ar-page__inspector--cinema ar-cinema__stage': viewMode.value === 'discovery' }])
                          }, [
                            _createElementVNode("div", _hoisted_24, [
                              (viewMode.value === 'discovery')
                                ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                                    (heroImage.value)
                                      ? (_openBlock(), _createBlock(_component_VImg, {
                                          width: "100%",
                                          height: "100%",
                                          key: heroImage.value,
                                          src: heroImage.value,
                                          alt: selectedItem.value.title + ' 剧照',
                                          position: "50% 22%",
                                          cover: "",
                                          class: "ar-cinema__backdrop"
                                        }, {
                                          error: _withCtx(() => [...(_cache[27] || (_cache[27] = [
                                            _createElementVNode("div", { class: "ar-page__image-fallback" }, null, -1)
                                          ]))]),
                                          _: 1
                                        }, 8, ["src", "alt"]))
                                      : _createCommentVNode("", true),
                                    _cache[28] || (_cache[28] = _createElementVNode("div", {
                                      class: "ar-cinema__scrim",
                                      "aria-hidden": "true"
                                    }, null, -1))
                                  ], 64))
                                : _createCommentVNode("", true),
                              (viewMode.value === 'detail' && heroImage.value)
                                ? (_openBlock(), _createBlock(_component_VImg, {
                                    width: "100%",
                                    height: "100%",
                                    key: heroImage.value,
                                    src: heroImage.value,
                                    alt: selectedItem.value.title + ' 剧照',
                                    position: "50% 22%",
                                    cover: "",
                                    class: "ar-page__hero-backdrop"
                                  }, {
                                    error: _withCtx(() => [...(_cache[29] || (_cache[29] = [
                                      _createElementVNode("div", { class: "ar-page__image-fallback" }, null, -1)
                                    ]))]),
                                    _: 1
                                  }, 8, ["src", "alt"]))
                                : _createCommentVNode("", true),
                              (viewMode.value === 'detail')
                                ? (_openBlock(), _createElementBlock("div", _hoisted_25))
                                : _createCommentVNode("", true),
                              _createElementVNode("div", _hoisted_26, [
                                _createElementVNode("div", _hoisted_27, [
                                  (selectedItem.value.poster_path)
                                    ? (_openBlock(), _createBlock(_component_VImg, {
                                        key: selectedItem.value.poster_path,
                                        src: selectedItem.value.poster_path,
                                        alt: selectedItem.value.title + ' 海报',
                                        position: "50% 22%",
                                        width: "100%",
                                        height: "100%",
                                        cover: "",
                                        class: "ar-page__feature-image"
                                      }, {
                                        error: _withCtx(() => [
                                          _createElementVNode("div", _hoisted_28, [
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
                                  _createElementVNode("span", _hoisted_29, "#" + _toDisplayString(String(selectedItem.value.rank || selectedIndex.value + 1).padStart(2, '0')), 1)
                                ]),
                                _createElementVNode("div", _hoisted_30, [
                                  _createElementVNode("h2", null, _toDisplayString(selectedItem.value.title), 1),
                                  _createElementVNode("div", _hoisted_31, [
                                    _createTextVNode(_toDisplayString(selectedItem.value.year || '年份未知') + " · " + _toDisplayString(_unref(mediaTypeLabel)(selectedItem.value.media_type)), 1),
                                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(cleanTags)(selectedItem.value.match_tags), (tag) => {
                                      return (_openBlock(), _createElementBlock("span", { key: tag }, " · " + _toDisplayString(tag), 1))
                                    }), 128))
                                  ]),
                                  _createElementVNode("div", _hoisted_32, [
                                    (selectedItem.value.in_library)
                                      ? (_openBlock(), _createBlock(_component_VChip, {
                                          key: 0,
                                          class: "ar-page__glass-chip",
                                          size: "x-small",
                                          variant: "tonal"
                                        }, {
                                          default: _withCtx(() => [...(_cache[30] || (_cache[30] = [
                                            _createTextVNode("已入库", -1)
                                          ]))]),
                                          _: 1
                                        }))
                                      : _createCommentVNode("", true),
                                    (selectedItem.value.in_library == null)
                                      ? (_openBlock(), _createBlock(_component_VChip, {
                                          key: 1,
                                          class: "ar-page__glass-chip",
                                          size: "x-small",
                                          variant: "tonal"
                                        }, {
                                          default: _withCtx(() => [...(_cache[31] || (_cache[31] = [
                                            _createTextVNode("库状态未知", -1)
                                          ]))]),
                                          _: 1
                                        }))
                                      : _createCommentVNode("", true),
                                    (selectedItem.value.subscribed)
                                      ? (_openBlock(), _createBlock(_component_VChip, {
                                          key: 2,
                                          class: "ar-page__glass-chip",
                                          size: "x-small",
                                          variant: "tonal"
                                        }, {
                                          default: _withCtx(() => [...(_cache[32] || (_cache[32] = [
                                            _createTextVNode("已订阅", -1)
                                          ]))]),
                                          _: 1
                                        }))
                                      : _createCommentVNode("", true),
                                    (selectedItem.value.watch_status === 'partial')
                                      ? (_openBlock(), _createBlock(_component_VChip, {
                                          key: 3,
                                          class: "ar-page__glass-chip",
                                          size: "x-small",
                                          variant: "tonal"
                                        }, {
                                          default: _withCtx(() => [...(_cache[33] || (_cache[33] = [
                                            _createTextVNode("部分观看", -1)
                                          ]))]),
                                          _: 1
                                        }))
                                      : _createCommentVNode("", true),
                                    (selectedItem.value.watch_status === 'unwatched')
                                      ? (_openBlock(), _createBlock(_component_VChip, {
                                          key: 4,
                                          class: "ar-page__glass-chip",
                                          size: "x-small",
                                          variant: "tonal"
                                        }, {
                                          default: _withCtx(() => [...(_cache[34] || (_cache[34] = [
                                            _createTextVNode("未观看", -1)
                                          ]))]),
                                          _: 1
                                        }))
                                      : _createCommentVNode("", true)
                                  ])
                                ]),
                                _createElementVNode("div", _hoisted_33, [
                                  _createElementVNode("div", _hoisted_34, [
                                    _createElementVNode("div", _hoisted_35, [
                                      _createElementVNode("div", _hoisted_36, [
                                        _createElementVNode("strong", null, _toDisplayString(agentName.value) + " · 本轮策展评语", 1),
                                        _createVNode(_component_VBtn, {
                                          variant: "text",
                                          size: "small",
                                          class: "ar-page__discuss",
                                          onClick: discussSelected
                                        }, {
                                          default: _withCtx(() => [...(_cache[35] || (_cache[35] = [
                                            _createTextVNode("聊聊这部", -1)
                                          ]))]),
                                          _: 1
                                        })
                                      ]),
                                      _createElementVNode("div", _hoisted_37, [
                                        _cache[36] || (_cache[36] = _createElementVNode("span", { class: "ar-page__copy-label" }, "推荐：", -1)),
                                        _createElementVNode("span", _hoisted_38, _toDisplayString(selectedItem.value.reason || selectedItem.value.summary || '等待 Agent 补充推荐理由'), 1)
                                      ])
                                    ])
                                  ]),
                                  _createElementVNode("div", _hoisted_39, [
                                    _cache[37] || (_cache[37] = _createElementVNode("span", { class: "ar-page__copy-label" }, "简介：", -1)),
                                    _createElementVNode("span", _hoisted_40, _toDisplayString(selectedItem.value.summary || '暂无简介'), 1)
                                  ]),
                                  _createElementVNode("div", _hoisted_41, [
                                    (viewMode.value === 'detail')
                                      ? (_openBlock(), _createElementBlock("div", _hoisted_42, [
                                          _createVNode(_component_VBtn, {
                                            icon: "mdi-text-box-search-outline",
                                            variant: "text",
                                            size: "small",
                                            "aria-label": '查看 ' + selectedItem.value.title + ' 的 Agent 分析',
                                            disabled: !selectedItem.value.analysis_id,
                                            onClick: _cache[5] || (_cache[5] = $event => (openAnalysis(selectedItem.value)))
                                          }, null, 8, ["aria-label", "disabled"]),
                                          _createVNode(_component_VChip, {
                                            size: "x-small",
                                            variant: "outlined",
                                            class: "ar-page__fit-score"
                                          }, {
                                            default: _withCtx(() => [
                                              _createTextVNode(_toDisplayString(_unref(fitScoreText)(selectedItem.value)), 1)
                                            ]),
                                            _: 1
                                          })
                                        ]))
                                      : _createCommentVNode("", true),
                                    _createVNode(RecommendationActions, {
                                      item: selectedItem.value,
                                      "loading-action": _unref(state).loading.action,
                                      "native-subscribe": __props.nativeSubscribe,
                                      size: "small",
                                      onLike: _cache[6] || (_cache[6] = candidateId => runAction(() => _unref(state).reactToRecommendation('like', candidateId), '已记录点赞')),
                                      onDislike: _cache[7] || (_cache[7] = candidateId => runAction(() => _unref(state).reactToRecommendation('dislike', candidateId), '已记录点踩')),
                                      onSubscribe: _cache[8] || (_cache[8] = candidateId => runAction(() => _unref(state).subscribe(candidateId), '订阅操作已完成')),
                                      onNativeSubscribeOpened: _cache[9] || (_cache[9] = candidateId => runAction(() => _unref(state).recordNativeDrawerOpened(candidateId), '已打开订阅设置')),
                                      onArchive: _cache[10] || (_cache[10] = candidateId => runAction(() => _unref(state).archive(candidateId), '已忽略推荐'))
                                    }, null, 8, ["item", "loading-action", "native-subscribe"])
                                  ])
                                ])
                              ])
                            ]),
                            (viewMode.value === 'detail')
                              ? (_openBlock(), _createBlock(RecommendationEvidence, {
                                  key: 0,
                                  analysis: focusedAnalysis.value,
                                  item: selectedItem.value,
                                  "score-text": _unref(fitScoreText)(selectedItem.value),
                                  "agent-name": agentName.value,
                                  loading: analysisLoading.value,
                                  error: analysisError.value,
                                  onComment: openEvidenceComment,
                                  onRetry: retryFocusedAnalysis
                                }, null, 8, ["analysis", "item", "score-text", "agent-name", "loading", "error"]))
                              : _createCommentVNode("", true)
                          ], 2))
                        : _createCommentVNode("", true),
                      (viewMode.value === 'discovery' && selectedItem.value)
                        ? (_openBlock(), _createBlock(RecommendationEvidence, {
                            key: 2,
                            compact: "",
                            analysis: focusedAnalysis.value,
                            item: selectedItem.value,
                            "score-text": _unref(fitScoreText)(selectedItem.value),
                            "agent-name": agentName.value,
                            loading: analysisLoading.value,
                            error: analysisError.value,
                            class: "ar-cinema__pod",
                            onComment: openEvidenceComment,
                            onRetry: retryFocusedAnalysis,
                            onDetail: _cache[11] || (_cache[11] = $event => (openWorkbench('board')))
                          }, null, 8, ["analysis", "item", "score-text", "agent-name", "loading", "error"]))
                        : _createCommentVNode("", true),
                      (viewMode.value === 'discovery')
                        ? (_openBlock(), _createElementBlock("div", _hoisted_43, [
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(recommendations.value, (item, index) => {
                              return (_openBlock(), _createElementBlock("article", {
                                ref_for: true,
                                ref_key: "recommendationCards",
                                ref: recommendationCards,
                                key: item.candidate_id,
                                class: _normalizeClass(["ar-filmstrip__card", { 'ar-filmstrip__card--selected': selectedIndex.value === index }])
                              }, [
                                _createElementVNode("button", {
                                  type: "button",
                                  "aria-pressed": selectedIndex.value === index,
                                  "aria-label": '选择 ' + item.title,
                                  onClick: $event => (selectItem(index))
                                }, [
                                  _createElementVNode("span", _hoisted_45, [
                                    (item.backdrop_path || item.poster_path)
                                      ? (_openBlock(), _createBlock(_component_VImg, {
                                          key: 0,
                                          width: "100%",
                                          height: "100%",
                                          src: item.backdrop_path || item.poster_path,
                                          alt: item.title + ' 剧照',
                                          position: "50% 22%",
                                          cover: "",
                                          class: "ar-filmstrip__image"
                                        }, {
                                          error: _withCtx(() => [...(_cache[38] || (_cache[38] = [
                                            _createElementVNode("div", { class: "ar-page__image-fallback" }, null, -1)
                                          ]))]),
                                          _: 1
                                        }, 8, ["src", "alt"]))
                                      : _createCommentVNode("", true),
                                    _createElementVNode("span", _hoisted_46, _toDisplayString(String(index + 1).padStart(2, '0')), 1),
                                    _createElementVNode("span", _hoisted_47, _toDisplayString(_unref(fitScoreText)(item)), 1)
                                  ]),
                                  _createElementVNode("span", _hoisted_48, [
                                    _createElementVNode("strong", null, _toDisplayString(item.title), 1),
                                    _createElementVNode("small", null, _toDisplayString(_unref(cleanTags)(item.match_tags || []).slice(0, 2).join(' · ') || _unref(mediaTypeLabel)(item.media_type)), 1)
                                  ])
                                ], 8, _hoisted_44)
                              ], 2))
                            }), 128))
                          ]))
                        : _createCommentVNode("", true)
                    ], 2)),
                (viewMode.value === 'discovery')
                  ? (_openBlock(), _createElementBlock("div", _hoisted_49, [
                      _cache[40] || (_cache[40] = _createElementVNode("strong", null, "你的口味 DNA", -1)),
                      _createElementVNode("div", _hoisted_50, [
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(positiveTags.value.slice(0, 5), (tag) => {
                          return (_openBlock(), _createBlock(_component_VChip, {
                            key: 'positive-' + tag,
                            size: "small",
                            variant: "tonal"
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(tag), 1)
                            ]),
                            _: 2
                          }, 1024))
                        }), 128)),
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(negativeTags.value.slice(0, 3), (tag) => {
                          return (_openBlock(), _createBlock(_component_VChip, {
                            key: 'negative-' + tag,
                            size: "small",
                            variant: "outlined"
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode("避雷：" + _toDisplayString(tag), 1)
                            ]),
                            _: 2
                          }, 1024))
                        }), 128)),
                        (!positiveTags.value.length && !negativeTags.value.length)
                          ? (_openBlock(), _createElementBlock("span", _hoisted_51, "尚无画像标签"))
                          : _createCommentVNode("", true)
                      ]),
                      _createVNode(_component_VBtn, {
                        variant: "tonal",
                        size: "small",
                        "append-icon": "mdi-arrow-right",
                        onClick: _cache[12] || (_cache[12] = $event => (openWorkbench('profile')))
                      }, {
                        default: _withCtx(() => [...(_cache[39] || (_cache[39] = [
                          _createTextVNode("调整画像标签", -1)
                        ]))]),
                        _: 1
                      })
                    ]))
                  : _createCommentVNode("", true)
              ], 512), [
                [_vShow, viewMode.value === 'discovery' || activeTab.value === 'board']
              ]),
              _withDirectives((_openBlock(), _createBlock(ProfilePanel, {
                key: _unref(state).selectedProfileId.value,
                state: _unref(state),
                recommendations: recommendations.value,
                "positive-tags": positiveTags.value,
                "negative-tags": negativeTags.value,
                "run-action": runAction
              }, null, 8, ["state", "recommendations", "positive-tags", "negative-tags"])), [
                [_vShow, viewMode.value === 'detail' && activeTab.value === 'profile']
              ]),
              _withDirectives(_createVNode(ArchivePanel, {
                state: _unref(state),
                "archive-entries": archiveEntries.value,
                "run-action": runAction
              }, null, 8, ["state", "archive-entries"]), [
                [_vShow, viewMode.value === 'detail' && activeTab.value === 'archive']
              ]),
              _withDirectives((_openBlock(), _createBlock(RunHistoryPanel, {
                key: 'runs:' + _unref(state).selectedProfileId.value,
                state: _unref(state),
                page: historyPage.value,
                "page-size": historyPageSize,
                onChange: changeHistoryPage
              }, null, 8, ["state", "page"])), [
                [_vShow, viewMode.value === 'detail' && activeTab.value === 'history']
              ]),
              _withDirectives((_openBlock(), _createBlock(BoardHistoryPanel, {
                key: 'boards:' + _unref(state).selectedProfileId.value,
                state: _unref(state),
                page: boardHistoryPage.value,
                "page-size": boardHistoryPageSize,
                onChange: changeBoardHistoryPage
              }, null, 8, ["state", "page"])), [
                [_vShow, viewMode.value === 'detail' && activeTab.value === 'board-history']
              ])
            ], 64))
      ], 512)
    ], 2),
    _createVNode(AgentAnalysisDialog, {
      modelValue: analysisDialog.value,
      "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((analysisDialog).value = $event)),
      state: _unref(state),
      item: selectedAnalysisItem.value,
      onComment: openAnalysisComment
    }, null, 8, ["modelValue", "state", "item"]),
    _createVNode(FeedbackCommentDialog, {
      modelValue: commentDialog.value,
      "onUpdate:modelValue": _cache[14] || (_cache[14] = $event => ((commentDialog).value = $event)),
      state: _unref(state),
      item: selectedAnalysisItem.value,
      judgment: selectedJudgment.value,
      onSubmitted: _cache[15] || (_cache[15] = $event => (showFeedbackResult('评论已记录，Agent 将异步重新理解')))
    }, null, 8, ["modelValue", "state", "item", "judgment"]),
    (_openBlock(), _createBlock(CriticChatDialog, {
      key: 'chat:' + _unref(state).selectedProfileId.value,
      modelValue: criticDialog.value,
      "onUpdate:modelValue": _cache[16] || (_cache[16] = $event => ((criticDialog).value = $event)),
      state: _unref(state),
      "initial-message": criticContext.value,
      onPendingChange: refreshPending
    }, null, 8, ["modelValue", "state", "initial-message"])),
    (_openBlock(), _createBlock(PendingConfirmations, {
      key: 'pending:' + _unref(state).selectedProfileId.value,
      modelValue: pendingDialog.value,
      "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((pendingDialog).value = $event)),
      state: _unref(state),
      onChanged: _cache[18] || (_cache[18] = $event => (showFeedbackResult('待处理项目已更新')))
    }, null, 8, ["modelValue", "state"])),
    _createVNode(_component_VSnackbar, {
      modelValue: snackbar.value.show,
      "onUpdate:modelValue": _cache[19] || (_cache[19] = $event => ((snackbar.value.show) = $event)),
      color: snackbar.value.color
    }, {
      default: _withCtx(() => [
        _createTextVNode(_toDisplayString(snackbar.value.message), 1)
      ]),
      _: 1
    }, 8, ["modelValue", "color"])
  ], 34))
}
}

};
const Component = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-c932fdbe"]]);

const _sfc_main = createHostEntry(Component, { closeContainer: true });

export { _sfc_main as default };
