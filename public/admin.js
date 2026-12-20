"use strict";
const el=id=>document.getElementById(id);
let adminToken="",powerNames={};
async function api(path, body){
  const result=await fetch(path,{method:body===undefined?"GET":"POST",headers:{"Authorization":"Bearer "+adminToken,"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body),cache:"no-store"});
  if(!result.ok){throw new Error(await result.text());}
  return result.json();
}
function message(text,ok=false){el("status-text").textContent=text;el("status-text").classList.toggle("ok",ok);}
function update(data,fillRules=true){
  el("count").textContent=data.players+" / "+data.capacity+" jugadores en línea · "+data.accounts.length+" cuentas";
  const form=el("rules-form");if(fillRules)for(const [key,value] of Object.entries(data.rules)){let input=form.elements.namedItem(key);if(!input)continue;if(input.type==="checkbox")input.checked=value;else input.value=value;}
  powerNames=data.power_names||{};
  if(fillRules){
    el("power-settings").replaceChildren(...Object.entries(data.rules.power_config||{}).map(([k,v])=>{
      const tr=document.createElement("tr");tr.dataset.power=k;
      const title=document.createElement("td");title.textContent=powerNames[k]||k;tr.append(title);
      for(const f of ["enabled","duration","cooldown","price"]){
        const td=document.createElement("td"),input=document.createElement("input");input.name=f;input.setAttribute("aria-label",(powerNames[k]||k)+" "+f);
        if(f==="enabled"){input.type="checkbox";input.checked=v[f];}else{input.type="number";input.min=f==="duration"?".1":"0";input.max=f==="price"?"100000":"120";input.step=f==="price"?"1":"any";input.required=true;input.value=v[f];}
        td.append(input);tr.append(td);
      }return tr;
    }));
  }
  const tbody=el("accounts");tbody.replaceChildren();
  const ordered=data.accounts.slice().sort((a,b)=>Number(b.online)-Number(a.online)||a.name.localeCompare(b.name));
  for(const account of ordered){
    const tr=document.createElement("tr");
    for(const value of [account.name,account.banned?"Suspendida":account.online?"En línea":"Desconectada",account.allowed?"Autorizada":"Sin autorización",account.energy??"—",account.coins, (account.infinite_powers?"∞ · ":"")+Object.entries(account.inventory).map(([k,v])=>(powerNames[k]||k)+": "+v).join(" · ")]){let td=document.createElement("td");td.textContent=value;tr.append(td);}
    const actions=document.createElement("td");
    function button(label,action,danger=false){
      const b=document.createElement("button");b.type="button";b.textContent=label;if(danger)b.className="danger";
      b.onclick=async()=>{let body={id:account.id,action};if(["grant","grant_coins","grant_powers"].includes(action)){const max=action==="grant_powers"?9999:1000000;const raw=prompt("Cantidad a añadir (máximo "+max+"):",action==="grant_powers"?"10":"1000");if(raw===null)return;body.amount=Number(raw);if(!Number.isInteger(body.amount)||body.amount<0||body.amount>max){message("Cantidad inválida");return;}if(action==="grant_powers"){const select=actions.querySelector("select");if(select?.value)body.power=select.value;}}
        if(action==="ban"&&!confirm("¿Suspender esta cuenta?"))return;
        try{await api("/api/admin/account",body);message("Cambio aplicado.",true);await load(false);}catch(e){message(e.message);}};
      actions.append(b);
    }
    button(account.banned?"Desbanear":"Banear",account.banned?"unban":"ban",!account.banned);
    button(account.allowed?"Retirar acceso":"Autorizar",account.allowed?"disallow":"allow");
    if(account.online){button("Expulsar","kick",true);button("+ Masa","grant");}button("+ Monedas","grant_coins");
    const selector=document.createElement("select");selector.setAttribute("aria-label","Poder que deseas entregar");selector.append(new Option("Todos los poderes",""));
    Object.entries(powerNames).forEach(([k,name])=>selector.append(new Option(name,k)));actions.append(selector);
    button("+ Poderes","grant_powers");button(account.infinite_powers?"Quitar ∞":"Poderes ∞",account.infinite_powers?"infinite_off":"infinite_on");tr.append(actions);tbody.append(tr);
  }
  if(!ordered.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=7;td.textContent="Todavía no hay cuentas registradas.";tr.append(td);tbody.append(tr);}
}
async function load(fillRules=true){update(await api("/api/admin/state"),fillRules);}
el("login-form").onsubmit=async e=>{e.preventDefault();adminToken=el("token").value;el("login-error").textContent="";
  try{await load();el("token").value="";el("login").hidden=true;el("dashboard").hidden=false;message("Acceso autorizado.",true);}
  catch(e){adminToken="";el("login-error").textContent="No se pudo acceder: "+e.message;}};
el("logout").onclick=()=>{adminToken="";el("dashboard").hidden=true;el("login").hidden=false;el("token").value="";};
el("refresh").onclick=()=>load(false).catch(e=>message(e.message));
el("rules-form").onsubmit=async e=>{e.preventDefault();const f=e.target.elements;
  const body={unlimited_coins:f.unlimited_coins.checked,allow_split:f.allow_split.checked,allow_eject:f.allow_eject.checked,viruses_enabled:f.viruses_enabled.checked,portals_enabled:f.portals_enabled.checked,teams_enabled:f.teams_enabled.checked,chat_enabled:f.chat_enabled.checked,max_cells:Number(f.max_cells.value),starting_coins:Number(f.starting_coins.value),admission:f.admission.value,open_registration:f.open_registration.checked,unlimited_boost:f.unlimited_boost.checked,unlimited_powers:f.unlimited_powers.checked,energy_multiplier:Number(f.energy_multiplier.value),starting_energy:Number(f.starting_energy.value),movement_multiplier:Number(f.movement_multiplier.value)};
  try{await api("/api/admin/rules",body);await load();message("Reglas guardadas.",true);}catch(e){message(e.message);}};

el("powers-form").onsubmit=async e=>{
  e.preventDefault();const power_config={};
  for(const tr of el("power-settings").querySelectorAll("tr")){
    const get=k=>tr.querySelector('[name="'+k+'"]');
    power_config[tr.dataset.power]={enabled:get("enabled").checked,duration:Number(get("duration").value),cooldown:Number(get("cooldown").value),price:Number(get("price").value)};
  }
  try{await api("/api/admin/rules",{power_config});await load();message("Poderes actualizados.",true);}catch(e){message(e.message);}
};
