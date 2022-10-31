FROM ghcr.io/vegaprotocol/devops-infra/grpc-plugins:1.41.0 AS grpc_plugins

FROM ubuntu:20.04

ENV DEBIAN_FRONTEND=noninteractive
ARG UNAME=testuser
ARG UID=1000
ARG GID=1000
RUN groupadd -g $GID -o $UNAME
RUN useradd -m -u $UID -g $GID -o -s /bin/bash $UNAME
RUN chmod 1777 /tmp

RUN apt update \
	&& apt install -y --no-install-recommends \
		ca-certificates \
		curl \
		git \
		jq \
		make \
		openssh-client \
		python3 \
		python3-dev \
		python3-pip \
		wget \
		unzip \
		gcc \
		g++ \
	&& rm -rf /var/lib/apt/lists/*

COPY --from=grpc_plugins /usr/local/bin/protoc* /usr/local/bin/
COPY --from=grpc_plugins /usr/local/bin/grpc_python_plugin /usr/local/bin/

ENV BUF_VER="1.0.0-rc12"
RUN wget -q -O /usr/local/bin/buf https://github.com/bufbuild/buf/releases/download/v$BUF_VER/buf-Linux-$(uname -m) \
	&& chmod 0755 /usr/local/bin/buf

USER $UNAME
# Install Poetry
RUN curl -sSL https://install.python-poetry.org | python3 - --version 1.2.0

# Add poetry install location to PATH
ENV PATH=/home/testuser/.local/bin:/usr/local/bin:$PATH

COPY poetry.lock pyproject.toml /workspace/
WORKDIR /workspace
RUN poetry install --only main --verbose --no-ansi --no-interaction
