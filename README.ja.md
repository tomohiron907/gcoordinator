# gcoordinator

[English](https://github.com/tomohiron907/gcoordinator/blob/main/README.md) · **日本語**

**ノズルの通り道を書く．スライサーには描けない形を印刷する．**

![編み目や波打つ壁を持つ，印刷した5つの器](.github/images/hero.jpg)

実際に印刷したものの写真を並べました．3Dモデルは作っていませんし，スライサーも通していません．書いたのは，ノズルがどこを通るかを決めるPythonのスクリプトだけです．円に波を足し，次の層ではその波を少しずらす．交差した線が，そのまま編み目になります．

gcoordinatorは，その座標をお使いのプリンタ用のG-codeに変換するライブラリです．

## 20行で，カップひとつ

<table>
<tr>
<td width="50%"><img src=".github/images/cup-printing.gif" alt="編み目と凹凸のあるカップの壁を，ノズルが1層ずつ積み上げていく様子"></td>
<td width="50%"><img src=".github/images/woven-cup-photo.jpg" alt="印刷した白いカップ"></td>
</tr>
<tr>
<td align="center">下のスクリプトが描く線</td>
<td align="center">印刷したカップ</td>
</tr>
</table>

```python
import numpy as np
import gcoordinator as gc

a = np.linspace(0, 2 * np.pi, 1200)                         # 1周
paths = []
for k in range(88):                                         # 1層ずつ
    r = 27 + 9 * np.sin(np.pi / 2 * min(k / 20, 1))         # 丸い底から壁へ広がる
    if k >= 8:
        bumps = 4 * np.sin((k - 8) / 5) * np.sin(6 * a)     # 上下にも周りにもゆるやかな波が形になる
        weave = np.sin(72 * a + np.pi * k)                  # 1層ごとに反転する細かい波が編み目になる
        r = r + bumps + weave
    wall = gc.Path(r * np.cos(a), r * np.sin(a), np.full(1200, k + 1.0))
    paths.append(wall)
    if k < 2:
        paths.append(gc.Infill.line(wall, spacing=0.8, angle=k * np.pi / 2))      # 底

gcode = gc.GCode(paths, {"machine": "Bambu Lab A1 mini 0.8 nozzle",
                         "layer_height": 1.0, "print_speed": 20})
gc.preview(gcode)                                           # ブラウザで回して見る
gcode.save("cup.gcode")                                     # 印刷する
```

プログラムはこれで全部です．高さ9 cmで，印刷時間は約32分，PLAを37 gほど使います．

### 1行だけ変えてみる

`bumps`の式を書き換えてもう一度実行すると，別のカップになります．

<table>
<tr>
<td width="33%"><img src=".github/images/cup-twist.jpg" alt="5つの山がねじれながら上がるカップ"></td>
<td width="33%"><img src=".github/images/cup-belly.jpg" alt="胴が丸くふくらんだカップ"></td>
<td width="33%"><img src=".github/images/cup-flower.jpg" alt="上に向かって6枚の花びらのように開くカップ"></td>
</tr>
<tr>
<td align="center">ねじる<br><code>5 * np.sin((k - 8) / 52) * np.sin(5 * a + k / 12)</code></td>
<td align="center">ふくらませる<br><code>9 * np.sin((k - 8) / 26)</code></td>
<td align="center">咲かせる<br><code>10 * ((k - 8) / 80) ** 2 * np.sin(6 * a)</code></td>
</tr>
</table>

## 何を作りますか？

計算できる曲線なら，印刷できます．こちらも実物の写真です．それぞれ，出発点になるスクリプトがあります．

<table>
<tr>
<td width="33%"><img src=".github/images/lamp.jpg" alt="細かい筋の入った丸いシェードの，灯ったペンダントライト"></td>
<td width="33%"><img src=".github/images/light-cup.jpg" alt="ゆらめく筋から光が透けるカップ"></td>
<td width="33%"><img src=".github/images/ripples.jpg" alt="薄いひだで波紋を描いた四角いパネル"></td>
</tr>
<tr>
<td align="center"><b>ランプ</b><br>100本の細い筋が，回りながら上がる球<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/lamp_shade.py">スクリプト</a></td>
<td align="center"><b>光をためるカップ</b><br>カーテンのようにゆれる筋<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/twist_cup.py">スクリプト</a></td>
<td align="center"><b>水面</b><br>立てて印刷した波紋<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/ripples_wall.py">スクリプト</a></td>
</tr>
<tr>
<td><img src=".github/images/envelope.jpg" alt="まっすぐな糸の重なりが曲面に見える，糸かけのような造形"></td>
<td><img src=".github/images/lissajous.jpg" alt="黒いリサージュ曲線を5行5列に並べた白いパネル"></td>
<td><img src=".github/images/gyroid.jpg" alt="ジャイロイドの曲面がむき出しになったトレイ"></td>
</tr>
<tr>
<td align="center"><b>糸かけ</b><br>糸はすべて直線．曲線に見えるのはその縁<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/envelope_line.py">スクリプト</a></td>
<td align="center"><b>壁に飾る数学</b><br>リサージュ曲線の一覧表<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/Lissajous_curve_table.py">スクリプト</a></td>
<td align="center"><b>主役になったインフィル</b><br>隠さずに見せるジャイロイド<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/gyroid_infill.py">スクリプト</a></td>
</tr>
</table>

迷路，コッホ曲線やヒルベルト曲線，蓋つきの箱，ティッシュケースなど，[ほかのスクリプト](https://github.com/tomohiron907/G-coordinator/tree/main/examples)もあります．

## はじめる

Python 3.10以降が必要です．[uv](https://docs.astral.sh/uv/)を使う場合：

```bash
uv init my-prints
cd my-prints
uv add gcoordinator
```

`pip install gcoordinator`でもインストールできます．上のカップを`cup.py`に貼り付け，プリンタ名をお使いのものに変えて実行してください．

```bash
uv run cup.py
```

ブラウザにプレビューが開きます．スクリプトを実行し直すと，同じタブが新しい形に変わります．

![ブラウザのビューアに表示したカップ](.github/images/viewer.jpg)

## スクリプトからプリンタまで

**お使いのプリンタも，おそらく入っています．** start/end G-code，ベッドの大きさ，温度，速度は，[OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer)のプロファイルから取得します．プリンタとノズルの組み合わせは約1,200種類です．名前は`gc.list_machines(search="a1 mini")`のように調べられます．[自作のプリンタも登録できます](https://gcoordinator.readthedocs.io/ja/latest/tutorials/tutorial_5.html)．

**印刷する前に確かめます．** ベッドからはみ出す点があると，G-codeは書き出されません．レポートには，大きさ，時間，フィラメント量のほか，宙に浮いた線，衝突，厚すぎる層や薄すぎる層の警告が出ます．

```bash
uv run python -m gcoordinator check cup.py
```

**完成した姿を先に見られます．** 任意の機能で，裏側でBlenderを使い，1本1本の線まで描いた完成イメージをフィラメントの色で作ります．1行目は最初の1回だけ必要です（約400 MBをダウンロードします）．

```bash
uv run python -m gcoordinator render --setup
uv run python -m gcoordinator render cup.py --color "#2F6DB5"
```

**Bambu Labのプリンタには無線で送れます．** ファイル名の終わりを次のようにして，Bambu Connectで送ってください．

```python
gcode.save("cup.gcode.3mf")
```

## 言葉で作る

[**VibePrinting**](https://github.com/tomohiron907/VibePrinting)は，gcoordinatorのスクリプトを一緒に書いてくれるClaude Codeのskillです．形を言葉で伝え，3Dで見て，直したいところを話すだけです．

ほかのコーディングエージェント向けには，API全体を1ページにまとめたガイドをパッケージに同梱しています．プロジェクトの`AGENTS.md`や`CLAUDE.md`に，次の文を加えてください．

```
Before writing code with gcoordinator, run `python -m gcoordinator guide` and follow it.
After changing a script, run `python -m gcoordinator check script.py --images check/`,
read the report and look at the images before printing.
```

## 部品

| 書き方 | できること |
|---|---|
| `gc.Path(x, y, z)` | ノズルが印刷する線．単位はmmで，(0, 0)はベッドの中央．`print_speed`，`fan_speed`，`extrusion_multiplier`などの設定をPathごとに，一部は点ごとに指定できる |
| `gc.Infill` | 閉じたPathの中を埋める．`gyroid`，`schwartz_p`，`line`，`grid`，`triangle`と，自分で書いたf(x, y, z) = 0で埋める`implicit` |
| `gc.Transform` | Pathの移動`move`，回転`rotate`，拡大縮小`scale`，オフセット`offset` |
| `gc.Travel` | Pathの間でノズルが通る道を決める |
| `gc.GCode(paths, machine=...)` | PathをG-codeにする．`save()`で保存，`report()`で確認 |
| `gc.preview(paths)` | 3Dで見る |
| `gc.save_image(paths, "cup.png")` | 画像に描き出す |
| `gc.render(paths, "cup.png")` | 完成イメージを作る（任意，Blenderを使用） |

層は平らでなくても構いません．zも点ごとに自由に決められます（[Non-planarプリント](https://gcoordinator.readthedocs.io/ja/latest/tutorials/non_planar.html)）．

チュートリアル，すべての設定，APIリファレンスは[ドキュメント](https://gcoordinator.readthedocs.io/ja/latest/)にあります．0.xをお使いだった方は[移行ガイド](https://gcoordinator.readthedocs.io/ja/latest/guides/migration.html)をご覧ください．

## 仲間たち

- **gcoordinator**：このライブラリ．ほかのすべての土台
- [G-coordinator](https://github.com/tomohiron907/G-coordinator)：エディタと3D表示を備えた，macOSとWindows用のデスクトップアプリ
- [gcoordinator for VS Code](https://github.com/tomohiron907/gcoordinator-extension)：スクリプトの横に出るライブプレビュー
- [VibePrinting](https://github.com/tomohiron907/VibePrinting)：コーディングエージェントと話しながら作る

## ライセンス

[MIT](https://github.com/tomohiron907/gcoordinator/blob/main/LICENSE)
