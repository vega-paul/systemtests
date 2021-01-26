import pytest
from CoreTesting import conftest
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor
import asyncio
import time
import random


vt_req = trd.VegaTimeResponse()
_executor = ThreadPoolExecutor(200)

traders = ['djordje', 'tamlyn1', 'tamlyn2', 'tamlyn3', 'tamlyn4',
           'tamlyn5', 'tamlyn6', 'tamlyn7', 'tamlyn8', 'tamlyn9'
           ]

conftest.ENV = 'stagnet'
conftest.good_pass = conftest.ENVS[conftest.ENV]['walletpass']


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MarketID_Enacted': None
            }


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=120)


def proposal_votes_sub(pId, grpc_stub_trd_data):
    votes_sub_req = trd.ObserveProposalVotesRequest(
        proposalID=pId)
    return grpc_stub_trd_data.ObserveProposalVotes(
        votes_sub_req, timeout=20)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(grpc_stub_trd,
                                      wallet_create_auth,
                                      NewAsset, NewMarket, GetNetworkParams,
                                      DepositAsset, GetERC20AssetId):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        # DepositAsset(partyId=trader,
        #              pubKey=pubKey,
        #              assetId='VOTE',
        #              amount=100)
        print(trader, "- ", pubKey)
    pytest.AssetID_Enacted = GetERC20AssetId('tBTC')
    resp = GetNetworkParams()
    print(resp)

    # await NewAsset(traders[0], traders[1])
    # for trader in traders:
    #     pubKey = wallet_create_auth(trader, conftest.good_pass)
    #     DepositAsset(partyId=trader,
    #                  pubKey=pubKey,
    #                  assetId=pytest.AssetID_Enacted,
    #                  amount=10000000)

    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[0], closeTimeOffset=601,
        enactTimeOffset=1201, state='Passed',
        assetId=pytest.AssetID_Enacted, ebustmout=615)


@pytest.mark.skip
def test_NewMarketProposal(
        wallet_create_auth, GetRandomBuiltInAssetId,
        DepositAsset, prepare_submit_new_market_proposal,
        rest_sign_submit_tnx, subscribe_proposals,
        prepare_submit_vote, GetERC20AssetId,
        get_proposal_by_ref):
    """
    Submits, votes and enacts new market proposal via Rest/GraphQL
    """
    assetId = GetERC20AssetId('tBTC')
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth('djordje', '123')
    conftest.walletsPubKeys[ref] = pubKey
    prepare_submit_new_market_proposal(ref, pubKey, assetId)
    time.sleep(3)
    r = get_proposal_by_ref(ref)
    assert r.json()['data']['proposal']['state'] == 'Open'
    pid = r.json()['data']['proposal']['id']
    prepare_submit_vote(ref, "YES", pubKey, pid)
    subscribe_proposals()
    time.sleep(2)
    r = get_proposal_by_ref(ref)
    assert r.json()['data']['proposal']['state'] == 'Enacted'


@pytest.mark.skip
def test_LimitGTCAboveMark(CheckOrderOnStream, Limit_Order_Submit,
                           GetMarkPrice,
                           ):
    mprice = GetMarkPrice(pytest.MarketID_Enacted)
    print(mprice)
    newPrice = int(mprice) + int('1'.ljust(len(mprice), '0'))
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=5,
                              price=newPrice,
                              side='Buy',
                              trader=traders[0],
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=newPrice,
                              status='Active',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit')


'''
Trader submits Limit GTC order below the mark Price.
Order is received on the stream.
'''


@pytest.mark.skip
def test_LimitGTCBelowMark(CheckOrderOnStream, Limit_Order_Submit,
                           GetMarkPrice,
                           ):
    mprice = GetMarkPrice(pytest.MarketID_Enacted)
    print(mprice)
    newPrice = int(mprice) - int('1'.ljust(len(mprice), '0'))
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=5,
                              price=newPrice,
                              side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=newPrice,
                              status='Active',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit')


'''
User submits IOC and FOK Market order.
'''


@pytest.mark.skip
@pytest.mark.parametrize(
    'order_param',
    ([2, 'Buy', traders[4], 'FOK'], [1, 'Sell', traders[3], 'FOK']),
    indirect=True
)
def test_MarketOrderSubmissions(Market_Order_Submit,
                                order_param):
    Market_Order_Submit(market=pytest.MarketID_Enacted,
                        size=order_param[0],
                        side=order_param[1],
                        trader=order_param[2],
                        tforce=order_param[3])


'''
Trader submits Buy GTC order.
The order's price is being amended below markPrice.
Result: Order has a new Price
'''


@pytest.mark.skip
def test_PriceOrderAmendment(CheckOrderOnStream, Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order,
                             GetMarkPrice):
    mprice = GetMarkPrice(pytest.MarketID_Enacted)
    print(mprice)
    newPrice = int(mprice) - int('1'.ljust(len(mprice), '0'))
    amendPrice = int(mprice) - int('2'.ljust(len(mprice), '0'))
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=1,
                              price=newPrice,
                              side='Buy',
                              trader=traders[0],
                              tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[0],
                                size=1,
                                price=newPrice,
                                status='Active',
                                ordRef=oref,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=amendPrice
                )
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=1,
                              price=amendPrice,
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='1',
                 price=str(amendPrice),
                 tif='GTC',
                 side='Buy',
                 kind='Limit')


'''
Trader submits Buy GTT order below Mark.
The order is then Cancelled.
Result: Order has a status of Cancelled
'''


@pytest.mark.skip
def test_OrderCancellation(CheckOrderOnStream, Limit_Order_Submit,
                           Cancel_Order,
                           GetMarkPrice):
    mprice = GetMarkPrice(pytest.MarketID_Enacted)
    print(mprice)
    newPrice = int(mprice) - int('1'.ljust(len(mprice), '0'))
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=1,
                              price=newPrice,
                              side='Buy',
                              trader=traders[4],
                              tforce='GTT',
                              expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[4],
                               size=1,
                               price=newPrice,
                               status='Active',
                               ordRef=oref,
                               tforce='GTT',
                               ordtype='Limit')
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[4], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[4],
                              size=1,
                              price=newPrice,
                              status='Cancelled',
                              ordRef=oref,
                              tforce='GTT',
                              ordtype='Limit')


@pytest.mark.open
@pytest.mark.asyncio
async def test_OpenAuction_Orders(
        Limit_Order_Submit, Pegged_Order_Submit
):
    """
    Orders during the Opening Auctions that have
    uncrossed generate the trades
    """
    start = time.time()
    while time.time() - start < 360:
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(1, 6),
                           price=random.randint(4000, 13000),
                           side='Buy',
                           trader=traders[0],
                           tforce='GFA')
        Limit_Order_Submit(
            market=pytest.MarketID_Enacted,
            size=random.randint(1, 6), side='Sell',
            price=random.randint(1000, 15000),
            trader=traders[1],
            tforce='GFA')

        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(1000, 1500),
                           side='Buy',
                           trader=traders[0],
                           tforce='GFA')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(4000, 5000),
                           side='Buy',
                           trader=traders[3],
                           tforce='GFA')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(2000, 3000),
                           side='Sell',
                           trader=traders[2],
                           tforce='GFA')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(100, 500),
                           price=random.randint(1500, 2000),
                           side='Sell',
                           trader=traders[4],
                           tforce='GFA')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(2000, 3000),
                           side='Buy',
                           trader=traders[2],
                           tforce='GFA',
                           )
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(1000, 1500),
                           side='Sell',
                           trader=traders[3],
                           tforce='GFA')
        Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                            size=random.randint(10, 50),
                            side='Buy',
                            trader=traders[0],
                            tforce='GTC',
                            pegRef='bestBidPrice',
                            pegOffset=random.randint(1000, 1500) * -1)
        Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                            size=random.randint(10, 50),
                            side='Sell',
                            trader=traders[1],
                            tforce='GTC',
                            pegRef='bestOfferPrice',
                            pegOffset=random.randint(1000, 1500))
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(4000, 8000),
                           side='Sell',
                           trader=traders[6],
                           tforce='GFA')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(2000, 11000),
                           side='Buy',
                           trader=traders[7],
                           tforce='GFA')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=random.randint(10, 50),
                           price=random.randint(5000, 10000),
                           side='Buy',
                           trader=traders[8],
                           tforce='GFA')
        time.sleep(0.5)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted,
        size=random.randint(1000, 5000), side='Buy',
        price=random.randint(1000, 15000),
        trader=traders[0],
        tforce='GFN')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted,
        size=random.randint(1000, 5000), side='Sell',
        price=random.randint(1000, 15000),
        trader=traders[1],
        tforce='GFN')


@pytest.mark.stag
def test_PeggedSubmit(grpc_stub_trd_data, Limit_Order_Submit,
                      Pegged_Order_Submit):
    # try:
    #     response = grpc_stub_trd_data.Markets(Empty())
    # except grpc.RpcError as e:
    #     if e.code() == grpc.StatusCode.INTERNAL:
    #         exceptionHandler.get_status_metadata(e)
    #     else:
    #         raise e
    # except Exception as e:
    #     raise e
    # if response:
    #     jsons = json.loads(
    #         MessageToJson(response, including_default_value_fields=True))
    #     print(jsons)
    # testnet
    # conftest.walletsPubKeys['0xBEcA1fe6e5be313BA72551f6f1F4715061a672A9'] = \
    # '71f48f85ad44fa088842565636d35b632dceac85db7c0d0c4f77b761210003ab'
    # stagnet
    # 1F0BB6EB5703B099
    # djordje
    # d9ede99f10f21cf4b438391c8410aedd034839fd040bba049da6e74ef5d33acf
    conftest.walletsPubKeys['djordje'] = \
        'd9ede99f10f21cf4b438391c8410aedd034839fd040bba049da6e74ef5d33acf'
    for i in range(25):
        # Pegged_Order_Submit(market='1F0BB6EB5703B099',
        #                     size=random.randint(100, 300),
        #                     side='Sell',
        #                     trader='djordje',
        #                     tforce='GTC',
        #                     pegRef='midPrice',
        #                     pegOffset='1',
        #                     )
        Limit_Order_Submit(market='1F0BB6EB5703B099',
                           size=random.randint(500, 1050),
                           price=random.randint(4100, 4200),
                           side='Buy',
                           trader='djordje',
                           tforce='GFN')
    # Limit_Order_Submit(market='1F0BB6EB5703B099',
    #                    size=1150,
    #                    price=random.randint(4300, 4400),
    #                    side='Buy',
    #                    trader='0xBEcA1fe6e5be313BA72551f6f1F4715061a672A9',
    #                    tforce='GFA')
#
# @pytest.mark.asyncio
# async def test_OpenVoteNewMarketProposal(grpc_stub_trd_data,
#                                          NewMarket_Proposal_Chain_Submission,
#                                          Vote_Proposal_Chain_Submission,
#                                          GetIdAssertProposal,
#                                          Vote_Registered_Proposal
#                                          ):
#     pass
#     # OPEN
#     ref = conftest.stringRand(15)
#     print(ref)
#
#     pprops = await asyncio.get_event_loop(). \
#         run_in_executor(_executor,
#                         party_proposals_sub,
#                         conftest.walletsPubKeys['test_trader_1'],
#                         grpc_stub_trd_data)
#
#     NewMarket_Proposal_Chain_Submission(
#         # errMsg='abc',
#         trader='test_trader_1',
#         ref=ref,
#         tickSize=1,
#         closeTimeOffSec=500000,
#         enactTimeOffSec=860000,
#         validTimeOffSec=1,
#         ins_code='CRYPTO:GBPUSD/AUG20',
#         ins_name='Aug 2020 GBP vs USD future',
#         ins_base='GBP',
#         ins_quote='USD',
#         f_maturity='2020-08-30T22:59:59Z',
#         f_asset='VUSD',
#         rmod_ravp=0.01,
#         rmod_tau=0.00011407711613050422,
#         rmodp_r=0.016,
#         rmodp_sgm=0.09,
#         rmodp_mu=0.1,
#         dec=5
#     )
#
#     prop_id = GetIdAssertProposal(
#         stream=pprops,
#         ref=ref,
#         state='Open',
#         partyId='test_trader_1')
#     assert isinstance(prop_id, str)
#
#     vstrm = await asyncio.get_event_loop(). \
#         run_in_executor(_executor,
#                         proposal_votes_sub,
#                         prop_id,
#                         grpc_stub_trd_data)
#     assert Vote_Proposal_Chain_Submission(None,
#                                           trader='test_trader_2',
#                                           propID=prop_id,
#                                           voteYN='Y')
#     assert Vote_Registered_Proposal(vstrm,
#                                     trader='test_trader_2',
#                                     propID=prop_id,
#                                     voteYN='Y')
#     assert Vote_Proposal_Chain_Submission(None,
#                                           trader='test_trader_3',
#                                           propID=prop_id,
#                                           voteYN='Y')
#     assert Vote_Registered_Proposal(vstrm,
#                                     trader='test_trader_3',
#                                     propID=prop_id,
#                                     voteYN='Y')
#     assert Vote_Proposal_Chain_Submission(None,
#                                           trader='test_trader_4',
#                                           propID=prop_id,
#                                           voteYN='N')
#     assert Vote_Registered_Proposal(vstrm,
#                                     trader='test_trader_4',
#                                     propID=prop_id,
#                                     voteYN='N')
#
#
# @pytest.mark.asyncio
# async def test_NewAssets(grpc_stub_trd_data,
#                          NewBuiltInAsset_Proposal_Chain_Submission,
#                          Vote_Proposal_Chain_Submission,
#                          GetIdAssertProposal,
#                          Vote_Registered_Proposal
#                          ):
#     # OPEN
#     ref = conftest.stringRand(15)
#     print(ref)
#     pprops = await asyncio.get_event_loop(). \
#         run_in_executor(_executor,
#                         party_proposals_sub,
#                         conftest.walletsPubKeys['test_trader_1'],
#                         grpc_stub_trd_data)
#
#     NewBuiltInAsset_Proposal_Chain_Submission(
#         trader='test_trader_1',
#         ref=ref,
#         closeTimeOffSec=500000,
#         enactTimeOffSec=860000,
#         validTimeOffSec=600000,
#         name='George Token',
#         sym='GTK',
#         totalSupply='1000000000',
#         decimals=5
#     )
#
#     prop_id = GetIdAssertProposal(
#         stream=pprops,
#         ref=ref,
#         state='Open',
#         partyId='test_trader_1')
#
#     vstrm = await asyncio.get_event_loop() \
#         .run_in_executor(_executor,
#                          party_votes_sub,
#                          conftest.walletsPubKeys['test_trader_2'],
#                          grpc_stub_trd_data)
#
#     assert Vote_Proposal_Chain_Submission(None,
#                                           trader='test_trader_2',
#                                           propID=prop_id,
#                                           voteYN='Y')
#     assert Vote_Registered_Proposal(vstrm,
#                                     trader='test_trader_2',
#                                     propID=prop_id,
#                                     voteYN='Y')
