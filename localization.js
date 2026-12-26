/* Presentation-only English localization. Original notes and map data stay untouched. */
window.BBBEnglish = (() => {
  const dictionary = {
    'Un spațiu liniștit pentru idei, proiecte și conexiunile dintre ele. Aceasta este o ': 'A quiet space for ideas, projects, and the connections between them. This is a ',
    'interfață demonstrativă': 'design preview',
    ': poți edita și explora, iar conținutul revine la starea inițială după reîncărcare.': ': edit and explore freely. Session changes reset when you reload.',
    'Gândește în note. Vezi legăturile pe canvas. Păstrează contextul aproape.': 'Think in notes. See connections on the canvas. Keep context close.',
    'Deschide o notă din bara laterală sau creează una nouă cu ': 'Open a note from the sidebar or create a new one with ',
    ' pentru comenzi și navigare rapidă.': ' for commands and quick navigation.',
    ' pentru blocuri mobile și legături cu săgeți.': ' for movable cards and connections.',
    'Trage marginile panourilor pentru a adapta spațiul de lucru.': 'Drag panel edges to shape your workspace.',
    'Scrie liber. Selectează textul pentru formatare din bara de instrumente. Poți insera o imagine de pe dispozitiv, dar ea va exista doar în sesiunea aceasta.': 'Write freely. Select text to format it with the toolbar. Add a local image to keep it in this session.',
    'Ideile valoroase cresc atunci când le dai un loc și le conectezi la ce știi deja.': 'Valuable ideas grow when you give them a home and connect them to what you already know.',
    'O notă, o idee clară. Titlurile scurte și legăturile explicite fac explorarea mai ușoară.': 'One note, one clear idea. Short titles and explicit connections make exploration easier.',
    'Ce presupunere fac aici?': 'What assumption am I making?',
    'Ce dovadă ar schimba această opinie?': 'What evidence would change this view?',
    'Cu ce altă idee se leagă?': 'Which other idea does this connect to?',
    'Începe mic. Revino des. Lasă structura să apară din utilizare.': 'Start small. Return often. Let structure emerge through use.',
    'O colecție demonstrativă de observații, întrebări și surse de explorat.': 'A sample collection of observations, questions, and sources to explore.',
    'Un canvas arată relații pe care o listă le ascunde.': 'A canvas reveals relationships a list can hide.',
    'Un spațiu compact reduce distanța dintre citire și scriere.': 'A compact workspace brings reading and writing closer together.',
    'Adaugă aici următoarea întrebare. Selectează textul și folosește bara de formatare.': 'Add your next question here. Select text and use the formatting toolbar.',
    ' aduce notele și explorarea vizuală în același spațiu de lucru.': ' brings notes and visual exploration into one workspace.',
    'Capturează idei rapid.': 'Capture ideas quickly.',
    'Grupează notele în foldere.': 'Group notes in folders.',
    'Conectează vizual conceptele.': 'Connect concepts visually.',
    'Această ediție este exclusiv frontend. Datele sunt demonstrative și nu există sincronizare sau stocare pe server.': 'This edition is a frontend design preview. Sample data stays in memory; no server or synchronization is connected.',
    'Ideile devin mai puternice atunci când le poți vedea împreună.': 'Ideas become stronger when you can see them together.',
    'Note rapide pentru fiecare gând important.': 'Quick notes for every important thought.',
    'Leagă conceptele și descoperă un nou context.': 'Connect concepts and discover new context.',
    'Ce idei merită dezvoltate mai departe?': 'Which ideas deserve more exploration?',
    'Trage blocurile pentru a reorganiza harta.': 'Drag cards to rearrange the map.',
    'Selectează un bloc pentru a edita textul și culoarea. Trage blocurile pentru a le poziționa. Folosește „Conectează”, apoi alege două blocuri pentru a crea o săgeată.': 'Select a card to edit its text and color. Drag cards to move them. Use Connect, then choose two cards to add a connection.',
    'BlackBoxBrain este un demo frontend. Ctrl/⌘ K deschide comenzile. Notele, canvasul și imaginile adăugate rămân doar în această sesiune.': 'BlackBoxBrain is a design preview. Ctrl/⌘ K opens commands. Notes, images, and module results stay in this session only.',
    'Conținut demonstrativ; modificările nu sunt păstrate după reîncărcare': 'Design preview. Session changes reset on reload.',
    'Canvas demo · ': 'Idea Map · ', ' blocuri · modificări în sesiune': ' cards · session only',
    'Notă demo · modificări în această sesiune': 'Note · session only',
    'DEMO · doar în această sesiune': 'DESIGN PREVIEW',
    'Caută în titlurile și conținutul notelor demo.': 'Search note titles and contents.',
    'Adaugă subtitluri pentru a vedea structura aici.': 'Add headings to see the note outline here.',
    'Introdu un link http sau https valid.': 'Enter a valid http or https link.',
    'Imaginea trebuie să aibă cel mult 5 MB.': 'Images must be no larger than 5 MB.',
    'Alege un fișier imagine.': 'Choose an image file.',
    'Acest folder există deja.': 'This folder already exists.',
    'Imagine adăugată în sesiunea demo': 'Image added in this session',
    'Arată / ascunde panoul din dreapta': 'Toggle the right panel',
    'Redimensionează navigarea': 'Resize navigation',
    'Redimensionează panoul din dreapta': 'Resize the right panel',
    'Deschide navigarea': 'Open navigation', 'Închide navigarea': 'Close navigation',
    'Închide panoul': 'Close panel', 'Panou din dreapta': 'Right panel',
    'Caută o comandă sau o notă...': 'Search commands or notes...',
    'Caută o comandă sau o notă': 'Search commands or notes',
    'Înapoi': 'Back', 'Înainte': 'Forward',
    'Ctrl/⌘ K · comenzi': 'Ctrl/⌘ K · commands', 'Ctrl/⌘ B · aldin': 'Ctrl/⌘ B · bold', 'Ctrl/⌘ I · cursiv': 'Ctrl/⌘ I · italic',
    'Deschide Harta ideilor': 'Open Idea Map', 'Deschide canvas': 'Open Idea Map',
    'Conectează cu săgeată': 'Connect cards', 'Conectează două blocuri': 'Connect two cards',
    'Pornește săgeata de aici': 'Start a connection here',
    'Adresa linkului (https://...):': 'Link address (https://...):',
    'Titlul notei noi:': 'New note title:', 'Numele folderului:': 'Folder name:',
    'Redenumește nota:': 'Rename note:', 'Redenumește': 'Rename', 'Textul blocului:': 'Card text:',
    'Tip de paragraf': 'Paragraph style', 'Dimensiune font': 'Font size',
    'Formatare text': 'Text formatting', 'Conținutul notei': 'Note contents',
    'Culoarea textului': 'Text color', 'Inserează link': 'Insert link', 'Inserează imagine': 'Insert image',
    'Anulează în editor': 'Undo in editor', 'Refă în editor': 'Redo in editor',
    'Titlul notei': 'Note title', 'Închide tabul': 'Close tab',
    'Titlu': 'Title', 'Conținut': 'Content', 'Culoare': 'Color',
    'Bloc selectat': 'Selected card', 'Editează textul': 'Edit text',
    'Duplică blocul': 'Duplicate card', 'Șterge blocul': 'Delete card',
    'Adaugă card': 'Add card', 'Adaugă elipsă': 'Add ellipse', 'Adaugă notiță': 'Add sticky note',
    'Adaugă text': 'Add text', 'Adaugă imagine': 'Add image',
    'Note atomice': 'Atomic notes', 'Întrebări bune': 'Better questions',
    'Principii de gândire': 'Thinking principles', 'Jurnal de cercetare': 'Research journal',
    'Planul proiectului': 'Project plan', 'Harta ideilor': 'Idea Map',
    'Un spațiu pentru gândire': 'A space for thinking', 'Începe de aici': 'Start here',
    'Bun venit': 'Welcome', 'Observații': 'Observations', 'De explorat': 'To explore',
    'Direcție': 'Direction', 'Stadiu': 'Status',
    '01 · Idei': '01 · Ideas', '02 · Proiecte': '02 · Projects',
    '01 / CAPTUREAZĂ': '01 / CAPTURE', '02 / CONECTEAZĂ': '02 / CONNECT',
    'DE EXPLORAT': 'TO EXPLORE',
    'Un spațiu pentru ideile tale': 'A space for your ideas',
    'Alege o notă din explorator sau creează una nouă.': 'Choose a note or create a new one.',
    'Notă nouă aici': 'New note here', 'Notă nouă': 'New note', 'Folder nou': 'New folder',
    'Caută în note...': 'Search notes...', 'Caută în note': 'Search notes',
    'Schimbă tema Light / Dark': 'Switch Light / Dark theme',
    'Schimbă tema': 'Switch theme', 'Temă Light/Dark': 'Light/Dark theme',
    'Elimină din favorite': 'Remove from favorites', 'Adaugă la favorite': 'Add to favorites',
    'Șterge nota demo': 'Delete note', 'Restrânge / extinde': 'Collapse / expand',
    'STRUCTURA NOTEI': 'NOTE OUTLINE', 'SCURTĂTURI': 'SHORTCUTS',
    'CANVAS DEMO': 'IDEA MAP', 'GHID RAPID': 'QUICK GUIDE', 'DETALII': 'DETAILS',
    'Panoramare': 'Pan', 'Trage fundalul': 'Drag background', 'Rotiță / + −': 'Wheel / + −',
    'Dublu clic pentru a edita': 'Double-click to edit', 'Dublu clic': 'Double-click',
    'Editare': 'Edit', 'Ștergere': 'Delete', 'Stare': 'Status', 'Demo local': 'Local vault',
    'Redimensionează blocul': 'Resize card', 'Reîncadrează': 'Fit canvas',
    'Micșorează': 'Zoom out', 'Mărește': 'Zoom in', 'Anulează': 'Undo', 'Refă': 'Redo',
    'DEMO · canvas liber': 'Your canvas',
    'Conectare:': 'Connect:', ' alege blocul destinație · Esc pentru anulare': ' choose a destination card · Esc to cancel',
    ' alege primul bloc · Esc pentru anulare': ' choose the first card · Esc to cancel',
    'Sfat:': 'Tip:', ' trage blocuri sau fundalul · dublu clic pentru editare': ' drag cards or the background · double-click to edit',
    'Scrie o idee aici': 'Write an idea here', 'Descrie această idee...': 'Describe this idea...',
    'IDEA NOUĂ': 'NEW IDEA', 'NOTIȚĂ': 'STICKY NOTE',
    'Ștergi „': 'Delete “', '” din această sesiune demo?': '” from this session?',
    'Niciun rezultat.': 'No results.', 'Fără titlu': 'Untitled', 'Scrie aici...': 'Write here...',
    'Spațiu demonstrativ': 'Design workspace', '· fără cont': '· session only',
    'Doar frontend · date în memorie': 'Design preview · session only',
    'SPAȚIU DE LUCRU': 'WORKSPACE', 'EXPLORATOR': 'EXPLORER', 'CĂUTARE': 'SEARCH',
    'FAVORITE': 'FAVORITES', 'COMENZI': 'COMMANDS', 'REZULTATE': 'RESULTS',
    'Instrumente': 'Tools', 'Fișiere': 'Files', 'Caută': 'Search', 'Ajutor': 'Help',
    'navigare': 'navigate', 'selectare': 'select', 'închide': 'close',
    'Folosește ': 'Use ', 'Deschide ': 'Open ', 
    'Elipsă': 'Ellipse', 'Notiță': 'Sticky note', 'Imagine': 'Image',
    'Paragraf': 'Paragraph', 'Titlu mare': 'Heading', 'Subtitlu': 'Subheading', 'Citat': 'Quote',
    'Foarte mare': 'Extra large', 'Mare': 'Large', 'Mic': 'Small',
    'Aldin': 'Bold', 'Cursiv': 'Italic', 'Listă numerotată': 'Numbered list', 'Listă': 'Bullet list',
    'Comandă': 'Command', 'Notă': 'Note'
  };
  const entries = Object.entries(dictionary).sort((a,b)=>b[0].length-a[0].length).map(([from,to])=>{
    const escaped=from.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    const left=/^[\p{L}\p{N}_]/u.test(from)?'(?<![\\p{L}\\p{N}_])':'';
    const right=/[\p{L}\p{N}_]$/u.test(from)?'(?![\\p{L}\\p{N}_])':'';
    return {from,to,pattern:new RegExp(left+escaped+right,'gu')};
  });
  function text(value) { if(value==='Tip')return 'Type';let result=String(value??'');for(const {from,to,pattern} of entries)if(result.includes(from))result=result.replace(pattern,()=>to);return result; }
  const content="script,style,.palette-item,.module-note,.search-result,.right-link,#bbb-workspace-trash li>span,#bbb-map-trash li>span,.ai-message,#note-editor,#note-title,.note-meta span:not(.pill),.tree-row .label,.tab-label,.canvas-title,#status-left,#node-title,#node-body,[data-node],#markdown-heading ~ *";
  function apply(root=document.body) {
    if(!root)return;
    if(root.nodeType===3){if(root.parentElement?.closest(content))return;const translated=text(root.data);if(translated!==root.data)root.data=translated;return;}
    if(root.nodeType!==1 && root.nodeType!==9)return;
    if(root.nodeType===1&&root.closest(content))return;
    const walk=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,{acceptNode:n=>n.parentElement?.closest(content)?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});
    while(walk.nextNode())apply(walk.currentNode);
    const elements=root.nodeType===1?[root,...root.querySelectorAll('[title],[placeholder],[aria-label],input[value]')]:[];
    for(const element of elements)for(const attribute of ['title','placeholder','aria-label','value']){
      if(element.closest(content)||!element.hasAttribute(attribute)||attribute==='value'&&element.tagName!=='INPUT')continue;
      const before=element.getAttribute(attribute),after=text(before);if(before!==after)element.setAttribute(attribute,after);
    }
  }
  for(const name of ['alert','confirm','prompt']){
    const original=window[name].bind(window);
    window[name]=(message,value)=>original(text(message),value);
  }
  const observer=new MutationObserver(records=>{
    for(const record of records){if(record.type==='attributes')apply(record.target);else for(const node of record.addedNodes)apply(node);}
  });
  observer.observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['title','placeholder','aria-label','value']});
  apply();
  return {text,apply};
})();
