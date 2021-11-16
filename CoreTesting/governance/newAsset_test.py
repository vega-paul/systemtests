import pytest
import asyncio
import random
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import binascii
import os

_executor = ThreadPoolExecutor(2)

import logging

LOGGER = logging.getLogger(__name__)


def pytest_configure(context):
    context["AssetID_Declined"] = None
    context["AssetID_Open"] = None
    context["AssetID_Passed"] = None
    pytest.AssetID_Rejected = None


def get_test_asset_id(state, context):
    if state == "Declined":
        return context["AssetID_Declined"]
    if state == "Open":
        return context["AssetID_Open"]
    if state == "Passed":
        return context["AssetID_Passed"]
    if state == "Rejected":
        return context["AssetID_Rejected"]
    return None


def pytest_namespace():
    return {
        "AssetID_Enacted": None,
        "AssetID_Declined": None,
        "AssetID_Open": None,
        "AssetID_Passed": None,
        "AssetID_Rejected": None,
        "MarketID_Enacted": None,
        "ProposalID_Enacted": None,
    }


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data, context):
    trd_sub_req = trd.TradesSubscribeRequest(market_id=marketId, party_id=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(trd_sub_req, timeout=15)


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module", autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(

        grpc_stub_trd_data,
        DepositAsset,
        NewAsset,
        NewMarket,
        wallet_create_auth,
        Limit_Order_Submit,
        EndOpenAuction,
        context
):
    # ENACTED Asset
    # LOGGER.info('Create and Enact Asset using VEGA staked wallets')
    # context["AssetID_Enacted"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1])
    #
    # LOGGER.info('Deposit Asset balances for each trader')
    # DepositAsset(tDict=context["tradersDict"], assetId=context["AssetID_Enacted"], amount=1000000)
    # LOGGER.info('Deposit Asset balance for staked wallets')
    # DepositAsset(
    #     partyId=context["stake_holders"][0], pubKey=context["walletsPubKeys"][context["stake_holders"][0]],
    #     assetId=context["AssetID_Enacted"], amount=90000000
    # )
    # DepositAsset(
    #     partyId=context["stake_holders"][1], pubKey=context["walletsPubKeys"][context["stake_holders"][1]],
    #     assetId=context["AssetID_Enacted"], amount=90000000
    # )

    # liqProvDict = dict()
    # liqProvDict["commitment"] = 26000
    # liqProvDict["fee"] = "0.3"
    # liqProvDict["bshape"] = [
    #     [2, "bestBidPrice", -1],
    # ]
    # liqProvDict["shape"] = [
    #     [13, "bestOfferPrice", 1],
    # ]
    # DECLINED
    # context["AssetID_Declined"] = await NewAsset(
    #     context["stake_holders"][0],
    #     context["stake_holders"][1],
    #     voteVal="N",
    #     state="Declined"
    # )
    #
    # # PASSED
    # context["AssetID_Passed"] = await NewAsset(
    #     context["stake_holders"][0],
    #     context["stake_holders"][1],
    #     enactTimeOffset=35000,
    #     voteVal="Y",
    #     state="Passed"
    # )
    # pytest.debug = "Y"
    # context["AssetID_Open"] = await NewAsset(
    #     context["stake_holders"][0],
    #     context["stake_holders"][1],
    #     closeTimeOffset=35000,
    #     enactTimeOffset=36000,
    #     voteVal="Y",
    #     state="Open",
    # )
    # context["MarketID_Enacted"] = await NewMarket(
    #     context["stake_holders"][0],
    #     context["stake_holders"][1],
    #     assetId=context["AssetID_Enacted"],
    #     ravp=0.01,
    #     sgm=0.09,
    #     mu=0.1,
    #     liqProv=liqProvDict,
    # )
    # EndOpenAuction(context["MarketID_Enacted"])
    return


@pytest.mark.asyncio
async def test_NewAssetProposalNoGovTokens(
        wallet_create_auth,
        grpc_stub_trd_data,
        DepositAsset,
        NewBuiltInAsset_Proposal_Chain_Submission,
        NoProposalByRef,
        context
):
    """
    New Asset Proposal has been submitted by the party
    that has 0 VEGA Tokens. Proposal is not created.
    """
    # ruser = await conftest.stringRand(10)
    # pubKey = wallet_create_auth(ruser, conftest.good_pass)
    # context["walletsPubKeys"][ruser] = pubKey

    ref = await conftest.stringRand(15)
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=random.choice(context["traders"]),
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name="PyTest Token",
        sym="SYM",
        totalSupply="100000000000",
        decimals=5,
        maxDeposit=100000000,
    )
    NoProposalByRef(ref)


@pytest.mark.asyncio
async def test_Deposit_BuiltIn_Asset(wallet_create_auth, DepositAsset, context):
    """
    Deposit funds of the newly created (Enacted) Asset
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    LOGGER.info("Step1. Deposit 200 for the Enacted Asset - GTK")
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=200
    )


@pytest.mark.asyncio
async def test_Deposit_BuiltIn_Asset_NegAmt(wallet_create_auth, DepositAsset, context):
    """
    Deposit negative amount funds of the newly created (Enacted) Asset
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    response = DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount="-200", invalidDeposit=True
    )
    assert '{"error":"amount request exceed maximal amount of 100000000"}' in response


@pytest.mark.asyncio
async def test_Deposit_BuiltIn_AmtGreatMaxDep(wallet_create_auth, DepositAsset, context):
    """
    Deposit funds greater than maxDeposit the newly created (Enacted) Asset
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    response = DepositAsset(
        partyId=ruser,
        pubKey=pubKey,
        assetId=context["AssetID_Enacted"],
        invalidDeposit=True,
        amount=100000001,
    )
    assert "amount request exceed maximal amount of" in response


@pytest.mark.asyncio
async def test_Deposit_NotEnactedAsset(wallet_create_auth, DepositAsset, context):
    """
    User tries to deposit the Declined, Open, Passed Asset.
    Asset deposit is Rejected with Invalid Asset message.
    """
    ref = await conftest.stringRand(15)
    print(ref)
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    for assetidState in ["Declined", "Passed", "Open"]:
        assetid = get_test_asset_id(assetidState, context)

        context["walletsPubKeys"][ruser] = pubKey
        response = DepositAsset(
            partyId=ruser,
            pubKey=pubKey,
            assetId=assetid,
            invalidDeposit=True,
            amount=100,
        )
        assert "asset was not found" in response


@pytest.mark.asyncio
async def test_Deposit_InvalidAssetId(
        wallet_create_auth, DepositAsset, ExceptionWithdrawAsset, context
):
    """
    BuiltInAsset - Fail to Deposit funds with Invalid Asset Id
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    response = DepositAsset(
        partyId=ruser,
        pubKey=pubKey,
        assetId=binascii.b2a_hex(os.urandom(64)).decode("ascii"),
        invalidDeposit=True,
        amount=100,
    )
    assert "asset was not found" in response


#
# @pytest.mark.asyncio
# async def test_Withdraw_Enacted_BuiltIn_Asset(
#     grpc_stub_trd_data, wallet_create_auth, GetSubStreamAcc, WithdrawAsset, DepositAsset
# ):
#     """
#     Withdraw funds of the newly created (Enacted) Asset
#     """
#     ruser = await conftest.stringRand(10)
#     pubKey = wallet_create_auth(ruser, conftest.good_pass)
#     context["walletsPubKeys"][ruser] = pubKey
#     accs = await asyncio.get_event_loop().run_in_executor(
#         _executor,
#         conftest.acc_sub,
#         "!",
#         context["walletsPubKeys"][ruser],
#         context["AssetID_Enacted"],
#         "General",
#         grpc_stub_trd_data,
#     )
#     DepositAsset(
#         partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=200
#     )
#     assert (
#         GetSubStreamAcc(accs, context["AssetID_Enacted"], "General", 200) is True
#     ), "General acc bal for asset: {} not set to 200".format(context["AssetID_Enacted"])
#     WithdrawAsset(trader=ruser, assetId=context["AssetID_Enacted"], amount=100)
#     assert (
#         GetSubStreamAcc(accs, context["AssetID_Enacted"], "General", 100) is True
#     ), "General acc bal for asset: {} not set to 100".format(context["AssetID_Enacted"])


@pytest.mark.skip("impacted by staking")
@pytest.mark.asyncio
async def test_Withdraw_VOTE_BuiltIn_Asset(
        grpc_stub_trd_data, wallet_create_auth, DepositAsset, GetSubStreamAcc, WithdrawAsset, context
):
    """
    Withdraw funds of the VOTE Asset
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    accs = await asyncio.get_event_loop().run_in_executor(
        _executor, conftest.acc_sub, "!", pubKey, "VOTE", "General", grpc_stub_trd_data
    )
    DepositAsset(partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=100)
    assert (
            GetSubStreamAcc(accs, "VOTE", "General", 100) is True
    ), "General acc bal for asset VOTE not set to 100"
    WithdrawAsset(trader=ruser, assetId="VOTE", amount=100)
    assert (
            GetSubStreamAcc(accs, "VOTE", "General", 0) is True
    ), "General acc bal for asset: VOTE not set to 0"


@pytest.mark.asyncio
async def test_Withdraw_NoFundsBuiltIn_Asset(
        wallet_create_auth, WithdrawAsset, GetPartyAccountBal, GetRandomBuiltInAssetId, context
):
    """
    Fail to withdraw funds of the random BuiltIn Asset where
    account balance is 0.
    """
    ruser = await conftest.stringRand(10)
    assetId = GetRandomBuiltInAssetId()
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    await WithdrawAsset(trader=ruser, assetId=assetId, amount=100, invalidWithdraw=True)
    assert GetPartyAccountBal(ruser, "General", assetId) is None


@pytest.mark.asyncio
async def test_Withdraw_InvalidAssetId(wallet_create_auth, ExceptionWithdrawAsset, grpc_stub_trd_data, EBusGetAllEvents,
                                       context):
    """
    BuiltInAsset - Fail to Withdraw funds with Invalid Asset Id
    """

    ebus = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("TxErrEvent")["Val"]], context, tmout=30
    )

    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    ExceptionWithdrawAsset(
        trader=ruser,
        assetId=binascii.b2a_hex(os.urandom(64)).decode("ascii"),
        amount=100,
    )
    evts = EBusGetAllEvents(ebus)
    return


@pytest.mark.asyncio
async def test_Withdraw_Max_BuiltInAsset(
        grpc_stub_trd_data, wallet_create_auth, WithdrawAsset, DepositAsset, GetSubStreamAcc, context
):
    """
    Deposit and Withdraw max amounts from the Enacted asset
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    accs = await asyncio.get_event_loop().run_in_executor(
        _executor,
        conftest.acc_sub,
        "!",
        pubKey,
        context["AssetID_Enacted"],
        "General",
        grpc_stub_trd_data,
    )
    await DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    assert (
            GetSubStreamAcc(accs, context["AssetID_Enacted"], "General", 100000000) is True
    ), "General acc bal for asset: {} party: {} not set to 100000000".format(
        context["AssetID_Enacted"], pubKey
    )
    await WithdrawAsset(trader=ruser, assetId=context["AssetID_Enacted"], amount=100000000)
    assert (
            GetSubStreamAcc(accs, context["AssetID_Enacted"], "General", 0) is True
    ), "General acc bal for asset: {} not set to 0".format(context["AssetID_Enacted"])


@pytest.mark.asyncio
async def test_Withdraw_GtThanMax_BuiltInAsset(
        wallet_create_auth,
        WithdrawAsset,
        DepositAsset,
        GetPartyAccountBal,
        EBusGetAllEvents,
        grpc_stub_trd_data,
        context
):
    """
    Deposit max amounts for the Enacted asset.
    Withdraw maxamount + 1 for the same asset.
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)

    ebus = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("TxErrEvent")["Val"]], context, tmout=30
    )

    await DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    WithdrawAsset(trader=ruser, assetId=context["AssetID_Enacted"], amount=100000001)
    assert GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]) == "100000000"
    evts = EBusGetAllEvents(ebus)
    return


@pytest.mark.asyncio
async def test_Withdraw_NegativeAmt(
        wallet_create_auth, ExceptionWithdrawAsset, GetRandomBuiltInAssetId, context
):
    """
    BuiltInAsset - Fail to Withdraw funds with Invalid Amount
    """
    assetId = GetRandomBuiltInAssetId()
    ruser = await conftest.stringRand(10)
    pubkey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubkey
    resp = ExceptionWithdrawAsset(trader=ruser, assetId=assetId, amount="-100")
    assert resp == '{"withdraw_submission.amount": ["is required"]}'


@pytest.mark.asyncio
async def test_Withdraw_Declined_BuiltIn(
        wallet_create_auth, WithdrawAsset, GetAccBalance, context
):
    """
    Proposal for the Asset is Declined.
    User attempts to Withdraw asset and it fails.
    """

    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    WithdrawAsset(
        trader=ruser, assetId=context["AssetID_Declined"], amount=100, invalidWithdraw=True
    )
    assert (
            GetAccBalance(market="!", trader=ruser, asset=context["AssetID_Declined"]) is None
    )


@pytest.mark.asyncio
async def test_Withdraws_Passed_Builtin(
        wallet_create_auth, WithdrawAsset, GetAccBalance, context
):
    """
    Withdraw funds of the newly created Asset
    that is in state Passed. Funds cannot be withdrawn.
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(context["traders"][2], conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    WithdrawAsset(
        trader=ruser, assetId=context["AssetID_Passed"], amount=100, invalidWithdraw=True
    )
    assert GetAccBalance(market="!", trader=ruser, asset=context["AssetID_Passed"]) is None


@pytest.mark.asyncio
async def test_Withdraws_Open_Builtin(wallet_create_auth, WithdrawAsset, GetAccBalance, context):
    """
    Deposit funds of the newly created Asset
    that is in state Open. Funds cannot be withdrawn.
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(context["traders"][2], conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    WithdrawAsset(
        trader=ruser, assetId=context["AssetID_Open"], amount=100, invalidWithdraw=True
    )
    assert GetAccBalance(market="!", trader=ruser, asset=context["AssetID_Open"]) is None


@pytest.mark.asyncio
async def test_ProposeBuiltIn_Asset_NoSymbol(
        Exception_NewBuiltInAsset_Proposal,
        context
):
    """
    Reject Proposal for BuiltinAsset with no Symbol.
    """
    Exception_NewBuiltInAsset_Proposal(
        trader=context["stake_holders"][0],
        ref=await conftest.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        name="George Token 2",
        totalSupply="1000000000",
        decimals=5,
        maxDeposit=1000,
    )


@pytest.mark.asyncio
async def test_ProposeBuiltIn_Asset_NoName(Exception_NewBuiltInAsset_Proposal, context):
    """
    Reject Proposal for BuiltinAsset with no Name.
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=context["stake_holders"][0],
        ref=await conftest.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABC",
        totalSupply="1000000000",
        decimals=5,
        maxDeposit=1000,
    )


@pytest.mark.asyncio
async def test_ProposeBuiltIn_Asset_NoTotalSupply(Exception_NewBuiltInAsset_Proposal, context):
    """
    Reject Proposal for BuiltinAsset with no TotalSupply
    """
    Exception_NewBuiltInAsset_Proposal(
        trader=context["stake_holders"][0],
        ref=await conftest.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABC",
        name="George Token 3",
        decimals=5,
        maxDeposit=1000,
    )


@pytest.mark.asyncio
async def test_ProposeBuiltIn_Asset_NoDecimals(Exception_NewBuiltInAsset_Proposal, context):
    """
    Reject Proposal for BuiltinAsset with no Decimals
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=context["stake_holders"][0],
        ref=await conftest.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABC",
        name="George Token 3",
        totalSupply="1000000000",
        maxDeposit=1000,
    )


@pytest.mark.asyncio
async def test_ProposeBuiltIn_NegativeDecimals(Exception_NewBuiltInAsset_Proposal, context):
    """
    Reject Proposal for BuiltinAsset where Decimals is Negative
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=context["stake_holders"][0],
        ref=await conftest.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABC",
        name="George Token 3",
        totalSupply="1000000000",
        decimals=-5,
        maxDeposit=1000,
    )


@pytest.mark.asyncio
async def test_ProposeBuiltIn_MaxFaucetAmtZero(Exception_NewBuiltInAsset_Proposal, context):
    """
    Reject Proposal for BuiltinAsset where maxFaucetAmountMint is 0
    """

    Exception_NewBuiltInAsset_Proposal(
        trader=context["stake_holders"][0],
        ref=await conftest.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABD",
        name="George Token 4",
        totalSupply="1000000000",
        decimals=5,
        maxDeposit=0,
    )


@pytest.mark.skip("WIP")
@pytest.mark.asyncio
async def test_ProposeBuiltInAssetAlreadyEnacted(
        FindProposalVoteOnStream,
        grpc_stub_trd_data,
        SubmitVoteForProposal,
        NewBuiltInAsset_Proposal_Chain_Submission,
        context
):
    """
    Reject Proposal for BuiltinAsset which is identical
    to one that is already Enacted.
    """
    ref = await conftest.stringRand(15)
    print(ref)
    sym = "GTK"
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name="George Token",
        sym=sym,
        totalSupply="100000000000",
        decimals=5,
        maxDeposit=100000000,
    )

    prop_id = None
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        conftest.party_votes_sub,
        context["walletsPubKeys"][context["stake_holders"][1]],
        grpc_stub_trd_data,
    )
    assert SubmitVoteForProposal(
        None, trader=context["stake_holders"][1], propID=prop_id, voteYN="Y"
    )
    assert FindProposalVoteOnStream(
        vstrm, trader=context["stake_holders"][1], propID=prop_id, voteYN="Y"
    )


@pytest.mark.asyncio
async def test_CloseLessThanValidTimestamp(Exception_NewBuiltInAsset_Proposal, context):
    """
    Create new builtin Asset in which
    closingTimestamp is less than
    validation timestamp. Asset
    proposal is rejected.
    """
    ref = await conftest.stringRand(15)
    print(ref)
    sym = "GTG"

    Exception_NewBuiltInAsset_Proposal(
        trader=context["stake_holders"][0],
        ref=await conftest.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=10,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name="George Token 2",
        sym=sym,
        totalSupply="1000000000",
        decimals=5,
        maxDeposit=1000,
    )


@pytest.mark.asyncio
async def test_ProposeMarket_InvalidAsset(
        NewMarket_Proposal_Chain_Submission, CheckFinalProposalState, context
):
    """
    User proposes a market with the Declined, Open, Passed Asset.
    Market proposal is Rejected with Invalid Asset message.
    """
    liqProvDict = {}
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]
    ref = await conftest.stringRand(15)
    print(ref)
    for assetidState in ["Declined", "Passed", "Open"]:
        assetid = get_test_asset_id(assetidState)
        NewMarket_Proposal_Chain_Submission(
            trader=context["stake_holders"][0],
            ref=ref,
            tickSize=1,
            closeTimeOffSec=10,
            enactTimeOffSec=15,
            validTimeOffSec=1,
            ins_code="CRYPTO:GBPUSD/AUG20",
            ins_name="Aug 2020 GBP vs USD future",
            ins_base="GBP",
            ins_quote="USD",
            f_maturity="2021-12-30T22:59:59Z",
            f_asset=assetid,
            rmod_ravp=0.01,
            rmod_tau=0.00011407711613050422,
            rmodp_r=0.016,
            rmodp_sgm=0.09,
            rmodp_mu=0.1,
            dec=5,
            cmt_amnt=liqProvDict.get("commitment"),
            lpfee=liqProvDict.get("fee"),
            lp_sells=liqProvDict.get("shape"),
            lp_buys=liqProvDict.get("bshape"),
        )
        assert (
                CheckFinalProposalState(
                    ref=ref,
                    state="Rejected",
                    partyId=context["stake_holders"][0],
                    rejectReason="InvalidAsset",
                )
                is not None
        )


def test_SubmitOrder_NewMarket_New_Asset(
        CheckOrderOnStream, Limit_Order_Submit, DepositAsset, context
):
    """
    A Limit order has been submitted on a newly Enacted market
    using newly Enacted Asset.
    """
    DepositAsset(
        partyId=context["traders"][1],
        pubKey=context["walletsPubKeys"][context["traders"][1]],
        assetId=context["AssetID_Enacted"],
        amount=1000,
    )
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=75,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["traders"][1],
                size=5,
                price=75,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
            )
            is not None
    )


@pytest.mark.asyncio
async def test_Trade_NewMarket_New_Asset(
        grpc_stub_trd_data,
        CheckOrderOnStream,
        wallet_create_auth,
        Limit_Order_Submit,
        CheckTrade,
        DepositAsset,
        context
):
    """
    A Limit Buy order has been submitted on a newly Enacted Market
    using newly Enacted Asset. Another Sell order generates a trade.
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    ruser_2 = await conftest.stringRand(10)
    pubKey_2 = wallet_create_auth(ruser_2, conftest.good_pass)
    DepositAsset(
        partyId=ruser_2,
        pubKey=pubKey_2,
        assetId=context["AssetID_Enacted"],
        amount=100000000,
    )
    tstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        trades_subscribe_req,
        context["MarketID_Enacted"],
        context["walletsPubKeys"][ruser],
        grpc_stub_trd_data,
    )
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=2000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    ord_id = CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=ruser,
        size=5,
        price=2000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert ord_id is not None
    Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=2000,
        side="Sell",
        trader=ruser_2,
        tforce="GTC",
    )
    assert CheckTrade(
        tstrm, bOrdId=ord_id, buyer=ruser, seller=ruser_2, price=2000, size=5
    )
    # time.sleep(2)
    # AssertMarkPrice(MarketID, '33')


@pytest.mark.asyncio
async def test_CancelOrder_NewMarket_New_Asset(
        CheckOrderOnStream,
        Limit_Order_Submit,
        wallet_create_auth,
        Cancel_Order,
        DepositAsset,
        context
):
    """
    A Limit order has been submitted and then Cancelled
    on a newly Enacted market using newly Enacted Asset.
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000000
    )
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=5,
        price=750,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    ordId = CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=ruser,
        size=5,
        price=750,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    Cancel_Order(market=context["MarketID_Enacted"], trader=ruser, orderId=ordId)
    assert CheckOrderOnStream(
        market=context["MarketID_Enacted"],
        trader=ruser,
        size=5,
        price=750,
        status="Cancelled",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
