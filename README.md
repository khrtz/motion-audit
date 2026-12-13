<h1 align="center">motion-audit</h1>

<h3 align="center">キャラクターのアニメーションの品質を数値で検査するライブラリ。足の滑り、足の速さ、ループの継ぎ目、膝とねじれの裏返り。</h3>

<p align="center">
  日本語 ・ <a href="README.en.md">English</a>
</p>

<p align="center">
  <img alt="license MIT" src="https://img.shields.io/badge/license-MIT-f47230?style=flat-square">
  <img alt="Python 3.10〜3.13" src="https://img.shields.io/badge/python-3.10%E2%80%933.13-666666?style=flat-square">
  <img alt="依存は numpy だけ" src="https://img.shields.io/badge/deps-numpy%20only-666666?style=flat-square">
</p>

<p align="center">
  <img src="docs/images/hero.png" alt="左：合成した正しい歩き。接地中のつま先は動かない。右：同じ歩きで、接地した足が移動速度の 30 % で前へずれるもの。接地中の地面上の速さをオレンジで塗り、検査は不合格になる。" width="900">
</p>

**motion-audit** は、関節の位置の時系列（BVH、glTF / GLB、または自分の配列）を読み、検査項目ごとに
値・閾値・合否を返します。ふだんは動画を見つめて探している問題を数値で見つけます。地面を滑る足、
ゲームがキャラクターを動かす速さに合わない歩幅、移動の向きと違う向きに歩く体、閉じないループ、
床より下に入った関節、逆に曲がる膝や向きが反転する膝、1 コマで裏返る腕のねじれ。

依存は numpy だけで、Python が動けばどこでも動きます（Blender もゲームエンジンも要りません）。

## 何が解けるのか

足の滑りは動画で見えますが、原因も、直して良くなったかどうかも動画では分かりません。このライブラリの
元になったゲームの開発では、敵が滑って見える原因を最初は「攻撃しながら移動しているから」と見立て、
外れました。接地している足の地面上の移動を毎フレーム測って原因に順位を付けると、本当の原因
（移動の向きと違う方を向いていたこと、表示用の押し離しが立っている人物を動かしていたこと、位置の量子化）
が分かりました。2 回の修正で、滑りの合計は 1/19〜1/42 になりました。

| | 動画を目で見る | エンジンや DCC の足の固定・IK | motion-audit |
|---|---|---|---|
| 量が分かる | いいえ | いいえ（滑りを隠す） | m、比、コマ数を閾値つきで |
| 原因が分かる | 推測 | いいえ | 滑りを速さの不一致と向きの不一致に分ける。1 歩ごとの足の速さの比 |
| ゲームが動かすその場のクリップ | 難しい | 対象外 | 画面に見える世界で判定（`root_velocity`） |
| 書き出しの約束 | いいえ | いいえ | ループの継ぎ目、床へのめり込み、接地の速さとゲームの速さ、変種のクリップの長さ |
| 姿勢の破綻 | そのコマを見つければ | 原因になることもある | 膝の逆向き、膝の反転、ねじれの裏返りをコマ単位で |

## インストール

```bash
pip install git+https://github.com/khrtz/motion-audit
```

CLI と BVH / glTF の読み込みは numpy だけで動きます。`scripts/make_figures.py` を動かすときは
`pip install "motion-audit[figures] @ git+https://github.com/khrtz/motion-audit"` で matplotlib を足します。

## 使い方

```python
from motion_audit import audit, synthetic

clip = synthetic.walk(slide=0.3)            # 接地した足がずれる、式で作った歩き
report = audit(clip, expected_speed=1.2)    # ゲームはこのキャラクターを 1.2 m/s で動かす
print(report.passed)                        # False
print(report["foot_speed_ratio"].detail["mean_ratio"])   # 1.43（= 1 / 0.7）
print(report.to_markdown())
```

```
| check | value | limit | result |
|---|---:|---|---|
| foot_slide_total | 0.788 m |  | info |
| foot_slide_moving | 0.3 x travel speed | <= 0.1 | FAIL |
| foot_slide_standing | no planted foot while the root stands | <= 0.03 | skipped |
| foot_speed_ratio | 0 of stance time | >= 0.95 of stance time in 0.9-1.1 | FAIL |
| slide_heading_share | 0 of slide |  | info |
| stance_speed_spread | 0.054 x mean | <= 0.25 | PASS |
| speed_match | 0.298 relative error | <= 0.1 | FAIL |
| loop_seam | 0 mm | <= 2 | PASS |
| floor_penetration | 0 mm | <= 5 | PASS |
| knee_reversal | 0 frames | 0 | PASS |
| knee_flip | 0 steps | 0 | PASS |
| twist_flip | 7.499 deg/frame | <= 90 | PASS |
| joint_rom | 0 frames | 0 (knee <= 160 deg, elbow <= 160 deg) | PASS |
```

ファイルや自分の配列から：

```python
from motion_audit import Clip, audit, load

clip = load("walk.bvh", loop=True)                       # 単位は cm か m を推定、Y が上
clip = load("hero.glb", animation="Run", fps=30,          # glTF のアニメーションを 1 つ、30 fps で標本化
            loop=True, root_velocity=[0, 0, 3.2])         # ゲームが +Z へ 3.2 m/s で動かす、その場のクリップ
clip = Clip(positions, joint_names, fps=60, up="z",      # (frames, joints, 3)、単位は m
            skeleton={"hips": "root", "knee_l": "LKnee", "ankle_l": "LAnk", "toe_l": "LToe"})
print(audit(clip).to_markdown(details=True))
```

コマンドライン（不合格の項目があれば終了コード 1）：

```bash
motion-audit walk.bvh --loop --expect-speed 1.2
motion-audit hero.glb --animation Run --root-velocity 0,0,3.2 --json
```

## API の要点

| 名前 | 内容 |
|---|---|
| `Clip(positions, joint_names, fps, skeleton="auto", rotations=None, parents=None, up="y", loop=False, loop_closed=True, root_velocity=None, floor_height=0.0, ground_offset={}, name="clip")` | 入力。`positions` はワールドの関節位置 `(frames, joints, 3)`、単位は m。`rotations`（ワールド、`(frames, joints, 3, 3)`）は `twist_flip` にだけ要る。`root_velocity` を渡すと、その場のクリップをゲームがその速度で動かすものとして扱う。`ground_offset` は関節から足裏までの距離（`{"toe_l": 0.02}`）。 |
| `audit(clip, thresholds=DEFAULT, expected_speed=None, only=None) -> Report` | すべての検査（または `only` の群）を実行する。 |
| `Report` | `.passed`、`.failures`、`report["名前"]`、`.to_markdown(details=False)`、`.to_dict()`、`.to_json()`。 |
| `Check` | `name`、`value`、`unit`、`limit`、`passed`（True / False、情報だけの項目は None）、`skipped`（飛ばした理由）、`detail`（辞書）。 |
| `Thresholds`、`DEFAULT` | 閾値をすべて名前付きで持つ。根拠は [docs/thresholds.md](docs/thresholds.md)。 |
| `check_variant(base, variant)` | クリップの組（`{名前: Clip}`）の比較。名前が同じ、長さの差が 0.02 秒以内、ループかどうかが同じ。 |
| `rom.peak_to_peak(clip)`、`rom.compare(a, b)` | 関節ごとの可動域と、作り直したクリップと元のクリップの比。 |
| `load`、`load_bvh`、`load_gltf`、`loaders.animation_names` | 読み込み。BVH は自前の解析と順運動学で、End Site は `<親>_End` という関節として残す。glTF / GLB は LINEAR・STEP・CUBICSPLINE のキーに対応し、ノードの木全体で順運動学を計算し、最初のスキンの関節を使う。 |
| `skeletons.MIXAMO`、`skeletons.UAL`、`skeletons.resolve` | 骨の名前と役割の対応。`"auto"` は一番多くの役割が見つかる命名を選ぶ。`mixamorig:` のような接頭辞は無視する。 |
| `synthetic.walk(...)`、`synthetic.stand(...)` | 式で作るクリップ。不具合ごとに切り替えがある（テストと図で使う）。 |

役割：`hips`、`hip_l/r`、`knee_l/r`、`ankle_l/r`、`toe_l/r`（つま先の付け根）、`shoulder_l/r`、
`elbow_l/r`、`wrist_l/r`。要る役割がない検査は、不合格ではなく「飛ばした」と報告します。

## 検査の仕組み

<p align="center">
  <img src="docs/images/pipeline.png" alt="Clip と読み込みから、コマ間ごとの段（接地の判定、足・根元・相対の速度）と姿勢の幾何の段へ進み、両方から 11 項目の報告と既定の閾値へつながる図。" width="900">
</p>

足はコマ間（標本 i から i + 1）ごとに判定します。

- **接地**：接地点（つま先の関節、なければ足首）が、2 つの標本の両方で静止時の高さから 1.2 cm 以内にある。
  静止時の高さは、`ground_offset` を渡せば `床 + ground_offset`、なければその点の高さの 2 パーセンタイル。
- **速度**：`v_foot` は画面に見える世界での接地点の水平速度（その場のクリップなら、クリップの動き＋`root_velocity`）。
  `v_root` は腰の水平速度か `root_velocity`。`v_rel = v_foot - v_root` は、クリップそのものが足にさせている動き。
- **滑り**は、接地しているコマ間の `|v_foot| dt` の合計。接地している足の下の地面は動かないからです。
  `foot_slide_moving` は移動中の値の 95 パーセンタイルを移動速度と比べ、`foot_slide_standing` は根元が止まっている間の最大値を見ます。
- **足の速さの比**は 1 歩（根元が移動している間に続けて接地しているコマ間）ごとに、根元の移動距離 ÷ 足の根元に対する移動距離。
  1 なら、クリップは地面が流れる速さとちょうど同じ速さで足を後ろへ運んでいます。
- **速さの不一致と向きの不一致**：コマ間ごとに、速さの部分を `||v_root| - |v_rel||`、滑りの残りを向きの部分
  （歩幅が移動と違う向きを向いている）とします。移動の向きから 40 度回った体は、速さの比がちょうど 1 でも滑ります。向きの割合がそれを示します。

<p align="center">
  <img src="docs/images/foot_paths.png" alt="合成した 3 つの歩きのつま先の軌跡を上から見た図。正しい歩き（接地中の標本が 1 点に重なる）、接地した足が 30 % ずれる歩き（接地中の標本が進む向きに伸びる）、体が 40 度回った歩き（接地中の標本が横へ伸びる）。" width="900">
</p>

姿勢の検査：

- **膝の逆向き**：膝が 10 度より深く曲がっているのに、曲がる向き（腰と足首を結ぶ線からの膝のずれ）が足の前方より後ろを向いている。
- **膝の反転**：その曲がる向きが 2 コマの間に 90 度より大きく回る。
- **ねじれの裏返り**：どれかの関節のワールドの回転が 2 コマの間に 90 度より大きく変わる。`parents` があれば、骨の軸まわりのねじれの分を詳細に出す。
- **ループの継ぎ目**：最後の標本と最初の標本の関節位置の差（腰の移動を除く）。最後の標本が最初の標本の繰り返しでないループでは、継ぎ目をまたぐ 1 コマの動きを、クリップ自身の 1 コマの動きと比べる。
- **床へのめり込み**：一番低い関節から `ground_offset` を引いた高さが `floor_height` より下にある深さ。
- **関節の可動域**：膝と肘の曲がりを上限と比べる。

## 実測の数値

### ゲームの中で：3 種の敵キャラクターの歩行

この数値は、このライブラリの元になったゲームの開発で測ったものです。測ったのはリプレイを再生して記録する計測用の
スクリプトで、このライブラリは、その接地の判定と、滑り・足の速さの比・向きの不一致の計算を移植しています。
このパッケージで測り直したものではありません（ゲームとそのデータは公開していません）。

条件：ゲームの記録済みのリプレイの 30 秒間、エンジンを画面なし・固定 30 fps で動かし、画面上の人物を毎フレーム記録
（種類 A：3 体、種類 B：31 体、種類 C：17 体）。接地 = 低い方のつま先の関節が 2 フレームとも立ち姿の高さから 1.2 cm 以内。
滑り = その関節の水平なワールド移動。

<p align="center">
  <img src="docs/images/improvement.png" alt="対数軸の横棒グラフ。種類ごとの足の滑りの合計を、修正前、向きと押し離しの修正後、位置のフィルタと足の固定を足した後で並べたもの。" width="900">
</p>

| | 滑りの合計（m） | 足の速さの比が 0.9〜1.1 に入る接地時間 | 歩幅が移動の向きから 30 度以内の歩行時間 |
|---|---|---|---|
| 種類 A（3 体） | 42.1 → 14.8 → 1.0 | 60 → 80 → 93 % | 31 → 94 % |
| 種類 B（31 体） | 386.8 → 130.1 → 19.9 | 8 → 80 → 95 % | 18 → 90 % |
| 種類 C（17 体） | 465.1 → 228.1 → 16.2 | 10 → 28 → 77 % | 10 → 66 % |

段階：修正前／人物を移動の向きへ向け、表示用の押し離しを前のフレームから続けて計算するようにした後／
表示位置のフィルタと足の固定（つま先の関節を固定する 2 骨の IK）を足した後。歩幅の向きは最初の 2 段階だけ記録しました。

修正前の原因の順位で、滑りのうち向きの不一致の分（`slide_heading_share` が出す割合）：種類 A 42.08 m のうち 17.65 m（42 %）、
種類 B 386.75 m のうち 220.72 m（57 %）、種類 C 465.08 m のうち 100.14 m（22 %）。

### 合成のクリップ：各検査が何を見つけるか

`python scripts/synthetic_table.py` の出力（式で作った歩き：30 fps、1.2 m/s、1 周期 0.9 秒、1.8 秒、`expected_speed=1.2`）：

| clip | check aimed at | value | result | gates that fail |
|---|---|---:|---|---|
| clean walk, root motion in the clip | all | | PASS | none |
| clean walk, in place + game velocity | all | | PASS | none |
| planted feet drift 5 % of speed | foot_speed_ratio | mean_ratio 1.059 | PASS | none |
| planted feet drift 30 % of speed | foot_slide_moving | 0.3 x travel speed | FAIL | foot_slide_moving, foot_speed_ratio, speed_match |
| body turned 40° from travel | slide_heading_share | 0.99 of slide | info | foot_slide_moving |
| loop does not close (hand 10 mm) | loop_seam | 10 mm | FAIL | loop_seam |
| figure sunk 10 mm | floor_penetration | 10 mm | FAIL | foot_slide_moving, stance_speed_spread, floor_penetration |
| left knee bent backwards, 4 frames | knee_reversal | 4 frames | FAIL | knee_reversal, knee_flip |
| left arm twisted 150°, 3 frames | twist_flip | 150.0 deg/frame | FAIL | twist_flip |
| standing, foot creeps 0.05 m/s | foot_slide_standing | 0.05 m/s | FAIL | foot_slide_standing |

5 % のずれは 0.9〜1.1 の帯に収まるので、設計どおり合格します。比の平均（1.06）と滑りの合計には出ます。
体を沈めると、地面近くの遊脚も接地と数えられるので、滑りの項目も一緒に不合格になります。

## 設計の判断と、試して捨てたもの

- **2.5 cm ではなく 1.2 cm。** 最初の接地の判定は 2.5 cm でした。種類 B の走りは、着地の直前に遊脚を地面から 2.5 cm 以内に運ぶので、
  緩い判定はそれを接地と数え、種類 B の滑りは 386.8 m ではなく 773 m と出ました（種類 A と C は 42.1 と 465.1 m ではなく 46.9 と 510 m）。
  合成した低い遊脚でも同じことが起きます：

  <p align="center"><img src="docs/images/contact_tolerance.png" alt="接地の判定の高さに対する滑りの測定値。普通の遊脚と低い遊脚で比べると、1.6 cm までは平らで、それを超えると低い遊脚の値が急に増える。" width="820"></p>

- **接地点は足首ではなくつま先。** 足首を固定すると、人物が向きを変えたときにつま先が足首のまわりに振れて滑りました。
  固定する点をつま先の関節に移すと、種類 C の滑りは 89 m から 69 m になりました。
- **画面に見える世界で判定する。** クリップはその場で動き、ゲームが移動させることが多いです。クリップの空間だけで測ると、
  ゲームが足すもの（向き、押し離し、速さ）が見えず、滑りの大半はそこにありました。
- **コマごとではなく 1 歩ごと。** 足の速さの比をコマごとに出すとぶれます（根元の速さは 1 歩の中で変わる）。元の計測も 1 歩ごとで、このライブラリも同じです。
- **平均の速さを合わせるだけでは足りない。** 種類 B の走りの速さを経験的に補正（2.24 → 2.02 m/s）すると、1 歩の平均は合いましたが、
  接地の中ほどではかえってずれたので不採用にしました。`speed_match` の隣に `stance_speed_spread` があるのはこのためです。
- **ねじれは位置ではなく回転から。** 位置からは、骨が自分の長さの軸まわりに回ったことは分かりません。ねじれの検査には回転が要り、ないときは飛ばします。
- **持ってこなかったもの：** 元のプロジェクトの Blender を使った確認用の描画と、モーションを書くための言語。エンジン側の計測スクリプト（`root_velocity` と読み込みに置き換えた）。

## 制限・既知の課題

- 検査が見るのは、クリップが約束を守っているか（足が接地している、ループが閉じる、速さが合う）で、動きが良いかどうかではありません。それは目で見る必要があります。
- 閾値は 1 つのプロジェクトの 30 fps のデータから来ています。1 コマあたりの閾値（`twist_flip_deg`、`knee_flip_deg`）は、低いフレームレートでの速い動きでは超えることがあります。
- 床は `floor_height` の水平な面です。坂・階段・でこぼこの地面は扱いません。接地は高さだけで判定します（速度は見ません）。
- `ground_offset` がないとき、静止時の高さは接地点の高さの 2 パーセンタイルで、クリップのどこかで足が地面に着いていることを前提にしています。
- 床へのめり込みはメッシュではなく関節で見ます。
- 可動域の検査は膝と肘の曲がりだけです。`rom.peak_to_peak` は上限なしの範囲を出します。
- glTF の sparse accessor、モーフターゲット、KHR 拡張は読みません。BVH の単位は推定です（人物が 10 単位より高ければ cm、そうでなければ m）。それ以外は `scale` を渡してください。FBX は読みません。

## テスト

```bash
pip install -e ".[test]"
pytest
```

テストは式でクリップを作り（正しい歩き、滑る、体が回る、閉じないループ、沈む、逆に曲がる膝、ねじれた腕、ずれる立ち姿、低い遊脚）、
各検査が対応する不具合を見つけること、正しいクリップが合格することを確かめます。BVH と glTF の読み込みは、手で組んだファイルと往復の変換で確かめます。

## ライセンス

MIT（[LICENSE](LICENSE)）。

| 依存 | 用途 | ライセンス |
|---|---|---|
| numpy | すべて | BSD-3-Clause |
| matplotlib（任意、`[figures]`） | `scripts/make_figures.py` | Matplotlib license（PSF ベース） |
| pytest（任意、`[test]`） | テスト | MIT |

モデルも第三者のモーションデータも含みません。図はすべて `motion_audit.synthetic` で作った合成のクリップから描いています。
例外は棒グラフで、上で引用した実測の合計を描いています。
