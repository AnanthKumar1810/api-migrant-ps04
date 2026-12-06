"""Execute the fixed consumer entry point under irreversible process restrictions."""
import json
import runpy
import sys
sys.path.insert(0, "/harness")
from restrict import restrict
restrict(int(sys.argv[1]), int(sys.argv[2]))
sys.path[:0] = ["/prepared", "/source/src"]
sys.argv = ["/source/src/integrations/invoices/client.py"]
runpy.run_path(sys.argv[0], run_name="__main__")
