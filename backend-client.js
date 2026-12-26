/* Live transport only. No fallback to demonstration data and no persisted bearer/API keys. */
window.BBBBackend = (() => {
  let token=null,files=[],pendingPDFs=[],controller=null,extracting=false;
  function connectionError(streaming=false){const error=Error(streaming?'Connection to the BlackBoxBrain backend was interrupted during generation. Check conversation history and provider usage before retrying.':'The browser could not reach the BlackBoxBrain backend. Start BlackBoxBrain again and open http://127.0.0.1:4176/. Do not open index.html directly.');error.category='backend_connection';return error;}
  async function localFetch(path,options){
    try{return await fetch(path,options);}
    catch(error){if(error.name==='AbortError')throw error;throw connectionError();}
  }
  async function request(path,{method='GET',data,raw,headers={},signal}={}){
    const authToken=token;const response=await localFetch(path,{method,signal,headers:{...(token?{Authorization:'Bearer '+token}:{}),...(data?{'Content-Type':'application/json'}:{}),...headers},body:raw??(data?JSON.stringify(data):undefined),cache:'no-store',credentials:'omit',redirect:'error'});
    const result=await response.json();if(authToken&&authToken!==token)throw Error('The session changed while the request was running.');
    if(!response.ok){if(response.status===401&&authToken&&authToken===token)window.dispatchEvent(new Event('bbb-session-expired'));const error=new Error(result.error||'Backend request failed.');error.status=response.status;error.category=result.error_category;error.partial=result.partial;error.diagnostics=result.diagnostics;throw error;}
    return result;
  }
  async function cancelExtraction(){controller?.abort();}
  async function stream(path,data,onEvent,signal){
    const authToken=token;
    const response=await localFetch(path,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(data),credentials:'omit',cache:'no-store',redirect:'error',signal});
    if(!response.ok){const result=await response.json();if(response.status===401&&authToken&&authToken===token)window.dispatchEvent(new Event('bbb-session-expired'));const error=new Error(result.error||'Generation failed.');error.category=result.error_category;throw error;}
    if(!response.body)throw connectionError(true);
    const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='',total=0,terminal=false;
    try{while(true){let part;try{part=await reader.read();}catch(error){if(error.name==='AbortError')throw error;throw connectionError(true);}const {value,done}=part;if(done)break;if(authToken!==token)throw Error('The session changed during generation.');total+=value.length;if(total>4*1024*1024)throw Error('Response exceeds the size limit.');buffer+=decoder.decode(value,{stream:true});let end;while((end=buffer.indexOf('\n\n'))>=0){const event=buffer.slice(0,end);buffer=buffer.slice(end+2);for(const line of event.split('\n'))if(line.startsWith('data: ')){const data=JSON.parse(line.slice(6));if(['done','error'].includes(data.type))terminal=true;onEvent(data);}}}if(!terminal)throw connectionError(true);}
    finally{await reader.cancel().catch(()=>{});}
  }
  return {
    request,
    stream,
    async login(password,setup,enableRecovery=false,pairVault=false){const result=await request('/api/auth/'+(setup?'setup':'login'),{method:'POST',data:{password,...(setup&&enableRecovery?{enable_recovery:true}:{}),...(!setup&&pairVault?{pair_vault:true}:{})}});token=result.token;return result;},
    async recoverPassword(code,newPassword){const result=await request('/api/auth/recover',{method:'POST',data:{code,new_password:newPassword}});token=result.token;return result;},
    async changePassword(current,newPassword){const result=await request('/api/auth/change-password',{method:'POST',data:{current_password:current,new_password:newPassword}});token=result.token;return result;},
    async lock(){const previous=token;token=null;controller?.abort();files=[];pendingPDFs=[];if(previous)await fetch('/api/auth/lock',{method:'POST',headers:{Authorization:'Bearer '+previous},credentials:'omit',keepalive:true}).catch(()=>{});},
    selectFiles(selected){if(!extracting){pendingPDFs=[];files.push(...selected);}},
    removeFile(index){if(!extracting){pendingPDFs=[];files.splice(index,1);}},clearFiles(){files=[];pendingPDFs=[];if(extracting)void cancelExtraction().catch(()=>{});},
    cancelExtraction,
    async download(path,{method='GET',data}={}){const authToken=token;const response=await localFetch(path,{method,headers:{Authorization:'Bearer '+token,...(data?{'Content-Type':'application/json'}:{})},body:data?JSON.stringify(data):undefined,credentials:'omit',cache:'no-store',redirect:'error'});if(!response.ok){if(response.status===401&&authToken&&authToken===token)window.dispatchEvent(new Event('bbb-session-expired'));let message='Export request failed.';try{message=(await response.json()).error||message;}catch{}throw Error(message);}const blob=await response.blob();if(authToken!==token)throw Error('The session changed while exporting.');return blob;},
    readingPDFs:()=>extracting,
    pendingPDFCount:()=>pendingPDFs.length,
    async savePDFs(){
      const session=token;let saved=0;
      for(const entry of [...pendingPDFs]){
        if(!session||session!==token)throw Error('Unlock again to save a PDF.');
        try{
          await request('/api/pdfs/save',{method:'POST',raw:entry.file,headers:{'Content-Type':'application/pdf','X-File-Name':encodeURIComponent(entry.file.name)}});
          pendingPDFs=pendingPDFs.filter(item=>item!==entry);saved++;
        }catch(error){return {saved,error:error.message};}
      }
      return {saved};
    },
    async extract(){
      if(extracting||!files.length||files.length>10)throw Error('Choose up to 10 PDFs.');
      const current=new AbortController(),selected=[...files],texts=[],errors=[];
      let thumbnail='';
      controller=current;extracting=true;pendingPDFs=[];
      try{
        for(const [index,file] of selected.entries()){
          window.dispatchEvent(new CustomEvent('bbb-pdf-progress',{detail:{file_name:file.name,file_index:index+1,file_count:selected.length}}));
          try{
            const r=await request('/api/pdfs/extract'+(index===0?'?preview=1':''),{method:'POST',raw:file,signal:current.signal,headers:{'Content-Type':'application/pdf'}});
            if(current.signal.aborted)break;
            if(index===0&&r.thumbnail)thumbnail=r.thumbnail;
            const pages=r.pages.map(p=>`## Page ${p.page}\n\n${p.text}`).join('\n\n');
            texts.push(`# ${file.name}\n\n${pages}`);
            pendingPDFs.push({file});
            if(r.partial)errors.push(`${file.name}: partial index (${r.pages.length}/${r.total_pages} pages). Some pages lack selectable text or exceed the reading limit.`);
          }catch(error){
            if(current.signal.aborted)break;
            if(error.status!==422)throw error;
            errors.push(file.name+': '+error.message);
          }
        }
      }finally{controller=null;extracting=false;}
      if(!texts.length&&!current.signal.aborted)throw Error(errors.join(' ')||'No selectable text found.');
      return {thumbnail,text:texts.join('\n\n'),engines:['PyMuPDF'],partial:!!errors.length||current.signal.aborted,cancelled:current.signal.aborted,error:errors.join(' ')};
    }
  };
})();
