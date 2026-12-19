# 家庭页数据接入

`home_feed.py` 在 Windows 或 NAS 的采集进程中读取 Home Assistant。仅请求明确填入的温度和湿度 `sensor.*` 实体，每种最多一个。采集使用指定实体的 `GET /api/states/<entity_id>`，并核对返回的实体编号、设备类别和单位。[Home Assistant REST API](https://developers.home-assistant.io/docs/api/rest/)

## 配置与运行

在项目根目录用 PowerShell 7 配置本次采集进程的环境变量。将示例根地址和实体编号换成你明确授权展示的实际值。只接入一种读数时，省略另一种实体变量。若 Home Assistant 提供可信的 HTTPS 根地址，使用该地址。HTTP 会以明文传输访问令牌，仅适用于你信任的隔离家庭网络。采集器直接访问所填地址并拒绝重定向。

```powershell
$env:RORO_INK_HA_URL = 'https://ha.example.invalid:8123'
$env:RORO_INK_HA_TEMPERATURE = 'sensor.example_temperature'
$env:RORO_INK_HA_HUMIDITY = 'sensor.example_humidity'
$env:RORO_INK_HA_TOKEN = Read-Host 'Home Assistant 访问令牌' -MaskInput
python home_feed.py
```

需要定时采集时，用 `python home_feed.py --watch` 代替最后一行。它立即采集一次，再每五分钟采集一次。在同一个项目目录运行一个采集进程，按 `Ctrl+C` 停止。结束后可用 `Remove-Item Env:RORO_INK_HA_TOKEN` 清除当前 PowerShell 会话中的令牌。

单次执行成功退出码为 `0`。部分请求失败或快照写入失败时返回 `1`。配置缺失或无效时返回 `2`。

## 快照与状态

采集器将快照原子写入 `private/home.json`。快照只保留展示读数、时间和用于判断过期的记录。看板使用 `read_home()` 读取本地快照。快照缺失或损坏时，返回空列表。

- `ok` 表示读数仍在有效期内。遇到一次读取失败时，最近读数可继续显示原时间。
- `stale` 表示连续两次采集失败，或最近有效读数已过去十分钟。页面保留最后的读数及时间。
- `unknown` 表示从未取得有效读数，或 Home Assistant 明确报告 `unknown` 或 `unavailable`。

`updated` 是采集器最后成功取得有效读数的 UTC 时间。快照单独保留 Home Assistant 的 `last_changed`，即实体状态最后变化时间。[Home Assistant 状态对象](https://www.home-assistant.io/docs/configuration/state_object/)

撤回时停止采集器、清除其环境变量并移除 `private/home.json`。如果发放了专用令牌，可在 Home Assistant 撤销该令牌。
