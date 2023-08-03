import pytest
import json

import modules.vegacapsule.commands as vegacapsule
from modules.govMod import governMod
from modules.govMod.governMod import check_network_param, NetworkParam
from modules.lnlMod import lnlMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import limit_order_submit
from modules.utils import utils
from modules.vegacapsule.network import Network

from modules.networkMod.networkMod import GetNetworkParams
from modules.networkMod import networkMod
from settings import PROPOSAL_BASE_TIME, SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES
from modules.marketTrad import marketsTrading
import threading
import logging


@pytest.fixture(autouse=True, scope="module")
def setup(context, proposer):
    proposal_dict = [
        {"proposer": proposer, "keyChange": "spam.protection.max.votes", "valChange": 1000},
        {"proposer": proposer, "keyChange": "spam.protection.proposal.min.tokens", "valChange": 1},
        {"proposer": proposer, "keyChange": "spam.protection.max.proposals", "valChange": 1000},
    ]
    utils.submit_to_pool(context, governMod.param_change, proposal_dict)

    min_proposal_token = governMod.token_threshold(type="NetworkParam")
    stake_holder_profiles = [
        ("threshold_proposer", 1, min_proposal_token),
    ]
    logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["threshold_proposer_traders"] = [x[0] for x in context["threshold_proposer"]]
    context["np_min_proposal_token"] = min_proposal_token


@pytest.mark.network_infra
@pytest.mark.network_params
@pytest.mark.troubleshoot
def test_network_parameters_queried(context):
    """
    All network parameter set in genesis.json can be queried and the values returned are the correct ones
    (unless overridden by LNL checkpoint value). (0054-NETP-001)
    """
    loaded_network_paramaters = Network.current_network_genesis_as_json().get("app_state").get("network_parameters")
    network_parameters = GetNetworkParams().get("networkParameters")
    exception_list = [
        "spam.protection.max.proposals",
        "spam.protection.max.votes",
        "spam.protection.proposal.min.tokens",
        "spam.protection.voting.min.tokens",
    ]

    # It's possible for network parameters to be overridden using Jenkins params
    # And they are stored in the env variable - SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES
    # So first loop through those network params and assert that those vales are correct
    for key, value in SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES.items():
        assert {"key": key, "value": value} in network_parameters, f" {key=},  {value=} failed!"
        # Now add the key to the exception list so that the sake keys aren't checked again in the below loop
        exception_list.append(key)

    for key, value in loaded_network_paramaters.items():
        if key not in exception_list:
            assert {"key": key, "value": value} in network_parameters, f" {key=},  {value=} failed!"
        logging.info(f" {key=},  {value=} passed!")


@pytest.fixture
def restore_genesis():
    genesis = Network.current_network_genesis_as_json()
    yield
    genesis["app_state"]["network_parameters_checkpoint_overwrite"] = None
    genesis_file = lnlMod.store_genesis(genesis)
    vegacapsule.update_network_with_genesis(genesis_file)


@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_overridden_by_checkpoint(context, restore_genesis):
    """
    All network parameter set in genesis.json can be queried and the values returned are the correct ones
    (unless overridden by LNL checkpoint value). (0054-NETP-001)
    """
    epoch_length_param = "validators.epoch.length"

    governMod.param_change(context, epoch_length_param, "30s")

    epoch_length_param_initial = networkMod.get_network_param(epoch_length_param).network_parameter.value
    logging.info(f"{epoch_length_param_initial}")

    genesis = Network.current_network_genesis_as_json()
    checkpoint_file = Network.stop_network_ready_for_checkpoint_restore()

    if genesis["app_state"].get("network_parameters_checkpoint_overwrite") is None:
        genesis["app_state"]["network_parameters_checkpoint_overwrite"] = [epoch_length_param]
    else:
        if epoch_length_param not in genesis["app_state"]["network_parameters_checkpoint_overwrite"]:
            genesis["app_state"]["network_parameters_checkpoint_overwrite"].append(epoch_length_param)

    genesis_file = lnlMod.store_genesis(genesis)
    Network.start_network_from_checkpoint(checkpoint_file, genesis_file=genesis_file)

    epoch_length_param_after = networkMod.get_network_param(epoch_length_param).network_parameter.value
    assert epoch_length_param_after == "5s"


@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_blockchains_ethereumConfig(context):
    param_string = "blockchains.ethereumConfig"
    network_parameters = GetNetworkParams().get("networkParameters")

    # get the values and types of the blockchains.ethereumConfig param
    blockchain_ethereum_config = list(filter(lambda item: item.get("key") == param_string, network_parameters))[0]
    value = blockchain_ethereum_config.get("value")
    network_id_type = type(json.loads(value).get("network_id")).__name__
    chain_id_type = type(json.loads(value).get("chain_id")).__name__

    collateral_bridge_contract = json.loads(value).get("collateral_bridge_contract")
    collateral_bridge_contract_type = type(json.loads(value).get("collateral_bridge_contract")).__name__
    address_type = type(collateral_bridge_contract.get("address")).__name__
    confirmations_type = type(json.loads(value).get("confirmations")).__name__

    staking_bridge_contract = json.loads(value).get("staking_bridge_contract")
    staking_bridge_contract_type = type(json.loads(value).get("staking_bridge_contract")).__name__
    staking_bridge_address_type = type(staking_bridge_contract.get("address")).__name__
    staking_bridge_deployment_block_height_type = type(staking_bridge_contract.get("deployment_block_height")).__name__

    token_vesting_contract = json.loads(value).get("token_vesting_contract")
    token_vesting_contract_type = type(json.loads(value).get("token_vesting_contract")).__name__
    token_vesting_address_type = type(token_vesting_contract.get("address")).__name__
    token_vesting_deployment_block_height_type = type(token_vesting_contract.get("deployment_block_height")).__name__

    multisig_control_contract = json.loads(value).get("multisig_control_contract")
    multisig_control_contract_type = type(json.loads(value).get("multisig_control_contract")).__name__
    multisig_control_address_type = type(multisig_control_contract.get("address")).__name__
    multisig_deployment_block_height_type = type(multisig_control_contract.get("deployment_block_height")).__name__

    # assert the types of the blockchains.ethereumConfig param
    assert network_id_type == "str"
    assert chain_id_type == "str"
    assert collateral_bridge_contract_type == "dict"
    assert address_type == "str"
    assert confirmations_type == "int"
    assert staking_bridge_contract_type == "dict"
    assert staking_bridge_address_type == "str"
    assert staking_bridge_deployment_block_height_type == "int"
    assert token_vesting_contract_type == "dict"
    assert token_vesting_address_type == "str"
    assert token_vesting_deployment_block_height_type == "int"
    assert multisig_control_contract_type == "dict"
    assert multisig_control_address_type == "str"
    assert multisig_deployment_block_height_type == "int"


@pytest.mark.parametrize(
    "key_to_replace, value_to_replace",
    [
        ("network_id", "14"),
        ("chain_id", "14"),
    ],
)
@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_blockchains_ethereum_config_restricted(context, key_to_replace, value_to_replace):
    """
    For blockchains.ethereumConfig set in genesis.json a governance proposal to change this parameter
    will be rejected with a rejection error network parameter update disabled for blockchains.ethereumConfig.
    (0054-NETP-002)
    """

    param_string = "blockchains.ethereumConfig"
    network_parameters = GetNetworkParams().get("networkParameters")

    # replace the values in the keys one by one with unwanted values
    blockchain_ethereum_config = list(filter(lambda item: item.get("key") == param_string, network_parameters))[0]
    value = json.loads(blockchain_ethereum_config.get("value"))
    value.update({key_to_replace: value_to_replace})
    blockchain_ethereum_config.update({"value": value})

    # try to change the param to an unwanted value
    networkMod.stakeholders(context)
    proposer = context["valid_proposer"][0][0]
    rejected_proposal = NetworkParam(context, keyChange=param_string, valChange=str(blockchain_ethereum_config))

    rejected_proposal.propose(proposer, voter_profile=proposer, state="Enacted", wallet_exception_expected=True)
    assert "network parameter update disabled for blockchains.ethereumConfig" in rejected_proposal.wallet_exception


@pytest.mark.parametrize(
    "search_level_param, initial_margin_param, collateral_release_param, rejection_reason_param, error_details_param",
    [
        (1.1, 1.2, 1.4, None, False),
        (1.1, 1.4, 1.2, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
        (1.2, 1.1, 1.4, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
        (1.4, 1.2, 1.1, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
        (1.2, 1.4, 1.1, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
        (1.4, 1.1, 1.2, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
        (1.4, 1.6, 1.6, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
        (1.2, 1.2, 1.4, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
        (1.4, 1.4, 1.4, "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED", True),
    ],
)
@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_market_margin_scaling_factors(
    context,
    search_level_param,
    initial_margin_param,
    collateral_release_param,
    rejection_reason_param,
    error_details_param,
):
    """
    For market.margin.scalingFactors set in genesis.json or in a governance proposal
    we validate the format and the fact that "1.0 <= search <= initial <= release";
    if these are invalid a useful error is returned. (0054-NETP-003)
    """

    param_string = "market.margin.scalingFactors"
    network_parameters = GetNetworkParams().get("networkParameters")

    # get the value of the market.margin.scalingFactors param
    scaling_factors_param = list(filter(lambda item: item.get("key") == param_string, network_parameters))

    # get the search_level value inside the param
    search_level = json.loads(scaling_factors_param[0].get("value")).get("search_level")

    # get the initial_margin value inside the param
    initial_margin = json.loads(scaling_factors_param[0].get("value")).get("initial_margin")

    # get the collateral_release value inside the param
    collateral_release = json.loads(scaling_factors_param[0].get("value")).get("collateral_release")
    logging.info(f"{scaling_factors_param=}")

    # assert that "1.0 <= search <= initial <= release"
    assert 1.0 < search_level < initial_margin < collateral_release

    new_value = (
        "{"
        + f'"search_level": {search_level_param}, "initial_margin": {initial_margin_param}, "collateral_release": {collateral_release_param}'
        + "}"
    )

    networkMod.stakeholders(context)
    proposer = context["valid_proposer"][0][0]
    rejected_proposal = NetworkParam(context, keyChange=param_string, valChange=new_value)

    rejected_proposal.propose(proposer, voter_profile=proposer, state="Enacted", proposal_exception_expected=True)

    if rejection_reason_param is not None:
        assert rejected_proposal.rejection_reason == rejection_reason_param

    if error_details_param:
        assert (
            rejected_proposal.error_details
            == "unable to validate market.margin.scalingFactors: invalid scaling factors (searchLevel < initialMargin < collateralRelease)"
        )


@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_market_monitor_price_default_param(context):
    """
    For market.monitor.price.defaultParameters set in genesis.json
    or in a governance proposal we validate the format;
    if these are invalid a useful error is returned. (0054-NETP-004)
    """

    param_string = "market.monitor.price.defaultParameters"

    new_value = '{"triggers": [{"auction_extension": 300, "horizon": 43200, "probability": "0.9999999"}]}'
    governMod.param_change(context=context, keyChange=param_string, valChange=new_value)

    network_parameters = GetNetworkParams().get("networkParameters")

    # get the value of the market.monitor.price.defaultParameters param
    market_monitor_price_default_param = list(filter(lambda item: item.get("key") == param_string, network_parameters))

    # get the auction_extension value inside the param
    auction_extension = (
        json.loads(market_monitor_price_default_param[0].get("value")).get("triggers")[0].get("auction_extension")
    )

    # get the horizon value inside the param
    horizon = json.loads(market_monitor_price_default_param[0].get("value")).get("triggers")[0].get("horizon")

    # get the probability value inside the param
    probability = json.loads(market_monitor_price_default_param[0].get("value")).get("triggers")[0].get("probability")

    assert type(auction_extension).__name__ == "int"
    assert type(horizon).__name__ == "int"
    assert type(probability).__name__ == "str"

    rejection_reason_string = "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED"
    error_details_string = [
        "unable to validate market.monitor.price.defaultParameters: unable to unmarshal value, json: cannot unmarshal ",
        "",
        " into Go struct field ",
        "",
        " of type ",
        "",
    ]

    # new value to be used to cause the rejection
    new_value_auction_extension = (
        '{"triggers": [{"auction_extension": "300", "horizon": 43200, "probability": "0.9999999"}]}'
    )

    # compose error string
    error_details_string[1] = "string"
    error_details_string[3] = "PriceMonitoringTrigger.triggers.auction_extension"
    error_details_string[5] = "int64"

    networkMod.stakeholders(context)
    proposer = context["valid_proposer"][0][0]
    rejected_proposal_auction_extension = NetworkParam(
        context, keyChange=param_string, valChange=new_value_auction_extension
    )

    rejected_proposal_auction_extension.propose(
        proposer, voter_profile=proposer, state="Enacted", proposal_exception_expected=True
    )

    assert rejected_proposal_auction_extension.rejection_reason == rejection_reason_string
    assert rejected_proposal_auction_extension.error_details == "".join(error_details_string)

    # new value to be used to cause the rejection
    new_value_horizon = '{"triggers": [{"auction_extension": 300, "horizon": "43200", "probability": "0.9999999"}]}'

    # compose error string
    error_details_string[1] = "string"
    error_details_string[3] = "PriceMonitoringTrigger.triggers.horizon"
    error_details_string[5] = "int64"
    rejected_proposal_horizon = NetworkParam(context, keyChange=param_string, valChange=new_value_horizon)

    rejected_proposal_horizon.propose(
        proposer, voter_profile=proposer, state="Enacted", proposal_exception_expected=True
    )
    assert rejected_proposal_horizon.rejection_reason == rejection_reason_string
    assert rejected_proposal_horizon.error_details == "".join(error_details_string)

    # new value to be used to cause the rejection
    new_value_probability = '{"triggers": [{"auction_extension": 300, "horizon": 43200, "probability": 0.9999999}]}'

    # compose error string
    error_details_string[1] = "number"
    error_details_string[3] = "PriceMonitoringTrigger.triggers.probability"
    error_details_string[5] = "string"
    rejected_proposal_probability = NetworkParam(context, keyChange=param_string, valChange=new_value_probability)

    rejected_proposal_probability.propose(
        proposer, voter_profile=proposer, state="Enacted", proposal_exception_expected=True
    )

    assert rejected_proposal_probability.rejection_reason == rejection_reason_string
    assert rejected_proposal_probability.error_details == "".join(error_details_string)


@pytest.mark.network_params
def test_network_parameter_tau_change(context):
    """
        Volume implied by the liquidity provision order is that given by 0034-PROB-liquidity_measure.feature
        The feature test has covered following scenarios:

        - Change of market.liquidity.probabilityOfTrading.tau.scaling will immediately change the scaling parameter for T,
    ,     hence will change the probability of trading in LP orders. (0034-PROB-006).

        This test checks the network parametercan be changed only.
        A separate feature test will test for the calculation
    """
    tau = "market.liquidity.probabilityOfTrading.tau.scaling"
    tau_default_value = networkMod.get_network_param(tau).network_parameter.value

    governMod.param_change(context, tau, "20")

    governMod.param_change(context, tau, tau_default_value)


@pytest.mark.full
@pytest.mark.network_params
def test_network_parameters_parameter_data_types(context):
    """
    For each of the remaining parameter whether set in genesis.json or in a governance proposal
    we validate the data type, reject invalid and validate the range of allowable values;
    if these are invalid a useful error is returned. (0054-NETP-005)

    Boundary values are respected for the network parameters
        market.liquidityV2.bondPenaltyParameter valid values: >=0, <=1000 default value of 0.1 (0044-LIME-037)
        market.liquidityV2.earlyExitPenalty valid values: >=0, <=1000 default value of 0.1 (0044-LIME-038)
        market.liquidityV2.maximumLiquidityFeeFactorLevel valid values: >=0, <=1 default value of 1 (0044-LIME-039)
        market.liquidityV2.sla.nonPerformanceBondPenaltySlope valid values: >=0, <=1000 default value of 2 (0044-LIME-040)
        market.liquidityV2.sla.nonPerformanceBondPenaltyMax valid values: >=0, <=1 default value of 0.5 (0044-LIME-041)
        market.liquidityV2.stakeToCcyVolume valid values: >=0, <=100 default value of 1 (0044-LIME-042)
    """
    params = [
        {
            "param_string": "market.liquidity.providers.fee.distributionTimeStep",
            "new_lower_value": "-1",
            "error_details": 'unable to validate market.liquidity.providers.fee.distributionTimeStep: time: missing unit in duration "-1"',
        },
        {
            "param_string": "market.liquidity.providers.fee.distributionTimeStep",
            "new_lower_value": "True",
            "error_details": 'unable to validate market.liquidity.providers.fee.distributionTimeStep: time: invalid duration "True"',
        },
        {
            "param_string": "market.liquidity.probabilityOfTrading.tau.scaling",
            "new_lower_value": "0s",
            "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: can't convert 0s to decimal",
        },
        {
            "param_string": "market.liquidity.probabilityOfTrading.tau.scaling",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidity.probabilityOfTrading.tau.scaling",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidity.probabilityOfTrading.tau.scaling",
            "new_lower_value": "string",
            "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: can't convert string to decimal",
        },
        {
            "param_string": "market.liquidity.minimum.probabilityOfTrading.lpOrders",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidity.minimum.probabilityOfTrading.lpOrders",
            "new_lower_value": "string",
            "error_details": "unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: can't convert string to decimal",
        },
        {
            "param_string": "governance.proposal.freeform.minProposerBalance",
            "new_lower_value": "True",
            "error_details": "unable to validate governance.proposal.freeform.minProposerBalance: invalid uint",
        },
        {
            "param_string": "governance.proposal.freeform.minProposerBalance",
            "new_lower_value": "nil",
            "error_details": "unable to validate governance.proposal.freeform.minProposerBalance: invalid uint",
        },
        {
            "param_string": "governance.proposal.freeform.minVoterBalance",
            "new_lower_value": "True",
            "error_details": "unable to validate governance.proposal.freeform.minVoterBalance: invalid uint",
        },
        {
            "param_string": "governance.proposal.freeform.minVoterBalance",
            "new_lower_value": "nil",
            "error_details": "unable to validate governance.proposal.freeform.minVoterBalance: invalid uint",
        },
        {
            "param_string": "governance.proposal.freeform.maxClose",
            "new_lower_value": "0",
            "error_details": "unable to validate governance.proposal.freeform.maxClose: expect >= 1s got 0s",
        },
        {
            "param_string": "governance.proposal.freeform.maxClose",
            "new_lower_value": "True",
            "error_details": 'unable to validate governance.proposal.freeform.maxClose: time: invalid duration "True"',
        },
        {
            "param_string": "governance.proposal.freeform.maxClose",
            "new_lower_value": "nil",
            "error_details": 'unable to validate governance.proposal.freeform.maxClose: time: invalid duration "nil"',
        },
        {
            "param_string": "governance.proposal.freeform.requiredMajority",
            "new_lower_value": "True",
            "error_details": "unable to validate governance.proposal.freeform.requiredMajority: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "governance.proposal.freeform.requiredMajority",
            "new_lower_value": "nil",
            "error_details": "unable to validate governance.proposal.freeform.requiredMajority: can't convert nil to decimal",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredMajorityLP",
            "new_lower_value": "True",
            "error_details": "unable to validate governance.proposal.updateMarket.requiredMajorityLP: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredMajorityLP",
            "new_lower_value": "nil",
            "error_details": "unable to validate governance.proposal.updateMarket.requiredMajorityLP: can't convert nil to decimal",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredParticipationLP",
            "new_lower_value": "True",
            "error_details": "unable to validate governance.proposal.updateMarket.requiredParticipationLP: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredParticipationLP",
            "new_lower_value": "nil",
            "error_details": "unable to validate governance.proposal.updateMarket.requiredParticipationLP: can't convert nil to decimal",
        },
        {
            "param_string": "governance.proposal.updateMarket.minProposerEquityLikeShare",
            "new_lower_value": "True",
            "error_details": "unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "governance.proposal.updateMarket.minProposerEquityLikeShare",
            "new_lower_value": "nil",
            "error_details": "unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidityProvision.minLpStakeQuantumMultiple",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidityProvision.minLpStakeQuantumMultiple",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: can't convert nil to decimal",
        },
        {
            "param_string": "network.validators.ersatz.rewardFactor",
            "new_lower_value": "True",
            "error_details": "unable to validate network.validators.ersatz.rewardFactor: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "network.validators.ersatz.rewardFactor",
            "new_lower_value": "nil",
            "error_details": "unable to validate network.validators.ersatz.rewardFactor: can't convert nil to decimal",
        },
        {
            "param_string": "network.validators.multisig.numberOfSigners",
            "new_lower_value": "True",
            "error_details": "unable to validate network.validators.multisig.numberOfSigners: invalid uint",
        },
        {
            "param_string": "network.validators.multisig.numberOfSigners",
            "new_lower_value": "nil",
            "error_details": "unable to validate network.validators.multisig.numberOfSigners: invalid uint",
        },
        {
            "param_string": "network.validators.tendermint.number",
            "new_lower_value": "True",
            "error_details": "unable to validate network.validators.tendermint.number: invalid uint",
        },
        {
            "param_string": "network.validators.tendermint.number",
            "new_lower_value": "nil",
            "error_details": "unable to validate network.validators.tendermint.number: invalid uint",
        },
        {
            "param_string": "network.validators.incumbentBonus",
            "new_lower_value": "True",
            "new_upper_value": None,
            "error_details": "unable to validate network.validators.incumbentBonus: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "network.validators.incumbentBonus",
            "new_lower_value": None,
            "new_upper_value": "nil",
            "error_details": "unable to validate network.validators.incumbentBonus: can't convert nil to decimal",
        },
        {
            "param_string": "spam.protection.maxUserTransfersPerEpoch",
            "new_lower_value": "True",
            "error_details": 'unable to validate spam.protection.maxUserTransfersPerEpoch: strconv.ParseInt: parsing "True": invalid syntax',
        },
        {
            "param_string": "spam.protection.maxUserTransfersPerEpoch",
            "new_lower_value": "nil",
            "error_details": 'unable to validate spam.protection.maxUserTransfersPerEpoch: strconv.ParseInt: parsing "nil": invalid syntax',
        },
        {
            "param_string": "spam.pow.numberOfPastBlocks",
            "new_lower_value": "True",
            "new_upper_value": None,
            "error_details": "unable to validate spam.pow.numberOfPastBlocks: invalid uint",
        },
        {
            "param_string": "spam.pow.numberOfPastBlocks",
            "new_lower_value": None,
            "new_upper_value": "nil",
            "error_details": "unable to validate spam.pow.numberOfPastBlocks: invalid uint",
        },
        {
            "param_string": "transfer.minTransferQuantumMultiple",
            "new_lower_value": "True",
            "new_upper_value": None,
            "error_details": "unable to validate transfer.minTransferQuantumMultiple: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "transfer.minTransferQuantumMultiple",
            "new_lower_value": None,
            "new_upper_value": "nil",
            "error_details": "unable to validate transfer.minTransferQuantumMultiple: can't convert nil to decimal",
        },
        {
            "param_string": "transfer.fee.factor",
            "new_lower_value": "True",
            "new_upper_value": None,
            "error_details": "unable to validate transfer.fee.factor: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "transfer.fee.factor",
            "new_lower_value": None,
            "new_upper_value": "nil",
            "error_details": "unable to validate transfer.fee.factor: can't convert nil to decimal",
        },
        {
            "param_string": "reward.staking.delegation.minimumValidatorStake",
            "new_lower_value": "True",
            "error_details": "unable to validate reward.staking.delegation.minimumValidatorStake: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "reward.staking.delegation.minimumValidatorStake",
            "new_lower_value": "nil",
            "error_details": "unable to validate reward.staking.delegation.minimumValidatorStake: can't convert nil to decimal",
        },
        {
            "param_string": "reward.staking.delegation.optimalStakeMultiplier",
            "new_lower_value": "True",
            "error_details": "unable to validate reward.staking.delegation.optimalStakeMultiplier: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "reward.staking.delegation.optimalStakeMultiplier",
            "new_lower_value": "nil",
            "error_details": "unable to validate reward.staking.delegation.optimalStakeMultiplier: can't convert nil to decimal",
        },
        {
            "param_string": "reward.staking.delegation.delegatorShare",
            "new_lower_value": "True",
            "error_details": "unable to validate reward.staking.delegation.delegatorShare: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "reward.staking.delegation.delegatorShare",
            "new_lower_value": "nil",
            "error_details": "unable to validate reward.staking.delegation.delegatorShare: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidity.stakeToCcyVolume",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidity.stakeToCcyVolume: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidity.stakeToCcyVolume",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidity.stakeToCcyVolume: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidityV2.stakeToCcyVolume",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidityV2.stakeToCcyVolume: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidityV2.stakeToCcyVolume",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidityV2.stakeToCcyVolume: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltyMax",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltyMax: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltyMax",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltyMax: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltySlope",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltySlope: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltySlope",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltySlope: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidityV2.maximumLiquidityFeeFactorLevel",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidityV2.maximumLiquidityFeeFactorLevel: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidityV2.maximumLiquidityFeeFactorLevel",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidityV2.maximumLiquidityFeeFactorLevel: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidityV2.earlyExitPenalty",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidityV2.earlyExitPenalty: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidityV2.earlyExitPenalty",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidityV2.earlyExitPenalty: can't convert nil to decimal",
        },
        {
            "param_string": "market.liquidityV2.bondPenaltyParameter",
            "new_lower_value": "True",
            "error_details": "unable to validate market.liquidityV2.bondPenaltyParameter: can't convert True to decimal: exponent is not numeric",
        },
        {
            "param_string": "market.liquidityV2.bondPenaltyParameter",
            "new_lower_value": "nil",
            "error_details": "unable to validate market.liquidityV2.bondPenaltyParameter: can't convert nil to decimal",
        },
    ]

    pool = utils.return_pool()
    raw_results = []
    results = []

    for param in params:
        raw_results.append(pool.apply_async(run_change_network_param_test, (context, param)))
    for raw_result in raw_results:
        result = raw_result.get()
        results.append(result)

    rejection_reason_results = [x[0]["passed"] for x in results]
    rejection_error_details = [x[1]["passed"] for x in results]
    all_tests_rejection_reason_passed = False not in rejection_reason_results
    all_tests_error_details_passed = False not in rejection_error_details

    assert (
        all_tests_rejection_reason_passed
    ), "The following tests marked with 'passed': False have failed meaning the param change was not rejected.: {}. This are the overall tests results: {}".format(
        [x[0] for x in results if not x[0].get("passed")], rejection_reason_results
    )
    assert (
        all_tests_error_details_passed
    ), "The following tests marked with 'passed': False have failed meaning the param change was not rejected.: {}. This are the overall tests results: {}".format(
        [x[1] for x in results if not x[0].get("passed")], rejection_error_details
    )


@pytest.mark.full
@pytest.mark.network_params
def test_network_parameters_parameter_ranges(context):
    """
    All network parameter ranges, as specified in the defaults file,
    are not able to be set less or greater than the range boundaries. (0054-NETP-006)

    Boundary values are respected for the network parameters
        market.liquidityV2.bondPenaltyParameter valid values: >=0, <=1000 default value of 0.1 (0044-LIME-037)
        market.liquidityV2.earlyExitPenalty valid values: >=0, <=1000 default value of 0.1 (0044-LIME-038)
        market.liquidityV2.maximumLiquidityFeeFactorLevel valid values: >=0, <=1 default value of 1 (0044-LIME-039)
        market.liquidityV2.sla.nonPerformanceBondPenaltySlope valid values: >=0, <=1000 default value of 2 (0044-LIME-040)
        market.liquidityV2.sla.nonPerformanceBondPenaltyMax valid values: >=0, <=1 default value of 0.5 (0044-LIME-041)
        market.liquidityV2.stakeToCcyVolume valid values: >=0, <=100 default value of 1 (0044-LIME-042)
    """
    params = [
        {
            "param_string": "market.liquidityV2.stakeToCcyVolume",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidityV2.stakeToCcyVolume: expect >= 0 got -1",
        },
        {
            "param_string": "market.liquidityV2.stakeToCcyVolume",
            "new_lower_value": None,
            "new_upper_value": "101",
            "error_details": "unable to validate market.liquidityV2.stakeToCcyVolume: expect <= 100 got 101",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltyMax",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltyMax: expect >= 0 got -0.1",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltyMax",
            "new_lower_value": None,
            "new_upper_value": "1.1",
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltyMax: expect <= 1 got 1.1",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltySlope",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltySlope: expect >= 0 got -1",
        },
        {
            "param_string": "market.liquidityV2.sla.nonPerformanceBondPenaltySlope",
            "new_lower_value": None,
            "new_upper_value": "1001",
            "error_details": "unable to validate market.liquidityV2.sla.nonPerformanceBondPenaltySlope: expect <= 1000 got 1001",
        },
        {
            "param_string": "market.liquidityV2.maximumLiquidityFeeFactorLevel",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidityV2.maximumLiquidityFeeFactorLevel: expect >= 0 got -0.1",
        },
        {
            "param_string": "market.liquidityV2.maximumLiquidityFeeFactorLevel",
            "new_lower_value": None,
            "new_upper_value": "1.1",
            "error_details": "unable to validate market.liquidityV2.maximumLiquidityFeeFactorLevel: expect <= 1 got 1.1",
        },
        {
            "param_string": "market.liquidityV2.earlyExitPenalty",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidityV2.earlyExitPenalty: expect >= 0 got -0.1",
        },
        {
            "param_string": "market.liquidityV2.earlyExitPenalty",
            "new_lower_value": None,
            "new_upper_value": "1000.1",
            "error_details": "unable to validate market.liquidityV2.earlyExitPenalty: expect <= 1000 got 1000.1",
        },
        {
            "param_string": "market.liquidityV2.bondPenaltyParameter",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidityV2.bondPenaltyParameter: expect >= 0 got -0.1",
        },
        {
            "param_string": "market.liquidityV2.bondPenaltyParameter",
            "new_lower_value": None,
            "new_upper_value": "1000.1",
            "error_details": "unable to validate market.liquidityV2.bondPenaltyParameter: expect <= 1000 got 1000.1",
        },
        {
            "param_string": "market.liquidity.providers.fee.distributionTimeStep",
            "new_lower_value": "-1s",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidity.providers.fee.distributionTimeStep: expect >= 0s got -1s",
        },
        {
            "param_string": "market.liquidity.providers.fee.distributionTimeStep",
            "new_lower_value": None,
            "new_upper_value": "43800m",
            "error_details": "unable to validate market.liquidity.providers.fee.distributionTimeStep: expect <= 720h0m0s got 730h0m0s",
        },
        {
            "param_string": "market.liquidity.probabilityOfTrading.tau.scaling",
            "new_lower_value": "0",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect >= 1 got 0",
        },
        {
            "param_string": "market.liquidity.probabilityOfTrading.tau.scaling",
            "new_lower_value": None,
            "new_upper_value": "1001",
            "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect <= 1000 got 1001",
        },
        {
            "param_string": "market.liquidity.minimum.probabilityOfTrading.lpOrders",
            "new_lower_value": "1e-13",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: expect >= 0.000000000001 got 0.0000000000001",
        },
        {
            "param_string": "market.liquidity.minimum.probabilityOfTrading.lpOrders",
            "new_lower_value": None,
            "new_upper_value": "0.2",
            "error_details": "unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: expect <= 0.1 got 0.2",
        },
        {
            "param_string": "governance.proposal.freeform.minProposerBalance",
            "new_lower_value": "0",
            "new_upper_value": None,
            "error_details": "unable to validate governance.proposal.freeform.minProposerBalance: expect >= 1 got 0",
        },
        {
            "param_string": "governance.proposal.freeform.minProposerBalance",
            "new_lower_value": None,
            "new_upper_value": "115792089237316195423570985008687907853269984665640564039457584007913129639935",
            "error_details": "unable to validate governance.proposal.freeform.minProposerBalance: expect < 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639935",
        },
        {
            "param_string": "governance.proposal.freeform.minVoterBalance",
            "new_lower_value": "0",
            "new_upper_value": None,
            "error_details": "unable to validate governance.proposal.freeform.minVoterBalance: expect >= 1 got 0",
        },
        {
            "param_string": "governance.proposal.freeform.minVoterBalance",
            "new_lower_value": None,
            "new_upper_value": "115792089237316195423570985008687907853269984665640564039457584007913129639935",
            "error_details": "unable to validate governance.proposal.freeform.minVoterBalance: expect < 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639935",
        },
        {
            "param_string": "governance.proposal.freeform.maxClose",
            "new_lower_value": "0s",
            "new_upper_value": None,
            "error_details": "unable to validate governance.proposal.freeform.maxClose: expect >= 1s got 0s",
        },
        {
            "param_string": "governance.proposal.freeform.maxClose",
            "new_lower_value": None,
            "new_upper_value": "525601m",
            "error_details": "unable to validate governance.proposal.freeform.maxClose: expect <= 8760h0m0s got 8760h1m0s",
        },
        {
            "param_string": "governance.proposal.freeform.requiredMajority",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate governance.proposal.freeform.requiredMajority: expect >= 0 got -0.1",
        },
        {
            "param_string": "governance.proposal.freeform.requiredMajority",
            "new_lower_value": None,
            "new_upper_value": "1.1",
            "error_details": "unable to validate governance.proposal.freeform.requiredMajority: expect <= 1 got 1.1",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredMajorityLP",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate governance.proposal.updateMarket.requiredMajorityLP: expect >= 0 got -0.1",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredMajorityLP",
            "new_lower_value": None,
            "new_upper_value": "1.1",
            "error_details": "unable to validate governance.proposal.updateMarket.requiredMajorityLP: expect <= 1 got 1.1",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredParticipationLP",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate governance.proposal.updateMarket.requiredParticipationLP: expect >= 0 got -0.1",
        },
        {
            "param_string": "governance.proposal.updateMarket.requiredParticipationLP",
            "new_lower_value": None,
            "new_upper_value": "1.1",
            "error_details": "unable to validate governance.proposal.updateMarket.requiredParticipationLP: expect <= 1 got 1.1",
        },
        {
            "param_string": "governance.proposal.updateMarket.minProposerEquityLikeShare",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: expect >= 0 got -0.1",
        },
        {
            "param_string": "governance.proposal.updateMarket.minProposerEquityLikeShare",
            "new_lower_value": None,
            "new_upper_value": "1.1",
            "error_details": "unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: expect <= 1 got 1.1",
        },
        {
            "param_string": "market.liquidityProvision.minLpStakeQuantumMultiple",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: expect > 0 got -0.1",
        },
        {
            "param_string": "market.liquidityProvision.minLpStakeQuantumMultiple",
            "new_lower_value": None,
            "new_upper_value": "1e11",
            "error_details": "unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: expect < 10000000000 got 100000000000",
        },
        {
            "param_string": "network.validators.ersatz.rewardFactor",
            "new_lower_value": "-0.1",
            "new_upper_value": None,
            "error_details": "unable to validate network.validators.ersatz.rewardFactor: expect >= 0 got -0.1",
        },
        {
            "param_string": "network.validators.ersatz.rewardFactor",
            "new_lower_value": None,
            "new_upper_value": "1.1",
            "error_details": "unable to validate network.validators.ersatz.rewardFactor: expect <= 1 got 1.1",
        },
        {
            "param_string": "network.validators.multisig.numberOfSigners",
            "new_lower_value": None,
            "new_upper_value": "501",
            "error_details": "unable to validate network.validators.multisig.numberOfSigners: expect <= 500 got 501, expect <= 5 (network.validators.tendermint.number * 1) got 501",
        },
        {
            "param_string": "network.validators.tendermint.number",
            "new_lower_value": None,
            "new_upper_value": "501",
            "error_details": "unable to validate network.validators.tendermint.number: expect <= 500 got 501",
        },
        {
            "param_string": "network.validators.incumbentBonus",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate network.validators.incumbentBonus: expect >= 0 got -1",
        },
        {
            "param_string": "spam.protection.maxUserTransfersPerEpoch",
            "new_lower_value": "-9223372036854775808",
            "new_upper_value": None,
            "error_details": "unable to validate spam.protection.maxUserTransfersPerEpoch: expect >= 0 got -9223372036854775808",
        },
        {
            "param_string": "spam.protection.maxUserTransfersPerEpoch",
            "new_lower_value": None,
            "new_upper_value": "9223372036854775808",
            "error_details": 'unable to validate spam.protection.maxUserTransfersPerEpoch: strconv.ParseInt: parsing "9223372036854775808": value out of range',
        },
        {
            "param_string": "spam.pow.numberOfPastBlocks",
            "new_lower_value": "4",
            "new_upper_value": None,
            "error_details": "unable to validate spam.pow.numberOfPastBlocks: expect >= 5 got 4",
        },
        {
            "param_string": "spam.pow.numberOfPastBlocks",
            "new_lower_value": None,
            "new_upper_value": "501",
            "error_details": "unable to validate spam.pow.numberOfPastBlocks: expect <= 500 got 501",
        },
        {
            "param_string": "transfer.minTransferQuantumMultiple",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate transfer.minTransferQuantumMultiple: expect >= 0 got -1",
        },
        {
            "param_string": "transfer.fee.factor",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate transfer.fee.factor: expect >= 0 got -1",
        },
        {
            "param_string": "transfer.fee.factor",
            "new_lower_value": None,
            "new_upper_value": "2",
            "error_details": "unable to validate transfer.fee.factor: expect <= 1 got 2",
        },
        {
            "param_string": "reward.staking.delegation.minimumValidatorStake",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate reward.staking.delegation.minimumValidatorStake: expect >= 0 got -1",
        },
        {
            "param_string": "reward.staking.delegation.optimalStakeMultiplier",
            "new_lower_value": "0",
            "new_upper_value": None,
            "error_details": "unable to validate reward.staking.delegation.optimalStakeMultiplier: expect >= 1 got 0",
        },
        {
            "param_string": "reward.staking.delegation.delegatorShare",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate reward.staking.delegation.delegatorShare: expect >= 0 got -1",
        },
        {
            "param_string": "reward.staking.delegation.delegatorShare",
            "new_lower_value": "2",
            "new_upper_value": None,
            "error_details": "unable to validate reward.staking.delegation.delegatorShare: expect <= 1 got 2",
        },
        {
            "param_string": "market.liquidity.stakeToCcyVolume",
            "new_lower_value": "-1",
            "new_upper_value": None,
            "error_details": "unable to validate market.liquidity.stakeToCcyVolume: expect >= 0 got -1",
        },
        {
            "param_string": "market.liquidity.stakeToCcyVolume",
            "new_lower_value": None,
            "new_upper_value": "101",
            "error_details": "unable to validate market.liquidity.stakeToCcyVolume: expect <= 100 got 101",
        },
    ]

    pool = utils.return_pool()
    raw_results = []
    results = []
    for param in params:
        raw_results.append(pool.apply_async(run_change_network_param_test, (context, param)))

    for raw_result in raw_results:
        result = raw_result.get()
        results.append(result)

    rejection_reason_results = [x[0]["passed"] for x in results]
    rejection_error_details = [x[1]["passed"] for x in results]
    all_tests_rejection_reason_passed = False not in rejection_reason_results
    all_tests_error_details_passed = False not in rejection_error_details

    assert (
        all_tests_error_details_passed
    ), "The following tests marked with 'passed': False have failed meaning the param change was not rejected.: {}.".format(
        [
            f'actual_error_details: {x[1]["actual_error_details"]} != expected_error_details: {x[1]["expected_error_details"]}'
            for x in results
            if not x[1].get("passed")
        ]
    )
    assert (
        all_tests_rejection_reason_passed
    ), "The following tests marked with 'passed': False have failed meaning the param change was not rejected.: {}.".format(
        [
            f'actual_rejection_reason: {x[0]["actual_rejection_reason"]} != expected_rejection_reason: {x[0]["expected_rejection_reason"]}'
            for x in results
            if not x[1].get("passed")
        ]
    )


def run_change_network_param_test(context, param):
    new_value = None
    if param.get("new_lower_value") is not None:
        new_value = param.get("new_lower_value")

    if param.get("new_upper_value") is not None:
        new_value = param.get("new_upper_value")

    if new_value is None:
        raise AssertionError(
            f"Values for new_lower_value or new_upper_value not specified for {param.get('param_string')}. "
            f"Please specify corresponding values in the params dictionary of the test."
        )

    # Change param and increased teh timeoffset to 1 second to prevent false fails
    rejected_param_change = NetworkParam(
        context,
        keyChange=param.get("param_string"),
        valChange=new_value,
        closeTimeOffset=PROPOSAL_BASE_TIME + 1,
        enactTimeOffset=PROPOSAL_BASE_TIME + 1,
    )
    proposer = context["valid_proposer"][0][0]

    # Get proposal rejection reason and error details
    rejected_param_change.propose(proposer, voter_profile=proposer, proposal_exception_expected=True)
    rejection_reason = "PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED"

    # Use this to add to the assert_rejection_reason all the cases where the test is passing and where it is failing
    # pytest assert is avoided here in order not to fail the entire test if one of the param test does not pass
    if rejected_param_change.rejection_reason == rejection_reason:
        return_rejection_reason = {
            "passed": True,
            "new_value": new_value,
            "actual_rejection_reason": rejected_param_change.rejection_reason,
            "expected_rejection_reason": rejection_reason,
        }
    else:
        return_rejection_reason = {
            "passed": False,
            "new_value": new_value,
            "actual_rejection_reason": rejected_param_change.rejection_reason,
            "expected_rejection_reason": rejection_reason,
        }

    # Use this to add to the assert_error_details all the cases where the test is passing and where it is failing
    # pytest assert is avoided here in order not to fail the entire test if one of the param test does not pass
    if rejected_param_change.error_details == param.get("error_details"):
        return_error_code = {
            "passed": True,
            "new_value": new_value,
            "actual_error_details": rejected_param_change.error_details,
            "expected_error_details": param.get("error_details"),
        }

    else:
        return_error_code = {
            "passed": False,
            "new_value": new_value,
            "actual_error_details": rejected_param_change.error_details,
            "expected_error_details": param.get("error_details"),
        }

    return (return_rejection_reason, return_error_code)


@pytest.mark.full
@pytest.mark.network_params
def test_market_triggering_ratio_update_affects_auction_entry(context, proposer, traders):
    """
    0035-LIQM-010
    When the market parameter triggeringRatio for an existing market is updated via governance, the next time conditions
    for entering auction are evaluated, the new triggering ratio is applied.

    When proposing a new market if the triggering_ratio is not supplied then the current value
    of market.liquidity.targetstake.triggering.ratio is used in its place. (0035-LIQM-011)

    """

    # ensure when triggering_ratio not supplied the proposal picks up the NP
    governMod.param_change(context, keyChange="market.liquidity.targetstake.triggering.ratio", valChange="0.01")
    # setup a new market and retrieve a couple of context traders
    tr1, tr2 = traders[:2]

    market = governMod.Market(context, proposer, triggering_ratio="")
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    assert (
        marketsTrading.get_market(market.id)["liquidityMonitoringParameters"]["triggeringRatio"] == "0.01"
    ), f"Market proposal didnt take the market.liquidity.targetstake.triggering.ratio value"

    # update network param to a safe value that will keep market continuous after trade
    governMod.param_change(context, keyChange="market.liquidity.targetstake.triggering.ratio", valChange="0.2")
    # create some open interest to potentially trigger a liquidity auction
    order_profile_dict = [
        {"market": market.id, "size": 51_000, "price": 1000, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "size": 51_000, "price": 1000, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    ordersMod.WaitOrderFilled(order_list[1][0])
    marketsTrading.wait_for_market_data_update(market.id, "targetStake", "14100332250000000000000000")

    # make sure we're still active
    marketsTrading.wait_for_market_state(market.id, "STATE_ACTIVE")

    # update net param to re-evaluate the calculation for target stake and go into auction
    # defaults are "liquidityMonitoringParameters":{"targetStakeParameters":{"timeWindow":"10","scalingFactor":5},"triggeringRatio":"0","auctionExtension":"1"}
    liq_mon_triggers = {"triggering_ratio": 0.2, "scaling_factor": 5, "time_window": "10", "auction_extension": "1"}
    umarket = governMod.UpdateMarket(context, marketId=market.id, proposer=proposer, liq_mon_triggers=liq_mon_triggers)
    umarket.propose(proposer)

    marketsTrading.wait_for_market_state(market.id, "STATE_SUSPENDED")
