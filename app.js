const $=s=>document.querySelector(s);
const labels=['Connection time','Scan failures','Offload risk','Flight changes','Handler ranking','Partner handoffs','Screening holds','Risk scores','Passenger alerts','Priority queue','Recovery costs','Tracing cases','Damage & theft','Mishandling KPI'];
let data,selected=10,cancel='',version=0,visible=[];
function el(parent,type,value,click){
  const e=document.createElement(type);
  e.textContent=value;
  if(click)e.onclick=click;
  parent.append(e);
  return e;
}
const chatting=location.pathname==='/chat',url=new URLSearchParams(location.search);
const names=['Transfer','Load control','Handoff','Prediction','Dispatch','Passenger care','Recovery','Performance'];
const activeLink=chatting?'#talk':'#home';
$(activeLink).className='current';
selected=Math.min(14,Math.max(1,parseInt(url.get('report'))||10));
cancel=url.get('cancel')||'';
for(const s of ['DEL','BOM','BLR','DXB'])el($('#station'),'option',s);
for(const k of ['station','destination']){
  const control=$('#'+k);
  control.value=url.get(k)||'All';
  if(!control.value)control.value='All';
}
function scope(){return {station:$('#station').value,destination:$('#destination').value,cancel}}
function link(path,n=selected){return path+'?'+new URLSearchParams({...scope(),report:n})}
function links(){
  $('#talk').href=link('/chat');
  $('#home').href=link('/operations');
  if($('.ask'))$('.ask').href=link('/chat');
  if(!chatting||!url.has('archive'))history.replaceState(null,'',link(location.pathname));
}
const iconPaths=['M4 7h16v13H4z M9 7V3h6v4 M8 7v13m8-13v13','M12 3 2 20h20z M12 9v5m0 2v1','M17 10a7 7 0 1 0-14 0 7 7 0 0 0 14 0 M15 15l6 6','M3 4v16h18 M7 15l4-5 4 2 6-8','M4 8h16v12H4z M8 8V5h8v3 M8 13h8'];
function draw(){
  const a=data.active,h=rows(10).length,k=rows(14)[0];
  $('#metrics').replaceChildren();
  [[8,'Open bags',a],[10,'High priority',h],[12,'Tracing cases',rows(12).length],[14,'Per 1k transfer pax',k.Per_1000??'—'],[11,'Recovery costs','$'+rows(11).reduce((s,r)=>s+r.USD,0).toLocaleString('en-US')]].forEach(([n,label,v],i)=>{
    const btn=el($('#metrics'),'button','',()=>openReport(n));
    const icon=el(btn,'span','');
    icon.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="'+iconPaths[i]+'"/></svg>';
    el(btn,'div',label);el(btn,'b',v);
    btn.title=n===14||n===11?'Closed flights':'Open transfers';
  });
  if(chatting){window.chatReady?.();return}
  $('#rate').textContent=a?Math.round(100*h/a)+'% high priority':'No open bags';
  const list=scope().station==='All'?data.stations:[scope().station];
  $('#bars').replaceChildren();
  const totals=list.map(s=>rows(8).filter(r=>r.Station===s).length);
  list.forEach((s,i)=>{
    const total=totals[i],high=rows(10).filter(r=>r.Station===s).length;
    const b=el($('#bars'),'button',s,()=>{$('#station').value=list.length===1?'All':s;filterChange()});
    const track=el(b,'div','');
    const bar=el(track,'div','');bar.style.width=100*total/Math.max(1,...totals)+'%';
    el(bar,'span','').style.width=100*high/(total||1)+'%';
    el(b,'label',high+' / '+total);
    b.title=list.length===1?'Show all stations':'Filter to '+s;
  });
}
function openReport(n){
  if(chatting){location.href=link('/operations',n);return}
  show(n);$('article').scrollIntoView({behavior:'smooth',block:'start'});
}
function network(active=[],message='Ready'){
  $('#activity').textContent=message;
  const map=$('#map');map.replaceChildren();
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 400 184');svg.setAttribute('preserveAspectRatio','none');map.append(svg);
  const layout=active.includes('Cause analysis')?names.map(s=>s==='Handoff'?'Cause analysis':s):names;
  layout.forEach((name,i)=>{
    const y=23+46*(i%4),right=i>3,x=right?294:106;
    const path='M200 92 C'+(right?254:146)+' 92 '+(right?242:158)+' '+y+' '+x+' '+y;
    const on=active.includes(name);
    svg.insertAdjacentHTML('beforeend','<path d="'+path+'" fill="none" stroke="'+(on?'#8e502e':'#d4d4d4')+'" stroke-width="1.5"/>'+(on?'<circle r="4" fill="#8e502e"><animateMotion dur="1.4s" repeatCount="indefinite" path="'+path+'" /></circle>':''));
    const btn=el(map,'button',name,()=>{if(name==='Cause analysis'){location.href='/?view=Analyst';return}if(data)openReport(data.reports.findIndex(r=>r.agent===name)+1)});
    btn.style.top=(y/184*100)+'%';btn.style[right?'right':'left']='0';btn.classList.toggle('lit',on);
  });
  el(map,'strong','Relay');
}
function filterChange(){
  cancel='';if($('#search'))$('#search').value='';load();
}
$('#station').onchange=$('#destination').onchange=filterChange;
$('#refresh').onclick=()=>load(true);
async function load(refresh=false){
  const id=++version;
  const previous=data&&data.loadedScope;
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),90000);
  let phase='connect';
  if(!data||refresh)network(names,'Reading reports');
  $('#status').textContent=refresh?'Refreshing…':'';
  if(chatting)$('#send').disabled=true;
  try{
    const res=await fetch('/api?'+new URLSearchParams({...scope(),refresh:refresh?'1':'0'}),{signal:controller.signal,cache:'no-store'});
    phase='server';
    if(!res.ok)throw Error((await res.json().catch(()=>({}))).error||'Relay returned HTTP '+res.status+'. Restart app.py and retry.');
    if(!res.headers.get('content-type')?.includes('application/json'))throw Error('Open the address printed by python app.py. Static preview servers cannot run Relay.');
    phase='decode';
    const response=await res.json();
    if(id!==version)return;
    phase='display';
    data=response;
    data.loadedScope=scope();
    $('#source').textContent=data.source+' · Synthetic';
    $('#stamp').textContent='Snapshot  ·  '+data.asof+' UTC';
    $('#status').textContent=cancel?'Simulation · '+cancel+' cancelled':'';
    if(cancel)el($('#status'),'button','Reset',filterChange);
    links();draw();
    if(!chatting)show(selected,false);
  }catch(err){
    if(id!==version)return;
    const msg=err.name==='AbortError'?'The request timed out.':({
      connect:'Cannot reach Relay. Start python app.py and keep its terminal open.',
      server:err.message,decode:'Incomplete report data. Retry the request.',
      display:'Reports arrived but could not be displayed. Reload this page.'
    })[phase];
    if(previous){
      $('#station').value=previous.station;
      $('#destination').value=previous.destination;
      cancel=previous.cancel;
    }
    $('#status').textContent=msg+(previous?' Showing the last loaded snapshot. ':' ');
    el($('#status'),'button','Retry',()=>load(true));
    el($('#status'),'a','Reset filters').href=location.pathname;
    network([],'Unavailable');
    if(!previous)$('#source').textContent='Unavailable';
    console.error('Relay '+phase,err);
  }finally{clearTimeout(timer)}
}
function rows(n){return data.reports[n-1].rows}
function show(n,reset=true){
  selected=n;links();network([data.reports[n-1].agent],"Selected report");
  if(reset)$('#search').value='';
  $('nav').replaceChildren();
  labels.forEach((name,i)=>{
    const btn=el($('nav'),'button','',()=>show(i+1));
    el(btn,'span',data.reports[i].id);
    btn.append(name);
    if(n===i+1)btn.className='selected';
  });
  const r=data.reports[n-1];
  $('#agent').textContent=r.id+' / '+r.agent+' agent';
  $('h2').textContent=labels[n-1];
  $('#goal').textContent=({
    2:'Missing, failed, out-of-order and overdue scans. Timeouts pause on a screening hold.',
    6:'A BSM is due at acceptance and a BTM within five minutes under the demo policy. Historical rates follow the exceptions.',
    8:'Trained on '+data.trained+' bags. The latest '+data.validation.heldOut+' closed bags were held out. Scores use evidence available at each scan.',
    9:'Select a bag to open its local passenger inbox and choose delivery or pickup. No external messages are sent.',
    10:'Review bags with risk ≥25%, negative margin, a screening hold or a cancellation. Select a tag to investigate.',
    11:'USD costs include compensation, interim expenses and delivery. A passenger-level liability check flags claims for review. Actual expenses are never capped.',
    12:'Open a bag to review the match, verify its identity or escalate. Only verified cases can be marked returned.',
    13:'The first recorded damage or pilferage observation and the preceding custody point. The observing handler is not necessarily responsible.',
    14:'Mishandled bags per 1,000 distinct transfer passenger journeys. This risk-enriched synthetic group does not represent the entire airline.'
  })[n]||r.goal;
  render();
}
function render(){
  const out=$('#results');
  out.replaceChildren();
  const filter=r=>Object.values(r).join(' ').toLowerCase().includes($('#search').value.toLowerCase());
  visible=rows(selected).filter(filter);
  if(selected===8){
    el(out,'h3','Out-of-time validation · synthetic data · 25% threshold');
    const percent=v=>v==null?'—':(v*100).toFixed(1)+'%';
    table(['drop','snapshot'].map(k=>{const m=data.validation[k];return {Stage:k,Incidents:m.positives,Flagged:m.flags,Precision:percent(m.precision),Recall:percent(m.recall),Brier:m.brier}}));
    el(out,'h3','Open bags');
  }
  $('#count').textContent=visible.length+' rows';
  $('#download').disabled=!visible.length;
  function table(list){
    if(!list.length)return el(out,'p','No matching records.');
    const t=el(out,'table',''),h=el(t,'tr','');
    Object.keys(list[0]).forEach(k=>el(h,'th',k.replaceAll('_',' ')));
    for(const r of list){
      const tr=el(t,'tr','');
      for(const [k,v] of Object.entries(r)){
        const td=el(tr,'td','');
        if(k==='Tag')el(td,'button',v,()=>inspect(v));
        else if(k==='Risk')el(td,v>=25?'mark':'span',v+'%');
        else td.textContent=v;
      }
    }
  }
  table(visible);
  if(selected===2){
    el(out,'h3','Closed transfer audit');
    el(out,'p','Includes loading, unloading and carousel checks. Historical findings do not create active cases.');
    table(data.closedGaps.filter(filter));
  }
  if(selected===11){
    el(out,'h3','Individual cost records · USD');
    el(out,'p','Reference only · 1,519 SDR per applicable passenger using a synthetic USD conversion. Review exceptions manually.');
    table(data.expenses.filter(filter));
  }
  if(selected===6){el(out,'h3','Historical partner rates');table(data.partners.filter(filter))}
}
function inspect(tag){
  const box=$('#detail');
  box.replaceChildren();
  const bag=rows(8).find(r=>r.Tag===tag);
  el(box,'small',bag.Station+' / '+bag.Flight);
  el(box,'h2',tag);
  el(box,'p',bag.History+' → Now '+bag.Risk+'%');
  const detail=data.timeline[tag];
  el(box,'small','Scan history · UTC');
  for(const e of detail.events)el(box,'div',e.time.slice(11,16)+' · '+e.point+' · '+e.device+' · '+e.status);
  el(box,'p',[detail.handler,detail.partner,...detail.messages].join(' / '));
  if(!cancel){
    const desk=el(box,'div','');desk.id='desk';
    showDesk(desk,tag);
  }else el(box,'p','What-if preview · alerts and cases are not saved.');
  for(const n of [1,2,3,4,6,7,12]){
    const r=rows(n).find(r=>r.Tag===tag);
    if(!r)continue;
    el(box,'small',labels[n-1]);
    el(box,'p',n===12?r.Case+' · '+r.Status+' · '+r.Location:r.Evidence+' · '+r.Action);
  }
  $('#simulate').textContent='Simulate cancellation of '+bag.Flight;
  $('#simulate').onclick=()=>{cancel=bag.Flight;$('dialog').close();load()};
  $('dialog').showModal();
}
async function showDesk(desk,tag,change){
  try{
    const res=await fetch('/api/workflow'+(change?'':'?tag='+tag),change?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...change,tag})}:{});
    const info=await res.json();
    if(!res.ok)throw Error(info.error||'Could not update this record.');
    desk.replaceChildren();
    const a=info.alert,t=info.trace;
    if(a){
      el(desk,'small','Local passenger inbox');
      el(desk,'p',a.message);
      if(a.choice)el(desk,'b','Selected · '+a.choice);
      for(const action of ['Delivery','Airport pickup'])el(desk,'button',action,()=>showDesk(desk,tag,{action})).disabled=a.choice===action;
    }
    if(t){
      el(desk,'small',t.reference+' · '+t.state);
      el(desk,'p',t.match_status+' · '+t.evidence+' · '+t.location+(t.report_ids?' · Report '+t.report_ids:''));
      const actions=t.state==='Verified'?['Return']:t.state==='Open'?(['Candidate','Matched'].includes(t.match_status)?['Verify','Escalate']:['Escalate']):[];
      if(actions.length){
        const actor=el(desk,'input','');actor.placeholder='Reviewer name';actor.maxLength=48;
        for(const action of actions)el(desk,'button',action,()=>showDesk(desk,tag,{action,actor:actor.value,state:t.state}));
      }
    }
    if(info.history.length){
      const list=el(desk,'details','');
      el(list,'summary','Activity · '+info.history.length);
      for(const r of info.history)el(list,'div',r.at+' UTC · '+r.event+' · '+r.actor);
    }
    if(change)load();
  }catch(e){el(desk,'p',e.message)}
}
if(!chatting){
$('#close').onclick=()=>$('dialog').close();

$('#refresh').onclick=()=>load(true);
$('#search').oninput=()=>{if(data)render()};
$('#download').onclick=()=>{
  const cell=v=>'"'+String(v).replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"';
  const csv=[Object.keys(visible[0]),...visible.map(Object.values)].map(r=>r.map(cell).join(',')).join('\r\n');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
  a.download=data.reports[selected-1].id+'.csv';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
load();
setInterval(()=>{if(!document.hidden&&!$('dialog').open)load()},60000);

}

