"""Prepare a small allow-listed distribution for GitHub Releases. No user profile access."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

base = Path(__file__).resolve().parents[1]
out = base / "dist"
exe = base / "dist" / "鹤玉桌宠V3.1.10.exe"
dst = out / "Heyu-v3.1.10-Windows-x64.zip"
src = base / "src"


def digest(p):
    with p.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


expected = digest(exe)
intro = r"""鹤玉桌宠   /   V3.1.10   ·   轻量试用

欢迎来试试鹤玉！这是《星布谷地》的非官方同人桌宠，供个人体验。

如何开始
  1. 在 Windows 10 或 11 的 x64 电脑上，右键 ZIP 文件，选择「全部解压」。
  2. 打开解压后的文件夹，双击「鹤玉桌宠V3.1.10.exe」，稍等片刻。
     所有动作和离线普通话模型都已打包，无需安装 Python 或 Blender。
     首次运行请留出几秒钟。如果已经开着旧版，请先右键鹤玉并选择「退出」。
  3. 单击鹤玉看随机动作，拖着她松手试试回弹。滚动鼠标滚轮可以调大小。
     右键鹤玉打开面板，里面可以选动作、设置提醒、查天气或退出。

试试一分钟提醒
  右键鹤玉，点「备忘提醒」，写下「喝水」，点「1 分钟后」和「保存备忘」。
  你可以关掉备忘窗口。保持桌宠运行，等鹤玉挥手叫你，点「标记完成」。

试试语音
  鼠标侧键 5 默认用于语音，运行期间会占用通常的“前进”键。
  如果不想占用侧键，右键打开面板，在底部选「关」，仍可点击「语音提醒」。
  按一下侧键或点「语音提醒」，等提示出现后说「十分钟后提醒我喝水」。
  默认会自动保存明确的提醒。请核对识别结果，必要时点「修改」或「撤销」。
  麦克风仅在主动录入时开启。语音在本机识别，不上传或保存录音。查天气才需要联网。

结束试用
  右键鹤玉或系统托盘里的鹤玉图标，点「退出」。不想继续使用时，可移除解压的文件夹。
  备忘和偏好保存在本机 %LOCALAPPDATA%\HeyuSnowCourt，退出后仍保留。
  这个目录由 V3.1 系列共用，清理前请先备份要保留的备忘。

这个版本没有代码签名，仅在确认文件来源可信后使用。如遇拦截，请保留系统防护，
如需反馈，请先遮住截图中的私人信息，再到项目的 Issues 页面提交。
https://github.com/jiangbei0624/Heyu-Desktop-Pet/issues
详细用法和组件来源见「说明与许可」文件夹。"""


def text_bytes(s):
    return (s.replace("\r\n", "\n").strip() + "\n").replace("\n", "\r\n").encode("utf-8-sig")


docs = (base / "使用说明.txt").read_text(encoding="utf-8-sig")
files = {
    "先读我.txt": text_bytes(intro),
    "说明与许可/完整使用说明.txt": text_bytes(docs),
    "说明与许可/NOTICE.txt": (src / "NOTICE.txt").read_bytes(),
    "说明与许可/LICENSE.txt": (src / "LICENSE").read_bytes(),
    "说明与许可/SHA256.txt": (expected + "  " + exe.name + "\r\n").encode("utf8"),
}
for name in (
    "AreaCity",
    "Click",
    "ONNXRuntime",
    "ONNXRuntimeNotices",
    "Pillow",
    "PyInstaller",
    "Python",
    "ResourceHanRounded",
    "Zipformer-CTC",
    "Sherpa-ONNX",
    "SileroVAD",
    "Tcl",
    "Tk",
):
    p = src / "licenses" / (name + ".txt")
    files["说明与许可/licenses/" + p.name] = p.read_bytes()
assert len(files) == 18
for path, body in files.items():
    assert path.endswith(".txt") and all(x not in path for x in ("..", ":", "\\"))
    for t in (os.environ["USERPROFILE"], str(base)):
        assert t.encode() not in body
out.mkdir(exist_ok=True)
(base / "qa").mkdir(exist_ok=True)
with TemporaryDirectory(dir=base / "qa", prefix="release_") as scratch:
    tmp = Path(scratch) / "试用包.zip"
    with ZipFile(tmp, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("先读我.txt", files["先读我.txt"])
        z.write(exe, arcname=exe.name, compress_type=ZIP_STORED)
        for name, data in files.items():
            if name != "先读我.txt":
                z.writestr(name, data)
    folder = Path(scratch) / "解压测试目录"
    with ZipFile(tmp) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == set(files) | {exe.name}
        assert len(z.namelist()) == len(files) + 1
        z.extractall(folder)
    assert all((folder / name).read_bytes() == body for name, body in files.items())
    copy = folder / exe.name
    assert digest(copy) == expected
    assert "鹤玉桌宠V3.1.10.exe" in (folder / "先读我.txt").read_text("utf-8-sig")
    subprocess.run(
        [sys.executable, "-B", str(base / "tools" / "verify_release.py"), str(copy)],
        check=True,
        timeout=60,
    )
    assert tmp.stat().st_size < 100 * 1024 * 1024
    tmp.replace(dst)
print(
    "Verified ZIP: 1 exe +",
    len(files),
    "text files.",
    dst,
    dst.stat().st_size,
    "bytes",
    round(dst.stat().st_size / 1024**2, 2),
    "MiB",
)
print("ZIP SHA256", digest(dst))
