# 从图库筛出值得借鉴的 20 篇论文

以下命令从论文项目目录运行。示例假定当前目录能访问 `lab-paper-figure/scripts/gallery.py`，安装到别处时替换脚本路径即可。输出和缓存都放在项目的 `work/` 下。Python 3.10+ 的标准库可以检索、下载和检查 PPT。安装 Pillow 10.1+ 后还能生成九宫格预览。

## 按任务和结构找候选

盲画时先省略 `--previews`，只看 `pool.json` 的题名、ID、论文链接和图片文件名。对标题变体和同稿版本追加 `--exclude` 再查。它匹配题名子串或完整图库 ID，不能直接按文件名排除。补位的候选也要核对。确认没有目标稿后，使用相同索引和筛选条件加 `--previews`，不要同时刷新索引。局部补查也按这一步操作。

```sh
python lab-paper-figure/scripts/gallery.py search --topic "semi-supervised" --structure "teacher student consistency" --focus "confidence threshold" --aspect 2.4 --pool 45 --previews --out work/figures
```

- `--topic` 写任务和特殊条件，`--structure` 写关键机制或分支关系，`--focus` 写决定画法的难点。优先使用英文短语，脚本也识别部分中文术语。用 `--exclude` 排除本稿标题片段或准确的图库 ID，可重复。已知目标宽高比时传 `--aspect`，示例的 2.4 表示宽度为高度的 2.4 倍。
- 默认 `--role framework` 偏好框架、架构和流程图。需要补看 Intro 图时，用 `--role intro` 另开一个输出目录。默认 `--pool 45` 是待复核的论文数，若合适的图太少可扩大候选池。
- `pool.json` 记录检索词、索引日期、题名、命中词、论文与原图地址、PPT 类型及 ID。`pool.html` 用于逐篇查看。仅当来源标明图号时才显示图号。`--previews` 会下载候选预览到 `img/`，可配合 `sheet-*.jpg` 浏览。省略该选项只检索索引，页面提供原图链接。
- 先用题名词在目录中的稀有程度给匹配加权。同一类命中越多，新增词的影响越小。任务、机制、站点图型、宽高比、PPT 标签分别最多贡献 31、29、28、7、5 分，重点词最多再加 21 分。分数仅决定看图顺序。程序按规范化标题和论文 URL 去重，复核时再合并同一工作的预印本和发表版。
- PPT 标签取自站点。n 表示部分文字和形状，v 表示图形或字形轮廓，t 表示部分文字，b 表示可移动子图，i 表示整幅图片。下载后再检查具体对象。

## 索引、缓存和离线检索

公开包不含全站索引或原图。首次检索从[图库首页](https://topconf-paper-figure-gallery.cn/)定位[图目](https://topconf-paper-figure-gallery.cn/assets/figures.js)与[下载标记](https://topconf-paper-figure-gallery.cn/ppt-download-v1/button.js)，只解析数据，不执行远程脚本。检索词在本地匹配。默认索引保存在输出目录的 `catalog.json.gz`，只含图目和链接等元数据。

- 指定 `--index 路径` 可在多个输出目录间共用索引，支持 JSON 或后缀为 `.gz` 的压缩 JSON。路径不存在时会在线创建。已有索引默认直接复用。联网时可用 `--refresh` 更新，下载或解析失败则提示并沿用旧索引。
- `--offline` 禁止脚本联网，不能和 `--refresh` 同用。没有本地索引时，先联网运行一次检索，或用 `--index` 指向从另一台设备复制过来的索引。
- 索引不含预览。`--previews --cache 旧输出目录` 会从其中的 `img/` 复用预览，`--cache` 可重复。离线时脚本报告缺图序号，页面只加载本地图片。点击外部链接仍需网络。缺图的条目只记为待核查，不算作已看图。

```sh
python lab-paper-figure/scripts/gallery.py search --role intro --topic "semi-supervised" --focus "confidence threshold" --index work/figures/catalog.json.gz --offline --cache work/figures --previews --out work/intro
```

## 为一个核心操作补找画法

先在整图候选中查找相关局部，再按[核心概念的画法](concepts.md)换关系词扩查。沿用相同的排除词，局部来源单列，不占整图参考名额。

```sh
python lab-paper-figure/scripts/gallery.py search --role concept --focus "正交 投影" --structure "subspace residual" --pool 18 --index work/figures/catalog.json.gz --cache work/figures --out work/parts/project --previews
python lab-paper-figure/scripts/gallery.py search --role concept --focus "原型 漂移" --structure "affinity boundary calibration" --pool 12 --index work/figures/catalog.json.gz --cache work/figures --out work/parts/drift --previews
```

局部检索同时匹配[已有的位置标注](../assets/concepts.json)和英文题名。已标注且仍在索引中的条目可按可见关系命中，预览存在时会在 `pool.html` 中画红框，注明可借表达和误用风险。其余条目只靠题名扩查，需要放大核实。此处降低任务词权重，不使用整图宽高比评分。

## 看图和定稿

先浏览预览页，按候选编号记录。放大关键图片，尤其核对箭头、图例和条件。有疑问先读原图注。站点的分类可能和实际用途有偏差。按下面的顺序取舍。

1. **先问这张图能帮读者解决哪一处阅读难点。** 比如教师和学生都在标题里出现，图中却可能画的是课堂问答。表达一致性时，优先找能对齐两路预测、直接看到分歧在哪里的图。
2. **再核对结构。** 共享与独立、并行与先后、分流与合流、条件选择与循环、局部放大与新阶段不可混读。跨领域的好画法也可入选。若只借局部，标明位置。
3. **最后看版面与拆分。** 在同样容易读懂的图中，优先选能放入目标栏宽且对象易改的图。若多张重复同一处理，给更难表达的机制留位置。整图版仍可作为重画参考。确实看不清、只有指标或图被截断时换下一篇。

用 UTF-8 写 `work/figures/review.tsv`，无表头。按**复核后的顺序**每篇一行，用真实的 Tab 分隔四列。第一列用这份 `pool.json` 中的候选序号，后面依次写看见的局部、本稿如何映射、哪些不能照搬。示例序号仅说明格式。

```text
2	中间两行保持师生模型位置一致，右侧对齐两组点云。	让读者逐列对比筛选前后的预测分歧。	删去左侧训练曲线，按本稿定义画置信度筛选。
```

```sh
python lab-paper-figure/scripts/gallery.py pick --out work/figures --notes work/figures/review.tsv
python lab-paper-figure/scripts/gallery.py fetch --out work/figures --ranks 1,2,3 --inspect
```

`pick` 检查候选编号和 20 个不同条目，输出 `top20.html` 与 `top20.json`。表内保留初排编号和复核理由。可用 `--brief "简短的本稿问题"` 添加说明。只有指定数量或明确披露缺口时才用 `--count` 调整篇数。已有复核结果的目录会阻止新的检索覆盖初排编号。定稿后用[参考映射表](reference-map.md)记录每个设计决定。

`fetch` 按**复核后的排名**获取 PPT，需要全部时用 `--ranks all`。它会复用 `ppt/` 内已有文件，`--offline` 时只读本地。下载失败会列出排名，可检查图库按钮或换用其他核实过的参考。`--inspect` 分析第 1 页，在 `inspect/文件名去后缀/` 创建对象索引并将入口写回复核页。用 [ppt_parts.py](ppt-parts.md) 在同一目录提取局部后，再运行一次 `fetch` 即可链接模块副本。

分享时保留论文和图片出处，核对原作的使用条件。预览页使用相对路径，单独复制 HTML 不含图片和 PPT。
