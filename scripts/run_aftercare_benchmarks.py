"""Reproducible isolated evaluation entry point; secrets are file inputs only.

python scripts/run_aftercare_benchmarks.py --config PRIVATE.env --workspace NEW_DIR --mode live --allow-live
Use --mode retrieval with a private AFTERCARE_DATABASE_URL for a dayform_eval_* database.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'outputs/local-oscar-shop'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--database-config',type=Path,help='Optional separate private file containing AFTERCARE_DATABASE_URL only')
    parser.add_argument('--mode',choices=['live','retrieval'],required=True)
    parser.add_argument('--allow-live',action='store_true')
    parser.add_argument('--limit',type=int)
    parser.add_argument('--dataset',type=Path,help='Explicit live dataset; original gold set remains unchanged')
    args=parser.parse_args()
    if not args.config.is_file() or (args.database_config and not args.database_config.is_file()):
        parser.error('Private configuration file does not exist')
    from dotenv import dotenv_values
    private={k:v for k,v in dotenv_values(args.config).items() if v is not None}
    if args.database_config:
        database=dotenv_values(args.database_config).get('AFTERCARE_DATABASE_URL')
        if database:
            private['AFTERCARE_DATABASE_URL']=database
    # Accept only relevant settings; a config file cannot inject PYTHONPATH, proxy
    # credentials, arbitrary application settings, or executable commands.
    env=os.environ.copy()
    env.update({k:v for k,v in private.items() if k.startswith('AFTERCARE_')})
    env.update(STOREFRONT_DATA_DIR=str(args.workspace.resolve()),AFTERCARE_LOCAL_FIXTURE='0',
        AFTERCARE_SEARCH='keyword',AFTERCARE_RERANK='0',DO_NOT_TRACK='true',LITELLM_LOCAL_MODEL_COST_MAP='True')
    workspace=args.workspace.resolve()
    if workspace.is_relative_to(ROOT.resolve()):
        parser.error('Place private evaluation workspaces outside the Git repository')
    workspace.mkdir(parents=True,exist_ok=True)
    marker=workspace/'.dayform-evaluation'
    if not marker.exists() and any(workspace.iterdir()):
        parser.error('Workspace is nonempty and not marked for evaluation; refusing to use it')
    marker.touch()
    env['DJANGO_SETTINGS_MODULE']='shop.settings_aftercare_postgres' if args.mode=='retrieval' else 'shop.settings_handover'
    if args.mode=='retrieval':
        from urllib.parse import urlparse
        url=env.get('AFTERCARE_DATABASE_URL','')
        if not url or not urlparse(url).path.lstrip('/').startswith('dayform_eval_'):
            parser.error('Retrieval requires private AFTERCARE_DATABASE_URL with dayform_eval_* database')
    def manage(*arguments):
        result=subprocess.run([sys.executable,'-X','utf8',str(APP/'manage.py'),*map(str,arguments)],cwd=APP,env=env)
        if result.returncode:
            raise SystemExit(result.returncode)
    # Existing model and retrieval configs are loaded only in the child; never printed.
    manage('migrate','--noinput')
    manage('seed_aftercare_demo')
    report=workspace/('live-model-report.json' if args.mode=='live' else 'retrieval-report.json')
    if args.mode=='live':
        command=['evaluate_aftercare_live','--dataset',args.dataset.resolve() if args.dataset else APP/'eval/live-agent-cases.json','--output',report]
        if args.limit is not None: command+=['--limit',args.limit]
    else:
        manage('provision_aftercare_vectors')
        # A synthetic session is created by a narrow manage.py shell script;
        # no secret text or arbitrary config value is interpolated into code.
        code="from store.models import CareSession; from oscar.core.loading import get_model; from django.conf import settings; import json; o=get_model('order','Order').objects.get(number='DEMO-CARE-001'); s=CareSession.objects.create(order=o,owner=o.user); (settings.DATA_DIR/'retrieval-session.json').write_text(json.dumps({'id':str(s.pk)}),encoding='utf-8')"
        manage('shell','-c',code)
        session=json.loads((workspace/'retrieval-session.json').read_text(encoding='utf-8'))['id']
        command=['evaluate_aftercare_retrieval','--session',session,'--dataset',APP/'eval/retrieval-benchmark.json','--output',report]
    if args.allow_live: command+=['--allow-live']
    manage(*command)
    print(json.dumps({'report':str(report),'workspace':str(workspace)},ensure_ascii=False))


if __name__=='__main__':
    main()
