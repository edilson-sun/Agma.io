"use strict";
const el=id=>document.getElementById(id);
let adminToken="";
async function api(path, body){
  const result=await fetch(path,{method:body===undefined?"GET":"POST",headers:{"Authorization":"Bearer "+adminToken,"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body),cache:"no-store"});
  if(!result.ok){throw new Error(await result.text());}
  return result.json();
}
function message(text,ok=false){el("status-text").textContent=text;el("status-text").classList.toggle("ok",ok);}
function update(data,fillRules=true){
  el("count").textContent=data.players+" / "+data.capacity+" jugadores en línea · "+data.accounts.length+" cuentas";
  const form=el("rules-form");if(fillRules)for(const [key,value] of Object.entries(data.rules)){let input=form.elements.namedItem(key);if(!input)continue;if(input.type==="checkbox")input.checked=value;else input.value=value;}
  const tbody=el("accounts");tbody.replaceChildren();
  const ordered=data.accounts.slice().sort((a,b)=>Number(b.online)-Number(a.online)||a.name.localeCompare(b.name));
  for(const account of ordered){
    const tr=document.createElement("tr");
    for(const value of [account.name,account.banned?"Suspendida":account.online?"En línea":"Desconectada",account.allowed?"Autorizada":"Sin autorización",account.energy??"—"]){let td=document.createElement("td");td.textContent=value;tr.append(td);}
    const actions=document.createElement("td");
    function button(label,action,danger=false){
      const b=document.createElement("button");b.type="button";b.textContent=label;if(danger)b.className="danger";
      b.onclick=async()=>{let body={id:account.id,action};if(action==="grant"){const raw=prompt("Cantidad de energía a añadir (0–1000000):","1000");if(raw===null)return;body.amount=Number(raw);if(!Number.isInteger(body.amount)||body.amount<0||body.amount>1000000){message("Cantidad inválida");return;}}
        if(action==="ban"&&!confirm("¿Suspender esta cuenta?"))return;
        try{await api("/api/admin/account",body);message("Cambio aplicado.",true);await load(false);}catch(e){message(e.message);}};
      actions.append(b);
    }
    button(account.banned?"Desbanear":"Banear",account.banned?"unban":"ban",!account.banned);
    button(account.allowed?"Retirar acceso":"Autorizar",account.allowed?"disallow":"allow");
    if(account.online){button("Expulsar","kick",true);button("+ Energía","grant");}tr.append(actions);tbody.append(tr);
  }
  if(!ordered.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=5;td.textContent="Todavía no hay cuentas registradas.";tr.append(td);tbody.append(tr);}
}
async function load(fillRules=true){update(await api("/api/admin/state"),fillRules);}
el("login-form").onsubmit=async e=>{e.preventDefault();adminToken=el("token").value;el("login-error").textContent="";
  try{await load();el("token").value="";el("login").hidden=true;el("dashboard").hidden=false;message("Acceso autorizado.",true);}
  catch(e){adminToken="";el("login-error").textContent="No se pudo acceder: "+e.message;}};
el("logout").onclick=()=>{adminToken="";el("dashboard").hidden=true;el("login").hidden=false;el("token").value="";};
el("refresh").onclick=()=>load(false).catch(e=>message(e.message));
el("rules-form").onsubmit=async e=>{e.preventDefault();const f=e.target.elements;
  const body={admission:f.admission.value,open_registration:f.open_registration.checked,unlimited_boost:f.unlimited_boost.checked,unlimited_powers:f.unlimited_powers.checked,energy_multiplier:Number(f.energy_multiplier.value),starting_energy:Number(f.starting_energy.value),movement_multiplier:Number(f.movement_multiplier.value)};
  try{await api("/api/admin/rules",body);await load();message("Reglas guardadas.",true);}catch(e){message(e.message);}};
