"""Verify the extracted Windows package without a browser or remote API call."""
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import json
import engine

def main():
    assert sys.platform=="win32"
    original=engine.sample_input()
    finding=next(f for f in engine.analyze(original)["findings"] if f["repair_supported"])
    patch=engine.build_candidate(original,finding["id"])
    assert 'customer_id' in patch["diff"]
    print("Windows Python",sys.version,flush=True)
    with tempfile.TemporaryDirectory() as state:
        child=subprocess.Popen([sys.executable,"server.py","--state-dir",state,"--port","0"],stdout=subprocess.PIPE,text=True)
        try:
            url=child.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            fetch=urllib.request.build_opener(urllib.request.ProxyHandler({})).open
            for path in ["/","/city.js","/city.css","/agent/index.html","/agent/catalog.js"]:
                assert fetch(url+path,timeout=6).read()
            token=json.load(fetch(url+"/api/status",timeout=6))["csrf_token"]
            req=urllib.request.Request(url+"/api/explorer",json.dumps({"files":original["files"]}).encode(),
                        {"Content-Type":"application/json","X-CSRF-Token":token})
            assert "client.py" in fetch(req,timeout=6).read().decode()
            print("PASS: Windows server, assets, candidate and explorer graph")
        finally:
            child.terminate()
            child.wait(timeout=10)
if __name__=="__main__":
    main()
