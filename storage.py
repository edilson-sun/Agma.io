"""Local SQLite snapshot: password hashes, rules and virtual inventory only."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

class Storage:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS game (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        self.path.chmod(0o600)

    def load(self,arena):
        with closing(sqlite3.connect(self.path)) as db, db:
            row=db.execute("SELECT data FROM game WHERE id=1").fetchone()
        if not row:return
        root=json.loads(row[0])
        arena.rules.update({k:v for k,v in root["rules"].items() if k in arena.rules})
        for k,a in root["accounts"].items():
            a["salt"]=bytes.fromhex(a["salt"]);a["digest"]=bytes.fromhex(a["digest"])
            arena.accounts[k]=a

    def save(self,arena):
        accounts={k:dict(a,salt=a["salt"].hex(),digest=a["digest"].hex()) for k,a in arena.accounts.items()}
        data=json.dumps({"rules":arena.rules,"accounts":accounts},separators=(",",":"))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO game(id,data) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",(data,))
