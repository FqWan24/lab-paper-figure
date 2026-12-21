# Lab Paper Figure

用一份技术报告，在 Codex 里画出论文的 **Intro 动机图**和**方法框架图**。交付可编辑的 PowerPoint、预览、图注和逐稿对比页。

[看前后对比](#使用前后) · [安装](#安装) · [使用](#使用) · [微调](#微调) · [下载 Skill](https://github.com/FqWan24/lab-paper-figure/releases/latest/download/lab-paper-figure.zip) · [下载六份可编辑示例](https://github.com/FqWan24/lab-paper-figure/releases/download/v1.4.0/lab-paper-figure-examples.zip)

## 使用前后

两台传感器记录了同一个高峰，时间却错开了两格。直接平均会怎样？对齐以后，哪些读数还能合并？

两组图使用[同一份示例报告](docs/phase/report.md)和相同的目标栏宽。前者是为本次对照在独立会话中直接绘制的 SVG 首稿，后者是使用 v1.4.0 经过多轮修改的 PowerPoint 定稿。

### Intro 图

| 未使用 Skill · 首稿 | 使用 Skill · 定稿 |
| :---: | :---: |
| ![直接绘制的 Intro。两排柱状图下方逐格列出均值和输出](docs/phase/intro-direct.png) | ![使用 Skill 后的 Intro。金色轨迹连接移动前后的峰，横线标出均值](lab-paper-figure/assets/phase-intro.png) |

左图方便逐格查数。右图把均值横线贴到柱子上，沿中间的金色带就能看到 B 的峰从位置 4 移到位置 2。原先两处均值都是 **2.5**，对齐后重合处的均值为 **5**。

### 框架图

**未使用 Skill**　首稿用误差柱状图选出位移量，再把对齐后的读数、差值和输出列成表。

![直接绘制的框架图。左侧比较八种位移的误差，右侧用表格逐个判断](docs/phase/framework-direct.png)

**使用 Lab Paper Figure**　沿双环的一条半径查配对，用右侧的浅青色带判断能否融合。位置 3 的菱形刚好压线，取均值 **2.5**。位置 5 的菱形越界，融合输出标为 **NA**，原始读数 **(0, 4)** 仍然保留。

![使用 Skill 后的框架图。左侧选择一次位移，中间旋转两格，右侧在容差带上判断融合条件](lab-paper-figure/assets/phase-framework.png)

<details>
<summary>对照是怎么做的？查看原始输入、绘制条件和源文件</summary>

- **输入**　两组都使用这份[英文技术报告](docs/phase/report.md)中的八组假设读数。Intro 占单栏 216 pt，框架图跨双栏 450 pt，位置从 0 开始编号。网页按同宽展示对应图。
- **未使用 Skill**　为这次对照新开独立会话，只提供报告，要求直接绘制清晰、准确的英文论文图。未调用绘图 Skill，未看参考图。首稿仅校正无障碍说明中的计数和求和符号的间距。[Intro SVG](docs/phase/intro-direct.svg) · [框架 SVG](docs/phase/framework-direct.svg)
- **使用 Skill**　采用 v1.4.0 随包发布的原生 PPTX 示例，沿用该报告已复核的 20 篇论文图和两张 Pinterest 参考，经过多轮构图、渲染和复审。[绘图源码](lab-paper-figure/scripts/phase_example.py) · [可编辑文件](https://github.com/FqWan24/lab-paper-figure/releases/download/v1.4.0/lab-paper-figure-examples.zip)中的 `phase-intro.pptx` 和 `phase-framework.pptx`。

</details>

## 安装

### 用 Codex 安装

把下面这段话发给 Codex。链接指向仓库里包含 `SKILL.md` 的子目录。

```text
请用 $skill-installer 安装这个 Skill。
https://github.com/FqWan24/lab-paper-figure/tree/main/lab-paper-figure
请返回 SKILL.md 的实际路径和
assets/style.json 中的版本号。
已有同名版本时，保留原目录并列出路径。
```

在新会话里输入 `$` 查找 `lab-paper-figure`。如果没有显示，重启 Codex 后再试。本文对照图和微调示例使用 **v1.4.0**。

### 手动安装或保留两个版本

从 [Releases](https://github.com/FqWan24/lab-paper-figure/releases/latest) 下载 **`lab-paper-figure.zip`**，解压得到整个 `lab-paper-figure` 文件夹。`lab-paper-figure-examples.zip` 只含可编辑示例和许可文件。

- **当前项目使用**　把文件夹放进项目根目录的 `.agents/skills/`，确认能找到 `.agents/skills/lab-paper-figure/SKILL.md`。
- **个人所有项目使用**　把文件夹放进 `~/.agents/skills/`，确认能找到 `~/.agents/skills/lab-paper-figure/SKILL.md`。Windows 下 `~` 表示用户主目录。
- **已有同名定制版**　可解压至项目内的 `tools/lab-paper-figure/`，在提示中指定“本次只使用 `tools/lab-paper-figure/SKILL.md` 及其同目录资源”。

选一种方式即可。自动安装器的实际目录可能不同。更新 GitHub 不会自动替换本地副本。升级前先备份自己的改动，再检查新会话实际读取的路径和版本。详见 [Codex 的技能发现与安装说明](https://developers.openai.com/codex/skills/)。

**环境准备**　内置脚本使用 Python 3.10 或更高版本。完整校样需要能导出 PPTX 预览的 PowerPoint 或 LibreOffice 等工具。默认英文字体为 Palatino Linotype。缺少字体时请按[字体与缩印指南](lab-paper-figure/references/style.md)核对替代字体。按需安装 [Pillow 和 PyMuPDF](lab-paper-figure/requirements.txt)，分别用于缩略图联系表与 PDF 校样。

## 使用

### 第一次画图

上传自己的技术报告，或下载这份[示例报告](docs/phase/report.md)试跑。把下面的提示发给 Codex，按投稿模板修改栏数和占宽。

```text
用 $lab-paper-figure 读取附件的技术报告，
设计英文 Intro 图和方法框架图。
双栏论文，Intro 占一栏，框架图跨双栏。
只从报告判断方法，不看本论文原图和图注。
按完整流程找参考、试构图、渲染并自行修改。
交付可编辑 PPTX、预览、简短图注、
借鉴说明和逐稿对比页。
```

只写“用 `$lab-paper-figure` 根据附件画 Intro 和框架图，给我可编辑 PPT”也可以。已知印刷尺寸时直接写明，例如 Intro 宽 216 pt、框架图宽 450 pt。单栏论文的 Intro 默认横排三联，双栏论文中占一栏的 Intro 默认上下对齐。

工作中，Codex 会从 [Top-Conf Paper Figure Gallery](https://topconf-paper-figure-gallery.cn/) 筛选并目视复核 20 篇不同论文，另用 [Pinterest](https://www.pinterest.com/) 研究构图和局部画法。每张图比较两种草图，初稿后至少再改两轮。若网络或访问条件受限，按实际看过的数量说明缺口。也可明确要求离线，只用本地参考和缓存。

### 拿到图后看哪里

1. 打开逐稿对比页，先看约 320 像素宽的缩略图。能否说出哪处发生了变化？
2. 按实际栏宽打开预览，沿同一个样本找到改变的依据。检查下标、边界值和输出是否和报告一致。
3. 在 PowerPoint 的选择窗格中找到分组，记录要改的组名或位置。把本轮 PPTX 和报告放在同一会话，或在新会话中重新附上。

## 微调

### 只改这一张图

反馈时写清 **改哪里、保留什么、怎样算改好**。例如这次只改框架图右侧。

```text
用 $lab-paper-figure 修改附件的框架图。
只改右侧筛选区域，保留左侧和中间的构图、
配色、字体和全部数据。让读者不读图注
也能分清“恰好通过”和“超过阈值”。
把判断依据和对应输出放在同一列，
别新增独立说明框。按原栏宽给出前后对比，
另存为 framework-v2.pptx，保留原稿。
```

把下面任一行加入修改要求，替换成自己的方法名和位置。

| 看到的问题 | 可以直接说 |
| --- | --- |
| 图太满，抓不住贡献 | 只展开决定输出的机制。把未触发的例外和实现细节移到图注或正文，保留判断边界。 |
| 图太空，方法只剩箭头 | 把输入变化前后放到同一把尺上，画出中间状态，把独立说明栏让给这个变化。 |
| 分区太碎 | 把共用同一序列的三步沿原位置对齐，去掉重复标题和外框，保持输入输出可追踪。 |
| 核心技术看不出来 | 正交投影请分别试画垂足与残差、基坐标分解两种方案。遮住标题后仍能看出哪一项被去掉。 |
| 缩印后字太小 | 按 216 pt 检查。主要标签加粗，先缩短说明和合并重复标签，保留变量下标。 |

### 让整篇论文沿用同一画风

如果有可供参考的作者样图，附上两三张，说明哪些特征要沿用。盲画时请使用其他论文的样图。没有样图时，可以直接指定纸面尺寸、字重、颜色和布局偏好。

```text
用 $lab-paper-figure 对照附件的两张样图。
沿用字体、字重、配色和间距，
根据新报告重新设计布局。
主标签按印刷尺寸用 8 pt，变量粗斜体。
青色表示输入、金色表示参照。
把构图约定写入 work/figure-notes.md，
把完整样式保存为 work/style.json。
后续绘图和检查都使用这两个文件，
保留安装目录原样。
```

下次开新会话时把这两个文件一起附上，或明确说“先读 `work/figure-notes.md`，按 `work/style.json` 绘图和验收”。文字约定用于构图与取舍，JSON 控制可量化样式。

<details>
<summary>手动微调字号、配色与线宽</summary>

复制完整的 [assets/style.json](lab-paper-figure/assets/style.json) 到项目的 `work/style.json`，保留未改动的字段。下表的字号和线宽均为纸面 pt。

| 想改的地方 | 配置字段 | v1.4.0 默认值 |
| --- | --- | --- |
| 英文字体 | `font` | `Palatino Linotype` |
| 标题、主标签、次级标签 | `roles.heading`、`roles.label`、`roles.detail` | 8.7、7.5、6.6 |
| 两路对象的填色 | `colors.cyan`、`colors.gold` | `#A2D6DC`、`#FDE499` |
| 普通轮廓、主路径、强调线 | `lines.outline`、`lines.flow`、`lines.focus` | 0.68、0.90、1.05 |

原生绘图脚本创建画布时传入 `Figure(450, 135, style="work/style.json")`。如果复审记录保存在 `work/review.json`，在顶层设置 `"style": "style.json"`，并在 `style_reason` 写清投稿或作者要求。检查时传同一份配置，宽度按实际稿件替换。

以下命令以仓库根目录或解压后 `lab-paper-figure` 的上一级为起点。通过安装器安装时，从论文项目运行，把 `lab-paper-figure/scripts/` 换成安装目录下 `scripts/` 的实际路径，`work/` 仍放在论文项目中。

```sh
python lab-paper-figure/scripts/style_check.py work/framework-v2.pptx --width-pt 450 --style work/style.json --strict
```

修改配置后需要重新生成并渲染图稿。已有 PPTX 不会自动变化。字重由绘图时的文字角色和加粗选项决定。`check`、`layout` 下的阈值只用于检查，改动它们不会改变图中的字重和布局。

</details>

## 从匹配到成图

| 环节 | 需要做出的判断 | 详细说明 |
| --- | --- | --- |
| 提炼主线 | 证据能支持什么结论？读者要追踪的对象是什么？ | [构图与风格](lab-paper-figure/references/design.md) |
| 复核参考 | 哪些图的读序、分支或局部对本稿有用？实际采用了哪几处？ | [检索和复核](lab-paper-figure/references/gallery.md) |
| 设计机制 | 遮住模块名，读者能否看出操作怎样改变了对象？ | [核心概念画法](lab-paper-figure/references/concepts.md) |
| 构图与改稿 | 缩到小图时，哪处变化先被看到？细看时，能否在原位置核对原因？ | [Pinterest、草图和复审](lab-paper-figure/references/review.md) |
| 检查可编辑性 | 下载的 PPT 里哪些是文字、线条和组，哪些是整张图片？ | [定位与提取对象](lab-paper-figure/references/ppt-parts.md) |
| 校样与溯源 | 缩到论文宽度后是否仍清楚？参考的哪一处对应新图的哪个分组？ | [借鉴对照与缩印](lab-paper-figure/references/reference-map.md) |

<details>
<summary>更多图例 · 正交投影、双层优化、词元筛选</summary>

### 从检索候选到正交投影

两幅图使用同一个假设检索任务。已知第 2 个候选才是目标，比较去掉干扰分量前后的排序。数值由示例向量算出，仅说明机制。

![横排 Intro 图，比较原始相似度和投影后的相似度](lab-paper-figure/assets/intro.png)

![框架图，把投影平面、公共垂足、向量和相似度对齐](lab-paper-figure/assets/framework.png)

[双栏中占一栏的 Intro](lab-paper-figure/assets/intro-column.png) · [双层优化的局部示意](lab-paper-figure/assets/bilevel.png) · [绘图源码](lab-paper-figure/scripts/examples.py) · [字号、色板和验收指南](lab-paper-figure/references/style.md)

默认英文用 Palatino Linotype。主要短标签加粗，变量粗斜体。按印刷尺寸分配字号、线宽与间距。投稿规范、作者明确要求或指定样图可以覆盖对应设置。字体文件需在排版环境中可用。

### 词元筛选与交互示例

假设报告写的是“保留分数严格大于阈值的词元，并保持输入顺序”。先把分数和词元上下对齐，再让入选项沿色带落到输出位置。读者可以直接核对为什么是这四个、谁排在谁前面。

![阈值筛选示意。分数超过红色虚线的 x₂、x₅、x₆、x₈ 按原序进入输出。](docs/selection.svg)

上图是机制示意，数值仅用于演示。下载后用浏览器打开 [concept-lab.html](lab-paper-figure/assets/concept-lab.html)，可以调阈值、隐藏文字或导出 SVG。另有正交投影、原型漂移和注意力加权三组示例。交互演示可离线运行，点开论文和图库链接时才需要联网。

</details>

<details>
<summary>本地命令 · 生成示例、检查 PPTX、复审和离线测试</summary>

Codex 根据报告设计图形关系，再调用组件或适合该论文的创作工具绘制。内置组件支持原生文字与上下标、矢量图形、矩阵、特征条、箭头和嵌套分组。以下命令从固定的示例数据重建六份可编辑文件。要画自己的报告，请使用上面的 Codex 提示。

在仓库根目录运行，需 Python 3.10 或更高版本。原生组件、示例、PPTX 检查与基础检索只依赖标准库。解压发布包后也可在 `lab-paper-figure` 文件夹的上一级运行。

```sh
python lab-paper-figure/scripts/examples.py --out work/examples
python lab-paper-figure/scripts/style_check.py work/examples/phase-framework.pptx --width-pt 450 --strict --json work/framework-style.json
python lab-paper-figure/scripts/style_check.py work/examples/phase-intro.pptx --width-pt 216 --strict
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

打开 `work/comparison.html`，切到缩略图模式，再展开主旨与取舍。程序能核对取舍记录、稿件差异、分组和版面指标。参考是否确实看过、技术是否讲清、改稿是否更好，需要看图判断。Pinterest 只用公开可见图片，检索用通用视觉词，不上传稿件。来源不足或旧版记录缺少取舍时会输出 limited。

**单独检索参考图**　下面是一般检索示例。盲画时先去掉 `--previews`，只看 `work/figures/pool.json` 的元数据。用 `--exclude` 排除目标论文及其他版本，核对候选后再加回 `--previews`。详见[图库指南](lab-paper-figure/references/gallery.md)。

```sh
python -m pip install -r lab-paper-figure/requirements.txt
python lab-paper-figure/scripts/gallery.py search --topic "semi-supervised" --structure "teacher student consistency" --focus "confidence threshold" --pool 45 --previews --out work/figures
```

打开 `work/figures/pool.html` 浏览候选。首次运行会拉取公开图目并在本地匹配检索词。只有请求预览或下载时才取相应文件。可按[离线说明](lab-paper-figure/references/gallery.md)复用自己的索引和缓存。脚本不会把技术报告或样图上传到图库。

若 Windows 终端的中文输出乱码，可在 PowerShell 中先运行 `$env:PYTHONUTF8 = '1'`。脚本生成的 HTML 和 JSON 采用 UTF-8。

仅在完整源码仓库根目录运行下列离线测试。安装包里不含 `tests/`，测试无需图库账号、外部素材或 PowerPoint。

```sh
python -B -m unittest discover -s tests -v
```

</details>

## 来源与许可

本项目的原创代码、文档、样图和交互示例采用 [MIT 许可证](LICENSE)。感谢 [Top-Conf Paper Figure Gallery](https://topconf-paper-figure-gallery.cn/) 提供论文图检索和 PPT 下载入口。本项目独立维护，外部链接、可用图目和可编辑程度可能变化。

公开包只含绘图方法、工具、原创示意和少量参考位置标注。论文原图、参考 PPT、作者样图和本地缓存均不随包分发。引用论文请保留出处，直接复用第三方素材前请核实相应授权。
