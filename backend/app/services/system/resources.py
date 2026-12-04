import platform
import subprocess
from functools import lru_cache

import psutil

from app.schemas.system import MemoryInfo, PlatformInfo, SystemResourcesResponse


@lru_cache
def detect_chip() -> str | None:
    """CPU/SoC name. Static for the life of the process, so it is cached."""
    if platform.system() == "Darwin":
        try:
            result = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                timeout=2,
                check=True,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout.strip() or None
    return platform.processor() or None


def get_platform_info() -> PlatformInfo:
    system = platform.system()
    is_mac = system == "Darwin"
    architecture = platform.machine()
    return PlatformInfo(
        os="macOS" if is_mac else system,
        os_version=platform.mac_ver()[0] if is_mac else platform.release(),
        architecture=architecture,
        chip=detect_chip(),
        apple_silicon=is_mac and architecture == "arm64",
        python_version=platform.python_version(),
    )


def get_memory_info() -> MemoryInfo:
    memory = psutil.virtual_memory()
    return MemoryInfo(
        total_bytes=memory.total,
        available_bytes=memory.available,
        used_percent=memory.percent,
    )


def get_system_resources() -> SystemResourcesResponse:
    return SystemResourcesResponse(platform=get_platform_info(), memory=get_memory_info())
