import time
import grpc
from decimal import Decimal

import pytest
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToDict

import settings
from modules.apiMod import apiMod
from modules import exceptionHandler
from modules.assetsMod import astsMod
from modules.govMod.governMod import GovernanceTransfer
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from modules.utils import utils
from settings import *
from data_node.api.v2 import trading_data_pb2 as trd_v2

api = apiMod.get_api()


def list_accounts(asset_id=None, party_id=None, market_id=None, account_type=None):
    account_filter = trd_v2.AccountFilter()

    if asset_id is not None:
        account_filter.asset_id = asset_id
    if party_id is not None:
        account_filter.party_ids.append(party_id)
    if market_id is not None:
        account_filter.market_ids.append(market_id)
    if account_type is not None:
        account_filter.account_types.append(accTypeDict.get(account_type)["Val"])

    request = trd_v2.ListAccountsRequest(filter=account_filter)
    try:
        response = api.grpc_stub_trd_data_v2.ListAccounts(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e

    accounts = [edge.node for edge in response.accounts.edges]
    return accounts


def list_balance_changes(account_type=None, market_id=None, asset_id=None, party_id=None):
    """
    Get a list of the changes in account balances over a period of time.

    account_type - Restrict accounts to those connected to the type in this parameter.
    market_id - Restrict accounts to those connected to the given market.
    asset_id - Restrict accounts to those holding balances in ghe given asset ID.
    party_id - Restrict accounts to those owned by the given party.
    """
    account_filter = trd_v2.AccountFilter()

    if asset_id is not None:
        account_filter.asset_id = asset_id
    if party_id is not None:
        account_filter.party_ids.append(party_id)
    if market_id is not None:
        account_filter.market_ids.append(market_id)
    if account_type is not None:
        account_filter.account_types.append(accTypeDict.get(account_type)["Val"])

    request = trd_v2.ListBalanceChangesRequest(filter=account_filter)
    try:
        response = api.grpc_stub_trd_data_v2.ListBalanceChanges(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e

    changes = [edge.node for edge in response.balances.edges]
    return [MessageToDict(change) for change in changes]


def accounts_subscribe_req(market, pubKey, asset, type="General"):
    accounts_sub_req = trd_v2.ObserveAccountsRequest(market_id=market, party_id=pubKey, asset=asset)
    accounts_sub_req.type = accTypeDict.get(type)["Val"]

    return api.grpc_stub_trd_data_v2.ObserveAccounts(accounts_sub_req, timeout=12)


def transfers_subscribe_req():
    return api.grpc_stub_trd_data_v2.ObserveTransferResponses(Empty(), timeout=5)


def CheckBalTransfers(tstrm=None, txfrRef=None, asset=None, accType=None, bal=None):
    for tsub in tstrm:
        txfers = tsub.response.Transfers
        for txfer in txfers:
            # print(txfer)
            if txfer.reference == txferTypeDict.get(txfrRef)["Name"]:
                # print(txfer)
                balances = tsub.response.balances
                for balance in balances:
                    if balance.account.asset == asset:
                        if balance.account.type == accTypeDict.get(accType)["Val"]:
                            assert balance.balance == bal
                            return True
        return None


def GetAccBalance(context, market, trader, asset, type="General"):
    pubKey = context["pubkeys"][trader]
    logging.info(f"Retrieving account balance for {trader}: {pubKey}, {asset}, {type}")
    accs = accounts_subscribe_req(market, context["pubkeys"][trader], asset, type)
    try:
        for acc in accs:
            if acc.account.asset == asset and acc.account.type == type:
                return acc.account.balance
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return None
        raise


def get_balances(traders: list, type="General", asset=None, market=None):
    """Retrieves the asset balances for traders. Uses direct API calls in apiMod, where GetAccBalances uses
    subscribe requests. TODO: GetAccBalances Possibly doesn't even work.

    traders: list of 10 character long alphanumeric strings
    asset: asset id, 64 character long alphanumeric string, as returned by the context dictionary,
    """
    balances = []
    if asset:
        assert len(asset) == 64 and isinstance(asset, str), f"asset value: {asset}"
    for trader in traders:
        # Check calling code passed in a wallet id not a pubkey... then convert to pubkey, unless calling code is
        # asking for a "network" account.
        assert (len(trader) == 10 and isinstance(trader, str)) or (trader == "network"), f"trader value: {trader}"
        party_id = trader if trader == "network" else get_context()["pubkeys"][trader]
        trader_accounts = get_api_accounts(party_id=party_id, asset=asset, market=market, type=type)
        try:
            accounts = trader_accounts["accounts"]
            if len(accounts) == 0:
                logging.info(f"Found no account of that type for {trader=}")
                balances.append(0)
                continue
            balance = 0
            for acc in accounts:
                balance += int(acc["balance"])
            balances.append(balance)
        except KeyError:
            logging.info(f"Found no accounts of any type for {trader=}")
            balances.append(0)
            continue
    return balances


def get_cumulative_balance(trader, asset, types=None, markets=None):
    """Returns the total balance for the trader/asset combo, across the supplied account types and markets, or all
    account type/markets if not supplied."""
    logging.info(f"Returning cumulative balance for trader {trader}, asset {asset}, types {types}, markets {markets}")
    trader_accounts = get_api_accounts(party_id=get_context()["pubkeys"][trader], asset=asset)["accounts"]
    cumulative_balance = 0
    for account in trader_accounts:
        if (types is None or account["type"] in types) and (markets is None or account["market"] in markets):
            logging.info(f"Collecting account: {account} for cumulative total.")
            cumulative_balance += int(account["balance"])
    return cumulative_balance


def _balances_greater_than(balances, comparison_balances):
    return [a > b for a, b in zip(balances, comparison_balances)]


def _balances_equal_to(balances, comparison_balances):
    return [a == b for a, b in zip(balances, comparison_balances)]


def _balances_not_equal_to(balances, comparison_balances):
    return [a != b for a, b in zip(balances, comparison_balances)]


def _balances_less_than(balances, comparison_balances):
    return [a < b for a, b in zip(balances, comparison_balances)]


def _wait_for_balances_x(
    traders,
    comparison_balances,
    comparison_function,
    err_msg,
    type="General",
    asset=None,
    market=None,
    wait=10,
):
    """Helper function to implement that 'wait for' logic for various balance comparisons. Other functions should
    provide access to this indirectly, such as wait_for_balances_greater(...)"""
    assert len(traders) == len(comparison_balances)
    now = time.time()
    balances = None
    while now + wait > time.time():
        balances = get_balances(traders, type, asset, market)
        logging.info(f"Found balances: {balances}")
        results = comparison_function(balances, comparison_balances)
        if all(results):
            logging.info(f"Balance results: {balances}")
            return balances
        time.sleep(0.2)
    raise AssertionError(err_msg + f" {traders}, {balances}, {comparison_balances}")


def wait_for_balances_greater(
    traders,
    comparison_balances,
    type="General",
    asset=None,
    market=None,
    wait=10,
):
    return _wait_for_balances_x(
        traders,
        comparison_balances,
        _balances_greater_than,
        "Balances for traders not greater than comparison balances.",
        type=type,
        asset=asset,
        market=market,
        wait=wait,
    )


def wait_for_balances_not(
    traders,
    comparison_balances,
    type="General",
    asset=None,
    market=None,
    wait=5,
):
    return _wait_for_balances_x(
        traders,
        comparison_balances,
        _balances_not_equal_to,
        "Balances for traders not unequal to comparison balances.",
        type=type,
        asset=asset,
        market=market,
        wait=wait,
    )


def wait_for_balances_to_equal(
    traders,
    comparison_balances,
    type="General",
    asset=None,
    market=None,
    wait=5,
):
    return _wait_for_balances_x(
        traders,
        comparison_balances,
        _balances_equal_to,
        "Balances for traders not equal to comparison balances.",
        type=type,
        asset=asset,
        market=market,
        wait=wait,
    )


def wait_for_balances_less(
    traders,
    comparison_balances,
    type="General",
    asset=None,
    market=None,
    wait=5,
):
    return _wait_for_balances_x(
        traders,
        comparison_balances,
        _balances_less_than,
        "Balances for traders not less than to comparison balances.",
        type=type,
        asset=asset,
        market=market,
        wait=wait,
    )


def wait_for_balance_not(balance, trader, type="General", asset=None, market=None, wait=5):
    return wait_for_balances_not(
        [trader],
        [balance],
        type=type,
        asset=asset,
        market=market,
        wait=wait,
    )[0]


def check_account_balances(traders, start_balances, diff=None, wait=0, asset=None, type="General", market=None):
    """Checks that the second balances have been modified by the list of diffs."""
    new_balances = get_balances(traders, asset=asset, type=type, market=market)
    if diff is None:
        diff = [0] * len(start_balances)
    assert len(start_balances) == len(new_balances) == len(diff), (
        f"Expect same length for {start_balances}," f" {new_balances} and {diff}"
    )
    balance_decimal = [Decimal(bal) for bal in start_balances]
    diff_decimal = [Decimal(dif) for dif in diff]
    expected_balances = [b + d for b, d in zip(balance_decimal, diff_decimal)]
    logging.info(f"{traders=} {expected_balances} to equal {new_balances=}")
    now = time.time()
    c = 0
    while time.time() <= now + wait and expected_balances != new_balances:
        new_balances = get_balances(traders, asset=asset, type=type, market=market)
        if expected_balances == new_balances:
            return
        time.sleep(0.1)
        c += 1
        if c % 5 == 0:
            logging.info(f"Waiting for {expected_balances} to equal {new_balances}")
            actual_diffs = [d - b for b, d in zip(balance_decimal, new_balances)]
            logging.info(f"Actual diffs are {actual_diffs}")
    assert expected_balances == new_balances, f"{start_balances} did not equal {expected_balances}. Differences were "


def GetSubStreamAcc(stream, asset, acctype, bal):
    try:
        for acc in stream:
            # print(acc)
            if acc.account.asset == asset and acc.account.type == accTypeDict.get(acctype)["Val"]:
                if int(acc.account.balance) == int(bal):
                    # print("Balance matches for acc: ", acc)
                    return True
        return False
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            return None


def wait_for_asset_balance(
    account_type: str, asset_id: str, operator: str = "==", balance: int = 0, marketId=None, max_wait=10
):
    assert operator in ["==", "<", ">", "!=", "<=", ">="]
    checked = False
    start = time.time()
    while time.time() - start <= max_wait:
        accounts = list_accounts(asset_id, None, marketId, account_type)
        assert len(accounts) <= 1, f"multiple accounts found for {asset_id}/{marketId}/{account_type}"
        if len(accounts) == 1:
            node_balance = int(accounts[0].balance)
            if operator == "==":
                if node_balance == balance:
                    return node_balance
            if operator == "<":
                if node_balance < balance:
                    return node_balance
            if operator == ">":
                if node_balance > balance:
                    return node_balance
            if operator == ">=":
                if node_balance >= balance:
                    return node_balance
            if operator == "<=":
                if node_balance <= balance:
                    return node_balance
            if operator == "!=":
                if node_balance != balance:
                    return node_balance
        time.sleep(0.2)

    assert checked, f"Failed to find {marketId=} {account_type=} {operator=} {balance=}"


def wait_for_infra_acc_balance(asset: str, operator: str = "==", balance: int = 0, max_wait=10):
    assert operator in ["==", "<", ">", "!="]
    checked = False
    start = time.time()
    while time.time() - start <= max_wait:
        infra_balance = GetInfraAccountBal(assetId=asset)
        if operator == "==":
            if infra_balance == balance:
                return infra_balance
        if operator == "<":
            if infra_balance < balance:
                return infra_balance
        if operator == ">":
            if infra_balance > balance:
                return infra_balance
        if operator == "!=":
            if infra_balance != balance:
                return infra_balance
        time.sleep(0.2)

    assert checked, f"Failed to find Infra {operator=} {balance=}"


def GetMarketAcctBal(marketId, acctype, asset):
    accounts = list_accounts(asset, None, marketId, acctype)
    assert len(accounts) <= 1, f"multiple accounts found for {asset}/{marketId}/{acctype}"
    assert len(accounts) != 0, f"no account found for {asset}/{marketId}/{acctype}"
    return int(accounts[0].balance)


def get_market_accounts(market_id=None, acct_type=None, asset_id=None):
    accounts = list_accounts(asset_id, None, market_id, acct_type)

    if acct_type is None or asset_id is None:
        return [MessageToDict(account) for account in accounts]

    assert len(accounts) != 0, f"Account type: {acct_type} not found for market: {market_id}, asset: {asset_id}"
    if len(accounts) > 1:
        return [MessageToDict(a) for a in accounts]
    assert len(accounts) <= 1, f"multiple accounts found for {asset_id}/{market_id}/{acct_type}"
    return MessageToDict(accounts[0])


def GetPartyAccountBal(context, trader, accType, asset, marketId=None):
    assert asset is not None, f"Cannot search for balance and remove precision without asset"
    party_id = context["pubkeys"][trader]
    accounts = list_accounts(asset, party_id, marketId, accType)
    if len(accounts) == 0:
        return 0
    return int(accounts[0].balance)


def CheckTraderAcctBal(context, trader, asset, kind, balance):
    assert asset is not None, f"Cannot check balance without asset"
    party_id = context["pubkeys"][trader]
    accounts = list_accounts(asset, party_id, None, kind)
    assert len(accounts) <= 1, f"multiple accounts found for {trader}/{kind}/{asset}"
    assert len(accounts) != 0, f"accounts not found for {trader}/{kind}/{asset}"
    assert str(balance) == accounts[0].balance, f"Expected Balance for: {asset} : {balance}, Got: {accounts[0].balance}"


def GetInfraAccountBal(assetId, max_wait=5, expected_bal=None):
    start = time.time()
    balance = 0
    while time.time() - start <= max_wait:
        accounts = list_accounts(asset_id=assetId, account_type="Infra")
        assert len(accounts) <= 1, f"multiple infrastructure accounts found for {assetId}"
        if len(accounts) != 0:
            balance = accounts[0].balance
        if expected_bal is None:
            return int(balance)
        if int(expected_bal) == int(balance):
            return int(balance)
        time.sleep(0.2)
    if expected_bal is not None:
        raise AssertionError(f"Balance was not as expected in timeout: Found {balance}, expected {expected_bal}")
    assert False, "Failure - No Infrastructure acc for Asset: {}".format(assetId)


def WaitUpdatePartyAccountBal(context, party=None, accType=None, assetId=None, expbal=None, timeout=15):
    i = 0
    found_bal = False
    accbal = int((GetPartyAccountBal(context, party, accType, assetId)))
    now = time.time()
    while now + timeout >= time.time():
        accbal = GetPartyAccountBal(context, party, accType, assetId)
        if accbal == expbal:
            found_bal = True
            break
        if i % 3 == 0:
            logging.info(f"Checking party/asset balance found actual balance to be {accbal} for {party} {assetId}")
        time.sleep(0.1)
        i += 1
    if not found_bal:
        raise Exception(f"Expected balance was unverified for {accType=} acc bal: {accbal=}, Exp: {expbal=}")
    logging.info(f"Party/asset balance found actual balance to be {accbal} for {party} {assetId}")


def get_api_accounts(party_id=None, type=None, asset=None, market=None, epoch_safe=False):
    if epoch_safe:
        # If the calling code cares about rewards, we want to wait a couple blocks to give the network
        # time to sort itself out.
        epoch_data = networkMod.getEpochData()
        epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
        now = time.time()
        vegatime = networkMod.get_vega_time() / 1000000000
        logging.info(vegatime)
        logging.info(epoch_start)
        logging.info(vegatime - epoch_start)
        # Account balances take some time (blocks) to update rewards after an epoch.
        while vegatime - epoch_start < 2 and time.time() - now < 5:
            assert epoch_expiry - epoch_start >= 2.5, "Danger of infinite loop."
            logging.info(f"Waiting until vega reports we're > 2 seconds into current epoch. Current time: {vegatime}")
            time.sleep(0.2)
            vegatime = networkMod.get_vega_time() / 1000000000
        logging.info(f"Time since epoch start: {vegatime - epoch_start}")
        assert vegatime - epoch_start > 2, "Possibly not still making blocks?"

    accounts = list_accounts(asset, party_id, market, type)
    return {"accounts": [MessageToDict(account, including_default_value_fields=True) for account in accounts]}


def get_network_treasury(asset_id=None) -> int:
    """
    Returns network treasury account balance, default asset is VEGA
    """
    if asset_id is None:
        asset_id = networkMod.return_VEGA_asset_details()[1]
    accounts = list_accounts(asset_id=asset_id, account_type="Network_Treasury")
    assert len(accounts) == 1
    network_treasury_balance = accounts[0].balance
    logging.info(
        f"Asset Id: {asset_id=} ACCOUNT_TYPE_NETWORK_TREASURY account: {accounts=} balance: {network_treasury_balance=}"
    )
    return int(network_treasury_balance)


def get_global_insurance_account_balance(asset_id=None) -> int:
    """
    Return the global insurance account balance, default asset is VEGA
    """
    if asset_id is None:
        asset_id = networkMod.return_VEGA_asset_details()[1]
    accounts = list_accounts(asset_id=asset_id, account_type="Global_Insurance")
    assert len(accounts) == 1
    insurance_balance = accounts[0].balance
    logging.info(
        f"Asset Id: {asset_id=} ACCOUNT_TYPE_GLOBAL_INSURANCE account: {accounts=} balance: {insurance_balance=}"
    )
    return int(insurance_balance)


def list_ledger_entries(
    market_id=None, from_party_id=None, to_party_id=None, transfer_type=None, from_timestamp=None, to_timestamp=None
):
    """
    Get a list of ledger entries using the given filteres on to/from parties and transfer types.
    """
    date_range = trd_v2.DateRange()

    if from_timestamp:
        date_range.start_timestamp = int(from_timestamp)
    if to_timestamp:
        date_range.end_timestamp = int(to_timestamp)

    ledger_entries_filter = trd_v2.LedgerEntryFilter()
    if transfer_type:
        p_transfer_type = txferTypeDict[transfer_type]["Val"]
        ledger_entries_filter.transfer_types.append(p_transfer_type)

    if market_id:
        ledger_entries_filter.from_account_filter.market_ids.append(market_id)
        ledger_entries_filter.to_account_filter.market_ids.append(market_id)

    if from_party_id:
        ledger_entries_filter.from_account_filter.party_ids.append(from_party_id)
    if to_party_id:
        ledger_entries_filter.to_account_filter.party_ids.append(to_party_id)

    ledger_entries_filter.close_on_account_filters = True

    request = trd_v2.ListLedgerEntriesRequest(filter=ledger_entries_filter, date_range=date_range)
    logging.info(f"calling list ledger entries: {request}")
    try:
        response = api.grpc_stub_trd_data_v2.ListLedgerEntries(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e
    logging.info(f"found: {response}")
    entries = [edge.node for edge in response.ledger_entries.edges]
    return [MessageToDict(e) for e in entries]


def get_accounts_dict(party_id, asset_id):
    accounts = list_accounts(asset_id=asset_id, party_id=party_id)

    accounts_dict = {}
    for a in accounts:
        a_json = MessageToDict(a)
        user_type = [acc[0] for acc in settings.accTypeDict.items() if acc[1]["Name"] == a_json["type"]][0]
        accounts_dict[user_type] = int(a_json["balance"])
    return accounts_dict


def setup_multiple_network_treasury_accounts(asset_base=None, count=1):
    assets = []
    source_accounts = []
    if asset_base is None:
        asset_base = utils.stringRand(10)
    for tr in range(count):
        suffix = f"_{tr}"
        asset_id = astsMod.create_asset(settings.context, asset_name=asset_base + suffix)
        assets.append(asset_id)
        _, source_account = fund_network_treasury_by_transfer(asset_id=asset_id)
        source_accounts.append(source_account)
    return assets, source_accounts


def fund_network_treasury_by_transfer(asset_id, amount=50):
    logging.info(f"Funding network treasury {asset_id=}")
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=amount)
    treasury_balance = int(rewardMod.get_api_asset_network_treasury(asset_id=asset_id))
    source_account = None
    if treasury_balance < amount:
        asset_name = next(key for key, value in settings.context.items() if value == asset_id)
        source_account = marketsTrading.traders(
            settings.context,
            count=1,
            deposit=True,
            asset_to_deposit=asset_name,
            deposit_amount=100_000_000,
            trader_type="traders",
            new_trader_set=True,
        )[0]
        transfers = transferMod.Transfers(
            transfer_submitter=source_account,
            transfer_asset=asset_id,
            transfer_from_account_type="General",
            transfer_to_account=settings.VEGA_POOL_ADDR,
            transfer_to_account_type="Network_Treasury",
            transfer_amount=str(transfer_amount),
        )

        transfers.transfer_oneoff(confirm=True)

        treasury_balance = wait_for_asset_balance(
            asset_id=asset_id, account_type="Network_Treasury", balance=treasury_balance + transfer_amount
        )
    return treasury_balance, source_account


def fund_insurance_account_by_transfer(market, asset_id, amount=100):
    fund_network_treasury_by_transfer(asset_id, amount)

    logging.info(f"Funding market insurance pool {market=} {asset_id=}")
    insurance_account = get_market_accounts(market_id=market, acct_type="Insurance", asset_id=asset_id)
    insurance_pool_bal = int(insurance_account["balance"])
    if insurance_pool_bal < amount:
        _transfer = GovernanceTransfer(
            source_type="Network_Treasury",
            destination_type="Insurance",
            destination=market,
            asset_id=asset_id,
        )
        proposer = settings.context["valid_proposer"][0][0]
        _transfer.propose(proposer)
        _transfer.confirm_transfer_persisted()

        wait_for_asset_balance(marketId=market, account_type="Insurance", asset_id=asset_id, operator=">", balance=0)
        insurance_account = get_market_accounts(market_id=market, acct_type="Insurance", asset_id=asset_id)
        insurance_pool_bal = int(insurance_account["balance"])
        assert insurance_pool_bal > 0, f"Insurance balance for {market} is zero"
    logging.info(f"Market Insurance account {insurance_pool_bal} for {market}")
    return insurance_pool_bal


def fund_global_insurance_pool_account_by_transfer(asset_id, amount=100):
    fund_network_treasury_by_transfer(asset_id)
    global_bal = get_global_insurance_account_balance(asset_id)
    if global_bal < amount:
        _transfer = GovernanceTransfer(
            source_type="Network_Treasury",
            destination_type="Global_Insurance",
            asset_id=asset_id,
        )
        proposer = settings.context["valid_proposer"][0][0]
        _transfer.propose(proposer)
        _transfer.confirm_transfer_persisted()

        global_bal = wait_for_asset_balance(
            asset_id=asset_id,
            account_type="Global_Insurance",
            balance=amount,
            operator=">=",
        )
    return global_bal


def find_ledger_event(search_list: list, max_wait=10, expected=True):
    ledger_movements = utils.scan_events(
        busEventTypeDict.get("Txfer")["Name"], tmout=time.time() + max_wait, search_list=search_list, rows_reqd=1
    )
    if expected:
        assert len(ledger_movements) > 0


def get_asset_account_balance(account_type, asset_id=None, expected_value=None, wait=10) -> int:
    """Returns reward account balance for specified asset.
    If asset not specified, returns the balance for ERC20 Vega governance asset"""
    now = time.time()
    while time.time() <= now + wait:
        if asset_id is None:
            # Assume caller wants the Vega reward pool if unspecified
            asset_id = networkMod.return_VEGA_asset_details()[1]
        accounts = list_accounts(asset_id=asset_id, account_type=account_type)
        assert len(accounts) == 1
        asset_bal = accounts[0].balance
        logging.info(f"Asset Id: {asset_id=} account: {accounts=} balance: {asset_bal=}")
        if expected_value is None or expected_value == int(asset_bal):
            logging.info(f"return: {asset_bal}")
            return int(asset_bal)
        else:
            time.sleep(0.2)
            continue
    raise AssertionError(f"Did not find expected value for balance: {expected_value} instead found {asset_bal}")
