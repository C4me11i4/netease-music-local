# NetEase Music Local MCP

[简体中文](README.md) · **English**

Connect a local MCP client to your NetEase Cloud Music library. Read your liked songs in playlist order, or check a set of recommendations against **your entire liked playlist** to find songs you haven't liked yet.

[Local setup](docs/LOCAL.md) · [Preview this week's releases](#preview-this-weeks-releases) · [Documentation and source guide](docs/) · [Security](SECURITY.md)

The local server uses stdio and starts with library writes disabled. Your session stays on your computer. Queries contact NetEase Cloud Music. Use the official client for playback and downloads.

## Connect a local client

Use Python 3.13. These PowerShell commands install the local server's dependencies from the [Windows lock file](requirements-local.lock.txt).

```powershell
git clone https://github.com/S4kuzy0/netease-music-local.git
Set-Location netease-music-local
py -V:3.13 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$server = (Resolve-Path .\local_mcp.py).Path
& $python -m pip install -r requirements-local.lock.txt
codex mcp add netease-music-local -- $python -B -u $server
```

On other platforms, install [requirements-local.txt](requirements-local.txt) in a Python 3.13 virtual environment. For other MCP clients, select **stdio**, set the command to the absolute path of the virtual environment's Python executable, and pass `-B`, `-u` and the absolute path to [local_mcp.py](local_mcp.py), in that order. For large playlists, try a startup timeout of 30 seconds and a tool timeout of 180 seconds.

## Read your liked songs

1. Call `get_netease_login_status`. If you need to sign in, call `start_netease_qr_login` and open the returned `login_url` on the same computer. Scan the code with your NetEase Cloud Music app and complete the official verification. The link expires after ten minutes. Restarting the server also ends any unfinished sign-in attempt.
2. Call `get_liked_songs` with `limit=100` and `offset=0`. Compare `pagination.selected` with `pagination.found`. Songs without details keep their place in the list with `found=false`. Their IDs also appear in `missing_song_ids`.
3. While `has_next` is true, continue from `next_offset`. A page holds up to 500 positions. **Only combine pages with the same `snapshot_id`.** Start again if the playlist changes while you read it. Playlist order alone cannot establish exactly when you liked a song.

Try this read-only request in your client.

> Show the first 20 songs and artists on the first page of my liked playlist. Mark any missing entries. Then use check_liked_song_ids on the candidate IDs I provide and return only the songs I haven't liked.

`check_liked_song_ids` accepts 1 to 500 IDs per call and checks beyond the first page. For another playlist, find its ID with `list_my_playlists` and page through it with `get_playlist_songs`. You can also search for songs and view daily recommendations and listening history.

## Enable library changes

Append `--library-writes` after the script path in the MCP launch arguments, or set `NETEASE_MCP_ENABLE_WRITES=true` for the server process. Reconnect to manage your playlists, liked songs, saved albums and playlists, and followed artists. New playlists are private by default. The server logs writes for auditing. Deleting a playlist permanently retires its ID. See [library operations and undo limits](docs/LOCAL.md#music-library-writes).

## Preview this week's releases

[weekly_releases.py](weekly_releases.py) runs independently and uses the same local session. Start with a read-only preview from the repository root.

```powershell
.\.venv\Scripts\python.exe -X utf8 -B weekly_releases.py --preview
```

The script uses Monday through Sunday in Beijing time, checks credits for producers you follow and skips uncertain matches. **Running the script without arguments syncs a playlist.** This runs independently of the MCP write setting. Replace `--preview` with `--once` only when you want to create or update the week's private playlist in your account. The [monitoring guide](docs/LOCAL.md#sync-weekly-releases-from-followed-producers) covers starting at Windows sign-in, pausing and resuming.

## Find the implementation

| Question | Entry point | Implementation |
| --- | --- | --- |
| How does the client read a whole playlist? | [local_mcp.py](local_mcp.py) | [Pagination and missing tracks](netease_mcp/library_tools.py) |
| Where is a session stored? | [server.py](server.py) | [Session selection](netease_mcp/netease_session.py) · [SQLite storage](netease_mcp/persistence.py) |
| Which releases qualify this week? | [weekly_releases.py](weekly_releases.py) | [Feed scanning](release_watch.py) · [Producer filtering](netease_mcp/weekly_release_filter.py) |

## Local data and verification

- Use a separate instance and account for each person. Sessions default to `.local/session.sqlite3`. Set `NETEASE_MCP_DATA_DIR` to choose another local directory. Protect the database, your real `.env`, audit logs and playlist exports.
- [netease_song_catalog](netease_song_catalog/) is a standalone query package. The caller supplies the request transport. Installing the package gives you the query library. Start the full local service with `local_mcp.py`.
- Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -q` from the repository root. Tests use synthetic data. Verify live account access separately. Unofficial web interfaces may change with the platform or account permissions.

## Credits and license

This edition builds on [Rainlxyl/netease-music-mcp-safe](https://github.com/Rainlxyl/netease-music-mcp-safe), which in turn builds on [Vael-KY/netease-music-mcp](https://github.com/Vael-KY/netease-music-mcp). Upstream code retains its [MIT license](LICENSE.upstream). See the [upstream README](docs/README.upstream.md) for details. The [HTTP connection guide](docs/CONNECT_CODEX.md) applies to a hosted server.

This is an independently maintained community project. S4kuzy0's original code and changes in the local edition use [MIT + NO CLAUDE (MITNC-1.0)](LICENSE). Music, accounts and platform content remain subject to their respective rights and terms.
