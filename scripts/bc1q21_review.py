#!/usr/bin/env python3
"""Private, bounded, GET-only Retail review. No automatic changes or public report."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
from urllib.parse import urlencode, urljoin, urlsplit
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from check_sri import Assets, matches, audit

HOST = 'www.bc1q21.com'
BASE = 'https://' + HOST
PAGES = {'/':'Website/index.html', '/app/':'Frontend/index.html', '/app/gift/':'Frontend/gift/index.html',
         **{'/'+p+'.html':'Website/'+p+'.html' for p in ('faq','claim-without-bc1q21','privacy-policy','terms-of-use','security','active-projects')}}
REDIRECTS = {'http://bc1q21.com/':BASE+'/', 'http://www.bc1q21.com/':BASE+'/',
             'https://bc1q21.com/':BASE+'/', BASE+'/app':BASE+'/app/', BASE+'/app/gift':BASE+'/app/gift/'}
OPTIONAL = ('/robots.txt','/sitemap.xml','/.well-known/security.txt')
DNS = [('bc1q21.com',t) for t in ('A','AAAA','NS','DS','DNSKEY','MX','TXT','CAA')] + [('www.bc1q21.com',t) for t in ('A','AAAA','CNAME')] + [(n+'.bc1q21.com','TXT') for n in ('_dmarc','default._domainkey','privateemail._domainkey','_mta-sts','_smtp._tls')]
CODES = {'A':1,'AAAA':28,'NS':2,'DS':43,'DNSKEY':48,'MX':15,'TXT':16,'CAA':257,'CNAME':5}
RESOLVERS = {'google':'https://dns.google/resolve','cloudflare':'https://cloudflare-dns.com/dns-query'}
JQUERY = 'https://d3e54v103j8qbb.cloudfront.net/js/jquery-3.5.1.min.dc5e7f18c8.js?site=686e9378494e607ddff5fab9'
JQUERY_SRI = 'sha256-9/aliU8dGd2tb6OSsuzixeV4y/faTqgFtohetphbbj0='
MAX_ASSETS = 100

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None

class Page(Assets):
    def __init__(self): super().__init__(); self.meta={}; self.canonical=None; self.h1=0
    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag,attrs); a=dict(attrs)
        if tag=='meta' and (a.get('name') or a.get('property')): self.meta[(a.get('name') or a.get('property')).lower()]=a.get('content','')
        if tag=='link' and 'canonical' in (a.get('rel') or '').lower().split(): self.canonical=a.get('href')
        if tag=='h1': self.h1+=1

def row(key,status,detail): return {'check':key,'status':status,'detail':detail}
def check(key,ok,detail,fail='FAIL'): return row(key,'PASS' if ok else fail,detail)

def retrieve(url, allowed, limit=5_000_000):
    if url not in allowed: raise ValueError('not on exact request allowlist')
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    req=urllib.request.Request(url,headers={'User-Agent':'bc1q21-readonly-review/0.2','Accept-Encoding':'identity','Accept':'application/dns-json, */*'})
    try: response=opener.open(req,timeout=10)
    except urllib.error.HTTPError as e: response=e
    with response:
        body=response.read(limit+1)
        if len(body)>limit: raise ValueError('byte limit exceeded')
        return response.status,{k.lower():response.headers.get_all(k) for k in response.headers.keys()},body

def value(h,k): return h.get(k,[''])[0]
def hsts_ok(h,apex):
    if len(h.get('strict-transport-security',[]))!=1: return False
    parts=[p.strip().lower() for p in value(h,'strict-transport-security').split(';')]
    ages=[p.split('=',1)[1] for p in parts if p.startswith('max-age=')]
    return len(ages)==1 and ages[0].isdigit() and int(ages[0])>=63072000 and (apex or {'includesubdomains','preload'}<=set(parts))

def security_txt_ok(body,now):
    try:
        fields={}
        for line in body.decode('utf-8').splitlines():
            if not line or line.startswith('#'): continue
            k,sep,v=line.partition(':');
            if sep: fields.setdefault(k.lower(),[]).append(v.strip())
        expiries=fields.get('expires',[])
        if len(expiries)!=1: return False
        expiry=dt.datetime.fromisoformat(expiries[0].replace('Z','+00:00'))
        return bool(expiry>now and any(c.startswith(('mailto:','https:','tel:')) for c in fields.get('contact',[])) and BASE+'/.well-known/security.txt' in fields.get('canonical',[]))
    except (UnicodeError,ValueError,TypeError): return False

def tls_check(host,version):
    key='TLS '+host+' '+version.name
    try:
        ctx=ssl.create_default_context();ctx.minimum_version=ctx.maximum_version=version
        with socket.create_connection((host,443),timeout=10) as sock,ctx.wrap_socket(sock,server_hostname=host) as s:
            days=(ssl.cert_time_to_seconds(s.getpeercert()['notAfter'])-dt.datetime.now(dt.timezone.utc).timestamp())/86400
            return row(key,'PASS' if days>=30 else 'WARN',{'protocol':s.version(),'expires':s.getpeercert()['notAfter']})
    except ssl.SSLCertVerificationError: return row(key,'FAIL','certificate validation failed')
    except (OSError,ValueError) as e: return row(key,'UNVERIFIED',type(e).__name__)

def dns_check(spec):
    name,typ=spec; answers={}; errors=[]
    for label,base in RESOLVERS.items():
        url=base+'?'+urlencode({'name':name,'type':typ,'do':'true'})
        try:
            code,_,body=retrieve(url,{url},100_000); j=json.loads(body)
            if code!=200 or j.get('Status') not in (0,3): raise ValueError('resolver error')
            vals=[a['data'] for a in j.get('Answer',[]) if a.get('type')==CODES[typ]]
            if typ=='TXT':
                if name=='bc1q21.com': vals=[v for v in vals if 'v=spf1' in v.lower()]
                elif '._domainkey.' in name: vals=['present'] if any('v=dkim1' in v.lower() for v in vals) else []
                else: vals=[v for v in vals if any(k in v.lower() for k in ('v=dmarc1','v=stsv1','v=tlsrptv1'))]
            answers[label]={'rcode':j['Status'],'ad':bool(j.get('AD')),'values':sorted(set(vals))}
        except (OSError,ValueError,KeyError,TypeError) as e: errors.append(label+': '+type(e).__name__)
    key='DNS '+name+' '+typ
    if errors: return row(key,'UNVERIFIED',{'answers':answers,'errors':errors})
    a,b=answers.values(); agree=(a['rcode'],a['values'])==(b['rcode'],b['values'])
    optional=typ in ('AAAA','CAA','CNAME') or '._domainkey.' in name
    status='UNVERIFIED' if not agree else ('INFO' if optional else ('PASS' if a['values'] else 'WARN'))
    return row(key,status,answers)

def git(repo,*args): return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL)
def manifest(repo):
    rev=git(repo,'rev-parse','HEAD').decode().strip()
    if git(repo,'status','--porcelain','--untracked-files=no').strip(): raise ValueError('tracked checkout dirty')
    paths=git(repo,'ls-tree','-r','--name-only','HEAD').decode().splitlines()
    assets={}
    for p in paths:
        if p.endswith(('.js','.css','.mjs')) and re.fullmatch(r'[A-Za-z0-9_./-]+',p):
            if p.startswith('Website/'): assets[BASE+'/'+p[8:]]=p
            elif p.startswith('Frontend/'): assets[BASE+'/app/'+p[9:]]=p
    return rev,assets

def compare(previous,rows,mode):
    if previous.get('version')!='0.2' or previous.get('mode')!=mode: raise ValueError('baseline must use same version and mode')
    def index(items):
        d={r['check']:(r['status'],r['detail']) for r in items}
        if len(d)!=len(items): raise ValueError('duplicate check identity')
        return d
    old,new=index(previous['results']),index(rows)
    return [{'check':k,'previous':old.get(k),'current':new.get(k)} for k in sorted(old.keys()|new.keys()) if old.get(k)!=new.get(k)]

def run(mode,repo=None):
    rows=[]; assets={}; known={}; rev=None
    if repo:
        try: rev,known=manifest(repo);rows.append(row('checkout','INFO',rev))
        except (OSError,ValueError,subprocess.CalledProcessError): rows.append(row('checkout','UNVERIFIED','clean Retail checkout unavailable'))
    paths=list(PAGES) if mode=='monthly' else ['/', '/app/', '/app/gift/']
    routes={**{u:301 for u in REDIRECTS},**{BASE+p:200 for p in paths+list(OPTIONAL)+['/bitcoin/price-usd']},BASE+'/app/bc1q21-review-missing-file.txt':404}
    def fetch_route(spec):
        url,expected=spec; out=[]; refs=[]
        try:
            code,h,body=retrieve(url,routes);path=urlsplit(url).path
            out.append(check(url+' status',code==expected,code,'WARN' if path in OPTIONAL and code==404 else 'FAIL'))
            if url in REDIRECTS: out.append(check(url+' redirect',urljoin(url,value(h,'location'))==REDIRECTS[url],value(h,'location')))
            if url.startswith('https:'): out.append(check(url+' HSTS',hsts_ok(h,url.startswith('https://bc1q21.com/')),h.get('strict-transport-security',[]),'WARN'))
            if url==BASE+'/.well-known/security.txt' and code==200: out.append(check(url+' format/expiry',security_txt_ok(body,dt.datetime.now(dt.timezone.utc)),'contact/canonical/expiry syntax only; monitoring not proven','WARN'))
            if url==BASE+path and path in PAGES and code==200:
                csp=value(h,'content-security-policy');out.append(check(url+' CSP',len(h.get('content-security-policy',[]))==1 and all(x in csp for x in ("frame-ancestors 'none'","object-src 'none'")) and "'unsafe-eval'" not in csp.lower(),csp))
                for k,want in {'x-content-type-options':'nosniff','x-frame-options':'DENY','referrer-policy':'no-referrer'}.items():out.append(check(url+' '+k,h.get(k)==[want],h.get(k,[])))
                out.append(check(url+' permissions',all(x in value(h,'permissions-policy') for x in ('camera=()','microphone=()','geolocation=()')),value(h,'permissions-policy')))
                p=Page();p.feed(body.decode('utf-8')); out.append(row(url+' entry sha256','INFO',hashlib.sha256(body).hexdigest()))
                if rev:out.append(check(url+' checkout bytes',body==git(repo,'show',rev+':'+PAGES[path]),'exact byte comparison','WARN'))
                if not path.startswith('/app/'):
                    for k in ('description','og:title','og:image','og:url','twitter:card'):out.append(check(url+' '+k,bool(p.meta.get(k)),'present' if p.meta.get(k) else 'absent','WARN'))
                    out.append(check(url+' canonical',p.canonical==url,p.canonical,'WARN'));out.append(row(url+' H1','INFO',p.h1))
                for i,(typ,src,sri) in enumerate(p.refs):
                    target=urljoin(url,src); allowed=target in known or target==JQUERY
                    same=urlsplit(target).scheme=='https' and urlsplit(target).netloc==HOST
                    status='FAIL' if path.startswith('/app/') and (not same or not sri) else ('WARN' if not sri else 'INFO')
                    out.append(row(url+' asset '+str(i)+' '+typ,status,{'source_sha256':hashlib.sha256(target.encode()).hexdigest(),'same_origin':same,'integrity_present':bool(sri)}))
                    if sri and not p.base: refs.append((target,sri,allowed))
                    if mode=='monthly' and sri and (not allowed or p.base):out.append(row(url+' asset '+str(i)+' verification','UNVERIFIED','asset not on approved manifest or base URL unresolved'))
        except (OSError,ValueError,subprocess.CalledProcessError) as e:out.append(row(url+' retrieval','UNVERIFIED',type(e).__name__))
        return out,refs
    with ThreadPoolExecutor(max_workers=3) as pool:
        for out,refs in pool.map(fetch_route,routes.items()):
            rows.extend(out)
            for url,sri,allowed in refs:
                if allowed:assets.setdefault(url,set()).add(sri)
        rows.extend(pool.map(dns_check,DNS))
        rows.extend(pool.map(lambda v:tls_check(*v),[(h,v) for h in ('bc1q21.com',HOST) for v in (ssl.TLSVersion.TLSv1_2,ssl.TLSVersion.TLSv1_3)]))
        if mode=='monthly':
            if not rev:rows.append(row('monthly asset manifest','UNVERIFIED','clean Retail checkout required'))
            def asset(spec):
                url,tokens=spec
                try:
                    status,_,body=retrieve(url,assets)
                    ok=status==200 and all(matches(body,t) for t in tokens)
                    if url==JQUERY:ok=ok and matches(body,JQUERY_SRI)
                    elif rev:ok=ok and body==git(repo,'show',rev+':'+known[url])
                    return check('asset digest '+url,ok,'declared and expected bytes')
                except (OSError,ValueError,subprocess.CalledProcessError) as e:return row('asset digest '+url,'UNVERIFIED',type(e).__name__)
            if len(assets)>MAX_ASSETS:rows.append(row('asset budget','UNVERIFIED','asset cap exceeded'))
            else:rows.extend(pool.map(asset,assets.items()))
    if mode=='monthly' and rev:
        try: rows.append(row('local SRI inventory','INFO',dict(Counter(r[2] for r in audit(repo)))))
        except (OSError,ValueError):rows.append(row('local SRI inventory','UNVERIFIED','local inventory failed'))
    omitted=['actual mail authentication/alignment','GitHub workflow/environment approvals','complete TLS protocol/cipher coverage','security contact monitoring','runtime CSP/privacy/browser enforcement','internal server/backup/renewal controls','advisory and dependency provenance review','private control register and accepted-risk reconciliation','Bitcoin lifecycle after material changes','full asset/dynamic import coverage']
    rows.extend(row('manual '+x,'UNVERIFIED','separate authorized evidence required') for x in omitted)
    return rows

def self_test():
    assert hsts_ok({'strict-transport-security':['max-age=63072000']},True)
    assert not hsts_ok({'strict-transport-security':['max-age=63072000']},False)
    assert not hsts_ok({'strict-transport-security':['max-age=63072000','max-age=0']},True)
    assert hsts_ok({'strict-transport-security':['max-age=63072000; includeSubDomains; preload']},False)
    now=dt.datetime(2026,12,17,tzinfo=dt.timezone.utc)
    good=b'Contact: mailto:owner@example.invalid\nExpires: 2027-01-01T00:00:00Z\nCanonical: https://www.bc1q21.com/.well-known/security.txt\n'
    assert security_txt_ok(good,now) and not security_txt_ok(good,now.replace(year=2028))
    assert compare({'version':'0.2','mode':'weekly','results':[row('a','WARN','x')]},[row('a','PASS','x')],'weekly')
    try: compare({'version':'0.2','mode':'weekly','results':[row('a','WARN','x')]*2},[],'weekly');raise AssertionError('duplicate accepted')
    except ValueError:pass
    try:retrieve('https://example.invalid/',set());raise AssertionError('unapproved URL accepted')
    except ValueError:pass
    print('PASS: HSTS, duplicate headers, expiry, baseline comparison, duplicate IDs, request allowlist')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=('weekly','monthly'),default='weekly');p.add_argument('--repo',type=Path);p.add_argument('--baseline',type=Path);p.add_argument('--output',type=Path);p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.output:p.error('--output is required for a private review report')
    if a.output.exists():p.error('refusing to overwrite existing report')
    if a.repo and a.output.resolve().is_relative_to(a.repo.resolve()):p.error('store private reports outside the checkout')
    prev=json.loads(a.baseline.read_text()) if a.baseline else None
    if prev:compare(prev,[],a.mode)
    rows=run(a.mode,a.repo);report={'version':'0.2','mode':a.mode,'utc':dt.datetime.now(dt.timezone.utc).isoformat(),'results':rows,'counts':dict(Counter(r['status'] for r in rows))}
    if prev:report['changes']=compare(prev,rows,a.mode)
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(report,f,indent=2);f.write('\n')
    print('Private review written; counts:',report['counts'])
    return 1 if any(r['status'] in ('FAIL','UNVERIFIED') for r in rows) else 0

if __name__=='__main__':raise SystemExit(main())
