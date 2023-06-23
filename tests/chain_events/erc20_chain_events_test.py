import time
import pytest
import base64
import random

from modules.networkMod import networkMod
from modules.utils import utils
from modules.vegacapsule import network
from settings import *
from modules.apiMod.apiMod import get_api
from modules.acctsMod import accountsMod
from modules.walletMod import walletsMod as Wallet
from modules.utils import utils, tendermint

from google.protobuf.json_format import MessageToDict
import vega.commands.v1.transaction_pb2 as transaction_proto

api = get_api()


@pytest.mark.wwestgarth
@pytest.mark.full
def test_erc20_duplication_rejected(context):
    """
    Test that a validator cannot forge near-but-not-quite real ERC20 events and print free money.
    https://github.com/vegaprotocol/vega/security/advisories/GHSA-8rc9-vxjh-qjf2
    """
    # SETUP

    # get a trader ready to deposit
    bridge = network.ERC20Bridge()
    token = network.Token("VEGA")
    trader, trader_pubkey = utils.setup_quick_user(context)
    trader_eth = networkMod.get_eth_accounts()[8]
    erc20_asset_id = bridge.get_vega_asset_id(token.address).strip("0x")

    # get a validator nodes pubkey
    node = networkMod.get_node_details()[0]
    validator_pubkey = node["pubKey"]
    wallet_name = utils.inverse_trader_lookup(context, validator_pubkey)

    # get block height now
    st_block = networkMod.get_api_statistics().statistics.block_height

    # make a staking event
    networkMod.self_delegate(context, node["id"], 1, already_scaled=False)

    # make a deposit happen
    deposit_logs, _ = bridge.erc20_deposits(context, token, trader, trader_eth, 100, True, True)
    assert isinstance(deposit_logs["txn_hash"], str), f"ERC20 Deposit to Vega failed - no hash {deposit_logs=}"

    nd_block = networkMod.get_api_statistics().statistics.block_height

    logging.info(f"looking for stake chain event for {validator_pubkey} between {st_block} and {nd_block}")
    stake_txns = find_stake_deposit_event(validator_pubkey, int(st_block), int(nd_block), event_type="STAKE_DEPOSIT")
    assert len(stake_txns) != 0
    logging.info(f"found staking chain event: {stake_txns[0]}")

    logging.info(f"looking for deposit chain event for {trader_pubkey} between {st_block} and {nd_block}")
    deposit_txns = find_stake_deposit_event(trader_pubkey, int(st_block), int(nd_block), event_type="DEPOSIT")
    assert len(deposit_txns) != 0

    # record current balances
    res = networkMod.get_parties_stake(validator_pubkey)
    pre_stake_available = res["currentStakeAvailable"]
    logging.info(f"available stake before resubmission: {pre_stake_available}")

    pre_general_balance = int((accountsMod.GetPartyAccountBal(context, trader, "General", erc20_asset_id)))
    logging.info(f"general account balance before resubmission: {pre_general_balance}")

    # resubmit the ERC20 event changing just the tx_id
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200

    logging.info("changing tx id of the stake chain event and resubmitting...")
    stake_txns[0].chain_event.tx_id = hex(random.getrandbits(256))
    resp = make_tx_from_input_data(wcli, validator_pubkey, stake_txns[0])
    assert resp.code == 0, f"expected code 0 got {resp.code}"

    # fiddle with the tx hash of the deposit chain event and resubmit
    logging.info("changing tx id of the deposit chain event and resubmitting...")
    deposit_txns[0].chain_event.tx_id = hex(random.getrandbits(256))
    resp = make_tx_from_input_data(wcli, validator_pubkey, deposit_txns[0])
    assert resp.code == 0, f"expected code 0 got {resp.code}"

    # check for 5secs that balances do not increase
    now = time.time()
    while time.time() < now + 5:
        res = networkMod.get_parties_stake(validator_pubkey)
        post_stake_available = res["currentStakeAvailable"]
        logging.info(f"available stake after resubmission: {post_stake_available}")

        post_general_balance = int((accountsMod.GetPartyAccountBal(context, trader, "General", erc20_asset_id)))
        logging.info(f"general account balance after resubmission: {post_general_balance}")
        assert pre_stake_available == post_stake_available
        assert pre_general_balance == post_general_balance
        time.sleep(0.5)


def get_chain_events(txs, party_id, event_type=None):
    """
    Return a list of proto input_data from the given list of base64 encoded transactions
    from tendermint, matching where possibile with party_id.
    """
    assert event_type is not None

    chain_evts = []
    for tx in txs:
        # decode from base64 into bytes
        bb = base64.b64decode(tx)

        # unmarhshal the bytes into the transactions
        proto_txn = transaction_proto.Transaction()
        proto_txn.ParseFromString(bb)

        # unmarshal the input_data inside the transaction
        proto_input = transaction_proto.InputData()
        proto_input.ParseFromString(proto_txn.input_data)

        # transform into a dictionary
        msg = MessageToDict(proto_input)
        if msg.get("chainEvent") is None:
            continue

        if event_type == "DEPOSIT":
            if msg["chainEvent"].get("erc20") is None:
                continue
            if msg["chainEvent"]["erc20"].get("deposit") is None:
                continue

            # grab the party from the erc20-deposit event
            found_party = msg["chainEvent"]["erc20"]["deposit"]["targetPartyId"]
        elif event_type == "STAKE_DEPOSIT":
            if msg["chainEvent"].get("stakingEvent") is None:
                continue
            if msg["chainEvent"]["stakingEvent"].get("stakeDeposited") is None:
                continue
            # grab the party from the stake deposit event
            found_party = msg["chainEvent"]["stakingEvent"]["stakeDeposited"]["vegaPublicKey"]

        if found_party != party_id:
            continue

        logging.info(f"found chain event match: {proto_input}")
        chain_evts.append(proto_input)

    return chain_evts


def find_stake_deposit_event(party_id, st_block, nd_block, event_type=None):
    """
    Search in tendermint between blocks st_block and nd_block for any chain-events of the given type
    and that involve the given party.
    """

    logging.info(
        f"scraping chain events of type {event_type} event for {party_id}, search interval {st_block},  {nd_block}"
    )
    evts = []
    while True:
        # get the block details from tendermint for this block
        res = tendermint.block_details(st_block)

        # read out all the transactions
        txns = res["block"]["data"]["txs"]

        # extract the chain events of the given type, and to the given party
        evts.extend(get_chain_events(txns, party_id, event_type))

        # move to the next block
        st_block += 1
        if nd_block == st_block:
            break

    return evts


def make_tx_from_input_data(wcli, pub_key, input_data):
    """
    Given the input_data for a transaction fill in the proof-of-work and all the other gubbins
    and return a transaction ready to be submitted.
    """

    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    input_data.nonce = int(networkMod.make_nonce()) + 1  # this is different from the pow nonce and must not be zero
    input_data.block_height = block_height

    tx_id = utils.get_new_transaction_identifier()
    logging.info(f"Transaction ID is {tx_id}")
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    nonce, _ = Wallet.proof_of_work(
        blockHash=block_hash,
        txID=tx_id,
        difficulty=pow_difficulty,
        hashFunction="sha3_24_rounds",
    )

    # Create the input data
    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    r = wcli.signtx(base64_input_data, pub_key)
    hex_signature = json.loads(r.text)["hexSignature"]

    resp = Wallet.submit_transaction(
        input_data=input_data,
        signature=hex_signature,
        pub_key=pub_key,
        tx_id=tx_id,
        nonce=nonce,
    )
    return resp
