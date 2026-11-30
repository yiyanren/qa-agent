# qa-agent — 测试专项 Agent（Python 路线，定版 2026-11-22）

为测试岗位求职准备的作品：输入需求 / 目标网址 / OpenAPI，自动出测试策略、
生成可执行 pytest + Playwright 用例、真跑、失败自愈与分类、输出 Allure 报告。

技术栈：Python 3.11+ + LangGraph 编排 + Playwright MCP 执行 + pytest + Allure，
fishzjp/qa-skills 做技能层。

## 第一个里程碑（Day 1–2）：跑通 1 条可执行用例

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
pytest tests/test_saucedemo_login.py -v
```

Windows（PowerShell）对应写法：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
playwright install chromium
pytest tests/test_saucedemo_login.py -v
```

通过标准：登录成功进入商品页，`reports/` 里有 trace + 截图。

## Day 3–4：Planner→Generator 已接线（LangGraph，确定性生成）

`python -m qa_agent.graph` 跑通 Planner → Generator → Executor → Reporter，
不需要 LLM key：Planner 读 `cases/saucedemo-login.yaml`，按等价类出策略
（登录成功 / 密码错误 / 锁定用户 / 用户名为空，共 4 条）；Generator 渲染出
`tests/generated/test_saucedemo_login_generated.py`（参数化 1 个用例函数 × 4 组数据）；
Executor 干跑只做 `pytest --collect-only`，Reporter 写 `reports/summary.json`。

```bash
python -m qa_agent.graph --case cases/saucedemo-login.yaml --dry-run  # 不用浏览器可验
python -m qa_agent.graph --case cases/saucedemo-login.yaml            # 真跑，需 Chromium
pytest --collect-only -q   # 应收集到 5 条：手写 1 条 + 生成 4 条
```

注意：生成用例在 VM 里只验到 collect-only（returncode 0），真跑是否变绿仍需
在你电脑上（或 CI）跑，`--browser-channel chrome` 备用跑法同样适用。
报错文案三条已对过公开来源：密码错误 / 锁定 / 用户名为空的
"Epic sadface: …" 原文。Analyzer 已实现，见 Day 11–12 一节。

## Day 8–10：Healer 已实现（定位器自愈，带自愈率）

定位器坏了不再直接挂用例：Healer 按固定顺序换策略找回同一个元素
（`data-test` → `#id` / `name` → `placeholder` / 文本 → `role`），
每次尝试都记下来，跑完能报自愈率。实现在
`src/qa_agent/agents/healer.py`（`resolve` / `heal` / `heal_login` /
`heal_rate`），假页面演示与单测在 `tests/test_healer.py`（13 条），
真浏览器验证在 `tests/test_healer_live.py`（故意跳过三个 `data-test`
主定位器，靠 `#id` 兜底仍能登录成功）。

跨站实验（2026-11-30）：`heal_login` 加了 `site` 参数，the-internet
用单独的 `THE_INTERNET_LOCATORS`——本站没有 `data-test`、没有
placeholder，链是 `#id` → `name` → `role`（按钮：
`button[type=submit]` → `role=button` → `button.radius`），兜底依据
已对登录页实查（两字段有 id + name + `<label for>`，按钮无 id/name）。
`tests/test_healer_live_the_internet.py` 跳过三个 `#id` 主定位器，
靠 name / role 自愈后登录进 `/secure`；新链另有 4 条假页面单测。
前两次 CI（run 46416602452、46417569671）都红了：先是 `text=Login`
同时匹配页面标题 “Login Page”（count=2，click 严格模式冲突）；
把 role 前置后仍红——无障碍快照显示按钮的可达名是“<图标> Login”，
以 Font Awesome 图标字形开头，`role[name="Login"]` 匹配不上。
页面只有一个按钮，故按钮兜底改用裸 `role=button` 并删掉
`text=Login`。第三次 CI（run 46423301502）已全绿：49 条全过，
按钮经裸 `role=button` 自愈、登录进 `/secure`，跨站自愈经 CI
证明（job 日志需仓库 admin 权限读不到，
失败行是结合快照与 DOM 的推断，不是直读日志）。

```bash
python -m qa_agent.agents.healer --demo   # 不用浏览器可验：三个 data-test 全坏，靠 #id 找回，自愈率 1.00，写 reports/heal-summary.json
pytest tests/test_healer.py -v             # 9 条单测，假页面，不用浏览器
pytest tests/test_healer_live.py -v        # 真跑，需 Chromium（本地或 CI）
pytest --collect-only -q   # 应收集到 15 条：原 5 条 + 单测 9 条 + 真跑验证 1 条
```

注意：真浏览器那条在 VM 里只验到 collect-only（VM 装不上 Chromium），
是否真跑绿仍需在你电脑上或 CI 里跑——推上去后看 Actions 结果就是证明。

如果 `playwright install chromium` 下载失败（网络受限），而你电脑上已经装了 Chrome，
可以跳过下载，直接用本机 Chrome 跑（`--browser-channel` 是 pytest-playwright 自带参数，
这边已确认存在；这条备用跑法在我这台 VM 上没法验证，因为 VM 里没有可用的本机 Chrome）：

```bash
pytest tests/test_saucedemo_login.py -v --browser-channel chrome
```

## Day 11–12：Analyzer 已实现（失败分类，带 Flaky 率）

失败不再只剩一条报错：Analyzer 按固定顺序用确定性规则给每次失败
定性——重试通过算 flaky；连不上 / 浏览器起不来 / 导航超时算环境；
定位器找不到、严格模式冲突、测试代码报错算脚本 Bug；页面到了、元素
找到了但 expect 断言的值不对算产品 Bug；哪条规则都对不上就标 unknown
（低置信度），不硬猜。每条记录都带匹配到的证据和下一步建议，方便人
复核。实现在 `src/qa_agent/agents/analyzer.py`（`classify` / `analyze` /
`write_analysis_summary`），单测在 `tests/test_analyzer.py`（13 条，
只喂失败记录字典，不用浏览器）。

```bash
python -m qa_agent.agents.analyzer --demo   # 不用浏览器可验：5 条代表性失败各归一类，写 reports/analysis-summary.json
pytest tests/test_analyzer.py -v             # 13 条单测，不用浏览器
pytest tests/test_graph_analyzer.py -v       # 7 条接线单测：喂 Executor 输出字典，不用浏览器
pytest --collect-only -q   # 应收集到 35 条：原 28 条 + 接线单测 7 条
```

注意：产品 Bug 这一类置信度只给 medium——测试里写错期望值看起来和
产品真出 Bug 一模一样，记录里写明了先对期望值再提 Bug。

图里接线已完成（2026-11-26）：`graph.py` 现在是 Planner → Generator →
Executor → Analyzer → Reporter。Analyzer 节点从 Executor 输出尾部
解析 `FAILED <用例> - <报错>` 行再分类，Reporter 把 `analysis`
（total / by_category / flaky_rate）写进 reports/summary.json；绿跑
时分析结果为 0 条失败、flaky_rate=0.00。诚实边界：解析只认 FAILED
行——失败输出被截断或根本没有 FAILED 行时，只记一条 unknown，不
硬猜；第一次真实失败分类出来后值得复核一次规则是否贴合。

## Day 13–14：换站验证（the-internet.herokuapp.com，已真跑绿）

只加一个 YAML 跑不通第二站：Planner / Generator 原来是按 saucedemo
写死的（standard_user、data-test 定位器、/inventory.html、Products
断言），直接跑会给 the-internet 生成一套全错的用例。所以这一步先
把两处改成按站分发，再加用例：

- Planner 按 `target_url` 分站：the-internet 用 tomsmith /
  SuperSecretPassword!，4 条等价类为登录成功 / 密码错误 / 用户名错误 /
  用户名为空（本站没有锁定用户，用用户名错误替代）；策略里自带该站
  的定位器与提示文案。saucedemo 策略原样保留。
- Generator 按 `site` 渲染两套模板：the-internet 用 `#username`、
  `#password`、`button[type=submit]`，成功断言 `/secure` +
  `#flash` 含 "You logged into a secure area!"；失败断言 `#flash`
  含对应错误 + 仍在 `/login`。`#flash` 文案后带 "×" 关闭按钮，
  所以一律用 `to_contain_text`，不用精确匹配——精确匹配会在正确
  登录时也失败。错误逐字文案已于 2026-11-27 对过多个独立公开来源
  （Robot Framework 数据驱动登录、qable.io Playwright 实跑、noalabs
  Cypress / AI-testing 指南，均为同一组文案），第一次真跑仍是最终证明。
- 新增 `cases/the-internet-login.yaml`、手写
  `tests/test_the_internet_login.py`（1 条）、生成
  `tests/generated/test_the_internet_login_generated.py`（参数化 1 个
  用例函数 × 4 组数据）；`graph.py` 不传 `--out` 时按 case 自动选
  生成文件，不会覆盖 saucedemo 的生成文件。另加
  `tests/test_planner_sites.py`（4 条无浏览器单测）守住分站逻辑。

```bash
python -m qa_agent.graph --case cases/the-internet-login.yaml --dry-run  # 生成 + collect-only
pytest --collect-only -q   # 应收集到 44 条：原 35 条 + 手写 1 条 + 生成 4 条 + 分站单测 4 条
pytest tests/test_planner_sites.py tests/test_analyzer.py tests/test_graph_analyzer.py tests/test_healer.py -q  # 33 条无浏览器单测
python -m qa_agent.graph --case cases/the-internet-login.yaml  # 真跑，需 Chromium（你电脑或 CI）
```

本地已验（2026-11-27）：两站 dry-run 均 returncode 0；saucedemo
生成文件与改动前逐字节一致；44 条 collect-only；33 条无浏览器单测
全过；ruff 全过。真跑已由 CI 完成（2026-11-27，run 45983821637）：
44 条全过，5 条 the-internet 用例（手写 1 + 生成 4）首次真绿，
指标见下一节。Analyzer 第一次真实失败分类仍待一次真实失败样本。

诚实边界（2026-11-30 更新）：Healer 跨站实验已完成并经 CI 证明
（run 46423301502，49 条全过）——`heal_login` 带 `site` 参数、
the-internet 有独立定位链，live 测试跳过三个 `#id` 靠 name / role
自愈后登录成功，见 Day 8–10 一节的跨站实验段。

## 架构图

```mermaid
flowchart LR
    subgraph inputs["输入：cases/*.yaml"]
        A["cases/saucedemo-login.yaml<br/>standard_user / secret_sauce"]
        B["cases/the-internet-login.yaml<br/>tomsmith / SuperSecretPassword!"]
    end
    subgraph main["主图：build_graph() · LangGraph · 确定性 · 无需 LLM key"]
        P["Planner<br/>planner_node"]
        G["Generator<br/>generator_node"]
        E["Executor<br/>executor_node"]
        N["Analyzer<br/>analyzer_node"]
        R["Reporter<br/>reporter_node"]
        P --> G --> E --> N --> R
    end
    subgraph outputs["产出"]
        T["tests/generated/*.py"]
        S["reports/summary.json"]
        Y["reports/analysis-summary.json"]
    end
    CI["GitHub Actions · test.yml<br/>pytest tests/ -v · 2026-11-30：49/49 全绿"]
    H["Healer · heal_login()<br/>独立定位器兜底 · 只针对 saucedemo · 不在主图"]
    A --> P
    B --> P
    G --> T
    R --> S
    R --> Y
    T --> CI
```

图注（诚实边界）：

- Healer 不在主图里：build_graph() 只有 5 个节点，没有 heal 节点；
  heal_login 由 tests/test_healer_live.py 与
  tests/test_healer_live_the_internet.py 调用（跨站实验 2026-11-30
  已由 CI 证明，run 46423301502），所以画在主图之外。
- tools/ 下的 playwright_mcp.py / allure_tools.py 目前各只有一行
  docstring、全仓库无 import，图里不画成已接线组件。
- state.py 的 TestState 是 Day 1 的 dataclass，主图实际传递的是
  graph.py 的 GraphState。
- 图已用 Mermaid 11 解析器验证（parse 通过，flowchart-v2）；
  完整视觉渲染以 GitHub 渲染为准。

## 指标（真跑，2026-11-30 CI）

数字依据 GitHub Actions run 46423301502（49/49 全过）。

| 指标 | 数字 |
|---|---|
| 测试总数 / 通过 | 49 / 49，通过率 100% |
| saucedemo 登录 | 5 条（手写 1 + 生成 4） |
| the-internet 登录 | 5 条（手写 1 + 生成 4） |
| 无浏览器单测 | 37 条（分站 4 + Analyzer 13 + 接线 7 + Healer 13） |
| Healer 真浏览器验证 | 2 条通过（saucedemo 跳 data-test 靠 #id；the-internet 跳 #id 靠 name / role） |
| Flaky 率 | 0.00（本次绿跑 0 条失败的直接结果） |
| 自愈率 | 1.00（healer --demo 假页面 3/3，见 reports/heal-summary.json） |

边界：自愈率 1.00 是 healer --demo 在假页面上的 3/3，不是 CI 实测
自愈率；CI 里有 2 条 Healer 真浏览器验证，与自愈率分开计。
本地 reports/summary.json 仍是旧的 saucedemo dry-run collect-only
数据，未作为真跑数字引用。

## 2 周 MVP 节奏

- 第 1 周：跑通闭环 — Day 1–2 搭结构跑通首条用例；Day 3–4 Planner→Generator
  自动生成 5–10 条用例并执行；Day 5–7 接 Allure + GitHub Actions，PR 自动跑。
- 第 2 周：面试差异 — Day 8–10 加 Healer（故意改页面元素验证自愈率）；
  Day 11–12 加 Analyzer 失败分类；Day 13–14 换 the-internet.herokuapp.com
  再验一遍，录 1 分钟 Demo，README 放架构图 + 指标表。

## 结构

```
qa-agent/
  src/qa_agent/
    state.py        # 全局状态：需求 / 用例 / 结果 / 修复记录
    graph.py        # LangGraph 主图（Day 3 起接线，Day 1 先跑单测）
    agents/         # Planner / Generator / Executor / Healer / Analyzer / Reporter
    tools/          # playwright_mcp.py / allure_tools.py
  tests/            # 生成出来的 pytest 用例
  skills/           # qa-skills 技能层（第三方代码，安装前先读仓库文件）
  cases/            # 输入：需求文本 / 目标网址 / OpenAPI
  reports/          # Allure + trace + 截图，不进 git
```

## 技能层安装（Day 3 前做，先读仓库再装）

fishzjp/qa-skills（MIT，13 个测试技能，中文指令，需 Python 3.9+ 与 Playwright）：

```bash
npx skillfoxx add skills/fishzjp-qa-skills
```

它是第三方代码，安装前先看一遍仓库文件再跑上面命令。

## 许可提醒

bug0inc/qa-agent 是 source-available（Functional Source License 1.1，带两年竞业限制，
之后转 Apache 2.0），思路可学，代码不要抄进这个求职仓库。
