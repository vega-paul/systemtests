import pytest
import json

from modules.govMod import governMod
from modules.govMod.governMod import check_network_param, NetworkParam
from modules.lnlMod import lnlMod
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import limit_order_submit
from modules.utils import utils
from modules.vegacapsule.network import Network

from modules.networkMod.networkMod import GetNetworkParams
from modules.networkMod import networkMod
from settings import *
from modules.marketTrad import marketsTrading
import threading

@pytest.fixture(autouse=True, scope='module')
def setup(context, proposer):
    proposal_dict = [{"proposer": proposer, "keyChange": "spam.protection.max.votes", "valChange": 1000},
                     {"proposer": proposer, "keyChange": "spam.protection.proposal.min.tokens", "valChange": 1},
                     {"proposer": proposer, "keyChange": "spam.protection.max.proposals", "valChange": 1000},
                     ]
    utils.submit_to_pool(context, governMod.param_change, proposal_dict)

    min_proposal_token = governMod.token_threshold(type='NetworkParam')
    stake_holder_profiles = [
        ('threshold_proposer', 1, min_proposal_token),
    ]
    logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['threshold_proposer_traders'] = [x[0] for x in context['threshold_proposer']]
    context['np_min_proposal_token'] = min_proposal_token


@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_queried(context):
    """
        All network parameter set in genesis.json can be queried and the values returned are the correct ones
        (unless overridden by LNL checkpoint value). (0054-NETP-001)
    """
    loaded_network_paramaters = Network.current_network_genesis_as_json().get('app_state').get('network_parameters')
    network_parameters = GetNetworkParams().get('networkParameters')
    exception_list = ['spam.protection.max.proposals', 'spam.protection.max.votes',
                      'spam.protection.proposal.min.tokens',
                      'spam.protection.voting.min.tokens']
    for key, value in loaded_network_paramaters.items():
        if key not in exception_list:
            assert {'key': key, 'value': value} in network_parameters, f" {key=},  {value=} failed!"
        logging.info(f" {key=},  {value=} passed!")


@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_overridden_by_checkpoint(context):
    """
        All network parameter set in genesis.json can be queried and the values returned are the correct ones
        (unless overridden by LNL checkpoint value). (0054-NETP-001)
    """
    epoch_length_param = 'validators.epoch.length'

    governMod.param_change(context, epoch_length_param, '30s')

    epoch_length_param_initial = networkMod.get_network_param(epoch_length_param).network_parameter.value
    logging.info(f'{epoch_length_param_initial}')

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
    assert epoch_length_param_after == '5s'


@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_blockchains_ethereumConfig(context):
    param_string = 'blockchains.ethereumConfig'
    network_parameters = GetNetworkParams().get('networkParameters')

    # get the values and types of the blockchains.ethereumConfig param
    blockchain_ethereum_config = list(filter(lambda item: item.get('key') == param_string, network_parameters))[0]
    value = blockchain_ethereum_config.get('value')
    network_id_type = type(json.loads(value).get('network_id')).__name__
    chain_id_type = type(json.loads(value).get('chain_id')).__name__

    collateral_bridge_contract = json.loads(value).get('collateral_bridge_contract')
    collateral_bridge_contract_type = type(json.loads(value).get('collateral_bridge_contract')).__name__
    address_type = type(collateral_bridge_contract.get('address')).__name__
    confirmations_type = type(json.loads(value).get('confirmations')).__name__

    staking_bridge_contract = json.loads(value).get('staking_bridge_contract')
    staking_bridge_contract_type = type(json.loads(value).get('staking_bridge_contract')).__name__
    staking_bridge_address_type = type(staking_bridge_contract.get('address')).__name__
    staking_bridge_deployment_block_height_type = type(staking_bridge_contract.get('deployment_block_height')).__name__

    token_vesting_contract = json.loads(value).get('token_vesting_contract')
    token_vesting_contract_type = type(json.loads(value).get('token_vesting_contract')).__name__
    token_vesting_address_type = type(token_vesting_contract.get('address')).__name__
    token_vesting_deployment_block_height_type = type(token_vesting_contract.get('deployment_block_height')).__name__

    multisig_control_contract = json.loads(value).get('multisig_control_contract')
    multisig_control_contract_type = type(json.loads(value).get('multisig_control_contract')).__name__
    multisig_control_address_type = type(multisig_control_contract.get('address')).__name__
    multisig_deployment_block_height_type = type(multisig_control_contract.get('deployment_block_height')).__name__

    # assert the types of the blockchains.ethereumConfig param
    assert network_id_type == 'str'
    assert chain_id_type == 'str'
    assert collateral_bridge_contract_type == 'dict'
    assert address_type == 'str'
    assert confirmations_type == 'int'
    assert staking_bridge_contract_type == 'dict'
    assert staking_bridge_address_type == 'str'
    assert staking_bridge_deployment_block_height_type == 'int'
    assert token_vesting_contract_type == 'dict'
    assert token_vesting_address_type == 'str'
    assert token_vesting_deployment_block_height_type == 'int'
    assert multisig_control_contract_type == 'dict'
    assert multisig_control_address_type == 'str'
    assert multisig_deployment_block_height_type == 'int'


@pytest.mark.parametrize('key_to_replace, value_to_replace', [
    ('network_id', '14'),
    ('chain_id', '14'),
])
@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_blockchains_ethereum_config_restricted(context, key_to_replace, value_to_replace):
    """
        For blockchains.ethereumConfig set in genesis.json a governance proposal to change this parameter
        will be rejected with a rejection error network parameter update disabled for blockchains.ethereumConfig.
        (0054-NETP-002)
    """

    param_string = 'blockchains.ethereumConfig'
    network_parameters = GetNetworkParams().get('networkParameters')

    # replace the values in the keys one by one with unwanted values
    blockchain_ethereum_config = list(filter(lambda item: item.get('key') == param_string, network_parameters))[0]
    value = json.loads(blockchain_ethereum_config.get('value'))
    value.update({key_to_replace: value_to_replace})
    blockchain_ethereum_config.update({'value': value})

    # try to change the param to an unwanted value
    networkMod.stakeholders(context)
    proposer = context['valid_proposer'][0][0]
    rejected_proposal = NetworkParam(context, keyChange=param_string,
                                     valChange=str(blockchain_ethereum_config))

    rejected_proposal.propose(proposer, voter_profile=proposer, state='Enacted', wallet_exception_expected=True)
    assert rejected_proposal.wallet_exception == '{"error":"network parameter update disabled for blockchains.ethereumConfig"}'


@pytest.mark.parametrize(
    'search_level_param, initial_margin_param, collateral_release_param, rejection_reason_param, error_details_param', [
        (1.1, 1.2, 1.4, None, False),
        (1.1, 1.4, 1.2, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
        (1.2, 1.1, 1.4, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
        (1.4, 1.2, 1.1, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
        (1.2, 1.4, 1.1, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
        (1.4, 1.1, 1.2, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
        (1.4, 1.6, 1.6, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
        (1.2, 1.2, 1.4, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
        (1.4, 1.4, 1.4, 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED', True),
    ])
@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_market_margin_scaling_factors(context, search_level_param, initial_margin_param,
                                                          collateral_release_param, rejection_reason_param,
                                                          error_details_param):
    """
        For market.margin.scalingFactors set in genesis.json or in a governance proposal
        we validate the format and the fact that "1.0 <= search <= initial <= release";
        if these are invalid a useful error is returned. (0054-NETP-003)
    """

    param_string = 'market.margin.scalingFactors'
    network_parameters = GetNetworkParams().get('networkParameters')

    # get the value of the market.margin.scalingFactors param
    scaling_factors_param = list(filter(lambda item: item.get('key') == param_string, network_parameters))

    # get the search_level value inside the param
    search_level = json.loads(scaling_factors_param[0].get('value')).get('search_level')

    # get the initial_margin value inside the param
    initial_margin = json.loads(scaling_factors_param[0].get('value')).get('initial_margin')

    # get the collateral_release value inside the param
    collateral_release = json.loads(scaling_factors_param[0].get('value')).get('collateral_release')
    logging.info(f'{scaling_factors_param=}')

    # assert that "1.0 <= search <= initial <= release"
    assert 1.0 < search_level < initial_margin < collateral_release

    new_value = '{' + f'"search_level": {search_level_param}, "initial_margin": {initial_margin_param}, "collateral_release": {collateral_release_param}' + '}'

    networkMod.stakeholders(context)
    proposer = context['valid_proposer'][0][0]
    rejected_proposal = NetworkParam(context, keyChange=param_string, valChange=new_value)

    rejected_proposal.propose(proposer, voter_profile=proposer, state='Enacted',
                              proposal_exception_expected=True)

    if rejection_reason_param is not None:
        assert rejected_proposal.rejection_reason == rejection_reason_param

    if error_details_param:
        assert rejected_proposal.error_details == 'unable to validate market.margin.scalingFactors: invalid scaling factors (searchLevel < initialMargin < collateralRelease)'


@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_market_monitor_price_default_param(context):
    """
        For market.monitor.price.defaultParameters set in genesis.json
        or in a governance proposal we validate the format;
        if these are invalid a useful error is returned. (0054-NETP-004)
    """

    param_string = 'market.monitor.price.defaultParameters'

    new_value = '{"triggers": [{"auction_extension": 300, "horizon": 43200, "probability": "0.9999999"}]}'
    governMod.param_change(context=context, keyChange=param_string, valChange=new_value)

    network_parameters = GetNetworkParams().get('networkParameters')

    # get the value of the market.monitor.price.defaultParameters param
    market_monitor_price_default_param = list(filter(lambda item: item.get('key') == param_string, network_parameters))

    # get the auction_extension value inside the param
    auction_extension = json.loads(market_monitor_price_default_param[0].get('value')).get('triggers')[0].get(
        'auction_extension')

    # get the horizon value inside the param
    horizon = json.loads(market_monitor_price_default_param[0].get('value')).get('triggers')[0].get('horizon')

    # get the probability value inside the param
    probability = json.loads(market_monitor_price_default_param[0].get('value')).get('triggers')[0].get('probability')

    assert type(auction_extension).__name__ == 'int'
    assert type(horizon).__name__ == 'int'
    assert type(probability).__name__ == 'str'

    rejection_reason_string = 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED'
    error_details_string = [
        'unable to validate market.monitor.price.defaultParameters: unable to unmarshal value, json: cannot unmarshal ',
        '', ' into Go struct field ', '', ' of type ', '']

    # new value to be used to cause the rejection
    new_value_auction_extension = '{"triggers": [{"auction_extension": "300", "horizon": 43200, "probability": "0.9999999"}]}'

    # compose error string
    error_details_string[1] = 'string'
    error_details_string[3] = 'PriceMonitoringTrigger.triggers.auction_extension'
    error_details_string[5] = 'int64'

    networkMod.stakeholders(context)
    proposer = context['valid_proposer'][0][0]
    rejected_proposal_auction_extension = NetworkParam(context, keyChange=param_string,
                                                       valChange=new_value_auction_extension)

    rejected_proposal_auction_extension.propose(proposer, voter_profile=proposer, state='Enacted',
                                                proposal_exception_expected=True)

    assert rejected_proposal_auction_extension.rejection_reason == rejection_reason_string
    assert rejected_proposal_auction_extension.error_details == ''.join(error_details_string)

    # new value to be used to cause the rejection
    new_value_horizon = '{"triggers": [{"auction_extension": 300, "horizon": "43200", "probability": "0.9999999"}]}'

    # compose error string
    error_details_string[1] = 'string'
    error_details_string[3] = 'PriceMonitoringTrigger.triggers.horizon'
    error_details_string[5] = 'int64'
    rejected_proposal_horizon = NetworkParam(context, keyChange=param_string,
                                             valChange=new_value_horizon)

    rejected_proposal_horizon.propose(proposer, voter_profile=proposer, state='Enacted',
                                      proposal_exception_expected=True)
    assert rejected_proposal_horizon.rejection_reason == rejection_reason_string
    assert rejected_proposal_horizon.error_details == ''.join(error_details_string)

    # new value to be used to cause the rejection
    new_value_probability = '{"triggers": [{"auction_extension": 300, "horizon": 43200, "probability": 0.9999999}]}'

    # compose error string
    error_details_string[1] = 'number'
    error_details_string[3] = 'PriceMonitoringTrigger.triggers.probability'
    error_details_string[5] = 'string'
    rejected_proposal_probability = NetworkParam(context, keyChange=param_string,
                                                 valChange=new_value_probability)

    rejected_proposal_probability.propose(proposer, voter_profile=proposer, state='Enacted',
                                          proposal_exception_expected=True)

    assert rejected_proposal_probability.rejection_reason == rejection_reason_string
    assert rejected_proposal_probability.error_details == ''.join(error_details_string)

# @pytest.mark.parametrize(
#     'param_string, spec_lower_bound, spec_upper_bound, new_lower_value, new_upper_value, error_details', [
#         ('market.liquidity.providers.fee.distributionTimeStep', '1', 'Unlimited', '-1s', None, 'unable to validate market.liquidity.providers.fee.distributionTimeStep: expect >= 0s got -1s'),
#         ('market.liquidity.providers.fee.distributionTimeStep', '1', 'Unlimited', None, '43800m', 'unable to validate market.liquidity.providers.fee.distributionTimeStep: expect <= 720h0m0s got 730h0m0s'),
#         ('market.liquidity.probabilityOfTrading.tau.scaling', '1', 'Unlimited', '0', None, 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect >= 1 got 0'),
#         ('market.liquidity.probabilityOfTrading.tau.scaling', '1', 'Unlimited', None, '1001', 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect <= 1000 got 1001'),
#         ('market.liquidity.minimum.probabilityOfTrading.lpOrders', '1', 'Unlimited', '1e-13', None, 'unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: expect >= 0.000000000001 got 0.0000000000001'),
#         ('market.liquidity.minimum.probabilityOfTrading.lpOrders', '1', 'Unlimited', None, '0.2', 'unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: expect <= 0.1 got 0.2'),
#
#         #dunno yet how to test these - NewJSON(&proto.PriceMonitoringParameters{}, checks.PriceMonitoringParametersAuctionExtension(5*time.Second, 30*24*time.Hour), checks.PriceMonitoringParametersHorizon(5*time.Second, 30*24*time.Hour), checks.PriceMonitoringParametersProbability(num.DecimalFromFloat(0.9), num.DecimalOne())).Mutable(true).MustUpdate(`{"triggers": []}`),
#         # ('market.monitor.price.defaultParameters', '1', 'Unlimited', '1e-12', None, 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect >= 1 got 0'),
#         # ('market.monitor.price.defaultParameters', '1', 'Unlimited', None, '0.2', 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect <= 1000 got 1001'),
#
#         ('governance.proposal.freeform.minProposerBalance', '1', 'Unlimited', '0', None, 'unable to validate governance.proposal.freeform.minProposerBalance: expect >= 1 got 0'),
#         ('governance.proposal.freeform.minProposerBalance', '1', 'Unlimited', None, '115792089237316195423570985008687907853269984665640564039457584007913129639935', 'unable to validate governance.proposal.freeform.minProposerBalance: expect < 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639935'),
#
#         ('governance.proposal.freeform.minVoterBalance', '1', 'Unlimited', '0', None, 'unable to validate governance.proposal.freeform.minVoterBalance: expect >= 1 got 0'),
#         ('governance.proposal.freeform.minVoterBalance', '1', 'Unlimited', None, '115792089237316195423570985008687907853269984665640564039457584007913129639935', 'unable to validate governance.proposal.freeform.minVoterBalance: expect < 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639935'),
#
#         ('governance.proposal.freeform.maxClose', '1', 'Unlimited', '0s', None, 'unable to validate governance.proposal.freeform.maxClose: expect >= 1s got 0s'),
#         ('governance.proposal.freeform.maxClose', '1', 'Unlimited', None, '525601m', 'unable to validate governance.proposal.freeform.maxClose: expect <= 8760h0m0s got 8760h1m0s'),
#
#         ('governance.proposal.freeform.requiredMajority', '1', 'Unlimited', '-0.1', None, 'unable to validate governance.proposal.freeform.requiredMajority: expect >= 0 got -0.1'),
#         ('governance.proposal.freeform.requiredMajority', '1', 'Unlimited', None, '1.1', 'unable to validate governance.proposal.freeform.requiredMajority: expect <= 1 got 1.1'),
#
#         ('governance.proposal.updateMarket.requiredMajorityLP', '1', 'Unlimited', '-0.1', None, 'unable to validate governance.proposal.updateMarket.requiredMajorityLP: expect >= 0 got -0.1'),
#         ('governance.proposal.updateMarket.requiredMajorityLP', '1', 'Unlimited', None, '1.1', 'unable to validate governance.proposal.updateMarket.requiredMajorityLP: expect <= 1 got 1.1'),
#
#         ('governance.proposal.updateMarket.requiredParticipationLP', '1', 'Unlimited', '-0.1', None, 'unable to validate governance.proposal.updateMarket.requiredParticipationLP: expect >= 0 got -0.1'),
#         ('governance.proposal.updateMarket.requiredParticipationLP', '1', 'Unlimited', None, '1.1', 'unable to validate governance.proposal.updateMarket.requiredParticipationLP: expect <= 1 got 1.1'),
#
#         ('governance.proposal.updateMarket.minProposerEquityLikeShare', '1', 'Unlimited', '-0.1', None, 'unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: expect >= 0 got -0.1'),
#         ('governance.proposal.updateMarket.minProposerEquityLikeShare', '1', 'Unlimited', None, '1.1', 'unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: expect <= 1 got 1.1'),
#
#         ('market.liquidityProvision.minLpStakeQuantumMultiple', '1', 'Unlimited', '-0.1', None, 'unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: expect > 0 got -0.1'),
#         ('market.liquidityProvision.minLpStakeQuantumMultiple', '1', 'Unlimited', None, '1e11', 'unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: expect < 10000000000 got 100000000000'),
#
#         ('network.validators.ersatz.rewardFactor', '1', 'Unlimited', '-0.1', None, 'unable to validate network.validators.ersatz.rewardFactor: expect >= 0 got -0.1'),
#         ('network.validators.ersatz.rewardFactor', '1', 'Unlimited', None, '1.1', 'unable to validate network.validators.ersatz.rewardFactor: expect <= 1 got 1.1'),
#
#         #overflow issue
#         #('network.validators.multisig.numberOfSigners', '1', 'Unlimited', '-1', None, 'unable to validate network.validators.multisig.numberOfSigners: expect >= 0 got -1'),
#         ('network.validators.multisig.numberOfSigners', '1', 'Unlimited', None, '501', 'unable to validate network.validators.multisig.numberOfSigners: expect <= 500 got 501'),
#
#         #overflow issue
#         # ('network.validators.tendermint.number', '1', 'Unlimited', '-1', None, 'unable to validate network.validators.tendermint.number: expect >= 0 got -1'),
#         ('network.validators.tendermint.number', '1', 'Unlimited', None, '501', 'unable to validate network.validators.tendermint.number: expect <= 500 got 501'),
#
#         ('network.validators.incumbentBonus', '1', 'Unlimited', '-1', None, 'unable to validate network.validators.incumbentBonus: expect >= 0 got -1'),
#         #TBD
#         #('network.validators.incumbentBonus', '1', 'Unlimited', None, '1157920892373161954235709850086879078532699846656405640394575840079131296399367', 'unable to validate network.validators.incumbentBonus: expect <= 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639936'),
#
#         #TBD
#         # ('network.validators.ersatz.multipleOfTendermintValidators', '1', 'Unlimited', '-1', None, 'unable to validate network.validators.ersatz.multipleOfTendermintValidators: expect >= 0 got -1'),
#
#         #TBD -1 accepted
#         # ('network.validators.minimumEthereumEventsForNewValidator', '1', 'Unlimited', '-1', None, 'unable to validate network.validators.minimumEthereumEventsForNewValidator: expect >= 1 got 0'),
#         #TBD - it does not trigger the validation
#         #('network.validators.minimumEthereumEventsForNewValidator', '1', 'Unlimited', None, '115792089237316195423570985008687907853269984665640564039457584007913129639935', 'unable to validate network.validators.ersatz.multipleOfTendermintValidators: expect <= 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639937'),
#
#         # delay accepted as -1s
#         # ('network.floatingPointUpdates.delay', '1', 'Unlimited', '-1s', None, 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect >= 1 got 0'),
#
#         ('spam.protection.maxUserTransfersPerEpoch', '1', 'Unlimited', '-9223372036854775808', None, 'unable to validate spam.protection.maxUserTransfersPerEpoch: expect >= 0 got -9223372036854775808'),
#         ('spam.protection.maxUserTransfersPerEpoch', '1', 'Unlimited', None, '9223372036854775808', 'unable to validate spam.protection.maxUserTransfersPerEpoch: strconv.ParseInt: parsing "9223372036854775808": value out of range'),
#
#         #hash function cannot validate that
#         # ('spam.pow.hashFunction', '1', 'Unlimited', '1e-12', None, 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect >= 1 got 0'),
#         # ('spam.pow.hashFunction', '1', 'Unlimited', None, '0.2', 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect <= 1000 got 1001'),
#
#         ('spam.pow.numberOfPastBlocks', '1', 'Unlimited', '4', None, 'unable to validate spam.pow.numberOfPastBlocks: expect >= 5 got 4'),
#         ('spam.pow.numberOfPastBlocks', '1', 'Unlimited', None, '501', 'unable to validate spam.pow.numberOfPastBlocks: expect <= 500 got 501'),
#
#         # negative value accepted -1 - overflow to 2^256-1 - boolean
#         # ('spam.pow.increaseDifficulty', '1', 'Unlimited', '-1', None, 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect >= 1 got 0'),
#         # ('spam.pow.increaseDifficulty', '1', 'Unlimited', None, '115792089237316195423570985008687907853269984665640564039457584007913129639935', 'unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect <= 1000 got 1001'),
#
#         ('transfer.minTransferQuantumMultiple', '1', 'Unlimited', '-1', None, 'unable to validate transfer.minTransferQuantumMultiple: expect >= 0 got -1'),
#
#         ('transfer.fee.factor', '1', 'Unlimited', '-1', None, 'unable to validate transfer.fee.factor: expect >= 0 got -1'),
#         ('transfer.fee.factor', '1', 'Unlimited', None, '2', 'unable to validate transfer.fee.factor: expect <= 1 got 2'),
#
#
#         # ('spam.protection.max.votes', '1', 'Unlimited', '0', None, 'unable to validate spam.protection.max.votes: expect >= 1 got 0'),
#         # ('spam.protection.max.votes', '1', 'Unlimited', None, '9223372036854775808', 'unable to validate spam.protection.max.votes: strconv.ParseInt: parsing "9223372036854775808": value out of range'),
#         # ('spam.protection.voting.min.tokens', '1.0', 'Unlimited', '0', None, 'unable to validate spam.protection.voting.min.tokens: expect >= 1 got 0'),
#         # ('spam.protection.voting.min.tokens', '1.0', 'Unlimited', None, str(1.79769313486231570814527423731704356798070e+309 + 1), 'unable to validate spam.protection.voting.min.tokens: strconv.ParseInt: parsing "9223372036854775808": value out of range'),
#         # ('spam.protection.max.proposals', '1', 'Unlimited', '0', None, 'unable to validate spam.protection.max.proposals: expect >= 1 got 0'),
#         # ('spam.protection.max.proposals', '1', 'Unlimited', None, '9223372036854775808', 'unable to validate spam.protection.max.proposals: strconv.ParseInt: parsing "9223372036854775808": value out of range')
#
#     ]
# )
@pytest.mark.network_infra
@pytest.mark.network_params
def test_network_parameters_parameter_ranges(context):
    """
        All network parameter ranges, as specified in the defaults file,
        are not able to be set less or greater than the range boundaries. (0054-NETP-006)
    """
    params = [
              {"param_string": "market.liquidity.providers.fee.distributionTimeStep", "new_lower_value": "-1s",
               "new_upper_value": None,
               "error_details": "unable to validate market.liquidity.providers.fee.distributionTimeStep: expect >= 0s got -1s"},
              {"param_string": "market.liquidity.providers.fee.distributionTimeStep", "new_lower_value": None,
               "new_upper_value": "43800m",
               "error_details": "unable to validate market.liquidity.providers.fee.distributionTimeStep: expect <= 720h0m0s got 730h0m0s"},
              {"param_string": "market.liquidity.probabilityOfTrading.tau.scaling", "new_lower_value": "0",
               "new_upper_value": None,
               "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect >= 1 got 0"},
              {"param_string": "market.liquidity.probabilityOfTrading.tau.scaling", "new_lower_value": None,
               "new_upper_value": "1001",
               "error_details": "unable to validate market.liquidity.probabilityOfTrading.tau.scaling: expect <= 1000 got 1001"},
              {"param_string": "market.liquidity.minimum.probabilityOfTrading.lpOrders", "new_lower_value": "1e-13",
               "new_upper_value": None,
               "error_details": "unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: expect >= 0.000000000001 got 0.0000000000001"},
              {"param_string": "market.liquidity.minimum.probabilityOfTrading.lpOrders", "new_lower_value": None,
               "new_upper_value": "0.2",
               "error_details": "unable to validate market.liquidity.minimum.probabilityOfTrading.lpOrders: expect <= 0.1 got 0.2"},
              {"param_string": "governance.proposal.freeform.minProposerBalance", "new_lower_value": "0",
               "new_upper_value": None,
               "error_details": "unable to validate governance.proposal.freeform.minProposerBalance: expect >= 1 got 0"},
              {"param_string": "governance.proposal.freeform.minProposerBalance", "new_lower_value": None,
               "new_upper_value": "115792089237316195423570985008687907853269984665640564039457584007913129639935",
               "error_details": "unable to validate governance.proposal.freeform.minProposerBalance: expect < 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639935"},
              {"param_string": "governance.proposal.freeform.minVoterBalance", "new_lower_value": "0",
               "new_upper_value": None,
               "error_details": "unable to validate governance.proposal.freeform.minVoterBalance: expect >= 1 got 0"},
              {"param_string": "governance.proposal.freeform.minVoterBalance", "new_lower_value": None,
               "new_upper_value": "115792089237316195423570985008687907853269984665640564039457584007913129639935",
               "error_details": "unable to validate governance.proposal.freeform.minVoterBalance: expect < 115792089237316195423570985008687907853269984665640564039457584007913129639935 got 115792089237316195423570985008687907853269984665640564039457584007913129639935"},
              {"param_string": "governance.proposal.freeform.maxClose", "new_lower_value": "0s",
               "new_upper_value": None,
               "error_details": "unable to validate governance.proposal.freeform.maxClose: expect >= 1s got 0s"},
              {"param_string": "governance.proposal.freeform.maxClose", "new_lower_value": None,
               "new_upper_value": "525601m",
               "error_details": "unable to validate governance.proposal.freeform.maxClose: expect <= 8760h0m0s got 8760h1m0s"},
              {"param_string": "governance.proposal.freeform.requiredMajority", "new_lower_value": "-0.1",
               "new_upper_value": None,
               "error_details": "unable to validate governance.proposal.freeform.requiredMajority: expect >= 0 got -0.1"},
              {"param_string": "governance.proposal.freeform.requiredMajority", "new_lower_value": None,
               "new_upper_value": "1.1",
               "error_details": "unable to validate governance.proposal.freeform.requiredMajority: expect <= 1 got 1.1"},
              {"param_string": "governance.proposal.updateMarket.requiredMajorityLP", "new_lower_value": "-0.1",
               "new_upper_value": None,
               "error_details": "unable to validate governance.proposal.updateMarket.requiredMajorityLP: expect >= 0 got -0.1"},
              {"param_string": "governance.proposal.updateMarket.requiredMajorityLP", "new_lower_value": None,
               "new_upper_value": "1.1",
               "error_details": "unable to validate governance.proposal.updateMarket.requiredMajorityLP: expect <= 1 got 1.1"},
              {"param_string": "governance.proposal.updateMarket.requiredParticipationLP", "new_lower_value": "-0.1",
               "new_upper_value": None,
               "error_details": "unable to validate governance.proposal.updateMarket.requiredParticipationLP: expect >= 0 got -0.1"},
              {"param_string": "governance.proposal.updateMarket.requiredParticipationLP", "new_lower_value": None,
               "new_upper_value": "1.1",
               "error_details": "unable to validate governance.proposal.updateMarket.requiredParticipationLP: expect <= 1 got 1.1"},
              {"param_string": "governance.proposal.updateMarket.minProposerEquityLikeShare", "new_lower_value": "-0.1",
               "new_upper_value": None,
               "error_details": "unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: expect >= 0 got -0.1"},
              {"param_string": "governance.proposal.updateMarket.minProposerEquityLikeShare", "new_lower_value": None,
               "new_upper_value": "1.1",
               "error_details": "unable to validate governance.proposal.updateMarket.minProposerEquityLikeShare: expect <= 1 got 1.1"},
              {"param_string": "market.liquidityProvision.minLpStakeQuantumMultiple", "new_lower_value": "-0.1",
               "new_upper_value": None,
               "error_details": "unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: expect > 0 got -0.1"},
              {"param_string": "market.liquidityProvision.minLpStakeQuantumMultiple", "new_lower_value": None,
               "new_upper_value": "1e11",
               "error_details": "unable to validate market.liquidityProvision.minLpStakeQuantumMultiple: expect < 10000000000 got 100000000000"},
              {"param_string": "network.validators.ersatz.rewardFactor", "new_lower_value": "-0.1",
               "new_upper_value": None,
               "error_details": "unable to validate network.validators.ersatz.rewardFactor: expect >= 0 got -0.1"},
              {"param_string": "network.validators.ersatz.rewardFactor", "new_lower_value": None,
               "new_upper_value": "1.1",
               "error_details": "unable to validate network.validators.ersatz.rewardFactor: expect <= 1 got 1.1"},
              {"param_string": "network.validators.multisig.numberOfSigners", "new_lower_value": None,
               "new_upper_value": "501",
               "error_details": "unable to validate network.validators.multisig.numberOfSigners: expect <= 500 got 501"},
              {"param_string": "network.validators.tendermint.number", "new_lower_value": None,
               "new_upper_value": "501",
               "error_details": "unable to validate network.validators.tendermint.number: expect <= 500 got 501"},
              {"param_string": "network.validators.incumbentBonus", "new_lower_value": "-1", "new_upper_value": None,
               "error_details": "unable to validate network.validators.incumbentBonus: expect >= 0 got -1"},
              {"param_string": "spam.protection.maxUserTransfersPerEpoch", "new_lower_value": "-9223372036854775808",
               "new_upper_value": None,
               "error_details": "unable to validate spam.protection.maxUserTransfersPerEpoch: expect >= 0 got -9223372036854775808"},
              {"param_string": "spam.protection.maxUserTransfersPerEpoch", "new_lower_value": None,
               "new_upper_value": "9223372036854775808",
               "error_details": "unable to validate spam.protection.maxUserTransfersPerEpoch: strconv.ParseInt: parsing \"9223372036854775808\": value out of range"},
              {"param_string": "spam.pow.numberOfPastBlocks", "new_lower_value": "4", "new_upper_value": None,
               "error_details": "unable to validate spam.pow.numberOfPastBlocks: expect >= 5 got 4"},
              {"param_string": "spam.pow.numberOfPastBlocks", "new_lower_value": None, "new_upper_value": "501",
               "error_details": "unable to validate spam.pow.numberOfPastBlocks: expect <= 500 got 501"},
              {"param_string": "transfer.minTransferQuantumMultiple", "new_lower_value": "-1", "new_upper_value": None,
               "error_details": "unable to validate transfer.minTransferQuantumMultiple: expect >= 0 got -1"},
              {"param_string": "transfer.fee.factor", "new_lower_value": "-1", "new_upper_value": None,
               "error_details": "unable to validate transfer.fee.factor: expect >= 0 got -1"},
              {"param_string": "transfer.fee.factor", "new_lower_value": None, "new_upper_value": "2",
               "error_details": "unable to validate transfer.fee.factor: expect <= 1 got 2"},
              {"param_string": "reward.staking.delegation.minimumValidatorStake", "new_lower_value": '-1', "new_upper_value": None,
               "error_details": "unable to validate reward.staking.delegation.minimumValidatorStake: expect >= 0 got -1"},
              {"param_string": "reward.staking.delegation.optimalStakeMultiplier", "new_lower_value": '0',
              "new_upper_value": None,
              "error_details": "unable to validate reward.staking.delegation.optimalStakeMultiplier: expect >= 1 got 0"},
              {"param_string": "reward.staking.delegation.delegatorShare", "new_lower_value": '-1',
              "new_upper_value": None,
              "error_details": "unable to validate reward.staking.delegation.delegatorShare: expect >= 0 got -1"},
              {"param_string": "reward.staking.delegation.delegatorShare", "new_lower_value": '2',
              "new_upper_value": None,
              "error_details": "unable to validate reward.staking.delegation.delegatorShare: expect <= 1 got 2"},
              {"param_string": "market.liquidity.stakeToCcyVolume", "new_lower_value": '-1',
              "new_upper_value": None,
              "error_details": "unable to validate market.liquidity.stakeToCcyVolume: expect >= 0 got -1"},
              {"param_string": "market.liquidity.stakeToCcyVolume", "new_lower_value": '101',
              "new_upper_value": None,
              "error_details": "unable to validate market.liquidity.stakeToCcyVolume: expect <= 100 got 101"},
              ]

    assert_rejection_reason = {}
    assert_error_details = {}
    threads = []
    for param in params:
        t = threading.Thread(target=run_change_network_param_test, args=(context, param, assert_rejection_reason, assert_error_details,))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    logging.info(f'{assert_rejection_reason=}')
    logging.info(f'{assert_error_details=}')

    assert False not in [x['passed'] for x in list(assert_rejection_reason.values())], 'failed params: {}'.format({param_string: values for param_string, values in assert_rejection_reason.items() if not values['passed']})
    assert False not in [x['passed'] for x in list(assert_error_details.values())], 'failed params: {}'.format({param_string: values for param_string, values in assert_error_details.items() if not values['passed']})


def run_change_network_param_test(context, param, assert_rejection_reason, assert_error_details):
    if param.get("new_lower_value") is not None:
        new_value = param.get("new_lower_value")
        boundary_type = 'lower'

    if param.get("new_upper_value") is not None:
        new_value = param.get("new_upper_value")
        boundary_type = 'upper'

    rejected_param_change = NetworkParam(context, keyChange=param.get("param_string"), valChange=new_value)
    proposer = context['valid_proposer'][0][0]
    rejected_param_change.propose(proposer, voter_profile=proposer, state='Enacted', proposal_exception_expected=True)
    rejection_reason = 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED'

    logging.info(f'{rejected_param_change=}')

    if rejected_param_change.rejection_reason == rejection_reason:
        assert_rejection_reason[param.get('param_string')+'-'+boundary_type] = {'passed': True, 'new_value': new_value,
                                                              'actual_rejection_reason': rejected_param_change.rejection_reason,
                                                              'expected_rejection_reason': rejection_reason}
    else:
        assert_rejection_reason[param.get('param_string')+'-'+boundary_type] = {'passed': False, 'new_value': new_value,
                                                              'actual_rejection_reason': rejected_param_change.rejection_reason,
                                                              'expected_rejection_reason': rejection_reason}

    if rejected_param_change.error_details == param.get("error_details"):
        assert_error_details[param.get('param_string')+'-'+boundary_type] = {'passed': True, 'new_value': new_value,
                                                           'actual_error_details': rejected_param_change.error_details,
                                                           'expected_error_details': param.get("error_details")}
    else:
        assert_error_details[param.get('param_string')+'-'+boundary_type] = {'passed': False, 'new_value': new_value,
                                                           'actual_error_details': rejected_param_change.error_details,
                                                           'expected_error_details': param.get("error_details")}



@pytest.mark.network_infra
@pytest.mark.network_params
def test_target_stake_triggering_ratio_update(context, proposer):
    """
    When the network parameter market.liquidity.targetstake.triggering.ratio is updated via governance, future new
    market and update market proposals which do not specify a triggeringRatio should copy the new network parameter as
    the market parameter value. (0035-LIQM-009)
    """
    # create a market with default triggering ratio=0
    market1 = governMod.Market(context, proposer)
    market1.propose(proposer)
    ordersMod.reset_market(context, market1.id, keep_orders=True)
    market1_data = marketsTrading.get_market(market1.id)

    governMod.param_change(context,
                           keyChange='market.liquidity.targetstake.triggering.ratio',
                           valChange='0.5')
    # create a second market without specifying triggering ratio, so it picks up the new value
    market2 = governMod.Market(context, proposer)
    market2.propose(proposer)
    ordersMod.reset_market(context, market2.id, keep_orders=True)
    market2_data = marketsTrading.get_market(market2.id)

    # update first market, not specifying triggering ratio, to upgrade to new value
    market1_upd = governMod.UpdateMarket(context,
                                         marketId=market1.id,
                                         proposer=proposer,
                                         oracle_settlement_value='100')
    market1_upd.propose(proposer)
    market1_upd_data = marketsTrading.get_market(market1.id)

    assert market1_data["liquidityMonitoringParameters"]["triggeringRatio"] == 0.0
    assert market2_data["liquidityMonitoringParameters"]["triggeringRatio"] == 0.5
    assert market1_upd_data["liquidityMonitoringParameters"]["triggeringRatio"] == 0.5


@pytest.mark.network_infra
@pytest.mark.network_params
def test_market_triggering_ratio_update_affects_auction_entry(context, proposer, traders):
    """
    0035-LIQM-010
    When the market parameter triggeringRatio for an existing market is updated via governance, the next time conditions
    for entering auction are evaluated, the new triggering ratio is applied.

    # The liquidity monitoring auction is triggered when total_stake < c_1 x target_stake
    """
    # setup a new market and retrieve a couple of context traders
    tr1, tr2 = traders[:2]

    market = governMod.Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id, keep_orders=True)

    # update network param to a safe value that will keep market continuous after trade
    governMod.param_change(context,
                           keyChange='market.liquidity.targetstake.triggering.ratio',
                           valChange='0.02')
    # create some open interest to potentially trigger a liquidity auction
    order_profile_dict = [
        {"market": market.id, 'size': 51_000, 'price': 1000, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'size': 51_000, 'price': 1000, 'side': 'Sell', 'trader': tr2, 'tforce': 'GTC'}]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    ordersMod.WaitOrderFilled(order_list[1][0])
    marketsTrading.wait_for_market_data_update(market.id, "targetStake", '14100332250000000000000000')

    # make sure we're still active
    marketsTrading.wait_for_market_state(market.id, 'STATE_ACTIVE')

    # update net param to re-evaluate the calculation for target stake and go into auction
    governMod.param_change(context,
                           keyChange='market.liquidity.targetstake.triggering.ratio',
                           valChange='1')

    marketsTrading.wait_for_market_state(market.id, 'STATE_SUSPENDED')
