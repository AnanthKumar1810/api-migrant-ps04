"""Trusted local API with HTTP observations outside evaluated consumer authority."""
import http.server
import json
import os
import selectors
import subprocess
import sys
import threading
import time

job = json.load(open('/job.json'))
os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:job['cpu_limit']])
requests = []


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        length = int(self.headers.get('Content-Length','0'))
        if not 0<length<=8192:
            self.send_error(413)
            return
        data = json.loads(self.rfile.read(length))
        key = 'customer_name' if job['api_version']=='old' else 'customer_display_name'
        if self.path!='/invoices':
            status,value = 404,{'error':'not_found'}
        elif not isinstance(data,dict):
            status,value = 422,{'error':'invalid_payload'}
        elif data.get('amount',0)<0:
            status,value = 422,{'error':'invalid_amount'}
        elif key not in data:
            status,value = 422,{'error':'missing_'+key}
        else:
            status,value = 201,{'id':'inv_'+data[key].lower().replace(' ','_'),'status':'created'}
        requests.append({'method':'POST','path':self.path,'body':data,'status':status})
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())


def collect(argv,input_bytes=None):
    process = subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,env={'HOME':'/tmp','LANG':'C.UTF-8'})
    selector = selectors.DefaultSelector()
    selector.register(process.stdout,selectors.EVENT_READ,'stdout')
    selector.register(process.stderr,selectors.EVENT_READ,'stderr')
    buffers = {'stdout':bytearray(),'stderr':bytearray()}
    start = time.monotonic()
    try:
        if input_bytes is not None:
            process.stdin.write(input_bytes)
        process.stdin.close()
        while selector.get_map():
            if time.monotonic()-start>job['timeout_seconds']:
                raise TimeoutError('Consumer exceeded timeout')
            for key,_ in selector.select(0.05):
                data = os.read(key.fileobj.fileno(),65536)
                if data:
                    buffers[key.data].extend(data)
                else:
                    selector.unregister(key.fileobj)
            if sum(map(len,buffers.values()))>job['max_log_bytes']:
                raise RuntimeError('Consumer output exceeded limit')
        return {'returncode':process.wait(timeout=1),
                'stdout':buffers['stdout'].decode('utf-8','replace'),
                'stderr':buffers['stderr'].decode('utf-8','replace')}
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        selector.close()
        process.stdout.close()
        process.stderr.close()


server = http.server.HTTPServer(('127.0.0.1',8765),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    if job['check_kind']=='project_tests':
        observed = collect([sys.executable,'-I','-B','-S','/harness/run_tests.py'])
        print(json.dumps({'kind':'project_observation','fixture_ready':True,**observed}),flush=True)
    else:
        rows = []
        for case in job['cases']:
            requests.clear()
            observed = collect([sys.executable,'-I','-B','-S','/harness/exec_rename.py',
                str(job['memory_mib']),str(job['cpu_seconds'])],json.dumps(case['input']).encode())
            rows.append({'id':case['id'],**observed,'requests':list(requests)})
        print(json.dumps({'kind':'rename_behavior_observation','fixture_ready':True,'cases':rows}),flush=True)
finally:
    server.shutdown()
    server.server_close()
