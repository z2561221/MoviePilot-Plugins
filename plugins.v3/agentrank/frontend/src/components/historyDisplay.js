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

export function formatDuration(value) {
  if (value == null || !String(value).trim()) return '—'
  const ms = Number(value)
  if (!Number.isFinite(ms) || ms < 0) return '—'
  if (ms < 1000) return `${Math.round(ms)}毫秒`
  const totalSeconds = Math.round(ms / 1000)
  if (totalSeconds < 60) return `${totalSeconds}秒`
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return seconds ? `${minutes}分${seconds}秒` : `${minutes}分钟`
}
export function historyStages(run) {
  const metrics = run?.metrics || {}
  return (Array.isArray(metrics.stage_order) && metrics.stage_order.length ? metrics.stage_order : Object.keys(historyStageLabels)).map(key => ({
    key,
    title: historyStageLabels[key] || '其他阶段',
    status: historyStageStatusLabels[metrics.stage_status?.[key]] || '未记录',
    duration: formatDuration(metrics.stage_ms?.[key]),
    failed: /failed|error|insufficient|validation/i.test(String(metrics.stage_status?.[key] || '')),
  }))
}
export function translateHistoryError(value) {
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
export function historyErrorText(run) {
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
export function historySourceText(run) {
  const sources = run?.metrics?.candidate_source_counts || run?.metrics?.fetched_source_counts || {}
  return Object.entries(sources).map(([key, value]) => `${historySourceLabels[key] || '其他来源'} ${value}`).join('、') || '无来源统计'
}
export function historyExclusionText(run) {
  const exclusions = run?.metrics?.candidate_exclusion_counts || {}
  return Object.entries(exclusions).map(([key, value]) => `${historyExclusionLabels[key] || '其他排除原因'} ${value}`).join('、') || '无'
}
export function historyPlaybackStatus(value) {
  return ({ ready: '已就绪', cached: '使用缓存', disabled: '已停用', error: '失败', transient_error: '临时错误' })[value] || '状态未知'
}
export function historyCandidateTimingText(run) {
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
export function historyCandidateProcessingText(run) {
  const counts = run?.metrics?.candidate_processing_counts || {}
  const parts = [
    ['召回', counts.raw],
    ['识别输入', counts.recognition_input],
    ['识别成功', counts.recognized],
    ['最终入选', counts.accepted],
  ].filter(([, value]) => Number.isFinite(Number(value)))
  return parts.length ? parts.map(([label, value]) => `${label} ${value} 条`).join('；') : '未记录'
}
export function historyProfileCacheText(run) {
  const metrics = run?.metrics || {}
  if (metrics.profile_cache_status === 'hit') return '命中，复用现有画像'
  const reason = profileCacheReasonLabels[metrics.profile_cache_miss_reason]
  if (reason) return `未命中，${reason}`
  return metrics.profile_cache_status ? '未命中，原因未记录' : '未记录'
}
export function historyPolicyText(run) {
  const metrics = run?.metrics || {}
  const version = String(metrics.policy_version || '').trim()
  if (!version) return '未记录'
  return `${version}；记忆版本 ${Number(metrics.policy_memory_revision || 0)}；证据 ${Number(metrics.policy_evidence_count || 0)} 项`
}
export function historyAgentCalls(run) {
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
export function historyModelText(run) {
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
export function historyRankingText(run) {
  const metrics = run?.metrics || {}
  const valid = Number(metrics.ranking_valid_count)
  const reserve = Number(metrics.ranking_reserve_count)
  const refill = Number(metrics.refill_agent_calls || 0)
  const fallback = Number(metrics.ranking_fallback_count || 0)
  const fallbackReason = rankingFallbackReasonLabels[metrics.ranking_fallback_reason] || '安全候选补位'
  if (!Number.isFinite(valid)) return '未记录'
  return `校验通过 ${valid} 条；备用 ${Number.isFinite(reserve) ? reserve : 0} 条；补选 ${refill} 次${fallback ? `；保底 ${fallback} 条（${fallbackReason}）` : ''}`
}
export function historyValidationDropText(run) {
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
export function historySelectionSourceText(run) {
  const metrics = run?.metrics || {}
  const counts = metrics.selection_source_counts || {}
  const agent = Number(metrics.agent_selected_count ?? counts.agent ?? 0)
  const fallback = Number(metrics.safe_fallback_selected_count ?? counts.safe_fallback ?? 0)
  return `Agent 选择 ${agent} 条；安全补位 ${fallback} 条`
}
export function historyTriggerText(entry) {
  const value = String(entry?.trigger_reason || '').trim()
  return historyTriggerLabels[value] || value || '未记录'
}
export function historyTournamentText(run) {
  const metrics = run?.metrics || {}
  const batches = Number(metrics.preliminary_batch_count || 0)
  const cacheHits = Number(metrics.judgment_card_cache_hit_count ?? metrics.preliminary_cache_hit_count ?? 0)
  const failed = Number(metrics.preliminary_failed_count || 0)
  return `初赛 ${batches} 批；缓存命中 ${cacheHits} 批；失败 ${failed} 批`
}
export function historyTournamentTimingText(run) {
  const metrics = run?.metrics || {}
  return `初赛 ${formatDuration(metrics.preliminary_ms)}；决赛 ${formatDuration(metrics.final_ms)}`
}
export function historyRepairText(run) {
  const metrics = run?.metrics || {}
  const repairs = Number(metrics.agent_repair_count || 0)
  const finalRetries = Number(metrics.final_retry_count || 0)
  return `结构修正 ${repairs} 次；决赛重试 ${finalRetries} 次`
}
export function historyAgentOutcomeText(run) {
  const metrics = run?.metrics || {}
  const firstPass = Number(metrics.agent_first_pass_success_count || 0)
  const repaired = Number(metrics.agent_repair_success_count || 0)
  const failed = Number(metrics.agent_terminal_failure_count || 0)
  return `首轮成功 ${firstPass} 次；修正成功 ${repaired} 次；终止失败 ${failed} 次`
}
export function historyDegradeSourceText(run) {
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

export function historyWaterfall(run) {
  const stages = historyStages(run)
  const durations = stages.map(stage => {
    const ms = Number(run?.metrics?.stage_ms?.[stage.key])
    return Number.isFinite(ms) && ms > 0 ? ms : 0
  })
  const total = durations.reduce((sum, ms) => sum + ms, 0)
  return stages.map((stage, index) => ({ ...stage, proportion: total > 0 ? durations[index] / total * 100 : 0, index }))
}
