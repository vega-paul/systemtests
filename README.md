# System Regression Tests using pytest

[![Build Status](https://drone-github.ops.vega.xyz/api/badges/vegaprotocol/system-tests/status.svg)](https://drone-github.ops.vega.xyz/vegaprotocol/system-tests)

Requirements for testing gRPC:
* `python3`
* `pytest`
* [`pytest-grpc`](https://pypi.org/project/pytest-grpc)
* [`grpcio`](https://pypi.org/project/grpcio)
* Running Vega Node
* Running Tendermint
* Running Vega Wallet

Python protobuf files need to be rebuilt from the Node source proto files.

Copy `vega.proto`, `markets.proto`, `governance.proto` and `trading.proto` from Node source to `grpc` folder.

**NOTE**: In `trading.proto` change line: `import "proto/vega.proto"` to `import "vega.proto"`.
Do the same for `markets.proto`, `validator.proto` and `governance.proto` (will be automated in the future).

Run command from `grpc` folder:

```shell
python3 -m grpc_tools.protoc \
    -Iproto --python_out=generated \
    --grpc_python_out=generated \
    vega.proto \
    markets.proto \
    validator.proto \
    governance.proto \
    trading.proto
```

## CI

Drone CI runs `flake8` and a markdown spell-checker.

If those succeed, and if the branch is `master`, then a docker image is built
and pushed to [github `system-tests` packages](https://github.com/vegaprotocol/system-tests/packages).
