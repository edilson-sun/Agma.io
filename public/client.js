"use strict";
const $ = id => document.getElementById(id);
const canvas = $("arena"), ctx = canvas.getContext("2d");
const join = $("join-panel"), form = $("join-form"), status = $("status"), dot = $("connection-dot");
let ws = null, me = null, world = {width:2200,height:1400}, latest = null;
let displayPlayers = new Map(), camera = {x:1100,y:700}, keys = new Set(), pointer = null, queuedPower = null, generation = 0;
let screen = {w:0,h:0}, pingSent=0, latency=null, healthGeneration=0, healthAbort=null;
const savedName = (()=>{try{return localStorage.getItem("orbita_name") || "";}catch{return "";}})();
$("name").value = savedName;
function online(value,text){dot.classList.toggle("on",value);status.textContent=text;}
async function checkServer(){
  const id=++healthGeneration;
  if(healthAbort) healthAbort.abort();
  healthAbort=new AbortController();
  const controller=healthAbort, timer=setTimeout(()=>controller.abort(),65000);
  if(!me&&!ws)online(false,"Comprobando servidor…");
  try{
    const r=await fetch("/health",{cache:"no-store",signal:controller.signal});if(!r.ok)throw Error("HTTP "+r.status);
    const d=await r.json();if(d.status!=="ok")throw Error("Respuesta inválida");
    if(id!==healthGeneration||me||ws)return;
    online(true,"Servidor disponible");$("online").textContent=d.players+" / "+d.capacity+" en línea";
    $("code-label").hidden=$("code").hidden=d.room_code_required===false;
  }catch{if(id===healthGeneration&&!me&&!ws)online(false,"Servidor no disponible");}
  finally{clearTimeout(timer);}
}
function resetUI(error=""){me=null;latest=null;queuedPower=null;latency=null;pingSent=0;displayPlayers.clear();keys.clear();pointer=null;join.hidden=false;$("hud").hidden=true;$("power-bar").hidden=true;$("leave").hidden=true;$("join-button").disabled=false;$("join-error").textContent=error;$("online").textContent="0 en línea";$("leaderboard").replaceChildren();const li=document.createElement("li");li.className="empty";li.textContent="Entra para ver los exploradores."; $("leaderboard").append(li);online(false,"Comprobando servidor…");checkServer();}
form.addEventListener("submit",e=>{
  e.preventDefault();
  if(ws && ws.readyState<=1)return;
  if(healthAbort)healthAbort.abort();healthGeneration++; const token=++generation, name=$("name").value.trim()||"Explorador";
  try{localStorage.setItem("orbita_name",name);}catch{}
  $("join-error").textContent="";$("join-button").disabled=true;online(false,"Conectando…");
  try{ws=new WebSocket((location.protocol==="https:"?"wss:":"ws:")+"//"+location.host+"/ws");}
  catch{resetUI("No se pudo abrir la conexión.");return;}
  const current=ws;let reason="";
  const connectionTimeout=setTimeout(()=>{if(token===generation&&!me){reason="No se pudo conectar a tiempo. El servidor gratuito puede estar iniciándose; vuelve a intentar.";current.close();}},30000);
  current.onopen=()=>current.send(JSON.stringify({type:"join",name,password:$("password").value,code:$("code").value}));
  current.onmessage=e=>{
    if(token!==generation)return;
    let data;try{data=JSON.parse(e.data);}catch{return;}
    if(data.type==="error"){reason=data.message;current.close();return;}
    if(data.type==="welcome"){clearTimeout(connectionTimeout);$("password").value="";me=data.id;world=data.world;join.hidden=true;$("hud").hidden=false;$("power-bar").hidden=false;$("leave").hidden=false;online(true,"Conectado");$("world-size").textContent="Mapa "+world.width+" × "+world.height;}
    if(data.type==="pong"&&me&&pingSent){latency=Math.round(performance.now()-pingSent);pingSent=0;online(true,"Conectado · "+latency+" ms");}
    if(data.type==="state"&&me){
      latest=data;
      for(const p of data.players){if(!displayPlayers.has(p.id)){displayPlayers.set(p.id,{x:p.x,y:p.y});if(p.id===me){camera.x=p.x;camera.y=p.y;}}}
      const ids=new Set(data.players.map(p=>p.id));for(const id of displayPlayers.keys())if(!ids.has(id))displayPlayers.delete(id);
      renderHUD();
    }
  };
  current.onerror=()=>{reason=reason||"No se pudo conectar al servidor.";};
  current.onclose=()=>{clearTimeout(connectionTimeout);if(token===generation){ws=null;resetUI(reason||"Conexión cerrada. Puedes volver a entrar.");}};
});
$("leave").addEventListener("click",()=>{generation++;if(ws)ws.close();ws=null;resetUI();});
const motionKeys=new Set(["w","a","s","d","arrowup","arrowleft","arrowdown","arrowright"]);
const keyPowers={" ":"boost","1":"boost","2":"shield","3":"magnet","4":"pulse"};
window.addEventListener("keydown",e=>{if(!me)return;const k=e.key.toLowerCase();if(keyPowers[k]){e.preventDefault();if(!e.repeat)queuedPower=keyPowers[k];}else if(motionKeys.has(k)){e.preventDefault();keys.add(k);}});
window.addEventListener("keyup",e=>keys.delete(e.key.toLowerCase()));window.addEventListener("blur",()=>{keys.clear();pointer=null;});
function markPointer(e){const r=canvas.getBoundingClientRect();pointer={id:e.pointerId,x:e.clientX-r.left,y:e.clientY-r.top};}
canvas.addEventListener("pointerdown",e=>{if(!me)return;canvas.setPointerCapture(e.pointerId);markPointer(e);});
canvas.addEventListener("pointermove",e=>{if(me&&(e.pointerType==="mouse"||pointer?.id===e.pointerId))markPointer(e);});
canvas.addEventListener("pointerleave",e=>{if(e.pointerType==="mouse")pointer=null;});
function clearPointer(e){if(pointer?.id===e.pointerId)pointer=null;}
canvas.addEventListener("pointerup",clearPointer);canvas.addEventListener("pointercancel",clearPointer);canvas.addEventListener("lostpointercapture",clearPointer);
for(const b of document.querySelectorAll("[data-power]")){b.addEventListener("click",()=>{queuedPower=b.dataset.power;});}
function zoom(){return Math.max(.54, Math.min(.92, screen.w/1100));}
setInterval(()=>{
  if(!me||!ws||ws.readyState!==WebSocket.OPEN)return;
  let dx=Number(keys.has("d")||keys.has("arrowright"))-Number(keys.has("a")||keys.has("arrowleft"));
  let dy=Number(keys.has("s")||keys.has("arrowdown"))-Number(keys.has("w")||keys.has("arrowup"));
  if(pointer&&!dx&&!dy){const p=displayPlayers.get(me);if(p){const x=(pointer.x-screen.w/2)/zoom()+camera.x-p.x,y=(pointer.y-screen.h/2)/zoom()+camera.y-p.y,d=Math.hypot(x,y);if(d>10){dx=x/d;dy=y/d;}}}
  ws.send(JSON.stringify({type:"input",dx,dy,power:queuedPower}));queuedPower=null;
},50);
setInterval(()=>{if(me&&ws?.readyState===WebSocket.OPEN){pingSent=performance.now();ws.send(JSON.stringify({type:"ping"}));}},5000);
function renderHUD(){
  const p=latest.players.find(p=>p.id===me);if(!p)return;
  $("score").textContent=p.score;$("boost-state").textContent=p.cooldown>.05?p.cooldown.toFixed(1)+" s":"Listo";
  $("charge-fill").style.width=(100*Math.max(0,1-p.cooldown/4))+"%";$("online").textContent=latest.humans+" en línea";
  for(const b of document.querySelectorAll("[data-power]")){
    const cooldown=p.powers?.[b.dataset.power]||0, active=p.effects?.[b.dataset.power]||0;
    b.disabled=cooldown>.05;b.classList.toggle("active",active>.05);
    b.querySelector("i").textContent=cooldown>.05?cooldown.toFixed(1)+" s":active>.05?"Activo":"Listo";
  }
  const list=$("leaderboard"), top=latest.players.slice().sort((a,b)=>b.score-a.score).slice(0,10);
  const nodes=top.map((p,i)=>{const li=document.createElement("li");if(p.id===me)li.className="me";
    const rank=document.createElement("span"),avatar=document.createElement("i"),name=document.createElement("span"),score=document.createElement("span");
    rank.className="rank";rank.textContent=String(i+1);avatar.className="avatar";avatar.style.background=p.color;name.className="player-name";name.textContent=p.name+(p.id===me?" (tú)":"");score.className="points";score.textContent=p.score;
    li.append(rank,avatar,name,score);return li;});
  list.replaceChildren(...nodes);
}
function resize(){const r=canvas.getBoundingClientRect();const dpr=Math.min(devicePixelRatio||1,2);screen={w:r.width,h:r.height};canvas.width=Math.max(1,Math.round(r.width*dpr));canvas.height=Math.max(1,Math.round(r.height*dpr));ctx.setTransform(dpr,0,0,dpr,0,0);}
new ResizeObserver(resize).observe(canvas);resize();
function draw(t){
  const w=screen.w,h=screen.h,z=zoom();
  ctx.clearRect(0,0,w,h);ctx.fillStyle="#0b1424";ctx.fillRect(0,0,w,h);
  if(latest){
    for(const p of latest.players){const v=displayPlayers.get(p.id);if(v){v.x+=(p.x-v.x)*.24;v.y+=(p.y-v.y)*.24;}}
    const v=displayPlayers.get(me);if(v){camera.x+=(v.x-camera.x)*.11;camera.y+=(v.y-camera.y)*.11;}
  }else{camera.x=world.width/2+Math.sin(t/5000)*100;camera.y=world.height/2+Math.cos(t/6000)*70;}
  ctx.save();ctx.translate(w/2,h/2);ctx.scale(z,z);ctx.translate(-camera.x,-camera.y);
  ctx.fillStyle="#111e31";ctx.fillRect(0,0,world.width,world.height);
  ctx.lineWidth=1;ctx.strokeStyle="#25354b";ctx.beginPath();for(let x=0;x<=world.width;x+=70){ctx.moveTo(x,0);ctx.lineTo(x,world.height);}for(let y=0;y<=world.height;y+=70){ctx.moveTo(0,y);ctx.lineTo(world.width,y);}ctx.stroke();
  ctx.strokeStyle="#425c73";ctx.lineWidth=4;ctx.strokeRect(0,0,world.width,world.height);
  if(latest){
    for(const o of latest.orbs){
      ctx.fillStyle=o.value===3?"#ffc77b":"#71e0d6";ctx.shadowColor=ctx.fillStyle;ctx.shadowBlur=o.value===3?15:6;
      ctx.beginPath();ctx.arc(o.x,o.y,o.value===3?7:4,0,Math.PI*2);ctx.fill();ctx.shadowBlur=0;
      if(o.value===3){ctx.strokeStyle="#ffc77b66";ctx.lineWidth=1;ctx.beginPath();ctx.arc(o.x,o.y,11,0,Math.PI*2);ctx.stroke();}
    }
    for(const p of latest.players){
      const v=displayPlayers.get(p.id);if(!v)continue;
      ctx.save();ctx.translate(v.x,v.y);const radius=p.radius||19;ctx.rotate(t/1000+(p.id.charCodeAt(0)||1));
      ctx.fillStyle=p.color;ctx.strokeStyle=p.color;ctx.lineWidth=2;ctx.shadowColor=p.color;ctx.shadowBlur=p.boost>0?22:8;
      ctx.beginPath();for(let i=0;i<6;i++){let a=i*Math.PI/3,x=Math.cos(a)*radius,y=Math.sin(a)*radius;i?ctx.lineTo(x,y):ctx.moveTo(x,y);}ctx.closePath();ctx.fill();
      ctx.shadowBlur=0;ctx.strokeStyle="#101b2b";ctx.lineWidth=3;ctx.beginPath();ctx.arc(0,0,radius*.38,0,Math.PI*2);ctx.stroke();
      ctx.rotate(-t/1000-(p.id.charCodeAt(0)||1));
      if(p.id===me){ctx.strokeStyle="#e6fffa";ctx.lineWidth=2;ctx.beginPath();ctx.arc(0,0,radius+6,0,Math.PI*2);ctx.stroke();}
      if(p.effects?.shield>0){ctx.strokeStyle="#8be5ff";ctx.lineWidth=3;ctx.beginPath();ctx.arc(0,0,radius+12,0,Math.PI*2);ctx.stroke();}
      if(p.effects?.magnet>0){ctx.strokeStyle="#e4b9ff77";ctx.lineWidth=2;ctx.setLineDash([7,7]);ctx.beginPath();ctx.arc(0,0,radius+75,0,Math.PI*2);ctx.stroke();ctx.setLineDash([]);}
      if(p.effects?.pulse>0){ctx.strokeStyle="#ffd18b";ctx.globalAlpha=Math.min(1,p.effects.pulse/.55);ctx.lineWidth=3;ctx.beginPath();ctx.arc(0,0,radius+(1-p.effects.pulse/.55)*130,0,Math.PI*2);ctx.stroke();ctx.globalAlpha=1;}
      ctx.fillStyle="#e9f3ff";ctx.font="600 14px system-ui";ctx.textAlign="center";ctx.fillText(p.name,0,-radius-12);ctx.restore();
    }
  }
  ctx.restore();
  if(latest){
    const mw=122,mh=78,mx=w-mw-14,my=h-mh-14;
    ctx.fillStyle="#0c1426e8";ctx.fillRect(mx,my,mw,mh);ctx.strokeStyle="#344c68";ctx.strokeRect(mx,my,mw,mh);
    for(const p of latest.players){ctx.fillStyle=p.id===me?"#fff":p.color;ctx.beginPath();ctx.arc(mx+p.x/world.width*mw,my+p.y/world.height*mh,p.id===me?3:2,0,Math.PI*2);ctx.fill();}
  }
  requestAnimationFrame(draw);
}
requestAnimationFrame(draw);

checkServer();
