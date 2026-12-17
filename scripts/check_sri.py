#!/usr/bin/env python3
"""Report-only Retail HTML SRI inventory; does not rewrite hashes or fetch URLs."""
import argparse
import base64
from collections import Counter
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import tempfile
from urllib.parse import unquote, urljoin, urlsplit

HOST = 'www.bc1q21.com'
ROOTS = ('Website', 'Frontend', 'Offline')
ALGS = ('sha256', 'sha384', 'sha512')

class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.inline = 0
        self.base = False
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'base': self.base = True
        if tag == 'script' and not a.get('src'): self.inline += 1
        if tag == 'script' and a.get('src'):
            self.refs.append(('script', a['src'], a.get('integrity')))
        if tag == 'link' and a.get('href'):
            for rel in ('stylesheet', 'modulepreload'):
                if rel in (a.get('rel') or '').lower().split():
                    self.refs.append((rel, a['href'], a.get('integrity')))

def matches(data, integrity):
    tokens = [t.partition('-') for t in integrity.split()]
    tokens = [(a, d) for a, sep, d in tokens if sep and a in ALGS]
    if not tokens: return False
    strongest = max(ALGS.index(a) for a, _ in tokens)
    return any(ALGS.index(a) == strongest and
               base64.b64encode(hashlib.new(a, data).digest()).decode() == d
               for a, d in tokens)

def resolve(repo, page, src):
    root = page.relative_to(repo).parts[0]
    rel = page.relative_to(repo / root).as_posix()
    prefix = {'Website':'/', 'Frontend':'/app/', 'Offline':'/offline-fixture/'}[root]
    raw = urlsplit(src)
    if raw.username or raw.password or raw.port: return None
    if root == 'Offline' and (raw.scheme or raw.netloc or src.startswith('/')): return None
    url = urlsplit(urljoin('https://' + HOST + prefix + rel, src))
    if url.scheme != 'https' or url.netloc != HOST: return None
    path = unquote(url.path)
    if root == 'Offline':
        if not path.startswith(prefix): raise ValueError('offline path escape')
        target = repo / root / path[len(prefix):]
    elif path.startswith('/app/'):
        target = repo / 'Frontend' / path[5:]
    elif path.startswith('/bitcoin/') or path.startswith('/offline-fixture/'):
        return None
    else:
        target = repo / 'Website' / path.lstrip('/')
    target = target.resolve()
    if not any(target.is_relative_to(repo / r) for r in ROOTS):
        raise ValueError('asset path escape')
    return target

def audit(repo):
    repo = repo.resolve()
    rows = []
    def add(page, typ, status): rows.append((str(page.relative_to(repo)), typ, status))
    for root in ROOTS:
        pages = sorted((repo / root).rglob('*.html'))
        if not pages: rows.append((root, 'inventory', 'unavailable'))
        for page in pages:
            if not page.resolve().is_relative_to(repo / root):
                add(page, 'page', 'unavailable'); continue
            p = Assets()
            p.feed(page.read_text(encoding='utf-8'))
            add(page, 'page', 'inventoried')
            for _ in range(p.inline): add(page, 'inline-script', 'csp-not-verified')
            for typ, src, sri in p.refs:
                try:
                    if p.base: raise ValueError('base URL not evaluated')
                    target = resolve(repo, page, src)
                    if target is None: status = 'external-pinned-unverified' if sri else 'external-unpinned'
                    elif not target.is_file(): status = 'missing-file'
                    elif not sri: status = 'missing-integrity'
                    elif matches(target.read_bytes(), sri): status = 'digest-match'
                    else: status = 'digest-mismatch'
                except (OSError, ValueError): status = 'unavailable'
                add(page, typ, status)
    return rows

def self_test():
    with tempfile.TemporaryDirectory() as t:
        repo = Path(t)
        for root in ROOTS: (repo / root).mkdir()
        data = b'fixture'; token = 'sha384-' + base64.b64encode(hashlib.sha384(data).digest()).decode()
        (repo / 'Frontend' / 'x.js').write_bytes(data)
        (repo / 'Frontend' / 'index.html').write_text(f'<script src="/app/x.js" integrity="{token}"></script><link rel="modulepreload" href="x.js" integrity="{token}">')
        (repo / 'Website' / 'index.html').write_text('<script src="https://example.invalid/x.js"></script>')
        (repo / 'Offline' / 'index.html').write_text('<script>0</script>')
        c = Counter(r[2] for r in audit(repo))
        assert c['digest-match'] == 2 and c['external-unpinned'] == 1 and c['csp-not-verified'] == 1
        (repo / 'Frontend' / 'x.js').write_bytes(b'tampered')
        assert Counter(r[2] for r in audit(repo))['digest-mismatch'] == 2
        assert not matches(data, token + ' sha512-invalid')
        assert not matches(data, 'sha384-invalid')
        (repo / 'Frontend' / 'x.js').unlink()
        assert Counter(r[2] for r in audit(repo))['missing-file'] == 2
    print('PASS: matching, tampered, strongest hash, external, inline, missing asset fixtures')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--self-test', action='store_true')
    p.add_argument('--details', action='store_true', help='Private terminal only; never use in public CI')
    a = p.parse_args()
    if a.self_test: self_test(); return
    rows = audit(a.repo)
    if a.details:
        for row in rows: print(*row, sep=' | ')
    print('Report-only inventory:', dict(sorted(Counter(r[2] for r in rows).items())))
    print('No gate: external bytes, runtime imports, inline CSP hashes and browser enforcement require separate verification.')

if __name__ == '__main__': main()
