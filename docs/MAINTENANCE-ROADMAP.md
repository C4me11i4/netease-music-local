# 维护状态与后续路线

本轮只维护通用技术说明与已有测试结构，未启动音乐服务、登录会话、音乐库写入或新作监测。原 README、docs/LOCAL.md、docs/history/PROJECT_STATUS.md、docs/history/DECISIONS.md 和 SECURITY 各自仍是其范围的权威入口；本文不是新功能完成或线上验收声明。

## 已有结构

- `local_mcp.py`：本地 stdio MCP 工具与本机登录页；显式调用入口。默认只读，写入必须显式启用。
- `server.py`：上游请求、工具协议和错误/结果分支，区分认证过期、操作结果未知、请求被拒绝等状态。
- `netease_mcp/netease_session.py` 与 `netease_mcp/persistence.py`：登录状态与会话持久化，显式幂等以及写入操作记录。认证信息不属于测试、报告或公开源代码；沿用 SECURITY 的边界。
- `netease_mcp/library_tools.py`、`netease_song_catalog/`：歌单快照、喜欢列表和查询，去重用稳定标识，并区分缺失位置和真正完整的快照。
- `release_watch.py`、`netease_mcp/weekly_release_filter.py`、`weekly_releases.py`：本地新作候选处理与关注制作人筛选，时间语义和现有写入规则见 docs/history/DECISIONS.md。监测及库写入条件独立：当前 README 说明 weekly_releases.py 不带参数将同步歌单，不能仅凭本地 MCP 的只读默认推断脚本只读。维护期间不调用脚本、写入或实际预览账号。
- `netease_mcp/image_safety.py`：图片引用 / 重定向及输入安全检查，不能把这些处理同音乐权限混为一谈。

## 已有验证入口与限制

仓库包含 `tests/test_local_library.py`、`tests/test_release_watch.py`、`tests/test_server.py`、`tests/test_weekly_releases.py`。它们是后续实现应沿用的 regression entry points。此前 docs/history/PROJECT_STATUS.md 记录的验收仅代表当时条件；本轮未执行测试、调用账号或上游服务，不宣称登录、监测、歌曲或权限当前可用。

## 待维护（暂停）

1. 在不使用真实账号的隔离环境先验证工具契约、分页、重复与丢失位置；使用合成数据、模拟响应和测试凭据，不需要实际音乐。
2. 用离线模拟测试认证过期、服务失败、超时、重复调用、幂等和结果未知；禁止通过生产账号重放测试、自动重试不明确的写入。
3. 验证北京时间周界和来源署名过滤等纯逻辑变更；新作监测与自动歌单变化仍保持显式开关，不在本轮继续。
4. 核依赖/错误分支与持久状态恢复，先完成隔离测试。真实账号、实际库写入、持续监测须另行授权；不自动登录、不绕用户确认。
5. 公开仓库只存通用代码、合成测试及文档；不得提交真实 Cookie、token、SQLite/session、收藏/历史、私人歌单、账号或音乐文件。依赖及素材必须满足许可。

当前这些是维护路线，不是已经执行的功能或音乐工作；不改变已部署配置。
