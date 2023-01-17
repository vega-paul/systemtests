import json
import logging
import pytest
import time
from modules.apiMod import apiMod
from modules.lnlMod import lnlMod


@pytest.fixture(scope="session")
def checkpoint_loaded(
    checkpoint_delegations,
):
    # We currently use the delegations check as a proxy to check that the checkpoint is loaded.
    # Delegations are (currently) the last thing to be loaded by the networkMod, out of the things we currently create in
    # the create portion of the test, so we check these first, and thus "know" that the rest
    # of the data should be ready to test. This means that in a failure case we'd be a little slower to fail, but is
    # the fastest way to reliably detect the networkMod is ready. Later, when available, we should query a Vega API for
    # this information.
    timeout = lnlMod.get_LNL_load_checkpoint_timeout()
    current_epoch = networkMod.getEpochData().epoch.seq

    # The current format of saved delegations is a list of delegations repeated over several epochs.
    # The speed of epochs means we may not actually see those specific delegations when we request from the API,
    # We only need to check the correct set is available for one epoch to be happy we've loaded them.
    chosen_epoch = checkpoint_delegations[0]["epochSeq"]
    expected_delegations = lnlMod._convert_chk_deles_to_unique_current_set(checkpoint_delegations, chosen_epoch)

    now = time.time()
    delegations_result = False
    while (time.time() < timeout + now) and delegations_result is False:
        try:
            # No expected rewards, since global reward pool will be empty,
            delegations_result = lnlMod.check_delegations(expected_delegations, current_epoch, do_reward_check=False)
            if not delegations_result:
                logging.info(
                    "Found a mismatch in delegations. Hoping this is because the test networkMod is not live yet."
                )
            else:
                logging.info("Delegations check successful. Network is up. Test can proceed.")
                break
        except AssertionError as e:
            # Sometimes the underlying function asserts, sometimes it just returns a bool.
            logging.info(f"Ignoring assertion error while waiting for networkMod start: \n{e}")

        logging.info("Max wait before marking as fail: {0} seconds".format(int(timeout - (time.time() - now))))
        time.sleep(1)

    assert time.time() < timeout + now, "Timed out waiting for checkpoint load."


@pytest.fixture(scope="session")
def checkpoint_delegations():
    filename = lnlMod.input_folder / "delegations.json"
    delegations_json = json.loads(filename.read_bytes())
    checkpoint_delegations = delegations_json["delegations"]
    return checkpoint_delegations
