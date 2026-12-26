/* Organization metadata is optional and separate from Idea Map data. */
window.BBBExplorer=(()=>{
 const $=s=>document.querySelector(s);let dragged=null;
 function organization(){return state.organization??={folders:Object.create(null),notes:Object.create(null)};}
 function appearance(kind,id){const records=state.organization?.[kind];return records&&Object.hasOwn(records,id)?records[id]:{};}
 function style(kind,id,change){const records=organization()[kind],next={...appearance(kind,id),...change};Object.defineProperty(records,id,{value:next,writable:true,enumerable:true,configurable:true});renderSidebar();void window.BBBBackend?.persist().catch(()=>{});}
 function move(kind,id,target,end=false){
  if(kind==='folder'){const from=folders.indexOf(id),to=folders.indexOf(target);if(from<0||id===target||!end&&to<0)return;folders.splice(from,1);folders.splice(end?folders.length:folders.indexOf(target),0,id);}
  else{const current=notes.find(n=>n.id===id);if(!current)return;const destination=notes.find(n=>n.id===target),folder=destination?.folder||(folders.includes(target)?target:current.folder);if(destination?.id===id)return;notes.splice(notes.indexOf(current),1);current.folder=folder;notes.splice(destination?notes.indexOf(destination):notes.length,0,current);}
  renderSidebar();void window.BBBBackend?.persist().catch(()=>{});
 }
 const original=renderSidebar;renderSidebar=function(){original();if(state.view!=='files')return;for(const row of $('#sidebar-view').querySelectorAll('[data-folder],[data-id]')){const kind=row.dataset.folder!==undefined?'folders':'notes',id=row.dataset.folder??row.dataset.id,s=appearance(kind,id),label=row.querySelector('.label');row.draggable=true;if(label){if(s.color)label.style.color=s.color;if(s.bold)label.style.fontWeight='700';}}};
 document.addEventListener('dragstart',e=>{if(state.view!=='files')return;const row=e.target.closest('#sidebar-view [data-folder],#sidebar-view [data-id]');if(!row)return;dragged={kind:row.dataset.folder!==undefined?'folder':'note',id:row.dataset.folder??row.dataset.id};e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',dragged.id);});
 document.addEventListener('dragover',e=>{if(dragged&&e.target.closest('#sidebar-view')){e.preventDefault();e.dataTransfer.dropEffect='move';}});
 document.addEventListener('drop',e=>{if(!dragged||!e.target.closest('#sidebar-view'))return;e.preventDefault();const row=e.target.closest('[data-folder],[data-id]'),target=row?.dataset.folder??row?.dataset.id;move(dragged.kind,dragged.id,target,!row);dragged=null;});
 document.addEventListener('dragend',()=>{dragged=null;});
 document.addEventListener('contextmenu',e=>{if(state.view!=='files')return;const row=e.target.closest('#sidebar-view [data-folder],#sidebar-view [data-id]');if(!row)return;const kind=row.dataset.folder!==undefined?'folders':'notes',id=row.dataset.folder??row.dataset.id;const items=$('#menu')._items||[];menu([...items,{separator:true},{label:'Set name color',icon:'text',run:()=>{const color=prompt('Name color (#RRGGBB):',appearance(kind,id).color||'#a88bfa');if(color===null)return;if(!/^#[\da-f]{6}$/i.test(color)){alert('Enter a six-digit HEX color.');return;}style(kind,id,{color});}},{label:appearance(kind,id).bold?'Use normal name weight':'Use bold name',icon:'bold',run:()=>style(kind,id,{bold:!appearance(kind,id).bold})},{label:'Restore default styling',icon:'undo',run:()=>{const records=organization()[kind];delete records[id];renderSidebar();void window.BBBBackend?.persist().catch(()=>{});}}],e.clientX,e.clientY);});
 return {move,style,appearance};
})();
