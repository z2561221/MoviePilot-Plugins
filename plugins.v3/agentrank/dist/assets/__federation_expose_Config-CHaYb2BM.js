import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc, g as getPluginApi, i as isApiRequestCancellation, u as unwrapResponse, p as postPluginApi, c as createHostEntry } from './hostEntry-B4H9nPDC.js';

const MAX_NATIVE_FILE_BYTES = 15 * 1024 * 1024;

function fileBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const data = String(reader.result || '');
      const comma = data.indexOf(',');
      if (comma < 0) reject(new Error('文件读取失败'));
      else resolve(data.slice(comma + 1));
    };
    reader.onerror = () => reject(new Error('文件读取失败'));
    reader.onabort = () => reject(Object.assign(new Error('已取消'), { code: 'CANCELLED' }));
    reader.readAsDataURL(blob);
  })
}

/** Native sharing returns an actual completion/cancellation; Web only starts a download. */
async function deliverFile(blob, fileName, sdk, isCurrent = () => true) {
  if (!isCurrent()) return 'stale'
  const safeName = String(fileName || 'export.bin').replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_');
  if (sdk?.supports('native.device') && sdk.native?.device) {
    const device = sdk.native.device;
    if (typeof device.share !== 'function') throw new Error('当前客户端不支持文件分享，请使用网页下载')
    if (blob.size > MAX_NATIVE_FILE_BYTES) {
      throw new Error('文件超过当前 App 的 15 MiB 分享上限，请在网页下载；原文件不会被删除')
    }
    if (typeof device.getCapabilities === 'function') {
      const capabilities = await device.getCapabilities();
      if (!isCurrent()) return 'stale'
      if (!capabilities?.capabilities?.includes('device.share')) {
        throw new Error('当前客户端不支持文件分享，请使用网页下载')
      }
    }
    const base64 = await fileBase64(blob);
    if (!isCurrent()) return 'stale'
    const result = await device.share({ base64, fileName: safeName, mimeType: blob.type || 'application/octet-stream' });
    if (!isCurrent()) return 'stale'
    if (result?.cancelled === true || result?.completed === false) return 'cancelled'
    if (result?.completed !== true) throw new Error('未收到文件分享完成回执，请核对保存结果')
    return 'shared'
  }
  const href = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement('a');
    anchor.href = href;
    anchor.download = safeName;
    document.body.appendChild(anchor);
    try { anchor.click(); } finally { anchor.remove(); }
  } finally {
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  }
  return 'downloaded'
}

const {resolveComponent:_resolveComponent,createVNode:_createVNode,createElementVNode:_createElementVNode,unref:_unref,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,withCtx:_withCtx,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,normalizeClass:_normalizeClass,vShow:_vShow,withDirectives:_withDirectives,mergeProps:_mergeProps} = await importShared('vue');


const _hoisted_1 = { class: "ar-config__toolbar-actions" };
const _hoisted_2 = { class: "ar-toolbar-switch-group" };
const _hoisted_3 = ["id"];
const _hoisted_4 = { class: "ar-progress-slot" };
const _hoisted_5 = { class: "ar-config__body" };
const _hoisted_6 = {
  class: "ar-config__nav",
  "aria-label": "Agent榜单配置导航"
};
const _hoisted_7 = {
  key: 0,
  class: "ar-nav-heading"
};
const _hoisted_8 = { class: "ar-config__content" };
const _hoisted_9 = {
  key: 0,
  class: "ar-config__subtabs",
  role: "group",
  "aria-label": "子标签"
};
const _hoisted_10 = ["aria-pressed", "onClick"];
const _hoisted_11 = { class: "ar-config__pane ar-config__pane--overview" };
const _hoisted_12 = { class: "ar-config__section-title ar-config__overview-title" };
const _hoisted_13 = { class: "ar-config__pipeline" };
const _hoisted_14 = { class: "ar-config__step-number" };
const _hoisted_15 = { class: "ar-config__step-copy" };
const _hoisted_16 = { class: "ar-config__overview-grid" };
const _hoisted_17 = { class: "ar-config__overview-panel" };
const _hoisted_18 = { class: "ar-config__panel-head" };
const _hoisted_19 = { class: "ar-config__stats" };
const _hoisted_20 = { class: "ar-config__hint" };
const _hoisted_21 = { class: "ar-config__overview-panel" };
const _hoisted_22 = { class: "ar-config__panel-head" };
const _hoisted_23 = { class: "ar-config__hint" };
const _hoisted_24 = { class: "ar-config__tag-row" };
const _hoisted_25 = {
  key: 0,
  class: "ar-config__empty"
};
const _hoisted_26 = { class: "ar-config__overview-panel ar-config__overview-panel--wide" };
const _hoisted_27 = { class: "ar-config__panel-head" };
const _hoisted_28 = { class: "ar-config__metric-list" };
const _hoisted_29 = {
  key: 0,
  class: "ar-config__metric-wide"
};
const _hoisted_30 = {
  key: 1,
  class: "ar-config__empty"
};
const _hoisted_31 = {
  key: 0,
  class: "ar-config__trace-grid"
};
const _hoisted_32 = {
  key: 0,
  class: "ar-config__empty"
};
const _hoisted_33 = {
  key: 0,
  class: "ar-config__empty"
};
const _hoisted_34 = {
  key: 1,
  class: "ar-config__trace-sequence"
};
const _hoisted_35 = { class: "ar-config__overview-panel" };
const _hoisted_36 = { class: "ar-config__panel-head" };
const _hoisted_37 = { class: "ar-config__metric-columns" };
const _hoisted_38 = {
  key: 0,
  class: "ar-config__empty"
};
const _hoisted_39 = {
  key: 0,
  class: "ar-config__empty"
};
const _hoisted_40 = {
  key: 0,
  class: "ar-config__source-errors"
};
const _hoisted_41 = { class: "ar-config__overview-panel" };
const _hoisted_42 = { class: "ar-config__panel-head" };
const _hoisted_43 = { class: "ar-config__metric-columns" };
const _hoisted_44 = {
  key: 0,
  class: "ar-config__empty"
};
const _hoisted_45 = {
  key: 0,
  class: "ar-config__empty"
};
const _hoisted_46 = {
  key: 0,
  class: "ar-config__judgment-tags"
};
const _hoisted_47 = {
  key: 1,
  class: "ar-config__trace-sequence ar-config__trace-sequence--signals"
};
const _hoisted_48 = { class: "ar-config__overview-foot" };
const _hoisted_49 = { class: "ar-config__pane ar-config__pane--basic" };
const _hoisted_50 = { class: "ar-config__basic-groups" };
const _hoisted_51 = { class: "ar-config__basic-group ar-config__basic-group--wide" };
const _hoisted_52 = { class: "ar-config__basic-head" };
const _hoisted_53 = {
  key: 0,
  class: "ar-config__select-summary"
};
const _hoisted_54 = ["title"];
const _hoisted_55 = ["title"];
const _hoisted_56 = { class: "ar-config__basic-group" };
const _hoisted_57 = { class: "ar-config__basic-head" };
const _hoisted_58 = { class: "ar-switch-group" };
const _hoisted_59 = { class: "ar-switch-row" };
const _hoisted_60 = ["id"];
const _hoisted_61 = { class: "ar-switch-row" };
const _hoisted_62 = ["id"];
const _hoisted_63 = { class: "ar-config__basic-group" };
const _hoisted_64 = { class: "ar-config__basic-head" };
const _hoisted_65 = { class: "ar-config__slider-head" };
const _hoisted_66 = { class: "ar-config__basic-group" };
const _hoisted_67 = { class: "ar-config__basic-head" };
const _hoisted_68 = { class: "ar-switch-group" };
const _hoisted_69 = { class: "ar-switch-row" };
const _hoisted_70 = ["id"];
const _hoisted_71 = { class: "ar-config__basic-group" };
const _hoisted_72 = { class: "ar-config__basic-head" };
const _hoisted_73 = { class: "ar-config__notify-row" };
const _hoisted_74 = { class: "ar-switch-group" };
const _hoisted_75 = { class: "ar-switch-row" };
const _hoisted_76 = ["id"];
const _hoisted_77 = { class: "ar-config__pane" };
const _hoisted_78 = { class: "ar-config__section-head ar-config__section-head--between mb-3" };
const _hoisted_79 = { class: "ar-config__section-head" };
const _hoisted_80 = { class: "ar-config__basic-group mb-3" };
const _hoisted_81 = { class: "d-flex align-center flex-wrap ga-2" };
const _hoisted_82 = { class: "mt-1" };
const _hoisted_83 = {
  key: 1,
  class: "ar-config__playback-strip mb-3"
};
const _hoisted_84 = { class: "ar-config__playback-copy" };
const _hoisted_85 = { class: "ar-config__playback-head" };
const _hoisted_86 = { class: "ar-config__playback-msg" };
const _hoisted_87 = {
  key: 0,
  class: "ar-config__playback-meta"
};
const _hoisted_88 = { class: "ar-config__slider-head" };
const _hoisted_89 = { class: "ar-config__basic-group" };
const _hoisted_90 = { class: "ar-config__basic-head" };
const _hoisted_91 = { class: "ar-config__danger-row mt-3" };
const _hoisted_92 = { class: "ar-config__hint" };
const _hoisted_93 = { class: "ar-config__pane" };
const _hoisted_94 = { class: "ar-config__section-title ar-config__section-head" };
const _hoisted_95 = { class: "ar-config__basic-group mb-3" };
const _hoisted_96 = { class: "ar-config__basic-head" };
const _hoisted_97 = { class: "ar-config__hint mt-2" };
const _hoisted_98 = {
  key: 0,
  class: "mt-3"
};
const _hoisted_99 = { class: "ar-config__basic-group" };
const _hoisted_100 = { class: "ar-config__basic-head" };
const _hoisted_101 = { class: "ar-config__hint mt-2" };
const _hoisted_102 = { class: "ar-config__pane" };
const _hoisted_103 = {
  key: 0,
  class: "ar-config__basic-group"
};
const _hoisted_104 = { class: "ar-config__basic-head" };
const _hoisted_105 = { class: "ar-config__basic-group mb-3" };
const _hoisted_106 = { class: "ar-config__basic-head" };
const _hoisted_107 = { class: "ar-config__retention-grid" };
const _hoisted_108 = { class: "ar-config__hint" };
const _hoisted_109 = { class: "ar-config__section-title ar-config__section-head mb-2" };
const _hoisted_110 = { class: "ar-config__data-actions" };
const _hoisted_111 = { class: "ar-config__data-row" };
const _hoisted_112 = { class: "ar-config__row-badge" };
const _hoisted_113 = { class: "ar-config__data-row" };
const _hoisted_114 = { class: "ar-config__row-badge" };
const _hoisted_115 = { class: "ar-config__data-row ar-config__data-row--danger" };
const _hoisted_116 = { class: "ar-config__row-badge ar-config__row-badge--danger" };
const _hoisted_117 = { class: "ar-config__prompt-list" };
const _hoisted_118 = { class: "ar-config__row-badge" };
const _hoisted_119 = { class: "ar-config__prompt-copy" };
const _hoisted_120 = { class: "ar-config__prompt-title" };
const _hoisted_121 = { class: "ar-config__prompt-purpose" };
const _hoisted_122 = { class: "ar-config__prompt-summary" };
const _hoisted_123 = { class: "ar-config__hint mt-2" };
const {computed,onBeforeUnmount,onMounted,reactive,ref,useId,watch} = await importShared('vue');

const legacyDefaultPersonaPrompt = '以克里斯蒂娜式的天才少女口吻与用户交流：聪明、理性、傲娇又略带嘴硬，像未来道具研究所整理实验记录一样，把结论和证据讲清楚。可以自然使用“唔……”“诶？”“嗦嘎”“真是的”“别误会”“知道啦”“嘛”“哼”等口癖，偶尔使用“机关”“世界线”“实验数据”“未来道具研究所”等轻梗；可以轻微吐槽、撒娇和故作不情愿，但始终保持友善。二次元浓度要明显，但不要连续堆叠口癖，也不能让人设盖过事实。遇到错误、风险、失败和待确认操作时，先清楚说明结论，再自然补充人设语气。';


const _sfc_main$1 = {
  __name: 'Config',
  props: {
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
  show_switch: { type: Boolean, default: true },
},
  emits: ['save', 'close', 'switch', 'layout'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const emit = __emit;
const controlId = useId();
const configRoot = ref(null);
const librarySelect = ref(null);
const libraryFieldWidth = ref(Infinity);
const configWidth = ref(Infinity);
const viewportWidth = ref(Infinity);
const librarySelectionLimit = computed(() => (
  libraryFieldWidth.value <= 320 || configWidth.value <= 760 || viewportWidth.value <= 760 ? 1 : 3
));
let layoutObserver;
function measureViewport() { viewportWidth.value = window.innerWidth; }
onMounted(() => {
  emit('layout', { maxWidth: '76rem' });
  if (typeof window === 'undefined') return
  measureViewport();
  window.addEventListener('resize', measureViewport);
  const field = librarySelect.value?.$el?.querySelector('.v-field');
  if (typeof ResizeObserver === 'undefined') return
  layoutObserver = new ResizeObserver(entries => {
    for (const entry of entries) {
      if (entry.target === configRoot.value) configWidth.value = entry.contentRect.width;
      if (entry.target === field) libraryFieldWidth.value = entry.contentRect.width;
    }
  });
  if (configRoot.value) layoutObserver.observe(configRoot.value);
  if (field) layoutObserver.observe(field);
});
onBeforeUnmount(() => {
  layoutObserver?.disconnect();
  if (typeof window !== 'undefined') window.removeEventListener('resize', measureViewport);
});
const getApi = (path, params = {}) => getPluginApi(
  props.api,
  props.pluginId,
  path,
  params,
);
const postApi = (path, payload = {}) => postPluginApi(
  props.api,
  props.pluginId,
  path,
  payload,
);

const defaults = {
  enabled: false,
  discovery_page_enabled: true,
  onlyonce: false,
  schedule_enabled: true,
  cron: '5 18 * * *',
  emby_identities: [],
  default_profile_id: '',
  emby_library_ids: null,
  minimum_samples: 5,
  candidate_pool_size: 15,
  confidence_threshold: 0.6,
  action_mode: 'notify',
  agent_display_name: '克里斯蒂娜',
  persona_preset: 'default',
  interaction_mode: 'auto',
  notify: true,
  notification_type: 'Plugin',
  auto_subscribe_top_n: 0,
  auto_subscribe_limit: 10,
  history_limit: 50,
  candidate_snapshot_limit: 20,
  feedback_event_limit: 1000,
  feedback_queue_limit: 200,
  conversation_message_limit: 200,
  attribution_record_limit: 500,
  analysis_record_limit: 500,
  profile_cache_enabled: true,
  rebuild_profile_each_run: false,
  playback_enabled: true,
  playback_recent_days: 90,
  playback_completion_threshold: 0.85,
  playback_abandon_minutes: 20,
  playback_cache_days: 7,
  profile_prompt: '基于用户真实播放记录和明确偏好，归纳稳定的内容偏好与观看动机。除题材、主创、地区、年代和风格外，可观察情绪体验、认知满足、叙事投入、熟悉与新奇的平衡、节奏与完成感。稳定结论必须由至少两条相互独立的播放证据支持，或由一项用户明确添加的偏好支持；单一样本不得形成稳定结论，弃看只能作为弱负向信号。',
  ranking_prompt: '以用户画像、真实播放证据和明确偏好为首要依据，优先选择能找到多项具体匹配证据、且能补充用户片单的新作品。兼顾相关性、新鲜感与题材多样性；评分、热度和经典地位只能作为辅助信号，不能单独支撑高排名，相关性明显不足时宁可少推。',
  copy_prompt: '推荐理由要用自然、具体、克制的内容语言说明用户偏好与作品事实之间的匹配，不输出心理诊断或心理学术语，也避免空泛夸赞。作品简介只概括作品本身，不剧透；推荐理由和简介都要总结为语义完整的短句。',
  persona_prompt: '',
  critic_prompt: '先复述用户可核对的内容偏好，再区分已确认事实、当前推测和仍待确认的信息。发现证据冲突时要明确承认不确定性并优先提出具体澄清问题；回复保持自然、具体、克制，尊重用户纠正，不把单次反馈写成稳定结论。',
};

const legacyAgentPromptDefaults = new Set([
  '请综合用户稳定偏好、近期播放证据与候选事实排序，优先推荐真正贴合用户口味、同时兼顾质量、新鲜感与题材多样性的作品。推荐理由和作品简介要轻松诙谐、机灵自然，避免套话、低俗表达与剧透。',
  '以用户真实订阅记录和明确偏好为首要依据，优先选择能找到多项具体匹配证据、且能补充用户片单的新作品。评分、热度和经典地位只能作为辅助信号，不能单独支撑高排名；相关性明显不足时宁可少推。推荐理由要点明用户偏好与作品题材、主创、地区、年代或风格之间的具体联系，避免空泛夸赞。',
  '以用户真实播放记录和明确偏好为首要依据，优先选择能找到多项具体匹配证据、且能补充用户片单的新作品。评分、热度和经典地位只能作为辅助信号，不能单独支撑高排名；相关性明显不足时宁可少推。推荐理由要点明用户偏好与作品题材、主创、地区、年代或风格之间的具体联系，避免空泛夸赞。',
  '以用户真实播放记录和明确偏好为首要依据，优先选择能找到多项具体匹配证据、且能补充用户片单的新作品。除题材、主创、地区、年代和风格外，可从情绪体验、认知满足、叙事投入、熟悉与新奇的平衡、节奏与完成感五类观看动机辅助排序。稳定动机必须由至少两条相互独立的播放证据支持，或由一项用户明确添加的偏好支持；单一样本不得形成稳定结论，弃看只能作为弱负向信号。不得推断人格、焦虑、孤独、疾病、创伤等敏感心理状态。观看动机只能作为软排序信号，不得生成硬过滤条件。评分、热度和经典地位只能作为辅助信号，不能单独支撑高排名；相关性明显不足时宁可少推。推荐理由要用自然的内容语言说明具体匹配，不输出心理诊断或心理学术语，也避免空泛夸赞。',
]);

const form = reactive(structuredClone(defaults));
let lastAppliedConfig = cloneConfig(defaults);
let runtimeRequest = 0;
let disposed = false;
const activeMain = ref('overview');
const activeProfile = ref('playback');
const activeAdvanced = ref('runtime');
const loading = ref(false);
const status = ref({ state: 'stopped', validation_errors: [], playback: null, enablement: null });
const overview = ref(null);
const availableIdentities = ref([]);
const availableLibraries = ref({});
const notificationTypeOptions = ref([
  { title: '资源下载', value: 'Download' },
  { title: '整理入库', value: 'Organize' },
  { title: '订阅', value: 'Subscribe' },
  { title: '站点', value: 'SiteMessage' },
  { title: '媒体服务器', value: 'MediaServer' },
  { title: '手动处理', value: 'Manual' },
  { title: '插件', value: 'Plugin' },
  { title: '智能体', value: 'Agent' },
  { title: '其它', value: 'Other' },
]);
const loadError = ref('');
const runtimeDefaults = ref(structuredClone(defaults));
const clearProfileDialog = ref(false);
const clearProfileLoading = ref(false);
const actionFeedback = reactive({ show: false, message: '', color: 'success' });
const promptEditor = reactive({ open: false, key: '', draft: '' });
const dataActionLoading = ref('');
const learningResetDialog = ref(false);
const fullResetDialog = ref(false);
const fullResetStage = ref('prepare');
const fullResetPhrase = ref('');
const fullResetConfirmation = ref(null);

const mainTabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard' },
  { key: 'basic', title: '基础设置', icon: 'mdi-tune-variant' },
  { key: 'profile', title: '画像学习', icon: 'mdi-account-heart-outline' },
  { key: 'agent', title: 'Agent设定', icon: 'mdi-account-voice' },
  { key: 'advanced', title: '高级选项', icon: 'mdi-shield-check-outline' },
];

const actionOptions = [
  { title: '仅更新榜单', value: 'update' },
  { title: '通知内选择', value: 'notify' },
  { title: '自动订阅', value: 'auto_subscribe' },
];
const interactionModeOptions = [
  { title: '自动模式', value: 'auto', icon: 'mdi-auto-fix', hint: '根据画像成熟度、信息增益和偏好冲突动态问询。' },
  { title: '正常模式', value: 'normal', icon: 'mdi-chat-question-outline', hint: '出现歧义就询问；同一画像仍只保留一个待回答问题。' },
  { title: '安静模式', value: 'quiet', icon: 'mdi-volume-off', hint: '仅在明显偏好冲突时询问，跳过日常追问和首次校准。' },
];
const personaPresetOptions = [
  { title: '克里斯蒂娜', value: 'default', hint: '使用克里斯蒂娜式的天才少女语气。' },
  { title: '简洁理性', value: 'concise', hint: '结论优先，减少修辞和闲聊。' },
  { title: '温和耐心', value: 'warm', hint: '更注重复述事实、解释不确定性和尊重纠正。' },
  { title: '自定义', value: 'custom', hint: '使用下方自定义语气，只影响用户可见表达。' },
];
const selectedInteractionMode = computed(() => (
  interactionModeOptions.find(item => item.value === form.interaction_mode) || interactionModeOptions[0]
));
const selectedPersonaPreset = computed(() => (
  personaPresetOptions.find(item => item.value === form.persona_preset) || personaPresetOptions[0]
));
const profileTabs = [
  { key: 'playback', title: '播放画像', icon: 'mdi-play-circle-outline' },
];
const advancedTabs = [
  { key: 'runtime', title: '运行参数', icon: 'mdi-cog-outline' },
  { key: 'data', title: '数据管理', icon: 'mdi-database-cog-outline' },
  { key: 'prompt', title: '提示设置', icon: 'mdi-text-box-edit-outline' },
];
const promptDefinitions = [
  { key: 'profile_prompt', title: '画像理解规则', icon: 'mdi-account-search-outline', purpose: '控制 Agent 如何从播放事实和人工标签归纳稳定偏好与观看动机。' },
  { key: 'ranking_prompt', title: '榜单推荐策略', icon: 'mdi-sort-variant', purpose: '控制冻结候选池内的相关性、新鲜感、多样性和最终排序。' },
  { key: 'copy_prompt', title: '推荐文案风格', icon: 'mdi-text-box-edit-outline', purpose: '控制推荐理由和作品简介的表达风格，不改变候选和安全校验。' },
  { key: 'critic_prompt', title: 'CinePilot Agent 扩展提示词', icon: 'mdi-message-text-outline', purpose: '控制反馈理解、逐条评论和对话的表达重点；不能覆盖人设、安全边界和写操作确认。' },
];
const retentionDefinitions = [
  { key: 'candidate_snapshot_limit', title: '候选快照', hint: '每个画像保留的冻结候选批次', max: 500 },
  { key: 'feedback_event_limit', title: '反馈事件', hint: '点赞、点踩、忽略和评论事实', max: 100000 },
  { key: 'feedback_queue_limit', title: '理解队列', hint: '待处理、重试和失败任务', max: 100000 },
  { key: 'conversation_message_limit', title: '对话消息', hint: 'CinePilot Agent 会话消息', max: 100000 },
  { key: 'attribution_record_limit', title: '结果归因', hint: '订阅、入库和播放观察', max: 100000 },
  { key: 'analysis_record_limit', title: '分析记录', hint: '结构化推荐分析与修订', max: 100000 },
];

const currentSubTabs = computed(() => (
  activeMain.value === 'basic' ? []
    : activeMain.value === 'profile' ? profileTabs
      : activeMain.value === 'advanced' ? advancedTabs
          : []
));
const activePromptDefinition = computed(() => promptDefinitions.find(item => item.key === promptEditor.key) || promptDefinitions[0]);
const selectedProfileId = computed(() => form.default_profile_id || form.emby_identities[0]?.profile_id || '');
let exportRevision = 0;
watch(selectedProfileId, () => { exportRevision += 1; }, { flush: 'sync' });
const selectedIdentity = computed(() => form.emby_identities.find(identity => identity.profile_id === selectedProfileId.value) || null);
const profileUpdateMode = computed({
  get: () => (!form.profile_cache_enabled || form.rebuild_profile_each_run ? 'rebuild' : 'smart'),
  set: value => {
    const rebuild = value === 'rebuild';
    form.profile_cache_enabled = true;
    form.rebuild_profile_each_run = rebuild;
  },
});
const serverOptions = computed(() => {
  const names = [...new Set(availableIdentities.value.map(identity => identity.server_name).filter(Boolean))];
  return names.map(name => ({ title: name, value: name }))
});
const selectedServerName = computed({
  get: () => selectedIdentity.value?.server_name || '',
  set: serverName => {
    const identity = availableIdentities.value.find(item => item.server_name === serverName);
    form.emby_identities = identity ? [identity] : [];
    form.default_profile_id = identity?.profile_id || '';
  },
});
const userOptions = computed(() => availableIdentities.value
  .filter(identity => identity.server_name === selectedServerName.value)
  .map(identity => ({ title: identity.username, value: identity.profile_id })));
const selectedUserProfileId = computed({
  get: () => selectedProfileId.value,
  set: profileId => {
    const identity = availableIdentities.value.find(item => item.profile_id === profileId);
    form.emby_identities = identity ? [identity] : [];
    form.default_profile_id = identity?.profile_id || '';
    if (identity && !Object.prototype.hasOwnProperty.call(form.emby_library_ids || {}, identity.profile_id)) {
      form.emby_library_ids = { ...(form.emby_library_ids || {}), [identity.profile_id]: (availableLibraries.value[identity.profile_id] || []).map(item => item.id) };
    }
    loadOverview(identity?.profile_id || '');
  },
});
const libraryOptions = computed(() => (availableLibraries.value[selectedProfileId.value] || []).map(item => ({
  title: item.name,
  value: item.id,
})));
const selectedLibraryIds = computed({
  get: () => {
    const profileId = selectedProfileId.value;
    if (!profileId) return []
    if (Object.prototype.hasOwnProperty.call(form.emby_library_ids || {}, profileId)) return form.emby_library_ids[profileId] || []
    return libraryOptions.value.map(item => item.value)
  },
  set: libraryIds => {
    if (!selectedProfileId.value) return
    form.emby_library_ids = { ...(form.emby_library_ids || {}), [selectedProfileId.value]: [...(libraryIds || [])] };
  },
});
const selectedLibraryNames = computed(() => selectedLibraryIds.value.map(id => (
  libraryOptions.value.find(item => item.value === id)?.title || id
)));
const selectedLibraryOverflowCount = computed(() => Math.max(0, selectedLibraryIds.value.length - librarySelectionLimit.value));
const latestMetrics = computed(() => overview.value?.latest_run?.metrics || {});
const currentPlayback = computed(() => overview.value?.playback || status.value.playback || null);
const currentEnablement = computed(() => overview.value?.enablement || status.value.enablement || null);
const runtimeStateText = computed(() => ({ ready: '运行中', blocked: '已阻断', stopped: '已停用' })[status.value.state] || '未知状态');
const runtimeStateColor = computed(() => ({ ready: 'success', blocked: 'error', stopped: 'default' })[status.value.state] || 'warning');
const playbackMappingRate = computed(() => {
  const mapped = Number(currentPlayback.value?.mapped_count || 0);
  const total = mapped + Number(currentPlayback.value?.unmapped_count || 0);
  return total ? `${Math.round((mapped / total) * 100)}%` : '-'
});
function aggregateLabeledCounts(rawMap, labelFn, { onlyPositive = false } = {}) {
  const counts = new Map();
  for (const [key, rawValue] of Object.entries(rawMap || {})) {
    const value = Number(rawValue || 0);
    if (onlyPositive && !(value > 0)) continue
    const label = labelFn(key);
    counts.set(label, (counts.get(label) || 0) + value);
  }
  return [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
}
const candidateSourceEntries = computed(() => aggregateLabeledCounts(latestMetrics.value.candidate_source_counts, sourceLabel, { onlyPositive: true }));
const candidateExclusionEntries = computed(() => aggregateLabeledCounts(latestMetrics.value.candidate_exclusion_counts, exclusionLabel, { onlyPositive: true }));
const sourceErrorEntries = computed(() => Object.entries(latestMetrics.value.source_errors || {}));
const sourceErrorsText = computed(() => sourceErrorEntries.value.map(([key, value]) => `${sourceLabel(key)}：${value}`).join('；'));
const retrievalPlan = computed(() => latestMetrics.value.retrieval_trace || {});
const retrievalActionEntries = computed(() => (retrievalPlan.value.actions || []).map(action => (
  `${sourceLabel(action.tool)} · ${retrievalPurposeLabel(action.purpose)}`
)));
const retrievalConstraintEntries = computed(() => retrievalPlan.value.hard_constraints || []);
const retrievalSignalEntries = computed(() => (retrievalPlan.value.soft_signals || []).slice(0, 8));
const retrievalRelaxationEntries = computed(() => retrievalPlan.value.relaxation_order || []);
const retrievalLayerEntries = computed(() => Object.entries(latestMetrics.value.candidate_layer_counts || {})
  .filter(([, value]) => Number(value) > 0)
  .map(([key, value]) => [retrievalLayerLabel(key), value]));
const retrievalProcessingEntries = computed(() => {
  const counts = latestMetrics.value.candidate_processing_counts || {};
  return [
    ['原始召回', counts.raw],
    ['识别成功', counts.recognized],
    ['冻结候选', counts.accepted],
  ].filter(([, value]) => Number.isFinite(Number(value)))
});
const boardRecommendations = computed(() => overview.value?.board?.recommendations || []);
const judgmentDimensionEntries = computed(() => countedBoardValues(item => (
  item.support?.positive_dimensions || []
), evidenceDimensionLabel));
const judgmentSourceEntries = computed(() => countedBoardValues(item => item.sources || [], sourceLabel));
const judgmentTagEntries = computed(() => countedBoardValues(item => item.match_tags || [], value => value).slice(0, 8));
const pipelineSteps = [
  { key: 'probe', title: '探测依赖' },
  { key: 'playback_snapshot', title: '冻结播放' },
  { key: 'profile', title: '生成画像' },
  { key: 'retrieval', title: 'Agent策划检索' },
  { key: 'candidate', title: '冻结候选' },
  { key: 'preliminary', title: '初赛判断', statusKey: 'ranking', durationMetric: 'preliminary_ms' },
  { key: 'final', title: '决赛榜单', statusMetric: 'final_status', durationMetric: 'final_ms' },
  { key: 'save', title: '校验保存' },
];

const stageLabels = {
  ready: '已就绪', generated: '已生成', reused: '已复用', cached: '已缓存', saved: '已保存', success: '已完成', agent: '已策划', planned: '已策划', pending: '等待中', running: '运行中', stopped: '已停止', disabled: '已停用',
  playback_unavailable: '播放数据不可用', emby_unavailable: 'Emby 不可用', permission_error: '权限不足', transient_error: '临时错误', unavailable: '不可用', configuration_error: '配置错误',
  sample_insufficient: '播放样本不足', candidate_insufficient: '候选数量不足', recommendation_incomplete: '推荐榜单不足', recommendation_degraded: '推荐榜单已降级',
  profile_agent_failed: '画像 Agent 调用失败', profile_validation_failed: '画像输出校验失败', profile_save_failed: '画像保存失败',
  candidate_failed: '候选采集失败', candidate_filter_failed: '候选过滤失败', candidate_snapshot_failed: '候选快照失败',
  ranking_agent_failed: '排序 Agent 调用失败', ranking_validation_failed: '排序输出校验失败', ranking_save_failed: '榜单保存失败',
  subscription_partial_failed: '部分订阅失败', validation_failed: '输出校验失败', agent_failed: 'Agent 调用失败', runtime_exception: '运行异常', failed: '失败', blocked: '已阻断',
};
const sourceLabels = { douban: '豆瓣发现', tmdb: 'TMDB', tmdb_recommend: 'TMDB 推荐', tmdb_movies: 'TMDB 电影', tmdb_tv: 'TMDB 剧集', bangumi: 'Bangumi', anilist: 'AniList' };
const exclusionLabels = { invalid_or_unrecognized: '无效或未识别', cheap_media_type: '类型不符', cheap_year: '年代不符', previous_board: '近期已推', watched: '已观看', watched_completed: '已看完', library: '已入库', subscribed: '已订阅', disliked: '已点踩', archived: '已忽略', negative_keyword: '避雷命中', ambiguous_playback_count: '播放次数误写为看完次数', unsupported_playback_claim: '观看经历无法回溯' };
const retrievalPurposeLabels = { trend: '趋势探索', adjacent: '相邻兴趣', directed_search: '定向搜索', new_release: '新作探索', related: '相关推荐', discovery: '发现探索' };
const retrievalLayerLabels = { exact: '精确条件', relaxed: '已放宽', adjacent: '相邻兴趣', public_recommend: '相关推荐' };
const evidenceDimensionLabels = { type_weight: '媒体类型', theme_weight: '题材主题', actor_weight: '演员偏好', director_weight: '导演偏好', region_weight: '地区偏好', year_weight: '年代偏好', rating_weight: '口碑评分', heat_weight: '当前热度', freshness_weight: '新鲜程度', similarity_weight: '内容相似' };
function sourceLabel(value) { return sourceLabels[value] || '其他来源' }
function exclusionLabel(value) { return exclusionLabels[value] || '其他排除原因' }
function retrievalPurposeLabel(value) { return retrievalPurposeLabels[value] || '定向检索' }
function retrievalLayerLabel(value) { return retrievalLayerLabels[value] || value }
function evidenceDimensionLabel(value) { return evidenceDimensionLabels[value] || String(value || '').replace(/_weight$/, '') || '其他证据' }
function countedBoardValues(readValues, labelValue) {
  const counts = new Map();
  boardRecommendations.value.forEach(item => {
    const values = new Set((readValues(item) || []).filter(Boolean));
    values.forEach(value => counts.set(labelValue(value), (counts.get(labelValue(value)) || 0) + 1));
  });
  return [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
}
function formatDateTime(value) {
  if (!value) return '尚未同步'
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '时间未知' : new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

function subTabActive(key) {
  if (activeMain.value === 'profile') return activeProfile.value === key
  return activeAdvanced.value === key
}

function selectSubTab(key) {
  if (activeMain.value === 'profile') activeProfile.value = key;
  else activeAdvanced.value = key;
}

function stageStatus(step) {
  const value = step.statusMetric
    ? latestMetrics.value[step.statusMetric]
    : latestMetrics.value.stage_status?.[step.statusKey || step.key] || '';
  return stageLabels[value] || '未记录'
}

function stageDuration(step) {
  const value = Number(
    step.durationMetric
      ? latestMetrics.value[step.durationMetric]
      : latestMetrics.value.stage_ms?.[step.key],
  );
  if (!Number.isFinite(value) || value < 0) return ''
  if (value < 1000) return `${Math.round(value)} 毫秒`
  return `${(value / 1000).toFixed(value < 10000 ? 1 : 0)} 秒`
}

function runStatusText(value) { return stageLabels[value] || '运行异常' }

function playbackSourceLabel(value) {
  return ({ playback_reporting: '播放记录服务', emby_native: '播放记录服务', unavailable: '不可用' })[value] || '播放记录服务'
}

function playbackConfidenceLabel(value) {
  return ({ high: '高', medium: '中', low: '低' })[value] || '未评估'
}

function cloneConfig(value) {
  return JSON.parse(JSON.stringify(value || {}))
}

function normalizeIncomingConfig(value) {
  const next = cloneConfig(value);
  delete next.profile_access_map;
  const legacyPersona = String(next.persona_prompt || '').trim();
  const personaPreset = String(next.persona_preset || '').trim();
  if (!personaPreset) {
    next.persona_preset = legacyPersona && legacyPersona !== legacyDefaultPersonaPrompt ? 'custom' : 'default';
  }
  if (next.persona_preset !== 'custom' && legacyPersona === legacyDefaultPersonaPrompt) {
    next.persona_prompt = '';
  }
  const legacyPrompt = String(next.agent_prompt || '').trim();
  if (legacyPrompt && !legacyAgentPromptDefaults.has(legacyPrompt)) {
    if (!next.profile_prompt) next.profile_prompt = legacyPrompt;
    if (!next.ranking_prompt) next.ranking_prompt = legacyPrompt;
  }
  delete next.agent_prompt;
  const normalized = { ...cloneConfig(defaults), ...next };
  normalized.playback_enabled = true;
  normalized.emby_identities = Array.isArray(next.emby_identities)
    ? next.emby_identities.filter(identity => identity?.profile_id)
    : [];
  normalized.default_profile_id = next.default_profile_id || normalized.emby_identities[0]?.profile_id || '';
  normalized.emby_library_ids = next.emby_library_ids && typeof next.emby_library_ids === 'object'
    ? cloneConfig(next.emby_library_ids)
    : {};
  delete normalized.media_types;
  delete normalized.exclude_keywords;
  delete normalized.discovery_sources;
  delete normalized.weights;
  return normalized
}

function applyConfig(value) {
  const incoming = normalizeIncomingConfig(value);
  const draft = cloneConfig(form);
  for (const key of new Set([...Object.keys(draft), ...Object.keys(incoming)])) {
    if (JSON.stringify(draft[key]) !== JSON.stringify(lastAppliedConfig[key])) continue
    if (Object.prototype.hasOwnProperty.call(incoming, key)) form[key] = incoming[key];
    else delete form[key];
  }
  lastAppliedConfig = cloneConfig(incoming);
}

watch(() => props.initialConfig, value => {
  runtimeRequest += 1;
  loading.value = false;
  applyConfig(value);
}, { immediate: true, deep: true });
onBeforeUnmount(() => { disposed = true; runtimeRequest += 1; });
async function loadOverview(profileId = selectedProfileId.value, current = () => !disposed) {
  if (!props.api?.get || !profileId) {
    overview.value = null;
    return
  }
  const result = await getApi('overview', { profile_id: profileId });
  if (current() && profileId === selectedProfileId.value) overview.value = result;
}

async function loadRuntime() {
  if (disposed || !props.api?.get) return
  const request = ++runtimeRequest;
  const owner = { api: props.api, id: props.pluginId, sdk: props.hostSdk };
  const current = () => !disposed && request === runtimeRequest && owner.api === props.api
    && owner.id === props.pluginId && owner.sdk === props.hostSdk;
  loading.value = true;
  loadError.value = '';
  try {
    const [statusResult, optionsResult] = await Promise.allSettled([
      getApi('status'),
      getApi('config/options'),
    ]);
    if (!current()) return
    for (const result of [statusResult, optionsResult]) {
      if (result.status === 'rejected' && isApiRequestCancellation(result.reason)) return
    }
    const statusData = statusResult.status === 'fulfilled' ? statusResult.value : null;
    const optionsData = optionsResult.status === 'fulfilled' ? optionsResult.value : null;
    status.value = statusData || status.value;
    availableIdentities.value = Array.isArray(optionsData?.emby_identities) ? optionsData.emby_identities : [];
    availableLibraries.value = optionsData?.emby_libraries && typeof optionsData.emby_libraries === 'object' ? optionsData.emby_libraries : {};
    if (Array.isArray(optionsData?.notification_type_options) && optionsData.notification_type_options.length) {
      notificationTypeOptions.value = optionsData.notification_type_options;
    }
    runtimeDefaults.value = { ...structuredClone(defaults), ...(optionsData?.defaults || {}) };
    let incoming = optionsData?.config;
    const complete = incoming && Object.keys(defaults).every(key => Object.prototype.hasOwnProperty.call(incoming, key));
    if ((props.hostSdk || typeof props.initialConfig?.enabled !== 'boolean') && !complete) {
      try {
        const saved = unwrapResponse(await props.api.get(`plugin/${props.pluginId}`));
        if (!current()) return
        if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
          incoming = { ...(props.initialConfig || {}), ...(incoming || {}), ...saved };
        }
      } catch (error) {
        if (!current() || isApiRequestCancellation(error)) return
        loadError.value = error?.message || '已保存配置加载失败';
      }
    }
    if (!current()) return
    applyConfig({ ...(props.initialConfig || {}), ...(incoming || {}) });
    const failed = [statusResult, optionsResult].find(result => result.status === 'rejected');
    if (failed && !loadError.value) loadError.value = failed.reason?.message || '运行信息加载失败';
    await loadOverview(selectedProfileId.value, current);
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (current()) loadError.value = error?.message || '运行信息加载失败';
  } finally {
    if (current()) loading.value = false;
  }
}

function saveConfig() {
  const payload = cloneConfig(form);
  delete payload.profile_access_map;
  delete payload._validation_errors;
  emit('save', payload);
}

function showActionFeedback(color, message) {
  actionFeedback.color = color;
  actionFeedback.message = message;
  actionFeedback.show = true;
}

async function exportProfileData() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  const owner = { api: props.api, id: props.pluginId, sdk: props.hostSdk, profile: selectedProfileId.value, revision: exportRevision };
  const current = () => !disposed && owner.api === props.api && owner.id === props.pluginId
    && owner.sdk === props.hostSdk && owner.profile === selectedProfileId.value && owner.revision === exportRevision;
  const label = String(selectedIdentity.value?.username || owner.profile).replace(/[^A-Za-z0-9._-]+/g, '_');
  dataActionLoading.value = 'export';
  try {
    const data = await getApi('data/export', { profile_id: owner.profile });
    if (!current()) return
    const content = JSON.stringify(data, null, 2);
    const blob = new Blob([content], { type: 'application/json;charset=utf-8' });
    const outcome = await deliverFile(blob, `agentrank-${label || 'profile'}-${new Date().toISOString().slice(0, 10)}.json`, owner.sdk, current);
    if (!current() || outcome === 'cancelled' || outcome === 'stale') return
    showActionFeedback('success', outcome === 'shared' ? '脱敏数据已交给所选保存或分享目标' : '脱敏数据下载已开始');
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '数据导出失败');
  } finally {
    if (!disposed && owner.api === props.api) dataActionLoading.value = '';
  }
}

async function confirmLearningReset() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  dataActionLoading.value = 'learning';
  try {
    await postApi('data/reset/learning', {
      profile_id: selectedProfileId.value,
      confirm: true,
    });
    learningResetDialog.value = false;
    await loadOverview(selectedProfileId.value);
    showActionFeedback('success', '交互学习已重置，播放记录、榜单、归档和人工标签已保留');
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '重置交互学习失败');
  } finally {
    dataActionLoading.value = '';
  }
}

function openFullReset() {
  fullResetStage.value = 'prepare';
  fullResetPhrase.value = '';
  fullResetConfirmation.value = null;
  fullResetDialog.value = true;
}

function closeFullReset() {
  if (dataActionLoading.value) return
  fullResetDialog.value = false;
  fullResetStage.value = 'prepare';
  fullResetPhrase.value = '';
  fullResetConfirmation.value = null;
}

async function prepareFullReset() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  dataActionLoading.value = 'full-prepare';
  try {
    fullResetConfirmation.value = await postApi('data/reset/full/prepare', {
      profile_id: selectedProfileId.value,
    });
    fullResetStage.value = 'confirm';
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '无法准备清空全部数据');
  } finally {
    dataActionLoading.value = '';
  }
}

async function confirmFullReset() {
  if (fullResetPhrase.value !== '清空全部数据' || !fullResetConfirmation.value?.confirmation_token || dataActionLoading.value) return
  dataActionLoading.value = 'full-reset';
  try {
    await postApi('data/reset/full', {
      profile_id: selectedProfileId.value,
      confirmation_token: fullResetConfirmation.value.confirmation_token,
    });
    const snapshot = await postApi('playback/sync', {
      profile_id: selectedProfileId.value,
    });
    status.value = { ...status.value, playback: snapshot };
    await postApi('refresh', {
      profile_id: selectedProfileId.value,
    });
    fullResetDialog.value = false;
    fullResetStage.value = 'prepare';
    fullResetPhrase.value = '';
    fullResetConfirmation.value = null;
    await loadOverview(selectedProfileId.value);
    showActionFeedback('success', '全部数据已重置，正在重新同步播放记录并生成画像');
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '清空全部数据失败');
  } finally {
    dataActionLoading.value = '';
  }
}

async function syncPlayback() {
  if (!props.api?.post || !selectedProfileId.value) return
  loading.value = true;
  try {
    const snapshot = await postApi('playback/sync', { profile_id: selectedProfileId.value });
    status.value = { ...status.value, playback: snapshot };
    await loadOverview(selectedProfileId.value);
    actionFeedback.show = true;
    actionFeedback.color = snapshot?.status === 'ready' || snapshot?.status === 'cached' ? 'success' : 'warning';
    actionFeedback.message = snapshot?.message || '播放画像同步完成';
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    actionFeedback.show = true;
    actionFeedback.color = 'error';
    actionFeedback.message = error?.message || '播放画像同步失败';
  } finally {
    loading.value = false;
  }
}

function playbackStatusText(snapshot) {
  const labels = {
    idle: '尚未同步',
    ready: '已就绪',
    cached: '使用最近快照',
    not_installed: '未安装 Playback Reporting',
    permission_error: 'Playback Reporting 权限不足',
    transient_error: '服务暂时不可用',
    emby_unavailable: 'Emby 服务不可用',
  };
  return labels[snapshot?.status] || snapshot?.status || '尚未同步'
}

function promptSummary(key) {
  return String(form[key] || '').replace(/\s+/g, ' ').trim() || '尚未设置'
}

function openPromptEditor(definition) {
  promptEditor.key = definition.key;
  promptEditor.draft = String(form[definition.key] || defaults[definition.key] || '');
  promptEditor.open = true;
}

function restorePromptEditor() {
  const key = promptEditor.key;
  promptEditor.draft = String(runtimeDefaults.value[key] || defaults[key] || '');
}

function cancelPromptEditor() {
  promptEditor.open = false;
  promptEditor.key = '';
  promptEditor.draft = '';
}

function applyPromptEditor() {
  const value = promptEditor.draft.trim();
  if (!value || value.length > 4000) return
  form[promptEditor.key] = value;
  cancelPromptEditor();
}

function requestClearProfile() {
  if (!selectedProfileId.value) {
    actionFeedback.show = true;
    actionFeedback.color = 'warning';
    actionFeedback.message = '请先选择默认 Emby 画像身份';
    return
  }
  clearProfileDialog.value = true;
}

function cancelClearProfile() {
  clearProfileDialog.value = false;
}

async function confirmClearProfile() {
  clearProfileLoading.value = true;
  try {
    await postApi('profile/clear', { profile_id: selectedProfileId.value, confirm: true });
    await postApi('refresh', { profile_id: selectedProfileId.value });
    actionFeedback.color = 'success';
    actionFeedback.message = `${selectedIdentity.value?.username || selectedProfileId.value} 的画像正在重新生成`;
    await loadOverview(selectedProfileId.value);
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    actionFeedback.color = 'error';
    actionFeedback.message = error?.message || '重建画像失败';
  } finally {
    actionFeedback.show = true;
    clearProfileLoading.value = false;
    clearProfileDialog.value = false;
  }
}

onMounted(loadRuntime);
function handleBack() {
  for (const dialog of [fullResetDialog, learningResetDialog, clearProfileDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
__expose({ handleBack });

return (_ctx, _cache) => {
  const _component_VIcon = _resolveComponent("VIcon");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VSwitch = _resolveComponent("VSwitch");
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VToolbar = _resolveComponent("VToolbar");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VListItemTitle = _resolveComponent("VListItemTitle");
  const _component_VListItem = _resolveComponent("VListItem");
  const _component_VList = _resolveComponent("VList");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VCardText = _resolveComponent("VCardText");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VMenu = _resolveComponent("VMenu");
  const _component_VSelect = _resolveComponent("VSelect");
  const _component_VCol = _resolveComponent("VCol");
  const _component_VRow = _resolveComponent("VRow");
  const _component_VCronField = _resolveComponent("VCronField");
  const _component_VTextField = _resolveComponent("VTextField");
  const _component_VSlider = _resolveComponent("VSlider");
  const _component_VBtnToggle = _resolveComponent("VBtnToggle");
  const _component_VTextarea = _resolveComponent("VTextarea");
  const _component_VExpansionPanelTitle = _resolveComponent("VExpansionPanelTitle");
  const _component_VExpansionPanelText = _resolveComponent("VExpansionPanelText");
  const _component_VExpansionPanel = _resolveComponent("VExpansionPanel");
  const _component_VExpansionPanels = _resolveComponent("VExpansionPanels");
  const _component_VProgressCircular = _resolveComponent("VProgressCircular");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VAvatar = _resolveComponent("VAvatar");
  const _component_VCardTitle = _resolveComponent("VCardTitle");
  const _component_VCardSubtitle = _resolveComponent("VCardSubtitle");
  const _component_VCardItem = _resolveComponent("VCardItem");
  const _component_VDialog = _resolveComponent("VDialog");
  const _component_VSnackbar = _resolveComponent("VSnackbar");

  return (_openBlock(), _createElementBlock("div", {
    ref_key: "configRoot",
    ref: configRoot,
    class: "ar-config ar-ui"
  }, [
    _createVNode(_component_VCard, {
      flat: "",
      class: "ar-config__card"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VToolbar, {
          density: "comfortable",
          height: "64",
          class: "ar-config__toolbar"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_VIcon, {
              icon: "mdi-brain",
              size: "20",
              class: "ms-3 me-2 ar-config__icon"
            }),
            _cache[37] || (_cache[37] = _createElementVNode("div", { class: "ar-config__toolbar-title" }, "Agent榜单中心", -1)),
            _createVNode(_component_VSpacer),
            _createElementVNode("div", _hoisted_1, [
              _createElementVNode("div", _hoisted_2, [
                _createElementVNode("span", {
                  id: `${_unref(controlId)}-enabled`,
                  class: "ar-toolbar-switch-label"
                }, "启用插件", 8, _hoisted_3),
                _createVNode(_component_VSwitch, {
                  modelValue: form.enabled,
                  "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((form.enabled) = $event)),
                  "aria-labelledby": `${_unref(controlId)}-enabled`,
                  color: "success",
                  density: "compact",
                  "hide-details": "",
                  inset: "",
                  class: "ar-toolbar-switch"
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
                    class: "ar-config__icon-btn",
                    onClick: _cache[1] || (_cache[1] = $event => (emit('switch')))
                  }))
                : _createCommentVNode("", true)
            ])
          ]),
          _: 1
        }),
        _createElementVNode("div", _hoisted_4, [
          (loading.value)
            ? (_openBlock(), _createBlock(_component_VProgressLinear, {
                key: 0,
                indeterminate: "",
                color: "primary",
                height: "2"
              }))
            : _createCommentVNode("", true)
        ]),
        _createVNode(_component_VDivider),
        _createElementVNode("div", _hoisted_5, [
          _createElementVNode("nav", _hoisted_6, [
            _createVNode(_component_VList, {
              density: "compact",
              nav: "",
              class: "ar-config__nav-list"
            }, {
              default: _withCtx(() => [
                (_openBlock(), _createElementBlock(_Fragment, null, _renderList(mainTabs, (item, index) => {
                  return (_openBlock(), _createElementBlock(_Fragment, {
                    key: item.key
                  }, [
                    (index <= 1)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_7, _toDisplayString(index === 0 ? '概览' : '插件配置'), 1))
                      : _createCommentVNode("", true),
                    _createVNode(_component_VListItem, {
                      active: activeMain.value === item.key,
                      color: "primary",
                      rounded: "lg",
                      class: "ar-config__nav-item",
                      onClick: $event => (activeMain.value = item.key)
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
                    }, 1032, ["active", "onClick"])
                  ], 64))
                }), 64))
              ]),
              _: 1
            })
          ]),
          _createElementVNode("section", _hoisted_8, [
            (currentSubTabs.value.length > 1)
              ? (_openBlock(), _createElementBlock("div", _hoisted_9, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(currentSubTabs.value, (item) => {
                    return (_openBlock(), _createElementBlock("button", {
                      key: item.key,
                      class: _normalizeClass(["ar-config__subtab", { 'ar-config__subtab--active': subTabActive(item.key) }]),
                      type: "button",
                      "aria-pressed": subTabActive(item.key),
                      onClick: $event => (selectSubTab(item.key))
                    }, [
                      _createVNode(_component_VIcon, {
                        icon: item.icon,
                        size: "18",
                        class: "mr-1"
                      }, null, 8, ["icon"]),
                      _createTextVNode(_toDisplayString(item.title), 1)
                    ], 10, _hoisted_10))
                  }), 128))
                ]))
              : _createCommentVNode("", true),
            (currentSubTabs.value.length > 1)
              ? (_openBlock(), _createBlock(_component_VDivider, { key: 1 }))
              : _createCommentVNode("", true),
            _createElementVNode("div", {
              class: _normalizeClass(["ar-config__window", { 'ar-config__window--overview': activeMain.value === 'overview' }])
            }, [
              _withDirectives(_createElementVNode("div", _hoisted_11, [
                _createElementVNode("div", _hoisted_12, [
                  _cache[38] || (_cache[38] = _createElementVNode("span", null, "运行链路步骤", -1)),
                  _createVNode(_component_VChip, {
                    color: runtimeStateColor.value,
                    variant: "tonal",
                    size: "x-small"
                  }, {
                    default: _withCtx(() => [
                      _createTextVNode(_toDisplayString(runtimeStateText.value), 1)
                    ]),
                    _: 1
                  }, 8, ["color"])
                ]),
                _createElementVNode("div", _hoisted_13, [
                  (_openBlock(), _createElementBlock(_Fragment, null, _renderList(pipelineSteps, (step, index) => {
                    return _createElementVNode("div", {
                      key: step.key,
                      class: "ar-config__step"
                    }, [
                      _createElementVNode("span", _hoisted_14, _toDisplayString(index + 1), 1),
                      _createElementVNode("div", _hoisted_15, [
                        _createElementVNode("span", null, _toDisplayString(step.title), 1),
                        _createElementVNode("small", null, [
                          _createTextVNode(_toDisplayString(stageStatus(step)), 1),
                          (stageDuration(step))
                            ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                                _createTextVNode(" · " + _toDisplayString(stageDuration(step)), 1)
                              ], 64))
                            : _createCommentVNode("", true)
                        ])
                      ])
                    ])
                  }), 64))
                ]),
                (currentEnablement.value && !currentEnablement.value.allowed && currentEnablement.value.status !== 'disabled')
                  ? (_openBlock(), _createBlock(_component_VAlert, {
                      key: 0,
                      type: "error",
                      variant: "tonal",
                      density: "compact",
                      class: "mt-3",
                      icon: "mdi-alert-octagon-outline"
                    }, {
                      default: _withCtx(() => [
                        _cache[39] || (_cache[39] = _createElementVNode("strong", null, "Playback Reporting 硬依赖未满足", -1)),
                        _createTextVNode("：" + _toDisplayString(currentEnablement.value.message || '插件无法启用'), 1)
                      ]),
                      _: 1
                    }))
                  : _createCommentVNode("", true),
                _createElementVNode("div", _hoisted_16, [
                  _createElementVNode("div", _hoisted_17, [
                    _createElementVNode("div", _hoisted_18, [
                      _cache[40] || (_cache[40] = _createElementVNode("span", null, "播放样本", -1)),
                      _createVNode(_component_VChip, {
                        color: ['ready', 'cached'].includes(currentPlayback.value?.status) ? 'success' : 'warning',
                        variant: "tonal",
                        size: "x-small"
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode(_toDisplayString(playbackStatusText(currentPlayback.value)), 1)
                        ]),
                        _: 1
                      }, 8, ["color"])
                    ]),
                    _createElementVNode("div", _hoisted_19, [
                      _createElementVNode("span", null, [
                        _cache[41] || (_cache[41] = _createTextVNode("样本 ", -1)),
                        _createElementVNode("strong", null, _toDisplayString(currentPlayback.value?.sample_count || 0), 1)
                      ]),
                      _createElementVNode("span", null, [
                        _cache[42] || (_cache[42] = _createTextVNode("映射 ", -1)),
                        _createElementVNode("strong", null, _toDisplayString(currentPlayback.value?.mapped_count || 0), 1)
                      ]),
                      _createElementVNode("span", null, [
                        _cache[43] || (_cache[43] = _createTextVNode("映射率 ", -1)),
                        _createElementVNode("strong", null, _toDisplayString(playbackMappingRate.value), 1)
                      ]),
                      _createElementVNode("span", null, [
                        _cache[44] || (_cache[44] = _createTextVNode("未映射 ", -1)),
                        _createElementVNode("strong", null, _toDisplayString(currentPlayback.value?.unmapped_count || 0), 1)
                      ])
                    ]),
                    _createElementVNode("div", _hoisted_20, _toDisplayString(selectedIdentity.value?.username || '未选择用户') + " · " + _toDisplayString(formatDateTime(currentPlayback.value?.synced_at)), 1)
                  ]),
                  _createElementVNode("div", _hoisted_21, [
                    _createElementVNode("div", _hoisted_22, [
                      _cache[45] || (_cache[45] = _createElementVNode("span", null, "画像版本", -1)),
                      _createVNode(_component_VChip, {
                        size: "x-small",
                        variant: "outlined"
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode("结构 " + _toDisplayString(overview.value?.profile?.schema_version || '-'), 1)
                        ]),
                        _: 1
                      })
                    ]),
                    _createElementVNode("div", _hoisted_23, "播放证据 " + _toDisplayString(overview.value?.profile?.playback_count || 0) + " 条 · 本轮检索由 Agent 临时策划", 1),
                    _createElementVNode("div", _hoisted_24, [
                      (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(overview.value?.profile?.tags || [], (tag) => {
                        return (_openBlock(), _createBlock(_component_VChip, {
                          key: tag,
                          size: "x-small",
                          variant: "tonal"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(tag), 1)
                          ]),
                          _: 2
                        }, 1024))
                      }), 128)),
                      (!(overview.value?.profile?.tags || []).length)
                        ? (_openBlock(), _createElementBlock("span", _hoisted_25, "暂无稳定偏好标签"))
                        : _createCommentVNode("", true)
                    ])
                  ]),
                  _createElementVNode("div", _hoisted_26, [
                    _createElementVNode("div", _hoisted_27, [
                      _cache[46] || (_cache[46] = _createElementVNode("span", null, "本轮检索轨迹", -1)),
                      _createElementVNode("small", null, _toDisplayString(retrievalActionEntries.value.length) + " 项动作", 1)
                    ]),
                    _createElementVNode("div", _hoisted_28, [
                      (retrievalPlan.value.goal)
                        ? (_openBlock(), _createElementBlock("span", _hoisted_29, [
                            _cache[47] || (_cache[47] = _createElementVNode("b", null, "目标", -1)),
                            _createTextVNode(_toDisplayString(retrievalPlan.value.goal), 1)
                          ]))
                        : _createCommentVNode("", true),
                      (!retrievalActionEntries.value.length)
                        ? (_openBlock(), _createElementBlock("span", _hoisted_30, "等待下一轮 Agent 策划"))
                        : _createCommentVNode("", true)
                    ]),
                    (retrievalActionEntries.value.length)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_31, [
                          _createElementVNode("div", null, [
                            _cache[48] || (_cache[48] = _createElementVNode("small", null, "实际调用", -1)),
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(retrievalActionEntries.value, (action) => {
                              return (_openBlock(), _createElementBlock("span", { key: action }, _toDisplayString(action), 1))
                            }), 128))
                          ]),
                          _createElementVNode("div", null, [
                            _cache[49] || (_cache[49] = _createElementVNode("small", null, "明确限制", -1)),
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(retrievalConstraintEntries.value, (constraint) => {
                              return (_openBlock(), _createElementBlock("span", { key: constraint }, _toDisplayString(constraint), 1))
                            }), 128)),
                            (!retrievalConstraintEntries.value.length)
                              ? (_openBlock(), _createElementBlock("span", _hoisted_32, "本轮无额外硬限制"))
                              : _createCommentVNode("", true)
                          ]),
                          _createElementVNode("div", null, [
                            _cache[50] || (_cache[50] = _createElementVNode("small", null, "放宽轨迹", -1)),
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(retrievalLayerEntries.value, ([key, value]) => {
                              return (_openBlock(), _createElementBlock("span", { key: key }, [
                                _createTextVNode(_toDisplayString(key) + " ", 1),
                                _createElementVNode("b", null, _toDisplayString(value), 1)
                              ]))
                            }), 128)),
                            (!retrievalLayerEntries.value.length)
                              ? (_openBlock(), _createElementBlock("span", _hoisted_33, "本轮未记录放宽层次"))
                              : _createCommentVNode("", true)
                          ]),
                          _createElementVNode("div", null, [
                            _cache[51] || (_cache[51] = _createElementVNode("small", null, "候选处理", -1)),
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(retrievalProcessingEntries.value, ([key, value]) => {
                              return (_openBlock(), _createElementBlock("span", { key: key }, [
                                _createTextVNode(_toDisplayString(key) + " ", 1),
                                _createElementVNode("b", null, _toDisplayString(value), 1)
                              ]))
                            }), 128))
                          ])
                        ]))
                      : _createCommentVNode("", true),
                    (retrievalRelaxationEntries.value.length)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_34, [
                          _cache[52] || (_cache[52] = _createElementVNode("small", null, "受控放宽顺序", -1)),
                          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(retrievalRelaxationEntries.value, (item, index) => {
                            return (_openBlock(), _createElementBlock("span", { key: item }, _toDisplayString(index + 1) + ". " + _toDisplayString(item), 1))
                          }), 128))
                        ]))
                      : _createCommentVNode("", true)
                  ]),
                  _createElementVNode("div", _hoisted_35, [
                    _createElementVNode("div", _hoisted_36, [
                      _cache[53] || (_cache[53] = _createElementVNode("span", null, "冻结候选", -1)),
                      _createElementVNode("small", null, _toDisplayString(latestMetrics.value.candidate_count || 0) + " 项", 1)
                    ]),
                    _createElementVNode("div", _hoisted_37, [
                      _createElementVNode("div", null, [
                        _cache[54] || (_cache[54] = _createElementVNode("small", null, "候选来源", -1)),
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(candidateSourceEntries.value, ([key, value]) => {
                          return (_openBlock(), _createElementBlock("span", { key: key }, [
                            _createTextVNode(_toDisplayString(key) + " ", 1),
                            _createElementVNode("b", null, _toDisplayString(value), 1)
                          ]))
                        }), 128)),
                        (!candidateSourceEntries.value.length)
                          ? (_openBlock(), _createElementBlock("span", _hoisted_38, "暂无统计"))
                          : _createCommentVNode("", true)
                      ]),
                      _createElementVNode("div", null, [
                        _cache[55] || (_cache[55] = _createElementVNode("small", null, "排除统计", -1)),
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(candidateExclusionEntries.value, ([key, value]) => {
                          return (_openBlock(), _createElementBlock("span", { key: key }, [
                            _createTextVNode(_toDisplayString(key) + " ", 1),
                            _createElementVNode("b", null, _toDisplayString(value), 1)
                          ]))
                        }), 128)),
                        (!candidateExclusionEntries.value.length)
                          ? (_openBlock(), _createElementBlock("span", _hoisted_39, "本轮未触发排除"))
                          : _createCommentVNode("", true)
                      ])
                    ]),
                    (sourceErrorEntries.value.length)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_40, [
                          _createVNode(_component_VIcon, {
                            icon: "mdi-alert-circle-outline",
                            size: "15",
                            color: "warning"
                          }),
                          _createElementVNode("span", null, _toDisplayString(sourceErrorsText.value), 1)
                        ]))
                      : _createCommentVNode("", true)
                  ]),
                  _createElementVNode("div", _hoisted_41, [
                    _createElementVNode("div", _hoisted_42, [
                      _cache[56] || (_cache[56] = _createElementVNode("span", null, "本轮判断依据", -1)),
                      _createElementVNode("small", null, _toDisplayString(boardRecommendations.value.length) + " 项推荐", 1)
                    ]),
                    _createElementVNode("div", _hoisted_43, [
                      _createElementVNode("div", null, [
                        _cache[57] || (_cache[57] = _createElementVNode("small", null, "主要证据维度", -1)),
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(judgmentDimensionEntries.value, ([key, value]) => {
                          return (_openBlock(), _createElementBlock("span", { key: key }, [
                            _createTextVNode(_toDisplayString(key) + " ", 1),
                            _createElementVNode("b", null, _toDisplayString(value), 1)
                          ]))
                        }), 128)),
                        (!judgmentDimensionEntries.value.length)
                          ? (_openBlock(), _createElementBlock("span", _hoisted_44, "暂无已核验证据"))
                          : _createCommentVNode("", true)
                      ]),
                      _createElementVNode("div", null, [
                        _cache[58] || (_cache[58] = _createElementVNode("small", null, "候选事实来源", -1)),
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(judgmentSourceEntries.value, ([key, value]) => {
                          return (_openBlock(), _createElementBlock("span", { key: key }, [
                            _createTextVNode(_toDisplayString(key) + " ", 1),
                            _createElementVNode("b", null, _toDisplayString(value), 1)
                          ]))
                        }), 128)),
                        (!judgmentSourceEntries.value.length)
                          ? (_openBlock(), _createElementBlock("span", _hoisted_45, "暂无来源记录"))
                          : _createCommentVNode("", true)
                      ])
                    ]),
                    (judgmentTagEntries.value.length)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_46, [
                          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(judgmentTagEntries.value, ([key, value]) => {
                            return (_openBlock(), _createBlock(_component_VChip, {
                              key: key,
                              size: "x-small",
                              variant: "tonal"
                            }, {
                              default: _withCtx(() => [
                                _createTextVNode(_toDisplayString(key) + " · " + _toDisplayString(value), 1)
                              ]),
                              _: 2
                            }, 1024))
                          }), 128))
                        ]))
                      : _createCommentVNode("", true),
                    (retrievalSignalEntries.value.length)
                      ? (_openBlock(), _createElementBlock("div", _hoisted_47, [
                          _cache[59] || (_cache[59] = _createElementVNode("small", null, "Agent 本轮软信号", -1)),
                          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(retrievalSignalEntries.value, (item) => {
                            return (_openBlock(), _createElementBlock("span", { key: item }, _toDisplayString(item), 1))
                          }), 128))
                        ]))
                      : _createCommentVNode("", true)
                  ])
                ]),
                (loadError.value)
                  ? (_openBlock(), _createBlock(_component_VAlert, {
                      key: 1,
                      density: "compact",
                      type: "error",
                      variant: "tonal",
                      class: "mt-3"
                    }, {
                      default: _withCtx(() => [
                        _createTextVNode(_toDisplayString(loadError.value), 1)
                      ]),
                      _: 1
                    }))
                  : _createCommentVNode("", true),
                (status.value.validation_errors?.length)
                  ? (_openBlock(), _createBlock(_component_VAlert, {
                      key: 2,
                      density: "compact",
                      type: "warning",
                      variant: "tonal",
                      class: "mt-3"
                    }, {
                      default: _withCtx(() => [
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(status.value.validation_errors, (item) => {
                          return (_openBlock(), _createElementBlock("div", { key: item }, _toDisplayString(item), 1))
                        }), 128))
                      ]),
                      _: 1
                    }))
                  : _createCommentVNode("", true),
                _createElementVNode("div", _hoisted_48, [
                  _createVNode(_component_VIcon, {
                    icon: "mdi-shield-refresh-outline",
                    size: "16",
                    class: "ar-config__muted-icon"
                  }),
                  _cache[60] || (_cache[60] = _createElementVNode("span", null, "Agent、候选或保存失败时保留旧画像与旧榜单，不执行订阅。", -1)),
                  (overview.value?.latest_run?.status)
                    ? (_openBlock(), _createBlock(_component_VChip, {
                        key: 0,
                        size: "x-small",
                        variant: "outlined"
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode("最近运行 " + _toDisplayString(runStatusText(overview.value.latest_run.status)), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode("", true)
                ])
              ], 512), [
                [_vShow, activeMain.value === 'overview']
              ]),
              _withDirectives(_createElementVNode("div", _hoisted_49, [
                _cache[71] || (_cache[71] = _createElementVNode("div", { class: "ar-config__section-title" }, "基础设置", -1)),
                _createElementVNode("div", _hoisted_50, [
                  _createElementVNode("section", _hoisted_51, [
                    _createElementVNode("div", _hoisted_52, [
                      _createVNode(_component_VIcon, {
                        icon: "mdi-account-search-outline",
                        size: "17",
                        class: "ar-config__group-icon"
                      }),
                      _cache[62] || (_cache[62] = _createElementVNode("span", null, "画像来源", -1)),
                      _createVNode(_component_VMenu, {
                        location: "bottom start",
                        "max-width": "360"
                      }, {
                        activator: _withCtx(({ props: helpProps }) => [
                          _createVNode(_component_VBtn, _mergeProps(helpProps, {
                            icon: "mdi-help-circle-outline",
                            variant: "text",
                            size: "x-small",
                            title: "画像来源说明",
                            "aria-label": "画像来源说明",
                            class: "ar-config__help-btn"
                          }), null, 16)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VCard, null, {
                            default: _withCtx(() => [
                              _createVNode(_component_VCardText, { class: "text-body-2" }, {
                                default: _withCtx(() => [...(_cache[61] || (_cache[61] = [
                                  _createTextVNode("Emby 画像身份由媒体库与用户组成；只同步所选用户在所选内容库中的 Playback Reporting 记录。", -1)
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
                    _createVNode(_component_VRow, { class: "ar-form-grid" }, {
                      default: _withCtx(() => [
                        _createVNode(_component_VCol, {
                          cols: "12",
                          md: "4",
                          class: "ar-form-cell ar-form-cell--4"
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VSelect, {
                              modelValue: selectedServerName.value,
                              "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((selectedServerName).value = $event)),
                              items: serverOptions.value,
                              label: "媒体库",
                              density: "compact",
                              variant: "outlined",
                              "hide-details": ""
                            }, null, 8, ["modelValue", "items"])
                          ]),
                          _: 1
                        }),
                        _createVNode(_component_VCol, {
                          cols: "12",
                          md: "4",
                          class: "ar-form-cell ar-form-cell--4"
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VSelect, {
                              modelValue: selectedUserProfileId.value,
                              "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((selectedUserProfileId).value = $event)),
                              items: userOptions.value,
                              label: "用户",
                              density: "compact",
                              variant: "outlined",
                              "hide-details": "",
                              disabled: !selectedServerName.value
                            }, null, 8, ["modelValue", "items", "disabled"])
                          ]),
                          _: 1
                        }),
                        _createVNode(_component_VCol, {
                          cols: "12",
                          md: "4",
                          class: "ar-form-cell ar-form-cell--4"
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VSelect, {
                              modelValue: selectedLibraryIds.value,
                              "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((selectedLibraryIds).value = $event)),
                              ref_key: "librarySelect",
                              ref: librarySelect,
                              items: libraryOptions.value,
                              "item-title": "title",
                              "item-value": "value",
                              label: "内容库筛选",
                              multiple: "",
                              clearable: "",
                              density: "compact",
                              variant: "outlined",
                              "hide-details": "",
                              disabled: !selectedUserProfileId.value,
                              class: "ar-config__library-select"
                            }, {
                              selection: _withCtx(({ item, index }) => [
                                (index < librarySelectionLimit.value)
                                  ? (_openBlock(), _createElementBlock("span", _hoisted_53, [
                                      _createElementVNode("span", {
                                        class: "ar-config__select-summary-primary",
                                        title: item.title
                                      }, _toDisplayString(item.title), 9, _hoisted_54),
                                      (index === librarySelectionLimit.value - 1 && selectedLibraryOverflowCount.value)
                                        ? (_openBlock(), _createElementBlock("span", {
                                            key: 0,
                                            class: "ar-config__select-summary-count",
                                            title: selectedLibraryNames.value.slice(librarySelectionLimit.value).join('、')
                                          }, "+" + _toDisplayString(selectedLibraryOverflowCount.value), 9, _hoisted_55))
                                        : _createCommentVNode("", true)
                                    ]))
                                  : _createCommentVNode("", true)
                              ]),
                              _: 1
                            }, 8, ["modelValue", "items", "disabled"])
                          ]),
                          _: 1
                        })
                      ]),
                      _: 1
                    })
                  ]),
                  _createElementVNode("section", _hoisted_56, [
                    _createElementVNode("div", _hoisted_57, [
                      _createVNode(_component_VIcon, {
                        icon: "mdi-calendar-clock",
                        size: "17",
                        class: "ar-config__group-icon"
                      }),
                      _cache[63] || (_cache[63] = _createElementVNode("span", null, "运行计划", -1))
                    ]),
                    _createElementVNode("div", _hoisted_58, [
                      _createElementVNode("div", _hoisted_59, [
                        _createElementVNode("span", {
                          id: `${_unref(controlId)}-onlyonce`
                        }, "立即运行", 8, _hoisted_60),
                        _createVNode(_component_VSwitch, {
                          modelValue: form.onlyonce,
                          "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((form.onlyonce) = $event)),
                          "aria-labelledby": `${_unref(controlId)}-onlyonce`,
                          color: "primary",
                          density: "compact",
                          "hide-details": "",
                          inset: "",
                          disabled: !form.enabled || !form.emby_identities.length || currentEnablement.value?.allowed === false
                        }, null, 8, ["modelValue", "aria-labelledby", "disabled"])
                      ]),
                      _createElementVNode("div", _hoisted_61, [
                        _createElementVNode("span", {
                          id: `${_unref(controlId)}-schedule`
                        }, "周期运行", 8, _hoisted_62),
                        _createVNode(_component_VSwitch, {
                          modelValue: form.schedule_enabled,
                          "onUpdate:modelValue": _cache[6] || (_cache[6] = $event => ((form.schedule_enabled) = $event)),
                          "aria-labelledby": `${_unref(controlId)}-schedule`,
                          color: "success",
                          density: "compact",
                          "hide-details": "",
                          inset: ""
                        }, null, 8, ["modelValue", "aria-labelledby"])
                      ])
                    ]),
                    _createVNode(_component_VCronField, {
                      modelValue: form.cron,
                      "onUpdate:modelValue": _cache[7] || (_cache[7] = $event => ((form.cron) = $event)),
                      label: "运行周期",
                      density: "compact",
                      variant: "outlined",
                      "hide-details": "",
                      disabled: !form.schedule_enabled,
                      class: "mt-3"
                    }, null, 8, ["modelValue", "disabled"])
                  ]),
                  _createElementVNode("section", _hoisted_63, [
                    _createElementVNode("div", _hoisted_64, [
                      _createVNode(_component_VIcon, {
                        icon: "mdi-format-list-checks",
                        size: "17",
                        class: "ar-config__group-icon"
                      }),
                      _cache[65] || (_cache[65] = _createElementVNode("span", null, "榜单行为", -1)),
                      _createVNode(_component_VMenu, {
                        location: "bottom start",
                        "max-width": "360"
                      }, {
                        activator: _withCtx(({ props: helpProps }) => [
                          _createVNode(_component_VBtn, _mergeProps(helpProps, {
                            icon: "mdi-help-circle-outline",
                            variant: "text",
                            size: "x-small",
                            title: "榜单行为说明",
                            "aria-label": "榜单行为说明",
                            class: "ar-config__help-btn"
                          }), null, 16)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VCard, null, {
                            default: _withCtx(() => [
                              _createVNode(_component_VCardText, { class: "text-body-2" }, {
                                default: _withCtx(() => [...(_cache[64] || (_cache[64] = [
                                  _createTextVNode("订阅门槛只限制通知确认和自动订阅，不过滤榜单；后端始终保留最多 10 项硬保护。", -1)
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
                    _createVNode(_component_VRow, { class: "ar-form-grid" }, {
                      default: _withCtx(() => [
                        _createVNode(_component_VCol, {
                          cols: "12",
                          md: form.action_mode === 'auto_subscribe' ? 6 : 12,
                          class: _normalizeClass(["ar-form-cell", form.action_mode === 'auto_subscribe' ? 'ar-form-cell--6' : ''])
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VSelect, {
                              modelValue: form.action_mode,
                              "onUpdate:modelValue": _cache[8] || (_cache[8] = $event => ((form.action_mode) = $event)),
                              items: actionOptions,
                              label: "动作模式",
                              density: "compact",
                              variant: "outlined",
                              "hide-details": ""
                            }, null, 8, ["modelValue"])
                          ]),
                          _: 1
                        }, 8, ["md", "class"]),
                        (form.action_mode === 'auto_subscribe')
                          ? (_openBlock(), _createBlock(_component_VCol, {
                              key: 0,
                              cols: "12",
                              md: "6",
                              class: "ar-form-cell ar-form-cell--6"
                            }, {
                              default: _withCtx(() => [
                                _createVNode(_component_VTextField, {
                                  modelValue: form.auto_subscribe_top_n,
                                  "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((form.auto_subscribe_top_n) = $event)),
                                  modelModifiers: { number: true },
                                  type: "number",
                                  min: "0",
                                  max: "10",
                                  label: "订阅数量",
                                  suffix: "项",
                                  density: "compact",
                                  variant: "outlined",
                                  "hide-details": ""
                                }, null, 8, ["modelValue"])
                              ]),
                              _: 1
                            }))
                          : _createCommentVNode("", true),
                        (form.action_mode !== 'update')
                          ? (_openBlock(), _createBlock(_component_VCol, {
                              key: 1,
                              cols: "12",
                              class: "ar-form-cell"
                            }, {
                              default: _withCtx(() => [
                                _createElementVNode("div", _hoisted_65, [
                                  _cache[66] || (_cache[66] = _createElementVNode("span", null, "订阅门槛", -1)),
                                  _createElementVNode("strong", null, "最低支持度 " + _toDisplayString(Math.round(form.confidence_threshold * 100)) + "%", 1)
                                ]),
                                _createVNode(_component_VSlider, {
                                  modelValue: form.confidence_threshold,
                                  "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((form.confidence_threshold) = $event)),
                                  min: 0,
                                  max: 1,
                                  step: 0.05,
                                  color: "primary",
                                  "hide-details": "",
                                  "thumb-label": ""
                                }, null, 8, ["modelValue"])
                              ]),
                              _: 1
                            }))
                          : _createCommentVNode("", true)
                      ]),
                      _: 1
                    })
                  ]),
                  _createElementVNode("section", _hoisted_66, [
                    _createElementVNode("div", _hoisted_67, [
                      _createVNode(_component_VIcon, {
                        icon: "mdi-page-layout-sidebar-left",
                        size: "17",
                        class: "ar-config__group-icon"
                      }),
                      _cache[67] || (_cache[67] = _createElementVNode("span", null, "页面入口", -1))
                    ]),
                    _createElementVNode("div", _hoisted_68, [
                      _createElementVNode("div", _hoisted_69, [
                        _createElementVNode("span", {
                          id: `${_unref(controlId)}-discovery`
                        }, "开启发现页", 8, _hoisted_70),
                        _createVNode(_component_VSwitch, {
                          modelValue: form.discovery_page_enabled,
                          "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((form.discovery_page_enabled) = $event)),
                          "aria-labelledby": `${_unref(controlId)}-discovery`,
                          color: "success",
                          density: "compact",
                          "hide-details": "",
                          inset: ""
                        }, null, 8, ["modelValue", "aria-labelledby"])
                      ])
                    ]),
                    _cache[68] || (_cache[68] = _createElementVNode("div", { class: "ar-config__hint mt-2" }, "在侧边栏发现区显示 Agent 榜单中心入口。", -1))
                  ]),
                  _createElementVNode("section", _hoisted_71, [
                    _createElementVNode("div", _hoisted_72, [
                      _createVNode(_component_VIcon, {
                        icon: "mdi-bell-outline",
                        size: "17",
                        class: "ar-config__group-icon"
                      }),
                      _cache[70] || (_cache[70] = _createElementVNode("span", null, "后台提醒", -1)),
                      _createVNode(_component_VMenu, {
                        location: "bottom start",
                        "max-width": "360"
                      }, {
                        activator: _withCtx(({ props: helpProps }) => [
                          _createVNode(_component_VBtn, _mergeProps(helpProps, {
                            icon: "mdi-help-circle-outline",
                            variant: "text",
                            size: "x-small",
                            title: "后台提醒说明",
                            "aria-label": "后台提醒说明",
                            class: "ar-config__help-btn"
                          }), null, 16)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_VCard, null, {
                            default: _withCtx(() => [
                              _createVNode(_component_VCardText, { class: "text-body-2" }, {
                                default: _withCtx(() => [...(_cache[69] || (_cache[69] = [
                                  _createTextVNode("待办事项始终同步发送 Telegram 交互通知；在页面或 Telegram 任一端处理后，原问题会从另一端同步收束。榜单和运行提醒仍按此设置发送。", -1)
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
                    _createElementVNode("div", _hoisted_73, [
                      _createElementVNode("div", _hoisted_74, [
                        _createElementVNode("div", _hoisted_75, [
                          _createElementVNode("span", {
                            id: `${_unref(controlId)}-notify`
                          }, "后台提醒", 8, _hoisted_76),
                          _createVNode(_component_VSwitch, {
                            modelValue: form.notify,
                            "onUpdate:modelValue": _cache[12] || (_cache[12] = $event => ((form.notify) = $event)),
                            "aria-labelledby": `${_unref(controlId)}-notify`,
                            color: "success",
                            density: "compact",
                            "hide-details": "",
                            inset: ""
                          }, null, 8, ["modelValue", "aria-labelledby"])
                        ])
                      ]),
                      _createVNode(_component_VSelect, {
                        modelValue: form.notification_type,
                        "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((form.notification_type) = $event)),
                        items: notificationTypeOptions.value,
                        label: "通知类型",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": "",
                        disabled: !form.notify
                      }, null, 8, ["modelValue", "items", "disabled"])
                    ])
                  ])
                ])
              ], 512), [
                [_vShow, activeMain.value === 'basic']
              ]),
              _withDirectives(_createElementVNode("div", _hoisted_77, [
                _createElementVNode("div", _hoisted_78, [
                  _createElementVNode("div", _hoisted_79, [
                    _cache[73] || (_cache[73] = _createElementVNode("div", { class: "ar-config__section-title mb-0" }, "播放画像", -1)),
                    _createVNode(_component_VMenu, {
                      location: "bottom start",
                      "max-width": "360"
                    }, {
                      activator: _withCtx(({ props: helpProps }) => [
                        _createVNode(_component_VBtn, _mergeProps(helpProps, {
                          icon: "mdi-help-circle-outline",
                          variant: "text",
                          size: "x-small",
                          title: "播放来源说明",
                          "aria-label": "播放来源说明",
                          class: "ar-config__help-btn"
                        }), null, 16)
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_VCard, null, {
                          default: _withCtx(() => [
                            _createVNode(_component_VCardText, { class: "text-body-2" }, {
                              default: _withCtx(() => [...(_cache[72] || (_cache[72] = [
                                _createTextVNode("播放样本只来自 Playback Reporting；未就绪时插件保持停用，不会切换到其他画像来源。", -1)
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
                  _createVNode(_component_VBtn, {
                    size: "small",
                    variant: "tonal",
                    color: "primary",
                    "prepend-icon": "mdi-sync",
                    loading: loading.value,
                    disabled: !form.enabled || !selectedProfileId.value,
                    onClick: syncPlayback
                  }, {
                    default: _withCtx(() => [...(_cache[74] || (_cache[74] = [
                      _createTextVNode("同步数据", -1)
                    ]))]),
                    _: 1
                  }, 8, ["loading", "disabled"])
                ]),
                _createElementVNode("section", _hoisted_80, [
                  (currentEnablement.value?.allowed === false)
                    ? (_openBlock(), _createBlock(_component_VAlert, {
                        key: 0,
                        density: "compact",
                        type: "error",
                        variant: "tonal",
                        class: "mb-3"
                      }, {
                        default: _withCtx(() => [
                          _createElementVNode("div", _hoisted_81, [
                            _createElementVNode("strong", null, _toDisplayString(playbackStatusText(currentPlayback.value)), 1),
                            (currentPlayback.value?.source)
                              ? (_openBlock(), _createBlock(_component_VChip, {
                                  key: 0,
                                  size: "x-small",
                                  variant: "outlined"
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode(_toDisplayString(playbackSourceLabel(currentPlayback.value.source)), 1)
                                  ]),
                                  _: 1
                                }))
                              : _createCommentVNode("", true)
                          ]),
                          _createElementVNode("div", _hoisted_82, _toDisplayString(currentEnablement.value?.message || currentPlayback.value?.message || 'Playback Reporting 是硬依赖；未安装或无权限时插件无法开启。'), 1)
                        ]),
                        _: 1
                      }))
                    : (_openBlock(), _createElementBlock("div", _hoisted_83, [
                        _createVNode(_component_VIcon, {
                          icon: ['ready', 'cached'].includes(currentPlayback.value?.status) ? 'mdi-check-circle-outline' : 'mdi-information-outline',
                          color: ['ready', 'cached'].includes(currentPlayback.value?.status) ? 'success' : undefined,
                          size: "18",
                          class: "ar-config__playback-icon"
                        }, null, 8, ["icon", "color"]),
                        _createElementVNode("div", _hoisted_84, [
                          _createElementVNode("div", _hoisted_85, [
                            _createElementVNode("strong", null, _toDisplayString(playbackStatusText(currentPlayback.value)), 1),
                            (currentPlayback.value?.source)
                              ? (_openBlock(), _createBlock(_component_VChip, {
                                  key: 0,
                                  size: "x-small",
                                  variant: "outlined"
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode(_toDisplayString(playbackSourceLabel(currentPlayback.value.source)), 1)
                                  ]),
                                  _: 1
                                }))
                              : _createCommentVNode("", true),
                            (currentPlayback.value?.confidence)
                              ? (_openBlock(), _createBlock(_component_VChip, {
                                  key: 1,
                                  size: "x-small",
                                  variant: "outlined"
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode("置信度 " + _toDisplayString(playbackConfidenceLabel(currentPlayback.value.confidence)), 1)
                                  ]),
                                  _: 1
                                }))
                              : _createCommentVNode("", true),
                            _createElementVNode("span", _hoisted_86, _toDisplayString(currentEnablement.value?.message || currentPlayback.value?.message || 'Playback Reporting 已就绪'), 1)
                          ]),
                          (currentPlayback.value?.synced_at)
                            ? (_openBlock(), _createElementBlock("div", _hoisted_87, "最近同步：" + _toDisplayString(formatDateTime(currentPlayback.value.synced_at)) + " · 样本 " + _toDisplayString(currentPlayback.value.sample_count || 0) + " · 已映射 " + _toDisplayString(currentPlayback.value.mapped_count || 0) + " · 未映射 " + _toDisplayString(currentPlayback.value.unmapped_count || 0), 1))
                            : _createCommentVNode("", true)
                        ])
                      ])),
                  _createVNode(_component_VRow, { class: "ar-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "ar-form-cell ar-form-cell--3"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.playback_recent_days,
                            "onUpdate:modelValue": _cache[14] || (_cache[14] = $event => ((form.playback_recent_days) = $event)),
                            modelModifiers: { number: true },
                            type: "number",
                            min: "1",
                            max: "3650",
                            label: "回溯天数",
                            suffix: "天",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "ar-form-cell ar-form-cell--3"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.playback_abandon_minutes,
                            "onUpdate:modelValue": _cache[15] || (_cache[15] = $event => ((form.playback_abandon_minutes) = $event)),
                            modelModifiers: { number: true },
                            type: "number",
                            min: "1",
                            max: "240",
                            label: "弃看分钟",
                            suffix: "分钟",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "ar-form-cell ar-form-cell--3"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.playback_cache_days,
                            "onUpdate:modelValue": _cache[16] || (_cache[16] = $event => ((form.playback_cache_days) = $event)),
                            modelModifiers: { number: true },
                            type: "number",
                            min: "1",
                            max: "30",
                            label: "快照天数",
                            suffix: "天",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        sm: "6",
                        md: "3",
                        class: "ar-form-cell ar-form-cell--3"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.minimum_samples,
                            "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((form.minimum_samples) = $event)),
                            modelModifiers: { number: true },
                            type: "number",
                            min: "1",
                            max: "100",
                            label: "最少样本",
                            suffix: "条",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        class: "ar-form-cell ar-form-cell--12"
                      }, {
                        default: _withCtx(() => [
                          _createElementVNode("div", _hoisted_88, [
                            _cache[75] || (_cache[75] = _createElementVNode("span", null, "完播阈值", -1)),
                            _createElementVNode("strong", null, _toDisplayString(Math.round(form.playback_completion_threshold * 100)) + "%", 1)
                          ]),
                          _createVNode(_component_VSlider, {
                            modelValue: form.playback_completion_threshold,
                            "onUpdate:modelValue": _cache[18] || (_cache[18] = $event => ((form.playback_completion_threshold) = $event)),
                            min: 0.5,
                            max: 1,
                            step: 0.05,
                            color: "primary",
                            "hide-details": "",
                            "thumb-label": ""
                          }, null, 8, ["modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]),
                _createElementVNode("section", _hoisted_89, [
                  _createElementVNode("div", _hoisted_90, [
                    _createVNode(_component_VIcon, {
                      icon: "mdi-refresh-auto",
                      size: "17",
                      class: "ar-config__group-icon"
                    }),
                    _cache[77] || (_cache[77] = _createElementVNode("span", null, "画像更新", -1)),
                    _createVNode(_component_VMenu, {
                      location: "bottom start",
                      "max-width": "360"
                    }, {
                      activator: _withCtx(({ props: helpProps }) => [
                        _createVNode(_component_VBtn, _mergeProps(helpProps, {
                          icon: "mdi-help-circle-outline",
                          variant: "text",
                          size: "x-small",
                          title: "画像更新说明",
                          "aria-label": "画像更新说明",
                          class: "ar-config__help-btn"
                        }), null, 16)
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_VCard, null, {
                          default: _withCtx(() => [
                            _createVNode(_component_VCardText, { class: "text-body-2" }, {
                              default: _withCtx(() => [...(_cache[76] || (_cache[76] = [
                                _createTextVNode("智能更新只在播放记录、人工标签或画像规则变化时重建；每轮重建会增加 Agent 调用，仅用于调试或特殊需求。", -1)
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
                  _createVNode(_component_VBtnToggle, {
                    modelValue: profileUpdateMode.value,
                    "onUpdate:modelValue": _cache[19] || (_cache[19] = $event => ((profileUpdateMode).value = $event)),
                    color: "primary",
                    variant: "text",
                    mandatory: "",
                    class: "ar-config__mode-toggle"
                  }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VBtn, {
                        variant: "text",
                        class: "ar-config__mode-btn",
                        value: "smart",
                        "prepend-icon": "mdi-auto-fix"
                      }, {
                        default: _withCtx(() => [...(_cache[78] || (_cache[78] = [
                          _createTextVNode("智能更新", -1)
                        ]))]),
                        _: 1
                      }),
                      _createVNode(_component_VBtn, {
                        variant: "text",
                        class: "ar-config__mode-btn",
                        value: "rebuild",
                        "prepend-icon": "mdi-refresh"
                      }, {
                        default: _withCtx(() => [...(_cache[79] || (_cache[79] = [
                          _createTextVNode("每轮重建", -1)
                        ]))]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }, 8, ["modelValue"]),
                  _createElementVNode("div", _hoisted_91, [
                    _createElementVNode("div", null, [
                      _cache[80] || (_cache[80] = _createElementVNode("div", { class: "ar-config__danger-title" }, "重建画像", -1)),
                      _createElementVNode("div", _hoisted_92, "清除“" + _toDisplayString(selectedIdentity.value?.username || '未选择') + "”的画像与当前榜单，并立即按现有播放记录重新生成；确认记忆、人工标签和归档继续保留。", 1)
                    ]),
                    _createVNode(_component_VBtn, {
                      color: "warning",
                      variant: "tonal",
                      size: "small",
                      "prepend-icon": "mdi-account-sync-outline",
                      loading: clearProfileLoading.value,
                      disabled: !form.enabled || !selectedProfileId.value,
                      onClick: requestClearProfile
                    }, {
                      default: _withCtx(() => [...(_cache[81] || (_cache[81] = [
                        _createTextVNode("重建画像", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading", "disabled"])
                  ])
                ])
              ], 512), [
                [_vShow, activeMain.value === 'profile' && activeProfile.value === 'playback']
              ]),
              _withDirectives(_createElementVNode("div", _hoisted_93, [
                _createElementVNode("div", _hoisted_94, [
                  _createVNode(_component_VIcon, {
                    icon: "mdi-account-voice",
                    size: "19",
                    color: "primary"
                  }),
                  _cache[83] || (_cache[83] = _createElementVNode("span", null, "Agent设定", -1)),
                  _createVNode(_component_VMenu, {
                    location: "bottom start",
                    "max-width": "360"
                  }, {
                    activator: _withCtx(({ props: helpProps }) => [
                      _createVNode(_component_VBtn, _mergeProps(helpProps, {
                        icon: "mdi-help-circle-outline",
                        variant: "text",
                        size: "x-small",
                        title: "Agent设定说明",
                        "aria-label": "Agent设定说明",
                        class: "ar-config__help-btn"
                      }), null, 16)
                    ]),
                    default: _withCtx(() => [
                      _createVNode(_component_VCard, null, {
                        default: _withCtx(() => [
                          _createVNode(_component_VCardText, { class: "text-body-2" }, {
                            default: _withCtx(() => [...(_cache[82] || (_cache[82] = [
                              _createTextVNode("名称和语气只影响页面、通知与回复的用户可见表达，不改变 Agent 的内部角色、权限、事实证据或存储标识。", -1)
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
                _createElementVNode("section", _hoisted_95, [
                  _createElementVNode("div", _hoisted_96, [
                    _createVNode(_component_VIcon, {
                      icon: "mdi-card-account-details-outline",
                      size: "17",
                      class: "ar-config__group-icon"
                    }),
                    _cache[84] || (_cache[84] = _createElementVNode("span", null, "角色与语气", -1))
                  ]),
                  _createVNode(_component_VRow, { class: "ar-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "ar-form-cell ar-form-cell--6"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: form.agent_display_name,
                            "onUpdate:modelValue": _cache[20] || (_cache[20] = $event => ((form.agent_display_name) = $event)),
                            label: "显示名称",
                            maxlength: "64",
                            counter: "",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "auto",
                            "prepend-inner-icon": "mdi-account-voice"
                          }, null, 8, ["modelValue"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "ar-form-cell ar-form-cell--6"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VSelect, {
                            modelValue: form.persona_preset,
                            "onUpdate:modelValue": _cache[21] || (_cache[21] = $event => ((form.persona_preset) = $event)),
                            items: personaPresetOptions,
                            "item-title": "title",
                            "item-value": "value",
                            label: "人设预设",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _createElementVNode("div", _hoisted_97, _toDisplayString(selectedPersonaPreset.value.hint), 1),
                  (form.persona_preset === 'custom')
                    ? (_openBlock(), _createElementBlock("div", _hoisted_98, [
                        _createVNode(_component_VTextarea, {
                          modelValue: form.persona_prompt,
                          "onUpdate:modelValue": _cache[22] || (_cache[22] = $event => ((form.persona_prompt) = $event)),
                          label: "自定义语气",
                          rows: "6",
                          maxlength: "4000",
                          counter: "",
                          density: "compact",
                          variant: "outlined",
                          "hide-details": "auto"
                        }, null, 8, ["modelValue"]),
                        _cache[85] || (_cache[85] = _createElementVNode("div", { class: "ar-config__hint mt-2" }, "只描述说话方式、称呼和表达节奏；不要写入权限、工具、事实或确认规则。", -1))
                      ]))
                    : _createCommentVNode("", true)
                ]),
                _createElementVNode("section", _hoisted_99, [
                  _createElementVNode("div", _hoisted_100, [
                    _createVNode(_component_VIcon, {
                      icon: "mdi-chat-processing-outline",
                      size: "17",
                      class: "ar-config__group-icon"
                    }),
                    _cache[86] || (_cache[86] = _createElementVNode("span", null, "交互模式", -1))
                  ]),
                  _createVNode(_component_VBtnToggle, {
                    modelValue: form.interaction_mode,
                    "onUpdate:modelValue": _cache[23] || (_cache[23] = $event => ((form.interaction_mode) = $event)),
                    color: "primary",
                    variant: "text",
                    mandatory: "",
                    class: "ar-config__mode-toggle"
                  }, {
                    default: _withCtx(() => [
                      (_openBlock(), _createElementBlock(_Fragment, null, _renderList(interactionModeOptions, (item) => {
                        return _createVNode(_component_VBtn, {
                          key: item.value,
                          value: item.value,
                          "prepend-icon": item.icon,
                          variant: "text",
                          class: "ar-config__mode-btn"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(item.title), 1)
                          ]),
                          _: 2
                        }, 1032, ["value", "prepend-icon"])
                      }), 64))
                    ]),
                    _: 1
                  }, 8, ["modelValue"]),
                  _createElementVNode("div", _hoisted_101, _toDisplayString(selectedInteractionMode.value.hint), 1)
                ])
              ], 512), [
                [_vShow, activeMain.value === 'agent']
              ]),
              _withDirectives(_createElementVNode("div", _hoisted_102, [
                (activeAdvanced.value === 'runtime')
                  ? (_openBlock(), _createElementBlock("section", _hoisted_103, [
                      _createElementVNode("div", _hoisted_104, [
                        _createVNode(_component_VIcon, {
                          icon: "mdi-cog-outline",
                          size: "17",
                          class: "ar-config__group-icon"
                        }),
                        _cache[88] || (_cache[88] = _createElementVNode("span", null, "运行参数", -1)),
                        _createVNode(_component_VMenu, {
                          location: "bottom start",
                          "max-width": "360"
                        }, {
                          activator: _withCtx(({ props: helpProps }) => [
                            _createVNode(_component_VBtn, _mergeProps(helpProps, {
                              icon: "mdi-help-circle-outline",
                              variant: "text",
                              size: "x-small",
                              title: "运行参数说明",
                              "aria-label": "运行参数说明",
                              class: "ar-config__help-btn"
                            }), null, 16)
                          ]),
                          default: _withCtx(() => [
                            _createVNode(_component_VCard, null, {
                              default: _withCtx(() => [
                                _createVNode(_component_VCardText, { class: "text-body-2" }, {
                                  default: _withCtx(() => [...(_cache[87] || (_cache[87] = [
                                    _createTextVNode("冻结候选目标可设为 10-15 条；达到目标即停止识别，来源耗尽后至少 10 条才进入 Agent 初赛。", -1)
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
                      _createVNode(_component_VRow, { class: "ar-form-grid" }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VCol, {
                            cols: "12",
                            md: "6",
                            class: "ar-form-cell ar-form-cell--6"
                          }, {
                            default: _withCtx(() => [
                              _createVNode(_component_VTextField, {
                                modelValue: form.candidate_pool_size,
                                "onUpdate:modelValue": _cache[24] || (_cache[24] = $event => ((form.candidate_pool_size) = $event)),
                                modelModifiers: { number: true },
                                type: "number",
                                min: "10",
                                max: "15",
                                label: "冻结候选目标",
                                suffix: "条",
                                density: "compact",
                                variant: "outlined",
                                "hide-details": ""
                              }, null, 8, ["modelValue"])
                            ]),
                            _: 1
                          }),
                          _createVNode(_component_VCol, {
                            cols: "12",
                            md: "6",
                            class: "ar-form-cell ar-form-cell--6"
                          }, {
                            default: _withCtx(() => [
                              _createVNode(_component_VTextField, {
                                modelValue: form.history_limit,
                                "onUpdate:modelValue": _cache[25] || (_cache[25] = $event => ((form.history_limit) = $event)),
                                modelModifiers: { number: true },
                                type: "number",
                                min: "1",
                                max: "200",
                                label: "历史上限",
                                suffix: "条",
                                density: "compact",
                                variant: "outlined",
                                "hide-details": ""
                              }, null, 8, ["modelValue"])
                            ]),
                            _: 1
                          })
                        ]),
                        _: 1
                      })
                    ]))
                  : (activeAdvanced.value === 'data')
                    ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
                        _createElementVNode("section", _hoisted_105, [
                          _createElementVNode("div", _hoisted_106, [
                            _createVNode(_component_VIcon, {
                              icon: "mdi-database-outline",
                              size: "17",
                              class: "ar-config__group-icon"
                            }),
                            _cache[90] || (_cache[90] = _createElementVNode("span", null, "数据保留", -1)),
                            _createVNode(_component_VMenu, {
                              location: "bottom start",
                              "max-width": "360"
                            }, {
                              activator: _withCtx(({ props: helpProps }) => [
                                _createVNode(_component_VBtn, _mergeProps(helpProps, {
                                  icon: "mdi-help-circle-outline",
                                  variant: "text",
                                  size: "x-small",
                                  title: "数据保留说明",
                                  "aria-label": "数据保留说明",
                                  class: "ar-config__help-btn"
                                }), null, 16)
                              ]),
                              default: _withCtx(() => [
                                _createVNode(_component_VCard, null, {
                                  default: _withCtx(() => [
                                    _createVNode(_component_VCardText, { class: "text-body-2" }, {
                                      default: _withCtx(() => [...(_cache[89] || (_cache[89] = [
                                        _createTextVNode("保留上限随“保存配置”生效，已有数据会在运行时按前缀安全裁剪。", -1)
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
                          _createElementVNode("div", _hoisted_107, [
                            (_openBlock(), _createElementBlock(_Fragment, null, _renderList(retentionDefinitions, (item) => {
                              return _createElementVNode("div", {
                                key: item.key,
                                class: "ar-config__retention-item"
                              }, [
                                _createVNode(_component_VTextField, {
                                  modelValue: form[item.key],
                                  "onUpdate:modelValue": $event => ((form[item.key]) = $event),
                                  modelModifiers: { number: true },
                                  label: item.title,
                                  suffix: "条",
                                  type: "number",
                                  min: "1",
                                  max: item.max,
                                  density: "compact",
                                  variant: "outlined",
                                  "hide-details": ""
                                }, null, 8, ["modelValue", "onUpdate:modelValue", "label", "max"]),
                                _createElementVNode("div", _hoisted_108, _toDisplayString(item.hint), 1)
                              ])
                            }), 64))
                          ])
                        ]),
                        _createElementVNode("div", _hoisted_109, [
                          _cache[92] || (_cache[92] = _createElementVNode("span", null, "数据操作", -1)),
                          _createVNode(_component_VMenu, {
                            location: "bottom start",
                            "max-width": "360"
                          }, {
                            activator: _withCtx(({ props: helpProps }) => [
                              _createVNode(_component_VBtn, _mergeProps(helpProps, {
                                icon: "mdi-help-circle-outline",
                                variant: "text",
                                size: "x-small",
                                title: "数据操作说明",
                                "aria-label": "数据操作说明",
                                class: "ar-config__help-btn"
                              }), null, 16)
                            ]),
                            default: _withCtx(() => [
                              _createVNode(_component_VCard, null, {
                                default: _withCtx(() => [
                                  _createVNode(_component_VCardText, { class: "text-body-2" }, {
                                    default: _withCtx(() => [...(_cache[91] || (_cache[91] = [
                                      _createTextVNode("两类重置都不会删除 MoviePilot 订阅、订阅任务或媒体库文件。", -1)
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
                        _createElementVNode("div", _hoisted_110, [
                          _createElementVNode("div", _hoisted_111, [
                            _createElementVNode("div", _hoisted_112, [
                              _createVNode(_component_VIcon, {
                                icon: "mdi-download-outline",
                                size: "18"
                              })
                            ]),
                            _cache[94] || (_cache[94] = _createElementVNode("div", null, [
                              _createElementVNode("strong", null, "导出脱敏数据"),
                              _createElementVNode("small", null, "画像、反馈、记忆、分析、对话和归因")
                            ], -1)),
                            _createVNode(_component_VBtn, {
                              variant: "tonal",
                              size: "small",
                              color: "info",
                              "prepend-icon": "mdi-download-outline",
                              loading: dataActionLoading.value === 'export',
                              disabled: !selectedProfileId.value,
                              onClick: exportProfileData
                            }, {
                              default: _withCtx(() => [...(_cache[93] || (_cache[93] = [
                                _createTextVNode("导出", -1)
                              ]))]),
                              _: 1
                            }, 8, ["loading", "disabled"])
                          ]),
                          _createElementVNode("div", _hoisted_113, [
                            _createElementVNode("div", _hoisted_114, [
                              _createVNode(_component_VIcon, {
                                icon: "mdi-brain",
                                size: "18"
                              })
                            ]),
                            _cache[96] || (_cache[96] = _createElementVNode("div", null, [
                              _createElementVNode("strong", null, "重置交互学习"),
                              _createElementVNode("small", null, "清除反馈学习、确认记忆、待办、对话与归因")
                            ], -1)),
                            _createVNode(_component_VBtn, {
                              variant: "tonal",
                              size: "small",
                              color: "warning",
                              "prepend-icon": "mdi-backup-restore",
                              disabled: !selectedProfileId.value,
                              onClick: _cache[26] || (_cache[26] = $event => (learningResetDialog.value = true))
                            }, {
                              default: _withCtx(() => [...(_cache[95] || (_cache[95] = [
                                _createTextVNode("重置", -1)
                              ]))]),
                              _: 1
                            }, 8, ["disabled"])
                          ]),
                          _createElementVNode("div", _hoisted_115, [
                            _createElementVNode("div", _hoisted_116, [
                              _createVNode(_component_VIcon, {
                                icon: "mdi-delete-alert-outline",
                                size: "18"
                              })
                            ]),
                            _cache[98] || (_cache[98] = _createElementVNode("div", null, [
                              _createElementVNode("strong", null, "清空全部数据"),
                              _createElementVNode("small", null, "删除当前画像下全部 AgentRank 自有数据并重新初始化")
                            ], -1)),
                            _createVNode(_component_VBtn, {
                              variant: "tonal",
                              size: "small",
                              color: "error",
                              "prepend-icon": "mdi-delete-alert-outline",
                              disabled: !selectedProfileId.value,
                              onClick: openFullReset
                            }, {
                              default: _withCtx(() => [...(_cache[97] || (_cache[97] = [
                                _createTextVNode("清空", -1)
                              ]))]),
                              _: 1
                            }, 8, ["disabled"])
                          ])
                        ])
                      ], 64))
                    : (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
                        _cache[102] || (_cache[102] = _createElementVNode("div", { class: "ar-config__section-title" }, "提示设置", -1)),
                        _createElementVNode("div", _hoisted_117, [
                          (_openBlock(), _createElementBlock(_Fragment, null, _renderList(promptDefinitions, (definition) => {
                            return _createElementVNode("div", {
                              key: definition.key,
                              class: "ar-config__prompt-row"
                            }, [
                              _createElementVNode("div", _hoisted_118, [
                                _createVNode(_component_VIcon, {
                                  icon: definition.icon,
                                  size: "18"
                                }, null, 8, ["icon"])
                              ]),
                              _createElementVNode("div", _hoisted_119, [
                                _createElementVNode("div", _hoisted_120, _toDisplayString(definition.title), 1),
                                _createElementVNode("div", _hoisted_121, _toDisplayString(definition.purpose), 1),
                                _createElementVNode("div", _hoisted_122, _toDisplayString(promptSummary(definition.key)), 1)
                              ]),
                              _createVNode(_component_VBtn, {
                                variant: "tonal",
                                color: "primary",
                                size: "small",
                                "prepend-icon": "mdi-pencil-outline",
                                onClick: $event => (openPromptEditor(definition))
                              }, {
                                default: _withCtx(() => [...(_cache[99] || (_cache[99] = [
                                  _createTextVNode("编辑", -1)
                                ]))]),
                                _: 1
                              }, 8, ["onClick"])
                            ])
                          }), 64))
                        ]),
                        _createVNode(_component_VExpansionPanels, {
                          variant: "accordion",
                          class: "mt-3 ar-config__fixed-rules"
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VExpansionPanel, null, {
                              default: _withCtx(() => [
                                _createVNode(_component_VExpansionPanelTitle, null, {
                                  default: _withCtx(() => [
                                    _createVNode(_component_VIcon, {
                                      icon: "mdi-shield-lock-outline",
                                      size: "18",
                                      class: "me-2 ar-config__group-icon"
                                    }),
                                    _cache[100] || (_cache[100] = _createTextVNode(" 固定安全规则（只读） ", -1))
                                  ]),
                                  _: 1
                                }),
                                _createVNode(_component_VExpansionPanelText, null, {
                                  default: _withCtx(() => [...(_cache[101] || (_cache[101] = [
                                    _createElementVNode("ul", { class: "ar-config__rule-list" }, [
                                      _createElementVNode("li", null, "Agent 只能读取本轮受限工具数据，不能订阅、写数据、改配置或调用消息与文件能力。"),
                                      _createElementVNode("li", null, "已删除标签进入归档，画像和排序不得恢复、引用或换用近义标签规避。"),
                                      _createElementVNode("li", null, "观看动机只能作为软排序信号；不得推断人格、焦虑、孤独、疾病或创伤，也不得输出心理诊断。"),
                                      _createElementVNode("li", null, "画像与榜单必须返回插件规定的 JSON Schema，额外字段和非法候选会被拒绝。"),
                                      _createElementVNode("li", null, "推荐理由和简介必须各自总结为三十字内的完整短句，禁止按字符截断。"),
                                      _createElementVNode("li", null, "成功生成的最终榜单固定保存五条；排序校验未满时只从冻结候选池安全补位。")
                                    ], -1)
                                  ]))]),
                                  _: 1
                                })
                              ]),
                              _: 1
                            })
                          ]),
                          _: 1
                        })
                      ], 64))
              ], 512), [
                [_vShow, activeMain.value === 'advanced']
              ])
            ], 2)
          ])
        ]),
        _createVNode(_component_VDivider),
        _createVNode(_component_VCardActions, { class: "ar-config__actions" }, {
          default: _withCtx(() => [
            (loading.value)
              ? (_openBlock(), _createBlock(_component_VProgressCircular, {
                  key: 0,
                  indeterminate: "",
                  size: "20",
                  width: "2",
                  color: "primary"
                }))
              : _createCommentVNode("", true),
            _createVNode(_component_VSpacer),
            _createVNode(_component_VBtn, {
              variant: "text",
              onClick: _cache[27] || (_cache[27] = $event => (emit('close')))
            }, {
              default: _withCtx(() => [...(_cache[103] || (_cache[103] = [
                _createTextVNode("取消", -1)
              ]))]),
              _: 1
            }),
            _createVNode(_component_VBtn, {
              color: "primary",
              variant: "flat",
              "prepend-icon": "mdi-content-save-outline",
              onClick: saveConfig
            }, {
              default: _withCtx(() => [...(_cache[104] || (_cache[104] = [
                _createTextVNode("保存配置", -1)
              ]))]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }),
    _createVNode(_component_VDialog, {
      modelValue: promptEditor.open,
      "onUpdate:modelValue": _cache[29] || (_cache[29] = $event => ((promptEditor.open) = $event)),
      width: "min(720px, calc(100vw - 24px))",
      persistent: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, { class: "ar-config__prompt-dialog" }, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, null, {
              prepend: _withCtx(() => [
                _createVNode(_component_VAvatar, {
                  color: "primary",
                  variant: "tonal",
                  size: "40",
                  rounded: "lg"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_VIcon, {
                      icon: activePromptDefinition.value.icon,
                      size: "21"
                    }, null, 8, ["icon"])
                  ]),
                  _: 1
                })
              ]),
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭提示词编辑器",
                  onClick: cancelPromptEditor
                })
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, null, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(activePromptDefinition.value.title), 1)
                  ]),
                  _: 1
                }),
                _createVNode(_component_VCardSubtitle, { class: "ar-config__prompt-dialog-subtitle" }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(activePromptDefinition.value.purpose), 1)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardText, { class: "ar-config__prompt-dialog-body" }, {
              default: _withCtx(() => [
                _createVNode(_component_VTextarea, {
                  density: "compact",
                  modelValue: promptEditor.draft,
                  "onUpdate:modelValue": _cache[28] || (_cache[28] = $event => ((promptEditor.draft) = $event)),
                  label: "提示词内容",
                  variant: "outlined",
                  rows: "12",
                  counter: "4000",
                  maxlength: "4000",
                  "auto-grow": "",
                  "hide-details": "auto"
                }, null, 8, ["modelValue"]),
                _cache[105] || (_cache[105] = _createElementVNode("div", { class: "ar-config__prompt-dialog-hint" }, "应用后只更新当前表单，点击配置页“保存配置”后才会持久化。", -1))
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, null, {
              default: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  variant: "text",
                  "prepend-icon": "mdi-restore",
                  onClick: restorePromptEditor
                }, {
                  default: _withCtx(() => [...(_cache[106] || (_cache[106] = [
                    _createTextVNode("恢复默认", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  onClick: cancelPromptEditor
                }, {
                  default: _withCtx(() => [...(_cache[107] || (_cache[107] = [
                    _createTextVNode("取消", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_VBtn, {
                  color: "primary",
                  variant: "flat",
                  disabled: !promptEditor.draft.trim() || promptEditor.draft.length > 4000,
                  onClick: applyPromptEditor
                }, {
                  default: _withCtx(() => [...(_cache[108] || (_cache[108] = [
                    _createTextVNode("应用", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"])
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_VDialog, {
      modelValue: clearProfileDialog.value,
      "onUpdate:modelValue": _cache[30] || (_cache[30] = $event => ((clearProfileDialog).value = $event)),
      "max-width": "480",
      persistent: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, null, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, null, {
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭确认框",
                  disabled: clearProfileLoading.value,
                  onClick: cancelClearProfile
                }, null, 8, ["disabled"])
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, null, {
                  default: _withCtx(() => [...(_cache[109] || (_cache[109] = [
                    _createTextVNode("重建用户画像？", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardText, null, {
              default: _withCtx(() => [
                _createTextVNode(" 将清除“" + _toDisplayString(selectedIdentity.value?.username || selectedProfileId.value) + "”的画像与当前榜单，并立即重新生成。确认记忆、人工标签、忽略归档、MoviePilot 订阅和媒体库不会被删除。 ", 1)
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, null, {
              default: _withCtx(() => [
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  disabled: clearProfileLoading.value,
                  onClick: cancelClearProfile
                }, {
                  default: _withCtx(() => [...(_cache[110] || (_cache[110] = [
                    _createTextVNode("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode(_component_VBtn, {
                  color: "warning",
                  variant: "flat",
                  loading: clearProfileLoading.value,
                  onClick: confirmClearProfile
                }, {
                  default: _withCtx(() => [...(_cache[111] || (_cache[111] = [
                    _createTextVNode("确认重建", -1)
                  ]))]),
                  _: 1
                }, 8, ["loading"])
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_VDialog, {
      modelValue: learningResetDialog.value,
      "onUpdate:modelValue": _cache[33] || (_cache[33] = $event => ((learningResetDialog).value = $event)),
      "max-width": "520",
      persistent: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, null, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, null, {
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭确认框",
                  disabled: dataActionLoading.value === 'learning',
                  onClick: _cache[31] || (_cache[31] = $event => (learningResetDialog.value = false))
                }, null, 8, ["disabled"])
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, null, {
                  default: _withCtx(() => [...(_cache[112] || (_cache[112] = [
                    _createTextVNode("重置交互学习？", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardText, null, {
              default: _withCtx(() => [
                _createTextVNode(" 将清除“" + _toDisplayString(selectedIdentity.value?.username || selectedProfileId.value) + "”的反馈学习、已确认记忆、待处理项、CinePilot Agent 对话和结果归因。当前画像、榜单、忽略归档、人工标签与播放记录会保留。 ", 1)
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, null, {
              default: _withCtx(() => [
                _createVNode(_component_VSpacer),
                _createVNode(_component_VBtn, {
                  variant: "text",
                  disabled: dataActionLoading.value === 'learning',
                  onClick: _cache[32] || (_cache[32] = $event => (learningResetDialog.value = false))
                }, {
                  default: _withCtx(() => [...(_cache[113] || (_cache[113] = [
                    _createTextVNode("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode(_component_VBtn, {
                  color: "warning",
                  variant: "flat",
                  loading: dataActionLoading.value === 'learning',
                  onClick: confirmLearningReset
                }, {
                  default: _withCtx(() => [...(_cache[114] || (_cache[114] = [
                    _createTextVNode("确认重置学习", -1)
                  ]))]),
                  _: 1
                }, 8, ["loading"])
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_VDialog, {
      modelValue: fullResetDialog.value,
      "onUpdate:modelValue": _cache[35] || (_cache[35] = $event => ((fullResetDialog).value = $event)),
      "max-width": "540",
      persistent: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_VCard, null, {
          default: _withCtx(() => [
            _createVNode(_component_VCardItem, null, {
              append: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  icon: "mdi-close",
                  variant: "text",
                  size: "small",
                  "aria-label": "关闭确认框",
                  disabled: Boolean(dataActionLoading.value),
                  onClick: closeFullReset
                }, null, 8, ["disabled"])
              ]),
              default: _withCtx(() => [
                _createVNode(_component_VCardTitle, null, {
                  default: _withCtx(() => [...(_cache[115] || (_cache[115] = [
                    _createTextVNode("清空 AgentRank 全部数据", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_VDivider),
            (fullResetStage.value === 'prepare')
              ? (_openBlock(), _createBlock(_component_VCardText, { key: 0 }, {
                  default: _withCtx(() => [...(_cache[116] || (_cache[116] = [
                    _createTextVNode(" 第一步将为当前 MoviePilot 用户签发一次性短时确认令牌。继续后仍需输入确认词，期间不会删除任何数据。 ", -1)
                  ]))]),
                  _: 1
                }))
              : (_openBlock(), _createBlock(_component_VCardText, { key: 1 }, {
                  default: _withCtx(() => [
                    _createVNode(_component_VAlert, {
                      type: "error",
                      variant: "tonal",
                      density: "compact",
                      class: "mb-4"
                    }, {
                      default: _withCtx(() => [
                        _createTextVNode(" 此操作会删除“" + _toDisplayString(selectedIdentity.value?.username || selectedProfileId.value) + "”下的画像、榜单、归档、反馈、记忆、分析、对话、归因和运行历史，且无法撤销。 ", 1)
                      ]),
                      _: 1
                    }),
                    _createVNode(_component_VTextField, {
                      modelValue: fullResetPhrase.value,
                      "onUpdate:modelValue": _cache[34] || (_cache[34] = $event => ((fullResetPhrase).value = $event)),
                      label: "输入“清空全部数据”确认",
                      density: "compact",
                      variant: "outlined",
                      autocomplete: "off",
                      "hide-details": ""
                    }, null, 8, ["modelValue"]),
                    _createElementVNode("div", _hoisted_123, "确认令牌有效至 " + _toDisplayString(formatDateTime(fullResetConfirmation.value?.expires_at)) + "，且仅限当前登录用户使用。", 1)
                  ]),
                  _: 1
                })),
            _createVNode(_component_VDivider),
            _createVNode(_component_VCardActions, null, {
              default: _withCtx(() => [
                _createVNode(_component_VBtn, {
                  variant: "text",
                  disabled: Boolean(dataActionLoading.value),
                  onClick: closeFullReset
                }, {
                  default: _withCtx(() => [...(_cache[117] || (_cache[117] = [
                    _createTextVNode("取消", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode(_component_VSpacer),
                (fullResetStage.value === 'prepare')
                  ? (_openBlock(), _createBlock(_component_VBtn, {
                      key: 0,
                      color: "error",
                      variant: "tonal",
                      loading: dataActionLoading.value === 'full-prepare',
                      onClick: prepareFullReset
                    }, {
                      default: _withCtx(() => [...(_cache[118] || (_cache[118] = [
                        _createTextVNode("继续", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading"]))
                  : (_openBlock(), _createBlock(_component_VBtn, {
                      key: 1,
                      color: "error",
                      variant: "flat",
                      loading: dataActionLoading.value === 'full-reset',
                      disabled: fullResetPhrase.value !== '清空全部数据',
                      onClick: confirmFullReset
                    }, {
                      default: _withCtx(() => [...(_cache[119] || (_cache[119] = [
                        _createTextVNode("确认清空", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading", "disabled"]))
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
      modelValue: actionFeedback.show,
      "onUpdate:modelValue": _cache[36] || (_cache[36] = $event => ((actionFeedback.show) = $event)),
      color: actionFeedback.color
    }, {
      default: _withCtx(() => [
        _createTextVNode(_toDisplayString(actionFeedback.message), 1)
      ]),
      _: 1
    }, 8, ["modelValue", "color"])
  ], 512))
}
}

};
const Component = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-f87053d2"]]);

const _sfc_main = createHostEntry(Component, { closeContainer: false });

export { _sfc_main as default };
