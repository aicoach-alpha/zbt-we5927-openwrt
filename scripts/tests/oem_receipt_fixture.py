"""Historical receipt regression fixture, separate from current candidate."""
import atexit
import io
import subprocess
import tarfile
import tempfile
from functools import lru_cache
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASELINE="76afacd68b890156abca9476fe99958577cacecf"

@lru_cache(maxsize=1)
def baseline_root():
    # No network or fallback to current source. CI provisions this exact
    # commit; a missing object is an explicit test infrastructure failure.
    resolved=subprocess.check_output(["git","rev-parse",BASELINE+"^{commit}"],
                                     cwd=ROOT,text=True,timeout=10).strip()
    if resolved!=BASELINE:
        raise RuntimeError("unexpected historical regression fixture commit")
    data=subprocess.check_output(["git","archive",BASELINE,".github","docs","rebuild","scripts","source"],
                                 cwd=ROOT,timeout=30)
    tmp=tempfile.TemporaryDirectory(prefix="oem-reviewed-fixture-")
    try:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(tmp.name,filter="data")
    except BaseException:
        tmp.cleanup()
        raise
    atexit.register(tmp.cleanup)
    return Path(tmp.name)
