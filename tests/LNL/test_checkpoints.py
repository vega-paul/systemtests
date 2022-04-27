

from modules.marketTrad.marketsTrading import *
from modules.apiMod.apiMod import *
from modules.apiMod import apiMod
from modules.genMod import genesis
from modules.lnlMod.lnlMod import json_compare
import logging


current_dir = pathlib.Path(__file__).parent
mainnet_genesis_path = pathlib.Path(f"{current_dir}/mainnet/genesis.json")
mainnet_checkpoint_path = pathlib.Path(f"{current_dir}/checkpoint-resume.json")
new_checkpoint_path = pathlib.Path(f"{current_dir}/after_checkpoint_load.json")
mnnt_genesis = genesis.Genesis(genesis_path=mainnet_genesis_path)

# Running these tests:
# Make sure there is a mainnet private network available
# Set the following environment variables:
#  SYSTEM_TESTS_ENV, SYSTEM_TESTS_PORTBASE, NON_VALIDATOR_NODE_COUNT, VALIDATOR_NODE_COUNT 
# (Otherwise tests will fail to connect to data-node.)
# Ensure checkpoint-resume.json is available alongside this script.
# Ensure after_checkpoint_load.json is available alongside this script.
# (Test will wait up to 6 minutes for the first to appear, to allow time for CI to copy the new checkpoint to the correct place.)
# Run the test:
# pytest test_checkpoints.py

def test_checkpoint_loaded():
    logging.info("Running mainnet checkpoint test.")
    with open(mainnet_checkpoint_path, 'r') as checkpoint_file:
        checkpoint_json = json.load(checkpoint_file)
    logging.info(f"Checkpoint file contains the following sections: {checkpoint_json.keys()}")

    balances = checkpoint_json["collateral"]["balances"]
    assets = checkpoint_json["assets"]["assets"]
    network_params = checkpoint_json["network_parameters"]["params"]
    delegates = checkpoint_json["delegate"]
    epoch = checkpoint_json["epoch"]

    check_balances(balances)
    check_assets(assets)
    check_active_delegates(delegates)
    check_epoch(epoch)
    # auto/pending delegates can only be checked by inspecting the new checkpoint, plus we can do some other checks.
    check_new_checkpoint(balances, delegates)
    # Check network params last, since it's quite common to fail if there are new, *unexpected* parameters...
    # Later, might choose to change behaviour, but for now it seems useful to force us to consider these...
    # Can always remove the failures by adding into the checkpoint file, or adding to genesis and coding
    # the tests to ignore the genesis
    check_network_params(network_params)

def check_balances(balances):
    logging.info("Checking balances.")
    for party in balances:
        party_id = party['party']
        balance = party['balance']
        asset = party['asset']
        logging.info(f"Expect party {party_id} has balance {balance}")
        account = apiMod.get_api_accounts(party_id)
        logging.info(account)
        assert len(account["accounts"]) == 1, "Found party with multiple accounts. This might be fine, but this script is not coded to cope!"
        account = account["accounts"][0]
        assert account["owner"] == party_id
        assert account["balance"] == balance
        assert account["asset"] == asset

def check_assets(assets):
    logging.info("Checking assets.")
    live_assets = apiMod.get_api_assets()["assets"]
    logging.info(f"Assets found on network: {live_assets}")
    assert len(live_assets) == len(assets)
    # Have a slightly different format
    for i in range(0, len(assets)):
        assets[i]["details"] = assets[i].pop("assetDetails")
    # Returns whether they mismatch
    assert not json_compare(live_assets, assets)

def check_network_params(network_params):
    logging.info("Checking network params.")
    live_params = apiMod.GetNetworkParams()["networkParameters"]
    logging.info(f"Network Params in checkpoint: {len(network_params)}")
    logging.info(f"Network Params found on network: {len(live_params)}")
    # Different network params might be OK, since genesis overrides. For now, just print differences.
    lost_params = []
    differing_params = []
    # Dictionaries are useful... but the list of params is a list of key/value pairs. Convert the live params into a
    # dictionary to make looking up easier for our comparison
    live_params_d = {}
    for param in live_params:
        live_params_d[param["key"]] = param["value"]
    assert len(live_params_d.keys()) == len(live_params), "Some network parameters appear to be set twice on the network."

    # We also need to know which checkpoint parameters will have been overriden by genesis:
    overrides = mnnt_genesis.override_params

    # With that done, we can compare, and keep a list of the different params
    for param in network_params:
        key = param["key"]
        value = param["value"]
        # First, update expectations based on gensis overrides.
        if key in overrides:
            value = overrides[key]
            logging.info(f"Param {key} in genesis overrides. Expecting {value}")
        # Now check.
        if key not in live_params_d:
            logging.info("Didn't find {param} : {key} in live network params")
            lost_params.append(param)
            continue
        if value != live_params_d[key]:
            logging.info(f"{key} did not match. Storing.")
            differing_params.append((key, value, live_params_d[key]))
        else:
            # We found it, and it's the same. Pop it so that we can see if anything was left in the end...
            logging.info(f"{key} Matched")
            live_params_d.pop(key)
    # For any remaining new params, check if they were set in the genesis.
    unexplained_params = {}
    for key, value in live_params_d.items():
        genesis_value = None
        try:
            genesis_value = mnnt_genesis[key]
            if genesis_value == value:
                logging.info(f"{key} is  new, and found in genesis: {value}")
                continue
        except KeyError:
            pass
        logging.info(f"{key} is new, but not taken from genesis. Currently set to: {value}. Genesis value: {genesis_value}")
        unexplained_params[key] = value
    logging.info("Didn't find the following network parameters from the checkpoint active in the network:\n%s" % "\n".join(lost_params))
    logging.info("The following network parameters were different between checkpoint and live network: (key, checkpoint_val, live_val)\n%s" % "\n".join([str(i) for i in differing_params]))
    logging.info("The following network parameters are set despite not featuring in the checkpoint or genesis:\n%s" % "\n".join([str(i) for i in unexplained_params.items()]))
    assert not any([lost_params, differing_params, unexplained_params]), "Found network param mismatches. Please check above!"


def check_active_delegates(delegates):
    epoch_num=delegates['active'][0]['epochSeq']
    active_delegates = delegates['active']
    logging.info("Checking delegates.")
    # Request only the data for this epoch.
    current_epoch = apiMod.getEpochData().epoch.seq
    live_delegates = apiMod.get_api_delegations(epoch_seq=epoch_num)["delegations"]
    
    # Log how many we found. Assert that was correct later, since the logging about what we did find might be helpful.
    logging.info(f"Delegates found on network: {len(live_delegates)}")
    logging.info(f"Expected to find: {len(active_delegates)}")

    broken = []
    # For each delegate in the checkpoint file, make a request to the API and check we find it.
    for delegation in active_delegates:
        logging.info(f"Checking {delegation}")
        # For each delegation, make a direct request to check it matches exactly.
        found = apiMod.get_api_delegations(party=delegation["party"], node_id=delegation['node'], epoch_seq=epoch_num)["delegations"]
        assert len(found) == 1, "Should only find one delegation per node, per epoch"
        found = found[0]
        try:
            assert delegation['node'] == found['nodeId']
            assert delegation['amount'] == found['amount']
            assert delegation['epochSeq'] == found['epochSeq']
            assert len(delegation.keys()) == len(found.keys())
        except AssertionError:
            broken.append((delegation, found))

        if broken:
            for delegation, found in broken:
                logging.info(f"Failed comparing: {delegation} with {found}")
            assert False, f"Failed comparing {len(broken)} delegations."
        
    # Check the number last, since *what* we found might help
    assert len(active_delegates) == len(live_delegates), "Did not find the expected number of delegates."

def check_pending_and_auto_delegates(delegates):
    logging.info("Comparing pending and auto delegations from before and after checkpoint load.")
    with open(new_checkpoint_path, 'r') as checkpoint_file:
        after_checkpoint_load_json = json.load(checkpoint_file)
    # Workaround bug in old vega where we saved the wrong epoch number for pending delegations.
    current_epoch = delegates["active"][0]["epochSeq"]
    if "pending" in delegates:
        for pending in delegates["pending"]:
            if pending["epochSeq"] == current_epoch:
                pending["epochSeq"] = str(int(current_epoch) + 1)
    # Now compare the lists.
    if "pending" in delegates:
        assert delegates["pending"] == after_checkpoint_load_json["delegate"]["pending"]
    assert delegates["autoDelegation"] == after_checkpoint_load_json["delegate"]["autoDelegation"]

def check_epoch(epoch):
    live_epoch = apiMod.getEpochData().epoch
    assert int(epoch["seq"]) == live_epoch.seq
    assert int(epoch['startTime']) == live_epoch.timestamps.start_time
    assert int(epoch['expireTime']) == live_epoch.timestamps.expiry_time

def check_new_checkpoint(balances, delegates):

    # Checkpoints should be taken every 5 minutes. Wait up to 6 for the file to appear...
    timeout = 60 * 6
    start = time.time()
    while not new_checkpoint_path.exists() and time.time() < start + timeout:
        logging.info(f"Waiting for checkpoint file at {new_checkpoint_path.absolute}. Waiting up to {int((start + timeout) - time.time())} seconds.")
        time.sleep(5)
    assert new_checkpoint_path.exists(), "Could not complete test. No file found for checkpoint after resume."

    check_pending_and_auto_delegates(delegates)

    # Also, for belt and braces, we can check that in the new checkpoint file everything matches exactly.
    with open(new_checkpoint_path, 'r') as checkpoint_file:
        after_checkpoint_load_json = json.load(checkpoint_file)
    assert balances == after_checkpoint_load_json["collateral"]["balances"]
