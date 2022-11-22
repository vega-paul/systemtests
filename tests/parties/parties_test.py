import logging
import pytest
from modules.acctsMod import accountsMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.govMod import governMod



@pytest.mark.full
def test_party_with_no_balance_no_transactions(context, market, proposer):
    """
    A party with no balance in any account must have their transactions rejected. (0049-TVAL-006)
    """
    # Grab a trader with no balance.
    trader = marketsTrading.traders(context, deposit=False, deposit_amount=0, asset_to_deposit=None, update_balance=False,
                               trader_type="no_balance")[0]
    accounts = accountsMod.get_api_accounts(party_id=context["pubkeys"][trader])["accounts"]
    assert len(accounts) == 0  # Check we got a party with no asset, like we asked.
    ordersMod.limit_order_submit(context,
                                 market,
                                 "Buy",
                                 "1000",
                                 trader,
                                 "GTC",
                                 confirm_status="Rejected",
                                 reason="ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE"
                                 )


@pytest.mark.full
def test_party_with_only_stake_no_balance(context, market, proposer):
    """
    Every party that deposits staked asset on Vega will have a stake linking created for that asset. (0013-ACCT-012)
    Only one staked asset balance exists per party per asset. (0013-ACCT-013)
    Multiple stake linkings can exist per party per asset. (0013-ACCT-014)
    The balance can only be delegated to Validators (0013-ACCT-015)
    The balance cannot be traded, or used as margin, or transferred, or withdrawn (0013-ACCT-016)
    Delegated stake remains in the trader's staking account (0013-ACCT-017)
    """
    governMod.param_change(context=context, keyChange="validators.epoch.length",
                           valChange="15s", reset_param=False)

    # Grab a trader with only stake BUT no balance.
    trader = networkMod.stakeholders(context=context, stakeholder_type="test_stakeholder", force_new=True,
                                    top_up_stake=False, deposit=False)

    accounts = accountsMod.get_api_accounts(party_id=trader[0][1])["accounts"]
    assert len(accounts) == 0  # Check we got a party with no asset.

    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    initial_stake_balance = int(stake["currentStakeAvailable"])
    assert initial_stake_balance > 0
    assert len(stake["stakeLinkings"]) == 1

    # Top up more stake for the stakeholder
    networkMod.set_stake_holder(context=context, no_tokens=5, eth_account=context["test_stakeholder"][0][2],
                                 pub_wallet=trader[0][1], already_scaled=False)

    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    updated_stake_balance = int(stake["currentStakeAvailable"])

    assert updated_stake_balance > initial_stake_balance
    assert len(stake["stakeLinkings"]) == 2

    # Check that the stakeholder hasn't got any accounts after the stake top up
    accounts = accountsMod.get_api_accounts(party_id=trader[0][1])["accounts"]
    assert len(accounts) == 0

    # Now that the stakeholder has got a stake balance BUT no accounts / asset balance ,
    # Try and place an order - should get rejected
    ordersMod.limit_order_submit(context,
                                 market,
                                 "Buy",
                                 "1000",
                                 trader[0][0],
                                 "GTC",
                                 confirm_status="Rejected",
                                 reason="ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE"
                                 )

    # Now delegate stake to a validator
    node_details = networkMod.get_node_details()
    n = node_details[0]
    n_id = n["id"]

    networkMod.Delegate_Submission(context=context, node_id=n_id, trader=trader[0][0], amount=updated_stake_balance)
    # Pause for an epoch for the delegations to be applied
    utils.pause_until_new_epoch(no_epochs=2)

    # Now retrieve the delegations for the epoch and assert the values
    stakeholder_delegations = networkMod.get_api_delegations(party=trader[0][1],
                                                         epoch_seq=networkMod.getEpochData().epoch.seq - 1, node_id=n_id)

    logging.info(f"Delegations is {stakeholder_delegations}")
    assert len(stakeholder_delegations) > 0
    assert stakeholder_delegations["delegations"][0]["party"] == trader[0][1]
    assert stakeholder_delegations["delegations"][0]["nodeId"] == n_id
    assert stakeholder_delegations["delegations"][0]["amount"] == str(updated_stake_balance)

    # Now that delegation is successful, check and ensure the stakeholders stake balance is intact
    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    assert int(stake["currentStakeAvailable"]) == updated_stake_balance

    # Now undelegate from the validator
    networkMod.undelegate_Submission(context=context, node_id=n_id, trader=trader[0][0],
                                      amount=str(updated_stake_balance))
    # Pause for an epoch for the undelegations to be applied
    utils.pause_until_new_epoch(no_epochs=2)

    # Now retrieve the delegations for the epoch and assert the values
    stakeholder_delegations = networkMod.get_api_delegations(party=trader[0][1],
                                                         epoch_seq=networkMod.getEpochData().epoch.seq - 1, node_id=n_id)
    assert len(stakeholder_delegations) > 0
    assert stakeholder_delegations["delegations"][0]["party"] == trader[0][1]
    assert stakeholder_delegations["delegations"][0]["nodeId"] == n_id
    assert stakeholder_delegations["delegations"][0]["amount"] == "0"

    # Now that undelegation is successful, check and ensure the stakeholders stake balance is intact
    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    assert int(stake["currentStakeAvailable"]) == updated_stake_balance

    logging.info(f"UN Delegations is {stakeholder_delegations}")

    # Now try and transfer some stake to a different ethereum account
    networkMod.transfer_stake_to_another_eth_account(context=context, party_id=trader[0][1], amount=5,
                                                      from_eth_account=context["test_stakeholder"][0][2])

    # Now that the transfer to another ethereum account is succesful,
    # check and ensure the total stakeholders stake balance is intact
    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    assert int(stake["currentStakeAvailable"]) == updated_stake_balance

    # Now try and remove the stake from the stakeholder - from initial eth account
    networkMod.remove_stake_from_bridge(context=context, party_id=trader[0][1],
                                         eth_account=context["test_stakeholder"][0][2])

    # Now try and remove the stake from the stakeholder - from the transferred to eth account
    networkMod.remove_stake_from_bridge(context=context, party_id=trader[0][1])

    # Pause for an epoch for the stake removal to be applied
    utils.pause_until_new_epoch(no_epochs=2)

    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    assert int(stake["currentStakeAvailable"]) == 0
    assert len(stake["stakeLinkings"]) == 4
