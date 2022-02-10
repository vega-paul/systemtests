import json
import logging
import os
import pathlib
import subprocess
import sys
from tabnanny import check
try:
    import settings
except ModuleNotFoundError:
    # Our package structure means we can't import settings from outside of test runs. Work around that.
    path_to_settings = str(pathlib.Path(__file__).resolve().parent.parent.parent)
    sys.path.append(path_to_settings)
    import settings
import time

logging.getLogger().setLevel(logging.INFO)

CHECKPOINT_DIR = pathlib.Path(f"{settings.dockerised_vega_home}/vega/node0/.local/state/vega/node/checkpoints/")
RESUME_CP_DIR = pathlib.Path(f"{settings.dockerised_vega_home}/checkpoint")
INTERMEDIATE_JSON = "checkpoint-resume.json"
DV_SCRIPT = pathlib.Path(f"{settings.ROOT_DIR}/../devops-infra/scripts/dockerisedvega.sh")
TEST_GENESIS = pathlib.Path(f"{settings.ROOT_DIR}/docker/zero-genesis.json")
NEXT_EPOCH_GENESIS = "next_epoch_genesis.json"
input_folder = pathlib.Path(
    os.getenv('SYSTEM_TESTS_LNL_STATE', f"{settings.ROOT_DIR}/tests/LNL/system_state")
)

def main():
    wait_for_new_checkpoint()  # Comment out for re-runs
    dv_resume_stop()
    prepare_resume_cp_dir()  # Comment out for re-runs
    logging.info("Arranging checkpoint for assert test.")
    latest_checkpoint = get_latest_checkpoint()  # Comment out for re-runs
    # latest_checkpoint = get_latest_checkpoint(modify_last=True)  # Use this for re-runs
    cp_file = create_resume_checkpoint(latest_checkpoint)  # Comment out for re-runs **if you don't want to refresh the time
    # cp_file = get_latest_checkpoint(modify_last=True)  # Use this for re-runs **if you don't want to refresh the time.**
    dv_resume_start(cp_file, get_next_epoch_genesis())
    dv_bootstrap_wait()

def wait_for_new_checkpoint():
    """If we don't wait for a new checkpoint, the test may start with a checkpoint which doesn't have
    all the vega changes that we want."""
    checkpoint = get_latest_checkpoint()
    timeout = 65 # Slightly longer than how often we take checkpoints
    now = time.time()
    logging.info(f"Waiting up to {timeout} seconds for new checkpoint")
    while get_latest_checkpoint() == checkpoint and now + timeout > time.time():
        time.sleep(1)
    assert checkpoint != get_latest_checkpoint(), "Didn't find a new checkpoint"
    logging.info("Found new checkpoint.")

def dv_resume_stop():
    """Stops DV in a way that allows it to be resumed from checkpoint."""
    dv([
        "--resume",
        "stop"
    ])

def dv_bootstrap_wait():
    """Stops DV in a way that allows it to be resumed from checkpoint."""
    dv([
        "--portbase",
        "1000",
        "bootstrap-wait",
    ])

def dv_resume_start(checkpoint_file=None, genesis=None):
    args= [
        "--resume",
        "--validators",
        f"{settings.validators}",
        "--nonvalidators",
        f"{settings.non_validators}",
        "--vega-version",
        f"{settings.VEGA_CORE_IMAGE_TAG}",
        "--vegawallet-version",
        f"{settings.VEGA_WALLET_IMAGE_TAG}",
        "--datanode-version",
        f"{settings.DATA_NODE_IMAGE_TAG}",
        "start"
    ]
    if genesis:
        args.extend([
            "--genesis",
            genesis,
        ])
    if checkpoint_file:
        args.extend([
            "--resume-checkpoint",
            checkpoint_file,
        ])
    dv(args)

def get_next_epoch_genesis():
    with open(TEST_GENESIS) as test_genesis_file:
        test_genesis_json = json.load(test_genesis_file)
    # Remove the override, so that we take the network setting
    test_genesis_json["app_state"]["network_parameters_checkpoint_overwrite"].remove("validators.epoch.length")
    # Even so, we still have to change the network setting, since this is used to judge epoch length prior to
    # the checkpoint network settings kicking in once the checkpoint has been loaded
    test_genesis_json["app_state"]["network_parameters"]["validators.epoch.length"] = "10m"
    with open(NEXT_EPOCH_GENESIS, 'w') as next_epoch_genesis_file:
        json.dump(test_genesis_json, next_epoch_genesis_file)
    return NEXT_EPOCH_GENESIS

def create_resume_checkpoint(latest_checkpoint):
    convert_to_json(latest_checkpoint)
    update_epoch()
    return convert_json_to_checkpoint(latest_checkpoint)

def update_epoch():
    logging.info("Updating epoch data to match new expiry time.")
    with open(INTERMEDIATE_JSON, 'r') as json_file:
        cp_json = json.load(json_file)
    # Set expiry time to now.
    # Set start time to be 10 minutes ago.
    now = time.time()
    expire_time = str(int(now * 1000000000))
    start_time = str(int((now - 10 * 60) * 1000000000))
    cp_json["epoch"]["expireTime"] = expire_time
    cp_json["epoch"]["startTime"] = start_time
    # Overwrite file
    with open(INTERMEDIATE_JSON, 'w') as json_file:
        json.dump(cp_json, json_file)
    # Also overwrite the saved epoch data that was set up in the "create" step of the test.
    (input_folder / "epoch.txt").write_text(
        cp_json["epoch"]["seq"] + "," + 
        str(int(cp_json["epoch"]["startTime"]) / 1000000000) + "," + 
        str(int(cp_json["epoch"]["expireTime"]) / 1000000000)
    )

def convert_json_to_checkpoint(checkpoint_filename):
    logging.info("Generating new checkpoint binary")
    output_filename = pathlib.Path(RESUME_CP_DIR, checkpoint_filename.name)
    output = vegatools(
        [
        "checkpoint",
        "-o",
        output_filename,
        "-f",
        INTERMEDIATE_JSON,
        "-g",
    ]
    )
    logging.info(output)
    newhash = output.split("Hash for checkpoint is ")[-1].strip("\\n'")
    filename = pathlib.Path(checkpoint_filename).name
    logging.info(filename)
    # Replace the front of the filename with 2099, to make sure we're the most recent checkpoint DV sees.
    # TODO: When dockerisedvega.sh dies, soon, we can specify a file explicitly.
    filename = "2099" + filename[4:]
    logging.warning("Ugly dockerisedvega.sh workaround. Are you not getting the checkpoint you expect? This could be why.")
    filename = "-".join(filename.split("-")[:2] + [newhash]) + ".cp"
    filename = pathlib.Path(RESUME_CP_DIR, filename)
    logging.info(f"Renaming checkpoint to make sure DV.sh picks it. Now called: {filename}")
    os.rename(output_filename, filename)
    return filename


def convert_to_json(checkpoint_file):
    logging.info("Creating JSON from checkpoint file")
    output = vegatools([
        "checkpoint",
        "-f",
        checkpoint_file,
        "-o",
        INTERMEDIATE_JSON,
    ])

def dv(args):
    dv_args = [
        DV_SCRIPT,
        "--prefix",
        "st-local",
        ]
    dv_args.extend(args)
    logging.info(dv_args)
    popen = subprocess.Popen(
        dv_args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        )
    output, err = popen.communicate()
    errno = popen.poll()
    logging.info(f"DV script output:\n{output}\nError:\n{err}")
    assert not errno
    return

def vegatools(args):
    vegatools_args = [
        settings.VEGATOOLS,
        ]
    vegatools_args.extend(args)
    logging.info(vegatools_args)
    popen = subprocess.Popen(
        vegatools_args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        )
    output, err = popen.communicate()
    errno = popen.poll()
    logging.info(errno)
    assert not errno, f"Error calling vegatools: Output:\n{output}\nErr:\n{err}"
    logging.info(f"Vegatools error output: {err}")
    return str(output)


def get_latest_checkpoint(modify_last=False):
    files = CHECKPOINT_DIR.glob("*")
    # Makes it easier to rerun a test without taking later checkpoints made by vega.
    # Once you've created the checkpoint once, edit the caller to send "True" here and
    # we'll update the checkpoint originally selected instead.
    if modify_last:
        files = RESUME_CP_DIR.glob("*")
    files = sorted(files)
    return files[-1]


def prepare_resume_cp_dir():
    # Make the folder if it doesn't exist, then clear the contents to make sure the test is clean.
    if not RESUME_CP_DIR.exists():
        os.mkdir(RESUME_CP_DIR)
    else:
        logging.info(RESUME_CP_DIR)
    files = RESUME_CP_DIR.glob("*")
    for f in files:
        os.remove(f)


if __name__ == "__main__":
    main()