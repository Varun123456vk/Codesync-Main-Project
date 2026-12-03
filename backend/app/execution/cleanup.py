"""
Cleanup utilities for Docker sandbox containers and temporary directories.
"""
import asyncio
import logging
import shutil
from pathlib import Path

logger = logging.getLogger("codesync.execution.cleanup")


async def force_remove_container(container_name: str) -> None:
    """Forcefully removes a Docker container by name, ignoring errors if already gone."""
    if not container_name:
        return
    try:
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "rm",
            "-f",
            container_name,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await asyncio.wait_for(proc.communicate(), timeout=5.0)
    except Exception as exc:
        logger.debug(f"Container cleanup note for {container_name}: {exc}")


def remove_temp_workdir(workdir: str | None) -> None:
    """Safely removes the temporary execution directory."""
    if not workdir:
        return
    try:
        p = Path(workdir)
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)
    except Exception as exc:
        logger.warning(f"Failed to remove temp workdir {workdir}: {exc}")
