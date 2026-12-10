# syntax=docker/dockerfile:1

# Uses digest-pinned Ubuntu 22.04 base from ghcr.io/foundry-rs/foundry
# to avoid Docker Hub registry dependency while keeping builds reproducible.
ARG FOUNDRY_IMAGE=ghcr.io/foundry-rs/foundry@sha256:477ed6a2574fcec250633915433201994a92dc7476697cda02adf684d9b42092

FROM ${FOUNDRY_IMAGE} AS builder

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

ARG GO_VERSION=1.22.11
RUN ARCH="$(dpkg --print-architecture)" \
    && curl -fsSL "https://go.dev/dl/go${GO_VERSION}.linux-${ARCH}.tar.gz" -o /tmp/go.tar.gz \
    && rm -rf /usr/local/go \
    && tar -C /usr/local -xzf /tmp/go.tar.gz \
    && rm -f /tmp/go.tar.gz

ENV PATH="/usr/local/go/bin:${PATH}"
ENV GOPROXY="https://goproxy.cn,https://proxy.golang.org,direct"

WORKDIR /src
COPY vendor/hyperlane-cosmos/go.mod vendor/hyperlane-cosmos/go.sum ./
RUN --mount=type=cache,target=/go/pkg/mod go mod download

COPY vendor/hyperlane-cosmos/ ./
RUN --mount=type=cache,target=/go/pkg/mod \
    --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 go build \
    -ldflags '-X github.com/cosmos/cosmos-sdk/version.Name=hyperlane -X github.com/cosmos/cosmos-sdk/version.AppName=hypd -X github.com/cosmos/cosmos-sdk/version.Version=v1.1.0 -s -w' \
    -trimpath -buildvcs=false \
    -o /usr/local/bin/hypd ./tests/hypd

FROM ${FOUNDRY_IMAGE} AS runtime

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    jq \
    python3 \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /home/foundry/.hypd \
    && chown -R foundry:foundry /home/foundry/.hypd

COPY --from=builder /usr/local/bin/hypd /usr/local/bin/hypd
COPY --chmod=0755 testbed/cosmos/entrypoint.sh /usr/local/bin/cosmos-entrypoint.sh

ENV HYPD_HOME=/home/foundry/.hypd
USER foundry

EXPOSE 26657 1317 9090 26656
ENTRYPOINT ["/usr/local/bin/cosmos-entrypoint.sh"]
