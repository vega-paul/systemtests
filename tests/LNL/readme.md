# LNL

The LNL mainnet pipeline can be started as a [Jenkins Job](https://jenkins.ops.vega.xyz/job/common/job/system-tests-lnl-mainnet/) or as a local run.

## Jenkins Pipeline

To start a Jenkins pipeline, follow the instruction:

1. Open the [Job Jenkins page](https://jenkins.ops.vega.xyz/job/common/job/system-tests-lnl-mainnet/)
2. Click the `Build with parameters` button 
3. Adjust parameters if needed
4. Click Build

## Local run

### Prerequisites

- A powerful machine to run the 14 nodes of vega network
- Working setup of system tests (see [system-tests `readme.md`](../../README.md))
- The `devopsscripts` repository compiled(see further chapter)
- SSH access to the mainnet non-validator(e.g. `api0.vega.community`, `api1.vega.community`, `api2.vega.community`)

### Getting prerequisites

#### `devopsscripts`

The `devopsscripts` is required because we have implemented a helper to execute the following steps:

- Download the mainnet `genesis` or get it from local file
- Prepare `genesis` for changes
- Download `checkpoint` from the `SSH server`
- Prepare mainnet `checkpoint` to be able load it into the `vegacapsule` local network
- Load checkpoint into the `vegacapsule` network

To get this program working follow the steps:

```bash
# 1. Clone the devopsscripts repository:
cd .../workspace/
git clone git@github.com:vegaprotocol/devopsscripts.git

# 2. Build it
export GOBIN=~/go/bin
cd .../workspace/devopsscripts
go install ./...

# 3. Make sure you are able to execute it
export PATH=$GOBIN:$PATH
devopsscripts --help
```

#### SSH Access to the mainnet non-validator

The mainnet `non-validator` is required to collect the checkpoint from it. For now, just verify you have a SSH access to one of the non-validator:

- `api0.vega.community`
- `api1.vega.community`
- `api2.vega.community`

To verify you have access you can execute the following command:

```bash
ssh <USER>@api0.vega.community
```

If you do not have access you can add your public key here: https://github.com/vegaprotocol/ansible/blob/master/roles/accounts/defaults/main.yaml and ask @ops for review and merge.


### Start the mainnet network

#### 1. Start the nomad server

```bash
cd .../workspace/system-tests/scripts

# custom config file is important otherwise you hit the default nomad limits and you can start about 10
vegacapsule nomad --nomad-config-path ./vegacapsule/nomad_config.hcl 
```

#### 2. Generate (not bootstrap) the network configuration

```bash
cd .../workspace/system-tests/scripts

export VEGACAPSULE_CONFIG_FILENAME=<WORKSPACE>/system-tests/vegacapsule/capsule_config_mainnet.hcl

# you may need some cleanup
make cleanup

# sometimes you also may need to rebuild binaries
make rebuild

make generate-network
```

#### 3. Use the `devopsscripts` helper

Let's first see the procedure and then explain parameters


```bash
mkdir .../workspace/lnl-workdir; # create temporary workdir where temp files are created

devopsscripts lnl prepare-network \
    --checkpoint-server-checkpoint-dir  /home/vega/vega_home/state/node/checkpointss \
    --checkpoint-server-host api0.vega.community \
    --checkpoint-server-key-file ~/.ssh/id_rsa \
    --checkpoint-server-user <USER> \
    --genesis-uri file://system-tests/vegacapsule/net_configs/mainnet/genesis.json \
    --vegacapsule-network-home ~/.vegacapsule/testnet \
    --out-dir /tmp \
    --vegacapsule-path vegacapsule \
    --vega-path vega \
    --no-secrets
```

##### Parameters

```bash
devopsscripts lnl prepare-network \
    --checkpoint-server-checkpoint-dir /home/vega/vega_home/state/node/checkpoints \ # folder on the server where we can find the `.cp` files
    --checkpoint-server-host api0.vega.community \ # the mainnet non-validator host
    --checkpoint-server-key-file ~/.ssh/id_rsa \ # the ssh key to access the mainnet non-validator 
    --checkpoint-server-user <USER> \ # your user name on the mainnet non-validator server 
    --genesis-uri file://system-tests/vegacapsule/net_configs/mainnet/genesis.json \ # the genesis URI. Must start with `file://` or `http://` or `https://`
    --vegacapsule-network-home ~/.vegacapsule/testnet \ # the vegacapsule network dir. Default ~/.vegacapsule/testnet
    --out-dir /tmp \ # temporary dir, where temp files are created
    --vegacapsule-path vegacapsule \ # path to the vegacapsule binary
    --vega-path vega \ # path to the vega core binary
    --no-secrets # will be removed... but REQUIRED at the moment
```

##### Example output

Output is very useful for debugging:

```log
================= Running the `Get genesis` stage =================
Looking for local genesis file: system-tests/vegacapsule/net_configs/mainnet/genesis.json
Genesis found
Copying genesis to work dir: %w lnl-workdir/genesis.tmpl.json
... done
================= The `Get genesis` stage finished =================


================= Running the `Prepare genesis` stage =================
Updating genesis
... done
================= The `Prepare genesis` stage finished =================


================= Running the `Get Checkpoint` stage =================
Connecting to the server: api0.vega.community
... connected
Searching server for a latest checkpoint
... checkpoint found
Downloading the 20221021194643-3747329-5aacd35bb9f5e0412d5d5daa0469e1e66afeed658725107483824e0061f57f5f.cp checkpoint
... done
================= The `Get Checkpoint` stage finished =================


================= Running the `Prepare checkpoint for loading into vegacapsule` stage =================
Converting binary checkpoint(lnl-workdir/20221021194643-3747329-5aacd35bb9f5e0412d5d5daa0469e1e66afeed658725107483824e0061f57f5f.cp) into a JSON one
... done
Reading validators from mainnet checkpoint
... done
Collecting validators from vegacapsule network
... done
Replacing validators in mainnet checkpoint
    Replacing vega node id from '126751c5830b50d39eb85412fb2964f46338cce6946ff455b73f1b1be3f5e8cc' to '056c7306336becc992ebc7ff38eb8d6bd4a7e236bf8a3661830ac383deb678c5'
    ... done
    Replacing tm pub key from '0ShTSZ9Ss8AFHuDz1nIGMrGucjXhFdJyUTT7Eqibjq8=' to 'ggzZYs/u1JZcS/Si0gntslK1w0Z7sJMDpG+bf9mAY2g='
    ... done
    Replacing vega pub key from 'a6e6f7daf8610f9242ab6ab46b394f6fb79cf9533d48051ca7a2f142b8b700a8' to '67e139b7ab1d6335fe99bfb2b7c379d8383df0d9940a72ef0bfbce80e0b6fe80'
    ... done
    Replacing eth eddress from '0x14174f3c9443EdC12685578FE4d165be5f57fBd3' to '0x9D791882D5222b02908584674846a9eaaCe80cE1'
    ... done
    Replacing vega node id from '25794776055552a92e7b27dd8f15563ffb78defe7694d6c4da8bb258daca897c' to '269c4338172e503f734cdfd4962b000a6565e019c40bd34efe5ffb18eccbd9c8'
    ... done
    Replacing tm pub key from '2ze1jT6SxaWUI9yECwYJaPIf1lBSU7myu6wfe4wqnMs=' to 'jUy/ETV5l/d9PAJMt+Wj90GOhm//PVvWAyVNTIKtYuU='
    ... done

    ...
    ...
    ...

    Replacing vega node id from 'f3022974212780ea1196af08fd2e8a9c0d784d0be8e97637bd5e763ac4c219bd' to '77e24a6e2ee1909e39631e6ae53fcf0b0e8b82fc0d649722f3d4670294cd74e6'
    ... done
    Replacing tm pub key from 'Chx00Gr/+/tzwoZVUdMzcIl6O79muzwUIveCfGXaemc=' to 'EQ9nWFxO32K6Q739Ta4WOHla+eeK5V+be05nryW9STY='
    ... done
    Replacing vega pub key from '672552932d651349641fa3181578a2fe98bb5deedfcda0b480d05442a41b76af' to 'bdb1fd4a6a7a7cf1f45ba0c1fd9ee5d542823bf62c45de1d9f4412908eec1b64'
    ... done
    Replacing eth eddress from '0x9211696Be4bE710C83DA8a36e68C25Cc4020E979' to '0xB4369d3d0Da13F817071a4b715196cb5b4f73165'
    ... done
... done
Converting JSON checkpoint to the binary one
... done
================= The `Prepare checkpoint for loading into vegacapsule` stage finished =================


================= Running the `Load checkpoint into the network` stage =================
Looking for checkpoint to load
... checkpoint found
Loading the lnl-workdir/20221021074904-3747329-0c809837e18f59954ccb531eec1dd4a28e249cba7bbbfa174410f6aa8e8b7803 checkpoint into vegacapsule network
... done
================= The `Load checkpoint into the network` stage finished =================
```


### 4. Start the network

```bash
cd .../workspace/system-tests/scripts

make vegacapsule-start-network-only
```

### 5. Copy checkpoints required by `lnl system-tests`

#### a. wait until first checkpoint is produced

```bash
CHECKPOINT_PATH=$(devopsscripts vegacapsule wait-for-checkpoint --checkpoints 1 --timeout 10m --print-last-checkpoint-path-only --search-from-beginning --vegacapsule-path vegacapsule --network-home-path .../workspace/networkdata/testnet --no-secrets)
```

#### b. convert checkpoint from the network into JSON

``` bash
vegatools checkpoint --file "$CHECKPOINT_PATH" --out .../workspace/system-tests/tests/LNL/after_checkpoint_load.json
```


#### c. copy the original mainnet checkpoint

```bash
cp /tmp/checkpoint.json .../workspace/system-tests/tests/LNL/checkpoint-resume.json
```

### 5. Run your tests

#### 1. Standard checkpoint LNL test

```bash
cd .../workspace/system-tests/scripts

export VEGACAPSULE_CONFIG_FILENAME=<WORKSPACE>/system-tests/vegacapsule/capsule_config_mainnet.hcl
export TEST_FUNCTION=test_checkpoint_loaded
export TEST_DIRECTORY=tests/LNL
export MAINNET_TEST_CASE=true

make tests
```

#### 2. Extended LNL test - protocol upgrade

```bash
cd .../workspace/system-tests/scripts

export VEGACAPSULE_CONFIG_FILENAME=<WORKSPACE>/system-tests/vegacapsule/capsule_config_mainnet.hcl
export TEST_FUNCTION=test_extended_lnl
export TEST_DIRECTORY=tests/LNL
export MAINNET_TEST_CASE=true

make tests
```
