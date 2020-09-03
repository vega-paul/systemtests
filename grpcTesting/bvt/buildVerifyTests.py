from concurrent.futures import ThreadPoolExecutor
from grpcTesting import conftest
from proto.api import trading as trd
import grpc
import asyncio
from google.protobuf.empty_pb2 import Empty
from grpcTesting import exceptionHandler
import json
import pytest
import time
from google.protobuf.json_format import MessageToJson

_executor = ThreadPoolExecutor(2)
traders = []
for n in range(3):
    traders.append(conftest.stringRand(10))


def pytest_configure():
    pytest.AssetID_Declined = None
    pytest.AssetID_Open = None
    pytest.AssetID_Passed = None
    pytest.AssetID_Rejected = None


def get_test_asset_id(state):
    if state == 'Declined':
        return pytest.AssetID_Declined
    if state == 'Open':
        return pytest.AssetID_Open
    if state == 'Passed':
        return pytest.AssetID_Passed
    if state == 'Rejected':
        pytest.AssetID_Rejected
    return None


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'AssetID_Declined': None,
            'AssetID_Open': None,
            'AssetID_Passed': None,
            'AssetID_Rejected': None,
            'MarketID_Enacted': None,
            'ProposalID_Enacted': None,
            'Mfee': None,
            'Lfee': None,
            'Ifee': None
            }


global infraFeeAccBal
global liqFeeAccBal
global transferStrm


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=50)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=5)


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data.TransferResponsesSubscribe(
        Empty(), timeout=90)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(
        rp_logger, GetActiveNetworkOrder,
        grpc_stub_trd_data, DepositAsset,
        NewBuiltInAsset_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth, GetIdAssertProposal,
        FindAssetId, NewMarket_Proposal_Chain_Submission,
        GetFeeFactorForMarket, CheckFinalProposalState,
        Vote_Registered_Proposal
):
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    infraFeeAccBal = 0
    liqFeeAccBal = 0

    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
    # ENACTED Asset
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    rp_logger.info("Step1. Propose New Builtin Asset - GTK")
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='100000000000',
        decimals=5,
        maxDeposit=100000000
    )

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)
    rp_logger.info("Step2. Vote Y on proposed Asset - GTK")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    rp_logger.info("Step3. Vote another Y on proposed Asset - GTK")
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')
    rp_logger.info("Step4. Check Asset Enacted after voting closed")
    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Enacted',
                                   partyId=traders[0])
    print(asset_id)
    pytest.AssetID_Enacted = asset_id

    # Enacted Market
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=6,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[2],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[2],
                                    propID=prop_id,
                                    voteYN='Y')
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=traders[0]) is not None
    pytest.MarketID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=100000000)
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(
        pytest.MarketID_Enacted)
    transferStrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        transfers_subscribe_req,
                        grpc_stub_trd_data)
    yield
    assert GetActiveNetworkOrder() is None


@pytest.mark.must_pass_dev
def test_Markets(grpc_stub_trd_data):
    """
    Gets all the markets and checks that
    data structure is as expected.
    """
    try:
        response = grpc_stub_trd_data.Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['markets'])):
            print(jsons['markets'][i])
            assert ('id' in jsons['markets'][i])
            assert ('tradableInstrument' in
                    jsons['markets'][i])
            assert ('instrument' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('id' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('code' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('name' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('baseName' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('quoteName' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('metadata' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert (int(jsons['markets'][i]['tradableInstrument']
                        ['instrument']['initialMarkPrice']) > 0)
            assert ('future' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('maturity' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('asset' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('ethereumEvent'
                    in jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('contractID' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('event' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('value' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['ethereumEvent'])
            assert ('marginCalculator' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('scalingFactors' in
                    jsons['markets'][i]['tradableInstrument']
                    ['marginCalculator'])
            assert ('searchLevel' in
                    jsons['markets'][i]['tradableInstrument']
                    ['marginCalculator']
                    ['scalingFactors'])
            assert (int(
                jsons['markets'][i]['tradableInstrument']
                ['marginCalculator']['scalingFactors']
                ['initialMargin']) > 0)
            assert (int(jsons['markets'][i]['tradableInstrument']
                        ['marginCalculator']['scalingFactors']
                        ['collateralRelease']) > 0)
            assert ('logNormalRiskModel' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('riskAversionParameter' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('tau' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('params' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('decimalPlaces' in
                    jsons['markets'][i])
            assert ('fees' in
                    jsons['markets'][i])
            assert ('factors' in
                    jsons['markets'][i]['fees'])
            assert ('makerFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('infrastructureFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('liquidityFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('tickSize' in
                    jsons['markets'][i]['continuous'])

    else:
        assert False


@pytest.mark.must_pass_dev
def test_MarketsData(grpc_stub_trd_data):
    """
        Gets all the markets data and checks that
        data structure is as expected.
        """
    response = grpc_stub_trd_data.MarketsData(Empty())
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        for i in range(0, len(jsons['marketsData'])):
            assert ('markPrice' in
                    jsons['marketsData'][i])
            assert ('market' in
                    jsons['marketsData'][i])
            assert ('timestamp' in
                    jsons['marketsData'][i])
            assert ('bestBidPrice' in
                    jsons['marketsData'][i])
            assert ('bestBidVolume' in
                    jsons['marketsData'][i])
            assert ('bestOfferPrice' in
                    jsons['marketsData'][i])
            assert ('bestOfferVolume' in
                    jsons['marketsData'][i])
            assert ('midPrice' in
                    jsons['marketsData'][i])
    else:
        assert False


@pytest.mark.must_pass_dev
def test_Deposit_BuiltIn_Asset(rp_logger,
                               wallet_create_auth, DepositAsset):
    """
    Deposit funds of the newly created (Enacted) Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    rp_logger.info("Step1. Deposit 200 for the Enacted Asset - GTK")
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=200)


@pytest.mark.must_pass_dev
def test_Withdraw_Enacted_BuiltIn_Asset(wallet_create_auth,
                                        WithdrawAsset,
                                        GetAccBalance,
                                        DepositAsset):
    """
    Withdraw funds of the newly created (Enacted) Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=200)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=100)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset=pytest.AssetID_Enacted) == 100


@pytest.mark.must_pass_dev
def test_Withdraw_Any_BuiltIn_Asset(wallet_create_auth,
                                    WithdrawAsset,
                                    DepositAsset,
                                    GetAccBalance,
                                    GetRandomBuiltInAssetId):
    """
    Deposit and Withdraw funds of the random BuiltIn Asset
    """
    ruser = conftest.stringRand(10)
    assetId = GetRandomBuiltInAssetId()
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(assetId)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=assetId,
                 amount=200)
    WithdrawAsset(trader=ruser,
                  assetId=assetId,
                  amount=100)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset=assetId) == 100


@pytest.mark.must_pass_dev
@pytest.mark.asyncio
async def test_CheckFeesAggressiveSell(grpc_stub_trd_data,
                                       CheckOrderOnStream,
                                       Limit_Order_Submit,
                                       CheckTradeFees,
                                       CheckMarketAcctBal,
                                       GetInfraAccountBal,
                                       CheckBalTransfers, CheckTradeByOrderId):
    """
    Aggressive Sell order trade causes Seller to pay Fees.
    """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    smkrFee = float(pytest.Mfee * 100000 * 5)
    sinfraFee = float(pytest.Ifee * 100000 * 5)
    sliqFee = float(pytest.Lfee * 100000 * 5)
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MarketID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=100000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')

    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=5,
                                 price=100000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[1], size=5,
                                price=100000,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.AssetID_Enacted,
                             accType='General', bal=smkrFee)
    CheckTradeFees(tstrm, smkrFee=smkrFee,
                   sinfraFee=sinfraFee,
                   sliqFee=sliqFee)
    infraFeeAccBal += sinfraFee
    liqFeeAccBal += sliqFee
    assert ord_id is not None
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer=traders[0],
        seller=traders[1],
        price='100000',
        size='5'
    )
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=liqFeeAccBal)


@pytest.mark.must_pass_dev
@pytest.mark.asyncio
async def test_CheckFeesAggressiveBuy(grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      CheckTradeFees,
                                      GetInfraAccountBal,
                                      CheckMarketAcctBal, CheckMarketData,
                                      CheckTradeByOrderId):
    """
    Aggressive Buy order trade causes Buyer to pay Fees.
    """
    global infraFeeAccBal
    global liqFeeAccBal
    bmkrFee = float(pytest.Mfee * 100000 * 5)
    binfraFee = float(pytest.Ifee * 100000 * 5)
    bliqFee = float(pytest.Lfee * 100000 * 5)
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MarketID_Enacted,
                        conftest.walletsPubKeys[traders[1]],
                        grpc_stub_trd_data)
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=5,
                                 price=100000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[1], size=5,
                                price=100000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=100000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC')

    CheckTradeFees(tstrm, bmkrFee=bmkrFee,
                   binfraFee=binfraFee,
                   bliqFee=bliqFee)
    infraFeeAccBal += binfraFee
    liqFeeAccBal += bliqFee
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer=traders[2],
        seller=traders[1],
        price='100000',
        size='5'
    )
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == str(int(infraFeeAccBal)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=liqFeeAccBal)
    CheckMarketData(marketId=pytest.MarketID_Enacted,
                    markPrice=100000,
                    openInterest=10)


@pytest.mark.must_pass_dev
@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(Limit_Order_Submit,
                                       grpc_stub_trd_data, Market_Order_Submit,
                                       DepositAsset, CheckBalTransfers,
                                       CheckTradesForParty,
                                       CheckPositionsForParty,
                                       CheckTraderAcctBal,
                                       AssertMarkPrice,
                                       AssertLastTrade,
                                       wallet_create_auth, CheckMarketAcctBal,
                                       CheckMarketData, CheckNetworkOrder):
    """
    Two traders has a Long orders position.
    Other traders trade and the mark price goes below
    traders orders price. Traders must be closed out.
    """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm

    ruser_4 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    conftest.walletsPubKeys[ruser_4] = pubKey
    print("ruser_4: ", pubKey)
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    print("ruser_5: ", pubKey)
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_x = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    conftest.walletsPubKeys[ruser_x] = pubKey
    print("ruser_x: ", pubKey)
    DepositAsset(partyId=ruser_x,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    print("ruser_6: ", pubKey)
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_y = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_y, conftest.good_pass)
    conftest.walletsPubKeys[ruser_y] = pubKey
    print("ruser_y: ", pubKey)
    DepositAsset(partyId=ruser_y,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    print("ruser_10: ", pubKey)
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
    print("ruser_11: ", pubKey)
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)

    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted,
        size=5,
        price=100,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    time.sleep(3)
    # CheckMarketData(marketId=MarketID,
    #                 markPrice=100,
    #                 openInterest=154)
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_6,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_x,
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_y,
                           tforce='GTC')
    time.sleep(3)
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=33,
                       price=120,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Market_Order_Submit(market=pytest.MarketID_Enacted,
                        size=25,
                        side='Sell',
                        trader=ruser_11,
                        tforce='FOK')
    time.sleep(3)

    assert CheckTradesForParty(partyId=ruser_10,
                               direction='seller',
                               nettradeType='CloseOutGood'
                               ) == 1
    assert CheckTradesForParty(partyId=ruser_5,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=ruser_5, side='Sell')
    assert CheckTradesForParty(partyId=ruser_x,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=ruser_x, side='Sell')
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)
    CheckPositionsForParty(ruser_x, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_x, pytest.AssetID_Enacted,
                       'General', 0)
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    AssertMarkPrice(pytest.MarketID_Enacted, '120')
    AssertLastTrade(marketId=pytest.MarketID_Enacted,
                    price='120',
                    buyer='network',
                    seller=ruser_x,
                    size='4')


@pytest.mark.must_pass_dev
def test_PartiallyFilledGTC(wallet_create_auth,
                            CheckOrderOnStream, Limit_Order_Submit,
                            AssertMarkPrice):
    """
    Submits a GTC order which get PartiallyFilled(Active).
    markPrice is being updated.
    """

    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=3,
                                   price=3000,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=3,
                              price=3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MarketID_Enacted, size=2, price=3000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=3,
                              price=3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MarketID_Enacted, '3000')


@pytest.mark.must_pass_dev
def test_ExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                         AssertMarkPrice, Get_Order_ById, Verify_Order):
    """
    Submit GTT order which Expires without
    being Filled. markPrice is not updated.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=30, price=1500,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='GTT',
                                   expireInSecs=4)
    time.sleep(3)
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[2],
                                size=30,
                                price=1500,
                                status='Expired',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    AssertMarkPrice(pytest.MarketID_Enacted, '3000')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[2],
                 size='30',
                 price='1500',
                 remaining='29',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


@pytest.mark.must_pass_dev
def test_RejectedGTT_MarginCheckFail(CheckOrderOnStream,
                                     Limit_Order_Submit):
    """
    User submits a GTT order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader=traders[2],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[2],
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
@pytest.mark.must_pass_dev
def test_GetOrderByMarketAndId(rp_logger,
                               Limit_Order_Submit,
                               grpc_stub_trd_data,
                               CheckOrderOnStream,
                               order_param,
                               OrderHasAllFields):
    """
    Submit GTC order.
    Retrieve order using OrderByMarketID
    and check fields and values.
    """

    rp_logger.info("Step1. Submit GTC Limit Order")
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    rp_logger.info("Step2. Check Order received on stream")
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=order_param[3],
                                size=order_param[0],
                                price=order_param[1],
                                ordRef=ord_ref,
                                tforce=order_param[4],
                                ordtype='Limit')
    rp_logger.info("Step3. Fetch Order by Market and ID Request")
    request = trd.OrderByMarketAndIdRequest(
        marketID=pytest.MarketID_Enacted,
        orderID=ord_id)
    response = grpc_stub_trd_data.OrderByMarketAndID(request)
    order = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    rp_logger.info("Step4. Check all order fields present in response")
    OrderHasAllFields(order)


@pytest.mark.must_pass_dev
def test_OrdersByMarket(rp_logger,
                        grpc_stub_trd,
                        grpc_stub_trd_data,
                        OrderListHasAllFields):
    """
    Retrieves all the orders for the Market.
    Checks that all of the order fields are
    present.
    """
    rp_logger.info("Step1. Call OrdersByMarketRequest for single market")
    request = trd.OrdersByMarketRequest(marketID=pytest.MarketID_Enacted)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    rp_logger.info(
        "Step2. Go through the list of all orders, check all fields present")
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


@pytest.mark.must_pass_dev
@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrdersByPartyId(Limit_Order_Submit,
                         grpc_stub_trd_data,
                         order_param,
                         OrderListHasAllFields):
    """
    Check that orders belong to the given
    PartyId using OrdersByParty.
    """
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys[order_param[3]])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


@pytest.mark.must_pass_dev
@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Sell', traders[0], 'IOC'],
     [6, 13, 'Buy', traders[1], 'GTC'],
     [2, 10, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrderByReference(grpc_stub_trd_data,
                          Limit_Order_Submit,
                          order_param, OrderHasAllFields):
    """
    Check that orders can be retrieved
    with OrdersByReference.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    time.sleep(3)
    request = trd.OrderByReferenceRequest(
        reference=str(ord_ref))
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    OrderHasAllFields(jsons)


@pytest.mark.must_pass_dev
def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """
    ord_ref = Market_Order_Submit(market=pytest.MarketID_Enacted, size=50,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=50,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None


@pytest.mark.must_pass_dev
def test_StoppedFOK_MatchPartially(Market_Order_Submit, Limit_Order_Submit,
                                   CheckOrderOnStream, AssertMarkPrice):
    """
    User submits FOK Market order which is matched
    partially by another order. Order is Partially Filled.
    """
    Limit_Order_Submit(market=pytest.MarketID_Enacted, size=15,
                       price=11,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=pytest.MarketID_Enacted, size=800,
                                  side='Sell',
                                  trader=traders[1],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[1],
                              ordRef=ord_ref,
                              size=800,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    AssertMarkPrice(pytest.MarketID_Enacted, '120')


@pytest.mark.must_pass_dev
def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Market_Order_Submit, AssertMarkPrice):
    """
    User submits IOC Market order which is matched
    immediately. Order is immediately Filled.
    """
    Limit_Order_Submit(market=pytest.MarketID_Enacted, size=5,
                       price=15,
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=pytest.MarketID_Enacted,
                                  size=5,
                                  side='Sell',
                                  trader=traders[2],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[2],
                              status='Filled',
                              tforce='IOC',
                              ordtype='Market',
                              ordRef=ord_ref, size=5) is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MarketID_Enacted, '17')


@pytest.mark.must_pass_dev
def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order, Get_Order_ById):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[0], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Cancelled']


@pytest.mark.must_pass_dev
def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Cancel_Order, Get_Order_ById):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=10,
                                   price=40, side='Sell',
                                   trader=traders[2],
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[2],
                               size=10,
                               price=40, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[2], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Cancelled']


@pytest.mark.must_pass_dev
def test_WashGTTOrder(Limit_Order_Submit,
                      GetMarkPrice, CheckOrderOnStream,
                      GetInfraAccountBal, Get_Order_ByRef,
                      CheckMarketData, Verify_Order):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    """
    # mprice = GetMarkPrice(pytest.MarketID_Enacted)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=5,
                                   price=10000,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=5,
                                   price=10000, side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=10000,
                              status='Rejected',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    order = Get_Order_ByRef(ord_ref_1)
    print(order)
    Verify_Order(order,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='10000',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
