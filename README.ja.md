# gcoordinator

[English](https://github.com/tomohiron907/gcoordinator/blob/main/README.md) · **日本語**

**ノズルの通り道を書く．スライサーには描けない形を印刷する．**

![編み目や波打つ壁を持つ，印刷した5つの器](https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/hero.jpg)

実際に印刷したものの写真を並べました．3Dモデルは作っていませんし，スライサーも通していません．書いたのは，ノズルがどこを通るかを決めるPythonのスクリプトだけです．円に波を足し，次の層ではその波を少しずらす．交差した線が，そのまま編み目になります．

gcoordinatorは，その座標をお使いのプリンタ用のG-codeに変換するライブラリです．

## 20行で，花瓶ひとつ

<table>
<tr>
<td width="50%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/vase-printing.gif" alt="花瓶の編み目の壁をノズルが1層ずつ積み上げていく様子"></td>
<td width="50%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/woven-cup-photo.jpg" alt="同じ編み方で印刷した，凹凸のあるカップの写真"></td>
</tr>
<tr>
<td align="center">下のスクリプトが描く線（レンダリング）</td>
<td align="center">同じ編み方で印刷したもの（写真）</td>
</tr>
</table>

```python
import numpy as np
import gcoordinator as gc

a = np.linspace(0, 2 * np.pi, 800)                      # 1周
paths = []
for k in range(170):                                    # 1層ずつ
    bumps = 6 * np.sin(k / 15) * np.sin(3 * a)          # ゆるやかな3つの波が形になる
    weave = 2 * np.sin(44 * a + np.pi * k)              # 1層ごとに反転する44の波が編み目になる
    r = 45 + bumps + weave
    wall = gc.Path(r * np.cos(a), r * np.sin(a), np.full(800, 0.6 * (k + 1)))
    paths.append(wall)
    if k < 2:
        paths.append(gc.Infill.line(wall, spacing=0.8, angle=k * np.pi / 2))      # 底

gcode = gc.GCode(paths, {"machine": "Bambu Lab A1 mini 0.8 nozzle",
                         "layer_height": 0.6, "print_speed": 30})
gc.preview(gcode)                                       # ブラウザで回して見る
gcode.save("vase.gcode")                                # 印刷する
```

プログラムはこれで全部です．高さ10 cmで，印刷時間は約53分，PLAを57 gほど使います．

### 1行だけ変えてみる

`bumps`の式を書き換えてもう一度実行すると，別の花瓶になります．

<table>
<tr>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/vase-twist.jpg" alt="3つの山がねじれながら上がる花瓶"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/vase-belly.jpg" alt="胴が丸くふくらんだ花瓶"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/vase-flower.jpg" alt="上に向かって5枚の花びらのように開く花瓶"></td>
</tr>
<tr>
<td align="center">ねじる<br><code>6 * np.sin(3 * a + k / 20)</code></td>
<td align="center">ふくらませる<br><code>16 * np.sin(k / 54)</code></td>
<td align="center">咲かせる<br><code>14 * (k / 170) * np.sin(5 * a)</code></td>
</tr>
</table>

## 何を作りますか？

計算できる曲線なら，印刷できます．こちらも実物の写真です．それぞれ，出発点になるスクリプトがあります．

<table>
<tr>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/lamp.jpg" alt="細かい筋の入った丸いシェードの，灯ったペンダントライト"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/light-cup.jpg" alt="ゆらめく筋から光が透けるカップ"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/ripples.jpg" alt="薄いひだで波紋を描いた四角いパネル"></td>
</tr>
<tr>
<td align="center"><b>ランプ</b><br>100本の細い筋が，回りながら上がる球<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/lamp_shade.py">スクリプト</a></td>
<td align="center"><b>光をためるカップ</b><br>カーテンのようにゆれる筋<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/twist_cup.py">スクリプト</a></td>
<td align="center"><b>水面</b><br>立てて印刷した波紋<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/ripples_wall.py">スクリプト</a></td>
</tr>
<tr>
<td><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/envelope.jpg" alt="まっすぐな糸の重なりが曲面に見える，糸かけのような造形"></td>
<td><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/lissajous.jpg" alt="黒いリサージュ曲線を5行5列に並べた白いパネル"></td>
<td><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/gyroid.jpg" alt="ジャイロイドの曲面がむき出しになったトレイ"></td>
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

`pip install gcoordinator`でもインストールできます．上の花瓶を`vase.py`に貼り付け，プリンタ名をお使いのものに変えて実行してください．

```bash
uv run vase.py
```

ブラウザにプレビューが開きます．スクリプトを実行し直すと，同じタブが新しい形に変わります．

![ブラウザのビューアに表示した花瓶](https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/viewer.jpg)

## スクリプトからプリンタまで

**お使いのプリンタも，おそらく入っています．** start/end G-code，ベッドの大きさ，温度，速度は，[OrcaSlicer](https://github.com/SoftFever/OrcaSlicer)のプロファイルから取得します．プリンタとノズルの組み合わせは約1,200種類です．名前は`gc.list_machines(search="a1 mini")`のように調べられます．[自作のプリンタも登録できます](https://gcoordinator.readthedocs.io/ja/latest/tutorials/tutorial_5.html)．

**印刷する前に確かめます．** ベッドからはみ出す点があると，G-codeは書き出されません．レポートには，大きさ，時間，フィラメント量のほか，宙に浮いた線，衝突，厚すぎる層や薄すぎる層の警告が出ます．

```bash
uv run python -m gcoordinator check vase.py
```

**Bambu Labのプリンタには無線で送れます．** ファイル名の終わりを次のようにして，Bambu Connectで送ってください．

```python
gcode.save("vase.gcode.3mf")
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
| `gc.save_image(paths, "vase.png")` | 画像に描き出す |

層は平らでなくても構いません．zも点ごとに自由に決められます（[Non-planarプリント](https://gcoordinator.readthedocs.io/ja/latest/tutorials/non_planar.html)）．

チュートリアル，すべての設定，APIリファレンスは[ドキュメント](https://gcoordinator.readthedocs.io/ja/latest/)にあります．0.xをお使いだった方は[移行ガイド](https://gcoordinator.readthedocs.io/ja/latest/guides/migration.html)をご覧ください．

## 仲間たち

- **gcoordinator**：このライブラリ．ほかのすべての土台
- [G-coordinator](https://github.com/tomohiron907/G-coordinator)：エディタと3D表示を備えた，macOSとWindows用のデスクトップアプリ
- [gcoordinator for VS Code](https://github.com/tomohiron907/gcoordinator-extension)：スクリプトの横に出るライブプレビュー
- [VibePrinting](https://github.com/tomohiron907/VibePrinting)：コーディングエージェントと話しながら作る

## ライセンス

[MIT](https://github.com/tomohiron907/gcoordinator/blob/main/LICENSE)
