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
		wget

ADD requirements.txt /
RUN pip3 install -r requirements.txt && rm -rf /root/.cache

ENV PYTHONPATH=/:/CoreTesting

ADD vegaapiclient /vegaapiclient
ADD CoreTesting /CoreTesting

ADD scripts/* /usr/local/bin/
