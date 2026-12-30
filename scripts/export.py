"""Package the lab source and synthetic evidence locally. Never include credentials."""

from common import ROOT, LAB, secret
import json, zipfile, hashlib
from pathlib import Path
import os


def include(p):
    if not p.is_file() or p.is_symlink():
        return False
    if any(
        part in {"node_modules", "dist", "__pycache__", "out"} or part.startswith(".")
        for part in p.parts
    ):
        return False
    if p.parts[0] == "results":
        return p.suffix in {
            ".json",
            ".csv",
            ".gz",
            ".md",
            ".svg",
            ".html",
            ".png",
            ".jsonl",
            ".log",
        }
    return p.name == "Dockerfile" or p.suffix in {
        ".go",
        ".sum",
        ".mod",
        ".sql",
        ".py",
        ".yaml",
        ".md",
        ".tsx",
        ".ts",
        ".css",
        ".mjs",
        ".js",
        ".json",
        ".csv",
    }


files = [
    Path(name)
    for name in [
        ".env.example",
        ".gitignore",
        "Makefile",
        "README.md",
        "requirements.txt",
        "backend/.dockerignore",
        "frontend/.dockerignore",
    ]
]
for folder in [
    "frontend",
    "backend",
    "scripts",
    "infrastructure",
    "tests",
    "docs",
    "sample-data",
    "results",
]:
    for base, dirs, names in os.walk(folder, followlinks=False):
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d not in ("node_modules", "dist", "__pycache__", "out")
        ]
        files.extend(p for p in (Path(base) / n for n in names) if include(p))
secrets = (
    [v.encode() for k, v in secret().items() if k != "id"]
    if (LAB / "credentials.json").exists()
    else []
)
temp = LAB / "bundle.tmp"
manifest = []
with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as z:
    for p in sorted(files):
        if not p.resolve().is_relative_to(ROOT) or p.is_symlink():
            raise ValueError(p)
        raw = p.read_bytes()
        if any(v in raw for v in secrets):
            raise ValueError("Secret found in " + str(p))
        z.writestr(
            ROOT.name + "/" + str(p),
            raw,
            compress_type=zipfile.ZIP_STORED
            if p.suffix in {".gz", ".png"}
            else zipfile.ZIP_DEFLATED,
        )
        manifest.append(hashlib.sha256(raw).hexdigest() + "  " + str(p))
    z.writestr(ROOT.name + "/SHA256SUMS", "\n".join(manifest) + "\n")
with zipfile.ZipFile(temp) as z:
    if z.testzip():
        raise RuntimeError("Archive verification failed")
target = ROOT / "meettheboss-lab.zip"
temp.replace(target)
print("Verified", len(files), "files in", target)
