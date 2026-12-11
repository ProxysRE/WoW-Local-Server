"""Register original workshop samples in matching private DBC; no installation."""
import argparse
from pathlib import Path
from wow_workshop.registration import build
p=argparse.ArgumentParser(description=__doc__)
for name in ['client-dbc','native-dbc','assets','output']:p.add_argument('--'+name,type=Path,required=True)
a=p.parse_args();r=build(a.client_dbc,a.native_dbc,a.assets,a.output)
print('Appended seven isolated DBC records; existing records preserved; game test pending')
