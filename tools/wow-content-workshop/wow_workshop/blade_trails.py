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
