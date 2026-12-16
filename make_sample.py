"""使い方: freecadcmd make_sample.py  (出力は ./out/)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "Mod", "JpPlate"))
import FreeCAD as App
import Mesh, MeshPart
from jpplate.build import build_plate

FONT = "/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc"
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(out, exist_ok=True)

base, text = build_plate(os.environ.get("REGION","品川"), "300", "あ", "1234", FONT)
doc = App.newDocument("plate")
b = doc.addObject("Part::Feature", "Base"); b.Shape = base
t = doc.addObject("Part::Feature", "Text"); t.Shape = text
doc.recompute()
print("base valid", base.isValid(), "vol", base.Volume, "bbox", base.BoundBox)
print("text valid", text.isValid(), "vol", text.Volume, "solids", len(text.Solids))
meshes = []
for name, sh in (("base", base), ("text", text)):
    m = MeshPart.meshFromShape(Shape=sh, LinearDeflection=0.02, AngularDeflection=0.3)
    m.write(os.path.join(out, name + ".stl"))
    meshes.append(Mesh.Mesh(m))
print("done")

# --- 3MF出力(色ごとに別オブジェクト) ---
objs = []
for name, sh in (("Base", base), ("Text", text)):
    mo = doc.addObject("Mesh::Feature", name + "Mesh")
    mo.Mesh = MeshPart.meshFromShape(Shape=sh, LinearDeflection=0.02, AngularDeflection=0.3)
    objs.append(mo)
Mesh.export(objs, os.path.join(out, "plate.3mf"))
print("3mf written")
