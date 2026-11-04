#!/usr/bin/env python3
"""Read a focused live plan; --apply publishes only the verified booking fixes."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.client import get_service, load_config, get_container_path
from src.booking_tracking import EVENT_ID_NAME, repair_body

TARGETS = {
    'web': {'tag': ['GA4 Event - All Custom Events', 'GA4 - Event - Booking Lead', 'Meta Pixel - Lead'],
            'trigger': ['CE - conversion'], 'variable': [EVENT_ID_NAME]},
    'server': {'tag': ['Facebook CAPI - Lead', 'Facebook CAPI - Purchase'],
               'trigger': ['SS - Purchase Event', 'GA4 Event - generate_lead'],
               'variable': []},
}
FIELDS = {'tag': ('name','type','parameter','firingTriggerId','blockingTriggerId','tagFiringOption',
                  'consentSettings','setupTag','teardownTag','notes','monitoringMetadata'),
          'trigger': ('name','type','filter','customEventFilter','notes'),
          'variable': ('name','type','parameter','formatValue','notes')}


def owned(resource, resource_type):
    return {k:deepcopy(resource[k]) for k in FIELDS[resource_type] if k in resource}


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n'); path.chmod(0o600)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Resume only this output directory\'s unpublished workspaces')
    parser.add_argument('--out', type=Path, required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True); args.out.chmod(0o700)
    config=load_config(); assert str(config['account_id'])=='6227971986'
    service=get_service(config); ws_api=service.accounts().containers().workspaces()
    plans={}
    for kind in ('web','server'):
        parent=get_container_path(config, server=kind=='server')
        live=service.accounts().containers().versions().live(parent=parent).execute()
        before_path=args.out/f'{kind}-before.private.json'
        if not before_path.exists():save(before_path, live)
        changes=[]
        for resource_type,names in TARGETS[kind].items():
            for name in names:
                matches=[x for x in live.get(resource_type,[]) if x['name']==name]
                if len(matches)>1: raise RuntimeError(f'Duplicate target {kind}/{name}')
                if not matches and name != EVENT_ID_NAME: raise RuntimeError(f'Missing target {kind}/{name}')
                before=matches[0] if matches else {'name':name}
                after=repair_body(kind,before)
                if owned(before,resource_type)!=owned(after,resource_type):
                    changes.append({'type':resource_type,'before':before,'after':after,'create':not matches})
        plans[kind]={'parent':parent,'previous_version':live['containerVersionId'],'changes':changes}
        print(f"{kind}: version {live['containerVersionId']}; {len(changes)} changes: " + ', '.join(c['after']['name'] for c in changes),flush=True)
    save(args.out/'plan.private.json',plans)
    if not args.apply:return
    state_path=args.out/'applied.json'
    results=json.loads(state_path.read_text()) if args.resume and state_path.exists() else {}
    # Web event IDs must exist before live server-side events consume them.
    for kind,plan in plans.items():
        if not plan['changes']:continue
        current=service.accounts().containers().versions().live(parent=plan['parent']).execute()
        if current['containerVersionId']!=plan['previous_version']:raise RuntimeError('Published version changed; refresh plan')
        previous=results.get(kind,{})
        if previous.get('workspace') and not previous.get('published_version') and previous.get('previous_version')==plan['previous_version']:
            workspace=ws_api.get(path=previous['workspace']).execute()
        else:
            workspace=ws_api.create(parent=plan['parent'],body={
                'name':f"Booking fixes {datetime.now(timezone.utc).strftime('%Y-%m-%d %H%M%S')}",
                'description':'Authorized 4 November: event IDs, successful callback leads, consent, and production CAPI routing.'}).execute()
        wp=workspace['path']; results[kind]={'workspace':wp,'previous_version':plan['previous_version']}
        save(args.out/'applied.json',results)
        for change in plan['changes']:
            api=getattr(ws_api,change['type']+'s')()
            body=owned(change['after'],change['type'])
            existing=[x for x in api.list(parent=wp).execute().get(change['type'],[]) if x['name']==body['name']]
            if len(existing)>1:raise RuntimeError('Duplicate resource in repair workspace')
            if existing and owned(existing[0],change['type'])==body:continue
            if not existing and change['create']:api.create(parent=wp,body=body).execute()
            else:
                if not existing:raise RuntimeError('Existing repair target disappeared')
                rid=existing[0][change['type']+'Id']
                api.update(path=f"{wp}/{change['type']}s/{rid}",body=body).execute()
            time.sleep(2.5)
        version=ws_api.create_version(path=wp,body={'name':'Booking attribution repairs 4 November 2026',
            'notes':'Keep original conversion labels and senders. Remove production test code, use server event triggers and marketing consent, preserve stable event IDs.'}).execute()
        if version.get('compilerError') or not version.get('containerVersion'):raise RuntimeError('Container compilation failed')
        cv=version['containerVersion']; save(args.out/f'{kind}-candidate.private.json',cv)
        # A new isolated workspace starts at live state; refuse any unrelated drift.
        planned={(c['type'],c['after']['name']) for c in plan['changes']}
        for typ in ('tag','trigger','variable','client','customTemplate'):
            before={x['name']:x for x in current.get(typ,[])}
            after={x['name']:x for x in cv.get(typ,[])}
            if set(before)-set(after):raise RuntimeError('Unexpected deletion in candidate')
            for name,item in after.items():
                if (typ,name) in planned:continue
                if name not in before:raise RuntimeError('Unexpected creation in candidate')
                left={k:v for k,v in before[name].items() if k not in ('fingerprint','path')}
                right={k:v for k,v in item.items() if k not in ('fingerprint','path')}
                if left!=right:raise RuntimeError(f'Unrelated candidate change: {kind}/{typ}/{name}')
        latest=service.accounts().containers().versions().live(parent=plan['parent']).execute()
        if latest['containerVersionId']!=plan['previous_version']:raise RuntimeError('Live changed before publication')
        service.accounts().containers().versions().publish(path=cv['path'],fingerprint=cv['fingerprint']).execute()
        after=service.accounts().containers().versions().live(parent=plan['parent']).execute()
        if after['containerVersionId']!=cv['containerVersionId']:raise RuntimeError('Live version mismatch')
        for change in plan['changes']:
            actual=next(x for x in after.get(change['type'],[]) if x['name']==change['after']['name'])
            if owned(actual,change['type'])!=owned(change['after'],change['type']):raise RuntimeError('Readback mismatch')
        save(args.out/f'{kind}-after.private.json',after)
        results[kind]['published_version']=after['containerVersionId'];save(args.out/'applied.json',results)
        print(kind,'published and verified',after['containerVersionId'],flush=True)


if __name__=='__main__':main()
