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