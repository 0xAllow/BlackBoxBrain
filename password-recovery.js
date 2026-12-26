/* Offline recovery UI. No recovery codes or passwords are stored in the browser. */
(()=>{
  const api=window.BBBBackend;
  const login=document.querySelector('#login-form'),security=document.querySelector('#security-panel');
  if(!api||!login||!security)return;
  const element=(tag,label)=>{const item=document.createElement(tag);if(label!==undefined)item.textContent=label;return item;};
  const button=(label,action)=>{
    const item=element('button',label);item.type='button';item.className='module-button secondary';
    item.addEventListener('click',action);return item;
  };
  const entry=(id,label,type,auto)=>{
    const field=element('div'),caption=element('label',label),input=element('input');
    caption.htmlFor=input.id=id;input.type=type;input.autocomplete=auto;input.required=true;
    input.spellcheck=false;input.className='property-input';input.maxLength=type==='password'?1024:160;
    field.append(caption,input);return {field,input};
  };
  const dialog=element('dialog');dialog.id='password-recovery-dialog';dialog.className='settings-dialog';
  dialog.setAttribute('aria-labelledby','password-recovery-title');document.body.append(dialog);
  let busy=false,version=0;
  const forgot=button('Forgot password?',showRecover);forgot.id='forgot-password';login.querySelector('.login-note').before(forgot);
  const section=element('section'),info=element('p');
  const enable=button('Set up recovery code',offer);enable.id='setup-recovery-code';
  section.append(element('h4','Offline password recovery'),info,enable);security.append(section);
  let activeCode=false,setupConfirm=null;
  function setEnabled(enabled,initialized=api.workspaceInitialized,support=api.recoverySetupSupported){
    activeCode=enabled;
    const identityAllows=['ready','disabled',undefined].includes(api.vaultIdentity);
    const showForgot=initialized===true&&identityAllows;
    forgot.hidden=!showForgot;forgot.style.display=showForgot?'':'none';
    const showSetup=initialized===false&&support===true&&identityAllows;
    if(showSetup&&!setupConfirm){
      setupConfirm=entry('setup-password-confirm','Confirm new password','password','new-password');
      setupConfirm.input.minLength=12;
      setupConfirm.field.className='setup-confirm';
      setupConfirm.input.placeholder='Repeat your password';
      setupConfirm.field.append(element('p','Save the offline recovery code shown after creating your password.'));
      login.querySelector('#login-message').before(setupConfirm.field);
    }else if(!showSetup&&setupConfirm){
      setupConfirm.input.value='';setupConfirm.field.remove();setupConfirm=null;
    }
    const password=login.querySelector('#login-password');
    if(password){
      password.autocomplete=showSetup?'new-password':'current-password';
      password.placeholder=showSetup?'At least 12 characters':'Password';
    }
    info.textContent=enabled?'A code is enabled. Replacing it invalidates the previous code for this database.':'Set up a code to reset a forgotten password without losing your workspace.';
    enable.textContent=enabled?'Replace recovery code':'Set up recovery code';
  }
  function frame(title){
    const header=element('header'),heading=element('h2',title),close=button('Close',()=>{if(!busy)closeRecovery();});
    heading.id='password-recovery-title';header.append(heading,close);
    const body=element('section');body.style.padding='14px 20px';
    body.style.maxHeight='72vh';body.style.overflow='auto';
    wipeFields();
    dialog.replaceChildren(header,body);
    if(!dialog.open)dialog.showModal();
    return body;
  }
  function savedCode(code){
    const label=element('label','Recovery code'),field=element('textarea');
    label.htmlFor=field.id='recovery-code-display';field.readOnly=true;field.rows=2;field.spellcheck=false;
    field.className='property-input';field.value=code;
    return [label,field,element('p','Keep this code somewhere separate from the database. Whoever has both can unlock this workspace.')];
  }
  function status(){const item=element('p');item.setAttribute('role','status');return item;}
  function action(form,label,handler,feedback){
    const submit=element('button',label);submit.type='submit';submit.className='module-button primary';form.append(submit);
    form.addEventListener('submit',async e=>{
      e.preventDefault();if(busy)return;
      const run=version;busy=true;submit.disabled=true;feedback.textContent='';
      try{await handler(run);}
      catch(error){if(run===version&&dialog.open)feedback.textContent=error.message;}
      finally{if(run===version){busy=false;submit.disabled=false;}}
    });
  }
  function offer(){
    const replacing=activeCode;
    const body=frame(replacing?'Replace recovery code':'Set up recovery code'),form=element('form'),feedback=status();
    const password=entry('recovery-current-password','Current password','password','current-password');
    body.append(element('p',replacing?'Enter your password to generate a new code. The current code stays valid until the replacement succeeds.':'Enter your password to generate and enable a code. The app shows it only after it is ready to use.'),form,feedback);
    form.append(password.field);
    action(form,replacing?'Generate replacement code':'Generate and enable recovery code',async run=>{
      const current=password.input.value;password.input.value='';
      const result=await api.request('/api/auth/recovery-code',{method:'POST',data:{current_password:current,generate:true,confirm:true}});
      if(run!==version||!dialog.open)return;
      if(result.recovery_enabled!==true||typeof result.recovery_code!=='string')throw Error('No recovery code was returned. Check that you opened the current launcher.');
      api.recoveryEnabled=true;setEnabled(true);
      display(result.recovery_code,!replacing,'',replacing?'The previous code no longer unlocks this workspace. Save the replacement now.':'');
    },feedback);
  }
  function showRecover(){
    if(!activeCode){
      frame('Password recovery is not enabled').append(element('p',
        'No recovery code is active for this workspace. Make sure this is the same address you used to create your password. A recovery code is activated at new workspace setup, or after unlocking in Settings > Security. An independent encrypted backup can be restored into a separate workspace.'));
      return;
    }
    const body=frame('Recover the workspace'),form=element('form'),feedback=status();
    const code=entry('recovery-code-entry','Offline recovery code','password','off');
    const password=entry('recovery-new-password','New password','password','new-password');
    const confirm=entry('recovery-new-confirm','Confirm new password','password','new-password');
    password.input.minLength=confirm.input.minLength=12;
    body.append(element('p','Enter the code you saved before being locked out. The used code will be replaced.'),form,feedback);
    form.append(code.field,password.field,confirm.field);
    action(form,'Reset password',async ()=>{
      if(password.input.value!==confirm.input.value)throw Error('New passwords do not match.');
      const savedCode=code.input.value,next=password.input.value;
      code.input.value=password.input.value=confirm.input.value='';
      await api.unlockWithRecovery(savedCode,next);
    },feedback);
  }
  function display(code,first=false,warning='',message=''){
    if(typeof code!=='string')return;
    const body=frame(first?'Save your offline recovery code':'Save your replacement recovery code');
    body.append(element('p',message||(first?'Recovery is enabled. Save this code now; it will not be shown again.':
      'Your password has changed. The previous code no longer unlocks this database.')), ...savedCode(code));
    if(warning){const notice=status();notice.textContent=warning;body.append(notice);}
    version++;busy=false;
  }
  function wipeFields(){dialog.querySelectorAll('input,textarea').forEach(item=>{item.value='';});}
  function clear(){
    version++;busy=false;
    wipeFields();dialog.replaceChildren();
  }
  function closeRecovery(){dialog.close();clear();}
  dialog.addEventListener('cancel',e=>{e.preventDefault();if(!busy)closeRecovery();});
  dialog.addEventListener('close',()=>{if(!dialog.open)clear();});
  window.addEventListener('bbb-workspace-locked',()=>{if(dialog.open)dialog.close();clear();});
  window.BBBPasswordRecovery={setEnabled,offer,display,confirmSetup:password=>Boolean(setupConfirm&&setupConfirm.input.value===password),clearSetup:()=>{if(setupConfirm)setupConfirm.input.value='';}};
  setEnabled(Boolean(api.recoveryEnabled));
})();
