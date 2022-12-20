import time

import pytest
import pathlib
import sys
import json
import logging

from modules.govMod import governMod
from modules.govMod.governMod import check_network_param, NetworkParam
from modules.lnlMod import lnlMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.vegacapsule.network import Network

from modules.networkMod.networkMod import GetNetworkParams
from modules.networkMod import networkMod
from settings import *
from modules.marketTrad import marketsTrading
from tests.matching_engine.auction_trading_test import check_auction_events_for_opening_auction, \
    check_market_events_for_trading_mode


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
    exception_list = ['spam.protection.max.proposals', 'spam.protection.max.votes', 'spam.protection.proposal.min.tokens',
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


    #assert the types of the blockchains.ethereumConfig param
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


    #replace the values in the keys one by one with unwanted values
    blockchain_ethereum_config = list(filter(lambda item: item.get('key') == param_string, network_parameters))[0]
    value = json.loads(blockchain_ethereum_config.get('value'))
    value.update({key_to_replace: value_to_replace})
    blockchain_ethereum_config.update({'value': value})

    #try to change the param to an unwanted value
    networkMod.stakeholders(context)
    proposer = context['valid_proposer'][0][0]
    rejected_proposal = NetworkParam(context, keyChange=param_string,
                                                       valChange=str(blockchain_ethereum_config))

    rejected_proposal.propose(proposer, voter_profile=proposer, state='Enacted', wallet_exception_expected=True)
    assert rejected_proposal.wallet_exception == '{"error":"network parameter update disabled for blockchains.ethereumConfig"}'



@pytest.mark.parametrize('search_level_param, initial_margin_param, collateral_release_param, rejection_reason_param, error_details_param', [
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
def test_network_parameters_market_margin_scaling_factors(context, search_level_param, initial_margin_param, collateral_release_param, rejection_reason_param, error_details_param):
    """
        For market.margin.scalingFactors set in genesis.json or in a governance proposal
        we validate the format and the fact that "1.0 <= search <= initial <= release";
        if these are invalid a useful error is returned. (0054-NETP-003)
    """

    param_string = 'market.margin.scalingFactors'
    network_parameters = GetNetworkParams().get('networkParameters')

    #get the value of the market.margin.scalingFactors param
    scaling_factors_param = list(filter(lambda item: item.get('key') == param_string, network_parameters))

    # get the search_level value inside the param
    search_level = json.loads(scaling_factors_param[0].get('value')).get('search_level')

    # get the initial_margin value inside the param
    initial_margin = json.loads(scaling_factors_param[0].get('value')).get('initial_margin')

    # get the collateral_release value inside the param
    collateral_release = json.loads(scaling_factors_param[0].get('value')).get('collateral_release')
    logging.info(f'{scaling_factors_param=}')

    #assert that "1.0 <= search <= initial <= release"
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

    #get the value of the market.monitor.price.defaultParameters param
    market_monitor_price_default_param = list(filter(lambda item: item.get('key') == param_string, network_parameters))

    # get the auction_extension value inside the param
    auction_extension = json.loads(market_monitor_price_default_param[0].get('value')).get('triggers')[0].get('auction_extension')

    # get the horizon value inside the param
    horizon = json.loads(market_monitor_price_default_param[0].get('value')).get('triggers')[0].get('horizon')

    # get the probability value inside the param
    probability = json.loads(market_monitor_price_default_param[0].get('value')).get('triggers')[0].get('probability')

    assert type(auction_extension).__name__ == 'int'
    assert type(horizon).__name__ == 'int'
    assert type(probability).__name__ == 'str'

    rejection_reason_string = 'PROPOSAL_ERROR_NETWORK_PARAMETER_VALIDATION_FAILED'
    error_details_string = ['unable to validate market.monitor.price.defaultParameters: unable to unmarshal value, json: cannot unmarshal ', '', ' into Go struct field ', '', ' of type ','']

    # new value to be used to cause the rejection
    new_value_auction_extension = '{"triggers": [{"auction_extension": "300", "horizon": 43200, "probability": "0.9999999"}]}'

    # compose error string
    error_details_string[1] = 'string'
    error_details_string[3] = 'PriceMonitoringTrigger.triggers.auction_extension'
    error_details_string[5] = 'int64'

    networkMod.stakeholders(context)
    proposer = context['valid_proposer'][0][0]
    rejected_proposal_auction_extension = NetworkParam(context, keyChange=param_string, valChange=new_value_auction_extension)

    rejected_proposal_auction_extension.propose(proposer, voter_profile=proposer, state='Enacted',
                              proposal_exception_expected=True)


    assert rejected_proposal_auction_extension.rejection_reason == rejection_reason_string
    assert rejected_proposal_auction_extension.error_details == ''.join(error_details_string)

    #new value to be used to cause the rejection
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

    #compose error string
    error_details_string[1] = 'number'
    error_details_string[3] = 'PriceMonitoringTrigger.triggers.probability'
    error_details_string[5] = 'string'
    rejected_proposal_probability = NetworkParam(context, keyChange=param_string,
                                             valChange=new_value_probability)

    rejected_proposal_probability.propose(proposer, voter_profile=proposer, state='Enacted',
                                      proposal_exception_expected=True)

    assert rejected_proposal_probability.rejection_reason == rejection_reason_string
    assert rejected_proposal_probability.error_details == ''.join(error_details_string)


@pytest.mark.liqmm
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

@pytest.mark.trigratio
@pytest.mark.parametrize('commit', [
    10**4,
    10**5,
    10**6,
    10**7,
    10**8,
    10**9,
    10**10,
    10**11,
])
def test_market_triggering_ratio_update_affects_auction_entry(context, proposer, commit):
    """
    0035-LIQM-010
    When the market parameter triggeringRatio for an existing market is updated via governance, the next time conditions
    for entering auction are evaluated, the new triggering ratio is applied.

    # The liquidity monitoring auction is triggered when total_stake < c_1 x target_stake
    """
    liqProvDict = {
        # "provider": proposer,
                   "commitment": commit,
                   "fee": "0.3",
                   "bshape": [[2, "bestBidPrice", 1]],
                   "shape": [[13, "bestOfferPrice", 1]]}
    triggering_ratio = 0.3

    market = governMod.Market(context, proposer, liqProv=liqProvDict, triggering_ratio=triggering_ratio)
    market.propose(proposer)
    data0 = marketsTrading.get_market(market.id)
    logging.info(f'MDATA0\n{data0}')
    # assert data0["liquidityMonitoringParameters"]["triggeringRatio"] == triggering_ratio

    ordersMod.reset_market(context, market.id, keep_orders=True)
    data1 = marketsTrading.get_market(market.id)
    governMod.param_change(context,
                           keyChange='market.liquidity.targetstake.triggering.ratio',
                           valChange='1')
    data2 = marketsTrading.get_market(market.id)
    logging.info(f'\nMDATA1\n{data1}\nMDATA2{data2}')


    # expected_auction_start = market.event['proposal']['timestamp']
    # market_id = market.id
    # # Check if auction start time has been updated
    # marketsTrading.wait_for_market_data_update(market_id=market_id,
    #                                            param="auctionStart",
    #                                            exp_value=str(expected_auction_start))
    #
    # (trader1, trader2) = marketsTrading.traders(
    #     context, deposit=True, count=2, update_balance=True, new_trader_set=True, trader_type="unique"
    # )
    #
    # # Check the MARKET_DATA event stream for Opening Auction trading mode event for the market
    # check_market_events_for_trading_mode(context, trading_mode="TRADING_MODE_OPENING_AUCTION")
    #
    # ordersMod.CancelLiquidity(context, context["valid_proposer"][0][0], market_id)
    #
    # buy_shape = [
    #     [7, "bestBidPrice", 5],
    #     [7, "midPrice", 3],
    # ]
    # sell_shape = [
    #     [3, "bestOfferPrice", 5],
    #     [13, "midPrice", 7],
    # ]
    #
    #
    #
    # ordersMod.ProvideLiquidity(
    #     context,
    #     marketId=market_id,
    #     trader=context["valid_proposer"][0][0],
    #     commitment=100,
    #     fee="0.2",
    #     buyshape=buy_shape,
    #     sellshape=sell_shape,
    #     ref=utils.stringRand(10)
    # )


@pytest.mark.parametrize('commit', [
    10**4,
    # 10**6,
    # 10**7,
    10**10,
])
def test(context, proposer, commit):

    # standard market setup
    market = governMod.Market(context, proposer, triggering_ratio=0.3)
    market.propose(proposer)

    details = marketsTrading.get_market(market.id)
    data = marketsTrading.get_market_data(market.id)

    ordersMod.reset_market(context, market.id, keep_orders=True)

    details_aft = marketsTrading.get_market(market.id)
    data_aft = marketsTrading.get_market_data(market.id)

    # alternative commitment amount setup

    liqProvDict = {
        # "provider": proposer,
        "commitment": commit,
        "fee": "0.3",
        "bshape": [[2, "bestBidPrice", 1]],
        "shape": [[13, "bestOfferPrice", 1]]}

    market1 = governMod.Market(context, proposer, liqProv=liqProvDict, triggering_ratio=0.3)
    market1.propose(proposer)

    details1 = marketsTrading.get_market(market1.id)
    data1 = marketsTrading.get_market_data(market1.id)

    logging.info(f'MDETAILS\n{details}')
    logging.info(f'MDETAILS_AFT\n{details_aft}')
    logging.info(f'MDETAILS1\n{details1}')

    logging.info(f'MDATA\n{data}')
    logging.info(f'MDATA_AFT\n{data_aft}')
    logging.info(f'MDATA1\n{data1}')
    ordersMod.reset_market(context, market1.id, keep_orders=True)

