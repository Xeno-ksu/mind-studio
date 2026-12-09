import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import test from 'node:test';

const app = await readFile(new URL('../static/app.js', import.meta.url), 'utf8');
const start = app.indexOf('const ModelSetup = (() => {');
const end = app.indexOf('// End model settings actions.', start);
assert.ok(start > 0 && end > start, 'Model settings actions are present');
const source = app.slice(start, end);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function harness({saved = {}, containerized = true, response = {ok:true, message:'Verified.'}, save, saveResponse} = {}) {
  const requests = [], notices = [], timers = new Map();
  let timerId = 0;
  const settings = {
    provider:'openai_compatible',base_url:'http://host.docker.internal:31415/v1',
    model:'auto',response_mode:'json_object',timeout:180,api_key_configured:true,api_key_persisted:true,api_key_saved_at:'2026-11-26T18:00:00Z',defaults:{},...saved,
  };
  let persisted = {...settings};
  const state = {settings,health:{containerized}};
  const classList = {remove() {}, toggle() {}};
  const fields = Object.fromEntries(Object.entries(settings).map(([key,value])=>[key,{name:key,value,checked:false}]));
  fields.api_key = {name:'api_key',value:''};
  fields.clear_api_key = {name:'clear_api_key',checked:false};
  const form = {id:'settings-form',elements:{namedItem:name=>fields[name]||null}};
  for (const field of Object.values(fields)) field.form = form;
  const nodes = {
    '#settings-form':form,
    '#model-test-result':{className:'',textContent:''},
    '#model-save-state':{className:'',textContent:''},
    '#model-key-status':{textContent:'',classList},
    '#model-key-saved-receipt':{innerHTML:'',hidden:true,classList},
    '#settings-save-state':{textContent:''},
    '#model-list-result':{textContent:''},
    '#model-setup-note':{classList,textContent:''},
    '#available-models':{innerHTML:''},
    '#remote-note':{classList},
    '#response-mode-field':{classList},
  };
  const ctx = vm.createContext({
    S:state, DEFAULTS:{},
    $:selector=>nodes[selector]||null, esc, icon:()=>'',
    setTimeout:fn=>{timers.set(++timerId,fn);return timerId;},
    clearTimeout:id=>timers.delete(id),
    toast:(message,error)=>notices.push({message,error}),
    busy:async (_button,fn)=>{try{return await fn();}catch(error){notices.push({message:error.message,error:true});return null;}},
    api:async (path,options)=>{
      requests.push({path,...options});
      if (options.method !== 'PUT') return response;
      if (save) await save(options.body, requests.length);
      if (saveResponse) return saveResponse(options.body, requests.length);
      persisted = {...persisted,...options.body};
      if (options.body.api_key) persisted.api_key_configured = true;
      else if (options.body.clear_api_key) persisted.api_key_configured = false;
      persisted.api_key_persisted = persisted.api_key_configured;
      persisted.api_key_saved_at = persisted.api_key_configured ? '2026-11-26T18:00:00Z' : null;
      delete persisted.api_key; delete persisted.clear_api_key;
      return {...persisted};
    },
  });
  vm.runInContext(source+'\nglobalThis.subject=ModelSetup;',ctx);
  return {
    subject:ctx.subject,state,settings,fields,nodes,requests,notices,timers,form,
    input(name,value) {fields[name].value=value;ctx.subject.capture({target:fields[name]});},
    async advance() {const callbacks=[...timers.values()];timers.clear();for(const fn of callbacks)await fn();},
  };
}

test('FreeLLMAPI preset changes the form and waits for a key or explicit save',async()=>{
  const h=harness({saved:{provider:'ollama',base_url:'http://localhost:11434',model:'local-model',response_mode:'auto'}});
  await h.subject.action('use-freellmapi');
  assert.equal(h.fields.base_url.value,'http://host.docker.internal:31415/v1');
  assert.equal(h.fields.model.value,'auto');
  assert.equal(h.fields.response_mode.value,'json_object');
  assert.equal(h.fields.clear_api_key.checked,true);
  assert.equal(h.settings.provider,'ollama');
  assert.equal(h.requests.length,0);
  assert.match(h.nodes['#model-setup-note'].textContent,/previous saved key will be removed/);
});

test('native preset keeps the loopback endpoint and an unchanged saved key',async()=>{
  const h=harness({containerized:false,saved:{base_url:'http://localhost:31415/v1'}});
  await h.subject.action('use-freellmapi');
  assert.equal(h.fields.base_url.value,'http://localhost:31415/v1');
  assert.equal(h.fields.clear_api_key.checked,false);
  assert.equal(h.requests.length,0);
});

test('pasting a unified key autosaves only model fields and shows a confirmed saved state',async()=>{
  const h=harness({saved:{api_key_configured:false}});
  h.fields.creator_timezone={name:'creator_timezone',value:'not-a-timezone',form:h.form};
  h.input('api_key','  synthetic-unified-key\n');
  assert.equal(h.requests.length,0);
  assert.equal(h.subject.hasPending(),true);
  await h.advance();
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].path,'/api/settings');
  assert.equal(h.requests[0].body.api_key,'synthetic-unified-key');
  assert.equal(h.requests[0].keepalive,true);
  assert.equal(h.requests[0].body.defaults,undefined);
  assert.equal(h.requests[0].body.whisper_model,undefined);
  assert.equal(h.fields.api_key.value,'');
  assert.equal(h.state.settings.api_key_configured,true);
  assert.equal(h.state.settings.api_key_persisted,true);
  assert.equal(h.state.settings.api_key,undefined);
  assert.equal(h.nodes['#model-key-status'].textContent,'KEY SAVED');
  assert.match(h.nodes['#model-save-state'].textContent,/Saved on this computer/);
  const receipt=h.nodes['#model-key-saved-receipt'];
  assert.equal(receipt.hidden,false);assert.match(receipt.innerHTML,/Saved API key.*••••••••••••/);
  assert.match(receipt.innerHTML,/Saved and verified on this computer/);
  assert.doesNotMatch(receipt.innerHTML,/synthetic-unified-key/);
  assert.equal(h.subject.hasPending(),false);
  assert.doesNotMatch(JSON.stringify(h.notices),/synthetic-unified-key/);
});

test('navigating away immediately after paste still saves the captured key',async()=>{
  const h=harness();
  h.input('api_key','navigation-test-key');
  delete h.nodes['#settings-form'];
  await h.advance();
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].body.api_key,'navigation-test-key');
  assert.equal(h.subject.hasPending(),false);
  assert.equal(h.state.settings.api_key_configured,true);
});

test('a rerender restores the pending draft instead of erasing a pasted key',async()=>{
  const h=harness();
  h.input('api_key','pending-rerender-key');
  h.fields.api_key.value='';
  h.fields.base_url.value='replaced-by-render';
  h.subject.bind();
  assert.equal(h.fields.api_key.value,'pending-rerender-key');
  assert.equal(h.fields.base_url.value,'http://host.docker.internal:31415/v1');
  await h.advance();
  assert.equal(h.requests[0].body.api_key,'pending-rerender-key');
});

test('Test and Load models first save a freshly pasted key or changed endpoint',async()=>{
  for(const change of [{field:'base_url',value:'https://another.example/v1'},{field:'api_key',value:'typed-secret'}]){
    const h=harness();h.input(change.field,change.value);
    if(change.field==='base_url')h.input('api_key','new-destination-key');
    await h.subject.action('test-generation');
    assert.equal(h.requests[0].path,'/api/settings');
    assert.equal(h.requests[0].method,'PUT');
    assert.equal(h.requests[1].path,'/api/settings/test-generation');
    assert.equal(JSON.stringify(h.requests[1].body),'{}');
    assert.equal(h.timers.size,0);
    await h.subject.action('load-models');
    assert.equal(h.requests[2].path,'/api/settings/models');
  }
});

test('a save failure retains the key, stops provider requests, and can be retried',async()=>{
  let failing=true;
  const h=harness({save:async()=>{if(failing)throw new Error('App data folder could not be written.');}});
  h.input('api_key','retry-this-synthetic-key');
  await h.advance();
  assert.match(h.nodes['#model-save-state'].textContent,/Not saved: App data folder/);
  assert.equal(h.fields.api_key.value,'retry-this-synthetic-key');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
  assert.equal(h.nodes['#model-key-status'].textContent,'SAVE FAILED');
  await h.subject.action('test-model');
  assert.equal(h.requests.filter(r=>r.method==='POST').length,0);
  failing=false;
  await h.subject.action('test-model');
  assert.equal(h.requests.at(-1).path,'/api/settings/test');
  assert.equal(h.fields.api_key.value,'');
  assert.match(h.nodes['#model-save-state'].textContent,/Saved on this computer/);
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,false);
});

test('ordered autosaves cannot erase a newer key typed while a request is in flight',async()=>{
  const gates=[];
  const h=harness({save:()=>new Promise(resolve=>gates.push(resolve))});
  h.input('api_key','first-key');
  const first=h.subject.flush();
  await new Promise(resolve=>setImmediate(resolve));
  h.input('api_key','second-key');
  const second=h.subject.flush();
  assert.equal(h.requests.length,1);
  gates[0]();
  await first;
  assert.equal(h.fields.api_key.value,'second-key');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.requests.length,2);
  assert.equal(h.requests[0].body.api_key,'first-key');
  assert.equal(h.requests[1].body.api_key,'second-key');
  gates[1]();
  await second;
  assert.equal(h.fields.api_key.value,'');
  assert.equal(h.subject.hasPending(),false);
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,false);
});

test('clearing the visible password input does not remove a saved credential',async()=>{
  const h=harness();
  h.input('api_key','');
  await h.subject.flush();
  assert.equal(h.requests.length,0);
  assert.equal(h.state.settings.api_key_configured,true);
});

test('model discovery escapes IDs and only sends credentials through the local settings route',async()=>{
  const h=harness({response:{ok:true,message:'3 models found.',models:['auto','model" onclick="attack','<script>bad</script>','auto'],selected_model:'auto',selected_available:true}});
  await h.subject.action('load-models');
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].path,'/api/settings/models');
  assert.equal(h.requests[0].method,'POST');
  assert.equal(JSON.stringify(h.requests[0].body),'{}');
  assert.equal(h.fields.model.value,'auto');
  const markup=h.nodes['#available-models'].innerHTML;
  assert.match(markup,/&quot; onclick=&quot;/);
  assert.match(markup,/&lt;script&gt;/);
  assert.doesNotMatch(markup,/<script>|value="model" onclick=/);
  assert.equal((markup.match(/value="auto"/g)||[]).length,1);
});

test('generation uses its explicit action and displays the actual response',async()=>{
  const h=harness({response:{ok:true,message:'Validated a JSON response.',warnings:['Provider used JSON object mode.'],calls_used:1}});
  assert.equal(h.requests.length,0);
  await h.subject.action('test-generation');
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].path,'/api/settings/test-generation');
  assert.equal(JSON.stringify(h.requests[0].body),'{}');
  assert.match(h.nodes['#model-test-result'].textContent,/Validated a JSON response/);
  assert.match(h.nodes['#model-test-result'].textContent,/JSON object mode/);
});

test('failed discovery clears stale suggestions and leaves the model unchanged',async()=>{
  const h=harness({response:{ok:false,message:'Provider denied access.',models:[]}});
  h.nodes['#available-models'].innerHTML='<option value="old-provider-model"></option>';
  await h.subject.action('load-models');
  assert.equal(h.nodes['#available-models'].innerHTML,'');
  assert.equal(h.fields.model.value,'auto');
  assert.match(h.nodes['#model-test-result'].className,/error/);
  assert.equal(h.nodes['#model-test-result'].textContent,'Provider denied access.');
});


test('Save settings persists the connection even if unrelated project defaults fail',async()=>{
  const h=harness({save:async body=>{if(body.defaults)throw new Error('Invalid audience timezone.');}});
  h.input('api_key','key-kept-when-defaults-fail');
  const payload={provider:h.fields.provider.value,base_url:h.fields.base_url.value,model:'auto',response_mode:'json_object',timeout:180,api_key:h.fields.api_key.value,clear_api_key:false,defaults:{audience_timezone:'invalid'}};
  await assert.rejects(h.subject.saveAll(payload),/model connection is saved.*Other settings were not saved/);
  assert.equal(h.requests.length,2);
  assert.equal(h.requests[0].body.api_key,'key-kept-when-defaults-fail');
  assert.equal(h.requests[0].body.defaults,undefined);
  assert.equal(h.requests[1].body.api_key,undefined);
  assert.equal(h.fields.api_key.value,'');
  assert.equal(h.state.settings.api_key_configured,true);
  assert.match(h.nodes['#model-save-state'].textContent,/Saved on this computer/);
  assert.match(h.nodes['#settings-save-state'].textContent,/Other settings were not saved/);
  await h.subject.action('test-model');
  assert.equal(h.requests.at(-1).path,'/api/settings/test');
});

test('a previous destination response cannot clear the key entered for a changed destination',async()=>{
  const gates=[];
  const h=harness({save:()=>new Promise(resolve=>gates.push(resolve))});
  h.input('api_key','same-key-new-destination');
  const first=h.subject.flush();
  await new Promise(resolve=>setImmediate(resolve));
  h.input('base_url','https://new-destination.example/v1');
  gates[0]();
  await first;
  assert.equal(h.fields.api_key.value,'same-key-new-destination');
  assert.equal(h.fields.base_url.value,'https://new-destination.example/v1');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
  // A rerender must also retain the key in the newer captured draft.
  h.fields.api_key.value='';
  h.subject.bind();
  assert.equal(h.fields.api_key.value,'same-key-new-destination');
  const second=h.subject.flush();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.requests[1].body.base_url,'https://new-destination.example/v1');
  assert.equal(h.requests[1].body.api_key,'same-key-new-destination');
  gates[1]();
  await second;
  assert.equal(h.fields.api_key.value,'');
  assert.equal(h.subject.hasPending(),false);
});

test('configured without verified persistence cannot clear a pasted key or start a provider test',async()=>{
  for(const receipt of [{api_key_persisted:false},{}]){
    const h=harness({saveResponse:()=>({api_key_configured:true,...receipt})});
    h.subject.bind();
    h.input('api_key','unconfirmed-unified-key');
    assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
    await h.subject.action('test-generation');
    assert.equal(h.fields.api_key.value,'unconfirmed-unified-key');
    assert.equal(h.subject.hasPending(),true);
    assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
    assert.equal(h.nodes['#model-key-status'].textContent,'SAVE FAILED');
    assert.match(h.nodes['#model-save-state'].textContent,/did not confirm.*stored/);
    assert.equal(h.requests.filter(r=>r.method==='POST').length,0);
    assert.doesNotMatch(JSON.stringify(h.notices),/unconfirmed-unified-key/);
  }
});

test('an environment key has a distinct state until explicit Save verifies a local copy',async()=>{
  const h=harness({saved:{api_key_configured:true,api_key_persisted:false,api_key_saved_at:null}});
  h.subject.bind();
  assert.equal(h.nodes['#model-key-status'].textContent,'ENVIRONMENT KEY');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
  assert.match(h.nodes['#model-save-state'].textContent,/supplied by your environment/);
  assert.equal(h.fields.api_key.value,'');assert.equal(h.requests.length,0);
  await h.subject.action('save-model');
  assert.equal(h.requests.length,1);assert.equal(h.requests[0].method,'PUT');
  assert.equal(h.requests[0].body.api_key,'');
  assert.equal(h.state.settings.api_key_persisted,true);
  assert.equal(h.nodes['#model-key-status'].textContent,'KEY SAVED');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,false);
});

test('saved receipt uses a safe timestamp and never places mask characters into the key input',()=>{
  const h=harness();h.subject.bind();
  const markup=h.subject.keyMarkup();
  assert.match(markup,/Saved API key.*••••••••••••/);
  assert.match(h.nodes['#model-key-saved-receipt'].innerHTML,/2026/);
  const input=markup.match(/<input id="api-key"[^>]*>/)?.[0];assert.ok(input);
  assert.doesNotMatch(input,/•|\bvalue=/);
  assert.equal(h.fields.api_key.value,'');
  const malformed=harness({saved:{api_key_saved_at:'<img src=x onerror=attack()>'}});
  malformed.subject.bind();
  assert.doesNotMatch(malformed.subject.keyMarkup(),/<img|onerror|Invalid Date/);
});

test('a changed connection hides the saved key receipt until its own write finishes',async()=>{
  let release;const gate=new Promise(resolve=>{release=resolve;});
  const h=harness({save:()=>gate});h.subject.bind();
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,false);
  h.input('model','auto:alternate');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
  assert.equal(h.nodes['#model-key-status'].textContent,'UNSAVED CHANGES');
  const saving=h.subject.flush();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.nodes['#model-key-status'].textContent,'SAVING…');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
  release();await saving;
  assert.equal(h.nodes['#model-key-status'].textContent,'KEY SAVED');
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,false);
  assert.equal(h.requests[0].body.api_key,'');
});

test('an unconfirmed removal keeps the removal draft and never displays the old saved receipt',async()=>{
  const h=harness({saveResponse:()=>({api_key_configured:true,api_key_persisted:true})});
  h.fields.clear_api_key.checked=true;h.subject.capture({target:h.fields.clear_api_key});
  await h.advance();
  assert.equal(h.fields.clear_api_key.checked,true);assert.equal(h.subject.hasPending(),true);
  assert.equal(h.nodes['#model-key-saved-receipt'].hidden,true);
  assert.match(h.nodes['#model-save-state'].textContent,/did not confirm removal/);
});

test('an error that repeats a draft credential is redacted before any UI feedback',async()=>{
  const h=harness({save:async body=>{throw new Error('Synthetic write error for '+body.api_key);}});
  h.input('api_key','never-echo-this-unified-key');
  await h.subject.action('save-model');
  assert.match(h.nodes['#model-save-state'].textContent,/\[redacted\]/);
  assert.doesNotMatch(h.nodes['#model-save-state'].textContent,/never-echo-this-unified-key/);
  assert.doesNotMatch(h.nodes['#model-test-result'].textContent,/never-echo-this-unified-key/);
  assert.doesNotMatch(JSON.stringify(h.notices),/never-echo-this-unified-key/);
  assert.equal(h.fields.api_key.value,'never-echo-this-unified-key');
});
