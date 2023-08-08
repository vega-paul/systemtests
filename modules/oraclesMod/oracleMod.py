import json
import logging
import uuid

import grpc
from google.protobuf.json_format import MessageToDict

import settings
import vega.data.v1.data_pb2 as data
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules import exceptionHandler
from modules.apiMod import apiMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import oraclePropKeyType, oracleCondOper
from vega import (
    markets_pb2 as mrkt,
    data_source_pb2 as data_source,
)
from vega.commands.v1 import data_pb2 as orcl
from vega.data.v1 import spec_pb2 as spec

api = apiMod.get_api()


class DataSource:
    def __init__(self):
        super(DataSource, self).__init__()

    def enrich_signers(self):
        # convert wallets to public keys if keys not supplied
        # can term and settle on diff keys

        if self.public_key is None:
            assert self.wallet_id is not None, f"Wallet ID is not supplied"
            if type(self.wallet_id) == list:
                pubkeys = [utils.trader_lookup(wallet) for wallet in self.wallet_id]
                self.public_key = pubkeys
            else:
                self.public_key = utils.trader_lookup(self.wallet_id)
        else:
            # iterate over supplied keys to get walletIds
            if type(self.public_key) == list:
                wallets = [utils.inverse_trader_lookup(settings.context, key) for key in self.public_key]
                self.wallet_id = wallets

    def build_eth_call_settle_data_source_spec(self, fltrs):
        eth_time_trigger = data_source.EthTimeTrigger(
            initial=self.eth_call_settle_trigger_initial_timestamp,
            every=self.eth_call_trigger_every,
        )

        eth_call_trigger = data_source.EthCallTrigger(time_trigger=eth_time_trigger)

        normalisers = []
        for k, v in self.eth_call_normalisers.items():
            normalisers.append(data_source.Normaliser(name=k, expression=v))

        eth_call_spec = data_source.EthCallSpec(
            address=self.eth_call_address,
            abi=self.eth_call_abi,
            method=self.eth_call_method,
            args=self.eth_call_args,
            trigger=eth_call_trigger,
            required_confirmations=self.eth_call_confirmations,
            normalisers=normalisers,
            filters=fltrs,
        )
        return eth_call_spec

    def build_eth_call_termination_spec(self, fltrs):
        eth_time_trigger = data_source.EthTimeTrigger(
            initial=self.eth_call_term_trigger_initial_timestamp,
            every=self.eth_call_trigger_every,
        )

        eth_call_trigger = data_source.EthCallTrigger(time_trigger=eth_time_trigger)

        normalisers = []
        for k, v in self.eth_call_normalisers.items():
            normalisers.append(data_source.Normaliser(name=k, expression=v))

        eth_call_spec = data_source.EthCallSpec(
            address=self.eth_call_address,
            abi=self.eth_call_abi,
            method=self.eth_call_method,
            args=self.eth_call_args,
            trigger=eth_call_trigger,
            required_confirmations=self.eth_call_confirmations,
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
                    key=spec.PropertyKey(number_decimal_places=self.settlement_number_decimal_places), conditions=[cond]
                )
                fltr.key.name = key_name
                fltr.key.type = oraclePropKeyType.get(key_type)["Val"]
                fltrs.append(fltr)
        else:
            cond = spec.Condition(
                value=str(self.filter_value), operator=oracleCondOper.get(self.filter_condition)["Val"]
            )
            fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond])
            fltr.key.name = self.key_name
            fltr.key.type = oraclePropKeyType.get(self.filter_key_type)["Val"]
            fltr.key.number_decimal_places = int(self.settlement_number_decimal_places)
            fltrs = [fltr]
        return fltrs

    def internal_term_spec(
        self,
        filter_value=True,
        filter_key_type="Timestamp",
        filter_condition="Equals",
    ):
        self.key_name = "vegaprotocol.builtin.timestamp"
        self.filter_key_type = filter_key_type
        self.filter_value = filter_value
        self.filter_condition = filter_condition

        try:
            condition = oracleCondOper.get(self.filter_condition)["Val"]
        except TypeError:
            raise AssertionError(f"Failed to convert termination condition - is {self.filter_condition} valid?")
        cond2 = spec.Condition(value=str(self.filter_value), operator=condition)
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond2])
        fltr.key.name = self.key_name
        fltr.key.type = oraclePropKeyType.get(self.filter_key_type)["Val"]
        filters = [fltr]
        self.build_signers_for_spec_internal(filters)
        tt = data_source.DataSourceSpecConfigurationTime(conditions=[cond2])
        internal_source_config = data_source.DataSourceDefinitionInternal(time=tt)
        self.spec = data_source.DataSourceDefinition(internal=internal_source_config)
        return self

    def external_term_spec(
        self,
        wallet_id=None,
        public_key=None,
        key_name: str = "external.test.termination_" + uuid.uuid4().hex.upper()[0:10],
        filter_condition: str = "Equals",
        filter_key_type="Integer",
        filter_value=True,
        open_oracle_keys=None,
        **kwargs,
    ):
        self.key_name = key_name
        self.wallet_id = wallet_id
        self.public_key = public_key
        self.enrich_signers()
        try:
            condition = oracleCondOper.get(filter_condition)["Val"]
        except TypeError:
            raise AssertionError(f"Failed to convert termination condition - is {filter_condition} valid?")
        cond2 = spec.Condition(value=str(filter_value), operator=condition)
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond2])
        fltr.key.name = key_name
        fltr.key.type = oraclePropKeyType.get(filter_key_type)["Val"]
        fltrs = [fltr]
        data_source_spec_config = self.build_signers_for_spec(self.public_key, fltrs, open_oracle_keys)
        external_source_config = data_source.DataSourceDefinitionExternal(oracle=data_source_spec_config)
        self.spec = data_source.DataSourceDefinition(external=external_source_config)
        return self

    def ethereum_term_spec(
        self,
        eth_key_name="oracle.test.termination_" + uuid.uuid4().hex.upper()[0:10],
        eth_call_method="getPrice",
        eth_call_args: list = [],
        eth_call_confirmations: int = 2,
        eth_call_trigger_every: int = 0,
        eth_call_normalisers: dict = None,
        eth_filter_key_type="Boolean",
        eth_filter_value=True,
        eth_filter_condition="Equals",
        eth_block_trigger_time_increment: int = 1,  # default terminate contract block + 1
        eth_initial_contract_price: int = 2,
        public_key=None,
        wallet_id=None,
        abi=None,
        contract=None,
        contract_address=None,
        block=None,
    ):
        self.key_name = eth_key_name

        # Build and Deploy contract - only if not already
        if abi is not None:
            self.abi = abi
            self.contract = contract
            self.contract_address = contract_address
            self.block = block
        else:
            (
                self.abi,
                self.contract,
                self.contract_address,
                self.block,
            ) = networkMod.deploy_ethereum_oracle_test_contract(eth_initial_contract_price)
        self.eth_call_address = self.contract_address
        self.eth_call_abi = json.dumps(self.abi)
        self.eth_call_method = eth_call_method
        self.eth_call_args = eth_call_args
        self.eth_call_confirmations = eth_call_confirmations
        self.filter_key_type = eth_filter_key_type
        self.filter_condition = eth_filter_condition
        self.filter_value = eth_filter_value

        if eth_call_normalisers is None:
            self.eth_call_normalisers = {eth_key_name: "true"}
        else:
            self.eth_call_normalisers = eth_call_normalisers

        # must not trigger until after the block in which the contract has been deployed
        self.eth_call_term_trigger_initial_timestamp = self.block.timestamp + eth_block_trigger_time_increment
        self.eth_call_trigger_every = eth_call_trigger_every

        logging.info(f"Block timestamp {self.block.timestamp}")
        logging.info(f"Trigger initial timestamp {self.eth_call_term_trigger_initial_timestamp}")

        cond = spec.Condition(value=str(eth_filter_value), operator=oracleCondOper.get(self.filter_condition)["Val"])
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond])
        fltr.key.name = eth_key_name
        fltr.key.type = oraclePropKeyType.get(self.filter_key_type)["Val"]
        fltrs = [fltr]

        eth_call_spec = self.build_eth_call_termination_spec(fltrs)
        external_source_config = data_source.DataSourceDefinitionExternal(eth_oracle=eth_call_spec)
        self.spec = data_source.DataSourceDefinition(external=external_source_config)
        return self

    def internal_settle_spec(self):
        raise AssertionError("Not supported!")

    def external_settle_spec(
        self,
        wallet_id=None,
        public_key=None,
        filter_condition="GtThanEqual",
        filter_key_type="Integer",
        filter_value="0",
        key_name="oracle.test.settlement_" + uuid.uuid4().hex.upper()[0:10],
        settlement_number_decimal_places: int = 3,
        open_oracle_keys=None,
        settlement_filters=None,
    ):
        if open_oracle_keys is None:
            open_oracle_keys = []
        self.wallet_id = wallet_id
        self.public_key = public_key
        self.enrich_signers()
        self.filter_condition = filter_condition
        self.filter_key_type = filter_key_type
        self.filter_value = filter_value
        self.key_name = key_name
        self.settlement_number_decimal_places = settlement_number_decimal_places
        self.open_oracle_keys = open_oracle_keys
        self.settlement_filters = settlement_filters

        # if settlement_filters provided this contains key_name, type, condition, value
        # overwrite binding key_name with first filter key_name
        # Need to confirm how we should handle multiple filters
        if self.settlement_filters is not None:
            self.key_name = self.settlement_filters[0][0]

        data_source_spec_config = self.build_signers_for_spec(
            self.public_key, self.create_settlement_filters(), self.open_oracle_keys
        )
        external_source_config = data_source.DataSourceDefinitionExternal(oracle=data_source_spec_config)
        self.spec = data_source.DataSourceDefinition(external=external_source_config)
        return self

    def ethereum_settle_spec(
        self,
        eth_key_name="ethereum.oracle.test.settlement_" + uuid.uuid4().hex.upper()[0:10],
        eth_filter_condition: str = "GtThanEqual",
        eth_filter_key_type: str = "Integer",
        eth_filter_value: str = "0",
        eth_call_method="getPrice",
        eth_call_args: list = [],
        eth_call_confirmations: int = 2,
        eth_call_normalisers: dict = None,
        eth_call_trigger_every: int = 0,
        eth_block_trigger_time_increment: int = 1,
        eth_initial_contract_price: int = 2,
        settlement_number_decimal_places: int = 3,
        contract_deployed=False,
        abi=None,
        contract=None,
        contract_address=None,
        block=None,
        public_key=None,
        wallet_id=None,
    ):
        if not contract_deployed:
            (
                self.abi,
                self.contract,
                self.contract_address,
                self.block,
            ) = networkMod.deploy_ethereum_oracle_test_contract(eth_initial_contract_price)
        else:
            self.abi = abi
            self.contract = contract
            self.contract_address = contract_address
            self.block = block
        if eth_call_normalisers is None:
            self.eth_call_normalisers = {eth_key_name: "$[0]"}
        else:
            self.eth_call_normalisers = eth_call_normalisers
        self.eth_call_address = self.contract_address
        self.eth_call_abi = json.dumps(self.abi)
        self.eth_call_method = eth_call_method
        self.eth_call_args = eth_call_args
        self.eth_call_confirmations = eth_call_confirmations
        self.eth_call_settle_trigger_initial_timestamp = self.block.timestamp + eth_block_trigger_time_increment
        self.eth_call_trigger_every = eth_call_trigger_every
        self.settlement_filters = None
        self.filter_key_type = eth_filter_key_type
        self.filter_condition = eth_filter_condition
        self.filter_value = eth_filter_value
        self.key_name = eth_key_name
        self.settlement_number_decimal_places = settlement_number_decimal_places
        logging.info(f"Block timestamp {self.block.timestamp}")
        logging.info(f"Settle initial timestamp {self.eth_call_settle_trigger_initial_timestamp}")
        eth_call_spec = self.build_eth_call_settle_data_source_spec(self.create_settlement_filters())
        external_source_config = data_source.DataSourceDefinitionExternal(eth_oracle=eth_call_spec)
        self.spec = data_source.DataSourceDefinition(external=external_source_config)
        return self


class Oracle:
    def __init__(
        self,
        term_type="Internal",
        wallet_id: str = None,
        public_key: str = None,
        term_wallet_id: str = None,
        term_public_key: str = None,
        term_key_name: str = "oracle.test.termination_" + uuid.uuid4().hex.upper()[0:10],
        term_filter_condition: str = "Equals",
        term_filter_key_type="Boolean",
        term_filter_value=True,
        settle_type="External",
        settle_wallet_id: str = None,
        settle_public_key: str = None,
        settle_filter_condition="GtThanEqual",
        settle_filter_key_type="Integer",
        settle_filter_value="0",
        settle_key_name="oracle.test.settlement_" + uuid.uuid4().hex.upper()[0:10],
        settlement_number_decimal_places: int = 3,
        open_oracle_keys=None,
        settlement_filters=None,
        eth_term_key_name="ethereum.oracle.test.termination_" + uuid.uuid4().hex.upper()[0:10],
        eth_term_call_args: list = [],
        eth_term_call_method="getPrice",
        eth_term_eth_call_confirmations: int = 2,
        eth_term_call_trigger_every: int = 1,
        eth_term_filter_condition="Equals",
        eth_term_call_normalisers: dict = None,
        eth_term_filter_key_type="Timestamp",
        eth_term_filter_value=True,
        eth_term_block_trigger_time_increment: int = 1,  # default terminate contract block + 1
        eth_initial_contract_price: int = 2,
        eth_settle_key_name="ethereum.oracle.test.settlement_" + uuid.uuid4().hex.upper()[0:10],
        eth_settle_filter_value: str = "0",
        eth_settle_call_method="getPrice",
        eth_settle_call_args: list = [],
        eth_settle_call_confirmations: int = 2,
        eth_settle_call_normalisers: dict = None,
        eth_settle_block_trigger_time_increment: int = 1,
        eth_settle_call_trigger_every: int = 1,
        eth_settle_filter_key_type="Integer",
        eth_settle_filter_condition: str = "GtThanEqual",
    ):
        # oracle defines two data sources depending on types

        self.term_type = term_type
        self.settle_type = settle_type
        self.term_wallet_id = term_wallet_id
        self.term_public_key = term_public_key
        self.settle_wallet_id = settle_wallet_id
        self.settle_public_key = settle_public_key

        # if universal keys supplied - use these for all trx
        if wallet_id is not None:
            self.term_wallet_id = self.settle_wallet_id = wallet_id
        if public_key is not None:
            self.term_public_key = self.settle_public_key = public_key

        if type(term_filter_value) == bool:
            term_filter_key_type = "Boolean"

        self.contract_deployed = False
        self.abi = None
        self.contract_address = None
        self.contract = None
        self.block = None

        if type(term_filter_value) == int or type(term_filter_value) == str:
            term_filter_key_type = "Timestamp"
            term_key_name = "vegaprotocol.builtin.timestamp"  # all timebased terminations must use this key

        term_data_source = DataSource()
        match self.term_type.upper():
            case "INTERNAL":
                self.term_spec = term_data_source.internal_term_spec(
                    filter_value=term_filter_value,
                    filter_key_type=term_filter_key_type,
                    filter_condition=term_filter_condition,
                )
            case "EXTERNAL":
                self.term_spec = term_data_source.external_term_spec(
                    wallet_id=self.term_wallet_id,
                    public_key=self.term_public_key,
                    key_name=term_key_name,
                    filter_condition=term_filter_condition,
                    filter_value=term_filter_value,
                    filter_key_type=term_filter_key_type,
                    open_oracle_keys=open_oracle_keys,
                )
            case "ETHEREUM":
                self.term_spec = term_data_source.ethereum_term_spec(
                    eth_key_name=eth_term_key_name,
                    eth_call_method=eth_term_call_method,
                    eth_call_args=eth_term_call_args,
                    eth_call_confirmations=eth_term_eth_call_confirmations,
                    eth_call_trigger_every=eth_term_call_trigger_every,
                    eth_call_normalisers=eth_term_call_normalisers,
                    eth_filter_key_type=eth_term_filter_key_type,
                    eth_filter_value=eth_term_filter_value,
                    eth_filter_condition=eth_term_filter_condition,
                    eth_block_trigger_time_increment=eth_term_block_trigger_time_increment,
                    eth_initial_contract_price=eth_initial_contract_price,
                )
                self.contract_deployed = True
            case _:
                logging.info("term spec type not matched")

        settle_data_source = DataSource()
        match self.settle_type.upper():
            case "INTERNAL":
                raise AssertionError("Not supported!")
            case "EXTERNAL":
                self.settle_spec = settle_data_source.external_settle_spec(
                    wallet_id=self.settle_wallet_id,
                    public_key=self.settle_public_key,
                    key_name=settle_key_name,
                    filter_condition=settle_filter_condition,
                    filter_value=settle_filter_value,
                    filter_key_type=settle_filter_key_type,
                    settlement_number_decimal_places=settlement_number_decimal_places,
                    open_oracle_keys=open_oracle_keys,
                    settlement_filters=settlement_filters,
                )
            case "ETHEREUM":
                self.settle_spec = settle_data_source.ethereum_settle_spec(
                    eth_key_name=eth_settle_key_name,
                    eth_call_method=eth_settle_call_method,
                    eth_call_args=eth_settle_call_args,
                    eth_call_confirmations=eth_settle_call_confirmations,
                    eth_call_trigger_every=eth_settle_call_trigger_every,
                    eth_call_normalisers=eth_settle_call_normalisers,
                    eth_filter_key_type=eth_settle_filter_key_type,
                    eth_filter_value=eth_settle_filter_value,
                    eth_filter_condition=eth_settle_filter_condition,
                    eth_block_trigger_time_increment=eth_settle_block_trigger_time_increment,
                    eth_initial_contract_price=eth_initial_contract_price,
                    contract_deployed=self.contract_deployed,
                    abi=term_data_source.abi,
                    contract=term_data_source.contract,
                    contract_address=term_data_source.contract_address,
                    block=term_data_source.block,
                )
            case _:
                logging.info("term spec type not matched")

        self.binding_spec = mrkt.DataSourceSpecToFutureBinding(
            settlement_data_property=self.settle_spec.key_name,
            trading_termination_property=self.term_spec.key_name,
        )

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

        # if pubkey not supplied use settlement then term attributes to derive wallet_id
        wallet_id = None
        if pubkey is None:
            wallet_id = next((item for item in [self.settle_wallet_id, self.term_wallet_id] if item is not None), None)
            if wallet_id is None:
                pubkey_to_use = next(
                    (item for item in [self.settle_public_key, self.term_public_key] if item is not None), None
                )
                if pubkey_to_use is None:
                    raise AssertionError(f"send_message fails - no pubkey/walletIds found in oracle")
                else:
                    wallet_id = utils.inverse_trader_lookup(settings.get_context(), pubkey_to_use)
        else:
            wallet_id = utils.inverse_trader_lookup(settings.get_context(), pubkey)
        assert wallet_id is not None

        # build oracle trx payload
        payload = bytes(json.dumps(message), "utf-8")
        msg = orcl.OracleDataSubmission(
            source=source,
            payload=payload,
        )

        req = {"oracleDataSubmission": MessageToDict(msg, including_default_value_fields=True)}
        logging.info(f"Sending data source data message {source=} {payload=} {error=} {exception_expected=}")
        resp = walletsMod.wallet_sign_submit_txn_v2(settings.get_context(), wallet_id, req)
        if error:
            assert error in resp
        else:
            if exception_expected:
                assert "transactionHash" not in resp
            else:
                assert "transactionHash" in resp
        return resp

    def eth_send_settlement_data(self, price):
        set_price_transaction = self.settle_spec.contract.functions.setPrice(price).transact(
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
                precision = self.settle_spec.settlement_number_decimal_places
            scaled_price = marketsTrading.apply_market_precision(override_market_precision=precision, price=price)
        else:
            scaled_price = price
        if pubkey is None:
            pubkey = self.settle_public_key
        self.send_message(
            message={self.settle_spec.key_name: str(scaled_price)},
            pubkey=pubkey,
            source=source,
            exception_expected=exception_expected,
        )

    def send_termination_value(self, value):
        """Sends the oracle termination value"""
        self.send_message({self.term_spec.key_name: value})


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
