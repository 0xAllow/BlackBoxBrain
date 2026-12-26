/* Preserve access to attachments already saved in notes without a capture workspace. */
(() => {
  const urls=new Set();
  function release(){for(const url of urls)URL.revokeObjectURL(url);urls.clear();}
  const original=renderNote;
  renderNote=function(note){
    release();original(note);
    if(!Array.isArray(note.attachments)||!note.attachments.length)return;
    const host=document.querySelector('.note-shell');if(!host)return;
    const section=document.createElement('section');section.className='saved-attachments';
    const title=document.createElement('h3');title.textContent='Saved note attachments';section.append(title);
    for(const attachment of note.attachments){
      if(!['image/png','text/html'].includes(attachment.mime)||typeof attachment.data!=='string')continue;
      try{
        const bytes=Uint8Array.from(atob(attachment.data),char=>char.charCodeAt(0));
        const url=URL.createObjectURL(new Blob([bytes],{type:attachment.mime}));urls.add(url);
        const link=document.createElement('a');link.textContent=attachment.filename||'Download attachment';
        link.href=url;link.download=attachment.mime==='image/png'?'attachment.png':'attachment.html';section.append(link,document.createElement('br'));
      }catch{continue;}
    }
    if(section.querySelector('a'))host.append(section);
  };
  window.addEventListener('bbb-session-expired',release);
  window.addEventListener('pagehide',release);
  window.BBBNoteAttachments={clear:release};
})();
