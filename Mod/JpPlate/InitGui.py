import FreeCADGui as Gui


class JpPlateWorkbench(Gui.Workbench):
    MenuText = "JP Plate"
    ToolTip = "日本のナンバープレート型キーホルダー作成"

    def Initialize(self):
        import jpplate_cmd  # noqa: F401  (コマンド登録)
        self.appendToolbar("JP Plate", ["JpPlate_Create"])
        self.appendMenu("JP Plate", ["JpPlate_Create"])

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(JpPlateWorkbench())
