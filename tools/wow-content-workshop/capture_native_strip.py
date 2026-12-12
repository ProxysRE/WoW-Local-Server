"""Evaluate an existing Blender trail at integer milliseconds for native M2 keys."""
import bpy,json,sys
from pathlib import Path
folder,target=sys.argv[sys.argv.index('--')+1:];folder=Path(folder);target=Path(target);p=json.loads((folder/'input.json').read_text());bpy.ops.wm.open_mainfile(filepath=str(folder/'native-fit.blend'));s=bpy.context.scene;ob=bpy.data.objects['Steel blade path'];alpha=ob.data.materials[0].node_tree.nodes['Window opacity'];duration=p['duration_ms'];times=[i*.25 for i in range(duration*4+1)];frames=[];opacity=[]
for t in times:
 f=1+t*.03;s.frame_set(int(f),subframe=f-int(f));ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());data=ev.to_mesh();frames.append([list(ev.matrix_world@v.co) for v in data.vertices]);opacity.append(alpha.outputs[0].default_value);ev.to_mesh_clear()
indices=sorted(set(list(range(0,len(times),4))+[len(times)-1]));target.write_text(json.dumps(dict(format='workshop.native-strip-capture/1',times=[int(times[i]) for i in indices],frames=[frames[i] for i in indices],opacity=[opacity[i] for i in indices],validation_times=times,validation_frames=frames,validation_opacity=opacity,coordinate_space='caster model origin; baked HumanFemale study',gameplay_modified=False)))
