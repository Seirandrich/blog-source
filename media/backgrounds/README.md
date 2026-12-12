# 东域地图背景

页面使用作者选定的第一版等高线转换图，保留较密的地形纹理。它依据 Eora 的东域区域地图制作，不是完整的 Eora 世界地图；线条是装饰性地形演绎，没有真实海拔数据。

| 文件 | 用途 |
| --- | --- |
| `references/eastern-reach.jpg` | 东域原始参考图，包含鹿林、白色远征山脉与瓦利亚共和国；仅供溯源和后续编辑，不随页面发布 |
| `eastern-reach-contours-source.png` | 用户选中的第一版透明背景生成原图，保留完整像素和 alpha；不随页面发布 |
| `eastern-reach-contours.webp` | 原图无损转为 WebP 的发布版本，通过 CSS alpha 遮罩统一线条颜色 |
| `generation-prompt.md` | 选中版本的生成提示词和方式 |

地图原作属于 Obsidian Entertainment / Pillars of Eternity。参考图取自 [Shacknews 的 Pillars of Eternity 回顾文章](https://www.shacknews.com/article/103473/beneath-a-starless-sky-pillars-of-eternity-and-the-infinity-engine-era-of-rpgs?page=11)，[原图地址](https://d1lss44hh2trtw.cloudfront.net/assets/editorial/2018/10/poe1-worldmap2.jpg)。原作权利不因本次背景转换而变更。

用内置图像生成工具将参考图转换成透明等高线图；用户选择第一版，第二版未接入页面。发布时不再调用生成服务，也不下载地图。`global.css` 引用本地 WebP，以灰蓝渐变、中心阅读区遮罩和抬头的半透明色面控制层次；背景不接收鼠标事件，不参与无障碍阅读，也没有滚动或视差动画。

生成原图可用项目内已有 Sharp 无损转成发布图：

```sh
bash tools/env.sh run node --input-type=module -e "import sharp from 'sharp'; await sharp('media/backgrounds/eastern-reach-contours-source.png').webp({lossless:true, effort:6}).toFile('media/backgrounds/eastern-reach-contours.webp');"
```
