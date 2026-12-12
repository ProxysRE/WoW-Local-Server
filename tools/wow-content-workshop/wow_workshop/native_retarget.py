"""Original two-hand retarget math for the reviewed human-female study only."""
import math
import numpy as np
from .class_drafts import interpolate

CHAINS=((20,34,41,109),(19,33,39,110))

def unit(v):
    v=np.asarray(v,dtype=float);n=np.linalg.norm(v)
    if v.shape!=(3,) or not np.isfinite(v).all() or n<1e-8:raise ValueError('Invalid retarget direction')
    return v/n


def align(a,b):
    a,b=unit(a),unit(b);c=float(np.clip(a@b,-1,1));axis=np.cross(a,b)
    if c>.99999999:return np.eye(3)
    if c<-.99999999:axis=unit(np.cross(a,[1,0,0] if abs(a[0])<.9 else [0,1,0]));return 2*np.outer(axis,axis)-np.eye(3)
    k=np.array([[0,-axis[2],axis[1]],[axis[2],0,-axis[0]],[-axis[1],axis[0],0]])
    return np.eye(3)+k+k@k/(1+c)


def point(matrix,v):return np.asarray(matrix)[:3,:3]@v+np.asarray(matrix)[:3,3]


def solve_elbow(shoulder,elbow,wrist,target,pole_hint=None):
    a=np.linalg.norm(elbow-shoulder);b=np.linalg.norm(wrist-elbow);delta=target-shoulder;distance=np.linalg.norm(delta)
    if distance>a+b-1e-6 or distance<abs(a-b)+1e-6:raise ValueError('Authored wrist outside native arm reach: '+str((distance,a+b)))
    line=unit(delta);pole=np.array(pole_hint,dtype=float) if pole_hint is not None else elbow-shoulder;pole-=line*(pole@line)
    if np.linalg.norm(pole)<1e-6:pole=np.cross(line,[0,0,1])
    pole=unit(pole);along=(a*a-b*b+distance*distance)/(2*distance)
    return shoulder+line*along+pole*math.sqrt(max(0,a*a-along*along))


def descendants(parents,index):
    result={index}
    for _ in parents:
        before=len(result);result.update(i for i,p in enumerate(parents) if p in result)
        if len(result)==before:return result
    raise ValueError('Cyclic bone graph')


def retarget(base,parents,pivots,attachment,grip,axis,separation=.13,elbow_poles=None,hand_rotations=None):
    base=np.array(base,dtype=float);m=base.copy();pivots=np.asarray(pivots);axis=unit(axis);right=CHAINS[0];left=CHAINS[1]
    # The reviewed own blade is along local +Z, aligned with the native hand's +X.
    old_axis=unit(base[right[3],:3,0]);delta=align(old_axis,axis)
    grip=np.asarray(grip,dtype=float);metrics={}
    for number,(upper,lower,hand,attach) in enumerate(CHAINS):
        hand_rotation=np.asarray(hand_rotations[number]) if hand_rotations is not None else delta@base[hand,:3,:3]
        native_attach=np.asarray(attachment['position'] if number==0 else pivots[attach])
        target=grip if number==0 else grip-axis*separation
        wrist_target=target-hand_rotation@(native_attach-pivots[hand])
        shoulder=point(m[upper],pivots[upper]);elbow=point(m[lower],pivots[lower]);wrist=point(m[hand],pivots[hand]);new_elbow=solve_elbow(shoulder,elbow,wrist,wrist_target,elbow_poles[number] if elbow_poles else None)
        for bone,pivot,from_v,to_v in [(upper,shoulder,elbow-shoulder,new_elbow-shoulder),(lower,new_elbow,None,None)]:
            if bone==lower:
                current_wrist=point(m[hand],pivots[hand]);from_v=current_wrist-new_elbow;to_v=wrist_target-new_elbow
            rot=align(from_v,to_v);transform=np.eye(4);transform[:3,:3]=rot;transform[:3,3]=pivot-rot@pivot
            for child in descendants(parents,bone):m[child]=transform@m[child]
        desired=np.eye(4);desired[:3,:3]=hand_rotation;desired[:3,3]=wrist_target-hand_rotation@pivots[hand]
        change=desired@np.linalg.inv(m[hand])
        for child in descendants(parents,hand):m[child]=change@m[child]
        error=np.linalg.norm(point(m[attach],native_attach)-target);metrics['right' if number==0 else 'left']=float(error)
    return m,metrics


def authored_targets(study,base,attachment,t):
    start=120;end=start+study['motion']['duration_ms'];ready=np.asarray(base)
    grip0=point(ready[attachment['bone']],attachment['position']);axis0=unit(ready[attachment['bone'],:3,0])
    local=max(0,min(study['motion']['duration_ms'],t-start));pose=interpolate(study['motion']['poses'],local)
    grip=np.array([pose['grip'][1]*.8,-pose['grip'][0],pose['grip'][2]+.10]);axis=unit([pose['direction'][1],-pose['direction'][0],pose['direction'][2]])
    angle=math.radians(pose.get('yaw',0));rot=np.array([[math.cos(angle),-math.sin(angle),0],[math.sin(angle),math.cos(angle),0],[0,0,1]]);grip=rot@grip;axis=rot@axis
    u=min(1,max(0,t/start),max(0,(end+120-t)/120));weight=u*u*(3-2*u)
    return grip0*(1-weight)+grip*weight,unit(axis0*(1-weight)+axis*weight),weight


def skin(positions,bones,weights,matrices):
    positions=np.asarray(positions);bones=np.asarray(bones);weights=np.asarray(weights,dtype=float);weights/=weights.sum(axis=1,keepdims=True)
    result=np.zeros_like(positions,dtype=float)
    for influence in range(4):
        selected=matrices[bones[:,influence]];result+=(np.einsum('nij,nj->ni',selected[:,:3,:3],positions)+selected[:,:3,3])*weights[:,influence,None]
    if not np.isfinite(result).all():raise ValueError('Non-finite retarget output')
    return result


def torso_pose(study,base,parents,pivots,t):
    """Rotate only the reviewed upper-spine subtree; retain original leg support."""
    m=np.asarray(base,dtype=float).copy();local=max(0,min(430,t-120));pose=interpolate(study['motion']['poses'],local)
    u=min(1,max(0,t/120),max(0,(670-t)/120));weight=u*u*(3-2*u)
    pitch_keys=[(0,0),(90,-5),(210,7),(430,0)]
    pitch=0
    for (ta,a),(tb,b) in zip(pitch_keys,pitch_keys[1:]):
        if ta<=local<=tb:pitch=a+(b-a)*(local-ta)/(tb-ta);break
    yaw=math.radians(pose.get('yaw',0)*weight);pitch=math.radians(pitch*weight)
    rz=np.array([[math.cos(yaw),-math.sin(yaw),0],[math.sin(yaw),math.cos(yaw),0],[0,0,1]])
    ry=np.array([[math.cos(pitch),0,math.sin(pitch)],[0,1,0],[-math.sin(pitch),0,math.cos(pitch)]])
    r=rz@ry;pivot=point(m[4],np.asarray(pivots[4]));change=np.eye(4);change[:3,:3]=r;change[:3,3]=pivot-r@pivot
    affected=descendants(parents,4)
    if affected.intersection({21,23,35,36}):raise ValueError('Upper-spine selection would move native feet')
    for i in affected:m[i]=change@m[i]
    return m,dict(yaw_degrees=math.degrees(yaw),pitch_degrees=math.degrees(pitch))
