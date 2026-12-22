"""Loopback-only UI for the local synthetic lab. Standard library only."""
import argparse, json, secrets, webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .data import DataError,strict_json
from .supervision import Store,ROOT,CASES
from urllib.parse import urlsplit

PAGE=ROOT/"dashboard"/"supervision.html"
class LocalServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,port,store):
        super().__init__(("127.0.0.1",port),Handler)
        self.store=store
        self.token=secrets.token_urlsafe(32)
        self.authority=f"127.0.0.1:{self.server_port}"
        self.origin=f"http://{self.authority}"
class Handler(BaseHTTPRequestHandler):
    server_version="HQ-Local/0.7.3"
    sys_version=""
    def respond(self,status,payload,kind="application/json; charset=utf-8"):
        data=payload if isinstance(payload,bytes) else json.dumps(payload,ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY");self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data: blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers();self.wfile.write(data)
    def host_ok(self):
        if self.headers.get("Host")!=self.server.authority:
            self.respond(403,{"error":"Hôte non autorisé"});return False
        return True
    def log_message(self,fmt,*args):pass
    def do_GET(self):
        if not self.host_ok():return
        if self.path=="/":
            html=PAGE.read_text(encoding="utf-8").replace('content="STATIC_PREVIEW"','content="'+self.server.token+'"',1)
            self.respond(200,html.encode("utf-8"),"text/html; charset=utf-8")
        elif self.path=="/api/prospective-status":
            try:
                from .prospective import ProspectiveStore
                self.respond(200,ProspectiveStore(self.server.store.path.parent/"prospective.sqlite").audit())
            except Exception:self.respond(503,{"error":"Journal de collecte non vérifié ou indisponible."})
        elif self.path=="/api/status":
            try:self.respond(200,self.server.store.status())
            except Exception:self.respond(503,{"error":"Intégrité du journal non vérifiée. Laboratoire indisponible."})
        else:self.respond(404,{"error":"Route inexistante"})
    def do_POST(self):
        if not self.host_ok():return
        if self.headers.get("Origin")!=self.server.origin or not secrets.compare_digest(self.headers.get("X-HQ-Token",""),self.server.token):
            self.respond(403,{"error":"Origine ou jeton invalide"});return
        try:
            if self.headers.get("Content-Type","").split(";")[0]!="application/json":raise DataError("JSON requis")
            n=int(self.headers.get("Content-Length","-1"))
            if not 0<n<=4096:raise DataError("Taille de requête invalide")
            payload=strict_json(self.rfile.read(n))
            if not isinstance(payload,dict):raise DataError("Objet JSON requis")
            if self.path=="/api/run":
                if set(payload)!={"case"} or not isinstance(payload["case"],str) or payload["case"] not in CASES:raise DataError("Scénario non autorisé")
                result=self.server.store.run(payload["case"])
            elif self.path=="/api/pause":
                if set(payload)!={"paused"}:raise DataError("Champs invalides")
                result=self.server.store.set_pause(payload["paused"])
            elif self.path=="/api/audit":
                if payload!={}:raise DataError("Champs invalides")
                result=self.server.store.audit_sources()
            elif self.path=="/api/backup":
                if payload!={}:raise DataError("Champs invalides")
                result=self.server.store.backup()
            else:self.respond(404,{"error":"Aucune route autorisée pour cette action"});return
            self.respond(200,result)
        except (DataError,ValueError,TypeError) as e:
            self.respond(400,{"error":str(e)})
        except Exception:
            self.respond(503,{"error":"Opération interrompue ; vérifier le laboratoire avant de réessayer."})

def main():
    parser=argparse.ArgumentParser(description="HALAL QUANT AI : laboratoire local, hors ligne, fictif uniquement")
    parser.add_argument("--db",type=Path,default=ROOT/"runtime"/"supervision.sqlite")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--verify",action="store_true",help="Vérifier la base locale et terminer")
    parser.add_argument("--cycle-once",action="store_true",help="Auditer le registre local et rejouer les scénarios fictifs non encore enregistrés")
    args=parser.parse_args()
    store=Store(args.db)
    if args.verify:
        print("Intégrité vérifiée. Aucun ordre réel.");return
    if args.cycle_once:
        print(json.dumps(store.audit_sources(),ensure_ascii=False))
        for case in CASES:
            if store.status()["paused"]:
                print("Laboratoire en pause ; cycle arrêté.");break
            print(json.dumps(store.run(case),ensure_ascii=False))
        return
    from dashboard.build import build_local
    build_local()
    if not PAGE.exists():parser.error("Tableau de bord manquant")
    with LocalServer(args.port,store) as srv:
        url=srv.origin+"/"
        print(f"HALAL QUANT AI | LABORATOIRE SYNTHÉTIQUE\n{url}\nFermez avec Ctrl+C. Aucun accès Internet ni courtier.",flush=True)
        if not args.no_browser:webbrowser.open(url)
        try:srv.serve_forever()
        except KeyboardInterrupt:pass
if __name__=="__main__":main()
