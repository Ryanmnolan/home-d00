"""Offline regression: python tests/test_v040.py. No Home Assistant or asyncua required."""
import ast, json, pathlib, sys, types
root=pathlib.Path(__file__).resolve().parents[1]
pkg=types.ModuleType('brother_cnc');pkg.__path__=[str(root/'custom_components/brother_cnc')];sys.modules['brother_cnc']=pkg
from brother_cnc import parsers as P
from brother_cnc.extended import PARSERS,duration
from brother_cnc.presets import SENSOR_BY_KEY,TAGS,is_write_path
# Evaluate the simulator's literal fixture definitions without importing its server library.
source=ast.parse((root/'tests/fake_brother.py').read_text())
fixture_nodes=[n for n in source.body if (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('ALARM_SLOT','BLANK','TAG_VALUES') for t in n.targets)) or (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and isinstance(n.value.func.value,ast.Name) and n.value.func.value.id=='TAG_VALUES')]
ns={};exec(compile(ast.Module(body=fixture_nodes,type_ignores=[]),'fixtures','exec'),ns);raw=ns['TAG_VALUES']
assert len(TAGS)==20 and sum(t.enabled for t in TAGS)==7
assert {t.nodeid.split(';s=',1)[1] for t in TAGS}<=raw.keys(), {t.nodeid.split(';s=',1)[1] for t in TAGS}-raw.keys()
assert not any(is_write_path(t.nodeid) for t in TAGS)
assert is_write_path('ns=3;s=NC/MemoryOperation/StartPalletProgram')
assert all(k not in SENSOR_BY_KEY for k in ('part_count','part_target','tool_left','tool_right'))
w=P.parse_wkcntr(raw['NC/ProductionMonitor/WKCNTR']);d={'wkcntr':w}
for n,c,t in [(1,12,50),(2,125,200),(3,42,100),(4,8,25)]:
 assert SENSOR_BY_KEY[f'part_count_{n}'].value(d)==c
 assert SENSOR_BY_KEY[f'part_target_{n}'].value(d)==t
assert w['nc'][1]['count']==3 and w['conversation'][1]['current']==9
assert P.parse_wkcntr('A01,0,0,10,0')['nc'][1]['current']==0
assert 1 not in P.parse_wkcntr('A01,1,2,3,0\nA01,1,9,3,0')['nc']
assert P.parse_wkcntr('A01,1,bad,3,0')['nc']=={}
print('PASS: documented NC/conversation rows, missing and conflicting records, old entities removed')
pd=P.parse_pdsp(raw['NC/System/PDSP']);assert pd['machine']['X']==-125.45 and pd['absolute']['Z']==-12.7 and pd['remaining']['Y']==12.5 and pd['spindle_speed']==8000
assert pd['g_codes'][7]=='54' and pd['language']=='NC'
assert P.parse_pdsp('P01,1,2,3')['feedrate'] is None
print('PASS: coordinates, modal groups, preserved spindle values, missing values')
tools=P.parse_toln(raw['Resources/DataBank/TOLN']);assert len(tools)==3 and tools[12]['maximum_speed']==16000 and tools[16]['name']=='TAP M8, FINE' and tools[16]['maximum_speed'] is None
assert tools[12]['life_unit']=='not counted' and tools[12]['maximum_angular_acceleration']==50
meta=P.parse_tool_metadata('V001,12,14,16\nM001,'+','.join(map(str,range(16))));assert meta['groups']['V001']==[12,14,16] and meta['limits']['M001']['y_wear_max']==15
assert SENSOR_BY_KEY['tool_list'].attrs({'toln':tools,'tool_metadata':meta})['tools'][0]['tool']==12
print('PASS: complete tool fields, quoted names, groups and limits, absent values')
for t in TAGS:
 if t.key in PARSERS:
  result=PARSERS[t.key](raw[t.nodeid.split(';s=',1)[1]])
  assert result, t.key
  json.dumps(result,allow_nan=False)
  for s in SENSOR_BY_KEY.values():
   if s.sources==(t.key,):
    s.value({t.key:result})
    if s.attrs:s.attrs({t.key:result})
assert duration('000000428')==42.8 and duration('00010101',False)==3661 and duration('000099999') is None
assert PARSERS['prdd2'](raw['NC/ProductionMonitor/PRDD2'])['cutting_1']==34.2
assert PARSERS['running_program'](raw['NC/MemoryOperation/RunningProgram'])['block']=='120'
assert PARSERS['eplog'](raw['NC/SupportApplication/EPLOG'])['count']==24
assert PARSERS['mcrs'](raw['Resources/DataBank/MCRS'])['variables']['501']==-4.25
assert PARSERS['msrrsd'](raw['NC/ProductionMonitor/MSRRSD'])['entries'][0]['z']==3.75
assert PARSERS['logbk'](raw['NC/Alarm/LOGBK'])['entries'][0]['code']=='NC2004'
print('PASS: 13 extended parsers, sensor extractors, serializable data and time conversion')
