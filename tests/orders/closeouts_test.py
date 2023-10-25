import pytest

from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.rewardMod import rewardMod
import logging

from modules.utils import utils


@pytest.mark.insurance_fund
@pytest.mark.full
def test_insurance_pool_behaviour_on_market_settlement(context, proposer):
    """

    When the market enters transitions from "trading terminated state" to "settled" state (see [market lifecyle](0043-MKTL-market_lifecycle.md)),
    the insurance pool account has its balance[redistributed](./0015-INSR-market_insurance_pool_collateral.md) to the on-chain treasury
    for the settlement asset of the market and other insurance pools using the same asset.

    Will setup 4 markets with same asset/oracle all at different states
    Create insurance balance for  market1 e.g 88
    Terminate/Settle market1
    Check insurance pool balance for market1 is 0
    Check insuruance pool balance for market2, 3 and 4 is 22, 22, 22
    Check treasury balance is 22

    Covers AC: 0015-INSR-002
    """
    asset_name = f"closeout_asset_{utils.stringRand(10)}"
    assetId = astsMod.create_asset(context=context, asset_name=asset_name)

    # market2 - Active state
    market2 = governMod.Market(context, proposer=proposer, assetId=assetId)
    market2.propose(proposer)

    ordersMod.reset_market(context, market2.id, asset_to_use=asset_name)

    # market 3 - terminated state
    market3 = governMod.Market(context, proposer=proposer, assetId=assetId)
    market3.propose(proposer)
    ordersMod.reset_market(context, market3.id, asset_to_use=asset_name)
    market3.data_sources.send_message({market3.data_sources.term_key_name: "True"})

    # market4 - pending state
    market4 = governMod.Market(context, proposer=proposer, assetId=assetId)
    market4.propose(proposer)

    # create another market with same settlement asset and fund the insurance pool
    # this market will reach settled state
    market1 = governMod.Market(context, proposer=proposer, assetId=assetId)
    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id, asset_to_use=asset_name)
    market1_insurance_pool_balance = accountsMod.fund_insurance_account_by_transfer(market1.id, assetId)
    logging.info(f"insurance Pool balance before market terminated: {market1_insurance_pool_balance}")

    pre_termination_balance = rewardMod.get_api_asset_reward_pool(assetId)
    logging.info(f"treasury balance before market terminated: {pre_termination_balance}")

    # terminate market1
    market1.data_sources.send_message({market1.data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(market1.id)
    market1.data_sources.send_settlement_data(1)
    marketsTrading.wait_for_market_settled(market1.id)

    market1_insurance = accountsMod.wait_for_asset_balance(
        account_type="Insurance", asset_id=assetId, marketId=market1.id
    )
    assert int(market1_insurance) == 0, f"Settled market insurance pool contains tokens?"

    # work out distribution
    no_of_markets_receiving_dist = 4
    market_share = market1_insurance_pool_balance / no_of_markets_receiving_dist
    logging.info(f"Distributing market share of insurance pool {no_of_markets_receiving_dist=} {market_share=}")

    market2_insurance = int(
        accountsMod.get_market_accounts(market_id=market2.id, acct_type="Insurance", asset_id=assetId)["balance"]
    )
    market3_insurance = int(
        accountsMod.get_market_accounts(market_id=market3.id, acct_type="Insurance", asset_id=assetId)["balance"]
    )
    market4_insurance = int(
        accountsMod.get_market_accounts(market_id=market4.id, acct_type="Insurance", asset_id=assetId)["balance"]
    )
    global_insurance_balance = accountsMod.get_global_insurance_account_balance(assetId)

    assert market2_insurance == market_share
    assert market3_insurance == market_share
    assert market4_insurance == market_share
    assert global_insurance_balance == market_share
