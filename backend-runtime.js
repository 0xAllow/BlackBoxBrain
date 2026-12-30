/* Live backend adapter for the local workspace. */
(() => {
  const api=window.BBBBackend,app=document.querySelector('#app'),login=document.querySelector('#login-preview'),dialog=document.querySelector('#settings-dialog');
  const $=selector=>document.querySelector(selector);
  const seed={notes:[{id:"canvas",folder:"Notes",title:"Idea Map",kind:"canvas",favorite:true}],folders:["Notes"],ideaMap:{nodes:[],edges:[],zoom:1,panX:0,panY:0}};
  let initialized=false,authenticated=false,revision=0,saved='',saving=null,timer,idleSeconds=300,deadline=0,lastActivity=0,lastPing=0,generation=0,capabilities={};
  // The drawing engine still sees one canvas. Only this adapter switches its backing record.
  const blankCanvas=()=>({nodes:[],edges:[],zoom:1,panX:0,panY:0});
  let rootCanvas=state.canvas, activeMap=null;
  const mapHistory=new Map();let committedMaps=new Map(),mapVersions=[],purgePending=false,purgeCleaned=false;
  const mainMap=()=>notes.find(n=>n.id==='canvas'&&n.kind==='canvas'&&!n.mapParent)??notes.find(n=>n.kind==='canvas'&&!n.mapParent);
  const isSubmap=n=>n?.kind==='canvas'&&Boolean(n.mapParent)&&Array.isArray(n.mapCanvas?.nodes)&&Array.isArray(n.mapCanvas?.edges);
  function activateMap(){
    const n=note(state.active),next=isSubmap(n)?n.id:null;
    const canvas=next?n.mapCanvas:rootCanvas;
    if(activeMap===next&&state.canvas===canvas)return;
    mapHistory.set(activeMap,{undo:state.undo,redo:state.redo});
    activeMap=next;state.canvas=canvas;
    const history=mapHistory.get(next);
    state.undo=history?.undo??[];state.redo=history?.redo??[];
    state.selectedNode=null;state.connectFrom=null;state.connectMode=false;
  }
  let lastOpenNote=null;
  function resumePoint(){
    if(notes.some(entry=>entry.id===state.active))lastOpenNote=state.active;
    if(!notes.some(entry=>entry.id===lastOpenNote))lastOpenNote=null;
    return lastOpenNote;
  }
  const view=()=>({notes,folders,ideaMap:rootCanvas,
    ...(resumePoint()?{resume:lastOpenNote}:{}),
    ...(state.organization?{organization:state.organization}:{}),
    ...(state.workbench?{workbench:state.workbench}:{}),
    ...(state.markdownAssets?{markdownAssets:state.markdownAssets}:{}),
    ...(mapVersions.length?{mapVersions}:{}),
    ...(state.workspaceTrash?.length?{workspaceTrash:state.workspaceTrash}:{})});
  const snapshot=()=>structuredClone(view());
  function status(text,error=false){$('#status-right').textContent=text;$('#status-right').style.color=error?'var(--search-red)':'';}
  async function saveLoop(epoch){
    while(authenticated&&epoch===generation){
      const purge=purgePending;
      const current=view(),initial=JSON.stringify(current);
      if(initial===saved&&!purge)return;
      const data=structuredClone(current);
      const history=window.BBBMapVersions?.prepare(data,committedMaps,mapVersions,Date.now());
      if(history?.versions.length)data.mapVersions=history.versions;
      else delete data.mapVersions;
      const json=history&&(history.versions.length!==mapVersions.length||history.versions.some((v,i)=>v!==mapVersions[i]))?JSON.stringify(data):initial;if(json===saved&&!purge)return;
      const put=()=>api.request('/api/workspace',{method:'PUT',data:{revision,data,...(purge?{purge:true}:{})}});
      let result;
      try{result=await put();}catch(err){
        if(epoch!==generation||err.status)throw err;
        await new Promise(resolve=>setTimeout(resolve,350));
        if(epoch!==generation)return;
        const remote=await api.request('/api/workspace');
        if(epoch!==generation)return;
        if(remote.revision===revision)result=await put();
        else if(JSON.stringify(remote.data)===json)result=remote;
        else throw Error('Workspace changed. Save a recovery copy before reloading.');
      }
      if(epoch!==generation)return;
      if(purge){purgePending=false;purgeCleaned=result.journal_cleaned===true;}
      if(history){committedMaps=history.current;mapVersions=history.versions;}
      revision=result.revision;saved=json;window.BBBPlus?.saved(json);status('Saved / encrypted SQLite');
    }
  }
  async function flush(){
    clearTimeout(timer);
    if(saving)return saving;
    if(!authenticated)return;
    const owner=generation;
    saving=saveLoop(owner).catch(async error=>{
      if(owner!==generation)throw error;
      const kept=await window.BBBPlus?.protect(saved);
      if(owner===generation)status('Not saved: '+error.message+(kept?' • Recovery in this tab':' • Latest edits may not be recoverable'),true);
      throw error;
    });
    try{await saving;}finally{if(owner===generation)saving=null;}
  }
  api.persist=flush;
  api.checkNoteImport=(html)=>{
    const data=view(),now=Date.now();
    data.notes=notes.map(n=>{
      if(n.id!==state.active)return n;
      const next={...n,html,modified:now};
      if(n.html&&n.html.length<=150000&&now-(n.history?.[0]?.at||0)>60000)
        next.history=[{at:now,html:n.html},...(n.history||[])].slice(0,5);
      return next;
    });
    checkCapacity(data,'Import');
  };
  api.checkRecovery=copies=>{
    if(notes.length+copies.length>10000)throw Error('Too many notes. Select fewer versions or free space.');
    checkCapacity({...view(),notes:[...notes,...copies],resume:copies.at(-1).id},'Recovery');
  };
  function checkCapacity(data,action){
    // Match the UTF-8 request encoding and leave room for map history.
    const bytes=new TextEncoder().encode(JSON.stringify({revision,data})).length;
    if(bytes>30*1024*1024)throw Error(action+' would exceed the 30 MiB workspace budget. Nothing was added. Free space or select less content.');
  };
  api.checkpoint=()=>{
    const epoch=generation,previous=snapshot(),base=revision;
    return async()=>{
      if(epoch!==generation||!authenticated)return;
      purgePending=false;clearTimeout(timer);
      let current;
      try{current=await api.request('/api/workspace');}catch{}
      if(epoch!==generation||!authenticated)return;
      const data=current?.data||previous;
      revision=current?.revision??base;
      notes.splice(0,notes.length,...data.notes);folders=data.folders;
      rootCanvas=state.canvas=data.ideaMap;activeMap=null;
      for(const name of ['organization','markdownAssets','workbench'])state[name]=data[name];
      state.workspaceTrash=data.workspaceTrash||[];
      mapVersions=data.mapVersions||[];committedMaps=window.BBBMapVersions?.readMaps(data)??new Map();
      state.undo=[];state.redo=[];mapHistory.clear();state.tabs=state.tabs.filter(id=>note(id));
      if(!note(state.active))state.active=mainMap().id;
      saved=JSON.stringify(snapshot());render();
    };
  };
  api.importMarkdown=async payload=>{
    const epoch=generation;
    await flush();
    if(!authenticated||epoch!==generation)throw Error('Unlock the workspace before importing.');
    const result=await api.request('/api/markdown-library/import',{method:'POST',data:{...payload,revision}});
    if(!authenticated||epoch!==generation)throw Error('The session changed during import.');
    revision=result.revision;
    notes.push(...result.notes);
    folders.push(...result.folders);
    state.markdownAssets=[...(state.markdownAssets||[]),...result.assets];
    saved=JSON.stringify(snapshot());
    render();
    status('Markdown library saved / encrypted SQLite');
    return {notes:result.notes.length,attachments:result.assets.length};
  };
  api.markdownAssetName=id=>state.markdownAssets?.find(asset=>asset.id===id)?.path.split('/').pop();
  window.BBBMapWorkspace={
    mainMap:()=>authenticated?mainMap():null,
    getRootCanvas:()=>authenticated?rootCanvas:null,
    listMaps:()=>{
      if(!authenticated)return [];
      const main=mainMap();if(!main)return [];
      return [{id:main.id,title:main.title,canvas:rootCanvas},
        ...notes.filter(n=>isSubmap(n)&&n.mapParent===main.id).map(n=>({id:n.id,title:n.title,canvas:n.mapCanvas}))];
    },
    openCard(mapId,nodeId){
      const map=this.listMaps().find(item=>item.id===mapId);
      const card=map?.canvas.nodes.find(item=>item.id===nodeId);
      if(!card)return false;
      navigate(mapId);
      const viewport=document.querySelector('#canvas-viewport'),zoom=state.canvas.zoom;
      if(viewport&&zoom>0&&[viewport.clientWidth,viewport.clientHeight,card.x,card.y,card.w,card.h].every(Number.isFinite)){
        state.canvas.panX=Math.round(viewport.clientWidth/2-(card.x+card.w/2)*zoom);
        state.canvas.panY=Math.round(viewport.clientHeight/2-(card.y+card.h/2)*zoom);
        syncStage();
      }
      state.selectedNode=card.id;renderNodes();renderRight();
      return true;
    },
    savedSubmap(id){
      if(!authenticated||!saved)return null;
      return JSON.parse(saved).notes.find(n=>n.id===id&&n.mapCanvas);
    },
    async saveDraftMap(id,title,nodes,edges){
      const epoch=generation;
      const entry=this.createSubmap(title,nodes,edges,id);
      try{
        await flush();
        if(generation!==epoch||!authenticated)return false;
      }catch(error){
        // No navigation or independent autosave of an unconfirmed map.
        const index=notes.indexOf(entry);
        if(index!==-1)notes.splice(index,1);
        throw error;
      }
      state.collapsed.delete(entry.folder);navigate(id);return true;
    },
    createSubmap(title,nodes=[],edges=[],draftId=null){
      const main=mainMap();
      if(!authenticated||!main)throw Error('Unlock the workspace first.');
      if(!title||title.length>1000||notes.length>=10000)throw Error('The sub-map name or workspace is too large.');
      const id=draftId||uid();
      if(note(id))throw Error('This map already exists. Reopen recovery drafts.');
      const entry={id,title,folder:main.folder,kind:'canvas',favorite:false,mapParent:main.id,mapCanvas:{...blankCanvas(),nodes,edges}};
      if(nodes.length)checkCapacity({...view(),notes:[...notes,entry]},'Sub-map');
      notes.push(entry);
      if(draftId)return entry;
      state.collapsed.delete(main.folder);navigate(id);
    },
    versions(id){return authenticated?mapVersions.filter(item=>item.mapId===id).map(item=>structuredClone(item)):[];},
    async restoreVersion(mapId,version,expectedCanvas){
      if(!authenticated||state.active!==mapId)return false;
      const epoch=generation;
      await flush();
      const map=this.listMaps().find(item=>item.id===mapId);
      if(!authenticated||epoch!==generation||state.active!==mapId||!map||map.canvas!==state.canvas)return false;
      const match=mapVersions.find(item=>item.mapId===mapId&&item.savedAt===version.savedAt&&
        JSON.stringify(item.canvas)===expectedCanvas);
      if(!match)return false;
      if(JSON.stringify(window.BBBMapVersions.content(map.canvas))===expectedCanvas)return true;
      canvasSnapshot();
      const {nodes,edges,creativeTour}=structuredClone(match.canvas);
      map.canvas.nodes=nodes;map.canvas.edges=edges;
      if(creativeTour)map.canvas.creativeTour=creativeTour;else delete map.canvas.creativeTour;
      state.selectedNode=null;state.connectFrom=null;state.connectMode=false;
      render();
      await flush();
      return generation===epoch&&authenticated;
    },
    forgetTrashHistory(mapId,cardId){
      // Scrub before the next autosave: a previous committed version must not reintroduce the card.
      const scrub=canvas=>{
        canvas.nodes=canvas.nodes.filter(node=>node.id!==cardId);
        canvas.edges=canvas.edges.filter(edge=>edge.from!==cardId&&edge.to!==cardId);
        if(canvas.creativeTour){
          canvas.creativeTour=canvas.creativeTour.filter(id=>id!==cardId);
          if(!canvas.creativeTour.length)delete canvas.creativeTour;
        }
        return canvas;
      };
      if(cardId===undefined){mapVersions=mapVersions.filter(item=>item.mapId!==mapId);committedMaps.delete(mapId);return;}
      mapVersions=mapVersions.map(item=>item.mapId===mapId?{...item,canvas:scrub(item.canvas)}:item);
      if(committedMaps.has(mapId))committedMaps.set(mapId,JSON.stringify(scrub(JSON.parse(committedMaps.get(mapId)))));
      const key=mapId===mainMap()?.id?null:mapId;
      const clean=stack=>{
        for(let i=0;i<stack.length;i++)stack[i]=JSON.stringify(scrub(JSON.parse(stack[i])));
      };
      const history=key===activeMap?{undo:state.undo,redo:state.redo}:mapHistory.get(key);
      if(history){clean(history.undo);clean(history.redo);}
    },
    async persistTrashPurge(){
      purgePending=true;purgeCleaned=false;
      await flush();
      return purgeCleaned;
    },
    forgetMap:id=>mapHistory.delete(id),
    persist:flush
  };
  document.addEventListener('click',e=>{if(authenticated&&e.target.closest('[data-action=theme],[data-theme-choice],.navigation-reopen,.sidebar-close,[data-action=mobile-menu]'))queueMicrotask(()=>{void api.request('/api/preferences',{method:'PUT',data:{theme:document.documentElement.dataset.theme,navigation:window.BBBNavigation?.get()||false}}).catch(()=>{});});});
  function changed(){if(!authenticated)return;clearTimeout(timer);timer=setTimeout(()=>void flush().catch(()=>{}),250);}
  const originalRender=render;
  render=function(){activateMap();originalRender();queueMicrotask(changed);};
  const sidebarWithMaps=renderSidebar;
  renderSidebar=function(){
    sidebarWithMaps();
    const main=mainMap();if(!main||state.view!=='files')return;
    const rows=[...$('#sidebar-view').querySelectorAll('[data-id][data-kind="canvas"]')];
    const parent=rows.find(row=>row.dataset.id===main.id);if(!parent)return;
    const children=rows.filter(row=>{const n=note(row.dataset.id);return isSubmap(n)&&n.mapParent===main.id;});
    for(const child of children)child.style.paddingLeft='48px';
    if(children.length)parent.after(...children);
  };
  const renderMapWithTools=renderCanvas;
  renderCanvas=function(){
    activateMap();renderMapWithTools();
    const toolbar=$('.canvas-toolbar'),current=note(state.active),main=mainMap();
    if(!toolbar||!current||!main)return;
    if(current===main)toolbar.insertAdjacentHTML('afterbegin','<button type="button" class="tool-btn canvas-title" data-new-submap title="Create a map under Idea Map">+ New sub-map</button>');
    if(isSubmap(current)){
      toolbar.insertAdjacentHTML('afterbegin','<button type="button" class="tool-btn canvas-title" data-open-main-map>Parent map</button>');

    }
  };
  document.addEventListener('click',e=>{
    if(e.target.closest('[data-open-main-map]')){
      const main=mainMap();if(authenticated&&main)navigate(main.id);
    }
    if(!e.target.closest('[data-new-submap]')||!authenticated)return;
    const main=mainMap();
    if(!main||state.active!==main.id)return;
    const title=window.prompt('Name your new sub-map:')?.trim();
    if(!title)return;
    try{BBBMapWorkspace.createSubmap(title);void flush().catch(()=>{});}
    catch(error){window.alert(error.message);}
  },{capture:true});
  for(const name of ['renderRight','renderNodes','syncStage']){const original=window[name];window[name]=function(...args){const result=original(...args);queueMicrotask(changed);return result;};}
  // CSP is backed by a DOM allowlist when loading rich-text notes.
  const originalNote=renderNote;
  function sanitizeNoteHTML(html,external=false){
    const template=document.createElement('template');template.innerHTML=html||'';
    const tags=new Set(['P','BR','DIV','SPAN','STRONG','B','EM','I','U','S','STRIKE','UL','OL','LI','BLOCKQUOTE','H1','H2','H3','H4','PRE','CODE','A','IMG','FONT','TABLE','CAPTION','THEAD','TBODY','TFOOT','TR','TH','TD','HR','H5','H6','SUB','SUP','MARK','DEL','KBD']);
    for(const element of template.content.querySelectorAll('*')){
      if(element.namespaceURI!=='http://www.w3.org/1999/xhtml'||!tags.has(element.tagName)){element.remove();continue;}
      if(external)element.removeAttribute('data-bbb-md-link');
      for(const attr of [...element.attributes]){
        const allowed=(element.tagName==='OL'&&attr.name==='start'||element.tagName==='LI'&&attr.name==='value')&&/^-?\d{1,8}$/.test(attr.value)||attr.name==='style'||element.tagName==='IMG'&&['width','height'].includes(attr.name)&&/^\d{1,5}$/.test(attr.value)&&Number(attr.value)<=10000||['data-language','data-code-mode'].includes(attr.name)&&/^[a-z0-9+-]{1,30}$/.test(attr.value)||attr.name==='data-token'&&['keyword','string','number','comment'].includes(attr.value)||attr.name==='data-bbb-color'&&attr.value==='default'||element.tagName==='A'&&((attr.name==='href'&&(/^https?:\/\//i.test(attr.value)||attr.value==='#'&&element.hasAttribute('data-bbb-md-link')))||(attr.name==='data-bbb-md-link'&&/^[a-z0-9]{24}$/.test(attr.value)))||element.tagName==='IMG'&&attr.name==='src'&&/^data:image\/(png|jpeg|gif|webp);base64,/i.test(attr.value)||element.tagName==='FONT'&&['color','size'].includes(attr.name);
        if(!allowed)element.removeAttribute(attr.name);
      }
      if(element.tagName==='IMG'&&!element.hasAttribute('src')){element.remove();continue;}
      if(element.tagName==='A'&&!element.hasAttribute('data-bbb-md-link')){element.target='_blank';element.rel='noopener noreferrer';}
      if(element.hasAttribute('style')){const clean=[];for(const prop of ['color','background-color','font-size','font-weight','font-style','text-decoration','text-align','margin-left','margin-bottom','line-height','width','height','max-width']){const value=element.style.getPropertyValue(prop);if(value&&(!external||['color','background-color','font-weight','font-style','text-decoration','text-align'].includes(prop))&&!/url|expression|var|[<>]/i.test(value))clean.push(prop+':'+value);}element.setAttribute('style',clean.join(';'));}
    }
    return template.innerHTML;
  }
  renderNote=function(n){
    originalNote({...n,html:sanitizeNoteHTML(n.html)});const pill=$('.note-meta .pill');if(pill)pill.textContent='NOTE';
  };
  api.cleanNote=sanitizeNoteHTML;
  api.cleanImportedHTML=html=>sanitizeNoteHTML(html,true);
  document.addEventListener('paste',event=>{
    const editor=document.querySelector('#note-editor');
    if(!editor?.isContentEditable||!editor.contains(event.target)||!event.clipboardData)return;
    if(api.pasteNote)return api.pasteNote(event,editor);
    // If an update is incomplete, never let the browser insert unfiltered HTML.
    if(event.clipboardData.getData('text/html')){
      event.preventDefault();
      document.execCommand('insertText',false,event.clipboardData.getData('text/plain'));
    }
  },true);
  let watch,quitting=false;
  async function quitDesktop(fromTray=false){
    if(quitting||!authenticated)return;
    if(!fromTray&&!confirm('Save workspace edits and quit BlackBoxBrain? Unsaved drafts in tools and settings will close.'))return;
    quitting=true;
    app.inert=true;
    try{
      await flush();
      if(!authenticated)return;
      if(!fromTray)await api.request('/api/desktop/quit',{method:'POST'});
      purge(fromTray?'Workspace locked. Quit requested.':'BlackBoxBrain stopped. You can close this tab.');
    }catch(error){
      if(authenticated){app.inert=false;alert('Quit cancelled. '+error.message);}
    }finally{quitting=false;}
  }
  // On-demand snapshot. No provider calls or manual download tracking.
  const overview=document.createElement('section');
  overview.id='vault-overview';
  $('#security-panel h3').after(overview);
  let checkId=0;
  async function overviewStatus(){
    if(!authenticated||!dialog.open)return;
    const id=++checkId;
    overview.innerHTML='<header><strong>Security &amp; Storage</strong><button class="find-button" type="button">Refresh</button></header>';
    overview.querySelector('button').onclick=overviewStatus;
    function row(name,value){
      const label=document.createElement('div'),detail=document.createElement('strong');
      label.textContent=name;detail.textContent=value;label.append(detail);overview.append(label);return detail;
    }
    const json=JSON.stringify(view());
    const size=new Blob([json]).size/1048576;
    row('Vault','Encrypted locally');
    row('Recovery code',api.recoveryEnabled?'Enabled':'Not enabled').id='overview-recovery';
    row('Workspace JSON',size.toFixed(2)+' MiB · 30 MiB import budget');
    const bar=document.createElement('progress');bar.max=30;bar.value=size;bar.setAttribute('aria-label','Workspace size relative to import budget');overview.append(bar);
    row('Changes',saving?'Saving…':json===saved?'Saved':'Pending save');
    const backup=row('Automatic backup','Checking…'),models=row('AI connections','Checking…');
    const [a,m]=await Promise.allSettled([api.request('/api/backup/automatic'),api.request('/api/ai/configurations')]);
    if(id!==checkId||!authenticated)return;
    const info=a.value;
    backup.textContent=!info?'Unavailable':(info.failed?'Failed':info.enabled?'On':'Off')+(info.last?' · Last verified '+new Date(info.last*1000).toLocaleString():' · No verified time');
    models.textContent=m.value?[...new Set(m.value.configs.map(c=>c.kind))].join(' + ')||'None configured':'Unavailable';
  }
  dialog.addEventListener('click',e=>{if(e.target.closest('[data-settings-tab="security"]'))queueMicrotask(overviewStatus);});
  dialog.addEventListener('close',()=>{checkId++;overview.replaceChildren();});
  function showBackups(){
    if(!dialog.open)$('[data-ui="settings"]').click();
    $('[data-settings-tab="backup"]').click();
  }
  async function watchDesktop(epoch){
    watch?.abort();
    watch=new AbortController();
    const signal=watch.signal;
    while(authenticated&&generation===epoch&&!signal.aborted){
      try{
        const {command,available}=await api.request('/api/desktop/event',{signal});
        if(signal.aborted||generation!==epoch||available===false)return;
        if(command==='backup-error')status('Automatic backup failed. Check Backup & Restore.',true);
        if(command==='lock')await lock();
        if(command==='quit')await quitDesktop(true);
        if(command==='backup')showBackups();
      }catch(error){
        if(signal.aborted||epoch!==generation)return;
        if(error.status===409)return;
        await new Promise(resolve=>setTimeout(resolve,3000));
      }
    }
  }
  function purge(message){
    window.BBBPlus?.clear();
    watch?.abort();
    document.dispatchEvent?.(new Event('bbb-map-workspace-locked'));
    window.BBBAssistant?.clear();
    authenticated=false;generation++;saving=null;clearTimeout(timer);dialog.close();window.BBBModules.clearDrafts();window.BBBNoteAttachments?.clear();window.BBBEditorTools?.clear();window.BBBColors?.clear();window.BBBNoteLayout?.clear();window.BBBCodeCleanup?.();window.BBBImages?.clear();window.BBBBackup?.clear();window.BBBUsage?.clear();window.BBBModelSettings?.clear();
    purgePending=false;purgeCleaned=false;state.workspaceTrash=[];lastOpenNote=null;state.organization=undefined;state.workbench=undefined;state.markdownAssets=undefined;committedMaps.clear();mapVersions=[];notes.length=0;folders.length=0;rootCanvas=blankCanvas();state.canvas=rootCanvas;activeMap=null;mapHistory.clear();state.undo=[];state.redo=[];
    $('#content').replaceChildren();$('#sidebar-view').replaceChildren();$('#right-content').replaceChildren();$('#tabs').replaceChildren();
    state.tabs=[];state.active=null;state.history=[];state.historyIndex=-1;state.search='';state.collapsed.clear();
    $('#palette-list').replaceChildren();$('#palette-query').value='';closePalette();
    app.inert=true;app.setAttribute('aria-hidden','true');login.hidden=false;$('#login-password').value='';$('#login-password').type='password';$('#login-message').textContent=message;
    revision=0;saved='';void api.lock();window.dispatchEvent?.(new CustomEvent('bbb-workspace-locked'));
  }
  async function lock(message='Workspace locked.'){
    document.getElementById('note-import')?.close();
    document.querySelectorAll('dialog.bbb-plus').forEach(d=>d.close());
    app.inert=true;login.hidden=false;
    try{await flush();}catch{message='Workspace locked. Some edits could not be saved.';}
    purge(message);
  }
  api.decorate=function(){
    const root=$('.capture-screen');if(!root)return;
    $('#status-left').textContent='BlackBoxBrain · backend workspace';
  };
  api.decorateContext=function(){
    document.querySelectorAll('.integration-item').forEach(item=>{const key={PyMuPDF:'pymupdf'}[item.querySelector('strong')?.textContent];if(key)item.querySelector('small').textContent=capabilities[key]?'Installed':'Not installed';});
  };
  // The navigation entry is separate from the canvas contents in encrypted storage.
  const removeWorkspaceEntry=removeNote;
  removeNote=function(id){
    if(note(id)&&note(id)===mainMap()){
      window.alert('Idea Map is part of the workspace. You can rename it or close its tab.');
      return;
    }
    const result=removeWorkspaceEntry(id);if(!note(id))mapHistory.delete(id);return result;
  };
  function recoverIdeaMapEntry(){
    if(mainMap())return null;
    const template=seed.notes.find(entry=>entry.kind==='canvas');
    const folder=folders.includes(template.folder)?template.folder:folders[0]??template.folder;
    if(!folders.includes(folder))folders.push(folder);
    const id=note(template.id)?uid():template.id;
    const entry={...template,id,folder};
    notes.push(entry);
    for(const child of notes)if(isSubmap(child)&&!note(child.mapParent))child.mapParent=entry.id;
    return entry;
  }
  async function hydrate(){
    window.BBBEditorTools?.clear();window.BBBColors?.clear();window.BBBNoteLayout?.clear();window.BBBCodeCleanup?.();window.BBBImages?.clear();
    const preferences=await api.request('/api/preferences');if(['light','dark'].includes(preferences.theme)){document.documentElement.dataset.theme=preferences.theme;localStorage.setItem('bbb-theme',preferences.theme);}if(typeof preferences.navigation==='boolean')window.BBBNavigation?.set(preferences.navigation);
    const result=await api.request('/api/workspace');revision=result.revision;capabilities=await api.request('/api/capabilities');
    state.organization=result.data?.organization?structuredClone(result.data.organization):undefined;
    state.workbench=result.data?.workbench?structuredClone(result.data.workbench):undefined;
    state.markdownAssets=result.data?.markdownAssets?structuredClone(result.data.markdownAssets):undefined;
    mapVersions=Array.isArray(result.data?.mapVersions)?structuredClone(result.data.mapVersions):[];
    state.workspaceTrash=structuredClone(result.data?.workspaceTrash||[]);
    if(result.data){notes.splice(0,notes.length,...result.data.notes);folders=[...result.data.folders];state.canvas=structuredClone(result.data.ideaMap);}
    else{notes.splice(0,notes.length,...seed.notes);folders=[...seed.folders];state.canvas=structuredClone(seed.ideaMap);}
    rootCanvas=state.canvas;activeMap=null;mapHistory.clear();state.undo=[];state.redo=[];
    lastOpenNote=result.data?.resume||null;
    if(lastOpenNote&&notes.some(entry=>entry.id===lastOpenNote))state.active=lastOpenNote;
    saved=result.data?JSON.stringify(snapshot()):'';
    committedMaps=window.BBBMapVersions?.readMaps(snapshot())??new Map();
    const recovered=recoverIdeaMapEntry();
    state.tabs=state.tabs.filter(id=>note(id));
    if(!notes.some(entry=>entry.id===state.active))state.active=recovered?.id||notes[0]?.id||null;
    if(state.active&&!state.tabs.includes(state.active))state.tabs.push(state.active);
    state.history=state.active?[state.active]:[];state.historyIndex=state.history.length-1;
    render();await flush();
  }
  $('.demo-tag').textContent='LOCAL BACKEND';$('.demo-tag').title='Encrypted persistent workspace';$('.sidebar-footer').textContent='Encrypted workspace';
  $('#login-form .demo-disclosure').textContent='Your workspace and API keys are encrypted on this device.';
  $('#login-form .login-note').textContent='Use your password each time you open this workspace.';
  $('#login-password').placeholder='Password';$('#login-password').autocomplete='current-password';
  $('#login-form button[type="submit"]').textContent='Unlock';$('#login-form button[type="submit"]').disabled=true;
  $('#security-panel .demo-disclosure').textContent='Password changes require the current password and revoke other sessions. Encrypted data is preserved.';
  $('#security-panel .ui-subtle').textContent='Use at least 12 characters. Save a separate offline recovery code before you need it.';
  $('#security-panel .security-lock p').textContent='Save pending edits and revoke this server session.';
  document.querySelectorAll('[data-ui="lock"]').forEach(button=>button.title='Lock application');
  const identityBlocked=()=>api.vaultIdentity==='mismatch'||api.vaultIdentity==='unavailable';
  function showVaultIdentity(state,{keepSubmitState=false}={}){
    api.vaultIdentity=state;
    const pairing=state==='unprotected', box=$('#vault-pair-option'), check=$('#vault-pair-consent');
    if(box)box.hidden=!pairing;
    if(check){check.checked=false;check.disabled=!pairing;}
    const input=$('#login-password'), button=$('#login-form button[type="submit"]');
    input.disabled=identityBlocked();
    if(!keepSubmitState)button.disabled=identityBlocked();
    if(pairing){
      $('#login-title').textContent='Trust your existing vault.';
      button.textContent='Pair and unlock';
      $('#login-message').textContent='Before pairing, make sure this is your original workspace. Pairing requires your current password. If this file was unexpectedly replaced, do not pair it.';
    }else if(identityBlocked()){
      $('#login-title').textContent='Workspace identity check failed.';
      $('#login-message').textContent=state==='mismatch'?'This database is not trusted by this installation. Restore your original vault or use a verified encrypted backup in a new installation. Nothing was unlocked.':'Could not verify the installation identity. No password or recovery code can unlock this vault here until the identity is available.';
    }
  }
  api.request('/api/auth/status').then(result=>{
    if(result.mode!=='backend')throw Error('The authenticated backend is required.');
    api.desktop=result.desktop;
    if(api.desktop){
      const quit=document.createElement('button');
      quit.id='desktop-quit';quit.type='button';quit.textContent='Quit BlackBoxBrain';
      quit.onclick=()=>void quitDesktop();
      dialog.querySelector('.settings-layout>nav').append(quit);
    }
    initialized=result.initialized;idleSeconds=result.idle_seconds;
    api.workspaceInitialized=initialized;api.recoverySetupSupported=result.recovery_at_setup===true;
    $('#login-title').textContent=initialized?'Welcome back.':'Protect your workspace.';
    $('#login-form button[type="submit"]').textContent=initialized?'Unlock':'Create Password';$('#login-password').minLength=initialized?1:12;
    showVaultIdentity(result.vault_identity);
    setRecoveryStatus(result.recovery_enabled);
  }).catch(()=>{$('#login-message').textContent='Start the BlackBoxBrain launcher and use the exact address it shows. Do not open index.html directly.';});
  api.setRecoveryStatus=setRecoveryStatus;
  function setRecoveryStatus(enabled){
    api.recoveryEnabled=enabled===true;
    const value=$('#overview-recovery');
    if(value)value.textContent=api.recoveryEnabled?'Enabled':'Not enabled';
    window.BBBPasswordRecovery?.setEnabled(api.recoveryEnabled,api.workspaceInitialized,api.recoverySetupSupported);
  }
  async function finishLogin(session){
    initialized=true;api.workspaceInitialized=true;authenticated=true;generation++;idleSeconds=session.idle_seconds;
    deadline=Date.now()+session.absolute_seconds*1000;lastActivity=lastPing=Date.now();
    $('#login-password').value='';
    showVaultIdentity(api.vaultIdentity==='unprotected'?'ready':api.vaultIdentity,{keepSubmitState:true});
    setRecoveryStatus(session.recovery_enabled);
    $('#login-form button[type="submit"]').textContent='Unlock';$('#login-password').minLength=1;
    $('#login-title').textContent='Welcome back.';
    await hydrate();
    const loginGeneration=generation;
    await window.BBBPlus?.unlock();
    if(!authenticated||loginGeneration!==generation)return;
    login.hidden=true;app.inert=false;app.removeAttribute('aria-hidden');
    if(api.desktop)void watchDesktop(generation);
    if(location.hash==='#backup'){history.replaceState(null,'',location.pathname);showBackups();}
  }
  async function finishWithRecovery(session,{first=false,recovered=false}={}){
    let warning='';
    try{await finishLogin(session);}
    catch(error){
      if(!session.recovery_code)throw error;
      warning=(recovered?'Your password was reset':'Your password was created')+', but this page could not load the workspace. Save the active code shown here, then try unlocking with your new password.';
      purge(warning);
    }
    if(session.recovery_code)window.BBBPasswordRecovery?.display(session.recovery_code,first,warning);
  }
  api.unlockWithRecovery=async (code,newPassword)=>{
    await finishWithRecovery(await api.recoverPassword(code,newPassword),{recovered:true});
  };
  document.addEventListener('submit',async event=>{
    if(event.target.id==='login-form'){
      event.preventDefault();event.stopImmediatePropagation();const button=event.target.querySelector('button[type="submit"]');button.disabled=true;
      try{
        if(identityBlocked())return;
        const setup=!initialized,password=$('#login-password').value;
        const pairing=api.vaultIdentity==='unprotected';
        if(pairing&&!$('#vault-pair-consent')?.checked){
          $('#login-message').textContent='Confirm that this is your original workspace before pairing it.';
          return;
        }
        const recovery=window.BBBPasswordRecovery;
        if(setup&&(!api.recoverySetupSupported||!recovery)){
          $('#login-message').textContent='Recovery setup is unavailable. Use the current BlackBoxBrain launcher and reload before creating a password.';
          return;
        }
        if(setup&&!recovery.confirmSetup(password)){
          $('#login-message').textContent='The two passwords do not match. No workspace was created.';
          return;
        }
        const session=await api.login(password,setup,setup,pairing);
        await finishWithRecovery(session,{first:setup});
      }
      catch(error){purge(error.message);}finally{button.disabled=identityBlocked();$('#login-password').value='';window.BBBPasswordRecovery?.clearSetup();}
    }
    if(event.target.id==='change-password-form'){
      event.preventDefault();event.stopImmediatePropagation();const message=$('#password-message');message.classList.remove('ui-success');const submit=event.target.querySelector('button[type=submit]');if(submit.disabled)return;
      if($('#new-password').value!==$('#confirm-password').value){message.textContent='New passwords do not match.';return;}
      submit.disabled=true;try{await flush();const result=await api.changePassword($('#current-password').value,$('#new-password').value);deadline=Date.now()+result.absolute_seconds*1000;setRecoveryStatus(result.recovery_enabled);if(api.desktop)void watchDesktop(generation);message.classList.add('ui-success');message.textContent='Password changed. Other server sessions have been revoked.';event.target.reset();if(result.recovery_code)window.BBBPasswordRecovery?.display(result.recovery_code);
      try{await BBBPlus.refreshKeys();}catch{message.textContent+=' Lock and unlock to refresh tab recovery.';}}
      catch(error){message.textContent=error.message;}finally{submit.disabled=false;$('#current-password').value='';$('#new-password').value='';$('#confirm-password').value='';}
    }
    if(event.target.id==='integration-form'){
      event.preventDefault();event.stopImmediatePropagation();const form=event.target;
      try{await api.request('/api/settings',{method:'PUT',data:{local_model:form.local_model.value,cloud_model:form.cloud_model.value,api_key:form.api_key.value||null,max_local_model_gb:Number(form.max_local_model_gb.value),max_output_tokens:Number(form.max_output_tokens.value)}});$('#integration-message').textContent='Settings saved. API credentials are encrypted on the backend.';form.api_key.value='';}
      catch(error){$('#integration-message').textContent=error.message;}
    }
  },{capture:true});
  document.addEventListener('click',event=>{
    const lockButton=event.target.closest('[data-ui="lock"]');if(lockButton){event.stopImmediatePropagation();void lock();return;}
    if(event.target.closest('[data-ui="settings"]'))$('#integration-panel').hidden=true;
    const tab=event.target.closest('[data-settings-tab]');
    if(tab?.dataset.settingsTab==='integrations'){event.stopImmediatePropagation();$('#appearance-panel').hidden=true;$('#security-panel').hidden=true;$('#integration-panel').hidden=false;document.querySelectorAll('[data-settings-tab]').forEach(button=>button.setAttribute('aria-current',button===tab?'page':'false'));void loadSettings();}
    else if(tab)$('#integration-panel').hidden=true;
  },{capture:true});
  window.addEventListener('bbb-session-expired',()=>purge('Session expired. Enter your password again.'));
  document.addEventListener('visibilitychange',()=>{
    if(authenticated&&document.visibilityState==='hidden')void flush().catch(()=>{});
  });
  document.addEventListener('input',event=>{
    if(authenticated&&event.target.closest?.('#note-editor,#note-title'))status('Saving…');
  });
  window.addEventListener('pagehide',()=>purge('Workspace locked.'));
  window.addEventListener('pageshow',event=>{if(event.persisted)purge('Enter your password again.');});
  window.addEventListener('beforeunload',event=>{if(authenticated&&(saving||JSON.stringify(snapshot())!==saved)){event.preventDefault();event.returnValue='';}});
  function activity(){if(!authenticated)return;if(Date.now()-lastActivity>=idleSeconds*1000||Date.now()>=deadline){void lock('Locked after inactivity.');return;}lastActivity=Date.now();}
  for(const type of ['input','click','pointermove','wheel','keydown'])document.addEventListener(type,activity,{capture:true,passive:true});
  setInterval(()=>{if(!authenticated)return;if(Date.now()-lastActivity>=idleSeconds*1000||Date.now()>=deadline){void lock('Session expired.');return;}if(lastActivity>lastPing&&Date.now()-lastPing>20000){lastPing=Date.now();void api.request('/api/auth/activity',{method:'POST'}).catch(()=>{});}},1000);
  for(const type of ['input','change','click','pointerup','keydown'])document.addEventListener(type,e=>{if(type==='keydown'&&e.target.closest?.('input,textarea,[contenteditable]')&&!e.ctrlKey)return;queueMicrotask(changed);},{passive:true});
  document.addEventListener('wheel',e=>{if(e.target.closest?.('#canvas-viewport'))changed();},{passive:true});
  dialog.querySelector('.settings-layout>nav').insertAdjacentHTML('beforeend',`<button data-settings-tab="integrations" aria-current="false">${icon('spark')}Models & Processing AI</button>`);
  dialog.querySelector('.settings-body').insertAdjacentHTML('beforeend','<section id="integration-panel" hidden><div class="ui-eyebrow">BACKEND CONNECTIONS</div><h3>Models & Processing AI</h3><div id="integration-content">Loading settings…</div><p id="integration-message" class="ui-message" role="status"></p></section>');
  async function loadSettings(){
    if(window.BBBModelSettings)return window.BBBModelSettings.load();
    try{
      const [s,models,caps]=await Promise.all([api.request('/api/settings'),api.request('/api/ai/models'),api.request('/api/capabilities')]);
      $('#integration-content').innerHTML=`<p class="ui-subtle">Provider: ${esc(s.cloud_provider)}. Cloud endpoint is configured on the backend. API keys are never returned to this page.</p><form id="integration-form"><label>Local model<input name="local_model" class="property-input" list="local-model-list" value="${esc(s.local_model)}"></label><datalist id="local-model-list">${models.local.map(m=>`<option value="${esc(m.name)}"></option>`).join('')}</datalist><p class="ui-subtle">${models.local.length} installed local models detected.</p><label>Cloud model<input name="cloud_model" class="property-input" value="${esc(s.cloud_model)}"></label><label>Cloud API key<input name="api_key" type="password" class="property-input" autocomplete="off" placeholder="${s.api_key_set?'Configured · leave blank to keep':'Not configured'}"></label><label>Maximum local model size (GiB)<input name="max_local_model_gb" type="number" class="property-input" min="1" max="128" value="${s.max_local_model_gb}"></label><label>Maximum output tokens<input name="max_output_tokens" type="number" class="property-input" min="64" max="1024" value="${s.max_output_tokens}"></label><p class="ui-subtle">PyMuPDF: ${caps.pymupdf?'installed':'missing'}</p><button class="module-button primary" type="submit">Save settings</button></form>`;
    }catch(error){$('#integration-content').textContent=error.message;}
  }
  dialog.addEventListener('close',()=>{const input=dialog.querySelector('[name="api_key"]');if(input)input.value='';});
})();
