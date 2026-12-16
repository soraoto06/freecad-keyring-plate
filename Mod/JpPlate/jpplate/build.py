"""FreeCAD上でプレートを作る。地(base)と文字(text)を別ソリッドで返す。"""
import FreeCAD as App
import Part

from . import layout as L


def _glyph_solids(text, font, height):
    """文字列を平面フェイス群(穴処理済み)にして返す。"""
    wires_per_glyph = Part.makeWireString(text, font, height, 0)
    faces = []
    for wires in wires_per_glyph:
        fs = sorted((Part.Face(w) for w in wires), key=lambda f: -f.Area)
        glyph = []
        for f in fs:
            for i, g in enumerate(glyph):
                if g.isInside(f.CenterOfMass, 1e-6, True) or g.common(f).Area > f.Area * 0.99:
                    glyph[i] = g.cut(f)
                    break
            else:
                glyph.append(f)
        faces.extend(glyph)
    return faces


def _bbox(text, font):
    return Part.makeCompound(_glyph_solids(text, font, 100.0)).BoundBox


def text_shape(text, font, box, thickness, z0):
    """box=(x0,y0,x1,y1,基準文字)。基準文字の高さが枠の高さになる倍率で拡縮し、
    枠の幅を超える場合のみ縮める。枠の中央に配置する。"""
    x0, y0, x1, y1, ref = box
    faces = _glyph_solids(text, font, 100.0)
    comp = Part.makeCompound(faces)
    bb = comp.BoundBox
    rb = _bbox(ref, font)
    s = (y1 - y0) / rb.YLength
    sx = min(s, (x1 - x0) / bb.XLength)  # 幅が足りないときは高さを保って横だけ縮める
    m = App.Matrix()
    m.scale(sx, s, 1)
    comp = comp.transformGeometry(m)
    bb = comp.BoundBox
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2 - ((rb.YMin + rb.YMax) / 2) * s + 0  # 基準文字の中心を枠の中心に
    comp.translate(App.Vector(cx - (bb.XMin + bb.XMax) / 2, cy, z0))
    solids = [f.extrude(App.Vector(0, 0, thickness)) for f in comp.Faces]
    return Part.makeCompound(solids)


def rounded_rect(w, h, r, t):
    base = Part.makeBox(w, h, t)
    edges = [e for e in base.Edges if abs(e.Vertexes[0].Z - e.Vertexes[1].Z) > 1e-6]
    return base.makeFillet(r, edges)


def build_plate(region, cls, kana, number, font, scale=0.25,
                base_t=2.0, text_t=0.8, hole_d=4.0, hole_margin=4.0):
    """返り値: (base, text) いずれも Part.Shape。単位mm、縮尺適用済み。"""
    base_t_u = base_t / scale  # 縮尺前の座標系での厚み
    base = rounded_rect(L.PLATE_W, L.PLATE_H, L.CORNER_R, base_t_u)
    # キーリング穴(右上ではなく左上隅)
    hole_r = hole_d / 2 / scale
    hx = L.CORNER_R + hole_margin / scale
    hy = L.PLATE_H - L.CORNER_R - hole_margin / scale + 2
    if hole_d > 0:
        hole = Part.makeCylinder(hole_r, base_t_u * 3, App.Vector(hx, hy, -1))
        base = base.cut(hole)

    parts = []
    for key, txt in (("region", region), ("class", cls),
                     ("kana", kana), ("number", L.format_number(number))):
        parts.append(text_shape(txt, font, L.BOXES[key], text_t / scale, base_t_u))
    text = Part.makeCompound(parts)

    for sh in (base, text):
        sh.scale(scale)
    return base, text


def shape_to_mesh(shape, deflection=0.02):
    """Part.Shape -> (頂点リスト, 三角形リスト)。"""
    import MeshPart
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=deflection, AngularDeflection=0.3)
    pts, facets = m.Topology
    return [(p.x, p.y, p.z) for p in pts], [tuple(f) for f in facets]
