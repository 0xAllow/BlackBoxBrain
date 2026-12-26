/* Local indexed-PDF search and reader. */
(() => {
  const api=window.BBBBackend;
  if(!api)return;
  const dialog=document.createElement('dialog');
  dialog.className='settings-dialog';dialog.setAttribute('aria-labelledby','pdf-reader-heading');
  document.body.append(dialog);
  let search=null,target=null,timer=0,cached=null,lookupEpoch=0,readerEpoch=0;
  function element(tag,text){
    const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;
  }
  function button(label,run){
    const node=element('button',label);node.type='button';node.className='find-button';node.addEventListener('click',run);return node;
  }
  function paint(matches){
    if(!target?.isConnected)return;
    target.replaceChildren(element('h4',search.query?'Saved PDF matches':'Saved PDFs'));
    if(!matches.length){
      target.append(element('p',search.query?'No matching pages in saved PDFs.':'Extract a PDF in the PDF workspace, then use Save PDF to Search.'));return;
    }
    for(const hit of matches){
      const row=button('',event=>{event.stopPropagation();void open(hit.id,hit.page);});row.className='search-result';
      row.append(element('strong',hit.name+' · page '+hit.page),element('small',hit.excerpt||(hit.partial?'Partial text index':'Open indexed page')));
      target.append(row);
    }
  }
  function load({mount,query,matchCase}){
    if(!mount)return;
    target=mount;query=query.trim();
    const key=JSON.stringify([query,matchCase]);
    if(cached?.key===key){search={mount,query,matchCase,key};paint(cached.matches);return;}
    target.textContent='Searching saved PDFs…';
    if(search?.key===key&&timer)return;
    search={mount,query,matchCase,key};
    clearTimeout(timer);
    const epoch=++lookupEpoch;
    timer=setTimeout(async()=>{
      try{
        const result=await api.request('/api/pdfs?q='+encodeURIComponent(query)+'&case='+(matchCase?'true':'false'));
        if(epoch!==lookupEpoch)return;
        cached={key,matches:result.matches||[]};paint(cached.matches);
      }catch(error){if(epoch===lookupEpoch&&target?.isConnected)target.textContent=error.message;}
      finally{if(epoch===lookupEpoch)timer=0;}
    },140);
  }
  function invalidate(){
    const view=search;cached=null;search=null;clearTimeout(timer);timer=0;++lookupEpoch;
    if(view&&target?.isConnected)load({...view,mount:target});
  }
  function save(blob,name){
    const url=URL.createObjectURL(blob),link=element('a');link.href=url;link.download=name;
    document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  async function open(id,page){
    const epoch=++readerEpoch;
    const heading=element('h2','Saved PDF');heading.id='pdf-reader-heading';
    const close=button('Close',()=>dialog.close());
    dialog.replaceChildren(heading,element('p','Loading indexed page…'),close);
    if(!dialog.open)dialog.showModal();
    try{
      const data=await api.request('/api/pdfs/'+encodeURIComponent(id)+'/page/'+page);
      if(epoch!==readerEpoch||!dialog.open)return;
      heading.textContent=data.name+' · page '+data.page+' of '+data.total_pages;
      const body=element('pre',data.text);body.style.whiteSpace='pre-wrap';body.style.overflowWrap='anywhere';
      const nav=element('div'),index=data.pages.indexOf(data.page);
      const previous=button('Previous indexed page',()=>void open(id,data.pages[index-1]));
      const next=button('Next indexed page',()=>void open(id,data.pages[index+1]));
      previous.disabled=index<=0;next.disabled=index>=data.pages.length-1;
      const message=element('p',data.partial?'The text index is partial. The downloaded PDF is the original.':'Local text index. Download the original PDF to see the layout.');
      message.setAttribute('role','status');
      const download=button('Download original PDF',async()=>{
        try{const blob=await api.download('/api/pdfs/'+encodeURIComponent(id)+'/download');if(epoch===readerEpoch)save(blob,data.name);}
        catch(error){if(epoch===readerEpoch)message.textContent=error.message;}
      });
      const remove=button('Move to Trash',async()=>{
        if(!window.confirm('Move this saved PDF and its page text to Trash? Local files outside the app are not affected.'))return;
        remove.disabled=true;
        try{
          const commit=api.request('/api/pdfs/'+encodeURIComponent(id)+'/remove',{method:'POST'});
          window.BBBTrashUndo?.trackMove({kind:'pdf',entry:{id}},commit);
          await commit;
          invalidate();if(epoch===readerEpoch)dialog.close();
        }catch(error){if(epoch===readerEpoch)message.textContent=error.message;}
        finally{remove.disabled=false;}
      });
      nav.append(previous,next,download,remove,close);dialog.replaceChildren(heading,nav,message,body);
    }catch(error){if(epoch===readerEpoch)dialog.replaceChildren(heading,element('p',error.message),close);}
  }
  window.BBBOpenPDFPage=open;
  window.BBBPDFTrash={
    async list(){return (await api.request('/api/pdf-trash')).items;},
    async change(id,action,archiveRevision){
      const guard=archiveRevision===undefined?'':'?archive_revision='+encodeURIComponent(archiveRevision);
      const result=await api.request('/api/pdf-trash/'+encodeURIComponent(id)+'/'+action+guard,{method:'POST'});
      invalidate();
      return result;
    }
  };
  dialog.addEventListener('close',()=>{++readerEpoch;dialog.replaceChildren();});
  window.addEventListener('bbb-global-search',event=>load(event.detail));
  window.addEventListener('bbb-pdf-library-changed',invalidate);
  window.addEventListener('bbb-workspace-locked',()=>{
    search=target=cached=null;++lookupEpoch;++readerEpoch;clearTimeout(timer);timer=0;
    if(dialog.open)dialog.close();dialog.replaceChildren();
  });
})();