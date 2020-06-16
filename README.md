# System Regression Tests using pytest

[![Build Status](https://drone-github.ops.vega.xyz/api/badges/vegaprotocol/system-tests/status.svg)](https://drone-github.ops.vega.xyz/vegaprotocol/system-tests)

Requirements for testing using gRPC:
* `python3`
* `pytest`
* [`pytest-grpc`](https://pypi.org/project/pytest-grpc)
* [`grpcio`](https://pypi.org/project/grpcio)
* Running Vega Node
* Running Tendermint
* Running Vega Wallet

## proto files

To pull proto files from `$GOPATH/src/code.vegaprotocol.io/vega`, run `make preproto`.

To generate python files from proto files, run `make proto`.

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
cd .../vega # trading-core

# Build a binary with custom Governance parameters
env \
	VEGA_GOVERNANCE_MIN_CLOSE=5s \
	VEGA_GOVERNANCE_MAX_CLOSE=8760h \
	VEGA_GOVERNANCE_MIN_ENACT=5s \
	VEGA_GOVERNANCE_MAX_ENACT=8760h \
	VEGA_GOVERNANCE_MIN_PARTICIPATION_STAKE=1 \
	./script/build.sh -a build -t linux/amd64 -s "-systemtests"

# Run system-tests
docker run --rm -ti \
	--name system-tests \
	-v "$PWD:/ci/project" \
	-w /ci/project \
	--entrypoint systemtests.sh \
	docker.pkg.github.com/vegaprotocol/system-tests/system-tests:latest \
		-f testSomething \
		-v all \
		-x /ci/project/cmd/vega/vega-linux-amd64-systemtests \
		-z
```

### Script arguments

* `-f fileregex` Run only pytest files that match `fileregex` (a bash extended regex). The default is `.`, i.e. run all pytest files.
* `-v thing` Make "thing" verbose. Use `-v all` to make everything verbose.
* `-s thing` Make "thing" silent. Use `-s all` to make everything silent.
* `-x /path/to/vega` Use specified Vega binary (default: `$PWD/cmd/vega/vega`)
* `-z` Sleep for a day after a failed test. Use locally only, not in CI.

Note that `-v` and `-s` can be combined to make include/exclude lists. Examples:

* `-v all -s something` Make everything except `something` verbose.
* `-s all -v something` Make everything except `something` silent.

Check `systemtests.sh` and look for `parse_args` for details on what things can be made verbose/silent.
