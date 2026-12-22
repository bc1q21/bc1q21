"""Read-only local unit tests of the actual paginated API handler, no live provider."""
import ast
import asyncio
import datetime
import pathlib
import re
import unittest
from typing import List, Dict, Any
from types import SimpleNamespace

source = pathlib.Path(__file__).resolve().parents[1] / "Backend/main.py"
tree = ast.parse(source.read_text())
functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in ("_require_txid","get_address_txs","_fetch_mempool_address_txs","_shared_address_lookup")]
for f in functions:
    f.decorator_list = []
class HTTPException(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        super().__init__(detail)
class Response:
    def __init__(self): self.headers = {}
class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_cache_separates_cursors_and_provider_paths(self):
        calls=[]
        async def fetch(address,cursor=None):
            calls.append((address,cursor))
            return [{"cursor":cursor}]
        g={"asyncio":asyncio,"_address_inflight":{},"_ADDRESS_INFLIGHT_MAX":64,"datetime":datetime.datetime,"_require_bitcoin_address":lambda a:a,"_txs_cache":{},"_prune_address_cache":lambda *a:None,"_TXS_TTL":datetime.timedelta(seconds=15),"HTTPException":HTTPException,"Response":Response,"_TXID_RE":re.compile(r"^[a-fA-F0-9]{64}$"),"List":List,"Dict":Dict,"Any":Any}
        exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),"exec"),g)
        g["_fetch_mempool_address_txs"]=fetch
        handler=g["get_address_txs"]; cursor="a"*64
        first=Response(); second=Response(); third=Response()
        self.assertEqual(await handler("fixture",first),[{"cursor":None}])
        self.assertEqual(await handler("fixture",second,cursor),[{"cursor":cursor}])
        self.assertEqual(await handler("fixture",third,cursor),[{"cursor":cursor}])
        self.assertEqual(calls,[("fixture",None),("fixture",cursor)])
        self.assertTrue(second.headers["x-source"].endswith("/txs/chain/"+cursor))
        self.assertEqual(third.headers["x-cached"],"true")
        with self.assertRaises(HTTPException) as e: await handler("fixture",Response(),"bad/cursor")
        self.assertEqual(e.exception.status_code,400)
if __name__=="__main__": unittest.main()
