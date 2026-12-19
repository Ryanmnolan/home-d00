"""Documented read-only monitoring parsers. CNC-D00 manual II 69A779001(13), §§3.6.5, 4.2.3."""
from .parsers import clean, _split_quoted, _num, _int, ALARM_CATEGORY, alarm_details
import re


def rows(raw):
    for line in clean(raw).splitlines():
        p = _split_quoted(line.strip())
        if len(p)>1:
            yield p[0], [v.strip().strip("'").strip() for v in p[1:]]


def duration(v, fractional=True):
    # hhhhmmsss: last three digits are seconds in tenths, not milliseconds.
    if not isinstance(v,str) or not re.fullmatch(r"\d{9}" if fractional else r"\d{8}",v):
        return None
    h,m=int(v[:4]),int(v[4:6]); sec=int(v[6:])/(10 if fractional else 1)
    return h*3600+m*60+sec if m<60 and sec<60 else None


def prdd2(raw):
    out={}; history=[]
    for k,f in rows(raw):
        if k=='L01' and len(f)>=6:
            for n,i in ((1,0),(2,3)):
                out.update({f'cycle_{n}':duration(f[i]),f'cutting_{n}':duration(f[i+1]),f'other_{n}':None if _num(f[i+2]) is None else _num(f[i+2])/10})
        if re.fullmatch(r'Q(?:0[1-9]|1\d|2[01])',k) and len(f)>=6:
            history.append(dict(record=k,start=f[0],cycle_seconds=duration(f[1]),cutting_seconds=duration(f[2]),program=f[4],folder=f[5]))
    out['history']=history
    return out


def running_program(raw):
    if not isinstance(raw,(list,tuple)) or len(raw)<3: return {}
    return dict(executing_program=str(raw[0]),main_program=str(raw[1]),block=str(raw[2]))


def status_history(raw):
    out={}; history=[]
    for k,f in rows(raw):
        if (k=='C01' or re.fullmatch(r'B\d{4,5}',k)) and len(f)>=6:
            row=dict(record=k,start=f[0],status={'1':'Power off','2':'Standby','3':'Operating','4':'Stopped','5':'Error'}.get(f[1]),language=f[2],program_or_error=f[3],folder=f[4],operation_type=f[5])
            if k=='C01': out.update(row)
            elif len(history)<100: history.append(row)
    out['history']=history
    return out


def maintenance(raw):
    entries=[]
    for k,f in rows(raw):
        if re.fullmatch(r'Q(?:0[1-9]|[1-3]\d|40)',k) and len(f)>=6:
            entries.append(dict(record=k,type=_int(f[0]),message=f[1],enabled=f[2]=='1',notify=f[3]=='1',current=_num(f[4]),end=_num(f[5])))
    return {'count':len(entries),'entries':entries}


def alarm_history(raw, table=None):
    entries=[]
    for k,f in rows(raw):
        if re.fullmatch(r'B\d{4}',k) and len(f)>=12 and re.fullmatch(r'\d{6}',f[1]):
            code=ALARM_CATEGORY.get(f[1][:2],f[1][:2])+f[1][2:]
            entries.append(dict(record=k,date=f[0],code=code,auxiliary=f[2],attributes=f[3],operation_program=f[4],edit_program=f[5],block=f[6],mode=f[7],screen=f[8],expansion=f[9],operation_folder=f[10],edit_folder=f[11]))
            entries[-1].update({k:v for k,v in alarm_details(table or [],code[:-4],int(code[-4:])).items() if k not in ('cause','solution')})
    return {'count':len(entries),'entries':entries[:100]}


def monitor(raw):
    out={}
    for k,f in rows(raw):
        if k=='P01' and len(f)>=4: out.update(operation_program=f[0],edit_program=f[1],operation_folder=f[2],edit_folder=f[3])
        if k=='T01' and len(f)>=3: out.update(zip(('total_operation_raw','power_on_raw','operation_raw'),f[:3]))
        if re.fullmatch(r'C0[1-4]',k) and len(f)>=4: out[k]=dict(zip(('count','current','end','warning'),map(_int,f[:4])))
    return out


POWER_CHANNELS=('servo','coolant','cts','chip_shower','cyclone','24v','nc_control','lcd','chip_conveyor','chip_auger','oiling','spindle_fan','servo_control',*(f'user_{n}' for n in range(1,9)),'teaching_pendant','loading_system','teaching_controller')

def energy(raw):
    totals={}; hourly=[]; cycles=[]
    for k,f in rows(raw):
        if k=='A01':
            totals={ch:{'start':f[i*2],'value':_num(f[i*2+1])} for i,ch in enumerate(POWER_CHANNELS) if len(f)>i*2+1}
        elif re.fullmatch(r'D\d{3}',k) and len(f)>=25 and len(hourly)<48:
            hourly.append(dict(record=k,date=f[0],channels=dict(zip(POWER_CHANNELS,map(_num,f[1:])))))
        elif re.fullmatch(r'C00[1-4]',k) and len(f)>=28:
            cycles.append(dict(record=k,date=f[0],measurement_time_raw=f[1],folder=f[2],program=f[3],channels=dict(zip(POWER_CHANNELS,map(_num,f[4:])))))
    return {'count':len(totals),'totals':totals,'hourly':hourly,'cycles':cycles,'unit':'not specified in file format; verify on machine'}


def offsets(raw):
    entries=[]
    for k,f in rows(raw):
        if re.fullmatch(r'(G05[4-9]|X\d{3}|H001|B00[1-8])',k):
            keys=('angle_a','angle_b','angle_c','x','y','z','axis_calculation') if k.startswith('B') else ('x','y','z','a','b','c')
            entries.append({'record':k,**dict(zip(keys,map(_num,f)))})
    return {'count':len(entries),'entries':entries}


def macros(raw):
    entries={k[1:]:_num(f[0]) for k,f in rows(raw) if re.fullmatch(r'C[5-9]\d{2}',k)}
    return {'count':len(entries),'variables':entries}


def version(raw):
    out={}
    for k,f in rows(raw):
        if k=='M01': out['model']=f[0]
        if k=='V01': out.update(zip(('overall','main','local','help','main_boot','cm_pcb','cm_boot','loading','loading_boot','pendant','pendant_boot','5ax','path'),f))
    return out

PARSERS={'prdd2':prdd2,'running_program':running_program,'prdd3':status_history,'maintc':maintenance,'log':alarm_history,'logbk':alarm_history,'montr':monitor,'eplog':energy,'posn':offsets,'mcrs':macros,'ver':version,'operation_time':lambda v:{'seconds':duration(clean(v).strip(),False)}}


def measurements(raw):
    entries=[]; unit=None
    for k,f in rows(raw):
        if k=='C01': unit={'0':'metric','1':'inch'}.get(f[0])
        elif re.fullmatch(r'[D-G]0[1-9]',k) and len(f)>=8:
            entries.append(dict(record=k,language='NC',date=f[0],**dict(zip(('x','y','z','rotation','g_code_1','g_code_2','effective_axis'),map(_num,f[1:8])))))
        elif re.fullmatch(r'[H-K]0[1-9]',k) and len(f)>=12:
            entries.append(dict(record=k,language='Conversation',date=f[0],**dict(zip(('measurement_type','x','y','z','reference_x','reference_y','reference_z','center_x','center_y','rotation','effective_axis'),map(_num,f[1:12])))))
    return {'count':len(entries),'unit_system':unit,'entries':entries}

PARSERS['msrrsd']=measurements
