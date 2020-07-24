# import pytest
# from grpcTesting import conftest
# from proto import vega
# from proto.api import trading as trd
# from concurrent.futures import ThreadPoolExecutor
# import asyncio
#
# vt_req = trd.VegaTimeResponse()
# _executor = ThreadPoolExecutor(200)
#
# # return orders_sub_req
# MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
#
# traders = ['test_trader_1',
#            'test_trader_2',
#            'test_trader_3', 'test_trader_4',
#            'test_trader_5', 'test_trader_6',
#            'test_trader_7']
#
# conftest.ENV = 'devnet'
#
#
# @pytest.fixture(scope='module')
# def event_loop():
#     loop = asyncio.get_event_loop()
#     yield loop
#     loop.close()
#
#
# def party_proposals_sub(pubKey, grpc_stub_trd_data):
#     pprop_sub_req = trd.ObservePartyProposalsRequest(
#         partyID=pubKey)
#     return grpc_stub_trd_data.ObservePartyProposals(
#         pprop_sub_req, timeout=120)
#
#
# def proposal_votes_sub(pId, grpc_stub_trd_data):
#     votes_sub_req = trd.ObserveProposalVotesRequest(
#         proposalID=pId)
#     return grpc_stub_trd_data.ObserveProposalVotes(
#         votes_sub_req, timeout=20)
#
#
# def party_votes_sub(pubKey, grpc_stub_trd_data):
#     votes_sub_req = trd.ObservePartyVotesRequest(
#         partyID=pubKey)
#     return grpc_stub_trd_data.ObservePartyVotes(
#         votes_sub_req, timeout=10)
#
#
# @pytest.fixture(scope='module', autouse=True)
# def createWallets_topUpAccounts(grpc_stub_trd,
#                                 wallet_create_auth,
#                                 ):
#     for trader in traders:
#         pubKey = wallet_create_auth(trader, conftest.good_pass)
#         req = trd.NotifyTraderAccountRequest(
#             notif=vega.NotifyTraderAccount(traderID=pubKey,
#                                            amount=1000000000000)
#         )
#         response = grpc_stub_trd.NotifyTraderAccount(req)
#         assert response.submitted
#         conftest.walletsPubKeys[trader] = pubKey
#         conftest.orders[trader] = []
#         print(trader, " - ", pubKey)
#
#
# '''
# Trader submits Limit GTC order above the mark Price.
# Order is received on the stream.
# '''
#
#
# def test_LimitGTCAboveMark(CheckOrderOnStream, Limit_Order_Submit,
#                            Market_Order_Submit, GetMarkPrice,
#                            AssertMarkPrice):
#     mprice = GetMarkPrice(MarketID)
#     print(mprice)
#     newPrice = int(mprice) + int('1'.ljust(len(mprice), '0'))
#     oref = Limit_Order_Submit(market=MarketID, size=5,
#                               price=newPrice,
#                               side='Buy',
#                               trader='test_trader_1',
#                               tforce='GTC')
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='test_trader_1',
#                               size=5,
#                               price=newPrice,
#                               # status='Active',
#                               ordRef=oref,
#                               tforce='GTC',
#                               ordtype='Limit')
#
#
# '''
# Trader submits Limit GTC order below the mark Price.
# Order is received on the stream.
# '''
#
#
# def test_LimitGTCBelowMark(CheckOrderOnStream, Limit_Order_Submit,
#                            Market_Order_Submit, GetMarkPrice,
#                            AssertMarkPrice):
#     mprice = GetMarkPrice(MarketID)
#     print(mprice)
#     newPrice = int(mprice) - int('1'.ljust(len(mprice), '0'))
#     oref = Limit_Order_Submit(market=MarketID, size=5,
#                               price=newPrice,
#                               side='Sell',
#                               trader='test_trader_2',
#                               tforce='GTC')
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='test_trader_2',
#                               size=5,
#                               price=newPrice,
#                               # status='Active',
#                               ordRef=oref,
#                               tforce='GTC',
#                               ordtype='Limit')
#
#
# '''
# User submits IOC and FOK Market order.
# '''
#
#
# @pytest.mark.parametrize(
#     'order_param',
#     ([2, 'Buy', traders[4], 'FOK'], [1, 'Sell', traders[5], 'FOK']),
#     indirect=True
# )
# def test_MarketOrderSubmissions(Market_Order_Submit,
#                                 order_param):
#     Market_Order_Submit(market=MarketID,
#                         size=order_param[0],
#                         side=order_param[1],
#                         trader=order_param[2],
#                         tforce=order_param[3])
#
#
# '''
# Trader submits Buy GTC order.
# The order's price is being amended below markPrice.
# Result: Order has a new Price
# '''
#
#
# def test_PriceOrderAmendment(CheckOrderOnStream, Limit_Order_Submit,
#                              Amend_Order,
#                              Get_Order_ById,
#                              Verify_Order,
#                              GetMarkPrice):
#     mprice = GetMarkPrice(MarketID)
#     print(mprice)
#     newPrice = int(mprice) - int('1'.ljust(len(mprice), '0'))
#     amendPrice = int(mprice) - int('2'.ljust(len(mprice), '0'))
#     oref = Limit_Order_Submit(market=MarketID,
#                               size=1,
#                               price=newPrice,
#                               side='Buy',
#                               trader='test_trader_1',
#                               tforce='GTC')
#     ord_id = CheckOrderOnStream(market=MarketID,
#                                 trader='test_trader_1',
#                                 size=1,
#                                 price=newPrice,
#                                 status='Active',
#                                 ordRef=oref,
#                                 tforce='GTC',
#                                 ordtype='Limit')
#     Amend_Order(market=MarketID,
#                 trader='test_trader_1',
#                 orderId=ord_id,
#                 price=amendPrice
#                 )
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='test_trader_1',
#                               size=1,
#                               price=amendPrice,
#                               ordRef=oref,
#                               tforce='GTC',
#                               ordtype='Limit',
#                               amendVer='2') is not None
#     order = Get_Order_ById(ord_id)
#     Verify_Order(order, id=ord_id,
#                  marketId=MarketID,
#                  partyId='test_trader_1',
#                  size='1',
#                  price=str(amendPrice),
#                  tif='GTC',
#                  side='Buy',
#                  kind='Limit')
#
#
# '''
# Trader submits Buy GTT order below Mark.
# The order is then Cancelled.
# Result: Order has a status of Cancelled
# '''
#
#
# def test_OrderCancellation(CheckOrderOnStream, Limit_Order_Submit,
#                            Cancel_Order,
#                            Get_Order_ById,
#                            Verify_Order,
#                            GetMarkPrice):
#     mprice = GetMarkPrice(MarketID)
#     print(mprice)
#     newPrice = int(mprice) - int('1'.ljust(len(mprice), '0'))
#     oref = Limit_Order_Submit(market=MarketID,
#                               size=1,
#                               price=newPrice,
#                               side='Buy',
#                               trader='test_trader_3',
#                               tforce='GTT',
#                               expireInSecs=120)
#     ordId = CheckOrderOnStream(market=MarketID,
#                                trader='test_trader_3',
#                                size=1,
#                                price=newPrice,
#                                status='Active',
#                                ordRef=oref,
#                                tforce='GTT',
#                                ordtype='Limit')
#     Cancel_Order(market=MarketID, trader='test_trader_3', orderId=ordId)
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='test_trader_3',
#                               size=1,
#                               price=newPrice,
#                               status='Cancelled',
#                               ordRef=oref,
#                               tforce='GTT',
#                               ordtype='Limit')
#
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
#         liqFee='0.0001',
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
# @pytest.fixture(scope='module', autouse=True)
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
#         closeTimeOffSec=50000,
#         enactTimeOffSec=86000,
#         validTimeOffSec=60000,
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
