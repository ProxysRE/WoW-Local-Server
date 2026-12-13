"""Budget and path guards for additional Blender review cameras."""
import math,re

def validate_views(views):
    if not isinstance(views,list) or not 1<=len(views)<=4:raise ValueError('Expected one to four review views')
    seen=set()
    for view in views:
        name=view['name']
        if not re.fullmatch('[a-z][a-z0-9_-]{0,31}',name) or name in seen:raise ValueError('Unsafe or duplicate view name')
        seen.add(name)
        for field in ['position','target']:
            if len(view[field])!=3 or not all(math.isfinite(x) for x in view[field]):raise ValueError('Invalid camera vector')
        if sum((a-b)**2 for a,b in zip(view['position'],view['target']))<.01:raise ValueError('Camera equals target')
        if not 3<=view['scale']<=12:raise ValueError('Invalid review framing scale')
    return views
