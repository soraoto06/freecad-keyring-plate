"""日本のナンバープレートのレイアウト計算(FreeCAD非依存)。
座標は実寸 330x165mm のプレート左下を原点とした mm。縮尺は後で掛ける。"""

# 種別ごとの (地色, 文字色)
PLATE_COLORS = {
    "private": ("#FFFFFF", "#1E7A46"),        # 自家用 白地緑字
    "kei_private": ("#F5C400", "#111111"),    # 軽自家用 黄地黒字
    "business": ("#1E7A46", "#FFFFFF"),       # 事業用 緑地白字
    "kei_business": ("#111111", "#F5C400"),   # 軽事業用 黒地黄字
}

PLATE_W, PLATE_H = 330.0, 165.0
CORNER_R = 10.0
HOLE_MARGIN = 3.0  # キーリング穴の中心の、角丸の始まりからの距離(mm, 縮尺をかけた後)。小さいほど穴が角に寄る

# 文字ブロックの枠 (x0, y0, x1, y1, 基準文字)。
# 文字の高さは枠の高さに合わせ、基準文字(数字は"0"、漢字・かなは"品")の高さで統一する。
# 国交省PDFには寸法の記載がなく、実物写真の比率から推定した値(公式寸法ではない)。
BOXES = {
    "region": (64.0, 106.0, 154.0, 140.0, "品"),
    "class": (164.0, 106.0, 262.0, 140.0, "0"),
    "kana": (24.0, 36.0, 82.0, 70.0, "品"),
    "number": (92.0, 16.0, 312.0, 92.0, "0"),
}

UPPER_GAP = BOXES["class"][0] - BOXES["region"][2]  # 地名と分類番号のすき間


def upper_row_boxes(region_w, class_w):
    """上の段(地名・分類番号)を1つのまとまりとしてプレートの左右中央に置いた枠を返す。
    region_w, class_w は BOXES の枠に収めたときの実際の文字幅(mm)。0 の項目は元の枠のまま。
    地名が枠いっぱいで分類番号が短いときなどに、段全体が片側に寄るのを防ぐ。"""
    r, c = BOXES["region"], BOXES["class"]
    if region_w <= 0 or class_w <= 0:
        return {"region": r, "class": c}
    x = (PLATE_W - (region_w + UPPER_GAP + class_w)) / 2
    xc = x + region_w + UPPER_GAP
    return {"region": (x, r[1], x + region_w, r[3], r[4]),
            "class": (xc, c[1], xc + class_w, c[3], c[4])}


# 裏面の文字枠。裏返して見たときの座標で定義する(作成時に左右反転する)。
# (x0, y0, x1, y1)。基準文字は文字列から自動で決める。
# 右上にキーリング穴があるので、上に来る枠は右端を短くしてある。
# 小さい文字を上に置く場合 / 下に置く場合
BACK_BOXES_BY_SMALL = {
    "top": {"small": (30.0, 106.0, 282.0, 140.0), "big": (24.0, 16.0, 312.0, 92.0)},
    "bottom": {"small": (24.0, 16.0, 312.0, 50.0), "big": (30.0, 64.0, 282.0, 140.0)},
}


def back_boxes(small_pos="top"):
    """裏面の文字枠 {"small": 枠, "big": 枠}。small_pos は小さい文字を置く位置("top" か "bottom")。"""
    return BACK_BOXES_BY_SMALL[small_pos]


MIN_ASPECT = 0.7  # 幅が足りないとき、文字を横に潰してよい限度(元の幅に対する比)。これ以上は高さも縮める


def fit_scales(s, natural_w, box_w):
    """枠の幅に収まる (横の倍率, 縦の倍率) を返す。s は高さから決めた倍率、natural_w は倍率1での文字列の幅。
    収まらなければまず横だけ縮め、MIN_ASPECT を下回るなら縦も同じ比率で縮めて字の形を保つ。"""
    sx = min(s, box_w / natural_w)
    if sx < s * MIN_ASPECT:
        k = box_w / (natural_w * s * MIN_ASPECT)  # 縦横を同じ比率で縮めて、潰れ具合を限度に止める
        s *= k
        sx = s * MIN_ASPECT
    return sx, s


def ref_char(text: str) -> str:
    """高さの基準にする文字。英数字だけなら "0"、日本語が混じれば "品"。"""
    return "0" if text.isascii() else "品"


def format_number(n: str) -> str:
    """一連指定番号を整える。4桁なら '12-34'、3桁以下は右詰めで空きを '・' で埋め、ハイフンは付けない
    ('12' -> '・・12'、'1' -> '・・・1')。ハイフンや '・' を含む入力はそのまま使う。"""
    n = n.strip()
    if "-" in n or "・" in n:
        return n
    if len(n) >= 4:
        return n[:2] + "-" + n[2:]
    return n.rjust(4, "・")
