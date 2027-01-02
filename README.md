# mootenniscut · 网球比赛剪辑

把一场单打或双打整理成可手剪的 Final Cut Pro 时间线。用同一份回合记录挑精彩球、做个人得分集锦，再把手剪前后的变化定位到原片帧。

适合固定机位比赛录像。核心是按整分做判断，保留发球准备、最后一拍和场上反应。附带的本地工具处理候选窗口、时间线、手剪差异、估速、透明球迹和成片检测。球员选择、击球坐标、得分和取舍需要结合录像确认。没有捆绑视觉模型，也不要求上传视频。

## 10 秒看懂剪辑流程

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

> 用 $mootenniscut 剪这场双打。先给我能继续手剪的正片。去掉等球和捡球，保留整分，接发准备和搭档反应尽量完整。另挑个人得分候选，结果看不清的先留空。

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

有 FFmpeg 和 ffprobe 时可生成配套的合成原片并测试完整命令流程，输出目录必须尚不存在。加 --overlay 时另需 Pillow 10.1+ 和 prores_ks 编码器。加 --dtd 并传入本机 FCPXML 1.13 DTD 文件可测试 XML 结构，需 xmllint。

```sh
python3 -B tests/smoke.py "$WORK/tennis-demo" --overlay
```

生成的 court.mov 只有测试图与测试音。full.fcpxml 和 highlights.fcpxml 各包含 2 段，player.fcpxml 只包含 1 段。测试另生成一条含 30 帧下半屏黑块及静音的故障样本。实际导入、运镜播放和最终导出需要在装有 Final Cut Pro 的 Mac 上另行验证。

[输入字段与完整命令](references/tools.md) · [选球和跟随](references/editorial.md) · [转播和验收](references/finish.md)

## 减少透明图层占用

使用 [片段库模式](references/tools.md#透明素材复用) 时，球速数字和轨迹分别保存为局部透明 MOV，位置和时序由独立 FCPXML 记录。新版本复用未变化的片段。片段库属于长期项目媒体。使用现有手剪时间线前先在副本核对对齐情况，原有全画幅输出方式仍可用。

## 数据与隐私

脚本在本机处理媒体。请将比赛视频、真实名单、回合清单和成片放在仓库外。生成的 FCPXML 含原片的本地路径，手剪报告包含媒体名和片段名，分享前请检查。仓库内只附虚构的回合与球路数据。

## 许可证

本项目采用 [MITNC-1.0（MIT + NO CLAUDE）](LICENSE)，版权归 moo2026 所有。

本项目公开源码。除许可证第 2 条列明的 Anthropic 及其他被排除主体外，获许可者可依条款使用、修改、分发和商用。复制本项目或其实质性部分时须保留版权声明、许可声明和第 2 条全文。再分发、再许可及衍生作品仍受第 2 条约束。具体范围以仓库中的 [LICENSE](LICENSE) 为准。

许可证标识为 `LicenseRef-MITNC-1.0`。[查看上游 1.0 存档](https://github.com/the-shop/mitnc/blob/main/versions/MITNC-1.0/LICENSE)。
