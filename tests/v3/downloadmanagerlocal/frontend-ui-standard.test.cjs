const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync, readdirSync, existsSync } = require('node:fs')
const { createRequire } = require('node:module')
const { resolve, join } = require('node:path')

const frontend = resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const requireFrontend = createRequire(resolve(frontend, 'package.json'))
const compiler = requireFrontend('vue/compiler-sfc')
const source = name => readFileSync(resolve(frontend, 'src/components', name), 'utf8')
const stylesheet = source('ui-standard-2.css')
const compiled = compiler.compileStyle({ source: stylesheet, filename: 'ui-standard-2.css', id: 'ui-standard' })
const rules = []
compiled.rawResult.root.walkRules(rule => rules.push(rule))

test('UI 2.0 only inherits host theme variables and leaves overlays to Vuetify', () => {
  assert.deepEqual(compiled.errors, [])
  assert.equal(existsSync(resolve(frontend, 'src/uiTheme.js')), false)
  assert.equal(existsSync(resolve(frontend, 'src/components/ThemeControl.vue')), false)
  for (const file of ['Config.vue', 'Page.vue', 'AutoDeletePane.vue', 'SyncDeletePane.vue', 'UploadLimitPane.vue', 'SpeedMonitorPane.vue', 'TagToolsPane.vue']) {
    assert.doesNotMatch(source(file), /uiTheme|ThemeControl|data-dm-theme|data-dlm-theme|dm-ui-theme|localStorage/)
    for (const tag of source(file).matchAll(/<V(?:Dialog|Menu)\b[^>]*>/g)) {
      assert.doesNotMatch(tag[0], /dm-ui-float|data-.*theme/)
    }
  }
  assert.doesNotMatch(stylesheet, /#[\da-f]{3,8}\b|color-scheme|backdrop-filter|data-[\w-]*theme|--v-theme-[\w-]+\s*:/i)
  const root = rules.find(rule => rule.selector === '.dm-ui.dm-config, .dm-ui.dm-page')
  assert.equal(root.nodes.find(node => node.prop === 'background').value, 'transparent')
  assert.match(stylesheet, /--v-theme-on-surface/)
  assert.match(stylesheet, /--v-theme-primary/)
})

test('configuration has numbered pipeline and three-part module cards without nested VCards', () => {
  const config = source('Config.vue')
  assert.match(config, /class="dm-page-heading dm-config-heading"/)
  assert.match(config, /String\(index \+ 1\)\.padStart\(2, '0'\)/)
  assert.match(config, /class="dm-module-head"/)
  assert.match(config, /class="dm-module-description"/)
  assert.match(config, /<footer class="dm-module-foot">/)
  assert.doesNotMatch(config, /<VCard[^>]*class="dm-(?:card|module-link)"/)
  assert.doesNotMatch(config, /grid-auto-rows: 108px|grid-template-rows: 76px 32px|dm-module-copy/)
  assert.match(stylesheet, /grid-auto-rows: auto/)
  assert.match(config, /<VDivider v-if="showSubtabs"/)
})

test('details retain real metrics and use a vertical KPI layout rather than the old icon grid', () => {
  const page = source('Page.vue')
  assert.match(page, /class="dm-page-heading"/)
  assert.match(page, /class="dm-overview-stat-label"/)
  assert.match(page, /class="dm-overview-stat-value"/)
  assert.match(page, /class="dm-overview-stat-desc"/)
  assert.match(page, /uploadLimitUsage\.length/)
  assert.doesNotMatch(page, /grid-template-columns: 32px minmax\(0, 1fr\)/)
  assert.match(page, /<HistoryPanel[^>]*:pagination="namingHistory.state"/)
  assert.match(source('historyPagination.js'), /HISTORY_PAGE_SIZE = 15/)
  assert(rules.some(rule => rule.parent.name === 'container' && rule.parent.params === 'dm-ui (max-width: 760px)'))
})

test('frontend assets do not introduce remote styles, fonts or demo dependencies', () => {
  function checkDirectory(directory) {
    for (const file of readdirSync(directory, { withFileTypes: true })) {
      const path = join(directory, file.name)
      if (file.isDirectory()) checkDirectory(path)
      else if (/\.(?:css|js|vue)$/.test(file.name)) {
        const content = readFileSync(path, 'utf8')
        assert.doesNotMatch(content, /(?:@import|\bfrom)\s*['"]https?:\/\//, path)
        assert.doesNotMatch(content, /url\(\s*['"]?(?:https?:)?\/\//, path)
        assert.doesNotMatch(content, /data-action="(?:main-tab|config-jump)"|state\.draft|renderConsole\(/, path)
      }
    }
  }
  checkDirectory(resolve(frontend, 'src'))
})

test('record dialog retains UI theme scope and its own narrow-container layout after teleport', () => {
  const row = source('HistoryRow.vue')
  assert.match(row, /<VCard class="dm-history-detail-card dm-ui">/)
  const history = compiler.compileStyle({ source: source('history-layout.css'), filename: 'history-layout.css', id: 'history' })
  assert.deepEqual(history.errors, [])
  const historyRules = []
  history.rawResult.root.walkRules(rule => historyRules.push(rule))
  const detail = historyRules.find(rule => rule.selector === '.dm-history-detail-card')
  assert.equal(detail.nodes.find(node => node.prop === 'container').value, 'dm-history / inline-size')
  assert(historyRules.some(rule => rule.selector === '.dm-history-facts'
    && rule.parent.params === 'dm-history (max-width: 32rem)'
    && rule.nodes.some(node => node.prop === 'grid-template-columns' && node.value === '75px minmax(0, 1fr)')))
})

test('retired UI selectors are removed and narrow desktop toolbars retain compact titles', () => {
  const config = source('Config.vue')
  const page = source('Page.vue')
  assert.doesNotMatch(config, /dm-nav-status|navigationTone|moduleStatusLabel/)
  assert.doesNotMatch(config, /margin: -3px/)
  assert.doesNotMatch(page, /dm-neutral-icon|\.dm-overview-stat :deep\(\.v-avatar\)|grid-template-columns: 28px minmax\(0, 1fr\)/)
  assert.doesNotMatch(source('form-layout.css'), /dm-form-field--wide|dm-section-card--error/)
  assert.doesNotMatch(source('SyncDeletePane.vue'), /dm-sync-path/)
  assert.doesNotMatch(stylesheet, /dm-cron-expression/)
  const title = rules.find(rule => rule.selector === '.dm-ui .dm-toolbar-title'
    && rule.parent.params === 'dm-ui (max-width: 760px)')
  assert.equal(title.nodes.find(node => node.prop === 'font-size').value, '16px')
  assert.equal(title.nodes.find(node => node.prop === 'margin-left').value, '12px')
})

test('desktop configuration and detail panes hide native scrollbar tracks while retaining scroll behavior', () => {
  const tracks = rules.find(rule => rule.selector === '.dm-ui .dm-main, .dm-ui .dm-window, .dm-ui .dm-nav, .dm-ui .dm-side')
  assert(tracks)
  assert.equal(tracks.nodes.find(node => node.prop === 'scrollbar-width').value, 'none')
  const webkit = rules.find(rule => rule.selector.split(/,\s*/).includes('.dm-ui .dm-main::-webkit-scrollbar'))
  assert(webkit)
  for (const selector of ['.dm-ui .dm-main::-webkit-scrollbar', '.dm-ui .dm-window::-webkit-scrollbar', '.dm-ui .dm-nav::-webkit-scrollbar', '.dm-ui .dm-side::-webkit-scrollbar']) {
    assert(webkit.selector.split(/,\s*/).includes(selector))
    assert.equal(webkit.nodes.find(node => node.prop === 'display').value, 'none')
  }
  assert.match(stylesheet, /\.dm-ui \.dm-main, \.dm-ui \.dm-window, \.dm-ui \.dm-nav, \.dm-ui \.dm-side \{[^}]*scrollbar-width: none/)
})

test('narrow desktop panes adapt configuration rows and metrics without relying on viewport width', () => {
  const responsive = rules.filter(rule => rule.parent.params === 'dm-ui (max-width: 760px)')
  for (const name of ['dm-monitor-speed-row', 'dm-upload-config-row', 'dm-upload-site-row', 'dm-upload-site-status-row']) {
    const rule = responsive.find(rule => rule.selector.split(/,\s*/).includes('.dm-ui .' + name))
    assert.equal(rule.nodes.find(node => node.prop === 'grid-template-columns').value, 'minmax(0, 1fr)')
  }
  const metrics = responsive.find(rule => rule.selector === '.dm-ui .dm-overview-stat-grid')
  assert.equal(metrics.nodes.find(node => node.prop === 'grid-template-columns').value, 'repeat(2, minmax(0, 1fr))')
})
