# 命令与输入说明

从技能根目录执行。把 WORK 设为此次项目可写的独立工作目录，原片在技能目录外。命令中的数值仅为示例。直出视频无需桌面剪辑软件。Python 3.10+，媒体操作依赖 PATH 中的 ffmpeg 与 ffprobe，透明叠层另需 Pillow 10.1+ 和 FFmpeg 的 prores_ks。

## 找候选窗口

```sh
python3 -B scripts/scan.py "$WORK/court.mov"
```

按原片显示顺序每秒约取五帧，计算相邻小图的平均灰度变化。输出帧率、尺寸、总帧数、可读时间码和候选复核范围。可调 --threshold（平均灰阶差）、--gap（停顿秒数）、--pad（两侧额外秒数）。结果允许重叠。固定机位小球可能几乎不改变全画面灰度，路人和相机晃动则可能产生误报。必须看窗口外片段、听击球声，不能把结果直接当作删段指令。

## 共用回合清单

参照 [虚构比赛](../examples/match.json) 建立工作目录里的 match.json。路径相对该 JSON。直出按解码帧计时。另选 XML 时，源路径会写入工程，仅供本地使用。

- title 为项目标题。fps 写精确有理数字符串。width、height 为同规格原片和项目画布的像素尺寸。只支持等尺寸、同恒定帧率、方形像素、无旋转、SDR Rec.709、单路视频和 48 kHz 双声道的简单素材。用 ffprobe 检查格式，帧率字段相等不能排除所有可变帧率。缺总帧数、时间戳异常或复杂音轨需先规范素材，或沿用原项目可用的渲染流程。
- sources 逐卷填写 file 和 frames。仅交付 FCPXML 时还要填写 start_frame，即媒体起始时间码对应的整数帧，通常为 0。有非零时间码时从本机 FCP 导回的 asset.start 除以 frameDuration 核定。探测只做初筛，不会换算丢帧码。
- rallies 按成片顺序排列。id 全局唯一。keep 控制保留，highlight 标记综合精彩回合。featured 是该分有关键表现的球员列表，winners 是得分方成员列表，未知用 null。所有模式只取 keep 为真的回合。个人高光要求本人参与，个人得分还要求本组得分。chapter 可省略，直出默认用原编号作章名。
- parts 按连续顺序列出 src、in、out，均以该媒体第一帧为 0，入点含、出点不含。同一输出不能重复使用重叠区间。跨卷的同一分写在一起。
- camera 可省略。每项为 [段内相对帧, 源画面中心目标x, y, 缩放倍数]，左上为 (0,0)，右下为 (1,1)。首尾必须覆盖 0 和段长减一，时间递增。镜头中心应提前平滑，留下一拍空间。直出逐帧线性插值并限制裁窗中心，保持等比缩放。FCPXML 写入对应变换关键帧。两者需分别实看，尤其是关键帧之间和画面边缘。

## 出片前预检

`plan.py` 和 `render.py` 用同一套选球规则和直出时间线。默认只读清单，Python 标准库即可。加 `--probe` 逐卷核对入选媒体的规格、起点、帧数和已知音轨长度，实际解码仍在导出时进行。预检与导出使用相同的 `--mode` 和 `--player`。

```sh
python3 -B scripts/plan.py examples/match.json --mode player --player Blue
python3 -B scripts/plan.py "$WORK/match.json" --probe
python3 -B scripts/render.py "$WORK/match.json" "$WORK/review.mp4" --review --crf 22
```

- `decisions` 按原编号列出首个适用原因。selected 入选，excluded 已排除，not_highlight 未标精彩，not_featured 未列为关键参与者，unknown_result 结果未知，not_winner 所列得分方不含本人。同一球员在两个名单中用同一拼写，区分大小写。编号、姓名、章节和标题去掉首尾空格，JSON 键和单个名单内的姓名不能重复。
- `cuts` 标明卷号 src、段序 part、源入点 first、段长 n、输出区间 [start,end) 及入场重叠帧数 head。`chapters` 使用输出帧。`hide_trails` 是本版本实际叠化区间，可与其他无球区间合并去重后用于透明层。`mix_and_tail_bytes` 仅估算混音与叠化临时空间，不含影片、图层和文件系统开销。
- 退出码 0 表示本次预检通过，1 表示没有入选回合、前序编号不存在或排在当前回合之后，2 表示参数、清单或媒体检查失败。未选中的回合不要求提供可访问的素材。核对 `media_checked`，离线预检不能证明原片可用。
- `--review` 沿用当前筛选，左下角显示原编号，跨卷不换号，叠化中点随章节切换。只支持可打印 ASCII 编号，不与 `--layer` 同用。中文编号可用项目字幕工具。试看不自动恢复删项，正式导出不传此参数。

## 直接导出 MP4

需要 NumPy、OpenCV、FFmpeg（libx264 和 AAC）和 ffprobe。使用偶数宽高、逐行、有限范围的 8 位 yuv420p 视频，音视频流从零开始，保持原同步关系。未知色彩标记需先核实。输入可为校正好的固定机位原片、跨卷素材或已有母版。鱼眼展开、变速、额外字幕、音频修复和去噪按项目另行处理，勿重复烘焙已有特效。

```sh
python3 -B scripts/render.py "$WORK/match.json" "$WORK/full.mp4"
python3 -B scripts/render.py "$WORK/match.json" "$WORK/best.mp4" --mode highlights
python3 -B scripts/render.py "$WORK/match.json" "$WORK/actions.mp4" --mode featured --player Blue
python3 -B scripts/render.py "$WORK/match.json" "$WORK/points.mp4" --mode player --player Blue
```

- 仅用经核实的空闲余量叠化。在后一分的对象里加 `"dissolve_from":{"P01":18}`，表示紧接 P01 时两分重叠 18 帧，声音等功率交叉渐变，章节置于叠化中点。按帧率、击球和反应时长选值。筛选后若前一分改变，需核实新组合再配置。未指定的组合硬切，同一分内的 parts 按顺序连接。累计帧数为各段长度之和减去实际叠化帧数。
- 用最终输出坐标和总帧数生成全画幅透明 MOV，传 `--layer "$WORK/trail.mov"` 一次叠加。输出模式变化会改变时间轴，需同步更新球迹、字幕和估速。提前清除叠化内的残线。只修改已有成片的透明层时，优先用 FFmpeg 合成并直拷未变的原声。片段库 XML 另用于手剪交接。
- 输出为 H.264 与 48 kHz 双声道 AAC，默认 `--crf 14`，按清晰度和分享要求调整。输出父目录须已建立且可写，临时混音和叠化帧也放在该目录，预留音频每秒约 384 KB 及最长叠化帧数 × 宽 × 高 × 1.5 字节。不要覆盖旧文件。
- 导出后自动解码并核对章节。标准输出为含分段、帧数和 flags 的 JSON，保存在项目中。退出码 1 表示有待复核项，如暗帧、静音、峰值或时长偏差。参数、编码或检查异常返回 2。编码和解码检查在独立临时目录执行，完成后才写入新文件名。有 flags 的可读成片保留供复核。检查文件后再交付。

## 可选 FCPXML 交接

```sh
python3 -B scripts/edit.py "$WORK/match.json" "$WORK/full.fcpxml"
python3 -B scripts/edit.py "$WORK/match.json" "$WORK/best.fcpxml" --mode highlights
python3 -B scripts/edit.py "$WORK/match.json" "$WORK/blue.fcpxml" --mode player --player Blue
```

输出文件须不存在。生成 FCPXML 1.13 平面硬切时间线，支持上述四种模式，不写入直出专用的叠化。仅在无媒体合成示例时使用 --offline，离线生成物会缺媒体。导入前检查实际软件支持的版本。不同画幅、嵌套、变速或精剪工程应另做适配，不能套用初剪生成器覆盖。

## 手剪差异

```sh
python3 -B scripts/compare.py "$WORK/before.fcpxml" "$WORK/after.fcpxmld"
```

多项目用 --before-name 和 --after-name 指定完整项目名。输出原片范围重合的组，片段序号从 1 开始，before_clips 与 after_clips 列出片段名、媒体文件名和源帧区间，报告只在工作目录保留，in_delta 和 out_delta 为新减旧的帧差。负入点代表提前，正出点代表延长。same_range 只表示源区间相同，顺序、特效、连接层和声音另查。只比较未变速的平面主故事线，跳过转场和 gap。重新链接、完全换段、复用画面或路径改变时需人工对应，不能由 removed 推导失分。优先对比加转场前的快照。

## 速度和轨迹

```sh
python3 -B scripts/estimate_serve.py --distance 15 --frames 30 --fps 60 --drag 0
python3 -B scripts/overlay.py examples/overlay.json --audit
# 有对齐底片时，按局部背景调整球迹颜色
python3 -B scripts/overlay.py "$WORK/overlay.json" "$WORK/trail.mov" --background "$WORK/clean.mp4"
```

速度例子返回 108 km/h，参数含义见[估速方法](finish.md)。叠层按[虚构样例](../examples/overlay.json)填写。frames 为输出长度，speed 可省略，起止同样为左闭右开，kmh 是已核的整数估值。shots 按时间排序，每拍 kind 为 normal 或 highlight，points 为 [叠层相对帧, 输出x, 输出y]。坐标归一化，来自完成运镜后的画面。逐帧连续才连线，不自动补缺。输出为无声透明 MOV，按对应起始帧连接，叠层不自动写进初剪 XML。

动态配色需传入[同时间线的干净底片](finish.md#白背景与动态配色)，不与 --audit 或 --library 混用。省略 --background 时用静态样式。默认采用 [v09 手机球迹与防闪参数](finish.md#轨迹)，旧版坐标文件可以直接读取。可选顶层字段 `"hide_trails": [[210, 242], [950, 1080]]` 表示在本段时间基准中隐藏球迹的区间，左闭右开，按时间排序且不重叠，结束帧不超过 frames。按真实叠化和无球区间填写。脚本提前渐隐，区间中禁止绘制，两侧不跨区连线。独立球速字幕不受影响。

`--audit` 只读，不带输出路径。gaps 的每项为 [从 0 开始的拍序号, 首个缺帧, 恢复帧]，忽略跨隐藏区间的缺口。single_frame_gaps 为单帧缺口数。max_peak_drop 统计相邻帧球迹峰值不透明度指令的最大下降量，以 228 为满值。review_drop_frames 指下降至少 0.5 的后一帧。检查只看已标注的球位和绘制指令，不能发现整拍漏标或自动修复画面。按原片证据修正坐标再复查。

采用其他渲染器时，可直接调用 `overlay.trail_frames(plan)`。按输出帧依次返回线段列表，每项为 [起点 x, 起点 y, 终点 x, 终点 y, 基础宽度, 不透明度指令]，单位为输出像素。基础宽度已按画高和尾龄换算，合成时再乘一次 WIDTH_SCALE。保留浮点精度和同层取最大值的合成方式。

## 透明素材复用

同一回合用于不同集锦，或预计反复改球路时，可选用片段库。先在项目盘创建长期保留的专用目录，XML 和媒体一起保存，不要放在稍后会清理的缓存里。

```sh
mkdir -p "$WORK/layers"
python3 -B scripts/overlay.py examples/overlay.json "$WORK/first.fcpxml" --library "$WORK/layers"
python3 -B scripts/overlay.py examples/overlay.json "$WORK/second.fcpxml" --library "$WORK/layers"
```

输出是单独的透明叠层项目，主线为空隙，不会自动修改手剪工程。一次输入对应一段最终构图。FCP 中先在独立事件导入，选择空隙上方的连接片段，按相同时间基准复制到手剪副本。保持空间符合为“无”，保留原位置，检查第一帧、换拍和最后一帧。时间线分辨率和帧率必须相同。手动把小 MOV 直接拖到画面中央会丢失定位。遇到不兼容时使用原来的全画幅 MOV 命令。

- 球迹和发球数字分层。时间和画面只裁去透明区域，按实际帧率保留完整渐隐余量，不缩小像素。渐隐重叠的动作合成一组，遇隐藏区间拆开。数字和球迹相交时数字在上。
- 同一渲染代码、Pillow 版本、画幅、帧率和局部画面参数生成同一个文件名，绝对起止帧不参与复用。只改球速时重做数字，只改一拍时重做所属连续组。结果中 rendered 和 reused 为生成、复用次数。media_bytes 按本次 XML 引用的唯一 MOV 字节计算，不含旧版本及文件系统开销。
- 每次输出新的 XML。MOV 和同名 JSON 校验记录成对保留。缺件或哈希不符时停止，不改原件。库仅允许一个写入进程，故障中断后先确认写入结束再处理遗留锁。FFmpeg 或颜色设置变动时用新目录。旧媒体可能被其他项目引用，不自动回收。只归档经过引用核对且能回读还原的版本。

## 检查成片

```sh
python3 -B scripts/check_video.py "$WORK/export.mov" --fps 60000/1001 --frames 360 --width 640 --height 360
```

参数来自目标时间线。若片头片尾各有计划内的暗场，--fade 指定各端跳过的帧数，只作用于暗帧筛查。完整解码后按 128×72 灰度估算整屏及上下半屏发黑，报告低于 −72 dB 且持续 50 毫秒的静音、综合响度、真峰值、音画起点与片长差及规格异常。真峰值达到 −1 dBTP 即提示复核。返回码 0 表示未触发阈值，1 表示需复核，2 表示运行或输入失败。暗场、环境安静、编码延迟均可能触发提示。不可据此自动删除镜头。
