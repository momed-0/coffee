# Morning Reader

A static daily timeline of Hacker News and engineering blogs, with source filtering and discussion links. Python 3.10+ builds the site using its standard library.

## Run locally

```sh
python3 -m unittest discover -s tests -v
python3 build.py
python3 -m http.server 8000 --directory dist
```

Open http://localhost:8000. Building requires internet access to the configured feeds. The generated page includes all returned entries and sorts undated articles last. Dates are displayed in UTC. Rebuild to collect new blog articles. With JavaScript enabled, opening All sources or Hacker News fetches the current first 30 HN entries in front-page order. In All sources, HN stories fill the HN positions in the date-sorted timeline. Blog filters sort by publication date. Stories stay in place while you read. Vote counts are hidden. If the live fetch fails, the last available snapshot stays visible with its timestamp.

Article and discussion links open in new tabs. Visited entry titles turn muted lavender according to your browser history; clearing history can remove these marks.

## Add a source

Add an object to `sources.json`, with a unique name and the RSS 2.0 or Atom feed URL, then rebuild or push to GitHub.

```json
{"name": "My local news", "url": "https://example.com/news/feed/"}
```

The source filter updates automatically. Use the publication's feed URL. A regular news homepage cannot be parsed as a feed. Identical article URLs are merged across sources, retaining the discussion link. Article URLs with different query strings remain separate.

## Publish on GitHub Pages

1. Push this project to a GitHub repository with `main` as the default branch.
2. In repository Settings → Pages → Build and deployment, choose **GitHub Actions**.
3. Run **Refresh morning reader** from the Actions tab, or push a change to `main`.
4. Bookmark the URL returned by the deployment.

The included workflow refreshes daily at 00:30 UTC, around 6 a.m. IST, and after pushes. GitHub can delay scheduled runs. Public repository schedules are automatically disabled after 60 days without repository activity. Re-enable the workflow in Actions when needed.

A failed source is identified on the page while other sources publish normally. If every feed fails, the build exits unsuccessfully and the previous deployment stays live. The last refresh time lets you check freshness. Each build provides an initial snapshot from the current feed contents. The browser refreshes HN through its public API when an HN-containing view opens. Configured news.ycombinator.com/rss and legacy hnrss.org/frontpage sources receive this behavior. A successful live HN refresh clears its build-time warning while preserving warnings for other sources.

The initial sources are Hacker News’s official front-page RSS feed, GitHub Engineering, and Slack Engineering. Live endpoints must be verified by a successful network-enabled build. The Google Fonts stylesheet is optional for typography, with local font fallbacks.
