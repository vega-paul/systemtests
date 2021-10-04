# Makefile

SHELL := /usr/bin/env bash
GENERATED_DIR := vegaapiclient/generated
VEGAPROTOS ?= $(GOPATH)/src/code.vegaprotocol.io/protos

.PHONY: default
default:
	@echo "Please select a target:"
	@echo "- preproto:    Copy *.proto from protos repository."
	@echo "- proto:       Run buf to auto-generate API client."

.PHONY: black
black:
	@black .

.PHONY: blackcheck
blackcheck:
	@black --check .

.PHONY: buf-build
buf-build:
	@buf build

.PHONY: buf-generate
buf-generate: buf-build
	@if ! command -v grpc_python_plugin 1>/dev/null ; then \
		echo "Not found/executable: grpc_python_plugin" ; \
		echo "See https://github.com/grpc/grpc/blob/master/BUILDING.md#building-with-cmake" ; \
		exit 1 ; \
	fi
	@rm -rf $(GENERATED_DIR)
	@mkdir -p $(GENERATED_DIR)
	@buf generate

.PHONY: clean
clean:
	@rm -rf "$(GENERATED_DIR)"

.PHONY: flake8
flake8:
	@flake8

.PHONY: preproto
preproto:
	@if test -z "$(VEGAPROTOS)" ; then echo "Please set VEGAPROTOS" ; exit 1 ; fi
	@rm -rf sources && cp -a $(VEGAPROTOS)/sources ./
	@rm -rf third_party && cp -a $(VEGAPROTOS)/third_party ./
	@(cd "$(VEGAPROTOS)" && git describe --tags) >sources/from.txt

.PHONY: proto
proto: buf-generate
	@env GENERATED_DIR="$(GENERATED_DIR)" ./post-generate.sh

# .PHONY: docker_build
# docker_build: ## Build local docker image
# 	@docker build -t docker.pkg.github.com/vegaprotocol/system-tests/system-tests:local .
