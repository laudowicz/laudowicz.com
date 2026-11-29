#!/usr/bin/env python3
"""Load every page of the local build as if it were https://laudowicz.com and report problems.
   python3 tools/check.py [quick]"""
import asyncio, json, os, sys, mimetypes, re
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, 'public')
routes = json.load(open(os.path.join(ROOT, 'src/routes.json')))
WIDTHS = [390, 820, 1440] if 'quick' in sys.argv else [320, 360, 390, 430, 744, 768, 820, 834, 1024, 1180, 1440]

async def serve(route):
    url = route.request.url
    path = re.sub(r'[?#].*', '', url.split('laudowicz.com', 1)[1]) or '/'
    fn = os.path.join(PUB, path.lstrip('/'))
    if os.path.isdir(fn): fn = os.path.join(fn, 'index.html')
    if os.path.isfile(fn):
        await route.fulfill(path=fn, content_type=mimetypes.guess_type(fn)[0] or 'application/octet-stream')
    else:
        await route.fulfill(status=404, body='nf')

async def main():
    problems = []; third = {}; stats = {}
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for night in (False, True):
            for w in WIDTHS:
                ctx = await b.new_context(viewport={'width': w, 'height': 900}, device_scale_factor=1)
                await ctx.route('https://laudowicz.com/**', serve)
                await ctx.route(lambda u: 'laudowicz.com' not in u, lambda r: r.abort())
                for path in routes:
                    pg = await ctx.new_page()
                    errs = []
                    pg.on('pageerror', lambda e, errs=errs: errs.append(str(e)[:200]))
                    pg.on('console', lambda m, errs=errs: errs.append('console: ' + m.text[:200]) if m.type == 'error' and 'ERR_FAILED' not in m.text and 'net::' not in m.text else None)
                    pg.on('request', lambda r, path=path: third.setdefault(path, set()).add(re.sub(r'^https?://([^/]+).*', r'\1', r.url)) if 'laudowicz.com' not in r.url and not r.url.startswith('data:') else None)
                    bad404 = []
                    pg.on('response', lambda r, bad404=bad404: bad404.append(r.url) if r.status == 404 else None)
                    await pg.goto('https://laudowicz.com' + path, wait_until='load')
                    if night:
                        await pg.evaluate('document.getElementById("lamp").click()')
                    await pg.evaluate('''async()=>{const h=document.documentElement.scrollHeight;for(let y=0;y<h;y+=700){scrollTo(0,y);await new Promise(r=>setTimeout(r,40))}scrollTo(0,0)}''')
                    await pg.wait_for_timeout(250)
                    r = await pg.evaluate('''()=>({over:document.documentElement.scrollWidth-innerWidth,
                        broken:[...document.images].filter(i=>i.complete&&!i.naturalWidth&&i.getAttribute("src")).map(i=>i.getAttribute("src")),
                        noalt:[...document.images].filter(i=>!i.hasAttribute("alt")).length,
                        h1:document.querySelectorAll("h1").length, imgs:document.images.length,
                        words:document.body.innerText.split(/\\s+/).length})''')
                    tag = '%s %s w%d' % ('night' if night else 'day', path, w)
                    if r['over'] > 0: problems.append((tag, 'overflow %dpx' % r['over']))
                    if r['broken']: problems.append((tag, 'broken ' + str(r['broken'][:4])))
                    if r['noalt']: problems.append((tag, 'noalt %d' % r['noalt']))
                    if errs: problems.append((tag, 'js ' + str(errs[:3])))
                    if bad404: problems.append((tag, '404 ' + str(bad404[:3])))
                    if not night and w == WIDTHS[0]: stats[path] = r
                    await pg.close()
                await ctx.close()
        # no-JavaScript text
        ctx = await b.new_context(java_script_enabled=False, viewport={'width': 390, 'height': 900})
        await ctx.route('https://laudowicz.com/**', serve)
        await ctx.route(lambda u: 'laudowicz.com' not in u, lambda r: r.abort())
        nojs = {}
        for path in routes:
            pg = await ctx.new_page(); await pg.goto('https://laudowicz.com' + path)
            nojs[path] = await pg.evaluate('()=>[document.body.innerText.split(/\\s+/).length, [...document.querySelectorAll("h1")].filter(h=>h.offsetParent).length]')
            await pg.close()
        await b.close()
    print('pages x widths x modes:', len(routes), len(WIDTHS), 2)
    print('PROBLEMS', len(problems))
    seen = set()
    for t, m in problems:
        k = (t.split(' w')[0], m)
        if k in seen: continue
        seen.add(k); print('  ', t, '::', m)
    print('third parties contacted with nothing clicked:', {k: sorted(v) for k, v in third.items() if v})
    for p_ in routes: print('  %-42s words js=%5d nojs=%5d visibleH1(nojs)=%d imgs=%d h1=%d' % (p_, stats[p_]['words'], nojs[p_][0], nojs[p_][1], stats[p_]['imgs'], stats[p_]['h1']))
asyncio.run(main())
