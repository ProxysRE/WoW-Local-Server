"""Art-direction diagnostics. Numeric budgets never certify a visual style."""
from pathlib import Path
import json
from PIL import Image,ImageDraw,ImageStat,ImageOps
from .common import new_directory,save_json,digest
from .mesh import validate

PROFILE=Path(__file__).resolve().parents[1]/'styles/wrath335.json'


def profile():
    value=json.loads(PROFILE.read_text())
    if value.get('format')!='wow-workshop.art-profile/1':raise ValueError('Unknown art profile')
    return value


def mesh_review(mesh,category,textures=()):
    validate(mesh);p=profile()
    if category not in p['categories']:raise ValueError('Unknown art category')
    budget=p['categories'][category];warnings=[]
    metrics=dict(triangles=len(mesh['faces']),materials=len(mesh['materials']))
    for key in metrics:
        if metrics[key]>budget[key]:warnings.append(key+' exceeds project budget')
    if category=='effect' and mesh['animation']['duration_ms']>budget['one_shot_ms']:
        warnings.append('Effect duration exceeds project one-shot budget; review intended lifetime')
    texture_metrics=[]
    if len(textures)>16:raise ValueError('Too many textures for prototype review')
    for path in textures:
        with Image.open(path) as image:
            w,h=image.size
        texture_metrics.append(dict(label=Path(path).name,source_sha256=digest(path),width=w,height=h,rgba_bytes=w*h*4))
        if max(w,h)>budget['texture_edge']:warnings.append(Path(path).name+': texture exceeds project edge budget')
        if w&(w-1) or h&(h-1):warnings.append(Path(path).name+': export needs power-of-two dimensions')
    return dict(profile=p['id'],category=category,budgets=budget,metrics=metrics,textures=texture_metrics,warnings=warnings,
                budget_status='review_required' if warnings else 'within_project_budgets',
                style_verified=False,manual_review_required=p['manual_review'])


def icon_metrics(image):
    image=image.convert('RGBA');p=profile()['icon'];alpha=image.getchannel('A')
    visible=alpha.point(lambda x:255 if x>=32 else 0)
    fraction=sum(1 for x in alpha.get_flattened_data() if x>=32)/(image.width*image.height)
    std=ImageStat.Stat(ImageOps.grayscale(image),mask=visible).stddev[0] if visible.getbbox() else 0
    warnings=[]
    if fraction<p['minimum_visible_fraction']:warnings.append('Little or no visible content')
    if p['minimum_visible_fraction']<=fraction<p['minimum_subject_coverage_hint']:
        warnings.append('Transparent artwork occupies little of the icon; review composition')
    if std<p['low_luma_stddev_warning']:warnings.append('Low value separation; inspect readability at 32 and 64 pixels')
    return dict(size=list(image.size),visible_fraction=round(fraction,4),luma_stddev=round(std,3),warnings=warnings)


def icon_sheet(images,output):
    # Technical comparison layout only; neither recolors nor "stylizes" source artwork.
    if not 1<=len(images)<=8:raise ValueError('Supply one to eight images')
    sources=[]
    for source in images:
        with Image.open(source) as image:
            image=ImageOps.exif_transpose(image).convert('RGBA')
            if image.width!=image.height:raise ValueError('Comparison expects square icons')
            sources.append((Path(source),image.copy()))
    width=816;row_height=174
    canvas=Image.new('RGB',(width,48+row_height*len(sources)),(27,29,32));draw=ImageDraw.Draw(canvas)
    draw.text((12,10),'Each background: native 32px | native 64px | enlarged 64px (nearest)',fill=(230,230,220))
    report=[]
    for row,(path,image) in enumerate(sources):
        y=48+row*row_height;draw.text((12,y),str(row+1)+'. '+path.name[:60],fill=(220,215,200))
        thumb=image.resize((64,64),Image.Resampling.LANCZOS)
        for col,background in enumerate([(38,39,43),(90,72,48),(70,91,57)]):
            x=12+col*268
            draw.rectangle((x,y+20,x+256,y+163),fill=background)
            small=image.resize((32,32),Image.Resampling.LANCZOS)
            canvas.paste(small,(x+8,y+50),small)
            canvas.paste(thumb,(x+53,y+35),thumb)
            zoom=thumb.resize((128,128),Image.Resampling.NEAREST)
            canvas.paste(zoom,(x+121,y+28),zoom)
        report.append(dict(label=path.name,source_sha256=digest(path),native64=icon_metrics(thumb),native32=icon_metrics(image.resize((32,32),Image.Resampling.LANCZOS))))
    output=new_directory(output);canvas.save(output/'comparison.png')
    result=dict(profile='wrath335',style_verified=False,game_verified=False,artwork_modified=False,
                note='Readability diagnostics only; human comparison with original assets is required',entries=report)
    save_json(output/'review.json',result)
    return result
