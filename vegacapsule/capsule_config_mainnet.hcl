vega_binary_path         = "vega"
vega_capsule_binary_path = "vegacapsule"

network "vega-mainnet" {
  ethereum {
    chain_id   = "1"
    network_id = "1"
    endpoint   = "https://mainnet.infura.io/v3/63f0f9cb9e6d4c67aeb84d3a2134e719"

    # We have Rate limit for infura. The limit is per key, if it is failing in debugging, you can swap API keys with the one below
    # endpoint = "https://mainnet.infura.io/v3/68383ed758074388a0a3785821e13d90"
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
    docker_service "postgres-1" {
      image = "timescale/timescaledb:2.7.1-pg14"
      cmd = "postgres"
      args = []
      env = {
        POSTGRES_USER="vega"
        POSTGRES_PASSWORD="vega"
        POSTGRES_DB="vega"
      }
      static_port {
        value = 5532
        to = 5432
      }
      resources {
        cpu = 1000
        memory = 2048
      }
      
      volume_mounts = ["${network_home_path}:${network_home_path}"]
      auth_soft_fail = true
    }
  }

  genesis_template_file = "./net_configs/mainnet/genesis.json"

  node_set "validators" {
    count = 13
    mode = "validator"

    visor_binary = "visor"
    node_wallet_pass = "n0d3w4ll3t-p4ssphr4e3"
    vega_wallet_pass = "w4ll3t-p4ssphr4e3"
    ethereum_wallet_pass = "ch41nw4ll3t-3th3r3um-p4ssphr4e3"

    config_templates {
      vega_file = "./net_configs/mainnet/vega.tmpl"
      tendermint_file = "./net_configs/mainnet/tendermint.tmpl"

      visor_run_conf_file = "./net_configs/mainnet/visor_run_config.tmpl"
      visor_conf_file = "./net_configs/mainnet/visor_config.tmpl"
    }
  }

  node_set "full" {
    count = 1
    mode = "full"
    use_data_node = true

    visor_binary = "visor"

    config_templates {
      vega_file = "./net_configs/mainnet/vega.tmpl"
      data_node_file = "./net_configs/mainnet/data-node.tmpl"
      tendermint_file = "./net_configs/mainnet/tendermint.tmpl"

      visor_run_conf_file = "./net_configs/mainnet/visor_run_config.tmpl"
      visor_conf_file = "./net_configs/mainnet/visor_config.tmpl"
    }
  }

  smart_contracts_addresses_file = "./net_configs/mainnet/smart_contracts_addresses.json"
}
