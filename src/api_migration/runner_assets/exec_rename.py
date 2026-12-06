"""Fixed library entry point; evaluated source runs only after restrictions."""
import json
import runpy
import sys
sys.path.insert(0,'/harness')
from restrict import restrict
restrict(int(sys.argv[1]),int(sys.argv[2]))
sys.path[:0] = ['/prepared','/source/src']
request = json.load(sys.stdin)
module = runpy.run_path('/source/src/client.py',run_name='migration_consumer')
print(json.dumps(module['create_invoice'](request['customer'],request['amount'])),flush=True)
