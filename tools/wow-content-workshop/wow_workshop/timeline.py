"""Time samples in milliseconds, shared by Blender playback and reports."""
import math


def samples(duration_ms,fps,key_times=()):
    if type(duration_ms)!=int or not 1<=duration_ms<=5000 or type(fps)!=int or not 1<=fps<=30:
        raise ValueError('Preview animation must be 1..5000ms at 1..30fps')
    count=math.ceil(duration_ms*fps/1000)
    if len(key_times)>32 or any(type(t)!=int or not 0<=t<=duration_ms for t in key_times):raise ValueError('Too many or invalid preview phase keys')
    return sorted(set([round(i*duration_ms/count) for i in range(count+1)]+list(key_times)))


def opacity(keys,time_ms):
    if time_ms<=keys[0][0]:return keys[0][1]
    for (a,x),(b,y) in zip(keys,keys[1:]):
        if time_ms<=b:return x+(y-x)*(time_ms-a)/(b-a)
    return keys[-1][1]


def verify_rendered_curve(rows):
    """Check actual raster alpha against the model's linear opacity track."""
    peak=max((r['expected_opacity'] for r in rows),default=0)
    if peak<=0:raise ValueError('Opacity track is entirely invisible')
    anchor=max(rows,key=lambda r:r['expected_opacity'])
    if anchor['alpha_sum']<=0:raise ValueError('Rendered effect is invisible at its visible phase')
    for row in rows:
        measured=row['alpha_sum']/anchor['alpha_sum']
        expected=row['expected_opacity']/peak
        if abs(measured-expected)>.03:raise ValueError('Rendered opacity does not follow native linear keys')
    return True
