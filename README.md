# Roro Ink

面向 Kindle Paperwhite 3 的 KOReader 桌面插件。首页显示分钟时钟、本地天气和 [3D & Robotics Insights](https://wqs111000.github.io/3d-robotics-insights/ink/) 技术刊。设备可通过 Wi-Fi 直接更新，已缓存的文章可以离线阅读。

**当前版本 0.5.1。** 已验证环境为 PW3 竖屏 1072 × 1448、KOReader 2026.07.1。

## 0.5.1 功能

- 大时钟和本地天气位于首页顶部。「继续阅读」回到最近从桌面打开的书或长文，「我的书」浏览本地书籍。
- 技术观察在首页显示最多四篇，深度报告有独立目录。下载后的全文交给 KOReader 分页并保存进度。
- 自动前光按设备本地时间运行。白天 07:00 至 18:00 关闭，夜间使用 3 档。休眠时暂停定时，唤醒时应用当前时段。
- 相册入口和轮播已移除。设备上已有的图片仍可通过 KOReader 文件管理器访问。

## 安装与使用

1. 在已能运行 KOReader 的设备上退出应用，备份已有同名插件。
2. 把 [roroink.koplugin](device/roroink.koplugin) 整个目录复制到 Kindle 的 `koreader/plugins/` 下。确认文件层级为 `koreader/plugins/roroink.koplugin/main.lua`。
3. 竖屏启动 KOReader，进入文件管理器。若未自动显示，打开工具菜单中的「Roro Ink · 技术观察 → 打开独立桌面」。
4. 连接 Wi-Fi，点「联网同步」下载最新一期技术观察全文和已公开的深度报告。点期号看完整目录，点「深度报告」浏览报告。点天气行设置城市，留空可关闭天气。联网功能使用设备上的 curl 和 HTTPS 证书。

「我的书」读取 documents 和 RoroInk/Books 中支持的本地文件。「继续阅读」返回上次从桌面打开的书或长文。

点左侧时钟切换桌钟和省电模式。桌钟模式会增加耗电。右下角可以返回 KOReader。从系统冷启动自动进入桌面尚未实现。详见[使用与回退](docs/desktop.md)和[天气服务说明](docs/weather.md)。

## 数据与隐私

- 设备上的 `RoroInk/` 保存期刊、天气缓存和运行状态。城市查询和天气数据请求使用 Open-Meteo。未随仓库分发地点、期刊正文、设备日志、密钥或 KOReader 安装文件。
- [家庭读数](docs/home.md)、本机工作台和 PDF 构建属于可选工具。使用 `python trial_server.py --live` 在本机回环地址预览，默认端口 8765。此服务没有用户认证，请勿暴露到公网。
- [早期设计](docs/plan.md) 保留了原型阶段的范围。设备端插件可独立使用。

## 许可证

本仓库代码采用 [GNU AGPL 3.0](LICENSE)，与其运行环境 [KOReader](https://github.com/koreader/koreader) 使用同一许可证。上游文章、天气数据和 KOReader 各自适用其原有条款。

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

可选的全文验证需要在 `.trial/feed/` 预先准备公开站点导出的 `ink/`、`observations/`、`reports/` 镜像。运行 `python -B scripts/check_full.py` 会验证正文、缓存保留和报告目录，并在 `.trial/books040/` 生成离线预置数据。再运行 `python -B scripts/check_preview.py` 可离屏生成首页、报告和往期预览，需额外安装 Pillow，并使用上述 KOReader 目录中的字体。

## 评审范围

0.5.1 已在一台 PW3 安装并校验插件文件，设备离屏测试覆盖首页点击、本期目录、续读入口、报告及往期翻页。本地模拟覆盖 07:00、18:00、休眠唤醒和关闭前光计划。跨时段亮度、连续前台刷新、长期耗电，以及新版前台触控仍需实机验收。
