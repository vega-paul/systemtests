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

Drone CI for the `system-tests` repo:

* Run `flake8` and a markdown spell-checker.
* Build a docker container image and push it to https://github.com/vegaprotocol/system-tests/packages.

Drone CI for the `vega` (formerly `trading-core`) repo:

* Build the app (in `cmd/vega/vega`).
* (Run many tests.)
* Run `system-tests` using the latest version of the container built in the `system-tests` CI pipeline.

## Running locally

```shell
cd .../system-tests
# Either pull a container image:
make docker_pull
# Or build a local container image:
make docker_build

# Switch projects
cd .../vega
make build # the systemtests script requires a binary in cmd/vega/

# Run system-tests
docker run --rm -ti -v "$PWD:/ci/project" -w /ci/project --entrypoint systemtests.sh docker.pkg.github.com/vegaprotocol/system-tests/system-tests:latest
```

### Script arguments

* `-f fileregex` Run only pytest files that match `fileregex` (a bash extended regex). The default is `.`, i.e. run all pytest files.
* `-v thing` Make "thing" verbose. Use `-v all` to make everything verbose.
* `-s thing` Make "thing" silent. Use `-s all` to make everything silent.

Note that `-v` and `-s` can be combined to make include/exclude lists. Examples:

* `-v all -s something` Make everything except `something` verbose.
* `-s all -v something` Make everything except `something` silent.

Check `systemtests.sh` and look for `parse_args` for details on what things can be made verbose/silent.
