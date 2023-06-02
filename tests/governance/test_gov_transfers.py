import pytest

from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import GovernanceTransfer
from modules.networkMod import networkMod
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from modules.utils import utils
from settings import accTypeDict, gov_transfer_type_dict


@pytest.fixture(autouse=True)
def setup(context):
    governMod.market(context, create_new=True, prefix="governance_transfers")
    rewardMod.setup_rewards_trader()
    rewardMod.fund_global_reward_account(context=context, token_amount=100)

def get_account_balance(type, asset_id, account_id=None, trader=None):
    if type == "Reward":
        return int(rewardMod.get_api_asset_reward_pool(asset=asset_id))
    elif type == "Insurance":
        return int(accountsMod.get_market_accounts(market_id=account_id, acct_type="Insurance", asset_id=asset_id)[
            "balance"
        ])
    elif type == "General":
        return int(accountsMod.get_balances([trader], "General", asset_id))
    else:
        raise AssertionError(f"Invalid type {type}")


@pytest.mark.parametrize(
    "source_type, destination_type",
    [
        ("Reward", "General"),
        ("Reward", "Insurance"),
        ("Insurance", "General"),
        ("Insurance", "Reward"),
        ("Insurance", "Insurance"),
    ],
)
def test_gov_transfer_one_off(context, proposer, asset, source_type, destination_type):
    """
        transfer_amount = min(
        proposal.fraction_of_balance * source.balance,
        proposal.amount,
        NETWORK_MAX_AMOUNT,
        NETWORK_MAX_FRACTION * source.balance )

        "governance.proposal.transfer.maxAmount": "7000000000000000000000",
        "governance.proposal.transfer.maxFraction": "1",

    """


    transfer_type = gov_transfer_type_dict.get("Best_Effort")["Val"]

    if source_type == "Insurance":
        source = context["governance_transfers"]
    else:
        source = None

    if destination_type == "General":
        destination = utils.trader_lookup(proposer)
    elif destination_type == "Insurance":
        destination = context["governance_transfers"]
    else:
        destination = None

    transfer_asset = asset
    amount = 1

    scaled_amount = astsMod.scale_to_asset_decimal_places(asset=transfer_asset, amount=amount)

    fraction_of_balance = 0 # ensure proposal.amount is used

    minClose = networkMod.get_network_param("governance.proposal.transfer.minClose")
    minEnact = networkMod.get_network_param("governance.proposal.transfer.minEnact")
    source_type_name = accTypeDict.get(source_type)["Name"]
    destination_type_name = accTypeDict.get(destination_type)["Name"]

    # Store the balances before transfer
    pre_balance = get_account_balance(source_type, asset_id=transfer_asset, account_id=source, trader=proposer)

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type=source_type_name,
        source=source,
        transfer_type=transfer_type,
        amount=scaled_amount,
        asset=asset,
        fraction_of_balance=fraction_of_balance,
        destination_type=destination_type_name,
        destination=destination,
        already_scaled=True
    )
    _transfer.propose(proposer)
    assert _transfer.success
    transferMod.confirm_transfer(search_id=_transfer.id)

    # confirm balances received
    post_balance = get_account_balance(source_type, asset_id=transfer_asset, market_id=source, trader=proposer)
    expected_balance = pre_balance + amount
    assert post_balance == expected_balance
