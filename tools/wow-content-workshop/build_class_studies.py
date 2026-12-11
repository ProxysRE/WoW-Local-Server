import argparse
from pathlib import Path
from wow_workshop.studies import build
p=argparse.ArgumentParser(description='Build original Blademaster concept effects and proxy motion boards')
p.add_argument('--output',type=Path,required=True);p.add_argument('--blender',default='blender');p.add_argument('--no-render',action='store_true');p.add_argument('--codes',nargs='+')
a=p.parse_args();build(a.output,a.blender,not a.no_render,a.codes)
