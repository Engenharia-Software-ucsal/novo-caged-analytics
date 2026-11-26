provider "aiven" {
  api_token = var.aiven_api_token
}

resource "aiven_pg" "prismavarejo" {
  project      = var.aiven_project_name
  cloud_name   = var.cloud_name
  plan         = var.pg_plan
  service_name = var.service_name

  pg_user_config {
    pg_version = var.pg_version

    public_access {
      pg = true
    }
  }
}
