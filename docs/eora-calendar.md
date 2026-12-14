# 顶部 Eora 日期

日期栏位于全站抬头右侧，普通月份的日期前显示完整 Eld Aedyran 星期名，字号为日期的 60%，使用较淡颜色；例如 `Mecwynsdag 3 Majivèrno, 2026`。空间不足时允许星期换到上一行，窄屏默认分两行并右对齐。节日期间只显示节日名称，例如 `New Year`、`Inprima`，不加星期、日数或年份；三日节日的三天均使用同一名称。普通日期的月份与年份之间用逗号分隔，日数使用普通阿拉伯数字，不加序数后缀。日历不显示悬停提示，北京时间的公历日期保留在无障碍文本中。目前没有指定现实与 Eora 的纪元对应，所以不附加虚构的 AI 年份。文章日期仍使用 Markdown 中的原始日期。

整个日历是指向 [Anni Iroccio Wiki](https://pillarsofeternity.fandom.com/wiki/Anni_Iroccio) 的链接，点击星期、普通日期或节日名称均在新标签页打开。保留现有排版，悬停或键盘聚焦时给日期加下划线，不添加悬停提示。

## 换算约定

每年北京时间（固定 UTC+08:00）的 1 月 1 日 00:00 对齐 Eora 新年。将这一时刻到下一年同一时刻的总时长均分为 334 份：

```text
Eora 日序 = floor((当前时间戳 − 本年起点) × 334 / (下一年起点 − 本年起点)) + 1
```

使用完整时间戳，不先取整为现实日序。一个 Eora 日在平年约为 26 小时 13 分 39 秒，在闰年约为 26 小时 17 分 58 秒。闰年时均匀延长每一个 Eora 日；两边的新年保持对齐。这是博客的现实时间映射规则，并非游戏世界的真实天文换算。

实现使用 UTC 运算加固定八小时，避免依赖读者设备的时区。Eora 换日边界向上取到下一整数毫秒，避免提前换日。页面在公历或 Eora 换日时更新，最多每分钟校正一次；从后台回到前台时也立即刷新。计算完全在浏览器本地完成，静态网站无需每天重新构建。

## 月份与节日

日历表采用游戏内书籍 [The Iroccian Calendar](https://pillars.wiki/pillars-of-eternity/items/the-iroccian-calendar) 列出的顺序：16 个 20 天月份、4 个 3 天换季节日，加上新年与仲年，共 334 天。月份使用书中瓦利亚语拼写，单日节日显示其英文名称；日历数据中的中文是本博客的说明性译名。

规则和完整日历表保存在 `site/lib/eora-calendar.ts`；组件保存在 `site/components/TodayDate.astro`。上述网页只作为资料出处，不参与构建或页面运行。

## 五日星期

《Pillars of Eternity Guidebook》中的日历说明为每周五天、每月四周，星期名称沿用 Eld Aedyran；可参考 [Obsidian 论坛中的原文摘录](https://forums.obsidian.net/topic/83955-anni-iroccio-calendar/)。

| 顺序 | 名称 |
| --- | --- |
| 1 | Godandag |
| 2 | Cönyngsdag |
| 3 | Mecwynsdag |
| 4 | Folcsdag |
| 5 | Rytlingsdag |

按月份与节日分列的结构处理（参见 [Anni Iroccio](https://pillarsofeternity.fandom.com/wiki/Anni_Iroccio)）：16 个普通月份各有 20 天，即四轮五日星期；14 天节日作为月份之外的独立时段，不参与星期轮换，也不显示星期。每月第 1 天为 Godandag，第 20 天为 Rytlingsdag；经过单日或三日节日后，下个月仍从 Godandag 开始。节日照常占用全年 334 天中的相应天数，不从现实时间映射中扣除。星期随已有 Eora 换日时间一起更新，名称与规则保存在源码中，不使用现实的七日星期或外部日期服务，也不将公历年份当作 AI 纪年。

## 验证

`tools/test-calendar.mjs` 随 `make check`、`make smoke` 和 `make build` 执行。覆盖月份与节日顺序、北京时间跨年、日内换日、仲年中点、2 月 29 日、2000/2100 世纪年规则，以及四个年份各 334 个换日边界；同时验证每月四轮五日星期、节日不推进星期，以及所有 14 天节日均只显示名称。还在三个不同进程时区下验证相同时刻的计算结果一致。
