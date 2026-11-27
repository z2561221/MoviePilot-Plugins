
import test from 'node:test'
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {readFileSync} from 'node:fs'
import {createHostEntry} from '../../../plugins.v3/agentrank/frontend/src/hostEntry.js'
import {isPluginHostSDK} from '../../../plugins.v3/agentrank/frontend/src/sdk/moviepilot/v1/index.js'
import {isApiRequestCancellation} from '../../../plugins.v3/agentrank/frontend/src/components/api.js'
const root=new URL('../../../plugins.v3/agentrank/frontend/',import.meta.url)
const vue=createRequire(new URL('package.json',root))('vue')
test('构建后的四个SDK联邦入口可以加载并消费宿主SDK',async()=>{
 const previous=globalThis.document
 globalThis.document={createElement:()=>({}),head:{appendChild(){}}}
 const remote=await import(new URL('../dist/assets/remoteEntry.js',root).href)
 remote.init({
   vue:{[vue.version]:{get:async()=>()=>vue,scope:'default'}},
   vuetify:{'3.7.3':{get:async()=>()=>({useDisplay:()=>({mobile:vue.ref(false)})}),scope:'default'}},
 })
 try {
  for(const name of ['./Config','./Page','./Dashboard','./AppPage']){
   const factory=await remote.get(name)
   assert.equal(typeof factory().setup,'function')
   assert.ok(factory().props.hostSdk)
  }
 } finally {globalThis.document=previous}
})
const renderer=vue.createRenderer({createElement:()=>({}),createText:()=>({}),createComment:()=>({}),
 insert(){},remove(){},setText(){},setElementText(){},patchProp(){},parentNode:()=>null,nextSibling:()=>null})
const settle=async()=>{await vue.nextTick();await Promise.resolve();await Promise.resolve()}
function sdk(api,extra={}){return {apiVersion:1,hostVersion:'test',api,context:{pluginId:'SdkRank'},
 capabilities:['api'],supports:()=>false,...extra}}
test('联邦入口使用SDK，切换API卸载旧状态并拒绝迟到响应',async()=>{
 const children=[],disposed=[]
 const Child=vue.defineComponent({props:{api:Object,pluginId:String,nativeSubscribe:Function},
 setup(props){children.push(props);vue.onBeforeUnmount(()=>disposed.push(props.pluginId));return()=>null}})
 let resolve,legacy=0
 const owner=vue.reactive({api:{get:()=>new Promise(r=>{resolve=r})},id:'First'})
 const s=sdk(owner.api)
 Object.defineProperty(s,'api',{get:()=>owner.api})
 Object.defineProperty(s,'context',{get:()=>({pluginId:owner.id})})
 const props=vue.shallowReactive({hostSdk:s,api:{get:async()=>{legacy++;return 'old'}}})
 const app=renderer.createApp({render:()=>vue.h(create,props)})
 const create=createHostEntry(Child)
 app.mount({})
 try {
  const api=children[0].api
  const pending=api.get('read')
  owner.id='Second'
  owner.api={get:async()=>({ok:true})}
  await settle()
  resolve({late:true})
  await assert.rejects(pending,e=>e.code==='HOST_DISPOSED')
  assert.equal(children.at(-1).pluginId,'Second')
  assert.equal(disposed.length,1)
  assert.deepEqual(await children.at(-1).api.get('read'),{ok:true})
  assert.equal(legacy,0)
  assert.equal(children.at(-1).api[Symbol.for('agentrank:api-cache-source')],owner.api)
 } finally {app.unmount()}
})
test('SDK能力缺失回退旧订阅，拒绝不会调用旧订阅',async()=>{
 const children=[]
 const Child=vue.defineComponent({props:{api:Object,nativeSubscribe:Function},setup(props){children.push(props);return()=>null}})
 for(const valid of [true,false]){
  let old=0,newCalls=0
  const s=sdk({get:async()=>({})},{supports:cap=>valid&&cap==='subscription.create',
    subscriptions:{create:async()=>{newCalls++;return{success:false,code:'PERMISSION_DENIED'}}}})
  const app=renderer.createApp(createHostEntry(Child),{hostSdk:s,nativeSubscribe:async()=>{old++;return{success:true}}})
  app.mount({})
  await children.at(-1).nativeSubscribe({})
  assert.equal(newCalls,valid?1:0);assert.equal(old,valid?0:1)
  app.unmount()
 }
})
test('完整榜单优先SDK导航，拒绝不再写hash，旧宿主仍可导航',async()=>{
 const source=readFileSync(new URL('src/components/Dashboard.vue',root),'utf8')
 const fn=source.slice(source.indexOf('async function openFullBoard()'),source.indexOf('onMounted(initialize)'))
 for(const mode of ['sdk','reject','legacy']){
  let pushes=0;const window={location:{hash:''}},snackbar=vue.ref({})
  const props={hostSdk:mode==='legacy'?null:sdk({get(){}},{supports:()=>true,navigation:{push:async target=>{
   pushes++;assert.equal(target.path,'/plugin-app/Clone/main')
   return mode==='reject'?{success:false,code:'PERMISSION_DENIED',message:'denied'}:{success:true,status:'completed'}
  }}})}
  const call=new Function('props','isPluginHostSDK','isApiRequestCancellation','fullBoardHref','snackbar','window','disposed',fn+';return openFullBoard')(
   props,isPluginHostSDK,isApiRequestCancellation,{value:'#/plugin-app/Clone/main'},snackbar,window,false)
  await call()
  assert.equal(pushes,mode==='legacy'?0:1)
  assert.equal(window.location.hash,mode==='legacy'?'/plugin-app/Clone/main':'')
  if(mode==='reject')assert.equal(snackbar.value.message,'denied')
 }
})

