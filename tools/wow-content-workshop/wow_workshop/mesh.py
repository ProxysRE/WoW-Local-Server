"""Small original procedural samples; no game assets are embedded here."""
import math
from .common import game_path


def blade():
    vertices=[];faces=[]
    def solid(points,polygons,material):
        start=len(vertices);vertices.extend(points)
        for poly in polygons:
            for i in range(1,len(poly)-1):faces.append(dict(v=[start+poly[0],start+poly[i],start+poly[i+1]],material=material))
    def box(x,y,z,cx,cy,cz,material):
        solid([(cx+a*x/2,cy+b*y/2,cz+c*z/2) for a,b,c in
               [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]],
              [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],material)
    # Four-sided diamond blade, modeled around the grip attachment at the origin.
    solid([(-.15,0,.1),(0,-.045,.1),(.15,0,.1),(0,.045,.1),
           (-.105,0,1.65),(0,-.03,1.65),(.105,0,1.65),(0,.03,1.65),(0,0,1.98)],
          [(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,8),(5,6,8),(6,7,8),(7,4,8),(3,2,1,0)],0)
    box(.65,.12,.12,0,0,0,1);box(.10,.10,.46,0,0,-.28,2)
    box(.16,.14,.12,0,0,-.56,1)
    return dict(format='wow-workshop.mesh/1',name='WorkshopBlade',game_path='Item/ObjectComponents/Weapon/Workshop/ww_blade.m2',
                materials=[dict(name='steel',rgba=[.65,.78,.85,1]),dict(name='brass',rgba=[.60,.37,.11,1]),dict(name='grip',rgba=[.13,.08,.07,1])],
                vertices=[[x,y,z+.28] for x,y,z in vertices],faces=faces,animation=dict(id=0,duration_ms=1000,opacity=[[0,1],[1000,1]]))


def arc():
    vertices=[];faces=[];segments=32
    for i in range(segments+1):
        angle=math.radians(-70+140*i/segments)
        for radius in (1.1,1.3):vertices.append([math.cos(angle)*radius,math.sin(angle)*radius,0])
    for i in range(segments):
        a=i*2
        for tri in ([a,a+1,a+3],[a,a+3,a+2]):faces.append(dict(v=tri,material=0))
    return dict(format='wow-workshop.mesh/1',name='WorkshopArc',game_path='Spells/Workshop/ww_arc.m2',
                materials=[dict(name='light',rgba=[.4,.75,1,1],additive=True)],vertices=vertices,faces=faces,
                animation=dict(id=0,duration_ms=500,opacity=[[0,0],[50,1],[220,.7],[500,0]]))


def validate(mesh):
    if mesh.get('format')!='wow-workshop.mesh/1':raise ValueError('Unknown mesh format')
    path=game_path(mesh['game_path'])
    if not path.endswith('.m2'):raise ValueError('Expected .m2 game path')
    vertices=mesh['vertices'];faces=mesh['faces'];materials=mesh['materials']
    if not 3<=len(vertices)<=20000 or not 1<=len(faces)<=20000 or not 1<=len(materials)<=32:
        raise ValueError('Mesh outside prototype budgets')
    if any(len(v)!=3 or any(not math.isfinite(x) or abs(x)>1000 for x in v) for v in vertices):
        raise ValueError('Invalid vertex')
    for face in faces:
        indices=face['v']
        if len(indices)!=3 or len(set(indices))!=3 or any(type(i)!=int or not 0<=i<len(vertices) for i in indices):raise ValueError('Invalid triangle')
        if type(face['material'])!=int or not 0<=face['material']<len(materials):raise ValueError('Invalid material')
        a,b,c=[vertices[i] for i in indices]
        u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
        cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
        if sum(x*x for x in cross)<1e-16:raise ValueError('Degenerate triangle')
    for material in materials:
        if len(material['rgba'])!=4 or any(not math.isfinite(v) or not 0<=v<=1 for v in material['rgba']):raise ValueError('Invalid material color')
    if 'uv' in mesh:
        if len(mesh['uv'])!=len(vertices) or any(len(v)!=2 or any(not math.isfinite(x) or not 0<=x<=1 for x in v) for v in mesh['uv']):
            raise ValueError('Invalid native UV coordinates')
    if 'texture' in mesh:
        if 'uv' not in mesh or len(materials)!=1:raise ValueError('Procedural texture requires UVs and one material')
        from .effects import texture
        texture(mesh['texture'])
    animation=mesh['animation'];duration=animation['duration_ms'];keys=animation['opacity']
    if animation['id']!=0 or type(duration)!=int or not 1<=duration<=60000 or not keys or keys[0][0]!=0 or keys[-1][0]!=duration:
        raise ValueError('Invalid prototype animation')
    previous=-1
    for t,value in keys:
        if type(t)!=int or t<=previous or not 0<=t<=duration or not math.isfinite(value) or not 0<=value<=1:raise ValueError('Invalid opacity keys')
        previous=t
    return mesh
