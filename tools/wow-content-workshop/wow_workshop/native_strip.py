"""Small translated-bone meshes, authored as new M2s rather than character edits."""
import math,bisect

def validate_deformation(mesh):
 d=mesh['deformation']
 if not isinstance(d,dict) or not {'times','frames'}<=d.keys():raise ValueError('Incomplete native deformation')
 times=d['times'];frames=d['frames'];n=len(mesh['vertices']);duration=mesh['animation']['duration_ms']
 if not 3<=n<=64 or not 2<=len(times)<=2001 or len(frames)!=len(times) or times[0]!=0 or times[-1]!=duration:raise ValueError('Deformation outside budget')
 if any(type(t)!=int or t<0 or t>duration for t in times) or any(b<=a for a,b in zip(times,times[1:])):raise ValueError('Invalid native millisecond keys')
 if 'midpoints' in d and (n>31 or len(d['midpoints'])!=len(times)-1):raise ValueError('Curved deformation outside bone budget')
 if any(len(row)!=n or any(len(v)!=3 or any(not math.isfinite(x) or abs(x)>100 for x in v) for v in row) for row in frames+d.get('midpoints',[])):raise ValueError('Invalid native deformation vertices')

def sample(times,values,t):
 if t<=times[0]:return list(values[0])
 if t>=times[-1]:return list(values[-1])
 i=bisect.bisect_right(times,t)-1;w=(t-times[i])/(times[i+1]-times[i]);return [a+(b-a)*w for a,b in zip(values[i],values[i+1])]

def write_bones(model,vertices,d):
 def track(track,times,values):
  track.interpolation_type=1;track.timestamps.new().values=list(times);track.values.new().values=list(values)
 for i,rest in enumerate(vertices):
  if 'midpoints' in d:
   # S(t)=t+1 times linear Q(t) is quadratic. P(t) fixes endpoints;
   # Q's interval slope is chosen to hit the independently sampled midpoint.
   q=[[0.,0.,0.]]
   for k,(a,b) in enumerate(zip(d['times'],d['times'][1:])):
    q.append([q[-1][j]+4*((d['frames'][k][i][j]+d['frames'][k+1][i][j])/2-d['midpoints'][k][i][j])/(b-a) for j in range(3)])
   parent=model.add_bone((0,0,0),-1,0x200,-1);pb=model.root.bones[parent]
   track(pb.translation,d['times'],[tuple(v-(t+1)*x for v,x in zip(frame[i],qi)) for t,frame,qi in zip(d['times'],d['frames'],q)])
   track(pb.scale,d['times'],[(t+1,)*3 for t in d['times']]);child=model.add_bone((0,0,0),-1,0x200,parent)
   track(model.root.bones[child].translation,d['times'],[tuple(x-r for x,r in zip(qi,rest)) for qi in q])
  else:
   bone=model.add_bone((0,0,0),-1,0x200,-1);track(model.root.bones[bone].translation,d['times'],[tuple(v-r for v,r in zip(frame[i],rest)) for frame in d['frames']])

def decoded_positions(model,t):
 transforms={}
 def value(track,default):return sample(list(track.timestamps[0]),list(track.values[0]),t) if len(track.timestamps) and len(track.timestamps[0]) else default
 def transform(index):
  if index not in transforms:
   bone=model.root.bones[index];pos=value(bone.translation,[0,0,0]);scale=value(bone.scale,[1,1,1])
   if bone.parent_bone>=0:
    pp,ps=transform(bone.parent_bone);pos=[a+b*c for a,b,c in zip(pp,ps,pos)];scale=[a*b for a,b in zip(ps,scale)]
   transforms[index]=(pos,scale)
  return transforms[index]
 return [[a+b*c for a,b,c in zip(*transform(v.bone_indices[0]),v.pos)] for v in model.root.vertices]

def verify_roundtrip(mesh,model):
 d=mesh['deformation'];validate_deformation(mesh);mapping=[i for face in mesh['faces'] for i in face['v']];maximum=0
 curved='midpoints' in d;expected_bones=len(mesh['vertices'])*(2 if curved else 1)+1
 if len(model.root.bones)!=expected_bones:raise ValueError('Lost deformation bones')
 for i in range(1,len(model.root.bones)):
  bone=model.root.bones[i]
  expected_parent=i-1 if curved and i%2==0 else -1
  if bone.parent_bone!=expected_parent or not bone.flags&0x200 or bone.translation.interpolation_type!=1 or list(bone.translation.timestamps[0])!=d['times']:raise ValueError('Native bone tracks changed')
  if len(bone.rotation.timestamps):raise ValueError('Unexpected native rotation')
  if curved and i%2:
   scale=bone.scale
   if scale.interpolation_type!=1 or len(scale.timestamps)!=1 or list(scale.timestamps[0])!=d['times'] or [tuple(v) for v in scale.values[0]]!=[(t+1,)*3 for t in d['times']]:raise ValueError('Native parent scale changed')
  elif len(bone.scale.timestamps):raise ValueError('Unexpected native child scale')
 for skin in model.skins:
  for submesh in skin.submeshes:
   for idx in range(submesh.vertex_start,submesh.vertex_start+submesh.vertex_count):
    vertex=model.root.vertices[idx];local=skin.bone_indices[idx].values[0];resolved=model.root.bone_lookup_table[submesh.bone_combo_index+local]
    if resolved!=vertex.bone_indices[0]:raise ValueError('SKIN bone palette mismatch')
 for t,frame in zip(d['times'],d['frames']):
  for actual,index in zip(decoded_positions(model,t),mapping):maximum=max(maximum,max(abs(a-b) for a,b in zip(actual,frame[index])))
 tolerance=2e-4 if curved else 2e-6
 if maximum>tolerance:raise ValueError('Native deformation drift '+str(maximum))
 if model.root.materials[0].blending_mode!=2:raise ValueError('Native strip must use alpha blend')
 for i in range(3):
  if any(v[i]<model.root.bounding_box.min[i]-1e-6 or v[i]>model.root.bounding_box.max[i]+1e-6 for frame in d['frames'] for v in frame):raise ValueError('Animated bounds clip strip')
 return dict(keys=len(d['times']),moving_bones=expected_bones-1,curved_intervals=curved,max_key_error=maximum,tolerance=tolerance,skin_palette_verified=True,animated_bounds_verified=True,game_verified=False)

def make_mesh(capture,code):
 n=len(capture['frames'][0]);rest=[[i//2/(n//2-1),(i%2)*.1,0] for i in range(n)];faces=[]
 for i in range(n//2-1):
  a=2*i
  for tri in [[a,a+1,a+3],[a,a+3,a+2]]:faces.append(dict(v=tri,material=0))
 mesh=dict(format='wow-workshop.mesh/1',name='NativeBladeTrail'+code,game_path='Spells/Workshop/Blademaster/ww_trail_'+code.lower()+'.m2',vertices=rest,uv=[[i//2/(n//2-1),i%2] for i in range(n)],faces=faces,materials=[dict(name='steel feather',rgba=[1,1,1,1])],texture=dict(kind='arc-feather',size=[128,32],rgba=[.64,.70,.73,.60],feather=1.5),animation=dict(id=0,duration_ms=capture['times'][-1],opacity=list(zip(capture['times'],capture['opacity']))),deformation=dict(times=capture['times'],frames=capture['frames']))
 if 'validation_times' in capture:
  ref={t:v for t,v in zip(capture['validation_times'],capture['validation_frames'])};mesh['deformation']['midpoints']=[ref[(a+b)/2] for a,b in zip(capture['times'],capture['times'][1:])]
 validate_deformation(mesh);return mesh

def verify_reference(capture,model):
 n=len(capture['frames'][0]);mapping=[]
 for i in range(n//2-1):
  a=2*i;mapping.extend([a,a+1,a+3,a,a+3,a+2])
 maximum=0;alpha_error=0;weight=model.root.texture_weights[0]
 for t,frame,alpha in zip(capture['validation_times'],capture['validation_frames'],capture['validation_opacity']):
  for actual,index in zip(decoded_positions(model,t),mapping):maximum=max(maximum,math.dist(actual,frame[index]))
  actual_alpha=sample(list(weight.timestamps[0]),[[v/32767] for v in weight.values[0]],t)[0];alpha_error=max(alpha_error,abs(actual_alpha-alpha))
 if maximum>.01 or alpha_error>3.1e-5:raise ValueError('Native bake reference mismatch '+str((maximum,alpha_error)))
 return dict(reference_samples=len(capture['validation_times']),max_position_error=maximum,position_tolerance=.01,max_opacity_error=alpha_error,opacity_tolerance=3.1e-5,game_verified=False)


def extrema_points(d):
 points=[]
 if 'midpoints' in d:
  for left,right,mid in zip(d['frames'],d['frames'][1:],d['midpoints']):
   for a,b,m in zip(left,right,mid):
    for axis in range(3):
     quadratic=2*(a[axis]+b[axis]-2*m[axis]);linear=b[axis]-a[axis]-quadratic
     if abs(quadratic)>1e-14:
      u=-linear/(2*quadratic)
      if 0<u<1:
       point=list(a);point[axis]=a[axis]+linear*u+quadratic*u*u;points.append(point)
 return points
