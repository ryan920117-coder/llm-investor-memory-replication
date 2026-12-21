import ctypes as c
import json
from pathlib import Path
from preflight import HERE,write
def measure():
    lib=c.CDLL('libcuda.so.1')
    def check(code):
        if code!=0:raise RuntimeError('CUDA error '+str(code))
    check(lib.cuInit(0));n=c.c_int();check(lib.cuDeviceGetCount(c.byref(n)))
    rows=[]
    for d in range(n.value):
        ctx=c.c_void_p()
        check(lib.cuDevicePrimaryCtxRetain(c.byref(ctx),d))
        try:
            check(lib.cuCtxSetCurrent(ctx));free=c.c_size_t();total=c.c_size_t()
            check(lib.cuMemGetInfo_v2(c.byref(free),c.byref(total)))
            rows.append(dict(index=d,total_MiB=total.value//1048576,free_MiB=free.value//1048576,used_MiB=(total.value-free.value)//1048576))
        finally:
            check(lib.cuCtxSetCurrent(None));check(lib.cuDevicePrimaryCtxRelease_v2(d))
    return rows
if __name__=='__main__':
    data=measure();print(data);write(HERE/'configs/gpu_capacity.json',data)

