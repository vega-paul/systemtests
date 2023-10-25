import concurrent.futures
import logging
import secrets
import time
from random import choices
from string import ascii_uppercase

import pytest
import json
from web3.exceptions import ContractLogicError

from modules.utils import utils
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.vegacapsule import network
from modules.rewardMod import rewardMod
from modules.lpMod import liqProvMod
from settings import busEventTypeDict, GLOBAL_REWARDS_ACCOUNT_NUMBER

import secrets
from eth_account import Account

import settings


@pytest.fixture()
def get_quantum_multiple():
    return networkMod.get_network_param(key="spam.protection.minimumWithdrawalQuantumMultiple")


@pytest.mark.full
@pytest.mark.erc20
@pytest.mark.smoke
def test_propose_new_erc20_token(context, proposer, traders):
    """
    As a user I can submit a new proposal asset to be used in vega (0027-ASSP-001)
    As a user I can vote for an asset proposal. (0027-ASSP-002)
    As a user, original submitter of the asset, I can call the node to get a signature of the asset, so I can send it
    to the asset bridge, and whitelist the asset. (0027-ASSP-003)
    As a node, when a new asset proposal is emitted, I can validate the asset with it's chain, and send the result of
    the validation through the chain to the other nodes (first phase proposal) (0027-ASSP-005)
    As a node, when a new asset is accepted through governance, I can sign a payload to the user so they can whitelist
    the asset with the bridge (0027-ASSP-006)
    AS a node, I receive events from the external blockchain queue, that's confirm the asset is enabled in the bridge.
    (0027-ASSP-007)
    A valid multisig bundle can be passed to the list_asset function to successfully add a token to the allowed list
    (0031-ETHB-016)
    An Ethereum Address can call the deposit function and successfully deposit any token that is listed via list_asset
    (0031-ETHB-008)
    A valid multisig bundle can be passed to the withdraw function to successfully withdraw an ERC20 asset
    (0031-ETHB-013)
    An asset of that class can Be voted into Vega (0040-ASSF-001)
    A voted-in asset can be deposited into a Vega bridge (0040-ASSF-003)
    A properly deposited asset is credited to the appropriate user (0040-ASSF-004)
    A withdrawal can be requested and verified by Vega validator nodes (0040-ASSF-005)
    multisig withdrawal order signatures from Vega validator nodes can be aggregated at the request of the user
    (0040-ASSF-006)
    A user can submit the withdrawal order and receive their asset (0040-ASSF-007)
    Deposited ERC20 must be credited on Vega (0031-ETHB-059)
    """
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    # Now deposit some tokens for this asset
    erc20_asset.deposit_asset(vega_pubkey=trader1_pubkey, amount=trader_deposit)
    erc20_asset.withdraw_asset(from_vega_wallet=trader1_pubkey)


@pytest.mark.full
@pytest.mark.erc20
def test_update_asset_quantum(proposer, traders):
    """
    If an update asset proposal passed and it changes `quantum` *only* then this new value
    becomes used immediately on enactment. (0013-ACCT-025)
    """
    # Create new asset
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TESTQ",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=5,
        quantum=10000000,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    # check enabled event is emitted
    search_list = [
        erc20_asset.vega_asset_id,
        "STATUS_ENABLED",
        '"quantum":"10000000"',
    ]
    asset_event = utils.scan_events(busEventTypeDict.get("Asset")["Name"], search_list=search_list)
    assert len(asset_event) > 0

    # Create a market and lp commit amount since it scales with quantum
    trader_deposit = 100000
    trader1_pubkey = settings.context["pubkeys"][traders[0]]
    lp_trader1_pubkey = settings.context["pubkeys"][traders[1]]
    proposer_deposit = 10000000
    proposer_pubkey = settings.context["pubkeys"][proposer]

    deposit_profile = [
        {"pubKey": trader1_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": lp_trader1_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": proposer_deposit},
        {"pubKey": proposer_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": proposer_deposit},
    ]
    astsMod.deposit_assets_by_profile(deposit_profile)
    market = governMod.Market(
        settings.context, proposer=proposer, assetId=erc20_asset.vega_asset_id, sla_provider=proposer
    )  # reuse proposer to avoid 2nd deposit
    market.propose(proposer, state="Enacted")

    lp_min_commit = liqProvMod.min_lp_commitment(erc20_asset.vega_asset_id)
    lp = liqProvMod.LiquidityProvider(
        market.id, sla_provider=traders[1], commit_amount=lp_min_commit, already_scaled=True
    )
    lp.new_provision()
    lp.amend_provision(commit_amount=lp_min_commit - 1, error_msg="commitment amount is too low")

    # increase quantum for asset
    erc20_asset.quantum = 10000000000
    erc20_asset.update_propose(proposer=proposer)
    erc20_asset.set_asset_limits()

    search_list = [
        erc20_asset.vega_asset_id,
        "STATUS_ENABLED",
        '"quantum":"10000000000"',
    ]
    amended_asset_event = utils.scan_events(busEventTypeDict.get("Asset")["Name"], search_list=search_list)
    assert len(amended_asset_event) > 0

    # check the new min commit is in affect
    lp_min_commit_amended = liqProvMod.min_lp_commitment(erc20_asset.vega_asset_id)
    lp.amend_provision(commit_amount=lp_min_commit_amended - 1, error_msg="commitment amount is too low")
    lp.amend_provision(commit_amount=lp_min_commit_amended)


@pytest.mark.full
@pytest.mark.erc20
def test_deposit_to_global_rewards_account(context, proposer, traders, get_quantum_multiple):
    """
    It is possible to deposit funds from Ethereum directly into the global rewards account by specifying
    the 0 Vega address. (0013-ACCT-027)
    """
    trader_deposit = 100000
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )

    # Create the token in ganache
    erc20_asset.deploy_contract()

    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    eth_acc = governMod.get_w3().eth.accounts[0]
    amount = astsMod.scale_to_asset_decimal_places(asset=erc20_asset.vega_asset_id, amount=trader_deposit)

    # Take market global rewards account balance
    rewardMod.get_api_asset_reward_pool(
        asset_id=erc20_asset.vega_asset_id,
        expected_value=0,
    )

    bridge = governMod.ERC20Bridge()
    bridge.erc20_deposit_workflow(
        erc20_asset.token,
        wallet_public_key=GLOBAL_REWARDS_ACCOUNT_NUMBER,
        test_eth_account=eth_acc,
        no_of_tokens_to_mint_override=amount,
    )

    accountsMod.wait_for_balances_greater(
        ["network"],
        [0],
        type="Reward",
        asset=erc20_asset.vega_asset_id,
    )

    # Take market global rewards account details after the deposit
    rewardMod.get_api_asset_reward_pool(
        asset_id=erc20_asset.vega_asset_id,
        expected_value=amount,
    )


@pytest.mark.full
@pytest.mark.erc20
def test_propose_new_erc20_token_twice(proposer):
    """
    Test that trying to propose a new ERC20 asset when one already exists at that contract address
    causes the proposal to be rejected
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)

    # just so we can always be sure they are identical
    def make_erc20_asset(contract_address=None):
        return governMod.ERC20Asset(
            name="Test Asset",
            sym="TEST",
            contract_address=contract_address,
            withdraw_threshold=as_withdraw_thresh,
            lifetime_limit=as_life_limit,
            decimals=18,
        )

    # make one asset
    erc20_asset = make_erc20_asset()
    erc20_asset.deploy_contract()
    erc20_asset.propose(proposer)

    # try to propose an identical asset
    identical_asset = make_erc20_asset(contract_address=erc20_asset.contract_address)
    identical_asset.propose(proposer, proposal_exception_expected=True)
    assert identical_asset.current_proposal.rejection_reason == "PROPOSAL_ERROR_ERC20_ADDRESS_ALREADY_IN_USE"

    # list the first asset
    erc20_asset.list_asset()

    # propose again
    identical_asset.propose(proposer, proposal_exception_expected=True)
    assert identical_asset.current_proposal.rejection_reason == "PROPOSAL_ERROR_ERC20_ADDRESS_ALREADY_IN_USE"


@pytest.mark.full
@pytest.mark.erc20
def test_propose_new_erc20_after_first_rejected(proposer):
    """
    Test that after a rejected proposal of an ERC20 asset, that another proposal for the same asset can be made
    and can become enacted
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)

    # just so we can always be sure they are identical
    def make_erc20_asset(contract_address=None):
        return governMod.ERC20Asset(
            name="Test Asset",
            sym="TEST",
            contract_address=contract_address,
            withdraw_threshold=as_withdraw_thresh,
            lifetime_limit=as_life_limit,
            decimals=18,
        )

    # make one asset
    erc20_asset = make_erc20_asset()
    erc20_asset.deploy_contract()
    erc20_asset.propose(proposer, state="Open")
    wait_until = erc20_asset.current_proposal.closeTimeOffset + 2
    governMod.wait_for_proposal_state(erc20_asset.current_proposal.id, state="STATE_DECLINED", wait=wait_until)

    # try to propose an identical asset, it should work
    identical_asset = make_erc20_asset(contract_address=erc20_asset.contract_address)
    identical_asset.propose(proposer)
    identical_asset.list_asset()


@pytest.mark.full
@pytest.mark.erc20
def test_trade_with_erc20_asset_in_market(context, traders, proposer):
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    trader2_pubkey = context["pubkeys"][traders[1]]
    proposer_deposit = 10000000
    proposer_pubkey = context["pubkeys"][proposer]

    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    # Now deposit some tokens for this asset
    deposit_profile = [
        {"pubKey": trader1_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": trader2_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": proposer_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": proposer_deposit},
    ]
    astsMod.deposit_assets_by_profile(deposit_profile)
    market = governMod.Market(
        context, proposer=proposer, assetId=erc20_asset.vega_asset_id, sla_provider=proposer
    )  # reuse proposer to avoid 2nd deposit
    market.propose(proposer, state="Enacted")

    # Put in enough orders to cause the market to leave opening auction and produce one trade.
    balances = accountsMod.get_balances(traders[0:2], asset=erc20_asset.vega_asset_id, market=market.id)
    order_profile_dict = [
        {"market": market.id, "size": 1, "price": 1000, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 10000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # Wait for one of the orders to fill so that the balances have stabilised for the withdraw call.
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_FILLED")

    erc20_asset.withdraw_asset(from_vega_wallet=trader1_pubkey)


@pytest.mark.full
@pytest.mark.erc20
@pytest.mark.parametrize("quantum, message", [("", "is required"), (0, "must be positive"), (-1, "must be positive")])
def test_quantum_is_a_required_parameter(context, proposer, quantum, message):
    """
    quantum is a required parameter (0027-ASSP-004)
    Every asset must specify quantum and this must be an integer strictly greater than 0 (0040-ASSF-008)
    ERC20 Validation: quantum must be an integer strictly greater than 0 (0027-ASSP-019)
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()
    # Override quantum param in asset submission. Setting to empty string is the same as not including.
    erc20_asset.quantum = quantum
    erc20_asset.propose(proposer, state="Rejected", wallet_exception_expected=True)
    assert (
        f"proposal_submission.terms.change.new_asset.changes.quantum ({message})"
        in erc20_asset.current_proposal.wallet_exception
    )


@pytest.fixture(scope="function")
def deployed_unlisted_asset(context):
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()
    return erc20_asset


@pytest.mark.full
@pytest.mark.erc20
def test_invalid_list_asset_signature_bundle(context, proposer, deployed_unlisted_asset):
    """
    An invalid multisig bundle is rejected by the list_asset function (0031-ETHB-017)
    """
    erc20_asset = deployed_unlisted_asset

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)

    # Manually wait for bundle
    bundle, nonce = erc20_asset.wait_for_signature_bundle()

    bridge = network.ERC20Bridge()
    # First try listing with an empty bundle.
    with pytest.raises(Exception, match="revert must contain at least 1 sig"):
        bridge.list_asset(
            asset_source=erc20_asset.contract_address,
            vega_asset_id=erc20_asset.vega_asset_id,
            lifetime_limit=erc20_asset.lifetime_limit,
            withdraw_threshold=erc20_asset.withdraw_threshold,
            signature_bundle="".encode(),
            nonce=nonce,
        )
    # Then try listing with one character removed from the valid bundle
    with pytest.raises(Exception, match="revert bad sig length"):
        bridge.list_asset(
            asset_source=erc20_asset.contract_address,
            vega_asset_id=erc20_asset.vega_asset_id,
            lifetime_limit=erc20_asset.lifetime_limit,
            withdraw_threshold=erc20_asset.withdraw_threshold,
            signature_bundle=bytes(bundle[:-1], "utf-8"),
            nonce=nonce,
        )
    # Try with an extra character
    with pytest.raises(Exception, match="revert bad sig length"):
        bridge.list_asset(
            asset_source=erc20_asset.contract_address,
            vega_asset_id=erc20_asset.vega_asset_id,
            lifetime_limit=erc20_asset.lifetime_limit,
            withdraw_threshold=erc20_asset.withdraw_threshold,
            signature_bundle=bytes(bundle + "a", "utf-8"),
            nonce=nonce,
        )
    # Try with a difference nonce
    with pytest.raises(Exception, match="revert bad signatures"):
        bridge.list_asset(
            asset_source=erc20_asset.contract_address,
            vega_asset_id=erc20_asset.vega_asset_id,
            lifetime_limit=erc20_asset.lifetime_limit,
            withdraw_threshold=erc20_asset.withdraw_threshold,
            signature_bundle=bundle,
            nonce=str(int(nonce) + 1),
        )
    # Correct length signature with random string, correct nonce.
    with pytest.raises(Exception, match="revert bad signatures"):
        bridge.list_asset(
            asset_source=erc20_asset.contract_address,
            vega_asset_id=erc20_asset.vega_asset_id,
            lifetime_limit=erc20_asset.lifetime_limit,
            withdraw_threshold=erc20_asset.withdraw_threshold,
            signature_bundle=bundle[:-2] + "db",  # Can make invalid by modifying last characters.
            nonce=nonce,
        )

    # Confirm the legit case works
    bridge.list_asset(
        asset_source=erc20_asset.contract_address,
        vega_asset_id=erc20_asset.vega_asset_id,
        lifetime_limit=erc20_asset.lifetime_limit,
        withdraw_threshold=erc20_asset.withdraw_threshold,
        signature_bundle=bundle,
        nonce=nonce,
    )


@pytest.mark.full
@pytest.mark.erc20
def test_list_already_listed_asset(context, proposer, deployed_unlisted_asset):
    erc20_asset = deployed_unlisted_asset

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    with pytest.raises(Exception, match="revert asset already listed"):
        erc20_asset.list_asset()


@pytest.mark.full
@pytest.mark.erc20
def test_invalid_withdraw_signature_bundle(context, proposer, deployed_unlisted_asset, traders, get_quantum_multiple):
    """
    An invalid multisig bundle will be rejected from withdraw (0031-ETHB-014)
    """
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    erc20_asset = deployed_unlisted_asset
    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    erc20_asset.deposit_asset(vega_pubkey=trader1_pubkey, amount=trader_deposit)
    min_withdrawal = int(get_quantum_multiple.network_parameter.value) * erc20_asset.quantum

    # Submit withdraw request to vega.
    wth_id, _ = networkMod.submit_vega_withdraw_asset(
        context,
        trader=traders[0],
        erc20_asset_id=erc20_asset.vega_asset_id,
        amount=min_withdrawal,
        trader_eth=erc20_asset.deployer_eth,
        already_scaled=True,
    )
    # Retrieve response from event stream (contains bundle)
    response_erc20_vega = networkMod.get_withdrawal_vega_approval(wth_id)

    # Now submit invalid withdrawal requests to the bridge.
    bridge = network.ERC20Bridge()

    # Empty signature
    with pytest.raises(ContractLogicError, match="revert must contain at least 1 sig"):
        bridge.withdraw_asset_to_ethereum(
            test_eth_account=erc20_asset.deployer_eth,
            address=erc20_asset.contract_address,
            amount=response_erc20_vega.amount,
            nonce=response_erc20_vega.nonce,
            creation=response_erc20_vega.creation,
            signatures="".encode(),
        )

    # Then try withdrawing with one character removed from the valid bundle
    with pytest.raises(ContractLogicError, match="revert bad sig length"):
        bridge.withdraw_asset_to_ethereum(
            test_eth_account=erc20_asset.deployer_eth,
            address=erc20_asset.contract_address,
            amount=response_erc20_vega.amount,
            nonce=response_erc20_vega.nonce,
            creation=response_erc20_vega.creation,
            signatures=bytes(response_erc20_vega.signatures[:-1], "utf-8"),
        )

    # Try with an extra character
    with pytest.raises(ContractLogicError, match="revert bad sig length"):
        bridge.withdraw_asset_to_ethereum(
            test_eth_account=erc20_asset.deployer_eth,
            address=erc20_asset.contract_address,
            amount=response_erc20_vega.amount,
            nonce=response_erc20_vega.nonce,
            creation=response_erc20_vega.creation,
            signatures=bytes(response_erc20_vega.signatures + "a", "utf-8"),
        )

    # Try with a difference nonce
    with pytest.raises(ContractLogicError, match="revert bad signatures"):
        bridge.withdraw_asset_to_ethereum(
            test_eth_account=erc20_asset.deployer_eth,
            address=erc20_asset.contract_address,
            amount=response_erc20_vega.amount,
            nonce=str(int(response_erc20_vega.nonce) + 1),
            creation=response_erc20_vega.creation,
            signatures=response_erc20_vega.signatures,
        )

    # Correct length signature with random string, correct nonce.
    with pytest.raises(ContractLogicError, match="revert bad signatures"):
        bridge.withdraw_asset_to_ethereum(
            test_eth_account=erc20_asset.deployer_eth,
            address=erc20_asset.contract_address,
            amount=response_erc20_vega.amount,
            nonce=response_erc20_vega.nonce,
            creation=response_erc20_vega.creation,
            signatures=response_erc20_vega.signatures[:-2] + "db",
        )  # Can make invalid by modifying last characters.

    # Valid case to check it would have worked.
    bridge.withdraw_asset_to_ethereum(
        test_eth_account=erc20_asset.deployer_eth,
        address=erc20_asset.contract_address,
        amount=response_erc20_vega.amount,
        nonce=response_erc20_vega.nonce,
        creation=response_erc20_vega.creation,
        signatures=response_erc20_vega.signatures,
    )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.erc20
def test_modify_erc20_asset(context, proposer, traders):
    """
    As a node, when an existing asset is modified through governance changing any one of maximumLifetimeDeposit or
    withdrawalDelayThreshold, emit a signed a payload to the world so that they can update the corresponding parameters
    on the bridge (0027-ASSP-008)
    """
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    trader2_pubkey = context["pubkeys"][traders[1]]
    proposer_deposit = 10000000
    proposer_pubkey = context["pubkeys"][proposer]

    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    new_life_limit = astsMod.scale_to_asset_decimal_places(amount=500000000, override_asset_precision=18)
    erc20_asset.lifetime_limit = new_life_limit
    erc20_asset.update_propose(proposer)
    erc20_asset.set_asset_limits()

    # Now deposit some tokens for this asset
    deposit_profile = [
        {"pubKey": trader1_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": trader2_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": proposer_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": proposer_deposit},
    ]
    astsMod.deposit_assets_by_profile(deposit_profile)

    # Create a market so that we can confirm we can modify an asset that is in use.
    market = governMod.Market(context, proposer=proposer, assetId=erc20_asset.vega_asset_id)
    market.propose(proposer, state="Enacted")
    # Put in enough orders to cause the market to leave opening auction and produce one trader.
    balances = accountsMod.get_balances(traders[0:2], asset=erc20_asset.vega_asset_id, market=market.id)
    order_profile_dict = [
        {"market": market.id, "size": 1, "price": 1000, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 10000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # Wait for one of the orders to fill so that the balances have stabilised for the withdrawal call.
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_FILLED")

    erc20_asset.withdraw_asset(from_vega_wallet=trader1_pubkey)
    # Attempt to deposit an amount beyond the old lifetimeLimit, but less than new. Should work.
    astsMod.deposit_assets_by_profile(
        [
            {
                "pubKey": trader1_pubkey,
                "asset_id": erc20_asset.vega_asset_id,
                "amount": as_life_limit,
                "add_precision": False,
            }
        ]
    )
    # Now deposit over the new lifetime limit.
    with pytest.raises(AssertionError, match="revert deposit over lifetime limit"):
        astsMod.deposit_assets_by_profile(
            [
                {
                    "pubKey": trader1_pubkey,
                    "asset_id": erc20_asset.vega_asset_id,
                    "amount": new_life_limit,
                    "add_precision": False,
                }
            ]
        )


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_proposal_name_and_code(context, proposer, traders):
    """
    0027-ASSP-010: An ERC20 proposal must provide a name and that name must exactly equal the name of the ERC20 token on the target chain
    0027-ASSP-011: An ERC20 proposal must provide a code and that code must exactly equal the name of the ERC20 token on the target chain
    0027-ASSP-012: An ERC20 proposal must provide a decimal places property and that property must exactly equal the decimal places property of the ERC20 token on the target chain
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    # create erc20 asset
    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)

    # get asset
    current_asset = astsMod.get_asset_by_id(erc20_asset.vega_asset_id)

    # list the asset
    assert current_asset.get("details").get("name") == test_asset_name
    assert current_asset.get("details").get("symbol") == test_asset_code
    assert int(current_asset.get("details").get("decimals")) == int(test_asset_decimals)

    # redo the whole test again but with blank values expecting wallet errors
    # create the asset
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name=test_asset_name,
        sym=test_asset_code,
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=test_asset_decimals,
    )

    erc20_asset.name = ""

    # Create the token in ganache
    erc20_asset.deploy_contract()

    erc20_asset.propose(proposer, wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.new_asset.changes.name (is required)"
        in erc20_asset.current_proposal.wallet_response
    )

    erc20_asset.sym = ""
    erc20_asset.name = test_asset_name

    erc20_asset.propose(proposer, wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.new_asset.changes.symbol (is required)"
        in erc20_asset.current_proposal.wallet_response
    )

    erc20_asset.decimals = 0
    erc20_asset.sym = test_asset_code

    erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)
    # erc20 asset contract dps and proposal dps mismtch so expect a rejection/reason
    assert erc20_asset.current_proposal.state == "STATE_REJECTED"
    assert erc20_asset.current_proposal.rejection_reason == "PROPOSAL_ERROR_NODE_VALIDATION_FAILED"


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_proposal_name_and_code_do_not_match(context, proposer, traders):
    """
    0027-ASSP-013: If the contract name or code do not match, or the contract does not exist, or is not an ERC20
    contract, the proposal must be rejected and the rejection reason and error details fields should indicate which rule failed
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)

    # Override name param in asset submission.
    erc20_asset.name = test_asset_name[::-1]

    erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason

    erc20_asset.sym = test_asset_code[::-1]

    erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason

    erc20_asset.decimals = 15

    erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_proposal_passes_node_validation_does_not_pass_governance(context, proposer, traders):
    """
    0027-ASSP-015: A new ERC20 proposal that passes node validation but is does not pass normal governance rules is rejected
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)

    # Override name param in asset submission.
    erc20_asset.name = test_asset_name[::-1]
    erc20_asset.sym = test_asset_code[::-1]

    # Create the proposal in vega. Vote.
    erc20_asset.propose(
        proposer,
        closeTimeOffSec=11,
        enactTimeOffSec=13,
        validTimeOffSec=12,
        state="Rejected",
        wallet_exception_expected=True,
    )

    # assert expected wallet exception
    logging.info(
        f'Wallet exception f{erc20_asset.current_proposal.wallet_response} for erc20 asset id {context["AssetID"]} with state {erc20_asset.current_proposal.reqd_event_state}'
    )
    assert (
        "proposal_submission.terms.validation_timestamp (cannot be after or equal to closing time"
        in erc20_asset.current_proposal.wallet_response
    )


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_proposal_passes_governance_does_not_pass_node_validation(context, proposer, traders):
    """
    0027-ASSP-016: A new ERC20 proposal that passes normal governance rules but fails node validation is rejected
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)

    # Override name param in asset submission.
    erc20_asset.decimals = test_asset_decimals - 1

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_proposal_validation_occurs_voting_opens_and_before_it_closes(context, proposer, traders):
    """
    0027-ASSP-017: validationTimestamp must occur after the governance proposal opens voting, and before it closes
    0027-ASSP-018: validationTimestamp must be provided and in the future for all new ERC20 asset proposals
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)

    # Create a proposal with closeTimeOffSec==validTimeOffSec
    erc20_asset.propose(
        proposer,
        closeTimeOffSec=12,
        enactTimeOffSec=13,
        validTimeOffSec=12,
        state="Rejected",
        wallet_exception_expected=True,
    )

    # assert expected wallet exception
    logging.info(
        f'Wallet exception f{erc20_asset.current_proposal.wallet_response} for erc20 asset id {context["AssetID"]} with state {erc20_asset.current_proposal.reqd_event_state}'
    )
    assert (
        "proposal_submission.terms.validation_timestamp (cannot be after or equal to closing time"
        in erc20_asset.current_proposal.wallet_response
    )

    # Create a proposal with closeTimeOffSec<validTimeOffSec
    erc20_asset.propose(
        proposer,
        closeTimeOffSec=11,
        enactTimeOffSec=13,
        validTimeOffSec=12,
        state="Rejected",
        wallet_exception_expected=True,
    )

    # assert expected wallet exception
    logging.info(
        f'Wallet exception f{erc20_asset.current_proposal.wallet_response} for erc20 asset id {context["AssetID"]} with state {erc20_asset.current_proposal.reqd_event_state}'
    )
    assert (
        "proposal_submission.terms.validation_timestamp (cannot be after or equal to closing time"
        in erc20_asset.current_proposal.wallet_response
    )

    # Create a proposal with validTimeOffSec=-1
    """ validationTimestamp must be provided and in the future for all new ERC20 asset proposals (0027-ASSP-018) """
    erc20_asset.propose(
        proposer,
        closeTimeOffSec=11,
        enactTimeOffSec=13,
        validTimeOffSec=-1,
        state="Rejected",
        proposal_exception_expected=True,
    )

    assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason
    assert (
        erc20_asset.current_proposal.error_details
        == "proposal validation timestamp must be within 1-172800 seconds from submission time"
    )

    # Create a proposal with closeTimeOffSec>validTimeOffSec
    erc20_asset.propose(proposer, closeTimeOffSec=12, enactTimeOffSec=13, validTimeOffSec=11)


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_proposal_validation_occurs_according_to_validation_timestamp(context, proposer, traders):
    """
    This validation occurs according to the validationTimestamp field in the proposal (0027-ASSP-014)
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    # Sadly, this next bit is unreliable, because it involves getting a proposal to finish validation time before
    # vega has time to do it, so we'll need to loop to catch one like this.
    case_achieved = False
    attempts = 0
    while not case_achieved and attempts < 10:
        attempts += 1
        if attempts > 1:
            utils.pause_until_new_epoch()  # avoid spam check
        logging.info(f"Attempt {attempts} getting a proposal to fail validation time.")
        try:
            erc20_asset = astsMod.create_unlisted_asset(
                name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals
            )
            # Set validation time too short so that vega has no time to validate.
            erc20_asset.propose(
                proposer,
                closeTimeOffSec=4,
                enactTimeOffSec=4,
                validTimeOffSec=1,
                state="Rejected",
                proposal_exception_expected=True,
            )

            if getattr(erc20_asset.current_proposal, "rejection_reason"):
                assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason
                case_achieved = True
                break

        except AssertionError as e:
            if "Proposal end state STATE_DECLINED is not the required state" in str(e):
                # This is fine. It means that vega was fast. Let's try again
                # But let's check it wasn't a lie first!
                prop_time = int(erc20_asset.current_proposal.event["proposal"]["timestamp"]) / 10000000000
                prop_validation_time = erc20_asset.current_proposal.submission.terms.validation_timestamp
                assert prop_validation_time > prop_time, f"Proposal should have been rejected!"
                continue
            if "proposal validation timestamp must be within 1-172800 seconds" in str(e):
                # This is fine, just means we were slow getting the transaction into vega, so validation time was in the
                # past.
                # But let's check it wasn't a lie first!
                prop_time = int(erc20_asset.current_proposal.event["proposal"]["timestamp"]) / 10000000000
                prop_validation_time = erc20_asset.current_proposal.submission.terms.validation_timestamp
                assert prop_validation_time < prop_time, f"Proposal incorrectly rejected!"
                continue
            else:
                raise

    assert (
        case_achieved
    ), f"Unable to test proposal validation time is respected. See logs for details. Last attempt: {erc20_asset.current_proposal.state}, {erc20_asset.current_proposal.rejection_reason}"


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_withdrawal_delay_threshold(context, proposer, traders):
    """
    There is an asset X on vega / bridge with withdrawal delay threshold t1. Withdrawal in asset X below t1 has no delay
    i.e. can be finalised on Ethereum as soon as the withdrawal bundle is received.
    A withdrawal in asset X above t1 will be rejected by the bridge before time bundle creation + delay but can be
    finalised after delay time passes from bundle creation. Here delay is the global bridge delay parameter. (0027-ASSP-023)
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    # create the bridge
    bridge = network.ERC20Bridge()

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)

    withdrawal_delay = 10
    withdrawal_uom = "s"  # seconds
    bridge.set_withdraw_delay(withdrawal_delay, withdrawal_uom)

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    trader1_pubkey = context["pubkeys"][traders[0]]
    trader_deposit = 100000
    erc20_asset.deposit_asset(vega_pubkey=trader1_pubkey, amount=trader_deposit)
    # withdrawal in asset X above t1 will be rejected
    erc20_asset.withdraw_asset(from_vega_wallet=trader1_pubkey, amount=999, withdraw_retry=True)

    logging.info(f"Starting withdraw after delay")
    withdrawal_after_delay = erc20_asset.withdraw_asset(
        from_vega_wallet=trader1_pubkey, amount=1000, withdraw_retry=True
    )
    logging.info(f"Withdraw after delay: {withdrawal_after_delay}")

    events = utils.scan_events(
        busEventTypeDict.get("Withdrawal")["Name"],
        tx_hash=withdrawal_after_delay.get("txn_hash"),
        tmout=time.time() + 30,
        state="STATUS_FINALIZED",
        rows_reqd=1,
    )

    assert (
        len(events) == 1
    ), f'Withdrawal with id:{withdrawal_after_delay.get("withdrawal_id")} and amount:{withdrawal_after_delay.get("amount")} and tx_hash: {withdrawal_after_delay.get("txn_hash")}'
    assert int(withdrawal_after_delay.get("function_execution_time")) >= withdrawal_delay - 5
    assert int(withdrawal_after_delay.get("function_execution_time")) <= withdrawal_delay + 5


@pytest.mark.full
@pytest.mark.erc20
def test_erc20_asset_withdrawal_changed_delay_threshold(context, proposer, traders):
    """
    There is an asset X on vega / bridge with withdrawal delay threshold t1.
    An asset update proposal is submitted to change these to t2;
    it passes voting and is submitted to Ethereum bridge contract.
    The new thresholds now apply i.e. withdrawal in asset X below t2 has no delay
    i.e. can be finalised on Ethereum as soon as the withdrawal bundle is received.
    A withdrawal in asset X above t2 will be rejected by the bridge before time bundle creation
    + delay but can be finalised after delay time passes from bundle creation.
    Here delay is the global bridge delay parameter. (0027-ASSP-024)
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    bridge = network.ERC20Bridge()

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)

    withdrawal_delay = 10
    withdrawal_uom = "s"  # seconds
    bridge.set_withdraw_delay(withdrawal_delay, withdrawal_uom)

    erc20_asset.withdraw_threshold = erc20_asset.withdraw_threshold * 2
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()

    trader1_pubkey = context["pubkeys"][traders[0]]
    trader_deposit = 100000
    erc20_asset.deposit_asset(vega_pubkey=trader1_pubkey, amount=trader_deposit)
    withdrawal_under_threshold = erc20_asset.withdraw_asset(
        from_vega_wallet=trader1_pubkey, amount=1999, withdraw_retry=True
    )
    logging.info(f"{withdrawal_under_threshold=}")

    events = utils.scan_events(
        busEventTypeDict.get("Withdrawal")["Name"],
        tx_hash=withdrawal_under_threshold.get("txn_hash"),
        tmout=time.time() + 30,
        state="STATUS_FINALIZED",
        rows_reqd=1,
    )
    assert (
        len(events) == 1
    ), f'Withdrawal with id:{withdrawal_under_threshold.get("withdrawal_id")} and amount:{withdrawal_under_threshold.get("amount")} and tx_hash: {withdrawal_under_threshold.get("txn_hash")}'

    withdrawal_above_threshold = erc20_asset.withdraw_asset(
        from_vega_wallet=trader1_pubkey, amount=2000, withdraw_retry=True
    )
    logging.info(f"{withdrawal_above_threshold=}")

    assert int(withdrawal_above_threshold.get("function_execution_time")) >= withdrawal_delay - 5
    assert int(withdrawal_above_threshold.get("function_execution_time")) <= withdrawal_delay + 5


@pytest.mark.full
@pytest.mark.erc20
def test_contract_invalid_address_validated(context, proposer):
    """
    An invalid contract address, specified in the ERC20 proposal **must** be rejected (0027-ASSP-021)
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)
    erc20_asset.contract_address = "bogus-0x7D88CD817227D599815d407D929af18Bb8D57176"

    # Create a proposal with invalid contract address
    erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)

    assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason


def get_random_eth_address():
    priv = secrets.token_hex(32)
    private_key = "0x" + priv
    acct = Account.from_key(private_key)
    return acct.address


@pytest.mark.full
@pytest.mark.erc20
def test_contract_address_validated(context, proposer):
    """
    An valid contract address which cannot be found in ethereum, specified in the ERC20 proposal **must** be rejected (0027-ASSP-022)
    """

    test_asset_name = f"Test Asset Name {utils.stringRand(10)}"
    test_asset_code = "".join(choices(ascii_uppercase, k=3))
    test_asset_decimals = 18

    erc20_asset = astsMod.create_unlisted_asset(name=test_asset_name, sym=test_asset_code, decimals=test_asset_decimals)
    erc20_asset.contract_address = get_random_eth_address()

    # Create a proposal with invalid contract address
    erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)

    assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason


@pytest.mark.skip("test fails on CI: https://github.com/vegaprotocol/system-tests/issues/1330")
@pytest.mark.network_infra
@pytest.mark.erc20
def test_non_erc20_contract(context, proposer):
    """
    A valid contract address, which exists in ethereum and is specified in the ERC20 proposal **must** be validated as conforming as an ERC20 asset (0027-ASSP-009)
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=network.ERC20Bridge().address,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )

    try:
        erc20_asset.propose(proposer, state="Rejected", proposal_exception_expected=True)
        assert "PROPOSAL_ERROR_NODE_VALIDATION_FAILED" in erc20_asset.current_proposal.rejection_reason
    finally:
        # Ganache crashes currently when we are using a contract address that does not get validated.
        # So in order to be able to continue with the tests we are resetting the network and marking this test for network infra.
        network.Network.reset_network()


def make_erc20_asset(
    name=None, sym="TEST", contract_address=None, withdraw_threshold=None, lifetime_limit=None, decimals=18
):
    return governMod.ERC20Asset(
        name=name,
        sym=sym,
        contract_address=contract_address,
        withdraw_threshold=withdraw_threshold,
        lifetime_limit=lifetime_limit,
        decimals=decimals,
    )


@pytest.mark.full
@pytest.mark.erc20
def test_only_one_proposal_is_accepted_from_more_identical_ones(proposer):
    """
    0027-ASSP-020
    There can be multiple concurrent proposals for the same new ERC20 asset (same means identical Ethereum address).
    Once the nodes agree (based on events from the external blockchain queue), that the asset is enabled on the bridge
    all the remaining proposals for the same asset are cancelled.
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)

    # create an asset
    erc20_asset = make_erc20_asset(
        name="CloneAsset", withdraw_threshold=as_withdraw_thresh, lifetime_limit=as_life_limit
    )
    erc20_asset.deploy_contract()
    # create an asset identical to the first one (reuse contract address)
    identical_asset = make_erc20_asset(
        name="CloneAsset",
        contract_address=erc20_asset.contract_address,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
    )

    # send both proposals at once and catch the error
    with pytest.raises(AssertionError, match="PROPOSAL_ERROR_ERC20_ADDRESS_ALREADY_IN_USE"):
        with concurrent.futures.ThreadPoolExecutor() as executor:
            for asset in [erc20_asset, identical_asset]:
                executor.submit(asset.propose(proposer))

    # doublecheck to see both the enacted and rejected proposal events
    proposal_events = utils.scan_events(
        busEventTypeDict.get("Proposal")["Name"], OnlyFirstOrder=False, search_list=["CloneAsset"]
    )
    enactment_events = [event for event in proposal_events if "STATE_ENACTED" in event and "CloneAsset" in event]
    rejection_events = [event for event in proposal_events if "STATE_REJECTED" in event and "CloneAsset" in event]

    assert len(enactment_events) == 1
    assert len(rejection_events) == 1

    # make sure the enacted and rejected proposals are different
    enactment = json.loads(enactment_events[0])
    rejection = json.loads(rejection_events[0])
    assert enactment["proposal"]["id"] != rejection["proposal"]["id"]
