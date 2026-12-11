import bpy, sys
src, dst = sys.argv[sys.argv.index("--")+1:]
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.wm.obj_import(filepath=src)
tela = bpy.data.materials.get("tela") or bpy.data.materials.new("tela")
tela.diffuse_color = (0.55, 0.52, 0.48, 1)
her = bpy.data.materials.get("herraje") or bpy.data.materials.new("herraje")
her.diffuse_color = (0.85, 0.85, 0.85, 1)
for o in bpy.context.scene.objects:
    if o.type == 'MESH':
        o.data.materials.clear(); o.data.materials.append(tela if o.name.startswith("tela") else her)
        for p in o.data.polygons: p.use_smooth = True
bpy.ops.wm.save_as_mainfile(filepath=dst)
