# config.py

GRID_SIZE = (3, 3)
FINAL_MAX_SIZE = 1600
IMAGE_QUALITY = 90

START_OFFSET = 60
END_OFFSET = 60

DEFAULT_FRAMES = 9

# GPU settings
USE_GPU = True
HWACCEL = "cuda"   # cuda | dxva2 | qsv (depending on system)

# Enable GPU scaling (optional but useful)
USE_GPU_SCALE = True