#!/usr/bin/env python3
"""Synthetic review-unit regressions; no network calls."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import bc1q21_review as r

class Review(unittest.TestCase):
    def test_spf_format(self):
        for s in ['v=spf1 include:spf.example.invalid ~all','"v=spf1 include:spf.example.invalid ~all"','"v=spf1 include:" "spf.example.invalid ~all"']:
            self.assertEqual(r.txt_record(s),'v=spf1 include:spf.example.invalid ~all')
        self.assertNotEqual(r.txt_record('"a " "b"'),r.txt_record('"ab"'))
        self.assertEqual(r.txt_record(r'"a\032b"'),'a b')
        with self.assertRaises(ValueError):r.txt_record('"broken')
    def test_resolver_equivalence_and_difference(self):
        def fixture(url,allowed,limit):
            a='v=spf1 include:spf.example.invalid ~all'
            if 'cloudflare' in url:a='"'+a+'"'
            return 200,{},json.dumps({'Status':0,'Answer':[{'type':16,'data':a}]}).encode()
        with patch.object(r,'retrieve',side_effect=fixture):
            row=r.dns_check(('bc1q21.com','TXT'));self.assertEqual(row['status'],'PASS')
        def different(url,allowed,limit):
            return 200,{},json.dumps({'Status':0,'Answer':[{'type':16,'data':'"v=spf1 '+('~all' if 'cloudflare' in url else '-all')+'"'}]}).encode()
        with patch.object(r,'retrieve',side_effect=different):
            self.assertEqual(r.dns_check(('bc1q21.com','TXT'))['status'],'UNVERIFIED')
    def test_dns_normalization(self):
        self.assertEqual(r.dns_value('AAAA','2001:0db8:0:0::1'),'2001:db8::1')
        self.assertEqual(r.dns_value('MX','10 MX.EXAMPLE.INVALID'),'10 mx.example.invalid.')
        self.assertEqual(r.dns_value('DS','123 13 2 AABB'),'123 13 2 aabb')
    def test_identity_stable(self):
        x=r.asset_identity('https://example.invalid/', 'script','https://example.invalid/x.js')
        self.assertEqual(x,r.asset_identity('https://example.invalid/','script','https://example.invalid/x.js'))
        self.assertNotEqual(x,r.asset_identity('https://example.invalid/','stylesheet','https://example.invalid/x.js'))
        self.assertNotEqual(x,r.asset_identity('https://example.invalid/','script','https://example.invalid/x.js?v=2'))
    def test_reordering_and_duplicates(self):
        h={'strict-transport-security':['max-age=63072000; includeSubDomains; preload'],
           'content-security-policy':["default-src 'none'; frame-ancestors 'none'; object-src 'none'"],
           'x-content-type-options':['nosniff'],'x-frame-options':['DENY'],'referrer-policy':['no-referrer'],
           'permissions-policy':['camera=(), microphone=(), geolocation=()']}
        tags=['<script src="/app/x.js" integrity="sha384-a"></script>',
              '<script src="/app/y.js" integrity="sha384-b"></script>',
              '<script src="/app/x.js" integrity="sha384-a"></script>']
        def sample(order):
            def fake(url,allowed,limit=5000000):
                if url in r.REDIRECTS:return 301,{**h,'location':[r.REDIRECTS[url]]},b''
                if url.endswith(r.OPTIONAL) or url.endswith('missing-file.txt'):return 404,h,b''
                return 200,h,(''.join(order)).encode()
            with patch.object(r,'retrieve',side_effect=fake),patch.object(r,'dns_check',side_effect=lambda x:r.row('DNS '+' '.join(x),'PASS','fixture')),patch.object(r,'tls_check',side_effect=lambda x,v:r.row('TLS '+x+' '+v.name,'PASS','fixture')):
                rows=r.run('weekly')
            return {x['check']:x for x in rows if ' asset ' in x['check']}
        a=sample(tags);b=sample(tags[::-1])
        self.assertEqual(a,b)
        self.assertTrue(any(x['detail']['occurrences']==2 for x in a.values()))

    def test_manual_cadence(self):
        weekly=list(r.manual_rows('weekly'));monthly=list(r.manual_rows('monthly'))
        self.assertEqual(sum(x['status']=='MANUAL_DUE' for x in weekly),2)
        self.assertEqual(sum(x['status']=='MANUAL_DUE' for x in monthly),9)
        self.assertTrue(all(x['status'] in ('NOT_DUE','MANUAL_DUE') for x in weekly+monthly))
        self.assertEqual(list(r.manual_rows('weekly',True))[-1]['status'],'MANUAL_DUE')
    def test_schema_rejects_legacy(self):
        with self.assertRaises(ValueError):r.compare({'version':'0.2','mode':'weekly','results':[]},[],'weekly')
if __name__=='__main__':unittest.main()
