import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from grpcTesting import conftest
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
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=15)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                DepositAsset,
                                ):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(
        rp_logger,
        grpc_stub_trd_data,
        NewBuiltInAsset_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        NewMarket_Proposal_Chain_Submission,
        CheckFinalProposalState,
        Vote_Registered_Proposal
):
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

    # DECLINED
    ref = conftest.stringRand(15)
    sym = 'GTA'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=1000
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
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='N')

    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Declined',
                                   partyId=traders[0])
    pytest.AssetID_Declined = asset_id

    # PASSED
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTF'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=21,
        enactTimeOffSec=35000,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=1000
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
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')

    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Passed',
                                   partyId=traders[0])
    pytest.AssetID_Passed = asset_id

    # OPEN
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTF'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=35000,
        enactTimeOffSec=36000,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=1000
    )

    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Open',
                                   partyId=traders[0])
    pytest.AssetID_Open = asset_id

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
    # time.sleep(2)
    # GetIdAssertProposal(stream=pprops,
    #                     ref=ref,
    #                     state='Passed',
    #                     partyId=traders[0])

    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=traders[0]) is not None
    pytest.MarketID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id


@pytest.mark.asyncio
async def test_NewAssetRejectNoStake(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, GetIdAssertProposal,
        NewBuiltInAsset_Proposal_Chain_Submission):
    """
    New Asset Proposal has been submitted by the party
    that has 0 stake. Proposal should be Rejected.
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
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[ruser],
                        grpc_stub_trd_data)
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
    assert GetIdAssertProposal(pprops,
                               ref=ref,
                               state='Rejected',
                               partyId=ruser,
                               reason='InsufficientTokens') is not None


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


def test_Withdraw_Enacted_BuiltIn_Asset(grpc_stub_trd_data,
                                        wallet_create_auth,
                                        WithdrawAsset,
                                        AccSubStream,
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
    assert AccSubStream(accs, pytest.AssetID_Enacted, 'General') == 200, \
        "General acc bal for asset: {} not set to 200".format(
            pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=100)
    assert AccSubStream(accs, pytest.AssetID_Enacted, 'General') == 100, \
        "General acc bal for asset: {} not set to 100".format(
            pytest.AssetID_Enacted)


def test_Withdraw_VOTE_BuiltIn_Asset(grpc_stub_trd_data,
                                     wallet_create_auth,
                                     DepositAsset,
                                     AccSubStream,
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
                        conftest.walletsPubKeys[ruser],
                        'VOTE',
                        'General',
                        grpc_stub_trd_data)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    assert AccSubStream(accs, 'VOTE', 'General') == 100, \
        "General acc bal for asset: {} not set to 100".format(
            'VOTE')
    WithdrawAsset(trader=ruser,
                  assetId='VOTE',
                  amount=100)
    assert AccSubStream(accs, 'VOTE', 'General') == 0, \
        "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)


def test_Withdraw_NoFundsBuiltIn_Asset(wallet_create_auth,
                                       WithdrawAsset,
                                       DepositAsset,
                                       GetPartyAccountBal,
                                       GetRandomBuiltInAssetId):
    """
    Deposit and Withdraw funds of the random BuiltIn Asset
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
                                 ExceptionWithdrawAsset,
                                 DepositAsset,
                                 GetAccBalance,
                                 GetRandomBuiltInAssetId):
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
                                         AccSubStream):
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
                        conftest.walletsPubKeys[ruser],
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    assert AccSubStream(
        accs, pytest.AssetID_Enacted, 'General') == 100000000, \
        "General acc bal for asset: {} not set to 100000000".format(
            pytest.AssetID_Enacted)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=100000000)
    assert AccSubStream(
        accs, pytest.AssetID_Enacted, 'General') == 0, \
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
                              DepositAsset,
                              GetAccBalance,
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
    Deposit funds of the newly created Asset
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
        grpc_stub_trd_data,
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
        grpc_stub_trd_data,
        Exception_NewBuiltInAsset_Proposal,
        GetIdAssertProposal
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
        grpc_stub_trd_data,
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
        grpc_stub_trd_data,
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
        grpc_stub_trd_data,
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
        grpc_stub_trd_data,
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
        grpc_stub_trd_data,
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
        Vote_Registered_Proposal, grpc_stub_trd_data, GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        NewBuiltInAsset_Proposal_Chain_Submission):
    """
        Reject Proposal for BuiltinAsset which is identical
        to one that is already Enacted.
    """
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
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
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')
    GetIdAssertProposal(stream=pprops,
                        ref=ref,
                        state='Enacted',
                        partyId=traders[0])


@pytest.mark.asyncio
async def test_Declined_BuiltinAsset_Deposit(
        grpc_stub_trd_data,
        wallet_create_auth,
        NewBuiltInAsset_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        DepositAsset,
        Vote_Registered_Proposal,
        GetPartyAccountBal
):
    """
        Proposal for BuiltIn Asset is Declined.
        User attempts to Deposit the Asset.
        Asset cannot be deposited and asset
        account is not created.
    """

    pubKey = wallet_create_auth(traders[2], conftest.good_pass)
    assert 'asset was not found' in \
           DepositAsset(partyId=traders[2],
                        pubKey=pubKey,
                        assetId=pytest.AssetID_Declined,
                        amount=200,
                        invalidDeposit=True)
    time.sleep(3)
    assert GetPartyAccountBal(trader=traders[2], accType='General',
                              asset=pytest.AssetID_Declined) is None


@pytest.mark.asyncio
async def test_Passed_BuiltinAsset_Deposit(
        grpc_stub_trd_data,
        wallet_create_auth,
        NewBuiltInAsset_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        DepositAsset,
        Vote_Registered_Proposal,
        GetPartyAccountBal
):
    """
    Deposit funds of the newly created Asset
    that is in state Passed. Funds will not be deposited
    and asset account not created.
    """

    pubKey = wallet_create_auth(traders[2], conftest.good_pass)
    assert 'asset was not found' in \
           DepositAsset(partyId=traders[2],
                        pubKey=pubKey,
                        assetId=pytest.AssetID_Passed,
                        amount=150,
                        invalidDeposit=True)
    assert GetPartyAccountBal(trader=traders[2], accType='General',
                              asset=pytest.AssetID_Passed) is None


@pytest.mark.asyncio
async def test_CloseLessThanValidTimestamp(
        grpc_stub_trd_data,
        wallet_create_auth,
        Exception_NewBuiltInAsset_Proposal,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        DepositAsset,
        Vote_Registered_Proposal,
        GetPartyAccountBal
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
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Registered_Proposal
):
    """
    User proposes a market with the Declined, Open, Passed Asset.
    Market proposal is Rejected with Invalid Asset message.
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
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
            f_maturity='2020-12-30T22:59:59Z',
            f_asset=assetid,
            rmod_ravp=0.01,
            rmod_tau=0.00011407711613050422,
            rmodp_r=0.016,
            rmodp_sgm=0.09,
            rmodp_mu=0.1, dec=5
        )

        GetIdAssertProposal(
            stream=pprops,
            ref=ref,
            state='Rejected',
            partyId=traders[0],
            reason="InvalidAsset")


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
                                         wallet_create_auth, Get_Order_ById,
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


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2180")
@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(Limit_Order_Submit,
                                       grpc_stub_trd_data, Market_Order_Submit,
                                       DepositAsset, CheckBalTransfers,
                                       CheckTradesForParty,
                                       CheckPositionsForParty,
                                       CheckTraderAcctBal,
                                       AssertMarkPrice,
                                       GetIdAssertProposal, AssertLastTrade,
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
                    price='88',  # 88
                    buyer='network',
                    seller=ruser_x,
                    size='4')


def test_RejectedGTT_InsufficientFees(CheckOrderOnStream, DepositAsset,
                                      GetPartyAccountBal,
                                      Market_Order_Submit, wallet_create_auth,
                                      GetMarkPrice, Limit_Order_Submit):
    """
    User submits a GTT order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    """

    ruser_a = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_a,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser_a,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    bal = GetPartyAccountBal(
        ruser_a, 'General',
        pytest.AssetID_Enacted)
    print(bal)
    # mprice = int(GetMarkPrice(pytest.MarketID_Enacted))
    # print(mprice)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=20,
                                   price=100, side='Buy',
                                   trader=ruser_a,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser_a,
                              size=20,
                              price=100,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit'
                              ) is not None

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    bal = GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted)
    print(bal)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=19,
                                   price=100, side='Sell',
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser,
                              size=19,
                              price=100,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None
    ruser_b = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_b,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser_b,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    Limit_Order_Submit(market=pytest.MarketID_Enacted, size=50,
                       price=100,
                       side='Sell',
                       trader=ruser_b,
                       tforce='GTC')
    # ord_ref_1 = Limit_Order_Submit(market=MarketID, size=1,
    #                                price=75, side='Buy',
    #                                trader=traders[5],
    #                                tforce='GTC')
    # assert CheckOrderOnStream(market=MarketID, trader=traders[5], size=1,
    #                           price=75,
    #                           status='Active',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTC',
    #                           ordtype='Limit') is not None
    # ord_ref_1 = Limit_Order_Submit(market=MarketID,
    #                                size=1,
    #                                price=75,
    #                                side='Sell',
    #                                trader=traders[2],
    #                                tforce='FOK')
    # assert CheckOrderOnStream(market=MarketID,
    #                           trader=traders[2],
    #                           size=1,
    #                           price=75,
    #                           status='Filled',
    #                           ordRef=ord_ref_1,
    #                           tforce='FOK',
    #                           ordtype='Limit') is not None


@pytest.mark.parametrize(
    'order_param', [['Buy', 'Sell', 'IOC'], ['Sell', 'Buy', 'GTC']],
    indirect=True)
#
def test_RejectedIOCFOKGTC_InSuffFees(CheckOrderOnStream, DepositAsset,
                                      order_param, GetPartyAccountBal,
                                      wallet_create_auth,
                                      GetMarkPrice, Limit_Order_Submit):
    """
    User submits a GTC, FOK, IOC order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    Margin acc. goes back to 0.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=100,
                                   price=100,
                                   side=order_param[0],
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser,
                              size=100,
                              price=100,
                              # status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit'
                              ) is not None

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    bal = GetPartyAccountBal(
        ruser, 'General',
        pytest.AssetID_Enacted)
    print(bal)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=19,
                                   price=100, side=order_param[1],
                                   trader=ruser,
                                   tforce=order_param[2])
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser,
                              size=19,
                              price=100,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce=order_param[2],
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'


def test_RejectMarketOrd_InsufficientFees(CheckOrderOnStream, DepositAsset,
                                          GetPartyAccountBal,
                                          Limit_Order_Submit,
                                          wallet_create_auth,
                                          GetMarkPrice, Market_Order_Submit):
    """
    User submits a Market order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    Margin acc. goes back to 0.
    """

    ruser_a = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_a,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser_a,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=300,
                                   price=100, side='Buy',
                                   trader=ruser_a,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser_a,
                              size=300,
                              price=100,
                              # status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit'
                              ) is not None

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    bal = GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted)
    print(bal)
    ord_ref_1 = Market_Order_Submit(market=pytest.MarketID_Enacted,
                                    size=19,
                                    side='Sell',
                                    trader=ruser,
                                    tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser,
                              size=19,
                              price=0,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='IOC',
                              ordtype='Market',
                              reason='InsufficientFeeFunds'
                              ) is not None
    time.sleep(3)
    assert GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted) == '0'
