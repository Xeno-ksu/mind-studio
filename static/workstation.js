'use strict';

const Workstation = (() => {
  const phases = [
    ['queued', 'Import', 'upload'], ['ingest', 'Download', 'download'],
    ['transcribe', 'Transcription', 'text'], ['scout', 'Clip discovery', 'cut'],
    ['critic', 'Context analysis', 'eye'], ['prepare', 'Auto editing', 'sliders'],
    ['quality', 'Quality check', 'shield'], ['render', 'Export', 'save'],
  ];
  const stopStates = ['failed', 'interrupted', 'cancelled'];
  const duration = seconds => seconds == null ? '—' : fmtTime(seconds);
  const titleFor = stage => phases.find(([key]) => key === stage)?.[1] ?? STAGE_NAMES[stage] ?? 'Processing';
  const section = (title, body, actions = '') => `<section class="panel ws-section"><header class="ws-section-head"><h2>${title}</h2>${actions}</header>${body}</section>`;
  const link = (label, view) => `<button type="button" class="text-button" data-view="${view}">${label}</button>`;
  const heading = (title, description, actions = '') => `<header class="page-heading ws-heading"><div><h1>${title}</h1><p>${description}</p></div><div class="heading-actions">${actions}</div></header>`;
  const jobLink = job => `#job/${encodeURIComponent(job.id)}`;
  function sourceId(job) {
    try { return MindCutLinks.parseYouTubeUrl(job.source_url).videoId; }
    catch { return ''; }
  }

  function thumbnail(job, clip) {
    const id = sourceId(job);
    return mediaUrl(clip?.thumbnail_url) || (id ? `https://i.ytimg.com/vi/${id}/mqdefault.jpg` : '');
  }

  function thumb(url) {
    return `<span class="ws-thumb">${icon('video', 19)}${url ? `<img src="${esc(url)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">` : ''}</span>`;
  }

  const currentPreview = clip => Boolean(clip.preview_url && clip.preview_revision === clip.revision);
  const currentExport = clip => hasCurrentExport(clip) && clip.export_qa?.passed !== false;
  const currentVerification = clip => (currentPreview(clip) && clip.qa?.passed === true) ||
    (currentExport(clip) && (clip.export_qa?.passed === true ||
      (!currentPreview(clip) && clip.qa?.passed === true)));

  function pipelineSnapshot(job) {
    const fromLink = job.source_type === 'url';
    const waiting = isActive(job) && (job.status === 'queued' || job.stage_started_at === null);
    const checking = ['prepare','render'].includes(job.stage) && job.detail?.startsWith('Decoding the export to verify');
    const operationStart = Date.parse(job.operation_started_at);
    const events = (job.events || []).filter(event => !Number.isFinite(operationStart) ||
      Date.parse(event.created_at) >= operationStart);
    const lastRender = events.findLast(event => ['prepare','render'].includes(event.stage) && event.level === 'info');
    const operationStopped = stopStates.includes(job.status);
    let current = !fromLink && job.stage === 'ingest' ? 'queued' : job.stage;
    if (checking && (isActive(job) || operationStopped)) current = 'quality';
    if (operationStopped && job.stage === 'review' && lastRender) current = lastRender.stage;
    if (waiting) current = job.source_info ? null : 'queued';
    if (operationStopped && job.stage_started_at === null) current = job.source_info ? null : 'queued';

    const clips = job.clips || [];
    const previewCount = clips.filter(currentPreview).length;
    const exportCount = clips.filter(currentExport).length;
    const verifiedCount = clips.filter(currentVerification).length;
    const stalePreview = clips.some(clip => clip.preview_url && clip.preview_revision !== clip.revision);
    const staleExport = clips.some(clip => clip.export_url && clip.export_revision !== clip.revision);
    const afterTranscript = ['scout','critic','prepare','review','render','complete'].includes(job.stage);
    const mode = job.settings?.analysis_mode || 'native';
    const compatibleSelections = clips.some(clip => !clip.manual && (clip.analysis_mode || 'native') === mode);
    const entered = key => events.some(event => event.stage === key && event.level === 'info');
    const selected = compatibleSelections || (entered('critic') && ['prepare','review','render','complete'].includes(job.stage));
    const discovered = selected || (entered('scout') && ['critic','prepare','review','render','complete'].includes(job.stage));
    const allOrPart = count => count === clips.length ? 'Completed' : 'Partial';
    const status = {
      queued:job.source_info || (fromLink && !waiting) ? 'Completed' : 'Waiting',
      ingest:!fromLink ? 'Skipped' : job.source_info ? 'Completed' : 'Waiting',
      transcribe:afterTranscript && job.word_count > 0 ? 'Completed' : 'Waiting',
      scout:job.manual ? 'Skipped' : discovered ? 'Completed' : 'Waiting',
      critic:job.manual || mode === 'clipsai' ? 'Skipped' : selected ? 'Completed' : 'Waiting',
      prepare:previewCount ? allOrPart(previewCount) : stalePreview ? 'Out of date' : 'Waiting',
      quality:verifiedCount ? allOrPart(verifiedCount) : stalePreview || staleExport ? 'Out of date' : 'Waiting',
      render:exportCount ? allOrPart(exportCount) : staleExport ? 'Out of date' : 'Waiting',
    };
    const evidence = {
      queued:job.source_info && 'Source media is ready.',
      ingest:!fromLink ? 'This project uses a local source.' : job.source_info && 'The download is available locally.',
      transcribe:status.transcribe === 'Completed' && `${job.word_count.toLocaleString()} timestamped words.`,
      scout:job.manual && 'Clips are selected manually in this project.',
      critic:status.critic === 'Skipped' && 'This project does not use model-based context review.',
      prepare:previewCount ? `${previewCount} of ${clips.length} clips have a current preview.` :
        stalePreview && 'Refresh the previews to see the latest edits.',
      quality:verifiedCount ? `${verifiedCount} of ${clips.length} clips have a verified preview or export for the current revision.` :
        (stalePreview || staleExport) && 'Check the latest edits by rendering a new preview or export.',
      render:exportCount ? `${exportCount} of ${clips.length} clips have a current MP4.` :
        staleExport && 'Export the latest edits to get a current MP4.',
    };
    return {status, evidence, current, waiting, events, checking, operationStopped};
  }

  function pipeline(job, snapshot = job ? pipelineSnapshot(job) : null) {
    return `<div class="ws-pipeline">${phases.map(([key, label, symbol]) => {
      const current = snapshot?.current === key;
      const running = current && isActive(job) && !snapshot.waiting;
      const stopped = current && snapshot.operationStopped;
      const state = running ? 'Running' : stopped ? (job.status === 'cancelled' ? 'Cancelled' : 'Needs attention') :
        current && snapshot.waiting ? (job.status === 'queued' ? 'Queued' : 'Starting') : snapshot?.status[key] || 'Waiting';
      const fraction = job?.stage_fraction;
      const measured = running && key === 'transcribe' && Number.isFinite(fraction) && fraction >= 0 && fraction <= 1;
      const stateMarkup = `<span class="ws-phase-icon">${icon(symbol, 15)}</span><span><strong>${label}</strong>
        <small>${state}${measured ? ` · ${Math.floor(fraction * 100)}% of chunks` : ''}</small></span>`;
      const attributes = `class="ws-phase" data-tone="${state.toLowerCase().replaceAll(' ', '-')}" data-phase="${esc(job?.id || 'idle')}/${key}"`;
      if (!snapshot) return `<div ${attributes}><div class="ws-phase-summary">${stateMarkup}</div></div>`;

      const backendKey = key === 'queued' && job.source_type !== 'url' && !snapshot.waiting ? 'ingest' : key;
      const related = snapshot.events.filter(event => event.stage === backendKey && event.message);
      const latestEvent = related.at(-1);
      const detail = stopped ? job.error || latestEvent?.message : running || (current && snapshot.waiting) ?
        job.detail : latestEvent?.message;
      const logs = related.filter(event => event.message !== detail).slice(-3);
      const start = key === 'quality' && snapshot.checking ? Date.parse(job.last_progress_at) :
        Date.parse(snapshot.waiting ? job.operation_started_at : job.stage_started_at || job.operation_started_at);
      const end = stopped ? Date.parse(job.operation_finished_at || job.updated_at) :
        running || (current && snapshot.waiting) ? Date.now() : null;
      const seconds = Number.isFinite(start) && Number.isFinite(end) ? Math.max(0, (end-start)/1000) : null;
      const speed = measured && String(job.detail).match(/([\d.]+)\s*[×x]\s*real.time/i);
      const eta = speed && Number(speed[1]) > 0 && fraction < 1 && job.source_info?.duration > 0 ?
        duration(job.source_info.duration * (1 - fraction) / Number(speed[1])) : '';
      const evidence = snapshot.evidence[key];
      if (!(measured || Number.isFinite(seconds) || detail || logs.length || evidence || stopped)) {
        return `<div ${attributes}><div class="ws-phase-summary">${stateMarkup}</div></div>`;
      }
      return `<details ${attributes}>
        <summary class="ws-phase-summary">${stateMarkup}</summary>
        <div class="ws-phase-detail">
          ${measured ? `<progress value="${fraction}" max="1" aria-label="Decoded transcription chunks"></progress>` : ''}
          ${Number.isFinite(seconds) ? `<p>Elapsed <strong>${duration(seconds)}</strong>${eta ? ` · Est. <strong>${eta}</strong>` : ''}</p>` : ''}
          ${detail ? `<p>${esc(detail)}</p>` : ''}
          ${evidence ? `<p>${esc(evidence)}</p>` : ''}
          ${logs.length ? `<ul class="ws-phase-logs">${logs.map(entry =>
            `<li><time>${esc(fmtTimestamp(entry.created_at))}</time> ${esc(entry.message)}</li>`).join('')}</ul>` : ''}
          ${stopped ? `<button class="text-button" data-action="resume-listed" data-id="${esc(job.id)}">Resume project</button>` : ''}
        </div></details>`;
    }).join('')}</div>`;
  }

  function studioActivity() {
    const active = S.jobs.filter(isActive);
    return `${section('Processing', `<div id="studio-pipeline">${studioPipeline(active)}</div>`, link('Automation', 'automation'))}
      ${section('Recent projects', `<div id="recent-projects">${recentProjects()}</div>`, link('All projects', 'projects'))}`;
  }

  function studioPipeline(active = S.jobs.filter(isActive)) {
    const job = active.find(item => item.status === 'running') || active[0];
    if (!job) return '<p class="ws-muted-note">No active jobs. Import a source to begin.</p>' + pipeline();
    const progress = pipelineSnapshot(job);
    const stage = job.status === 'queued' ? 'Queued' : progress.waiting ? 'Starting worker' : titleFor(progress.current);
    const queued = active.filter(item => item.id !== job.id && item.status === 'queued').length;
    const jobs = `<div class="ws-active-jobs"><button class="text-button ws-active-job" data-action="open-job" data-id="${esc(job.id)}">
      <span class="ws-active-job-name">${esc(job.name || 'Untitled project')}</span><small class="ws-active-job-stage">${esc(stage)}</small></button>
      ${queued ? `<button type="button" class="text-button ws-queued-count" data-view="projects">${queued} more queued</button>` : ''}</div>`;
    return jobs + pipeline(job, progress);
  }

  function projects() {
    return heading('Projects', 'Find a source, preview a project, or resume processing.',
      `<button class="btn primary" data-action="new-project">${icon('plus', 16)} New project</button>`) +
      `<div class="filter-row ws-project-filters">
        <input id="project-search" type="search" placeholder="Search projects" value="${esc(S.projectSearch)}" aria-label="Search projects">
        <select id="project-filter" aria-label="Filter by status">${[['all','All statuses'],['running','Processing'],['review','Ready to review'],['completed','Completed'],['failed','Needs attention'],['interrupted','Interrupted'],['cancelled','Cancelled']].map(([value,label]) => `<option value="${value}" ${S.jobFilter === value ? 'selected' : ''}>${label}</option>`).join('')}</select>
        <select id="project-sort" aria-label="Sort projects">${[['recent','Recently updated'],['created','Newest first'],['title','Title A–Z'],['clips','Most clips']].map(([value,label]) => `<option value="${value}" ${S.projectSort === value ? 'selected' : ''}>${label}</option>`).join('')}</select>
        <div class="ws-segment" aria-label="Project layout">
          ${['grid','list'].map(mode => `<button data-action="project-view" data-mode="${mode}" aria-pressed="${S.projectLayout === mode}">${mode === 'grid' ? 'Grid' : 'List'}</button>`).join('')}
        </div></div><div id="project-results">${projectResults()}</div>`;
  }

  function projectResults() {
    const query = S.projectSearch.trim().toLowerCase();
    const filters = {
      recent: (a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at),
      created: (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at),
      title: (a, b) => String(a.name).localeCompare(String(b.name)),
      clips: (a, b) => b.clips.length - a.clips.length,
    };
    const counts = new Map();
    for (const job of S.jobs) {
      const id = sourceId(job);
      if (id) counts.set(id, (counts.get(id) || 0) + 1);
    }
    const jobs = S.jobs.filter(job => (S.jobFilter === 'all' || job.status === S.jobFilter ||
      (S.jobFilter === 'running' && job.status === 'queued')) &&
      `${job.name} ${job.source_name}`.toLowerCase().includes(query)).sort(filters[S.projectSort] || filters.recent);
    if (!jobs.length) {
      return `<div class="panel empty-state"><div class="empty-icon">${icon('layers', 24)}</div>
        <h2>${S.jobs.length ? 'No matching projects' : 'No projects yet'}</h2>
        ${S.jobs.length ? '<p>Change the search or status filter.</p>' : '<button class="btn primary" data-action="new-project">Import a video</button>'}
        </div>`;
    }
    return `<div class="ws-projects is-${S.projectLayout}">${jobs.map(job => {
      const repeated = counts.get(sourceId(job)) > 1;
      const sourceThumb = thumbnail(job, job.clips.find(clip => clip.thumbnail_url));
      return `<article class="panel ws-project">
        <a class="ws-project-video" href="${jobLink(job)}" aria-label="Open ${esc(job.name)}">${thumb(sourceThumb)}</a>
        <div class="ws-project-info"><a class="ws-project-title" href="${jobLink(job)}">${esc(job.name)}</a>
          <p>${esc(fmtDate(job.created_at))} · ${job.clips.length} clips${job.source_info?.duration ? ` · ${duration(job.source_info.duration)}` : ''}</p>
          ${repeated ? '<span class="ws-muted-note">Source also used by another project</span>' : ''}
        </div><div class="ws-project-actions">${statusTag(job.status)}
          ${job.source_video_url ? `<button class="btn small ghost" data-action="preview-source" data-id="${esc(job.id)}">Preview</button>` : ''}
          ${stopStates.includes(job.status) ? `<button class="btn small ghost" data-action="resume-listed" data-id="${esc(job.id)}">Resume</button>` : ''}
        </div></article>`;
    }).join('')}</div>`;
  }

  function category(clip) {
    return clip.manual ? ['manual', 'Manual selection'] : clip.scores ?
      ['editorial', 'Editorial selection'] : ['local', 'Local discovery'];
  }

  function sourceTimeline(job) {
    const length = Number(job.source_info?.duration);
    if (!(length > 0) || !job.clips.length) return '';
    const clips = [...job.clips].sort((a, b) => a.source_start - b.source_start);
    const percent = value => Math.min(100, Math.max(0, Number(value) / length * 100));
    return section('Clips in source', `<div class="ws-source-map"><div class="ws-ruler"><span>0:00</span><span>${duration(length / 2)}</span><span>${duration(length)}</span></div>
      ${clips.map(clip => `<button class="ws-map-row" data-action="preview-source" data-id="${esc(job.id)}" data-clip="${esc(clip.id)}" title="${esc(category(clip)[1])}">
        <span>${esc(clip.title)}</span><span class="ws-map-track"><span style="--at:${percent(clip.source_start)}%;--width:${Math.max(0, percent(clip.source_end) - percent(clip.source_start))}%" data-kind="${category(clip)[0]}"></span></span>
        <time>${duration(clip.source_start)}–${duration(clip.source_end)}</time></button>`).join('')}
      <div class="ws-map-key">${[...new Map(clips.map(category))].map(([key, label]) => `<span data-kind="${key}">${label}</span>`).join('')}</div></div>`);
  }

  function previewSource(job, clip) {
    const src = mediaUrl(job?.source_video_url);
    if (!src) {
      if (job) navigate(jobLink(job));
      return;
    }
    openDialog(clip?.title || job.name, `<div class="dialog-body"><video class="ws-source-preview" controls playsinline src="${esc(src)}" preload="metadata" aria-label="Source preview"></video>
      ${clip ? `<p>${duration(clip.source_start)}–${duration(clip.source_end)} in the original source.</p>` : ''}</div>
      <div class="dialog-footer">${clip ? `<button class="btn primary" data-action="open-clip" data-id="${esc(clip.id)}">Edit clip</button>` : ''}</div>`);
    if (clip) {
      const video = $('.ws-source-preview');
      video.addEventListener('loadedmetadata', () => { video.currentTime = clip.source_start; }, {once:true});
      video.addEventListener('timeupdate', () => { if (video.currentTime >= clip.source_end && !video.paused) video.pause(); });
    }
  }

  function clipRail(job, selected) {
    return `<aside class="panel ws-clip-rail" aria-label="Project clips"><header class="ws-section-head"><h2>Clips</h2><span>${job.clips.length}</span></header>
      <div>${job.clips.map(clip => `<button class="ws-rail-item" data-action="open-clip" data-id="${esc(clip.id)}"
        ${clip.id === selected.id ? 'aria-current="true"' : ''}>
        ${thumb(mediaUrl(clip.thumbnail_url))}<span><strong>${esc(clip.title)}</strong>
        <small>${duration(clip.duration ?? clip.source_end - clip.source_start)} · ${hasCurrentExport(clip) ? 'Export ready' : clip.error ? 'Needs attention' : 'Review'}</small>
        <small>${clip.score == null ? 'Unscored' : `Editorial ${Math.round(clip.score)}/100`}
        ${clip.scores?.hook != null ? ` · Hook ${clip.scores.hook}/30` : ''}</small></span></button>`).join('')}</div></aside>`;
  }

  async function loadAutomation() {
    const [research, posts, policy] = await Promise.all([
      api('/api/assistant'), api('/api/publishing/posts'), api('/api/publishing/config')
    ]);
    S.automation = {research, posts, policy};
  }

  function automation() {
    const {research = {}, posts = {}, policy = {}} = S.automation || {};
    const pending = (posts.posts || []).filter(post => ['queued', 'uploading', 'needs_review', 'failed'].includes(post.status));
    const active = S.jobs.filter(isActive);
    const job = active.find(item => item.status === 'running') || active[0];
    const stage = job?.status === 'running' ? job.stage : '';
    const matching = (key, completed) => stage === key ? 'Running' :
      job?.status === 'queued' ? 'Waiting' : completed ? 'Completed' : 'Idle';
    const workers = [
      ['Research', research.scanning ? 'Running' : research.error ? 'Failed' : research.checked_at ? 'Completed' : 'Idle', research.error || (research.checked_at ? `Last scan ${fmtTimestamp(research.checked_at)}` : 'Channel research'), 'assistant', 'Open research'],
      ['Context', matching('critic', S.jobs.some(item => item.clips.some(clip => clip.context_note))), 'Editorial review of transcript context', 'projects', 'Open projects'],
      ['Clip discovery', matching('scout', S.jobs.some(item => item.clips.some(clip => !clip.manual))), 'Scout or local transcript discovery', 'projects', 'Open projects'],
      ['Editing', stage === 'prepare' || stage === 'render' ? 'Running' : matching('prepare', S.jobs.some(item => item.clips.some(clip => clip.preview_url))), 'Build previews and current exports', 'projects', 'Open projects'],
      ['Quality', job?.status === 'running' && job.detail?.startsWith('Decoding the export to verify') ? 'Running' : matching('quality', S.jobs.some(item => item.clips.some(currentVerification))), 'Verify picture, sound and timing', 'projects', 'Open projects'],
      ['Publishing', pending.some(item => item.status === 'uploading') ? 'Running' : pending.some(item => item.status === 'needs_review') ? 'Requires approval' : posts.worker_error || pending.some(item => item.status === 'failed') ? 'Failed' : pending.length ? 'Waiting' : 'Idle', posts.worker_error || `${pending.length} rows need processing or review`, 'publishing', 'Open queue'],
      ['Learning', research.report ? 'Completed' : research.settings?.auto_analyze && research.scanning ? 'Waiting' : 'Idle', 'AI analysis of available observations', 'assistant', 'Open analysis']
    ];
    const workerRows = workers.map(([label, state, detail, view, action]) => `<div class="ws-worker-row">
      <strong>${label}</strong><span class="ws-status" data-state="${esc(state)}">${esc(state)}</span><p>${esc(detail)}</p>${link(action, view)}</div>`).join('');
    const history = [...S.jobs.map(item => ({title:item.name, status:item.status, time:item.updated_at, url:jobLink(item)})),
      ...(posts.posts || []).map(item => ({title:item.title, status:item.status, time:item.updated_at || item.created_at, url:'#publishing'}))]
      .sort((a, b) => Date.parse(b.time) - Date.parse(a.time)).slice(0, 12);
    return heading('Automation', 'Monitor existing workers and manage research and publishing permissions.',
      `<button class="btn ghost" data-action="reload-route">${icon('refresh', 15)} Refresh</button>
      <button class="btn ghost" data-action="workstation-health">${icon('chart', 15)} System health</button>`) +
      `<div class="ws-auto-layout"><div>${section('Workflow', workerRows)}
      ${section('Active processing', studioPipeline(active))}</div><div>
      ${section('Permissions', `<div class="ws-policy"><p>Scheduled research <strong>${research.settings?.auto_scan ? 'On' : 'Off'}</strong></p>
          ${link('Research settings', 'assistant')}<p>Publishing autopilot <strong>${policy.autopilot_enabled ? 'On' : 'Off'}</strong></p>
          ${policy.autopilot_enabled ? '<button class="btn small ghost" data-action="pause-autopilot">Pause autopilot</button>' : ''}
          ${link('Publishing approval settings', 'accounts')}<p>Each clip and destination is checked for an existing publishing request.</p></div>`)}
      ${section('Execution history', history.length ? `<div class="ws-history">${history.map(item =>
        `<a href="${item.url}"><strong>${esc(item.title || 'Publishing request')}</strong><small>${esc(item.status)} · ${esc(fmtTimestamp(item.time))}</small></a>`).join('')}</div>` :
        '<p class="ws-muted-note">Activity appears here after the first project or publishing request.</p>')}
      </div></div>`;
  }

  async function refreshHealth() {
    try {
      const [system, app] = await Promise.all([api('/api/workstation/health'), api('/api/health')]);
      const target = $('#ws-health-body');
      if (!target) return;
      const percent = value => value == null ? 'Unavailable' : `${value}%`;
      const activity = system.active_job;
      const renderSpeed = system.last_render_speed;
      const test = S.lastModelCheck;
      const checked = test?.provider === app.provider && test.endpoint === S.settings.base_url && test.model === app.model;
      const connection = checked ? (test.ok ? 'Last check passed' : 'Last check failed') : 'Test in Settings';
      target.innerHTML = `<dl class="ws-health-grid">${[
        ['CPU utilization', system.cpu_percent == null && system.memory_percent != null ? 'Sampling…' : percent(system.cpu_percent)],
        ['RAM usage', percent(system.memory_percent)], ['GPU utilization', percent(system.gpu_percent)],
        ['Free disk', humanBytes(system.disk_free_bytes)], ['Media worker', system.job_worker ? (activity ? 'Running' : 'Idle') : 'Stopped'],
        ['Queued jobs', String(system.queued_jobs)], ['Last render + verification', renderSpeed == null ? 'Unavailable' : `${renderSpeed}× real time`],
        ['Model gateway', `${app.provider === 'openai_compatible' ? 'API router' : 'Local model'} · ${connection}`],
      ].map(([label, value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>
      ${activity ? `<h3>${esc(titleFor(activity.stage))}</h3><p>${esc(activity.detail || '')}</p>
        <small>Last progress ${activity.last_progress_at ? esc(fmtTimestamp(activity.last_progress_at)) : 'waiting'}.</small>` : ''}
      ${system.errors.length ? `<h3>Recent errors</h3><ul>${system.errors.map(error =>
        `<li>${esc(titleFor(error.stage))} · ${esc(error.message)}</li>`).join('')}</ul>` : ''}`;
    } catch (error) {
      const target = $('#ws-health-body');
      if (target) target.textContent = error.message;
    }
  }

  function health() {
    openDialog('System health', '<div class="dialog-body" id="ws-health-body" aria-live="polite">Sampling local resources…</div><div class="dialog-footer"><button class="btn ghost" data-view="settings">Connection settings</button><button class="btn" data-action="close-dialog">Done</button></div>');
    refreshHealth();
    const timer = setInterval(() => {
      if ($('#ws-health-body') && $('#app-dialog').open) refreshHealth();
      else clearInterval(timer);
    }, 3000);
    $('#app-dialog').addEventListener('close', () => clearInterval(timer), {once:true});
  }

  return {heading, sourceId, pipeline, studioActivity, studioPipeline, projects, projectResults,
    sourceTimeline, previewSource, clipRail, loadAutomation, automation, health};
})();
