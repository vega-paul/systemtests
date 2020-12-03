FROM docker.pkg.github.com/vegaprotocol/devops-infra/tendermint:v0.33.8 AS tendermint

FROM docker.pkg.github.com/vegaprotocol/devops-infra/cipipeline:latest AS cipipeline

# # #

FROM ubuntu:20.04

RUN \
	apt update && \
	apt install -y --no-install-recommends \
		ca-certificates \
		curl \
		jq \
		python3 \
		python3-pip \
		python3-toml \
		python3-yaml \
		python3-dev \
		build-essential \
		wget

ENV GETH_VERSION="1.9.13-cbc4ac26"
RUN wget -q -O - https://gethstore.blob.core.windows.net/builds/geth-linux-amd64-${GETH_VERSION}.tar.gz | tar zxf - && \
	mv /geth-linux-amd64-${GETH_VERSION}/geth /usr/local/bin/ && \
	chown root:root /usr/local/bin/geth && \
	chmod 0755 /usr/local/bin/geth && \
	rm -rf /geth-linux-amd64-${GETH_VERSION}

COPY --from=cipipeline /go/bin/dlv /usr/local/bin/
COPY --from=cipipeline /usr/local/bin/override /usr/local/bin/
COPY --from=tendermint /usr/local/bin/tendermint /usr/local/bin/

ADD requirements.txt /
RUN pip3 install -r requirements.txt && rm -rf /root/.cache

ENV PYTHONPATH=/:/CoreTesting

ADD proto /proto
ADD CoreTesting /CoreTesting
ADD rest /rest

ADD scripts/* /usr/local/bin/
