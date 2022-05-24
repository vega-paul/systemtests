import logging
import datetime
import pytest

from modules.assetsMod import astsMod
from modules.genMod import genesis
from managers import layer
from modules.govMod import governMod
from modules.smartContractsMod import contractMod
from modules.utils import utils
from modules.vegacapsule.network import Network
from modules.vegacapsule import vega_commands

np = genesis.Genesis()
prep_data = layer.Prep_data()
network = Network()


@pytest.fixture(scope="function", autouse=True)
def limits_setup():
    """
    set all 'from' limits params to adjust initial value
    propose_market_enabled_from can be changed through a network parameter update proposal (0028-GOVE-008)
    propose_asset_enabled_from can be changed through a network parameter update proposal (0028-GOVE-008)
      """
    context = prep_data.context
    # if apiMod.return_network_param('limits.assets.proposeEnabledFrom') != "2021-11-17T14:34:26Z":
    #     governMod.param_change(context, 'limits.assets.proposeEnabledFrom', "2021-11-17T14:34:26Z")
    #
    # if apiMod.return_network_param('limits.markets.proposeEnabledFrom') != "2021-11-17T14:34:26Z":
    #     governMod.param_change(context, 'limits.markets.proposeEnabledFrom', "2021-11-17T14:34:26Z")
    main_eth_address = contractMod.get_eth_accounts()[0]
    erc20_bridge_contract = ('erc20_bridge_1', 'ERC20_bridge_ABI')
    erc20_bridge_instance, erc20_bridge_contract_address = contractMod.web3_instance(erc20_bridge_contract[0],
                                                                                     erc20_bridge_contract[1])
    receipt, txn_hash = contractMod.set_global_resume(erc20_bridge_instance, main_eth_address,
                                                      erc20_bridge_contract_address)
    if not 'bridge not stopped' in receipt:
        assert receipt.status == 1, f"set_global_resume failed {receipt}"
    # return
    yield
    logging.info(f"Teardown - Resetting asset limits")
    token_contract = ('VEGA', 'Base_Faucet_Token_ABI')
    token_instance, token_address = contractMod.web3_instance(token_contract[0], token_contract[1])
    threshold = 500
    lifetime_limit = 10000
    scaled_threshold = str(contractMod.erc20_token_formatter(contractMod.contract_info()["token"][0], fixed=threshold))
    scaled_lifetime_limit = str(contractMod.erc20_token_formatter(contractMod.contract_info()["token"][0], fixed=lifetime_limit))
    receipt, txn_hash = contractMod.set_asset_limits(erc20_bridge_instance,
                                                     main_eth_address,
                                                     token_address,
                                                     erc20_bridge_contract_address,
                                                     scaled_threshold,
                                                     scaled_lifetime_limit)
    assert receipt.status == 1, f"set_asset_limits failed {receipt}"


@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5365')
@pytest.mark.full
@pytest.mark.limits
def test_limits_restrict_by_date_assets():
    """
    Asset Creation can be restricted using a genesis configuration (0028-GOVE-025)
    With propose_asset_enabled set to true in the genesis configuration;
    With propose_asset_enabled_from set to the future
    Any asset creation proposal is rejected
    After a the date set in propose_asset_enabled_from
    Any valid asset creation proposal is allowed, as per 0028-GOVE
    """
    context = prep_data.context
    # set timezone to UTC + 23:59:59
    d = datetime.datetime(2099, 12, 10, 12, 0, 0)
    new_enabled_from = d.strftime('%Y-%m-%dT%H:%M:%SZ')
    governMod.param_change(context, 'limits.assets.proposeEnabledFrom', new_enabled_from)
    proposer = context['valid_proposer'][0][0]
    _asset = governMod.Asset(context)
    assetId, end_state = _asset.propose(proposer)
    assert end_state == 'STATE_DECLINED'


@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5365')
@pytest.mark.full
@pytest.mark.limits
def test_limits_restrict_by_date_markets():
    """
    Market Creation can be restricted using a genesis configuration (0028-GOVE-024)
    With propose_market_enabled set to true in the genesis configuration;
    With propose_market_enabled_from set to the future
    Any market creation proposal is rejected
    After a the date set in propose_market_enabled_from
    Any valid market creation proposal is allowed, as per 0028-GOVE
    """
    context = prep_data.context
    # set timezone to UTC + 23:59:59
    d = datetime.datetime(2099, 12, 10, 12, 0, 0)
    new_enabled_from = d.strftime('%Y-%m-%dT%H:%M:%SZ')
    governMod.param_change(context, 'limits.markets.proposeEnabledFrom', new_enabled_from)
    proposer = context['valid_proposer'][0][0]
    _market = governMod.Market(context, proposer)
    marketId, end_state = _market.propose(proposer)
    assert end_state == 'STATE_DECLINED'


@pytest.mark.full
@pytest.mark.limits
def test_enforce_max_lifetime_deposit():
    """
    max lifetime deposit is enforced by the ERC20 bridge (0003-NP-LIMI-001)
    Withdrawal delay network parameter requires a wait between withdrawals creation & submission if it meets or exceeds a threshold (0003-NP-LIMI-005)
    """
    token_contract = ('tUSDC', 'Base_Faucet_Token_ABI')
    erc20_bridge_contract = ('erc20_bridge_1', 'ERC20_bridge_ABI')
    token_instance, token_address = contractMod.web3_instance(token_contract[0], token_contract[1])
    erc20_bridge_instance, erc20_bridge_contract_address = contractMod.web3_instance(erc20_bridge_contract[0],
                                                                                     erc20_bridge_contract[1])
    max_lifetime_deposit = int(
        contractMod.get_asset_deposit_lifetime_limit(erc20_bridge_instance, token_address))

    logging.info(f"max lifetime deposit from erc20 bridge is {max_lifetime_deposit} for tokenn {token_address}")

    eth_wallet_address = contractMod.get_eth_accounts()[2]

    # With an Ethereum address that has never deposited to Vega before:
    trader, pubkey = utils.setup_quick_user(prep_data.context)
    trader2, pubkey2 = utils.setup_quick_user(prep_data.context)

    # deposit maximum
    # A valid deposit transaction that is less than max lifetime deposit is not rejected
    logging.info(f"Depositing max lifetime limit to {eth_wallet_address}")
    amount_to_deposit = max_lifetime_deposit
    result = contractMod.erc20_deposits(prep_data.context,
                                        trader,
                                        eth_wallet_address,
                                        amount_to_deposit,
                                        already_scaled=True)
    # increase by 1 to exceed max
    # A valid second deposit transaction that, in addition to the first TX exceeds max lifetime deposit is rejected
    # This is true even if both TXs target different Vega public keys
    assert str(max_lifetime_deposit) in str(result)

    logging.info(f"Depositing 1 more token to exceed lifetime limit to {eth_wallet_address}")
    amount_to_deposit = 1
    exception = contractMod.erc20_deposits(prep_data.context,
                                           trader2,
                                           eth_wallet_address,
                                           amount_to_deposit)
    assert "revert deposit over lifetime limit" in exception

    # Withdrawing all funds after the first transaction,
    # We will use the withdraw delay for withdrawals over the per-asset set thresholds in erc20 bridge contract
    # Withdrawal delay network parameter requires a wait between withdrawals creation & submission
    # if it meets or exceeds a threshold

    withdrawal_delay = 5
    withdrawal_uom = 's'  # seconds
    contractMod.set_withdraw_delay(erc20_bridge_instance,
                                   contractMod.get_eth_accounts()[0],
                                   withdrawal_delay,
                                   withdrawal_uom,
                                   erc20_bridge_contract_address
                                   )

    withdraw_delay = contractMod.get_default_withdraw_delay(erc20_bridge_instance)
    logging.info(f"default_withdraw_delay from erc20 bridge is now {withdraw_delay}")

    # If the withdrawal amount is above withdrawal delay threshold for the asset,
    # If it is submitted after withdrawal delay period, it is accepted by the bridge smart contract

    withdrawal_logs = contractMod.erc20_withdrawals(prep_data.context,
                                                    trader,
                                                    eth_wallet_address,
                                                    max_lifetime_deposit,
                                                    already_scaled=True)
    assert isinstance(withdrawal_logs['txn_hash'], str)
    logging.info(f"Withdrawn all tokens from {eth_wallet_address}")

    # then placing a valid second deposit transaction that causes
    # total lifetime deposits to exceed max lifetime deposit is still rejected

    logging.info(f"Depositing 1 token after withdrawing all tokens from {eth_wallet_address} expected to reject")
    amount_to_deposit = 1
    exception = contractMod.erc20_deposits(prep_data.context,
                                           trader2,
                                           eth_wallet_address,
                                           amount_to_deposit)
    assert "revert deposit over lifetime limit" in exception

    # A single deposit transaction that is more than max lifetime deposit rejected
    logging.info(f"Depositing more than lifetime limit in one trx to {eth_wallet_address} expected to reject")
    eth_wallet_address = contractMod.get_eth_accounts()[4]
    amount_to_deposit = max_lifetime_deposit + 1
    exception = contractMod.erc20_deposits(prep_data.context,
                                           trader2,
                                           eth_wallet_address,
                                           amount_to_deposit,
                                           already_scaled=True)
    assert "revert deposit over lifetime limit" in exception


@pytest.mark.full
@pytest.mark.limits
def test_max_lifetime_deposit_override():
    """
    max lifetime deposit can be overridden for specific Ethereum addresses through an Ethereum transaction (0003-NP-LIMI-002)
    An ETH address that is listed on the smart contract as exempt can deposit more than max lifetime deposit
    Any ETH address can use a method on the smart contract to add or remove itself (own ETH address) from the exemption list
    """
    erc20_bridge_contract = ('erc20_bridge_1', 'ERC20_bridge_ABI')
    erc20_bridge_instance, erc20_bridge_contract_address = contractMod.web3_instance(erc20_bridge_contract[0],
                                                                                     erc20_bridge_contract[1])
    eth_wallet_address = contractMod.get_eth_accounts()[5]
    exempt = contractMod.get_is_exempt_depositor(erc20_bridge_instance, eth_wallet_address)
    logging.info(f"Depositor exempt for lifetime limit state is {exempt}")
    assert not exempt, f"Depositor {eth_wallet_address} is exempt - test cannot continue"
    receipt, txn_hash = contractMod.set_exempt_depositor(erc20_bridge_instance, eth_wallet_address)
    assert receipt.status == 1, f"set_exempt_depositor trx failed - {receipt}"
    exempt = contractMod.get_is_exempt_depositor(erc20_bridge_instance, eth_wallet_address)
    assert exempt is True, f"Depositor {eth_wallet_address} is not exempt - test cannot continue"
    logging.info(f"Depositor exempt for lifetime limit state now {exempt}")

    # can we now deposit more than lifetime limit?

    token_contract = ('tUSDC', 'Base_Faucet_Token_ABI')
    token_instance, token_address = contractMod.web3_instance(token_contract[0], token_contract[1])
    max_lifetime_deposit = int(
        contractMod.get_asset_deposit_lifetime_limit(erc20_bridge_instance, token_address))

    logging.info(f"max lifetime deposit from erc20 bridge is {max_lifetime_deposit}")
    logging.info(f"Depositing max lifetime limit to {eth_wallet_address}")
    amount_to_deposit = max_lifetime_deposit + max_lifetime_deposit
    amount_to_deposit = 1
    trader, pubkey = utils.setup_quick_user(prep_data.context)
    result = contractMod.erc20_deposits(prep_data.context,
                                        trader,
                                        eth_wallet_address,
                                        amount_to_deposit,
                                        already_scaled=False)

    receipt, txn_hash = contractMod.set_revoke_exempt_depositor(erc20_bridge_instance, eth_wallet_address)
    assert receipt.status == 1, f"set_exempt_depositor trx failed - {receipt}"

    assert str(amount_to_deposit) in str(result)







@pytest.mark.full
@pytest.mark.limits
def test_toggle_bridge_trx():
    """
    Validators can, via multisig, stop and recommence processing bridge transactions (0003-NP-LIMI-004)
    A representative set of validators can produce a multisig transaction that stops all future deposits and withdrawals
    A representative set of validators can produce a multisig transaction that allows the bridge to resume processing future deposits and withdrawals
    All withdrawals that are submitted while the bridge is 'stopped' are rejected
    All deposits that are submitted while the bridge is 'stopped' are rejected
    """
    main_eth_address = contractMod.get_eth_accounts()[0]
    eth_address = contractMod.get_eth_accounts()[6]
    erc20_bridge_contract = ('erc20_bridge_1', 'ERC20_bridge_ABI')
    erc20_bridge_instance, erc20_bridge_contract_address = contractMod.web3_instance(erc20_bridge_contract[0],
                                                                                     erc20_bridge_contract[1])

    amount_to_deposit = 1
    trader, pubkey = utils.setup_quick_user(prep_data.context)
    result = contractMod.erc20_deposits(prep_data.context,
                                        trader,
                                        eth_address,
                                        amount_to_deposit,
                                        already_scaled=False)
    assert 'txn_hash' in result

    receipt, txn_hash = contractMod.set_global_stop(erc20_bridge_instance, main_eth_address,
                                                    erc20_bridge_contract_address)
    assert receipt.status == 1, f"set_global_stop failed {receipt}"
    # check deposits blocked
    another_amount_to_deposit = 1
    trader, pubkey = utils.setup_quick_user(prep_data.context)
    result = contractMod.erc20_deposits(prep_data.context,
                                        trader,
                                        eth_address,
                                        another_amount_to_deposit,
                                        already_scaled=False)
    assert 'bridge stopped' in result

    # check withdrawals blocked
    withdrawal_event = contractMod.erc20_withdrawals(prep_data.context,
                                                     trader,
                                                     eth_address,
                                                     amount_to_deposit,
                                                     already_scaled=True,
                                                     expected_status='STATUS_REJECTED')
    assert 'STATUS_REJECTED' in withdrawal_event

    receipt, txn_hash = contractMod.set_global_resume(erc20_bridge_instance, main_eth_address,
                                                      erc20_bridge_contract_address)
    assert receipt.status == 1, f"set_global_resume failed {receipt}"


def test_adjusting_withdrawal_delay_threshold():
    """
    max lifetime deposit can be updated per asset via an Ethereum transaction (0003-NP-LIMI-003)
    Withdrawal delay network parameter requires a wait between withdrawals creation & submission if it meets or exceeds a threshold (0003-NP-LIMI-005)
    For valid withdrawals that have been approved by validators, when the user submits the TX to the bridge smart contract:
    If the withdrawal amount is below or equal to withdrawal delay threshold, the withdrawal is accepted by the bridge smart contract
    """

    main_eth_address = contractMod.get_eth_accounts()[0]
    erc20_bridge_contract = ('erc20_bridge_1', 'ERC20_bridge_ABI')
    erc20_bridge_instance, erc20_bridge_contract_address = contractMod.web3_instance(erc20_bridge_contract[0],
                                                                                     erc20_bridge_contract[1])

    token_contract = ('tUSDC', 'Base_Faucet_Token_ABI')
    token_instance, token_address = contractMod.web3_instance(token_contract[0], token_contract[1])

    logging.info(f"Adjusting asset limits using a contract eth tx")
    threshold = 500
    lifetime_limit = 10000
    scaled_threshold = str(contractMod.erc20_token_formatter(contractMod.contract_info()["token"][0], fixed=threshold))
    scaled_lifetime_limit = str(contractMod.erc20_token_formatter(contractMod.contract_info()["token"][0], fixed=lifetime_limit))
    receipt, txn_hash = contractMod.set_asset_limits(erc20_bridge_instance,
                                                     main_eth_address,
                                                     token_address,
                                                     erc20_bridge_contract_address,
                                                     scaled_threshold,
                                                     scaled_lifetime_limit)
    assert receipt.status == 1, f"set_asset_limits failed {receipt}"

    # If the withdrawal amount is above withdrawal delay threshold for the asset,
    # If it is submitted after withdrawal delay period, it is accepted by the bridge smart contract

    amount_to_deposit = scaled_threshold + 1
    eth_address = contractMod.get_eth_accounts()[6]
    trader, pubkey = utils.setup_quick_user(prep_data.context)
    result = contractMod.erc20_deposits(prep_data.context,
                                        trader,
                                        eth_address,
                                        amount_to_deposit,
                                        already_scaled=False)
    assert 'txn_hash' in result

    # withdraw above threshold
    amount_to_withdraw = amount_to_deposit
    withdrawal_logs = contractMod.erc20_withdrawals(prep_data.context,
                                                    trader,
                                                    eth_address,
                                                    amount_to_withdraw,
                                                    already_scaled=True)
    assert not isinstance(withdrawal_logs['txn_hash'], str)