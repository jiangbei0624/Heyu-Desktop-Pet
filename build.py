"""Build the Windows app using the bundled stream files. No renderer needed."""

import json
import os
import shutil
import subprocess as sp
import sys
from pathlib import Path

base = Path(__file__).resolve().parent
os.chdir(base)
assets = base / "src" / "assets"
meta = json.loads((assets / "catalog.json").read_text("utf8"))
test = "--partial" in sys.argv
name = "鹤玉桌宠V3.1.10" if not test else "HeyuTest31"
speech = base / "src" / "speech"
assert all(
    (speech / f).is_file()
    for f in (
        "model.int8.onnx",
        "tokens.txt",
        "silero_vad.onnx",
        "sherpa-onnx-c-api.dll",
        "onnxruntime.dll",
    )
), "Missing speech components. Run python tools/setup_speech.py before building."
work = base / "build" / ("test" if test else "release-filtered")
work.mkdir(parents=True, exist_ok=True)
out = work / "dist" if test else base / "dist"
if test:
    original = assets
    assets = work / "assets"
    assets.mkdir(exist_ok=True)
    keys = {f.stem for f in original.glob("*.hya")}
    meta["actions"] = [
        c
        for c in meta["actions"]
        if c["key"] in keys and (not c.get("after") or c["after"] in keys)
    ]
    meta["support"] = [k for k in meta["support"] if k in keys]
    meta["variants"] = {
        k: v for k, v in meta.get("variants", {}).items() if k in keys and v in keys
    }
    (assets / "catalog.json").write_text(json.dumps(meta, ensure_ascii=False), "utf8")
    for p in [original / "heyu.ico", original / "thoughts.json", *original.glob("*.hya")]:
        shutil.copyfile(p, assets / p.name)
else:
    assert all(
        (assets / (k + ".hya")).is_file()
        for k in [c["key"] for c in meta["actions"]]
        + meta["support"]
        + list(meta["variants"].values())
    )
    assert len(meta["actions"]) == 15
os.environ["PYINSTALLER_CONFIG_DIR"] = str(work / "pyi-cache")
# The C API has an implicit dependency on ONNX Runtime. PyInstaller normally
# collects that same 17 MiB DLL into both the root and speech/. The host
# explicitly loads speech/onnxruntime.dll before the ASR DLL in voice_asr.py.
spec = work / (name + ".spec")
src = base / "src"
datas = [
    (str(directory), kind)
    for directory, kind in (
        (assets, "assets"),
        (src / "speech", "speech"),
        (src / "fonts", "fonts"),
        (src / "sounds", "sounds"),
        (src / "licenses", "licenses"),
        (src / "NOTICE.txt", "."),
        (src / "LICENSE", "."),
    )
]
spec.write_text(
    f"""# -*- coding: utf-8 -*-
from pathlib import Path
a=Analysis([{str(src / "desktop_pet.py")!r}],pathex=[],binaries=[],datas={datas!r},
    hiddenimports=['PIL.AvifImagePlugin','PIL.WebPImagePlugin'],hookspath=[],
    hooksconfig={{}},runtime_hooks=[],excludes=['numpy','pandas','scipy','IPython','matplotlib','cv2','PySide6','PyQt5','pytest','onnx','fontTools'],
    noarchive=False,optimize=0)
ort=[(n,p) for n,p,t in a.binaries+a.datas if Path(n).name.lower()=='onnxruntime.dll']
assert any(Path(n).as_posix().lower()=='speech/onnxruntime.dll' for n,p in ort),ort
for n,p in ort:
    if n.lower()=='onnxruntime.dll':
        assert Path(p).read_bytes()==Path({str(speech / "onnxruntime.dll")!r}).read_bytes()
a.binaries=[v for v in a.binaries if v[0].lower()!='onnxruntime.dll']
a.datas=[v for v in a.datas if v[0].lower()!='onnxruntime.dll']
# The neural model is dominated by small integer matrices. Filtered DEFLATE
# stores the same bytes in fewer blocks. Use the regular PyInstaller format
# and bootloader. The override lives only in this packaging process.
from PyInstaller.archive.writers import CArchiveWriter
import zlib
standard_file=CArchiveWriter._write_file
def compressed_file(self,out_fp,src_name,dest_name,typecode,compress=False):
    if not compress or Path(dest_name).as_posix()!='speech/model.int8.onnx':
        return standard_file(self,out_fp,src_name,dest_name,typecode,compress)
    offset=out_fp.tell()
    raw=Path(src_name).read_bytes()
    codec=zlib.compressobj(9,zlib.DEFLATED,15,9,zlib.Z_FILTERED)
    payload=codec.compress(raw)+codec.flush()
    assert zlib.decompress(payload)==raw
    out_fp.write(payload)
    return offset,len(payload),len(raw),1,typecode,dest_name

CArchiveWriter._write_file=compressed_file
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],name={name!r},debug=False,bootloader_ignore_signals=False,strip=False,upx=False,
    console=False,version={str(base / "tools" / "version.txt")!r},icon=[{str(assets / "heyu.ico")!r}])
""",
    encoding="utf8",
)
sp.run(
    [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        str(out),
        "--workpath",
        str(work / "obj"),
        str(spec),
    ],
    check=True,
)
exe = out / (name + ".exe")
print("Compiled", exe, round(exe.stat().st_size / 2**20, 2), "MiB", flush=True)
