const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { pathToFileURL } = require('node:url')
const { createRequire, registerHooks } = require('node:module')

const frontend = resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const requireFrontend = createRequire(resolve(frontend, 'package.json'))
const vue = requireFrontend('vue')
const compiler = requireFrontend('vue/compiler-sfc')
const { renderToString } = requireFrontend('@vue/server-renderer')
const postcss = requireFrontend('postcss')
const read = name => readFileSync(resolve(frontend, 'src/components', name), 'utf8')
registerHooks({
  load(url, context, nextLoad) {
    if (url.endsWith('.css')) return { format: 'module', source: '', shortCircuit: true }
    return nextLoad(url, context)
  },
})
const loadVuetify = relative => import(pathToFileURL(resolve(frontend, 'node_modules/vuetify/lib', relative)).href)
const vuetify = Promise.all([
  loadVuetify('framework.mjs'), loadVuetify('components/VSelect/VSelect.mjs'), loadVuetify('components/VChip/VChip.mjs'),
]).then(([{ createVuetify }, ...modules]) => createVuetify({ components: Object.assign({}, ...modules) }))
const descriptor = compiler.parse(read('MultiSelectSelection.vue')).descriptor
const chipScript = compiler.compileScript(descriptor, { id: 'mobile-selection', inlineTemplate: true }).content
  .replace(/import\s*\{([^}]+)\}\s*from\s*["']vue["'];?/g, (_match, names) => `const { ${names.replace(/\bas\b/g, ':')} } = vue`)
  .replace('export default', 'return')
const selection = new Function('vue', chipScript)(vue)
const selects = ['Config', 'UploadLimitPane', 'SpeedMonitorPane', 'TagToolsPane', 'SyncDeletePane', 'AutoDeletePane']
  .flatMap(name => [...read(name + '.vue').matchAll(/<VSelect\b[^>]*\bmultiple\b[^>]*>[\s\S]*?<\/VSelect>/g)]
    .map(match => ({ name, template: match[0] })))

test('all nine multiple selectors use selection folding without shadowing it with chips', () => {
  assert.equal(selects.length, 9)
  for (const { template } of selects) {
    assert.match(template, /dm-multiselect/)
    assert.match(template, /#selection="\{ item, index \}"/)
    assert.match(template, /v-if="index < 3"/)
    assert.match(template, /:total="[\w.]+\.length"/)
    assert.match(template, /\bclearable\b/)
    assert.doesNotMatch(template, /\b(?:chips|closable-chips)\b/)
  }
})

for (const [selectorIndex, { name, template }] of selects.entries()) {
  test(`${name} selector ${selectorIndex + 1} real Vuetify keeps full values but renders at most three chips`, async () => {
    const result = compiler.compileTemplate({ source: template, filename: name, id: `multi-${selectorIndex}` })
    assert.deepEqual(result.errors, [])
    const render = new Function('vue', result.code
      .replace(/import\s*\{([^}]+)\}\s*from\s*["']vue["']/g, (_match, names) => `const { ${names.replace(/\bas\b/g, ':')} } = vue`)
      .replace('export function render', 'return function render'))(vue)
    for (const count of [0, 1, 2, 3, 20]) {
      const items = Array.from({ length: 20 }, (_value, index) => ({ title: index === 0 ? '非常长的完整站点名称不应被硬切成半个字' : `站点 ${index + 1}`, value: index + 1 }))
      const selected = items.slice(0, count).map(item => item.value)
      const form = Object.fromEntries(['iyuu_downloaders', 'iyuu_sites', 'upload_limit_downloaders', 'speed_monitor_downloaders', 'sync_delete_servers'].map(key => [key, [...selected]]))
      const app = vue.createSSRApp({ render, setup: () => ({
        form, rule: { downloaders: [...selected] }, completionDownloaders: [...selected], cleanupDownloaders: [...selected],
        canManage: true, downloadersReady: true, downloaderItems: items, siteItems: items, uploadDownloaderItems: items,
        monitorDownloaderItems: items, tagCompletionDownloaderItems: items, tagCleanupDownloaderItems: items, servers: items, downloaders: items,
      }) })
      app.use(await vuetify)
      app.component('MultiSelectSelection', selection)
      const html = await renderToString(app)
      assert.equal([...html.matchAll(/class="v-select__selection"/g)].length, Math.min(count, 3))
      assert.equal([...html.matchAll(/class="[^"]*dm-select-chip[^"]*"/g)].length, Math.min(count, 3))
      assert.equal(html.includes('dm-select-more--narrow'), count > 1)
      assert.equal(html.includes('dm-select-more--wide'), count > 3)
      if (count > 1) assert.match(html, new RegExp(`另有 ${count - 1} 项已选`))
      if (count > 3) assert.match(html, new RegExp(`另有 ${count - 3} 项已选`))
      if (count) assert.match(html, /title="非常长的完整站点名称不应被硬切成半个字"/)
      assert.deepEqual(form.iyuu_sites, selected)
      assert.match(html, /v-field--variant-outlined/)
      assert.match(html, /v-input--density-compact/)
    }
  })
}

test('single-row folding survives the actual PostCSS filter for narrow field, container and viewport', async () => {
  const config = (await import(pathToFileURL(resolve(frontend, 'vite.config.js')).href)).default
  const result = await postcss(config.css.postcss.plugins).process(read('form-layout.css'), { from: resolve(frontend, 'src/components/form-layout.css') })
  const rules = []
  result.root.walkRules(rule => rules.push(rule))
  const rule = selector => rules.find(rule => rule.parent.type === 'root' && rule.selector === selector)
  const value = (selector, property) => rule(selector)?.nodes.find(node => node.prop === property)?.value
  assert.equal(value('.dm-multiselect .v-field', 'container'), 'dm-select / inline-size')
  assert.equal(value('.dm-multiselect .v-field__input', 'flex-direction'), 'row')
  assert.equal(value('.dm-multiselect .v-field__input', 'flex-wrap'), 'nowrap')
  assert.equal(value('.dm-multiselect .v-field__input', 'height'), '40px')
  assert.equal(value('.dm-multiselect .v-field__input', 'overflow'), 'hidden')
  assert.equal(value('.dm-multiselect.v-select--selected .v-field .v-field__input > input', 'width'), '0')
  assert.equal(rule('.dm-multiselect.v-select .v-field .v-field__input > input'), undefined)
  assert.equal(value('.dm-multiselect .dm-select-chip .v-chip__content', 'text-overflow'), 'ellipsis')
  assert.equal(value('.dm-multiselect .dm-select-more', 'flex'), '0 0 auto')
  assert.equal(value('.dm-multiselect .dm-select-more--narrow', 'display'), 'none')
  for (const [name, params] of [['container', 'dm-select (max-width: 320px)'], ['container', 'dm-ui (max-width: 760px)'], ['media', '(max-width: 760px)']]) {
    const responsive = rules.filter(rule => rule.parent.name === name && rule.parent.params === params)
    assert(responsive.some(rule => rule.selector.includes('.v-select__selection:not(:first-child)') && rule.nodes.some(node => node.prop === 'display' && node.value === 'none')))
    assert(responsive.some(rule => rule.selector.includes('.dm-select-more--wide') && rule.nodes.some(node => node.prop === 'display' && node.value === 'none')))
    assert(responsive.some(rule => rule.selector === '.dm-multiselect .dm-select-more--narrow' && rule.nodes.some(node => node.prop === 'display' && node.value === 'inline-block')))
  }
  assert(rules.filter(rule => /\.v-|\.mdi-/.test(rule.selector)).every(rule => rule.selector.includes('.dm-')))
})
