"""RSS에서 최근 기사 모으기. 이미 게시물로 쓴 기사는 뺌."""
import calendar
import json
import re
import time
from pathlib import Path

import feedparser

ROOT = Path(__file__).parent


def used_links():
    links = set()
    for f in (ROOT / "posts").glob("*/post.json"):
        links |= {s.get("url") for s in json.loads(f.read_text(encoding="utf-8")).get("sources", [])}
    return links


def clean(html, limit=300):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()[:limit]


def collect(hours=36, feeds_file=ROOT / "feeds.txt"):
    feeds = [l.strip() for l in Path(feeds_file).read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    since = time.time() - hours * 3600
    seen = used_links()
    articles = []
    for url in feeds:
        d = feedparser.parse(url)
        if d.bozo and not d.entries:
            print(f"피드 실패: {url} ({d.get('bozo_exception')})")
            continue
        source = d.feed.get("title", url)
        for e in d.entries:
            t = e.get("published_parsed") or e.get("updated_parsed")
            if not t or calendar.timegm(t) < since or e.get("link") in seen:
                continue
            published = time.strftime("%Y-%m-%d %H:%M", time.gmtime(calendar.timegm(t) + 9 * 3600))  # 한국 시간
            articles.append({"title": e.get("title", ""), "url": e.get("link", ""), "source": source,
                             "summary": clean(e.get("summary")), "published": published})
            seen.add(e.get("link"))
    print(f"기사 {len(articles)}개 수집")
    return articles


if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=False, indent=2))
