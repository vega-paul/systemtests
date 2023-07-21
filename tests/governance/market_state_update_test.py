import logging
import pytest

import settings
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.utils import utils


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

    market_profile = [
        {
            "market_id": market,
            "proposer": proposer,
            "update_type": "Terminate",
            "settle_price": 100,
            "closeTimeOffset": settings.PROPOSAL_BASE_TIME+3,
            "enactTimeOffset": settings.PROPOSAL_BASE_TIME + 3,
            "proposal_exception_expected": True,
            "state": "Failed"
        },
        {
            "market_id": market,
            "proposer": proposer,
            "update_type": "Terminate",
            "settle_price": 100,
            "closeTimeOffset": settings.PROPOSAL_BASE_TIME+5,
            "enactTimeOffset": settings.PROPOSAL_BASE_TIME + 5,
            "proposal_exception_expected": True,
            "state":"Enacted"
        },
        {
            "market_id": market,
            "proposer": proposer,
            "update_type": "Terminate",
            "settle_price": 100,
            "closeTimeOffset": settings.PROPOSAL_BASE_TIME+1,
            "proposal_exception_expected": True,
            "state": "Failed"
        },
    ]

    pool = utils.return_pool(workers=3)
    pool_wallet_response = utils.submit_to_pool(settings.context,
                                                governMod.just_propose_state,
                                                market_profile,
                                                pool=pool,
                                                send_context=False,

                                                )
    assert len(pool_wallet_response) == 3, f"Not all proposal responses were returned {pool_wallet_response}"


    # proposal_state_update1 = governMod.UpdateMarketStateProposal(market, update_type="Terminate", settle_price=100)
    # proposal_state_update1.propose(proposer)
    # marketsTrading.wait_for_market_state(market, expected_state="STATE_CLOSED")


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
