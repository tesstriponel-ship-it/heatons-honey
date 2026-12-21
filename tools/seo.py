"""Search-engine tidy-up for the built site in ../site.

Run after the site is rebuilt from the design:  python3 tools/seo.py
It is safe to run more than once: it replaces its own marked blocks.

1. Unique titles and descriptions per page, a canonical address,
   Open Graph / social preview tags and structured data (shop + products).
2. Pre-renders each public page's content into the HTML, so search engines
   and link previews see the real text without running JavaScript.
   (The page still renders itself with JavaScript as before.)
3. Writes robots.txt and sitemap.xml.
"""
import html, json, os, re, subprocess, sys, time, socket
from datetime import date

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'site')
BASE = 'https://heatonshoney.co.uk'
OG_IMAGE = BASE + '/assets/og-image.jpg'

shop = json.load(open(os.path.join(SITE, 'shop.json')))
prod = {p['page']: p for p in shop['products']}

def money(p):
    return '£%d' % (p // 100) if p % 100 == 0 else '£%.2f' % (p / 100)

PAGES = {
    'index.html': ('Heatons Honey | Local honey & beeswax candles, Heaton Moor, Stockport',
                   'Raw local honey and 100% beeswax candles from Michael Dale, a Master Beekeeper in the Heatons, Stockport. Order online and collect in Heaton Moor.'),
    'about.html': ('About Michael Dale, Master Beekeeper | Heatons Honey',
                   'Meet Michael Dale, one of fewer than 200 Master Beekeepers in the UK, and see where his bees forage across Heaton Moor, Heaton Chapel, Heaton Mersey and Heaton Norris.'),
    'honey.html': ('Heatons Honey, 340g jar | Raw local honey, Stockport',
                   'Runny local honey from hives in the Heatons, Stockport. %s for a 340g jar, with a handwritten batch number. Order online and collect in Heaton Moor.'),
    'beehive-candle.html': ('Beehive candle | 100% beeswax | Heatons Honey',
                            'A small beehive-shaped candle, hand-poured from 100% natural beeswax. %s. Order online and collect in Heaton Moor, Stockport.'),
    'honeycomb-bee-candle.html': ('Honeycomb bee candle | 100% beeswax | Heatons Honey',
                                  'A round honeycomb candle with a bee on top, hand-poured from 100% natural beeswax. %s. Order online and collect in Heaton Moor, Stockport.'),
    'honeycomb-pillar-candle.html': ('Honeycomb pillar candle | 100% beeswax | Heatons Honey',
                                     'A hexagonal honeycomb pillar candle with bees, hand-poured from 100% natural beeswax. %s. Order online and collect in Heaton Moor, Stockport.'),
    'hexagon-bee-candle.html': ('Hexagon bee candle | 100% beeswax | Heatons Honey',
                                'A short hexagonal beeswax candle with honeycomb and bees on top. %s. Order online and collect in Heaton Moor, Stockport.'),
    'order.html': ('Your basket | Heatons Honey', 'Choose a collection day and pay for your Heatons Honey order.'),
    'thank-you.html': ('Thank you | Heatons Honey', 'Your Heatons Honey order is confirmed.'),
}
PRIVATE = {'order.html', 'thank-you.html'}

STORE = {
    '@context': 'https://schema.org', '@type': 'Store', '@id': BASE + '/#shop',
    'name': 'Heatons Honey', 'url': BASE + '/', 'image': OG_IMAGE, 'logo': BASE + '/assets/favicon.svg',
    'description': 'Raw local honey and 100% beeswax candles from Master Beekeeper Michael Dale. Order online and collect in Heaton Moor, Stockport.',
    'telephone': '+447814854517', 'priceRange': '£',
    'address': {'@type': 'PostalAddress', 'addressLocality': 'Stockport', 'addressRegion': 'Greater Manchester',
                'postalCode': 'SK4 3NQ', 'addressCountry': 'GB'},
    'areaServed': ['Heaton Moor', 'Heaton Chapel', 'Heaton Mersey', 'Heaton Norris', 'Stockport'],
    'founder': {'@type': 'Person', 'name': 'Michael Dale', 'jobTitle': 'Master Beekeeper'},
}

def head_block(page):
    title, desc = PAGES[page]
    p = prod.get(page)
    if p and '%s' in desc:
        desc = desc.replace('%s', money(p['price']))
    url = BASE + '/' if page == 'index.html' else BASE + '/' + page
    image = BASE + '/' + p['image'] if p else OG_IMAGE
    og_image = OG_IMAGE
    tags = [
        '<link rel="canonical" href="%s">' % url,
        '<meta property="og:site_name" content="Heatons Honey">',
        '<meta property="og:type" content="%s">' % ('product' if p else 'website'),
        '<meta property="og:title" content="%s">' % html.escape(title),
        '<meta property="og:description" content="%s">' % html.escape(desc),
        '<meta property="og:url" content="%s">' % url,
        '<meta property="og:image" content="%s">' % og_image,
        '<meta property="og:locale" content="en_GB">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="theme-color" content="#FAF8F3">',
    ]
    if page in PRIVATE:
        tags.append('<meta name="robots" content="noindex, follow">')
    data = None
    if page == 'index.html':
        data = STORE
    elif p:
        data = {'@context': 'https://schema.org', '@type': 'Product', 'name': p['name'], 'image': [image],
                'description': desc, 'brand': {'@type': 'Brand', 'name': 'Heatons Honey'},
                'offers': {'@type': 'Offer', 'url': url, 'priceCurrency': 'GBP', 'price': '%.2f' % (p['price'] / 100),
                           'availability': 'https://schema.org/InStock', 'seller': {'@id': BASE + '/#shop'}}}
    if data:
        tags.append('<script type="application/ld+json">%s</script>' % json.dumps(data, ensure_ascii=False).replace('</', '<\\/'))
    return title, desc, '<!--seo-->\n' + '\n'.join(tags) + '\n<!--/seo-->'

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close(); return port

def prerender(pages):
    from playwright.sync_api import sync_playwright
    port = free_port()
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(port), '--bind', '127.0.0.1'], cwd=SITE,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    out = {}
    try:
        with sync_playwright() as pw:
            exe = '/usr/bin/google-chrome' if os.path.exists('/usr/bin/google-chrome') else None
            b = pw.chromium.launch(executable_path=exe, args=['--no-sandbox'])
            ctx = b.new_context(viewport={'width': 1440, 'height': 900})
            for page in pages:
                pg = ctx.new_page()
                pg.goto('http://127.0.0.1:%d/%s' % (port, page))
                pg.wait_for_function("document.getElementById('app').children.length > 0", timeout=10000)
                pg.wait_for_timeout(500)
                out[page] = pg.evaluate("document.getElementById('app').innerHTML")
            b.close()
    finally:
        srv.terminate()
    return out

def main():
    pages = [p for p in PAGES if os.path.exists(os.path.join(SITE, p))]
    # strip earlier pre-renders first so the browser renders from the template only
    for page in pages:
        path = os.path.join(SITE, page); s = open(path).read()
        s = re.sub(r'<div id="app"><!--prerender-->.*?<!--/prerender--></div>', '<div id="app"></div>', s, flags=re.S)
        open(path, 'w').write(s)
    rendered = prerender([p for p in pages if p not in PRIVATE])
    for page in pages:
        path = os.path.join(SITE, page); s = open(path).read()
        title, desc, block = head_block(page)
        s = re.sub(r'<title>.*?</title>', '<title>%s</title>' % html.escape(title, quote=False), s, count=1, flags=re.S)
        s = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="%s">' % html.escape(desc), s, count=1)
        s = re.sub(r'\n?<!--seo-->.*?<!--/seo-->', '', s, flags=re.S)
        s = s.replace('<meta name="description"', block + '\n<meta name="description"', 1)
        if page in rendered:
            s = s.replace('<div id="app"></div>', '<div id="app"><!--prerender-->%s<!--/prerender--></div>' % rendered[page], 1)
        open(path, 'w').write(s)
    public = [p for p in pages if p not in PRIVATE]
    today = date.today().isoformat()
    urls = '\n'.join('  <url><loc>%s</loc><lastmod>%s</lastmod></url>' % (BASE + '/' if p == 'index.html' else BASE + '/' + p, today) for p in public)
    open(os.path.join(SITE, 'sitemap.xml'), 'w').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n' % urls)
    open(os.path.join(SITE, 'robots.txt'), 'w').write(
        'User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n' % BASE)
    print('done:', ', '.join(pages))

if __name__ == '__main__':
    main()
