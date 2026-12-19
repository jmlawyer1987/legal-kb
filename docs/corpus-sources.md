# 语料分层与扩展源 / 效力警示源

本文说明知识库的四层语料结构，以及阶段 3「扩展源」（`sources`）与阶段 4「效力警示源」（`warnings`）的字段规范、录入方式与检索表现。

## 一、四层语料与采信优先级

检索与问答按下列顺序采信（数字越小越优先）：

| 优先级 | 层目录 | 名称 | 内容 | 能否作结论依据 |
|---|---|---|---|---|
| 0 | `corpus/markdown/wiki` | 法条/概念镜像 | 法律概念、条文整理 | 可（引用时仍应核对现行文本） |
| 1 | `corpus/markdown/private` | 自有材料 | 脱敏后的模板、争点、地方口径 | 可 |
| 2 | `corpus/markdown/sources` | 阶段 3 扩展源 | 实务文章、公众号 A/B 级文、论文、书籍摘录 | 可佐证，需交叉核对 |
| 3 | `corpus/markdown/warnings` | 阶段 4 效力警示源 | 地方法院指导意见、审判指南、法官会议纪要 | **否，仅作参考** |

## 二、目录结构

```
corpus/markdown/
├─ wiki/       570 篇，外部镜像（不改动）
├─ private/    自有材料（不改动）
├─ sources/    阶段3 扩展源
│  ├─ README.md
│  ├─ _模板.md
│  └─ 合同法-合同解除实务难点-新则.md        # 示例
└─ warnings/   阶段4 效力警示源
   ├─ README.md
   ├─ _模板.md
   └─ 劳动法-劳动争议裁审口径摘录-某高院民一庭.md  # 示例
```

`README.md`、以 `_` 开头的文件、`draft*` 不会进入索引（由 `build_index.py` 的 `collect_files()` 跳过），可安全存放模板与说明。

## 三、命名规则

`<领域>-<主题>-<来源简称>.md`

- 例：`合同法-合同解除实务难点-新则.md`、`劳动法-劳动争议裁审口径-某高院民一庭.md`
- **禁止空格与括号**（中英文括号、书名号、方括号均不得使用），一律用连字符 `-` 连接。
- `add_source.py` 会自动清洗非法字符，手动命名时也请遵守。

## 四、frontmatter 字段表

| 字段 | 适用层 | 必填 | 说明 |
|---|---|---|---|
| `title` | 全部 | 是 | 文章标题，进入 chunk 的上下文前缀 |
| `domain` | 全部 | 是 | 法律领域，如 `合同法`、`劳动法` |
| `source_layer` | 全部 | 是 | 固定为 `sources` 或 `warnings`，决定 chunk 的 `layer` |
| `source_level` | sources / warnings | 是 | sources 为 `A`/`B`；warnings 固定 `warning` |
| `source_name` | 全部 | 是 | 具体出处：公众号名、期刊名、庭室名 |
| `source_url` | 全部 | 二选一 | 公开链接；与 `source_ref` 至少填一个 |
| `source_ref` | 全部 | 二选一 | 无链接时的文献信息（卷期、书名页码、文号） |
| `publish_date` | 全部 | 建议 | 原文发表/出版日期 `YYYY-MM-DD` |
| `captured_date` | 全部 | 是 | 摘录入库日期，`add_source.py` 自动填当天 |
| `authority_note` | **warnings 必填** | 阶段4必填 | 该来源的效力层级、适用范围与限制 |
| `verification` | 全部 | 是 | 与正式法源交叉核对程度：`已核` / `部分核` / `未核` |
| `warning` | warnings | 是 | 固定 `true`，使 chunk 带 `warning` 标志 |

完整示例见两层的 `_模板.md`。

## 五、录入命令

### 方式一：工具录入（推荐）

```bat
:: 阶段3 扩展源（A 级）
python rag\scripts\add_source.py --layer sources --level A ^
  --title "合同解除的实务难点" --source "新则" ^
  --domain "合同法" --date "2026-09-15" --verification "已核" ^
  --url "https://mp.weixin.qq.com/s/xxxx" ^
  --file "D:\下载\文章.md"

:: 阶段4 效力警示源（务必写 authority-note）
python rag\scripts\add_source.py --layer warnings ^
  --title "劳动争议裁审口径摘录" --source "某高院民一庭" ^
  --domain "劳动法" --date "2024-06-01" --verification "部分核" ^
  --ref "某高院民一庭法官会议纪要（2024年第3期）" ^
  --authority-note "系法官会议纪要，非司法解释，不得直接援引。" ^
  --file "D:\下载\纪要.md"
```

工具会：读取 md/txt → 去掉源文件自带 frontmatter → 加新 frontmatter → 按命名规则落盘 → 提示重建索引。文件名冲突时自动加 `-2`、`-3`。

### 方式二：手动放入

按上述规范写 frontmatter 与正文，直接保存到对应目录，然后执行：

```bat
python rag\scripts\build_index.py
```

## 六、索引管线改动

`rag/scripts/build_index.py`：

1. **`LAYERS` 扩展**：新增 `sources`、`warnings`，`collect_files()` 自动纳入。
2. **字段透传**：`make_chunk()` 在原有字段（`text/layer/title/domain/tier/confidence/source_url/source_name/heading/file/seq/chars/file_hash`）之外**新增**：
   `source_level`、`source_ref`、`publish_date`、`captured_date`、`verification`、`authority_note`、`warning`。
   既有字段一律不改不删，wiki 层 5958 条 chunk 结构保持不变。
3. **`warning` 标志**：`source_layer == warnings` 或 frontmatter `warning: true` 时，chunk 的 `warning` 为 `true`，供检索高亮与问答约束。
4. **增量复用向量**：构建时若文件内容未变（`file_hash` 相同），直接复用已有 chunk 与向量，仅对新增/变更文件重新嵌入。`vectors.f32` 与 `chunks.jsonl` 逐条对齐，按文件分组复用，不再全量重算——录入一条新材料只嵌入这一条的 chunk。换 embedding 模型时（`index_meta.json` 的 `embed_model` 不一致）自动放弃复用。

## 七、检索与问答时的层级差异

### `search.py`

- 每条结果显示层标签：`法条/概念镜像` / `自有材料` / `扩展源` / `⚠ 效力警示源`。
- 显示 `source_level`、`source_name`、`verification`、`publish_date`、链接或文献。
- 警示源会额外打印 `⚠ 效力提示：<authority_note>`。

```bat
python rag\scripts\search.py "合同解除通知到达" --layer sources
python rag\scripts\search.py "加班费举证责任" --layer warnings
python rag\scripts\search.py "股东出资加速到期"          # 全层混合
```

### `ask.py`

- 检索结果先按层级稳定排序（wiki > private > sources > warnings），同层内按相关度；警示源无论得分多高都排在最后。
- 注入上下文时，警示源资料头加 `⚠` 与「〔效力警示源·仅作参考·不得作为结论依据〕」及 `authority_note`。
- 系统提示新增第 6 条：警示源类资料不是正式法律渊源，只能作参考线索，严禁单独作为结论依据，引用须注明效力层级并核对法律、行政法规、司法解释。

## 八、验证记录

以 3 条示例条目验证（内容自拟，已在正文标注"示例"）：

- 构建：`573 篇 / 5961 chunk`，`layers: wiki 5958, sources 2, warnings 1`；仅嵌入新增 3 条，复用 5958 条旧向量。
- 检索命中：`--layer sources` 命中「合同解除实务难点」（相似度 0.884），`--layer warnings` 命中并显示 ⚠ 与效力提示。
- 排序：混合检索中警示源得分 1.0048 仍被置于第 8 位（wiki 之后），符合层级纪律。

### 如何删除示例

示例文件：

- `corpus/markdown/sources/合同法-合同解除实务难点-新则.md`
- `corpus/markdown/sources/公司法-股东出资加速到期适用边界-某律所公众号.md`
- `corpus/markdown/warnings/劳动法-劳动争议裁审口径摘录-某高院民一庭.md`

删除后执行 `python rag\scripts\build_index.py` 即可。索引以当前磁盘文件为准重建 chunk 列表，已删除文件的 chunk 不会保留，其余文件复用旧向量，只需重嵌入少量变更部分，无需 `--rebuild`。

## 九、注意事项

1. **不改 wiki / private**：两层现有文件与 chunk 结构保持不变；本次仅新增字段，仅对新层生效。
2. **不换 embedding 模型**：`legal-embed-v1`（bge-m3，1024 维）已锁定，更换将导致全部向量重建。增量复用已按 `embed_model` 校验，换模型不会误用旧向量。
3. **只收公开来源**：两个新层均不得放入涉密、未脱敏的客户材料或未公开内部文件。
4. **A/B 级口径**：A 级须有署名且论点可由法条/裁判文书复核；B 级为综述、访谈、经验总结，仅作线索。
5. **警示源不等于废止**：地方法院口径可能仍有效，但**不是正式法源**，引用前必须核对辖区、时效及是否被新司法解释取代。
6. **纯标准库**：`build_index.py`、`search.py`、`ask.py`、`add_source.py` 均只依赖 Python 标准库，未引入第三方依赖。
