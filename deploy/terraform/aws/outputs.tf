# The names the deploy test reads.
output "store_bucket" {
  value = aws_s3_bucket.store.id
}

output "store_prefix" {
  value = var.store_prefix
}

output "database_endpoint" {
  value = aws_db_instance.db.endpoint
}

output "database_master_secret_arn" {
  value = aws_db_instance.db.master_user_secret[0].secret_arn
}

output "cluster_name" {
  value = aws_ecs_cluster.console.name
}

output "service_name" {
  value = aws_ecs_service.console.name
}

output "store_root_file_system" {
  value = aws_efs_file_system.data.id
}

output "task_role_arn" {
  value = aws_iam_role.task.arn
}

# For the deployer's own DNS record: point its name at this.
output "load_balancer_dns_name" {
  value = aws_lb.console.dns_name
}

output "init_store_task_definition_arn" {
  value = aws_ecs_task_definition.init_store.arn
}

output "init_store_task_role_arn" {
  value = aws_iam_role.init_store.arn
}
