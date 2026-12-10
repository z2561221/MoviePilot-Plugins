const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')

const root = path.resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal')
const components = path.join(root, 'frontend/src/components')

function specificity(selector) {
  const normalized = selector.replace(/:not\(([^()]*)\)/g, ' $1 ')
  const ids = (normalized.match(/#[\w-]+/g) || []).length
  const classes = (normalized.match(/\.[\w-]+|\[[^\]]+\]|:(?!:)[\w-]+/g) || []).length
  const types = (normalized.replace(/#[\w-]+|\.[\w-]+|\[[^\]]+\]|:{1,2}[\w-]+(?:\([^)]*\))?/g, ' ')
    .match(/(?:^|[\s>+~])([a-zA-Z][\w-]*)/g) || []).length
  return [ids, classes, types]
}

function assertAtLeast(pluginSelector, hostSelector) {
  const plugin = specificity(pluginSelector)
  const host = specificity(hostSelector)
  const firstDifference = plugin.findIndex((value, index) => value !== host[index])
  assert(firstDifference === -1 || plugin[firstDifference] > host[firstDifference],
  `${pluginSelector} (${plugin.join(',')}) must outrank ${hostSelector} (${host.join(',')})`)
}

function assertBeats(pluginSelector, hostSelector) {
  const plugin = specificity(pluginSelector)
  const host = specificity(hostSelector)
  assert(plugin.some((value, index) => value !== host[index] && value > host[index])
    && plugin.every((value, index) => value >= host[index]),
  `${pluginSelector} (${plugin.join(',')}) must outrank ${hostSelector} (${host.join(',')})`)
}

function builtCss() {
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'dist/federation.json'), 'utf8'))
  const cssFiles = Object.keys(manifest.files).filter(file => file.endsWith('.css'))
  assert(cssFiles.length > 0, 'active federation revision must publish CSS assets')
  return cssFiles.map(file => fs.readFileSync(path.join(root, manifest.path, file), 'utf8')).join('\n')
}

test('form grid rules outrank host Vuetify row rules when host CSS loads later', () => {
  const css = fs.readFileSync(path.join(components, 'form-layout.css'), 'utf8')
  const hostRules = ['.v-row', '.v-row + .v-row']
  const selectors = [
    '.dm-ui .dm-form-grid.dm-form-grid',
    '.dm-ui .dm-form-grid.dm-form-grid--one',
    '.dm-ui .dm-form-grid.dm-form-grid--three',
    '.dm-ui .dm-form-grid.dm-form-grid--four',
    '.dm-ui .dm-form-grid.dm-form-grid--single-number',
    '.dm-ui .dm-form-grid.dm-form-grid + .dm-form-grid',
  ]
  for (const selector of selectors) {
    assert(css.includes(selector), `missing source selector ${selector}`)
    for (const host of hostRules) assertBeats(selector, host)
  }
  assertAtLeast('.dm-ui .dm-form-grid.dm-form-grid--four', '.dm-ui .dm-form-grid.dm-form-grid')
  assert(css.includes('@container dm-form') && css.includes('@media (max-width: 760px)'))
})

test('history dialog rules outrank later Vuetify card defaults', () => {
  const css = fs.readFileSync(path.join(components, 'history-layout.css'), 'utf8')
  const rules = [
    ['.dm-ui .dm-history-dialog-title.dm-history-dialog-title', '.v-card-title'],
    ['.dm-ui .dm-history-dialog-body.dm-history-dialog-body', '.v-card-text'],
  ]
  for (const [selector, host] of rules) {
    assert(css.includes(selector), `missing source selector ${selector}`)
    assertBeats(selector, host)
  }
})

test('active built CSS retains the cascade fixes and passes Vuetify filter scope', () => {
  const css = builtCss()
  for (const selector of [
    '.dm-ui .dm-form-grid.dm-form-grid',
    '.dm-ui .dm-form-grid.dm-form-grid--one',
    '.dm-ui .dm-form-grid.dm-form-grid--three',
    '.dm-ui .dm-form-grid.dm-form-grid--four',
    '.dm-ui .dm-form-grid.dm-form-grid--single-number',
    '.dm-ui .dm-form-grid.dm-form-grid + .dm-form-grid',
    '.dm-ui .dm-history-dialog-title.dm-history-dialog-title',
    '.dm-ui .dm-history-dialog-body.dm-history-dialog-body',
  ]) assert(css.includes(selector), `built federation CSS is missing ${selector}`)
  for (const selector of css.match(/[^{}]+\{/g) || []) {
    if (selector.includes('.v-')) assert(selector.includes('.dm-'), `unscoped Vuetify selector: ${selector.trim()}`)
  }
})
