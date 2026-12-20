const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { createRequire, registerHooks } = require('node:module')
const { resolve } = require('node:path')
const { pathToFileURL } = require('node:url')

const frontend = resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const requireFrontend = createRequire(resolve(frontend, 'package.json'))
const vue = requireFrontend('vue')
const compiler = requireFrontend('vue/compiler-sfc')
const { renderToString } = requireFrontend('@vue/server-renderer')
registerHooks({
  load(url, context, nextLoad) {
    if (url.endsWith('.css')) return { format: 'module', source: '', shortCircuit: true }
    return nextLoad(url, context)
  },
})
const loadVuetify = relative => import(pathToFileURL(resolve(frontend, 'node_modules/vuetify/lib', relative)).href)
const vuetify = Promise.all([
  loadVuetify('framework.mjs'),
  loadVuetify('components/VToolbar/VToolbar.mjs'),
  loadVuetify('components/VBtn/VBtn.mjs'),
  loadVuetify('components/VIcon/VIcon.mjs'),
  loadVuetify('components/VGrid/VSpacer.mjs'),
  loadVuetify('components/VSwitch/VSwitch.mjs'),
]).then(([{ createVuetify }, ...modules]) => createVuetify({ components: Object.assign({}, ...modules) }))

test('the production reseed metric chip uses Vuetify keyboard handling exactly once', async () => {
  const source = readFileSync(resolve(frontend, 'src/components/ReseedTask.vue'), 'utf8')
  const chip = source.match(/<VChip v-for="metric[^>]*>[\s\S]*?<\/VChip>/)[0]
  const toggle = source.match(/function toggleMetricFilter\(value\) \{[\s\S]*?\n\}/)[0]
  const descriptor = compiler.parse(`<script setup>
    import { ref } from 'vue'
    const canManage = true
    const filter = ref('important')
    const metrics = [{ key: 'failed', color: 'error', title: '失败' }]
    const counts = { failed: 2 }
    function selectFilter(value) { calls.push(value); filter.value = value }
    ${toggle}
  </script><template>${chip}</template>`).descriptor
  const script = compiler.compileScript(descriptor, { id: 'reseed-chip', inlineTemplate: true }).content
    .replace(/import\s*\{([^}]+)\}\s*from\s*["']vue["'];?/g, (_match, names) => `const { ${names.replace(/\bas\b/g, ':')} } = vue`)
    .replace('export default', 'return')
  const calls = []
  const component = new Function('vue', 'calls', script)(vue, calls)
  const node = type => ({ type, children: [], props: {}, parent: null, addEventListener() {}, removeEventListener() {} })
  const renderer = vue.createRenderer({
    createElement: node, createText: node, createComment: node,
    insert(child, parent, anchor) {
      if (child.parent) this.remove(child)
      const index = anchor ? parent.children.indexOf(anchor) : -1
      parent.children.splice(index < 0 ? parent.children.length : index, 0, child)
      child.parent = parent
    },
    remove(child) { if (child?.parent) child.parent.children.splice(child.parent.children.indexOf(child), 1); if (child) child.parent = null },
    setText(child, text) { child.text = text }, setElementText(child, text) { child.text = text; child.children = [] },
    patchProp(child, key, _old, value) { child.props[key] = value },
    parentNode: child => child.parent, nextSibling: child => child.parent?.children[child.parent.children.indexOf(child) + 1] || null,
  })
  const [{ createVuetify }, { VChip }] = await Promise.all([loadVuetify('framework.mjs'), loadVuetify('components/VChip/VChip.mjs')])
  const app = renderer.createApp(component)
  app.use(createVuetify({ theme: false, components: { VChip }, defaults: { VChip: { ripple: false } } }))
  const container = node('root')
  const all = parent => [parent, ...parent.children.flatMap(all)]
  try {
    app.mount(container)
    for (const key of ['Enter', ' ']) {
      const control = all(container).find(child => String(child.props.class).includes('v-chip--link'))
      assert(control)
      const handlers = control.props.onKeydown
      for (const handler of Array.isArray(handlers) ? handlers : [handlers]) handler({ key, preventDefault() {} })
      await vue.nextTick()
    }
    assert.deepEqual(calls, ['failed', 'important'])
  } finally { app.unmount() }
})

for (const name of ['Config', 'Page']) {
  const content = readFileSync(resolve(frontend, `src/components/${name}.vue`), 'utf8')
  const descriptor = compiler.parse(content).descriptor
  const toolbar = descriptor.template.content.match(/<VToolbar\b[\s\S]*?<\/VToolbar>/)[0]
  const template = compiler.compileTemplate({ source: toolbar, filename: `${name}.vue`, id: `toolbar-${name}` })
  assert.deepEqual(template.errors, [])
  const render = new Function('vue', template.code
    .replace(/import\s*\{([^}]+)\}\s*from\s*["']vue["']/g, (_match, names) => `const { ${names.replace(/\bas\b/g, ':')} } = vue`)
    .replace('export function render', 'return function render'))(vue)
  assert.equal(descriptor.styles.length, 0)
  const style = compiler.compileStyle({ source: readFileSync(resolve(frontend, 'src/components/ui-standard-2.css'), 'utf8'), filename: 'ui-standard-2.css', id: `toolbar-${name}` })
  assert.deepEqual(style.errors, [])
  const rules = []
  style.rawResult.root.walkRules(rule => rules.push(rule))
  const declaration = (selector, property) => rules.find(rule => rule.parent.type === 'root' && rule.selector === '.dm-ui ' + selector)
    ?.nodes.find(node => node.prop === property)?.value

  test(`${name} real Vuetify toolbar content matches its 56px shell with visible and hidden settings`, async () => {
    for (const showSwitch of [true, false]) {
      const app = vue.createSSRApp({ render, setup: () => ({
        form: { enabled: true }, props: { show_switch: showSwitch }, saving: false, controlId: 'toolbar-contract',
        canManage: true, configHydrationLoading: false, activeLoading: name === 'Page', emit() {}, refreshActive() {}, switchToDetails() {},
      }) })
      app.use(await vuetify)
      const html = await renderToString(app)
      assert.match(html, /class="v-toolbar__content" style="height:56px;"/)
      assert.match(html, /class="dm-toolbar-title">下载中心<\/div>/)
      assert.equal(html.includes(name === 'Config' ? 'aria-label="查看详情"' : 'aria-label="设置"'), showSwitch)
      const buttons = [...html.matchAll(/<button\b[^>]*class="[^"]*v-btn[^"]*"[^>]*>/g)]
      assert.equal(buttons.length, name === 'Config' ? Number(showSwitch) : 2 + Number(showSwitch))
      assert(buttons.every(button => /height:40px/.test(button[0]) && /width:40px/.test(button[0])))
      if (name === 'Config') {
        assert.doesNotMatch(html, /class="v-input__details"/)
        assert.match(html, /v-selection-control--density-compact/)
        assert.match(html, /<div class="dm-toolbar-switch"><span id="toolbar-contract-plugin-enabled">启用插件<\/span>/)
        assert.match(html, /<input[^>]*aria-labelledby="toolbar-contract-plugin-enabled"/)
        assert.doesNotMatch(html, /<label\b[^>]*>[\s\S]*?启用插件/)
      }
    }
  })

  test(`${name} centers title, icon and action row without inherited vertical spacing`, () => {
    assert.equal(declaration('.dm-toolbar', 'min-height'), '56px')
    assert.equal(declaration('.dm-toolbar', 'padding-block'), '0')
    assert.equal(declaration('.dm-toolbar', 'justify-content'), 'center')
    assert.equal(declaration('.dm-toolbar .v-toolbar__content', 'align-items'), 'center')
    assert.equal(declaration('.dm-toolbar .v-toolbar__content', 'padding-block'), '0')
    assert.equal(declaration('.dm-toolbar-title', 'line-height'), '24px')
    assert.equal(declaration('.dm-toolbar-title', 'margin-block'), '0')
    assert.equal(declaration('.dm-toolbar-actions', 'align-items'), 'center')
    assert.equal(declaration('.dm-toolbar-actions', 'min-height'), '40px')
    if (name === 'Config') {
      assert.equal(declaration('.dm-toolbar-switch', 'display'), 'inline-flex')
      assert.equal(declaration('.dm-toolbar-switch', 'align-items'), 'center')
      assert.equal(declaration('.dm-toolbar-switch', 'gap'), '6px')
      assert.equal(declaration('.dm-toolbar-switch', 'flex'), '0 0 auto')
      assert.equal(declaration('.dm-toolbar-switch', 'white-space'), 'nowrap')
      assert.equal(declaration('.dm-toolbar-switch > .v-switch', 'flex'), '0 0 auto')
      assert.equal(declaration('.dm-toolbar-switch > .v-switch', 'width'), 'auto')
    }
    assert.doesNotMatch(toolbar, /VCardTitle|(?:mt-|mb-|pt-|pb-)\d|translateY/)
  })
}
