const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { createRequire } = require('node:module')

const frontend = resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const requireFrontend = createRequire(resolve(frontend, 'package.json'))
const vue = requireFrontend('vue')
const compiler = requireFrontend('vue/compiler-sfc')
const nativePermission = requireFrontend('./src/components/api.js').getManagementPermission
const paginationHelpers = requireFrontend('./src/components/historyPagination.js')
const statusHelpers = requireFrontend('./src/components/overviewStatus.js')
const timeHelpers = requireFrontend('./src/components/historyTime.js')
const settle = async () => { await vue.nextTick(); await new Promise(resolve => setImmediate(resolve)); await vue.nextTick() }
const readUiSource = name => readFileSync(resolve(frontend, `src/components/${name}.vue`), 'utf8') + '\n' + readFileSync(resolve(frontend, 'src/components/ui-standard-2.css'), 'utf8') + '\n' + (name === 'Config' ? ['UploadLimitPane', 'SpeedMonitorPane', 'TagToolsPane'].map(pane => readFileSync(resolve(frontend, `src/components/${pane}.vue`), 'utf8')).join('\n') : '')
const defaults = () => ({ enabled: false, schedule_type: 'interval', interval_minutes: 5, cron: '', sample_minutes: 5,
  max_tasks: 20, source_paths: [], exclude_paths: [], notify: false, history_days: 30, rules: [] })

function compiledComponent(name, api, components) {
  const descriptor = compiler.parse(readFileSync(resolve(frontend, `src/components/${name}.vue`), 'utf8')).descriptor
  const script = compiler.compileScript(descriptor, { id: `layout-${name}`, inlineTemplate: true }).content
    .replace(/import\s*\{([\s\S]*?)\}\s*from\s*["']vue["'];?/g,
      (_match, names) => `const { ${names.replace(/\bas\b/g, ':')} } = vue`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/api['"];?/g, (_match, names) => `const { ${names} } = api`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/historyPagination['"];?/g, (_match, names) => `const { ${names} } = paginationHelpers`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/overviewStatus['"];?/g, (_match, names) => `const { ${names} } = statusHelpers`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/historyTime['"];?/g, (_match, names) => `const { ${names} } = timeHelpers`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/transferSettings['"];?/g, (_match, names) => `const { ${names} } = transferSettings`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/useConfigPane['"];?/g, (_match, names) => `const { ${names} } = paneHelpers`)
    .replace(/import (\w+) from ['"]\.\/(\w+)\.vue['"];?/g, (_match, local, target) => `const ${local} = components.${target}`)
    .replace(/^import ['"]\.\/form-layout\.css['"];?$/gm, '')
    .replace(/^import ['"]\.\/history-layout\.css['"];?$/gm, '')
    .replace(/^import ['"]\.\/ui-standard-2\.css['"];?$/gm, '')
    .replace('export default', 'return')
  const transferSettings = requireFrontend('./src/components/transferSettings.js')
  const paneSource = readFileSync(resolve(frontend, 'src/components/useConfigPane.js'), 'utf8')
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]vue['"];?/g, (_match, names) => `const { ${names} } = vue`)
    .replace(/import\s*\{([^}]+)\}\s*from\s*['"]\.\/api['"];?/g, (_match, names) => `const { ${names} } = api`)
    .replace('export function', 'function') + '\nreturn { useConfigPane }'
  const paneHelpers = new Function('vue', 'api', paneSource)(vue, api)
  return new Function('vue', 'api', 'components', 'paginationHelpers', 'statusHelpers', 'timeHelpers', 'transferSettings', 'paneHelpers', script)(vue, api, components, paginationHelpers, statusHelpers, timeHelpers, transferSettings, paneHelpers)
}

test('reseed uses date-only rounds and drills into one retry tier without mixing skipped entries', async () => {
  const requests = []
  const rounds = ['morning', 'evening'].map((task_id, i) => ({ task_id, created_at: 1700000000 + 3600 * i, status: 'completed',
    scanned: 500, matched: 1416, addition_limit: 50, submission_count: 50, scan_pending: true }))
  const why = '站点返回网页'
  const breakdown = [
    { state: 'failed', reason: why, tier: '3 天后', count: 3 }, { state: 'failed', reason: why, tier: '24 小时后', count: 22 },
    { state: 'skipped', reason: '文件路径异常', tier: '24 小时后', count: 1 },
  ]
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: rounds }),
    'reseed/results': ({ params }) => {
      requests.push(params)
      return { task_id: params.task_id, task: rounds.find(r => r.task_id === params.task_id), breakdown,
        counts: { failed: 25, added: 50, skipped: 1 }, site_counts: { 站点甲: 22, 站点乙: 3 }, state_counts: { failed: 25 },
        reason_counts: params.state === 'failed' ? { [why]: 25 } : { 文件路径异常: 1 }, total: 1,
        items: [{ state: 'failed', source_name: '样本', reason_label: why, retry_tier: '3 天后', summary: '详细回执' }] }
    },
  } })
  try {
    await settle()
    const field = name => view.all(n => n.props['aria-label'] === name)[0]
    const dates = field('选择日期').props.items
    assert.deepEqual(dates.map(d => d.title), ['2023-11-15', '2023-11-15'])
    assert.deepEqual(dates.map(d => d.value), ['morning', 'evening'])
    assert.equal(view.all(n => n.type === 'VMenu' || n.props.label === '归因分类').length, 0)
    assert.deepEqual(field('处理原因').props.items.map(x => x.value), ['', why])
    const stats = () => view.all(n => n.type === 'VBtn' && view.text(n) === '本轮统计')[0].props.onClick()
    stats()
    await settle()
    assert(view.text().includes('本轮新增已达上限，下轮将从断点继续扫描'))
    assert.equal(view.all(n => n.props['aria-label'] === why + '，共 25 条').length, 1)
    const expand = view.all(n => n.props.class === 'dm-reseed-expand')[0]
    expand.props.onClick()
    await settle()
    assert.equal(expand.props['aria-expanded'], true)
    assert.deepEqual(view.all(n => n.type === 'VBtn' && view.text(n).includes('后 · ')).map(view.text), ['24 小时后 · 22 条', '3 天后 · 3 条'])
    field(why + '，3 天后，3 条').props.onClick()
    await settle()
    assert.equal(requests.at(-1).reason_label, why)
    assert.equal(requests.at(-1).retry_tier, '3 天后')
    assert.equal(requests.at(-1).state, 'failed')
    assert.equal(requests.at(-1).offset, 0)
    field('取消重试时间筛选').props['onClick:close']()
    await settle()
    assert.equal(requests.at(-1).retry_tier, '')
    assert.equal(requests.at(-1).reason_label, why)
    stats()
    await settle()
    field('文件路径异常，共 1 条').props.onClick()
    await settle()
    assert.equal(requests.at(-1).state, 'skipped')
    assert.equal(requests.at(-1).reason_label, '文件路径异常')
    field('选择日期').props['onUpdate:modelValue']('evening')
    await settle()
    assert.equal(requests.at(-1).task_id, 'evening')
    assert.equal(requests.at(-1).reason_label, '')
    assert.equal(requests.at(-1).retry_tier, '')
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('approved reseed filters combine exact site, multiword search and reason with newest first', async () => {
  const requests = []
  const task = { task_id: 'approved', status: 'completed' }
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: [task] }),
    'reseed/results': ({ params }) => { requests.push(params); return { task_id: task.task_id, task, total: 0, items: [],
      sites: ['测试甲', '测试乙'], counts: { failed: 2 },
      reason_groups: [{ state: 'failed', reason: '站点返回网页，3 天后可重试', count: 2 }] } },
  } })
  try {
    await settle()
    assert.equal(requests[0].state, 'failed')
    assert.equal(requests[0].order, 'desc')
    const field = label => view.all(n => n.props['aria-label'] === label)[0]
    field('目标站点').props['onUpdate:modelValue']('测试甲')
    field('搜索名称或原因').props['onUpdate:modelValue']('名称 网页')
    await settle()
    assert.equal(requests.at(-1).site, '测试甲')
    assert.equal(requests.at(-1).keyword, '名称 网页')
    view.all(n => n.type === 'VBtn' && view.text(n) === '本轮统计')[0].props.onClick()
    await settle()
    const reason = view.all(n => n.type === 'button' && view.text(n).includes('站点返回网页，3 天后可重试'))[0]
    reason.props.onClick()
    await settle()
    assert.equal(requests.at(-1).reason, '站点返回网页，3 天后可重试')
    assert.equal(requests.at(-1).site, '')
    assert.equal(requests.at(-1).keyword, '')
    assert.equal(requests.at(-1).offset, 0)
    view.all(n => n.type === 'VBtn' && view.text(n) === '本轮统计')[0].props.onClick()
    await settle()
    view.all(n => n.type === 'VBtn' && view.text(n) === '查看全部记录')[0].props.onClick()
    await settle()
    assert.equal(requests.at(-1).state, 'all')
    assert.equal(requests.at(-1).reason, '')
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('approved reseed detail moves across pages and keeps the failed page available for retry', async () => {
  const task = { task_id: 'detail-round', status: 'completed' }
  let fail = true
  const requests = []
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: [task] }),
    'reseed/results': ({ params }) => {
      requests.push(params)
      if (params.offset && fail) throw new Error('测试翻页失败')
      return { task_id: task.task_id, task, total: 16, items: Array.from({ length: params.offset ? 1 : 15 }, (_, i) => ({
        result_id: String(params.offset + i), source_name: `测试记录 ${params.offset + i}`, state: 'failed',
        summary: '站点返回网页，已停止重试', retry_state: 'stopped', failure_count: 5,
      })) }
    },
  } })
  try {
    await settle()
    view.all(n => n.type === 'VBtn' && view.text(n) === '明细').at(-1).props.onClick()
    await settle()
    const next = () => view.all(n => n.type === 'VBtn' && view.text(n) === '下一条')[0]
    next().props.onClick()
    await settle()
    assert(view.text().includes('测试翻页失败'))
    assert(view.text().includes('测试记录 14'))
    fail = false
    next().props.onClick()
    await settle()
    const detail = view.all(n => n.props.class === 'dm-history-expanded')[0]
    assert(view.text(detail).includes('测试记录 15'))
    assert(view.text(detail).includes('已停止重试'))
    assert(view.text(detail).includes('5'))
    assert.equal(next().props.disabled, true)
    assert.equal(requests.at(-1).offset, 15)
    view.all(n => n.type === 'VBtn' && view.text(n) === '上一条')[0].props.onClick()
    await settle()
    assert.equal(requests.at(-1).offset, 0)
    assert(view.text(view.all(n => n.props.class === 'dm-history-expanded')[0]).includes('测试记录 14'))
    assert.equal(view.back(), true)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('approved four retry intervals reject decreasing and out of range drafts before any write', async () => {
  const view = fixture('Config')
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === 'IYUU 辅种')[0].props.onClick()
    await settle()
    view.all(n => n.type === 'button' && view.text(n) === '高级选项')[0].props.onClick()
    await settle()
    const field = label => view.all(n => view.label(n) === label && view.visible(n))[0]
    assert.deepEqual([1, 2, 3, 4].map(i => field(`第${i}次失败`).props.modelValue), [24, 3, 7, 30])
    const save = () => view.all(n => n.type === 'VBtn' && view.text(n) === '保存配置')[0].props.onClick()
    for (const invalid of [0, 366, 2.5]) {
      field('第2次失败').props['onUpdate:modelValue'](invalid)
      await save()
      await settle()
      assert.equal(view.writes.length, 0)
    }
    field('第2次失败').props['onUpdate:modelValue'](3)
    field('第3次失败').props['onUpdate:modelValue'](2)
    await save()
    await settle()
    assert.equal(view.writes.length, 0)
    assert(view.text().includes('依次不减'))
    field('第3次失败').props['onUpdate:modelValue'](7)
    field('自动重试').props['onUpdate:modelValue'](false)
    field('清除失败记录').props['onUpdate:modelValue'](true)
    await save()
    await settle()
    const saved = view.writes.find(n => n.path === 'plugin/ScopedInstance').body
    assert.equal(saved.iyuu_clear_failures, true)
    assert.equal(saved.iyuu_clearcache, false)
    assert.equal(saved.iyuu_second_retry_days, 3)
    assert.equal(saved.iyuu_fourth_retry_days, 30)
    assert.equal(field('清除失败记录').props.modelValue, false)
    assert.equal(field('清除失败记录').props.disabled, false)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('confirmed reseed cache clearing is never repeated after failed or stale readback', async () => {
  let stored = { enabled: false, external: 'keep' }
  let failReadback = false
  const view = fixture('Config', { initialConfig: stored }, {
    read: path => {
      if (path !== '') return undefined
      if (failReadback) { failReadback = false; throw new Error('测试回读失败') }
      return structuredClone(stored)
    },
    put: (_path, body) => {
      stored = structuredClone(body)
      if (body.iyuu_clear_failures) failReadback = true
      return { success: true }
    },
  })
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === 'IYUU 辅种')[0].props.onClick()
    await settle()
    view.all(n => n.type === 'button' && view.text(n) === '高级选项')[0].props.onClick()
    await settle()
    const field = label => view.all(n => view.label(n) === label && view.visible(n))[0]
    field('清除失败记录').props['onUpdate:modelValue'](true)
    field('清除全部缓存').props['onUpdate:modelValue'](true)
    const save = () => view.all(n => n.type === 'VBtn' && view.text(n) === '保存配置')[0].props.onClick()
    await save()
    await settle()
    assert(view.text().includes('配置已保存，未能回读最新状态'))
    assert.equal(field('清除失败记录').props.modelValue, false)
    assert.equal(field('清除全部缓存').props.modelValue, false)
    await save()
    await settle()
    await save()
    await settle()
    assert.equal(view.writes.filter(n => n.body.iyuu_clear_failures).length, 1)
    assert.equal(view.writes.filter(n => n.body.iyuu_clearcache).length, 1)
    assert.equal(view.writes.at(-1).body.external, 'keep')
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('legacy two-interval reseed settings expand to nondecreasing four intervals', async () => {
  const view = fixture('Config', { initialConfig: { enabled: false, iyuu_retry_hours: 240, iyuu_permanent_retry_days: 7 } })
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === 'IYUU 辅种')[0].props.onClick()
    await settle()
    view.all(n => n.type === 'button' && view.text(n) === '高级选项')[0].props.onClick()
    await settle()
    const field = label => view.all(n => view.label(n) === label && view.visible(n))[0]
    assert.deepEqual([1, 2, 3, 4].map(i => field(`第${i}次失败`).props.modelValue), [240, 10, 10, 30])
    assert.match(field('第1次失败').parent.parent.props.class, /dm-form-grid--four/)
    field('清除失败记录').props['onUpdate:modelValue'](true)
    await view.all(n => n.type === 'VBtn' && view.text(n) === '保存配置')[0].props.onClick()
    await settle()
    assert.equal(view.writes[0].body.iyuu_second_retry_days, 10)
    assert.equal(view.writes[0].body.iyuu_permanent_retry_days, 10)
    assert.equal(view.writes[0].body.iyuu_fourth_retry_days, 30)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('approved reseed rounds reset filters, preserve refreshed selection and retain full-round site options', async () => {
  const requests = []
  const runs = [{ task_id: 'new', status: 'completed' }, { task_id: 'old', status: 'completed' }]
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: runs }),
    'reseed/results': ({ params }) => { requests.push(params); return { task_id: params.task_id, task: runs.find(run => run.task_id === params.task_id),
      items: [], total: 0, sites: ['测试甲', '测试乙'], counts: { pending: 1 }, reason_groups: [{ state: 'pending', reason: '待核实', count: 1 }] } },
  } })
  try {
    await settle()
    const field = label => view.all(n => n.props['aria-label'] === label)[0]
    field('目标站点').props['onUpdate:modelValue']('测试甲')
    field('搜索名称或原因').props['onUpdate:modelValue']('样本 任务')
    await settle()
    assert.deepEqual(field('目标站点').props.items.map(item => item.value), ['', '测试甲', '测试乙'])
    field('选择日期').props['onUpdate:modelValue']('old')
    await settle()
    assert.equal(requests.at(-1).keyword, '')
    assert.equal(requests.at(-1).site, '')
    assert.equal(requests.at(-1).reason, '')
    assert.equal(requests.at(-1).state, 'failed')
    await view.refresh()
    await settle()
    assert.equal(requests.at(-1).task_id, 'old')
    view.all(n => n.type === 'VChip' && view.text(n).startsWith('待核实'))[0].props.onClick()
    await settle()
    assert.deepEqual(field('处理原因').props.items.map(item => item.value), ['', '待核实'])
    field('处理原因').props['onUpdate:modelValue']('待核实')
    await settle()
    assert.equal(requests.at(-1).state, 'pending')
    assert.equal(requests.at(-1).reason, '待核实')
    view.props.canManage = false
    await settle()
    assert.equal(view.all(n => n.type === 'VSelect').length, 0)
    assert.equal(view.all(n => n.props.class === 'dm-history-row').length, 0)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('toolbar external label keeps switch binding, permission guard and compact grouping', async () => {
  const view = fixture('Config', { initialConfig: { enabled: true } })
  try {
    await settle()
    const control = view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0]
    assert(control)
    assert.equal(control.props.label, undefined)
    assert.match(control.parent.props.class, /dm-toolbar-switch/)
    assert.equal(control.props.modelValue, true)
    assert.equal(control.props.disabled, false)
    assert.equal(view.all(node => node.props.id === control.props['aria-labelledby']).length, 1)
    control.props['onUpdate:modelValue'](false)
    await settle()
    assert.equal(control.props.modelValue, false)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('IYUU folded selectors retain all options, hidden selections and normal clear interaction', async () => {
  const sites = Array.from({ length: 20 }, (_value, index) => ({ title: `站点 ${index + 1}`, value: index + 1 }))
  const selected = sites.map(item => item.value)
  const view = fixture('Config', { initialConfig: { iyuu_sites: selected, iyuu_downloaders: ['QB'] } }, { get: { sites: async () => sites } })
  try {
    await settle()
    view.all(node => node.type === 'VListItem' && view.text(node) === 'IYUU 辅种')[0].props.onClick()
    await settle()
    view.all(node => node.type === 'button' && view.text(node) === '条件筛选')[0].props.onClick()
    await settle()
    const control = view.all(node => node.type === 'VSelect' && node.props.label === 'IYUU 匹配站点')[0]
    assert.equal(control.props.items.length, 20)
    assert.deepEqual(control.props.modelValue, selected)
    assert(Object.hasOwn(control.props, 'clearable'))
    assert.equal(view.all(node => hasClass(node, 'dm-select-chip'), control).length, 3)
    control.props['onUpdate:modelValue'](selected.slice(0, 19))
    await settle()
    assert.equal(control.props.modelValue.length, 19)
    assert(view.text(control).includes('+18'))
    control.props['onUpdate:modelValue']([])
    await settle()
    assert.deepEqual(control.props.modelValue, [])
    assert.equal(view.all(node => hasClass(node, 'dm-select-chip'), control).length, 0)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

function fixture(name, input = {}, options = {}) {
  const reads = [], writes = [], timers = [], events = [], layouts = [], listeners = new Map()
  let stored = structuredClone(options.stored || input.initialConfig || {})
  const client = {
    ...(options.hydrate ? { get: async () => ({}) } : {}),
    async put(path, body) {
      writes.push({ path, body: structuredClone(body) })
      if (options.put) return options.put(path, body)
      stored = { ...structuredClone(body), onlyonce: false, iyuu_onlyonce: false }
      return { success: true }
    },
  }
  const api = {
    getManagementPermission: (_client, optionsArg) => nativePermission({ get: async (path, requestOptions) => {
      reads.push(path)
      const permission = options.permissions ? await options.permissions(_client, props.pluginId, requestOptions) : { can_manage: true }
      return { is_active: true, is_superuser: permission.can_manage }
    } }, { ...optionsArg, timeoutMs: options.permissionTimeoutMs || 8000 }),
    getPluginApi: async (_client, _id, path, requestOptions) => {
      reads.push(path)
      if (options.read) {
        const response = options.read(path, requestOptions)
        if (response !== undefined) return response
      }
      if (options.get && Object.hasOwn(options.get, path)) return options.get[path](requestOptions)
      if (path === '') return structuredClone(stored)
      if (path === 'permissions') return options.permissions ? options.permissions(_client, _id) : { can_manage: true }
      if (path === 'auto_delete/config') return { settings: structuredClone(options.settings || defaults()), revision: 1 }
      if (path === 'auto_delete/status') return { state: 'disabled', enabled: false, active: false }
      if (path === 'reseed/status') return { status: 'idle', phase: '尚未运行' }
      if (path.startsWith('auto_delete/history')) return { items: options.autoRecords || [{ id: 'job', rule_name: '旧规则', name: '旧任务', downloader: 'QB', created_at: 1, state: 'removed' }], total: 1 }
      if (path.startsWith('rename_history')) return { items: options.renameRecords || [], total: options.renameTotal || (options.renameRecords || []).length }
      if (path.startsWith('rename_archive')) return { items: options.archiveRecords || [], total: options.archiveTotal || (options.archiveRecords || []).length }
      if (path === 'sync_delete/options') return { servers: [] }
      if (path === 'overview') return options.overview || { cards: {}, modules: options.modules || [] }
      if (path.startsWith('sync_delete/history')) {
        const jobs = (options.jobs || []).filter(job => !path.includes('pending_only=true') || job.state === 'failed')
        return { items: jobs, total: jobs.length, enabled: true }
      }
      return []
    },
    postPluginJsonApi: async (_client, _id, path, body) => {
      writes.push({ path, body })
      if (options.post) return options.post(path, body)
      if (path === 'auto_delete/config') {
        for (const [key, value] of Object.entries(body.settings)) stored['auto_delete_' + key] = structuredClone(value)
      }
      return path === 'sync_delete/dismiss' ? { job_id: body.job_id, state: 'dismissed' } : path === 'sync_delete/retry' ? { accepted: true } : { settings: body.settings, revision: 2 }
    },
    postPluginApi: async (_client, _id, path, body) => {
      writes.push({ path, body })
      return options.post ? options.post(path, body) : { code: 0 }
    }, isApiRequestCancellation: requireFrontend('./src/components/api.js').isApiRequestCancellation,
  }
  const components = {}
  for (const component of ['MultiSelectSelection', 'HistoryRow', 'HistoryPanel', 'AutoDeleteCron', 'AutoDeletePane', 'SyncDeleteDetails', 'SyncDeletePane', 'ReseedTask', 'UploadLimitPane', 'SpeedMonitorPane', 'TagToolsPane', 'Page', 'Config']) {
    components[component] = compiledComponent(component, api, components)
  }
  const element = type => ({ type, props: {}, children: [], parent: null, style: {} })
  const renderer = vue.createRenderer({
    createElement: element,
    createText: text => ({ ...element('#text'), text }), createComment: text => ({ ...element('#comment'), text }),
    insert(node, parent, anchor) {
      if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1)
      const index = anchor ? parent.children.indexOf(anchor) : -1
      parent.children.splice(index < 0 ? parent.children.length : index, 0, node)
      node.parent = parent
    },
    remove(node) { if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1); node.parent = null },
    setText(node, text) { node.text = text }, setElementText(node, text) { node.text = text; node.children = [] },
    patchProp(node, key, _old, value) { node.props[key] = key === 'onClick' && typeof value === 'function' ? event => value(event || { stopPropagation() {}, preventDefault() {} }) : value; if (key === 'style' && value) Object.assign(node.style, value) },
    parentNode: node => node.parent, nextSibling: node => node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
  })
  const props = vue.reactive({ api: client, pluginId: 'ScopedInstance', canManage: true, mode: 'config', section: 'basic', active: true, ...input })
  const container = element('root')
  const instance = vue.ref(null)
  const app = renderer.createApp({ render: () => vue.h(components[name], { ...props, ref: instance, canManage: props.canManage, onLayout: value => layouts.push(value), onSave: value => events.push(value), onClose: () => events.push('close'), onSwitch: () => events.push('switch'), onReview: value => events.push({ review: value }) }) })
  const uiNames = new Set()
  for (const component of ['MultiSelectSelection', 'HistoryRow', 'HistoryPanel', 'AutoDeleteCron', 'AutoDeletePane', 'SyncDeleteDetails', 'SyncDeletePane', 'ReseedTask', 'UploadLimitPane', 'SpeedMonitorPane', 'TagToolsPane', 'Config', 'Page']) {
    for (const match of readFileSync(resolve(frontend, `src/components/${component}.vue`), 'utf8').matchAll(/<(V\w+)\b/g)) uiNames.add(match[1])
  }
  for (const component of uiNames) app.component(component, {
    inheritAttrs: false,
    setup(_props, { attrs, slots }) {
      const open = vue.ref(false)
      if (component === 'VMenu') return () => vue.h(component, attrs, [
        ...(slots.activator?.({ props: { onClick: () => { open.value = !open.value; attrs['onUpdate:modelValue']?.(open.value) }, 'aria-expanded': open.value } }) || []),
        ...(open.value ? slots.default?.() || [] : []),
      ])
      if (component === 'VSelect') return () => vue.h(component, attrs, [attrs.label || '',
        ...(slots.selection ? (attrs.modelValue || []).flatMap((value, index) => {
          const item = (attrs.items || []).find(item => (item.value ?? item) === value)
          return slots.selection({ item: { title: item?.title ?? String(value), value }, index })
        }) : []),
      ])
      return () => vue.h(component, attrs, component === 'VDialog' && !(attrs.modelValue ?? attrs['model-value']) ? []
        : [attrs.label || '', ...Object.values(slots).flatMap(slot => slot())])
    },
  })
  const savedGlobals = { document: global.document, window: global.window, setInterval: global.setInterval, clearInterval: global.clearInterval }
  global.document = { visibilityState: 'visible', addEventListener(name, callback) {
    const callbacks = listeners.get(name) || new Set()
    callbacks.add(callback)
    listeners.set(name, callbacks)
  }, removeEventListener(name, callback) { listeners.get(name)?.delete(callback) } }
  global.window = { setInterval: callback => (timers.push(callback), timers.length), clearInterval() {}, get localStorage() { return options.storage } }
  global.setInterval = callback => (timers.push(callback), timers.length)
  global.clearInterval = () => {}
  const warnings = [], errors = []
  app.config.warnHandler = message => warnings.push(message)
  app.config.errorHandler = error => errors.push(String(error))
  app.mount(container)
  const visible = node => node.style.display !== 'none' && (!node.parent || visible(node.parent))
  const all = (predicate, node = container) => [...(predicate(node) ? [node] : []), ...node.children.flatMap(child => all(predicate, child))]
  const text = (node = container) => node.type === '#comment' ? '' : String(node.text || '') + node.children.map(text).join('')
  const label = node => node.props.label || (node.props['aria-labelledby'] ? text(all(target => target.props.id === node.props['aria-labelledby'])[0] || { type: '', children: [] }) : '')
  return { props, reads, writes, events, layouts, timers, listeners, warnings, errors, all, text, label, visible, refresh: () => instance.value?.refresh(), back: () => instance.value?.handleBack?.(), close() {
    app.unmount()
    Object.assign(global, savedGlobals)
  } }
}

test('automatic deletion keeps idle configuration quiet and shows stop only while scanning', async () => {
  for (const mode of ['config', 'history']) {
    let state = 'idle'
    const view = fixture('AutoDeletePane', { mode, section: 'basic' }, {
      settings: { ...defaults(), enabled: true },
      get: { 'auto_delete/status': async () => ({ state, enabled: true, active: true }) },
    })
    try {
      await settle()
      const group = view.all(node => node.props['aria-label'] === '自动删除运行操作')[0]
      assert(group)
      assert.equal(group.props.role, 'group')
      if (mode === 'config') {
        assert(String(group.props.class).includes('dm-heading-actions'))
        assert.deepEqual(view.all(node => node.type === 'VBtn', group).map(node => view.text(node)), ['运行一次'])
        assert.equal(view.all(node => node.type === 'VBtn' && view.text(node) === '刷新').length, 0)
        await view.all(node => node.type === 'VBtn', group)[0].props.onClick()
        await settle()
        state = 'running'
        await view.refresh()
        await settle()
      }
      const buttons = view.all(node => node.type === 'VBtn', group)
      assert.deepEqual(buttons.map(node => view.text(node)), ['运行一次', '停止运行'])
      for (const button of buttons) {
        assert.equal(Array.from(view.text(button)).length, 4)
        assert.equal(button.props.size, 'small')
        assert.equal(button.props.variant, 'tonal')
        assert.equal(button.props.disabled, mode === 'config' && button === buttons[0])
        assert(button.props.title)
        assert(button.props['prepend-icon'])
      }
      assert.match(buttons[0].props.title, /一轮/)
      assert.match(buttons[1].props.title, /停用/)
      assert.equal(view.writes.length, mode === 'config' ? 1 : 0)
      await buttons[0].props.onClick()
      await settle()
      await buttons[1].props.onClick()
      await settle()
      assert.deepEqual(view.writes.map(item => item.path), ['auto_delete/run', 'auto_delete/stop'])
      view.props.canManage = false
      await settle()
      assert(view.all(node => node.type === 'VBtn', group).every(node => node.props.disabled))
      assert.deepEqual(view.errors, [])
      assert.deepEqual(view.warnings, [])
    } finally { view.close() }
  }
})

test('audit fix masks IYUU credentials, resets disclosure and hides values without management permission', async () => {
  let admin = true
  const view = fixture('Config', { initialConfig: { enabled: true, iyuu_enabled: true, iyuu_token: 'audit-only-token' } }, {
    permissions: async () => ({ can_manage: admin }),
  })
  try {
    await settle()
    const navigate = async title => {
      view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
    }
    const token = () => view.all(node => node.props.label === 'IYUU Token')[0]
    const reveal = () => view.all(node => node.type === 'VBtn' && node.props['aria-label'] === '显示 IYUU Token')[0]
    await navigate('IYUU 辅种')
    assert.equal(token().props.type, 'password')
    assert.equal(token().props.modelValue, 'audit-only-token')
    reveal().props.onClick()
    await settle()
    assert.equal(token().props.type, 'text')
    await navigate('转移做种')
    await navigate('IYUU 辅种')
    assert.equal(token().props.type, 'password')
    admin = false
    view.props.api = { ...view.props.api }
    await settle()
    assert.equal(token().props.modelValue, '')
    assert.equal(token().props.disabled, true)
    assert.equal(Boolean(reveal()), false)
    admin = true
    await view.all(node => node.type === 'VBtn' && view.text(node) === '重新检查')[0].props.onClick()
    await settle()
    assert.equal(token().props.modelValue, 'audit-only-token')
    assert.equal(token().props.type, 'password')
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('audit fix disables all editable configuration controls while retaining navigation and permission retry', async () => {
  const view = fixture('Config', { initialConfig: {
    upload_limit_downloaders: ['QB'], speed_monitor_downloaders: ['QB'],
    sync_delete_local_paths: '/emby#/media', sync_delete_cloud_paths: '/emby#/strm#/cloud#/local',
  } }, { permissions: async () => ({ can_manage: false }),
    settings: { ...defaults(), rules: [{ id: 'readonly', name: '只读规则', enabled: false, conditions: {}, ignore_case: true }] },
    get: { downloaders: async () => [{ title: 'QB', value: 'QB', type: 'qbittorrent' }] },
  })
  const inputs = new Set(['VTextField', 'VTextarea', 'VSelect', 'VSwitch', 'VCronField', 'VCheckbox', 'VCheckboxBtn'])
  try {
    await settle()
    for (const title of ['转移做种', 'IYUU 辅种', '命名补刀', '站点标签', '做种校验', '速度监控', '上传限速', '同步删除', '自动删除']) {
      view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      const subs = view.all(node => node.type === 'button' && view.visible(node)).map(node => view.text(node))
      for (const sub of subs) {
        view.all(node => node.type === 'button' && view.text(node) === sub)[0].props.onClick()
        await settle()
        for (const input of view.all(node => inputs.has(node.type) && view.visible(node))) {
          assert.equal(input.props.disabled, true, `${title}/${sub}/${view.label(input)}`)
        }
      }
    }
    assert(view.all(node => node.type === 'VBtn' && view.text(node) === '重新检查').length)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('audit fix keeps read-only synchronization mapping handlers from mutating the draft', async () => {
  const form = { sync_delete_local_paths: '/emby#/media', sync_delete_cloud_paths: '' }
  const view = fixture('SyncDeletePane', { mode: 'config', section: 'filter', canManage: false, form })
  try {
    await settle()
    const add = view.all(node => node.type === 'VBtn' && view.text(node) === '添加映射')[0]
    assert.equal(add.props.disabled, true)
    add.props.onClick()
    await settle()
    assert.equal(form.sync_delete_local_paths, '/emby#/media')
    const summary = view.all(node => node.type === 'summary')[0]
    summary.props.onClick({ preventDefault() {} })
    await settle()
    const input = view.all(node => node.props.label === 'Emby 媒体目录')[0]
    assert.equal(input.props.disabled, true)
    input.props['onUpdate:modelValue']('/changed')
    view.all(node => node.type === 'VBtn' && view.text(node) === '移除映射')[0].props.onClick()
    await settle()
    assert.equal(form.sync_delete_local_paths, '/emby#/media')
    assert.deepEqual(view.writes, [])
  } finally { view.close() }
})

test('audit fix serializes naming record mutations and unlocks after completion', async () => {
  for (const [tab, copy, endpoint] of [
    ['命名记录', '恢复原名', 'recovery_torrent'], ['命名记录', '删除记录', 'delete_rename_history'],
    ['归档记录', '恢复记录', 'restore_rename_archive'], ['归档记录', '删除记录', 'delete_rename_archive'],
  ]) {
    let finish
    const pending = new Promise(resolve => { finish = resolve })
    const view = fixture('Page', {}, {
      renameRecords: [{ hash: 'audit-record', success: true, after_name: '审查记录' }],
      archiveRecords: [{ hash: 'audit-record', name: '审查记录', category: 'failed' }], post: () => pending,
    })
    try {
      await settle()
      await view.all(node => node.type === 'VListItem' && view.text(node) === tab)[0].props.onClick()
      await settle()
      await openHistoryRow(view)
      const button = view.all(node => node.type === 'VBtn' && view.text(node) === copy)[0]
      let running = button.props.onClick()
      await settle()
      if (copy === '删除记录') {
        assert.equal(view.writes.length, 0)
        running = view.all(node => node.type === 'VBtn' && view.text(node) === '确认删除')[0].props.onClick()
        await settle()
      }
      assert.equal(button.props.disabled, true)
      assert.equal(button.props.loading, true)
      await button.props.onClick()
      await view.all(node => node.type === 'VBtn' && view.text(node) === '命名补刀')[0].props.onClick()
      assert.deepEqual(view.writes, [{ path: endpoint, body: { hash: 'audit-record' } }])
      finish({ code: 0, msg: '测试已完成' })
      await running
      await settle()
      assert.equal(button.props.disabled, false)
      assert.equal(Boolean(button.props.loading), false)
      assert.deepEqual(view.errors, [])
    } finally { finish?.({ code: 0 }); view.close() }
  }
})

test('audit fix releases failed record mutations and ignores the old instance result', async () => {
  let finish
  let fail = true
  const pending = new Promise(resolve => { finish = resolve })
  const view = fixture('Page', {}, { renameRecords: [{ hash: 'audit-record', success: true, after_name: '审查记录' }],
    post: async () => { if (fail) throw new Error('测试拒绝'); return pending },
  })
  try {
    await settle()
    await view.all(node => node.type === 'VListItem' && view.text(node) === '命名记录')[0].props.onClick()
    await settle()
    await openHistoryRow(view)
    const button = view.all(node => node.type === 'VBtn' && view.text(node) === '删除记录')[0]
    await button.props.onClick()
    await settle()
    await view.all(node => node.type === 'VBtn' && view.text(node) === '确认删除')[0].props.onClick()
    await settle()
    assert.equal(button.props.disabled, false)
    fail = false
    await button.props.onClick()
    await settle()
    const running = view.all(node => node.type === 'VBtn' && view.text(node) === '确认删除')[0].props.onClick()
    await settle()
    view.props.pluginId = 'OtherInstance'
    await settle()
    finish({ code: 0, msg: '旧实例结果' })
    await running
    await settle()
    assert(!view.text().includes('旧实例结果'))
    assert.equal(view.writes.length, 2)
    assert.deepEqual(view.errors, [])
  } finally { finish?.({ code: 0 }); view.close() }
})

test('audit fix exposes a single detail control without nested button semantics', async () => {
  const view = fixture('HistoryRow', { name: '审查记录', status: '成功' })
  try {
    const summary = view.all(node => node.props.class === 'dm-history-summary')[0]
    assert.equal(summary.props.role, undefined)
    assert.equal(summary.props.tabindex, undefined)
    assert.equal(typeof summary.props.onClick, 'function')
    const buttons = view.all(node => node.type === 'VBtn', summary)
    assert.equal(buttons.length, 1)
    assert.equal(buttons[0].props['aria-haspopup'], 'dialog')
    buttons[0].props.onClick()
    await settle()
    assert.equal(buttons[0].props['aria-expanded'], true)
    assert.equal(view.back(), true)
    await settle()
    assert.equal(buttons[0].props['aria-expanded'], false)
    assert.deepEqual(view.writes, [])
  } finally { view.close() }
})

test('one-shot configuration puts explicit actions in module headings without trigger switches', async () => {
  const view = fixture('Config', { initialConfig: { enabled: true } })
  try {
    await settle()
    for (const title of ['转移做种', 'IYUU 辅种']) {
      await view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      const once = view.all(node => node.type === 'VSwitch' && view.label(node) === '运行一次')
      if (title === '转移做种') {
        assert.equal(once.length, 0)
        const button = view.all(node => node.type === 'VBtn' && view.text(node) === '运行一次')[0]
        assert.equal(button.props.size, 'small')
        assert.equal(button.props.variant, 'tonal')
        assert(button.parent.props.class.includes('dm-transfer-heading'))
      } else {
        assert.equal(once.length, 0)
        const button = view.all(node => node.type === 'VBtn' && view.text(node) === '运行一次')[0]
        assert(button)
        assert.equal(button.props.size, 'small')
        assert.equal(button.props.variant, 'tonal')
        assert(button.parent.props.class.includes('dm-form-section-heading'))
      }
      assert.deepEqual(view.writes, [])
    }
  } finally { view.close() }
})

test('symmetric review copy keeps the original retry confirmation and ignore permission boundary', async () => {
  const job = { id: 'copy-review', state: 'failed', event: { name: '待处理媒体' }, error: '原任务未完成',
    review: { revision: 'b'.repeat(64), retry_allowed: true, dismiss_allowed: true } }
  const view = fixture('SyncDeletePane', { mode: 'history' }, { jobs: [job] })
  try {
    await settle()
    await openHistoryRow(view)
    const actions = view.all(node => node.type === 'VBtn' && ['核验重试', '忽略记录'].includes(view.text(node)))
    assert.deepEqual(actions.map(node => view.text(node)), ['核验重试', '忽略记录'])
    assert(actions.every(node => node.props.size === 'small'))
    assert.match(actions[0].props.title, /重新核验/)
    assert.deepEqual(view.writes, [])
    await actions[0].props.onClick()
    await settle()
    assert(view.text().includes('确认重新执行'))
    assert(view.text().includes('可能继续删除文件'))
    assert.deepEqual(view.writes, [])
    view.props.canManage = false
    await settle()
    const confirm = view.all(node => node.type === 'VBtn' && view.text(node) === '确认重试')[0]
    assert.equal(confirm.props.disabled, true)
  } finally { view.close() }
})

test('configuration shows its core pipeline, three navigation groups and all nine module shortcuts', async () => {
  const view = fixture('Config', { initialConfig: {} })
  try {
    await settle()
    const hasClass = (node, name) => String(node.props.class || '').split(' ').includes(name)
    const pipeline = view.all(node => hasClass(node, 'dm-pipeline'))[0]
    assert.deepEqual(view.all(node => hasClass(node, 'dm-pipeline-step'), pipeline).map(node => view.text(node)),
      ['速度监控', '转移做种', '命名 / 标签 / 校验', 'IYUU 辅种'])
    assert(view.text().includes('上传限速按需调控'))
    assert(view.text().includes('同步删除核验范围'))
    assert(view.text().includes('自动删除先调试后确认'))
    const groups = view.all(node => hasClass(node, 'dm-nav-group-title'))
    assert.deepEqual(groups.map(node => view.text(node)), ['自动化链路', '速率调控', '清理维护'])
    const titles = view.all(node => node.type === 'VListItem').map(node => view.text(node))
    assert.deepEqual(titles, ['运行总览', '转移做种', '命名补刀', '站点标签', '做种校验', 'IYUU 辅种', '速度监控', '上传限速', '同步删除', '自动删除'])
    const modules = view.all(node => node.props['data-module'])
    assert.deepEqual(modules.map(node => node.props['data-module']),
      ['transfer', 'rename', 'tag', 'seed', 'iyuu', 'monitor', 'upload', 'sync_delete', 'auto_delete'])
    assert.equal(view.all(node => node.type === 'VTextField' || node.type === 'VSelect' || node.type === 'VTextarea').length, 0)
    const enable = view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0]
    assert.equal(enable.props.density, 'compact')
    for (const module of modules) {
      const shortcut = view.all(node => node.props.role === 'button', module)[0]
      assert.equal(shortcut.props.tabindex, '0')
      await shortcut.props.onClick()
      await settle()
      assert.equal(view.all(node => hasClass(node, 'dm-pipeline')).length, 0)
      const nav = view.all(node => node.type === 'VListItem' && view.text(node) === '运行总览')[0]
      await nav.props.onClick()
      await settle()
    }
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('Page and Config leave theme ownership to the host without controls or preference writes', async () => {
  for (const name of ['Page', 'Config']) {
    const view = fixture(name, { canManage: false, initialConfig: { speed_monitor_interval_seconds: 23 } }, { permissions: async () => ({ can_manage: false }) })
    try {
      await settle()
      assert.equal(view.all(node => node.props['aria-label'] === '界面主题').length, 0)
      assert.equal(view.all(node => node.props.role === 'menuitemradio').length, 0)
      const root = view.all(node => String(node.props.class || '').split(' ').includes('dm-ui'))[0]
      assert.equal(root.props['data-dm-theme'], undefined)
      for (const dialog of view.all(node => node.type === 'VDialog')) {
        assert.equal(dialog.props['content-props'], undefined)
      }
      assert.deepEqual(view.writes, [])
      assert.deepEqual(view.events, [])
      assert.deepEqual(view.errors, [])
      assert.deepEqual(view.warnings, [])
    } finally { view.close() }
  }
})

test('configuration renders real numbered pipeline and all three-part module cards', async () => {
  const view = fixture('Config', { initialConfig: { enabled: true, transfer_enabled: true } })
  try {
    await settle()
    const numbered = view.all(node => String(node.props.class || '').includes('dm-node-number'))
    assert.deepEqual(numbered.map(node => view.text(node)), ['01', '02', '03', '04'])
    const cards = view.all(node => node.props['data-module'])
    assert.equal(cards.length, 9)
    for (const card of cards) {
      assert.match(view.text(card), /转移做种|IYUU 辅种|命名补刀|站点标签|做种校验|速度监控|上传限速|同步删除|自动删除/)
      assert(card.children.some(node => node.type === 'footer'))
    }
    assert.equal(view.all(node => node.type === 'VCard' && /dm-card|dm-module-link/.test(node.props.class || '')).length, 0)
    assert.deepEqual(view.writes, [])
  } finally { view.close() }
})

test('configuration sidebar hides status dots and overview retains draft status', async () => {
  const view = fixture('Config', { initialConfig: { enabled: true, transfer_enabled: true } }, { modules: [
    { key: 'transfer', enabled: true, state: 'running', detail: '等待转种完成' },
    { key: 'iyuu', enabled: true, state: 'idle' },
    { key: 'upload', enabled: true, state: 'running' },
    { key: 'rename', enabled: false, state: 'disabled' },
    { key: 'seed', enabled: true, state: 'blocked' },
    { key: 'tag', enabled: true, state: 'error' },
    { key: 'auto_delete', enabled: true, state: 'stopping' },
    { key: 'sync_delete', enabled: true, state: 'attention', pending: 2 },
  ] })
  try {
    await settle()
    const dots = view.all(node => String(node.props.class || '').includes('dm-nav-status'))
    assert.equal(dots.length, 0)
    const status = key => view.all(node => node.type === 'VChip', view.all(node => node.props['data-module'] === key)[0])[0]
    for (const [key, label, color] of [
      ['transfer', '已启用', 'default'], ['iyuu', '已启用', 'default'], ['upload', '已启用', 'default'],
      ['rename', '未启用', 'default'], ['seed', '配置未就绪', 'warning'], ['tag', '状态异常', 'error'],
      ['auto_delete', '停止中', 'warning'], ['sync_delete', '需关注', 'warning'],
    ]) {
      assert.equal(view.text(status(key)), label)
      assert.equal(status(key).props.color, color)
    }
    assert.doesNotMatch(view.text(), /待触发|待获取|运行中/)
    const review = view.all(node => node.props['data-review-module'] === 'sync_delete')[0]
    assert.equal(review.props.size, 'small')
    assert.equal(review.props.variant, 'text')
    await view.all(node => node.type === 'VListItem' && view.text(node) === '转移做种')[0].props.onClick()
    await settle()
    const enable = view.all(node => node.type === 'VSwitch' && view.label(node) === '启用转移做种')[0]
    enable.props['onUpdate:modelValue'](false)
    await view.all(node => node.type === 'VListItem' && view.text(node) === '运行总览')[0].props.onClick()
    await settle()
    const module = view.all(node => node.props['data-module'] === 'transfer')[0]
    assert(view.text(module).includes('待保存'))
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('detail overview keeps four KPIs, paired runtime panels and eight compact module rows', async () => {
  const modules = [
    { key: 'transfer', state: 'idle' },
    { key: 'iyuu', state: 'blocked' },
    { key: 'rename', state: 'running', pending: 2 },
    { key: 'seed', state: 'idle' },
    { key: 'tag', title: '站点标签', state: 'idle', metrics: { 'Tracker 映射': 3 } },
    { key: 'sync_delete', title: '同步删除', state: 'attention', pending: 2, metrics: { '已完成': 11 } },
    { key: 'auto_delete', title: '自动删除', state: 'idle', pending: 0 },
  ]
  const view = fixture('Page', {}, { modules, overview: {
    cards: { transfer: { active: true, today_success: 2, today_fallback: 1, success_total: 10 }, iyuu: { enabled: true },
      pieces: { configured: true, enabled: true, today_success: 3, today_fail: 2, success_total: 11 }, seed: { autostart: true } },
    modules, archive: { active_failed: 2, archived: 12 }, speed_monitor: { service_status: 'idle' }, upload_limit: { service_status: 'running' },
    auto_delete: { debug_rules: 1, delete_rules: 0 },
  } })
  try {
    await settle()
    const hasClass = (node, name) => String(node.props.class || '').split(' ').includes(name)
    const pane = view.all(node => hasClass(node, 'dm-overview-pane'))[0]
    const sections = pane.children.filter(node => node.type !== '#comment').map(node => String(node.props.class || ''))
    assert.match(sections[0], /dm-page-heading/)
    assert.match(sections[1], /dm-overview-stat-grid/)
    assert.match(sections[2], /dm-attention-panel/)
    assert.match(sections[3], /dm-runtime-grid/)
    assert.match(sections[4], /dm-feature-section/)
    assert.equal(sections.length, 5)
    assert.deepEqual(view.all(node => hasClass(node, 'dm-overview-stat-label')).map(node => view.text(node)), ['今日成功', '总上传速率', '待关注项', '异常数量'])
    assert.deepEqual(view.all(node => node.props['data-runtime-section']).map(node => node.props['data-runtime-section']), ['speed-monitor', 'upload-limit'])
    const features = view.all(node => hasClass(node, 'dm-feature-card'))
    assert.deepEqual(features.map(node => view.text(view.all(item => hasClass(item, 'dm-feature-title'), node)[0])),
      ['转移做种', 'IYUU 辅种', '辅种补查', '命名补刀', '做种校验', '站点标签', '同步删除', '自动删除'])
    assert.deepEqual(features.map(node => view.text(view.all(item => item.type === 'VChip', node)[0])),
      ['已启用', '配置未就绪', '已启用', '需关注', '已启用', '已启用', '需关注', '已启用'])
    const actions = features.filter(node => node.props.role === 'button')
    assert.deepEqual(actions.map(node => node.props['aria-label']), ['查看转移做种', '查看IYUU 辅种', '查看辅种补查', '查看命名补刀', '查看做种校验', '查看站点标签', '查看同步删除', '查看自动删除'])
    assert(actions.every(node => node.props.tabindex === 0 && node.props.onKeydown))
    assert(features.every(node => view.all(item => item.type === 'VBtn', node).length === 0))
    assert.match(view.text(features[2]), /成功 3 · 失败 2 · 累计 8/)
    assert.match(view.text(features[3]), /待处理 2 项 · 已归档 12 条/)
    assert.doesNotMatch(view.text(pane.children.at(-1)), /待触发|待获取|随 IYUU|自动开始|仅校验|处理中|2 \/ 12/)
    actions[3].props.onClick()
    await settle()
    assert(view.reads.some(path => path.startsWith('rename_history')))
    view.all(node => node.type === 'VListItem' && view.text(node) === '运行总览')[0].props.onClick()
    await settle()
    assert(view.text().includes('今日 2 · 兜底 1 · 累计 8'))
    assert(view.text().includes('调试 1 · 正式 0 · 待处理 0'))
    assert(!view.text().includes('运行链路'))
    assert(!view.text().includes('当前状态与模块指标'))
    const syncAttention = view.all(node => hasClass(node, 'dm-attention-item') && view.text(node).includes('同步删除需要关注'))[0]
    view.all(node => node.type === 'VBtn' && view.text(node) === '查看', syncAttention)[0].props.onClick()
    await settle()
    assert(view.reads.some(path => path.startsWith('sync_delete/history') && path.includes('pending_only=true')))
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('upload usage reads real rates and positive global limits, clamps the bar and preserves read-only navigation', async () => {
  const view = fixture('Page', {}, { renameRecords: [{ hash: 'named', success: true }], overview: {
    cards: {}, modules: [], speed_monitor: { service_status: 'disabled' },
    upload_limit: { service_status: 'running', downloaders: [
      { id: 'half', total_limit_kib: 100, upload_rate_bps: 51200 },
      { id: 'over', total_limit_kib: 100, upload_rate_bps: 204800 },
      { id: 'unlimited', total_limit_kib: 0, upload_rate_bps: 51200 },
      { id: 'missing', total_limit_kib: 100 },
    ] },
  } })
  try {
    await settle()
    const bars = view.all(node => node.type === 'VProgressLinear' && node.props['aria-label']?.includes('实时上传占全局上限'))
    assert.deepEqual(bars.map(node => node.props['model-value']), [50, 100])
    assert(bars.every(node => node.props.height === '6' && Object.hasOwn(node.props, 'rounded')))
    const tones = view.all(node => ['dm-overview-stat', 'dm-status-surface'].every(name => String(node.props.class || '').split(' ').includes(name)))
    assert.deepEqual(tones.map(node => node.props['data-tone']), ['default', 'default', 'default', 'default'])
    const shortcut = view.all(node => node.props['aria-label'] === '查看命名补刀')[0]
    shortcut.props.onClick()
    await settle()
    assert(view.reads.some(path => path.startsWith('rename_history?')))
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('overview attention keeps one full-width column and a trailing action track for one to three items', async () => {
  const source = readFileSync(resolve(frontend, 'src/components/ui-standard-2.css'), 'utf8')
  const compiled = compiler.compileStyle({ source, filename: 'ui-standard-2.css', id: 'attention-tracks' })
  assert.deepEqual(compiled.errors, [])
  const lists = [], items = []
  compiled.rawResult.root.walkRules(rule => {
    if (rule.selector === '.dm-page .dm-attention-list') lists.push(rule)
    if (rule.selector === '.dm-page .dm-attention-item') items.push(rule)
  })
  const value = (rule, property) => rule.nodes.find(node => node.prop === property)?.value
  assert.equal(lists.length, 1)
  assert.equal(value(lists[0], 'display'), 'grid')
  assert.equal(value(lists[0], 'grid-template-columns'), 'minmax(0, 1fr)')
  assert.equal(items.length, 1)
  assert.equal(value(items[0], 'display'), 'grid')
  assert.equal(value(items[0], 'grid-template-columns'), '20px minmax(0, 1fr) auto')
  assert.equal(value(items[0], 'min-width'), '0')
  assert.equal(value(items[0], 'align-items'), 'center')
  for (const count of [1, 2, 3]) {
    const modules = [{ key: 'sync_delete', title: '同步删除', pending: 1 },
      { key: 'auto_delete', title: '自动删除', pending: 1 }].slice(0, Math.min(count, 2))
    const view = fixture('Page', {}, { overview: { modules, archive: count === 3 ? { active_failed: 1 } : {} } })
    try {
      await settle()
      const rows = view.all(node => hasClass(node, 'dm-attention-item'))
      assert.equal(rows.length, count)
      for (const row of rows) {
        const actions = view.all(node => node.type === 'VBtn', row)
        assert.equal(actions.length, 1)
        assert.equal(view.text(actions[0]), '查看')
        assert.equal(actions[0].props.variant, 'text')
        assert.equal(actions[0].props.size, 'small')
      }
      assert.deepEqual(view.writes, [])
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  }
})

test('refreshed surfaces preserve responsive grids, transparent layers and standard button sizes', () => {
  const parseStyle = (source, filename) => {
    const result = compiler.compileStyle({ source, filename, id: 'refresh-test' })
    assert.deepEqual(result.errors, [])
    return result.rawResult.root
  }
  const readStyle = name => {
    const sheet = parseStyle(readFileSync(resolve(frontend, 'src/components/ui-standard-2.css'), 'utf8'), name)
    sheet.dmScope = name === 'Page' ? '.dm-page' : '.dm-config'
    return sheet
  }
  const page = readStyle('Page')
  const config = readStyle('Config')
  const ruleValue = (sheet, selector, property) => {
    let result
    sheet.walkRules(rule => {
      if (sheet.dmScope && rule.selector.startsWith(sheet.dmScope === '.dm-page' ? '.dm-config ' : '.dm-page ')) return
      if (!rule.selectors.some(value => value === selector || value === '.dm-ui' + selector || value.endsWith(' ' + selector))) return
      if (rule.parent.type === 'root') rule.walkDecls(property, declaration => { result = declaration.value })
    })
    return result
  }
  assert.equal(ruleValue(page, '.dm-runtime-grid', 'grid-template-columns'), 'repeat(2, minmax(0, 1fr))')
  assert.equal(ruleValue(page, '.dm-feature-grid', 'grid-template-columns'), 'repeat(2, minmax(0, 1fr))')
  assert.equal(ruleValue(page, '.dm-page', 'background'), 'transparent')
  assert.equal(ruleValue(page, '.dm-page', 'height'), 'min(880px, calc(100dvh - 40px))')
  assert.equal(ruleValue(page, '.dm-monitor-metric', 'border'), undefined)
  assert.equal(ruleValue(page, '.dm-feature-card', 'border'), undefined)
  assert.equal(ruleValue(config, '.dm-window--overview', 'overflow-y'), 'hidden')
  const narrow = []
  page.walkAtRules('media', media => { if (media.params === '(max-width: 959px)') narrow.push(media.toString()) })
  assert(narrow[0].includes('grid-template-columns: minmax(0, 1fr)'))
  const history = parseStyle(readFileSync(resolve(frontend, 'src/components/history-layout.css'), 'utf8'), 'history-layout.css')
  assert.equal(ruleValue(history, '.dm-history-expanded', 'border-inline-start'), undefined)
  assert.equal(ruleValue(history, '.dm-history-expanded', 'border-top'), '1px solid rgba(var(--v-theme-on-surface), .07)')
})

test('actual history table exists only on the detail surface', async () => {
  const view = fixture('AutoDeletePane')
  try {
    await settle()
    assert.equal(view.all(node => node.props['data-execution-history'] !== undefined).length, 0)
    assert(!view.reads.some(path => path.startsWith('auto_delete/history')))
    view.props.mode = 'history'
    await settle()
    assert.equal(view.all(node => node.props['data-execution-history'] !== undefined).length, 1)
    assert(view.text().includes('旧任务'))
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('populated rule keeps all editable fields together and confirmation controls in advanced options', async () => {
  const conditions = Object.fromEntries(['name_include', 'name_exclude', 'path_include', 'path_exclude', 'tracker_include', 'tracker_exclude', 'tracker_error', 'category', 'tag_include', 'tag_exclude'].map(key => [key, '']))
  Object.assign(conditions, Object.fromEntries(['ratio_min', 'ratio_max', 'seed_hours_min', 'added_hours_min', 'size_gib_min', 'size_gib_max', 'upload_kib_max'].map(key => [key, null])))
  const settings = { ...defaults(), rules: [{ id: 'rule', name: '冷种检查', revision: 1, enabled: true, mode: 'debug', action: 'torrent', downloaders: ['QB'], ignore_case: true, consecutive: 2, conditions }] }
  const view = fixture('AutoDeletePane', { section: 'filter' }, { settings })
  try {
    await settle()
    const shownField = label => view.all(node => node.props.label === label && view.visible(node))
    const confirmation = () => view.all(node => node.type === 'VBtn' && view.text(node) === '正式启用' && view.visible(node))
    assert.equal(shownField('种子名称包含正则').length, 1)
    assert.equal(shownField('删除动作').length, 1)
    assert.equal(shownField('连续采样').length, 1)
    assert.equal(confirmation().length, 0)
    shownField('种子名称包含正则')[0].props['onUpdate:modelValue']('Movie')
    view.props.section = 'advanced'
    await settle()
    assert.equal(shownField('种子名称包含正则').length, 0)
    assert.equal(shownField('删除动作').length, 0)
    assert.equal(shownField('连续采样').length, 0)
    assert.equal(view.all(node => node.type === 'VExpansionPanel').length, 0)
    assert.equal(confirmation().length, 1)
    assert.equal(confirmation()[0].props.disabled, true)
    view.props.section = 'filter'
    await settle()
    assert.equal(shownField('种子名称包含正则')[0].props.modelValue, 'Movie')
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('advanced settings retain rule confirmation and missing data directory blocks cross-tab save', async () => {
  const rule = { id: 'sample', name: '调试规则', enabled: true, mode: 'debug', action: 'torrent', consecutive: 2, downloaders: ['QB'], conditions: {} }
  const view = fixture('Config', {}, { settings: { ...defaults(), rules: [rule] } })
  try {
    const find = (type, text) => view.all(n => n.type === type && view.text(n) === text && view.visible(n))[0]
    const field = label => view.all(n => view.label(n) === label && view.visible(n))[0]
    await settle()
    find('VListItem', '自动删除').props.onClick()
    await settle()
    assert.equal(view.all(node => node.type === 'VBtn' && view.text(node) === '前往规则处置与确认').length, 0)
    await find('button', '删种规则').props.onClick()
    await settle()
    assert.equal(view.writes.length, 0)
    field('删除动作').props['onUpdate:modelValue']('data')
    await settle()
    assert.match(field('删除动作').props.errorMessages || field('删除动作').props['error-messages'], /允许删除的下载目录/)
    await find('button', '高级选项').props.onClick()
    await settle()
    assert(find('h3', '调试证据与正式确认'))
    const allowed = () => field('允许删除的下载目录')
    const errorText = () => allowed().props.errorMessages ?? allowed().props['error-messages']
    assert.match(errorText(), /请填写/)
    find('VListItem', '运行总览').props.onClick()
    await settle()
    await find('VBtn', '保存配置').props.onClick()
    await settle()
    assert.match(view.text(view.all(n => String(n.props.class || '').includes('dm-save-notice'))[0]), /请填写「允许删除的下载目录」/)
    assert.equal(view.writes.length, 0)
    allowed().props['onUpdate:modelValue']('/downloads/test')
    await settle()
    assert.equal(errorText(), '')
    assert.equal(view.all(n => n.props.role === 'status').length, 0)
    assert.equal(view.errors.length, 0)
    assert.equal(view.writes.length, 0)
  } finally { view.close() }
})

test('host validation details reach the shared save notice', async () => {
  const view = fixture('Config', {}, { post() { throw { message: '请求参数不正确', response: { data: {
    success: false, message: '请求参数不正确', data: [{ location: ['body', 'settings'], message: 'Value error, Cron 表达式无效' }],
  } } } } })
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === '自动删除')[0].props.onClick()
    await settle()
    view.all(n => n.props.label === '扫描间隔')[0].props['onUpdate:modelValue'](11)
    await view.all(n => n.type === 'VBtn' && view.text(n) === '保存配置')[0].props.onClick()
    await settle()
    assert.equal(view.text(view.all(n => String(n.props.class || '').includes('dm-save-notice'))[0]), 'Cron 表达式无效')
    assert.deepEqual(view.writes.map(item => item.path), ['auto_delete/config'])
  } finally { view.close() }
})

test('Pieces-hash passkey lines select generic sites without a separate site picker', async () => {
  const view = fixture('Config', { initialConfig: { pieces_enabled: false, pieces_sites: [7], pieces_site_keys: '青蛙:/custom/path,old-test-key' } }, { get: {
    sites: () => [{ title: '青蛙', value: 7 }, { title: 'Example tracker', value: 8 }],
  } })
  try {
    await settle()
    const find = (type, text) => view.all(node => node.type === type && view.text(node) === text && view.visible(node))[0]
    const field = label => view.all(node => node.props.label === label && view.visible(node))
    await find('VListItem', 'IYUU 辅种').props.onClick()
    await settle()
    await find('button', '基础设置').props.onClick()
    await settle()

    assert(!view.reads.includes('reseed/status'))
    assert.equal(view.text().includes('本轮完成'), false)
    assert.equal(view.text().includes('目标任务已存在'), false)
    assert.equal(view.text().includes('已扫描 100'), false)
    assert(view.text().includes('辅种补查'))
    assert.equal(field('匹配方式').length, 0)
    assert.equal(field('IYUU Token').length, 1)
    assert.equal(find('VBtn', '匹配预览'), undefined)
    assert.equal(find('VBtn', '运行辅种补查'), undefined)
    assert.equal(view.text().includes('Pieces-hash 通用配置'), false)
    assert.equal(field('辅种站点').length, 0)
    assert.equal(field('辅种补查配置').length, 0)
    assert(!view.text().includes('old-test-key'))
    const example = '青蛙:/api/pieces-hash,你的Passkey'
    assert.equal(view.all(node => node.type === 'ul' && view.visible(node)).length, 0)
    await find('VBtn', '编辑凭据').props.onClick()
    await settle()
    const passkeyField = field('辅种补查配置')[0]
    assert.equal(passkeyField.props.modelValue, '青蛙:/custom/path,old-test-key')
    await view.all(node => node.props['aria-label'] === '辅种补查格式')[0].props.onClick()
    await settle()
    const pane = passkeyField.parent.parent.parent
    const help = view.all(node => node.type === 'ul' && view.visible(node), pane)
    assert.equal(help.length, 1)
    const paneNodes = view.all(() => true, pane)
    assert(paneNodes.indexOf(help[0]) < paneNodes.indexOf(passkeyField))
    const guide = view.text(help[0])
    assert(guide.includes('每行一站，英文冒号和逗号'))
    assert(guide.includes(example))
    assert(passkeyField.props.placeholder.includes(example))
    assert(passkeyField.props.placeholder.includes('憨憨:/nexusapi/pieces-hash,你的Passkey'))
    assert(guide.includes('站名与 MP 一致'))
    assert(guide.includes('查询路径以 / 开头'))
    assert(guide.includes('站名:/查询路径,Passkey[,间隔秒]'))
    assert(guide.includes('fxo_') && guide.includes('crossseed') && guide.includes('查询和下载权限'))
    assert(guide.includes('间隔默认 1 秒'))
    assert(guide.includes('随 IYUU 运行'))
    assert(!guide.includes('不自动探测'))
    assert(!guide.includes('定时辅种周期'))
    assert(!guide.includes('不要同时配置 IYUU'))
    assert.equal(view.text().includes('仅保存设置'), false)
    assert.equal(view.text().includes('青蛙、AGSVPT'), false)
    assert.equal(field('API 路径').length, 0)
    assert.equal(field('站点请求间隔（秒）').length, 0)
    assert.equal(field('每批指纹数量').length, 0)
    assert.equal(field('源 qB 下载器').length, 0)
    assert.equal(field('已完成源种子').length, 0)
    assert.equal(field('选择种子').length, 0)
    assert.equal(find('VBtn', '只查青蛙匹配'), undefined)

    passkeyField.props['onUpdate:modelValue']('Example tracker:/lookup,test-passkey\n青蛙:/other/query,another-key,3')
    await find('VBtn', '隐藏凭据').props.onClick()
    await settle()
    assert.equal(field('辅种补查配置').length, 0)
    await find('VBtn', '保存配置').props.onClick()
    await settle()

    const saved = view.writes.find(item => item.path === 'plugin/ScopedInstance')?.body
    assert.equal(saved.pieces_site_keys, 'Example tracker:/lookup,test-passkey\n青蛙:/other/query,another-key,3')
    assert.equal('pieces_sites' in saved, false)
    assert.equal('pieces_enabled' in saved, false)
    assert.equal('pieces_site_configs' in saved, false)
    assert.equal('pieces_site_passkeys' in saved, false)
    assert.equal('pieces_batch_size' in saved, false)
    assert(!view.reads.some(path => path.startsWith('pieces/')))
    assert(!view.writes.some(item => String(item.path).includes('pieces/preview')))
  } finally { view.close() }
})

test('reseed records use shared history rows, server filters and details', async () => {
  const task = { task_id: 'iyuu', status: 'partial', message: '本轮任务结束', scanned: 184, matched: 301, created_at: 1700000000 }
  const requests = []
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: [task], total: 1, retention_days: 30, max_runs: 100 }),
    'reseed/results': options => {
      requests.push(options.params)
      return { task_id: 'iyuu', task, items: [{ source_name: '电影母种', site: '高清杜比', state: 'failed',
        message: '站点返回 HTTP 403', stage: 'fetch', downloader: 'QB2' }], total: 32,
        counts: { added: 3, failed: 1, pending: 0, skipped: 297 } }
    },
  } })
  try {
    await settle()
    assert.equal(view.writes.length, 0)
    assert(view.text().includes('站点返回 HTTP 403'))
    assert(view.text().includes('高清杜比'))
    assert(view.all(n => n.props.class === 'dm-history-summary').length === 1)
    assert.equal(requests[0].state, 'failed')
    const pagination = view.all(n => n.type === 'VPagination')[0]
    assert.equal(pagination.props.length, 3)
    pagination.props['onUpdate:modelValue'](2)
    await settle()
    assert.equal(requests.at(-1).offset, 15)
    assert.equal(view.reads.filter(path => path === 'reseed/history').length, 1)
    view.all(n => n.type === 'VBtn' && view.text(n) === '明细')[0].props.onClick({ stopPropagation() {} })
    await settle()
    assert(view.text().includes('获取种子'))
    assert.equal(view.all(n => n.props['aria-label'] === '更多筛选').length, 0)
    view.all(n => n.type === 'VChip' && view.text(n).startsWith('本轮跳过'))[0].props.onClick()
    await settle()
    assert.equal(requests.at(-1).state, 'skipped')
    assert.equal(requests.at(-1).offset, 0)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('history footer stays outside the scroll region and shows the filtered page', async () => {
  const task = { task_id: 'sample', status: 'completed' }
  const view = fixture('Page', {}, { get: {
    'reseed/history': () => ({ items: [task] }),
    'reseed/results': ({ params }) => ({ task_id: task.task_id, task, items: [{ source_name: '样本' }],
      total: params.state === 'failed' ? 1 : 16 }),
  }, renameTotal: 16, archiveTotal: 16 })
  try {
    const byClass = name => view.all(node => String(node.props.class || '').split(' ').includes(name))
  const tabs = ['辅种记录', '命名记录', '归档记录', '同步删除', '自动删除']
    for (const title of tabs) {
      view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      assert.equal(byClass('dm-history-scroll').length, 1)
      assert.equal(byClass('dm-main--history').length, 1)
      if (byClass('dm-history-pagination').length) {
        assert.equal(byClass('dm-history-pagination').length, 1)
        assert.equal(byClass('dm-history-scroll')[0].parent, byClass('dm-history-pagination')[0].parent)
      }
    }
    view.all(node => node.type === 'VListItem' && view.text(node) === '辅种记录')[0].props.onClick()
    await settle()
    view.all(node => node.type === 'VChip' && view.text(node).startsWith('全部记录'))[0].props.onClick()
    await settle()
    const next = view.all(node => node.type === 'VBtn' && node.props['aria-label'] === '下一页')[0]
    byClass('dm-history-scroll')[0].scrollTop = 120
    next.props.onClick()
    await settle()
    assert.equal(byClass('dm-history-scroll')[0].scrollTop, 0)
    assert(view.text(byClass('dm-history-pagination')[0]).includes('第 2 / 2 页'))
    view.all(node => node.type === 'VChip' && view.text(node).startsWith('添加失败'))[0].props.onClick()
    await settle()
    assert.equal(view.text(byClass('dm-history-range')[0]), '共 1 条')
    assert.equal(view.text(byClass('dm-history-page-size')[0]), '15 条 / 页')
    assert.equal(view.all(node => node.type === 'VPagination').length, 0)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('reseed history retains the selected previous round on refresh', async () => {
  const runs = [{ task_id: 'new', status: 'completed' }, { task_id: 'old', status: 'completed' }]
  const requests = []
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: runs }),
    'reseed/results': options => { requests.push(options.params); return { task_id: options.params.task_id,
      task: runs.find(r => r.task_id === options.params.task_id), items: [], total: 0, counts: { skipped: 4 } } },
  } })
  try {
    await settle()
    view.all(n => n.type === 'VSelect' && n.props['aria-label'] === '选择日期')[0].props['onUpdate:modelValue']('old')
    await settle()
    assert.equal(requests.at(-1).task_id, 'old')
    assert(view.text().includes('本轮均为跳过记录'))
    assert.equal(view.writes.length, 0)
  } finally { view.close() }
})

test('reseed late response cannot overwrite another plugin instance', async () => {
  let resolveOld
  let reads = 0
  const old = new Promise(resolve => { resolveOld = resolve })
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ++reads === 1 ? old : { items: [] },
  } })
  try {
    await settle()
    view.props.pluginId = 'AnotherInstance'
    await settle()
    resolveOld({ items: [{ task_id: 'old', status: 'completed' }] })
    await settle()
    assert(view.text().includes('暂无辅种记录'))
    assert(!view.reads.includes('reseed/results'))
  } finally { view.close() }
})

test('reseed records do not request protected data without management permission', async () => {
  const view = fixture('ReseedTask', { canManage: false })
  try {
    await settle()
    assert(view.text().includes('需要管理员权限'))
    assert.equal(view.reads.length, 0)
    assert.equal(view.writes.length, 0)
  } finally { view.close() }
})

test('detail page mounts reseed records only when selected and closes requests on leaving', async () => {
  const view = fixture('Page', {}, { get: { 'reseed/history': () => ({ items: [] }) } })
  try {
    await settle()
    assert(!view.reads.includes('reseed/history'))
    view.all(n => n.type === 'VListItem' && view.text(n).includes('辅种记录'))[0].props.onClick()
    await settle()
    assert(view.reads.includes('reseed/history'))
    assert(view.text().includes('暂无辅种记录'))
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('tag completion submits background tasks, restores status, and keeps the preview confirmation step', async () => {
  const scan = { code: 0, msg: '扫描完成', errors: [], downloaders: [{
    name: 'QB2', type: 'qbittorrent', task_count: 2, missing_count: 2, unmatched_tracker_count: 0,
    tags: [{ kind: 'site', tag: '🏠站点A', hashes: ['hash-1', 'hash-2'], count: 2, samples: ['种子A'] }],
  }] }
  const tasks = new Map()
  const results = new Map()
  let taskIndex = 0
  let statusReads = 0
  const view = fixture('Config', { initialConfig: {} }, {
    post: async (path, body) => {
      if (path === 'tag_completion_scan') {
        const taskId = `task-${++taskIndex}`
        const task = { found: true, code: 0, task_id: taskId, operation: 'scan', status: 'queued', phase: '等待后台任务', can_cancel: true }
        tasks.set(taskId, task)
        results.set(taskId, scan)
        return task
      }
      if (path === 'tag_completion_execute') {
        assert.equal(body.scan_task_id, 'task-1')
        assert.deepEqual(body.repairs, [{ downloader: 'QB2', kind: 'site', tag: '🏠站点A' }])
        const taskId = `task-${++taskIndex}`
        const task = { found: true, code: 0, task_id: taskId, operation: 'execute', status: 'queued', phase: '等待后台任务', can_cancel: true }
        tasks.set(taskId, task)
        results.set(taskId, { code: 0, msg: '补全完成：新增 1 条标签关联，失败 0 个任务' })
        return task
      }
      if (path === 'tag_completion_cancel') {
        const task = tasks.get(body.task_id)
        return { ...task, status: 'cancelled', can_cancel: false, msg: '任务已取消' }
      }
      return {}
    },
    get: {
      downloaders: () => [{ title: 'QB2', value: 'QB2', type: 'qbittorrent' }],
      tag_completion_task: requestOptions => {
        statusReads += 1
        const taskId = requestOptions?.params?.task_id
        const task = taskId ? tasks.get(taskId) : null
        return task ? { ...task, status: task.operation === 'scan' ? 'completed' : 'completed', can_cancel: false }
          : { found: false, msg: '没有可查询的标签补全任务' }
      },
      tag_completion_result: requestOptions => {
        const taskId = requestOptions?.params?.task_id
        const stored = results.get(taskId)
        const offset = requestOptions?.params?.offset || 0
        if (taskId === 'task-1') {
          const page = structuredClone(stored)
          page.downloaders[0].tags[0].hashes = [stored.downloaders[0].tags[0].hashes[offset]]
          return { code: 0, result: page, offset, next_offset: offset + 1, total: 2, complete: offset === 1 }
        }
        return { code: 0, result: stored, offset: 0, next_offset: 0, total: 0, complete: true }
      },
    },
  })
  try {
    await settle()
    await new Promise(resolve => setTimeout(resolve, 5))
    await settle()
    const find = (type, text) => view.all(node => node.type === type && view.text(node) === text && view.visible(node))[0]
    const field = label => view.all(node => node.props.label === label && view.visible(node))
    find('VListItem', '站点标签').props.onClick()
    await settle()
    find('button', '补全标签').props.onClick()
    await settle()
    field('下载器')[0].props['onUpdate:modelValue'](['QB2'])
    await find('VBtn', '扫描标签').props.onClick()
    await new Promise(resolve => setTimeout(resolve, 5))
    await settle()
    assert.equal(view.writes.filter(item => item.path === 'tag_completion_scan').length, 1)
    assert.equal(view.text().includes('扫描结果'), true)
    assert(view.text().includes('待补 2 条标签关联'))
    assert.equal(statusReads > 0, true)
    await find('VBtn', '预览补全').props.onClick()
    await settle()
    await find('VBtn', '确认补全').props.onClick()
    await new Promise(resolve => setTimeout(resolve, 5))
    await settle()
    assert.deepEqual(view.writes.filter(item => item.path.startsWith('tag_completion_')).map(item => item.path), [
      'tag_completion_scan', 'tag_completion_execute',
    ])
    assert(view.text().includes('请重新扫描核对剩余标签'))
    assert.equal(view.text().includes('扫描结果'), false)
    assert.equal(view.writes.find(item => item.path === 'tag_completion_execute').body.repairs[0].hashes, undefined)
  } finally { view.close() }
})

test('configuration navigation preserves drafts and places settings in their functional sections', async () => {
  const view = fixture('Config', { initialConfig: {} })
  try {
    await settle()
    const nav = async title => {
      const item = view.all(node => node.type === 'VListItem' && view.text(node) === title)[0]
      assert(item, `missing navigation ${title}`)
      item.props.onClick()
      await settle()
    }
    const sub = async title => {
      const button = view.all(node => node.type === 'button' && view.text(node) === title)[0]
      assert(button, `missing sub-tab ${title}`)
      button.props.onClick()
      await settle()
    }
    const shownField = field => view.all(node => view.label(node) === field && view.visible(node))
    assert.equal(view.all(node => node.type === 'VTable').length, 0)
    await nav('自动删除')
    assert.equal(shownField('运行方式').length, 1)
    const interval = shownField('扫描间隔')[0]
    interval.props['onUpdate:modelValue'](17)
    await sub('删种规则')
    assert.equal(shownField('运行方式').length, 0)
    await nav('运行总览')
    await nav('自动删除')
    assert.equal(shownField('扫描间隔')[0].props.modelValue, 17)
    assert(!view.reads.some(path => path.startsWith('auto_delete/history')))
    const save = view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0]
    assert(save)
    for (const section of ['基础设置', '删种规则', '高级选项']) {
      await sub(section)
      assert.deepEqual(view.all(n => n.type === 'VBtn' && /^(保存自动删除设置|保存配置)$/.test(view.text(n))).map(n => view.text(n)), ['保存配置'])
    }
    await nav('运行总览')
    save.props.onClick()
    await settle()
    assert.equal(view.writes[0].path, 'auto_delete/config')
    assert.equal(view.writes[0].body.settings.interval_minutes, 17)
    assert.deepEqual(view.writes.map(item => item.path), ['auto_delete/config'])
    assert.deepEqual(view.events, [])
    assert(view.text().includes('配置已保存'))
    assert(view.all(node => node.props.class === 'dm-pipeline').length)
    await nav('自动删除')
    assert.equal(shownField('扫描间隔')[0].props.modelValue, 17)
    await sub('高级选项')
    assert.equal(shownField('允许删除的下载目录').length, 1)
    assert.equal(shownField('扫描间隔').length, 0)

    await nav('IYUU 辅种')
    assert.equal(shownField('辅种下载器').length, 1)
    await sub('条件筛选')
    assert.equal(shownField('辅种下载器').length, 0)
    assert.equal(shownField('最小体积').length, 1)
    assert.equal(shownField('辅种后增加标签').length, 0)
    await sub('高级选项')
    assert.equal(shownField('辅种后增加标签').length, 1)
    assert.equal(shownField('清除全部缓存').length, 1)

    await nav('同步删除')
    assert.equal(shownField('Emby 服务器').length, 1)
    assert.equal(shownField('删除网盘文件').length, 1)
    await sub('路径映射')
    assert.equal(shownField('删除网盘文件').length, 0)
    assert.equal(shownField('Emby 服务器').length, 0)
    assert.equal(view.all(node => node.props['data-execution-history'] !== undefined).length, 0)

    await nav('转移做种')
    assert.equal(shownField('源下载器').length, 1)
    assert.equal(shownField('包含标签').length, 0)
    await sub('条件筛选')
    assert.equal(shownField('包含标签').length, 1)
    assert.equal(shownField('启用转移做种兜底服务').length, 0)
    await sub('高级选项')
    assert.equal(shownField('启用转移做种兜底服务').length, 1)

    await nav('速度监控')
    assert.equal(shownField('扫描间隔').length, 1)
    assert.equal(shownField('连续异常次数').length, 0)
    await sub('条件筛选')
    assert.equal(shownField('连续异常次数').length, 1)
    assert.equal(shownField('排除分类关键词').length, 1)

    await nav('命名补刀')
    assert.equal(shownField('电影命名').length, 1)
    assert.equal(shownField('排除目录').length, 0)
    await sub('条件筛选')
    assert.equal(shownField('排除目录').length, 1)

    await nav('站点标签')
    assert.equal(shownField('Tracker 映射').length, 1)
    assert.equal(view.all(node => node.type === 'VSelect' && node.props.label === '下载器' && view.visible(node)).length, 0)
    const completionShortcut = view.all(node => node.type === 'VBtn' && view.text(node) === '补全标签' && view.visible(node))[0]
    assert.equal(Boolean(completionShortcut), false)
    await sub('补全标签')
    assert.equal(view.all(node => node.type === 'VSelect' && node.props.label === '下载器' && view.visible(node)).length, 1)
    assert.equal(view.text().includes('扫描标签'), true)
    await sub('基础设置')
    await sub('补全标签')
    assert.equal(view.all(node => node.type === 'VSelect' && node.props.label === '下载器' && view.visible(node)).length, 1)
    await sub('标签清理')
    assert.equal(view.all(node => node.type === 'VSelect' && node.props.label === '下载器' && view.visible(node)).length, 1)

    await nav('做种校验')
    assert.equal(shownField('启用自动开始做种').length, 1)
    assert.equal(shownField('跳过校验 · qBittorrent').length, 1)
    assert.equal(view.all(node => node.type === 'button' && hasClass(node, 'dm-subtab')).length, 0)

    await nav('上传限速')
    assert.equal(view.all(node => node.type === 'div' && String(node.props.class || '').includes('dm-upload-config-row') && view.visible(node)).length, 0)
    await sub('站点策略')
    assert.equal(view.text().includes('修改即时生效'), true)
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('overview mounts only its own panel and downloader options arrive independently', async () => {
  let finishOverview
  const view = fixture('Config', {}, { get: {
    overview: () => new Promise(resolve => { finishOverview = resolve }),
    downloaders: () => [{ title: 'Local QB', value: 'qb', type: 'qbittorrent' }],
  } })
  try {
    await settle()
    const panes = () => view.all(n => String(n.props.class || '').split(' ').includes('dm-pane'))
    assert.equal(panes().length, 1)
    assert.equal(view.all(n => n.type === 'VTextField' || n.type === 'VSelect').length, 0)
    view.all(n => n.type === 'VListItem' && view.text(n) === '转移做种')[0].props.onClick()
    await settle()
    assert.equal(panes().length, 1)
    assert.equal(view.all(n => n.props.label === '源下载器')[0].props.items[0].value, 'qb')
    finishOverview({ cards: {}, modules: [] })
    await settle()
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('official and tracker mapping fields each get a full-width row', async () => {
  const view = fixture('Config')
  try {
    await settle()
    view.all(node => node.type === 'VListItem' && view.text(node) === '站点标签')[0].props.onClick()
    await settle()
    const rowFor = label => view.all(node => node.props.label === label && view.visible(node))[0].parent.parent
    for (const label of ['Tracker 映射', '官种映射']) {
      const row = rowFor(label)
      assert.match(row.props.class, /\bdm-form-grid--one\b/, label)
      assert.equal(row.children.filter(node => node.type === 'VCol').length, 1, label)
    }
    const toggle = view.all(node => node.type === 'VSwitch' && view.label(node) === '启用官种标签')[0]
    assert.match(toggle.parent.props.class, /dm-switch-row/)
    assert.notEqual(toggle.parent.parent, rowFor('官种标签前缀'))
  } finally { view.close() }
})

test('official tag settings show real defaults and persist explicit blanks independently', async () => {
  const view = fixture('Config', { initialConfig: { tag_enabled: false } })
  try {
    await settle()
    view.all(node => node.type === 'VListItem' && view.text(node) === '站点标签')[0].props.onClick()
    await settle()
    const field = label => view.all(node => view.label(node) === label && view.visible(node))[0].props
    const mappings = '官种映射'
    assert.equal(field('启用官种标签').modelValue, false)
    assert.equal(field('官种标签前缀').modelValue, '🏅')
    assert.deepEqual(field(mappings).modelValue.split('\n'), [
      '观众:Audies|ADE|ADWeb|ADAudio|ADeBook|ADMusic', '憨憨:HHWEB', '青蛙:FROG|FROGE|FROGWeb|CatEDU',
      '我堡:OurBits|OurTV', '猫站:PTerWEB|PTer|PTerMV|PTerTV', '高清杜比:QHstudIo|Dream', '朋友:FRDS',
      '猪猪:PigoWeb|PigoHD|PigoNF|PigoAD', 'Sunny:Sunny', '馒头:MTeam|MWEB',
    ])
    field('启用官种标签')['onUpdate:modelValue'](true)
    field('官种标签前缀')['onUpdate:modelValue']('')
    field(mappings)['onUpdate:modelValue']('')
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
    assert.equal(view.writes[0].body.tag_enabled, false)
    assert.equal(view.writes[0].body.tag_official_enabled, true)
    assert.equal(view.writes[0].body.tag_official_prefix, '')
    assert.equal(view.writes[0].body.tag_official_mappings, '')
  } finally { view.close() }
})

test('saving twice uses the same instance and tab, preserves live fields and consumes one-shot actions', async () => {
  const view = fixture('Config', { initialConfig: { legacy: 'old' } }, { stored: { legacy: 'new', extra: 19, onlyonce: true } })
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === '转移做种')[0].props.onClick()
    await settle()
    const notify = () => view.all(node => node.type === 'VSwitch' && view.label(node) === '发送结果通知')[0]
    notify().props['onUpdate:modelValue'](true)
    const save = () => view.all(n => n.type === 'VBtn' && view.text(n) === '保存配置')[0].props.onClick()
    const first = save()
    await save()
    await first
    await settle()
    assert.equal(view.writes.length, 1)
    assert.equal(view.writes[0].body.onlyonce, true)
    assert.equal(view.writes[0].body.legacy, 'new')
    assert.equal(view.writes[0].body.extra, 19)
    assert.equal(view.writes[0].body.notify, true)
    assert.equal(view.all(node => node.type === 'VSwitch' && view.label(node) === '运行一次').length, 0)
    await save()
    assert.equal(view.writes.length, 1)
    assert.deepEqual(view.events, [])
    await view.all(n => n.type === 'VBtn' && view.text(n) === '关闭')[0].props.onClick()
    assert.deepEqual(view.events, ['close'])
  } finally { view.close() }
})

test('failed host save leaves the active draft editable and permits retry', async () => {
  let reject = true
  const view = fixture('Config', {}, { put() {
    if (reject) return { success: false, message: '测试拒绝保存' }
    return { success: true }
  } })
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === '速度监控')[0].props.onClick()
    await settle()
    const interval = () => view.all(n => n.props.label === '扫描间隔')[0]
    interval().props['onUpdate:modelValue'](52)
    const save = () => view.all(n => n.type === 'VBtn' && view.text(n) === '保存配置')[0].props.onClick()
    await save()
    await settle()
    assert(view.text().includes('测试拒绝保存'))
    assert.equal(interval().props.modelValue, 52)
    reject = false
    await save()
    assert.equal(view.writes[1].body.speed_monitor_interval_seconds, 52)
    assert.deepEqual(view.events, [])
  } finally { view.close() }
})

test('overview opens pending detail without losing a monitor draft or issuing actions', async () => {
  const view = fixture('Config', { initialConfig: {} }, {
    modules: [{ key: 'sync_delete', title: '同步删除', state: 'attention', pending: 2 }],
  })
  try {
    await settle()
    const nav = async title => {
      view.all(node => node.type === 'VListItem' && view.text(node) === title && view.visible(node))[0].props.onClick()
      await settle()
    }
    await nav('速度监控')
    const interval = () => view.all(node => node.props.label === '扫描间隔' && view.visible(node))[0]
    interval().props['onUpdate:modelValue'](71)
    await nav('运行总览')
    const review = view.all(node => node.props['data-review-module'] === 'sync_delete')[0]
    assert(review)
    review.props.onClick()
    await settle()
    assert(view.reads.some(path => path.startsWith('sync_delete/history') && path.includes('pending_only=true')))
    assert(view.text().includes('暂无待处理记录'))
    const close = view.all(node => node.type === 'VBtn' && node.props.icon === 'mdi-close' && view.visible(node))[0]
    assert(close)
    close.props.onClick()
    await settle()
    await nav('速度监控')
    assert.equal(interval().props.modelValue, 71)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('all four sampling fields share one four-column row with compact placeholders', async () => {
  const view = fixture('Config', { initialConfig: { speed_monitor_grace_minutes: 5, speed_monitor_tolerance: 2.4,
    speed_monitor_consecutive_abnormal_samples: 2, speed_monitor_min_samples: 5 } })
  try {
    await settle()
    const nav = async title => {
      view.all(node => node.type === 'VListItem' && view.text(node) === title && view.visible(node))[0].props.onClick()
      await settle()
    }
    const sub = async title => {
      view.all(node => node.type === 'button' && view.text(node) === title && view.visible(node))[0].props.onClick()
      await settle()
    }
    await nav('速度监控')
    await sub('条件筛选')
    const names = ['可信样本门槛', '启动宽限', '时长倍数', '连续异常次数']
    const fields = names.map(name => view.all(node => node.props.label === name && view.visible(node))[0])
    const row = fields[0].parent.parent
    assert.equal(row.type, 'VRow')
    assert.match(String(row.props.class), /dm-form-grid--four/)
    assert.equal(row.children.filter(node => node.type === 'VCol').length, 4)
    assert(fields.every(node => node.parent.parent === row))
    assert.deepEqual(fields.map(node => node.props.modelValue), [5, 5, 2.4, 2])
    assert.deepEqual(view.all(node => node.type === 'VTextField', row).map(node => node.props.label), names)
    assert(fields.every(node => node.props.density === 'compact' && node.props.variant === 'outlined'))
    assert(fields.every(node => Object.hasOwn(node.props, 'hide-details')))
    assert(names.every(name => view.text(row).includes(name)))
    assert.deepEqual(fields.map(node => node.props.placeholder), ['1–100，默认 5', '0–1440', '大于 1', '1–10'])
    fields[0].props['onUpdate:modelValue'](9)
    await sub('基础设置')
    await sub('条件筛选')
    assert.equal(view.all(node => node.props.label === '可信样本门槛' && view.visible(node))[0].props.modelValue, 9)
    await nav('转移做种')
    await sub('高级选项')
    const switches = ['删除源种子', '删除重复种子', '保留原分类', '保留原标签'].map(name => view.all(node => node.type === 'VSwitch' && view.label(node) === name && view.visible(node))[0])
    assert.equal(switches[0].parent.parent, switches[1].parent.parent)
    assert.equal(switches[2].parent.parent, switches[3].parent.parent)
    assert.notEqual(switches[0].parent.parent, switches[2].parent.parent)
    assert.match(String(switches[0].parent.parent.props.class), /dm-switch-group/)
    assert(view.all(node => node.type === 'VRow').every(node => String(node.props.class || '').includes('dm-form-grid')))
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

async function openHistoryRow(view, index = 0) {
  const buttons = view.all(node => node.type === 'VBtn' && view.text(node) === '明细' && view.visible(node))
  assert(buttons[index])
  buttons[index].props.onClick({ stopPropagation() {} })
  await settle()
}

test('history surfaces share headings, status and pagination while preserving their own records and operations', async () => {
  const renamed = { hash: 'hash', time: '2026-11-18', original_name: '原名', after_name: '新名', success: true }
  const archived = { hash: 'archived', archived_at: '2026-11-18', name: '归档任务', category: 'failed', category_label: '命名失败', fail_count: 3, reason: '旧失败原因' }
  const view = fixture('Page', {}, { renameRecords: [renamed], renameTotal: 45, archiveRecords: [archived], archiveTotal: 30 })
  try {
    await settle()
    const nav = async title => {
      view.all(node => node.type === 'VListItem' && view.text(node) === title && view.visible(node))[0].props.onClick()
      await settle()
    }
  for (const [tab, expected, length, route] of [['命名记录', '新名', 3, 'rename_history'], ['归档记录', '归档任务', 2, 'rename_archive']]) {
      await nav(tab)
      assert(view.text().includes(expected))
      const pagination = view.all(node => node.type === 'VPagination' && view.visible(node))[0]
      assert.equal(pagination.props.length, length)
      const handlers = pagination.props['onUpdate:modelValue']
      for (const handler of Array.isArray(handlers) ? handlers : [handlers]) handler(2)
      await settle()
      assert(view.reads.some(path => path.startsWith(route) && path.includes('page=2')))
      assert.equal(view.all(node => node.type === 'h2' && view.text(node) === tab).length, 1)
      assert(view.all(node => node.type === 'VChip' && String(node.props.class).includes('dm-history-status')).length)
    }
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
  const auto = fixture('AutoDeletePane', { mode: 'history' })
  try {
    await settle()
    assert.equal(auto.all(node => node.props.class === 'dm-history-summary').length, 1)
    assert(auto.text().includes('旧规则'))
    assert.equal(auto.all(node => node.props.class === 'dm-history-expanded').length, 0)
    await openHistoryRow(auto)
    assert(auto.text().includes('旧任务') && auto.text().includes('旧规则'))
    assert.equal(auto.all(node => node.type === 'VBtn' && auto.text(node) === '查看依据').length, 0)
    assert.equal(auto.all(node => node.type === 'VDialog' && node.props.modelValue).length, 1)
    assert(auto.text().includes('命中依据'))
    assert.deepEqual(auto.writes, [])
    assert.deepEqual(auto.errors, [])
  } finally { auto.close() }
})

test('sync deletion renders one compact row per job; expanded details preserve targets and issue no writes', async () => {
  const job = { ...unstartedJob(), event: { name: '旧媒体', paths: ['/library/episode.strm'], original_paths: ['/old-library/episode.strm'] },
    plan: { source_files: [{ storage: 'local', path: '/downloads/episode.mkv', status: 'absent' }],
      cloud_files: [{ storage: 'cloud', path: '/cloud/episode.mkv', status: 'deleted' }],
      tasks: [{ downloader: 'QB', id: 'old-hash', status: 'paused' }], records: [{ id: 1 }], download_records: [{ id: 2 }] },
    records_done: [1], download_records_done: [2], review: { retry_allowed: false, dismiss_allowed: false, retry_reason: '旧快照不可重试' },
  }
  const view = fixture('SyncDeletePane', { mode: 'history' }, { jobs: [job] })
  try {
    await settle()
    const row = view.all(node => node.props['data-sync-record'] === 'old')[0]
    assert.equal(view.all(node => node.props.class === 'dm-history-summary', row).length, 1)
    assert(view.text(row).includes('旧媒体'))
    assert(view.text(row).includes('关联任务已不存在，无需删除'))
    assert.equal(view.all(node => node.props['data-sync-detail'] === 'old').length, 0)
    const details = view.all(node => node.type === 'VBtn' && view.text(node) === '明细', row)[0]
    details.props.onClick({ stopPropagation() {} })
    await settle()
    const expanded = view.all(node => node.props['data-sync-detail'] === 'old')[0]
    assert(expanded)
    const facts = view.all(node => node.type === 'dl', expanded).at(-1)
    const entries = view.all(node => node.type === 'dt' || node.type === 'dd', facts).map(node => view.text(node))
    for (const [title, value] of [['事件路径', '/library/episode.strm'], ['历史源路径', '/old-library/episode.strm → /library/episode.strm'],
      ['local', '已不存在 · /downloads/episode.mkv'], ['cloud', '已删除 · /cloud/episode.mkv'],
      ['QB', '保留并暂停 · old-hash'], ['整理记录', '已处理 1 / 1'], ['旧下载记录', '已标记 1 / 1']]) {
      const position = entries.indexOf(title)
      assert(position >= 0, title)
      assert.equal(entries[position + 1], value)
    }
    assert(view.text(row).includes('关联任务已不存在，无需删除'))
    view.all(node => node.type === 'VBtn' && view.text(node) === '明细', row)[0].props.onClick({ stopPropagation() {} })
    await settle()
    assert(!view.all(node => node.props['data-sync-detail'] === 'old').length)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('long names and failure reasons remain readable in the selected row across history tabs', async () => {
  const reason = '这是不能挤进状态标签的完整失败原因，需要保持可以阅读'
  const name = 'Twisted.Tie.'.repeat(24) + '.mkv'
  const view = fixture('Page', {}, {
    renameRecords: [{ hash: 'first', original_name: '短名', success: true }, { hash: 'second', original_name: name, success: false, reason }],
    archiveRecords: [
      { hash: 'first', name, category_label: '媒体识别失败', fail_count: 3, reason },
      { hash: 'second', name, category_label: '未归类异常', fail_count: 3, reason },
    ],
    autoRecords: [{ id: 'deleted', name, state: 'deleted' }],
  })
  try {
    await settle()
  for (const [tab, status, count] of [['命名记录', '失败', 2], ['归档记录', '未归类异常', 2]]) {
      view.all(node => node.type === 'VListItem' && view.text(node) === tab && view.visible(node))[0].props.onClick()
      await settle()
      const rows = view.all(node => node.props.class === 'dm-history-summary' && view.visible(node))
      assert.equal(rows.length, count)
      if (tab === '归档记录') assert.equal(view.text(view.all(node => node.type === 'VChip', rows[0])[0]), '媒体识别失败')
      const row = rows[count - 1]
      assert.equal(view.all(node => ['dm-history-name', 'dm-history-caption-line'].includes(node.props.class), row)[0].props.title, name)
      assert.equal(view.text(view.all(node => node.type === 'VChip', row)[0]), status)
      assert(view.text(row).includes(reason))
      assert.equal(view.all(node => node.props.class === 'dm-history-expanded').length, 0)
      await openHistoryRow(view, count - 1)
      const expanded = view.all(node => node.props.class === 'dm-history-expanded')
      assert.equal(expanded.length, 1)
      assert(view.text(expanded[0]).includes(name))
      assert(view.text(expanded[0]).includes(reason))
    }
    view.all(node => node.type === 'VListItem' && view.text(node) === '自动删除')[0].props.onClick()
    await settle()
    const deleted = view.all(node => node.type === 'VChip' && node.props.class === 'dm-history-status')[0]
    assert.equal(view.text(deleted), '已删除种子及数据')
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

const unstartedJob = () => ({ id: 'old', state: 'failed', event: { name: '旧媒体', paths: ['/emby/old.strm'] },
  error: '关联任务已不存在，无需删除', plan: null,
  review: { revision: 'a'.repeat(64), retry_allowed: false, retry_reason: '旧配置已变化', dismiss_allowed: true } })

test('single ignore requires confirmation with the affected failure reason; read-only access writes nothing', async () => {
  const jobs = [unstartedJob()]
  const view = fixture('SyncDeletePane', { mode: 'history', initialPendingOnly: true }, { jobs,
    post: async (_path, body) => { jobs[0].state = 'dismissed'; return { job_id: body.job_id, state: 'dismissed' } },
  })
  try {
    await settle()
    const button = title => view.all(node => node.type === 'VBtn' && view.text(node) === title && view.visible(node))[0]
    await openHistoryRow(view)
    assert.equal(button('核验重试').props.disabled, true)
    assert(view.text().includes('无法重试：旧配置已变化'))
    assert(!view.text().includes('结束处理'))
    assert(!view.all(node => node.props.label === '结束原因').length)
    await button('忽略记录').props.onClick()
    await settle()
    assert.equal(view.writes.length, 0)
    assert(view.text().includes('确认忽略记录'))
    assert(view.text().includes('关联任务已不存在，无需删除'))
    await button('确认忽略记录').props.onClick()
    await settle()
    assert.deepEqual(view.writes, [{ path: 'sync_delete/dismiss', body: {
      job_id: 'old', expected_revision: 'a'.repeat(64),
    } }])
    assert(view.text().includes('暂无待处理记录'))
    assert(view.text().includes('已忽略，历史记录保留'))
    assert(!button('确认重试'))
    const filter = view.all(node => node.props.label === '仅待处理' && view.visible(node))[0]
    const filterHandlers = filter.props['onUpdate:modelValue']
    for (const handler of Array.isArray(filterHandlers) ? filterHandlers : [filterHandlers]) handler(false)
    await settle()
    assert(view.text().includes('已忽略'))
    await openHistoryRow(view)
    assert(view.text().includes('原失败原因：关联任务已不存在，无需删除'))
    assert(!button('忽略记录'))
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
  const readonly = fixture('SyncDeletePane', { mode: 'history', canManage: false }, { jobs: [unstartedJob()] })
  try {
    await settle()
    await openHistoryRow(readonly)
    const end = readonly.all(node => node.type === 'VBtn' && readonly.text(node) === '忽略记录')[0]
    assert.equal(end.props.disabled, true)
    end.props.onClick()
    await settle()
    assert.deepEqual(readonly.writes, [])
    assert(!readonly.text().includes('确认结束'))
  } finally { readonly.close() }
})

test('duplicate ignore cannot send a second request and late result cannot report success in a new instance', async () => {
  let resolveAction
  const view = fixture('SyncDeletePane', { mode: 'history' }, { jobs: [unstartedJob()],
    post: () => new Promise(resolve => { resolveAction = resolve }),
  })
  try {
    await settle()
    const button = title => view.all(node => node.type === 'VBtn' && view.text(node) === title && view.visible(node))[0]
    await openHistoryRow(view)
    await button('忽略记录').props.onClick()
    const ignore = button('确认忽略记录')
    const action = ignore.props.onClick()
    await ignore.props.onClick()
    await settle()
    assert.equal(view.writes.length, 1)
    view.props.pluginId = 'NewInstance'
    await settle()
    assert.equal(view.all(node => node.props.class === 'dm-history-expanded').length, 0)
    resolveAction({ job_id: 'old', state: 'dismissed' })
    await action
    await settle()
    assert(!view.text().includes('已忽略，历史记录保留'))
    assert(!view.text().includes('确认结束'))
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('rejected ignore keeps the reminder visible and exposes the failure', async () => {
  const view = fixture('SyncDeletePane', { mode: 'history', initialPendingOnly: true }, { jobs: [unstartedJob()],
    post: async () => { throw new Error('记录已变化，请刷新后重试') },
  })
  try {
    await settle()
    await openHistoryRow(view)
    const button = view.all(node => node.type === 'VBtn' && view.text(node) === '忽略记录' && view.visible(node))[0]
    await button.props.onClick()
    await settle()
    await view.all(node => node.type === 'VBtn' && view.text(node) === '确认忽略记录' && view.visible(node))[0].props.onClick()
    await settle()
    assert(view.text().includes('记录已变化，请刷新后重试'))
    assert(view.text().includes('旧媒体'))
    assert(!view.text().includes('已忽略，历史记录保留'))
    assert.equal(view.all(node => node.type === 'VBtn' && view.text(node) === '确认忽略记录' && view.visible(node))[0].props.disabled, false)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

for (const name of ['Config', 'Page']) {
  test(`${name} checks permission silently and only shows read-only after an explicit denial`, async () => {
    const pending = []
    const view = fixture(name, { initialConfig: {}, show_switch: true }, { permissions: () => new Promise(resolve => pending.push(resolve)) })
    try {
      const status = () => view.all(node => node.props['data-permission-status'] && view.visible(node))[0]
      const manage = () => view.all(node => node.type === 'VBtn' &&
        (name === 'Config' ? view.text(node) === '保存配置' : node.props['aria-label'] === '设置'))[0]
      assert.equal(Boolean(status()), false)
      assert(!view.text().includes('正在核验管理权限'))
      assert.equal(manage().props.disabled, true)
      if (name === 'Config') await manage().props.onClick()
      assert.deepEqual(view.writes, [])
      assert(!view.text().includes('当前登录身份没有管理权限'))
      pending.shift()({ can_manage: false })
      await settle()
      assert.equal(status().props['data-permission-status'], 'denied')
      assert(view.text().includes('当前登录身份没有管理权限'))
      const retry = view.all(node => node.type === 'VBtn' && view.text(node) === '重新检查' && view.visible(node))[0]
      const request = retry.props.onClick()
      await settle()
      assert.equal(Boolean(status()), false)
      assert.equal(manage().props.disabled, true)
      pending.shift()({ can_manage: true })
      await request
      await settle()
      assert.equal(Boolean(status()), false)
      assert.equal(manage().props.disabled, false)
      assert(!view.text().includes('只读模式'))
      assert.deepEqual(view.writes, [])
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  })

  test(`${name} treats cancellation and malformed permission response as errors and ignores old grants`, async () => {
    const pending = []
    const view = fixture(name, { initialConfig: {} }, { permissions: (_client, id) => new Promise((resolve, reject) => pending.push({ id, resolve, reject })) })
    try {
      const status = () => view.all(node => node.props['data-permission-status'] && view.visible(node))[0]
      view.props.pluginId = 'NewInstance'
      await settle()
      pending.shift().resolve({ can_manage: true })
      await settle()
      assert.equal(Boolean(status()), false)
      const cancellation = new Error('cancelled')
      cancellation.name = 'AbortError'
      pending.shift().reject(cancellation)
      await settle()
      assert.equal(status().props['data-permission-status'], 'error')
      assert(view.text().includes('权限核验'))
      assert(!view.text().includes('当前登录身份没有管理权限'))
      const retry = () => view.all(node => node.type === 'VBtn' && view.text(node) === '重新检查' && view.visible(node))[0]
      const invalid = retry().props.onClick()
      pending.shift().resolve({ can_manage: 'true' })
      await invalid
      await settle()
      assert.equal(status().props['data-permission-status'], 'error')
      assert(view.text().includes('身份核验失败'))
      const success = retry().props.onClick()
      pending.shift().resolve({ can_manage: true })
      await success
      await settle()
      assert.equal(Boolean(status()), false)
      assert.deepEqual(view.writes, [])
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  })

  test(`${name} exits loading when its permission request never returns and can retry`, async () => {
    let responds = false
    const view = fixture(name, { initialConfig: {} }, { permissionTimeoutMs: 15,
      permissions: () => responds ? Promise.resolve({ can_manage: true }) : new Promise(() => {}),
    })
    try {
      await new Promise(resolve => setTimeout(resolve, 35))
      await settle()
      const status = view.all(node => node.props['data-permission-status'] && view.visible(node))[0]
      assert.equal(status.props['data-permission-status'], 'error')
      assert(view.text().includes('权限核验超时'))
      assert(!view.text().includes('正在核验管理权限'))
      responds = true
      await view.all(node => node.type === 'VBtn' && view.text(node) === '重新检查' && view.visible(node))[0].props.onClick()
      await settle()
      assert(!view.all(node => node.props['data-permission-status'] && view.visible(node)).length)
      assert(view.reads.filter(path => path === 'user/current').length >= 2)
      assert(!view.reads.some(path => path === 'permissions'))
      assert.deepEqual(view.writes, [])
    } finally { view.close() }
  })
}


test('configuration arrives before slow status and shares the parent downloader request', async () => {
  let finishStatus
  const view = fixture('Config', {}, { get: {
    'auto_delete/status': () => new Promise(resolve => { finishStatus = resolve }),
  } })
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === '自动删除')[0].props.onClick()
    await settle()
    assert.equal(view.all(n => n.props.label === '扫描间隔')[0].props.modelValue, 5)
    assert.equal(view.reads.filter(path => path === 'downloaders').length, 1)
    finishStatus({ active: false })
    await settle()
  } finally { view.close() }
})

test('edits typed during a host save survive its readback and can be saved again', async () => {
  let release
  let stored = {}
  const view = fixture('Config', {}, { get: { '': () => structuredClone(stored) },
    async put(_path, body) {
      await new Promise(resolve => { release = resolve })
      stored = structuredClone(body)
      return { success: true }
    } })
  try {
    await settle()
    view.all(n => n.type === 'VListItem' && view.text(n) === '速度监控')[0].props.onClick()
    await settle()
    const field = () => view.all(n => n.props.label === '扫描间隔')[0]
    const save = () => view.all(n => n.type === 'VBtn' && view.text(n) === '保存配置')[0].props.onClick()
    field().props['onUpdate:modelValue'](52)
    const saving = save()
    await settle()
    field().props['onUpdate:modelValue'](61)
    release()
    await saving
    await settle()
    assert.equal(stored.speed_monitor_interval_seconds, 52)
    assert.equal(field().props.modelValue, 61)
    assert(view.text().includes('还有新修改待保存'))
    const savingAgain = save()
    await settle()
    release()
    await savingAgain
    assert.equal(stored.speed_monitor_interval_seconds, 61)
  } finally { view.close() }
})

test('empty App configuration hydrates the enabled switch from stored configuration without writes', async () => {
  const view = fixture('Config', { initialConfig: {} }, { hydrate: true, stored: { enabled: true } })
  try {
    await settle()
    const enable = view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0]
    assert.equal(enable.props.modelValue, true)
    assert.equal(view.reads.filter(path => path === '').length, 1)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('App host configuration refresh replaces stale enabled state but preserves pending user edits', async () => {
  let finish
  let stored = { enabled: true, speed_monitor_interval_seconds: 45 }
  let first = true
  const view = fixture('Config', { hostSdk: {}, initialConfig: { enabled: false, speed_monitor_interval_seconds: 30 } }, {
    hydrate: true, get: { '': () => {
      if (!first) return structuredClone(stored)
      first = false
      return new Promise(resolve => { finish = resolve })
    } }, put: async (_path, body) => { stored = structuredClone(body); return { success: true } },
  })
  try {
    await settle()
    view.all(node => node.type === 'VListItem' && view.text(node) === '速度监控')[0].props.onClick()
    await settle()
    const interval = () => view.all(node => node.props.label === '扫描间隔' && view.visible(node))[0]
    interval().props['onUpdate:modelValue'](52)
    finish(structuredClone(stored))
    await settle()
    assert.equal(view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0].props.modelValue, true)
    assert.equal(interval().props.modelValue, 52)
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
    assert.equal(stored.enabled, true)
    assert.equal(stored.speed_monitor_interval_seconds, 52)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('configuration hydration aborts old instance requests and rejects late responses', async () => {
  const pending = []
  const view = fixture('Config', { hostSdk: {}, initialConfig: {} }, { hydrate: true, get: {
    '': options => new Promise(resolve => { pending.push({ signal: options.signal, resolve }) }),
  } })
  try {
    await settle()
    assert.equal(pending.length, 1)
    view.props.pluginId = 'OtherInstance'
    await settle()
    assert.equal(pending.length, 2)
    assert.equal(pending[0].signal.aborted, true)
    pending[1].resolve({ enabled: false })
    await settle()
    pending[0].resolve({ enabled: true })
    await settle()
    assert.equal(view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0].props.modelValue, false)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('failed or invalid hydration preserves the current draft and valid Web configuration skips hydration', async () => {
  for (const result of [{}, null, [], new Error('unavailable')]) {
    const view = fixture('Config', { hostSdk: {}, initialConfig: { enabled: true } }, { hydrate: true, get: {
      '': async () => { if (result instanceof Error) throw result; return result },
    } })
    try {
      await settle()
      assert.equal(view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0].props.modelValue, true)
      assert.deepEqual(view.writes, [])
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  }
  const view = fixture('Config', { initialConfig: { enabled: false } }, { hydrate: true, stored: { enabled: true } })
  try {
    await settle()
    assert.equal(view.reads.includes(''), false)
    assert.equal(view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0].props.modelValue, false)
  } finally { view.close() }
})

test('failed App configuration hydration is visible and saving stays blocked until retry succeeds', async () => {
  let fail = true
  let stored = { enabled: true, transfer_enabled: true }
  const view = fixture('Config', { hostSdk: {}, initialConfig: {} }, { hydrate: true,
    get: { '': async () => { if (fail) throw new Error('private transport detail'); return structuredClone(stored) } },
    put: async (_path, body) => { stored = structuredClone(body); return { success: true } },
  })
  try {
    await settle()
    const hydrationNotice = () => view.all(node => node.props['data-config-hydration-error'] && view.visible(node))[0]
    const save = () => view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置' && view.visible(node))[0]
    const visibleHydrationAlert = () => view.all(node => node.type === 'VAlert' && view.text(node).includes('配置读取失败') && view.visible(node))[0]
    assert(visibleHydrationAlert(), JSON.stringify({ reads: view.reads, warnings: view.warnings, errors: view.errors }))
    assert(!view.text(visibleHydrationAlert()).includes('private transport detail'))
    assert.equal(save().props.disabled, true)
    await save().props.onClick()
    assert.equal(view.writes.some(item => item.path.startsWith('plugin/')), false)
    fail = false
    await view.all(node => node.type === 'VBtn' && view.text(node) === '重试读取' && view.visible(node))[0].props.onClick()
    await settle()
    assert.equal(Boolean(visibleHydrationAlert()), false)
    assert.equal(save().props.disabled, false)
    assert.equal(view.all(node => node.type === 'VSwitch' && view.label(node) === '启用插件')[0].props.modelValue, true)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('configuration hydration cannot update an unmounted page', async () => {
  let finish
  let signal
  const view = fixture('Config', { initialConfig: {} }, { hydrate: true, get: {
    '': options => { signal = options.signal; return new Promise(resolve => { finish = resolve }) },
  } })
  await settle()
  view.close()
  assert.equal(signal.aborted, true)
  finish({ enabled: true })
  await settle()
  assert.deepEqual(view.writes, [])
  assert.deepEqual(view.errors, [])
})


test('failure cache retry settings keep shared layout, defaults and saved draft', async () => {
  const view = fixture('Config', {}, { stored: { unknown: 'keep' } })
  try {
    await settle()
    const find = (type, text) => view.all(node => node.type === type && view.text(node) === text && view.visible(node))[0]
    const field = label => view.all(node => view.label(node) === label && view.visible(node))[0]
    await find('VListItem', 'IYUU 辅种').props.onClick()
    await settle()
    await find('button', '高级选项').props.onClick()
    await settle()
    const toggle = field('自动重试')
    const temporary = () => field('第1次失败')
    const permanent = () => field('第3次失败')
    assert.equal(toggle.props.modelValue, true)
    assert.equal(temporary().props.modelValue, 24)
    assert.equal(permanent().props.modelValue, 7)
    assert.equal(temporary().props.density, 'compact')
    assert.equal(permanent().props.variant, 'outlined')
    temporary().props['onUpdate:modelValue'](48)
    permanent().props['onUpdate:modelValue'](14)
    toggle.props['onUpdate:modelValue'](false)
    await settle()
    assert.equal(temporary().props.disabled, true)
    assert.equal(permanent().props.disabled, true)
    await find('VBtn', '保存配置').props.onClick()
    await settle()
    const saved = view.writes.find(item => item.path === 'plugin/ScopedInstance').body
    assert.equal(saved.iyuu_retry_failed, false)
    assert.equal(saved.iyuu_retry_hours, 48)
    assert.equal(saved.iyuu_permanent_retry_days, 14)
    assert.equal(saved.unknown, 'keep')
    assert.equal(saved.iyuu_onlyonce, false)
    assert.equal(view.text().includes('旧缓存从升级后的首次正式运行起计时'), false)
  } finally { view.close() }
})

test('window layout emits the standard size once and ignores old width preferences', async () => {
  for (const [name, width] of [['Config', '76rem'], ['Page', '84rem']]) {
    const storageReads = []
    const view = fixture(name, {}, { storage: {
      getItem: key => { storageReads.push(key); return 'true' },
      setItem: () => assert.fail('unexpected width preference write'),
    } })
    try {
      await settle()
      assert.deepEqual(view.layouts, [{ maxWidth: width }])
      assert.deepEqual(storageReads, [])
      assert.equal(view.all(node => /宽屏窗口|标准窗口/.test(node.props['aria-label'] || '')).length, 0)
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  }
})

test('IYUU inputs stay aligned without period help and automatic deletion retains its Cron help', async () => {
  for (const [name, labels, help] of [
    ['Config', ['IYUU Token', '执行周期'], null],
    ['AutoDeletePane', ['运行方式', '周期预设'], 'Cron 五段说明'],
  ]) {
    const view = fixture(name, {}, { settings: { ...defaults(), schedule_type: 'cron', cron: '0 3 * * *' } })
    try {
      await settle()
      if (name === 'Config') {
        view.all(node => node.type === 'VListItem' && view.text(node) === 'IYUU 辅种')[0].props.onClick()
        await settle()
      }
      const [left, right] = labels.map(label => view.all(node => node.props.label === label)[0])
      const leftColumn = left.parent
      const rightColumn = name === 'Config' ? right.parent : right.parent.parent
      const row = leftColumn.parent
      if (name === 'Config') {
        assert.notEqual(rightColumn.parent, row)
        assert.match(row.props.class, /dm-form-grid--one/)
        assert.match(rightColumn.parent.props.class, /dm-form-grid--one/)
      } else assert.equal(rightColumn.parent, row)
      assert.match(row.props.class, /dm-form-grid/)
      assert.equal(view.all(node => String(node.props.class || '').includes('dm-section-heading'), row).length, 0)
      for (const field of [left, right]) {
        assert.equal(field.props.density, 'compact')
        assert.equal(field.props.variant, 'outlined')
        assert(Object.hasOwn(field.props, 'hide-details'))
      }
      if (help) {
        const helpButton = view.all(node => node.props['aria-label'] === help)[0]
        assert.equal(view.all(node => node === helpButton, row).length, 0)
        assert.equal(helpButton.props['aria-expanded'], false)
        helpButton.props.onClick()
        await settle()
        assert.match(view.text(), /分、时、日、月、周/)
      } else {
        assert.equal(view.all(node => node.props['aria-label'] === '周期语法').length, 0)
        assert.doesNotMatch(view.text(), /Cron 五段依次/)
      }
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  }
})

test('all switches and alerts keep compact density and persistent input hints are removed', () => {
  for (const name of ['Config', 'AutoDeletePane', 'SyncDeletePane']) {
    const source = readFileSync(resolve(frontend, `src/components/${name}.vue`), 'utf8')
    for (const match of source.matchAll(/<VSwitch\b[^>]*>/g)) {
      assert.match(match[0], /density="compact"/, name)
      assert.match(match[0], /\binset\b/, name)
      assert.match(match[0], /\bhide-details\b/, name)
    }
    for (const match of source.matchAll(/<VAlert\b[^>]*>/g)) assert.match(match[0], /density="compact"/, name)
    assert.doesNotMatch(source, /\bpersistent-hint\b/)
  }
  assert.doesNotMatch(readFileSync(resolve(frontend, 'src/components/AutoDeleteCron.vue'), 'utf8'), /\bpersistent-hint\b/)
})

test('feature status and action tracks remain aligned for rows with and without navigation', async () => {
  const view = fixture('Page')
  try {
    await settle()
    const hasClass = (node, name) => String(node.props.class || '').split(' ').includes(name)
    const cards = view.all(node => hasClass(node, 'dm-feature-card'))
    assert.equal(cards.length, 8)
    const actionTracks = cards.map(card => view.all(node => hasClass(node, 'dm-feature-action'), card))
    assert(actionTracks.every(tracks => tracks.length === 1))
    assert.equal(actionTracks.filter(tracks => view.all(node => node.type === 'VIcon', tracks[0]).length === 0).length, 0)
    assert.equal(actionTracks.filter(tracks => view.all(node => node.type === 'VIcon', tracks[0]).length === 1).length, 8)
    const source = readUiSource('Page')
    const style = readFileSync(resolve(frontend, 'src/components/ui-standard-2.css'), 'utf8')
    const compiled = compiler.compileStyle({ source: style, filename: 'Page.vue', id: 'feature-tracks' })
    assert.deepEqual(compiled.errors, [])
    const ruleValue = (selector, property) => {
      let result
      compiled.rawResult.root.walkRules(rule => {
        if (!rule.selectors.some(value => value === selector || value.endsWith(' ' + selector))) return
        if (rule.parent.type === 'root') rule.walkDecls(property, declaration => { result = declaration.value })
      })
      return result
    }
    assert.equal(ruleValue('.dm-feature-end', 'grid-template-columns'), 'auto 40px')
    assert.equal(ruleValue('.dm-feature-action', 'grid-column'), '2')
    assert.equal(ruleValue('.dm-feature-status', 'justify-self'), 'end')
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('configuration matrix, feature tracks and responsive controls use precise grids', () => {
  const config = readUiSource('Config')
  const page = readUiSource('Page')
  const formLayout = readFileSync(resolve(frontend, 'src/components/form-layout.css'), 'utf8')
  assert.match(config, /\.dm-module-grid \{[^}]*grid-template-columns: repeat\(3, minmax\(0, 1fr\)\)/)
  assert.doesNotMatch(config, /max-width: 960px[^\n]*\.dm-module-grid/)
  assert.match(config, /@container dm-ui \(max-width: 760px\)[\s\S]*?\.dm-module-grid[^}]*minmax\(0, 1fr\)/)
  assert.match(config, /\.dm-config \{\s*width: 100%;\s*max-width: 100%;\s*padding: 0;/)
  assert.match(config, /class="dm-upload-toolbar-actions dm-action-pair"/)
  assert.match(formLayout, /\.dm-action-pair \{[^}]*repeat\(2, minmax\(0, 1fr\)\)/)
  assert.match(config, /\.dm-save-notice \{[^}]*min-width: 0;[^}]*flex: 1 1 200px/)
  assert.match(config, /\.dm-save-buttons \{[^}]*flex: 0 0 auto/)
  assert.match(page, /\.dm-feature-card \{[^}]*grid-template-columns: 30px minmax\(0, 1fr\) auto/)
  assert.match(page, /\.dm-runtime-grid \{[^}]*align-items: stretch/)
  assert.match(page, /\.dm-monitor-metric:nth-child\(2n \+ 1\) \{[^}]*border-inline-start: none; padding-inline-start: 0/)
  for (const [source, side] of [[config, 'nav'], [page, 'side']]) {
    assert.match(source, new RegExp(`\\.dm-${side} \\{[^}]*min-height: 0; overflow-y: auto`))
    assert.doesNotMatch(source, /\.dm-width-toggle|--wide\b|dm_ui_wide/)
  }
})

test('v33 shell removes nested framing, hides single tabs and keeps compact aligned toolbars', async () => {
  for (const name of ['Config', 'Page']) {
    const view = fixture(name, { show_switch: false })
    try {
      await settle()
      const toolbar = view.all(node => node.type === 'VToolbar')[0]
      assert.equal(toolbar.props.height, '64')
      assert.equal(toolbar.props.density, 'comfortable')
      assert(view.text(toolbar).includes('下载中心'))
      assert(view.all(node => node.type === 'VList').every(node => node.props.density === 'compact'))
      assert.equal(view.all(node => node.props['aria-label'] === (name === 'Config' ? '查看详情' : '设置')).length, 0)
      const toolbarButtons = view.all(node => node.type === 'VBtn', toolbar)
      assert(toolbarButtons.every(node => node.props.size === '40' && node.props.variant === 'text'))
      assert.equal(view.all(node => String(node.props.class || '').includes('dm-subtabs')).length, 0)
      if (name === 'Config') {
        view.all(node => node.type === 'VListItem' && view.text(node) === '转移做种')[0].props.onClick()
        await settle()
        const subtabs = view.all(node => node.props['aria-label'] === '子标签')[0]
        assert.equal(view.all(node => node.type === 'button', subtabs).length, 3)
        assert.equal(view.all(node => node.type === 'button' && node.props['aria-pressed'] === true, subtabs).length, 1)
        view.all(node => node.type === 'VListItem' && view.text(node) === '运行总览')[0].props.onClick()
        await settle()
        assert.equal(view.all(node => node.props['aria-label'] === '子标签').length, 0)
      }
      assert.deepEqual(view.errors, [])
      assert.deepEqual(view.warnings, [])
    } finally { view.close() }
  }
  const config = readUiSource('Config')
  const form = readFileSync(resolve(frontend, 'src/components/form-layout.css'), 'utf8')
  assert.match(config, /<VDivider v-if="showSubtabs"/)
  assert.match(config, /\.dm-card \{[^}]*max-width: 100%;[^}]*padding: 0;[^}]*border-radius: 0;[^}]*border: 0;[^}]*background: transparent/s)
  assert.match(config, /\.dm-subtabs \{[^}]*margin: 8px 14px; padding: 3px; border-radius: 11px/)
  assert.match(config, /\.dm-nav-group-title \{[^}]*font-size: 10px/)
  assert.doesNotMatch(form, /border-inline-start: 3px/)
  assert.match(form, /\.dm-switch-row \{[^}]*grid-template-columns: minmax\(0, 1fr\) auto; align-items: center; gap: 16px; padding: 8px 14px/)
})

test('v33 grouped switches have unique associated titles, right-edge rows and precise destructive colors', async () => {
  const view = fixture('Config', {}, { settings: { ...defaults(), rules: [{ id: 'rule', name: '测试', enabled: false, conditions: {}, ignore_case: true }] } })
  try {
    await settle()
    const ids = new Set()
    for (const title of ['转移做种', 'IYUU 辅种', '命名补刀', '站点标签', '做种校验', '速度监控', '上传限速', '同步删除', '自动删除']) {
      view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      const subs = view.all(node => node.type === 'button').map(node => view.text(node))
      for (const sub of subs.length ? subs : [null]) {
        if (sub) view.all(node => node.type === 'button' && view.text(node) === sub)[0].props.onClick()
        await settle()
        const switches = view.all(node => node.type === 'VSwitch' && view.visible(node) && view.label(node) !== '启用插件')
        for (const control of switches) {
          assert.equal(control.props.label, undefined)
          assert(control.props['aria-labelledby'])
          assert(view.label(control).length > 0)
          assert.match(control.parent.props.class, /dm-switch-row/)
          assert.match(control.parent.parent.props.class, /dm-switch-group/)
          assert.equal(control.props.density, 'compact')
          assert(Object.hasOwn(control.props, 'inset') && Object.hasOwn(control.props, 'hide-details'))
          assert.equal(control.props.color, /删除源种子|删除重复种子|删除网盘文件|删除下载源文件|移除源种|清理整理记录/.test(view.label(control)) ? 'error' : 'success')
        }
        const visibleIds = view.all(node => node.props.id && view.visible(node)).map(node => node.props.id)
        assert.equal(new Set(visibleIds).size, visibleIds.length)
        switches.forEach(control => ids.add(control.props['aria-labelledby']))
      }
    }
    assert.equal(ids.size, 33)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('v33 unit fields use native suffixes and syntax menus stay closed until requested', async () => {
  const view = fixture('Config', { initialConfig: { upload_limit_downloaders: ['QB'], speed_monitor_downloaders: ['QB'] } }, { get: {
    downloaders: async () => [{ title: 'QB', value: 'QB', type: 'qbittorrent' }],
  } })
  try {
    await settle()
    for (const [title, sub, labels] of [
      ['上传限速', '基础设置', [['新种宽限', '分钟'], ['总上限', 'KiB/s']]],
      ['速度监控', '基础设置', [['扫描间隔', '秒'], ['保护下限', 'MiB/s']]],
      ['速度监控', '条件筛选', [['启动宽限', '分钟'], ['时长倍数', '倍']]],
      ['转移做种', '基础设置', [['延迟时间', '分钟']]],
      ['转移做种', '高级选项', [['兜底间隔', '分钟']]],
      ['IYUU 辅种', '条件筛选', [['最小体积', 'GB']]],
      ['IYUU 辅种', '高级选项', [['第1次失败', '小时'], ['第2次失败', '天'], ['第3次失败', '天'], ['第4次失败', '天']]],
      ['做种校验', null, [['检查间隔', '秒'], ['最大等待', '分钟']]],
    ]) {
      view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      if (sub) view.all(node => node.type === 'button' && view.text(node) === sub)[0].props.onClick()
      await settle()
      for (const [label, suffix] of labels) {
        const field = view.all(node => node.type === 'VTextField' && node.props.label === label && view.visible(node))[0]
        assert(field, `${title}/${sub}/${label}`)
        assert.equal(field.props.suffix, suffix)
      }
    }
    for (const [title, help, expected] of [
      ['IYUU 辅种', '辅种补查格式', '站名:/查询路径'],
      ['命名补刀', '命名变量', 'season_episode'],
      ['站点标签', '标签映射语法', '完整制作组后缀'],
    ]) {
      view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      assert(!view.text().includes(expected))
      const button = view.all(node => node.props['aria-label'] === help)[0]
      assert.equal(view.text(button), '?')
      assert.equal(button.props['aria-expanded'], false)
      button.props.onClick()
      await settle()
      assert(view.text().includes(expected))
      button.props.onClick()
      await settle()
      assert(!view.text().includes(expected))
    }
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('automatic deletion uses native hour, volume, speed and retention suffixes without changing numeric data', async () => {
  const settings = { ...defaults(), rules: [{ id: 'rule', name: '测试', enabled: false, conditions: { seed_hours_min: 0.5, upload_kib_max: 0 } }] }
  const view = fixture('AutoDeletePane', { section: 'filter' }, { settings })
  try {
    await settle()
    for (const [label, suffix] of [['最少做种', '小时'], ['最少添加', '小时'], ['最小体积', 'GiB'], ['最大体积', 'GiB'], ['最大上传', 'KiB/s']]) {
      const field = view.all(node => node.props.label === label)[0]
      assert.equal(field.props.suffix, suffix)
      assert.equal(field.props.placeholder, '留空不限')
    }
    assert.equal(view.all(node => node.props.label === '最少做种')[0].props['model-value'], 0.5)
    assert.equal(view.all(node => node.props.label === '最大上传')[0].props['model-value'], 0)
    view.props.section = 'advanced'
    await settle()
    assert.equal(view.all(node => node.props.label === '记录保留')[0].props.suffix, '天')
    assert.equal(view.all(node => node.props.label === '采样间隔')[0].props.suffix, '分钟')
    assert(view.text().includes('允许目录、路径映射或规则关键条件变化后，需要重新调试确认'))
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('config refresh reserves two pixels and retains existing cards and unsaved inputs', async () => {
  let finish, calls = 0
  const view = fixture('Config', {}, { get: { overview: () => ++calls === 1 ? Promise.resolve({ cards: {}, modules: [] }) : new Promise(resolve => { finish = resolve }) } })
  try {
    await settle()
    const pending = view.refresh()
    await settle()
    const progress = view.all(node => node.props['aria-label'] === '正在刷新配置数据')[0]
    assert.equal(progress.props.height, '2')
    assert(view.visible(progress))
    assert.equal(view.all(node => node.props['data-module']).length, 9)
    view.all(node => node.type === 'VListItem' && view.text(node) === '转移做种')[0].props.onClick()
    await settle()
    view.all(node => node.props.label === '源数据文件根路径')[0].props['onUpdate:modelValue']('/draft')
    finish({ cards: {}, modules: [] })
    await pending
    await settle()
    assert.equal(view.all(node => node.props.label === '源数据文件根路径')[0].props.modelValue, '/draft')
    assert(!view.visible(progress))
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('transfer blockers are listed once and only managers can jump to transfer settings', async () => {
  const blockers = [
    { key: 'from', title: '源下载器未配置', detail: '请选择下载器' },
    { key: 'to', title: '目标下载器不可用', detail: 'QB 不可用，请检查下载器连接' },
    { key: 'source_path', title: '源种子目录不可访问', detail: '请检查目录权限' },
  ]
  for (const [enabled, transferEnabled, canManage, showSwitch] of [
    [true, true, true, true], [true, true, false, true], [true, true, true, false],
    [true, false, true, true], [false, true, true, true],
  ]) {
    const view = fixture('Page', { show_switch: showSwitch }, { permissions: () => ({ can_manage: canManage }), overview: {
      config: { enabled, transfer_enabled: transferEnabled },
      modules: [{ key: 'transfer', blockers }],
    } })
    try {
      await settle()
      const visible = enabled && transferEnabled
      const panel = view.all(node => node.props['aria-label'] === '需要关注')
      assert.equal(panel.length, Number(visible))
      const stats = view.all(node => node.props.class === 'dm-overview-stat-value')
      assert.deepEqual(stats.slice(2).map(node => view.text(node)), ['0', visible ? '3' : '0'])
      const settings = view.all(node => node.type === 'VBtn' && view.text(node) === '去设置')
      assert.equal(settings.length, visible && canManage && showSwitch ? 3 : 0)
      if (visible) {
        assert.equal(view.all(node => node.props.class === 'dm-attention-item').length, 3)
        for (const item of blockers) {
          assert(view.text(panel[0]).includes(item.title))
          assert(view.text(panel[0]).includes(item.detail))
        }
      }
      if (settings.length) {
        await settings[0].props.onClick()
        assert.deepEqual(view.events, ['switch'])
      }
      assert.deepEqual(view.writes, [])
      assert(!view.reads.includes('diagnostics'))
    } finally { view.close() }
    if (enabled && transferEnabled && canManage && showSwitch) {
      const config = fixture('Config')
      try {
        await settle()
        assert(config.all(node => node.props.label === '源下载器').some(node => config.visible(node)))
      } finally { config.close() }
    }
  }
})

test('near-archive naming failures count only once in overview', async () => {
  const view = fixture('Page', {}, { overview: { archive: { active_failed: 2, near_archive: 1 } } })
  try {
    await settle()
    const stats = view.all(node => node.props.class === 'dm-overview-stat-value')
    assert.deepEqual(stats.slice(2).map(node => view.text(node)), ['2', '0'])
    assert.equal(view.all(node => node.props.class === 'dm-attention-item').length, 1)
    assert(view.text().includes('2 条记录连续失败，其中 1 条接近归档阈值'))
  } finally { view.close() }
})

test('direct sidebar navigation clears sync review filtering and keeps only the host refresh', async () => {
  const view = fixture('Page', {}, { overview: { modules: [{ key: 'sync_delete', title: '同步删除', pending: 1 }] } })
  try {
    await settle()
    const attention = view.all(node => String(node.props.class || '').includes('dm-attention-item'))[0]
    await view.all(node => node.type === 'VBtn' && view.text(node) === '查看', attention)[0].props.onClick()
    await settle()
    const pending = () => view.all(node => node.props.label === '仅待处理')[0]
    assert.equal(pending().props.modelValue, true)
    assert(view.reads.some(path => path.includes('pending_only=true')))
    await view.all(node => node.type === 'VListItem' && view.text(node) === '同步删除')[0].props.onClick()
    await settle()
    assert.equal(pending().props.modelValue, false)
    assert(view.reads.some(path => path.includes('pending_only=false')))
    assert.equal(view.all(node => node.type === 'VBtn' && node.props.icon === 'mdi-refresh').length, 1)
    assert.deepEqual(view.writes, [])
  } finally { view.close() }
})

test('manual overview refresh keeps confirmed cards visible with a thin progress bar', async () => {
  let complete
  let requests = 0
  const view = fixture('Page', {}, { get: { overview: () => {
    requests++
    return requests === 1 ? Promise.resolve({ cards: {}, modules: [] }) : new Promise(resolve => { complete = resolve })
  } } })
  try {
    await settle()
    const refresh = () => view.all(node => node.type === 'VBtn' && node.props.title === '刷新')[0]
    const pending = refresh().props.onClick()
    await settle()
    assert.equal(refresh().props.loading, true)
    assert.equal(view.all(node => String(node.props.class || '').includes('dm-feature-grid')).length, 1)
    assert.equal(view.all(node => node.type === 'VProgressCircular').length, 0)
    assert.equal(view.all(node => node.type === 'VProgressLinear' && node.props.height === '2').length, 1)
    complete({ cards: {}, modules: [] })
    await pending
    await settle()
    assert.equal(refresh().props.loading, false)
  } finally { view.close() }
})

test('overview load failure never presents empty data as healthy and automatic recovery clears the old error', async () => {
  let calls = 0
  const view = fixture('Page', {}, { get: { overview: async () => {
    calls++
    if (calls === 1) throw new Error('first overview read failed')
    if (calls === 2) throw new Error('automatic overview read failed')
    return { cards: {}, modules: [] }
  } } })
  try {
    await settle()
    assert(view.text().includes('first overview read failed'))
    assert(view.text().includes('总览数据暂不可用'))
    assert.equal(view.all(node => String(node.props.class || '').includes('dm-overview-stat')).length, 0)
    await view.timers.at(-1)()
    await settle()
    assert(view.text().includes('automatic overview read failed'))
    assert.equal(view.all(node => String(node.props.class || '').includes('dm-overview-stat')).length, 0)
    await view.timers.at(-1)()
    await settle()
    assert.equal(view.text().includes('automatic overview read failed'), false)
    assert(view.all(node => String(node.props.class || '').includes('dm-overview-stat')).length > 0)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('toolbar refresh reports the real pending request in exactly six tabs', async () => {
  const task = { task_id: 'round', status: 'completed' }
  const cases = [
    ['运行总览', 'overview', { cards: {}, modules: [] }],
    ['辅种记录', 'reseed/results', { task_id: 'round', task, items: [], total: 0 }],
    ['命名记录', 'rename_history?page=1&page_size=15', { items: [], total: 0 }],
    ['归档记录', 'rename_archive?page=1&page_size=15', { items: [], total: 0 }],
    ['同步删除', 'sync_delete/history?page=1&page_size=15&pending_only=false', { items: [], total: 0, enabled: true }],
    ['自动删除', 'auto_delete/status', { state: 'disabled', active: false }],
  ]
  for (const [title, endpoint, data] of cases) {
    let blocked = false
    let complete
    const view = fixture('Page', {}, { get: {
      'reseed/history': () => ({ items: [task] }),
      [endpoint]: () => blocked ? new Promise(resolve => { complete = resolve }) : data,
    } })
    try {
      await settle()
      assert.deepEqual(view.all(node => node.type === 'VListItem').map(node => view.text(node)), cases.map(([tab]) => tab))
      await view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      blocked = true
      const refresh = () => view.all(node => node.type === 'VBtn' && node.props.title === '刷新')[0]
      const pending = refresh().props.onClick()
      await settle()
      assert.equal(refresh().props.loading, true, title)
      assert.equal(typeof complete, 'function', title)
      complete(data)
      await pending
      await settle()
      assert.equal(refresh().props.loading, false, title)
      assert.deepEqual(view.errors, [], title)
    } finally { view.close() }
  }
})

test('reseed polling preserves the expanded record when rows reorder and receipt stages change', async () => {
  const task = { task_id: 'round', status: 'completed' }
  let items = [
    { source_name: '第一条', source_hash: 'a', site: '站点', recorded_at: 1, state: 'added', stage: 'submission' },
    { source_name: '第二条', source_hash: 'b', site: '站点', recorded_at: 2, state: 'added', stage: 'submission' },
  ]
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: [task] }),
    'reseed/results': () => ({ task_id: 'round', task, items, total: 2 }),
  } })
  try {
    await settle()
    const rows = () => view.all(node => String(node.props.class || '') === 'dm-history-row')
    view.all(node => node.type === 'VBtn' && view.text(node) === '明细', rows()[1])[0].props.onClick({ stopPropagation() {} })
    await settle()
    items = [{ ...items[1], state: 'verified', stage: 'verification' }, items[0]]
    await view.refresh()
    await settle()
    const expanded = view.all(node => String(node.props.class || '') === 'dm-history-expanded')
    assert.equal(expanded.length, 1)
    assert(view.text(expanded[0]).includes('第二条'))
    assert.equal(view.all(node => node.type === 'VBtn' && view.text(node) === '明细', rows()[0])[0].props['aria-expanded'], true)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('reseed retry details always use Shanghai time and reject invalid timestamps', async () => {
  const previousZone = process.env.TZ
  process.env.TZ = 'America/New_York'
  try {
    for (const [retryAt, expected] of [[1700000000, '2023-11-15 06:13:20'],
      ['1700000000', '2023-11-15 06:13:20'], [null, ''], [0, ''], [-1, ''], ['invalid', ''], [1e20, '']]) {
      const task = { task_id: 'retry-time', status: 'completed' }
      const view = fixture('ReseedTask', {}, { get: {
        'reseed/history': () => ({ items: [task], total: 1 }),
        'reseed/results': () => ({ task_id: task.task_id, task, total: 1, items: [
          { source_name: '重试任务', state: 'failed', retry_at: retryAt },
        ] }),
      } })
      try {
        await settle()
        view.all(node => node.type === 'VBtn' && view.text(node) === '明细')[0].props.onClick({ stopPropagation() {} })
        await settle()
        const expanded = view.all(node => String(node.props.class || '') === 'dm-history-expanded')[0]
        const text = view.text(expanded)
        assert.equal(text.includes('最早可重试时间'), Boolean(expected), String(retryAt))
        if (expected) assert(text.includes(`${expected}（上海时间）`), text)
        assert(!text.includes('本地时间'))
        assert.deepEqual(view.errors, [])
      } finally { view.close() }
    }
  } finally {
    if (previousZone === undefined) delete process.env.TZ
    else process.env.TZ = previousZone
  }
})

function hasClass(node, name) {
  return String(node.props.class || '').split(' ').includes(name)
}

test('all five history tabs keep one sample heading, controls and column header outside the scrolling list', async () => {
  const view = fixture('Page')
  try {
    await settle()
  for (const [tab, title] of [['命名记录', '命名记录'], ['归档记录', '归档记录'], ['辅种记录', '辅种记录'], ['同步删除', '同步删除'], ['自动删除', '自动删除']]) {
      view.all(node => node.type === 'VListItem' && view.text(node) === tab)[0].props.onClick()
      await settle()
      const panel = view.all(node => hasClass(node, 'dm-history-panel'))[0]
      const heading = view.all(node => hasClass(node, 'dm-history-heading'))
      const scroll = view.all(node => hasClass(node, 'dm-history-scroll'))[0]
      assert.equal(heading.length, 1, tab)
      assert.equal(heading[0].parent, panel, tab)
      assert.equal(view.text(view.all(node => node.type === 'h2', heading[0])[0]), title)
      assert.equal(view.text(view.all(node => hasClass(node, 'dm-eyebrow'), heading[0])[0]), '活动记录')
      assert.equal(scroll.parent, panel)
      assert.equal(view.all(node => hasClass(node, 'dm-history-heading'), scroll).length, 0)
      assert.equal(view.all(node => node.type === 'VSelect' || node.type === 'VSwitch', scroll).length, 0)
      const headrow = view.all(node => hasClass(node, 'dm-history-headrow'))[0]
      if (headrow) {
        assert.equal(headrow.parent, panel)
        assert.equal(view.text(headrow), '记录时间任务 / 摘要状态')
      } else assert.equal(view.all(node => node.props.class === 'dm-history-summary').length, 0)
      const footer = view.all(node => hasClass(node, 'dm-history-pagination'))[0]
      assert.equal(footer.parent, panel)
      assert.equal(view.all(node => node.type === 'h3' && hasClass(node, 'dm-history-title')).length, 0)
    }
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('the shared review dialog preserves its compact title-free history panel and filter without writes', async () => {
  const view = fixture('SyncDeletePane', { mode: 'history', showRefresh: true }, { jobs: [unstartedJob()] })
  try {
    await settle()
    assert.equal(view.all(node => hasClass(node, 'dm-history-heading')).length, 0)
    const scroll = view.all(node => hasClass(node, 'dm-history-scroll'))[0]
    assert.equal(view.all(node => node.type === 'VSwitch', scroll).length, 0)
    assert.equal(view.all(node => node.type === 'VSwitch' && node.props.label === '仅待处理').length, 1)
    assert.equal(view.all(node => node.type === 'VBtn' && node.props['aria-label'] === '刷新同步删除记录').length, 1)
    assert.equal(view.all(node => node.props['data-sync-record'] === 'old').length, 1)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('history detail control toggles exactly once and preserves full text without an interactive summary', async () => {
  const name = '长记录名称与错误明细不能因为摘要省略而丢失'
  const view = fixture('HistoryRow', { name, subtitle: '摘要原因', time: '2026-12-05 20:36:19', status: '失败' })
  try {
    const row = view.all(node => hasClass(node, 'dm-history-summary'))[0]
    const time = view.all(node => hasClass(node, 'dm-history-time'))[0]
    assert.deepEqual(view.all(node => node.type === 'span', time).slice(1).map(node => view.text(node)), ['2026-12-05', '20:36:19'])
    assert.equal(row.props.role, undefined)
    assert.equal(typeof row.props.onClick, 'function')
    assert.equal(row.props.onKeydown, undefined)
    const detail = view.all(node => node.type === 'VBtn' && view.text(node) === '明细')[0]
    assert.equal(detail.props['aria-expanded'], false)
    detail.props.onClick()
    await settle()
    assert.equal(detail.props['aria-expanded'], true)
    assert(view.text(view.all(node => hasClass(node, 'dm-history-expanded'))[0]).includes(name))
    detail.props.onClick()
    await settle()
    assert.equal(detail.props['aria-expanded'], false)
    detail.props.onClick()
    await settle()
    assert.equal(detail.props['aria-expanded'], true)
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})

test('desktop container changes update every history API page size, offset and displayed capacity', async () => {
  const previousObserver = global.ResizeObserver
  const observers = []
  global.ResizeObserver = class {
    constructor(notify) { this.notify = notify; this.nodes = []; observers.push(this) }
    observe(node) { this.nodes.push(node) }
    disconnect() { this.disconnected = true }
  }
  const resultRequests = []
  const task = { task_id: 'adaptive-round', status: 'completed' }
  const view = fixture('Page', {}, {
    read: path => /^(rename_history|rename_archive|sync_delete\/history|auto_delete\/history)\?/.test(path)
      ? { total: 100, items: [], enabled: true } : undefined,
    get: {
      'reseed/history': () => ({ items: [task] }),
      'reseed/results': ({ params }) => {
        resultRequests.push(params)
        return { task_id: task.task_id, task, total: 100, items: [] }
      },
    },
  })
  try {
    await settle()
  for (const [tab, endpoint] of [['命名记录', 'rename_history'], ['归档记录', 'rename_archive'], ['同步删除', 'sync_delete/history'], ['自动删除', 'auto_delete/history'], ['辅种记录', 'reseed/results']]) {
      view.all(node => node.type === 'VListItem' && view.text(node) === tab)[0].props.onClick()
      await settle()
      const panel = view.all(node => hasClass(node, 'dm-history-panel'))[0]
      const scroll = view.all(node => hasClass(node, 'dm-history-scroll'))[0]
      const observer = observers.find(item => item.nodes.some(node => vue.toRaw(node) === panel))
      assert(observer, tab)
      panel.clientWidth = 1000
      scroll.clientHeight = 464
      observer.notify()
      await settle()
      assert(hasClass(panel, 'dm-history-panel--desktop'), tab)
      assert.equal(view.text(view.all(node => hasClass(node, 'dm-history-page-size'))[0]), '8 条 / 页', tab)
      if (endpoint === 'reseed/results') {
        assert.equal(resultRequests.at(-1).limit, 8)
        assert.equal(resultRequests.at(-1).offset, 0)
        assert.equal(resultRequests.at(-1).task_id, task.task_id)
        assert.equal(resultRequests.at(-1).state, 'failed')
      } else {
        assert(view.reads.some(path => path.startsWith(endpoint + '?') && path.includes('page_size=8')), tab)
      }
      const pagination = view.all(node => node.type === 'VPagination')[0]
      const handlers = pagination.props['onUpdate:modelValue']
      for (const handler of Array.isArray(handlers) ? handlers : [handlers]) handler(2)
      await settle()
      if (endpoint === 'reseed/results') assert.equal(resultRequests.at(-1).offset, 8)
      else assert(view.reads.some(path => path.startsWith(endpoint + '?') && path.includes('page=2') && path.includes('page_size=8')), tab)
      scroll.clientHeight = 290
      observer.notify()
      await settle()
      assert.equal(view.text(view.all(node => hasClass(node, 'dm-history-page-size'))[0]), '5 条 / 页', tab)
      panel.clientWidth = 500
      observer.notify()
      await settle()
      assert.equal(hasClass(panel, 'dm-history-panel--desktop'), false)
      assert.equal(view.text(view.all(node => hasClass(node, 'dm-history-page-size'))[0]), '15 条 / 页', tab)
    }
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally {
    view.close()
    global.ResizeObserver = previousObserver
  }
  assert(observers.every(observer => observer.disconnected))
})

test('every history detail opens a scrollable dialog and the Page back handler closes it without writes', async () => {
  const task = { task_id: 'dialog-round', status: 'completed' }
  const view = fixture('Page', {}, {
    renameRecords: [{ hash: 'named', time: 1, after_name: '命名任务' }],
    archiveRecords: [{ hash: 'archived', archived_at: 1, name: '归档任务' }],
    jobs: [unstartedJob()],
    get: {
      'reseed/history': () => ({ items: [task] }),
      'reseed/results': () => ({ task_id: task.task_id, task, total: 1, items: [{ source_name: '辅种任务', source_hash: 'source' }] }),
    },
  })
  try {
    await settle()
  for (const tab of ['命名记录', '归档记录', '同步删除', '自动删除', '辅种记录']) {
      view.all(node => node.type === 'VListItem' && view.text(node) === tab)[0].props.onClick()
      await settle()
      await openHistoryRow(view)
      const dialog = view.all(node => node.type === 'VDialog' && node.props.modelValue)[0]
      assert(dialog, tab)
      assert([true, ''].includes(dialog.props.scrollable))
      assert.equal(view.all(node => node.type === 'VCardTitle', dialog).length, 1)
      assert.equal(view.all(node => node.type === 'VCardText', dialog).length, 1)
      assert.equal(view.all(node => node.type === 'VBtn' && node.props['aria-label'] === '关闭记录明细', dialog).length, 1)
      assert.equal(view.back(), true, tab)
      await settle()
      assert.equal(view.all(node => node.type === 'VDialog' && node.props.modelValue).length, 0)
      assert.equal(view.back(), false, tab)
    }
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
    assert.deepEqual(view.warnings, [])
  } finally { view.close() }
})


test('all nine basic modules share heading and switch-group hierarchy without idle summaries', async () => {
  const view = fixture('Config', { initialConfig: { enabled: true } })
  try {
    await settle()
    for (const title of ['速度监控', '转移做种', 'IYUU 辅种', '命名补刀', '站点标签', '做种校验', '同步删除', '自动删除', '上传限速']) {
      await view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
      await settle()
      const headings = view.all(node => view.visible(node) && String(node.props.class || '').split(' ').includes('dm-form-section-heading') && view.all(child => String(child.props.class || '').split(' ').includes('dm-section-title') && view.text(child) === '基础设置', node).length > 0)
      assert.equal(headings.length, 1, title)
      assert(view.text(headings[0]).includes('基础设置'), title)
      const groups = view.all(node => view.visible(node) && String(node.props.class || '').split(' ').includes('dm-switch-group'))
      assert(groups.length >= 1, title)
      assert(groups[0].children.some(row => view.text(row).includes('启用')), title)
      if (title === '自动删除') {
        assert.equal(view.all(node => view.visible(node) && /最近扫描|下次运行/.test(node.text || '')).length, 0)
        assert(view.all(node => node.props['aria-label'] === '自动删除运行操作')[0].parent === headings[0])
      }
    }
    assert.deepEqual(view.writes, [])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

async function openIYUU(view) {
  await settle()
  await view.all(node => node.type === 'VListItem' && view.text(node) === 'IYUU 辅种')[0].props.onClick()
  await settle()
  return view.all(node => node.type === 'VBtn' && view.text(node) === '运行一次')[0]
}
const iyuuConfig = () => ({ enabled: true, iyuu_enabled: true, iyuu_token: 'mock-token', iyuu_onlyonce: false, iyuu_downloaders: ['QB'] })

test('IYUU result notifications default on, stay independent and save an explicit false', async () => {
  for (const stored of [{ notify: false }, { notify: true, iyuu_notify: false }]) {
    const view = fixture('Config', { initialConfig: { ...iyuuConfig(), ...stored } })
    try {
      await openIYUU(view)
      const rows = view.all(node => node.props.class === 'dm-switch-row' && /^(启用 IYUU 辅种|发送结果通知)$/.test(view.text(node)))
      assert.deepEqual(rows.map(row => view.text(row)), ['启用 IYUU 辅种', '发送结果通知'])
      assert.equal(rows[0].parent, rows[1].parent)
      const toggle = rows[1].children.find(node => node.type === 'VSwitch')
      assert.equal(toggle.props.modelValue, stored.iyuu_notify ?? true)
      toggle.props['onUpdate:modelValue'](false)
      await settle()
      await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
      await settle()
      if (stored.iyuu_notify === false) {
        assert.deepEqual(view.writes, [])
        assert.equal(toggle.props.modelValue, false)
      } else {
        assert.equal(view.writes.at(-1).body.iyuu_notify, false)
        assert.equal(view.writes.at(-1).body.notify, stored.notify)
      }
    } finally { view.close() }
  }
})

test('IYUU run-once uses its dedicated action once and ordinary save cannot replay it', async () => {
  let release
  const pending = new Promise(resolve => { release = resolve })
  const view = fixture('Config', { initialConfig: iyuuConfig() }, { post: path => path === 'reseed/run' ? pending : undefined })
  try {
    const button = await openIYUU(view)
    assert.equal(button.props.disabled, false)
    assert.deepEqual(view.writes, [])
    const first = button.props.onClick()
    await settle()
    assert.equal(button.props.disabled, true)
    await button.props.onClick()
    assert.equal(view.writes.length, 1)
    assert.equal(view.writes[0].path, 'reseed/run')
    assert.deepEqual(view.writes[0].body, {})
    release({ task_id: 'run-1', status: 'queued' })
    await first
    await settle()
    assert(!view.text().includes('辅种已完成'))
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
    await settle()
    assert.equal(view.writes.filter(item => item.path === 'reseed/run').length, 1)
    assert.equal(view.writes.filter(item => item.path === 'plugin/ScopedInstance').some(item => item.body.iyuu_onlyonce === true), false)
    assert.deepEqual(view.errors, [])
  } finally { release?.({ success: true }); view.close() }
})

test('IYUU unconfirmed run does not leave a trigger for later ordinary saves', async () => {
  const view = fixture('Config', { initialConfig: iyuuConfig() }, { post: async path => {
    if (path === 'reseed/run') throw new Error('mock unconfirmed')
  } })
  try {
    const button = await openIYUU(view)
    await button.props.onClick()
    await settle()
    assert.equal(view.writes.length, 1)
    assert.equal(view.writes[0].path, 'reseed/run')
    assert.deepEqual(view.writes[0].body, {})
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
    await settle()
    assert.equal(view.writes.filter(item => item.path === 'reseed/run').length, 1)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('IYUU run-once stays disabled without permission, enablement, credentials or selected downloader', async () => {
  for (const entry of [{ config: { enabled: false } }, { config: { iyuu_enabled: false } }, { config: { iyuu_token: '' } }, { config: { iyuu_downloaders: [] } }, { admin: false }]) {
    const view = fixture('Config', { initialConfig: { ...iyuuConfig(), ...entry.config } }, { permissions: async () => ({ can_manage: entry.admin !== false }) })
    try {
      const button = await openIYUU(view)
      assert(button.props.disabled)
      await button.props.onClick()
      assert.deepEqual(view.writes, [])
    } finally { view.close() }
  }
})

test('IYUU run-once preserves unrelated drafts and leaves live configuration untouched', async () => {
  const stored = { ...iyuuConfig(), external_field: 'keep-live', rename_tv_format: 'live-template' }
  const view = fixture('Config', { initialConfig: iyuuConfig() }, {
    stored,
    post: path => path === 'reseed/run' ? { task_id: 'run-1', status: 'queued' } : undefined,
  })
  try {
    const button = await openIYUU(view)
    await view.all(node => node.type === 'VListItem' && view.text(node) === '命名补刀')[0].props.onClick()
    await settle()
    const field = view.all(node => node.props.label === '剧集命名')[0]
    field.props['onUpdate:modelValue']('unsaved-template')
    await settle()
    await view.all(node => node.type === 'VListItem' && view.text(node) === 'IYUU 辅种')[0].props.onClick()
    await settle()
    await button.props.onClick()
    await settle()
    assert.equal(view.writes.length, 1)
    assert.equal(view.writes[0].path, 'reseed/run')
    assert.deepEqual(view.writes[0].body, {})
    await view.all(node => node.type === 'VListItem' && view.text(node) === '命名补刀')[0].props.onClick()
    await settle()
    assert.equal(view.all(node => node.props.label === '剧集命名')[0].props.modelValue, 'unsaved-template')
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('IYUU draft credentials require explicit save before running', async () => {
  const view = fixture('Config', { initialConfig: iyuuConfig() }, {
    post: path => path === 'reseed/run' ? { task_id: 'run-1', status: 'queued' } : undefined,
  })
  try {
    const button = await openIYUU(view)
    view.all(node => node.props.label === 'IYUU Token')[0].props['onUpdate:modelValue']('unsaved-token')
    await settle()
    assert(button.props.disabled)
    await button.props.onClick()
    assert.deepEqual(view.writes, [])
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
    await settle()
    assert.equal(button.props.disabled, false)
    await button.props.onClick()
    await settle()
    assert.equal(view.writes.length, 2)
    assert.equal(view.writes[0].path, 'plugin/ScopedInstance')
    assert.equal(view.writes[0].body.iyuu_token, 'unsaved-token')
    assert.equal(view.writes[1].path, 'reseed/run')
    assert.deepEqual(view.writes[1].body, {})
  } finally { view.close() }
})

test('IYUU run-once checks live readiness and pending tasks before submitting', async () => {
  for (const options of [
    { stored: { ...iyuuConfig(), iyuu_enabled: false } },
    { stored: { ...iyuuConfig(), iyuu_downloaders: [] } },
    { stored: { ...iyuuConfig(), iyuu_onlyonce: true } },
    { stored: { ...iyuuConfig(), onlyonce: true } },
    { get: { 'reseed/status': async () => ({ status: 'running' }) } },
  ]) {
    const view = fixture('Config', { initialConfig: iyuuConfig() }, options)
    try {
      const button = await openIYUU(view)
      await button.props.onClick()
      await settle()
      assert.deepEqual(view.writes, [])
      assert.match(view.text(), /尚未启用|已有任务/)
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  }
})

test('IYUU run-once abandons the old instance before any write after a delayed config read', async () => {
  let finish
  const pending = new Promise(resolve => { finish = resolve })
  const view = fixture('Config', { initialConfig: iyuuConfig() }, { read: path => path === '' ? pending : undefined })
  try {
    const button = await openIYUU(view)
    const running = button.props.onClick()
    await settle()
    view.props.pluginId = 'OtherInstance'
    await settle()
    finish(iyuuConfig())
    await running
    await settle()
    assert.deepEqual(view.writes, [])
    assert(!view.text().includes('已请求运行一轮'))
    assert.deepEqual(view.errors, [])
  } finally { finish?.(iyuuConfig()); view.close() }
})

test('automatic deletion adds rules in the heading and previews inside the complete rule editor', async () => {
  const view = fixture('AutoDeletePane', { section: 'filter' })
  try {
    await settle()
    const heading = view.all(node => String(node.props.class || '').split(' ').includes('dm-form-section-heading'))[0]
    assert(heading)
    const buttons = view.all(node => node.type === 'VBtn', heading)
    assert.deepEqual(buttons.map(node => view.text(node)), ['添加规则'])
    assert(buttons.every(node => node.props.size === 'small' && node.props.variant === 'tonal'))
    buttons[0].props.onClick()
    await settle()
    const editor = view.all(node => node.type === 'VExpansionPanelText')[0]
    assert.equal(view.all(node => node.type === 'VBtn' && view.text(node) === '预览命中', editor).length, 1)
    assert.deepEqual(view.writes, [])
  } finally { view.close() }
})

const uploadFixture = options => fixture('UploadLimitPane', {
  form: { upload_limit_downloaders: ['QB'], upload_limit_site_rules: { 测试站: { limit_kib: 10 } } },
  activeMain: 'upload', activeSub: 'upload_filter', refreshOverview: async () => {},
}, { post: (_path, body) => ({ code: 0, rules: structuredClone(body.rules) }), ...options })

test('speed inputs and suggestions mutate the parent draft, preserve peers and follow replaced props', async () => {
  const draft = { speed_monitor_downloaders: ['QB', 'TR'], speed_monitor_mode: 'manual',
    speed_monitor_manual_speed_bps: { TR: 1048576 }, speed_monitor_floor_speed_bps: {},
    speed_monitor_min_samples: 1, speed_monitor_grace_minutes: 1, speed_monitor_tolerance: 1.1,
    speed_monitor_consecutive_abnormal_samples: 1, speed_monitor_interval_seconds: 10 }
  const view = fixture('SpeedMonitorPane', { form: draft, activeMain: 'monitor', activeSub: 'monitor_basic',
    refreshOverview: async () => {}, overview: { speed_monitor: { baselines: [
      { downloader_id: 'QB', threshold_suggestion: { ready: true, tolerance: 2, grace_minutes: 8 } },
    ] } } })
  try {
    await settle()
    const speed = () => view.all(node => node.props.label === '最低速度')[0]
    speed().props['onUpdate:modelValue'](2.5)
    await settle()
    assert.equal(view.props.form.speed_monitor_manual_speed_bps.QB, 2.5 * 1048576)
    assert.equal(view.props.form.speed_monitor_manual_speed_bps.TR, 1048576)
    speed().props['onUpdate:modelValue']('')
    await settle()
    assert.equal(Object.hasOwn(view.props.form.speed_monitor_manual_speed_bps, 'QB'), false)
    view.props.form.speed_monitor_mode = 'auto'
    await settle()
    view.all(node => node.props.label === '保护下限')[0].props['onUpdate:modelValue'](3)
    assert.equal(view.props.form.speed_monitor_floor_speed_bps.QB, 3 * 1048576)
    view.props.activeSub = 'monitor_filter'
    await settle()
    const labels = view.all(node => hasClass(node, 'dm-threshold-suggestion-label')).map(node => view.text(node))
    assert.deepEqual(labels, ['可信样本门槛', '启动宽限', '时长倍数', '连续异常次数', '扫描间隔'])
    view.all(node => node.type === 'VBtn' && view.text(node) === '采用建议')[0].props.onClick()
    assert.equal(view.props.form.speed_monitor_min_samples, 5)
    await settle()
    view.all(node => node.type === 'VBtn' && view.text(node) === '批量采用')[0].props.onClick()
    assert.equal(view.props.form.speed_monitor_grace_minutes, 8)
    assert.equal(view.props.form.speed_monitor_tolerance, 2)
    assert.equal(view.props.form.speed_monitor_consecutive_abnormal_samples, 2)
    assert.equal(view.props.form.speed_monitor_interval_seconds, 30)
    view.props.form = { ...draft, speed_monitor_min_samples: 2, speed_monitor_manual_speed_bps: {} }
    view.props.activeSub = 'monitor_basic'
    view.props.form.speed_monitor_mode = 'manual'
    await settle()
    speed().props['onUpdate:modelValue'](4)
    assert.equal(view.props.form.speed_monitor_manual_speed_bps.QB, 4 * 1048576)
    view.props.canManage = false
    await settle()
    speed().props['onUpdate:modelValue'](9)
    assert.equal(view.props.form.speed_monitor_manual_speed_bps.QB, 4 * 1048576)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('speed suggestions and manual speed reach the real parent save payload', async () => {
  const view = fixture('Config', { initialConfig: { speed_monitor_downloaders: ['QB'], speed_monitor_mode: 'manual', speed_monitor_min_samples: 1 } })
  try {
    await settle()
    view.all(node => node.type === 'VListItem' && view.text(node) === '速度监控')[0].props.onClick()
    await settle()
    view.all(node => node.props.label === '最低速度')[0].props['onUpdate:modelValue'](2)
    view.all(node => node.type === 'button' && view.text(node) === '条件筛选')[0].props.onClick()
    await settle()
    view.all(node => node.type === 'VBtn' && view.text(node) === '采用建议')[0].props.onClick()
    await settle()
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
    const saved = view.writes.find(item => item.path.startsWith('plugin/')).body
    assert.equal(saved.speed_monitor_min_samples, 5)
    assert.equal(saved.speed_monitor_manual_speed_bps.QB, 2 * 1048576)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('cleanup defaults to no removals and submits exactly checked downloader-tag associations', async () => {
  const groups = [
    { name: 'QB', task_count: 2, tags: [{ tag: '普通', kind: 'other', hashes: ['keep'] }, { tag: '疑似', kind: 'legacy_candidate', hashes: ['remove'] }] },
    { name: 'TR', task_count: 1, tags: [{ tag: '疑似', kind: 'other', hashes: ['other-downloader'] }] },
  ]
  const view = fixture('TagToolsPane', { form: {}, activeMain: 'tag', activeSub: 'tag_advanced', refreshOverview: async () => {} }, {
    post: path => path === 'tag_cleanup_scan' ? { code: 0, downloaders: groups, auto_removed: [], errors: [] } : { code: 0 },
  })
  try {
    await settle()
    view.all(node => node.props.label === '下载器')[0].props['onUpdate:modelValue'](['QB', 'TR'])
    await view.all(node => node.type === 'VBtn' && view.text(node) === '扫描并清理临时标签')[0].props.onClick()
    await settle()
    const boxes = () => view.all(node => node.type === 'VCheckboxBtn')
    assert.deepEqual(boxes().map(node => node.props.modelValue), [false, false, false])
    const preview = () => view.all(node => node.type === 'VBtn' && view.text(node) === '预览清理')[0]
    assert.equal(preview().props.disabled, true)
    view.all(node => node.type === 'VBtn' && view.text(node) === '全选待清理')[0].props.onClick()
    await settle()
    assert(boxes().every(node => node.props.modelValue === true))
    view.all(node => node.type === 'VBtn' && view.text(node) === '取消全选')[0].props.onClick()
    await settle()
    assert(boxes().every(node => node.props.modelValue === false))
    boxes()[1].props['onUpdate:modelValue'](true)
    await settle()
    preview().props.onClick()
    await settle()
    assert.equal(view.writes.filter(item => item.path === 'tag_cleanup_execute').length, 0)
    const dialog = view.all(node => node.type === 'VDialog' && node.props.modelValue)[0]
    assert(dialog)
    assert(view.text(dialog).includes('QB'))
    assert(!view.text(dialog).includes('普通') && !view.text(dialog).includes('TR'))
    await view.all(node => node.type === 'VBtn' && view.text(node) === '确认清理')[0].props.onClick()
    await settle()
    assert.deepEqual(view.writes.find(item => item.path === 'tag_cleanup_execute').body.removals,
      [{ downloader: 'QB', tag: '疑似', hashes: ['remove'] }])
    assert(boxes().every(node => node.props.modelValue === false))
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('UI 2.0 fields follow business order and singleton fields span full rows', async () => {
  const view = fixture('Config', { initialConfig: { upload_limit_downloaders: ['QB'] } }, { get: {
    downloaders: async () => [{ title: 'QB', value: 'QB', type: 'qbittorrent' }],
  } })
  const navigate = async (title, sub) => {
    view.all(node => node.type === 'VListItem' && view.text(node) === title)[0].props.onClick()
    await settle()
    if (sub) view.all(node => node.type === 'button' && view.text(node) === sub)[0].props.onClick()
    await settle()
  }
  const fields = () => view.all(node => view.visible(node) && ['VSwitch', 'VTextField', 'VSelect', 'VTextarea', 'VCronField'].includes(node.type)).map(view.label).filter(label => label !== '启用插件')
  const fullRow = label => assert.match(view.all(node => node.props.label === label && view.visible(node))[0].parent.parent.props.class, /dm-form-grid--one/)
  try {
    await settle()
    await navigate('转移做种', '条件筛选')
    assert.deepEqual(fields(), ['转移无标签种子', '包含标签', '排除标签', '包含分类', '排除目录'])
    fullRow('包含分类')
    await navigate('转移做种', '高级选项')
    assert.deepEqual(fields(), ['启用转移做种兜底服务', '兜底间隔', '源种子文件路径', '保留原分类', '保留原标签', '添加标签', '删除源种子', '删除重复种子'])
    fullRow('源种子文件路径')
    assert.equal(view.all(node => hasClass(node, 'dm-switch-group') && view.visible(node)).length, 3)
    await navigate('IYUU 辅种')
    assert.deepEqual(fields(), ['启用 IYUU 辅种', '发送结果通知', 'IYUU Token', '辅种下载器', '主辅分离下载器', '执行周期', 'Transmission 种子目录'])
    await navigate('IYUU 辅种', '条件筛选')
    assert.deepEqual(fields(), ['IYUU 匹配站点', '排除标签', '最小体积', '排除目录'])
    await navigate('IYUU 辅种', '高级选项')
    assert.deepEqual(fields(), ['每轮最多新增任务', '自动重试', '第1次失败', '第2次失败', '第3次失败', '第4次失败', '复用分类 · qBittorrent', '辅种后增加分类', '辅种后增加标签', '清除失败记录', '清除全部缓存'])
    await navigate('做种校验')
    assert.deepEqual(fields(), ['启用自动开始做种', '跳过校验 · qBittorrent', '检查间隔', '最大等待'])
    assert.equal(view.all(node => hasClass(node, 'dm-subtab')).length, 0)
    await navigate('同步删除')
    const topSwitches = ['启用同步删除', '发送结果通知', '启用 MV 联动']
    const actionSwitches = ['删除网盘文件', '删除下载源文件', '移除源种、转种和辅种', '清理整理记录']
    assert.deepEqual(fields(), [...topSwitches, 'Emby 服务器', ...actionSwitches])
    const syncBasic = view.all(node => node.props['data-config-section'] === 'basic' && view.visible(node))[0]
    const switchGroups = view.all(node => hasClass(node, 'dm-switch-group'), syncBasic)
    assert.deepEqual(switchGroups.map(group => view.all(node => node.type === 'VSwitch', group).map(view.label)), [topSwitches, actionSwitches])
    assert.deepEqual(view.all(node => hasClass(node, 'dm-form-section-heading'), syncBasic).map(view.text), ['基础设置', '删除对象与动作'])
    assert.equal(view.all(node => node.type === 'VBtn', syncBasic).length, 0)
    fullRow('Emby 服务器')
    const mv = view.all(node => node.type === 'VSwitch' && view.label(node) === '启用 MV 联动', syncBasic)[0]
    mv.props['onUpdate:modelValue'](true)
    await settle()
    assert.deepEqual(fields(), [...topSwitches, 'Emby 服务器', 'MV 地址', 'MV API Key', ...actionSwitches.slice(1)])
    const key = view.all(node => node.props.label === 'MV API Key' && view.visible(node))[0]
    assert.equal(key.props.type, 'password')
    assert.match(key.parent.parent.props.class, /dm-form-grid--three/)
    mv.props['onUpdate:modelValue'](false)
    await settle()
    assert.deepEqual(fields(), [...topSwitches, 'Emby 服务器', ...actionSwitches])
    assert.deepEqual(view.all(node => hasClass(node, 'dm-subtab')).map(view.text), ['基础设置', '路径映射'])
    await navigate('上传限速')
    assert.deepEqual(fields(), ['启用上传限速', '限速下载器', '总上限', '新种宽限'])
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('complete rule editor pairs limits and keeps scope before non-expanding confirmation', async () => {
  const view = fixture('AutoDeletePane', { section: 'filter' }, { settings: { ...defaults(), rules: [
    { id: 'complete', name: '完整规则', enabled: true, mode: 'debug', action: 'torrent', consecutive: 2, downloaders: [], ignore_case: true, conditions: {} },
  ] } })
  try {
    await settle()
    const editor = view.all(node => node.type === 'VExpansionPanelText')[0]
    const inputs = view.all(node => ['VSwitch', 'VSelect', 'VTextField'].includes(node.type), editor)
    assert.deepEqual(inputs.map(view.label), ['启用规则', '忽略大小写', '规则名称', '作用下载器',
      '种子名称包含正则', '种子名称排除正则', '保存路径包含正则', '保存路径排除正则',
      'Tracker 包含正则', 'Tracker 排除正则', '标签包含正则', '标签排除正则', 'Tracker 状态/报错正则', '分类正则',
      '最小分享率', '最大分享率', '最小体积', '最大体积', '最少做种', '最少添加', '最大上传', '连续采样', '删除动作'])
    const rows = label => inputs.find(node => view.label(node) === label).parent.parent
    for (const [left, right] of [['最小分享率', '最大分享率'], ['最小体积', '最大体积'], ['最少做种', '最少添加']]) assert.equal(rows(left), rows(right))
    assert.notEqual(rows('Tracker 状态/报错正则'), rows('分类正则'))
    assert.match(rows('最大上传').props.class, /dm-form-grid--single-number/)
    view.props.section = 'advanced'
    await settle()
    assert.equal(view.all(node => node.type === 'VExpansionPanel').length, 0)
    const headings = view.all(node => hasClass(node, 'dm-section-title')).map(view.text)
    assert.deepEqual(headings, ['执行限额与采样', '删除数据范围', '调试证据与正式确认', '记录保留'])
    assert.equal(view.all(node => node.type === 'VBtn' && view.text(node) === '正式启用').length, 1)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('instant site policy exposes pending and failure next to its title even when the alert closes', async () => {
  const view = uploadFixture({ post: () => ({ code: 1, msg: '测试同步失败' }) })
  try {
    await settle()
    assert(view.text().includes('修改即时生效'))
    const input = view.all(node => node.props.label === '合计上限')[0]
    input.props['onUpdate:modelValue'](15)
    await settle()
    assert(view.text().includes('策略待同步'))
    input.props.onBlur()
    await settle()
    const status = view.all(node => node.props.role === 'status')[0]
    assert.match(view.text(status), /同步失败.*测试同步失败/)
    view.all(node => node.type === 'VAlert' && Object.hasOwn(node.props, 'closable'))[0].props['onClick:close']()
    await settle()
    assert.match(view.text(status), /同步失败/)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('parent save flushes the actual site editor before reading the live configuration', async () => {
  const operations = []
  const stored = { enabled: true, upload_limit_site_rules: { 测试站: { limit_kib: 10 } }, upload_limit_downloaders: ['QB'] }
  const view = fixture('Config', { initialConfig: structuredClone(stored) }, {
    read: path => { if (path === '') { operations.push('read'); return structuredClone(stored) } },
    post: (path, body) => {
      operations.push(path)
      stored.upload_limit_site_rules = structuredClone(body.rules)
      return { code: 0, rules: body.rules }
    },
  })
  try {
    await settle()
    view.all(node => node.type === 'VListItem' && view.text(node) === '上传限速')[0].props.onClick()
    await settle()
    view.all(node => node.type === 'button' && view.text(node) === '站点策略')[0].props.onClick()
    await settle()
    view.all(node => node.props.label === '合计上限')[0].props['onUpdate:modelValue'](1234)
    operations.length = 0
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置')[0].props.onClick()
    await settle()
    assert.equal(operations[0], 'upload_limit_site_rules_update')
    assert(operations.indexOf('read') > 0)
    assert.equal(stored.upload_limit_site_rules.测试站.limit_kib, 1234)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('details switch and App back wait for the same pending site policy save', async () => {
  for (const transition of ['details', 'app-back']) {
    const operations = []
    const stored = { enabled: true, upload_limit_enabled: true, upload_limit_downloaders: ['QB'],
      upload_limit_site_rules: { 测试站: { limit_kib: 10 } } }
    const view = fixture('Config', { hostSdk: transition === 'app-back' ? {} : null, initialConfig: structuredClone(stored) }, {
      hydrate: transition === 'app-back',
      get: { '': async () => structuredClone(stored) },
      post: (path, body) => {
        operations.push(path)
        if (path === 'upload_limit_site_rules_update') stored.upload_limit_site_rules = structuredClone(body.rules)
        return { code: 0, rules: body.rules }
      },
    })
    try {
      await settle()
      view.all(node => node.type === 'VListItem' && view.text(node) === '上传限速')[0].props.onClick()
      await settle()
      view.all(node => node.type === 'button' && view.text(node) === '站点策略')[0].props.onClick()
      await settle()
      view.all(node => node.props.label === '合计上限')[0].props['onUpdate:modelValue'](2345)
      operations.length = 0
      if (transition === 'details') {
        await view.all(node => node.type === 'VBtn' && node.props['aria-label'] === '查看详情')[0].props.onClick()
        assert.equal(view.events.at(-1), 'switch')
      } else {
        const result = view.back()
        assert.equal(typeof result?.then, 'function')
        assert.equal(await result, false)
      }
      assert.deepEqual(operations, ['upload_limit_site_rules_update'])
      assert.equal(stored.upload_limit_site_rules.测试站.limit_kib, 2345)
      assert.deepEqual(view.errors, [])
    } finally { view.close() }
  }
})

test('immediate upload allocation refuses an unsaved configuration draft', async () => {
  const stored = { enabled: true, upload_limit_enabled: true, upload_limit_downloaders: ['QB'], upload_limit_grace_minutes: 30 }
  const view = fixture('Config', { initialConfig: structuredClone(stored) }, {
    overview: { cards: {}, modules: [], upload_limit: { enabled: true } },
    get: { downloaders: async () => [{ title: 'qBittorrent', value: 'QB', type: 'qbittorrent' }] },
    post: async path => { return path === 'upload_limit_reallocate' ? { code: 0, msg: '重新分配完成' } : { code: 0 } },
  })
  try {
    await settle()
    view.all(node => node.type === 'VListItem' && view.text(node) === '上传限速')[0].props.onClick()
    await settle()
    view.all(node => node.props.label === '新种宽限' && view.visible(node))[0].props['onUpdate:modelValue'](60)
    await settle()
    view.all(node => node.type === 'button' && view.text(node) === '运行状态' && view.visible(node))[0].props.onClick()
    await settle()
    const allocation = () => view.all(node => node.type === 'VBtn' && view.text(node) === '立即分配' && view.visible(node))[0]
    assert.equal(allocation().props.disabled, false)
    await allocation().props.onClick()
    await settle()
    assert.equal(view.writes.some(item => item.path === 'upload_limit_reallocate'), false)
    assert(view.text().includes('未保存修改'))
    await view.all(node => node.type === 'VBtn' && view.text(node) === '保存配置' && view.visible(node))[0].props.onClick()
    await settle()
    await allocation().props.onClick()
    await settle()
    assert.equal(view.writes.filter(item => item.path === 'upload_limit_reallocate').length, 1)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('unmount and permission revocation cannot submit a pending site update', async () => {
  for (const reason of ['unmount', 'permission']) {
    const view = uploadFixture()
    let closed = false
    try {
      await settle()
      view.all(node => node.props.label === '合计上限')[0].props['onUpdate:modelValue'](30)
      if (reason === 'unmount') { view.close(); closed = true }
      else view.props.canManage = false
      await settle()
      await new Promise(resolve => setTimeout(resolve, 500))
      assert.deepEqual(view.writes, [], reason)
    } finally { if (!closed) view.close() }
  }
})

test('site cap typing debounces one snapshot and blur flushes subsequent edits', async () => {
  const view = uploadFixture()
  try {
    await settle()
    const input = view.all(node => node.props.label === '合计上限')[0]
    for (const value of [1, 12, 123, 1234]) input.props['onUpdate:modelValue'](value)
    assert.equal(view.writes.length, 0)
    await new Promise(resolve => setTimeout(resolve, 500))
    await settle()
    assert.deepEqual(view.writes, [{ path: 'upload_limit_site_rules_update', body: { rules: { 测试站: { limit_kib: 1234 } } } }])
    input.props['onUpdate:modelValue'](4321)
    input.props.onBlur()
    await settle()
    assert.equal(view.writes.length, 2)
    assert.equal(view.writes[1].body.rules.测试站.limit_kib, 4321)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('site saving keeps serial order and a stale reply cannot overwrite newer typing', async () => {
  let finish
  const pending = new Promise(resolve => { finish = resolve })
  const view = uploadFixture({ post: (_path, body) => view.writes.length === 1 ? pending : { code: 0, rules: body.rules } })
  try {
    await settle()
    const input = view.all(node => node.props.label === '合计上限')[0]
    input.props['onUpdate:modelValue'](20)
    input.props.onBlur()
    await settle()
    input.props['onUpdate:modelValue'](30)
    input.props.onBlur()
    await settle()
    assert.equal(view.writes.length, 1)
    finish({ code: 0, rules: { 测试站: { limit_kib: 20 } } })
    await settle()
    assert.equal(view.props.form.upload_limit_site_rules.测试站.limit_kib, 30)
    assert.equal(view.writes.length, 2)
    input.props['onUpdate:modelValue'](40)
    view.props.draftRevision = 1
    await settle()
    await new Promise(resolve => setTimeout(resolve, 500))
    assert.equal(view.writes.length, 2)
    assert.deepEqual(view.errors, [])
  } finally { finish?.({ code: 0 }); view.close() }
})

test('site clear confirmation supports Back and restores the draft on failure', async () => {
  let fail = true
  const view = uploadFixture({ post: (_path, body) => fail ? { code: 1, msg: '测试拒绝' } : { code: 0, rules: body.rules } })
  try {
    await settle()
    const open = async () => { view.all(node => node.type === 'VBtn' && view.text(node) === '清空策略')[0].props.onClick(); await settle() }
    await open()
    assert.equal(view.writes.length, 0)
    assert(view.text().includes('清空 1 条站点策略'))
    assert.equal(view.back(), true)
    await settle()
    await open()
    await view.all(node => node.type === 'VBtn' && view.text(node) === '确认清空')[0].props.onClick()
    assert.equal(view.props.form.upload_limit_site_rules.测试站.limit_kib, 10)
    fail = false
    await view.all(node => node.type === 'VBtn' && view.text(node) === '确认清空')[0].props.onClick()
    await settle()
    assert.deepEqual(view.props.form.upload_limit_site_rules, {})
    assert.equal(view.all(node => node.type === 'VDialog' && node.props.modelValue).length, 0)
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})

test('configuration shortcuts honor host switching and zero pending deletion opens all records', async () => {
  const settings = requireFrontend('./src/components/transferSettings.js')
  const view = fixture('Page', {}, { modules: [{ key: 'sync_delete', pending: 0 }], jobs: [{ ...unstartedJob(), state: 'succeeded' }] })
  try {
    await settle()
    for (const [title, module] of [['转移做种', 'transfer'], ['做种校验', 'seed'], ['站点标签', 'tag']]) {
      view.all(node => node.props['aria-label'] === '查看' + title)[0].props.onClick()
      assert.equal(settings.takeModuleSettingsRequest('ScopedInstance'), module)
    }
    view.props.show_switch = false
    await settle()
    for (const title of ['转移做种', '做种校验', '站点标签']) assert.equal(view.all(node => node.props['aria-label'] === '查看' + title).length, 0)
    view.all(node => node.props['aria-label'] === '查看同步删除')[0].props.onClick()
    await settle()
    assert(view.reads.some(path => path.startsWith('sync_delete/history') && path.includes('pending_only=false')))
    assert.deepEqual(view.writes, [])
  } finally { settings.takeModuleSettingsRequest('ScopedInstance'); view.close() }
})

test('summary opens one dialog and empty or denied panels hide column headings', async () => {
  const row = fixture('HistoryRow', { name: '整行任务', status: '失败' })
  try {
    row.all(node => node.props.class === 'dm-history-summary')[0].props.onClick()
    await settle()
    assert.equal(row.all(node => node.type === 'VDialog' && node.props.modelValue).length, 1)
    assert.equal(row.back(), true)
    assert.deepEqual(row.writes, [])
  } finally { row.close() }
  for (const [total, canView, expected] of [[0, true, 0], [1, false, 0], [1, true, 1]]) {
    const panel = fixture('HistoryPanel', { pagination: { total, page: 1, loading: false }, canView, label: '空态' })
    try { assert.equal(panel.all(node => node.props.class === 'dm-history-headrow').length, expected) } finally { panel.close() }
  }
})

test('reseed metric chips toggle their backend filter and accessible active feedback', async () => {
  const task = { task_id: 'metric-round', status: 'completed' }
  const view = fixture('ReseedTask', {}, { get: {
    'reseed/history': () => ({ items: [task] }),
    'reseed/results': () => ({ task_id: task.task_id, task, total: 0, counts: { failed: 2 }, items: [] }),
  } })
  try {
    await settle()
    view.all(node => node.type === 'VChip' && view.text(node).startsWith('添加成功'))[0].props.onClick()
    await settle()
    const chip = () => view.all(node => node.type === 'VChip' && view.text(node).startsWith('添加失败'))[0]
    chip().props.onClick()
    await settle()
    assert.equal(chip().props['aria-pressed'], true)
    assert.equal(chip().props.variant, 'tonal')
    assert.equal(chip().props.color, 'primary')
    chip().props.onClick()
    await settle()
    assert.equal(chip().props['aria-pressed'], false)
    assert.equal(chip().props.variant, 'text')
    assert.deepEqual(view.errors, [])
  } finally { view.close() }
})
