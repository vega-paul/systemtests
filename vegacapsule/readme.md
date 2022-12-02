# Vegacapsule network configurations

In the `vegacapsule` directory, We keep all vegacapsule-related configuration files.

## Standard system-tests


Vegacapsule starts all of the nodes on the single host - this implies that we have to use a different port. Ports are templated in [the vegacapsule templates](./capsule_config.hcl). See the below table to get information how ports are computed.

| Service | Default port | Vegacapsule allocation port logic | Examples(`n00`, `n02`, `n13`) | Number of supported nodes |
| ------- | ------------ | --------------------------------- | -------- | ------------------------- |
|                                                *Data-node*                                        |
| `WebUI` | ... | ... | ... | ... | ... |
| `GRPC` | `3007` | `3{{ format "%02d" .NodeNumber }}7` | `3007`, `3027`, `3137` | 99 |
| `GQL` | `3008` | `3{{ format "%02d" .NodeNumber }}8 ` | `3008`, `3028`, `3138` | 99 |
| `REST` | `3009` | `3{{ format "%02d" .NodeNumber }}9` |  `3009`, `3029`, `3139` | 99 |
| `Metrics` | `2112` | `2{{ format "%02d" (.NodeNumber + 10) }}2` | `2102`, `2122`, `2232` | 89 |
| `PPROF` | `6060` | `{{ format "%02d" (.NodeNumber + 60) }}60` | `6060`, `6260`, `7360` | 39 |
|                                                *Vega core*                                       |
| `RPC` | `3002` | `3{{ format "%02d" .NodeNumber }}2` | `3002`, `3022`, `3132` | 99 |
| `Rest` | `3003` | `3{{ format "%02d" .NodeNumber }}3` | `3003`, `3023`, `3133` | 99 |
| `Null Blockchain` | `3101` | `3{{ format "%02d" (.NodeNumber + 10) }}1` | `3101`, `3121`, `3231` | 89 |
| `Broker` | `3005` | `3{{ format "%02d" .NodeNumber }}5` | `3005`, `3025`, `3135` | 99 |
|                                                *Tendermint*                                       |
| `Proxy` | `26658` | `26{{ format "%02d" (.NodeNumber + 60) }}8` | `26608`, `26628`, `26738` | 39 |
| `P2P` | `26656` | `26{{ format "%02d" (.NodeNumber + 60) }}6` | `26606`, `26626`, `26736` | 39 |
| `RPC` | `26657` | `26{{ format "%02d" (.NodeNumber + 60) }}7` | `26607`, `26627`, `26737` | 39 |


## Mainnet network design

For mainnet tests, We use the mainnet similar network. So the network starts with the same number of validators as the mainnet plus non-validator. However, the requirements that all nodes have to run on the same machine determines that We have to allocate different ports for the same services on other nodes.

### Ports allocation logic

Ports are computed straightforwardly. For each service, there is a base for the port, and We just add a `NodeIndex` number representing the node number counted from 0.

#### Core ports

| Original port | New port | Service number |
| ------------- | ------------- | -------------- |
| 3002 | 3000 + `NodeIndex` | Core GRPC port |
| 3003 | 3300 + `NodeIndex` | Core REST port |
| 3101 | 3600 + `NodeIndex` | Null block-chain port |
| 3005 | 5000 + `NodeIndex` | Broker port |

#### Data-node ports

| Original port | New port | Service number |
| ------------- | ------------- | -------------- |
| 3006 | 6000 + `NodeIndex` | `WebUI` port |
| 3007 | 6300 + `NodeIndex` | Data node GRPC port |
| 3008 | 6600 + `NodeIndex` | GraphQL playground port |
| 3009 | 7300 + `NodeIndex` | Data node REST port |
| 2112 | 2100 + `NodeIndex` | Data node metrics port |
| 6060 | 7600 + `NodeIndex` | Data node `pprof` port |


#### Tendermint ports

| Original port | New port | Service number |
| ------------- | ------------- | -------------- |
| 26658 | 26600 + `NodeIndex` | Tendermint proxy app port |
| 26656 | 26300 + `NodeIndex` | Tendermint `p2p` port |
| 26657 | 26000 + `NodeIndex` | Tendermint RPC port |


### Examples of ports

Let's assume that:

- The network is started locally. This means all ports are accessible on the IP `127.0.0.1`.
- We run 13 validators and 1 non-validator

Then the core ports for the first node are:

- `127.0.0.1:3000` - Core GRPC
- `127.0.0.1:3300` - Core rest
- `127.0.0.1:26600` - Tendermint proxy app

For the last validator, the `NodeIndex` is 12, because We are running `13` validators and the node index starts from `0`. Finally example ports are:

- `127.0.0.1:3012` - Core GRPC
- `127.0.0.1:3312` - Core rest
- `127.0.0.1:26612` - Tendermint proxy app


The `NodeIndex` for the data node is 13. So example ports are:


- `127.0.0.1:6313` - Data node GRPC
- `127.0.0.1:6613` - Data node GQL playground
- `127.0.0.1:7313` - Data node REST
- `127.0.0.1:3013` - Core GRPC
- `127.0.0.1:3313` - Core rest
- `127.0.0.1:26613` - Tendermint proxy app

## Default allocations for vegacapsule tasks

Each task started in the vegacapsule runs in nomad, which enforces you to define the resource limits. Vegacapsule has hardcoded default task limits. You can find hardcoded values in the [vegacapsule source code](https://github.com/vegaprotocol/vegacapsule/blob/main/nomad/job_runner_defaults.go).
If you do not specify custom resources, vegacapsule will use the following:

| Task | Memory allocation | CPU allocation |
| ---- | ----------------- | -------------- |
| pre-start docker | `512MB` | `500` |
| clef | `1000MB` | `1000` |
| wallet | `1024MB` | `1000` |
| faucet | `1024MB` | `1000` |
| data-node | `1536MB` | `1500` |
| validator without visor | `1024MB` | `1000` |
| validator with visor | `1536MB` | `1500` |
