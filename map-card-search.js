/* Local search over the active workspace's main map and sub-maps. */
(() => {
  const workspace=window.BBBMapWorkspace;
  if(!workspace)return;
  const normalize=value=>String(value??'').normalize('NFKC').toLowerCase();
  const maxResults=50;
  let dialog,input,results,status,timer;
  const element=(tag,text,className)=>{
    const node=document.createElement(tag);
    if(text)node.textContent=text;
    if(className)node.className=className;
    return node;
  };
  function reset(){
    clearTimeout(timer);
    input.value='';results.replaceChildren();status.textContent='';
  }
  function showResults(){
    const words=normalize(input.value).trim().split(/\s+/).filter(Boolean);
    results.replaceChildren();
    if(!words.length){status.textContent='Search card titles and text across your maps.';return;}
    let count=0;
    outer: for(const map of workspace.listMaps()){
      for(const card of map.canvas.nodes){
        const haystack=normalize(card.title)+' '+(card.type==='image'?'':normalize(card.body));
        if(!words.every(word=>haystack.includes(word)))continue;
        if(++count>maxResults)break outer;
        const row=element('li'),button=element('button',null,'module-button secondary');
        button.type='button';
        button.style.whiteSpace='normal';
        button.style.justifyContent='flex-start';
        const title=String(card.title??'').trim()||'Untitled card';
        button.textContent=String(map.title??'Idea Map').slice(0,120)+' / '+title.slice(0,160);
        button.addEventListener('click',()=>{
          const mapId=map.id,nodeId=card.id;
          dialog.close();reset();
          workspace.openCard(mapId,nodeId);
        });
        row.append(button);results.append(row);
      }
    }
    status.textContent=count>maxResults?'Showing the first 50 cards. Refine your search.':
      count===0?'No matching cards.':count===1?'1 matching card.':count+' matching cards.';
  }
  function openSearch(){
    if(!dialog){
      dialog=element('dialog',null,'settings-dialog');
      dialog.setAttribute('aria-labelledby','map-card-search-heading');
      const header=element('header');
      const heading=element('h2','Find cards in maps');heading.id='map-card-search-heading';
      const close=element('button','Close','tool-btn');close.type='button';
      close.addEventListener('click',()=>dialog.close());
      header.append(heading,close);
      const content=element('section');
      content.style.padding='16px 20px';
      const label=element('label','Search cards');
      label.htmlFor='map-card-search-query';
      input=element('input',null,'property-input');input.id=label.htmlFor;input.type='search';
      input.maxLength=200;input.autocomplete='off';
      input.addEventListener('input',()=>{
        clearTimeout(timer);timer=setTimeout(showResults,100);
      });
      status=element('p',null,'ui-subtle');status.setAttribute('role','status');
      results=element('ul');results.style.listStyle='none';results.style.padding='0';
      results.style.maxHeight='48vh';results.style.overflow='auto';
      content.append(label,input,status,results);
      dialog.append(header,content);document.body.append(dialog);
      dialog.addEventListener('close',reset);
    }
    if(!dialog.open){reset();dialog.showModal();showResults();input.focus();}
  }
  document.addEventListener('bbb-map-workspace-locked',()=>{
    if(!dialog)return;
    if(dialog.open)dialog.close();
    reset();
  });
  const renderBeforeSearch=renderCanvas;
  renderCanvas=function(){
    renderBeforeSearch();
    const toolbar=document.querySelector('.canvas-toolbar');if(!toolbar)return;
    const button=element('button','Find cards','tool-btn canvas-title');
    button.type='button';button.title='Search titles and text across maps';
    button.addEventListener('click',openSearch);
    toolbar.prepend(button);
  };
})();