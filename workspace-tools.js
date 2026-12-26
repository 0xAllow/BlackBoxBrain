/* Layout state is independent of note navigation. */
(()=>{
 const panel=document.querySelector('#sidebar'),workspace=document.querySelector('.workspace');let collapsed=false;
 const reopen=document.createElement('button');reopen.className='ribbon-btn navigation-reopen';reopen.title='Open navigation';reopen.setAttribute('aria-label','Open navigation');reopen.innerHTML=icon('panel');document.querySelector('.ribbon-group').prepend(reopen);
 window.BBBNavigation={get:()=>collapsed,set:value=>set(!!value)};
 function set(value){collapsed=value;workspace.classList.toggle('navigation-collapsed',value);panel.inert=value;panel.setAttribute('aria-hidden',String(value));reopen.setAttribute('aria-expanded',String(!value));if(value)closeMobile();else if(innerWidth<=650)openMobile();}
 document.addEventListener('click',e=>{if(e.target.closest('.sidebar-close')||e.target.closest('[data-action="mobile-menu"]')||e.target.closest('.navigation-reopen')){e.preventDefault();e.stopImmediatePropagation();set(innerWidth<=650&&!panel.classList.contains('mobile-open')?false:!collapsed);}else if(e.target.closest('.ribbon [data-view]')&&collapsed)set(false);},{capture:true});
 const original=setView;setView=function(...args){if(collapsed)set(false);return original(...args);};
})();
