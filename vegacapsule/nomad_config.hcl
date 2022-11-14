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