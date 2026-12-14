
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
```

Convert all the Paths stored in full_object to G-code for your printer.
The printer is required: its start/end G-code, bed size and nozzle diameter are taken from
[OrcaSlicer](https://github.com/SoftFever/OrcaSlicer)'s printer profiles
(downloaded on first use and cached), so you do not set them yourself.

```python
gcode.save('PATH OF YOUR G-CODE FILE TO SAVE')
```

Save the G-code.

## Choosing the printer
- Find the exact name with `gc.list_machines(search="a1 mini")` or `gc.list_machines(vendor="BBL")` (Bambu Lab printers are under the vendor name "BBL").
- Check its start/end G-code with `gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")`.
- The printer can also be set in the settings file as `"Hardware": {"machine": "..."}` (used by the G-coordinator GUI). The `machine=` argument takes precedence.
- Objects are placed at the center of the printer's bed. Set `"Print": {"origin": {"x": ..., "y": ...}}` in the settings file to place them elsewhere.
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
  Everything else, including the start/end G-code, comes from that printer. Then use `machine="A1 mini 1.2"`.
- A printer OrcaSlicer does not know (e.g. a self-built one) is defined by a directory
  `gc.machines.override_dir("My Printer")` with `machine.json`, `start_gcode.txt` and `end_gcode.txt`:
  ```json
  {"bed_size": [220, 220], "printable_height": 250, "nozzle_diameter": 0.4}
  ```
  Then use `machine="My Printer"`.
- The bed size and nozzle diameter are no longer read from the settings file
  (`Print.nozzle.nozzle_diameter`, `Hardware.bed_size`, `Hardware.kinematics` and `Kinematics` are ignored with a warning).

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
```

full_objectに格納された全てのPathを，指定したプリンタ用のG-codeに変換します．
プリンタの指定は必須です．start/end G-code，ベッドサイズ，ノズル径は
[OrcaSlicer](https://github.com/SoftFever/OrcaSlicer)のプリンタプロファイルから取得されるため（初回にダウンロードしてキャッシュします），自分で設定する必要はありません．

```python
gcode.save('PATH OF YOUR G-CODE FILE TO SAVE')
```

G-codeを保存します．

## プリンタの指定
- 正確な名前は`gc.list_machines(search="a1 mini")`や`gc.list_machines(vendor="BBL")`で調べられます（Bambu Labのプリンタはベンダー名"BBL"です）．
- start/end G-codeは`gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")`で確認できます．
- 設定ファイルに`"Hardware": {"machine": "..."}`と書いても指定できます（G-coordinator GUIはこちらを使います）．`machine=`引数の方が優先されます．
- 造形物はプリンタのベッド中央に配置されます．別の位置に置く場合は設定ファイルに`"Print": {"origin": {"x": ..., "y": ...}}`を書きます．
- start G-codeがベッドとノズルを加熱する場合，gcoordinatorは加熱コマンドを追加しません．
- `gcode.start_gcode("file")` / `gcode.end_gcode("file")`で，その印刷だけstart/end G-codeを差し替えられます．
- プリンタのG-codeを恒久的に変更するには，`gc.machines.override_dir("<プリンタ名>")`（`~/.config/gcoordinator/machines/<プリンタ名>/`）に`start_gcode.txt`や`end_gcode.txt`を置きます．
  OrcaSlicerのプレースホルダ（`[bed_temperature_initial_layer_single]`や`{nozzle_temperature[0]}`など）が使えます．
- 改造したプリンタ（1.2mmノズルを付けたA1 miniなど）は，`gc.machines.override_dir("A1 mini 1.2")`のディレクトリに，元にするプリンタと違う値（`bed_size`，`printable_height`，`nozzle_diameter`）を書いた`machine.json`を置いて定義します．
  ```json
  {"inherits": "Bambu Lab A1 mini 0.8 nozzle", "nozzle_diameter": 1.2}
  ```
  start/end G-codeを含め，それ以外は元のプリンタから引き継がれます．その後`machine="A1 mini 1.2"`で指定できます．
- OrcaSlicerにないプリンタ（自作機など）は，`gc.machines.override_dir("My Printer")`のディレクトリに`machine.json`，`start_gcode.txt`，`end_gcode.txt`を置いて定義します．
  ```json
  {"bed_size": [220, 220], "printable_height": 250, "nozzle_diameter": 0.4}
  ```
  その後`machine="My Printer"`で指定できます．
- ベッドサイズとノズル径は設定ファイルから読まなくなりました（`Print.nozzle.nozzle_diameter`，`Hardware.bed_size`，`Hardware.kinematics`，`Kinematics`は警告を出して無視されます）．
