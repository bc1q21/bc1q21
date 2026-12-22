#!/usr/bin/env python3
"""Split full nginx reference into a loopback-only, TLS-verified temporary fixture."""
import contextlib
from http.client import HTTPResponse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
class Stub(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        status=404 if self.path=='/bitcoin/synthetic-missing' else 200
        self.send_response(status);self.send_header('Content-Type','application/json');self.end_headers()
        self.wfile.write(b'{"source":"fixture","stale":false}')
    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length','0')))
        self.send_response(200);self.end_headers();self.wfile.write(b'fixture')

def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));return s.getsockname()[1]

def main():
    nginx=shutil.which('nginx')
    if not nginx:raise RuntimeError('nginx unavailable')
    ref=(ROOT/'infrastructure/nginx/bc1q21.conf').read_text()
    with tempfile.TemporaryDirectory(prefix='retail-nginx-') as td:
        t=Path(td);(t/'logs').mkdir();(t/'site').symlink_to(ROOT/'Website',target_is_directory=True);(t/'app').symlink_to(ROOT/'Frontend',target_is_directory=True)
        acme=t/'certbot/.well-known/acme-challenge';acme.mkdir(parents=True);(acme/'fixture').write_text('acme fixture')
        # Generate a private temporary CA/trust anchor and a fixture server certificate.
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=bc1q21 local fixture CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign','-addext','subjectKeyIdentifier=hash','-keyout',str(t/'ca.key'),'-out',str(t/'ca.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(['openssl','req','-newkey','rsa:2048','-nodes','-subj','/CN=www.bc1q21.com','-keyout',str(t/'server.key'),'-out',str(t/'server.csr')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        (t/'extensions').write_text('subjectAltName=DNS:bc1q21.com,DNS:www.bc1q21.com\nextendedKeyUsage=serverAuth\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n')
        subprocess.run(['openssl','x509','-req','-in',str(t/'server.csr'),'-CA',str(t/'ca.pem'),'-CAkey',str(t/'ca.key'),'-CAcreateserial','-days','1','-extfile',str(t/'extensions'),'-out',str(t/'server.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        stub=ThreadingHTTPServer(('127.0.0.1',0),Stub);threading.Thread(target=stub.serve_forever,daemon=True).start()
        http,https=free_port(),free_port()
        while https==http:https=free_port()
        zones=re.findall(r'^limit_req_zone [^\n]+;',ref,re.M)
        assert len(zones)==4
        origin_maps=re.findall(r'^map [^\n]+ \{.*?^\}',ref,re.M|re.S)
        assert len(origin_maps)==2
        origin_map='\n'.join(origin_maps)
        site=re.sub(r'^limit_req_zone [^\n]+;\n','',ref,flags=re.M)
        for mapping in origin_maps:site=site.replace(mapping,'')
        replacements={'listen 80;':f'listen 127.0.0.1:{http};','listen 443 ssl http2;':f'listen 127.0.0.1:{https} ssl http2;',
            '/etc/letsencrypt/live/bc1q21.com/fullchain.pem':str(t/'server.pem'),'/etc/letsencrypt/live/bc1q21.com/privkey.pem':str(t/'server.key'),
            '/var/www/bc1q21/site':str(t/'site'),'/var/www/bc1q21':str(t),'/var/www/certbot':str(t/'certbot'),
            'http://127.0.0.1:8000/':f'http://127.0.0.1:{stub.server_port}/'}
        for old,new in replacements.items():
            assert old in site
            site=site.replace(old,new)
        (t/'site.conf').write_text(site)
        mime=Path('/etc/nginx/mime.types')
        if mime.exists():mime_line=f'include {mime};'
        else:mime_line='types { text/html html; text/css css; text/plain txt; application/javascript js; application/pdf pdf; }'
        (t/'nginx.conf').write_text(f'pid {t}/nginx.pid; error_log {t}/logs/error.log; worker_processes 1; events {{ worker_connections 128; }} http {{ {mime_line} default_type application/octet-stream; access_log off; client_body_temp_path '+str(t/'client_temp')+'; proxy_temp_path '+str(t/'proxy_temp')+'; fastcgi_temp_path '+str(t/'fastcgi_temp')+'; uwsgi_temp_path '+str(t/'uwsgi_temp')+'; scgi_temp_path '+str(t/'scgi_temp')+'; '+ ' '.join(zones)+' '+origin_map+f' include {t}/site.conf; }}')
        cmd=[nginx,'-p',str(t)+'/', '-c',str(t/'nginx.conf')]
        subprocess.run(cmd+['-t'],check=True)
        proc=subprocess.Popen(cmd+['-g','daemon off;'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        full='max-age=63072000; includeSubDomains; preload'
        ctx=ssl.create_default_context(cafile=str(t/'ca.pem'))
        def request(host,path,tls=True,method='GET',body=None,extra_headers=''):
            # Connect only to loopback, with actual fixture hostname in TLS SNI,
            # verified against the explicitly trusted temporary CA.
            with socket.create_connection(('127.0.0.1',https if tls else http),timeout=5) as raw:
                sock=ctx.wrap_socket(raw,server_hostname=host) if tls else raw
                with contextlib.closing(sock):
                    payload=body or b''
                    sock.sendall(f'{method} {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nContent-Length: {len(payload)}\r\n{extra_headers}\r\n'.encode()+payload)
                    r=HTTPResponse(sock);r.begin();data=r.read()
                    return r.status,r.headers,data
        try:
            for _ in range(60):
                try:request('www.bc1q21.com','/',False);break
                except OSError:time.sleep(.1)
            else:raise AssertionError('loopback fixture did not start')
            count=0
            def expect(host,path,status,hsts=None,location=None,tls=True,headers=(),method='GET',body=None):
                nonlocal count
                code,h,b=request(host,path,tls,method,body)
                assert code==status,(path,code,status)
                assert (h.get_all('Strict-Transport-Security') or [])==([hsts] if hsts else []),(path,'HSTS')
                if location:assert h['Location']==location,(path,'Location')
                for k,v in headers:assert h.get_all(k)==[v],(path,k)
                count+=1
                return h,b
            for host in ('bc1q21.com','www.bc1q21.com'):
                expect(host,'/faq.html?fixture=1',301,location='https://www.bc1q21.com/faq.html?fixture=1',tls=False)
                _,b=expect(host,'/.well-known/acme-challenge/fixture',200,tls=False);assert b==b'acme fixture'
            expect('bc1q21.com','/faq.html?fixture=1',301,'max-age=63072000','https://www.bc1q21.com/faq.html?fixture=1')
            for path in ('/app','/app/gift'):
                expect('www.bc1q21.com',path+'?fixture=1',301,full,f'https://www.bc1q21.com:{https}{path}/')
            common=(('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer'))
            for path,status in (('/',200),('/faq.html',200),('/app/',200),('/app/gift/',200),('/app/fixture-missing.txt',404),('/fixture-missing.txt',404)):
                h,_=expect('www.bc1q21.com',path,status,full,headers=common)
                assert len(h.get_all('Content-Security-Policy'))==1 and "'unsafe-eval'" not in h['Content-Security-Policy']
                assert 'no-store' in h['Cache-Control']
                if path.startswith('/app/'): assert h['Cross-Origin-Opener-Policy']=='same-origin'
                if path.startswith('/app/gift/'):assert h['Cross-Origin-Embedder-Policy']=='require-corp'
            disclosure='/.well-known/security.txt'
            expect('bc1q21.com',disclosure,301,'max-age=63072000','https://www.bc1q21.com'+disclosure)
            expect('www.bc1q21.com',disclosure,301,location='https://www.bc1q21.com'+disclosure,tls=False)
            h,txt=expect('www.bc1q21.com',disclosure,200,full,headers=common)
            assert txt==(ROOT/'Website/.well-known/security.txt').read_bytes()
            assert h['Content-Type'].lower()=='text/plain; charset=utf-8' and 'no-store' in h['Cache-Control']
            import sys
            sys.path.insert(0,str(ROOT/'scripts'))
            from bc1q21_review import security_txt_rows
            import datetime as dt
            assert all(x['status']=='PASS' for x in security_txt_rows(txt,{'content-type':h.get_all('Content-Type')},dt.datetime.now(dt.timezone.utc)))
            h,pdf=expect('www.bc1q21.com','/doc/bc1q21_disclaimers.pdf',200,full)
            assert pdf==(ROOT/'Website/doc/bc1q21_disclaimers.pdf').read_bytes() and h['Content-Type'].split(';')[0]=='application/pdf'
            assert "frame-ancestors 'self'" in h['Content-Security-Policy']
            for path,status in (('/bitcoin/price-usd',200),('/bitcoin/synthetic-missing',404)):
                h,_=expect('www.bc1q21.com',path,status,full);assert 'no-store' in h['Cache-Control']
            expect('www.bc1q21.com','/bitcoin/csp-report',200,full,method='POST',body=b'{}')
            expect('www.bc1q21.com','/bitcoin/csp-report',413,full,method='POST',body=b'x'*17000)
            for path in ('/bitcoin/scan-utxos','/bitcoin/getblockchaininfo'):
                expect('www.bc1q21.com',path,410,full)
            status,_,_=request('www.bc1q21.com','/bitcoin/contact',method='POST',body=b'fixture',extra_headers='Origin: https://invalid.example\r\n')
            assert status==403
            for _ in range(3):
                expect('www.bc1q21.com','/bitcoin/contact',200,full,method='POST',body=b'fixture')
            h,b=expect('www.bc1q21.com','/bitcoin/contact',429,full,method='POST',body=b'fixture')
            assert h['Retry-After']=='60' and b'Too many requests' in b
            # TLS verification is not bypassed; both versions must negotiate.
            for v in (ssl.TLSVersion.TLSv1_2,ssl.TLSVersion.TLSv1_3):
                ctx.minimum_version=ctx.maximum_version=v
                expect('www.bc1q21.com','/',200,full)
                ctx.maximum_version=ssl.TLSVersion.MAXIMUM_SUPPORTED;ctx.minimum_version=ssl.TLSVersion.MINIMUM_SUPPORTED
            print('PASS: full split configuration; verified loopback TLS and',count,'HTTP assertions')
        finally:
            proc.terminate();proc.wait(timeout=10);stub.shutdown();stub.server_close()

if __name__=='__main__':main()
