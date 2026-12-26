(()=>{
 document.addEventListener('click',async e=>{
  const button=e.target.closest('#note-export-button');if(button){const menu=document.querySelector('#note-export-menu');menu.hidden=!menu.hidden;button.setAttribute('aria-expanded',String(!menu.hidden));return;}
  const choice=e.target.closest('[data-note-export]');if(!choice)return;const format=choice.dataset.noteExport,id=state.active;choice.disabled=true;
  try{await window.BBBBackend.persist();const blob=await window.BBBBackend.download('/api/notes/'+encodeURIComponent(id)+'/export/'+format);const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='BlackBoxBrain-Note.'+format;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(error){alert('Export failed: '+error.message);}finally{choice.disabled=false;}
 });
})();
