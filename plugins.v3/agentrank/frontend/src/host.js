import { inject, onActivated, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { isPluginHostSDK, PLUGIN_HOST_SDK_KEY } from './sdk/moviepilot/v1/index.js'

/** Resolve at call time: SDK api/context are live getters, not a snapshot. */
export function resolvePluginHost(props, injected = null) {
  const sdk = isPluginHostSDK(props.hostSdk) ? props.hostSdk
    : isPluginHostSDK(injected) ? injected : null
  return { sdk, api: sdk ? sdk.api : props.api,
    pluginId: sdk ? sdk.context.pluginId : props.pluginId }
}

export function usePluginHost(props, options = {}) {
  const injected = inject(PLUGIN_HOST_SDK_KEY, null)
  const legacySubscribe = inject('moviepilot:nativeSubscribe', null)
  const active = ref(true)
  let revision = 0
  let removeBack
  const resolve = () => resolvePluginHost(props, injected)
  const clearBack = () => { removeBack?.(); removeBack = undefined }
  const bindBack = () => {
    clearBack()
    const sdk = resolve().sdk
    if (active.value && options.onBack && sdk?.supports('navigation.back') && sdk.navigation?.onBack) {
      removeBack = sdk.navigation.onBack(() => active.value && options.onBack() === true)
    }
  }
  watch(() => [resolve().sdk, resolve().api, resolve().pluginId], () => {
    revision += 1
    bindBack()
  }, { immediate: true, flush: 'sync' })
  onDeactivated(() => { active.value = false; revision += 1; clearBack() })
  onActivated(() => {
    const wasInactive = !active.value
    active.value = true
    bindBack()
    if (wasInactive) options.onResume?.()
  })
  onBeforeUnmount(() => { active.value = false; revision += 1; clearBack() })
  const resolvedProps = new Proxy(props, {
    get(target, key) {
      const selected = resolve()
      if (key === 'api') return selected.api
      if (key === 'pluginId') return selected.pluginId
      if (key === 'hostSdk') return selected.sdk
      if (key === 'nativeSubscribe') {
        if (selected.sdk?.supports('subscription.create') && typeof selected.sdk.subscriptions?.create === 'function') {
          return selected.sdk.subscriptions.create
        }
        return props.nativeSubscribe || legacySubscribe
      }
      return Reflect.get(target, key)
    },
  })
  return {
    props: resolvedProps,
    get nativeSubscribe() { return resolvedProps.nativeSubscribe },
    get sdk() { return resolve().sdk },
    get api() { return resolve().api },
    get pluginId() { return resolve().pluginId },
    get active() { return active.value },
    capture() {
      const owner = resolve()
      const stamp = revision
      return { ...owner, current: () => {
        const now = resolve()
        return active.value && stamp === revision && owner.sdk === now.sdk
          && owner.api === now.api && owner.pluginId === now.pluginId
      } }
    },
    close(fallback) {
      const sdk = resolve().sdk
      if (sdk?.supports('navigation.close') && sdk.navigation?.close) return sdk.navigation.close()
      return fallback()
    },
  }
}

