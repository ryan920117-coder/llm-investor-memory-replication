import json,sqlite3
from pathlib import Path
import numpy as np
import coefficients as model
from preflight import DIMS,A,EXP
def test_three_known_synthetic_slopes(tmp_path,monkeypatch):
    for d in ('calibration','personas'): (tmp_path/d).mkdir()
    ident='pytest_synthetic_only'
    dbfile=tmp_path/'fixture.sqlite'
    monkeypatch.setattr(model,'HERE',tmp_path);monkeypatch.setattr(model,'EXEC',ident);monkeypatch.setattr(model,'DB',dbfile)
    slopes=[.2,-.1,0.]
    rows=[]
    with sqlite3.connect(dbfile) as db:
        db.execute('create table risk_calibration_multidimensional(experiment_id text,execution_id text,agent_id text,scenario_id text,scenario_return real,repeat_id integer,raw_path text,scores text)')
        for a in range(25):
            aid=f'T{a:02}';rows.append({'agent_id':aid,'PR':'PR'+str(1+a%5),**{zh:3 for zh in DIMS.values()}})
            for j,r in enumerate((-5,-2,0,2,5)):
                for rep in (1,2,3):
                    path=f'calibration/{aid}_{j}_{rep}.json';s={k:3+beta*r for k,beta in zip(DIMS,slopes)};(tmp_path/path).write_text(json.dumps(s))
                    db.execute('insert into risk_calibration_multidimensional values(?,?,?,?,?,?,?,?)',(EXP,ident,aid,'S'+str(j+1),r,rep,path,json.dumps(s)))
    (tmp_path/'personas/baseline.json').write_text(json.dumps(rows))
    model.estimate()
    result=json.loads((tmp_path/'risk_coefficients_b_v4.json').read_bytes())['results']
    for k,expected in zip(DIMS,slopes):
        assert np.isclose(result[k]['beta'],expected) and result[k]['n_centered_nonzero']==100
        assert np.allclose(result[k]['ci95_agent_bootstrap'],expected)

