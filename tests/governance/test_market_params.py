import pytest

from modules.govMod import governMod
import settings


def propose_invalid_market_wallet_rejection(
    proposer,
    wallet_error: str,
    sla_commitment_min_time_fraction=0,
    sla_price_range=1,
    sla_competition_factor="1",
    sla_performance_hysteresis_epochs=1,
):
    market_proposal = governMod.Market(
        context=settings.get_context(),
        proposer=proposer,
        sla_submit=False,
        sla_commitment_min_time_fraction=sla_commitment_min_time_fraction,
        sla_price_range=sla_price_range,
        sla_competition_factor=sla_competition_factor,
        sla_performance_hysteresis_epochs=sla_performance_hysteresis_epochs,
    )
    market_proposal.propose(proposer, state="Rejected", wallet_exception_expected=True)
    assert wallet_error in market_proposal.wallet_exception.lower()


def propose_valid_market(
    proposer,
    sla_commitment_min_time_fraction=0.2,
    sla_price_range=5,
    sla_competition_factor="0.5",
    sla_performance_hysteresis_epochs=3,
):
    market_proposal = governMod.Market(
        context=settings.get_context(),
        proposer=proposer,
        sla_submit=False,
        sla_commitment_min_time_fraction=sla_commitment_min_time_fraction,
        sla_price_range=sla_price_range,
        sla_competition_factor=sla_competition_factor,
        sla_performance_hysteresis_epochs=sla_performance_hysteresis_epochs,
    )
    market_proposal.propose(proposer)
    return market_proposal


def update_market_proposal_rejection(
    proposer,
    market_id,
    wallet_error: str,
    sla_commitment_min_time_fraction=None,
    sla_price_range=None,
    sla_competition_factor=None,
    sla_performance_hysteresis_epochs=None,
):
    update_market_proposal = governMod.UpdateMarket(
        context=settings.get_context(),
        proposer=proposer,
        marketId=market_id,
        sla_commitment_min_time_fraction=sla_commitment_min_time_fraction,
        sla_price_range=sla_price_range,
        sla_competition_factor=sla_competition_factor,
        sla_performance_hysteresis_epochs=sla_performance_hysteresis_epochs,
    )
    update_market_proposal.propose(proposer, state="Rejected", wallet_exception_expected=True)
    assert wallet_error in update_market_proposal.wallet_exception.lower()


def propose_valid_update_market(
    proposer,
    marketId,
    sla_commitment_min_time_fraction=None,
    sla_price_range=None,
    sla_competition_factor=None,
    sla_performance_hysteresis_epochs=None,
):
    market_proposal = governMod.UpdateMarket(
        context=settings.get_context(),
        proposer=proposer,
        marketId=marketId,
        sla_commitment_min_time_fraction=sla_commitment_min_time_fraction,
        sla_price_range=sla_price_range,
        sla_competition_factor=sla_competition_factor,
        sla_performance_hysteresis_epochs=sla_performance_hysteresis_epochs,
    )
    market_proposal.propose(proposer)
    return market_proposal


@pytest.mark.full
def test_boundary_commitment_min_time_fraction(proposer):
    """
    0044-LIME-083
    Boundary values are respected for the market parameters
        market.liquidity.commitmentMinTimeFraction valid values: >=0, <=1
    New market
    """
    wallet_error = "proposal_submission.terms.change.new_market.changes.sla_params.commitment_min_time_fraction (must be between 0 and 1)"
    propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_commitment_min_time_fraction=-0.1)
    propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_commitment_min_time_fraction=1.1)

    propose_valid_market(proposer, sla_commitment_min_time_fraction=0)
    propose_valid_market(proposer, sla_commitment_min_time_fraction=1)


@pytest.mark.updatemarket
@pytest.mark.full
def test_boundary_update_commitment_min_time_fraction(proposer):
    """
    0044-LIME-083
    Boundary values are respected for the market parameters
        market.liquidity.commitmentMinTimeFraction valid values: >=0, <=1
    Updated market parameter
    """
    wallet_error = "proposal_submission.terms.change.update_market.changes.sla_params.commitment_min_time_fraction (must be between 0 and 1)"
    market_proposal = propose_valid_market(proposer)

    update_market_proposal_rejection(proposer, market_proposal.id, wallet_error, sla_commitment_min_time_fraction=-0.1)
    update_market_proposal_rejection(proposer, market_proposal.id, wallet_error, sla_commitment_min_time_fraction=1.1)

    propose_valid_update_market(proposer, market_proposal.id, sla_commitment_min_time_fraction=0)
    propose_valid_update_market(proposer, market_proposal.id, sla_commitment_min_time_fraction=1)


@pytest.mark.full
def test_boundary_price_range(proposer):
    """
    0044-LIME-084
    Boundary values are respected for the market parameters
        market.liquidity.priceRange valid values: >0, <=20
    New market
    """
    wallet_error = "proposal_submission.terms.change.new_market.changes.sla_params.price_range (price range must be strictly greater than 0 and less than or equal to 20)"
    propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_price_range=0)
    propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_price_range=21)

    propose_valid_market(proposer, sla_price_range=0.1)
    propose_valid_market(proposer, sla_price_range=20)


@pytest.mark.updatemarket
@pytest.mark.full
def test_boundary_update_price_range(proposer):
    """
    0044-LIME-084
    Boundary values are respected for the market parameters
        market.liquidity.priceRange valid values: >0, <=20
    Updated market parameter
    """
    wallet_error = "proposal_submission.terms.change.update_market.changes.sla_params.price_range (price range must be strictly greater than 0 and less than or equal to 20)"
    market_proposal = propose_valid_market(proposer)

    update_market_proposal_rejection(proposer, market_proposal.id, wallet_error, sla_price_range=0)
    update_market_proposal_rejection(proposer, market_proposal.id, wallet_error, sla_price_range=21)

    propose_valid_update_market(proposer, market_proposal.id, sla_price_range=0.1)
    propose_valid_update_market(proposer, market_proposal.id, sla_price_range=20)


@pytest.mark.full
def test_boundary_sla_competition_factor(proposer):
    """
    0044-LIME-085
    Boundary values are respected for the market parameters
        market.liquidity.slaCompetitionFactor valid values: >=0, <=1
    New market
    """
    wallet_error = "proposal_submission.terms.change.new_market.changes.sla_params.sla_competition_factor (must be between 0 and 1)"
    propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_competition_factor="-0.1")
    propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_competition_factor="1.1")

    propose_valid_market(proposer, sla_competition_factor="0")
    propose_valid_market(proposer, sla_competition_factor="1")


@pytest.mark.updatemarket
@pytest.mark.full
def test_boundary_update_sla_competition_factor(proposer):
    """
    0044-LIME-085
    Boundary values are respected for the market parameters
        market.liquidity.slaCompetitionFactor valid values: >=0, <=1
    Updated market parameter
    """
    wallet_error = "proposal_submission.terms.change.update_market.changes.sla_params.sla_competition_factor (must be between 0 and 1)"
    market_proposal = propose_valid_market(proposer)

    update_market_proposal_rejection(proposer, market_proposal.id, wallet_error, sla_competition_factor="-0.1")
    update_market_proposal_rejection(proposer, market_proposal.id, wallet_error, sla_competition_factor="1.1")

    propose_valid_update_market(proposer, market_proposal.id, sla_competition_factor="0")
    propose_valid_update_market(proposer, market_proposal.id, sla_competition_factor="1")


@pytest.mark.full
def test_boundary_epoch_hysteresis(proposer):
    """
    0044-LIME-086
    Boundary values are respected for the market parameters
        market.liquidity.performanceHysteresisEpochs valid values: >=0, <=366
    New market
    """
    wallet_error = "proposal_submission.terms.change.new_market.changes.sla_params.performance_hysteresis_epochs (must be less then 366)"
    with pytest.raises(ValueError, match="Value out of range: -1"):
        propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_performance_hysteresis_epochs=-1)
    propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_performance_hysteresis_epochs=367)

    propose_valid_market(proposer, sla_performance_hysteresis_epochs=1)
    propose_valid_market(proposer, sla_performance_hysteresis_epochs=366)


@pytest.mark.updatemarket
@pytest.mark.full
def test_boundary_update_epoch_hysteresis(proposer):
    """
    0044-LIME-086
    Boundary values are respected for the market parameters
        market.liquidity.performanceHysteresisEpochs valid values: >=0, <=366
    Updated market parameter
    """
    wallet_error = "proposal_submission.terms.change.update_market.changes.sla_params.performance_hysteresis_epochs (must be less then 366)"
    market_proposal = propose_valid_market(proposer)
    with pytest.raises(ValueError, match="Value out of range: -1"):
        propose_invalid_market_wallet_rejection(proposer, wallet_error, sla_performance_hysteresis_epochs=-1)
    update_market_proposal_rejection(proposer, market_proposal.id, wallet_error, sla_performance_hysteresis_epochs=367)

    propose_valid_update_market(proposer, market_proposal.id, sla_performance_hysteresis_epochs=1)
    propose_valid_update_market(proposer, market_proposal.id, sla_performance_hysteresis_epochs=366)
