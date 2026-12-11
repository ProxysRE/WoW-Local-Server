"""Original Blademaster visual studies; no client/core gameplay mutations."""
import copy
import json
import math
import re
from pathlib import Path
from .effects import compile_recipe
from .mesh import validate

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'drafts/blademaster-v01/manifest.json'


def transform(point,rotation,offset,scale=1):
    x,y,z=[v*scale for v in point];a,b,c=[math.radians(v) for v in rotation]
    y,z=y*math.cos(a)-z*math.sin(a),y*math.sin(a)+z*math.cos(a)
    x,z=x*math.cos(b)+z*math.sin(b),-x*math.sin(b)+z*math.cos(b)
    x,y=x*math.cos(c)-y*math.sin(c),x*math.sin(c)+y*math.cos(c)
    return [x+offset[0],y+offset[1],z+offset[2]]


def compile_effect(spec):
    base=spec['effect'];layers=spec.get('layers',[{}])
    if not 1<=len(layers)<=6:raise ValueError('Draft layer budget exceeded')
    result=compile_recipe(base);result['vertices']=[];result['uv']=[];result['faces']=[]
    for layer in layers:
        recipe=copy.deepcopy(base);recipe.update(layer.get('shape',{}));mesh=compile_recipe(recipe)
        if mesh['texture']!=result['texture']:raise ValueError('Draft layers must share one texture')
        rotation=layer.get('rotation',[0,0,0]);offset=layer.get('offset',[0,0,0]);scale=layer.get('scale',1)
        if len(rotation)!=3 or len(offset)!=3 or any(not math.isfinite(x) or abs(x)>360 for x in rotation) or any(not math.isfinite(x) or abs(x)>5 for x in offset) or not .1<=scale<=3:
            raise ValueError('Invalid draft transform')
        start=len(result['vertices'])
        result['vertices'].extend(transform(p,rotation,offset,scale) for p in mesh['vertices']);result['uv'].extend(mesh['uv'])
        result['faces'].extend(dict(v=[start+i for i in f['v']],material=0) for f in mesh['faces'])
    return validate(result)


def catalog():
    entries=json.loads(MANIFEST.read_text())
    if entries.get('format')!='wow-workshop.class-studies/1':raise ValueError('Unknown draft catalog')
    codes=set()
    for entry in entries['studies']:
        if not re.fullmatch('[A-Z][A-Z0-9_]{1,15}',entry['code']):raise ValueError('Unsafe draft code')
        if entry['code'] in codes:raise ValueError('Duplicate study code')
        codes.add(entry['code']);compile_effect(entry)
        motion=entry['motion'];poses=motion['poses'];duration=motion['duration_ms']
        if not 300<=duration<=2000 or poses[0]['t']!=0 or poses[-1]['t']!=duration:raise ValueError('Invalid motion duration')
        previous=-1
        for pose in poses:
            if pose['t']<=previous:raise ValueError('Unordered key pose')
            previous=pose['t']
            for field in ['grip','direction']:
                if len(pose[field])!=3 or any(not math.isfinite(x) or abs(x)>5 for x in pose[field]):raise ValueError('Invalid motion vector')
            if sum(v*v for v in pose['direction'])<.01:raise ValueError('Empty blade direction')
        if [x-entry['storyboard_preroll_ms'] for x in entry['storyboard_contact_ms']]!=entry['server_event_ms']:raise ValueError('Storyboard events disagree with mechanics reference')
        if len(entry['storyboard_contact_ms'])!=len(entry['server_event_ms']):raise ValueError('Contact count changes mechanics')
        if any(not 0<=t<=duration for t in entry['storyboard_contact_ms']):raise ValueError('Contact outside storyboard')
        for image in entry.get('images',[]):
            if image['group'] not in ['active','passive','guard']:raise ValueError('Unknown image group')
            start=image['spawn_ms'];end=image.get('end_ms',duration)
            if not 0<=start<end<=duration or not 1<=image['fade_in_ms']<=end-start:raise ValueError('Invalid image appearance')
            if 'end_ms' in image and not 1<=image.get('fade_out_ms',0)<=end-start:raise ValueError('Invalid image dismissal')
        for track in [poses]+[image['poses'] for image in entry.get('images',[])]:
            if track[0]['t']!=0 or track[-1]['t']!=duration or any(a['t']>=b['t'] for a,b in zip(track,track[1:])):raise ValueError('Invalid image pose timeline')
            for pose in track:
                for field in ['grip','direction']:
                    if len(pose[field])!=3 or any(not math.isfinite(x) or abs(x)>5 for x in pose[field]):raise ValueError('Invalid image pose vector')
                if sum(x*x for x in pose['direction'])<.01:raise ValueError('Empty image blade direction')
                root=pose.get('root',[0,0,0])
                if len(root)!=3 or any(not math.isfinite(x) or abs(x)>10 for x in root):raise ValueError('Invalid root motion')
    return entries


def interpolate(poses,time):
    if time<=poses[0]['t']:return poses[0]
    for a,b in zip(poses,poses[1:]):
        if time<=b['t']:
            u=(time-a['t'])/(b['t']-a['t'])
            return dict(t=time,grip=[x+(y-x)*u for x,y in zip(a['grip'],b['grip'])],
                        direction=[x+(y-x)*u for x,y in zip(a['direction'],b['direction'])],
                        yaw=a.get('yaw',0)+(b.get('yaw',0)-a.get('yaw',0))*u,
                        root=[x+(y-x)*u for x,y in zip(a.get('root',[0,0,0]),b.get('root',[0,0,0]))])
    return poses[-1]


def image_visibility(image,time):
    start=image['spawn_ms'];end=image.get('end_ms')
    if time<start or (end is not None and time>=end):return 0
    alpha=min(1,(time-start)/image['fade_in_ms'])
    if end is not None:alpha=min(alpha,(end-time)/image['fade_out_ms'])
    return max(0,alpha)


def arm(shoulder,hand,side,upper=.40,lower=.38):
    """Two-link draft arm; a numeric report prevents invisible hand detachment."""
    sub=lambda a,b:[x-y for x,y in zip(a,b)]
    norm=lambda v:math.sqrt(sum(x*x for x in v))
    delta=sub(hand,shoulder);distance=norm(delta)
    if distance<.03 or distance>upper+lower:raise ValueError('Draft hand outside arm reach')
    direction=[x/distance for x in delta];pole=[side*.5,-.35,-.08]
    dot=sum(x*y for x,y in zip(pole,direction));pole=[x-dot*y for x,y in zip(pole,direction)];n=norm(pole);pole=[x/n for x in pole]
    a=(upper*upper-lower*lower+distance*distance)/(2*distance);h=math.sqrt(max(0,upper*upper-a*a))
    elbow=[s+d*a+p*h for s,d,p in zip(shoulder,direction,pole)]
    return elbow
