// Offline frontend render and discovery checks (mock DOM, not a real HA browser).
const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');const path=require('node:path');
const root=path.resolve(__dirname,'..');const source=fs.readFileSync(path.join(root,'custom_components/brother_cnc/frontend/brother-cnc-card.js'),'utf8');
class HTMLElement{attachShadow(){this.shadowRoot={innerHTML:'',querySelector:()=>null,getElementById:()=>null};}}
const registered={};const ctx=vm.createContext({HTMLElement,customElements:{get:k=>registered[k],define:(k,v)=>registered[k]=v},window:{},console});
vm.runInContext(source+'\nthis.api={discover,filterTools,pct,esc,appearance,customLabel,colorValue};',ctx);
const Card=registered['brother-cnc-card'];const states={};
function put(id,key,mid,state,attrs={}){states[id]={entity_id:id,state:String(state),attributes:{...attrs,brother_machine_id:mid,brother_key:key}};}
put('binary_sensor.a','diag_connection','a','on',{machine_name:'M300 <img onerror=bad>'});put('binary_sensor.b','diag_connection','b','on');put('sensor.renamed_rpm','spindle_speed','a',8000,{unit_of_measurement:'rpm'});put('sensor.other_rpm','spindle_speed','b',99999);put('sensor.a_feed','feed_rate','a',1200);put('sensor.count','part_count_1','a',12);put('sensor.target','part_target_1','a',50);put('sensor.tool_list','tool_list','a',2,{tools:[{tool:12,name:'<img onerror=bad>',length:123.4,tool_life:57},{tool:14,name:'DRILL 6',length:98.1,tool_life:80}]});put('sensor.alarms','alarms','a',0);put('binary_sensor.running','running','a','on');put('sensor.axis','position_list','a',1,{machine:{X:0},absolute:{X:25}});
const c=new Card();for(const layout of ['operator','control','production','tools','position','diagnostics']){c.setConfig({entity:'binary_sensor.a',layout});c.hass={states};assert(c.shadowRoot.innerHTML.includes('Connected'));assert(!c.shadowRoot.innerHTML.includes('99999'));assert(!c.shadowRoot.innerHTML.includes('<img onerror=bad>'));}
c.setConfig({entity:'binary_sensor.a',layout:'control'});assert(c.shadowRoot.innerHTML.includes('8000'));assert(c.shadowRoot.innerHTML.includes('24%'));assert(c.shadowRoot.innerHTML.includes('Unknown'));assert(!c.shadowRoot.innerHTML.includes('99999'));
c.setConfig({entity:'binary_sensor.a',layout:'tools'});assert(c.shadowRoot.innerHTML.includes('DRILL 6'));assert(c.shadowRoot.innerHTML.includes('&lt;img'));c._query='drill';c._render();assert(c.shadowRoot.innerHTML.includes('1 / 2 records'));assert(!c.shadowRoot.innerHTML.includes('&lt;img onerror=bad&gt;</td>'));
assert.equal(ctx.api.pct(5,0),null);assert.equal(ctx.api.pct(12,50),24);assert.equal(ctx.api.discover(states,'binary_sensor.a').byKey.spindle_speed.entity_id,'sensor.renamed_rpm');put('sensor.duplicate','spindle_speed','a',2);assert.equal(ctx.api.discover(states,'binary_sensor.a').byKey.spindle_speed,undefined);delete states['sensor.duplicate'];
// Disconnect and stale data must not be rendered, even if source states haven't changed yet.
states['binary_sensor.a'].state='off';c.setConfig({entity:'binary_sensor.a',layout:'operator'});c.hass={states};assert(c.shadowRoot.innerHTML.includes('Live machine values hidden'));assert(!c.shadowRoot.innerHTML.includes('8000'));
c.setConfig({entity:'sensor.renamed_rpm',layout:'operator'});assert(c.shadowRoot.innerHTML.includes('Select a Brother OPC UA connection'));
assert.equal(Card.getStubConfig({states}).entity,'binary_sensor.a');assert.equal(ctx.window.customCards.length,1);
console.log('PASS: six layouts, stable machine isolation, renamed entities, duplicate keys, missing values, escaped strings, tool search, zero target, disconnected stale values');

// Appearance options, theme fallbacks, scoped CSS and safe display labels.
states['binary_sensor.a'].state='on';
c.setConfig({entity:'binary_sensor.a',layout:'control',name:'Cell 4',subtitle:'Night shift',theme_preset:'industrial_dark',accent_color:[15,180,100],background_color:'#112233',value_size:32,label_spindle_speed:'Actual RPM',heading_machining:'Live readings',labels:{'Door':'Front door','Counter 1':'Job A'}});
c.hass={states};let html=c.shadowRoot.innerHTML;
for(const x of ['--bc-bg:#112233','--bc-accent:rgb(15,180,100)','--bc-value:32px','--bc-tile:#272d36','Actual RPM','Live readings','Job A','Front door','Cell 4','Night shift'])assert(html.includes(x),x);
const other=new Card();other.setConfig({entity:'binary_sensor.a',layout:'operator',theme_preset:'light'});other.hass={states};assert(other.shadowRoot.innerHTML.includes('--bc-bg:#ffffff'));assert(!other.shadowRoot.innerHTML.includes('Actual RPM'));
c.setConfig({entity:'binary_sensor.a',layout:'control',accent_color:'red;}<script>alert(1)</script>',tile_color:[0,1,999],value_size:10000,title_size:-1,label_spindle_speed:'<img onerror=bad>',labels:{'Machine status':'<script>bad</script>'}});
html=c.shadowRoot.innerHTML;assert(!html.includes('<script>'));assert(!html.includes('<img onerror=bad>'));assert(html.includes('&lt;img onerror=bad&gt;'));assert(html.includes('--bc-value:48px'));assert(html.includes('--bc-title:14px'));assert(html.includes('--bc-accent:var(--primary-color)'));assert(html.includes('--bc-tile:var(--secondary-background-color)'));
assert.equal(ctx.api.colorValue('#abc'),'#abc');assert.equal(ctx.api.colorValue([0,1,255]),'rgb(0,1,255)');assert.equal(ctx.api.colorValue([1.5,2,3]),null);assert.equal(ctx.api.customLabel({label_spindle_speed:'Visual wins',labels:{'Spindle speed':'YAML'}},'Spindle speed'),'Visual wins');
const schema=Card.getConfigForm().schema;assert(schema.some(x=>x.name==='accent_color'&&x.selector.color_rgb));assert(schema.some(x=>x.name==='label_spindle_speed'));assert(schema.some(x=>x.name==='value_size'&&x.selector.number));
states['binary_sensor.a'].state='off';c.hass={states};assert(c.shadowRoot.innerHTML.includes('Live machine values hidden'));assert(!c.shadowRoot.innerHTML.includes('8000'));
console.log('PASS: RGB and hex colors, per-card isolation, presets, typography bounds, custom labels, escaped strings, visual editor schema, disconnected display');

// v0.4.4: clean headers, no fixed disclaimer/footer, optional escaped subtitles.
states['binary_sensor.a'].state='on';
for(const layout of ['operator','control','production','tools','position','diagnostics']){
 c.setConfig({entity:'binary_sensor.a',layout});c.hass={states};const html=c.shadowRoot.innerHTML;
 assert(!html.includes('BROTHER CNC · READ ONLY'));assert(!html.includes('Not a safety-rated display'));assert(!html.includes('class="foot"'));assert(html.includes('Connected'));
 const header=html.match(/<header>[\s\S]*?<\/header>/)[0];assert(!header.includes('<small>'));
}
c.setConfig({entity:'binary_sensor.a',subtitle:'<Cell 1>',layout:'control'});assert(c.shadowRoot.innerHTML.includes('<small>&lt;Cell 1&gt;</small>'));
c.setConfig({entity:'binary_sensor.a',subtitle:'  ',layout:'control'});assert(!c.shadowRoot.innerHTML.match(/<header>[\s\S]*?<\/header>/)[0].includes('<small>'));
states['binary_sensor.a'].state='off';c.hass={states};assert(c.shadowRoot.innerHTML.includes('Live machine values hidden'));assert(!c.shadowRoot.innerHTML.includes('8000'));
console.log('PASS: all six clean layouts, optional escaped subtitle, disconnected warning retained');
// v0.4.5 alarm layout, history search and missing data handling.
states['binary_sensor.a'].state='on';put('sensor.alarms','alarms','a',2,{alarm_count:1,operator_message_count:1,alarms:[{code:'NC2004',message:'Synthetic parameter issue',cause:'<img onerror=bad>',solution:'Reference only',stop_level:4,reset_level:2,source:'fixture',page:1},{code:'OM1234',message:'Synthetic operator message'}],loading_alarms:[{slot:1,raw:'loader'}]});
put('sensor.hist','alarm_history','a',2,{entries:[{code:'NC2004',message:'Synthetic parameter issue',date:'20261215140000'},{code:'SV1234',message:'Synthetic servo issue',date:'20261215130000'}]});
c.setConfig({entity:'binary_sensor.a',layout:'alarms'});c.hass={states};assert(c.shadowRoot.innerHTML.includes('NC2004'));assert(c.shadowRoot.innerHTML.includes('Operator messages'));assert(c.shadowRoot.innerHTML.includes('SV1234'));assert(c.shadowRoot.innerHTML.includes('&lt;img onerror=bad&gt;'));assert(!c.shadowRoot.innerHTML.includes('<img onerror=bad>'));c._alarmQuery='NC2004';c._render();assert(!c.shadowRoot.innerHTML.includes('SV1234'));states['binary_sensor.a'].state='off';c.hass={states};assert(!c.shadowRoot.innerHTML.includes('NC2004'));
console.log('PASS: seventh layout, alarm details, OM breakdown, history filter, escaped text, stale alarm suppression');
