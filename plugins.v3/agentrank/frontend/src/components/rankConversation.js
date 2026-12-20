export function emptyConversation() {
  return { thread: null, messages: [], commands: [] }
}

export function emptyConversationStatus(profileId = '') {
  return {
    profile_id: profileId,
    thread_revision: 0,
    updated_at: '',
    latest_assistant_message_id: '',
    unread_count: 0,
    has_pending: false,
  }
}

export function emptyPendingCenter(profileId = '') {
  return {
    profile_id: profileId,
    items: [],
    counts: { proposal: 0, question: 0, command: 0 },
    total: 0,
  }
}

export function createRankConversation({
  activeProfileScope, selectedProfileId, requestId, getApi, postApi, runOperation,
  retryForProfile, invalidateProfileCache, conversation, conversationStatus, pendingCenter, processedCenter,
}) {
  let conversationRevision = 0
  let statusRevision = 0

  async function loadConversation({ markRead = false } = {}) {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return emptyConversation()
    const revision = conversationRevision
    return runOperation(
      'conversation',
      async ({ isCurrent }) => {
        const result = await getApi('conversation', {
          profile_id: targetProfile,
          mark_read: markRead,
        }) || emptyConversation()
        if (isCurrent() && selectedProfileId.value === targetProfile && revision === conversationRevision) {
          conversation.value = result
          if (result.status) {
            statusRevision += 1
            conversationStatus.value = result.status
          }
        }
        return result
      },
      retryForProfile(targetProfile, () => loadConversation({ markRead })),
      { globalError: false },
    )
  }

  async function loadConversationStatus() {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return emptyConversationStatus()
    const revision = statusRevision
    return runOperation(
      'conversation:status',
      async ({ isCurrent }) => {
        const result = await getApi('conversation/status', {
          profile_id: targetProfile,
        }, { feedback: 'silent' }) || emptyConversationStatus(targetProfile)
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          if (revision === statusRevision) conversationStatus.value = result
        }
        return result
      },
      retryForProfile(targetProfile, loadConversationStatus),
      { globalError: false, throwOnError: false, fallback: conversationStatus.value },
    )
  }

  async function sendConversationMessage(content, idempotencyKey = requestId('conversation')) {
    const targetProfile = activeProfileScope()
    const payload = {
      profile_id: targetProfile,
      content,
      idempotency_key: idempotencyKey,
    }
    return runOperation(
      'conversation:send',
      async ({ isCurrent }) => {
        const result = await postApi('conversation/messages', payload) || emptyConversation()
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          conversationRevision += 1
          statusRevision += 1
          conversation.value = result
          conversationStatus.value = {
            ...conversationStatus.value,
            profile_id: targetProfile,
            has_pending: true,
          }
        }
        return result
      },
      retryForProfile(targetProfile, () => sendConversationMessage(content, idempotencyKey)),
      { globalError: false, exclusive: true },
    )
  }

  async function retryConversationMessage(messageId) {
    const targetProfile = activeProfileScope()
    const payload = { profile_id: targetProfile, message_id: messageId }
    return runOperation(
      `conversation:retry:${messageId}`,
      async ({ isCurrent }) => {
        const result = await postApi('conversation/messages/retry', payload) || emptyConversation()
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          conversationRevision += 1
          statusRevision += 1
          conversation.value = result
          conversationStatus.value = {
            ...conversationStatus.value,
            profile_id: targetProfile,
            has_pending: true,
          }
        }
        return result
      },
      retryForProfile(targetProfile, () => retryConversationMessage(messageId)),
      { globalError: false, exclusive: true },
    )
  }

  async function respondConversationCommand(commandId, action) {
    const targetProfile = activeProfileScope()
    const payload = { profile_id: targetProfile, command_id: commandId, action }
    const result = await runOperation(
      `conversation-command:${commandId}`,
      () => postApi('conversation/commands/respond', payload),
      retryForProfile(targetProfile, () => respondConversationCommand(commandId, action)),
      { globalError: false, exclusive: true },
    )
    if (result && selectedProfileId.value === targetProfile) {
      await Promise.allSettled([loadConversation(), loadPendingCenter()])
    }
    if (result) invalidateProfileCache(targetProfile)
    return result
  }

  async function loadPendingCenter(view = 'pending') {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return emptyPendingCenter()
    const scope = view === 'resolved' ? 'resolved' : 'pending'
    return runOperation(
      `pending:${scope}`,
      async ({ isCurrent }) => {
        const result = await getApi('pending', {
          profile_id: targetProfile,
          view: scope,
        }) || emptyPendingCenter(targetProfile)
        if (isCurrent() && selectedProfileId.value === targetProfile) {
          if (scope === 'resolved') processedCenter.value = result
          else pendingCenter.value = result
        }
        return result
      },
      retryForProfile(targetProfile, () => loadPendingCenter(scope)),
      { globalError: false },
    )
  }

  async function respondPending(item, action, options = {}) {
    const targetProfile = activeProfileScope()
    const payload = {
      profile_id: targetProfile,
      item_type: item?.item_type,
      item_id: item?.item_id,
      action,
      option_id: options.optionId || '',
      custom_answer: options.customAnswer || '',
      idempotency_key: options.idempotencyKey || requestId('pending'),
    }
    const key = `pending:${item?.item_type || 'item'}:${item?.item_id || 'unknown'}`
    const result = await runOperation(
      key,
      () => postApi('pending/respond', payload),
      retryForProfile(targetProfile, () => respondPending(item, action, { ...options, idempotencyKey: payload.idempotency_key })),
      { globalError: false, exclusive: true },
    )
    if (result && selectedProfileId.value === targetProfile) {
      await Promise.allSettled([
        loadPendingCenter('pending'),
        loadPendingCenter('resolved'),
        loadConversation(),
      ])
    }
    if (result) invalidateProfileCache(targetProfile)
    return result
  }

  return {
    loadConversation, loadConversationStatus, sendConversationMessage, retryConversationMessage,
    respondConversationCommand, loadPendingCenter, respondPending,
  }
}
