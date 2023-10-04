vega_binary_path = "vega"

network "vega-nullchain" {
  ethereum {
    chain_id   = "1"
    network_id = "1"
    endpoint = "dummy"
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

  genesis_template_file = "./net_configs/genesis_nullchain.tmpl"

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

  smart_contracts_addresses = "{}"
}
