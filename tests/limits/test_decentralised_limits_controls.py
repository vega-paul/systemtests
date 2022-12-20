import datetime
import json
import logging
import time

import pytest
from web3 import exceptions

from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.utils import utils
from modules.vegacapsule import network
from modules.vegacapsule.network import Network


@pytest.fixture(scope="function", autouse=True)
def limits_setup():
    """
    set all 'from' limits params to adjust initial value
    propose_market_enabled_from can be changed through a networkMod parameter update proposal (0028-GOVE-008)
    propose_asset_enabled_from can be changed through a networkMod parameter update proposal (0028-GOVE-008)
      """

    # if networkMod.return_network_param('limits.assets.proposeEnabledFrom') != "2021-11-17T14:34:26Z":
    #     governMod.param_change(context, 'limits.assets.proposeEnabledFrom', "2021-11-17T14:34:26Z")
    #
    # if networkMod.return_network_param('limits.markets.proposeEnabledFrom') != "2021-11-17T14:34:26Z":
    #     governMod.param_change(context, 'limits.markets.proposeEnabledFrom', "2021-11-17T14:34:26Z")

    bridge = network.ERC20Bridge()
    token = network.Token()
    receipt, txn_hash = bridge.set_global_resume()
    if not 'bridge not stopped' in receipt:
        assert receipt.status == 1, f"set_global_resume failed {receipt}"

    yield
    logging.info(f"Teardown - Resetting asset limits")
    threshold = 500
    lifetime_limit = 10000
    scaled_threshold = str(token.erc20_token_formatter(fixed=threshold))
    scaled_lifetime_limit = str(token.erc20_token_formatter(fixed=lifetime_limit))
    bundle, nonce = Network.build_set_asset_limits_bundle(token.address,
                                                          scaled_threshold,
                                                          scaled_lifetime_limit)
    receipt, txn_hash = bridge.set_asset_limits(token.address,
                                                scaled_threshold,
                                                scaled_lifetime_limit,
                                                bundle,
                                                nonce)
    assert receipt.status == 1, f"set_asset_limits failed {receipt}"


@pytest.mark.skip("https://github.com/vegaprotocol/system-tests/issues/1563")
@pytest.mark.full
@pytest.mark.limits
def test_limits_restrict_by_date_assets_and_markets(context):
    """
    New asset proposals cannot be created before limits.assets.proposeEnabledFrom is in the past (0028-GOVE-063)
    With propose_asset_enabled set to true in the genesis configuration;
    With propose_asset_enabled_from set to the future
    Any asset creation proposal is rejected
    After a the date set in propose_asset_enabled_from
    Any valid asset creation proposal is allowed, as per 0028-GOVE
    """
    # set timezone to UTC + 23:59:59

    new_date = datetime.datetime(2099, 12, 10, 12, 0, 0)
    new_enabled_from = new_date.strftime('%Y-%m-%dT%H:%M:%SZ')
    governMod.param_change(context, 'limits.assets.proposeEnabledFrom', new_enabled_from)
    proposer = context['valid_proposer'][0][0]
    _asset = governMod.Asset()
    with pytest.raises(AssertionError, match="asset proposal disabled"):
        _asset.propose(proposer)
    past_date = datetime.datetime(2019, 12, 10, 12, 0, 0)
    governMod.param_change(context, 'limits.assets.proposeEnabledFrom', past_date.strftime('%Y-%m-%dT%H:%M:%SZ'))


@pytest.mark.skip("https://github.com/vegaprotocol/system-tests/issues/1563")
@pytest.mark.full
@pytest.mark.limits
def test_limits_restrict_by_date_markets(context):
    """
    Market Creation can be restricted using a genesis configuration (0028-GOVE-024)
    With propose_market_enabled set to true in the genesis configuration;
    With propose_market_enabled_from set to the future
    Any market creation proposal is rejected
    After a the date set in propose_market_enabled_from
    Any valid market creation proposal is allowed, as per 0028-GOVE
    """
    # set timezone to UTC + 23:59:59
    d = datetime.datetime(2099, 12, 10, 12, 0, 0)
    new_enabled_from = d.strftime('%Y-%m-%dT%H:%M:%SZ')
    governMod.param_change(context, 'limits.markets.proposeEnabledFrom', new_enabled_from)
    proposer = context['valid_proposer'][0][0]
    _market = governMod.Market(context, proposer)
    with pytest.raises(AssertionError, match="market proposal disabled"):
        _market.propose(proposer)


@pytest.mark.full
@pytest.mark.limits
def test_enforce_max_lifetime_deposit(context):
    """
    max lifetime deposit is enforced by the ERC20 bridge (0003-NP-LIMI-001)
    Withdrawal delay networkMod parameter requires a wait between withdrawals creation & submission if it meets or exceeds a threshold (0003-NP-LIMI-005)
    """
    token = network.Token('VEGA')
    # eth_wallet_address, hash = networkMod.eth_create_account(token) # create new account and transfer token from main
    bridge = network.ERC20Bridge()
    max_lifetime_deposit = int(
        bridge.get_asset_deposit_lifetime_limit(token.address))

    logging.info(f"max lifetime deposit from erc20 bridge is {max_lifetime_deposit} for token {token.address}")

    eth_wallet_address = networkMod.get_eth_accounts()[3]
    # With an Ethereum address that has never deposited to Vega before:
    trader, pubkey = utils.setup_quick_user(context)
    trader2, pubkey2 = utils.setup_quick_user(context)

    # deposit maximum
    # A valid deposit transaction that is <= than max lifetime deposit is not rejected
    logging.info(f"Depositing max lifetime limit to {eth_wallet_address}")
    amount_to_deposit = max_lifetime_deposit
    result, event = bridge.erc20_deposits(context,
                                   token,
                                   trader,
                                   eth_wallet_address,
                                   amount_to_deposit,
                                   already_scaled=True)
    # increase by 1 to exceed max
    # A valid second deposit transaction that, in addition to the first TX exceeds max lifetime deposit is rejected
    # This is true even if both TXs target different Vega public keys
    assert str(max_lifetime_deposit) in str(result) and 'txn_hash' in result

    logging.info(f"Depositing 1 more token to exceed lifetime limit to {eth_wallet_address}")
    amount_to_deposit = 1
    with pytest.raises(AssertionError, match="revert deposit over lifetime limit"):
        bridge.erc20_deposits(context,
                              token,
                              trader2,
                              eth_wallet_address,
                              amount_to_deposit,
                              )

    # Withdrawing all funds after the first transaction,
    # We will use the withdraw delay for withdrawals over the per-asset set thresholds in erc20 bridge contract
    # Withdrawal delay networkMod parameter requires a wait between withdrawals creation & submission
    # if it meets or exceeds a threshold

    withdrawal_delay = 1
    withdrawal_uom = 's'  # seconds
    bridge.set_withdraw_delay(withdrawal_delay,
                              withdrawal_uom,
                              )

    logging.info(f"default_withdraw_delay from erc20 bridge is now {bridge.get_default_withdraw_delay()}")

    # If the withdrawal amount is above withdrawal delay threshold for the asset,
    # If it is submitted after withdrawal delay period, it is accepted by the bridge smart contract

    withdrawal_logs = bridge.erc20_withdrawals(context,
                                               token,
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
    with pytest.raises(AssertionError, match="revert deposit over lifetime limit"):
        bridge.erc20_deposits(context,
                              token,
                              trader2,
                              eth_wallet_address,
                              amount_to_deposit,
                              )

    # A single deposit transaction that is more than max lifetime deposit rejected
    logging.info(f"Depositing more than lifetime limit in one trx to {eth_wallet_address} expected to reject")
    eth_wallet_address = networkMod.get_eth_accounts()[4]
    amount_to_deposit = max_lifetime_deposit + 1
    with pytest.raises(AssertionError, match="revert deposit over lifetime limit"):
        bridge.erc20_deposits(context,
                              token,
                              trader2,
                              eth_wallet_address,
                              amount_to_deposit,
                              already_scaled=True
                              )


@pytest.mark.full
@pytest.mark.limits
def test_max_lifetime_deposit_override(context):
    """
    max lifetime deposit can be overridden for specific Ethereum addresses through an Ethereum transaction (0003-NP-LIMI-002)
    An ETH address that is listed on the smart contract as exempt can deposit more than max lifetime deposit
    Any ETH address can use a method on the smart contract to add or remove itself (own ETH address) from the exemption list
    """
    bridge = network.ERC20Bridge()
    token = network.Token('VEGA')
    max_lifetime_deposit = int(bridge.get_asset_deposit_lifetime_limit(token.address))
    eth_wallet_address = networkMod.get_eth_accounts()[5]
    # token.transfer_eth_to_address(eth_wallet_address)
    # logging.info(f'Depositor eth address {eth_wallet_address} has {token.token_name} balance {token.instance.functions.balanceOf(eth_wallet_address).call()}')

    # small deposit first to allow exemption to work
    trader, pubkey = utils.setup_quick_user(context)
    bridge.erc20_deposits(context,
                          token,
                          trader,
                          eth_wallet_address,
                          1,
                          already_scaled=True)

    exempt_result = bridge.set_exempt_depositor(eth_wallet_address)
    exempt_state = 'sender already exempt' in exempt_result or exempt_result[0].status == 1
    logging.info(f"Ethereum address {eth_wallet_address} exempt for lifetime limit state? {exempt_state}")

    logging.info(f"max lifetime deposit from erc20 bridge is {max_lifetime_deposit}")
    logging.info(f"Depositing more than max lifetime limit to {eth_wallet_address}")
    amount_to_deposit = max_lifetime_deposit  # already deposited 1

    logging.info(
        f"{eth_wallet_address} is exempt from lifetime limit? {bridge.get_is_exempt_depositor(eth_wallet_address)}")
    result = bridge.erc20_deposits(context,
                                   token,
                                   trader,
                                   eth_wallet_address,
                                   amount_to_deposit,
                                   already_scaled=True)

    receipt, txn_hash = bridge.set_revoke_exempt_depositor(eth_wallet_address)
    assert receipt.status == 1, f"set_exempt_depositor trx failed - {receipt}"

    assert str(amount_to_deposit) in str(result)


@pytest.mark.full
@pytest.mark.limits
def test_toggle_bridge_trx(context):
    """
    Validators can, via multisig, stop and recommence processing bridge transactions (0003-NP-LIMI-004)
    A representative set of validators can produce a multisig transaction that stops all future deposits and withdrawals
    A representative set of validators can produce a multisig transaction that allows the bridge to resume processing future deposits and withdrawals
    All withdrawals that are submitted while the bridge is 'stopped' are rejected
    All deposits that are submitted while the bridge is 'stopped' are rejected
    """

    eth_address = networkMod.get_eth_accounts()[6]

    bridge = network.ERC20Bridge()
    token = network.Token('VEGA')

    amount_to_deposit = 1
    trader, pubkey = utils.setup_quick_user(context)
    deposit_logs, deposit_event = bridge.erc20_deposits(context,
                                   token,
                                   trader,
                                   eth_address,
                                   amount_to_deposit,
                                   already_scaled=False)
    assert isinstance(deposit_logs['txn_hash'], str), f"ERC20 Deposit to Vega failed - no hash {deposit_logs=}"

    receipt, txn_hash = bridge.set_global_stop()
    assert receipt.status == 1, f"set_global_stop failed {receipt}"
    # check deposits blocked
    another_amount_to_deposit = 1
    trader, pubkey = utils.setup_quick_user(context)
    with pytest.raises(AssertionError, match="bridge stopped"):
        bridge.erc20_deposits(context,
                              token,
                              trader,
                              eth_address,
                              another_amount_to_deposit,
                              already_scaled=False)

    # check withdrawals blocked
    withdrawal_event = bridge.erc20_withdrawals(context,
                                                token,
                                                trader,
                                                eth_address,
                                                amount_to_deposit,
                                                already_scaled=True,
                                                expected_status='STATUS_REJECTED')
    assert 'STATUS_REJECTED' in withdrawal_event

    receipt, txn_hash = bridge.set_global_resume()
    assert receipt.status == 1, f"set_global_resume failed {receipt}"


@pytest.mark.limits
def test_adjusting_withdrawal_delay_threshold(context):
    """
    max lifetime deposit can be updated per asset via an Ethereum transaction (0003-NP-LIMI-003)
    Withdrawal delay networkMod parameter requires a wait between withdrawals creation & submission if it meets or exceeds a threshold (0003-NP-LIMI-005)
    For valid withdrawals that have been approved by validators, when the user submits the TX to the bridge smart contract:
    If the withdrawal amount is below or equal to withdrawal delay threshold, the withdrawal is accepted by the bridge smart contract
    """

    token = network.Token('VEGA')
    bridge = network.ERC20Bridge()

    logging.info(f"Adjusting asset limits using a contract eth tx")
    threshold = 500
    lifetime_limit = 10000
    scaled_threshold = str(token.erc20_token_formatter(fixed=threshold))
    scaled_lifetime_limit = str(token.erc20_token_formatter(fixed=lifetime_limit))
    bundle, nonce = Network.build_set_asset_limits_bundle(token.address,
                                                          scaled_threshold,
                                                          scaled_lifetime_limit)
    receipt, txn_hash = bridge.set_asset_limits(token.address,
                                                scaled_threshold,
                                                scaled_lifetime_limit,
                                                bundle,
                                                nonce)
    assert receipt.status == 1, f"set_asset_limits failed {receipt}"

    # If the withdrawal amount is above withdrawal delay threshold for the asset,
    # If it is submitted after withdrawal delay period, it is accepted by the bridge smart contract

    amount_to_deposit = int(threshold) + 1
    eth_address = networkMod.get_eth_accounts()[6]
    trader, pubkey = utils.setup_quick_user(context)
    deposit_logs, deposit_event = bridge.erc20_deposits(context,
                                   token,
                                   trader,
                                   eth_address,
                                   amount_to_deposit,
                                   already_scaled=False)
    assert isinstance(deposit_logs['txn_hash'], str), f"ERC20 Deposit to Vega failed - no hash {deposit_logs=}"

    # withdraw above threshold

    withdraw_delay = bridge.get_default_withdraw_delay()
    threshold = bridge.get_withdraw_threshold(token.address)
    logging.info(
        f"Will attempt withdraw {amount_to_deposit} bridge params are set {withdraw_delay} threshold {threshold}")

    amount_to_withdraw = amount_to_deposit
    withdrawal_logs = bridge.erc20_withdrawals(context,
                                               token,
                                               trader,
                                               eth_address,
                                               amount_to_withdraw,
                                               already_scaled=False)
    assert isinstance(withdrawal_logs['txn_hash'], str)


def test_validators_burn_nonce(context):
    """
    A withdrawal that is subject to delay can be cancelled by a validator (0003-NP-LIMI-006)
    """

    eth_address = networkMod.get_eth_accounts()[0]
    eth_private_key = '0xa37f4c2a678aefb5037bf415a826df1540b330b7e471aa54184877ba901b9ef0'
    mulitsig = network.MultiSigControlContract(eth_private_key, eth_address)

    # create long running withdrawal to be burned (typical use case)

    token = network.Token('VEGA')
    bridge = network.ERC20Bridge()
    amount_to_deposit = 600
    traders_eth_address = networkMod.get_eth_accounts()[0]
    trader, pubkey = utils.setup_quick_user(context)
    deposit_logs, deposit_event = bridge.erc20_deposits(context,
                                   token,
                                   trader,
                                   traders_eth_address,
                                   amount_to_deposit,
                                   already_scaled=False)
    assert isinstance(deposit_logs['txn_hash'], str), f"ERC20 Deposit to Vega failed - no hash {deposit_logs=}"

    # adjust bridge contract params threshold to ensure withdrawal delay occurs for this test
    logging.info(f"Adjusting bridge asset limits using a contract eth tx")
    threshold = 500
    lifetime_limit = 10000
    scaled_threshold = str(token.erc20_token_formatter(fixed=threshold))
    scaled_lifetime_limit = str(token.erc20_token_formatter(fixed=lifetime_limit))
    bundle, nonce = Network.build_set_asset_limits_bundle(token.address,
                                                          scaled_threshold,
                                                          scaled_lifetime_limit)
    receipt, txn_hash = bridge.set_asset_limits(token.address,
                                                scaled_threshold,
                                                scaled_lifetime_limit,
                                                bundle,
                                                nonce)
    assert receipt.status == 1, f"set_asset_limits failed {receipt}"

    # adjust bridge contract param withdrawal_delay to ensure we delay enough time to burn nonce
    withdrawal_delay = 10
    withdrawal_uom = 's'  # seconds
    receipt, txn_hash = bridge.set_withdraw_delay(withdrawal_delay,
                                                  withdrawal_uom,
                                                  )
    assert receipt.status == 1, f"set_withdraw_delay failed {receipt}"

    amount_to_withdraw_scaled = token.erc20_token_formatter(fixed=amount_to_deposit)

    withdraw_delay = bridge.get_default_withdraw_delay()
    threshold = bridge.get_withdraw_threshold(token.address)
    logging.info(
        f"Will attempt withdraw {amount_to_withdraw_scaled} from bridge / withdraw_delay {withdraw_delay} over threshold {threshold}")

    assert amount_to_withdraw_scaled > threshold
    # submit withdrawal
    # ensure large delay where amount > delay threshold causing process to wait for 5 days

    withdrawal_id = networkMod.submit_vega_withdraw_asset(context,
                                                          trader,
                                                          bridge.get_vega_asset_id(token.address).strip('0x'),
                                                          amount_to_withdraw_scaled,
                                                          traders_eth_address,
                                                          already_scaled=True)

    vega_erc20_response = networkMod.get_withdrawal_vega_approval(withdrawal_id)

    approval_receipt = token.approve_transaction(token.address,
                                                 amount_to_withdraw_scaled,
                                                 traders_eth_address)
    assert approval_receipt.status == 1

    assert len(vega_erc20_response.nonce) > 0, f"Cant find nonce in vega_erc20_response {vega_erc20_response}"
    nonce_to_burn = vega_erc20_response.nonce
    submitter = traders_eth_address

    logs = mulitsig.burn_nonce(nonce_to_burn, submitter)
    assert logs[0].status == 1, f"Unsuccessful burn_nonce {nonce_to_burn} {submitter}"

    # attempt complete withdrawal after nonce burnt

    time.sleep(withdrawal_delay)  # ensure sleep at least withdrawal delay

    with pytest.raises(exceptions.SolidityError, match='nonce already used'):
        bridge.withdraw_asset_to_ethereum(
            test_eth_account=traders_eth_address,
            address=token.address,
            amount=vega_erc20_response.amount,
            nonce=vega_erc20_response.nonce,
            creation=vega_erc20_response.creation,
            signatures=vega_erc20_response.signatures)

    # try burn again same nonce
    solidity_exception = mulitsig.burn_nonce(nonce_to_burn, submitter)
    assert 'nonce already used' in solidity_exception
