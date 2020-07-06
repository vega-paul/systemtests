# Makefile

GENERATED_DIR := .
IMAGE := docker.pkg.github.com/vegaprotocol/system-tests/system-tests:latest
TRADINGCORE := $(GOPATH)/src/code.vegaprotocol.io/vega
VENV := /tmp/venv-python-api-client

.PHONY: default
default: help

.PHONY: preproto
preproto:
	@mkdir -p proto && find "$(TRADINGCORE)"/proto -maxdepth 1 -name '*.proto' -exec cp '{}' proto/ ';'
	@mkdir -p proto/api && find "$(TRADINGCORE)"/proto/api -maxdepth 1 -name '*.proto' -exec cp '{}' proto/api/ ';'
	@(cd "$(TRADINGCORE)" && git describe --tags) >proto/from.txt
	@find proto -name '*.proto' | \
		xargs sed --in-place \
			-e 's#[ \t][ \t]*$$##' \
			-e '/^import "github.com\/mwitkow\/go-proto-validators\/validator.proto";$$/d' \
			-e 's#[ ][ ]*\[[^]]*\];#;#'

.PHONY: proto
proto:
	@mkdir -p "$(GENERATED_DIR)"
	@find proto \
		-name '*.proto' | \
		xargs python3 -m grpc_tools.protoc \
		-I. \
		--python_out="$(GENERATED_DIR)" \
		--grpc_python_out="$(GENERATED_DIR)"
	@sed --in-place \
		-e 's#from proto import assets_pb2 as proto_dot_assets__pb2#from .assets_pb2 import (DESCRIPTOR as assets_DESCRIPTOR, _ASSET as assets_ASSET, _ASSETSOURCE as assets_ASSETSOURCE)#' \
		-e 's#proto_dot_assets__pb2.DESCRIPTOR#assets_DESCRIPTOR#' \
		-e 's#proto_dot_assets__pb2._ASSET#assets_ASSET#' \
		-e 's#from proto import markets_pb2 as proto_dot_markets__pb2#from .markets_pb2 import (DESCRIPTOR as markets_DESCRIPTOR, _MARKET as markets_MARKET)#' \
		-e 's#proto_dot_markets__pb2.DESCRIPTOR#markets_DESCRIPTOR#' \
		-e 's#proto_dot_markets__pb2._MARKET#markets_MARKET#' \
		"$(GENERATED_DIR)/proto/governance_pb2.py"
	@sed --in-place '14a\
	from proto import markets_pb2 as proto_dot_markets__pb2'  "$(GENERATED_DIR)/proto/governance_pb2.py"
	@sed --in-place \
		-e 's#from proto import#from .. import#' \
		-e 's#from proto.api import#from . import#' \
		"$(GENERATED_DIR)/proto/api"/*.py
	@printf 'from . import trading_pb2 as trading\nfrom . import trading_pb2_grpc as trading_grpc\n\n__all__ = ["trading", "trading_grpc"]' >"$(GENERATED_DIR)/proto/api/__init__.py"
	@touch "$(GENERATED_DIR)/__init__.py" "$(GENERATED_DIR)/proto/__init__.py"

# Make sure the mdspell command matches the one in .drone-github.yml.
.PHONY: spellcheck
spellcheck: ## Run markdown spellcheck container
	@docker run --rm -ti \
		--entrypoint mdspell \
		-v "$(PWD):/src" \
		docker.pkg.github.com/vegaprotocol/devops-infra/markdownspellcheck:latest \
			--en-gb \
			--ignore-acronyms \
			--ignore-numbers \
			--no-suggestions \
			--report \
			'**/*.md'

.PHONY: venv
venv:
	@test -d "$(VENV)" || virtualenv -p /usr/bin/python3 "$(VENV)"
	@. "$(VENV)/bin/activate" && \
	pip install -r requirements.txt 1>/dev/null

.PHONY: docker_pull
docker_pull: ## Pull docker image from Gitlab registry
	@docker pull "${IMAGE}"

.PHONY: docker_build
docker_build: ## Build local docker image
	@docker build -t "${IMAGE}" .

.PHONY: docker_push
docker_push: docker_build ## Push docker image to Gitlab image registry
	@docker push "${IMAGE}"

.PHONY: help
help: ## Display this help screen
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'
