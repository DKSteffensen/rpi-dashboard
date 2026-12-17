"""GPUs and whitelisted units on battlestation (design Artifact 2).

CUDA index -> GPU: from battlestation facts (2026-12-17). Confirm with
`llama-server --list-devices` (CUDA order, not nvidia-smi's PCI order) before prod.
"""

GPUS = [
    {"key": "5070", "name": "RTX 5070", "uuid": "GPU-c42d91ad-2713-b5e2-5904-d44de7acb6cb", "cuda": 0},
    {"key": "2070", "name": "RTX 2070 SUPER", "uuid": "GPU-dc53af34-a504-6eee-916e-fac78721653a", "cuda": 1},
]

UNITS = [
    {"id": "llama", "label": "llama router", "gpu": None},
    {"id": "comfyui@5070", "label": "ComfyUI 5070", "gpu": "5070"},
    {"id": "comfyui@2070", "label": "ComfyUI 2070", "gpu": "2070"},
    {"id": "chatterbox", "label": "Chatterbox", "gpu": "2070"},
]
