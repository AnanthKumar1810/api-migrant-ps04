"""Use the checked-out CLI without manually setting PYTHONPATH."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from api_migration.cli import main
if __name__=='__main__':raise SystemExit(main())
