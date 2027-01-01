"""Study A: does the engine name the right cause?"""

import os

# Several tables are checked at once, so each one gets a single thread. Set before NumPy loads.
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(name, "1")
