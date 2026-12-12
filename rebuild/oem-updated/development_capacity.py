"""Host capacity and bounded single-native-fixture scheduling.

Only offline development fixtures use this lock; never a live service lock.
No adjustment to firmware or internal test timeouts.
"""
import contextlib
import fcntl
import os
import stat
import tempfile
import time
from pathlib import Path

class ResourceBusy(RuntimeError):
    pass

def capacity(requested):
    try:
        cpus=len(os.sched_getaffinity(0))
    except AttributeError:
        cpus=os.cpu_count() or 1
    try:
        load=os.getloadavg()[0]
    except OSError:
        load=0
    try:
        text=Path("/proc/pressure/cpu").read_text().splitlines()[0]
        pressure=float(text.split("avg10=",1)[1].split()[0])
    except (OSError,ValueError,IndexError):
        pressure=None
    return choose(requested,cpus,load,pressure)

def choose(requested,cpus,load,pressure):
    # Independent stage and native lanes may overlap only on a healthy host.
    # Heavy native fixtures still hold their host-wide cooperative lock.
    congested=cpus<2 or load>=cpus or (pressure is not None and pressure>=20)
    effective=1 if congested else min(requested,2)
    return {"requested_workers":requested,"effective_workers":effective,
            "cpu_count":cpus,"load_1m":round(load,2),"cpu_pressure_avg10":pressure,
            "native_fixture_serial":True,"reason":"host_cpu_pressure" if congested else "bounded_parallel"}

@contextlib.contextmanager
def native_slot(wait=60,directory=None):
    root=Path(directory) if directory else Path(tempfile.gettempdir())/("oem-native-fixture-"+str(os.getuid()))
    root.mkdir(mode=0o700,exist_ok=True)
    st=root.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o700:
        raise ValueError("unsafe native fixture lock directory")
    fd=os.open(root/"native.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o600:
            raise ValueError("unsafe native fixture lock file")
        deadline=time.monotonic()+wait
        while True:
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining=deadline-time.monotonic()
                if remaining<=0:raise ResourceBusy("native fixture slot busy")
                time.sleep(min(0.2,remaining))
        try:yield
        finally:fcntl.flock(fd,fcntl.LOCK_UN)
    finally:os.close(fd)
