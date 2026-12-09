'use strict';

const ICONS = {
  calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 11h18m-14 5h3m4 0h3"/>',
  music:'<path d="M9 18V5l11-2v13M9 9l11-2"/><ellipse cx="6" cy="18" rx="3" ry="2.5"/><ellipse cx="17" cy="16" rx="3" ry="2.5"/>',
  studio:'<rect x="3" y="4" width="18" height="16" rx="3"/><path d="m10 8 6 4-6 4z"/>',
  layers:'<rect x="3" y="6" width="15" height="15" rx="2"/><path d="M7 3h12a2 2 0 0 1 2 2v12"/>',
  sliders:'<path d="M4 7h7m4 0h5M4 17h11m4 0h1"/><circle cx="13" cy="7" r="2"/><circle cx="17" cy="17" r="2"/>',
  chart:'<path d="M4 4v16h16M8 15v-4m5 4V7m5 8v-6"/>',
  settings:'<path d="m9 3-.6 2.4-2.1 1.2L4 6l-2 3.5 1.7 1.8v2.4L2 15.5 4 19l2.3-.6 2.1 1.2L9 22h4l.6-2.4 2.1-1.2 2.3.6 2-3.5-1.7-1.8v-2.4L20 9.5 18 6l-2.3.6-2.1-1.2L13 3z" transform="translate(1 -1) scale(.95)"/><circle cx="11.5" cy="11.5" r="3"/>',
  shield:'<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6z"/><path d="m8 12 3 3 5-6"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
  upload:'<path d="M12 16V4m-4 4 4-4 4 4M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
  link:'<path d="m10 13 4-4M8 16l-1 1a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0m2 1 1-1a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0" transform="translate(1 1)"/>',
  video:'<rect x="3" y="5" width="13" height="14" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
  spark:'<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5zM20 2v4m-2-2h4"/>',
  text:'<path d="M4 5h16M12 5v15M8 20h8M4 5v3m16-3v3"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  download:'<path d="M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4"/>',
  folder:'<path d="M3 7V5a2 2 0 0 1 2-2h5l3 3h6a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
  play:'<path d="m9 5 11 7-11 7z"/>',
  pause:'<path d="M8 5v14M16 5v14"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  alert:'<path d="m12 3 10 18H2zM12 9v5m0 3h.01"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.01"/>',
  refresh:'<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 7a7 7 0 0 1 12-2l2 3M4 16l2 3a7 7 0 0 0 12-2"/>',
  back:'<path d="m14 6-6 6 6 6"/>',
  copy:'<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V4a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h4"/>',
  cut:'<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="m8 8 13 13M8 16 21 3"/>',
  eye:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  trash:'<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
  save:'<path d="M4 3h13l4 4v14H3V3zM7 3v6h9V3M7 21v-8h10v8"/>',
  terminal:'<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m6 8 4 4-4 4m7 0h5"/>',
  search:'<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
  lock:'<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M7 10V7a5 5 0 0 1 10 0v3"/>',
  edit:'<path d="m15 4 5 5M3 21l5-1L21 7l-5-5L3 15z"/>'
};
const icon = (name, size = 18) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.studio}</svg>`;
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clone = value => JSON.parse(JSON.stringify(value));
const $ = (q, scope = document) => scope.querySelector(q);
const $$ = (q, scope = document) => [...scope.querySelectorAll(q)];
const num = (v, fallback = 0) => Number.isFinite(Number(v)) ? Number(v) : fallback;
const fmtTime = value => {const s = Math.max(0, num(value)); return `${Math.floor(s/60)}:${Math.floor(s%60).toString().padStart(2,'0')}`;};
const elapsedTime = job => {const start=job.operation_started_at||job.created_at;const end=isActive(job)?Date.now():new Date(job.operation_finished_at||job.updated_at||start).getTime();const seconds=Math.max(0,Math.floor((end-new Date(start).getTime())/1000));if(!Number.isFinite(seconds))return '—';return seconds>=3600?`${Math.floor(seconds/3600)}:${String(Math.floor(seconds/60)%60).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`:fmtTime(seconds);};
const fmtDate = value => {const d = new Date(value);return Number.isNaN(d.getTime()) ? '—' : d.toLocaleDateString(undefined,{month:'short',day:'numeric'});};
const fmtTimestamp = (value, timezone) => {try{return new Date(value).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZone:timezone || undefined});}catch{return String(value || '');}};
const fmtNumber = v => new Intl.NumberFormat().format(num(v));
const humanBytes = bytes => bytes > 1024**3 ? `${(bytes/1024**3).toFixed(1)} GB` : `${(bytes/1024**2).toFixed(1)} MB`;
const mediaUrl = value => {if(!value)return '';try{const u = new URL(value,location.origin);return u.origin===location.origin && u.pathname.startsWith('/api/') ? u.href : '';}catch{return '';}};
const DEFAULTS = {analysis_mode:'native',clip_count:3,min_duration:20,max_duration:60,caption_preset:'impact',framing:'blur',output_aspect:'portrait',crop_x:.5,crop_y:.5,captions:true,hook_overlay:true,remove_silence:true,silence_threshold:.4,silence_keep:.2,zoom:false,normalize_audio:true,font_size:64,safe_bottom:260,accent_color:'#D8F36A',creator_timezone:'Asia/Manila',audience_timezone:'Asia/Manila',audience_confirmed:false,post_hour:19,spacing_hours:24,auto_render:false,language:null};
const WORDS_PER_PAGE = 250;
const STAGE_NAMES = {ingest:'Preparing source',transcribe:'Transcribing speech',scout:'Finding meaningful moments',critic:'Reviewing context',prepare:'Preparing clip previews',review:'Ready for your review',render:'Rendering clean exports',complete:'Exports ready'};
const S = {view:'studio',jobs:[],job:null,clip:null,transcript:null,settings:{defaults:DEFAULTS},health:null,presets:[],lastModelCheck:null,sourceTab:'url',file:null,transcriptFile:null,newSettings:{...DEFAULTS},newName:'',newUrl:'',manual:false,editorTab:'transcript',platform:'tiktok',wordMode:'range',rangeAnchor:null,draft:null,dirty:false,pollTimer:null,routeToken:0,routeRequest:0,activeHash:'#studio',jobFilter:'all',projectSearch:'',projectSort:'recent',projectLayout:localStorage.getItem('mindcut.project-layout')==='list'?'list':'grid',uploading:false,manualRange:null,manualAnchor:null,transcriptPage:0,manualPage:0,ready:false,usingPreset:null};

async function api(path, options = {}) {
  const opts = {...options,headers:{...(options.headers||{})}};
  if(opts.method && opts.method!=='GET') opts.headers['X-MindCut-Client']='studio';
  if(opts.body && !(opts.body instanceof FormData) && typeof opts.body!=='string'){opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(opts.body);}
  let response;
  try{response=await fetch(path,opts);}catch{throw new Error('The local server is not responding. Check that MindCut Studio is running, then try again.');}
  if(!response.ok){let data;try{data=await response.json();}catch{data={detail:`Request failed (${response.status}).`};}let detail=data.detail||data.error||`Request failed (${response.status}).`;if(Array.isArray(detail))detail=detail.map(e=>`${(e.loc||[]).slice(1).join('.')}: ${e.msg}`).join('; ');if(typeof detail!=='string')detail=JSON.stringify(detail);throw Object.assign(new Error(detail),{status:response.status});}
  if(response.status===204)return null;
  return response.json();
}
function toast(message, error=false){const region=$('#toast-region');const item=document.createElement('div');item.className=`toast${error?' error':''}`;item.innerHTML=`${icon(error?'alert':'check',17)}<p>${esc(message)}</p><button aria-label="Dismiss notification">×</button>`;item.querySelector('button').onclick=()=>item.remove();region.append(item);setTimeout(()=>item.remove(),error?10000:5000);}
async function busy(button, fn){const original=button?.innerHTML;if(button){button.disabled=true;button.innerHTML='<span class="loader"></span> Working…';}try{return await fn();}catch(error){toast(error.message,true);return null;}finally{if(button?.isConnected){button.disabled=false;button.innerHTML=original;}}}
function hydrateIcons(){ $$('[data-icon]').forEach(el=>{el.innerHTML=icon(el.dataset.icon);}); }
function isActive(job){return job && ['queued','running'].includes(job.status);}
function isEditable(){return S.job && !isActive(S.job);}
function hasCurrentExport(c){return c.export_url && c.export_revision===c.revision && c.qa?.passed!==false;}
function canScheduleExport(clip){return hasCurrentExport(clip) && clip.settings?.output_aspect!=='landscape';}
function statusTag(status){const names={queued:'Queued',running:'Processing',review:'Ready to review',completed:'Completed',failed:'Needs attention',cancelled:'Cancelled',interrupted:'Interrupted'};const type={completed:'green',review:'green',failed:'red',interrupted:'amber',cancelled:'amber'};return `<span class="tag ${type[status]||''}">${esc(names[status]||status||'Ready')}</span>`;}
const draftState={timer:null, writes:Promise.resolve(), request:null, undo:[], baseline:'', undoEntry:null, generation:0, recovered:null};

function editFields(clip){
  return {start_word_id:clip.start_word_id, end_word_id:clip.end_word_id, metadata:clip.metadata||{},
    settings:clip.settings||{}, word_overrides:clip.word_overrides||{}, excluded_word_ids:clip.excluded_word_ids||[]};
}
const clipAddress=(job,clip)=>'/api/jobs/'+encodeURIComponent(job.id)+'/clips/'+encodeURIComponent(clip.id);

function writeRecoveredDraft(address, value){
  const options=value?{method:'PUT',body:value,keepalive:true}:{method:'DELETE',keepalive:true};
  const operation=draftState.writes.catch(()=>{}).then(()=>api(address+'/draft',options));
  draftState.writes=operation;
  return operation;
}

function flushDraft(){
  clearTimeout(draftState.timer);
  if(!S.dirty || !S.clip || !S.draft)return draftState.writes;
  return writeRecoveredDraft(clipAddress(S.job,S.clip),
    {base_revision:S.clip.edit_revision||0,patch:clone(editFields(S.draft))});
}

function initDraft(clip, recovery=null){
  draftState.undo=[];
  draftState.generation=0;
  draftState.recovered=recovery;
  draftState.baseline=JSON.stringify(editFields(clip));
  draftState.undoEntry=editFields(clone(clip));
  S.draft=clone(clip);
  S.dirty=false;
  if(recovery && recovery.base_revision===(clip.edit_revision||0)){
    S.draft={...S.draft,...recovery.patch};
    markDirty(false);
    draftState.recovered=null;
  }
}

function updateSaveState(){
  const p=$('#editor-save-state');
  if(p){
    p.textContent=draftState.request?'Saving…':S.dirty?'Unsaved changes':`Saved · Revision ${S.clip.revision}`;
    p.classList.toggle('dirty',S.dirty);
  }
  const b=$('#save-clip');
  if(b)b.disabled=!S.dirty||!isEditable()||!!draftState.request;
  const undo=$('[data-action="undo-edit"]');
  if(undo)undo.disabled=!draftState.undo.length||!isEditable();
}

function markDirty(remember=true){
  if(!S.draft || !S.clip)return;
  if(remember && draftState.undoEntry && JSON.stringify(editFields(S.draft))!==JSON.stringify(draftState.undoEntry)){
    draftState.undo.push(draftState.undoEntry);
    if(draftState.undo.length>25)draftState.undo.shift();
  }
  draftState.undoEntry=clone(editFields(S.draft));
  draftState.generation++;
  S.dirty=JSON.stringify(draftState.undoEntry)!==draftState.baseline;
  clearTimeout(draftState.timer);
  if(S.dirty)draftState.timer=setTimeout(()=>flushDraft().catch(()=>{}),275);
  else if(!draftState.recovered)writeRecoveredDraft(clipAddress(S.job,S.clip),null).catch(()=>{});
  updateSaveState();
}

async function leaveEditor(){
  if(draftState.request){toast('Wait for this clip to finish saving.');return false;}
  if(!S.dirty)return true;
  if(!confirm('Leave this clip and keep your edits as a recovery draft?'))return false;
  try{await flushDraft();return true;}
  catch{toast('The recovery draft could not be saved. Save the clip or try leaving again.',true);return false;}
}

function navigate(hash){
  if(location.hash===hash)loadRoute();
  else location.hash=hash;
}
function setView(view){navigate(`#${view}`);}
function updateChrome(){const names={studio:'Studio',projects:'Projects',presets:'Style presets',performance:'Performance',assistant:'AI Assistant',automation:'Automation',settings:'Settings',accounts:'Accounts',publishing:'Publishing',job:'Project',editor:'Clip editor'};$('#breadcrumb-current').textContent=S.view==='job'?(S.job?.name||'Project'):names[S.view]||'Studio';$$('.nav-item[data-view]').forEach(b=>{const active=b.dataset.view===S.view || ((S.view==='job'||S.view==='editor')&&b.dataset.view==='projects');b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});$('#project-count').textContent=S.jobs.length;const apiMode=(S.health?.provider||S.settings.provider)==='openai_compatible';const remote=S.health ? !S.health.local_mode : false;$('#connection-badge').innerHTML=`<span class="status-dot ${S.health?'':'amber'}"></span>${apiMode?'API router · local media':remote?'Remote AI · local media':'Local workspace'}`;$('#settings-indicator').innerHTML=(S.health&&!S.health.ok)?'<span class="status-dot amber"></span>':'';const version=$('#app-version');if(version)version.textContent=S.health?.version?`MindCut Studio ${S.health.version}`:'MindCut Studio';}
function render(){updateChrome();let html='';switch(S.view){case 'studio':html=renderStudio();break;case 'projects':html=Workstation.projects();break;case 'automation':html=Workstation.automation();break;case 'job':html=renderJob();break;case 'editor':html=renderEditor();break;case 'presets':html=renderPresets();break;case 'performance':html=renderPerformance();break;case 'assistant':html=CreatorAssistant.render();break;case 'settings':html=renderSettings();break;case 'accounts':html=PublishingUI.renderAccounts();break;case 'publishing':html=PublishingUI.renderPublishing();break;}patchView(html);hydrateIcons();bindLocal();globalThis.MindCutPreview?.mountAll();}
// Keep a source player continuously connected while processing updates arrive.
// Moving an iframe out of the document would restart its browsing context.
function patchView(html) {
  const view = $('#view');
  const current = view.querySelector('#job-screen');
  if (S.view === 'job' && current?.dataset.jobId === S.job?.id) {
    const template = document.createElement('template');
    template.innerHTML = html;
    const next = template.content.querySelector('#job-screen');
    const heading = current.querySelector('#job-heading');
    const body = current.querySelector('#job-live-content');
    const nextHeading = next?.querySelector('#job-heading');
    const nextBody = next?.querySelector('#job-live-content');
    if (heading && body && nextHeading && nextBody) {
      heading.replaceChildren(...nextHeading.childNodes);
      const openPhases=new Set($$('.ws-phase[open]',body).map(stage=>stage.dataset.phase));
      body.replaceChildren(...nextBody.childNodes);
      $$('.ws-phase',body).forEach(stage=>stage.open=openPhases.has(stage.dataset.phase));
      const preview = current.querySelector('#job-source-preview');
      const nextPreview = next.querySelector('#job-source-preview');
      if (preview && nextPreview && preview.dataset.sourceUrl === nextPreview.dataset.sourceUrl) {
        preview.dataset.localVideoUrl = nextPreview.dataset.localVideoUrl || '';
      } else {
        preview?.remove();
        if (nextPreview) body.before(nextPreview);
      }
      return;
    }
  }
  globalThis.MindCutPreview?.unmountAll();
  globalThis.MindCutFraming?.unmount();
  view.innerHTML = html;
  if (S.view === 'editor') mountFramingEditor();
}
function patchStages(node,html){if(!node)return;const open=new Set($$('.ws-phase[open]',node).map(stage=>stage.dataset.phase));node.innerHTML=html;$$('.ws-phase',node).forEach(stage=>stage.open=open.has(stage.dataset.phase));}
function renderLoading(message='Loading project…'){ globalThis.MindCutPreview?.unmountAll();globalThis.MindCutFraming?.unmount();$('#view').innerHTML=`<div class="loading-state"><span class="loader"></span><p>${esc(message)}</p></div>`; }
async function loadRoute(){
  if(!S.ready)return;
  const hash=location.hash||'#studio';
  const request=++S.routeRequest;
  if(S.view==='editor' && !await leaveEditor()){
    if(request===S.routeRequest)history.replaceState(null,'',S.activeHash);
    return;
  }
  if(request!==S.routeRequest)return;
  const token=++S.routeToken;
  // Finish a pasted Buffer key before replacing the form. The next screen must
  // not imply that a debounce timer has already written the credential.
  if(PublishingUI.hasPending()){
    try{await PublishingUI.flush();}
    catch(error){toast('Your Buffer API key could not be saved. Use Save API key to retry before leaving this screen.',true);return;}
    if(token!==S.routeToken)return;
  }
  S.activeHash=hash;
  closeDialog();
  $('.sidebar').classList.remove('open');
  const parts=hash.slice(1).split('/');const target=parts[0];S.dirty=false;S.draft=null;S.rangeAnchor=null;try{if(target==='job'||target==='clip'){renderLoading();const job=await api(`/api/jobs/${encodeURIComponent(parts[1])}`);if(token!==S.routeToken)return;S.job=job;S.view=target==='clip'?'editor':'job';if(target==='clip'){S.clip=(job.clips||[]).find(c=>c.id===parts[2]);if(!S.clip)throw new Error('This clip could not be found in the project.');S.editorTab='transcript';
    const [transcript,recovery]=await Promise.all([
      api(`/api/jobs/${encodeURIComponent(job.id)}/transcript`),
      api(clipAddress(job,S.clip)+'/draft').catch(()=>({draft:null})),
    ]);
    if(token!==S.routeToken)return;
    S.transcript=transcript;S.transcriptQuery='';S.transcriptMatch=-1;S.transcriptSearchStatus='';
    initDraft(S.clip,recovery.draft);S.transcriptPage=Math.max(0,Math.floor(S.transcript.words.findIndex(w=>w.id===S.clip.start_word_id)/WORDS_PER_PAGE));}else S.clip=null;}else{S.view=['studio','projects','presets','performance','settings','accounts','publishing','assistant','automation'].includes(target)?target:'studio';if(S.view==='accounts'||S.view==='publishing')await PublishingUI.load(S.view);if(S.view==='performance')await PerformanceDesk.load();if(S.view==='assistant')await CreatorAssistant.load();if(S.view==='automation')await Workstation.loadAutomation();if(S.view==='presets')S.presets=(await api('/api/presets')).presets||[];if(S.view==='settings'){const [settings,health]=await Promise.all([api('/api/settings'),api('/api/health')]);S.settings=settings;S.health=health;await loadCacheStats();}}if(token!==S.routeToken)return;render();startPolling();}catch(error){if(token!==S.routeToken)return;$('#view').innerHTML=`<div class="error-panel">${icon('alert')}<div><h3>We couldn’t open that view</h3><p>${esc(error.message)}</p><div class="btn-row"><button class="btn" data-view="studio">Back to studio</button><button class="btn ghost" data-action="reload-route">Try again</button></div></div></div>`;toast(error.message,true);}}
async function refreshJobs(){const data=await api('/api/jobs');S.jobs=data.jobs||[];updateChrome();startPolling();}
async function loadCacheStats(){try{const data=await api('/api/cache/stats');const el=$('#cache-stats');if(el){const validGB=(data.valid_bytes||0)/1073741824;const totalGB=(data.total_bytes||0)/1073741824;const expiredGB=(data.expired_bytes||0)/1073741824;el.innerHTML=`<div class="cache-stat"><span class="cache-stat-value">${validGB.toFixed(2)} GB</span><span class="cache-stat-label">Valid cache</span></div><div class="cache-stat"><span class="cache-stat-value">${expiredGB.toFixed(2)} GB</span><span class="cache-stat-label">Expired (cleanable)</span></div><div class="cache-stat"><span class="cache-stat-value">${totalGB.toFixed(2)} GB</span><span class="cache-stat-label">Total on disk</span></div>`;}}catch(error){const el=$('#cache-stats');if(el)el.textContent='Could not load cache stats.';}}
async function cleanCache(){try{const data=await api('/api/cache/clean',{method:'POST'});toast(`Cache cleaned: ${data.removed} entries removed, ${(data.freed_bytes/1073741824).toFixed(2)} GB freed.`);await loadCacheStats();}catch(error){toast(error.message,true);}}
function startPolling(){if(S.pollTimer)clearTimeout(S.pollTimer);S.pollTimer=null;if(S.jobs.some(isActive)||isActive(S.job)||PublishingUI.shouldPoll()||S.view==='automation')S.pollTimer=setTimeout(poll,S.view==='automation'?4000:1500);}
async function poll(){
  S.pollTimer=null;
  const token=S.routeToken, jobId=S.job?.id;
  const current=()=>token===S.routeToken && jobId===S.job?.id;
  try{
    const jobs=await api('/api/jobs');
    if(!current())return;
    S.jobs=jobs.jobs||[];
    if(jobId && ['job','editor'].includes(S.view)){
      const job=await api('/api/jobs/'+encodeURIComponent(jobId));
      if(!current() || draftState.request || S.jobMutation)return;
      const wasActive=isActive(S.job);
      S.job=job;
      if(S.view==='job')render();
      else if(S.dirty){
        if(wasActive&&!isActive(job))render();
      }else{
        const clip=job.clips.find(item=>item.id===S.clip?.id);
        if(clip){
          S.clip=clip;
          if(wasActive&&isActive(job)&&$('#editor-progress'))patchStages($('#editor-progress'),renderProgress(job));
          else if(wasActive||isActive(job)){
            if(wasActive&&!isActive(job)){
              const transcript=await api(`/api/jobs/${encodeURIComponent(jobId)}/transcript`);
              if(!current()||S.dirty||draftState.request)return;
              S.transcript=transcript;
            }
            initDraft(clip,draftState.recovered);
            render();
          }
        }
      }
      if(wasActive&&!isActive(job))toast(job.status==='failed'?(job.error||'The job needs attention.'):
        job.status==='completed'?'Your verified exports are ready.':'Your project is ready to review.',job.status==='failed');
    }else if(S.view==='projects')renderProjectResults();
    else if(S.view==='automation'){
      await Workstation.loadAutomation();
      if(current()&&!$('#app-dialog').open)patchStages($('#view'),Workstation.automation());
    }else if(S.view==='publishing')await PublishingUI.poll();
    else if(S.view==='studio'&&$('#recent-projects')){
      $('#recent-projects').innerHTML=recentProjects();patchStages($('#studio-pipeline'),Workstation.studioPipeline());
    }
    if(current())updateChrome();
  }catch(error){console.warn('Progress refresh:',error.message);}
  finally{startPolling();}
}

function readinessStrip(){if(!S.health)return '';const missing=[];if(!S.health.ffmpeg||!S.health.ffprobe)missing.push('FFmpeg');if(!S.health.transcription_installed)missing.push('transcription');if(!missing.length)return '';return `<div class="setup-strip">${icon('info',18)}<p><strong>One quick setup before your first clip.</strong> Configure ${esc(missing.join(' and '))} to process your videos.</p><button class="text-button" data-view="settings">Check setup</button></div>`;}
function renderStyleArt(preset='impact'){return `<div class="style-art"><span class="art-cross">＋</span><div class="art-orbit" aria-hidden="true"></div><div class="style-demo-caption ${esc(preset)}">MAKE<br><mark>THEM</mark><br>THINK.</div><span class="style-art-label">CAPTION STYLE PREVIEW</span></div>`;}
function analysisOptions(mode){return [['native','Native · AI Scout and Critic'],['clipsai','ClipsAI · local transcript discovery'],['hybrid','Hybrid · local discovery and AI context review']].map(([key,label])=>`<option value="${key}" ${(mode||'native')===key?'selected':''}>${label}</option>`).join('');}
function renderStudio(){const s=S.newSettings;return `${Workstation.heading('Studio','Import a source, set your clip defaults, and follow processing.','<button class="btn ghost" data-view="automation">Open automation</button>')}${readinessStrip()}<div class="intake-layout"><section class="panel intake-panel"><div class="panel-head"><h2>Import video</h2></div><form id="create-project-form"><div class="source-tabs" role="tablist" aria-label="Video source"><button type="button" class="source-tab ${S.sourceTab==='url'?'active':''}" data-action="source-tab" data-tab="url" role="tab" aria-selected="${S.sourceTab==='url'}">${icon('link',16)}YouTube link</button><button type="button" class="source-tab ${S.sourceTab==='upload'?'active':''}" data-action="source-tab" data-tab="upload" role="tab" aria-selected="${S.sourceTab==='upload'}">${icon('upload',16)}Local video</button></div>${S.sourceTab==='upload'?`<div class="dropzone" id="dropzone" role="button" tabindex="0" aria-label="Choose a video file">${S.file?`<div class="file-chip"><div class="dropzone-icon">${icon('video',24)}</div><div><h3>${esc(S.file.name)}</h3><p>${humanBytes(S.file.size)} · Ready to upload</p></div><button class="icon-button" type="button" data-action="clear-file" aria-label="Remove selected file">${icon('close',17)}</button></div>`:`<div class="dropzone-icon">${icon('upload',24)}</div><h3>Drop a local video</h3><p>Drag your video here, or <span>browse files</span></p><small>MP4 · MKV · MOV · WEBM</small>`}</div><input type="file" id="video-file" class="hide" accept="video/*,.mkv" aria-label="Video file">`:`<div class="dropzone link-dropzone" id="link-dropzone" tabindex="0" aria-label="Drop a YouTube link to start automatic import"><div class="dropzone-icon">${icon('link',25)}</div><h3>Drop a YouTube video link</h3><p id="drop-mode-description">${S.manual?'Download and transcription start automatically. You choose the moments.':'Download, transcription, and AI clip selection start automatically.'}</p></div><div class="paste-link-field"><label for="source-url">Or paste a video link</label><div class="link-input-row"><input id="source-url" name="url" type="url" placeholder="https://www.youtube.com/watch?v=…" value="${esc(S.newUrl)}" autocomplete="off" spellcheck="false"><button type="button" class="btn ghost" data-action="paste-youtube-link" title="Paste a link from your clipboard">${icon('copy',16)}Paste</button></div><small>Drop starts immediately with your settings below. Pasted links start when you choose Import.</small></div><div data-youtube-preview data-preview-input="source-url"></div>`}<div class="intake-options"><div class="field"><label for="clip-count">Target clips</label><select id="clip-count" name="clip_count">${Array.from({length:10},(_,i)=>`<option value="${i+1}" ${s.clip_count===i+1?'selected':''}>${i+1} ${i?'clips':'clip'}</option>`).join('')}</select></div><div class="field"><label>Clip length <span class="quiet">· seconds</span></label><div class="range-pair"><input name="min_duration" type="number" min="5" max="180" value="${s.min_duration}" aria-label="Minimum clip duration"><span>–</span><input name="max_duration" type="number" min="5" max="180" value="${s.max_duration}" aria-label="Maximum clip duration"></div></div><div class="field"><label for="caption-preset">Caption style</label><select id="caption-preset" name="caption_preset"><option value="impact" ${s.caption_preset==='impact'?'selected':''}>Impact</option><option value="minimal" ${s.caption_preset==='minimal'?'selected':''}>Minimal</option><option value="editorial" ${s.caption_preset==='editorial'?'selected':''}>Editorial</option></select></div></div>${S.usingPreset?`<p class="small-text accent" style="margin-top:12px">${icon('check',14)} ${esc(S.usingPreset)} preset applied</p>`:''}<details class="advanced-settings"><summary>Project options</summary><div class="advanced-content"><div class="field"><label for="project-name">Project name <span class="quiet">· optional</span></label><input id="project-name" name="name" maxlength="120" placeholder="A conversation about confidence" value="${esc(S.newName)}"></div><div class="field-row"><div class="field"><label for="initial-framing">Framing</label><select id="initial-framing" name="framing"><option value="blur" ${s.framing==='blur'?'selected':''}>Full frame + blur</option><option value="crop" ${s.framing==='crop'?'selected':''}>Vertical crop</option><option value="speaker" ${s.framing==='speaker'?'selected':''}>Speaker-aware crop (optional OpenCV)</option></select></div><div class="field"><label for="source-language">Spoken language</label><input id="source-language" name="language" value="${esc(s.language||'')}" placeholder="Auto-detect (or en, fil…)"></div></div><label class="check-label"><input type="checkbox" name="remove_silence" ${s.remove_silence?'checked':''}>Trim long silent gaps while preserving words</label><label class="check-label"><input type="checkbox" name="normalize_audio" ${s.normalize_audio?'checked':''}>Normalize speech loudness</label><div class="field"><label for="analysis-mode">Clip discovery</label><select id="analysis-mode" name="analysis_mode">${analysisOptions(s.analysis_mode)}</select><small>ClipsAI runs locally. Hybrid adds FreeLLMAPI context review.</small></div><label class="check-description"><input type="checkbox" name="manual" ${S.manual?'checked':''}><span>Choose moments manually<small>Transcribe locally, then select clips yourself. No editorial model required.</small></span></label><label class="check-description"><input type="checkbox" name="auto_render" ${s.auto_render?'checked':''}><span>Render automatically after preparation<small>Otherwise, review clips before the full-resolution export.</small></span></label><div class="transcript-import-label"><div>Already have word timings?<small>Optional JSON transcript import</small></div><button class="btn small ghost" type="button" data-action="choose-transcript">${S.transcriptFile?'Replace':'Choose JSON'}</button><input type="file" id="transcript-file" class="hide" accept=".json,application/json" aria-label="Import timed transcript JSON"></div>${S.transcriptFile?`<small class="accent">${esc(S.transcriptFile.name)} <button type="button" class="text-button" data-action="clear-transcript">Remove</button></small>`:''}</div></details><div class="submit-row"><button type="submit" class="btn primary" id="create-project-btn" ${S.uploading?'disabled':''}>${S.uploading?`<span class="loader"></span> ${S.sourceTab==='url'?'Starting import…':'Uploading…'}`:`${icon(S.sourceTab==='url'?'download':'spark',18)}${createButtonText()}`}</button></div><div id="upload-status" class="upload-progress" role="status"></div></form></section><aside class="panel style-preview-panel"><header class="ws-section-head"><h2>Caption preview</h2><span class="mono quiet">9:16</span></header><div id="style-preview">${renderStyleArt(s.caption_preset)}</div><button class="text-button" data-view="presets">Browse style presets</button></aside></div>${Workstation.studioActivity()}`;}
function recentProjects(){return S.jobs.length?`<div class="project-list">${S.jobs.slice(0,3).map(projectRow).join('')}</div>`:`<div class="recent-empty">${icon('layers',22)}<span>Your projects will live here. Start with a video above.</span></div>`;}
function projectRow(j){return `<button class="project-row" data-action="open-job" data-id="${esc(j.id)}"><span class="project-avatar">${icon('video',20)}</span><span class="project-title"><strong>${esc(j.name||j.source_name||'Untitled project')}</strong><small>${esc(j.source_name||j.source_type||'Video')} · ${fmtDate(j.created_at)}</small></span><span class="project-meta">${(j.clips||[]).length} clips<small>${j.source_info?.duration?fmtTime(j.source_info.duration):'Source processing'}</small></span>${statusTag(j.status)}</button>`;}
function renderProgress(job){
  return `<section class="panel ws-section ws-job-progress" id="live-progress"><header class="ws-section-head"><div><h2>Processing</h2><p>${esc(job.detail || STAGE_NAMES[job.stage] || 'Project activity')}</p></div><span class="mono quiet">${elapsedTime(job)} elapsed</span></header>${Workstation.pipeline(job)}</section>`;
}

function renderJobSourcePreview(job) {
  if (job.source_type !== 'url' || !job.source_url) return '';
  let source;
  try {source = MindCutLinks.parseYouTubeUrl(job.source_url).url;} catch {return '';}
  return `<div id="job-source-preview" data-youtube-preview data-source-url="${esc(source)}" data-local-video-url="${esc(mediaUrl(job.source_video_url))}"></div>`;
}
function exportFolderControls(job){
  const folder=job.export_folder;
  const unavailable=isActive(job)||!S.health?.desktop_mode;
  return `<section class="panel ws-file-repair">
    <div><h3>Save videos to a folder</h3><p>${folder?esc(folder):
      'Choose a parent folder. MindCut creates a project folder there and copies verified MP4s into it.'}</p></div>
    <div class="btn-row">
      <button class="btn small" data-action="choose-export-folder" ${unavailable?'disabled':''}>${icon('folder',15)} ${folder?'Change parent folder':'Choose folder'}</button>
      ${folder?`<button class="btn small ghost" data-action="open-export-folder" ${!S.health?.desktop_mode?'disabled':''}>Open saved videos</button>
      <button class="text-button" data-action="clear-export-folder" ${isActive(job)?'disabled':''}>Stop saving copies</button>`:''}
    </div>${!S.health?.desktop_mode?'<small>Folder selection is available in the Windows app.</small>':''}
  </section>`;
}

function repairSource(job){
  if(!job.source_missing)return '';
  const editable=!isActive(job);
  return `<section class="warning-list ws-file-repair">
    <div><h3>Source video is missing</h3><p>${job.source_type==='url'?
      'Download the source again to recover this project. MindCut checks the replacement before using the saved edits.':
      'Choose the original video to restore its transcript and clip timings.'}</p></div>
    <div class="btn-row">${job.source_type==='url'?
      `<button class="btn small" data-action="job-action" data-command="resume" ${editable?'':'disabled'}>Redownload source</button>`:
      `<button class="btn small" data-action="locate-source" ${editable?'':'disabled'}>Locate source</button><input type="file" class="hide" id="relink-file" aria-label="Original video file" accept="video/*,.mkv,.avi,.m4v">`}</div></section>`;
}

function renderJob(){const j=S.job;if(!j)return '';const clips=j.clips||[];const active=isActive(j);const exports=clips.filter(hasCurrentExport);return `<div id="job-screen" data-job-id="${esc(j.id)}"><div id="job-heading"><section class="page-heading job-header"><div><div class="eyebrow">${esc(j.manual?'MANUAL WORKSPACE':'PROJECT WORKSPACE')}</div><h1>${esc(j.name||j.source_name||'Untitled project')}</h1><p>${esc(j.source_name||'Source video')} ${j.source_info?`· ${fmtTime(j.source_info.duration)} · ${j.source_info.width} × ${j.source_info.height}`:''} · ${fmtDate(j.created_at)}</p></div><div class="heading-actions">${active?`<button class="btn ghost" data-action="job-action" data-command="cancel">${icon('close',16)}Cancel job</button>`:['failed','interrupted','cancelled'].includes(j.status)?`<button class="btn" data-action="job-action" data-command="resume">${icon('refresh',16)}Resume project</button>`:''}<button class="btn ghost" data-action="ca-project">${icon('spark',16)}Ask AI</button><button class="btn ghost" data-action="open-folder">${icon('folder',16)}Open folder</button><button class="btn ${exports.length?'primary':'ghost'}" data-action="download-bundle" ${!exports.length||active?'disabled':''}>${icon('download',16)}Download bundle</button></div></section></div>${renderJobSourcePreview(j)}<div id="job-live-content">${repairSource(j)}${exportFolderControls(j)}${!['running','queued'].includes(j.status)?`<form id="analysis-mode-form" class="btn-row" style="margin:12px 0"><label for="project-analysis-mode">Clip discovery</label><select id="project-analysis-mode" name="mode">${analysisOptions(j.settings?.analysis_mode)}</select><button class="btn small" type="submit">Run with selected mode</button></form>`:''}${j.error?`<div class="error-panel">${icon('alert',22)}<div><h3>This job needs attention</h3><p>${esc(j.error)}</p><div class="btn-row"><button class="btn small" data-action="job-action" data-command="retry">${icon('refresh',14)}Retry stage</button><button class="btn small ghost" data-view="settings">Check settings</button></div></div></div>`:''}${renderProgress(j)}${Workstation.sourceTimeline(j)}${j.warnings?.length?warningList(j.warnings):''}<div class="job-toolbar"><div><h2>${clips.length?'Your selected moments':'Your moments start here'}</h2><p>${clips.length?`${clips.length} clip${clips.length===1?'':'s'} · ${exports.length} current export${exports.length===1?'':'s'}`:active?(j.manual?'Your transcript is being prepared for manual selection.':'Clips appear after source analysis and editorial review.'):'Select words from the transcript to create a clip.'}</p></div><div class="btn-row"><button class="btn small ghost" data-action="add-manual" ${!j.word_count||active?'disabled':''}>${icon('plus',15)}Select a moment</button><a class="btn small ghost" href="/api/jobs/${encodeURIComponent(j.id)}/manifest" download>Project recipe</a><button class="btn small primary" data-action="job-action" data-command="render" ${!clips.length||active?'disabled':''}>${icon('download',15)}Render all</button></div></div>${clips.length?`<div class="clip-grid">${clips.map((c,i)=>clipCard(c,i)).join('')}</div>`:`<section class="panel empty-state"><div class="empty-icon">${icon(active?'spark':'cut',28)}</div><h2>${active?(j.manual?'Preparing your transcript.':'Looking for the moments that matter.'):'Make a thoughtful selection.'}</h2><p>${active?'Your source is being processed. The stage above shows real progress, and any completed work is saved along the way.':'Open the transcript, choose a beginning and an ending, and turn that passage into a vertical clip.'}</p>${!active&&j.word_count?'<button class="btn primary" data-action="add-manual">Select from transcript</button>':''}</section>`}<div class="secondary-grid"><section class="panel strategy-panel">${renderStrategy(j)}</section><section class="panel events-panel"><h3>${icon('clock',17)}Project activity</h3><p class="small-text muted" style="margin-top:6px">A record of completed work and useful next steps.</p><div class="events-list">${renderEvents(j.events||[])}</div></section></div></div></div>`;}
function warningList(warnings){return `<div class="warning-list"><strong>Worth reviewing</strong><ul>${warnings.map(w=>`<li>${esc(typeof w==='string'?w:w.message||JSON.stringify(w))}</li>`).join('')}</ul></div>`;}
function clipCard(c,i){const thumb=mediaUrl(c.thumbnail_url);const current=hasCurrentExport(c);const stale=c.preview_url&&c.preview_revision!==c.revision;const status=c.error?'Needs attention':current?'Export ready':stale?'Preview needs refresh':c.status==='rendering'?'Rendering':c.preview_url?'Ready to review':'Preview pending';return `<article class="clip-card"><button class="clip-card-media" data-action="open-clip" data-id="${esc(c.id)}" aria-label="Edit ${esc(c.title||'clip')}">${thumb?`<img src="${esc(thumb)}" alt="" loading="lazy">`:`<span class="media-empty">${icon('video',36)}</span>`}<span class="clip-number">CLIP ${String(i+1).padStart(2,'0')}</span><span class="play-circle">${icon('play',17)}</span><span class="clip-duration">${fmtTime(c.duration||c.source_end-c.source_start)}</span></button><div class="clip-card-body"><div class="clip-card-head"><h3>${esc(c.title||c.metadata?.hook||'Untitled moment')}</h3>${c.score!=null?`<div class="score-badge">${Math.round(c.score)}<small>VIRAL SCORE*</small></div>`:''}</div><p class="clip-theme">${esc(c.theme||'Manual selection')}</p><div class="clip-card-footer"><span class="clip-status ${c.error?'':'muted'}">${esc(status)}</span><div class="clip-card-actions">${canScheduleExport(c)?`<button class="icon-button" data-action="pub-schedule-clip" data-id="${esc(c.id)}" aria-label="Schedule this clip" title="Schedule this clip">${icon('calendar',16)}</button>`:''}${current?`<a class="icon-button" href="${esc(mediaUrl(c.export_url))}" download aria-label="Download clip">${icon('download',16)}</a>`:''}<button class="text-button" data-action="open-clip" data-id="${esc(c.id)}">Open editor</button></div></div></div></article>`;}
function renderEvents(events){if(!events.length)return '<div class="event-row"><p>Updates will appear as the project progresses.</p></div>';return events.slice(-25).reverse().map(e=>`<div class="event-row"><time>${esc(new Date(e.created_at||e.timestamp||e.time||Date.now()).toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'}))}</time><div>${e.stage?`<span class="event-stage">${esc(e.stage)}</span> `:''}<p>${esc(e.message||e.detail||e.rationale||String(e))}</p></div></div>`).join('');}
function renderStrategy(j){const st=j.strategy;if(j.manual&&!st)return `<div class="panel-head" style="margin-bottom:0"><h3>${icon('check',17)}Ready to publish</h3><span class="tag">MANUAL WORKFLOW</span></div><p>You’re choosing this project’s moments yourself. No AI posting plan has been generated.</p><ul class="checklist"><li>Review the original context and your final clip.</li><li>Write or refine the platform copy in the editor.</li><li>Render a final MP4, then choose Schedule in its editor.</li><li>Connect your accounts and approve the copy, audience, and timing.</li></ul>`;return `<div class="panel-head" style="margin-bottom:0"><h3>${icon('spark',17)}Publishing plan</h3><span class="tag">TIMING GUIDANCE</span></div>${st?`<p>${esc(st.summary||'A suggested sequence for your clips.')}</p>${(st.posts||[]).map(p=>{const c=(j.clips||[]).find(c=>c.id===p.clip_id);return `<div class="strategy-post"><span class="post-order">${String(p.order||1).padStart(2,'0')}</span><div><strong>${esc(c?.title||p.clip_id||'Clip')} <span class="quiet">· ${esc(p.platform||'')}</span></strong><p>${esc(p.reason||'')}</p>${p.audience_time?`<small>Audience: ${esc(fmtTimestamp(p.audience_time,j.settings?.audience_timezone))} · ${esc(j.settings?.audience_timezone||'')}</small>`:''}${p.creator_time?`<small>Your time: ${esc(fmtTimestamp(p.creator_time,j.settings?.creator_timezone))} · ${esc(j.settings?.creator_timezone||'')}</small>`:''}</div></div>`;}).join('')}<div class="strategy-footnote">${esc(st.evidence_basis||'Editorial suggestions, not guaranteed performance.')}${st.assumptions?.length?`<br>${st.assumptions.map(esc).join(' ')}`:''}</div>${st.checklist?.length?`<details style="margin-top:14px"><summary class="small-text muted">Before you publish</summary><ul class="checklist">${st.checklist.map(t=>`<li>${esc(t)}</li>`).join('')}</ul></details>`:''}`:`<p>Your posting plan will appear after the editorial workflow has selected clips. Timing suggestions are starting experiments, informed by your audience when data is available.</p><div class="hint-box" style="margin-top:20px"><strong>Ready when you are.</strong><br>After rendering, choose Schedule to approve automatic posting through a connected account. Publishing autopilot is a separate opt-in.</div>`}`;}

function renderEditor() {
  const j=S.job,c=S.clip,d=S.draft;
  if(!j||!c||!d)return '';
  const active=isActive(j), stale=c.preview_revision!==c.revision;
  const sourceRatio=j.source_info?.width / j.source_info?.height;
  const framing=MindCutFraming.markup({source:mediaUrl(j.source_video_url),preview:mediaUrl(c.preview_url),
    thumbnail:mediaUrl(c.thumbnail_url),sourceRatio,waveform:S.transcript?.waveform,editable:!active,stale});
  return `<div class="editor-topbar"><div class="editor-title">
    <button class="text-button" data-action="back-to-project">${icon('back',14)}Back to project</button>
    <h1>${esc(c.title||'Edit your clip')}</h1>
  </div><div class="btn-row">
    <button class="btn small ghost" data-action="delete-clip" ${active?'disabled':''}>${icon('trash',15)}Remove</button>
    <button class="btn small ghost" data-action="save-preset-dialog">${icon('sliders',15)}Save as preset</button>
    ${canScheduleExport(c)?`<button class="btn small" data-action="pub-schedule-clip" ${active?'disabled':''}>${icon('calendar',15)}Schedule</button>`:''}
    <button class="btn small primary" data-action="render-one" ${active?'disabled':''}>${icon('download',15)}Render clean MP4</button>
  </div></div>
  ${draftState.recovered?`<div class="warning-list ws-file-repair"><div><strong>Recovery draft from an earlier save</strong>
    <p>Load it to review your edits with the current saved revision.</p></div><div class="btn-row">
    <button class="btn small" data-action="recover-draft" ${active?'disabled':''}>Review draft</button>
    <button class="text-button" data-action="clear-recovered-draft">Discard recovery draft</button></div></div>`:''}
  <div id="editor-progress">${active?renderProgress(j):''}</div>
  ${c.error?`<div class="error-panel">${icon('alert')}<div><h3>This clip needs attention</h3><p>${esc(c.error)}</p><div class="btn-row"><button class="btn small" data-action="retry-clip">Retry this clip</button></div></div></div>`:''}
  <label class="ws-editor-resize">Inspector width <input type="range" id="inspector-width" min="45" max="115" value="${num(localStorage.getItem('mindcut.inspector-width') || 62)}"></label>
  <div class="ws-editor" id="clip-framing-workbench" style="--inspector-share:${num(localStorage.getItem('mindcut.inspector-width') || 62) / 100}fr">
  ${Workstation.clipRail(j,c)}
  <div class="ws-editor-media">
    ${framing.media}
    ${c.warnings?.length?warningList(c.warnings):''}
    ${c.metadata_error?warningList(['Post copy needs attention: '+c.metadata_error]):''}
  </div>
  <section class="editor-inspector framing-inspector">
    <div class="editor-tabs" role="tablist" aria-label="Clip editing tools">
      ${[['transcript','Transcript'],['style','Captions & pacing'],['copy','Post copy'],['insights','Why it works']].map(([v,t])=>`<button class="editor-tab ${S.editorTab===v?'active':''}" data-action="editor-tab" data-tab="${v}" id="clip-tab-${v}" role="tab" aria-controls="editor-content" aria-selected="${S.editorTab===v}" tabindex="${S.editorTab===v?0:-1}">${t}</button>`).join('')}
    </div>
    <div class="editor-content" id="editor-content" role="tabpanel" aria-labelledby="clip-tab-${S.editorTab}">${editorTabContent()}</div>
  </section>
  ${framing.timeline}
  <div class="framing-edit-actions">
    <div class="btn-row">
      <button class="btn small ghost" data-action="preview-one" ${active?'disabled':''}>${icon('refresh',14)}${c.preview_url?'Refresh preview':'Build preview'}</button>
      ${hasCurrentExport(c)?`<a class="btn small" href="${esc(mediaUrl(c.export_url))}" download>${icon('download',14)}Download MP4</a>`:''}
      ${c.subtitle_url&&hasCurrentExport(c)?`<a class="btn small ghost" href="${esc(mediaUrl(c.subtitle_url))}" download>${icon('text',14)}Subtitles</a>`:''}
    </div>
    <div class="framing-save">
      <button class="btn small ghost" data-action="undo-edit" ${draftState.undo.length&&!active?'':'disabled'}>Undo edit</button>
      <p id="editor-save-state" class="${S.dirty?'dirty':''}">${S.dirty?'Unsaved changes':`Saved · Revision ${c.revision}`}</p>
      <button class="btn primary small" id="save-clip" data-action="save-clip" ${!S.dirty||active?'disabled':''}>${icon('save',15)}Save changes</button>
    </div>
  </div>
  </div>
  ${exportFolderControls(j)}`;
}

function mountFramingEditor() {
  let currentWord=-1;
  MindCutFraming.mount($('#clip-framing-workbench'), {
    key:S.job.id+'/'+S.clip.id, sourceWidth:S.job.source_info?.width, sourceHeight:S.job.source_info?.height,
    duration:S.transcript?.duration || S.job.source_info?.duration,
    settings:()=>S.draft.settings,
    clips:S.job.clips.map(clip=>({start:clip.source_start,end:clip.source_end,label:clip.title,selected:clip.id===S.clip.id})),
    cues:()=>{
      const {words,start,end}=wordsForDraft();
      if(start<0 || end<start)return [];
      const selection=words.slice(start,end+1), segments=[];
      for(let i=0;i<selection.length;i+=6){
        const phrase=selection.slice(i,i+6);
        segments.push({start:phrase[0].start,end:phrase.at(-1).end,label:phrase.map(word=>word.text).join(' ')});
      }
      return segments;
    },
    range:()=>{
      const {words,start,end}=wordsForDraft();
      return {start:words[start]?.start ?? S.clip.source_start,end:words[end]?.end ?? S.clip.source_end};
    },
    change:patch=>{if(isEditable()){S.draft.settings={...S.draft.settings,...patch};markDirty();}},
    trim:(edge,seconds)=>{
      if(!isEditable())return;
      const {words,start,end}=wordsForDraft();
      const movingStart=edge==='start', key=movingStart?'start':'end';
      const first=movingStart?0:start, last=movingStart?end:words.length-1;
      if(first<0||last<first)return;
      let index=first;
      for(let n=first+1;n<=last;n++)if(Math.abs(words[n][key]-seconds)<Math.abs(words[index][key]-seconds))index=n;
      const setting=movingStart?'start_word_id':'end_word_id';
      if(S.draft[setting]!==words[index].id){
        S.draft[setting]=words[index].id;
        S.rangeAnchor=null;
        markDirty();
      }
    },
    onTrimEnd:()=>{trimExcludedToRange();markDirty(false);if(S.editorTab==='transcript')refreshEditorTab();},
    onTime:seconds=>{
      if(S.editorTab!=='transcript')return;
      const words=S.transcript?.words||[];
      let a=0,b=words.length;
      while(a<b){const middle=(a+b)>>1;if(words[middle].start<=seconds)a=middle+1;else b=middle;}
      const index=a>0&&words[a-1].end>=seconds?a-1:-1;
      const next=index<0?null:$('#transcript-words [data-index="'+index+'"]');
      if(index!==currentWord||(next&&!next.classList.contains('playing'))){
        $('#transcript-words .playing')?.classList.remove('playing');
        next?.classList.add('playing');
        currentWord=index;
      }
    },
    onError:message=>toast(message,true),
  });
}
function editorTabContent(){switch(S.editorTab){case 'transcript':return renderTranscriptTab();case 'style':return renderStyleTab();case 'copy':return renderCopyTab();case 'insights':return renderInsightsTab();default:return '';}}
function wordsForDraft(){const words=S.transcript?.words||[];const start=words.findIndex(w=>w.id===S.draft.start_word_id),end=words.findIndex(w=>w.id===S.draft.end_word_id);return {words,start,end};}
function renderWords(manual=false){const words=S.transcript?.words||[];let start,end;if(manual){start=S.manualRange?.start??-1;end=S.manualRange?.end??-1;}else{const r=wordsForDraft();start=r.start;end=r.end;}const page=manual?S.manualPage:S.transcriptPage;const offset=page*WORDS_PER_PAGE;return words.slice(offset,offset+WORDS_PER_PAGE).map((w,localIndex)=>{const i=offset+localIndex;const inRange=i>=start&&i<=end;const excluded=!manual&&S.draft.excluded_word_ids?.includes(w.id);const corrected=!manual&&S.draft.word_overrides?.[w.id];return `<button type="button" class="transcript-word ${inRange?'in-range selected':''} ${i===start||i===end?'boundary':''} ${excluded?'excluded':''} ${corrected?'corrected':''}" data-action="${manual?'manual-word':'word'}" data-index="${i}" title="${fmtTime(w.start)} · ${manual?'Select range':S.wordMode==='correct'?'Correct caption':S.wordMode==='exclude'?'Toggle spoken word cut':'Set clip boundary'}" ${!manual&&!isEditable()?'disabled':''}>${esc(corrected||w.display_text||w.text)}</button>`;}).join(' ');}
function transcriptPager(manual=false){const count=S.transcript?.words?.length||0;const page=manual?S.manualPage:S.transcriptPage;const pages=Math.max(1,Math.ceil(count/WORDS_PER_PAGE));if(pages===1)return '';return `<div class="transcript-pager"><button class="btn small ghost" type="button" data-action="transcript-page" data-manual="${manual}" data-direction="-1" ${page===0?'disabled':''}>Previous words</button><span>Words ${page*WORDS_PER_PAGE+1}–${Math.min((page+1)*WORDS_PER_PAGE,count)} of ${fmtNumber(count)}</span><button class="btn small ghost" type="button" data-action="transcript-page" data-manual="${manual}" data-direction="1" ${page>=pages-1?'disabled':''}>Next words</button></div>`;}
function boundaryOptions(key){const words=S.transcript?.words||[];const first=S.transcriptPage*WORDS_PER_PAGE;const indices=new Set(words.slice(first,first+WORDS_PER_PAGE).map((_,i)=>first+i));for(const id of [S.draft.start_word_id,S.draft.end_word_id]){const index=words.findIndex(w=>w.id===id);if(index>=0)indices.add(index);}return [...indices].sort((a,b)=>a-b).map(i=>{const w=words[i];return `<option value="${esc(w.id)}" ${w.id===S.draft[key]?'selected':''}>${fmtTime(key==='start_word_id'?w.start:w.end)} · ${esc(w.text)}</option>`;}).join('');}
function trimExcludedToRange(){const {words,start,end}=wordsForDraft();const allowed=new Set(words.slice(start,end+1).map(w=>w.id));S.draft.excluded_word_ids=(S.draft.excluded_word_ids||[]).filter(id=>allowed.has(id));}
function renderTranscriptTab(){const {words,start,end}=wordsForDraft();return `<form id="transcript-search-form" class="ws-transcript-search">
    <label for="transcript-query">Find in transcript</label>
    <div class="btn-row"><input id="transcript-query" type="search" maxlength="100" value="${esc(S.transcriptQuery||'')}" placeholder="Word or phrase">
    <button class="btn small" type="submit">Find next</button>
    <button class="btn small ghost" type="button" data-action="transcript-find-prev">Previous</button></div>
    <small id="transcript-search-status" role="status">${esc(S.transcriptSearchStatus||'')}</small>
  </form><p class="transcript-intro">Click a first word, then a last word to set the clip boundaries. The original transcript stays intact.</p><div class="transcript-toolbar"><div class="word-mode" role="group" aria-label="Transcript editing mode">${[['range','Select range'],['correct','Fix a typo'],['exclude','Cut words']].map(([v,t])=>`<button data-action="word-mode" data-mode="${v}" class="${S.wordMode===v?'active':''}">${t}</button>`).join('')}</div><span class="selection-summary">${fmtTime(words[start]?.start)} – ${fmtTime(words[end]?.end)}</span></div><div class="transcript-words" id="transcript-words">${renderWords()}</div>${transcriptPager()}<p class="word-help" id="word-help">${S.wordMode==='range'?'Click two words to define a range. Your preview uses the saved selection.':S.wordMode==='correct'?'Click a word to correct its caption. Timing remains attached to the original word.':'Click words inside the clip to cut them. Review the new pacing before exporting.'}</p><div class="field-row edit-boundaries"><div class="field"><label for="start-word">First word</label><select id="start-word" data-draft-boundary="start_word_id" ${!isEditable()?'disabled':''}>${boundaryOptions('start_word_id')}</select></div><div class="field"><label for="end-word">Last word</label><select id="end-word" data-draft-boundary="end_word_id" ${!isEditable()?'disabled':''}>${boundaryOptions('end_word_id')}</select></div></div>`;}
function renderStyleTab(){const d={...DEFAULTS,...S.draft.settings};return `<h3 class="subsection-title">Caption personality</h3><div class="style-choices">${[['impact','MAKE IT MATTER','Bold & energetic'],['minimal','Make it matter.','Quiet & clear'],['editorial','Make it matter.','Thoughtful & classic']].map(([v,t,desc])=>`<button class="style-choice ${d.caption_preset===v?'selected':''}" data-action="clip-style" data-preset="${v}" ${!isEditable()?'disabled':''}><strong>${t}</strong>${desc}</button>`).join('')}</div><div class="style-controls"><div class="field-row"><div class="field"><label for="accent-color">Highlight color</label><input id="accent-color" type="color" data-draft-setting="accent_color" value="${esc(d.accent_color)}"></div></div><div class="field-row"><div class="field"><label for="font-size">Caption size</label><input id="font-size" type="number" min="32" max="110" value="${d.font_size}" data-draft-setting="font_size"><small>Scaled for the selected output</small></div><div class="field"><label for="safe-bottom">Bottom safe margin</label><input id="safe-bottom" type="number" min="100" max="550" step="10" value="${d.safe_bottom}" data-draft-setting="safe_bottom"><small>Leaves room for platform controls</small></div></div><div class="field-row"><label class="check-label"><input type="checkbox" data-draft-setting="captions" ${d.captions?'checked':''}>Burn in captions</label><label class="check-label"><input type="checkbox" data-draft-setting="hook_overlay" ${d.hook_overlay?'checked':''}>Show opening hook</label><label class="check-label"><input type="checkbox" data-draft-setting="zoom" ${d.zoom?'checked':''}>Subtle motion</label><label class="check-label"><input type="checkbox" data-draft-setting="normalize_audio" ${d.normalize_audio?'checked':''}>Normalize audio</label></div><div class="divider" style="margin:2px 0"></div><label class="check-label"><input type="checkbox" data-draft-setting="remove_silence" ${d.remove_silence?'checked':''}>Trim long silent gaps</label><div class="field-row"><div class="field"><label for="silence-threshold">Detect gaps longer than</label><div class="input-with-unit"><input id="silence-threshold" type="number" min=".2" max="3" step=".1" data-draft-setting="silence_threshold" value="${d.silence_threshold}"><span class="input-unit">sec</span></div></div><div class="field"><label for="silence-keep">Keep a natural pause</label><div class="input-with-unit"><input id="silence-keep" type="number" min=".08" max="1.5" step=".01" data-draft-setting="silence_keep" value="${d.silence_keep}"><span class="input-unit">sec</span></div></div></div><p class="word-help">The retained pause must be shorter than the detection threshold. Style and timing changes require a refreshed preview and a new final render.</p></div>`;}
function renderCopyTab(){const m=S.draft.metadata||{};return `<div class="form-stack"><div class="field"><div class="copy-field-head"><label for="hook">Opening on-screen hook</label><button class="text-button" data-action="copy-field" data-field="hook">${icon('copy',13)} Copy</button></div><input id="hook" data-draft-meta="hook" value="${esc(m.hook||'')}" placeholder="A clear hook in 4–7 words"><small>Changes to this text affect the rendered video.</small>${m.hook_variants?.length?`<div class="hook-variants">${m.hook_variants.map((h,i)=>`<button class="hook-variant" data-action="hook-variant" data-index="${i}">${esc(h)}</button>`).join('')}</div>`:''}</div><div class="copy-tabs" role="tablist" aria-label="Platform copy"><button class="copy-tab ${S.platform==='tiktok'?'active':''}" data-action="platform" data-platform="tiktok">TikTok</button><button class="copy-tab ${S.platform==='youtube'?'active':''}" data-action="platform" data-platform="youtube">YouTube Shorts</button></div>${S.platform==='tiktok'?`<div class="field"><div class="copy-field-head"><label for="tiktok-caption">Caption</label><button class="text-button" data-action="copy-field" data-field="tiktok_caption">${icon('copy',13)} Copy</button></div><textarea id="tiktok-caption" rows="5" data-draft-meta="tiktok_caption" placeholder="Write a caption grounded in this clip.">${esc(m.tiktok_caption||'')}</textarea></div><div class="field"><div class="copy-field-head"><label for="hashtags">Niche hashtags</label><button class="text-button" data-action="copy-field" data-field="hashtags">${icon('copy',13)} Copy</button></div><input id="hashtags" data-draft-meta="hashtags" data-array="true" value="${esc((m.hashtags||[]).join(' '))}" placeholder="#Psychology #SelfMastery"></div>`:`<div class="field"><div class="copy-field-head"><label for="youtube-title">Shorts title</label><button class="text-button" data-action="copy-field" data-field="youtube_title">${icon('copy',13)} Copy</button></div><input id="youtube-title" maxlength="59" data-draft-meta="youtube_title" value="${esc(m.youtube_title||'')}" placeholder="A clear, searchable title"><span id="youtube-title-count" class="char-count">${(m.youtube_title||'').length}/59 characters</span></div><div class="field"><div class="copy-field-head"><label for="youtube-description">Description</label><button class="text-button" data-action="copy-field" data-field="youtube_description">${icon('copy',13)} Copy</button></div><textarea id="youtube-description" rows="5" data-draft-meta="youtube_description" placeholder="Add context for your viewers.">${esc(m.youtube_description||'')}</textarea></div><div class="field"><label for="youtube-tags">Tags <span class="quiet">· comma separated</span></label><input id="youtube-tags" data-draft-meta="youtube_tags" data-array="true" value="${esc((m.youtube_tags||[]).join(', '))}"></div>`}<div class="btn-row"><button class="btn small ghost" data-action="regenerate-metadata" ${!isEditable()?'disabled':''}>${icon('spark',15)}Regenerate copy</button><button class="btn small" data-action="copy-platform">${icon('copy',15)}Copy ${S.platform==='tiktok'?'caption + hashtags':'title + description'}</button></div><p class="word-help">Regenerating uses your selected model and the current edited transcript. Save your edits first.</p></div>`;}
function renderInsightsTab(){
  const clip=S.clip;
  const factors=[
    ['hook','Opening hook',30],['curiosity','Curiosity gap and resolution',20],['emotion','Emotional relevance',20],
    ['clarity','Standalone context',15],['payoff','Payoff',15]
  ];
  const checks=clip.export_qa?.checks || clip.qa?.checks;
  const captionCheck=checks?.subtitle_timing ? '<p class="ws-muted-note">Rendered caption timing passed verification.</p>' : '';
  const notes=`${clip.context_note ? `<div class="hint-box"><strong>Context review</strong><br>${esc(clip.context_note)}</div>` : ''}
    ${clip.evidence && clip.score!=null ? `<blockquote class="quote">${esc(clip.evidence)}</blockquote>` : ''}${captionCheck}`;
  if(clip.score==null){
    const selection=clip.manual?'Manual selection':'Local transcript discovery';
    return `<h3>${selection}</h3><p class="ws-muted-note">Editorial scoring is unavailable for this selection. Review the original passage and its fit for your psychology niche.</p>${notes}`;
  }
  return `<div class="score-overview"><strong class="score-big">${Math.round(clip.score)}</strong><div><h3>Editorial score <span class="quiet">/ 100</span></h3>
    <p>Model confidence ${esc(clip.confidence||'unspecified')}.</p><small>Audience retention and shares require measured platform data.</small></div></div>
    ${clip.theme ? `<p class="ws-muted-note"><strong>Identified theme</strong> · ${esc(clip.theme)}</p>` : ''}
    ${factors.map(([key,label,max])=>{
      const value=clip.scores?.[key];
      return `<div class="score-factor"><div class="score-factor-head"><strong>${label}</strong><span>${value==null?'Unavailable':`${value}/${max}`}</span></div>
        ${value==null?'':`<meter min="0" max="${max}" value="${value}" aria-label="${label}"></meter>`}
        ${clip.reasons?.[key]?`<p>${esc(clip.reasons[key])}</p>`:''}</div>`;
    }).join('')}${notes}`;
}

function renderPresets(){return `<section class="page-heading"><div><div class="eyebrow">A CONSISTENT POINT OF VIEW</div><h1>Style presets</h1><p>Find your visual language. Apply a preset, then make each clip your own.</p></div><div class="heading-actions"><button class="btn ghost" data-action="save-preset-dialog">${icon('plus',17)}New preset</button></div></section><div class="preset-grid">${S.presets.map(p=>`<article class="panel preset-card">${renderStyleArt(p.settings?.caption_preset||'impact')}<h3>${esc(p.name)}</h3><p>${esc(p.description||'Your saved caption, framing, and pacing settings.')}</p><div class="btn-row"><span class="tag">${p.builtin?'STUDIO PRESET':'YOUR PRESET'}</span><button class="btn small primary" data-action="use-preset" data-id="${esc(p.id)}">Use preset</button>${!p.builtin?`<button class="icon-button" data-action="delete-preset" data-id="${esc(p.id)}" aria-label="Delete ${esc(p.name)} preset">${icon('trash',16)}</button>`:''}</div></article>`).join('')}</div><div class="hint-box" style="margin-top:25px"><strong>Make it yours in the editor.</strong> Save any clip’s caption, crop, color, and pacing settings as a preset. The next project can start with the same style.</div>`;}
function renderPerformance(){return PerformanceDesk.render();}
// Model settings are saved locally before any provider request is made.
const ModelSetup = (() => {
  const modelFields = ['provider', 'base_url', 'model', 'response_mode', 'timeout'];
  const endpoint = value => String(value || '').trim().replace(/\/+$/, '');
  const formField = name => $('#settings-form')?.elements.namedItem(name);
  let draft = null, revision = 0, timer = null, active = 0;
  let writes = Promise.resolve(), lastQueued = null, lastMessage = '', lastFailed = false;
  const keyStored = () => S.settings.api_key_configured === true && S.settings.api_key_persisted === true;
  const keyReceiptVisible = () => keyStored() && !lastFailed && !active && !timer && !unsaved();
  function keyMessage() {
    if (keyStored()) return 'Saved on this computer. Your key is applied to new model requests.';
    return S.settings.api_key_configured ? 'A key is supplied by your environment. Choose Save model connection to store it in this app, or paste a replacement.' : 'No key is saved. Paste your unified key to save it automatically.';
  }
  function keyBadgeText() {
    return lastFailed ? 'SAVE FAILED' : active ? 'SAVING…' : timer || unsaved() ? 'UNSAVED CHANGES' : keyStored() ? 'KEY SAVED' : S.settings.api_key_configured ? 'ENVIRONMENT KEY' : 'NO KEY SAVED';
  }
  function keyPlaceholder() {
    return keyStored() ? 'Paste a replacement key, or keep your saved key' : S.settings.api_key_configured ? 'Environment key in use; paste a replacement' : 'Paste your FreeLLMAPI unified key';
  }
  function keyReceipt() {
    const date = S.settings.api_key_saved_at ? new Date(S.settings.api_key_saved_at) : null;
    const stamp = date && Number.isFinite(date.getTime()) ? ` · ${date.toLocaleString()}` : '';
    return `<strong>Saved API key · <span aria-label="Hidden saved key">••••••••••••</span></strong><br><span>Saved and verified on this computer${esc(stamp)}. Your full key stays private.</span>`;
  }
  function refreshKeyStatus() {
    const key = formField('api_key');
    if (key) key.placeholder = keyPlaceholder();
    const badge = $('#model-key-status');
    if (badge) {
      badge.textContent = keyBadgeText();
      badge.classList.toggle('green', keyReceiptVisible());
      badge.classList.toggle('red', lastFailed);
    }
    const receipt = $('#model-key-saved-receipt');
    if (receipt) {
      receipt.innerHTML = keyReceipt();
      receipt.hidden = !keyReceiptVisible();
      receipt.classList.toggle('hide', !keyReceiptVisible());
    }
  }
  function keyMarkup() {
    return `<div class="field"><label for="api-key">API key <span class="quiet">· FreeLLMAPI unified key</span></label><input id="api-key" name="api_key" type="password" autocomplete="new-password" maxlength="8192" spellcheck="false" aria-describedby="model-save-state" placeholder="${esc(keyPlaceholder())}"><small>Copy your unified key from FreeLLMAPI’s Keys tab. Pasted keys save automatically. The confirmation below shows when your key is stored.</small></div><div id="model-key-saved-receipt" class="hint-box ${keyReceiptVisible() ? '' : 'hide'}" ${keyReceiptVisible() ? '' : 'hidden'}>${keyReceipt()}</div><div class="btn-row"><button class="btn small primary" type="button" data-action="save-model">${icon('save',15)}Save model connection</button><span id="model-key-status" class="tag ${keyReceiptVisible() ? 'green' : ''}">${keyBadgeText()}</span></div><p id="model-save-state" class="word-help${lastFailed ? ' error-text' : ''}" role="status" aria-live="polite">${esc(lastMessage || keyMessage())}</p><label class="check-label"><input type="checkbox" name="clear_api_key">Remove saved API key</label>`;
  }
  const feedback = (message, error = false) => {
    const target = $('#model-test-result');
    if (target) {
      target.className = `model-test-result ${error ? 'error' : ''}`;
      target.textContent = message;
    }
  };
  function saveState(message, error = false) {
    lastMessage = message;
    lastFailed = error;
    const target = $('#model-save-state');
    if (target) {
      target.className = `word-help${error ? ' error-text' : ''}`;
      target.textContent = message;
    }
    refreshKeyStatus();
  }
  function readForm() {
    if (!$('#settings-form')) return draft ? {...draft} : null;
    const payload = {};
    for (const name of modelFields) {
      const field = formField(name);
      const value = field ? field.value : S.settings[name];
      payload[name] = name === 'timeout' ? Number(value || 180) : String(value || (name === 'response_mode' ? 'auto' : '')).trim();
    }
    payload.api_key = String(formField('api_key')?.value || '').trim();
    payload.clear_api_key = Boolean(formField('clear_api_key')?.checked);
    return payload;
  }
  function changed(payload) {
    if (!payload) return false;
    for (const name of modelFields) {
      const saved = S.settings[name] ?? (name === 'timeout' ? 180 : name === 'response_mode' ? 'auto' : '');
      if (name === 'base_url' ? endpoint(payload[name]) !== endpoint(saved) : String(payload[name]).trim() !== String(saved).trim()) return true;
    }
    return Boolean(payload.api_key || (payload.clear_api_key && S.settings.api_key_configured));
  }
  const unsaved = () => changed(readForm());
  const hasPending = () => Boolean(timer || active || (draft && changed(draft)));
  function updateSavedState(payload, result, savedRevision) {
    S.settings = result;
    S.newSettings = {...DEFAULTS, ...result.defaults};
    const key = formField('api_key');
    // A delayed response belongs to its captured connection. Do not clear a key
    // that the user has since supplied for a different endpoint or model draft.
    if (savedRevision === revision) {
      if (payload.api_key && key?.value.trim() === payload.api_key) key.value = '';
      if (draft?.api_key === payload.api_key) draft.api_key = '';
    }
    const clear = formField('clear_api_key');
    if (savedRevision === revision) {
      draft = null;
      if (clear) clear.checked = false;
      for (const name of modelFields) {
        const field = formField(name);
        if (field && result[name] != null) field.value = result[name];
      }
    }
    saveState(changed(readForm()) ? 'Your newer model changes are still waiting to be applied.' : result.api_key_configured ? keyMessage() : 'Model connection saved on this computer. No API key is configured.');
  }
  function queueSave(payload, savedRevision, modelStatus = true) {
    const signature = JSON.stringify({payload, modelStatus});
    if (lastQueued?.signature === signature) return lastQueued.promise;
    active += 1;
    if (modelStatus) saveState('Saving on this computer…');
    const run = writes.catch(() => {}).then(async () => {
      try {
        const result = await api('/api/settings', {method:'PUT', body:payload, keepalive:true});
        if ((payload.api_key || result.api_key_configured) && (result.api_key_configured !== true || result.api_key_persisted !== true)) throw new Error('The app did not confirm that your key was stored on this computer. Use Save model connection to retry.');
        if (payload.clear_api_key && !payload.api_key && (result.api_key_configured !== false || result.api_key_persisted !== false)) throw new Error('The app did not confirm removal of your saved key. Use Save model connection to retry.');
        if (modelStatus) updateSavedState(payload, result, savedRevision);
        else {S.settings = result; S.newSettings = {...DEFAULTS, ...result.defaults};}
        return result;
      } catch (error) {
        let message = String(error.message || 'The connection could not be saved. Try Save model connection again.');
        if (payload.api_key) message = message.split(payload.api_key).join('[redacted]');
        if (modelStatus) saveState(`Not saved: ${message}`, true);
        throw new Error(message);
      } finally {
        active -= 1;
        if (lastQueued?.promise === run) lastQueued = null;
        refreshKeyStatus();
      }
    });
    writes = run;
    // Every request has an observer even when it was triggered by a debounce timer.
    run.catch(() => {});
    lastQueued = {signature, promise:run};
    return run;
  }
  function cancelTimer() {
    if (timer) clearTimeout(timer);
    timer = null;
  }
  async function flush() {
    cancelTimer();
    const payload = readForm();
    if (payload && changed(payload)) return queueSave(payload, revision);
    await writes.catch(() => {});
    return S.settings;
  }
  function schedule() {
    cancelTimer();
    saveState('Changes captured. Saving your key automatically…');
    timer = setTimeout(() => {timer = null; return flush().catch(() => {});}, 650);
  }
  function capture(event) {
    const el = event.target;
    if (el?.form?.id !== 'settings-form' || ![...modelFields, 'api_key', 'clear_api_key'].includes(el.name)) return;
    const wasPending = Boolean(timer);
    draft = readForm();
    revision += 1;
    if (el.name === 'api_key' && draft.api_key) {
      // Entering a replacement takes precedence over a previous removal choice.
      const clear = formField('clear_api_key');
      if (clear) clear.checked = false;
      draft.clear_api_key = false;
    }
    if ((el.name === 'api_key' && draft.api_key) || (el.name === 'clear_api_key' && draft.clear_api_key) || wasPending) schedule();
    else saveState(changed(draft) ? 'Model changes are not saved yet. Choose Save model connection or run a test to apply them.' : keyMessage());
  }
  function bind() {
    if (!$('#settings-form')) return;
    if (draft) {
      for (const [name, value] of Object.entries(draft)) {
        const field = formField(name);
        if (field) name === 'clear_api_key' ? field.checked = value : field.value = value;
      }
    }
    saveState(lastMessage || keyMessage(), lastFailed);
  }
  function optionMarkup(ids) {
    const models = [...new Set((Array.isArray(ids) ? ids : []).filter(id => typeof id === 'string' && id.trim()).map(id => id.trim()))];
    return models.map(id => `<option value="${esc(id)}"></option>`).join('');
  }
  function useFreeLLMAPI() {
    cancelTimer();
    const base = S.health?.containerized && !S.health?.desktop_mode ? 'http://host.docker.internal:31415/v1' : endpoint(S.settings.base_url) === 'http://localhost:31415/v1' ? 'http://localhost:31415/v1' : 'http://127.0.0.1:31415/v1';
    const destinationChanges = S.settings.provider !== 'openai_compatible' || endpoint(S.settings.base_url) !== endpoint(base);
    for (const [name, value] of Object.entries({provider:'openai_compatible', base_url:base, model:'auto', response_mode:'json_object'})) {
      const field = formField(name);
      if (field) field.value = value;
    }
    $('#remote-note')?.classList.remove('hide');
    $('#response-mode-field')?.classList.remove('hide');
    const clearKey = formField('clear_api_key');
    if (destinationChanges && S.settings.api_key_configured && clearKey && !formField('api_key')?.value.trim()) clearKey.checked = true;
    draft = readForm();
    revision += 1;
    const note = $('#model-setup-note');
    if (note) {
      note.classList.remove('hide');
      note.textContent = 'FreeLLMAPI defaults filled. Confirm the published port, then paste the unified key from its Keys tab. The pasted key saves automatically.' + (clearKey?.checked ? ' The previous saved key will be removed when you save; a newly entered key replaces it.' : '');
    }
    const suggestions = $('#available-models');
    if (suggestions) suggestions.innerHTML = '';
    const listStatus = $('#model-list-result');
    if (listStatus) listStatus.textContent = '';
    saveState('FreeLLMAPI defaults filled. Confirm the port, then paste your key or choose Save model connection.');
    toast('FreeLLMAPI defaults filled. Confirm the port, then paste your unified key.');
  }
  async function saveAll(payload) {
    cancelTimer();
    // Apply the connection first. Invalid project defaults cannot discard a key.
    const model = Object.fromEntries(modelFields.map(name => [name, payload[name]]));
    model.api_key = String(payload.api_key || '').trim();
    model.clear_api_key = Boolean(payload.clear_api_key);
    const extra = {...payload};
    for (const name of [...modelFields, 'api_key', 'clear_api_key']) delete extra[name];
    const savedRevision = revision;
    if (changed(model)) await queueSave(model, savedRevision);
    else await writes.catch(() => {});
    const target = $('#settings-save-state');
    if (target) target.textContent = 'Saving transcription and project defaults…';
    try {
      const saved = await queueSave(extra, savedRevision, false);
      if (target) target.textContent = 'All settings saved on this computer.';
      toast('Settings saved. New projects will use these defaults.');
      return saved;
    } catch (error) {
      const message = `Your model connection is saved. Other settings were not saved: ${error.message || 'Try again.'}`;
      if (target) target.textContent = message;
      throw new Error(message);
    }
  }
  async function action(name, button) {
    if (name === 'use-freellmapi') {useFreeLLMAPI(); return;}
    await busy(button, async () => {
      try {
        await flush();
        if (unsaved()) await flush();
        if (unsaved()) throw new Error('The connection changed while saving. Wait for Saved, then try again.');
        if (name === 'save-model') {
          if (S.settings.api_key_configured && !keyStored()) await queueSave(readForm(), revision);
          if (unsaved()) throw new Error('The connection changed while saving. Wait for Saved, then try again.');
          toast(keyStored() ? 'Model connection and key saved on this computer.' : 'Model connection applied. No API key is configured.');
          return;
        }
        if (name === 'load-models') {
          const result = await api('/api/settings/models', {method:'POST', body:{}});
          const suggestions = $('#available-models');
          if (suggestions) suggestions.innerHTML = result.ok ? optionMarkup(result.models) : '';
          const message = result.message || (result.ok ? 'Model list loaded from your saved provider.' : 'Could not load models.');
          const listStatus = $('#model-list-result');
          if (listStatus) listStatus.textContent = message;
          feedback(message, !result.ok);
          toast(result.ok ? 'Provider models loaded. Choose a model name, then save any change.' : message, !result.ok);
          return;
        }
        const generation = name === 'test-generation';
        feedback(generation ? 'Testing a small JSON response with your saved model. This uses a small amount of your provider quota.' : 'Checking your saved provider connection…');
        const result = await api(generation ? '/api/settings/test-generation' : '/api/settings/test', {method:'POST', body:{}});
        S.lastModelCheck={provider:S.settings.provider,endpoint:S.settings.base_url,model:S.settings.model,ok:result.ok===true};
        const message = result.message || (result.ok ? (generation ? 'JSON generation verified.' : 'Connection ready.') : 'Model test failed.');
        const warnings = Array.isArray(result.warnings) ? result.warnings.filter(item => typeof item === 'string').join(' ') : '';
        feedback(message + (warnings ? ' ' + warnings : ''), !result.ok);
        toast(result.ok ? (generation ? 'Structured generation verified.' : 'Model connection verified.') : message, !result.ok);
      } catch (error) {
        feedback(error.message || 'The model request could not be completed.', true);
        if (name === 'load-models') {
          const suggestions = $('#available-models');
          if (suggestions) suggestions.innerHTML = '';
        }
        throw error;
      }
    });
  }
  return {action, unsaved, hasPending, optionMarkup, capture, bind, flush, saveAll, keyMarkup};
})();
// End model settings actions.

function renderSettings(){const cfg=S.settings,d={...DEFAULTS,...cfg.defaults};const desktop=Boolean(S.health?.desktop_mode),container=Boolean(S.health?.containerized&&!desktop);const checks=S.health?.checks||[];return `<section class="page-heading"><div><div class="eyebrow">YOUR MACHINE. YOUR WORKFLOW.</div><h1>Settings</h1><p>Connect your model, choose your defaults, and check that everything is ready.</p></div></section><div class="settings-layout"><div><form id="settings-form"><section class="panel settings-card"><h2>Editorial model</h2><p>One model or router powers the scout, critic, metadata writer, and publishing strategist.</p><div class="btn-row" style="margin:0 0 18px"><button class="btn small" type="button" data-action="use-freellmapi">${icon('link',15)}Use FreeLLMAPI</button><span class="quiet small-text">Use your existing routing strategy.</span></div><div id="model-setup-note" class="hint-box hide" role="status" style="margin-bottom:18px"></div><div class="form-stack"><div class="field"><label for="provider">Provider</label><select id="provider" name="provider"><option value="ollama" ${cfg.provider!=='openai_compatible'?'selected':''}>Ollama · local inference</option><option value="openai_compatible" ${cfg.provider==='openai_compatible'?'selected':''}>OpenAI-compatible API · FreeLLMAPI &amp; others</option></select></div><div class="field-row"><div class="field"><label for="base-url">Base URL</label><input id="base-url" name="base_url" type="url" required value="${esc(cfg.base_url||'')}" placeholder="${container?'http://host.docker.internal:31415/v1':'http://127.0.0.1:31415/v1'}"><small>${container?'For a router published on this computer, use host.docker.internal and its published port.':'Use your provider’s API base URL, including /v1 for FreeLLMAPI.'}</small></div><div class="field"><label for="model-name">Model name or route</label><input id="model-name" name="model" list="available-models" required value="${esc(cfg.model||'')}" placeholder="auto, or an exact model ID"><datalist id="available-models"></datalist><small>FreeLLMAPI: auto follows your active fallback chain.</small></div></div><div><button class="btn small ghost" type="button" data-action="load-models">${icon('refresh',15)}Load provider models</button><p id="model-list-result" class="word-help" role="status" style="margin-top:10px"></p></div>${ModelSetup.keyMarkup()}<div id="response-mode-field" class="field ${cfg.provider==='openai_compatible'?'':'hide'}"><label for="response-mode">JSON response mode</label><select id="response-mode" name="response_mode">${[['auto','Automatic · try strict schema first'],['json_schema','Strict JSON schema'],['json_object','JSON object · FreeLLMAPI starting point'],['prompt_json','Prompt-only JSON']].map(([value,label])=>`<option value="${value}" ${(cfg.response_mode||'auto')===value?'selected':''}>${label}</option>`).join('')}</select><small>Every response is validated locally. Start with JSON object for FreeLLMAPI; use a stricter mode when your routed models support it.</small></div><div class="field"><label for="model-timeout">Request timeout <span class="quiet">· seconds</span></label><input id="model-timeout" name="timeout" type="number" min="15" max="600" value="${num(cfg.timeout,180)}"></div><div id="remote-note" class="hint-box ${cfg.provider==='openai_compatible'?'':'hide'}">Editorial requests send transcript text to your selected API. A local FreeLLMAPI router may forward it to its configured cloud providers. Video processing and transcription stay on this computer.</div></div></section><section class="panel settings-card"><h2>Transcription</h2><p>Speech is transcribed on your machine. The first use of a model may download its weights.</p><div class="form-stack"><div class="field"><label for="whisper-model">Whisper model</label><input id="whisper-model" name="whisper_model" value="${esc(cfg.whisper_model||'base')}" placeholder="base, small, medium, or a model path"><small>Start with base on a CPU. Larger models use more time and memory.</small></div><div class="field-row"><div class="field"><label for="whisper-device">Device</label><select id="whisper-device" name="whisper_device"><option value="cpu" ${cfg.whisper_device!=='cuda'?'selected':''}>CPU</option><option value="cuda" ${cfg.whisper_device==='cuda'?'selected':''}>NVIDIA GPU · CUDA</option></select></div><div class="field"><label for="compute-type">Compute type</label><select id="compute-type" name="whisper_compute_type">${['int8','float16','float32','int8_float16','auto'].map(t=>`<option value="${t}" ${(cfg.whisper_compute_type||'int8')===t?'selected':''}>${t}</option>`).join('')}</select></div></div></div></section><section class="panel settings-card"><h2>Project & audience defaults</h2><p>Set a useful starting point. Every project can be adjusted independently.</p><div class="form-stack"><div class="field-row"><div class="field"><label for="default-clips">Target clips</label><input id="default-clips" name="default_clip_count" type="number" min="1" max="10" value="${d.clip_count}"></div><div class="field"><label for="default-style">Caption style</label><select id="default-style" name="default_caption_preset">${['impact','minimal','editorial'].map(t=>`<option value="${t}" ${d.caption_preset===t?'selected':''}>${t[0].toUpperCase()+t.slice(1)}</option>`).join('')}</select></div></div><div class="field-row"><div class="field"><label for="creator-zone">Your timezone</label><input id="creator-zone" name="creator_timezone" value="${esc(d.creator_timezone)}" placeholder="Asia/Manila"></div><div class="field"><label for="audience-zone">Audience timezone</label><input id="audience-zone" name="audience_timezone" value="${esc(d.audience_timezone)}" placeholder="America/New_York"></div></div><label class="check-label"><input type="checkbox" name="audience_confirmed" ${d.audience_confirmed?'checked':''}>I have confirmed my audience’s timezone</label><div class="field-row"><div class="field"><label for="posting-hour">Starting posting hour <span class="quiet">· 0–23</span></label><input id="posting-hour" name="post_hour" type="number" min="0" max="23" value="${d.post_hour}"></div><div class="field"><label for="posting-space">Starting spacing <span class="quiet">· hours</span></label><input id="posting-space" name="spacing_hours" type="number" min="1" max="168" value="${d.spacing_hours}"></div></div><small class="quiet">Posting windows are experiments, not guaranteed reach rules.</small></div></section><div class="btn-row" style="margin-top:22px"><button class="btn primary" type="submit">${icon('save',16)}Save settings</button><button class="btn ghost" type="button" data-action="test-model">${icon('terminal',16)}Test connection</button><button class="btn ghost" type="button" data-action="test-generation">${icon('spark',16)}Test generation</button></div><p id="settings-save-state" class="word-help" role="status" aria-live="polite" style="margin-top:12px"></p><p class="word-help" style="margin-top:12px">Model tests and model discovery apply pending connection changes first. The generation test sends a small test prompt and uses a small amount of provider quota.</p><div id="model-test-result" role="status"></div></form></div><aside class="settings-side"><section class="panel settings-card"><div class="panel-head"><h2 style="margin:0">System readiness</h2><button class="icon-button" data-action="refresh-health" aria-label="Refresh readiness checks">${icon('refresh',16)}</button></div>${checks.length?checks.map(c=>`<div class="diagnostic-row"><span class="diagnostic-icon ${c.ok?'':'warn'}">${icon(c.ok?'check':'alert',17)}</span><div><strong>${esc(c.name)}</strong><p>${esc(c.message||'')}</p></div></div>`).join(''):`<p>Readiness checks are not available yet.</p>`}${S.health?.version?`<p class="word-help" style="margin-top:18px">MindCut Studio ${esc(S.health.version)}</p>`:''}</section><section class="panel settings-card"><h2>Cache management</h2><p>Downloaded videos and processing checkpoints are cached to avoid redundant work. Compatible downloads and word timings can be reused. Cleaning expired cache entries keeps project media and checkpoints.</p><div id="cache-stats" class="cache-stats">Loading…</div><div class="btn-row" style="margin-top:12px"><button class="btn ghost" type="button" data-action="refresh-cache-stats">${icon('refresh',16)}Refresh</button><button class="btn ghost warn" type="button" data-action="clean-cache">${icon('trash',16)}Clean expired (30+ days)</button></div></section><section class="panel settings-card"><h2>${desktop?'Your desktop app':container?'Docker workspace':'Connect your AI'}</h2><p style="margin-bottom:14px">${desktop?'The video processing tools are included in your app. Connect your existing FreeLLMAPI router to power clip selection.':container?'Python, FFmpeg, and the media tools are included in the container. Your existing FreeLLMAPI service supplies the editorial model.':'Use FreeLLMAPI, another compatible API, or Ollama. The setup guides in your download cover each option.'}</p><div class="hint-box"><strong>FreeLLMAPI setup</strong><ol><li>Keep FreeLLMAPI running.</li><li>Choose Use FreeLLMAPI here and check its port.</li><li>Paste its unified key from the Keys tab and wait for Saved.</li><li>Test the connection and generation.</li></ol></div><p class="word-help" style="margin-top:17px">${desktop?'Whisper downloads its speech model on first use. Keep MindCut open while it prepares and renders your clips. Your projects and model cache are saved between launches.':container?'The Docker setup guide is included in your download. Model weights are cached in a persistent volume after their first download.':'For Ollama, select the Ollama provider and enter the exact installed model name.'}</p><p class="word-help" style="margin-top:17px">Manual projects let you select moments yourself. They still use real transcription or supplied word timings.</p></section></aside></div>`;}

function bindLocal(){
  const relink=$('#relink-file');
  if(relink)relink.onchange=async()=>{
    const file=relink.files[0];
    if(!file)return;
    const token=S.routeToken, jobId=S.job.id, body=new FormData();
    body.append('file',file);
    await busy($('[data-action="locate-source"]'),async()=>{
      const job=await api(`/api/jobs/${encodeURIComponent(jobId)}/relink`,{method:'POST',body});
      if(token!==S.routeToken||S.job?.id!==jobId)return;
      S.job=job;render();
      toast('Original video restored. Resume the project to continue.');
    });
    relink.value='';
  };
  PublishingUI.bind();ModelSetup.bind();const linkDrop=$('#link-dropzone');if(linkDrop){linkDrop.onclick=()=>$('#source-url')?.focus();linkDrop.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('#source-url')?.focus();}};}const drop=$('#dropzone');if(drop){drop.onclick=e=>{if(!e.target.closest('[data-action="clear-file"]'))$('#video-file').click();};drop.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('#video-file').click();}};drop.ondragover=e=>{e.preventDefault();drop.classList.add('dragover');};drop.ondragleave=()=>drop.classList.remove('dragover');drop.ondrop=e=>{e.preventDefault();drop.classList.remove('dragover');const file=e.dataTransfer.files[0];if(file)selectFile(file);};}const video=$('#video-file');if(video)video.onchange=e=>{if(e.target.files[0])selectFile(e.target.files[0]);};const transcript=$('#transcript-file');if(transcript)transcript.onchange=e=>{if(e.target.files[0]){captureNewForm();S.transcriptFile=e.target.files[0];render();}};const projectSort=$('#project-sort');if(projectSort)projectSort.onchange=()=>{S.projectSort=projectSort.value;renderProjectResults();};const projectSearch=$('#project-search');if(projectSearch)projectSearch.oninput=()=>{S.projectSearch=projectSearch.value;renderProjectResults();};const projectFilter=$('#project-filter');if(projectFilter)projectFilter.onchange=()=>{S.jobFilter=projectFilter.value;renderProjectResults();};if(S.view==='editor'&&!isEditable())$$('#editor-content input,#editor-content textarea,#editor-content select,#editor-content [data-action="word"],#editor-content [data-action="hook-variant"],#editor-content [data-action="clip-style"]').forEach(el=>el.disabled=true);}
function renderProjectResults(){const node=$('#project-results');if(node)node.innerHTML=Workstation.projectResults();}
function captureNewForm(){const form=$('#create-project-form');if(!form)return;const f=new FormData(form);S.newName=f.get('name')??S.newName;S.newUrl=f.get('url')??S.newUrl;for(const k of ['clip_count','min_duration','max_duration'])if(f.has(k))S.newSettings[k]=num(f.get(k),DEFAULTS[k]);for(const k of ['caption_preset','framing','analysis_mode'])if(f.has(k))S.newSettings[k]=f.get(k);if(f.has('language'))S.newSettings.language=f.get('language').trim()||null;S.manual=f.get('manual')==='on';for(const k of ['remove_silence','normalize_audio','auto_render'])S.newSettings[k]=f.get(k)==='on';}
function selectFile(file){if(!/\.(mp4|mkv|mov|webm|avi|m4v)$/i.test(file.name)&&!file.type.startsWith('video/')){toast('Choose a video file such as MP4, MKV, MOV, or WebM.',true);return;}captureNewForm();S.file=file;render();}
function createButtonText(){return S.sourceTab==='url'?(S.manual?'Import & select moments':'Import & create clips'):(S.manual?'Create manual project':'Generate clips');}
async function createProject(form,{capture=true}={}){
  if(S.uploading){toast('Your import is already being queued.');return;}
  if(capture)captureNewForm();
  if(form&&!form.reportValidity())return;
  if(S.newSettings.min_duration>S.newSettings.max_duration){toast('The minimum clip length must be shorter than the maximum.',true);return;}
  if(S.sourceTab==='upload'&&!S.file){toast('Choose a video file first.',true);return;}
  if(S.sourceTab==='url'){
    try{S.newUrl=MindCutLinks.parseYouTubeUrl(S.newUrl).url;const input=$('#source-url');if(input)input.value=S.newUrl;}
    catch(error){toast(error.message,true);$('#source-url')?.focus();return;}
  }
  const token=S.routeToken, fromLink=S.sourceTab==='url',body=new FormData();
  if(!fromLink)body.append('file',S.file);else body.append('url',S.newUrl);
  body.append('name',S.newName);body.append('settings',JSON.stringify(S.newSettings));body.append('manual',String(S.manual));
  if(S.transcriptFile)body.append('transcript',S.transcriptFile);
  S.uploading=true;
  const button=$('#create-project-btn');if(button){button.disabled=true;button.innerHTML=`<span class="loader"></span> ${fromLink?'Starting import…':'Uploading…'}`;}
  const status=$('#upload-status');
  if(!S.manual&&S.newSettings.analysis_mode!=='clipsai'){
    if(status)status.textContent='Checking your AI connection before importing…';
    try{
      const check=await api('/api/settings/test',{method:'POST'});
      if(!check.ok)throw new Error(check.message||'MindCut could not reach your saved model.');
    }catch(error){
      S.uploading=false;
      if(token!==S.routeToken)return;
      render();
      openDialog('AI connection needs attention',`<div class="dialog-body"><p>${esc(error.message)}</p>
        <p>Use local discovery to continue with your current source.</p></div><div class="dialog-footer">
        <button class="btn ghost" data-view="settings">Open settings</button>
        <button class="btn primary" data-action="import-local-fallback">Use local discovery</button></div>`);
      return;
    }
  }
  if(token!==S.routeToken){S.uploading=false;return;}
  if(status)status.textContent=fromLink?'Sending your link to the local downloader…':'Uploading your source…';
  const xhr=new XMLHttpRequest();xhr.open('POST','/api/jobs');xhr.setRequestHeader('X-MindCut-Client','studio');
  xhr.upload.onprogress=e=>{if(!fromLink&&e.lengthComputable){const status=$('#upload-status');if(status)status.textContent=`Uploading source · ${Math.round(e.loaded/e.total*100)}%`;}};
  xhr.onload=async()=>{
    S.uploading=false;let data;try{data=JSON.parse(xhr.responseText);}catch{data={detail:'The server returned an unexpected response.'};}
    if(xhr.status<200||xhr.status>=300){toast(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail),true);render();return;}
    if(token===S.routeToken){S.file=null;S.transcriptFile=null;S.newName='';S.newUrl='';S.usingPreset=null;}
    try{await refreshJobs();}catch{}
    if(token===S.routeToken)navigate(`#job/${data.id}`);
    toast(fromLink?'Link imported. The video will download automatically, then processing continues.':'Project created. Your source is now in the processing queue.');
  };
  xhr.onerror=()=>{S.uploading=false;toast(fromLink?'Could not start the import. Check the local server and try again.':'Upload failed. Check the local server and try again.',true);render();};
  xhr.send(body);
}
function importDroppedLink(dataTransfer){
  if(S.uploading){toast('Your current import is already being queued.');return;}
  if(S.view!=='studio'){toast('Open Studio to drop a new YouTube link.');return;}
  let parsed;
  try{parsed=MindCutLinks.parseDroppedYouTubeLink({uriList:dataTransfer.getData('text/uri-list'),plainText:dataTransfer.getData('text/plain')});}
  catch(error){toast(error.message,true);return;}
  captureNewForm();S.sourceTab='url';S.newUrl=parsed.url;S.file=null;
  render();
  createProject($('#create-project-form'),{capture:false});
}
async function pasteYouTubeLink(){
  const input=$('#source-url');
  if(!navigator.clipboard?.readText){input?.focus();toast('Paste the YouTube link into the field, then choose Import.');return;}
  try{const parsed=MindCutLinks.parseYouTubeUrl(await navigator.clipboard.readText());S.newUrl=parsed.url;if(input){input.value=parsed.url;input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();}toast('Link pasted. Choose Import to start.');}
  catch(error){input?.focus();toast(error.name==='NotAllowedError'?'Paste your link into the field, then choose Import.':error.message,true);}
}
async function saveClip(silent=false){
  if(draftState.request)return draftState.request;
  if(!S.dirty)return true;
  if(!isEditable()){toast('Wait for the active job to finish before editing this clip.',true);return false;}
  const {start,end}=wordsForDraft();
  if(start<0||end<start){toast('Choose a valid first and last word.',true);return false;}
  trimExcludedToRange();
  const token=S.routeToken, address=clipAddress(S.job,S.clip), generation=draftState.generation;
  const payload={...clone(editFields(S.draft)),expected_edit_revision:S.clip.edit_revision||0};
  const requesting=(async()=>{
    try{
      const clip=await api(address,{method:'PATCH',body:payload});
      if(token!==S.routeToken || S.clip?.id!==clip.id)return false;
      S.clip=clip;
      S.job.clips=S.job.clips.map(item=>item.id===clip.id?clip:item);
      draftState.baseline=JSON.stringify(editFields(clip));
      draftState.recovered=null;
      if(draftState.generation!==generation){
        S.draft={...clip,...editFields(S.draft)};
        S.dirty=JSON.stringify(editFields(S.draft))!==draftState.baseline;
      }else{
        S.draft=clone(clip);S.dirty=false;
        draftState.undoEntry=clone(editFields(clip));
      }
      clearTimeout(draftState.timer);
      if(S.dirty)await flushDraft().catch(()=>{});
      else await writeRecoveredDraft(address,null).catch(()=>{});
      if(!silent&&!S.dirty)toast('Edits saved. Refresh the preview to see video changes.');
      return !S.dirty;
    }catch(error){
      if(error.status===409){
        await flushDraft().catch(()=>{});
        toast('This clip changed while you were editing. Your draft was retained. Reopen the clip to review it with the latest saved version.',true);
      }else toast(error.message,true);
      return false;
    }finally{
      draftState.request=null;
      if(token===S.routeToken)updateSaveState();
    }
  })();
  draftState.request=requesting;
  updateSaveState();
  const saved=await requesting;
  if(saved&&!silent&&token===S.routeToken&&!S.dirty)render();
  return saved;
}
async function switchAnalysisMode(form){
  const mode=new FormData(form).get('mode'), token=S.routeToken, jobId=S.job.id;
  await busy(form.querySelector('button'),async()=>{
    if(mode!=='clipsai'){
      const check=await api('/api/settings/test',{method:'POST'});
      if(!check.ok)throw new Error((check.message||'The saved model is unreachable.')+' Check Settings or choose ClipsAI for local discovery.');
    }
    if(token!==S.routeToken||jobId!==S.job?.id)return;
    const job=await api(`/api/jobs/${encodeURIComponent(jobId)}/analysis-mode`,{method:'POST',body:{mode}});
    await refreshJobs();
    if(token!==S.routeToken||jobId!==S.job?.id)return;
    S.job=job;render();toast('Clip analysis queued. Existing edits are kept.');
  });
}
async function jobAction(command,button,clipIds){
  if(S.jobMutation || draftState.request)return;
  const token=S.routeToken, jobId=S.job.id, clipId=S.clip?.id;
  S.jobMutation=true;
  try{
    return await busy(button,async()=>{
      const job=await api(`/api/jobs/${encodeURIComponent(jobId)}/${command}`,{method:'POST',body:clipIds?{clip_ids:clipIds}:{}});
      await refreshJobs();
      if(token!==S.routeToken || jobId!==S.job?.id)return;
      S.job=job;
      if(S.view==='editor'&&!S.dirty){
        S.clip=job.clips.find(item=>item.id===clipId)||S.clip;
        initDraft(S.clip,draftState.recovered);
      }
      render();
      toast(command==='cancel'?'Cancellation requested. Completed exports are preserved.':
        command==='resume'?'Project queued to resume.':`${({render:'Render',preview:'Preview',metadata:'Metadata',retry:'Retry'})[command]||'Work'} queued.`);
    });
  }finally{S.jobMutation=false;}
}
async function clipWork(command,button){
  const token=S.routeToken;
  if((S.dirty||draftState.request)&&!await saveClip(true))return;
  if(token!==S.routeToken||S.dirty)return;
  return jobAction(command,button,[S.clip.id]);
}
async function copyText(text){try{await navigator.clipboard.writeText(text);toast('Copied to clipboard.');}catch{const input=document.createElement('textarea');input.value=text;input.style.position='fixed';input.style.opacity='0';document.body.append(input);input.select();const ok=document.execCommand('copy');input.remove();if(ok)toast('Copied to clipboard.');else toast('Clipboard access is unavailable. Select and copy the text directly.',true);}}
function refreshEditorTab(){const content=$('#editor-content');if(content){content.innerHTML=editorTabContent();content.setAttribute('aria-labelledby','clip-tab-'+S.editorTab);$$('.editor-tab').forEach(b=>{const on=b.dataset.tab===S.editorTab;b.classList.toggle('active',on);b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;});bindLocal();globalThis.MindCutFraming?.refresh();}}
function jumpTranscript(direction){
  const query=($('#transcript-query')?.value||'').trim();
  if(!query)return;
  const normalize=text=>String(text||'').toLocaleLowerCase().replace(/[^\p{L}\p{N}'’]+/gu,' ').trim();
  const terms=normalize(query).split(/\s+/).filter(Boolean);
  if(!terms.length)return;
  const words=S.transcript?.words||[];
  const normalized=words.map(word=>normalize(S.draft?.word_overrides?.[word.id]||word.display_text||word.text));
  const hits=[];
  for(let i=0;i<=normalized.length-terms.length;i++){
    if(terms.every((word,offset)=>normalized[i+offset].includes(word)))hits.push(i);
  }
  if(query!==S.transcriptQuery)S.transcriptMatch=direction>0?-1:0;
  S.transcriptQuery=query;
  if(!hits.length){
    S.transcriptSearchStatus='No matching words.';
    $('#transcript-search-status').textContent=S.transcriptSearchStatus;
    return;
  }
  S.transcriptMatch=(S.transcriptMatch+direction+hits.length)%hits.length;
  const index=hits[S.transcriptMatch];
  S.transcriptPage=Math.floor(index/WORDS_PER_PAGE);
  S.transcriptSearchStatus=`${S.transcriptMatch+1} of ${hits.length} · ${fmtTime(words[index].start)}`;
  refreshEditorTab();
  const word=$('#transcript-words [data-index="'+index+'"]');
  word?.classList.add('search-match');
  word?.scrollIntoView({block:'nearest'});
  $('#transcript-query')?.focus({preventScroll:true});
  MindCutFraming.seek(words[index].start);
}

async function exportFolderAction(action,button){
  const token=S.routeToken,job=S.job;
  const address='/api/jobs/'+encodeURIComponent(job.id)+'/export-folder';
  await busy(button,async()=>{
    if(action==='open'){
      const result=await api(address+'/open',{method:'POST'});
      toast(result.message,result.ok===false);
      return;
    }
    const result=await api(address,{method:action==='clear'?'DELETE':'POST'});
    if(result.cancelled || token!==S.routeToken || S.job?.id!==job.id)return;
    S.job.export_folder=result.folder;
    render();
    if(result.warning)toast(result.warning,true);
    else if(action==='clear')toast('Future renders will stay in the project. Saved copies are kept.');
    else toast(result.copied?`Saved ${result.copied} video ${result.copied===1?'copy':'copies'}.`:'Folder ready. Verified renders will be copied there.');
  });
}

function wordClick(index){if(!isEditable())return;const words=S.transcript.words,w=words[index];if(S.wordMode==='correct'){openDialog('Correct caption word',`<form id="correct-word-form"><div class="dialog-body"><p>Keep this correction attached to the original word timing. To change the spoken words themselves, edit the source.</p><div class="field"><label for="word-correction">Caption text at ${fmtTime(w.start)}</label><input id="word-correction" name="text" value="${esc(S.draft.word_overrides?.[w.id]||w.display_text||w.text)}" required maxlength="60"><input type="hidden" name="word_id" value="${esc(w.id)}"><small>Use one word. Changes to word segmentation need separate timing alignment.</small></div></div><div class="dialog-footer"><button type="button" class="btn ghost" data-action="close-dialog">Cancel</button><button class="btn primary" type="submit">Apply correction</button></div></form>`);setTimeout(()=>$('#word-correction')?.select(),30);return;}if(S.wordMode==='exclude'){const {start,end}=wordsForDraft();if(index<start||index>end){toast('Choose a word inside the selected clip.');return;}const ids=new Set(S.draft.excluded_word_ids||[]);if(ids.has(w.id))ids.delete(w.id);else ids.add(w.id);S.draft.excluded_word_ids=[...ids];markDirty();refreshTranscript();return;}if(S.rangeAnchor===null){S.rangeAnchor=index;$('#word-help').textContent=`Start selected at ${fmtTime(w.start)}. Click the last word of your clip.`;$$('.transcript-word').forEach(el=>el.classList.toggle('boundary',Number(el.dataset.index)===index));}else{const a=Math.min(S.rangeAnchor,index),b=Math.max(S.rangeAnchor,index);S.draft.start_word_id=words[a].id;S.draft.end_word_id=words[b].id;trimExcludedToRange();S.rangeAnchor=null;markDirty();refreshEditorTab();}}
function refreshTranscript(){const el=$('#transcript-words');if(!el)return;const scroll=el.scrollTop;el.innerHTML=renderWords();el.scrollTop=scroll;}
function openDialog(title,body){const d=$('#app-dialog');$('#dialog-content').innerHTML=`<div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2><button class="icon-button" data-action="close-dialog" aria-label="Close dialog">${icon('close',18)}</button></div>${body}`;if(!d.open)d.showModal();}
function closeDialog(){const d=$('#app-dialog');if(d.open)d.close();}
function presetDialog(){const current=S.view==='editor'?S.draft?.settings:S.newSettings;openDialog('Save your signature style',`<form id="save-preset-form"><div class="dialog-body"><p>${S.view==='editor'?'Save this clip’s current style and pacing settings.':'Save the current new-project defaults as a reusable preset.'}</p><div class="form-stack"><div class="field"><label for="preset-name">Preset name</label><input id="preset-name" name="name" maxlength="60" required placeholder="My psychology series"></div><div class="field"><label for="preset-description">Description <span class="quiet">· optional</span></label><textarea id="preset-description" name="description" rows="2" placeholder="Bold captions, clean blur framing, natural pacing."></textarea></div></div></div><div class="dialog-footer"><button type="button" class="btn ghost" data-action="close-dialog">Cancel</button><button type="submit" class="btn primary">Save preset</button></div></form>`);S.pendingPreset=clone(current||DEFAULTS);}
async function manualDialog(button){await busy(button,async()=>{S.transcript=await api(`/api/jobs/${encodeURIComponent(S.job.id)}/transcript`);if(!S.transcript.words?.length)throw new Error('The source transcript is not ready yet.');S.manualRange=null;S.manualAnchor=null;S.manualPage=0;openDialog('Choose a moment',`<form id="manual-clip-form"><div class="dialog-body manual-selector"><p>Click the first word, then the last word. Choose a passage with a complete idea and a clear payoff.</p><div class="transcript-words" id="manual-transcript">${renderWords(true)}</div><div id="manual-pager">${transcriptPager(true)}</div><div class="manual-selection-info"><span id="manual-range-label">No range selected</span><button type="button" class="text-button" data-action="clear-manual-range">Reset</button></div><div class="field"><label for="manual-title">Clip title <span class="quiet">· optional</span></label><input id="manual-title" name="title" maxlength="120" placeholder="A moment worth sharing"></div></div><div class="dialog-footer"><button type="button" class="btn ghost" data-action="close-dialog">Cancel</button><button type="submit" class="btn primary" id="create-manual-clip" disabled>Create clip</button></div></form>`);});}
function manualWord(index){if(S.manualAnchor===null){S.manualAnchor=index;S.manualRange={start:index,end:index};$('#manual-range-label').textContent='Now choose the last word.';}else{S.manualRange={start:Math.min(index,S.manualAnchor),end:Math.max(index,S.manualAnchor)};S.manualAnchor=null;const words=S.transcript.words;$('#manual-range-label').textContent=`${fmtTime(words[S.manualRange.start].start)} – ${fmtTime(words[S.manualRange.end].end)} · ${(words[S.manualRange.end].end-words[S.manualRange.start].start).toFixed(1)} seconds`;$('#create-manual-clip').disabled=false;}const el=$('#manual-transcript'),scroll=el.scrollTop;el.innerHTML=renderWords(true);el.scrollTop=scroll;}
function performanceDialog(){const now=new Date();const localDate=new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,16);openDialog('Log a performance observation',`<form id="performance-form"><div class="dialog-body"><p>Record a snapshot from your platform analytics. All date fields use your browser’s local timezone.</p><div class="form-stack"><div class="field"><label for="performance-platform">Platform</label><select id="performance-platform" name="platform"><option value="tiktok">TikTok</option><option value="youtube">YouTube Shorts</option></select></div><div class="field-row"><div class="field"><label for="posted-at">Posted at</label><input id="posted-at" name="posted_at" type="datetime-local" required value="${localDate}"></div><div class="field"><label for="measured-at">Measured at</label><input id="measured-at" name="measured_at" type="datetime-local" required value="${localDate}"></div></div><div class="field-row four">${[['views','Views'],['likes','Likes'],['comments','Comments'],['shares','Shares']].map(([k,t])=>`<div class="field"><label for="metric-${k}">${t}</label><input id="metric-${k}" name="${k}" type="number" min="0" step="1" required value="0"></div>`).join('')}</div><div class="field-row"><div class="field"><label for="watch-time">Average watch <span class="quiet">· seconds</span></label><input id="watch-time" name="avg_watch_seconds" type="number" min="0" step=".1" placeholder="Optional"></div><div class="field"><label for="post-duration">Clip duration <span class="quiet">· seconds</span></label><input id="post-duration" name="duration" type="number" min="0" step=".1" placeholder="Optional"></div></div><div class="field"><label for="linked-clip">Clip <span class="quiet">· optional</span></label><select id="linked-clip" name="clip_id"><option value="">No clip selected</option>${S.jobs.flatMap(j=>(j.clips||[]).map(c=>`<option value="${esc(c.id)}">${esc(c.title||'Untitled clip')}</option>`)).join('')}</select></div><div class="field"><label for="performance-notes">Notes</label><textarea id="performance-notes" name="notes" rows="2" placeholder="What did you test or notice?"></textarea></div></div></div><div class="dialog-footer"><button class="btn ghost" type="button" data-action="close-dialog">Cancel</button><button class="btn primary" type="submit">Save observation</button></div></form>`);}

// Keep dragged links in the workspace; only a validated single video starts a job.
function hasLinkPayload(event){const types=Array.from(event.dataTransfer?.types||[]);return types.includes('text/uri-list')||types.includes('text/plain');}
document.addEventListener('dragover',event=>{if(hasLinkPayload(event)){event.preventDefault();if(event.dataTransfer)event.dataTransfer.dropEffect='copy';if(S.view==='studio')$('#link-dropzone')?.classList.add('dragover');}});
document.addEventListener('dragleave',event=>{if(!event.relatedTarget)$('#link-dropzone')?.classList.remove('dragover');});
document.addEventListener('dragend',()=>$('#link-dropzone')?.classList.remove('dragover'));
document.addEventListener('drop',event=>{if(hasLinkPayload(event)){event.preventDefault();$('#link-dropzone')?.classList.remove('dragover');if(!event.dataTransfer.files.length)importDroppedLink(event.dataTransfer);}});

// Delegated controls remain valid when a job update redraws a panel.
document.addEventListener('click',async event=>{
  if(event.target.closest('.skip-link')){event.preventDefault();$('#main').focus();return;}
  const nav=event.target.closest('[data-view]');if(nav){event.preventDefault();setView(nav.dataset.view);return;}
  const b=event.target.closest('[data-action]');if(!b||b.disabled)return;const action=b.dataset.action;
  try{if(action.startsWith('ca-')){await CreatorAssistant.action(action,b);return;}if(action.startsWith('pub-')){await PublishingUI.action(action,b);return;}switch(action){
    case 'toggle-menu':{
      const desktop=window.matchMedia('(min-width: 801px)').matches;
      const expanded=desktop?!document.body.classList.toggle('ws-compact-nav'):$('.sidebar').classList.toggle('open');
      if(desktop)localStorage.setItem('mindcut.compact-nav',String(!expanded));
      b.setAttribute('aria-expanded',String(expanded));
      break;
    }
    case 'workstation-health':Workstation.health();break;
    case 'project-view':
      S.projectLayout=b.dataset.mode;
      localStorage.setItem('mindcut.project-layout',S.projectLayout);
      $$('[data-action="project-view"]').forEach(item=>item.setAttribute('aria-pressed',String(item===b)));
      renderProjectResults();break;
    case 'preview-source':{
      const job=S.jobs.find(item=>item.id===b.dataset.id);
      const detailed=S.job?.id===b.dataset.id?S.job:job;
      Workstation.previewSource(detailed,detailed?.clips.find(item=>item.id===b.dataset.clip));
      break;
    }
    case 'resume-listed':
      await busy(b,async()=>{await api('/api/jobs/'+encodeURIComponent(b.dataset.id)+'/resume',{method:'POST',body:{}});await refreshJobs();navigate('#job/'+b.dataset.id);});break;
    case 'pause-autopilot':
      await busy(b,async()=>{await api('/api/publishing/config',{method:'PUT',body:{autopilot_enabled:false}});await Workstation.loadAutomation();render();toast('Publishing autopilot paused.');});break;
    case 'new-project':captureNewForm();setView('studio');break;
    case 'source-tab':captureNewForm();S.sourceTab=b.dataset.tab;render();break;
    case 'import-local-fallback':
      closeDialog();S.newSettings.analysis_mode='clipsai';render();
      await createProject($('#create-project-form'),{capture:false});break;
    case 'paste-youtube-link':await pasteYouTubeLink();break;
    case 'clear-file':event.stopPropagation();captureNewForm();S.file=null;render();break;
    case 'choose-transcript':$('#transcript-file').click();break;
    case 'clear-transcript':captureNewForm();S.transcriptFile=null;render();break;
    case 'open-job':navigate(`#job/${b.dataset.id}`);break;
    case 'open-clip':navigate(`#clip/${S.job.id}/${b.dataset.id}`);break;
    case 'back-to-project':navigate(`#job/${S.job.id}`);break;
    case 'reload-route':loadRoute();break;
    case 'job-action':await jobAction(b.dataset.command,b);break;
    case 'choose-export-folder':await exportFolderAction('choose',b);break;
    case 'open-export-folder':await exportFolderAction('open',b);break;
    case 'clear-export-folder':await exportFolderAction('clear',b);break;
    case 'locate-source':$('#relink-file')?.click();break;
    case 'transcript-find-prev':jumpTranscript(-1);break;
    case 'undo-edit':{
      const patch=draftState.undo.pop();
      if(patch){S.draft={...S.draft,...patch};S.rangeAnchor=null;markDirty(false);refreshEditorTab();}
      break;
    }
    case 'recover-draft':{
      if(!draftState.recovered || !isEditable())break;
      const {patch}=draftState.recovered;
      draftState.recovered=null;
      S.draft={...S.draft,...patch};
      markDirty();render();
      break;
    }
    case 'clear-recovered-draft':
      if(confirm('Discard the stored recovery draft?')){
        await busy(b,async()=>{await writeRecoveredDraft(clipAddress(S.job,S.clip),null);draftState.recovered=null;render();});
      }
      break;
    case 'open-folder':await busy(b,async()=>{const r=await api(`/api/jobs/${encodeURIComponent(S.job.id)}/open-folder`,{method:'POST',body:{}});toast(r.message||'Output folder opened.',r.ok===false);});break;
    case 'download-bundle':await busy(b,async()=>{const response=await fetch(`/api/jobs/${encodeURIComponent(S.job.id)}/bundle`);if(!response.ok){let e;try{e=await response.json();}catch{}throw new Error(e?.detail||'The export bundle could not be prepared.');}const blob=await response.blob();const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=`mindcut-${S.job.id.slice(0,8)}.zip`;link.click();setTimeout(()=>URL.revokeObjectURL(url),10000);toast('Export bundle downloaded.');});break;
    case 'editor-tab':S.editorTab=b.dataset.tab;refreshEditorTab();break;
    case 'word-mode':S.wordMode=b.dataset.mode;S.rangeAnchor=null;refreshEditorTab();break;
    case 'word':wordClick(Number(b.dataset.index));break;
    case 'transcript-page':{const manual=b.dataset.manual==='true',key=manual?'manualPage':'transcriptPage';const max=Math.ceil((S.transcript?.words?.length||0)/WORDS_PER_PAGE)-1;S[key]=Math.max(0,Math.min(max,S[key]+Number(b.dataset.direction)));if(manual){$('#manual-transcript').innerHTML=renderWords(true);$('#manual-transcript').scrollTop=0;$('#manual-pager').innerHTML=transcriptPager(true);}else{refreshEditorTab();if(S.rangeAnchor!==null)$('#word-help').textContent='First word selected on another page. Click the last word to finish the range.';}break;}
    case 'source-seek':{const video=$('#source-video');const words=S.transcript.words;const w=words.find(w=>w.id===S.draft.start_word_id);if(video){video.currentTime=Math.max(0,(w?.start||0)-2);video.play().catch(()=>{});}break;}
    case 'clip-style':S.draft.settings={...S.draft.settings,caption_preset:b.dataset.preset};markDirty();refreshEditorTab();break;
    case 'platform':S.platform=b.dataset.platform;refreshEditorTab();break;
    case 'hook-variant':S.draft.metadata.hook=S.draft.metadata.hook_variants[Number(b.dataset.index)];markDirty();refreshEditorTab();break;
    case 'copy-field':{let value=S.draft.metadata?.[b.dataset.field]||'';if(Array.isArray(value))value=value.join(b.dataset.field==='youtube_tags'?', ':' ');await copyText(value);break;}
    case 'copy-platform':{const m=S.draft.metadata||{};await copyText(S.platform==='tiktok'?`${m.tiktok_caption||''}\n\n${(m.hashtags||[]).join(' ')}`:`${m.youtube_title||''}\n\n${m.youtube_description||''}`);break;}
    case 'save-clip':await busy(b,()=>saveClip());break;
    case 'delete-clip':if(confirm('Remove this clip from the project? Your original source video will stay intact.')){await busy(b,async()=>{const jobId=S.job.id;await api(`/api/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(S.clip.id)}`,{method:'DELETE'});S.dirty=false;await refreshJobs();navigate(`#job/${jobId}`);toast('Clip removed from the project.');});}break;
    case 'render-one':await clipWork('render',b);break;
    case 'preview-one':await clipWork('preview',b);break;
    case 'regenerate-metadata':await clipWork('metadata',b);break;
    case 'retry-clip':await busy(b,async()=>{S.job=await api(`/api/jobs/${encodeURIComponent(S.job.id)}/retry`,{method:'POST',body:{clip_id:S.clip.id}});await refreshJobs();render();});break;
    case 'save-preset-dialog':presetDialog();break;
    case 'use-preset':{const p=S.presets.find(p=>p.id===b.dataset.id);if(p){S.newSettings={...DEFAULTS,...S.settings.defaults,...p.settings};S.usingPreset=p.name;setView('studio');toast(`${p.name} is ready for your next project.`);}break;}
    case 'delete-preset':{const p=S.presets.find(p=>p.id===b.dataset.id);if(p&&!p.builtin&&confirm(`Delete the “${p.name}” preset? Existing clips will keep their settings.`)){await busy(b,async()=>{await api(`/api/presets/${encodeURIComponent(p.id)}`,{method:'DELETE'});S.presets=(await api('/api/presets')).presets;render();toast('Preset deleted.');});}break;}
    case 'close-dialog':closeDialog();break;
    case 'add-manual':await manualDialog(b);break;
    case 'manual-word':manualWord(Number(b.dataset.index));break;
    case 'clear-manual-range':S.manualRange=null;S.manualAnchor=null;$('#manual-transcript').innerHTML=renderWords(true);$('#manual-range-label').textContent='No range selected';$('#create-manual-clip').disabled=true;break;
    case 'log-performance':performanceDialog();break;
    case 'refresh-health':await busy(b,async()=>{S.health=await api('/api/health');render();toast('Readiness checks refreshed.');});break;
    case 'refresh-cache-stats':await busy(b,async()=>{await loadCacheStats();});break;
    case 'clean-cache':await busy(b,async()=>{await cleanCache();});break;
    case 'use-freellmapi':case 'save-model':case 'load-models':case 'test-model':case 'test-generation':await ModelSetup.action(b.dataset.action,b);break;
  }}catch(error){toast(error.message,true);}
});
document.addEventListener('input',event=>{
  ModelSetup.capture(event);
  if(event.target.id==='inspector-width'){
    const value=Number(event.target.value);
    $('.ws-editor')?.style.setProperty('--inspector-share',`${value/100}fr`);
    localStorage.setItem('mindcut.inspector-width',String(value));
  }
  const el=event.target;if(el.matches('[data-draft-meta]')){if(!S.draft)return;const key=el.dataset.draftMeta;let value=el.value;if(el.dataset.array)value=key==='hashtags'?value.split(/[\s,]+/).filter(Boolean):value.split(',').map(s=>s.trim()).filter(Boolean);S.draft.metadata={...S.draft.metadata,[key]:value};markDirty();if(key==='youtube_title'&&$('#youtube-title-count'))$('#youtube-title-count').textContent=`${value.length}/59 characters`;}
  if(el.matches('[data-draft-setting]')&&el.type!=='checkbox'&&el.tagName!=='SELECT'){const key=el.dataset.draftSetting;S.draft.settings={...S.draft.settings,[key]:['number','range'].includes(el.type)?Number(el.value):el.value};markDirty();}
});
document.addEventListener('change',event=>{if(event.target.id==='ca-filter')CreatorAssistant.change(event);ModelSetup.capture(event);PublishingUI.change(event).catch(error=>toast(error.message,true));const el=event.target;if(el.matches('[data-performance-filter]'))PerformanceDesk.applyFilters();if(el.id==='caption-preset'){S.newSettings.caption_preset=el.value;const preview=$('#style-preview');if(preview)preview.innerHTML=renderStyleArt(el.value);}if(el.name==='manual'&&S.view==='studio'){S.manual=el.checked;$('#create-project-btn').innerHTML=`${icon(S.sourceTab==='url'?'download':'spark',18)}${createButtonText()}`;const description=$('#drop-mode-description');if(description)description.textContent=S.manual?'Download and transcription start automatically. You choose the moments.':'Download, transcription, and AI clip selection start automatically.';}if(el.matches('[data-draft-setting]')){const key=el.dataset.draftSetting;S.draft.settings={...S.draft.settings,[key]:el.type==='checkbox'?el.checked:el.type==='number'||el.type==='range'?Number(el.value):el.value};markDirty();}if(el.matches('[data-draft-boundary]')){S.draft[el.dataset.draftBoundary]=el.value;trimExcludedToRange();S.rangeAnchor=null;markDirty();refreshEditorTab();}if(el.id==='provider'){for(const id of ['#remote-note','#response-mode-field'])$(id)?.classList.toggle('hide',el.value!=='openai_compatible');}});
document.addEventListener('submit',async event=>{const f=event.target;if(!(f instanceof HTMLFormElement))return;event.preventDefault();const button=$('button[type="submit"]',f);if(f.id.startsWith('ca-')){await CreatorAssistant.submit(f,button);return;}if(f.id.startsWith('pub-')){await PublishingUI.submit(f,button);return;}if(f.id==='create-project-form'){createProject(f);return;}if(f.id==='analysis-mode-form'){await switchAnalysisMode(f);return;}const data=new FormData(f);switch(f.id){
  case 'settings-form':await busy(button,async()=>{const defaults={...DEFAULTS,...S.settings.defaults,clip_count:Number(data.get('default_clip_count')),caption_preset:data.get('default_caption_preset'),creator_timezone:data.get('creator_timezone'),audience_timezone:data.get('audience_timezone'),audience_confirmed:data.get('audience_confirmed')==='on',post_hour:Number(data.get('post_hour')),spacing_hours:Number(data.get('spacing_hours'))};const payload={provider:data.get('provider'),base_url:data.get('base_url'),model:data.get('model'),response_mode:data.get('response_mode')||'auto',api_key:data.get('api_key')||'',clear_api_key:data.get('clear_api_key')==='on',timeout:Number(data.get('timeout')),whisper_model:data.get('whisper_model'),whisper_device:data.get('whisper_device'),whisper_compute_type:data.get('whisper_compute_type'),defaults};await ModelSetup.saveAll(payload);});break;
  case 'correct-word-form':{const text=String(data.get('text')).trim();if(!text||/\s/.test(text)){toast('Use one word so its original timing stays valid.',true);break;}S.draft.word_overrides={...S.draft.word_overrides,[data.get('word_id')]:text};markDirty();closeDialog();refreshEditorTab();break;}
  case 'save-preset-form':await busy(button,async()=>{await api('/api/presets',{method:'POST',body:{name:String(data.get('name')).trim(),description:String(data.get('description')||'').trim(),settings:S.pendingPreset}});S.presets=(await api('/api/presets')).presets||[];closeDialog();if(S.view==='presets')render();toast('Your style preset is saved.');});break;
  case 'manual-clip-form':await busy(button,async()=>{if(!S.manualRange||S.manualAnchor!==null)throw new Error('Choose a first and last word before creating the clip.');const w=S.transcript.words;const clip=await api(`/api/jobs/${encodeURIComponent(S.job.id)}/clips`,{method:'POST',body:{start_word_id:w[S.manualRange.start].id,end_word_id:w[S.manualRange.end].id,title:String(data.get('title')||'').trim()||undefined}});closeDialog();await refreshJobs();navigate(`#clip/${S.job.id}/${clip.id}`);toast('Manual clip created. Refine the style, then build its preview.');});break;
  case 'transcript-search-form':jumpTranscript(1);break;
  case 'performance-form':await busy(button,async()=>{const posted=new Date(data.get('posted_at')),measured=new Date(data.get('measured_at'));if(measured<posted)throw new Error('The measurement time must be after the post time.');const payload={platform:data.get('platform'),posted_at:posted.toISOString(),measured_at:measured.toISOString(),views:Number(data.get('views')),likes:Number(data.get('likes')),comments:Number(data.get('comments')),shares:Number(data.get('shares')),notes:String(data.get('notes')||'')};for(const k of ['avg_watch_seconds','duration'])if(data.get(k)!=='')payload[k]=Number(data.get(k));if(data.get('clip_id'))payload.clip_id=data.get('clip_id');await api('/api/analytics',{method:'POST',body:payload});await PerformanceDesk.load();closeDialog();render();toast('Performance observation saved.');});break;
}});
document.addEventListener('keydown',event=>{
  const tab=event.target.closest('.editor-tab');
  if(tab&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){
    const tabs=$$('.editor-tab',tab.parentElement);
    const current=tabs.indexOf(tab);
    const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(current+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
    event.preventDefault();
    tabs[next].click();
    tabs[next].focus();
    return;
  }
  const word=event.target.closest('.transcript-word');if(word&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){const siblings=$$('.transcript-word',word.parentElement);const index=siblings.indexOf(word);let next=event.key==='Home'?0:event.key==='End'?siblings.length-1:Math.max(0,Math.min(siblings.length-1,index+(event.key==='ArrowRight'?1:-1)));siblings[next]?.focus();event.preventDefault();return;}const isInput=event.target.closest('input,textarea,select,[contenteditable]');if(!isInput&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&event.key.toLowerCase()==='n'&&!$('#app-dialog').open){event.preventDefault();setView('studio');}if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='s'&&S.view==='editor'){event.preventDefault();saveClip();}if(event.key==='Escape')$('.sidebar').classList.remove('open');});
window.addEventListener('beforeunload',event=>{
  if(S.dirty)flushDraft().catch(()=>{});
  const pendingBufferKey=PublishingUI.hasPending();
  const pendingModelKey=ModelSetup.hasPending();
  if(pendingBufferKey)PublishingUI.flush().catch(()=>{});
  if(pendingModelKey)ModelSetup.flush().catch(()=>{});
  if(S.dirty||S.uploading||pendingModelKey||pendingBufferKey){event.preventDefault();event.returnValue='';}
});
window.addEventListener('hashchange',loadRoute);
$('#app-dialog').addEventListener('click',event=>{if(event.target===$('#app-dialog')){const r=$('#app-dialog').getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)closeDialog();}});
(async function init(){const compact=localStorage.getItem('mindcut.compact-nav')==='true';document.body.classList.toggle('ws-compact-nav',compact);$('[data-action="toggle-menu"]').setAttribute('aria-expanded',String(matchMedia('(min-width: 801px)').matches&&!compact));hydrateIcons();const results=await Promise.allSettled([api('/api/settings'),api('/api/health'),api('/api/jobs'),api('/api/presets')]);if(results[0].status==='fulfilled')S.settings=results[0].value;if(results[1].status==='fulfilled')S.health=results[1].value;if(results[2].status==='fulfilled')S.jobs=results[2].value.jobs||[];if(results[3].status==='fulfilled')S.presets=results[3].value.presets||[];S.newSettings={...DEFAULTS,...S.settings.defaults};S.ready=true;if(results.every(r=>r.status==='rejected')){S.view='studio';render();toast('Could not connect to the local backend. Start the application and reload this page.',true);}else await loadRoute();})();
