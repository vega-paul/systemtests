# Makefile

SHELL := /usr/bin/env bash

# WORK_DIR is a parent dir to all required repos.
# Note: repos can be checked out to sub-sub-sub directories of WORK_DIR
#       this limitation is caused by docker volume mapping
WORK_DIR=$(shell cd "$(PWD)/../.." && pwd)

SYSTEM_TETS_DIR="${WORK_DIR}/system-tests"
VEGA_CORE_DIR="${WORK_DIR}/vega"
DEVOPS_DIR="${WORK_DIR}/devops-infra"

UID=$(shell id -u)
GID=$(shell id -g)

# set value only if not set
DOCKER_GOCACHE ?= "${SYSTEM_TETS_DIR}/go/cache"
export GOPATH ?= "${GOROOT}"

export GOPRIVATE=code.vegaprotocol.io/quant
export GO111MODULE=on

# Input arguments
VALIDATOR_NODE_COUNT ?= 1
NON_VALIDATOR_NODE_COUNT ?= 0
DOCKERISED_VEGA_NAME ?= "system-tests"
TEST_FUNCTION_NAME ?= ""
TEST_DIRECTORY ?= "CoreTesting/bvt"

.PHONY: default
default: check

.PHONY: check
check:
	@echo "Check local environment: Start"
	@echo "WORK_DIR=${WORK_DIR}"
	@echo "SYSTEM_TETS_DIR=${SYSTEM_TETS_DIR}"
	@echo "VEGA_CORE_DIR=${VEGA_CORE_DIR}"
	@echo "DEVOPS_DIR=${DEVOPS_DIR}"
	@echo "DOCKER_GOCACHE=${DOCKER_GOCACHE}"
	@echo "GOPATH=${GOPATH}"
	@echo "GOPRIVATE=${GOPRIVATE}"
	@echo "GO111MODULE=${GO111MODULE}"
	@echo "VALIDATOR_NODE_COUNT=${VALIDATOR_NODE_COUNT}"
	@echo "NON_VALIDATOR_NODE_COUNT=${NON_VALIDATOR_NODE_COUNT}"
	@echo "DOCKERISED_VEGA_NAME=${DOCKERISED_VEGA_NAME}"
	@echo "TEST_FUNCTION_NAME=${TEST_FUNCTION_NAME}"
	@echo "TEST_DIRECTORY=${TEST_DIRECTORY}"
	@echo "UID=${UID}"
	@echo "GID=${GID}"

	@if [ ! -d "${SYSTEM_TETS_DIR}" ]; then \
		echo -e "\n\tError: missing system-tests repo.\n\tPlease checkout system-tests into ${SYSTEM_TETS_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${VEGA_CORE_DIR}" ]; then \
		echo -e "\n\tError: missing vega core repo.\n\tPlease checkout vega core into ${VEGA_CORE_DIR}.\n"; \
		exit 1; \
	fi
	@if [ ! -d "${DEVOPS_DIR}" ]; then \
		echo -e "\n\tError: missing devops-infra repo.\n\tPlease checkout devops-infra into ${DEVOPS_DIR}.\n"; \
		exit 1; \
	fi
	@echo "Check local environment: End"


.PHONY: prepare-docker-pull
prepare-docker-pull:
	@echo "Pull docker images: Start"
	@docker pull docker.pkg.github.com/vegaprotocol/devops-infra/cipipeline:1.16.2
	@docker pull docker.pkg.github.com/vegaprotocol/devops-infra/cipipeline:latest
	@docker pull docker.pkg.github.com/vegaprotocol/devops-infra/geth:1.9.25
	@docker pull docker.pkg.github.com/vegaprotocol/devops-infra/dlv:1.5.0
	@echo "Pull docker images: End"


.PHONY: prepare-go-dirs
prepare-go-dirs:
	@echo "Prepare Go directories: Start"
	@mkdir -p "${DOCKER_GOCACHE}"
	@mkdir -p "${GOPATH}/pkg"
	@echo "Prepare Go directories: End"

.PHONY: prepare-go-get-quant
prepare-go-get-quant:
	@echo "Install quant dependency: Start"
	# fetch it outside of docker
	@go get -u code.vegaprotocol.io/quant@v0.2.0
	@echo "Install quant dependency: End"


.PHONY: prepare-test-docker-image
prepare-test-docker-image:
	@echo "Build test docker image: Start"
	@docker build \
		-f "${SYSTEM_TETS_DIR}/docker/test.dockerfile" \
		-t "system-tests:local" \
		"${SYSTEM_TETS_DIR}"
	@echo "Build test docker image: End"

.PHONY: prepare
prepare: check \
		 prepare-docker-pull \
		 prepare-go-dirs \
		 prepare-go-get-quant \
		 prepare-test-docker-image


.PHONY: build-vega-core
build-vega-core:
	@echo "Build vega core: Start"
	@docker run --rm -t \
		-u "${UID}:${GID}" \
		-e "GOCACHE=/go/cache" \
		-v "${DOCKER_GOCACHE}:/go/cache" \
		-v "${GOPATH}/pkg:/go/pkg" \
		-v "${VEGA_CORE_DIR}:/workspace" \
		-w "/workspace" \
		docker.pkg.github.com/vegaprotocol/devops-infra/cipipeline:latest \
			make build
	@echo "Build vega core: End"


.PHONY: build-vega-core-docker-image
build-vega-core-docker-image:
	@echo "Build vega core docker image: Start"
	@rm -rf "${VEGA_CORE_DIR}/docker/bin"
	@mkdir -p "${VEGA_CORE_DIR}/docker/bin"
	@find "${VEGA_CORE_DIR}/cmd" -maxdepth 1 -and -not -name cmd | sed -e "s#^${VEGA_CORE_DIR}/cmd/##" | while read -r app ; do \
		cp -a "${VEGA_CORE_DIR}/cmd/$${app}/$${app}" ${VEGA_CORE_DIR}/docker/bin/ || exit 1 ; \
	done
	@docker build -t "docker.pkg.github.com/vegaprotocol/vega/vega:local" "${VEGA_CORE_DIR}/docker"
	@echo "Build vega core docker image: End"


.PHONY: build-test-proto
build-test-proto:
	@echo "Build test proto: Start"
	@docker run --rm -t \
		-u "${UID}:${GID}" \
		-e "VEGACORE=/workspace/vega" \
		-e "HOME=/tmp" \
		-v "${SYSTEM_TETS_DIR}:/workspace/system-tests" \
		-v "${VEGA_CORE_DIR}:/workspace/vega" \
		-w "/workspace/system-tests" \
		system-tests:local \
			bash -c "make preproto && make proto"
	@echo "Build test proto: End"


.PHONY: build
build: check \
		 build-vega-core \
		 build-vega-core-docker-image \
		 build-test-proto


.PHONY: rebuild
rebuild: check \
		 build-vega-core \
		 build-vega-core-docker-image


.PHONY: start-dockerised-vega
start-dockerised-vega:
	@echo "Start dockerised-vega: Start"
	@echo "validators count: ${VALIDATOR_NODE_COUNT}"
	@echo "non-validators count: ${NON_VALIDATOR_NODE_COUNT}"
	@"${DEVOPS_DIR}/scripts/dockerisedvega.sh" \
		--prefix "${DOCKERISED_VEGA_NAME}" \
		--vega-version local \
		--genesis "${SYSTEM_TETS_DIR}/docker/zero-genesis.json" \
		--portbase 1000 \
		--nonvalidators "${NON_VALIDATOR_NODE_COUNT}" \
		--validators "${VALIDATOR_NODE_COUNT}" \
		start
	@echo "Start dockerised-vega: End"


.PHONY: stop-dockerised-vega
stop-dockerised-vega:
	@echo "Stop dockerised-vega: Start"
	@"${DEVOPS_DIR}/scripts/dockerisedvega.sh" \
		--prefix "${DOCKERISED_VEGA_NAME}" \
		stop
	@echo "Stop dockerised-vega: End"

.PHONY: run-tests
run-tests:
	@echo "Run tests: Start"
	@docker run --rm -t \
		-u "${UID}:${GID}" \
		-e "PYTHONPATH=/workspace" \
		-e "SYSTEM_TESTS_ENV=new-local" \
		-v "${SYSTEM_TETS_DIR}:/workspace" \
		-w "/workspace" \
		--network="host" \
		system-tests:local \
			pytest -v \
				-n auto \
				--instafail \
				--dist loadfile \
				--junitxml /workspace/build/test-reports/system-test-results.xml \
				-k "${TEST_FUNCTION_NAME}" \
				"${TEST_DIRECTORY}"
	@echo "See the detailed results in: ${SYSTEM_TETS_DIR}/build/test-reports/system-test-results.xml"
	@echo "Run tests: End"

start: start-dockerised-vega
test: run-tests
tests: test
stop: stop-dockerised-vega
