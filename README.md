# NetEase Music Local MCP

**简体中文** · [English](README.en.md)

把自己的网易云音乐歌单接入本机 MCP 客户端。可以按歌单原顺序查看「我喜欢的音乐」，也可以把一批候选歌曲与**整个喜欢列表**比对，找出还没点过红心的歌。

[本地运行手册](docs/LOCAL.md) · [预览本周新作](#预览关注制作人的本周新作) · [文档与源码导航](docs/) · [安全说明](SECURITY.md)

本地服务走 stdio，默认关闭音乐库写入。登录会话留在本机，查询需要访问网易云音乐。这里处理歌曲信息和音乐库操作，播放与下载请使用网易云客户端。

## 连接本机客户端

使用 Python 3.13。以下 PowerShell 命令使用 [Windows 锁文件](requirements-local.lock.txt)安装本地服务依赖。

```powershell
git clone https://github.com/S4kuzy0/netease-music-local.git
Set-Location netease-music-local
py -V:3.13 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$server = (Resolve-Path .\local_mcp.py).Path
& $python -m pip install -r requirements-local.lock.txt
codex mcp add netease-music-local -- $python -B -u $server
```

其他平台在 Python 3.13 虚拟环境里安装 [requirements-local.txt](requirements-local.txt)。其他客户端选择 **stdio**，命令填虚拟环境 Python 的绝对路径，参数依次填 `-B`、`-u`、[local_mcp.py](local_mcp.py) 的绝对路径。读取大型歌单时可将启动超时设为 30 秒、工具超时设为 180 秒。

## 第一次读取喜欢列表

1. 连接后调用 `get_netease_login_status`。尚未登录时调用 `start_netease_qr_login`，在同一台电脑打开返回的 `login_url`，用自己的网易云音乐 App 扫码并完成官方验证。链接十分钟后失效，服务重启后也需重新发起未完成的登录。
2. 调用 `get_liked_songs`，先用 `limit=100`、`offset=0`。核对 `pagination.selected` 和 `pagination.found`。缺少详情的歌曲会保留原位置并标记 `found=false`，对应 ID 另列在 `missing_song_ids`。
3. 如果 `has_next` 为真，按 `next_offset` 翻页，每页最多 500 个位置。**只合并 `snapshot_id` 相同的页面**。列表中途改变时重新读取。顺序来自上游歌单，不能据此确定点红心的准确时间。

可以直接让客户端执行一次只读查询。

> 查我的第一屏喜欢列表，列出前 20 首的歌名和歌手，标明缺失项。再用 check_liked_song_ids 检查我提供的候选 ID，只返回还没喜欢的歌曲。

`check_liked_song_ids` 每次接受 1 至 500 个 ID，匹配范围包括第一页以外的收藏。要看其他歌单，先用 `list_my_playlists` 找到 ID，再用 `get_playlist_songs` 翻页。服务也支持歌曲搜索、日推和播放记录。

## 允许修改音乐库

在 MCP 启动参数的脚本路径后加 `--library-writes`，或为服务进程设置 `NETEASE_MCP_ENABLE_WRITES=true`，然后重新连接。可以管理自建歌单、歌曲红心、专辑与歌单收藏和艺人关注。新建歌单默认私密。写入会记录审计信息，删除歌单后无法恢复其原 ID。操作与撤销条件见[音乐库写入说明](docs/LOCAL.md#music-library-writes)。

## 预览关注制作人的本周新作

[weekly_releases.py](weekly_releases.py) 是独立脚本，使用同一份本地登录会话。先在仓库根目录运行只读预览。

```powershell
.\.venv\Scripts\python.exe -X utf8 -B weekly_releases.py --preview
```

它按北京时间的周一至周日筛选作品，核对已关注制作人的署名，跳过无法确认的条目。**脚本不带参数就会同步歌单**，与 MCP 的写入开关分开控制。确认要更新账号时才将 `--preview` 换成 `--once`，脚本会创建或补充当周的私密歌单。Windows 登录后台运行、暂停和恢复见[监测说明](docs/LOCAL.md#sync-weekly-releases-from-followed-producers)。

## 从哪里看代码

| 想了解的功能 | 入口 | 实现 |
| --- | --- | --- |
| 本地客户端怎样读取整个歌单 | [local_mcp.py](local_mcp.py) | [分页与缺失曲目处理](netease_mcp/library_tools.py) |
| 会话怎样保存在本机 | [server.py](server.py) | [会话选择](netease_mcp/netease_session.py) · [SQLite 存储](netease_mcp/persistence.py) |
| 怎样判断新作属于本周 | [weekly_releases.py](weekly_releases.py) | [作品扫描](release_watch.py) · [制作人筛选](netease_mcp/weekly_release_filter.py) |

## 本机数据与验证

- 每人使用自己的实例和账号。默认会话位于 `.local/session.sqlite3`，可用 `NETEASE_MCP_DATA_DIR` 指向其他本机目录。请保护数据库、真实 `.env`、审计日志和歌单导出。
- [netease_song_catalog](netease_song_catalog/) 是可单独复用的歌曲查询包，调用方提供请求方式。安装这个子包只提供查询库，完整本地服务从 `local_mcp.py` 启动。
- 在仓库根目录执行 `.\.venv\Scripts\python.exe -m unittest discover -s tests -q`。测试使用合成数据，真实账号连接需另行检查。非官方 Web 接口可能随平台和账号权限变化。

## 来源与许可

本地版基于 [Rainlxyl/netease-music-mcp-safe](https://github.com/Rainlxyl/netease-music-mcp-safe)，其上游为 [Vael-KY/netease-music-mcp](https://github.com/Vael-KY/netease-music-mcp)。上游代码沿用 [MIT 许可](LICENSE.upstream)，见[上游原说明](docs/README.upstream.md)。[部署后的 HTTP 连接文档](docs/CONNECT_CODEX.md)适用于远端服务。

本项目由社区独立维护。S4kuzy0 在本地版中的原创代码和修改采用 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE)。音乐、账号和平台内容沿用各自的权利与条款。
