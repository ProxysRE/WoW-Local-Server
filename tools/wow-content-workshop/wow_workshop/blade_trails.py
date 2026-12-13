"""Short blade histories on saved weapon transforms; no gameplay or M2 export."""
import math

def smooth(x):
    x=max(0,min(1,x));return x*x*(3-2*x)

def envelope(time,start,end,fade=30):
    if not all(math.isfinite(x) for x in [time,start,end,fade]) or end<=start or fade<=0:
        raise ValueError('Invalid effect window')
    return smooth((time-start)/fade)*smooth((end-time)/fade)

def history_times(time,start,lifetime=55,samples=12):
    if not all(math.isfinite(x) for x in [time,start,lifetime]) or lifetime<=0 or type(samples)!=int or not 2<=samples<=64:
        raise ValueError('Invalid history budget')
    return [max(start,time-lifetime+lifetime*i/(samples-1)) for i in range(samples)]

def strip(sample,times,kind):
    """sample(time, local_xyz) evaluates the saved weapon including its scale."""
    if kind not in ['tip','edge']:raise ValueError('Unknown blade path style')
    local=[[-.055,0,2.20],[.055,0,2.20]] if kind=='tip' else [[0,0,1.50],[0,0,2.20]]
    return [list(sample(t,p)) for t in times for p in local]

def topology(samples):
    if type(samples)!=int or not 2<=samples<=64:raise ValueError('Invalid strip samples')
    return [[2*i,2*i+1,2*i+3,2*i+2] for i in range(samples-1)]


def effect_windows(entry):
    windows=entry.get('windows',[entry['window']] if 'window' in entry else [])
    if not windows:raise ValueError('Missing effect windows')
    previous=-math.inf
    for window in windows:
        if len(window)!=2:raise ValueError('Invalid effect window pair')
        start,end=window;envelope(start,start,end)
        if start<0 or start<previous:raise ValueError('Effect windows overlap or are unordered')
        previous=end
    return [list(w) for w in windows]


def trail_phase(entry,time):
    """Independent attack windows reset their history rather than joining two hits."""
    windows=effect_windows(entry);selected=windows[0]
    for window in windows:
        if time>=window[0]:selected=window
    return selected[0],envelope(time,*selected)
