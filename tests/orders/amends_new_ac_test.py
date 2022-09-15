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
