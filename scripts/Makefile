# Makefile
unquote = $(patsubst "%,%,$(patsubst %",%,$(1)))


SHELL := /usr/bin/env bash

# WORK_DIR is a parent dir to all required repos.
# Note: repos can be checked out to sub-sub-sub directories of WORK_DIR
#       this limitation is caused by docker volume mapping
WORK_DIR=$(shell cd "$(PWD)/../.." && pwd)
WSL2_DETECTED=$(shell uname -a | grep WSL)

SYSTEM_TEST_DIR ?= "${WORK_DIR}/system-tests"
VEGA_DIR ?= "${WORK_DIR}/vega"
VEGATOOLS_DIR ?= "${WORK_DIR}/vegatools"
VEGACAPSULE_DIR ?= "${WORK_DIR}/vegacapsule"
VEGACAPSULE_BIN_LINUX ?= "${SYSTEM_TEST_DIR}/vegacapsule-bin-linux"
VEGA_BIN_LINUX ?= "${SYSTEM_TEST_DIR}/vega-bin-linux"
VEGACAPSULE_BIN ?= "${SYSTEM_TEST_DIR}/vegacapsule-bin"
VEGACAPSULE_CONFIG_FILENAME ?= "${SYSTEM_TEST_DIR}/vegacapsule/capsule_config_network_infra.hcl"
TOKEN_PASSPHRASE_FILE ?= ${SYSTEM_TEST_DIR}/vegacapsule/api-token-passphrase-file
TESTS_DIR ?= "$(WORK_DIR)/networkdata"
GOBIN ?= ""
GOPATH ?= $(shell go env GOPATH)
TEST_EXTRA_PYTEST_ARGS ?= ""
NO_DATA_NODE_TEST_CASE ?= ""

# patch for wsl2. If the WSL2_DETECTED variable is not
# empty export hostname as VEGACAPSULE_NET_ADDR
ifeq ($(strip $(WSL2_DETECTED)),)
	VEGACAPSULE_NET_ADDR ?= ""
else
	VEGACAPSULE_NET_ADDR ?= $(shell hostname -I | awk '{print $1}')
endif

UID=$(shell id -u)
GID=$(shell id -g)

SYSTEM_TESTS_LNL_STATE ?= "${SYSTEM_TEST_DIR}/tests/LNL/system_state"

export GOARCH=$(shell go env GOARCH)

# Input arguments
SYSTEM_TESTS_ENV ?= "127.0.0.1"
VALIDATOR_NODE_COUNT ?= 2
NON_VALIDATOR_NODE_COUNT ?= 1
ifdef TEST_MARK
	TEST_DIRECTORY ?= "tests"
else
	TEST_MARK = ""
	TEST_DIRECTORY ?= "tests"
endif
TEST_FUNCTION ?= ""


# Vegacapsule requires GOBIN to install binaries, sometimes we can deduct it from GOPATH
ifeq ($(GOBIN),"")
ifneq ($(GOPATH),)
	export GOBIN="${GOPATH}/bin"
endif
endif

# Jenkins
TESTNET_NAME ?= "testnet"
NETWORK_HOME_PATH ?= "${TESTS_DIR}/${TESTNET_NAME}"
VEGA_LOG_LEVEL ?= Info

# https://www.gnu.org/software/make/manual/make.html#Variables_002fRecursion
export PATH := $(TESTS_DIR):$(PATH)

.PHONY: default
default: check

.PHONY: check
check:
	@echo "Check local environment: Start"
	@echo "WORK_DIR=${WORK_DIR}"
	@echo "SYSTEM_TEST_DIR=${SYSTEM_TEST_DIR}"
	@echo "VEGA_DIR=${VEGA_DIR}"
	@echo "VEGATOOLS_DIR=${VEGATOOLS_DIR}"
	@echo "GOPATH=${GOPATH}"
	@echo "GOOS=${GOOS}"
	@echo "GOARCH=${GOARCH}"
	@echo "GOPROXY=${GOPROXY}"
	@echo "SYSTEM_TESTS_ENV=${SYSTEM_TESTS_ENV}"
	@echo "VALIDATOR_NODE_COUNT=${VALIDATOR_NODE_COUNT}"
	@echo "NON_VALIDATOR_NODE_COUNT=${NON_VALIDATOR_NODE_COUNT}"
	@echo "TEST_FUNCTION=${TEST_FUNCTION}"
	@echo "TEST_DIRECTORY=${TEST_DIRECTORY}"
	@echo "TEST_MARK=${TEST_MARK}"
	@echo "TEST_EXTRA_PYTEST_ARGS=${TEST_EXTRA_PYTEST_ARGS}"
	@echo "UID=${UID}"
	@echo "GID=${GID}"
	@echo "VEGA_LOG_LEVEL=${VEGA_LOG_LEVEL}"
	@echo "VEGACAPSULE_CONFIG_FILENAME=${VEGACAPSULE_CONFIG_FILENAME}"
	@echo "TESTS_DIR=${TESTS_DIR}"
	@echo "NETWORK_HOME_PATH=${NETWORK_HOME_PATH}"
	@echo "MAINNET_TEST_CASE=${MAINNET_TEST_CASE}"
	@echo "VEGACAPSULE_DIR=${VEGACAPSULE_DIR}"
	@echo "VEGACAPSULE_NET_ADDR=${VEGACAPSULE_NET_ADDR}"
	@echo "GOBIN=${GOBIN}"
	@echo "NO_DATA_NODE_TEST_CASE=${NO_DATA_NODE_TEST_CASE}"
	@echo "PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=${PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION}"

	@if [ ! -d "${SYSTEM_TEST_DIR}" ]; then \
		echo -e "\n\tError: missing system-tests repo.\n\tPlease checkout system-tests into ${SYSTEM_TEST_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${VEGA_DIR}" ]; then \
		echo -e "\n\tError: missing vega core repo.\n\tPlease checkout vega core into ${VEGA_DIR}.\n"; \
		exit 1; \
	fi
	@if ! which poetry; then \
		echo -e "\n\tError: No poetry installed. Install it manually on your computer.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${VEGACAPSULE_DIR}" ]; then \
		echo -e "\n\tError: missing vegacapsule directory. \n\tPlease checkout vegacapsule into ${VEGACAPSULE_DIR}.\n"; \
		exit 1; \
	fi;
	@if [ ! -e "${SYSTEM_TEST_DIR}/vegacapsule/capsule_config.hcl" ]; then \
		echo -e "\n\tError: The ${SYSTEM_TEST_DIR}/vegacapsule/capsule_config.hcl file is missing.\n"; \
		exit 1; \
	fi;
	@if [ -z "${GOBIN}" ]; then \
		echo -e "\n\tError: the GOBIN environment variable is not set.\n\tPlease set it to your go binaries path(usually: <home-path>/go/bin)"; \
		exit 1; \
	fi;
	@echo "=== Check Successful ==="
	@echo "Check local environment: End"


.PHONY: vegacapsule-prepare
vegacapsule-prepare:
	@echo "Preparing environment for vegacapsule: Start"
	@mkdir -p "${TESTS_DIR}"
	@echo "=== Prepare successful ==="
	@echo "Preparing environment for vegacapsule: End"


.PHONY: build-vegacapsule
build-vegacapsule:
	@echo "Build vegacapsule: Start"
	@cd "${VEGACAPSULE_DIR}" && GOOS="" go build -o ./vegacapsule-${GOARCH} ./main.go
	@cd "${VEGACAPSULE_DIR}" && GOOS="linux" go build -o ./vegacapsule-linux ./main.go
	@echo "Build vegacapsule: End"


.PHONY: build-vega-tools
build-vega-tools:
	@echo "Build vegatools: Start"
	@cd "${VEGATOOLS_DIR}" && GOOS="" go build -o ./vegatools-${GOARCH} ./main.go
	@echo "Build vegatools: End"


.PHONY: build-vega-core
build-vega-core:
	@echo "Build vega core: Start"
	@cd "${VEGA_DIR}" && echo "Version is"`cat version/version.go | grep 'v[0-9].'` | sed 's/cliVersion = //g'
	@cd "${VEGA_DIR}" && GOOS="" go build -o ./vega-${GOARCH} ./cmd/vega
	@cd "${VEGA_DIR}" && GOOS="linux" go build -o ./vega-linux ./cmd/vega
	@echo "Build vega core: End"

.PHONY: build-vega-core-upgrade-version
build-vega-core-upgrade-version:
	@echo "Building vega core upgrade version: Start"
	@echo "Modifying vega version.go"
	@cd "${VEGA_DIR}" && cp version/version.go version/version.go.bk && \
		cat version/version.go | sed 's/"v0.*"/"v99.99.0+dev"/g' > version/version-up.go && \
		rm version/version.go && mv version/version-up.go version/version.go
	@cd "${VEGA_DIR}" && echo "Version is"`cat version/version.go | grep 'v[0-9].'` | sed 's/cliVersion = //g'
	@cd "${VEGA_DIR}" && GOOS="" go build -o ./vega-v99.99.0+dev-${GOARCH} ./cmd/vega
	@cd "${VEGA_DIR}" && GOOS="linux" go build -o ./vega-v99.99.0+dev-linux ./cmd/vega
	@echo "Resetting vega version.go"
	@cd "${VEGA_DIR}" && mv version/version.go.bk version/version.go
	@echo "Building vega core upgrade version: End"

.PHONY: build-visor
build-visor:
	@echo "Build visor: Start"
	@cd "${VEGA_DIR}" && GOOS="" go build -o ./visor-${GOARCH} ./cmd/visor
	@echo "Build visor core: End"

.PHONY: build-toxiproxy
build-toxiproxy:
	@echo "Build toxiproxy: Start"
	@cd "${TESTS_DIR}" && GOBIN="${TESTS_DIR}" go install github.com/Shopify/toxiproxy/v2/cmd/server@v2.5.0 && mv server toxiproxy
	@cp "${SYSTEM_TEST_DIR}"/toxiproxy.json "${TESTS_DIR}"
	@echo "Build toxiproxy: End"

.PHONY: prepare-tests
prepare-tests:
	@echo "Preparing directory structure for system-tests in ${TESTS_DIR}: Start"
	@rm "${VEGACAPSULE_BIN}" 2> /dev/null || echo "$(call unquote,$(VEGACAPSULE_BIN)) does not need to be removed. Ignoring...";
	@cd "${TESTS_DIR}" \
		&& rm vegacapsule vega visor data-node vegawallet 2> /dev/null || echo "Network binaries do not need to be removed. Ignoring..." \
		&& cp "${VEGACAPSULE_DIR}/vegacapsule-${GOARCH}" "./vegacapsule" \
		&& cp "${VEGACAPSULE_DIR}/vegacapsule-linux" "${VEGACAPSULE_BIN_LINUX}" \
		&& cp "${VEGACAPSULE_DIR}/vegacapsule-${GOARCH}" "${VEGACAPSULE_BIN}" \
		&& cp "${VEGA_DIR}/vega-linux" "${VEGA_BIN_LINUX}" \
		&& cp "${VEGA_DIR}/vega-${GOARCH}" "./vega" \
		&& cp "${VEGA_DIR}/vega-${GOARCH}" "./vega-latest" \
		&& cp "${VEGA_DIR}/vega-v99.99.0+dev-${GOARCH}" "./vega-v99.99.0+dev" \
		&& cp "${VEGA_DIR}/visor-${GOARCH}" "./visor" \
		&& cp "${VEGATOOLS_DIR}/vegatools-${GOARCH}" "./vegatools" \
		&& export PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python
	@echo "=== Prepare successful ==="
	@echo "Preparing directory structure for system-tests in ${TESTS_DIR}: End"

.PHONY: rebuild
rebuild: check \
		 vegacapsule-prepare \
		 build-vegacapsule \
		 build-vega-core \
		 build-vega-core-upgrade-version \
		 build-visor \
		 build-toxiproxy \
		 build-vega-tools \
		 build-test-proto \
		 poetry-install \
		 prepare-tests


.PHONY: poetry-install
poetry-install:
	@echo "Poetry install: Start"
	@cd "$(call unquote,$(SYSTEM_TEST_DIR))" \
		&& PYTHON_KEYRING_BACKEND=keyring.backends.fail.Keyring poetry install --no-interaction
	@poetry run pip3 install git+https://github.com/ethereum/web3.py.git@804682622ff02ba7b9d15c58416b346b3e14f99e
	@echo "Poetry install: End"

# The start-nomad-only has no dependencies because we do not want to run them in jenkins file.
# We need to start nomad as a daemon
.PHONY: start-nomad-only
start-nomad-only:
	@echo "Starting nomad server"
	cd "${TESTS_DIR}" && ./vegacapsule nomad --nomad-config-path "${SYSTEM_TEST_DIR}/vegacapsule/nomad_config.hcl"

.PHONY: start-nomad
start-nomad: \
	rebuild \
	start-nomad-only


.PHONY: cleanup
cleanup: check
	@echo "Cleanup: Start"
	@cd "${TESTS_DIR}" && ./vegacapsule network destroy --home-path "${NETWORK_HOME_PATH}/" || echo "Network already stopped"
	@sleep 2
	@pkill -9 vega || echo "No vega orphan is running"
	@pkill -9 visor || echo "No visor orphan is running"
	@pkill -9 data-node || echo "No data-node orphan is running"
	@pkill -9 tendermint || echo "No tendermint orphan is running"
	@pkill -9 vegawallet || echo "No vegawallet orphan is running"
	@pkill -9 faucet || echo "No faucet orphan is running"
	@pkill -9 toxiproxy || echo "No toxiproxy orphan is running"
	@docker ps --filter name=ganache --filter status=running -aq | xargs docker kill > /dev/null 2>&1 || echo "No ganache orphan is running"
	@docker ps --filter name=postgres --filter status=running -aq | xargs docker kill > /dev/null 2>&1 || echo "No postgress orphan is running"
	@docker ps --filter name=clef --filter status=running -aq | xargs docker kill > /dev/null 2>&1 || echo "No clef orphan is running"
	@echo "Cleanup vegacapsule: End"

# The start network step(generate, start network, setup multisig) is split into multiple steps because
# we are calling them in the jenkins separately. More over, the setup-multisig is not called in all of the
# pipelines (for example we do not call it in the mainnet checkpoint test)
.PHONY: generate-network
generate-network: check
	@echo "Generate network: Start"
	@cp "${TOKEN_PASSPHRASE_FILE}" "${TESTS_DIR}"
	@ls "${TESTS_DIR}"
	@if [ ! -e "${NETWORK_HOME_PATH}" ]; then \
		cd "${TESTS_DIR}" && PATH="${TESTS_DIR}:${PATH}" ./vegacapsule network generate \
			--config-path ${VEGACAPSULE_CONFIG_FILENAME} \
			--home-path ${NETWORK_HOME_PATH} ; \
	fi;
	@echo "Generate network: End"

.PHONY: start-network-only
start-network-only: check
	@echo "Start network: Start"
	@cd "${TESTS_DIR}" && PATH="${TESTS_DIR}:${PATH}" vegacapsule network start --home-path "${NETWORK_HOME_PATH}" --do-not-stop-on-failure;

	@cd "${TESTS_DIR}" && mkdir -p ${NETWORK_HOME_PATH}/smartcontracts \
	&& ./vegacapsule state get-smartcontracts-addresses --home-path "${NETWORK_HOME_PATH}/" \
		> "${NETWORK_HOME_PATH}/smartcontracts/addresses.json" \
	&& ./vegacapsule nodes ls-validators --home-path "${NETWORK_HOME_PATH}/" > "${NETWORK_HOME_PATH}/validators.json"
	@echo "Start network: End"

.PHONY: setup-multisig
setup-multisig:
	@echo "Setup network multisig: Start"
	@cd "${TESTS_DIR}" && ./vegacapsule ethereum wait \
	   && ./vegacapsule ethereum multisig init --home-path "${NETWORK_HOME_PATH}"
	@echo "Setup network multisig: End"

.PHONY: start-network
start-network: \
	generate-network \
	start-network-only \
	setup-multisig

.PHONE: stop-network
stop-network: check
	@echo "Stop vegacapsule network: Start"
	cd "${TESTS_DIR}" && ./vegacapsule network stop --home-path "${NETWORK_HOME_PATH}"
	@echo "Stop vegacapsule network: End"

.PHONY: restart-network
restart-network: \
    cleanup \
    start-network

.PHONY: build-test-proto
build-test-proto:
	@echo "Build test proto: Start"
	@docker run --rm -t \
		-u "${UID}:${GID}" \
		-e "VEGACORE=/workspace/vega" \
		-e "VEGAPROTOS=/workspace/vega/protos/sources" \
		-e "HOME=/tmp" \
		-v "${SYSTEM_TEST_DIR}:/workspace/system-tests" \
		-v "${VEGA_DIR}:/workspace/vega" \
		-w "/workspace/system-tests" \
		vegaprotocol/grpc-plugins:latest \
			make proto
	@echo "Build test proto: End"


.PHONY: run-tests
run-tests: check
	@echo "Run tests: Start"
	export PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python && \
	cd "$(call unquote,$(SYSTEM_TEST_DIR))" \
		&& poetry run pytest -v \
			-rs \
			--instafail \
			--junitxml "$(call unquote,$(SYSTEM_TEST_DIR))/build/test-reports/system-test-results.xml" \
			$(call unquote,$(TEST_EXTRA_PYTEST_ARGS)) \
			-k "$(call unquote,$(TEST_FUNCTION))" \
			-m "$(call unquote,$(TEST_MARK))" \
			$(call unquote,$(TEST_DIRECTORY))
	@echo "See the detailed results in: $(call unquote,$(SYSTEM_TEST_DIR))/build/test-reports/system-test-results.xml"
	@echo "Run tests: End"


.PHONY: print-docker-containers-logs
print-docker-containers-logs:
	@echo "Print Docker Container Logs: Start"
	@docker ps -a \
		--format "{{.Names}}" \
		| while read -r cid ; do \
			echo "==== DOCKER INSPECT '$$cid' ====" ; \
			docker inspect "$$cid" ; \
			echo "==== DOCKER LOGS '$$cid' ====" ; \
			docker logs $$cid ; \
			echo "==== DOCKER END '$$cid' ====" ; \
		done
	@echo "Print Docker Container Logs: End"

.PHONY: build-binaries
build-binaries: rebuild


test: run-tests
tests: test
vegacapsule-test: test
log: print-docker-containers-logs
logs: log
vegacapsule-cleanup: cleanup
vegacapsule-generate-network: generate-network
vegacapsule-setup-multisig: setup-multisig
vegacapsule-start-network: start-network
vegacapsule-start-network-only: start-network-only
vegacapsule-stop-network: stop-network
vegacapsule-start-nomad: start-nomad
vegacapsule-start-nomad-only: start-nomad-only
vegacapsule-build-vega-core: build-vega-core
vegacapsule-build-data-node: build-data-node
vegacapsule-build-vega-wallet: build-vega-wallet
vegacapsule-build-vegacapsule: build-vegacapsule
vegacapsule-build-visor: build-visor
prepare: check
