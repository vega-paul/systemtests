plugin "docker" {
  config {
    auth {
      config = "~/.docker/config.json"
    }

    volumes {
      enabled = true
    }
  }
}

server {
  deployment_gc_threshold = "168h"
  eval_gc_threshold = "168h"
  job_gc_threshold = "168h"
}

client {
	cpu_total_compute = 30000
	memory_total_mb = 35000

  telemetry {
    disable_hostname = true
    prometheus_metrics = true
    publish_allocation_metrics = true
    publish_node_metrics = true
  }
}
