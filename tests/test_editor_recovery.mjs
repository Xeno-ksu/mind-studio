import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const app = readFileSync(new URL('../static/app.js', import.meta.url), 'utf8');
const source = app.slice(app.indexOf('async function saveClip('), app.indexOf('async function switchAnalysisMode'));
const copy = value => JSON.parse(JSON.stringify(value));

function createEditor() {
  const initial = {id:'clip', revision:3, edit_revision:4, metadata:{hook:'Saved'}};
  const state = {job:{id:'job', clips:[initial]}, clip:initial, draft:{...initial,metadata:{hook:'First edit'}}, dirty:true, routeToken:1};
  const draftState = {request:null,generation:1};
  const traffic = [];
  let settle;
  const context = vm.createContext({
    S:state,draftState,clone:copy,clearTimeout,isEditable:()=>true,
    clipAddress:()=>'/clip',wordsForDraft:()=>({start:0,end:1}),
    editFields:clip=>({metadata:clip.metadata}),trimExcludedToRange(){},updateSaveState(){},toast(){},render(){},
    async flushDraft(){traffic.push({recoveryBase:state.clip.edit_revision,recoveryHook:state.draft.metadata.hook});},
    writeRecoveredDraft(){traffic.push({clear:true});return Promise.resolve();},
    api(_path, options){traffic.push(options.body);return new Promise(resolve=>{settle=resolve;});}
  });
  vm.runInContext(source, context);
  return {state,draftState,traffic,save:()=>context.saveClip(true),ack:()=>settle({...initial,edit_revision:5,metadata:{hook:'First edit'}})};
}

test('typing during a save survives and the recovery draft moves to the accepted revision', async () => {
  const editor=createEditor();
  const pending=editor.save();
  editor.state.draft.metadata={hook:'Newer edit'};
  editor.draftState.generation++;
  editor.ack();
  assert.equal(await pending,false);
  assert.equal(editor.state.draft.metadata.hook,'Newer edit');
  assert.equal(editor.state.dirty,true);
  assert.equal(editor.traffic[0].expected_edit_revision,4);
  assert.deepEqual(editor.traffic[1],{recoveryBase:5,recoveryHook:'Newer edit'});
});

test('repeat Save actions share an in-flight request', async () => {
  const editor=createEditor();
  const first=editor.save(), second=editor.save();
  editor.ack();
  assert.deepEqual(await Promise.all([first,second]),[true,true]);
  assert.equal(editor.traffic.filter(entry=>entry.expected_edit_revision).length,1);
});
