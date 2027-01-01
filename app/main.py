from __future__ import annotations

import base64
import io
import json
import re
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path
from email.utils import formatdate
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

MAX_UPLOAD = 100 * 1024 * 1024
MAX_EXPANDED = 300 * 1024 * 1024
MAX_ENTRIES = 10_000
MAX_RATIO = 250
ID_RE = re.compile(r"^[a-z0-9_]{1,64}$")

app = FastAPI(title="Horizon Mod Converter", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory="static"), name="static")


def _safe_member(info: zipfile.ZipInfo) -> bool:
    name = info.filename
    if not name or name.startswith(("/", "\\\\")) or "\\\\" in name or ":" in name:
        return False
    parts = name.rstrip("/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    mode = info.external_attr >> 16
    file_type = stat.S_IFMT(mode)
    if file_type == stat.S_IFLNK or (
        file_type and file_type not in (stat.S_IFREG, stat.S_IFDIR)
    ):
        return False
    return True


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def convert_jar_bytes(raw: bytes, original_name: str) -> tuple[bytes, dict[str, Any]]:
    if not raw:
        raise ValueError("The uploaded file is empty.")
    if len(raw) > MAX_UPLOAD:
        raise ValueError("JAR exceeds the 100 MiB upload limit.")
    if not original_name.lower().endswith(".jar"):
        raise ValueError("Please upload a .jar file.")

    try:
        source = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, OSError):
        raise ValueError("This file is not a valid JAR/ZIP archive.")

    with source:
        infos = source.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ValueError(f"Archive has too many entries (limit: {MAX_ENTRIES}).")
        seen: set[str] = set()
        expanded = 0
        for info in infos:
            if not _safe_member(info):
                raise ValueError(f"Unsafe archive path detected: {info.filename[:120]}")
            if info.filename in seen:
                raise ValueError(f"Duplicate archive entry: {info.filename[:120]}")
            seen.add(info.filename)
            if info.flag_bits & 0x1:
                raise ValueError("Encrypted JAR entries are not supported.")
            expanded += info.file_size
            if expanded > MAX_EXPANDED:
                raise ValueError("Expanded JAR exceeds the 300 MiB safety limit.")
            if info.file_size and info.compress_size == 0:
                raise ValueError("Archive contains an invalid compressed entry.")
            if info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
                raise ValueError("Archive compression ratio exceeds the safety limit.")

        bad = source.testzip()
        if bad:
            raise ValueError(f"JAR integrity check failed at: {bad[:120]}")

        metadata_info = next((i for i in infos if i.filename == "fabric.mod.json"), None)
        if metadata_info is None:
            raise ValueError("fabric.mod.json was not found. This does not look like a Fabric mod.")
        try:
            metadata = json.loads(source.read(metadata_info))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("fabric.mod.json is not valid JSON.")
        if not isinstance(metadata, dict):
            raise ValueError("fabric.mod.json must contain a JSON object.")

        mod_id = str(metadata.get("id", "")).lower()
        if not ID_RE.fullmatch(mod_id):
            raise ValueError("Fabric mod metadata has an invalid id.")
        mod_name = str(metadata.get("name") or mod_id)[:100]
        version = str(metadata.get("version") or "0.1.0")[:40]
        description = str(metadata.get("description") or "Imported Fabric mod resources.")[:300]
        authors = metadata.get("authors", [])
        if isinstance(authors, str):
            authors = [authors]
        if not isinstance(authors, list):
            authors = []
        authors = [str(a)[:80] for a in authors[:10] if str(a).strip()] or ["Unknown"]

        selected: list[tuple[zipfile.ZipInfo, str]] = []
        skipped = 0
        for info in infos:
            if info.is_dir():
                continue
            name = info.filename
            if name.startswith("assets/") or name.startswith("data/"):
                # Keep only paths Horizon can interpret as resource/data namespaces.
                if len(name.split("/")) < 3:
                    skipped += 1
                    continue
                selected.append((info, name))
            else:
                skipped += 1

        if not selected:
            raise ValueError("No assets/ or data/ resource files were found in this JAR.")

        manifest = (
            f"id = {_toml_string(mod_id)}\n"
            f"name = {_toml_string(mod_name)}\n"
            f"version = {_toml_string(version)}\n"
            f"description = {_toml_string(description)}\n"
            f"authors = [{', '.join(_toml_string(a) for a in authors)}]\n"
            'api = "0.2"\n'
            'side = "both"\n'
            'capabilities = ["registries"]\n'
        )

        output = io.BytesIO()
        copied = 0
        total_copied = 0
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as target:
            target.writestr("horizon-mod.toml", manifest)
            for info, name in selected:
                payload = source.read(info)
                total_copied += len(payload)
                if total_copied > MAX_EXPANDED:
                    raise ValueError("Selected resource files exceed the package size limit.")
                if name.lower().endswith(".json"):
                    try:
                        json.loads(payload)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        skipped += 1
                        continue
                target.writestr(name, payload)
                copied += 1

    if copied == 0:
        raise ValueError("No valid resource files remained after validation.")

    report = {
        "mod_id": mod_id,
        "mod_name": mod_name,
        "version": version,
        "files_copied": copied,
        "files_skipped": skipped,
        "resource_bytes": total_copied,
        "warnings": [
            "Fabric Java classes, mixins, entrypoints, dependencies and runtime behavior are not converted.",
            "A minimal Rust WASM scaffold is built; Fabric Java behavior is not translated and must be ported manually.",
            "The output is a Horizon .hmod package containing mod.wasm, not a standalone .wasm download.",
            "Passing the tool check does not guarantee that every Fabric resource/data format behaves identically in Horizon."
        ]
    }
    return output.getvalue(), report


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    with open("static/index.html", "r", encoding="utf-8") as page:
        return page.read()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def build_horizon_wasm(package: bytes, mod_id: str) -> tuple[bytes, str]:
    """Create a real WASM mod scaffold, import compatible resources, then build/check it."""
    with tempfile.TemporaryDirectory(prefix="horizon-wasm-") as temp:
        root = Path(temp)
        try:
            scaffold = subprocess.run(
                ["cargo-horizon-mod", "new", mod_id, "--template", "wasm"],
                cwd=root, capture_output=True, text=True, timeout=180, check=False,
            )
        except FileNotFoundError:
            raise RuntimeError("Official Horizon mod tool is unavailable on this server.")
        except subprocess.TimeoutExpired:
            raise RuntimeError("Horizon WASM project setup timed out.")
        setup_log = (scaffold.stdout + "\n" + scaffold.stderr).strip()
        if scaffold.returncode != 0:
            raise ValueError("Could not create the Horizon WASM project: " + setup_log[-4000:])

        project = root / mod_id
        if not project.is_dir():
            raise RuntimeError("Horizon CLI did not create the expected WASM project directory.")

        # Keep the CLI-generated manifest and Rust source, including its pinned SDK metadata.
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            for info in archive.infolist():
                if info.is_dir() or info.filename == "horizon-mod.toml":
                    continue
                relative = Path(info.filename)
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("Unsafe resource path in staged package.")
                destination = project / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(info))

        try:
            build = subprocess.run(
                ["cargo-horizon-mod", "build", "--wasm"],
                cwd=project, capture_output=True, text=True, timeout=900, check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("Horizon WASM compilation timed out.")
        build_log = (build.stdout + "\n" + build.stderr).strip()
        if build.returncode != 0:
            raise ValueError("Horizon WASM build failed: " + build_log[-5000:])

        output = project / "target" / "horizon-mod" / f"{mod_id}.hmod"
        wasm = project / "mod.wasm"
        if not output.is_file() or not wasm.is_file():
            raise RuntimeError("Horizon build did not produce both the .hmod package and mod.wasm.")

        try:
            check = subprocess.run(
                ["cargo-horizon-mod", "check", str(output)],
                cwd=project, capture_output=True, text=True, timeout=180, check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("Horizon package check timed out.")
        check_log = (check.stdout + "\n" + check.stderr).strip()
        if check.returncode != 0:
            raise ValueError("Horizon package check failed: " + check_log[-5000:])
        return output.read_bytes(), (setup_log + "\n" + build_log + "\n" + check_log)[-6000:]


@app.post("/api/convert")
async def convert(file: UploadFile = File(...)) -> Response:
    filename = file.filename or "mod.jar"
    if not filename.lower().endswith(".jar"):
        raise HTTPException(status_code=400, detail="Upload a .jar file.")
    raw = await file.read(MAX_UPLOAD + 1)
    await file.close()
    try:
        package, report = convert_jar_bytes(raw, filename)
        package, horizon_log = build_horizon_wasm(package, report["mod_id"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    report["build"] = "passed"
    report["validator"] = "cargo horizon-mod build --wasm + check"
    report["wasm_included"] = True
    report["output_kind"] = "Horizon .hmod package containing mod.wasm"
    report["build_log"] = horizon_log
    encoded_report = base64.b64encode(json.dumps(report).encode()).decode()
    output_name = f"{report['mod_id']}.hmod"
    return Response(
        content=package,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{output_name}"',
            "X-Conversion-Report": encoded_report,
            "X-Output-Filename": output_name,
            "Cache-Control": "no-store",
        },
    )
