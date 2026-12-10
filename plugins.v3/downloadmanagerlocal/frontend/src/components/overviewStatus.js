const enabled = { label: '已启用', color: 'default' }
const attention = { label: '需关注', color: 'warning' }
const statuses = {
  draft: { label: '待保存', color: 'warning' },
  disabled: { label: '未启用', color: 'default' },
  ready: enabled,
  idle: enabled,
  running: enabled,
  stopping: { label: '停止中', color: 'warning' },
  blocked: { label: '配置未就绪', color: 'warning' },
  attention,
  error: { label: '状态异常', color: 'error' },
}

export function moduleOverviewStatus(state, pending = 0) {
  const status = Object.hasOwn(statuses, state) ? statuses[state] : null
  return status === enabled && pending > 0 ? attention : status
}
