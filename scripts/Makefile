# Makefile

SHELL := /usr/bin/env bash

# WORK_DIR is a parent dir to all required repos.
# Note: repos can be checked out to sub-sub-sub directories of WORK_DIR
#       this limitation is caused by docker volume mapping
WORK_DIR=$(shell cd "$(PWD)/../.." && pwd)
WSL2_DETECTED=$(shell uname -a | grep WSL)

SYSTEM_TEST_DIR ?= "${WORK_DIR}/system-tests"
VEGA_CORE_DIR ?= "${WORK_DIR}/vega"
VEGA_WALLET_DIR ?= "${WORK_DIR}/vegawallet"
DATA_NODE_DIR ?= "${WORK_DIR}/data-node"
PROTOS_DIR ?= "${WORK_DIR}/protos"
DEVOPS_DIR ?= "${WORK_DIR}/devops-infra"
VEGATOOLS_DIR ?= "${WORK_DIR}/vegatools"
VEGACAPSULE_DIR ?= "${WORK_DIR}/vegacapsule"
VEGACAPSULE_BIN_LINUX ?= "${SYSTEM_TEST_DIR}/vegacapsule-bin-linux"
VEGACAPSULE_BIN ?= "${SYSTEM_TEST_DIR}/vegacapsule-bin"
VEGACAPSULE_CONFIG_FILENAME="capsule_config.hcl"
TESTS_DIR ?= "$(WORK_DIR)/tests"
GOBIN ?= ""
GOPATH ?= $(shell go env GOPATH)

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

# set value only if not set
DOCKER_GOCACHE ?= "${SYSTEM_TEST_DIR}/go/cache"

# always compile for docker containers
export GO111MODULE=on
export CGO_ENABLED=0
export GOOS=linux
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

ifeq ($(DV_MAINNET),true)
	smartcontractsmount=
endif

# Vegacapsule requires GOBIN to install binaries, sometimes we can deduct it from GOPATH
ifeq ($(GOBIN),"")
ifneq ($(GOPATH),)
	export GOBIN="${GOPATH}/bin"
endif
endif

# Jenkins
SYSTEM_TESTS_PORTBASE ?= 1000
SYSTEM_TESTS_DOCKER_IMAGE_TAG ?= "local"
VEGA_CORE_IMAGE_TAG ?= "$(SYSTEM_TESTS_DOCKER_IMAGE_TAG)"
VEGA_WALLET_IMAGE_TAG ?= "$(SYSTEM_TESTS_DOCKER_IMAGE_TAG)"
DATA_NODE_IMAGE_TAG ?= "$(SYSTEM_TESTS_DOCKER_IMAGE_TAG)"

DOCKERISED_VEGA_NAME ?= "st-$(SYSTEM_TESTS_DOCKER_IMAGE_TAG)"
ifdef USE_VEGACAPSULE
	NETWORK_HOME_PATH ?= "${TESTS_DIR}/testnet"
else
	USE_VEGACAPSULE ?= ""
	NETWORK_HOME_PATH ?= "${HOME}/dockerised-${DOCKERISED_VEGA_NAME}"
endif


# In the mainnet case, we have no smartcontracts file to mount.
smartcontractsmount=-v "${NETWORK_HOME_PATH}/smartcontracts/addresses.json:/workspace/addresses.json"

VEGA_LOG_LEVEL ?= Info

.PHONY: default
default: check

.PHONY: check
check:
	@echo "Check local environment: Start"
	@echo "WORK_DIR=${WORK_DIR}"
	@echo "SYSTEM_TEST_DIR=${SYSTEM_TEST_DIR}"
	@echo "VEGA_CORE_DIR=${VEGA_CORE_DIR}"
	@echo "VEGA_WALLET_DIR=${VEGA_WALLET_DIR}"
	@echo "DATA_NODE_DIR=${DATA_NODE_DIR}"
	@echo "DEVOPS_DIR=${DEVOPS_DIR}"
	@echo "VEGATOOLS_DIR=${VEGATOOLS_DIR}"
	@echo "DOCKER_GOCACHE=${DOCKER_GOCACHE}"
	@echo "GOPATH=${GOPATH}"
	@echo "GOPRIVATE=${GOPRIVATE}"
	@echo "GO111MODULE=${GO111MODULE}"
	@echo "CGO_ENABLED=${CGO_ENABLED}"
	@echo "GOOS=${GOOS}"
	@echo "GOARCH=${GOARCH}"
	@echo "GOPROXY=${GOPROXY}"
	@echo "SYSTEM_TESTS_ENV=${SYSTEM_TESTS_ENV}"
	@echo "VALIDATOR_NODE_COUNT=${VALIDATOR_NODE_COUNT}"
	@echo "NON_VALIDATOR_NODE_COUNT=${NON_VALIDATOR_NODE_COUNT}"
	@echo "DOCKERISED_VEGA_NAME=${DOCKERISED_VEGA_NAME}"
	@echo "SYSTEM_TESTS_PORTBASE=${SYSTEM_TESTS_PORTBASE}"
	@echo "SYSTEM_TESTS_DOCKER_IMAGE_TAG=${SYSTEM_TESTS_DOCKER_IMAGE_TAG}"
	@echo "VEGA_CORE_IMAGE_TAG=${VEGA_CORE_IMAGE_TAG}"
	@echo "DATA_NODE_IMAGE_TAG=${DATA_NODE_IMAGE_TAG}"
	@echo "TEST_FUNCTION=${TEST_FUNCTION}"
	@echo "TEST_DIRECTORY=${TEST_DIRECTORY}"
	@echo "TEST_MARK=${TEST_MARK}"
	@echo "UID=${UID}"
	@echo "GID=${GID}"
	@echo "VEGA_LOG_LEVEL=${VEGA_LOG_LEVEL}"
	@echo "USE_VEGACAPSULE=${USE_VEGACAPSULE}"
	@echo "NETWORK_HOME_PATH=${NETWORK_HOME_PATH}"
	@echo "smartcontractsmount=${smartcontractsmount}"
	@echo "DV_MAINNET=${DV_MAINNET}"

	@if [ ! -d "${SYSTEM_TEST_DIR}" ]; then \
		echo -e "\n\tError: missing system-tests repo.\n\tPlease checkout system-tests into ${SYSTEM_TEST_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${VEGA_CORE_DIR}" ]; then \
		echo -e "\n\tError: missing vega core repo.\n\tPlease checkout vega core into ${VEGA_CORE_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${VEGA_WALLET_DIR}" ]; then \
		echo -e "\n\tError: missing vega wallet repo.\n\tPlease checkout vega core into ${VEGA_CORE_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${DATA_NODE_DIR}" ]; then \
		echo -e "\n\tError: missing data-node repo.\n\tPlease checkout data-node into ${DATA_NODE_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${PROTOS_DIR}" ]; then \
		echo -e "\n\tError: missing protos repo.\n\tPlease checkout protos into ${PROTOS_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${DEVOPS_DIR}" ]; then \
		echo -e "\n\tError: missing devops-infra repo.\n\tPlease checkout devops-infra into ${DEVOPS_DIR}.\n"; \
		exit 1; \
	fi
	@echo "=== Check Successful ==="
	@echo "Check local environment: End"


.PHONY: vegacapsule-check
vegacapsule-check:
	@echo "Additional check steps for vegacapsule: Start"
	@echo "VEGACAPSULE_DIR=${VEGACAPSULE_DIR}"
	@echo "USE_VEGACAPSULE=${USE_VEGACAPSULE}"
	@echo "VEGACAPSULE_NET_ADDR=${VEGACAPSULE_NET_ADDR}"
	@echo "GOBIN=${GOBIN}"
	@if [ ! -d "${VEGACAPSULE_DIR}" ]; then \
		echo -e "\n\tError: missing vegacapsule directory. \n\tPlease checkout vegacapsule into ${VEGACAPSULE_DIR}.\n"; \
		exit 1; \
	fi;
	@if [ "${USE_VEGACAPSULE}" == "" ]; then \
		echo -e "\n\tError: the USE_VEGACAPSULE environment variable is not set.\n\tPlease set it to 'true'.\n"; \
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

	@echo "=== Check successful ==="
	@echo "Additional check steps for vegacapsule: End"


.PHONE: vegacapsule-prepare
vegacapsule-prepare:
	@echo "Preparing environment for vegacapsule: Start"
	@mkdir -p "${TESTS_DIR}"
	@echo "=== Prepare successful ==="
	@echo "Preparing environment for vegacapsule: End"



.PHONY: vegacapsule-build-vegacapsule
vegacapsule-build-vegacapsule:
	@echo "Build vegacapsule: Start"
	@cd "${VEGACAPSULE_DIR}" && go mod vendor && GOOS="" go build -o ./vegacapsule-${GOARCH} ./main.go
	@cd "${VEGACAPSULE_DIR}" && GOOS="linux" go build -o ./vegacapsule-linux ./main.go
	@echo "Build vegacapsule: End"


.PHONY: vegacapsule-build-vega-tools
vegacapsule-build-vega-tools:
	@echo "Build vegatools: Start"
	@cd "${VEGATOOLS_DIR}" && go mod vendor && GOOS="" go build -o ./vegatools-linux-${GOARCH} ./main.go
	@echo "Build vegatools: End"


.PHONY: vegacapsule-build-vega-core
vegacapsule-build-vega-core:
	@echo "Build vega core: Start"
	@cd "${VEGA_CORE_DIR}" && go mod vendor && GOOS="" go build -o ./cmd/vega/vega-linux-${GOARCH} ./cmd/vega
	@echo "Build vega core: End"

.PHONY: vegacapsule-build-data-node
vegacapsule-build-data-node:
	@echo "Build data-node: Start"
	@cd "${DATA_NODE_DIR}" && go mod vendor && GOOS="" go build -o ./cmd/data-node/data-node-linux-${GOARCH} ./cmd/data-node
	@echo "Build data-node: End"
	
.PHONY: vegacapsule-build-vega-wallet
vegacapsule-build-vega-wallet:
	@echo "Build vega wallet: Start"
	@cd "${VEGA_WALLET_DIR}" && go mod vendor && GOOS="" go build -o "./vegawallet-${GOARCH}" ./main.go
	@echo "Build vega wallet: End"

.PHONE: vegacapsule-rebuild
vegacapsule-rebuild: vegacapsule-check \
		 vegacapsule-prepare \
		 vegacapsule-build-vegacapsule \
		 vegacapsule-build-vega-core \
		 vegacapsule-build-data-node \
		 build-vega-tools \
		 vegacapsule-build-vega-wallet \
		 prepare-test-docker-image \
		 build-test-proto
	@echo "Preparing directory structure for system-tests in ${TESTS_DIR}: Start"
	@rm "${VEGACAPSULE_BIN}" > /dev/null || echo "OK";
	@cd "${TESTS_DIR}" \
		&& rm vegacapsule vega data-node vegawallet > /dev/null || echo "OK" \
		&& cp "${VEGACAPSULE_DIR}/vegacapsule-${GOARCH}" "./vegacapsule" \
		&& cp "${VEGACAPSULE_DIR}/vegacapsule-linux" "${VEGACAPSULE_BIN_LINUX}" \
		&& cp "${VEGACAPSULE_DIR}/vegacapsule-${GOARCH}" "${VEGACAPSULE_BIN}" \
		&& cp "${VEGA_CORE_DIR}/cmd/vega/vega-linux-${GOARCH}" "./vega" \
		&& cp "${DATA_NODE_DIR}/cmd/data-node/data-node-linux-${GOARCH}" "./data-node" \
		&& cp "${VEGA_WALLET_DIR}/vegawallet-${GOARCH}" "./vegawallet"
	@echo "=== Prepare successful ==="
	@echo "Preparing directory structure for system-tests in ${TESTS_DIR}: End"


.PHONE: vegacapsule-start-nomad
vegacapsule-start-nomad: vegacapsule-rebuild
	@echo "Starting nomad server"
	cd "${TESTS_DIR}" && ./vegacapsule nomad

.PHONE: vegacapsule-build
vegacapsule-build: vegacapsule-rebuild

.PHONE: vegacapsule-test
vegacapsule-test: vegacapsule-check test 

.PHONE: vegacapsule-cleanup
vegacapsule-cleanup: vegacapsule-check
	@echo "Cleanup vegacapsule: Start"
	@cd "${TESTS_DIR}" && ./vegacapsule network stop --home-path "${TESTS_DIR}/testnet/" 2> /dev/null || echo "Network already stoped"
	@rm -rf "${TESTS_DIR}/testnet" 2> /dev/null || echo "No need to remove ${TESTS_DIR}/testnet"
	@sleep 2
	@pkill -9 vega || echo "No vega orphan is running"
	@pkill -9 data-noda || echo "No data-noda orphan is running"
	@pkill -9 tendermint || echo "No tendermint orphan is running"
	@pkill -9 vegawallet || echo "No vegawallet orphan is running"
	@pkill -9 faucet || echo "No faucet orphan is running"
	@docker ps --filter name=ganache --filter status=running -aq | xargs docker kill > /dev/null 2>&1 || echo "No ganache orphan is running"
	@docker ps --filter name=postgres --filter status=running -aq | xargs docker kill > /dev/null 2>&1 || echo "No ganache orphan is running"
	@echo "Cleanup vegacapsule: End"

.PHONE: vegacapsule-start-network
vegacapsule-start-network: vegacapsule-check
	@if [ -e "${TESTS_DIR}/testnet" ]; then \
		cd "${TESTS_DIR}" && ./vegacapsule network stop --home-path "${TESTS_DIR}/testnet/" 2> /dev/null; \
		./vegacapsule network start --home-path "${TESTS_DIR}/testnet/"; \
	else \
		cd "${TESTS_DIR}" && ./vegacapsule network bootstrap \
			--config-path "${SYSTEM_TEST_DIR}/vegacapsule/${VEGACAPSULE_CONFIG_FILENAME}" \
			--home-path ${TESTS_DIR}/testnet || rm -rf "${TESTS_DIR}/testnet"; \
	fi;

	@cd "${TESTS_DIR}" && ./vegacapsule ethereum wait \
		&& mkdir -p ${TESTS_DIR}/testnet/smartcontracts \
		&& ./vegacapsule state get-smartcontracts-addresses --home-path "${TESTS_DIR}/testnet/" \
			> "${TESTS_DIR}/testnet/smartcontracts/addresses.json" \
		&& ./vegacapsule nodes ls-validators --home-path "${TESTS_DIR}/testnet/" > "${TESTS_DIR}/testnet/validators.json" \
	\
	&& ./vegacapsule ethereum multisig init --home-path "${TESTS_DIR}/testnet/"
	

.PHONE: vegacapsule-stop-network
vegacapsule-stop-network: vegacapsule-check
	@echo "Stop vegacapsule network: Start"
	cd "${TESTS_DIR}" && ./vegacapsule network stop --home-path "${TESTS_DIR}/testnet/"
	@echo "Stop vegacapsule network: End"


.PHONY: prepare-docker-pull
prepare-docker-pull:
	@echo "Pull docker images: Start"
	@for pkg in \
		ghcr.io/vegaprotocol/devops-infra/cipipeline:1.16.2 \
		ghcr.io/vegaprotocol/devops-infra/cipipeline:latest \
		ghcr.io/vegaprotocol/devops-infra/geth:1.10.8 \
		ghcr.io/vegaprotocol/devops-infra/grpc-plugins:1.41.0 \
		ghcr.io/vegaprotocol/devops-infra/dlv:1.6.1 \
		ghcr.io/vegaprotocol/vega/vega:develop \
		ghcr.io/vegaprotocol/data-node/data-node:develop ; \
	do \
		echo ">> Pulling $$pkg" ; \
		docker pull "$$pkg" || exit 1 ; \
	done
	@"${DEVOPS_DIR}/scripts/dockerisedvega.sh" pull
	@echo "Pull docker images: End"


.PHONY: prepare-go-dirs
prepare-go-dirs:
	@echo "Prepare Go directories: Start"
	@mkdir -p "${DOCKER_GOCACHE}"
	@echo "Prepare Go directories: End"


.PHONY: prepare-test-docker-image
# NB: This shouldn't really depend on build-vega-tools, but the Jenkins pipeline currently
#     doesn't call 'make build-vega-tools'. TODO: add that once this has bedded in.
prepare-test-docker-image: build-vega-tools
	@echo "Build test docker image: Start"
	@docker build \
		-f "${SYSTEM_TEST_DIR}/docker/test.dockerfile" \
		-t "system-tests:${SYSTEM_TESTS_DOCKER_IMAGE_TAG}" \
		"${SYSTEM_TEST_DIR}"
	@echo "Build test docker image: End"


.PHONY: prepare
prepare: check \
		 prepare-docker-pull \
		 prepare-go-dirs \
		 prepare-test-docker-image

.PHONY: build-vega-tools
build-vega-tools:
	@echo "Build vegatools: Start"
	@cd "${VEGATOOLS_DIR}" && go build -o ./vegatools-linux-${GOARCH} ./main.go
	@echo "Build vegatools: End"


.PHONY: build-vega-core
build-vega-core:
	@echo "Build vega core: Start"
	@cd "${VEGA_CORE_DIR}" && go build -o ./cmd/vega/vega-linux-${GOARCH} ./cmd/vega
	@echo "Build vega core: End"


.PHONY: build-vega-core-docker-image
build-vega-core-docker-image:
	@echo "Build vega core docker image: Start"
	@rm -rf "${VEGA_CORE_DIR}/docker/bin"
	@mkdir -p "${VEGA_CORE_DIR}/docker/bin"
	@cp "${VEGA_CORE_DIR}/cmd/vega/vega-linux-${GOARCH}" "${VEGA_CORE_DIR}/docker/bin/vega"
	@docker build -t "ghcr.io/vegaprotocol/vega/vega:${VEGA_CORE_IMAGE_TAG}" "${VEGA_CORE_DIR}/docker"
	@docker run --rm --entrypoint "" "ghcr.io/vegaprotocol/vega/vega:${VEGA_CORE_IMAGE_TAG}" vega version
	@echo "Build vega core docker image: End"


.PHONY: build-data-node
build-data-node:
	@echo "Build data-node: Start"
	@cd "${DATA_NODE_DIR}" && go build -o ./cmd/data-node/data-node-linux-${GOARCH} ./cmd/data-node
	@echo "Build data-node: End"


.PHONY: build-data-node-docker-image
build-data-node-docker-image:
	@echo "Build data-node docker image: Start"
	@rm -rf "${DATA_NODE_DIR}/docker/bin"
	@mkdir -p "${DATA_NODE_DIR}/docker/bin"
	@cp "${DATA_NODE_DIR}/cmd/data-node/data-node-linux-${GOARCH}" "${DATA_NODE_DIR}/docker/bin/data-node"
	@docker build -t "ghcr.io/vegaprotocol/data-node/data-node:${DATA_NODE_IMAGE_TAG}" "${DATA_NODE_DIR}/docker"
	@docker run --rm "ghcr.io/vegaprotocol/data-node/data-node:${DATA_NODE_IMAGE_TAG}" version
	@echo "Build data-node docker image: End"


.PHONY: build-vega-wallet-docker-image
build-vega-wallet-docker-image:
	@echo "Build vega wallet docker image: Start"
	@docker build -t "vegaprotocol/vegawallet:${DATA_NODE_IMAGE_TAG}" "${VEGA_WALLET_DIR}"
	@docker run --rm "vegaprotocol/vegawallet:${DATA_NODE_IMAGE_TAG}" version
	@echo "Build vega wallet docker image: End"


.PHONY: build-test-proto
build-test-proto:
	@echo "Build test proto: Start"
	@docker run --rm -t \
		-u "${UID}:${GID}" \
		-e "VEGACORE=/workspace/vega" \
		-e "VEGAPROTOS=/workspace/protos" \
		-e "HOME=/tmp" \
		-v "${SYSTEM_TEST_DIR}:/workspace/system-tests" \
		-v "${VEGA_CORE_DIR}:/workspace/vega" \
		-v "${PROTOS_DIR}:/workspace/protos" \
		-w "/workspace/system-tests" \
		"system-tests:${SYSTEM_TESTS_DOCKER_IMAGE_TAG}" \
			bash -c "git config --global --add safe.directory /workspace/protos && make preproto && make proto"
	@echo "Build test proto: End"


.PHONY: build
build: check \
		 build-vega-core \
		 build-vega-core-docker-image \
		 build-vega-wallet-docker-image \
		 build-data-node \
		 build-data-node-docker-image \
		 build-test-proto \
		 build-vega-tools


.PHONY: rebuild
rebuild: check \
		 build-vega-core \
		 build-vega-core-docker-image \
		 build-data-node \
		 build-data-node-docker-image


.PHONY: start-dockerised-vega
start-dockerised-vega:
	@echo "Start dockerised-vega: Start"
	@echo "validators count: ${VALIDATOR_NODE_COUNT}"
	@echo "non-validators count: ${NON_VALIDATOR_NODE_COUNT}"
	@"${DEVOPS_DIR}/scripts/dockerisedvega.sh" \
		--vega-loglevel "${VEGA_LOG_LEVEL}" \
		--prefix "${DOCKERISED_VEGA_NAME}" \
		--vega-version "${VEGA_CORE_IMAGE_TAG}" \
		--vegawallet-version "${VEGA_WALLET_IMAGE_TAG}" \
		--datanode-version "${DATA_NODE_IMAGE_TAG}" \
		--genesis "${SYSTEM_TEST_DIR}/docker/zero-genesis.json" \
		--portbase "${SYSTEM_TESTS_PORTBASE}" \
		--nonvalidators "${NON_VALIDATOR_NODE_COUNT}" \
		--validators "${VALIDATOR_NODE_COUNT}" \
		start
	@echo "Start dockerised-vega: End"


.PHONY: resume-restart-dockerised-vega
resume-restart-dockerised-vega:
	@echo "Resume-Retart dockerised-vega: Start"
	@echo "validators count: ${VALIDATOR_NODE_COUNT}"
	@echo "non-validators count: ${NON_VALIDATOR_NODE_COUNT}"
	@"${DEVOPS_DIR}/scripts/dockerisedvega.sh" \
		--vega-loglevel "${VEGA_LOG_LEVEL}" \
		--prefix "${DOCKERISED_VEGA_NAME}" \
		--vega-version "${VEGA_CORE_IMAGE_TAG}" \
		--vegawallet-version "${VEGA_WALLET_IMAGE_TAG}" \
		--datanode-version "${DATA_NODE_IMAGE_TAG}" \
		--genesis "${SYSTEM_TEST_DIR}/docker/zero-genesis.json" \
		--portbase "${SYSTEM_TESTS_PORTBASE}" \
		--nonvalidators "${NON_VALIDATOR_NODE_COUNT}" \
		--validators "${VALIDATOR_NODE_COUNT}" \
		--resume \
		restart
	@echo "Resume-Restart dockerised-vega: End"


.PHONY: stop-dockerised-vega
stop-dockerised-vega:
	@echo "Stop dockerised-vega: Start"
	@"${DEVOPS_DIR}/scripts/dockerisedvega.sh" \
		--prefix "${DOCKERISED_VEGA_NAME}" \
		stop
	@echo "Stop dockerised-vega: End"


.PHONY: run-tests
run-tests:
	@touch "${VEGACAPSULE_BIN}"
	@echo "Run tests: Start"
	@docker run --rm -t \
		-u "${UID}:${GID}" \
		-e "PYTHONPATH=/workspace" \
		-e "SYSTEM_TESTS_PORTBASE=${SYSTEM_TESTS_PORTBASE}" \
		-e "NON_VALIDATOR_NODE_COUNT=${NON_VALIDATOR_NODE_COUNT}" \
		-e "VALIDATOR_NODE_COUNT=${VALIDATOR_NODE_COUNT}" \
		-e "SYSTEM_TESTS_LNL_STATE=/lnl_system_state" \
		-e "SYSTEM_TESTS_LNL_LOAD_TIMEOUT=${SYSTEM_TESTS_LNL_LOAD_TIMEOUT}" \
		-e "PATH=$$PATH:/vegatools" \
		-e "SMART_CONTRACTS_ADDRESSES=/workspace/addresses.json" \
		-e "NETWORK_HOME_PATH=${NETWORK_HOME_PATH}" \
		-e "DOCKERISED_VEGA_NAME=${DOCKERISED_VEGA_NAME}" \
		-e "SYSTEM_TESTS_ENV=${SYSTEM_TESTS_ENV}" \
		-e "USE_VEGACAPSULE=${USE_VEGACAPSULE}" \
		-e "VEGACAPSULE_NET_ADDR=${VEGACAPSULE_NET_ADDR}" \
		-e "DV_MAINNET=${DV_MAINNET}" \
		-e "USE_CACHE=${USE_CACHE}" \
		-e "VEGACAPSULE_BIN=/vegacapsule" \
		-v "${SYSTEM_TEST_DIR}:/workspace" \
		-v "${SYSTEM_TESTS_LNL_STATE}:/lnl_system_state" \
		-v "${VEGATOOLS_DIR}/vegatools-linux-${GOARCH}:/vegatools/vegatools" \
		-v "${VEGACAPSULE_BIN_LINUX}:/vegacapsule" \
		-v "${TESTS_DIR}:${TESTS_DIR}" \
		${smartcontractsmount} \
		-v "${NETWORK_HOME_PATH}:${NETWORK_HOME_PATH}" \
		-v "/tmp/vega-1.sock:/tmp/vega-1.sock" \
		-w "/workspace" \
		--network="host" \
		"system-tests:${SYSTEM_TESTS_DOCKER_IMAGE_TAG}" \
			pytest -v \
				--instafail \
				--junitxml /workspace/build/test-reports/system-test-results.xml \
				-k "${TEST_FUNCTION}" \
				-m "${TEST_MARK}" \
				${TEST_DIRECTORY}
	@echo "See the detailed results in: ${SYSTEM_TEST_DIR}/build/test-reports/system-test-results.xml"
	@echo "Run tests: End"


.PHONY: print-docker-containers-logs
print-docker-containers-logs:
	@echo "Print Docker Container Logs: Start"
	@docker ps -a \
		--filter "name=${DOCKERISED_VEGA_NAME}" \
		--format "{{.Names}}" \
		| while read -r cid ; do \
			echo "==== DOCKER INSPECT '$$cid' ====" ; \
			docker inspect "$$cid" ; \
			echo "==== DOCKER LOGS '$$cid' ====" ; \
			docker logs $$cid ; \
			echo "==== DOCKER END '$$cid' ====" ; \
		done
	@echo "Print Docker Container Logs: End"


resume-restart: resume-restart-dockerised-vega
start: start-dockerised-vega
test: run-tests
tests: test
log: print-docker-containers-logs
logs: log
stop: stop-dockerised-vega
