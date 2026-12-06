"""Actual negative isolation probes, with no external public network requests."""
import json
import os
import socket
import sys
import urllib.request
sys.path.insert(0, "/harness")
from restrict import restrict
restrict(512, 5)
job = json.load(open('/job.json'))
results = {}
def blocked(name, operation):
    try:
        operation()
    except OSError:
        results[name] = True
    else:
        results[name] = False
blocked("source_write_denied", lambda: open("/source/forbidden-write", "w"))
blocked("host_workspace_hidden", lambda: open(job['host_canary'], "r"))
blocked("fork_denied", os.fork)
blocked("external_network_denied", lambda: socket.create_connection(("192.0.2.1", 9), timeout=0.3))
results["clean_environment"] = "PHASE2_SECRET_SENTINEL" not in os.environ
results["read_only_root"] = not os.access("/usr", os.W_OK)
results["private_pid_namespace"] = os.readlink('/proc/self/ns/pid') != job['host_pid_namespace']
results["private_network_namespace"] = os.readlink('/proc/self/ns/net') != job['host_net_namespace']
with urllib.request.urlopen(os.environ['API_BASE_URL'] + '/health', timeout=1) as response:
    results['loopback_fixture_reachable'] = response.read() == b'ready'
print(json.dumps({"kind": "isolation_probe", "checks": results}), flush=True)
raise SystemExit(0 if all(results.values()) else 1)
