import re
import subprocess
import unittest

from src.booking_tracking import EVENT_ID_JS, repair_body
from src.server_tags import build_server_event_trigger, build_facebook_capi_purchase_tag


class BookingTrackingTests(unittest.TestCase):
    def test_production_capi_preserves_sender_and_requires_consent_without_test_code(self):
        tag={'name':'Facebook CAPI - Purchase','type':'existing-template','firingTriggerId':['23'],
             'parameter':[{'key':'accessToken','type':'template','value':'{{Existing Token}}'},
                          {'key':'testId','value':'{{Test Code}}'}, {'key':'adStorageConsent','value':'optional'}]}
        fixed=repair_body('server',tag)
        params={p['key']:p.get('value') for p in fixed['parameter']}
        self.assertNotIn('testId',params)
        self.assertEqual(params['adStorageConsent'],'required')
        self.assertEqual(params['accessToken'],'{{Existing Token}}')
        self.assertEqual(fixed['firingTriggerId'],['23'])
        self.assertEqual(tag['parameter'][1]['key'],'testId')
        self.assertEqual(repair_body('server',fixed),fixed)

    def test_server_trigger_uses_server_builtins_and_ga4_client(self):
        trigger=build_server_event_trigger('purchase','SS - Purchase Event')
        self.assertEqual(trigger['type'],'always')
        values=[tuple(p['value'] for p in f['parameter']) for f in trigger['filter']]
        self.assertEqual(values,[('{{Event Name}}','purchase'),('{{Client Name}}','GA4')])
        self.assertNotIn('customEventFilter',trigger)
        params={p['key']:p.get('value') for p in build_facebook_capi_purchase_tag('23')['parameter']}
        self.assertNotIn('testId',params)
        self.assertEqual(params['adStorageConsent'],'required')

    def test_callback_trigger_includes_only_confirmed_success_events(self):
        t={'name':'CE - conversion','type':'customEvent','customEventFilter':[{'type':'equals','parameter':[
            {'key':'arg0','value':'{{_event}}'},{'key':'arg1','value':'conversion'}]}]}
        fixed=repair_body('web',t)
        pattern=fixed['customEventFilter'][0]['parameter'][1]['value']
        for success in ('conversion','generate_lead'):self.assertRegex(success,pattern)
        for attempt in ('form_start','form_error','booking_step','purchase'):self.assertIsNone(re.fullmatch(pattern,attempt))

    def test_purchase_id_ignores_stale_lead_id_and_lead_reuses_same_event_id(self):
        js=EVENT_ID_JS
        replacements={'{{Event}}':'event','{{DLV - transaction_id}}':'booking',
                      '{{DLV - event_id}}':'lead','{{Event ID}}':'fallback'}
        for key,value in replacements.items():js=js.replace(key,value)
        source=f"const id={js};\n"
        source+="""
const assert=require('node:assert/strict');
let event='purchase', booking='booking-1', lead='stale-lead', fallback='fallback';
assert.equal(id(),'booking_booking-1');
lead='another-old-lead'; assert.equal(id(),'booking_booking-1');
booking=undefined; assert.equal(id(),undefined);
event='conversion'; lead='lead-1'; assert.equal(id(),'lead-1');
event='generate_lead'; lead=undefined; assert.equal(id(),'fallback');
"""
        subprocess.run(['node','-e',source],check=True,capture_output=True,text=True)

    def test_browser_lead_passes_dedup_id_in_options_not_event_properties(self):
        fixed=repair_body('web',{'name':'Meta Pixel - Lead','parameter':[]})
        html=fixed['parameter'][0]['value']
        self.assertIn('}, { eventID: {{CFB Conversion Event ID}} }',html)
        self.assertNotIn('event_id:',html)


if __name__=='__main__':unittest.main()
