#!/usr/bin/env python3
"""Build laudowicz.com.

Source of truth:  src/site.html   (every page in one file, the way the site was written)
                  src/routes.json (per-page title, description, share image, structured data)
Output:           public/**/index.html, one file per page holding only that page's content,
                  plus sitemap.xml and feed.xml.

Run from the repo root:  python3 tools/build.py
Never edit public/**/index.html by hand: it is overwritten.
"""
import json, re, os, sys, html, datetime, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://laudowicz.com'
src = open(os.path.join(ROOT, 'src/site.html'), encoding='utf-8').read()
routes = json.load(open(os.path.join(ROOT, 'src/routes.json'), encoding='utf-8'))

m = re.search(r'pg=(\{"#advising-more".*?\})', src)
PG = json.loads(m.group(1))                      # hash -> container id
assert len(PG) == 21, len(PG)

def extent(s, cid):
    """(start, end) of the element with this id. main#home or a div."""
    if cid == 'home':
        a = s.index('<main id="home">'); b = s.index('</main>', a) + len('</main>')
        return a, b
    mm = re.search(r'<div id="%s"[^>]*>' % re.escape(cid), s)
    assert mm, cid
    depth = 0
    for t in re.finditer(r'<div\b[^>]*>|</div>', s[mm.start():]):
        depth += 1 if t.group(0).startswith('<div') else -1
        if depth == 0:
            return mm.start(), mm.start() + t.end()
    raise SystemExit('unbalanced ' + cid)

body_start = src.index('</head>')
first_script = src.index('<script>', body_start)
for cid in ['home'] + list(PG.values()):
    a, b = extent(src, cid)
    assert body_start < a < b < first_script, cid

MONTHS = {m: i for i, m in enumerate('January February March April May June July August September October November December'.split(), 1)}

def set_meta(h, pattern, value, count=1):
    new, n = re.subn(pattern, lambda _m: value, h, flags=re.S)
    assert n == count, (pattern, n)
    return new

def build_page(path, r):
    keep = PG[r['route']] if r['route'] else 'home'
    s = src
    # drop every container that is not this page (work from the end so offsets stay valid)
    spans = sorted((extent(s, c) for c in ['home'] + list(PG.values()) if c != keep), reverse=True)
    for a, b in spans:
        s = s[:a] + s[b:]
    # this page is visible without JavaScript
    a, b = extent(s, keep)
    tag_end = s.index('>', a) + 1
    tag = re.sub(r'\s+hidden\b', '', s[a:tag_end])
    if keep != 'home': tag = tag.replace('<div ', '<div role="main" ', 1)
    block = s[a + (tag_end - a):b]
    # images: the first one in the page is the hero, the rest wait until they are near the screen
    seen = [0]
    def img(mm):
        t = mm.group(0)
        if 'loading=' in t: return t
        seen[0] += 1
        if seen[0] == 1: return t[:4] + ' fetchpriority="high" decoding="async"' + t[4:]
        return t[:4] + ' loading="lazy" decoding="async"' + t[4:]
    block = re.sub(r'<img\b[^>]*>', img, block)
    s = s[:a] + tag + block + s[b:]
    # footer and anything after the page: always lazy
    fa = s.index('<footer')
    s = s[:fa] + re.sub(r'<img\b(?![^>]*loading=)', '<img loading="lazy" decoding="async"', s[fa:s.index('<script>', fa)]) + s[s.index('<script>', fa):]

    assert s.count('__SKIP__') == 1
    s = s.replace('__SKIP__', path + '#' + keep)
    # ---- head
    he = s.index('</head>'); h = s[:he]
    url = SITE + path
    post = r['ogType'] == 'article'
    ogimg = SITE + r.get('ogImage', '/og.jpg')
    h = set_meta(h, r'<title>.*?</title>', '<title>%s</title>' % r['title'])
    h = set_meta(h, r'<meta name="description" content="[^"]*">', '<meta name="description" content="%s">' % r['description'])
    h = set_meta(h, r'<link rel="canonical" href="[^"]*">', '<link rel="canonical" href="%s">' % url)
    h = set_meta(h, r'<meta property="og:title" content="[^"]*">', '<meta property="og:title" content="%s">' % r['ogTitle'])
    h = set_meta(h, r'<meta property="og:description" content="[^"]*">', '<meta property="og:description" content="%s">' % r['ogDescription'])
    h = set_meta(h, r'<meta property="og:type" content="[^"]*">', '<meta property="og:type" content="%s">' % r['ogType'])
    h = set_meta(h, r'<meta property="og:url" content="[^"]*">', '<meta property="og:url" content="%s">' % url)
    h = set_meta(h, r'<meta property="og:image" content="[^"]*">', '<meta property="og:image" content="%s">' % ogimg)
    h = set_meta(h, r'<meta name="twitter:image" content="[^"]*">', '<meta name="twitter:image" content="%s">' % ogimg)
    extra = '<link rel="alternate" type="application/rss+xml" title="Laurens Laudowicz: blog" href="/feed.xml">'
    lds = []
    date = None
    for ld in r['ld']:
        ld = dict(ld)
        if ld.get('@type') == 'BlogPosting':
            dm = re.search(r'<br>(\d{1,2}) (\w+) (\d{4}) (?:&middot;|·)', block)
            assert dm, 'no date in ' + path
            date = '%04d-%02d-%02d' % (int(dm.group(3)), MONTHS[dm.group(2)], int(dm.group(1)))
            ld['datePublished'] = date
            ld['mainEntityOfPage'] = url
            hero = re.search(r'<figure class="phero"><img[^>]*\bsrc="([^"]+)"', block)
            if hero: ld['image'] = SITE + '/' + hero.group(1).lstrip('/')
        lds.append(ld)
    if path != '/':
        crumbs = [('Home', SITE + '/')]
        if path.startswith('/blog/') and path != '/blog/': crumbs.append(('Blog', SITE + '/blog/'))
        crumbs.append((r['ogTitle'], url))
        lds.append({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': html.unescape(n), 'item': u} for i, (n, u) in enumerate(crumbs, 1)]})
    if date: extra += '<meta property="article:published_time" content="%s">' % date
    extra += ''.join('\n<script type="application/ld+json">%s</script>' % json.dumps(x, ensure_ascii=False) for x in lds)
    pre = ''
    if r['route']:
        pre = '\n<base href="/">\n<script>window.__ROUTE="%s";</script>' % r['route']
        h = h.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + pre, 1)
    s = h + extra + s[he:]
    return s, date

def main():
    feed = []
    for path, r in sorted(routes.items()):
        out, date = build_page(path, r)
        fn = os.path.join(ROOT, 'public', path.strip('/'), 'index.html')
        os.makedirs(os.path.dirname(fn), exist_ok=True)
        open(fn, 'w', encoding='utf-8').write(out)
        if date: feed.append((date, path, r))
        print('%7d  %s' % (len(out.encode()), path))
    # sitemap: lastmod is the real last change of the source for posts' publish date, else today's build
    today = datetime.date.today().isoformat()
    import hashlib
    lm_file = os.path.join(ROOT, 'src/lastmod.json')
    lm = json.load(open(lm_file)) if os.path.exists(lm_file) else {}
    def last(path, r):
        keep = PG[r['route']] if r['route'] else 'home'
        a, b = extent(src, keep)
        hsh = hashlib.sha1(src[a:b].encode()).hexdigest()[:12]
        if lm.get(path, {}).get('hash') != hsh:
            lm[path] = {'hash': hsh, 'date': today}
        return lm[path]['date']
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    order = sorted(routes.items(), key=lambda kv: (kv[0] != '/', kv[0].startswith('/blog/') and kv[0] != '/blog/', kv[0]))
    for path, r in order:
        sm.append('  <url><loc>%s%s</loc><lastmod>%s</lastmod></url>' % (SITE, path, last(path, r)))
    sm.append('</urlset>')
    open(os.path.join(ROOT, 'public/sitemap.xml'), 'w').write('\n'.join(sm) + '\n')
    json.dump(lm, open(lm_file, 'w'), indent=1, sort_keys=True)
    # feed
    feed.sort(reverse=True)
    def rfc(d):
        y, mo, da = map(int, d.split('-'))
        return datetime.datetime(y, mo, da, 12, 0, tzinfo=datetime.timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')
    items = ''.join('<item><title>%s</title><link>%s%s</link><guid isPermaLink="true">%s%s</guid><pubDate>%s</pubDate><description>%s</description></item>\n' % (
        r['ogTitle'], SITE, p, SITE, p, rfc(d), r['description']) for d, p, r in feed)
    rss = ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>\n'
           '<title>Laurens Laudowicz</title><link>%s/blog/</link><atom:link href="%s/feed.xml" rel="self" type="application/rss+xml"/>\n'
           '<description>What building things is actually like. Hardware, software, brands and the life around them.</description><language>en</language>\n'
           '<lastBuildDate>%s</lastBuildDate>\n%s</channel></rss>\n') % (SITE, SITE, rfc(feed[0][0]), items)
    open(os.path.join(ROOT, 'public/feed.xml'), 'w', encoding='utf-8').write(rss)
    print('sitemap', len(routes), 'feed', len(feed))

if __name__ == '__main__':
    main()
