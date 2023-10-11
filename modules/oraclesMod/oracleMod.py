import json
import logging
import uuid
import base64
import time
import dateutil.parser

import grpc
from google.protobuf.json_format import MessageToDict

import settings
import vega.data.v1.data_pb2 as data
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules import exceptionHandler
from modules.apiMod import apiMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.utils import tendermint, utils
from modules.walletMod import walletsMod
from settings import oraclePropKeyType, oracleCondOper
from vega import (
    data_source_pb2 as data_source,
)
from vega.commands.v1 import data_pb2 as orcl
from vega import data_source_pb2 as dspb
from vega.data.v1 import spec_pb2 as spec
import vega.commands.v1.transaction_pb2 as transaction_proto

rest_base_url = None
api = apiMod.get_api()

signed_oracle_spec_gql_query = """query OracleSpec {
            oracleSpec (oracleSpecId:"%s") {
                dataSourceSpec {
                    spec {
                        id
                        data {
                            sourceType {
                                ... on DataSourceDefinitionExternal {
                                    sourceType {
                                        ... on DataSourceSpecConfiguration {
                                            filters {
                                                key {
                                                    name
                                                    type
                                                }
                                                conditions {
                                                    value
                                                    operator
                                                }
                                            }
                                            signers {
                                                signer {
                                                    ... on PubKey {
                                                        key
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }"""

builtin_timestamp_termination_gql_query = """query OracleSpec {
            oracleSpec (oracleSpecId:"%s") {
                dataSourceSpec {
                    spec {
                        id
                        data {
                            sourceType {
                                ... on DataSourceDefinitionInternal {
                                    sourceType {
                                        ... on DataSourceSpecConfigurationTime {
                                            conditions {
                                                value
                                                operator
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }"""


ethereum_oracle_spec_gql_query = """query OracleSpec {
            oracleSpec (oracleSpecId:"%s") {
                dataSourceSpec {
                    spec {
                        id
                        data {
                            sourceType {
                                ... on DataSourceDefinitionExternal {
                                    sourceType {
                                        ... on EthCallSpec {
                                            abi
                                            args
                                            address
                                            method
                                            trigger {
                                                trigger {
                                                    ... on EthTimeTrigger {
                                                        initial
                                                        every
                                                        until
                                                    }
                                                }
                                            }
                                            requiredConfirmations
                                            normalisers {
                                                name
                                                expression
                                            }
                                            filters {
                                                key {
                                                    name
                                                    type
                                                }
                                                conditions {
                                                    value
                                                    operator
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }"""


oracle_data_query = """query OracleData {
    oracleDataBySpecConnection (oracleSpecId:"%s") {
        edges {
            node {
                externalData {
                    data {
                        signers {
                            signer {
                                ... on PubKey {
                                    key
                                }
                            }
                        }
                        data {
                            name
                            value
                        }
                        metaData {
                            name
                            value
                        }
                    }
                }
            }
        }
    }
}
"""


class DataSource:
    def __init__(self):
        self.term_spec = None
        self.settle_spec = None
        self.term_key_name = None
        self.settle_key_name = None
        self.settle_abi = None
        self.term_abi = None

    @classmethod
    def default_eth(cls, eth_block_trigger_time_increment=0):
        data_sources = cls()
        data_sources.ethereum_term_spec(eth_block_trigger_time_increment=eth_block_trigger_time_increment)
        data_sources.ethereum_settle_spec(eth_block_trigger_time_increment=eth_block_trigger_time_increment)
        return data_sources

    @classmethod
    def default_perpetual(cls):
        data_sources = cls()
        data_sources.internal_time_trigger_spec()
        data_sources.ethereum_settle_spec(
            settlement_number_decimal_places=0,
        )
        data_sources.eth_send_settlement_data(price=1000)
        return data_sources

    @classmethod
    def noop_perpetual(cls):
        """ "
        Data sources for a perpetual market that will not causing any funding payments.
        """
        data_sources = cls()
        public_key = "bbbf50bdf026e40e3663cbe9e9df25b0dae9f43b2ef000ccb3b3c63c8d3a9280"
        data_sources.internal_time_trigger_spec(initial=5000000000)
        data_sources.external_settle_spec(public_key=public_key)
        return data_sources

    def build_eth_call_settle_data_source_spec(self, fltrs):
        eth_time_trigger = data_source.EthTimeTrigger(
            initial=self.settle_eth_call_trigger_initial_timestamp,
            every=self.settle_eth_call_trigger_every,
        )

        eth_call_trigger = data_source.EthCallTrigger(time_trigger=eth_time_trigger)

        normalisers = []
        for k, v in self.settle_eth_call_normalisers.items():
            normalisers.append(data_source.Normaliser(name=k, expression=v))

        eth_call_spec = data_source.EthCallSpec(
            address=self.settle_contract_address,
            abi=self.settle_eth_call_abi,
            method=self.settle_eth_call_method,
            args=self.settle_eth_call_args,
            trigger=eth_call_trigger,
            required_confirmations=self.settle_eth_call_confirmations,
            normalisers=normalisers,
            filters=fltrs,
        )
        return eth_call_spec

    def build_eth_call_termination_spec(self, fltrs):
        eth_time_trigger = data_source.EthTimeTrigger(
            initial=self.term_eth_call_trigger_initial_timestamp,
            every=self.term_eth_call_trigger_every,
        )

        eth_call_trigger = data_source.EthCallTrigger(time_trigger=eth_time_trigger)

        normalisers = []
        for k, v in self.term_eth_call_normalisers.items():
            normalisers.append(data_source.Normaliser(name=k, expression=v))

        eth_call_spec = data_source.EthCallSpec(
            address=self.term_contract_address,
            abi=self.term_eth_call_abi,
            method=self.term_eth_call_method,
            args=self.term_eth_call_args,
            trigger=eth_call_trigger,
            required_confirmations=self.term_eth_call_confirmations,
            normalisers=normalisers,
            filters=fltrs,
        )
        return eth_call_spec

    def build_signers_for_spec_internal(self, fltrs):
        data_source_spec_config = data_source.DataSourceSpecConfiguration(filters=fltrs)
        return data_source_spec_config

    def build_signers_for_spec(self, pubkey, fltrs, open_oracle_keys=None):
        if open_oracle_keys is None:
            open_oracle_keys = []
        pubkeys = []
        if not isinstance(pubkey, list):
            pubkeys.append(pubkey)
        # handle multiple oracle pk signers
        else:
            for each in pubkey:
                pubkeys.append(each)
        signers_pk = [data.Signer(pub_key=data.PubKey(key=pubkey)) for pubkey in pubkeys]
        signers_eth = [data.Signer(eth_address=data.ETHAddress(address=eth)) for eth in open_oracle_keys]
        data_source_spec_config = data_source.DataSourceSpecConfiguration(
            signers=signers_pk + signers_eth, filters=fltrs
        )
        return data_source_spec_config

    def create_settlement_filters(self):
        if self.settlement_filters is not None:
            fltrs = []
            for each_filter in self.settlement_filters:
                key_name, key_type, condition, value = each_filter
                try:
                    cond = spec.Condition(value=value, operator=oracleCondOper.get(condition)["Val"])
                except TypeError:
                    raise AssertionError(f"Supplied condition {condition} cannot be converted for spec")
                fltr = spec.Filter(
                    key=spec.PropertyKey(number_decimal_places=self.settlement_number_decimal_places),
                    conditions=[cond],
                )
                fltr.key.name = key_name
                fltr.key.type = oraclePropKeyType.get(key_type)["Val"]
                fltrs.append(fltr)
        else:
            cond = spec.Condition(
                value=str(self.settle_filter_value),
                operator=oracleCondOper.get(self.settle_filter_condition)["Val"],
            )
            fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond])
            fltr.key.name = self.settle_key_name
            fltr.key.type = oraclePropKeyType.get(self.settle_filter_key_type)["Val"]
            fltr.key.number_decimal_places = int(self.settlement_number_decimal_places)
            fltrs = [fltr]
        return fltrs

    def internal_term_spec(
        self,
        filter_value=True,
        filter_key_type="Timestamp",
        filter_condition="Equals",
    ):
        self.term_key_name = "vegaprotocol.builtin.timestamp"
        self.term_filter_key_type = filter_key_type
        self.term_filter_value = filter_value
        self.term_filter_condition = filter_condition

        try:
            condition = oracleCondOper.get(filter_condition)["Val"]
        except TypeError:
            raise AssertionError("Failed to convert termination condition - is" f" {filter_condition} valid?")
        cond2 = spec.Condition(value=str(filter_value), operator=condition)
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond2])
        fltr.key.name = self.term_key_name
        fltr.key.type = oraclePropKeyType.get(filter_key_type)["Val"]
        filters = [fltr]
        self.build_signers_for_spec_internal(filters)
        tt = data_source.DataSourceSpecConfigurationTime(conditions=[cond2])
        internal_source_config = data_source.DataSourceDefinitionInternal(time=tt)
        self.term_spec = data_source.DataSourceDefinition(internal=internal_source_config)
        return self

    def internal_time_trigger_spec(
        self,
        filter_value="0",
        filter_key_type="Timestamp",
        filter_condition="GtThanEqual",
        initial=None,
        every=5,
    ):
        self.term_key_name = "vegaprotocol.builtin.timetrigger"
        self.term_filter_key_type = filter_key_type
        self.term_filter_value = filter_value
        self.term_filter_condition = filter_condition

        try:
            condition = oracleCondOper.get(filter_condition)["Val"]
        except TypeError:
            raise AssertionError(f"Failed to convert termination condition - is {filter_condition} valid?")
        cond2 = spec.Condition(value=filter_value, operator=condition)
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond2])
        fltr.key.name = self.term_key_name
        fltr.key.type = oraclePropKeyType.get(filter_key_type)["Val"]
        filters = [fltr]

        tt = data_source.DataSourceSpecConfigurationTime(conditions=[cond2])
        internal_source_config = data_source.DataSourceDefinitionInternal(time=tt)
        self.term_spec = data_source.DataSourceDefinition(internal=internal_source_config)

        trigger = spec.InternalTimeTrigger(every=every)
        if initial is not None:
            trigger = spec.InternalTimeTrigger(every=every, initial=int(initial))

        tt = data_source.DataSourceSpecConfigurationTimeTrigger(conditions=[cond2], triggers=[trigger])
        internal_source_config = data_source.DataSourceDefinitionInternal(time_trigger=tt)
        self.settlement_schedule_spec = data_source.DataSourceDefinition(internal=internal_source_config)

    def external_term_spec(
        self,
        public_key,
        key_name: str = None,
        filter_condition: str = "Equals",
        filter_key_type="Boolean",
        filter_value=True,
        open_oracle_keys=None,
    ):
        self.term_public_key = public_key

        if key_name is None:
            key_name = "external.test.termination_" + uuid.uuid4().hex.upper()[0:10]
        if type(filter_value) in [int, str]:
            filter_key_type = "Timestamp"
            key_name = "vegaprotocol.builtin.timestamp"

        self.term_key_name = key_name
        self.term_filter_key_type = filter_key_type
        self.term_filter_value = filter_value
        self.term_filter_condition = filter_condition
        try:
            condition = oracleCondOper.get(filter_condition)["Val"]
        except TypeError:
            raise AssertionError("Failed to convert termination condition - is" f" {filter_condition} valid?")
        cond2 = spec.Condition(value=str(filter_value), operator=condition)
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond2])
        fltr.key.name = key_name
        fltr.key.type = oraclePropKeyType.get(filter_key_type)["Val"]
        fltrs = [fltr]
        data_source_spec_config = self.build_signers_for_spec(self.term_public_key, fltrs, open_oracle_keys)
        external_source_config = data_source.DataSourceDefinitionExternal(oracle=data_source_spec_config)
        self.term_spec = data_source.DataSourceDefinition(external=external_source_config)
        return self

    def ethereum_term_spec(
        self,
        key_name="ethereum_oracle.test.termination_" + uuid.uuid4().hex.upper()[0:10],
        eth_call_method="isTerminated",
        eth_call_args: list = [],
        eth_call_confirmations: int = 2,
        eth_call_trigger_every: int = 1,
        eth_call_normalisers: dict = None,
        filter_key_type="Boolean",
        filter_value=True,
        filter_condition="Equals",
        eth_block_trigger_time_increment: int = 0,
        eth_initial_contract_price: int = 0,
        eth_contract_name=None,
    ):
        # if contract not yet deployed we must deploy one
        if self.settle_abi is None and self.term_abi is None:
            eth_contract_name = settings.TEST_ORACLE_SOL_SOURCE
        # Build and Deploy contract
        if eth_contract_name:
            (
                self.term_abi,
                self.term_contract,
                self.term_contract_address,
                self.term_block,
            ) = networkMod.deploy_ethereum_oracle_test_contract(eth_contract_name, eth_initial_contract_price)
        else:
            # share settle contract attributes with term
            assert self.settle_abi is not None, "Contract name not supplied and settle attributes are missing"
            self.term_abi = self.settle_abi
            self.term_contract = self.settle_contract
            self.term_block = self.settle_block
            self.term_contract_address = self.settle_contract_address

        self.term_eth_call_abi = json.dumps(self.term_abi)
        self.term_eth_call_method = eth_call_method
        self.term_eth_call_args = eth_call_args
        self.term_eth_call_confirmations = eth_call_confirmations
        self.term_eth_call_trigger_every = eth_call_trigger_every
        self.term_filter_key_type = filter_key_type
        self.term_filter_condition = filter_condition
        self.term_filter_value = filter_value
        self.term_key_name = key_name

        if eth_call_normalisers is None:
            self.term_eth_call_normalisers = {key_name: "$[0]"}
        else:
            self.term_eth_call_normalisers = eth_call_normalisers

        # must not trigger until after the block in which the contract has been deployed
        # if the increment is 0, set the timestamp to 0 which means don't do an inital trigger at all
        if eth_block_trigger_time_increment > 0:
            self.term_eth_call_trigger_initial_timestamp = self.term_block.timestamp + eth_block_trigger_time_increment
        else:
            self.term_eth_call_trigger_initial_timestamp = 0
        self.term_eth_call_trigger_every = eth_call_trigger_every

        logging.info(f"Block timestamp {self.term_block.timestamp}")
        logging.info(f"Trigger initial timestamp {self.term_eth_call_trigger_initial_timestamp}")

        cond = spec.Condition(
            value=str(self.term_filter_value),
            operator=oracleCondOper.get(self.term_filter_condition)["Val"],
        )
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond])
        fltr.key.name = self.term_key_name
        fltr.key.type = oraclePropKeyType.get(self.term_filter_key_type)["Val"]
        fltrs = [fltr]

        eth_call_spec = self.build_eth_call_termination_spec(fltrs)
        external_source_config = data_source.DataSourceDefinitionExternal(eth_oracle=eth_call_spec)
        self.term_spec = data_source.DataSourceDefinition(external=external_source_config)

    def internal_settle_spec(self):
        raise AssertionError("Not supported!")

    def external_settle_spec(
        self,
        public_key,
        filter_condition="GtThanEqual",
        filter_key_type="Integer",
        filter_value="0",
        key_name: str = None,
        settlement_number_decimal_places: int = 3,
        open_oracle_keys=None,
        settlement_filters=None,
    ):
        if key_name is None:
            key_name = "external.test.settlement_" + uuid.uuid4().hex.upper()[0:10]
        if open_oracle_keys is None:
            open_oracle_keys = []
        self.settle_public_key = public_key
        self.settle_filter_condition = filter_condition
        self.settle_filter_key_type = filter_key_type
        self.settle_filter_value = filter_value
        self.settle_key_name = key_name
        self.settlement_number_decimal_places = settlement_number_decimal_places
        self.open_oracle_keys = open_oracle_keys
        self.settlement_filters = settlement_filters

        # if settlement_filters provided this contains key_name, type, condition, value
        # overwrite binding key_name with first filter key_name
        # Need to confirm how we should handle multiple filters
        if self.settlement_filters is not None:
            self.settle_key_name = self.settlement_filters[0][0]

        data_source_spec_config = self.build_signers_for_spec(
            self.settle_public_key,
            self.create_settlement_filters(),
            self.open_oracle_keys,
        )
        external_source_config = data_source.DataSourceDefinitionExternal(oracle=data_source_spec_config)
        self.settle_spec = data_source.DataSourceDefinition(external=external_source_config)
        return self

    def ethereum_settle_spec(
        self,
        key_name: str = None,
        filter_condition: str = "GtThanEqual",
        filter_key_type: str = "Integer",
        filter_value: str = "1",
        eth_call_method="getPrice",
        eth_call_args: list = [],
        eth_call_confirmations: int = 2,
        eth_call_normalisers: dict = None,
        eth_call_trigger_every: int = 1,
        eth_block_trigger_time_increment: int = 0,
        eth_initial_contract_price: int = 0,
        settlement_number_decimal_places: int = 3,
        eth_contract_name=None,
    ):
        if key_name is None:
            key_name = "ethereum.oracle.test.settlement_" + uuid.uuid4().hex.upper()[0:10]
        # if contract not yet deployed we must deploy one
        if self.settle_abi is None and self.term_abi is None:
            eth_contract_name = settings.TEST_ORACLE_SOL_SOURCE

        # Build and Deploy contract
        if eth_contract_name:
            (
                self.settle_abi,
                self.settle_contract,
                self.settle_contract_address,
                self.settle_block,
            ) = networkMod.deploy_ethereum_oracle_test_contract(eth_contract_name, eth_initial_contract_price)
        elif self.settle_abi is None:
            # share term contract attributes with settle
            assert self.term_abi is not None, "Contract name not supplied and term attributes are missing"
            self.settle_abi = self.term_abi
            self.settle_contract = self.term_contract
            self.settle_block = self.term_block
            self.settle_contract_address = self.term_contract_address

        self.settle_eth_call_abi = json.dumps(self.settle_abi)
        self.settle_eth_call_method = eth_call_method
        self.settle_eth_call_args = eth_call_args
        self.settle_eth_call_confirmations = eth_call_confirmations

        self.settlement_filters = None
        self.settle_filter_key_type = filter_key_type
        self.settle_filter_condition = filter_condition
        self.settle_filter_value = filter_value
        self.settle_key_name = key_name

        if eth_call_normalisers is None:
            self.settle_eth_call_normalisers = {key_name: "$[0]"}
        else:
            self.settle_eth_call_normalisers = eth_call_normalisers

        # must not trigger until after the block in which the contract has been deployed
        # if the increment is 0, set the timestamp to 0 which means don't do an inital trigger at all
        if eth_block_trigger_time_increment > 0:
            self.settle_eth_call_trigger_initial_timestamp = (
                self.settle_block.timestamp + eth_block_trigger_time_increment
            )
        else:
            self.settle_eth_call_trigger_initial_timestamp = 0
        self.settle_eth_call_trigger_every = eth_call_trigger_every

        self.settlement_number_decimal_places = settlement_number_decimal_places
        logging.info(f"Block timestamp {self.settle_block.timestamp}")
        logging.info(f"Settle initial timestamp {self.settle_eth_call_trigger_initial_timestamp}")
        eth_call_spec = self.build_eth_call_settle_data_source_spec(self.create_settlement_filters())
        external_source_config = data_source.DataSourceDefinitionExternal(eth_oracle=eth_call_spec)
        self.settle_spec = data_source.DataSourceDefinition(external=external_source_config)

    def send_message(
        self,
        message: dict,
        pubkey: str = None,
        source=settings.ORACLE_SOURCE_JSON,
        exception_expected=False,
        error=None,
    ):
        """
        Source is parametrized, to allow for different oracle sources in the future (open oracle, coinbase, etc)
        """

        if pubkey is None:
            pubkey = getattr(self, "settle_public_key", None)

        if pubkey is None:
            pubkey = getattr(self, "term_public_key", None)

        assert pubkey is not None

        wallet_id = utils.inverse_trader_lookup(settings.context, pubkey)

        # build oracle trx payload
        payload = bytes(json.dumps(message), "utf-8")
        msg = orcl.OracleDataSubmission(
            source=source,
            payload=payload,
        )

        req = {"oracleDataSubmission": MessageToDict(msg, including_default_value_fields=True)}
        logging.info("Sending data source data message" f" {source=} {payload=} {error=} {exception_expected=}")
        resp = walletsMod.wallet_sign_submit_txn_v2(settings.get_context(), wallet_id, req)
        if error:
            errors = [error] if type(error) == str else error
            assert any(e in resp for e in errors)
        else:
            if exception_expected:
                assert "transactionHash" not in resp
            else:
                assert "transactionHash" in resp

        return resp

    def eth_send_settlement_data(self, price, terminate=False):
        method = (
            self.settle_contract.functions.setPriceAndTerminate(price)
            if terminate
            else self.settle_contract.functions.functions.setPrice(price)
        )
        set_price_transaction = method.transact(
            {
                "from": settings.get_w3().eth.accounts[0],
            }
        )
        tx_receipt_set_price = settings.get_w3().eth.wait_for_transaction_receipt(set_price_transaction)
        logging.info(f"Receipt for setting price: {tx_receipt_set_price}")
        assert tx_receipt_set_price.status == 1, f"contract trx to set price failed"

    def send_settlement_data(
        self,
        price,
        precision=None,
        already_scaled=False,
        pubkey=None,
        source=settings.ORACLE_SOURCE_JSON,
        exception_expected=False,
    ):
        if not already_scaled:
            if precision is None:
                precision = self.settlement_number_decimal_places
            scaled_price = marketsTrading.apply_market_precision(override_market_precision=precision, price=price)
        else:
            scaled_price = price
        if pubkey is None:
            pubkey = self.settle_public_key
        self.send_message(
            message={self.settle_key_name: str(scaled_price)},
            pubkey=pubkey,
            source=source,
            exception_expected=exception_expected,
        )

    def send_termination_value(self, value):
        """Sends the oracle termination value"""
        self.send_message({self.term_key_name: value})

    def eth_send_termination_value(self, value):
        """tell our test smart contract to report it is terminated"""
        transaction = self.term_contract.functions.setTerminated(value).transact(
            {
                "from": settings.get_w3().eth.accounts[0],
            }
        )
        receipt = settings.get_w3().eth.wait_for_transaction_receipt(transaction)
        logging.info(f"Receipt for setting price: {receipt}")
        assert receipt.status == 1, f"contract trx to set price failed"

    def get_oracle_data(self, data_source_id: str = None):
        assert data_source_id is not None, "no data source id was provided"

        data_node_url = settings.get_base_url()["data_rest_url"]
        oracle_data_endpoint = "/api/v2/oracle/data?oracle_spec_id=" + data_source_id
        response = api.get_rest(rest_base_url=data_node_url, urls=[oracle_data_endpoint])
        assert response.status_code == 200, f"got response code: {response.status_code}"

        o_data = response.json().get("oracleData")
        assert len(o_data) == 2
        edges = o_data.get("edges")
        assert len(edges[0]) == 2

        data = edges[0].get("node").get("externalData").get("data")
        return data.get("data")

    def get_external_data_source_spec(self, data_source_id: str = None):
        assert data_source_id is not None, "no data source id was provided"

        oracle_spec_endpoint = "/api/v2/oracle/spec/" + data_source_id
        data_node_url = settings.get_base_url()["data_rest_url"]

        response = api.get_rest(rest_base_url=data_node_url, urls=[oracle_spec_endpoint])
        assert response.status_code == 200, f"got response code: {response.status_code}"

        spec = response.json().get("oracleSpec").get("externalDataSourceSpec").get("spec")
        return spec["data"]["external"]["oracle"]

    def get_internal_time_data_source_spec(self, data_source_id: str = None):
        assert data_source_id is not None, "no data source id was provided"

        oracle_spec_endpoint = "/api/v2/oracle/spec/" + data_source_id
        data_node_url = settings.get_base_url()["data_rest_url"]

        response = api.get_rest(rest_base_url=data_node_url, urls=[oracle_spec_endpoint])
        assert response.status_code == 200, f"got response code: {response.status_code}"

        spec = response.json().get("oracleSpec").get("externalDataSourceSpec").get("spec")
        return spec["data"]["internal"]["time"]

    def get_ethereum_oracle_spec(self, data_source_id: str = None):
        assert data_source_id is not None, "no data source id was provided"

        data_node_url = settings.get_base_url()["data_rest_url"]
        oracle_spec_endpoint = "/api/v2/oracle/spec/" + data_source_id
        response = api.get_rest(rest_base_url=data_node_url, urls=[oracle_spec_endpoint])
        assert response.status_code == 200, f"got response code: {response.status_code}"

        spec = response.json().get("oracleSpec").get("externalDataSourceSpec").get("spec")
        return spec["data"]["external"]["ethOracle"]

    def get_ethereum_oracle_spec_from_gql(self, ds_id: str = None):
        assert ds_id is not None, "no data source id was provided"

        ds_graphql_query = ethereum_oracle_spec_gql_query % ds_id

        oracles_graphql_res = apiMod.API.execute_graphql_query(ds_graphql_query)
        return oracles_graphql_res["oracleSpec"]["dataSourceSpec"]["spec"]["data"]["sourceType"]["sourceType"]

    def assert_external_data_source_settle_spec_matches(self, spec_json: dict):
        assert spec_json["filters"][0]["key"]["name"] == self.settle_key_name
        if spec_json["filters"][0]["key"]["type"] == "TYPE_BOOLEAN":
            assert self.settle_filter_key_type == "Boolean"
        else:
            assert self.settle_filter_key_type == "Integer"
        assert spec_json["filters"][0]["conditions"][0]["value"] == str(self.settle_filter_value)
        assert (
            spec_json["filters"][0]["conditions"][0]["operator"]
            == oracleCondOper.get(self.settle_filter_condition)["Name"]
        )
        assert spec_json["signers"][0]["pubKey"]["key"] == self.settle_public_key

    def assert_external_data_source_term_spec_matches(self, spec_json: dict):
        assert spec_json["filters"][0]["key"]["name"] == self.term_key_name
        if spec_json["filters"][0]["key"]["type"] == "TYPE_BOOLEAN":
            assert self.term_filter_key_type == "Boolean"
        else:
            assert self.term_filter_key_type == "Integer"

        assert spec_json["filters"][0]["conditions"][0]["value"] == str(self.term_filter_value)
        assert (
            spec_json["filters"][0]["conditions"][0]["operator"]
            == oracleCondOper.get(self.term_filter_condition)["Name"]
        )
        assert spec_json["signers"][0]["pubKey"]["key"] == self.term_public_key

    def assert_external_data_source_settle_spec_matches_gql_result(self, ds_id: str = None):
        assert ds_id is not None, "no data source id was provided"

        ds_graphql_query = signed_oracle_spec_gql_query % ds_id

        # Data Source specification for settlement
        oracles_graphql_res = apiMod.API.execute_graphql_query(ds_graphql_query)
        oracles_data = oracles_graphql_res["oracleSpec"]["dataSourceSpec"]["spec"]["data"]["sourceType"]["sourceType"]

        assert oracles_data["filters"][0]["key"]["name"] == self.settle_key_name
        oracles_data["filters"][0]["key"]["type"] == self.settle_filter_condition
        assert oracles_data["filters"][0]["conditions"][0]["value"] == str(self.settle_filter_value)

        assert (
            oracles_data["filters"][0]["conditions"][0]["operator"]
            == oracleCondOper.get(self.settle_filter_condition)["Name"]
        )
        assert oracles_data["signers"][0]["signer"]["key"] == self.settle_public_key

    def assert_external_data_source_term_spec_matches_gql_result(self, ds_id: str = None):
        assert ds_id is not None, "no data source id was provided"

        ds_graphql_query = signed_oracle_spec_gql_query % ds_id

        # Data Source specification for settlement
        oracles_graphql_res = apiMod.API.execute_graphql_query(ds_graphql_query)
        oracles_data = oracles_graphql_res["oracleSpec"]["dataSourceSpec"]["spec"]["data"]["sourceType"]["sourceType"]

        assert oracles_data["filters"][0]["key"]["name"] == self.term_key_name
        if oracles_data["filters"][0]["key"]["type"] == "TYPE_BOOLEAN":
            assert self.term_filter_key_type == "Boolean"
        else:
            assert self.term_filter_key_type == "Integer"
        assert oracles_data["filters"][0]["conditions"][0]["value"] == str(self.term_filter_value)
        assert (
            oracles_data["filters"][0]["conditions"][0]["operator"]
            == oracleCondOper.get(self.term_filter_condition)["Name"]
        )
        assert oracles_data["signers"][0]["signer"]["key"] == self.term_public_key

    def assert_internal_data_source_time_term_spec_matches(self, spec_json: dict):
        assert spec_json["conditions"][0]["value"] == str(self.term_filter_value)
        assert spec_json["conditions"][0]["operator"] == oracleCondOper.get(self.term_filter_condition)["Name"]

    def assert_internal_data_source_time_term_spec_matches_gql_result(self, ds_id: str = None):
        assert ds_id is not None, "no data source id was provided"

        ds_graphql_query = builtin_timestamp_termination_gql_query % ds_id
        oracles_graphql_res = apiMod.API.execute_graphql_query(ds_graphql_query)

        oracles_data = oracles_graphql_res["oracleSpec"]["dataSourceSpec"]["spec"]["data"]["sourceType"]["sourceType"]
        assert oracles_data["conditions"][0]["value"] == str(self.term_filter_value)
        assert oracles_data["conditions"][0]["operator"] == oracleCondOper.get(self.term_filter_condition)["Name"]

    def assert_ethereum_oracle_term_spec_matches(self, spec_json: dict):
        assert spec_json["address"] == self.term_contract_address
        assert spec_json["abi"] == self.term_eth_call_abi
        assert spec_json["method"] == self.term_eth_call_method

        if "every" in spec_json["trigger"]["timeTrigger"]:
            assert spec_json["trigger"]["timeTrigger"]["every"] == str(self.term_eth_call_trigger_every)
        assert spec_json["requiredConfirmations"] == str(self.term_eth_call_confirmations)
        assert spec_json["filters"][0]["conditions"][0]["value"] == str(self.term_filter_value)
        assert spec_json["normalisers"][0]["name"] == list(self.term_eth_call_normalisers.keys())[0]
        assert spec_json["normalisers"][0]["expression"] == list(self.term_eth_call_normalisers.values())[0]

    def assert_ethereum_oracle_settle_spec_matches(self, spec_json: dict):
        assert spec_json["address"] == self.settle_contract_address
        assert spec_json["abi"] == self.settle_eth_call_abi
        assert spec_json["method"] == self.settle_eth_call_method

        if "every" in spec_json["trigger"]["timeTrigger"]:
            assert spec_json["trigger"]["timeTrigger"]["every"] == str(self.settle_eth_call_trigger_every)
        assert spec_json["requiredConfirmations"] == str(self.settle_eth_call_confirmations)
        assert spec_json["filters"][0]["conditions"][0]["value"] == str(self.settle_filter_value)
        assert spec_json["normalisers"][0]["name"] == list(self.settle_eth_call_normalisers.keys())[0]
        assert spec_json["normalisers"][0]["expression"] == list(self.settle_eth_call_normalisers.values())[0]

    def assert_ethereum_oracle_term_spec_matches_gql_result(self, oracle_data: dict):
        assert oracle_data["abi"][0] == self.term_eth_call_abi
        assert oracle_data["address"] == self.term_contract_address
        assert oracle_data["requiredConfirmations"] == self.term_eth_call_confirmations
        if self.term_eth_call_trigger_initial_timestamp == 0:
            assert oracle_data["trigger"]["trigger"]["initial"] == None
        else:
            dt = dateutil.parser.parse(oracle_data["trigger"]["trigger"]["initial"])
            assert dt.timestamp() == self.term_eth_call_trigger_initial_timestamp

        assert oracle_data["trigger"]["trigger"]["every"] == self.term_eth_call_trigger_every
        assert oracle_data["normalisers"][0]["name"] == list(self.term_eth_call_normalisers.keys())[0]
        assert oracle_data["normalisers"][0]["expression"] == list(self.term_eth_call_normalisers.values())[0]
        assert oracle_data["filters"][0]["key"]["name"] == self.term_key_name
        if oracle_data["filters"][0]["key"]["type"] == "TYPE_BOOLEAN":
            assert self.term_filter_key_type == "Boolean"
        else:
            assert self.term_filter_key_type == "Integer"

        assert oracle_data["filters"][0]["conditions"][0]["value"] == str(self.term_filter_value)
        assert (
            oracle_data["filters"][0]["conditions"][0]["operator"]
            == settings.oracleCondOper.get(self.term_filter_condition)["Name"]
        )

    def assert_ethereum_oracle_settle_spec_matches_gql_result(self, oracle_data: dict):
        assert oracle_data["abi"][0] == self.settle_eth_call_abi
        assert oracle_data["address"] == self.settle_contract_address
        assert oracle_data["requiredConfirmations"] == self.settle_eth_call_confirmations
        if self.settle_eth_call_trigger_initial_timestamp == 0:
            assert oracle_data["trigger"]["trigger"]["initial"] == None
        else:
            dt = dateutil.parser.parse(oracle_data["trigger"]["trigger"]["initial"])
            assert dt.timestamp() == self.settle_eth_call_trigger_initial_timestamp

        assert oracle_data["trigger"]["trigger"]["every"] == self.settle_eth_call_trigger_every
        assert oracle_data["normalisers"][0]["name"] == list(self.settle_eth_call_normalisers.keys())[0]
        assert oracle_data["normalisers"][0]["expression"] == list(self.settle_eth_call_normalisers.values())[0]
        assert oracle_data["filters"][0]["key"]["name"] == self.settle_key_name
        if oracle_data["filters"][0]["key"]["type"] == "TYPE_BOOLEAN":
            assert self.settle_filter_key_type == "Boolean"
        else:
            assert self.settle_filter_key_type == "Integer"

        assert oracle_data["filters"][0]["conditions"][0]["value"] == str(self.settle_filter_value)
        assert (
            oracle_data["filters"][0]["conditions"][0]["operator"]
            == settings.oracleCondOper.get(self.settle_filter_condition)["Name"]
        )

    def get_oracle_data_from_gql(self, ds_id: str = None):
        assert ds_id is not None, "no data source spec id was provided"

        ds_graphql_query = oracle_data_query % ds_id

        oracle_data_graphql_res = apiMod.API.execute_graphql_query(ds_graphql_query)
        edges = oracle_data_graphql_res["oracleDataBySpecConnection"]["edges"]
        assert len(edges) == 1
        return edges[0]["node"]["externalData"]["data"]


def list_oracle_data(oracle_spec_id):
    request = trd_v2.ListOracleDataRequest(oracle_spec_id=oracle_spec_id)
    try:
        response = api.grpc_stub_trd_data_v2.ListOracleData(request)
        return [edge.node for edge in response.oracle_data.edges]
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e
    return [edge.node for edge in response.oracle_data.edges]


def assert_datanode_data_source_status(
    ds_graphql_query=None, data_spec_id=None, datanode_client=None, status="STATUS_ACTIVE"
):
    ds_graphql_query = ds_graphql_query.replace("oracleSpecId_value", data_spec_id)
    # Retrieve the data source form the restored data node and assert the status of the data source
    data_source = apiMod.API.execute_graphql_query(ds_graphql_query, client=datanode_client)
    assert data_source["oracleSpec"]["dataSourceSpec"]["spec"]["id"] == data_spec_id
    assert data_source["oracleSpec"]["dataSourceSpec"]["spec"]["status"] == status


def assert_oracle_data(oracle_spec_id, count=0):
    termination_oracle_data = list_oracle_data(oracle_spec_id)
    assert (
        len(termination_oracle_data) == count
    ), f"Expected only one settlement data source event, received {termination_oracle_data}"


def compare_and_assert_oracle_data_elements(data_1, data_2, match=True):
    if match:
        assert data_1 == data_2, f"Expected data to match , {data_1} vs {data_2}"
    else:
        assert data_1 != data_2, f"Expected data NOT to match , {data_1} vs {data_2}"


def find_chain_events(validator_pub_key=None, party_id=None, start_block=None, end_block=None, event_type=None):
    """
    Search in tendermint between blocks st_block and nd_block for any chain-events of the given type
    and that involve the given party.
    """

    logging.info(
        f"scraping chain events of type {event_type} event for {party_id} submitted by {validator_pub_key}, search interval {start_block},  {end_block}"
    )
    evts = []
    while True:
        # get the block details from tendermint for this block
        res = tendermint.block_details(start_block)

        # read out all the transactions
        txns = res["block"]["data"]["txs"]

        # extract the chain events of the given type, and to the given party
        evts.extend(
            get_chain_events(txs=txns, submitter_pub_key=validator_pub_key, party_id=party_id, event_type=event_type)
        )

        # move to the next block
        start_block += 1
        if start_block >= end_block:
            break
    return evts


def get_chain_events(txs=None, submitter_pub_key=None, party_id=None, event_type=None):
    """
    Return a list of proto input_data from the given list of base64 encoded transactions
    from tendermint, matching where possibile with party_id.
    """
    assert event_type is not None

    chain_evts = []
    for tx in txs:
        # decode from base64 into bytes
        bb = base64.b64decode(tx)

        # unmarhshal the bytes into the transactions
        proto_txn = transaction_proto.Transaction()
        proto_txn.ParseFromString(bb)

        # unmarshal the input_data inside the transaction
        proto_input = transaction_proto.InputData()
        proto_input.ParseFromString(proto_txn.input_data)

        # transform into a dictionary
        msg = MessageToDict(proto_input)
        if msg.get("chainEvent") is None:
            continue

        found_party = ""
        if event_type == "DEPOSIT":
            if msg["chainEvent"].get("erc20") is None:
                continue
            if msg["chainEvent"]["erc20"].get("deposit") is None:
                continue

            # grab the party from the erc20-deposit event
            found_party = msg["chainEvent"]["erc20"]["deposit"]["targetPartyId"]
        elif event_type == "STAKE_DEPOSIT":
            if msg["chainEvent"].get("stakingEvent") is None:
                continue
            if msg["chainEvent"]["stakingEvent"].get("stakeDeposited") is None:
                continue
            # grab the party from the stake deposit event
            found_party = msg["chainEvent"]["stakingEvent"]["stakeDeposited"]["vegaPublicKey"]
        elif event_type == "ETH_CONTRACT_CALL":
            if msg["chainEvent"].get("contractCall")["specId"] is None:
                continue

        if found_party != party_id and party_id is not None:
            continue

        if submitter_pub_key is not None:
            if submitter_pub_key != proto_txn.pub_key:
                continue
            else:
                logging.info(f"Found chain event for validator {proto_txn}")

        logging.info(f"found chain event match: {proto_input}")
        chain_evts.append(proto_input)

    return chain_evts


def assert_oracle_data_events(
    market_id=None, search_list=None, data_source_spec_id=None, count=0, matched_spec_id_count=0
):
    oracle_data_events = utils.scan_events(
        settings.busEventTypeDict.get("OracleData")["Name"],
        marketId=market_id,
        search_list=search_list,
    )
    assert len(oracle_data_events) == count

    if count == 0:
        return

    assert (
        len(eval(oracle_data_events[0])["oracleData"]["externalData"]["data"]["matchedSpecIds"])
        == matched_spec_id_count
    )
    assert data_source_spec_id in (eval(oracle_data_events[0])["oracleData"]["externalData"]["data"]["matchedSpecIds"])
    return oracle_data_events


def assert_oracle_spec_in_matched_spec_id_list(data_source_spec_id=None, count=0, match=True):
    settle_oracle_data = list_oracle_data(data_source_spec_id)
    assert len(settle_oracle_data) == count
    if count == 0:
        return

    if match:
        assert (
            data_source_spec_id in settle_oracle_data[0].external_data.data.matched_spec_ids
        ), f"Settlement data source spec ID {data_source_spec_id} not found in data source data {settle_oracle_data}"
    else:
        assert (
            data_source_spec_id not in settle_oracle_data[0].external_data.data.matched_spec_ids
        ), f"Settlement data source spec ID {data_source_spec_id} not found in data source data {settle_oracle_data}"


def assert_chain_event_exists(validator_pub_key=None, initial_block_height=None):
    # find a chain event for this node
    now = time.time()
    while time.time() < now + 20:
        curr_block_height = int(networkMod.get_api_statistics().statistics.block_height)
        chain_events = find_chain_events(
            validator_pub_key=validator_pub_key,
            start_block=initial_block_height,
            end_block=curr_block_height,
            event_type="ETH_CONTRACT_CALL",
        )

        if len(chain_events) > 0:
            return
        time.sleep(0.5)

    assert False, f"unable to find a chain event for {validator_pub_key} since {initial_block_height}"


def assert_datasource_frequency(market_id, every):
    # lets check we've getting an oracle spec match being set up ~ every 5 seconds
    _, settlement_ds = networkMod.get_data_sources(market_id)

    # Ethereum time we count triggers from
    initial = int(settlement_ds["data"]["external"]["ethOracle"]["trigger"]["timeTrigger"]["initial"])
    logging.info(f"ethereum trigger started at {initial} for every {every}s")

    # poll until we have at least 4 pieces of oracle data so that we can check the frequencies
    tmout = time.time() + (every * 4) + 10
    while time.time() < tmout:
        oracle_data = list_oracle_data(settlement_ds["id"])
        if len(oracle_data) > 3:
            break
        time.sleep(0.5)
    assert len(oracle_data) > 3, f"expected more oracle data by now: {oracle_data}"

    # get all the metadata from each event

    eth_data = []
    for data in oracle_data:
        meta_data = data.external_data.data.meta_data
        data = {md.name: int(md.value) for md in meta_data}
        logging.info(f"oracle metadata: {data}")
        assert data.get("eth-block-time"), f"could not find eth-block-time in metadata"
        assert data.get("eth-block-height"), f"could not find eth-block-height in metadata"
        eth_data.append(data)

    # sort by ethereum-block heights
    eth_data.sort(key=lambda x: x["eth-block-height"])

    # API gives them newest first, we want to iterate oldest first
    last_data = eth_data[0]
    for data in eth_data[1:]:
        trigger1 = (last_data["eth-block-time"] - initial) // every
        trigger2 = (data["eth-block-time"] - initial) // every

        # the event was fired for Ethereum block n, we also want to test Ethereum block n-1
        # to make sure that the trigger wasn't a block late
        block = settings.get_w3().eth.get_block(int(data["eth-block-height"]) - 1)
        mid_trigger = (int(block.timestamp) - initial) // every
        logging.info(f"mid eth-block: {block}")
        logging.info(f"trigger1: {trigger1} trigger2: {trigger2} mid_trigger: {mid_trigger}")

        assert trigger1 == mid_trigger, f"eth call triggered too soon"
        assert trigger1 + 1 == trigger2, f"eth call triggered too late"
        last_data = data


def wait_for_oracle_spec_state(spec_id=None, expected_state=dspb.DataSourceSpec.STATUS_ACTIVE, timeout=5):
    now = time.time()
    while time.time() < now + timeout:
        resp = marketsTrading.get_oracle_spec(spec_id)
        if resp.oracle_spec.external_data_source_spec.spec.status == expected_state:
            return resp.oracle_spec.external_data_source_spec.spec.status
        else:
            logging.info(f"Still waiting for oracle spec to be updated to {expected_state}")
            time.sleep(0.5)

    assert (
        False
    ), f"Oracle spec has not been updated {expected_state=} vs {resp.oracle_spec.external_data_source_spec.spec.status}"
