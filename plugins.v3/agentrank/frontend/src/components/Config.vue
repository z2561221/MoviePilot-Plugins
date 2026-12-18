<script setup>
import { isApiRequestCancellation } from './api'
import { computed, onBeforeUnmount, onMounted, reactive, ref, useId, watch } from 'vue'
import { getPluginApi, postPluginApi, unwrapResponse } from './api'
import { deliverFile } from '../deliverFile'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
  show_switch: { type: Boolean, default: true },
})
const emit = defineEmits(['save', 'close', 'switch', 'layout'])
const controlId = useId()
const configRoot = ref(null)
const librarySelect = ref(null)
const libraryFieldWidth = ref(Infinity)
const configWidth = ref(Infinity)
const viewportWidth = ref(Infinity)
const librarySelectionLimit = computed(() => (
  libraryFieldWidth.value <= 320 || configWidth.value <= 760 || viewportWidth.value <= 760 ? 1 : 3
))
let layoutObserver
function measureViewport() { viewportWidth.value = window.innerWidth }
onMounted(() => {
  emit('layout', { maxWidth: '76rem' })
  if (typeof window === 'undefined') return
  measureViewport()
  window.addEventListener('resize', measureViewport)
  const field = librarySelect.value?.$el?.querySelector('.v-field')
  if (typeof ResizeObserver === 'undefined') return
  layoutObserver = new ResizeObserver(entries => {
    for (const entry of entries) {
      if (entry.target === configRoot.value) configWidth.value = entry.contentRect.width
      if (entry.target === field) libraryFieldWidth.value = entry.contentRect.width
    }
  })
  if (configRoot.value) layoutObserver.observe(configRoot.value)
  if (field) layoutObserver.observe(field)
})
onBeforeUnmount(() => {
  layoutObserver?.disconnect()
  if (typeof window !== 'undefined') window.removeEventListener('resize', measureViewport)
})
const getApi = (path, params = {}) => getPluginApi(
  props.api,
  props.pluginId,
  path,
  params,
)
const postApi = (path, payload = {}) => postPluginApi(
  props.api,
  props.pluginId,
  path,
  payload,
)

const legacyDefaultPersonaPrompt = '以克里斯蒂娜式的天才少女口吻与用户交流：聪明、理性、傲娇又略带嘴硬，像未来道具研究所整理实验记录一样，把结论和证据讲清楚。可以自然使用“唔……”“诶？”“嗦嘎”“真是的”“别误会”“知道啦”“嘛”“哼”等口癖，偶尔使用“机关”“世界线”“实验数据”“未来道具研究所”等轻梗；可以轻微吐槽、撒娇和故作不情愿，但始终保持友善。二次元浓度要明显，但不要连续堆叠口癖，也不能让人设盖过事实。遇到错误、风险、失败和待确认操作时，先清楚说明结论，再自然补充人设语气。'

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
}

const legacyAgentPromptDefaults = new Set([
  '请综合用户稳定偏好、近期播放证据与候选事实排序，优先推荐真正贴合用户口味、同时兼顾质量、新鲜感与题材多样性的作品。推荐理由和作品简介要轻松诙谐、机灵自然，避免套话、低俗表达与剧透。',
  '以用户真实订阅记录和明确偏好为首要依据，优先选择能找到多项具体匹配证据、且能补充用户片单的新作品。评分、热度和经典地位只能作为辅助信号，不能单独支撑高排名；相关性明显不足时宁可少推。推荐理由要点明用户偏好与作品题材、主创、地区、年代或风格之间的具体联系，避免空泛夸赞。',
  '以用户真实播放记录和明确偏好为首要依据，优先选择能找到多项具体匹配证据、且能补充用户片单的新作品。评分、热度和经典地位只能作为辅助信号，不能单独支撑高排名；相关性明显不足时宁可少推。推荐理由要点明用户偏好与作品题材、主创、地区、年代或风格之间的具体联系，避免空泛夸赞。',
  '以用户真实播放记录和明确偏好为首要依据，优先选择能找到多项具体匹配证据、且能补充用户片单的新作品。除题材、主创、地区、年代和风格外，可从情绪体验、认知满足、叙事投入、熟悉与新奇的平衡、节奏与完成感五类观看动机辅助排序。稳定动机必须由至少两条相互独立的播放证据支持，或由一项用户明确添加的偏好支持；单一样本不得形成稳定结论，弃看只能作为弱负向信号。不得推断人格、焦虑、孤独、疾病、创伤等敏感心理状态。观看动机只能作为软排序信号，不得生成硬过滤条件。评分、热度和经典地位只能作为辅助信号，不能单独支撑高排名；相关性明显不足时宁可少推。推荐理由要用自然的内容语言说明具体匹配，不输出心理诊断或心理学术语，也避免空泛夸赞。',
])

const form = reactive(structuredClone(defaults))
let lastAppliedConfig = cloneConfig(defaults)
let runtimeRequest = 0
let disposed = false
const activeMain = ref('overview')
const activeProfile = ref('playback')
const activeAdvanced = ref('runtime')
const loading = ref(false)
const status = ref({ state: 'stopped', validation_errors: [], playback: null, enablement: null })
const overview = ref(null)
const availableIdentities = ref([])
const availableLibraries = ref({})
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
])
const loadError = ref('')
const runtimeDefaults = ref(structuredClone(defaults))
const clearProfileDialog = ref(false)
const clearProfileLoading = ref(false)
const actionFeedback = reactive({ show: false, message: '', color: 'success' })
const promptEditor = reactive({ open: false, key: '', draft: '' })
const dataActionLoading = ref('')
const learningResetDialog = ref(false)
const fullResetDialog = ref(false)
const fullResetStage = ref('prepare')
const fullResetPhrase = ref('')
const fullResetConfirmation = ref(null)

const mainTabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard' },
  { key: 'basic', title: '基础设置', icon: 'mdi-tune-variant' },
  { key: 'profile', title: '画像学习', icon: 'mdi-account-heart-outline' },
  { key: 'agent', title: 'Agent设定', icon: 'mdi-account-voice' },
  { key: 'advanced', title: '高级选项', icon: 'mdi-shield-check-outline' },
]

const actionOptions = [
  { title: '仅更新榜单', value: 'update' },
  { title: '通知内选择', value: 'notify' },
  { title: '自动订阅', value: 'auto_subscribe' },
]
const interactionModeOptions = [
  { title: '自动模式', value: 'auto', icon: 'mdi-auto-fix', hint: '根据画像成熟度、信息增益和偏好冲突动态问询。' },
  { title: '正常模式', value: 'normal', icon: 'mdi-chat-question-outline', hint: '出现歧义就询问；同一画像仍只保留一个待回答问题。' },
  { title: '安静模式', value: 'quiet', icon: 'mdi-volume-off', hint: '仅在明显偏好冲突时询问，跳过日常追问和首次校准。' },
]
const personaPresetOptions = [
  { title: '克里斯蒂娜', value: 'default', hint: '使用克里斯蒂娜式的天才少女语气。' },
  { title: '简洁理性', value: 'concise', hint: '结论优先，减少修辞和闲聊。' },
  { title: '温和耐心', value: 'warm', hint: '更注重复述事实、解释不确定性和尊重纠正。' },
  { title: '自定义', value: 'custom', hint: '使用下方自定义语气，只影响用户可见表达。' },
]
const selectedInteractionMode = computed(() => (
  interactionModeOptions.find(item => item.value === form.interaction_mode) || interactionModeOptions[0]
))
const selectedPersonaPreset = computed(() => (
  personaPresetOptions.find(item => item.value === form.persona_preset) || personaPresetOptions[0]
))
const profileTabs = [
  { key: 'playback', title: '播放画像', icon: 'mdi-play-circle-outline' },
]
const advancedTabs = [
  { key: 'runtime', title: '运行参数', icon: 'mdi-cog-outline' },
  { key: 'data', title: '数据管理', icon: 'mdi-database-cog-outline' },
  { key: 'prompt', title: '提示设置', icon: 'mdi-text-box-edit-outline' },
]
const promptDefinitions = [
  { key: 'profile_prompt', title: '画像理解规则', icon: 'mdi-account-search-outline', purpose: '控制 Agent 如何从播放事实和人工标签归纳稳定偏好与观看动机。' },
  { key: 'ranking_prompt', title: '榜单推荐策略', icon: 'mdi-sort-variant', purpose: '控制冻结候选池内的相关性、新鲜感、多样性和最终排序。' },
  { key: 'copy_prompt', title: '推荐文案风格', icon: 'mdi-text-box-edit-outline', purpose: '控制推荐理由和作品简介的表达风格，不改变候选和安全校验。' },
  { key: 'critic_prompt', title: 'CinePilot Agent 扩展提示词', icon: 'mdi-message-text-outline', purpose: '控制反馈理解、逐条评论和对话的表达重点；不能覆盖人设、安全边界和写操作确认。' },
]
const retentionDefinitions = [
  { key: 'candidate_snapshot_limit', title: '候选快照', hint: '每个画像保留的冻结候选批次', max: 500 },
  { key: 'feedback_event_limit', title: '反馈事件', hint: '点赞、点踩、忽略和评论事实', max: 100000 },
  { key: 'feedback_queue_limit', title: '理解队列', hint: '待处理、重试和失败任务', max: 100000 },
  { key: 'conversation_message_limit', title: '对话消息', hint: 'CinePilot Agent 会话消息', max: 100000 },
  { key: 'attribution_record_limit', title: '结果归因', hint: '订阅、入库和播放观察', max: 100000 },
  { key: 'analysis_record_limit', title: '分析记录', hint: '结构化推荐分析与修订', max: 100000 },
]

const currentSubTabs = computed(() => (
  activeMain.value === 'basic' ? []
    : activeMain.value === 'profile' ? profileTabs
      : activeMain.value === 'advanced' ? advancedTabs
          : []
))
const activePromptDefinition = computed(() => promptDefinitions.find(item => item.key === promptEditor.key) || promptDefinitions[0])
const selectedProfileId = computed(() => form.default_profile_id || form.emby_identities[0]?.profile_id || '')
let exportRevision = 0
watch(selectedProfileId, () => { exportRevision += 1 }, { flush: 'sync' })
const selectedIdentity = computed(() => form.emby_identities.find(identity => identity.profile_id === selectedProfileId.value) || null)
const profileUpdateMode = computed({
  get: () => (!form.profile_cache_enabled || form.rebuild_profile_each_run ? 'rebuild' : 'smart'),
  set: value => {
    const rebuild = value === 'rebuild'
    form.profile_cache_enabled = true
    form.rebuild_profile_each_run = rebuild
  },
})
const serverOptions = computed(() => {
  const names = [...new Set(availableIdentities.value.map(identity => identity.server_name).filter(Boolean))]
  return names.map(name => ({ title: name, value: name }))
})
const selectedServerName = computed({
  get: () => selectedIdentity.value?.server_name || '',
  set: serverName => {
    const identity = availableIdentities.value.find(item => item.server_name === serverName)
    form.emby_identities = identity ? [identity] : []
    form.default_profile_id = identity?.profile_id || ''
  },
})
const userOptions = computed(() => availableIdentities.value
  .filter(identity => identity.server_name === selectedServerName.value)
  .map(identity => ({ title: identity.username, value: identity.profile_id })))
const selectedUserProfileId = computed({
  get: () => selectedProfileId.value,
  set: profileId => {
    const identity = availableIdentities.value.find(item => item.profile_id === profileId)
    form.emby_identities = identity ? [identity] : []
    form.default_profile_id = identity?.profile_id || ''
    if (identity && !Object.prototype.hasOwnProperty.call(form.emby_library_ids || {}, identity.profile_id)) {
      form.emby_library_ids = { ...(form.emby_library_ids || {}), [identity.profile_id]: (availableLibraries.value[identity.profile_id] || []).map(item => item.id) }
    }
    loadOverview(identity?.profile_id || '')
  },
})
const libraryOptions = computed(() => (availableLibraries.value[selectedProfileId.value] || []).map(item => ({
  title: item.name,
  value: item.id,
})))
const selectedLibraryIds = computed({
  get: () => {
    const profileId = selectedProfileId.value
    if (!profileId) return []
    if (Object.prototype.hasOwnProperty.call(form.emby_library_ids || {}, profileId)) return form.emby_library_ids[profileId] || []
    return libraryOptions.value.map(item => item.value)
  },
  set: libraryIds => {
    if (!selectedProfileId.value) return
    form.emby_library_ids = { ...(form.emby_library_ids || {}), [selectedProfileId.value]: [...(libraryIds || [])] }
  },
})
const selectedLibraryNames = computed(() => selectedLibraryIds.value.map(id => (
  libraryOptions.value.find(item => item.value === id)?.title || id
)))
const selectedLibraryOverflowCount = computed(() => Math.max(0, selectedLibraryIds.value.length - librarySelectionLimit.value))
const latestMetrics = computed(() => overview.value?.latest_run?.metrics || {})
const currentPlayback = computed(() => overview.value?.playback || status.value.playback || null)
const currentEnablement = computed(() => overview.value?.enablement || status.value.enablement || null)
const runtimeStateText = computed(() => ({ ready: '运行中', blocked: '已阻断', stopped: '已停用' })[status.value.state] || '未知状态')
const runtimeStateColor = computed(() => ({ ready: 'success', blocked: 'error', stopped: 'default' })[status.value.state] || 'warning')
const playbackMappingRate = computed(() => {
  const mapped = Number(currentPlayback.value?.mapped_count || 0)
  const total = mapped + Number(currentPlayback.value?.unmapped_count || 0)
  return total ? `${Math.round((mapped / total) * 100)}%` : '-'
})
function aggregateLabeledCounts(rawMap, labelFn, { onlyPositive = false } = {}) {
  const counts = new Map()
  for (const [key, rawValue] of Object.entries(rawMap || {})) {
    const value = Number(rawValue || 0)
    if (onlyPositive && !(value > 0)) continue
    const label = labelFn(key)
    counts.set(label, (counts.get(label) || 0) + value)
  }
  return [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
}
const candidateSourceEntries = computed(() => aggregateLabeledCounts(latestMetrics.value.candidate_source_counts, sourceLabel, { onlyPositive: true }))
const candidateExclusionEntries = computed(() => aggregateLabeledCounts(latestMetrics.value.candidate_exclusion_counts, exclusionLabel, { onlyPositive: true }))
const sourceErrorEntries = computed(() => Object.entries(latestMetrics.value.source_errors || {}))
const sourceErrorsText = computed(() => sourceErrorEntries.value.map(([key, value]) => `${sourceLabel(key)}：${value}`).join('；'))
const retrievalPlan = computed(() => latestMetrics.value.retrieval_trace || {})
const retrievalActionEntries = computed(() => (retrievalPlan.value.actions || []).map(action => (
  `${sourceLabel(action.tool)} · ${retrievalPurposeLabel(action.purpose)}`
)))
const retrievalConstraintEntries = computed(() => retrievalPlan.value.hard_constraints || [])
const retrievalSignalEntries = computed(() => (retrievalPlan.value.soft_signals || []).slice(0, 8))
const retrievalRelaxationEntries = computed(() => retrievalPlan.value.relaxation_order || [])
const retrievalLayerEntries = computed(() => Object.entries(latestMetrics.value.candidate_layer_counts || {})
  .filter(([, value]) => Number(value) > 0)
  .map(([key, value]) => [retrievalLayerLabel(key), value]))
const retrievalProcessingEntries = computed(() => {
  const counts = latestMetrics.value.candidate_processing_counts || {}
  return [
    ['原始召回', counts.raw],
    ['识别成功', counts.recognized],
    ['冻结候选', counts.accepted],
  ].filter(([, value]) => Number.isFinite(Number(value)))
})
const boardRecommendations = computed(() => overview.value?.board?.recommendations || [])
const judgmentDimensionEntries = computed(() => countedBoardValues(item => (
  item.support?.positive_dimensions || []
), evidenceDimensionLabel))
const judgmentSourceEntries = computed(() => countedBoardValues(item => item.sources || [], sourceLabel))
const judgmentTagEntries = computed(() => countedBoardValues(item => item.match_tags || [], value => value).slice(0, 8))
const pipelineSteps = [
  { key: 'probe', title: '探测依赖' },
  { key: 'playback_snapshot', title: '冻结播放' },
  { key: 'profile', title: '生成画像' },
  { key: 'retrieval', title: 'Agent策划检索' },
  { key: 'candidate', title: '冻结候选' },
  { key: 'preliminary', title: '初赛判断', statusKey: 'ranking', durationMetric: 'preliminary_ms' },
  { key: 'final', title: '决赛榜单', statusMetric: 'final_status', durationMetric: 'final_ms' },
  { key: 'save', title: '校验保存' },
]

const stageLabels = {
  ready: '已就绪', generated: '已生成', reused: '已复用', cached: '已缓存', saved: '已保存', success: '已完成', agent: '已策划', planned: '已策划', pending: '等待中', running: '运行中', stopped: '已停止', disabled: '已停用',
  playback_unavailable: '播放数据不可用', emby_unavailable: 'Emby 不可用', permission_error: '权限不足', transient_error: '临时错误', unavailable: '不可用', configuration_error: '配置错误',
  sample_insufficient: '播放样本不足', candidate_insufficient: '候选数量不足', recommendation_incomplete: '推荐榜单不足', recommendation_degraded: '推荐榜单已降级',
  profile_agent_failed: '画像 Agent 调用失败', profile_validation_failed: '画像输出校验失败', profile_save_failed: '画像保存失败',
  candidate_failed: '候选采集失败', candidate_filter_failed: '候选过滤失败', candidate_snapshot_failed: '候选快照失败',
  ranking_agent_failed: '排序 Agent 调用失败', ranking_validation_failed: '排序输出校验失败', ranking_save_failed: '榜单保存失败',
  subscription_partial_failed: '部分订阅失败', validation_failed: '输出校验失败', agent_failed: 'Agent 调用失败', runtime_exception: '运行异常', failed: '失败', blocked: '已阻断',
}
const sourceLabels = { douban: '豆瓣发现', tmdb: 'TMDB', tmdb_recommend: 'TMDB 推荐', tmdb_movies: 'TMDB 电影', tmdb_tv: 'TMDB 剧集', bangumi: 'Bangumi', anilist: 'AniList' }
const exclusionLabels = { invalid_or_unrecognized: '无效或未识别', cheap_media_type: '类型不符', cheap_year: '年代不符', previous_board: '近期已推', watched: '已观看', watched_completed: '已看完', library: '已入库', subscribed: '已订阅', disliked: '已点踩', archived: '已忽略', negative_keyword: '避雷命中', ambiguous_playback_count: '播放次数误写为看完次数', unsupported_playback_claim: '观看经历无法回溯' }
const retrievalPurposeLabels = { trend: '趋势探索', adjacent: '相邻兴趣', directed_search: '定向搜索', new_release: '新作探索', related: '相关推荐', discovery: '发现探索' }
const retrievalLayerLabels = { exact: '精确条件', relaxed: '已放宽', adjacent: '相邻兴趣', public_recommend: '相关推荐' }
const evidenceDimensionLabels = { type_weight: '媒体类型', theme_weight: '题材主题', actor_weight: '演员偏好', director_weight: '导演偏好', region_weight: '地区偏好', year_weight: '年代偏好', rating_weight: '口碑评分', heat_weight: '当前热度', freshness_weight: '新鲜程度', similarity_weight: '内容相似' }
function sourceLabel(value) { return sourceLabels[value] || '其他来源' }
function exclusionLabel(value) { return exclusionLabels[value] || '其他排除原因' }
function retrievalPurposeLabel(value) { return retrievalPurposeLabels[value] || '定向检索' }
function retrievalLayerLabel(value) { return retrievalLayerLabels[value] || value }
function evidenceDimensionLabel(value) { return evidenceDimensionLabels[value] || String(value || '').replace(/_weight$/, '') || '其他证据' }
function countedBoardValues(readValues, labelValue) {
  const counts = new Map()
  boardRecommendations.value.forEach(item => {
    const values = new Set((readValues(item) || []).filter(Boolean))
    values.forEach(value => counts.set(labelValue(value), (counts.get(labelValue(value)) || 0) + 1))
  })
  return [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
}
function formatDateTime(value) {
  if (!value) return '尚未同步'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '时间未知' : new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

function subTabActive(key) {
  if (activeMain.value === 'profile') return activeProfile.value === key
  return activeAdvanced.value === key
}

function selectSubTab(key) {
  if (activeMain.value === 'profile') activeProfile.value = key
  else activeAdvanced.value = key
}

function stageStatus(step) {
  const value = step.statusMetric
    ? latestMetrics.value[step.statusMetric]
    : latestMetrics.value.stage_status?.[step.statusKey || step.key] || ''
  return stageLabels[value] || '未记录'
}

function stageDuration(step) {
  const value = Number(
    step.durationMetric
      ? latestMetrics.value[step.durationMetric]
      : latestMetrics.value.stage_ms?.[step.key],
  )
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
  const next = cloneConfig(value)
  delete next.profile_access_map
  const legacyPersona = String(next.persona_prompt || '').trim()
  const personaPreset = String(next.persona_preset || '').trim()
  if (!personaPreset) {
    next.persona_preset = legacyPersona && legacyPersona !== legacyDefaultPersonaPrompt ? 'custom' : 'default'
  }
  if (next.persona_preset !== 'custom' && legacyPersona === legacyDefaultPersonaPrompt) {
    next.persona_prompt = ''
  }
  const legacyPrompt = String(next.agent_prompt || '').trim()
  if (legacyPrompt && !legacyAgentPromptDefaults.has(legacyPrompt)) {
    if (!next.profile_prompt) next.profile_prompt = legacyPrompt
    if (!next.ranking_prompt) next.ranking_prompt = legacyPrompt
  }
  delete next.agent_prompt
  const normalized = { ...cloneConfig(defaults), ...next }
  normalized.playback_enabled = true
  normalized.emby_identities = Array.isArray(next.emby_identities)
    ? next.emby_identities.filter(identity => identity?.profile_id)
    : []
  normalized.default_profile_id = next.default_profile_id || normalized.emby_identities[0]?.profile_id || ''
  normalized.emby_library_ids = next.emby_library_ids && typeof next.emby_library_ids === 'object'
    ? cloneConfig(next.emby_library_ids)
    : {}
  delete normalized.media_types
  delete normalized.exclude_keywords
  delete normalized.discovery_sources
  delete normalized.weights
  return normalized
}

function applyConfig(value) {
  const incoming = normalizeIncomingConfig(value)
  const draft = cloneConfig(form)
  for (const key of new Set([...Object.keys(draft), ...Object.keys(incoming)])) {
    if (JSON.stringify(draft[key]) !== JSON.stringify(lastAppliedConfig[key])) continue
    if (Object.prototype.hasOwnProperty.call(incoming, key)) form[key] = incoming[key]
    else delete form[key]
  }
  lastAppliedConfig = cloneConfig(incoming)
}

watch(() => props.initialConfig, value => {
  runtimeRequest += 1
  loading.value = false
  applyConfig(value)
}, { immediate: true, deep: true })
onBeforeUnmount(() => { disposed = true; runtimeRequest += 1 })
async function loadOverview(profileId = selectedProfileId.value, current = () => !disposed) {
  if (!props.api?.get || !profileId) {
    overview.value = null
    return
  }
  const result = await getApi('overview', { profile_id: profileId })
  if (current() && profileId === selectedProfileId.value) overview.value = result
}

async function loadRuntime() {
  if (disposed || !props.api?.get) return
  const request = ++runtimeRequest
  const owner = { api: props.api, id: props.pluginId, sdk: props.hostSdk }
  const current = () => !disposed && request === runtimeRequest && owner.api === props.api
    && owner.id === props.pluginId && owner.sdk === props.hostSdk
  loading.value = true
  loadError.value = ''
  try {
    const [statusResult, optionsResult] = await Promise.allSettled([
      getApi('status'),
      getApi('config/options'),
    ])
    if (!current()) return
    for (const result of [statusResult, optionsResult]) {
      if (result.status === 'rejected' && isApiRequestCancellation(result.reason)) return
    }
    const statusData = statusResult.status === 'fulfilled' ? statusResult.value : null
    const optionsData = optionsResult.status === 'fulfilled' ? optionsResult.value : null
    status.value = statusData || status.value
    availableIdentities.value = Array.isArray(optionsData?.emby_identities) ? optionsData.emby_identities : []
    availableLibraries.value = optionsData?.emby_libraries && typeof optionsData.emby_libraries === 'object' ? optionsData.emby_libraries : {}
    if (Array.isArray(optionsData?.notification_type_options) && optionsData.notification_type_options.length) {
      notificationTypeOptions.value = optionsData.notification_type_options
    }
    runtimeDefaults.value = { ...structuredClone(defaults), ...(optionsData?.defaults || {}) }
    let incoming = optionsData?.config
    const complete = incoming && Object.keys(defaults).every(key => Object.prototype.hasOwnProperty.call(incoming, key))
    if ((props.hostSdk || typeof props.initialConfig?.enabled !== 'boolean') && !complete) {
      try {
        const saved = unwrapResponse(await props.api.get(`plugin/${props.pluginId}`))
        if (!current()) return
        if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
          incoming = { ...(props.initialConfig || {}), ...(incoming || {}), ...saved }
        }
      } catch (error) {
        if (!current() || isApiRequestCancellation(error)) return
        loadError.value = error?.message || '已保存配置加载失败'
      }
    }
    if (!current()) return
    applyConfig({ ...(props.initialConfig || {}), ...(incoming || {}) })
    const failed = [statusResult, optionsResult].find(result => result.status === 'rejected')
    if (failed && !loadError.value) loadError.value = failed.reason?.message || '运行信息加载失败'
    await loadOverview(selectedProfileId.value, current)
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    if (current()) loadError.value = error?.message || '运行信息加载失败'
  } finally {
    if (current()) loading.value = false
  }
}

function saveConfig() {
  const payload = cloneConfig(form)
  delete payload.profile_access_map
  delete payload._validation_errors
  emit('save', payload)
}

function showActionFeedback(color, message) {
  actionFeedback.color = color
  actionFeedback.message = message
  actionFeedback.show = true
}

async function exportProfileData() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  const owner = { api: props.api, id: props.pluginId, sdk: props.hostSdk, profile: selectedProfileId.value, revision: exportRevision }
  const current = () => !disposed && owner.api === props.api && owner.id === props.pluginId
    && owner.sdk === props.hostSdk && owner.profile === selectedProfileId.value && owner.revision === exportRevision
  const label = String(selectedIdentity.value?.username || owner.profile).replace(/[^A-Za-z0-9._-]+/g, '_')
  dataActionLoading.value = 'export'
  try {
    const data = await getApi('data/export', { profile_id: owner.profile })
    if (!current()) return
    const content = JSON.stringify(data, null, 2)
    const blob = new Blob([content], { type: 'application/json;charset=utf-8' })
    const outcome = await deliverFile(blob, `agentrank-${label || 'profile'}-${new Date().toISOString().slice(0, 10)}.json`, owner.sdk, current)
    if (!current() || outcome === 'cancelled' || outcome === 'stale') return
    showActionFeedback('success', outcome === 'shared' ? '脱敏数据已交给所选保存或分享目标' : '脱敏数据下载已开始')
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '数据导出失败')
  } finally {
    if (!disposed && owner.api === props.api) dataActionLoading.value = ''
  }
}

async function confirmLearningReset() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  dataActionLoading.value = 'learning'
  try {
    await postApi('data/reset/learning', {
      profile_id: selectedProfileId.value,
      confirm: true,
    })
    learningResetDialog.value = false
    await loadOverview(selectedProfileId.value)
    showActionFeedback('success', '交互学习已重置，播放记录、榜单、归档和人工标签已保留')
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '重置交互学习失败')
  } finally {
    dataActionLoading.value = ''
  }
}

function openFullReset() {
  fullResetStage.value = 'prepare'
  fullResetPhrase.value = ''
  fullResetConfirmation.value = null
  fullResetDialog.value = true
}

function closeFullReset() {
  if (dataActionLoading.value) return
  fullResetDialog.value = false
  fullResetStage.value = 'prepare'
  fullResetPhrase.value = ''
  fullResetConfirmation.value = null
}

async function prepareFullReset() {
  if (!selectedProfileId.value || dataActionLoading.value) return
  dataActionLoading.value = 'full-prepare'
  try {
    fullResetConfirmation.value = await postApi('data/reset/full/prepare', {
      profile_id: selectedProfileId.value,
    })
    fullResetStage.value = 'confirm'
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '无法准备清空全部数据')
  } finally {
    dataActionLoading.value = ''
  }
}

async function confirmFullReset() {
  if (fullResetPhrase.value !== '清空全部数据' || !fullResetConfirmation.value?.confirmation_token || dataActionLoading.value) return
  dataActionLoading.value = 'full-reset'
  try {
    await postApi('data/reset/full', {
      profile_id: selectedProfileId.value,
      confirmation_token: fullResetConfirmation.value.confirmation_token,
    })
    const snapshot = await postApi('playback/sync', {
      profile_id: selectedProfileId.value,
    })
    status.value = { ...status.value, playback: snapshot }
    await postApi('refresh', {
      profile_id: selectedProfileId.value,
    })
    fullResetDialog.value = false
    fullResetStage.value = 'prepare'
    fullResetPhrase.value = ''
    fullResetConfirmation.value = null
    await loadOverview(selectedProfileId.value)
    showActionFeedback('success', '全部数据已重置，正在重新同步播放记录并生成画像')
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    showActionFeedback('error', error?.message || '清空全部数据失败')
  } finally {
    dataActionLoading.value = ''
  }
}

async function syncPlayback() {
  if (!props.api?.post || !selectedProfileId.value) return
  loading.value = true
  try {
    const snapshot = await postApi('playback/sync', { profile_id: selectedProfileId.value })
    status.value = { ...status.value, playback: snapshot }
    await loadOverview(selectedProfileId.value)
    actionFeedback.show = true
    actionFeedback.color = snapshot?.status === 'ready' || snapshot?.status === 'cached' ? 'success' : 'warning'
    actionFeedback.message = snapshot?.message || '播放画像同步完成'
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    actionFeedback.show = true
    actionFeedback.color = 'error'
    actionFeedback.message = error?.message || '播放画像同步失败'
  } finally {
    loading.value = false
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
  }
  return labels[snapshot?.status] || snapshot?.status || '尚未同步'
}

function promptSummary(key) {
  return String(form[key] || '').replace(/\s+/g, ' ').trim() || '尚未设置'
}

function openPromptEditor(definition) {
  promptEditor.key = definition.key
  promptEditor.draft = String(form[definition.key] || defaults[definition.key] || '')
  promptEditor.open = true
}

function restorePromptEditor() {
  const key = promptEditor.key
  promptEditor.draft = String(runtimeDefaults.value[key] || defaults[key] || '')
}

function cancelPromptEditor() {
  promptEditor.open = false
  promptEditor.key = ''
  promptEditor.draft = ''
}

function applyPromptEditor() {
  const value = promptEditor.draft.trim()
  if (!value || value.length > 4000) return
  form[promptEditor.key] = value
  cancelPromptEditor()
}

function requestClearProfile() {
  if (!selectedProfileId.value) {
    actionFeedback.show = true
    actionFeedback.color = 'warning'
    actionFeedback.message = '请先选择默认 Emby 画像身份'
    return
  }
  clearProfileDialog.value = true
}

function cancelClearProfile() {
  clearProfileDialog.value = false
}

async function confirmClearProfile() {
  clearProfileLoading.value = true
  try {
    await postApi('profile/clear', { profile_id: selectedProfileId.value, confirm: true })
    await postApi('refresh', { profile_id: selectedProfileId.value })
    actionFeedback.color = 'success'
    actionFeedback.message = `${selectedIdentity.value?.username || selectedProfileId.value} 的画像正在重新生成`
    await loadOverview(selectedProfileId.value)
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    actionFeedback.color = 'error'
    actionFeedback.message = error?.message || '重建画像失败'
  } finally {
    actionFeedback.show = true
    clearProfileLoading.value = false
    clearProfileDialog.value = false
  }
}

onMounted(loadRuntime)
function handleBack() {
  for (const dialog of [fullResetDialog, learningResetDialog, clearProfileDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
defineExpose({ handleBack })
</script>

<template>
  <div ref="configRoot" class="ar-config ar-ui">
    <VCard flat class="ar-config__card">
      <VToolbar density="comfortable" height="64" class="ar-config__toolbar">
        <VIcon icon="mdi-brain" size="20" class="ms-3 me-2 ar-config__icon" />
        <div class="ar-config__toolbar-title">Agent榜单中心</div>
        <VSpacer />
        <div class="ar-config__toolbar-actions">
          <div class="ar-toolbar-switch-group">
            <span :id="`${controlId}-enabled`" class="ar-toolbar-switch-label">启用插件</span>
            <VSwitch v-model="form.enabled" :aria-labelledby="`${controlId}-enabled`" color="success" density="compact" hide-details inset class="ar-toolbar-switch" />
          </div>
          <VBtn v-if="props.show_switch" icon="mdi-chart-box-outline" variant="text" size="40" title="查看详情" aria-label="查看详情" class="ar-config__icon-btn" @click="emit('switch')" />
        </div>
      </VToolbar>
      <div class="ar-progress-slot"><VProgressLinear v-if="loading" indeterminate color="primary" height="2" /></div>
      <VDivider />

      <div class="ar-config__body">
        <nav class="ar-config__nav" aria-label="Agent榜单配置导航">
          <VList density="compact" nav class="ar-config__nav-list">
            <template v-for="(item, index) in mainTabs" :key="item.key">
              <div v-if="index <= 1" class="ar-nav-heading">{{ index === 0 ? '概览' : '插件配置' }}</div>
              <VListItem
                :active="activeMain === item.key"
                color="primary"
                rounded="lg"
                class="ar-config__nav-item"
                @click="activeMain = item.key"
              >
                <template #prepend><VIcon :icon="item.icon" /></template>
                <VListItemTitle>{{ item.title }}</VListItemTitle>
              </VListItem>
            </template>
          </VList>
        </nav>

        <section class="ar-config__content">
          <div v-if="currentSubTabs.length > 1" class="ar-config__subtabs" role="group" aria-label="子标签">
            <button
              v-for="item in currentSubTabs"
              :key="item.key"
              class="ar-config__subtab"
              :class="{ 'ar-config__subtab--active': subTabActive(item.key) }"
              type="button"
              :aria-pressed="subTabActive(item.key)"
              @click="selectSubTab(item.key)"
            >
              <VIcon :icon="item.icon" size="18" class="mr-1" />{{ item.title }}
            </button>
          </div>
          <VDivider v-if="currentSubTabs.length > 1" />

          <div class="ar-config__window" :class="{ 'ar-config__window--overview': activeMain === 'overview' }">
            <div v-show="activeMain === 'overview'" class="ar-config__pane ar-config__pane--overview">
              <div class="ar-config__section-title ar-config__overview-title"><span>运行链路步骤</span><VChip :color="runtimeStateColor" variant="tonal" size="x-small">{{ runtimeStateText }}</VChip></div>
              <div class="ar-config__pipeline">
                <div v-for="(step, index) in pipelineSteps" :key="step.key" class="ar-config__step">
                  <span class="ar-config__step-number">{{ index + 1 }}</span>
                  <div class="ar-config__step-copy">
                    <span>{{ step.title }}</span>
                    <small>{{ stageStatus(step) || '待运行' }}<template v-if="stageDuration(step)"> · {{ stageDuration(step) }}</template></small>
                  </div>
                </div>
              </div>
              <VAlert
                v-if="currentEnablement && !currentEnablement.allowed && currentEnablement.status !== 'disabled'"
                type="error"
                variant="tonal"
                density="compact"
                class="mt-3"
                icon="mdi-alert-octagon-outline"
              >
                <strong>Playback Reporting 硬依赖未满足</strong>：{{ currentEnablement.message || '插件无法启用' }}
              </VAlert>
              <div class="ar-config__overview-grid">
                <div class="ar-config__overview-panel">
                  <div class="ar-config__panel-head">
                    <span>播放样本</span>
                    <VChip :color="['ready', 'cached'].includes(currentPlayback?.status) ? 'success' : 'warning'" variant="tonal" size="x-small">{{ playbackStatusText(currentPlayback) }}</VChip>
                  </div>
                  <div class="ar-config__stats">
                    <span>样本 <strong>{{ currentPlayback?.sample_count || 0 }}</strong></span>
                    <span>映射 <strong>{{ currentPlayback?.mapped_count || 0 }}</strong></span>
                    <span>映射率 <strong>{{ playbackMappingRate }}</strong></span>
                    <span>未映射 <strong>{{ currentPlayback?.unmapped_count || 0 }}</strong></span>
                  </div>
                  <div class="ar-config__hint">{{ selectedIdentity?.username || '未选择用户' }} · {{ formatDateTime(currentPlayback?.synced_at) }}</div>
                </div>
                <div class="ar-config__overview-panel">
                  <div class="ar-config__panel-head"><span>画像版本</span><VChip size="x-small" variant="outlined">结构 {{ overview?.profile?.schema_version || '-' }}</VChip></div>
                  <div class="ar-config__hint">播放证据 {{ overview?.profile?.playback_count || 0 }} 条 · 本轮检索由 Agent 临时策划</div>
                  <div class="ar-config__tag-row">
                    <VChip v-for="tag in overview?.profile?.tags || []" :key="tag" size="x-small" variant="tonal" >{{ tag }}</VChip>
                    <span v-if="!(overview?.profile?.tags || []).length" class="ar-config__empty">暂无稳定偏好标签</span>
                  </div>
                </div>
                <div class="ar-config__overview-panel ar-config__overview-panel--wide">
                  <div class="ar-config__panel-head"><span>本轮检索轨迹</span><small>{{ retrievalActionEntries.length }} 项动作</small></div>
                  <div class="ar-config__metric-list">
                    <span v-if="retrievalPlan.goal" class="ar-config__metric-wide"><b>目标</b>{{ retrievalPlan.goal }}</span>
                    <span v-if="!retrievalActionEntries.length" class="ar-config__empty">等待下一轮 Agent 策划</span>
                  </div>
                  <div v-if="retrievalActionEntries.length" class="ar-config__trace-grid">
                    <div>
                      <small>实际调用</small>
                      <span v-for="action in retrievalActionEntries" :key="action">{{ action }}</span>
                    </div>
                    <div>
                      <small>明确限制</small>
                      <span v-for="constraint in retrievalConstraintEntries" :key="constraint">{{ constraint }}</span>
                      <span v-if="!retrievalConstraintEntries.length" class="ar-config__empty">本轮无额外硬限制</span>
                    </div>
                    <div>
                      <small>放宽轨迹</small>
                      <span v-for="([key, value]) in retrievalLayerEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
                      <span v-if="!retrievalLayerEntries.length" class="ar-config__empty">本轮未记录放宽层次</span>
                    </div>
                    <div>
                      <small>候选处理</small>
                      <span v-for="([key, value]) in retrievalProcessingEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
                    </div>
                  </div>
                  <div v-if="retrievalRelaxationEntries.length" class="ar-config__trace-sequence">
                    <small>受控放宽顺序</small>
                    <span v-for="(item, index) in retrievalRelaxationEntries" :key="item">{{ index + 1 }}. {{ item }}</span>
                  </div>
                </div>
                <div class="ar-config__overview-panel">
                  <div class="ar-config__panel-head"><span>冻结候选</span><small>{{ latestMetrics.candidate_count || 0 }} 项</small></div>
                  <div class="ar-config__metric-columns">
                    <div>
                      <small>候选来源</small>
                      <span v-for="([key, value]) in candidateSourceEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
                      <span v-if="!candidateSourceEntries.length" class="ar-config__empty">暂无统计</span>
                    </div>
                    <div>
                      <small>排除统计</small>
                      <span v-for="([key, value]) in candidateExclusionEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
                      <span v-if="!candidateExclusionEntries.length" class="ar-config__empty">本轮未触发排除</span>
                    </div>
                  </div>
                  <div v-if="sourceErrorEntries.length" class="ar-config__source-errors">
                    <VIcon icon="mdi-alert-circle-outline" size="15" color="warning" />
                    <span>{{ sourceErrorsText }}</span>
                  </div>
                </div>
                <div class="ar-config__overview-panel">
                  <div class="ar-config__panel-head"><span>本轮判断依据</span><small>{{ boardRecommendations.length }} 项推荐</small></div>
                  <div class="ar-config__metric-columns">
                    <div>
                      <small>主要证据维度</small>
                      <span v-for="([key, value]) in judgmentDimensionEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
                      <span v-if="!judgmentDimensionEntries.length" class="ar-config__empty">暂无已核验证据</span>
                    </div>
                    <div>
                      <small>候选事实来源</small>
                      <span v-for="([key, value]) in judgmentSourceEntries" :key="key">{{ key }} <b>{{ value }}</b></span>
                      <span v-if="!judgmentSourceEntries.length" class="ar-config__empty">暂无来源记录</span>
                    </div>
                  </div>
                  <div v-if="judgmentTagEntries.length" class="ar-config__judgment-tags">
                    <VChip v-for="([key, value]) in judgmentTagEntries" :key="key" size="x-small" variant="tonal" >{{ key }} · {{ value }}</VChip>
                  </div>
                  <div v-if="retrievalSignalEntries.length" class="ar-config__trace-sequence ar-config__trace-sequence--signals">
                    <small>Agent 本轮软信号</small>
                    <span v-for="item in retrievalSignalEntries" :key="item">{{ item }}</span>
                  </div>
                </div>
              </div>
              <VAlert density="compact" v-if="loadError" type="error" variant="tonal" class="mt-3">{{ loadError }}</VAlert>
              <VAlert density="compact" v-if="status.validation_errors?.length" type="warning" variant="tonal" class="mt-3">
                <div v-for="item in status.validation_errors" :key="item">{{ item }}</div>
              </VAlert>
              <div class="ar-config__overview-foot">
                <VIcon icon="mdi-shield-refresh-outline" size="16" class="ar-config__muted-icon" />
                <span>Agent、候选或保存失败时保留旧画像与旧榜单，不执行订阅。</span>
                <VChip v-if="overview?.latest_run?.status" size="x-small" variant="outlined">最近运行 {{ runStatusText(overview.latest_run.status) }}</VChip>
              </div>
            </div>

            <div v-show="activeMain === 'basic'" class="ar-config__pane ar-config__pane--basic">
              <div class="ar-config__section-title">基础设置</div>
              <div class="ar-config__basic-groups">
                <section class="ar-config__basic-group ar-config__basic-group--wide">
                  <div class="ar-config__basic-head">
                    <VIcon icon="mdi-account-search-outline" size="17" class="ar-config__group-icon" />
                    <span>画像来源</span>
                    <VMenu location="bottom start" max-width="360">
                      <template #activator="{ props: helpProps }">
                        <VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="画像来源说明" aria-label="画像来源说明" class="ar-config__help-btn" />
                      </template>
                      <VCard><VCardText class="text-body-2">Emby 画像身份由媒体库与用户组成；只同步所选用户在所选内容库中的 Playback Reporting 记录。</VCardText></VCard>
                    </VMenu>
                  </div>
                  <VRow class="ar-form-grid">
                    <VCol cols="12" md="4" class="ar-form-cell ar-form-cell--4"><VSelect v-model="selectedServerName" :items="serverOptions" label="媒体库" density="compact" variant="outlined" hide-details /></VCol>
                    <VCol cols="12" md="4" class="ar-form-cell ar-form-cell--4"><VSelect v-model="selectedUserProfileId" :items="userOptions" label="用户" density="compact" variant="outlined" hide-details :disabled="!selectedServerName" /></VCol>
                    <VCol cols="12" md="4" class="ar-form-cell ar-form-cell--4">
                      <VSelect v-model="selectedLibraryIds" ref="librarySelect" :items="libraryOptions" item-title="title" item-value="value" label="内容库筛选" multiple clearable density="compact" variant="outlined" hide-details :disabled="!selectedUserProfileId" class="ar-config__library-select">
                        <template #selection="{ item, index }">
                          <span v-if="index < librarySelectionLimit" class="ar-config__select-summary">
                            <span class="ar-config__select-summary-primary" :title="item.title">{{ item.title }}</span>
                            <span v-if="index === librarySelectionLimit - 1 && selectedLibraryOverflowCount" class="ar-config__select-summary-count" :title="selectedLibraryNames.slice(librarySelectionLimit).join('、')">+{{ selectedLibraryOverflowCount }}</span>
                          </span>
                        </template>
                      </VSelect>
                    </VCol>
                  </VRow>
                </section>

                <section class="ar-config__basic-group">
                  <div class="ar-config__basic-head">
                    <VIcon icon="mdi-calendar-clock" size="17" class="ar-config__group-icon" />
                    <span>运行计划</span>
                  </div>
                  <div class="ar-switch-group">
                    <div class="ar-switch-row"><span :id="`${controlId}-onlyonce`">立即运行</span><VSwitch v-model="form.onlyonce" :aria-labelledby="`${controlId}-onlyonce`" color="primary" density="compact" hide-details inset :disabled="!form.enabled || !form.emby_identities.length || currentEnablement?.allowed === false" /></div>
                    <div class="ar-switch-row"><span :id="`${controlId}-schedule`">周期运行</span><VSwitch v-model="form.schedule_enabled" :aria-labelledby="`${controlId}-schedule`" color="success" density="compact" hide-details inset /></div>
                  </div>
                  <VCronField v-model="form.cron" label="运行周期" density="compact" variant="outlined" hide-details :disabled="!form.schedule_enabled" class="mt-3" />
                </section>

                <section class="ar-config__basic-group">
                  <div class="ar-config__basic-head">
                    <VIcon icon="mdi-format-list-checks" size="17" class="ar-config__group-icon" />
                    <span>榜单行为</span>
                    <VMenu location="bottom start" max-width="360">
                      <template #activator="{ props: helpProps }">
                        <VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="榜单行为说明" aria-label="榜单行为说明" class="ar-config__help-btn" />
                      </template>
                      <VCard><VCardText class="text-body-2">订阅门槛只限制通知确认和自动订阅，不过滤榜单；后端始终保留最多 10 项硬保护。</VCardText></VCard>
                    </VMenu>
                  </div>
                  <VRow class="ar-form-grid">
                    <VCol cols="12" :md="form.action_mode === 'auto_subscribe' ? 6 : 12" class="ar-form-cell" :class="form.action_mode === 'auto_subscribe' ? 'ar-form-cell--6' : ''"><VSelect v-model="form.action_mode" :items="actionOptions" label="动作模式" density="compact" variant="outlined" hide-details /></VCol>
                    <VCol v-if="form.action_mode === 'auto_subscribe'" cols="12" md="6" class="ar-form-cell ar-form-cell--6"><VTextField v-model.number="form.auto_subscribe_top_n" type="number" min="0" max="10" label="订阅数量" suffix="项" density="compact" variant="outlined" hide-details /></VCol>
                    <VCol v-if="form.action_mode !== 'update'" cols="12" class="ar-form-cell">
                      <div class="ar-config__slider-head"><span>订阅门槛</span><strong>最低支持度 {{ Math.round(form.confidence_threshold * 100) }}%</strong></div>
                      <VSlider v-model="form.confidence_threshold" :min="0" :max="1" :step="0.05" color="primary" hide-details thumb-label />
                    </VCol>
                  </VRow>
                </section>

                <section class="ar-config__basic-group">
                  <div class="ar-config__basic-head">
                    <VIcon icon="mdi-page-layout-sidebar-left" size="17" class="ar-config__group-icon" />
                    <span>页面入口</span>
                  </div>
                  <div class="ar-switch-group"><div class="ar-switch-row"><span :id="`${controlId}-discovery`">开启发现页</span><VSwitch v-model="form.discovery_page_enabled" :aria-labelledby="`${controlId}-discovery`" color="success" density="compact" hide-details inset /></div></div>
                  <div class="ar-config__hint mt-2">在侧边栏发现区显示 Agent 榜单中心入口。</div>
                </section>

                <section class="ar-config__basic-group">
                  <div class="ar-config__basic-head">
                    <VIcon icon="mdi-bell-outline" size="17" class="ar-config__group-icon" />
                    <span>后台提醒</span>
                    <VMenu location="bottom start" max-width="360">
                      <template #activator="{ props: helpProps }">
                        <VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="后台提醒说明" aria-label="后台提醒说明" class="ar-config__help-btn" />
                      </template>
                      <VCard><VCardText class="text-body-2">待办事项始终同步发送 Telegram 交互通知；在页面或 Telegram 任一端处理后，原问题会从另一端同步收束。榜单和运行提醒仍按此设置发送。</VCardText></VCard>
                    </VMenu>
                  </div>
                  <div class="ar-config__notify-row">
                    <div class="ar-switch-group"><div class="ar-switch-row"><span :id="`${controlId}-notify`">后台提醒</span><VSwitch v-model="form.notify" :aria-labelledby="`${controlId}-notify`" color="success" density="compact" hide-details inset /></div></div>
                    <VSelect v-model="form.notification_type" :items="notificationTypeOptions" label="通知类型" density="compact" variant="outlined" hide-details :disabled="!form.notify" />
                  </div>
                </section>
              </div>
            </div>

            <div v-show="activeMain === 'profile' && activeProfile === 'playback'" class="ar-config__pane">
              <div class="ar-config__section-head ar-config__section-head--between mb-3">
                <div class="ar-config__section-head">
                  <div class="ar-config__section-title mb-0">播放画像</div>
                  <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="播放来源说明" aria-label="播放来源说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">播放样本只来自 Playback Reporting；未就绪时插件保持停用，不会切换到其他画像来源。</VCardText></VCard></VMenu>
                </div>
                <VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-sync" :loading="loading" :disabled="!form.enabled || !selectedProfileId" @click="syncPlayback">同步数据</VBtn>
              </div>

              <section class="ar-config__basic-group mb-3">
                <VAlert
                  v-if="currentEnablement?.allowed === false"
                  density="compact"
                  type="error"
                  variant="tonal"
                  class="mb-3"
                >
                  <div class="d-flex align-center flex-wrap ga-2">
                    <strong>{{ playbackStatusText(currentPlayback) }}</strong>
                    <VChip v-if="currentPlayback?.source" size="x-small" variant="outlined">{{ playbackSourceLabel(currentPlayback.source) }}</VChip>
                  </div>
                  <div class="mt-1">{{ currentEnablement?.message || currentPlayback?.message || 'Playback Reporting 是硬依赖；未安装或无权限时插件无法开启。' }}</div>
                </VAlert>
                <div v-else class="ar-config__playback-strip mb-3">
                  <VIcon :icon="['ready', 'cached'].includes(currentPlayback?.status) ? 'mdi-check-circle-outline' : 'mdi-information-outline'" :color="['ready', 'cached'].includes(currentPlayback?.status) ? 'success' : undefined" size="18" class="ar-config__playback-icon" />
                  <div class="ar-config__playback-copy">
                    <div class="ar-config__playback-head">
                      <strong>{{ playbackStatusText(currentPlayback) }}</strong>
                      <VChip v-if="currentPlayback?.source" size="x-small" variant="outlined">{{ playbackSourceLabel(currentPlayback.source) }}</VChip>
                      <VChip v-if="currentPlayback?.confidence" size="x-small" variant="outlined">置信度 {{ playbackConfidenceLabel(currentPlayback.confidence) }}</VChip>
                      <span class="ar-config__playback-msg">{{ currentEnablement?.message || currentPlayback?.message || 'Playback Reporting 已就绪' }}</span>
                    </div>
                    <div v-if="currentPlayback?.synced_at" class="ar-config__playback-meta">最近同步：{{ formatDateTime(currentPlayback.synced_at) }} · 样本 {{ currentPlayback.sample_count || 0 }} · 已映射 {{ currentPlayback.mapped_count || 0 }} · 未映射 {{ currentPlayback.unmapped_count || 0 }}</div>
                  </div>
                </div>
                <VRow class="ar-form-grid">
                  <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.playback_recent_days" type="number" min="1" max="3650" label="回溯天数" suffix="天" density="compact" variant="outlined" hide-details /></VCol>
                  <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.playback_abandon_minutes" type="number" min="1" max="240" label="弃看分钟" suffix="分钟" density="compact" variant="outlined" hide-details /></VCol>
                  <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.playback_cache_days" type="number" min="1" max="30" label="快照天数" suffix="天" density="compact" variant="outlined" hide-details /></VCol>
                  <VCol cols="12" sm="6" md="3" class="ar-form-cell ar-form-cell--3"><VTextField v-model.number="form.minimum_samples" type="number" min="1" max="100" label="最少样本" suffix="条" density="compact" variant="outlined" hide-details /></VCol>
                  <VCol cols="12" class="ar-form-cell ar-form-cell--12">
                    <div class="ar-config__slider-head"><span>完播阈值</span><strong>{{ Math.round(form.playback_completion_threshold * 100) }}%</strong></div>
                    <VSlider v-model="form.playback_completion_threshold" :min="0.5" :max="1" :step="0.05" color="primary" hide-details thumb-label />
                  </VCol>
                </VRow>
              </section>

              <section class="ar-config__basic-group">
                <div class="ar-config__basic-head">
                  <VIcon icon="mdi-refresh-auto" size="17" class="ar-config__group-icon" />
                  <span>画像更新</span>
                  <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="画像更新说明" aria-label="画像更新说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">智能更新只在播放记录、人工标签或画像规则变化时重建；每轮重建会增加 Agent 调用，仅用于调试或特殊需求。</VCardText></VCard></VMenu>
                </div>
                <VBtnToggle v-model="profileUpdateMode" color="primary" variant="text" mandatory class="ar-config__mode-toggle">
                  <VBtn variant="text" class="ar-config__mode-btn" value="smart" prepend-icon="mdi-auto-fix">智能更新</VBtn>
                  <VBtn variant="text" class="ar-config__mode-btn" value="rebuild" prepend-icon="mdi-refresh">每轮重建</VBtn>
                </VBtnToggle>
                <div class="ar-config__danger-row mt-3">
                  <div>
                    <div class="ar-config__danger-title">重建画像</div>
                    <div class="ar-config__hint">清除“{{ selectedIdentity?.username || '未选择' }}”的画像与当前榜单，并立即按现有播放记录重新生成；确认记忆、人工标签和归档继续保留。</div>
                  </div>
                  <VBtn color="warning" variant="tonal" size="small" prepend-icon="mdi-account-sync-outline" :loading="clearProfileLoading" :disabled="!form.enabled || !selectedProfileId" @click="requestClearProfile">重建画像</VBtn>
                </div>
              </section>
            </div>

            <div v-show="activeMain === 'agent'" class="ar-config__pane">
              <div class="ar-config__section-title ar-config__section-head">
                <VIcon icon="mdi-account-voice" size="19" color="primary" />
                <span>Agent设定</span>
                <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="Agent设定说明" aria-label="Agent设定说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">名称和语气只影响页面、通知与回复的用户可见表达，不改变 Agent 的内部角色、权限、事实证据或存储标识。</VCardText></VCard></VMenu>
              </div>
              <section class="ar-config__basic-group mb-3">
                <div class="ar-config__basic-head">
                  <VIcon icon="mdi-card-account-details-outline" size="17" class="ar-config__group-icon" />
                  <span>角色与语气</span>
                </div>
                <VRow class="ar-form-grid">
                  <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6">
                    <VTextField v-model="form.agent_display_name" label="显示名称" maxlength="64" counter density="compact" variant="outlined" hide-details="auto" prepend-inner-icon="mdi-account-voice" />
                  </VCol>
                  <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6">
                    <VSelect v-model="form.persona_preset" :items="personaPresetOptions" item-title="title" item-value="value" label="人设预设" density="compact" variant="outlined" hide-details />
                  </VCol>
                </VRow>
                <div class="ar-config__hint mt-2">{{ selectedPersonaPreset.hint }}</div>
                <div v-if="form.persona_preset === 'custom'" class="mt-3">
                  <VTextarea v-model="form.persona_prompt" label="自定义语气" rows="6" maxlength="4000" counter density="compact" variant="outlined" hide-details="auto" />
                  <div class="ar-config__hint mt-2">只描述说话方式、称呼和表达节奏；不要写入权限、工具、事实或确认规则。</div>
                </div>
              </section>
              <section class="ar-config__basic-group">
                <div class="ar-config__basic-head">
                  <VIcon icon="mdi-chat-processing-outline" size="17" class="ar-config__group-icon" />
                  <span>交互模式</span>
                </div>
                <VBtnToggle v-model="form.interaction_mode" color="primary" variant="text" mandatory class="ar-config__mode-toggle">
                  <VBtn v-for="item in interactionModeOptions" :key="item.value" :value="item.value" :prepend-icon="item.icon" variant="text" class="ar-config__mode-btn">{{ item.title }}</VBtn>
                </VBtnToggle>
                <div class="ar-config__hint mt-2">{{ selectedInteractionMode.hint }}</div>
              </section>
            </div>

            <div v-show="activeMain === 'advanced'" class="ar-config__pane">
              <template v-if="activeAdvanced === 'runtime'">
                <section class="ar-config__basic-group">
                  <div class="ar-config__basic-head">
                    <VIcon icon="mdi-cog-outline" size="17" class="ar-config__group-icon" />
                    <span>运行参数</span>
                    <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="运行参数说明" aria-label="运行参数说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">冻结候选目标可设为 10-15 条；达到目标即停止识别，来源耗尽后至少 10 条才进入 Agent 初赛。</VCardText></VCard></VMenu>
                  </div>
                  <VRow class="ar-form-grid">
                    <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6"><VTextField v-model.number="form.candidate_pool_size" type="number" min="10" max="15" label="冻结候选目标" suffix="条" density="compact" variant="outlined" hide-details /></VCol>
                    <VCol cols="12" md="6" class="ar-form-cell ar-form-cell--6"><VTextField v-model.number="form.history_limit" type="number" min="1" max="200" label="历史上限" suffix="条" density="compact" variant="outlined" hide-details /></VCol>
                  </VRow>
                </section>
              </template>
              <template v-else-if="activeAdvanced === 'data'">
                <section class="ar-config__basic-group mb-3">
                  <div class="ar-config__basic-head">
                    <VIcon icon="mdi-database-outline" size="17" class="ar-config__group-icon" />
                    <span>数据保留</span>
                    <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="数据保留说明" aria-label="数据保留说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">保留上限随“保存配置”生效，已有数据会在运行时按前缀安全裁剪。</VCardText></VCard></VMenu>
                  </div>
                  <div class="ar-config__retention-grid">
                    <div v-for="item in retentionDefinitions" :key="item.key" class="ar-config__retention-item">
                      <VTextField
                        v-model.number="form[item.key]"
                        :label="item.title"
                        suffix="条"
                        type="number"
                        min="1"
                        :max="item.max"
                        density="compact"
                        variant="outlined"
                        hide-details
                      />
                      <div class="ar-config__hint">{{ item.hint }}</div>
                    </div>
                  </div>
                </section>

                <div class="ar-config__section-title ar-config__section-head mb-2">
                  <span>数据操作</span>
                  <VMenu location="bottom start" max-width="360"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" icon="mdi-help-circle-outline" variant="text" size="x-small" title="数据操作说明" aria-label="数据操作说明" class="ar-config__help-btn" /></template><VCard><VCardText class="text-body-2">两类重置都不会删除 MoviePilot 订阅、订阅任务或媒体库文件。</VCardText></VCard></VMenu>
                </div>
                <div class="ar-config__data-actions">
                  <div class="ar-config__data-row">
                    <div class="ar-config__row-badge"><VIcon icon="mdi-download-outline" size="18" /></div>
                    <div><strong>导出脱敏数据</strong><small>画像、反馈、记忆、分析、对话和归因</small></div>
                    <VBtn variant="tonal" size="small" color="info" prepend-icon="mdi-download-outline" :loading="dataActionLoading === 'export'" :disabled="!selectedProfileId" @click="exportProfileData">导出</VBtn>
                  </div>
                  <div class="ar-config__data-row">
                    <div class="ar-config__row-badge"><VIcon icon="mdi-brain" size="18" /></div>
                    <div><strong>重置交互学习</strong><small>清除反馈学习、确认记忆、待办、对话与归因</small></div>
                    <VBtn variant="tonal" size="small" color="warning" prepend-icon="mdi-backup-restore" :disabled="!selectedProfileId" @click="learningResetDialog = true">重置</VBtn>
                  </div>
                  <div class="ar-config__data-row ar-config__data-row--danger">
                    <div class="ar-config__row-badge ar-config__row-badge--danger"><VIcon icon="mdi-delete-alert-outline" size="18" /></div>
                    <div><strong>清空全部数据</strong><small>删除当前画像下全部 AgentRank 自有数据并重新初始化</small></div>
                    <VBtn variant="tonal" size="small" color="error" prepend-icon="mdi-delete-alert-outline" :disabled="!selectedProfileId" @click="openFullReset">清空</VBtn>
                  </div>
                </div>
              </template>
              <template v-else>
                <div class="ar-config__section-title">提示设置</div>
                <div class="ar-config__prompt-list">
                  <div v-for="definition in promptDefinitions" :key="definition.key" class="ar-config__prompt-row">
                    <div class="ar-config__row-badge">
                      <VIcon :icon="definition.icon" size="18" />
                    </div>
                    <div class="ar-config__prompt-copy">
                      <div class="ar-config__prompt-title">{{ definition.title }}</div>
                      <div class="ar-config__prompt-purpose">{{ definition.purpose }}</div>
                      <div class="ar-config__prompt-summary">{{ promptSummary(definition.key) }}</div>
                    </div>
                    <VBtn variant="tonal" color="primary" size="small" prepend-icon="mdi-pencil-outline" @click="openPromptEditor(definition)">编辑</VBtn>
                  </div>
                </div>
                <VExpansionPanels variant="accordion" class="mt-3 ar-config__fixed-rules">
                  <VExpansionPanel>
                    <VExpansionPanelTitle>
                      <VIcon icon="mdi-shield-lock-outline" size="18" class="me-2 ar-config__group-icon" />
                      固定安全规则（只读）
                    </VExpansionPanelTitle>
                    <VExpansionPanelText>
                      <ul class="ar-config__rule-list">
                        <li>Agent 只能读取本轮受限工具数据，不能订阅、写数据、改配置或调用消息与文件能力。</li>
                        <li>已删除标签进入归档，画像和排序不得恢复、引用或换用近义标签规避。</li>
                        <li>观看动机只能作为软排序信号；不得推断人格、焦虑、孤独、疾病或创伤，也不得输出心理诊断。</li>
                        <li>画像与榜单必须返回插件规定的 JSON Schema，额外字段和非法候选会被拒绝。</li>
                        <li>推荐理由和简介必须各自总结为三十字内的完整短句，禁止按字符截断。</li>
                        <li>成功生成的最终榜单固定保存五条；排序校验未满时只从冻结候选池安全补位。</li>
                      </ul>
                    </VExpansionPanelText>
                  </VExpansionPanel>
                </VExpansionPanels>
              </template>
            </div>
          </div>
        </section>
      </div>

      <VDivider />
      <VCardActions class="ar-config__actions">
        <VProgressCircular v-if="loading" indeterminate size="20" width="2" color="primary" />
        <VSpacer />
        <VBtn variant="text" @click="emit('close')">取消</VBtn>
        <VBtn color="primary" variant="flat" prepend-icon="mdi-content-save-outline" @click="saveConfig">保存配置</VBtn>
      </VCardActions>
    </VCard>

    <VDialog v-model="promptEditor.open" width="min(720px, calc(100vw - 24px))" persistent>
      <VCard class="ar-config__prompt-dialog">
        <VCardItem>
          <template #prepend>
            <VAvatar color="primary" variant="tonal" size="40" rounded="lg">
              <VIcon :icon="activePromptDefinition.icon" size="21" />
            </VAvatar>
          </template>
          <VCardTitle>{{ activePromptDefinition.title }}</VCardTitle>
          <VCardSubtitle class="ar-config__prompt-dialog-subtitle">{{ activePromptDefinition.purpose }}</VCardSubtitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭提示词编辑器" @click="cancelPromptEditor" /></template>
        </VCardItem>
        <VDivider />
        <VCardText class="ar-config__prompt-dialog-body">
          <VTextarea density="compact"
            v-model="promptEditor.draft"
            label="提示词内容"
            variant="outlined"
            rows="12"
            counter="4000"
            maxlength="4000"
            auto-grow
            hide-details="auto"
          />
          <div class="ar-config__prompt-dialog-hint">应用后只更新当前表单，点击配置页“保存配置”后才会持久化。</div>
        </VCardText>
        <VDivider />
        <VCardActions>
          <VBtn variant="text" prepend-icon="mdi-restore" @click="restorePromptEditor">恢复默认</VBtn>
          <VSpacer />
          <VBtn variant="text" @click="cancelPromptEditor">取消</VBtn>
          <VBtn color="primary" variant="flat" :disabled="!promptEditor.draft.trim() || promptEditor.draft.length > 4000" @click="applyPromptEditor">应用</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="clearProfileDialog" max-width="480" persistent>
      <VCard>
        <VCardItem><VCardTitle>重建用户画像？</VCardTitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭确认框" :disabled="clearProfileLoading" @click="cancelClearProfile" /></template></VCardItem><VDivider />
        <VCardText>
          将清除“{{ selectedIdentity?.username || selectedProfileId }}”的画像与当前榜单，并立即重新生成。确认记忆、人工标签、忽略归档、MoviePilot 订阅和媒体库不会被删除。
        </VCardText>
        <VDivider />
        <VCardActions>
          <VSpacer />
          <VBtn variant="text" :disabled="clearProfileLoading" @click="cancelClearProfile">取消</VBtn>
          <VBtn color="warning" variant="flat" :loading="clearProfileLoading" @click="confirmClearProfile">确认重建</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="learningResetDialog" max-width="520" persistent>
      <VCard>
        <VCardItem><VCardTitle>重置交互学习？</VCardTitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭确认框" :disabled="dataActionLoading === 'learning'" @click="learningResetDialog = false" /></template></VCardItem><VDivider />
        <VCardText>
          将清除“{{ selectedIdentity?.username || selectedProfileId }}”的反馈学习、已确认记忆、待处理项、CinePilot Agent 对话和结果归因。当前画像、榜单、忽略归档、人工标签与播放记录会保留。
        </VCardText>
        <VDivider />
        <VCardActions>
          <VSpacer />
          <VBtn variant="text" :disabled="dataActionLoading === 'learning'" @click="learningResetDialog = false">取消</VBtn>
          <VBtn color="warning" variant="flat" :loading="dataActionLoading === 'learning'" @click="confirmLearningReset">确认重置学习</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="fullResetDialog" max-width="540" persistent>
      <VCard>
        <VCardItem><VCardTitle>清空 AgentRank 全部数据</VCardTitle><template #append><VBtn icon="mdi-close" variant="text" size="small" aria-label="关闭确认框" :disabled="Boolean(dataActionLoading)" @click="closeFullReset" /></template></VCardItem><VDivider />
        <VCardText v-if="fullResetStage === 'prepare'">
          第一步将为当前 MoviePilot 用户签发一次性短时确认令牌。继续后仍需输入确认词，期间不会删除任何数据。
        </VCardText>
        <VCardText v-else>
          <VAlert type="error" variant="tonal" density="compact" class="mb-4">
            此操作会删除“{{ selectedIdentity?.username || selectedProfileId }}”下的画像、榜单、归档、反馈、记忆、分析、对话、归因和运行历史，且无法撤销。
          </VAlert>
          <VTextField
            v-model="fullResetPhrase"
            label="输入“清空全部数据”确认"
            density="compact"
            variant="outlined"
            autocomplete="off"
            hide-details
          />
          <div class="ar-config__hint mt-2">确认令牌有效至 {{ formatDateTime(fullResetConfirmation?.expires_at) }}，且仅限当前登录用户使用。</div>
        </VCardText>
        <VDivider />
        <VCardActions>
          <VBtn variant="text" :disabled="Boolean(dataActionLoading)" @click="closeFullReset">取消</VBtn>
          <VSpacer />
          <VBtn
            v-if="fullResetStage === 'prepare'"
            color="error"
            variant="tonal"
            :loading="dataActionLoading === 'full-prepare'"
            @click="prepareFullReset"
          >继续</VBtn>
          <VBtn
            v-else
            color="error"
            variant="flat"
            :loading="dataActionLoading === 'full-reset'"
            :disabled="fullResetPhrase !== '清空全部数据'"
            @click="confirmFullReset"
          >确认清空</VBtn>
        </VCardActions>
      </VCard>
    </VDialog>
    <VSnackbar v-model="actionFeedback.show" :color="actionFeedback.color">{{ actionFeedback.message }}</VSnackbar>
  </div>
</template>

<style scoped>

.ar-ui .ar-config__body.ar-config__body { flex: 1 1 auto; min-height: 0; display: flex; }
.ar-ui .ar-config__nav.ar-config__nav { width: 160px; flex: 0 0 160px; border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); background: rgba(var(--v-theme-on-surface), .02); min-height: 0; overflow-y: auto; scrollbar-width: none; }
.ar-ui .ar-config__nav-list.ar-config__nav-list { width: 100%; padding: 4px 0; background: transparent; }
.ar-nav-heading { padding: 8px 16px 4px; font-size: 10px; color: rgba(var(--v-theme-on-surface), .5); }
.ar-ui .ar-config__nav-item.ar-config__nav-item { margin: 2px 8px; min-height: 40px; height: 40px; }
.ar-ui .ar-config__content.ar-config__content { flex: 1 1 auto; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.ar-ui .ar-config__subtabs.ar-config__subtabs { flex: 0 0 auto; display: flex; padding: 3px; scrollbar-width: none; overscroll-behavior-inline: contain; -webkit-overflow-scrolling: touch; align-self: flex-start; max-width: calc(100% - 24px); margin: 8px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .03); }
.ar-ui .ar-config__subtabs.ar-config__subtabs::-webkit-scrollbar { display: none; }
.ar-ui .ar-config__subtab.ar-config__subtab { display: inline-flex; align-items: center; padding: 6px 14px; border: 0; border-radius: 8px; background: transparent; color: rgba(var(--v-theme-on-surface), .68); font-size: 13px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.ar-ui .ar-config__subtab--active.ar-config__subtab--active { background: rgba(var(--v-theme-on-surface), .08); color: rgba(var(--v-theme-on-surface), .92); }
.ar-ui .ar-config__window.ar-config__window { flex: 1 1 auto; min-height: 0; overflow-y: auto; scrollbar-width: none; overscroll-behavior: contain; -webkit-overflow-scrolling: touch; }
.ar-ui .ar-config__window.ar-config__window::-webkit-scrollbar { display: none; }
.ar-ui .ar-config__pane.ar-config__pane { min-height: 100%; padding: 14px 18px; }
.ar-ui .ar-config__pane--overview.ar-config__pane--overview { padding: 12px 16px; }
.ar-ui .ar-config__section-title.ar-config__section-title { color: rgba(var(--v-theme-on-surface), .88); font-size: 14px; font-weight: 600; margin-bottom: 10px; }
.ar-ui .ar-config__pipeline.ar-config__pipeline { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; padding: 10px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); }
.ar-ui .ar-config__step.ar-config__step { display: flex; align-items: center; gap: 7px; min-width: 0; font-size: 12px; font-weight: 500; }
.ar-ui .ar-config__step-copy.ar-config__step-copy { min-width: 0; display: flex; flex-direction: column; line-height: 1.25; }
.ar-ui .ar-config__step-copy.ar-config__step-copy span, .ar-config__step-copy small { overflow-wrap: anywhere; white-space: normal; }
.ar-ui .ar-config__step-copy.ar-config__step-copy small { color: rgba(var(--v-theme-on-surface), .55); font-size: 10px; font-weight: 400; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__overview-grid.ar-config__overview-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 8px; }
.ar-ui .ar-config__overview-panel.ar-config__overview-panel { min-width: 0; padding: 10px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); }
.ar-ui .ar-config__overview-panel--wide.ar-config__overview-panel--wide { grid-column: 1 / -1; }
.ar-ui .ar-config__panel-head.ar-config__panel-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; font-size: 13px; font-weight: 600; }
.ar-ui .ar-config__panel-head.ar-config__panel-head small { color: rgba(var(--v-theme-on-surface), .55); font-size: 11px; font-weight: 400; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__stats.ar-config__stats { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 4px; font-size: 12px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__stats.ar-config__stats strong { color: inherit; }
.ar-ui .ar-config__tag-row.ar-config__tag-row { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; max-height: 46px; overflow: hidden; }
.ar-ui .ar-config__metric-list.ar-config__metric-list { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 11px; }
.ar-ui .ar-config__metric-list.ar-config__metric-list span { display: inline-flex; gap: 4px; min-width: 0; overflow-wrap: anywhere; white-space: normal; }
.ar-ui .ar-config__metric-list.ar-config__metric-list b { color: rgba(var(--v-theme-on-surface), .62); font-weight: 500; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns > div { display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns > div + div { padding-left: 12px; border-left: 1px solid rgba(var(--v-theme-on-surface), .07); }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns small { color: rgba(var(--v-theme-on-surface), .55); margin-bottom: 2px; }
.ar-ui .ar-config__metric-columns.ar-config__metric-columns span { display: flex; justify-content: space-between; gap: 8px; overflow-wrap: anywhere; }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 8px; }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid > div { min-width: 0; display: flex; flex-direction: column; gap: 3px; font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid > div + div { padding-left: 12px; border-left: 1px solid rgba(var(--v-theme-on-surface), .07); }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid small, .ar-config__trace-sequence small { color: rgba(var(--v-theme-on-surface), .55); }
.ar-ui .ar-config__trace-grid.ar-config__trace-grid span { display: flex; justify-content: space-between; gap: 6px; overflow-wrap: anywhere; }
.ar-ui .ar-config__trace-sequence.ar-config__trace-sequence { display: flex; flex-wrap: wrap; gap: 3px 10px; margin-top: 8px; font-size: 10px; line-height: 1.4; }
.ar-ui .ar-config__trace-sequence.ar-config__trace-sequence small { flex: 0 0 100%; }
.ar-ui .ar-config__trace-sequence.ar-config__trace-sequence span { overflow-wrap: anywhere; }
.ar-ui .ar-config__trace-sequence--signals.ar-config__trace-sequence--signals span { color: rgba(var(--v-theme-on-surface), .72); }
.ar-ui .ar-config__judgment-tags.ar-config__judgment-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.ar-ui .ar-config__empty.ar-config__empty { color: rgba(var(--v-theme-on-surface), .48); font-size: 11px; }
.ar-ui .ar-config__source-errors.ar-config__source-errors { display: flex; align-items: flex-start; gap: 5px; margin-top: 6px; color: rgb(var(--v-theme-warning)); font-size: 10px; line-height: 1.35; }
.ar-ui .ar-config__overview-foot.ar-config__overview-foot { display: flex; align-items: center; gap: 7px; margin-top: 8px; color: rgba(var(--v-theme-on-surface), .62); font-size: 11px; }
.ar-ui .ar-config__overview-foot.ar-config__overview-foot .v-chip { margin-left: auto; }
.ar-ui .ar-config__basic-groups.ar-config__basic-groups { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; align-items: stretch; }
.ar-ui .ar-config__basic-group.ar-config__basic-group { padding: 12px 14px; border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .02); min-width: 0; }
.ar-ui .ar-config__basic-group--wide.ar-config__basic-group--wide { grid-column: 1 / -1; }
.ar-ui .ar-config__basic-head.ar-config__basic-head { display: flex; align-items: center; gap: 6px; margin-bottom: 10px; font-size: 13px; font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); }
.ar-config__group-icon, .ar-config__muted-icon { color: rgba(var(--v-theme-on-surface), .58); }
.ar-ui .ar-config__help-btn.ar-config__help-btn { width: 26px; min-width: 26px; height: 26px; color: rgba(var(--v-theme-on-surface), .52); }
.ar-config__slider-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 2px; font-size: 12px; color: rgba(var(--v-theme-on-surface), .68); }
.ar-config__slider-head strong { font-weight: 600; color: rgba(var(--v-theme-on-surface), .88); font-variant-numeric: tabular-nums; }
.ar-config__notify-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 10px; align-items: center; }
.ar-config__playback-strip { display: flex; align-items: flex-start; gap: 10px; padding: 8px 12px; border: 1px solid rgba(var(--v-theme-on-surface), .08); border-radius: 8px; background: rgba(var(--v-theme-on-surface), .025); }
.ar-config__playback-icon { flex: 0 0 auto; margin-top: 2px; }
.ar-config__playback-copy { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.ar-config__playback-head { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 12px; }
.ar-config__playback-msg { color: rgba(var(--v-theme-on-surface), .68); font-size: 12px; }
.ar-config__playback-meta { color: rgba(var(--v-theme-on-surface), .56); font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__mode-toggle.ar-config__mode-toggle { display: flex; width: 100%; height: 40px; min-height: 40px; padding: 3px; gap: 4px; border: 1px solid rgba(var(--v-theme-on-surface), .1); border-radius: 10px; background: rgba(var(--v-theme-on-surface), .03); }
.ar-config__row-badge { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 8px; border: 1px solid rgba(var(--v-theme-on-surface), .08); background: rgba(var(--v-theme-on-surface), .03); color: rgba(var(--v-theme-on-surface), .72); }
.ar-config__row-badge--danger { border-color: rgba(var(--v-theme-error), .25); background: rgba(var(--v-theme-error), .06); color: rgb(var(--v-theme-error)); }
.ar-ui .ar-config__library-select.ar-config__library-select :deep(.v-field__input) { min-height: 40px; flex-wrap: nowrap; overflow: hidden; height: 40px; max-height: 40px; padding-block: 0; }
.ar-ui .ar-config__library-select.ar-config__library-select :deep(.v-select__selection) { min-width: 0; max-width: 100%; flex: 0 1 auto; margin-block: 0; white-space: nowrap; }
.ar-ui .ar-config__select-summary-primary.ar-config__select-summary-primary { display: block; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.ar-ui .ar-config__select-summary-count.ar-config__select-summary-count { flex: 0 0 auto; margin-left: 6px; color: rgba(var(--v-theme-on-surface), .58); white-space: nowrap; }
.ar-ui .ar-config__hint.ar-config__hint { color: rgba(var(--v-theme-on-surface), .62); font-size: 12px; line-height: 1.5; }
.ar-ui .ar-config__prompt-list.ar-config__prompt-list { display: flex; flex-direction: column; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; overflow: hidden; }
.ar-ui .ar-config__prompt-row.ar-config__prompt-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 12px 14px; }
.ar-ui .ar-config__prompt-row.ar-config__prompt-row + .ar-config__prompt-row { border-top: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-ui .ar-config__prompt-copy.ar-config__prompt-copy { min-width: 0; }
.ar-ui .ar-config__prompt-title.ar-config__prompt-title { font-size: 13px; font-weight: 700; }
.ar-ui .ar-config__prompt-purpose.ar-config__prompt-purpose { margin-top: 2px; color: rgba(var(--v-theme-on-surface), .62); font-size: 12px; line-height: 1.45; }
.ar-ui .ar-config__prompt-summary.ar-config__prompt-summary { display: -webkit-box; margin-top: 5px; overflow: hidden; color: rgba(var(--v-theme-on-surface), .78); font-size: 12px; line-height: 1.45; overflow-wrap: anywhere; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.ar-ui .ar-config__fixed-rules.ar-config__fixed-rules { border-radius: 8px; overflow: hidden; }
.ar-ui .ar-config__rule-list.ar-config__rule-list { margin: 0; padding-left: 20px; color: rgba(var(--v-theme-on-surface), .72); font-size: 12px; line-height: 1.7; }
.ar-config__prompt-dialog.ar-config__prompt-dialog { display: flex; flex-direction: column; max-height: min(760px, calc(100dvh - 24px)); overflow: hidden; }
.ar-config__prompt-dialog-subtitle { white-space: normal; overflow-wrap: anywhere; }
.ar-config__prompt-dialog-body.ar-config__prompt-dialog-body { min-height: 0; overflow-y: auto; }
.ar-config__prompt-dialog-hint { margin-top: 8px; color: rgba(var(--v-theme-on-surface), .6); font-size: 12px; line-height: 1.5; }
.ar-ui .ar-config__data-actions.ar-config__data-actions { display: flex; flex-direction: column; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 8px; overflow: hidden; }
.ar-ui .ar-config__data-row.ar-config__data-row + .ar-config__data-row { border-top: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-ui .ar-config__data-row.ar-config__data-row > div { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.ar-ui .ar-config__data-row.ar-config__data-row strong { font-size: 13px; }
.ar-ui .ar-config__data-row.ar-config__data-row small { color: rgba(var(--v-theme-on-surface), .6); font-size: 11px; line-height: 1.4; overflow-wrap: anywhere; }
.ar-ui .ar-config__retention-grid.ar-config__retention-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
.ar-ui .ar-config__retention-item.ar-config__retention-item { min-width: 0; display: flex; flex-direction: column; gap: 5px; }
.ar-ui .ar-config__data-row.ar-config__data-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 12px 14px; }
.ar-ui .ar-config__data-row--danger.ar-config__data-row--danger { background: rgba(var(--v-theme-error), .025); }
.ar-ui .ar-config__danger-row.ar-config__danger-row { display: flex; align-items: center; justify-content: space-between; gap: 18px; padding: 12px 14px; border: 1px solid rgba(var(--v-theme-error), .32); border-radius: 10px; background: rgba(var(--v-theme-error), .045); }
.ar-ui .ar-config__danger-title.ar-config__danger-title { color: rgb(var(--v-theme-error)); font-size: 13px; font-weight: 700; }
.ar-ui .ar-config__actions.ar-config__actions { flex: 0 0 auto; padding: 10px 18px; }

.ar-config.ar-ui { container: ar-ui / inline-size; width: 100%; max-width: 100%; height: min(860px, calc(100dvh - 48px)); box-sizing: border-box; padding: 0; background: transparent; overflow: hidden; }
.ar-ui .ar-config__card.ar-config__card { width: 100%; height: 100%; min-height: 0; display: flex; flex-direction: column; overflow: hidden; border: 0; border-radius: 0; background: transparent; }
.ar-ui .ar-config__toolbar.ar-config__toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; background: transparent; }
.ar-ui .ar-config__toolbar.ar-config__toolbar :deep(.v-toolbar__content) { align-items: center; padding-block: 0; padding-right: 8px; }
.ar-config__toolbar-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 18px; font-weight: 600; line-height: 24px; }
.ar-config__toolbar-actions { display: flex; align-items: center; flex: 0 0 auto; gap: 4px; flex-wrap: nowrap; }
.ar-ui .ar-config__icon-btn.ar-config__icon-btn { flex: 0 0 40px; width: 40px; min-width: 40px; height: 40px; }
.ar-toolbar-switch-group { display: inline-flex; align-items: center; flex: 0 0 auto; gap: 6px; white-space: nowrap; }
.ar-toolbar-switch-label { font-size: 12px; }
.ar-ui .ar-toolbar-switch.ar-toolbar-switch { flex: 0 0 auto; width: auto; align-self: center; margin-block: 0; padding-block: 0; }
.ar-progress-slot { height: 2px; flex: 0 0 2px; overflow: hidden; }
.ar-ui .ar-form-grid.ar-form-grid { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 12px; margin: 0; align-items: start; }
.ar-ui .ar-form-cell.ar-form-cell { padding: 0; min-width: 0; width: auto; max-width: 100%; flex: none; grid-column: span 12; }
.ar-ui .ar-form-cell.ar-form-cell--3 { grid-column: span 3; }
.ar-ui .ar-form-cell.ar-form-cell--4 { grid-column: span 4; }
.ar-ui .ar-form-cell.ar-form-cell--6 { grid-column: span 6; }
.ar-ui .ar-form-cell.ar-form-cell--8 { grid-column: span 8; }
.ar-switch-group { border: 1px solid rgba(var(--v-theme-on-surface), .07); border-radius: 8px; background: rgba(var(--v-theme-on-surface), .02); }
.ar-switch-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 16px; padding: 4px 12px; font-size: 13px; }
.ar-switch-row + .ar-switch-row { border-top: 1px solid rgba(var(--v-theme-on-surface), .07); }
.ar-ui .ar-switch-row :deep(.v-switch) { width: auto; flex: none; justify-self: end; }
.ar-config__section-head { display: flex; align-items: center; justify-content: flex-start; gap: 6px; }
.ar-config__section-head--between, .ar-config__overview-title { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.ar-config__step-number { display: grid; place-items: center; flex: 0 0 24px; height: 24px; border: 1px solid rgba(var(--v-theme-on-surface), .12); border-radius: 50%; font-size: 11px; font-variant-numeric: tabular-nums; }
.ar-ui .ar-config__mode-btn.ar-config__mode-btn { flex: 1 1 0; min-width: 0; height: 32px; min-height: 32px; border-radius: 7px; }
.ar-config__select-summary { display: inline-flex; align-items: center; gap: 4px; min-width: 0; max-width: 100%; white-space: nowrap; }
.ar-config__prompt-dialog-body, .ar-ui .ar-config__nav.ar-config__nav, .ar-ui .ar-config__window.ar-config__window { scrollbar-width: none; }
.ar-config__prompt-dialog-body::-webkit-scrollbar, .ar-config__nav::-webkit-scrollbar, .ar-config__window::-webkit-scrollbar { display: none; }

@media (max-width: 760px) {
  .ar-config.ar-ui { height: min(860px, calc(100dvh - 16px)); }
  .ar-config__icon, .ar-nav-heading { display: none; }
  .ar-config__toolbar-title { margin-left: 12px; font-size: 16px; }
  .ar-ui .ar-config__body.ar-config__body { flex-direction: column; }
  .ar-ui .ar-config__nav.ar-config__nav { width: 100%; flex: 0 0 auto; border-right: 0; border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); overflow-x: auto; overflow-y: hidden; }
  .ar-ui .ar-config__nav-list.ar-config__nav-list { display: flex; flex-wrap: nowrap; gap: 4px; min-width: max-content; padding: 4px 8px; }
  .ar-ui .ar-config__nav-item.ar-config__nav-item { flex: 0 0 auto; min-width: 96px; margin: 0; padding-inline: 10px; }
  .ar-ui .ar-config__subtabs.ar-config__subtabs { overflow-x: auto; }
  .ar-ui .ar-config__window.ar-config__window { overflow-y: auto; }
  .ar-ui .ar-form-cell.ar-form-cell { grid-column: span 12; }
  .ar-ui .ar-config__basic-groups.ar-config__basic-groups, .ar-config__notify-row { grid-template-columns: 1fr; }
  .ar-ui .ar-config__pipeline.ar-config__pipeline { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__overview-grid.ar-config__overview-grid { grid-template-columns: 1fr; }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid > div + div, .ar-ui .ar-config__metric-columns.ar-config__metric-columns > div + div { padding-left: 0; border-left: 0; }
  .ar-ui .ar-config__retention-grid.ar-config__retention-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__prompt-row.ar-config__prompt-row, .ar-ui .ar-config__data-row.ar-config__data-row { grid-template-columns: auto minmax(0, 1fr); }
  .ar-ui .ar-config__prompt-row.ar-config__prompt-row > .v-btn, .ar-ui .ar-config__data-row.ar-config__data-row > .v-btn { grid-column: 2; justify-self: end; }
  .ar-ui .ar-config__danger-row.ar-config__danger-row { align-items: flex-start; flex-direction: column; }
  .ar-ui .ar-config__mode-toggle.ar-config__mode-toggle { flex-direction: row; }
}
@container ar-ui (max-width: 760px) {
  .ar-ui .ar-config__body.ar-config__body { flex-direction: column; }
  .ar-ui .ar-config__nav.ar-config__nav { width: 100%; flex: 0 0 auto; border-right: 0; border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); overflow-x: auto; overflow-y: hidden; }
  .ar-ui .ar-config__nav-list.ar-config__nav-list { display: flex; flex-wrap: nowrap; gap: 4px; min-width: max-content; padding: 4px 8px; }
  .ar-ui .ar-config__nav-item.ar-config__nav-item { flex: 0 0 auto; min-width: 96px; margin: 0; padding-inline: 10px; }
  .ar-ui .ar-config__subtabs.ar-config__subtabs { overflow-x: auto; }
  .ar-ui .ar-config__window.ar-config__window { overflow-y: auto; }
  .ar-ui .ar-form-cell.ar-form-cell { grid-column: span 12; }
  .ar-ui .ar-config__basic-groups.ar-config__basic-groups, .ar-config__notify-row { grid-template-columns: 1fr; }
  .ar-ui .ar-config__pipeline.ar-config__pipeline { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__overview-grid.ar-config__overview-grid { grid-template-columns: 1fr; }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-ui .ar-config__trace-grid.ar-config__trace-grid > div + div, .ar-ui .ar-config__metric-columns.ar-config__metric-columns > div + div { padding-left: 0; border-left: 0; }
  .ar-ui .ar-config__retention-grid.ar-config__retention-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-config__icon, .ar-nav-heading { display: none; }
  .ar-config__toolbar-title { margin-left: 12px; font-size: 16px; }
}
@media (max-width: 390px) {
  .ar-ui .ar-config__pane.ar-config__pane { padding: 12px; }
  .ar-ui .ar-config__retention-grid.ar-config__retention-grid, .ar-ui .ar-config__metric-columns.ar-config__metric-columns, .ar-ui .ar-config__trace-grid.ar-config__trace-grid { grid-template-columns: 1fr; }
  .ar-ui .ar-config__actions.ar-config__actions { padding-inline: 12px; }
}
@media (max-height: 800px) { .ar-ui .ar-config__window.ar-config__window { overflow-y: auto; } }
</style>
