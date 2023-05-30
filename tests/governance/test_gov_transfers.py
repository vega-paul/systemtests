from modules.govMod.governMod import GovernanceTransfer
from settings import accTypeDict, gov_transfer_type_dict


def test_gov_transfer_recurring(context, proposer, asset):
    source_type = accTypeDict.get("Insurance")["Val"]
    transfer_type = gov_transfer_type_dict.get("Best_Effort")["Val"]
    source = None
    amount = 1
    fraction_of_balance = 0.1
    destination_type = accTypeDict.get("Reward")["Val"]
    destination = None
    one_off = None
    transfer_start_epoch = None
    transfer_end_epoch = None

    _transfer = GovernanceTransfer(
        context,
        proposer,
        source_type=source_type,
        source=source,
        transfer_type=transfer_type,
        amount=amount,
        asset=asset,
        fraction_of_balance=fraction_of_balance,
        destination_type=destination_type,
        destination=destination,
        one_off=one_off,
        transfer_start_epoch=transfer_start_epoch,
        transfer_end_epoch=transfer_end_epoch,
    )

    _transfer.propose(proposer)
