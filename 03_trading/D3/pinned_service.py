"""Run the B endpoint on the authorized RTX A6000 only, reusing the existing model store."""
import ctypes
import os
import shutil
import socket
import subprocess
import time
import uuid
from pathlib import Path
from urllib.request import urlopen
import json

from gpu_probe import measure
from preflight import HERE, read, write

PORT = 11548
URL = f"http://127.0.0.1:{PORT}"
NAME = "qwen3.8:27b-q8_0"
DIGEST = "8f5fb6b71ea00052cbe8545738c55ce61112c4e571cb60ca4dad00b131766039"

def device():
    lib = ctypes.CDLL("libcuda.so.1")
    if lib.cuInit(0):
        raise RuntimeError("CUDA unavailable")
    name = ctypes.create_string_buffer(256)
    raw = (ctypes.c_ubyte * 16)()
    if lib.cuDeviceGetName(name, 256, 1) or lib.cuDeviceGetUuid(ctypes.byref(raw), 1):
        raise RuntimeError("CUDA device 1 not identifiable")
    if name.value.decode() != "NVIDIA RTX A6000":
        raise RuntimeError("Second GPU differs from inspected GPU")
    return "GPU-" + str(uuid.UUID(bytes=bytes(raw)))

def source_server():
    for path in Path('/proc').glob('[0-9]*'):
        try:
            if path.stat().st_uid != os.getuid() or (path/'comm').read_text().strip() != 'ollama':
                continue
            env = {}
            for entry in (path/'environ').read_bytes().split(b'\0'):
                key, _, value = entry.partition(b'=')
                if key in (b'OLLAMA_HOST', b'OLLAMA_MODELS', b'LD_LIBRARY_PATH', b'OLLAMA_LLM_LIBRARY', b'CUDA_VISIBLE_DEVICES'):
                    env[key.decode()] = value.decode()
            if env.get('OLLAMA_HOST') == '127.0.0.1:11435':
                return str((path/'exe').resolve()), env
        except (OSError, ValueError):
            continue
    raise RuntimeError("Cannot identify user's original research service")

def serve():
    gpu = device()
    config = HERE/'configs/pinned_endpoint.json'
    if config.exists():
        info = read(config)
        proc = Path('/proc')/str(info['pid'])
        if proc.exists() and (proc/'comm').read_text().strip() == 'ollama':
            assert info['gpu_uuid']==gpu and info['endpoint']==URL
            assert ('CUDA_VISIBLE_DEVICES='+gpu).encode() in (proc/'environ').read_bytes().split(b'\0')
            print('Existing pinned endpoint', info['pid'], flush=True)
            return
    binary, parent_env = source_server()
    prior = measure()
    second = prior[1]
    if second['used_MiB'] > 2048 or second['free_MiB'] < 36000:
        raise RuntimeError('GPU 1 not available: '+str(second))
    with socket.socket() as s:
        s.bind(('127.0.0.1',PORT))
    env = os.environ.copy()
    env.update(parent_env)
    env.update(CUDA_VISIBLE_DEVICES=gpu, OLLAMA_HOST='127.0.0.1:'+str(PORT), OLLAMA_NUM_PARALLEL='1', OLLAMA_MAX_LOADED_MODELS='1', OLLAMA_NO_CLOUD='1', GGML_VK_VISIBLE_DEVICES='-1')
    log = HERE/'logs/pinned_ollama.log'
    log.parent.mkdir(exist_ok=True)
    with log.open('ab') as f:
        child=subprocess.Popen([binary,'serve'], env=env, cwd=HERE, stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        for _ in range(30):
            if child.poll() is not None:
                raise RuntimeError('Personal endpoint exited: '+str(child.returncode))
            try:
                with urlopen(URL+'/api/tags',timeout=2) as r:
                    tags=json.load(r)['models']
                break
            except OSError:
                time.sleep(1)
        else: raise RuntimeError('Personal endpoint did not become ready')
        assert any(x['name']==NAME and x['digest']==DIGEST for x in tags), 'frozen model missing from original model store'
        write(config,dict(endpoint=URL,pid=child.pid,gpu_uuid=gpu,gpu_index=1,gpu_name='NVIDIA RTX A6000',model=NAME,digest=DIGEST,before=second))
        print('PINNED',URL,child.pid,gpu,second,flush=True)
    except BaseException:
        child.terminate()
        raise

if __name__=='__main__':
    serve()
