import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../static/workstation.js', import.meta.url), 'utf8');
const context = vm.createContext({
  STAGE_NAMES: {},
  esc: value => String(value ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'),
  icon: () => '',
  isActive: job => ['queued','running'].includes(job?.status),
  fmtTime: seconds => `${Math.floor(seconds)}s`,
  fmtTimestamp: value => value,
  hasCurrentExport: clip => Boolean(clip.export_url && clip.export_revision === clip.revision && clip.qa?.passed !== false),
});
const pipeline = vm.runInContext(`${source}\nWorkstation;`, context);
const job = {
  id:'project-1',
  name:'<Project>',
  source_type:'url',
  source_info:{duration:60},
  word_count:900,
  operation_started_at:'2026-11-29T00:00:00Z',
  stage_started_at:'2026-11-29T00:01:00Z',
  status:'review',
  stage:'review',
};

test('an idle workflow has labels and no empty disclosure buttons', () => {
  const html = pipeline.studioPipeline([]);
  assert.equal((html.match(/class="ws-phase-summary"/g) || []).length, 8);
  assert.match(html, /No active jobs/);
  assert.doesNotMatch(html, /<details|<summary|<progress/);
});

test('queuing an existing project keeps import complete and lists one primary job', () => {
  const active = {...job,status:'queued',stage_started_at:null};
  const queued = {...active,id:'project-2',name:'Second'};
  const html = pipeline.studioPipeline([active,queued]);
  assert.match(html, /&lt;Project>/);
  assert.match(html, /1 more queued/);
  assert.match(html, /data-tone="completed" data-phase="project-1\/queued"/);
  assert.doesNotMatch(html, /data-tone="queued" data-phase="project-1\/queued"|Second/);
});

test('local transcription reports measured chunks and filters events from earlier work', () => {
  const active = {
    ...job,
    source_type:'upload',
    status:'running',
    stage:'transcribe',
    stage_fraction:.42,
    detail:'Working at 2x real time',
    events:[
      {stage:'transcribe',created_at:'2026-11-28T23:00:00Z',message:'Earlier failure',level:'error'},
      {stage:'transcribe',created_at:'2026-11-29T00:01:20Z',message:'Current checkpoint',level:'info'},
    ],
  };
  const html = pipeline.pipeline(active);
  assert.match(html, /42% of chunks/);
  assert.match(html, /<progress value="0.42"/);
  assert.match(html, /data-tone="skipped" data-phase="project-1\/ingest"/);
  assert.match(html, /Current checkpoint/);
  assert.doesNotMatch(html, /Earlier failure/);
  assert.doesNotMatch(pipeline.pipeline({...active,stage_fraction:null}), /<progress|% of chunks/);
});

test('only current revisions count toward verification and current exports', () => {
  const current = {revision:2,preview_revision:2,preview_url:'/preview',qa:{passed:true}};
  const stale = {revision:2,export_revision:1,export_url:'/export',export_qa:{passed:true}};
  const html = pipeline.pipeline({...job,clips:[current,stale]});
  assert.match(html, /data-tone="partial" data-phase="project-1\/quality"/);
  assert.match(html, /1 of 2 clips have a verified preview or export/);
  assert.match(html, /data-tone="out-of-date" data-phase="project-1\/render"/);
  assert.match(pipeline.pipeline({...job,clips:[stale]}), /data-tone="out-of-date" data-phase="project-1\/quality"/);
});

test('verification is shown as the active phase without claiming a measured percentage', () => {
  const html = pipeline.pipeline({
    ...job,status:'running',stage:'render',stage_fraction:.94,
    detail:'Decoding the export to verify picture, sound, and timing',
  });
  assert.match(html, /data-tone="running" data-phase="project-1\/quality"/);
  assert.doesNotMatch(html, /data-tone="running" data-phase="project-1\/render"|<progress/);
});
