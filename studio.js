const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const fmt=x=>Number(x).toLocaleString('en-US',{maximumFractionDigits:2}),usd=x=>'$'+fmt(x);
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const field=['start','end','route','handler','cause','kind','statusFilter'];
const views=['Executive','Analyst','Investigator'];
const titles={trend:'Monthly incidents',map:'Route network',mix:'Incident drivers',money:'Claims & recovery',rank:'Route performance',flow:'Cause to outcome',cases:'Case queue',brief:'Executive brief'};
const panels=[['trend','map','brief','money','mix'],['map','rank','flow','trend','mix'],['cases','mix','money']];
const query=new URLSearchParams(location.search);
let mode=Math.max(0,views.indexOf(query.get('view'))),data,seq=0,sort='balance',desc=true;
const months=Array.from({length:24},(_,i)=>(2025+Math.floor(i/12))+'-'+String(i%12+1).padStart(2,'0'));
const routes=['RUH','DMM','MED','JED'].flatMap(x=>['FRA','LHR','SIN'].map(y=>x+'-'+y));
const palette=['#006631','#1373a6','#329972','#6ba6c7','#245746','#92bea8'];
function label(m){return new Date(m+'-01T12:00:00Z').toLocaleDateString('en-GB',{month:'short',year:'numeric',timeZone:'UTC'})}
function options(id,vals){
 const node=$('#'+id);
 vals.forEach(v=>node.add(new Option(months.includes(v)?label(v):v,v)));
 const init=query.get(id==='statusFilter'?'status':id);
 node.value=vals.includes(init)?init:id==='end'?months.at(-1):id==='start'?months[0]:'';
 node.onchange=()=>{if($('#start').value>$('#end').value)$(id==='start'?'#end':'#start').value=node.value;load()};
}
options('start',months);options('end',months);options('route',routes);options('handler',['AeroLink','SkyPort','Ramp One']);
options('cause',['Short connection','Missed scan','Payload limit','Flight disruption','Partner handoff','Screening hold']);
options('kind',['Late','Lost','Damage','Pilferage']);options('statusFilter',['Open','Assigned','Approved','Partial','Resolved']);
function params(){
 const obj={};field.forEach(k=>{if($('#'+k).value)obj[k==='statusFilter'?'status':k]=$('#'+k).value});
 return new URLSearchParams(obj);
}
async function api(path,body){
 const res=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 if(!res.headers.get('content-type')?.includes('application/json'))throw Error('Start Relay using Start Relay.cmd or python start_relay.py.');
 const obj=await res.json();if(!res.ok)throw Error(obj.error||'Request failed');return obj;
}
async function load(){
 const id=++seq;
 $('#notice').textContent='Reading historical records…';
 const p=params();
 try{
 const d=await api('/api/history?'+p);if(seq!==id)return;
 data=d;$('#notice').textContent='';render();
 }catch(e){if(seq===id){$('#notice').textContent=e.message;$('#widgets').replaceChildren();$('#strip').replaceChildren()}}
}
function preset(values){
 field.forEach(k=>$('#'+k).value=values[k]||(k==='start'?months[0]:k==='end'?months.at(-1):''));
 load();
}
function applyFilter(key,value){
 const el=$('#'+key);
 if(key==='month'){const same=$('#start').value===value&&$('#end').value===value;$('#start').value=same?months[0]:value;$('#end').value=same?months.at(-1):value}
 else el.value=el.value===value?'':value;
 load();
}
function group(key){
 const totals={};for(const x of data.flow)totals[x[key]]=(totals[x[key]]||0)+x.n;
 return Object.entries(totals).sort((a,b)=>b[1]-a[1]);
}
const pct=(a,b)=>b?fmt(100*a/b)+'%':'—';
function chart(){
 const a=data.months;
 if(!a.length)return '';
 const w=670,h=238,max=Math.ceil(Math.max(...a.map(x=>x.issues),4)/4)*4;
 const x=i=>42+(a.length===1?300:600*i/(a.length-1)),y=v=>196-164*v/max;
 let html='<svg class="trend" viewBox="0 0 '+w+' '+h+'"><defs><linearGradient id="shade" x2="0" y2="1"><stop stop-color="#048e53" stop-opacity=".27"/><stop offset="1" stop-color="#048e53" stop-opacity=".02"/></linearGradient></defs>';
 for(let i=0;i<=4;i++){let v=i*max/4;html+='<text x="6" y="'+(y(v)+4)+'">'+v+'</text><path class="axis" d="M38 '+y(v)+'H658"/>'}
 const points=a.map((v,i)=>x(i)+' '+y(v.issues)).join(' L');
 html+='<path fill="url(#shade)" d="M'+points+'V196H'+x(0)+'Z"/><path class="draw" pathLength="1" d="M'+points+'"/>';
 a.forEach((v,i)=>{
 const b=600/a.length;
 html+='<g tabindex="0" role="button" data-k="month" data-v="'+v.label+'" data-hint="'+label(v.label)+' · '+v.issues+' incidents · '+usd(v.cost)+'"><circle cx="'+x(i)+'" cy="'+y(v.issues)+'" r="3.7"/><rect fill="transparent" x="'+(x(i)-b/2)+'" width="'+b+'" height="205"/>'+(i%Math.ceil(a.length/7)===0?'<text x="'+x(i)+'" y="223" text-anchor="middle">'+label(v.label).replace(' 20',' ’')+'</text>':'')+'</g>'
 });
 return html+'</svg>';
}
function geo(){
 const loc={RUH:[46.7,24.96],JED:[39.16,21.68],MED:[39.7,24.55],DMM:[49.8,26.47],LHR:[-.5,51],SIN:[104,1],FRA:[8,50]};
 const point=a=>[(loc[a][0]+15)*5,(68-loc[a][1])*6];
 let html='<svg class="geo" viewBox="0 42 654 404"><image href="/coast.svg" width="685" height="468"/>';
 const used=new Set();
 const top=[...data.routes].sort((a,b)=>a.rate-b.rate);
 for(const r of top){
 const [from,to]=r.label.split('-');used.add(from);used.add(to);
 const [x,y]=point(from),[u,v]=point(to);
 const d='M'+x+' '+y+' Q'+((x+u)/2)+' '+(Math.min(y,v)-74)+' '+u+' '+v;
 html+='<g tabindex="0" role="button" data-k="route" data-v="'+r.label+'" data-hint="'+r.label+' · '+r.rate+' per 1k · '+r.issues+' incidents"><path d="'+d+'" stroke="transparent" stroke-width="13" fill="none"/><path d="'+d+'" class="route" style="stroke-width:'+Math.max(1,Math.min(6,r.rate/6))+'"/>'+(r===top.at(-1)?'<path class="plane" d="M16 0Q14 -2 10 -2L3 -2L-4 -14L-7 -14L-4 -2L-11 -1.6L-14 -6L-16 -6L-14 0L-16 6L-14 6L-11 1.6L-4 2L-7 14L-4 14L3 2L10 2Q14 2 16 0Z"><animateMotion rotate="auto" dur="5s" repeatCount="indefinite" path="'+d+'"/></path>':'')+'</g>';
 }
 for(const a of used){
 let [x,y]=point(a);const [dx,dy]=({JED:[-28,20],MED:[-36,-14],DMM:[27,-18],RUH:[30,20],LHR:[-12,-9],SIN:[-14,4],FRA:[12,12]})[a];html+='<line x1="'+x+'" y1="'+y+'" x2="'+(x+dx)+'" y2="'+(y+dy)+'" stroke="#006631"/>';
 html+='<circle cx="'+x+'" cy="'+y+'" r="6"/><text x="'+(x+dx)+'" y="'+(y+dy+5)+'" text-anchor="'+(dx<0?'end':'start')+'">'+a+'</text>'
 }
 return html+'</svg>';
}
function mix(){
 const top=group('cause');
 return top.map(([k,v],i)=>'<button class="bar" data-k="cause" data-v="'+k+'"><span>'+k+'</span><i><b style="width:'+(v/top[0][1]*100)+'%;background:'+palette[i]+'"></b></i><em>'+v+'</em></button>').join('');
}
function money(){
 const t=data.totals;
 return '<div class="cash">'+usd(t.cost-t.recovered)+' <small>outstanding</small></div><div class="meter"><span style="width:'+100*t.recovered/(t.cost||1)+'%"></span></div>'+
 [['Gross claims',t.cost],['Recovered',t.recovered],['Balance',t.cost-t.recovered]].map(([k,v])=>'<div class="row">'+k+'<b>'+usd(v)+'</b></div>').join('')+'<p>'+pct(t.recovered,t.cost)+' recovered · simulated ledger</p>'
}
function rank(){
 if(data.routes.length===1){
  const r=data.routes[0],prior=data.comparison,c=group('cause')[0];
  const max=Math.max(1,r.rate,prior?.rate||0);
  const bars=prior?[['Selected period',r.rate],['Same months in 2025',prior.rate]]:[['Per 1,000 bags',r.rate]];
  return '<div class="routebrief"><small>'+r.label.replace('-',' &nbsp; ✈ &nbsp; ')+'</small><div class="cash">'+
   (prior?.rate?fmt(r.rate/prior.rate)+'× <small>the 2025 incident rate</small>':fmt(r.issues)+' <small>incidents</small>')+'</div>'+
   bars.map(([name,v],i)=>'<div class="bar"><span>'+name+'</span><i><b style="width:'+100*v/max+'%;background:'+palette[i*3]+'"></b></i><em>'+(v??'—')+'</em></div>').join('')+
   (c?'<p>'+c[1]+' of '+r.issues+' incidents · '+c[0]+'</p><button class="action" id="focus">Review '+c[0].toLowerCase()+' cases →</button>':'')+'</div>';
 }
 return '<div class="ranking">'+[...data.routes].sort((a,b)=>b.rate-a.rate).map((r,i)=>'<button data-k="route" data-v="'+r.label+'"><small>'+String(i+1).padStart(2,'0')+'</small>'+r.label+'<span>'+r.issues+' cases</span><b>'+r.rate+'</b></button>').join('')+'</div>';
}
function flow(){
 const left=group('cause'),right=group('kind'),total=data.totals.issues;
 const offsets={},end={};let y=10;
 const scale=205/(total||1);
 let nodes='',paths='';
 for(const [side,list] of [['cause',left],['kind',right]]){
 y=10;
 list.forEach(([k,n],i)=>{
 const l=side==='cause',x=l?198:614;
 (l?offsets:end)[k]=y;
 nodes+='<g tabindex="0" role="button" data-k="'+side+'" data-v="'+k+'"><rect x="'+x+'" y="'+y+'" width="10" height="'+n*scale+'" fill="'+palette[i]+'"/><text text-anchor="'+(l?'end':'start')+'" x="'+(l?188:634)+'" y="'+(y+n*scale/2+4)+'">'+k+' · '+n+'</text></g>';
 y+=n*scale+13
 });
 }
 left.forEach(([c],i)=>right.forEach(([k])=>{
 const size=data.flow.filter(r=>r.cause===c&&r.kind===k).reduce((a,b)=>a+b.n,0);
 if(!size)return;
 const thick=size*scale,from=offsets[c]+thick/2,to=end[k]+thick/2;
 paths+='<path data-k="cause" data-v="'+c+'" data-hint="'+c+' → '+k+' · '+size+'" d="M208 '+from+' C410 '+from+' 410 '+to+' 614 '+to+'" fill="none" stroke="'+palette[i]+'" stroke-width="'+thick+'"/>';
 offsets[c]+=thick;end[k]+=thick;
 }));
 return '<svg class="flow" viewBox="0 0 800 294">'+paths+nodes+'</svg>';
}
function cases(){
 const keys=['tag','day','route','cause','kind','owner','status','balance'];
 const list=[...data.cases].sort((a,b)=>(desc?-1:1)*String(a[sort]).localeCompare(String(b[sort]),'en',{numeric:true}));
 return '<div class="queue"><table><thead><tr>'+keys.map(k=>'<th><button data-sort="'+k+'">'+k+(k===sort?(desc?' ↓':' ↑'):'')+'</button></th>').join('')+'</tr></thead><tbody>'+list.map(r=>'<tr data-case="'+r.tag+'">'+keys.map(k=>'<td>'+(k==='tag'?'<button>'+r.tag+'</button>':k==='balance'?usd(r[k]):k==='status'?'<mark>'+r[k]+'</mark>':esc(r[k]||'—'))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
function brief(){
 const t=data.totals,r=[...data.routes].sort((a,b)=>b.rate-a.rate)[0],c=group('cause')[0];
 return '<p class="brief">'+(c?'<b>'+c[0]+'</b> accounts for '+pct(c[1],t.issues)+' of incidents. '+r.label+' has the highest rate in this selection at '+r.rate+' per 1,000 bags. '+fmt(t.unresolved)+' cases remain open.':'No incidents in this selection.')+'</p><a class="action" href="/chat?archive=1&brief=1&'+params()+'">Ask for a briefing ↗</a>'
}
const draw={trend:chart,map:geo,mix,money,flow,cases,brief,rank};
const hints={map:'Line width shows incidents per 1k bags',trend:'Select a month to filter',mix:'Select a cause',rank:'Incidents per 1k bags',flow:'Select a cause or outcome',cases:'Highest 100 balances · click a tag to review',money:'USD',brief:'Local analysis'};
function layout(){
 const key='relayWidgets'+mode;
 return JSON.parse(localStorage.getItem(key)||'null')||panels[mode].slice();
}
function save(list){localStorage.setItem('relayWidgets'+mode,JSON.stringify(list));render()}
function render(){
 const p=params();p.set('view',views[mode]);
 history.replaceState(null,'','/?'+p);
 $('#talk').href='/chat?archive=1&'+p;
 $('#csv').href='/api/export?'+p;
 $('#scope').textContent=label($('#start').value)+' — '+label($('#end').value)+'  ·  Historical cohort';
 all('#views button').forEach((b,i)=>b.classList.toggle('active',mode===i));
 const t=data.totals;
 const tiles=[['Bags tracked',fmt(t.bags),'Selected cohort'],['Incidents',fmt(t.issues),fmt(t.unresolved)+' unresolved'],['Per 1,000 bags',t.rate??'—','Incident rate'],['Gross cost',usd(t.cost),'USD · claims'],['Outstanding',usd(t.cost-t.recovered),pct(t.recovered,t.cost)+' recovered']];
 $('#strip').innerHTML=tiles.map(([title,v,n],i)=>'<button data-view="'+[1,2,1,0,2][i]+'"><span>'+title+'</span><b>'+v+'</b><small>'+n+'</small></button>').join('');
 if(!document.documentElement.classList.contains('still')&&!matchMedia('(prefers-reduced-motion:reduce)').matches){
   const now=performance.now();
   all('#strip b').forEach(node=>{
     const end=node.textContent,amount=Number(end.replace(/[$,]/g,''));
     if(!amount)return;
     const animate=clock=>{
      if(!node.isConnected)return;
      const x=Math.min(1,Math.max(0,(clock-now)/550));
      node.textContent=x===1?end:(end.startsWith('$')?'$':'')+fmt(Math.round(amount*(1-(1-x)**3)));
      if(x<1)requestAnimationFrame(animate);
     };
     requestAnimationFrame(animate);
   });
 }
 $('#widgets').innerHTML=layout().map(k=>'<section draggable="true" data-id="'+k+'" class="w-'+k+'"><div class="line"><h3>'+titles[k]+'</h3><span class="handle" title="Drag to rearrange">⠿</span></div><div class="hint">'+hints[k]+'</div>'+(t.issues||['map','trend','money','brief','rank'].includes(k)?draw[k]():'<p>No matching cases. Reset filters to see all incidents.</p>')+'</section>').join('')||'<p>Restore panels from Customize.</p>';
 all('[data-hint]').forEach(node=>{
 const h=node.closest('section').querySelector('.hint'),normal=h.textContent;
 node.onmouseenter=node.onfocus=()=>h.textContent=node.dataset.hint;
 node.onmouseleave=node.onblur=()=>h.textContent=normal;
 });
 let drag;
 all('[data-id]').forEach(w=>{
 w.ondragstart=e=>{drag=w.dataset.id;e.dataTransfer.setData('text/plain',drag)};
 w.ondragover=e=>e.preventDefault();
 w.ondrop=e=>{e.preventDefault();if(!drag)return;const list=layout(),target=list.indexOf(w.dataset.id);list.splice(list.indexOf(drag),1);list.splice(target,0,drag);save(list)};
 });
}
function modal(html){
 $('#content').innerHTML=html;
 if(!$('#drawer').open)$('#drawer').showModal();
}
function customize(){
 modal('<small>LAYOUT</small><h2>'+views[mode]+' panels</h2><p>Drag panels on the page to reorder them.</p>'+panels[mode].map(k=>'<label class="row">'+titles[k]+'<input type="checkbox" value="'+k+'" '+(layout().includes(k)?'checked':'')+'></label>').join('')+'<button id="restore">Restore defaults</button>');
 all('#content input').forEach(box=>box.onchange=()=>save(box.checked?[...layout(),box.value]:layout().filter(k=>k!==box.value)));
 $('#restore').onclick=()=>{save(panels[mode]);customize()};
}
async function openCase(tag){
 const r=await api('/api/case?tag='+tag);
 const action=({Open:'Assign',Assigned:'Approve',Approved:'Recover',Partial:'Recover'})[r.status];
 modal('<small>CASE FILE &nbsp; / &nbsp; '+r.tag+'</small><h2>'+r.route+' &nbsp;·&nbsp; '+r.kind+'</h2><p>'+r.day+' · '+r.flight+' · '+r.handler+'</p><div class="file"><h3>'+r.cause+'</h3><p>Connection window '+r.gap+' min · Minimum '+r.minimum+' min</p>Gross '+usd(r.cost)+' · Balance '+usd(r.balance)+'</div><div class="row">Owner <b>'+esc(r.owner||'Unassigned')+'</b></div><h3>Case timeline</h3>'+r.events.map(e=>'<div class="step"><b>'+esc(e.event)+' · '+esc(e.actor)+(e.amount?' · '+usd(e.amount):'')+'</b><p>'+e.at.slice(0,16).replace('T',' ')+' UTC · '+esc(e.note)+'</p></div>').join('')+
 (action?'<form id="update"><h3>'+action+' case</h3><input required maxlength="48" name="actor" placeholder="'+(action==='Assign'?'Owner name':action==='Approve'?'Independent reviewer':'Operator name')+'">'+(action==='Recover'?'<input required name="amount" type="number" min="1" max="'+r.balance+'" placeholder="USD amount">':'')+'<input name="note" maxlength="360" placeholder="Add a case note"><button class="action">'+action+'</button><p id="error"></p></form>':'')+
 '<p>Local simulation · No payments or notifications</p><a class="action" href="/chat?archive=1&tag='+tag+'">Investigate in chat ↗</a>');
 if(action)$('#update').onsubmit=async e=>{
 e.preventDefault();const form=e.target;
 const payload=Object.fromEntries(new FormData(form));
 try{await api('/api/case',{...payload,amount:Number(payload.amount||0),action,tag,status:r.status,recovered:r.recovered});await load();await openCase(tag)}
 catch(error){$('#error').textContent=error.message}
 };
}
function show(i){mode=i;render()}
$('#widgets').onclick=e=>{
 if(e.target.id==='focus'){mode=2;$('#cause').value=group('cause')[0][0];load();return}
 const node=e.target.closest('[data-k],[data-case],[data-sort]');if(!node)return;
 const d=node.dataset;
 if(d.k)applyFilter(d.k,d.v);
 if(d.case)openCase(d.case);
 if(d.sort){desc=sort===d.sort?!desc:true;sort=d.sort;$('.queue').outerHTML=cases()}
};
$('#widgets').onkeydown=e=>{if(e.key==='Enter'&&e.target.dataset.k)applyFilter(e.target.dataset.k,e.target.dataset.v)};
$('#strip').onclick=e=>{const n=e.target.closest('button');if(n)show(Number(n.dataset.view))};
all('#views button').forEach((b,i)=>b.onclick=()=>show(i));
$('#layout').onclick=customize;$('#reset').onclick=()=>preset({});
$('#dismiss').onclick=()=>$('#drawer').close();
$('#pdf').onclick=()=>window.print();
$('#tour').onclick=()=>{
 modal('<small>GUIDED DEMO &nbsp; / &nbsp; 04 MONTHS</small><h2>Jeddah to London</h2><p>Investigate the rise in partner handoff failures between September and December 2026.</p><div class="step">1 · Explore the route and identify its main driver.</div><div class="step">2 · Open Investigator and select an unresolved bag.</div><div class="step">3 · Review its history in chat, then assign a local owner.</div><button class="action" id="begin">Explore JED → LHR</button>');
 $('#begin').onclick=()=>{mode=1;$('#drawer').close();preset({start:'2026-09',route:'JED-LHR'})};
};
load().then(()=>{if(/^\d{10}$/.test(query.get('open')||''))openCase(query.get('open'))});
