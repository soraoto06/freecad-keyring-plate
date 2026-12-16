"""Bambu Studio / OrcaSlicer 向け 3MF 書き出し(FreeCAD非依存)。

1つのオブジェクトの中に複数パーツを入れ、パーツごとにフィラメント番号(extruder)を付ける。
各パーツは (名前, 頂点リスト[(x,y,z)], 三角形リスト[(i,j,k)], フィラメント番号)。
"""
import zipfile
from xml.sax.saxutils import escape

CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def _mesh_xml(points, facets):
    v = "\n".join('     <vertex x="%.6f" y="%.6f" z="%.6f"/>' % p for p in points)
    t = "\n".join('     <triangle v1="%d" v2="%d" v3="%d"/>' % f for f in facets)
    return "   <mesh>\n    <vertices>\n%s\n    </vertices>\n    <triangles>\n%s\n    </triangles>\n   </mesh>" % (v, t)


def write_3mf(path, name, parts, bed_center=(128.0, 128.0)):
    """parts: [(名前, points, facets, filament)]。全パーツの XY 中心をベッド中央に置く。"""
    xs = [p[0] for _, pts, _, _ in parts for p in pts]
    ys = [p[1] for _, pts, _, _ in parts for p in pts]
    zs = [p[2] for _, pts, _, _ in parts for p in pts]
    tx = bed_center[0] - (min(xs) + max(xs)) / 2
    ty = bed_center[1] - (min(ys) + max(ys)) / 2
    tz = -min(zs)

    objs, comps, cfg_parts = [], [], []
    for i, (pname, pts, facets, fil) in enumerate(parts, start=1):
        objs.append('  <object id="%d" type="model">\n%s\n  </object>' % (i, _mesh_xml(pts, facets)))
        comps.append('    <component objectid="%d"/>' % i)
        cfg_parts.append(
            '  <part id="%d" subtype="normal_part">\n'
            '   <metadata key="name" value="%s"/>\n'
            '   <metadata key="extruder" value="%d"/>\n'
            '  </part>' % (i, escape(pname), fil))
    oid = len(parts) + 1
    model = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" xmlns="%s" '
        'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">\n'
        ' <metadata name="Application">jpplate</metadata>\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        ' <resources>\n%s\n'
        '  <object id="%d" type="model">\n   <components>\n%s\n   </components>\n  </object>\n'
        ' </resources>\n'
        ' <build>\n  <item objectid="%d" transform="1 0 0 0 1 0 0 0 1 %.6f %.6f %.6f" printable="1"/>\n </build>\n'
        '</model>\n' % (CORE_NS, "\n".join(objs), oid, "\n".join(comps), oid, tx, ty, tz))
    config = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
        ' <object id="%d">\n  <metadata key="name" value="%s"/>\n  <metadata key="extruder" value="1"/>\n%s\n </object>\n'
        '</config>\n' % (oid, escape(name), "\n".join(cfg_parts)))
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        ' <Default Extension="config" ContentType="text/xml"/>\n'
        '</Types>\n')
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        ' <Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>\n')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)
        z.writestr("Metadata/model_settings.config", config)
