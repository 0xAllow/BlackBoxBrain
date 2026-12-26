/* Move existing controls without replacing their behavior or editor selection. */
(()=>{
 const original=renderNote;
 renderNote=function(n){original(n);const bar=document.querySelector('.note-toolbar');if(!bar)return;const controls=[...bar.children],panels={};
  for(const [key,label] of [['text','Text Formatting'],['code','Code'],['images','Images'],['find','Find & Replace'],['document','Document']]){const details=document.createElement('details');details.className='note-tool-panel';details.dataset.notePanel=key;const summary=document.createElement('summary');summary.textContent=label;const body=document.createElement('div');body.className='note-tool-content';details.append(summary,body);bar.append(details);panels[key]=body;details.addEventListener('toggle',()=>{if(details.open)for(const other of bar.querySelectorAll('details.note-tool-panel'))if(other!==details)other.open=false;});}
  for(const el of controls){if(el.classList.contains('tool-sep')){el.remove();continue;}let group='text';if(el.matches('.note-export,[data-format="undo"],[data-format="redo"]'))group='document';else if(el.matches('[data-code-insert],[data-code-copy],#code-language'))group='code';else if(el.matches('[data-image-size]')||el.querySelector('#image-width,#image-height,#image-aspect'))group='images';panels[group].append(el);}
  panels.document.insertAdjacentHTML('afterbegin','<button type="button" class="find-button" id="note-import-button">Import</button>');
  const find=document.querySelector('#note-tools-form');if(find)panels.find.append(find);
 };
 document.addEventListener('click',e=>{const group=e.target.closest('#note-editor img')?'images':e.target.closest('#note-editor pre')?'code':null;if(group){const p=document.querySelector('[data-note-panel='+group+']');if(p)p.open=true;}});
 document.addEventListener('mousedown',e=>{if(e.target.closest('.note-tool-panel>summary'))e.preventDefault();});
 document.addEventListener('keydown',e=>{const panel=e.target.closest('.note-tool-panel');if(e.key==='Escape'&&panel?.open){panel.open=false;panel.querySelector('summary').focus();}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'&&note(state.active)?.kind==='note'){const target=document.querySelector('[data-note-panel="find"]');if(target){e.preventDefault();target.open=true;document.querySelector('#note-tools-query').focus();}}});
})();
