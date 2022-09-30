import pytest
from google.protobuf.json_format import MessageToDict

from modules import vegacapsule
from modules.govMod import governMod
from modules.lnlMod import lnlMod
from modules.vegacapsule import vega_commands
from modules.vegacapsule import network
from modules.utils import utils
from modules.networkMod import networkMod
from modules.vegacapsule.network import MultiSigControlContract, Network
from settings import *
from modules.apiMod.apiMod import API



api = API()


@pytest.mark.network_infra
@pytest.mark.key_rotation
def test_hot_key_rotation(context):
    """
    0067-KEYS-002
    Vega hot key rotation
    """
    # This test will only work on vega capsule , else skip the test
    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    utils.reset_epoch(context,'15s')

    # First retrieve the node details of the validator for the key rotation
    node = network.Network.list_nodes(mode="validator")[1]

    # Next retrieve the master key for the node which will be the same as the node ID
    node_master_key = vega_commands.get_node_wallet_master_key(node)
    node_master_key = node_master_key["id"]

    # For the retrieved node ID identify and store the validator's current public key
    # This will be the public key that will be rotated
    api_node_details = networkMod.get_node_details()
    for n in api_node_details:
        if n["id"] == node_master_key:
            wallet_current_key = n["pubKey"]

    # For the current validator public key , retrieve and store the stake
    original_party_stake = networkMod.get_parties_stake(partyId=wallet_current_key)
    original_party_stake = original_party_stake["currentStakeAvailable"]
    assert int(original_party_stake) > 0, f"No stake available for the validator public key {wallet_current_key}"

    # For the current validator public key , retrieve and store the delegations
    epoch_seq = networkMod.getEpochData().epoch.seq
    original_party_delegation = networkMod.get_api_delegations(party=wallet_current_key, epoch_seq=epoch_seq,
                                                               node_id=node_master_key)
    original_party_delegation = original_party_delegation["delegations"][0]["amount"]
    assert int(
        original_party_delegation) > 0, f"No delegations available for the validator public key {wallet_current_key}"

    # Next generate a new public key to replace i.e. a new key to rotate with the old key
    wallet_keys = vega_commands.generate_node_wallet_key(node)
    wallet_new_key = wallet_keys["publicKey"]

    # Next isolate the key to a separate wallet - standard security practice
    isolated_wallet = vega_commands.isolate_node_wallet_key(node, wallet_new_key)
    isolated_wallet = isolated_wallet["filePath"]

    # Then import the isolated wallet into the node
    vega_commands.import_node_wallet(node, isolated_wallet)

    # Reload the imported wallet i.e. the new public key into validator memory
    vega_commands.reload_node_wallet(node, chain="vega")

    # Get the block height to set the key rotation transaction target block height
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    target_block = curr_block_height + 5

    # Retrieve and store the chain id as this will need to be passed in the key rotation transaction
    chain_id = stats.statistics.chain_id

    # All set - now generate the key rotation transaction and submit
    vega_commands.rotate_node_wallet_key(node, old_pubkey=wallet_current_key, new_pubkey=wallet_new_key,
                                         target_height=target_block, tx_height=curr_block_height, chain_id=chain_id)

    # Wait for an epoch for the key rotation transaction to be processed
    utils.pause_until_new_epoch()

    # Check events for the key rotation transaction
    networkMod.check_key_rotation_from_events(event_type="KeyRotation", node_id=node_master_key,
                                              old_pubkey=wallet_current_key,
                                              new_pubkey=wallet_new_key, block_height=target_block)

    # Check the Key rotation transactions from the data node
    networkMod.check_key_rotation_from_datanode(node_id=node_master_key, old_pubkey=wallet_current_key,
                                                new_pubkey=wallet_new_key,
                                                block_height=target_block)

    # Check the node details and ensure that the pubkey of the node has been changed to the new key
    api_node_details = networkMod.get_node_details(node=node_master_key)
    assert api_node_details["id"] == node_master_key
    assert api_node_details["pubKey"] == wallet_new_key

    # Check that the stake and delegations of the old key have been moved over to the new key
    # Checking the old key first
    # Wait for an epoch for the stake and delegations of the rotated key to be processed
    utils.pause_until_new_epoch()
    epoch_seq = networkMod.getEpochData().epoch.seq

    old_party_stake = networkMod.get_parties_stake(partyId=wallet_current_key)
    assert old_party_stake[
               "currentStakeAvailable"] == "0", f"Expected the stake to be 0 but found {old_party_stake['currentStakeAvailable']}"

    old_party_delegation = networkMod.get_api_delegations(party=wallet_current_key, epoch_seq=epoch_seq,
                                                          node_id=node_master_key)
    assert old_party_delegation[
               "delegations"] == [], f"Expected the delegation to be empty but found {old_party_delegation}"

    # Checking the stake and delegations for the new key
    new_party_stake = networkMod.get_parties_stake(partyId=wallet_new_key)
    assert new_party_stake[
               "currentStakeAvailable"] == original_party_stake, f"Expected the stake to be {original_party_stake} but found {new_party_stake['currentStakeAvailable']}"

    new_party_delegation = networkMod.get_api_delegations(party=wallet_new_key, epoch_seq=epoch_seq,
                                                          node_id=node_master_key)
    assert new_party_delegation["delegations"][0][
               "amount"] == original_party_delegation, f"Expected the delegation {original_party_delegation} but found {new_party_delegation['delegations'][0]['amount']}"


@pytest.mark.network_infra
@pytest.mark.key_rotation
def test_ethereum_key_rotation(context):
    """
        Spec Ref - https://github.com/vegaprotocol/specs/blob/master/protocol/0067-KEYS-key_management.md
        Ticket Ref - https://github.com/vegaprotocol/system-tests/issues/926

        Karel has made the changes for the key rotation in the vega repo branch - eth-key-rotation-fix
        Please make sure this branch has been merged

        To see the current list of accounts in clef use the below command
        curl -H 'Content-Type: application/json' -X POST --data '{"id": 1, "jsonrpc": "2.0", "method": "account_list"}' http://127.0.0.1:8550
        In order to create a new ethereum key in clef use the below command
        This will need to be coded in here and the hard coding removed
        curl -H 'Content-Type: application/json' -X POST --data '{"id": 1, "jsonrpc": "2.0", "method": "account_new"}' http://127.0.0.1:8550

        Ethereum key - multisig (0067-KEYS-001)
        A Vega network is running with 3 validators, v1,v2,v3 with Ethereum keys k1, k2, k3_old; each with equal tendermint and multisig weight.
        Validator v3 has ethereum multisig public key k3_old. They submit a transaction to replace by ethereum multisig public key k3_new.
        The network issues a signature bundle to update that can be submitted to the ethereum multisig contract to update the key there.
        This is submitted to ethereum; the multisig contract is updated.
        Vega nodes receive the event confirming the key has been updated.
        Party p now issues a withdrawal transaction. A withdrawal bundle is created utilizing k1,k2,k3_new.
        Party p submits the withdrawal bundle to ethereum; multisig contract accepts it and transfers the funds on the ethereum chain.

    """
    # First select the node that we want to do the ethereum key rotation for
    # Then get the ethereum keys and run the rotation




    # obtain node details
    node_to_rotate = 1
    node = Network.list_nodes(mode="validator")[node_to_rotate]
    ethereum_original_key = node.get_ethereum_address()
    node_wallet_pk = node.get_vega_pub_key()
    node_idx = node.get_index()
    logging.info(f"Rotating key on validator with ethereum_original_key={ethereum_original_key} node_idx={node_idx}")
    node_id = [v['nodeId'] for v in networkMod.return_core_validators() if v['vegaPubKey'] == node_wallet_pk][0]

    logging.info(f"Rotating key node_idx {node_idx}")
    logging.info(f"Rotating key node_id {node_id}")
    logging.info(f"Rotating key node pubkey {node_wallet_pk}")

    # obtain current clef accounts - use last entry for test as target to rotate to
    accounts = networkMod.return_clef_accounts()
    logging.info(f"Rotating key clef accounts {accounts}")
    ethereum_new_key = list(filter(lambda x: x != ethereum_original_key.lower(), accounts))[-1]
    logging.info(f"Rotating key on validator - rotating key {ethereum_original_key} ---> {ethereum_new_key}")

    logging.info(f"Rotating key resetting epoch to 10s")
    utils.reset_epoch(context, '30s')
    # fresh epoch to ensure we get the epoch_seq set correctly for the trx
    logging.info(f"Rotating key on validator - pausing for new epoch")
    utils.pause_until_new_epoch()

    # calc target block to rotate in
    blocks_to_wait = 10
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    target_block = curr_block_height + blocks_to_wait
    logging.info(f"Rotating key on validator - current block {curr_block_height} target block {target_block}")


    submitter_priv_key, submitter = networkMod.eth_generate_keypair()
    submitter = w3.toChecksumAddress(submitter)

    logging.info(f"Rotating key on validator - submitting trx - target_block {target_block}")
    epoch_seq, txHash = networkMod.submit_ethereum_key_rotation(
        ethereum_original_key=w3.toChecksumAddress(ethereum_original_key),
        ethereum_new_key=w3.toChecksumAddress(ethereum_new_key),
        target_block=target_block,
        node_idx=node_idx,
        submitter=submitter)
    logging.info(f"Rotating key on validator - submitted trx - target_block={target_block} now waiting....")
    utils.pause_for_n_blocks(target_block=target_block)

    # confirm rotation
    networkMod.confirm_ethereum_key_rotation(node_idx,
                                             node_wallet_pk,
                                             w3.toChecksumAddress(ethereum_original_key),
                                             w3.toChecksumAddress(ethereum_new_key),
                                             target_block,
                                             txHash)

    
    # Note: We have to remove the old ethereum signature first before adding the new one
    # In this setup we have only two validator nodes in the network with a threshold on the multisig contract as 2/3. Consider the following:
    # - The test starts off with two keys on the contract: { validator-0, validator-1-old }
    # - We generate signatures to add/remove the keys and so we get two signatures from each node
    # - We use the signatures to add the new eth key so we have on the contract: { validator-0, validator-1-old, validator-1-new }
    # - When we come to remove validator-1-old we still only have 2 signatures, but 3 signers on the contract
    # - The result is failure to remove because we do not *exceed* the threshold of 2/3
    # 
    # In a real network this won't be a problem because there will be many more "other" nodes with signatures to reach the threshold
    # its just a pain in our 2 node network. Removing the old signature works is enough to get around this because the signers on our
    # contract go like this { validator-0, validator-1-old } -> { validator-0 } -> {validator-0, validator-1-new }
    # and we're always over the threshold.

    remove_signature_response = networkMod.get_erc20_multisig_signer_removed_bundles(node_id, submitter, str(epoch_seq))
    remove_signatures = remove_signature_response['bundles']['edges'][0]['node']['signatures']
    remove_signatures_nonce = remove_signature_response['bundles']['edges'][0]['node']['nonce']
    
    logging.info(
        f"Rotating key on validator - remove signature bundle {remove_signatures} nonce {remove_signatures_nonce}")
    logging.info(
        f"Rotating key on validator - multisig signer will be submitter {submitter} privkey {submitter_priv_key}")
    contract = MultiSigControlContract(submitter_priv_key, submitter)
    contract.remove_signer(ethereum_original_key, remove_signatures_nonce, remove_signatures)

    networkMod.confirm_eth_key_rotation_removal(node_id,
                                                submitter,
                                                w3.toChecksumAddress(ethereum_original_key),
                                                remove_signatures_nonce,
                                                epoch_seq)



    add_signature_response = networkMod.get_erc20_multisig_signer_added_bundles(node_id, str(epoch_seq))
    add_signatures = add_signature_response['bundles']['edges'][0]['node']['signatures']
    add_signatures_nonce = add_signature_response['bundles']['edges'][0]['node']['nonce']
    logging.info(f"Rotating key on validator - add signature bundle {add_signatures} nonce {add_signatures_nonce}")
    logging.info(
        f"Rotating key on validator - multisig signer will be submitter {submitter} privkey {submitter_priv_key}")
    contract = MultiSigControlContract(submitter_priv_key, submitter)
    contract.add_signer(ethereum_new_key, add_signatures_nonce, add_signatures)

    networkMod.confirm_eth_key_rotation_addition(node_id,
                                                w3.toChecksumAddress(ethereum_new_key),
                                                submitter,
                                                add_signatures_nonce,
                                                epoch_seq)


    # check datanode APIs to evidence of key rotation
    datanode_node = networkMod.get_node_details(node=node_id) # return single node
    assert datanode_node['ethereumAddress'] == ethereum_new_key, f"Datanode not updated with new ethereum key {ethereum_new_key} still has {datanode_node['ethereumAddress']}"


    # skip VC checks - nto yet implemented
    # check vegacapsule
    # node = Network.list_nodes(mode="validator")[node_to_rotate]
    # ethereum_new_key_vc = node.get_ethereum_address()
    # assert ethereum_new_key_vc == ethereum_new_key, f"vegacapsule cmd list_nodes not updates with new ethereum key {ethereum_new_key} still has {ethereum_new_key_vc}"


    logging.info("Key rotation - completed checks on nodes")

    # restart network to ensure keys are available after restart
    logging.info("Key rotation - now restarting network")

    genesis = network.Network.current_network_genesis_as_json()
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()

    validators = genesis["app_state"]["validators"]
    found = False
    for vals in validators:
        if validators[vals]['ethereum_address'] == w3.toChecksumAddress(ethereum_original_key):
            genesis["app_state"]["validators"][vals]['ethereum_address'] = w3.toChecksumAddress(ethereum_new_key)
            found = True
            break
    assert found, f"Unable to update genesis ethereum key = cant find original {ethereum_original_key}"
    genesis_file = lnlMod.store_genesis(genesis)
    network.Network.start_network_from_checkpoint(checkpoint_file, genesis_file=genesis_file)

    # (withdrawal / list asset)
    # TODO: Create some assets , markets etc and ensure the network is progressing and producing blocks

    # Create a deposit and withdrawal and make sure they work
    logging.info("Key rotation - running ethereum transactions and erc20 round trip to confirm multisig allows it")
    bridge = network.ERC20Bridge()
    token = network.Token('VEGA')

    trader, pubkey = utils.setup_quick_user(context)
    trader_eth = networkMod.get_eth_accounts()[8]
    amount_to_mint = 10
    deposit_logs = bridge.erc20_deposits(context,
                                         token,
                                         trader,
                                         trader_eth,
                                         amount_to_mint,
                                         True,
                                         True)
    assert isinstance(deposit_logs['txn_hash'], str)
    assert deposit_logs['eth_token_balance'] == 0

    """
    ERC20 Withdrawal from Vega networkMod to Ethereum
    """
    # withdrawing to a different eth account than the original deposit
    trader_eth = networkMod.get_eth_accounts()[9]
    withdrawal_logs = bridge.erc20_withdrawals(context,
                                               token,
                                               trader,
                                               trader_eth,
                                               amount_to_mint)
    assert isinstance(withdrawal_logs['txn_hash'], str)
    assert withdrawal_logs['amount'] == token.erc20_token_formatter(amount_to_mint)
    logging.info("Key rotation - ERC20 Deposit and Withdrawal via ERC20 bridge successful")

    logging.info(f"Key rotation - try a market proposal")
    governMod.market(context, create_new=True)

    logging.info("Key rotation - completed checks with multisig signers")
