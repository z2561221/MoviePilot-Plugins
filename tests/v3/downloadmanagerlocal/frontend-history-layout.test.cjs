const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { createRequire } = require('node:module')
const { resolve } = require('node:path')
const frontend = resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const requireFrontend = createRequire(resolve(frontend, 'package.json'))
const compiler = requireFrontend('vue/compiler-sfc')
const { effectScope } = requireFrontend('vue')
const { historyPageCount, useHistoryPagination, calculateHistoryPageSize } = requireFrontend('./src/components/historyPagination.js')
const { formatHistoryTime } = requireFrontend('./src/components/historyTime.js')

function styleRules(source, filename) {
  const compiled = compiler.compileStyle({ source, filename, id: 'history-test' })
  assert.deepEqual(compiled.errors, [])
  const rules = []
  compiled.rawResult.root.walkRules(rule => {
    rules.push({ selector: rule.selector, parent: rule.parent, values: Object.fromEntries(rule.nodes.map(node => [node.prop, node.value])) })
  })
  return rules
}

const layoutRules = styleRules(readFileSync(resolve(frontend, 'src/components/history-layout.css'), 'utf8'), 'history-layout.css')

test('history summaries match the sample density and keep the full record in expandable details', () => {
  const rules = layoutRules
  const shared = rules.find(rule => rule.selector === '.dm-history-headrow, .dm-history-summary').values
  const summary = rules.find(rule => rule.selector === '.dm-history-summary' && rule.parent.type === 'root').values
  assert.equal(shared.display, 'grid')
  assert.equal(shared['column-gap'], '12px')
  assert.equal(shared.padding, '9px 10px')
  assert.equal(rules.find(rule => rule.selector === '.dm-history-row').values.height, '58px')
  assert.equal(summary.height, '100%')
  const narrow = rules.find(rule => rule.selector === '.dm-history-summary' && rule.parent.name === 'container').values
  assert(narrow['grid-template-columns'].includes('minmax(0, 1fr)'))
  assert.equal(narrow.height, '100%')
  const mobileRow = rules.find(rule => rule.selector === '.dm-history-row' && rule.parent.name === 'container').values
  assert.equal(mobileRow.height, 'auto')
  assert.equal(mobileRow['min-height'], '73px')
  assert.equal(rules.some(rule => rule.selector === '.dm-history-panel .dm-history-summary'), false)
  const name = rules.find(rule => rule.selector === '.dm-history-name, .dm-history-caption-line').values
  assert.equal(name['white-space'], 'nowrap')
  assert.equal(name['text-overflow'], 'ellipsis')
  assert.equal(name['font-size'], '12.5px')
  assert.equal(name['font-weight'], '500')
  assert.equal(name.overflow, 'hidden')
  const details = rules.find(rule => rule.selector === '.dm-history-expanded').values
  assert.equal(details.height, undefined)
  assert.equal(details.padding, '14px 18px')
  assert.equal(details['overflow-wrap'], 'anywhere')
  const row = readFileSync(resolve(frontend, 'src/components/HistoryRow.vue'), 'utf8')
  assert.match(row, /<strong>\{\{ name \|\| '—' \}\}<\/strong>/)
  assert.match(row, /timeText\.split\(' '\)/)
})

test('history scrolling stays available without a track and the review dialog gives the list the available space', () => {
  const scroll = layoutRules.find(rule => rule.selector === '.dm-history-scroll').values
  assert.equal(scroll['overflow-y'], 'hidden')
  const mobile = layoutRules.find(rule => rule.selector === '.dm-history-scroll' && rule.parent.name === 'container')
  assert.equal(mobile.parent.params, 'dm-history (max-width: 760px)')
  assert.equal(mobile.values['overflow-y'], 'auto')
  assert.equal(scroll['scrollbar-width'], 'none')
  assert.equal(layoutRules.find(rule => rule.selector === '.dm-history-scroll::-webkit-scrollbar').values.display, 'none')
  assert.equal(layoutRules.find(rule => rule.selector === '.dm-history-pagination').values.flex, '0 0 auto')

  const config = readFileSync(resolve(frontend, 'src/components/Config.vue'), 'utf8')
  const { descriptor } = compiler.parse(config, { filename: 'Config.vue' })
  assert.equal(descriptor.styles.length, 0)
  const content = styleRules(readFileSync(resolve(frontend, 'src/components/ui-standard-2.css'), 'utf8'), 'ui-standard-2.css').find(rule => rule.selector === '.dm-ui .dm-review-dialog.dm-review-dialog .dm-review-content.dm-review-content').values
  assert.equal(content.display, 'flex')
  assert.equal(content['flex-direction'], 'column')
  assert.equal(content['min-height'], '0')
  assert.equal(content.overflow, 'hidden')
})

test('fixed tools and summary reserve space above outlined floating filter labels', () => {
  const fieldRules = styleRules(readFileSync(requireFrontend.resolve('vuetify/lib/components/VField/VField.css'), 'utf8'), 'VField.css')
  const floating = fieldRules.find(rule => rule.selector === '.v-label.v-field-label--floating').values
  const outlined = fieldRules.find(rule => rule.selector === '.v-field--variant-outlined .v-label.v-field-label--floating').values
  assert.equal(outlined.transform, 'translateY(-50%)')
  assert.equal(floating['--v-field-label-scale'], '0.75em')

  for (const selector of ['.dm-history-tools', '.dm-history-summary-area']) {
    const fixed = layoutRules.find(rule => rule.selector === selector).values
    const top = fixed['padding-block'].split(' ')[0]
    assert.match(top, /^\d*\.?\d+rem$/)
    assert(Number.parseFloat(top) >= Number.parseFloat(floating['--v-field-label-scale']))
    assert.equal(fixed.overflow, 'visible')
    assert.equal(fixed.flex, '0 0 auto')
  }
  const scroll = layoutRules.find(rule => rule.selector === '.dm-history-scroll').values
  assert.equal(scroll['padding-block'], '0')
  assert.equal(scroll['overflow-y'], 'hidden')
  assert.equal(layoutRules.find(rule => rule.selector === '.dm-history-scroll' && rule.parent.name === 'container').values['padding-block'], '0 8px')
})

test('desktop reseed filters fit the complete date and all four controls before wrapping', () => {
  const file = 'ReseedTask.vue'
  const { descriptor } = compiler.parse(readFileSync(resolve(frontend, 'src/components', file), 'utf8'))
  const grid = styleRules(descriptor.styles[0].content, file).filter(rule => rule.selector === '.dm-ui .dm-reseed-filters')
  const desktop = grid.find(rule => rule.parent.type === 'root').values
  const compact = grid.find(rule => rule.parent.name === 'container')
  const widths = [...desktop['grid-template-columns'].matchAll(/([0-9]+)px/g)].map(match => Number(match[1]))
  assert.equal(widths.length, 4)
  // Vuetify: calendar and arrow, outer and input padding, arrow and selection margins.
  const chrome = 2 * 24 + 2 * 12 + 2 * 6 + 4 + 2
  const date = formatHistoryTime('2026-12-23 04:59:00').split(' ')[0]
  assert(widths[0] - chrome >= date.length * 11, 'reserve room for a bold YYYY-MM-DD at 16px')
  const minimum = widths.reduce((sum, width) => sum + width) + 3 * parseFloat(desktop.gap)
  assert(minimum <= Number(compact.parent.params.match(/max-width: ([0-9]+)px/)[1]))
  assert.equal(compact.values['grid-template-columns'], 'repeat(2, minmax(0, 1fr))')
})

test('history dates stay zero-padded in Shanghai and action tracks retain stable widths', () => {
  assert.equal(formatHistoryTime('2026-01-02T00:03:04Z'), '2026-01-02 08:03:04')
  assert.equal(formatHistoryTime(Date.parse('2026-01-02T00:03:04Z') / 1000), '2026-01-02 08:03:04')
  assert.equal(formatHistoryTime('2026-01-02 08:03:04'), '2026-01-02 08:03:04')
  assert.equal(formatHistoryTime(null), '—')
  assert.equal(layoutRules.find(rule => rule.selector === '.dm-history-toggle.v-btn').values['min-width'], '4em')
  assert.equal(layoutRules.find(rule => rule.selector === '.dm-history-scroll:focus:not(:focus-visible)').values.outline, 'none')
  assert(layoutRules.find(rule => rule.selector === '.dm-history-scroll:focus-visible').values.outline.includes('primary'))
})

test('history status tracks fit long labels and align their right edge at every breakpoint', () => {
  const panel = layoutRules.find(rule => rule.selector === '.dm-history-panel').values
  const shared = layoutRules.find(rule => rule.selector === '.dm-history-headrow, .dm-history-summary').values
  const summaries = layoutRules.filter(rule => rule.selector === '.dm-history-summary')
  assert.deepEqual(summaries.map(rule => rule.parent.params), [undefined, 'dm-history (max-width: 32rem)'])
  assert.equal(shared['grid-template-columns'], 'var(--dm-history-columns)')
  assert.equal(panel['--dm-history-columns'], '133px minmax(0, 1fr) var(--dm-history-status-track) 4em')
  assert.match(summaries[1].values['grid-template-columns'], /var\(--dm-history-status-track\) 4em$/)
  assert.equal(summaries[1].values['grid-template-areas'], '"name name name" "time status action"')
  assert.equal(summaries[1].values.height, '100%')
  const headrow = layoutRules.find(rule => rule.selector === '.dm-history-headrow' && rule.parent.name === 'container')
  assert.equal(headrow.parent.params, summaries[1].parent.params)
  assert.equal(headrow.values.display, 'none')
  const width = Number.parseFloat(panel['--dm-history-status-track']) * 16
  for (const text of ['媒体识别失败', '未归类异常', '已删除种子及数据', '原始发布名无可信候选', '原始名候选置信度过低']) {
    assert(width >= [...text].length * 12 + 24, text)
  }
  const status = layoutRules.find(rule => rule.selector === '.dm-history-status.v-chip').values
  const content = layoutRules.find(rule => rule.selector === '.dm-history-status .v-chip__content').values
  assert.equal(status['grid-area'], 'status')
  assert.equal(status['justify-self'], 'end')
  assert.equal(status.width, 'max-content')
  assert.equal(status['max-width'], 'none')
  assert.equal(status['justify-content'], 'center')
  for (const part of [status, content]) {
    assert.equal(part['white-space'], 'nowrap')
    assert.equal(part.overflow, 'visible')
    assert.equal(part['text-overflow'], undefined)
  }
})

test('paginator keeps the last confirmed page on failure and corrects a shrinking last page', async () => {
  const scope = effectScope()
  const history = scope.run(useHistoryPagination)
  const requested = []
  try {
    assert.deepEqual([0, 1, 15, 16].map(total => historyPageCount(total)), [1, 1, 1, 2])
    await history.load(async () => ({ total: 31, items: ['first'] }))
    const initialScroll = history.state.scrollRevision
    let fail = true
    await history.load(async page => {
      requested.push(page)
      if (fail) throw new Error('加载出错')
      return { total: 30, items: page === 2 ? ['last'] : [] }
    }, { page: 3, scroll: true })
    assert.equal(history.state.page, 1)
    assert.equal(history.state.data.items[0], 'first')
    assert.equal(history.state.error, '加载出错')
    assert.equal(history.state.scrollRevision, initialScroll)
    fail = false
    await history.retry()
    assert.deepEqual(requested, [3, 3, 2])
    assert.equal(history.state.page, 2)
    assert.equal(history.state.data.items[0], 'last')
    const committedScroll = history.state.scrollRevision
    await history.load(async page => ({ total: 30, items: [page] }))
    assert.equal(history.state.page, 2)
    assert.equal(history.state.scrollRevision, committedScroll)
  } finally { scope.stop() }
})

test('latest page wins even when the old request ignores cancellation', async () => {
  const scope = effectScope()
  const history = scope.run(useHistoryPagination)
  try {
    let finishOld
    let oldSignal
    const older = history.load((_, signal) => {
      oldSignal = signal
      return new Promise(resolve => { finishOld = resolve })
    }, { page: 2 })
    await history.load(async () => ({ total: 45, items: ['new'] }), { page: 3 })
    assert.equal(oldSignal.aborted, true)
    finishOld({ total: 45, items: ['old'] })
    await older
    assert.equal(history.state.page, 3)
    assert.equal(history.state.data.items[0], 'new')
    history.reset()
    assert.equal(history.state.page, 1)
    assert.equal(history.state.data, null)
  } finally { scope.stop() }
})

test('desktop history avoids scroll by adjusting page_size', async () => {
  const scope = effectScope()
  const history = scope.run(useHistoryPagination)
  const requests = []
  const body = { clientHeight: 464 }
  try {
    await history.load(async (page, _signal, pageSize) => {
      requests.push({ page, page_size: pageSize })
      return { total: 100, items: Array.from({ length: pageSize }, (_, index) => index) }
    })
    await history.changePageSize(calculateHistoryPageSize(body.clientHeight))
    assert.deepEqual(requests.at(-1), { page: 1, page_size: 8 })
    assert.equal(history.state.pageSize, 8)
    assert.equal(historyPageCount(history.state.total, history.state.pageSize), 13)
    body.clientHeight = 290
    await history.changePageSize(calculateHistoryPageSize(body.clientHeight))
    assert.deepEqual(requests.at(-1), { page: 1, page_size: 5 })
    assert.equal(history.state.data.items.length, 5)
    assert.equal(history.state.pageSize, 5)
    assert.deepEqual([0, 57, 58, 116, 464, 10000].map(calculateHistoryPageSize), [1, 1, 1, 2, 8, 50])
  } finally { scope.stop() }
})

test('configuration keeps three columns at desktop container widths and only scrolls when space is insufficient', () => {
  const rules = styleRules(readFileSync(resolve(frontend, 'src/components/ui-standard-2.css'), 'utf8'), 'ui-standard-2.css')
  const applies = (rule, width, height) => {
    for (let parent = rule.parent; parent?.type !== 'root'; parent = parent.parent) {
      if (parent.name === 'media' || parent.name === 'container') {
        if (!parent.params.split(',').some(query => [...query.matchAll(/\((min|max)-(width|height):\s*(\d+)px\)/g)].every(([, bound, dimension, limit]) => {
          const actual = dimension === 'width' ? width : height
          return bound === 'max' ? actual <= Number(limit) : actual >= Number(limit)
        }))) return false
      }
    }
    return true
  }
  const valueAt = (selector, property, width, height) => {
    let result, priority = 0
    for (const rule of rules) {
      if (!applies(rule, width, height)) continue
      for (const target of rule.selector.split(/,\s*/)) {
        if (target !== selector && !target.endsWith(' ' + selector)) continue
        const specificity = (target.match(/\.[\w-]+/g) || []).length
        if (rule.values[property] && specificity >= priority) {
          priority = specificity
          result = rule.values[property]
        }
      }
    }
    return result
  }
  for (const width of [761, 800, 960, 1216]) {
    assert.equal(valueAt('.dm-module-grid', 'grid-template-columns', width, 900), 'repeat(3, minmax(0, 1fr))')
    assert.equal(valueAt('.dm-window--overview', 'overflow-y', width, 900), 'hidden')
  }
  assert.equal(valueAt('.dm-module-grid', 'grid-template-columns', 760, 900), 'minmax(0, 1fr)')
  assert.equal(valueAt('.dm-window--overview', 'overflow-y', 760, 900), 'auto')
  assert.equal(valueAt('.dm-window--overview', 'overflow-y', 1216, 800), 'auto')
  assert.equal(valueAt('.dm-window--overview', 'scrollbar-width', 760, 900), 'none')
  assert.equal(rules.find(rule => rule.selector === '.dm-ui .dm-window--overview::-webkit-scrollbar').values.display, 'none')
})

test('error bar height changes cannot replace a failed page or restart requests during retry', async () => {
  const scope = effectScope()
  const history = scope.run(useHistoryPagination)
  const requests = []
  let resume
  try {
    await history.load(async () => ({ total: 100, items: ['saved'] }), { page: 2, pageSize: 8 })
    const read = async (page, signal, size) => {
      requests.push([page, size])
      if (requests.length === 1) throw new Error('读取失败')
      if (requests.length === 2) await new Promise(resolve => { resume = resolve })
      assert.equal(signal.aborted, false)
      return { total: 100, items: ['new'] }
    }
    await history.load(read, { page: 3, scroll: true })
    history.changePageSize(7)
    assert.deepEqual(requests, [[3, 8]])
    assert.equal(history.state.page, 2)
    const retry = history.retry()
    history.changePageSize(7)
    history.changePageSize(8)
    resume()
    await retry
    assert.deepEqual(requests, [[3, 8], [3, 8]])
    assert.equal(history.state.page, 3)
    assert.equal(history.state.error, '')
  } finally { scope.stop() }
})

test('failed adaptive resize retains the confirmed page size and retries the intended new capacity', async () => {
  const scope = effectScope()
  const history = scope.run(useHistoryPagination)
  const requests = []
  let fail = false
  try {
    await history.load(async (page, _signal, pageSize) => {
      requests.push({ page, pageSize })
      if (fail) throw new Error('新尺寸读取失败')
      return { total: 100, items: ['confirmed', pageSize] }
    })
    const confirmed = history.state.data
    fail = true
    await history.changePageSize(8)
    assert.equal(history.state.data, confirmed)
    assert.equal(history.state.pageSize, 15)
    assert.equal(history.state.error, '新尺寸读取失败')
    fail = false
    await history.retry()
    assert.deepEqual(requests.at(-1), { page: 1, pageSize: 8 })
    assert.equal(history.state.pageSize, 8)
    assert.equal(history.state.error, '')
  } finally { scope.stop() }
})
