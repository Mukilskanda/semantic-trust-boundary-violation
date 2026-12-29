"""Restore the verified research archive into a separate working checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_SHA256 = "a2ad0d44665d40f293b72e900ba1793fa6e0354c2d075e8fc04d6cef294d7779"
PUBLIC_AUDIT = "b3_eval/v25_finetune/data/urgent/audit_semantic_gate_v3_mixed_lora_merged.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def restore(path):
    if digest(path) != ARCHIVE_SHA256:
        raise ValueError("Archive does not match the issued research assets")
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("STBV_ASSETS_SHA256.json"))
        missing = []
        for name, expected in manifest.items():
            target = (ROOT / name).resolve()
            if not target.is_relative_to(ROOT):
                raise ValueError(f"Invalid destination: {name}")
            with archive.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"Invalid archive member: {name}")
            if target.exists():
                if digest(target) == expected or name == PUBLIC_AUDIT:
                    continue
                if target.stat().st_size > 256 or f"oid sha256:{expected}" not in target.read_text():
                    raise ValueError(f"Existing file differs: {name}")
            missing.append((name, target))
        for name, target in missing:
            target.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=target.parent, delete=False) as tmp, archive.open(name) as stream:
                shutil.copyfileobj(stream, tmp)
            Path(tmp.name).replace(target)
        print(f"Verified {len(manifest)} assets and restored {len(missing)} files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    restore(parser.parse_args().archive)
