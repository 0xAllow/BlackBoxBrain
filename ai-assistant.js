/* Authenticated assistant UI. Provider credentials remain on the backend. */
(() => {
  const q=selector=>document.querySelector(selector),t=BBBEnglish.text;
  const glyphs={chat:'M4 4h16v12H9l-5 4z M8 8h8 M8 12h5',expand:'M4 9V4h5 M20 9V4h-5 M4 15v5h5 M20 15v5h-5',collapse:'m15 6-6 6 6 6',send:'m4 4 17 8-17 8 3-8z M7 12h14',stop:'M6 6h12v12H6z',history:'M4 5v5h5 M4 10a8 8 0 1 1 1 8 M12 7v5l3 2'};
  const svg=name=>glyphs[name]?`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${glyphs[name]}"/></svg>`:icon(name);
  const tasks={
    'Ask AI':{icon:'spark',hint:'Explore your knowledge',prompt:'What should I explore in this context?'},
    Summarize:{icon:'list',hint:'Keep the important parts',prompt:'Summarize the key ideas in the selected context.'},
    Explain:{icon:'help',hint:'Make an idea clearer',prompt:'Explain this context in plain English, with an example.'},
    'Find Connections':{icon:'link',hint:'See how ideas relate',prompt:'Suggest connections between the selected notes and ideas.'},
    'Improve Writing':{icon:'text',hint:'Refine without losing your voice',prompt:'Suggest improvements to clarity and structure without changing my meaning.'},
    'Generate Notes':{icon:'note',hint:'Start a structured draft',prompt:'Draft a structured Markdown note using this context.'},
    'Compare Sources':{icon:'files',hint:'Look at sources side by side',prompt:'Compare the selected sources, including differences and open questions.'}
  };
  const contextTypes=['Current Note','Selected Text','PDF Extracted Text','Idea Map','All Saved Notes','No Context'];
  const api=window.BBBBackend;let modelConfigs=[],modelStatus={},chosenModel='',loaded=false,loading=null,epoch=0,sending=false,lastActive=null;
  const chats=[];let activeId='',task='Ask AI',mode='Auto',selected=new Set(['Current Note']),excluded=new Set();
  let selectedText=null,pdf=null,job=null,pendingInsert=null,historyOpen=false,pageEnd=null,width=440,resize=null;
  const PAGE=24;
  const currentChat=()=>chats.find(chat=>chat.id===activeId);
  const workspace=q('.workspace');
  const rail=document.createElement('button');rail.className='ribbon-btn';rail.id='ai-assistant-button';rail.title='AI Assistant';rail.setAttribute('aria-label','AI Assistant');rail.setAttribute('aria-controls','ai-assistant');rail.setAttribute('aria-expanded','false');rail.innerHTML=svg('chat');
  q('[data-rail-module="pdf"]').after(rail);
  const panel=document.createElement('aside');panel.id='ai-assistant';panel.className='ai-assistant';panel.hidden=true;panel.setAttribute('aria-label','AI Assistant');
  panel.innerHTML=`
    <div class="ai-grip" role="separator" tabindex="0" aria-label="Resize AI Assistant" aria-orientation="vertical" aria-valuemin="340" aria-valuemax="720" aria-valuenow="440"></div>
    <div class="ai-compact"><button class="icon-btn" data-ai-action="restore" aria-label="Expand AI Assistant">${svg('chat')}</button><button class="ai-compact-label" data-ai-action="restore">AI Assistant</button></div>
    <header class="ai-header"><span class="ai-mark">${svg('spark')}</span><div class="ai-heading"><h2>AI Assistant</h2><small>Your knowledge, in conversation.</small></div><div class="ai-header-tools">
      <button class="icon-btn" data-ai-action="history" title="Conversation history" aria-label="Conversation history" aria-expanded="false">${svg('history')}</button>
      <button class="icon-btn" data-ai-action="new" title="New chat" aria-label="New chat">${svg('plus')}</button>
      <button class="icon-btn" data-ai-action="expand" title="Expand workspace" aria-label="Expand assistant workspace" aria-pressed="false">${svg('expand')}</button>
      <button class="icon-btn" data-ai-action="collapse" title="Collapse panel" aria-label="Collapse AI Assistant">${svg('collapse')}</button>
      <button class="icon-btn" data-ai-action="close" title="Close assistant" aria-label="Close AI Assistant">${svg('close')}</button>
    </div></header>
    <div class="ai-model-bar"><div class="ai-model-label"><label><span class="sr-only">Assistant model</span><select id="ai-model-select" aria-label="Assistant model"><option value="">Default model</option></select></label><strong id="ai-model-name" hidden>Provider — · Model —</strong><span class="ai-connection">Inference unverified</span></div><button class="ai-settings-link" data-ai-action="settings" title="Open Models & Processing AI. Reasoning controls require verified model capabilities.">Model settings ${svg('forward')}</button></div>
    <label class="ai-reasoning" hidden>Reasoning effort <select id="ai-reasoning" aria-label="Reasoning effort"></select></label>
    <div class="ai-routing"><div class="ai-modes" role="group" aria-label="AI routing mode">${['Local','Cloud','Auto'].map(value=>`<button type="button" data-ai-mode="${value}" aria-pressed="${value===mode}">${value}</button>`).join('')}</div><span class="ai-preview-tag">Review before sending</span></div>
    <div class="ai-main"><section class="ai-history" aria-label="Conversation history" hidden><div class="ai-history-top"><strong>Conversations</strong><button class="icon-btn" data-ai-action="history" aria-label="Close conversation history">${svg('close')}</button></div><label class="ai-search">${svg('search')}<input id="ai-chat-search" type="search" placeholder="Search chats…" aria-label="Search chats"></label><div class="ai-history-list"></div><p class="ai-hint">Conversations are encrypted and restored after unlocking.</p></section><div class="ai-conversation"><div id="ai-thread" class="ai-thread" role="region" aria-label="Conversation" tabindex="0"></div>
    <details class="ai-context"><summary aria-label="Select and review context">${svg('layers')}<span class="ai-context-summary"><strong>Context</strong><small id="ai-context-summary"></small></span>${svg('forward')}</summary><div class="ai-context-body"></div></details>
    <form class="ai-composer" id="ai-chat-form"><div class="ai-task-row"><label>Action <select id="ai-task" aria-label="Assistant action">${Object.keys(tasks).map(name=>`<option>${name}</option>`).join('')}</select></label><button type="button" class="ai-clear" data-ai-action="clear">Clear conversation</button></div><div class="ai-input-wrap"><textarea id="ai-prompt" rows="2" maxlength="4000" aria-label="Message AI Assistant" placeholder="Ask a question. Bring your own context."></textarea><div class="ai-input-footer"><span>Enter to send · Shift + Enter for a new line</span><button class="ai-send" id="ai-send" type="submit">Send ${svg('send')}</button><button class="ai-send ai-stop" type="button" data-ai-action="stop" hidden>${svg('stop')}Stop</button></div></div><div class="ai-metrics"><span id="ai-context-size"></span><span>API tokens: not reported yet</span></div><p class="ai-feedback" id="ai-feedback" role="status" aria-live="polite">Select a model and review context before sending.</p></form></div></div>`;
  workspace.append(panel);
  const insert=document.createElement('dialog');insert.className='ai-insert-dialog';insert.setAttribute('aria-labelledby','ai-insert-title');insert.innerHTML='<form method="dialog"><h2 id="ai-insert-title">Insert this AI response?</h2><p>This appends AI-generated content to the selected note. Review the response and sources before confirming. Your existing text is preserved.</p><label>Destination note<select id="ai-insert-note" class="property-input"></select></label><pre id="ai-insert-preview"></pre><footer><button class="module-button secondary" value="cancel">Cancel</button><button class="module-button primary" value="insert">Insert draft</button></footer></form>';
  document.body.append(insert);
  const review=document.createElement('dialog');review.className='ai-insert-dialog';review.setAttribute('aria-labelledby','ai-review-title');
  review.innerHTML=`<form method="dialog"><h2 id="ai-review-title">Review what the AI will see</h2><p id="ai-review-target" role="status" aria-live="polite"></p><label>Remove exact text (one phrase per line, matches case)<textarea id="ai-review-redact" class="property-input" rows="2" maxlength="16000" autocomplete="off"></textarea></label><p class="ai-hint">To remove a whole source, cancel and uncheck it in Context. Review the final text for secrets written in a different way.</p><label><input id="ai-review-history" type="checkbox" checked> Include related conversation history</label><div><button type="button" class="module-button secondary" id="ai-review-update">Update preview</button> <button type="button" class="module-button secondary" id="ai-review-local">Use local only</button></div><div id="ai-review-messages" role="region" aria-label="Exact model input" tabindex="0" style="max-height:28vh;overflow:auto"></div><footer><button class="module-button secondary" value="cancel">Cancel</button><button type="button" class="module-button primary" id="ai-review-send" disabled>Send reviewed text</button></footer></form>`;
  document.body.append(review);
  const reviewField=id=>review.querySelector('#ai-review-'+id);
  function reviewRequest(chatId,body,generation){
    return new Promise(resolve=>{
      const target=reviewField('target'), redactions=reviewField('redact'), history=reviewField('history'), messages=reviewField('messages'), ok=reviewField('send');
      const refreshButton=reviewField('update'), localButton=reviewField('local');
      let version=0,token=null,attemptMode=body.mode,configuration=body.configuration_id,reasoning=body.reasoning;
      const invalidate=()=>{version++;token=null;ok.disabled=true;messages.replaceChildren();};
      const changed=()=>{invalidate();target.textContent='Review options changed. Update the preview before sending.';};
      async function refresh(){
        invalidate();const stamp=version;target.textContent=attemptMode==='Local'?'Preparing local-only preview...':'Preparing preview...';
        const terms=redactions.value.split(/\r?\n/).filter(term=>term.trim());
        try{
          const next=await api.request('/api/assistant/chats/'+chatId+'/preview',{method:'POST',data:{...body,mode:attemptMode,configuration_id:configuration,reasoning,redactions:terms,omit_history:!history.checked}});
          if(stamp!==version||generation!==epoch||!review.open)return;
          target.textContent=next.target.kind+' · '+next.target.provider+' / '+next.target.model+' · '+next.target.endpoint+(next.target.agent?' — External agent. May run tools or forward content to cloud services.':next.target.provider==='OpenRouter'?' — Requests may be forwarded to other providers.':next.target.kind==='Local'?' — Check that the local service stays offline.':'');
          for(const [index,message] of next.messages.entries()){
            const wrapper=document.createElement('details'), title=document.createElement('summary'), text=document.createElement('pre');
            const final=index===next.messages.length-1;
            wrapper.open=final;title.textContent=final?'Your request and source excerpts':index===0?'System instructions':'History: '+message.role;
            text.style.whiteSpace='pre-wrap';text.style.overflowWrap='anywhere';text.textContent=message.content;
            wrapper.append(title,text);messages.append(wrapper);
          }
          token=next.preview_token;ok.disabled=false;
        }catch(error){if(stamp===version&&generation===epoch&&review.open)target.textContent=error.message;}
      }
      review.addEventListener('close',()=>{
        const result=review.returnValue==='send'?token:null;
        invalidate();redactions.value='';target.textContent='';ok.onclick=refreshButton.onclick=localButton.onclick=redactions.oninput=history.onchange=null;
        resolve(result);
      },{once:true});
      redactions.value='';history.checked=!selected.has('No Context')&&!selectedText?.fixed;review.returnValue='cancel';
      redactions.oninput=history.onchange=changed;refreshButton.onclick=()=>void refresh();
      localButton.onclick=()=>{attemptMode='Local';if(!modelConfigs.some(c=>c.id===configuration&&c.kind==='Local'&&c.protocol!=='hermes')){configuration=null;reasoning=undefined;}void refresh();};
      ok.onclick=()=>{if(token)review.close('send');};
      review.showModal();void refresh();
    });
  }
  function feedback(text){q('#ai-feedback').textContent=text;}
  function plain(html){const template=document.createElement('template');template.innerHTML=String(html||'').replace(/<\/(?:p|div|h[1-6]|li|pre|blockquote)>/gi,'\n');return template.content.textContent.trim();}
  // Resolve chosen IDs against live content. The server independently reads the saved versions.
  const pinned=new Map();
  function mapSource(map,root){
    const id=root?'canvas':map.id;
    const text=map.canvas.nodes.map(n=>[n.title,n.type==='image'?'':n.body].join(' ')).join('\n');
    return {key:'map:'+id,id,kind:'map',title:root?'Idea Map':map.title,text:text||' '};
  }
  function availableMaps(){
    return (window.BBBMapWorkspace?.listMaps()||[]).map((map,i)=>mapSource(map,i===0));
  }
  const picker=document.createElement('dialog');
  picker.className='ai-insert-dialog ai-picker';
  picker.setAttribute('aria-labelledby','ai-picker-title');
  picker.innerHTML='<h2 id="ai-picker-title">Add sources</h2><p>Search locally. Select sources to keep in this chat until you change chats or clear context.</p><div class="ai-picker-tools"><select class="property-input" aria-label="Source type"><option>Notes</option><option>Maps</option><option>Saved PDFs</option></select><input class="property-input" maxlength="160" type="search" placeholder="Search text or title" aria-label="Search sources"></div><p role="status"></p><div class="ai-picker-list"></div><footer><button class="module-button primary" type="button">Done</button></footer>';
  document.body.append(picker);
  const scope=picker.querySelector('select'),query=picker.querySelector('input'),hits=picker.querySelector('.ai-picker-list'),hint=picker.querySelector('[role=status]');
  let lookup=0,timer;
  function resetContext(){
    selected=new Set(['Current Note']);excluded.clear();pinned.clear();selectedText=null;renderContext();
  }
  function clearSearch(){
    clearTimeout(timer);lookup++;hits.replaceChildren();query.value='';hint.textContent='';
  }
  function lookupSources(){
    const stamp=++lookup,term=query.value.trim().toLowerCase();
    clearTimeout(timer);hits.replaceChildren();hint.textContent='Searching locally…';
    timer=setTimeout(async()=>{
      try{
        const results=[];
        if(scope.value==='Saved PDFs'){
          const response=await api.request('/api/pdfs?q='+encodeURIComponent(query.value.trim()));
          if(stamp!==lookup||!picker.open)return;
          for(const page of response.matches){
            const id=page.id+':'+page.page;
            results.push({key:'page:'+id,kind:'page',id,title:page.name+' · page '+page.page,text:page.excerpt||'Indexed page'});
          }
        }else if(scope.value==='Maps'){
          for(const m of availableMaps())if((m.title+' '+m.text).toLowerCase().includes(term))results.push(m);
        }else{
          for(const n of notes){
            if(n.kind!=='note')continue;
            if(term&&!n.title.toLowerCase().includes(term)&&!plain(n.html).toLowerCase().includes(term))continue;
            results.push({key:'note:'+n.id,id:n.id,kind:'note',title:n.title,text:n.folder});
            if(results.length>=50)break;
          }
        }
        hint.textContent=results.length?'Showing '+Math.min(results.length,50)+' results. '+(scope.value==='Saved PDFs'&&!term?'Search page text for more pages.':'Refine your query to narrow the list.'):'No matching sources.';
        for(const row of results.slice(0,50)){
          const label=document.createElement('label'),check=document.createElement('input'),title=document.createElement('span');
          title.textContent=row.title||'Untitled';check.type='checkbox';check.checked=pinned.has(row.key)&&!excluded.has(row.key);
          check.onchange=()=>{
            if(check.checked){
              selected.delete('No Context');excluded.delete(row.key);
              pinned.set(row.key,{key:row.key,id:row.id,kind:row.kind,title:row.title});
            }else{
              pinned.delete(row.key);excluded.add(row.key);
              if(!pinned.size&&!selected.size)selected.add('No Context');
            }
            renderContext();
          };
          label.append(check,title);
          if(row.kind==='page'&&term){const small=document.createElement('small');small.textContent=row.text;title.append(small);}
          hits.append(label);
        }
      }catch(error){if(stamp===lookup)hint.textContent=error.message;}
    },term?200:0);
  }
  picker.querySelector('button').onclick=()=>picker.close();
  picker.addEventListener('close',clearSearch);
  scope.onchange=()=>{query.value='';query.placeholder=scope.value==='Saved PDFs'?'Search page text':'Search text or title';lookupSources();};
  query.oninput=lookupSources;
  const sourceSize=s=>s.kind==='selection'?Array.from(s.text).length:s.text.length;
  function candidates(){
    if(selectionIssue())return [];
    const sources=new Map(),add=source=>{if(source.text)sources.set(source.key,source);};
    const noteSource=n=>({key:'note:'+n.id,kind:'note',id:n.id,title:n.title,text:plain(n.html)});
    const current=note(state.active);
    if(selected.has('Current Note')&&current?.kind==='note')add(noteSource(current));
    if(selected.has('All Saved Notes'))for(const n of notes)if(n.kind==='note')add(noteSource(n));
    const maps=selected.has('Idea Map')||[...pinned.values()].some(p=>p.kind==='map')?availableMaps():[];
    for(const entry of pinned.values()){
      const match=entry.kind==='note'?notes.find(n=>n.kind==='note'&&n.id===entry.id):entry.kind==='map'?maps.find(m=>m.id===entry.id):null;
      if(match&&entry.kind==='note'){const src=noteSource(match);add({...src,text:src.text||' '});}
      else add(match||{...entry,text:' '});
    }
    if(selected.has('Selected Text')&&selectedText&&notes.some(n=>n.id===selectedText.id))add({...selectedText,key:'note:'+selectedText.id,kind:'selection',title:'Selected text'});
    if(selected.has('PDF Extracted Text')&&pdf)add({...pdf,key:'document:pdf',id:'pdf',kind:'pdf'});
    if(selected.has('Idea Map')){
      const submap=current?.kind==='canvas'&&current.mapParent&&current.mapCanvas?current:null;
      const map=maps.find(m=>m.id===(submap?.id??'canvas'));if(map)add(map);
    }
    return [...sources.values()];
  }
  const selectionWarning='Selection exceeds 6,000 characters. Select less text or uncheck Selected Text.';
  const missingSelection='Select text in the current note or uncheck Selected Text to use other sources.';
  function selectionIssue(){
    if(!selected.has('Selected Text'))return '';
    if(selectedText?.tooLong)return selectionWarning;
    if(!selectedText?.text?.trim()||selectedText.id!==state.active||note(state.active)?.kind!=='note')return missingSelection;
    return '';
  }
  function contextSnapshot(){return candidates().filter(source=>!excluded.has(source.key));}
  function renderContext(){
    const all=candidates(),included=all.filter(s=>!excluded.has(s.key)),count=included.reduce((sum,s)=>sum+(s.kind==='page'?0:sourceSize(s)),0);
    q('#ai-context-summary').textContent=included.length?included.map(source=>source.title).join(' · '):selected.has('No Context')?'No Context · message only':'No sources available · review selection';
    q('#ai-context-size').textContent=`${included.length} ${included.length===1?'source':'sources'} · ${included.some(s=>s.kind==='page')?'review page text':count.toLocaleString('en-US')+' chars'}`;
    const issue=selectionIssue();
    if(issue){
      q('#ai-context-summary').textContent=issue;
      q('#ai-context-size').textContent=issue===selectionWarning?'Over 6,000 characters':'Selection required';
    }
    if([selectionWarning,missingSelection].includes(q('#ai-feedback').textContent))feedback(issue);
    if(!q('.ai-context').open)return;
    const focused=document.activeElement,focusKey=focused?.dataset.aiContext,focusSource=focused?.dataset.aiSource;
    q('.ai-context-body').innerHTML=`<button class="find-button ai-add-sources" type="button" data-ai-action="sources">+ Add notes, maps or PDF pages</button><div class="ai-context-types">${contextTypes.map(name=>`<label><input type="checkbox" data-ai-context="${name}" ${selected.has(name)?'checked':''}>${name}</label>`).join('')}</div><p class="ai-hint">Only checked sources are attached. A text selection replaces that note's full text. Cloud requests require your explicit authorization for each turn.</p><div class="ai-source-list">${all.length?all.map(source=>`<label><span><input type="checkbox" data-ai-source="${esc(source.key)}" ${excluded.has(source.key)?'':'checked'} aria-label="Include ${esc(source.title)}"><b>${esc(source.title)}</b></span><small>${source.kind==='page'?'Saved page':sourceSize(source).toLocaleString('en-US')+' chars'}</small></label>`).join(''):'<p class="ai-empty-context">Choose a note, select text in its editor, or extract a PDF. No Context sends only your message.</p>'}</div><div class="ai-budget"><progress value="${count}" max="16000" aria-label="Context preview size"></progress><span>${count.toLocaleString('en-US')} / 16,000 excerpt characters</span></div><p class="ai-hint">${count>16000?'The backend selects relevant excerpts from every included source; narrow the selection for full-document coverage. ':''}Saved pages and card links are added at review. Estimate before review: ≈ ${Math.ceil(count/4).toLocaleString('en-US')} tokens (rough characters ÷ 4 heuristic, not a model tokenizer or billed usage). Actual usage comes only from provider responses. The backend deduplicates selected context and bounds history.</p>`;
    if(issue){
      const warning=document.createElement('p');warning.setAttribute('role','alert');
      warning.textContent=issue;q('.ai-context-body').prepend(warning);
    }
    if(selectedText?.text&&included.some(s=>s.kind==='selection')){
      const preview=document.createElement('details'),label=document.createElement('summary'),text=document.createElement('pre');
      label.textContent='Preview selected text';text.style.whiteSpace='pre-wrap';text.style.overflowWrap='anywhere';
      text.textContent=selectedText.text;
      preview.append(label,text);q('.ai-context-body').prepend(preview);
    }
    if(focusKey||focusSource)q(focusKey?`[data-ai-context="${focusKey}"]`:`[data-ai-source="${CSS.escape(focusSource)}"]`)?.focus();
  }
  function syncSource(){
    pdf=null;
    if(note(state.active)?.module==='pdf'){
      const field=q('#module-markdown'),article=q('#module-note');
      const text=field?.value??article?.innerText??'';
      pdf=text.trim()?{title:q('.selected-files strong')?.textContent||'PDF Extracted Text',text:text.trim()}:null;
    }
    if(selectedText&&note(state.active)?.id!==selectedText.id)selectedText=null;
    if(!panel.hidden)renderContext();
  }
  async function load(){
    if(loading)return loading;
    const generation=epoch;loading=(async()=>{const result=await api.request('/api/assistant/chats');if(generation!==epoch)throw Error('Workspace locked.');chats.splice(0,chats.length,...result.chats);loaded=true;if(!currentChat())activeId=chats[0]?.id||'';if(!activeId)await makeChat();await loadModels();})();
    try{await loading;}finally{loading=null;}
  }
  async function loadModels(){
    const generation=epoch,result=await api.request('/api/ai/configurations');if(generation!==epoch)return;modelConfigs=result.configs;modelStatus=result.statuses||{};lastActive=result.active;
    if(!chosenModel||!modelConfigs.some(c=>c.id===chosenModel))chosenModel='' ;
    q('#ai-model-select').innerHTML='<option value="">Auto routing · configured policy</option>'+modelConfigs.map(c=>`<option value="${esc(c.id)}" ${c.id===chosenModel?'selected':''}>${esc(c.provider+' · '+c.model+' · '+(c.protocol==='hermes'?'Agent':c.kind))}</option>`).join('')||'<option value="">Configure a model in Settings</option>';
    updateModel();
  }
  function updateModel(){if(!chosenModel){q('.ai-reasoning').hidden=true;q('.ai-connection').textContent=lastActive?'Last verified inference: '+lastActive.provider+' · '+lastActive.model:'Auto routing · no verified inference in this session';return;}const config=modelConfigs.find(c=>c.id===chosenModel);if(config)window.BBBAssistant.setModelMetadata({...config,verification:modelStatus[config.id]||{},reasoning_values:modelStatus[config.id]?.reasoning_values||[],capabilitiesVerified:true});}
  async function makeChat(){
    if(job){feedback('Stop generation before starting another conversation.');return;}
    const existing=chats.find(chat=>!chat.messages.length);if(existing){activeId=existing.id;return;}
    const generation=epoch,chat=await api.request('/api/assistant/chats',{method:'POST'});if(generation!==epoch)throw Error('Workspace locked.');chats.unshift(chat);activeId=chat.id;
  }
  function renderHistory(){
    q('.ai-history').hidden=!historyOpen;q('[data-ai-action="history"]').setAttribute('aria-expanded',String(historyOpen));
    if(!historyOpen){q('.ai-history-list').replaceChildren();return;}
    const query=q('#ai-chat-search').value.toLocaleLowerCase().trim();
    const found=chats.filter(chat=>(chat.title+' '+chat.messages.map(message=>message.role==='assistant'&&message.status!=='done'?'':message.text||'').join(' ')).toLocaleLowerCase().includes(query));
    q('.ai-history-list').innerHTML=found.map(chat=>`<button class="ai-chat-item" data-ai-chat="${esc(chat.id)}" aria-current="${chat.id===activeId}"><strong>${esc(chat.title)}</strong><small>${chat.messages.length} messages · encrypted history</small></button>`).join('')||'<p class="ai-hint">No matching conversations.</p>';
  }
  function body(message){
    const content=esc(message.text||'').replace(/\[(\d+)\]/g,(raw,n)=>message.sources?.[Number(n)-1]?`<button class="ai-citation" data-ai-citation="${message.id}:${Number(n)-1}" aria-label="Preview source ${n}">[${n}]</button>`:raw);
    return content+(message.error?'<p class="ai-hint">'+esc(message.error.error||'Generation failed.')+'</p>':'')+(message.status==='stopped'?'<p class="ai-hint">Generation stopped. Partial text is preserved; final usage may be unavailable.</p>':'');
  }
  function sourcesHTML(message){return message.sources.length?`<details class="ai-sources" id="ai-sources-${message.id}"><summary>${message.sources.length} ${message.sources.length===1?'source':'sources'} · preview original information</summary>${message.sources.map((source,i)=>`<div class="ai-source-card"><button data-ai-reference="${message.id}:${i}">${svg(source.kind==='note'?'note':source.kind==='pdf'?'document':'shapes')}[${i+1}] ${esc(source.title)} ${svg('forward')}</button><p>${esc(source.text.slice(0,550))}${source.text.length>550?'…':''}</p><small>Context snapshot from this turn · ${source.text.length.toLocaleString('en-US')} characters</small></div>`).join('')}</details>`:'';}
  function renderThread(scroll=false){
    const chat=currentChat(),thread=q('#ai-thread'),messages=chat.messages;
    q('#ai-prompt').value=chat.draft;
    if(!messages.length){thread.innerHTML=`<div class="ai-welcome"><span class="ai-mark">${svg('spark')}</span><p class="ai-eyebrow">A LITTLE SPACE TO THINK</p><h3>Your knowledge.<br>A clearer perspective.</h3><p>Ask a better question, explore a connection, or shape your next note. You choose the context.</p><div class="ai-suggestions">${['Summarize','Find Connections','Improve Writing','Generate Notes'].map(name=>`<button class="ai-suggestion" data-ai-suggestion="${name}">${svg(tasks[name].icon)}<span><strong>${name}</strong><small>${tasks[name].hint}</small></span></button>`).join('')}</div><p class="ai-welcome-note">Choose an action and exact context. Responses are generated by your selected model; review citations before use.</p></div>`;}
    else{
      const end=pageEnd??messages.length,start=Math.max(0,end-PAGE);
      thread.innerHTML=`${messages.length>PAGE?`<div class="ai-thread-nav"><button data-ai-action="earlier" ${start===0?'disabled':''}>Earlier</button><span>Messages ${start+1}–${end} of ${messages.length}</span><button data-ai-action="latest" ${end===messages.length?'disabled':''}>Latest</button></div>`:''}${messages.slice(start,end).map(message=>`<article class="ai-message ai-message-${message.role}" data-ai-message="${message.id}"><header><span class="ai-avatar">${message.role==='user'?'You':svg('spark')}</span><strong>${message.role==='user'?'You':'BlackBoxBrain'}</strong>${message.role==='assistant'?'<span class="ai-demo-label">AI generated</span>':''}<time>${new Date(message.time).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})}</time></header><div class="ai-message-text">${message.role==='user'?esc(message.text):message.status==='pending'&&!message.text?`<div class="ai-pending">${svg('spark')}Waiting for the selected model…</div>`:body(message)}</div>${message.role==='assistant'&&!!message.text&&message.status!=='pending'?`${sourcesHTML(message)}<div class="ai-response-tools"><button data-ai-copy="${message.id}">${svg('copy')}Copy response</button><button data-ai-insert="${message.id}">${svg('note')}Insert into Note</button><button data-ai-map="${message.id}">${svg('shapes')}Create sub-map</button>${message===messages.at(-1)?`<button data-ai-regenerate="${message.id}">${svg('undo')}Regenerate</button>`:''}</div>`:''}</article>`).join('')}`;
    }
    q('#ai-send').hidden=!!job;q('[data-ai-action="stop"]').hidden=!job;q('#ai-prompt').disabled=!!job;
    if(scroll)thread.scrollTop=thread.scrollHeight;
    renderHistory();
  }
  async function stop(){
    if(!job)return;const active=job;
    try{const result=await api.request('/api/assistant/chats/'+active.chatId+'/stop',{method:'POST'});if(!result.stopping)active.controller.abort();feedback('Stopping generation. Provider billing may include partial output.');}
    catch{active.controller.abort();}
  }
  async function send(override){
    const issue=selectionIssue();
    if(issue){feedback(issue);q('.ai-context').open=true;return;}
    if(job||sending)return;const prompt=override||q('#ai-prompt').value.trim();if(!prompt){q('#ai-prompt').focus();return;}
    if(window.BBBModelSettings?.hasUnsavedChanges?.()){feedback('Save or cancel the API connection changes in Settings before using the Assistant.');return;}
    const generation=epoch,chat=currentChat(),sources=contextSnapshot(),retrieval=selected.has('All Saved Notes');
    if(!chat)return;
    if(!modelConfigs.length){feedback('Add a connection in Model settings before sending.');return;}
    if(!chosenModel&&modelConfigs.every(c=>c.protocol==='hermes')){feedback('Choose the Hermes agent explicitly in the model menu.');q('#ai-model-select').focus();return;}
    if(!sources.length&&!selected.has('No Context')){feedback('No source attached. Add a source or choose No Context to send only your message.');q('.ai-context').open=true;return;}
    if(sources.length>24&&!retrieval){feedback('Exclude sources until 24 or fewer are selected.');return;}
    const context=sources.map(source=>({kind:source.kind,id:source.id,...(source.kind==='selection'?{text:source.text}:source.kind==='pdf'?{text:source.text,title:source.title}:{})}));
    const effort=q('#ai-reasoning').value,body={prompt,task,context,mode,retrieval,configuration_id:chosenModel||null,...(!q('.ai-reasoning').hidden?{reasoning:effort===''?null:effort==='true'?true:effort==='false'?false:effort}:{})};
    let preview;
    if(!await prepareReview())return;
    async function prepareReview(){
      sending=true;
      try{
        await api.persist?.();
        if(generation!==epoch||chat.id!==currentChat()?.id||panel.hidden)return false;
        preview=await reviewRequest(chat.id,body,generation);
        return !!preview&&generation===epoch;
      }catch(error){if(generation===epoch)feedback(error.message);return false;}
      finally{if(generation===epoch)sending=false;}
    }
    const controller=new AbortController();job={controller,chatId:chat.id,message:null};renderThread();
    let renderQueued=false;
    try{
      await api.stream('/api/assistant/chats/'+chat.id+'/messages',{preview_token:preview,confirmed:true},event=>{
        if(generation!==epoch)return;
        if(event.type==='start'){chat.messages.push(event.user,event.message);chat.title=chat.messages[0].text.slice(0,52);chat.draft='';job.message=event.message;feedback(event.model.provider+' · '+event.model.model+' · '+event.message.sources.length+' retrieved sources · '+event.history_messages+' history messages');}
        if(event.type==='delta'&&job?.message){job.message.text+=event.text;if(!renderQueued){renderQueued=true;requestAnimationFrame(()=>{renderQueued=false;if(!panel.hidden&&currentChat()?.id===chat.id)renderThread(true);});}}
        if(event.type==='error')feedback(event.error);
        if(event.type==='done'&&event.message){const index=chat.messages.findIndex(m=>m.id===event.message.id);if(index>=0)chat.messages[index]=event.message;const u=event.usage;q('.ai-metrics span:last-child').textContent=u?.total_tokens!=null?'This turn: '+u.total_tokens+' provider-reported tokens':'This turn: token usage not reported';}
      },controller.signal);
      void loadModels().catch(()=>{});
    }catch(error){if(generation!==epoch)return;if(job?.message)job.message.status=error.name==='AbortError'?'stopped':'error';feedback(error.name==='AbortError'?'Generation stopped.':error.message);}
    finally{if(generation===epoch){job=null;if(!panel.hidden)renderThread(true);}}
  }
  async function fromSelection(id,text,action){
    if(job||sending)throw Error('Wait for the current response or stop generation first.');
    if(!BBBPlus.fitsSelection(text))throw Error('Select up to 6,000 characters for AI.');
    const generation=epoch;
    await open();
    if(epoch!==generation||panel.hidden||state.active!==id||job||sending)return;
    const chat=chats.find(c=>!c.messages.length);
    if(chat?.draft&& !confirm('Replace the unsent draft in your empty conversation?'))return;
    await makeChat();
    if(epoch!==generation||state.active!==id||job||sending||!currentChat()||currentChat().messages.length)return;
    selected=new Set(['Selected Text']);excluded.clear();pinned.clear();
    selectedText={id,text,fixed:true};pageEnd=null;historyOpen=false;
    task=Object.hasOwn(tasks,action)?action:'Ask AI';
    q('#ai-task').value=task;
    currentChat().draft=action==='Translate'?'Translate the selected text into English.':
      action==='Generate idea map'?'Create an idea map from this selection. Return plain text only. First line: a short topic. Then 3 to 6 lines, each in the form Branch: concise detail. No bullets or blank lines.':
      task==='Ask AI'?'':tasks[task].prompt;
    renderThread();renderContext();
    feedback('Selection only · '+Array.from(text).length+' characters. Review before sending.');
    q('#ai-prompt').focus();
  }
  async function open(){
    if(!q('#login-preview').hidden)return;
    const generation=epoch;try{if(!loaded)await load();else await loadModels();if(generation!==epoch)return;historyOpen=false;panel.hidden=false;panel.classList.remove('ai-collapsed');workspace.classList.add('ai-assistant-open');rail.classList.add('active');rail.setAttribute('aria-expanded','true');syncSource();renderThread();q('#ai-prompt').focus();}
    catch(error){q('#status-right').textContent=error.message;}
  }
  function close(){panel.hidden=true;panel.classList.remove('ai-expanded','ai-collapsed');workspace.classList.remove('ai-assistant-open');rail.classList.remove('active');rail.setAttribute('aria-expanded','false');q('[data-ai-action="expand"]').setAttribute('aria-pressed','false');rail.focus();}
  function draftText(message){return message.text||'';}
  function messageById(id){return currentChat().messages.find(message=>message.id===id);}
  function reviewMap(message,draft=null){
    const mapId=draft?.id||uid();
    let copy=draft?.copy,busy=false;

    const {panel:show,el,button}=BBBPlus,d=show('Create sub-map');
    el(d,'p','Review the draft. The first line is the topic. Each following line creates a connected card. Use a colon to separate a title from its details.');
    const input=el(d,'textarea');
    input.rows=9;input.style.width='100%';input.setAttribute('aria-label','Map outline');
    input.value=draft?.text??message.text.split(/\r?\n/).map(line=>line.trim().replace(/^(?:[-*+] |#+ |\d+[.)] )/,'')).filter(Boolean).join('\n');
    const status=el(d,'small');status.setAttribute('role','status');
    const dismiss=d.querySelector('header button');
    d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    const create=button(d,'Create sub-map',async b=>{
      const lines=read();if(b.disabled)return;
      const title=lines.shift();
      const nodes=[{id:uid(),type:'card',title,body:'',color:'violet',x:30,y:40,w:220,h:112}],edges=[];
      for(const [i,line] of lines.entries()){
        const colon=line.indexOf(': '),id=uid();
        nodes.push({id,type:'card',title:colon>0?line.slice(0,colon):line,body:colon>0?line.slice(colon+2):'',
          color:i%2?'green':'blue',x:320,y:40+i*142,w:255,h:120});
        edges.push({id:uid(),from:nodes[0].id,to:id});
      }
      busy=b.disabled=input.disabled=dismiss.disabled=true;
      status.textContent='Saving sub-map…';
      let protectedCopy=false;
      try{
        const next=await BBBPlus.protectMap(mapId,[title,...lines].join('\n'),copy);
        if(next){copy=next;protectedCopy=true;}
        if(!d.open)return;
        await api.persist();
        if(!d.open)return;
        if(!await BBBMapWorkspace.saveDraftMap(mapId,title,nodes,edges))return;
        copy?.remove();d.close();close();
      }catch(error){
        if(!d.open)return;
        status.textContent=error.message+(protectedCopy?' · Encrypted draft kept in this tab.':' · Keep this preview open and retry.');
        b.textContent='Retry save';
      }finally{busy=b.disabled=input.disabled=dismiss.disabled=false;}
    });
    function read(){
      const lines=input.value.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
      create.disabled=lines.length<2||lines.length>13||lines.some(s=>s.length>240);
      status.textContent=create.disabled?'Enter one topic and 1–12 branches, up to 240 characters each.':lines.length+' cards · New map under Idea Map';
      return lines;
    }
    input.oninput=read;read();
  }
  function showInsert(message){
    const eligible=notes.filter(n=>n.kind==='note');if(!eligible.length){feedback('Create a note before inserting a draft.');return;}
    pendingInsert=message;q('#ai-insert-note').innerHTML=eligible.map(n=>`<option value="${esc(n.id)}" ${state.active===n.id?'selected':''}>${esc(t(n.title))}</option>`).join('');q('#ai-insert-preview').textContent=draftText(message);insert.returnValue='cancel';insert.showModal();
  }
  insert.addEventListener('close',()=>{
    if(insert.returnValue!=='insert'||!pendingInsert){pendingInsert=null;return;}
    const target=note(q('#ai-insert-note').value),message=pendingInsert;pendingInsert=null;
    if(target?.kind!=='note')return;
    navigate(target.id);const editor=q('#note-editor');if(!editor)return;
    editor.focus();const range=document.createRange();range.selectNodeContents(editor);range.collapse(false);const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
    const html='<blockquote>AI-generated draft · review before use</blockquote>'+draftText(message).split('\n\n').map(line=>'<p>'+esc(line).replace(/\n/g,'<br>')+'</p>').join('');
    if(!document.execCommand('insertHTML',false,html))editor.insertAdjacentHTML('beforeend',html);
    window.BBBEditorTools?.commit();feedback('AI draft appended to '+t(target.title)+'. Undo is available in Notes.');
  });
  async function copy(message){
    try{await navigator.clipboard.writeText(draftText(message));feedback('Response copied.');}
    catch{const input=document.createElement('textarea');input.value=draftText(message);document.body.append(input);input.select();const ok=document.execCommand('copy');input.remove();feedback(ok?'Response copied.':'Clipboard access is unavailable in this browser.');}
  }
  rail.addEventListener('click',()=>panel.hidden?open():close());
  panel.addEventListener('submit',event=>{if(event.target.id==='ai-chat-form'){event.preventDefault();send();}});
  panel.addEventListener('input',event=>{if(event.target.id==='ai-prompt')(currentChat()&&(currentChat().draft=event.target.value));if(event.target.id==='ai-chat-search')renderHistory();});
  panel.addEventListener('change',event=>{
    const type=event.target.dataset.aiContext,key=event.target.dataset.aiSource;
    if(type==='No Context')selectedText=null;
    if(type){if(type==='No Context'){selected=new Set(['No Context']);pinned.clear();excluded.clear();}else{selected.delete('No Context');event.target.checked?selected.add(type):selected.delete(type);if(!selected.size&&!pinned.size)selected.add('No Context');}renderContext();}
    if(key){event.target.checked?excluded.delete(key):excluded.add(key);renderContext();}
    if(event.target.dataset.aiContext==='Selected Text'&&!event.target.checked)selectedText=null;
    if(event.target.id==='ai-task')task=event.target.value;
    if(event.target.id==='ai-model-select'){chosenModel=event.target.value;updateModel();if(modelConfigs.find(c=>c.id===chosenModel)?.protocol==='hermes')feedback('External agent selected. Its own tools and cloud connections may be active.');}
  });
  q('.ai-context').addEventListener('toggle',()=>{if(q('.ai-context').open)renderContext();else q('.ai-context-body').replaceChildren();});
  panel.addEventListener('click',event=>{
    const action=event.target.closest('[data-ai-action]')?.dataset.aiAction;
    const modeButton=event.target.closest('[data-ai-mode]');if(modeButton){mode=modeButton.dataset.aiMode;panel.querySelectorAll('[data-ai-mode]').forEach(button=>button.setAttribute('aria-pressed',String(button===modeButton)));if(mode!=='Auto'&&chosenModel&&!modelConfigs.some(c=>c.id===chosenModel&&c.kind===mode)){chosenModel='';q('#ai-model-select').value='';updateModel();}feedback(mode+' mode selected. Review the destination before sending.');}
    const suggestion=event.target.closest('[data-ai-suggestion]');if(suggestion){task=suggestion.dataset.aiSuggestion;q('#ai-task').value=task;q('#ai-prompt').value=tasks[task].prompt;currentChat().draft=q('#ai-prompt').value;q('#ai-prompt').focus();}
    const chatButton=event.target.closest('[data-ai-chat]');if(chatButton){if(job){feedback('Stop generation before switching conversations.');return;}if(activeId!==chatButton.dataset.aiChat)resetContext();activeId=chatButton.dataset.aiChat;pageEnd=null;historyOpen=false;renderThread();q('#ai-prompt').focus();}
    if(action==='sources'){picker.showModal();query.focus();lookupSources();}
    if(action==='close')close();
    if(action==='collapse'){panel.classList.remove('ai-expanded');panel.classList.add('ai-collapsed');q('[data-ai-action="expand"]').setAttribute('aria-pressed','false');q('[data-ai-action="restore"]').focus();}
    if(action==='restore')open();
    if(action==='expand'){const expanded=panel.classList.toggle('ai-expanded');q('[data-ai-action="expand"]').setAttribute('aria-pressed',String(expanded));}
    if(action==='history'){historyOpen=!historyOpen;renderHistory();q(historyOpen?'#ai-chat-search':'[data-ai-action="history"]').focus();}
    if(action==='new'&&!job)void makeChat().then(()=>{resetContext();pageEnd=null;historyOpen=false;renderThread();feedback('New conversation · encrypted history.');q('#ai-prompt').focus();}).catch(error=>feedback(error.message));
    if(action==='stop')stop();
    if(action==='clear'&&!job&&confirm('Permanently delete this conversation from encrypted history?')){const id=activeId;void api.request('/api/assistant/chats/'+id,{method:'DELETE'}).then(async()=>{resetContext();chats.splice(chats.findIndex(c=>c.id===id),1);activeId=chats[0]?.id||'';if(!activeId)await makeChat();renderThread();feedback('Conversation deleted.');}).catch(error=>feedback(error.message));}
    if(action==='earlier'){pageEnd=Math.max(PAGE,(pageEnd??currentChat().messages.length)-PAGE);renderThread();}
    if(action==='latest'){pageEnd=null;renderThread(true);}
    if(action==='settings'){q('[data-ui="settings"]').click();q('[data-settings-tab="integrations"]').click();}
    const getId=name=>event.target.closest('['+name+']')?.getAttribute(name);
    const copyId=getId('data-ai-copy'),insertId=getId('data-ai-insert'),regenerateId=getId('data-ai-regenerate');
    const mapId=getId('data-ai-map');
    if(mapId)reviewMap(messageById(mapId));
    if(copyId)void copy(messageById(copyId));if(insertId)showInsert(messageById(insertId));
    if(regenerateId&&!job){const index=currentChat().messages.findIndex(m=>m.id===regenerateId);const previous=currentChat().messages.slice(0,index).reverse().find(m=>m.role==='user');if(previous)void send(previous.text);}
    const citation=getId('data-ai-citation');if(citation){const [id]=citation.split(':');const details=q('#ai-sources-'+id);if(details){details.open=true;const row=details.querySelectorAll('.ai-source-card')[Number(citation.split(':')[1])];(row||details).scrollIntoView({block:'nearest'});row?.querySelector('button')?.focus();}}
    const reference=getId('data-ai-reference');if(reference){const [id,index]=reference.split(':'),source=messageById(id)?.sources[Number(index)];if(source?.kind==='pdf'&&/^[a-f0-9]{64}:\d{1,6}$/.test(source.id)){const [doc,page]=source.id.split(':');void window.BBBOpenPDFPage(doc,Number(page));}else if(source?.kind==='pdf')window.BBBModules.open('pdf');else if(source&&note(source.id))navigate(source.id);else if(source?.kind==='map'&&source.id==='canvas'&&notes.some(n=>n.kind==='canvas'&&!n.mapParent))navigate(notes.find(n=>n.kind==='canvas'&&!n.mapParent).id);else if(source)feedback('The original source is no longer available. Its reviewed excerpt remains below.');}
  });
  document.addEventListener('keydown',event=>{
    if(!panel.contains(event.target)&&!insert.contains(event.target))return;
    if(event.key==='Escape'&&!insert.open){event.preventDefault();close();}
    if(event.target.id==='ai-prompt'&&event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();send();}
    if(event.target===grip&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){event.preventDefault();setWidth(event.key==='Home'?340:event.key==='End'?720:width+(event.key==='ArrowLeft'?20:-20));}
    // Keep chat keystrokes from invoking canvas shortcuts in the underlying workspace.
    event.stopImmediatePropagation();
  },{capture:true});
  document.addEventListener('selectionchange',()=>{
    const selection=getSelection(),editor=q('#note-editor');
    if(selectedText?.fixed||!selection?.rangeCount||!editor?.contains(selection.anchorNode))return;
    if(selection.isCollapsed||!editor.contains(selection.focusNode)){
      if(document.activeElement!==editor)return;
      selectedText=null;
    }else{
      const text=BBBPlus.selectionText(selection.getRangeAt(0));
      selectedText=BBBPlus.fitsSelection(text)?{id:state.active,text}:{id:state.active,tooLong:true};
    }
    if(!panel.hidden&&selected.has('Selected Text'))renderContext();
  });
  const grip=q('.ai-grip');
  function setWidth(value){width=Math.round(Math.max(340,Math.min(720,innerWidth*.65,value)));panel.style.setProperty('--ai-width',width+'px');grip.setAttribute('aria-valuenow',String(width));}
  grip.addEventListener('pointerdown',event=>{event.preventDefault();resize={x:event.clientX,width};grip.setPointerCapture(event.pointerId);});
  grip.addEventListener('pointermove',event=>{if(resize)setWidth(resize.width+resize.x-event.clientX);});
  for(const name of ['pointerup','pointercancel'])grip.addEventListener(name,()=>resize=null);
  new MutationObserver(syncSource).observe(q('#content'),{childList:true,subtree:true,characterData:true});
  document.addEventListener('input',event=>{if(event.target.id==='module-markdown')queueMicrotask(syncSource);});
  document.addEventListener('click',event=>{if(event.target.closest('[data-ui="lock"]')){if(job)stop();close();}});
  // Display historical verification; only a real response verifies inference.
  window.BBBAssistant={reviewMap,open,fromSelection,refreshModels(){if(loaded&&!panel.hidden)return loadModels();return Promise.resolve();},clear(){epoch++;sending=false;picker.close();clearSearch();pinned.clear();excluded.clear();selected=new Set(['Current Note']);chosenModel='';q('.ai-context').open=false;q('.ai-context-body').replaceChildren();q('#ai-context-summary').textContent='';q('#ai-model-select').replaceChildren();q('#ai-chat-search').value='';q('#ai-insert-note').replaceChildren();q('#ai-model-name').textContent='';q('.ai-connection').textContent='';q('.ai-connection').title='';feedback('');if(review.open)review.close('cancel');job?.controller.abort();job=null;chats.length=0;loaded=false;activeId='';selectedText=null;pdf=null;modelConfigs=[];modelStatus={};lastActive=null;panel.hidden=true;insert.close();q('#ai-thread').replaceChildren();q('.ai-history-list').replaceChildren();q('#ai-prompt').value='';q('#ai-insert-preview').textContent='';pendingInsert=null;workspace.classList.remove('ai-assistant-open');rail.classList.remove('active');},setModelMetadata(info={}){
    q('#ai-model-name').textContent=info.provider&&info.model?String(info.provider)+' · '+String(info.model):'Provider — · Model —';
    const verification=info.verification||{};
    q('.ai-connection').textContent=verification.status==='Error'?'Latest connection test failed · see Model settings':verification.inference_verified_at?'Response verified · historical check':verification.credentials_verified_at?'Metadata verified · response untested':'Not connected · inference unverified';
    q('.ai-connection').title=verification.error||verification.availability||'Inference must succeed before the connection is verified.';
    const values=info.capabilitiesVerified&&Array.isArray(info.reasoning_values)?info.reasoning_values.filter(value=>['string','boolean'].includes(typeof value)).slice(0,12):[];
    q('.ai-reasoning').hidden=!values.length;q('#ai-reasoning').innerHTML='<option value="">Provider default</option>'+values.map(value=>`<option value="${esc(value)}" ${value===info.reasoning?'selected':''}>${esc(value)}</option>`).join('');
  }};
})();
