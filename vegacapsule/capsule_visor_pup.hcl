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
    template = <<-EOT
Name = "DV"
Level = "Info"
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
    exec_service "toxiproxy" {
      cmd = "${network_home_path}/../toxiproxy"
      args = ["-config", "${network_home_path}/../toxiproxy.json"]
    }

    docker_service "ganache-1" {
      image = "vegaprotocol/ganache:v1.2.4"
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
      image = "vegaprotocol/timescaledb:2.8.0-pg14-patch2"
      cmd = "postgres"
      args = ["-c", "max_connections=101",
              "-c", "timescaledb.telemetry_level=off",
              "-c", "timescaledb.max_background_workers=16"
              ]

      env = {
        VEGA_POSTGRES_USER="vega"
        VEGA_POSTGRES_PASSWORD="vega"
        VEGA_POSTGRES_DBS="vega0,vega1,vega2,vega3,vega4,vega5,vega6,vega7,vega8,vega9,vega10,vega11,vega12"
      }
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

      auth_soft_fail = true

      volume_mounts = ["${network_home_path}:${network_home_path}"]
    }
  }

  genesis_template_file = "./net_configs/genesis.tmpl"

  node_set "validators" {
    count = 3
    mode = "validator"
    visor_binary = "visor"
    node_wallet_pass = "n0d3w4ll3t-p4ssphr4e3"
    vega_wallet_pass = "w4ll3t-p4ssphr4e3"
    ethereum_wallet_pass = "ch41nw4ll3t-3th3r3um-p4ssphr4e3"

    config_templates {
      vega_file = "./net_configs/vega_validator.tmpl"
  	  tendermint_file = "./net_configs/tendermint_validator.tmpl"
  	  visor_run_conf_file = "./net_configs/visor_pup/visor_run_config.tmpl"
      visor_conf_file = "./net_configs/visor_pup/visor_config.tmpl"
    }
  }
  
  node_set "full" {
    count = 1
    mode = "full"
    visor_binary = "visor"
    use_data_node = true

    pre_start_probe {
      postgres {
        connection = "user=vega dbname=vega{{ .NodeNumber }} password=vega port=5532 sslmode=disable"
        query = "select 10 + 10"
      }
    }

    config_templates {
      vega_file = "./net_configs/vega_full.tmpl"
      data_node_file = "./net_configs/visor_pup/data_node_full_multi_db.tmpl"
      tendermint_file = "./net_configs/tendermint_full.tmpl"
      visor_run_conf_file = "./net_configs/visor_pup/visor_run_config.tmpl"
      visor_conf_file = "./net_configs/visor_pup/visor_config.tmpl"
    }
  }

  node_set "no_visor_data_node" {
    // This is intentional to have it 0 at the beginning. We want to run it later for specific use case.
    count = 0
    mode = "full"
    use_data_node = true
    vega_binary_path = "vega-latest"

    pre_start_probe {
      postgres {
        connection = "user=vega dbname=vega{{ .NodeNumber }} password=vega port=5532 sslmode=disable"
        query = "select 10 + 10"
      }
    }

    config_templates {
      vega_file = "./net_configs/vega_full.tmpl"
      data_node_file = "./net_configs/visor_pup/data_node_full_multi_db.tmpl"
      tendermint_file = "./net_configs/tendermint_full.tmpl"
      visor_run_conf_file = "./net_configs/visor_pup/visor_run_config.tmpl"
      visor_conf_file = "./net_configs/visor_pup/visor_config.tmpl"
    }
  }

  smart_contracts_addresses_file = "./smart_contracts_addresses.json"
}