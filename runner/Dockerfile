FROM python:3.12-slim AS base
ARG TARGETARCH
ARG EXPLOITSPEC_VERSION=0.2.0
ARG EXPLOITSPEC_SHA256_AMD64=a2e852de7b82629751d3251b2d06391ea3924e9908fc11f929a820c6d985ceee
ARG EXPLOITSPEC_SHA256_ARM64=261e118a8cf8b1e046335727769face6cf9dda7b60643a1796dd1250e2a76c85
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
RUN set -eux; \
    archive="exploitspec_${EXPLOITSPEC_VERSION}_linux_${TARGETARCH}.tar.gz"; \
    base="https://github.com/pazent/exploitspec/releases/download/v${EXPLOITSPEC_VERSION}"; \
    case "${TARGETARCH}" in \
      amd64) expected="${EXPLOITSPEC_SHA256_AMD64}" ;; \
      arm64) expected="${EXPLOITSPEC_SHA256_ARM64}" ;; \
      *) echo "unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    mkdir /tmp/exploitspec; \
    curl -fsSL -o "/tmp/${archive}" "${base}/${archive}"; \
    echo "${expected}  /tmp/${archive}" | sha256sum -c -; \
    tar -xzf "/tmp/${archive}" -C /tmp/exploitspec; \
    install -m 0755 "$(find /tmp/exploitspec -type f -name exploitspec | head -n 1)" /usr/local/bin/exploitspec; \
    rm -rf /tmp/exploitspec "/tmp/${archive}"; \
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
