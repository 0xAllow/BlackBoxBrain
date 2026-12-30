/* Optional note and folder controls. All records stay in the local workspace. */
window.BBBPlus=(()=>{
 const api=BBBBackend, q=s=>document.querySelector(s), editor=()=>q('#note-editor');
 const active=()=>note(state.active), recent=[], colors=[];
 const el=(parent,tag,text)=>{const x=document.createElement(tag);if(text!=null)x.textContent=text;parent.append(x);return x;};
 function button(parent,text,fn){
   const b=el(parent,'button',text);b.type='button';b.className='find-button';
   b.onclick=e=>{e.preventDefault();Promise.resolve().then(()=>fn(b)).catch(error=>{if(!q('#app').inert)alert(error.message);});};
   return b;
 }
 function panel(title){
   const d=el(document.body,'dialog');d.className='bbb-plus';d.setAttribute('aria-label',title);
   const head=el(d,'header');el(head,'h3',title);button(head,'Close',()=>d.close());
   d.onclose=()=>d.remove();d.showModal();return d;
 }
 function valid(name,folder=false){
   if(name.trim().length>1000||/[\r\n]/.test(name)){alert('Use a single line of up to 1,000 characters.');return false;}
   if(folder&&folders.length>=10000){alert('Folder limit reached.');return false;}
   return true;
 }
 function chooser(d,options){
   const select=el(d,'select');select.setAttribute('aria-label','Destination folder');
   options.forEach(name=>select.add(new Option(name,name)));return select;
 }
 function palette(kind,id){
   const d=panel('Set name color'),sample=el(d,'p',kind==='notes'?note(id).title:id);
   const grid=el(d,'section'),picker=el(d,'input'),hex=el(d,'input');
   picker.type='color';picker.setAttribute('aria-label','Custom color');hex.maxLength=7;hex.setAttribute('aria-label','HEX color');
   function show(c){hex.value=picker.value=c;sample.style.color=c;}
   show(BBBExplorer.appearance(kind,id).color||'#a88bfa');
   for(const c of new Set([...colors,'#ef4444','#fb923c','#facc15','#4ade80','#22d3ee','#60a5fa','#a88bfa','#f472b6','#b68b62','#999999','#ffffff','#111111'])){
     const b=button(grid,'',()=>show(c));b.style.background=c;b.classList.add('swatch');b.title=c;b.setAttribute('aria-label',c);
   }
   picker.oninput=()=>show(picker.value);hex.oninput=()=>{if(/^#[\da-f]{6}$/i.test(hex.value))show(hex.value);};
   function apply(color){
     const records=state.organization?.[kind];
     if(color){colors.unshift(color);colors.length=Math.min(5,colors.length);BBBExplorer.style(kind,id,{color});}
     else if(records&&Object.hasOwn(records,id)){delete records[id].color;renderSidebar();}
     d.close();return api.persist();
   }
   button(d,'Apply',()=>{if(!/^#[\da-f]{6}$/i.test(hex.value))throw Error('Use #RRGGBB.');return apply(hex.value);});
   button(d,'Reset color',()=>apply(null));
 }
 function setFolderStyle(name,style){
   if(style&&state.organization)Object.defineProperty(state.organization.folders,name,{value:style,enumerable:true,writable:true,configurable:true});
 }
 function renameFolder(old){
   const name=prompt('Rename folder',old)?.trim();if(!name||name===old||!valid(name))return;
   if(folders.includes(name))return alert('Folder already exists.');
   folders[folders.indexOf(old)]=name;
   for(const n of [...notes,...(state.workspaceTrash||[]).filter(r=>r.kind==='note').map(r=>r.entry),...(BBBMapWorkspace.getRootCanvas().mapTrash||[]).map(r=>r.entry)])if(n.folder===old)n.folder=name;
   setFolderStyle(name,BBBExplorer.appearance('folders',old));
   if(state.organization)delete state.organization.folders[old];
   state.collapsed.delete(old);render();return api.persist();
 }
 function moveDialog(name,remove=false,single=null){
   const d=panel(remove?'Delete folder':'Move to folder'),choices=folders.filter(f=>f!==name);
   const entries=single?[single]:notes.filter(n=>n.folder===name);
   const maps=entries.filter(n=>n.kind==='canvas'),children=entries.filter(n=>n.kind==='note');
   el(d,'p',name+' · '+children.length+' notes · '+maps.length+' maps');
   if(remove)el(d,'p','The folder goes to Trash. Maps always move to the destination and stay active.');
   const target=choices.length?chooser(d,choices):el(d,'input');
   if(!choices.length){target.value=name==='Notes'?'Inbox':'Notes';target.setAttribute('aria-label','Replacement folder');el(d,'p','A replacement folder is required for the workspace.');}
   async function run(trash){
     const dest=target.value.trim();
     if(!dest||dest===name||!valid(dest))return;
     if(remove&&(state.workspaceTrash||[]).length>=500)throw Error('Trash is full.');
     d.close();await api.persist();
     if(!folders.includes(name)||q('#app').inert||entries.some(n=>note(n.id)!==n||n.folder!==name))return;
     const rollback=api.checkpoint();
     if(!folders.includes(dest))folders.push(dest);
     const archived=trash?children:[];
     const ids=new Set(archived.map(n=>n.id));
     const row={kind:'folder',entry:{id:uid(),title:name,notes:archived,destination:dest,moved:entries.filter(n=>!ids.has(n.id)).map(n=>n.id),style:BBBExplorer.appearance('folders',name)},deletedAt:Date.now()};
     for(const n of entries)if(!ids.has(n.id))n.folder=dest;
     if(remove){
       folders.splice(folders.indexOf(name),1);
       if(state.organization)delete state.organization.folders[name];
       (state.workspaceTrash??=[]).push(row);
       for(let i=notes.length-1;i>=0;i--)if(ids.has(notes[i].id))notes.splice(i,1);
       state.tabs=state.tabs.filter(id=>!ids.has(id));
       state.history=state.history.filter(id=>!ids.has(id));state.historyIndex=state.history.length-1;
     }
     state.collapsed.delete(dest);
     if(!active())navigate(BBBMapWorkspace.mainMap().id);else render();
     const save=api.persist();if(remove)BBBTrashUndo.trackMove(row,save);
     try{await save;}catch(e){await rollback();throw e;}
   }
   button(d,remove?'Move contents and trash folder':'Move',()=>run(false));
   if(remove&&children.length)button(d,'Trash folder and notes',()=>run(true));
 }
 function restoreFolder(entry){
   if(folders.length>=10000||notes.length+entry.notes.length>10000||entry.notes.some(n=>note(n.id)))return false;
   let name=entry.title,i=1;
   while(folders.includes(name))name=Array.from(entry.title).slice(0,975).join('')+' (restored '+(i++)+')';
   folders.push(name);state.collapsed.delete(name);
   if(entry.style){state.organization??={folders:{},notes:{}};setFolderStyle(name,entry.style);}
   const moved=new Set(entry.moved||[]);
   for(const n of notes)if(moved.has(n.id)&&n.folder===entry.destination)n.folder=name;
   for(const n of entry.notes)notes.push({...n,folder:name});
   return true;
 }
 function actions(kind,id){
   const item=(label,run)=>({label,run,icon:'note'});
   if(kind==='folders')return [item('Rename folder',()=>renameFolder(id)),item('Move contents',()=>moveDialog(id)),item('Delete folder',()=>moveDialog(id,true))];
   const n=note(id);if(n?.kind!=='note')return [];
   return [item(n.pinned?'Unpin note':'Pin note',()=>{n.pinned=!n.pinned;renderSidebar();}),
     item('Move to folder',()=>moveDialog(n.folder,false,n)),item('Duplicate note',()=>{
       if(notes.length>=10000)return alert('Note limit reached.');
       const copy=structuredClone(n);delete copy.markdown;delete copy.history;copy.id=uid();copy.title=Array.from(n.title).slice(0,990).join('')+' (copy)';
       notes.push(copy);navigate(copy.id);
     })];
 }
 const sidebar=renderSidebar;
 renderSidebar=function(){
   sidebar();
   fold.hidden=state.view!=='files';
   if(fold.hidden)return;
   fold.textContent=folders.some(f=>!state.collapsed.has(f))?'Collapse':'Expand';
   fold.title=fold.textContent+' all folders';
   fold.setAttribute('aria-label',fold.title);
   const pinned=new Set(notes.filter(n=>n.pinned).map(n=>n.id));
   for(const row of [...document.querySelectorAll('#sidebar-view [data-id]')].reverse()){
     if(!pinned.has(row.dataset.id))continue;
     row.querySelector('.label')?.prepend('↑ ');row.parentElement.querySelector('[data-folder]')?.after(row);
   }
 };
 function url(value){
   try{const u=new URL(value);if(['http:','https:'].includes(u.protocol)&&!u.username&&!u.password)return u.href;}catch{}
 }
 function openLink(a){
   const href=url(a.getAttribute('href'));if(!href)return alert('Invalid HTTP or HTTPS address.');
   window.open(href,'_blank','noopener,noreferrer');
 }
 function linkMenu(a){
   const d=panel('Link'),address=url(a.getAttribute('href'));
   el(d,'p',address||'Invalid address');
   if(address){button(d,'Open link',()=>{openLink(a);d.close();});button(d,'Copy link',()=>navigator.clipboard.writeText(address));}
   if(!reading){
     button(d,'Edit link',()=>{const v=prompt('Link address',address||'https://');if(v===null)return;
       if(!url(v))throw Error('Enter a valid HTTP or HTTPS address without credentials.');
       a.href=url(v);a.title=a.href;BBBEditorTools.commit();d.close();});
     button(d,'Remove link',()=>{a.replaceWith(...a.childNodes);BBBEditorTools.commit();d.close();});
   }
 }
 let reading=false;
 for(const type of ['click','contextmenu','auxclick'])document.addEventListener(type,e=>{
   const a=e.target.closest?.('#note-editor a[href]:not([data-bbb-md-link])');
   if(!a||type==='auxclick'&&e.button!==1)return;
   e.preventDefault();e.stopImmediatePropagation();
   if(type!=='contextmenu'&&(reading||e.ctrlKey||e.metaKey||e.button===1))openLink(a);else linkMenu(a);
 },true);
 document.addEventListener('mouseover',e=>{
   const a=e.target.closest?.('#note-editor a[href]:not([data-bbb-md-link])');if(a)a.title=url(a.getAttribute('href'))||'Invalid link';
 });
 function links(){
   const d=panel('Links'),search=el(d,'input');search.placeholder='Filter by domain or text';
   const list=el(d,'div'),all=new Map();
   for(const a of editor().querySelectorAll('a[href]')){
     const href=url(a.getAttribute('href'));if(!href)continue;
     const rec=all.get(href)||{a,count:0};rec.count++;all.set(href,rec);
   }
   function refresh(){
     list.replaceChildren();
     for(const [href,{a,count}] of all){
       if(!(a.textContent+href).toLowerCase().includes(search.value.toLowerCase()))continue;
       const row=el(list,'p');el(row,'span',a.textContent+' · '+href+(count>1?' ×'+count:''));
       button(row,'Open',()=>openLink(a));button(row,'Copy',()=>navigator.clipboard.writeText(href));
     }
     if(!list.children.length)el(list,'p','No matching web links.');
   }
   search.oninput=refresh;refresh();
   button(d,'Export links',()=>{const a=el(d,'a');a.download='Links.txt';a.href=URL.createObjectURL(new Blob([[...all.keys()].join('\n')],{type:'text/plain'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);});
 }
 function versions(n){
   const d=panel('Note history');
   el(d,'p','Up to five earlier text versions, sampled once per minute. Large notes over 150,000 characters are skipped.');
   for(const v of n.history||[])button(d,new Date(v.at).toLocaleString(),()=>{
     const view=panel('Earlier version'),body=el(view,'article');body.className='note-editor';body.inert=true;body.innerHTML=api.cleanNote(v.html);
     if(!reading)button(view,'Restore version',()=>{
       if(!confirm('Replace this note body with the selected version?'))return;
       editor().innerHTML=body.innerHTML;BBBEditorTools.commit();view.close();d.close();
     });
   });
 }
 function rename(n,title){
   if(n.title===title)return;
   n.title=title;
   if(n.kind==='note'){n.modified=Date.now();if(active()===n)updateStats(n);}
 }
 function record(n,next){
   if(!n||n.html===next)return;
   const now=Date.now();
   if(n.html&&n.html.length<=150000&&now-(n.history?.[0]?.at||0)>60000){
     n.history=[{at:now,html:n.html},...(n.history||[])].slice(0,5);
   }
   n.modified=now;updateStats(n);
 }
 let statsTimer;
 function updateStats(n){
   clearTimeout(statsTimer);statsTimer=setTimeout(()=>{
     const s=q('#bbb-stats');if(!s||active()!==n||!editor())return;
     const t=editor().innerText;s.textContent=(t.match(/\S+/g)||[]).length+' words · '+Array.from(t).length+' characters'+(n.modified?' · '+new Date(n.modified).toLocaleString():'');
   },220);
 }
 const original=renderNote;
 renderNote=function(n){
   original(n);reading=false;const ed=editor(),title=q('#note-title'),bar=q('.note-toolbar'),meta=q('.note-meta');
   if(!ed||!bar)return;
   recent.splice(0,recent.length,...[n.id,...recent.filter(id=>id!==n.id)].slice(0,12));
   const stats=el(meta,'small');stats.id='bbb-stats';updateStats(active());
   button(meta,'Read',b=>{
     reading=!reading;b.textContent=reading?'Edit':'Read';bar.hidden=reading;bar.style.display=reading?'none':'';
     ed.contentEditable=String(!reading);title.contentEditable=reading?'false':'plaintext-only';
     ed.closest('.note-shell').classList.toggle('bbb-reading',reading);
   });
   button(meta,'Links',links);
   button(meta,'Copy code',()=>{
     const pre=ed.querySelectorAll('pre');
     if(!pre.length)throw Error('No code blocks in this note.');
     if(pre.length===1)return navigator.clipboard.writeText(pre[0].textContent);
     const d=panel('Copy code');pre.forEach((p,i)=>button(d,(i+1)+' · '+(p.dataset.language||'code'),async()=>{await navigator.clipboard.writeText(p.textContent);d.close();}));
   });
   const doc=bar.querySelector('[data-note-panel=document] .note-tool-content');
   button(doc,'History',()=>versions(active()));
   button(doc,'Recent',()=>{const d=panel('Recent notes');for(const id of recent)if(note(id))button(d,note(id).title,()=>{d.close();navigate(id);});});
   button(doc,'Copy as Markdown',async()=>{
     const id=state.active;await api.persist();
     const blob=await api.download('/api/notes/'+encodeURIComponent(id)+'/export/md');
     await navigator.clipboard.writeText(await blob.text());
   });
   const clear=button(bar.querySelector('[data-note-panel=text] .note-tool-content'),'Clear formatting',()=>{
     const sel=getSelection();if(!sel.rangeCount||sel.isCollapsed||!ed.contains(sel.getRangeAt(0).commonAncestorContainer))throw Error('Select text first.');
     document.execCommand('removeFormat');BBBEditorTools.commit();
   });
   clear.onmousedown=e=>e.preventDefault();
 };
 document.addEventListener('keydown',e=>{
   if(e.target.id==='note-title'&&e.key==='Enter'){e.preventDefault();editor().focus();}
   if(reading&&e.target.closest?.('#note-editor')&&['z','y'].includes(e.key.toLowerCase())&&e.ctrlKey)e.stopImmediatePropagation();
 },true);
 document.addEventListener('input',e=>{
   if(e.target.id==='note-title'&&!valid(e.target.textContent)){
     e.stopImmediatePropagation();e.target.textContent=active().title;
   }
 },true);
 document.addEventListener('paste',e=>{
   if(e.target.id==='note-title'){
     e.preventDefault();const text=e.clipboardData.getData('text/plain').replace(/[\r\n]+/g,' ');
     if(valid(text))document.execCommand('insertText',false,text);
   }
 },true);
 // Keep command handlers on the same paths as their regular buttons.
 const click=selector=>()=>q(selector)?.click();
 const settings=tab=>()=>{
   if(!q('#settings-dialog').open)click('[data-ui="settings"]')();
   click('[data-settings-tab="'+tab+'"]')();
 };
 const inNote=()=>!!editor();
 commands.push(
   {name:'Ask AI Assistant',icon:'spark',run:()=>BBBAssistant.open()},
   {name:'New sub-map',icon:'shapes',keywords:'create idea map',run:()=>{navigate(BBBMapWorkspace.mainMap().id);click('[data-new-submap]')();}},
   {name:'Markdown Library',icon:'folder',keywords:'import export zip recovery',run:click('#library-open')},
   {name:'Import into current note',icon:'upload',when:inNote,run:click('#note-import-button')},
   {name:'Export current note',icon:'save',when:inNote,run:()=>{q('[data-note-panel=document]').open=true;if(q('#note-export-menu').hidden)click('#note-export-button')();}},
   {name:'PDF workspace',icon:'scan',run:()=>navigate('module-pdf')},
   {name:'Open Trash',icon:'trash',keywords:'restore deleted',run:click('#workspace-trash-open')},
   {name:'Backup & Restore',icon:'save',keywords:'create backup',run:settings('backup')},
   {name:'Security & Storage',icon:'lock',keywords:'password recovery',run:settings('security')},
   {name:'Lock vault',icon:'lock',run:click('[data-ui="lock"]')}
 );
 const shortcuts=el(q('#app'),'div');shortcuts.className='bbb-shortcuts';
 q('#library-open').before(shortcuts);
 const launch=button(shortcuts,'Commands',openPalette);
 el(launch,'kbd','Ctrl K');
 const fold=button(shortcuts,'Collapse',()=>{
   const collapse=folders.some(f=>!state.collapsed.has(f));
   for(const f of folders)collapse?state.collapsed.add(f):state.collapsed.delete(f);
   setView('files');
 });
 const tools=el(q('#app'),'div');tools.id='selection-tools';tools.hidden=true;
 tools.setAttribute('role','group');tools.setAttribute('aria-label','Selected text actions');
 let range=null,frame=0;
 function dismiss(){tools.hidden=true;range=null;cancelAnimationFrame(frame);}
 function position(){
   const s=getSelection(),ed=editor();
   if(!ed||q('#app').inert||!s||!s.rangeCount||s.isCollapsed||!ed.contains(s.anchorNode)||!ed.contains(s.focusNode)
      ||q('dialog[open]')||!q('#palette').classList.contains('hidden'))return dismiss();
   range=s.getRangeAt(0).cloneRange();
   const r=range.getBoundingClientRect();
   if(r.bottom<0||r.top>innerHeight)return dismiss();
   tools.hidden=false;
   for(const item of tools.querySelectorAll('button'))item.hidden=!ed.isContentEditable;
   tools.style.left=Math.max(6,Math.min(innerWidth-tools.offsetWidth-6,(r.left+r.right-tools.offsetWidth)/2))+'px';
   tools.style.top=Math.max(6,r.top>tools.offsetHeight+10?r.top-tools.offsetHeight-7:Math.min(innerHeight-tools.offsetHeight-6,r.bottom+7))+'px';
 }
 function refresh(){cancelAnimationFrame(frame);frame=requestAnimationFrame(position);}
 tools.onmousedown=e=>{if(e.target.closest('button'))e.preventDefault();};
 function tool(label,title,run){
   const b=button(tools,label,()=>{
     const ed=editor();
     if(!ed?.isContentEditable||!range||!ed.contains(range.commonAncestorContainer))return dismiss();
     const saved=range.cloneRange(),s=getSelection();ed.focus();s.removeAllRanges();s.addRange(saved);
     run();BBBEditorTools.commit();refresh();
   });
   b.title=title;b.setAttribute('aria-label',title);
 }
 tool('B','Bold',()=>format('bold'));tool('I','Italic',()=>format('italic'));
 tool('Link','Insert link',insertLink);
 for(const color of ['#a88bfa','#22c55e','#ef4444']){
   tool('','Text color '+color,()=>BBBColors.applyRange(color,range));
   tools.lastChild.classList.add('bbb-tint');tools.lastChild.style.setProperty('--swatch',color);
 }
 // Range.toString() concatenates paragraphs. Match the assistant's block boundaries.
 function fitsSelection(text){
   if(text.length<=6000)return true;
   return text.length<=12000&&Array.from(text).length<=6000;
 }
 function selectionText(selectedRange){
   const fragment=selectedRange.cloneContents();
   for(const block of fragment.querySelectorAll('p,div,br,li,pre,blockquote,h1,h2,h3,h4,h5,h6,td,th,tr')){
     block.before(document.createTextNode('\n'));
   }
   return fragment.textContent.trim();
 }
 const ai=el(tools,'select');ai.setAttribute('aria-label','AI action for selection');
 for(const name of ['AI ✦','Ask AI','Summarize','Explain','Translate','Improve Writing','Generate idea map'])el(ai,'option',name);
 ai.options[0].disabled=true;
 ai.onchange=()=>{
   const action=ai.value;ai.selectedIndex=0;
   if(!range||!editor()?.contains(range.commonAncestorContainer))return dismiss();
   const text=selectionText(range);if(!fitsSelection(text)){alert('Select up to 6,000 characters for AI.');return;}dismiss();getSelection().removeAllRanges();
   if(text.trim())void BBBAssistant.fromSelection(state.active,text,action).catch(e=>{if(!q('#app').inert)alert(e.message);});
 };
 document.addEventListener('selectionchange',()=>{if(!tools.contains(document.activeElement))refresh();});
 document.addEventListener('pointerdown',e=>{if(!tools.contains(e.target))dismiss();},true);
 document.addEventListener('pointerup',e=>{if(editor()?.contains(e.target))refresh();});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'||(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k')dismiss();},true);
 document.addEventListener('scroll',e=>{if(!tools.hidden&&!tools.contains(e.target))dismiss();},true);
 window.addEventListener('resize',dismiss);
 // Only retain encrypted, changed note bodies in this tab after a failed write.
 let key=null,slot='',epoch=0;
 const encode=bytes=>{let s='';for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(s);};
 const decode=value=>Uint8Array.from(atob(value),c=>c.charCodeAt(0));
 // Slot zero also reads drafts created by the original 1.0 build.
 const maxDrafts=5,tracked=new Map();
 const slots=(base=slot)=>Array.from({length:maxDrafts},(_,i)=>i?base+'-'+i:base);
 let legacy=[];
 function hasDrafts(){
   return [slot,...legacy.map(k=>k.base)].some(base=>base&&slots(base).some(name=>sessionStorage.getItem(name)));
 }
 async function draftKey(value){
   const raw=decode(value);
   try{
     const secret=await crypto.subtle.importKey('raw',raw,'AES-GCM',false,['encrypt','decrypt']);
     const digest=await crypto.subtle.digest('SHA-256',raw);
     return {secret,base:'bbb-recovery-'+encode(new Uint8Array(digest).slice(0,12))};
   }finally{raw.fill(0);}
 }
 async function refreshKeys(){
   const current=epoch;
   const result=await api.request('/api/workspace/draft-key');
   const main=await draftKey(result.key);
   const prior=await Promise.all((result.previous||[]).map(value=>draftKey(value)));
   if(epoch!==current)return;
   key=main.secret;slot=main.base;legacy=prior;
 }
 const same=(a,b)=>a?.title===b.title&&a?.html===b.html;
 async function readDraft(value,secret=key){
   const data=await crypto.subtle.decrypt({name:'AES-GCM',iv:decode(value.slice(0,16))},secret,decode(value.slice(16)));
   return JSON.parse(new TextDecoder().decode(data));
 }
 async function protect(previous){
   if(!key)return false;
   try{
     const current=epoch,old=new Map((JSON.parse(previous||'{}').notes||[]).map(n=>[n.id,n]));
     const changes=notes.filter(n=>n.kind==='note'&&!same(old.get(n.id),n)).map(({id,title,html,folder})=>({id,title,html,folder}));
     if(!changes.length)return false;
     const payload=JSON.stringify(changes);
     let free;
     for(const name of slots()){
       const value=sessionStorage.getItem(name);
       if(!value){free??=name;continue;}
       let items;
       try{items=await readDraft(value);}catch{continue;}
       if(epoch!==current)return false;
       if(JSON.stringify(items)===payload){tracked.set(name,changes);return true;}
     }
     if(!free||epoch!==current)return false;
     const iv=crypto.getRandomValues(new Uint8Array(12));
     const data=await crypto.subtle.encrypt({name:'AES-GCM',iv},key,new TextEncoder().encode(payload));
     if(epoch!==current||sessionStorage.getItem(free))return false;
     sessionStorage.setItem(free,encode(iv)+encode(new Uint8Array(data)));
     tracked.set(free,changes);return true;
   }catch{return false;}
 }
 function saved(json){
   if(!tracked.size)return;
   const committed=new Map(JSON.parse(json).notes.map(n=>[n.id,n]));
   for(const [name,items] of tracked){
     if(items.every(n=>same(committed.get(n.id),n))){
       try{sessionStorage.removeItem(name);tracked.delete(name);}catch{}
     }
   }
 }
 // Keep pending AI outlines separate from the five note snapshots.
 const mapAAD=new TextEncoder().encode('BlackBoxBrain AI outline v1');
 async function protectMap(id,text,previous){
   if(!key)return null;
   const current=epoch,iv=crypto.getRandomValues(new Uint8Array(12)),name=slot+'-map-'+id;
   try{
     const bytes=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:mapAAD},key,new TextEncoder().encode(JSON.stringify({id,text})));
     if(epoch!==current)return null;
     const value=encode(iv)+encode(new Uint8Array(bytes));
     sessionStorage.setItem(name,value);
     if(previous&&previous.name!==name)previous.remove();
     return mapCopy(name,value);
   }catch{return null;}
 }
 function mapCopy(name,value){
   return {name,remove(){try{if(sessionStorage.getItem(name)===value)sessionStorage.removeItem(name);}catch{}}};
 }
 function matchesOutline(map,text){
   if(!map?.mapCanvas)return false;
   const [title,...branches]=text.split('\n'),{nodes,edges}=map.mapCanvas;
   const root=nodes[0];
   if(!root||map.title!==title||root.title!==title||root.body!==''||
      branches.length!==nodes.length-1||edges.length!==branches.length)return false;
   const children=new Set(edges.filter(e=>e.from===root.id).map(e=>e.to));
   return branches.every((line,i)=>{
     const n=nodes[i+1],colon=line.indexOf(': ');
     return children.has(n.id)&&n.title===(colon>0?line.slice(0,colon):line)&&
       n.body===(colon>0?line.slice(colon+2):'');
   });
 }
 async function mapDrafts(current,broken){
   const maps=[];
   for(const {secret,base} of [{secret:key,base:slot},...legacy]){
     for(const name of Object.keys(sessionStorage).filter(s=>s.startsWith(base+'-map-'))){
       const value=sessionStorage.getItem(name);
       try{
         const bytes=await crypto.subtle.decrypt({name:'AES-GCM',iv:decode(value.slice(0,16)),additionalData:mapAAD},secret,decode(value.slice(16)));
         if(epoch!==current)return [];
         const {id,text}=JSON.parse(new TextDecoder().decode(bytes));
         if(name!==base+'-map-'+id||typeof text!=='string')throw Error();
         const copy=mapCopy(name,value);
         const existing=note(id);
         if(matchesOutline(existing,text)&&matchesOutline(BBBMapWorkspace.savedSubmap(id),text)){
           copy.remove();continue;
         }
         const conflict=!!existing||!!BBBMapWorkspace.getRootCanvas()?.mapTrash?.some(row=>row.entry.id===id);
         maps.push({id:conflict?uid():id,text,copy,conflict});
       }catch{broken.push({name,value});}
     }
   }
   return maps;
 }
 async function manage(auto=false){
   const current=epoch,groups=[],unique=new Map(),broken=[];
   let committed;
   if(!key)return;
   for(const {secret,base} of [{secret:key,base:slot},...legacy])for(const name of slots(base)){
     const value=sessionStorage.getItem(name);if(!value)continue;
     let draft;
     try{
       draft=await readDraft(value,secret);
       if(!Array.isArray(draft)||draft.some(n=>!n||typeof n.id!=='string'||typeof n.title!=='string'||typeof n.html!=='string'))throw Error();
     }catch{broken.push({name,value});continue;}
     if(epoch!==current)return;
     const entries=[];
     for(const n of draft){
       // A failed save can leave the editor identical to the only recovery copy.
       if(same(note(n.id),n)){
         if(!committed){
           committed=new Map();
           try{
             const result=await api.request('/api/workspace');
             if(epoch!==current)return;
             for(const item of result.data?.notes||[])if(item.kind==='note')committed.set(item.id,item);
           }catch{if(epoch!==current)return;} // Keep drafts when storage cannot be checked.
         }
         if(same(committed.get(n.id),n)&&same(note(n.id),n))continue;
       }
       const fingerprint=JSON.stringify([n.id,n.title,n.html]);
       if(!unique.has(fingerprint))unique.set(fingerprint,{source:n});
       entries.push(unique.get(fingerprint));
     }
     if(entries.length)groups.push({name,value,secret,entries});
     else if(sessionStorage.getItem(name)===value){sessionStorage.removeItem(name);tracked.delete(name);}
   }
   if(epoch!==current)return;
   const maps=await mapDrafts(current,broken);
   if(epoch!==current||auto&&!unique.size&&!broken.length&&!maps.length)return;
   const d=panel('Manage recovery drafts'),status=el(d,'p','');
   status.setAttribute('role','status');
   for(const draft of maps){
     const row=el(d,'section');
     el(row,'p','AI sub-map · '+draft.text.split('\n')[0]);
     if(draft.conflict)el(row,'p','This ID is already in use. Saving creates a separate sub-map.');
     button(row,'Review sub-map',()=>{d.close();BBBAssistant.reviewMap(null,draft);});
     button(row,'Discard sub-map draft',()=>{
       if(confirm('Permanently discard this unsaved outline?')){draft.copy.remove();row.remove();}
     });
   }
   if(!unique.size&&!broken.length&&!maps.length)status.textContent='No pending versions in this tab.';
   for(const {name,value} of broken){
     const row=el(d,'section');
     el(row,'p','Unreadable recovery snapshot. It may contain several notes.');
     button(row,'Discard unreadable snapshot',()=>{
       if(!confirm('Permanently discard this unreadable snapshot? This cannot be undone.'))return;
       if(epoch!==current||sessionStorage.getItem(name)!==value)return;
       sessionStorage.removeItem(name);tracked.delete(name);row.remove();
       status.textContent='Unreadable snapshot discarded. Other versions were kept.';
     });
   }
   if(!unique.size)return;
   el(d,'p','Select versions to recover as separate notes. Unselected versions stay encrypted in this tab.');
   let number=0;
   for(const entry of unique.values()){
     const label=el(d,'label'),box=el(label,'input');
     box.type='checkbox';box.checked=true;entry.box=box;
     label.append(' '+(++number)+' · '+entry.source.title+' · '+Math.ceil(new Blob([entry.source.html]).size/1024)+' KiB');
     const details=el(d,'details');el(details,'summary','Preview text');
     const t=document.createElement('template');t.innerHTML=entry.source.html;
     el(details,'p',t.content.textContent.slice(0,320));
   }
   button(d,'Recover selected',async b=>{
     const selected=[...unique.values()].filter(e=>e.box.checked);
     if(!selected.length){status.textContent='Select a version first.';return;}
     const copies=selected.map(({source:n})=>({...n,id:uid(),title:Array.from(n.title).slice(0,975).join('')+' (recovered)',kind:'note',favorite:false,folder:folders.includes(n.folder)?n.folder:folders[0]}));
     const chosen=new Set(selected),updates=[];
     b.disabled=true;
     try{
       for(const g of groups){
         const rest=g.entries.filter(e=>!chosen.has(e)).map(e=>e.source);
         if(rest.length===g.entries.length)continue;
         let replacement=null;
         if(rest.length){
           const iv=crypto.getRandomValues(new Uint8Array(12));
           const bytes=await crypto.subtle.encrypt({name:'AES-GCM',iv},g.secret,new TextEncoder().encode(JSON.stringify(rest)));
           replacement=encode(iv)+encode(new Uint8Array(bytes));
         }
         updates.push({...g,replacement});
       }
       if(current!==epoch||!d.open)return;
       await api.persist();
       if(current!==epoch||!d.open)return;
       if(updates.some(g=>sessionStorage.getItem(g.name)!==g.value))throw Error('Drafts changed. Close and reopen this panel.');
       api.checkRecovery(copies);
       const rollback=api.checkpoint();
       for(const n of copies)notes.push(n);
       navigate(copies.at(-1).id);
       try{await api.persist();}catch(error){await rollback();throw error;}
       if(current!==epoch)return;
       for(const g of updates){
         if(sessionStorage.getItem(g.name)!==g.value)continue;
         if(g.replacement)sessionStorage.setItem(g.name,g.replacement);
         else sessionStorage.removeItem(g.name);
         tracked.delete(g.name);
       }
       d.close();
     }catch(error){status.textContent=error.message;}finally{b.disabled=false;}
   });
 }
 async function unlock(){
   const current=++epoch;
   try{await refreshKeys();if(current===epoch)await manage(true);}
   catch{if(epoch===current)q('#status-right').textContent='Tab recovery unavailable. Check that edits save before leaving.';}
 }
 function clear(){
   endDrag();dismiss();epoch++;key=null;legacy=[];slot='';tracked.clear();reading=false;recent.length=colors.length=0;clearTimeout(statsTimer);
   document.querySelectorAll('dialog.bbb-plus').forEach(d=>{d.close();d.remove();});
 }
 return {fitsSelection,protectMap,selectionText,manage,valid,actions,palette,restoreFolder,record,rename,clear,refreshKeys,hasDrafts,unlock,protect,saved,panel,button,el};
})();
