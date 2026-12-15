"""Normalize source records, preserve lineage and quarantine invalid relationships."""
import collections
import datetime as dt
import hashlib
import hmac
import json
import math
import os
import re
import sqlite3
import unicodedata
from pathlib import Path

ROOT = Path(os.getenv('DATA_ROOT', '/data'))
IN, OUT = ROOT / 'bronze', ROOT / 'silver'
SCHEMA = '''
CREATE TABLE encounters(encounter_id TEXT PRIMARY KEY, patient_id TEXT, facility_id TEXT, source_system TEXT, age INTEGER, sex TEXT, pregnancy_status TEXT, region TEXT, allergies_json TEXT, chronic_conditions_json TEXT, home_medications_json TEXT, arrived_at TEXT, departed_at TEXT, triage_level INTEGER, reason_for_visit TEXT, visit_channel TEXT, temperature_c REAL, heart_rate_bpm REAL, systolic_mmhg REAL, diastolic_mmhg REAL, respiratory_rate REAL, oxygen_saturation_pct REAL, weight_kg REAL, glucose_mg_dl REAL, diagnosis TEXT, diagnosis_code TEXT, disposition TEXT, follow_up_days INTEGER, revision INTEGER, exported_at TEXT);
CREATE TABLE symptoms(encounter_id TEXT REFERENCES encounters, symptom TEXT, original_symptom TEXT, severity INTEGER, duration_hours REAL, onset TEXT);
CREATE TABLE possible_causes(encounter_id TEXT REFERENCES encounters, cause TEXT, confidence_band TEXT, synthetic_code TEXT);
CREATE TABLE medication_options(encounter_id TEXT REFERENCES encounters, medication_name TEXT, original_medication TEXT, status TEXT, requires_review INTEGER);
CREATE TABLE care_options(encounter_id TEXT REFERENCES encounters, option_type TEXT, option_text TEXT);
CREATE TABLE events(event_id TEXT PRIMARY KEY, encounter_id TEXT NOT NULL REFERENCES encounters, patient_id TEXT, event_time TEXT, event_type TEXT, source_system TEXT, payload_json TEXT, correction_seq INTEGER);
'''
ALIASES = {'cefalea':'headache','head ache':'headache','febre':'fever','fiebre':'fever','pyrexia':'fever','tos':'cough','fatiga':'fatigue','tiredness':'fatigue','sore-throat':'sore throat','mal de gola':'sore throat','throat pain':'sore throat','nauseas':'nausea','diarrhoea':'diarrhea','diarrea':'diarrhea','dyspnea':'shortness of breath','breathlessness':'shortness of breath','sob':'shortness of breath','rhinorrhea':'runny nose','nasal discharge':'runny nose','low back pain':'lower back pain'}
TYPES = {'test_result','medication_review','clinical_assessment','discharge_guidance','nursing_observation'}
DISPOSITIONS = {'home','observation','emergency_transfer','specialist_referral','left_before_evaluation','unknown'}
PATIENT_REFERENCE = re.compile(r'\bPAT-SYN-[A-Z0-9_-]+\b', re.IGNORECASE)
EVENT_FIELDS = {
    'test_result': ('test_name', 'value', 'unit', 'reference_range', 'abnormal_flag', 'verification_status'),
    'medication_review': ('medication_name', 'indication', 'review_status'),
    'clinical_assessment': ('working_diagnosis', 'decision'),
    'discharge_guidance': ('documented_actions', 'return_precautions', 'suggested_follow_up_days', 'written_instructions_provided'),
    'nursing_observation': ('observed_symptom', 'symptom_score'),
}


def event_payload(kind, payload):
    cleaned = {}
    for field in EVENT_FIELDS[kind]:
        if field not in payload:
            continue
        value = payload[field]
        if isinstance(value, str):
            cleaned[field] = PATIENT_REFERENCE.sub('[patient]', value)
        elif isinstance(value, list) and field in ('documented_actions', 'return_precautions'):
            cleaned[field] = [PATIENT_REFERENCE.sub('[patient]', item) for item in value if isinstance(item, str)]
        elif value is None or isinstance(value, (bool, int, float)):
            cleaned[field] = value
    return cleaned

def obj(v): return v if isinstance(v, dict) else {}
def seq(v): return v if isinstance(v, list) else []
def text(v):
    if not isinstance(v, str): return None
    return ' '.join(v.split()).casefold() or None

def ident(v): return v.strip() if isinstance(v,str) and v.strip() else None

def encoded(v): return None if v is None else json.dumps(v, ensure_ascii=False, sort_keys=True)

def symptom(v):
    t = text(v)
    if t is None: return None
    t = ''.join(c for c in unicodedata.normalize('NFKD',t) if not unicodedata.combining(c))
    return ALIASES.get(t,t)

def number(v):
    if isinstance(v,bool) or v is None: return None
    try:
        n = float(v.replace(',','.') if isinstance(v,str) else v)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError,OverflowError): return None

def timestamp(v):
    if v is None or isinstance(v,bool): return None
    try:
        if isinstance(v,(int,float)) or (isinstance(v,str) and re.fullmatch(r'\d{10,13}',v.strip())):
            n=float(v); d=dt.datetime.fromtimestamp(n/1000 if abs(n)>=1e11 else n,dt.timezone.utc)
        else:
            s=str(v).strip()
            try: d=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
            except ValueError:
                formats=['%m/%d/%Y %I:%M %p','%m/%d/%Y %I:%M:%S %p'] if re.search(r'AM|PM',s,re.I) else ['%d/%m/%Y %H:%M','%d/%m/%Y %H:%M:%S','%d/%m/%Y']
                d=None
                for fmt in formats:
                    try: d=dt.datetime.strptime(s,fmt); break
                    except ValueError: pass
                if d is None: return None
        if d.tzinfo is None: d=d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    except (ValueError,TypeError,OverflowError,OSError): return None

def revision(v):
    m=re.fullmatch(r'v?(\d+)',str(v).lower().strip()); return int(m.group(1)) if m else 1

def fingerprint(row): return hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

class Cleaner:
    def __init__(self, conn, issues, quarantine, patient_key):
        self.conn=conn; self.issues=issues; self.quarantine=quarantine
        self.patient_key = patient_key
        self.metrics=collections.Counter(); self.stats={}
    def pseudonym(self, patient_id):
        if patient_id is None:
            return None
        digest = hmac.new(self.patient_key, patient_id.encode('utf-8'), 'sha256').hexdigest()
        return f'patient-{digest}'

    def issue(self, dataset, key, field, reason):
        self.metrics[reason]+=1
        self.issues.write(json.dumps({'dataset':dataset,'id':key,'field':field,'reason':reason},ensure_ascii=False)+'\n')
    def reject(self, dataset, row, reason):
        self.metrics[reason]+=1
        id_field = 'encounter_id' if dataset == 'encounters' else 'event_id'
        self.quarantine.write(json.dumps({
            'dataset': dataset, 'id': ident(row.get(id_field)), 'reason': reason,
            'record_sha256': fingerprint(row),
        }, ensure_ascii=False)+'\n')
    def dedup(self, rows, dataset, key):
        selected={}; seen=set(); exact=0; changed=0; missing=0
        for row in rows:
            uid=ident(row.get(key))
            if not uid: self.reject(dataset,row,'missing_record_id'); missing+=1; continue
            h=fingerprint(row)
            if h in seen: exact+=1; continue
            seen.add(h)
            meta=obj(row.get('_ingestion' if dataset=='encounters' else 'origin'))
            rank=(revision(meta.get('record_revision' if dataset=='encounters' else 'correction_seq')), timestamp(meta.get('exported_at')) or '', h)
            if uid in selected:
                changed+=1
                self.issue(dataset,uid,key,'conflicting_revision')
                if rank[:2]==selected[uid][0][:2]: self.issue(dataset,uid,key,'revision_tie_hash_rule')
            if uid not in selected or rank>selected[uid][0]: selected[uid]=(rank,row)
        self.stats[dataset]={'input_records':len(rows),'exact_duplicates':exact,'conflicting_duplicates':changed,'duplicate_rows_removed':exact+changed,'missing_id_records':missing,'unique_records_before_validation':len(selected)}
        return (entry[1] for entry in selected.values())
    def numeric(self, dataset, key, field, value, lo, hi, integer=False):
        n=number(value)
        if n is None or not lo<=n<=hi or (integer and not n.is_integer()):
            self.issue(dataset,key,field,'missing_measurement' if value is None else 'invalid_measurement'); return None
        return int(n) if integer else n
    def date(self, dataset,key,field,value):
        parsed=timestamp(value)
        if parsed is None: self.issue(dataset,key,field,'missing_timestamp' if value is None else 'invalid_timestamp')
        elif parsed!=value: self.metrics['dates_normalized']+=1
        return parsed
    def vital(self,key,vitals,field,units,lo,hi,component='value'):
        v=obj(vitals.get(field)); raw=v.get(component); unit=text(v.get('unit')); n=number(raw)
        if raw is None: self.issue('encounters',key,field,'missing_measurement'); return None
        if unit not in units: self.issue('encounters',key,field,'unknown_unit'); return None
        if n is None: self.issue('encounters',key,field,'invalid_measurement'); return None
        factor,offset=units[unit]; converted=n*factor+offset
        if (factor,offset)!=(1,0): self.metrics['unit_conversions']+=1; self.metrics[field+'_converted']+=1
        return self.numeric('encounters',key,field,converted,lo,hi)
    def category(self,dataset,key,field,raw,mapping,allowed):
        t=text(raw); val=mapping.get(t,t)
        if val not in allowed:
            self.issue(dataset,key,field,'unknown_category'); return 'unknown'
        if val!=raw: self.metrics['categories_normalized']+=1
        return val
    def insert(self,table,values):
        self.conn.execute(f"INSERT INTO {table} VALUES ({','.join('?' for _ in values)})",values)
    def encounter(self,r):
        k=ident(r['encounter_id']); p=obj(r.get('patient')); v=obj(r.get('visit')); c=obj(r.get('clinical')); m=obj(r.get('_ingestion')); vit=obj(c.get('vital_signs')); diag=obj(c.get('working_diagnosis')); plan=obj(c.get('plan'))
        patient=ident(r.get('patient_id'))
        if patient is None: self.issue('encounters',k,'patient_id','missing_patient_id')
        a=self.date('encounters',k,'arrived_at',v.get('arrived_at')); b=self.date('encounters',k,'departed_at',v.get('departed_at'))
        if a and b and b<a: self.issue('encounters',k,'departed_at','invalid_visit_duration'); b=None
        sex=self.category('encounters',k,'sex',p.get('sex'),{'m':'male','f':'female','o':'other','unk':'unknown','unkown':'unknown'},{'male','female','other','unknown'})
        pregnancy=self.category('encounters',k,'pregnancy_status',p.get('pregnancy_status'),{'y':'yes','n':'no','n/a':'not_applicable','unk':'unknown'},{'yes','no','not_applicable','unknown'})
        disposition=self.category('encounters',k,'disposition',c.get('disposition'),{'dischared':'home','obseravtion':'observation','ed transferr':'emergency_transfer','unkown':'unknown'},DISPOSITIONS)
        for field,value in [('symptoms',c.get('symptoms')),('working_diagnosis',diag.get('label')),('plan',c.get('plan')),('known_allergies',p.get('known_allergies'))]:
            if value is None: self.issue('encounters',k,field,'missing_clinical_field')
        self.insert('encounters',(k,self.pseudonym(patient),ident(r.get('facility_id')),text(r.get('source_system')),self.numeric('encounters',k,'age',p.get('age_at_visit'),0,120,True),sex,pregnancy,text(p.get('region')),encoded(p.get('known_allergies')),encoded(p.get('chronic_conditions')),encoded(p.get('home_medications')),a,b,self.numeric('encounters',k,'triage',v.get('triage_level'),1,5,True),symptom(v.get('reason_for_visit')),text(v.get('visit_channel')),
            self.vital(k,vit,'temperature',{'c':(1,0),'f':(5/9,-32*5/9)},20,50),self.vital(k,vit,'heart_rate',{'bpm':(1,0)},0,350),self.vital(k,vit,'blood_pressure',{'mmhg':(1,0)},0,350,'systolic'),self.vital(k,vit,'blood_pressure',{'mmhg':(1,0)},0,250,'diastolic'),self.vital(k,vit,'respiratory_rate',{'breaths/min':(1,0)},0,100),self.vital(k,vit,'oxygen_saturation',{'%':(1,0),'fraction':(100,0)},0,100),self.vital(k,vit,'weight',{'kg':(1,0),'lb':(.45359237,0)},.001,500),self.vital(k,vit,'capillary_glucose',{'mg/dl':(1,0),'mmol/l':(18.0182,0)},0,2000),text(diag.get('label')),ident(diag.get('synthetic_code')),disposition,self.numeric('encounters',k,'follow_up_days',c.get('follow_up_days'),0,3650,True),revision(m.get('record_revision')),timestamp(m.get('exported_at'))))
        for item in seq(c.get('symptoms')):
            s=obj(item); original=s.get('name'); normalized=symptom(original)
            if not normalized: self.issue('encounters',k,'symptom','missing_symptom_name'); continue
            if normalized!=original: self.metrics['symptoms_normalized']+=1
            self.insert('symptoms',(k,normalized,original,self.numeric('encounters',k,'severity',s.get('severity_0_to_10'),0,10,True),self.numeric('encounters',k,'duration_hours',s.get('duration_hours'),0,1e7),text(s.get('onset'))))
        for item in seq(c.get('possible_causes')):
            s=obj(item)
            if text(s.get('label')): self.insert('possible_causes',(k,text(s['label']),text(s.get('confidence_band')),ident(s.get('synthetic_code'))))
        for item in seq(plan.get('medication_options')):
            s=obj(item); original=s.get('drug_name')
            if text(original):
                name=text(original); review=s.get('requires_clinician_review')
                if name!=original: self.metrics['medications_normalized']+=1
                self.insert('medication_options',(k,name,original,text(s.get('status')),int(review) if isinstance(review,bool) else None))
        for field,kind in [('non_drug_options','non_drug'),('candidate_tests','candidate_test'),('escalation_red_flags','escalation_flag')]:
            for item in seq(plan.get(field)):
                if text(item): self.insert('care_options',(k,kind,text(item)))
        return patient
    def event(self,r,patients):
        k=ident(r['event_id']); enc=ident(r.get('encounter_id')); patient=ident(r.get('patient_id')); p=obj(r.get('payload')); meta=obj(r.get('origin'))
        if enc not in patients: self.reject('events',r,'orphan_event'); return False
        known=patients[enc]
        if patient and known and patient!=known: self.reject('events',r,'patient_mismatch'); return False
        if not patient and known: patient=known; self.metrics['event_patient_recovered']+=1
        kind=(text(r.get('event_type')) or '').replace(' ','_')
        if kind not in TYPES or not p: self.reject('events',r,'invalid_event_payload_or_type'); return False
        if kind!=r.get('event_type'): self.metrics['categories_normalized']+=1
        self.insert('events',(k,enc,self.pseudonym(patient),self.date('events',k,'event_time',r.get('event_time')),kind,text(meta.get('source_system')),encoded(event_payload(kind,p)),revision(meta.get('correction_seq'))))
        return True

def bronze_input():
    snapshots = IN / 'snapshots'
    run_id = os.getenv('BRONZE_RUN_ID')
    run_pattern = r'[0-9]{8}T[0-9]{12}Z-[a-z0-9_]+'
    if not run_id and snapshots.is_dir():
        run_id = max(
            (p.name for p in snapshots.iterdir() if p.is_dir() and re.fullmatch(run_pattern, p.name)),
            default=None,
        )
    if run_id and not re.fullmatch(run_pattern, run_id):
        raise ValueError(f'Invalid Bronze run ID: {run_id}')
    directory = snapshots / run_id if run_id else IN
    upstream = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    expected = {'synthetic_clinical_encounters_raw.json', 'synthetic_clinical_events_raw.json'}
    filenames = [f['filename'] for f in upstream['files']]
    if upstream['status'] != 'success' or upstream.get('run_id') != run_id or sorted(filenames) != sorted(expected):
        raise ValueError('Invalid Bronze manifest')
    for f in upstream['files']:
        with (directory/f['filename']).open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=f['sha256']: raise ValueError('Bronze checksum mismatch')
    return directory, upstream

def main():
    patient_key = os.getenv('PATIENT_PSEUDONYM_KEY')
    if not patient_key or not patient_key.strip():
        raise ValueError('Set PATIENT_PSEUDONYM_KEY before running Silver')
    directory, upstream = bronze_input()
    OUT.mkdir(parents=True,exist_ok=True); manifest=OUT/'manifest.json'; manifest.unlink(missing_ok=True)
    tmp=OUT/'silver.tmp.db'; tmp.unlink(missing_ok=True)
    with sqlite3.connect(tmp) as db, (OUT/'quality_issues.jsonl').open('w',encoding='utf-8') as issues, (OUT/'quarantine.jsonl').open('w',encoding='utf-8') as quarantine:
        db.execute('PRAGMA foreign_keys=ON'); db.executescript(SCHEMA); c=Cleaner(db,issues,quarantine,patient_key.encode('utf-8')); patients={}
        with (directory/'synthetic_clinical_encounters_raw.json').open(encoding='utf-8') as f: rows=json.load(f)
        for r in c.dedup(rows,'encounters','encounter_id'): patients[ident(r['encounter_id'])]=c.encounter(r)
        del rows
        with (directory/'synthetic_clinical_events_raw.json').open(encoding='utf-8') as f: rows=json.load(f)
        accepted=sum(c.event(r,patients) for r in c.dedup(rows,'events','event_id')); del rows
        for dataset,n in [('encounters',len(patients)),('events',accepted)]:
            s=c.stats[dataset]; s['accepted_records']=n; s['quarantined_records']=s['input_records']-s['duplicate_rows_removed']-n
        tables={t:db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ['encounters','symptoms','possible_causes','medication_options','care_options','events']}
        if db.execute('PRAGMA foreign_key_check').fetchone(): raise ValueError('Broken foreign keys')
        report={**c.stats,'transformations':dict(c.metrics),'tables':tables}
        db.commit()
    db.close(); tmp.replace(OUT/'silver.db')
    (OUT/'quality_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    manifest.write_text(json.dumps({'status':'success','schema_version':1,'upstream_ingested_at':upstream['ingested_at'],'bronze_run_id':upstream.get('run_id'),'tables':tables},indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
