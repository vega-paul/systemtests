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
	cpu_total_compute = 20000
	memory_total_mb = 25000
}
