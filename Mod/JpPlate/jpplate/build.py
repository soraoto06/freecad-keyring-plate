"""FreeCAD上でプレートを作る。地(base)と文字(text)を別ソリッドで返す。"""
import FreeCAD as App
import Part

from . import layout as L


DOT = "・"
DOT_DIAMETER_RATIO = 0.14   # 「・」の直径 / 数字の高さ(実物の写真から推定した値)


def _glyph_groups(text, font, height):
    """文字ごとの平面フェイス群(穴処理済み)のリスト。1文字につき1要素。"""
    wires_per_glyph = Part.makeWireString(text, font, height, 0)
    groups = []
    for wires in wires_per_glyph:
        # 空白は長さ0の輪郭として返るので飛ばす(面にできない)
        fs = sorted((Part.Face(w) for w in wires if w.Length > 1e-9), key=lambda f: -f.Area)
        glyph = []
        for f in fs:
            for i, g in enumerate(glyph):
                if g.isInside(f.CenterOfMass, 1e-6, True) or g.common(f).Area > f.Area * 0.99:
                    glyph[i] = g.cut(f)
                    break
            else:
                glyph.append(f)
        groups.append(glyph)
    return groups


def _glyph_solids(text, font, height, dots=False):
    """文字列を平面フェイス群(穴処理済み)にして返す。
    dots=True(一連指定番号)のときだけ「・」を小さな丸にする。それ以外はフォントの字形のまま。"""
    if not dots or DOT not in text:
        return [f for g in _glyph_groups(text, font, height) for f in g]
    # 「・」は数字と同じ幅のマスとして配置し、そのマスの中央に小さな丸を置く
    # (フォントの「・」は全角幅で大きく、実物のプレートの点と違うため)
    text = "".join(text.split())  # makeWireString は空白を飛ばすので、対応を取るため除く
    groups = _glyph_groups(text.replace(DOT, "0"), font, height)
    if len(groups) != len(text):
        raise ValueError("フォントにない文字が含まれています: " + text)
    ref = Part.makeCompound([f for g in _glyph_groups("0", font, height) for f in g]).BoundBox
    r = ref.YLength * DOT_DIAMETER_RATIO / 2
    faces = []
    for ch, g in zip(text, groups):
        if ch != DOT:
            faces.extend(g)
            continue
        bb = Part.makeCompound(g).BoundBox
        c = App.Vector((bb.XMin + bb.XMax) / 2, (ref.YMin + ref.YMax) / 2, 0)
        faces.append(Part.Face(Part.Wire([Part.makeCircle(r, c)])))
    return faces


def _bbox(text, font, dots=False):
    return Part.makeCompound(_glyph_solids(text, font, 100.0, dots)).BoundBox


def text_faces(text, font, box, mirror_x=None, dots=False):
    """box=(x0,y0,x1,y1,基準文字)に配置した平面フェイスの Compound(z=0)を返す。
    基準文字の高さが枠の高さになる倍率で拡縮し、枠の幅を超える場合は横を縮める(潰しすぎない範囲で、それ以上は縦も縮める)。
    j, y, g など基準文字の範囲を超える文字があるときは、外形が枠に収まるよう全体を縮める。"""
    x0, y0, x1, y1, ref = box
    faces = _glyph_solids(text, font, 100.0, dots)
    comp = Part.makeCompound(faces)
    bb = comp.BoundBox
    rb = _bbox(ref, font)
    box_h = y1 - y0
    s = box_h / rb.YLength
    # 基準文字の中心が枠の中心に来るときの、実際の文字の上下端
    ref_mid = (rb.YMin + rb.YMax) / 2
    lo = (bb.YMin - ref_mid) * s
    hi = (bb.YMax - ref_mid) * s
    tol = box_h * 0.02
    if lo < -box_h / 2 - tol or hi > box_h / 2 + tol:
        s = box_h / bb.YLength
        ref_mid = (bb.YMin + bb.YMax) / 2
    sx, s = L.fit_scales(s, bb.XLength, x1 - x0)  # 幅が足りないときは横を縮め、潰れすぎなら縦も縮める
    m = App.Matrix()
    m.scale(sx, s, 1)
    comp = comp.transformGeometry(m)
    bb = comp.BoundBox
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2 - ref_mid * s  # 基準位置の中心を枠の中心に
    comp.translate(App.Vector(cx - (bb.XMin + bb.XMax) / 2, cy, 0))
    if mirror_x is not None:  # x=mirror_x の面で左右反転(裏面用)
        comp = comp.mirror(App.Vector(mirror_x, 0, 0), App.Vector(1, 0, 0))
    return comp


def extrude_faces(comp, thickness, z0=0.0):
    solids = []
    for f in comp.Faces:
        sd = f.extrude(App.Vector(0, 0, thickness))
        if sd.Volume < 0:
            sd.reverse()
        sd.translate(App.Vector(0, 0, z0))
        solids.append(sd)
    return Part.makeCompound(solids)


def text_shape(text, font, box, thickness, z0, mirror_x=None, dots=False):
    """text_faces を押し出した立体(z0 から thickness の厚み)。"""
    return extrude_faces(text_faces(text, font, box, mirror_x, dots), thickness, z0)


def rounded_rect(w, h, r, t):
    base = Part.makeBox(w, h, t)
    edges = [e for e in base.Edges if abs(e.Vertexes[0].Z - e.Vertexes[1].Z) > 1e-6]
    return base.makeFillet(r, edges)


def pick_font(font, key):
    """font は共通のパス(str)か {項目名: パス} の辞書。辞書では空・未指定の項目は "default" を使う。"""
    if isinstance(font, dict):
        return font.get(key) or font["default"]
    return font


def build_plate(region, cls, kana, number, font, scale=0.15,
                base_t=4.0, text_t=0.4, hole_d=4.0, hole_margin=L.HOLE_MARGIN,
                back=("", ""), back_t=0.4, back_small="top"):
    """返り値: (base, text, back_text)。単位mm、縮尺適用済み。back_text は無ければ None。

    font = 共通フォントのパス、または項目ごとの辞書
    ({"default": パス, "region": ..., "class": ..., "kana": ..., "number": ...,
      "back_small": ..., "back_big": ...}。空・未指定の項目は default)。
    back = (小さい文字, 大きい文字)。空文字は無視。back_small は小さい文字を置く位置("top" か "bottom")。
    裏面の文字は地から文字の形をくり抜いた象嵌で、底面(z=0)と面一になる。"""
    base_t_u = base_t / scale  # 縮尺前の座標系での厚み
    base = L_rounded(base_t_u)
    if hole_d > 0:
        hole_r = hole_d / 2 / scale
        hx = L.CORNER_R + hole_margin / scale
        hy = L.PLATE_H - L.CORNER_R - hole_margin / scale + 2
        hole = Part.makeCylinder(hole_r, base_t_u * 3, App.Vector(hx, hy, -1))
        base = base.cut(hole)

    # 上の段は地名・分類番号の実際の幅を測ってから、まとめて左右中央に置く
    widths = {k: (text_faces(t, pick_font(font, k), L.BOXES[k]).BoundBox.XLength if t.strip() else 0.0)
              for k, t in (("region", region), ("class", cls))}
    boxes = dict(L.BOXES, **L.upper_row_boxes(widths["region"], widths["class"]))
    parts = []
    for key, txt in (("region", region), ("class", cls),
                     ("kana", kana), ("number", L.format_number(number))):
        parts.append(text_shape(txt, pick_font(font, key), boxes[key], text_t / scale, base_t_u,
                                dots=(key == "number")))
    text = Part.makeCompound(parts)

    back_text = None
    if any(t.strip() for t in back):
        if back_t >= base_t:
            raise ValueError("裏面の深さは地の厚みより小さくしてください")
        bparts = []
        boxes = L.back_boxes(back_small)
        for key, txt in zip(("small", "big"), back):
            if not txt.strip():
                continue
            bparts.append(text_shape(txt.strip(), pick_font(font, "back_" + key), boxes[key] + (L.ref_char(txt),),
                                     back_t / scale, 0.0, mirror_x=L.PLATE_W / 2))
        back_text = Part.makeCompound(bparts)
        base = base.cut(back_text)

    shapes = [base, text] + ([back_text] if back_text else [])
    for sh in shapes:
        sh.scale(scale)
    return base, text, back_text


def L_rounded(base_t_u):
    return rounded_rect(L.PLATE_W, L.PLATE_H, L.CORNER_R, base_t_u)


def shape_to_mesh(shape, deflection=0.02):
    """Part.Shape -> (頂点リスト, 三角形リスト)。"""
    import MeshPart
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=deflection, AngularDeflection=0.3)
    pts, facets = m.Topology
    return [(p.x, p.y, p.z) for p in pts], [tuple(f) for f in facets]
