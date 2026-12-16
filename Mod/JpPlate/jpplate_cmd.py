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


class PlateDialog(QtGui.QDialog):
    def __init__(self):
        super().__init__(Gui.getMainWindow())
        self.setWindowTitle("日本ナンバープレート作成")
        f = QtGui.QFormLayout(self)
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
        self.b_tl = QtGui.QLineEdit()
        self.b_tr = QtGui.QLineEdit()
        self.b_bs = QtGui.QLineEdit()
        self.b_bb = QtGui.QLineEdit()
        self.back_t = self._spin(0.8, 0.2, 5, 0.2, 1)
        self.font = QtGui.QLineEdit(DEFAULT_FONT)
        self.export = QtGui.QCheckBox("3MFも書き出す")
        self.export.setChecked(True)
        self.outdir = QtGui.QLineEdit(os.path.expanduser("~/Documents"))
        for name, w in (("種別", self.type), ("地名", self.region), ("分類番号", self.cls),
                        ("ひらがな", self.kana), ("数字", self.number),
                        ("縮尺", self.scale), ("地の厚み(mm)", self.base_t),
                        ("文字の高さ(mm)", self.text_t), ("穴の直径(mm, 0で無し)", self.hole_d),
                        ("裏面 上段左(小)  例:車種", self.b_tl), ("裏面 上段右(小)  例:年式", self.b_tr),
                        ("裏面 下段左(小)  例:型式", self.b_bs), ("裏面 下段(大)  例:ND5RC", self.b_bb),
                        ("裏面の文字の深さ(mm)", self.back_t),
                        ("フォントファイル", self.font), ("", self.export),
                        ("出力フォルダ", self.outdir)):
            f.addRow(name, w)
        bb = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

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
                                 back=(dlg.b_tl.text(), dlg.b_tr.text(), dlg.b_bs.text(), dlg.b_bb.text()),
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
