import pytest
from google.protobuf.json_format import MessageToDict

from modules.acctsMod import accountsMod
from modules.acctsMod.accountsMod import wait_for_balances_greater, wait_for_balance_not
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from vega.commands.v1 import commands_pb2 as cmd
from modules.apiMod.apiMod import API


api = API()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    marketsTrading.traders(context, count=5, deposit=True, new_trader_set=True)
    governMod.market(context, create_new=True)


@pytest.fixture(scope='module')
def traders(context):
    return marketsTrading.traders(context, count=5)


@pytest.mark.skip(reason="this behavior is currently failing in ST. It will be covered in integration tests.")
@pytest.mark.full
@pytest.mark.order_amend
def test_margin_is_adjusted_per_size_or_price_amendment(context, proposer):
    """
    AMND-021
    Amending an order in a way that increases the volume sufficiently leads to margin account balance increasing
    AMND-022
    Amending an order in a way that decreases the volume sufficiently leads to margin account balance decreasing
    AMND-023
    Amending an order by placing it at a sufficiently lower price will lead to margin account balance decreasing
    AMND-024
    Amending an order by placing it at sufficiently higher price will lead to margin account balance increasing
    """
    asset = context["AssetID"]

    liq_prov_dict = dict()
    liq_prov_dict["commitment"] = astsMod.scale_to_asset_decimal_places(asset, 3905000)
    liq_prov_dict["fee"] = "0.3"
    liq_prov_dict["bshape"] = [
        [2, "bestBidPrice", 4],
    ]
    liq_prov_dict["shape"] = [
        [13, "bestOfferPrice", 5],
    ]

    market = governMod.Market(context, proposer=proposer, liqProv=liq_prov_dict)
    market.propose(proposer)
    # cleanup all orders on the book
    ordersMod.reset_market(context, market.id, state_reqd='TRADING_MODE_OPENING_AUCTION')

    traders = marketsTrading.traders(context, count=6, new_trader_set=True)
    price_up_trd, price_down_trd, size_up_trd, size_down_trd, tr1, tr2 = traders

    order_profile_dict = [
        {"market": market.id, 'size': 5, 'price': 1001, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'size': 5, 'price': 951, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC'},
        {"market": market.id, 'size': 5, 'price': 950, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'size': 5, 'price': 1101, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC'},
        {"market": market.id, 'size': 1, 'price': 100, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'size': 1, 'price': 100_000, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC'}]
    order_list = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    marketsTrading.wait_for_market_state(market.id, 'STATE_ACTIVE')

    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=market.id,
                                                       size=5,
                                                       price=900,  # this will be amended UP
                                                       side="Buy",
                                                       trader=price_up_trd,
                                                       tforce="GTC",
                                                       )
    ord_ref_2, ord_id_2 = ordersMod.limit_order_submit(context,
                                                       market=market.id,
                                                       size=5,
                                                       price=1200,  # this will be amended DOWN
                                                       side="Sell",
                                                       trader=price_down_trd,
                                                       tforce="GTC")
    ord_ref_3, ord_id_3 = ordersMod.limit_order_submit(context,
                                                       market=market.id,
                                                       size=5,
                                                       price=900,  # this will be amended UP
                                                       side="Buy",
                                                       trader=size_down_trd,
                                                       tforce="GTC",
                                                       )
    ord_ref_4, ord_id_4 = ordersMod.limit_order_submit(context,
                                                       market=market.id,
                                                       size=5,
                                                       price=1200,  # this will be amended DOWN
                                                       side="Sell",
                                                       trader=size_up_trd,
                                                       tforce="GTC")

    # make sure margin accounts are created and balance is not null
    wait_for_balances_greater(traders[:-2],
                              [0, 0, 0, 0],
                              type="ACCOUNT_TYPE_MARGIN",
                              asset=asset,
                              market=market.id)
    # make a record of trader balances before the amendment
    price_up_trd_bal, price_down_trd_bal, size_up_trd_bal, size_down_trd_bal = accountsMod.get_balances(traders[:-2],
                                                                                                        "ACCOUNT_TYPE_MARGIN",
                                                                                                        asset,
                                                                                                        market.id)

    ordersMod.amend_order(context, market=market.id, trader=price_up_trd, orderId=ord_id_1, price=910)  # price up
    ordersMod.amend_order(context, market=market.id, trader=price_down_trd, orderId=ord_id_2, price=1100)  # price down
    ordersMod.amend_order(context, market=market.id, trader=size_down_trd, orderId=ord_id_3, sizeDelta=-2)  # size up
    ordersMod.amend_order(context, market=market.id, trader=size_up_trd, orderId=ord_id_4, sizeDelta=10)  # size down

    for balance, trader in zip([price_up_trd_bal, price_down_trd_bal, size_up_trd_bal, size_down_trd_bal], traders[:-2]):
        new_bal = wait_for_balance_not(balance,
                             trader,
                             "ACCOUNT_TYPE_MARGIN",
                             market.id,
                             wait=10)
        logging.info(f'\nOLD BALANCE:{balance}\nNEW BALANCE:{new_bal}')
        wait_for_balance_not(new_bal,
                             trader,
                             "ACCOUNT_TYPE_MARGIN",
                             market.id,
                             wait=10)

    # make a second record of trader balances after the amendment
    price_up_trd_amd_bal, price_down_trd_amd_bal, size_up_trd_amd_bal, size_down_trd_amd_bal = accountsMod.get_balances(
        traders[:-2], "ACCOUNT_TYPE_MARGIN", asset, market.id)

    # check orders have been amended correctly
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=market.id,
                                                  trader=price_up_trd,
                                                  size=5,
                                                  price=910,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  amendVer="2")
            is not None
    )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=market.id,
                                                  trader=price_down_trd,
                                                  size=5,
                                                  price=1100,
                                                  status="Active",
                                                  ordRef=ord_ref_2,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  amendVer="2")
            is not None
    )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=market.id,
                                                  trader=size_down_trd,
                                                  size=3,
                                                  price=900,
                                                  status="Active",
                                                  ordRef=ord_ref_3,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  amendVer="2")
            is not None
    )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=market.id,
                                                  trader=size_up_trd,
                                                  size=15,
                                                  price=1200,
                                                  status="Active",
                                                  ordRef=ord_ref_4,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  amendVer="2")
            is not None
    )
    # compare margin account balances and evaluate the differences
    assert price_up_trd_bal < price_up_trd_amd_bal
    assert price_down_trd_bal > price_down_trd_amd_bal
    assert size_up_trd_bal < size_up_trd_amd_bal
    assert size_down_trd_bal > size_down_trd_amd_bal


@pytest.mark.full
@pytest.mark.order_amend
def test_amend_fractional_order(
        context,
        traders,
):
    """
    0004-AMND-025
    It is possible to amend a fractional size order
    """
    trader = context["traders"][0]
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=5.1,
                                                       price=1100.123,
                                                       side="Buy",
                                                       trader=trader,
                                                       tforce="GTC",
                                                       )
    ord_id1 = ordersMod.find_and_verify_order_event(context,
                                                    market=context["MarketID"],
                                                    trader=trader,
                                                    size=5.1,
                                                    price=1100.123,
                                                    status="Active",
                                                    ordRef=ord_ref_1,
                                                    tforce="GTC",
                                                    ordtype="Limit",
                                                    )
    # increase the price and size of the fractional order. use fractional values
    ordersMod.amend_order(context,
                          market=context["MarketID"],
                          trader=trader,
                          orderId=ord_id1,
                          price=1105.456,
                          sizeDelta=5.234
                          )
    # make sure the changes are reflected in event bus and api
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=trader,
                                                  size=10.334,
                                                  remaining=10.334,
                                                  price=1105.456,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  amendVer="2")
            is not None
    )
    order = ordersMod.Get_Order_ById(ord_id1, ver=2)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id1,
                           marketId=context["MarketID"],
                           partyId=traders[0],
                           size="10.334",
                           price="1105.456",
                           remaining="10.334",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )
    # decrease the price and size of the fractional order. use fractional values
    ordersMod.amend_order(context,
                          market=context["MarketID"],
                          trader=trader,
                          orderId=ord_id1,
                          price=1099.217,
                          sizeDelta=-4.534
                          )
    # make sure the changes are reflected in event bus and api
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=trader,
                                                  size=5.8,
                                                  remaining=5.8,
                                                  price=1099.217,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  amendVer="3")
            is not None)


@pytest.mark.full
@pytest.mark.order_amend
def test_amend_partially_filled_order(
        context,
        traders,
):
    """
    0004-AMND-026
    It is possible to amend a partially filled limit order
    """
    # place a couple of matching orders with different size to partially fill one of them
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=5,
                                                       price=1100,
                                                       side="Buy",
                                                       trader=context["traders"][0],
                                                       tforce="GTC",
                                                       )
    ord_ref_2, ord_id_2 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=1,
                                                       price=1100,
                                                       side="Sell",
                                                       trader=context["traders"][1],
                                                       tforce="GTC",
                                                       )
    WaitOrderFilled(ord_ref_2)
    # check statuses of both orders
    ord_id1 = ordersMod.find_and_verify_order_event(context,
                                                    market=context["MarketID"],
                                                    trader=context["traders"][0],
                                                    size=5,
                                                    price=1100,
                                                    status="Active",
                                                    ordRef=ord_ref_1,
                                                    tforce="GTC",
                                                    ordtype="Limit",
                                                    )

    ord_id2 = ordersMod.find_and_verify_order_event(context,
                                                    market=context["MarketID"],
                                                    trader=context["traders"][0],
                                                    size=1,
                                                    price=1100,
                                                    status="Filled",
                                                    ordRef=ord_ref_2,
                                                    tforce="GTC",
                                                    ordtype="Limit")
    # change the price of the partially filled order
    ordersMod.amend_order(context,
                          market=context["MarketID"],
                          trader=context["traders"][0],
                          orderId=ord_id1,
                          price=1105)
    # make sure the changes are reflected in event bus and api
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=5,
                                                  remaining=4,
                                                  price=1105,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  amendVer="2")
            is not None
    )
    order = ordersMod.Get_Order_ById(ord_id1, ver=2)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id1,
                           marketId=context["MarketID"],
                           partyId=traders[0],
                           size="5",
                           price="1105",
                           remaining="4",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.full
@pytest.mark.order_amend
def test_non_amendable_fields(context, trader):
    """
    0004-AMND-028
    Attempts to amend order fields not in scope are rejected
    """
    trader1 = trader
    market = context["MarketID"]

    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=market,
                                                       size=5.1,
                                                       price=1100.123,
                                                       side="Buy",
                                                       trader=trader1,
                                                       tforce="GTC",
                                                       )
    amendment = cmd.OrderAmendment(market_id=market, order_id=ord_id_1)

    for non_amendable_order_field in [
        'remaining',
        'party',
        'createdAt',
        'status',
        'reference',
        'tradesConnection',
        'type',
        'rejectionReason',
        'version',
        'updatedAt',
        'peggedOrder',
        'liquidityProvision'
    ]:
        # check field is not in the amendable fields in the existing GRPC interface
        with pytest.raises(AttributeError):
            getattr(amendment, non_amendable_order_field)
        # check that wallet returns an error for each non amendable field
        req = {'orderAmendment': MessageToDict(amendment, including_default_value_fields=True)}
        req["orderAmendment"][non_amendable_order_field] = "some_value"
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        assert f"unknown field \\\"{non_amendable_order_field}\\\"" in wallet_response
