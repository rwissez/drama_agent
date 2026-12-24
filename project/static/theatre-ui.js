(()=>{
 const KEY='theatre-theme',TONE_KEY='theatre-tone',themes=['mystery','hamlet','opera'];
 const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 function setTheme(name,persist=true){
  if(!themes.includes(name))name='mystery';
  document.documentElement.dataset.theme=name;
  document.querySelectorAll('[data-theme-choice]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.themeChoice===name)));
  if(persist)localStorage.setItem(KEY,name);
  document.dispatchEvent(new CustomEvent('theatre:theme',{detail:name}));
 }
 function themesInit(){
  setTheme(localStorage.getItem(KEY)||'mystery',false);
  document.querySelectorAll('[data-theme-choice]').forEach(button=>button.addEventListener('click',()=>setTheme(button.dataset.themeChoice)));
 }
 function setTone(name,persist=true){
  if(!['dark','light'].includes(name))name='dark';
  document.documentElement.dataset.tone=name;
  document.querySelectorAll('[data-tone-choice]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.toneChoice===name)));
  if(persist)localStorage.setItem(TONE_KEY,name);
 }
 function toneInit(){
  setTone(localStorage.getItem(TONE_KEY)||'dark',false);
  document.querySelectorAll('[data-tone-choice]').forEach(button=>button.addEventListener('click',()=>setTone(button.dataset.toneChoice)));
  document.querySelectorAll('[data-tone-toggle]').forEach(button=>button.addEventListener('click',()=>setTone(document.documentElement.dataset.tone==='dark'?'light':'dark')));
 }
 function storyCycle(){
  const host=document.getElementById('theatre-story-cycle');
  if(!host||reduced)return;
  let actIndex=0;
  const showAct=()=>{
   host.setAttribute('data-story-act',String(actIndex));
   host.closest('[data-theme-rotation]')?.setAttribute('data-active-theme',themes[actIndex]);
   setTheme(themes[actIndex],false);
  };
  showAct();
  setInterval(()=>{actIndex=(actIndex+1)%themes.length;showAct()},10000);
 }
 function spotlight(){
  document.querySelectorAll('[data-spotlight]').forEach(card=>card.addEventListener('pointermove',event=>{const rect=card.getBoundingClientRect();card.style.setProperty('--spot-x',`${event.clientX-rect.left}px`);card.style.setProperty('--spot-y',`${event.clientY-rect.top}px`)}));
  document.addEventListener('pointermove',event=>{document.body.style.setProperty('--mx',`${event.clientX}px`);document.body.style.setProperty('--my',`${event.clientY}px`)},{passive:true});
 }
 function scenes(){
  const buttons=[...document.querySelectorAll('[data-scene-target]')],panels=[...document.querySelectorAll('[data-scene-panel]')];
  buttons.forEach(button=>button.addEventListener('click',()=>{buttons.forEach(item=>item.classList.toggle('active',item===button));panels.forEach(item=>item.classList.toggle('active',item.dataset.scenePanel===button.dataset.sceneTarget))}));
  if(buttons.length&&!buttons.some(item=>item.classList.contains('active')))buttons[0].click();
 }
 function particles(){
  const canvas=document.getElementById('theatre-particles');if(!canvas||reduced)return;
  const context=canvas.getContext('2d'),mouse={x:-999,y:-999};let dots=[];
  function resize(){canvas.width=innerWidth*devicePixelRatio;canvas.height=innerHeight*devicePixelRatio;context.setTransform(devicePixelRatio,0,0,devicePixelRatio,0,0);dots=Array.from({length:Math.min(90,Math.floor(innerWidth/14))},()=>({x:Math.random()*innerWidth,y:Math.random()*innerHeight,r:.4+Math.random()*1.3,v:.08+Math.random()*.22}))}
  addEventListener('resize',resize);addEventListener('pointermove',event=>{mouse.x=event.clientX;mouse.y=event.clientY},{passive:true});resize();
  function draw(){context.clearRect(0,0,innerWidth,innerHeight);context.fillStyle=getComputedStyle(document.documentElement).getPropertyValue('--accent');dots.forEach(dot=>{const dx=dot.x-mouse.x,dy=dot.y-mouse.y,distance=Math.hypot(dx,dy);if(distance<100){dot.x+=dx/(distance||1)*.7;dot.y+=dy/(distance||1)*.7}dot.y-=dot.v;if(dot.y<-5)dot.y=innerHeight+5;context.globalAlpha=.18;context.beginPath();context.arc(dot.x,dot.y,dot.r,0,Math.PI*2);context.fill()});requestAnimationFrame(draw)}
  requestAnimationFrame(draw);
 }
 addEventListener('DOMContentLoaded',()=>{themesInit();toneInit();storyCycle();spotlight();scenes();particles()});
})();
