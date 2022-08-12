FROM ghcr.io/vegaprotocol/devops-infra/grpc-plugins:1.41.0 AS grpc_plugins

FROM python:3.8 AS pybuilder

# # #

FROM ubuntu:20.04
# Set permissions 1777 on /tmp (which appear as 0755 on AWS VMs otherwise)
RUN chmod 1777 /tmp
RUN apt update && DEBIAN_FRONTEND=noninteractive apt install -y --no-install-recommends \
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
		unzip

COPY --from=grpc_plugins /usr/local/bin/protoc* /usr/local/bin/
COPY --from=grpc_plugins /usr/local/bin/grpc_python_plugin /usr/local/bin/
ENV BUF_VER="1.0.0-rc12"
RUN \
	wget -q -O /usr/local/bin/buf https://github.com/bufbuild/buf/releases/download/v$BUF_VER/buf-Linux-$(uname -m) && \
	chmod 0755 /usr/local/bin/buf

RUN apt update && DEBIAN_FRONTEND=noninteractive apt install -y --no-install-recommends gcc g++
COPY requirements.txt /workspace/requirements.txt
RUN python3 -m pip install -r /workspace/requirements.txt
