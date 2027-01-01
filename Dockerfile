FROM rust:1.95-slim-bookworm AS horizon-tool
RUN apt-get update && apt-get install -y --no-install-recommends git pkg-config libssl-dev build-essential \
    && rm -rf /var/lib/apt/lists/*
RUN cargo install --locked --git https://github.com/horizon-rust/horizon cargo-horizon-mod

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CARGO_HOME=/usr/local/cargo RUSTUP_HOME=/usr/local/rustup \
    PATH=/usr/local/cargo/bin:$PATH
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git pkg-config libssl-dev build-essential \
    && rm -rf /var/lib/apt/lists/*
# WASM builds need Cargo, rustup and the pinned SDK toolchain at request time.
COPY --from=horizon-tool /usr/local/cargo /usr/local/cargo
COPY --from=horizon-tool /usr/local/rustup /usr/local/rustup
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY static ./static
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
