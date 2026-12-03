const data = JSON.parse(document.querySelector('#reader-data').textContent);
const select = document.querySelector('#source');
const list = document.querySelector('.stories');
const count = document.querySelector('#count');
const empty = document.querySelector('#empty');
const status = document.querySelector('#hn-status');
const hnSource = data.sources.find(source => {
  const url = new URL(source.url);
  const path = url.pathname.replace(/\/$/, '');
  return (url.hostname === 'news.ycombinator.com' && path === '/rss') ||
    (url.hostname === 'hnrss.org' && path === '/frontpage');
});
let stories = data.stories;
let refreshed = data.refreshed;
let refreshing = false;

function byDate(a, b) {
  return (Date.parse(b.date) || 0) - (Date.parse(a.date) || 0);
}

function mergeBoard(snapshot, board, sourceName) {
  const merged = new Map();
  for (const story of snapshot) {
    const sources = story.sources.filter(source => source !== sourceName);
    if (!sources.length) continue;
    const key = new URL(story.url).href;
    const existing = merged.get(key);
    if (existing) {
      existing.sources = [...new Set([...existing.sources, ...sources])];
      if (byDate(story, existing) < 0) existing.date = story.date;
      existing.comments ||= story.comments;
    } else {
      merged.set(key, {...story, sources});
    }
  }
  for (const story of board) {
    const key = new URL(story.url).href;
    const existing = merged.get(key);
    if (existing) {
      existing.sources = [...new Set([...existing.sources, sourceName])];
      existing.comments = story.comments;
      existing.rank = Math.min(existing.rank ?? Infinity, story.rank);
    } else {
      merged.set(key, {...story});
    }
  }
  return [...merged.values()];
}

function orderedStories(items, sourceName, filter) {
  const timeline = items.filter(story => !filter || story.sources.includes(filter)).sort(byDate);
  if (!sourceName || (filter && filter !== sourceName)) return timeline;
  const ranked = timeline.filter(story => story.rank !== undefined).sort((a, b) => a.rank - b.rank);
  let index = 0;
  return timeline.map(story => story.rank === undefined ? story : ranked[index++]);
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function renderStories() {
  const visible = orderedStories(stories, hnSource?.name, select.value);
  const rows = visible.map(story => {
    const row = element('li', '', 'story');
    const heading = element('h2', '');
    const link = element('a', story.title);
    link.href = story.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    heading.append(link);
    const meta = element('div', '', 'meta');
    meta.append(element('span', story.sources.join(' / '), 'source'), element('span', new URL(story.url).hostname));
    if (story.date) {
      const time = element('time', new Date(story.date).toLocaleString('en-GB', {timeZone: 'UTC'}) + ' UTC');
      time.dateTime = story.date;
      meta.append(time);
    } else {
      meta.append(element('span', 'Date unavailable'));
    }
    if (story.comments && story.comments !== story.url) {
      const discussion = element('a', new URL(story.comments).hostname === 'news.ycombinator.com' ? 'HN discussion' : 'Discussion', 'discussion');
      discussion.href = story.comments;
      discussion.target = '_blank';
      discussion.rel = 'noopener noreferrer';
      meta.append(discussion);
    }
    row.append(heading, meta);
    return row;
  });
  list.replaceChildren(...rows);
  count.textContent = `${visible.length} ${visible.length === 1 ? 'article' : 'articles'}`;
  empty.hidden = visible.length > 0;
  status.hidden = !hnSource || Boolean(select.value && select.value !== hnSource.name);
}

async function fetchJSON(path) {
  const response = await fetch(`https://hacker-news.firebaseio.com/v0/${path}.json`, {
    cache: 'no-store', signal: AbortSignal.timeout(15000)
  });
  if (!response.ok) throw new Error('HN request failed');
  return response.json();
}

function boardStory(item, id, rank) {
  if (!item || item.deleted || item.dead) return null;
  if (item.id !== id || typeof item.title !== 'string' || !item.title.trim()) throw new Error('Invalid HN story');
  const comments = `https://news.ycombinator.com/item?id=${id}`;
  const url = new URL(item.url || comments);
  if (!['https:', 'http:'].includes(url.protocol) || url.username) throw new Error('Invalid HN URL');
  url.hash = '';
  return {
    title: item.title, url: url.href, sources: [hnSource.name], comments, rank,
    date: Number.isFinite(item.time) ? new Date(item.time * 1000).toISOString() : null
  };
}

async function refreshBoard() {
  if (!hnSource || refreshing || (select.value && select.value !== hnSource.name)) return;
  refreshing = true;
  status.textContent = 'Refreshing Hacker News…';
  try {
    const ids = await fetchJSON('topstories');
    if (!Array.isArray(ids) || !ids.length || !ids.every(id => Number.isSafeInteger(id) && id > 0)) throw new Error('Invalid HN board');
    const board = await Promise.all(ids.slice(0, 30).map(async (id, rank) => boardStory(await fetchJSON(`item/${id}`), id, rank)));
    const available = board.filter(Boolean);
    if (!available.length) throw new Error('HN board unavailable');
    stories = mergeBoard(data.entries, available, hnSource.name);
    refreshed = new Date().toISOString();
    status.textContent = `Hacker News refreshed ${new Date(refreshed).toLocaleString()}`;
    renderStories();
    const warning = document.querySelector('#source-warning');
    if (warning) {
      data.failed = data.failed.filter(name => name !== hnSource.name);
      warning.hidden = !data.failed.length;
      warning.textContent = data.failed.length
        ? `Unavailable this refresh — ${data.failed.join(', ')}. Their stories will return after a successful refresh.`
        : '';
    }
  } catch (error) {
    status.textContent = `Hacker News refresh unavailable. Showing snapshot from ${new Date(refreshed).toLocaleString()}.`;
  } finally {
    refreshing = false;
  }
}

document.querySelector('#filter').hidden = false;
select.addEventListener('change', () => {
  renderStories();
  refreshBoard();
});
renderStories();
refreshBoard();
