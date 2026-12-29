# BSA 模块地图

从一个具体任务看模块边界。用户要核对一个房间的送风量，即使总风量正确，
两个风口也可能一多一少。这个判断只需要风口编号、设计风量、观测值和容差。
模型是否重开、编号是否匹配、观测是否可信，由读回和复核流程另外检查。

## 一次送风复核经过哪些模块

```text
Codex
  └─ building-services-design → mep-delivery-check
       ├─ MCP  bsa_review_air_design → model_cases → 独立 worker
       └─ CLI  bsa coordination review-air-design
              ↓
        air_design_review
          ├─ read_case          核验原始 RVT、链接模型和重开记录
          ├─ PhysicalNetwork    追踪物理连接
          └─ air_checks         逐口、房间总量、共用送风出口核对
```

[air_checks](../../src/bsa/_air/air_checks.py) 只依赖 Python 标准库。下面的合成例子
可以在没有建模软件的环境中执行。所有风量和容差的单位均为 L/s。

```python
from bsa.air_checks import duty_findings, status

rows = duty_findings(
    expected={"A": 40, "B": 60},
    measured={"A": 60, "B": 40},
    supply_flow=100,
    tolerance=0.5,
)
assert [row["status"] for row in rows] == ["fail", "fail", "pass", "pass"]
assert status(rows) == "fail"
```

不同软件通过[模型交换接口](../bim/MODEL_EXCHANGE.md)提供构件、端口和空间读数。
`model_adapters` 负责软件格式，`readback` 负责单位、连接和几何比较，
`observed_air` 用独立的设计表复核风量，`model_exchange` 负责写出、重开和复查。
缺失读数仍为 `pending`。转换保真度和工程判断分开记录。
在 [ADAPTERS](../../src/bsa/_bim/model_adapters/__init__.py) 中声明每种格式能读、
能写的内容和依赖。命令行、MCP 和格式清单都使用这个注册表。
[`bsa convert`](../bim/MODEL_EXCHANGE.md#file-converter) 对一个输入只读一次，
每种输出单独保存、重开和核对。单文件复核与多格式转换共享 `exchange_session`。
Revit 通过留存的原生检查记录接入。IFC、Blender、Rhino 3DM、DXF 和 JSON
可以交换支持的机电记录。gbXML 与 MOOSAS 共享房间轮廓、竖井、标高和风口
定位复核。分段天花保留实测体积和分段标高，不把最高点当作统一层高。
每种软件只管理自身文件的读取、写出和格式约束。见
[Codex 模型交换操作页](../../.agents/skills/mep-ifc-authoring/references/model-exchange.md)
和[独立安装选项](../workflow/INSTALL.md#file-conversion-and-coordination-plans)。

[建筑底图](../bim/MODEL_EXCHANGE.md#architectural-reference)通过 `floor-context.json`
独立传递。换软件后先匹配房间标识、编号、边界、竖井和楼面，随后在同一坐标系内
复核风口与天花。软件接口只提供读数。[空间检查](../../src/bsa/_bim/readback/floor_review.py)
和[图纸符号](../../src/bsa/_cad/model_plan/architecture.py)分别处理计算与表达。

生成[单层送风协调图](../bim/MODEL_EXCHANGE.md#coordination-plan)时，`plan_review`
读取同一份模型和复核结果，`model_plan` 负责图元、标注避让和图上简表。
图纸上的设计值关联独立设计表，模型读数保留构件编号。
通用[图框模块](../../src/bsa/_cad/sheet_templates/)管理纸张、标题栏、修订栏、
表格、视口、PDF 绘制和文字核查。更换图框不需要改模型读取、气流计算或 CAD 软件接口。

[风管入口](../../src/bsa/_air/inlet_sections.py)和[房间几何](../../src/bsa/_bim/readback/room_metrics.py)
直接读取中立模型。入口风速采用已定位的端口风量和截面积，房间的模型面积和边界实算面积分列。
[明细表](../../src/bsa/_cad/model_schedules/)只处理定位、索引、分页、表格和 CSV 输出。
[图册校验](../../src/bsa/_workflow/plan_files.py)负责回读每张 DXF、PDF 及合并图册。
[风管详图](../../src/bsa/_cad/model_details/)按确认的双向端口关系分组，保留工程坐标。
详图与总图共用风管图元、标注避让和打印校验，局部分幅不改变风量检查。

## 开发时去哪里改

| 需求 | 入口与职责 |
| --- | --- |
| 让 Codex 选择工作方法 | [总设计 Skill](../../.agents/skills/building-services-design/SKILL.md) 负责选任务。详细步骤放在同目录的 `references/`，按需读取 |
| 给已有工程操作增加 MCP 接口 | 在 [mcp_tools](../../src/bsa/_platform/mcp_tools/) 对应任务组加类型、参数绑定和固定操作名。新增组才需要改[注册表](../../src/bsa/_platform/mcp_tools/__init__.py) |
| 处理宿主路径、并发与进程隔离 | [Session](../../src/bsa/_platform/mcp_tools/session.py) 持有每个服务器的工作区、运行时和锁。[worker](../../src/bsa/_platform/mcp_worker.py) 只解析允许的操作 |
| 修改项目命令 | [project_cli](../../src/bsa/_platform/project_cli.py) 负责 7 个项目和工作流命令。公共临时区、错误处理和程序入口保留在 [cli](../../src/bsa/_platform/cli.py) |
| 改变专业计算 | 放入对应专业模块，增加独立测试。原生对象、模型标识及来源校验留在适配器和工作流 |

## 一份计划怎样运行

公共入口是 [bsa.workflow](../../src/bsa/_workflow/workflow.py)。以 IFC 端口偏差复核
`ifc_port_gap_review` 为例，模型来自哪个软件，与这次复核需要什么证据可以分开考虑。

| 步骤 | 从哪读代码 | 负责什么 |
| --- | --- | --- |
| 读取 | [workflow_sources](../../src/bsa/_workflow/workflow_sources.py) | 读取简报和附件，核对来源哈希，限制相对路径 |
| 验证 | [diagnostics](../../src/bsa/_workflow/workflow_validation/diagnostics.py) | 明确源 IFC、基准、对齐方式和容差。只允许依赖已经声明的前置任务 |
| 执行 | [ifc_checks](../../src/bsa/_workflow/workflow_execution/ifc_checks.py) | 用调用方提供的运行环境执行任务，保存结果和可选 BCF |
| 复核 | [diagnostics](../../src/bsa/_workflow/workflow_verification/diagnostics.py) | 根据原始输入重新计算，对照状态、文件和 BCF 记录 |
| 交付 | [delivery](../../src/bsa/_workflow/delivery.py) | 保留待审事项，区分工具运行、证据完整性和工程验收 |

[验证注册表](../../src/bsa/_workflow/workflow_validation/registry.py) 允许多条规则按顺序检查同一种任务。
[执行注册表](../../src/bsa/_workflow/workflow_execution/registry.py) 给每种任务分派一个处理函数。
[复核入口](../../src/bsa/_workflow/workflow_verification/__init__.py) 先检查共同的来源和文件身份，
再根据任务需要读回专业证据。人工任务没有自动执行器，仍要检查前置条件并保留待审状态。

### 接入另一种建模软件

1. **先看交换数据是否足够。** 如果能导出满足现有检查的 IFC，可以先复用 IFC 路径。
   如需原生对象或写回能力，在 `adapters/` 下按软件隔离宿主代码，保留原始对象标识、
   坐标、单位和模型版本。缺少的字段要明确报告。
2. **复用相同的工程判断。** 对照 [contracts/modules](../../contracts/modules/)。
   已有能力换实现时在 [providers](../../src/bsa/providers/__init__.py) 注册，
   参考现有的 [MOOSAS IFC 空间识别](../../src/bsa/providers/moosas_ifc_recognition.py)。
   运行时由宿主传入。项目文档不能指定导入路径或启动命令。
3. **只为新增任务扩展工作流。** 在相应专业文件中增加验证规则、执行函数和必要的复核函数，
   再接入命令、MCP 和 Skill。以同一组源数据比较两种实现，另测缺字段、错误单位、
   上游变更和原生文件重开。仅交换文件通过时，只记录该层的验证结果。

[工作流边界测试](../../tests/test_workflow_boundaries.py) 核对三份注册表和方法来源。
[CLI 依赖测试](../../tests/test_cli_dependencies.py) 在没有可选软件包的进程里导入工程模块，
同时检查产品代码对命令行入口的依赖。

## 工作流与专业 Skill 拆分

以 `8faa90c4` 为基线，保留原有函数签名和 132 种任务。验证和执行按专业分组，
每组可以单独测试。来源绑定、依赖顺序、失败传播和复核仍由工作流统一处理。

| 检查 | 拆分前 | 拆分后 |
| --- | ---: | --- |
| `workflow.py` | 2,837 行 | 公共入口，验证、执行和复核各自独立 |
| 从主 CLI 导入 `digest` 的产品模块 | 269 | 0，统一使用 [source_refs.file_hash](../../src/bsa/_workflow/source_refs.py) |
| 电气项目执行 | CLI 内部 | [electrical_project](../../src/bsa/_power/electrical_project.py)，保留原命令和导入名 |
| [IFC 建模](../../.agents/skills/mep-ifc-authoring/SKILL.md) | 388 行 | 55 行入口和 12 个主题页 |
| [网络分析](../../.agents/skills/mep-network-analysis/SKILL.md) | 442 行 | 55 行入口和 12 个主题页 |

91 份示例计划的验证结果与输入文件集合逐份一致。每种任务还比较了精简输入、
缺失的前置门槛和缺失的依赖三种情况，共 396 组，返回结果或首个异常类型和消息均一致。
这些对照只覆盖计划验证。历史运行中记录的方法哈希仍对应原版代码。如需复核，请保留原件，
在匹配的提交复核，或在独立目录重新运行。[源码清单](../../src/bsa/_workflow/workflow_methods.py)
把原有的工作流方法校验扩展到了拆开的实现文件。

## 此前的 MCP、CLI 和设计 Skill 拆分记录

以下仅记录从 `c5ff7922` 到 `8faa90c4` 的结果。函数行数按 Python 语法树的起止行统计，Skill 按源文件行数统计。

| 检查 | 基线 | `8faa90c4` |
| --- | ---: | ---: |
| MCP 的 `create_server` | 870 行 | 54 行，19 个工具组和 1 个资源组 |
| CLI 的 `_main` | 508 行 | 424 行 |
| 总设计 Skill | 529 行 | 71 行，另有 9 个任务参考页 |
| 从 CLI 导入 `digest` 的 Python 文件 | 271 | 269 |

使用同一版 MCP SDK 比对了全部 124 个工具、5 个固定资源、3 个资源模板及工具和资源到
119 个后台操作的映射。包含顺序、说明、输入输出结构和注解的规范化 JSON 完全一致。
这项对照检查接口，实际执行另由相关测试覆盖。[Setup 审计](../../scripts/check_mcp_contract.py)
检查重复注册、资源 URI、宿主参数越界、未知字段及后台操作覆盖，并记录声明所属模块。
风量核对和原实现的 4,608 组差分比较全部一致。

本次针对 29 个测试文件运行了 178 项测试和 652 个子测试，全部通过。
覆盖真实 stdio 调用、项目交接、变更重算、Skill 安装、资料读取、CadQuery
构件复核和风量核对。没有运行全仓测试或原生 Revit、AutoCAD 出图验收。

## 模型交换接入后

上面的行数和工具数量记录的是工作流拆分时的对照结果。
加入模型交换后，独立解压安装复核读取到 11 个 Skills、39 个主题页和
132 个 MCP 工具。安装示例通过 6 种本地文件格式的重开复查。
另用已安装的 Blender 完成第 7 种输出复查。原生宿主验收仍单独记录。

## 后续边界

- [Revit 适配器](../../src/bsa/_bim/model_adapters/revit.py) 已将两类保存记录投影到同一模型。
  宿主特有的机房验收、风压计算和设计修改仍保留原生证据流程。
- [机房报告](../../src/bsa/plant/routed_report.py) 的章节生成仍集中在一起。
  后续拆分时需比较图表、计算结果和最终页面。
