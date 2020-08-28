FROM docker.pkg.github.com/vegaprotocol/devops-infra/cipipeline:1.14.4 AS tendermintbuilder
RUN \
	git clone https://github.com/tendermint/tendermint.git && \
	cd tendermint && \
	git checkout b8b50733 && \
	make build && \
	mv build/tendermint /usr/local/bin/ && \
	cd / && \
	rm -rf tendermint

FROM python:3.7-stretch

RUN apt update && apt install -q -y jq --no-install-recommends

#ENV TENDERMINT_VERSION="v0.33.5"
#RUN wget -q "https://github.com/tendermint/tendermint/releases/download/${TENDERMINT_VERSION}/tendermint_${TENDERMINT_VERSION}_linux_amd64.zip" && \
#	unzip -j -d /usr/local/bin "tendermint_${TENDERMINT_VERSION}_linux_amd64.zip" && \
#	tendermint version && \
#	rm tendermint_*.zip

# Super-temporary hack til we get back onto a proper tendermint release.
COPY --from=tendermintbuilder /usr/local/bin/tendermint /usr/local/bin/

ENV GETH_VERSION="1.9.13-cbc4ac26"
RUN wget -q -O - https://gethstore.blob.core.windows.net/builds/geth-linux-amd64-${GETH_VERSION}.tar.gz | tar zxf - && \
	mv /geth-linux-amd64-${GETH_VERSION}/geth /usr/local/bin/ && \
	chown root:root /usr/local/bin/geth && \
	chmod 0755 /usr/local/bin/geth && \
	rm -rf /geth-linux-amd64-${GETH_VERSION}

ADD requirements.txt /
RUN pip3 install -r requirements.txt && rm -rf /root/.cache

ENV PYTHONPATH=/:/grpcTesting

ADD proto /proto
ADD grpcTesting /grpcTesting
ADD rest /rest

ADD ci.sh systemtests.sh /usr/local/bin/
