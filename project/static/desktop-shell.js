(()=>{
 const INTRO_KEY='storyboard-intro-seen-v1',SIDEBAR_KEY='storyboard-sidebar-collapsed';
 const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 function dismissIntro(){const intro=document.getElementById('opening-sequence');if(!intro)return;localStorage.setItem(INTRO_KEY,'1');intro.classList.add('is-complete');setTimeout(()=>intro.hidden=true,650)}
 function playIntro(force=false){const intro=document.getElementById('opening-sequence');if(!intro)return;if(reduced&&!force){intro.hidden=true;return}if(!force&&localStorage.getItem(INTRO_KEY)==='1'){intro.hidden=true;return}intro.hidden=false;intro.classList.remove('is-complete');clearTimeout(playIntro.timer);playIntro.timer=setTimeout(dismissIntro,5200)}
 function setCollapsed(collapsed){document.body.classList.toggle('sidebar-collapsed',collapsed);document.querySelectorAll('[data-sidebar-toggle]').forEach(button=>{button.setAttribute('aria-expanded',String(!collapsed));button.setAttribute('aria-label',collapsed?'展开侧栏':'折叠侧栏');button.textContent=collapsed?'›':'‹'});localStorage.setItem(SIDEBAR_KEY,collapsed?'1':'0')}
 function init(){
  setCollapsed(localStorage.getItem(SIDEBAR_KEY)==='1');playIntro(false);
  document.querySelectorAll('[data-sidebar-toggle]').forEach(button=>button.addEventListener('click',()=>setCollapsed(!document.body.classList.contains('sidebar-collapsed'))));
  document.querySelectorAll('[data-intro-skip]').forEach(button=>button.addEventListener('click',dismissIntro));
  document.querySelectorAll('[data-intro-replay]').forEach(button=>button.addEventListener('click',()=>playIntro(true)));
  const popover=document.querySelector('[data-capability-popover]');
  document.querySelectorAll('[data-capability-trigger]').forEach(button=>button.addEventListener('click',()=>{if(popover)popover.hidden=!popover.hidden}));
  document.querySelectorAll('[data-capability-close]').forEach(button=>button.addEventListener('click',()=>{if(popover)popover.hidden=true}));
  addEventListener('keydown',event=>{if(event.key==='Escape'&&popover)popover.hidden=true});
 }
 window.DesktopShell={init,playIntro,dismissIntro};addEventListener('DOMContentLoaded',init);
})();
