"""Exercise the live reader in Chrome when it is installed."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import build

CHROME = shutil.which('google-chrome') or shutil.which('chromium')


@unittest.skipUnless(CHROME, 'Chrome is required for browser checks')
class ReaderBrowserTests(unittest.TestCase):
    def test_live_board_and_failure(self):
        self.check_live_board('https://news.ycombinator.com/rss', ['Hacker News'])

    def test_legacy_feed_preserves_other_source_warning(self):
        self.check_live_board('https://hnrss.org/frontpage', ['Hacker News', 'Other blog'])

    def test_live_board_without_build_failures(self):
        self.check_live_board('https://news.ycombinator.com/rss', [])

    def check_live_board(self, feed_url, failed):
        hn = {'name': 'Hacker News', 'url': feed_url}
        blog = {'name': 'Blog', 'url': 'https://example.com/feed'}
        now = datetime(2026, 12, 3, tzinfo=timezone.utc)
        def story(title, day, sources):
            return dict(title=title, url=f'https://example.com/{title}', sources=sources,
                        date=now.replace(day=day), comments='')
        entries = [story('gone', 3, [hn['name']]), story('shared', 2, [hn['name']]),
                   story('shared', 1, [blog['name']]), story('blog', 2, [blog['name']])]
        page = build.render(build.merge_stories(entries), [hn, blog], failed, now, entries)
        setup = r'''
let offline = true;
let requests = 0;
const items = {
  1: {id: 1, title: '<b>new</b>', url: 'https://example.com/new', time: Date.parse('2026-12-01') / 1000, score: 1},
  2: {id: 2, title: 'ask', time: Date.parse('2026-12-03') / 1000, score: 999}
};
window.fetch = async url => {
  requests++;
  if (offline) throw new Error('offline');
  return {ok: true, json: async () => url.includes('topstories') ? [1, 2] : items[url.match(/item\/(\d+)/)[1]]};
};
'''
        checks = '''
function assert(value, message) { if (!value) throw new Error(message); }
function titles() { return [...list.querySelectorAll('h2')].map(node => node.textContent).join('|'); }
function checkLinks() {
  for (const link of list.querySelectorAll('a')) {
    assert(link.target === '_blank', 'story links open new tabs');
    assert(link.relList.contains('noopener') && link.relList.contains('noreferrer'), 'safe new-tab links');
  }
  assert(!document.querySelector('.brand').target, 'home link stays in current tab');
}
(async () => {
  while (refreshing) await new Promise(resolve => setTimeout(resolve, 10));
  const warning = document.querySelector('#source-warning');
  const remainingFailures = data.failed.filter(name => name !== 'Hacker News');
  if (data.failed.length) {
    assert(warning && !warning.hidden, 'build warning retained while offline');
    assert(warning.textContent.includes('Hacker News'), 'HN failure retained while offline');
  } else {
    assert(!warning, 'no build warning');
  }
  assert(titles().includes('gone'), 'build snapshot retained while offline');
  checkLinks();
  offline = false;
  await refreshBoard();
  assert(JSON.stringify(data.failed) === JSON.stringify(remainingFailures), 'only HN failure cleared');
  if (warning) {
    assert(!warning.textContent.includes('Hacker News'), 'recovered HN warning removed');
    assert(warning.hidden === !data.failed.length, 'warning visibility follows remaining failures');
    if (data.failed.length) assert(warning.textContent.includes('Other blog'), 'other failure preserved');
  }
  assert(titles() === '<b>new</b>|blog|shared|ask', 'mixed placement: ' + titles());
  assert(!list.querySelector('h2 b'), 'title must be text');
  checkLinks();
  assert(stories.find(story => story.title === 'shared').sources.join() === 'Blog', 'departed shared membership');
  assert(stories.find(story => story.title === 'shared').date.startsWith('2026-12-01'), 'blog publication date');
  assert(!stories.some(story => story.title === 'gone'), 'departed story removed');
  select.value = 'Hacker News';
  select.dispatchEvent(new Event('change'));
  assert(titles() === '<b>new</b>|ask', 'HN board order');
  select.value = 'Blog';
  select.dispatchEvent(new Event('change'));
  while (refreshing) await new Promise(resolve => setTimeout(resolve, 10));
  assert(titles() === 'blog|shared', 'filter preserved during fetch');
  checkLinks();
  assert(status.hidden, 'HN status hidden for blog');
  offline = true;
  select.value = 'Hacker News';
  select.dispatchEvent(new Event('change'));
  while (refreshing) await new Promise(resolve => setTimeout(resolve, 10));
  assert(titles() === '<b>new</b>|ask', 'last successful board retained');
  assert(status.textContent.includes('snapshot from'), 'failure timestamp');
  const shared = mergeBoard(data.entries, [{title: 'shared', url: 'https://example.com/shared', sources: ['Hacker News'], date: null, comments: 'https://news.ycombinator.com/item?id=3', rank: 0}], 'Hacker News');
  assert(shared.filter(story => story.url.endsWith('/shared')).length === 1, 'shared duplicate');
  assert(shared.find(story => story.title === 'shared').sources.length === 2, 'shared membership');
  document.body.dataset.result = 'passed';
})().catch(error => { document.body.dataset.result = error.message; });
'''
        script = (build.ROOT / 'assets/reader.js').read_text()
        page = page.replace('<script src="assets/reader.js" defer></script>', '')
        page = page.replace('</body>', f'<script>{setup}</script><script>{script}</script><script>{checks}</script></body>')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.html'
            path.write_text(page)
            result = subprocess.run([CHROME, '--headless', '--no-sandbox', '--disable-gpu',
                                     f'--user-data-dir={directory}/chrome',
                                     '--virtual-time-budget=5000', '--dump-dom', path.as_uri()],
                                    capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('data-result="passed"', result.stdout, result.stdout[-3000:])
