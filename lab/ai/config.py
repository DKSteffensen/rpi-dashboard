"""GPUs and whitelisted units on battlestation (design Artifact 2).

CUDA index -> GPU confirmed with `llama-server --list-devices` on battlestation, 2026-12-17
(CUDA0 = RTX 5070, CUDA1 = RTX 2070 SUPER).
"""

GPUS = [
    {"key": "5070", "name": "RTX 5070", "uuid": "GPU-c42d91ad-2713-b5e2-5904-d44de7acb6cb", "cuda": 0},
    {"key": "2070", "name": "RTX 2070 SUPER", "uuid": "GPU-dc53af34-a504-6eee-916e-fac78721653a", "cuda": 1},
]

UNITS = [
    {"id": "llama", "label": "llama router", "gpu": None},
    {"id": "comfyui@5070", "label": "ComfyUI 5070", "gpu": "5070"},
    {"id": "comfyui@2070", "label": "ComfyUI 2070", "gpu": "2070"},
    # port: where the app's page is reached on the tailnet, for the Open link. https unless scheme says
    # otherwise: Chatterbox listens there itself, `tailscale serve` fronts the music apps.
    {"id": "chatterbox", "label": "Chatterbox", "gpu": "2070", "port": 8004, "scheme": "http"},
    # Music apps (2026-12-31).
    # conflicts: units systemd stops when this one starts (Conflicts= in the unit files).
    {"id": "ace-music", "label": "ACE Music", "gpu": "5070", "port": 23765, "conflicts": ["yue2-groove"]},
    {"id": "yue2-groove", "label": "YuE2", "gpu": "5070", "port": 7860, "conflicts": ["ace-music"]},
]
