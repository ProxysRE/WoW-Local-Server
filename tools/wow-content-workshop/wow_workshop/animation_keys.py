"""Buffer Blender F-curves to avoid repeated insertion into long bone tracks."""
class Channels:
 def __init__(self):self.rows={}
 def add(self,owner,path,frame,value):
  try:values=list(value)
  except TypeError:values=[value]
  for index,number in enumerate(values):
   rows=self.rows.setdefault((owner,path,index),[])
   if rows and frame<=rows[-1][0]:raise ValueError('Animation frames must strictly increase')
   rows.append((float(frame),float(number)))
 def flush(self,bpy):
  for (owner,path,index),rows in self.rows.items():
   owner.animation_data_create()
   if owner.animation_data.action is None:owner.animation_data.action=bpy.data.actions.new(owner.name+' buffered keys')
   curve=owner.animation_data.action.fcurves.new(data_path=path,index=index);curve.keyframe_points.add(len(rows));curve.keyframe_points.foreach_set('co',[n for row in rows for n in row])
   for key in curve.keyframe_points:key.interpolation='LINEAR'
   curve.update()
