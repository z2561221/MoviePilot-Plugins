// Page and Config share this chunk. The host switch event can discard arguments.
let pendingSettings

export function requestModuleSettings(pluginId, module) {
  if (!['transfer', 'seed', 'tag'].includes(module)) return false
  pendingSettings = { pluginId, module, expiresAt: Date.now() + 10_000 }
  return true
}

export function takeModuleSettingsRequest(pluginId) {
  if (pendingSettings?.pluginId !== pluginId) return null
  const { module, expiresAt } = pendingSettings
  pendingSettings = undefined
  return Date.now() <= expiresAt ? module : null
}

export function requestTransferSettings(pluginId) {
  requestModuleSettings(pluginId, 'transfer')
}

export function takeTransferSettingsRequest(pluginId) {
  if (pendingSettings?.module !== 'transfer') return false
  return takeModuleSettingsRequest(pluginId) === 'transfer'
}
