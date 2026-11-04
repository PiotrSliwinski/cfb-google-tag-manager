"""Small, reviewable repairs for the existing CFB booking event pipeline."""
from copy import deepcopy

EVENT_ID_NAME = 'CFB Conversion Event ID'
EVENT_ID = '{{' + EVENT_ID_NAME + '}}'
EVENT_ID_JS = """function() {
  if ({{Event}} === 'purchase') {
    var id = {{DLV - transaction_id}};
    return typeof id === 'string' && id ? 'booking_' + id : undefined;
  }
  return {{DLV - event_id}} || {{Event ID}};
}"""


def parameter(body, key, value, kind='template'):
    entries = body.setdefault('parameter', [])
    old = next((p for p in entries if p.get('key') == key), None)
    if old is None:
        entries.append({'type': kind, 'key': key, 'value': value})
    else:
        old.update(type=kind, value=value)


def event_parameter(tag, name, value):
    table = next(p for p in tag['parameter'] if p['key'] == 'eventSettingsTable')
    row = next((p for p in table.get('list', []) if any(
        x.get('key') == 'parameter' and x.get('value') == name for x in p.get('map', []))), None)
    if row is None:
        table.setdefault('list', []).append({'type': 'map', 'map': [
            {'type': 'template', 'key': 'parameter', 'value': name},
            {'type': 'template', 'key': 'parameterValue', 'value': value},
        ]})
    else:
        next(p for p in row['map'] if p['key'] == 'parameterValue')['value'] = value


def server_trigger(trigger, event):
    out = deepcopy(trigger)
    out.pop('customEventFilter', None)
    out['type'] = 'always'
    out['filter'] = [
        {'type': 'equals', 'parameter': [
            {'type': 'template', 'key': 'arg0', 'value': '{{Event Name}}'},
            {'type': 'template', 'key': 'arg1', 'value': event},
        ]},
        {'type': 'equals', 'parameter': [
            {'type': 'template', 'key': 'arg0', 'value': '{{Client Name}}'},
            {'type': 'template', 'key': 'arg1', 'value': 'GA4'},
        ]},
    ]
    return out


def repair_body(kind, resource):
    """Return a changed copy; IDs, unrelated parameters and senders survive."""
    out = deepcopy(resource)
    name = out['name']
    if kind == 'web' and name == EVENT_ID_NAME:
        out.update(type='jsm', parameter=[{'type': 'template', 'key': 'javascript', 'value': EVENT_ID_JS}])
    elif kind == 'web' and name == 'CE - conversion':
        predicate = out['customEventFilter'][0]
        predicate['type'] = 'matchRegex'
        next(p for p in predicate['parameter'] if p['key'] == 'arg1')['value'] = '^(conversion|generate_lead)$'
    elif kind == 'web' and name in ('GA4 Event - All Custom Events', 'GA4 - Event - Booking Lead'):
        event_parameter(out, 'event_id', EVENT_ID)
    elif kind == 'web' and name == 'Meta Pixel - Lead':
        parameter(out, 'html', """<script>
  if (typeof fbq === 'function') {
    fbq('track', 'Lead', {
      content_name: {{DLV - content_name}},
      currency: {{DLV - currency}},
      value: {{DLV - value}}
    }, { eventID: {{CFB Conversion Event ID}} });
  }
</script>""")
    elif kind == 'server' and name in ('Facebook CAPI - Lead', 'Facebook CAPI - Purchase'):
        out['parameter'] = [p for p in out['parameter'] if p['key'] != 'testId']
        parameter(out, 'adStorageConsent', 'required')
    elif kind == 'server' and name == 'MetaDataSourceTestId':
        parameter(out, 'value', '')
    elif kind == 'server' and name in ('SS - Purchase Event', 'GA4 Event - generate_lead'):
        out = server_trigger(out, 'purchase' if name == 'SS - Purchase Event' else 'generate_lead')
    else:
        raise ValueError(f'Unrecognized repair target: {kind}/{name}')
    return out
