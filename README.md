# 水域生态巡护记录

巡护员、监测员和河长在移动端中记录水域生态巡护路线、水质采样与岸线变化，支持离线工作、断网回传和现场照片归档。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 巡护路线 | `patrol_route` | 路线 | 路线名称、起止点位、巡护频次 |
| 水质采样 | `water_sample` | 采样记录 | 采样点、pH值、溶解氧 |
| 岸线变化 | `bankline` | 岸线记录 | 观测点位、变化类型、变化幅度 |
| 物种观察 | `species` | 物种记录 | 物种名称、个体数量、观察生境 |
| 气象观测 | `weather` | 气象记录 | 观测时间、气温、风速 |
| 现场影像 | `photo` | 影像记录 | 拍摄位置、拍摄时间、图片描述 |
| 污染事件 | `pollution` | 事件记录 | 事件描述、发现位置、污染类型 |
| 监测设备 | `device` | 设备 | 设备编号、设备类型、安装位置 |
| 离线同步 | `offline_sync` | 同步队列 | 同步类型、数据条数、创建时间 |
| 任务派发 | `dispatch` | 任务单 | 任务内容、指派人员、执行时段 |
| 月度简报 | `report` | 简报 | 简报周期、覆盖河段、异常项数 |
| 整改督办 | `rectify` | 整改单 | 整改事项、责任单位、整改期限 |
| 季度评估 | `season_report` | 评估报告 | 评估指标、数据来源、评分结果 |
| 本底调查 | `baseline` | 调查记录 | 调查区域、调查方法、调查人员 |
| 调查计数回执 | `count_receipt` | 计数回执 | 物种名称、调查区域、观测数量、观测时间 |
| 复访核验 | `revisit_verify` | 核验单 | 核验区域、确认数量、待核差额、核验结论 |
| 复访领取 | `revisit_claim` | 领取单 | 复访区域、领取班次、领取人、复访目标 |
| 预警阈值 | `warning` | 阈值配置 | 监测指标、预警上限、预警下限 |
| 巡护船艇 | `vehicle` | 船艇记录 | 船艇编号、船艇类型、巡航里程 |
| 协调会议 | `meeting` | 会议记录 | 会议主题、参会单位、决议事项 |
| 界桩标识 | `marker` | 界桩 | 界桩编号、经纬度、设置日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 复访核验

手机登记物种群地点数后，在「复访核验」工作台（`/revisit`）核验群点数，流程为
**回执同步 → 同群候选 → 现场核对 → 凭回执入账 → 复访领取**。

- **同群判定**：同一物种、同一调查范围且观测时间重叠的回执候选才能核对为同一群；
  隔日观测时间不相交，不能抵扣本轮。同步回执后系统自动聚簇生成核验单。
- **待核不加总**：核验单的「申报合计」是未核验加和（如两份各 12 只的 24），仅展示不入账；
  只有「确认数量」（如堤脚往北两组一致的 8 只）可入账，「待核差额」（如向南有争议的 4 只）
  留在现场复访，服务端不会把两份观察加成 24。
- **凭回执入账**：本底调查凭调查计数回执办理本次计数，只计确认数量；
  已完成的调查可溯源每个数来自哪条观测回执。
- **补报**：补报即新增计数回执，保留班组、人员与观测地点，两组各自记录可分别检索。
- **复访领取**：下一班次凭已确认的本底调查记录领取复访区域。

跨模块接口（前缀 `/api/cross`）：

| 接口 | 说明 |
| --- | --- |
| `POST /receipt/sync-batch` | 现场批量同步回执，自动检测同群候选 |
| `POST /verify/{id}/reconcile` | 登记核对结果（确认数量、待核差额、结论） |
| `GET /verify/{id}/criteria` | 待核项的调查范围、同群判定与纳入本轮计数的条件 |
| `POST /baseline/{id}/settle` | 凭回执办理本次计数（`verify_id`，只入确认数量） |
| `GET /baseline/{id}/trace` | 溯源：每个数来自哪条观测回执 |
| `POST /baseline/{id}/claim-revisit` | 下一班领取复访区域 |
