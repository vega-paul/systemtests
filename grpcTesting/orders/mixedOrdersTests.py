import time
import pytest
from grpcTesting import conftest
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'

traders = ['m_tt1', 'm_tt2', 'm_tt3', 'm_tt4',
           'm_tt5', 'm_tt6', 'm_tt7', 'm_tt8'
           ]


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope="module", autouse=True)
def setup_WalletsTests1(grpc_stub_trd,
                        wallet_create_auth,
                        GetPartyAccountBal,
                        AssertMarkPrice,
                        CheckMarketDepth,
                        AssertLastTrade,
                        FindAssetId,
                        DepositAsset):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        if trader in conftest.walletsPubKeys:
            bal = GetPartyAccountBal(trader, 'General', pytest.VUSD_ID)
            if not bal:
                continue
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        conftest.orders[trader] = []
        print(trader, " - ", pubKey)
    yield
    time.sleep(10)
    AssertMarkPrice(MarketID, '11')
    buyDepth = [{'price': '17', 'numberOfOrders': '1',
                 'volume': '6'}]
    sellDepth = []
    CheckMarketDepth(marketId=MarketID,
                     buydepth=buyDepth,
                     selldepth=sellDepth)
    AssertLastTrade(marketId=MarketID,
                    price='11',
                    buyer=traders[1],
                    seller=traders[6],
                    size='3')


@pytest.mark.parametrize(
    'order_param',
    ([20, 50, 'Buy', traders[0], 'GTC'], [3, 11, 'Buy', traders[1], 'GTC']),
    indirect=True
)
def test_GTCOrders(Limit_Order_Submit,
                   order_param):
    """
    Submit only GTC orders
    """
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])


@pytest.mark.parametrize(
    'order_param',
    ([15, 25, 'Buy', traders[2], 'GTT'], [5, 15, 'Buy', traders[3], 'GTT']),
    indirect=True
)
def test_GTTOrder(Limit_Order_Submit,
                  order_param):
    """
    Submit only GTT orders
    """
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4],
                       expireInSecs=120)


@pytest.mark.parametrize(
    'order_param',
    ([20, 'Sell', traders[4], 'FOK'], [15, 'Sell', traders[5], 'FOK']),
    indirect=True
)
def test_FOKOrder(Market_Order_Submit,
                  order_param):
    """
    Submit only FOK orders
    """
    Market_Order_Submit(market=MarketID,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3])


@pytest.mark.parametrize(
    'order_param',
    ([20, 'Sell', traders[6], 'IOC'], [15, 'Sell', traders[7], 'IOC']),
    indirect=True
)
def test_IOCOrder(Market_Order_Submit,
                  order_param):
    """
    Submit only IOC orders
    """
    Market_Order_Submit(market=MarketID,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3])


@pytest.mark.parametrize(
    'order_param',
    ([20, 'Buy', traders[6], 'FOK'], [15, 'Buy', traders[7], 'IOC'],
     [10, 'Buy', traders[3], 'FOK'], [12, 'Sell', traders[5], 'IOC']),
    indirect=True
)
def test_MixMarket(Market_Order_Submit,
                   order_param):
    """
    Submit FOK and IOC orders
    """
    Market_Order_Submit(market=MarketID,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3])


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'], [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_MixLimit(Limit_Order_Submit,
                  order_param):
    """
    Submit FOK, IOC, GTC orders
    """
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])


@pytest.mark.parametrize(
    'order_param',
    ([10, 35, 'Sell', traders[2], 'GTC'], [15, 30, 'Sell', traders[4], 'GTC'],
     [10, 40, 'Sell', traders[5], 'GTC']),
    indirect=True
)
def test_MixCancellations(Limit_Order_Submit,
                          CheckOrderOnStream,
                          Cancel_Order,
                          Get_Order_ById,
                          Verify_Order,
                          order_param):
    """
    Submit multiple GTC orders and Cancels them.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=order_param[0],
                                   price=order_param[1],
                                   side=order_param[2],
                                   trader=order_param[3],
                                   tforce=order_param[4])
    ordId = CheckOrderOnStream(market=MarketID,
                               trader=order_param[3],
                               size=order_param[0],
                               price=order_param[1],
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce=order_param[4],
                               ordtype='Limit')
    time.sleep(2)
    Cancel_Order(market=MarketID, trader=order_param[3], orderId=ordId)
    CheckOrderOnStream(market=MarketID,
                       trader=order_param[3],
                       size=order_param[0],
                       price=order_param[1],
                       status='Cancelled',
                       ordRef=ord_ref_1,
                       tforce=order_param[4],
                       ordtype='Limit')
    # time.sleep(3)
    # response = Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusStrD['Cancelled']


@pytest.mark.parametrize(
    'order_param',
    ([10, 5, 'Buy', traders[5], 'GTC'], [15, 10, 'Buy', traders[6], 'GTC'],
     [10, 4, 'Buy', traders[7], 'GTC']),
    indirect=True
)
def test_MixAmends(Limit_Order_Submit,
                   CheckOrderOnStream,
                   Amend_Order,
                   Get_Order_ById,
                   Verify_Order,
                   order_param):
    """
    Submit multiple GTC orders and Amends them.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=order_param[0],
                                   price=order_param[1],
                                   side=order_param[2],
                                   trader=order_param[3],
                                   tforce=order_param[4])
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader=order_param[3],
                                size=order_param[0],
                                price=order_param[1],
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce=order_param[4],
                                ordtype='Limit')
    Amend_Order(market=MarketID,
                trader=order_param[3],
                orderId=ord_id,
                sizeDelta=-1,
                )
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=order_param[3],
                 size=str(order_param[0] - 1),
                 price=str(order_param[1]),
                 remaining=str(order_param[0] - 1),
                 tif=order_param[4],
                 status='Active',
                 side=order_param[2],
                 kind='Limit')
