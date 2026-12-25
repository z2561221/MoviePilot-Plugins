import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { k as emptyBoard, l as sharedCacheFor, n as emptyRunProgress, o as emptyProfile, q as createRankCache, g as getPluginApi, i as isApiRequestCancellation, p as postPluginApi, _ as _export_sfc } from './hostEntry-CkMmtxFC.js';

const ANALYSIS_CACHE_LIMIT = 32;
const EXPOSURE_CACHE_LIMIT = 128;

function createRankFeedback({
  activeProfileScope, selectedProfileId, board, learningHealth, analyses, pendingFeedbackRequests,
  recordedExposureKeys, recordActivity, requestId, getApi, postApi, runAction, runOperation,
  retryForProfile, invalidateProfileCache, refreshProfileAfterMutation, loading,
}) {
  async function archive(candidateId) {
    const targetProfile = activeProfileScope();
    const result = await runAction('archive', { profile_id: targetProfile, candidate_id: candidateId }, '忽略');
    if (result && selectedProfileId.value === targetProfile) recordActivity('ignore', result);
    if (result) await refreshProfileAfterMutation(targetProfile);
    return result
  }

  function feedbackRequestId() {
    return requestId('feedback')
  }

  async function reactToRecommendation(kind, candidateId) {
    const targetProfile = activeProfileScope();
    if (loading.action) return null
    const requestedAction = String(kind || '').trim().toLowerCase();
    if (!['like', 'dislike'].includes(requestedAction)) throw new Error('未知的榜单反馈类型')
    const currentBoard = board.value || emptyBoard(targetProfile);
    const currentItem = currentBoard.recommendations?.find(entry => entry.candidate_id === candidateId);
    const action = currentItem?.feedback_kind === requestedAction ? 'neutral' : requestedAction;
    const requestScope = [
      targetProfile,
      currentBoard.run_id || '',
      currentBoard.revision || 0,
      candidateId,
      action,
    ].join('|');
    if (!pendingFeedbackRequests.has(requestScope)) {
      pendingFeedbackRequests.set(requestScope, feedbackRequestId());
    }
    if (pendingFeedbackRequests.size > 128) {
      pendingFeedbackRequests.delete(pendingFeedbackRequests.keys().next().value);
    }
    let result;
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
      );
    } catch (error) {
      if (['board_run_conflict', 'board_revision_conflict'].includes(error?.code)) {
        pendingFeedbackRequests.delete(requestScope);
        await refreshProfileAfterMutation(targetProfile);
      }
      throw error
    }
    if (!result) return null
    pendingFeedbackRequests.delete(requestScope);
    if (selectedProfileId.value === targetProfile) recordActivity(action, result);
    if (result?.board_changed) {
      await refreshProfileAfterMutation(targetProfile);
      return result
    }
    if (!sameBoard(currentBoard.run_id, currentBoard.revision)) {
      invalidateProfileCache(targetProfile);
      return result
    }
    const effectiveKind = result?.event?.kind || action;
    if (currentItem) currentItem.feedback_kind = effectiveKind === 'neutral' ? '' : effectiveKind;
    currentBoard.revision = Number(result?.board_revision || currentBoard.revision || 1);
    invalidateProfileCache(targetProfile);
    return result
  }

  async function restore(candidateId) {
    const targetProfile = activeProfileScope();
    const result = await runAction('restore', { profile_id: targetProfile, candidate_id: candidateId }, '恢复');
    if (result) await refreshProfileAfterMutation(targetProfile);
    return result
  }

  async function deleteArchive(candidateId) {
    const targetProfile = activeProfileScope();
    const result = await runAction('archive/delete', { profile_id: targetProfile, candidate_id: candidateId }, '删除归档');
    if (result) await refreshProfileAfterMutation(targetProfile);
    return result
  }

  async function clearProfile() {
    const targetProfile = activeProfileScope();
    const result = await runAction('profile/clear', { profile_id: targetProfile, confirm: true }, '重建画像');
    if (result) await refreshProfileAfterMutation(targetProfile);
    return result
  }

  async function updateProfileTag(kind, action, tag) {
    const targetProfile = activeProfileScope();
    const actionLabel = action === 'remove' ? '归档标签' : action === 'restore' ? '恢复标签' : '添加标签';
    const result = await runAction('profile/tags', { profile_id: targetProfile, kind, action, tag }, actionLabel);
    if (result) await refreshProfileAfterMutation(targetProfile);
    return result
  }

  async function subscribe(candidateId) {
    const targetProfile = activeProfileScope();
    const result = await runAction('subscribe', { profile_id: targetProfile, candidate_id: candidateId }, '订阅');
    if (result) await refreshProfileAfterMutation(targetProfile);
    return result
  }

  async function recordNativeDrawerOpened(candidateId) {
    const targetProfile = activeProfileScope();
    const result = await runAction(
      'attribution/native-drawer-opened',
      { profile_id: targetProfile, candidate_id: candidateId },
      '记录原生订阅交互',
      `attribution:native:${candidateId}`,
    );
    if (result) await refreshProfileAfterMutation(targetProfile);
    return result
  }

  function sameBoard(runId, revision) {
    return board.value?.run_id === runId && board.value?.revision === revision
  }

  async function recordBoardExposure(candidateIds = []) {
    const targetProfile = activeProfileScope();
    const currentBoard = board.value || emptyBoard(targetProfile);
    if (!targetProfile || !currentBoard.run_id || !currentBoard.revision) return null
    const key = `${targetProfile}:${currentBoard.run_id}:${currentBoard.revision}`;
    if (recordedExposureKeys.has(key)) return null
    const payload = {
      profile_id: targetProfile,
      run_id: currentBoard.run_id,
      board_revision: currentBoard.revision,
      candidate_ids: candidateIds,
    };
    return runOperation(
      `consumption:exposure:${currentBoard.run_id}:${currentBoard.revision}`,
      async ({ isCurrent }) => {
        const response = await postApi('consumption/exposure', payload);
        if (isCurrent() && sameBoard(payload.run_id, payload.board_revision)) {
          recordedExposureKeys.add(key);
          while (recordedExposureKeys.size > EXPOSURE_CACHE_LIMIT) {
            recordedExposureKeys.delete(recordedExposureKeys.values().next().value);
          }
          board.value = { ...board.value, consumption: response?.consumption || null };
          learningHealth.value = response?.learning_health || learningHealth.value;
        }
        return response
      },
      retryForProfile(targetProfile, () => recordBoardExposure(candidateIds)),
      { globalError: false, exclusive: true },
    )
  }

  async function recordRecommendationDetailOpened(candidateId) {
    const targetProfile = activeProfileScope();
    const currentBoard = board.value || emptyBoard(targetProfile);
    if (!targetProfile || !currentBoard.run_id || !currentBoard.revision) return null
    const { run_id: runId, revision } = currentBoard;
    return runOperation(
      `consumption:detail:${currentBoard.run_id}:${currentBoard.revision}:${candidateId}`,
      async ({ isCurrent }) => {
        const response = await postApi('consumption/detail-opened', {
          profile_id: targetProfile,
          run_id: currentBoard.run_id,
          board_revision: currentBoard.revision,
          candidate_id: candidateId,
        });
        if (isCurrent() && sameBoard(runId, revision)) {
          board.value = { ...board.value, consumption: response?.consumption || null };
          learningHealth.value = response?.short_term?.learning_health || learningHealth.value;
        }
        return response
      },
      retryForProfile(targetProfile, () => recordRecommendationDetailOpened(candidateId)),
      { globalError: false, throwOnError: false, fallback: null },
    )
  }

  async function recordConsumptionInteraction(kind, candidateId, idempotencyKey = '') {
    const targetProfile = activeProfileScope();
    const currentBoard = board.value || emptyBoard(targetProfile);
    if (!targetProfile || !currentBoard.run_id || !currentBoard.revision) return null
    const { run_id: runId, revision } = currentBoard;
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
        });
        if (isCurrent() && sameBoard(runId, revision)) {
          board.value = { ...board.value, consumption: response?.consumption || null };
          learningHealth.value = response?.short_term?.learning_health || learningHealth.value;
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
    const targetProfile = activeProfileScope();
    const targetCandidate = String(candidateId || '').trim();
    const targetAnalysis = String(analysisId || '').trim();
    if (!targetProfile || !targetCandidate || !targetAnalysis) return null
    const key = `analysis:${targetCandidate}`;
    return runOperation(
      key,
      async ({ isCurrent }) => {
        const result = await getApi('analysis', {
          profile_id: targetProfile,
          candidate_id: targetCandidate,
          analysis_id: targetAnalysis,
        });
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          delete analyses[targetCandidate];
          analyses[targetCandidate] = result;
          const keys = Object.keys(analyses);
          keys.slice(0, Math.max(0, keys.length - ANALYSIS_CACHE_LIMIT)).forEach(oldKey => delete analyses[oldKey]);
        }
        return result
      },
      retryForProfile(targetProfile, () => loadAnalysis(targetCandidate, targetAnalysis)),
      { globalError: false },
    )
  }

  async function commentOnAnalysis(candidateId, comment, idempotencyKey = requestId('analysis-comment')) {
    const targetProfile = activeProfileScope();
    const currentBoard = board.value || emptyBoard(targetProfile);
    const item = currentBoard.recommendations?.find(value => value.candidate_id === candidateId);
    if (!item?.analysis_id) throw new Error('当前推荐分析不可用，请刷新榜单后重试')
    const payload = {
      profile_id: targetProfile,
      candidate_id: candidateId,
      analysis_id: item.analysis_id,
      comment,
      idempotency_key: idempotencyKey,
      run_id: currentBoard.run_id || '',
      board_revision: currentBoard.revision || 1,
    };
    const result = await runAction(
      'analysis/comment',
      payload,
      '评论',
      `analysis-comment:${candidateId}`,
    );
    if (!result) return null
    if (selectedProfileId.value === targetProfile) recordActivity('analysis_comment', result);
    invalidateProfileCache(targetProfile);
    return result
  }

  return {
    archive, reactToRecommendation, restore, deleteArchive, clearProfile, updateProfileTag,
    subscribe, recordNativeDrawerOpened, recordBoardExposure, recordRecommendationDetailOpened,
    recordConsumptionInteraction, currentAnalysis, loadAnalysis, commentOnAnalysis,
  }
}

function emptyConversation() {
  return { thread: null, messages: [], commands: [] }
}

function emptyConversationStatus(profileId = '') {
  return {
    profile_id: profileId,
    thread_revision: 0,
    updated_at: '',
    latest_assistant_message_id: '',
    unread_count: 0,
    has_pending: false,
  }
}

function emptyPendingCenter(profileId = '') {
  return {
    profile_id: profileId,
    items: [],
    counts: { proposal: 0, question: 0, command: 0 },
    total: 0,
  }
}

function createRankConversation({
  activeProfileScope, selectedProfileId, requestId, getApi, postApi, runOperation,
  retryForProfile, invalidateProfileCache, conversation, conversationStatus, pendingCenter, processedCenter,
}) {
  let conversationRevision = 0;
  let statusRevision = 0;

  async function loadConversation({ markRead = false } = {}) {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return emptyConversation()
    const revision = conversationRevision;
    return runOperation(
      'conversation',
      async ({ isCurrent }) => {
        const result = await getApi('conversation', {
          profile_id: targetProfile,
          mark_read: markRead,
        }) || emptyConversation();
        if (isCurrent() && selectedProfileId.value === targetProfile && revision === conversationRevision) {
          conversation.value = result;
          if (result.status) {
            statusRevision += 1;
            conversationStatus.value = result.status;
          }
        }
        return result
      },
      retryForProfile(targetProfile, () => loadConversation({ markRead })),
      { globalError: false },
    )
  }

  async function loadConversationStatus() {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return emptyConversationStatus()
    const revision = statusRevision;
    return runOperation(
      'conversation:status',
      async ({ isCurrent }) => {
        const result = await getApi('conversation/status', {
          profile_id: targetProfile,
        }, { feedback: 'silent' }) || emptyConversationStatus(targetProfile);
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          if (revision === statusRevision) conversationStatus.value = result;
        }
        return result
      },
      retryForProfile(targetProfile, loadConversationStatus),
      { globalError: false, throwOnError: false, fallback: conversationStatus.value },
    )
  }

  async function sendConversationMessage(content, idempotencyKey = requestId('conversation')) {
    const targetProfile = activeProfileScope();
    const payload = {
      profile_id: targetProfile,
      content,
      idempotency_key: idempotencyKey,
    };
    return runOperation(
      'conversation:send',
      async ({ isCurrent }) => {
        const result = await postApi('conversation/messages', payload) || emptyConversation();
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          conversationRevision += 1;
          statusRevision += 1;
          conversation.value = result;
          conversationStatus.value = {
            ...conversationStatus.value,
            profile_id: targetProfile,
            has_pending: true,
          };
        }
        return result
      },
      retryForProfile(targetProfile, () => sendConversationMessage(content, idempotencyKey)),
      { globalError: false, exclusive: true },
    )
  }

  async function retryConversationMessage(messageId) {
    const targetProfile = activeProfileScope();
    const payload = { profile_id: targetProfile, message_id: messageId };
    return runOperation(
      `conversation:retry:${messageId}`,
      async ({ isCurrent }) => {
        const result = await postApi('conversation/messages/retry', payload) || emptyConversation();
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          conversationRevision += 1;
          statusRevision += 1;
          conversation.value = result;
          conversationStatus.value = {
            ...conversationStatus.value,
            profile_id: targetProfile,
            has_pending: true,
          };
        }
        return result
      },
      retryForProfile(targetProfile, () => retryConversationMessage(messageId)),
      { globalError: false, exclusive: true },
    )
  }

  async function respondConversationCommand(commandId, action) {
    const targetProfile = activeProfileScope();
    const payload = { profile_id: targetProfile, command_id: commandId, action };
    const result = await runOperation(
      `conversation-command:${commandId}`,
      () => postApi('conversation/commands/respond', payload),
      retryForProfile(targetProfile, () => respondConversationCommand(commandId, action)),
      { globalError: false, exclusive: true },
    );
    if (result && selectedProfileId.value === targetProfile) {
      await Promise.allSettled([loadConversation(), loadPendingCenter()]);
    }
    if (result) invalidateProfileCache(targetProfile);
    return result
  }

  async function loadPendingCenter(view = 'pending') {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return emptyPendingCenter()
    const scope = view === 'resolved' ? 'resolved' : 'pending';
    return runOperation(
      `pending:${scope}`,
      async ({ isCurrent }) => {
        const result = await getApi('pending', {
          profile_id: targetProfile,
          view: scope,
        }) || emptyPendingCenter(targetProfile);
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          if (scope === 'resolved') processedCenter.value = result;
          else pendingCenter.value = result;
        }
        return result
      },
      retryForProfile(targetProfile, () => loadPendingCenter(scope)),
      { globalError: false },
    )
  }

  async function respondPending(item, action, options = {}) {
    const targetProfile = activeProfileScope();
    const payload = {
      profile_id: targetProfile,
      item_type: item?.item_type,
      item_id: item?.item_id,
      action,
      option_id: options.optionId || '',
      custom_answer: options.customAnswer || '',
      idempotency_key: options.idempotencyKey || requestId('pending'),
    };
    const key = `pending:${item?.item_type || 'item'}:${item?.item_id || 'unknown'}`;
    const result = await runOperation(
      key,
      () => postApi('pending/respond', payload),
      retryForProfile(targetProfile, () => respondPending(item, action, { ...options, idempotencyKey: payload.idempotency_key })),
      { globalError: false, exclusive: true },
    );
    if (result && selectedProfileId.value === targetProfile) {
      await Promise.allSettled([
        loadPendingCenter('pending'),
        loadPendingCenter('resolved'),
        loadConversation(),
      ]);
    }
    if (result) invalidateProfileCache(targetProfile);
    return result
  }

  return {
    loadConversation, loadConversationStatus, sendConversationMessage, retryConversationMessage,
    respondConversationCommand, loadPendingCenter, respondPending,
  }
}

function emptyAttribution(profileId = '') {
  return { profile_id: profileId, records: [] }
}

function createRankData({
  activeProfileScope, selectedProfileId, getApi, postApi, runOperation, retryForProfile,
  attribution, learningHealth, exportedData, fullResetConfirmation, sharedCache,
  invalidateProfileCache, refreshProfileAfterMutation, clearLearningViews,
}) {
  async function loadAttribution() {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return emptyAttribution()
    return runOperation(
      'attribution',
      async ({ isCurrent }) => {
        const result = await getApi('attribution', {
          profile_id: targetProfile,
        }) || emptyAttribution(targetProfile);
        if (isCurrent() && selectedProfileId.value === targetProfile) attribution.value = result;
        return result
      },
      retryForProfile(targetProfile, loadAttribution),
      { globalError: false },
    )
  }

  async function loadLearningHealth() {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return null
    return runOperation(
      'learning-health',
      async ({ isCurrent }) => {
        const result = await getApi('learning-health', { profile_id: targetProfile });
        if (isCurrent() && selectedProfileId.value === targetProfile) learningHealth.value = result;
        return result
      },
      retryForProfile(targetProfile, loadLearningHealth),
      { globalError: false, throwOnError: false, fallback: learningHealth.value },
    )
  }

  async function verifyAttribution() {
    const targetProfile = activeProfileScope();
    const payload = { profile_id: targetProfile };
    const result = await runOperation(
      'attribution:verify',
      () => postApi('attribution/verify', payload),
      retryForProfile(targetProfile, verifyAttribution),
      { globalError: false, exclusive: true },
    );
    if (!result) return null
    if (selectedProfileId.value === targetProfile) await Promise.allSettled([loadAttribution()]);
    invalidateProfileCache(targetProfile);
    return result
  }

  async function loadDataExport() {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return null
    return runOperation(
      'data:export',
      async ({ isCurrent }) => {
        const result = await getApi('data/export', {
          profile_id: targetProfile,
        });
        if (isCurrent() && selectedProfileId.value === targetProfile) exportedData.value = result;
        return result
      },
      retryForProfile(targetProfile, loadDataExport),
      { globalError: false },
    )
  }

  async function resetLearning(confirm = false) {
    const targetProfile = activeProfileScope();
    const payload = { profile_id: targetProfile, confirm: confirm === true };
    const result = await runOperation(
      'data:reset-learning',
      () => postApi('data/reset/learning', payload),
      retryForProfile(targetProfile, () => resetLearning(confirm)),
      { globalError: false, exclusive: true },
    );
    if (!result || selectedProfileId.value !== targetProfile) return result
    clearLearningViews();
    sharedCache.profiles.delete(targetProfile);
    sharedCache.profiles.delete(`board:${targetProfile}`);
    await refreshProfileAfterMutation(targetProfile);
    return result
  }

  async function prepareFullReset() {
    const targetProfile = activeProfileScope();
    const payload = { profile_id: targetProfile };
    return runOperation(
      'data:reset-full-prepare',
      async ({ isCurrent }) => {
        const result = await postApi('data/reset/full/prepare', payload);
        if (isCurrent() && selectedProfileId.value === targetProfile) fullResetConfirmation.value = result;
        return result
      },
      retryForProfile(targetProfile, prepareFullReset),
      { globalError: false, exclusive: true },
    )
  }

  async function resetFull(confirmationToken = '') {
    const targetProfile = activeProfileScope();
    const token = confirmationToken || fullResetConfirmation.value?.confirmation_token || '';
    const payload = {
      profile_id: targetProfile,
      confirmation_token: token,
    };
    const result = await runOperation(
      'data:reset-full',
      () => postApi('data/reset/full', payload),
      retryForProfile(targetProfile, () => resetFull(token)),
      { globalError: false, exclusive: true },
    );
    if (!result || selectedProfileId.value !== targetProfile) return result
    clearLearningViews();
    sharedCache.profiles.delete(targetProfile);
    sharedCache.profiles.delete(`board:${targetProfile}`);
    await refreshProfileAfterMutation(targetProfile);
    return result
  }

  return {
    loadAttribution, loadLearningHealth, verifyAttribution, loadDataExport,
    resetLearning, prepareFullReset, resetFull,
  }
}

const {computed: computed$1,onScopeDispose,reactive,ref: ref$1,watch: watch$1} = await importShared('vue');

const ACTIVITY_LIMIT = 50;
const OPERATION_CACHE_LIMIT = 128;

/**
 * 统一管理 AgentRank Emby identity 选择、只读数据与变更动作。
 */
function useAgentRankState(api, pluginId, { boardOnly = false } = {}) {
  const sharedCache = sharedCacheFor(api, pluginId);
  const getApi = (path, params = {}, options = {}) => getPluginApi(api, pluginId, path, params, options);
  const postApi = (path, payload = {}, options = {}) => postPluginApi(api, pluginId, path, payload, options);
  const options = ref$1({ emby_identities: [], default_profile_id: '', config: {} });
  const selectedProfileId = ref$1('');
  const overview = ref$1(null);
  const board = ref$1(null);
  const profile = ref$1(null);
  const runProgress = ref$1(emptyRunProgress(''));
  const history = ref$1([]);
  const historyMeta = ref$1({ total: 0, page: 1, page_size: 15 });
  const boardHistory = ref$1([]);
  const boardHistoryMeta = ref$1({
    total: 0,
    page: 1,
    page_size: 10,
    notice: '',
    legacy_fallback: false,
  });
  const loading = reactive({ options: false, data: false, action: '' });
  const error = ref$1(null);
  const feedback = ref$1(null);
  const operations = reactive({});
  const analyses = reactive({});
  const activity = ref$1([]);
  const conversation = ref$1(emptyConversation());
  const conversationStatus = ref$1(emptyConversationStatus());
  const pendingCenter = ref$1(emptyPendingCenter());
  const processedCenter = ref$1({ ...emptyPendingCenter(), view: 'resolved' });
  const attribution = ref$1(emptyAttribution());
  const learningHealth = ref$1(null);
  const exportedData = ref$1(null);
  const fullResetConfirmation = ref$1(null);
  const secondaryProfileId = ref$1('');
  const pendingFeedbackRequests = new Map();
  const recordedExposureKeys = new Set();
  let disposed = false;

  function trimOperations(protectedKey = '') {
    const keys = Object.keys(operations);
    let excess = keys.length - OPERATION_CACHE_LIMIT;
    for (const key of keys) {
      if (excess <= 0) break
      const state = operations[key];
      if (key === protectedKey || state.loading) continue
      state.sequence += 1;
      state.retry = null;
      state.error = null;
      delete operations[key];
      excess -= 1;
    }
  }

  onScopeDispose(() => {
    disposed = true;
    Object.values(operations).forEach(state => { state.sequence += 1; });
    Object.keys(operations).forEach(key => delete operations[key]);
    Object.keys(analyses).forEach(key => delete analyses[key]);
    pendingFeedbackRequests.clear();
    recordedExposureKeys.clear();
  });

  const identities = computed$1(() => {
    const configured = options.value.config?.emby_identities;
    return Array.isArray(configured) ? configured : (options.value.emby_identities || [])
  });
  const identityOptions = computed$1(() => identities.value.map(identity => ({
    title: [identity.username, identity.server_name].filter(Boolean).join(' · '),
    value: identity.profile_id,
  })));
  const selectedIdentity = computed$1(() => identities.value.find(identity => identity.profile_id === selectedProfileId.value) || null);
  const selectedUsername = computed$1(() => overview.value?.username || selectedIdentity.value?.username || '');
  const agentDisplayName = computed$1(() => (
    overview.value?.agent_display_name
    || options.value.config?.agent_display_name
    || '克里斯蒂娜'
  ));
  const isRunning = computed$1(() => Boolean(runProgress.value?.active) || loading.action === 'refresh');

  function operationState(key) {
    const name = String(key || 'unknown');
    if (!operations[name]) {
      operations[name] = {
        loading: false,
        error: null,
        retry: null,
        updatedAt: 0,
        sequence: 0,
      };
      trimOperations(name);
    }
    return operations[name]
  }

  function clearOperationError(key) {
    const state = operationState(key);
    state.error = null;
    state.retry = null;
    if (error.value && !Object.values(operations).some(item => item.error === error.value)) {
      error.value = null;
    }
  }

  async function retryOperation(key) {
    const retry = operationState(key).retry;
    if (typeof retry !== 'function') return null
    return retry()
  }

  async function runOperation(key, task, retry, settings = {}) {
    if (disposed) return null
    const state = operationState(key);
    if (settings.exclusive && state.loading) return null
    const sequence = state.sequence + 1;
    state.sequence = sequence;
    const legacyLoading = settings.legacyLoading || '';
    const actionKey = settings.actionKey || '';
    state.loading = true;
    state.error = null;
    state.retry = null;
    if (legacyLoading) loading[legacyLoading] = true;
    if (actionKey) loading.action = actionKey;
    if (settings.globalError !== false) error.value = null;
    const isCurrent = () => !disposed && operations[key] === state && state.sequence === sequence;
    try {
      const result = await task({ isCurrent, sequence });
      if (!isCurrent()) return null
      state.updatedAt = Date.now();
      return result
    } catch (err) {
      if (isApiRequestCancellation(err)) {
        if (settings.throwOnError === false) return settings.fallback ?? null
        throw err
      }
      if (!isCurrent()) return null
      state.error = err;
      state.retry = typeof retry === 'function' ? retry : null;
      if (settings.globalError !== false) error.value = err;
      if (settings.throwOnError === false) return settings.fallback ?? null
      throw err
    } finally {
      if (isCurrent()) {
        state.loading = false;
        if (legacyLoading) loading[legacyLoading] = false;
        if (actionKey && loading.action === actionKey) loading.action = '';
        trimOperations(key);
      }
    }
  }

  function recordActivity(kind, result) {
    const entry = {
      kind,
      event: result?.event || null,
      queue_status: result?.queue_status || '',
      queue_job: result?.queue_job || null,
      recorded_at: new Date().toISOString(),
    };
    activity.value = [entry, ...activity.value].slice(0, ACTIVITY_LIMIT);
    return entry
  }

  function ensureSecondaryScope(profileId = selectedProfileId.value) {
    const target = String(profileId || '');
    if (disposed || secondaryProfileId.value === target) return
    secondaryProfileId.value = target;
    resetHistoryRequest();
    progressRevision += 1;
    Object.entries(operations).forEach(([key, state]) => {
      if (key === 'options') return
      state.sequence += 1;
      state.loading = false;
      state.error = null;
      state.retry = null;
      delete operations[key];
    });
    pendingFeedbackRequests.clear();
    recordedExposureKeys.clear();
    loading.data = false;
    loading.action = '';
    error.value = null;
    feedback.value = null;
    const username = identities.value.find(identity => identity.profile_id === target)?.username || '';
    overview.value = null;
    board.value = emptyBoard(target, username);
    profile.value = emptyProfile(target, username);
    runProgress.value = emptyRunProgress(target, username);
    history.value = [];
    historyMeta.value = { total: 0, page: 1, page_size: 15 };
    boardHistory.value = [];
    boardHistoryMeta.value = {
      total: 0,
      page: 1,
      page_size: 10,
      notice: '',
      legacy_fallback: false,
    };
    clearLearningViews();
  }

  function requireCurrentProfile(profileId) {
    if (profileId && selectedProfileId.value === profileId) return profileId
    const scopeError = new Error('画像身份已切换，请在当前身份下重新操作');
    scopeError.code = 'profile_scope_changed';
    throw scopeError
  }

  function activeProfileScope() {
    const target = selectedProfileId.value;
    ensureSecondaryScope(target);
    return target
  }

  function retryForProfile(profileId, retry) {
    return () => {
      requireCurrentProfile(profileId);
      return retry()
    }
  }

  let progressRevision = 0;
  async function loadRunProgress(profileId = selectedProfileId.value) {
    if (disposed) return null
    if (!profileId) return emptyRunProgress('')
    requireCurrentProfile(profileId);
    ensureSecondaryScope(profileId);
    const revision = ++progressRevision;
    const result = await getApi('run-progress', { profile_id: profileId }, { feedback: 'silent' });
    if (disposed || revision !== progressRevision || selectedProfileId.value !== profileId) return null
    runProgress.value = {
      ...emptyRunProgress(profileId, selectedIdentity.value?.username || ''),
      ...(result || {}),
    };
    return runProgress.value
  }

  async function runAction(path, payload, label, loadingKey = path) {
    if (disposed || loading.action) return null
    feedback.value = null;
    const execute = async ({ isCurrent }) => {
      const result = await postApi(path, payload);
      if (isCurrent()) feedback.value = { ok: true, message: `${label}已完成`, result };
      return result
    };
    try {
      const retry = () => runAction(path, payload, label, loadingKey);
      return await runOperation(
        loadingKey,
        execute,
        payload?.profile_id ? retryForProfile(payload.profile_id, retry) : retry,
        { actionKey: loadingKey },
      )
    } catch (err) {
      if (operations[loadingKey]?.error === err) {
        feedback.value = { ok: false, message: err?.message || `${label}失败` };
      }
      throw err
    }
  }

  async function refresh() {
    const targetProfile = activeProfileScope();
    if (!targetProfile || isRunning.value) return null
    const result = await runAction('refresh', { profile_id: targetProfile }, '刷新');
    if (result && selectedProfileId.value === targetProfile) {
      progressRevision += 1;
      runProgress.value = {
        ...emptyRunProgress(targetProfile, selectedIdentity.value?.username || ''),
        ...result,
      };
    }
    return result
  }

  function requestId(prefix = 'request') {
    if (globalThis.crypto?.randomUUID) return `${prefix}:${globalThis.crypto.randomUUID()}`
    return `${prefix}:${Date.now()}:${Math.random().toString(36).slice(2)}`
  }

  function clearLearningViews() {
    conversationStatus.value = emptyConversationStatus(selectedProfileId.value);
    learningHealth.value = null;
    Object.keys(analyses).forEach(key => delete analyses[key]);
    activity.value = [];
    conversation.value = emptyConversation();
    pendingCenter.value = emptyPendingCenter(selectedProfileId.value);
    processedCenter.value = { ...emptyPendingCenter(selectedProfileId.value), view: 'resolved' };
    attribution.value = emptyAttribution(selectedProfileId.value);
    exportedData.value = null;
    fullResetConfirmation.value = null;
  }

  const requests = { activeProfileScope, selectedProfileId, getApi, postApi, runOperation, retryForProfile };
  const {
    invalidateProfileCache, refreshProfileAfterMutation, loadOptions, loadProfileData,
    loadHistory, loadBoardHistory, resetHistoryRequest,
  } = createRankCache({
    ...requests, sharedCache, boardOnly, requireCurrentProfile, isDisposed: () => disposed,
    selectedIdentity, identities, ensureSecondaryScope, options, overview, board, profile,
    learningHealth, history, historyMeta, boardHistory, boardHistoryMeta,
  });
  const {
    archive, reactToRecommendation, restore, deleteArchive, clearProfile, updateProfileTag,
    subscribe, recordNativeDrawerOpened, recordBoardExposure, recordRecommendationDetailOpened,
    recordConsumptionInteraction, currentAnalysis, loadAnalysis, commentOnAnalysis,
  } = createRankFeedback({
    ...requests, board, learningHealth, analyses, pendingFeedbackRequests, recordedExposureKeys,
    recordActivity, requestId, runAction, invalidateProfileCache, refreshProfileAfterMutation, loading,
  });
  const {
    loadConversation, loadConversationStatus, sendConversationMessage, retryConversationMessage,
    respondConversationCommand, loadPendingCenter, respondPending,
  } = createRankConversation({
    ...requests, requestId, invalidateProfileCache, conversation, conversationStatus, pendingCenter, processedCenter,
  });
  const {
    loadAttribution, loadLearningHealth, verifyAttribution, loadDataExport,
    resetLearning, prepareFullReset, resetFull,
  } = createRankData({
    ...requests, attribution, learningHealth, exportedData, fullResetConfirmation, sharedCache,
    invalidateProfileCache, refreshProfileAfterMutation, clearLearningViews,
  });

  watch$1(selectedProfileId, value => ensureSecondaryScope(value), { flush: 'sync' });

  return {
    options,
    identities,
    identityOptions,
    selectedProfileId,
    selectedIdentity,
    selectedUsername,
    agentDisplayName,
    overview,
    board,
    profile,
    runProgress,
    history,
    historyMeta,
    boardHistory,
    boardHistoryMeta,
    loading,
    error,
    feedback,
    operations,
    analyses,
    activity,
    conversation,
    conversationStatus,
    pendingCenter,
    processedCenter,
    attribution,
    learningHealth,
    exportedData,
    fullResetConfirmation,
    isRunning,
    operationState,
    clearOperationError,
    retryOperation,
    loadOptions,
    loadProfileData,
    loadHistory,
    loadBoardHistory,
    loadRunProgress,
    refresh,
    archive,
    reactToRecommendation,
    restore,
    deleteArchive,
    clearProfile,
    updateProfileTag,
    subscribe,
    recordNativeDrawerOpened,
    recordBoardExposure,
    recordRecommendationDetailOpened,
    recordConsumptionInteraction,
    currentAnalysis,
    loadAnalysis,
    commentOnAnalysis,
    loadConversation,
    loadConversationStatus,
    sendConversationMessage,
    retryConversationMessage,
    respondConversationCommand,
    loadPendingCenter,
    respondPending,
    loadAttribution,
    loadLearningHealth,
    verifyAttribution,
    loadDataExport,
    resetLearning,
    prepareFullReset,
    resetFull,
  }
}

const {toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,resolveComponent:_resolveComponent,mergeProps:_mergeProps,withCtx:_withCtx,createVNode:_createVNode,createElementVNode:_createElementVNode,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode} = await importShared('vue');


const _hoisted_1 = ["aria-label"];
const _hoisted_2 = {
  class: "ar-actions__feedback-group",
  role: "group",
  "aria-label": "推荐反馈"
};
const _hoisted_3 = {
  key: 0,
  class: "ar-actions__error text-error",
  role: "alert"
};
const {computed,inject,ref,onBeforeUnmount,watch} = await importShared('vue');



const _sfc_main = {
  __name: 'RecommendationActions',
  props: {
  item: { type: Object, required: true },
  loadingAction: { type: String, default: '' },
  size: { type: String, default: 'x-small' },
  nativeSubscribe: { type: Function, default: null },
},
  emits: ['subscribe', 'archive', 'like', 'dislike', 'native-subscribe-opened'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;

const injectedNativeSubscribe = inject('moviepilot:nativeSubscribe', null);
let active = true;
let requestGeneration = 0;
onBeforeUnmount(() => { active = false; requestGeneration += 1; });
const nativeSubscribePending = ref(false);
const nativeSubscribeError = ref('');

function firstId(...values) {
  for (const value of values) {
    if (value === null || value === undefined) continue
    const text = String(value).trim();
    if (text && text !== '0') return text
  }
  return ''
}

const sourceIds = computed(() => {
  const raw = props.item?.source_ids || {};
  const value = { ...raw };
  const aliases = {
    tmdb: ['tmdb', 'tmdb_id', 'tmdbid', 'themoviedb', 'themoviedb_id'],
    douban: ['douban', 'douban_id', 'doubanid'],
    bangumi: ['bangumi', 'bangumi_id', 'bangumiid', 'bgm', 'bgm_id'],
    anilist: ['anilist', 'anilist_id', 'anilistid'],
  };
  Object.entries(aliases).forEach(([canonical, names]) => {
    if (firstId(value[canonical])) return
    const match = names.map(name => value[name]).find(valueForAlias => firstId(valueForAlias));
    if (match !== undefined) value[canonical] = match;
  });
  Object.entries(aliases).forEach(([canonical, names]) => {
    if (firstId(value[canonical])) return
    const match = [props.item?.[canonical], ...names.map(name => props.item?.[name])]
      .find(valueForAlias => firstId(valueForAlias));
    if (match !== undefined) value[canonical] = match;
  });
  return value
});

const tmdbId = computed(() => firstId(sourceIds.value.tmdb));
const doubanId = computed(() => firstId(sourceIds.value.douban));
const bangumiId = computed(() => firstId(sourceIds.value.bangumi));
const anilistId = computed(() => firstId(sourceIds.value.anilist));
const nativeSubscribe = computed(() => props.nativeSubscribe || injectedNativeSubscribe);
const nativeMediaType = computed(() => {
  const candidateId = String(props.item?.candidate_id || '').trim().toLowerCase();
  if (candidateId.startsWith('tmdb:movie:')) return '电影'
  if (candidateId.startsWith('tmdb:tv:')) return '电视剧'
  const explicitType = String(
    props.item?.mp_media_type || props.item?.metadata?.mp_media_type || '',
  ).trim().toLowerCase();
  if (explicitType === '电影' || explicitType === 'movie') return '电影'
  if (explicitType === '电视剧' || explicitType === 'tv') return '电视剧'
  return props.item?.media_type === 'movie' ? '电影' : '电视剧'
});
const alreadySubscribed = computed(() => props.item?.subscribed === true);
const likePressed = computed(() => props.item?.feedback_kind === 'like');
const dislikePressed = computed(() => props.item?.feedback_kind === 'dislike');
const likeLoading = computed(() => props.loadingAction === `feedback:like:${props.item?.candidate_id}`);
const dislikeLoading = computed(() => props.loadingAction === `feedback:dislike:${props.item?.candidate_id}`);
const actionBusy = computed(() => Boolean(props.loadingAction));

const nativeMedia = computed(() => {
  const explicitSource = String(props.item?.media_source || '').trim();
  const explicitId = firstId(props.item?.media_id);
  const fallbackId = tmdbId.value || doubanId.value || bangumiId.value || anilistId.value;
  const fallbackSource = tmdbId.value
    ? 'themoviedb'
    : doubanId.value
      ? 'douban'
      : bangumiId.value
        ? 'bangumi'
        : anilistId.value
          ? 'anilist'
          : '';
  const source = explicitSource && explicitId ? explicitSource : fallbackSource;
  const sourceId = explicitSource && explicitId ? explicitId : fallbackId;
  const media = {
    title: String(props.item?.title || props.item?.name || '').trim(),
    name: String(props.item?.title || props.item?.name || '').trim(),
    type: nativeMediaType.value,
    media_type: props.item?.media_type || '',
    year: props.item?.year ? String(props.item.year) : '',
    poster_path: String(props.item?.poster_path || '').trim(),
  };
  if (source && sourceId) {
    media.media_source = source;
    media.media_id = sourceId;
  }
  if (tmdbId.value) {
    media.tmdb_id = tmdbId.value;
  }
  if (doubanId.value) {
    media.douban_id = doubanId.value;
  }
  if (bangumiId.value) {
    media.bangumi_id = bangumiId.value;
  }
  if (anilistId.value) {
    media.anilist_id = anilistId.value;
  }
  return media
});

function openExternal(url) {
  if (url) window.open(url, '_blank', 'noopener,noreferrer');
}

function openTmdb() {
  if (!tmdbId.value) return
  const mediaPath = nativeMediaType.value === '电影' ? 'movie' : 'tv';
  openExternal(`https://www.themoviedb.org/${mediaPath}/${encodeURIComponent(tmdbId.value)}`);
}

/** 宿主拒绝或取消时停止；仅在未提供原生入口时使用插件安全链。 */
async function handleSubscribe() {
  if (!active || nativeSubscribePending.value || actionBusy.value || alreadySubscribed.value) return
  nativeSubscribeError.value = '';
  const callback = nativeSubscribe.value;
  if (typeof callback !== 'function') {
    emit('subscribe', props.item?.candidate_id);
    return
  }
  const generation = ++requestGeneration;
  const item = props.item;
  const current = () => active && generation === requestGeneration && item === props.item;
  nativeSubscribePending.value = true;
  try {
    const result = await callback(nativeMedia.value);
    if (!current()) return
    if (result?.success === true) {
      emit('native-subscribe-opened', props.item?.candidate_id);
      return
    }
    if (isApiRequestCancellation(result)) return
    nativeSubscribeError.value = result?.message || '原生订阅未受理，请检查媒体信息后重试';
  } catch (error) {
    if (!current() || isApiRequestCancellation(error)) return
    nativeSubscribeError.value = error?.message || '原生订阅暂时不可用，请重试';
  } finally {
    if (current()) nativeSubscribePending.value = false;
  }
}
watch([() => props.item, () => props.item?.candidate_id, nativeSubscribe], () => {
  requestGeneration += 1;
  nativeSubscribePending.value = false;
  nativeSubscribeError.value = '';
}, { flush: 'sync' });

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VTooltip = _resolveComponent("VTooltip");

  return (_openBlock(), _createElementBlock("div", {
    class: "ar-actions",
    role: "group",
    "aria-label": `${__props.item.title} 操作`
  }, [
    _createVNode(_component_VTooltip, {
      text: alreadySubscribed.value ? '已订阅' : '订阅',
      location: "top"
    }, {
      activator: _withCtx(({ props: tooltipProps }) => [
        _createVNode(_component_VBtn, _mergeProps(tooltipProps, {
          size: __props.size,
          variant: "flat",
          color: null,
          class: "ar-actions__button ar-actions__button--subscribe text-none",
          "prepend-icon": alreadySubscribed.value ? 'mdi-bookmark-check-outline' : 'mdi-bookmark-plus-outline',
          loading: __props.loadingAction === 'subscribe' || nativeSubscribePending.value,
          disabled: alreadySubscribed.value || (actionBusy.value && __props.loadingAction !== 'subscribe'),
          "aria-label": alreadySubscribed.value ? '已订阅' : '订阅',
          onClick: handleSubscribe
        }), {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(alreadySubscribed.value ? '已订阅' : '订阅'), 1)
          ]),
          _: 1
        }, 16, ["size", "prepend-icon", "loading", "disabled", "aria-label"])
      ]),
      _: 1
    }, 8, ["text"]),
    _createVNode(_component_VTooltip, {
      text: "打开 TMDB",
      location: "top"
    }, {
      activator: _withCtx(({ props: tooltipProps }) => [
        _createVNode(_component_VBtn, _mergeProps(tooltipProps, {
          size: __props.size,
          variant: "text",
          color: null,
          class: "ar-actions__button ar-actions__button--tmdb text-none",
          "prepend-icon": "mdi-movie-open-outline",
          disabled: !tmdbId.value,
          "aria-label": "打开 TMDB",
          onClick: openTmdb
        }), {
          default: _withCtx(() => [...(_cache[3] || (_cache[3] = [
            _createTextVNode("TMDB", -1)
          ]))]),
          _: 1
        }, 16, ["size", "disabled"])
      ]),
      _: 1
    }),
    _createElementVNode("div", _hoisted_2, [
      _createVNode(_component_VTooltip, {
        text: likePressed.value ? '已点赞' : '点赞',
        location: "top"
      }, {
        activator: _withCtx(({ props: tooltipProps }) => [
          _createVNode(_component_VBtn, _mergeProps(tooltipProps, {
            size: __props.size,
            variant: "text",
            color: null,
            class: "ar-actions__button ar-actions__button--like",
            icon: likePressed.value ? 'mdi-thumb-up' : 'mdi-thumb-up-outline',
            loading: likeLoading.value,
            disabled: actionBusy.value && !likeLoading.value,
            "aria-label": likePressed.value ? '已点赞' : '点赞',
            "aria-pressed": likePressed.value ? 'true' : 'false',
            onClick: _cache[0] || (_cache[0] = $event => (emit('like', __props.item.candidate_id)))
          }), null, 16, ["size", "icon", "loading", "disabled", "aria-label", "aria-pressed"])
        ]),
        _: 1
      }, 8, ["text"]),
      _createVNode(_component_VTooltip, {
        text: dislikePressed.value ? '已点踩' : '点踩',
        location: "top"
      }, {
        activator: _withCtx(({ props: tooltipProps }) => [
          _createVNode(_component_VBtn, _mergeProps(tooltipProps, {
            size: __props.size,
            variant: "text",
            color: null,
            class: "ar-actions__button ar-actions__button--dislike",
            icon: dislikePressed.value ? 'mdi-thumb-down' : 'mdi-thumb-down-outline',
            loading: dislikeLoading.value,
            disabled: actionBusy.value && !dislikeLoading.value,
            "aria-label": dislikePressed.value ? '已点踩' : '点踩',
            "aria-pressed": dislikePressed.value ? 'true' : 'false',
            onClick: _cache[1] || (_cache[1] = $event => (emit('dislike', __props.item.candidate_id)))
          }), null, 16, ["size", "icon", "loading", "disabled", "aria-label", "aria-pressed"])
        ]),
        _: 1
      }, 8, ["text"])
    ]),
    _createVNode(_component_VTooltip, {
      text: "忽略",
      location: "top"
    }, {
      activator: _withCtx(({ props: tooltipProps }) => [
        _createVNode(_component_VBtn, _mergeProps(tooltipProps, {
          size: __props.size,
          variant: "text",
          color: null,
          class: "ar-actions__button ar-actions__button--archive",
          icon: "mdi-eye-off-outline",
          loading: __props.loadingAction === 'archive',
          disabled: actionBusy.value && __props.loadingAction !== 'archive',
          "aria-label": "忽略",
          onClick: _cache[2] || (_cache[2] = $event => (emit('archive', __props.item.candidate_id)))
        }), null, 16, ["size", "loading", "disabled"])
      ]),
      _: 1
    }),
    (nativeSubscribeError.value)
      ? (_openBlock(), _createElementBlock("span", _hoisted_3, _toDisplayString(nativeSubscribeError.value), 1))
      : _createCommentVNode("", true)
  ], 8, _hoisted_1))
}
}

};
const RecommendationActions = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-85343862"]]);

export { RecommendationActions as R, useAgentRankState as u };
