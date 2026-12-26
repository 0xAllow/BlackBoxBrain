/* Idea Map cards can refer to an existing note without copying its contents. */
(()=>{
 const selectedCard=()=>note(state.active)?.kind==='canvas'
  ? state.canvas.nodes.find(card=>card.id===state.selectedNode) : undefined;
 const savedNote=id=>typeof id==='string'?notes.find(entry=>entry.id===id&&entry.kind==='note'):undefined;
 const create=(tag,text,className)=>{
  const element=document.createElement(tag);
  if(text!==undefined)element.textContent=text;
  if(className)element.className=className;
  return element;
 };
 const button=(label,action)=>{
  const element=create('button',label,'tool-btn');
  element.type='button';
  element.addEventListener('click',action);
  return element;
 };
 function updateLink(card,id){
  if(selectedCard()!==card||(id!==undefined&&!savedNote(id))||card.noteLinkId===id)return;
  canvasSnapshot();
  if(id===undefined)delete card.noteLinkId;
  else card.noteLinkId=id;
  renderRight();
  document.querySelector('[data-map-note-edit]')?.focus();
  void window.BBBBackend?.persist().catch(()=>{});
 }
 function editLink(section,card,trigger){
  if(selectedCard()!==card)return;
  const choices=notes.filter(entry=>entry.kind==='note').sort((a,b)=>
   (a.title||'').localeCompare(b.title||'')||(a.folder||'').localeCompare(b.folder||''));
  const panel=create('div');
  const label=create('label','Existing note','property-label');
  const select=create('select',undefined,'property-input');
  const blank=create('option','Choose a note');blank.value='';select.append(blank);
  for(const entry of choices){
   const labelText=(entry.title||'Untitled note')+(entry.folder?' ('+entry.folder+')':'');
   const option=create('option',labelText);option.value=entry.id;select.append(option);
  }
  select.value=savedNote(card.noteLinkId)?.id??'';
  label.append(select);
  const apply=button('Save link',()=>{if(select.value)updateLink(card,select.value);});
  apply.disabled=!select.value;
  select.addEventListener('change',()=>{apply.disabled=!select.value;});
  const cancel=button('Cancel',()=>{panel.remove();trigger.hidden=false;trigger.focus();});
  panel.append(label,apply,cancel);
  trigger.hidden=true;section.append(panel);select.focus();
 }
 const original=renderRight;
 renderRight=function(){
  original.apply(this,arguments);
  const card=selectedCard(),host=document.querySelector('#right-content .right-body');
  if(!card||!host)return;
  const section=create('section',undefined,'right-section');
  section.append(create('h4','Linked note'));
  const linked=savedNote(card.noteLinkId),canLink=notes.some(entry=>entry.kind==='note');
  section.append(create('p',linked?(linked.title||'Untitled note'):
   card.noteLinkId?'The linked note is no longer available.':
   canLink?'No note linked.':'Create a note first to link it to this card.','right-hint'));
  if(linked)section.append(button('Open note',()=>{
   if(selectedCard()===card&&savedNote(card.noteLinkId))navigate(card.noteLinkId);
  }));
  if(canLink){
   const edit=button(card.noteLinkId?'Change link':'Link note',()=>editLink(section,card,edit));
   edit.dataset.mapNoteEdit='';section.append(edit);
  }
  if(card.noteLinkId)section.append(button('Remove link',()=>updateLink(card,undefined)));
  host.append(section);
 };
})();
