/* Brother CNC dashboard, v0.4.4. State-only; no service calls or CNC requests. */
const layouts = ['operator','control','production','tools','position','diagnostics'];
const labels = {operator:'Operator overview',control:'CNC control panel',production:'Production monitor',tools:'Tool database',position:'Position monitor',diagnostics:'Diagnostics'};
const sections = ['status','machining','counters','tooling','tools','overrides','panel','position','cycle','diagnostics'];
const defaults = {
 operator:['status','machining','counters','tooling','overrides','panel'],
 control:['status','machining','overrides','tooling','panel','counters'],
 production:['status','counters','cycle','machining','tooling','tools'],
 tools:['tools'],position:['position'],diagnostics:['diagnostics']
};
const sectionLabels={status:'Machine status and alarms',machining:'Spindle and feed',counters:'NC counters',tooling:'Active tooling',tools:'Tool database',overrides:'Overrides',panel:'Panel indications',position:'Axis positions and modal codes',cycle:'Cycle times',diagnostics:'Communication diagnostics'};
const isKnown = s => !!s && !['unknown','unavailable',''].includes(s.state);
const esc = x => String(x ?? '—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const numeric = x => x !== null && x !== undefined && String(x).trim() !== '' && Number.isFinite(Number(x)) ? Number(x) : null;
const fmt = x => x == null ? '—' : typeof x === 'number' ? x.toLocaleString(undefined,{maximumFractionDigits:6}) : String(x);
const pct = (v,t) => v===null || t===null || t<=0 ? null : Math.max(0,Math.min(100,v/t*100));

// Only validated RGB values and bounded numbers enter CSS. Text is escaped at render time.
const colorFields={background_color:['Card background','--bc-bg','var(--card-background-color,var(--primary-background-color))'],tile_color:['Tile background','--bc-tile','var(--secondary-background-color)'],text_color:['Primary text','--bc-text','var(--primary-text-color)'],secondary_text_color:['Secondary text','--bc-muted','var(--secondary-text-color)'],accent_color:['Gauges and progress','--bc-accent','var(--primary-color)'],connected_color:['Connected indicator','--bc-good','var(--success-color,#388e3c)'],alarm_color:['Alarm and disconnected warning','--bc-error','var(--error-color)'],divider_color:['Dividers and gauge track','--bc-line','var(--divider-color)']};
const palettes={industrial_dark:['#171b22','#272d36','#f4f6fa','#aeb9c9','#60a5fa','#4ade80','#f87171','#414854'],light:['#ffffff','#f0f3f7','#172033','#475569','#2563eb','#166534','#b91c1c','#cbd5e1']};
const sizes={title_size:[21,14,40,'--bc-title','Title size'],heading_size:[14,10,28,'--bc-heading','Section heading size'],label_size:[12,10,24,'--bc-label','Label size'],value_size:[22,12,48,'--bc-value','Reading size'],body_size:[14,10,26,'--bc-body','Body text size']};
const labelFields={label_spindle_speed:'Spindle speed',label_feed_rate:'Feed rate',label_spindle_tool:'Spindle tool',label_next_tool:'Next tool',label_tool_name:'Tool name',label_program:'Program',label_executing_block:'Executing block',label_rapid:'Rapid',label_feed:'Feed',label_spindle:'Spindle',label_counter_1:'Counter 1',label_counter_2:'Counter 2',label_counter_3:'Counter 3',label_counter_4:'Counter 4',heading_status:'Machine status',heading_machining:'Machining',heading_counters:'Workpiece counters · NC',heading_tooling:'Active tooling',heading_tools:'Tool database',heading_overrides:'Overrides',heading_panel:'Panel indications',heading_position:'Axis positions',heading_cycle:'Cycle times',heading_diagnostics:'OPC UA diagnostics'};
function colorValue(v){if(Array.isArray(v)&&v.length===3&&v.every(x=>Number.isInteger(x)&&x>=0&&x<=255))return `rgb(${v.join(',')})`;if(typeof v==='string'&&/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(v))return v;return null;}
function appearance(c){const palette=Object.hasOwn(palettes,c.theme_preset)?palettes[c.theme_preset]:[];return Object.entries(colorFields).map(([k,[,css,fallback]],i)=>`${css}:${colorValue(c[k])??palette[i]??fallback}`).concat(Object.entries(sizes).map(([k,[d,min,max,css]])=>{const n=numeric(c[k]);return `${css}:${n===null?d:Math.round(Math.max(min,Math.min(max,n)))}px`;})).join(';');}
function customLabel(c, label){const key=Object.keys(labelFields).find(k=>labelFields[k]===label);const v=(key&&typeof c[key]==='string'&&c[key].trim()?c[key]:null)??(c.labels&&Object.hasOwn(c.labels,label)?c.labels[label]:null);return typeof v==='string'&&v.trim()?v.slice(0,160):label;}

function discover(states, anchorId) {
 const anchor=states[anchorId]; const a=anchor?.attributes;
 if(a?.brother_key!=='diag_connection' || !a.brother_machine_id) return {anchor:null, byKey:{}};
 const byKey=Object.create(null), duplicates=new Set();
 for(const e of Object.values(states)) {
  const m=e.attributes; if(m?.brother_machine_id!==a.brother_machine_id || typeof m.brother_key!=='string') continue;
  if(Object.hasOwn(byKey,m.brother_key)) duplicates.add(m.brother_key); else byKey[m.brother_key]=e;
 }
 for(const k of duplicates) delete byKey[k];
 return {anchor,byKey};
}
const toolFields=[['tool','Tool'],['name','Name'],['length','Length'],['length_wear','Length wear'],['cutter_comp','Cutter comp.'],['cutter_wear','Cutter wear'],['tool_life','Life value'],['life_unit','Life unit'],['initial_life','Initial life'],['life_warning','Life warning'],['peripheral_speed','Peripheral speed'],['rotation_feed','Rotation feed'],['s_command','S command'],['f_command','F command'],['maximum_speed','Max speed']];
function filterTools(rows, query, sort) {
 const q=String(query).trim().toLowerCase(); const key=toolFields.some(([k])=>k===sort)?sort:'tool';
 return rows.filter(r=>r && typeof r==='object' && `${r.tool ?? ''} ${r.name ?? ''}`.toLowerCase().includes(q)).slice().sort((a,b)=>{
 const x=a[key],y=b[key]; if(x==null) return y==null?0:1; if(y==null) return -1;
 return typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y),undefined,{numeric:true});
 });
}
class BrotherCNCCard extends HTMLElement {
 constructor(){super();this.attachShadow({mode:'open'});this._query='';this._sort='tool';this._allFields=false;}
 setConfig(c){if(!c || !layouts.includes(c.layout??'operator'))throw Error('Invalid Brother CNC layout');this._config={...c,layout:c.layout??'operator'};this._render();}
 set hass(h){this._hass=h;this._render();}
 getCardSize(){return this._config?.layout==='control'?9:6;}
 getGridOptions(){return {columns:12,min_columns:6,rows:'auto'};}
 static getStubConfig(hass){const e=Object.values(hass?.states??{}).find(s=>s.attributes?.brother_key==='diag_connection');return {entity:e?.entity_id??'',layout:'operator'};}
 static getConfigForm(){return {schema:[{name:'entity',required:true,selector:{entity:{filter:[{integration:'brother_cnc',domain:'binary_sensor',device_class:'connectivity'}]}}},{name:'layout',selector:{select:{options:layouts.map(value=>({value,label:labels[value]}))}}},{name:'name',selector:{text:{}}},{name:'subtitle',selector:{text:{}}},{name:'sections',selector:{select:{multiple:true,options:sections.map(value=>({value,label:sectionLabels[value]}))}}},{name:'theme_preset',selector:{select:{options:[{value:'home_assistant',label:'Home Assistant theme'},{value:'industrial_dark',label:'Industrial dark'},{value:'light',label:'Light'},{value:'custom',label:'Custom (theme defaults)'}]}}},...Object.keys(colorFields).map(name=>({name,selector:{color_rgb:{}}})),...Object.entries(sizes).map(([name,[,min,max]])=>({name,selector:{number:{min,max,step:1,mode:'box',unit_of_measurement:'px'}}})),{name:'spindle_max',selector:{number:{min:1,max:100000,mode:'box'}}},{name:'feed_max',selector:{number:{min:1,max:1000000,mode:'box'}}},...Object.keys(labelFields).map(name=>({name,selector:{text:{}}}))],computeLabel:s=>colorFields[s.name]?.[0]??sizes[s.name]?.[4]??(labelFields[s.name]?`${s.name.startsWith('heading_')?'Heading':'Label'}: ${labelFields[s.name]}`:({entity:'Machine connection',layout:'Layout',name:'Card title',subtitle:'Subtitle',sections:'Visible sections',theme_preset:'Theme preset',spindle_max:'Spindle gauge maximum',feed_max:'Feed gauge maximum'})[s.name]??s.name),computeHelper:s=>s.name==='entity'?'Choose the machine’s OPC UA connection sensor.':s.name==='sections'?'Leave empty for the selected layout defaults.':s.name==='subtitle'?'Optional subtitle; leave blank to hide it.':colorFields[s.name]?'Optional override; remove the setting to use the selected theme.':undefined};}
 _render(){if(!this._config||!this._hass)return;
  const c=this._config, {anchor,byKey}=discover(this._hass.states,c.entity);
  const connected=anchor?.state==='on'; const entity=k=>byKey[k];
  const get=k=>connected&&isKnown(entity(k))?entity(k).state:null;
  const attrs=k=>get(k)!==null?entity(k).attributes:{};
  const val=k=>esc(fmt(get(k))); const unit=k=>get(k)===null?'':esc(entity(k)?.attributes?.unit_of_measurement??'');
  const flag=(k,y='On',n='Off')=>get(k)==='on'?y:get(k)==='off'?n:'Unknown';
  const L=label=>esc(customLabel(c,label));
  const row=(label,value)=>`<div class="line"><span>${L(label)}</span><strong>${value}</strong></div>`;
  const tile=(k,label)=>`<div class="tile"><small>${L(label)}</small><b>${val(k)}</b><small>${unit(k)}</small></div>`;
  const gauge=(k,label,max)=>{const n=numeric(get(k)); const f=pct(n,max);return `<div class="tile gauge"><small>${L(label)}</small><svg viewBox="0 0 120 72" aria-hidden="true"><path d="M10 62 A50 50 0 0 1 110 62" pathLength="100"/><path class="arc" d="M10 62 A50 50 0 0 1 110 62" pathLength="100" stroke-dasharray="${f??0} 100"/></svg><b>${val(k)}</b><small>${unit(k)}${max?' · scale '+esc(max):''}</small></div>`;};
  const block=(title,body)=>`<section><h3>${L(title)}</h3>${body}</section>`;
  const counter=n=>{const k=`part_count_${n}`,t=`part_target_${n}`,p=pct(numeric(get(k)),numeric(get(t)));return `<div class="tile"><small>${L(`Counter ${n}`)}</small><b>${val(k)} <small>/ ${val(t)}</small></b>${p===null?'<small>Progress unavailable</small>':`<div class="track"><i style="width:${p}%"></i></div><small>${Math.round(p)}%</small>`}</div>`;};
  const table=(heads,rows)=>`<div class="scroll"><table><thead><tr>${heads.map(x=>`<th>${L(x)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(x=>`<td>${esc(fmt(x))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const builders={
   status:()=>{const n=numeric(get('alarms'));return block('Machine status',`<div class="line"><b>${esc(flag('running','Running','Stopped'))}</b><strong>${val('op_mode')}</strong></div>${row('Program',val('program'))}${row('Executing block',val('block'))}<div class="notice ${n>0?'bad':''}">${n===null?'Alarm status unknown':n===0?'No active alarms reported':`${esc(n)} active alarm(s) · ${esc(attrs('alarms').first_code)}`}</div>`);},
   machining:()=>block('Machining',`<div class="grid">${c.layout==='control'?gauge('spindle_speed','Spindle speed',numeric(c.spindle_max)>0?Number(c.spindle_max):16000)+gauge('feed_rate','Feed rate',numeric(c.feed_max)>0?Number(c.feed_max):10000):tile('spindle_speed','Spindle speed')+tile('feed_rate','Feed rate')}</div>`),
   counters:()=>block('Workpiece counters · NC',`<div class="grid">${[1,2,3,4].map(counter).join('')}</div>`),
   tooling:()=>block('Active tooling',row('Spindle tool',val('spindle_tool'))+row('Tool name',val('tool_spindle_name'))+row('Next tool',val('next_tool'))),
   overrides:()=>block('Overrides',`<div class="grid three">${[['rapid_override','Rapid',100],['feed_override','Feed',200],['spindle_override','Spindle',200]].map(([k,l,m])=>c.layout==='control'?gauge(k,l,m):tile(k,l)).join('')}</div>`),
   panel:()=>block('Panel indications',`<div class="grid three">${[['door_open','Door','Open','Closed'],['estop','E-stop','Active','Inactive'],['coolant','Coolant'],['chip_shower','Washdown'],['opt_stop','Optional stop'],['block_skip','Block skip'],['single_block','Single block'],['dry_run','Dry run'],['machine_lock','Machine lock']].map(([k,l,y,n])=>`<div class="tile"><small>${L(l)}</small><strong>${esc(flag(k,y,n))}</strong></div>`).join('')}</div>`),
   cycle:()=>block('Cycle times',`<div class="grid">${tile('cycle_1','Cycle time 1')}${tile('cutting_1','Cutting time 1')}${tile('cycle_2','Cycle time 2')}${tile('cutting_2','Cutting time 2')}</div><small>Enable PRDD2 for these readings.</small>`),
   position:()=>{const a=attrs('position_list'), keys=[...new Set(['machine','absolute','relative','remaining'].flatMap(k=>Object.keys(a[k]??{})))];const modal=attrs('modal_codes');return block('Axis positions',keys.length?table(['Axis','Machine','Absolute','Relative','Remaining'],keys.map(k=>[k,...['machine','absolute','relative','remaining'].map(t=>a[t]?.[k])]))+row('G modal groups',esc(JSON.stringify(modal.g_codes??null)))+row('M modal groups',esc(JSON.stringify(modal.m_codes??null))):'<p>Position data unavailable.</p>');},
   tools:()=>{const tools=attrs('tool_list').tools;if(!Array.isArray(tools))return block('Tool database','<p>Tool data unavailable. Enable TOLN and Tool list.</p>'); const rows=filterTools(tools,this._query,this._sort);let fields=this._allFields?toolFields.concat([...new Set(tools.flatMap(t=>Object.keys(t??{})))].filter(k=>!toolFields.some(([f])=>f===k)).map(k=>[k,k.replaceAll('_',' ')])):toolFields.filter(([k])=>['tool','name','length','tool_life'].includes(k));return block('Tool database',`<div class="toolbar"><input id="search" aria-label="Search tools" placeholder="Tool number or name" value="${esc(this._query)}"><select id="sort" aria-label="Sort tools">${toolFields.map(([k,l])=>`<option value="${k}" ${k===this._sort?'selected':''}>${esc(l)}</option>`).join('')}</select><label><input type="checkbox" id="fields" ${this._allFields?'checked':''}> All fields</label></div><small>${rows.length} / ${tools.length} records · Life units vary by tool</small>${table(fields.map(([,l])=>l),rows.map(r=>fields.map(([k])=>r[k])))}`);},
   diagnostics:()=>block('OPC UA diagnostics',row('Connection',connected?'Connected':anchor?.state==='off'?'Disconnected':'Unknown')+row('Read time',`${val('diag_read_time')} ${unit('diag_read_time')}`)+row('Paused nodes',val('diag_paused'))+row('Read requests',esc(attrs('diag_read_time').read_requests))+row('Reconnects',esc(attrs('diag_read_time').reconnects))+row('Last batch size',esc(attrs('diag_read_time').last_batch_size))+row('Last error',esc(anchor?.attributes?.last_error||'—'))+table(['Tag','Status'],Object.entries(attrs('diag_read_time').tags??{})))
  };
  const selected=Array.isArray(c.sections)&&c.sections.length?c.sections.filter(s=>sections.includes(s)):defaults[c.layout];
  const header=`<header><div>${typeof c.subtitle==='string'&&c.subtitle.trim()?`<small>${esc(c.subtitle)}</small>`:''}<h2>${esc(c.name||anchor?.attributes?.machine_name||'Brother CNC')}</h2></div><span class="connection ${connected?'good':'bad'}">${connected?'Connected':anchor?.state==='off'?'Disconnected':'Unknown'}</span></header>`;
  const content=!anchor?'<p>Select a Brother OPC UA connection entity from v0.4.3 or newer.</p>':!connected?'<div class="notice bad">Connection not confirmed. Live machine values hidden.</div>':selected.map(k=>builders[k]()).join('');
  const html=`<style>:host{display:block;${appearance(c)}}ha-card{background:var(--bc-bg);font-size:var(--bc-body);padding:16px;box-sizing:border-box;color:var(--bc-text)}header,.line,.toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}h2{margin:3px 0;font-size:var(--bc-title)}h3{font-size:var(--bc-heading);margin:0 0 10px;text-transform:uppercase;letter-spacing:.04em}small,.line span{font-size:var(--bc-label);color:var(--bc-muted)}section{border-top:1px solid var(--bc-line);padding-top:14px;margin-top:14px}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.three{grid-template-columns:repeat(3,minmax(0,1fr))}.tile{display:flex;flex-direction:column;gap:5px;padding:10px;background:var(--bc-tile);border-radius:9px;overflow-wrap:anywhere}.tile b{font-size:var(--bc-value);font-variant-numeric:tabular-nums}.tile strong{font-size:var(--bc-body)}.gauge{text-align:center;align-items:center}.gauge svg{width:100%;max-width:145px;height:auto;fill:none;stroke:var(--bc-line);stroke-width:10;stroke-linecap:round}.gauge .arc{stroke:var(--bc-accent)}.track{height:6px;background:var(--bc-line);border-radius:6px;overflow:hidden}.track i{display:block;background:var(--bc-accent);height:100%}.line{padding:5px 0}.line strong{overflow-wrap:anywhere}.notice{padding:9px;border:1px solid var(--bc-line);border-radius:6px;margin-top:8px}.bad{border-color:var(--bc-error);color:var(--bc-error)}.connection{font-size:var(--bc-label);font-weight:600;color:var(--bc-muted)}.good{color:var(--bc-good)}.scroll{overflow:auto;max-height:420px}table{border-collapse:collapse;width:100%;font-size:var(--bc-body)}td,th{text-align:left;padding:7px;white-space:nowrap;border-bottom:1px solid var(--bc-line)}th{position:sticky;top:0;background:var(--bc-bg)}.toolbar{justify-content:flex-start;margin-bottom:9px}.toolbar input:not([type=checkbox]),.toolbar select{min-width:0;max-width:100%;padding:7px;font-size:var(--bc-label);color:var(--bc-text);background:var(--bc-bg);border:1px solid var(--bc-line);border-radius:5px}</style><ha-card>${header}${content}</ha-card>`;
  if(this._last===html)return;this._last=html;
  const active=this.shadowRoot.activeElement;const focus=active?.id;const selection=focus==='search'?[active.selectionStart,active.selectionEnd]:null;const scroll=this.shadowRoot.querySelector('.scroll')?.scrollTop??0;
  this.shadowRoot.innerHTML=html;
  const q=this.shadowRoot.getElementById('search'), sort=this.shadowRoot.getElementById('sort'), fields=this.shadowRoot.getElementById('fields');
  if(q)q.oninput=e=>{this._query=e.target.value;this._render();};if(sort)sort.onchange=e=>{this._sort=e.target.value;this._render();};if(fields)fields.onchange=e=>{this._allFields=e.target.checked;this._render();};
  if(focus){const f=this.shadowRoot.getElementById(focus);f?.focus();if(selection&&f)f.setSelectionRange(...selection);}const sc=this.shadowRoot.querySelector('.scroll');if(sc)sc.scrollTop=scroll;
 }
}
if(!customElements.get('brother-cnc-card'))customElements.define('brother-cnc-card',BrotherCNCCard);
window.customCards=window.customCards||[];
if(!window.customCards.some(c=>c.type==='brother-cnc-card'))window.customCards.push({type:'brother-cnc-card',name:'Brother CNC',description:'Select one CNC connection, then choose a monitoring layout.',preview:false,getEntitySuggestion:(h,id)=>h.states[id]?.attributes?.brother_key==='diag_connection'?{config:{type:'custom:brother-cnc-card',entity:id,layout:'operator'}}:null});
