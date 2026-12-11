"""Run inside Blender to verify saved, re-evaluated animation and attachment keys."""
import bpy,json,sys
from pathlib import Path
from mathutils import Vector,Matrix
folder=Path(sys.argv[sys.argv.index('--')+1]);p=json.loads((folder/'input.json').read_text());bpy.ops.wm.open_mainfile(filepath=str(folder/'native-fit.blend'))
max_vertex=0;max_attachment=0
for sample in p['frames']:
 f=1+sample['t']*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f));deps=bpy.context.evaluated_depsgraph_get()
 for index,state in enumerate(sample['actors']):
  ob=bpy.data.objects['Original human proportions '+str(index)];ev=ob.evaluated_get(deps);mesh=ev.to_mesh()
  error=max((v.co-Vector(expected)).length for v,expected in zip(mesh.vertices,state['expected']));ev.to_mesh_clear();max_vertex=max(max_vertex,error)
  point=p['attachment'];expected=Matrix(state['matrices'][point['bone']])@Vector(point['position'])+Vector(state['offset']);blade=bpy.data.objects['Hand attachment sword '+str(index)];max_attachment=max(max_attachment,(blade.location-expected).length)
if max_vertex>2e-4 or max_attachment>2e-4:raise ValueError('Saved animation disagrees with native sample: '+str((max_vertex,max_attachment)))
(folder/'saved-animation-proof.json').write_text(json.dumps(dict(max_vertex_error=max_vertex,max_attachment_error=max_attachment,tolerance=.0002,frames=len(p['frames']),verified_saved_blend=True),indent=2))
print('Saved native animation verified',max_vertex,max_attachment)
