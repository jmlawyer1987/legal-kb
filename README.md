# 法律知识库（Legal KB）

> 本地、离线、可追溯的中国法律知识库 · **macOS 适用版**
> 安装位置：任意本地目录（下文以 `$KB` 指代仓库所在目录）
> 统计截点：2026-12-19

在本地模型之外独立维护的一套可检索法律知识库，与生成模型解耦——换模型不影响知识库。核心主张：**来源可追溯、效力可分层、全链路不出本机**。

当前索引：**573 篇 Markdown、5,961 个 chunk**（wiki 5,958 / sources 2 / warnings 1 / private 0），向量 1024 维 float32，embedding 模型 `legal-embed-v1`（bge-m3，长期锁定）。

---

## 一、数据源选择理由及简介

### 1. 数据源清单

| 数据源 | 性质与内容 | 仓库内位置 | 当前规模 | 取得方式 | 使用边界 |
| --- | --- | --- | --- | --- | --- |
| **权威法规库**（LawRefBook/Laws） | 源自国家法律法规数据库的结构化汇编，带发布/施行日期与版本号（publish / valid_from / ver） | `corpus/legal-sources/laws.sqlite3`、`rag/data/law_sources/` | 5,256 部法律法规、72 个分类；本地核验缓存 51 份法规 Markdown | 公开仓库下载 | 公开法律文本；仅作本地核验基准，不再分发；不入向量索引 |
| **wiki 层**（法律概念镜像） | `wiki.legalagi.cn` 法律概念条目，六段式结构（核心法条 / 现行规则 / 证据时间线 / 来源权威分布 / 原始资料索引等） | `corpus/markdown/wiki/` | 570 篇、26 个领域、约 269 万字 | sitemap 增量抓取 | 归站方所有，**仅限个人检索，不得对外分发** |
| **private 层**（自有材料） | 所内模板、争点框架、地方口径摘录、培训材料（结案后脱敏沉淀） | `corpus/markdown/private/` | 0 篇（规则已就位，按结案节奏沉淀） | 人工重写 + 脱敏 | 归个人所有 |
| **sources 层**（扩展源） | 公开实务文章、A/B 级公众号原创文、学术论文、专业书籍摘录 | `corpus/markdown/sources/` | 2 篇（内容自拟，管线验证用示例） | 人工遴选 + `add_source.py` | 公开来源、保留出处；仅可佐证，需交叉核对 |
| **warnings 层**（效力警示源） | 已公开的地方法院指导意见、审判指南、法官会议纪要 | `corpus/markdown/warnings/` | 1 篇（示例） | 人工遴选 + `add_source.py` | 公开来源；非正式法源，**仅作参考** |

### 2. 为什么选这几类数据源

**（1）以权威法规为效力基准。** 法律意见的最终依据只能是法律、行政法规、司法解释等正式法源。选择 LawRefBook/Laws 汇编，是因为其免费公开、结构化、带版本日期且覆盖完整（5,256 部），可支撑对镜像内容做逐条引用核验；相比商业数据库节省成本，相比零散网页可靠，且可离线保存。

**（2）以 wiki 概念镜像承担“体系化 + 可检索”的骨架。** 选择镜像而非从零编写，理由有三：① 结构统一，每篇按固定六段组织，天然适合按 H2 主节切块与检索；② 自带可计算的质量字段——`tier`（T1 Canon 158 篇 / T1 Core 1 篇 / T2 Developing 411 篇）、`confidence`（high 43 / medium 290 / low 222，另 15 篇未标注）、`recheck`（按 60/90/180 天排期复检）、`source_count` 与出处链接，可追溯、可审计；③ 覆盖 26 个法律领域、570 篇、约 269 万字，由站方从 43,000+ 篇原始法律资料提炼而成——对个人而言自建同等规模语料，瓶颈在语料积累而非算力，镜像 + 本地核验是更现实的路径。

**（3）对镜像的局限有明确认识与兜底。** 站方自述“内容由 AI 自动提取并整理，人类尚未审核校正，谨慎采纳”。因此本地不把它当权威：① 定位为线索层，采信优先级排在法规与自有材料之后；② 已完成首轮引用审计——570 篇抽得 6,439 处法条引用、涉及 333 部法，对引用量前 45 部（5,220 处、占 81%）对照权威文本核验，条号存在 5,217 处、命中率 99.9%，查出 3 处真实错误（2 处条号越界、1 处法名张冠李戴）；③ 正式出具意见前仍按法条核验链回查权威法规数据库。

**（4）sources 与 warnings 补足“正式法源之外、实务确有价值”的缺口。** 地方法院指导意见、法官会议纪要、高质量实务文章常是当地裁判口径的直接来源，但不属正式法源。单独设层并强制标注（检索前缀 `⚠ 效力警示源`、字段 `authority_note`、问答要求不得单独作为结论依据），既保留参考价值，又防止被误当法律依据。sources 层再分 A 级（有署名、论点可由法条或裁判文书复核）与 B 级（综述/访谈/经验总结，仅作线索）。

**（5）private 层是唯一不可替代的长期资产。** 所内模板、审查清单、地方口径与代理思路是通用知识库没有的，采信优先级仅次于法条；但只在结案后、脱敏后沉淀，不存原始卷宗。

### 3. 不选或慎选哪些来源

| 来源 | 不纳入或限制原因 |
| --- | --- |
| 裁判文书网及文书聚合站全量抓取 | 文书含姓名、住址、身份证号等个人信息，批量采集入库存在个人信息保护与再识别风险；仅按需个案使用，且不进入索引 |
| 商业数据库（北大法宝、威科先行等） | 许可协议限制本地存储与二次利用，仅人工查阅，不批量导出入库 |
| 知识付费文章、受版权保护的图书全文 | 版权限制；只收短摘录并注明出处，或只记录文献信息 |
| 全网通用爬虫、论坛及无署名自媒体内容 | 无法溯源、质量不可控、易与现行法冲突；sources 层明确拒收洗稿、拼接文、营销软文、无实质分析的转载 |
| 任何云端 API / SaaS 知识库 | 客户材料与未公开笔记上云不可控；全链路仅调用本机回环服务，离线可用 |

### 4. 采信优先级

检索与问答按层稳定排序（数值越小越优先）：`wiki(0) → private(1) → sources(2) → warnings(3)`；warnings 无论相似度多高都排在最后并带警示。`build_index.py` 的 `LAYER_PRIORITY` 定义该顺序，`search.py` / `ask.py` 据此标注来源层级与标签：

| 层 | 检索标签 |
| --- | --- |
| wiki | 法条/概念镜像 |
| private | 自有材料 |
| sources | 扩展源 |
| warnings | ⚠ 效力警示源 |

---

## 二、macOS 安装与初始化

### 1. 环境要求

- macOS（Apple Silicon / Intel 均可），系统自带 `/bin/bash` 与 `python3` 即可
- **Python 3.9+，纯标准库，无需 pip 安装任何第三方包**（定时任务要长期运行，依赖越少越不易失效）
- 本机 Ollama 服务（仅向量化与问答生成需要；服务地址不写入仓库，见第 3 小节配置）
- Python 脚本运行所需的模型服务地址从仓库外配置读取

### 2. 安装依赖

```bash
# Homebrew（已安装可跳过）
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Ollama 与 Python
brew install ollama python3
brew services start ollama          # 之后开机自启；也可临时用 `ollama serve`

# 向量模型：bge-m3 并固定为脚本内置别名 legal-embed-v1（必须步骤）
ollama pull bge-m3
ollama cp bge-m3 legal-embed-v1
ollama list                         # 确认出现 legal-embed-v1

# 生成模型（仅 ask.py 问答需要；检索不需要）
# 脚本默认模型名为 legal-27b-q4-v1；可按本机内存改用较小模型，并通过 --model 指定
ollama pull qwen3.8:27b             # 约 18 GB，需充足内存/显存
ollama cp qwen3.8:27b legal-27b-q4-v1
```

> 若 Mac 内存不足以跑 27B，可拉取较小模型（如 7B/14B 档）后 `ollama cp <源模型> legal-27b-q4-v1`，或运行时加 `--model <本机模型名>`。`bge-m3`（约 1.2 GB）务必按别名固定，换 embedding 模型会导致索引全量重建。

### 3. 配置本地模型服务地址（必做）

仓库不保存本机模型服务地址。请在本机（仓库之外）以下列任一方式提供：

```bash
# 方式一：环境变量（当前终端有效）
export LEGAL_KB_OLLAMA="http://<本机服务地址>:<端口>"

# 方式二：用户目录配置文件（推荐，长期有效且不会被提交）
mkdir -p ~/.legal-kb
cat > ~/.legal-kb/config.json <<'JSON'
{"ollama_url": "http://<本机服务地址>:<端口>"}
JSON
chmod 600 ~/.legal-kb/config.json
```

> `<本机服务地址>:<端口>` 请按本机 Ollama 实际监听地址填写；配置位于 `~/.legal-kb/`（仓库之外），不会被提交。

### 4. 获取本仓库（含语料与索引）

```bash
git clone <本仓库地址> "$HOME/legal-kb"
export KB="$HOME/legal-kb"          # 下文统一用 $KB 指代仓库目录，可按实际位置修改
cd "$KB"
```

仓库为公开库，克隆无需认证。克隆后 `$KB` 下的脚本与索引可直接使用（若未设置 `KB`，请先 `export KB=<仓库实际目录>`）。

### 5. 验证

```bash
cd "$KB"
python3 rag/scripts/build_index.py --stats
python3 rag/scripts/search.py "约定的解除条件成就是否产生解除权" --top 5
```

---

## 三、目录结构

```
$KB/
├── README.md                        本文件
├── .gitignore
├── corpus/
│   ├── legal-sources/               权威法规库
│   │   ├── laws.sqlite3             5,256 部法规元数据（law / category / relationship）
│   │   └── laws/                    法规原文样例
│   ├── markdown/                    语料层（参与索引）
│   │   ├── wiki/                    570 篇概念镜像（含 frontmatter）
│   │   ├── private/                 自有材料（当前仅 README，0 篇入索引）
│   │   ├── sources/                 扩展源（2 篇示例 + 模板 + 说明）
│   │   └── warnings/                效力警示源（1 篇示例 + 模板 + 说明）
│   └── raw/                         原始 PDF / 扫描件（不入库，已 gitignore）
├── rag/
│   ├── scripts/                     全部 Python 脚本（纯标准库）
│   │   ├── crawl_wiki.py            sitemap 增量抓取 HTML → Markdown
│   │   ├── build_index.py           切分、向量化、增量复用
│   │   ├── search.py                混合检索（向量 + n-gram 关键词）
│   │   ├── kb_config.py             从仓库外配置读取模型服务地址
│   │   ├── ask.py                   RAG 问答（检索 + 本地模型作答）
│   │   ├── add_source.py            人工录入 sources / warnings
│   │   ├── update_kb.py             一键更新（抓取 + 建索引）
│   │   ├── extract_citations.py     抽取《法名》第X条引用
│   │   ├── verify_citations.py      对照权威文本核验条号
│   │   └── check_article.py         单条法条核验
│   ├── index/
│   │   ├── chunks.jsonl             每条 chunk 原文 + 元数据
│   │   ├── vectors.f32              归一化向量（float32，与 chunks 逐条对齐）
│   │   └── index_meta.json          构建信息（模型、维度、数量、时间）
│   └── data/
│       ├── wiki_manifest.json       570 篇抓取清单（url/lastmod/hash）
│       ├── sitemap.xml              sitemap 本地缓存
│       ├── law_sources/             51 份核验用法规原文缓存
│       ├── laws_tree.json           法规库目录树缓存
│       ├── citations.json           引用统计（按法）
│       ├── citation_sites.jsonl     逐条引用出处与上下文
│       └── verification.json        核验明细
├── docs/
│   ├── corpus-sources.md            语料分层与字段规范
│   ├── citation-audit.md            法条引用审计报告
│   └── wiki-methodology.md          wiki 来源方法论拆解
└── scripts/
    └── mac/
        ├── update-kb.sh             launchd 调用的更新入口
        └── com.legal.kb.weekly.plist launchd 计划任务模板（每周一 09:00）
```

---

## 四、数据采集方法的详细说明

### 1. 合法性前提

- 只采集**公开可访问**内容，不登录、不绕验证码、不破解反爬；抓取前确认站方 `robots.txt`（当前为 `Allow: /`）。
- `User-Agent` 明确标识用途：`Mozilla/5.0 (compatible; LegalKbBuilder/1.0; personal research use)`。
- 抓取范围严格以站点地图列出的文章 URL 为界（598 条 URL 中筛选 `/article/` 路径共 570 篇），不做链接扩散式爬取。
- 镜像内容仅限个人研究检索：不对外分发、不转售、不用于训练其他模型。
- 所有采集在本机执行，不经过任何第三方云服务。

### 2. wiki 层：基于 sitemap 的增量抓取（`rag/scripts/crawl_wiki.py`）

实现：纯 Python 标准库（`urllib`、`html.parser`、`re`、`hashlib`、`json`），无第三方依赖。

**（1）发现与增量判定**

1. 拉取 `https://wiki.legalagi.cn/sitemap.xml`，缓存到 `rag/data/sitemap.xml`；拉取失败自动回退本地缓存；解析 `<url><loc>…</loc><lastmod>…</lastmod></url>`，仅保留 `/article/` 条目（570 篇）。
2. 读取清单 `rag/data/wiki_manifest.json`。满足任一条件才进入待抓列表：`--full` 全量模式、清单无记录、本地文件缺失、`lastmod` 与清单不一致。
3. 下载完成后计算正文 `sha256` 前 16 位，与清单 `hash` 相同则跳过写入（仅更新 `lastmod`）——即“lastmod + 正文哈希”双校验，避免站方无实质改动却重写文件。

**（2）礼貌抓取与容错**

| 参数 | 值 |
| --- | --- |
| 并发 | 串行，无并发连接 |
| 请求间隔 | 0.35 秒 |
| 超时 | 30 秒 |
| 失败重试 | 最多 3 次，退避 1.5s × 第 n 次 |
| 失败处理 | 记录 `FAIL`，不写半截文件，继续下一篇 |
| 辅助开关 | `--limit N` 调试抓数、`--dry-run` 只列计划不发请求 |

**（3）页面解析（HTML → DOM → Markdown）**

- 用 `HTMLParser` 自建轻量 DOM；解析时直接跳过 `script/style/nav/aside/svg/noscript/button/form` 等非正文标签。
- 抽取字段：标题取 `h1.article-title`；领域取指向 `../domain/` 的链接；元数据取 `div.article-meta` 内 `span`（`domain-tag` / `tier-badge` / `conf-badge` / `meta-item` 的复检、最后更新、引用来源）。
- 正文取 `div.article-content`，删除其中 `anchor-card` 锚点卡片后转为 Markdown（见第五节）。

**（4）落盘格式**

`corpus/markdown/wiki/<slug>.md`，YAML frontmatter 含：`title`、`domain`、`tier`、`confidence`、`recheck`、`wiki_updated`、`source_count`、`lastmod`、`source_url`、`source_layer: wiki`、`source_name`、`usage: personal research only; do not redistribute`、`content_hash`、`fetched_at`；正文以二级标题 `##` 分节。

**（5）清单与血缘**

`rag/data/wiki_manifest.json` 逐篇记录 `url / lastmod / hash / title / domain / tier / confidence / chars / file / fetched_at`，既是增量依据，也是数据血缘台账：可回答“这篇来自哪个 URL、哪次抓取、何时更新”。

**（6）手动采集命令**

```bash
cd "$KB"
python3 rag/scripts/crawl_wiki.py              # 增量抓取
python3 rag/scripts/crawl_wiki.py --full       # 全量重抓
python3 rag/scripts/crawl_wiki.py --dry-run    # 只列出计划，不发请求
```

### 3. sources / warnings / private 层：人工遴选录入

- **入口工具**：`python3 rag/scripts/add_source.py`，必填 `--layer`（sources/warnings）、`--title`、`--source`、`--file`，以及 `--url` 或 `--ref` 至少其一（保证可溯源）；warnings 必填 `--authority-note`；`--verification` 取 已核/部分核/未核（默认未核，从保守值起算）。
- **录入动作**：读取 md/txt（编码依次尝试 `utf-8-sig → utf-8 → gb18030`）→ 去除源文件自带 frontmatter → 无一级标题时补 `# 标题` → 写入标准 frontmatter（自动填 `captured_date`，warnings 追加 `warning: true`）→ 按 `<领域>-<主题>-<来源简称>` 自动清洗命名落盘 → 同名自动加 `-2`、`-3`。
- **private 层**：不通过脚本自动产出。由执业者在**结案后**从案卷中挑出“下次还会用”的内容（审查清单、争点框架、地方口径摘录、代理思路），按第六节脱敏后手工写入 `corpus/markdown/private/`，带 `source_layer: private`。未脱敏原始卷宗与过程稿留在案卷目录，**不入库**。
- 人工录入后执行 `python3 rag/scripts/build_index.py` 增量重建索引。

### 4. 权威法规库采集

- 来源：公开仓库 [LawRefBook/Laws](https://github.com/LawRefBook/Laws)，系国家法律法规数据库的结构化汇编，带发布/施行日期与版本号，2026-11-18 更新。
- 落地：`corpus/legal-sources/laws.sqlite3`（`law` 表 5,256 条、`category` 72 个分类）；核验脚本按需将引用到的法规正文缓存为 Markdown 存 `rag/data/law_sources/`（当前 51 个文件，民法典按编拆分）。
- 说明：原计划的商业法规数据库接口因配额受限，改用该公开汇编；**正式出具意见前仍以国家法律法规数据库或权威商业法规库原文终审**。

---

## 五、数据清洗方法的详细说明

清洗分四个环节：抓取期源端清洗 → 人工录入期规范化 → 建索引期切分清洗 → 质量校验。全部脚本化、可重复执行。

### 1. 抓取期源端清洗（`crawl_wiki.py`）

| # | 清洗项 | 具体做法 |
| --- | --- | --- |
| 1 | 模板噪声剔除 | 解析阶段跳过 `script/style/nav/aside/svg/noscript/button/form` 全部子树；正文中删除 `anchor-card` 类锚点卡片；`convert_charrefs=True` 还原 HTML 实体 |
| 2 | 空白归一化 | 行内连续空格/制表符折叠为单空格并去首尾；行尾空白删除；3 个及以上连续换行压缩为 2 个；删除空加粗标记 `** **`；文末统一补一个换行 |
| 3 | 结构保真转换 | 标题 `h1–h6` → `#`–`######`；段落空行分隔；有序/无序列表保留层级缩进；表格 → GFM 管道表格并按最宽行补空单元格；引用块逐行加 `> `；代码块用围栏包裹；`strong/b` → `**…**`、`em/i` → `*…*`、`code` → 反引号；`related-tags` 区块转为顿号连接的概念名列表 |
| 4 | 空/异常内容过滤 | 正文不足 200 字判定为异常页，计失败、**不写文件**；解析异常同样计失败并跳过，不产生半成品 |
| 5 | 重复/过期内容控制 | 正文 `sha256` 前 16 位作为 `content_hash`；`lastmod` 未变且哈希一致不重写；仅 `--full` 强制覆盖 |
| 6 | 元数据规范化 | 抓取的 `tier/confidence/recheck/source_count` 等写入 frontmatter，固定标注 `source_layer: wiki` 与使用边界；`fetched_at` 记录抓取时间；文件名过滤反斜杠、斜杠、冒号、星号、问号、引号、尖括号、竖线等非法字符 |

### 2. 人工录入期规范化（`add_source.py`）

| # | 清洗项 | 具体做法 |
| --- | --- | --- |
| 1 | 编码统一 | 依次尝试 UTF-8(BOM) → UTF-8 → GB18030 解码，全部失败则报错退出；输出统一 UTF-8、LF 换行 |
| 2 | 重复头清理 | 识别并剥离源文件自带的 `--- … ---` frontmatter，避免双层头 |
| 3 | 标题补齐 | 正文首行不是 `# ` 时自动补 `# <title>` |
| 4 | 字段转义 | YAML 双引号值转义 `\` 与 `"`；字段内换行折叠为空格 |
| 5 | 文件名校验 | 仅保留中文、字母、数字、连字符；去除空格与各种括号；领域/主题/来源分别截断至 10/24/12 字符；连续连字符合并；空名回退“未命名”；重名自动 `-2/-3` |
| 6 | 准入校验 | 无 `url` 且无 `ref` 拒收（不可溯源）；sources 等级仅接受 A/B；warnings 缺 `authority-note` 拒收；空正文拒收；核验状态默认“未核” |
| 7 | 分类标注 | 写入 `source_layer`、`source_level`、`verification`、`publish_date`、`captured_date`；warnings 固定 `source_level: warning` 与 `warning: true` |

### 3. 建索引期切分与结构化清洗（`build_index.py`）

| # | 清洗项 | 具体做法 |
| --- | --- | --- |
| 1 | 入库白名单 | 仅扫描四层目录下的 `.md`；`README*`、`_` 开头（模板/说明）、`draft*` 一律跳过；每层按文件名排序，结果确定可复现 |
| 2 | 元数据/正文分离 | 解析 `key: value` 并去除包裹引号，正文才进切片；元数据写入 chunk 字段，不污染向量文本 |
| 3 | 标题处理 | `#` 一级标题行跳过（标题已在 frontmatter）；切片统一加 `【标题】` 上下文前缀，保证脱离原文后仍知道主题 |
| 4 | 语义切分 | **按 H2 主节累积切分**：H3/H4 小节内联保留在所属 H2 内，不单独切；相邻主节累积到接近上限再切，过短主节自动与相邻合并；空主节丢弃。调整前后对比：按每个小标题切 3,531 块、中位 181 字（过碎）→ 按 H2 累积切 1,303 块、中位 868 字 |
| 5 | 超长段落切分 | 单块上限 `MAX_CHARS = 1100` 字；超长时用字符窗口切分，优先在句号 `。` 或换行处断开，相邻块重叠 `OVERLAP = 120` 字，防止跨块句子被截断 |
| 6 | 向量归一化 | 调本机 Ollama `bge-m3`（`legal-embed-v1`）批量嵌入（BATCH=16）；向量 L2 归一化后以 float32 写入 `vectors.f32`，与 `chunks.jsonl` 逐条对齐并校验维度一致 |
| 7 | 增量与失效控制 | 以文件 `sha256` 前 16 位判断是否复用旧切片与旧向量；仅新增/变更文件重新切分和嵌入；`embed_model` 变更时旧向量缓存整体失效，必须 `--rebuild` |

**chunk 元数据（每条均带）**：`text / layer / title / domain / tier / confidence / source_url / source_name / source_level / source_ref / publish_date / captured_date / verification / authority_note / warning / heading / file / seq / chars / file_hash`——每条切片均可回溯到文件、层级、出处与效力状态。

### 4. 质量校验（引用审计）

- `extract_citations.py`：正则 + 中文数字转换，抽取《法名》第X条（兼容“第五百六十二条”“第 562 条”等写法），输出 `citations.json`、`citation_sites.jsonl`（逐条出处与上下文）。
- `verify_citations.py`：对照 `rag/data/law_sources/` 权威文本核验条号是否存在，输出 `verification.json`。首轮结果：570 篇、6,439 处引用、333 部法；前 45 部（5,220 处、占 81%）条号存在 5,217 处，命中率 99.9%，查出 3 处错误（《公司法》第 332 条不存在 ×2、《劳动合同法》第 113 条系法名错误 ×1）。
- **已知局限**：该核验只验证“条号存在”，不验证条文内容与文章主张是否一致；正式使用前仍需按工作区法条核验链回查权威法规数据库。

---

## 六、脱敏处理方法的详细说明

> 说明：当前脱敏以**制度隔离 + 人工脱敏 + 正则自检**为主，尚未编写自动化脱敏脚本；`private` 层现有 0 篇，索引中不含任何真实当事人个人信息。

### 1. 数据分级与隔离（第一道防线）

| 层级 | 内容 | 处理方式 |
| --- | --- | --- |
| 公开 | 法律法规、公开裁判文书、公开出版教材、公开文章 | 可入知识库（wiki / sources / warnings 及法规库）；仍不得批量入库含个人信息的裁判文书 |
| 内部 | 所内模板、审查清单、研究笔记、脱敏后的案件总结 | 脱敏后可入 `private` 层；不出本机 |
| 涉密 | 未脱敏的客户材料、原始案卷、证据、沟通记录 | **仅本地模型处理，禁止进入任何云端服务，禁止进入索引** |

- **单一事实来源**：原始卷宗只存工作区案卷目录（`<工作区案卷根目录>/<年份>/<案卷号>/`）；按工作区规则 `input/`、`往来/` 只读不改，不复制到 `corpus/`、不进任何索引。
- **语料层只收可复用知识**：`private` 层入库时机是**结案后一次性沉淀**，只挑“下次还会用”的审查清单、争点框架、地方口径摘录、代理思路；成卷材料不复制进目录。
- **技术隔离**：Ollama 仅监听本机回环地址（地址从仓库外配置读取，不写入仓库）；向量化、建索引、检索、问答全部本机完成，`search.py` / `ask.py` 不调用外部网络，无云同步目录。
- **最小化准入**：`sources` / `warnings` 只收公开来源，明确拒收未脱敏客户材料与未公开内部文件；无法确认是否已脱敏的，一律视为涉密。

### 2. 脱敏对象与替换规则（针对拟入 `private` 层的材料）

原则：**删除优先于替换，替换优先于概括**；同一材料代称前后一致；不得保留可直接或组合识别到具体个人的信息。

| 类别 | 具体项 | 处理方式 |
| --- | --- | --- |
| 自然人 | 姓名、曾用名、化名 | 统一替换为“张某 / 李某”或“甲 / 乙 / 丙”；同一文档同一人用同一代称 |
| 法人/机构 | 公司、单位、学校、医院名称 | 替换为“某公司”“A 建筑公司”等；保留行业/规模等与法律要点相关的属性，去掉字号与全称 |
| 证件与账号 | 身份证号、护照号、统一社会信用代码、执业证号、社保号、银行账号、车牌号 | **整段删除**，不留部分位；不以“部分打码”替代 |
| 联系方式 | 手机号、固话、微信号、QQ、邮箱 | 整段删除 |
| 地址与位置 | 住所、门牌号、户籍地、GPS 坐标 | 删除；确需背景时仅保留至“某省某市” |
| 案号与文号 | 法院案号、仲裁案号、处罚决定书文号、委托合同编号 | 删除；确需体现程序时写为“（20XX）某法院民初XX号”式样代称 |
| 日期 | 出生日期、具体事发日期、就诊日期 | 出生日期删除；其他日期保留到“年/月”或改为“X 年前”相对表述 |
| 金额与数字 | 工资、合同金额、赔偿金额、账户余额 | 与法律要点无关时删除；相关时保留区间或比例（如“月薪约 X 千元”“违约金为合同总额的 20%”） |
| 自由文本 | 批注、备注、文件名、文档属性中的作者/路径/用户名 | 清理作者字段与含用户名的路径；案卷号不入文件名 |
| 敏感属性 | 健康、生物识别、宗教信仰、行踪轨迹、未成年子女信息 | 与法律要点无关即删除；如为争点必要（如工伤医疗），仅保留诊断类别等最小必要信息 |
| 载体信息 | 印章、签名、头像、证件照片、截图中的信息栏 | 一律不入库；改为纯文字重写后再沉淀 |

### 3. 脱敏操作流程（五步）

1. **判定**：确认知识“下次还会用”，属可复用规则/思路而非个案事实；判断是否涉及个人信息、敏感个人信息或商业秘密。
2. **重写式脱敏**：不在原卷宗上涂改，而是新建文档，只摘取可复用的规则与结构，用代称重写案情；代称对照表只留案卷工作层或阅后即毁，**不随稿入库**。
3. **正则自检**（入库前在候选目录运行，命中即人工复核）：

```bash
cd "$KB"
grep -REn '1[3-9][0-9]{9}|[1-9][0-9]{5}(19|20)[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[0-9]{3}[0-9Xx]|[0-9A-HJ-NPQRTUWXY]{18}|[A-Za-z0-9._%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|[（(][0-9]{4}[）)][^[:space:]，。]{1,20}号' \
  corpus/markdown/private/
```

4. **人工复核**：逐篇通读，检查正则抓不到的中文姓名、小地名、单位简称，以及“去名但事实组合仍可识别”的情形（特定时间 + 地区 + 岗位 + 案情）；有疑点则改得更抽象或放弃入库。
5. **入库标注与索引重建**：文件首部写 `source_layer: private`、`source_name`、`updated`；运行 `python3 rag/scripts/build_index.py` 增量重建。原则是“宁缺毋滥”。

### 4. 特殊情形与例外

- **公开裁判文书**：虽已公开仍含个人信息；不批量抓取、不整篇入库，只提取裁判规则并另行脱敏改写。
- **法律法规与 wiki 概念条目**：不含特定个人隐私，无需脱敏；条目中提及的公开案例保持原样。
- **文章中的维权、投诉信息**：含具体姓名、电话的，不收录或先脱敏摘录。
- **误入库处置**：发现含敏感信息的文件，立即从 `corpus/markdown/` 删除并重跑 `build_index.py`（被删文件的 chunk 不会保留，无需 `--rebuild`），同步检查 `logs/` 与备份中是否留有副本。

### 5. 当前状态与待补强

- 现状：索引 5,961 个 chunk 全部来自 570 篇公开 wiki 概念条目与 3 篇自拟示例（示例正文已标注“内容自拟，仅用于验证管线”）；`private` 层 0 篇，**不含任何真实当事人个人信息**。
- 不足与计划：尚无自动化 PII 识别/脱敏脚本，脱敏质量依赖执行者；正则能覆盖证件号、手机号、邮箱、案号，但覆盖不了姓名与地址变体。后续拟增加入库前 PII 检测脚本，并配套“姓名—地址—单位—案号—金额—日期”逐项勾选的脱敏检查清单。

---

## 七、检索、问答与日常维护命令（macOS）

```bash
cd "$KB"

# 索引
python3 rag/scripts/build_index.py               # 增量建索引（只嵌入新增/变更 chunk）
python3 rag/scripts/build_index.py --stats       # 查看索引现状
python3 rag/scripts/build_index.py --rebuild     # 全量重建（换 embedding 模型时必须）

# 检索
python3 rag/scripts/search.py "违约金过高"
python3 rag/scripts/search.py "合同解除通知到达" --layer sources
python3 rag/scripts/search.py "加班费举证责任" --layer warnings
python3 rag/scripts/search.py "违约金过高" --top 8 --json

# 问答（检索 + 本地模型；需 Ollama 与生成模型）
python3 rag/scripts/ask.py "违约金过高如何调整"
python3 rag/scripts/ask.py "股东出资加速到期" --layer private
python3 rag/scripts/ask.py "合同解除后果" --sources-only      # 只给检索结果，不调模型
python3 rag/scripts/ask.py "问题" --model legal-27b-q4-v1 --temp 0.2

# 一键更新与健康检查
python3 rag/scripts/update_kb.py                 # 抓取增量 + 建索引
python3 rag/scripts/update_kb.py --full          # 全量重抓 + 建索引
python3 rag/scripts/update_kb.py --check         # 只做健康检查，不抓取

# 法条引用核验
python3 rag/scripts/extract_citations.py         # 抽取全部《法名》第X条
python3 rag/scripts/verify_citations.py --top 45 # 对照权威法规原文核验前 45 部
python3 rag/scripts/verify_citations.py --law 公司法
python3 rag/scripts/check_article.py "民法典" 562
```

### 新增 sources / warnings 条目

```bash
cd "$KB"

# 阶段3 扩展源（A 级）
python3 rag/scripts/add_source.py --layer sources --level A \
  --title "合同解除的实务难点" --source "新则" --domain "合同法" \
  --date "2026-09-15" --verification "已核" \
  --url "https://mp.weixin.qq.com/s/xxxx" --file "$HOME/Downloads/文章.md"

# 阶段4 效力警示源（必须写 authority-note）
python3 rag/scripts/add_source.py --layer warnings \
  --title "劳动争议裁审口径摘录" --source "某高院民一庭" --domain "劳动法" \
  --date "2024-06-01" --verification "部分核" \
  --ref "某高院民一庭法官会议纪要（2024年第3期）" \
  --authority-note "系法官会议纪要，非司法解释，不得直接援引。" \
  --file "$HOME/Downloads/纪要.md"

python3 rag/scripts/build_index.py              # 录入后增量重建
```

---

## 八、定时更新（macOS launchd）

Windows 版用任务计划程序；macOS 版改用系统自带 **launchd**，不依赖任何第三方工具。仓库已提供：

- 入口脚本：`scripts/mac/update-kb.sh`（自动定位仓库根目录；读取仓库外配置的服务地址；未运行则拉起 Ollama → 调 `update_kb.py` 增量抓取并建索引 → 写日志）
- 计划任务模板：`scripts/mac/com.legal.kb.weekly.plist`（每周一 09:00，占位符 `__KB_ROOT__` 在安装时替换为仓库实际路径）

### 安装

```bash
cd "$KB"
mkdir -p ~/Library/LaunchAgents logs

# 将模板中的 __KB_ROOT__ 替换为当前仓库路径后写入用户 LaunchAgents
sed "s|__KB_ROOT__|$KB|g" scripts/mac/com.legal.kb.weekly.plist \
  > ~/Library/LaunchAgents/com.legal.kb.weekly.plist

launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.legal.kb.weekly.plist
launchctl kickstart -k gui/$(id -u)/com.legal.kb.weekly    # 立即试跑一次
```

### 查看 / 停用 / 卸载 / 改时间

```bash
# 查看注册状态与上次退出码
launchctl print gui/$(id -u)/com.legal.kb.weekly | head -40

# 临时停用（卸载）
launchctl bootout gui/$(id -u)/com.legal.kb.weekly

# 重新启用
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.legal.kb.weekly.plist

# 删除
launchctl bootout gui/$(id -u)/com.legal.kb.weekly 2>/dev/null
rm ~/Library/LaunchAgents/com.legal.kb.weekly.plist

# 改时间：编辑 plist 中 StartCalendarInterval 的 Hour / Minute / Weekday 后重新 bootstrap
```

### 日志

| 文件 | 内容 |
| --- | --- |
| `logs/launchd-update.log` | `update-kb.sh` 调度层日志（启动、Ollama 拉起、`update_kb.py` 退出码） |
| `logs/kb-update.log` | `update_kb.py` 管线细节日志（抓取、建索引） |
| `logs/launchd.out.log` / `logs/launchd.err.log` | launchd 捕获的标准输出 / 错误 |
| `logs/ollama-serve.log` | 脚本后台拉起 `ollama serve` 时的输出 |

退出码约定：`0` 成功；`1` 抓取或建索引失败；`2` 环境异常（Ollama 未启动 / 索引缺失）。

> **macOS 注意**：launchd 在 Mac 睡眠或关机期间**不会补跑**错过的计划任务。每周一 09:00 若机器未唤醒，请在开机后手动执行一次 `bash $KB/scripts/mac/update-kb.sh`；若希望定时补跑，可把 plist 改为每天触发（`StartCalendarInterval` 数组）或按需自行调整。仍需满足联网条件；建议临时更新用 `--full` 仅在全量重抓时使用。

---

## 九、关键设计取舍

1. **纯标准库实现**，不装任何第三方包。定时任务要跑几年，依赖越少越不会烂。
2. **chunks 与 vectors 分离存储**。换 embedding 模型时只重算向量，不必重新切分、不必重新抓取。
3. **增量靠双校验**：sitemap 的 `lastmod` 变化，或正文 sha256 变化，任一变化才重抓。
4. **切分按 H2 主节**，不按每个小标题切。法律条文脱离主节会被误读——碎片化切分是法律 RAG 最常见的失败原因。
5. **embedding 模型锁定 `legal-embed-v1`**。换它必须 `build_index.py --rebuild` 全量重建；`search.py` 与 `ask.py` 里的 `EMBED_MODEL` 必须与建库时一致，否则查询向量与索引向量空间不匹配（不会报错，但结果会完全失准）。
6. **检索为混合召回**：向量相似度 + 中文 n-gram 关键词加权（`KEYWORD_WEIGHT = 0.18`），弥补纯向量对法条序号、姓名等精确匹配不敏感的短板。

---

## 十、合规边界（务必遵守）

镜像内容仅供**个人办案参考与检索学习**。不得：

- 对外分发、转售、或作为产品/服务提供
- 用于训练其他模型
- 去除出处标注后二次发布

`crawl_wiki.py` 已内置礼貌抓取（串行 + 0.35 秒间隔 + 失败退避），站方 `robots.txt` 为 `Allow: /`。**内容仅供个人研究检索；转存或再分发前，请先确认原站授权。**

`private` 层为个人材料，归个人所有；`sources` / `warnings` 仅收公开来源并保留出处。涉密、未脱敏的客户材料禁止进入本仓库与任何云端。

---

## 十一、法条引用审计摘要

- `extract_citations.py` 从 570 篇镜像文章抽取 **6,439 处**《法名》第X条引用，涉及 **333 部**法律。
- 对引用量前 45 部（5,220 处、占 81%）对照权威法规原文核验：成功定位法律 44/45（未定位 1 部因书名号变体 `〈〉` 与 `《》` 混用，属解析问题）；条号存在 **5,217 处**，命中率 **99.9%**；查出 **3 处真实错误**：
  - 《公司法》第 332 条不存在（出现 2 次，实为简易注销相关条文，属条号错误）
  - 《劳动合同法》第 113 条系法名张冠李戴（应为《企业破产法》第 113 条）
- 结论：条号整体可靠，但**只校验条号存在性，不校验条文内容与主张是否一致**；正式意见前仍须按工作区法条核验链回查权威法规数据库。详见 `docs/citation-audit.md`。

---

## 十二、状态与维护备忘

| 项 | 状态（2026-12-19） |
| --- | --- |
| 语料文件 | 573 篇：wiki 570 / sources 2 / warnings 1 / private 0 |
| 索引 | 5,961 chunk × 1024 维，`legal-embed-v1`，构建于 2026-12-01 20:17 |
| 语料字数 | 约 269 万字（wiki 层） |
| 最近更新 | 定时任务每周一 09:00；手动 `update-kb.sh` 随时触发 |
| 已知不足 | 脱敏无自动脚本；引用核验仅到条号级；前 45 部之外的约 1,200 处引用尚未核验 |

### 从 Windows 版迁移的差异

| 项 | Windows（原部署） | macOS（本仓库） |
| --- | --- | --- |
| 根目录 | 任意本地目录 | 任意本地目录（`$KB`） |
| Python | `python` | `python3` |
| 路径分隔 | `\` | `/` |
| 定时任务 | Windows 任务计划程序 `LegalKB-WeeklyUpdate`（`run-kb-update.cmd` / `.ps1`） | launchd `com.legal.kb.weekly`（`scripts/mac/update-kb.sh` + `com.legal.kb.weekly.plist`） |
| 脚本 | 纯标准库 Python，**无需修改，直接跨平台运行** | 同左 |
| 脱敏自检 | PowerShell `Select-String` | `grep -REn`（见第六节） |
| 模型别名 | `legal-embed-v1` / `legal-27b-q4-v1` | 用 `ollama cp` 在 Mac 上重新建立同名别名 |
