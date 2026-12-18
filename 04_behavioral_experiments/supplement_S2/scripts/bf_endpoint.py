"""Personal BFV1 endpoint on GPU 1 (RTX A6000), modelled on the formal pinned_service.py (user approval 2026-12-17: 「用 GPU 1 跑」).

* reuses the binary, model store and library settings of the user's own original research service (127.0.0.1:11435); nothing is downloaded;
* binds 127.0.0.1 only (not exposed), one model, one request at a time, idle unload after 30 minutes;
* refuses to start unless GPU 1 is the RTX A6000 and has >= 36,000 MiB free with <= 2,048 MiB in use (checked via the CUDA driver API,
  because nvidia-smi currently reports a driver/library mismatch);
* never stops or reconfigures any existing Ollama service; settings are written only to behavioral_finance/configs/pinned_endpoint.json.
"""
import ctypes, json, os, socket, subprocess, sys, time, urllib.request, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *

PORT = 11568
URL = f'http://127.0.0.1:{PORT}'
CONF = HERE / 'configs/pinned_endpoint.json'

def gpu1():
    l = ctypes.CDLL('libcuda.so.1')
    if l.cuInit(0): raise RuntimeError('CUDA unavailable')
    d = ctypes.c_int(); l.cuDeviceGet(ctypes.byref(d), 1)
    name = ctypes.create_string_buffer(256); raw = (ctypes.c_ubyte * 16)()
    if l.cuDeviceGetName(name, 256, d) or l.cuDeviceGetUuid(ctypes.byref(raw), d): raise RuntimeError('GPU 1 not identifiable')
    if name.value.decode() != 'NVIDIA RTX A6000': raise RuntimeError('GPU 1 is not the inspected RTX A6000: ' + name.value.decode())
    ctx = ctypes.c_void_p(); f = ctypes.c_size_t(); t = ctypes.c_size_t()
    if l.cuCtxCreate_v2(ctypes.byref(ctx), 0, d): raise RuntimeError('cannot query GPU 1 memory')
    l.cuMemGetInfo_v2(ctypes.byref(f), ctypes.byref(t)); l.cuCtxDestroy_v2(ctx)
    return 'GPU-' + str(uuid.UUID(bytes=bytes(raw))), f.value // 2**20, t.value // 2**20

def source_server():
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if p.stat().st_uid != os.getuid() or (p / 'comm').read_text().strip() != 'ollama': continue
            env = {}
            for e in (p / 'environ').read_bytes().split(b'\0'):
                k, _, v = e.partition(b'=')
                if k in (b'OLLAMA_HOST', b'OLLAMA_MODELS', b'LD_LIBRARY_PATH', b'OLLAMA_LLM_LIBRARY'): env[k.decode()] = v.decode()
            if env.get('OLLAMA_HOST') == '127.0.0.1:11435': return str((p / 'exe').resolve()), env
        except (OSError, ValueError): continue
    raise RuntimeError("cannot identify the user's original research service (127.0.0.1:11435)")

def tags():
    with urllib.request.urlopen(URL + '/api/tags', timeout=3) as r: return json.load(r)['models']

def ensure():
    if CONF.exists():
        info = read(CONF); proc = Path('/proc') / str(info['pid'])
        if proc.exists() and (proc / 'comm').read_text().strip() == 'ollama':
            print('existing BFV1 endpoint', info['pid'], info['endpoint'], flush=True); return info
    uid, free, total = gpu1()
    used = total - free
    print('GPU 1', uid, 'free_MiB', free, 'used_MiB', used, flush=True)
    if used > 2048 or free < 36000: raise SystemExit(f'GPU 1 not available: free {free} MiB, used {used} MiB; endpoint not started')
    with socket.socket() as s: s.bind(('127.0.0.1', PORT))
    binary, penv = source_server()
    env = os.environ.copy(); env.update(penv)
    env.update(CUDA_VISIBLE_DEVICES=uid, OLLAMA_HOST=f'127.0.0.1:{PORT}', OLLAMA_NUM_PARALLEL='1', OLLAMA_MAX_LOADED_MODELS='1',
               OLLAMA_NO_CLOUD='1', OLLAMA_KEEP_ALIVE='30m', GGML_VK_VISIBLE_DEVICES='-1')
    log = HERE / 'logs/bf_ollama.log'
    with open(log, 'ab') as f:
        child = subprocess.Popen([binary, 'serve'], env=env, cwd=HERE, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(60):
        if child.poll() is not None: raise SystemExit(f'endpoint exited {child.returncode}; see logs/bf_ollama.log')
        try: t = tags(); break
        except OSError: time.sleep(1)
    else:
        child.terminate(); raise SystemExit('endpoint did not become ready')
    if not any(x['name'] == CFG['model'] and x['digest'] == CFG['model_digest'] for x in t):
        child.terminate(); raise SystemExit('frozen model missing from the original model store')
    info = dict(endpoint=URL, pid=child.pid, gpu_index=1, gpu_name='NVIDIA RTX A6000', gpu_uuid=uid, free_MiB_before=free, total_MiB=total,
                model=CFG['model'], digest=CFG['model_digest'], keep_alive='30m', num_parallel=1, started=time.strftime('%Y-%m-%d %H:%M:%S'),
                authorization='user 2026-12-17: 用 GPU 1 跑')
    write(CONF, info); print('BFV1 endpoint started', info, flush=True)
    return info

if __name__ == '__main__':
    ensure()
