"""フォントファイルの太さ違いを探す(FreeCAD非依存)。

太さはフォントのファイルごとに分かれているので、選んだファイルと同じ書体で
太さだけ違うファイルを同じフォルダから探す。見つけ方は2通り:
- Windows 付属の和文フォントなど、ファイル名が決まっているものは表で引く
- "書体名-太さ.拡張子"(NotoSansCJK-Bold.ttc など)の形のファイル名は、太さの部分を入れ替えて探す
"""
import os
import re

# 太さの名前 -> (並び順, 表示名)
WEIGHTS = {
    "thin": (100, "Thin(極細)"),
    "extralight": (200, "ExtraLight(極細)"),
    "ultralight": (200, "UltraLight(極細)"),
    "light": (300, "Light(細)"),
    "demilight": (350, "DemiLight(やや細)"),
    "regular": (400, "Regular(標準)"),
    "normal": (400, "Normal(標準)"),
    "book": (400, "Book(標準)"),
    "medium": (500, "Medium(中)"),
    "demibold": (600, "DemiBold(やや太)"),
    "semibold": (600, "SemiBold(やや太)"),
    "bold": (700, "Bold(太)"),
    "extrabold": (800, "ExtraBold(極太)"),
    "ultrabold": (800, "UltraBold(極太)"),
    "heavy": (900, "Heavy(極太)"),
    "black": (900, "Black(極太)"),
}

# ファイル名が "書体名-太さ" の形でない書体: [(太さ, ファイル名), ...]
KNOWN_FAMILIES = [
    [("light", "YuGothL.ttc"), ("regular", "YuGothR.ttc"), ("medium", "YuGothM.ttc"), ("bold", "YuGothB.ttc")],
    [("light", "yuminl.ttf"), ("regular", "yumin.ttf"), ("demibold", "yumindb.ttf")],
    [("regular", "BIZ-UDGothicR.ttc"), ("bold", "BIZ-UDGothicB.ttc")],
    [("regular", "BIZ-UDPGothicR.ttc"), ("bold", "BIZ-UDPGothicB.ttc")],
    [("regular", "meiryo.ttc"), ("bold", "meiryob.ttc")],
]

_SUFFIX = re.compile(r"^(.*)-([A-Za-z]+)$")


def _listdir_lower(d):
    try:
        return {n.lower(): n for n in os.listdir(d)}
    except OSError:
        return {}


def weight_variants(path):
    """path と同じ書体の太さ違いを [(表示名, パス), ...](細い順)で返す。
    見つからなければ path だけ(または空)のリスト。"""
    if not path:
        return []
    d, name = os.path.split(path)
    files = _listdir_lower(d)
    found = {}
    for fam in KNOWN_FAMILIES:
        if name.lower() in (fn.lower() for _, fn in fam):
            for w, fn in fam:
                if fn.lower() in files:
                    found[w] = os.path.join(d, files[fn.lower()])
            break
    else:
        stem, ext = os.path.splitext(name)
        m = _SUFFIX.match(stem)
        if m and m.group(2).lower() in WEIGHTS:
            base = m.group(1).lower() + "-"
            for low, real in files.items():
                s, e = os.path.splitext(low)
                if e == ext.lower() and s.startswith(base) and s[len(base):] in WEIGHTS:
                    found[s[len(base):]] = os.path.join(d, real)
    if not found:
        return [(name, path)] if os.path.isfile(path) else []
    return [(WEIGHTS[w][1], p) for w, p in sorted(found.items(), key=lambda kv: WEIGHTS[kv[0]][0])]
