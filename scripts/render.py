# Uso: blender -b -P render.py -- modelo.obj salida_prefijo
import bpy, sys, math, mathutils
argv = sys.argv[sys.argv.index("--")+1:]
src, out = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=src)  # OBJ Y-up -> Blender Z-up; frente three (+Z) = Blender -Y
objs=[o for o in bpy.context.scene.objects if o.type=='MESH']
pts=[o.matrix_world@mathutils.Vector(b) for o in objs for b in o.bound_box]
mn=mathutils.Vector([min(p[i] for p in pts) for i in range(3)]); mx=mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
c=(mn+mx)/2; size=max(mx-mn)
print("DIM", [round(v,1) for v in (mx-mn)])
sc=bpy.context.scene
sc.render.engine='BLENDER_WORKBENCH'
sc.display.shading.light='STUDIO'; sc.display.shading.color_type='SINGLE'
sc.display.shading.single_color=(0.75,0.72,0.68)
sc.display.shading.show_cavity=True
sc.render.resolution_x=sc.render.resolution_y=700
sc.render.film_transparent=False
w=bpy.data.worlds.new("w"); sc.world=w
cam=bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=size*1.08
views={"frente":(0,-1,0),"espalda":(0,1,0),"lateral":(-1,0,0),"tres_cuartos":(-0.7,-1,0.25)}
for name,d in views.items():
    d=mathutils.Vector(d).normalized()
    cam.location=c+d*size*3
    cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
    sc.render.filepath=f"{out}_{name}.png"
    bpy.ops.render.render(write_still=True)
