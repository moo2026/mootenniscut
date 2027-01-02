# mootenniscut · 网球比赛剪辑

根据同一份回合清单直接导出 MP4 正片、精彩集锦、个人高光和个人得分集锦。无需安装 Final Cut Pro。需要继续手剪时，可另交 FCPXML 工程并对照修改前后的剪点。

适合固定机位比赛录像。核心是按整分做判断，保留发球准备、最后一拍和场上反应。附带的本地工具处理候选窗口、时间线、手剪差异、估速、透明球迹和成片检测。球员选择、击球坐标、得分和取舍需要结合录像确认。没有捆绑视觉模型，也不要求上传视频。

## 直接出片

准备 Python 3.10+、FFmpeg、ffprobe、NumPy 和 OpenCV。按[输入说明](references/tools.md#共用回合清单)建立项目自己的 match.json，使用已校正的同规格恒定帧率 SDR 素材。在技能目录运行，WORK 指向项目工作目录。

```sh
python3 -B scripts/render.py "$WORK/match.json" "$WORK/full.mp4"
python3 -B scripts/render.py "$WORK/match.json" "$WORK/actions.mp4" --mode featured --player Blue
```

[直出工具](references/tools.md#直接导出-mp4)支持跨卷、运镜关键帧、声画交叉渐变、章节和全长透明图层，完成后自动解码检查。需事先核实回合、人物、球位和过渡余量。需要球迹时可用 [C++ 加速绘制](references/native.md#球迹绘制与性能复测)。特殊投影、去噪和估速按所需模块处理。

## C++ 降噪效率

同一台 Apple M5 上，运动保护降噪每帧节省约 **46 毫秒**，一分钟球馆环境音处理用时约 **0.20 秒**。两项都可以单独启用。

| 同一输入、相同参数 | 原算法 | C++ 加速 | 处理速度 |
| --- | ---: | ---: | ---: |
| 1080p 五帧降噪，中档，含球心保护 | 73.31 毫秒/帧 | 27.15 毫秒/帧 | **2.70 倍** |
| 60 秒现场声，48 kHz 双声道，含噪声判断和处理 | 0.913 秒 | 0.197 秒 | **4.63 倍** |

使用已解码的实拍样本，视频取三段共 24 个中心帧，音频含持续低频。OpenCV 使用 4 线程，原生内核最多分 4 路。预热后交替运行 5 轮，表中为中位数，倍数按未取整时间计算。画面各通道的最大差值为 1 个灰阶，归一化音频最大绝对差小于 0.0000002。数据只覆盖这两个处理步骤，整片导出还受解码、运镜、叠图和编码影响。

按[编译与复测](references/native.md#声画降噪加速)启用。macOS 可同时加速[运动保护降噪](references/denoise.md)与[球馆环境音](references/court-audio.md)。Linux 提供可移植的视频内核，音频沿用 SciPy。其他环境可直接使用原算法。两个接口在项目流程中按需调用，单独运行 `render.py` 不会自动给素材再降一次噪。

## 可选的手剪交接演示

<p align="center">
  <img src="tennis-demo.gif" width="100%" alt="合成样例：三个回合的原片时间线，保留 P01、P03，跳过 P02，再输出正片、精彩球及个人得分三个 FCPXML。" />
</p>

[查看高清 MP4（无声）](tennis-demo.mp4) · [复现演示](render-tennis-demo.py)

美网风格配色：海军蓝、球场蓝与网球荧光黄。演示由公开合成测试样例生成，球场动画为示意，时间线与段数来自实际样例的回合记录及 FCPXML 输出。未使用私人比赛录像，亦不表示已在 Final Cut Pro 中验证导入和播放。

## 在 Codex 中使用

在 macOS 或 Linux 上运行以下命令，安装到当前用户的 Codex 技能目录。已有同名目录时，先检查本地修改。也可以下载仓库 ZIP，将解压后的目录改名为 `mootenniscut`，确保下一层就是 [SKILL.md](SKILL.md)。

```sh
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
git clone https://github.com/moo2026/mootenniscut.git "${CODEX_HOME:-$HOME/.codex}/skills/mootenniscut"
```

在新会话里试试以下两种用法。

> 用 $mootenniscut 剪这场双打。直接出 MP4 正片。去掉等球和捡球，保留整分，接发准备和搭档反应尽量完整。另挑个人得分候选，结果看不清的先留空。

> 用 $mootenniscut 对比我手剪前后的两个工程，找出提前入点和延长出点的例子。只复盘，不改文件。

## 不用私人素材也能试

在技能目录运行。Python 3.10+ 即可生成示例 XML 并跑核心单元测试。先把环境变量 WORK 设为已有的可写工作目录。离线示例引用虚构原片，仅演示结构。

```sh
: "${WORK:?请先设置独立工作目录 WORK}"
python3 -B -m unittest discover -s tests -p 'test_editor.py'
python3 -B -m unittest discover -s tests -p 'test_overlay_store.py'
python3 -B scripts/edit.py examples/match.json "$WORK/demo.fcpxml" --offline
```

可选功能包括[按场回测与个人高光](references/editorial.md)、[球馆声音](references/court-audio.md)、[运动保护降噪](references/denoise.md)和[原生球迹复核](references/native.md)。安装 NumPy、SciPy、OpenCV 和 scikit-learn 后可运行 `python3 -B -m unittest discover -s tests`。C++ 球位测试需另按原生球迹说明编译执行。

用 FFmpeg 和 ffprobe 生成合成原片，输出目录必须尚不存在。加 --direct 需安装 NumPy 和 OpenCV。加 --overlay 时另需 Pillow 10.1+ 和 prores_ks 编码器。加 --dtd 并传入本机 FCPXML 1.13 DTD 文件可测试 XML 结构，需 xmllint。

```sh
python3 -B tests/smoke.py "$WORK/tennis-demo" --direct --overlay
```

生成的 court.mov 只有测试图与测试音。full.fcpxml 和 highlights.fcpxml 各包含 2 段，player.fcpxml 只包含 1 段。测试另生成一条含 30 帧下半屏黑块及静音的故障样本。--direct 实测四种 MP4 的取舍、叠化、章节与全片解码，配合 --overlay 还会检查透明层合成。仅 FCP 工程导入和软件内播放需要在装有 Final Cut Pro 的 Mac 上另行验证。

[输入字段与完整命令](references/tools.md) · [选球和跟随](references/editorial.md) · [转播和验收](references/finish.md)

## 减少透明图层占用

使用 [片段库模式](references/tools.md#透明素材复用) 时，球速数字和轨迹分别保存为局部透明 MOV，位置和时序由独立 FCPXML 记录。新版本复用未变化的片段。片段库属于长期项目媒体。使用现有手剪时间线前先在副本核对对齐情况，原有全画幅输出方式仍可用。

## 数据与隐私

脚本在本机处理媒体。请将比赛视频、真实名单、回合清单和成片放在仓库外。生成的 FCPXML 含原片的本地路径，手剪报告包含媒体名和片段名，分享前请检查。仓库内只附虚构的回合与球路数据。

## 许可证

本项目采用 [MITNC-1.0（MIT + NO CLAUDE）](LICENSE)，版权归 moo2026 所有。

本项目公开源码。除许可证第 2 条列明的 Anthropic 及其他被排除主体外，获许可者可依条款使用、修改、分发和商用。复制本项目或其实质性部分时须保留版权声明、许可声明和第 2 条全文。再分发、再许可及衍生作品仍受第 2 条约束。具体范围以仓库中的 [LICENSE](LICENSE) 为准。

许可证标识为 `LicenseRef-MITNC-1.0`。[查看上游 1.0 存档](https://github.com/the-shop/mitnc/blob/main/versions/MITNC-1.0/LICENSE)。
