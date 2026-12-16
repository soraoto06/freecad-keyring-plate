"""使い方: freecadcmd make_sample.py  (出力は ./out/)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "Mod", "JpPlate"))
import FreeCAD as App
import MeshPart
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
for name, sh in (("base", base), ("text", text)):
    m = MeshPart.meshFromShape(Shape=sh, LinearDeflection=0.02, AngularDeflection=0.3)
    m.write(os.path.join(out, name + ".stl"))
print("done")

# --- 3MF出力(Bambu Studio向け: 1オブジェクト・2パーツ・フィラメント1/2) ---
from jpplate.export3mf import write_3mf
from jpplate.build import shape_to_mesh
write_3mf(os.path.join(out, "plate.3mf"), "plate",
          [("Base", *shape_to_mesh(base), 1), ("Text", *shape_to_mesh(text), 2)])
print("3mf written")
