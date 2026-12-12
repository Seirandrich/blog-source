# Bangumi 收藏库小样本

本文保留首次六条样本试验的过程。此后已完成 781 条收藏及图片的正式全量导入，当前状态见 [首次导入验收](bangumi-import-audit.md)。下列六条 JSON 已由认证同步更新；历史样本清单的哈希代表初次采集版本，不应拿来校验当前文件。

2026-12-12：从本人公开的[已玩游戏列表](https://bangumi.tv/game/list/seiran/collect)读取当前列表中的前六项，保存为六份真实 JSON，并下载六张缩略图。此次验证收藏文本库、日期、本地图片关联、校验及 SQL 导出；没有启动全量抓取。

## 直接打开数据

| 作品 | key | 评分 | 网页收藏日期 | 短评 |
| --- | --- | --- | --- | --- |
| 潜龙谍影5 幻痛 | [56706](../data/bangumi/56706.json) | 9 | 2026-12-05 | 已保存全文 |
| 荒野大镖客：救赎 | [3504](../data/bangumi/3504.json) | 9 | 2026-11-12 | 已保存全文 |
| 刺客信条4：黑旗 | [66279](../data/bangumi/66279.json) | 未评分 | 2026-11-08 | 空 |
| 刺客信条3 | [37664](../data/bangumi/37664.json) | 未评分 | 2026-11-08 | 空 |
| 刺客信条2 | [8612](../data/bangumi/8612.json) | 未评分 | 2026-11-08 | 空 |
| 潜龙谍影5 原爆点 | [96750](../data/bangumi/96750.json) | 7 | 2026-11-08 | 已保存全文 |

每份文件直接用文本编辑器或 GitHub 打开即可。评分从收藏行的星级读取，未出现星级时记录为 `null`，而不是 0；空短评为 `""`，标签保持网页中的顺序。所有采集字段来自浏览器当前页面，不使用搜索缓存补写评分或猜测内容。

## 格式 v1

格式定义在 [record.schema.json](../schemas/bangumi/record.schema.json)。每条记录包括：

| 字段 | 内容 |
| --- | --- |
| `schema_version`、`subject_id` | 格式版本与唯一作品编号，编号必须与 JSON 文件名一致 |
| `subject` | 中英文／原文名称、作品类型、网页基础信息、作品链接及封面来源 |
| `collection` | 本人账号、已完成状态、评分、标签、完整短评、网页日期和可见性 |
| `source` | 采集方式与带作品锚点的收藏页地址 |

`collection.date` 保存便于排序的 `YYYY-MM-DD`，`date_raw` 保留网页原文，例如 `2026-12-5`。本次页面只显示到天，所以 `date_precision` 为 `day`，不补造时分秒。首页最近短评将从短评非空的记录中按此日期排序。采集日期另存于[样本导入清单](../data/imports/bangumi/sample-2026-12-12.json)。

本地目录、脚本和命令统一使用完整的 `bangumi`。数据文件与缩略图按下面的关系保存：

| 路径 | 内容 |
| --- | --- |
| `data/bangumi/56706.json` | 一部作品的资料与收藏记录 |
| `data/bangumi/thumbnails/56706.jpg` | 该作品实际下载的缩略图 |

`subject.cover.local_path` 保存相对于 JSON 的路径，例如 `thumbnails/56706.jpg`；`source_url` 保留原始地址用于溯源。整体复制 `data/bangumi/` 后，图片关联仍然有效。六张 JPEG 均为网页实际提供的 400 像素宽缩略图，单张约 27–52 KB，不需要再次压缩。它们与 JSON 一起纳入 Git，不依赖访问时从 Bangumi 加载。

校验器检查缩略图路径、文件名与作品 ID 是否一致，文件是否存在以及大小是否超过 3 MB。若未来有暂时无法下载的图片，`local_path: null` 仅表示待补齐，不可算作完成的媒体备份。本轮没有改动现有 logo、字体、背景或文章图片。

这六条记录在未登录页面可见，因此为公开收藏。当前校验器拒绝 `private: true`，以防私密记录进入公开库。它也拒绝未知字段、重复标签、无效日期、错误类型及文件名／key 不一致；将来扩展字段时需同时升级格式、映射和测试。

## 校验与导出

使用已安装的项目 Python，无需安装新的依赖，也无需访问 Bangumi：

```sh
make bangumi-check
make bangumi-test
```

当前日常命令不生成 SQL／SQLite 文件，已有导出已清理。测试在临时目录验证还原能力，结束后自动删除。以后明确需要导出时，可以执行 `bash tools/env.sh run python -B tools/bangumi.py export --output-dir <输出目录>`，必须自己指定目的地。JSON 始终是正式数据来源；`.sql` 使用 SQLite 方言，包含建表、索引和数据，不承诺直接兼容 MySQL 或 PostgreSQL。

SQL 映射在 [sqlite.sql](../schemas/bangumi/sqlite.sql)，包含作品 `subjects`、本人收藏 `collections` 与有序标签 `collection_tags` 三张表。导出时重新读回所有字段，并将 SQL 脚本导入一个空数据库，再与 JSON 逐字段比较；标签顺序、中文、空值和短评正文均须一致才能完成导出。

例如可在 SQLite 客户端中执行：

```sql
SELECT s.subject_id, s.name_cn, c.rating, c.date, c.comment
FROM subjects AS s
JOIN collections AS c USING (subject_id)
WHERE c.comment <> ''
ORDER BY c.date DESC, s.subject_id;
```

`tools/bangumi.py` 使用标准库，按仓库 schema 中实际使用的规则执行校验；它不是通用 JSON Schema 引擎。遇到未实现的 schema 关键字会报错，避免静默漏检。导出前还检查文件名对应、日期原文、来源用户和本地封面路径。SQL 保存图片相对路径，其基准仍是 `data/bangumi/` 数据根目录，而不是 `.work/` 导出目录；图片文件仍需随文本库一起保留。

## 验证范围与后续

- 已验证：六条公开游戏收藏及缩略图，三条有评分和短评、三条无评分和短评；UTF-8 JSON、网页日期、SQL／SQLite 逐字段还原。缩略图通过实际解码及尺寸、大小核对。
- 十项数据测试通过，包含数据库文件夹整体搬移、缺失图片和超大图片检查。另在独立临时目录中仅复制 JSON、缩略图、schema 和 Python 工具，重新测试并导出；SQL 输出与工作区一致，源文件未变化。独立目录已清理。
- 样本阶段的终端无法解析 `api.bgm.tv`，六条初始数据通过浏览器读取网页获得；该阶段尚未验证 API 抓取、登录态、R18 或私密收藏。
- 本轮未导入长日志或年度目录，也未将收藏库接入前端。日志后续直接进入 `content/posts/`，通过 `bgm` 引用作品编号。
- 后续真实账号已通过普通条目 56706 与受限条目 491453 的封面验证，并完成 781 条收藏和缩略图全量导入；日常同步方法见 [抓取与认证验证](bangumi-sync.md)。

已知未完成项保留在导入清单中。样本文件和工具当前仅写入工作区；提交并推送后，其他电脑才能从 Git 取得它们。
