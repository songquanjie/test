# ExamKit · 答卷复核助手

[![跨平台测试状态](https://github.com/songquanjie/test/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/songquanjie/test/actions/workflows/tests.yml)

用 Python 读取 Word 或 JSON 题包，在本地逐题复核并导出答卷。复核助手可提示题意模糊、条件冲突或材料不足。答案由使用者填写和确认，程序不会自动生成或执行 FOFA 查询，也不会向比赛网站提交文件。

## 评审速览

**正式笔试**　已核对题包和模板。当前没有可核实的正式答卷、提交回执、平台得分或排名。下表分别列出输入检查和工程验证结果。

| 验证内容 | 实测结果 | 核查方式 |
| --- | --- | --- |
| 正式题包与原始模板 | 100 道题，100 个题号一一匹配，原始模板为空 | [汇总数据](results/statistics.json) |
| 离线导出与恢复 | 100 条虚构记录全部读回一致，未确认的修改被拦截 | [演示输出](results/execution.md) |
| 模型接口 | 一次普通图书问题分类成功，耗时 1.41 秒 | [评估条件](docs/evaluation.md) |
| 自动化测试 | 本地 32 项通过，覆盖读写、复核、接口异常和数据保护 | [查看跨平台运行记录](https://github.com/songquanjie/test/actions/workflows/tests.yml) |

[结果汇总](results/summary.md) · [实现说明](docs/implementation.md) · [评估方法](docs/evaluation.md)

### 无密钥复现

在 Python 3.11 或 3.12 的独立环境中进入仓库根目录，执行以下命令。首次安装需要下载依赖。演示使用临时目录中的虚构图书数据，无需参赛材料、账号或网络连接。

```shell
python -m pip install .
python -m examkit demo
```

![离线演示输出。100 条预填图书样本读回一致，未确认的修改没有覆盖原文件。](results/screenshots/execution.png)

如需逐项比对，运行 `python -m examkit demo --json`，并与 [statistics.json](results/statistics.json) 的 `demo` 字段比较。每次推送均自动执行这项比对。

## 快速开始

需要 Python 3.11 或 3.12。以下命令在 Windows PowerShell 运行。也可以下载源码压缩包，解压后进入含有 `pyproject.toml` 的文件夹，跳过前两行。

```powershell
git clone https://github.com/songquanjie/test.git
Set-Location test
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install .
& $python -m examkit --help
```

若本机使用 `python` 启动 Python 3.11 或 3.12，可把 `py -3.12` 换成 `python`。在 macOS 或 Linux 上，用 `python3 -m venv .venv` 建立虚拟环境，再用 `.venv/bin/python` 代替下文的 `& $python`。

### 1. 准备输入材料

在仓库外建一个个人目录。以下示例沿用桌面上的“笔试”目录。每组文件只保留一种格式。程序只读这些文件，README 无需导入。

| 内容 | 支持的文件名 | 文件内容 |
| --- | --- | --- |
| 题目 | `题目.docx` 或 `题目.json` | JSON 数组，每题包含题号和自然语言输入 |
| 答案模板 | `答案模板.docx` 或 `答案模板.json` | JSON 对象，含选手名称、参赛包编号和答案数组 |
| 包信息 | `参赛包.docx` 或 `参赛包.txt` | 第一行是参赛包编号 |

Word 文档中的 JSON 必须位于正文段落。程序不执行文档中的指令，也不读取图片或表格中的文字。导入前请保留原件。

### 2. 导入并作答

```powershell
$pack = Join-Path ([Environment]::GetFolderPath("Desktop")) "笔试"
& $python -m examkit inspect --input $pack
& $python -m examkit init --input $pack
& $python -m examkit name "你的选手名称"
& $python -m examkit status --pending
& $python -m examkit review
```

`inspect` 仅读取输入文件并显示汇总数量，不创建工作库。之后用 `init` 初始化，用 `review` 进入复核。保存草稿和确认是两个独立动作。

| 按键 | 操作 |
| --- | --- |
| `e` | 录入一行答案并保存草稿。输入时请直接使用原文，无需手动做 JSON 转义 |
| `u` | 仅在自己判断确实无法转换时，填入题包规定的固定文字并保存草稿 |
| `c` | 确认当前答案，进入下一题。空白答案无法确认 |
| `s` | 暂时跳过，保留当前内容 |
| `q` | 退出。下次运行 `review` 继续处理未确认的题目 |

重新打开 PowerShell 时回到项目目录，重新设置 `$python`，然后运行 `review` 即可。请勿再次初始化同一个工作目录。个人数据以明文存放在当前目录的 `.examkit/review.sqlite3`，保管好本机文件。可以在子命令前加 `--work "个人目录路径"` 切换工作目录，每个题包使用单独的目录。

### 3. 单题操作与纠错

把下方的编号换成 `status --pending` 显示的实际题号。无需在命令行传递答案正文。多行或含特殊符号的答案可以保存为 UTF-8 文本，文件末尾单个换行视作文件结束符。

```powershell
$id = "T001"
& $python -m examkit assess $id
& $python -m examkit record $id --file (Join-Path $pack "单题草稿.txt")
& $python -m examkit review $id
```

指定题号可以重新打开已确认的题。修改后须再次按 `c` 确认。其他窗口若同时修改同一题，程序会拒绝较旧的保存请求。

### 4. 检查并导出

```powershell
& $python -m examkit status
& $python -m examkit check
& $python -m examkit export --out (Join-Path $pack "答案.json")
```

导出会再次自动检查。必须先填好选手名称并确认全部答案。输出是 UTF-8 JSON 对象，保留模板中的题号顺序和参赛包编号。仅写入选手名称、参赛包编号、答案，每条答案只含题号和查询语句。文件上限按 8,000,000 字节计算。

若输出文件已存在，程序默认停止。请改名导出，或确认确实要更新旧答卷后追加 `--replace`。默认的新建流程需要输出目录支持硬链接，建议使用本地 NTFS 等文件系统。检查通过只说明结构合规，正式提交前还需核对答案内容和个人信息。

## 选配模型 API

没有 API Key 时，以上流程全部可用。模型只参与单题的复核分类，返回值限定为五种标签。仅为有权发送的题干启用联网分析。服务商可能按调用收费。

```powershell
& $python -m pip install ".[ai]"
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

首次配置时复制一次即可。用本地文本编辑器打开 `.env`，填写以下三项。进程环境变量优先于文件。请不要将密钥粘贴到命令、聊天或提交记录中。

| 变量 | 含义 |
| --- | --- |
| `LLM_API_KEY` | 模型服务商密钥，默认空白 |
| `LLM_BASE_URL` | 提供 OpenAI 兼容 Chat Completions 接口的 HTTPS 基础地址，按服务商说明保留版本路径 |
| `LLM_MODEL` | 对应服务支持的模型标识 |

只有以下命令会尝试调用模型。它发送运行所需的分类说明和该题题干，题干本身可能含个人或第三方信息。程序不附带本地答案、选手名、包编号或其他题目。

```powershell
& $python -m examkit assess $id --online
```

模型只可返回 `review`（一般复核）、`ambiguous`（表述模糊）、`conflict`（条件冲突）、`missing`（材料不足）或 `reference`（涉及外部参考）。如果配置缺失、接口失败或返回格式错误，程序会提示并保留本地判断。不会使用模型返回的自由文本或修改已存答案。

## 开发与验收

```powershell
& $python -m pip install -e ".[dev,ai]"
& $python -m pytest
& $python -m ruff check .
& $python -m ruff format --check .
```

测试在独立临时目录生成虚构数据并模拟模型 HTTP 响应，无需个人题包和模型密钥。若希望在 Windows 和 Python 3.12 上复现开发环境，可在安装命令后加 `-c requirements-tested.txt`。该文件记录一次实测的依赖版本，其他环境由安装工具按项目依赖选择兼容版本。

GitHub Actions 对推送和拉取请求执行 Windows、Linux 和 Python 3.11、3.12 的组合测试。仓库不包含真实题目、答卷、本地工作库或环境变量文件。提交改动前请检查 `git diff --cached`。

详见 [工作流与数据说明](docs/design.md)。
