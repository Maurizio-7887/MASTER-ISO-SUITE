"""Gateway didattico separato da wsgi.py: per allievo un'app Flask e un DB/file root.
Avvio esplicito solo in ambiente pilota, su volume persistente e una replica.
"""
import fcntl
import hmac
import hashlib
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlsplit

from werkzeug.wrappers import Request, Response
from .training_tokens import TokenError, verify_launch, grant, verify_grant
from .training_store import CapacityError, ReplayError, LaunchStore

COOKIE = "iso_sandbox_access"
TENANT = re.compile(r"[a-f0-9]{32}")

def _origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ("","/") or parsed.query or parsed.fragment):
        raise ValueError("Configurare un'origine HTTPS senza path.")
    return "https://" + parsed.netloc.lower()

def _directory(path):
    if not path.is_absolute() or path == Path("/") or path.resolve() != path:
        raise ValueError("Serve una directory assoluta dedicata non simbolica.")
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Directory non valida.")
    path.chmod(0o700)
    return path

class TrainingGateway:
    def __init__(self, root, launch_secret, session_secret, origin, academy_origin, max_tenants=20):
        if len(launch_secret)<32 or len(session_secret)<32 or hmac.compare_digest(launch_secret,session_secret):
            raise ValueError("Servono due segreti distinti di almeno 32 byte.")
        if not 1<=max_tenants<=100:
            raise ValueError("Capacità pilota da 1 a 100.")
        self.origin = _origin(origin)
        self.academy_origin = _origin(academy_origin)
        if self.origin == self.academy_origin:
            raise ValueError("L'Academy e il sandbox devono usare origini distinte.")
        self.root = _directory(Path(root))
        self.tenant_root = _directory(self.root / "tenants")
        control = self.root / "academy_control.sqlite"
        if control.is_symlink():
            raise ValueError("Archivio controllo non valido.")
        self.store = LaunchStore(control,max_tenants)
        self.launch_secret = launch_secret
        self.session_secret = session_secret
        self.apps = {}
        self.lock = threading.RLock()

    @classmethod
    def from_env(cls):
        # Nessun valore di sviluppo o fallback al DATABASE_URL aziendale.
        return cls(os.environ["ISO_TRAINING_ROOT"],os.environ["ISO_LAUNCH_SECRET"].encode(),
                   os.environ["ISO_SESSION_SECRET"].encode(),os.environ["ISO_TRAINING_ORIGIN"],
                   os.environ["ISO_ACADEMY_ORIGIN"],int(os.environ.get("ISO_MAX_TENANTS","20")))

    def tenant_app(self, tenant):
        if not TENANT.fullmatch(tenant) or not self.store.known(tenant):
            raise ValueError("Sandbox sconosciuto.")
        with self.lock:
            if tenant not in self.apps:
                root = _directory(self.tenant_root / tenant)
                db_path = root / "academy.sqlite"
                if db_path.is_symlink() or (root / ".init.lock").is_symlink():
                    raise ValueError("Archivio dati non valido.")
                uploads = _directory(root / "documents")
                # Serializza create_all e seed anche tra processi dello stesso servizio.
                with (root / ".init.lock").open("a") as locker:
                    fcntl.flock(locker,fcntl.LOCK_EX)
                    from . import create_app
                    from .config import Config
                    cfg = type("IsolatedTrainingConfig",(Config,),{
                        "TRAINING_TENANT":tenant,
                        "SECRET_KEY":hmac.new(self.session_secret,b"flask:"+tenant.encode(),hashlib.sha256).hexdigest(),
                        "SQLALCHEMY_DATABASE_URI":"sqlite:///"+str(db_path),
                        "SQLALCHEMY_ENGINE_OPTIONS":{"pool_pre_ping":True,"connect_args":{"timeout":15}},
                        "UPLOAD_FOLDER":str(uploads),
                        "DEMO_DATA":True,
                        "RAGIONE_SOCIALE":"ACME Saldature Srl — caso simulato",
                        "SEDE_LEGALE":"Sede didattica simulata",
                        "MAX_CONTENT_LENGTH":2*1024*1024,
                        "SESSION_COOKIE_NAME":"iso_student_session",
                        "SESSION_COOKIE_PATH":"/s/"+tenant,
                        "SESSION_COOKIE_SECURE":True,
                        "SESSION_COOKIE_HTTPONLY":True,
                        "SESSION_COOKIE_SAMESITE":"Lax",
                        "REMEMBER_COOKIE_SECURE":True,
                    })
                    app = create_app(cfg)
                    db_path.chmod(0o600)
                    self.apps[tenant]=app
                    fcntl.flock(locker,fcntl.LOCK_UN)
            return self.apps[tenant]

    def _response(self, text, status=200):
        return Response(text,status=status,content_type="text/plain; charset=utf-8",
                        headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer",
                                 "X-Content-Type-Options":"nosniff"})

    def _redirect(self, location):
        response=self._response("",303)
        response.headers["Location"]=location
        return response

    def _launch(self, request):
        if (request.method!="POST" or request.headers.get("Origin")!=self.academy_origin
                or request.mimetype!="application/x-www-form-urlencoded"
                or request.content_length is None or request.content_length>8192):
            return self._response("Accesso solo dalla pagina del master.",403)
        try:
            now=int(time.time())
            claims=verify_launch(request.form.get("token",""),self.launch_secret,now)
            tenant=self.store.consume(claims,now)
        except (TokenError,ReplayError):
            return self._response("Accesso non valido o scaduto. Riapri il master.",403)
        except CapacityError:
            return self._response("Capacità del pilota raggiunta. Contatta il docente.",503)
        prefix="/s/"+tenant
        response=self._redirect(prefix+"/")
        response.set_cookie(COOKIE,grant(tenant,claims["until"],self.session_secret),
                            max_age=claims["until"]-now,path=prefix,secure=True,httponly=True,samesite="Lax")
        return response

    def __call__(self,environ,start_response):
        request=Request(environ)
        host = request.host.lower()
        allowed_origin = urlsplit(self.origin).netloc
        # Railway probes use this dedicated Host; never enable it for launch or tenant routes.
        if (request.path == "/health" and request.method == "GET"
                and not environ.get("SCRIPT_NAME")
                and host in (allowed_origin, "healthcheck.railway.app")):
            return self._response("ok")(environ,start_response)
        if host != allowed_origin or environ.get("SCRIPT_NAME"):
            return self._response("Host non autorizzato.",400)(environ,start_response)
        if request.path=="/launch":
            return self._launch(request)(environ,start_response)
        match=re.fullmatch(r"/s/([0-9a-f]{32})(/.*)?",request.path)
        if not match:
            return self._response("Riapri il master dall'Academy.",404)(environ,start_response)
        tenant, tail=match.group(1), match.group(2) or "/"
        prefix="/s/"+tenant
        if tail.startswith("//") or "\\" in tail or any(part in (".","..") for part in tail.split("/")):
            return self._response("Percorso non valido.",400)(environ,start_response)
        try:
            verify_grant(request.cookies.get(COOKIE,""),tenant,self.session_secret)
            if not self.store.known(tenant):
                raise TokenError("unknown tenant")
        except TokenError:
            return self._response("Sessione non autorizzata o scaduta. Riapri il master.",403)(environ,start_response)
        if request.method not in ("GET","HEAD","POST"):
            return self._response("Metodo non ammesso.",405)(environ,start_response)
        if request.method=="POST" and request.headers.get("Origin")!=self.origin:
            return self._response("Origine della richiesta non autorizzata.",403)(environ,start_response)
        if tail=="/auth/logout" and request.method=="POST":
            response=self._redirect(self.academy_origin+"/global-quality")
            response.delete_cookie(COOKIE,path=prefix,secure=True,httponly=True,samesite="Lax")
            response.delete_cookie("iso_student_session",path=prefix,secure=True,httponly=True,samesite="Lax")
            return response(environ,start_response)
        app=self.tenant_app(tenant)
        # Non è un header HTTP: il marker viene scritto esclusivamente dopo il grant.
        env=environ.copy()
        env["SCRIPT_NAME"]=prefix
        env["PATH_INFO"]=tail
        env["iso.training.tenant"]=tenant
        def private_start(status,headers,exc_info=None):
            drop={"cache-control","referrer-policy","x-content-type-options","content-security-policy"}
            headers=[(k,v) for k,v in headers if k.lower() not in drop]
            headers.extend([("Cache-Control","no-store"),("Referrer-Policy","same-origin"),
                            ("X-Content-Type-Options","nosniff"),
                            ("Content-Security-Policy","frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'")])
            return start_response(status,headers,exc_info)
        return app(env,private_start)
