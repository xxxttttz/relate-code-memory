# NOTES — relate-code-memory build log

## 2026-12-07 晚（第一步：骨架 + Relate 跑通 + 导入一个小仓库）

### 做了什么
- 新项目 `relate-code-memory`，Python 3.12，venv 在 `.venv/`。
- `pip install relate-db`（清华 tuna 镜像，约 15 秒）→ relate-db **1.5.0**。
- `examples/hello_relate.py`：内存库 `:memory:`，建两个 Function 节点 + 一条 CALLS 边，Cypher 查询成功。
- 导入器第一版（`relate_code_memory/importer.py` + `store.py` + CLI `import_repo.py`）：
  - 只用 stdlib `ast` 解析，不执行目标仓库代码。
  - 节点：File / Function / Module；边：DEFINES / CALLS / IMPORTS。
  - CALLS 只连仓库内部定义的函数（按裸名、`module.func`、后缀匹配解析）；调外部模块的调用目前不建边（v1 限制，见下）。
  - 持久化：Relate 目录库 `./graph`（WAL + Parquet 快照），重跑导入会先 `DETACH DELETE` 清空再重建。
- 例子仓库：`../rag-naive-task`（手撕 Naive RAG 脚手架，3 个 .py 文件）。
- README（含一键跑通步骤）与 .gitignore（`.venv/`、`graph/`、`__pycache__/`、`.env`）已写；没有提交任何 API key；没有推送 GitHub。

### 验证结果（实际输出，2026-12-07 晚，删 `graph/` 后干净重跑）
- hello-world：
  ```
  create+return: [{'a.name': 'load_corpus', 'b.name': 'chunk'}]
  match: [{'f.name': 'load_corpus', 'g.name': 'chunk'}]
  node count: [{'count(n)': 2}]
  ```
- 导入 rag-naive-task：
  ```
  counts: {'files': 3, 'functions': 32, 'modules': 7, 'calls': 29, 'imports': 10}
  stats: {'files': 3, 'functions': 32, 'modules': 7, 'defines': 32, 'calls': 29, 'imports': 10}
  ```
- 邻域查询（双向都通）：
  ```
  neighbourhood of fake_embed.embed:
    self: {'name': 'embed', 'file': 'fake_embed.py', 'line': 34}
    calls: ['fake_embed._seed', 'fake_embed._center']
    called_by: []
  neighbourhood of rag.answer:
    self: {'name': 'answer', 'file': 'rag.py', 'line': 99}
    calls: []
    called_by: ['test_rag.test_answer_end_to_end', 'test_rag.test_answer_says_dont_know_when_no_evidence']
  ```
- 持久化已验证：关掉进程后重新 `relate.connect('graph')`，stats 数字不变。

### 遇到的问题
- `rag.answer`、`rag.retrieve` 等函数 `calls: []`——不是解析 bug：rag.py 里这些函数全是 `TODO` + `raise NotImplementedError` 的占位 stub，函数体里本来就没有调用。测试文件里的 fixture（`test_rag.docs` → `rag.load_corpus` 等）调用边都正常建出来了。
- `store.py` 里 `db.commit()` 加了 `hasattr` 保护：relate-db 1.5.0 的连接对象没有 commit 方法也能持久化（目录库写 WAL 即落盘），重开验证过。
- `importer.py` 里类方法 `visit_AsyncFunctionDef = visit_FunctionDef` 的赋值写法在类体内引用同名方法——实测工作正常（async 函数被正常解析），但写法较隐晦，后续可改成显式方法。
- 本机 pip 默认源慢，按本机惯例走了 tuna 镜像；系统 Python 受 PEP 668 保护，包只装在 venv 里。

### 已知限制（v1）
- 只解析 Python；import 边只记顶层模块名；跨文件 `module.func` 调用靠后缀匹配，同名函数可能多连（小仓库可接受）。
- 没有向量/全文混合检索（Relate 自带，12-08 做）；没有会话写回（12-09 做）；没有 MCP/HTTP 服务端入口。
- 图存在目录库 `./graph`，不是单个 `.rl` 文件——Relate Python 客户端接目录库没问题，单文件打包后续再看。
- 没有运行 HW1/HW2 仓库里的任何代码（按要求）。

## 2026-12-08（第二步：混合检索 + 接 Agent 查图）✅ GO

### 做了什么
- 新模块 `relate_code_memory/embeddings.py`：确定性哈希 token 向量（64 维、SHA-256 分桶、L2 归一化，纯 stdlib、零模型零联网）。这是占位向量——和例子仓库里的 `fake_embed` 一个性质：能抓住共享 token（`answer` ~ `test_answer_…`），不是真语义；`retrieval.py` 接受任意 `embed(text)` 可调用对象，换真实模型只改一处。
- 导入器：`FunctionInfo` 加 `doc`（docstring 首行）；`store.build_graph` 给每个 Function 写 `text`（qualified 名 + 文件 + docstring）和 `embedding` 向量属性，建完自动建两个索引：`function_embedding`（向量，cosine，64 维）+ `function_text`（全文 BM25）。
- 新模块 `relate_code_memory/retrieval.py`：`search_vector` / `search_text` / `hybrid_search`（RRF 融合，k=60，按 Relate 官方 hybrid 指南的 `CALL () { UNION ALL }` 写法）+ `agent_context(query, k, depth)`（混合检索命中后逐个展开调用邻域）+ `render_context`（可直接贴进 agent prompt 的纯文本）。
- 新 CLI `query_repo.py "…" [--k 5] [--depth 1|2]`；`tests/test_retrieval.py`（stdlib unittest，6 个测试，临时目录库、不碰 `./graph`）。
- 踩到的坑：Relate 一个库只允许一个写进程——`build_graph` 里连接没关就再开 `ensure_indexes` 会报 `storage locked`。修法：`store._db` 上下文管理器，所有连接用完即 `close()`（`store.py` 与 `retrieval.py` 全面改用）。

### 验证结果（实际输出，2026-12-08 上午）
- 6 个测试全绿：`Ran 6 tests ... OK`（图计数不变 3 文件/32 函数/29 调用边；`answer` 与 `embed` 混合检索命中；`rag.answer` 的 agent 上下文含两个调用它的测试）。
- 干净重建 `./graph`：counts 与 12-07 一致；`SHOW INDEXES` 两索引 ONLINE。
- `query_repo.py "answer a question"`：首位 `rag.answer`（vector_rank=2, fulltext_rank=1, rrf=0.0325），附带 `called_by` 两个测试。
- `query_repo.py "embed text into vector"`：首位 `fake_embed.embed`（双榜第 1，rrf=0.0328），附带 `calls: _seed, _center`。
- `query_repo.py "load corpus documents"`：首位 `rag.load_corpus`（向量第 1，全文前 3 未进——融合的意义正在这里：向量补上了全文漏掉的）。

### go/no-go 结论：GO
混合检索已接通，索引、融合、邻域展开三件套都实测可用，继续按排期走。下一步 12-09：会话写回（Task → 改了哪些函数 → 结果）+ demo 脚本。

### 已知限制（v2 新增）
- 向量是哈希占位，不是真实 embedding 模型；换模型是 `retrieval.agent_context(embed=…)` 一个参数的事，提交前如要上真模型再接。
- 全文索引无词干提取（Relate 行为）：`replay` 搜不到 `replays`，可用通配符 `test*` 或模糊 `replay~` 补。
- `neighbourhood(depth=2)` 上限 2，避免大仓库邻域爆炸。

### 下一步（按排期）
- 12-08：混合检索 + 接 Agent 查图（Relate 向量+全文；给查询包一个“相关函数邻域”接口）。✅ 已完成，见上，结论 GO。
- 12-09：会话写回（Task → 改了哪些函数 → 结果）+ demo 脚本。✅ 已于 12-08 下午提前完成，见下。
- 12-10：README 打磨 + 2 分钟演示视频。
- 12-11：提交（留 12-12 上午 10 点前缓冲）。
- go/no-go：12-08 晚混合检索已接通，结论 GO，继续做（见上）。

## 2026-12-08 下午（第三步：会话写回 + demo 脚本）✅ 提前一天完成

### 做了什么
- 新模块 `relate_code_memory/sessions.py`：`Task` 节点（title/outcome/text/embedding）+ `:TOUCHED` 边（Task → 改过的 Function）；`record_task` 写回、`similar_tasks` 用同一套 RRF 混合检索（Task 节点上的 `task_embedding` 向量索引 + `task_text` 全文索引）找相似旧任务并带回它 touch 过的函数；`render_similar` 输出可直接贴进 prompt 的纯文本。
- 新 CLI `sessions.py`：`record "标题" --touched a,b --outcome "…"` / `similar "查询" [--k 3]`；不存在的函数名只报跳过、不让整条写回失败。
- 新测试 `tests/test_sessions.py`（5 个）：写回建边、未知函数上报、空库 recall 为空、相似任务按相关度排序并带回 touched 列表。
- `demo.sh`：一键跑通完整闭环 import → 查询 → recall（空）→ 写回 → recall（记得）→ 第二个任务；README 补了 Remember 一节与 demo 用法。

### 验证结果（实际输出，2026-12-08 下午）
- 全部 11 个测试全绿（原 6 个 + 新 5 个）：`Ran 11 tests ... OK`。
- `./demo.sh` 全程跑通：`similar "answer a question"` 写回前是 `No past tasks similar to: answer a question`，写回 `implement rag.answer`（touched rag.answer + test_rag.test_answer_end_to_end，outcome "6 tests pass"）后再查，首位就是它（rrf=0.0328，touched 齐全）；第二个任务 `embed text into vector` 写回后按主题分开召回。
- 查询效果实测（今早问过要不要先看一眼）：`query_repo.py "answer a question"` 首位 `rag.answer`（rag.py:99，vector_rank=2, fulltext_rank=1, rrf=0.0325），附带两个调用它的测试；`"embed text into vector"` 首位 `fake_embed.embed`。

### 已知限制（v3 新增）
- 重跑 `import_repo.py` 会清空整个图（含已记录的 Task）——先导入、后写回；README 与 sessions.py docstring 已注明。
- Task 标题不唯一，每次 `record` 新建一个 Task 节点；同名任务查回时按标题匹配 touched 边，去重后续再看。

### 干净克隆修复（2026-12-08 晚）
- 发现：demo/测试/README 原指向仓外的 `../rag-naive-task`，干净克隆后静默导入 0 文件、demo 仍 exit 0，评委照 README 跑不通。
- 修复：新写 `examples/sample_repo/`（3 文件，专为 demo 写的输入数据）随仓附带；demo、测试、README、SUBMISSION 全部改指它，数字更新为 3 文件 / 11 函数 / 8 调用边，`rag.answer` 现有出边（retrieve_chunks、format_answer）；importer 对不存在路径直接报错。
- 验证：干净副本里 `./demo.sh` 六步全通、11 测试全绿（见提交清单）。
