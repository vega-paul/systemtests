import logging
import pytest

from managers import layer
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.bankingMod import bankingMod
from modules.smartContractsMod import contractMod
from modules.govMod import governMod
from modules.lnlMod import lnlMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.vegacapsule import commands

prep_data = layer.Prep_data()


@pytest.fixture(scope="module", autouse=True)
def lnl_module_setup(context):
    # logging.info("Stopping network")
    # commands.stop_network()
    # logging.info("Starting network")
    # commands.start_network()
    contractMod.all_nodes_self_delegate(context)
    pass


@pytest.mark.smoke
@pytest.mark.network
def test_accepted_non_enacted_market_restored(context,
                                              asset,
                                              proposer,
                                              liq_prov,
                                              trader,
                                              traders,
                                              ):
    """
    Market is proposed, accepted, restored (0005-NP-LIMN-009)
    """
    # Note the stakeholder being used, and what their balance is.
    # Propose a market, which will be enacted in 1 year.
    _market = governMod.Market(context, proposer=proposer, liqProv=liq_prov, enactTimeOffset=3 * 24 * 60 * 60)
    market, end_state = _market.propose(proposer, state="Passed")
    # Submit orders for some traders, so that we can confirm their order is closed, and that the market does not uncross
    ordersMod.limit_order_submit(context, market=market, side="Buy", price="950", trader=trader, tforce="GTC",
                                 confirm_datanode=True)
    ordersMod.limit_order_submit(context, market=market, side="Sell", price="950", trader=traders[1], tforce="GTC",
                                 confirm_datanode=True)
    ordersMod.limit_order_submit(context, market=market, side="Sell", price="950", trader=traders[2], tforce="GTC",
                                 confirm_datanode=True)

    accounts_before = apiMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]
    market_before = marketsTrading.GetMarket(marketId=market)
    orders_before = marketsTrading.GetOrdersByMarket(marketId=market)
    trader_accounts_before = apiMod.get_api_accounts(context["pubkeys"][trader])["accounts"]
    assert market_before

    # Now restart the network from checkpoint.
    commands.restart_network_from_checkpoint()

    # Proposer accounts should be untouched. Trader account should
    accounts_after = apiMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]
    market_after = marketsTrading.GetMarket(marketId=market)
    assert market_after
    assert market_after["state"] == "STATE_PENDING"
    lnlMod.json_compare(accounts_before, accounts_after)  # Proposer should still have bond account.
    orders_after_checkpoint = marketsTrading.GetOrdersByMarket(market)
    trader_accounts_after = apiMod.get_api_accounts(context["pubkeys"][trader])["accounts"]
    check_party_post_checkpoint_accounts(trader_accounts_before, trader_accounts_after)
    assert len(orders_after_checkpoint) == 0


def check_party_post_checkpoint_accounts(pre_checkpoint_accounts, post_checkpoint_accounts):
    """Checks that the accounts post checkpoint are correct, by adding any asset margin accounts to the general account,
    then confirming they are equal."""
    modified_post_list = [a for a in post_checkpoint_accounts if a['type'] == "ACCOUNT_TYPE_GENERAL"]
    for post_account in post_checkpoint_accounts:
        # Check the new general account for each asset matches the sum of margin and general before.
        # Margin accounts are swallowed by the general account.
        assert int(post_account['balance']) == sum(
            [int(a['balance']) for a in pre_checkpoint_accounts if a['asset'] == post_account['asset']]
        )


def test_orders_and_positions_not_maintained_across_checkpoints(context, market, traders):
    """
    Orders and positions are not maintained across resets, balances are (0005-NP-LIMN-008)
    """
    start_balances = accountsMod.get_balances(traders)
    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 1000,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 3,
            "price": 795,
            "side": "Buy",
            "trader": traders[2],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": context["traders"][4],
            "tforce": "GTC",
        },
    ]
    prep_data.pool_limit_orders()

def test_recurring_rewards_transfer(context):
    """
    Checks that recurring rewards transfers are persisted after checkpoint save/load.
    """
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="10s")
    utils.wait_until_epoch_length_updated(10)
    # Make sure each test doesn't attempt to reset this setting.
    context['param_changes'] = []

    # Set up a user which delegates stake to a node.
    traders = prep_data.traders(context, count=2, trader_type="lnl_rewards", asset_to_deposit=None)

    trader0_pubkey = context["pubkeys"][traders[0]]
    logging.info(trader0_pubkey)

    # Set up an account which does a recurring transfer to the global reward account
    contractMod.deposit_vega_in_pubkey(trader0_pubkey, wait_for_balance=True)
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    import time
    time.sleep(20)
    start_epoch = epoch.epoch.seq + 2
    b = accountsMod.get_balances([traders[0]], asset=contractMod.return_erc20_asset_id()[1]),  # Vega pubkey
    logging.info(f"Found {b} balance for trader")
    t = bankingMod.Transfers(
        transfer_from_account=traders[0],
        transfer_to_account=contractMod.return_erc20_asset_id()[1],  # Vega pubkey
        transfer_to_account_type="Reward",
        transfer_asset=contractMod.return_erc20_asset_id()[1],
        transfer_amount="1",
    )
    t.transfer_oneoff(None)
    # t.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=5)
    time.sleep(20)
    # t.transfer_oneoff(start_epoch)
    b = accountsMod.get_balances([traders[0]], asset=contractMod.return_erc20_asset_id()[1]),  # Vega pubkey
    logging.info(f"Found {b} balance for trader")
    t.transfer_oneoff(None)
    # t.transfer_recurring(transfer_start_epoch=start_epoch, transfer_number_of_recurrences=5)
    import pdb; pdb.set_trace()

    # Check that rewards are being distributed.

    # Restart from checkpoint.

    # Check that rewards are still being distributed.
