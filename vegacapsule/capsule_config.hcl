vega_binary_path         = "vega"
vega_capsule_binary_path = "vegacapsule"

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
    token_passphrase_path = "${network_home_path}/../api-token-passphrase-file"
    template = <<-EOT
Name = "DV"

[API]
  [API.GRPC]
    Hosts = ["127.0.0.1:3022"]
EOT
  }

  pre_start {
    exec_service "toxiproxy" {
      cmd = "${network_home_path}/../toxiproxy"
      args = ["-config", "${network_home_path}/../toxiproxy.json"]
    }

    docker_service "ganache-1" {
      image = "vegaprotocol/ganache:v1.2.4"
      cmd = "ganache-cli"
      args = [
        "--blockTime", "0.5",
        "--chainId", "1440",
        "--networkId", "1441",
        "-h", "0.0.0.0",
        "-p", "8545",
        "-m", "ozone access unlock valid olympic save include omit supply green clown session",
        "--db", "/app/ganache-db",
        "--account_keys_path", "keys.json"
      ]
      resources {
        cpu    = 500
        memory = 1024
        memory_max = 2048
        disk = 1024
      }
      static_port {
        value  =  8545
      }
      auth_soft_fail = true
    }

    docker_service "postgres-1" {
      # Read me for more details: https://github.com/vegaprotocol/docker/tree/main/timescaledb#timescaledb
      image = "vegaprotocol/vegacapsule-timescaledb:2.8.0-pg14-v0.0.1"
      cmd = "postgres"
      args = []

      env = {}
      static_port {
        value = 5532
        to = 5432
      }
      resources {
        cpu = 1000
        // The `memory` parameter is used only to determine if postgresql task can be allocated on the nomad node.
        // It does not determine how much memory can be used when the `memory_max` parameter is present
        memory = 2048
        // The `memory_max` parameter is used to define how much memory can be used by the task before it is killed
        // with the OOM error (ref: https://developer.hashicorp.com/nomad/docs/job-specification/resources#memory_max)
        memory_max = 16000
      }

      volume_mounts = ["${network_home_path}:${network_home_path}"]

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
        "blockchains.ethereumConfig": "{\"network_id\": \"{{ .NetworkID }}\", \"chain_id\": \"{{ .ChainID }}\", \"collateral_bridge_contract\": { \"address\": \"{{.GetEthContractAddr "erc20_bridge_1"}}\" }, \"confirmations\": 1, \"staking_bridge_contract\": { \"address\": \"{{.GetEthContractAddr "staking_bridge"}}\", \"deployment_block_height\": 0}, \"token_vesting_contract\": { \"address\": \"{{.GetEthContractAddr "erc20_vesting"}}\", \"deployment_block_height\": 0 }, \"multisig_control_contract\": { \"address\": \"{{.GetEthContractAddr "MultisigControl"}}\", \"deployment_block_height\": 0 }}",
        "governance.proposal.asset.minClose": "1s",
        "governance.proposal.asset.minEnact": "1s",
        "governance.proposal.asset.requiredParticipation": "0.00000015",
        "governance.proposal.market.minClose": "1s",
        "governance.proposal.market.minEnact": "1s",
        "governance.proposal.market.requiredParticipation": "0.00000015",
        "governance.proposal.updateMarket.minClose": "1s",
        "governance.proposal.updateMarket.minEnact": "1s",
        "governance.proposal.updateMarket.requiredParticipation": "0.00000015",
        "governance.proposal.updateNetParam.minClose": "1s",
        "governance.proposal.updateNetParam.minEnact": "1s",
        "governance.proposal.updateNetParam.requiredParticipation": "0.00000015",
        "market.auction.minimumDuration": "1s",
        "market.fee.factors.infrastructureFee": "0.001",
        "market.fee.factors.makerFee": "0.004",
        "market.liquidity.stakeToCcyVolume": "0.2",
        "market.liquidity.successorLaunchWindowLength": "1s",
        "market.liquidity.targetstake.triggering.ratio": "0",
        "market.liquidity.minimum.probabilityOfTrading.lpOrders": "1e-8",
        "market.liquidity.probabilityOfTrading.tau.scaling": "1",
        "market.liquidityProvision.minLpStakeQuantumMultiple": "1",
        "network.checkpoint.timeElapsedBetweenCheckpoints": "10s",
        "reward.staking.delegation.competitionLevel": "1.1",
        "reward.staking.delegation.delegatorShare": "0.883",
        "reward.staking.delegation.maxPayoutPerParticipant": "0",
        "reward.staking.delegation.minimumValidatorStake": "0",
        "spam.pow.numberOfTxPerBlock": "100",
        "spam.protection.delegation.min.tokens": "1000000000000000000",
        "spam.protection.max.delegations": "3",
        "spam.protection.max.proposals": "3",
        "spam.protection.max.votes": "3",
        "spam.protection.proposal.min.tokens": "1000000000000000000",
        "spam.protection.voting.min.tokens": "1000000000000000000",
        "spam.protection.minMultisigUpdates": "1000000000000000000",
        "spam.protection.max.applyReferralCode":"5",
        "spam.protection.max.batchSize":"15",
        "spam.protection.max.createReferralSet":"3",
        "spam.protection.max.stopOrdersPerMarket":"4",
        "spam.protection.max.updateReferralSet":"3",
        "spam.protection.maxUserTransfersPerEpoch":"20",
        "spam.protection.minimumWithdrawalQuantumMultiple":"10",
        "spam.pow.difficulty": "4",
        "validators.delegation.minAmount": "1000000000000000000",
        "validators.epoch.length": "5s",
        "validators.vote.required": "0.67",
        "reward.staking.delegation.minValidators": "3",
        "reward.staking.delegation.optimalStakeMultiplier": "3.0",
        "reward.staking.delegation.maxPayoutPerEpoch": "7000000000000000000000",
        "reward.staking.delegation.payoutDelay": "24h0m0s",
        "reward.staking.delegation.payoutFraction": "1.0",
        "rewards.activityStreak.benefitTiers",{"tiers": [{"minimum_activity_streak": 1, "reward_multiplier": "1.05", "vesting_multiplier": "1.05"}, {"minimum_activity_streak": 7, "reward_multiplier": "1.10", "vesting_multiplier": "1.10"}, {"minimum_activity_streak": 31, "reward_multiplier": "1.10", "vesting_multiplier": "1.15"}, {"minimum_activity_streak": 365, "reward_multiplier": "1.20", "vesting_multiplier": "1.20"}]},
        "rewards.activityStreak.inactivityLimit": "7",
        "rewards.activityStreak.minQuantumOpenVolume": "100000000000000000000",
        "rewards.activityStreak.minQuantumTradeVolume","100000000000000000000",
        "rewards.marketCreationQuantumMultiple","10000000",
        "rewards.team.minEpochsInTeam","5",
        "rewards.vesting.baseRate","0.01",
        "rewards.vesting.benefitTiers",{"tiers": [{"minimum_quantum_balance": "1000", "reward_multiplier": "1.05"}]}'},
        "rewards.vesting.minimumTransfer","0.01",
        "reward.asset": "{{.GetVegaContractID "VEGA"}}",
        "governance.proposal.asset.maxClose": "8760h0m0s",
        "governance.proposal.asset.maxEnact": "8760h0m0s",
        "governance.proposal.asset.minProposerBalance": "2000000000000000000",
        "governance.proposal.asset.minVoterBalance": "2000000000000000000",
        "governance.proposal.asset.requiredMajority": "0.66",
        "governance.proposal.updateAsset.minClose": "1s",
        "governance.proposal.updateAsset.maxClose": "8760h0m0s",
        "governance.proposal.updateAsset.minEnact": "1s",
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
        "governance.proposal.updateMarket.minProposerEquityLikeShare": "0.66",
        "governance.proposal.updateMarket.requiredMajorityLP": "0.66",
        "governance.proposal.updateNetParam.maxClose": "8760h0m0s",
        "governance.proposal.updateNetParam.maxEnact": "8760h0m0s",
        "governance.proposal.updateNetParam.minProposerBalance": "2000000000000000000",
        "governance.proposal.updateNetParam.minVoterBalance": "2000000000000000000",
        "governance.proposal.updateNetParam.requiredMajority": "0.66",
        "governance.proposal.updateMarket.requiredParticipationLP": "0",
        "governance.proposal.VolumeDiscountProgram.minVoterBalance":"1",
        "governance.proposal.VolumeDiscountProgram.requiredMajority":"0.66",
        "governance.proposal.VolumeDiscountProgram.requiredParticipation":"0.00001",
        "governance.proposal.transfer.minClose": "1s",
        "governance.proposal.transfer.minEnact": "1s",
        "governance.proposal.transfer.requiredParticipation": "0.00000015",
        "governance.proposal.transfer.maxClose": "8760h0m0s",
        "governance.proposal.transfer.maxEnact": "8760h0m0s",
        "governance.proposal.transfer.minProposerBalance": "2000000000000000000",
        "governance.proposal.transfer.minVoterBalance": "2000000000000000000",
        "governance.proposal.transfer.requiredMajority": "0.66",
        "governance.proposal.transfer.maxAmount": "100000000000000000000",
        "governance.proposal.transfer.maxFraction": "1",
        "market.auction.maximumDuration": "168h0m0s",
        "market.liquidity.bondPenaltyParameter": "0.1",
        "market.liquidity.maximumLiquidityFeeFactorLevel": "1",
        "market.liquidity.earlyExitPenalty": "0.1",
        "market.liquidity.sla.nonPerformanceBondPenaltySlope": "2",
        "market.liquidity.sla.nonPerformanceBondPenaltyMax": "0.5",
        "market.liquidity.stakeToCcyVolume": "1",
        "market.liquidityProvision.shapes.maxSize": "10",
        "market.liquidity.providersFeeCalculationTimeStep": "1s",
        "market.margin.scalingFactors": "{\"search_level\": 1.1, \"initial_margin\": 1.2, \"collateral_release\": 1.4}",
        "market.stake.target.scalingFactor": "5",
        "market.stake.target.timeWindow": "10s",
        "market.value.windowLength": "60s",
        "market.monitor.price.defaultParameters":  "{"triggers": []}",
        "network.validators.tendermint.number": "5",
        "network.validators.multisig.numberOfSigners": "5",
        "network.validators.ersatz.multipleOfTendermintValidators":"0.6",
        "network.validators.ersatz.rewardFactor": "0.5",
        "network.validators.incumbentBonus": "1",
        "network.validators.minimumEthereumEventsForNewValidator":"0",
        "network.markPriceUpdateMaximumFrequency": "0s",
        "network.floatingPointUpdates.delay": "5m",
        "network.transaction.defaultgas": "1",
        "network.transactions.maxgasperblock":"500000",
        "network.transactions.minBlockCapacity": "32",
        "snapshot.interval.length": "22",
        "governance.proposal.freeform.minClose": "1s",
        "governance.proposal.freeform.requiredParticipation": "0.00000015",
        "governance.proposal.freeform.maxClose": "8760h0m0s",
        "governance.proposal.freeform.minProposerBalance":"1",
        "governance.proposal.freeform.minVoterBalance": "1",
        "governance.proposal.freeform.requiredMajority": "0.66",
        "limits.assets.proposeEnabledFrom": "2021-12-17T14:34:26Z",
        "limits.markets.proposeEnabledFrom": "2021-12-17T14:34:26Z",
        "limits.markets.proposeSpotEnabled": "1",
        "limits.markets.maxPeggedOrders": "1500",
        "ethereum.oracles.enabled": "1",
        "limits.markets.proposePerpetualEnabled": "1",
        "governance.proposal.referralProgram.maxClose": "8760h0m0s",
        "governance.proposal.referralProgram.maxEnact": "8760h0m0s",
        "governance.proposal.referralProgram.minClose": "1s",
        "governance.proposal.referralProgram.minEnact": "1s",
        "governance.proposal.referralProgram.minVoterBalance": "1",
        "governance.proposal.referralProgram.requiredMajority": "0.66",
        "governance.proposal.referralProgram.requiredParticipation": "0.00000015",
        "governance.proposal.referralProgram.minProposerBalance": "1",
        "referralProgram.maxPartyNotionalVolumeByQuantumPerEpoch": "1000000",
        "referralProgram.maxReferralDiscountFactor": "1",
        "referralProgram.maxReferralRewardFactor": "1",
        "referralProgram.maxReferralRewardProportion": "0.5",
        "referralProgram.maxReferralTiers": "10",
        "referralProgram.minStakedVegaTokens": "1000000000000000000",
        "governance.proposal.VolumeDiscountProgram.minClose": "1s",
      	"governance.proposal.VolumeDiscountProgram.minEnact": "1s",
        "governance.proposal.VolumeDiscountProgram.maxClose": "8760h0m0s",
        "governance.proposal.VolumeDiscountProgram.maxEnact": "8760h0m0s",
        "governance.proposal.VolumeDiscountProgram.minProposerBalance": "1",
        "governance.proposal.VolumeDiscountProgram.minVoterBalance": "1",
        "governance.proposal.VolumeDiscountProgram.requiredMajority": "0.66",
        "governance.proposal.VolumeDiscountProgram.requiredParticipation": "0.00001",
      	"spam.protection.applyReferral.min.funds": "1000",
      	"spam.protection.balanceSnapshotFrequency": "1s"
        "spam.pow.hashFunction":"sha3_24_rounds",
        "spam.pow.increaseDifficulty":"0",
        "spam.pow.numberOfPastBlocks": "100",
        "transfer.fee.factor":"0.001",
        "transfer.minTransferQuantumMultiple":"0.1",
        "validator.performance.scaling.factor":"0",
        "volumeDiscountProgram.maxBenefitTiers":"10",
        "volumeDiscountProgram.maxVolumeDiscountFactor":"1",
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
      SocketPath = "{{.NodeHomeDir}}/vega.sock"
      Enabled = true

[API]
  	Level = "Info"
	Port = 3{{ printf "%02d" .NodeNumber }}2
	[API.REST]
			Port = 3{{ printf "%02d" .NodeNumber }}3

[Blockchain]
  	Level = "Info"
	[Blockchain.Tendermint]
    	Level = "Info"
		RPCAddr = "tcp://127.0.0.1:26{{ printf "%02d" (add .NodeNumber 60) }}7"
	[Blockchain.Null]
    	Level = "Info"
		Port = 3{{ printf "%02d" (add .NodeNumber 10) }}1

[Collateral]
    Level = "Info"

[CoreAPI]
    LogLevel = "Info"

[Execution]
    Level = "Info"
    [Execution.Matching]
        Level = "Info"
	[Execution.Risk]
        Level = "Info"
    [Execution.Position]
        Level = "Info"
    [Execution.Settlement]
        Level = "Info"
    [Execution.Fee]
        Level = "Info"
    [Execution.Liquidity]
        Level = "Info"

[Oracles]
    Level = "Info"

[Time]
    Level = "Info"

[Epoch]
    Level = "Info"

[Monitoring]
    Level = "Info"

[Metrics]
    Level = "Info"
    Timeout = "5s"
    Port = 2{{ printf "%02d" (add .NodeNumber 10) }}2
    Path = "/metrics"
    Enabled = true

[Governance]
    Level = "Info"

[Assets]
    Level = "Info"

[Notary]
    Level = "Info"

[EvtForward]
    Level = "Info"
	RetryRate = "500ms"
	{{if .FaucetPublicKey}}
	BlockchainQueueAllowlist = ["{{ .FaucetPublicKey }}"]
	{{end}}
    [EvtForward.Ethereum]
        Level = "Info"
        PollEventRetryDuration = "500ms"
    [EvtForward.EthCall] 
        Level = "Info"
        PollEvery = "1s"
[Genesis]
    Level = "Info"

[Validators]
    Level = "Info"

[Banking]
    Level = "Info"

[Stats]
    Level = "Info"

[NetworkParameters]
    Level = "Info"

[Limits]
    Level = "Info"

[Checkpoint]
    Level = "Info"

[Staking]
    Level = "Info"

[Ethereum]
  RPCEndpoint = "{{.ETHEndpoint}}"
  RetryDelay = "500ms"

[NodeWallet]
    Level = "Info"
    [NodeWallet.ETH]
        Level = "Info"

[Processor]
    Level = "Info"
	[Processor.Ratelimit]
		Requests = 10000
		PerNBlocks = 1

[Broker]
    Level = "Info"

[Rewards]
    Level = "Info"

[Delegation]
    Level = "Info"

[Spam]
    Level = "Info"

[Snapshot]
    Level = "Info"
    KeepRecent = 10


[StateVar]
    Level = "Info"
EOT

// ============================
// ==== Tendermint Config =====
// ============================

	  tendermint = <<-EOT
log_level = "info"

proxy_app = "tcp://127.0.0.1:26{{ printf "%02d" (add .NodeNumber 60) }}8"
moniker = "{{.TendermintNodePrefix}}-{{.NodeNumber}}"

[rpc]
  laddr = "tcp://0.0.0.0:26{{ printf "%02d" (add .NodeNumber 60) }}7"
  unsafe = true

[p2p]
  laddr = "tcp://0.0.0.0:26{{ printf "%02d" (add .NodeNumber 60) }}6"
  addr_book_strict = false
  max_packet_msg_payload_size = 4096
  pex = false
  allow_duplicate_ip = true

  persistent_peers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  {{- $peer.ID}}@127.0.0.1:26{{ printf "%02d" (add $peer.Index 60) }}6
  {{- end -}}"


[mempool]
  size = 10000
  cache_size = 20000

[consensus]
  skip_timeout_commit = true
  timeout_prevote = "0s"  # The above setting skips this, but tendermint still uses it when nodes fail to propose.
  timeout_precommit = "0s"  # We also hit this in that case
  create_empty_blocks_interval = "500ms"
  timeout_propose = "500ms"

[statesync]
  enable = false
  discovery_time = "5s"
  rpc_servers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  127.0.0.1:26{{ printf "%02d" (add $peer.Index 60) }}7
  {{- end -}}"
EOT
    }
  }

  node_set "full" {
    count = 1
    mode = "full"
    use_data_node = true

    pre_start_probe {
      postgres {
        connection = "user=vega dbname=vega{{ .NodeNumber }} password=vega port=5532 sslmode=disable"
        query = "select 10 + 10"
      }
    }

    config_templates {

// ============================
// ===== VegaNode Config ======
// ============================

      vega = <<-EOT
[Admin]
    [Admin.Server]
      SocketPath = "{{.NodeHomeDir}}/vega.sock"
      Enabled = true

[API]
	Level = "Info"
	Port = 3{{ printf "%02d" .NodeNumber }}2
	[API.REST]
			Port = 3{{ printf "%02d" .NodeNumber }}3

[Blockchain]
	Level = "Info"
	[Blockchain.Tendermint]
		Level = "Info"
		RPCAddr = "tcp://127.0.0.1:26{{ printf "%02d" (add .NodeNumber 60) }}7"
	[Blockchain.Null]
		Level = "Info"
		Port = 3{{ printf "%02d" (add .NodeNumber 10) }}1

[Collateral]
		Level = "Info"

[CoreAPI]
	LogLevel = "Info"

[Execution]
	Level = "Info"
	[Execution.Matching]
		Level = "Info"
	[Execution.Risk]
		Level = "Info"
	[Execution.Position]
		Level = "Info"
		LogPositionUpdate = true
	[Execution.Settlement]
		Level = "Info"
	[Execution.Fee]
		Level = "Info"
	[Execution.Liquidity]
		Level = "Info"

[EvtForward]
	Level = "Info"
	RetryRate = "500ms"
	[EvtForward.Ethereum]
		Level = "Info"
		PollEventRetryDuration = "500ms"
[Ethereum]
  RPCEndpoint = "{{.ETHEndpoint}}"
  RetryDelay = "500ms"

[NodeWallet]
		Level = "Info"
	[NodeWallet.ETH]
		Level = "Info"

[Processor]
	Level = "Info"
	[Processor.Ratelimit]
		Requests = 10000
		PerNBlocks = 1

[Oracles]
	Level = "Info"

[Time]
	Level = "Info"

[Epoch]
	Level = "Info"

[Monitoring]
	Level = "Info"

[Metrics]
	Level = "Info"
	Timeout = "5s"
	Port = 2{{ printf "%02d" (add .NodeNumber 10) }}2
	Path = "/metrics"
	Enabled = true


[Governance]
	Level = "Info"
[Assets]
	Level = "Info"

[Notary]
	Level = "Info"

[Genesis]
	Level = "Info"

[Validators]
	Level = "Info"

[Banking]
	Level = "Info"

[Stats]
	Level = "Info"

[NetworkParameters]
	Level = "Info"

[Limits]
	Level = "Info"

[Checkpoint]
	Level = "Info"

[Staking]
	Level = "Info"

[Broker]
	Level = "Info"
	[Broker.Socket]
		Port = 3{{ printf "%02d" .NodeNumber }}5
		Enabled = true
		DialTimeout = "5m0s"
		DialRetryInterval = "5s"
		SocketQueueTimeout = "3s"
		MaxSendTimeouts = 10
	[Broker.File]
		Enabled = true
		File = "{{.NodeHomeDir}}/eventlog.evt"

[Rewards]
	Level = "Info"

[Delegation]
	Level = "Info"

[Spam]
	Level = "Info"

[Snapshot]
	Level = "Info"
	KeepRecent = 10

[StateVar]
	Level = "Info"

[Pprof]
	Level = "Info"
EOT

// ============================
// ===== DataNode Config ======
// ============================
      data_node_file = "./net_configs/data_node_full_multi_db.tmpl"

// ============================
// ==== Tendermint Config =====
// ============================

	  tendermint = <<-EOT
log_level = "info"

proxy_app = "tcp://127.0.0.1:26{{ printf "%02d" (add .NodeNumber 60) }}8"
moniker = "{{.TendermintNodePrefix}}-{{.NodeNumber}}"

[rpc]
  laddr = "tcp://0.0.0.0:26{{ printf "%02d" (add .NodeNumber 60) }}7"
  unsafe = true

[p2p]
  laddr = "tcp://0.0.0.0:26{{ printf "%02d" (add .NodeNumber 60) }}6"
  addr_book_strict = false
  max_packet_msg_payload_size = 4096
  pex = false
  allow_duplicate_ip = true
  persistent_peers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  {{- $peer.ID}}@127.0.0.1:26{{ printf "%02d" (add $peer.Index 60) }}6
  {{- end -}}"

[mempool]
  size = 10000
  cache_size = 20000

[consensus]
  skip_timeout_commit = true
  timeout_prevote = "0s"  # The above setting skips this, but tendermint still uses it when nodes fail to propose.
  timeout_precommit = "0s"  # We also hit this in that case
  create_empty_blocks_interval = "500ms"
  timeout_propose = "500ms"

[statesync]
  enable = false
  rpc_servers = "{{- range $i, $peer := .NodePeers -}}
	  {{- if ne $i 0 }},{{end -}}
	  127.0.0.1:26{{ printf "%02d" (add $peer.Index 60) }}7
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
