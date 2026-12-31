"""Compare bundled user-facing files in the single-file build to release sources."""

import hashlib
import json
import marshal
import sys
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

base = Path(__file__).resolve().parents[1]
exe = Path(sys.argv[1]).resolve()
reader = CArchiveReader(str(exe))
names = {k.replace(chr(92), "/"): k for k in reader.toc}
source = base / "src"
# Check a trusted local build using the same CPython as build.py. Compare
# code objects only. This verifier does not execute the archived modules.
modules = reader.open_embedded_archive("PYZ.pyz")
checked = []
for path in sorted(source.glob("*.py")):
    key = path.stem
    if key == "desktop_pet":
        code = marshal.loads(reader.extract(names[key]))
    else:
        code = modules.extract(key)
    assert code == compile(path.read_bytes(), code.co_filename, "exec", dont_inherit=True), (
        path.name
    )
    checked.append(key)
print(len(checked), "application modules matched")
keys = 0
for item in source.rglob("*"):
    if (
        item.is_file()
        and item.suffix in [".hya", ".wav", ".json", ".ico", ".txt", ".dll", ".onnx", ".ttf", ""]
        and "__pycache__" not in item.parts
    ):
        name = item.relative_to(source).as_posix()
        data = reader.extract(names[name])
        assert data == item.read_bytes(), name
        keys += 1
catalog = json.loads(reader.extract(names["assets/catalog.json"]))
assert len(catalog["actions"]) == 15
expected = (
    {a["key"] for a in catalog["actions"]}
    | set(catalog["support"])
    | set(catalog["variants"].values())
)
assert len(expected) == 32
assert {Path(n).stem for n in names if n.endswith(".hya")} == expected
assert not any(n.endswith((".mp4", ".blend", ".png", "state_v31.json")) for n in names)
assert "onnxruntime.dll" not in names and "speech/onnxruntime.dll" in names
assert "fonts/HeyuTrialRounded-Bold.ttf" in names
assert all(reader.extract(names[k]).startswith(b"HY32") for k in names if k.endswith(".hya"))
assert not any(
    "memos_v1" in k or "voice_v1" in k or "weather_v1" in k or "pet_state_v31" in k
    or Path(k).is_absolute() or ".." in Path(k).parts for k in names
)
print(keys, "resources verified against the shipped executable")
print(", ".join(c["title"] for c in catalog["actions"]))
print("SHA256", hashlib.sha256(exe.read_bytes()).hexdigest())
