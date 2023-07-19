import logging
import pytest

from modules.govMod import governMod
from modules.marketTrad import marketsTrading




def test_terminate_spot_market(spot_assets, spot_market, proposer):
    proposal_state_update = governMod.UpdateMarketStateProposal(
        spot_market, update_type="Terminate", submit_price=False
    )
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(spot_market, expected_state="STATE_CLOSED")


def test_terminate_future_market(market, proposer):
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Terminate", settle_price=100)
    marketsTrading.wait_for_market_state(market, expected_state="STATE_CLOSED")

    # verify orders settled at proposed price


def test_terminate_future_market_no_price(market, proposer):
    """
    A governance proposal to close a market which doesn't specify the final settlement price gets rejected by the
    markets which require it (non-spot). (0028-GOVE-108)
    """
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Terminate", submit_price=False)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, expected_state="STATE_CLOSED")
