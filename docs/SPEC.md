# 工位数据与动作

横向位置 `x` 用整数毫米，压印深度用整数十分之一毫米。每条测量用 `id`、`anchor`、`depth`、`weight`、`pass_name` 表示，可先提交未计入拟合的零权重观测。模板中锚点沿横向严格递增，连续的两片仅共享一个锚点。设备只接收量化后的点列，保序拟合报告保留分数分子和分母。

`GET /healthz` 查询状态，`GET /routes` 查看接口清单。其他接口用 POST JSON。CLI 可调用 `request <path> '<JSON>'` 执行同样的应用动作。

| 接口 | 参数 | 行为 |
|---|---|---|
| `/routes/define` | `name`, `anchors`, `pieces` | 登记模板坐标、压印片边界和深度标尺 |
| `/survey/import` | `route`, `source`, `rows` | 绑定一份测量窗口及内容摘要 |
| `/survey/reduce-check` | `route`, `sources` | 不落库地归约多个窗口，返回重复观测与身份冲突 |
| `/survey/reduce` | `route`, `name`, `sources` | 把一轮巡测的窗口归约为不可变证据轮次 |
| `/survey/rounds`、`/survey/round` | `route` / `name` | 列出或读取已冻结的证据轮次 |
| `/fit/validate` | `route`, `piece`, `source` 或 `round` | 检查支持不足和离散超限 |
| `/fit/preview`、`/fit/route-preview` | `route`, `source` 或 `round` | 单片或整条路线的保序拟合预览 |
| `/fit/save` | `name`, `route`, `piece`, `source` 或 `round`, `step` | 以指定压印网格冻结局部拟合和点列 |
| `/plan/build` | `name`, `route`, `round_name`, `step` | 生成替换计划：协调/局部点列、处置与接缝预览 |
| `/plan/read`、`/plan/list` | `name` / `route` | 读取替换计划及其换版/保留结论 |
| `/work/issue` | `name`, `candidate` | 写压印作业单，封存模板、邻片修订和接缝深度 |
| `/work/seal-status` | `name` | 报告作业封存后邻片或模板是否变化（stale） |
| `/work/produce` | `name` | 工位确认压印，stale 作业拒绝生产 |
| `/work/receive` | `name` | 登记实体图版到库，与数据安装分开 |
| `/work/install` | `name` | 单片作业安装；计划成员须走成套安装 |
| `/work/install-plan` | `plan_name` | 成套替换全部到库后一次性原子安装 |
| `/work/supersede` | `name`, `reason` | 显式作废未安装作业，作废后不可再安装 |
| `/work/download` | `name` | 下载 `anchor,x,depth` CSV、摘要和接缝封存清单 |
| `/work/manifest` | `name` | 单独下载随作业发放的接缝连续性清单 |
| `/map/retire` | `route`, `piece`, `reason` | 停用当前实体修订，历史保留、当前视图移除 |
| `/map/ledger` | `route`、可选 `piece` | 读取签发/压印/到库/安装/作废/停用事件台账 |
| `/map/seams` | `route` | 重新从实体安装版计算同一锚点的深度差 |
| `/map/traverse` | `route`, `first`, `last` | 沿横向路线检查未装板和凸线台阶 |

## 一轮巡测的归约

巡测队按不同窗口上传同一轮读数，窗口大小不等、分片重叠，同一条原始观测（按 `id` 识别）会在相邻窗口重复出现。归约以模板锚点为基准：

* 完全相同的原始观测只计一次，同时保留它出现过的全部窗口（`duplicates`）和每个锚点的观测身份、有效权重、零权重计数与损失所需的整数充分统计量；
* 同一 `id` 携带不同内容属于身份冲突，冲突在 `/survey/reduce-check` 中逐条列出（含各自来源窗口），`/survey/reduce` 直接拒绝，任何已有窗口和轮次都不会被覆盖；
* 归约结果与切分方式、窗口数量、到达次序无关：不同分片产生相同的证据摘要（digest）、相同的每锚点统计和相同的保序拟合；
* 零权重观测保留行数和身份但不进入有效权重，锚点无正权重时拟合明确报错而不是伪造均值。

## 替换计划与接缝连续性

`/plan/build` 对同一证据轮次保留两套点列：局部拟合只看本片锚点；协调拟合对整条路线做一次保序回归再按片切分，因此相邻片在共享锚点深度必然相同，成套协调替换后的实体接缝可触摸连续（jump=0）。计划逐片给出 `reprint`、`retain`、`new` 处置、现用实体修订、两套工位点列和局部/协调接缝跳差，并在锚点不超过 12 个时附枚举法精确参考解核对平方损失。

作业在签发时封存路线模板摘要、深度单位和每个邻片的实体修订与接缝深度。邻片此后换版会让作业变 stale：生产、下载、到库、安装全部拒绝，必须显式 `/work/supersede` 后用新名称按当前邻片重新签发；重发同名作业只幂等返回原封存，不会把旧出单悄悄改写成当前对齐作业。属于替换计划的作业只能在全体成员到库后由 `/work/install-plan` 原子安装，避免路线在换版中途暴露错台。作废、停用、换版和保留都进入实体事件台账与安装历史，重启后仍可回放；已作废或已被换版的作业只能读历史，不能重新成为当前安装。
