import pytest
import secrets

from modules.govMod import governMod
from modules.lnlMod import lnlMod
from modules.vegacapsule import vega_commands
from modules.vegacapsule import network
from modules.utils import utils
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.vegacapsule.network import MultiSigControlContract, Network
from settings import *
from modules.apiMod.apiMod import get_api
from modules.walletMod import walletsMod

from tests.rewards.test_rewards import fund_global_reward_account, check_reward_payouts_from_events

api = get_api()


@pytest.mark.network_infra
@pytest.mark.key_rotation
def test_vega_hot_key_rotation(context, require_five_nodes, new_node_generator):
    """
    0067-KEYS-002
    Vega hot key rotation

    0063-VALK-002
    A transaction can be submitted to the network to initiate a Vega key rotation
    
    0063-VALK-003
    A transaction submitted by an old hot-key after target_block is not associated by the network as being from a Validator

    0063-VALK-004
    Once `target_block` has been reached the network reports the new key as the validators hot-key

    """

    # rotate with a fresh node
    node_generator = new_node_generator
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="6")

    # add a new node and self delegate
    new_node = node_generator()
    new_node['id'] = utils.announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    networkMod.self_delegate(context, new_node['id'], 1, already_scaled=False)
    utils.wait_for_node_types(6, 0, 0)
    node = new_node['network_node']
    node_id = node.get_node_id()

    key_rotation = walletsMod.VegaKeyRotator(node)
    key_rotation.rotate_to_new_key()
    key_rotation.confirm_rotation_events()


    logging.info("checking stakedByOperator is now 0 given the node's key has changed")
    node_detail = networkMod.get_node_details(node=node_id)
    assert node_detail['stakedByOperator'] == "0", f"expected stake-by-operator to be 0, got {node_detail['stakedByOperator']}"

    # resolve delegations by undelgating/unstaking from the old key and delegating and staking to the new key
    key_rotation.resolve_delegations()


    before_staked_operator = key_rotation.previous_node_details["stakedByOperator"]
    logging.info(f"checking stakedByOperator is now {before_staked_operator} given the transfer of delegations")
    node_detail = networkMod.get_node_details(node=node_id)
    assert node_detail['stakedByOperator'] == before_staked_operator, f"expected stake-by-operator to be {before_staked_operator}, got {node_detail['stakedByOperator']}"

    # send in a ethereum key rotation command signed with the old vega-pub key and check it fails because its no
    # longer associated as the validators key
    logging.info(f"(0063-VALK-003) submitting ethereum key rotation transaction from old-pub key {key_rotation.rotate_from}")

    # generate a random ethereum key we will rotate to
    _, new_eth_key = networkMod.eth_generate_keypair()
    networkMod.submit_ethereum_key_rotation(
        ethereum_original_key=node_detail['ethereumAddress'],
        ethereum_new_key=new_eth_key,
        target_block=key_rotation.target_block + 10000,
        pubkey=key_rotation.rotate_from,
        submitter=new_eth_key,
        signature=secrets.token_hex(41), 
        expected_error="node signature not sent by validator") # we expect this error from the wallet



@pytest.mark.network_infra
@pytest.mark.ethereum_key_rotation
def test_ethereum_key_rotation_nodewallet_to_clef(context):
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
    node_id = node.get_node_id()
    node_idx = node.get_index()
    logging.info(f"Rotating key on validator with ethereum_original_key={ethereum_original_key} node_idx={node_idx}")
    node_wallet_pk = [v['pubKey'] for v in networkMod.get_node_details() if v['id'] == node_id][0]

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


    submitter_priv_key, submitter = networkMod.eth_generate_keypair()
    submitter = get_w3().toChecksumAddress(submitter)

    vega_commands.import_ethereum_node_wallet(node_details=node, ethereum_key=ethereum_new_key)
    target_block, _ = send_ethereuem_rotation_command(node, ethereum_original_key, submitter)
    logging.info(f"Rotating key on validator - submitting trx - target_block {target_block}")
    vega_commands.rotate_eth_key(node, ethereum_original_key, target_block, submitter)
    epoch_seq = networkMod.getEpochData().epoch.seq

    logging.info(f"Rotating key on validator - submitted trx - target_block={target_block} now waiting....")
    utils.pause_for_n_blocks(target_block=target_block)

    # confirm rotation
    networkMod.confirm_ethereum_key_rotation(node_idx,
                                             node_wallet_pk,
                                             get_w3().toChecksumAddress(ethereum_original_key),
                                             get_w3().toChecksumAddress(ethereum_new_key),
                                             target_block)

    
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
    assert remove_signature_response is not None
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
                                                get_w3().toChecksumAddress(ethereum_original_key),
                                                remove_signatures_nonce,
                                                epoch_seq)



    add_signature_response = networkMod.get_erc20_multisig_signer_added_bundles(node_id, submitter, str(epoch_seq))
    assert add_signature_response is not None
    add_signatures = add_signature_response['bundles']['edges'][0]['node']['signatures']
    add_signatures_nonce = add_signature_response['bundles']['edges'][0]['node']['nonce']
    logging.info(f"Rotating key on validator - add signature bundle {add_signatures} nonce {add_signatures_nonce}")
    logging.info(
        f"Rotating key on validator - multisig signer will be submitter {submitter} privkey {submitter_priv_key}")
    contract = MultiSigControlContract(submitter_priv_key, submitter)
    contract.add_signer(ethereum_new_key, add_signatures_nonce, add_signatures)

    networkMod.confirm_eth_key_rotation_addition(node_id,
                                                get_w3().toChecksumAddress(ethereum_new_key),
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


    lnlMod.sync_with_genesis(node_id)
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()
    network.Network.start_network_from_checkpoint(checkpoint_file)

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



@pytest.mark.network_infra
@pytest.mark.ethereum_key_rotation
def test_rotation_require_contract_resolution(context, require_five_nodes, new_node_generator):
    """
    0067-KEYS-004
    Subsequent rotations cannot be submitted until the previous rotation is resolved on the contract
    """


    node_generator = new_node_generator
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="6")

    # add a new node and self delegate
    new_node = node_generator()
    new_node['id'] = utils.announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    networkMod.self_delegate(context, new_node['id'], 1, already_scaled=False)
    utils.wait_for_node_types(6, 0, 0)
    network_node = new_node['network_node']

    # add it to the multisig
    nonce = networkMod.add_node_to_multisig_contract(new_node['network_node'])
    utils.wait_for_signer_event(network_node.get_ethereum_address(), "TYPE_ADDED", nonce)


    key_rotator = walletsMod.EthereumKeyRotator(network_node)
    key_rotator.rotate_to_new_key()
    key_rotator.confirm_rotation_events()

    # try to rotate again, we expect this to fail
    another_rotator = walletsMod.EthereumKeyRotator(network_node)
    another_rotator.rotate_to_new_key(expected_error="Ethereum Key Rotate Submission - ethereum keys from a previous rotation have not been resolved on the multisig control contract")

    # now resolve the contract from the first rotation
    key_rotator.resolve_signatures()
    left_on_contract = key_rotator.rotate_to

    try:
        # and now we should be able to rotate a second time
        key_rotator.rotate_to_new_key()
        key_rotator.confirm_rotation_events()
    finally:
        # incase something goes terribly wrong we always need to remove the key we added on the first rotation
        networkMod.remove_node_from_multisig_contract(new_node['network_node'], left_on_contract)



@pytest.mark.network_infra
@pytest.mark.ethereum_key_rotation
def test_eth_rotation_invalid_signature(context):
    """
    0067-KEYS-005
    A key rotation submission with an invalid ethereum signature causes the rotation to be rejected
    """

    # generate a random ethereum key we will rotate to
    _, new_eth_key = networkMod.eth_generate_keypair()

    # pick a node
    node_detail = networkMod.get_node_details()[0]
    original_key = node_detail["ethereumAddress"]
    vega_pubkey = node_detail["pubKey"]
    logging.info(f"rotating ethereum key for node pubkey vega-pk: {vega_pubkey}, eth-address: {original_key}")
    

    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    signature = secrets.token_hex(41)

    # submit the invalid transaction
    logging.info(f"rotating from {original_key} to {new_eth_key} with invalid signature {signature}")
    _, txHash = networkMod.submit_ethereum_key_rotation(
        ethereum_original_key=original_key,
        ethereum_new_key=new_eth_key,
        target_block=curr_block_height + 20,
        pubkey=vega_pubkey,
        submitter=new_eth_key,
        signature=signature)
    
    # check for the error
    utils.find_tx_error_event_by_hash(txHash=txHash)


@pytest.mark.network_infra
@pytest.mark.ethereum_key_rotation
def test_no_signatures_for_non_tendermint(context, require_five_nodes, new_node_generator):
    """
    0067-KEYS-003 
    Non-tendermint validators who rotate their keys do not generate signature bundles
    """
    node_generator = new_node_generator

    # add a new node and self delegate
    new_node = node_generator()
    new_node['id'] = utils.announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    networkMod.self_delegate(context, new_node['id'], 1, already_scaled=False)

    # start with pending
    governMod.param_change(context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0")
    _, _, non_tendermints = utils.wait_for_node_types(5, 0, 1)

    logging.info("attempting key rotation as a pending validator")
    key_rotator = walletsMod.EthereumKeyRotator(new_node['network_node'])
    key_rotator.rotate_to_new_key()
    key_rotator.confirm_rotation_events()
    key_rotator.resolve_signatures(expect_signatures=False)


    # now try again as ersatz
    governMod.param_change(context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.8")
    _, non_tendermints, _ = utils.wait_for_node_types(5, 1, 0) 
    assert non_tendermints[0]['id'] == new_node['id']
    
    logging.info("attempting key rotation as a ersatz validator")
    key_rotator.rotate_to_new_key()
    key_rotator.confirm_rotation_events()
    key_rotator.resolve_signatures(expect_signatures=False)



@pytest.mark.network_infra
@pytest.mark.ethereum_key_rotation
def test_reward_and_delegations_after_rotation(context):
    """
    0067-KEYS-006
    After both a Vega and Ethereum key rotation, rewards are still produced

    0067-KEYS-007
    After both a Vega and Ethereum key rotation the node still has the ability to self stake/delegate and 
    delegate to other validator nodes

    0067-KEYS-009
    After both a Vega and Ethereum key rotation ensure there is no impact on node validator scores; meaning 
    that if - the validator has been proposing blocks as expected and thus has a score close to 1 then after 
    key rotation there is no sudden change in score. 
    """
    utils.reset_epoch(context, epoch_len="30s")

    # stake rewards trader ready for them to fund the general rewards account
    networkMod.stakeholders(context, force_new=True, stakeholder_type=('rewards_trader', 2, 2000000000000000000000))
    network.ERC20Bridge().erc20_deposits(context, network.Token(), context["rewards_trader"][0][0],
                                         networkMod.get_eth_accounts()[8], 1000, True, True)

    high_perf_threshold = 0.8 # we expect the validator to keep a pef-score above this throughout the duration of the key rotations
    network_node = Network.list_nodes(mode="validator", wallet_type="nodewallet")[0]
    node_id = network_node.get_node_id()

    node_detail = networkMod.get_node_details(node_id)
    logging.info(f"scores for {node_id} before key rotation: {node_detail['rankingScore']}")
    assert float(node_detail['rankingScore']['performanceScore']) > high_perf_threshold, f"nodes starting performance score is not high enough to perform the test"


    logging.info("starting test -- rotating both ethereum and vega keys")
    start_seq = networkMod.get_api_epoch_data()['seq']
    vega_rotator = walletsMod.VegaKeyRotator(network_node)
    vega_rotator.rotate_to_new_key()
    vega_rotator.confirm_rotation_events()
    

    # rotate ethereum key
    ethereum_rotator = walletsMod.EthereumKeyRotator(network_node)
    ethereum_rotator.rotate_to_new_key()
    ethereum_rotator.confirm_rotation_events()

    # now the fun can begin
    end_seq = networkMod.get_api_epoch_data()['seq']
    utils.pause_until_new_epoch()

    # we resolve delegations after we've taken note of end_seq since if during the undelegating from
    # the old key and delegating to the new key, an epoch end *after* undelegating but before delegatin
    # then the node will get a 0.05 perf score (by design)
    vega_rotator.resolve_delegations()
    ethereum_rotator.resolve_signatures()

    # check that for all epochs during the rotation process that the nodes perf score did not drastically decrease
    logging.info(f"0067-KEYS-009 checking ranking performance for epochs {start_seq} to {end_seq}")
    for seq in range(int(start_seq), int(end_seq)):
        epoch_data = networkMod.get_api_epoch_data(id=int(seq))
        for v in epoch_data['validators']:
            if v['id'] == node_id:
                logging.info(f"rankingScore for epoch {seq} is {v['rankingScore']}")
                assert float(v['rankingScore']['performanceScore']) > high_perf_threshold, f"nodes performance score dropped during rotation"



    logging.info("0067-KEYS-006 check rewards are still produced")
    fund_global_reward_account(context=context, token_amount=1)
    epoch_seq = networkMod.get_api_epoch_data()['seq']
    utils.pause_until_new_epoch()
    for n in networkMod.get_node_details():
        check_reward_payouts_from_events(event_type="Rewards", party_id=n["pubKey"],
                                         epoch_seq=epoch_seq, reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                                         asset_id=networkMod.return_VEGA_asset_details()[1])



    logging.info("0067-KEYS-007: post rotation, trying to self delegate/undelegate and delegate to another node")
    other_node = None
    for n in networkMod.get_node_details():
        if n['id'] != node_id:
            other_node = n
    assert other_node is not None, f"could not find another node to delegate to?"

    logging.info("self delegating after key-rotation")
    scaled_to_delegate = network.Token().erc20_token_formatter(10)
    networkMod.self_delegate(context, node_id, scaled_to_delegate, already_scaled=True)
    node_detail = networkMod.get_node_details(node_id)

    logging.info("self undelegating after key-rotation")
    ruser = utils.inverse_trader_lookup(context, node_detail['pubKey'])
    networkMod.undelegate_Submission(context, node_id, ruser, str(scaled_to_delegate))

    logging.info(f"delegating to another node with node_id {other_node['id']}")
    networkMod.Delegate_Submission(context, other_node['id'], ruser, str(scaled_to_delegate))




@pytest.mark.network_infra
@pytest.mark.ethereum_key_rotation
def test_both_rotate_low_performance(context, require_five_nodes, new_node_generator):
    """
    0067-KEYS-010
    If the validator has not been proposing blocks as expected and their score is close to 0 then after the 
    rotation there is no sudden jump in score towards 1.
    """

    node_generator = new_node_generator
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="6")

    # add a new node and self delegate
    new_node = node_generator()
    new_node['id'] = utils.announce_node_to_pending(new_node["network_node"], new_node['pubKey'], new_node['index'])
    networkMod.self_delegate(context, new_node['id'], 1, already_scaled=False)
    utils.wait_for_node_types(6, 0, 0)
    network_node = new_node['network_node']
    node_id = network_node.get_node_id()

    # we need to pick the rotation block to be in enough in the future so that we can shut down
    # the node and force a low performance score
    block_offset = 30

    # rotate vega and ethereum keys, but do not wait until the target block, we want to stop the node first
    ethereum_rotator = walletsMod.EthereumKeyRotator(network_node)
    vega_rotator = walletsMod.VegaKeyRotator(network_node)

    ethereum_rotator.rotate_to_new_key(block_offset=block_offset, wait_until_target=False)
    vega_rotator.rotate_to_new_key(block_offset=block_offset, wait_until_target=False)


    # after stopping the node we wait until a new epoch so our `start_seq` is for an epoch
    # the node has fully been down for, we then wait for the key-rotation target block
    network_node.stop()
    utils.pause_until_new_epoch()
    start_seq = networkMod.get_api_epoch_data()['seq']

    logging.info("waiting for the rotation target block...")
    utils.pause_for_n_blocks(target_block=max(vega_rotator.target_block, ethereum_rotator.target_block))

    logging.info("checking that the rotations happened...")
    ethereum_rotator.confirm_rotation_events()
    vega_rotator.confirm_rotation_events()
    vega_rotator.resolve_delegations()
    
    # check that for all epochs during the rotation process the node has the lowest performance score of 0.05
    end_seq = networkMod.get_api_epoch_data()['seq']
    logging.info(f"0067-KEYS-010 checking ranking performance for epochs {start_seq} to {end_seq}")
    for seq in range(int(start_seq), int(end_seq)):
        epoch_data = networkMod.get_api_epoch_data(id=int(seq))
        for v in epoch_data['validators']:
            if v['id'] == node_id:
                logging.info(f"rankingScore for epoch {seq} is {v['rankingScore']}")
                assert v['rankingScore']['performanceScore'] == "0.05", f"nodes performance score increased during rotation"



@pytest.mark.smoke
@pytest.mark.key_rotation
def test_vega_key_rotation_not_master_key():
    """
    0063-VALK-005
    A key rotation submission which is not signed by the master key is rejected
    """

    # pick a node
    node_details = networkMod.get_node_details()[0]

    stats = networkMod.get_api_statistics()
    new_pub_key = node_details['pubKey']
    networkMod.submit_vega_key_rotation(
        node_details['pubKey'],
        new_pub_key,
        int(stats.statistics.block_height) + 20,
        2,
        expected_error="node signature not signed with validator master key"
    )



def send_ethereuem_rotation_command(network_node, original_key, submitter):
    # calc target block to rotate in
    blocks_to_wait = 20
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    target_block = curr_block_height + blocks_to_wait
    logging.info(f"Rotating key on validator - current block {curr_block_height} target block {target_block}")

    rotate_output = vega_commands.rotate_eth_key(network_node, original_key, target_block, get_w3().toChecksumAddress(submitter))
    logging.info(f"output: {rotate_output}")
    return target_block, rotate_output["rotateTo"]



    

