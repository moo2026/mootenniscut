# Moo TennisCut · 网球回合剪辑

一场比赛只维护一份回合清单。先按原编号选球，再导出比赛正片、精彩集锦或个人集锦。需要继续手剪时，同一份清单也能生成 FCPXML 初剪工程。视频在本机处理，直出 MP4 无需安装 Final Cut Pro。

![三分合成示例。保留 P01、P03，跳过 P02。Blue 的个人得分集锦只收录 P01。](tennis-demo.gif)

[观看无声 MP4 演示](tennis-demo.mp4) · [查看示例清单](examples/match.json) · [完整命令](references/tools.md)

## 一分球可以进哪些版本

| 版本 | 参数 | 入选条件 | 示例结果 |
| --- | --- | --- | --- |
| 比赛正片 | `full`，默认 | 保留的全部回合 | P01、P03 |
| 精彩集锦 | `highlights` | 另有精彩标记 | P01、P03 |
| 个人高光 | `featured --player Blue` | Blue 有关键表现 | P01、P03 |
| 个人得分 | `player --player Blue` | Blue 有关键表现且本方得分 | P01 |

P02 已明确删除，所有版本都跳过。P03 有 Blue 的关键表现，胜方未知，所以个人高光保留这一分。P01 的 Green 也在得分方名单里，清单未记录他有关键表现，不能据此选入他的个人得分集锦。

## 在 Codex 中使用

技能标识和安装目录沿用 `mootenniscut`。将本版安装包解压到 `${CODEX_HOME:-$HOME/.codex}/skills/`，确认目录结构为 `mootenniscut/SKILL.md`。已有本地改动时，先留备份并核对差异。新会话可用以下说法。

> 用 $mootenniscut 做这场双打的编号试看。保留发球准备和末拍后的反应，已经删掉的回合不恢复。

> 用 $mootenniscut 按最新清单导出正片，再剪一版 Blue 的个人得分集锦。胜负未核实的球单列给我。

> 用 $mootenniscut 对比我手剪前后的工程，找出提前入点和延长出点的回合。只复盘，不改文件。

## 一个命令入口

在项目根目录运行 `python3 -B mootenniscut.py --help` 查看全部命令。旧的 `scripts/*.py` 调用仍可用。先用 `python3 -B mootenniscut.py doctor` 检查当前 Python、FFmpeg、ffprobe 和编码器。缺少 MP4 依赖时返回 1，离线预检仍可单独运行。检测结果只说明依赖是否可用，实际素材还需单独验证。

## 先试一次预检

在技能根目录运行。以下命令只需 Python 3.10+，不读取任何录像。

```sh
python3 -B mootenniscut.py plan examples/match.json --mode player --player Blue
```

输出应有一分入选，共 180 帧、3.003 秒。报告逐分说明取舍，并列出源帧、输出剪点、章节和实际叠化区间。加 `--probe` 可检查已选媒体的规格和音轨长度。[预检字段与退出码](references/tools.md#出片前预检)

## 剪一场比赛

准备 FFmpeg、ffprobe、NumPy 和 OpenCV。把 WORK 指向项目盘上的独立工作目录。脚本适用于校正好的同规格恒定帧率 SDR 素材，具体要求见[共用回合清单](references/tools.md#共用回合清单)。

1. **找到整分**。已有清单时先核对手改。没有清单时，用 `scripts/scan.py` 找运动窗口，对照录像和原声补齐发球准备、末拍落地与场上反应。按示例填写项目自己的 match.json。跨卷一分可有多段，保留同一编号。
2. **预检和试看**。核对实际入选回合。需要选片时用 `review`，左下角保留可打印的 ASCII 原编号。反馈按原编号写入清单副本。
3. **导出和验片**。按目标版本重新预检，核对转场与章节。脚本会解码全片并检查暗帧、静音和峰值。返回的 flags 需逐项回看。正式输出用 `render` 和新文件名。

```sh
: "${WORK:?先设置独立工作目录 WORK}"
python3 -B mootenniscut.py plan "$WORK/match.json" --probe
python3 -B mootenniscut.py review "$WORK/match.json" "$WORK/review.mp4" --crf 22
python3 -B mootenniscut.py render "$WORK/match.json" "$WORK/full.mp4"
python3 -B mootenniscut.py render "$WORK/match.json" "$WORK/blue.mp4" --mode player --player Blue
```

## 按需增加处理

| 任务 | 工具与边界 |
| --- | --- |
| 历史选球 | [按场回测](references/editorial.md#按场回测)只用明确的人工删留训练，比较全留基准和误删，评分不改清单 |
| 跟随构图与叠化 | [直出工具](references/tools.md#直接导出-mp4)按已核对的关键帧和相邻回合余量执行，跨卷动作连续拼接 |
| 轨迹和估速 | [检查缺口与自适应配色](references/finish.md#白背景与动态配色)使用最终构图下的球位和干净底片，侧拍另见[击球效果](references/strike.md)和[估速](references/serve-rays.md) |
| 手剪交接 | [导出硬切 FCPXML](references/tools.md#可选-fcpxml-交接)，可选[复用透明片段](references/tools.md#透明素材复用)，用[工程对照](references/tools.md#手剪差异)查看手改 |
| 声画降噪 | [运动保护](references/denoise.md)与[球馆环境音](references/court-audio.md)按素材需要接入，避免重复处理 |

项目不捆绑视觉模型。运动窗口只供找球，球员身份、关键参与、胜方、球位和真实剪点要结合原片确认。更改筛选、运镜或播放速度后，应在新的输出时间线上重新对齐球迹、字幕和声音。

## C++ 降噪效率

同一台 Apple M5 上，运动保护降噪每帧节省约 **46 毫秒**，一分钟球馆环境音处理用时约 **0.20 秒**。两项都可以单独启用。

| 同一输入、相同参数 | 原算法 | C++ 加速 | 处理速度 |
| --- | ---: | ---: | ---: |
| 1080p 五帧降噪，中档，含球心保护 | 73.31 毫秒/帧 | 27.15 毫秒/帧 | **2.70 倍** |
| 60 秒现场声，48 kHz 双声道，含噪声判断和处理 | 0.913 秒 | 0.197 秒 | **4.63 倍** |

使用已解码的实拍样本，视频取三段共 24 个中心帧，音频含持续低频。OpenCV 使用 4 线程，原生内核最多分 4 路。预热后交替运行 5 轮，表中为中位数，倍数按未取整时间计算。画面各通道的最大差值为 1 个灰阶，归一化音频最大绝对差小于 0.0000002。数据只覆盖这两个处理步骤，整片导出还受解码、运镜、叠图和编码影响。

按[编译与复测](references/native.md#声画降噪加速)启用。macOS 可同时加速[运动保护降噪](references/denoise.md)与[球馆环境音](references/court-audio.md)。Linux 提供可移植的视频内核，音频沿用 SciPy。其他环境可直接使用原算法。两个接口在项目流程中按需调用，单独运行 `render.py` 不会自动给素材再降一次噪。

## 用合成素材验证

从技能根目录运行，输出子目录须尚不存在。完整测试另需 Pillow 10.1+、SciPy、scikit-learn 和 FFmpeg 的 prores_ks。C++ 加速测试按[原生编译说明](references/native.md)设置库路径。

```sh
: "${WORK:?先设置独立工作目录 WORK}"
export TMPDIR="$WORK"
python3 -B -m unittest discover -s tests
python3 -B tests/smoke.py "$WORK/fixture" --direct --overlay
```

合成测试核对四种 MP4 与预检的剪点、章节和帧数，并检测编号切换、透明层、黑块、静音和防覆盖。传入 `--dtd` 和本机 FCPXML 1.13 DTD 路径可用 xmllint 检查结构。软件内导入和播放须另行实测。

[演示生成脚本](render-tennis-demo.py)读取上述合成 MP4 的章节，球场动画为示意。配置中文字体 DEMO_FONT 和字体序号 DEMO_FONT_INDEX 后运行 `python3 -B render-tennis-demo.py "$WORK/fixture" "$WORK/demo"`。

## 数据与隐私

脚本在本机处理媒体。请将比赛视频、真实名单、回合清单和成片放在仓库外。生成的 FCPXML 含原片的本地路径，手剪报告包含媒体名和片段名，分享前请检查。仓库内只附虚构的回合与球路数据。

## 许可证

本项目采用 [MITNC-1.0（MIT + NO CLAUDE）](LICENSE)，版权归 moo2026 所有。

本项目公开源码。除许可证第 2 条列明的 Anthropic 及其他被排除主体外，获许可者可依条款使用、修改、分发和商用。复制本项目或其实质性部分时须保留版权声明、许可声明和第 2 条全文。再分发、再许可及衍生作品仍受第 2 条约束。具体范围以仓库中的 [LICENSE](LICENSE) 为准。

许可证标识为 `LicenseRef-MITNC-1.0`。[查看上游 1.0 存档](https://github.com/the-shop/mitnc/blob/main/versions/MITNC-1.0/LICENSE)。
