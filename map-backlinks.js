/* Note backlinks use existing Idea Map card references and do not duplicate note content. */
(()=>{
  const workspace=window.BBBMapWorkspace;if(!workspace)return;
  const make=(tag,label)=>{const element=document.createElement(tag);if(label!==undefined)element.textContent=label;return element;};
  const button=(label,run)=>{const el=make('button',label);el.type='button';el.className='tool-btn';el.addEventListener('click',run);return el;};
  let dialog,body;
  function clear(){body?.replaceChildren();}
  function open(id){
    if(state.active!==id||note(id)?.kind!=='note')return;
    if(!dialog){
      dialog=make('dialog');dialog.id='bbb-note-backlinks';dialog.className='settings-dialog';dialog.setAttribute('aria-labelledby','bbb-note-backlinks-title');
      const header=make('header'),h=make('h2','Cards linking to this note');h.id='bbb-note-backlinks-title';
      header.append(h,button('Close',()=>{dialog.close();clear();}));
      body=make('section');body.style.padding='16px 20px';body.style.maxHeight='58vh';body.style.overflow='auto';
      dialog.append(header,body);document.body.append(dialog);
      dialog.addEventListener('close',()=>{if(!dialog.open)clear();});
    }
    clear();
    const results=make('ul'),status=make('p','');status.setAttribute('role','status');
    let count=0;
    for(const map of workspace.listMaps())for(const card of map.canvas.nodes){
      if(card.noteLinkId!==id)continue;
      count++;
      if(count>100)continue;
      const label=(map.title||'Untitled map').slice(0,150)+' / '+(card.title||'Untitled card').slice(0,150);
      const row=make('li');row.append(button(label,()=>{
        if(workspace.openCard(map.id,card.id)){dialog.close();clear();}
        else status.textContent='This card is no longer available.';
      }));results.append(row);
    }
    body.append(status,results);
    status.textContent=count>100?'Showing 100 of '+count+' linked cards.':
      count===0?'No cards link to this note.':count===1?'1 linked card.':count+' linked cards.';
    if(!dialog.open)dialog.showModal();
    results.querySelector('button')?.focus();
  }
  const original=renderNote;
  renderNote=function(entry){
    original.apply(this,arguments);
    const meta=document.querySelector('.note-meta');
    if(!meta||entry?.kind!=='note'||!workspace.getRootCanvas())return;
    const trigger=button('Linked cards',()=>open(entry.id));
    trigger.title='See Idea Map cards that link to this note';
    meta.append(trigger);
  };
  document.addEventListener('bbb-map-workspace-locked',()=>{if(dialog?.open)dialog.close();clear();});
})();
