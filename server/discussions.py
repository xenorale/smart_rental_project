import re
import time
from html import unescape

import httpx

CITY = "https://nesiditsa.ru/city/voronezh"
cache = {}


def comments(page, base, district):
    pattern = re.compile(r"\b" + re.escape(district[:-2]) + r"(?:ий|ый|ом|ого|ому|ым)\s+район[ауе]?\b", re.I)
    items = []
    for block in page.split(' id="post-')[1:]:
        anchor = re.match(r'\d+', block)
        date = re.search(r'datePublished" content="(\d{4}-\d\d-\d\d)', block)
        body = re.search(r'itemprop="text">(.*?)</div>', block, re.S)
        if not (anchor and date and body):
            continue
        plain = re.sub(r"<blockquote.*?</blockquote>", "", body[1], flags=re.S)
        text = " ".join(unescape(re.sub("<[^>]+>", " ", plain)).split())
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if pattern.search(sentence) and 35 <= len(sentence) <= 400 and not sentence.endswith("?"):
                items.append(dict(url=base+"#post-"+anchor[0], date=date[1], text=sentence))
                break
    return items


def discussions(district):
    items = []
    for url in [CITY, "https://nesiditsa.ru/forum/voronezh/page/75"]:
        if url not in cache or time.monotonic() - cache[url][0] > 3600:
            try:
                res = httpx.get(url, timeout=6, follow_redirects=True)
                res.raise_for_status()
                cache[url] = time.monotonic(), res.text
            except httpx.HTTPError:
                continue
        items.extend(comments(cache[url][1], url, district))
        if items:
            break
    return sorted(items, key=lambda x: x["date"], reverse=True)[:5]
