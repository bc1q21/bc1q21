"""Tests execute selected actual backend functions with local mocks, never the network."""
import ast, asyncio, pathlib, re, unittest
from types import SimpleNamespace
from typing import Any, Dict, List
from datetime import datetime, timedelta
SOURCE=pathlib.Path(__file__).resolve().parents[1]/'Backend/main.py'
tree=ast.parse(SOURCE.read_text())
class HTTPException(Exception):
    def __init__(self,status_code,detail): self.status_code=status_code;self.detail=detail;super().__init__(detail)
class HTTPError(Exception): pass
class Timeout(HTTPError): pass
class Network(HTTPError): pass
class Response:
    def __init__(self,status=200): self.status_code=status;self.headers={}
    def raise_for_status(self):
        if self.status_code>=400: raise HTTPError()
class Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        names={'_public_get','_shared_address_lookup','get_address_txs','get_address_utxos','_require_txid','_require_bitcoin_address','build_giftcard_pdf'}
        f=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names]
        for n in f:n.decorator_list=[]
        self.g=dict(asyncio=asyncio,httpx=SimpleNamespace(HTTPError=HTTPError,TimeoutException=Timeout,NetworkError=Network),HTTPException=HTTPException,
            _address_inflight={},_ADDRESS_INFLIGHT_MAX=2,datetime=datetime,_txs_cache={},_utxo_cache={},_prune_address_cache=lambda *a:None,
            _TXS_TTL=timedelta(seconds=15),_UTXO_TTL=timedelta(seconds=15),List=List,Dict=Dict,Any=Any,Response=Response,Request=object,Query=lambda *a,**k:None,
            _TXID_RE=re.compile(r'^[0-9a-fA-F]{64}$'),_BASE58_ADDRESS_RE=re.compile(r'^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$'),
            _BECH32_ADDRESS_RE=re.compile(r'^bc1[ac-hj-np-z02-9]{6,87}$',re.I))
        exec(compile(ast.Module(body=f,type_ignores=[]),str(SOURCE),'exec'),self.g)
    async def test_identical_requests_share_work_and_distinct_keys_remain_separate(self):
        started=[];gate=asyncio.Event()
        async def fetch(key):
            started.append(key);await gate.wait();return key
        shared=self.g['_shared_address_lookup']
        a=asyncio.create_task(shared(('txs','a'),lambda:fetch('a')))
        b=asyncio.create_task(shared(('txs','a'),lambda:fetch('duplicate')))
        c=asyncio.create_task(shared(('txs','b'),lambda:fetch('b')))
        await asyncio.sleep(0)
        with self.assertRaises(RuntimeError):await shared(('txs','c'),lambda:fetch('c'))
        a.cancel()
        with self.assertRaises(asyncio.CancelledError):await a
        gate.set();self.assertEqual(await b,'a');self.assertEqual(await c,'b')
        self.assertEqual(started,['a','b']);self.assertFalse(self.g['_address_inflight'])
    async def test_404_not_retried_and_transient_error_retried_once(self):
        calls=[]
        async def get404(url):calls.append(url);return Response(404)
        with self.assertRaises(HTTPException) as e:await self.g['_public_get'](SimpleNamespace(get=get404),'public')
        self.assertEqual(e.exception.status_code,404);self.assertEqual(len(calls),1)
        async def get_retry(url):calls.append(url);return Response(503 if len(calls)==2 else 200)
        self.assertEqual((await self.g['_public_get'](SimpleNamespace(get=get_retry),'public')).status_code,200)
        self.assertEqual(len(calls),3)
    async def test_unknown_address_not_converted_to_stale_success(self):
        address='3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy'
        self.g['_txs_cache'][address]={'value':[1],'ttl':timedelta(seconds=15),'fetched_at':datetime.utcnow()-timedelta(seconds=20)}
        async def missing(*a):raise HTTPException(404,'not found')
        self.g['_fetch_mempool_address_txs']=missing
        with self.assertRaises(HTTPException) as e:await self.g['get_address_txs'](address,Response())
        self.assertEqual(e.exception.status_code,404)
    async def test_pdf_rejects_invalid_address_before_any_generation(self):
        for address in ('','not an address','3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy?foo','x'*5000):
            with self.assertRaises(HTTPException) as e:await self.g['build_giftcard_pdf'](None,address)
            self.assertEqual(e.exception.status_code,400)
    def test_no_retired_public_routes(self):
        s=SOURCE.read_text()
        self.assertNotIn('"/bitcoin/scan-utxos"',s);self.assertNotIn('"/bitcoin/getblockchaininfo"',s)
if __name__=='__main__':unittest.main()
