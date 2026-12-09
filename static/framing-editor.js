'use strict';

(function init(factory) {
  const editor = factory();
  if (typeof module === 'object' && module.exports) module.exports = editor;
  else globalThis.MindCutFraming = editor;
})(function createFramingEditor() {
  const full = {x:0, y:0, width:1, height:1};
  const defaults = {
    camera_crop:{x:.04,y:.06,width:.30,height:.30},
    gameplay_crop:{x:.26,y:.05,width:.49,height:.90},
  };
  const labels = {camera_crop:'Camera', gameplay_crop:'Gameplay', crop:'Fill crop'};
  const stamp = seconds => {
    const total=Math.floor(Math.max(0, Number(seconds)||0));
    const hours=Math.floor(total/3600), minutes=Math.floor(total/60)%60;
    return (hours?hours+':'+String(minutes).padStart(2,'0'):minutes)+':'+String(total%60).padStart(2,'0');
  };
  const clamp = (value, min=0, max=1) => Math.min(max, Math.max(min, value));
  const escape = value => String(value??'').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));

  function coverRegion(region, sourceWidth, sourceHeight, width, height, x=.5, y=.5) {
    const targetRatio = width / height * sourceHeight / sourceWidth;
    const w = Math.min(region.width, region.height * targetRatio);
    const h = Math.min(region.height, region.width / targetRatio);
    return {x:region.x + (region.width-w)*x, y:region.y + (region.height-h)*y, width:w, height:h};
  }

  function moveRegion(region, dx, dy, resize=false) {
    if (resize) return {...region,
      width:clamp(region.width+dx,.03,1-region.x),
      height:clamp(region.height+dy,.03,1-region.y)};
    return {...region, x:clamp(region.x+dx,0,1-region.width), y:clamp(region.y+dy,0,1-region.height)};
  }

  function frameSize(landscape) {
    return landscape ? {width:640,height:360} : {width:360,height:640};
  }

  function panels(settings, width, height) {
    const portrait = height > width;
    const axis = portrait ? height : width;
    const size = 2 * Math.round(axis * (settings.camera_share ?? .36) / 2);
    return [
      {key:'camera_crop',x:0,y:0,width:portrait?width:size,height:portrait?size:height},
      {key:'gameplay_crop',x:portrait?0:size,y:portrait?size:0,width:portrait?width:axis-size,height:portrait?axis-size:height},
    ];
  }

  function timelineWindow(duration, range) {
    const length = Math.max(0, duration);
    if (!range) return {start:0, end:length};
    const padding = Math.max(2, (range.end - range.start) * .15);
    return {start:clamp(range.start - padding, 0, length), end:clamp(range.end + padding, 0, length)};
  }

  function markup({source, preview, thumbnail, sourceRatio, waveform, editable, stale}) {
    const lock=editable?'':'disabled';
    const cropBoxes=Object.entries(labels).map(([key,label]) => `
      <div class="framing-box" data-frame-box="${key}" hidden>
        <button type="button" class="framing-box-move" data-frame-move="${key}" aria-label="Move ${label.toLowerCase()} crop" ${lock}><span>${label}</span></button>
        ${key==='crop'?'':`<button type="button" class="framing-box-resize" data-frame-resize="${key}" aria-label="Resize ${label.toLowerCase()} crop" ${lock}></button>`}
      </div>`).join('');
    const bars=(waveform||[]).map(value => `<i style="--amplitude:${Math.round(clamp(Number(value)||0,.04,1)*100)}%"></i>`).join('');
    const media = `<section class="framing-workbench" aria-label="Clip framing monitors">
      <div class="framing-source panel">
        <header class="framing-panel-head"><h2>Source</h2><div class="framing-region-tabs" data-frame-regions hidden>
          <button type="button" data-frame-focus="camera_crop" aria-pressed="true">Camera</button>
          <button type="button" data-frame-focus="gameplay_crop" aria-pressed="false">Gameplay</button>
        </div></header>
        <div class="framing-source-stage">${source?`<div class="framing-media" style="--source-ratio:${Number(sourceRatio)||16/9}">
          <video data-frame-source src="${escape(source)}" playsinline preload="metadata" aria-label="Original source video"></video>
          ${cropBoxes}
        </div>`:'<p>Source media is unavailable.</p>'}<p class="framing-media-error" data-frame-error role="status" hidden></p></div>
        <div class="framing-transport">
          <button type="button" class="btn small" data-frame-play ${source?'':'disabled'}>Play</button>
          <button type="button" class="btn small ghost" data-frame-play-range ${source?'':'disabled'}>Play selection</button>
          <button type="button" class="btn small ghost" data-frame-mute ${source?'':'disabled'}>Mute</button>
          <output data-frame-source-time class="framing-source-time" aria-live="off">0:00</output>
        </div>
      </div>
      <div class="framing-output panel">
        <header class="framing-panel-head"><h2>Output</h2><span data-frame-output-size></span></header>
        <div class="framing-output-controls">
          <label><span>Aspect ratio</span><select data-frame-setting="output_aspect" ${lock}><option value="portrait">9:16</option><option value="landscape">16:9</option></select></label>
          <label><span>Layout</span><select data-frame-setting="framing" ${lock}><option value="crop" title="Fill frame">Fill</option><option value="fit" title="Fit the whole picture">Fit</option><option value="split" title="Camera and gameplay">Split</option><option value="blur" title="Blurred backdrop">Blur</option><option value="speaker" title="Speaker-aware crop">Speaker</option></select></label>
        </div>
        <div class="framing-output-stage" data-frame-output>
          <canvas data-frame-canvas width="360" height="640" aria-label="Live composition from the source playhead"></canvas>
          ${preview?`<video data-frame-rendered controls playsinline preload="none" src="${escape(preview)}" ${thumbnail?`poster="${escape(thumbnail)}"`:''} aria-label="Rendered clip preview" hidden></video>`:''}
        </div>
        <div class="framing-preview-controls">
          <button type="button" data-frame-preview="live" aria-pressed="true">Live framing</button>
          <button type="button" data-frame-preview="rendered" aria-pressed="false" ${preview?'':'disabled'}>${stale?'Saved preview':'Rendered preview'}</button>
        </div>
        <label class="ws-guide-label"><input type="checkbox" data-frame-safe-guides checked> Show safe zone in live framing</label>
        <p class="framing-output-note" data-frame-note></p>
        <label class="framing-share" data-frame-share hidden><span>Camera size <output data-frame-share-value></output></span><input type="range" min="20" max="55" step="1" data-frame-setting="camera_share" ${lock}></label>
        <button type="button" class="btn small ghost framing-reset" data-frame-reset hidden ${lock}>Reset crops</button>
      </div>
    </section>`;
    const timeline = `<section class="panel framing-timeline ws-editor-timeline" aria-label="Source timeline">
      <header class="ws-section-head">
        <div><h2>Source timeline</h2><output class="ws-range-readout" data-frame-selection></output></div>
        <div class="ws-segment" aria-label="Timeline zoom">
          <button type="button" data-frame-zoom="source" aria-pressed="true">Full source</button>
          <button type="button" data-frame-zoom="clip" aria-pressed="false">Clip range</button>
        </div>
      </header>
      <div class="ws-timeline-lanes">
        <div class="framing-ruler" data-frame-ruler aria-hidden="true"></div>
        <span class="ws-lane-label">Audio</span>
        <div class="framing-track" data-frame-track role="group" tabindex="0" aria-label="Source seeker. Space plays or pauses. Arrow keys seek one second. Shift and an arrow seek five seconds.">
          <div class="ws-wave-window" aria-hidden="true"><div class="framing-wave" data-frame-wave>${bars}</div></div>
          ${bars ? '' : '<small class="ws-wave-empty">Waveform unavailable</small>'}
          <div class="framing-selection" data-frame-range></div>
          <div class="framing-playhead" data-frame-playhead></div>
          <button type="button" class="framing-trim framing-trim-in" data-frame-trim="start" role="slider" aria-label="First word" ${lock}></button>
          <button type="button" class="framing-trim framing-trim-out" data-frame-trim="end" role="slider" aria-label="Last word" ${lock}></button>
        </div>
        <span class="ws-lane-label" data-frame-label="captions">Speech</span>
        <div class="ws-timeline-markers" data-frame-captions aria-label="Transcript cues"></div>
        <span class="ws-lane-label" data-frame-label="clips">Clips</span>
        <div class="ws-timeline-markers" data-frame-clips aria-label="Clip ranges"></div>
      </div>
    </section>`;
    return {media, timeline};
  }

  let mounted = null, playback = null;

  function unmount() {
    if (!mounted) return;
    playback=mounted.source ? {key:mounted.key,time:mounted.source.currentTime,...mounted.timelineState()} : null;
    mounted.source?.pause();
    mounted.stop();
    mounted=null;
  }

  function mount(root, options) {
    if (!root || mounted?.root === root) return;
    unmount();
    const find = selector => root.querySelector(selector);
    const all = selector => [...root.querySelectorAll(selector)];
    const video = find('[data-frame-source]');
    const rendered = find('[data-frame-rendered]');
    const canvas = find('[data-frame-canvas]');
    const ctx = canvas.getContext('2d');
    const track = find('[data-frame-track]');
    const guideControl = find('[data-frame-safe-guides]');
    const captions = find('[data-frame-captions]');
    const clips = find('[data-frame-clips]');
    const wave = find('[data-frame-wave]');
    const media = video?.parentElement;
    const previous = playback?.key === options.key ? playback : null;
    const initialSeek = previous?.time ?? options.range().start;
    let active='camera_crop', drag=null, limit=null, raf=0, preview='live', mediaFailed=false;
    let width=options.sourceWidth || 1920, height=options.sourceHeight || 1080;
    let zoom = previous?.zoom || 'source', clipWindow = null, lastLanes = '';
    guideControl.checked = previous?.guides ?? true;
    const settings = options.settings;
    const sourceDuration = () => options.duration || video?.duration || 0;
    const update = patch => { options.change(patch); refresh(); };
    const windowBounds = () => clipWindow || timelineWindow(sourceDuration());
    const windowSpan = bounds => Math.max(.01, bounds.end - bounds.start);
    const position = (time, bounds) => clamp((time - bounds.start) / windowSpan(bounds)) * 100;

    function seek(time) {
      if (video && video.readyState) video.currentTime=clamp(time,0,sourceDuration());
    }
    function blit(region, rect, fill=true) {
      const r=fill?coverRegion(region,width,height,rect.width,rect.height,rect.anchorX,rect.anchorY):region;
      const sw=r.width*width, sh=r.height*height;
      const scale=fill?0:Math.min(rect.width/sw, rect.height/sh);
      const dw=fill?rect.width:sw*scale, dh=fill?rect.height:sh*scale;
      ctx.drawImage(video,r.x*width,r.y*height,sw,sh,rect.x+(rect.width-dw)/2,rect.y+(rect.height-dh)/2,dw,dh);
    }
    function draw() {
      if (!ctx) return;
      ctx.fillStyle='#0b0d0b';
      ctx.fillRect(0,0,canvas.width,canvas.height);
      if (!video || video.readyState<2 || preview!=='live') return;
      const s=settings(), rect={x:0,y:0,width:canvas.width,height:canvas.height,anchorX:s.crop_x??.5,anchorY:s.crop_y??.5};
      if (s.framing==='split') {
        for (const panel of panels(s,rect.width,rect.height)) blit(s[panel.key]||defaults[panel.key],panel);
      } else if (s.framing==='blur') {
        ctx.filter='blur(12px)';
        blit(full,rect);
        ctx.filter='none';
        blit(full,rect,false);
      } else {
        blit(full,rect,s.framing!=='fit');
      }
      if (guideControl.checked) {
        const safeBottom = clamp((s.safe_bottom || 260) / 1920, .05, .3);
        ctx.save();
        ctx.setLineDash([5, 4]);
        ctx.strokeStyle = '#ffffffe0';
        ctx.strokeRect(rect.width * .08, rect.height * .06, rect.width * .84, rect.height * (.94 - safeBottom));
        ctx.restore();
      }
    }
    function movePlayhead() {
      const seconds=video?.currentTime || 0, duration=sourceDuration()||1, bounds=windowBounds();
      const clock=find('[data-frame-source-time]'), display=`${stamp(seconds)} / ${stamp(duration)}`;
      if (clock.textContent!==display) clock.textContent=display;
      const playhead=find('[data-frame-playhead]');
      playhead.hidden=seconds<bounds.start || seconds>bounds.end;
      playhead.style.left=`${position(seconds,bounds)}%`;
      options.onTime?.(seconds);
    }
    function loop() {
      draw();
      movePlayhead();
      if (video && !video.paused) {
        if (limit!==null && video.currentTime>=limit) {
          video.pause();
          limit=null;
        } else raf=requestAnimationFrame(loop);
      }
    }
    function focusBox(key) {
      active=key;
      all('[data-frame-focus]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.frameFocus===active)));
      all('[data-frame-box]').forEach(box=>box.classList.toggle('front',box.dataset.frameBox===active));
    }
    function refresh() {
      const s=settings(), aspect=s.output_aspect||'portrait', dims=frameSize(aspect==='landscape');
      if (canvas.width!==dims.width || canvas.height!==dims.height) {
        canvas.width=dims.width;
        canvas.height=dims.height;
      }
      find('[data-frame-output]').classList.toggle('landscape',aspect==='landscape');
      find('[data-frame-output-size]').textContent=aspect==='landscape'?'1920 × 1080':'1080 × 1920';
      find('[data-frame-note]').textContent=mediaFailed?'Use the rendered preview for this source.':
        s.framing==='speaker'?'Render a preview to check speaker framing and captions.':'';
      const split=s.framing==='split';
      find('[data-frame-regions]').hidden=!split||!video;
      find('[data-frame-share]').hidden=!split;
      find('[data-frame-reset]').hidden=!split&&s.framing!=='crop';
      all('[data-frame-setting]').forEach(input=>{
        const key=input.dataset.frameSetting;
        input.value=key==='camera_share'?Math.round((s.camera_share??.36)*100):s[key]||(key==='output_aspect'?'portrait':'blur');
      });
      find('[data-frame-share-value]').textContent=`${Math.round((s.camera_share??.36)*100)}%`;
      all('[data-frame-box]').forEach(box=>{
        const key=box.dataset.frameBox;
        box.hidden=key==='crop'?s.framing!=='crop':!split;
        const r=key==='crop'?coverRegion(full,width,height,dims.width,dims.height,s.crop_x,s.crop_y):s[key]||defaults[key];
        for (const [attr,value] of Object.entries({left:r.x,top:r.y,width:r.width,height:r.height})) box.style[attr]=`${value*100}%`;
      });
      focusBox(active);
      const range=options.range(), duration=sourceDuration()||1;
      if (zoom==='clip' && (!clipWindow || (!drag && (range.start<clipWindow.start || range.end>clipWindow.end)))) {
        clipWindow=timelineWindow(duration,range);
      }
      const bounds=windowBounds();
      const first=position(range.start,bounds), last=position(range.end,bounds);
      find('[data-frame-range]').style.left=`${first}%`;
      find('[data-frame-range]').style.width=`${Math.max(0,last-first)}%`;
      find('[data-frame-selection]').textContent=`${stamp(range.start)}–${stamp(range.end)} · ${stamp(range.end-range.start)} selected`;
      refreshLanes(bounds, duration, range);
      all('[data-frame-trim]').forEach(handle=>{
        const start=handle.dataset.frameTrim==='start', time=start?range.start:range.end;
        handle.hidden=time<bounds.start || time>bounds.end;
        handle.style.left=`${start?first:last}%`;
        handle.setAttribute('aria-valuemin',String(start?0:range.start));
        handle.setAttribute('aria-valuemax',String(start?range.end:duration));
        handle.setAttribute('aria-valuenow',String(time));
        handle.setAttribute('aria-valuetext',stamp(time));
      });
      movePlayhead();
      draw();
    }
    function refreshLanes(bounds, duration, range) {
      const key=[bounds.start,bounds.end,duration,range.start,range.end].join('/');
      if (key===lastLanes) return;
      lastLanes=key;
      const span=windowSpan(bounds);
      wave.style.width=`${duration/span*100}%`;
      wave.style.left=`${-bounds.start/span*100}%`;
      const ticks=Array.from({length:5},(_,index)=> {
        const tick=document.createElement('span');
        tick.textContent=stamp(bounds.start+span*index/4);
        return tick;
      });
      find('[data-frame-ruler]').replaceChildren(...ticks);
      const clipRanges=(options.clips || []).map(item=>item.selected?{...item,...range}:item);
      for (const [lane, name, items] of [[captions,'captions',options.cues?.() || []],[clips,'clips',clipRanges]]) {
        const visible=items.filter(item=>item.end>bounds.start && item.start<bounds.end);
        lane.hidden=!visible.length;
        find(`[data-frame-label="${name}"]`).hidden=lane.hidden;
        const rowEnds=[];
        lane.replaceChildren(...visible.sort((a,b)=>a.start-b.start).map(item=>{
          const marker=document.createElement('button');
          const from=position(item.start,bounds), to=position(item.end,bounds);
          const openRow=rowEnds.findIndex(end=>end<=item.start);
          const row=openRow<0?rowEnds.length:openRow;
          rowEnds[row]=item.end;
          marker.type='button';
          marker.disabled=!video;
          marker.dataset.selected=String(Boolean(item.selected));
          marker.style.setProperty('--at',`${from}%`);
          marker.style.setProperty('--width',`${to-from}%`);
          marker.style.setProperty('--row',String(row));
          marker.title=`${stamp(item.start)} · ${item.label}`;
          marker.setAttribute('aria-label',`Seek to ${stamp(item.start)} — ${item.label}`);
          marker.textContent=item.label;
          marker.onclick=()=>{switchPreview('live');seek(item.start);};
          return marker;
        }));
        lane.style.setProperty('--rows',String(rowEnds.length));
      }
    }
    function dragCrop(key, dx, dy, resize, start) {
      if (key==='crop') {
        const dims=frameSize(settings().output_aspect==='landscape');
        const region=coverRegion(full,width,height,dims.width,dims.height);
        const x=start.crop_x??.5, y=start.crop_y??.5;
        update({crop_x:region.width<.9999?clamp(x+dx/(1-region.width)):x,
                crop_y:region.height<.9999?clamp(y+dy/(1-region.height)):y});
      } else update({[key]:moveRegion(start[key]||defaults[key],dx,dy,resize)});
    }
    function moveOnTrack(event, kind) {
      const bounds=track.getBoundingClientRect();
      const view=windowBounds();
      const time=view.start+clamp((event.clientX-bounds.left)/bounds.width)*windowSpan(view);
      if (kind==='seek') {
        if (preview==='rendered') switchPreview('live');
        seek(time);
      }
      else {
        options.trim(kind,time);
        refresh();
      }
    }
    root.addEventListener('pointerdown',event=>{
      if (event.button!==0) return;
      const control=event.target.closest('[data-frame-move],[data-frame-resize],[data-frame-trim]');
      if (control?.disabled) return;
      if (control?.dataset.frameMove || control?.dataset.frameResize) {
        const key=control.dataset.frameMove || control.dataset.frameResize;
        drag={control,key,resize:!!control.dataset.frameResize,x:event.clientX,y:event.clientY,initial:settings()};
        focusBox(key);
      } else if (event.target.closest('[data-frame-track]')) {
        drag={control:track,kind:control?.dataset.frameTrim||'seek'};
        moveOnTrack(event,drag.kind);
      } else return;
      drag.control.setPointerCapture(event.pointerId);
      event.preventDefault();
      control?.focus({preventScroll:true});
    });
    root.addEventListener('pointermove',event=>{
      if (!drag) return;
      if (drag.kind) moveOnTrack(event,drag.kind);
      else {
        const bounds=media.getBoundingClientRect();
        dragCrop(drag.key,(event.clientX-drag.x)/bounds.width,(event.clientY-drag.y)/bounds.height,drag.resize,drag.initial);
      }
    });
    function finishDrag() {
      if (drag?.kind && drag.kind!=='seek') options.onTrimEnd?.();
      drag=null;
    }
    root.addEventListener('pointerup',finishDrag);
    root.addEventListener('pointercancel',finishDrag);
    root.addEventListener('lostpointercapture',finishDrag);
    root.addEventListener('keydown',event=>{
      if (event.target===track && event.key===' ') {
        event.preventDefault();
        find('[data-frame-play]').click();
        return;
      }
      const step=event.shiftKey?5:1;
      const dx=event.key==='ArrowLeft'?-step:event.key==='ArrowRight'?step:0;
      const dy=event.key==='ArrowUp'?-step:event.key==='ArrowDown'?step:0;
      if (!dx&&!dy) return;
      const key=event.target.dataset.frameMove||event.target.dataset.frameResize;
      if (key) dragCrop(key,dx*.008,dy*.008,!!event.target.dataset.frameResize,settings());
      else if (event.target.dataset.frameTrim) {
        const edge=event.target.dataset.frameTrim;
        options.trim(edge,options.range()[edge]+(dx||-dy));
        options.onTrimEnd?.();
        refresh();
      } else if (event.target===track) {
        if (preview==='rendered') switchPreview('live');
        const view=windowBounds();
        seek(clamp((video?.currentTime||0)+(dx||-dy),view.start,view.end));
      }
      else return;
      event.preventDefault();
    });
    root.addEventListener('input',event=>{
      const key=event.target.dataset.frameSetting;
      if (key==='camera_share') update({[key]:Number(event.target.value)/100});
    });
    root.addEventListener('change',event=>{
      const key=event.target.dataset.frameSetting;
      if (key && key!=='camera_share') update({[key]:event.target.value});
    });
    function switchPreview(mode) {
      if (mode==='rendered'&&!rendered) return;
      preview=mode;
      if (mode==='rendered') video?.pause(); else rendered?.pause();
      canvas.hidden=mode==='rendered';
      if (rendered) rendered.hidden=mode!=='rendered';
      all('[data-frame-preview]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.framePreview===mode)));
      draw();
    }
    all('[data-frame-preview]').forEach(button=>button.onclick=()=>switchPreview(button.dataset.framePreview));
    const zoomButtons=all('[data-frame-zoom]');
    const syncZoomButtons=()=>zoomButtons.forEach(button=>button.setAttribute('aria-pressed',String(zoom===button.dataset.frameZoom)));
    zoomButtons.forEach(button=>{
      button.onclick=()=>{
        zoom=button.dataset.frameZoom;
        clipWindow=null;
        syncZoomButtons();
        refresh();
      };
    });
    syncZoomButtons();
    guideControl.onchange=draw;
    all('[data-frame-focus]').forEach(button=>button.onclick=()=>focusBox(button.dataset.frameFocus));
    find('[data-frame-reset]').onclick=()=>update({crop_x:.5,crop_y:.5,camera_share:.36,...defaults});
    if (video) {
      const play=find('[data-frame-play]');
      const ready=()=>{
        width=video.videoWidth||width;
        height=video.videoHeight||height;
        media.style.setProperty('--source-ratio',String(width/height));
        seek(initialSeek);
        refresh();
      };
      video.addEventListener('loadedmetadata',ready);
      video.addEventListener('loadeddata',draw);
      video.addEventListener('seeked',()=>{draw();movePlayhead();});
      video.addEventListener('play',()=>{play.textContent='Pause';cancelAnimationFrame(raf);loop();});
      video.addEventListener('pause',()=>{play.textContent='Play';cancelAnimationFrame(raf);});
      video.addEventListener('error',()=>{
        mediaFailed=true;
        const error=find('[data-frame-error]');
        error.textContent='Source playback is unavailable for this file. Use the rendered preview to review the clip.';
        error.hidden=false;
        if (rendered) switchPreview('rendered');
        refresh();
      });
      play.onclick=()=>{if (video.paused) {switchPreview('live');limit=null;video.play().catch(()=>options.onError?.('Could not play the source.'));} else video.pause();};
      find('[data-frame-play-range]').onclick=()=>{
        const {start,end}=options.range();
        switchPreview('live');
        seek(start);
        limit=end;
        video.play().catch(()=>options.onError?.('Could not play the source.'));
      };
      find('[data-frame-mute]').onclick=event=>{video.muted=!video.muted;event.currentTarget.textContent=video.muted?'Unmute':'Mute';};
      if (video.readyState) ready();
    } else if (rendered) switchPreview('rendered');
    const seekSource=time=>{
      switchPreview('live');
      const bounds=windowBounds();
      if(time<bounds.start || time>bounds.end){
        zoom='source';
        clipWindow=null;
        syncZoomButtons();
        refresh();
      }
      seek(time);
    };
    mounted={root,key:options.key,source:video,refresh,seekSource,
      timelineState:()=>({zoom,guides:guideControl.checked}),stop:()=>cancelAnimationFrame(raf)};
    refresh();
  }

  return {markup,mount,unmount,refresh:()=>mounted?.refresh(),seek:time=>mounted?.seekSource(time),
    coverRegion,moveRegion,panels,timelineWindow};
});
