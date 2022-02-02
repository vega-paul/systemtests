import logging
import pytest
from modules.govMod import governMod
from modules.smartContractsMod import stakingMod
from modules.orderMod import ordersMod
from modules.assetsMod import astsMod
from modules.apiMod import apiMod
from modules.utils import utils
from modules.lnlMod import lnlMod

from managers import layer

prep_data = layer.Prep_data()


@pytest.mark.skip(reason='To be covered in another test')
def test_multiple_assets_infrastructure_fees(
        context,
):
    """
        Tests that infrastructure fees are created and assigned for multiple markets/assets.
    """

    # Make sure we have rewards in the global pool
    lnlMod.setup_reward_pool(context)

    min_stake_for_proposals = lnlMod.get_minimum_stake_for_proposals()
    staking_profile = [{"stake": min_stake_for_proposals, "eth_account": 1},
                       {"stake": min_stake_for_proposals * 2, "eth_account": 2},
                       {"stake": min_stake_for_proposals * 3, "eth_account": 3},
                       {"stake": min_stake_for_proposals * 4, "eth_account": 4}
                       ]
    responses = stakingMod.setup_stakeholders(context, staking_profile)
    proposers = [r[0] for r in responses]
    # Update network proposals that we care about
    proposals = [{"proposer": proposers[0], "keyChange": "reward.staking.delegation.payoutDelay", "valChange": "1h",
                  "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
                 {"proposer": proposers[0], "keyChange": "market.fee.factors.infrastructureFee", "valChange": "0.5",
                  "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"}
                 ]
    lnlMod.update_network_parameters(context, proposals)
    utils.pause_until_new_epoch()  # ensures future proposals find stakeholders balances

    delegation_profile = [{'node': 0, 'trader': 0, 'vega_tokens': min_stake_for_proposals},
                          {'node': 1, 'trader': 1, 'vega_tokens': min_stake_for_proposals}]

    stakingMod.delegate_stake_to_nodes(context, delegation_profile, proposers)

    # Do some trading in multiple assets/markets to earn fees.
    logging.info('**Enacting Asset using VEGA staked wallets**')
    for i in range(5):
        assetname = f"My Asset {i}"
        logging.info(f"Creating new asset: {assetname}.")
        # Set up the stakeholders
        logging.info("Create asset - checking for stakeholders")
        stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
        available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                        force_new=False)
        logging.info("Create asset - stakeholders now available")
        proposer = available_stakeholders[0][0]
        voter = available_stakeholders[1][0]
        asset = governMod.NewAsset(context,
                                   proposer=proposer,
                                   voter=voter,
                                   name=assetname,
                                   )
        assert asset
        logging.info('Created Asset %s' % asset)

        liqProvDict = dict()
        liqProvDict["provider"] = context["valid_proposer"][0]
        liqProvDict["commitment"] = 390500
        liqProvDict["fee"] = "0.3"
        liqProvDict["bshape"] = [
            [2, "bestBidPrice", 1],
        ]
        liqProvDict["shape"] = [
            [13, "bestOfferPrice", 1],
        ]
        logging.info(f"Context = {context}")
        astsMod.DepositAsset(context,
                             partyId=proposer,
                             pubKey=context["walletsPubKeys"][proposer],
                             assetId=asset,
                             amount=100000000)
        market = governMod.NewMarket(context,
                                     proposer=proposer,
                                     voter=voter,
                                     assetId=asset, liqProv=liqProvDict)
        assert market
        logging.info('Enacted Market %s' % market)
        astsMod.DepositAsset(context,
                             partyId=proposer,
                             pubKey=context["walletsPubKeys"][proposer],
                             assetId=asset,
                             amount=100000000)
        astsMod.DepositAsset(context,
                             partyId=voter,
                             pubKey=context["walletsPubKeys"][voter],
                             assetId=asset,
                             amount=100000000)

        # Do some trading on the market so that infrastructure fees are owed.
        logging.info('EndAuctionPriceAndLiquidity')
        ordersMod.EndAuctionPriceAndLiquidity(context, market, openBook=True)
        logging.info('EndAuctionBidAsk')
        ordersMod.EndAuctionBidAsk(context, market, bestBid=50000, bestAsk=100100)
        ord_ref = ordersMod.Limit_Order_Submit(
            context,
            market=market,
            size=1,
            price=1300,
            side="Buy",
            trader=voter,
            tforce="GTC",
        )
        # Delegated stake to nodes 1 and 2, check they earned infrastructure rewards.
        all_nodes = apiMod.get_node_details()
        for party in all_nodes:
            # Request rewards via node public key...
            rewards = apiMod.get_rewards(party.get("pubKey"))
            assert int(rewards[0].get("amount"))
