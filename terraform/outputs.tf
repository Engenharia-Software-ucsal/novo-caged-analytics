output "pg_host" {
  description = "Hostname do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_host
}

output "pg_port" {
  description = "Porta do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_port
}

output "pg_user" {
  description = "Usuário padrão do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_username
}

output "pg_dbname" {
  description = "Nome do banco de dados padrão."
  value       = aiven_pg.prismavarejo.pg[0].dbname
  sensitive   = true
}

output "pg_password" {
  description = "Senha do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_password
  sensitive   = true
}

output "service_uri" {
  description = "URI completa de conexão PostgreSQL."
  value       = aiven_pg.prismavarejo.service_uri
  sensitive   = true
}
