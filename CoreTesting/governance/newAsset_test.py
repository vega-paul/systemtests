import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from proto.api import trading as trd
import time
import binascii
import os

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
            'ProposalID_Enacted': None
            }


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
        market_id=marketId, party_id=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=15)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(
        rp_logger,
        grpc_stub_trd_data, DepositAsset,
        NewAsset, NewMarket,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth, Limit_Order_Submit,
        NewMarket_Proposal_Chain_Submission,
        CheckFinalProposalState, CheckMarketData,
        Vote_Registered_Proposal, EBusCheckAuctionEnd
):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
    # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=1000000)
        print(trader, "- ", pubKey)

    # DECLINED
    pytest.AssetID_Declined = await NewAsset(traders[0], traders[1],
                                             voteVal='N', state='Declined')

    # PASSED
    pytest.AssetID_Passed = await NewAsset(traders[0], traders[1],
                                           enactTimeOffset=35000,
                                           voteVal='Y', state='Passed')
    #
    pytest.AssetID_Open = await NewAsset(traders[0], traders[1],
                                         closeTimeOffset=35000,
                                         enactTimeOffset=36000,
                                         voteVal='Y', state='Open')
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted, ravp=0.01,
        sgm=0.09, mu=0.1)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=6)
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=1000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=1,
                       price=900,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=1,
                       price=2500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(ebus, marketId=pytest.MarketID_Enacted) is True
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=1,
                       price=900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=1,
                       price=2500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')


def test_NewAssetProposalNoGovTokens(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset,
        NewBuiltInAsset_Proposal_Chain_Submission,
        NoProposalByRef):
    """
    New Asset Proposal has been submitted by the party
    that has 0 Gov Tokens. Proposal is not created.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=0)
    ref = conftest.stringRand(15)
    print(ref)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=ruser,
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='PyTest Token',
        sym='SYM',
        totalSupply='100000000000',
        decimals=5,
        maxDeposit=100000000
    )
    NoProposalByRef(ref)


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


def test_Deposit_BuiltIn_Asset_NegAmt(wallet_create_auth, DepositAsset):
    """
    Deposit negative amount funds of the newly created (Enacted) Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    response = DepositAsset(partyId=ruser,
                            pubKey=pubKey,
                            assetId=pytest.AssetID_Enacted,
                            amount=-200)
    assert '-200' in response


def test_Deposit_BuiltIn_AmtGreatMaxDep(wallet_create_auth, DepositAsset):
    """
    Deposit funds greater than maxDeposit the newly created (Enacted) Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    response = DepositAsset(partyId=ruser,
                            pubKey=pubKey,
                            assetId=pytest.AssetID_Enacted,
                            invalidDeposit=True,
                            amount=100000001)
    assert 'amount request exceed maximal amount of' in response


def test_Deposit_NotEnactedAsset(
        wallet_create_auth,
        DepositAsset
):
    """
    User tries to deposit the Declined, Open, Passed Asset.
    Asset deposit is Rejected with Invalid Asset message.
    """
    ref = conftest.stringRand(15)
    print(ref)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    for assetidState in ['Declined', 'Passed', 'Open']:
        assetid = get_test_asset_id(assetidState)

        conftest.walletsPubKeys[ruser] = pubKey
        response = DepositAsset(partyId=ruser,
                                pubKey=pubKey,
                                assetId=assetid,
                                invalidDeposit=True,
                                amount=100)
        assert 'asset was not found' in response


def test_Deposit_InvalidAssetId(wallet_create_auth,
                                DepositAsset,
                                ExceptionWithdrawAsset):
    """
    BuiltInAsset - Fail to Deposit funds with Invalid Asset Id
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    response = DepositAsset(partyId=ruser,
                            pubKey=pubKey,
                            assetId=binascii.b2a_hex(
                                os.urandom(64)).decode('ascii'),
                            invalidDeposit=True,
                            amount=100)
    assert 'asset was not found' in response


@pytest.mark.asyncio
async def test_Withdraw_Enacted_BuiltIn_Asset(grpc_stub_trd_data,
                                              wallet_create_auth,
                                              GetSubStreamAcc, WithdrawAsset,
                                              DepositAsset):
    """
    Withdraw funds of the newly created (Enacted) Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        conftest.walletsPubKeys[ruser],
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=200)
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'General', 200) \
           is True, "General acc bal for asset: {} not set to 200".format(
        pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=100)
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'General', 100) \
           is True, "General acc bal for asset: {} not set to 100".format(
        pytest.AssetID_Enacted)


@pytest.mark.asyncio
async def test_Withdraw_VOTE_BuiltIn_Asset(grpc_stub_trd_data,
                                           wallet_create_auth,
                                           DepositAsset,
                                           GetSubStreamAcc,
                                           WithdrawAsset):
    """
    Withdraw funds of the VOTE Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        pubKey,
                        'VOTE',
                        'General',
                        grpc_stub_trd_data)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    assert GetSubStreamAcc(accs, 'VOTE', 'General', 100) \
           is True, "General acc bal for asset VOTE not set to 100"
    WithdrawAsset(trader=ruser,
                  assetId='VOTE',
                  amount=100)
    assert GetSubStreamAcc(accs, 'VOTE', 'General', 0) is True, \
        "General acc bal for asset: VOTE not set to 0"


def test_Withdraw_NoFundsBuiltIn_Asset(wallet_create_auth,
                                       WithdrawAsset,
                                       GetPartyAccountBal,
                                       GetRandomBuiltInAssetId):
    """
    Fail to withdraw funds of the random BuiltIn Asset where
    account balance is 0.
    """
    ruser = conftest.stringRand(10)
    assetId = GetRandomBuiltInAssetId()
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    WithdrawAsset(trader=ruser,
                  assetId=assetId,
                  amount=100,
                  invalidWithdraw=True)
    assert GetPartyAccountBal(
        ruser, 'General', assetId) is None


def test_Withdraw_InvalidAssetId(wallet_create_auth,
                                 ExceptionWithdrawAsset):
    """
    BuiltInAsset - Fail to Withdraw funds with Invalid Asset Id
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    ExceptionWithdrawAsset(trader=ruser,
                           assetId=binascii.b2a_hex(
                               os.urandom(64)).decode('ascii'),
                           amount=100)


@pytest.mark.asyncio
async def test_Withdraw_Max_BuiltInAsset(grpc_stub_trd_data,
                                         wallet_create_auth,
                                         WithdrawAsset,
                                         DepositAsset,
                                         GetSubStreamAcc):
    """
    Deposit and Withdraw max amounts from the Enacted asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        pubKey,
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    assert GetSubStreamAcc(
        accs, pytest.AssetID_Enacted, 'General', 100000000) is True, \
        "General acc bal for asset: {} not set to 100000000".format(
            pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=100000000)
    assert GetSubStreamAcc(
        accs, pytest.AssetID_Enacted, 'General', 0) is True, \
        "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)


def test_Withdraw_GtThanMax_BuiltInAsset(wallet_create_auth,
                                         WithdrawAsset,
                                         DepositAsset,
                                         GetPartyAccountBal,
                                         ):
    """
    Deposit max amounts for the Enacted asset.
    Withdraw maxamount + 1 for the same asset.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=100000001)
    assert GetPartyAccountBal(ruser, 'General',
                              pytest.AssetID_Enacted) == '100000000'


def test_Withdraw_NegativeAmt(wallet_create_auth,
                              ExceptionWithdrawAsset,
                              GetRandomBuiltInAssetId):
    """
    BuiltInAsset - Fail to Withdraw funds with Invalid Amount
    """
    assetId = GetRandomBuiltInAssetId()
    ruser = conftest.stringRand(10)
    wallet_create_auth(ruser,
                       conftest.good_pass)
    assert ExceptionWithdrawAsset(trader=ruser,
                                  assetId=assetId,
                                  amount=-100) == \
           'Value out of range: -100'


@pytest.mark.asyncio
async def test_Withdraw_Declined_BuiltIn(
        wallet_create_auth,
        WithdrawAsset, GetAccBalance):
    """
    Proposal for the Asset is Declined.
    User attempts to Withdraw asset and it fails.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Declined,
                  amount=100,
                  invalidWithdraw=True)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset=pytest.AssetID_Declined) is None


@pytest.mark.asyncio
async def test_Withdraws_Passed_Builtin(
        wallet_create_auth,
        WithdrawAsset, GetAccBalance
):
    """
    Withdraw funds of the newly created Asset
    that is in state Passed. Funds cannot be withdrawn.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(traders[2], conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Passed,
                  amount=100,
                  invalidWithdraw=True)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset=pytest.AssetID_Passed) is None


@pytest.mark.asyncio
async def test_Withdraws_Open_Builtin(
        wallet_create_auth,
        WithdrawAsset, GetAccBalance
):
    """
    Deposit funds of the newly created Asset
    that is in state Open. Funds cannot be withdrawn.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(traders[2], conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Open,
                  amount=100,
                  invalidWithdraw=True)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset=pytest.AssetID_Open) is None


def test_ProposeBuiltIn_Asset_NoSymbol(
        Exception_NewBuiltInAsset_Proposal,
):
    """
    Reject Proposal for BuiltinAsset with no Symbol.
    """
    Exception_NewBuiltInAsset_Proposal(
        trader=traders[0],
        ref=conftest.stringRand(15),
        errMsg='failed to prepare a proposal',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        name='George Token 2',
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=1000
    )


def test_ProposeBuiltIn_Asset_NoName(
        Exception_NewBuiltInAsset_Proposal
):
    """
    Reject Proposal for BuiltinAsset with no Name.
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=traders[0],
        ref=conftest.stringRand(15),
        errMsg='failed to prepare a proposal',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABC',
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=1000
    )


def test_ProposeBuiltIn_Asset_NoTotalSupply(
        Exception_NewBuiltInAsset_Proposal
):
    """
        Reject Proposal for BuiltinAsset with no TotalSupply
    """
    Exception_NewBuiltInAsset_Proposal(
        trader=traders[0],
        ref=conftest.stringRand(15),
        errMsg='failed to prepare a proposal',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABC',
        name='George Token 3',
        decimals=5,
        maxDeposit=1000
    )


def test_ProposeBuiltIn_Asset_NoDecimals(
        Exception_NewBuiltInAsset_Proposal
):
    """
    Reject Proposal for BuiltinAsset with no Decimals
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=traders[0],
        ref=conftest.stringRand(15),
        errMsg='failed to prepare a proposal',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABC',
        name='George Token 3',
        totalSupply='1000000000',
        maxDeposit=1000
    )


def test_ProposeBuiltIn_NegativeDecimals(
        Exception_NewBuiltInAsset_Proposal
):
    """
    Reject Proposal for BuiltinAsset where Decimals is Negative
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=traders[0],
        ref=conftest.stringRand(15),
        errMsg='failed to prepare a proposal',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABC',
        name='George Token 3',
        totalSupply='1000000000',
        decimals=-5,
        maxDeposit=1000
    )


def test_ProposeBuiltIn_MaxFaucetAmtZero(
        Exception_NewBuiltInAsset_Proposal
):
    """
    Reject Proposal for BuiltinAsset where maxFaucetAmountMint is 0
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=traders[0],
        ref=conftest.stringRand(15),
        errMsg='failed to prepare a proposal',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABD',
        name='George Token 4',
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=0
    )


@pytest.mark.skip("WIP")
@pytest.mark.asyncio
async def test_ProposeBuiltInAssetAlreadyEnacted(
        Vote_Registered_Proposal, grpc_stub_trd_data,
        Vote_Proposal_Chain_Submission,
        NewBuiltInAsset_Proposal_Chain_Submission):
    """
        Reject Proposal for BuiltinAsset which is identical
        to one that is already Enacted.
    """
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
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

    prop_id = None
    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')


@pytest.mark.asyncio
async def test_CloseLessThanValidTimestamp(
        Exception_NewBuiltInAsset_Proposal
):
    """
    Create new builtin Asset in which
    closingTimestamp is less than
    validation timestamp. Asset
    proposal is rejected.
    """
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTG'

    Exception_NewBuiltInAsset_Proposal(
        trader=traders[0],
        ref=conftest.stringRand(15),
        errMsg='failed to prepare a proposal',
        closeTimeOffSec=10,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token 2',
        sym=sym,
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=1000
    )


@pytest.mark.asyncio
async def test_ProposeMarket_InvalidAsset(
        NewMarket_Proposal_Chain_Submission,
        CheckFinalProposalState
):
    """
    User proposes a market with the Declined, Open, Passed Asset.
    Market proposal is Rejected with Invalid Asset message.
    """
    ref = conftest.stringRand(15)
    print(ref)
    for assetidState in ['Declined', 'Passed', 'Open']:
        assetid = get_test_asset_id(assetidState)
        NewMarket_Proposal_Chain_Submission(
            trader=traders[0],
            ref=ref,
            tickSize=1,
            closeTimeOffSec=10,
            enactTimeOffSec=15,
            validTimeOffSec=1,
            ins_code='CRYPTO:GBPUSD/AUG20',
            ins_name='Aug 2020 GBP vs USD future',
            ins_base='GBP',
            ins_quote='USD',
            f_maturity='2021-12-30T22:59:59Z',
            f_asset=assetid,
            rmod_ravp=0.01,
            rmod_tau=0.00011407711613050422,
            rmodp_r=0.016,
            rmodp_sgm=0.09,
            rmodp_mu=0.1, dec=5
        )
        assert CheckFinalProposalState(ref=ref,
                                       state='Rejected',
                                       partyId=traders[0],
                                       rejectReason="InvalidAsset") \
               is not None


def test_SubmitOrder_NewMarket_New_Asset(CheckOrderOnStream,
                                         Limit_Order_Submit,
                                         DepositAsset):
    """
    A Limit order has been submitted on a newly Enacted market
    using newly Enacted Asset.
    """
    DepositAsset(partyId=traders[1],
                 pubKey=conftest.walletsPubKeys[traders[1]],
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=5,
                                   price=75,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=75, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Trade_NewMarket_New_Asset(
        grpc_stub_trd_data, CheckOrderOnStream,
        wallet_create_auth, Limit_Order_Submit,
        CheckTrade, DepositAsset):
    """
    A Limit Buy order has been submitted on a newly Enacted Market
    using newly Enacted Asset. Another Sell order generates a trade.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_2 = conftest.stringRand(10)
    pubKey_2 = wallet_create_auth(ruser_2,
                                  conftest.good_pass)
    DepositAsset(partyId=ruser_2,
                 pubKey=pubKey_2,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MarketID_Enacted,
                        conftest.walletsPubKeys[ruser],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=5,
                                   price=2000,
                                   side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=ruser,
                                size=5,
                                price=2000, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=2000,
                       side='Sell',
                       trader=ruser_2,
                       tforce='GTC')
    assert CheckTrade(
        tstrm, bOrdId=ord_id, buyer=ruser,
        seller=ruser_2, price=2000, size=5)
    # time.sleep(2)
    # AssertMarkPrice(MarketID, '33')


def test_CancelOrder_NewMarket_New_Asset(CheckOrderOnStream,
                                         Limit_Order_Submit,
                                         wallet_create_auth,
                                         Cancel_Order, DepositAsset):
    """
    A Limit order has been submitted and then Cancelled
    on a newly Enacted market using newly Enacted Asset.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=5,
                                   price=750,
                                   side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=ruser,
                               size=5,
                               price=750, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=ruser, orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser,
                              size=5,
                              price=750, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit')


@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(Limit_Order_Submit,
                                       Market_Order_Submit,
                                       DepositAsset,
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
    ruser_4 = conftest.stringRand(10)
    print(ruser_4)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    conftest.walletsPubKeys[ruser_4] = pubKey
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    print(ruser_5)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_x = conftest.stringRand(10)
    print("x: ", ruser_x)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    conftest.walletsPubKeys[ruser_x] = pubKey
    DepositAsset(partyId=ruser_x,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_y = conftest.stringRand(10)
    print("y: ", ruser_y)
    pubKey = wallet_create_auth(ruser_y, conftest.good_pass)
    conftest.walletsPubKeys[ruser_y] = pubKey
    DepositAsset(partyId=ruser_y,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    print("ruser_10: ", ruser_10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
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
    CheckMarketData(marketId=pytest.MarketID_Enacted,
                    markPrice=100)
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
                       size=25,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Market_Order_Submit(market=pytest.MarketID_Enacted,
                        size=25,
                        side='Sell',
                        trader=ruser_11,
                        tforce='FOK')
    time.sleep(6)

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
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)
    CheckNetworkOrder(partyId=ruser_x, side='Sell')
    CheckPositionsForParty(ruser_x, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_x, pytest.AssetID_Enacted,
                       'General', 0)
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    AssertMarkPrice(pytest.MarketID_Enacted, '100')
    AssertLastTrade(marketId=pytest.MarketID_Enacted,
                    price='87',  # 87
                    buyer='network',
                    seller=ruser_x,
                    size='4')
