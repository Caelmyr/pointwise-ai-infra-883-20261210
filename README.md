# 触觉地图压印工作台

## 本机运行

使用 Python 3.11 和标准库，进入工程根目录后运行。

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
PYTHONPATH=src python3 -m relief_fit --db :memory: demo
PYTHONPATH=src python3 -m relief_fit bench --count 1000
PYTHONPATH=src python3 -m relief_fit fuzz --seed 17 --trials 15
```

演示登记一段凸线路径，将含共享锚点的两份测量分别用于两张图版，输出工位 CSV，并安装两张图版检查接缝。去掉 `--db :memory:` 或指定文件路径可查阅安装历史。

## 批处理归约与成套换版

一轮巡测的多个不等、重叠窗口先经 `/survey/reduce` 按模板锚点归约：同一原始观测跨窗口只计一次并保留出处，身份冲突可追查且拒绝落库；归约结果与切分方式和到达次序无关。`/plan/build` 在同一轮证据上给出协调（全线保序切片，接缝零跳差）与局部两套实际工位点列、精确参考损失和每片 reprint/retain/new 处置。作业签发时封存邻片实体修订，邻片换版后旧作业变 stale 并在生产、下载、到库、安装各环节被拦截；压印（produce）、到库（receive）、安装（install/`install-plan`）是分开记录的实体动作，替换计划须全体到库后成套原子安装。

## 数据和接口

`request /routes` 列出业务接口，`serve` 通过 HTTP 提供同样的 JSON 操作。可用 `survey-csv hall survey-20261210 sample_data/normal.csv` 导入纯文本读数，事先登记路线模板。接口与作业步骤见 `docs/SPEC.md`。

## 可选容器部署

运行 `docker compose up -d --build` 后可使用 `127.0.0.1:18570`。命名卷 `relief-orders` 存放测量、压印和实体安装登记。停止时运行 `docker compose down`。
