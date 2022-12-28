import pytest
import logging
from modules.networkMod import networkMod
from modules.utils import utils
from modules.vegacapsule import network
from modules.apiMod import apiMod
import json


@pytest.mark.smoke
@pytest.mark.full
def test_ERC20_DepositWithdrawal_RoundTrip(context):
    """
    0031-ETHB-013 - A valid multisig bundle can be passed to the withdraw function to successfully withdraw ETH
    0031-ETHB-008 - An Ethereum Address can call the deposit function and successfully deposit any token that is listed via list_asset
    ERC20 Deposit - mints ERC20 token if needed and deposits using bridge contact
    to a vega wallet
    Then withdraw token from vega wallet back through ERC20 bridge to ethereum
    """
    bridge = network.ERC20Bridge()
    token = network.Token('VEGA')

    trader, pubkey = utils.setup_quick_user(context)
    trader_eth = networkMod.get_eth_accounts()[8]
    amount_to_mint = 10
    deposit_logs, deposit_event = bridge.erc20_deposits(context,
                                         token,
                                         trader,
                                         trader_eth,
                                         amount_to_mint,
                                         True,
                                         True)
    assert isinstance(deposit_logs['txn_hash'], str), f"ERC20 Deposit to Vega failed - no hash {deposit_logs=}"

    """
    ERC20 Withdrawal from Vega networkMod to Ethereum
    """
    # withdrawing to a different eth account than the original deposit
    trader_eth = networkMod.get_eth_accounts()[9]
    withdrawal_logs = bridge.erc20_withdrawals(context,
                                               token,
                                               trader,
                                               trader_eth,
                                               amount_to_mint)
    assert isinstance(withdrawal_logs['txn_hash'], str)
    assert withdrawal_logs['amount'] == token.erc20_token_formatter(amount_to_mint)
    logging.info("ERC20 Deposit and Withdrawal via ERC20 bridge successful")

    # Check that the deposit from above can be retrieved via graphql
    deposit_event = json.loads(deposit_event[0])
    deposit_id = deposit_event["deposit"]["id"]

    # Check that the withdrawal can be retrieved via graphql
    withdrawal_id = withdrawal_logs.get("withdrawal_id")

    # List of graphql queries to be executed
    graphql_queries_to_execute = ["Erc20Approval", "Withdrawals", "AssetListBundle", "ExplorerNodeVote",
                                  "ExplorerWithdrawalNew", "WithdrawalApproval"]

    # Input values required for the above graphql queries to run
    graphql_input_params = {"withdrawalId": withdrawal_id,
                            "depositId": deposit_id,
                            "partyId": pubkey,
                            "assetId": networkMod.return_VEGA_asset_id()}

    apiMod.execute_graphql_queries(query_list=graphql_queries_to_execute, input_params=graphql_input_params)



