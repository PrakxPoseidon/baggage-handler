const box=$('#thread'),input=$('textarea'),send=$('#send'),provider=$('#provider');
const archive=url.has('archive'),filters={};
for(const key of ['start','end','handler','cause','status','kind','route','tag'])if(url.get(key))filters[key]=url.get(key);
let turns=[],lastScope='',busy=false,previous=null,started=false,events=[];
const saved=()=>JSON.parse(localStorage.relayHistory||'[]');
function bubble(who,text){
  const line=el(box,'div','');line.className=who;
  el(line,'small',who==='user'?'You':'Relay');
  el(line,'div',text.replace(/\*\*/g,''));box.scrollTop=box.scrollHeight;
  return line;
}
function evidence(reply,r){
 const v=r.visual||{};
 const panel=el(reply,'div','');panel.className='evidence';
 const linkTo=(f={})=>'/?'+new URLSearchParams({...r.previous?.filters,...f});
 if(v.months?.length){
  el(panel,'b','Incidents by month');
  const bars=el(panel,'div','');bars.className='spark';
  const max=Math.max(...v.months.map(m=>m.issues),1);
  for(const m of v.months){
    const b=el(bars,'a','');b.style.height=Math.max(2,100*m.issues/max)+'%';b.title=m.label+' · '+m.issues;
    b.href=linkTo({start:m.label,end:m.label});
  }
  el(panel,'small',v.months[0].label+' — '+v.months.at(-1).label);
  for(const c of v.causes.slice(0,3)){const a=el(panel,'a',c.cause);a.className='row';a.href=linkTo({cause:c.cause});el(a,'b',c.n+' incidents ↗')}
  for(const c of v.routes.slice(0,3)){const a=el(panel,'a',c.label);a.className='row';a.href=linkTo({route:c.label});el(a,'b',c.rate+' per 1k ↗')}
 }
 for(const e of v.timeline||[])el(panel,'div',e.time.slice(11,16)+' · '+e.point+' · '+e.device+' · '+e.status).className='step';
 if(v.case){
   for(const e of v.case.events)el(panel,'div',e.at.slice(0,16).replace('T',' ')+' · '+e.event+' · '+e.actor).className='step';
   el(panel,'a','Open case ↗').href='/?view=Investigator&open='+v.case.tag;
 }
 if(!panel.childElementCount)panel.remove();
 const refs=el(reply,'footer','');
 el(refs,'small',r.provider+' · '+r.scope);
 for(const id of r.reports)el(refs,'a',id).href='/operations?'+new URLSearchParams({...scope(),...r.previous.filters,report:Number(id.slice(3))});
}
function historyMenu(){
 const row=$('#history');row.replaceChildren();
 for(const item of saved().slice(0,6))el(row,'button',item.q,()=>{
   if(busy)return;
   resetChat();bubble('user',item.q);const reply=bubble('assistant',item.r.answer);evidence(reply,item.r);
   previous=item.r.previous;turns=[{role:'user',text:item.q},{role:'assistant',text:item.r.answer.slice(0,1500)}];network(item.r.agents,'Saved result');box.scrollTop=box.scrollHeight;
 });
 if(saved().length)el(row,'button','Clear saved results',()=>{localStorage.removeItem('relayHistory');historyMenu()});
}
function resetChat(){
 turns=[];previous=null;box.replaceChildren();$('#log div').replaceChildren();
 bubble('assistant',archive?'I can compare historical routes, trace a case or explain what drove a change.':'Ask about a bag, a flight or the two-year incident history.');
 network([],'Ready');input.value='';
}
function privacy(){
 const pref=provider.value;
 const connected=data.configured?.[pref]||[];
 $('#model').textContent=pref==='local'?'Offline':connected.length?'Key configured':'Key missing';
 const disclosure=connected.length?'Questions and selected report excerpts may be sent to '+connected.join(', then ')+'. ':'Run python setup_ai.py to connect a Free Tier Gemini project. Using local reports. ';
 $('#privacy').textContent=(pref==='local'?'Local reports. ':disclosure)+'Recent results are saved in this browser.';
}
provider.onchange=()=>{localStorage.relayProvider=provider.value;privacy()};
function ready(){
 if(busy)return;
 const state=JSON.stringify(scope());
 if(state!==lastScope)resetChat();
 lastScope=state;
 if(!started){
  provider.value=url.has('setup')?data.provider:(localStorage.relayProvider||data.provider);
  if(!provider.value)provider.value='local';
  const historyBox=el($('.rail'),'section','');el(historyBox,'h3','Saved investigations');
  el(historyBox,'div','').id='history';historyMenu();
  if(archive){
    $('#context').textContent='Historical portfolio · '+(Object.values(filters).join(' / ')||'2025–26');
    $('.tools').hidden=true;$('.tools').style.display='none';$('#stamp').textContent='Synthetic · Historical workspace';
    $('#talk').href='/chat';$('#metrics').parentElement.style.display='none';
    fetch('/api/history?'+new URLSearchParams(filters)).then(r=>r.json()).then(d=>{
      if(!d.totals||filters.tag)return;
      const t=d.totals, aside=el($('.rail'),'section','');
      aside.style.order=-1;
      el(aside,'h3','Selected history');
      for(const [label,v] of [['Tracked bags',t.bags],['Incidents',t.issues],['Unresolved',t.unresolved],['Balance (USD)',t.cost-t.recovered]]){
        const line=el(aside,'div',label);line.className='row';el(line,'b',v.toLocaleString('en-US'));
      }
    }).catch(()=>{});

    el($('#context'),'a',' · Back to overview ↗').href='/?'+new URLSearchParams(filters);
  }
  if(filters.tag)input.value='Investigate bag '+filters.tag;
  else if(url.has('brief'))input.value='Give me an executive summary of this portfolio, with the main driver and recommended action.';
  started=true;
 }
 privacy();
 $('#prompts').replaceChildren();
 const tag=rows(10)[0]?.Tag||rows(8)[0]?.Tag;
 const prompts=archive?['Compare 2025 and 2026 incidents','Which route has the highest rate?','What drives recovery costs?']:['Which bags need priority handling?','Compare 2025 and 2026 incidents','Show historical trends for Dubai to London'];
 if(tag&&!archive)prompts.splice(1,0,'Investigate bag '+tag);
 for(const q of prompts)el($('#prompts'),'button',q+' ↗',()=>{input.value=q;input.focus()});
 send.disabled=false;
}
window.chatReady=ready;
$('#clear').onclick=resetChat;
input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!send.disabled)$('form').requestSubmit()}};
$('form').onsubmit=async e=>{
 e.preventDefault();
 const question=input.value.trim();if(!question||busy||send.disabled)return;
 busy=true;
 const controls=[provider,send,$('#clear'),$('#station'),$('#destination'),$('#refresh'),...allStatus()];
 controls.forEach(c=>c.disabled=true);
 input.value='';bubble('user',question);
 const thinking=bubble('assistant','Planning investigation…');
 const log=$('#log div');log.replaceChildren();
 const active=new Set();
 try{
  const res=await fetch('/api/investigate',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({...scope(),archive,filters,question,provider:provider.value,previous:previous||{},history:turns.slice(-6)})});
  if(!res.ok)throw Error();
  const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer='',r;
  while(true){
   const chunk=await reader.read();if(chunk.done)break;
   buffer+=chunk.value;const lines=buffer.split('\n');buffer=lines.pop();
   for(const line of lines){
    if(!line)continue;
    const event=JSON.parse(line);
    if(event.result){r=event.result;continue}
    if(event.error)throw Error(event.error);
    if(event.state==='Dispatched')active.add(event.agent);
    if(event.state==='Complete')active.delete(event.agent);
    el(log,'div',event.ms+' ms · '+event.agent+' · '+event.state);log.scrollTop=log.scrollHeight;
    network([...active],event.state);thinking.lastChild.textContent=event.agent+' · '+event.state+'…';
   }
  }
  if(!r)throw Error();
  network(r.agents,r.agents.length?'Reports used':'Idle');thinking.remove();
  const reply=bubble('assistant',(r.warning?r.warning+'\n\n':'')+r.answer);
  evidence(reply,r);previous=r.previous;
  turns.push({role:'user',text:question},{role:'assistant',text:r.answer.slice(0,1500)});
  if(previous){localStorage.relayHistory=JSON.stringify([{q:question,r},...saved()].slice(0,6));historyMenu()}
  box.scrollTop+=reply.getBoundingClientRect().top-box.getBoundingClientRect().top-10;
 }catch(error){
  thinking.remove();bubble('assistant',error.message||'Unable to read the reports. Refresh and try again.');network([],'Unavailable');
 }finally{
  busy=false;controls.forEach(c=>c.disabled=false);input.focus();
 }
};
function allStatus(){return document.querySelectorAll('#status button')}
load();
