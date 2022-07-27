vega_binary_path         = "./vega"
vega_capsule_binary_path = "./vegacapsule"
prefix                   = "st-local"
node_dir_prefix          = "node"
tendermint_node_prefix   = "tendermint"
vega_node_prefix         = "vega"
data_node_prefix         = "data"
wallet_prefix            = "wallet"
faucet_prefix            = "faucet"

network "testnet" {
	ethereum {
    chain_id   = "1440"
    network_id = "1441"
    endpoint   = "http://127.0.0.1:8545/"
  }

  faucet "faucet-1" {
      wallet_pass = "f4uc3tw4ll3t-v3g4-p4ssphr4e3"

      template = <<-EOT
[Node]
  Port = 3002
  IP = "127.0.0.1"
EOT
  }

  wallet "wallet-1" {
    binary = "./vegawallet"

    template = <<-EOT
Name = "DV"
Level = "debug"
TokenExpiry = "168h0m0s"
Port = 1789
Host = "0.0.0.0"

[API]
  [API.GRPC]
    Hosts = ["127.0.0.1:3002"]
    Retries = 5
EOT
  }

  pre_start {
    docker_service "ganache-1" {
      image = "vegaprotocol/ganache:v1.2.2"
      cmd = "ganache-cli"
      args = [
        "--blockTime", "1",
        "--chainId", "1440",
        "--networkId", "1441",
        "-h", "0.0.0.0",
        "-p", "8545",
        "-m", "ozone access unlock valid olympic save include omit supply green clown session",
        "--db", "/app/ganache-db",
        "--account_keys_path", "keys.json"
      ]
      static_port {
        value  =  8545
      }
      auth_soft_fail = true
    }
    docker_service "postgres-1" {
      image = "timescale/timescaledb:2.6.0-pg14"
      cmd = "postgres"
      args = []
      env = {
        POSTGRES_USER="vega"
        POSTGRES_PASSWORD="vega"
        POSTGRES_DB="vega"
      }
      static_port {
        value = 5232
        to = 5432
      }
      auth_soft_fail = true
    }
  }

  genesis_template = <<EOH
{
	"app_state": {
	  "assets": {
		"{{.GetVegaContractID "VEGA"}}": {
			"min_lp_stake": "1",
			"decimals": 18,
			"name": "Vega",
			"symbol": "VEGA",
			"total_supply": "64999723000000000000000000",
			"source": {
				"erc20": {
				"contract_address": "{{.GetEthContractAddr "VEGA"}}"
				}
			}
		}
	  },
	  "network": {
		"ReplayAttackThreshold": 30
	  },
	  "network_parameters": {
		"blockchains.ethereumConfig": "{\"network_id\": \"{{ .NetworkID }}\", \"chain_id\": \"{{ .ChainID }}\", \"collateral_bridge_contract\": { \"address\": \"{{.GetEthContractAddr "erc20_bridge_1"}}\" }, \"confirmations\": 3, \"staking_bridge_contract\": { \"address\": \"{{.GetEthContractAddr "staking_bridge"}}\", \"deployment_block_height\": 0}, \"token_vesting_contract\": { \"address\": \"{{.GetEthContractAddr "erc20_vesting"}}\", \"deployment_block_height\": 0 }, \"multisig_control_contract\": { \"address\": \"{{.GetEthContractAddr "MultisigControl"}}\", \"deployment_block_height\": 0 }}",
		"governance.proposal.asset.minClose": "5s",
		"governance.proposal.asset.minEnact": "5s",
		"governance.proposal.asset.requiredParticipation": "0.00000015",
		"governance.proposal.market.minClose": "5s",
		"governance.proposal.market.minEnact": "5s",
		"governance.proposal.market.requiredParticipation": "0.00000015",
		"governance.proposal.updateMarket.minClose": "5s",
		"governance.proposal.updateMarket.minEnact": "5s",
		"governance.proposal.updateMarket.requiredParticipation": "0.00000015",
		"governance.proposal.updateNetParam.minClose": "5s",
		"governance.proposal.updateNetParam.minEnact": "5s",
		"governance.proposal.updateNetParam.requiredParticipation": "0.00000015",
		"market.auction.minimumDuration": "1s",
		"market.fee.factors.infrastructureFee": "0.001",
		"market.fee.factors.makerFee": "0.004",
		"market.monitor.price.updateFrequency": "4s",
		"market.liquidity.stakeToCcySiskas": "0.2",
		"market.liquidity.targetstake.triggering.ratio": "0",
		"network.checkpoint.timeElapsedBetweenCheckpoints": "10s",
		"reward.staking.delegation.competitionLevel": "1.1",
		"reward.staking.delegation.delegatorShare": "0.883",
		"reward.staking.delegation.maxPayoutPerParticipant": "0",
		"reward.staking.delegation.minimumValidatorStake": "0",
		"reward.staking.delegation.payoutDelay": "0s",
		"reward.staking.delegation.payoutFraction": ".1",
		"spam.pow.difficulty": "4",
      	"spam.pow.numberOfTxPerBlock": "100",
		"spam.protection.delegation.min.tokens": "1000000000000000000",
		"spam.protection.max.delegations": "3",
		"spam.protection.max.proposals": "3",
		"spam.protection.max.votes": "3",
		"spam.protection.proposal.min.tokens": "1000000000000000000",
		"spam.protection.voting.min.tokens": "1000000000000000000",
        "spam.pow.difficulty": "4",
        "spam.pow.numberOfTxPerBlock": "100",
		"validators.delegation.minAmount": "1000000000000000000",
		"validators.epoch.length": "5s",
		"validators.vote.required": "0.67",
		"reward.staking.delegation.minValidators": "3",
		"reward.staking.delegation.optimalStakeMultiplier": "3.0",
		"reward.asset": "{{.GetVegaContractID "VEGA"}}",
		"governance.proposal.asset.maxClose": "8760h0m0s",
		"governance.proposal.asset.maxEnact": "8760h0m0s",
		"governance.proposal.asset.minProposerBalance": "2000000000000000000",
		"governance.proposal.asset.minVoterBalance": "2000000000000000000",
		"governance.proposal.asset.requiredMajority": "0.66",
		"governance.proposal.updateAsset.minClose": "5s",
		"governance.proposal.updateAsset.maxClose": "8760h0m0s",
		"governance.proposal.updateAsset.minEnact": "5s",
		"governance.proposal.updateAsset.maxEnact": "8760h0m0s",
		"governance.proposal.updateAsset.requiredParticipation": "0.00000015",
		"governance.proposal.updateAsset.requiredMajority": "0.66",
		"governance.proposal.updateAsset.minProposerBalance": "2000000000000000000",
		"governance.proposal.updateAsset.minVoterBalance":  "2000000000000000000",
		"governance.proposal.market.maxClose": "8760h0m0s",
		"governance.proposal.market.maxEnact": "8760h0m0s",
		"governance.proposal.market.minProposerBalance": "2000000000000000000",
		"governance.proposal.market.minVoterBalance": "2000000000000000000",
		"governance.proposal.market.requiredMajority": "0.66",
		"governance.proposal.updateMarket.maxClose": "8760h0m0s",
		"governance.proposal.updateMarket.maxEnact": "8760h0m0s",
		"governance.proposal.updateMarket.minProposerBalance": "2000000000000000000",
		"governance.proposal.updateMarket.minVoterBalance": "2000000000000000000",
		"governance.proposal.updateMarket.requiredMajority": "0.66",
		"governance.proposal.updateNetParam.maxClose": "8760h0m0s",
		"governance.proposal.updateNetParam.maxEnact": "8760h0m0s",
		"governance.proposal.updateNetParam.minProposerBalance": "2000000000000000000",
		"governance.proposal.updateNetParam.minVoterBalance": "2000000000000000000",
		"governance.proposal.updateNetParam.requiredMajority": "0.66",
		"market.auction.maximumDuration": "168h0m0s",
		"market.liquidity.bondPenaltyParameter": "0.1",
		"market.liquidity.maximumLiquidityFeeFactorLevel": "0.3",
		"market.liquidityProvision.shapes.maxSize": "10",
		"market.margin.scalingFactors": "{\"search_level\": 1.1, \"initial_margin\": 1.2, \"collateral_release\": 1.4}",
		"market.stake.target.scalingFactor": "5",
		"market.stake.target.timeWindow": "10s",
		"market.value.windowLength": "60s",
		"network.checkpoint.networkEndOfLifeDate": "2021-12-15T17:00:00Z",
		"network.validators.tendermint.number": "30",
		"snapshot.interval.length": "12",
		"governance.proposal.freeform.minClose": "5s",
		"governance.proposal.freeform.requiredParticipation": "0.0000000000000000000000000015",
        "limits.assets.proposeEnabledFrom": "2021-12-17T14:34:26Z",
        "limits.markets.proposeEnabledFrom": "2021-12-17T14:34:26Z"
	  },
	  "network_limits": {
		"propose_asset_enabled": true,
		"propose_market_enabled": true
	  }
	},
	"consensus_params": {
		"block": {
			"time_iota_ms": "1"
		},
          	"evidence": {
			"max_age_num_blocks": "10",
			"max_age_duration": "10",
			"max_bytes": "1048576"
		}
	}
}
  EOH

  node_set "validators" {
    count = 2
    mode = "validator"

    pre_generate {
      nomad_job "clef" {
        job_template_file = "./clef.tmpl"
      }
    }

    clef_wallet {
      ethereum_account_addresses = ["0x6fddbbaa5bc0d53d91d05157c05d86864993cd16","0x3168b80d6efc229a635aa0401600074bb40257c4"]
      clef_rpc_address = "http://localhost:855{{ .NodeNumber }}"
    }

    node_wallet_pass = "n0d3w4ll3t-p4ssphr4e3"
    vega_wallet_pass = "w4ll3t-p4ssphr4e3"
    ethereum_wallet_pass = "ch41nw4ll3t-3th3r3um-p4ssphr4e3"

    config_templates {

// ============================
// ===== VegaNode Config ======
// ============================

      vega = <<-EOT
[Admin]
    [Admin.Server]
      SocketPath = "/tmp/vega-{{.NodeNumber}}.sock"
      Enabled = true

[API]
  	Level = "Debug"
	Port = 30{{.NodeNumber}}2
	[API.REST]
			Port = 30{{.NodeNumber}}3

[Blockchain]
  	Level = "Debug"
	[Blockchain.Tendermint]
    	Level = "Info"
		RPCAddr = "tcp://127.0.0.1:266{{.NodeNumber}}7"
	[Blockchain.Null]
    	Level = "Debug"
		Port = 31{{.NodeNumber}}1

[Collateral]
    Level = "Debug"

[CoreAPI]
    LogLevel = "Debug"

[Execution]
    Level = "Debug"
    [Execution.Matching]
        Level = "Debug"
	[Execution.Risk]
        Level = "Debug"
    [Execution.Position]
        Level = "Debug"
    [Execution.Settlement]
        Level = "Debug"
    [Execution.Fee]
        Level = "Debug"
    [Execution.Liquidity]
        Level = "Debug"

[Oracles]
    Level = "Debug"

[Time]
    Level = "Debug"

[Epoch]
    Level = "Debug"

[Monitoring]
    Level = "Debug"

[Metrics]
    Level = "Debug"

[Governance]
    Level = "Debug"

[Assets]
    Level = "Debug"

[Notary]
    Level = "Debug"

[EvtForward]
    Level = "Debug"
	RetryRate = "1s"
	{{if .FaucetPublicKey}}
	BlockchainQueueAllowlist = ["{{ .FaucetPublicKey }}"]
	{{end}}
    [EvtForward.Ethereum]
        Level = "Debug"
[Genesis]
    Level = "Debug"

[Validators]
    Level = "Debug"

[Banking]
    Level = "Debug"

[Stats]
    Level = "Debug"

[NetworkParameters]
    Level = "Debug"

[Limits]
    Level = "Debug"

[Checkpoint]
    Level = "Debug"

[Staking]
    Level = "Debug"

[Ethereum]
  RPCEndpoint = "{{.ETHEndpoint}}"

[NodeWallet]
    Level = "Debug"
    [NodeWallet.ETH]
        Level = "Debug"
        Address = "{{.ETHEndpoint}}"
		ClefAddress = "http://127.0.0.1:855{{ .NodeNumber }}"

[Processor]
    Level = "Debug"
	[Processor.Ratelimit]
		Requests = 10000
		PerNBlocks = 1

[Broker]
    Level = "Debug"

[Rewards]
    Level = "Debug"

[Delegation]
    Level = "Debug"

[Spam]
    Level = "Debug"

[Snapshot]
    Level = "Debug"
    KeepRecent = 10000


[StateVar]
    Level = "Debug"
EOT

// ============================
// ==== Tendermint Config =====
// ============================

	  tendermint = <<-EOT
log_level = "info"

proxy_app = "tcp://127.0.0.1:266{{.NodeNumber}}8"
moniker = "{{.Prefix}}-{{.TendermintNodePrefix}}"

[rpc]
  laddr = "tcp://0.0.0.0:266{{.NodeNumber}}7"
  unsafe = true

[p2p]
  laddr = "tcp://0.0.0.0:266{{.NodeNumber}}6"
  addr_book_strict = false
  max_packet_msg_payload_size = 4096
  pex = false
  allow_duplicate_ip = true

  persistent_peers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  {{- $peer.ID}}@127.0.0.1:266{{$peer.Index}}6
  {{- end -}}"


[mempool]
  size = 10000
  cache_size = 20000

[consensus]
  skip_timeout_commit = true

[statesync]
  enable = false
  discovery_time = "5s"
  rpc_servers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  127.0.0.1:266{{$peer.Index}}7
  {{- end -}}"
EOT
    }
  }

  node_set "full" {
    count = 1
    mode = "full"
	  data_node_binary = "./data-node"

    config_templates {

// ============================
// ===== VegaNode Config ======
// ============================

      vega = <<-EOT
[Admin]
    [Admin.Server]
      SocketPath = "/tmp/vega-{{.NodeNumber}}.sock"
      Enabled = true

[API]
	Level = "Debug"
	Port = 30{{.NodeNumber}}2
	[API.REST]
			Port = 30{{.NodeNumber}}3

[Blockchain]
	Level = "Debug"
	[Blockchain.Tendermint]
		Level = "Info"
		RPCAddr = "tcp://127.0.0.1:266{{.NodeNumber}}7"
	[Blockchain.Null]
		Level = "Debug"
		Port = 31{{.NodeNumber}}1

[Collateral]
		Level = "Debug"

[CoreAPI]
	LogLevel = "Debug"

[Execution]
	Level = "Debug"
	[Execution.Matching]
		Level = "Debug"
	[Execution.Risk]
		Level = "Debug"
	[Execution.Position]
		Level = "Debug"
		LogPositionUpdate = true
	[Execution.Settlement]
		Level = "Debug"
	[Execution.Fee]
		Level = "Debug"
	[Execution.Liquidity]
		Level = "Debug"

[EvtForward]
	Level = "Debug"
	RetryRate = "1s"
	[EvtForward.Ethereum]
		Level = "Debug"
[Ethereum]
  RPCEndpoint = "{{.ETHEndpoint}}"

[NodeWallet]
		Level = "Debug"
	[NodeWallet.ETH]
		Level = "Debug"

[Processor]
	Level = "Debug"
	[Processor.Ratelimit]
		Requests = 10000
		PerNBlocks = 1

[Oracles]
	Level = "Debug"

[Time]
	Level = "Debug"

[Epoch]
	Level = "Debug"

[Monitoring]
	Level = "Debug"

[Metrics]
	Level = "Debug"

[Governance]
	Level = "Debug"
[Assets]
	Level = "Debug"

[Notary]
	Level = "Debug"

[Genesis]
	Level = "Debug"

[Validators]
	Level = "Debug"

[Banking]
	Level = "Debug"

[Stats]
	Level = "Debug"

[NetworkParameters]
	Level = "Debug"

[Limits]
	Level = "Debug"

[Checkpoint]
	Level = "Debug"

[Staking]
	Level = "Debug"

[Broker]
	Level = "Debug"
	[Broker.Socket]
		Port = 30{{.NodeNumber}}5
		Enabled = true
	[Broker.File]
		Enabled = true
		File = "{{.NodeHomeDir}}/eventlog.evt"

[Rewards]
	Level = "Debug"

[Delegation]
	Level = "Debug"

[Spam]
	Level = "Debug"

[Snapshot]
	Level = "Debug"
	KeepRecent = 10000

[StateVar]
	Level = "Debug"

[Pprof]
	Level = "Debug"
EOT

// ============================
// ===== DataNode Config ======
// ============================

      data_node = <<-EOT

GatewayEnabled = true
[SQLStore]
  Enabled = true
  [SQLStore.ConnectionConfig]
    Port = 5{{.NodeNumber}}32
    UseTransactions = true

[API]
  Level = "Info"
  Port = 30{{.NodeNumber}}7
  CoreNodeGRPCPort = 30{{.NodeNumber}}2

[Pprof]
  Level = "Info"
  Enabled = true
  Port = 6{{.NodeNumber}}60
  ProfilesDir = "{{.NodeHomeDir}}"

[Gateway]
  Level = "Info"
  [Gateway.Node]
    Port = 30{{.NodeNumber}}7
  [Gateway.GraphQL]
    Port = 30{{.NodeNumber}}8
  [Gateway.REST]
    Port = 30{{.NodeNumber}}9

[Metrics]
  Level = "Info"
  Timeout = "5s"
  Port = 21{{.NodeNumber}}2
  Enabled = false
[Broker]
  Level = "Info"
  UseEventFile = false
  PanicOnError = false
  [Broker.SocketConfig]
    Port = 30{{.NodeNumber}}5

EOT

// ============================
// ==== Tendermint Config =====
// ============================

	  tendermint = <<-EOT
log_level = "info"

proxy_app = "tcp://127.0.0.1:266{{.NodeNumber}}8"
moniker = "{{.Prefix}}-{{.TendermintNodePrefix}}"

[rpc]
  laddr = "tcp://0.0.0.0:266{{.NodeNumber}}7"
  unsafe = true

[p2p]
  laddr = "tcp://0.0.0.0:266{{.NodeNumber}}6"
  addr_book_strict = false
  max_packet_msg_payload_size = 4096
  pex = false
  allow_duplicate_ip = true
  persistent_peers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  {{- $peer.ID}}@127.0.0.1:266{{$peer.Index}}6
  {{- end -}}"

[mempool]
  size = 10000
  cache_size = 20000

[consensus]
  skip_timeout_commit = true

[statesync]
  enable = false
  rpc_servers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  127.0.0.1:266{{$peer.Index}}7
  {{- end -}}"
EOT
    }
  }

  smart_contracts_addresses = <<-EOT
{
  "addr0": {
    "priv": "a37f4c2a678aefb5037bf415a826df1540b330b7e471aa54184877ba901b9ef0",
    "pub": "0xEe7D375bcB50C26d52E1A4a472D8822A2A22d94F"
  },
  "MultisigControl": {
    "Ethereum": "0xdEcdA30fd3449718304eA201A8f220eBdE25dd1E"
  },
  "ERC20_Asset_Pool": {
    "Ethereum": "0xAa1eDb6C25e6B5ff2c8EdAf68757Ae557178E6eE"
  },
  "erc20_bridge_1": {
    "Ethereum": "0x9708FF7510D4A7B9541e1699d15b53Ecb1AFDc54"
  },
  "erc20_bridge_2": {
    "Ethereum": "0x29e1eA1cfb78f7c34802C90198Cc24aDcBBE4AD0"
  },
  "tBTC": {
    "Ethereum": "0xb63D135B0a6854EEb765d69ca36210cC70BECAE0",
    "Vega": "0x5cfa87844724df6069b94e4c8a6f03af21907d7bc251593d08e4251043ee9f7c"
  },
  "tDAI": {
    "Ethereum": "0x879B84eCA313D62CE4e5ED717939B42cBa9e53cb",
    "Vega": "0x6d9d35f657589e40ddfb448b7ad4a7463b66efb307527fedd2aa7df1bbd5ea61"
  },
  "tEURO": {
    "Ethereum": "0x7ccE194dAEf2A4e5C23C78C9330D4c907eCA6980",
    "Vega": "0x8b52d4a3a4b0ffe733cddbc2b67be273816cfeb6ca4c8b339bac03ffba08e4e4"
  },
  "tUSDC": {
    "Ethereum": "0x1b8a1B6CBE5c93609b46D1829Cc7f3Cb8eeE23a0",
    "Vega": "0x993ed98f4f770d91a796faab1738551193ba45c62341d20597df70fea6704ede"
  },
  "VEGA": {
    "Ethereum": "0x67175Da1D5e966e40D11c4B2519392B2058373de",
    "Vega": "0xb4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"
  },
  "VEGAv1": {
    "Ethereum": "0x8fa21D653C1bF17741055f00dD55663Bc52a8362",
    "Vega": "0xc1607f28ec1d0a0b36842c8327101b18de2c5f172585870912f5959145a9176c"
  },
  "erc20_vesting": {
    "Ethereum": "0xF41bD86d462D36b997C0bbb4D97a0a3382f205B7"
  },
  "staking_bridge": {
    "Ethereum": "0x9135f5afd6F055e731bca2348429482eE614CFfA"
  }
}
EOT
}
