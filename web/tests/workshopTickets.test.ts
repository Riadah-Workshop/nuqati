import { test } from 'node:test';
import assert from 'node:assert/strict';
import { aboutText, ageText, counters, eventText, filterTickets, isOverdue, newTicketProblem, priorityText, riyadhDay, sourceText, statusText, type Ticket } from '../src/workshopTicketsUi.ts';

const ticket = (over:Partial<Ticket>):Ticket => ({id:1,company_id:1,driver_id:5,vehicle_id:7,driver_name:'Sara',plate_number:'ABC 1200',category:'mechanic',title:'',description:'Oil leak',
  latitude:null,longitude:null,status:'new',resolution_note:'',priority:'medium',assignee:'',due_on:'2026-12-10',cost:null,source:'driver',opened_by_name:null,reminder_id:null,resolved_at:null,
  created_at:'2026-12-07T06:00:00Z',updated_at:'2026-12-07T06:00:00Z',...over});
const TODAY = '2026-12-07';

test('the day is the Saudi day, wherever the browser is', () => {
  assert.equal(riyadhDay(new Date('2026-12-07T20:59:00Z')), '2026-12-07');
  assert.equal(riyadhDay(new Date('2026-12-07T21:00:00Z')), '2026-12-08');
});

test('overdue is an open ticket past its day', () => {
  assert.equal(isOverdue(ticket({due_on:'2026-12-06'}),TODAY), true);
  assert.equal(isOverdue(ticket({due_on:TODAY}),TODAY), false);
  assert.equal(isOverdue(ticket({due_on:'2026-12-01',status:'resolved'}),TODAY), false);
  assert.equal(isOverdue(ticket({due_on:null}),TODAY), false);
});

test('the counters of the page', () => {
  const c = counters([ticket({}),ticket({status:'assigned'}),ticket({status:'in_progress',due_on:'2026-12-01'}),ticket({status:'awaiting_parts'}),ticket({status:'at_workshop'}),
    ticket({status:'resolved',due_on:'2026-12-01'}),ticket({status:'cancelled'})],TODAY);
  assert.deepEqual(c, {open:5,new:1,working:2,awaiting_parts:1,at_workshop:1,resolved:1,overdue:1});
});

test('the list: open first, then by priority, then the oldest; and it can be narrowed', () => {
  const all = [ticket({id:1,priority:'low'}),ticket({id:2,priority:'critical'}),ticket({id:3,status:'resolved',priority:'critical'}),ticket({id:4,priority:'critical'}),
    ticket({id:5,status:'in_progress',priority:'high',assignee:'Khalid',due_on:'2026-12-01'})];
  const none = {search:'',status:'all',priority:'all',tile:''} as const;
  assert.deepEqual(filterTickets(all,none,TODAY).map(t=>t.id), [2,4,5,1,3]);
  assert.deepEqual(filterTickets(all,{...none,tile:'overdue'},TODAY).map(t=>t.id), [5]);
  assert.deepEqual(filterTickets(all,{...none,tile:'working'},TODAY).map(t=>t.id), [5]);
  assert.deepEqual(filterTickets(all,{...none,priority:'critical',status:'new'},TODAY).map(t=>t.id), [2,4]);
  assert.deepEqual(filterTickets(all,{...none,search:'khalid'},TODAY).map(t=>t.id), [5]);
  assert.deepEqual(filterTickets(all,{...none,search:'3'},TODAY).map(t=>t.id), [3]);
  assert.equal(filterTickets(all,{...none,search:'abc 1200'},TODAY).length, 5);
});

test('age: how long it has been open, or how long it took', () => {
  const now = new Date('2026-12-07T09:30:00Z');
  assert.equal(ageText(ticket({created_at:'2026-12-07T09:00:00Z'}),now,'en'), '30 min');
  assert.equal(ageText(ticket({}),now,'en'), '4 h');
  assert.equal(ageText(ticket({created_at:'2026-12-01T09:30:00Z'}),now,'en'), '6 d');
  assert.equal(ageText(ticket({status:'resolved',created_at:'2026-12-01T09:30:00Z',resolved_at:'2026-12-03T09:30:00Z'}),now,'en'), '2 d');
  assert.equal(ageText(ticket({created_at:'2026-12-08T09:30:00Z'}),now,'ar'), '0 د');
});

test('what a ticket is about and where it came from', () => {
  assert.equal(aboutText(ticket({title:'Gearbox noise'}),'en'), 'Gearbox noise');
  assert.equal(aboutText(ticket({}),'en'), 'Oil leak');
  assert.equal(aboutText(ticket({description:'',category:'towing'}),'en'), 'Towing');
  assert.equal(sourceText(ticket({}),'en'), 'Sent by the driver Sara');
  assert.equal(sourceText(ticket({source:'manager',opened_by_name:'Riad'}),'en'), 'Opened by Riad');
  assert.match(sourceText(ticket({source:'reminder',opened_by_name:'Riad'}),'en'), /service reminder · Riad/);
});

test('the timeline is read in words, in both languages', () => {
  assert.equal(eventText({kind:'opened',from_value:'',to_value:'new'},'en'), 'Ticket opened');
  assert.equal(eventText({kind:'status',from_value:'new',to_value:'at_workshop'},'en'), 'State: New → At workshop');
  assert.equal(eventText({kind:'priority',from_value:'medium',to_value:'critical'},'en'), 'Priority: Medium → Critical');
  assert.equal(eventText({kind:'assign',from_value:'',to_value:'Khalid'},'en'), 'Assigned to Khalid');
  assert.equal(eventText({kind:'assign',from_value:'Khalid',to_value:''},'en'), 'Assignee removed');
  assert.equal(eventText({kind:'due',from_value:'',to_value:'2026-12-10'},'en'), 'Due day: 2026-12-10');
  assert.equal(eventText({kind:'cost',from_value:'',to_value:'350.0'},'en'), 'Cost: 350.0 SAR');
  assert.equal(eventText({kind:'note',from_value:'',to_value:''},'ar'), 'ملاحظة');
  assert.equal(statusText('awaiting_parts','ar'), 'بانتظار القطع');
  assert.equal(priorityText('high','ar'), 'عالية');
});

test('a new ticket needs a vehicle, a driver when the vehicle has none, and something to say', () => {
  const draft = {vehicle:'7',driver:'',needsDriver:false,title:'Check brakes',description:''};
  assert.equal(newTicketProblem(draft,'en'), '');
  assert.match(newTicketProblem({...draft,vehicle:''},'en'), /vehicle/);
  assert.match(newTicketProblem({...draft,needsDriver:true},'en'), /no driver/);
  assert.equal(newTicketProblem({...draft,needsDriver:true,driver:'5'},'en'), '');
  assert.match(newTicketProblem({...draft,title:'  '},'en'), /about/);
  assert.equal(newTicketProblem({...draft,title:'',description:'Noise'},'en'), '');
});
