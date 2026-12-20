import asyncio, json, math, random, secrets, time
WIDTH, HEIGHT = 6200, 4200
TICK = 1/25
MAX_PLAYERS = 32
BASE = 36
MAX_MASS = 500000
# These are original arena balance values, configurable by the host.
POWER_COOLDOWNS = {"boost":4., "shield":12., "magnet":10., "pulse":8., "speed":12., "recombine":18., "fusion":24., "growth":15., "frost":16., "cleanse":12., "freeze":20., "portal":26., "veil":22., "barrier":25.}
POWER_DURATION = {"boost":.65, "shield":3., "magnet":4., "pulse":.6, "speed":6., "recombine":5., "fusion":.6, "growth":.8, "frost":2.5, "cleanse":3., "freeze":2.2, "portal":14., "veil":5., "barrier":12.}
POWER_COST = {"boost":5, "shield":12, "magnet":8, "pulse":10, "speed":12, "recombine":18, "fusion":24, "growth":16, "frost":15, "cleanse":10, "freeze":20, "portal":22, "veil":18, "barrier":16}
POWER_NAMES = {"boost":"Impulso","shield":"Escudo","magnet":"Imán","pulse":"Pulso","speed":"Speed","recombine":"Recombine","fusion":"Fusión","growth":"Masa","frost":"Crio","cleanse":"Anti-freeze","freeze":"Freeze","portal":"Portal","veil":"Velo","barrier":"Barrera"}
def new_power_config():
    return {k:{"enabled":True,"cooldown":POWER_COOLDOWNS[k],"duration":POWER_DURATION[k],"price":POWER_COST[k]} for k in POWER_COST}
COLORS = ["#5eead4","#8ba8ff","#f8be73","#fd86bd","#c6a1ff","#b9ec8b"]
TEAMS = {"solo":None,"aurora":"#73e5d5","ocaso":"#f6a66b","nova":"#b5a2ff"}

def clamp(v,a,b): return min(b,max(a,v))
def spawn(): return random.uniform(100,WIDTH-100),random.uniform(100,HEIGHT-100)
def radius(m): return min(520,4.8*math.sqrt(max(1,m)))
def dist(a,b): return math.hypot(a["x"]-b["x"],a["y"]-b["y"])
def new_inventory(): return {k:5 for k in POWER_COST}
def migrate_account(a):
    a.setdefault("infinite_powers",False)
    current=a.setdefault("inventory",{})
    for k,n in new_inventory().items():current.setdefault(k,n)
    return a
def make_cell(m,x,y,vx=0.,vy=0.,merge=0.):
    return {"id":secrets.token_hex(5),"mass":m,"x":x,"y":y,"vx":vx,"vy":vy,"merge":merge,"portal":0.}

class Arena:
    def __init__(self,bots=4):
        self.players,self.clients,self.accounts={},{},{}
        self.pending=0
        self.rules={"open_registration":True,"admission":"everyone","unlimited_boost":False,
            "unlimited_powers":False,"unlimited_coins":False,"energy_multiplier":1,"starting_energy":0,
            "movement_multiplier":1.,"starting_coins":30,"max_cells":8,"allow_split":True,"allow_eject":True,
            "viruses_enabled":True,"portals_enabled":True,"teams_enabled":True,"chat_enabled":True,"power_config":new_power_config()}
        self.orbs,self.pellets={},{}
        self.gates,self.barriers={},{}
        self.viruses=[{"id":str(i),"x":x,"y":y,"radius":45} for i,(x,y) in enumerate(
            [(900,900),(2600,1000),(4700,800),(1300,3000),(3500,2800),(5200,3200)])]
        self.portals=[{"id":i,"x":x,"y":y,"radius":72,"target":i^1} for i,(x,y) in enumerate(
            [(650,2150),(5550,2050),(3100,500),(3100,3700)])]
        self.frame=0;self.chat=[]
        for i in range(bots):self.add_player(f"Drón {i+1}",bot=True)
        for _ in range(420):self.add_orb()
    def add_player(self,name,bot=False,account_id=None,team="solo"):
        pid=secrets.token_hex(5); x,y=spawn(); a=self.accounts.get(account_id)
        if a is not None: migrate_account(a)
        team=team if self.rules["teams_enabled"] and team in TEAMS else "solo"
        p={"id":pid,"name":name,"account_id":account_id,"bot":bot,"team":team,"color":TEAMS[team] or random.choice(COLORS),
            "cells":[make_cell(min(MAX_MASS,BASE+(0 if bot else self.rules["starting_energy"])),x,y)],
            "dx":0.,"dy":0.,"last_input":time.monotonic(),"last_power":0.,"last_action":0.,"last_chat":0.,
            "effects":{k:0. for k in POWER_DURATION},"powers":{k:0. for k in POWER_COOLDOWNS},
            "inventory":a["inventory"] if a else new_inventory(),"coins":a["coins"] if a else 0,"respawns":0,"slowed":0.,"frozen":0.}
        self.players[pid]=p;self.sync(p);return pid
    def sync(self,p):
        cells=p["cells"];total=sum(c["mass"] for c in cells)
        p["score"]=round(total);p["x"]=sum(c["x"]*c["mass"] for c in cells)/total
        p["y"]=sum(c["y"]*c["mass"] for c in cells)/total;p["radius"]=radius(total)
        p["boost"]=p["effects"]["boost"];p["cooldown"]=p["powers"]["boost"]
    def add_orb(self):
        k=secrets.token_hex(4);x,y=spawn()
        self.orbs[k]={"id":k,"x":x,"y":y,"value":random.choice([2,2,3,5]),"color":random.choice(COLORS)}
    def coins(self,p,amount):
        a=self.accounts.get(p["account_id"])
        if a:a["coins"]=int(clamp(a["coins"]+amount,0,1000000000));p["coins"]=a["coins"]
    def infinite(self,p,power):
        account=self.accounts.get(p["account_id"],{})
        return self.rules["unlimited_powers"] or account.get("infinite_powers",False) or (power=="boost" and self.rules["unlimited_boost"])
    def buy(self,p,power):
        if not isinstance(power,str) or power not in POWER_COST or self.infinite(p,power):return False
        config=self.rules["power_config"][power]
        if not config["enabled"]:return False
        cost=config["price"]
        if (not self.rules["unlimited_coins"] and p["coins"]<cost) or p["inventory"][power]>=9999:return False
        if not self.rules["unlimited_coins"]:self.coins(p,-cost)
        p["inventory"][power]+=1;return True
    def friendly(self,p,q):return self.rules["teams_enabled"] and p["team"]!="solo" and p["team"]==q["team"]
    def use_power(self,p,power):
        if not isinstance(power,str) or power not in POWER_COOLDOWNS:return False
        now=time.monotonic()
        config=self.rules["power_config"][power]
        if not config["enabled"] or now-p["last_power"]<.18 or p["powers"][power]>0:return False
        if p["frozen"]>0 and power!="cleanse":return False
        if power=="portal" and not self.rules["portals_enabled"]:return False
        if power=="portal" and p["id"] in self.gates:return False
        if power=="barrier" and p["id"] in self.barriers:return False
        if power in ("recombine","fusion") and len(p["cells"])<2:return False
        if power=="fusion" and sum(c["mass"] for c in p["cells"])>MAX_MASS:return False
        if power=="growth" and all(c["mass"]>=MAX_MASS for c in p["cells"]):return False
        infinite=self.infinite(p,power)
        if not infinite and p["inventory"][power]<=0:return False
        if not infinite:p["inventory"][power]-=1
        p["last_power"]=now;p["powers"][power]=0. if infinite else config["cooldown"];p["effects"][power]=config["duration"]
        if power not in ("veil","cleanse"):
            p["effects"]["veil"]=0.
        if power=="pulse":
            for q in self.players.values():
                if q is p or self.friendly(p,q) or q["effects"]["shield"]>0:continue
                for c in q["cells"]:
                    dx,dy=c["x"]-p["x"],c["y"]-p["y"];d=math.hypot(dx,dy)
                    if .1<d<radius(p["score"])+135:c["vx"]+=dx/d*430;c["vy"]+=dy/d*430
        elif power=="recombine":
            # Remove the split waiting period. Movement pulls cells together quickly.
            for c in p["cells"]:c["merge"]=0.;c["vx"]=0.;c["vy"]=0.
        elif power=="fusion":
            # Consolidate our cells at their weighted center, keeping the total mass.
            total=sum(c["mass"] for c in p["cells"]);r=radius(total)
            p["cells"]=[make_cell(total,clamp(p["x"],r,WIDTH-r),clamp(p["y"],r,HEIGHT-r))]
        elif power=="growth":
            # Add 25% of current mass (minimum 30) to the cell with room.
            amount=max(30,round(p["score"]*.25))
            for c in sorted(p["cells"],key=lambda c:c["mass"]):
                added=min(amount,MAX_MASS-c["mass"]);c["mass"]+=added;amount-=added
                if not amount:break
        elif power=="frost":
            for q in self.players.values():
                if q is p or self.friendly(p,q) or q["effects"]["shield"]>0 or q["effects"]["cleanse"]>0:continue
                if any(dist(a,b)<radius(a["mass"])+radius(b["mass"])+160 for a in p["cells"] for b in q["cells"]):
                    q["slowed"]=max(q["slowed"],config["duration"])
        elif power=="freeze":
            # A bounded, non-stacking freeze around the caster's live cells.
            candidates=[q for q in self.players.values() if q is not p and not self.friendly(p,q)
                        and q["effects"]["shield"]<=0 and q["effects"]["cleanse"]<=0
                        and any(dist(a,b)<radius(a["mass"])+radius(b["mass"])+110 for a in p["cells"] for b in q["cells"])]
            for q in candidates:
                q["frozen"]=max(q["frozen"],config["duration"])
                q["effects"]["veil"]=0.
                for c in q["cells"]:c["vx"]=c["vy"]=0.
        elif power=="portal":
            # Original linked gates: entry close ahead, exit farther in the chosen direction.
            dx,dy=p["dx"],p["dy"];length=math.hypot(dx,dy)
            dx,dy=(dx/length,dy/length) if length>.01 else (1.,0.)
            r=radius(p["score"]);entry_distance=min(620,r+75);exit_distance=min(1450,entry_distance+780)
            entry={"id":"gate-"+p["id"]+"-a","x":clamp(p["x"]+dx*entry_distance,92,WIDTH-92),"y":clamp(p["y"]+dy*entry_distance,92,HEIGHT-92),"radius":78}
            dest={"id":"gate-"+p["id"]+"-b","x":clamp(p["x"]+dx*exit_distance,92,WIDTH-92),"y":clamp(p["y"]+dy*exit_distance,92,HEIGHT-92),"radius":78}
            if dist(entry,dest)<220:
                dest["x"]=clamp(entry["x"]-dx*780,92,WIDTH-92);dest["y"]=clamp(entry["y"]-dy*780,92,HEIGHT-92)
            self.gates[p["id"]]={"ends":[entry,dest],"life":config["duration"]}
        elif power=="barrier":
            dx,dy=p["dx"],p["dy"];length=math.hypot(dx,dy)
            dx,dy=(dx/length,dy/length) if length>.01 else (1.,0.)
            offset=radius(p["score"])+100
            self.barriers[p["id"]]={"id":"wall-"+p["id"],"x":clamp(p["x"]+dx*offset,80,WIDTH-80),
                "y":clamp(p["y"]+dy*offset,80,HEIGHT-80),"radius":75,"life":config["duration"],"owner":p["id"],"team":p["team"]}
        elif power=="cleanse":
            p["slowed"]=p["frozen"]=0.
        self.sync(p);return True
    def split_cell(self,p,c,angle,forced=False):
        if len(p["cells"])>=self.rules["max_cells"] or c["mass"]<BASE*2 or (not forced and not self.rules["allow_split"]):return False
        half=c["mass"]/2;c["mass"]=half;c["merge"]=10.
        dx,dy=math.cos(angle),math.sin(angle);r=radius(half)
        p["cells"].append(make_cell(half,clamp(c["x"]+dx*r*.8,r,WIDTH-r),clamp(c["y"]+dy*r*.8,r,HEIGHT-r),dx*580,dy*580,10.))
        return True
    def action(self,p,action):
        now=time.monotonic()
        if now-p["last_action"]<.14 or p["frozen"]>0:return False
        angle=math.atan2(p["dy"],p["dx"]);done=False
        if action=="split":
            for c in list(p["cells"]):done=self.split_cell(p,c,angle) or done
        elif action=="eject" and self.rules["allow_eject"]:
            dx,dy=math.cos(angle),math.sin(angle)
            for c in p["cells"]:
                if c["mass"]<BASE+12 or len(self.pellets)>=200:continue
                c["mass"]-=10;r=radius(c["mass"]);k=secrets.token_hex(4)
                self.pellets[k]={"id":k,"x":clamp(c["x"]+dx*(r+16),10,WIDTH-10),"y":clamp(c["y"]+dy*(r+16),10,HEIGHT-10),
                    "vx":dx*410,"vy":dy*410,"value":10,"color":p["color"],"owner":p["id"],"life":25.};done=True
        if done:p["last_action"]=now;p["effects"]["veil"]=0.;self.sync(p)
        return done
    def grant_mass(self,p,amount):
        c=max(p["cells"],key=lambda c:c["mass"]);c["mass"]=min(MAX_MASS,c["mass"]+amount);self.sync(p)
    def active_portals(self):
        if not self.rules["portals_enabled"]:return []
        dynamic=[dict(end,temporary=True,life=round(gate["life"],1),target=gate["ends"][1-i]["id"])
                 for gate in self.gates.values() for i,end in enumerate(gate["ends"])]
        return self.portals+dynamic
    def visible_to(self,viewer,target):
        return viewer is target or self.friendly(viewer,target) or target["effects"]["veil"]<=0
    def update(self,dt):
        now=time.monotonic()
        for collection,enabled in ((self.gates,self.rules["portals_enabled"] and self.rules["power_config"]["portal"]["enabled"]),
                                   (self.barriers,self.rules["power_config"]["barrier"]["enabled"])):
            for key,obj in list(collection.items()):
                obj["life"]-=dt
                if not enabled or obj["life"]<=0 or key not in self.players:del collection[key]
        portals=self.active_portals();portal_lookup={q["id"]:q for q in portals}
        for k,o in list(self.pellets.items()):
            o["life"]-=dt
            if o["life"]<=0:del self.pellets[k];continue
            o["x"]=clamp(o["x"]+o["vx"]*dt,10,WIDTH-10);o["y"]=clamp(o["y"]+o["vy"]*dt,10,HEIGHT-10)
            o["vx"]*=.92;o["vy"]*=.92
        grid={};pitch=260
        for pool in (self.orbs,self.pellets):
            for k,o in pool.items():grid.setdefault((int(o["x"]//pitch),int(o["y"]//pitch)),[]).append((pool,k))
        for p in self.players.values():
            if p["bot"] and self.orbs:
                o=min(self.orbs.values(),key=lambda o:(o["x"]-p["x"])**2+(o["y"]-p["y"])**2)
                dx,dy=o["x"]-p["x"],o["y"]-p["y"];d=max(1,math.hypot(dx,dy));p["dx"],p["dy"]=dx/d,dy/d
            elif now-p["last_input"]>.6:p["dx"]=p["dy"]=0.
            for k in POWER_COST:p["powers"][k]=max(0,p["powers"][k]-dt);p["effects"][k]=max(0,p["effects"][k]-dt)
            p["slowed"]=max(0,p["slowed"]-dt);p["frozen"]=max(0,p["frozen"]-dt)
            for c in list(p["cells"]):
                r=radius(c["mass"]);c["merge"]=max(0,c["merge"]-dt);c["portal"]=max(0,c["portal"]-dt)
                speed=240*self.rules["movement_multiplier"]*max(.24,(BASE/c["mass"])**.24)*(.75 if p["bot"] else 1)*(1.85 if p["effects"]["boost"]>0 else (1.65 if p["effects"]["speed"]>0 else 1))*(.22 if p["slowed"]>0 else 1)
                if p["frozen"]>0:c["vx"]=c["vy"]=0.
                else:
                    c["x"]=clamp(c["x"]+(p["dx"]*speed+c["vx"])*dt,r,WIDTH-r);c["y"]=clamp(c["y"]+(p["dy"]*speed+c["vy"])*dt,r,HEIGHT-r)
                    for block in self.barriers.values():
                        if block["owner"]==p["id"] or (self.rules["teams_enabled"] and p["team"]!="solo" and block["team"]==p["team"]):continue
                        dx,dy=c["x"]-block["x"],c["y"]-block["y"];d=math.hypot(dx,dy);limit=r+block["radius"]
                        if d<limit:
                            ux,uy=(dx/d,dy/d) if d>.001 else (1.,0.)
                            c["x"]=clamp(block["x"]+ux*limit,r,WIDTH-r);c["y"]=clamp(block["y"]+uy*limit,r,HEIGHT-r);c["vx"]=c["vy"]=0.
                c["vx"]*=.90;c["vy"]*=.90
                if p["frozen"]<=0 and c["merge"]<=0 and len(p["cells"])>1:
                    dx,dy=p["x"]-c["x"],p["y"]-c["y"];d=math.hypot(dx,dy)
                    if d>1:
                        step=min(d,(950 if p["effects"]["recombine"]>0 else 85)*dt);c["x"]+=dx/d*step;c["y"]+=dy/d*step
                reach=r+(85 if p["effects"]["magnet"]>0 else 5)
                for gx in range(int((c["x"]-reach)//pitch),int((c["x"]+reach)//pitch)+1):
                    for gy in range(int((c["y"]-reach)//pitch),int((c["y"]+reach)//pitch)+1):
                        for pool,k in grid.get((gx,gy),()):
                            o=pool.get(k)
                            if not o or (o.get("owner")==p["id"] and o.get("life",0)>24):continue
                            if dist(c,o)<=reach:
                                c["mass"]=min(MAX_MASS,c["mass"]+o["value"]*(self.rules["energy_multiplier"] if pool is self.orbs else 1))
                                if pool is self.orbs:self.coins(p,1)
                                del pool[k]
                if self.rules["viruses_enabled"] and p["frozen"]<=0 and p["effects"]["shield"]<=0 and c["mass"]>=120 and c["portal"]<=0:
                    for v in self.viruses:
                        if dist(c,v)<r*.55+v["radius"]:
                            if self.split_cell(p,c,random.uniform(-math.pi,math.pi),True):c["portal"]=4.;p["cells"][-1]["portal"]=4.
                            break
                if self.rules["portals_enabled"] and c["portal"]<=0 and p["frozen"]<=0:
                    for portal in portals:
                        if dist(c,portal)<portal["radius"]*.65:
                            dest=portal_lookup[portal["target"]];c["x"],c["y"]=dest["x"],dest["y"];c["portal"]=4.;c["vx"]=c["vy"]=0.;break
            # Own cells merge after cooldown; until then they gently repel.
            for a in list(p["cells"]) if p["frozen"]<=0 else []:
                if a not in p["cells"]:continue
                for b in list(p["cells"])[p["cells"].index(a)+1:]:
                    dx,dy=b["x"]-a["x"],b["y"]-a["y"];d=math.hypot(dx,dy);ra,rb=radius(a["mass"]),radius(b["mass"])
                    if a["merge"]==b["merge"]==0 and a["mass"]+b["mass"]<=MAX_MASS and d<(ra+rb)*1.025:
                        m=a["mass"]+b["mass"];a["x"]=(a["x"]*a["mass"]+b["x"]*b["mass"])/m;a["y"]=(a["y"]*a["mass"]+b["y"]*b["mass"])/m
                        a["mass"]=min(MAX_MASS,m);p["cells"].remove(b)
                    elif d<ra+rb:
                        ux,uy=(dx/d,dy/d) if d>.001 else (1.,0.);push=min((ra+rb-d)*.5,25)
                        a["x"]-=ux*push;a["y"]-=uy*push;b["x"]+=ux*push;b["y"]+=uy*push
            self.sync(p)
        players=list(self.players.values())
        for i,p in enumerate(players):
            for q in players[i+1:]:
                if self.friendly(p,q):continue
                for a in list(p["cells"]):
                    if a not in p["cells"]:continue
                    for b in list(q["cells"]):
                        if b not in q["cells"]:continue
                        big,small,owner,victim=(a,b,p,q) if a["mass"]>=b["mass"] else (b,a,q,p)
                        if victim["effects"]["shield"]>0 or big["mass"]<small["mass"]*1.5:continue
                        if dist(big,small)<radius(big["mass"])-radius(small["mass"])*.27:
                            big["mass"]=min(MAX_MASS,big["mass"]+small["mass"]);victim["cells"].remove(small);self.coins(owner,5);owner["effects"]["veil"]=victim["effects"]["veil"]=0.
                            if small is a:break
        for p in players:
            if not p["cells"]:
                x,y=spawn();p["cells"]=[make_cell(BASE,x,y)];p["effects"]["shield"]=3.;p["slowed"]=p["frozen"]=0.;p["effects"]["veil"]=0.;p["respawns"]+=1
            for c in p["cells"]:
                r=radius(c["mass"]);c["x"]=clamp(c["x"],r,WIDTH-r);c["y"]=clamp(c["y"],r,HEIGHT-r)
            self.sync(p)
        while len(self.orbs)<420:self.add_orb()
    def snapshot(self):
        public=[]
        for p in self.players.values():
            v={k:p[k] for k in ("id","name","x","y","score","color","bot","team","effects","respawns","slowed","frozen")}
            v["cells"]=[{"id":c["id"],"x":round(c["x"],1),"y":round(c["y"],1),"mass":round(c["mass"]),"radius":round(radius(c["mass"]),1),"merge":round(c["merge"],1)} for c in p["cells"]]
            public.append(v)
        return {"type":"state","players":public,"orbs":list(self.orbs.values()),
            "pellets":[{k:o[k] for k in ("id","x","y","value","color")} for o in self.pellets.values()],
            "viruses":self.viruses if self.rules["viruses_enabled"] else [],"portals":self.active_portals(),"barriers":list(self.barriers.values()),
            "frame":self.frame,"humans":len(self.clients),"chat":self.chat[-20:],
            "rules":{k:self.rules[k] for k in ("unlimited_boost","unlimited_powers","unlimited_coins","max_cells","allow_split","allow_eject","chat_enabled","teams_enabled","portals_enabled","power_config")}}
    async def run(self):
        loop=asyncio.get_running_loop();next_tick=loop.time()
        while True:
            next_tick+=TICK;self.update(TICK);self.frame+=1
            if self.frame%2==0 and self.clients:
                common=self.snapshot()
                async def send(pid,ws):
                    p=self.players.get(pid)
                    if not p:return
                    packet=dict(common);packet["self"]={k:p[k] for k in ("inventory","coins","powers","effects","cooldown","slowed","frozen")};packet["self"]["infinite"]={k:self.infinite(p,k) for k in POWER_COST}
                    packet["players"]=[v for v in common["players"] if v["id"] in self.players and self.visible_to(p,self.players[v["id"]])]
                    packet["ranking"]=[{k:v[k] for k in ("id","name","score","color")} for v in common["players"]]
                    view=max(1600,min(3500,850+radius(p["score"])*5))
                    for key in ("orbs","pellets"):packet[key]=[o for o in common[key] if abs(o["x"]-p["x"])<view and abs(o["y"]-p["y"])<view]
                    try:await asyncio.wait_for(ws.send_str(json.dumps(packet,separators=(",",":"))),timeout=.18)
                    except (TimeoutError,ConnectionError,RuntimeError):await ws.close()
                await asyncio.gather(*(send(pid,ws) for pid,ws in list(self.clients.items())))
            if next_tick<loop.time()-TICK:next_tick=loop.time()
            await asyncio.sleep(max(0,next_tick-loop.time()))
