"""Fetch only the pinned source dependency. Install requirements.txt separately."""
from pathlib import Path
import subprocess
from wow_workshop.m2 import PIN
root=Path(__file__).resolve().parent/'.deps/pywowlib'
if root.exists():raise SystemExit('Dependency destination exists; inspect it rather than overwriting')
root.parent.mkdir(exist_ok=True)
subprocess.run(['git','clone','--no-checkout','https://github.com/wowdev/pywowlib.git',str(root)],check=True)
subprocess.run(['git','-C',str(root),'checkout','--detach',PIN],check=True)
print('Pinned pywowlib ready; no client files accessed')
