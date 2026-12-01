"""Central GPU/VRAM/RAM/Disk resource manager for Magic AI Audio Studio."""

from resource_manager.manager import ResourceManager, is_cuda_oom_error

__all__ = ["ResourceManager", "is_cuda_oom_error"]
