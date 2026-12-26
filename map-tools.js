/* Bind each export control to the map that created it. */
(()=>{
  const original=renderCanvas;
  renderCanvas=function(){
    original();
    const toolbar=document.querySelector('.canvas-toolbar'),current=note(state.active);
    if(!toolbar||current?.kind!=='canvas')return;
    const sub=Boolean(current.mapParent);
    const formats=sub?['json','svg','png','pdf']:['json','md','svg','png','pdf'];
    const label=document.createElement('label'),select=document.createElement('select');
    label.className='export-control';label.textContent='Export ';
    select.id='map-export';select.className='toolbar-select';
    select.setAttribute('aria-label',sub?'Export sub-map':'Export Idea Map');
    select.add(new Option('Choose format',''));
    for(const format of formats)select.add(new Option(format.toUpperCase(),format));
    label.append(select);toolbar.append(label);
    select.addEventListener('change',async()=>{
      const format=select.value;
      if(!formats.includes(format)||select.disabled)return;
      const root=window.BBBMapWorkspace.getRootCanvas();
      if(!root)return;
      const query=new URLSearchParams({theme:document.documentElement.dataset.theme||'dark'});
      if(sub)query.set('submap',current.id);
      select.disabled=true;
      try{
        await window.BBBBackend.persist();
        if(root!==window.BBBMapWorkspace.getRootCanvas())return;
        const blob=await window.BBBBackend.download('/api/idea-map/export/'+format+'?'+query);
        if(root!==window.BBBMapWorkspace.getRootCanvas())return;
        const link=document.createElement('a'),url=URL.createObjectURL(blob);
        link.href=url;link.download=(sub?'BlackBoxBrain-SubMap.':'BlackBoxBrain-IdeaMap.')+format;
        link.click();setTimeout(()=>URL.revokeObjectURL(url),10000);
      }catch(error){
        if(root===window.BBBMapWorkspace.getRootCanvas())alert('Export failed: '+error.message);
      }finally{select.disabled=false;select.value='';}
    });
  };
})();
/* Extra properties are optional; old maps retain their original rendering. */
(()=>{
 const $=s=>document.querySelector(s),selected=()=>state.canvas.nodes.find(n=>n.id===state.selectedNode);
 const originalNodes=renderNodes;renderNodes=function(){originalNodes();for(const n of state.canvas.nodes){const el=document.querySelector(`[data-node="${CSS.escape(n.id)}"]`),s=n.style;if(!el||!s)continue;for(const [key,css] of [['fill','--node-bg'],['border','--node-border'],['text','--node-text']])if(s[key])el.style.setProperty(css,s[key]);if(n.type==='text'){if(s.fill)el.style.setProperty('background-color',s.fill,'important');if(s.border)el.style.setProperty('border-color',s.border,'important');if(s.text)el.style.setProperty('color',s.text,'important');}if(s.border_width!==undefined)el.style.borderWidth=s.border_width+'px';const body=el.querySelector('.card-body');if(body){if(s.font_size)body.style.fontSize=s.font_size+'px';body.style.fontWeight=s.bold?'700':'400';body.style.fontStyle=s.italic?'italic':'normal';}}};
 const originalRight=renderRight;renderRight=function(){originalRight();if(note(state.active)?.kind!=='canvas')return;const n=selected();if(!n)return;const s=n.style||{},p=palettes[n.color]||palettes.violet,host=$('#right-content .right-body');if(!host)return;
  host.insertAdjacentHTML('beforeend',`<section class="right-section shape-properties"><h4>Shape & text</h4>${n.type!=='image'?`<label class="property-label">Shape<select class="property-input" data-node-property="type">${['card','ellipse','sticky','text'].map(type=>`<option value="${type}" ${n.type===type?'selected':''}>${{card:'Card',ellipse:'Ellipse',sticky:'Sticky note',text:'Text'}[type]}</option>`).join('')}</select></label>`:''}${[['fill','Fill color',s.fill||p.bg],['border','Border color',s.border||p.border],['text','Text color',s.text||p.text]].map(([key,label,value])=>`<label class="property-label">${label}<input type="color" class="property-input" data-node-style="${key}" value="${esc(value)}"></label>`).join('')}${[['border_width','Border thickness',s.border_width??1,0,12],['font_size','Font size',s.font_size??13,8,72]].map(([key,label,value,min,max])=>`<label class="property-label">${label}<input class="property-input" type="number" data-node-style="${key}" value="${value}" min="${min}" max="${max}"></label>`).join('')}${[['w','Width',n.w,110],['h','Height',n.h,65]].map(([key,label,value,min])=>`<label class="property-label">${label}<input class="property-input" type="number" data-node-property="${key}" value="${value}" min="${min}" max="2000"></label>`).join('')}<label class="property-label"><input type="checkbox" data-node-style="bold" ${s.bold?'checked':''}> Bold text</label><label class="property-label"><input type="checkbox" data-node-style="italic" ${s.italic?'checked':''}> Italic text</label><p class="right-hint">Double-click a shape to edit its text directly. Press Escape to finish.</p></section>`);
 };
 document.addEventListener('change',e=>{const target=e.target,n=selected();if(!n||!target.matches('[data-node-style],[data-node-property]'))return;const key=target.dataset.nodeStyle||target.dataset.nodeProperty;let value=target.type==='checkbox'?target.checked:target.type==='number'?Number(target.value):target.value;if(target.type==='number'&&(!Number.isFinite(value)||value<Number(target.min)||value>Number(target.max))){alert('Enter a value within the displayed range.');target.value=target.dataset.nodeStyle?n.style?.[key]??'':n[key];return;}canvasSnapshot();if(target.dataset.nodeStyle){n.style??={};n.style[key]=value;}else n[key]=value;renderNodes();renderRight();void window.BBBBackend.persist().catch(()=>{});});
 let editing=null,snapshotTaken=false;
 document.addEventListener('dblclick',e=>{const card=e.target.closest('[data-node]');if(!card||e.target.closest('.resize-handle'))return;const n=state.canvas.nodes.find(n=>n.id===card.dataset.node);if(!n||n.type==='image')return;e.stopImmediatePropagation();state.selectedNode=n.id;const body=card.querySelector('.card-body');body.contentEditable='true';body.setAttribute('role','textbox');body.setAttribute('aria-label','Shape text');body.focus();editing=n.id;snapshotTaken=false;},{capture:true});
 document.addEventListener('pointerdown',e=>{if(e.target.closest('.card-body[contenteditable=true]'))e.stopImmediatePropagation();},{capture:true});
 document.addEventListener('input',e=>{if(!e.target.matches('.card-body[contenteditable=true]'))return;const n=state.canvas.nodes.find(n=>n.id===editing);if(!n)return;if(!snapshotTaken){canvasSnapshot();snapshotTaken=true;}n.body=e.target.innerText;},{capture:true});
 document.addEventListener('focusout',e=>{if(!e.target.matches('.card-body[contenteditable=true]'))return;e.target.contentEditable='false';editing=null;renderRight();void window.BBBBackend.persist().catch(()=>{});});
 document.addEventListener('keydown',e=>{if(!e.target.closest('.card-body[contenteditable=true]'))return;e.stopImmediatePropagation();if(e.key==='Escape'){e.preventDefault();e.target.blur();}},{capture:true});
})();
