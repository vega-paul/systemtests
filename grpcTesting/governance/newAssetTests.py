import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from grpcTesting import conftest
from proto.api import trading as trd
import time
import binascii
import os

_executor = ThreadPoolExecutor(2)

traders = ['ta_1', 'ta_2', 'ta_3', 'ta_4']


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'AssetID_Declined': None,
            'AssetID_Open': None,
            'AssetID_Passed': None,
            'AssetID_Rejected': None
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
async def create_NewBuiltIn_Asset(rp_logger,
                                  grpc_stub_trd_data,
                                  NewBuiltInAsset_Proposal_Chain_Submission,
                                  Vote_Proposal_Chain_Submission,
                                  GetIdAssertProposal,
                                  Vote_Registered_Proposal
                                  ):
    # OPEN
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['ta_1'],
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
                            amount=1001)
    assert 'amount request exceed maximal amount of' in response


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


def test_Withdraw_VOTE_BuiltIn_Asset(wallet_create_auth,
                                     DepositAsset,
                                     GetAccBalance,
                                     WithdrawAsset):
    """
    Withdraw funds of the VOTE Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    WithdrawAsset(trader=ruser,
                  assetId='VOTE',
                  amount=100)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset='VOTE') == 0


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


def test_Withdraw_Max_BuiltInAsset(wallet_create_auth,
                                   WithdrawAsset,
                                   DepositAsset,
                                   GetAccBalance,
                                   GetRandomBuiltInAssetId):
    """
    Deposit and Withdraw max amounts from the Enacted asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=1000)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset=pytest.AssetID_Enacted) == 0


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2103")
def test_Withdraw_GtThanMax_BuiltInAsset(wallet_create_auth,
                                         WithdrawAsset,
                                         DepositAsset,
                                         GetAccBalance,
                                         GetRandomBuiltInAssetId):
    """
    Deposit max amounts for the Enacted asset.
    Withdraw maxamount + 1 for the same asset.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=1001)
    assert GetAccBalance(market='!',
                         trader=ruser,
                         asset=pytest.AssetID_Enacted) == 1000


def test_Withdraw_NegativeAmt(wallet_create_auth,
                              ExceptionWithdrawAsset,
                              DepositAsset,
                              GetAccBalance,
                              GetRandomBuiltInAssetId):
    """
    BuiltInAsset - Fail to Withdraw funds with Invalid Amount
    """
    assetId = GetRandomBuiltInAssetId()
    assert ExceptionWithdrawAsset(trader=conftest.stringRand(10),
                                  assetId=assetId,
                                  amount=-100) == \
           'Value out of range: -100'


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
    ref = conftest.stringRand(15)
    sym = 'GTA'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['ta_1'],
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
    pubKey = wallet_create_auth(traders[2], conftest.good_pass)
    assert 'NotFound desc = NotFound error' in \
           DepositAsset(partyId=traders[2],
                        pubKey=pubKey,
                        assetId=asset_id,
                        amount=200,
                        invalidDeposit=True)
    time.sleep(3)
    assert GetPartyAccountBal(trader=traders[2], accType='General',
                              asset=asset_id) is None
    pytest.AssetID_Declined = asset_id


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
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')

    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Passed',
                                   partyId=traders[0])
    pytest.Asset_ID_Passed = asset_id
    pubKey = wallet_create_auth(traders[2], conftest.good_pass)
    assert 'NotFound desc = NotFound error' in \
           DepositAsset(partyId=traders[2],
                        pubKey=pubKey,
                        assetId=asset_id,
                        amount=150,
                        invalidDeposit=True)
    time.sleep(3)
    assert GetPartyAccountBal(trader=traders[2], accType='General',
                              asset=asset_id) is None


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2055")
@pytest.mark.asyncio
async def test_CloseLessThanValidTimestamp(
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
    Create new builtin Asset in which
    closingTimestamp is less than
    validation timestamp.
    """
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTG'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=10,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='1000000000',
        decimals=5,
        maxDeposit=1000
    )

    GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])


@pytest.mark.asyncio
async def test_ProposeMarket_AssetDeclined(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Registered_Proposal
):
    """
    User proposes a market with the Declined Asset.
    Market proposal is Rejected with Invalid Asset message.
    """
    ref = conftest.stringRand(15)
    print(ref)

    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)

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
        f_maturity='2020-08-30T22:59:59Z',
        f_asset=pytest.AssetID_Declined,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    # time.sleep(5)
    # print(pprops)
    # print(dir(pprops))

    GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Rejected',
        partyId=traders[0],
        reason="InvalidAsset")

# @pytest.mark.asyncio
# async def test_NewBuiltIn_Asset(grpc_stub_trd_data,
#                                 NewBuiltInAsset_Proposal_Chain_Submission,
#                                 Vote_Proposal_Chain_Submission,
#                                 GetIdAssertProposal,
#                                 Vote_Registered_Proposal
#                                 ):
#     # OPEN
#     ref = conftest.stringRand(15)
#     print(ref)
#     sym = 'ZERO'
#     pprops = await asyncio.get_event_loop(). \
#         run_in_executor(_executor,
#                         party_proposals_sub,
#                         conftest.walletsPubKeys['ta_1'],
#                         grpc_stub_trd_data)
#
#     NewBuiltInAsset_Proposal_Chain_Submission(
#         trader='ta_1',
#         ref=ref,
#         closeTimeOffSec=30,
#         enactTimeOffSec=35,
#         validTimeOffSec=20,
#         name='Zero Supply Token',
#         sym=sym,
#         totalSupply='1',
#         decimals=5
#     )
#
#     prop_id = GetIdAssertProposal(
#         stream=pprops,
#         ref=ref,
#         state='Rejected',
#         partyId='ta_1')
