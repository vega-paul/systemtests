import json

import pytest
import logging
import time

from modules.apiMod.apiMod import get_api
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.teamsMod import teamsMod


api = get_api()


@pytest.fixture(autouse=True, scope="module")
def activity_streak_setup():
    # Set initial values for the test
    batch_params = utils.BatchProposals()
    batch_params.add_np("rewards.activityStreak.inactivityLimit", "2")
    batch_params.add_np("rewards.activityStreak.minQuantumOpenVolume", "1000")
    batch_params.add_np("rewards.activityStreak.minQuantumTradeVolume", "1000")
    batch_params.create_proposers(count=3)
    batch_params.submit()


@pytest.mark.full
@pytest.mark.activity_streak
def test_updated_network_parameters_used_when_distributing_or_vesting_rewards(context):
    """
    If any of the following network parameters are updated, the new values will be used when distributing or vesting rewards at the end of the current epoch:
        rewards.activityStreak.inactivityLimit (0086-ASPR-001)
        rewards.activityStreak.minQuantumOpenVolume (0086-ASPR-002)
        rewards.activityStreak.minQuantumTradeVolume (0086-ASPR-003)
    """
    # Set the length of an epoch to 10s for this test as we need time to scan for the activity streak events to
    # check them
    utils.reset_epoch(context, "10s")

    default_inactivity_limit = int(networkMod.return_network_param("rewards.activityStreak.inactivityLimit"))

    # First place a number of trades to qualify for an activity streak reward
    # Create some Traders with balances
    new_traders = marketsTrading.traders(context, count=2, new_trader_set=True, deposit=True)
    # Create the Market
    governMod.market(context=context, create_new=True)
    market_id = context["MarketID"]
    ordersMod.reset_market(context, market_id)

    tforce = "IOC"
    size = 1
    buyer = new_traders[0]
    seller = new_traders[1]
    price = 1000000

    # Make sure we start this at the start of a new epoch
    utils.pause_until_new_epoch()
    epoch_seq = networkMod.getEpochData().epoch.seq
    logging.info(f"TQ: Current epoch is {epoch_seq}")

    # Create liquidity for the test orders
    ordersMod.limit_order_submit(
        context,
        market=market_id,
        side="Sell",
        price=price,
        trader=seller,
        tforce="GTC",
        size=1000000,
    )

    # Place a trade
    ordersMod.market_order_submit(context, market=market_id, side="Buy", size=size, trader=buyer, tforce=tforce)

    party_id = context["pubkeys"][new_traders[0]]
    logging.info(f"TQ: Party ID is {party_id}")
    active_for = 1
    inactive_for = 1

    # At the end of the epoch, there will be a party activity streak event
    # with the rewards and vesting multipliers set for the party
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        active_for=active_for,
    )

    # Now close the position we just created
    ordersMod.market_order_submit(context, market=market_id, side="Sell", size=size, trader=buyer, tforce=tforce)

    active_for += 1

    while inactive_for <= default_inactivity_limit:
        epoch_seq = networkMod.getEpochData().epoch.seq
        utils.pause_until_new_epoch()
        if inactive_for < default_inactivity_limit:
            # At the end of the epoch, there will be another party activity streak event with
            # the party activity streak data
            teamsMod.validate_activity_streak_event(
                party_id,
                f"{epoch_seq}",
                active_for=active_for,
                inactive_for=inactive_for,
            )
        else:
            # In the next epoch, the amounts will be reset as the activity streak will have ended
            teamsMod.validate_activity_streak_event(
                party_id,
                f"{epoch_seq}",
                inactive_for=inactive_for,
            )

        active_for -= 1
        inactive_for += 1

    # Change the activity streak network parameter the new value should take effect at the
    # end of the current epoch
    governMod.param_change(context=context, keyChange="rewards.activityStreak.inactivityLimit", valChange=3)
    current_value = networkMod.return_network_param("rewards.activityStreak.inactivityLimit")

    # Wait for this epoch to end and make sure the above network param takes effect in the next epoch
    utils.pause_until_new_epoch()
    assert int(current_value) == inactive_for
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        inactive_for=inactive_for,
    )

    # Place more trades to qualify for the activity streak reward in this next epoch
    ordersMod.market_order_submit(context, market=market_id, side="Buy", trader=buyer, tforce=tforce)
    epoch_seq = networkMod.getEpochData().epoch.seq

    active_for = 1
    inactive_for = 0

    # At the end of the epoch, there will be a party activity streak event
    # with the rewards and vesting multipliers set for the party
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        active_for=active_for,
    )

    # Now close the position we just created
    ordersMod.market_order_submit(context, market=market_id, side="Sell", size=size, trader=buyer, tforce=tforce)

    active_for += 1

    while inactive_for <= default_inactivity_limit:
        epoch_seq = networkMod.getEpochData().epoch.seq
        utils.pause_until_new_epoch()
        if inactive_for < default_inactivity_limit:
            # At the end of the epoch, there will be another party activity streak event with
            # the party activity streak data
            teamsMod.validate_activity_streak_event(
                party_id,
                f"{epoch_seq}",
                active_for=active_for,
                inactive_for=inactive_for,
            )
        else:
            # In the next epoch, the amounts will be reset as the activity streak will have ended
            teamsMod.validate_activity_streak_event(
                party_id,
                f"{epoch_seq}",
                inactive_for=inactive_for,
            )
        active_for -= 1
        inactive_for += 1

    # Now once again , the party has lost its activity streak
    # Create a new trade to start the activity streak
    ordersMod.market_order_submit(context, market=market_id, side="Buy", trader=buyer, tforce=tforce)
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    active_for = 1
    inactive_for = 0
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        active_for=active_for,
        inactive_for=inactive_for,
    )

    # Then update the network param rewards.activityStreak.minQuantumOpenVolume, so the inactivity streak to kick in
    # The activeFor number starts go down and the inactiveFor count starts to increase
    network_param = "rewards.activityStreak.minQuantumOpenVolume"
    np_activity_streak_min_quantum_trader_vol = networkMod.return_network_param(network_param)
    governMod.param_change(context=context, keyChange=network_param, valChange="10000000", reset_param=False)
    current_value = networkMod.return_network_param(network_param)
    logging.info(f"Network parameter {network_param} is currently set to {current_value}")

    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    active_for -= 1
    inactive_for += 1
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        active_for=active_for,
        inactive_for=inactive_for,
    )

    # Update the rewards.activityStreak.minQuantumOpenVolume to back to where it was and the activeFor count starts to increase
    governMod.param_change(
        context=context, keyChange=network_param, valChange=np_activity_streak_min_quantum_trader_vol, reset_param=False
    )
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    active_for += 1
    inactive_for -= 1
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        active_for=active_for,
        inactive_for=inactive_for,
    )

    # Now close the position
    ordersMod.market_order_submit(context, market=market_id, side="Sell", size=size, trader=buyer, tforce=tforce)
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    active_for += 1
    inactive_for -= 1
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        active_for=active_for,
        inactive_for=inactive_for,
    )

    # Now update the network parameter rewards.activityStreak.minQuantumTradeVolume, so the inactivity streak to kick in
    # The activeFor number stays the same and the inactiveFor count starts to increase
    network_param = "rewards.activityStreak.minQuantumTradeVolume"
    governMod.param_change(context=context, keyChange=network_param, valChange="10000000", reset_param=False)
    ordersMod.market_order_submit(context, market=market_id, side="Buy", size=size, trader=buyer, tforce=tforce)
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    inactive_for += 1
    teamsMod.validate_activity_streak_event(
        party_id,
        f"{epoch_seq}",
        active_for=active_for,
        inactive_for=inactive_for,
    )
