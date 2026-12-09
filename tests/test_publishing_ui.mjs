import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import test from 'node:test';

const source = await readFile(new URL('../static/publishing-ui.js', import.meta.url), 'utf8');

function harness(harnessOptions = {}) {
  const requests = [], errors = [], dialogs = [], elements=new Map(),timers=new Map(),connectKeys=[];
  let timerId=0,savedKey=harnessOptions.savedKey||'',renders=0;
  const config={buffer_configured:!!savedKey,buffer_key_persisted:!!savedKey,buffer_key_saved_at:savedKey?'2026-11-26T18:00:00Z':null,storage_configured:true,autopilot_enabled:false};
  const node=value=>({value,placeholder:'',textContent:'',innerHTML:'',hidden:false,classList:{toggle(){}}});
  if(harnessOptions.keyInput){elements.set('#pub-buffer_api_key',node(''));elements.set('#pub-buffer-key-status',node(''));elements.set('#pub-buffer-status-badge',node(''));elements.set('#pub-buffer-saved-receipt',node(''));elements.set('#pub-account-grid',node(''));}

  const account = {id:'test-youtube-channel', name:'Unit-test channel', platform:'youtube', connected:true, automatic:true, paused:false};
  class FormDataFixture {
    constructor(form) { this.data = form.data || {}; }
    get(key) { const value=this.data[key];return Array.isArray(value)?value[0]:value??null; }
    getAll(key) { const value=this.data[key];return value==null?[]:Array.isArray(value)?value:[value]; }
  }
  const ctx = vm.createContext({
    console, URL, Date, Intl, Number, String, Object, Set, Map, Promise,
    FormData:FormDataFixture,
    setTimeout:(fn,delay)=>{const id=++timerId;timers.set(id,{fn,delay});return id;},
    clearTimeout:id=>timers.delete(id),
    api: async (path,options={}) => {
      requests.push({path,...options});
      if(harnessOptions.api){const override=await harnessOptions.api(path,options);if(override!==undefined)return override;}
      if(path.endsWith('/config')){
        let invalidated=false;
        if(options.method==='PUT'){
          if(options.body.buffer_api_key){invalidated=savedKey!==options.body.buffer_api_key;savedKey=options.body.buffer_api_key;}
          for(const [key,value] of Object.entries(options.body))if(!['buffer_api_key','storage_access_key','storage_secret_key'].includes(key))config[key]=value;
          config.buffer_configured=!!savedKey;
          config.buffer_key_persisted=!!savedKey;
          config.buffer_key_saved_at=savedKey?'2026-11-26T18:00:00Z':null;
        }
        return {...config,...(options.method?{accounts_invalidated:invalidated}:{})};
      }
      if(path.endsWith('/connect')){connectKeys.push(savedKey);return {accounts:[account]};}
      if(path.endsWith('/accounts'))return {accounts:[account]};
      if(path.endsWith('/posts'))return {posts:harnessOptions.posts||[],worker_running:true,worker_error:harnessOptions.workerError||null};
      if(path.endsWith('/metrics'))return options.method?{id:'test-observation',...options.body}:{entries:[]};
      if(path.includes('/recommendations?'))return {slots:[]};
      throw new Error('Unexpected request in UI guard test: '+path);
    },
    busy: async (_button, fn) => {try{return await fn();}catch(error){errors.push(error.message);return null;}},
    toast: message => errors.push(message),
    S:{dirty:false,clip:{id:'clip-fixture',revision:2,export_revision:1},job:{id:'job-fixture',clips:[]}},
    hasCurrentExport:clip=>clip.export_revision===clip.revision,
    openDialog:(title,body)=>dialogs.push({title,body}),
    esc:value=>String(value??''), icon:()=>'', render:()=>{renders++;}, startPolling:()=>{},
    $:selector=>elements.get(selector)||null, $$:()=>[],
    num:(v,f=0)=>Number.isFinite(Number(v))?Number(v):f,
    fmtTime:()=>'',fmtTimestamp:()=>'',fmtNumber:value=>String(value),
    closeDialog:()=>{},navigate:()=>{}
  });
  vm.runInContext(source+'\nglobalThis.subject = PublishingUI;',ctx);
  return {subject:ctx.subject,requests,errors,dialogs,account,elements,timers,connectKeys,
    key:()=>savedKey,renders:()=>renders,
    runTimers:async()=>{const pending=[...timers];for(const [id,{fn}] of pending){timers.delete(id);fn();}await new Promise(resolve=>setImmediate(resolve));}};
}

test('stale video cannot open an external publishing flow',async()=>{
  const h=harness();
  await h.subject.action('pub-schedule-clip',{dataset:{}});
  assert.match(h.errors.join(' '),/current, verified final MP4/);
  assert.equal(h.requests.length,0);
});

test('publishing approval is required before any schedule mutation',async()=>{
  const h=harness();await h.subject.load('accounts');
  await h.subject.submit({id:'pub-schedule-form',data:{account_ids:[h.account.id],mode:'auto',made_for_kids:'false'}},null);
  assert.match(h.errors.join(' '),/Approve the clip and public posting/);
  assert.equal(h.requests.filter(r=>r.method).length,0);
});

test('YouTube audience must be an explicit choice even with publishing approval',async()=>{
  const h=harness();await h.subject.load('accounts');
  await h.subject.submit({id:'pub-schedule-form',data:{account_ids:[h.account.id],mode:'auto',consent:'on',made_for_kids:'',title:'Test title'}},null);
  assert.match(h.errors.join(' '),/Choose the YouTube audience/);
  assert.equal(h.requests.filter(r=>r.method).length,0);
});

test('autopilot cannot be enabled without explicit public-posting consent',async()=>{
  const h=harness();await h.subject.load('accounts');
  await h.subject.submit({id:'pub-autopilot-form',data:{autopilot_enabled:'on',account_ids:[h.account.id],made_for_kids:'false'}},null);
  assert.match(h.errors.join(' '),/Approve public posting and media upload/);
  assert.equal(h.requests.filter(r=>r.method).length,0);
});


test('AI-generated disclosure is passed for an explicitly approved YouTube autopilot',async()=>{
  const h=harness();await h.subject.load('accounts');
  await h.subject.submit({id:'pub-autopilot-form',data:{autopilot_enabled:'on',autopilot_consent:'on',account_ids:[h.account.id],made_for_kids:'false',is_ai_generated:'on',category_id:'27'}},null);
  const write=h.requests.find(r=>r.method==='PUT');
  assert.equal(write.body.autopilot_payload.is_ai_generated,true);
  assert.equal(write.body.autopilot_payload.made_for_kids,false);
  assert.equal(write.body.autopilot_consent,true);
});

test('unknown engagement remains absent rather than being recorded as zero',async()=>{
  const h=harness();await h.subject.load('accounts');
  const measured=new Date(Date.now()-60000),published=new Date(measured.getTime()-48*3600000);
  await h.subject.submit({id:'pub-metric-form',data:{account_id:h.account.id,published_at:published.toISOString(),observed_at:measured.toISOString(),window_hours:'48',views:'12',likes:'',comments:'',shares:''}},null);
  const write=h.requests.find(r=>r.method==='POST'&&r.path.endsWith('/metrics'));
  assert.equal(write.body.views,12);
  assert.equal(Object.hasOwn(write.body,'likes'),false);
  assert.equal(Object.hasOwn(write.body,'comments'),false);
  assert.equal(Object.hasOwn(write.body,'shares'),false);
});


test('a running thread does not hide an actionable publishing worker error',async()=>{
  const h=harness({workerError:'Clip copy requires an audience choice.'});
  await h.subject.load('publishing');
  const markup=h.subject.renderPublishing();
  assert.match(markup,/Publishing needs attention/);
  assert.match(markup,/Clip copy requires an audience choice/);
  assert.match(markup,/WORKER NEEDS ATTENTION/);
  assert.doesNotMatch(markup,/LOCAL WORKER RUNNING/);
});


test('stale posts can request cancellation while uncertain submissions remain visibly unconfirmed',async()=>{
  const h=harness({posts:[
    {id:'stale-fixture',status:'stale',title:'Stale export',platform:'youtube',account_name:'Unit-test channel',due_at:'2030-01-01T00:00:00Z',timezone:'Asia/Manila'},
    {id:'uncertain-fixture',status:'needs_review',title:'Uncertain submission',platform:'youtube',account_name:'Unit-test channel',due_at:'2030-01-01T00:00:00Z',timezone:'Asia/Manila'},
    {id:'draft-fixture',status:'draft',title:'Provider draft',platform:'youtube',account_name:'Unit-test channel',due_at:'2030-01-01T00:00:00Z',timezone:'Asia/Manila'},
  ]});
  await h.subject.load('publishing');
  const markup=h.subject.renderPublishing();
  assert.match(markup,/data-action="pub-cancel-post" data-id="stale-fixture"/);
  assert.match(markup,/data-action="pub-cancel-post" data-id="uncertain-fixture"/);
  assert.match(markup,/Open Buffer/);
  assert.match(markup,/Check provider/);
  assert.match(markup,/href="https:\/\/publish.buffer.com"/);
  assert.doesNotMatch(markup,/data-action="pub-cancel-post" data-id="draft-fixture"/);
  assert.doesNotMatch(markup,/Post cancelled/);
});

test('interrupted native cancellation links to YouTube and suppresses retry until refresh',async()=>{
  const h=harness({posts:[{id:'native-fixture',provider:'youtube',status:'needs_review',cancellation_pending:true,
    remote_id:'abcdef01234',platform:'youtube',due_at:'2030-01-01T00:00:00Z'}]});
  await h.subject.load('publishing');
  const markup=h.subject.renderPublishing();
  assert.match(markup,/https:\/\/studio.youtube.com\/video\/abcdef01234\/edit/);
  assert.match(markup,/Refresh the post to confirm cancellation with YouTube Studio/);
  assert.match(markup,/data-action="pub-refresh-post" data-id="native-fixture"/);
  assert.doesNotMatch(markup,/data-action="pub-cancel-post" data-id="native-fixture"/);
});

test('rescheduling requires fresh approval and keeps the targeted queue ID',async()=>{
  const h=harness({api:path=>path.endsWith('/reschedule')?{status:'queued'}:undefined});
  const data={post_id:'existing-post',due_at:new Date(Date.now()+48*3600000).toISOString()};
  await h.subject.submit({id:'pub-reschedule-form',data},null);
  assert.equal(h.requests.length,0);
  await h.subject.submit({id:'pub-reschedule-form',data:{...data,consent:'on'}},null);
  assert.deepEqual(JSON.parse(JSON.stringify(h.requests[0])),{
    path:'/api/publishing/posts/existing-post/reschedule',method:'POST',body:{due_at:data.due_at,consent:true}});
});


test('pasted Buffer key auto-saves independently of incomplete storage and stays private',async()=>{
  const h=harness({keyInput:true});await h.subject.load('accounts');h.subject.bind();
  const key=h.elements.get('#pub-buffer_api_key');key.value='  test-buffer-key  ';
  h.elements.set('#pub-storage_public_url',{value:'not-a-valid-url'});
  key.oninput({inputType:'insertFromPaste'});
  assert.match(h.elements.get('#pub-buffer-key-status').textContent,/Saving/);
  assert.equal([...h.timers.values()][0].delay,0);
  await h.runTimers();
  const writes=h.requests.filter(r=>r.method==='PUT');assert.equal(writes.length,1);
  assert.deepEqual(JSON.parse(JSON.stringify(writes[0].body)),{buffer_api_key:'test-buffer-key'});
  assert.equal(h.key(),'test-buffer-key');assert.equal(key.value,'');
  assert.equal(h.elements.get('#pub-storage_public_url').value,'not-a-valid-url');
  assert.match(h.elements.get('#pub-buffer-key-status').textContent,/API key saved/);
  const receipt=h.elements.get('#pub-buffer-saved-receipt');
  assert.equal(receipt.hidden,false);assert.match(receipt.innerHTML,/Saved API key.*••••••••••••/);
  assert.match(receipt.innerHTML,/Saved and verified on this computer/);
  assert.doesNotMatch(receipt.innerHTML,/test-buffer-key/);
  assert.doesNotMatch(h.subject.renderAccounts(),/test-buffer-key/);
  assert.equal(h.renders(),0);assert.equal(h.connectKeys.length,0);
});

test('Sync saves and applies a just-pasted key before contacting Buffer',async()=>{
  const h=harness({keyInput:true});await h.subject.load('accounts');h.subject.bind();
  const key=h.elements.get('#pub-buffer_api_key');key.value='new-test-key';key.oninput({inputType:'insertText'});
  await h.subject.action('pub-sync',{});
  const operations=h.requests.filter(r=>r.method);
  assert.deepEqual(operations.map(r=>[r.method,r.path]),[['PUT','/api/publishing/config'],['POST','/api/publishing/connect']]);
  assert.deepEqual(h.connectKeys,['new-test-key']);assert.equal(h.timers.size,0);
});

test('failed key save retains the input, reports the error, and prevents Sync until retry succeeds',async()=>{
  let fail=true;
  const h=harness({keyInput:true,api:async(path,options)=>{if(path.endsWith('/config')&&options.method==='PUT'&&fail)throw new Error('Disk is full.');}});
  await h.subject.load('accounts');h.subject.bind();
  const key=h.elements.get('#pub-buffer_api_key');key.value='retry-test-key';
  await h.subject.action('pub-sync',{});
  assert.equal(h.connectKeys.length,0);assert.equal(key.value,'retry-test-key');
  assert.match(h.elements.get('#pub-buffer-key-status').textContent,/Could not save.*Disk is full.*retry/);
  assert.doesNotMatch(h.elements.get('#pub-buffer-key-status').textContent,/retry-test-key/);
  fail=false;await h.subject.action('pub-save-key',{});
  assert.equal(h.key(),'retry-test-key');assert.equal(key.value,'');
  assert.match(h.elements.get('#pub-buffer-key-status').textContent,/API key saved/);
});

test('autosave finishes after navigation and restores an unsaved key for retry after a failed save',async()=>{
  let fail=true;
  const h=harness({keyInput:true,api:async(path,options)=>{if(path.endsWith('/config')&&options.method==='PUT'&&fail)throw new Error('Try saving again.');}});
  await h.subject.load('accounts');h.subject.bind();
  const key=h.elements.get('#pub-buffer_api_key');key.value='navigation-test-key';key.oninput({inputType:'insertText'});
  h.elements.delete('#pub-buffer_api_key');await h.runTimers();
  key.value='';h.elements.set('#pub-buffer_api_key',key);h.subject.bind();
  assert.equal(key.value,'navigation-test-key');
  assert.match(h.elements.get('#pub-buffer-key-status').textContent,/Could not save/);
  fail=false;await h.subject.action('pub-save-key',{});assert.equal(h.key(),'navigation-test-key');
});

test('editing the key while a save is in flight serializes writes and saves the newest key last',async()=>{
  let release;const first=new Promise(resolve=>{release=resolve;});let calls=0;
  const h=harness({keyInput:true,api:async(path,options)=>{if(path.endsWith('/config')&&options.method==='PUT'&&++calls===1)await first;}});
  await h.subject.load('accounts');h.subject.bind();const key=h.elements.get('#pub-buffer_api_key');
  key.value='older-test-key';const saving=h.subject.action('pub-save-key',{});
  await Promise.resolve();assert.equal(h.requests.filter(r=>r.method==='PUT').length,1);
  key.value='newest-test-key';key.oninput({inputType:'insertText'});
  await h.runTimers();assert.equal(h.requests.filter(r=>r.method==='PUT').length,1);
  release();await saving;
  assert.deepEqual(h.requests.filter(r=>r.method==='PUT').map(r=>r.body.buffer_api_key),['older-test-key','newest-test-key']);
  assert.equal(h.key(),'newest-test-key');assert.equal(key.value,'');
  assert.match(h.elements.get('#pub-buffer-key-status').textContent,/API key saved/);
});

test('empty key keeps the existing credential and Sync does not overwrite it',async()=>{
  const h=harness({keyInput:true,savedKey:'existing-test-key'});await h.subject.load('accounts');h.subject.bind();
  h.elements.get('#pub-buffer_api_key').value='   ';
  await h.subject.action('pub-sync',{});
  assert.equal(h.requests.filter(r=>r.method==='PUT').length,0);
  assert.deepEqual(h.connectKeys,['existing-test-key']);
});


test('pasting the current key keeps previously synced account cards',async()=>{
  const h=harness({keyInput:true,savedKey:'current-test-key'});await h.subject.load('accounts');h.subject.bind();
  h.elements.get('#pub-buffer_api_key').value='current-test-key';await h.subject.action('pub-save-key',{});
  assert.match(h.elements.get('#pub-account-grid').innerHTML,/Unit-test channel/);
  assert.doesNotMatch(h.elements.get('#pub-account-grid').innerHTML,/No social channels synced/);
});


test('navigation flush waits for durable key save before allowing document teardown',async()=>{
  let release;const saved=new Promise(resolve=>{release=resolve;});let persisted='old-key',routeOpened=false;
  const h=harness({keyInput:true,savedKey:persisted,api:async(path,options)=>{
    if(path.endsWith('/config')&&options.method==='PUT'){
      await saved;persisted=options.body.buffer_api_key;
      return {buffer_configured:true,buffer_key_persisted:true,buffer_key_saved_at:'2026-11-26T18:00:00Z',storage_configured:false,accounts_invalidated:true};
    }
  }});
  await h.subject.load('accounts');h.subject.bind();const key=h.elements.get('#pub-buffer_api_key');
  key.value='replacement-key';key.oninput({inputType:'insertText'});
  assert.equal(h.subject.hasPending(),true);
  assert.equal(h.elements.get('#pub-buffer-status-badge').textContent,'UNSAVED KEY');
  const navigate=(async()=>{await h.subject.flush();routeOpened=true;})();
  await Promise.resolve();assert.equal(routeOpened,false);assert.equal(persisted,'old-key');
  assert.equal(h.subject.hasPending(),true);assert.equal(h.timers.size,0);
  release();await navigate;
  assert.equal(routeOpened,true);assert.equal(persisted,'replacement-key');assert.equal(h.subject.hasPending(),false);
  // A fresh page has no closure or plaintext draft to rely on.
  const reopened=harness({keyInput:true,savedKey:persisted});await reopened.subject.load('accounts');reopened.subject.bind();
  assert.equal(reopened.key(),'replacement-key');assert.equal(reopened.elements.get('#pub-buffer_api_key').value,'');
  assert.equal(reopened.elements.get('#pub-buffer-saved-receipt').hidden,false);
  assert.match(reopened.elements.get('#pub-buffer-saved-receipt').innerHTML,/Saved API key/);
});

test('unload flush dispatches the pending key with keepalive before debounce is discarded',async()=>{
  const h=harness({keyInput:true,savedKey:'old-key'});await h.subject.load('accounts');h.subject.bind();
  const key=h.elements.get('#pub-buffer_api_key');key.value='last-paste-key';key.oninput({inputType:'insertText'});
  assert.equal(h.subject.hasPending(),true);
  const leaving=h.subject.flush();
  const write=h.requests.find(r=>r.method==='PUT');
  assert.ok(write,'The key request must be dispatched synchronously by unload flush.');
  assert.equal(write.keepalive,true);assert.equal(write.body.buffer_api_key,'last-paste-key');
  assert.equal(h.timers.size,0);await leaving;assert.equal(h.subject.hasPending(),false);
});

test('failed navigation flush keeps the pending guard and reports an unsaved replacement',async()=>{
  const h=harness({keyInput:true,savedKey:'old-key',api:async(path,options)=>{if(path.endsWith('/config')&&options.method==='PUT')throw new Error('Could not write settings.');}});
  await h.subject.load('accounts');h.subject.bind();const key=h.elements.get('#pub-buffer_api_key');
  key.value='unsaved-replacement';key.oninput({inputType:'insertText'});
  await assert.rejects(h.subject.flush(),/Could not write settings/);
  assert.equal(h.subject.hasPending(),true);assert.equal(key.value,'unsaved-replacement');
  assert.equal(h.elements.get('#pub-buffer-status-badge').textContent,'SAVE FAILED');
  assert.equal(h.elements.get('#pub-buffer-saved-receipt').hidden,true);
  assert.equal(h.key(),'old-key');
});

test('a configured key without verified persistence keeps the draft and never shows a saved receipt',async()=>{
  const h=harness({keyInput:true,savedKey:'old-key',api:async(path,options)=>{
    if(path.endsWith('/config')&&options.method==='PUT')return {buffer_configured:true,buffer_key_persisted:false};
  }});
  await h.subject.load('accounts');h.subject.bind();
  const key=h.elements.get('#pub-buffer_api_key');key.value='unconfirmed-new-key';
  await h.subject.action('pub-save-key',{});
  assert.equal(key.value,'unconfirmed-new-key');assert.equal(h.subject.hasPending(),true);
  assert.equal(h.elements.get('#pub-buffer-saved-receipt').hidden,true);
  assert.equal(h.elements.get('#pub-buffer-status-badge').textContent,'SAVE FAILED');
  assert.match(h.elements.get('#pub-buffer-key-status').textContent,/did not confirm.*stored/);
  assert.equal(h.connectKeys.length,0);
});

test('editing a replacement hides the old receipt immediately and never sends its mask as a credential',async()=>{
  const h=harness({keyInput:true,savedKey:'old-test-key'});await h.subject.load('accounts');h.subject.bind();
  const key=h.elements.get('#pub-buffer_api_key'),receipt=h.elements.get('#pub-buffer-saved-receipt');
  assert.equal(receipt.hidden,false);assert.equal(key.value,'');
  key.value='new-test-key';key.oninput({inputType:'insertText'});
  assert.equal(receipt.hidden,true);
  await h.subject.flush();
  assert.equal(receipt.hidden,false);assert.equal(key.value,'');
  const write=h.requests.find(r=>r.method==='PUT');assert.equal(write.body.buffer_api_key,'new-test-key');
  assert.doesNotMatch(JSON.stringify(write),/•/);
});
