import { emptyBoard } from './rankCache.js'

const ANALYSIS_CACHE_LIMIT = 32
const EXPOSURE_CACHE_LIMIT = 128

export function createRankFeedback({
  activeProfileScope, selectedProfileId, board, learningHealth, analyses, pendingFeedbackRequests,
  recordedExposureKeys, recordActivity, requestId, getApi, postApi, runAction, runOperation,
  retryForProfile, invalidateProfileCache, refreshProfileAfterMutation, loading,
}) {
  async function archive(candidateId) {
    const targetProfile = activeProfileScope()
    const result = await runAction('archive', { profile_id: targetProfile, candidate_id: candidateId }, '忽略')
    if (result && selectedProfileId.value === targetProfile) recordActivity('ignore', result)
    if (result) await refreshProfileAfterMutation(targetProfile)
    return result
  }

  function feedbackRequestId() {
    return requestId('feedback')
  }

  async function reactToRecommendation(kind, candidateId) {
    const targetProfile = activeProfileScope()
    if (loading.action) return null
    const requestedAction = String(kind || '').trim().toLowerCase()
    if (!['like', 'dislike'].includes(requestedAction)) throw new Error('未知的榜单反馈类型')
    const currentBoard = board.value || emptyBoard(targetProfile)
    const currentItem = currentBoard.recommendations?.find(entry => entry.candidate_id === candidateId)
    const action = currentItem?.feedback_kind === requestedAction ? 'neutral' : requestedAction
    const requestScope = [
      targetProfile,
      currentBoard.run_id || '',
      currentBoard.revision || 0,
      candidateId,
      action,
    ].join('|')
    if (!pendingFeedbackRequests.has(requestScope)) {
      pendingFeedbackRequests.set(requestScope, feedbackRequestId())
    }
    if (pendingFeedbackRequests.size > 128) {
      pendingFeedbackRequests.delete(pendingFeedbackRequests.keys().next().value)
    }
    let result
    try {
      result = await runAction(
        'feedback',
        {
          profile_id: targetProfile,
          candidate_id: candidateId,
          kind: action,
          idempotency_key: pendingFeedbackRequests.get(requestScope),
          run_id: currentBoard.run_id || '',
          board_revision: currentBoard.revision || 1,
        },
        action === 'neutral' ? '取消反馈' : action === 'like' ? '点赞' : '点踩',
        `feedback:${requestedAction}:${candidateId}`,
      )
    } catch (error) {
      if (['board_run_conflict', 'board_revision_conflict'].includes(error?.code)) {
        pendingFeedbackRequests.delete(requestScope)
        await refreshProfileAfterMutation(targetProfile)
      }
      throw error
    }
    if (!result) return null
    pendingFeedbackRequests.delete(requestScope)
    if (selectedProfileId.value === targetProfile) recordActivity(action, result)
    if (result?.board_changed) {
      await refreshProfileAfterMutation(targetProfile)
      return result
    }
    if (!sameBoard(currentBoard.run_id, currentBoard.revision)) {
      invalidateProfileCache(targetProfile)
      return result
    }
    const effectiveKind = result?.event?.kind || action
    if (currentItem) currentItem.feedback_kind = effectiveKind === 'neutral' ? '' : effectiveKind
    currentBoard.revision = Number(result?.board_revision || currentBoard.revision || 1)
    invalidateProfileCache(targetProfile)
    return result
  }

  async function restore(candidateId) {
    const targetProfile = activeProfileScope()
    const result = await runAction('restore', { profile_id: targetProfile, candidate_id: candidateId }, '恢复')
    if (result) await refreshProfileAfterMutation(targetProfile)
    return result
  }

  async function deleteArchive(candidateId) {
    const targetProfile = activeProfileScope()
    const result = await runAction('archive/delete', { profile_id: targetProfile, candidate_id: candidateId }, '删除归档')
    if (result) await refreshProfileAfterMutation(targetProfile)
    return result
  }

  async function clearProfile() {
    const targetProfile = activeProfileScope()
    const result = await runAction('profile/clear', { profile_id: targetProfile, confirm: true }, '重建画像')
    if (result) await refreshProfileAfterMutation(targetProfile)
    return result
  }

  async function updateProfileTag(kind, action, tag) {
    const targetProfile = activeProfileScope()
    const actionLabel = action === 'remove' ? '归档标签' : action === 'restore' ? '恢复标签' : '添加标签'
    const result = await runAction('profile/tags', { profile_id: targetProfile, kind, action, tag }, actionLabel)
    if (result) await refreshProfileAfterMutation(targetProfile)
    return result
  }

  async function subscribe(candidateId) {
    const targetProfile = activeProfileScope()
    const result = await runAction('subscribe', { profile_id: targetProfile, candidate_id: candidateId }, '订阅')
    if (result) await refreshProfileAfterMutation(targetProfile)
    return result
  }

  async function recordNativeDrawerOpened(candidateId) {
    const targetProfile = activeProfileScope()
    const result = await runAction(
      'attribution/native-drawer-opened',
      { profile_id: targetProfile, candidate_id: candidateId },
      '记录原生订阅交互',
      `attribution:native:${candidateId}`,
    )
    if (result) await refreshProfileAfterMutation(targetProfile)
    return result
  }

  function sameBoard(runId, revision) {
    return board.value?.run_id === runId && board.value?.revision === revision
  }

  async function recordBoardExposure(candidateIds = []) {
    const targetProfile = activeProfileScope()
    const currentBoard = board.value || emptyBoard(targetProfile)
    if (!targetProfile || !currentBoard.run_id || !currentBoard.revision) return null
    const key = `${targetProfile}:${currentBoard.run_id}:${currentBoard.revision}`
    if (recordedExposureKeys.has(key)) return null
    const payload = {
      profile_id: targetProfile,
      run_id: currentBoard.run_id,
      board_revision: currentBoard.revision,
      candidate_ids: candidateIds,
    }
    return runOperation(
      `consumption:exposure:${currentBoard.run_id}:${currentBoard.revision}`,
      async ({ isCurrent }) => {
        const response = await postApi('consumption/exposure', payload)
        if (isCurrent() && sameBoard(payload.run_id, payload.board_revision)) {
          recordedExposureKeys.add(key)
          while (recordedExposureKeys.size > EXPOSURE_CACHE_LIMIT) {
            recordedExposureKeys.delete(recordedExposureKeys.values().next().value)
          }
          board.value = { ...board.value, consumption: response?.consumption || null }
          learningHealth.value = response?.learning_health || learningHealth.value
        }
        return response
      },
      retryForProfile(targetProfile, () => recordBoardExposure(candidateIds)),
      { globalError: false, exclusive: true },
    )
  }

  async function recordRecommendationDetailOpened(candidateId) {
    const targetProfile = activeProfileScope()
    const currentBoard = board.value || emptyBoard(targetProfile)
    if (!targetProfile || !currentBoard.run_id || !currentBoard.revision) return null
    const { run_id: runId, revision } = currentBoard
    return runOperation(
      `consumption:detail:${currentBoard.run_id}:${currentBoard.revision}:${candidateId}`,
      async ({ isCurrent }) => {
        const response = await postApi('consumption/detail-opened', {
          profile_id: targetProfile,
          run_id: currentBoard.run_id,
          board_revision: currentBoard.revision,
          candidate_id: candidateId,
        })
        if (isCurrent() && sameBoard(runId, revision)) {
          board.value = { ...board.value, consumption: response?.consumption || null }
          learningHealth.value = response?.short_term?.learning_health || learningHealth.value
        }
        return response
      },
      retryForProfile(targetProfile, () => recordRecommendationDetailOpened(candidateId)),
      { globalError: false, throwOnError: false, fallback: null },
    )
  }

  async function recordConsumptionInteraction(kind, candidateId, idempotencyKey = '') {
    const targetProfile = activeProfileScope()
    const currentBoard = board.value || emptyBoard(targetProfile)
    if (!targetProfile || !currentBoard.run_id || !currentBoard.revision) return null
    const { run_id: runId, revision } = currentBoard
    return runOperation(
      `consumption:${kind}:${candidateId}`,
      async ({ isCurrent }) => {
        const response = await postApi('consumption/interaction', {
          profile_id: targetProfile,
          run_id: currentBoard.run_id,
          board_revision: currentBoard.revision,
          candidate_id: candidateId,
          kind,
          idempotency_key: idempotencyKey || requestId(`consumption:${kind}`),
        })
        if (isCurrent() && sameBoard(runId, revision)) {
          board.value = { ...board.value, consumption: response?.consumption || null }
          learningHealth.value = response?.short_term?.learning_health || learningHealth.value
        }
        return response
      },
      retryForProfile(targetProfile, () => recordConsumptionInteraction(kind, candidateId, idempotencyKey)),
      { globalError: false, throwOnError: false, fallback: null },
    )
  }

  function currentAnalysis(candidateId) {
    return analyses[candidateId] || null
  }

  async function loadAnalysis(candidateId, analysisId) {
    const targetProfile = activeProfileScope()
    const targetCandidate = String(candidateId || '').trim()
    const targetAnalysis = String(analysisId || '').trim()
    if (!targetProfile || !targetCandidate || !targetAnalysis) return null
    const key = `analysis:${targetCandidate}`
    return runOperation(
      key,
      async ({ isCurrent }) => {
        const result = await getApi('analysis', {
          profile_id: targetProfile,
          candidate_id: targetCandidate,
          analysis_id: targetAnalysis,
        })
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          delete analyses[targetCandidate]
          analyses[targetCandidate] = result
          const keys = Object.keys(analyses)
          keys.slice(0, Math.max(0, keys.length - ANALYSIS_CACHE_LIMIT)).forEach(oldKey => delete analyses[oldKey])
        }
        return result
      },
      retryForProfile(targetProfile, () => loadAnalysis(targetCandidate, targetAnalysis)),
      { globalError: false },
    )
  }

  async function commentOnAnalysis(candidateId, comment, idempotencyKey = requestId('analysis-comment')) {
    const targetProfile = activeProfileScope()
    const currentBoard = board.value || emptyBoard(targetProfile)
    const item = currentBoard.recommendations?.find(value => value.candidate_id === candidateId)
    if (!item?.analysis_id) throw new Error('当前推荐分析不可用，请刷新榜单后重试')
    const payload = {
      profile_id: targetProfile,
      candidate_id: candidateId,
      analysis_id: item.analysis_id,
      comment,
      idempotency_key: idempotencyKey,
      run_id: currentBoard.run_id || '',
      board_revision: currentBoard.revision || 1,
    }
    const result = await runAction(
      'analysis/comment',
      payload,
      '评论',
      `analysis-comment:${candidateId}`,
    )
    if (!result) return null
    if (selectedProfileId.value === targetProfile) recordActivity('analysis_comment', result)
    invalidateProfileCache(targetProfile)
    return result
  }

  return {
    archive, reactToRecommendation, restore, deleteArchive, clearProfile, updateProfileTag,
    subscribe, recordNativeDrawerOpened, recordBoardExposure, recordRecommendationDetailOpened,
    recordConsumptionInteraction, currentAnalysis, loadAnalysis, commentOnAnalysis,
  }
}
