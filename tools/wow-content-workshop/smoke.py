"""Build original technical samples and a verified content MPQ, never install it."""
import argparse
from pathlib import Path
import shutil
from PIL import Image
from wow_workshop import mesh,m2,blp
from wow_workshop.common import new_directory,save_json
from wow_workshop.mpq import package
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--stormlib',type=Path,required=True)
parser.add_argument('--blender')
args=parser.parse_args();out=new_directory(args.output)
reports={}
for name in ['blade','arc']:
    source=getattr(mesh,name)();reports[name]=m2.export(source,out/name)
    if args.blender:
        from wow_workshop.preview import render
        reports[name+'_preview']=render(out/name/'assets'/source['game_path'],out/(name+'-preview'),args.blender)
import json
from wow_workshop.effects import compile_recipe
recipe=json.loads((Path(__file__).resolve().parent/'recipes/slash.json').read_text())
reports['feathered-slash']=m2.export(compile_recipe(recipe),out/'feathered-slash')
if args.blender:
    from wow_workshop.preview import render
    reports['feathered-preview']=render(out/'feathered-slash/assets'/recipe['game_path'],out/'feathered-preview',args.blender,animate=True)
# The render-derived icon is a technical example, not final class artwork.
if args.blender:
    icon_source=out/'blade-preview/preview.png'
else:
    icon_source=out/'synthetic-icon-input.png'
    Image.new('RGBA',(64,64),(40,120,240,128)).save(icon_source)
reports['icon']=blp.make_icon(icon_source,out/'icon')
from wow_workshop.style import icon_sheet,mesh_review
reports['icon_review']=icon_sheet([out/'icon/preview.png',out/'icon/decoded.png'],out/'icon-review')
for name,category in [('blade','weapon'),('arc','effect')]:
    reports[name+'_style_review']=mesh_review(getattr(mesh,name)(),category,list((out/name/'assets').rglob('*.blp')))
    save_json(out/name/'style-review.json',reports[name+'_style_review'])
assets=out/'patch-assets';assets.mkdir()
for name in ['blade','arc','feathered-slash']:shutil.copytree(out/name/'assets',assets,dirs_exist_ok=True)
icon=assets/'Interface/Icons/Workshop/ww_blade.blp';icon.parent.mkdir(parents=True);shutil.copy2(out/'icon/icon.blp',icon)
reports['patch']=package(assets,out/'patch',args.stormlib)
save_json(out/'SMOKE-PROOF.json',dict(target_client=12340,reports=reports,game_verified=False,installation_performed=False))
print('Built and checked original M2/SKIN/BLP examples and ten-entry MPQ; not installed')
