# vega-system-tests
## Vega Node System Tests using PyTest/gRPC

Requirements:
* python 3
* pytest
* pytest.grpc (https://pypi.org/project/pytest-grpc/)
* python grpcio (https://pypi.org/project/grpcio/)
* Running Vega Node
* Running Tendermint
To rebuild protobuf files required in grpc folder copy vega.proto, markets.proto and trading.proto:
NOTE: In trading.proto remove change: import "proto/vega.proto" to just vega.proto; same for markets and validator (will be automated in the future)

python3 -m grpc_tools.protoc -Iproto --python_out=generated --grpc_python_out=generated vega.proto markets.proto validator.proto trading.proto

