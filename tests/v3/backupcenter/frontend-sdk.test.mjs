
import test from 'node:test'
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {readFileSync} from 'node:fs'
import * as api from '../../../plugins.v3/backupcenter/frontend/src/components/api.js'
import * as host from '../../../plugins.v3/backupcenter/frontend/src/host.js'
const root=new URL('../../../plugins.v3/backupcenter/frontend/',import.meta.url)
const require=createRequire(new URL('package.json',root)),vue=require('vue'),compiler=require('vue/compiler-sfc')
function mount(name,overrides) {
 const {descriptor}=compiler.parse(readFileSync(new URL('src/components/'+name+'.vue',root),'utf8'))
 const compiled=compiler.compileScript(descriptor,{id:name})
 assert.deepEqual(compiler.compileTemplate({source:descriptor.template.content,filename:name+'.vue',id:name,
  compilerOptions:{bindingMetadata:compiled.bindings}}).errors,[])
 const bindings={vue,'./api':api,'../host.js':host}
 const code=compiled.content.replace(/import\s*\{([\s\S]*?)\}\s*from\s*['"]([^'"]+)['"];?/g,
  (_,names,from)=>'const {'+names.replace(/\bas\b/g,':')+'}=bindings['+JSON.stringify(from)+']')
  .replace(/import (\w+) from ['"].*?\.vue['"];?/g,'const $1 = {}')
  .replace('export default','return')
 const component=new Function('bindings',code)(bindings)
 const props=vue.shallowReactive({api:{},pluginId:'Legacy',initialConfig:{},...overrides})
 const renderer=vue.createRenderer({createElement:()=>({}),createText:()=>({}),createComment:()=>({}),
 insert(){},remove(){},setText(){},setElementText(){},patchProp(){},parentNode:()=>null,nextSibling:()=>null})
 let state,instance
 const failures=[]
 const app=renderer.createApp({setup(){
  instance=vue.getCurrentInstance()
  state=component.setup(props,{expose(){},emit(){}})
  return()=>null
 }})
 app.config.errorHandler=e=>failures.push(e)
 app.mount({})
 return{state,props,failures,unmount:()=>app.unmount(),pause:()=>instance.da?.forEach(fn=>fn()),resume:()=>instance.a?.forEach(fn=>fn())}
}
function deferred(){let resolve;const promise=new Promise(r=>resolve=r);return{promise,resolve}}
const settle=async()=>{await new Promise(r=>setImmediate(r));await vue.nextTick()}
function sdk(api,id='SdkClone'){return{apiVersion:1,hostVersion:'test',context:{pluginId:id},api,capabilities:['api'],supports:()=>false}}
test('实际配置、详情、App设置消费SDK且旧实例迟到结果不回写',async()=>{
 for(const name of ['Config','Page','AppPage']){
  const old=deferred(),reads=[]
  const view=mount(name,{hostSdk:sdk({get:()=>old.promise})})
  if(name==='AppPage')void view.state.openSettings()
  view.props.hostSdk=sdk({get:async path=>{reads.push(path);return {configured:true,backups:[],marker:'new'}}},'NextClone')
  if(name==='AppPage')await view.state.openSettings()
  await settle()
  old.resolve({configured:false,backups:[],marker:'old'})
  await settle()
  if(name==='Config')assert.equal(view.state.secretConfigured.value,true)
  if(name==='Page')assert.equal(view.state.overview.value.marker,'new')
  if(name==='AppPage')assert.equal(view.state.settingsConfig.value.marker,'new')
  assert.ok(reads.every(p=>p.includes('/NextClone/')))
  assert.deepEqual(view.failures,[])
  view.unmount()
 }
})
test('页面失活后旧响应不回写，恢复后重新读取SDK',async()=>{
 const old=deferred();let count=0
 const view=mount('Page',{hostSdk:sdk({get:()=>++count<=2?old.promise:Promise.resolve({backups:[],marker:'new'})})})
 view.pause();old.resolve({backups:[],marker:'old'});await settle()
 assert.equal(view.state.overview.value.marker,undefined)
 view.resume();await settle()
 assert.equal(view.state.overview.value.marker,'new')
 view.unmount()
})

