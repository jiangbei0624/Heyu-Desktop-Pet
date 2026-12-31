"""Fetch or import a pinned Windows speech runtime. The app never runs this script."""
import argparse
import hashlib
import json
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "src" / "speech"
LOCK = json.loads(Path(__file__).with_name("speech-lock.json").read_text("utf-8"))
URL = (
    "https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/download/v3.1.10/"
    + LOCK["package"]
)


def check(path, size, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def ready(folder):
    return not folder.is_symlink() and all(
        check(folder / name, size, digest)
        for name, (size, digest) in LOCK["files"].items()
    )


def download(target):
    request = urllib.request.Request(URL, headers={"User-Agent": "Heyu-source-setup"})
    print("正在下载离线语音组件…", flush=True)
    with urllib.request.urlopen(request, timeout=120) as src, target.open("xb") as out:
        if not src.geturl().startswith("https://"):
            raise ValueError("需要 HTTPS 下载地址")
        while data := src.read(1024 * 256):
            if out.tell() + len(data) > LOCK["size"]:
                raise ValueError("下载大小超出预期")
            out.write(data)


def install(archive=None, dest=DEST):
    if ready(dest):
        print("5 个离线语音文件均已通过校验。")
        return
    if dest.is_symlink() or (dest.exists() and (not dest.is_dir() or any(dest.iterdir()))):
        raise ValueError(f"{dest} 内已有不匹配的文件。请先将该目录移到别处备份。")
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".speech-") as td:
        scratch = Path(td)
        if archive is None:
            archive = scratch / LOCK["package"]
            download(archive)
        if not check(archive, LOCK["size"], LOCK["sha256"]):
            raise ValueError("语音包的长度或 SHA-256 不匹配，请重新下载。")
        pending = scratch / "speech"
        pending.mkdir()
        with zipfile.ZipFile(archive) as z:
            for name, (size, _) in LOCK["files"].items():
                if Path(name).name != name:
                    raise ValueError("文件名无效")
                entry = z.getinfo("speech/" + name)
                if entry.file_size != size:
                    raise ValueError("文件长度不匹配")
                with z.open(entry) as src, (pending / name).open("xb") as out:
                    shutil.copyfileobj(src, out)
        if not ready(pending):
            raise ValueError("语音文件 SHA-256 校验失败。")
        if dest.exists():
            dest.rmdir()  # Empty directory only.
        pending.rename(dest)
    print("已安装并校验本地语音组件。")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, help="从本地 SourceDeps-Speech ZIP 离线安装")
    args = p.parse_args()
    try:
        install(args.archive)
    except (ValueError, OSError, zipfile.BadZipFile, KeyError) as exc:
        raise SystemExit(f"{exc}\n可从 {URL} 手动下载，再用 --archive 指定文件。") from None
