"""FreeCAD GUI: 入力ダイアログとコマンド登録。"""
import os
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui, QtCore

from jpplate import layout as L
from jpplate.build import build_plate

DEFAULT_FONT = "/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc"
TYPES = [("自家用(白地・緑字)", "private"), ("軽自家用(黄地・黒字)", "kei_private"),
         ("事業用(緑地・白字)", "business"), ("軽事業用(黒地・黄字)", "kei_business")]


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


class PlatePreview(QtGui.QWidget):
    """入力内容を表面・裏面で簡易表示する。配置の計算は build.text_shape と同じ考え方。"""

    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        self.setMinimumSize(460, 480)
        self._family_cache = {}

    def _family(self, path):
        if path not in self._family_cache:
            fam = None
            if os.path.exists(path):
                fid = QtGui.QFontDatabase.addApplicationFont(path)
                fams = QtGui.QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
                fam = fams[0] if fams else None
            self._family_cache[path] = fam
        return self._family_cache[path]

    @staticmethod
    def _path(font, text):
        pth = QtGui.QPainterPath()
        pth.addText(0, 0, font, text)
        return pth

    def _fit(self, font, text, box, k, rect, H):
        """box(プレート座標, y上向き)に収まる文字パスを画面座標で返す。"""
        x0, y0, x1, y1 = box[:4]
        ref = box[4] if len(box) > 4 else L.ref_char(text)
        pth = self._path(font, text)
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
        sx = min(s, bw / bb.width())
        cx = rect.x() + (x0 + x1) / 2 * k
        cy = rect.y() + (H - (y0 + y1) / 2) * k
        tr = QtGui.QTransform()
        tr.translate(cx, cy)
        tr.scale(sx, s)
        tr.translate(-bb.center().x(), -ref_mid)
        return tr.map(pth)

    def _draw_plate(self, p, rect, items, bg, fg, back):
        W, H = L.PLATE_W, L.PLATE_H
        k = rect.width() / W
        p.setPen(QtGui.QPen(QtGui.QColor("#888"), 1))
        p.setBrush(QtGui.QColor(bg))
        p.drawRoundedRect(rect, L.CORNER_R * k, L.CORNER_R * k)
        fam = self._family(self.dlg.font.text())
        if fam is None:
            p.setPen(QtGui.QColor("#c00"))
            p.drawText(rect, QtCore.Qt.AlignCenter, "フォントファイルを読み込めません")
            return
        font = QtGui.QFont(fam)
        font.setPixelSize(100)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(fg))
        for text, box in items:
            if text.strip():
                path = self._fit(font, text.strip(), box, k, rect, H)
                if path is not None:
                    p.drawPath(path)
        # キーリング穴(裏面は左右反転して見えるので右上)
        d = self.dlg.hole_d.value()
        if d > 0:
            sc = self.dlg.scale.value()
            hx = L.CORNER_R + 4.0 / sc
            hy = H - L.CORNER_R - 4.0 / sc + 2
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
        w = self.width() - 20
        h = w * L.PLATE_H / L.PLATE_W
        top = QtCore.QRectF(10, 24, w, h)
        bot = QtCore.QRectF(10, 24 + h + 36, w, h)
        p.setPen(QtGui.QColor("#555"))
        p.drawText(10, 16, "表面")
        p.drawText(10, int(bot.top()) - 8, "裏面(裏返して見た向き)")
        front = [(d.region.text(), L.BOXES["region"]), (d.cls.text(), L.BOXES["class"]),
                 (d.kana.text(), L.BOXES["kana"]), (L.format_number(d.number.text()), L.BOXES["number"])]
        self._draw_plate(p, top, front, bg, fg, False)
        back = [(d.b_top.text(), L.BACK_BOXES["top"]), (d.b_big.text(), L.BACK_BOXES["bottom"])]
        self._draw_plate(p, bot, back, bg, fg, True)
        p.end()


class PlateDialog(QtGui.QDialog):
    def __init__(self):
        super().__init__(Gui.getMainWindow())
        self.setWindowTitle("日本ナンバープレート作成")
        root = QtGui.QHBoxLayout(self)
        f = QtGui.QFormLayout()
        root.addLayout(f)
        self.type = QtGui.QComboBox()
        for label, _ in TYPES:
            self.type.addItem(label)
        self.region = QtGui.QLineEdit("品川")
        self.cls = QtGui.QLineEdit("300")
        self.kana = QtGui.QLineEdit("あ")
        self.number = QtGui.QLineEdit("1234")
        self.scale = self._spin(0.25, 0.05, 1.0, 0.05, 2)
        self.base_t = self._spin(2.0, 0.4, 10, 0.2, 1)
        self.text_t = self._spin(0.8, 0.2, 5, 0.2, 1)
        self.hole_d = self._spin(4.0, 0, 20, 0.5, 1)
        self.b_top = QtGui.QLineEdit()
        self.b_big = QtGui.QLineEdit()
        self.back_t = self._spin(0.8, 0.2, 5, 0.2, 1)
        self.font = QtGui.QLineEdit(DEFAULT_FONT)
        self.export = QtGui.QCheckBox("3MFも書き出す")
        self.export.setChecked(True)
        self.outdir = QtGui.QLineEdit(os.path.expanduser("~/Documents"))
        for name, w in (("種別", self.type), ("地名", self.region), ("分類番号", self.cls),
                        ("ひらがな", self.kana), ("数字", self.number),
                        ("縮尺", self.scale), ("地の厚み(mm)", self.base_t),
                        ("文字の高さ(mm)", self.text_t), ("穴の直径(mm, 0で無し)", self.hole_d),
                        ("裏面 上段(小)  例:ロードスター", self.b_top),
                        ("裏面 下段(大)  例:ND5RC", self.b_big),
                        ("裏面の文字の深さ(mm)", self.back_t),
                        ("フォントファイル", self.font), ("", self.export),
                        ("出力フォルダ", self.outdir)):
            f.addRow(name, w)
        browse = QtGui.QPushButton("フォントを選ぶ...")
        browse.clicked.connect(self._browse_font)
        f.addRow("", browse)
        bb = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.preview = PlatePreview(self)
        root.addWidget(self.preview)
        for w in (self.region, self.cls, self.kana, self.number, self.b_top, self.b_big, self.font):
            w.textChanged.connect(self.preview.update)
        for w in (self.scale, self.hole_d):
            w.valueChanged.connect(self.preview.update)
        self.type.currentIndexChanged.connect(self.preview.update)

    def _browse_font(self):
        path, _ = QtGui.QFileDialog.getOpenFileName(
            self, "フォントファイル", os.path.dirname(self.font.text()),
            "フォント (*.ttf *.otf *.ttc)")
        if path:
            self.font.setText(path)

    @staticmethod
    def _spin(v, lo, hi, step, dec):
        s = QtGui.QDoubleSpinBox()
        s.setDecimals(dec); s.setRange(lo, hi); s.setSingleStep(step); s.setValue(v)
        return s


def create_plate():
    dlg = PlateDialog()
    if not dlg.exec_():
        return
    ptype = TYPES[dlg.type.currentIndex()][1]
    try:
        base, text, back_text = build_plate(dlg.region.text(), dlg.cls.text(), dlg.kana.text(),
                                 dlg.number.text(), dlg.font.text(),
                                 scale=dlg.scale.value(), base_t=dlg.base_t.value(),
                                 text_t=dlg.text_t.value(), hole_d=dlg.hole_d.value(),
                                 back=(dlg.b_top.text(), dlg.b_big.text()),
                                 back_t=dlg.back_t.value())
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
