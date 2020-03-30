# System Regression Tests using pytest

[![Build Status](https://drone-github.ops.vega.xyz/api/badges/vegaprotocol/system-tests/status.svg)](https://drone-github.ops.vega.xyz/vegaprotocol/system-tests)

Requirements for testing gRPC:
* python 3
* pytest
* [`pytest.grpc`](https://pypi.org/project/pytest-grpc)
* [python `grpcio`](https://pypi.org/project/grpcio)
* Running Vega Node
* Running Tendermint
* Running Vega Wallet<br>
  Python protobuf files need to be rebuilt from the Node source proto files.<br>
  Copy `vega.proto`, `markets.proto`, `governance.proto` and `trading.proto` from Node source to `grpc` folder<br>
  **NOTE**: In `trading.proto` change line: `import "proto/vega.proto"` to `import "vega.proto"`<br>
  Do the same for `markets.proto`, `validator.proto` and `governance.proto` (will be automated in the future)<br>
  Run command from `grpc` folder:<br>
  `python3 -m grpc_tools.protoc -Iproto --python_out=generated --grpc_python_out=generated vega.proto markets.proto validator.proto governance.proto trading.proto`
