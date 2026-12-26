/* Rich text colors use portable HTML spans inside Markdown exports. */
(()=>{
 window.BBBColors={clear(){selection=null;}};let selection=null;const $=s=>document.querySelector(s);
 document.addEventListener('selectionchange',()=>{const s=window.getSelection();if(s.rangeCount&&$('#note-editor')?.contains(s.anchorNode)&&$('#note-editor')?.contains(s.focusNode))selection=s.getRangeAt(0).cloneRange();});
 const original=renderNote;renderNote=function(n){original(n);selection=null;const picker=$('#text-color');picker.insertAdjacentHTML('afterend',`<span class="note-colors" role="group" aria-label="Text color">${['#ef4444','#eab308','#22c55e','#60a5fa','#a88bfa'].map(c=>`<button type="button" class="color-swatch" data-note-color="${c}" style="background:${c}" aria-label="Text color ${c}"></button>`).join('')}<input id="note-color-hex" class="toolbar-select" aria-label="Custom HEX text color" placeholder="#RRGGBB" maxlength="7" size="8"><button class="tool-btn" data-apply-note-color>Apply</button><button class="tool-btn" data-reset-note-color>Reset color</button></span>`);};
 function apply(color){const editor=$('#note-editor');if(!editor||!selection||selection.collapsed||!editor.contains(selection.commonAncestorContainer)){alert('Select text in the current note first.');return;}if(color!==null&&!/^#[\da-f]{6}$/i.test(color)){alert('Enter a valid six-digit HEX color.');return;}
  BBBSearch.clean(editor);const range=selection,fragment=range.extractContents();for(const el of fragment.querySelectorAll('[style],font[color],[data-bbb-color]')){el.style.removeProperty('color');el.removeAttribute('color');el.removeAttribute('data-bbb-color');}
  const span=document.createElement('span');if(color===null)span.dataset.bbbColor='default';else span.style.color=color;span.append(fragment);range.insertNode(span);range.selectNodeContents(span);const s=window.getSelection();s.removeAllRanges();s.addRange(range);selection=range.cloneRange();BBBEditorTools.commit();BBBEditorTools.find();
 }
 document.addEventListener('mousedown',e=>{if(e.target.closest('[data-note-color],[data-apply-note-color],[data-reset-note-color]'))e.preventDefault();});
 document.addEventListener('click',e=>{const swatch=e.target.closest('[data-note-color]');if(swatch)apply(swatch.dataset.noteColor);if(e.target.closest('[data-apply-note-color]'))apply($('#note-color-hex').value);if(e.target.closest('[data-reset-note-color]'))apply(null);});
 document.addEventListener('change',e=>{if(e.target.id==='text-color'){e.stopImmediatePropagation();apply(e.target.value);}},{capture:true});
})();
