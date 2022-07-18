import calendar
import time

import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from tests import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import binascii
from modules.walletMod import walletsMod
from modules.utils import utils
from modules.smartContractsMod import contractMod
from modules.apiMod import apiMod
from modules.marketTrad import marketsTrading
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import *
import os

_executor = ThreadPoolExecutor(2)
traders = []
# for n in range(3):
#     traders.append(utils.stringRand(10))



def get_test_asset_id(context, state):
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
        "AssetID": None,
        "AssetID_Declined": None,
        "AssetID_Open": None,
        "AssetID_Passed": None,
        "AssetID_Rejected": None,
        "MarketID": None,
        "ProposalID_Enacted": None,
    }



@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module", autouse=True)
def setup_BuiltIn_Asset_Market_Proposal(
context
):
    tradersDict = {}
    for trader in traders:
        pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
        tradersDict[trader] = pubKey



    # ENACTED Asset
    logging.info('Create and Enact Asset using VEGA staked wallets')
    context["AssetID"] = governMod.NewAsset(context, context["valid_proposer"][0], context["valid_proposer"][1])

    for trader in traders:
        if trader not in tradersDict:
            pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey

    logging.info('Deposit Asset balances for each trader')
    astsMod.deposit_asset(context, t_dict=tradersDict, asset_id=context["AssetID"], amount=1000000)
    logging.info('Deposit Asset balance for staked wallets')
    astsMod.deposit_asset(context,
                          trader_id=context["valid_proposer"][0], pubKey=context["walletsPubKeys"][context["valid_proposer"][0]],
                          asset_id=context["AssetID"], amount=90000000
                          )
    astsMod.deposit_asset(context,
                          trader_id=context["valid_proposer"][1], pubKey=context["walletsPubKeys"][context["valid_proposer"][1]],
                          asset_id=context["AssetID"], amount=90000000
                          )

    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -1],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 1],
    ]
    # DECLINED
    # context["AssetID_Declined"] = governMod.NewAsset(context,
    #     context["valid_proposer"][0],
    #     =context["valid_proposer"][1],
    #     voteVal="N",
    #     state="Declined"
    # )
    #
    # # PASSED
    # pytest.AssetID_Passed = governMod.NewAsset(context,
    #     context["valid_proposer"][0],
    #     =context["valid_proposer"][1],
    #     enactTimeOffset=35000,
    #     voteVal="Y",
    #     state="Passed"
    # )
    # pytest.debug = "Y"
    # context["AssetID_Open"] = governMod.NewAsset(context,
    #     context["valid_proposer"][0],
    #     =context["valid_proposer"][1],
    #     closeTimeOffset=35000,
    #     enactTimeOffset=36000,
    #     voteVal="Y",
    #     state="Open",
    # )
    context["MarketID"] = governMod.NewMarket(context,
        context["valid_proposer"][0],
        context["valid_proposer"][1],
        assetId=context["AssetID"],
        ravp=0.01,
        sgm=0.09,
        mu=0.1,
        liqProv=liqProvDict,
    )
    ordersMod.submit_orders_to_add_price_liquidity(context, context["MarketID"], traders)



def test_NewAssetProposalNoGovTokens(
context
):
    """
    New Asset Proposal has been submitted by the party
    that has 0 VEGA Tokens. Proposal is not created.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey

    ref = utils.stringRand(15)
    governMod.NewBuiltInAsset_Proposal_Chain_Submission(
        context,
        trader=ruser,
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
    governMod.NoProposalByRef(ref)


def test_Deposit_BuiltIn_Asset(context):
    """
    Deposit funds of the newly created (Enacted) Asset
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    logging.info("Step1. Deposit 200 for the Enacted Asset - GTK")
    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=200
                          )


def test_Deposit_BuiltIn_Asset_NegAmt(context):
    """
    Deposit negative amount funds of the newly created (Enacted) Asset
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    response = astsMod.deposit_asset(context,
                                     trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount="-200", invalidDeposit=True
                                     )
    assert '{"error":"amount request exceed maximal amount of 100000000"}' in response


def test_Deposit_BuiltIn_AmtGreatMaxDep(context):
    """
    Deposit funds greater than maxDeposit the newly created (Enacted) Asset
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    response = astsMod.deposit_asset(context,
                                     trader_id=ruser,
                                     pubKey=pubKey,
                                     asset_id=context["AssetID"],
                                     amount=100000001,
                                     )
    assert "amount request exceed maximal amount of" in response


def test_Deposit_NotEnactedAsset(context):
    """
    User tries to deposit the Declined, Open, Passed Asset.
    Asset deposit is Rejected with Invalid Asset message.
    """
    ref = utils.stringRand(15)
    print(ref)
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    for assetidState in ["Declined", "Passed", "Open"]:
        assetid = get_test_asset_id(assetidState)

        context["walletsPubKeys"][ruser] = pubKey
        response = astsMod.deposit_asset(context,
                                         trader_id=ruser,
                                         pubKey=pubKey,
                                         asset_id=assetid,
                                         amount=100,
                                         )
        assert "asset was not found" in response


def test_Deposit_InvalidAssetId(
context
):
    """
    BuiltInAsset - Fail to Deposit funds with Invalid Asset Id
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    response = astsMod.deposit_asset(context,
                                     trader_id=ruser,
                                     pubKey=pubKey,
                                     asset_id=binascii.b2a_hex(os.urandom(64)).decode("ascii"),
                                     amount=100,
                                     )
    assert "asset was not found" in response


@pytest.mark.skip("impacted by staking")

def test_Withdraw_VOTE_BuiltIn_Asset(
context
):
    """
    Withdraw funds of the VOTE Asset
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    accs = conftest.acc_sub(
        "!",
        context["walletsPubKeys"][ruser],
        "VOTE",
        "General")
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id="VOTE", amount=100)
    assert (
       accountsMod.GetSubStreamAcc(accs, "VOTE", "General", 100) is True
    ), "General acc bal for asset VOTE not set to 100"
    astsMod.WithdrawAsset(context, trader=ruser, assetId="VOTE", amount=100)
    assert (
       accountsMod.GetSubStreamAcc(accs, "VOTE", "General", 0) is True
    ), "General acc bal for asset: VOTE not set to 0"


def test_Withdraw_NoFundsBuiltIn_Asset(
context
):
    """
    Fail to withdraw funds of the random BuiltIn Asset where
    account balance is 0.
    """
    ruser = utils.stringRand(10)
    assetId = astsMod.GetRandomBuiltInAssetId()
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.WithdrawAsset(context, trader=ruser, assetId=assetId, amount=100, invalidWithdraw=True)
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", assetId) is None



def test_Withdraw_InvalidAssetId(context):
    """
    BuiltInAsset - Fail to Withdraw funds with Invalid Asset Id
    """

    ebus = utils.scan_events([conftest.busEventTypeDict.get("TxErrEvent")["Val"]], tmout=30)

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.ExceptionWithdrawAsset(
        context,
        trader=ruser,
        assetId=binascii.b2a_hex(os.urandom(64)).decode("ascii"),
        amount=100,
    )
    evts = marketsTrading.EBusGetAllEvents(ebus)
    return


def test_Withdraw_Max_BuiltInAsset(
    context
):
    """
    Deposit and Withdraw max amounts from the Enacted asset
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)

    accs = conftest.acc_sub(
        "!",
        pubKey,
        context["AssetID"],
        "General")

    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=100000000
                          )
    assert (
       accountsMod.GetSubStreamAcc(accs, context["AssetID"], "General", 100000000) is True
    ), "General acc bal for asset: {} party: {} not set to 100000000".format(
        context["AssetID"], pubKey
    )
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID"], amount=100000000)
    assert (
       accountsMod.GetSubStreamAcc(accs, context["AssetID"], "General", 0) is True
    ), "General acc bal for asset: {} not set to 0".format(context["AssetID"])



def test_Withdraw_GtThanMax_BuiltInAsset(
context
):
    """
    Deposit max amounts for the Enacted asset.
    Withdraw maxamount + 1 for the same asset.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    print(pubKey)

    ebus = utils.scan_events(conftest.busEventTypeDict.get("TxErrEvent")["Val"], tmout=30)

    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=100000000
                          )
    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID"], amount=100000001)
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID"]) == "100000000"
    evts = marketsTrading.EBusGetAllEvents(ebus)
    return


def test_Withdraw_NegativeAmt(
context
):
    """
    BuiltInAsset - Fail to Withdraw funds with Invalid Amount
    """
    assetId = astsMod.GetRandomBuiltInAssetId()
    ruser = utils.stringRand(10)
    pubkey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubkey
    resp = astsMod.ExceptionWithdrawAsset(context, trader=ruser, assetId=assetId, amount="-100")
    assert resp == '{"withdraw_submission.amount": ["is required"]}'




def test_Withdraw_Declined_BuiltIn(
context
):
    """
    Proposal for the Asset is Declined.
    User attempts to Withdraw asset and it fails.
    """

    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.WithdrawAsset(context,
        trader=ruser, assetId=context["AssetID_Declined"], amount=100, invalidWithdraw=True
    )
    assert (
        accountsMod.GetAccBalance(context, market="!", trader=ruser, asset=context["AssetID_Declined"]) is None
    )



def test_Withdraws_Passed_Builtin(
context
):
    """
    Withdraw funds of the newly created Asset
    that is in state Passed. Funds cannot be withdrawn.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(traders[2], good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.WithdrawAsset(context,
        trader=ruser, assetId=context["AssetID_Passed"], amount=100, invalidWithdraw=True
    )
    assert accountsMod.GetAccBalance(context, market="!", trader=ruser, asset=context["AssetID_Passed"]) is None


def test_Withdraws_Open_Builtin(context):
    """
    Deposit funds of the newly created Asset
    that is in state Open. Funds cannot be withdrawn.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(traders[2], good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    astsMod.WithdrawAsset(context,
        trader=ruser, assetId=context["AssetID_Open"], amount=100, invalidWithdraw=True
    )
    assert accountsMod.GetAccBalance(context, market="!", trader=ruser, asset=context["AssetID_Open"]) is None


def test_ProposeBuiltIn_Asset_NoSymbol(
context
):
    """
    Reject Proposal for BuiltinAsset with no Symbol.
    """
    governMod.Exception_NewBuiltInAsset_Proposal(
        context,
        trader=context["valid_proposer"][0],
        ref=utils.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        name="George Token 2",
        totalSupply="1000000000",
        decimals=5,
        maxDeposit=1000,
    )


def test_ProposeBuiltIn_Asset_NoName(context):
    """
    Reject Proposal for BuiltinAsset with no Name.
    """

    governMod.Exception_NewBuiltInAsset_Proposal(
        context,
        trader=context["valid_proposer"][0],
        ref=utils.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABC",
        totalSupply="1000000000",
        decimals=5,
        maxDeposit=1000,
    )


def test_ProposeBuiltIn_Asset_NoTotalSupply(context):
    """
    Reject Proposal for BuiltinAsset with no TotalSupply
    """
    governMod.Exception_NewBuiltInAsset_Proposal(
        context,
        trader=context["valid_proposer"][0],
        ref=utils.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABC",
        name="George Token 3",
        decimals=5,
        maxDeposit=1000,
    )


def test_ProposeBuiltIn_Asset_NoDecimals(context):
    """
    Reject Proposal for BuiltinAsset with no Decimals
    """

    governMod.Exception_NewBuiltInAsset_Proposal(
        context,
        trader=context["valid_proposer"][0],
        ref=utils.stringRand(15),
        errMsg="failed to prepare a proposal",
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym="ABC",
        name="George Token 3",
        totalSupply="1000000000",
        maxDeposit=1000,
    )


def test_ProposeBuiltIn_NegativeDecimals(context):
    """
    Reject Proposal for BuiltinAsset where Decimals is Negative
    """

    governMod.Exception_NewBuiltInAsset_Proposal(
        context,
        trader=context["valid_proposer"][0],
        ref=utils.stringRand(15),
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


def test_ProposeBuiltIn_MaxFaucetAmtZero(context):
    """
    Reject Proposal for BuiltinAsset where maxFaucetAmountMint is 0
    """

    governMod.Exception_NewBuiltInAsset_Proposal(context,
        trader=context["valid_proposer"][0],
        ref=utils.stringRand(15),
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

def test_ProposeBuiltInAssetAlreadyEnacted(
context
):
    """
    Reject Proposal for BuiltinAsset which is identical
    to one that is already Enacted.
    """
    ref = utils.stringRand(15)
    print(ref)
    sym = "GTK"
    closing_timestamp=calendar.timegm(time.gmtime())
    governMod.NewBuiltInAsset_Proposal_Chain_Submission(
        context,
        trader=context["valid_proposer"][0],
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
    vstrm = conftest.party_votes_sub(
        context["walletsPubKeys"][context["valid_proposer"][1]]
    )
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][1], propID=prop_id, voteYN="Y", vote_closure_time=closing_timestamp + 30)
    assert governMod.FindProposalVoteOnStream(context, vstrm, trader=context["valid_proposer"][1], propID=prop_id, voteYN="Y")



def test_CloseLessThanValidTimestamp(context):
    """
    Create new builtin Asset in which
    closingTimestamp is less than
    validation timestamp. Asset
    proposal is rejected.
    """
    ref = utils.stringRand(15)
    print(ref)
    sym = "GTG"

    governMod.Exception_NewBuiltInAsset_Proposal(
        context,
        trader=context["valid_proposer"][0],
        ref=utils.stringRand(15),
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



def test_ProposeMarket_InvalidAsset(
context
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
    ref = utils.stringRand(15)
    print(ref)
    for assetidState in ["Declined", "Passed", "Open"]:
        assetid = get_test_asset_id(context, assetidState)
        governMod.NewMarket_Proposal_Chain_Submission(
            context,
            trader=context["valid_proposer"][0],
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
            governMod.CheckFinalProposalState(
                context,
                ref=ref,
                state="Rejected",
                partyId=context["valid_proposer"][0],
                rejectReason="InvalidAsset",
            )
            is not None
        )


def test_SubmitOrder_NewMarket_New_Asset(
context
):
    """
    A Limit order has been submitted on a newly Enacted market
    using newly Enacted Asset.
    """
    astsMod.deposit_asset(context,
                          trader_id=traders[1],
                          pubKey=context["walletsPubKeys"][traders[1]],
                          asset_id=context["AssetID"],
                          amount=1000,
                          )
    ord_ref_1 = ordersMod.limit_order_submit(context,
        market=context["MarketID"],
        size=5,
        price=75,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(context,
            market=context["MarketID"],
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



def test_Trade_NewMarket_New_Asset(
context
):
    """
    A Limit Buy order has been submitted on a newly Enacted Market
    using newly Enacted Asset. Another Sell order generates a trade.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=100000000
                          )
    ruser_2 = utils.stringRand(10)
    pubKey_2  = walletsMod.wallet_create_auth(ruser_2, good_pass)
    astsMod.deposit_asset(context,
                          trader_id=ruser_2,
                          pubKey=pubKey_2,
                          asset_id=context["AssetID"],
                          amount=100000000,
                          )
    tstrm = conftest.trades_subscribe_req(
        context["MarketID"],
        context["walletsPubKeys"][ruser],
    )
    ord_ref_1 = ordersMod.limit_order_submit(context,
        market=context["MarketID"],
        size=5,
        price=2000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(context,
        market=context["MarketID"],
        trader=ruser,
        size=5,
        price=2000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert ord_id is not None
    ordersMod.limit_order_submit(context,
        market=context["MarketID"],
        size=5,
        price=2000,
        side="Sell",
        trader=ruser_2,
        tforce="GTC",
    )
    assert marketsTrading.CheckTrade(
        context, tstrm, bOrdId=ord_id, buyer=ruser, seller=ruser_2, price=2000, size=5
    )
    # time.sleep(2)
    # AssertMarkPrice(MarketID, '33')


def test_CancelOrder_NewMarket_New_Asset(
context
):
    """
    A Limit order has been submitted and then Cancelled
    on a newly Enacted market using newly Enacted Asset.
    """
    ruser = utils.stringRand(10)
    pubKey  = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=1000000
                          )
    ord_ref_1 = ordersMod.limit_order_submit(context,
        market=context["MarketID"],
        size=5,
        price=750,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    ordId = ordersMod.find_and_verify_order_event(context,
        market=context["MarketID"],
        trader=ruser,
        size=5,
        price=750,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context,market=context["MarketID"], trader=ruser, orderId=ordId)
    assert ordersMod.find_and_verify_order_event(context,
        market=context["MarketID"],
        trader=ruser,
        size=5,
        price=750,
        status="Cancelled",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
    )