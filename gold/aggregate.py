"""Build analytical tables with SQL; no clinical decision engine."""
import json
import os
import sqlite3
from pathlib import Path
ROOT=Path(os.getenv('DATA_ROOT','/data')); IN=ROOT/'silver'; OUT=ROOT/'gold'
TABLES=['encounter_summary','symptom_diagnosis','diagnosis_medication','facility_daily','clinical_event_details','quality_metrics','encounter_symptoms','encounter_causes','encounter_medications','encounter_care_options']

def main():
    OUT.mkdir(parents=True,exist_ok=True); manifest=OUT/'manifest.json'; manifest.unlink(missing_ok=True)
    upstream=json.loads((IN/'manifest.json').read_text()); assert upstream['status']=='success'
    report=json.loads((IN/'quality_report.json').read_text())
    tmp=OUT/'gold.tmp.db'; tmp.unlink(missing_ok=True)
    with sqlite3.connect(tmp,uri=True) as db:
        db.execute('ATTACH DATABASE ? AS silver',((IN/'silver.db').resolve().as_uri()+'?mode=ro',))
        for table,count in upstream['tables'].items():
            if table not in {'encounters','symptoms','possible_causes','medication_options','care_options','events'}: raise ValueError('Unexpected source table')
            assert db.execute(f'SELECT count(*) FROM silver.{table}').fetchone()[0]==count
        db.executescript(Path(__file__).with_name('queries.sql').read_text())
        for dataset,metrics in report.items():
            if isinstance(metrics,dict):
                db.executemany('INSERT INTO quality_metrics VALUES (?,?,?)',[(dataset,k,v) for k,v in metrics.items() if isinstance(v,int)])
        counts={t:db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in TABLES}
        assert counts['encounter_summary']==upstream['tables']['encounters']
        assert counts['clinical_event_details']==upstream['tables']['events']
        assert db.execute('SELECT COUNT(DISTINCT encounter_id) FROM encounter_summary').fetchone()[0]==counts['encounter_summary']
        assert db.execute('SELECT SUM(total_encounters) FROM facility_daily').fetchone()[0]==counts['encounter_summary']
        for t,col in [('symptom_diagnosis','association_pct'),('diagnosis_medication','documented_option_pct')]:
            assert db.execute(f'SELECT COUNT(*) FROM {t} WHERE {col}<0 OR {col}>100').fetchone()[0]==0
        db.commit()
    db.close(); tmp.replace(OUT/'gold.db')
    manifest.write_text(json.dumps({'status':'success','schema_version':1,'upstream_ingested_at':upstream['upstream_ingested_at'],'bronze_run_id':upstream.get('bronze_run_id'),'tables':counts},indent=2))
    print(json.dumps(counts,indent=2))
if __name__=='__main__': main()
