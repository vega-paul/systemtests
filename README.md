# Installing and Running VEGA Core System Tests

Currently, the system tests only execute on a running network created by vegacapsule. So this will have to be installed, configured and started first before tests can be executed.

## 1. Repositories and configuration

### Clone the following repositories from GitHub:

- [vegacapsule](https://github.com/vegaprotocol/vegacapsule)
- [vega](https://github.com/vegaprotocol/vega)
- [vegatools](https://github.com/vegaprotocol/vegatools)
- [system-tests](https://github.com/vegaprotocol/system-tests)

It is important to refresh these repos often to ensure you are running with the latest features and fixes.

### Environment configuration

Following environment variables are used by system tests:

- `VEGATOOLS = {repos}/vegatools/vegatools` - system tests creates subprocesses to capture vegatools streamed events
- `NETWORK_HOME_PATH ?= system-tests/../networkdata/testnet`
- `PYTHONPATH = system-tests/vegaapiclient/generated/`

#### Overriding the network home path

The default configuration is derived from:

- `WORK_DIR=../system-tests`
- `TESTNET_NAME ?= "testnet"`
- `TESTS_DIR ?= "$(WORK_DIR)/networkdata"`
- `NETWORK_HOME_PATH ?= "${TESTS_DIR}/${TESTNET_NAME}"`

All network data and logs will be stored to `NETWORK_HOME_PATH`.

## 2. Setting up Vegacapsule

To learn how to use nomad and vegacapsule, please refer to the [documentation](https://github.com/vegaprotocol/vegacapsule/blob/main/readme.md#quick-start).

### Starting Vegacapsule

A configuration file for vegacapsule has been provided inside the project `vegacapsule/capsule_config.hcl` contains setup and configuration settings for a default network which consists of:

- 1 faucet, for token generation
- 2 validators
- 1 non-validator
- 1 datanode
- 1 ganache
- 1 postgres database

![vegacapsule-example.png](vegacapsule-example.png)

The system tests project contains a makefile which provides a simple and quick way to run numerous commands to operate the network. Commands are accessible from `.../system-tests/scripts`.

* `make vegacapsule-check` - Dumps environment variables and checks that the critical configuration is set up.
* `make rebuild` - Builds all the binaries required to run the network.
* `make vegacapsule-start-nomad` - Builds above binaries, starts the nomad server. Command runs continuously and logs output so must run in its own terminal.
* `make vegacapsule-start-network` - Stops a running network and starts a new network (nomad must be running - see above).
* `make vegacapsule-stop-network` - Stops the network.
* `make vegacapsule-cleanup` - Stops the network, kills all relevant processes, docker containers.

It is recommended to clean up the network between every stop and start of a vegacapsule.

#### Building local binaries

Note the `make vegacapsule-rebuild` command will perform the following actions:

- Building vega core binary
- Building core and datanode proto files (which outputs `.py` files) to support APIs (see `vegaapiclient` in the system test project)

### Typical workflow

1. `git pull` on the required repositories
2. `make rebuild`
3. `make vegacapsule-cleanup`
4. `make vegacapsule-start-nomad`
5. `make vegacapsule-start-network`

If all commands are successfully executed, we can run setup and run the tests.

Important: you need to have Docker installed on your computer.

You might need to run:
```bash
docker login https://ghcr.io
```
And use a `Personal access tokens` with `read:packages Download packages from GitHub Package Registry` permissions.
To generate a new token, open [github token settings](https://github.com/settings/tokens), hit `Generate New Token`, and tick `read:packages` option.

Setup:
* You need to checkout four repositories:
 - [Vega core](https://github.com/vegaprotocol/vega),
 - [devops-infra](https://github.com/vegaprotocol/devops-infra/),
 - [system-tests](https://github.com/vegaprotocol/system-tests/).
* All repositories need to be in the same directory, i.e.:
```bash
$ ls -lah [my-src-dir]
drwxr-xr-x   devops-infra
drwxr-xr-x   system-tests
drwxr-xr-x   vega
```

## 3. Setting up the system tests

### Installing Python

You will need Python to run the system-tests.

**We strongly recommend to use `pyenv` to install and manage your python installation. [_What pyenv does...?_](https://github.com/pyenv/pyenv#what-pyenv-does)**

Using a different version may result in unexpected result and tests failure.

#### Using `pyenv`

To install set up `pyenv`, see [pyenv README](https://github.com/pyenv/pyenv).

Once installed, the following command should install the right version:

```sh
pyenv install
```

#### Without `pyenv`

If you prefer to handle the installation and management yourself, or through another package manager, refer to the file `.python-version` to know the version of python this project rely on.

** NOTE: If you are using the `venv`, you have to call the `activate` command

### Installing the dependency manager

[Poetry](https://python-poetry.org/) is a dependency manager and python virtual environment rolled up in to one very
easy to use tool; very much like `npm`. It's an alternative to using `requirements.txt` or `pip` and `pyenv`.

To get up and running first make sure poetry is installed:

```sh
curl -sSL https://install.python-poetry.org | python3 - --version 1.2.0
```

### Installing the project dependencies

Typically, the system test repository which contains two poetry files, `poetry.lock` and `pyproject.toml`. These contain the packages and the dependencies required to run the tests.

To install all the dependencies in a 'virtual' python environment:

```sh
poetry install
```

### Using of the project environment

To use that environment you can either prefix all your commands with `poetry run`, or start a shell with

```sh
poetry shell
```

This will create a virtual environment hash which can be used inside your IDE to reference the interpreter and dependencies

## 4. Running the system tests

System tests have been developed with `pytest`. Therefore, this test manager must be used to run the tests in both IDEs and at CLI else the tests will not run.

You don't need to install `pytest` yourself, as it's installed via the `poetry` dependency manager. Not using the one from the virtual environment may result in unexpected result and test failures.

For more information on pytest features and CLI options, see [pytest documentation](https://docs.pytest.org/en/7.1.x/).

### Using the CLI

`pytest` should be run inside the `poetry` virtual environment:

#### Inside a `poetry` shell

```sh
# Loading a shell with the virtual environment configured
poetry shell
# Calling the pytest installed in the virtual environment
pytest
```

#### From host shell

```sh
# Calling the pytest installed in the virtual environment without starting a shell
poetry run pytest
```

#### Typical pytest executions

- `pytest -m smoke - runs all tests marked "smoke"` - runs a subset of the tests for a quick overview (runs on PR on Jenkins).
- `pytest governance/test_assets.py` - runs all tests within module
- `pytest -k test_enforce_max_lifetime_deposit` - runs single test
- `pytest -k <pattern>` - runs all tests containing <pattern>

### Using JetBrains PyCharm IDE

A tutorial to configure your PyCharm IDE can be found on [JetBrains documentation](https://www.jetbrains.com/help/pycharm/poetry.html).

1. Python interpreter - select the poetry virtual environment to use dependencies installed.
2. Working directory - starting point for pytest discovery process.
3. Pytest Run/Debug configuration
   ![pycharm-example.png](pycharm-example.png)
