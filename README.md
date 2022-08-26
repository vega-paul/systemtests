# System Regression Tests using pytest

[![Build Status](https://drone-github.ops.vega.xyz/api/badges/vegaprotocol/system-tests/status.svg)](https://drone-github.ops.vega.xyz/vegaprotocol/system-tests)

To run tests locally using dockerised-vega please read [this](scripts/README.md).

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

Drone CI for the `Vega` (formerly `trading-core`) repo:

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

# Build a binary
./script/build.sh -a build -t default

# Run system-tests
docker run --rm -ti \
	--name system-tests \
	-v "$PWD:/ci/project" \
	-w /ci/project \
	--entrypoint systemtests.sh \
	ghcr.io/vegaprotocol/system-tests/system-tests:latest \
		-d dirglob \
		-v all \
		-x /ci/project/cmd/vega/vega \
		-z
```

## Running locally with Poetry

[Poetry](https://python-poetry.org/) is a dependency manager and python virtual environment rolled up in to one very easy to use tool; very much like `npm`. It's an alternative to using `requirements.txt` or `pip` and `pyenv`.

To get up and running first make sure poetry is installed:

```sh
curl -sSL https://raw.githubusercontent.com/python-poetry/poetry/master/get-poetry.py | python3 -
```

Then install all the dependencies in a 'virtual' python environment:
```sh
poetry install
```

To use that environment you can either prefix all your commands with `poetry run`, or start a shell with

```sh
poetry shell
```

Once in your poetry shell, configure the system tests to know about your vegacapsule network via environment variables:
```
export USE_VEGACAPSULE=true
export NETWORK_HOME_PATH=/home/scotty/work/test_workspace/testnet/
export VEGACAPSULE_BIN=/home/scotty/work/test_workspace/vegacapsule
```

Then run the tests:
```
pytest
```

If you need to install additional modules, add them with `poetry add`, and commit the resulting changes to `pyproject.toml` and `poetry.lock`
## pytest local debugger configuration
The pytest local debugger configuration should include these environment variables. These are the default values, which can be updated. 
```shell
SYSTEM_TESTS_PORTBASE=1000
NON_VALIDATOR_NODE_COUNT=1
VALIDATOR_NODE_COUNT=2
use_cache=True
```

## Format code

This project uses `flake8` as a linter and `black` a code formatter.

Format python file as follows:

```sh
find . -type d \( -name venv -o -name proto \) -prune -false -o -name '*.py' | xargs black
```

### Script arguments

* `-d dirglob` Run pytest on directories that match `dirglob` (as recognised by `find -name 'dirglob'`). The default is `CoreTesting`.
* `-m somemark` (Optional) Use specified pytest mark (See `@pytest.mark.somemark` in python files.
* `-v thing` Make "thing" verbose. Use `-v all` to make everything verbose.
* `-s thing` Make "thing" silent. Use `-s all` to make everything silent.
* `-x /path/to/vega` Use specified Vega binary (default: `$PWD/cmd/vega/vega`)
* `-z` Sleep for a day after a failed test. Use locally only, not in CI.

Note that `-v` and `-s` can be combined to make include/exclude lists. Examples:

* `-v all -s something` Make everything except `something` verbose.
* `-s all -v something` Make everything except `something` silent.

Check `systemtests.sh` and look for `parse_args` for details on what things can be made verbose/silent.


# Run system tests with vega capsule

There are several commands implemented in the `Makefile`, which help you set the network up and start system tests. 

To start using them, clone the following repositories:

- vegacapsule
- system-tests
- vega
- vegatools

Now you have change your directory to the `.../system-tests/scripts`, and you should be able run the following commands:


- `make vegacapsule-build`, `make vegacapsule-rebuild` - The command prepares all directories for system-tests and builds all the binaries required to run the network and tests.
- `make vegacapsule-start-nomad` - The command starts the nomad server. This command does run the nomad in the foreground, so it MUST run in the separated terminal.
- `make vegacapsule-start-network` - The command prepares all network files and starts it. It expects the nomad server to be running in another terminal window.
- `make vegacapsule-test` - Run the tests
- `make vegacapsule-stop-network` - The command stops the network
- `make vegacapsule-cleanup` - The command stops the network and remove all temporary filers

Example session of running system-tests:

```bash
	cd .../system-tests/scripts

	export USE_VEGACAPSULE=true
	make vegacapsule-cleanup
	make vegacapsule-build
	make vegacapsule-start-nomad

	# Now open a new terminal
	export USE_VEGACAPSULE=true
	make vegacapsule-start-network

	export TEST_FUNCTION="";
	export TEST_MARK="smoke";
	export TEST_DIRECTORY="";
	make vegacapsule-test
	
```

#### Ganache image

The system tests use a ganache image with a deployed set of smart contracts. The documentation for the ganache image is in [the public vegaprotocol repository.](https://github.com/vegaprotocol/docker/tree/main/ganache)

You can find the ganache image published to the [official docker hub repository](https://hub.docker.com/r/vegaprotocol/ganache).

* NOTE: The mnemonic for vegacapsule is different from the one for dockerized vega.

### Run system tests with vega capsule - manual way. 

#### 1. Directory structure

You have to clone repositories in the following directory tree:

```
workspace/
├─ devops-infra/
├─ vegacapsule/
├─ vega/
├─ system-tests/
├─ vegatools/
```

Repositories to clone:

- [devops-infra: https://github.com/vegaprotocol/devops-infra/](https://github.com/vegaprotocol/devops-infra/)
- [vegacapsule: https://github.com/vegaprotocol/vegacapsule/](https://github.com/vegaprotocol/vegacapsule/)
- [vega: https://github.com/vegaprotocol/vega/](https://github.com/vegaprotocol/vega/)
- [system-test: https://github.com/vegaprotocol/system-test/](https://github.com/vegaprotocol/system-test/)
- [vegatools: https://github.com/vegaprotocol/vegatools/](https://github.com/vegaprotocol/vegatools/)


#### 2. Build binaries

1. Create the tests directory

```
mkdir -p .../workspace/tests
```

2. Build the following binaries

```bash
### build vegacapsule
cd .../workspace/vegacapsule
go build -o .../workspace/tests/vegacapsule ./main.go
# if you are using macbook you have to build the linux binary for system-tests in docker
GOOS=linux GOARCH=amd64 go build -o .../workspace/tests/vegacapsule-linu ./main.go

### buld vega core
cd .../woprkspace/vega
go build -o .../workspace/tests/vega ./cmd/vega/

### build data node
cd .../workspace/data-node
go build -o .../workspace/tests/data-node ./cmd/data-node/

### vegawallet
cd .../workspace/vegawallet
go build -o .../workspace/tests/vegawallet ./main.go
```
Finally, your directory structure should look like below:

```
workspace/
├─ devops-infra/
├─ vegacapsule/
├─ vega/
├─ system-tests/
├─ vegatools/
├─ tests/
	├─ vegacapsule
	├─ vegacapsule-linux (optional)
	├─ vega
	├─ data-node
	├─ vegawallet
```

#### 3. Start network with vega capsule

```bash
# copy vega capsule configuration into tests directory
cd .../workspace/tests
cp .../workspace/system-tests/vegacapsule/capsule_config.hcl .

# Start the network
./vegacapsule network bootstrap --home-path ./testnet --config-path ./capsule_config.hcl

# Dump validators into file(required to setup multisig contract)
./vegacapsule nodes ls-validators --home-path ./testnet > ./testnet/validators.json

# Dump smartcontracts addresses file
mkdir -p ./testnet/smartcontracts;
./vegacapsule state get-smartcontracts-addresses --home-path ./testnet > ./testnet/smartcontracts/addresses.json
```

Now your updated directory structure should looks similar:

```
workspace/
...
├─ tests/
	├─ vegacapsule
	├─ vegacapsule-linux (optional)
	├─ vega
	├─ data-node
	├─ vegawallet
	├─ testnet/
		├─ validators.json
		├─ smartcontracts
			├─ addresses.json
		├─ data/
		├─ faucet/
		├─ tendermint/
		├─ vega/
		├─ wallet/
		├─ config.hcl
		├─ network.dat
```


#### 4. Setup multisig smart contract running in ganache


```bash
./vegacapsule ethereum multisig init --home-path ./testnet
```

#### 5. Prepare system-tests containers

```bash
cd .../workspace/system-tests/scripts/

make check
make prepare-test-docker-image
make build-test-proto
```


#### 6. Run system-tests

```bash
cd .../workspace/system-tests/scripts/

export NETWORK_HOME_PATH=".../workspace/testnet"
export TEST_FUNCTION=""
export TEST_MARK="smoke"
export TEST_DIRECTORY=""
export USE_VEGACAPSULE=true

export VEGACAPSULE_BIN=".../workspace/vegacapsule-linux"

make test
```


# Troubleshooting

### Networking issues on the WSL2 and Docker under the Hyper-V

```
ERROR:root:Failed to connect to data node at: 172.17.243.3:3027. Was this the IP/port you meant?
```

You may spot the issue when you use a computer with the following configuration:

- Windows 10/11
- WSL2
- Docker Desktop under the HyperV


### Debugging
Start your Vegacapsule network in the WSL2 machine.

Get your IP for the WSL2 machine with the following command: `hostname -I | awk '{print $1}'`

Then start a dummy container within the WSL2 machine with the following command:

```
docker run -ti --network=host ubuntu bash
```

It may return a similar IP: `172.17.243.3`

Try to communicate with the WSL 2 machine with the following command:

```
apt-get update && apt-get install curl
curl <IP-OF-THE-WSL2-MACHINE>:3027
# for example: curl 172.17.243.3:3027
```

If you are getting a similar error: 

```
curl: (7) Failed to connect to 172.17.243.3 port 3027: No route to host
```
This is the exact problem described in this section.

### Solution

Open the `Hyper-V Manager` and for your docker VM change the Connection type to: `External Network`, then select your internet controller.

![/assets/hyper-v-issue.png](/assets/hyper-v-issue.png)
