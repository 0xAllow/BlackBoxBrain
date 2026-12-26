/* Creative tools use the existing workspace adapter, not the drawing engine. */
(()=>{
  const workspace=window.BBBMapWorkspace;
  if(!workspace)return;
  const roles=new Map([['','Unclassified'],['hypothesis','Hypothesis'],['evidence','Evidence'],['counterexample','Counterexample']]);
  const role=card=>roles.has(card?.creativeRole)?card.creativeRole:'';
  const maps=()=>workspace.listMaps();
  const active=()=>maps().find(map=>map.id===state.active);
  const title=card=>String(card?.title||'Untitled card').slice(0,160);
  const maxStops=50, maxList=100;
  let dialog,body,status,mode,session,tour;
  const el=(tag,text,className)=>{
    const node=document.createElement(tag);
    if(text!==undefined)node.textContent=text;
    if(className)node.className=className;
    return node;
  };
  const button=(text,action)=>{
    const node=el('button',text,'tool-btn');node.type='button';
    node.addEventListener('click',action);return node;
  };
  function field(text,control){
    const wrapper=el('label',text,'property-label');wrapper.append(control);return wrapper;
  }
  function select(options,value){
    const control=el('select',undefined,'property-input');
    for(const [key,text] of options){const option=el('option',text);option.value=key;control.append(option);}
    control.value=value;return control;
  }
  function list(){
    const node=el('ol');node.style.maxHeight='26vh';node.style.overflow='auto';return node;
  }
  function current(map){
    return dialog?.open&&session===map&&state.active===map.id&&active()?.canvas===map.canvas;
  }
  async function persist(message){
    try{
      await workspace.persist();
      if(dialog?.open)status.textContent=message;
    }catch{
      if(dialog?.open)status.textContent='Not saved. Your changes are still in this session.';
      return false;
    }
    return true;
  }
  function byId(canvas){return new Map(canvas.nodes.map(card=>[card.id,card]));}
  function detective(canvas,filter){
    const cards=byId(canvas),supported=new Set();
    if(filter==='unsupported'){
      for(const {from,to} of canvas.edges){
        const a=role(cards.get(from)),b=role(cards.get(to));
        if(a==='hypothesis'&&b==='evidence')supported.add(from);
        if(b==='hypothesis'&&a==='evidence')supported.add(to);
      }
    }
    return canvas.nodes.filter(card=>filter==='all'||(filter==='unsupported'
      ?role(card)==='hypothesis'&&!supported.has(card.id):role(card)===filter));
  }
  function openDetective(map){
    const canvas=map.canvas;
    const selected=byId(canvas).get(state.selectedNode)??canvas.nodes[0];
    const filter=select([['all','All cards'],['unsupported','Hypotheses without evidence'],...roles],'all');
    const findings=list(),count=el('p');count.setAttribute('role','status');
    function refresh(){
      const cards=detective(canvas,filter.value);
      count.textContent=cards.length+' matching cards'+(cards.length>maxList?' (first 100 shown)':'')+'.';
      findings.replaceChildren(...cards.slice(0,maxList).map(card=>{
        const row=el('li');row.append(button(title(card)+' ('+roles.get(role(card))+')',()=>{
          if(current(map)){dialog.close();workspace.openCard(map.id,card.id);}
        }));return row;
      }));
    }
    filter.addEventListener('change',refresh);refresh();
    body.append(el('p','Classify a card. Link a hypothesis directly to an Evidence card in either direction to show support. A Counterexample does not count as support.'));
    if(selected){
      const chosen=select(roles,role(selected));
      body.append(field(title(selected)+' role',chosen),button('Save role',()=>{
        if(!current(map)||byId(canvas).get(selected.id)!==selected||!roles.has(chosen.value)||role(selected)===chosen.value)return;
        canvasSnapshot();
        if(chosen.value)selected.creativeRole=chosen.value;
        else delete selected.creativeRole;
        refresh();void persist('Card role saved.');
      }));
    }
    body.append(field('Show in findings',filter),count,findings);
  }
  function tourIds(canvas){
    if(!Array.isArray(canvas.creativeTour))return [];
    const cards=byId(canvas);
    return [...new Set(canvas.creativeTour.slice(0,maxStops))].filter(id=>cards.has(id));
  }
  function showTour(map){
    const canvas=map.canvas, cards=byId(canvas), stops=tourIds(canvas);
    const available=canvas.nodes.filter(card=>!stops.includes(card.id));
    const choose=select(available.map(card=>[card.id,title(card)]),available.some(card=>card.id===state.selectedNode)?state.selectedNode:available[0]?.id);
    const add=button('Add stop',()=>{
      const next=choose.value;
      if(current(map)&&cards.has(next)&&!stops.includes(next)&&stops.length<maxStops)update([...stops,next]);
    });
    add.disabled=!available.length||stops.length>=maxStops;
    const order=list();
    function update(ids){
      if(!current(map))return;
      canvas.creativeTour=ids;draw();void persist('Tour order saved.');
    }
    for(const [i,id] of stops.entries()){
      const row=el('li',title(cards.get(id))+' ');
      const up=button('Move up',()=>{const reordered=[...stops];[reordered[i-1],reordered[i]]=[reordered[i],reordered[i-1]];update(reordered);});
      up.disabled=i===0;up.setAttribute('aria-label','Move '+title(cards.get(id))+' up');
      row.append(up,button('Remove',()=>update(stops.filter(stop=>stop!==id))));order.append(row);
    }
    const start=button('Start tour',()=>{
      if(!current(map)||!stops.length)return;
      tour={mapId:map.id,stops,index:0};dialog.close();goToStop(0);
    });
    start.disabled=!stops.length;
    body.append(el('p','Pick the cards to present, in order (up to 50). The tour only changes the view.'),field('Card to add',choose),add,order,start);
  }
  function goToStop(index){
    if(!tour)return;
    const selected=tour,step=Math.sign(index-selected.index)||1;
    for(let next=index;next>=0&&next<selected.stops.length;next+=step){
      const map=active(),card=map?.canvas.nodes.find(item=>item.id===selected.stops[next]);
      if(map?.id!==selected.mapId)break;
      if(!card)continue;
      selected.index=next;
      if(!workspace.openCard(map.id,card.id))break;
      const viewport=document.querySelector('#canvas-viewport'),previous=map.canvas.zoom;
      if(viewport&&previous>0&&[viewport.clientWidth,viewport.clientHeight,card.w,card.h].every(n=>Number.isFinite(n)&&n>0)){
        const target=Math.max(.35,Math.min(1.65,(viewport.clientWidth-48)/card.w,(viewport.clientHeight-100)/card.h));
        zoom(target/previous);
      }
      document.querySelector('[data-creative-tour-step]')?.focus();
      return;
    }
    tour=null;
    document.querySelector('[data-creative-tour-controls]')?.remove();
    document.querySelector('[data-map-creative]')?.focus();
  }
  function draw(){
    const map=session;
    body.replaceChildren();status.textContent='';
    if(!map||!current(map))return;
    if(mode.value==='detective')openDetective(map);
    else showTour(map);
  }
  function open(){
    session=active();if(!session)return;
    if(!dialog){
      dialog=el('dialog',undefined,'settings-dialog');
      const heading=el('h2','Creative map tools');heading.id='map-creative-heading';
      dialog.setAttribute('aria-labelledby',heading.id);
      const header=el('header');header.append(heading,button('Close',()=>dialog.close()));
      const section=el('section');section.style.padding='14px 20px';
      mode=select([['detective','Detective'],['tour','Guided tour']],'detective');
      mode.addEventListener('change',draw);
      body=el('div');status=el('p');status.setAttribute('role','status');
      section.append(field('Mode',mode),body,status);dialog.append(header,section);document.body.append(dialog);
      dialog.addEventListener('close',()=>{if(!dialog.open){session=null;body.replaceChildren();status.textContent='';}});
    }
    if(!dialog.open)dialog.showModal();
    draw();
  }
  const before=renderCanvas;
  renderCanvas=function(){
    before.apply(this,arguments);
    const bar=document.querySelector('.canvas-toolbar');
    if(!bar||!active())return;
    const trigger=button('Creative tools',open);trigger.dataset.mapCreative='';bar.prepend(trigger);
    if(tour?.mapId!==state.active){tour=null;return;}
    const selected=tour;
    if(!selected)return;
    const viewport=document.querySelector('#canvas-viewport');
    if(!viewport)return;
    const controls=el('nav');controls.dataset.creativeTourControls='';
    controls.setAttribute('aria-label','Guided tour navigation');
    Object.assign(controls.style,{position:'absolute',top:'8px',left:'8px',zIndex:'3',background:'var(--panel)',border:'1px solid var(--border)',borderRadius:'6px',padding:'4px',cursor:'default'});
    controls.addEventListener('pointerdown',event=>event.stopPropagation());
    const previous=button('Previous',()=>goToStop(selected.index-1));previous.disabled=selected.index===0;
    const next=button('Next',()=>goToStop(selected.index+1));next.disabled=selected.index===selected.stops.length-1;
    const step=el('span',' '+(selected.index+1)+' / '+selected.stops.length+' ');
    step.dataset.creativeTourStep='';step.tabIndex=-1;step.setAttribute('aria-live','polite');
    controls.append(previous,step,next,button('End tour',()=>{tour=null;controls.remove();trigger.focus();}));
    viewport.append(controls);
  };
  // Navigation away ends a tour even when the next view does not render a canvas.
  const beforeRender=render;
  render=function(){
    if(tour&&tour.mapId!==state.active)tour=null;
    beforeRender.apply(this,arguments);
  };
  document.addEventListener('bbb-map-workspace-locked',()=>{
    tour=null;session=null;if(dialog?.open)dialog.close();
    body?.replaceChildren();if(status)status.textContent='';
    document.querySelector('[data-creative-tour-controls]')?.remove();
  });
})();
