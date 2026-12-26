/* Literal, case-insensitive phrase search. No model calls, indexing, or network access. */
window.BBBSearch = (() => {
  function matches(text,query,caseSensitive=false){
    const needle=caseSensitive?query.trim():query.trim().toLocaleLowerCase('en');if(!needle)return [];
    const haystack=caseSensitive?text:text.toLocaleLowerCase('en'),ranges=[];let offset=0,positions=null;
    // Case folding can expand a character (e.g. İ); DOM offsets must still refer to the original text.
    if(haystack.length!==text.length){
      positions=[];let original=0;
      for(const character of text){for(let i=0;i<character.toLocaleLowerCase('en').length;i++)positions.push([original,original+character.length]);original+=character.length;}
    }
    while((offset=haystack.indexOf(needle,offset))!==-1){ranges.push(positions?[positions[offset][0],positions[offset+needle.length-1][1]]:[offset,offset+needle.length]);offset+=needle.length;}
    return ranges;
  }
  function clean(root){for(const mark of root.querySelectorAll('mark[data-bbb-match]'))mark.replaceWith(...mark.childNodes);}
  function apply(roots,query,report=()=>{},caseSensitive=false){
    roots=Array.isArray(roots)?roots:[roots];const ranges=[];
    for(const root of roots.filter(Boolean)){
      clean(root);const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);const nodes=[];let text='',lastBlock=null;
      while(walker.nextNode()){const node=walker.currentNode;if(node.parentElement.closest('button,input,textarea,script,style'))continue;const block=node.parentElement.closest('p,h1,h2,h3,h4,li,blockquote,pre,div');if(nodes.length&&block!==lastBlock)text+='\n';lastBlock=block;nodes.push({node,start:text.length});text+=node.data;}
      for(const [start,end] of matches(text,query,caseSensitive)){
        const first=nodes.find(x=>x.start+x.node.length>start),last=nodes.findLast(x=>x.start<end);
        if(!first||!last)continue;
        const range=document.createRange();range.setStart(first.node,start-first.start);range.setEnd(last.node,end-last.start);ranges.push(range);
      }
    }
    if(window.CSS?.highlights&&window.Highlight){CSS.highlights.delete('bbb-search-current');CSS.highlights.set('bbb-search',new Highlight(...ranges));}
    else for(const [index,range] of ranges.map((range,index)=>[index,range]).reverse()){
      // Each text fragment is wrapped independently, preserving existing formatting.
      const walker=document.createTreeWalker(range.commonAncestorContainer,NodeFilter.SHOW_TEXT);const parts=[];
      if(range.commonAncestorContainer.nodeType===3)parts.push(range.commonAncestorContainer);
      else while(walker.nextNode())if(range.intersectsNode(walker.currentNode))parts.push(walker.currentNode);
      for(const node of parts.reverse()){
        const fragment=document.createRange();fragment.setStart(node,node===range.startContainer?range.startOffset:0);fragment.setEnd(node,node===range.endContainer?range.endOffset:node.length);
        const mark=document.createElement('mark');mark.dataset.bbbMatch='';mark.dataset.bbbMatchIndex=String(index);fragment.surroundContents(mark);
      }
    }
    report(ranges);return ranges.length;
  }
  function html(text,query,caseSensitive=false){
    const escape=s=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    let result='',last=0;for(const [start,end] of matches(text,query,caseSensitive)){result+=escape(text.slice(last,start))+'<mark data-bbb-match>'+escape(text.slice(start,end))+'</mark>';last=end;}
    return result+escape(text.slice(last));
  }
  function createNavigator(){
    let roots=[],ranges=[],index=-1;
    const native=()=>Boolean(window.CSS?.highlights&&window.Highlight);
    function select(next,scroll){
      index=ranges.length?(next+ranges.length)%ranges.length:-1;
      if(native())CSS.highlights.set('bbb-search-current',new Highlight(...(index<0?[]:[ranges[index]])));
      else for(const root of roots)for(const mark of root.querySelectorAll('mark[data-bbb-match]')){
        if(Number(mark.dataset.bbbMatchIndex)===index)mark.setAttribute('data-current','true');else mark.removeAttribute('data-current');
      }
      if(scroll&&index>=0){
        const target=native()?ranges[index].startContainer.parentElement:roots.map(root=>root.querySelector(`mark[data-bbb-match-index="${index}"]`)).find(Boolean);
        target?.scrollIntoView({block:'center',behavior:'auto'});
      }
      return {total:ranges.length,index};
    }
    return {
      update(targets,query,caseSensitive=false){roots=(Array.isArray(targets)?targets:[targets]).filter(Boolean);apply(roots,query,found=>{ranges=found;},caseSensitive);return select(0,false);},
      step(direction){return select(index+(direction<0?-1:1),true);}
    };
  }
  return {matches,apply,html,clean,createNavigator};
})();
