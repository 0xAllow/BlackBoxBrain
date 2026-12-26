/* Small local lexical highlighter. Detection is a heuristic and always editable. */
window.BBBCode=(()=>{
 const languages=['auto','text','javascript','typescript','python','html','css','json','sql','bash','java','c','cpp','go','rust','yaml'];
 const escape=s=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const aliases={js:'javascript',ts:'typescript',py:'python',sh:'bash',shell:'bash',yml:'yaml'};
 function language(value){return aliases[value]|| (languages.includes(value)?value:'text');}
 function detect(text){
  if(/^\s*[\[{]/.test(text)){try{JSON.parse(text);return 'json';}catch{}}
  const tests=[['html',/<\/?(?:html|div|p|body|script|!DOCTYPE)\b/i],['python',/^\s*(?:def |class \w+.*:|from \w+ import |import \w+|if .*:)/m],['typescript',/\b(?:interface|type)\s+\w+|:\s*(?:string|number|boolean)\b/],['javascript',/\b(?:const|let|function|console\.log)\b|=>/],['sql',/\b(?:SELECT .* FROM|CREATE TABLE|INSERT INTO)\b/i],['bash',/^#!.*(?:bash|sh)|^\s*(?:export \w+=|echo |sudo )/m],['css',/[.#][\w-]+\s*\{|\b(?:color|display|margin)\s*:/],['rust',/\b(?:fn |let mut |impl )/],['go',/^package \w+|\bfunc \w+/m],['java',/\bpublic (?:class|static)\b/],['cpp',/#include|std::/],['yaml',/^\w[\w-]*:\s*\S/m]];
  return tests.find(([,re])=>re.test(text))?.[0]||'text';
 }
 function highlight(text,lang){
  if(lang==='text')return escape(text);
  const pattern=/(\/\/[^\n]*|\/\*[\s\S]*?\*\/|#[^\n]*|<!--[^]*?-->)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|(\b\d+(?:\.\d+)?\b)|(\b(?:const|let|var|function|return|if|else|for|while|class|import|from|def|try|except|raise|async|await|true|false|null|None|True|False|SELECT|FROM|WHERE|INSERT|INTO|CREATE|TABLE|export|public|static|void|int|fn|func|package|interface|type|new|throw|extends)\b)/g;
  let out='',last=0;for(const m of text.matchAll(pattern)){out+=escape(text.slice(last,m.index));const token=m[1]?'comment':m[2]?'string':m[3]?'number':'keyword';out+=`<span data-token="${token}">${escape(m[0])}</span>`;last=m.index+m[0].length;}return out+escape(text.slice(last));
 }
 const $=s=>document.querySelector(s);let selected=null;
 function decorate(pre){let code=pre.querySelector('code');if(!code){code=document.createElement('code');code.textContent=pre.textContent;pre.replaceChildren(code);}const manual=pre.dataset.codeMode;const lang=manual&&manual!=='auto'?language(manual):detect(code.textContent);pre.dataset.language=lang;code.innerHTML=highlight(code.textContent,lang);}
 const original=renderNote;renderNote=function(n){original(n);selected=null;$('#note-editor').querySelectorAll('pre').forEach(decorate);$('.note-toolbar')?.insertAdjacentHTML('beforeend',`<span class="tool-sep"></span><button class="tool-btn" data-code-insert>Code block</button><select id="code-language" class="toolbar-select" aria-label="Code language">${languages.map(l=>`<option value="${l}">${l==='auto'?'Auto detect':l}</option>`).join('')}</select><button class="tool-btn" data-code-copy>Copy Code</button>`);};
 function current(){return selected?.isConnected&&$('#note-editor')?.contains(selected)?selected:$('#note-editor pre');}
 function insert(text='',mode='auto',replaceBlock=null){
  const editor=$('#note-editor');if(!editor)return;const pre=document.createElement('pre');pre.dataset.codeMode=language(mode);pre.textContent=text;decorate(pre);const selection=window.getSelection();let range=selection.rangeCount?selection.getRangeAt(0):null;if(replaceBlock)replaceBlock.replaceWith(pre);else if(!range||!editor.contains(range.commonAncestorContainer)){editor.append(pre);}else{range.deleteContents();let block=range.startContainer.nodeType===3?range.startContainer.parentElement:range.startContainer;while(block&&block.parentElement!==editor)block=block.parentElement;if(block&&block!==editor)block.after(pre);else editor.append(pre);}const after=document.createElement('p');after.innerHTML='<br>';pre.after(after);selected=pre;const next=document.createRange();next.selectNodeContents(pre.querySelector('code'));next.collapse(false);selection.removeAllRanges();selection.addRange(next);editor.focus();BBBEditorTools.commit();
 }
 document.addEventListener('mousedown',e=>{if(e.target.closest('[data-code-insert],[data-code-copy]'))e.preventDefault();});
 document.addEventListener('click',e=>{const pre=e.target.closest('#note-editor pre');if(pre){selected=pre;$('#code-language').value=pre.dataset.codeMode||'auto';}if(e.target.closest('[data-code-insert]'))insert();if(e.target.closest('[data-code-copy]')){const pre=current();if(pre)void navigator.clipboard.writeText(pre.textContent).catch(()=>alert('Copy failed. Select and copy the code manually.'));}});
 document.addEventListener('change',e=>{if(e.target.id!=='code-language')return;const pre=current();if(pre){pre.dataset.codeMode=e.target.value;decorate(pre);BBBEditorTools.commit();}});
 document.addEventListener('focusout',e=>{if(!e.target.closest?.('#note-editor'))return;const pre=e.target.closest?.('#note-editor pre')||current();if(pre&&document.querySelector('#note-editor')?.contains(pre)){decorate(pre);BBBEditorTools.commit();}});
 document.addEventListener('keydown',e=>{const pre=e.target.closest('#note-editor pre')||window.getSelection()?.anchorNode?.parentElement?.closest('#note-editor pre');if(!pre){if(e.key==='Enter'&&e.target.closest('#note-editor')){let block=window.getSelection()?.anchorNode?.parentElement;while(block&&block.parentElement!==$('#note-editor'))block=block.parentElement;const fence=block?.textContent.match(/^```([\w+-]*)$/);if(fence){e.preventDefault();insert('',fence[1]||'auto',block);}}return;}if(!['Tab','Enter'].includes(e.key))return;e.preventDefault();document.execCommand('insertText',false,e.key==='Tab'?'    ':'\n');});
 document.addEventListener('paste',e=>{if(!e.target.closest('#note-editor'))return;const text=e.clipboardData?.getData('text/plain')||'',m=text.match(/^```([\w+-]*)\r?\n([\s\S]*?)\r?\n```\s*$/);if(m){e.preventDefault();insert(m[2],m[1]||'auto');}});
 window.BBBCodeCleanup=()=>{selected=null;};
 return {detect,highlight,language,refreshActive(){const pre=window.getSelection()?.anchorNode?.parentElement?.closest('#note-editor pre');if(pre){selected=pre;if(!pre.dataset.codeMode||pre.dataset.codeMode==='auto')pre.dataset.language=detect(pre.textContent);}}};
})();
