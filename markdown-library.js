/* Local Markdown library import/export. Files go only to this loopback backend. */
(() => {
  const sidebar=document.querySelector('#sidebar-view');
  const backend=window.BBBBackend;
  if(!sidebar||!backend?.importMarkdown)return;
  const extensions=new Set('md png jpg jpeg gif webp bmp tif tiff pdf csv txt json mp3 wav ogg mp4 webm docx xlsx pptx odt ods zip'.split(' '));
  const sizeLimit=8*1024*1024;
  function element(tag,text){
    const node=document.createElement(tag);
    if(text)node.textContent=text;
    return node;
  }
  function button(text,run){
    const node=element('button',text);
    node.type='button';node.className='find-button';node.addEventListener('click',run);
    return node;
  }
  function save(blob,name){
    const url=URL.createObjectURL(blob),link=element('a');
    link.href=url;link.download=name;
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function encode(file){
    return new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.addEventListener('load',()=>resolve(String(reader.result).split(',',2)[1]||''));
      reader.addEventListener('error',()=>reject(Error('A selected file could not be read.')));
      reader.readAsDataURL(file);
    });
  }
  const dialog=element('dialog');
  dialog.className='settings-dialog';
  dialog.setAttribute('aria-labelledby','markdown-heading');
  const heading=element('h2','Markdown Library');heading.id='markdown-heading';
  const notice=element('p','Import a folder into a new workspace folder. Export downloads a plain, unencrypted ZIP; keep it private if it contains private notes.');
  const folder=element('input');folder.type='file';folder.multiple=true;folder.setAttribute('webkitdirectory','');
  folder.setAttribute('aria-label','Choose a folder for Markdown import');
  const summary=element('p');summary.setAttribute('role','status');
  const paths=element('textarea');paths.readOnly=true;paths.rows=5;paths.setAttribute('aria-label','Import preview');
  paths.hidden=true;
  const importButton=button('Import selected files',importFiles);
  const exportButton=button('Export notes and attachments (ZIP)',exportFiles);
  const close=button('Close',()=>dialog.close());
  importButton.disabled=true;
  let selection=null,busy=false,epoch=0;
  function reset(){
    selection=null;folder.value='';paths.value='';paths.hidden=true;summary.textContent='';
    importButton.disabled=true;
  }
  function pending(value){
    busy=value;folder.disabled=value;close.disabled=value;exportButton.disabled=value;
    importButton.disabled=value||!selection;
  }
  folder.addEventListener('change',()=>{
    selection=null;paths.hidden=true;paths.value='';
    const files=[...(folder.files||[])];
    if(!files.length){summary.textContent='No files selected.';pending(false);return;}
    const name=files[0].webkitRelativePath.split('/')[0];
    const accepted=files.map(file=>({file,parts:file.webkitRelativePath.split('/')}))
      .filter(({parts})=>parts.length>1&&parts[0]===name&&!parts.slice(1).some(part=>part.startsWith('.')))
      .filter(({file})=>extensions.has(file.name.split('.').pop().toLowerCase()));
    const notes=accepted.filter(({file})=>/\.md$/i.test(file.name));
    const total=accepted.reduce((count,{file})=>count+file.size,0);
    if(!notes.length)summary.textContent='Choose a folder containing UTF-8 Markdown (.md) files.';
    else if(total>sizeLimit||accepted.length>500||notes.some(({file})=>file.size>256*1024)){
      summary.textContent='Import limit: 500 files, 8 MiB total, and 256 KiB per Markdown file.';
    }else{
      selection={name,accepted};
      summary.textContent=notes.length+' notes, '+(accepted.length-notes.length)+' attachments; '+(files.length-accepted.length)+' hidden or unsupported files skipped.';
      paths.value=accepted.map(({parts})=>parts.slice(1).join('/')).join('\n');paths.hidden=false;
    }
    pending(false);
  });
  async function importFiles(){
    if(!selection||busy)return;
    const job=epoch,{name,accepted}=selection;
    pending(true);summary.textContent='Importing into the encrypted workspace…';
    try{
      const files=[];
      for(const {file,parts} of accepted){
        const data=await encode(file);
        if(job!==epoch)return;
        files.push({path:parts.slice(1).join('/'),data});
      }
      const result=await backend.importMarkdown({name,files});
      if(job===epoch){reset();summary.textContent='Imported '+result.notes+' notes and '+result.attachments+' attachments.';}
    }catch(error){if(job===epoch)summary.textContent=error.message;}
    finally{if(job===epoch)pending(false);}
  }
  async function exportFiles(){
    if(busy)return;
    const job=epoch;
    pending(true);summary.textContent='Preparing the plaintext ZIP…';
    try{
      await backend.persist();
      const zip=await backend.download('/api/markdown-library/export');
      if(job===epoch){save(zip,'BlackBoxBrain-Markdown.zip');summary.textContent='ZIP sent to downloads.';}
    }catch(error){if(job===epoch)summary.textContent=error.message;}
    finally{if(job===epoch)pending(false);}
  }
  dialog.addEventListener('cancel',event=>{if(busy)event.preventDefault();});
  dialog.addEventListener('close',reset);
  dialog.append(heading,notice,folder,summary,paths,importButton,exportButton,close);
  document.body.append(dialog);
  const entry=button('Markdown Library',()=>dialog.showModal());
  entry.className='tree-row';
  sidebar.before(entry);
  window.addEventListener('bbb-workspace-locked',()=>{
    epoch++;reset();pending(false);if(dialog.open)dialog.close();
  });
  document.addEventListener('click',event=>{
    const link=event.target.closest?.('a[data-bbb-md-link]');
    if(!link||!link.closest('#note-editor'))return;
    event.preventDefault();event.stopPropagation();
    const id=link.dataset.bbbMdLink;
    if(note(id)?.kind==='note'){navigate(id);return;}
    void backend.download('/api/markdown-library/assets/'+encodeURIComponent(id))
      .then(blob=>save(blob,backend.markdownAssetName(id)||'attachment'))
      .catch(error=>alert(error.message));
  },true);
})();