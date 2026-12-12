"""Reviewed skeletal edits for Blender studies; no client or gameplay writes."""
import math
import numpy as np
from scipy.spatial.transform import Rotation
from .native_retarget import point,align,descendants,solve_elbow
from .native_reuse import smooth


def turn_pose(matrices,parents,pivots,spec,time):
    start,end=spec['start'],spec['end'];degrees=spec['degrees']
    if not start<end or not math.isfinite(degrees) or abs(degrees)>720:
        raise ValueError('Invalid review turn')
    angle=math.radians(degrees)*smooth((time-start)/(end-start))
    rotation=Rotation.from_rotvec([0,0,angle]).as_matrix()
    change=np.eye(4);change[:3,:3]=rotation
    return np.einsum('ij,njk->nik',change,np.asarray(matrices))


def lower_sweep(matrices,parents,pivots,spec):
    """Lower an ankle with two-bone IK, preserving its opposite support chain."""
    m=np.asarray(matrices,dtype=float).copy();pivots=np.asarray(pivots)
    upper,lower,ankle,toe=spec['chain'];cap=float(spec['max_ankle_z']);ratio=spec.get('extension_ratio',.98)
    if parents[lower]!=upper or parents[ankle]!=lower or parents[toe]!=ankle:
        raise ValueError('Unreviewed leg hierarchy')
    if not .90<=ratio<1 or not 0<cap<1:raise ValueError('Invalid sweep limit')
    hip,knee,foot,tip=[point(m[i],pivots[i]) for i in [upper,lower,ankle,toe]]
    if foot[2]<=cap:return m
    a=np.linalg.norm(knee-hip);b=np.linalg.norm(foot-knee);target=foot.copy();target[2]=cap
    vertical=target[2]-hip[2];reach=(a+b)*ratio
    if abs(vertical)>=reach:raise ValueError('Low sweep cannot reach without moving hip')
    delta=target[:2]-hip[:2];length=np.linalg.norm(delta);limit=math.sqrt(reach*reach-vertical*vertical)
    if length>limit:target[:2]=hip[:2]+delta*(limit/length)
    new_knee=solve_elbow(hip,knee,foot,target)
    for joint,pivot,from_v,to_v in [(upper,hip,knee-hip,new_knee-hip),(lower,new_knee,None,None)]:
        if joint==lower:from_v=point(m[ankle],pivots[ankle])-new_knee;to_v=target-new_knee
        rot=align(from_v,to_v);change=np.eye(4);change[:3,:3]=rot;change[:3,3]=pivot-rot@pivot
        for child in descendants(parents,joint):m[child]=change@m[child]
    # Preserve the source foot yaw, gradually flattening it as the high kick is lowered.
    old_vector=tip-foot;desired=old_vector.copy();desired[2]=0
    if np.linalg.norm(desired)<1e-8:raise ValueError('Foot direction has no horizontal projection')
    current=point(m[toe],pivots[toe])-target
    rot=align(current,desired);weight=smooth((foot[2]-cap)/.25)
    rot=Rotation.from_rotvec(Rotation.from_matrix(rot).as_rotvec()*weight).as_matrix()
    change=np.eye(4);change[:3,:3]=rot;change[:3,3]=target-rot@target
    for child in descendants(parents,ankle):m[child]=change@m[child]
    return m
