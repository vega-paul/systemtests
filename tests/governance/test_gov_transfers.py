from modules.govMod import governMod


def test_gov_transfer(context, proposer):

    source_type = None
    transfer_type = None
    source = None
    amount = None
    asset = None
    fraction_of_balance = None
    destination_type = None
    destination= None
    one_off = None
    recurring = False


    _transfer = governMod.GovernanceTransfer(context, proposer,
                                             source_type=source_type,

                         source=source,
                         transfer_type=transfer_type,
                         amount=amount,
                         asset=asset,
                         fraction_of_balance=fraction_of_balance,
                         destination_type=destination_type,
                         destination=destination,
                         one_off=one_off,
                         recurring=recurring,
                           )

    _transfer.propose(proposer)

