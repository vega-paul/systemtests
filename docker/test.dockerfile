FROM python:3.8

COPY requirements.txt /workspace/requirements.txt

RUN python3 -m pip install -r /workspace/requirements.txt
