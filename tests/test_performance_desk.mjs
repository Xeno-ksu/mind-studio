import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const code = await readFile(new URL('../static/performance-desk.js', import.meta.url), 'utf8');
const day = 86400000;
const hour = 3600000;
const now = Date.parse('2026-11-29T11:00:00Z');
const stamp = milliseconds => new Date(milliseconds).toISOString();
const channel = {id:'primary', name:'Connected test channel', platform:'youtube', connected:true, timezone:'Asia/Manila'};
const defaults = {platform:'youtube', source:'manual', window:'48', dates:'30', account:''};

async function harness({manual = [], metrics = [], accounts = []} = {}) {
  const output = {innerHTML:''};
  const channelFilter = {innerHTML:''};
  const filters = {...defaults};
  const api = {
    '/api/analytics':{entries:manual},
    '/api/publishing/metrics':{entries:metrics},
    '/api/publishing/posts':{posts:[]},
    '/api/publishing/accounts':{accounts},
    '/api/publishing/config':{timezone:'UTC'},
  };
  const context = vm.createContext({
    Date:class extends Date { static now() { return now; } },
    api:async path => {
      assert.ok(path in api, path);
      return api[path];
    },
    esc:value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'),
    fmtTimestamp:value => value,
    S:{jobs:[]},
    Workstation:{heading:() => ''},
    icon:() => '',
    $:selector => ({'#ws-performance-results':output, '#pd-channel-filter':channelFilter})[selector],
    $$:() => Object.entries(filters).map(([key,value]) => ({dataset:{performanceFilter:key},value})),
  });
  const subject = vm.runInContext(code + '\nPerformanceDesk;', context);
  await subject.load();
  return {subject, set(choices) {
    Object.assign(filters, choices);
    subject.applyFilters();
    return output.innerHTML;
  }};
}

function observation(id, daysAgo, options = {}) {
  const published = now - daysAgo * day;
  return {id, platform:'youtube', posted_at:stamp(published), measured_at:stamp(published + 48 * hour), views:32, ...options};
}

function measurements(id, count, utcHour, fields = {}) {
  return Array.from({length:count}, (_,i) => {
    const published = Date.UTC(2026,10,4+i,utcHour);
    return {id:`${id}/${utcHour}/${i}`, account_id:id, platform:'youtube', source:'manual', window_hours:48,
      published_at:stamp(published), observed_at:stamp(published + 48 * hour), views:10 + 10 * i, ...fields};
  });
}

test('publication graph preserves date gaps and applies the selected window, platform, and date range', async () => {
  const h = await harness({manual:[
    observation('start',20), observation('middle',19), observation('end',10),
    observation('wrong-platform',22,{platform:'tiktok'}), observation('old',60),
    observation('wrong-age',25,{measured_at:stamp(now - 25 * day + 44 * hour)})
  ]});
  const html = h.subject.render();
  const points = [...html.matchAll(/<circle cx="([\d.]+)"/g)].map(match => Number(match[1]));
  assert.deepEqual(points,[76,125.6,572]);
  assert.match(html,/Vertical axis starts at zero views/);
  assert.match(html,/3 matched observations/);
  assert.doesNotMatch(html,/pd-hours/);
});

test('logging under a publishing filter carries the selected channel and age',async()=>{
  const h=await harness({accounts:[channel]});
  h.set({source:'manual_timing',window:'72'});
  const html=h.set({account:channel.id});
  assert.match(html,/data-action="pub-log-metric" data-account="primary"/);
  assert.match(html,/data-platform="youtube" data-window-hours="72"/);
  assert.doesNotMatch(html,/data-action="log-performance"/);
});

test('posting-hour comparison scopes each hour to one connected channel and its timezone', async () => {
  const secondary = {...channel,id:'secondary',name:'Another connected channel'};
  const h = await harness({accounts:[channel,secondary],metrics:[
    ...measurements(channel.id,6,1), ...measurements(channel.id,6,10),
    ...measurements(secondary.id,6,11), ...measurements(secondary.id,6,12)
  ]});
  assert.match(h.set({source:'manual_timing'}),/Choose one channel/);
  const html = h.set({account:channel.id});
  assert.match(html,/Connected test channel · Asia\/Manila/);
  assert.match(html,/09:00, 35 median views, 6 observations/);
  assert.match(html,/18:00, 35 median views, 6 observations/);
  assert.equal((html.match(/data-tested style=/g) || []).length,2);
  assert.match(html,/12 matched observations/);
  const tiktok = h.set({platform:'tiktok'});
  assert.match(tiktok,/Connect a channel to compare posting hours/);
  assert.doesNotMatch(tiktok,/pd-hours/);
});

test('sparse hours, uncertain zeroes and mismatched provider timestamps do not count toward timing evidence', async () => {
  const fields = {source:'buffer_experimental'};
  const attachCollection = row => ({...row, metrics_updated_at:row.observed_at});
  const metrics = [
    ...measurements(channel.id,6,1,fields).map(attachCollection),
    ...measurements(channel.id,3,10,fields).map(attachCollection),
    ...measurements(channel.id,2,5,fields).map(attachCollection),
    ...measurements(channel.id,3,11,{...fields,metrics_updated_at:stamp(now)}),
    ...measurements(channel.id,3,12,{...fields,zero_value_caveat:true,views:0}).map(attachCollection)
  ];
  const h = await harness({accounts:[channel],metrics});
  const html = h.set({source:'buffer_experimental'});
  assert.match(html,/9 comparable observations across 2 tested hours/);
  assert.doesNotMatch(html,/pd-hours/);
});
