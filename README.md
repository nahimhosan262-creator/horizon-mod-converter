# Fabric to Horizon WASM Builder

A web tool that inspects a Fabric JAR, imports compatible resource/data files, creates a Horizon Rust WASM project, and builds a Horizon .hmod package containing mod.wasm.

## Build flow

1. Validate the JAR and read fabric.mod.json.
2. Safely import JSON-valid files under assets/ and data/.
3. Run cargo-horizon-mod new <id> --template wasm to create a project using the SDK pinned by the official Horizon tool.
4. Run cargo-horizon-mod build --wasm to compile the Rust scaffold to mod.wasm and pack the .hmod.
5. Run cargo-horizon-mod check <package>; return the download only when compilation and validation pass.

The downloaded file is a Horizon .hmod package with mod.wasm inside. Horizon installs the .hmod, not a loose .wasm file.

## Important limitations

This is not an automatic Java-to-Rust translator. Fabric .class files, mixins, entrypoints, Java dependencies, and gameplay behavior are not translated. The current builder creates a minimal WASM scaffold and imports compatible resources. To preserve a Fabric mod's behavior, its logic still needs to be rewritten against Horizon's mod_api in Rust. A successful build proves that the generated Horizon package passed the official tool; it does not prove feature parity with the original Fabric mod.

## Run locally

Python 3.12+, Rust/Cargo, rustup, and the official mod tool are required:

    cargo install --locked --git https://github.com/horizon-rust/horizon cargo-horizon-mod
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    uvicorn app.main:app --reload

Open http://127.0.0.1:8000.

## Tests

    pytest -q

## Deploy

The repository includes a Dockerfile and Render Blueprint (render.yaml). The runtime image includes Cargo and rustup because WASM compilation happens during uploads. The service exposes /health for health checks.

## Limits

- Upload: 100 MiB
- Expanded source archive: 300 MiB
- Entries: 10,000
- Project setup timeout: 180 seconds
- WASM build timeout: 900 seconds
- Package check timeout: 180 seconds