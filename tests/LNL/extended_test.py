import logging
import settings
import pytest
import os
import modules.vegacapsule.commands as vegacapsule
import modules.vegacapsule.vega_commands as vega_commands
from modules.networkMod import networkMod
from modules.lnlMod.lnlMod import json_compare, check_duplicated_accounts
from modules.vegacapsule import network
from modules.acctsMod import accountsMod
from modules.utils import utils
import modules.assetsMod.astsMod as assets
from string import Template
from modules.utils.dicts import sort_dict
import pathlib

# Release is pushed in the pipeline. Pipeline also exposes two additional environment variables:
# - PROTOCOL_UPGRADE_EXTERNAL_RELEASE_REPOSITORY - repository, where release is pushed
# - PROTOCOL_UPGRADE_EXTERNAL_RELEASE_VERSION - release tag
protocol_upgrade_release_repository = (
    os.environ["PROTOCOL_UPGRADE_EXTERNAL_RELEASE_REPOSITORY"]
    if "PROTOCOL_UPGRADE_EXTERNAL_RELEASE_REPOSITORY" in os.environ
    and os.environ["PROTOCOL_UPGRADE_EXTERNAL_RELEASE_REPOSITORY"] != ""
    else "vegaprotocol/vega-dev-releases"
)

# The default version(vega-v99.99.0+dev) is created by the makefile
protocol_upgrade_release_version = (
    os.environ["PROTOCOL_UPGRADE_EXTERNAL_RELEASE_VERSION"]
    if "PROTOCOL_UPGRADE_EXTERNAL_RELEASE_VERSION" in os.environ
    else "vega-v99.99.0+dev"
)

# TODO: Use env variable or discuss with QA how to controll it
auto_install = False

source_template_path = str(
    (
        pathlib.Path(__file__).parent / "../../vegacapsule/net_configs/mainnet/visor_run_config_protocol_upgrade.tmpl"
    ).resolve()
)

source_template_path_auto_install = str(
    (
        pathlib.Path(__file__).parent / "../../vegacapsule/net_configs/mainnet/visor_run_config_protocol_upgrade.tmpl"
    ).resolve()
)


@pytest.mark.lnl_extended
def test_extended_lnl():
    before_pup_network_parameters = networkMod.GetNetworkParams()
    before_pup_epoch = networkMod.get_api_epoch_data()
    before_pup_assets = assets.list_assets()
    before_pup_proposals = networkMod.get_api_proposals()
    before_pup_parties_stake = networkMod.get_all_stake_linkings_from_core()
    before_pup_delegations = networkMod.get_api_delegations()
    before_pup_accounts = accountsMod.get_api_accounts()
    before_pup_markets = networkMod.get_api_markets()

    do_protocol_upgrade()

    after_pup_network_parameters = networkMod.GetNetworkParams()
    after_pup_epoch = networkMod.get_api_epoch_data()
    after_pup_assets = assets.list_assets()
    after_pup_proposals = networkMod.get_api_proposals()
    after_pup_parties_stake = networkMod.get_all_stake_linkings_from_core()
    after_pup_delegations = networkMod.get_api_delegations()
    after_pup_accounts = accountsMod.get_api_accounts()
    after_pup_markets = networkMod.get_api_markets()

    compare_network_params(before_pup_network_parameters, after_pup_network_parameters)
    compare_epoch(before_pup_epoch, after_pup_epoch)
    compare_assets(before_pup_assets, after_pup_assets)
    compare_parties_stake(before_pup_parties_stake, after_pup_parties_stake)
    compare_proposals(before_pup_proposals, after_pup_proposals)
    compare_accounts(before_pup_accounts, after_pup_accounts)
    compare_markets(before_pup_markets, after_pup_markets)
    compare_delegations(before_pup_delegations, after_pup_delegations)
    check_accounts(after_pup_accounts)

    # TODO: Compare orders on markets in future when trading is active: https://github.com/vegaprotocol/system-tests/issues/1920


def check_accounts(api_accounts):
    assert "accounts" in api_accounts, "Invalid accounts from the API given"
    # check infra account exist
    network_accounts = [account for account in api_accounts["accounts"] if account["owner"] == "network"]
    for account in list(network_accounts):
        if account["type"] == "ACCOUNT_TYPE_FEES_INFRASTRUCTURE":
            infra_balance = accountsMod.GetInfraAccountBal(account["asset"])
            assert str(infra_balance) == account["balance"], "Invalid infra balance for asset {}".format(
                account["asset"]
            )

    # make sure each account has one type of each asset
    for account in api_accounts["accounts"]:
        if account["owner"] == "network":
            continue

        all_party_accounts = [
            acc
            for acc in api_accounts["accounts"]
            if acc["owner"] == account["owner"]
            and acc["type"] == account["type"]
            and account["asset"] == account["asset"]
        ]
        check_duplicated_accounts(all_party_accounts)


def compare_markets(before_pup, after_pup):
    assert "markets" in before_pup, "Invalid markets response before protocol upgrade"
    assert "markets" in after_pup, "Invalid markets response after protocol upgrade"

    assert len(before_pup["markets"]) == len(
        after_pup["markets"]
    ), "Invalid number of markets before and after protocol upgrade"

    markets_before_pup = sorted(before_pup["markets"], key=lambda set: (set["id"]))
    markets_after_pup = sorted(after_pup["markets"], key=lambda set: (set["id"]))

    assert not json_compare(
        json1=markets_before_pup,
        json2=markets_after_pup,
        exclude=["tradingMode", "state"],
    ), "Markets does not match before and after protocol upgrade"

    # Market tradingMode can change from TRADING_MODE_NO_TRADING to TRADING_MODE_OPENING_AUCTION
    # and the market state can chcange from STATE_PROPOSED to STATE_PENDING
    markets_before_pup_dict = {market["id"]: market for market in markets_before_pup}
    markets_after_pup_dict = {market["id"]: market for market in markets_after_pup}
    for market_id in markets_before_pup_dict:
        assert market_id in markets_after_pup_dict
        market_before_pup = markets_after_pup_dict.get(market_id)
        market_after_pup = markets_after_pup_dict.get(market_id)

        if market_before_pup["tradingMode"] == "TRADING_MODE_NO_TRADING":
            logging.info(
                "Checking market trading mode transition for market {}. {} -> {}".format(
                    market_id, market_before_pup["tradingMode"], market_after_pup["tradingMode"]
                )
            )

            assert market_after_pup["tradingMode"] in [
                "TRADING_MODE_NO_TRADING",
                "TRADING_MODE_OPENING_AUCTION",
            ], "Invalid market tradingMode transition. Mode changed from {} to {}".format(
                market_before_pup["tradingMode"], market_after_pup["tradingMode"]
            )
        elif market_before_pup["tradingMode"] != market_after_pup["tradingMode"]:
            assert False, "Different market({}) tradingMode beffore and after upgrade: got {}, {} expected".format(
                market_id, market_after_pup["tradingMode"], market_before_pup["tradingMode"]
            )

        logging.info("Tradning mode for market {} did not change during the protocol upgrade".format(market_id))

        if market_before_pup["state"] == "STATE_PROPOSED":
            logging.info(
                "Checking market state transition. {} -> {}".format(
                    market_before_pup["state"], market_after_pup["state"]
                )
            )

            assert market_after_pup["state"] in [
                "STATE_PROPOSED",
                "STATE_PENDING",
            ], "Invalid market state transition. Canged from {} to {}".format(
                market_before_pup["state"], market_after_pup["state"]
            )
        elif market_before_pup["state"] != market_after_pup["state"]:
            assert False, "Different market({}) state beffore and after upgrade: got {}, {} expected".format(
                market_id, market_after_pup["state"], market_before_pup["state"]
            )

        logging.info("State for market {} did not change during the protocol upgrade".format(market_id))


def compare_accounts(before_pup, after_pup):
    assert "accounts" in before_pup, "Invalid accounts response before protocol upgrade"
    assert "accounts" in after_pup, "Invalid accounts response after protocol upgrade"

    assert len(before_pup["accounts"]) == len(
        after_pup["accounts"]
    ), "Number of accounts before and after protocol upgrade do not match"

    accounts_before_pup = sorted(
        before_pup["accounts"], key=lambda set: (set["asset"] + set["type"] + set["owner"] + set["marketId"])
    )

    accounts_after_pup = sorted(
        after_pup["accounts"], key=lambda set: (set["asset"] + set["type"] + set["owner"] + set["marketId"])
    )

    assert not json_compare(
        accounts_before_pup, accounts_after_pup
    ), "Accounts before and after protocol upgrade do not match"


def compare_parties_stake(before_pup, after_pup):
    assert len(before_pup) == 1
    assert len(after_pup) == 1
    assert "partiesStake" in before_pup[0], "Invalid response from parties stake API before pup"
    assert "partiesStake" in after_pup[0], "Invalid response from parties stake API after pup"

    assert len(before_pup[0]["partiesStake"]) == len(
        after_pup[0]["partiesStake"]
    ), "Number of stake linking before and after protocol upgrade does not match"

    linking_before_pup = sorted(
        before_pup[0]["partiesStake"], key=lambda set: (set["party"] + set["currentStakeAvailable"])
    )
    linking_after_pup = sorted(
        after_pup[0]["partiesStake"], key=lambda set: (set["party"] + set["currentStakeAvailable"])
    )

    assert not json_compare(
        linking_before_pup, linking_after_pup
    ), "Compared stake linking before and after protocol upgrade are not the same"


def compare_delegations(before_pup, after_pup):
    assert "delegations" in before_pup, f"Invalid output for delegations before pup: {before_pup}"
    assert "delegations" in after_pup, f"Invalid output for delegations after pup: {before_pup}"

    assert len(before_pup["delegations"]) == len(
        after_pup["delegations"]
    ), "Number of delegations before and after protocol upgrade do not match"

    delegations_before_pup = sorted(
        before_pup["delegations"], key=lambda set: (set["party"] + set["nodeId"] + set["epochSeq"])
    )

    delegations_after_pup = sorted(
        after_pup["delegations"], key=lambda set: (set["party"] + set["nodeId"] + set["epochSeq"])
    )

    assert not json_compare(
        delegations_before_pup, delegations_after_pup
    ), "Delegations before and after protocol upgrade do not match"


def compare_proposals(before_pup, after_pup):
    assert before_pup == {} or "proposals" in before_pup, "Invalid proposals response before protocol upgrade"
    assert after_pup == {} or "proposals" in after_pup, "Invalid proposals response after protocol upgrade"

    # no proposals, skip further tests
    if before_pup == {} and after_pup == {}:
        return

    assert len(before_pup["proposals"]) == len(
        after_pup["proposals"]
    ), "Invalid number of proposals before and after protocol upgrade"

    sorted_proposals_before_pup = [sort_dict(proposal) for proposal in before_pup["proposals"]]
    sorted_proposals_after_pup = [sort_dict(proposal) for proposal in after_pup["proposals"]]

    proposals_before_pup = sorted(
        sorted_proposals_before_pup, key=lambda set: (set["timestamp"] + set["partyId"] + set["id"])
    )

    proposals_after_pup = sorted(
        sorted_proposals_after_pup, key=lambda set: (set["timestamp"] + set["partyId"] + set["id"])
    )

    # return
    assert not json_compare(
        proposals_before_pup, proposals_after_pup
    ), "Proposals before and after protocol upgrade do not match"


def compare_assets(before_pup, after_pup):
    assert before_pup is not None, "No assets before pup got"
    assert after_pup is not None, "No assets after pup got"
    assert len(before_pup) == len(after_pup), "Number of assets before and after protocol upgrade does not match"

    for asset in before_pup:
        assert "id" in asset
        asset_id = asset["id"]

        matches_after_pup = [
            asset_after_pup
            for asset_after_pup in after_pup
            if "id" in asset_after_pup and asset_after_pup["id"] == asset_id
        ]

        if len(matches_after_pup) == 0:
            assert False, f"Asset {asset_id} exist before protocol upgrade but not after"

        assert (
            len(matches_after_pup) == 1
        ), f"Found multiple assets with the same ID: {asset_id} after protocol upgrade: {matches_after_pup}"

        asset_before_pup = sort_dict(asset)
        asset_after_pup = sort_dict(matches_after_pup[0])

        assert not json_compare(
            asset_before_pup, asset_after_pup
        ), "Asset {asset_id} does not match before and after protocol upgrade"


def compare_epoch(before_pup, after_pup):
    before_pup = sort_dict(before_pup)
    after_pup = sort_dict(after_pup)
    logging.info(f"epoch data before pup: {before_pup}")
    logging.info(f"epoch data after pup: {after_pup}")

    assert not json_compare(before_pup, after_pup), "Epoch data before and after pup does not match"


def compare_network_params(before_pup, after_pup):
    assert "networkParameters" in before_pup
    assert "networkParameters" in after_pup
    assert len(before_pup["networkParameters"]) == len(
        after_pup["networkParameters"]
    ), "Number of network parameters before and after protocol upgrade does not match"

    # check if all parameters are correct
    for param_after_pup in after_pup["networkParameters"]:
        assert "key" in param_after_pup, f"Network parameter after protocol upgrade is invalid: {param_after_pup}"

    for param_before_pup in before_pup["networkParameters"]:
        assert "key" in param_before_pup, f"Network parameter before protocol upgrade is invalid: {param_before_pup}"

        param_before_pup_key = param_before_pup["key"]
        logging.info(f"Comparing network parameter: {param_before_pup_key}")

        matches_after_pup = [param for param in after_pup["networkParameters"] if param["key"] == param_before_pup_key]

        if len(matches_after_pup) == 0:
            assert False, f"Parameter {param_before_pup_key} exist before protocol upgrade but not after"

        assert (
            len(matches_after_pup) == 1
        ), f"Found multiple network params for {param_before_pup_key} after protocol upgrade: {matches_after_pup}"
        assert "key" in matches_after_pup[0]
        assert (
            matches_after_pup[0]["value"] == param_before_pup["value"]
        ), f"Values for network parameter {param_before_pup_key} does not match before pup {param_before_pup} and after pup {matches_after_pup[0]}"


def prepare_visor_run_config(vega_binary_path):
    assert pathlib.Path(vega_binary_path).exists(), "The vega binary must exist to use it in the visor config"
    template_vars = {
        "vega_binary_path": vega_binary_path,
    }

    template_destination = (
        pathlib.Path(settings.NETWORK_HOME_PATH) / "visor_run_config_protocol_upgrade.tmpl"
    ).absolute()
    with open(source_template_path_auto_install, "r") as f:
        src = Template(f.read())
        tmpl_result = src.substitute(template_vars)
        with open(template_destination, "w") as out_f:
            out_f.write(tmpl_result)

    return template_destination


def do_protocol_upgrade():
    # check if all nodes are running with vegavisor
    for node in vegacapsule.list_validators():
        if "Visor" not in node or node["Visor"] is None or "ConfigFilePath" not in node["Visor"]:
            assert False, f"Protocol upgrade cannot be done. Node {node['Name']} does not use vegavisor"

    assert (
        protocol_upgrade_release_repository != ""
    ), "Env variable PROTOCOL_UPGRADE_EXTERNAL_RELEASE_REPOSITORY is missing"
    assert protocol_upgrade_release_version != "", "Env variable PROTOCOL_UPGRADE_EXTERNAL_RELEASE_VERSION is missing"

    # For auto_install feature we do not need to prepare visor folders as visor have to do it when downloading binaries.
    # Binaries should be also uploaded to externall repository(by the pipeline or in other way) before this step is executed
    future_tag = protocol_upgrade_release_version
    if not auto_install:
        future_binary_path = pathlib.Path(settings.NETWORK_HOME_PATH.parent, protocol_upgrade_release_version)
        assert pathlib.Path(
            future_binary_path
        ).exists(), f"Need {protocol_upgrade_release_version} available to run these tests."

        run_config = prepare_visor_run_config(future_binary_path)
        future_tag = vega_commands.get_sem_version(future_binary_path)
        network.Network.protocol_upgrade(run_config_path=run_config, release_tag=future_tag)

    statistics = networkMod.get_api_statistics().statistics

    upgrade_block_height = statistics.block_height + 40
    version_before_upgrade = statistics.app_version
    # Send propose transaction for all nodes for upgrade
    for node in network.Network.list_nodes(mode="validator"):
        vega_commands.protocol_upgrade_proposal(
            node.get_vega_home(),
            node.get_vega_passphrase_file(),
            future_tag,
            upgrade_block_height,
        )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=future_tag, timeout=180)

    # Waiting longer(timeout_multiplier == 4) because mainnet blocks procesisng may slow.
    utils.wait_for_block_height(upgrade_block_height + 1)
    version_after_upgrade = networkMod.get_api_statistics().statistics.app_version
    assert version_after_upgrade != "" and version_after_upgrade != version_before_upgrade
