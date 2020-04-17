FROM python:3.7-stretch

ADD requirements.txt /
RUN pip3 install -r requirements.txt && rm -rf /root/.cache
ENV TENDERMINT_VERSION=v0.32.9
RUN wget -q "https://github.com/tendermint/tendermint/releases/download/${TENDERMINT_VERSION}/tendermint_${TENDERMINT_VERSION}_linux_amd64.zip" && \
	unzip -j -d /usr/local/bin "tendermint_${TENDERMINT_VERSION}_linux_amd64.zip" && \
	tendermint version && \
	rm tendermint_*.zip
ADD systemtests.sh /usr/local/bin/
ADD grpc /grpc
ADD rest /rest
