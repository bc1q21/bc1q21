const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const src=fs.readFileSync('Frontend/BtcBackendClient.js','utf8');
const make=(fetch)=>vm.runInNewContext(src+'\nBtcBackendClient',{fetch});
test('rejected broadcast is never a success, and safe backend detail reaches the customer',async()=>{
 const C=make(async()=>({ok:false,status:400,json:async()=>({detail:'Inputs unavailable',txid:'a'.repeat(64)})}));
 const r=await new C().broadcastRawTx('00');assert.equal(r.success,false);assert.equal(r.error,'Inputs unavailable');
});
test('options cannot replace exact transaction POST, ambiguous response is not confirmed',async()=>{
 let calls=0;const C=make(async(url,opt)=>{calls++;assert.equal(opt.method,'POST');assert.equal(opt.body,'{"hex":"00"}');return {ok:true,json:async()=>({txid:'broken'})}});
 const r=await new C({fetchOptions:{method:'GET',body:'bad'}}).broadcastRawTx('00');assert.equal(r.success,false);assert.match(r.error,/Check status/);assert.equal(calls,1);
});
test('network error is uncertain and never retried automatically',async()=>{
 let calls=0;const C=make(async()=>{calls++;throw Error('private transport detail')});
 const r=await new C().broadcastRawTx('00');assert.equal(r.success,false);assert.match(r.error,/Check status/);assert.equal(calls,1);
});
test('a real-shaped successful response is accepted',async()=>{
 const id='a'.repeat(64),C=make(async()=>({ok:true,json:async()=>({txid:id})}));
 assert.equal((await new C().broadcastRawTx('00')).txid,id);
});
test('unverified overview remains visibly labelled until unlock',()=>{
 const html=fs.readFileSync('Frontend/gift/index.html','utf8');assert.match(html,/x-show="!unlocked">Unverified preview/);
});
