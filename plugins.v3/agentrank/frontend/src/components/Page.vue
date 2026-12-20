<script setup>
import { isApiRequestCancellation } from './api'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useAgentRankState } from './useAgentRankState'
import AgentAnalysisDialog from './AgentAnalysisDialog.vue'
import CriticChatDialog from './CriticChatDialog.vue'
import FeedbackCommentDialog from './FeedbackCommentDialog.vue'
import PendingConfirmations from './PendingConfirmations.vue'
import RecommendationActions from './RecommendationActions.vue'
import RecommendationEvidence from './RecommendationEvidence.vue'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  nativeSubscribe: { type: Function, default: null },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
  showClose: { type: Boolean, default: true },
  show_switch: { type: Boolean, default: true },
  surface: { type: String, default: 'detail' },
})
const emit = defineEmits(['switch', 'close', 'layout'])
const state = useAgentRankState(props.api, props.pluginId)

const activeTab = ref('board')
const viewMode = ref(props.surface === 'discovery' ? 'discovery' : 'detail')
const selectedIndex = ref(0)
const contentPane = ref(null)
const focusedAnalysis = ref(null)
const analysisLoading = ref(false)
const analysisError = ref(null)
const analysisRetry = ref(0)
const analysisRequests = new Map()
const criticContext = ref('')
const moreMenu = ref(false)
const snackbar = ref({ show: false, message: '', color: 'success' })
const historyPage = ref(1)
const boardHistoryPage = ref(1)
const initialized = ref(false)
const pageRefreshing = ref(false)
const expandedHistoryKeys = ref(new Set())
const expandedBoardHistoryKeys = ref(new Set())
const tagDrafts = reactive({ positive: '', negative: '' })
const analysisDialog = ref(false)
const commentDialog = ref(false)
const criticDialog = ref(false)
const pendingDialog = ref(false)
const selectedAnalysisItem = ref(null)
const selectedJudgment = ref(null)
const historyPageSize = 10
const boardHistoryPageSize = 10
const recommendationCards = ref([])
let conversationStatusTimer = null
let runProgressTimer = null
let exposureObserver = null
let pageUnmounted = false

const recommendations = computed(() => state.board.value?.recommendations?.slice(0, 5) || [])
const selectedItem = computed(() => recommendations.value[selectedIndex.value] || null)
const heroImage = computed(() => selectedItem.value?.backdrop_path || selectedItem.value?.poster_path || '')
const agentName = computed(() => state.agentDisplayName.value || '克里斯蒂娜')
const criticUnreadCount = computed(() => Number(state.conversationStatus.value?.unread_count || 0))
const archiveEntries = computed(() => state.overview.value?.archive?.entries || [])
const historyPages = computed(() => Math.max(1, Math.ceil((state.historyMeta.value.total || 0) / historyPageSize)))
const boardHistoryPages = computed(() => Math.max(1, Math.ceil((state.boardHistoryMeta.value.total || 0) / boardHistoryPageSize)))
const positiveTags = computed(() => state.profile.value?.tags || [])
const negativeTags = computed(() => state.profile.value?.negative_tags || [])
const archivedProfileTags = computed(() => state.profile.value?.archived_profile_tags || [])
const questioningStateMeta = computed(() => ({
  exploring: { text: '探索中', color: 'info', icon: 'mdi-compass-outline' },
  stabilizing: { text: '趋于稳定', color: 'primary', icon: 'mdi-chart-timeline-variant-shimmer' },
  low_interruption: { text: '低打扰', color: 'success', icon: 'mdi-bell-sleep-outline' },
}[state.profile.value?.questioning_state] || { text: '探索中', color: 'info', icon: 'mdi-compass-outline' }))
const profileStats = computed(() => [
  { label: '播放样本', value: state.profile.value?.playback_count || 0, suffix: '条', icon: 'mdi-database-check-outline' },
  { label: '偏好标签', value: positiveTags.value.length, suffix: '个', icon: 'mdi-heart-outline' },
  { label: '避雷标签', value: negativeTags.value.length, suffix: '个', icon: 'mdi-shield-alert-outline' },
])
const boardMatchTags = computed(() => {
  const counts = new Map()
  recommendations.value.forEach(item => {
    const tags = item.match_tags || []
    tags.forEach(tag => counts.set(tag, (counts.get(tag) || 0) + 1))
  })
  return [...counts.entries()]
    .sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'zh-CN'))
    .slice(0, 10)
    .map(([tag, count]) => ({ tag, count }))
})
const profileRunId = computed(() => String(state.profile.value?.run_id || '').slice(0, 8) || '—')
const tasteSpectrum = computed(() => {
  const hits = new Map(boardMatchTags.value.map(item => [item.tag, item.count]))
  const tags = [...new Set([...positiveTags.value, ...negativeTags.value, ...hits.keys()])]
  const maxCount = Math.max(1, ...hits.values())
  return tags.map(tag => ({
    tag, count: hits.get(tag) || 0,
    width: (hits.get(tag) || 0) / maxCount * 100,
    negative: negativeTags.value.includes(tag),
    positive: positiveTags.value.includes(tag),
  }))
})

function selectItem(index) {
  selectedIndex.value = Math.max(0, Math.min(index, recommendations.value.length - 1))
  const item = selectedItem.value
  if (item) void state.recordRecommendationDetailOpened(item.candidate_id)
}
function switchView() {
  viewMode.value = viewMode.value === 'discovery' ? 'detail' : 'discovery'
  if (viewMode.value === 'discovery') activeTab.value = 'board'
  void nextTick(() => { if (contentPane.value) contentPane.value.scrollTop = 0 })
}
function openWorkbench(tab = 'board') {
  viewMode.value = 'detail'
  activeTab.value = tab
  void nextTick(() => { if (contentPane.value) contentPane.value.scrollTop = 0 })
  if (tab === 'board' && selectedItem.value) void state.recordRecommendationDetailOpened(selectedItem.value.candidate_id)
}
function openEvidenceComment(judgment) {
  if (!selectedItem.value?.analysis_id) return
  selectedAnalysisItem.value = selectedItem.value
  openAnalysisComment(judgment)
}
function discussSelected() {
  const item = selectedItem.value
  criticContext.value = item ? '聊聊《' + item.title + '》，为什么把它排在第 ' + (item.rank || selectedIndex.value + 1) + ' 名？' : ''
  criticDialog.value = true
}
function handleFilmstripKey(event) {
  if (viewMode.value !== 'discovery' || !recommendations.value.length || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  if ([analysisDialog, commentDialog, criticDialog, pendingDialog, moreMenu].some(dialog => dialog.value)) return
  if (event.target?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="dialog"], [role="menu"]')) return
  if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return
  event.preventDefault()
  selectItem((selectedIndex.value + (event.key === 'ArrowRight' ? 1 : -1) + recommendations.value.length) % recommendations.value.length)
  void nextTick(() => {
    const card = recommendationCards.value[selectedIndex.value]
    if (card?.scrollIntoView) card.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  })
}

function historyWaterfall(run) {
  const stages = historyStages(run)
  const durations = stages.map(stage => {
    const ms = Number(run?.metrics?.stage_ms?.[stage.key])
    return Number.isFinite(ms) && ms > 0 ? ms : 0
  })
  const total = durations.reduce((sum, ms) => sum + ms, 0)
  return stages.map((stage, index) => ({ ...stage, proportion: total > 0 ? durations[index] / total * 100 : 0, index }))
}
const detailStats = computed(() => [
  { label: '榜单条目', value: recommendations.value.length, suffix: '部', icon: 'mdi-format-list-numbered' },
  { label: '画像样本', value: state.profile.value?.playback_count || 0, suffix: '条', icon: 'mdi-account-heart-outline' },
  { label: '忽略归档', value: archiveEntries.value.length, suffix: '部', icon: 'mdi-archive-outline' },
])
function healthCoverageText(health) {
  return ({ none: '尚无归因样本', partial: '部分阶段已覆盖', complete: '链路已覆盖' }[health?.attribution_coverage] || '归因状态未评估')
}

const statusMetaFor = status => ({
  idle: { text: '待生成', color: 'default' },
  running: { text: '运行中', color: 'primary' },
  success: { text: '已完成', color: 'success' },
  sample_insufficient: { text: '样本不足', color: 'warning' },
  candidate_insufficient: { text: '候选不足', color: 'warning' },
  recommendation_incomplete: { text: '榜单不足', color: 'warning' },
  recommendation_degraded: { text: '降级榜单', color: 'warning' },
  agent_failed: { text: 'Agent失败', color: 'error' },
  validation_failed: { text: '校验失败', color: 'error' },
  subscription_partial_failed: { text: '部分订阅失败', color: 'warning' },
  profile_agent_failed: { text: '画像生成失败', color: 'error' },
  profile_validation_failed: { text: '画像校验失败', color: 'error' },
  policy_failed: { text: '策略生成失败', color: 'error' },
  policy_superseded: { text: '策略已过期', color: 'warning' },
  candidate_failed: { text: '候选采集失败', color: 'error' },
  candidate_filter_failed: { text: '候选过滤失败', color: 'error' },
  candidate_snapshot_failed: { text: '候选快照失败', color: 'error' },
  ranking_agent_failed: { text: '排序生成失败', color: 'error' },
  ranking_validation_failed: { text: '排序校验失败', color: 'error' },
  ranking_save_failed: { text: '榜单保存失败', color: 'error' },
  runtime_exception: { text: '运行异常', color: 'error' },
  }[status] || { text: '运行异常', color: 'error' })

const historyStageLabels = {
  probe: '依赖探测',
  playback_snapshot: '冻结播放',
  policy: '确定策略',
  profile: '生成画像',
  retrieval: 'Agent策划检索',
  candidate: '冻结候选',
  ranking: 'Agent排序',
  save: '保存榜单',
}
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
}
const historySourceLabels = {
  douban: '豆瓣', tmdb: 'TMDB', tmdb_movies: 'TMDB电影', tmdb_tv: 'TMDB剧集',
  tmdb_recommend: 'TMDB相关', bangumi: 'Bangumi', anilist: 'AniList',
}
const historyExclusionLabels = {
  invalid_or_unrecognized: '未识别', watched: '已观看', watched_completed: '已看完', library: '已入库',
  subscribed: '已订阅', disliked: '已点踩', archived: '已忽略', negative_keyword: '排除词',
  ambiguous_playback_count: '播放次数误写为看完次数',
  unsupported_playback_claim: '观看经历无法回溯',
}
const profileCacheReasonLabels = {
  disabled: '缓存已关闭',
  forced_rebuild: '本轮强制重建',
  missing: '没有可复用画像',
  profile_schema_changed: '画像结构已升级',
  retrieval_resolution_changed: '检索规则已升级',
  playback_changed: '播放记录已变化',
}
const rankingFallbackReasonLabels = {
  ranking_agent_failed: '排序调用失败',
  ranking_validation_failed: '排序格式失败',
  refill_agent_failed: '补选调用失败',
  refill_validation_failed: '补选格式失败',
  refill_insufficient: '补选数量不足',
  ranking_insufficient: '排序数量不足',
}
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
}
const historyAgentStageLabels = {
  profile: '画像',
  retrieval: '检索策划',
  ranking: '排序',
  refill: '补选',
}
const historyAgentStatusLabels = {
  completed: '完成',
  validation_failed: '校验失败',
  failed: '调用失败',
  pending: '未完成',
}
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
}
const historyAgentRepairKindLabels = {
  transport: '传输修正',
  protocol: '协议修正',
  schema: '结构修正',
  submission: '提交修正',
  output: '输出修正',
}
const historyAgentSourceLabels = {
  agent_tokens: 'Agent Tokens',
  moviepilot_system: 'MoviePilot 系统',
  mixed: '混合来源',
  unknown: '来源未返回',
}
const historyTriggerLabels = {
  manual: '手动刷新',
  schedule: '周期运行',
  startup: '启动补偿',
  feedback: '反馈变化',
  exposure: '曝光后轮换',
  unknown: '未记录',
  legacy_snapshot: '历史兼容快照',
}

const tabs = [
  { key: 'board', title: '推荐榜单', icon: 'mdi-format-list-numbered' },
  { key: 'profile', title: '用户画像', icon: 'mdi-account-heart-outline' },
  { key: 'archive', title: '忽略归档', icon: 'mdi-archive-outline' },
  { key: 'history', title: '运行历史', icon: 'mdi-history' },
  { key: 'board-history', title: '历史榜单', icon: 'mdi-view-list-outline' },
]

function formatTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '时间未知' : date.toLocaleString()
}

function mediaTypeLabel(value) {
  return ({ movie: '电影', tv: '剧集', anime: '动漫' })[value] || '其他类型'
}

function fitScoreValue(item) {
  const rawScore = item?.fit_score
  if (rawScore === null || rawScore === undefined || rawScore === '') return null
  const score = Number(rawScore)
  return Number.isFinite(score) && score >= 0 && score <= 100 ? Math.round(score) : null
}

function fitScoreText(item) {
  const score = fitScoreValue(item)
  return score === null ? '—' : `${score}分`
}

function fitScoreColor(item) {
  const score = fitScoreValue(item)
  if (score === null) return 'default'
  if (score >= 85) return 'success'
  if (score >= 70) return 'primary'
  return 'warning'
}

function historyKey(run) { return `${run?.run_id || ''}:${run?.finished_at || run?.started_at || ''}` }
function isHistoryExpanded(run) { return expandedHistoryKeys.value.has(historyKey(run)) }
function toggleHistory(run) {
  const key = historyKey(run)
  const next = new Set(expandedHistoryKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedHistoryKeys.value = next
}
function boardHistoryKey(item) {
  const board = item?.board || {}
  return `${board.run_id || ''}:${board.generated_at || ''}`
}
function boardHistoryBoard(item) { return item?.board || {} }
function boardHistoryRun(item) { return item?.run || {} }
function isBoardHistoryExpanded(item) { return expandedBoardHistoryKeys.value.has(boardHistoryKey(item)) }
function toggleBoardHistory(item) {
  const key = boardHistoryKey(item)
  const next = new Set(expandedBoardHistoryKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedBoardHistoryKeys.value = next
}
function formatDuration(value) {
  const ms = Number(value)
  if (!Number.isFinite(ms) || ms < 0) return '—'
  if (ms < 1000) return `${Math.round(ms)}毫秒`
  const totalSeconds = Math.round(ms / 1000)
  if (totalSeconds < 60) return `${totalSeconds}秒`
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return seconds ? `${minutes}分${seconds}秒` : `${minutes}分钟`
}
function historyStages(run) {
  const metrics = run?.metrics || {}
  return (Array.isArray(metrics.stage_order) && metrics.stage_order.length ? metrics.stage_order : Object.keys(historyStageLabels)).map(key => ({
    key,
    title: historyStageLabels[key] || '其他阶段',
    status: historyStageStatusLabels[metrics.stage_status?.[key]] || '未记录',
    duration: formatDuration(metrics.stage_ms?.[key]),
    failed: /failed|error|insufficient|validation/i.test(String(metrics.stage_status?.[key] || '')),
  }))
}
function translateHistoryError(value) {
  let text = String(value || '')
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
    .replace(/Agent did not produce text output/gi, 'Agent 输出不是文本')
  return text
}
function historyErrorText(run) {
  const errors = Array.isArray(run?.errors) ? run.errors : []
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
  const sources = run?.metrics?.candidate_source_counts || run?.metrics?.fetched_source_counts || {}
  return Object.entries(sources).map(([key, value]) => `${historySourceLabels[key] || '其他来源'} ${value}`).join('、') || '无来源统计'
}
function historyExclusionText(run) {
  const exclusions = run?.metrics?.candidate_exclusion_counts || {}
  return Object.entries(exclusions).map(([key, value]) => `${historyExclusionLabels[key] || '其他排除原因'} ${value}`).join('、') || '无'
}
function historyPlaybackStatus(value) {
  return ({ ready: '已就绪', cached: '使用缓存', disabled: '已停用', error: '失败', transient_error: '临时错误' })[value] || '状态未知'
}
function historyCandidateTimingText(run) {
  const metrics = run?.metrics || {}
  const parts = [
    ['召回', metrics.candidate_recall_ms],
    ['标准化', metrics.candidate_normalize_ms],
    ['识别', metrics.candidate_recognition_ms],
    ['筛选', metrics.candidate_filter_ms],
    ['快照', metrics.candidate_snapshot_ms],
  ].filter(([, value]) => Number.isFinite(Number(value)))
  return parts.length ? parts.map(([label, value]) => `${label} ${formatDuration(value)}`).join('；') : '未记录'
}
function historyCandidateProcessingText(run) {
  const counts = run?.metrics?.candidate_processing_counts || {}
  const parts = [
    ['召回', counts.raw],
    ['识别输入', counts.recognition_input],
    ['识别成功', counts.recognized],
    ['最终入选', counts.accepted],
  ].filter(([, value]) => Number.isFinite(Number(value)))
  return parts.length ? parts.map(([label, value]) => `${label} ${value} 条`).join('；') : '未记录'
}
function historyProfileCacheText(run) {
  const metrics = run?.metrics || {}
  if (metrics.profile_cache_status === 'hit') return '命中，复用现有画像'
  const reason = profileCacheReasonLabels[metrics.profile_cache_miss_reason]
  if (reason) return `未命中，${reason}`
  return metrics.profile_cache_status ? '未命中，原因未记录' : '未记录'
}
function historyPolicyText(run) {
  const metrics = run?.metrics || {}
  const version = String(metrics.policy_version || '').trim()
  if (!version) return '未记录'
  return `${version}；记忆版本 ${Number(metrics.policy_memory_revision || 0)}；证据 ${Number(metrics.policy_evidence_count || 0)} 项`
}
function historyAgentCalls(run) {
  const calls = Array.isArray(run?.metrics?.agent_provenance) ? run.metrics.agent_provenance : []
  return calls.map((item, index) => {
    const provider = String(item?.selected_provider_name || item?.provider || '').trim()
    const model = String(item?.model || '').trim()
    const source = String(item?.source || 'unknown').trim()
    const status = String(item?.status || 'pending').trim()
    const failureClass = String(item?.failure_class || '').trim()
    const repairKind = String(item?.repair_kind || '').trim()
    const attempt = Number(item?.attempt || 1)
    const modelCalls = Number(item?.model_call_count || 0)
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
    .map(item => `${item.provider} · ${item.model}`)
  const uniqueCallLabels = [...new Set(callLabels)]
  if (uniqueCallLabels.length) return uniqueCallLabels.join(' / ')
  const provider = String(run?.metrics?.agent_provider || '').trim()
  const model = String(run?.metrics?.agent_model || '').trim()
  if (model && model !== 'unknown') return provider ? `${provider} · ${model}` : model
  return '模型来源未返回'
}
function historyRankingText(run) {
  const metrics = run?.metrics || {}
  const valid = Number(metrics.ranking_valid_count)
  const reserve = Number(metrics.ranking_reserve_count)
  const refill = Number(metrics.refill_agent_calls || 0)
  const fallback = Number(metrics.ranking_fallback_count || 0)
  const fallbackReason = rankingFallbackReasonLabels[metrics.ranking_fallback_reason] || '安全候选补位'
  if (!Number.isFinite(valid)) return '未记录'
  return `校验通过 ${valid} 条；备用 ${Number.isFinite(reserve) ? reserve : 0} 条；补选 ${refill} 次${fallback ? `；保底 ${fallback} 条（${fallbackReason}）` : ''}`
}
function historyValidationDropText(run) {
  const summarize = values => {
    if (!Array.isArray(values) || !values.length) return ''
    const counts = new Map()
    values.forEach(value => {
      const code = String(value || '').trim()
      if (code) counts.set(code, (counts.get(code) || 0) + 1)
    })
    return [...counts.entries()]
      .map(([code, count]) => `${historyValidationDropLabels[code] || '其他校验原因'} ${count}`)
      .join('、')
  }
  const initial = summarize(run?.metrics?.validation_drops)
  const refill = summarize(run?.metrics?.refill_drops)
  const parts = []
  if (initial) parts.push(`首轮：${initial}`)
  if (refill) parts.push(`补选：${refill}`)
  return parts.join('；') || '无'
}
function historySelectionSourceText(run) {
  const metrics = run?.metrics || {}
  const counts = metrics.selection_source_counts || {}
  const agent = Number(metrics.agent_selected_count ?? counts.agent ?? 0)
  const fallback = Number(metrics.safe_fallback_selected_count ?? counts.safe_fallback ?? 0)
  return `Agent 选择 ${agent} 条；安全补位 ${fallback} 条`
}
function historyTriggerText(entry) {
  const value = String(entry?.trigger_reason || '').trim()
  return historyTriggerLabels[value] || value || '未记录'
}
function historyTournamentText(run) {
  const metrics = run?.metrics || {}
  const batches = Number(metrics.preliminary_batch_count || 0)
  const cacheHits = Number(metrics.judgment_card_cache_hit_count ?? metrics.preliminary_cache_hit_count ?? 0)
  const failed = Number(metrics.preliminary_failed_count || 0)
  return `初赛 ${batches} 批；缓存命中 ${cacheHits} 批；失败 ${failed} 批`
}
function historyTournamentTimingText(run) {
  const metrics = run?.metrics || {}
  return `初赛 ${formatDuration(metrics.preliminary_ms)}；决赛 ${formatDuration(metrics.final_ms)}`
}
function historyRepairText(run) {
  const metrics = run?.metrics || {}
  const repairs = Number(metrics.agent_repair_count || 0)
  const finalRetries = Number(metrics.final_retry_count || 0)
  return `结构修正 ${repairs} 次；决赛重试 ${finalRetries} 次`
}
function historyAgentOutcomeText(run) {
  const metrics = run?.metrics || {}
  const firstPass = Number(metrics.agent_first_pass_success_count || 0)
  const repaired = Number(metrics.agent_repair_success_count || 0)
  const failed = Number(metrics.agent_terminal_failure_count || 0)
  return `首轮成功 ${firstPass} 次；修正成功 ${repaired} 次；终止失败 ${failed} 次`
}
function historyDegradeSourceText(run) {
  const metrics = run?.metrics || {}
  const fallbackCount = Number(metrics.ranking_fallback_count || 0)
  const failedBatches = Number(metrics.preliminary_failed_count || 0)
  const safeFillCount = Number(metrics.preliminary_safe_fill_count || 0)
  if (fallbackCount > 0 || run?.status === 'recommendation_degraded') {
    const reason = rankingFallbackReasonLabels[metrics.ranking_fallback_reason] || '安全候选补位'
    return `安全降级：${reason}`
  }
  if (failedBatches > 0 || safeFillCount > 0) {
    return `部分成功：失败批次补位 ${safeFillCount} 条`
  }
  const inputSource = metrics.final_input_source === 'cached_judgments' ? '复用判断卡' : '本轮判断卡'
  return `完整成功：${inputSource}`
}

async function initialize() {
  try {
    await state.loadOptions()
    if (state.selectedProfileId.value) {
      await Promise.all([
        state.loadProfileData(),
        state.loadRunProgress(),
        state.loadPendingCenter(),
        state.loadConversationStatus(),
      ])
      const progress = state.runProgress.value
      if (!progress?.active && progress?.run_id && state.board.value?.run_id !== progress.run_id) {
        await state.loadProfileData(state.selectedProfileId.value, { force: true })
      }
    }
  } catch (_) {
    // 共享状态承载错误。
  } finally {
    initialized.value = true
    scheduleConversationStatusPoll()
    scheduleRunProgressPoll(1000, true)
  }
}

function stopConversationStatusPoll() {
  if (conversationStatusTimer) window.clearTimeout(conversationStatusTimer)
  conversationStatusTimer = null
}

function scheduleConversationStatusPoll() {
  stopConversationStatusPoll()
  if (pageUnmounted || !initialized.value || !state.selectedProfileId.value) return
  const delay = state.conversationStatus.value?.has_pending ? 2000 : 15000
  conversationStatusTimer = window.setTimeout(pollConversationStatus, delay)
}

async function pollConversationStatus() {
  stopConversationStatusPoll()
  try { await state.loadConversationStatus() } catch (_) { /* 轻量状态错误不打断主页面。 */ }
  scheduleConversationStatusPoll()
}

function stopRunProgressPoll() {
  if (runProgressTimer) window.clearTimeout(runProgressTimer)
  runProgressTimer = null
}

function scheduleRunProgressPoll(delay = 1000, force = false) {
  stopRunProgressPoll()
  if (
    pageUnmounted
    || !initialized.value
    || !state.selectedProfileId.value
    || (!force && !state.runProgress.value?.active)
  ) return
  runProgressTimer = window.setTimeout(pollRunProgress, delay)
}

async function pollRunProgress() {
  stopRunProgressPoll()
  const profileId = state.selectedProfileId.value
  const wasActive = Boolean(state.runProgress.value?.active)
  try {
    const progress = await state.loadRunProgress(profileId)
    if (wasActive && !progress?.active && state.selectedProfileId.value === profileId) {
      await state.loadProfileData(profileId, { force: true })
      if (activeTab.value === 'history') await state.loadHistory(historyPage.value, historyPageSize)
      if (activeTab.value === 'board-history') await state.loadBoardHistory(boardHistoryPage.value, boardHistoryPageSize)
      const completed = ['success', 'recommendation_incomplete', 'recommendation_degraded'].includes(progress?.status)
      snackbar.value = {
        show: true,
        message: progress?.message || (completed ? '榜单生成已完成' : '榜单生成未完成'),
        color: completed ? 'success' : 'error',
      }
    }
  } catch (_) {
    scheduleRunProgressPoll(2000, true)
    return
  }
  scheduleRunProgressPoll()
}

async function refreshPageData() {
  if (pageRefreshing.value) return
  pageRefreshing.value = true
  const profileId = state.selectedProfileId.value
  try {
    await state.loadOptions({ force: true })
    if (pageUnmounted || state.selectedProfileId.value !== profileId) return
    if (profileId) {
      await Promise.all([
        state.loadProfileData(profileId, { force: true }),
        state.loadRunProgress(profileId),
        state.loadPendingCenter(),
        state.loadConversationStatus(),
      ])
      if (pageUnmounted || state.selectedProfileId.value !== profileId) return
      if (activeTab.value === 'history') await state.loadHistory(historyPage.value, historyPageSize)
      if (activeTab.value === 'board-history') await state.loadBoardHistory(boardHistoryPage.value, boardHistoryPageSize)
    }
    if (pageUnmounted || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: '页面数据已刷新', color: 'success' }
    scheduleRunProgressPoll()
  } catch (error) {
    if (isApiRequestCancellation(error) || pageUnmounted || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: error?.message || '页面数据刷新失败', color: 'error' }
  } finally {
    pageRefreshing.value = false
  }
}

async function handleRefresh() {
  if (state.isRunning.value || state.loading.action || !state.selectedProfileId.value) return
  const profileId = state.selectedProfileId.value
  try {
    const result = await state.refresh()
    if (!result || pageUnmounted || state.selectedProfileId.value !== profileId) return
    snackbar.value = {
      show: true,
      message: result?.message || '榜单生成已开始',
      color: 'success',
    }
    scheduleRunProgressPoll(250)
  } catch (error) {
    if (isApiRequestCancellation(error) || pageUnmounted || state.selectedProfileId.value !== profileId) return
    snackbar.value = { show: true, message: error?.message || '榜单生成启动失败', color: 'error' }
  }
}

async function runAction(action, successMessage) {
  try {
    const result = await action()
    snackbar.value = { show: true, message: result?.message || successMessage, color: 'success' }
  } catch (error) {
    if (isApiRequestCancellation(error)) return
    snackbar.value = { show: true, message: error?.message || '操作失败', color: 'error' }
  }
}

async function changeHistoryPage(page) {
  historyPage.value = page
  try { await state.loadHistory(page, historyPageSize) } catch (_) { /* 错误已保存 */ }
}

async function changeBoardHistoryPage(page) {
  boardHistoryPage.value = page
  try { await state.loadBoardHistory(page, boardHistoryPageSize) } catch (_) { /* 错误已保存 */ }
}

async function addProfileTag(kind) {
  const tag = String(tagDrafts[kind] || '').trim()
  if (!tag) return
  await runAction(
    () => state.updateProfileTag(kind, 'add', tag),
    kind === 'positive' ? '偏好标签已添加' : '避雷标签已添加',
  )
  tagDrafts[kind] = ''
}

async function removeProfileTag(kind, tag) {
  await runAction(
    () => state.updateProfileTag(kind, 'remove', tag),
    kind === 'positive' ? '偏好标签已归档' : '避雷标签已归档',
  )
}

async function restoreProfileTag(item) {
  await runAction(
    () => state.updateProfileTag(item.kind, 'restore', item.tag),
    item.kind === 'positive' ? '偏好标签已恢复' : '避雷标签已恢复',
  )
}

function openAnalysis(item) {
  void state.recordRecommendationDetailOpened(item?.candidate_id)
  selectedAnalysisItem.value = item
  selectedJudgment.value = null
  analysisDialog.value = true
}

function stopExposureObserver() {
  if (exposureObserver) exposureObserver.disconnect()
  exposureObserver = null
}

async function observeRecommendationExposure() {
  await nextTick()
  stopExposureObserver()
  if (pageUnmounted || (viewMode.value !== 'discovery' && activeTab.value !== 'board') || !recommendations.value.length) return
  const candidateIds = recommendations.value.map(item => item.candidate_id).filter(Boolean)
  if (!candidateIds.length) return
  if (typeof window === 'undefined' || typeof window.IntersectionObserver !== 'function') {
    void state.recordBoardExposure(candidateIds)
    return
  }
  exposureObserver = new window.IntersectionObserver(entries => {
    if (!entries.some(entry => entry.isIntersecting && entry.intersectionRatio >= 0.25)) return
    stopExposureObserver()
    void state.recordBoardExposure(candidateIds)
  }, { threshold: [0.25] })
  recommendationCards.value.filter(Boolean).forEach(element => exposureObserver.observe(element))
}

function openAnalysisComment(judgment) {
  selectedJudgment.value = judgment
  commentDialog.value = true
}

function showFeedbackResult(message) {
  snackbar.value = { show: true, message, color: 'success' }
}

watch(state.selectedProfileId, async (value, oldValue) => {
  if (!initialized.value || !value || value === oldValue) return
  historyPage.value = 1
  stopConversationStatusPoll()
  stopRunProgressPoll()
  try {
    await Promise.all([
      state.loadProfileData(value),
      state.loadRunProgress(value),
      state.loadPendingCenter(),
      state.loadConversationStatus(),
    ])
  } catch (_) { /* 错误已保存 */ }
  boardHistoryPage.value = 1
  expandedBoardHistoryKeys.value = new Set()
  scheduleConversationStatusPoll()
  scheduleRunProgressPoll(1000, true)
})

watch(activeTab, async value => {
  if (value === 'history') await changeHistoryPage(1)
  if (value === 'board-history') await changeBoardHistoryPage(1)
})
watch(viewMode, () => { void observeRecommendationExposure() })

watch(
  () => `${activeTab.value}:${state.board.value?.run_id || ''}:${state.board.value?.revision || 0}:${recommendations.value.length}`,
  () => { void observeRecommendationExposure() },
  { immediate: true },
)

watch(() => recommendations.value.length, length => {
  selectedIndex.value = Math.max(0, Math.min(selectedIndex.value, length - 1))
}, { flush: 'sync' })
watch(state.selectedProfileId, () => {
  selectedIndex.value = 0
  analysisRequests.clear()
  focusedAnalysis.value = null
  analysisError.value = null
  analysisLoading.value = false
  selectedAnalysisItem.value = null
  selectedJudgment.value = null
  criticContext.value = ''
  for (const dialog of [analysisDialog, commentDialog, criticDialog, pendingDialog]) dialog.value = false
}, { flush: 'sync' })
watch(() => props.surface, value => {
  viewMode.value = value === 'discovery' ? 'discovery' : 'detail'
})
watch(
  () => [state.selectedProfileId.value, state.board.value?.run_id, selectedItem.value?.candidate_id, selectedItem.value?.analysis_id, analysisRetry.value],
  async ([profileId, runId, candidateId, analysisId], _old, onCleanup) => {
    let current = true
    onCleanup(() => { current = false })
    focusedAnalysis.value = null
    analysisError.value = null
    analysisLoading.value = false
    if (!profileId || !candidateId || !analysisId || pageUnmounted) return
    const key = JSON.stringify([profileId, runId, candidateId, analysisId])
    analysisLoading.value = true
    try {
      if (!analysisRequests.has(key)) {
        const request = state.loadAnalysis(candidateId, analysisId).catch(error => {
          if (analysisRequests.get(key) === request) analysisRequests.delete(key)
          throw error
        })
        analysisRequests.set(key, request)
        if (analysisRequests.size > 10) analysisRequests.delete(analysisRequests.keys().next().value)
      }
      const result = await analysisRequests.get(key)
      if (!current || pageUnmounted || state.selectedProfileId.value !== profileId) return
      focusedAnalysis.value = result
      if (!result) analysisRequests.delete(key)
    } catch (error) {
      if (!current || pageUnmounted || state.selectedProfileId.value !== profileId) return
      if (!isApiRequestCancellation(error)) analysisError.value = error
    } finally {
      if (current && !pageUnmounted) analysisLoading.value = false
    }
  },
  { immediate: true },
)
function retryFocusedAnalysis() {
  const item = selectedItem.value
  analysisRequests.delete(JSON.stringify([state.selectedProfileId.value, state.board.value?.run_id, item?.candidate_id, item?.analysis_id]))
  analysisRetry.value += 1
}

onMounted(() => {
  emit('layout', { maxWidth: '84rem' })
  pageUnmounted = false
  initialize()
})
onBeforeUnmount(() => {
  pageUnmounted = true
  analysisRequests.clear()
  stopConversationStatusPoll()
  stopRunProgressPoll()
  stopExposureObserver()
})
function handleBack() {
  for (const dialog of [commentDialog, criticDialog, analysisDialog, pendingDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  return false
}
defineExpose({ handleBack })
</script>

<template>
  <div class="ar-page" :class="{ 'ar-page--app': !showClose }" @keydown="handleFilmstripKey">
    <VToolbar density="comfortable" height="64" class="ar-page__toolbar">
      <VIcon icon="mdi-brain" size="20" class="ms-3 me-2 ar-page__icon" />
      <div class="ar-page__heading">
        <div class="ar-page__title">Agent榜单中心</div>
      </div>
      <VChip v-if="state.selectedProfileId.value" size="small" variant="tonal" class="ar-page__profile-pill">{{ state.selectedIdentity.value?.username || state.selectedProfileId.value }}</VChip>
      <VSpacer />
      <VBtn variant="tonal" size="small" class="ar-page__view-switch" :aria-label="viewMode === 'discovery' ? '切换到双栏工作台视图' : '切换到影院发现视图'" @click="switchView">{{ viewMode === 'discovery' ? '工作台视图' : '影院视图' }}</VBtn>
      <div class="ar-page__toolbar-actions">
        <VBadge :content="criticUnreadCount > 99 ? '99+' : criticUnreadCount" :model-value="!criticDialog && criticUnreadCount > 0" color="error" class="ar-page__critic-badge">
          <VBtn class="ar-page__icon-btn" icon="mdi-forum-outline" variant="text" size="40" :title="'对话 · ' + agentName" :aria-label="criticUnreadCount > 0 ? '打开 ' + agentName + '，' + criticUnreadCount + ' 条未读回复' : '打开 ' + agentName" @click="criticDialog = true" />
        </VBadge>
        <VBadge :content="(state.pendingCenter.value?.total || 0) > 99 ? '99+' : (state.pendingCenter.value?.total || 0)" :model-value="Boolean(state.pendingCenter.value?.total)" color="warning" class="ar-page__pending-badge">
          <VBtn class="ar-page__icon-btn" icon="mdi-inbox-outline" variant="text" size="40" title="待处理" :aria-label="'打开待处理中心，' + (state.pendingCenter.value?.total || 0) + ' 项待处理'" @click="pendingDialog = true" />
        </VBadge>
        <VMenu v-model="moreMenu" location="bottom end" max-width="calc(100vw - 24px)">
          <template #activator="{ props: menuProps }">
            <VBtn class="ar-page__icon-btn" v-bind="menuProps" icon="mdi-dots-horizontal" variant="text" size="40" title="更多" aria-label="更多操作" />
          </template>
          <VList density="compact" min-width="240" aria-label="榜单更多操作">
            <VListItem prepend-icon="mdi-refresh" title="刷新页面数据" :disabled="pageRefreshing" @click="refreshPageData" />
            <VListItem prepend-icon="mdi-auto-fix" title="生成新榜单" :disabled="state.isRunning.value || Boolean(state.loading.action) || !state.selectedProfileId.value" @click="handleRefresh" />
            <VMenu v-if="state.identities.value.length > 1" location="bottom start" max-width="calc(100vw - 24px)">
              <template #activator="{ props: profileMenuProps }">
                <VListItem v-bind="profileMenuProps" prepend-icon="mdi-account-switch-outline" :title="'切换画像 · ' + (state.selectedIdentity.value?.username || '当前用户')" append-icon="mdi-chevron-down" />
              </template>
              <VList density="compact" aria-label="切换 Emby 画像身份">
                <VListItem v-for="identity in state.identityOptions.value" :key="identity.value" :title="identity.title" :active="identity.value === state.selectedProfileId.value" @click="state.selectedProfileId.value = identity.value" />
              </VList>
            </VMenu>
            <VListItem v-if="props.show_switch" prepend-icon="mdi-cog-outline" title="插件设置" @click="emit('switch', state.options.value?.config || {})" />
          </VList>
        </VMenu>
        <VBtn class="ar-page__icon-btn" v-if="showClose" icon="mdi-close" variant="text" size="40" title="关闭" aria-label="关闭详情" @click="emit('close')" />
      </div>
    </VToolbar>
    <div class="ar-progress-slot"><VProgressLinear v-if="pageRefreshing || state.loading.data" indeterminate color="primary" height="2" /></div>
    <VDivider />

    <div v-if="viewMode === 'detail' || state.runProgress.value?.active" class="ar-page__summary-bar">
      <div v-for="stat in detailStats" :key="stat.label" class="ar-page__stat">
        <VIcon :icon="stat.icon" color="primary" size="20" />
        <div>
          <div class="ar-page__stat-value">{{ stat.value }}<span>{{ stat.suffix }}</span></div>
          <div class="ar-page__stat-label">{{ stat.label }}</div>
        </div>
      </div>
      <div
        v-if="state.runProgress.value?.active"
        class="ar-page__progress"
        :class="{ 'ar-page__progress--agent': state.runProgress.value?.agent_active }"
        aria-live="polite"
      >
        <VProgressCircular indeterminate color="primary" size="22" width="2" />
        <div class="ar-page__progress-copy">
          <div class="ar-page__progress-title">{{ agentName }}</div>
          <div class="ar-page__progress-message">{{ state.runProgress.value?.message || '正在生成榜单' }}</div>
        </div>
      </div>
      <VChip
        v-if="state.isRunning.value"
        color="primary"
        variant="tonal"
        size="small"
        prepend-icon="mdi-loading"
        class="ar-page__runtime-chip"
      >
        {{ state.runProgress.value?.stage_index ? `${state.runProgress.value.stage_index}/${state.runProgress.value.stage_total}` : '准备中' }}
      </VChip>
    </div>

    <div class="ar-page__workspace" :class="{ 'ar-page__workspace--discovery': viewMode === 'discovery' }">
    <nav class="ar-page__tabs" v-if="viewMode === 'detail'" aria-label="详情视图">
      <VList density="compact" nav class="ar-page__tab-list">
      <VListItem
        v-for="tab in tabs"
        :key="tab.key"
        :active="activeTab === tab.key"
        color="primary"
        rounded="lg"
        class="ar-page__tab"
        :aria-current="activeTab === tab.key ? 'page' : undefined"
        @click="activeTab = tab.key"
      >
        <template #prepend><VIcon :icon="tab.icon" size="18" /></template>
        <VListItemTitle>{{ tab.title }}</VListItemTitle>
      </VListItem>
      </VList>
    </nav>

    <div ref="contentPane" class="ar-page__content">
      <VAlert density="compact" v-if="state.error.value" type="error" variant="tonal" class="mb-3">{{ state.error.value.message }}</VAlert>
      <VSkeletonLoader class="ar-page__skeleton" v-if="state.loading.data && !recommendations.length" type="list-item-avatar-three-line@5" />

      <template v-else>
        <section v-show="viewMode === 'discovery' || activeTab === 'board'" class="ar-page__pane">
          <div class="ar-page__section-head">
            <div>
              <div class="ar-page__section-title">{{ viewMode === 'discovery' ? '今日私人影院' : '个性推荐榜单' }}</div>
              <div class="ar-page__section-desc">{{ viewMode === 'discovery' ? '从你的口味出发，挑一部值得看的作品。' : '选一部作品，展开它的推荐依据。' }}</div>
            </div>
            <VChip size="small" variant="tonal">{{ recommendations.length }} 部</VChip>
          </div>
          <VEmptyState class="ar-page__empty" v-if="!recommendations.length" icon="mdi-format-list-numbered" title="推荐榜单尚未生成" text="在更多菜单中生成新榜单，开始本轮策展。" />
          <div v-else :class="viewMode === 'discovery' ? 'ar-cinema' : 'ar-master-detail'">
            <div v-if="viewMode === 'detail'" class="ar-page__ranking" role="group" aria-label="推荐选片">
              <article v-for="(item, index) in recommendations" ref="recommendationCards" :key="item.candidate_id" class="ar-page__rank-item" :class="{ 'ar-page__rank-item--selected': selectedIndex === index }">
                <button type="button" class="ar-page__pick" :aria-pressed="selectedIndex === index" :aria-label="'选择第 ' + (index + 1) + ' 名 ' + item.title" @click="selectItem(index)">
                  <span class="ar-page__poster">
                    <VImg width="100%" height="100%" v-if="item.poster_path" :src="item.poster_path" :alt="item.title + ' 海报'" cover><template #error><div class="ar-page__poster-error"><VIcon icon="mdi-image-off-outline" size="24" /></div></template></VImg>
                    <VIcon v-else icon="mdi-image-off-outline" size="24" />
                    <span class="ar-page__poster-rank">{{ String(index + 1).padStart(2, '0') }}</span>
                  </span>
                  <span class="ar-page__rank-main">
                    <strong class="ar-page__media-title">{{ item.title }}</strong>
                    <span class="ar-page__meta-row">
                      <VChip v-if="item.in_library" size="x-small" variant="tonal">已入库</VChip>
                      <VChip v-if="item.in_library == null" size="x-small" variant="tonal">库状态未知</VChip>
                      <VChip v-if="item.subscribed" size="x-small" variant="tonal">已订阅</VChip>
                      <VChip v-if="item.in_library && item.watch_status === 'unwatched'" size="x-small" variant="tonal">未观看</VChip>
                      <VChip v-if="item.watch_status === 'partial'" size="x-small" variant="tonal">部分观看</VChip>
                    </span>
                    <span class="ar-page__preview">{{ item.reason || item.summary }}</span>
                  </span>
                  <strong class="ar-page__pick-score">{{ fitScoreText(item) }}</strong>
                </button>
              </article>
            </div>
            <article v-if="selectedItem" class="ar-page__inspector" :class="{ 'ar-page__inspector--cinema ar-cinema__stage': viewMode === 'discovery' }">
              <div class="ar-page__hero">
                <template v-if="viewMode === 'discovery'">
                  <VImg width="100%" height="100%" v-if="heroImage" :key="heroImage" :src="heroImage" :alt="selectedItem.title + ' 剧照'" position="50% 22%" cover class="ar-cinema__backdrop"><template #error><div class="ar-page__image-fallback" /></template></VImg>
                  <div class="ar-cinema__scrim" aria-hidden="true" />
                </template>
                <VImg width="100%" height="100%" v-if="viewMode === 'detail' && heroImage" :key="heroImage" :src="heroImage" :alt="selectedItem.title + ' 剧照'" position="50% 22%" cover class="ar-page__hero-backdrop"><template #error><div class="ar-page__image-fallback" /></template></VImg>
                <div v-if="viewMode === 'detail'" class="ar-page__hero-scrim" aria-hidden="true" />
                <div class="ar-page__hero-feature">
                  <div class="ar-page__feature-poster">
                    <VImg v-if="selectedItem.poster_path" :key="selectedItem.poster_path" :src="selectedItem.poster_path" :alt="selectedItem.title + ' 海报'" position="50% 22%" width="100%" height="100%" cover class="ar-page__feature-image"><template #error><div class="ar-page__poster-error"><VIcon icon="mdi-image-off-outline" size="32" /></div></template></VImg>
                    <VIcon v-else icon="mdi-movie-open-outline" size="32" />
                    <span class="ar-page__poster-rank">#{{ String(selectedItem.rank || selectedIndex + 1).padStart(2, '0') }}</span>
                  </div>
                  <div class="ar-page__hero-head">
                    <h2>{{ selectedItem.title }}</h2>
                    <div class="ar-page__hero-meta">{{ selectedItem.year || '年份未知' }} · {{ mediaTypeLabel(selectedItem.media_type) }}<span v-for="tag in selectedItem.match_tags || []" :key="tag"> · {{ tag }}</span></div>
                    <div class="ar-page__hero-badges">
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.in_library" size="x-small" variant="tonal">已入库</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.in_library == null" size="x-small" variant="tonal">库状态未知</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.subscribed" size="x-small" variant="tonal">已订阅</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.watch_status === 'partial'" size="x-small" variant="tonal">部分观看</VChip>
                      <VChip class="ar-page__glass-chip" v-if="selectedItem.watch_status === 'unwatched'" size="x-small" variant="tonal">未观看</VChip>
                    </div>
                  </div>
                  <div class="ar-page__hero-content">
                    <div class="ar-page__curator">
                      <div class="ar-page__curator-body">
                        <div class="ar-page__curator-head"><strong>{{ agentName }} · 本轮策展评语</strong><VBtn variant="text" size="small" class="ar-page__discuss" @click="discussSelected">聊聊这部</VBtn></div>
                        <div class="ar-page__curator-copy"><span class="ar-page__copy-label">推荐：</span><span class="ar-page__copy-text ar-page__copy-text--reason">{{ selectedItem.reason || selectedItem.summary || '等待 Agent 补充推荐理由' }}</span></div>
                      </div>
                    </div>
                    <div class="ar-page__intro"><span class="ar-page__copy-label">简介：</span><span class="ar-page__copy-text ar-page__copy-text--intro">{{ selectedItem.summary || '暂无简介' }}</span></div>
                    <div class="ar-page__rank-actions">
                      <div v-if="viewMode === 'detail'" class="ar-page__analysis-score">
                        <VBtn icon="mdi-text-box-search-outline" variant="text" size="small" :aria-label="'查看 ' + selectedItem.title + ' 的 Agent 分析'" :disabled="!selectedItem.analysis_id" @click="openAnalysis(selectedItem)" />
                        <VChip size="x-small" variant="outlined" class="ar-page__fit-score">{{ fitScoreText(selectedItem) }}</VChip>
                      </div>
                      <RecommendationActions
                        :item="selectedItem"
                        :loading-action="state.loading.action"
                        :native-subscribe="nativeSubscribe"
                        size="small"
                        @like="candidateId => runAction(() => state.reactToRecommendation('like', candidateId), '已记录点赞')"
                        @dislike="candidateId => runAction(() => state.reactToRecommendation('dislike', candidateId), '已记录点踩')"
                        @subscribe="candidateId => runAction(() => state.subscribe(candidateId), '订阅操作已完成')"
                        @native-subscribe-opened="candidateId => runAction(() => state.recordNativeDrawerOpened(candidateId), '已打开订阅设置')"
                        @archive="candidateId => runAction(() => state.archive(candidateId), '已忽略推荐')"
                      />
                    </div>
                  </div>
                </div>
              </div>
              <RecommendationEvidence v-if="viewMode === 'detail'" :analysis="focusedAnalysis" :item="selectedItem" :score-text="fitScoreText(selectedItem)" :agent-name="agentName" :loading="analysisLoading" :error="analysisError" @comment="openEvidenceComment" @retry="retryFocusedAnalysis" />
            </article>
            <RecommendationEvidence v-if="viewMode === 'discovery' && selectedItem" compact :analysis="focusedAnalysis" :item="selectedItem" :score-text="fitScoreText(selectedItem)" :agent-name="agentName" :loading="analysisLoading" :error="analysisError" class="ar-cinema__pod" @comment="openEvidenceComment" @retry="retryFocusedAnalysis" @detail="openWorkbench('board')" />
            <div v-if="viewMode === 'discovery'" class="ar-filmstrip" role="group" aria-label="本轮精选前 5 名，方向键可切换">
              <article v-for="(item, index) in recommendations" ref="recommendationCards" :key="item.candidate_id" class="ar-filmstrip__card" :class="{ 'ar-filmstrip__card--selected': selectedIndex === index }">
                <button type="button" :aria-pressed="selectedIndex === index" :aria-label="'选择 ' + item.title" @click="selectItem(index)">
                  <span class="ar-filmstrip__thumb">
                    <VImg width="100%" height="100%" v-if="item.backdrop_path || item.poster_path" :src="item.backdrop_path || item.poster_path" :alt="item.title + ' 剧照'" position="50% 22%" cover class="ar-filmstrip__image"><template #error><div class="ar-page__image-fallback" /></template></VImg>
                    <span class="ar-filmstrip__rank">{{ String(index + 1).padStart(2, '0') }}</span><span class="ar-filmstrip__score">{{ fitScoreText(item) }}</span>
                  </span>
                  <span class="ar-filmstrip__info"><strong>{{ item.title }}</strong><small>{{ (item.match_tags || []).slice(0, 2).join(' · ') || mediaTypeLabel(item.media_type) }}</small></span>
                </button>
              </article>
            </div>
          </div>
          <div v-if="viewMode === 'discovery'" class="ar-taste-ribbon">
            <strong>你的口味 DNA</strong>
            <div class="ar-taste-ribbon__tags"><VChip v-for="tag in positiveTags.slice(0, 5)" :key="'positive-' + tag" size="small" variant="tonal">{{ tag }}</VChip><VChip v-for="tag in negativeTags.slice(0, 3)" :key="'negative-' + tag" size="small" variant="outlined">避雷：{{ tag }}</VChip><span v-if="!positiveTags.length && !negativeTags.length">尚无画像标签</span></div>
            <VBtn variant="tonal" size="small" append-icon="mdi-arrow-right" @click="openWorkbench('profile')">调整画像标签</VBtn>
          </div>
        </section>
        <section v-show="viewMode === 'detail' && activeTab === 'profile'" class="ar-page__pane">
          <div class="ar-page__section-head">
            <div>
              <div class="ar-page__section-title">用户画像</div>
              <div class="ar-page__section-desc">用播放样本描述偏好、避雷方向与本轮榜单命中。</div>
            </div>
            <div class="d-flex align-center ga-2 flex-wrap justify-end">
              <VChip :color="questioningStateMeta.color" size="small" variant="tonal" :prepend-icon="questioningStateMeta.icon">{{ questioningStateMeta.text }}</VChip>
              <VChip size="small" variant="tonal" prepend-icon="mdi-clock-outline">{{ formatTime(state.profile.value?.generated_at) }}</VChip>
            </div>
          </div>

          <VCard variant="outlined" class="ar-page__section-card">
            <VCardItem class="ar-page__profile-head">
              <template #prepend>
                <VAvatar color="primary" variant="tonal" size="44"><VIcon icon="mdi-account-heart-outline" /></VAvatar>
              </template>
              <VCardTitle class="text-subtitle-1 font-weight-bold">画像摘要</VCardTitle>
              <VCardSubtitle>Emby 用户 {{ state.selectedUsername.value || '—' }} · 运行 {{ profileRunId }}</VCardSubtitle>
            </VCardItem>
            <VDivider />
            <VCardText class="ar-page__profile-body">
              <section class="ar-page__dna">
                <h3>口味 DNA 权重分布</h3>
                <p>条长按本轮命中次数相对最多标签绘制，标签保留真实偏好与避雷方向。</p>
                <div v-for="item in tasteSpectrum" :key="item.tag" class="ar-page__spectrum-row" :class="{ 'ar-page__spectrum-row--negative': item.negative }">
                  <span>{{ item.tag }}<small>{{ item.negative ? '避雷' : item.positive ? '偏好' : '本轮命中' }}</small></span>
                  <div class="ar-page__spectrum-track" role="img" :aria-label="item.tag + '，本轮命中 ' + item.count + ' 部'"><span :style="{ width: item.width + '%' }" /></div>
                  <strong>{{ item.count }} 部</strong>
                </div>
                <span v-if="!tasteSpectrum.length" class="text-caption text-medium-emphasis">尚无画像标签或本轮命中</span>
              </section>
              <div class="ar-page__profile-summary-panel">
                <div class="ar-page__profile-label"><VIcon icon="mdi-text-box-search-outline" size="18" />口味摘要</div>
                <div class="ar-page__profile-summary">{{ state.profile.value?.summary || '尚未生成用户画像' }}</div>
              </div>

              <div class="ar-page__profile-metrics">
                <div v-for="stat in profileStats" :key="stat.label" class="ar-page__profile-metric">
                  <VIcon :icon="stat.icon" color="primary" size="19" />
                  <div><strong>{{ stat.value }}<span>{{ stat.suffix }}</span></strong><small>{{ stat.label }}</small></div>
                </div>
              </div>

              <div class="ar-page__learning-health">
                <div class="ar-page__profile-label"><VIcon icon="mdi-chart-timeline-variant" size="18" />学习健康度</div>
                <div class="ar-page__health-grid">
                  <div><strong>{{ state.learningHealth.value?.short_term_signal_count || 0 }}</strong><small>短期信号</small></div>
                  <div><strong>{{ state.learningHealth.value?.confirmed_memory_count || 0 }}</strong><small>确认记忆</small></div>
                  <div><strong>{{ state.learningHealth.value?.pending_count || 0 }}</strong><small>待确认</small></div>
                  <div><strong>{{ state.learningHealth.value?.processed_count || 0 }}</strong><small>已处理</small></div>
                  <div><strong>{{ state.learningHealth.value?.exposure_count || 0 }}</strong><small>有效曝光</small></div>
                </div>
                <div class="ar-page__health-footer">
                  <span>{{ healthCoverageText(state.learningHealth.value) }}</span>
                  <span v-if="state.learningHealth.value?.last_effective_feedback_at">最近有效反馈 {{ formatTime(state.learningHealth.value.last_effective_feedback_at) }}</span>
                  <VChip v-if="state.learningHealth.value?.attention_required" size="x-small" color="warning" variant="tonal">{{ state.learningHealth.value.attention_reason || '建议检查反馈归因' }}</VChip>
                </div>
              </div>

              <div class="ar-page__profile-groups">
                <div class="ar-page__profile-group">
                  <div class="ar-page__profile-label"><VIcon icon="mdi-heart-outline" size="18" />偏好标签</div>
                  <div class="ar-page__chips">
                    <VChip v-for="tag in positiveTags" :key="tag" color="primary" variant="tonal" size="small" closable @click:close="removeProfileTag('positive', tag)">{{ tag }}</VChip>
                    <span v-if="!positiveTags.length" class="text-caption text-medium-emphasis">暂无偏好标签</span>
                  </div>
                  <div class="ar-page__tag-editor">
                    <VTextField v-model="tagDrafts.positive" label="添加偏好标签" density="compact" variant="outlined" hide-details maxlength="20" @keyup.enter="addProfileTag('positive')" />
                    <VBtn color="primary" variant="tonal" size="small" :loading="state.loading.action === 'profile/tags'" @click="addProfileTag('positive')">添加</VBtn>
                  </div>
                </div>
                <div class="ar-page__profile-group">
                  <div class="ar-page__profile-label ar-page__profile-label--negative"><VIcon icon="mdi-shield-alert-outline" size="18" />避雷标签</div>
                  <div class="ar-page__chips">
                    <VChip v-for="tag in negativeTags" :key="tag" color="error" variant="tonal" size="small" closable @click:close="removeProfileTag('negative', tag)">{{ tag }}</VChip>
                    <span v-if="!negativeTags.length" class="text-caption text-medium-emphasis">暂无避雷标签</span>
                  </div>
                  <div class="ar-page__tag-editor">
                    <VTextField v-model="tagDrafts.negative" label="添加避雷标签" density="compact" variant="outlined" hide-details maxlength="20" @keyup.enter="addProfileTag('negative')" />
                    <VBtn color="error" variant="tonal" size="small" :loading="state.loading.action === 'profile/tags'" @click="addProfileTag('negative')">添加</VBtn>
                  </div>
                </div>
                <div class="ar-page__profile-group">
                  <div class="ar-page__profile-label"><VIcon icon="mdi-target-account" size="18" />本轮命中</div>
                  <div class="ar-page__chips">
                    <VChip v-for="item in boardMatchTags" :key="item.tag" color="info" variant="tonal" size="small">
                      {{ item.tag }}<span v-if="item.count > 1" class="ar-page__tag-count">×{{ item.count }}</span>
                    </VChip>
                    <span v-if="!boardMatchTags.length" class="text-caption text-medium-emphasis">暂无命中标签</span>
                  </div>
                </div>
                <div class="ar-page__profile-group ar-page__profile-group--archived">
                  <div class="ar-page__profile-label ar-page__profile-label--archived"><VIcon icon="mdi-archive-outline" size="18" />归档标签</div>
                  <div class="ar-page__chips">
                    <div v-for="item in archivedProfileTags" :key="`${item.kind}:${item.tag}`" class="ar-page__archived-tag">
                      <VChip :color="item.kind === 'negative' ? 'error' : 'primary'" variant="outlined" size="small">
                        {{ item.tag }} · {{ item.kind === 'negative' ? '避雷' : '偏好' }}
                      </VChip>
                      <VTooltip text="恢复标签">
                        <template #activator="{ props: tooltipProps }">
                          <VBtn v-bind="tooltipProps" icon="mdi-restore" variant="text" size="x-small" aria-label="恢复标签" :loading="state.loading.action === 'profile/tags'" @click="restoreProfileTag(item)" />
                        </template>
                      </VTooltip>
                    </div>
                    <span v-if="!archivedProfileTags.length" class="text-caption text-medium-emphasis">暂无归档标签</span>
                  </div>
                </div>
              </div>
            </VCardText>
          </VCard>
        </section>

        <section v-show="viewMode === 'detail' && activeTab === 'archive'" class="ar-page__pane">
          <div class="ar-page__section-head">
            <div>
              <div class="ar-page__section-title">忽略归档</div>
              <div class="ar-page__section-desc">保留被忽略条目的原排名，可随时恢复推荐。</div>
            </div>
            <VChip size="small" variant="tonal">{{ archiveEntries.length }} 部</VChip>
          </div>

          <VEmptyState class="ar-page__empty" v-if="!archiveEntries.length" icon="mdi-archive-outline" title="暂无忽略记录" text="榜单中点击忽略后，条目会出现在这里。" />
          <div v-else class="ar-page__archive-list">
            <VCard v-for="entry in archiveEntries" :key="entry.candidate_id" variant="outlined" class="ar-page__archive-card">
              <VCardItem>
                <template #prepend>
                  <div class="ar-page__archive-rank">#{{ entry.original_rank }}</div>
                </template>
                <VCardTitle class="text-subtitle-2 font-weight-bold">{{ entry.recommendation?.title || entry.candidate_id }}</VCardTitle>
                <VCardSubtitle>忽略于 {{ formatTime(entry.archived_at) }}</VCardSubtitle>
                <template #append>
                  <VBtn size="small" variant="tonal" color="primary" class="mr-1" prepend-icon="mdi-backup-restore" @click="runAction(() => state.restore(entry.candidate_id), '推荐已恢复')">恢复</VBtn>
                  <VBtn icon="mdi-delete-outline" size="small" variant="text" color="error" :aria-label="`删除归档 ${entry.candidate_id}`" @click="runAction(() => state.deleteArchive(entry.candidate_id), '归档记录已删除')" />
                </template>
              </VCardItem>
              <VCardText v-if="entry.recommendation?.summary" class="ar-page__archive-summary">{{ entry.recommendation.summary }}</VCardText>
            </VCard>
          </div>
        </section>

        <section v-show="viewMode === 'detail' && activeTab === 'history'" class="ar-page__pane">
          <div class="ar-page__section-head">
            <div>
              <div class="ar-page__section-title">运行历史</div>
              <div class="ar-page__section-desc">按结果、耗时、阶段和候选统计查看每次运行。</div>
            </div>
            <VChip size="small" variant="tonal">{{ state.historyMeta.value.total || 0 }} 次</VChip>
          </div>

          <VEmptyState class="ar-page__empty" v-if="!state.history.value.length" icon="mdi-history" title="暂无运行记录" text="榜单生成后，这里会记录每次执行结果。" />
          <template v-else>
            <div class="ar-page__history-list">
              <article v-for="run in state.history.value" :key="historyKey(run)" class="ar-page__history-item">
                <div class="ar-page__history-head">
                  <div class="ar-page__history-time">
                    <VIcon icon="mdi-clock-outline" size="17" color="primary" />
                    <strong>{{ formatTime(run.finished_at || run.started_at) }}</strong>
                    <span v-if="run.metrics?.elapsed_ms">耗时 {{ formatDuration(run.metrics.elapsed_ms) }}</span>
                  </div>
                  <VChip size="small" :color="statusMetaFor(run.status).color" variant="tonal">
                    {{ statusMetaFor(run.status).text }}
                  </VChip>
                </div>
                <div class="ar-page__history-message"><span class="ar-page__history-message-label">结果：</span>{{ translateHistoryError(run.message || '本轮运行已记录') }}</div>
                <div class="ar-page__history-metrics">
                  <div><strong>{{ run.metrics?.candidate_count ?? 0 }}</strong><span>候选条目</span></div>
                  <div><strong>{{ run.metrics?.final_count ?? 0 }}</strong><span>安全推荐</span></div>
                  <div><strong class="ar-page__history-model">{{ historyModelText(run) }}</strong><span>供应商 / 模型</span></div>
                  <div><strong>{{ run.metrics?.subscription_success_count ?? 0 }}</strong><span>自动订阅</span></div>
                </div>
                <div v-if="historyStages(run).length" class="ar-page__waterfall" role="img" aria-label="各阶段实际耗时占比">
                  <span v-for="stage in historyWaterfall(run)" :key="stage.key" :style="{ width: stage.proportion + '%', '--ar-stage-index': stage.index }" :title="stage.title + ' · ' + stage.duration + ' · ' + stage.proportion.toFixed(1) + '%'" />
                </div>
                <div v-if="historyStages(run).length" class="ar-page__history-pipeline">
                  <div v-for="stage in historyStages(run)" :key="stage.key" class="ar-page__history-stage" :class="{ 'ar-page__history-stage--failed': stage.failed }">
                    <VIcon :icon="stage.failed ? 'mdi-alert-circle-outline' : 'mdi-check-circle-outline'" :color="stage.failed ? 'error' : 'success'" size="17" />
                    <div><strong>{{ stage.title }}</strong><small>{{ stage.status }} · {{ stage.duration }}</small></div>
                  </div>
                </div>
                <div class="ar-page__history-error" :class="{ 'ar-page__history-error--ok': !run.errors?.length && run.status === 'success' }">
                  <VIcon :icon="run.errors?.length ? 'mdi-alert-outline' : 'mdi-information-outline'" size="16" />
                  <span>{{ historyErrorText(run) }}</span>
                </div>
                <div class="ar-page__history-footer">
                  <span>来源：{{ historySourceText(run) }}</span>
                  <VBtn size="x-small" variant="text" :append-icon="isHistoryExpanded(run) ? 'mdi-chevron-up' : 'mdi-chevron-down'" @click="toggleHistory(run)">
                    {{ isHistoryExpanded(run) ? '收起细节' : '查看细节' }}
                  </VBtn>
                </div>
                <div v-if="isHistoryExpanded(run)" class="ar-page__history-details">
                  <div><span>运行编号</span><code>{{ run.run_id || '—' }}</code></div>
                  <div><span>模型调用</span><span>{{ run.metrics?.model_call_count ?? run.metrics?.agent_calls ?? 0 }} 次；画像任务 {{ run.metrics?.profile_agent_calls ?? 0 }} 次；排序任务 {{ run.metrics?.ranking_agent_calls ?? 0 }} 次</span></div>
                  <div v-if="historyAgentCalls(run).length" class="ar-page__history-call-row">
                    <span>调用明细</span>
                    <div class="ar-page__history-agent-calls">
                      <div v-for="call in historyAgentCalls(run)" :key="call.key" class="ar-page__history-agent-call" :class="{ 'ar-page__history-agent-call--failed': call.failed }">
                        <div class="ar-page__history-agent-head">
                          <strong>{{ call.stage }} · 第 {{ call.attempt }} 次</strong>
                          <span>{{ call.status }}</span>
                        </div>
                        <div>{{ call.provider }} · {{ call.model }}</div>
                        <small>{{ call.source }} · {{ call.duration }} · 模型调用 {{ call.modelCalls }} 次</small>
                        <small v-if="call.failureClass || call.repairKind || call.repairRecovered">
                          {{ call.failureClass ? `原因：${call.failureClass}` : '' }}{{ call.repairKind ? `；${call.repairKind}` : '' }}{{ call.repairRecovered ? '；已恢复' : '' }}
                        </small>
                        <small v-if="call.failure" class="ar-page__history-agent-error">{{ call.failure }}</small>
                      </div>
                    </div>
                  </div>
                  <div><span>画像缓存</span><span>{{ historyProfileCacheText(run) }}</span></div>
                  <div><span>排序策略</span><code>{{ historyPolicyText(run) }}</code></div>
                  <div><span>播放快照</span><span>{{ run.metrics?.playback_count ?? 0 }} 条，{{ historyPlaybackStatus(run.metrics?.playback_status) }}</span></div>
                  <div><span>候选耗时</span><span>{{ historyCandidateTimingText(run) }}</span></div>
                  <div><span>候选处理</span><span>{{ historyCandidateProcessingText(run) }}</span></div>
                  <div><span>初赛批次</span><span>{{ historyTournamentText(run) }}</span></div>
                  <div><span>阶段耗时</span><span>{{ historyTournamentTimingText(run) }}</span></div>
                  <div><span>修正次数</span><span>{{ historyRepairText(run) }}</span></div>
                  <div><span>Agent结果</span><span>{{ historyAgentOutcomeText(run) }}</span></div>
                  <div><span>降级来源</span><span>{{ historyDegradeSourceText(run) }}</span></div>
                  <div><span>排序校验</span><span>{{ historyRankingText(run) }}</span></div>
                  <div><span>校验丢弃</span><span>{{ historyValidationDropText(run) }}</span></div>
                  <div><span>选择来源</span><span>{{ historySelectionSourceText(run) }}</span></div>
                  <div><span>候选排除</span><span>{{ historyExclusionText(run) }}</span></div>
                </div>
              </article>
            </div>
            <VPagination v-model="historyPage" :length="historyPages" density="compact" total-visible="7" class="mt-3" @update:model-value="changeHistoryPage" />
          </template>
          <span class="d-none">page_size={{ historyPageSize }}</span>
        </section>

        <section v-show="viewMode === 'detail' && activeTab === 'board-history'" class="ar-page__pane">
          <div class="ar-page__section-head">
            <div>
              <div class="ar-page__section-title">历史榜单</div>
              <div class="ar-page__section-desc">只读查看每一轮生成时的完整前5名，保留当时的理由与评分。</div>
            </div>
            <VChip size="small" variant="tonal">{{ state.boardHistoryMeta.value.total || 0 }} 轮</VChip>
          </div>

          <VAlert density="compact" v-if="state.boardHistoryMeta.value.notice" type="info" variant="tonal" class="mb-3">
            {{ state.boardHistoryMeta.value.notice }}
          </VAlert>
          <VEmptyState class="ar-page__empty"
            v-if="!state.boardHistory.value.length"
            icon="mdi-view-list-outline"
            title="暂无历史榜单"
            text="榜单生成后，这里会保存每一轮的完整内容。"
          />
          <template v-else>
            <div class="ar-page__board-history-list">
              <article
                v-for="entry in state.boardHistory.value"
                :key="boardHistoryKey(entry)"
                class="ar-page__board-history-item"
              >
                <div class="ar-page__board-history-head">
                  <div class="ar-page__history-time">
                    <VIcon icon="mdi-clock-outline" size="17" color="primary" />
                    <strong>{{ formatTime(boardHistoryRun(entry).finished_at || boardHistoryBoard(entry).generated_at) }}</strong>
                    <span>新推荐 {{ entry.new_count ?? 0 }} 条</span>
                    <span>上轮重合 {{ entry.overlap_count ?? 0 }} 条</span>
                    <span>回归 {{ entry.return_count ?? entry.returning_count ?? 0 }} 条</span>
                  </div>
                  <VChip size="small" :color="statusMetaFor(boardHistoryBoard(entry).status || boardHistoryRun(entry).status).color" variant="tonal">
                    {{ statusMetaFor(boardHistoryBoard(entry).status || boardHistoryRun(entry).status).text }}
                  </VChip>
                </div>
                <div class="ar-page__board-history-summary">
                  <span>{{ boardHistoryBoard(entry).recommendations?.length || 0 }} 条推荐</span>
                  <span v-if="boardHistoryBoard(entry).message">{{ boardHistoryBoard(entry).message }}</span>
                  <VBtn class="ar-page__history-toggle" size="x-small" variant="text" :append-icon="isBoardHistoryExpanded(entry) ? 'mdi-chevron-up' : 'mdi-chevron-down'" @click="toggleBoardHistory(entry)">
                    {{ isBoardHistoryExpanded(entry) ? '收起榜单' : '展开榜单' }}
                  </VBtn>
                </div>
                <div class="ar-page__board-history-metrics">
                  <span>触发：{{ historyTriggerText(entry) }}</span>
                  <span>重合率 {{ Math.round(Number(entry.previous_overlap_rate || 0) * 100) }}%</span>
                  <span>近五轮均值 {{ Math.round(Number(entry.recent_average_overlap_rate || 0) * 100) }}%</span>
                  <span v-if="entry.exposed">已曝光 {{ entry.exposure_count || 0 }} 次{{ entry.interacted ? ' · 有操作' : ' · 无操作' }}</span>
                  <span v-else>未确认曝光</span>
                </div>
                <div v-if="isBoardHistoryExpanded(entry)" class="ar-page__board-history-detail">
                  <div
                    v-for="item in (boardHistoryBoard(entry).recommendations || []).slice(0, 5)"
                    :key="`${boardHistoryKey(entry)}:${item.candidate_id}`"
                    class="ar-page__board-history-rank"
                  >
                    <div class="ar-page__rank" :class="{ 'ar-page__rank--top': item.rank <= 3 }">{{ item.rank }}</div>
                    <div class="ar-page__poster ar-page__poster--history">
                      <VImg width="100%" height="100%" v-if="item.poster_path" :src="item.poster_path" :alt="`${item.title} 海报`" cover>
                        <template #error><div class="ar-page__poster-error"><VIcon icon="mdi-image-off-outline" size="22" /></div></template>
                      </VImg>
                      <VIcon v-else icon="mdi-image-off-outline" size="22" />
                    </div>
                    <div class="ar-page__board-history-copy">
                      <div class="ar-page__title-row">
                        <div class="ar-page__media-title">{{ item.title || '未命名作品' }}</div>
                        <VChip size="x-small" variant="tonal">{{ mediaTypeLabel(item.media_type) }}</VChip>
                        <VChip v-if="item.history_state === 'new'" size="x-small" color="success" variant="tonal">本轮新入榜</VChip>
                        <VChip v-else size="x-small" variant="outlined">历史再推荐</VChip>
                        <VChip v-if="item.selection_source === 'returning'" size="x-small" color="info" variant="tonal">回归推荐</VChip>
                      </div>
                      <div class="ar-page__meta-row"><span>{{ item.year || '年份未知' }}</span></div>
                      <div class="ar-page__rank-copy">
                        <span class="ar-page__copy-label">推荐：</span>
                        <span class="ar-page__copy-text">{{ item.reason || item.summary || '暂无推荐理由' }}</span>
                      </div>
                      <div class="ar-page__rank-copy ar-page__rank-copy--muted">
                        <span class="ar-page__copy-text">{{ fitScoreText(item) }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </article>
            </div>
            <VPagination v-model="boardHistoryPage" :length="boardHistoryPages" density="compact" total-visible="7" class="mt-3" @update:model-value="changeBoardHistoryPage" />
          </template>
          <span class="d-none">page_size={{ boardHistoryPageSize }}</span>
        </section>
      </template>
    </div>

    </div>

    <AgentAnalysisDialog v-model="analysisDialog" :state="state" :item="selectedAnalysisItem" @comment="openAnalysisComment" />
    <FeedbackCommentDialog
      v-model="commentDialog"
      :state="state"
      :item="selectedAnalysisItem"
      :judgment="selectedJudgment"
      @submitted="showFeedbackResult('评论已记录，Agent 将异步重新理解')"
    />
    <CriticChatDialog v-model="criticDialog" :state="state" :initial-message="criticContext" @pending-change="state.loadPendingCenter" />
    <PendingConfirmations v-model="pendingDialog" :state="state" @changed="showFeedbackResult('待处理项目已更新')" />

    <VSnackbar v-model="snackbar.show" :color="snackbar.color">{{ snackbar.message }}</VSnackbar>
  </div>
</template>

<style scoped>
.ar-page { width: 100%; max-width: none; box-sizing: border-box; height: min(900px, calc(100dvh - 16px)); display: flex; flex-direction: column; overflow: hidden; background: transparent; container: ar-page / inline-size; }
.ar-page .ar-page__toolbar.ar-page__toolbar { flex: 0 0 56px; min-height: 56px; padding-block: 0; justify-content: center; background: transparent; }
.ar-page .ar-page__icon-btn { min-width: 40px; min-height: 40px; width: 40px; height: 40px; flex: 0 0 40px; }
.ar-page .ar-progress-slot { flex: 0 0 2px; height: 2px; overflow: hidden; }
.ar-page .ar-page__empty.ar-page__empty, .ar-page .ar-page__skeleton.ar-page__skeleton { background: transparent; }
.ar-page__icon { flex: 0 0 auto; }
.ar-page__heading { flex: 0 1 auto; min-width: 0; }
.ar-page__title { color: rgb(var(--v-theme-on-surface)); font-size: 18px; font-weight: 600; line-height: 24px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-page__toolbar-actions { display: flex; flex: 0 0 auto; flex-wrap: nowrap; align-items: center; gap: 4px; }
.ar-page .ar-page__profile-pill { max-width: 160px; flex: 0 1 auto; overflow: hidden; }
.ar-page .ar-page__view-switch { flex: 0 0 auto; }
.ar-page__summary-bar { flex: 0 0 auto; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px 14px; background: transparent; }
.ar-page__stat { min-width: 0; display: flex; align-items: center; gap: 8px; padding: 0 14px; border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-page__stat-value { font-size: 16px; font-weight: 700; font-variant-numeric: tabular-nums; }
.ar-page__stat-value span { margin-left: 3px; font-size: 10px; opacity: .65; }
.ar-page__stat-label { font-size: 10px; opacity: .65; }
.ar-page__progress { display: flex; flex: 1 1 190px; align-items: center; gap: 8px; padding: 4px 10px; }
.ar-page__progress-copy { min-width: 0; }
.ar-page__progress-title { font-size: 11px; font-weight: 600; }
.ar-page__progress-message { font-size: 12px; overflow-wrap: anywhere; }
.ar-page__runtime-chip { flex: 0 0 auto; }
.ar-page__workspace { display: grid; grid-template-columns: 160px minmax(0, 1fr); flex: 1 1 0; min-height: 0; }
.ar-page__workspace--discovery { grid-template-columns: minmax(0, 1fr); }
.ar-page__tabs { min-height: 0; overflow-y: auto; border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); background: transparent; scrollbar-width: none; }
.ar-page__tabs::-webkit-scrollbar { display: none; }
.ar-page .ar-page__tab-list { display: flex; flex-direction: column; gap: 4px; padding: 10px 8px; background: transparent; }
.ar-page .ar-page__tab { flex: 0 0 auto; min-width: 112px; min-height: 40px; margin: 0; padding-inline: 10px; font-size: 13px; }
.ar-page__content { min-width: 0; min-height: 0; overflow-y: auto; padding: 16px; background: transparent; scrollbar-width: none; overscroll-behavior: contain; }
.ar-page__content::-webkit-scrollbar { display: none; }
.ar-page__pane { min-height: 100%; }
.ar-page__section-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 12px; }
.ar-page__section-title { font-size: 15px; font-weight: 600; }
.ar-page__section-desc { margin-top: 3px; font-size: 12px; line-height: 1.5; opacity: .65; }
.ar-master-detail { display: grid; grid-template-columns: minmax(0, .38fr) minmax(0, .62fr); align-items: start; gap: 16px; }
.ar-page__ranking, .ar-page__archive-list { display: flex; flex-direction: column; gap: 8px; }
.ar-page__rank-item { min-width: 0; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 12px; background: rgba(var(--v-theme-on-surface), .035); backdrop-filter: blur(12px); transition: border-color .18s, background .18s, box-shadow .18s; }
.ar-page__rank-item:hover, .ar-page__rank-item--selected { border-color: rgba(var(--v-theme-primary), .58); background: rgba(var(--v-theme-primary), .09); box-shadow: 0 4px 16px rgba(var(--v-theme-primary), .14); }
.ar-page__pick { display: grid; grid-template-columns: 50px minmax(0, 1fr) auto; gap: 10px; align-items: center; width: 100%; padding: 10px; color: inherit; font: inherit; text-align: left; cursor: pointer; border-radius: inherit; }
.ar-page__pick:focus-visible, .ar-filmstrip__card button:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: -3px; }
.ar-page__poster { position: relative; width: 50px; height: 75px; display: grid; place-items: center; overflow: hidden; border-radius: 7px; background: rgba(var(--v-theme-on-surface), .05); }
.ar-page__poster-error { width: 100%; height: 100%; display: grid; place-items: center; }
.ar-page__poster-rank { position: absolute; top: 3px; left: 3px; padding: 1px 5px; font-size: 10px; color: #fff; background: rgba(15, 12, 24, .85); border-radius: 4px; }
.ar-page__rank { display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; font-size: 12px; background: rgba(var(--v-theme-on-surface), .06); }
.ar-page__rank--top { color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .1); }
.ar-page__rank-main { min-width: 0; }
.ar-page__media-title { display: block; font-size: 13px; font-weight: 700; overflow-wrap: anywhere; }
.ar-page__meta-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; margin-top: 5px; font-size: 11px; }
.ar-page__preview { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; margin-top: 5px; font-size: 11px; line-height: 1.5; opacity: .7; }
.ar-page__pick-score { font-size: 16px; color: rgb(var(--v-theme-primary)); font-variant-numeric: tabular-nums; white-space: nowrap; }
.ar-page__inspector { min-width: 0; overflow: hidden; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 16px; background: rgba(var(--v-theme-on-surface), .035); backdrop-filter: blur(12px); }
.ar-page__hero { position: relative; isolation: isolate; overflow: hidden; min-height: 360px; display: flex; align-items: flex-end; padding: 24px; border-radius: 16px; box-shadow: inset 0 1px 0 rgba(255, 255, 255, .16); color: #fff; background: #141020; }
.ar-page .ar-page__hero-backdrop.ar-page__hero-backdrop, .ar-page .ar-cinema__backdrop.ar-cinema__backdrop { position: absolute; inset: 0; width: 100%; height: 100%; min-height: 100%; z-index: -2; border-radius: inherit; }
.ar-page__image-fallback { width: 100%; height: 100%; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); }
.ar-page__hero-scrim, .ar-cinema__scrim { position: absolute; inset: 0; z-index: -1; border-radius: inherit; background: linear-gradient(180deg, rgba(16, 12, 26, .16) 0%, rgba(16, 12, 26, .42) 44%, rgba(20, 16, 32, .92) 76%, #141020 100%), linear-gradient(90deg, rgba(16, 12, 26, .34), transparent 68%); }
.ar-page__hero-head, .ar-page__hero-content { position: relative; min-width: 0; }
.ar-page__hero-badges { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 9px; }
.ar-page__hero h2 { font-size: clamp(24px, 3vw, 38px); font-weight: 800; line-height: 1.25; overflow-wrap: anywhere; text-shadow: 0 2px 12px rgba(0, 0, 0, .5); }
.ar-page__hero-meta { margin-top: 7px; color: rgba(255, 255, 255, .82); font-size: 12px; text-shadow: 0 1px 8px rgba(0, 0, 0, .5); }
.ar-page__title-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.ar-page__rank-copy { display: grid; grid-template-columns: 34px minmax(0, 1fr); gap: 5px; margin-top: 10px; font-size: 13px; line-height: 1.65; }
.ar-page__rank-copy--muted { color: inherit; opacity: .82; }
.ar-page__copy-label { flex: 0 0 auto; white-space: nowrap; font-size: 11px; font-weight: 600; color: rgba(255, 255, 255, .74); }
.ar-page__copy-text,
.ar-page__copy-text--reason,
.ar-page__copy-text--intro { display: block; overflow: visible; -webkit-line-clamp: initial; min-width: 0; overflow-wrap: anywhere; white-space: pre-line; }
.ar-page__curator { display: flex; align-items: flex-start; gap: 10px; margin-top: 10px; padding: 2px 0 2px 12px; border: 0; border-left: 2.5px solid rgb(var(--v-theme-primary)); border-radius: 0; background: transparent; }
.ar-page__curator-body { min-width: 0; flex: 1 1 auto; display: flex; flex-direction: column; gap: 3px; }
.ar-page__curator-head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.ar-page__curator-head strong { flex: 0 1 auto; font-size: 11px; color: rgba(255, 255, 255, .74); overflow-wrap: anywhere; }
.ar-page__curator-copy { display: flex; align-items: baseline; gap: 4px; min-width: 0; font-size: 13px; line-height: 1.55; text-shadow: 0 1px 8px rgba(0, 0, 0, .55); overflow-wrap: anywhere; }
.ar-page__intro { display: flex; align-items: baseline; gap: 4px; margin-top: 8px; color: rgba(255, 255, 255, .82); font-size: 12px; line-height: 1.55; text-shadow: 0 1px 8px rgba(0, 0, 0, .55); overflow-wrap: anywhere; }
.ar-page .ar-page__discuss { flex: 0 0 auto; color: #ddd6fe; }
.ar-page__rank-actions { min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 16px; }
.ar-page__analysis-score { display: flex; flex: 0 0 auto; align-items: center; gap: 4px; }
.ar-page .ar-page__glass-chip.ar-page__glass-chip { color: rgba(255, 255, 255, .86); background: rgba(16, 13, 26, .48); border: 1px solid rgba(255, 255, 255, .1); }
.ar-page__fit-score { flex: 0 0 auto; }
.ar-page__rank-actions :deep(.ar-actions) { flex: 0 1 auto; justify-content: flex-start; color: #fff; }

.ar-cinema { display: grid; grid-template-columns: minmax(0, 1.9fr) minmax(310px, 390px); align-items: stretch; gap: 18px; height: auto; padding: 0; overflow: visible; background: transparent; box-shadow: none; }

.ar-page__inspector--cinema { min-width: 0; display: flex; border-radius: 18px; overflow: hidden; border: 1px solid rgba(255, 255, 255, .14); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .18), 0 18px 40px rgba(0, 0, 0, .28); }
.ar-page__inspector--cinema .ar-page__hero { width: 100%; min-height: clamp(430px, 50vh, 520px); padding: 26px 28px; border-radius: inherit; display: flex; align-items: flex-end; }
.ar-page .ar-cinema__pod.ar-cinema__pod { position: relative; align-self: stretch; min-width: 0; }
.ar-filmstrip { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; padding: 4px 0; overflow-x: auto; scrollbar-width: none; }
.ar-filmstrip::-webkit-scrollbar { display: none; }
.ar-filmstrip__card { min-width: 0; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 12px; overflow: hidden; background: rgba(var(--v-theme-on-surface), .04); backdrop-filter: blur(12px); transition: border-color .18s, box-shadow .18s, transform .18s; }
.ar-filmstrip__card--selected { border-color: rgba(var(--v-theme-primary), .85); box-shadow: 0 5px 20px rgba(var(--v-theme-primary), .24), inset 0 1px 0 rgba(255, 255, 255, .16); transform: translateY(-2px); }
.ar-filmstrip__card button { display: block; width: 100%; height: 100%; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.ar-filmstrip__thumb { position: relative; display: block; aspect-ratio: 16 / 9; isolation: isolate; overflow: hidden; background: radial-gradient(ellipse at 80% 15%, #482d6c, #171325 70%); }
.ar-page .ar-filmstrip__image.ar-filmstrip__image { position: absolute; inset: 0; height: 100%; width: 100%; z-index: -1; transition: transform .3s ease; }
.ar-filmstrip__thumb::after { content: ''; position: absolute; inset: 0; z-index: -1; background: linear-gradient(0deg, rgba(13, 10, 23, .8), transparent); }
.ar-filmstrip__rank, .ar-filmstrip__score { position: absolute; padding: 2px 7px; color: #fff; font-size: 11px; font-variant-numeric: tabular-nums; border-radius: 5px; background: rgba(15, 12, 24, .78); }
.ar-filmstrip__rank { top: 7px; left: 7px; }
.ar-filmstrip__score { bottom: 7px; right: 7px; }
.ar-filmstrip__info { display: block; padding: 10px; }
.ar-filmstrip__info strong, .ar-filmstrip__info small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-filmstrip__info strong { font-size: 13px; }
.ar-filmstrip__info small { margin-top: 4px; font-size: 11px; opacity: .65; }
.ar-taste-ribbon { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 16px; padding: 12px 14px; border-radius: 12px; background: rgba(var(--v-theme-on-surface), .04); backdrop-filter: blur(12px); border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); font-size: 12px; }
.ar-taste-ribbon__tags { display: flex; flex: 1 1 240px; flex-wrap: wrap; gap: 6px; }
.ar-page__dna { grid-column: 1 / -1; display: grid; gap: 10px; padding: 16px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 12px; }
.ar-page__dna h3 { font-size: 14px; }
.ar-page__dna p { font-size: 11px; opacity: .65; }
.ar-page__spectrum-row { display: grid; grid-template-columns: minmax(100px, 1fr) minmax(0, 2fr) 40px; align-items: center; gap: 12px; font-size: 12px; }
.ar-page__spectrum-row > span { overflow-wrap: anywhere; }
.ar-page__spectrum-row small { margin-left: 5px; font-size: 10px; opacity: .6; }
.ar-page__spectrum-row strong { font-size: 11px; font-variant-numeric: tabular-nums; text-align: right; }
.ar-page__spectrum-track { height: 8px; border-radius: 10px; overflow: hidden; background: rgba(var(--v-theme-on-surface), .06); }
.ar-page__spectrum-track span { display: block; height: 100%; border-radius: inherit; background: rgba(var(--v-theme-primary), .65); }
.ar-page__spectrum-row--negative .ar-page__spectrum-track span { background: rgba(var(--v-theme-error), .65); }
.ar-page__waterfall { display: flex; height: 12px; margin-top: 12px; overflow: hidden; border-radius: 8px; background: rgba(var(--v-theme-on-surface), .05); }
.ar-page__waterfall > span { flex: 0 0 auto; background: hsl(calc(170 + var(--ar-stage-index) * 23) 42% 58%); }
.ar-page__board-history-item::before { content: ''; position: absolute; top: 22px; left: -23px; width: 8px; height: 8px; border-radius: 50%; background: rgb(var(--v-theme-primary)); box-shadow: 0 0 0 4px rgba(var(--v-theme-primary), .08); }
.ar-page .ar-page__section-card, .ar-page .ar-page__archive-card { border-radius: 10px; background: transparent; }
.ar-page .ar-page__profile-head { padding: 14px 16px; }
.ar-page .ar-page__profile-body { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(270px, .65fr); gap: 12px; padding: 14px; }
.ar-page__profile-summary-panel, .ar-page__profile-metrics, .ar-page__profile-group { border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .72)); border-radius: 9px; background: transparent; }
.ar-page__profile-summary-panel { min-height: 118px; padding: 12px 14px; }
.ar-page__profile-summary { margin-top: 8px; font-size: 14px; line-height: 1.7; }
.ar-page__profile-label { display: flex; align-items: center; gap: 6px; color: rgb(var(--v-theme-primary)); font-size: 12px; font-weight: 700; }
.ar-page__profile-label--negative { color: rgb(var(--v-theme-error)); }
.ar-page__profile-label--archived { color: rgba(var(--v-theme-on-surface), .62); }
.ar-page__profile-metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; overflow: hidden; }
.ar-page__profile-metric { min-width: 0; display: flex; align-items: center; gap: 8px; padding: 10px; border-right: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .62)); }
.ar-page__profile-metric:last-child { border-right: 0; }
.ar-page__profile-metric strong { display: block; font-size: 17px; line-height: 1.2; }
.ar-page__profile-metric strong span { margin-left: 2px; color: rgba(var(--v-theme-on-surface), .48); font-size: 10px; font-weight: 500; }
.ar-page__profile-metric small { display: block; margin-top: 2px; color: rgba(var(--v-theme-on-surface), .55); font-size: 10px; white-space: nowrap; }
.ar-page__learning-health { grid-column: 1 / -1; padding: 10px 12px; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .7)); border-radius: 9px; background: rgba(var(--v-theme-primary), .025); }
.ar-page__health-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; margin-top: 8px; }
.ar-page__health-grid > div { min-width: 0; display: grid; gap: 2px; }
.ar-page__health-grid strong { font-size: 16px; }
.ar-page__health-grid small, .ar-page__health-footer { color: rgba(var(--v-theme-on-surface), .58); font-size: 11px; }
.ar-page__health-footer { display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: center; margin-top: 8px; }
.ar-page__profile-groups { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.ar-page__profile-group { min-height: 108px; padding: 11px 12px; }
.ar-page__profile-group--archived { grid-column: 1 / -1; min-height: 74px; }
.ar-page__chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
.ar-page__archived-tag { display: inline-flex; align-items: center; gap: 2px; }
.ar-page__tag-editor { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; align-items: center; margin-top: 10px; }
.ar-page__tag-count { margin-left: 3px; opacity: .66; font-size: 10px; }
.ar-page__archive-rank { min-width: 38px; height: 32px; display: grid; place-items: center; border-radius: 8px; color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .1); font-size: 12px; font-weight: 700; }
.ar-page .ar-page__archive-summary { padding-top: 0; color: rgba(var(--v-theme-on-surface), .62); font-size: 12px; }
.ar-page__history-list { display: flex; flex-direction: column; gap: 10px; }
.ar-page__history-item { padding: 12px 14px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; background: transparent; }
.ar-page__history-head, .ar-page__history-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.ar-page__history-time { min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 12px; }
.ar-page__history-time strong { font-size: 13px; }
.ar-page__history-time span, .ar-page__history-footer { color: rgba(var(--v-theme-on-surface), .55); font-size: 11px; }
.ar-page__history-message { margin-top: 5px; color: rgba(var(--v-theme-on-surface), .78); font-size: 12px; line-height: 1.55; }
.ar-page__history-message-label { color: rgb(var(--v-theme-primary)); font-weight: 600; }
.ar-page__history-metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin-top: 10px; overflow: hidden; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .68)); border-radius: 8px; }
.ar-page__history-metrics > div { min-width: 0; display: flex; flex-wrap: wrap; align-items: baseline; justify-content: center; gap: 4px; padding: 8px; border-right: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .58)); }
.ar-page__history-metrics > div:last-child { border-right: 0; }
.ar-page__history-metrics strong { font-size: 15px; }
.ar-page__history-metrics .ar-page__history-model { max-width: 100%; overflow-wrap: anywhere; text-align: center; font-size: 12px; }
.ar-page__history-metrics span { color: rgba(var(--v-theme-on-surface), .6); font-size: 11px; }
.ar-page__history-pipeline { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin-top: 10px; overflow-x: auto; }
.ar-page__history-stage { min-width: 0; display: flex; align-items: center; gap: 6px; padding: 7px 8px; border-radius: 8px; background: rgba(var(--v-theme-success), .055); }
.ar-page__history-stage--failed { background: rgba(var(--v-theme-error), .07); }
.ar-page__history-stage strong, .ar-page__history-stage small { display: block; white-space: nowrap; }
.ar-page__history-stage strong { font-size: 11px; }
.ar-page__history-stage small { margin-top: 2px; color: rgba(var(--v-theme-on-surface), .58); font-size: 10px; }
.ar-page__history-error { display: flex; align-items: flex-start; gap: 6px; margin-top: 9px; padding: 7px 9px; border-radius: 8px; color: rgb(var(--v-theme-error)); background: rgba(var(--v-theme-error), .065); font-size: 11px; line-height: 1.45; overflow-wrap: anywhere; }
.ar-page__history-error--ok { color: rgba(var(--v-theme-on-surface), .62); background: rgba(var(--v-theme-on-surface), .035); }
.ar-page__history-footer { margin-top: 6px; }
.ar-page__history-footer > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-page__history-details { display: grid; gap: 6px; margin-top: 7px; padding-top: 8px; border-top: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .62)); font-size: 11px; }
.ar-page__history-details > div { display: grid; grid-template-columns: 72px minmax(0, 1fr); gap: 8px; }
.ar-page__history-details > div > span:first-child { color: rgba(var(--v-theme-on-surface), .55); }
.ar-page__history-details code { overflow-wrap: anywhere; white-space: normal; }
.ar-page__history-call-row { align-items: start; }
.ar-page__history-agent-calls { display: grid; gap: 6px; }
.ar-page__history-agent-call { min-width: 0; padding: 7px 8px; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .58)); border-radius: 8px; background: rgba(var(--v-theme-success), .035); line-height: 1.45; overflow-wrap: anywhere; }
.ar-page__history-agent-call--failed { background: rgba(var(--v-theme-error), .045); }
.ar-page__history-agent-head { display: flex; justify-content: space-between; gap: 8px; }
.ar-page__history-agent-head span, .ar-page__history-agent-call small { color: rgba(var(--v-theme-on-surface), .58); }
.ar-page__history-agent-call small { display: block; margin-top: 2px; }
.ar-page__history-agent-error { color: rgb(var(--v-theme-error)) !important; }
.ar-page__board-history-list { display: flex; flex-direction: column; gap: 16px; padding-left: 18px; border-left: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
.ar-page__board-history-item { position: relative; padding: 12px 14px; border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); border-radius: 10px; background: transparent; }
.ar-page__board-history-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.ar-page__board-history-summary { display: flex; align-items: center; gap: 10px; margin-top: 7px; color: rgba(var(--v-theme-on-surface), .6); font-size: 11px; }
.ar-page__board-history-summary > span:nth-child(2) { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ar-page .ar-page__history-toggle.ar-page__history-toggle { margin-left: auto; }
.ar-page__board-history-metrics { display: flex; flex-wrap: wrap; gap: 5px 12px; margin-top: 7px; color: rgba(var(--v-theme-on-surface), .58); font-size: 11px; line-height: 1.45; }
.ar-page__board-history-metrics span { overflow-wrap: anywhere; }
.ar-page__board-history-detail { display: grid; gap: 7px; margin-top: 8px; padding-top: 9px; border-top: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .62)); }
.ar-page__board-history-rank { display: grid; grid-template-columns: 30px 44px minmax(0, 1fr); gap: 9px; align-items: center; min-width: 0; padding: 7px 8px; border: 1px solid rgba(var(--v-border-color), calc(var(--v-border-opacity) * .68)); border-radius: 8px; background: transparent; }
.ar-page__poster--history { width: 44px; height: 66px; }
.ar-page__board-history-copy { min-width: 0; }
.ar-page__board-history-copy .ar-page__title-row { flex-wrap: wrap; }
.ar-page__board-history-copy .ar-page__media-title { font-size: 13px; }
.ar-page__board-history-copy .ar-page__rank-copy { margin-top: 4px; }

@media (min-width: 761px) {
  .ar-page.ar-page--app { height: auto; min-height: 0; overflow: visible; }
  .ar-page--app .ar-page__workspace { flex: 1 1 auto; min-height: 0; overflow: visible; }
  .ar-page--app .ar-page__content { overflow: visible; }
  .ar-page--app .ar-page__pane { min-height: 0; }
}
.ar-page--app .ar-page__toolbar.ar-page__toolbar,
.ar-page--app .ar-page__section-head { background: transparent; border: 0; border-radius: 0; }
.ar-page--app .ar-page__section-head { padding: 0 2px; }
.ar-page__hero-feature { display: grid; grid-template-columns: 132px minmax(0, 1fr); align-items: end; column-gap: 20px; row-gap: 4px; width: 100%; min-width: 0; }
.ar-page__feature-poster { position: relative; grid-column: 1; grid-row: 1 / 3; width: 100%; aspect-ratio: 2 / 3; display: grid; place-items: center; overflow: hidden; border-radius: 11px; border: 1px solid rgba(255, 255, 255, .24); background: #191326; box-shadow: 0 18px 32px rgba(0, 0, 0, .5), 0 2px 8px rgba(0, 0, 0, .35); }
.ar-page__hero-head { grid-column: 2; grid-row: 1; }
.ar-page__hero-content { grid-column: 2; grid-row: 2; }
.ar-page .ar-page__feature-image.ar-page__feature-image { position: absolute; inset: 0; width: 100%; height: 100%; }
.ar-page .ar-page__fit-score.ar-page__fit-score { color: #eee7ff; background: rgba(var(--v-theme-primary), .32); border: 1px solid rgba(var(--v-theme-primary), .6); box-shadow: 0 0 18px rgba(var(--v-theme-primary), .2); }
.ar-page .ar-filmstrip__card:hover .ar-filmstrip__image.ar-filmstrip__image { transform: scale(1.03); }
@container ar-page (max-width: 1050px) {
  .ar-page__hero-feature { grid-template-columns: 116px minmax(0, 1fr); }
}
@container ar-page (max-width: 600px) {
  .ar-page__hero-feature { grid-template-columns: 78px minmax(0, 1fr); column-gap: 12px; row-gap: 12px; align-items: end; }
  .ar-page__feature-poster { grid-row: 1; }
  .ar-page__hero-head { grid-column: 2; grid-row: 1; align-self: end; }
  .ar-page__hero-content { grid-column: 1 / -1; grid-row: 2; }
  .ar-page__hero h2 { font-size: 22px; }
  .ar-page__hero { min-height: 0; padding: 16px; }
  .ar-page .ar-page__hero-backdrop.ar-page__hero-backdrop, .ar-page .ar-cinema__backdrop.ar-cinema__backdrop { height: 220px; min-height: 0; bottom: auto; }
  .ar-page__hero-scrim, .ar-cinema__scrim { background: linear-gradient(180deg, rgba(16, 12, 26, .28) 0%, rgba(16, 12, 26, .66) 140px, #141020 218px, #141020 100%); }
}
@container ar-page (max-width: 760px) {
  .ar-page__ranking { flex-direction: row; overflow-x: auto; gap: 8px; padding-bottom: 2px; scrollbar-width: none; scroll-snap-type: x proximity; }
  .ar-page__ranking::-webkit-scrollbar { display: none; }
  .ar-page__rank-item { flex: 0 0 168px; scroll-snap-align: start; }
  .ar-page__pick { grid-template-columns: 38px minmax(0, 1fr); column-gap: 8px; row-gap: 2px; padding: 7px 8px; }
  .ar-page__poster { width: 38px; height: 56px; grid-row: 1 / 3; }
  .ar-page__meta-row, .ar-page__preview { display: none; }
  .ar-page__media-title { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 12px; }
  .ar-page__pick-score { grid-column: 2; justify-self: start; font-size: 12px; }
}

@container ar-page (max-width: 1050px) {
  .ar-master-detail { grid-template-columns: minmax(0, 1fr); }
  .ar-cinema { grid-template-columns: minmax(0, 1fr); }
  .ar-cinema__stage { order: 1; }
  .ar-filmstrip { order: 2; }
  .ar-page .ar-cinema__pod.ar-cinema__pod { order: 3; }
  .ar-page .ar-page__profile-pill { display: none; }
}
@container ar-page (max-width: 760px) {
  .ar-page__workspace { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
  .ar-page__workspace--discovery { grid-template-rows: minmax(0, 1fr); }
  .ar-page__tabs { min-height: 40px; overflow-x: auto; overflow-y: hidden; border-right: 0; border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
  .ar-page .ar-page__tab-list { width: max-content; min-width: max-content; flex-wrap: nowrap; flex-direction: row; padding: 4px 8px; }
  .ar-filmstrip { grid-template-columns: repeat(5, minmax(132px, 1fr)); gap: 8px; }
  .ar-filmstrip__info { padding: 7px 8px; }
  .ar-page__icon { display: none; }
  .ar-page .ar-page__profile-body { grid-template-columns: minmax(0, 1fr); }
  .ar-page__profile-groups { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 760px) {
  .ar-page { height: min(900px, calc(100dvh - 12px)); }
  .ar-page.ar-page--app { height: calc(100dvh - var(--layout-navbar-block-size, 4rem) - 5rem); }
  .ar-page__icon { display: none; }
  .ar-page__heading { margin-left: 10px; }
  .ar-page__title { font-size: 16px; }
  .ar-page .ar-page__view-switch { min-width: 0; padding-inline: 8px; font-size: 11px; }
  .ar-page__summary-bar { gap: 5px; padding: 6px 8px; }
  .ar-page__stat { flex: 1 1 auto; gap: 5px; padding-inline: 6px; }
  .ar-page__progress { flex-basis: 100%; }
  .ar-page__runtime-chip { display: none; }
  .ar-page__content { padding: 12px 10px; }
  .ar-page__hero { padding: 16px; }
  .ar-cinema { padding: 0; gap: 18px; }
  .ar-page__inspector--cinema .ar-page__hero { padding: 20px 16px; }
  .ar-page__curator-body { flex-wrap: wrap; }
  .ar-page__rank-copy { grid-template-columns: 34px minmax(0, 1fr); }
  .ar-page__analysis-score { order: 1; }
  .ar-page__rank-actions :deep(.ar-actions) { order: 2; flex: 1 0 100%; justify-content: flex-start; }
  .ar-page .ar-page__profile-body { padding: 12px; }
  .ar-page__profile-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .ar-page__profile-metric { justify-content: center; padding: 9px 6px; }
  .ar-page__profile-group--archived { grid-column: auto; }
  .ar-page__history-item { padding: 10px; }
  .ar-page__history-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-page__history-metrics > div:nth-child(2) { border-right: 0; }
  .ar-page__history-metrics > div:nth-child(-n + 2) { border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); }
  .ar-page__history-pipeline { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ar-page__history-stage strong, .ar-page__history-stage small { white-space: normal; overflow-wrap: anywhere; }
  .ar-page__history-footer, .ar-page__board-history-head, .ar-page__board-history-summary { align-items: flex-start; }
  .ar-page__board-history-item { padding: 10px; }
  .ar-page__health-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .ar-page__spectrum-row { gap: 7px; grid-template-columns: minmax(75px, 1fr) minmax(0, 1.2fr) 35px; }
}
@media (prefers-reduced-motion: reduce) {
  .ar-page__rank-item, .ar-filmstrip__card { transition: none; transform: none; }
  .ar-page .ar-filmstrip__image.ar-filmstrip__image, .ar-page .ar-filmstrip__card:hover .ar-filmstrip__image.ar-filmstrip__image { transition: none; transform: none; }
}
</style>
