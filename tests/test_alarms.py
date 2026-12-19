"""Offline alarm tests, using synthetic messages rather than manufacturer data."""
import pathlib,sys,types
root=pathlib.Path(__file__).resolve().parents[1]
pkg=types.ModuleType('brother_cnc');pkg.__path__=[str(root/'custom_components/brother_cnc')];sys.modules['brother_cnc']=pkg
from brother_cnc.parsers import parse_alarm,alarm_details
from brother_cnc.extended import alarm_history
from brother_cnc.presets import SENSOR_BY_KEY
rows=[dict(category='NC',start=2000,end=2009,message='range'),dict(category='NC',start=2004,end=2004,message='Synthetic parameter issue',stop_level=4,reset_level=2,cause='synthetic',solution='manual',source='fixture',page=10),dict(category='OM',start=1234,end=1234,message=''),None]
raw='E01,042004'+'0'*16+',901234'+'0'*16+',889999'+'0'*16+',bad\nL01,LOADER TEST'
a=parse_alarm(raw,rows)
assert a['count']==4 and a['operator_message_count']==1 and a['alarm_count']==3
assert a['alarms'][0]['message']=='Synthetic parameter issue' and a['alarms'][0]['stop_level']==4
assert not a['alarms'][1]['description_known'] and a['alarms'][2]['code']=='889999'
assert a['alarms'][3]['raw']=='bad' and a['loading_alarms'][0]['raw']=='LOADER TEST'
assert not alarm_details(rows,'SV',100)['description_known']
assert parse_alarm('E01,'+' '*22)['count']==0
assert SENSOR_BY_KEY['alarms'].attrs({'alarm':a})['operator_message_count']==1
h=alarm_history("B0001,20261215140000,042004,0,0,O1000,O2000,120,2,0,0,'/','/'",rows)['entries'][0]
assert h['message']=='Synthetic parameter issue' and 'solution' not in h
print('PASS: exact and ranged lookup, unknown and blank codes, malformed slots, OM counts, loader slots, history enrichment')
