/* Local note body import. Untrusted HTML stays in an inert template until allowlisted. */
(()=>{
  const limit=1024*1024, maxNodes=12000;
  const fence=/^ {0,3}(`{3,}|~{3,})[ \t]*([^\s`~]*)[^\n]*$/;
  function checkSize(text){
    if(text.length>limit||new TextEncoder().encode(text).length>limit)throw Error('Choose a smaller selection or file (1 MiB maximum).');
  }
  function block(parent,tag,text){
    const el=document.createElement(tag);
    parent.append(el);
    if(text!==undefined)el.textContent=text;
    return el;
  }
  function inline(parent,line){
    let pos=0,count=0;
    for(const m of line.matchAll(/(`)([^`]+)`|(\*\*)([^*]+)\*\*/g)){
      if(++count>maxNodes)throw Error('Too much formatting. Choose a smaller selection.');
      parent.append(line.slice(pos,m.index));
      block(parent,m[1]?'code':'strong',m[2]||m[4]);
      pos=m.index+m[0].length;
    }
    parent.append(line.slice(pos));
  }
  function setLanguage(pre,hint){
    const mode=BBBCode.language(hint?.toLowerCase());
    pre.dataset.codeMode=mode==='text'&&hint!=='text'?'auto':mode;
  }
  function markdown(root,text){
    let marker='',code=[],list=null,pre;
    for(const line of text.split('\n')){
      const m=line.match(fence);
      if(marker){
        if(m&&m[1][0]===marker[0]&&m[1].length>=marker.length&&line.trim()===m[1]){
          block(pre,'code',code.join('\n'));marker='';code=[];
        }else code.push(line);
        continue;
      }
      const item=line.match(/^\s*([-*+]|\d{1,8}\.)\s+(.+)/);
      if(item){
        const tag=item[1].endsWith('.')?'ol':'ul';
        if(list?.localName!==tag)list=block(root,tag);
        inline(block(list,'li'),item[2]);continue;
      }
      list=null;
      if(m){marker=m[1];pre=block(root,'pre');setLanguage(pre,m[2]);continue;}
      const h=line.match(/^(#{1,6}|>)\s+(.*)/);
      if(!line)block(block(root,'p'),'br');
      else inline(block(root,h?(h[1]==='>'?'blockquote':'h'+h[1].length):'p'),h?h[2]:line);
    }
    if(marker)block(pre,'code',code.join('\n'));
  }
  function budget(root){
    if(root.querySelectorAll('*').length>maxNodes)throw Error('Too much formatting. Use a smaller selection or plain text.');
  }
  function rich(root,html){
    const t=document.createElement('template');t.innerHTML=html;
    const source=t.content;
    budget(source);
    source.querySelectorAll('script,style,svg,math,iframe,object,embed,template,noscript,button,input,textarea,select,link,meta,title,[hidden],[aria-hidden="true"]').forEach(el=>el.remove());
    // Chat providers commonly wrap the whole answer in article/section elements.
    for(const el of source.querySelectorAll('article,section,main,aside,header,footer,figure,figcaption,details,summary,dl,dt,dd,form,time,small,label,abbr,cite')){
      const wrapper=source.ownerDocument.createElement(el.matches('time,small,label,abbr,cite')?'span':'div');
      wrapper.style.cssText=el.getAttribute('style')||'';
      while(el.firstChild)wrapper.append(el.firstChild);
      el.replaceWith(wrapper);
    }
    for(const el of source.querySelectorAll('*')){
      if(el.localName.includes('-'))el.replaceWith(...el.childNodes);
    }
    for(const pre of source.querySelectorAll('pre')){
      const code=pre.querySelector('code');
      const hint=pre.dataset.codeMode||code?.dataset.language||pre.dataset.language||
        ((code?.className||'')+' '+pre.className).match(/(?:^|\s)lang(?:uage)?-([\w+-]+)/i)?.[1];
      setLanguage(pre,hint);
      // Merge sibling code runs without dropping text before or after them.
      const body=source.ownerDocument.createElement('code');
      while(pre.firstChild)body.append(pre.firstChild);
      pre.append(body);
      for(const br of body.querySelectorAll('br'))br.replaceWith('\n');
      for(const row of body.querySelectorAll('div,p'))if(row.nextSibling)row.after('\n');
      // Do not let formatting markup inside code introduce active links or images.
      for(const el of [...body.querySelectorAll(':not(span):not(font)')].reverse()){
        if(el.hasAttribute('style')){
          const run=source.ownerDocument.createElement('span');
          run.style.cssText=el.getAttribute('style');
          while(el.firstChild)run.append(el.firstChild);
          el.replaceWith(run);
        }else el.replaceWith(...el.childNodes);
      }
    }
    t.innerHTML=BBBBackend.cleanImportedHTML(t.innerHTML);
    root.append(t.content);
  }
  function parse(format,input){
    checkSize(input);
    let text=input.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n');
    const root=document.createDocumentFragment();
    if(format==='json'){
      let data;
      try{data=JSON.parse(text);}catch{throw Error('Invalid JSON. Choose a BlackBoxBrain note export.');}
      if(data?.schema!=='blackboxbrain.note'||data.version!==1||data.note?.kind!=='note'||typeof data.note.html!=='string')
        throw Error('Expected a BlackBoxBrain v1 note export.');
      text=data.note.html;format='html';
    }
    if(format==='html')rich(root,text);
    else if(format==='md'){
      if(text.split('\n',maxNodes+1).length>maxNodes)throw Error('Too many lines. Choose a smaller selection.');
      markdown(root,text);
    }else{
      const p=block(root,'div');
      for(const line of text.split('\n')){
        if(p.childNodes.length>2*maxNodes)throw Error('Too many lines. Choose a smaller selection.');
        if(p.hasChildNodes())block(p,'br');
        p.append(document.createTextNode(line));
      }
    }
    if(!root.textContent.trim()&&!root.querySelector('img'))throw Error('No supported content. Try copying the text directly.');
    budget(root);
    root.querySelectorAll('pre').forEach(BBBCode.decorate);
    budget(root);
    return root;
  }
  function clipboard(data){
    const html=data.getData('text/html'),text=data.getData('text/plain');
    const fenced=/^ {0,3}(?:`{3,}|~{3,})/m.test(text);
    if(html&&(!fenced||/<pre[\s>]/i.test(html)))return {format:'html',input:html,text};
    return {format:'md',input:text,text,fenced};
  }
  function insertAtCursor(editor,fragment){
    const selection=window.getSelection();
    const range=selection.rangeCount?selection.getRangeAt(0):null;
    const last=fragment.lastChild;
    if(!range||!editor.contains(range.commonAncestorContainer)){editor.append(fragment);}
    else{
      range.deleteContents();
      const parent=range.startContainer.nodeType===3?range.startContainer.parentElement:range.startContainer;
      const line=parent.closest('p,h1,h2,h3,h4,h5,h6,blockquote,div');
      if(line&&editor.contains(line)&&fragment.querySelector('p,pre,div,ul,ol,table,blockquote,h1,h2,h3,h4,h5,h6')){
        const tail=range.cloneRange();tail.setEnd(line,line.childNodes.length);
        const after=line.cloneNode(false);
        if(line.lastChild)after.append(tail.extractContents());
        line.after(fragment);
        if(after.textContent||after.querySelector('img,hr,table,pre,br+br'))last.after(after);
        if(!line.textContent&&!line.querySelector('img,hr,table,pre,br+br'))line.remove();
      }else range.insertNode(fragment);
    }
    const next=document.createRange();next.setStartAfter(last);next.collapse(true);
    selection.removeAllRanges();selection.addRange(next);
    BBBEditorTools.commit();
  }
  BBBBackend.pasteNote=(event,editor)=>{
    const data=clipboard(event.clipboardData);
    if(data.format!=='html'&&!data.fenced)return;
    event.preventDefault();event.stopImmediatePropagation();
    if(window.getSelection()?.anchorNode?.parentElement?.closest('#note-editor pre')){
      if(data.text)document.execCommand('insertText',false,data.text);
      return;
    }
    try{
      const fragment=parse(data.format,data.input);
      insertAtCursor(editor,fragment);
    }
    catch(error){alert(error.message+' You can use Document → Import to preview or paste as text.');}
  };

  document.addEventListener('click',event=>{
    if(!event.target.closest('#note-import-button'))return;
    const editor=document.querySelector('#note-editor'),id=state.active;
    if(!editor||document.querySelector('#note-import'))return;
    const dialog=document.createElement('dialog');
    dialog.id='note-import';dialog.setAttribute('aria-labelledby','import-heading');
    dialog.innerHTML=`<h2 id="import-heading">Import into note</h2>
      <p>Paste a chat selection or open a file up to 1 MiB. Only the note body is added.</p>
      <textarea autofocus rows="2" aria-label="Paste chat here" spellcheck="false" placeholder="Paste here with Ctrl+V"></textarea>
      <div class="import-options"><input type="file" aria-label="Open note file" accept=".md,.markdown,.txt,.htm,.html,.json">
        <select aria-label="Preview format" disabled><option value="html">Rich text</option><option value="md">Markdown</option><option value="txt">Plain text</option><option value="json">Note JSON</option></select></div>
      <p role="status">Preview · Colors depend on the source. No AI request is made.</p>
      <article class="note-editor" aria-label="Import preview" tabindex="0"></article>
      <footer><button class="find-button" type="button">Cancel</button><button type="button" class="find-button" disabled>Append to note</button></footer>`;
    const field=dialog.querySelector('textarea'),file=dialog.querySelector('input'),choice=dialog.querySelector('select');
    const preview=dialog.querySelector('article'),status=dialog.querySelector('[role=status]'),[cancel,append]=dialog.querySelectorAll('button');
    let source=null,serial=0;
    function reset(message){
      preview.replaceChildren();append.disabled=true;status.textContent=message;
    }
    function show(){
      reset('');
      try{
        const fmt=choice.value;
        preview.append(parse(fmt,fmt===source.format?source.input:source.text));
        preview.querySelectorAll('a').forEach(link=>link.tabIndex=-1);
        append.disabled=false;
        const count=preview.querySelectorAll('pre').length;
        status.textContent='Preview · '+count+' code block'+(count===1?'':'s')+' · Review before appending.';
      }catch(error){status.textContent=error.message;}
    }
    function load(data){
      source=data;
      for(const opt of choice.options)opt.disabled=opt.value!==data.format&&(!data.text||!['txt','md'].includes(opt.value));
      choice.value=data.format;choice.disabled=!data.text;show();
    }
    function close(){
      serial++;source=null;field.value='';file.value='';preview.replaceChildren();
      document.removeEventListener('bbb-map-workspace-locked',close);
      dialog.close();dialog.remove();
    }
    field.addEventListener('paste',e=>{
      if(!e.clipboardData)return;
      e.preventDefault();serial++;file.value='';
      const data=clipboard(e.clipboardData);field.value=data.text||'';
      load(data);
    });
    field.addEventListener('input',()=>{serial++;file.value='';load({format:'md',input:field.value,text:field.value});});
    file.addEventListener('change',async()=>{
      const f=file.files[0];if(!f)return;
      const request=++serial;
      reset('Reading file…');source=null;field.value='';choice.disabled=true;
      try{
        const ext=f.name.split('.').pop().toLowerCase();
        if(!['md','markdown','txt','htm','html','json'].includes(ext))throw Error('Choose a Markdown, TXT, HTML or BlackBoxBrain JSON file.');
        if(f.size>limit)throw Error('Choose a file up to 1 MiB.');
        const bytes=await f.arrayBuffer();
        if(request!==serial||!dialog.open)return;
        const input=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
        const format=ext==='markdown'?'md':ext==='htm'?'html':ext;
        load({format,input,text:['md','txt'].includes(format)?input:''});
      }catch(error){if(request===serial)reset(error instanceof TypeError?'Use a UTF-8 file.':error.message);}
    });
    choice.onchange=show;cancel.onclick=close;
    dialog.oncancel=e=>{e.preventDefault();close();};
    dialog.onclose=()=>{if(dialog.isConnected)close();};
    document.addEventListener('bbb-map-workspace-locked',close);
    append.onclick=()=>{
      if(!editor.isConnected||id!==state.active||append.disabled){close();return;}
      preview.querySelectorAll('a').forEach(link=>link.removeAttribute('tabindex'));
      const body=block(editor,'div');
      while(preview.firstChild)body.append(preview.firstChild);
      BBBEditorTools.commit();close();editor.focus();body.scrollIntoView({block:'nearest'});
      void BBBBackend.persist().catch(()=>{
        if(editor.isConnected)alert('Content added but not saved. Check the status bar before leaving the note.');
      });
    };
    document.body.append(dialog);dialog.showModal();
  });
})();

