# 3d-name-plate

日本のナンバープレート型キーホルダーを、FreeCAD 上で作る 3D プリント用ツールです。
地(ベース)と文字を別ソリッドで作るので、Bambu Lab などの多色印刷(AMS)向けに色ごとに分けて書き出せます。

## 現状 (ステップ1〜実寸比の調整まで)

- 日本のナンバープレート(普通車・軽自動車サイズ 330×165mm)を縮尺指定で作成
- 種別4種: 自家用(白地緑字) / 軽自家用(黄地黒字) / 事業用(緑地白字) / 軽事業用(黒地黄字)
- 地名・分類番号・ひらがな・一連指定番号を入力。数字は `1234` → `12-34`、短い場合は `・・12` 形式
- 文字の高さは基準文字(数字は「0」、漢字・かなは「品」)でそろえ、地名が3文字などで幅が足りないときは高さを保って横だけ縮める
- 厚み・穴径・縮尺・フォントを指定可能。キーリング穴は左上隅
- 裏面に任意の文字(上段の小さい文字・下段の大きい文字)を入れられる。底面と面一の象嵌で、裏返すと正しい向きで読める。文字パーツ(BackText)は表の文字と同じフィラメント。空欄は詰める
- ダイアログ右側に、表面・裏面のライブプレビュー(選んだフォントファイルで描画、フォント選択ボタン付き)。入力するたびに更新される
- 出力: FreeCAD 上に Base / Text を色付きで作成。3MF は Bambu Studio 形式(1オブジェクト・2パーツ、地=フィラメント1、文字=フィラメント2)で書き出し。ベッド中央(128,128)に配置

### 未対応・未検証
- ネームプレート(任意文字列)は未実装
- 大型(440×220mm)など他サイズ、縁取り(枠線)は未対応
- 穴の位置の指定、フォントの同梱は未対応
- 3MF の Bambu Studio / OrcaSlicer での読み込みは、まだ実機で確認していません(XML の形式チェックのみ)。ベッド中央の座標(128,128)は 256mm 角のベッドを仮定した値です
- 文字枠の寸法は**公式値ではなく推定**です。国土交通省の資料に字寸法の記載がなかったため、実物写真の比率から決めています(`Mod/JpPlate/jpplate/layout.py` の `BOXES`)
- フォントは仮に Noto Sans CJK を使っており、実物の書体とは異なります

## 動作環境

- FreeCAD 26.3.0(Arch Linux で確認)。それ以外のバージョンやOSでは未確認
- 既定のフォントパス: `/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc`(環境に合わせてダイアログで変更)

## インストール(FreeCAD ワークベンチ)

FreeCAD のユーザー Mod フォルダに `Mod/JpPlate` をリンクまたはコピーします。
Mod フォルダの場所は FreeCAD のバージョンで変わります。FreeCAD 26.3 では次の場所です。

```
mkdir -p ~/.local/share/FreeCAD/v26-3/Mod
ln -s "$(pwd)/Mod/JpPlate" ~/.local/share/FreeCAD/v26-3/Mod/JpPlate
```

場所は FreeCAD の Python コンソールで `App.getUserAppDataDir()` を実行して確認できます。
FreeCAD を再起動し、ワークベンチ選択で「JP Plate」→「ナンバープレートを作成」を選びます。

## コマンドラインで試す

```
freecadcmd make_sample.py
REGION=名古屋 freecadcmd make_sample.py   # 地名を変える
B1=ロードスター B2=ND5RC freecadcmd make_sample.py   # 裏面の文字
```

`out/` に `base.stl` / `text.stl` / `plate.3mf` ができます(`out/` は git 管理外)。

## 構成

- `Mod/JpPlate/jpplate/layout.py` : 寸法・配色・文字枠(FreeCAD非依存)
- `Mod/JpPlate/jpplate/build.py` : 地・文字・穴のソリッド生成(FreeCAD API)
- `Mod/JpPlate/jpplate_cmd.py` : 入力ダイアログとコマンド登録
- `Mod/JpPlate/InitGui.py` : ワークベンチ定義
- `make_sample.py` : GUI なしの生成サンプル

## 注意

実物と紛らわしくなる実寸大の複製には使わないでください。縮小したキーホルダー用途を想定しています。
ライセンスは未設定です。
