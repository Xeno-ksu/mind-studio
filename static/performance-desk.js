'use strict';

const PerformanceDesk = (() => {
  const filters = {platform:'youtube', source:'manual', window:'48', dates:'30', account:''};
  let manual = [], provider = [], posts = [], providerAvailable = true;
  let accounts = [], publishingTimezone = '';
  const values = new Intl.NumberFormat(undefined, {maximumFractionDigits:1});
  const compact = new Intl.NumberFormat(undefined, {notation:'compact', maximumFractionDigits:1});
  const fmt = value => values.format(value);
  const timestamp = value => Date.parse(value);
  const number = value => value == null || !Number.isFinite(Number(value)) ? null : Number(value);
  const hourMs = 3600000;

  async function load() {
    const [observations, measurements, queue, channels, config] = await Promise.allSettled([
      api('/api/analytics'), api('/api/publishing/metrics'), api('/api/publishing/posts'),
      api('/api/publishing/accounts'), api('/api/publishing/config')
    ]);
    if (observations.status === 'rejected') throw observations.reason;
    manual = observations.value.entries || [];
    providerAvailable = measurements.status === 'fulfilled';
    provider = providerAvailable ? measurements.value.entries || [] : [];
    posts = queue.status === 'fulfilled' ? queue.value.posts || [] : null;
    accounts = channels.status === 'fulfilled' ? channels.value.accounts || [] : [];
    publishingTimezone = config.status === 'fulfilled' ? config.value.timezone || '' : '';
    if (!selectedChannel()) filters.account = '';
  }

  const channelOptions = () => accounts.filter(account => account.connected && account.platform === filters.platform);
  const selectedChannel = () => filters.source !== 'manual' && channelOptions().find(account => account.id === filters.account);

  function timezone(...candidates) {
    for (const candidate of candidates.filter(Boolean)) {
      try { return new Intl.DateTimeFormat(undefined, {timeZone:candidate}).resolvedOptions().timeZone; }
      catch { /* Ignore stale timezone names from a provider. */ }
    }
    return '';
  }

  function chartTimezone() {
    const zone = filters.source === 'manual' ? '' : timezone(selectedChannel()?.timezone, publishingTimezone);
    return zone || new Intl.DateTimeFormat().resolvedOptions().timeZone;
  }

  function data() {
    const now = Date.now();
    const start = filters.dates === 'all' ? 0 : now - Number(filters.dates) * 86400000;
    const useManual = filters.source === 'manual';
    const channel = selectedChannel();
    const source = filters.source === 'manual_timing' ? 'manual' : filters.source;
    const zone = chartTimezone();
    const withinRange = value => {
      const time = timestamp(value);
      return time >= start && time <= now;
    };
    const selection = (useManual ? manual : provider).filter(row => row.platform === filters.platform &&
      (useManual || row.source === source) && (!channel || row.account_id === channel.id) &&
      withinRange(row.posted_at || row.published_at));
    const postTitles = new Map();
    for (const post of posts || []) {
      if (post.id) postTitles.set(post.id, post.title);
      if (post.remote_id) postTitles.set(post.remote_id, post.title);
    }
    const clipTitles = new Map(S.jobs.flatMap(job => (job.clips || []).map(clip => [clip.id, clip.title])));
    const rows = selection.map(row => ({
      id:row.account_id ? `${row.account_id}/${row.post_id || row.published_at}` :
        (row.clip_id ? `${row.clip_id}/${row.posted_at}` : row.id),
      title:postTitles.get(row.post_id) || postTitles.get(row.remote_id) || clipTitles.get(row.clip_id) ||
        fmtTimestamp(row.posted_at || row.published_at, zone),
      account:row.account_id,
      published:row.posted_at || row.published_at,
      measured:row.measured_at || row.metrics_updated_at || row.observed_at,
      collected:row.metrics_updated_at,
      age:useManual ? (timestamp(row.measured_at) - timestamp(row.posted_at)) / hourMs : row.window_hours,
      views:row.zero_value_caveat && row.views === 0 ? null : number(row.views),
      likes:row.likes, comments:row.comments, shares:row.shares, watch:row.avg_watch_seconds,
    })).filter(row => Number.isFinite(row.age) && Math.abs(row.age - Number(filters.window)) <= (useManual ? 2 : 0));
    const distinct = new Map();
    for (const row of rows.sort((a, b) => (timestamp(a.measured) || 0) - (timestamp(b.measured) || 0))) {
      distinct.set(row.id, row);
    }
    const published = posts?.filter(post => post.platform === filters.platform && post.status === 'published' &&
      (!channel || post.account_id === channel.id) &&
      (filters.dates === 'all' || withinRange(post.published_at))).length;
    return {rows:[...distinct.values()], published, unmatched:selection.length - rows.length};
  }

  function select(id, label, options) {
    return `<label>${label}<select data-performance-filter="${id}">${options.map(([value, text]) =>
      `<option value="${esc(value)}" ${filters[id] === value ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select></label>`;
  }

  function channelFilter() {
    const choices = filters.source === 'manual' ? [] : channelOptions();
    return choices.length ? select('account','Channel',[['','All channels'], ...choices.map(account =>
      [account.id, account.name || account.id])]) : '';
  }

  function logButton(css='btn primary') {
    if (filters.source === 'manual') {
      return `<button class="${css}" data-action="log-performance">${icon('plus', 15)} Log observation</button>`;
    }
    return `<button class="${css}" data-action="pub-log-metric" data-account="${esc(filters.account)}"
      data-platform="${esc(filters.platform)}" data-window-hours="${esc(filters.window)}">${icon('plus', 15)} Log manual timing</button>`;
  }

  function render() {
    return Workstation.heading('Performance', 'Compare observed results at a consistent age after posting.',
      `<span id="pd-observation-action">${logButton()}</span>`) +
      `<div class="ws-filters">
        ${select('platform','Platform',[['youtube','YouTube'],['tiktok','TikTok']])}
        ${select('dates','Published',[['30','Last 30 days'],['90','Last 90 days'],['all','All time']])}
        ${select('source','Measurement',[['manual','Manual observations'],['buffer_experimental','Buffer metrics'],['manual_timing','Manual publishing observations']])}
        ${select('window','Age after posting',[['24','24 hours'],['48','48 hours'],['72','72 hours'],['168','7 days']])}
        <div id="pd-channel-filter">${channelFilter()}</div>
      </div><div id="ws-performance-results">${results()}</div>`;
  }

  function results() {
    const {rows, published, unmatched} = data();
    const sum = key => {
      const values = rows.map(row => number(row[key]));
      return values.length && values.every(value => value !== null) ? values.reduce((a,b) => a+b,0) : null;
    };
    const viewCount = sum('views');
    const engagement = [sum('likes'), sum('comments'), sum('shares')];
    const rate = viewCount > 0 && engagement.every(value => value !== null) ?
      `${fmt(engagement.reduce((a,b) => a+b,0) / viewCount * 100)}%` : '—';
    const watches = rows.map(row => number(row.watch)).filter(value => value !== null);
    const average = watches.length ? `${fmt(watches.reduce((a,b) => a+b,0) / watches.length)} s` : '—';
    const stats = [
      ['Observed views', viewCount == null ? '—' : fmt(viewCount), `${rows.length} matched observations`],
      ['Engagement rate', rate, 'Likes + comments + shares / views'],
      ['Average watch time', average, `${watches.length} observations with watch time`],
      ['Confirmed published', published == null ? '—' : fmt(published), 'Publishing receipts in date range'],
    ];
    const cards = `<div class="ws-metric-strip panel">${stats.map(([label,value,detail]) =>
      `<div><p>${label}</p><strong>${value}</strong><small>${detail}</small></div>`).join('')}</div>`;
    const unavailable = '<p class="ws-muted-note">Audience retention curves require provider data that is unavailable here.</p>';
    const timing = postingHours(rows);
    if (!rows.length) {
      const reason = !providerAvailable && filters.source !== 'manual' ? 'Provider observations couldn’t be loaded.' :
        unmatched ? `${unmatched} observations fall outside this measurement window.` : 'No observations match these filters.';
      return cards + `<section class="panel empty-state"><div class="empty-icon">${icon('chart', 25)}</div><h2>No matching measurements</h2><p>${reason}</p>
        ${logButton('btn')}</section>` + timing;
    }
    const table = [...rows].sort((a,b) => (b.views ?? -1) - (a.views ?? -1));
    const ranked = table.filter(row => row.views != null).slice(0,6);
    const max = Math.max(1, ranked[0]?.views || 0);
    const date = new Intl.DateTimeFormat(undefined, {month:'short', day:'numeric', timeZone:chartTimezone()});
    return cards + `<div class="pd-chart-layout"><section class="panel ws-section">
      <header class="ws-section-head"><h2>Views by publish date</h2><span class="pd-unit">${filters.window}h observations</span></header>${trend(rows)}${unavailable}</section>
      <section class="panel ws-section"><header class="ws-section-head"><h2>Top observed posts</h2></header>
      ${ranked.length ? `<ol class="pd-ranking">${ranked.map(row => `<li><span title="${esc(row.title)}">${esc(row.title)}</span><strong>${fmt(row.views)}</strong>
        <meter min="0" max="${max}" value="${row.views}" aria-label="${esc(row.title)} views"></meter></li>`).join('')}</ol>` : '<p class="ws-muted-note">View counts are unavailable in these observations.</p>'}</section></div>
      ${timing}
      <section class="panel ws-section"><header class="ws-section-head"><h2>Ranked observations</h2><span class="mono quiet">${filters.window}h window</span></header>
      <div class="data-table-wrap"><table class="data-table"><thead><tr><th>Post</th><th>Published</th><th>Age</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Watch</th></tr></thead>
      <tbody>${table.map(row => `<tr><td>${esc(row.title)}</td><td>${esc(date.format(timestamp(row.published)))}</td><td>${fmt(row.age)}h</td>${[row.views,row.likes,row.comments,row.shares].map(value => `<td>${value == null ? '—' : fmt(value)}</td>`).join('')}<td>${row.watch == null ? '—' : `${fmt(row.watch)} s`}</td></tr>`).join('')}</tbody></table></div></section>`;
  }

  function trend(rows) {
    const sorted = rows.filter(row => row.views != null).sort((a,b) => timestamp(a.published) - timestamp(b.published));
    if (!sorted.length) return '<p class="ws-muted-note">View counts are unavailable in these observations.</p>';
    const samples = sorted.slice(-30);
    const zone = chartTimezone();
    const day = new Intl.DateTimeFormat(undefined, {timeZone:zone, dateStyle:'medium'});
    const detail = new Intl.DateTimeFormat(undefined, {timeZone:zone, dateStyle:'medium', timeStyle:'short'});
    const start = timestamp(samples[0].published), end = timestamp(samples.at(-1).published);
    const sameDay = day.format(start) === day.format(end);
    const axisDate = new Intl.DateTimeFormat(undefined, sameDay ? {timeZone:zone, timeStyle:'short'} :
      {timeZone:zone, month:'short', day:'numeric', ...(end - start > 90 * 24 * hourMs ? {year:'numeric'} : {})});
    const dates = start === end ? [start] : [start, (start + end) / 2, end];
    const ticks = dates.filter((value,index) => index !== 1 || dates.length === 1 ||
      (axisDate.format(value) !== axisDate.format(start) && axisDate.format(value) !== axisDate.format(end)));
    const max = Math.max(1, ...samples.map(row => row.views));
    const interval = 10 ** Math.floor(Math.log10(max));
    const ceiling = Math.ceil(max / interval) * interval;
    const x = date => start === end ? 324 : 76 + (date - start) / (end - start) * 496;
    const y = views => 150 - views / ceiling * 115;
    return `<figure class="pd-timeline">
      <svg viewBox="0 0 640 190" role="img" aria-labelledby="pd-graph-title pd-graph-description">
      <title id="pd-graph-title">Observed views by publication date</title>
      <desc id="pd-graph-description">One point per post, spaced by publication time. Vertical axis starts at zero views. Values are also listed in Ranked observations.</desc>
      <text x="13" y="18" class="pd-axis-name">Views</text>
      ${[ceiling, ceiling / 2, 0].map(value => `<g class="pd-axis"><line x1="76" x2="572" y1="${y(value)}" y2="${y(value)}"/>
        <text x="66" y="${y(value)}" dy=".33em" text-anchor="end">${esc(compact.format(value))}</text></g>`).join('')}
      ${samples.map(row => {
        const published = timestamp(row.published);
        return `<g class="pd-point"><title>${esc(row.title)} · ${esc(detail.format(published))} · ${fmt(row.views)} views</title>
          <line x1="${x(published)}" x2="${x(published)}" y1="150" y2="${y(row.views)}"/>
          <circle cx="${x(published)}" cy="${y(row.views)}" r="4.5"/></g>`;
      }).join('')}
      ${ticks.map(value => `<text class="pd-axis" x="${x(value)}" y="176" text-anchor="middle">${esc(axisDate.format(value))}</text>`).join('')}
      </svg><figcaption><span>${samples.length}${sorted.length > samples.length ? ` most recent of ${sorted.length}` : ''} posts with known views</span><span>${esc(zone)}</span></figcaption></figure>`;
  }

  function postingHours(rows) {
    if (filters.source === 'manual') return '';
    const channel = selectedChannel() || (channelOptions().length === 1 ? channelOptions()[0] : null);
    const zone = timezone(channel?.timezone, publishingTimezone);
    const title = '<h2>Posting-hour evidence</h2>';
    const panel = (body, aside = '') => `<section class="panel ws-section pd-posting"><header class="ws-section-head">${title}${aside}</header>${body}</section>`;
    if (!channel || !zone) {
      const reason = channelOptions().length === 0 ? 'Connect a channel to compare posting hours.' :
        !channel ? 'Choose one channel to compare its posting hours.' :
        'Set the publishing timezone to compare the channel’s posting hours.';
      return panel(`<p class="ws-muted-note">${reason}</p>`);
    }

    const hourFormat = new Intl.DateTimeFormat('en-GB', {hour:'2-digit', hourCycle:'h23', timeZone:zone});
    const buckets = Array.from({length:24},() => []);
    const now = Date.now();
    for (const row of rows) {
      if (row.account !== channel.id || row.views == null || row.views < 0) continue;
      const published = timestamp(row.published);
      if (published + row.age * hourMs > now + .5 * hourMs) continue;
      if (filters.source === 'buffer_experimental') {
        const elapsed = (timestamp(row.collected) - published) / hourMs;
        if (!Number.isFinite(elapsed) || Math.abs(elapsed - row.age) > .500001) continue;
      }
      buckets[Number(hourFormat.format(published))].push(row.views);
    }
    const tested = buckets.filter(bucket => bucket.length >= 3);
    const sample = tested.reduce((sum,bucket) => sum + bucket.length,0);
    const scope = `<span class="pd-unit">${esc(channel.name || channel.id)} · ${esc(zone)}</span>`;
    if (tested.length < 2 || sample < 12) {
      return panel(`<p class="ws-muted-note">${sample} comparable observations across ${tested.length} tested hours.
        The comparison needs 12 observations across at least two hours with three or more observations each.</p>`, scope);
    }

    const summaries = buckets.map(bucket => {
      if (bucket.length < 3) return null;
      const counts = [...bucket].sort((a,b) => a - b);
      return (counts[Math.floor(counts.length / 2)] + counts[Math.floor((counts.length - 1) / 2)]) / 2;
    });
    const peak = Math.max(1,...summaries);
    return panel(`<ul class="pd-hours" aria-label="Median views by local posting hour">${summaries.map((median,hour) => {
      const label = `${String(hour).padStart(2,'0')}:00`;
      const count = buckets[hour].length;
      return `<li ${median == null ? '' : `data-tested style="--tone:${10 + 28 * median / peak}%"`}
        aria-label="${label}, ${median == null ? 'insufficient observations' : `${fmt(median)} median views`}, ${count} observations">
        <time>${label}</time><strong>${median == null ? '—' : esc(compact.format(median))}</strong><small>${count ? `n=${count}` : ''}</small></li>`;
    }).join('')}</ul><p class="pd-heat-caption">Median views after ${filters.window}h · ${sample} comparable observations</p>`, scope);
  }

  function applyFilters() {
    const {platform, source} = filters;
    $$('[data-performance-filter]').forEach(select => { filters[select.dataset.performanceFilter] = select.value; });
    if (platform !== filters.platform || source !== filters.source) {
      filters.account = '';
      const channel = $('#pd-channel-filter');
      if (channel) channel.innerHTML = channelFilter();
    }
    const target = $('#ws-performance-results');
    if (target) target.innerHTML = results();
    const action = $('#pd-observation-action');
    if (action) action.innerHTML = logButton();
  }

  async function showManualTiming(account, hours, published) {
    await load();
    if (S.view !== 'performance') return;
    filters.platform = account.platform;
    filters.source = 'manual_timing';
    filters.window = String(hours);
    filters.account = account.id;
    if (filters.dates !== 'all' && (Date.now() - published.getTime()) > Number(filters.dates) * 86400000) {
      filters.dates = 'all';
    }
    renderView();
  }

  function renderView() {
    const view = $('#view');
    if (view) view.innerHTML = render();
  }

  return {load, render, applyFilters, showManualTiming};
})();
