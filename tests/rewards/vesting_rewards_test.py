from __future__ import annotations
from math import e

import time
from typing import Optional
import pytest

from modules.orderMod import ordersMod

from modules.marketTrad import marketsTrading
from modules.transferMod import transferMod
from modules.govMod import governMod
from modules.utils import utils
from settings import *
from modules.orderMod.ordersMod import limit_order_submit

from dataclasses import dataclass
from modules.apiMod.apiMod import get_api

api = get_api()


@dataclass
class RewardInfo:
    vesting: int
    vested: int
    prev: Optional[RewardInfo]

    @property
    def vested_this_epoch(self) -> int:
        if self.prev is None:
            return self.vested
        else:
            return self.vested - self.prev.vested

    @property
    def factor(self) -> float:
        if self.prev is None:
            return self.vested_this_epoch / self.total
        else:
            return self.vested_this_epoch / self.prev.vesting

    @property
    def total(self) -> int:
        return self.vesting + self.vested


def account_events(context, trader, type):
    search_list = [context["pubkeys"][trader], accTypeDict.get(type)["Name"], context["AssetID"]]

    events = utils.scan_events(
        busEventTypeDict.get("Account")["Name"],
        tmout=time.time() + 10,
        search_list=search_list,
    )
    return [json.loads(event) for event in events]


@pytest.mark.full
@pytest.mark.trading_rewards
def test_reward_vesting_network_params(context, market, asset, check_epoch_30s):
    """
    Checks that changing network parameters relating to reward vesting works as expected

    When rewards.vesting.baseTransfer is updated, the new value should be applied to rewards vesting at the end of the current epoch.
    0085-RVST-001

    When rewards.vesting.minimumTransfer is updated, the new value should be applied to rewards vesting at the end of the current epoch.
    0085-RVST-002

    When rewards.vesting.rewardPayoutTiers is updated, the new value should be applied when distributing rewards at the end of the current epoch.
    0085-RVST-003
    """
    batch = utils.BatchProposals()
    batch.add_np("rewards.vesting.baseRate", "0.01")
    batch.add_np("rewards.vesting.minimumTransfer", "0.01")
    batch.add_np(
        "rewards.vesting.benefitTiers",
        """{"tiers": [{"minimum_quantum_balance": "1000", "reward_multiplier": "1.05"}]}""",
    )
    batch.create_proposers(3)
    batch.submit()

    utils.pause_until_new_epoch()

    # First create traders for the trading rewards to be paid out to
    new_traders = marketsTrading.traders(context, count=4, new_trader_set=True, deposit=True)
    buyer1, seller1 = new_traders[0], new_traders[1]
    buyer2, seller2 = new_traders[2], new_traders[3]

    # And one to top up the reward accounts
    context["transfer_submitter"] = marketsTrading.traders(
        context, count=1, deposit=True, update_balance=True, trader_type="transfer_submitters"
    )[0]

    # Make some reccuring transfers that top up all the various reward accounts
    transfers = []
    for account_type in ["Reward_MakerPaidFees", "Reward_MakerReceivedFees", "Reward_LPFees", "Reward_MarketProposer"]:
        transfer = transferMod.Transfers(
            transfer_to_account="0000000000000000000000000000000000000000000000000000000000000000",
            transfer_to_account_type=account_type,
            transfer_amount=100,
            recurring=True,
        )
        transfer.transfer_to_reward_account([market])
        transfers.append(transfer)

    # Make a trade to generate some trading rewards
    ordersMod.limit_order_submit(context, market, "Buy", 960, buyer1, "GTC", 10)
    ordersMod.limit_order_submit(context, market, "Sell", 960, seller1, "GTC", 10, confirm_datanode=True)
    utils.pause_until_new_epoch()

    # Double the rewards for buyer1 because he has some vested stuff already!
    governMod.param_change(
        context,
        "rewards.vesting.benefitTiers",
        """{"tiers": [{"minimum_quantum_balance": "1", "reward_multiplier": "2"}]}""",
    )

    # We need to do some more trades to generate more rewards
    # We make two sets this time so we can see the distribution; otherwise buyer1 will get 100%
    # whatever reward_multiplier is set to
    ordersMod.limit_order_submit(context, market, "Buy", 960, buyer1, "GTC", 10)
    ordersMod.limit_order_submit(context, market, "Sell", 960, seller1, "GTC", 10, confirm_datanode=True)
    ordersMod.limit_order_submit(context, market, "Buy", 960, buyer2, "GTC", 10)
    ordersMod.limit_order_submit(context, market, "Sell", 960, seller2, "GTC", 10, confirm_datanode=True)
    utils.pause_until_new_epoch()

    # Previously with a base rate of 0.01, then 1% vests each epoch;
    # If we make the base rate very low and set an obvious miniumum transfer amount we should observe it
    governMod.param_change(context, "rewards.vesting.baseRate", "0.0000001")
    governMod.param_change(context, "rewards.vesting.minimumTransfer", "4")
    utils.pause_until_new_epoch()

    # Fish out changes in the vesting/vested reward accounts of our buyer
    vesting_events = account_events(context, buyer1, "Vesting")
    vested_events = account_events(context, buyer1, "Vested")

    reward_balances: dict[int, RewardInfo] = {}
    for event in vesting_events:
        epoch = int(utils.get_epoch_data_for_event(event, 30).seq)
        reward_balances.setdefault(epoch, RewardInfo(0, 0, None))
        reward_balances[epoch].vesting = int(event["account"]["balance"])

    for event in vested_events:
        epoch = int(utils.get_epoch_data_for_event(event, 30).seq)
        reward_balances.setdefault(epoch, RewardInfo(0, 0, None))
        reward_balances[epoch].vested = int(event["account"]["balance"])

    start_epoch = None
    prev_epoch = None
    for epoch in sorted(reward_balances.keys()):
        bal = reward_balances[epoch]
        if prev_epoch is None:
            start_epoch = epoch
        else:
            prev_bal = reward_balances[prev_epoch]
            bal.prev = prev_bal
        prev_epoch = epoch

    # So initally we should have got 100% of the reward pool (100 quantums of 10e18)
    # as buyer1 was the only player. They should be vesting at 1% per epoch by default.
    assert reward_balances[start_epoch].total == 100000000000000000000
    assert str(reward_balances[start_epoch].factor) == "0.01"
    # Next epoch there are two traders, but with a reward multiplier of 2 thanks to
    # our network parameter change, buyer1 we should get 66% of that rather than 50%
    assert reward_balances[start_epoch + 1].total == 166666666666666670000
    # Next epoch our network parameter change should change so that we get a minimum amount
    # of 4 quantums instead of a factor
    assert reward_balances[start_epoch + 2].vested_this_epoch == 4000000000000000000
