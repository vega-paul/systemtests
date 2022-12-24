import logging

import pytest

from modules.acctsMod.accountsMod import wait_for_balances_greater
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import (
    wait_for_market_terminated, wait_for_market_settled, wait_for_market_state, get_market
)
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from modules.acctsMod import accountsMod


@pytest.fixture(scope='module')
def asset(context):
    new_asset = astsMod.create_asset(context, asset_name='lifecycle_asset', decimals=6)
    return new_asset


@pytest.mark.full
@pytest.mark.market_lifecycle
def test_market_rejected(
        context,
        proposer,
        asset
):
    """
    0043-MKTL-001 - a proposed market refused by the voters ends in rejected state and orders can't be submitted
    """
    trader = \
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, asset_to_deposit='lifecycle_asset')[
        0]  # Only need three traders for this test
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              # avoid interference with other oracles
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=context['lifecycle_asset'], oracle=oracle)
    _market.propose(proposer, vote_profile='N', confirm_vote=True, state='Declined')

    with pytest.raises(AssertionError, match=r".*Unable to.*"):
        failed_order = ordersMod.limit_order_submit(
            context,
            market=_market.id,
            size=5,
            price=1300,
            side="Buy",
            trader=trader,
            tforce="GTC",
        )


@pytest.mark.full
@pytest.mark.market_lifecycle
@pytest.mark.parametrize('unusual_price, tradeprice', [
    (200_000, 1000)
])
def test_market_lifecycle(
        context,
        proposer,
        asset,
        unusual_price,
        tradeprice
):
    """
    0043-MKTL-002 - filling all orders on one side of the book will trigger a liquidity auction
    """
    traders = marketsTrading.traders(context, count=3, new_trader_set=True,
                                     deposit=True,
                                     asset_to_deposit='lifecycle_asset')  # Only need three traders for this test
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              # avoid interference with other oracles
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=context['lifecycle_asset'], oracle=oracle)
    _market.propose(proposer, state="Enacted")
    wait_for_market_state(_market.id, 'STATE_PENDING')
    assert get_market(marketId=_market.id)["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True,
                           asset_to_use='lifecycle_asset')  # We have no orders to keep, but saves a few seconds.
    wait_for_market_state(_market.id, 'STATE_ACTIVE')

    assert get_market(marketId=_market.id)["tradingMode"] == "TRADING_MODE_CONTINUOUS"
    order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=tradeprice,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=tradeprice,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater([traders[0], traders[1]], [0, 0], type="Margin", asset=asset,
                              market=_market.id)

    logging.info(
        "\nSend the market to liquidity monitoring auction state by placing three orders and filling sell side orders on the book")
    for _ in range(3):
        order_3 = ordersMod.limit_order_submit(
            context,
            market=_market.id,
            size=10,
            price=unusual_price,
            side="Buy",
            trader=traders[2],
            tforce="GTC",
        )
    wait_for_market_state(_market.id, 'STATE_SUSPENDED')

    logging.info("\nMarket is now suspended! Let's place some crossing GFA orders in AUCTION mode:\n")
    cross_order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=1100,
        side="Buy",
        trader=traders[0],
        tforce="GFA",
    )
    cross_order2 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=1050,
        side="Sell",
        trader=traders[1],
        tforce="GFA",
    )
    logging.info("\n\nThis is where we add missing orders and get back to normal trading\n")
    ordersMod.submit_orders_to_add_price_liquidity(context, _market.id)
    wait_for_market_state(_market.id, 'STATE_ACTIVE')
    assert get_market(marketId=_market.id)["tradingMode"] == "TRADING_MODE_CONTINUOUS"


    logging.info("Terminate trading")
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)

    logging.info("Settle the market")
    oracle.send_settlement_data('1300')
    wait_for_market_settled(_market.id)


@pytest.mark.full
@pytest.mark.market_lifecycle
def test_market_cancelled(
        context,
        proposer,       
        asset,       
):
    """
    0043-MKTL-003 - Market never leaves opening auction, trading terminated trigger rings, market cancelled
    """
    traders = marketsTrading.traders(context, count=3, new_trader_set=True,
                                     deposit=True,
                                     asset_to_deposit=context["AssetID"])  # Only need three traders for this test
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              # avoid interference with other oracles
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",
                              )

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000
                          )
    market = governMod.Market(context, 
        proposer=ruser, 
        assetId=context["AssetID"], 
        oracle=oracle,
        enactTimeOffset=3 * 24 * 60 * 60, 
    )
    market.propose(proposer, state="Passed")
    wait_for_market_state(market.id, 'STATE_PENDING')

    buy_shape = [[2, "bestBidPrice", 50],[7, "midPrice", 100]]
    sell_shape = [[13, "bestOfferPrice", 50], [5, "midPrice", 150]]  

    # submit LP
    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market.id,
        trader=ruser,
        commitment=200000,
        fee="0.01",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10)
    )
    # assert result hash is correct
    assert result.get("txHash") != ""
   
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID"], expbal=astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=49800000)
    )    
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=market.id)
        == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=200000)
    )

    # Submit orders for some traders, so that we can confirm their order is closed, and that the market does not uncross
    order_profile_dict = [       
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[2],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    assert get_market(marketId=market.id)["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"
    
    # terminate the market prematurely to get it cancelled
    oracle.send_message({oracle.termination_key_name: "True"})

    # wait for the market to get cancelled
    wait_for_market_state(market.id, "STATE_CANCELLED", timeout=10)
    
    # expect the general balance of the LP provider to have gone back to what it was
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=ruser, accType="General", assetId=context["AssetID"], expbal=astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=50000000)
    )
    



@pytest.mark.full
@pytest.mark.market_lifecycle
def test_market_termination_before_voting(
        context,
        proposer,       
        asset,       
):
    """
    Test for panic caused when market is terminated while voting takes place
    """
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              # avoid interference with other oracles
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",
                              )

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000
                          )
    market = governMod.Market(context, 
        proposer=ruser, 
        assetId=context["AssetID"], 
        oracle=oracle,
        enactTimeOffset=3 * 60, 
    )
    market.propose(proposer, state="Open")
    wait_for_market_state(market.id, 'STATE_PROPOSED')

    # the market is in proposed state and the proposal is open
    # now let's terminate the market - we expect this to be ignored
     # terminate the market prematurely to get it cancelled
    oracle.send_message({oracle.termination_key_name: "True"})

    # nothing should happen
    wait_for_market_state(market.id, 'STATE_PROPOSED')    

    # now vote to get the proposal rejected
    governMod.SubmitVoteForProposal(context, voter_profile=ruser, propID=market.id, vote_profile="N")
    wait_for_market_state(market.id, 'STATE_REJECTED')
    
