const select = document.querySelector('#source');
const stories = [...document.querySelectorAll('.story')];
const count = document.querySelector('#count');
const empty = document.querySelector('#empty');

document.querySelector('#filter').hidden = false;
select.addEventListener('change', () => {
  let visible = 0;
  for (const story of stories) {
    story.hidden = Boolean(select.value) && !JSON.parse(story.dataset.sources).includes(select.value);
    if (!story.hidden) visible += 1;
  }
  count.textContent = `${visible} ${visible === 1 ? 'article' : 'articles'}`;
  empty.hidden = visible > 0;
});
