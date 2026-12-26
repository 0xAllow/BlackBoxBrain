/* Encrypted workspace map versions: content-only, bounded, and independent of the canvas engine. */
(function(root,factory){
  const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;
  else root.BBBMapVersions=api;
})(typeof window==='object'?window:globalThis,()=>{
  const maxVersions=24,maxPerMap=8,maxBytes=1024*1024;
  function content(canvas){
    const value={nodes:canvas.nodes,edges:canvas.edges};
    if(Array.isArray(canvas.creativeTour)){
      const ids=new Set(canvas.nodes.map(card=>card.id));
      const tour=[...new Set(canvas.creativeTour.filter(id=>typeof id==='string'&&ids.has(id)))].slice(0,50);
      if(tour.length)value.creativeTour=tour;
    }
    return value;
  }
  function readMaps(data){
    const main=data.notes.find(n=>n.id==='canvas'&&n.kind==='canvas'&&!n.mapParent)??data.notes.find(n=>n.kind==='canvas'&&!n.mapParent);
    const maps=new Map();
    if(main){
      maps.set(main.id,JSON.stringify(content(data.ideaMap)));
      for(const row of data.notes){
        if(row.kind==='canvas'&&row.mapParent===main.id&&row.mapCanvas)
          maps.set(row.id,JSON.stringify(content(row.mapCanvas)));
      }
    }
    return maps;
  }
  function prepare(data,before,versions,savedAt){
    const current=readMaps(data);
    const retained=new Set([...current.keys(),...(data.ideaMap.mapTrash||[]).map(row=>row.entry.id)]);
    const next=versions.filter(row=>retained.has(row.mapId));
    let bytes=next.reduce((sum,row)=>sum+byteCost(row),2);
    for(const [mapId,canvas] of current){
      const previous=before.get(mapId);
      if(previous===undefined||previous===canvas||previous.length>=maxBytes)continue;
      const version={mapId,savedAt,canvas:JSON.parse(previous)};
      const size=byteCost(version);
      if(size+2>maxBytes)continue;
      const matches=next.filter(row=>row.mapId===mapId);
      if(matches.length>=maxPerMap){
        const index=next.indexOf(matches[0]);bytes-=byteCost(next[index]);next.splice(index,1);
      }
      while(next.length>=maxVersions||bytes+size>maxBytes)bytes-=byteCost(next.shift());
      next.push(version);bytes+=size;
    }
    return {current,versions:next};
  }
  // An extra byte per entry accounts conservatively for comma separators.
  function byteCost(row){return new TextEncoder().encode(JSON.stringify(row)).length+1;}
  return {content,readMaps,prepare};
});
