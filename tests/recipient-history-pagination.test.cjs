const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../Frontend/gift/gift-h08.js'),'utf8');
const method=source.slice(source.indexOf('        async loadGiftFromAddressTxs()'),source.indexOf('        buildRowsWithoutSchedule()')).trim().replace(/,\s*$/,'');
const load=new Function('return ({'+method+'}).loadGiftFromAddressTxs')();
const row=(n)=>({txid:n.toString(16).padStart(64,'0'),status:{confirmed:true},vout:[]});
test('older gift remains a candidate after 25 unrelated transactions',async()=>{
 const page={baseApi:'/bitcoin',fundingAddress:'fixture',refreshClaimedReleaseValues:async()=>{},buildRowsWithoutSchedule:()=>{}};
 const old={...row(30),vout:[{scriptpubkey_type:'op_return'},{scriptpubkey_address:'3fixture'}]};
 const other={...row(31),vout:old.vout}; // two candidates: preserve unique-match check at unlock
 const first=Array.from({length:25},(_,i)=>row(i+1));const calls=[],prev=global.fetch;
 global.fetch=async url=>{calls.push(url);return {ok:true,json:async()=>calls.length===1?first:[old,other]};};
 try{await load.call(page);assert.deepEqual(page.giftTxCandidates,[old,other]);assert.equal(page.giftTx,null);assert.equal(calls[1],calls[0]+'?cursor='+first[24].txid);}
 finally{global.fetch=prev;}
});
test('a looping page fails closed rather than accepting a partially searched history',async()=>{
 const page={baseApi:'/bitcoin',fundingAddress:'fixture'},first=Array.from({length:25},(_,i)=>row(i+1)),prev=global.fetch;
 global.fetch=async()=>({ok:true,json:async()=>first});
 try{await load.call(page);assert.match(page.error,/repeated/);assert.deepEqual(page.giftTxCandidates,[]);}
 finally{global.fetch=prev;}
});
