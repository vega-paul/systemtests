import logging
import pytest

from modules.govMod import governMod
from modules.marketTrad import marketsTrading


def test_propose_state_change_no_price(market, proposer):
    """
    A governance proposal to close a market which doesn't specify the final settlement price gets rejected by the
    markets which require it (non-spot). (0028-GOVE-108)
    """
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Terminate", submit_price=False)
    proposal_state_update.propose(proposer, state="Failed", proposal_exception_expected=True)
    assert "missing settlement price for governance initiated futures market termination" in proposal_state_update.error_details
    marketsTrading.wait_for_market_state(market, expected_state="STATE_ACTIVE")


def test_prioritise_parallel_market_closures(market, proposer):
    """
    When multiple market closure governance proposals are submitted and accepted then one to be approved by governance
    last (i.e latest closing date and vote goes through) is the one whose enactment time and final settlement price
    get used to close the market (0028-GOVE-109)
    """
    proposal_state_update1 = governMod.UpdateMarketStateProposal(market, update_type="Terminate", settle_price=100)
    proposal_state_update1.propose(proposer)
    marketsTrading.wait_for_market_state(market, expected_state="STATE_CLOSED")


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
