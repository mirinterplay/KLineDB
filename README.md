# KLineDB Quant Data Infra

面向 A 股全市场的 K 线数据基础设施：
- 每个交易日收盘后自动同步
- 处理 IPO 新增与退市
- 数据落地 MySQL
- 对外提供 FastAPI 查询服务

## 1. 项目结构

```text
KLineDB
├── app
│   ├── api/routes            # 查询 FastAPI 路由
│   ├── sync_api/routes       # 同步 FastAPI 路由
│   ├── core                  # 配置
│   ├── db                    # SQLAlchemy 会话和建表
│   ├── models                # ORM 模型
│   ├── repositories          # 数据访问层
│   ├── schemas               # API 响应模型
│   └── services              # 业务服务
├── collector                 # 外部数据源采集
├── scheduler                 # APScheduler 定时任务
├── scripts/bootstrap.py      # 初始化数据库和默认任务
├── main.py                   # 查询 FastAPI 入口（默认 8000）
├── main_sync.py              # 同步 FastAPI 入口（默认 8001）
└── requirements.txt
```

## 2. 数据表设计

核心 4 张表：

1. `stock_basic`
- 股票基础信息，维护上市/退市状态

2. `stock_kline_day`
- 日线 OHLCV（含前后复权区分）
- 唯一键：`(symbol, trade_date, fq)`

3. `sync_task_config`
- 任务配置（任务类型、cron、是否启用）

4. `data_sync_log`
- 每次同步日志（按任务、按股票记录成功/失败）

> 周线/月线建议在 API 层按日线动态聚合，不必冗余存储。

## 3. 同步策略

### 3.1 存量初始化（全量）
- 先同步股票列表到 `stock_basic`
- 调用 `/sync/kline/full` 或调度任务
- 按股票拉取 `limit=8000` 左右日线回补历史数据

### 3.2 增量同步（每交易日晚）
- 调用 `/sync/kline/increment` 或调度任务
- 对每只股票读取本地最新交易日，仅落库新增日期

### 3.3 新股与退市
- 每日执行股票列表同步 `/sync/stock-list`
- 新代码自动写入 `stock_basic`（status=1）
- 列表不存在的原活跃代码标记为退市（status=0）

## 4. 快速启动

### 4.1 安装依赖

```bash
pip install -r requirements.txt
```

### 4.2 配置环境变量

```bash
cp .env.example .env
# 填写 MYSQL 和 JVQ_TOKEN
```

### 4.3 初始化数据库和默认任务

```bash
python -m scripts.bootstrap
```

### 4.4 启动查询 API

```bash
python main.py
```

### 4.5 启动同步 API

```bash
python main_sync.py
```

### 4.6 启动调度器

```bash
python -m scheduler.scheduler
```

## 5. 调度时间配置说明

调度时间统一通过环境变量配置，调度器本身不硬编码具体时间。

- 配置来源优先级：`.env` > `app/core/config.py` 默认值
- 时区变量：`TIMEZONE`（默认 `Asia/Shanghai`）
- 三个 cron 变量：
  - `CRON_STOCK_LIST_SYNC`：股票列表同步
  - `CRON_FULL_SYNC`：全量 K 线同步
  - `CRON_INCREMENT_SYNC`：增量 K 线同步

cron 格式为 5 段：`分 时 日 月 周`（例如 `0 21 * * 1-5`）。

默认值（工作日）：
- `CRON_STOCK_LIST_SYNC=0 20 * * 1-5`
- `CRON_FULL_SYNC=0 21 * * 1-5`
- `CRON_INCREMENT_SYNC=30 21 * * 1-5`

## 6. API 示例

1. 健康检查
```http
GET /healthz
```

2. 查询 K 线
```http
GET /kline?symbol=600519&start=2025-01-01&end=2026-03-11&fq=前复权&ktype=day&page=1&page_size=200
```

3. 股票列表
```http
GET /stocks?status=1&limit=100
```

4. 手动触发同步
```http
POST /sync/stock-list
POST /sync/kline/full
POST /sync/kline/increment
POST /sync/test/clear  # 测试环境，需 ALLOW_TEST_DATA_RESET=true
```

`/sync/kline/full` 与 `/sync/kline/increment` 已禁用按股票列表传参（`symbols`/`codes`），仅支持全市场活跃股票同步。

## 7. 注意事项

- 股票列表同步当前使用 `industry()` 接口（`sqlclient.industry()`），并将行业、流通股数写入 `remark` 字段。
- `SyncService` 使用线程池并发拉取行情，MySQL 写入在主线程统一执行，避免 SQLAlchemy 会话跨线程问题。
- K 线同步响应会返回 `processed`、`failed_symbols`、`aborted` 字段，便于故障定位与补跑。
- 当 K 线请求连续失败达到阈值（`max(10, MAX_WORKERS*3)`）时，同步会提前终止以避免持续无效请求。
- 如果你后续需要支持 `bond/etf/index`，可复用同一套表结构，按 `cate` 字段分层同步。

- 测试脚本：`python -m scripts.test_sync_subset --count 10 --days 20` 可快速验证子集链路。

- 查询股票列表接口会返回每只股票的 `kline_count`。

## 8. 历史归档 JSON 导入（离线补数）

当你有本地历史档案（如 `data/<year>/<symbol>.json`）时，可直接导入到 `stock_kline_day`：

```bash
python -m scripts.import_archive_kline \
  --data-root ./data \
  --years 2019,2020,2021,2022,2023 \
  --start-index 1513
```

说明：
- 解析方式借鉴你给的逻辑：按日聚合分时数据得到 `open/high/low/close/volume`。
- 入库使用 upsert（重复执行安全），唯一键冲突会更新已有记录。
- 其余字段（`amount/amplitude/pct_change/change/turnover_rate`）按 `0` 回填。

常用参数：
- `--symbols-file symbols.txt`：按文件指定股票代码（一行一个，兼容 `--codes-file`）
- `--dry-run`：只解析不写库
- `--batch-size 2000`：批量写入大小
- `--fq 前复权`：设置导入记录的 `fq`
