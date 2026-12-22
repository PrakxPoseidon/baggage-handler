(()=>{
const toggle=document.createElement('button');
toggle.className='pause';
document.querySelector('header .wrap').append(toggle);
function apply(paused){
 document.documentElement.classList.toggle('still',paused);
 toggle.textContent=paused?'▷ Motion':'Ⅱ Motion';
 toggle.title=paused?'Resume animation':'Pause animation';
 toggle.setAttribute('aria-pressed',String(paused));
}
apply(localStorage.relayMotion==='off'||(!localStorage.relayMotion&&matchMedia('(prefers-reduced-motion:reduce)').matches));
toggle.onclick=()=>{let paused=!document.documentElement.classList.contains('still');localStorage.relayMotion=paused?'off':'on';apply(paused)};
})();
