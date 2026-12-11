import bpy, sys, mathutils
argv = sys.argv[sys.argv.index("--")+1:]
src, out = argv
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=src)
img = bpy.data.images.new("grid", 2048, 2048); img.generated_type='COLOR_GRID'
mat = bpy.data.materials.new("uv"); mat.use_nodes=True
nt=mat.node_tree; tex=nt.nodes.new("ShaderNodeTexImage"); tex.image=img
nt.links.new(tex.outputs[0], nt.nodes["Principled BSDF"].inputs[0]); nt.nodes.active=tex
objs=[o for o in bpy.context.scene.objects if o.type=='MESH']
for o in objs:
    if o.name.startswith("tela"):
        o.data.materials.clear(); o.data.materials.append(mat)
pts=[o.matrix_world@mathutils.Vector(b) for o in objs for b in o.bound_box]
mn=mathutils.Vector([min(p[i] for p in pts) for i in range(3)]); mx=mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
c=(mn+mx)/2; size=max(mx-mn)
sc=bpy.context.scene; sc.render.engine='BLENDER_WORKBENCH'
sc.display.shading.color_type='TEXTURE'; sc.display.shading.light='FLAT'
sc.render.resolution_x=sc.render.resolution_y=800
cam=bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=size*1.05
for name,d in {"frente":(0,-1,0),"espalda":(0,1,0)}.items():
    d=mathutils.Vector(d); cam.location=c+d*size*3; cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
    sc.render.filepath=f"{out}_uv_{name}.png"; bpy.ops.render.render(write_still=True)
