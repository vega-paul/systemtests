import logging
import pytest
from CoreTesting.modules.govMod import governMod
from CoreTesting.modules.orderMod import ordersMod
from CoreTesting.modules.assetsMod import astsMod
from CoreTesting.modules.apiMod import apiMod
from CoreTesting.modules.utils import utils
from LNL.create_data_test import delegate_stake_to_nodes, get_minimum_stake_for_proposals, setup_stakeholders,\
    update_network_parameters, setup_reward_pool

traders = [0] * 10


@pytest.mark.full
@pytest.mark.commit
def test_multiple_assets_infrastructure_fees(
        context,
):
    """
        Tests that infarstructure fees are created and assigned for multiple markets/assets.
    """

    # Make sure we have rewards in the global pool
    setup_reward_pool(context)

    min_stake_for_proposals = get_minimum_stake_for_proposals()
    staking_profile = [{"stake": min_stake_for_proposals, "eth_account": 1},
                       {"stake": min_stake_for_proposals * 2, "eth_account": 2},
                       {"stake": min_stake_for_proposals * 3, "eth_account": 3},
                       {"stake": min_stake_for_proposals * 4, "eth_account": 4}
                       ]
    responses = setup_stakeholders(context, staking_profile)
    proposers = [r[0] for r in responses]
    # Update network proposals that we care about
    proposals = [{"proposer": proposers[0], "keyChange": "reward.staking.delegation.payoutDelay", "valChange": "1h",
                  "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
                 {"proposer": proposers[0], "keyChange": "market.fee.factors.infrastructureFee", "valChange": "0.5",
                  "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"}
                 ]
    update_network_parameters(context, proposals)
    utils.pause_until_new_epoch()  # ensures future proposals find stakeholders balances

    delegation_profile = [{'node': 0, 'trader': 0, 'vega_tokens': min_stake_for_proposals},
                          {'node': 1, 'trader': 1, 'vega_tokens': min_stake_for_proposals}]

    delegate_stake_to_nodes(context, delegation_profile, proposers)

    # Do some trading in multiple assets/markets to earn fees.
    logging.info('**Enacting Asset using VEGA staked wallets**')
    for i in range(5):
        assetname = f"My Asset {i}"
        logging.info(f"Creating new asset: {assetname}.")
        asset = governMod.NewAsset(context,
                                   proposer=context["stake_holders"][0],
                                   voter=context["stake_holders"][1],
                                   name=assetname,
                                   )
        assert asset
        logging.info('Created Asset %s' % asset)

        liqProvDict = dict()
        liqProvDict["provider"] = context["stake_holders"][0]
        liqProvDict["commitment"] = 390500
        liqProvDict["fee"] = "0.3"
        liqProvDict["bshape"] = [
            [2, "bestBidPrice", -1],
        ]
        liqProvDict["shape"] = [
            [13, "bestOfferPrice", 1],
        ]
        astsMod.DepositAsset(context,
                             partyId=context["stake_holders"][0],
                             pubKey=context["walletsPubKeys"][context["stake_holders"][0]],
                             assetId=asset,
                             amount=100000000)
        market = governMod.NewMarket(context,
                                     proposer=context["stake_holders"][0],
                                     voter=context["stake_holders"][1],
                                     assetId=asset, liqProv=liqProvDict)
        assert market
        logging.info('Enacted Market %s' % market)
        astsMod.DepositAsset(context,
                             partyId=context["traders"][0],
                             pubKey=context["walletsPubKeys"][context["traders"][0]],
                             assetId=asset,
                             amount=100000000)
        astsMod.DepositAsset(context,
                             partyId=context["traders"][1],
                             pubKey=context["walletsPubKeys"][context["traders"][1]],
                             assetId=asset,
                             amount=100000000)

        # Do some trading on the market so that infrastructure fees are owed.
        logging.info('EndOpenAuction')
        ordersMod.EndOpenAuction(context, market, traders, openBook=True)
        logging.info('EndAuction')
        ordersMod.EndAuction(context, market, traders, bestBid=50000, bestAsk=100100)
        ord_ref = ordersMod.Limit_Order_Submit(
            context,
            market=market,
            size=1,
            price=1300,
            side="Buy",
            trader=context["traders"][3],
            tforce="GTC",
        )
        # Delegated stake to nodes 1 and 2, check they earned infrastructure rewards.
        all_nodes = apiMod.get_node_details()
        for party in all_nodes:
            # Request rewards via node public key...
            rewards = apiMod.get_rewards(party.get("pubKey"))
            assert int(rewards[0].get("amount"))
