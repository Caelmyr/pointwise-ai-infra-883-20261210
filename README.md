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

## 数据和接口

`request /routes` 列出业务接口，`serve` 通过 HTTP 提供同样的 JSON 操作。可用 `survey-csv hall survey-20261210 sample_data/normal.csv` 导入纯文本读数，事先登记路线模板。接口与作业步骤见 `docs/SPEC.md`。

## 可选容器部署

运行 `docker compose up -d --build` 后可使用 `127.0.0.1:18570`。命名卷 `relief-orders` 存放测量、压印和实体安装登记。停止时运行 `docker compose down`。
