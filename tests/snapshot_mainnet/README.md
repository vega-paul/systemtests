# Snapshot compatibility

Description WIP

1. Generate the network `vegacapsule network generate --config-path ./vegacapsule/capsule_config_mainnet_snapshot.hcl --force`
2. Load snapshot `devopstools snapshot-compatibility load-snapshot --snapshot-server api0.vega.community`
3. Collect the mainnet snapshot in JSON format `devopstools snapshot-compatibility collect-snapshot --snapshot-json-output snapshot-before.json`
4. Start the network `vegacapsule network start`
5. Force network to move forward and produce new snapshot `devopstools snapshot-compatibility produce-new-snapshot`
6. Collect the produced in JSON format `devopstools snapshot-compatibility collect-snapshot --snapshot-json-output snapshot-after.json`

7. Run tests tbd.