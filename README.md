
# What is gcoordinator?
<img src="https://github.com/tomohiron907/G-coordinator/blob/main/img/G-coordinator.png?raw=true" width="100" height="100">

gcoordinator is a Python library for writing 3D printing paths as code and turning them into G-code. <br>
It started as the G-code engine of the GUI application G-coordinator [https://github.com/tomohiron907/G-coordinator].

With this library alone you can model, preview, and write G-code for your printer.
The whole API in one page, written for AI coding agents, comes with the package:
`gc.guide()` or `python -m gcoordinator guide` prints it ([gcoordinator/llms.txt](gcoordinator/llms.txt)).
To have a coding agent use it, add this line to your project's `AGENTS.md` or `CLAUDE.md`:

```
Before writing code with gcoordinator, run `python -m gcoordinator guide` and follow it.
After changing a script, run `python -m gcoordinator check script.py --images check/`,
read the report and look at the images before printing.
```

# Installation
We recommend setting up your environment with [uv](https://docs.astral.sh/uv/):

```bash
uv init my-prints
cd my-prints
uv add gcoordinator
uv run main.py
```

`pip install gcoordinator` works too. Python 3.10 or later is required.

# What is G-code?
G-code for 3D printing is mostly the sequence of coordinates the nozzle moves through.
It also holds the extrusion amounts, speeds and temperatures, but gcoordinator calculates and
writes those for you. When modeling, you only think about the 3D points the nozzle goes through.

# Usage
A cylinder with a hole and gyroid infill:
```python
import numpy as np
import gcoordinator as gc

paths = []
t = np.linspace(0, 2 * np.pi, 100)
for layer in range(40):
    z = np.full_like(t, (layer + 1) * 0.2)
    outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z, print_speed=30)   # outer wall
    hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z, print_speed=30)    # wall of the hole
    paths.append(outer)
    paths.append(hole)
    paths.append(gc.Infill.gyroid([outer, hole], spacing=5))   # the hole stays empty

gc.preview(paths)

gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save("cylinder.gcode")
```

## Paths
```python
x, y = 20 * np.cos(t), 20 * np.sin(t)    # a circle; t from 0 to 2π, so the loop is closed
wall = gc.Path(x, y, z)
```
A `Path` is a polyline printed from its first point to its last. `x`, `y` and `z` are
sequences of the same length (at least 2 points), in mm. (0, 0) is the center of the bed
unless the settings give another `origin`.

`paths` is a list of all the Paths, in printing order; it may contain lists of Paths (such as
the result of `gc.Infill`). The nozzle travels from the end of each Path to the start of the next.
`gc.sort_paths(paths)` reorders Paths to shorten the travels (`allow_reverse=True` may also print a Path backwards; Infill does this, so its lines zigzag).

## Settings of a Path
A Path can override any per-path setting, for itself only:
```python
wall = gc.Path(x, y, z, print_speed=30, fan_speed=50)
wall.nozzle_temperature = 220      # attributes work too
```
- `print_speed`, `extrusion_multiplier` and `layer_height` also take one value per point (an array as long as `x`):
  the segment from point i to point i+1 uses value i. `layer_height` is the thickness of the line (it sets the
  extrusion amount): give it per point for layers that are not flat or not evenly spaced (non-planar printing).
- To make lines thicker or thinner, change `extrusion_multiplier` (e.g. `1.5` for a 50% wider line).
  It replaces the filament preset's flow ratio, it is not multiplied by it.
- `retraction`, `z_hop`, `travel_speed` and `travel_path` apply to the travel **after** the Path.
- `travel_path` is the route of that travel, a `gc.Travel` (points the nozzle moves through without
  printing; built like a Path, and `Transform.move/rotate/scale` take it):
  ```python
  s = np.linspace(0, np.pi, 20)
  wall.travel_path = gc.Travel(20 * np.cos(s), 20 * np.sin(s), 10 + 2 * np.sin(s))   # an arc above the part
  ```
  The travel goes through its points, then to the start of the next Path. Its heights are used as
  they are (no z hop is added); add a point above the next start to come straight down on it.
  A Travel never goes in the list of Paths.
- A misspelled setting is an error (`print_sped` → "did you mean 'print_speed'?"), and so is an invalid value.
- `nozzle_diameter`, `filament_diameter` and `origin` are the same for the whole object: they come from the printer and the settings.

## Infill
```python
infill = gc.Infill.gyroid(wall, spacing=5)
infill = gc.Infill.line([outer, hole], spacing=2, angle=np.pi / 4, print_speed=60)
```
The boundary is a Path or a list of Paths. Several Paths make one region by the even-odd rule:
a path inside another is a hole, a path inside a hole is an island.
Patterns: `gyroid`, `schwartz_p`, `implicit` (your own f(X, Y, z) = 0), `line`, `grid`, `triangle`.
Each returns a list of Paths in nearest neighbor order; keyword settings (`print_speed=60`) are set on every infill Path.

## Transform
```python
moved = gc.Transform.move(paths, x=10, z=0.2)
turned = gc.Transform.rotate(paths, np.pi / 6, center=(0, 0))   # counterclockwise, radians
scaled = gc.Transform.scale(paths, 2)                            # x and y; z stays
bigger = gc.Transform.offset(wall, 0.4)                          # a closed path grows (< 0: shrinks)
```
Each takes a Path or a (nested) list of Paths, returns the same shape, and keeps the settings of each Path.

## Preview
```python
gc.preview(paths)
```
Shows the paths in 3D: in the browser (a tab opens; running the script again updates it), or in the
G-coordinator app when the script runs there. To show them in the gcoordinator VSCode extension instead, set the
environment variable `GCOORDINATOR_PREVIEW=vscode` (or `auto`: the extension when it runs, else the browser). `python -m gcoordinator view script.py` shows a
script in the browser without calling `gc.preview()`.

## G-code generation
```python
gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save("cylinder.gcode")      # or text = gcode.to_string()
```
The printer is required. Its start/end G-code, bed size and nozzle diameter, and the
default temperatures, speeds and other values of its filament and process, are taken from
[OrcaSlicer](https://github.com/SoftFever/OrcaSlicer)'s profiles (bundled index; profiles downloaded on first use and cached).

The G-code uses absolute coordinates and relative extrusion (`M83`), and leaves out X, Y, Z and F
values that are the same as on the line before.

**Safety check:** no G-code is written when a point of a Path, or of a travel (including `travel_path`
and the `z_hop` lift), is outside the printer's printable area, at or below Z 0, or above its printable
height. `gc.PrintableAreaError` says which point and where the bed is. If your printer really reaches
further than its profile says, define it with a `machine.json` (below).

**Checking before printing:** `gcode.report()` returns, without writing anything, the size, layer
count, time and filament of the print, and the problems found (`errors`: it would not be written,
`warnings`: it prints, maybe badly), as a JSON-ready dict:
```python
r = gcode.report()
print(r["size"], r["time"], r["filament_g"], r["warnings"])
```
Each part of every line is measured against what is printed before it (in printing order, not by flat
layers, so non-planar prints are checked too). The warnings: `collision` (a line lower than what is
printed before it), `unsupported` (nothing under a line for more than `max_bridge` mm, default 10;
bridges and sparse infill are fine), `layer_too_thick` / `layer_too_thin` (a line farther from / closer
to what is under it than its `layer_height`), and `volumetric_speed`.
`gcode.layer_thickness()` gives the measured thickness at every point, e.g. to set it as the
`layer_height` of non-planar layers.

**Images without a viewer:** `gc.save_image(paths, "check.png", view="iso")` writes a PNG of the
lines (`view="top"`, `"front"`, `"side"` with a grid in mm; `z_range=(1.0, 1.2)` for some heights only),
to check the shape, or to let a coding agent look at it.

**From the command line:** `python -m gcoordinator check script.py` runs the script and prints the
report of every `gc.GCode` it makes (`--json` for JSON, `--images DIR` to also write images; exit
status 1 when there are errors or the script fails).

**Bambu Lab printers:** a name ending in `.gcode.3mf` writes a Bambu Lab print file, to send
wirelessly with Bambu Connect instead of copying G-code to an SD card:
```python
gcode.save("cylinder.gcode.3mf")
```
It holds the G-code, the printer and filament, the estimated time and filament use, and a preview
image; the printer's screen shows the layer number, progress and time left. (Opening it in Bambu
Studio shows it, but Studio cannot print it yet.)

## Settings
Name the printer, the filament and the bed (plate) type, and write only the values you
want to change from the presets, in a settings file:

```json
{
    "machine": "Bambu Lab A1 mini 0.4 nozzle",
    "filament": "Bambu PETG Basic",
    "bed_type": "Cool Plate",
    "nozzle_temperature": 245,
    "print_speed": 60
}
```
```python
settings = gc.Settings.load("settings.json")
gcode = gc.GCode(paths, settings)
gcode.save("cylinder.gcode")
```

or in code: `gc.GCode(paths, machine="...", filament="Bambu PETG Basic")` or
`gc.Settings(machine="...", nozzle_temperature=245)`.

- Values are resolved in this order, later winning: preset (printer, filament, process) → settings → Path setting.
- `gc.show_settings(settings)` lists every value in effect and where it came from.
- Units: mm, mm/s, °C; `fan_speed` in percent.
- Settings: `machine`, `filament`, `bed_type`, `origin` (`[x, y]`, default: bed center), `layer_height`, `print_speed`, `travel_speed`, `fan_speed`, `nozzle_temperature`, `bed_temperature`, `filament_diameter`, `extrusion_multiplier`, `retraction`, `retraction_distance`, `unretraction_distance`, `z_hop`, `z_hop_distance`, `retraction_minimum_travel` (travels shorter than this, in mm, are made without retraction and z hop; default: the printer's, e.g. 1 mm).
  The nozzle diameter and bed size come from the printer.
- Only values are taken from the presets, not slicer rules (first layer speeds, cooling by layer time, ...): a value set on a Path is always used as it is.
  `print_speed` defaults to the process' outer wall speed and `fan_speed` to the filament's maximum fan speed.
  A warning is shown when a path needs more flow than the filament's maximum volumetric speed.
- The first path's temperatures are used to heat up (the start G-code's first layer temperatures).

## Choosing the printer, filament and bed type
- Printers: `gc.list_machines(search="a1 mini")` or `gc.list_machines(vendor="BBL")` (Bambu Lab printers are under the vendor name "BBL").
- Filaments of a printer: `gc.list_filaments("Bambu Lab A1 mini 0.4 nozzle")`. Give the name without the `@...` part of OrcaSlicer's preset names
  (e.g. `"Bambu PETG Basic"`); the preset made for the printer is chosen.
- Bed types: `gc.list_bed_types()`. The default is the printer's.
- Check the start/end G-code with `gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")`.
- If the start G-code already heats the bed and nozzle, gcoordinator does not add its own heating commands.
- `gc.GCode(paths, ..., start_gcode=text, end_gcode=text)` replaces the printer's start/end G-code for one print
  (`text = open("start.gcode").read()`).
- To change a printer's G-code permanently, put `start_gcode.txt` and/or `end_gcode.txt` in
  `gc.machines.override_dir("<machine name>")` (`~/.config/gcoordinator/machines/<machine name>/`).
  These files may use OrcaSlicer placeholders such as `[bed_temperature_initial_layer_single]` or `{nozzle_temperature[0]}`.
- A modified printer (e.g. an A1 mini with a 1.2 mm nozzle) is defined by a directory
  `gc.machines.override_dir("A1 mini 1.2")` with a `machine.json` naming the printer it is based on
  and what differs (`bed_size`, `printable_height` and/or `nozzle_diameter`):
  ```json
  {"inherits": "Bambu Lab A1 mini 0.8 nozzle", "nozzle_diameter": 1.2}
  ```
  Everything else, including the start/end G-code and the filaments, comes from that printer. Then use `machine="A1 mini 1.2"`.
- A printer OrcaSlicer does not know (e.g. a self-built one) is defined by a directory
  `gc.machines.override_dir("My Printer")` with `machine.json`, `start_gcode.txt` and `end_gcode.txt`:
  ```json
  {"bed_size": [220, 220], "printable_height": 250, "nozzle_diameter": 0.4}
  ```
  Then use `machine="My Printer"`. Printer-independent filaments (such as `"Generic PLA"`) can be used with it.

# gcoordinatorとは？
<img src="https://github.com/tomohiron907/G-coordinator/blob/main/img/G-coordinator.png?raw=true" width="100" height="100">

gcoordinatorは，3Dプリンタの印刷経路をPythonのコードで書き，G-codeに変換するためのライブラリです．<br>
GUIアプリのG-coordinator[https://github.com/tomohiron907/G-coordinator] のG-code生成エンジンの切り出しを発端に開発開始しました．

このライブラリ一つで，造形，プレビュー，プリンタ用のG-codeの書き出しができます．
AIのコーディングエージェント向けに，API全体を1ページにまとめたガイドをパッケージに同梱しています．
`gc.guide()`または`python -m gcoordinator guide`で表示できます（[gcoordinator/llms.txt](gcoordinator/llms.txt)）．
コーディングエージェントに使わせるには，プロジェクトの`AGENTS.md`や`CLAUDE.md`に次の1行を加えてください．

```
Before writing code with gcoordinator, run `python -m gcoordinator guide` and follow it.
After changing a script, run `python -m gcoordinator check script.py --images check/`,
read the report and look at the images before printing.
```

# インストール
環境構築には[uv](https://docs.astral.sh/uv/)をお勧めします．

```bash
uv init my-prints
cd my-prints
uv add gcoordinator
uv run main.py
```

`pip install gcoordinator`でもインストールできます．Python 3.10以降が必要です．

# G-codeとは
3Dプリンタで用いるG-codeは，その大部分がノズルが移動していく座標列です．
押し出し量，速度，温度なども含まれますが，これらはgcoordinatorが計算して書き出します．
造形するときに考えるのは，ノズルが通る3次元の座標列だけです．

# 使い方
穴の空いた円柱にジャイロイドのインフィルを入れる例です．
```python
import numpy as np
import gcoordinator as gc

paths = []
t = np.linspace(0, 2 * np.pi, 100)
for layer in range(40):
    z = np.full_like(t, (layer + 1) * 0.2)
    outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z, print_speed=30)   # 外周
    hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z, print_speed=30)    # 穴の壁
    paths.append(outer)
    paths.append(hole)
    paths.append(gc.Infill.gyroid([outer, hole], spacing=5))   # 穴の部分は空く

gc.preview(paths)

gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save("cylinder.gcode")
```

## Path
```python
x, y = 20 * np.cos(t), 20 * np.sin(t)    # 円．tは0から2πなので閉じたループになる
wall = gc.Path(x, y, z)
```
`Path`は，最初の点から最後の点まで印刷される折れ線です．`x`，`y`，`z`は同じ長さ（2点以上）の座標列で，単位はmmです．
設定で`origin`を指定しない限り，(0, 0)はベッドの中央です．

`paths`は，印刷する全てのPathを印刷順に並べたリストです．`gc.Infill`の結果のようなPathのリストを入れ子で含めても構いません．
各Pathの終点から次のPathの始点へは自動でトラベルします．`gc.sort_paths(paths)`で，トラベルが短くなるように並べ替えられます（`allow_reverse=True`ではPathを逆向きにも印刷します．インフィルはこれでジグザグに印刷されます）．

## Pathの設定
Pathごとの設定は，そのPathだけ上書きできます．
```python
wall = gc.Path(x, y, z, print_speed=30, fan_speed=50)
wall.nozzle_temperature = 220      # 属性として設定することもできる
```
- `print_speed`，`extrusion_multiplier`，`layer_height`には，点ごとの値（`x`と同じ長さの配列）も指定できます．点iから点i+1までの区間には値iが使われます．`layer_height`は線の厚み（押出量の計算に使います）で，層が平らでない・間隔が一定でない（non-planar）ときに点ごとに指定します．
- 線を太く・細くするには`extrusion_multiplier`を変えます（例：`1.5`で線幅1.5倍）．フィラメントのプリセットのflow ratioとは掛け合わされず，置き換わります．
- `retraction`，`z_hop`，`travel_speed`，`travel_path`は，そのPathの**後**のトラベルに使われます．
- `travel_path`はそのトラベルの経路で，`gc.Travel`で指定します（樹脂を出さずに通る点の列．Pathと同じ形で作れ，`Transform.move/rotate/scale`も使えます）．
  ```python
  s = np.linspace(0, np.pi, 20)
  wall.travel_path = gc.Travel(20 * np.cos(s), 20 * np.sin(s), 10 + 2 * np.sin(s))   # 造形物の上を弧を描いて移動
  ```
  トラベルはその点を順に通り，次のPathの始点へ向かいます．高さは指定どおりに使われ，z hopは足されません．次の始点の真上から下ろしたいときは，その真上の点を加えてください．
  Travelは印刷するPathのリストには入れません．
- 設定名のタイプミスはエラーになります（`print_sped` → "did you mean 'print_speed'?"）．不正な値もエラーになります．
- `nozzle_diameter`，`filament_diameter`，`origin`は造形物全体で共通なので，Pathには設定できません（プリンタと設定から決まります）．

## インフィル
```python
infill = gc.Infill.gyroid(wall, spacing=5)
infill = gc.Infill.line([outer, hole], spacing=2, angle=np.pi / 4, print_speed=60)
```
境界にはPath 1つか，Pathのリストを渡します．複数のPathは偶奇規則で1つの領域になります（他のPathの内側にあるPathは穴，穴の中のPathは島）．
パターン：`gyroid`，`schwartz_p`，`implicit`（自分で書いたf(X, Y, z) = 0），`line`，`grid`，`triangle`．
結果は近い順に並べたPathのリストです．キーワード引数で渡した設定（`print_speed=60`など）は，全てのインフィルのPathに設定されます．

## Transform
```python
moved = gc.Transform.move(paths, x=10, z=0.2)
turned = gc.Transform.rotate(paths, np.pi / 6, center=(0, 0))   # 反時計回り，ラジアン
scaled = gc.Transform.scale(paths, 2)                            # xとy．zはそのまま
bigger = gc.Transform.offset(wall, 0.4)                          # 閉じたPathは大きくなる（負の値で小さくなる）
```
どれもPath 1つか（入れ子の）Pathのリストを受け取り，同じ形で返します．各Pathの設定は引き継がれます．

## プレビュー
```python
gc.preview(paths)
```
造形結果をブラウザに3Dで表示します（タブが開き，スクリプトを実行し直すと更新されます）．G-coordinatorアプリで実行したときは，アプリに表示されます．VSCode拡張機能のgcoordinator-extensionに表示するには，環境変数`GCOORDINATOR_PREVIEW=vscode`を設定します（`auto`なら，拡張機能が動いていれば拡張機能，なければブラウザです）．

## G-codeの生成
```python
gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save("cylinder.gcode")      # 文字列が欲しいときは text = gcode.to_string()
```
プリンタの指定は必須です．start/end G-code，ベッドサイズ，ノズル径，そしてフィラメントとプロセスの温度・速度などの既定値は，
[OrcaSlicer](https://github.com/SoftFever/OrcaSlicer)のプロファイルから取得されます（索引は同梱，プロファイルは初回にダウンロードしてキャッシュします）．

G-codeは絶対座標と相対押出（`M83`）で書かれ，前の行と同じX，Y，Z，Fの値は省かれます．

**安全機構：** Pathの点やトラベル（`travel_path`や`z_hop`で持ち上げた高さを含む）が，プリンタの印刷範囲の外，Z 0以下，印刷可能な高さより上にあるときは，G-codeを書き出さずに`gc.PrintableAreaError`になります．エラーには，どの点がどこにあり，ベッドがどの範囲かが示されます．
プロファイルより実機の範囲が広い場合は，下の`machine.json`で範囲を指定したプリンタを定義してください．

**印刷前の確認：** `gcode.report()`は，何も書き出さずに，大きさ，レイヤー数，印刷時間，フィラメント量と，見つかった問題（`errors`：書き出せないもの，`warnings`：印刷はできるがうまくいかないかもしれないもの）を，JSONにできるdictで返します．
```python
r = gcode.report()
print(r["size"], r["time"], r["filament_g"], r["warnings"])
```
線のあらゆる部分を，それより前に印刷されたものと比べて測ります（平らな層を前提にせず印刷順に測るので，non-planarの造形も同じように確認できます）．
警告は，`collision`（先に印刷したものより低い線），`unsupported`（`max_bridge` mm（既定10）より長く，下に何もない線．橋渡しやスパースなインフィルは問題にしません），`layer_too_thick` / `layer_too_thin`（下のものとの距離が`layer_height`より遠すぎる・近すぎる線），`volumetric_speed`です．
`gcode.layer_thickness()`は各点で測った厚みを返します．non-planarの層の`layer_height`にそのまま使えます．

**ビューアなしで画像に：** `gc.save_image(paths, "check.png", view="iso")`は線をPNGに描き出します（`view="top"`，`"front"`，`"side"`ではmmのグリッド付き．`z_range=(1.0, 1.2)`で一部の高さだけ）．形の確認や，コーディングエージェントに見てもらうのに使えます．

**コマンドラインから：** `python -m gcoordinator check script.py`はスクリプトを実行し，その中で作られた`gc.GCode`ごとにreportを表示します（`--json`でJSON，`--images DIR`で画像も保存．エラーがあるかスクリプトが失敗すると終了ステータス1）．

**Bambu Labのプリンタ：** 名前を`.gcode.3mf`で終えると，Bambu Labの印刷ファイルを書き出します．SDカードにG-codeを入れる代わりに，Bambu Connectで無線で送れます．
```python
gcode.save("cylinder.gcode.3mf")
```
G-code，プリンタとフィラメント，予測時間とフィラメント使用量，プレビュー画像が入り，プリンタの画面にはレイヤー番号，進捗，残り時間が表示されます．（Bambu Studioで開くと表示はできますが，まだStudioからは印刷できません．）

## 設定
設定ファイルには，プリンタ，フィラメント，ベッド（プレート）の種類を名前で指定し，プリセットから変えたい値だけを書きます．

```json
{
    "machine": "Bambu Lab A1 mini 0.4 nozzle",
    "filament": "Bambu PETG Basic",
    "bed_type": "Cool Plate",
    "nozzle_temperature": 245,
    "print_speed": 60
}
```
```python
settings = gc.Settings.load("settings.json")
gcode = gc.GCode(paths, settings)
gcode.save("cylinder.gcode")
```

コードで直接`gc.GCode(paths, machine="...", filament="Bambu PETG Basic")`や`gc.Settings(machine="...", nozzle_temperature=245)`と書くこともできます．

- 値は，プリセット（プリンタ，フィラメント，プロセス）→ 設定 → Pathの設定 の順に，後のものが優先されます．
- `gc.show_settings(settings)`で，使われる全ての値とその出どころを確認できます．
- 単位はmm，mm/s，℃です．`fan_speed`は%です．
- 設定できる項目：`machine`，`filament`，`bed_type`，`origin`（`[x, y]`，省略時はベッド中央），`layer_height`，`print_speed`，`travel_speed`，`fan_speed`，`nozzle_temperature`，`bed_temperature`，`filament_diameter`，`extrusion_multiplier`，`retraction`，`retraction_distance`，`unretraction_distance`，`z_hop`，`z_hop_distance`，`retraction_minimum_travel`（これより短い移動（mm）では引き戻しとz hopをしない．省略時はプリンタの値，例えば1 mm）．
  ノズル径とベッドサイズはプリンタから取得されます．
- プリセットから取り込むのは値だけで，スライサーの規則（1層目の速度，層の時間によるファン制御など）は取り込みません．Pathに設定した値は必ずそのまま使われます．
  `print_speed`の既定値はプロセスの外壁速度，`fan_speed`はフィラメントの最大ファン速度です．
  フィラメントの最大体積流量を超えるPathがあると警告が出ます．
- 加熱には最初のPathの温度が使われます（start G-codeの1層目の温度）．

## プリンタ，フィラメント，ベッドの指定
- プリンタ：`gc.list_machines(search="a1 mini")`や`gc.list_machines(vendor="BBL")`で調べられます（Bambu Labのプリンタはベンダー名"BBL"です）．
- フィラメント：`gc.list_filaments("Bambu Lab A1 mini 0.4 nozzle")`で，そのプリンタで使えるものを調べられます．OrcaSlicerのプリセット名の`@...`より前の部分（例：`"Bambu PETG Basic"`）を指定すると，そのプリンタ用のプリセットが選ばれます．
- ベッドの種類：`gc.list_bed_types()`．省略するとプリンタの既定になります．
- start/end G-codeは`gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")`で確認できます．
- start G-codeがベッドとノズルを加熱する場合，gcoordinatorは加熱コマンドを追加しません．
- `gc.GCode(paths, ..., start_gcode=text, end_gcode=text)`で，その印刷だけstart/end G-codeを差し替えられます（`text = open("start.gcode").read()`）．
- プリンタのG-codeを恒久的に変更するには，`gc.machines.override_dir("<プリンタ名>")`（`~/.config/gcoordinator/machines/<プリンタ名>/`）に`start_gcode.txt`や`end_gcode.txt`を置きます．
  OrcaSlicerのプレースホルダ（`[bed_temperature_initial_layer_single]`や`{nozzle_temperature[0]}`など）が使えます．
- 改造したプリンタ（1.2mmノズルを付けたA1 miniなど）は，`gc.machines.override_dir("A1 mini 1.2")`のディレクトリに，元にするプリンタと違う値（`bed_size`，`printable_height`，`nozzle_diameter`）を書いた`machine.json`を置いて定義します．
  ```json
  {"inherits": "Bambu Lab A1 mini 0.8 nozzle", "nozzle_diameter": 1.2}
  ```
  start/end G-codeやフィラメントを含め，それ以外は元のプリンタから引き継がれます．その後`machine="A1 mini 1.2"`で指定できます．
- OrcaSlicerにないプリンタ（自作機など）は，`gc.machines.override_dir("My Printer")`のディレクトリに`machine.json`，`start_gcode.txt`，`end_gcode.txt`を置いて定義します．
  ```json
  {"bed_size": [220, 220], "printable_height": 250, "nozzle_diameter": 0.4}
  ```
  その後`machine="My Printer"`で指定できます．プリンタに依存しないフィラメント（`"Generic PLA"`など）が使えます．
