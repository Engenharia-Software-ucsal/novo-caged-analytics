from pathlib import Path

import yaml


def test_terraform_files_exist_in_terraform_dir_and_mark_secrets_sensitive():
    for filename in ("versions.tf", "variables.tf", "main.tf", "outputs.tf"):
        assert (Path("terraform") / filename).exists()

    variables_tf = Path("terraform/variables.tf").read_text(encoding="utf-8")
    assert 'variable "aiven_api_token"' in variables_tf
    assert "sensitive   = true" in variables_tf or "sensitive = true" in variables_tf

    outputs_tf = Path("terraform/outputs.tf").read_text(encoding="utf-8")
    assert 'output "pg_password"' in outputs_tf
    assert 'output "service_uri"' in outputs_tf
    assert outputs_tf.count("sensitive") >= 2

    main_tf = Path("terraform/main.tf").read_text(encoding="utf-8")
    assert 'resource "aiven_pg"' in main_tf
    assert "pg_version" in main_tf


def test_github_workflow_is_valid_yaml_and_uses_secrets_with_ssl():
    workflow_path = Path(".github/workflows/etl-pipeline.yml")
    content = workflow_path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(content)
    assert "jobs" in parsed
    assert "secrets.PGHOST" in content
    assert "secrets.PGPASSWORD" in content
    assert "PGSSLMODE: require" in content
