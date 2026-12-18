"""CUDA free/used memory per device without NVML (driver/library mismatch). A device whose context cannot be created is reported as full."""
import ctypes as c
def measure():
    lib=c.CDLL('libcuda.so.1')
    if lib.cuInit(0)!=0:raise RuntimeError('CUDA init failed')
    n=c.c_int();lib.cuDeviceGetCount(c.byref(n));rows=[]
    for d in range(n.value):
        ctx=c.c_void_p();rc=lib.cuDevicePrimaryCtxRetain(c.byref(ctx),d)
        if rc:
            rows.append(dict(index=d,error='CUDA error %d: context not created (device full)'%rc,free_MiB=0,used_MiB=None,total_MiB=None));continue
        try:
            free=c.c_size_t();total=c.c_size_t();lib.cuCtxSetCurrent(ctx);lib.cuMemGetInfo_v2(c.byref(free),c.byref(total))
            rows.append(dict(index=d,total_MiB=total.value//1048576,free_MiB=free.value//1048576,used_MiB=(total.value-free.value)//1048576))
        finally:
            lib.cuCtxSetCurrent(None);lib.cuDevicePrimaryCtxRelease_v2(d)
    return rows
