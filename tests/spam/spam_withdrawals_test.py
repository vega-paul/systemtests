import logging
import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.vegacapsule import network
from settings import get_w3


def create_deploy_propose_asset(context, quantum, proposer):
    """
    Handles creation of ER20Asset, deploys contract to network, proposes the asset and then lists on the contract
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=as_withdraw_thresh,
                                       lifetime_limit=as_life_limit,
                                       decimals=18,
                                       quantum=quantum
                                       )
    erc20_asset.deploy_contract()
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    return erc20_asset


@pytest.fixture()
def get_quantum_multiple():
    return networkMod.get_network_param(key='spam.protection.minimumWithdrawalQuantumMultiple')




@pytest.mark.full
@pytest.mark.spam_withdrawal
def test_spam_withdrawal_lt_threshold_rejected(context, proposer, get_quantum_multiple):
    """
    Try to create a withdrawal bundle for an amount smaller than defined
    by spam.protection.minimumWitdrawalQuantumMultiple x quantum and verify that it is rejected (0062-SPAM-021)
    """
    depositor = marketsTrading.traders(context, trader_type='depositor', deposit=True)[0]
    depositor_pk = context['pubkeys'][depositor]
    quantum = 1
    min_withdrawal = int(get_quantum_multiple.network_parameter.value) * quantum
    less_than_min_withdrawal = min_withdrawal - 1
    erc20_asset = create_deploy_propose_asset(context, quantum, proposer)
    erc20_asset.deposit_asset(vega_pubkey=depositor_pk,
                              amount=min_withdrawal,
                              add_precision=False,
                              )
    erc20_asset.withdraw_asset(from_vega_wallet=depositor_pk,
                               amount=less_than_min_withdrawal,
                               add_precision=False,
                               expected_status='STATUS_REJECTED')

@pytest.mark.full
@pytest.mark.spam_withdrawal
def test_set_spam_withdrawal_threshold_zero_rejected(context, proposer):
    """
    Try to set spam.protection.minimumWitdrawalQuantumMultiple to 0 and verify that the parameter is rejected.(0062-SPAM-022)
    """

    _network_param = governMod.NetworkParam(context, keyChange='spam.protection.minimumWithdrawalQuantumMultiple', valChange='0')
    _network_param.propose(proposer, state='Rejected', proposal_exception_expected=True)
    assert _network_param.error_details == 'unable to validate spam.protection.minimumWithdrawalQuantumMultiple: expect > 0 got 0'


@pytest.mark.full
@pytest.mark.spam_withdrawal
def test_increase_withdrawal_lt_threshold_accepted(context, proposer, get_quantum_multiple):
    """
    Increase spam.protection.minimumWitdrawalQuantumMultiple and verify that a withdrawal transaction that would have been
    valid according to the former parameter value is rejected with the new one. (0062-SPAM-023)
    """
    depositor = marketsTrading.traders(context, trader_type='depositor', deposit=True)[0]
    depositor_pk = context['pubkeys'][depositor]
    quantum = 1
    min_withdrawal = int(get_quantum_multiple.network_parameter.value) * quantum
    less_than_min_withdrawal = min_withdrawal
    governMod.param_change(context, keyChange='spam.protection.minimumWithdrawalQuantumMultiple', valChange='11')
    erc20_asset = create_deploy_propose_asset(context, quantum, proposer)
    erc20_asset.deposit_asset(vega_pubkey=depositor_pk,
                              amount=min_withdrawal,
                              add_precision=False)
    erc20_asset.withdraw_asset(from_vega_wallet=depositor_pk,
                               amount=less_than_min_withdrawal,
                               add_precision=False,
                               expected_status='STATUS_REJECTED')

@pytest.mark.full
@pytest.mark.spam_withdrawal
def test_decrease_withdrawal_lt_threshold_rejected(context, proposer, get_quantum_multiple):
    """
    Decrease spam.protection.minimumWitdrawalQuantumMultiple and verify that a withdrawal transaction that would have been
    invalid with the old parameter and is valid with the new value and is accepted.(0062-SPAM-024)
    """
    depositor = marketsTrading.traders(context, trader_type='depositor', deposit=True)[0]
    depositor_pk = context['pubkeys'][depositor]
    quantum = 1
    min_withdrawal = int(get_quantum_multiple.network_parameter.value) * quantum
    less_than_min_withdrawal = min_withdrawal -1
    governMod.param_change(context, keyChange='spam.protection.minimumWithdrawalQuantumMultiple', valChange='9')
    erc20_asset = create_deploy_propose_asset(context, quantum, proposer)
    erc20_asset.deposit_asset(vega_pubkey=depositor_pk,
                              amount=min_withdrawal,
                              add_precision=False)
    erc20_asset.withdraw_asset(from_vega_wallet=depositor_pk,
                               amount=less_than_min_withdrawal,
                               add_precision=False)



@pytest.mark.skip(reason='062-COSMICELEVATOR-001')
def test_reissue_withdrawal_bundle_after_threshold_increase(context, proposer, get_quantum_multiple):
    """
    Issue a valid withdrawal bubndle. Increase spam.protection.minimumWitdrawalQuantumMultiple to a value that that would
    no longer allow the creation of the bundle. Ask for the bundle to be re-issued and verify that it's not rejected.
    (0062-SPAM-025)
    """
    depositor = marketsTrading.traders(context, trader_type='depositor', deposit=True)[0]
    depositor_pk = context['pubkeys'][depositor]
    depositor_eth = get_w3().eth.accounts[0]
    quantum = 1
    min_withdrawal = int(get_quantum_multiple.network_parameter.value) * quantum
    less_than_min_withdrawal = min_withdrawal - 1
    erc20_asset = create_deploy_propose_asset(context, quantum, proposer)
    erc20_asset.deposit_asset(vega_pubkey=depositor_pk,
                              amount=min_withdrawal,
                              from_eth_acc=depositor_eth,
                              add_precision=False)

    withdrawal_id = network.ERC20Bridge().erc20_withdrawals(context,
                                                            erc20_asset,
                                                            depositor,
                                                            trader_eth=depositor_eth,
                                                            amount=less_than_min_withdrawal,
                                                            confirm_withdrawal=False,
                                                            expected_status='STATUS_REJECTED')

    governMod.param_change(context, keyChange='spam.protection.minimumWithdrawalQuantumMultiple', valChange=str(less_than_min_withdrawal))

    withdrawal_id = erc20_asset.withdraw_asset(from_vega_wallet=depositor_pk,
                               amount=less_than_min_withdrawal,
                               add_precision=False,
                               expected_status='STATUS_REJECTED')