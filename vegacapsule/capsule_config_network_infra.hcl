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
        "--blockTime", "0.5",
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
      image = "vegaprotocol/timescaledb:2.8.0-pg14"
      cmd = "postgres"
      args = ["-c", "max_connections=101",
              "-c", "timescaledb.telemetry_level=off",
              "-c", "timescaledb.max_background_workers=100",
              "-c", "max_worker_processes=100"
              ]

      env = {
        POSTGRES_USER="vega"
        POSTGRES_PASSWORD="vega"
        POSTGRES_DBS="vega0,vega1,vega2,vega3,vega4,vega5,vega6,vega7,vega8,vega9,vega10,vega11,vega12"
        TS_TUNE_NUM_CPUS="4"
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
  	  visor_run_conf_file = "./net_configs/visor_run.tmpl"
      visor_conf_file = "./net_configs/visor_config.tmpl"
    }
  }

  node_set "validators-clef" {
    count = 2
    mode = "validator"
    visor_binary = "visor"
    
    pre_generate {
      nomad_job "clef" {
        job_template_file = "./net_configs/clef.tmpl"
      }
    }

    clef_wallet {
      ethereum_account_addresses = ["0xc5bf831ddf098fe218958d74676c6ffc64baa970","0x843bf6fcf6550382a87bf01e12228682900571e0"]
      clef_rpc_address = "http://localhost:855{{ .NodeNumber }}"
    }


    node_wallet_pass = "n0d3w4ll3t-p4ssphr4e3"
    vega_wallet_pass = "w4ll3t-p4ssphr4e3"
    ethereum_wallet_pass = "ch41nw4ll3t-3th3r3um-p4ssphr4e3"

    config_templates {
      vega_file = "./net_configs/vega_validator_clef.tmpl"
  	  tendermint_file = "./net_configs/tendermint_validator.tmpl"
      visor_run_conf_file = "./net_configs/visor_run.tmpl"
      visor_conf_file = "./net_configs/visor_config.tmpl"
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
      data_node_file = "./net_configs/data_node_full_multi_db.tmpl"
      tendermint_file = "./net_configs/tendermint_full.tmpl"
      visor_run_conf_file = "./net_configs/visor_run.tmpl"
      visor_conf_file = "./net_configs/visor_config.tmpl"
    }
  }

  smart_contracts_addresses_file = "./smart_contracts_addresses.json"
}