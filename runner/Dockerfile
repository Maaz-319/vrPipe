FROM python:3.12-slim AS base
ARG TARGETARCH
ARG EXPLOITSPEC_VERSION=0.2.0
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
RUN set -eux; \
    archive="exploitspec_${EXPLOITSPEC_VERSION}_linux_${TARGETARCH}.tar.gz"; \
    base="https://github.com/pazent/exploitspec/releases/download/v${EXPLOITSPEC_VERSION}"; \
    mkdir /tmp/exploitspec; \
    curl -fsSL -o "/tmp/${archive}" "${base}/${archive}"; \
    curl -fsSL -o /tmp/SHA256SUMS "${base}/SHA256SUMS"; \
    (cd /tmp && grep -F "./${archive}" SHA256SUMS | sha256sum -c -); \
    tar -xzf "/tmp/${archive}" -C /tmp/exploitspec; \
    install -m 0755 "$(find /tmp/exploitspec -type f -name exploitspec | head -n 1)" /usr/local/bin/exploitspec; \
    rm -rf /tmp/exploitspec "/tmp/${archive}" /tmp/SHA256SUMS; \
    exploitspec version
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock .python-version ./

FROM base AS test
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen
COPY . .
ENV PATH="/app/.venv/bin:$PATH"
CMD ["pytest", "-m", "integration", "-q"]

FROM base AS runtime
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev
COPY . .
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
