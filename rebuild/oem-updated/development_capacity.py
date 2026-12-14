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

def pressure_avg10(resource,kind):
    try:
        line=next(x for x in Path("/proc/pressure/"+resource).read_text().splitlines()
                  if x.startswith(kind+" "))
        return float(line.split("avg10=",1)[1].split()[0])
    except (OSError,ValueError,IndexError,StopIteration):
        return None

def available_mib():
    try:
        line=next(x for x in Path("/proc/meminfo").read_text().splitlines()
                  if x.startswith("MemAvailable:"))
        return int(line.split()[1])//1024
    except (OSError,ValueError,IndexError,StopIteration):
        return None

def capacity(requested):
    try:
        cpus=len(os.sched_getaffinity(0))
    except AttributeError:
        cpus=os.cpu_count() or 1
    try:
        load=os.getloadavg()[0]
    except OSError:
        load=0
    return choose(requested,cpus,load,pressure_avg10("cpu","some"),
                  pressure_avg10("io","full"),pressure_avg10("memory","full"),
                  available_mib())

def choose(requested,cpus,load,pressure,io_full=None,memory_full=None,mem_mib=None):
    # Native fixture timeouts measure fixture behavior only on a sufficiently
    # healthy host. Severe I/O or memory stalls can cause false timeouts even
    # when CPU concurrency is one. Do not inflate the internal test timeouts.
    reasons=[]
    if io_full is not None and io_full>=20:reasons.append("io_full_pressure")
    if memory_full is not None and memory_full>=10:reasons.append("memory_full_pressure")
    if mem_mib is not None and mem_mib<1536:reasons.append("low_available_memory")
    congested=cpus<2 or load>=cpus or (pressure is not None and pressure>=20)
    effective=1 if congested or reasons else min(requested,2)
    return {"requested_workers":requested,"effective_workers":effective,
            "cpu_count":cpus,"load_1m":round(load,2),"cpu_pressure_avg10":pressure,
            "io_full_avg10":io_full,"memory_full_avg10":memory_full,
            "available_memory_mib":mem_mib,"native_admitted":not reasons,
            "defer_reasons":reasons,"native_fixture_serial":True,
            "reason":"host_resource_pressure" if reasons else "host_cpu_pressure" if congested else "bounded_parallel"}

def admission_wait():
    """Bounded pre-execution wait; never extends the actual test timeout.

    Default remains immediate deferral on NAS. A dedicated CI job can opt
    into a short cooldown after provisioning. No busy polling.
    """
    budget=int(os.environ.get("VECI_RESOURCE_WAIT_SECONDS","0"))
    if not 0<=budget<=90:raise ValueError("resource wait must be 0..90 seconds")
    started=time.monotonic()
    deadline=started+budget
    samples=0
    while True:
        result=capacity(1)
        samples+=1
        remaining=deadline-time.monotonic()
        if result["native_admitted"] or remaining<=0:
            return dict(result,admission_samples=samples,
                        admission_wait_seconds=round(time.monotonic()-started,3))
        time.sleep(min(3,remaining))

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
