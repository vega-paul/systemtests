import json
import logging

import pytest
from modules.acctsMod import accountsMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from tests import conftest
from modules.govMod import governMod
from modules.utils import utils
import settings


@pytest.fixture(autouse=True)
def setup(context):
    governMod.param_change(
        context,
        keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
        valChange="0.3",
    )
    marketsTrading.traders(context, count=5, deposit=True, new_trader_set=True)
    governMod.market(context, create_new=True, prefix="market_test_liquidity_provision")
    settings.context = context
    yield
    governMod.param_change(
        context,
        keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
        valChange="0.3",
    )
    cancel_lps(context)

def cancel_lps(context):
    if "market_test_liquidity_provision" in context:
        logging.info("cancelling existing liquidity provisions and its open orders")
        lp = LiquidityProvider(market_id=context["market_test_liquidity_provision"])
        lp.cancel_market_lps()

def add_mprec(amount, market=None, ovr=None):
    market = settings.context["market_test_liquidity_provision"] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=amount, market_precision=ovr)


def add_pprec(size, market=None):
    market = settings.context["market_test_liquidity_provision"] if market is None else market
    return marketsTrading.apply_position_precision(market=market, size=size)


def depth_prec(depth, market):
    result = []
    for entry in depth:
        if "price" in entry:
            entry["price"] = str(add_mprec(entry["price"], market))
        if "volume" in entry:
            entry["volume"] = str(add_pprec(entry["volume"]))
        result.append(entry)
    return result


@pytest.mark.liquidity
@pytest.mark.full
def test_RepriceLPOrders(
    context,
):
    """
    0013-ACCT-023: A bond account holds collateral to maintain collateral for Liquidity Providers.
    0013-ACCT-018: Each party that has placed a Liquidity Provision order will have one bond account per market they have provided liquidity to
    """
    # Setup trader
    ruser = marketsTrading.traders(
        context, deposit=True, update_balance=True, trader_type="unique", new_trader_set=True
    )[0]
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]
    traders = context["traders"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Retrieve and check that NO Bond account exists for the party
    trader_bond_accounts = accountsMod.get_api_accounts(party_id=pub_key, type="Bond", asset=context["AssetID"])[
        "accounts"
    ]
    assert (
        len(trader_bond_accounts) == 0
    ), f"Expected 0 account for party, received {len(trader_bond_accounts)} accounts"

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 0)

    buy_shape, sell_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]], [
        [13, "bestOfferPrice", 5],
        [13, "midPrice", 5],
    ]
    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=200000,
        fee=0.2,
        ref=utils.stringRand(10),
    ).new_provision()
    liq_prov.wait_for_lp_status()

    marketsTrading.CheckMarketData(marketId=market, state="Continuous", wait=3)
    ordersMod.WaitForOrdersCountByParty(pub_key, 2)

    # Retrieve and check that one Bond account is created for the party / asset / market combination
    trader_bond_accounts = accountsMod.get_api_accounts(party_id=pub_key, type="Bond", asset=context["AssetID"])[
        "accounts"
    ]
    assert (
        len(trader_bond_accounts) == 1
    ), f"Expected 1 account for party, received {len(trader_bond_accounts)} accounts"
    assert trader_bond_accounts[0]["owner"] == pub_key
    assert trader_bond_accounts[0]["marketId"] == market
    assert trader_bond_accounts[0]["type"] == "ACCOUNT_TYPE_BOND"

    # Retrieve the Bond account balance and assert the value
    bond_balance_after_lp_orders = int(accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) or 0)
    assert bond_balance_after_lp_orders > 0, f"Expected Bond account balance > 0 , found {bond_balance_after_lp_orders}"

#
#
# @pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2462")
# @pytest.mark.liquidity
# @pytest.mark.full
# >>>>>>> develop
# def test_CheckLPOrdersEffectOnOrderbook(
#     context,
# ):
#     """
#     0034-PROB-001: Order from liquidity provision and from normal order submission
#     are correctly cumulated in order book's total size
#     """
#     market = context["market_test_liquidity_provision"]
#
#     order_profile_dict = [
#         {
#             "market": market,
#             "size": 2,
#             "price": 1000,
#             "side": "Buy",
#             "trader": context["traders"][0],
#             "tforce": "GTC",
#         },
#         {
#             "market": market,
#             "size": 3,
#             "price": 795,
#             "side": "Buy",
#             "trader": context["traders"][0],
#             "tforce": "GTC",
#         },
#         {
#             "market": market,
#             "size": 4,
#             "price": 1300,
#             "side": "Sell",
#             "trader": context["traders"][1],
#             "tforce": "GTC",
#         },
#         {
#             "market": market,
#             "size": 2,
#             "price": 1100,
#             "side": "Sell",
#             "trader": context["traders"][1],
#             "tforce": "GTC",
#         },
#     ]
#     utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
#
#     ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1000", market)), "SIDE_BUY")
#
#     buy_depth = depth_prec(
#         [
#             {"numberOfOrders": "1", "price": "1000", "volume": "2"},
#             {"numberOfOrders": "1", "price": "900", "volume": "5"},
#             {"numberOfOrders": "1", "price": "795", "volume": "3"},
#             {"numberOfOrders": "1", "price": "100", "volume": "1"},
#             {"numberOfOrders": "1", "price": "1", "volume": "390500"},
#         ],
#         market,
#     )
#     sell_depth = depth_prec(
#         [
#             {"numberOfOrders": "1", "price": "1100", "volume": "2"},
#             {"numberOfOrders": "1", "price": "1200", "volume": "5"},
#             {"numberOfOrders": "1", "price": "1300", "volume": "4"},
#             {"numberOfOrders": "1", "price": "10000", "volume": "0.00001"},
#             {"numberOfOrders": "1", "price": "100000", "volume": "1"},
#         ],
#         market,
#     )
#
#     marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)


@pytest.mark.liquidity
@pytest.mark.full
def test_max_fee_factor(
    context,
):
    """
    Change of market.liquidity.maximumLiquidityFeeFactorLevel will change the maximum liquidity fee factor.
    Any new submission or amendments must respect the new maximum (those that don't get rejected). (0044-LIME-006)
    """
    # trader
    ruser = context["traders"][0]

    # market
    market = context["market_test_liquidity_provision"]
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=100_000,
        fee="0.1",
        ref=utils.stringRand(10),
    )
    # new liquidity provision and confirm active
    liq_prov.new_provision()

    oref1, oid1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        price=1000,
        side="Sell",
        trader=ruser,
        tforce="GTC"
    )

    governMod.param_change(context, keyChange="market.liquidity.maximumLiquidityFeeFactorLevel", valChange="0.3")

    liq_prov.amend_provision(fee=0.6, error_msg="invalid liquidity provision fee")

    liq_prov.amend_provision(fee=0.3, error_msg="commitment submission not allowed")

    liq_prov.amend_provision(fee=0.2, commit_amount=100_000)

    # fill the old order and check the liquidity fee uses the amended max

    oref2, oid2 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=1,
        price=1000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_status="Filled",
    )

    trade = json.loads(marketsTrading.wait_for_trade(oid1, oid2, return_trade=True))["trade"]
    assert int(trade["buyerFee"]["liquidityFee"]) == 200000000000000000000

    # check this max impacts new submissions and they are rejected if exceeding

    liq_prov = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=100_000,
        fee="0.4",
        ref=utils.stringRand(10),
    )
    # new liquidity provision and confirm active
    liq_prov.new_provision(error_msg="invalid liquidity provision fee")




# @pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2462")
# @pytest.mark.liquidity
# @pytest.mark.full
# def test_max_shape_size_cutoff(
#     context,
# ):
#     """
#     Changing the Maximum shape size should disallow submission of LP orders with
#     shapes larger than cutoff, whilst leaving existing ones unaffected (0044-LIME-005)
#     """
#     # Setup trader
#     (ruser, ruser2) = marketsTrading.traders(
#         context,
#         count=2,
#         deposit=True,
#         update_balance=True,
#         new_trader_set=True,
#         trader_type="unique",
#     )
#     pub_key = context["pubkeys"][ruser]
#     pub_key2 = context["pubkeys"][ruser2]
#
#     market = context["market_test_liquidity_provision"]
#
#     orders = ordersMod.orders_by_party(pub_key)["orders"]
#     assert len(orders) == 0
#
#     # Check that market only has one order before submitting LP
#     ordersMod.WaitForOrdersCount(market, 8)
#
#     buy_shape = [
#         [1, "bestBidPrice", 1],
#         [1, "midPrice", 1],
#         [1, "midPrice", 2],
#         [1, "midPrice", 3],
#         [1, "midPrice", 4],
#     ]
#     sell_shape = [
#         [1, "bestOfferPrice", 5],
#         [1, "midPrice", 1],
#         [1, "midPrice", 2],
#         [1, "midPrice", 3],
#         [1, "midPrice", 4],
#         [1, "midPrice", 5],
#         [1, "midPrice", 6],
# >>>>>>> develop
#     ]
#     orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict_2)
#     marketsTrading.wait_for_trade(marketId=market, ord1=orders[0][1])
#
#     # old orders gets filled with new liquidity fee factor of 0.2*1000 scaled
#     marketsTrading.get_trade_for_orders(orders=orders)[0]["sellerFee"]["liquidityFee"] == 0
#     marketsTrading.get_trade_for_orders(orders=orders)[0]["buyerFee"]["liquidityFee"] == "200000000000000000000"
#
#     # submit new set of orders and check the liquidity fee
#     ordersMod.submit_limit_orders_to_pool(order_profile_dict_1)
#     orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict_2)
#
#     # new set of orders got filled with new liquidity fee factor of 0.2 *1000 scaled
#     marketsTrading.get_trade_for_orders(orders=orders)[0]["sellerFee"]["liquidityFee"] == 0
#     marketsTrading.get_trade_for_orders(orders=orders)[0]["buyerFee"]["liquidityFee"] == "200000000000000000000"
#
# <<<<<<< HEAD
#     # lp provision status is active
#     liq_prov.wait_for_lp_status("STATUS_ACTIVE")
# =======
#     assert len(lp_ob_orders) == 12
#
#     assert lp_ob_orders[0].get("price") == str(add_mprec("899")) and lp_ob_orders[0].get("side") == "SIDE_BUY"
#     assert lp_ob_orders[1].get("price") == str(add_mprec("1049")) and lp_ob_orders[1].get("side") == "SIDE_BUY"
#     assert lp_ob_orders[2].get("price") == str(add_mprec("1048")) and lp_ob_orders[2].get("side") == "SIDE_BUY"
#     assert lp_ob_orders[3].get("price") == str(add_mprec("1047")) and lp_ob_orders[3].get("side") == "SIDE_BUY"
#
#     marketsTrading.CheckMarketData(marketId=market, state="Continuous")
#
#     lp_pre = LiquidityProvider(market_id=market, sla_provider=ruser).get_lps_by_market_trader()
#     lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)
#
#     assert len(lp_pre_dict.get("sells", {})) == 7
#     assert len(lp_pre_dict.get("buys", {})) == 5
#
#     #########################################################
#     #    Lower the limit, check old orders still there      #
#     #########################################################
#
#     governMod.param_change(context, keyChange="market.liquidityProvision.shapes.maxSize", valChange="4")
#
#     lp_pre = LiquidityProvider(market_id=market, sla_provider=ruser).get_lps_by_market_trader()
#     lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)
#
#     assert len(lp_pre_dict.get("sells", {})) == 7
#     assert len(lp_pre_dict.get("buys", {})) == 5
#
#     #########################################################
#     #    Check new order of same shape is rejected          #
#     #########################################################
#
#     result = liq_prov.ProvideLiquidity(
#         context,
#         marketId=market,
#         trader=ruser2,
#         commitment=200000,
#         fee="0.2",
#         buyshape=buy_shape,
#         sellshape=sell_shape,
#         ref=utils.stringRand(10),
#     )
#
#     assert result.get("txHash") != ""
#
#     ordersMod.CheckLPOrderbookOrdersOnStream(market, trader=pub_key2, only_first=False, expected_events=0)
#
#     lp_pre = LiquidityProvider(market_id=market, sla_provider=ruser2).get_lps_by_market_trader(live=False)
#     assert len(lp_pre["liquidityProvisions"]["edges"]) == 1
#     assert lp_pre["liquidityProvisions"]["edges"][0]["node"]["status"] == "STATUS_REJECTED"
#
#     #########################################################
#     #       Check new order on the limit is fine            #
#     #########################################################
#
#     result = liq_prov.ProvideLiquidity(
#         context,
#         marketId=market,
#         trader=ruser2,
#         commitment=200000,
#         fee="0.2",
#         buyshape=buy_shape[:2],
#         sellshape=sell_shape[:2],
#         ref=utils.stringRand(10),
#     )
#
#     assert result.get("txHash") != ""
#
#     lp_ob_orders = ordersMod.CheckLPOrderbookOrdersOnStream(
#         market, trader=pub_key2, only_first=False, expected_events=4
#     )
#     assert len(lp_ob_orders) == 4
#
#     lp_pre = LiquidityProvider(market_id=market, sla_provider=ruser2).get_lps_by_market_trader()
#     lp_pre_dict = marketsTrading.GetLPResponseData(lp_pre)
#
#     assert len(lp_pre_dict.get("sells", {})) == 2
#     assert len(lp_pre_dict.get("buys", {})) == 2



@pytest.mark.liquidity
@pytest.mark.full
def test_bond_penalty_parameter(
    context,
):
    """
    Changing the market.liquidity.bondPenaltyParameter changes the amount by which a
    liquidity provider is slashed if they are unable to cover margin (0044-LIME-003)
    """
    # Setup trader
    (ruser, ruser2, ruser3) = marketsTrading.traders(
        context,
        count=3,
        deposit=True,
        deposit_amount=10000,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    pub_key = context["pubkeys"][ruser]

    market = context["market_test_liquidity_provision"]

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    buy_shape = [
        [1, "bestBidPrice", 10],
        [1, "bestBidPrice", 15],
    ]
    sell_shape = [
        [1, "bestOfferPrice", 10],
        [1, "bestOfferPrice", 15],
    ]

    ############################################################################
    #                      First with default penalty                          #
    ############################################################################
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )
    ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=context["pubkeys"][ruser], only_first=False, expected_events=4
    )

    liq_prov.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser2,
        commitment=8000,
        fee="0.1",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )
    ordersMod.CheckLPOrderbookOrdersOnStream(
        market, trader=context["pubkeys"][ruser2], only_first=False, expected_events=4
    )

    # Here ruser's margin req == 603546359105840765410
    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=100,
        price=950,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True,
        confirm_datanode=True,
        confirm_status=True,
    )
    # Now ruser's margin req == 6767390495844235709410, an increase of 6163844136738394944000
    # However they only had 1396453640894159234590 in their GENERAL account, meaning
    # a shortfall of 4767390495844235709410 needs to come from their BOND account.

    # At a penalty param of 0.1 this means a slashing amount of 476739049584423570941

    # The BOND account started at 8000000000000000000000 so is slashed down to 7523260950415576429059
    # because of the 0.1 slashing, and we end with a balance of 9523260950415576429059
    pre_change_lp1_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser])["accounts"]

    governMod.param_change(context, keyChange="market.liquidity.bondPenaltyParameter", valChange="0.9")
    # Here ruser2's margin req == 603546359105840765410
    _, order_id = ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=100,
        price=950,
        side="Buy",
        trader=ruser2,
        tforce="GTC",
        confirm_order=True,
        confirm_datanode=True,
        confirm_status=True,
    )
    # Now ruser2's margin req == 6696191932220770509412, an increase of 6092645573114929744002
    # However they only had 1396453640894159234590 in their GENERAL account, meaning
    # a shortfall of 4696191932220770509412 needs to come from their BOND account.

    # At a penalty param of 0.9 this means a slashing amount of 4226572738998693458470

    # The BOND account started at 8000000000000000000000 so is slashed down to 3773427261001306541530
    # because of the 0.9 slashing (which is less than 4696191932220770509412)
    # Consequently this is all moved to MARGIN, and we end with a balance of 5773427261001306541530
    post_change_lp2_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser2])["accounts"]

    assert sum(int(b["balance"]) for b in pre_change_lp1_bal) == 9572503161562683057660
    assert sum(int(b["balance"]) for b in post_change_lp2_bal) == 6157862336587874088997



