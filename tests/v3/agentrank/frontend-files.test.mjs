import test from 'node:test'
import assert from 'node:assert/strict'
import { deliverFile, MAX_NATIVE_FILE_BYTES } from '../../../plugins.v3/agentrank/frontend/src/deliverFile.js'
const sdkFor = (share, caps = ['device.share']) => ({ supports: name => name === 'native.device',
  native: { device: { share, getCapabilities: async () => ({ capabilities: caps }) } } })
globalThis.FileReader = class {
  readAsDataURL(blob) { blob.arrayBuffer().then(bytes => { this.result = 'data:;base64,' + Buffer.from(bytes).toString('base64'); this.onload() }) }
}
test('原生导出保留文件名类型内容，完成和取消分别返回', async () => {
  let calls = 0
  const blob = new Blob(['hello'], {type:'application/zip'})
  const sdk = sdkFor(async payload => { calls++; assert.equal(payload.base64,'aGVsbG8=');assert.equal(payload.fileName,'safe_.zip');assert.equal(payload.mimeType,'application/zip');return {completed:true} })
  assert.equal(await deliverFile(blob,'safe/.zip',sdk),'shared')
  assert.equal(calls,1)
  assert.equal(await deliverFile(blob,'safe.zip',sdkFor(async()=>({completed:false,cancelled:true}))),'cancelled')
})
test('原生失败、空回执和拒绝均不触发网页重发', async () => {
  globalThis.document = {createElement(){throw new Error('unexpected browser fallback')}}
  await assert.rejects(deliverFile(new Blob(['x']),'x',sdkFor(async()=>{throw new Error('denied')})),/denied/)
  await assert.rejects(deliverFile(new Blob(['x']),'x',sdkFor(async()=>({}))),/回执/)
  await assert.rejects(deliverFile(new Blob(['x']),'x',sdkFor(async()=>({completed:true}),[])),/不支持/)
})
test('15MiB以上拒绝桥接，旧页面及能力查询中的切换均不分享', async () => {
  let calls=0
  const sdk=sdkFor(async()=>{calls++;return {completed:true}})
  await assert.rejects(deliverFile(new Blob([new Uint8Array(MAX_NATIVE_FILE_BYTES+1)]),'big.zip',sdk),/15 MiB/)
  assert.equal(await deliverFile(new Blob(['x']),'x',sdk,()=>false),'stale')
  let current=true
  sdk.native.device.getCapabilities=async()=>{current=false;return {capabilities:['device.share']}}
  assert.equal(await deliverFile(new Blob(['x']),'x',sdk,()=>current),'stale')
  assert.equal(calls,0)
})
test('分享完成后页面已失效，不返回成功', async()=>{
 let current=true
 const result=await deliverFile(new Blob(['x']),'x',sdkFor(async()=>{current=false;return {completed:true}}),()=>current)
 assert.equal(result,'stale')
})
test('旧Web保留下载，延迟释放对象URL', async()=>{
 let clicked=0,removed=0,revoked=0
 const oldCreate=URL.createObjectURL,oldRevoke=URL.revokeObjectURL
 URL.createObjectURL=()=> 'blob:test';URL.revokeObjectURL=()=>revoked++
 globalThis.document={createElement:()=>({click(){clicked++},remove(){removed++}}),body:{appendChild(){}}}
 try{
  assert.equal(await deliverFile(new Blob(['x']),'x.zip',null),'downloaded')
  assert.equal(clicked,1);assert.equal(removed,1);assert.equal(revoked,0)
  await new Promise(resolve=>setTimeout(resolve,1050));assert.equal(revoked,1)
 }finally{URL.createObjectURL=oldCreate;URL.revokeObjectURL=oldRevoke}
})

import { readFileSync } from 'node:fs'
test('榜单实际导出函数保留画像归属，取消和切换不会提示成功', async()=>{
  const source=readFileSync(new URL('../../../plugins.v3/agentrank/frontend/src/components/Config.vue',import.meta.url),'utf8')
  const handler=source.slice(source.indexOf('async function exportProfileData()'),source.indexOf('async function confirmLearningReset()'))
  const props={api:{},pluginId:'Clone',hostSdk:sdkFor(async()=>({completed:false,cancelled:true}))}
  const selected={value:'A'},loading={value:''}, feedback=[], scopes=[]
  let revision=0
  const state={get disposed(){return false},get exportRevision(){return revision}}
  const create=new Function('props','selectedProfileId','selectedIdentity','dataActionLoading','getApi','deliverFile','showActionFeedback','isApiRequestCancellation','state',
    'with(state){'+handler+';return exportProfileData}')
  const run=create(props,selected,{value:{username:'A'}},loading,async(path,query)=>{scopes.push(query);return {profile_id:'A'}},
    deliverFile,(...args)=>feedback.push(args),()=>false,state)
  await run()
  assert.deepEqual(scopes,[{profile_id:'A'}])
  assert.deepEqual(feedback,[])
  props.hostSdk=sdkFor(async()=>({completed:true}))
  await run()
  assert.equal(feedback.length,1)
  feedback.length=0
  let resolve
  const delayed=create(props,selected,{value:null},loading,()=>new Promise(done=>{resolve=done}),deliverFile,(...args)=>feedback.push(args),()=>false,state)
  const pending=delayed()
  revision+=2 // A -> B -> A while the same request is pending.
  resolve({profile_id:'A'})
  await pending
  assert.deepEqual(feedback,[])
  assert.equal(loading.value,'')
})
