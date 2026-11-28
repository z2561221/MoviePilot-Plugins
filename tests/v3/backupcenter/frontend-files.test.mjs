import test from 'node:test'
import assert from 'node:assert/strict'
import { deliverFile, MAX_NATIVE_FILE_BYTES } from '../../../plugins.v3/backupcenter/frontend/src/deliverFile.js'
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

import { downloadBackup } from '../../../plugins.v3/backupcenter/frontend/src/components/api.js'
test('备份实际导出入口把ZIP交给当前原生宿主，取消不重发', async () => {
  const calls=[], shared=[]
  const sdk=sdkFor(async value=>{shared.push(value);return {completed:false,cancelled:true}})
  const api={get:async(path,options)=>{calls.push([path,options]);return new Blob(['archive'],{type:'application/zip'})}}
  assert.equal(await downloadBackup(api,'BackupClone','b1','my backup',()=>true,sdk),'cancelled')
  assert.equal(calls[0][0],'plugin/BackupClone/backups/b1/export')
  assert.equal(calls[0][1].responseType,'blob')
  assert.equal(shared.length,1)
  assert.deepEqual(shared[0],{base64:'YXJjaGl2ZQ==',fileName:'my backup.zip',mimeType:'application/zip'})
})
test('恰好15MiB可分享，读取文件期间切换则不分享', async()=>{
  let calls=0
  const sdk=sdkFor(async()=>{calls++;return {completed:true}})
  assert.equal(await deliverFile(new Blob([new Uint8Array(MAX_NATIVE_FILE_BYTES)]),'limit.zip',sdk),'shared')
  let current=true
  const blob=new Blob(['x'])
  blob.arrayBuffer=async()=>{current=false;return new Uint8Array([120]).buffer}
  assert.equal(await deliverFile(blob,'late.zip',sdk,()=>current),'stale')
  assert.equal(calls,1)
})
