/* Recoverable notes and cards in the authenticated, encrypted workspace. */
(()=>{
  const ws=window.BBBMapWorkspace;
  if(!ws)return;
  const max=500;
  const listTrash=()=>state.workspaceTrash||[];
  const legacy=()=>ws.getRootCanvas()?.mapTrash||[];
  const rows=set=>{state.workspaceTrash=set;};
  const incident=(edge,id)=>edge.from===id||edge.to===id;
  const sameEdge=(a,b)=>a.from===b.from&&a.to===b.to;
  const addEdge=(list,edge)=>{if(!list.some(old=>sameEdge(old,edge)))list.push(edge);};
  const loaded=()=>Boolean(ws.getRootCanvas());
  const byMap=id=>ws.listMaps().find(map=>map.id===id)?.canvas;
  const cardExists=row=>(byMap(row.mapId)||legacy().find(item=>item.entry.id===row.mapId)?.entry.mapCanvas)
    ?.nodes.some(node=>node.id===row.entry.id);
  const el=(tag,content)=>{const item=document.createElement(tag);item.textContent=content;return item;};
  const button=(label,fn)=>{const item=el('button',label);item.type='button';item.className='tool-btn';item.addEventListener('click',fn);return item;};
  let dialog,list,status,operation=null,pdfs=[],pdfRequest=0;
  let undoBox,undoMessage,undoControl,undoTimer,undoTicket;
  let lastShown=0,moveOrder=0,moveEpoch=0;
  const undoDuration=15000;
  const kindLabel={folder:'Folder',note:'Note',card:'Card',submap:'Sub-map',pdf:'Saved PDF'};
  const undoLive=el('span','');undoLive.className='bbb-trash-undo-live';
  undoLive.setAttribute('role','status');undoLive.setAttribute('aria-atomic','true');
  document.body.append(undoLive);

  // The archived entry's identity survives UI refreshes (including merging other
  // archived card edges). Deleting a restored item creates a different entry.
  function findRow(row){
    if(row.kind==='pdf')return row;
    if(row.kind==='submap')return legacy().some(item=>item.entry===row.entry)?row:null;
    return listTrash().find(item=>item.kind===row.kind&&item.entry===row.entry&&
      item.mapId===row.mapId&&(item.kind!=='card'||!cardExists(item)));
  }
  function trackMove(row,commit){
    const root=ws.getRootCanvas(),order=++moveOrder,epoch=moveEpoch;
    void Promise.resolve(commit).then(result=>{
      if(epoch!==moveEpoch||!root||ws.getRootCanvas()!==root||order<=lastShown||!findRow(row))return;
      if(row.kind==='pdf'){
        // Older backends cannot protect exact quick Undo from a concurrent PDF change.
        if(!Number.isSafeInteger(result?.archive_revision)||result.archive_revision<1)return;
        row={...row,archiveRevision:result.archive_revision};
      }
      lastShown=order;
      showUndo({row,root,expires:Date.now()+undoDuration});
    }).catch(()=>{}); // The workspace save state already reports failed commits.
  }
  function clearUndo(){
    clearTimeout(undoTimer);undoTicket=undefined;undoLive.textContent='';
    if(undoBox){undoBox.hidden=true;undoControl.disabled=false;}
  }
  function showUndo(ticket){
    clearUndo();
    if(!undoBox){
      undoBox=el('div','');undoBox.id='bbb-trash-undo';undoBox.className='bbb-trash-undo';
      undoMessage=el('span','');
      undoControl=button('Undo',undo);undoControl.setAttribute('aria-label','Undo move to Trash');
      undoBox.append(undoMessage,undoControl);document.body.append(undoBox);
    }
    undoTicket=ticket;undoControl.hidden=false;undoBox.hidden=false;
    undoLive.textContent=undoMessage.textContent=kindLabel[ticket.row.kind]+' moved to Trash. Undo available for 15 seconds.';
    undoTimer=setTimeout(()=>{if(undoTicket===ticket)clearUndo();},undoDuration);
  }
  async function undo(){
    const ticket=undoTicket;
    if(!ticket||operation||ticket.root!==ws.getRootCanvas())return;
    if(Date.now()>=ticket.expires){clearUndo();return;}
    clearTimeout(undoTimer);undoControl.disabled=true;
    const outcome=await applyAction(ticket.row,false,{allow:()=>undoTicket===ticket&&Date.now()<ticket.expires});
    if(undoTicket!==ticket||ticket.root!==ws.getRootCanvas())return;
    if(outcome.changed&&dialog?.open)refresh();
    undoLive.textContent=undoMessage.textContent=outcome.message||'Undo is no longer available. Check Trash.';
    undoTimer=setTimeout(()=>{if(!undoTicket)clearUndo();},6500);
  }
  window.BBBTrashUndo={trackMove};
  const baseRemove=removeNote;
  removeNote=function(id){
    const entry=note(id);
    if(!loaded()||entry?.kind!=='note')return baseRemove(id);
    if(listTrash().length>=max)return window.alert('Trash is full. Nothing was deleted.');
    if(!window.confirm('Move "'+entry.title+'" to Trash?'))return;
    const archived={kind:'note',entry,deletedAt:Date.now()};
    rows([...listTrash(),archived]);
    notes.splice(notes.indexOf(entry),1);
    state.tabs=state.tabs.filter(tab=>tab!==id);
    pruneHistory(id);
    if(state.active===id)navigate(state.tabs.at(-1)||ws.mainMap()?.id||notes[0]?.id);
    else render();
    trackMove(archived,ws.persist());
  };
  function pruneHistory(id){
    const retained=state.history.slice(0,state.historyIndex+1).filter(item=>item!==id);
    state.history=state.history.filter(item=>item!==id);
    state.historyIndex=retained.length-1;
  }
  const baseDelete=deleteNode;
  deleteNode=function(){
    if(!loaded())return baseDelete();
    const mapId=state.active,canvas=byMap(mapId),entry=canvas?.nodes.find(node=>node.id===state.selectedNode);
    if(!entry||canvas!==state.canvas)return;
    const matches=row=>row.kind==='card'&&row.mapId===mapId&&row.entry.id===entry.id;
    const previous=listTrash().find(matches);
    if(!previous&&listTrash().length>=max)return window.alert('Trash is full. Nothing was deleted.');
    const edges=structuredClone(canvas.edges.filter(edge=>incident(edge,entry.id)));
    // Keep references to another still-deleted endpoint when an Undo is followed by Delete.
    const active=new Set(canvas.nodes.map(node=>node.id));
    if(previous)for(const edge of previous.edges){
      if(!active.has(edge.from)||!active.has(edge.to))addEdge(edges,edge);
    }
    const tourIndex=canvas.creativeTour?.indexOf(entry.id)??-1;
    const archived={kind:'card',entry:structuredClone(entry),mapId,edges,deletedAt:Date.now(),tourIndex};
    rows([...listTrash().filter(row=>!matches(row)),archived]);
    if(state.connectFrom===entry.id)state.connectFrom=null;
    baseDelete();
    if(tourIndex!==-1)canvas.creativeTour=canvas.creativeTour.filter(id=>id!==entry.id);
    // Refresh all map controls, including tour and inspector.
    render();
    trackMove(archived,ws.persist());
  };
  function restore(row){
    if(row.kind==='folder'){
      if(!BBBPlus.restoreFolder(row.entry))return false;
    }else if(row.kind==='note'){
      if(note(row.entry.id)||notes.length>=10000)return false;
      const folder=folders.includes(row.entry.folder)?row.entry.folder:ws.mainMap().folder;
      notes.push({...row.entry,folder});
      state.collapsed?.delete(folder);
    }else{
      const canvas=byMap(row.mapId);
      if(!canvas||cardExists(row)||canvas.nodes.length>=10000)return false;
      const ids=new Set(canvas.nodes.map(node=>node.id));ids.add(row.entry.id);
      const nextEdges=[...canvas.edges];
      for(const edge of row.edges)if(ids.has(edge.from)&&ids.has(edge.to))addEdge(nextEdges,edge);
      if(nextEdges.length>30000)return false;
      if(canvas===state.canvas)canvasSnapshot();
      canvas.nodes.push(row.entry);canvas.edges=nextEdges;
      if(row.tourIndex>=0){
        const tour=canvas.creativeTour||[];
        if(tour.length<50&&!tour.includes(row.entry.id)){
          tour.splice(row.tourIndex,0,row.entry.id);canvas.creativeTour=tour;
        }
      }
      // Preserve dangling links in the other archived endpoint, so restore order does not matter.
      rows(listTrash().map(item=>{
        if(item===row||item.kind!=='card'||item.mapId!==row.mapId)return item;
        const edges=[...item.edges];
        for(const edge of row.edges){
          if(incident(edge,item.entry.id)&&(!ids.has(edge.from)||!ids.has(edge.to)))addEdge(edges,edge);
        }
        return {...item,edges};
      }));
    }
    rows(listTrash().filter(item=>item!==row));
    render();
    return true;
  }
  function purge(row){
    if(row.kind==='folder'){
      rows(listTrash().filter(item=>item!==row));
      for(const child of row.entry.notes)if(state.organization?.notes)delete state.organization.notes[child.id];
    }else if(row.kind==='submap'){
      const id=row.entry.id,root=ws.getRootCanvas();
      root.mapTrash=legacy().filter(item=>item.entry.id!==id);
      rows(listTrash().filter(item=>item.kind!=='card'||item.mapId!==id));
      ws.forgetMap(id);
      ws.forgetTrashHistory(id);
    }else if(row.kind==='card'){
      rows(listTrash().filter(item=>item!==row).map(item=>item.kind==='card'&&item.mapId===row.mapId?
        {...item,edges:item.edges.filter(edge=>!incident(edge,row.entry.id))}:item));
      ws.forgetTrashHistory(row.mapId,row.entry.id);
    }else{
      rows(listTrash().filter(item=>item!==row));
      if(state.organization?.notes)delete state.organization.notes[row.entry.id];
    }
    render();
  }
  function refresh(){
    list.replaceChildren();
    const all=[...listTrash().filter(row=>row.kind!=='card'||!cardExists(row)),
      ...legacy().map(row=>({...row,kind:'submap'})),...pdfs].sort((a,b)=>b.deletedAt-a.deletedAt);
    if(!all.length){list.append(el('p','Trash is empty.'));return;}
    const entries=document.createElement('ul');
    for(const row of all){
      const label=row.entry.title||(row.kind==='card'?'Untitled card':'Untitled');
      const line=el('li','');
      line.append(el('span',label+' ('+({folder:'Folder',card:'Card',note:'Note',submap:'Sub-map',pdf:'Saved PDF'}[row.kind])+') '+new Date(row.deletedAt).toLocaleDateString()+' '));
      const blocked=row.kind==='card'&&!byMap(row.mapId);
      {
        const control=button('Restore',()=>act(row,false));
        control.disabled=blocked;control.setAttribute('aria-label','Restore '+label);
        if(blocked)control.title='Restore the parent sub-map first.';
        line.append(control);
      }
      const remove=button('Delete permanently',()=>act(row,true));
      remove.setAttribute('aria-label','Delete permanently: '+label);
      line.append(remove);entries.append(line);
    }
    list.append(entries);
  }
  async function applyAction(row,permanent,{allow=()=>true}={}){
    const root=ws.getRootCanvas();
    if(operation||!root||!allow())return {};
    const run=operation={};let checkpoint;
    try{
      let cleaned;
      if(row.kind==='pdf'){
        const result=await window.BBBPDFTrash.change(row.entry.id,permanent?'purge':'restore',row.archiveRevision);
        if(operation!==run||ws.getRootCanvas()!==root)return {};
        cleaned=result.journal_cleaned;
        ++pdfRequest;pdfs=pdfs.filter(item=>item.entry.id!==row.entry.id);
        if(dialog?.open)void loadPDFs();
      }else{
        // Flush existing saves first; discard stale or expired Undo requests.
        await ws.persist();
        if(operation!==run||ws.getRootCanvas()!==root||!allow())return {};
        const current=findRow(row);
        if(!current)return {message:'This item is no longer in Trash.'};
        checkpoint=window.BBBBackend.checkpoint();
        if(permanent){
          purge(current);
          cleaned=await ws.persistTrashPurge();
        }else if(row.kind==='submap'){
          if(!await ws.restoreArchivedMap(row.entry.id))return {message:'Could not restore this sub-map.'};
        }else{
          if(!restore(current))return {message:'Restore the parent map first, or make space in the workspace.'};
          await ws.persist();
        }
      }
      if(operation!==run||ws.getRootCanvas()!==root)return {};
      return {changed:true,message:permanent?(cleaned?'Deleted from this workspace.':'Deleted from this workspace; SQLite journal cleanup was not confirmed.'):'Restored.'};
    }catch(error){
      if(checkpoint&&operation===run){await checkpoint();if(dialog?.open)refresh();}
      return {message:row.kind==='pdf'?'Could not change saved PDF: '+error.message:
        'Not saved: '+error.message+' Do not reload before resolving the save error.'};
    }finally{if(operation===run)operation=null;}
  }
  async function act(row,permanent){
    if(operation||!loaded())return;
    if(permanent&&!window.confirm('Permanently remove this item from this workspace and its applicable map history? Backups and copies outside the workspace are not affected.'))return;
    const root=ws.getRootCanvas();
    status.textContent='Saving...';
    const result=await applyAction(row,permanent);
    if(ws.getRootCanvas()!==root)return;
    if(result.changed&&undoTicket&&(row.entry===undoTicket.row.entry||
      row.kind==='pdf'&&undoTicket.row.kind==='pdf'&&row.entry.id===undoTicket.row.entry.id))clearUndo();
    if(dialog?.open){if(result.changed)refresh();status.textContent=result.message||'';}
  }
  async function loadPDFs(){
    if(!window.BBBPDFTrash)return;
    const request=++pdfRequest;
    try{
      const items=await window.BBBPDFTrash.list();
      if(request!==pdfRequest||!dialog.open)return;
      pdfs=items.map(item=>({kind:'pdf',entry:{id:item.id,title:item.name},deletedAt:item.deletedAt}));
      refresh();
    }catch(error){if(request===pdfRequest&&dialog.open)status.textContent='Saved PDF Trash unavailable: '+error.message;}
  }
  function show(){
    if(!loaded())return;
    if(!dialog){
      dialog=document.createElement('dialog');dialog.id='bbb-workspace-trash';dialog.className='settings-dialog';
      const heading=el('h2','Trash');heading.id='bbb-workspace-trash-title';dialog.setAttribute('aria-labelledby',heading.id);
      const header=document.createElement('header');header.append(heading,button('Close',()=>dialog.close()));
      const content=document.createElement('section');content.style.cssText='padding:16px 20px;max-height:70vh;overflow:auto';
      list=document.createElement('div');status=el('p','');status.setAttribute('role','status');
      content.append(el('p','Deleted items stay encrypted in this workspace until you restore or permanently delete them. Existing backups and exports are not changed.'),list,status);
      dialog.append(header,content);document.body.append(dialog);
      dialog.addEventListener('close',()=>{++pdfRequest;pdfs=[];list.replaceChildren();status.textContent='';});
    }
    if(!dialog.open){refresh();dialog.showModal();void loadPDFs();}
  }
  const shortcut=document.getElementById?.('workspace-trash-open');
  shortcut?.addEventListener('click',show);
  const sidebar=renderSidebar;
  renderSidebar=function(){
    sidebar();
    if(shortcut)shortcut.hidden=!loaded();
    if(loaded()&&state.view==='files'){
      const heading=document.querySelector('#sidebar-view .section-title > span:last-child');
      if(heading){
        const control=button('Trash',show);control.title='Restore deleted notes and cards';
        heading.prepend(control);
      }
    }
  };
  const mapToolbar=renderCanvas;
  renderCanvas=function(){
    mapToolbar();
    if(loaded())document.querySelector('.canvas-toolbar')?.prepend(button('Trash',show));
  };
  document.addEventListener('bbb-map-workspace-locked',()=>{
    ++moveEpoch;operation=null;clearUndo();
    if(shortcut)shortcut.hidden=true;
    if(dialog?.open)dialog.close();
    list?.replaceChildren();
  });
})();
