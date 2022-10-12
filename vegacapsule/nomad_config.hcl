plugin "docker" {
  config {
    auth {
      config = "~/.docker/config.json"
    }
  }
}
client {
	cpu_total_compute = 20000
	memory_total_mb = 20000
}
