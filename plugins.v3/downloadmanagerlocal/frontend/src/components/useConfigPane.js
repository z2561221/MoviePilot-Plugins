import { onScopeDispose } from 'vue'
import { getPluginApi, postPluginJsonApi } from './api'

export function useConfigPane(props) {
  let disposed = false
  onScopeDispose(() => { disposed = true })
  function configRequestScope() {
    const revision = props.draftRevision
    const pluginId = props.pluginId
    const api = props.api
    return () => !disposed && revision === props.draftRevision && pluginId === props.pluginId && api === props.api
  }
  const getApi = (path, options = {}) => getPluginApi(props.api, props.pluginId, path, options)
  const postJsonApi = (path, payload = {}, options = {}) => {
    if (!props.canManage || disposed) return Promise.reject(new Error('当前登录身份没有管理权限'))
    return postPluginJsonApi(props.api, props.pluginId, path, payload, options)
  }
  return { getApi, postJsonApi, configRequestScope }
}
