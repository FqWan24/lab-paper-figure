# 将借鉴点定位到实际 PPT 分组

用本地对照页回答两个问题。风格参照决定了哪些视觉选择？复核过的论文中，哪些布局或机制画法真正进入了成图？

## 准备输入

1. 在 PowerPoint 选择窗格中为成图的顶层组合命名，例如 `I1 | 共同输入`、`F2 | 权重变化`。竖线前的编号要在本页唯一。也可以直接用 `I1` 作为组名。
2. 从最终 PPT 按完整页面导出预览图，保持原始比例。任何裁边或加边都会使标注错位。
3. 保存下面的示例为 `work/plan.json`，按实际借鉴关系修改。示例假设两个 PPT 各一页，且复核清单第 3 篇有可供比较的局部。脚本读取真实分组坐标，无法自动判断借鉴理由是否成立。

```json
{
  "title": "从输入缺口到权重变化",
  "slides": [
    {"name": "Intro", "preview": "intro.png"},
    {"name": "Framework", "preview": "framework.png"}
  ],
  "styles": [
    {
      "slide": 1,
      "name": "自备的风格样图",
      "preview": "style.png",
      "label": "配色与字重",
      "heading": "把读者的目光留在缺口处",
      "why": "沿用浅色输入和粗体短标签，只把缺失位置标成暖色。去掉整行底色后，两行输入可以直接对齐。",
      "source": [[6, 15, 34, 56]],
      "groups": ["I1"]
    }
  ],
  "links": [
    {
      "slide": 2,
      "rank": 3,
      "label": "权重变化",
      "heading": "同一列里比较更新前后",
      "why": "参考两行矩阵的共用列坐标，让输入缺口正下方的权重变化一眼可见。删除参考图右侧与本文无关的分支。",
      "source": [[24, 12, 50, 72]],
      "groups": [["F1", "F2"]]
    }
  ]
}
```

- `slides` 按命令中各份 `--pptx` 的次序合并，逐页填写。所有 `slide` 从 1 开始。
- `styles` 放自备图片，`links` 放图库借鉴点。两者至少填写一类。每项可另加 `role` 说明参考用途。
- `preview` 相对计划文件所在目录，支持其目录及子目录里的 PNG、JPEG、WebP 图片，单张不超过 32 MB。
- `rank` 从 1 开始，对应 [gallery.py pick](gallery.md) 写出的 `top20.json` 排名。保留同目录下的 `img/` 缓存。只记录实际采用的借鉴点，页面末尾仍可查看完整复核清单。
- `source` 是参考图局部框列表。每个框依次填写从左、从上、宽、高，占完整图片宽高的百分比，均在 0 到 100 之间。
- `groups` 指向成图中未旋转的顶层组合。`["F1", "F2"]` 分别圈出两组，`[["F1", "F2"]]` 用一个框包住两组。若组名重复或不存在，脚本会提示检查。

## 生成本地对照页

在论文项目目录中使用 Python 3.10+ 运行，无需额外依赖。按实际安装位置替换脚本路径。

```sh
python lab-paper-figure/scripts/reference_map.py --pptx work/intro.pptx --pptx work/framework.pptx --top work/figures/top20.json --plan work/plan.json --out work/map.html
```

只用自备风格图时，删除计划中的 `links`，命令省略 `--top`。用浏览器离线打开生成的 HTML，切换参考图并隐藏标注，检查局部与整体。文件包含所用图片、成图预览、文件名和说明，更新时覆盖同名 HTML。分享前核对素材授权与保密范围。

## 缩印检查

从 PPT 导出紧贴画布的 PDF，再按论文实际排版宽度生成校样。下例用 240 PDF 磅演示，每英寸按 72 磅换算。

```sh
python -m pip install "PyMuPDF>=1.24.3"
python lab-paper-figure/scripts/print_check.py work/intro.pdf --page 1 --width-pt 240 --dpi 160 --out work/proof
```

检查 `proof.pdf` 的实际印刷尺寸、`proof.png` 的整体阅读顺序和 `proof.tsv` 的缩印字号。图片里的文字与转曲字不会进入字号表，需要目视复核。若关键标注难以辨认，先缩短文字、合并重复说明，再调整字号与间距。输出会覆盖同名前缀的旧校样。
