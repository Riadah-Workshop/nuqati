"""Driver app, Passenger / Driver button (December 2026). Source checks; CI compiles the Dart and runs the rule's and the button's
tests in driver_app/test/driving_board_test.dart."""
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (APP / "nuqati_adaptive.dart").read_text(encoding="utf-8")
TESTS = (APP / "test" / "driving_board_test.dart").read_text(encoding="utf-8")


def test_the_rule_and_the_button_sit_with_the_shared_widgets_above_the_app_icon_painter():
    marker = ADAPTIVE.index("class NuqatiMarkPainter")
    for name in ("bool nuqatiPassengerResolve({", "class NuqatiPassengerButton extends StatelessWidget", "const Duration nuqatiPassengerAfterEnd = Duration(seconds: 30);"):
        assert name in ADAPTIVE[:marker], name


def test_passenger_on_is_orange_and_off_is_light_orange_in_three_languages():
    button = ADAPTIVE[ADAPTIVE.index("class NuqatiPassengerButton"):ADAPTIVE.index("class NuqatiMarkPainter")]
    assert "static const Color orange = Color(0xffea580c);" in button and "static const Color lightOrange = Color(0xfffed7aa);" in button
    assert "final Color color = on ? orange : lightOrange;" in button and "green" not in button, "no green Driver mode any more"
    assert "_t('Passenger Mode ON', 'وضع الراكب: مفعّل', 'مسافر موڈ آن') : _t('Passenger Mode OFF', 'وضع الراكب: متوقف', 'مسافر موڈ آف')" in button


def test_the_mark_goes_up_with_the_trips_start_and_finish():
    assert "'recorded_vehicle_id':trip['vehicle_id'],'passenger':await nuqatiPassengerForTrip(db,localId)}));" in MAIN
    assert "body:jsonEncode({'ended_at':trip['ended_at'],'passenger':asPassenger}));" in MAIN
    finish = MAIN[MAIN.index("final asPassenger=await nuqatiPassengerForTrip(db,localId);"):]
    assert finish.index("trip_finish status") < finish.index("await nuqatiPassengerTripUploaded(db,localId,remoteId,asPassenger);"), "noted only after the server took the finish"


def test_a_press_changes_the_running_trip_or_the_one_that_just_ended_otherwise_the_next():
    target = MAIN[MAIN.index("Future<Map<String,Object?>?> nuqatiPassengerTarget("):MAIN.index("Future<NuqatiPassengerView> nuqatiPassengerViewNow(")]
    assert "if(row['ended_at']==null)return {'local_id':row['local_id'],'remote_id':row['remote_id'],'scope':'trip'};" in target
    assert target.count("now.difference(ended)<=nuqatiPassengerAfterEnd") == 2, "a trip still on the phone, and one already uploaded"
    assert "driver_id=? AND company_id=?" in target, "only this driver's trips"
    pressed = MAIN[MAIN.index("Future<int?> nuqatiPassengerPressed("):MAIN.index("Future<void> nuqatiPassengerTripUploaded(")]
    assert "await db.insert('passenger_presses',{'at':now,'passenger':passenger?1:0});" in pressed
    assert "conflictAlgorithm:ConflictAlgorithm.replace" in pressed


def test_a_passenger_press_does_not_reach_the_trip_after():
    uploaded = MAIN[MAIN.index("Future<void> nuqatiPassengerTripUploaded("):MAIN.index("Future<void> bindTripOwner(")]
    assert "if(passenger)await db.insert('passenger_presses',{'at':now,'passenger':0});" in uploaded
    assert "nuqatiPassengerArmedFor = Duration(hours: 2)" in ADAPTIVE


def test_the_server_is_told_at_once_when_it_knows_the_trip_and_a_refusal_is_shown():
    toggle = MAIN[MAIN.index(" Future<void> togglePassenger() async {"):MAIN.index(" Widget passengerButton()=>")]
    assert "'$api/api/v1/mobile/trips/$remote/passenger'" in toggle and "body:jsonEncode({'passenger':wanted})" in toggle
    assert "if(r.statusCode==409){" in toggle and "can now only be changed by your manager" in toggle
    assert "PASSENGER_NOT_SENT" in toggle, "offline: the choice still goes up with the trip"


def test_the_button_is_on_the_driving_page_and_on_home_and_is_refreshed():
    # December 2026: on Home only (it was also on the Driving page), as a plain button directly above the workshop button, no card
    assert MAIN.count("passengerButton()") == 2, "defined once, shown on Home"
    # each of the two is drawn only while the company has it on (company features, December 2026)
    plain = "if(featureOn('passenger_mode'))Padding(key:const Key('passenger-plain'),padding:const EdgeInsets.only(bottom:10),child:passengerButton()),\n  if(featureOn('workshop_help'))action(tr('Request workshop help'"
    assert plain in MAIN and "panel(child:passengerButton())" not in MAIN
    driving = MAIN[MAIN.index(" Widget drivingPage(BoxConstraints box){"):MAIN.index("NuqatiDrivingBoard(")]
    assert "passengerButton()" not in driving
    button = ADAPTIVE[ADAPTIVE.index("class NuqatiPassengerButton"):ADAPTIVE.index("// Passenger accounts (December 2026)")]
    assert "constraints: const BoxConstraints(minWidth: double.infinity, minHeight: 50)," in button and "BorderRadius.circular(12)" in button, \
        "the size and corners of the app's other full-width buttons"
    assert "Icons.airline_seat_recline_normal" not in button and "InkWell(" not in button
    assert "passengerTimer=Timer.periodic(const Duration(seconds:5),(_)=>unawaited(refreshPassenger()));" in MAIN and "passengerTimer?.cancel();" in MAIN


def test_dart_tests_cover_the_rule_and_the_button():
    for name in ("passenger: a press before the trip holds for that trip, and only for one trip", "passenger: a press during the trip, or up to 30 seconds after it ended, applies; later it does not",
                 "passenger: a press that was never followed by a trip is forgotten after two hours", "passenger button fits:"):
        assert name in TESTS, name


def test_passenger_mode_cannot_be_turned_off_during_a_trip_and_turning_it_on_is_asked_once():
    """December 2026, asked for: one press; no way back to driving until the trip is done; a message says so."""
    assert "bool nuqatiPassengerLocked(NuqatiPassengerView view) => view.passenger && view.scope != 'next';" in ADAPTIVE
    toggle = MAIN[MAIN.index(" Future<void> togglePassenger() async {"):MAIN.index(" Widget passengerButton()=>")]
    locked = toggle.index("if(nuqatiPassengerLocked(passengerView)){")
    assert locked < toggle.index("final wanted=!passengerView.passenger;"), "the lock is looked at before anything is changed"
    refusal = toggle[locked:toggle.index("final wanted=!passengerView.passenger;")]
    assert "You cannot turn Passenger Mode off until this trip is done." in refusal and "return;" in refusal
    assert "nuqatiPassengerPressed(" not in refusal and "nuqatiHttpPost(" not in refusal, "nothing is written or sent"
    assert "if(wanted&&passengerView.scope!='next'){" in toggle and "if(sure!=true||!mounted)return;" in toggle
    assert toggle.index("if(sure!=true||!mounted)return;") < toggle.index("nuqatiPassengerPressed(db,wanted)")
