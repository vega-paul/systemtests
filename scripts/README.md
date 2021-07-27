# Run system-tests locally and on Jenkins

You can run `system-tests` on the Jenkins server and your local computer using the same scripts.

You can decide if you want to run all tests, a sub-set or one specific test.

You can also change the tested network by specifying the number of validator and non-validator nodes.

## Run in Jenkins

You can trigger the system-tests on Jenkins from [https://jenkins.ops.vega.xyz](https://jenkins.ops.vega.xyz/job/dockerised-system-tests/).

This starts a Jenkins job (pipeline) which is defined in [Jenkinsfile](../Jenkinsfile). If you need to modify steps or something, please do modify the Jenkinsfile and merge to `develop` branch.

## Run locally on your machine

Important: you need to have Docker installed on your computer.

You might need to run:
```bash
docker login https://docker.pkg.github.com
```
And use a `Personal access tokens` with `read:packages Download packages from GitHub Package Registry` permissions.
To generate a new token, open [github token settings](https://github.com/settings/tokens), hit `Generate New Token`, and tick `read:packages` option.

Setup:
* You need to checkout four repositories:
 - [Vega core](https://github.com/vegaprotocol/vega),
 - [core protos](https://github.com/vegaprotocol/protos),
 - [devops-infra](https://github.com/vegaprotocol/devops-infra/),
 - [system-tests](https://github.com/vegaprotocol/system-tests/).
* All three repositories needs to be in the same directory, i.e.:
```bash
$ ls -lah [my-src-dir]
drwxr-xr-x   devops-infra
drwxr-xr-x   system-tests
drwxr-xr-x   vega
drwxr-xr-x   protos
```

To run tests:
```bash
cd system-tests/scripts

# First validate your setup
make check

# Prepare: download dependencies
# run this step once a week, or more often
make prepare

# Build: compile vega core + build proto files (used by tests)
make build
# alternatively Rebuild: compile vega core only (no proto re-build)
# Note: you need to build proto files at least once
make rebuild

# Start dockerised-vega
# Note: you need to stop/start dockerised-vega each time you rebuild vega core
make start

# Test - you can repeat this step
export TEST_FUNCTION=""
export TEST_DIRECTORY="CoreTesting/bvt"
make test

# Stop dockerised-vega
make stop
```

By default, `make start` starts the environment with one validator node. You can change this with `VALIDATOR_NODE_COUNT` and `NON_VALIDATOR_NODE_COUNT` environment variables.
```bash
make stop
export VALIDATOR_NODE_COUNT=4
export NON_VALIDATOR_NODE_COUNT=2
make start
```

Explore [Makefile](Makefile) to see more configuration options.

## Useful tips

### Run multiple tests by name

The `TEST_FUNCTION` environment variable is passed to `pytest` as `-k` argument and as which support its `matching` engine, which support these keywords: `and`, `or`, `not` and parentheses. Read more in [official docs](https://docs.pytest.org/en/stable/example/markers.html#using-k-expr-to-select-tests-based-on-their-name).

Example:
```bash
TEST_FUNCTION="test_IncreaseInvalidCommitRejected or test_IncreaseValidCommit" make test
```

### Rebuild proto files only

You don't have to `make rebuild` (which rebuilds Vega core and proto files). You can run `make build-test-proto`, which will rebuild only proto files for your tests to use.

### Default test directory

By default `TEST_DIRECTORY` is set to `CoreTesting/bvt`. But if you specify `TEST_FUNCTION`, the default directory changes to `CoreTesting`. Note that you can use both `TEST_FUNCTION` and `TEST_DIRECTORY` at the same time; only tests matching both conditions will be run.
