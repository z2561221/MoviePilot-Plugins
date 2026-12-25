export function emptyAttribution(profileId = '') {
  return { profile_id: profileId, records: [] }
}

export function createRankData({
  activeProfileScope, selectedProfileId, getApi, postApi, runOperation, retryForProfile,
  attribution, learningHealth, exportedData, fullResetConfirmation, sharedCache,
  invalidateProfileCache, refreshProfileAfterMutation, clearLearningViews,
}) {
  async function loadAttribution() {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return emptyAttribution()
    return runOperation(
      'attribution',
      async ({ isCurrent }) => {
        const result = await getApi('attribution', {
          profile_id: targetProfile,
        }) || emptyAttribution(targetProfile)
        if (isCurrent() && selectedProfileId.value === targetProfile) attribution.value = result
        return result
      },
      retryForProfile(targetProfile, loadAttribution),
      { globalError: false },
    )
  }

  async function loadLearningHealth() {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return null
    return runOperation(
      'learning-health',
      async ({ isCurrent }) => {
        const result = await getApi('learning-health', { profile_id: targetProfile })
        if (isCurrent() && selectedProfileId.value === targetProfile) learningHealth.value = result
        return result
      },
      retryForProfile(targetProfile, loadLearningHealth),
      { globalError: false, throwOnError: false, fallback: learningHealth.value },
    )
  }

  async function verifyAttribution() {
    const targetProfile = activeProfileScope()
    const payload = { profile_id: targetProfile }
    const result = await runOperation(
      'attribution:verify',
      () => postApi('attribution/verify', payload),
      retryForProfile(targetProfile, verifyAttribution),
      { globalError: false, exclusive: true },
    )
    if (!result) return null
    if (selectedProfileId.value === targetProfile) await Promise.allSettled([loadAttribution()])
    invalidateProfileCache(targetProfile)
    return result
  }

  async function loadDataExport() {
    const targetProfile = activeProfileScope()
    if (!targetProfile) return null
    return runOperation(
      'data:export',
      async ({ isCurrent }) => {
        const result = await getApi('data/export', {
          profile_id: targetProfile,
        })
        if (isCurrent() && selectedProfileId.value === targetProfile) exportedData.value = result
        return result
      },
      retryForProfile(targetProfile, loadDataExport),
      { globalError: false },
    )
  }

  async function resetLearning(confirm = false) {
    const targetProfile = activeProfileScope()
    const payload = { profile_id: targetProfile, confirm: confirm === true }
    const result = await runOperation(
      'data:reset-learning',
      () => postApi('data/reset/learning', payload),
      retryForProfile(targetProfile, () => resetLearning(confirm)),
      { globalError: false, exclusive: true },
    )
    if (!result || selectedProfileId.value !== targetProfile) return result
    clearLearningViews()
    sharedCache.profiles.delete(targetProfile)
    sharedCache.profiles.delete(`board:${targetProfile}`)
    await refreshProfileAfterMutation(targetProfile)
    return result
  }

  async function prepareFullReset() {
    const targetProfile = activeProfileScope()
    const payload = { profile_id: targetProfile }
    return runOperation(
      'data:reset-full-prepare',
      async ({ isCurrent }) => {
        const result = await postApi('data/reset/full/prepare', payload)
        if (isCurrent() && selectedProfileId.value === targetProfile) fullResetConfirmation.value = result
        return result
      },
      retryForProfile(targetProfile, prepareFullReset),
      { globalError: false, exclusive: true },
    )
  }

  async function resetFull(confirmationToken = '') {
    const targetProfile = activeProfileScope()
    const token = confirmationToken || fullResetConfirmation.value?.confirmation_token || ''
    const payload = {
      profile_id: targetProfile,
      confirmation_token: token,
    }
    const result = await runOperation(
      'data:reset-full',
      () => postApi('data/reset/full', payload),
      retryForProfile(targetProfile, () => resetFull(token)),
      { globalError: false, exclusive: true },
    )
    if (!result || selectedProfileId.value !== targetProfile) return result
    clearLearningViews()
    sharedCache.profiles.delete(targetProfile)
    sharedCache.profiles.delete(`board:${targetProfile}`)
    await refreshProfileAfterMutation(targetProfile)
    return result
  }

  return {
    loadAttribution, loadLearningHealth, verifyAttribution, loadDataExport,
    resetLearning, prepareFullReset, resetFull,
  }
}
