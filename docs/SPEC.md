# 工位数据与动作

横向位置 `x` 用整数毫米，压印深度用整数十分之一毫米。每条测量用 `id`、`anchor`、`depth`、`weight`、`pass_name` 表示，可先提交未计入拟合的零权重观测。模板中锚点沿横向严格递增，连续的两片仅共享一个锚点。设备只接收量化后的点列，保序拟合报告保留分数分子和分母。

`GET /healthz` 查询状态，`GET /routes` 查看接口清单。其他接口用 POST JSON。CLI 可调用 `request <path> '<JSON>'` 执行同样的应用动作。

| 接口 | 参数 | 行为 |
|---|---|---|
| `/routes/define` | `name`, `anchors`, `pieces` | 登记模板坐标、压印片边界和深度标尺 |
| `/survey/import` | `route`, `source`, `rows` | 绑定一份测量窗口及内容摘要 |
| `/fit/validate` | `route`, `piece`, `source` | 检查支持不足和离散超限 |
| `/fit/save` | `name`, `route`, `piece`, `source`, `step` | 以指定压印网格冻结局部拟合和点列 |
| `/work/issue` | `name`, `candidate` | 写压印作业单及签发时接缝预览 |
| `/work/produce` | `name` | 工位确认产生可下载的工具路径 |
| `/work/download` | `name` | 下载 `anchor,x,depth` CSV 和摘要 |
| `/work/install` | `name` | 将压印版登记为已实体安装，保留之前的版本记录 |
| `/map/seams` | `route` | 重新从实体安装版计算同一锚点的深度差 |
| `/map/traverse` | `route`, `first`, `last` | 沿横向路线检查未装板和凸线台阶 |

模板、观测数据和已下载作业按名称保留身份和内容。实体安装序列独立记录。重复登记同一已安装作业返回原修订。
