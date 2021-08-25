# Makefile

SHELL := /usr/bin/env bash

VEGACORE ?= $(GOPATH)/src/code.vegaprotocol.io/vega
PROTOS ?= $(GOPATH)/src/code.vegaprotocol.io/protos
VENV := /tmp/venv-python-api-client

.PHONY: default
default: help

.PHONY: preproto
preproto:
	@if test -z "$(PROTOS)" ; then echo "Please set PROTOS" ; exit 1 ; fi
	@if test -z "$(VEGACORE)" ; then echo "Please set VEGACORE" ; exit 1 ; fi
	@rm -rf proto && mkdir -p proto/vega && mkdir -p proto/data-node
	@mkdir -p proto/data-node && find "$(PROTOS)"/sources/data-node -maxdepth 1 -name '*.proto' -exec cp '{}' proto/data-node ';'
	@mkdir -p proto/data-node/api && find "$(PROTOS)"/sources/data-node/api/v1 -maxdepth 1 -name '*.proto' -exec cp '{}' proto/data-node/api/ ';'
	@mkdir -p proto/vega && find "$(PROTOS)"/sources/vega -maxdepth 1 -name '*.proto' -exec cp '{}' proto/vega ';'
	@mkdir -p proto/vega/api && find "$(PROTOS)"/sources/vega/api -maxdepth 1 -name '*.proto' -exec cp '{}' proto/vega/api/ ';'
	@mkdir -p proto/vega/tm && find "$(PROTOS)"/sources/vega/tm -maxdepth 1 -name '*.proto' -exec cp '{}' proto/vega/tm/ ';'
	@mkdir -p proto/vega/oracles && find "$(PROTOS)"/sources/vega/oracles/v1 -maxdepth 1 -name '*.proto' -exec cp '{}' proto/vega/oracles/ ';'
	@mkdir -p proto/vega/events && find "$(PROTOS)"/sources/vega/events/v1 -maxdepth 1 -name '*.proto' -exec cp '{}' proto/vega/events/ ';'
	@mkdir -p proto/vega/commands && find "$(PROTOS)"/sources/vega/commands/v1 -maxdepth 1 -name '*.proto' -exec cp '{}' proto/vega/commands/ ';'
	@find proto/vega -name '*.proto' -print0 | xargs -0 sed --in-place -re 's#[ \t]+$$##'
	@find proto/vega -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "\(\w\+\/\w\+.proto\)"#import "proto/\1"#'
	@find proto/vega -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "vega/oracles\/v1\/\(.*.proto\)"#import "proto/vega/oracles/\1"#'
	@find proto/vega -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "vega/events\/v1\/\(.*.proto\)"#import "proto/vega/events/\1"#'
	@find proto/vega -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "vega/commands\/v1\/\(.*.proto\)"#import "proto/vega/commands/\1"#'
	@find proto/data-node -name '*.proto' -print0 | xargs -0 sed --in-place -re 's#[ \t]+$$##'
	@find proto/data-node -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "\(\w\+\/\w\+.proto\)"#import "proto/\1"#'
	@find proto/data-node -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "vega/oracles\/v1\/\(.*.proto\)"#import "proto/vega/oracles/\1"#'
	@find proto/data-node -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "vega/events\/v1\/\(.*.proto\)"#import "proto/vega/events/\1"#'
	@find proto/data-node -name '*.proto' -print0 | xargs -0 sed --in-place -e 's#^import "vega/commands\/v1\/\(.*.proto\)"#import "proto/vega/commands/\1"#'
	@(cd "$(VEGACORE)" && git describe --tags) >proto/from.txt
	#@(cd $(VEGACORE) && grep protos go.mod | awk 'match($$0, /[^ -]([a-z0-9]+)$$/, arr) { print arr[1]}') > proto/from.txt

PYTHON_GENERATED_DIR := .

.PHONY: proto
proto:
	@mkdir -p "$(PYTHON_GENERATED_DIR)"
	@pipenv --bare install 1>/dev/null 2>&1 && \
	find proto/vega \
		-name '*.proto' | \
		xargs pipenv run python3 -m grpc_tools.protoc \
		-I. \
		-Iexternal \
		--python_out="$(PYTHON_GENERATED_DIR)" \
		--grpc_python_out="$(PYTHON_GENERATED_DIR)" && \
	find proto/data-node \
		-name '*.proto' | \
		xargs pipenv run python3 -m grpc_tools.protoc \
		-I. \
		-Iexternal \
		--python_out="$(PYTHON_GENERATED_DIR)" \
		--grpc_python_out="$(PYTHON_GENERATED_DIR)" && \
	find external/github.com/mwitkow \
		-name '*.proto' | \
		xargs pipenv run python3 -m grpc_tools.protoc \
		-Iexternal \
		--python_out="$(PYTHON_GENERATED_DIR)" \
		--grpc_python_out="$(PYTHON_GENERATED_DIR)"
	@sed --in-place \
		-e 's#^from proto.vega import#from . import#' \
		"$(PYTHON_GENERATED_DIR)/proto/vega/"*.py
	@sed --in-place \
		-e 's#^from proto.vega import#from .. import#' \
		-e 's#^from proto.vega.api import#from . import#' \
		"$(PYTHON_GENERATED_DIR)/proto/vega/api"/*.py
	@echo -e 'from . import trading_data_pb2 as trading_data\nfrom . import trading_data_pb2_grpc as trading_data_grpc\nfrom . import trading_proxy_pb2 as trading_proxy\nfrom . import trading_proxy_pb2_grpc as trading_proxy_grpc\n\n__all__ = ["trading_proxy", "trading_proxy_grpc", "trading_data", "trading_data_grpc"]' \
		>"$(PYTHON_GENERATED_DIR)/proto/data_node/api/__init__.py"
	@echo -e 'from . import trading_pb2 as trading\nfrom . import trading_pb2_grpc as trading_grpc\n\n__all__ = ["trading", "trading_grpc"]' \
		>"$(PYTHON_GENERATED_DIR)/proto/vega/api/__init__.py"
	@echo -e 'from . import replay_pb2 as replay\nfrom . import replay_pb2_grpc as replay_grpc\n\n__all__ = ["replay", "replay_grpc"]' \
		>"$(PYTHON_GENERATED_DIR)/proto/vega/tm/__init__.py"
	@echo -e 'from . import spec_pb2 as spec\nfrom . import spec_pb2_grpc as spec_grpc\nfrom . import data_pb2 as data\nfrom . import data_pb2_grpc as data_grpc\n\n__all__ = ["spec", "spec_grpc", "data", "data_grpc"]' \
	>"$(PYTHON_GENERATED_DIR)/proto/vega/oracles/__init__.py"
	@echo -e 'from . import validator_commands_pb2 as validator_commands\nfrom . import validator_commands_pb2_grpc as validator_commands_grpc\nfrom . import oracles_pb2 as oracles\nfrom . import oracles_pb2_grpc as oracles_grpc\nfrom . import commands_pb2 as commands\nfrom . import commands_pb2_grpc as commands_grpc\n\n__all__ = ["oracles", "oracles_grpc", "commands", "commands_grpc", "validator_commands", "validator_commands_grpc"]' \
	>"$(PYTHON_GENERATED_DIR)/proto/vega/commands/__init__.py"
	@echo -e 'from . import events_pb2 as events\nfrom . import events_pb2_grpc as events_grpc\n\n__all__ = ["events", "events_grpc"]' \
	>"$(PYTHON_GENERATED_DIR)/proto/vega/events/__init__.py"
	@touch "$(PYTHON_GENERATED_DIR)/__init__.py" "$(PYTHON_GENERATED_DIR)/proto/__init__.py"
	@cp "$(PYTHON_GENERATED_DIR)/github/com/mwitkow/go_proto_validators/validator_pb2.py" "$(PYTHON_GENERATED_DIR)/proto/data_node/mwitkow_goprotovalidators_validator_pb2.py"
	@cp "$(PYTHON_GENERATED_DIR)/github.com/mwitkow/go_proto_validators/validator_pb2_grpc.py" "$(PYTHON_GENERATED_DIR)/proto/data_node/mwitkow_goprotovalidators_validator_pb2_grpc.py"
	@mv "$(PYTHON_GENERATED_DIR)/github/com/mwitkow/go_proto_validators/validator_pb2.py" "$(PYTHON_GENERATED_DIR)/proto/vega/mwitkow_goprotovalidators_validator_pb2.py"
	@mv "$(PYTHON_GENERATED_DIR)/github.com/mwitkow/go_proto_validators/validator_pb2_grpc.py" "$(PYTHON_GENERATED_DIR)/proto/vega/mwitkow_goprotovalidators_validator_pb2_grpc.py"
	@sed --in-place \
		-e 's#^from github.com.mwitkow.go_proto_validators import validator_pb2 as#from . import mwitkow_goprotovalidators_validator_pb2 as#' \
		"$(PYTHON_GENERATED_DIR)/proto/vega"/*.py
	@sed --in-place \
		-e 's#^from github.com.mwitkow.go_proto_validators import validator_pb2 as#from .. import mwitkow_goprotovalidators_validator_pb2 as#' \
		"$(PYTHON_GENERATED_DIR)/proto/vega/api/"/*.py
	@sed --in-place \
		-e 's#^from github.com.mwitkow.go_proto_validators import validator_pb2 as#from .. import mwitkow_goprotovalidators_validator_pb2 as#' \
		"$(PYTHON_GENERATED_DIR)/proto/data_node/api/"/*.py
	@sed --in-place \
		-e 's#^from github.com.mwitkow.go_proto_validators import validator_pb2 as#from .. import mwitkow_goprotovalidators_validator_pb2 as#' \
		"$(PYTHON_GENERATED_DIR)/proto/vega/commands"/*.py
	@rm -rf "$(PYTHON_GENERATED_DIR)/github" "$(PYTHON_GENERATED_DIR)/github.com"
	@python3 generate_init.py >"$(PYTHON_GENERATED_DIR)/proto/vega/__init__.py"
	@find "$(PYTHON_GENERATED_DIR)" -name '*.py' -print0 | xargs -0 sed --in-place -re 's#[ \t]+$$##'


# Make sure the mdspell command matches the one in .drone-github.yml.
.PHONY: spellcheck
spellcheck: ## Run markdown spellcheck container
	@docker run --rm -ti \
		--entrypoint mdspell \
		-v "$(PWD):/src" \
		-w /src \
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

.PHONY: docker_build
docker_build: ## Build local docker image
	@docker build -t docker.pkg.github.com/vegaprotocol/system-tests/system-tests:local .
