"""Additional cameras on a saved study; keep every existing action unchanged."""
import bpy,sys,json,math,hashlib
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
folder=Path(sys.argv[sys.argv.index('--')+1]);p=json.loads((folder/'input.json').read_text());config=json.loads((folder/'trail.json').read_text())
bpy.ops.wm.open_mainfile(filepath=str(folder/'native-fit.blend'));scene=bpy.context.scene
sys.path.insert(0,str(Path(__file__).parent))
from wow_workshop.review_views import validate_views
views=validate_views(config['review_views'])
def digest():
 data=[(a.name,[(f.data_path,f.array_index,[(list(k.co),k.interpolation) for k in f.keyframe_points]) for f in a.fcurves]) for a in sorted(bpy.data.actions,key=lambda a:a.name)]
 return hashlib.sha256(json.dumps(data).encode()).hexdigest()
before=digest();original=scene.camera;samples=scene.cycles.samples;denoising=scene.cycles.use_denoising;reports=[]
quality=config.get('review_samples',32);can_denoise=config.get('review_denoise',False)
if type(quality)!=int or not 1<=quality<=128 or type(can_denoise)!=bool:raise ValueError('Invalid review quality budget')
for spec in views:
 camera=bpy.data.objects.get('Review '+spec['name'])
 if camera is None:
  data=bpy.data.cameras.new('Review '+spec['name']);camera=bpy.data.objects.new('Review '+spec['name'],data);scene.collection.objects.link(camera)
 data=camera.data;camera.location=spec['position'];camera.rotation_euler=(Vector(spec['target'])-camera.location).to_track_quat('-Z','Y').to_euler();data.type='ORTHO';data.ortho_scale=spec['scale'];scene.camera=camera;scene.cycles.samples=quality;scene.cycles.use_denoising=can_denoise
 bounds=[1.,1.,0.,0.];out=folder/'views'/spec['name']/'frames';out.mkdir(parents=True,exist_ok=True)
 for i,t in enumerate(p['times']):
  f=1+t*.03;scene.frame_set(int(f),subframe=f-int(f));deps=bpy.context.evaluated_depsgraph_get()
  for name in ['Original human proportions 0','Hand attachment sword 0','Steel blade path']:
   ob=bpy.data.objects[name]
   if name=='Steel blade path' and ob.data.materials[0].node_tree.nodes['Window opacity'].outputs[0].default_value<=1e-4:continue
   ev=ob.evaluated_get(deps);mesh=ev.to_mesh()
   for vertex in mesh.vertices:
    uv=world_to_camera_view(scene,camera,ob.matrix_world@vertex.co)
    if uv.z<=0:raise ValueError('Review geometry behind camera')
    bounds=[min(bounds[0],uv.x),min(bounds[1],uv.y),max(bounds[2],uv.x),max(bounds[3],uv.y)]
   ev.to_mesh_clear()
  if min(bounds[:2])<.01 or max(bounds[2:])>.99:raise ValueError('Review camera crops study '+str(bounds))
  scene.render.filepath=str(out/f'{i:03}.png')
  try:bpy.ops.render.render(write_still=True)
  except RuntimeError as error:
   if not can_denoise or 'OpenImageDenoise' not in str(error):raise
   can_denoise=False;scene.cycles.use_denoising=False;bpy.ops.render.render(write_still=True)
 reports.append(dict(name=spec['name'],bounds=bounds,margin=.01,frames=len(p['times'])))
scene.camera=original;scene.cycles.samples=samples;scene.cycles.use_denoising=denoising;scene.frame_set(1)
if digest()!=before:raise ValueError('Camera review changed an existing animation')
bpy.ops.wm.save_as_mainfile(filepath=str(folder/'native-fit.blend'));bpy.ops.wm.open_mainfile(filepath=str(folder/'native-fit.blend'))
if digest()!=before:raise ValueError('Saved review changed animation')
(folder/'views-proof.json').write_text(json.dumps(dict(views=reports,all_actions_unchanged=True,actions_sha256=before,original_camera_restored=True,review_samples=quality,review_denoised=can_denoise,native_export=False),indent=2))
