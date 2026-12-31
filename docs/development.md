[← 返回首页](../README.md)　·　[使用指南](guide.md)　·　[贡献指南](../CONTRIBUTING.md)

# 开发与扩展

本仓库对应 Windows x64 的轻量版。普通用户只需要 [Windows ZIP](https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/download/v3.1.10/Heyu-v3.1.10-Windows-x64.zip)。源码已经包含动作片段、界面字体、本地地名索引和点击音效。开发者首次运行时需要另外准备语音模型与运行库。

## 从源码运行

准备 Windows 10 / 11 x64、Git 和 64 位 CPython 3.12，安装 Python 时保留 Tcl/Tk 组件。以下命令使用 PowerShell，直接调用虚拟环境的解释器，无需更改脚本执行策略。

```powershell
git clone https://github.com/jiangbei0624/Heyu-Desktop-Pet.git
Set-Location Heyu-Desktop-Pet
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-build.txt
& $py tools/setup_speech.py
& $py src/desktop_pet.py
```

同一个 Windows 桌面只会运行一个 V3.1 实例。调试时请先退出已运行的版本。开发版和发行版默认共用 `%LOCALAPPDATA%\HeyuSnowCourt`。

### 离线准备语音文件

`tools/setup_speech.py` 只在手动运行时下载。它先比对[固定清单](../tools/speech-lock.json)中的字节数及 SHA-256，再校验五个文件，最后写入 `src/speech/`。已安装且校验通过时不会重复下载。该目录若含不匹配的文件，请先另行备份。

网络不稳定时，可在另一台机器上下载 [SourceDeps-Speech-v3.1.10.zip](https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/download/v3.1.10/SourceDeps-Speech-v3.1.10.zip)，复制到项目根目录，使用本地归档。

```powershell
& $py tools/setup_speech.py --archive .\SourceDeps-Speech-v3.1.10.zip
```

Windows 发行包内已含上述文件，运行时不会调用安装脚本。组件版权声明位于 [src/licenses](../src/licenses)。

## 测试与打包

以下命令从仓库根目录运行，沿用上文的 `$py`。检测脚本使用 Python 断言，请保留默认解释器选项。

```powershell
& $py -B -m unittest discover -s tests
& $py -B build.py
& $py -B tools/verify_release.py "dist/鹤玉桌宠V3.1.10.exe"
& $py -B tools/share.py
```

- 依赖固定在 [requirements-build.txt](../requirements-build.txt)。`build.py` 使用 PyInstaller 生成独立 EXE，路径为 `dist/鹤玉桌宠V3.1.10.exe`。
- `verify_release.py` 对比应用模块、资源、动作帧格式和语音库。只对自己构建的可信程序使用此工具。
- `share.py` 在临时目录中解压并复核程序与许可文件，输出 `dist/Heyu-v3.1.10-Windows-x64.zip`。每次本地构建的字节可能不同，请为自己的构建重新计算校验值。

<details>
<summary>可选的语音、界面与交互复测</summary>

先运行单元测试与构建。下列语音样本由 Windows 的 Microsoft Huihui 本地语音合成，系统需要预装该语音。测试不使用真人录音。

```powershell
.\tests\sample_speech.ps1
& $py -B tests/verify_voice.py "dist/鹤玉桌宠V3.1.10.exe"
& $py -B tests/reminder_ui.py --dpi
```

请在未运行其他同系列实例的独立测试桌面上执行以下交互测试。第一个测试覆盖拖动、碰撞、睡眠、翻身与唤醒。第二个会联网查询一次杭州天气，并在临时用户目录中创建一分钟提醒。程序测试截图写入 `qa/`，不进入版本库。

```powershell
& $py -B tests/verify_exe.py "dist/鹤玉桌宠V3.1.10.exe" --sleep
& $py -B tests/verify_companion.py "dist/鹤玉桌宠V3.1.10.exe"
```

</details>

## 模块分工

| 要修改的内容 | 入口 |
| --- | --- |
| 窗口和消息 | [desktop_pet.py](../src/desktop_pet.py) 组织事件，[layer.py](../src/layer.py) 管理透明窗口，[tray.py](../src/tray.py) 管理托盘。 |
| 动作和显示 | [library.py](../src/library.py) 加载清单，[animation_pages.py](../src/animation_pages.py) 解码，[engine.py](../src/engine.py) 推进状态，[renderer.py](../src/renderer.py) 渲染帧。 |
| 拖动、回弹与入睡 | [gestures.py](../src/gestures.py) 处理手势，[physics.py](../src/physics.py) 和 [rebound.py](../src/rebound.py) 计算碰撞，[dreams.py](../src/dreams.py) 处理翻身衔接。 |
| 语音提醒 | [sidekey.py](../src/sidekey.py) 接收侧键，[voice_asr.py](../src/voice_asr.py) 离线转写，[voice_parse.py](../src/voice_parse.py) 解析命令，[memos.py](../src/memos.py) 持久化。 |
| 天气和提醒卡 | [weather.py](../src/weather.py) 处理天气，[win_network.py](../src/win_network.py) 负责网络，[memo_view.py](../src/memo_view.py) 实现备忘与到点提醒。 |

## 添加动作

准备一组同分辨率、相机位置固定的透明 PNG，按数字顺序命名，例如 `0001.png`、`0002.png`。每帧都要能看到角色。输出目录在源码模式下是 `src/actions/`，打包后是 EXE 同级的 `actions/`。

```powershell
& $py tools/add_action.py .\frames\hello .\src\actions hello "挥手示例" --fps 24
```

生成的 `hello.hya` 和 `hello.json` 要一起保留。重启桌宠后加载。扩展只支持原地姿态，加载器读取数据，不执行动作包脚本。标识符应避免与[内置动作](../src/assets/catalog.json)重名。如果脚底漂移，可用 `--foot X Y` 指定固定脚点，用 `--height H` 指定站立参考高度，单位为像素。

<details>
<summary>动画格式与制作素材边界</summary>

内置的 32 段 HY32 动画共 6,413 帧，使用短 AVIF 序列，有损编码颜色和透明通道。外部 HY31 动作使用逐帧 WebP。内置片段包含碰撞姿态、左右追蝶、翻身与动作收尾，面板只列出 15 个可选动作。

构建发行版直接使用仓库内的动画。原始 Blender 工程、未压缩 PNG 序列和历史工程未随仓库发布。`tools/pack_small.py` 的 `--old` 和 `--frames`、`tests/test_packets.py --full` 的 `HEYU_REFERENCE` 仅供持有对应原始工程时重新编码和像素对照。日常开发运行上面的单元测试即可。

</details>
