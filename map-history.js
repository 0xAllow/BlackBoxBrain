/* Preview and restore one encrypted map version, without touching other records. */
(()=>{
  const workspace=window.BBBMapWorkspace;if(!workspace)return;
  const make=(tag,label)=>{const el=document.createElement(tag);if(label!==undefined)el.textContent=label;return el;};
  const action=(label,run)=>{const el=make('button',label);el.type='button';el.className='tool-btn';el.addEventListener('click',run);return el;};
  let dialog,body,mapId;
  function reset(){mapId=null;body?.replaceChildren();}
  function open(id){
    if(!workspace.listMaps().some(map=>map.id===id))return;
    if(!dialog){
      dialog=make('dialog');dialog.id='bbb-map-history';dialog.className='settings-dialog';
      dialog.setAttribute('aria-labelledby','bbb-map-history-title');
      const header=make('header'),h=make('h2','Map history');h.id='bbb-map-history-title';
      header.append(h,action('Close',()=>{dialog.close();reset();}));
      body=make('section');body.style.padding='16px 20px';body.style.maxHeight='60vh';body.style.overflow='auto';
      dialog.append(header,body);document.body.append(dialog);
      dialog.addEventListener('close',()=>{if(!dialog.open)reset();});
    }
    mapId=id;
    if(!dialog.open)dialog.showModal();
    list();
  }
  function list(){
    if(!mapId)return;
    const versions=workspace.versions(mapId).reverse();
    body.replaceChildren(make('p','Earlier saved card and connection layouts for this map. Camera position is not restored.'));
    if(!versions.length){body.append(make('p','No previous versions yet. Make and save a change to this map first.'));return;}
    const entries=make('ul');
    for(const version of versions){
      const label=new Date(version.savedAt).toLocaleString()+' / '+version.canvas.nodes.length+' cards / '+version.canvas.edges.length+' connections';
      const row=make('li');row.append(action(label,()=>preview(version)));entries.append(row);
    }
    body.append(entries);entries.querySelector('button')?.focus();
  }
  function preview(version){
    const id=mapId;
    const back=action('Back to versions',list);
    const heading=make('h3','Version from '+new Date(version.savedAt).toLocaleString());
    const report=make('p','');report.setAttribute('role','status');
    const cards=make('ol');
    const titles=new Map();
    for(const card of version.canvas.nodes)titles.set(card.id,(card.title||'Untitled card').slice(0,200));
    for(const card of version.canvas.nodes.slice(0,50)){
      const row=make('li',titles.get(card.id));
      if(card.type!=='image'&&card.body)row.append(make('p',card.body.slice(0,240)));
      cards.append(row);
    }
    const edges=make('ul');
    for(const edge of version.canvas.edges.slice(0,50))
      edges.append(make('li',titles.get(edge.from)+' → '+titles.get(edge.to)));
    const restore=action('Restore this version',async()=>{
      if(mapId!==id||!window.confirm('Replace this map’s cards and connections with the previewed version? Other maps and notes stay unchanged.'))return;
      restore.disabled=true;back.disabled=true;report.textContent='Saving…';
      try{
        const result=await workspace.restoreVersion(id,version,JSON.stringify(version.canvas));
        if(mapId!==id||!dialog.open||!body.contains(report))return;
        if(!result){report.textContent='This version is no longer available. Open the history again.';return;}
        report.textContent='Version restored and saved.';
      }catch(error){if(body.contains(report))report.textContent='The restore could not be saved: '+error.message;}
      finally{restore.disabled=false;back.disabled=false;}
    });
    body.replaceChildren(back,heading,
      make('p',version.canvas.nodes.length+' cards and '+version.canvas.edges.length+' connections. Preview shows up to 50 of each; restore uses the full version.'),
      restore,report,cards,edges);
    back.focus();
  }
  document.addEventListener('bbb-map-workspace-locked',()=>{if(dialog?.open)dialog.close();reset();});
  const original=renderCanvas;
  renderCanvas=function(){
    original.apply(this,arguments);
    const toolbar=document.querySelector('.canvas-toolbar'),id=state.active;
    if(!toolbar||!workspace.listMaps().some(map=>map.id===id))return;
    const button=action('History',()=>open(id));button.title='Preview or restore an earlier saved map version';button.classList.add('canvas-title');
    toolbar.prepend(button);
  };
})();
