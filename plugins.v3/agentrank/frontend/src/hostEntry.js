
import { defineComponent, h, ref, shallowRef, watch } from 'vue'
import { usePluginHost } from './host.js'

/** A host identity owns a whole UI instance, including its state caches and timers. */
export function createHostEntry(Component, { closeContainer = false } = {}) {
  return defineComponent({
    name: 'AgentRankHostEntry',
    inheritAttrs: false,
    props: { ...Component.props, hostSdk: { type: Object, default: null } },
    emits: ['close', 'switch', 'save', 'layout'],
    setup(props, { attrs, emit }) {
      const child = ref(null)
      const host = usePluginHost(props, { onBack: () => child.value?.handleBack?.() === true })
      const identity = ref(0)
      const client = shallowRef(null)
      watch(() => [host.sdk, host.api, host.pluginId, host.active], () => {
        const owner = host.capture()
        identity.value += 1
        const checkOwner = () => {
          if (!owner.current()) throw Object.assign(new Error('页面已退出'), { code: 'HOST_DISPOSED' })
        }
        client.value = owner.api && new Proxy(owner.api, {
          get(target, key) {
            if (key === Symbol.for('agentrank:api-cache-source')) return target[key] || target
            const method = Reflect.get(target, key)
            if (typeof method !== 'function') return method
            return async (...args) => {
              checkOwner()
              try {
                return await method.apply(target, args)
              } finally {
                checkOwner()
              }
            }
          },
        })
      }, { immediate: true, flush: 'sync' })
      return () => host.active ? h(Component, {
        ...attrs, ...props, key: identity.value, ref: child,
        api: client.value, pluginId: host.pluginId, hostSdk: host.sdk,
        sourcePluginId: host.sdk?.context.sourcePluginId || props.sourcePluginId,
        nativeSubscribe: host.nativeSubscribe,
        onClose: () => closeContainer ? host.close(() => emit('close')) : emit('close'),
        onSwitch: (...args) => emit('switch', ...args),
        onSave: (...args) => emit('save', ...args),
        onLayout: (...args) => emit('layout', ...args),
      }) : null
    },
  })
}
