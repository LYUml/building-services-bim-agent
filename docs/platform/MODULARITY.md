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

以后其他软件可以提供同单位、同编号的输入，复用这项判断。缺失读数仍为
`pending`。只有独立的来源、空间、端口和原生文件检查才能支持相应的交付结论。
本次没有新增 Blender 适配器或改变 Revit 模型处理方式。

## 开发时去哪里改

| 需求 | 入口与职责 |
| --- | --- |
| 让 Codex 选择工作方法 | [总设计 Skill](../../.agents/skills/building-services-design/SKILL.md) 负责选任务。详细步骤放在同目录的 `references/`，按需读取 |
| 给已有工程操作增加 MCP 接口 | 在 [mcp_tools](../../src/bsa/_platform/mcp_tools/) 对应任务组加类型、参数绑定和固定操作名。新增组才需要改[注册表](../../src/bsa/_platform/mcp_tools/__init__.py) |
| 处理宿主路径、并发与进程隔离 | [Session](../../src/bsa/_platform/mcp_tools/session.py) 持有每个服务器的工作区、运行时和锁。[worker](../../src/bsa/_platform/mcp_worker.py) 只解析允许的操作 |
| 修改项目命令 | [project_cli](../../src/bsa/_platform/project_cli.py) 负责 7 个项目和工作流命令。公共临时区、错误处理和程序入口保留在 [cli](../../src/bsa/_platform/cli.py) |
| 改变专业计算 | 放入对应专业模块，增加独立测试。原生对象、模型标识及来源校验留在适配器和工作流 |

## 本轮核对

以 `c5ff7922` 为基线。函数行数按 Python 语法树的起止行统计，Skill 按源文件行数统计。

| 检查 | 基线 | 本轮 |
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

## 接下来优先拆什么

1. **工作流的任务分派。** [workflow.py](../../src/bsa/_workflow/workflow.py)
   共 2,837 行，`validate_plan` 和 `execute` 分别占 970 行和 1,249 行。
   先选一个有正反例的任务类型，把输入验证、执行和复核一起移出。
   共用的依赖顺序、来源绑定、失败传播和结果汇总继续由工作流负责。
2. **工程代码对命令行的依赖。** `digest` 的实现已在
   [source_refs](../../src/bsa/_workflow/source_refs.py)。先将电气执行逻辑从 CLI 分离，
   再逐专业迁移导入。部分提供器会核对整个 `cli.py` 或整个源码包的哈希。
   旧记录可能因方法改变而无法在新代码下复验，应保留原件，在对应提交复核或另建新运行。
3. **模型读回的数据边界。** [风管路径](../../src/bsa/_bim/air_design_paths.py)
   和 [机房系统](../../src/bsa/plant/continuity.py) 分别处理 `ports/peers` 与
   `connectors/references`。先对齐对象标识、方向、互连证据、长度和风量单位，
   再让新宿主复用相同的工程检查。暂不统一两套原始记录格式。
4. **专业 Skill 与报告。** IFC 建模与网络分析的主文件仍各超 6,000 个英文词。
   [routed_report.publish](../../src/bsa/plant/routed_report.py) 仍有 845 行。
   后续按实际任务和报告章节拆分，并复核图表、数值和最终页面。
