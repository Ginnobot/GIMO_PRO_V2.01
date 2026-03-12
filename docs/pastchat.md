# Past Chat 记录

本文档用于记录与项目相关的历史对话摘要。

---

## 记录格式

| 日期 | 主题 | 摘要 |
|------|------|------|
| - | - | - |

---

## 历史记录

### 2026-03-05

| 主题 | 摘要 |
|------|------|
| 启动服务与 API 列表 | 使用 `uvicorn app.main:app --host 0.0.0.0 --port 8000` 或 `docker compose up -d` 启动。平台含 18+ API 模块（数据采集、预处理、能效诊断、负荷预测等）。 |
| uvicorn 安装失败 | `pip install uvicorn` 报错时：升级 pip、检查 Python 版本、使用清华镜像 `-i https://pypi.tuna.tsinghua.edu.cn/simple`。 |
| Git 配置 | 需配置 `git config --global user.name` 和 `user.email` 以消除 Cursor 提示。 |
| GitHub 仓库 | 项目对应 `https://github.com/Ginnobot/GIMO_PRO_V2.01.git`，推送前添加 remote 并执行 `git push -u origin main`。 |

---

### 2026-03-12

| 主题 | 摘要 |
|------|------|
| 冻水机组 COP 推理：流量特征与拓扑场景 | 增加流量作为特征；有效数据表增加「流量」列；选择冻水机组时需同时选择拓扑场景；冻水机组按当前拓扑场景归属冷冻水系统；流量参数 tagid 为 `ChilledWater_System_S_ML_FLOAT`，来自该冷冻水系统。新增 API `GET /topology-scenarios`，`_resolve_device_params` 增加 `scenario_id` 参数，按场景解析机组归属系统并获取流量 param。 |
| 机组冷冻水进出水温度特征 | 在 `CHILLER_DEVICE_TAGID_MAP` 增加 `chiller_D_CHI_TEMP`→T_chw_in、`chiller_D_CHO_TEMP`→T_chw_out；有效数据表增加「冷冻水进水温度」「冷冻水出水温度」列；`FIELD_ALIASES` 与 `_extract_row` 增加对应字段。 |
| 模型特征输入扩展与图表展示 | 模型特征增加 Flow、T_chw_in、T_chw_out（可选，缺失时用训练集中位数填充）；`_build_feature_matrix` 动态构建特征；`predict`/`grid_scan` 支持新参数；热力图上方增加「固定特征」框展示干球、湿球、流量、冷冻水进水、冷冻水出水；`current_operating_point` 包含 Flow、T_chw_in、T_chw_out。 |
| Docker 构建与镜像体积 | 使用 `docker compose up -d --build app` 构建并启动；镜像约 5.39GB，主要来自 TensorFlow、Prophet、xgboost/lightgbm 等；可考虑按模块拆分 requirements 或使用 tensorflow-cpu 等精简依赖。 |
| 记录 chat 到历史文档 | 将上述对话摘要写入 `docs/pastchat.md`。 |

---

## 附录：Agent Transcripts 路径

Cursor 的 agent 对话记录位于：
```
~/.cursor/projects/home-gimo-PRO-DEV-gimo-pro-v2-01/agent-transcripts/
```

文件格式：`<uuid>.jsonl`，可在对话中通过 `[<title>](<uuid>)` 引用。
