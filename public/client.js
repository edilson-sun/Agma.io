"use strict";
const $=id=>document.getElementById(id),canvas=$("arena"),ctx=canvas.getContext("2d"),form=$("join-form");
let ws=null,me=null,world={width:6200,height:4200},latest=null,gen=0,view={w:0,h:0},camera={x:3100,y:2100,z:.8},keys=new Set(),pointer=null,action=null,power=null,prices={},ping=0,healthAbort=null,chatSignature="";
const labels={boost:"Impulso",shield:"Escudo",magnet:"Imán",pulse:"Pulso",speed:"Speed",recombine:"Recombine",fusion:"Fusión",growth:"Masa",frost:"Crio",cleanse:"Anti-freeze",freeze:"Freeze",portal:"Portal",veil:"Velo",barrier:"Barrera"};
const gameUI=["hud","power-bar","leave","cell-actions","shop","chat","map-hint"];
try{$("name").value=localStorage.getItem("orbita_name")||"";}catch{}
function status(ok,text){$("connection-dot").classList.toggle("on",ok);$("status").textContent=text;}
function send(packet){if(ws?.readyState===WebSocket.OPEN)ws.send(JSON.stringify(packet));}
async function health(){
  healthAbort?.abort();const controller=new AbortController();healthAbort=controller;const timer=setTimeout(()=>controller.abort(),65000);
  status(false,"Comprobando servidor…");
  try{const r=await fetch("/health",{cache:"no-store",signal:controller.signal});if(!r.ok)throw Error();const d=await r.json();
    if(ws||healthAbort!==controller)return;status(true,"Servidor disponible");$("online").textContent=d.players+" / "+d.capacity+" en línea";
    $("code-label").hidden=$("code").hidden=!d.room_code_required;$("team-label").hidden=$("team").hidden=d.teams_enabled===false;
  }catch{if(!ws&&healthAbort===controller)status(false,"Servidor no disponible");}finally{clearTimeout(timer);}
}
function reset(reason=""){me=null;latest=null;keys.clear();pointer=null;action=power=null;ping=0;chatSignature="";smooth.clear();$("join-panel").hidden=false;gameUI.forEach(id=>$(id).hidden=true);$("power-feedback").hidden=true;$("join-button").disabled=false;$("join-error").textContent=reason;$("leaderboard").replaceChildren();$("chat-list").replaceChildren();health();}
form.onsubmit=e=>{
  e.preventDefault();if(ws&&ws.readyState<=1)return;healthAbort?.abort();const token=++gen,name=$("name").value.trim();let reason="";
  try{localStorage.setItem("orbita_name",name);}catch{}
  $("join-button").disabled=true;$("join-error").textContent="";status(false,"Conectando…");
  try{ws=new WebSocket((location.protocol==="https:"?"wss:":"ws:")+"//"+location.host+"/ws");}catch{reset("No se pudo conectar.");return;}
  const current=ws,timer=setTimeout(()=>{if(token===gen&&!me){reason="El servidor está iniciando. Vuelve a intentar.";current.close();}},60000);
  current.onopen=()=>send({type:"join",name,password:$("password").value,code:$("code").value,team:$("team").value});
  current.onmessage=e=>{
    if(token!==gen)return;let d;try{d=JSON.parse(e.data);}catch{return;}
    if(d.type==="error"){reason=d.message;current.close();return;}
    if(d.type==="welcome"){clearTimeout(timer);me=d.id;world=d.world;prices=d.prices||{};$("password").value="";$("join-panel").hidden=true;gameUI.forEach(id=>$(id).hidden=false);buildShop();status(true,"Conectado");}
    if(d.type==="state"&&me){const first=!latest;latest=d;const own=d.players.find(p=>p.id===me);if(first&&own){camera.x=own.x;camera.y=own.y;}renderHUD();}
    if(d.type==="pong"&&ping){status(true,"Conectado · "+Math.round(performance.now()-ping)+" ms");ping=0;}
  };
  current.onerror=()=>{reason=reason||"No se pudo abrir la conexión.";};
  current.onclose=()=>{clearTimeout(timer);if(token===gen){ws=null;reset(reason||"Conexión cerrada.");}};
};
$("leave").onclick=()=>{gen++;ws?.close();ws=null;reset();};
const motion=new Set(["w","a","s","d","arrowup","arrowleft","arrowdown","arrowright"]);
window.addEventListener("keydown",e=>{
  if(!me||["INPUT","TEXTAREA","SELECT"].includes(document.activeElement?.tagName))return;
  const k=e.key.toLowerCase();
  if(motion.has(k)){e.preventDefault();keys.add(k);}
  else if(k===" "||k==="e"){e.preventDefault();if(!e.repeat||k==="e")action=k===" "?"split":"eject";}
  else if(["f","p","v","b"].includes(k)){e.preventDefault();if(!e.repeat){const choice={f:"freeze",p:"portal",v:"veil",b:"barrier"}[k];const btn=document.querySelector('[data-power="'+choice+'"]');if(btn&&!btn.disabled)power=choice;}}
  else if("1234567890".includes(k)&&k.length===1){e.preventDefault();if(!e.repeat){const target=document.querySelector('[data-power="'+Object.keys(labels)[k==="0"?9:Number(k)-1]+'"]');if(target&&!target.disabled)power=target.dataset.power;}}
});
window.addEventListener("keyup",e=>keys.delete(e.key.toLowerCase()));window.addEventListener("blur",()=>{keys.clear();pointer=null;});
function point(e){const r=canvas.getBoundingClientRect();pointer={id:e.pointerId,x:e.clientX-r.left,y:e.clientY-r.top};}
canvas.addEventListener("pointerdown",e=>{if(me){canvas.setPointerCapture(e.pointerId);point(e);}});
canvas.addEventListener("pointermove",e=>{if(me&&(e.pointerType==="mouse"||pointer?.id===e.pointerId))point(e);});
for(const type of ["pointercancel","pointerup","pointerleave","lostpointercapture"])canvas.addEventListener(type,e=>{if(pointer?.id===e.pointerId)pointer=null;});
document.querySelectorAll("[data-power]").forEach(b=>b.onclick=()=>{power=b.dataset.power;});
document.querySelectorAll("[data-action]").forEach(b=>b.onclick=()=>{action=b.dataset.action;});
setInterval(()=>{
  if(!me||!ws||ws.readyState!==1)return;
  let dx=Number(keys.has("d")||keys.has("arrowright"))-Number(keys.has("a")||keys.has("arrowleft")),dy=Number(keys.has("s")||keys.has("arrowdown"))-Number(keys.has("w")||keys.has("arrowup"));
  if(pointer&&!dx&&!dy){const x=pointer.x-view.w/2,y=pointer.y-view.h/2,d=Math.hypot(x,y);if(d>8){dx=x/d;dy=y/d;}}
  send({type:"input",dx,dy,action,power});action=power=null;
},50);
setInterval(()=>{if(me&&ws?.readyState===1){ping=performance.now();send({type:"ping"});}},5000);
function buildShop(){
  $("shop-list").replaceChildren(...Object.keys(labels).map(k=>{const r=document.createElement("div");r.className="shop-row";const name=document.createElement("span"),b=document.createElement("button");name.textContent=labels[k];b.textContent="Comprar · "+prices[k];b.dataset.buy=k;b.onclick=()=>send({type:"buy",power:k});r.append(name,b);return r;}));
}
$("chat-form").onsubmit=e=>{e.preventDefault();const input=$("chat-input"),message=input.value.trim();if(message){send({type:"chat",message});input.value="";}};
function renderHUD(){
  const p=latest.players.find(p=>p.id===me),mine=latest.self,r=latest.rules;if(!p||!mine)return;
  $("score").textContent=p.score.toLocaleString("es");$("coins").textContent=r.unlimited_coins?"∞":mine.coins;$("cell-count").textContent=p.cells.length+" / "+r.max_cells;$("online").textContent=latest.humans+" en línea";$("chat").hidden=!r.chat_enabled;
  for(const b of document.querySelectorAll("[data-power]")){
    const k=b.dataset.power,t=mine.powers[k]||0,infinite=mine.infinite?.[k]??r.unlimited_powers, cfg=r.power_config?.[k];
    const split=(k==="recombine"||k==="fusion")&&p.cells.length<2;
    const blocked=mine.frozen>0&&k!=="cleanse",portalBlocked=k==="portal"&&!r.portals_enabled;
    const placed=(k==="portal"||k==="barrier")&&mine.effects[k]>0;
    b.disabled=cfg?.enabled===false||t>.05||(!infinite&&!mine.inventory[k])||split||blocked||portalBlocked||placed;
    b.classList.toggle("active",mine.effects[k]>0);
    b.querySelector("i").textContent=cfg?.enabled===false||portalBlocked?"Bloqueado":blocked?"Freeze":split?"Divide primero":t>.05?t.toFixed(1)+" s":mine.effects[k]>0?"Activo":"Listo";
    b.querySelector("em").textContent=infinite?"∞":(mine.inventory[k]||0)+" uds";
    b.setAttribute("aria-label",labels[k]+", "+b.querySelector("i").textContent+", "+b.querySelector("em").textContent);
  }
  for(const b of document.querySelectorAll("[data-buy]")){
    const k=b.dataset.buy,cfg=r.power_config?.[k],price=cfg?.price??prices[k];
    b.textContent="Comprar · "+price;b.disabled=cfg?.enabled===false||mine.infinite?.[k]||(!r.unlimited_coins&&mine.coins<price);
  }
  const feedback=$("power-feedback"), active=Object.keys(labels).filter(k=>mine.effects[k]>0);
  feedback.hidden=!(mine.frozen>0||mine.slowed>0||active.length);
  feedback.textContent=mine.frozen>0?"❄ Freeze · "+mine.frozen.toFixed(1)+" s · Pulsa 0 para Anti-freeze":mine.slowed>0?"❄ Ralentizado · "+mine.slowed.toFixed(1)+" s":active.map(k=>labels[k]+" "+mine.effects[k].toFixed(1)+" s").join(" · ");
  document.querySelector('[data-action="split"]').disabled=mine.frozen>0||!r.allow_split||p.cells.length>=r.max_cells;
  document.querySelector('[data-action="eject"]').disabled=mine.frozen>0||!r.allow_eject;
  $("leaderboard").replaceChildren(...(latest.ranking||latest.players).slice().sort((a,b)=>b.score-a.score).slice(0,8).map((p,i)=>{const li=document.createElement("li"),rank=document.createElement("span"),avatar=document.createElement("i"),name=document.createElement("span"),score=document.createElement("span");if(p.id===me)li.className="me";rank.className="rank";rank.textContent=i+1;avatar.className="avatar";avatar.style.background=p.color;name.className="player-name";name.textContent=p.name+(p.id===me?" (tú)":"");score.className="points";score.textContent=p.score;li.append(rank,avatar,name,score);return li;}));
  const sig=latest.chat.map(c=>c.id).join();if(sig!==chatSignature){chatSignature=sig;const list=$("chat-list");list.replaceChildren(...latest.chat.map(c=>{const row=document.createElement("div"),b=document.createElement("b");b.textContent=c.name+": ";row.append(b,document.createTextNode(c.message));return row;}));list.scrollTop=list.scrollHeight;}
}
const smooth=new Map();
function resize(){const r=canvas.getBoundingClientRect(),d=Math.min(devicePixelRatio||1,2);view={w:r.width,h:r.height};canvas.width=Math.max(1,Math.round(r.width*d));canvas.height=Math.max(1,Math.round(r.height*d));ctx.setTransform(d,0,0,d,0,0);}
new ResizeObserver(resize).observe(canvas);resize();
function circle(x,y,r,fill,stroke,width=2){ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);if(fill){ctx.fillStyle=fill;ctx.fill();}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke();}}
function draw(t){
  const {w,h}=view;ctx.fillStyle="#080f1d";ctx.fillRect(0,0,w,h);
  const own=latest?.players.find(p=>p.id===me);
  if(own){camera.x+=(own.x-camera.x)*.14;camera.y+=(own.y-camera.y)*.14;const size=Math.max(...own.cells.map(c=>Math.hypot(c.x-own.x,c.y-own.y)+c.radius));const target=Math.max(.18,Math.min(1,Math.min(w,h)/(Math.max(650,size*4.4))));camera.z+=(target-camera.z)*.065;}
  const z=camera.z;
  ctx.save();ctx.translate(w/2,h/2);ctx.scale(z,z);ctx.translate(-camera.x,-camera.y);
  ctx.fillStyle="#142438";ctx.fillRect(0,0,world.width,world.height);
  ctx.strokeStyle="#20364c";ctx.lineWidth=1;ctx.beginPath();for(let x=0;x<=world.width;x+=90){ctx.moveTo(x,0);ctx.lineTo(x,world.height);}for(let y=0;y<=world.height;y+=90){ctx.moveTo(0,y);ctx.lineTo(world.width,y);}ctx.stroke();
  ctx.strokeStyle="#5b7f92";ctx.lineWidth=5;ctx.strokeRect(0,0,world.width,world.height);
  if(latest){
    const visible=(x,y,r=80)=>Math.abs(x-camera.x)<w/(2*z)+r&&Math.abs(y-camera.y)<h/(2*z)+r;
    for(const o of [...latest.orbs,...latest.pellets])if(visible(o.x,o.y)){circle(o.x,o.y,o.value>=10?9:4+o.value*.7,o.color||"#71e0d6");}
    for(const portal of latest.portals){if(!visible(portal.x,portal.y))continue;const r=portal.radius;circle(portal.x,portal.y,r,"#41346066","#c0a9ff",4);ctx.save();ctx.translate(portal.x,portal.y);ctx.rotate(t/1000+(portal.temporary?2:Number(portal.id)));ctx.lineWidth=4;ctx.strokeStyle="#b9a0ff";for(let i=0;i<3;i++){ctx.beginPath();ctx.arc(0,0,r*.67,i*2.094,i*2.094+1.45);ctx.stroke();}ctx.restore();ctx.fillStyle="#e9dfff";ctx.font="bold 15px system-ui";ctx.textAlign="center";ctx.fillText(portal.temporary?Math.ceil(portal.life)+"s":String.fromCharCode(65+portal.id),portal.x,portal.y+5);}
    for(const block of latest.barriers||[]){if(!visible(block.x,block.y,block.radius))continue;ctx.save();ctx.translate(block.x,block.y);ctx.beginPath();for(let i=0;i<6;i++){let a=i*Math.PI/3,x=Math.cos(a)*block.radius,y=Math.sin(a)*block.radius;i?ctx.lineTo(x,y):ctx.moveTo(x,y);}ctx.closePath();ctx.fillStyle="#516373a0";ctx.fill();ctx.strokeStyle="#ebc999";ctx.lineWidth=5;ctx.stroke();ctx.fillStyle="#fff0be";ctx.font="bold 17px system-ui";ctx.textAlign="center";ctx.fillText(Math.ceil(block.life)+"s",0,6);ctx.restore();}
    for(const virus of latest.viruses){if(!visible(virus.x,virus.y))continue;ctx.save();ctx.translate(virus.x,virus.y);ctx.beginPath();for(let i=0;i<24;i++){const a=i*Math.PI/12,r=virus.radius*(i%2===0?1:.76);i?ctx.lineTo(Math.cos(a)*r,Math.sin(a)*r):ctx.moveTo(Math.cos(a)*r,Math.sin(a)*r);}ctx.closePath();ctx.fillStyle="#2b8b73";ctx.fill();ctx.lineWidth=3;ctx.strokeStyle="#9ce1ba";ctx.stroke();circle(0,0,21,"#1d635e","#b2e8c9",2);ctx.restore();}
    const entries=latest.players.flatMap(p=>p.cells.map(c=>({p,c}))).sort((a,b)=>a.c.radius-b.c.radius),ids=new Set();
    for(const {p,c} of entries){ids.add(c.id);let v=smooth.get(c.id);if(!v){v={x:c.x,y:c.y,r:c.radius};smooth.set(c.id,v);}v.x+=(c.x-v.x)*.29;v.y+=(c.y-v.y)*.29;v.r+=(c.radius-v.r)*.25;if(!visible(v.x,v.y,v.r+40))continue;
      const r=v.r;ctx.save();ctx.translate(v.x,v.y);if(p.effects.veil>0)ctx.globalAlpha=.4;
      // Original translucent plasma membrane and nucleus.
      const g=ctx.createRadialGradient(-r*.26,-r*.3,r*.06,0,0,r);g.addColorStop(0,"#f3ffff");g.addColorStop(.2,p.color);g.addColorStop(1,"#35516b");circle(0,0,r,g,p.id===me?"#d6fff4":p.color,Math.max(2,r*.06));circle(-r*.19,-r*.22,r*.21,"#f5ffff55");circle(r*.22,r*.14,r*.13,"#0c243b66");if(p.effects.shield>0)circle(0,0,r+8,null,"#9ae6ff",3);if(p.effects.magnet>0){ctx.setLineDash([8,7]);circle(0,0,r+85,null,"#d8bbff86",2);ctx.setLineDash([]);}if(p.effects.pulse>0)circle(0,0,r+35,null,"#ffde9e",4);
      if(p.frozen>0){circle(0,0,r+8,"#89cfff83","#cbf5ff",5);ctx.fillStyle="#e9fdff";ctx.font="bold 16px system-ui";ctx.textAlign="center";ctx.fillText("❄",0,-r-12);}
      if(p.effects.freeze>0)circle(0,0,r+40,null,"#abedff",3);
      if(p.slowed>0)circle(0,0,r+5,"#86dcff60","#b7eaff",3);
      if(p.effects.recombine>0)circle(0,0,r+15,null,"#f3af82",3);
      if(p.effects.speed>0||p.effects.boost>0){ctx.setLineDash([9,5]);circle(0,0,r+7,null,"#d1f69a",2);ctx.setLineDash([]);}
      if(p.effects.cleanse>0)circle(0,0,r+11,null,"#fff3be",2);
      if(p.effects.growth>0||p.effects.fusion>0)circle(0,0,r+18,null,"#cba2ff",3);
      ctx.font="bold "+Math.max(11,Math.min(26,r*.44))+"px system-ui";ctx.textAlign="center";ctx.textBaseline="middle";ctx.lineWidth=3;ctx.strokeStyle="#122436";ctx.strokeText(p.name,0,-3);ctx.fillStyle="#fff";ctx.fillText(p.name,0,-3);ctx.font="600 "+Math.max(10,Math.min(21,r*.31))+"px system-ui";ctx.strokeText(String(c.mass),0,r*.43);ctx.fillText(String(c.mass),0,r*.43);ctx.restore();}
    for(const id of smooth.keys())if(!ids.has(id))smooth.delete(id);
  }else{
    for(let i=0;i<26;i++){const x=world.width/2+Math.sin(i*2.1+t/12000)*480,y=world.height/2+Math.cos(i*1.7+t/13000)*380;circle(x,y,4+i%5,["#5eead4","#b5a2ff","#edb375"][i%3]);}
  }
  ctx.restore();
  if(latest){const mw=Math.min(150,w*.32),mh=mw*world.height/world.width,mx=w-mw-13,my=13;
    ctx.fillStyle="#091529e8";ctx.fillRect(mx,my,mw,mh);ctx.strokeStyle="#52758e";ctx.strokeRect(mx,my,mw,mh);for(let j=1;j<4;j++){ctx.strokeStyle="#304356";ctx.beginPath();ctx.moveTo(mx+mw*j/4,my);ctx.lineTo(mx+mw*j/4,my+mh);ctx.moveTo(mx,my+mh*j/4);ctx.lineTo(mx+mw,my+mh*j/4);ctx.stroke();}
    ctx.font="10px system-ui";ctx.textAlign="left";ctx.fillStyle="#cbdeef";ctx.fillText("MINIMAPA",mx,my+mh+12);
    for(const v of latest.portals)circle(mx+v.x/world.width*mw,my+v.y/world.height*mh,3,null,"#bda1ff",1);
    for(const p of latest.players)circle(mx+p.x/world.width*mw,my+p.y/world.height*mh,p.id===me?3.5:2,p.id===me?"#fff":p.color);
  }
  requestAnimationFrame(draw);
}
requestAnimationFrame(draw);health();
