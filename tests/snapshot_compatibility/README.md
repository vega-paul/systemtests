# Snapshot compatibility

Description WIP

1. Generate the network `vegacapsule network generate --config-path ./vegacapsule/capsule_config_mainnet_snapshot.hcl --force`
2. Load snapshot `devopstools snapshot-compatibility load-snapshot --snapshot-server api0.vega.community`
3. Collect the mainnet snapshot in JSON format `devopstools snapshot-compatibility collect-snapshot --snapshot-json-output snapshot-before.json`
4. Start the network `vegacapsule network start`
5. Force network to move forward and produce new snapshot `devopstools snapshot-compatibility produce-new-snapshot`
6. Collect the produced in JSON format `devopstools snapshot-compatibility collect-snapshot --snapshot-json-output snapshot-after.json`

7. Run tests 

```shell

export MY_WORKSPACE_DIR=~/www/
export VEGACAPSULE_CONFIG_FILENAME=$MY_WORKSPACE_DIR/system-tests/vegacapsule/capsule_config_mainnet_snapshot.hcl

cd $MY_WORKSPACE_DIR/system-tests/scripts
make cleanup
make rebuild
make generate-network

devopstools snapshot-compatibility load-snapshot --snapshot-server api0.vega.community --vegacapsule-home $MY_WORKSPACE_DIR/networkdata/testnet
devopstools snapshot-compatibility collect-snapshot \
    --snapshot-json-output $MY_WORKSPACE_DIR/system-tests/tests/snapshot_compatibility/snapshot-before.json \
    --vegacapsule-home $MY_WORKSPACE_DIR/networkdata/testnet
make start-network-only
devopstools snapshot-compatibility produce-new-snapshot --vegacapsule-home $MY_WORKSPACE_DIR/networkdata/testnet
devopstools snapshot-compatibility collect-snapshot \
    --snapshot-json-output $MY_WORKSPACE_DIR/system-tests/tests/snapshot_compatibility/snapshot-after.json \
    --vegacapsule-home $MY_WORKSPACE_DIR/networkdata/testnet
```

```shell
export TEST_DIRECTORY=tests/snapshot_compatibility
export TEST_FUNCTION=test_compare_snapshots # optionally
export NO_DATA_NODE_TEST_CASE=true
make test
```