<p align="center">
  <img src="docs/media/heyu.jpg" alt="雪庭闲记 · 鹤玉桌宠。红梅与雪山之间，鹤玉正向你挥手。" width="100%">
</p>

<p align="center">
  <strong>《星布谷地》鹤玉的非官方同人桌宠</strong><br>
  15 个互动动作 · 离线普通话提醒 · 三日天气 · Windows 10 / 11
</p>

<p align="center">
  <a href="https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/download/v3.1.10/Heyu-v3.1.10-Windows-x64.zip"><img src="docs/media/download.svg" alt="下载 Windows x64 免安装版 v3.1.10，98.26 MiB" width="344"></a>
</p>

<p align="center">
  <a href="https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/latest">版本与校验值</a>　·　<a href="docs/guide.md">使用指南</a>　·　<a href="docs/development.md">开发与扩展</a>　·　<a href="https://github.com/jiangbei0624/Heyu-Desktop-Pet/issues/new/choose">反馈问题</a>　·　<a href="README.en.md">English</a>
</p>

<p align="center">
  <img src="docs/media/sneak.webp" alt="鹤玉悄悄往左右挪步" width="32%"/>
  <img src="docs/media/tea.webp" alt="鹤玉变出椅子，晃着小短腿喝茶" width="32%"/>
  <img src="docs/media/dream.webp" alt="鹤玉变出枕头，抱着星星入睡、翻身和起床" width="32%"/>
</p>

## 第一次见面

1. 下载 **[Windows 免安装包](https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/download/v3.1.10/Heyu-v3.1.10-Windows-x64.zip)**，右键选择「全部解压」。语音模型已经装在里面。
2. 双击 `鹤玉桌宠V3.1.10.exe`，等她挥手。已经在用旧版的话，先右键鹤玉，点「退出」。
3. **单击**看随机动作，**右键**点名想看的动作，**滚轮**调整大小。试试拖起她，朝屏幕边缘轻轻一甩。

> 适用于 Windows 10 / 11 x64，无需安装 Python 或 Blender。程序尚未签名，请从本仓库的 [Releases](https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases) 获取，并按[说明校验文件](docs/guide.md#校验下载)。

## 她会做什么

| 你做的事 | 鹤玉的反应 |
| --- | --- |
| 留她自己玩 | 偶尔侧着眼睛偷偷挪步。只有追蝴蝶时，她才会跑起来。 |
| 拖起来再松手 | 先慌张地挥手蹬腿。撞上桌面边缘会反弹，眼冒金星后踉跄跌坐，再慢慢爬起。 |
| 五分钟没理她 | 变出枕头，抱着星星入睡。她会翻身，等你单击叫醒。入睡时间可以改。 |
| 右键选「查天气」 | 输入城市、区县或拼音，查看体感温度、降水概率和三日预报。 |
| 右键选「备忘提醒」 | 写一条便签，或约好时间让她来提醒。到点后还可以再等五分钟。 |

[查看全部 15 个动作和右键面板 →](docs/guide.md#动作图鉴)

## 试着说一句

> “今天下午三点半提醒我去图书馆取书。”

按一下鼠标**侧键 5**，等听取卡出现再说话。说完停顿约一秒，看看她记下的时间和事情。没有侧键也可以右键选「语音提醒」。

<p align="center">
  <img width="32%" src="docs/media/listen.png" alt="听取指令，显示麦克风状态与计时"/>
  <img width="32%" src="docs/media/saved.png" alt="已保存提醒，可以撤销或修改"/>
  <img width="32%" src="docs/media/reminder.png" alt="到点挥手，可以延后五分钟或标记完成"/>
</p>

- **怕记错时间？** 关掉面板底部的「自动保存」，每次先确认。当前支持单次提醒，到点时需保持程序运行。
- **侧键还要用来翻页？** 在面板底部换成侧键 4 或选「关」。选中的侧键会在桌宠运行时被占用。
- **想离线用？** 动作、语音识别和备忘都在本机运行。查天气才联网，录音不落盘。详见[数据与隐私](docs/guide.md#数据与隐私)。

## 给开发者

动画从 Blender 预渲染，Windows 端按需解码透明帧。15 个可点动作和过渡、碰撞、睡眠等片段合计 **32 段、6,413 帧**。新动作可以用透明 PNG 序列制作，无需修改主程序。

| 想做什么 | 从这里开始 |
| --- | --- |
| 运行源码、打包 EXE | [Windows 构建指南](docs/development.md) |
| 让鹤玉学一个新动作 | [动作扩展教程](docs/development.md#添加动作) · [动作目录](src/assets/catalog.json) |
| 改气泡、碰撞或语音解析 | [台词](src/assets/dialogue.json) · [回弹](src/rebound.py) · [时间解析](src/voice_parse.py) |
| 提交修复、了解版本差异 | [贡献指南](CONTRIBUTING.md) · [更新记录](CHANGELOG.md) |

## 致谢与使用范围

本项目是个人同人作品，与游戏官方无关联。角色及原作相关权益归相应权利人所有。仓库提供桌宠源码与运行所需的动画数据，不包含游戏文件、原始录屏或 Blender 工程。

窗口与输入实现沿用参考 [DeepSeek Whale Pet](https://github.com/chenthreegold/deepseek-whale-pet) 的早期版本，保留[上游 MIT 许可](src/LICENSE)。该许可不涵盖角色美术。感谢 [Kenney](https://kenney.nl/assets/interface-sounds) 的音效、[资源圆体](https://github.com/CyanoHao/Resource-Han-Rounded)、[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 和 [Open-Meteo](https://open-meteo.com/) 等项目。详见[来源与许可](src/NOTICE.txt)。
