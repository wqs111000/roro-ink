# PW3 桌面天气

在 Roro Ink 设置里填写中文名或英文名，例如 `香港` 或 `Hong Kong`。有重名时可用逗号补充地区，例如 `Cambridge, MA`。Open-Meteo 地理编码返回多个结果时取第一个。清空城市后，桌面会提示设置城市，也会停止请求天气。 [Open-Meteo 地理编码接口](https://open-meteo.com/en/docs/geocoding-api)

桌面显示天气状况和取整后的摄氏温度。天气来自公开模型的当前条件。它适用于个人非商业用途，使用公开 HTTPS 接口，无需账号或密钥。天气数据由 Open-Meteo 提供并按 CC BY 4.0 授权，地点数据来自 GeoNames。 [当前天气字段](https://open-meteo.com/en/docs) · [使用范围](https://open-meteo.com/en/pricing) · [署名与许可](https://open-meteo.com/en/license)

首次更新向地理编码接口发送所填城市名，向天气接口发送匹配地点的坐标。成功后，`weather.json` 保存城市名、匹配坐标及天气样本。再次更新同一城市时复用坐标。请求使用设备的 `curl` 和 HTTPS 证书验证，单个请求最多等待 8 秒。首次更新最多有两个请求。

断网或请求失败时，桌面沿用最后一份匹配当前城市的有效缓存。天气样本超过两小时后会加上“过期”，新城市、缺失或损坏的缓存会显示“暂无数据”。天气时间以 API 返回的模型样本时间为准。缓存默认在 `/mnt/us/RoroInk/weather.json`，清空设置后可手动删除此文件来清除旧城市和坐标。

## 调用和验证

- `weather.fetch(dir, city)` 在工作子进程调用。调用方负责创建 `dir`。成功返回 `true`，失败返回 `nil` 和原因代码 `city`、`geocoding`、`forecast` 或 `cache`。天气代码由 Open-Meteo 提供，未识别的代码显示“未知”。 [Open-Meteo 天气代码](https://open-meteo.com/en/docs#weather_variable_documentation)
- `weather.label(dir, city)` 只读取本地文件，可直接在桌面绘制时调用。同一城市自动刷新可间隔约一小时。
- 在项目根目录运行 `python -B scripts/check_weather.py`。测试需要 Python 的 `lupa` 包和 KOReader 的 `common/dkjson.lua`。可用 `--koreader-dir` 指向解包的 KOReader 目录。测试用真实 LuaJIT 和 KOReader JSON，模拟 HTTPS 响应，并检查缓存更新、离线、城市切换、异常和过期显示。
