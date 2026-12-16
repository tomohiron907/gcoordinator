
# What is gcoordinator?
<img src="https://github.com/tomohiron907/G-coordinator/blob/main/img/G-coordinator.png?raw=true" width="100" height="100">

gcoordinator is a library used to generate G-code for 3D printers using Python. <br>
The development started with extracting the G-code generation engine from the GUI application G-coordinator [https://github.com/tomohiron907/G-coordinator].

With this library alone, you can perform 3D modeling, preview, G-code generation, and export. <br>
In the upcoming version 3 series of the GUI application, the plan is to fully migrate the internal generation engine to this library.

# Installation
We strongly recommend setting up your environment with [uv](https://docs.astral.sh/uv/):

```bash
uv init --python 3.12 my-prints
cd my-prints
uv add gcoordinator
uv run main.py
```

The dependencies pin specific versions, so gcoordinator must live in its own
virtual environment — uv creates and manages one for you. Python 3.12 is
recommended because the pinned numpy has no prebuilt wheels for 3.13 and later.

`pip install gcoordinator` still works if you prefer to manage the environment
yourself.

# What is G-code?
In essence, the G-code used in 3D printing primarily consists of a series of coordinates where the nozzle moves. 
<br>It also includes parameters such as extrusion amount and movement speed, but these are automatically set and calculated within the library.
<br>
Therefore, when using the library for modeling, the only consideration needed is the three-dimensional coordinate sequence along which the nozzle moves.

# Usage
Below is a sample code for creating the simplest cylinder using the library:
```python
import gcoordinator as gc
import numpy as np


full_object = []
for height in range(100):
    arg  = np.linspace(0, 2*np.pi, 100)
    x = 10 * np.cos(arg)
    y = 10 * np.sin(arg)
    z = np.full_like(x, (height+1) * 0.2)
    wall = gc.Path(x, y, z)
    
    full_object.append(wall)

gc.preview(full_object)

gcode = gc.GCode(full_object, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save('PATH OF YOUR G-CODE FILE TO SAVE')

```

## modeling
```python
for layer in range(100):
```
iterating through each layer using a for loop, ranging from layer 0 to layer 99.

<br>
Next, we set the angle (arg) in a numpy array from 0 to 2π to draw a circle.
<br>
Since the number of elements is set to 100, an exact regular 99-gon will be modeled.
If the radius is fixed at 10, the x coordinate is calculated as follows:

```python
radius×cos(arg)
```

The y coordinate is calculated as follows: <br>
```python
radius×sin(arg)
```
<br>

```python
z = np.full_like(x, (height+1) * 0.2)
```

As for the z coordinate in the height direction, an array with the same number of elements as arg is initialized with a value according to height.
<br>
The reason for adding 1 is that even if the height starts from 0, we want the first layer to be printed at a height of 0.2.

```python
wall = Path(x,y,z)
```

Create a Path from the x, y, and z coordinate sequences calculated above.

```python
full_object.append(wall)
```

Add the created Path to a list called full_object.
full_object is a list that stores all the Paths to be printed in the order of printing.
<br>
Note that the end point of the nth Path and the start point of the n+1th Path are automatically traveled.

## preview
```python
gc.preview(full_object)
```

Displays the modeling result. It automatically detects the frontend in use, so the same code
previews correctly on both the G-coordinator app and the gcoordinator VSCode extension.
`gc.gui_export(full_object)` is kept as an alias of `gc.preview()` for backwards compatibility.

## G-code generation
```python
gcode = gc.GCode(full_object, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save('PATH OF YOUR G-CODE FILE TO SAVE')
```

Convert all the Paths stored in full_object to G-code for your printer and save it.
The printer is required. Its start/end G-code, bed size and nozzle diameter, and the
default temperatures, speeds and other values of its filament and process, are taken from
[OrcaSlicer](https://github.com/SoftFever/OrcaSlicer)'s profiles (downloaded on first use and cached).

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
gcode = gc.GCode(full_object, settings)
gcode.save("cylinder.gcode")
```

or in code: `gc.GCode(full_object, machine="...", filament="Bambu PETG Basic")` or
`gc.Settings(machine="...", nozzle_temperature=245)`.

- Values are resolved in this order, later winning: preset (printer, filament, process) → settings → Path attribute → per segment value (`segment_print_speed`, ...).
- `gc.show_settings(settings)` lists every value in effect and where it came from.
- Units: mm, mm/s, °C; `fan_speed` in percent.
- Settings: `machine`, `filament`, `bed_type`, `origin` (`[x, y]`, default: bed center), `layer_height`, `print_speed`, `travel_speed`, `fan_speed`, `nozzle_temperature`, `bed_temperature`, `filament_diameter`, `extrusion_multiplier`, `retraction`, `retraction_distance`, `unretraction_distance`, `z_hop`, `z_hop_distance`.
  The nozzle diameter and bed size come from the printer.
- Only values are taken from the presets, not slicer rules (first layer speeds, cooling by layer time, ...): a value set on a Path is always used as it is.
  `print_speed` defaults to the process' outer wall speed and `fan_speed` to the filament's maximum fan speed.
  A warning is shown when a path needs more flow than the filament's maximum volumetric speed.
- The first path's temperatures are used to heat up (the start G-code's first layer temperatures).
- Settings files of gcoordinator < 1.0 are converted with `gc.Settings.from_legacy("old.json").save("settings.json")`.

## Choosing the printer, filament and bed type
- Printers: `gc.list_machines(search="a1 mini")` or `gc.list_machines(vendor="BBL")` (Bambu Lab printers are under the vendor name "BBL").
- Filaments of a printer: `gc.list_filaments("Bambu Lab A1 mini 0.4 nozzle")`. Give the name without the `@...` part of OrcaSlicer's preset names
  (e.g. `"Bambu PETG Basic"`); the preset made for the printer is chosen.
- Bed types: `gc.list_bed_types()`. The default is the printer's.
- Check the start/end G-code with `gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")`.
- If the start G-code already heats the bed and nozzle, gcoordinator does not add its own heating commands.
- `gcode.start_gcode("file")` / `gcode.end_gcode("file")` replace the printer's start/end G-code for one print.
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

# gcoordinaとは？
<img src="https://github.com/tomohiron907/G-coordinator/blob/main/img/G-coordinator.png?raw=true" width="100" height="100">

gcoordinatorは，pythonを用いて3Dプリンタ用G-codeを生成するためのライブラリです．<br>
GUIアプリのG-coordinator[https://github.com/tomohiron907/G-coordinator] のG-code生成エンジンの切り出しを発端に開発開始しました．
<br>
このライブラリ一つで，3次元の造形，プレビュー，G-codeの生成，書き出しが可能です．
<br>
GUIアプリのver3系列では，内部の生成エンジンを完全にこのライブラリに移行する予定です．

# インストール
環境構築には[uv](https://docs.astral.sh/uv/)を使うことを強くお勧めします．

```bash
uv init --python 3.12 my-prints
cd my-prints
uv add gcoordinator
uv run main.py
```

依存ライブラリの中にバージョンが固定されているものがあるため，gcoordinatorは専用の仮想環境で使う必要があります．
uvを使えば仮想環境の作成と管理は自動で行われます．
<br>
Python 3.12を推奨しているのは，固定されているnumpyのバージョンに3.13以降向けのビルド済みwheelが無いためです．

環境を自分で管理する場合は`pip install gcoordinator`でもインストールできます．


# G-codeとは
そもそも，3Dプリンタで用いるG-codeとは，その大部分がノズルが移動していく座標列です．
他にも，押し出し量や移動スピードなどのパラメータも含まれますが，これらはライブラリ内で自動的に設定，計算されます．
<br>
従って，ライブラリを使用して造形を行う時に，考慮する必要があるのは，ノズルの移動していく3次元の座標列のみです．

# 使い方
以下に，最もシンプルな円柱を造形するためのサンプルコードを示します．
```python
import gcoordinator as gc
import numpy as np


full_object = []
for height in range(100):
    arg  = np.linspace(0, 2*np.pi, 100)
    x = 10 * np.cos(arg)
    y = 10 * np.sin(arg)
    z = np.full_like(x, (height+1) * 0.2)
    wall = gc.Path(x, y, z)
    
    full_object.append(wall)

gc.preview(full_object)

gcode = gc.GCode(full_object, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save('PATH OF YOUR G-CODE FILE TO SAVE')

```
## 3次元造形
```python
for layer in range(100):
```
for文で各レイヤーについて繰り返しをしています．0層目から99層目まで繰り返されるイメージです．

<br>
次に，円を描くために，角度(arg)をnumpy arrayで0から2πの範囲で設定しています．
<br>
要素数は100としているため，正確には，正99角形が造形されます．
半径は10で固定すると，

x座標は， 
```python
半径×cos(arg)
```

y座標は， 
```python
半径×sin(arg)
```
より計算できます．

```python
z = np.full_like(x, (height+1) * 0.2)
```

高さ方向のz座標に関しては，argと同じ要素数のarrayをheightに応じて値を初期化しています．
<br>1を足しているのは，heightが0から始まっても，第一層目は高さ0.2の場所に印刷して欲しいからです．

```python
wall = Path(x,y,z)
```

上で計算したx,y,z座標列のPathを作成しています．

```python
full_object.append(wall)
```

作成したPathをfull_objectというリストに追加しています．
full_objectは，印刷すべき全てのPathを印刷順に格納したリストです．
<br>
なお，n番目のPathの終点とn+1番目のPathの始点とは，自動でトラベルするようになっています．

## プレビュー
```python
gc.preview(full_object)
```

造形結果を表示します．使用中のフロントエンドを自動で判別するため，同じコードでG-coordinatorアプリでも，
VSCode拡張機能のgcoordinator-extensionでもプレビューできます．
`gc.gui_export(full_object)`は後方互換のため`gc.preview()`のエイリアスとして残されています．

## G-codeの生成
```python
gcode = gc.GCode(full_object, machine="Bambu Lab A1 mini 0.4 nozzle")
gcode.save('PATH OF YOUR G-CODE FILE TO SAVE')
```

full_objectに格納された全てのPathを，指定したプリンタ用のG-codeに変換して保存します．
プリンタの指定は必須です．start/end G-code，ベッドサイズ，ノズル径，そしてフィラメントとプロセスの温度・速度などの既定値は，
[OrcaSlicer](https://github.com/SoftFever/OrcaSlicer)のプロファイルから取得されます（初回にダウンロードしてキャッシュします）．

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
gcode = gc.GCode(full_object, settings)
gcode.save("cylinder.gcode")
```

コードで直接`gc.GCode(full_object, machine="...", filament="Bambu PETG Basic")`や`gc.Settings(machine="...", nozzle_temperature=245)`と書くこともできます．

- 値は，プリセット（プリンタ，フィラメント，プロセス）→ 設定 → Pathの属性 → セグメントごとの値（`segment_print_speed`など）の順に，後のものが優先されます．
- `gc.show_settings(settings)`で，使われる全ての値とその出どころを確認できます．
- 単位はmm，mm/s，℃です．`fan_speed`は%です．
- 設定できる項目：`machine`，`filament`，`bed_type`，`origin`（`[x, y]`，省略時はベッド中央），`layer_height`，`print_speed`，`travel_speed`，`fan_speed`，`nozzle_temperature`，`bed_temperature`，`filament_diameter`，`extrusion_multiplier`，`retraction`，`retraction_distance`，`unretraction_distance`，`z_hop`，`z_hop_distance`．
  ノズル径とベッドサイズはプリンタから取得されます．
- プリセットから取り込むのは値だけで，スライサーの規則（1層目の速度，層の時間によるファン制御など）は取り込みません．Pathに設定した値は必ずそのまま使われます．
  `print_speed`の既定値はプロセスの外壁速度，`fan_speed`はフィラメントの最大ファン速度です．
  フィラメントの最大体積流量を超えるPathがあると警告が出ます．
- 加熱には最初のPathの温度が使われます（start G-codeの1層目の温度）．
- gcoordinator 1.0より前の設定ファイルは`gc.Settings.from_legacy("old.json").save("settings.json")`で変換できます．

## プリンタ，フィラメント，ベッドの指定
- プリンタ：`gc.list_machines(search="a1 mini")`や`gc.list_machines(vendor="BBL")`で調べられます（Bambu Labのプリンタはベンダー名"BBL"です）．
- フィラメント：`gc.list_filaments("Bambu Lab A1 mini 0.4 nozzle")`で，そのプリンタで使えるものを調べられます．OrcaSlicerのプリセット名の`@...`より前の部分（例：`"Bambu PETG Basic"`）を指定すると，そのプリンタ用のプリセットが選ばれます．
- ベッドの種類：`gc.list_bed_types()`．省略するとプリンタの既定になります．
- start/end G-codeは`gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")`で確認できます．
- start G-codeがベッドとノズルを加熱する場合，gcoordinatorは加熱コマンドを追加しません．
- `gcode.start_gcode("file")` / `gcode.end_gcode("file")`で，その印刷だけstart/end G-codeを差し替えられます．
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
