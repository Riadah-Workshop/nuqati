// Reports with vehicles and drivers apart (21 December 2026): how the two RAG reports are asked for and shown.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const rag = readFileSync(new URL('../src/FlexibleRag.tsx', import.meta.url), 'utf8');
const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');

test('the RAG report is asked for drivers or for vehicles, and opens on drivers as before', () => {
  assert.match(rag, /useState<'driver'\|'vehicle'>\('driver'\)/);
  assert.match(rag, /new URLSearchParams\(\{company_id:String\(companyId\),view,subject\}\)/);
  assert.match(rag, /<option value="driver">\{ar\?'السائقين \(من هواتفهم\)':'Drivers \(from their phones\)'\}<\/option><option value="vehicle">/);
  assert.match(rag, /setSubject\(e\.target\.value as 'driver'\|'vehicle'\);setData\(null\)/, 'changing the subject clears the old answer');
});

test('a vehicle row shows its source and the kilometres that are not scored, and says why there is no score', () => {
  assert.match(rag, /const byVehicle=data\?\.subject==='vehicle';/, 'the table follows what the server answered, not what is selected now');
  assert.match(rag, /\{byVehicle\?r\.plate_number:r\.driver_name\}/);
  assert.match(rag, /\{byVehicle&&<td>\{r\.unscored_km\|\|'—'\}<\/td>\}/);
  assert.match(rag, /reason==='device_events_not_read_yet'\?\(ar\?'[^']+':'Events from the tracker or dashcam are not read yet'\)/);
  assert.match(rag, /\['Vehicle','Source','Period','Trips','Distance \(km\)','Scored \(km\)','Not scored \(km\)','RAG score \(lower better\)','RAG'\]/);
});

test('the monthly report lists the vehicles under the drivers and exports the two RAG reports apart', () => {
  assert.match(app, /\(\['vehicles','utilization','rag','vehicle_rag','violations'\] as const\)/);
  assert.match(app, /rag:lang==='en'\?'Monthly RAG score: drivers':'[^']+',vehicle_rag:lang==='en'\?'Monthly RAG score: vehicles':'[^']+'/);
  assert.match(app, /data-monthly-vehicles/);
  assert.match(app, /monthlyReport\.vehicles\.map\(\(v:any\)=><tr key=\{v\.vehicle_id\}><td>\{v\.plate_number\}<\/td>/);
});
