# Horizon Mod Converter

A web tool that extracts compatible resource/data files from Fabric JARs, then uses the official Horizon mod tool to build and validate a Horizon content-mod `.hmod`.

## What it does

1. Validates the uploaded JAR and its `fabric.mod.json`.
2. Safely stages files from `assets/` and `data/`.
3. Runs `cargo-horizon-mod build` to create the actual Horizon package.
4. Runs `cargo-horizon-mod check <file.hmod>` and only returns the package when both steps pass.

The Docker image installs `cargo-horizon-mod` from the official `horizon-rust/horizon` repository during its build.

## Important compatibility limits

This is a **Fabric resource/data importer**, not a Java-to-Rust/WASM compiler. Fabric classes, entrypoints, mixins, Java dependencies and runtime behavior are not translated. The official Horizon CLI checks the Horizon package structure and supported references, but it cannot prove that every Fabric-specific resource or data file behaves the same in-game. Unsupported formats may be rejected by the Horizon build/check or may need manual porting.

For executable behavior, a mod must be rewritten against Horizon's `mod_api` in Rust and built as WebAssembly with the SDK pinned for the target Horizon build. Arbitrary Fabric Java bytecode cannot be automatically converted into a working WASM mod.

## Run locally

Python 3.12+, Rust 1.95+, and the official mod tool are required:

```bash
cargo install --locked --git https://github.com/horizon-rust/horizon cargo-horizon-mod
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

The repository includes a Dockerfile and Render Blueprint (`render.yaml`). Render builds the official Horizon CLI into the image. The service exposes `/health` for health checks.

## Limits

- Upload: 100 MiB
- Expanded source archive: 300 MiB
- Entries: 10,000
- Build timeout: 240 seconds
- Package check timeout: 180 seconds
