import logging
import time
import shutil
import tempfile
import pathlib

from modules.vegacapsule import commands, vega_commands
from modules.networkMod import networkMod
from modules.nullchain import nullchain


def test_epoch_changed():
    initial_epoch = int(networkMod.get_api_statistics(True)["statistics"]["epochSeq"])

    logging.info(f"Initial epoch is: {initial_epoch}")
    current_epoch = int(networkMod.get_api_statistics(True)["statistics"]["epochSeq"])
    while current_epoch <= initial_epoch:
        time.sleep(2.0)
        logging.info("Moving network 6 hour forward")

        nullchain.move_forward(3600 * 6)

        statistics = networkMod.get_api_statistics(True)["statistics"]
        current_epoch = int(statistics["epochSeq"])
        current_height = int(statistics["blockHeight"])
        logging.info(f"Current height: {current_height} | Current epoch is: {current_epoch}")


def test_snapshot_produced():
    nodes = commands.list_validators()
    assert len(nodes) > 0, "No validator found in vegacapsule network"

    initial_height = int(networkMod.get_api_statistics(True)["statistics"]["blockHeight"])

    network_parameters = networkMod.core_network_parameters()
    snapshot_interval = int(network_parameters["snapshot.interval.length"])

    # We cannot copy snapshots when network is still producing blocks because files may be vanished
    wait_untill_network_is_stable(120)
    snapshots = get_snapshots_from_running_validator(pathlib.Path(nodes[0]["Vega"]["HomeDir"]))

    initial_snapshot = max([int(v["height"]) for v in snapshots])
    logging.info(f"The highest snapshot is {initial_snapshot}")

    target_block = initial_height + snapshot_interval
    current_height = initial_height
    while current_height < target_block:
        time.sleep(1.0)
        logging.info(
            f"Moving network 30 seconds forward. Waiting for block {target_block}. Current block is {current_height}"
        )

        nullchain.move_forward(30)
        current_height = int(networkMod.get_api_statistics(True)["statistics"]["blockHeight"])

    time.sleep(5.0)

    # We cannot copy snapshots when network is still producing blocks because files may be vanished
    wait_untill_network_is_stable(120)
    snapshots = get_snapshots_from_running_validator(pathlib.Path(nodes[0]["Vega"]["HomeDir"]))
    current_snapshot = max([int(v["height"]) for v in snapshots])

    assert initial_snapshot < current_snapshot, "No snapshot has been produced"


def wait_untill_network_is_stable(timeout: float):
    logging.info("Waiting untill network is stable")
    timeout_left = int(timeout)
    while is_network_producing_blocks() and timeout > 0:
        logging.info(" ... still waiting")
        timeout_left -= 1
        time.sleep(1.0)


def is_network_producing_blocks():
    initial_height = int(networkMod.get_api_statistics(True)["statistics"]["blockHeight"])
    time.sleep(5.0)
    current_height = int(networkMod.get_api_statistics(True)["statistics"]["blockHeight"])

    return initial_height < current_height


def get_snapshots_from_running_validator(home_dir: pathlib.Path):
    snapshot_path = home_dir / "state/node/snapshots"

    snapshots = []
    with tempfile.TemporaryDirectory() as temp_dir_name:
        temp_dir = pathlib.Path(temp_dir_name)
        destination_name = temp_dir / "snapshots"

        logging.info(f"Copying snapshot db to temp location from {snapshot_path} to {temp_dir_name}")
        shutil.copytree(snapshot_path, destination_name)
        snapshots_res = vega_commands.vega_tools_snapshot(snapshot_db_path=destination_name)

        if "snapshots" in snapshots_res:
            snapshots = snapshots_res["snapshots"]

    return snapshots
