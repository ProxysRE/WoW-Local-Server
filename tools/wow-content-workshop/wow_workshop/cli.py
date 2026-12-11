import argparse
import json
from pathlib import Path
from . import __version__
from . import blp,mesh,m2
from .common import save_json,new_directory


def main():
    parser=argparse.ArgumentParser(description='WoW Content Workshop — client 12340, no installation performed')
    parser.add_argument('--version',action='version',version=__version__)
    commands=parser.add_subparsers(dest='command',required=True)
    doctor=commands.add_parser('doctor')
    sample=commands.add_parser('sample');sample.add_argument('kind',choices=['blade','arc']);sample.add_argument('--output',type=Path,required=True)
    export=commands.add_parser('export-model');export.add_argument('source',type=Path);export.add_argument('--output',type=Path,required=True)
    inspect=commands.add_parser('inspect-model');inspect.add_argument('source',type=Path)
    icon=commands.add_parser('icon');icon.add_argument('source',type=Path);icon.add_argument('--size',type=int,default=64);icon.add_argument('--output',type=Path,required=True)
    render=commands.add_parser('preview');render.add_argument('source',type=Path);render.add_argument('--output',type=Path,required=True);render.add_argument('--blender',default='blender');render.add_argument('--look',choices=['wrath335','neutral'],default='wrath335');render.add_argument('--animate',action='store_true');render.add_argument('--fps',type=int,default=20)
    pack=commands.add_parser('patch');pack.add_argument('assets',type=Path);pack.add_argument('--stormlib',type=Path,required=True);pack.add_argument('--output',type=Path,required=True)
    review=commands.add_parser('review-icons');review.add_argument('sources',nargs='+',type=Path);review.add_argument('--output',type=Path,required=True)
    audit=commands.add_parser('review-mesh');audit.add_argument('source',type=Path);audit.add_argument('--category',choices=['weapon','helmet','shoulder','prop','effect'],required=True);audit.add_argument('--output',type=Path,required=True);audit.add_argument('--textures',nargs='*',type=Path,default=[])
    effect=commands.add_parser('effect');effect.add_argument('recipe',type=Path);effect.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.command=='doctor':
            import shutil,platform,PIL
            result=dict(version=__version__,python=platform.python_version(),pillow=PIL.__version__,blender=shutil.which('blender'),m2_dependency_ready=False)
            try:m2.dependency();result['m2_dependency_ready']=True
            except (ValueError,ImportError) as error:result['m2_dependency_error']=str(error)
        elif args.command=='sample':
            source=getattr(mesh,args.kind)();mesh.validate(source);out=new_directory(args.output);save_json(out/'source.mesh.json',source)
            result=dict(source=str(out/'source.mesh.json'))
        elif args.command=='effect':
            from .effects import compile_recipe
            result=m2.export(compile_recipe(json.loads(args.recipe.read_text())),args.output)
        elif args.command=='export-model':result=m2.export(json.loads(args.source.read_text()),args.output)
        elif args.command=='inspect-model':_,result=m2.inspect_model(args.source)
        elif args.command=='icon':result=blp.make_icon(args.source,args.output,args.size)
        elif args.command=='preview':
            from .preview import render
            result=render(args.source,args.output,args.blender,args.look,args.animate,args.fps)
        elif args.command=='review-icons':
            from .style import icon_sheet
            result=icon_sheet(args.sources,args.output)
        elif args.command=='review-mesh':
            from .style import mesh_review
            result=mesh_review(json.loads(args.source.read_text()),args.category,args.textures)
            save_json(new_directory(args.output)/'review.json',result)
        elif args.command=='patch':
            from .mpq import package
            result=package(args.assets,args.output,args.stormlib)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,OSError,ImportError) as error:
        parser.exit(2,str(error)+'\n')
