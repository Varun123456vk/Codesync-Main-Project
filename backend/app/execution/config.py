"""
Execution sandbox configuration and security limits.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionConfig:
    sandbox_image: str = "codesync-node-sandbox:latest"
    default_timeout_seconds: int = 10
    min_timeout_seconds: int = 1
    max_timeout_seconds: int = 30
    memory_limit: str = "128m"
    cpu_limit: str = "0.5"
    pids_limit: int = 64
    max_output_bytes: int = 65536
    max_project_bytes: int = 5 * 1024 * 1024
    max_file_count: int = 200
    supported_languages: tuple[str, ...] = ("nodejs", "javascript")


execution_config = ExecutionConfig()
