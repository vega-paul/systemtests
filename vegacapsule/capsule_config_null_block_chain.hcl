vega_binary_path = "vega"

network "vega-nullchain" {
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
    Hosts = ["127.0.0.1:3002"]
EOT
  }

  pre_start {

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
        memory = 3072
        // The `memory_max` parameter is used to define how much memory can be used by the task before it is killed
        // with the OOM error (ref: https://developer.hashicorp.com/nomad/docs/job-specification/resources#memory_max)
        memory_max = 16000
      }

      volume_mounts = ["${network_home_path}:${network_home_path}"]

      auth_soft_fail = true
    }


  }

  genesis_template_file = "./net_configs/genesis.tmpl"

  node_set "validators" {
    count = 1
    mode = "validator"

    use_data_node = true

    pre_start_probe {
      postgres {
        connection = "user=vega dbname=vega{{ .NodeNumber }} password=vega port=5532 sslmode=disable"
        query = "select 10 + 10"
      }
    }

    node_wallet_pass = "n0d3w4ll3t-p4ssphr4e3"
    vega_wallet_pass = "w4ll3t-p4ssphr4e3"
    ethereum_wallet_pass = "ch41nw4ll3t-3th3r3um-p4ssphr4e3"

    config_templates {
		vega_file = "./net_configs/vega_validator_nullchain.tmpl"
		tendermint = ""
    data_node_file = "./net_configs/data_node_full_multi_db.tmpl"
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
