# Lab Paper Figure

把技术报告画成一对能放进论文的图。**Intro 图**让读者看出原方法在哪个条件下遇到困难。**方法框架图**沿着同一个样本、矩阵或序列，画清楚新方法根据什么改变了结果。

这是一个面向 Codex 的论文绘图 Skill。只给技术报告也能开始。默认从 [Top-Conf Paper Figure Gallery](https://topconf-paper-figure-gallery.cn/) 目视复核 **20 篇不同论文**，另从 [Pinterest](https://www.pinterest.com/) 研究整体构图和局部机制。用包内的样图、样式参数和原生组件保持画风。交付可编辑 PPTX、预览、实际借鉴说明和逐稿对比页。

## 哪些该收，哪些值得展开

先把图缩到 320 像素宽，看第一眼能否找到关键变化。再回到论文栏宽，看读者能否沿着同一对象核对为什么发生了变化。压缩实现细节，把省下的空间用来画出推理中最容易跳过的那一步。两张草图同宽比较，选择主次清楚、细看有依据的一稿。

以两路传感器的假设读数为例。错开两格时，直接平均会压低两个高峰。[窄栏 Intro](lab-paper-figure/assets/phase-intro.png) 用中间的轨迹把上方错开的峰连到下方重合的位置。框架图在同一条半径上对齐两个时钟的索引，让容差带随 A 的读数起伏。第 3 格的点正好压线，均值为 2.5。第 5 格越界，保留原始对 (0, 4)，仅融合输出缺失。其余七种移位的逐项复算留在图外。

![双环表示同一次循环移位，容差带区分边界点与越界点](lab-paper-figure/assets/phase-framework.png)

[如何决定展开到哪一步](lab-paper-figure/references/design.md) · [示例计算与绘图源码](lab-paper-figure/scripts/phase_example.py)

## 只有报告时的默认画风

以下是同一个假设检索任务的两幅成图。已知第 2 个候选才是目标，比较去掉干扰分量前后的排序。数值由示例向量算出，仅说明机制。

![横排 Intro 图，比较原始相似度和投影后的相似度](lab-paper-figure/assets/intro.png)

![框架图，把投影平面、公共垂足、向量和相似度对齐](lab-paper-figure/assets/framework.png)

[双栏中占一栏的 Intro](lab-paper-figure/assets/intro-column.png) · [双层优化的局部示意](lab-paper-figure/assets/bilevel.png) · [下载六份可编辑示例](https://github.com/FqWan24/lab-paper-figure/releases/download/v1.4.0/lab-paper-figure-examples.zip) · [绘图源码](lab-paper-figure/scripts/examples.py) · [字号、色板和验收指南](lab-paper-figure/references/style.md)

默认英文用 Palatino Linotype。主要短标签加粗，变量粗斜体。按印刷尺寸分配字号、线宽与间距。投稿规范、作者明确要求或指定样图可以覆盖对应设置。字体文件需在排版环境中可用。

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

重启 Codex，打开论文项目，输入 `$` 查找 `lab-paper-figure`。检查实际调用的目录是否有 `assets/style.json`、`assets/framework.png`、`scripts/labdraw.py` 和 `scripts/style_check.py`。更新 GitHub 不会自动替换之前安装的副本。已有同名定制版时，可把公开包解压到项目内单独的工具目录，在新会话中明确指定该目录下的 `SKILL.md`。

使用完整复审流程时，确认样式文件版本至少为 1.4.0，且同一目录内有 [复审指南](lab-paper-figure/references/review.md)、[记录模板](lab-paper-figure/assets/review-template.json) 和 [复审工具](lab-paper-figure/scripts/figure_review.py)。本地还需具备 PowerPoint 或 LibreOffice 等渲染环境。

## 复制一条试用

### 从报告画一套新图

```text
用 $lab-paper-figure 根据 report.md 画 Intro 图和框架图，给我可编辑 PPT 和预览。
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
| 构图与改稿 | 缩到小图时，哪处变化先被看到？细看时，能否在原位置核对原因？ | [Pinterest、草图和复审](lab-paper-figure/references/review.md) |
| 检查可编辑性 | 下载的 PPT 里哪些是文字、线条和组，哪些是整张图片？ | [定位与提取对象](lab-paper-figure/references/ppt-parts.md) |
| 校样与溯源 | 缩到论文宽度后是否仍清楚？参考的哪一处对应新图的哪个分组？ | [借鉴对照与缩印](lab-paper-figure/references/reference-map.md) |

单栏论文的 Intro 默认横向三联，双栏论文里占一栏时默认上下排。框架图按真实依赖布局。文字与形状按功能分组，图面尽量少分框。若现有材料不足以核实 20 篇，交付时会区分已看图的参考和待确认的候选。

## 本地运行工具

Codex 根据报告设计图形关系，再调用组件或适合该论文的创作工具绘制。内置组件支持原生文字与上下标、矢量图形、矩阵、特征条、箭头和嵌套分组。生成示例命令会重建上面的六份可编辑示意文件。它不读取论文，也不会替你选择论文布局。

在仓库根目录运行，需 Python 3.10 或更高版本。原生组件、示例、PPTX 检查与基础检索只依赖标准库。解压发布包后也可在 `lab-paper-figure` 文件夹的上一级运行。

```sh
python lab-paper-figure/scripts/examples.py --out work/examples
python lab-paper-figure/scripts/style_check.py work/examples/framework.pptx --width-pt 396 --strict --json work/framework-style-report.json
python lab-paper-figure/scripts/style_check.py work/examples/intro-column.pptx --width-pt 216 --strict
```

检查器读取实际 PPTX，列出字体、加粗比例、纸面字号、线宽、配色和外沿。还会按纸面尺寸调整文字预算，估计网格覆盖、最大空矩形和独立分框。即使总字数低，纯数字标签占比过高也会提示试画只标关键读数的一版。核对数据是读图任务时应保留必要的完整数值。可加 `--pdf 对应文件.pdf` 核对导出时的字体替换。缩印后仍需目视检查技术关系、裁切和可读性。可选依赖 Pillow 用于缩略图联系表，PyMuPDF 用于 PDF 校样。

完整绘图时复制[记录模板](lab-paper-figure/assets/review-template.json)到项目中。先按[指南](lab-paper-figure/references/review.md)选定每张图的主旨、主角、必要辅助和图外细节。在 `focus.expand` 写出关键位置怎样用图形解释。检索和绘图前就能运行规划检查。

```sh
python lab-paper-figure/scripts/figure_review.py work/review.json --plan-only
```

保存每张图的两份构图草图、初稿和至少两轮实改，为入选的核心关系记录两种画法和成品分组。把遮字副本另行渲染，核对灰度缩印，写下缩略图第一眼和印刷尺寸下能进一步确认的依据，分别填到 `focus.first_read` 和 `focus.second_read`。对比页勾选空区，可看到最大空矩形和内部稀疏带。稀疏带仅提示目视复核。

```sh
python lab-paper-figure/scripts/mask_labels.py work/final.pptx --out work/masked.pptx
python lab-paper-figure/scripts/figure_review.py work/review.json --require-full
```

打开 `work/comparison.html`，切到缩略图模式，再展开主旨与取舍。程序能核对取舍记录、稿件差异、分组和版面指标。参考是否确实看过、技术是否讲清、改稿是否更好，需要看图判断。Pinterest 只用公开可见图片，检索用通用视觉词，不上传稿件。来源不足或旧版记录缺少取舍时会输出 limited。旧版的 `core_points` 不再要求全部出现在框架图上。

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

本项目的原创代码、文档、样图和交互示例采用 [MIT 许可证](LICENSE)。感谢 [Top-Conf Paper Figure Gallery](https://topconf-paper-figure-gallery.cn/) 提供论文图检索和 PPT 下载入口。本项目独立维护，外部链接、可用图目和可编辑程度可能变化。

公开包只含绘图方法、工具、原创示意和少量参考位置标注。论文原图、参考 PPT、作者样图和本地缓存均不随包分发。引用论文请保留出处，直接复用第三方素材前请核实相应授权。
