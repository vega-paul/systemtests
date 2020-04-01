FROM python:3.7-stretch

ADD requirements.txt /
RUN pip3 install -r requirements.txt && rm -rf /root/.cache
ADD grpc /grpc
