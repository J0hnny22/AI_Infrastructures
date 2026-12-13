"""Load Gold into a separate indexed relational database, atomically."""
import json
import os
import sqlite3
from pathlib import Path
ROOT=Path(os.getenv('DATA_ROOT','/data')); IN=ROOT/'gold'; OUT=ROOT/'serving'
TABLES=['encounter_summary','symptom_diagnosis','diagnosis_medication','facility_daily','clinical_event_details','quality_metrics','encounter_symptoms','encounter_causes','encounter_medications','encounter_care_options']
PRIMARY={'encounter_summary':['encounter_id'],'clinical_event_details':['event_id'],'quality_metrics':['dataset','metric']}
FOREIGN={'clinical_event_details','encounter_symptoms','encounter_causes','encounter_medications','encounter_care_options'}
INDEXES={'encounter_summary':['patient_id','diagnosis','facility_id','visit_date'],'clinical_event_details':['encounter_id'],'encounter_symptoms':['encounter_id','symptom'],'encounter_causes':['encounter_id'],'encounter_medications':['encounter_id'],'encounter_care_options':['encounter_id'],'symptom_diagnosis':['symptom'],'diagnosis_medication':['diagnosis'],'facility_daily':['facility_id','visit_date']}

def quote(name): return '"'+name.replace('"','""')+'"'

def load_database():
    OUT.mkdir(parents=True,exist_ok=True); report=OUT/'load_report.json'; report.unlink(missing_ok=True)
    manifest=json.loads((IN/'manifest.json').read_text()); assert manifest['status']=='success' and set(manifest['tables'])==set(TABLES)
    tmp=OUT/'healthcare.tmp.db'; tmp.unlink(missing_ok=True)
    with sqlite3.connect(tmp,uri=True) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('ATTACH DATABASE ? AS gold',((IN/'gold.db').resolve().as_uri()+'?mode=ro',))
        counts={}
        for table in TABLES:
            info=db.execute(f'PRAGMA gold.table_info({quote(table)})').fetchall()
            if not info: raise ValueError(f'Missing table {table}')
            defs=[quote(r[1])+' '+(r[2] or 'BLOB')+(' NOT NULL' if r[1] in PRIMARY.get(table,[]) or (table in FOREIGN and r[1]=='encounter_id') else '') for r in info]
            if table in PRIMARY: defs.append('PRIMARY KEY('+','.join(map(quote,PRIMARY[table]))+')')
            if table in FOREIGN: defs.append('FOREIGN KEY(encounter_id) REFERENCES encounter_summary(encounter_id)')
            db.execute(f'CREATE TABLE {quote(table)} ({",".join(defs)})')
            db.execute(f'INSERT INTO {quote(table)} SELECT * FROM gold.{quote(table)}')
            counts[table]=db.execute(f'SELECT COUNT(*) FROM {quote(table)}').fetchone()[0]
            if counts[table]!=manifest['tables'][table]: raise ValueError(f'Count mismatch {table}')
            for col in INDEXES.get(table,[]): db.execute(f'CREATE INDEX {quote("idx_"+table+"_"+col)} ON {quote(table)}({quote(col)})')
        for table,cols in [('symptom_diagnosis','symptom,diagnosis,COALESCE(diagnosis_code,\'\')'),('diagnosis_medication','diagnosis,COALESCE(diagnosis_code,\'\'),medication_name'),('facility_daily','COALESCE(facility_id,\'\'),COALESCE(visit_date,\'\')')]:
            db.execute(f'CREATE UNIQUE INDEX uq_{table} ON {table}({cols})')
        if db.execute('PRAGMA foreign_key_check').fetchone(): raise ValueError('Invalid foreign key')
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Integrity check failed')
        db.commit()
    db.close(); tmp.replace(OUT/'healthcare.db')
    report.write_text(json.dumps({'status':'success','upstream_ingested_at':manifest['upstream_ingested_at'],'tables':counts},indent=2))
    print(json.dumps(counts,indent=2))
if __name__=='__main__': load_database()

