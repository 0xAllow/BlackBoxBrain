/* User-exported backups are verified read-only; restore preparation is a separate action. */
(()=>{
 const $=s=>document.querySelector(s),api=window.BBBBackend,dialog=$('#settings-dialog');
 if(!api||!dialog)return;
 const FILE_NAME='BlackBoxBrain.backup',MAX_FILE_BYTES=96*1024*1024+52;
 let pending=null,epoch=0;
 dialog.querySelector('.settings-layout>nav').insertAdjacentHTML('beforeend','<button data-settings-tab="backup" aria-current="false">Backup & Restore</button>');
 dialog.querySelector('.settings-body').insertAdjacentHTML('beforeend',`<section id="backup-panel" hidden>
  <h3>Backup & Restore</h3>
  <p class="ui-subtle">An encrypted backup includes the managed workspace, including saved PDFs, indexed text, note attachments and API settings. Python packages, models and unsaved PDF drafts are excluded. Your workspace login password stays unchanged when you restore.</p>
  <form id="backup-create">
   <label>Backup password<input type="password" name="password" class="property-input" minlength="12" maxlength="1024" autocomplete="new-password" required></label>
   <label>Confirm backup password<input type="password" name="confirm" class="property-input" minlength="12" maxlength="1024" autocomplete="new-password" required></label>
   <button type="submit" class="module-button primary">Create encrypted backup</button>
  </form>
  <hr>
  <details id="auto-box">
   <summary>Automatic backups <span id="auto-state">· Off</span></summary>
   <p class="ui-subtle">Save verified copies in data/automatic-backups while unlocked. Store the separate backup password in a safe place. This device encrypts the schedule with your vault key. Keep an additional copy on another drive.</p>
   <form id="auto-form">
    <div class="auto-options">
     <label>Back up changes<select name="hours" class="property-input">
      <option value="1">Hourly</option><option value="6">Every 6 hours</option><option value="12">Every 12 hours</option><option value="24" selected>Daily</option><option value="168">Weekly</option>
     </select></label>
     <label>Copies to keep<input class="property-input" type="number" required name="keep" value="7" min="1" max="30"></label>
    </div>
    <label>Backup password<input class="property-input" autocomplete="new-password" name="password" type="password" required minlength="12" maxlength="1024"></label>
    <label>Confirm backup password<input class="property-input" autocomplete="new-password" name="confirm" type="password" required minlength="12" maxlength="1024"></label>
    <button class="module-button primary" type="submit">Save and back up</button>
    <button id="auto-run" type="button" class="find-button" hidden>Run now</button>
    <button id="auto-off" type="button" class="find-button" hidden>Disable</button>
    <p id="auto-message" class="ui-subtle" role="status"></p>
   </form>
  </details>
  <hr>
  <form id="backup-inspect">
   <label>Backup file<input type="file" name="file" accept=".backup" required></label>
   <label>Backup password<input type="password" name="password" class="property-input" minlength="12" maxlength="1024" autocomplete="off" required></label>
   <button type="submit" value="verify" class="module-button secondary">Verify Backup</button>
   <button type="submit" value="prepare" class="module-button secondary">Prepare Restore</button>
  </form>
  <p class="ui-subtle">Verify checks the file and password without changing your workspace. Only .backup files created by BlackBoxBrain are supported. Renaming an older backup will not convert it.</p>
  <p id="backup-summary" hidden></p>
  <div id="backup-confirm" hidden>
   <p id="backup-restore-notice"></p>
   <label><input id="backup-consent" type="checkbox"> Replace my current workspace and settings with this backup</label>
   <button id="backup-restore" type="button" class="module-button primary" disabled>Restore Backup</button>
  </div>
  <h4>Encrypted recovery points</h4>
  <select disabled id="backup-recovery" class="property-input" aria-label="Encrypted recovery point"></select>
  <button disabled id="backup-recover" type="button" class="find-button">Recover previous workspace</button>
  <p id="backup-message" role="status"></p>
 </section>`);
 const auto=$('#auto-form'),report=$('#auto-message'),autoState=$('#auto-state');
 let autoEpoch=0;
 async function schedule(data){
  const current=++autoEpoch;
  const buttons=[...auto.querySelectorAll('button')];
  buttons.forEach(b=>b.disabled=true);
  report.textContent=data?'Updating…':'Checking schedule…';
  try{
   if(data&&data.action!=='disable')await api.persist();
   if(current!==autoEpoch)return;
   const result=await api.request('/api/backup/automatic',data?{method:'POST',data}:{});
   if(current!==autoEpoch)return;
   auto.elements.keep.value=result.keep;auto.elements.hours.value=result.hours;
   $('#auto-off').hidden=$('#auto-run').hidden=!result.enabled;
   autoState.textContent=result.failed?'· Check backup':result.enabled?'· On':'· Off';
   report.textContent=result.failed?'Backup failed. Check free space and permissions.':result.last?'Last verified copy · '+new Date(result.last*1000).toLocaleString('en-GB'):'No schedule active. Existing copies are preserved.';
  }catch(error){if(current===autoEpoch){report.textContent=error.message;autoState.textContent='· Check settings';$('#auto-off').hidden=false;}}
  finally{if(current===autoEpoch)buttons.forEach(b=>b.disabled=false);}
 }
 auto.onsubmit=e=>{
  e.preventDefault();
  const fields=auto.elements,password=fields.password.value;
  if(password!==fields.confirm.value){report.textContent='Passwords do not match.';return;}
  fields.password.value=fields.confirm.value='';
  void schedule({password,keep:Number(fields.keep.value),hours:Number(fields.hours.value)});
 };
 $('#auto-run').onclick=()=>void schedule({action:'run'});
 $('#auto-off').onclick=()=>void schedule({action:'disable'});
 const create=$('#backup-create'),inspect=$('#backup-inspect'),summary=$('#backup-summary');
 const consent=$('#backup-consent'),restore=$('#backup-restore');
 const message=t=>$('#backup-message').textContent=t;
 function resetPreview(){
  pending=null;consent.checked=false;restore.disabled=true;$('#backup-confirm').hidden=true;
  summary.hidden=true;summary.textContent='';$('#backup-restore-notice').textContent='';
 }
 function download(blob,name){const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 async function recovered(result){
  const p=result.preferences;
  if(p?.theme&&['light','dark'].includes(p.theme)){
   document.documentElement.dataset.theme=p.theme;
   try{localStorage.setItem('bbb-theme',p.theme);}catch{/* Browser storage is optional. */}
  }
  message('Restored. Reloading to load the restored workspace.');await api.lock();location.reload();
 }
 function formatSummary(counts){
  return `${counts.notes} notes, ${counts.maps} maps, ${counts.map_elements} map elements, ${counts.folders} folders, ${counts.pdfs} saved PDFs, ${counts.attachments} note attachments, ${counts.trash_items} items in Trash.`;
 }
 async function encodeFile(file){
  if(!file)throw Error('Choose a BlackBoxBrain backup file.');
  if(!/\.backup$/i.test(file.name))throw Error('Choose a .backup file created by BlackBoxBrain. Older .bbbbackup files are not supported.');
  if(file.size>MAX_FILE_BYTES)throw Error('Choose a backup of at most 96 MiB plus its encryption header.');
  const bytes=new Uint8Array(await file.arrayBuffer());let encoded='';
  for(let i=0;i<bytes.length;i+=32768)encoded+=String.fromCharCode(...bytes.subarray(i,i+32768));
  return btoa(encoded);
 }
 document.addEventListener('click',e=>{
  const tab=e.target.closest('[data-settings-tab]');
  if(tab?.dataset.settingsTab==='backup'){
   e.stopImmediatePropagation();
   dialog.querySelectorAll('.settings-body>section').forEach(p=>p.hidden=p.id!=='backup-panel');
   dialog.querySelectorAll('[data-settings-tab]').forEach(b=>b.setAttribute('aria-current',b===tab?'page':'false'));
   const current=epoch;
   void schedule();
   api.request('/api/backup/recovery').then(r=>{
    if(current!==epoch)return;
    const items=r.points.map(id=>{const option=document.createElement('option');option.value=id;option.textContent=r.times?.[id]?new Date(r.times[id]).toLocaleString('en-GB')+' · '+id.slice(15,23):id;return option;});
    const select=$('#backup-recovery');
    select.replaceChildren(...(items.length?items:[new Option('No recovery points available','')]));
    select.disabled=recover.disabled=!items.length;
   }).catch(error=>{if(current===epoch)message(error.message);});
  }else if(tab||e.target.closest('[data-ui="settings"]'))$('#backup-panel').hidden=true;
 },{capture:true});
 inspect.elements.file.addEventListener('change',()=>{epoch++;resetPreview();message('');});
 consent.addEventListener('change',()=>{restore.disabled=!pending||!consent.checked;});
 create.addEventListener('submit',async e=>{
  e.preventDefault();const button=create.querySelector('button');if(button.disabled)return;
  const password=create.elements.password.value,repeat=create.elements.confirm.value,current=epoch;
  create.elements.password.value=create.elements.confirm.value='';button.disabled=true;
  try{
   if(password!==repeat)throw Error('Backup passwords do not match.');
   await api.persist();
   if(current!==epoch)return;
   const blob=await api.download('/api/backup/export',{method:'POST',data:{password,preferences:{theme:document.documentElement.dataset.theme,navigation:window.BBBNavigation?.get()||false}}});
   if(current!==epoch)return;
   download(blob,FILE_NAME);message('Backup encrypted. Verify the downloaded file with Verify Backup and keep its password separately.');
  }catch(error){if(current===epoch)message(error.message);}
  finally{button.disabled=false;}
 });
 inspect.addEventListener('submit',async e=>{
  e.preventDefault();const buttons=[...inspect.querySelectorAll('button[type="submit"]')];
  if(buttons.some(b=>b.disabled))return;
  const prepare=e.submitter?.value==='prepare',file=inspect.elements.file.files[0],password=inspect.elements.password.value,current=++epoch;
  inspect.elements.password.value='';resetPreview();message(prepare?'Preparing restore preview…':'Verifying backup…');buttons.forEach(b=>b.disabled=true);
  try{
   const encoded=await encodeFile(file);
   if(current!==epoch)return;
   if(prepare)await api.persist();
   if(current!==epoch)return;
   const result=await api.request(prepare?'/api/backup/inspect':'/api/backup/verify',{method:'POST',data:{file:encoded,password}});
   if(current!==epoch)return;
   summary.hidden=false;summary.textContent=formatSummary(result);
   if(prepare){
    pending=result.token;$('#backup-restore-notice').textContent=result.notice;$('#backup-confirm').hidden=false;
    message('Restore preview ready. Nothing has been restored.');
   }else message('Backup verified. Nothing in your workspace was changed.');
  }catch(error){if(current===epoch)message(error.message);}
  finally{buttons.forEach(b=>b.disabled=false);}
 });
 restore.addEventListener('click',async ()=>{
  if(restore.disabled||!pending||!consent.checked)return;
  const current=epoch,token=pending;restore.disabled=true;
  try{await api.persist();if(current!==epoch||pending!==token||!consent.checked)return;await recovered(await api.request('/api/backup/restore',{method:'POST',data:{token,confirm:true}}));}
  catch(error){if(current===epoch){resetPreview();message(error.message);}}
 });
 const recover=$('#backup-recover');
 recover.addEventListener('click',async ()=>{
  const id=$('#backup-recovery').value;
  if(!id||recover.disabled||!confirm('Replace the current workspace with this encrypted recovery point?'))return;
  const current=epoch;recover.disabled=true;
  try{
   await api.persist();const w=await api.request('/api/workspace');
   await recovered(await api.request('/api/backup/recover',{method:'POST',data:{id,revision:w.revision,confirm:true}}));
  }catch(error){if(current===epoch)message(error.message);}finally{recover.disabled=false;}
 });
 window.BBBBackup={clear(){epoch++;autoEpoch++;auto.reset();autoState.textContent='';report.textContent='';$('#auto-box').open=false;create.reset();inspect.reset();resetPreview();message('');
 $('#backup-recovery').replaceChildren();$('#backup-recovery').disabled=recover.disabled=true;}};
})();
