"""Reuse native skeletal poses, preserving pivot semantics during transitions."""
import numpy as np
from scipy.spatial.transform import Rotation


def smooth(value):
    value=float(np.clip(value,0,1));return value*value*(3-2*value)


def blend_pose(a,b,weight,parents,pivots):
    if not 0<=weight<=1:raise ValueError('Pose weight outside 0..1')
    a=np.asarray(a,dtype=float);b=np.asarray(b,dtype=float);pivots=np.asarray(pivots)
    if not np.isfinite(a).all() or not np.isfinite(b).all():raise ValueError('Non-finite pose')
    if weight==0:return a.copy()
    if weight==1:return b.copy()
    local=[]
    for matrices in [a,b]:
        rows=np.array([np.linalg.solve(matrices[p],matrices[i]) if p>=0 else matrices[i] for i,p in enumerate(parents)])
        scale=np.linalg.norm(rows[:,:3,:3],axis=1);valid=(scale>1e-8).all(axis=1);rot=np.array([np.eye(3) for _ in parents]);rot[valid]=rows[valid,:3,:3]/scale[valid,None,:]
        if np.any(np.linalg.det(rot)<0):raise ValueError('Reflected native bone is unsupported')
        translation=rows[:,:3,3]-pivots+np.einsum('nij,nj->ni',rows[:,:3,:3],pivots)
        local.append((Rotation.from_matrix(rot),scale,translation))
    (ra,sa,ta),(rb,sb,tb)=local
    rotation=(ra*Rotation.from_rotvec((ra.inv()*rb).as_rotvec()*weight)).as_matrix()
    scale=(1-weight)*sa+weight*sb;translation=(1-weight)*ta+weight*tb
    rows=np.repeat(np.eye(4)[None],len(parents),axis=0);rows[:,:3,:3]=rotation*scale[:,None,:];rows[:,:3,3]=pivots+translation-np.einsum('nij,nj->ni',rows[:,:3,:3],pivots)
    result=[None]*len(parents);visiting=set()
    def build(i):
        if result[i] is not None:return result[i]
        if i in visiting:raise ValueError('Cyclic native hierarchy')
        visiting.add(i);p=parents[i];result[i]=build(p)@rows[i] if p>=0 else rows[i];visiting.remove(i);return result[i]
    return np.array([build(i) for i in range(len(parents))])


def timeline(entry,time):
    segments=entry['segments'];start=segments[0]['start'];end=segments[-1]['end'];fade=entry['transition_ms']
    weight=smooth(time/start) if time<start else smooth((end+fade-time)/fade) if time>end else 1
    for i,segment in enumerate(segments):
        if time<=segment['end']:
            if i and time<segment['start']:
                previous=segments[i-1];return previous,1,segment,0,smooth((time-previous['end'])/(segment['start']-previous['end'])),weight
            fraction=float(np.clip((time-segment['start'])/(segment['end']-segment['start']),0,1));return segment,fraction,None,None,0,weight
    return segments[-1],1,None,None,0,weight


def check_animation_names(manifest,labels):
    for entry in manifest['entries']:
        for segment in entry['segments']:
            if segment.get('animation_name') and labels.get(segment['animation_id'])!=segment['animation_name']:
                raise ValueError('Animation ID/name mismatch: '+entry['code'])


def phase_indices(times,entry):
    indices={round(i*(len(times)-1)/5) for i in range(6)}
    cues=[]
    if entry.get('projectile'):cues.append((entry['projectile']['release_ms']+entry['projectile']['end_ms'])/2)
    if entry.get('root_leap'):cues.append((entry['root_leap']['start']+entry['root_leap']['end'])/2)
    if entry.get('side_step'):cues.append((entry['segments'][0]['start']+entry['segments'][-1]['end'])/2)
    indices.update(min(range(len(times)),key=lambda i:abs(times[i]-t)) for t in cues)
    return sorted(indices)


def review_offset(entry,time,variant):
    if variant!='adapted':return [0,0,0]
    if entry.get('root_move'):
        move=entry['root_move'];u=max(0,min(1,(time-move['start'])/(move['end']-move['start'])))
        return [v*u for v in move['vector']]
    if entry.get('root_leap'):
        move=entry['root_leap'];u=max(0,min(1,(time-move['start'])/(move['end']-move['start'])))
        return [move['distance']*u,0,4*move['height']*u*(1-u)]
    if entry.get('side_step'):
        first,last=entry['segments'][0]['start'],entry['segments'][-1]['end'];u=max(0,min(1,(time-first)/(last-first)))
        return [0,entry['side_step']*__import__('math').sin(__import__('math').pi*u)**2,0]
    return [0,0,0]


def image_alpha(spec,time):
    start,end=spec['appear'];fade_start,fade_end=spec['fade']
    if not start<end<=fade_start<fade_end:raise ValueError('Invalid image appearance/fade window')
    return smooth((time-start)/(end-start))*(1-smooth((time-fade_start)/(fade_end-fade_start)))
