"""FreeCAD GUI: 入力ダイアログとコマンド登録。"""
import os
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui, QtCore

from jpplate import layout as L
from jpplate.build import build_plate
from jpplate.fontweight import weight_variants
from jpplate import presets

# 日本語フォントの候補(見つかった最初のものを既定にする)
_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_WIN_USER_FONTS = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")
FONT_CANDIDATES = (
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
    os.path.join(_WIN_FONTS, "YuGothM.ttc"),         # 游ゴシック Medium
    os.path.join(_WIN_FONTS, "BIZ-UDGothicR.ttc"),   # BIZ UDゴシック
    os.path.join(_WIN_FONTS, "meiryo.ttc"),          # メイリオ
    os.path.join(_WIN_FONTS, "msgothic.ttc"),        # MS ゴシック
    "/System/Library/Fonts/ヒラギノ角ゴシック W5.ttc",
)


def _default_font():
    for p in FONT_CANDIDATES:
        if os.path.isfile(p):
            return p
    return FONT_CANDIDATES[0]


DEFAULT_FONT = _default_font()
# 3MF の既定の出力先(Documents 直下に専用フォルダを作って入れる)
DEFAULT_OUTDIR = os.path.normpath(os.path.join(os.path.expanduser("~"), "Documents", "JpPlate"))


def _font_dir(current):
    """フォント選択ダイアログの開始フォルダ。今のパスのフォルダが無ければ OS のフォントフォルダ。"""
    d = os.path.dirname(current or "")
    if d and os.path.isdir(d):
        return d
    for d in (_WIN_FONTS, "/usr/share/fonts", "/System/Library/Fonts"):
        if os.path.isdir(d):
            return d
    return os.path.expanduser("~")


def _pick_font_file(parent, current):
    """フォントファイルを選ぶ。Windows 標準のダイアログは Fonts フォルダを特殊な
    一覧表示にしてファイルを選べないため、Qt 自前のダイアログを使う。"""
    path, _ = QtGui.QFileDialog.getOpenFileName(
        parent, "フォントファイル", _font_dir(current),
        "フォント (*.ttf *.otf *.ttc *.TTF *.OTF *.TTC)",
        options=QtGui.QFileDialog.DontUseNativeDialog)
    return os.path.normpath(path) if path else ""


class FontField(QtGui.QWidget):
    """フォントのパス欄 + 太さの選択 + 「選ぶ...」ボタン。
    太さは同じ書体の太さ違いのファイルに切り替える(fontweight.weight_variants)。
    fallback を渡すと、空欄のときはそのフォントの太さ違いを候補に出す(項目ごとのフォント用)。"""

    def __init__(self, text="", placeholder="", fallback=None):
        super().__init__()
        self.fallback = fallback
        self.edit = QtGui.QLineEdit(text)
        if placeholder:
            self.edit.setPlaceholderText(placeholder)
        self.edit.setMinimumWidth(150)
        self.weight = QtGui.QComboBox()
        self.weight.setToolTip("同じ書体の太さ違いのフォントファイルに切り替えます")
        btn = QtGui.QPushButton("選ぶ...")
        btn.clicked.connect(self._browse)
        lay = QtGui.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.weight)
        lay.addWidget(btn)
        self.edit.textChanged.connect(self._refresh_weights)
        if fallback is not None:
            fallback.edit.textChanged.connect(self._refresh_weights)
        self.weight.activated.connect(self._weight_chosen)
        self._refresh_weights()

    def text(self):
        return self.edit.text()

    def setText(self, t):
        self.edit.setText(t)

    def _refresh_weights(self):
        path = self.edit.text().strip()
        follow = not path and self.fallback is not None  # 空欄: 共通フォントの太さ違いを出す
        variants = weight_variants(self.fallback.text().strip() if follow else path)
        key = lambda q: os.path.normcase(os.path.normpath(q))
        self.weight.blockSignals(True)
        self.weight.clear()
        idx = 0
        if follow:
            self.weight.addItem("共通と同じ", "")
        for label, q in variants:
            self.weight.addItem(label, q)
            if path and key(q) == key(path):
                idx = self.weight.count() - 1
        if self.weight.count() == 0:
            self.weight.addItem("太さ -", "")
        self.weight.setCurrentIndex(idx)
        self.weight.setEnabled(len(variants) >= 2)
        self.weight.blockSignals(False)

    def _weight_chosen(self, i):
        self.edit.setText(self.weight.itemData(i) or "")

    def _browse(self):
        start = self.edit.text().strip() or (self.fallback.text() if self.fallback else "")
        path = _pick_font_file(self, start)
        if path:
            self.edit.setText(path)


def _preset_path():
    """プリセットの保存先(FreeCAD のユーザーデータフォルダの下)。"""
    try:
        base = App.getUserAppDataDir()
    except Exception:
        base = os.path.expanduser("~")
    return os.path.join(base, "JpPlate", "presets.json")


class PresetBar(QtGui.QWidget):
    """設定値のプリセットの選択・保存・削除。fields は {項目名: ウィジェット}(文字そのものは含めない)。
    選ぶとすぐ反映する。フォントを先に反映するため、fields は共通フォント → 個別フォントの順に並べる。"""

    def __init__(self, kind, fields):
        super().__init__()
        self.kind, self.fields = kind, fields
        self.combo = QtGui.QComboBox()
        self.combo.setMinimumWidth(120)
        self.save_btn = QtGui.QPushButton("保存...")
        self.del_btn = QtGui.QPushButton("削除")
        lay = QtGui.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.combo, 1)
        lay.addWidget(self.save_btn)
        lay.addWidget(self.del_btn)
        self.combo.activated.connect(self._chosen)
        self.save_btn.clicked.connect(self._save)
        self.del_btn.clicked.connect(self._delete)
        self.reload()

    def reload(self, select=""):
        names = sorted(presets.load(_preset_path(), self.kind))
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem("(選ぶと設定を読み込みます)", "")
        for n in names:
            self.combo.addItem(n, n)
        self.combo.setCurrentIndex(max(0, self.combo.findData(select)) if select else 0)
        self.combo.blockSignals(False)
        self.del_btn.setEnabled(bool(names))

    @staticmethod
    def _get(w):
        if isinstance(w, FontField):
            return w.text()
        if isinstance(w, QtGui.QCheckBox):
            return w.isChecked()
        if isinstance(w, (QtGui.QSpinBox, QtGui.QDoubleSpinBox)):
            return w.value()
        if isinstance(w, QtGui.QComboBox):
            d = w.itemData(w.currentIndex())
            return d if d is not None else w.currentIndex()  # データ付きはデータ、無ければ番号
        return w.text()

    @staticmethod
    def _set(w, v):
        if isinstance(w, FontField):
            w.setText(str(v))
        elif isinstance(w, QtGui.QCheckBox):
            w.setChecked(bool(v))
        elif isinstance(w, (QtGui.QSpinBox, QtGui.QDoubleSpinBox)):
            w.setValue(v)
        elif isinstance(w, QtGui.QComboBox):
            i = v if isinstance(v, int) and not isinstance(v, bool) else w.findData(v)
            if 0 <= i < w.count():
                w.setCurrentIndex(i)
        else:
            w.setText(str(v))

    def collect(self):
        return {k: self._get(w) for k, w in self.fields.items()}

    def restore(self, values):
        for k, w in self.fields.items():  # 項目が無い・値が合わないものは飛ばす
            if k in values:
                try:
                    self._set(w, values[k])
                except (TypeError, ValueError):
                    pass

    def _chosen(self, i):
        name = self.combo.itemData(i)
        if name:
            self.restore(presets.load(_preset_path(), self.kind).get(name, {}))

    def _save(self):
        name, ok = QtGui.QInputDialog.getText(self, "プリセットの保存", "プリセット名:",
                                              QtGui.QLineEdit.Normal, self.combo.itemData(self.combo.currentIndex()) or "")
        name = name.strip()
        if not ok or not name:
            return
        if name in presets.load(_preset_path(), self.kind):
            ans = QtGui.QMessageBox.question(self, "上書き", "「%s」を上書きしますか?" % name,
                                             QtGui.QMessageBox.Yes | QtGui.QMessageBox.No)
            if ans != QtGui.QMessageBox.Yes:
                return
        try:
            presets.save(_preset_path(), self.kind, name, self.collect())
        except OSError as e:
            QtGui.QMessageBox.critical(self, "エラー", "プリセットを保存できません:\n%s" % e)
            return
        self.reload(name)

    def _delete(self):
        name = self.combo.itemData(self.combo.currentIndex())
        if not name:
            return
        ans = QtGui.QMessageBox.question(self, "削除", "プリセット「%s」を削除しますか?" % name,
                                         QtGui.QMessageBox.Yes | QtGui.QMessageBox.No)
        if ans == QtGui.QMessageBox.Yes:
            presets.delete(_preset_path(), self.kind, name)
            self.reload()


def _check_fonts(paths):
    """存在しないフォントがあれば分かりやすいエラーにする。"""
    missing = sorted({p for p in paths if p and not os.path.isfile(p)})
    if missing:
        raise RuntimeError("フォントファイルが見つかりません:\n" + "\n".join(missing)
                           + "\n\n「選ぶ...」から日本語フォント(例: C:\\Windows\\Fonts\\YuGothM.ttc)を指定してください。")
TYPES = [("自家用(白地・緑字)", "private"), ("軽自家用(黄地・黒字)", "kei_private"),
         ("事業用(緑地・白字)", "business"), ("軽事業用(黒地・黄字)", "kei_business")]


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _scrolled_form(dlg, root):
    """左側の入力フォームをスクロール領域に入れ、OK/Cancel は領域の外(常に見える位置)に置く。"""
    f = QtGui.QFormLayout()
    box = QtGui.QWidget()
    box.setLayout(f)
    scroll = QtGui.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QtGui.QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
    scroll.setWidget(box)
    left = QtGui.QVBoxLayout()
    left.addWidget(scroll)
    root.addLayout(left)
    dlg._left, dlg._scroll, dlg._box = left, scroll, box
    return f


def _fit_dialog(dlg):
    """フォーム全体が収まればそのままの高さ、画面に収まらなければ画面の約85%にしてスクロールさせる。"""
    box, scroll = dlg._box, dlg._scroll
    scroll.setMinimumWidth(box.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4)
    want = box.sizeHint().height() + 70
    try:
        avail = QtGui.QApplication.primaryScreen().availableGeometry().height()
    except Exception:
        avail = 900
    dlg.resize(dlg.sizeHint().width(), min(want, int(avail * 0.85)))


def _add_details(dlg, f):
    """フォーム f に「詳細な設定」の折りたたみ行を足し、中身を入れる QFormLayout を返す。"""
    dlg.details_btn = QtGui.QToolButton()
    dlg.details_btn.setText("詳細な設定")
    dlg.details_btn.setCheckable(True)
    dlg.details_btn.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
    dlg.details_btn.setArrowType(QtCore.Qt.RightArrow)
    dlg.details_btn.setStyleSheet("QToolButton { border: none; font-weight: bold; }")
    dlg.details = QtGui.QWidget()
    dlg.details.setVisible(False)
    fd = QtGui.QFormLayout(dlg.details)
    fd.setContentsMargins(12, 0, 0, 0)
    dlg.details_btn.toggled.connect(lambda on: _toggle_details(dlg, on))
    f.addRow(dlg.details_btn)
    f.addRow(dlg.details)
    return fd


def _toggle_details(dlg, on):
    dlg.details.setVisible(on)
    dlg.details_btn.setArrowType(QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow)
    dlg._box.layout().activate()
    # 開いたときに入力欄が切れないよう、左の幅と高さを合わせ直す
    sb = dlg._scroll.verticalScrollBar().sizeHint().width() + 4
    dlg._scroll.setMinimumWidth(dlg._box.sizeHint().width() + sb)
    try:
        avail = QtGui.QApplication.primaryScreen().availableGeometry().height()
    except Exception:
        avail = 900
    want_h = min(dlg._box.sizeHint().height() + 70, int(avail * 0.85))
    dlg.resize(max(dlg.width(), dlg.sizeHint().width()), max(dlg.height(), want_h) if on else dlg.height())


L_DOT = "・"


def fmt_len(mm):
    """長さ(mm)を FreeCAD の単位系・小数桁の設定どおりの文字列にする(取れなければ mm 表記)。"""
    try:
        return App.Units.Quantity(float(mm), "mm").UserString
    except Exception:
        return "%.2f mm" % mm


def draw_dim(p, a, b, off, label, vertical=False):
    """a-b 間の寸法線。off(画面px)だけずらした位置に引き、文字を外側に置く。"""
    a2, b2 = a + off, b + off
    p.save()
    p.setBrush(QtCore.Qt.NoBrush)
    p.setPen(QtGui.QPen(QtGui.QColor("#555"), 1))
    p.drawLine(a, a2 + off * 0.15)      # 補助線
    p.drawLine(b, b2 + off * 0.15)
    p.drawLine(a2, b2)
    ux, uy = b2.x() - a2.x(), b2.y() - a2.y()
    n = (ux * ux + uy * uy) ** 0.5 or 1.0
    ux, uy = ux / n, uy / n
    for tip, sgn in ((a2, 1), (b2, -1)):  # 矢印
        bx, by = tip.x() + sgn * ux * 7, tip.y() + sgn * uy * 7
        p.drawLine(tip, QtCore.QPointF(bx - sgn * uy * 3, by + sgn * ux * 3))
        p.drawLine(tip, QtCore.QPointF(bx + sgn * uy * 3, by - sgn * ux * 3))
    ol = (off.x() ** 2 + off.y() ** 2) ** 0.5 or 1.0
    mid = (a2 + b2) / 2 + off * (9.0 / ol)
    p.translate(mid)
    if vertical:
        p.rotate(-90)
    p.setPen(QtGui.QColor("#333"))
    p.drawText(QtCore.QRectF(-60, -8, 120, 16), QtCore.Qt.AlignCenter, label)
    p.restore()

# ナンバープレートで個別にフォントを選べる項目(キーは build.pick_font と共通)
FONT_ITEMS = (("region", "地名"), ("class", "分類番号"), ("kana", "ひらがな"),
              ("number", "数字"), ("back_small", "裏面 小さい文字"), ("back_big", "裏面 大きい文字"))


class PlatePreview(QtGui.QWidget):
    """入力内容を表面・裏面で簡易表示する。配置の計算は build.text_shape と同じ考え方。"""

    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        self.setMinimumSize(520, 590)
        self._raw_cache = {}

    def _raw(self, path):
        """フォントファイルそのものを読み込む(書体名で探すと太さ違いの区別が付かないため)。"""
        if path not in self._raw_cache:
            raw = QtGui.QRawFont(path, 100) if os.path.isfile(path) else None
            self._raw_cache[path] = raw if raw is not None and raw.isValid() else None
        return self._raw_cache[path]

    @staticmethod
    def _glyphs(raw, text):
        """文字ごとの (字形パス, 送り幅)。"""
        idx = raw.glyphIndexesForString(text)
        adv = raw.advancesForGlyphIndexes(idx)
        return [(raw.pathForGlyph(g), a.x()) for g, a in zip(idx, adv)]

    @classmethod
    def _path(cls, font, text, dots=False):
        """font は QRawFont。「・」は dots=True のとき数字と同じ幅のマスの中央に小さな丸を置く
        (build.py と同じ考え方)。"""
        pth = QtGui.QPainterPath()
        zb = None
        if dots and L_DOT in text:
            zb = cls._glyphs(font, "0")[0][0].boundingRect()
        x = 0.0
        for ch in text:
            gp, adv = cls._glyphs(font, "0" if (zb is not None and ch == L_DOT) else ch)[0]
            if zb is not None and ch == L_DOT:
                r = zb.height() * 0.14 / 2
                pth.addEllipse(QtCore.QPointF(x + adv / 2, zb.center().y()), r, r)
            else:
                gp.translate(x, 0)
                pth.addPath(gp)
            x += adv
        return pth

    def _fit(self, font, text, box, k, rect, H, dots=False):
        """box(プレート座標, y上向き)に収まる文字パスを画面座標で返す。"""
        x0, y0, x1, y1 = box[:4]
        ref = box[4] if len(box) > 4 else L.ref_char(text)
        pth = self._path(font, text, dots)
        bb = pth.boundingRect()
        rb = self._path(font, ref).boundingRect()
        if bb.width() <= 0 or rb.height() <= 0:
            return None
        bw, bh = (x1 - x0) * k, (y1 - y0) * k
        s = bh / rb.height()
        ref_mid = rb.center().y()
        lo, hi = (bb.top() - ref_mid) * s, (bb.bottom() - ref_mid) * s
        if lo < -bh / 2 - bh * 0.02 or hi > bh / 2 + bh * 0.02:
            s = bh / bb.height()
            ref_mid = bb.center().y()
        sx, s = L.fit_scales(s, bb.width(), bw)
        cx = rect.x() + (x0 + x1) / 2 * k
        cy = rect.y() + (H - (y0 + y1) / 2) * k
        tr = QtGui.QTransform()
        tr.translate(cx, cy)
        tr.scale(sx, s)
        tr.translate(-bb.center().x(), -ref_mid)
        return tr.map(pth)

    def _font(self, key):
        return self._raw(self.dlg.font_for(key))

    def _center_upper_row(self, items, k, rect, H):
        """地名・分類番号を実際の幅で測り、まとめて左右中央に置いた枠に差し替える(build.py と同じ)。"""
        widths = {}
        for key, text, box in items:
            if key in ("region", "class"):
                font, t = self._font(key), text.strip()
                pth = self._fit(font, t, box, k, rect, H) if font is not None and t else None
                widths[key] = pth.boundingRect().width() / k if pth is not None else 0.0
        if len(widths) < 2:
            return items
        boxes = L.upper_row_boxes(widths["region"], widths["class"])
        return [(key, text, boxes.get(key, box)) for key, text, box in items]

    def _draw_plate(self, p, rect, items, bg, fg, back):
        W, H = L.PLATE_W, L.PLATE_H
        k = rect.width() / W
        p.setPen(QtGui.QPen(QtGui.QColor("#888"), 1))
        p.setBrush(QtGui.QColor(bg))
        p.drawRoundedRect(rect, L.CORNER_R * k, L.CORNER_R * k)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(fg))
        bad = False
        if not back:
            items = self._center_upper_row(items, k, rect, H)
        for key, text, box in items:
            if not text.strip():
                continue
            font = self._font(key)
            if font is None:
                bad = True
                continue
            path = self._fit(font, text.strip(), box, k, rect, H, box is L.BOXES["number"])
            if path is not None:
                p.drawPath(path)
        if bad:
            p.setPen(QtGui.QColor("#c00"))
            p.drawText(rect, QtCore.Qt.AlignCenter, "フォントファイルを読み込めません")
            p.setPen(QtCore.Qt.NoPen)
        # キーリング穴(裏面は左右反転して見えるので右上)
        d = self.dlg.hole_d.value()
        if d > 0:
            sc = self.dlg.scale.value()
            hx = L.CORNER_R + L.HOLE_MARGIN / sc
            hy = H - L.CORNER_R - L.HOLE_MARGIN / sc + 2
            if back:
                hx = W - hx
            p.setBrush(QtGui.QColor("#dddddd"))
            p.setPen(QtGui.QPen(QtGui.QColor("#888"), 1))
            r = d / 2 / sc * k
            p.drawEllipse(QtCore.QPointF(rect.x() + hx * k, rect.y() + (H - hy) * k), r, r)

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        d = self.dlg
        bg, fg = L.PLATE_COLORS[TYPES[d.type.currentIndex()][1]]
        w = self.width() - 20 - 64          # 右に高さの寸法を置く余白
        h = w * L.PLATE_H / L.PLATE_W
        gap = 56                            # 幅の寸法を置く余白
        top = QtCore.QRectF(10, 24, w, h)
        bot = QtCore.QRectF(10, 24 + h + gap, w, h)
        p.setPen(QtGui.QColor("#555"))
        p.drawText(10, 16, "表面")
        p.drawText(10, int(bot.top()) - 8, "裏面(裏返して見た向き)")
        sc = d.scale.value()
        hd = d.hole_d.value()
        info = ("穴 \u2300" + fmt_len(hd)) if hd > 0 else "穴なし"
        p.drawText(QtCore.QRectF(10, 4, self.width() - 20, 16), QtCore.Qt.AlignRight,
                   info + "  /  地の厚み " + fmt_len(d.base_t.value()))
        for r in (top, bot):
            draw_dim(p, r.bottomLeft(), r.bottomRight(), QtCore.QPointF(0, 12), fmt_len(L.PLATE_W * sc))
            draw_dim(p, r.bottomRight(), r.topRight(), QtCore.QPointF(14, 0), fmt_len(L.PLATE_H * sc), True)
        front = [("region", d.region.text(), L.BOXES["region"]),
                 ("class", d.cls.text(), L.BOXES["class"]),
                 ("kana", d.kana.text(), L.BOXES["kana"]),
                 ("number", L.format_number(d.number.text()), L.BOXES["number"])]
        self._draw_plate(p, top, front, bg, fg, False)
        boxes = L.back_boxes(d.back_small_pos())
        back = [("back_small", d.b_top.text(), boxes["small"]),
                ("back_big", d.b_big.text(), boxes["big"])]
        self._draw_plate(p, bot, back, bg, fg, True)
        p.end()


class PlateDialog(QtGui.QDialog):
    def __init__(self):
        super().__init__(Gui.getMainWindow())
        self.setWindowTitle("日本ナンバープレート作成")
        root = QtGui.QHBoxLayout(self)
        f = _scrolled_form(self, root)
        self.type = QtGui.QComboBox()
        for label, _ in TYPES:
            self.type.addItem(label)
        self.region = QtGui.QLineEdit("品川")
        self.cls = QtGui.QLineEdit("300")
        self.kana = QtGui.QLineEdit("あ")
        self.number = QtGui.QLineEdit("1234")
        self.scale = self._spin(0.15, 0.05, 1.0, 0.05, 2)
        self.base_t = self._spin(4.0, 0.4, 10, 0.2, 1)
        self.text_t = self._spin(0.4, 0.2, 5, 0.2, 1)
        self.hole_d = self._spin(4.0, 0, 20, 0.5, 1)
        self.b_top = QtGui.QLineEdit()
        self.b_big = QtGui.QLineEdit()
        self.back_t = self._spin(0.4, 0.2, 5, 0.2, 1)
        self.back_pos = QtGui.QComboBox()
        self.back_pos.addItem("小さい文字が上")
        self.back_pos.addItem("小さい文字が下")
        self.font = FontField(DEFAULT_FONT)
        self.export = QtGui.QCheckBox("3MFも書き出す")
        self.export.setChecked(True)
        self.outdir = QtGui.QLineEdit(DEFAULT_OUTDIR)
        # 基本項目(常に表示)
        for name, w in (("種別", self.type), ("地名", self.region), ("分類番号", self.cls),
                        ("ひらがな", self.kana), ("数字", self.number), ("縮尺", self.scale)):
            f.addRow(name, w)
        f.addRow("フォント(共通)", self.font)

        # 詳細な設定(折りたたみ)
        fd = _add_details(self, f)
        for name, w in (("地の厚み(mm)", self.base_t),
                        ("文字の高さ(mm)", self.text_t), ("穴の直径(mm, 0で無し)", self.hole_d),
                        ("裏面 小さい文字  例:ロードスター", self.b_top),
                        ("裏面 大きい文字  例:ND5RC", self.b_big),
                        ("裏面の配置", self.back_pos),
                        ("裏面の文字の深さ(mm)", self.back_t)):
            fd.addRow(name, w)
        # 項目ごとのフォント(空欄なら共通フォントを使う)
        self.item_fonts = {}
        for key, label in FONT_ITEMS:
            ff = FontField(placeholder="空欄 = 共通フォント", fallback=self.font)
            fd.addRow("フォント: " + label, ff)
            self.item_fonts[key] = ff
        fd.addRow("", self.export)
        fd.addRow("出力フォルダ", self.outdir)
        bb = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self._left.addWidget(bb)
        self.preview = PlatePreview(self)
        root.addWidget(self.preview)
        for w in (self.region, self.cls, self.kana, self.number, self.b_top, self.b_big, self.font.edit,
                  *(ff.edit for ff in self.item_fonts.values())):
            w.textChanged.connect(self.preview.update)
        for w in (self.scale, self.hole_d, self.base_t):
            w.valueChanged.connect(self.preview.update)
        self.type.currentIndexChanged.connect(self.preview.update)
        self.back_pos.currentIndexChanged.connect(self.preview.update)
        # 文字が空の項目は、フォント欄をグレーアウトする
        self._font_inputs = {"region": self.region, "class": self.cls, "kana": self.kana,
                             "number": self.number, "back_small": self.b_top, "back_big": self.b_big}
        for w in self._font_inputs.values():
            w.textChanged.connect(self._update_font_enabled)
        self._update_font_enabled()
        fields = {"type": self.type, "scale": self.scale, "base_t": self.base_t, "text_t": self.text_t,
                  "hole_d": self.hole_d, "back_t": self.back_t, "back_pos": self.back_pos,
                  "font": self.font}
        fields.update({"font_" + k: ff for k, ff in self.item_fonts.items()})
        fields.update({"export": self.export, "outdir": self.outdir})
        self.presets = PresetBar("plate", fields)
        f.insertRow(0, "プリセット", self.presets)

    def _update_font_enabled(self):
        for key, w in self._font_inputs.items():
            self.item_fonts[key].setEnabled(bool(w.text().strip()))

    def back_small_pos(self):
        return "top" if self.back_pos.currentIndex() == 0 else "bottom"

    def font_for(self, key):
        """項目 key のフォントパス(個別指定が空、または項目が無効(文字が空)なら共通フォント)。"""
        ff = self.item_fonts[key]
        return (ff.text().strip() if ff.isEnabled() else "") or self.font.text()

    def fonts(self):
        d = {k: (e.text().strip() if e.isEnabled() else "") for k, e in self.item_fonts.items()}
        d["default"] = self.font.text()
        return d

    @staticmethod
    def _spin(v, lo, hi, step, dec):
        s = QtGui.QDoubleSpinBox()
        s.setDecimals(dec); s.setRange(lo, hi); s.setSingleStep(step); s.setValue(v)
        return s


def create_plate():
    dlg = PlateDialog()
    _fit_dialog(dlg)
    if not dlg.exec_():
        return
    ptype = TYPES[dlg.type.currentIndex()][1]
    try:
        _check_fonts(dlg.fonts().values())
        base, text, back_text = build_plate(dlg.region.text(), dlg.cls.text(), dlg.kana.text(),
                                 dlg.number.text(), dlg.fonts(),
                                 scale=dlg.scale.value(), base_t=dlg.base_t.value(),
                                 text_t=dlg.text_t.value(), hole_d=dlg.hole_d.value(),
                                 back=(dlg.b_top.text(), dlg.b_big.text()),
                                 back_t=dlg.back_t.value(), back_small=dlg.back_small_pos())
    except Exception as e:
        QtGui.QMessageBox.critical(Gui.getMainWindow(), "エラー", str(e))
        return
    doc = App.ActiveDocument or App.newDocument("Plate")
    bg, fg = L.PLATE_COLORS[ptype]
    objs = []
    for name, sh, col in (("Base", base, bg), ("Text", text, fg), ("BackText", back_text, fg)):
        if sh is None:
            continue
        o = doc.addObject("Part::Feature", name)
        o.Shape = sh
        o.ViewObject.ShapeColor = _rgb(col)
        objs.append(o)
    doc.recompute()
    Gui.SendMsgToActiveView("ViewFit")
    if dlg.export.isChecked():
        from jpplate.build import shape_to_mesh
        from jpplate.export3mf import write_3mf
        os.makedirs(dlg.outdir.text(), exist_ok=True)
        path = os.path.join(dlg.outdir.text(), "plate_%s%s.3mf" % (dlg.region.text(), dlg.number.text()))
        parts = [("Base", *shape_to_mesh(base), 1), ("Text", *shape_to_mesh(text), 2)]
        if back_text is not None:
            parts.append(("BackText", *shape_to_mesh(back_text), 2))
        write_3mf(path, "plate", parts)
        App.Console.PrintMessage("3MF: %s\n" % path)


class _Create:
    def GetResources(self):
        return {"MenuText": "ナンバープレートを作成", "ToolTip": "ダイアログから作成"}

    def Activated(self):
        create_plate()

    def IsActive(self):
        return True


Gui.addCommand("JpPlate_Create", _Create())


# ================= ネームプレート =================
from jpplate import nameplate as NP

COLORS = [("白", "#FFFFFF"), ("黒", "#222222"), ("赤", "#D32F2F"), ("青", "#1976D2"),
          ("緑", "#2E7D32"), ("黄", "#F5C400"), ("オレンジ", "#F57C00"), ("ピンク", "#E91E8C"),
          ("灰", "#9E9E9E")]


class NamePreview(QtGui.QWidget):
    """plan_nameplate の結果(実際の形状)をそのまま描画する。"""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(460, 360)
        self.data = None
        self.error = ""
        self.bg = self.fg = "#FFFFFF"

    def set_plan(self, plan, bg, fg):
        self.error = ""
        self.bg, self.fg = bg, fg
        self.data = {
            "outline": NP.shape_polygons(plan["outline"]),
            "text": NP.shape_polygons(plan["text"]),
            "rim": NP.shape_polygons(plan["rim"]) if plan["rim"] else [],
            "hole": plan["hole"], "bbox": plan["outline"].BoundBox,
        }
        self.update()

    def set_error(self, msg):
        self.data, self.error = None, msg
        self.update()

    @staticmethod
    def _path(polys, tf):
        path = QtGui.QPainterPath()
        path.setFillRule(QtCore.Qt.OddEvenFill)
        for poly in polys:
            pts = [tf(x, y) for x, y in poly]
            path.addPolygon(QtGui.QPolygonF(pts))
            path.closeSubpath()
        return path

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        if self.data is None:
            p.setPen(QtGui.QColor("#c00"))
            p.drawText(self.rect().adjusted(12, 12, -12, -12),
                       QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, self.error or "プレビュー")
            p.end()
            return
        bb = self.data["bbox"]
        pad = 14
        mr, mb, mt = 56, 34, 22             # 寸法を置く余白(右・下・上)
        aw, ah = self.width() - pad - mr, self.height() - mt - mb
        k = min(aw / bb.XLength, ah / bb.YLength)
        ox = pad + (aw - bb.XLength * k) / 2 - bb.XMin * k
        oy = mt + (ah + bb.YLength * k) / 2 + bb.YMin * k
        tf = lambda x, y: QtCore.QPointF(ox + x * k, oy - y * k)
        p.setPen(QtGui.QPen(QtGui.QColor("#888"), 1))
        p.setBrush(QtGui.QColor(self.bg))
        p.drawPath(self._path(self.data["outline"], tf))
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(self.fg))
        p.drawPath(self._path(self.data["rim"], tf))
        p.drawPath(self._path(self.data["text"], tf))
        if self.data["hole"]:
            x, y, r = self.data["hole"]
            p.setBrush(QtGui.QColor("#dddddd"))
            p.setPen(QtGui.QPen(QtGui.QColor("#888"), 1))
            p.drawEllipse(tf(x, y), r * k, r * k)
            p.setPen(QtGui.QColor("#555"))
            p.drawText(QtCore.QRectF(0, 4, self.width() - 8, 16), QtCore.Qt.AlignRight,
                       "穴 \u2300" + fmt_len(2 * r))
        x0, x1 = bb.XMin, bb.XMax
        y0, y1 = bb.YMin, bb.YMax
        draw_dim(p, tf(x0, y0), tf(x1, y0), QtCore.QPointF(0, 12), fmt_len(bb.XLength))
        draw_dim(p, tf(x1, y0), tf(x1, y1), QtCore.QPointF(14, 0), fmt_len(bb.YLength), True)
        p.end()


class NamePlateDialog(QtGui.QDialog):
    def __init__(self, sel_shape):
        super().__init__(Gui.getMainWindow())
        self.setWindowTitle("ネームプレート作成")
        self.sel_shape = sel_shape
        root = QtGui.QHBoxLayout(self)
        f = _scrolled_form(self, root)
        self.lines = QtGui.QPlainTextEdit("Taro Yamada\n山田太郎")
        self.lines.setFixedHeight(64)
        self.kind = QtGui.QComboBox()
        for k in NP.SHAPE_KINDS:
            self.kind.addItem(NP.SHAPE_LABELS[k], k)
        self.auto = QtGui.QCheckBox("文字からサイズを自動決定")
        self.auto.setChecked(True)
        self.plate_w = PlateDialog._spin(60, 5, 300, 1, 1)
        self.plate_h = PlateDialog._spin(20, 5, 300, 1, 1)
        self.text_h = PlateDialog._spin(8, 2, 40, 0.5, 1)
        self.margin = PlateDialog._spin(2.5, 0.5, 20, 0.5, 1)
        self.corner = PlateDialog._spin(3, 0, 50, 0.5, 1)
        self.sides = QtGui.QSpinBox(); self.sides.setRange(3, 16); self.sides.setValue(6)
        self.chamfer = PlateDialog._spin(3, 0.5, 30, 0.5, 1)
        self.points = QtGui.QPlainTextEdit("0,0\n60,0\n70,12\n60,24\n0,24\n8,12")
        self.points.setFixedHeight(80)
        self.base_t = PlateDialog._spin(2.0, 0.4, 10, 0.2, 1)
        self.text_t = PlateDialog._spin(0.8, 0.2, 5, 0.2, 1)
        self.rim_w = PlateDialog._spin(0, 0, 10, 0.2, 1)
        self.hole_d = PlateDialog._spin(4, 0, 20, 0.5, 1)
        self.hole_side = QtGui.QComboBox()
        for label, key in (("左", "left"), ("右", "right"), ("上", "top"), ("なし", "none")):
            self.hole_side.addItem(label, key)
        self.ear = QtGui.QCheckBox("穴の周りに耳(タブ)を付ける")
        self.ear.setChecked(True)
        self.c_base = QtGui.QComboBox(); self.c_text = QtGui.QComboBox()
        for label, col in COLORS:
            self.c_base.addItem(label, col); self.c_text.addItem(label, col)
        self.c_base.setCurrentIndex(0); self.c_text.setCurrentIndex(1)
        self.font = FontField(DEFAULT_FONT)
        self.export = QtGui.QCheckBox("3MFも書き出す"); self.export.setChecked(True)
        self.outdir = QtGui.QLineEdit(DEFAULT_OUTDIR)
        # 基本項目(常に表示)
        f.addRow("文字(1行1段)", self.lines)
        f.addRow("形", self.kind)
        f.addRow("", self.auto)
        f.addRow("フォント", self.font)

        # 詳細な設定(折りたたみ)
        fd = _add_details(self, f)
        for name, w in (("幅(mm)", self.plate_w), ("高さ(mm)", self.plate_h),
                        ("自動時の文字の高さ(mm)", self.text_h), ("余白(mm)", self.margin),
                        ("角丸の半径(mm)", self.corner), ("多角形の辺の数", self.sides),
                        ("面取りの大きさ(mm)", self.chamfer),
                        ("座標リスト x,y(mm)", self.points),
                        ("地の厚み(mm)", self.base_t), ("文字の高さ(mm)", self.text_t),
                        ("縁の幅(mm, 0で無し)", self.rim_w),
                        ("穴の直径(mm, 0で無し)", self.hole_d), ("穴の位置", self.hole_side),
                        ("", self.ear), ("地の色(表示用)", self.c_base), ("文字の色(表示用)", self.c_text),
                        ("", self.export), ("出力フォルダ", self.outdir)):
            fd.addRow(name, w)
        bb = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self._left.addWidget(bb)
        self.preview = NamePreview()
        root.addWidget(self.preview)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.refresh)
        for w in (self.lines, self.points):
            w.textChanged.connect(self.timer.start)
        self.font.edit.textChanged.connect(self.timer.start)
        for w in (self.plate_w, self.plate_h, self.text_h, self.margin, self.corner, self.chamfer,
                  self.base_t, self.text_t, self.rim_w, self.hole_d):
            w.valueChanged.connect(self.timer.start)
        self.sides.valueChanged.connect(self.timer.start)
        for w in (self.kind, self.hole_side, self.c_base, self.c_text):
            w.currentIndexChanged.connect(self.timer.start)
        for w in (self.auto, self.ear):
            w.toggled.connect(self.timer.start)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.presets = PresetBar("nameplate", {
            "font": self.font, "kind": self.kind, "auto": self.auto, "plate_w": self.plate_w,
            "plate_h": self.plate_h, "text_h": self.text_h, "margin": self.margin, "corner": self.corner,
            "sides": self.sides, "chamfer": self.chamfer, "base_t": self.base_t, "text_t": self.text_t,
            "rim_w": self.rim_w, "hole_d": self.hole_d, "hole_side": self.hole_side, "ear": self.ear,
            "c_base": self.c_base, "c_text": self.c_text, "export": self.export, "outdir": self.outdir})
        f.insertRow(0, "プリセット", self.presets)
        self.timer.start()

    def _kind_changed(self):
        # 座標リストは詳細の中にあるので、選んだら詳細を開く
        if self.kind.currentData() == "points":
            self.details_btn.setChecked(True)


    def make_plan(self):
        _check_fonts([self.font.text()])
        return NP.plan_nameplate(
            self.lines.toPlainText().splitlines(), self.font.text(),
            kind=self.kind.currentData(), width=self.plate_w.value(), height=self.plate_h.value(),
            auto=self.auto.isChecked(), text_h=self.text_h.value(), margin=self.margin.value(),
            corner_r=self.corner.value(), sides=self.sides.value(), chamfer=self.chamfer.value(),
            points=self.points.toPlainText(), shape=self.sel_shape,
            hole_d=self.hole_d.value(), hole_side=self.hole_side.currentData(),
            ear=self.ear.isChecked(), rim_w=self.rim_w.value())

    def refresh(self):
        try:
            plan = self.make_plan()
            self.preview.set_plan(plan, self.c_base.currentData(), self.c_text.currentData())
        except Exception as e:
            self.preview.set_error(str(e))


def create_nameplate():
    sel = Gui.Selection.getSelection()
    sel_shape = sel[0].Shape if sel and hasattr(sel[0], "Shape") else None
    dlg = NamePlateDialog(sel_shape)
    _fit_dialog(dlg)
    if not dlg.exec_():
        return
    try:
        plan = dlg.make_plan()
        base, text, rim = NP.build_nameplate(plan, base_t=dlg.base_t.value(), text_t=dlg.text_t.value())
    except Exception as e:
        QtGui.QMessageBox.critical(Gui.getMainWindow(), "エラー", str(e))
        return
    doc = App.ActiveDocument or App.newDocument("NamePlate")
    objs = []
    for name, sh, col in (("NameBase", base, dlg.c_base.currentData()),
                          ("NameText", text, dlg.c_text.currentData()),
                          ("NameRim", rim, dlg.c_text.currentData())):
        if sh is None:
            continue
        o = doc.addObject("Part::Feature", name)
        o.Shape = sh
        o.ViewObject.ShapeColor = _rgb(col)
        objs.append(o)
    doc.recompute()
    Gui.SendMsgToActiveView("ViewFit")
    if dlg.export.isChecked():
        from jpplate.build import shape_to_mesh
        from jpplate.export3mf import write_3mf
        first = dlg.lines.toPlainText().strip().splitlines()[0] if dlg.lines.toPlainText().strip() else "name"
        os.makedirs(dlg.outdir.text(), exist_ok=True)
        path = os.path.join(dlg.outdir.text(), "nameplate_%s.3mf" % first.replace("/", "_"))
        parts = [("Base", *shape_to_mesh(base), 1), ("Text", *shape_to_mesh(text), 2)]
        if rim is not None:
            parts.append(("Rim", *shape_to_mesh(rim), 2))
        write_3mf(path, "nameplate", parts)
        App.Console.PrintMessage("3MF: %s\n" % path)


class _CreateName:
    def GetResources(self):
        return {"MenuText": "ネームプレートを作成", "ToolTip": "ダイアログからネームプレートを作成"}

    def Activated(self):
        create_nameplate()

    def IsActive(self):
        return True


Gui.addCommand("JpPlate_CreateName", _CreateName())
