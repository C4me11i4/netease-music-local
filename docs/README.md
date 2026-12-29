# 使用与开发指南

第一次连接客户端，先按[本地快速设置](../README.md#连接本机客户端)完成安装。下表中的命令都从仓库根目录运行。

| 要做什么 | 从哪里开始 |
| --- | --- |
| 本机登录、翻页或开启写入 | [本地 stdio 手册](LOCAL.md)和[安全说明](../SECURITY.md) |
| 核对每周歌单的同步条件 | [预览与同步](LOCAL.md#sync-weekly-releases-from-followed-producers)。只查看结果时务必传入 `--preview` |
| 在 Windows 上安装依赖并运行测试 | [开发环境](LOCAL_DEVELOPMENT.md)和[合成数据测试](../tests/) |
| 部署 HTTP 服务并连接客户端 | [部署到 Zeabur](DEPLOY_ZEABUR.md) → [连接 Codex](CONNECT_CODEX.md) |
| 查一首歌或复用查询逻辑 | [独立查询包](../netease_song_catalog/)由调用方提供请求方式，[本地服务模块](../netease_mcp/)随仓库源码运行 |

## 版本沿革

[上游说明](README.upstream.md)保留了托管版的设计与署名。早期的[技术决策](history/DECISIONS.md)和[阶段记录](history/PROJECT_STATUS.md)按当时的文件路径记录。[本地版演进记录](project-memory.md)涵盖 stdio 接入、音乐库写入和周歌单同步。当前命令以[仓库首页](../README.md)为准。
