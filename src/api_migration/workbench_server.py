"""Loopback-only HTTP review surface. No arbitrary filesystem or shell API."""
import hmac
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from .jsonio import ContractError, canonical, loads
from .workbench import Workbench
from .workbench_store import Conflict

ASSETS=Path(__file__).parent/'workbench_assets'
RUN=re.compile(r'^/api/runs/(review-[a-f0-9]{32})(?:/(actions|export|artifacts/[a-f0-9]{64}))?$')


class ReviewServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False

    def __init__(self,manager,port=0):
        self.manager=manager
        self.token=secrets.token_urlsafe(32)
        self.slots=threading.BoundedSemaphore(16)
        super().__init__(('127.0.0.1',port),Handler)
        self.origin=f'http://127.0.0.1:{self.server_port}'
        self.allowed_hosts={f'127.0.0.1:{self.server_port}',f'localhost:{self.server_port}'}
        self.url=self.origin+'/#token='+self.token

    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:super().process_request(request,address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'

    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self,*args):
        pass  # Never log session tokens, payload excerpts or arbitrary URL input.

    def send(self,status,body,content_type='application/json; charset=utf-8',filename=None):
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass

    def guard(self,write=False):
        if any(len(self.headers.get_all(name,[]))>1 for name in ('Host','Origin','Authorization','Content-Length','Content-Type','Transfer-Encoding')):
            raise ContractError('Duplicate security or framing header')
        if self.headers.get('Host') not in self.server.allowed_hosts:
            raise PermissionError('Unexpected Host header')
        origin=self.headers.get('Origin')
        allowed={'http://'+host for host in self.server.allowed_hosts}
        if origin is not None and origin not in allowed:
            raise PermissionError('Cross-origin requests are forbidden')
        path=urlsplit(self.path)
        if path.query:raise ContractError('Query parameters are unsupported')
        if path.path.startswith('/api/'):
            supplied=self.headers.get('Authorization','')
            if not hmac.compare_digest(supplied,'Bearer '+self.server.token):
                raise PermissionError('Open the workbench URL printed by its server to obtain a session')
        if write:
            if origin not in allowed:raise PermissionError('A same-origin action is required')
            if self.headers.get('Transfer-Encoding'):raise ContractError('Chunked action bodies are unsupported')
            if self.headers.get('Content-Type','').split(';')[0].strip()!='application/json':
                raise ContractError('Actions require application/json')
        return path.path

    def do_GET(self):
        try:
            path=self.guard()
            if path=='/favicon.ico':self.send(204,b'','image/x-icon');return
            assets={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/app.css':('app.css','text/css; charset=utf-8')}
            if path in assets:
                filename,kind=assets[path];self.send(200,(ASSETS/filename).read_bytes(),kind);return
            if path=='/api/meta':value=self.server.manager.meta()
            elif path=='/api/runs':value=self.server.manager.store.list()
            else:
                match=RUN.fullmatch(path)
                if not match:self.send(404,canonical({'error':'Unknown route'}));return
                run_id,suffix=match.groups()
                if suffix=='export':
                    archive=self.server.manager.export(run_id)
                    self.send(200,archive.read_bytes(),'application/zip',run_id+'.zip');return
                if suffix and suffix.startswith('artifacts/'):
                    name,data=self.server.manager.artifact(run_id,suffix.split('/')[1])
                    self.send(200,data,'application/octet-stream',name);return
                if suffix:raise ContractError('This route requires POST')
                value=self.server.manager.view(run_id)
            self.send(200,canonical(value))
        except PermissionError as error:self.failure(403,error)
        except Conflict as error:self.failure(409,error)
        except (ContractError,OSError,ValueError,KeyError,TypeError) as error:self.failure(400,error)
        except Exception:self.failure(500,RuntimeError('Workbench error; inspect the local workspace and restart'))

    def do_POST(self):
        try:
            path=self.guard(write=True)
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=16384:raise ContractError('Action body must be 1-16384 bytes')
            body=loads(self.rfile.read(length).decode('utf-8'))
            if not isinstance(body,dict):raise ContractError('Action must be a JSON object')
            if path=='/api/runs':
                if body:raise ContractError('Repository is registered at startup; no extra settings accepted')
                value=self.server.manager.new_run()
            else:
                match=RUN.fullmatch(path)
                if not match or match.group(2)!='actions':raise ContractError('Unknown action route')
                fields={'action','revision','actor','mapping_id','usage_id','analysis_sha256','context_hash','reviewed'}
                if set(body)-fields or not {'action','revision'}.issubset(body):raise ContractError('Unknown or missing action fields')
                if body['action'] not in {'build','approve','verify','cancel'}:raise ContractError('Unknown action')
                specific={'build':{'mapping_id','usage_id','analysis_sha256','reviewed'},
                    'approve':{'context_hash','reviewed'},'verify':set(),'cancel':set()}
                if set(body)-({'action','revision','actor'}|specific[body['action']]):
                    raise ContractError('Fields do not belong to this action')
                if type(body['revision']) is not int or body['revision']<1:
                    raise ContractError('Revision must be a positive integer')
                if body['action'] in {'build','approve'} and body.get('reviewed') is not True:
                    raise ContractError('Explicit review confirmation is required')
                body.pop('reviewed',None)
                value=self.server.manager.act(match.group(1),**body)
            self.send(202,canonical({key:value[key] for key in ('id','stage','revision')}))
        except PermissionError as error:self.failure(403,error)
        except Conflict as error:self.failure(409,error)
        except (ContractError,OSError,ValueError,KeyError,TypeError) as error:self.failure(400,error)
        except Exception:self.failure(500,RuntimeError('Workbench error; no verified result was issued'))

    def failure(self,status,error):
        self.close_connection=True
        self.send(status,canonical({'error':str(error)[:700]}))


def serve(repo,workspace,port=0,open_browser=False):
    manager=Workbench(repo,workspace)
    try:
        server=ReviewServer(manager,port)
        print('Local review workbench: '+server.url,flush=True)
        print('This URL grants this local session access. Press Ctrl+C to stop.',flush=True)
        if open_browser:
            import webbrowser
            webbrowser.open(server.url)
        try:server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:pass
        finally:server.server_close()
    finally:manager.close()
