# Horizon Mod Converter

A web tool that extracts compatible resource/data files from Minecraft Fabric JARs and packages them as Horizon content-mod `.hmod` files.

## Current scope

- Reads Fabric `fabric.mod.json` metadata.
- Validates JAR/ZIP paths, duplicate entries, archive integrity, entry count, expanded size and compression ratio.
- Copies files from `assets/` and `data/`.
- Syntax-checks copied JSON files.
- Writes a Horizon `horizon-mod.toml` manifest and creates a flat-layout `.hmod` ZIP.
- Reports files skipped and important compatibility limitations.

## Important limitations

This is **not** a Java-to-Rust or Java-to-WASM compiler. Fabric classes, entrypoints, mixins, Java dependencies and runtime behavior are excluded. Resource/data files are only carried into a Horizon package; JSON syntax validation does not prove that a file matches Horizon's supported schema or will work in-game. Review the output and run `cargo horizon-mod check <file.hmod>` using the official Horizon SDK before installation.

Horizon also documents `cargo horizon-mod use-jar` for referencing an original Fabric/NeoForge JAR as an external asset/data source. That workflow stages the JAR outside the mod package and does not run its Java code.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000.

## Tests

```bash
pytest -q
```

## Deploy

The repository includes a Dockerfile and Render Blueprint (`render.yaml`). Create a new Render web service from this repository and deploy the Blueprint. The service exposes `/health` for health checks.

## Limits

- Upload: 100 MiB
- Expanded source archive: 300 MiB
- Entries: 10,000
- JSON: syntax validation only
