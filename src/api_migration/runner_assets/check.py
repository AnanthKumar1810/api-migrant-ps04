"""Trusted namespace harness. Behavioral expectations are evaluated by the controller."""
import http.server
import json
import os
import socket
import selectors
import time
import subprocess
import sys
import threading
import urllib.parse

job = json.load(open("/job.json"))
available = sorted(os.sched_getaffinity(0))
os.sched_setaffinity(0, available[:job["cpu_limit"]])


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        if self.path != "/health":
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ready")
    def do_POST(self):
        if self.path != "/invoices":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length > 8192:
            self.send_error(413)
            return
        data = json.loads(self.rfile.read(length))
        key = "customer_name" if job["api_version"] == "old" else "buyer_name"
        if data.get("amount", 0) < 0:
            status, value = 422, {"error": "invalid_amount"}
        elif key not in data:
            status, value = 422, {"error": "missing_" + key}
        else:
            invoice_id = "inv_" + data[key].lower().replace(" ", "_")
            value = {"id": invoice_id, "status": "created"} if job["api_version"] == "old" else {"data": {"id": invoice_id}, "status": "created"}
            status = 201
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())


server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
server.timeout = 1
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
base_url = f"http://127.0.0.1:{server.server_port}"
environment = {"API_BASE_URL": base_url, "HOME": "/tmp", "LANG": "C.UTF-8"}
rows = []


def collect(argv, input_bytes=None):
    process = subprocess.Popen(argv, env=environment, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ, "stdout")
    selector.register(process.stderr, selectors.EVENT_READ, "stderr")
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    start = time.monotonic()
    try:
        if input_bytes:
            process.stdin.write(input_bytes)
        process.stdin.close()
        while selector.get_map():
            if time.monotonic() - start > job['timeout_seconds']:
                raise TimeoutError('consumer timeout')
            for key, _ in selector.select(0.05):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                else:
                    buffers[key.data].extend(chunk)
                if sum(map(len, buffers.values())) > job['max_log_bytes']:
                    raise RuntimeError('consumer output limit')
        return {"returncode": process.wait(timeout=1),
                "stdout": buffers['stdout'].decode('utf-8', 'replace'),
                "stderr": buffers['stderr'].decode('utf-8', 'replace')}
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        selector.close()
        process.stdout.close()
        process.stderr.close()


try:
    if job["mode"] == "probe":
        # Run the probe under the same irreversible restrictions as source code.
        argv = [sys.executable, "-I", "-B", "-S", "/harness/probe.py"]
        observation = collect(argv)
        print(observation['stdout'], end='', flush=True)
        raise SystemExit(observation['returncode'])
    if job["check_kind"] == "project_tests":
        argv = [sys.executable, "-I", "-B", "-S", "/harness/run_tests.py"]
        observation = collect(argv)
        print(json.dumps({"kind": "project_observation", "fixture_ready": True,
                          **observation}), flush=True)
    else:
        for case in job["cases"]:
            argv = [sys.executable, "-I", "-B", "-S", "/harness/exec_source.py",
                    str(job["memory_mib"]), str(job["cpu_seconds"])]
            observation = collect(argv, json.dumps(case['input']).encode())
            rows.append({"id": case["id"], **observation})
        print(json.dumps({"kind": "behavior_observation", "fixture_ready": True,
                          "cases": rows}), flush=True)
finally:
    server.shutdown()
    server.server_close()
