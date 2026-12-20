
import test from 'node:test'
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {createHostEntry} from '../../../plugins.v3/downloadmanagerlocal/frontend/src/hostEntry.js'
const root=new URL('../../../plugins.v3/downloadmanagerlocal/frontend/',import.meta.url)
const vue=createRequire(new URL('package.json',root))('vue')
const renderer=vue.createRenderer({createElement:()=>({}),createText:()=>({}),createComment:()=>({}),
 insert(){},remove(){},setText(){},setElementText(){},patchProp(){},parentNode:()=>null,nextSibling:()=>null})
const tick=async()=>{await vue.nextTick();await Promise.resolve()}
function sdk(api,extra={}){return{apiVersion:1,hostVersion:'test',context:{pluginId:'SdkDownload'},api,
 capabilities:['api'],supports:()=>false,...extra}}
test('SDK页面及子模块共享当前API，实例切换不接收旧回包',async()=>{
 const children=[],unmounted=[]
 const Child=vue.defineComponent({props:{api:Object,pluginId:String},setup(props){
  children.push(props);vue.onBeforeUnmount(()=>unmounted.push(props.pluginId));return()=>null
 }})
 let finish,oldCalls=0
 const current=vue.shallowReactive({id:'A',api:{get:()=>new Promise(r=>{finish=r})}})
 const host=sdk(current.api)
 Object.defineProperty(host,'api',{get:()=>current.api})
 Object.defineProperty(host,'context',{get:()=>({pluginId:current.id})})
 const app=renderer.createApp(createHostEntry(Child),{hostSdk:host,api:{get:async()=>{oldCalls++}}})
 app.mount({})
 try {
  const pending=children[0].api.get('old')
  current.id='B';current.api={get:async()=>({success:true,partial:true})}
  await tick()
  finish({success:true})
  await assert.rejects(pending,e=>e.code==='HOST_DISPOSED')
  assert.deepEqual(await children.at(-1).api.get('new'),{success:true,partial:true})
  assert.equal(children.at(-1).pluginId,'B');assert.equal(oldCalls,0);assert.equal(unmounted.length,1)
 } finally{app.unmount()}
})
test('接口拒绝不重发，旧宿主能回退，返回委托随卸载清理',async()=>{
 let oldCalls=0,posts=0,removed=0,back
 const Child=vue.defineComponent({props:{api:Object},setup(props,{expose}){
  expose({api:props.api,handleBack:()=>true});return()=>null
 }})
 const host=sdk({get:async()=>({}),post:async()=>{posts++;throw Object.assign(Error('denied'),{code:'PERMISSION_DENIED'})}},
 {supports:cap=>cap==='navigation.back',navigation:{onBack:handler=>{back=handler;return()=>removed++}}})
 const instances=[]
 const Consumer=vue.defineComponent({props:{api:Object},setup(props,{expose}){instances.push(props);expose({handleBack:()=>true});return()=>null}})
 const app=renderer.createApp(createHostEntry(Consumer),{hostSdk:host,api:{post:async()=>{oldCalls++}}})
 app.mount({})
 await assert.rejects(instances[0].api.post('delete'),/denied/)
 assert.equal(posts,1);assert.equal(oldCalls,0);assert.equal(back(),true)
 app.unmount();assert.equal(removed,1)
 const legacy={get:async()=>({legacy:true})}
 const old=renderer.createApp(createHostEntry(Consumer),{api:legacy,pluginId:'Legacy'})
 old.mount({})
 assert.deepEqual(await instances.at(-1).api.get('get'),{legacy:true})
 old.unmount()
})

test('host entry forwards asynchronous App back handling and applies the resolved consume decision',async()=>{
 let back,finish,removed=0
 const Child=vue.defineComponent({setup(_props,{expose}){
  expose({handleBack:()=>new Promise(resolve=>{finish=resolve})});return()=>null
 }})
 const host=sdk({get:async()=>({})},{supports:cap=>cap==='navigation.back',navigation:{onBack:handler=>{back=handler;return()=>removed++}}})
 const app=renderer.createApp(createHostEntry(Child),{hostSdk:host})
 app.mount({})
 try{
  const result=back()
  assert.equal(typeof result?.then,'function')
  finish(true)
  assert.equal(await result,true)
 }finally{app.unmount()}
 assert.equal(removed,1)
})

test('native layout events cross the host entry with their full payload', async () => {
 const layouts=[]
 const Child=vue.defineComponent({emits:['layout'],setup(_props,{emit}){
  vue.onMounted(()=>emit('layout',{maxWidth:'76rem'}))
  return()=>null
 }})
 const app=renderer.createApp(createHostEntry(Child),{api:{get:async()=>({})},pluginId:'Legacy',onLayout:(...args)=>layouts.push(args)})
 app.mount({})
 await tick()
 assert.deepEqual(layouts,[[{maxWidth:'76rem'}]])
 app.unmount()
 const legacy=renderer.createApp(createHostEntry(Child),{api:{get:async()=>({})},pluginId:'Legacy'})
 legacy.mount({})
 await tick()
 legacy.unmount()
})

test('host entry preserves show_switch default and explicit false for configuration', async () => {
 for (const value of [undefined, false, true]) {
  const seen=[]
  const Child=vue.defineComponent({props:{show_switch:{type:Boolean,default:true}},setup(props){seen.push(props.show_switch);return()=>null}})
  const app=renderer.createApp(createHostEntry(Child),{api:{get:async()=>({})},pluginId:'Legacy',...(value===undefined?{}:{show_switch:value})})
  app.mount({})
  await tick()
  assert.deepEqual(seen,[value===undefined?true:value])
  app.unmount()
 }
})
