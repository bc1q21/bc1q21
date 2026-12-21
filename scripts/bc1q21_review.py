#!/usr/bin/env python3
"""Private, bounded, GET-only Retail review. No automatic changes or public report."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import sys
import subprocess
from urllib.parse import urlencode, urljoin, urlsplit
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode = True
from check_sri import Assets, matches, audit

HOST = 'www.bc1q21.com'
BASE = 'https://' + HOST
PAGES = {'/':'Website/index.html', '/app/':'Frontend/index.html', '/app/gift/':'Frontend/gift/index.html',
         **{'/'+p+'.html':'Website/'+p+'.html' for p in ('faq','claim-without-bc1q21','privacy-policy','terms-of-use','security','active-projects','404')},
         '/docs/':'Website/docs/index.html'}
REDIRECTS = {'http://bc1q21.com/':BASE+'/', 'http://www.bc1q21.com/':BASE+'/',
             'https://bc1q21.com/':BASE+'/', BASE+'/app':BASE+'/app/', BASE+'/app/gift':BASE+'/app/gift/'}
VERSION = '0.4.2'
SECURITY_PATH = '/.well-known/security.txt'
SECURITY_URL = BASE + SECURITY_PATH
SECURITY_CONTACT = 'mailto:dalew@bc1q21.com'
RENEWAL_WARNING = dt.timedelta(days=30)
STATUSES = {'PASS','FAIL','WARN','UNVERIFIED','INFO','MANUAL_DUE','NOT_DUE'}
DNS = [('bc1q21.com',t) for t in ('A','AAAA','NS','DS','DNSKEY','MX','TXT','CAA')] + [('www.bc1q21.com',t) for t in ('A','AAAA','CNAME')] + [(n+'.bc1q21.com','TXT') for n in ('_dmarc','default._domainkey','privateemail._domainkey','_mta-sts','_smtp._tls')]
CODES = {'A':1,'AAAA':28,'NS':2,'DS':43,'DNSKEY':48,'MX':15,'TXT':16,'CAA':257,'CNAME':5}
RESOLVERS = {'google':'https://dns.google/resolve','cloudflare':'https://cloudflare-dns.com/dns-query'}
JQUERY = 'https://d3e54v103j8qbb.cloudfront.net/js/jquery-3.5.1.min.dc5e7f18c8.js?site=686e9378494e607ddff5fab9'
JQUERY_SRI = 'sha256-9/aliU8dGd2tb6OSsuzixeV4y/faTqgFtohetphbbj0='
MAX_ASSETS = 100

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None

def row(key,status,detail): return {'check':key,'status':status,'detail':detail}
def check(key,ok,detail,fail='FAIL'): return row(key,'PASS' if ok else fail,detail)

def retrieve(url, allowed, limit=5_000_000):
    if url not in allowed: raise ValueError('not on exact request allowlist')
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    # The JSON DoH endpoints require an exact media type (no wildcard fallback).
    accept='application/dns-json' if any(url.startswith(base+'?') for base in RESOLVERS.values()) else 'application/dns-json, */*'
    req=urllib.request.Request(url,headers={'User-Agent':f'bc1q21-readonly-review/{VERSION}','Accept-Encoding':'identity','Accept':accept})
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
    return len(ages)==1 and ages[0].isdigit() and int(ages[0])>=63072000 and (not ({'includesubdomains','preload'} & set(parts)) if apex else {'includesubdomains','preload'}<=set(parts))

def security_txt_rows(body,headers,now):
    """Check the owner-approved profile, not the ability to receive mail.
    Keep expiry date stable for comparison; WARN only within 30 days.
    """
    mime= value(headers,'content-type')
    mime_parts=[x.strip().lower() for x in mime.split(';')]
    mime_ok=(len(headers.get('content-type',[]))==1 and mime_parts[0]=='text/plain'
             and all(x in ('charset=utf-8','charset="utf-8"') for x in mime_parts[1:]))
    items=[check(SECURITY_URL+' MIME',mime_ok,mime)]
    fields={}
    try:
        text=body.decode('utf-8','strict')
        if not text.endswith('\n') or '\x00' in text: raise ValueError('invalid text framing')
        for line in text.splitlines():
            if not line or line.startswith('#'):continue
            k,sep,v=line.partition(':')
            if not sep or not re.fullmatch(r'[A-Za-z][A-Za-z0-9-]*',k) or not v.strip():raise ValueError('invalid field')
            fields.setdefault(k.lower(),[]).append(v.strip())
        expiry_values=fields.get('expires',[])
        if len(expiry_values)!=1 or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})',expiry_values[0]):raise ValueError('invalid expiry')
        expiry=dt.datetime.fromisoformat(expiry_values[0].replace('Z','+00:00')).astimezone(dt.timezone.utc)
    except (UnicodeError,ValueError,TypeError):
        return items+[row(SECURITY_URL+' profile','FAIL','malformed UTF-8 or fields'),
                      row(SECURITY_URL+' expiry','UNVERIFIED','no trustworthy expiry')]
    profile=fields.get('contact')==[SECURITY_CONTACT] and fields.get('canonical')==[SECURITY_URL] and fields.get('preferred-languages')==['en']
    items.append(check(SECURITY_URL+' profile',profile,'approved contact, canonical and language match' if profile else 'approved disclosure profile differs'))
    remaining=expiry-now
    status='FAIL' if remaining<=dt.timedelta(0) else ('WARN' if remaining<=RENEWAL_WARNING or remaining>=dt.timedelta(days=365) else 'PASS')
    items.append(row(SECURITY_URL+' expiry',status,{'expires':expiry.isoformat(),'renewal_warning_days':30,
        'reason':'expired' if remaining<=dt.timedelta(0) else 'renew soon' if remaining<=RENEWAL_WARNING else 'expiry exceeds recommended horizon' if remaining>=dt.timedelta(days=365) else 'valid'}))
    return items

def csp_ok(headers,app=False):
    if len(headers.get('content-security-policy',[]))!=1:return False
    directives={}
    for clause in value(headers,'content-security-policy').split(';'):
        words=clause.split()
        if not words:continue
        name=words[0].lower()
        if name in directives:return False
        directives[name]=words[1:]
    required={'default-src':["'none'" if app else "'self'"],'frame-ancestors':["'none'"],'object-src':["'none'"],'base-uri':["'self'"],'form-action':["'self'"]}
    if any(directives.get(k)!=v for k,v in required.items()):return False
    scripts=directives.get('script-src',[])
    return "'self'" in scripts and not any(x in scripts for x in ("'unsafe-eval'","'unsafe-inline'",'*')) and not any(k in directives for k in ('script-src-elem','script-src-attr'))

def security_txt_ok(body,now):
    # Retained convenience predicate for fixtures.
    return all(r['status']=='PASS' for r in security_txt_rows(body,{'content-type':['text/plain; charset=utf-8']},now))

def tls_check(host,version):
    key='TLS '+host+' '+version.name
    try:
        ctx=ssl.create_default_context();ctx.minimum_version=ctx.maximum_version=version
        with socket.create_connection((host,443),timeout=10) as sock,ctx.wrap_socket(sock,server_hostname=host) as s:
            days=(ssl.cert_time_to_seconds(s.getpeercert()['notAfter'])-dt.datetime.now(dt.timezone.utc).timestamp())/86400
            return row(key,'PASS' if days>=30 else 'WARN',{'protocol':s.version(),'expires':s.getpeercert()['notAfter']})
    except ssl.SSLCertVerificationError: return row(key,'FAIL','certificate validation failed')
    except (OSError,ValueError) as e: return row(key,'UNVERIFIED',type(e).__name__)

def txt_record(raw):
    """Normalize DNS presentation: adjacent quoted character-strings concatenate.
    Bare JSON TXT strings are also accepted. Preserve meaningful spaces and case.
    Decode RFC-style escaped octets; malformed presentation is not evidence.
    """
    if not isinstance(raw,str): raise ValueError('invalid TXT data')
    raw=raw.strip()
    if not raw.startswith('"'): return raw
    parts=[]; i=0
    while i<len(raw):
        if raw[i].isspace(): i+=1; continue
        if raw[i]!='"': raise ValueError('invalid TXT presentation')
        i+=1; part=bytearray()
        while i<len(raw) and raw[i]!='"':
            if raw[i]=='\\':
                i+=1
                if i>=len(raw): raise ValueError('invalid TXT escape')
                if raw[i:i+3].isdigit() and len(raw[i:i+3])==3:
                    n=int(raw[i:i+3])
                    if n>255: raise ValueError('invalid TXT octet')
                    part.append(n); i+=3; continue
            part.extend(raw[i].encode('utf-8')); i+=1
        if i>=len(raw): raise ValueError('unterminated TXT string')
        parts.append(bytes(part)); i+=1
    return b''.join(parts).decode('utf-8')

def dns_value(typ,raw):
    if typ=='TXT': return txt_record(raw)
    if typ in ('A','AAAA'):
        ip=ipaddress.ip_address(raw)
        if ip.version!=(4 if typ=='A' else 6): raise ValueError('DNS address family')
        return str(ip)
    if typ in ('NS','CNAME'): return raw.rstrip('.').lower()+'.'
    if typ=='MX':
        pref,host=raw.split()
        return str(int(pref))+' '+host.rstrip('.').lower()+'.'
    if typ=='DS':
        tag,alg,digest_type,*digest=raw.split()
        if not digest: raise ValueError('invalid DS')
        return ' '.join([str(int(tag)),str(int(alg)),str(int(digest_type)),''.join(digest).lower()])
    if typ=='DNSKEY':
        flags,protocol,alg,*key=raw.split()
        if not key: raise ValueError('invalid DNSKEY')
        return ' '.join([str(int(flags)),str(int(protocol)),str(int(alg)),''.join(key)])
    return raw.strip()

def dns_check(spec):
    name,typ=spec; answers={}; errors=[]
    for label,base in RESOLVERS.items():
        url=base+'?'+urlencode({'name':name,'type':typ,'do':'true'})
        try:
            code,_,body=retrieve(url,{url},100_000)
            if code!=200:
                errors.append(label+': HTTP '+str(code)); continue
            j=json.loads(body)
            if j.get('Status') not in (0,3) or j.get('TC'): raise ValueError('resolver error')
            vals=[dns_value(typ,a['data']) for a in j.get('Answer',[]) if a.get('type')==CODES[typ]]
            if typ=='TXT':
                if name=='bc1q21.com': vals=[v for v in vals if v.lower().startswith('v=spf1')]
                elif '._domainkey.' in name:
                    # Keep a digest of each public key record to detect rotation without
                    # copying the full record into output. DKIM signing is a manual check.
                    vals=[hashlib.sha256(v.encode()).hexdigest() for v in vals if re.search(r'(?:^|;)\s*p\s*=\s*[^;\s]',v,re.I)]
                else: vals=[v for v in vals if v.lower().startswith(('v=dmarc1','v=stsv1','v=tlsrptv1'))]
            answers[label]={'rcode':j['Status'],'ad':bool(j.get('AD')),'values':sorted(set(vals))}
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as e: errors.append(label+': '+type(e).__name__)
    key='DNS '+name+' '+typ
    if errors: return row(key,'UNVERIFIED',{'answers':answers,'errors':errors})
    a,b=answers.values()
    # NXDOMAIN and NODATA both mean no requested record, but retain both rcodes
    # and authentication indicators for diagnosis. For present records require equality.
    agree=a['values']==b['values'] and (not a['values'] or a['rcode']==b['rcode']==0)
    optional=typ in ('AAAA','CAA','CNAME') or name=='privateemail._domainkey.bc1q21.com'
    status='UNVERIFIED' if not agree else ('INFO' if optional and not a['values'] else ('PASS' if a['values'] else 'WARN'))
    # Multiple distinct policy records are not an affirmative authentication result.
    if agree and typ=='TXT' and (name=='bc1q21.com' or name.startswith(('_dmarc.','_mta-sts.','_smtp._tls.')) or '._domainkey.' in name) and len(a['values'])>1:status='FAIL'
    return row(key,status,answers)

def asset_identity(page,typ,target):
    return page+' asset '+typ+' '+hashlib.sha256(target.encode()).hexdigest()

# Weekly owner evidence is due every weekly/monthly review; monthly controls are
# not due in a weekly run. Material-change lifecycle is explicitly opt-in.
MANUAL_WEEKLY=('GitHub workflow/environment approvals','security contact monitoring')
MANUAL_MONTHLY=('actual mail authentication/alignment','complete TLS protocol/cipher coverage',
    'runtime CSP/privacy/browser enforcement','internal server/backup/renewal controls',
    'advisory and dependency provenance review','private control register and accepted-risk reconciliation',
    'full asset/dynamic import coverage')

def manual_rows(mode,material_change=False):
    for item in MANUAL_WEEKLY+MANUAL_MONTHLY+('Bitcoin lifecycle after material changes',):
        due=item in MANUAL_WEEKLY or (mode=='monthly' and item in MANUAL_MONTHLY) or (material_change and item.startswith('Bitcoin lifecycle'))
        yield row('manual '+item,'MANUAL_DUE' if due else 'NOT_DUE',
            'owner evidence required; not an automated verdict' if due else 'not due at this cadence/trigger; no pass asserted')

def git(repo,*args): return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL)
def manifest(repo):
    repo=repo.resolve()
    if Path(git(repo,'rev-parse','--show-toplevel').decode().strip()).resolve()!=repo:raise ValueError('not checkout root')
    rev=git(repo,'rev-parse','HEAD').decode().strip()
    if git(repo,'status','--porcelain','--untracked-files=no').strip(): raise ValueError('tracked checkout dirty')
    if git(repo,'status','--porcelain','--untracked-files=all','--ignored','--','Website','Frontend','Offline').strip():raise ValueError('unexpected local source files')
    paths=git(repo,'ls-tree','-r','--name-only','HEAD').decode().splitlines()
    if not all(p in paths for p in ('Website/index.html','Frontend/index.html')):raise ValueError('not complete Retail source')
    if any(p == 'Offline' or p.startswith('Offline/') for p in paths) or (repo/'Offline').exists() or (repo/'Offline').is_symlink():
        raise ValueError('retired Retail utility present')
    assets={}
    for p in paths:
        if p.endswith(('.js','.css','.mjs')) and re.fullmatch(r'[A-Za-z0-9_./-]+',p):
            if p.startswith('Website/'): assets[BASE+'/'+p[8:]]=p
            elif p.startswith('Frontend/'): assets[BASE+'/app/'+p[9:]]=p
    return rev,assets

def index_rows(items):
    if not isinstance(items,list) or not items:raise ValueError('results must be nonempty list')
    d={}
    for r in items:
        if not isinstance(r,dict) or set(r)!= {'check','status','detail'} or not isinstance(r['check'],str) or not r['check'] or r['status'] not in STATUSES:
            raise ValueError('invalid result row')
        if r['check'] in d:raise ValueError('duplicate check identity')
        d[r['check']]=(r['status'],r['detail'])
    return d

def validate_baseline(previous,mode):
    if not isinstance(previous,dict) or previous.get('version')!=VERSION or previous.get('mode')!=mode:
        raise ValueError('baseline must use same version and mode')
    idx=index_rows(previous.get('results'))
    if previous.get('counts')!=dict(Counter(s for s,_ in idx.values())):raise ValueError('baseline counts inconsistent')
    stamp=dt.datetime.fromisoformat(previous['utc'])
    if stamp.tzinfo is None or stamp>dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5):raise ValueError('invalid baseline timestamp')
    return idx

def compare(previous,rows,mode):
    old,new=validate_baseline(previous,mode),index_rows(rows)
    changes=[]
    bad={'FAIL','UNVERIFIED','WARN'}
    for k in sorted(old.keys()|new.keys()):
        a,b=old.get(k),new.get(k)
        if a==b:continue
        if b is None:kind='REGRESSION' # lost coverage, not necessarily lost control
        elif a is None:kind='REGRESSION' if b[0] in bad else 'NEW_OBSERVATION'
        elif b[0] in bad and (a[0] not in bad or (a[0]=='WARN' and b[0] in ('FAIL','UNVERIFIED')) or (a[0]=='UNVERIFIED' and b[0]=='FAIL')):kind='REGRESSION'
        elif a[0] in bad and b[0]=='PASS':kind='IMPROVEMENT'
        elif a[0]!=b[0]:kind='STATUS_CHANGE'
        else:kind='EVIDENCE_CHANGE'
        changes.append({'check':k,'kind':kind,'previous':a,'current':b})
    return changes

def run(mode,repo=None,material_change=False,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    rows=[]; assets={}; known={}; rev=None
    if repo:
        try: rev,known=manifest(repo);rows.append(row('checkout','INFO',rev))
        except (OSError,ValueError,subprocess.CalledProcessError): rows.append(row('checkout','UNVERIFIED','clean Retail checkout unavailable'))
    else:rows.append(row('checkout','UNVERIFIED','no clean Retail checkout supplied'))
    paths=list(PAGES) if mode=='monthly' else ['/', '/app/', '/app/gift/']
    routes={**{u:301 for u in REDIRECTS},**{BASE+p:200 for p in paths+[SECURITY_PATH,'/bitcoin/price-usd']},BASE+'/app/bc1q21-review-missing-file.txt':404}
    def fetch_route(spec):
        url,expected=spec; out=[]; refs=[]
        try:
            code,h,body=retrieve(url,routes);path=urlsplit(url).path
            out.append(check(url+' status',code==expected,code))
            if url in REDIRECTS:out.append(check(url+' redirect',len(h.get('location',[]))==1 and urljoin(url,value(h,'location'))==REDIRECTS[url],value(h,'location')))
            if url.startswith('https:'):out.append(check(url+' HSTS',hsts_ok(h,url.startswith('https://bc1q21.com/')),h.get('strict-transport-security',[])))
            if url==SECURITY_URL:
                if code==200:out.extend(security_txt_rows(body,h,now))
                else:out.extend(row(url+' '+k,'UNVERIFIED','disclosure endpoint unavailable') for k in ('MIME','profile','expiry'))
            if url==BASE+path and path in PAGES:
                if code!=200:
                    out.append(row(url+' page controls','UNVERIFIED','page unavailable'))
                    return out,refs
                app=path.startswith('/app/')
                csp=value(h,'content-security-policy');out.append(check(url+' CSP',csp_ok(h,app),csp))
                for k,want in {'x-content-type-options':'nosniff','x-frame-options':'DENY','referrer-policy':'no-referrer'}.items():out.append(check(url+' '+k,h.get(k)==[want],h.get(k,[])))
                out.append(check(url+' permissions',len(h.get('permissions-policy',[]))==1 and all(x in value(h,'permissions-policy') for x in ('camera=()','microphone=()','geolocation=()')),value(h,'permissions-policy')))
                out.append(check(url+' cache',len(h.get('cache-control',[]))==1 and 'no-store' in [x.strip().lower() for x in value(h,'cache-control').split(',')],value(h,'cache-control')))
                if app:
                    expected_isolation={'cross-origin-opener-policy':'same-origin','cross-origin-resource-policy':'same-origin'}
                    if path.startswith('/app/gift/'):expected_isolation['cross-origin-embedder-policy']='require-corp'
                    for k,want in expected_isolation.items():out.append(check(url+' '+k,h.get(k)==[want],h.get(k,[])))
                p=Assets();p.feed(body.decode('utf-8'));out.append(row(url+' entry sha256','INFO',hashlib.sha256(body).hexdigest()))
                if rev:out.append(check(url+' checkout bytes',body==git(repo,'show',rev+':'+PAGES[path]),'exact byte comparison','WARN'))
                else:out.append(row(url+' checkout bytes','UNVERIFIED','no trusted checkout'))
                if p.base:out.append(row(url+' base URL','UNVERIFIED','asset resolution not approved'))
                groups={}
                for typ,src,sri in p.refs:
                    target=urljoin(url,src)
                    groups.setdefault((typ,target),[]).append(sri)
                for (typ,target),declarations in sorted(groups.items()):
                    allowed=target in known or target==JQUERY
                    same=urlsplit(target).scheme=='https' and urlsplit(target).netloc==HOST
                    missing=any(not sri for sri in declarations)
                    key=asset_identity(url,typ,target)
                    status='FAIL' if app and (not same or missing) else ('WARN' if missing else 'INFO')
                    out.append(row(key,status,{'source_sha256':hashlib.sha256(target.encode()).hexdigest(),
                        'same_origin':same,'occurrences':len(declarations),
                        'integrity_declarations':sorted(sri or '' for sri in declarations)}))
                    if mode=='monthly':
                        if allowed and not p.base:
                            refs.extend((target,sri) for sri in set(declarations))
                        else:out.append(row(key+' verification','UNVERIFIED','asset not on approved manifest or base URL unresolved'))
            if path in ('/bitcoin/price-usd','/app/bc1q21-review-missing-file.txt'):
                out.append(check(url+' cache','no-store' in [x.strip().lower() for x in value(h,'cache-control').split(',')],value(h,'cache-control')))
        except (OSError,ValueError,subprocess.CalledProcessError) as e:
            out.append(row(url+' retrieval','UNVERIFIED',type(e).__name__))
            if url==SECURITY_URL:
                present={r['check'] for r in out}
                out.extend(row(url+' '+k,'UNVERIFIED','disclosure retrieval failed') for k in ('MIME','profile','expiry') if url+' '+k not in present)
        return out,refs
    with ThreadPoolExecutor(max_workers=3) as pool:
        for out,refs in pool.map(fetch_route,routes.items()):
            rows.extend(out)
            for url,sri in refs:assets.setdefault(url,set()).add(sri)
        rows.extend(pool.map(dns_check,DNS))
        rows.extend(pool.map(lambda v:tls_check(*v),[(h,v) for h in ('bc1q21.com',HOST) for v in (ssl.TLSVersion.TLSv1_2,ssl.TLSVersion.TLSv1_3)]))
        if mode=='monthly':
            if not rev:rows.append(row('monthly asset manifest','UNVERIFIED','clean Retail checkout required'))
            def asset(spec):
                url,tokens=spec
                try:
                    status,_,body=retrieve(url,assets)
                    ok=status==200 and all(matches(body,t) for t in tokens if t)
                    if url==JQUERY:ok=ok and matches(body,JQUERY_SRI)
                    elif rev:ok=ok and body==git(repo,'show',rev+':'+known[url])
                    return check('asset digest '+url,ok,{'content_sha256':hashlib.sha256(body).hexdigest(),'declared_pins':sum(bool(t) for t in tokens),'expected_bytes':True})
                except (OSError,ValueError,subprocess.CalledProcessError) as e:return row('asset digest '+url,'UNVERIFIED',type(e).__name__)
            if len(assets)>MAX_ASSETS:rows.append(row('asset budget','UNVERIFIED','asset cap exceeded'))
            else:rows.extend(pool.map(asset,sorted(assets.items())))
    if mode=='monthly' and rev:
        try:
            counts=dict(Counter(r[2] for r in audit(repo)))
            status='FAIL' if counts.get('digest-mismatch') or counts.get('missing-file') else 'UNVERIFIED' if any(counts.get(x) for x in ('unavailable','external-pinned-unverified','csp-not-verified')) else 'WARN' if any(counts.get(x) for x in ('missing-integrity','external-unpinned')) else 'PASS'
            rows.append(row('local SRI inventory',status,counts))
        except (OSError,ValueError):rows.append(row('local SRI inventory','UNVERIFIED','local inventory failed'))
    rows.extend(manual_rows(mode,material_change))
    return rows

def self_test():
    assert hsts_ok({'strict-transport-security':['max-age=63072000']},True)
    assert not hsts_ok({'strict-transport-security':['max-age=63072000']},False)
    assert not hsts_ok({'strict-transport-security':['max-age=63072000','max-age=0']},True)
    assert hsts_ok({'strict-transport-security':['max-age=63072000; includeSubDomains; preload']},False)
    now=dt.datetime(2026,12,17,tzinfo=dt.timezone.utc)
    good=(f'Contact: {SECURITY_CONTACT}\nExpires: 2027-03-17T00:00:00Z\nCanonical: {SECURITY_URL}\nPreferred-Languages: en\n').encode()
    assert security_txt_ok(good,now) and not security_txt_ok(good,now.replace(year=2028))
    try:retrieve('https://example.invalid/',set());raise AssertionError('unapproved URL accepted')
    except ValueError:pass
    print('PASS: HSTS, duplicate headers, expiry and request allowlist')

def json_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result

def read_baseline(path,mode):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o077:raise ValueError('baseline must be owner-only regular file')
        raw=f.read(10_000_001)
    if len(raw)>10_000_000:raise ValueError('baseline too large')
    previous=json.loads(raw,object_pairs_hook=json_object,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
    validate_baseline(previous,mode)
    return previous,hashlib.sha256(raw).hexdigest()

def open_private_directory(output,repo):
    if os.name!='posix':raise ValueError('private reporting requires POSIX permission enforcement')
    if not output.is_absolute():raise ValueError('use an absolute private output path')
    parent=output.parent.resolve(strict=True)
    if output.resolve().is_relative_to(Path(__file__).resolve().parents[1]) or (repo and output.resolve().is_relative_to(repo.resolve())):
        raise ValueError('store private reports outside the checkout')
    inside=subprocess.run(['git','-C',str(parent),'rev-parse','--is-inside-work-tree'],capture_output=True,text=True)
    if inside.returncode==0 and inside.stdout.strip()=='true':raise ValueError('store private reports outside all Git worktrees')
    fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    st=os.fstat(fd)
    if st.st_uid!=os.getuid() or st.st_mode & 0o077:
        os.close(fd);raise ValueError('output directory must be owned by current user, mode 0700')
    try:
        os.stat(output.name,dir_fd=fd,follow_symlinks=False)
    except FileNotFoundError:return fd
    except Exception:
        os.close(fd);raise
    os.close(fd);raise ValueError('refusing to overwrite existing report')

def write_report(fd,name,report):
    encoded=(json.dumps(report,indent=2,allow_nan=False,ensure_ascii=True)+'\n').encode()
    if len(encoded)>10_000_000:raise ValueError('report exceeds safety limit')
    dest=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
    with os.fdopen(dest,'wb') as f:
        os.fchmod(f.fileno(),0o600);f.write(encoded);f.flush();os.fsync(f.fileno())

def build_report(mode,rows,previous=None,baseline_hash=None,now=None):
    index_rows(rows)
    report={'version':VERSION,'mode':mode,'utc':(now or dt.datetime.now(dt.timezone.utc)).isoformat(),
        'results':rows,'counts':dict(Counter(r['status'] for r in rows))}
    report['baseline_comparison']={'status':'COMPARED' if previous else 'NOT_PROVIDED',
        'baseline_sha256':baseline_hash,'baseline_utc':previous['utc'] if previous else None}
    report['changes']=compare(previous,rows,mode) if previous else []
    report['change_counts']=dict(Counter(r['kind'] for r in report['changes']))
    return report

def result_code(report):
    if any(r['status'] in ('FAIL','UNVERIFIED') for r in report['results']) or report['change_counts'].get('REGRESSION'):return 1
    if report['baseline_comparison']['status']!='COMPARED' or report['changes'] or any(r['status'] in ('WARN','MANUAL_DUE') for r in report['results']):return 2
    return 0

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=('weekly','monthly'),default='weekly');p.add_argument('--repo',type=Path);p.add_argument('--baseline',type=Path);p.add_argument('--output',type=Path);p.add_argument('--self-test',action='store_true');p.add_argument('--material-change',action='store_true',help='Mark lifecycle evidence due after material change');a=p.parse_args(argv)
    if a.self_test:self_test();return 0
    if not a.output:p.error('--output is required for a private review report')
    fd=None
    try:
        fd=open_private_directory(a.output,a.repo)
        prev,digest=read_baseline(a.baseline,a.mode) if a.baseline else (None,None)
        report=build_report(a.mode,run(a.mode,a.repo,a.material_change),prev,digest)
        write_report(fd,a.output.name,report)
    except (OSError,ValueError,KeyError,TypeError):
        print('Review stopped: invalid private location, baseline or report; no trustworthy verdict',file=sys.stderr)
        return 1
    finally:
        if fd is not None:os.close(fd)
    print('Private review written; counts:',report['counts'],'baseline:',report['baseline_comparison']['status'],'changes:',report['change_counts'])
    return result_code(report)

if __name__=='__main__':raise SystemExit(main())
