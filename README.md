# vega-system-tests - System Regression Tests using PyTest

Requirements for testing gRPC:
* python 3
* pytest
* [pytest.grpc](https://pypi.org/project/pytest-grpc)
* [python grpcio](https://pypi.org/project/grpcio)
* Running Vega Node
* Running Tendermint
  Python protobuf files need to be rebuilt from the Node source proto files.<br>
  Copy vega.proto, markets.proto and trading.proto from Node source to _grpc_ folder<br>
  **NOTE**: In _trading.proto_ change line: _import "proto/vega.proto"_ to _import "vega.proto"_<br>
  Do the same for markets.proto and validator.proto (will be automated in the future)<br>
  Run command from _grpc_ folder:<br>
  python3 -m grpc\_tools.protoc -Iproto --python\_out=generated --grpc\_python\_out=generated vega.proto markets.proto validator.proto trading.proto<br>

