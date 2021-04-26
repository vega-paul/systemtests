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

Setup:
* You need to checkout three repositories:
 - [Vega core](https://github.com/vegaprotocol/vega),
 - [devops-infra](https://github.com/vegaprotocol/devops-infra/),
 - [system-tests](https://github.com/vegaprotocol/system-tests/).
* All three repositories needs to be in the same directory, i.e.:
```bash
$ ls -lah [my-src-dir]
drwxr-xr-x   devops-infra
drwxr-xr-x   system-tests
drwxr-xr-x   vega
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
export TEST_FUNCTION_NAME=""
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
