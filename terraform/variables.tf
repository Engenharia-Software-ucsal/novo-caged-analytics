variable "aiven_api_token" {
  description = "Token de API da conta Aiven (injetar via TF_VAR_aiven_api_token ou terraform.tfvars)."
  type        = string
  sensitive   = true
}

variable "aiven_project_name" {
  description = "Nome do projeto na Aiven onde o serviço PostgreSQL será provisionado."
  type        = string
}

variable "cloud_name" {
  description = "Região/nuvem da Aiven compatível com o plano Free Tier (DigitalOcean/UpCloud)."
  type        = string
  default     = "do-nyc"
}

variable "service_name" {
  description = "Nome do serviço PostgreSQL na Aiven."
  type        = string
  default     = "prismavarejo-pg"
}

variable "pg_plan" {
  description = "Plano do serviço PostgreSQL na Aiven (Free Tier 1 GB)."
  type        = string
  default     = "free-1-1gb"
}

variable "pg_version" {
  description = "Versão principal do PostgreSQL."
  type        = string
  default     = "16"
}
