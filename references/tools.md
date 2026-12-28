# 命令与输入说明

从技能根目录执行。把 WORK 设为此次项目可写的独立工作目录，原片在技能目录外。命令中的数值仅为示例。脚本不会替你操作剪辑软件。Python 3.10+，媒体操作依赖 PATH 中的 ffmpeg 与 ffprobe，透明叠层另需 Pillow 10.1+ 和 FFmpeg 的 prores_ks。

## 找候选窗口

```sh
python3 -B scripts/scan.py "$WORK/court.mov"
```

按原片显示顺序每秒约取五帧，计算相邻小图的平均灰度变化。输出帧率、尺寸、总帧数、可读时间码和候选复核范围。可调 --threshold（平均灰阶差）、--gap（停顿秒数）、--pad（两侧额外秒数）。结果允许重叠。固定机位小球可能几乎不改变全画面灰度，路人和相机晃动则可能产生误报。必须看窗口外片段、听击球声，不能把结果直接当作删段指令。

## 做正片或集锦

参照 [虚构比赛](../examples/match.json) 建立工作目录里的 match.json。路径相对该 JSON。源路径会写入 XML，生成的 XML 仅供本地使用。

- title 为项目标题。fps 写精确有理数字符串。width、height 为同规格原片和项目画布的像素尺寸。只支持等尺寸、同恒定帧率、方形像素、无旋转、SDR Rec.709、单路视频和 48 kHz 双声道的简单素材。用 ffprobe 检查格式，帧率字段相等不能排除所有可变帧率。缺总帧数、时间戳异常或复杂音轨需先规范素材，或沿用 FCP 原工程。
- sources 逐卷填写 file、frames 和 start_frame。最后一项是媒体起始时间码对应的整数帧，通常为 0。有非零时间码时从本机 FCP 导回的 asset.start 除以 frameDuration 核定。探测只做初筛，不会换算丢帧码。
- rallies 按成片顺序排列。id 全局唯一。keep 控制保留，highlight 标记综合精彩回合。featured 是该分有关键表现的球员列表，winners 是得分方成员列表，未知用 null。个人版同时要求保留、本人参与和本组得分。chapter 可省略，在第一段起始写章节。
- parts 按连续顺序列出 src、in、out，均以该媒体第一帧为 0，入点含、出点不含。同一输出不能重复使用重叠区间。跨卷的同一分写在一起。
- camera 可省略。每项为 [段内相对帧, 源画面中心目标x, y, 缩放倍数]，左上为 (0,0)，右下为 (1,1)。首尾必须覆盖 0 和段长减一，时间递增。镜头中心应提前平滑，留下一拍空间。脚本转换为源时间上的 FCP 变换并限制关键帧位置，不检测人物或保证插值时全程不露边。

```sh
python3 -B scripts/edit.py "$WORK/match.json" "$WORK/full.fcpxml"
python3 -B scripts/edit.py "$WORK/match.json" "$WORK/best.fcpxml" --mode highlights
python3 -B scripts/edit.py "$WORK/match.json" "$WORK/blue.fcpxml" --mode player --player Blue
```

输出文件须不存在。生成 FCPXML 1.13 平面硬切时间线。仅在无媒体合成示例时使用 --offline，离线生成物会缺媒体。导入前检查实际软件支持的版本。不同画幅、嵌套、变速或精剪工程应另做适配，不能套用初剪生成器覆盖。

## 手剪差异

```sh
python3 -B scripts/compare.py "$WORK/before.fcpxml" "$WORK/after.fcpxmld"
```

多项目用 --before-name 和 --after-name 指定完整项目名。输出原片范围重合的组，片段序号从 1 开始，before_clips 与 after_clips 列出片段名、媒体文件名和源帧区间，报告只在工作目录保留，in_delta 和 out_delta 为新减旧的帧差。负入点代表提前，正出点代表延长。same_range 只表示源区间相同，顺序、特效、连接层和声音另查。只比较未变速的平面主故事线，跳过转场和 gap。重新链接、完全换段、复用画面或路径改变时需人工对应，不能由 removed 推导失分。优先对比加转场前的快照。

## 速度和轨迹

```sh
python3 -B scripts/estimate_serve.py --distance 15 --frames 30 --fps 60 --drag 0
python3 -B scripts/overlay.py examples/overlay.json "$WORK/trail.mov"
```

速度例子返回 108 km/h，参数含义见[估速方法](finish.md)。叠层按[虚构样例](../examples/overlay.json)填写。frames 为输出长度，speed 可省略，起止同样为左闭右开，kmh 是已核的整数估值。shots 按时间排序，每拍 kind 为 normal 或 highlight，points 为 [叠层相对帧, 输出x, 输出y]。坐标归一化，来自完成运镜后的画面。逐帧连续才连线，不自动补缺。输出为无声透明 MOV，按对应起始帧连接，叠层不自动写进初剪 XML。

## 检查成片

```sh
python3 -B scripts/check_video.py "$WORK/export.mov" --fps 60000/1001 --frames 360 --width 640 --height 360
```

参数来自目标时间线。若片头片尾各有计划内的暗场，--fade 指定各端跳过的帧数，只作用于暗帧筛查。完整解码后按 128×72 灰度估算整屏及上下半屏发黑，报告低于 −72 dB 且持续 50 毫秒的静音、综合响度、真峰值、音画起点与片长差及规格异常。真峰值达到 −1 dBTP 即提示复核。返回码 0 表示未触发阈值，1 表示需复核，2 表示运行或输入失败。暗场、环境安静、编码延迟均可能触发提示。不可据此自动删除镜头。
