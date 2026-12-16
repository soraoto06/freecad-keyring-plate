"""ネームプレート生成。形はプリセット・座標リスト・既存の面(スケッチ)から作る。

plan_nameplate() が2次元の設計(外形・穴・文字・縁)を返し、build_nameplate() が立体にする。
プレビューは plan の結果をそのまま描画できる。
"""
import math

import FreeCAD as App
import Part

from . import layout as L
from .build import _bbox, text_faces, extrude_faces

V = App.Vector

SHAPE_KINDS = ["rect", "pill", "ellipse", "polygon", "chamfer", "points", "sketch"]
SHAPE_LABELS = {
    "rect": "角丸四角", "pill": "スタジアム形", "ellipse": "楕円・円",
    "polygon": "多角形", "chamfer": "面取り四角",
    "points": "座標リスト", "sketch": "選択中のスケッチ",
}


# ---------- 外形 ----------
def poly_face(pts):
    pts = [V(x, y, 0) for x, y in pts]
    return Part.Face(Part.makePolygon(pts + [pts[0]]))


def _line(a, b):
    if (V(*b, 0) - V(*a, 0)).Length < 1e-6:
        return None
    return Part.LineSegment(V(*a, 0), V(*b, 0)).toShape()


def rounded_rect_face(w, h, r):
    r = min(r, w / 2, h / 2)
    if r < 1e-6:
        return poly_face([(0, 0), (w, 0), (w, h), (0, h)])

    def arc(cx, cy, a0, a1):
        return Part.makeCircle(r, V(cx, cy, 0), V(0, 0, 1), a0, a1)

    edges = [_line((r, 0), (w - r, 0)), arc(w - r, r, 270, 360),
             _line((w, r), (w, h - r)), arc(w - r, h - r, 0, 90),
             _line((w - r, h), (r, h)), arc(r, h - r, 90, 180),
             _line((0, h - r), (0, r)), arc(r, r, 180, 270)]
    edges = [e for e in edges if e is not None]
    return Part.Face(Part.Wire(Part.__sortEdges__(edges)))


def ellipse_face(w, h):
    c = V(w / 2, h / 2, 0)
    if abs(w - h) < 1e-6:
        edge = Part.makeCircle(w / 2, c)
    elif w > h:
        edge = Part.Ellipse(c, w / 2, h / 2).toShape()
    else:
        edge = Part.Ellipse(c, h / 2, w / 2).toShape()
        edge.rotate(c, V(0, 0, 1), 90)
    return Part.Face(Part.Wire([edge]))


def polygon_face(w, h, n):
    n = max(3, int(n))
    start = 90 - (180 / n if n % 2 == 0 else 0)
    pts = [(w / 2 + w / 2 * math.cos(math.radians(start + 360 * k / n)),
            h / 2 + h / 2 * math.sin(math.radians(start + 360 * k / n))) for k in range(n)]
    return poly_face(pts)


def chamfer_face(w, h, c):
    c = min(c, w / 2, h / 2)
    return poly_face([(c, 0), (w - c, 0), (w, c), (w, h - c), (w - c, h), (c, h), (0, h - c), (0, c)])


def parse_points(text):
    """'x,y' を改行または ; 区切りで並べた文字列を座標リストにする。"""
    pts = []
    for tok in text.replace(";", "\n").splitlines():
        tok = tok.strip().replace(",", " ")
        if not tok:
            continue
        xy = tok.split()
        if len(xy) != 2:
            raise ValueError("座標は「x,y」の形式で入力してください: %s" % tok)
        pts.append((float(xy[0]), float(xy[1])))
    if len(pts) < 3:
        raise ValueError("座標は3点以上必要です")
    return pts


def face_from_shape(shape):
    """スケッチなどのシェイプから XY 平面上の面を作る(一番大きい閉じた輪郭を外形にする)。"""
    faces = list(shape.Faces)
    if faces:
        face = max(faces, key=lambda f: f.Area)
    else:
        wires = [w for w in shape.Wires if w.isClosed()]
        if not wires:
            raise ValueError("閉じた輪郭が見つかりません")
        face = Part.Face(max(wires, key=lambda w: Part.Face(w).Area))
    # 穴(内側の輪郭)は外形としては使わない
    face = Part.Face(face.OuterWire)
    if abs(abs(face.normalAt(0, 0).z) - 1) > 1e-6 or abs(face.BoundBox.ZMin) > 1e-6:
        raise ValueError("スケッチは XY 平面上(Z=0)に描いてください")
    return face


def _normalize(face):
    """外形の左下を原点に移す。"""
    f = face.copy()
    bb = f.BoundBox
    f.translate(V(-bb.XMin, -bb.YMin, -bb.ZMin))
    return f


def make_outline(kind, w, h, corner_r=3.0, sides=6, chamfer=3.0, points=None, shape=None):
    if kind == "rect":
        return rounded_rect_face(w, h, corner_r)
    if kind == "pill":
        return rounded_rect_face(w, h, min(w, h) / 2)
    if kind == "ellipse":
        return ellipse_face(w, h)
    if kind == "polygon":
        return polygon_face(w, h, sides)
    if kind == "chamfer":
        return chamfer_face(w, h, chamfer)
    if kind == "points":
        return _normalize(poly_face(parse_points(points) if isinstance(points, str) else points))
    if kind == "sketch":
        if shape is None:
            raise ValueError("スケッチ(または面)を選択してから開いてください")
        return _normalize(face_from_shape(shape))
    raise ValueError("不明な形: %s" % kind)


# ---------- 文字の自動サイズ ----------
def _natural_width(text, font, text_h):
    from .build import _glyph_solids
    bb = Part.makeCompound(_glyph_solids(text, font, 100.0)).BoundBox
    rb = _bbox(L.ref_char(text), font)
    return bb.XLength * text_h / rb.YLength


def _auto_size(kind, lines, font, text_h, margin, line_gap, sides):
    n = len(lines)
    wt = max(_natural_width(t, font, text_h) for t in lines)
    ht = n * text_h + (n - 1) * text_h * line_gap
    w, h = wt + 2 * margin, ht + 2 * margin
    if kind == "pill":
        w += h * 0.5
    elif kind == "ellipse":
        w, h = w * 1.42, h * 1.42
    elif kind == "polygon":
        k = 1.3 if sides >= 6 else 1.7
        w, h = w * k, h * k
    elif kind == "chamfer":
        w, h = w * 1.05, h * 1.05
    return w, h


# ---------- 設計(2次元) ----------
def plan_nameplate(lines, font, kind="rect", width=60.0, height=20.0, auto=True, text_h=8.0,
                   margin=2.5, corner_r=3.0, sides=6, chamfer=3.0, points=None, shape=None,
                   hole_d=4.0, hole_side="left", ear=True, ear_wall=2.5,
                   rim_w=0.0, line_gap=0.2):
    """返り値: dict(outline=外形の面(耳を含む), hole=(x,y,r)|None, text=文字フェイスのCompound,
    rim=縁の面|None, size=(幅,高さ))。座標は外形の左下が原点(耳は負の側に出る)。"""
    lines = [t.strip() for t in lines if t.strip()]
    if not lines:
        raise ValueError("文字を1行以上入力してください")
    inset = margin + rim_w
    if kind in ("points", "sketch"):
        body = make_outline(kind, 0, 0, points=points, shape=shape)
    else:
        if auto:
            width, height = _auto_size(kind, lines, font, text_h, inset, line_gap, sides)
        body = make_outline(kind, width, height, corner_r, sides, chamfer)
    bb = body.BoundBox

    # 穴・耳
    outline, hole, keepout = body, None, None
    if hole_d > 0 and hole_side != "none":
        r = hole_d / 2
        mx, my = (bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2
        if ear:
            R, ov = r + ear_wall, min(1.5, ear_wall)
            c = {"left": (bb.XMin - R + ov, my), "right": (bb.XMax + R - ov, my),
                 "top": (mx, bb.YMax + R - ov)}[hole_side]
            tab = Part.Face(Part.Wire([Part.makeCircle(R, V(c[0], c[1], 0))]))
            fused = body.fuse(tab).removeSplitter()
            if len(fused.Faces) != 1:
                raise ValueError("穴の耳が外形とつながりません。穴の位置を変えるか、耳を無しにしてください")
            outline = fused.Faces[0]
        else:
            e = 2.5
            c = {"left": (bb.XMin + r + e, my), "right": (bb.XMax - r - e, my),
                 "top": (mx, bb.YMax - r - e)}[hole_side]
            keepout = Part.Face(Part.Wire([Part.makeCircle(r + 1.5, V(c[0], c[1], 0))]))
        hole = (c[0], c[1], r)

    # 文字を置ける領域
    inner = body.makeOffset2D(-inset)
    if not inner.Faces:
        raise ValueError("プレートが小さすぎて文字を置けません(余白を減らすか、サイズを大きくしてください)")
    inner = max(inner.Faces, key=lambda f: f.Area)
    if keepout is not None:
        inner = inner.cut(keepout)
        inner = max(inner.Faces, key=lambda f: f.Area)
    ib = inner.BoundBox
    n = len(lines)
    line_h = ib.YLength / (n + (n - 1) * line_gap)
    cx, cy = (ib.XMin + ib.XMax) / 2, (ib.YMin + ib.YMax) / 2

    def layout_text(f):
        hw, hh = ib.XLength / 2 * f, ib.YLength / 2 * f
        lh = 2 * hh / (n + (n - 1) * line_gap)
        faces = []
        for i, t in enumerate(lines):
            top = cy + hh - i * lh * (1 + line_gap)
            if keepout is not None and hole_side == "left":
                x0 = max(cx - hw, ib.XMin)
            else:
                x0 = cx - hw
            box = (x0, top - lh, cx + hw, top, L.ref_char(t))
            faces.append(text_faces(t, font, box))
        return Part.makeCompound(faces)

    # 外形に収まるまで文字を縮める(丸い形・多角形・自由形状用)
    f = 1.0
    while True:
        text = layout_text(f)
        outside = text.cut(inner).Area if text.Faces else 0.0
        if outside <= text.Area * 0.002 or f < 0.3:
            break
        f *= 0.95

    rim = None
    if rim_w > 0:
        ring_in = outline.makeOffset2D(-rim_w)
        rim = outline.cut(ring_in)
        rim = max(rim.Faces, key=lambda ff: ff.Area)
    return {"outline": outline, "hole": hole, "text": text, "rim": rim,
            "size": (bb.XLength, bb.YLength), "text_scale": f}


# ---------- 立体 ----------
def build_nameplate(plan, base_t=2.0, text_t=0.8, rim_h=None):
    """返り値: (base, text, rim)。rim は縁が無ければ None。"""
    base = plan["outline"].extrude(V(0, 0, base_t))
    if base.Volume < 0:
        base.reverse()
    if plan["hole"]:
        x, y, r = plan["hole"]
        base = base.cut(Part.makeCylinder(r, base_t * 3, V(x, y, -base_t)))
    text = extrude_faces(plan["text"], text_t, base_t)
    rim = None
    if plan["rim"] is not None:
        rim = extrude_faces(Part.makeCompound([plan["rim"]]), rim_h or text_t, base_t)
    return base, text, rim


# ---------- プレビュー用 ----------
def shape_polygons(shape, deflection=0.05):
    """シェイプの全ての輪郭を [(x,y),...] のリストにする(偶奇塗りつぶし用)。"""
    polys = []
    for face in shape.Faces:
        for w in face.Wires:
            pts = w.discretize(Deflection=deflection)
            polys.append([(p.x, p.y) for p in pts])
    return polys
