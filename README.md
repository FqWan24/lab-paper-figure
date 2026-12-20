# Lab Paper Figure

把技术报告画成一对能放进论文的图。**Intro 图**让读者看出原方法在哪个条件下遇到困难。**方法框架图**沿着同一个样本、矩阵或序列，画清楚新方法根据什么改变了结果。

这是一个面向 Codex 的论文绘图 Skill。默认先从 [Top-Conf Paper Figure Gallery](https://topconf-paper-figure-gallery.cn/) 找到并看图复核 **20 篇不同论文**，再借鉴合适的布局和局部画法，按你的样图校准配色、字重和紧凑度。交付可编辑 PPTX、预览和实际借鉴说明。

## 一处技术点怎么画

假设报告写的是“保留分数严格大于阈值的词元，并保持输入顺序”。先把分数和词元上下对齐，再让入选项沿色带落到输出位置。读者可以直接核对为什么是这四个、谁排在谁前面。

![阈值筛选示意。分数超过红色虚线的 x₂、x₅、x₆、x₈ 按原序进入输出。](docs/selection.svg)

上图是机制示意，数值仅用于演示。下载后用浏览器打开 [concept-lab.html](lab-paper-figure/assets/concept-lab.html)，可以调阈值、隐藏文字或导出 SVG。另有正交投影、原型漂移和注意力加权三组示例。交互演示可离线运行，点开论文和图库链接时才需要联网。

## 安装

将下面这句话发给 Codex。

```text
请用 $skill-installer 从 https://github.com/FqWan24/lab-paper-figure/tree/main/lab-paper-figure 安装 lab-paper-figure，供我的所有项目使用。完成后告诉我 SKILL.md 的实际路径。
```

也可从 [Releases](https://github.com/FqWan24/lab-paper-figure/releases/latest) 下载 `lab-paper-figure.zip`，将解压出的 `lab-paper-figure` 文件夹放入 `~/.codex/skills/`。自定义了 `CODEX_HOME` 时放在其 `skills/` 下。检查最终路径只有一层技能名，即 `skills/lab-paper-figure/SKILL.md`。若本机已有同名定制版，先备份并比对差异。

重启 Codex，打开自己的论文项目，输入 `$` 查找 `lab-paper-figure`。把技术报告、投稿模板和可供参考的风格样图放在项目里。只有报告也能开始。

## 复制一条试用

### 从报告画一套新图

```text
用 $lab-paper-figure 阅读 report.md。只根据报告内容设计，不看本稿原图。
这是双栏论文，Intro 占一栏，框架图跨两栏。请参考 style/ 中的配色和字重，
重新匹配并看图复核 20 篇框架图。给我可编辑 PPTX、预览、图注和借鉴对照。
```

### 只改一个核心点

```text
用 $lab-paper-figure 改进方法图里的正交投影。先核对公式，找出谁与谁正交。
分别试一版几何投影和一版基坐标分解。按最终栏宽比较，把更清楚的一版接回主图。
保持其余部分和配色不变，另存可编辑 PPTX。
```

### 比较原图与重绘版

```text
用 $lab-paper-figure 把原图和新版按同一栏宽并排，结合正文逐个检查技术点。
两版各自哪里更容易读懂？哪些分区、箭头和颜色会让人误解？先给取舍建议，保留两版原件。
```

## 从匹配到成图

| 环节 | 需要做出的判断 | 详细说明 |
| --- | --- | --- |
| 提炼主线 | 证据能支持什么结论？读者要追踪的对象是什么？ | [构图与风格](lab-paper-figure/references/design.md) |
| 复核参考 | 哪些图的读序、分支或局部对本稿有用？实际采用了哪几处？ | [检索和复核](lab-paper-figure/references/gallery.md) |
| 设计机制 | 遮住模块名，读者能否看出操作怎样改变了对象？ | [核心概念画法](lab-paper-figure/references/concepts.md) |
| 检查可编辑性 | 下载的 PPT 里哪些是文字、线条和组，哪些是整张图片？ | [定位与提取对象](lab-paper-figure/references/ppt-parts.md) |
| 校样与溯源 | 缩到论文宽度后是否仍清楚？参考的哪一处对应新图的哪个分组？ | [借鉴对照与缩印](lab-paper-figure/references/reference-map.md) |

单栏论文的 Intro 默认横向三联，双栏论文里占一栏时默认上下排。框架图按真实依赖布局。文字与形状按功能分组，图面尽量少分框。若现有材料不足以核实 20 篇，交付时会区分已看图的参考和待确认的候选。

## 本地运行工具

绘图由 Codex 结合当前环境的 PPTX 创作与渲染工具完成。仓库内的 Python 脚本负责检索、对象检查、借鉴对照和校样。单独执行检索命令只会生成候选清单。

在仓库根目录运行，需 Python 3.10 或更高版本。基础检索、PPT 对象分析和对照页生成只需标准库。可选依赖 Pillow 用于生成缩略图联系表，PyMuPDF 用于检查 PDF 缩印效果。

```sh
python -m pip install -r lab-paper-figure/requirements.txt
python lab-paper-figure/scripts/gallery.py search --topic "semi-supervised" --structure "teacher student consistency" --focus "confidence threshold" --pool 45 --previews --out work/figures
```

打开 `work/figures/pool.html` 浏览候选。首次运行会拉取公开图目并在本地匹配检索词。只有请求预览或下载时才取相应文件。可按[离线说明](lab-paper-figure/references/gallery.md)复用自己的索引和缓存。脚本不会把技术报告或样图上传到图库。

若 Windows 终端的中文输出乱码，可在 PowerShell 中先运行 `$env:PYTHONUTF8 = '1'`。脚本生成的 HTML 和 JSON 采用 UTF-8。

运行离线测试，无需图库账号、外部素材或 PowerPoint。

```sh
python -B -m unittest discover -s tests -v
```

## 来源与许可

本项目的原创代码、文档和交互示例采用 [MIT 许可证](LICENSE)。感谢 [Top-Conf Paper Figure Gallery](https://topconf-paper-figure-gallery.cn/) 提供论文图检索和 PPT 下载入口。本项目独立维护，外部链接、可用图目和可编辑程度可能变化。

公开包只含绘图方法、工具、原创示意和少量参考位置标注。论文原图、参考 PPT、作者样图和本地缓存均不随包分发。引用论文请保留出处，直接复用第三方素材前请核实相应授权。
