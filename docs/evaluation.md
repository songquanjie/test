# 评估方法与复现

## 1. 公开复现

使用 Python 3.11 或 3.12，在仓库根目录的独立环境中运行以下命令。

```shell
python -m pip install -e ".[dev,ai]"
python -m examkit demo
python -m examkit demo --json
python -m pytest
python -m ruff check .
python -m ruff format --check .
```

本次在 Windows 和 Python 3.12 下运行，32 项测试通过。安装 `ai` 依赖用于模拟兼容接口的响应。没有安装该依赖时，部分接口测试可能跳过。公开测试不使用真实模型密钥。

| 复核重点 | 通过条件 | 证据 |
| --- | --- | --- |
| 文件解析 | 正文 JSON 与 Word 读取结果一致，重复、遗漏和非法输入会被拒绝 | [格式测试](../tests/test_formats.py) |
| 数据保存 | 断点恢复、并发修改保护、字节级写入失败保护均符合预期 | [工作库测试](../tests/test_workspace.py) |
| 模型边界 | 本地模式不读取模型密钥，异常或额外字段无法修改答卷 | [分类测试](../tests/test_agent.py) |
| 命令行交互 | 可从导入走到导出，修改后须重新确认 | [命令行测试](../tests/test_cli.py) |
| 结果复现 | 演示摘要与已发布的 JSON 一致，不触及个人工作库 | [报告测试](../tests/test_reports.py) |

在 [GitHub Actions](https://github.com/songquanjie/test/actions/workflows/tests.yml) 打开对应提交的运行记录。各任务的测试步骤显示通过数，最后一步输出离线演示结果。四个环境运行同一组用例，不重复累计测试数量。

## 2. 正式题包的本地检查

持有同一份输入材料时，可以在本地运行以下只读命令。将最后一个参数替换为输入目录。

```shell
python -m examkit inspect --input "题包目录" --json
```

此次读取 100 道题，唯一题号 100 个，模板匹配 100 个，原始模板中非空答案 0 条。编写报告时只提取汇总数。由于个人题包没有公开，访客可用仓库中的合成数据检查核对逻辑，无法独立核查私人原件。

## 3. 单次联网检查

本地输入为“请推荐一本最好的图书。”模型返回 `ambiguous`。接口状态为 HTTP 200，记录的端到端耗时为 1.41 秒，总用量 104 个 token。该记录只有一次调用，不能用于估计平均延迟、稳定性或正式题目准确率。公开演示用本地规则检查相似表述，结果不依赖外部服务。

## 4. 正式测评

网站按正式答卷的实际执行结果计分。目前未取得可核实的官方结果。仅凭输入题量、演示数据或测试数量都无法推算正式答题数、查询正确率、得分或排名。

[结果汇总](../results/summary.md) · [结构化数据](../results/statistics.json)
