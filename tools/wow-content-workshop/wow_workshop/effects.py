"""Original parametric arc meshes and feathered textures, without game assets."""
import math
from PIL import Image
from .common import game_path


def texture(spec):
    if spec.get('kind')!='arc-feather':raise ValueError('Unknown procedural texture')
    w,h=spec['size'];color=spec['rgba'];feather=spec.get('feather',1.5)
    if any(type(n)!=int or not 4<=n<=512 or n&(n-1) for n in (w,h)):raise ValueError('Texture dimensions outside project budget')
    if len(color)!=4 or any(not math.isfinite(c) or not 0<=c<=1 for c in color):raise ValueError('Invalid texture color')
    if not math.isfinite(feather) or not .5<=feather<=4:raise ValueError('Invalid edge feather')
    result=Image.new('RGBA',(w,h))
    def smooth(x):
        x=max(0,min(1,x));return x*x*(3-2*x)
    for y in range(h):
        v=y/(h-1);edge=math.sin(math.pi*v)**feather
        for x in range(w):
            u=x/(w-1);along=smooth(u/.18)*smooth((1-u)/.12)*(.35+.65*u)
            core=.2*math.sin(math.pi*v)**6
            rgb=[round((c*(1-core)+core)*255) for c in color[:3]]
            result.putpixel((x,y),tuple(rgb+[round(color[3]*edge*along*255)]))
    return result


def compile_recipe(recipe):
    if not isinstance(recipe,dict) or recipe.get('format')!='wow-workshop.effect-recipe/1':raise ValueError('Unknown effect recipe')
    required={'name','game_path','radius','width','angles_degrees','segments','rgba','duration_ms','opacity'}
    if not required<=recipe.keys():raise ValueError('Incomplete effect recipe')
    if type(recipe['duration_ms'])!=int or not 1<=recipe['duration_ms']<=5000:raise ValueError('Effect duration must be 1..5000ms')
    path=game_path(recipe['game_path'])
    if not path.startswith('Spells/Workshop/') or not path.endswith('.m2'):raise ValueError('Use a new workshop spell model path')
    radius,width=recipe['radius'],recipe['width'];start,end=recipe['angles_degrees'];segments=recipe['segments']
    if (not all(math.isfinite(x) for x in (radius,width,start,end)) or not .1<=radius<=5 or not .01<=width<=radius
            or not 5<=end-start<=300 or type(segments)!=int or not 4<=segments<=96):raise ValueError('Invalid arc geometry')
    spec=dict(kind='arc-feather',size=recipe.get('texture_size',[256,64]),rgba=recipe['rgba'],feather=recipe.get('feather',1.5))
    texture(spec) # validate before emitting a source mesh
    vertices=[];uv=[];faces=[]
    for i in range(segments+1):
        angle=math.radians(start+(end-start)*i/segments)
        for side,r in enumerate((radius-width/2,radius+width/2)):
            vertices.append([math.cos(angle)*r,math.sin(angle)*r,0]);uv.append([i/segments,side])
    for i in range(segments):
        a=i*2
        for tri in ([a,a+1,a+3],[a,a+3,a+2]):faces.append(dict(v=tri,material=0))
    mesh=dict(format='wow-workshop.mesh/1',name=recipe['name'],game_path=path,
              vertices=vertices,uv=uv,faces=faces,texture=spec,
              materials=[dict(name='feathered-light',rgba=[1,1,1,1],additive=True)],
              animation=dict(id=0,duration_ms=recipe['duration_ms'],opacity=recipe['opacity']))
    from .mesh import validate
    return validate(mesh)
