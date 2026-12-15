"""Read-only API for synthetic records and descriptive analytics."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
DB=Path(os.getenv('DATA_ROOT','/data'))/'serving'/'healthcare.db'
app=FastAPI(title='MediFlow – Synthetic Healthcare API',version='1.0.0',description='Academic synthetic data only. Not a clinical decision or prescribing system.')

def sqlite_rows(sql,params=()):
    with closing(sqlite3.connect(DB.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
        conn.row_factory=sqlite3.Row
        return [dict(r) for r in conn.execute(sql,params)]


if os.getenv('MEDIFLOW_DATABASE') == 'postgres':
    from postgres.connection import DatabaseError, rows
    DETAIL_ORDER = 'source_row_number'
else:
    DatabaseError = sqlite3.Error
    rows = sqlite_rows
    DETAIL_ORDER = 'rowid'


def result(data): return {'synthetic_data':True,'data':data}

def page(sql,params,limit,offset): return {**result(rows(sql+' LIMIT ? OFFSET ?',(*params,limit,offset))),'limit':limit,'offset':offset}

@app.get('/health')
def health():
    try: rows('SELECT 1 FROM encounter_summary LIMIT 1')
    except DatabaseError as exc: raise HTTPException(503,'Database unavailable') from exc
    return {'status':'ok','synthetic_data':True}

@app.get('/encounters')
def encounters(limit:int=Query(50,ge=1,le=500),offset:int=Query(0,ge=0),facility_id:str|None=None,visit_date:str|None=None):
    sql='SELECT * FROM encounter_summary WHERE 1=1'; params=[]
    if facility_id is not None: sql+=' AND facility_id=?'; params.append(facility_id)
    if visit_date is not None: sql+=' AND visit_date=?'; params.append(visit_date)
    return page(sql+' ORDER BY encounter_id',params,limit,offset)

@app.get('/encounters/{encounter_id}')
def encounter(encounter_id:str):
    found=rows('SELECT * FROM encounter_summary WHERE encounter_id=?',(encounter_id,))
    if not found: raise HTTPException(404,'Encounter not found')
    r=found[0]
    for key in ['allergies_json','chronic_conditions_json','home_medications_json']:
        val=r.pop(key); r[key.removesuffix('_json')]=json.loads(val) if val is not None else None
    for label,table in [('symptoms','encounter_symptoms'),('possible_causes','encounter_causes'),('medication_options','encounter_medications'),('care_options','encounter_care_options'),('clinical_events','clinical_event_details')]:
        r[label]=rows(f'SELECT * FROM {table} WHERE encounter_id=? ORDER BY {DETAIL_ORDER}',(encounter_id,))
        for detail in r[label]:
            detail.pop('source_row_number', None)
            if label == 'clinical_events':
                detail['payload'] = json.loads(detail.pop('payload_json'))
    return result(r)

@app.get('/patients/{patient_id}/encounters')
def patient_encounters(patient_id:str,limit:int=Query(50,ge=1,le=500),offset:int=Query(0,ge=0)):
    return page('SELECT * FROM encounter_summary WHERE patient_id=? ORDER BY arrived_at NULLS FIRST,encounter_id',(patient_id,),limit,offset)

@app.get('/symptoms')
def symptoms(limit:int=Query(50,ge=1,le=500),offset:int=Query(0,ge=0)):
    return page('SELECT symptom,COUNT(DISTINCT encounter_id) AS encounters FROM encounter_symptoms GROUP BY symptom ORDER BY encounters DESC,symptom',(),limit,offset)

@app.get('/symptoms/{symptom}/diagnoses')
def diagnoses(symptom:str):
    found=rows('SELECT * FROM symptom_diagnosis WHERE symptom=? ORDER BY encounter_count DESC NULLS LAST,diagnosis,diagnosis_code NULLS FIRST',(symptom.strip().lower(),))
    if not found: raise HTTPException(404,'No documented associations')
    return {**result(found),'interpretation':'Descriptive synthetic associations, not diagnostic probabilities.'}

@app.get('/diagnoses/{diagnosis}/medications')
def medications(diagnosis:str):
    found=rows('SELECT * FROM diagnosis_medication WHERE diagnosis=? ORDER BY encounter_count DESC NULLS LAST,medication_name,diagnosis_code NULLS FIRST',(diagnosis.strip().lower(),))
    if not found: raise HTTPException(404,'No documented options')
    return {**result(found),'interpretation':'Illustrative documented options, not prescriptions or treatment recommendations.'}

@app.get('/facilities/statistics')
def facilities(facility_id:str|None=None,visit_date:str|None=None,limit:int=Query(50,ge=1,le=500),offset:int=Query(0,ge=0)):
    sql='SELECT * FROM facility_daily WHERE 1=1'; params=[]
    if facility_id is not None: sql+=' AND facility_id=?'; params.append(facility_id)
    if visit_date is not None: sql+=' AND visit_date=?'; params.append(visit_date)
    return page(sql+' ORDER BY facility_id NULLS FIRST,visit_date NULLS FIRST',params,limit,offset)

@app.get('/statistics/overview')
def overview():
    summary=rows("""
        SELECT COUNT(*) AS encounters, COUNT(DISTINCT patient_id) AS known_patients,
               COUNT(DISTINCT facility_id) AS facilities, COUNT(DISTINCT diagnosis) AS diagnoses,
               SUM(CASE WHEN disposition = 'home' THEN 1 ELSE 0 END) AS home_discharges
        FROM encounter_summary
    """)[0]
    summary.update(rows('SELECT COUNT(DISTINCT symptom) AS symptoms FROM encounter_symptoms')[0]); summary.update(rows('SELECT COUNT(*) AS events FROM clinical_event_details')[0])
    quality=rows("SELECT dataset,metric,value FROM quality_metrics WHERE metric IN ('input_records','duplicate_rows_removed','quarantined_records') ORDER BY dataset,metric")
    summary['source_records']=sum(r['value'] for r in quality if r['metric']=='input_records' and r['dataset'] in ('encounters','events'))
    summary['quality']=quality
    return result(summary)

@app.get('/quality')
def quality(): return result(rows('SELECT * FROM quality_metrics ORDER BY dataset,metric'))


if Path(__file__).with_name('dashboard').is_dir():
    from dashboard.routes import add_dashboard
    add_dashboard(app, rows, DatabaseError)

