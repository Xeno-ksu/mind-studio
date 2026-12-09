import assert from 'node:assert/strict';
import test from 'node:test';
import framing from '../static/framing-editor.js';

test('cropping an HD source fills the output without changing the selected anchor', () => {
  const crop=framing.coverRegion({x:0,y:0,width:1,height:1},1920,1080,360,640,1,0);
  assert.equal(crop.height,1);
  assert.equal(crop.x+crop.width,1);
  assert.equal(crop.width*1920/1080,360/640);
});

test('movement and resize are clamped to source bounds', () => {
  const region={x:.04,y:.07,width:.3,height:.26};
  const moved=framing.moveRegion(region,2,-2);
  assert.equal(moved.x,.7);
  assert.equal(moved.y,0);
  const resized=framing.moveRegion(region,-1,2,true);
  assert.equal(resized.width,.03);
  assert.ok(Math.abs(resized.y+resized.height-1)<1e-8);
});

test('split panes fill every pixel in portrait and landscape', () => {
  for(const [w,h] of [[360,640],[640,360]]){
    const [a,b]=framing.panels({camera_share:.36},w,h);
    assert.equal(a.width*a.height+b.width*b.height,w*h);
    assert.equal(w<h?b.y:b.x,w<h?a.height:a.width);
    assert.equal(a.width%2+a.height%2+b.width%2+b.height%2,0);
  }
});

test('timeline zoom includes context and remains inside the source at both ends', () => {
  assert.deepEqual(framing.timelineWindow(120), {start:0,end:120});
  assert.deepEqual(framing.timelineWindow(120, {start:20,end:40}), {start:17,end:43});
  assert.deepEqual(framing.timelineWindow(120, {start:0,end:8}), {start:0,end:10});
  assert.deepEqual(framing.timelineWindow(120, {start:114,end:120}), {start:112,end:120});
});
