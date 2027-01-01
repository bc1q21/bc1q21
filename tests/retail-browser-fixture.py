#!/usr/bin/env python3
"""Offline synthetic Chromium regression. Every request intercepted; no TLS override."""
import mimetypes
import hashlib
import base64
from collections import Counter
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
BASE='https://www.bc1q21.com'
CONF=(ROOT/'infrastructure/nginx/bc1q21.conf').read_text()
POLICIES=re.findall(r'add_header Content-Security-Policy "([^"]+)" always;',CONF)
assert len(POLICIES)==4
PAGES=('/', '/faq.html','/claim-without-bc1q21.html','/privacy-policy.html','/terms-of-use.html','/security.html','/active-projects.html','/docs/','/404.html')

ORIGINAL_JQUERY='https://d3e54v103j8qbb.cloudfront.net/js/jquery-3.5.1.min.dc5e7f18c8.js?site=686e9378494e607ddff5fab9'
JQUERY_DIGEST='f7f6a5894f1d19ddad6fa392b2ece2c5e578cbf7da4ea805b6885eb6985b6e3d'
LEGACY={'active-projects.html','docs/index.html'}
PINNED=('css/normalize.css','css/webflow.css','css/bc1q21-com-smart-contract-giving.webflow.css','js/webflow.js')

def approved_homepage(source):
    """Render the historical homepage with only PR #96's exact Keys line."""
    old=b'                  <p class="paragraph large">Create the gift&#x27;s keys in your computer, you alone are able to access these keys.<br></p>\n'
    new=b'                 <p class="paragraph large">Your keys are generated under your control. You retain full ownership and control of your private keys, never entrusting them to bc1q21.<br></p>\n'
    lines=source.splitlines(keepends=True)
    assert lines.count(old)==1, 'unexpected historical Keys paragraph'
    lines[lines.index(old)]=new
    return b''.join(lines)

def historical_source_equivalence(old,new):
    """Exact source identity except the approved integrity attributes and
    identical pinned jQuery location, the disclosure file and Keys wording."""
    original={p.relative_to(old).as_posix() for p in old.rglob('*') if p.is_file()}
    candidate={p.relative_to(new).as_posix() for p in new.rglob('*') if p.is_file()}
    assert candidate-original=={'.well-known/security.txt','js/jquery-3.5.1.min.js','js/jquery-LICENSE.txt','js/jquery-PROVENANCE.md'}
    assert original<=candidate
    assert hashlib.sha256((new/'js/jquery-3.5.1.min.js').read_bytes()).hexdigest()==JQUERY_DIGEST
    for file in sorted(original):
        a,b=(old/file).read_bytes(),(new/file).read_bytes()
        if file.endswith('.html') and file not in LEGACY:
            if file=='index.html':a=approved_homepage(a)
            expected=a.decode('utf-8')
            for asset in PINNED:
                token='sha384-'+base64.b64encode(hashlib.sha384((old/asset).read_bytes()).digest()).decode()
                pattern=r'(<(?:link|script)\b[^>]*(?:href|src)="'+re.escape(asset)+r'"[^>]*)(>)'
                expected,n=re.subn(pattern,lambda m:m[1]+' integrity="'+token+'"'+m[2],expected)
                assert n==1
            assert expected.count(ORIGINAL_JQUERY)==1
            expected=expected.replace(ORIGINAL_JQUERY,'js/jquery-3.5.1.min.js').encode()
            assert b==expected,'unexpected markup difference'
        else:assert a==b,'unexpected non-maintenance source change'
    print('PASS: frozen historical security-maintenance source proof (approved Keys line, exact SRI additions, byte-identical jQuery relocation, legacy files preserved)')


def check_approved_source(expected,candidate):
    """Require exact website inventory and bytes from an independently assembled
    approved reference. Never construct expectations from the candidate."""
    def inventory(root):
        files={}
        for path in root.rglob('*'):
            assert not path.is_symlink(), f'unexpected symbolic link: {path.relative_to(root)}'
            if path.is_file():
                files[path.relative_to(root).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
        return files
    approved=inventory(expected)
    actual=inventory(candidate)
    assert approved, 'approved website reference is empty'
    missing=sorted(approved.keys()-actual.keys())
    added=sorted(actual.keys()-approved.keys())
    changed=sorted(name for name in approved.keys() & actual.keys() if approved[name]!=actual[name])
    assert not (missing or added or changed), f'unapproved Website changes: added={added}, missing={missing}, modified={changed}'
    assert hashlib.sha256((candidate/'js/jquery-3.5.1.min.js').read_bytes()).hexdigest()==JQUERY_DIGEST, 'vendored jQuery digest changed'
    print(f'PASS: exact approved website inventory and bytes ({len(approved)} files)')

def check_approved_source_negative():
    """Show that added, deleted and altered files cannot silently pass."""
    with TemporaryDirectory() as tmp:
        approved=Path(tmp)/'approved'
        candidate=Path(tmp)/'candidate'
        approved.mkdir();candidate.mkdir()
        for root in (approved,candidate):
            (root/'index.html').write_bytes(b'approved content')
        def rejects(expected_message):
            try:
                check_approved_source(approved,candidate)
            except AssertionError as exc:
                assert expected_message in str(exc), str(exc)
                return
            raise AssertionError('unapproved source change was accepted')
        (candidate/'extra.js').write_bytes(b'unapproved script')
        rejects("added=['extra.js']")
        (candidate/'extra.js').unlink()
        (candidate/'index.html').unlink()
        rejects("missing=['index.html']")
        (candidate/'index.html').write_bytes(b'tampered content')
        rejects("modified=['index.html']")
    print('PASS: source comparison rejects unexpected additions, deletions and byte changes')

def static_path(path,website):
    if path.startswith('/app/'):
        folder=ROOT/'Frontend'; rel=path[5:]
    else:
        folder=website; rel=path.lstrip('/')
    p=(folder/rel).resolve()
    if p.is_dir(): p=p/'index.html'
    if p.is_relative_to(folder.resolve()) and p.is_file():return p
    return None

def check_product_actions(page, viewport):
    expected=[
        ('Time-Lock Bitcoin','https://www.bc1q21.com/app/','rgb(255, 165, 0)','rgb(0, 0, 0)'),
        ('Fundraiser','https://fundraiser.bc1q21.com/web/index.html','rgb(255, 255, 255)','rgb(54, 91, 110)'),
        ('Professional','https://professional.bc1q21.com','rgb(86, 95, 102)','rgb(255, 255, 255)'),
    ]
    def check_group(group, horizontal):
        group.scroll_into_view_if_needed()
        page.wait_for_timeout(650)
        items=group.locator(':scope > .product-choice > a').evaluate_all("""els=>els.map(a=>{
            const r=a.getBoundingClientRect(),s=getComputedStyle(a);
            return {text:a.textContent.trim(),href:a.getAttribute('href'),
                x:r.x,y:r.y,w:r.width,h:r.height,bg:s.backgroundColor,
                color:s.color,radius:parseFloat(s.borderTopLeftRadius),
                clipped:a.scrollWidth>a.clientWidth+1}
        })""")
        assert [(a['text'],a['href'],a['bg'],a['color']) for a in items]==expected,items
        for a in items:
            assert round(a['h'],2)>=44 and a['radius']>=22 and not a['clipped'],a
            assert a['x']>=-1 and a['x']+a['w']<=viewport['width']+1,a
            assert abs(a['w']-items[0]['w'])<2 and abs(a['h']-items[0]['h'])<2,items
        for a,b in zip(items,items[1:]):
            if horizontal:
                assert abs(a['y']-b['y'])<2 and b['x']>=a['x']+a['w']+8,items
            else:
                assert abs(a['x']-b['x'])<2 and b['y']>=a['y']+a['h']+8,items
    groups=page.locator('.hero-buttons-wrap.fundraiser-actions')
    assert groups.count()==2
    for group in groups.all():
        # Desktop and tablet switch based on available space in the actual
        # hero column; typical portrait phones must always stack.
        width=group.locator('..').evaluate('el=>el.getBoundingClientRect().width')
        if viewport['width']>=1280:assert width>=520,width
        if viewport['width']<=430:assert width<520,width
        check_group(group,width>=520)
    if viewport['width']<=991:
        page.evaluate('window.scrollTo(0,0)')
        page.wait_for_timeout(1100)
        page.locator('.burger-menu').click()
        page.wait_for_timeout(850)
        menu=page.locator('.mobile-menu')
        assert menu.is_visible()
        check_group(page.locator('.mobile-menu-actions'),False)
        box=menu.bounding_box()
        assert box and box['x']>=-1 and box['x']+box['width']<=viewport['width']+1,box
        page.locator('.burger-menu').click()
        menu.wait_for(state='hidden',timeout=3000)
    else:
        nav=page.locator('.navigation-menu')
        assert nav.is_visible() and nav.locator('a').count()==7
        for _,href,_,_ in expected:
            assert nav.locator(f'a[href="{href}"]').count()==1
    print(f"PASS: {viewport['width']}px home product actions, exact destinations, equal sizes, colors and responsive alignment")



PRODUCT_GUIDANCE=[
    ('Time-Lock Bitcoin','Personal Bitcoin Time-Locks','Personal gifting, education funding, scheduled allowances, budgeting and future savings goals.'),
    ('Fundraiser','Bitcoin Fundraising','Raise Bitcoin for families in need, emergencies, community projects, events and causes.'),
    ('Professional','Professional Legacy Planning','Estate planning, inheritances and long-term giving with air-gapped signing using Jade Plus.'),
]

def check_product_information(page,viewport,touch):
    assert page.locator('.product-choice').count()==9
    assert page.locator('.product-info-panel').count()==9
    ids=page.locator('.product-info-panel').evaluate_all('els=>els.map(el=>el.id)')
    assert len(set(ids))==9 and all(ids)
    assert page.locator('.product-info-panel:visible').count()==0
    assert page.evaluate("document.body.classList.contains('product-info-ready')")
    assert page.evaluate("matchMedia('(hover: hover) and (pointer: fine)').matches") != touch
    # Observe genuine clicks without leaving the isolated test environment. This
    # does not replace the independent exact link destination/geometry checks.
    page.evaluate("""() => {
        window.__productClicks=[];
        document.addEventListener('click', event => {
            const link=event.target.closest('.product-choice > a.button');
            if (link) { window.__productClicks.push(link.getAttribute('href')); event.preventDefault(); }
        }, true);
    }""")
    expected_links=[]
    def check_group(group):
        choices=group.locator(':scope > .product-choice')
        assert choices.count()==3
        for choice,(label,title,description) in zip(choices.all(),PRODUCT_GUIDANCE):
            anchor=choice.locator(':scope > a')
            toggle=choice.locator(':scope > button')
            panel=choice.locator(':scope > .product-info-panel')
            assert anchor.inner_text().strip()==label
            target=panel.get_attribute('id')
            assert anchor.get_attribute('aria-describedby')==target
            assert toggle.get_attribute('aria-controls')==target and toggle.get_attribute('aria-label')==f'About {label}'
            assert panel.get_attribute('role')=='tooltip'
            assert panel.locator('strong').text_content()==title
            assert panel.locator('span').text_content()==description
            assert panel.is_hidden()
            if touch:
                assert toggle.is_visible()
                toggle.scroll_into_view_if_needed()
                box=toggle.bounding_box()
                assert box and box['width']>=44 and box['height']>=44,box
                toggle.tap()
                assert panel.is_visible() and toggle.get_attribute('aria-expanded')=='true'
                assert page.url==BASE+'/' and page.evaluate('window.__productClicks.length')==len(expected_links)
                bounds=panel.bounding_box()
                assert bounds and bounds['x']>=-1 and bounds['x']+bounds['width']<=viewport['width']+1,bounds
                toggle.tap()
                assert panel.is_hidden() and toggle.get_attribute('aria-expanded')=='false'
                # Opening again and touching outside must dismiss without navigation.
                toggle.tap()
                assert panel.is_visible()
                page.touchscreen.tap(1,1)
                assert panel.is_hidden()
                anchor.tap()
            else:
                assert toggle.is_hidden()
                anchor.hover()
                assert panel.is_visible(),label
                bounds=panel.bounding_box()
                assert bounds and bounds['x']>=-1 and bounds['x']+bounds['width']<=viewport['width']+1,bounds
                panel.hover()
                assert panel.is_visible(),'bubble must remain open while hovered'
                page.keyboard.press('Escape')
                assert panel.is_hidden(),'Escape must dismiss guidance'
                page.mouse.move(1,1)
                anchor.focus()
                page.keyboard.press('Shift+Tab')
                page.keyboard.press('Tab')
                assert anchor.evaluate('el=>document.activeElement===el')
                assert panel.is_visible(),'keyboard focus must show guidance'
                page.keyboard.press('Escape')
                assert panel.is_hidden() and anchor.evaluate('el=>document.activeElement===el')
                anchor.click()
            expected_links.append(anchor.get_attribute('href'))
            assert page.evaluate('window.__productClicks')==expected_links
            assert page.url==BASE+'/'
            page.keyboard.press('Escape')
            page.evaluate('document.activeElement.blur()')
            page.mouse.move(1,1)
        assert page.locator('.product-info-panel:visible').count()==0
        # An already open bubble must not remain open when another is selected.
        a,b=choices.nth(0),choices.nth(1)
        if touch:
            a.locator('button').tap()
            assert a.locator('.product-info-panel').is_visible()
            b.locator('button').tap()
        else:
            a.locator('a').hover()
            assert a.locator('.product-info-panel').is_visible()
            b.locator('a').hover()
        assert a.locator('.product-info-panel').is_hidden()
        assert b.locator('.product-info-panel').is_visible()
        page.keyboard.press('Escape')
        assert page.locator('.product-info-panel:visible').count()==0
        page.mouse.move(1,1)
    for group in page.locator('.hero-buttons-wrap.fundraiser-actions').all():
        check_group(group)
    if viewport['width']<=991:
        page.evaluate('window.scrollTo(0,0)')
        page.wait_for_timeout(600)
        burger=page.locator('.burger-menu')
        if touch:burger.tap()
        else:burger.click()
        menu=page.locator('.mobile-menu')
        menu.wait_for(state='visible',timeout=3000)
        page.wait_for_timeout(850)
        check_group(page.locator('.mobile-menu-actions'))
        if touch:burger.tap()
        else:burger.click()
        menu.wait_for(state='hidden',timeout=3000)
    print(f"PASS: {viewport['width']}px {'touch disclosures' if touch else 'hover and keyboard guidance'}, exact descriptions, dismissal, separate direct links")

def run(browser,website,viewport,font_fixture,baseline=False,homepage_actions_only=False,historical_keys=False,touch=False):
    ctx=browser.new_context(viewport=viewport,service_workers='block',has_touch=touch,is_mobile=touch)
    denied=[]; internal=[]; contacts=[]; csp=[]; errors=[]; font_responses=[]; statuses=[]
    def respond(route):
        r=route.request;u=urlsplit(r.url)
        # Chromium's built-in PDF viewer loads browser-internal resources. This
        # is not an internet request. Categorize and block these exact origins;
        # all HTTP(S) requests remain intercepted.
        if (u.scheme,u.netloc) in {('chrome','resources'),
                ('chrome-extension','mhjfbmdgcfjbbpaeojofohoefgiehjai')}:
            internal.append(True)
            return route.abort()
        if u.scheme!='https' or u.netloc!='www.bc1q21.com':
            if r.url=='https://ajax.googleapis.com/ajax/libs/webfont/1.6.26/webfont.js':
                return route.fulfill(status=200,content_type='application/javascript',body="window.WebFont={load(){const l=document.createElement('link');l.rel='stylesheet';l.href='https://fonts.googleapis.com/fixture.css';document.head.appendChild(l)}};")
            if r.url=='https://fonts.googleapis.com/fixture.css':
                css=(font_fixture/'Website/css/local-fonts.css').read_text().replace('../fonts/','https://fonts.gstatic.com/')
                return route.fulfill(status=200,content_type='text/css',body=css)
            if u.scheme=='https' and u.netloc=='fonts.gstatic.com' and u.path in ('/Unbounded.ttf','/WorkSans.ttf','/WorkSans-Italic.ttf'):
                p=font_fixture/'Website/fonts'/Path(u.path).name
                if p.is_file():
                    font_responses.append(p.name)
                    return route.fulfill(status=200,headers={'access-control-allow-origin':'*','content-type':'font/ttf'},body=p.read_bytes())
            if r.url==ORIGINAL_JQUERY:
                return route.fulfill(status=200,headers={'access-control-allow-origin':'*','content-type':'application/javascript'},body=(ROOT/'Website/js/jquery-3.5.1.min.js').read_bytes())
            denied.append(('external',r.resource_type,u.scheme,hashlib.sha256(u.netloc.encode()).hexdigest()[:12]));return route.abort()
        path=u.path
        # Keep the creator acceptance flow independent of Chromium's privileged
        # built-in PDF viewer. The separate nginx fixture verifies the actual PDF
        # bytes, MIME and headers. This is not a PDF-rendering test.
        if path=='/doc/bc1q21_disclaimers.pdf':
            return route.fulfill(status=200,content_type='text/html',body='<p>Isolated disclaimer viewer fixture</p>')
        if path=='/bitcoin/csp-report':return route.fulfill(status=204)
        if path=='/bitcoin/contact' and r.method=='POST':
            contacts.append(True);return route.fulfill(status=200,content_type='text/html',body='<h1>Mock contact accepted</h1>')
        if path=='/bitcoin/price-usd':return route.fulfill(status=200,json={'btc_usd':100000,'source':'fixture','stale':False})
        if path=='/bitcoin/address/gift/txs':return route.fulfill(status=200,json=[])
        if path.startswith('/bitcoin/') or r.method!='GET':
            denied.append(('local',r.resource_type,r.method,hashlib.sha256(path.encode()).hexdigest()[:12]));return route.abort()
        p=static_path(path,website)
        if not p:return route.fulfill(status=404,body='not found')
        policy=POLICIES[2] if path.startswith('/app/gift/') else POLICIES[3] if path.startswith('/app/') else POLICIES[1] if path.startswith('/doc/') else POLICIES[0]
        headers={'content-security-policy':policy,'x-content-type-options':'nosniff','referrer-policy':'no-referrer'}
        mime=mimetypes.guess_type(str(p))[0] or 'application/octet-stream'
        if p.suffix=='.ttf':font_responses.append(p.name)
        body=p.read_bytes()
        # Let Chromium compute the expected wrapping without relaxing geometry checks.
        if historical_keys and p==website/'index.html':
            body=approved_homepage(body)
        return route.fulfill(status=200,headers={**headers,'content-type':mime},body=body)
    ctx.route('**/*',respond)
    page=ctx.new_page()
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('response',lambda response:statuses.append(response.status) if response.request.resource_type in ('script','stylesheet','font') and urlsplit(response.url).scheme in ('http','https') else None)
    page.add_init_script("window.__violations=[];document.addEventListener('securitypolicyviolation', e=>window.__violations.push([e.effectiveDirective,e.blockedURI]));")
    if homepage_actions_only:
        assert page.goto(BASE+'/',wait_until='load').status==200
        page.evaluate("""Promise.all([document.fonts.load('400 16px Unbounded'),document.fonts.load('400 16px "Work Sans"'),document.fonts.ready])""")
        page.wait_for_timeout(1200)
        assert page.evaluate("typeof window.jQuery === 'function' && !!window.Webflow")
        check_product_actions(page,viewport)
        check_product_information(page,viewport,touch)
        intro=page.locator('p.paragraph.large.intro')
        emphasis=intro.locator('strong').filter(has_text='Create gifts, fundraisers,')
        assert emphasis.count()==1 and emphasis.inner_text().strip()=='Create gifts, fundraisers,'
        assert emphasis.evaluate('el=>Number(getComputedStyle(el).fontWeight)>=600'), 'introductory gifts and fundraisers must remain bold'
        assert 'Create gifts, fundraisers, inheritances, charitable donations, and future payments that unlock on a date you choose.' in intro.inner_text()
        assert 'Time-lock Bitcoin today — to be released days, weeks, months, or even years from now.' in intro.inner_text()
        assert '1,000 sats — First Release' in intro.inner_text() and '250 sats — Each Additional Release' in intro.inner_text()
        assert intro.locator('a[href="https://youtu.be/ngfndWiL2tE"]').count()==1
        print(f"PASS: {viewport['width']}px updated introduction, bold gifts and fundraisers, unchanged pricing and video")
        assert not errors and all(x==200 for x in statuses),errors
        ctx.close()
        return
    measurements={}
    for path in PAGES:
        response=page.goto(BASE+path,wait_until='load');assert response.status==200
        page.evaluate("""Promise.all([document.fonts.load('400 16px Unbounded'),document.fonts.load('400 16px "Work Sans"'),document.fonts.ready])""")
        # Wait for Webflow entry interactions, then inspect real loaded faces.
        page.wait_for_timeout(650)
        assert page.evaluate("typeof window.jQuery === 'function' && window.jQuery.fn.jquery === '3.5.1' && !!window.Webflow"),'marketing runtime not initialized'
        face=page.evaluate("Array.from(document.fonts).filter(f=>f.status==='loaded').map(f=>f.family)")
        # Identical font-loading setup is deliberately retained. On the original
        # security page CSP may block the pre-existing inline WebFont invocation.
        box=page.locator('h1').first.bounding_box()
        assert box and box['width']>0 and box['height']>0
        csp.extend((path,d,u) for d,u in page.evaluate('window.__violations'))
        # Stable visual/style and content fingerprint. No masking CSS or runtime
        # style changes. Geometry must stabilize on successive observations.
        fingerprint_js="""() => {const h=document.querySelector('h1'),a=getComputedStyle(h),b=getComputedStyle(document.body);return {width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,head:h.getBoundingClientRect().height,heading:[a.fontFamily,a.fontSize,a.fontWeight,a.lineHeight,a.color],body:[b.fontFamily,b.fontSize,b.color,b.backgroundColor],text:document.body.innerText,links:Array.from(document.querySelectorAll('a')).map(x=>[x.getAttribute('href'),x.textContent]),fonts:Array.from(document.fonts).filter(x=>x.status==='loaded').map(x=>[x.family,x.weight,x.style]).sort()}}"""
        m=page.evaluate(fingerprint_js)
        for _ in range(10):
            page.wait_for_timeout(200);n=page.evaluate(fingerprint_js)
            if n==m:break
            m=n
        else:raise AssertionError('unstable controlled visual state')
        measurements[path]=m
    page.goto(BASE+'/',wait_until='load');page.evaluate("document.fonts.ready")
    page.wait_for_timeout(1200)
    link=page.locator('a[href="#contact-section"]').first
    if link.is_visible():link.click();page.wait_for_timeout(650)
    assert page.locator('#wf-form-Message').count()==1
    form=page.locator('#wf-form-Message');form.scroll_into_view_if_needed();page.wait_for_timeout(800)
    # Populate every required text field with synthetic data, submit only to mock.
    for inp in form.locator('input:not([type=submit]), textarea').all():
        inp.fill('fixture@example.invalid' if inp.get_attribute('type')=='email' else 'Synthetic fixture')
    form.locator('input[type=submit]').click()
    page.wait_for_timeout(450)
    assert contacts==[True],'contact did not reach synthetic endpoint'
    if not baseline:
        page.goto(BASE+'/app/',wait_until='load')
        check=page.locator('input[x-model="disclaimerAccepted"]')
        check.wait_for(state='visible',timeout=15000)
        nxt=page.locator('button.btn-primary').filter(has_text=re.compile('Continue|Next',re.I)).first
        assert nxt.is_disabled()
        check.check();page.wait_for_timeout(250)
        assert nxt.is_enabled()
        nxt.click()
        page.locator('input[type=number]:visible').first.wait_for(state='visible',timeout=10000)
        # Stop before entering any recovery material or funding a gift.
        page.goto(BASE+'/app/gift/',wait_until='load')
        page.get_by_placeholder('twelve words separated by spaces').wait_for(state='visible',timeout=15000)
        assert page.get_by_role('button',name='Validate recovery words').is_disabled()
        csp.extend(('/app/gift/',d,u) for d,u in page.evaluate('window.__violations'))
    ctx.close()
    return measurements,denied,csp,errors,font_responses,statuses,internal

def negative(browser):
    import base64,hashlib
    ctx=browser.new_context(service_workers='block')
    good=b'window.integrityFixture=true;'
    digest=base64.b64encode(hashlib.sha384(good).digest()).decode()
    def serve(route):
        u=urlsplit(route.request.url)
        if u.path=='/':
            return route.fulfill(status=200,content_type='text/html',
                headers={'content-security-policy':"default-src 'none'; script-src 'self'"},
                body=f'<script src="/good.js" integrity="sha384-{digest}"></script><script src="/bad.js" integrity="sha384-{digest}"></script><script>window.inlineFixture=true</script>')
        if u.path in ('/good.js','/bad.js'):
            return route.fulfill(status=200,content_type='application/javascript',
                body=good if u.path=='/good.js' else b'window.tamperFixture=true;')
        return route.abort()
    ctx.route('**/*',serve)
    p=ctx.new_page();p.goto('https://fixture.invalid/')
    assert p.evaluate('window.integrityFixture === true && !window.tamperFixture && !window.inlineFixture')
    ctx.close()
    print('PASS: browser rejects tampered SRI and unauthorized inline script')

def compare_browser_pair(browser,candidate,reference,viewport,font_fixture,historical=False):
    # On the historical pair only, render the previously approved Keys wording
    # into the original snapshot. Keep the original exact fingerprint comparison.
    # On the live candidate/reference pair, exercise the current creator and
    # recipient smoke flows once, without funding or exposing recovery material.
    m,denied,csp,errors,fonts,statuses,internal=run(browser,candidate,viewport,font_fixture,baseline=historical)
    m0,d0,c0,e0,f0,s0,i0=run(browser,reference,viewport,font_fixture,baseline=True,historical_keys=historical)
    label='Historical security maintenance' if historical else 'Current approved site'
    print(label,viewport['width'],'pages',len(m),'blocked requests',len(denied),'CSP events',len(csp),'page exceptions',len(errors),'mock font requests',len(fonts))
    print('Controlled baseline layout/content/style equality:',sum(m[k]==m0[k] for k in m),'/',len(m))
    assert not denied and not d0 and not errors and not e0 and all(x==200 for x in statuses+s0),'unexpected request or runtime exception'
    def known(events):
        return all((d=='font-src' and u.startswith('data')) or (path=='/security.html' and d=='script-src-elem' and u=='inline') for path,d,u in events)
    assert known(csp) and known(c0) and Counter(csp)==Counter(c0),'unexpected or changed CSP event'
    assert m==m0, f'{label}: controlled visual/content/state fingerprint differs'
    print(f'PASS: {label} {viewport["width"]}px exact controlled fingerprint and synthetic contact flow')

def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--historical-before',required=True,type=Path)
    parser.add_argument('--historical-after',required=True,type=Path)
    parser.add_argument('--approved-website',required=True,type=Path)
    parser.add_argument('--font-fixture',required=True,type=Path)
    args=parser.parse_args()
    before=args.historical_before.resolve()
    after=args.historical_after.resolve()
    approved=args.approved_website.resolve()
    font_fixture=args.font_fixture.resolve()
    assert len({before,after,approved,ROOT/'Website'})==4, 'reference directories must be distinct'
    historical_source_equivalence(before,after)
    check_approved_source_negative()
    check_approved_source(approved,ROOT/'Website')
    exe=Path('/usr/bin/google-chrome')
    if not exe.exists():exe=Path('/usr/bin/chromium')
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=str(exe) if exe.exists() else None,headless=True)
        negative(b)
        for width,height in ((1492,900),(1280,800),(1024,768),(430,932),(390,844),(320,568)):
            run(b,ROOT/'Website',{'width':width,'height':height},font_fixture,homepage_actions_only=True)
        for width,height in ((430,932),(390,844),(320,568)):
            run(b,ROOT/'Website',{'width':width,'height':height},font_fixture,homepage_actions_only=True,touch=True)
        for viewport in ({'width':1440,'height':900},{'width':390,'height':844}):
            compare_browser_pair(b,after,before,viewport,font_fixture,historical=True)
            compare_browser_pair(b,ROOT/'Website',approved,viewport,font_fixture)
        b.close()
        print('PASS: historical security comparison, current approved desktop/mobile equivalence and synthetic contact, creator and recipient flows')
if __name__=='__main__':main()
