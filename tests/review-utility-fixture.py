#!/usr/bin/env python3
"""Synthetic weekly and monthly end-to-end regressions; no public network calls."""
import base64
import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import bc1q21_review as r

NOW=dt.datetime(2026,12,17,tzinfo=dt.timezone.utc)
BODY=b'window.synthetic=true;'
SRI='sha384-'+base64.b64encode(hashlib.sha384(BODY).digest()).decode()
SECURITY=(f'Contact: {r.SECURITY_CONTACT}\nExpires: 2027-03-17T00:00:00Z\nCanonical: {r.SECURITY_URL}\nPreferred-Languages: en\n').encode()
COMMON={'strict-transport-security':['max-age=63072000; includeSubDomains; preload'],
        'content-security-policy':["default-src 'self'; script-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'"],
        'x-content-type-options':['nosniff'],'x-frame-options':['DENY'],'referrer-policy':['no-referrer'],
        'permissions-policy':['camera=(), microphone=(), geolocation=()'],'cache-control':['no-store'],
        'cross-origin-opener-policy':['same-origin'],'cross-origin-resource-policy':['same-origin'],'cross-origin-embedder-policy':['require-corp'],
        'content-type':['text/plain; charset=utf-8']}

def fake_repo(root):
    root.mkdir()
    tags=f'<html><head><script src="/fixture.js" integrity="{SRI}"></script></head></html>'.encode()
    for file in set(r.PAGES.values()):
        p=root/file;p.parent.mkdir(parents=True,exist_ok=True)
        data=(f'<html><script src="/app/fixture.js" integrity="{SRI}"></script></html>'.encode()
              if file.startswith('Frontend/') else tags)
        p.write_bytes(data)
    for f in ('Website/fixture.js','Frontend/fixture.js'):(root/f).write_bytes(BODY)
    (root/'Website/nopin.js').write_bytes(BODY)
    subprocess.run(['git','init','-q',str(root)],check=True)
    subprocess.run(['git','-C',str(root),'add','.'],check=True)
    subprocess.run(['git','-C',str(root),'-c','user.email=fixture@example.invalid','-c','user.name=Fixture','commit','-qm','fixture'],check=True)

def dns_fixture(url):
    from urllib.parse import parse_qs,urlsplit
    q=parse_qs(urlsplit(url).query);typ=q['type'][0];name=q['name'][0]
    values={'A':'192.0.2.1','AAAA':'2001:db8::1','NS':'ns.example.invalid.','DS':'1 13 2 AABB',
            'DNSKEY':'257 3 13 ZmFrZQ==','MX':'10 mx.example.invalid.','CAA':'0 issue "example.invalid"','CNAME':'target.example.invalid.'}
    v=values.get(typ)
    if typ=='TXT':
        v=('v=spf1 -all' if name=='bc1q21.com' else 'v=DKIM1; p=ZmFrZQ==' if '._domainkey.' in name else
           'v=DMARC1; p=none' if name.startswith('_dmarc') else 'v=STSv1; id=fixture' if name.startswith('_mta-sts') else 'v=TLSRPTv1; rua=mailto:fixture@example.invalid')
        if 'cloudflare' in url:v='"'+v+'"'
    return 200,{},json.dumps({'Status':0,'Answer':[{'type':r.CODES[typ],'data':v}]}).encode()

class Review(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name);self.repo=self.root/'retail'
        fake_repo(self.repo)
        self.private=self.root/'private';self.private.mkdir(mode=0o700)
        self.overrides={}
        self.calls=[]
    def tearDown(self): self.temp.cleanup()
    def transport(self,url,allowed,limit=5_000_000):
        self.assertIn(url,allowed);self.calls.append(url)
        if url in self.overrides:
            item=self.overrides[url]
            if isinstance(item,Exception):raise item
            return item
        if url.startswith(tuple(r.RESOLVERS.values())):return dns_fixture(url)
        h={k:list(v) for k,v in COMMON.items()}
        if url in r.REDIRECTS:
            h['location']=[r.REDIRECTS[url]]
            if url.startswith('https://bc1q21.com/'):h['strict-transport-security']=['max-age=63072000']
            return 301,h,b''
        if url==r.SECURITY_URL:return 200,h,SECURITY
        if url.endswith('missing-file.txt'):return 404,h,b''
        if url.endswith('/bitcoin/price-usd'):return 200,h,b'{"source":"fixture"}'
        if url in (r.BASE+'/fixture.js',r.BASE+'/app/fixture.js',r.BASE+'/nopin.js'):return 200,h,BODY
        path=url.removeprefix(r.BASE)
        if path in r.PAGES:
            if path.startswith('/app/'):h['content-security-policy']=[COMMON['content-security-policy'][0].replace("default-src 'self'","default-src 'none'")]
            return 200,h,(self.repo/r.PAGES[path]).read_bytes()
        raise AssertionError('unexpected network destination')
    def sample(self,mode='weekly',material=False,repo=True):
        with patch.object(r,'retrieve',side_effect=self.transport),patch.object(r,'tls_check',side_effect=lambda h,v:r.row('TLS '+h+' '+v.name,'PASS','synthetic')):
            return r.run(mode,self.repo if repo else None,material,now=NOW)
    def cli(self,mode,output,baseline=None):
        args=['--mode',mode,'--repo',str(self.repo),'--output',str(output)]
        if baseline:args+=['--baseline',str(baseline)]
        with patch.object(r,'retrieve',side_effect=self.transport),patch.object(r,'tls_check',side_effect=lambda h,v:r.row('TLS '+h+' '+v.name,'PASS','synthetic')):
            with contextlib.redirect_stdout(io.StringIO()) as stdout,contextlib.redirect_stderr(io.StringIO()) as stderr:
                code=r.main(args)
        self.assertNotIn('https://',stdout.getvalue()+stderr.getvalue())
        self.assertNotIn(r.SECURITY_CONTACT,stdout.getvalue()+stderr.getvalue())
        return code
    def test_spf_format(self):
        for s in ['v=spf1 include:spf.example.invalid ~all','"v=spf1 include:spf.example.invalid ~all"','"v=spf1 include:" "spf.example.invalid ~all"']:
            self.assertEqual(r.txt_record(s),'v=spf1 include:spf.example.invalid ~all')
        self.assertNotEqual(r.txt_record('"a " "b"'),r.txt_record('"ab"'))
        self.assertEqual(r.txt_record(r'"a\032b"'),'a b')
        with self.assertRaises(ValueError):r.txt_record('"broken')
    def test_resolver_equivalence_and_difference(self):
        with patch.object(r,'retrieve',side_effect=self.transport):
            self.assertEqual(r.dns_check(('bc1q21.com','TXT'))['status'],'PASS')
        def different(url,allowed,limit):
            return 200,{},json.dumps({'Status':0,'Answer':[{'type':16,'data':'"v=spf1 '+('~all' if 'cloudflare' in url else '-all')+'"'}]}).encode()
        with patch.object(r,'retrieve',side_effect=different):
            self.assertEqual(r.dns_check(('bc1q21.com','TXT'))['status'],'UNVERIFIED')
    def test_resolver_exact_accept_header(self):
        from email.message import Message
        class Response:
            status=200
            headers=Message()
            headers['Content-Type']='application/dns-json'
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,limit):return json.dumps({'Status':0,'AD':True,'Answer':[{'type':1,'data':'192.0.2.1'}]}).encode()
        def open_request(req,timeout):
            self.assertEqual(req.get_header('Accept'),'application/dns-json')
            self.assertTrue(req.full_url.startswith(tuple(r.RESOLVERS.values())))
            return Response()
        with patch.object(r.urllib.request,'build_opener') as opener:
            opener.return_value.open.side_effect=open_request
            record=r.dns_check(('bc1q21.com','A'))
            self.assertEqual(record['status'],'PASS')
            self.assertTrue(all(v['ad'] for v in record['detail'].values()))
            self.assertEqual(opener.return_value.open.call_count,2)
    def test_resolver_http_error_before_json_decode(self):
        def bad_response(url,allowed,limit):
            if 'cloudflare' in url:return 400,{},b'Bad Request'
            return dns_fixture(url)
        with patch.object(r,'retrieve',side_effect=bad_response):
            result=r.dns_check(('bc1q21.com','A'))
            self.assertEqual(result['status'],'UNVERIFIED')
            self.assertEqual(result['detail']['errors'],['cloudflare: HTTP 400'])
    def test_dns_duplicate_and_error(self):
        def multiple(*args):return 200,{},json.dumps({'Status':0,'Answer':[{'type':16,'data':'"v=spf1 -all"'},{'type':16,'data':'"v=spf1 ~all"'}]}).encode()
        with patch.object(r,'retrieve',side_effect=multiple):self.assertEqual(r.dns_check(('bc1q21.com','TXT'))['status'],'FAIL')
        with patch.object(r,'retrieve',side_effect=OSError):self.assertEqual(r.dns_check(('bc1q21.com','TXT'))['status'],'UNVERIFIED')
    def test_dns_normalization(self):
        self.assertEqual(r.dns_value('AAAA','2001:0db8:0:0::1'),'2001:db8::1')
        self.assertEqual(r.dns_value('MX','10 MX.EXAMPLE.INVALID'),'10 mx.example.invalid.')
        self.assertEqual(r.dns_value('DS','123 13 2 AABB'),'123 13 2 aabb')
    def test_identity_reordering_and_duplicates(self):
        tags=[f'<script src="/fixture.js" integrity="{SRI}"></script>',f'<script src="/other.js" integrity="{SRI}"></script>']*2
        self.overrides[r.BASE+'/']=(200,COMMON,''.join(tags).encode())
        a={x['check']:x for x in self.sample() if ' asset ' in x['check']}
        self.overrides[r.BASE+'/']=(200,COMMON,''.join(tags[::-1]).encode())
        b={x['check']:x for x in self.sample() if ' asset ' in x['check']}
        self.assertEqual(a,b);self.assertTrue(any(x['detail']['occurrences']==2 for x in a.values()))
    def test_manual_cadence(self):
        weekly=list(r.manual_rows('weekly'));monthly=list(r.manual_rows('monthly'))
        self.assertEqual(sum(x['status']=='MANUAL_DUE' for x in weekly),2)
        self.assertEqual(sum(x['status']=='MANUAL_DUE' for x in monthly),9)
        self.assertTrue(all(x['status'] in ('NOT_DUE','MANUAL_DUE') for x in weekly+monthly))
        self.assertEqual(list(r.manual_rows('weekly',True))[-1]['status'],'MANUAL_DUE')
    def test_security_expiry_alerts(self):
        def expiry(body=SECURITY,headers=COMMON,now=NOW):return {x['check'].split()[-1]:x['status'] for x in r.security_txt_rows(body,headers,now)}
        self.assertEqual(expiry(),{'MIME':'PASS','profile':'PASS','expiry':'PASS'})
        self.assertEqual(expiry(now=NOW+dt.timedelta(days=75))['expiry'],'WARN')
        self.assertEqual(expiry(now=NOW+dt.timedelta(days=90))['expiry'],'FAIL')
        self.assertEqual(expiry(SECURITY.replace(b'2027-03-17T00:00:00Z',b'2028-01-01T00:00:00Z'))['expiry'],'WARN')
        self.assertEqual(expiry(SECURITY.replace(r.SECURITY_CONTACT.encode(),b'mailto:other@example.invalid'))['profile'],'FAIL')
        self.assertEqual(expiry(headers={'content-type':['text/html']})['MIME'],'FAIL')
        self.assertEqual(expiry(SECURITY+b'Expires: 2027-01-01T00:00:00Z\n')['expiry'],'UNVERIFIED')
        self.assertEqual(expiry(SECURITY.replace(b'T00:00:00Z',b'T00:00:00'))['expiry'],'UNVERIFIED')
        self.assertEqual(expiry(b'\xff')['profile'],'FAIL')
    def test_missing_disclosure(self):
        self.overrides[r.SECURITY_URL]=(404,COMMON,b'')
        rows={x['check']:x['status'] for x in self.sample()}
        self.assertEqual(rows[r.SECURITY_URL+' status'],'FAIL');self.assertEqual(rows[r.SECURITY_URL+' expiry'],'UNVERIFIED')
        self.overrides[r.SECURITY_URL]=OSError('fixture')
        rows={x['check']:x['status'] for x in self.sample()}
        self.assertEqual(rows[r.SECURITY_URL+' expiry'],'UNVERIFIED')
    def test_weekly_baseline_and_regression(self):
        a=self.private/'weekly-first.json';b=self.private/'weekly-next.json';c=self.private/'weekly-regression.json'
        self.assertEqual(self.cli('weekly',a),2)
        self.assertEqual(a.stat().st_mode&0o777,0o600)
        report=json.loads(a.read_text());self.assertEqual(report['baseline_comparison']['status'],'NOT_PROVIDED')
        self.assertEqual(self.cli('weekly',b,a),2)
        same=json.loads(b.read_text());self.assertEqual(same['changes'],[]);self.assertEqual(same['baseline_comparison']['baseline_sha256'],hashlib.sha256(a.read_bytes()).hexdigest())
        self.overrides[r.BASE+'/app/']=(200,{**COMMON,'strict-transport-security':[]},(self.repo/'Frontend/index.html').read_bytes())
        self.assertEqual(self.cli('weekly',c,a),1)
        changes=json.loads(c.read_text())['changes']
        self.assertTrue(any(x['kind']=='REGRESSION' and x['check'].endswith('HSTS') for x in changes))
        self.assertEqual(self.cli('weekly',a),1) # no overwrite
    def test_monthly_baseline_and_tamper(self):
        a=self.private/'monthly-first.json';b=self.private/'monthly-repeat.json';c=self.private/'monthly-tamper.json'
        self.assertEqual(self.cli('monthly',a),2)
        report=json.loads(a.read_text());idx=r.index_rows(report['results'])
        self.assertEqual(idx['asset digest '+r.BASE+'/fixture.js'][0],'PASS')
        self.assertEqual(idx['asset digest '+r.BASE+'/app/fixture.js'][0],'PASS')
        self.assertEqual(idx['local SRI inventory'][0],'PASS')
        self.assertEqual(self.cli('monthly',b,a),2);self.assertEqual(json.loads(b.read_text())['changes'],[])
        self.overrides[r.BASE+'/fixture.js']=(200,COMMON,b'tampered')
        self.assertEqual(self.cli('monthly',c,a),1)
        self.assertTrue(any(x['check']=='asset digest '+r.BASE+'/fixture.js' and x['kind']=='REGRESSION' for x in json.loads(c.read_text())['changes']))
    def test_unpinned_local_and_external(self):
        self.overrides[r.BASE+'/']=(200,COMMON,b'<script src="/nopin.js"></script><script src="https://unapproved.invalid/a.js"></script>')
        idx=r.index_rows(self.sample('monthly'))
        self.assertEqual(idx['asset digest '+r.BASE+'/nopin.js'][0],'PASS')
        self.assertTrue(any(key.endswith(' verification') and x[0]=='UNVERIFIED' for key,x in idx.items()))
        self.assertNotIn('https://unapproved.invalid/a.js',self.calls)
    def test_missing_manifest_and_lost_coverage(self):
        idx=r.index_rows(self.sample('monthly',repo=False))
        self.assertEqual(idx['monthly asset manifest'][0],'UNVERIFIED')
        baseline=r.build_report('weekly',self.sample(),now=NOW)
        self.overrides[r.BASE+'/app/']=OSError('fixture')
        changes=r.compare(baseline,self.sample(),'weekly')
        self.assertTrue(any(x['kind']=='REGRESSION' and x['current'] is None for x in changes))
    def test_invalid_baselines_and_private_location(self):
        a=self.private/'first.json';self.assertEqual(self.cli('weekly',a),2)
        original=a.read_bytes();report=json.loads(original)
        for name,bad in [('legacy',{**report,'version':'0.3'}),('cross',{**report,'mode':'monthly'}),('duplicate',{**report,'results':report['results']*2}),('counts',{**report,'counts':{}})]:
            p=self.private/(name+'.json');p.write_text(json.dumps(bad));p.chmod(0o600)
            before=len(self.calls);self.assertEqual(self.cli('weekly',self.private/(name+'-out.json'),p),1);self.assertEqual(len(self.calls),before)
        a.chmod(0o644);self.assertEqual(self.cli('weekly',self.private/'insecure-out.json',a),1)
        wide=self.root/'wide';wide.mkdir(mode=0o755)
        self.assertEqual(self.cli('weekly',wide/'report.json'),1)
        self.assertEqual(self.cli('weekly',self.repo/'report.json'),1)
        link=self.private/'link.json';link.symlink_to(a)
        self.assertEqual(self.cli('weekly',link),1);self.assertEqual(a.read_bytes(),original)
    def test_retired_utility_absent_and_reintroduction_rejected(self):
        _, assets=r.manifest(self.repo)
        self.assertIn(r.BASE+'/app/fixture.js',assets)
        self.assertFalse((self.repo/'Offline').exists())
        obsolete=self.repo/'Offline'
        obsolete.mkdir()
        with self.assertRaisesRegex(ValueError,'retired Retail utility present'):
            r.manifest(self.repo)
        (obsolete/'index.html').write_text('synthetic retired tool')
        subprocess.run(['git','-C',str(self.repo),'add','Offline'],check=True)
        subprocess.run(['git','-C',str(self.repo),'-c','user.email=fixture@example.invalid','-c','user.name=Fixture','commit','-qm','synthetic reintroduction'],check=True)
        with self.assertRaisesRegex(ValueError,'retired Retail utility present'):
            r.manifest(self.repo)

    def test_dirty_repo_and_csp(self):
        (self.repo/'Website/index.html').write_text('dirty')
        self.assertEqual(r.index_rows(self.sample('monthly'))['checkout'][0],'UNVERIFIED')
        self.assertFalse(r.csp_ok({'content-security-policy':["default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; script-src 'self'; script-src *"]}))
if __name__=='__main__':unittest.main()
