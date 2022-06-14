import pytest

from managers import layer
from modules.genMod import genesis
from modules.smartContractsMod import contractMod
from modules.utils import utils
import logging

from modules.vegacapsule.network import Network

np = genesis.Genesis()
prep_data = layer.Prep_data()
network = Network()


@pytest.fixture(scope="module")
def set_bridge():
    """
    Set a bridge for both test flows
    """
    bridge = contractMod.ERC20Bridge()
    return bridge


@pytest.mark.skip('ERC20 asset removal from bridge not implemented yet')
def test_valid_multisig_flow(context, set_bridge):
    """
    0031-ETHB-008
    0031-ETHB-009
    0031-ETHB-013
    0031-ETHB-016
    0031-ETHB-019

    """
    bridge = set_bridge

    # use ETH ganache wallet
    trader_eth = contractMod.get_eth_accounts()[5]

    # create asset, preferably not 'VEGA', just to prove we can use any
    # todo: create ERC20 asset, the internal one below doesn't work for bridges
    #  asset_id = prep_data.create_asset(context, asset_name='NEWASSET', create_new=True)
    token = contractMod.Token('NEWASSET')
    # create a trader
    trader, pubkey = utils.setup_quick_user(context)

    # set and scale lifetime limit and threshold
    threshold = 500
    lifetime_limit = 10000
    scaled_threshold = token.erc20_token_formatter(fixed=threshold)
    scaled_lifetime_limit = str(token.erc20_token_formatter(fixed=lifetime_limit))

    # list asset on the bridge (0031-ETHB-016)
    receipt, txn_hash = bridge.list_asset(asset_source=token.address,
                                          vega_asset_id=asset_id,
                                          lifetime_limit=scaled_lifetime_limit,
                                          withdraw_threshold=scaled_threshold)
    logging.info(receipt, txn_hash)

    receipt, txn_hash = bridge.remove_asset(asset_source=token.address)
    logging.info(receipt, txn_hash)

    # deposit tokens to bridge (0031-ETHB-008) (check event scanner to make sure it reached destination.
    amount = 20
    deposit_logs = bridge.erc20_deposits(context,
                                         token,
                                         trader,
                                         trader_eth,
                                         amount)
    # withdraw some tokens back to ETH account (0031-ETHB-013)

    # remove asset from the bridge (0031-ETHB-019) (figure out how)
    # todo: this is not implemented yet
    # deposit on removed asset fails (0031-ETHB-009)

    # withdrawal on removed asset works


@pytest.mark.skip("waits for ERC20 asset listing to bridge")
def test_invalid_multisig_flow(set_bridge):
    """
    0031 - ETHB - 014
    0031 - ETHB - 017
    0031 - ETHB - 020
    """
    bridge = set_bridge

    # todo: create ERC20 asset, the internal one below doesn't work for bridges
    #  asset_id = prep_data.create_asset(context, asset_name='NEWASSET', create_new=True)
    token = contractMod.Token('NEWASSET')

    # set and scale lifetime limit and threshold
    threshold = 500
    lifetime_limit = 10000
    scaled_threshold = token.erc20_token_formatter(fixed=threshold)
    scaled_lifetime_limit = str(token.erc20_token_formatter(fixed=lifetime_limit))

    # list asset on the bridge
    receipt, txn_hash = bridge.list_asset(asset_source=token.address,
                                          vega_asset_id=asset_id,
                                          lifetime_limit=scaled_lifetime_limit,
                                          withdraw_threshold=scaled_threshold)

    # deposit tokens

    # mess up the multisig bundle and use it for the below actions:
    # withdraw fails  (0031-ETHB-014)

    # listing new asset on bridge fails  (0031-ETHB-017)

    # removing existing asset from bridge fails  (0031-ETHB-020)
