# Roro Ink

面向 Kindle Paperwhite 3 的 KOReader 桌面插件。首页显示分钟时钟、本地天气和 [3D & Robotics Insights](https://wqs111000.github.io/3d-robotics-insights/ink/) 技术刊。设备可通过 Wi-Fi 直接更新，已缓存的文章可以离线阅读。

**当前版本 0.3.3，私有评审中。** 暂未授权公开分发。开发环境为 PW3 竖屏 1072 × 1448、KOReader 2026.07.1。其他机型尚未验证。

## 安装与使用

1. 在已能运行 KOReader 的设备上退出应用，备份已有同名插件。
2. 把 [roroink.koplugin](device/roroink.koplugin) 整个目录复制到 Kindle 的 `koreader/plugins/` 下。确认文件层级为 `koreader/plugins/roroink.koplugin/main.lua`。
3. 竖屏启动 KOReader，进入文件管理器。若未自动显示，打开工具菜单中的「Roro Ink · 技术观察 → 打开独立桌面」。
4. 连接 Wi-Fi，点「联网同步」下载最新一期。点天气行设置城市，留空可关闭天气。联网功能使用设备上的 curl 和 HTTPS 证书。

点大时钟切换桌钟和省电模式。桌钟模式会增加耗电。右下角可以返回 KOReader。从系统冷启动自动进入桌面尚未实现。详见[使用与回退](docs/desktop.md)和[天气服务说明](docs/weather.md)。

## 数据与隐私

- 设备上的 `RoroInk/` 保存期刊、天气缓存和运行状态。城市查询和天气数据请求使用 Open-Meteo。未随仓库分发地点、期刊正文、设备日志、密钥或 KOReader 安装文件。
- [家庭读数](docs/home.md)、本机工作台和 PDF 构建属于可选工具。使用 `python trial_server.py --live` 在本机回环地址预览，默认端口 8765。此服务没有用户认证，请勿暴露到公网。
- [早期设计](docs/plan.md) 保留了原型阶段的范围。设备端插件可独立使用。

## 测试

Python 3.10 或更新版本可在项目根目录运行下列标准库测试。书刊用例会在临时目录生成合成数据。

```sh
python -B -m unittest -q
```

专项测试需要安装带 LuaJIT 2.1 的 Python 包 `lupa`。除帧比对测试外，还需把 KOReader 2026.07.1 程序目录放在 `private/installer/PW3-2026.07.1/koreader/`，其中应有 frontend、plugins 和 common。以下命令均可离线运行。

```sh
python -B scripts/check_plugin.py
python -B scripts/check_library.py
python -B scripts/check_weather.py
python -B scripts/check_clock.py
python -B scripts/check_live_probe.py
```

## 评审范围

旧版在真机验证过桌面显示、跨分钟刷新、文章阅读和返回。0.3.3 已通过模拟休眠测试和设备离屏测试，超过 15 分钟的前台持续刷新及长期耗电仍需实测。本文档不包含系统固件修改步骤。
