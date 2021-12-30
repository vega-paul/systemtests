import logging
from CoreTesting.modules.apiMod.apiMod import *
from datetime import datetime, timedelta

LOGGER = logging.getLogger(__name__)

@pytest.mark.LNL
@pytest.mark.asyncio
async def test_network_endoflifedate_networkparam(context,
                                                  pause_until_new_epoch,
                                                  UpdateNetworkParam,
                                                  CheckNetworkParam,
                                                  grpc_stub_trd_data,
                                                  GetNetworkParams):
    """
    The network.checkpoint.networkEndOfLifeDate network param value
    should have NO effect on the network
    Refer to Ticket for details - https://github.com/vegaprotocol/system-tests/issues/277
    """
    # networkEndOfLifeDate param value in genesis file
    networkEndOfLifeDate_in_genesis = "2021-12-15T17:00:00Z"
    reset_validator_epoch_length = False

    # Get the current epoch when starting the test
    epoch_at_test_start = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    pause_until_new_epoch()

    # Get the Network Params, check and update them as appropriate
    params = GetNetworkParams()
    nps = params["networkParameters"]

    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "5s":
        reset_validator_epoch_lenght = True
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange="5s",
        )
        CheckNetworkParam('validators.epoch.length', '5s')

    network_endoflife_date = \
        [x["value"] for x in nps if
         x["key"] == "network.checkpoint.networkEndOfLifeDate"][0]

    # Check if the network param networkEndOfLifeDate is in the past
    # And assert that the network has moved forward
    if network_endoflife_date == networkEndOfLifeDate_in_genesis:
        pause_until_new_epoch()
        curr_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
        assert curr_epoch > epoch_at_test_start, "Network not moving forward due to networkEndOfLifeDate in the past"
        LOGGER.info(
            f"Network moving forward even if param networkEndOfLifeDate is set in the past !!!")

    # If the network param is in the past , change it to immediate future
    # And check if the network progresses beyond that point
    curr_date_time_before_update = datetime.utcnow()
    future_date_time = (datetime.utcnow() + timedelta(seconds=25)).strftime('%Y-%m-%dT%H:%M:%SZ')
    LOGGER.info(f"networkEndOfLifeDate param is set to {future_date_time}")

    await UpdateNetworkParam(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        keyChange="network.checkpoint.networkEndOfLifeDate",
        valChange=future_date_time,
    )
    CheckNetworkParam('network.checkpoint.networkEndOfLifeDate', future_date_time)

    # Check if the UpdateNetworkParam took more than the time that we set the networkEndOfLifeDate param to
    # If so, fail the test
    LOGGER.info(f"Checking current date time {datetime.utcnow()} against {curr_date_time_before_update + timedelta(seconds=25)}")
    assert datetime.utcnow() < curr_date_time_before_update + timedelta(seconds=25), f"networkEndOfLifeDate param update took more time than 25 secs"

    # Check if we are past the future date time set in the networkEndOfLifeDate param
    while datetime.utcnow() <= curr_date_time_before_update + timedelta(seconds=25):
        pause_until_new_epoch()

    # Now that we are past the time set for the param
    # Get the current epoch to check later
    epoch_at_test_start = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)

    # Wait for one epoch to ensure the network is moving forward
    pause_until_new_epoch()

    # Now get the current epoch and check if it has moved forward
    curr_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    assert curr_epoch > epoch_at_test_start, f"Network not moving forward after networkEndOfLifeDate param change to {future_date_time} "
    LOGGER.info(
        f"Network moved from epoch {epoch_at_test_start} to epoch {curr_epoch} when networkEndOfLifeDate set to {future_date_time}")
    LOGGER.info(
        f"Network param networkEndOfLifeDate has no impact on the network in moving forward !!!")

    # Next set the networkEndOfLifeDate to never and check if the network continues
    future_date_time = "never"
    LOGGER.info(f"networkEndOfLifeDate param is set to never")

    await UpdateNetworkParam(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        keyChange="network.checkpoint.networkEndOfLifeDate",
        valChange=future_date_time,
    )
    CheckNetworkParam('network.checkpoint.networkEndOfLifeDate', future_date_time)

    # Wait for one epoch to pass and then get the epoch number
    pause_until_new_epoch()
    epoch_at_test_start = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)

    # Wait for another epoch to ensure the network is moving forward
    pause_until_new_epoch()

    # Now get the current epoch and check if it has moved forward
    curr_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    assert curr_epoch > epoch_at_test_start, f"Network not moving forward after networkEndOfLifeDate param has been set to never"
    LOGGER.info(
        f"Network moved from epoch {epoch_at_test_start} to epoch {curr_epoch} when networkEndOfLifeDate set to never")
    LOGGER.info(
        f"Network param networkEndOfLifeDate set to never has no impact on the network in moving forward !!!")

    # Reset validator epoch length to its initial value at end of test as per Jake's review comment
    # TODO: This will be revisited and refactored later once the approach to tear down after tests id agreed / finalised
    if reset_validator_epoch_length == True:
        await UpdateNetworkParam(
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange=validators_epoch_length,
        )
        CheckNetworkParam('validators.epoch.length', validators_epoch_length)

