/* Recoverable sub-map trash. No changes to the drawing engine or note deletion. */
(()=>{
  const workspace=window.BBBMapWorkspace;
  if(!workspace)return;
  const maxTrash=100;
  const savedTrash=root=>Array.isArray(root?.mapTrash)?root.mapTrash:[];
  let dialog,list,status;
  const text=(tag,value)=>{
    const el=document.createElement(tag);el.textContent=value;return el;
  };
  const button=(label,action)=>{
    const el=text('button',label);el.type='button';el.className='tool-btn';el.addEventListener('click',action);return el;
  };
  function archive(id){
    const root=workspace.getRootCanvas(),main=workspace.mainMap(),entry=note(id);
    if(!root||!main||!entry||entry.kind!=='canvas'||entry.mapParent!==main.id||!entry.mapCanvas)return false;
    const trash=savedTrash(root);
    if(trash.length>=maxTrash){window.alert('The sub-map trash is full. Restore a sub-map before moving another. Nothing was deleted.');return true;}
    if(!window.confirm('Move "'+entry.title+'" to Sub-map Trash? You can restore its cards and connections.'))return true;
    const archived={entry,deletedAt:Date.now()};
    root.mapTrash=[...trash,archived];
    notes.splice(notes.indexOf(entry),1);
    state.tabs=state.tabs.filter(tab=>tab!==id);
    if(Array.isArray(state.history)){
      const retained=state.history.slice(0,state.historyIndex+1).filter(item=>item!==id);
      state.history=state.history.filter(item=>item!==id);
      state.historyIndex=Math.max(0,retained.length-1);
    }
    workspace.forgetMap(id);
    if(state.active===id)navigate(main.id);
    else render();
    const commit=workspace.persist();
    if(window.BBBTrashUndo)window.BBBTrashUndo.trackMove({...archived,kind:'submap'},commit);
    else void commit.catch(()=>{});
    return true;
  }
  async function restore(id){
    const root=workspace.getRootCanvas(),main=workspace.mainMap(),trash=savedTrash(root);
    const item=trash.find(row=>row?.entry?.id===id);
    if(!root||!main||!item||note(id)||notes.length>=10000)return false;
    const home=folders.includes(item.entry.folder)?item.entry.folder:main.folder;
    root.mapTrash=trash.filter(row=>row!==item);
    const restored={...item.entry,mapParent:main.id,folder:home};
    notes.push(restored);
    state.collapsed?.delete(home);
    render();
    await workspace.persist();
    return true;
  }
  workspace.restoreArchivedMap=restore;
  const removeBeforeTrash=removeNote;
  removeNote=function(id){if(!archive(id))return removeBeforeTrash(id);};

  function updateList(){
    const items=savedTrash(workspace.getRootCanvas());
    list.replaceChildren();
    if(!items.length){list.append(text('p','No sub-maps in the trash.'));return;}
    const entries=document.createElement('ul');
    for(const {entry,deletedAt} of items.slice().reverse()){
      const line=document.createElement('li');
      line.append(text('span',entry.title+' · '+new Date(deletedAt).toLocaleDateString()+' '));
      const control=button('Restore',async()=>{
        control.disabled=true;status.textContent='';
        try{
          if(!await restore(entry.id)){status.textContent='Could not restore this sub-map.';return;}
          if(!dialog.open)return;
          updateList();status.textContent='Restored '+entry.title+'.';
        }catch(error){if(dialog.open)status.textContent='Not saved: '+error.message;}
        finally{control.disabled=false;}
      });
      control.setAttribute('aria-label','Restore '+entry.title);
      line.append(control);entries.append(line);
    }
    list.append(entries);
  }
  function showTrash(){
    if(!workspace.getRootCanvas())return;
    if(!dialog){
      dialog=document.createElement('dialog');dialog.id='bbb-map-trash';
      dialog.className='settings-dialog';dialog.setAttribute('aria-labelledby','bbb-map-trash-title');
      const heading=text('h2','Sub-map Trash');heading.id='bbb-map-trash-title';
      const header=document.createElement('header');
      header.append(heading,button('Close',()=>dialog.close()));
      const content=document.createElement('section');content.style.padding='16px 20px';
      list=document.createElement('div');status=text('p','');status.setAttribute('role','status');
      content.append(text('p','Restore a sub-map with all its cards and connections.'),list,status);
      dialog.append(header,content);
      document.body.append(dialog);
      dialog.addEventListener('close',()=>{list.replaceChildren();status.textContent='';});
    }
    if(!dialog.open){status.textContent='';updateList();dialog.showModal();}
  }
  document.addEventListener('bbb-map-workspace-locked',()=>{
    if(dialog?.open)dialog.close();
    if(list)list.replaceChildren();
    if(status)status.textContent='';
  });
  const canvasBeforeTrash=renderCanvas;
  renderCanvas=function(){
    canvasBeforeTrash();
    if(!workspace.getRootCanvas())return;
    const bar=document.querySelector('.canvas-toolbar');
    if(bar){
      const control=button('Sub-map Trash',showTrash);control.classList.add('canvas-title');bar.prepend(control);
      const entry=note(state.active),main=workspace.mainMap();
      if(main&&entry?.mapParent===main.id){
        const move=button('Move to Trash',()=>archive(entry.id));move.classList.add('canvas-title');bar.prepend(move);
      }
    }
  };
})();