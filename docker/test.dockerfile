FROM ghcr.io/vegaprotocol/devops-infra/grpc-plugins:1.41.0 AS grpc_plugins
FROM ubuntu:20.04
ENV DEBIAN_FRONTEND=noninteractive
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


ENV BUF_VER="0.56.0"
RUN wget -q -O /usr/local/bin/buf https://github.com/bufbuild/buf/releases/download/v$BUF_VER/buf-Linux-$(uname -m) \
	&& chmod 0755 /usr/local/bin/buf

# Set Poetry Version
ENV POETRY_VERSION=1.1.14
# Install Poetry
RUN curl -sSL https://install.python-poetry.org | python3 - --version $POETRY_VERSION

# Add poetry install location to PATH
ENV PATH=/root/.local/bin:$PATH
COPY poetry.lock pyproject.toml /workspace/
WORKDIR /workspace
# do not install to venv
RUN poetry config virtualenvs.create false && \
    poetry install --no-dev




