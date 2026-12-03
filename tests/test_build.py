from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build

RSS = b'''<rss version="2.0"><channel><title>HN</title>
<item><title>Engineering &amp; systems</title><link>https://example.com/post</link><comments>https://news.ycombinator.com/item?id=42</comments><pubDate>Thu, 03 Dec 2026 01:00:00 GMT</pubDate></item>
<item><title>Ask HN: What are you reading?</title><link>https://news.ycombinator.com/item?id=43</link><comments>https://news.ycombinator.com/item?id=43</comments></item>
</channel></rss>'''
ATOM = b'''<feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title><entry><title>Engineering &amp; systems</title><link href="https://example.com/post"/><updated>2026-12-02T20:00:00Z</updated></entry></feed>'''
HN = {'name': 'Hacker News', 'url': 'https://news.ycombinator.com/rss'}
BLOG = {'name': 'Engineering', 'url': 'https://example.com/feed'}
NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


class ReaderTests(unittest.TestCase):
    def test_rss_atom_merge_retains_discussion_and_membership(self):
        stories = build.merge_stories(build.parse_feed(ATOM, BLOG) + build.parse_feed(RSS, HN))
        self.assertEqual(len(stories), 2)
        self.assertEqual(stories[0]['sources'], ['Engineering', 'Hacker News'])
        self.assertEqual(stories[0]['comments'], 'https://news.ycombinator.com/item?id=42')
        self.assertIsNone(stories[-1]['date'])
        page = build.render(stories, [HN, BLOG], [], NOW)
        self.assertIn('HN discussion', page)
        self.assertEqual(page.count('href="https://news.ycombinator.com/item?id=43"'), 1)
        self.assertIn('&quot;Engineering&quot;', page)
        links = []
        parser = HTMLParser()
        parser.handle_starttag = lambda tag, attrs: links.append(dict(attrs)) if tag == 'a' else None
        parser.feed(page)
        for link in links:
            if link['href'] == './':
                self.assertNotIn('target', link)
            else:
                self.assertEqual(link.get('target'), '_blank')
                self.assertEqual(set(link.get('rel', '').split()), {'noopener', 'noreferrer'})

    def test_untrusted_titles_and_links(self):
        data = b'<rss><channel><item><title>&lt;script&gt;bad&lt;/script&gt;</title><link>https://example.com</link></item><item><title>Bad</title><link>javascript:alert(1)</link></item></channel></rss>'
        stories = build.parse_feed(data, BLOG)
        self.assertEqual(len(stories), 1)
        page = build.render(stories, [BLOG], [], NOW)
        self.assertIn('&lt;script&gt;', page)
        self.assertNotIn('<script>bad', page)

    def test_relative_atom_links_and_date_offsets(self):
        data = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Post</title><link href="/article"/><published>2026-12-03T06:30:00+05:30</published></entry></feed>'
        story = build.parse_feed(data, BLOG)[0]
        self.assertEqual(story['url'], 'https://example.com/article')
        self.assertEqual(story['date'].hour, 1)
        self.assertIsNone(build.parse_date('invalid'))

    def test_partial_failure_and_fourth_source(self):
        fourth = {'name': 'Local news', 'url': 'https://local.example/feed'}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'sources.json'
            config.write_text(json.dumps([HN, BLOG, {'name': 'Unavailable', 'url': 'https://bad.example/feed'}, fourth]))
            def fetch(source):
                if source['name'] == 'Unavailable':
                    raise OSError('offline')
                return build.parse_feed(RSS if source == HN else ATOM, source)
            with patch.object(build, 'fetch_feed', side_effect=fetch):
                build.build(config, root / 'dist')
            page = (root / 'dist/index.html').read_text()
            self.assertIn('Unavailable this refresh', page)
            self.assertIn('id="source-warning"', page)
            self.assertIn('"failed": ["Unavailable"]', page)
            self.assertIn('value="Local news"', page)
            self.assertIn('Local news', page)
            self.assertTrue((root / 'dist/assets/reader.js').exists())

    def test_all_failures_preserve_previous_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'sources.json'
            config.write_text(json.dumps([HN]))
            output = root / 'dist'
            output.mkdir()
            (output / 'index.html').write_text('previous page')
            with patch.object(build, 'fetch_feed', side_effect=OSError('offline')):
                with self.assertRaises(RuntimeError):
                    build.build(config, output)
            self.assertEqual((output / 'index.html').read_text(), 'previous page')

    def test_invalid_feeds_and_config(self):
        with self.assertRaises(ValueError):
            build.parse_feed(b'<html><body>error</body></html>', BLOG)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'sources.json'
            path.write_text(json.dumps([HN, HN]))
            with self.assertRaises(ValueError):
                build.load_sources(path)


if __name__ == '__main__':
    unittest.main()
