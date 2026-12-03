"""Fetch configured RSS/Atom feeds and build the morning reader."""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import escape
import json
from pathlib import Path
import shutil
import sys
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
ATOM = '{http://www.w3.org/2005/Atom}'


def web_url(value):
    try:
        parts = urlsplit(value.strip())
        if parts.scheme in ('https', 'http') and parts.hostname and not parts.username:
            return urlunsplit(parts._replace(fragment=''))
    except ValueError:
        pass
    return ''


def load_sources(path):
    sources = json.loads(path.read_text())
    if not isinstance(sources, list) or not sources:
        raise ValueError('Provide at least one source in sources.json')
    names = set()
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get('name'), str) or not source['name'].strip():
            raise ValueError('Each source needs a name')
        if source['name'] in names or not isinstance(source.get('url'), str) or not web_url(source['url']):
            raise ValueError('Source names must be unique and feed URLs must use HTTP or HTTPS')
        names.add(source['name'])
    return sources


def parse_date(value):
    if not value:
        return None
    try:
        date = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            return None
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    return date.astimezone(timezone.utc)


def parse_feed(data, source):
    root = ET.fromstring(data)
    atom = root.tag == ATOM + 'feed'
    if not atom and root.tag != 'rss':
        raise ValueError('Expected an RSS 2.0 or Atom feed')
    entries = root.findall(ATOM + 'entry') if atom else root.findall('./channel/item')
    stories = []
    for entry in entries:
        prefix = ATOM if atom else ''
        title = (entry.findtext(prefix + 'title') or '').strip()
        if atom:
            links = entry.findall(ATOM + 'link')
            link = next((el.get('href', '') for el in links if el.get('rel', 'alternate') == 'alternate'), '')
            comments = next((el.get('href', '') for el in links if el.get('rel') == 'replies'), '')
        else:
            link = entry.findtext('link') or ''
            comments = entry.findtext('comments') or ''
        link = web_url(urljoin(source['url'], link)) if link else ''
        if not title or not link:
            continue
        comments = web_url(urljoin(source['url'], comments)) if comments else ''
        date = parse_date(entry.findtext(prefix + 'published') or entry.findtext(prefix + 'pubDate') or entry.findtext(prefix + 'updated'))
        stories.append(dict(title=title, url=link, sources=[source['name']], date=date, comments=comments))
    if entries and not stories:
        raise ValueError('Feed contains no usable article links')
    return stories


def fetch_feed(source):
    request = Request(source['url'], headers={'User-Agent': 'MorningReader/1.0', 'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml'})
    with urlopen(request, timeout=20) as response:
        data = response.read(5_000_001)
        if len(data) > 5_000_000:
            raise ValueError('Feed exceeds 5 MB')
        return parse_feed(data, source)


def merge_stories(stories):
    merged = {}
    for story in stories:
        key = story['url']
        if key not in merged:
            merged[key] = dict(story, sources=list(story['sources']))
            continue
        current = merged[key]
        current['sources'] = list(dict.fromkeys(current['sources'] + story['sources']))
        current['comments'] = current['comments'] or story['comments']
        dates = [date for date in (current['date'], story['date']) if date]
        current['date'] = max(dates) if dates else None
    return sorted(merged.values(), key=lambda story: story['date'] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)


def render(stories, sources, failed, now, entries=None):
    reader_data = json.dumps(dict(
        stories=stories, entries=entries if entries is not None else stories,
        sources=sources, failed=failed, refreshed=now.isoformat()
    ), default=lambda value: value.isoformat()).replace('<', '\\u003c')
    rows = []
    for story in stories:
        date = story['date']
        stamp = f'<time datetime="{date.isoformat()}">{date.strftime("%d %b %Y · %H:%M UTC")}</time>' if date else '<span>Date unavailable</span>'
        discussion = ''
        if story['comments'] and story['comments'] != story['url']:
            label = 'HN discussion' if urlsplit(story['comments']).hostname == 'news.ycombinator.com' else 'Discussion'
            discussion = f'<a class="discussion" href="{escape(story["comments"], quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'
        membership = escape(json.dumps(story['sources']), quote=True)
        rows.append(f'''<li class="story" data-sources="{membership}">
<h2><a href="{escape(story['url'], quote=True)}" target="_blank" rel="noopener noreferrer">{escape(story['title'])}</a></h2>
<div class="meta"><span class="source">{escape(' / '.join(story['sources']))}</span><span>{escape(urlsplit(story['url']).hostname)}</span>{stamp}{discussion}</div></li>''')
    options = ''.join(f'<option value="{escape(s["name"], quote=True)}">{escape(s["name"])}</option>' for s in sources)
    warning = f'<aside id="source-warning" role="status">Unavailable this refresh — {escape(", ".join(failed))}. Their stories will return after a successful refresh.</aside>' if failed else ''
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Morning Reader</title><meta name="description" content="Your daily reading from Hacker News and engineering blogs.">
<link rel="stylesheet" href="assets/style.css"><script src="assets/reader.js" defer></script></head>
<body><main><header><a class="brand" href="./">Morning Reader<span aria-hidden="true">.</span></a>
<p class="intro">A few good things to read.</p><p class="updated">Last refreshed <time datetime="{now.isoformat()}">{now.strftime('%d %b %Y · %H:%M UTC')}</time> · Daily around 6 a.m. IST</p></header>
{warning}<section aria-label="Articles"><div class="toolbar"><p id="count" role="status">{len(stories)} articles</p><div id="filter" hidden><label for="source">Source</label><select id="source"><option value="">All sources</option>{options}</select></div></div>
<p id="hn-status" class="updated" role="status" hidden></p>
<ul class="stories">{''.join(rows)}</ul><p id="empty" {'hidden' if stories else ''}>No articles available for this source.</p></section>
<script id="reader-data" type="application/json">{reader_data}</script>
<footer>Collected from {len(sources)} sources. Read articles and join discussions at the original sites.</footer></main></body></html>'''


def build(sources_path, output):
    sources = load_sources(sources_path)
    stories, failed = [], []
    successes = 0
    for source in sources:
        try:
            stories.extend(fetch_feed(source))
            successes += 1
        except Exception as error:
            failed.append(source['name'])
            print(f'Failed {source["name"]}: {error}', file=sys.stderr)
    if successes == 0:
        raise RuntimeError('All feeds failed. Previous output preserved.')
    html = render(merge_stories(stories), sources, failed, datetime.now(timezone.utc), entries=stories)
    output.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / 'assets', output / 'assets', dirs_exist_ok=True)
    temporary = output / 'index.html.tmp'
    temporary.write_text(html, encoding='utf-8')
    temporary.replace(output / 'index.html')
    print(f'Built {output / "index.html"} from {successes} feeds')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', type=Path, default=ROOT / 'sources.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    try:
        build(args.sources, args.output)
    except (ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f'{error}\n')
