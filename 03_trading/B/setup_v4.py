import json,os,shutil,subprocess,sys,sysconfig,platform
from preflight import HERE,A,EXP,EXEC,read,write,sha
def run(args,**kw):return subprocess.run([str(x) for x in args],check=True,**kw)
def main():
    root=A.parent
    env=HERE/'.venv_b_v4'
    if not env.exists():run([sys.executable,'-m','venv','--without-pip',env])
    py=env/'bin/python'
    site=Path(subprocess.check_output([py,'-c',"import sysconfig;print(sysconfig.get_paths()['purelib'])"],text=True).strip())
    # Install independent copies of previously verified local scientific packages; no shared writes.
    for cached in [root/'analysis_staging/V3_RPI/deps',root/'experiments/B_PartialMemory/python_deps']:
        if cached.is_dir():
            for f in cached.iterdir():
                if f.name in {'bin','__pycache__','share'}:continue
                target=site/f.name
                if not target.exists():
                    if f.is_dir():shutil.copytree(f,target)
                    else:shutil.copy2(f,target)
    import pip,zipfile
    if not (site/'pip').is_dir():
        shutil.copytree(Path(pip.__file__).parent,site/'pip')
    cached=HERE/'wheels'
    cache_args=['--find-links',cached] if cached.exists() else []
    run([py,'-m','pip','install',*cache_args,'--timeout','120','--retries','2','--upgrade','pip','setuptools','wheel'])
    run([py,'-m','pip','install',*cache_args,'--timeout','120','--retries','2','-r','requirements_b_v4.txt'])
    run([py,'-m','pip','check'])
    (HERE/'requirements_b_v4.lock.txt').write_bytes(subprocess.check_output([py,'-m','pip','freeze']))
    write(HERE/'environment_b_v4.json',dict(experiment_id=EXP,execution_id=EXEC,python=subprocess.check_output([py,'-V'],text=True).strip(),host=platform.node(),venv=str(env),disk_free=shutil.disk_usage(HERE).free,lock_sha256=sha(HERE/'requirements_b_v4.lock.txt'),database='SQLite DELETE FULL',home=str(Path.home()),ram=Path('/proc/meminfo').read_text().splitlines()[0]))
    run([py,'-Bu','calibration_v4.py'])
if __name__=='__main__':
    from pathlib import Path
    main()

