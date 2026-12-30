/* Local PDF text and search. */
(() => {
  const t=BBBEnglish.text;
  const sourceNote=note,sourceRender=render,sourceSidebar=renderSidebar,sourceRight=renderRight,sourceNoteRender=renderNote,sourceTabs=renderTabs;
  const virtualNotes={pdf:{id:'module-pdf',title:'PDF',kind:'module',module:'pdf'}};
  const data={pdf:{query:'',searchQuery:'',mode:'preview',text:'',files:[],savedId:null,error:''}};
  const tools={pdf:{name:'PDF',icon:'scan',title:'From documents to ideas.',description:'A clear space to capture, review, and keep what matters.'}};
  Object.assign(paths,{scan:'M4 8V4h4 M16 4h4v4 M20 16v4h-4 M8 20H4v-4 M8 8h8 M8 12h8 M8 16h5',upload:'M12 16V3 m-5 5 5-5 5 5 M4 15v6h16v-6',save:'M4 3h13l4 4v14H3V3z M7 3v6h10V3 M7 21v-8h10v8',document:'M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8 M8 17h6',spark:'m12 3 2.7 6.3L21 12l-6.3 2.7L12 21l-2.7-6.3L3 12l6.3-2.7z'});
  note=function(id){return Object.values(virtualNotes).find(n=>n.id===id)||sourceNote(id);};
  let activeQuery='',highlightTimer,toastTimer,globalCase=false,globalSearchTimer,searchVersion=0;
  const pdfMatches=BBBSearch.createNavigator();
  const previews=new Map();
  for(const d of Object.values(data)){d.status='empty';d.message='';d.task=0;}
  function syncRail(){document.querySelectorAll('[data-rail-module]').forEach(button=>{const selected=button.dataset.railModule===moduleKind();button.classList.toggle('active',selected);button.setAttribute('aria-pressed',String(selected));});}
  const mapButton=document.querySelector('.ribbon [data-action="open-canvas"]');
  if(mapButton)mapButton.insertAdjacentHTML('afterend',`<button class="ribbon-btn" data-id="module-pdf" data-rail-module="pdf" title="PDF Workspace" aria-label="PDF Workspace" aria-pressed="false">${icon('scan')}</button>`);
  const moduleKind=()=>note(state.active)?.module;
  const plain=html=>{const template=document.createElement('template');template.innerHTML=(html||'').replace(/<\/(?:p|div|h[1-6]|li|pre|blockquote)>/gi,'\n');return template.content.textContent||'';};
  function matchingNotes(query){const q=query.trim();return q?notes.filter(n=>BBBSearch.matches(n.title,q,globalCase).length||BBBSearch.matches(plain(n.html),q,globalCase).length):[];}
  renderSidebar=function(){
    if(state.view==='search'){
      const found=matchingNotes(state.search);
      $('#sidebar-view').innerHTML=`<div class="section-title"><span>SEARCH</span><span>${found.length} notes</span></div><div class="search-box">${icon('search')}<input id="side-search" placeholder="Search notes and PDFs..." maxlength="500" value="${esc(state.search)}" aria-label="Search notes and PDFs"></div><label class="global-case"><input id="global-search-case" type="checkbox" ${globalCase?'checked':''}> Match case</label>${state.search?found.map(n=>`<button class="search-result" data-id="${esc(n.id)}"><strong>${BBBSearch.html(n.title,state.search,globalCase)}</strong><small>${BBBSearch.html(plain(n.html).slice(0,170),state.search,globalCase)}</small></button>`).join('')||'<div class="empty-state">No matching notes. Try another word or phrase.</div>':'<div class="empty-state">Find a word or phrase. Matches appear in red inside your notes.</div>'}<section id="saved-pdf-results" aria-label="Saved PDFs"></section>`;
      if(window.BBBBackend?.savePDFs)window.dispatchEvent(new CustomEvent('bbb-global-search',{detail:{mount:$('#saved-pdf-results'),query:state.search,matchCase:globalCase}}));
      return;
    }
    sourceSidebar();
    BBBEnglish.apply($('#sidebar-view'));
  };
  function showGlobalMatch(id){
    const field=document.querySelector('#side-search'),focused=document.activeElement===field,start=field?.selectionStart;
    if(id&&state.active!==id)navigate(id);
    window.BBBEditorTools?.search(state.search,globalCase);
    if(focused){const next=document.querySelector('#side-search');next?.focus();next?.setSelectionRange(start,start);}
  }
  function scheduleGlobalSearch(){
    clearTimeout(globalSearchTimer);const version=++searchVersion;
    globalSearchTimer=setTimeout(()=>{if(version!==searchVersion)return;const found=matchingNotes(state.search).filter(n=>n.kind==='note');showGlobalMatch(found[0]?.id);},100);
  }
  document.addEventListener('change',event=>{if(event.target.id==='global-search-case'){globalCase=event.target.checked;renderSidebar();scheduleGlobalSearch();}});
  document.addEventListener('click',event=>{const result=event.target.closest('.search-result');if(result){++searchVersion;clearTimeout(globalSearchTimer);showGlobalMatch(result.dataset.id);}});
  renderTabs=function(){sourceTabs();const el=document.querySelector('[data-tab="module-pdf"] .tab-icon');if(el)el.innerHTML=icon('scan');BBBEnglish.apply($('#tabs'));};
  paletteItems=function(){
    const query=$('#palette-query').value.toLocaleLowerCase().trim();
    const items=commands.filter(c=>!c.when||c.when()).map(c=>({...c,name:t(c.name),section:'COMMANDS'}))
      .filter(c=>(c.name+' '+(c.keywords||'')).toLocaleLowerCase().includes(query));
    for(const n of notes){
      if(!(n.title+' '+n.folder).toLocaleLowerCase().includes(query))continue;
      if(items.length>=100){items.truncated=true;break;}
      items.push({name:n.title,icon:n.kind==='canvas'?'shapes':'note',section:n.kind==='canvas'?'Map':n.folder,
        run:()=>{state.collapsed.delete(n.folder);navigate(n.id);}});
    }
    if(query)items.push({name:'Search note text and PDFs for “'+query+'”',icon:'search',section:'Search',
      run:()=>{state.search=query;setView('search');}});
    return items;
  };

  function highlightNote(){
    const editor=$('#note-editor');if(!editor)return;
    const count=BBBSearch.apply([$('#note-title'),editor],activeQuery);
    const output=$('#note-match-count');if(output)output.textContent=activeQuery?`${count} ${count===1?'match':'matches'}`:'Find in this note';
  }
  renderNote=function(n){
    sourceNoteRender(n);BBBEnglish.apply($('#content'));if(window.BBBEditorTools)return;
    const bar=document.createElement('form');bar.className='note-findbar';bar.id='note-find-form';bar.setAttribute('role','search');
    bar.innerHTML=`${icon('search')}<input id="note-find-query" aria-label="Find in this note" placeholder="Find a word or phrase in this note..." value="${esc(activeQuery)}" autocomplete="off"><span id="note-match-count" aria-live="polite"></span><button type="submit" class="find-button">Search</button><button type="button" class="find-button" data-module-action="clear-note-search" aria-label="Clear note search">Clear</button>`;
    $('#note-editor').before(bar);highlightNote();
  };
  function markdown(text){
    // Deliberately small presentation renderer: headings, paragraphs, lists, and inline bold.
    const lines=text.split('\n'),output=[];let list=false;
    const inline=value=>esc(value).replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>');
    for(const line of lines){
      if(line.startsWith('- ')){if(!list){output.push('<ul>');list=true;}output.push(`<li>${inline(line.slice(2))}</li>`);continue;}
      if(list){output.push('</ul>');list=false;}
      if(line.startsWith('## '))output.push(`<h3>${inline(line.slice(3))}</h3>`);
      else if(line.startsWith('# '))output.push(`<h2>${inline(line.slice(2))}</h2>`);
      else if(line.trim())output.push(`<p>${inline(line)}</p>`);
    }
    if(list)output.push('</ul>');return output.join('');
  }
  function outputPanel(){
    const d=data.pdf,empty=!d.text.trim();
    return `<section class="capture-output" aria-label="Extracted text"><div class="output-heading"><div><span class="output-icon">${icon('document')}</span><h2>Extracted text</h2><span class="sample-tag">${empty?'Ready':'PDF'}</span></div><div class="output-views" role="group" aria-label="Text view"><button type="button" data-module-view="preview" aria-pressed="${d.mode==='preview'}">Preview</button><button type="button" data-module-view="markdown" aria-pressed="${d.mode==='markdown'}">Markdown</button></div></div>${empty?`<div class="module-empty"><span>${icon('document')}</span><h3>A clear page for your next idea.</h3><p>Select a PDF with embedded text, then choose Extract.</p></div>`:d.mode==='markdown'?`<textarea class="markdown-editor" id="module-markdown" aria-label="Edit Markdown" spellcheck="false">${esc(d.text)}</textarea>`:`<article class="module-note" id="module-note" aria-label="Extracted text preview" tabindex="0">${markdown(d.text)}</article>`}<div class="output-meta"><span id="module-match-count">${empty?'Ready when you are':'Editable in Markdown'}</span><span class="pdf-match-navigation" role="group" aria-label="PDF match navigation"><button class="find-button" type="button" data-pdf-match="previous" aria-label="Previous PDF match" disabled>Previous</button><button class="find-button" type="button" data-pdf-match="next" aria-label="Next PDF match" disabled>Next</button></span><span id="module-character-count">${d.text.length.toLocaleString('en-US')} characters</span></div></section>`;
  }
  function documentPreview(){
    const entry=previews.values().next().value;if(!entry)return '';
    const image=entry.thumbnail?`<img src="data:image/png;base64,${esc(entry.thumbnail)}" alt="First page of the selected PDF">`:'';
    return `<section class="document-preview"><div class="section-caption"><span>${image?'First page':'Source PDF'}</span><a href="${entry.url}" target="_blank" rel="noopener noreferrer">Open original</a></div>${image}</section>`;
  }
  function uploadPanel(){
    const files=data.pdf.files;
    return `<section class="upload-panel"><div class="section-caption"><span>Source document</span><span>Text PDFs</span></div><div class="drop-zone" id="document-dropzone"><input id="pdf-files" type="file" accept="application/pdf,.pdf" multiple hidden><span class="upload-symbol">${icon('upload')}</span><div><h2>${files.length?`${files.length} ${files.length===1?'file':'files'} selected`:'Bring your source material.'}</h2><p>Drop a PDF here, or <button class="inline-button" type="button" data-module-action="browse">browse files</button></p><span class="upload-hint">Up to 10 PDFs, 20 MiB each. Processing stays on this device.</span></div></div>${documentPreview()}${files.length?`<ul class="selected-files">${files.map((file,i)=>`<li>${icon('document')}<div><strong>${esc(file.name)}</strong><span>${file.size<1048576?(file.size/1024).toFixed(1)+' KB':(file.size/1048576).toFixed(1)+' MB'} · selected locally</span></div><button class="icon-btn" type="button" data-remove-file="${i}" aria-label="Remove ${esc(file.name)}">${icon('close')}</button></li>`).join('')}</ul>`:''}<div class="upload-caption"><span>Only selectable text can be read.</span><button class="module-button secondary" type="button" data-module-action="extract" ${!files.length||data.pdf.status==='loading'?'disabled':''}>Extract</button></div></section>`;
  }
  function controls(){
    const d=data.pdf;
    return `<form class="capture-controls" id="module-search-form" role="search"><div class="module-query-wrap">${icon('search')}<input id="module-query" type="search" value="${esc(d.query)}" aria-label="Search PDF extracted text only" placeholder="Find a word or phrase in extracted text..." autocomplete="off" maxlength="500"></div><button type="submit" class="module-button primary">Search</button><span class="control-divider"></span><button type="button" class="module-button secondary" data-module-action="save" ${!d.text.trim()?'disabled':''}>${icon('save')}Save as Note</button>${window.BBBBackend?.savePDFs?`<button type="button" class="module-button secondary" data-module-action="save-pdf" ${d.savingPDF||d.status==='loading'||!window.BBBBackend.pendingPDFCount()?'disabled':''}>Save PDF to Search</button>`:''}<button type="button" class="module-button secondary" data-module-action="clear">Clear</button></form><p id="module-error" class="module-error" role="alert" ${!d.error?'hidden':''}>${esc(d.error)}</p>`;
  }
  function progressMarkup(progress={}){
    return `<div class="pdf-live-progress">${esc(progress.file_name||'Reading PDF')} <progress max="${progress.file_count||1}" value="${(progress.file_index||1)-1}"></progress> <button type="button" class="find-button" data-module-action="cancel-extract">Cancel</button></div>`;
  }
  function renderModule(){
    const tool=tools.pdf,d=data.pdf;
    $('#content').innerHTML=`<div class="capture-screen" data-active-module="pdf"><div class="module-breadcrumb"><button type="button" data-id="canvas">Idea Map</button><span>/</span><span>PDF</span></div><header class="module-heading"><div class="module-title-icon">${icon(tool.icon)}</div><div><div class="module-eyebrow">DOCUMENT CAPTURE</div><h1>${tool.title}</h1><p>${tool.description}</p></div><span class="module-preview-badge">Local PDF</span></header>${uploadPanel()}${controls()}<div class="capture-state" role="status" aria-live="polite" data-state="${d.status}" ${d.message?'':'hidden'}>${esc(d.message)}${d.status==='loading'&&window.BBBBackend?progressMarkup(d.progress):''}</div>${outputPanel()}<div class="module-bottom-note">${icon('layers')}<span>Save the original PDF to Search or turn the text into a note.</span>${d.savedId?`<button class="inline-button" data-id="${d.savedId}">Open saved note</button>`:''}</div></div>`;
    window.BBBBackend?.decorate?.();
    highlightModule();$('#status-right').textContent='PDF · local workspace';
  }
  function syncMatchControls(result){
    const el=$('#module-match-count'),d=data.pdf;
    if(el)el.textContent=d.mode==='markdown'?'Switch to Preview to navigate matches':d.searchQuery?(result.total?`${result.index+1} of ${result.total} matches · highlighted in red`:'0 matches in extracted text'):'Search extracted text only';
    document.querySelectorAll('[data-pdf-match]').forEach(button=>{button.disabled=result.total===0;});
  }
  function highlightModule(){
    if(moduleKind()!=='pdf'){pdfMatches.update([], '');return;}
    syncMatchControls(pdfMatches.update(data.pdf.mode==='preview'?$('#module-note'):null,data.pdf.searchQuery));
  }
  renderRight=function(){
    if(!moduleKind()){sourceRight();BBBEnglish.apply($('#right-panel'));return;}
    $('#right-title').textContent='Capture context';
    $('#right-content').innerHTML=`<div class="right-body module-context"><div class="right-section"><h4>DOCUMENT WORKFLOW</h4><ol class="capture-workflow">${['Upload','Extract','Markdown','Save','Idea Map'].map((step,i)=>`<li class="${i===0?'current':''}"><span class="step-node">${i===0?icon('upload'):'<span></span>'}</span><div><strong>${step}</strong><small>${['Text PDF','Read embedded text','Review and refine','Save to your vault','Keep your context'][i]}</small></div></li>`).join('')}</ol></div><div class="right-section"><h4>LOCAL READER</h4><div class="integration-item"><strong>PyMuPDF</strong><span>PDF text extraction</span><small>Installed</small></div></div><div class="right-section"><h4>SEARCH SCOPE</h4><p class="right-hint">Search only the extracted text in this PDF workspace. Saved notes and other files are not searched.</p><p class="context-empty">Save explicitly to add this content to BlackBoxBrain.</p></div></div>`;
    window.BBBBackend?.decorateContext?.('pdf');
  };
  render=function(){
    syncRail();
    if(moduleKind()){renderSidebar();renderTabs();renderModule();renderRight();$('#status-left').textContent='Idea Map / PDF · BlackBoxBrain';}
    else{sourceRender();BBBEnglish.apply($('#app'));}
  };
  function toast(message,noteId){
    const el=$('#module-toast');el.innerHTML=`${icon('check')}<span>${esc(message)}</span>${noteId?`<button class="inline-button" data-id="${noteId}">Open note</button>`:''}<button type="button" class="icon-btn" data-module-action="dismiss-toast" aria-label="Dismiss message">${icon('close')}</button>`;el.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>{el.hidden=true;},6000);
  }
  function selectFiles(files){
    if(data.pdf.status==='loading'||data.pdf.savingPDF||window.BBBBackend.readingPDFs()){data.pdf.error='Cancel the current extraction before changing documents.';renderModule();return;}
    const d=data.pdf, incoming=Array.from(files);
    if(!incoming.length)return;
    if(incoming.some(f=>!f.size||f.size>20*1024*1024||!(/\.pdf$/i.test(f.name)||f.type==='application/pdf'))||d.files.length+incoming.length>10){
      d.error='Choose up to 10 non-empty PDFs, at most 20 MiB each.';renderModule();return;
    }
    window.BBBBackend.selectFiles(incoming);
    for(const f of incoming){
      const key=uid();
      previews.set(key,{url:URL.createObjectURL(new Blob([f],{type:'application/pdf'})),type:'application/pdf'});
      d.files.push({key,name:f.name,size:f.size});
    }
    d.error='';d.status='ready';d.message='Choose Extract to read the selected PDFs.';renderModule();
  }
  function save(){
    const d=data.pdf;if(!d.text.trim())return;
    const folder=sourceNote('canvas')?.folder||folders.at(-1),id=uid();
    const provenance={type:'pdf',engines:d.extraction?.engines||[]};
    notes.push({id,folder,title:`PDF · ${d.files[0]?.name||'Knowledge capture'}`,kind:'note',favorite:false,provenance,html:`<p style="color:var(--muted)">Text extracted from a local PDF</p>${markdown(d.text)}`});
    d.savedId=id;renderSidebar();renderModule();renderRight();toast('Saving note…');window.BBBBackend.persist().then(()=>toast('Saved to encrypted workspace.',id)).catch(error=>toast('Not saved: '+error.message,id));
  }
  async function liveExtract(d){
    const task=++d.task;d.status='loading';d.error='';d.text='';d.mode='preview';d.extraction=null;d.progress={};d.message='Reading PDF text locally…';renderModule('pdf');
    try{const result=await window.BBBBackend.extract();if(task!==d.task)return;const first=previews.values().next().value;if(first)first.thumbnail=result.thumbnail;d.extraction=result;d.text=result.text;d.mode='preview';d.status=result.partial?'partial':'success';d.error=result.error||'';d.message=result.cancelled?(d.text.trim()?'Extraction cancelled. Completed text is preserved.':'Extraction cancelled before any text was extracted.'):result.partial?'Partial extraction. Completed text is preserved; review the reported errors.':'Extracted using '+result.engines.join(', ')+'. Files were not sent to cloud AI.';}
    catch(error){if(task!==d.task)return;d.status=d.text.trim()?'partial':'error';d.error=error.message;d.message=d.text.trim()?'Extraction incomplete. Already extracted text is preserved.':'Extraction failed.';}
    if(moduleKind()==='pdf')renderModule();
  }
  window.addEventListener('bbb-pdf-progress',event=>{
    const d=data.pdf;if(d.status!=='loading')return;
    const info=event.detail;d.progress=info;
    if(moduleKind()!=='pdf')return;
    const host=document.querySelector('.capture-state');
    if(host)host.innerHTML=progressMarkup(info);
  });
  document.addEventListener('submit',event=>{
    if(event.target.id==='note-find-form'){event.preventDefault();activeQuery=$('#note-find-query').value;highlightNote();return;}
    if(event.target.id!=='module-search-form')return;event.preventDefault();if(!moduleKind())return;const d=data.pdf;
    d.query=$('#module-query').value.trim();d.error='';
    d.searchQuery=d.query;
    if(!d.text.trim()&&d.query)d.error='Extract PDF text first.';
    d.mode='preview';renderModule();
  });
  document.addEventListener('click',event=>{
    const clear=event.target.closest('[data-module-action="clear-note-search"]');if(clear){activeQuery='';$('#note-find-query').value='';highlightNote();return;}
    const dismiss=event.target.closest('[data-module-action="dismiss-toast"]');if(dismiss){$('#module-toast').hidden=true;return;}
    if(!moduleKind())return;const d=data.pdf;
    const match=event.target.closest('[data-pdf-match]');if(match){syncMatchControls(pdfMatches.step(match.dataset.pdfMatch==='previous'?-1:1));return;}
    const mode=event.target.closest('[data-module-view]');if(mode){d.mode=mode.dataset.moduleView;renderModule();document.querySelector(`[data-module-view="${d.mode}"]`).focus();return;}
    const remove=event.target.closest('[data-remove-file]');if(remove){if(d.status==='loading'||d.savingPDF)return;window.BBBBackend.removeFile(Number(remove.dataset.removeFile));const removed=d.files.splice(Number(remove.dataset.removeFile),1)[0];const preview=previews.get(removed?.key);if(preview){URL.revokeObjectURL(preview.url);previews.delete(removed.key);}renderModule();return;}
    switch(event.target.closest('[data-module-action]')?.dataset.moduleAction){
      case 'clear':if(d.savingPDF)break;window.BBBBackend.clearFiles();d.task++;d.text='';d.query='';d.searchQuery='';d.error='';d.status='empty';d.message='Workspace cleared.';d.savedId=null;d.files=[];for(const entry of previews.values())URL.revokeObjectURL(entry.url);previews.clear();renderModule();renderRight();break;
      case 'extract':if(d.files.length&&!d.savingPDF&&d.status!=='loading')void liveExtract(d);break;
      case 'cancel-extract':void window.BBBBackend.cancelExtraction().catch(error=>{d.error=error.message;renderModule();});d.message='Cancelling extraction…';break;
      case 'browse':$('#pdf-files').click();break;
      case 'save-pdf':{
        if(d.savingPDF||d.status==='loading'||!window.BBBBackend?.pendingPDFCount())break;
        d.savingPDF=true;renderModule();
        const epoch=d.task;
        void window.BBBBackend.savePDFs().then(result=>{
          if(result.saved)window.dispatchEvent(new Event('bbb-pdf-library-changed'));
          if(epoch===d.task){
            d.error=result.error||'';
            if(result.saved)toast(result.saved===1?'PDF and page text saved to Search.':result.saved+' PDFs saved to Search.');
          }
        }).catch(error=>{if(epoch===d.task)d.error=error.message;})
          .finally(()=>{d.savingPDF=false;if(epoch===d.task&&moduleKind()==='pdf')renderModule();});
        break;
      }
      case 'save':save();break;
    }
  });
  document.addEventListener('input',event=>{
    if(event.target.id==='side-search'){activeQuery=state.search;scheduleGlobalSearch();return;}
    if(event.target.id==='note-find-query'){activeQuery=event.target.value;clearTimeout(highlightTimer);highlightTimer=setTimeout(highlightNote,90);return;}
    if(event.target.id==='note-editor'){
      const n=sourceNote(state.active),copy=event.target.cloneNode(true);BBBSearch.clean(copy);if(n)n.html=copy.innerHTML;
      clearTimeout(highlightTimer);highlightTimer=setTimeout(highlightNote,90);return;
    }
    if(!moduleKind())return;
    if(event.target.id==='module-query')data.pdf.query=event.target.value;
    if(event.target.id==='module-markdown'){
      data.pdf.text=event.target.value;$('#module-character-count').textContent=event.target.value.length.toLocaleString('en-US')+' characters';
      document.querySelector('[data-module-action="save"]').disabled=!event.target.value.trim();
    }
  });
  document.addEventListener('change',event=>{if(event.target.id==='pdf-files')selectFiles(event.target.files);});
  document.addEventListener('dragover',event=>{const zone=event.target.closest('#document-dropzone');if(zone){event.preventDefault();zone.classList.add('drag-over');}});
  document.addEventListener('dragleave',event=>{const zone=event.target.closest('#document-dropzone');if(zone&&!zone.contains(event.relatedTarget))zone.classList.remove('drag-over');});
  document.addEventListener('drop',event=>{if(event.target.closest('#document-dropzone')){event.preventDefault();selectFiles(event.dataTransfer.files);}});
  // Virtual tools must never enter the original note deletion/rename menu.
  document.addEventListener('contextmenu',event=>{const target=event.target.closest('[data-id],[data-tab]');if(target&&note(target.dataset.id||target.dataset.tab)?.kind==='module'){event.preventDefault();event.stopImmediatePropagation();}},{capture:true});
  window.BBBModules={open:kind=>{if(kind==='pdf')navigate(virtualNotes.pdf.id);},clearDrafts(){const toast=$('#module-toast');if(toast){toast.hidden=true;toast.replaceChildren();}const d=data.pdf;d.task++;d.text='';d.query='';d.searchQuery='';d.extraction=null;d.files=[];d.savedId=null;d.status='empty';d.error='';d.message='';for(const entry of previews.values())URL.revokeObjectURL(entry.url);previews.clear();pdfMatches.update([], '');}};
  render();
})();
