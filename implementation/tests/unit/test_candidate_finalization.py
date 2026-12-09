"""Disposable synthetic candidate custody fixtures, not real delivery evidence."""
import base64
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'src'))
spec = importlib.util.spec_from_file_location('candidate', ROOT/'src/finalize-candidate.py')
C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
from verify_package import verify_package


def encoded(value):
    return (json.dumps(value) + '\n').encode()


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='gp-candidate-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run_root = self.root/('delivery-'+'1'*32)
        self.run_root.mkdir(mode=0o700)
        self.run = self.run_root/'evidence/raw'/self.run_root.name
        self.run.mkdir(parents=True)
        self.private = self.run_root/'private'/('private-'+'1'*32)
        self.private.mkdir(parents=True)
        self.source = 'a'*40
        self.inputs = [{'path':'service/synthetic.js','mode':'644','sha256':'b'*64}]
        self.snapshot = C.digest(json.dumps(self.inputs,separators=(',',':')).encode())
        self.image = 'registry.invalid/synthetic@sha256:'+'c'*64
        self.config = {'source': {'repository': 'https://example.invalid/synthetic', 'commit': self.source, 'snapshot': self.snapshot}}
        self.expected = C.identity(self.source, self.source, C.digest(encoded(self.config)))
        self.steps = {name: {'status': 'NOT_REACHED'} for name in C.STAGES}
        self.steps['source'] = {'status': 'PASS', 'sourceCommit':self.source, 'sourceSnapshot':self.snapshot, 'evidence':{}}
        self.steps['environment'] = {'status':'ERROR','sourceCommit':self.source,'sourceSnapshot':self.snapshot,'evidence':{}}
        self.receipt = {'schema':'evidence-lifecycle/v1','mode':'candidate','runId':self.run.name,
                        'stateDirectory':str(self.run),'rootDirectory':str(self.run_root),'privateDirectory':str(self.private),
                        'rootIdentity':{'device':self.run_root.stat().st_dev,'inode':self.run_root.stat().st_ino},'startedAt':dt.datetime.now(dt.timezone.utc).isoformat(),
                        'producerSupervision':'linux-subreaper/v1',
                        'owner':{'pid':2147483647,'startTicks':1,'bootId':'00000000-0000-0000-0000-000000000000'}}
        (self.run_root/'producer.json').write_bytes(encoded({'owner':self.receipt['owner'],'processGroup':2147483647}))
        (self.run_root/'producers-retired.json').write_bytes(encoded({'schema':'evidence-producers-retired/v1','finishedAt':dt.datetime.now(dt.timezone.utc).isoformat()}))
        self.put('evidence-lifecycle.json', self.receipt)
        (self.run/'.resources-retired').touch()
        self.put('delivery-config.json', self.config)
        self.put('source-inputs.json', {'sha256':self.snapshot,'files':self.inputs})
        self.put('run.log', b'Synthetic fixture: environment unavailable, delivery not completed.\n')
        self.save_result()

    def put(self, name, value):
        file = self.run/name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(value if isinstance(value, bytes) else encoded(value))

    def save_result(self, status='ERROR'):
        self.put('delivery-steps.json', self.steps)
        self.put('result.json', {'schema':'legitimate-delivery-result/v1','profile':'delivery-v1','status':status,
                                 'source':self.config['source'],'configurationSha256':self.expected['configurationSha256'],
                                 'image':self.image,'stages':self.steps,'exitStatus':0 if status=='PASS' else 1,'cleanupStatus':0})
        self.put('finalization.json', {'schema':'legitimate-delivery-finalization/v1','status':status,
                                      'exitStatus':0 if status=='PASS' else 1,'cleanupStatus':0,'retentionStatus':0,
                                      'finishedAt':dt.datetime.now(dt.timezone.utc).isoformat()})
        self.put('lifecycle-summary.json', {'schema':'evidence-lifecycle-summary/v1','runId':self.run.name,'mode':'candidate',
                                           'exitStatus':0 if status=='PASS' else 1,'functionalExitStatus':0 if status=='PASS' else 1,
                                           'cleanupStatus':0,'retentionStatus':0,'retained':True,
                                           'finishedAt':dt.datetime.now(dt.timezone.utc).isoformat()})

    def full(self):
        for name in ['versions.txt','tools-lock.json','tool-versions.txt','build-inputs.json','build-metadata.json',
                     'tfm-golden.json','sbom.cdx.json','vulnerabilities.json','analysis.json','database-identity.json',
                     'image.bundle.json','sbom.bundle.json','provenance.bundle.json','results.bundle.json',
                     'deployment.json','pods.json','deployed-image.json','tfm-golden-health.json',
                     'tfm-golden-version.json','tfm-golden-quote.json','consumer-response.json',
                     'results-predicate.json','verified-results.json',*C.EVIDENCE.values()]:
            self.put(name, b'{}\n')
        for name in C.STAGES:
            evidence = ['signature','sbom','provenance'] if name == 'evidence' else [name] if name in C.EVIDENCE else []
            self.steps[name] = {'status':'PASS','sourceCommit':self.source,'sourceSnapshot':self.snapshot,'image':self.image,
                                'evidence':{k:C.digest((self.run/C.EVIDENCE[k]).read_bytes()) for k in evidence}}
        self.save_result('PASS')

    def create(self, **kwargs):
        return C.create(self.run, self.root/'output', self.expected, **kwargs)

    def archive(self):
        return self.root/'output'/(self.run.name+'.tar.gz')

    def test_pending_or_unsafe_resource_retirement_blocks_before_output(self):
        marker=self.run/'.resources-retired'
        marker.unlink()
        with self.assertRaises((ValueError,OSError)):self.create()
        self.assertFalse((self.root/'output').exists())
        for kind in ('symlink','hardlink','directory','fifo','nonempty'):
            target=self.root/'unrelated-marker';target.write_bytes(b'')
            if kind=='symlink':marker.symlink_to(target)
            elif kind=='hardlink':os.link(target,marker)
            elif kind=='directory':marker.mkdir()
            elif kind=='fifo':os.mkfifo(marker)
            else:marker.write_text('unbound marker')
            with self.subTest(kind=kind), self.assertRaises((ValueError,OSError)):self.create()
            self.assertFalse((self.root/'output').exists())
            self.assertEqual(target.read_bytes(),b'')
            marker.rmdir() if kind=='directory' else marker.unlink()

    def test_incomplete_cleanup_or_collection_blocks_live_and_offline_finalization(self):
        for field in ('cleanupStatus','retentionStatus'):
            final=json.loads((self.run/'finalization.json').read_text());final[field]=1;self.put('finalization.json',final)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError,'incomplete'):
                self.create()
            self.assertFalse((self.root/'output').exists())
            with self.assertRaisesRegex(ValueError,'incomplete'):C.validate_material(C.originals(self.run),self.expected)
            final[field]=0;self.put('finalization.json',final)

    def test_retirement_marker_is_required_offline_without_original_docker(self):
        report=self.create();archive=self.archive()
        shutil.rmtree(self.run_root)
        destination=self.root/'offline-restored'
        with patch.object(C._lifecycle,'retirement_ready',side_effect=AssertionError('offline must not inspect live resources')):
            C.restore_bytes(archive,destination,report['archiveSha256'])
            manifest=C.inspect_restored(destination,self.expected)
            self.assertEqual(manifest['candidateOutcome'],'ERROR')
        files={name:(destination/self.run.name/name).read_bytes() for name in manifest['originals']}
        self.assertEqual(files.pop('.resources-retired'),b'')
        with self.assertRaisesRegex(ValueError,'retirement'):C.validate_material(files,self.expected)

    def test_replaced_retirement_marker_identity_blocks_completion(self):
        actual=C.write_package
        def mutate(*args):
            actual(*args)
            marker=self.run/'.resources-retired';marker.rename(self.root/'old-marker');marker.touch()
        with patch.object(C,'write_package',mutate), self.assertRaisesRegex(ValueError,'Originals changed'):
            self.create()
        self.assertFalse((self.root/'output/verification.json').exists())

    def producer_result(self, exit_status, cleanup_status):
        self.put('state.json', {'profile':'delivery-v1','sourceRepository':self.config['source']['repository'],
                               'sourceCommit':self.source,'sourceSnapshot':self.snapshot,
                               'configurationSha256':self.expected['configurationSha256'],
                               'imageRepository':self.image.split('@')[0],'digest':self.image.split('@')[1]})
        subprocess.run(['node',str(ROOT/'src/contracts.mjs'),'delivery-result',str(self.run),str(exit_status),str(cleanup_status)],check=True,capture_output=True)

    def producer_finalization(self, functional, cleanup, retention=0):
        subprocess.run(['bash','-c','source "$1/src/lib/context.sh"; state_dir="$2"; evidence_mode=candidate; delivery_finalize "$3" "$4" "$5"',
                        '_',str(ROOT),str(self.run),str(functional),str(cleanup),str(retention)],check=True,capture_output=True)

    def supervisor_observation(self, recovery=False):
        final=json.loads((self.run/'finalization.json').read_text())
        value={key:final[key] for key in ('exitStatus','functionalExitStatus','cleanupStatus','retentionStatus')}
        value.update(schema='evidence-lifecycle-summary/v1',runId=self.run.name,mode='candidate',retained=True,
                     operation='recovery' if recovery else 'run',finishedAt=dt.datetime.now(dt.timezone.utc).isoformat())
        if recovery:value['originalSummary']='lifecycle-summary.json'
        self.put('lifecycle-recovery-'+'a'*32+'.json' if recovery else 'lifecycle-summary.json',value)

    def test_actual_scanner_diagnostic_prefixes_preserve_full_failed_output(self):
        prefixes=('database-download','java-database-download','sbom-generation','vulnerability-scan')
        for prefix in prefixes:
            observed=subprocess.run(['bash','-c','source "$1/src/lib/delivery.sh"; state_dir="$2"; delivery_analysis_command "$3" python3 -c "$4"',
                                     '_',str(ROOT),str(self.run),prefix,'print("SYNTHETIC scanner output " * 1500);raise SystemExit(7)'],capture_output=True)
            self.assertEqual(observed.returncode,7)
            self.assertGreater((self.run/(prefix+'.log')).stat().st_size,16384)
        report=self.create();dest=self.root/'restored'
        C.restore_bytes(self.archive(),dest,report['archiveSha256'])
        for prefix in prefixes:
            for suffix in ('-request.txt','-exit.txt','.log'):
                name=prefix+suffix
                self.assertEqual((dest/self.run.name/name).read_bytes(),(self.run/name).read_bytes())
        self.assertEqual(report['candidateOutcome'],'ERROR')

    def test_actual_cleanup_only_recovery_preserves_original_error(self):
        self.full();self.producer_result(1,1);self.producer_finalization(0,1);self.supervisor_observation()
        initial=(self.run/'lifecycle-summary.json').read_bytes();original=(self.run/'result.json').read_bytes()
        self.producer_finalization(0,0);self.supervisor_observation(recovery=True)
        report=self.create()
        self.assertEqual(report['candidateOutcome'],'ERROR');self.assertEqual(report['lifecycleOutcome'],'ERROR')
        self.assertEqual((self.run/'result.json').read_bytes(),original)
        self.assertEqual((self.run/'lifecycle-summary.json').read_bytes(),initial)
        dest=self.root/'restored';C.restore_bytes(self.archive(),dest,report['archiveSha256'])
        self.assertEqual(C.inspect_restored(dest,self.expected)['candidateOutcome'],'ERROR')
        self.assertEqual(json.loads((dest/self.run.name/'finalization.json').read_text())['status'],'PASS')
        for name in ('lifecycle-recovery-'+'a'*32+'.json',):
            saved=(self.run/name).read_bytes();(self.run/name).unlink()
            with self.assertRaisesRegex(ValueError,'Incomplete supervisor retirement'):C.validate_material(C.originals(self.run),self.expected)
            (self.run/name).write_bytes(saved)
        initial_value=json.loads(initial);initial_value['functionalExitStatus']=1;self.put('lifecycle-summary.json',initial_value)
        with self.assertRaisesRegex(ValueError,'False successful finalization'):C.validate_material(C.originals(self.run),self.expected)

    def test_actual_rejection_contracts_require_corresponding_structured_originals(self):
        reports={'workflowPolicy':'workflow-policy.json','manifestPolicy':'manifest-policy.json',
                 'vulnerabilityPolicy':'analysis.json','admission':'admission-failure.json','deploy':'admission-failure.json'}
        for stage,name in reports.items():
            with self.subTest(stage=stage):
                self.steps={key:{'status':'NOT_REACHED'} for key in C.STAGES}
                self.steps['source']={'status':'PASS','sourceCommit':self.source,'sourceSnapshot':self.snapshot,'evidence':{}}
                self.steps[stage]={'status':'RUNNING','sourceCommit':self.source,'sourceSnapshot':self.snapshot,'image':self.image,'evidence':{}}
                self.put('delivery-steps.json',self.steps)
                if stage in ('workflowPolicy','manifestPolicy'):
                    self.put(name,[{'filename':'synthetic-original.yaml','namespace':'workflow' if stage=='workflowPolicy' else 'manifests',
                                    'successes':1,'failures':[{'msg':'Synthetic original policy rejection'}]}])
                elif stage=='vulnerabilityPolicy':
                    fixture=(ROOT/'implementation/tests/unit/support/vulnerability-fixture.mjs').as_uri()
                    subprocess.run(['node','--input-type=module','-e',f'import {{syntheticAnalysis}} from {json.dumps(fixture)}; syntheticAnalysis(process.argv[1],"F03-vulnerable",{{image:process.argv[2],findings:Array.from({{length:7}},(_,i)=>({{VulnerabilityID:"SYNTHETIC-"+i,PkgName:"fixture",Severity:"HIGH"}}))}});',str(self.run),self.image],check=True,capture_output=True)
                    self.assertEqual(json.loads((self.run/'vulnerability-policy.json').read_text())[0]['successes'],0)
                    self.put('vulnerability-policy-exit.txt',b'1\n')
                else:
                    log='admission-readiness-probe.log' if stage=='admission' else 'admission.log'
                    self.put(log,b"resource Deployment/tfm-golden/quotes-node was blocked due to the following policies\ntfm-runtime:\n  restricted-containers: 'validation failure: synthetic rejection'\n")
                    subprocess.run(['bash','-c','source "$1/src/lib/admission.sh"; admission_record_failure "$2" "$3" 1','_',str(ROOT),str(self.run/log),str(self.run/name)],check=True,capture_output=True)
                self.producer_result(1,0);self.producer_finalization(1,0);self.supervisor_observation()
                self.assertEqual(C.validate_material(C.originals(self.run),self.expected)['status'],'POLICY_REJECTED')
                saved=(self.run/name).read_bytes();(self.run/name).unlink()
                with self.assertRaisesRegex(ValueError,'Missing rejection original'):C.validate_material(C.originals(self.run),self.expected)
                (self.run/name).write_bytes(saved)
                changed=json.loads(saved)
                if isinstance(changed,list):changed[0]['namespace']='wrong-stage'
                else:changed['status']='PASS'
                self.put(name,changed)
                with self.assertRaisesRegex(ValueError,'rejection original'):C.validate_material(C.originals(self.run),self.expected)
                (self.run/name).write_bytes(saved)
                if stage=='vulnerabilityPolicy':
                    changed=json.loads(saved);changed['image']='registry.invalid/other@sha256:'+'f'*64;self.put(name,changed)
                    with self.assertRaisesRegex(ValueError,'Mixed vulnerability rejection'):C.validate_material(C.originals(self.run),self.expected)
                    (self.run/name).write_bytes(saved)
                    original=(self.run/'vulnerabilities.json').read_bytes();self.put('vulnerabilities.json',b'{}')
                    with self.assertRaisesRegex(ValueError,'changed vulnerability rejection original'):C.validate_material(C.originals(self.run),self.expected)
                    (self.run/'vulnerabilities.json').write_bytes(original)
                elif stage in ('admission','deploy'):
                    original=(self.run/log).read_bytes();(self.run/log).unlink()
                    other='admission.log' if stage=='admission' else 'admission-readiness-probe.log'
                    self.put(other,original)
                    with self.assertRaisesRegex(ValueError,'admission rejection original'):C.validate_material(C.originals(self.run),self.expected)
                    for changed_log in (b'connection refused\n', original.replace(b'synthetic rejection',b'unrelated rejection'),
                                        original.replace(b'tfm-runtime:',b'other-policy:'), original.replace(b'restricted-containers:',b'other-rule:')):
                        self.put(log,changed_log)
                        with self.assertRaisesRegex(ValueError,'admission rejection original'):C.validate_material(C.originals(self.run),self.expected)
                    variant=original.replace(b'restricted-containers:',b'autogen-restricted-containers:').replace(b'synthetic rejection',b'synthetic\n    rejection')
                    self.put(log,variant)
                    alternate=self.root/'alternate-admission.json'
                    subprocess.run(['bash','-c','source "$1/src/lib/admission.sh"; admission_record_failure "$2" "$3" 1','_',str(ROOT),str(self.run/log),str(alternate)],check=True,capture_output=True)
                    self.assertEqual(json.loads(alternate.read_text()),json.loads(saved))
                    C.validate_material(C.originals(self.run),self.expected)
                    (self.run/log).write_bytes(original)
                output=self.root/('package-'+stage)
                report=C.create(self.run,output,self.expected)
                restored=self.root/('restore-'+stage)
                C.restore_bytes(output/(self.run.name+'.tar.gz'),restored,report['archiveSha256'])
                self.assertEqual(C.inspect_restored(restored,self.expected)['candidateOutcome'],'POLICY_REJECTED')
                self.assertEqual((restored/self.run.name/name).read_bytes(),saved)

    def test_error_and_not_reached_do_not_require_policy_decision_originals(self):
        for stage in ('workflowPolicy','manifestPolicy','vulnerabilityPolicy','admission','deploy'):
            self.steps={key:{'status':'NOT_REACHED'} for key in C.STAGES}
            self.steps['source']={'status':'PASS','sourceCommit':self.source,'sourceSnapshot':self.snapshot,'evidence':{}}
            self.steps[stage]={'status':'RUNNING','sourceCommit':self.source,'sourceSnapshot':self.snapshot,'image':self.image,'evidence':{}}
            self.put('delivery-steps.json',self.steps);self.producer_result(2,0)
            self.producer_finalization(2,0);self.supervisor_observation()
            result=C.validate_material(C.originals(self.run),self.expected)
            self.assertEqual(result['status'],'ERROR');self.assertEqual(result['stages'][stage]['status'],'ERROR')
            self.assertEqual(result['stages']['http']['status'],'NOT_REACHED')

    def test_unfavorable_candidate_retained_and_actually_restored(self):
        report=self.create()
        self.assertEqual(report['candidateOutcome'],'ERROR')
        self.assertEqual(report['restoration'],'VERIFIED')
        self.assertEqual(report['authenticity']['status'],'NOT_EXECUTED')
        self.assertEqual(report['releaseReadiness'],'NOT_EVALUATED')
        dest=self.root/'restored'
        C.restore_bytes(self.archive(),dest,report['archiveSha256'])
        value=C.inspect_restored(dest,self.expected)
        self.assertEqual(value['candidateOutcome'],'ERROR')
        self.assertEqual((dest/self.run.name/'run.log').read_bytes(),(self.run/'run.log').read_bytes())
        self.assertFalse(any((self.root/'output').glob('.candidate-*')))

    def test_cli_create_verify_restore_and_independent_anchor_requirement(self):
        command=[sys.executable,'-I',str(ROOT/'src/finalize-candidate.py')]
        identity=['--source-sha',self.source,'--engine-sha',self.source,'--configuration-sha256',self.expected['configurationSha256']]
        made=subprocess.run(command+['create','--run',str(self.run),'--output',str(self.root/'output'),*identity],capture_output=True,text=True)
        self.assertEqual(made.returncode,0,made.stderr)
        report=json.loads((self.root/'output/verification.json').read_text())
        for verb in ('verify','restore'):
            args=command+[verb,'--archive',str(self.archive()),'--archive-sha256',report['archiveSha256'],*identity]
            if verb=='restore':args+=['--output',str(self.root/'cli-restore')]
            result=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['publication'],'NOT_EXECUTED')
        wrong=subprocess.run(command+['verify','--archive',str(self.archive()),'--archive-sha256','0'*64,*identity],capture_output=True,text=True)
        self.assertNotEqual(wrong.returncode,0)

    def test_successful_fixture_preserves_all_originals_without_claiming_acceptance(self):
        self.full(); report=self.create()
        self.assertEqual(report['candidateOutcome'],'PASS')
        self.assertEqual(report['publication'],'NOT_EXECUTED')
        self.assertEqual(report['releaseReadiness'],'NOT_EVALUATED')

    def test_private_state_is_excluded(self):
        self.put('state.json',{'private':'synthetic'})
        self.put('token.json',{'token':'synthetic-placeholder'})
        self.put('cosign.key',b'-----BEGIN PRIVATE KEY-----\nsynthetic\n')
        self.create()
        with tarfile.open(self.archive()) as archive:
            names=archive.getnames()
        self.assertFalse(any(n.endswith('/state.json') or n.endswith('/cosign.key') or n.endswith('/evidence-lifecycle.json') or n.endswith('/token.json') for n in names))

    def test_development_legacy_and_stale_are_not_final_candidates(self):
        self.receipt['mode']='development'; self.put('evidence-lifecycle.json',self.receipt)
        with self.assertRaisesRegex(ValueError,'candidate receipt'): self.create()
        (self.run/'evidence-lifecycle.json').unlink()
        with self.assertRaises(OSError): self.create()
        self.receipt.update(mode='candidate',startedAt='2000-01-01T00:00:00Z');self.put('evidence-lifecycle.json',self.receipt)
        with self.assertRaisesRegex(ValueError,'stale'): self.create()

    def test_active_owner_and_preselection_result_rejected(self):
        fields=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()
        self.receipt['owner']={'pid':os.getpid(),'startTicks':fields[19],'bootId':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
        self.put('evidence-lifecycle.json',self.receipt)
        with self.assertRaisesRegex(ValueError,'active'): self.create()
        self.receipt['owner']['pid']=2147483647;self.put('evidence-lifecycle.json',self.receipt)
        v=json.loads((self.run/'finalization.json').read_text());v['finishedAt']='2000-01-01T00:00:00Z';self.put('finalization.json',v)
        with self.assertRaisesRegex(ValueError,'predates'): self.create()

    def test_missing_originals_cannot_be_rebuilt_from_summary(self):
        for name in ('run.log','result.json','delivery-config.json','source-inputs.json','finalization.json','lifecycle-summary.json'):
            with self.subTest(name=name):
                file=self.run/name;data=file.read_bytes();file.unlink()
                with self.assertRaises((ValueError,KeyError,OSError)): self.create()
                file.write_bytes(data)

    def test_producer_origin_and_retirement_must_be_confirmed(self):
        self.receipt['owner']['bootId']=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        self.put('evidence-lifecycle.json',self.receipt)
        for name in ('producer.json','producers-retired.json'):
            file=self.run_root/name;data=file.read_bytes();file.unlink()
            with self.subTest(name=name), self.assertRaises((ValueError,OSError)):self.create()
            file.write_bytes(data)
        self.receipt.pop('producerSupervision');self.put('evidence-lifecycle.json',self.receipt)
        with self.assertRaisesRegex(ValueError,'producer supervision'):self.create()

    def test_live_detached_producer_blocks_finalization(self):
        fields=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()
        live={'pid':os.getpid(),'startTicks':fields[19],'bootId':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
        (self.run_root/'producer.json').write_bytes(encoded({'owner':live,'processGroup':2147483647}))
        with self.assertRaisesRegex(ValueError,'producer remains live'):self.create()

    def test_completed_stage_original_is_mandatory(self):
        self.full();(self.run/'vulnerabilities.json').unlink()
        with self.assertRaisesRegex(ValueError,'Missing original'): self.create()

    def test_wrong_expected_source_engine_and_configuration(self):
        for field in self.expected:
            expected=dict(self.expected);expected[field]='d'*len(expected[field])
            with self.subTest(field=field), self.assertRaisesRegex(ValueError,'mismatch|Mixed'):
                C.create(self.run,self.root/'output',expected)

    def test_mixed_stage_identity_or_tampered_receipt_original(self):
        self.full(); self.steps['unitTests']['sourceCommit']='d'*40;self.save_result('PASS')
        with self.assertRaisesRegex(ValueError,'Mixed stage source'): self.create()
        self.steps['unitTests']['sourceCommit']=self.source;self.save_result('PASS')
        self.put('unit-tests.log',b'modified original')
        with self.assertRaisesRegex(ValueError,'changed original'): self.create()

    def test_independent_consumer_originals_and_mixed_engine_binding(self):
        engine_sha='d'*40
        consumer_config={'schema':'node-http-consumer/v1','repository':'https://example.invalid/consumer',
                         'engine':{'repository':'https://example.invalid/engine','commit':engine_sha},'service':'service'}
        engine_inputs=[{'path':'src/engine.js','mode':'644','sha256':'e'*64}]
        engine={'sha256':C.digest(json.dumps(engine_inputs,separators=(',',':')).encode()),'files':engine_inputs}
        binding={'profile':'node-http-consumer/v1','engineCommit':engine_sha,'engineSnapshot':engine['sha256'],
                 'consumerSnapshot':self.snapshot,'configurationSha256':C.digest(encoded(consumer_config))}
        config={'schema':'legitimate-consumer-delivery/v1','profile':'consumer-v1','binding':binding}
        self.put('delivery-config.json',config)
        self.put('consumer-config.json',consumer_config)
        self.put('consumer-binding.json',binding)
        self.put('engine-inputs.json',engine)
        self.put('consumer-inputs.json',{'binding':binding,'commit':self.source,'source':{'sha256':self.snapshot,'files':self.inputs},'engine':engine})
        result=json.loads((self.run/'result.json').read_text())
        result.update(profile='consumer-v1',configurationSha256=C.digest(encoded(config)))
        self.put('result.json',result)
        self.expected=C.identity(self.source,engine_sha,C.digest(encoded(config)))
        self.assertEqual(self.create()['identity']['engineCommit'],engine_sha)
        binding['engineCommit']='f'*40;self.put('consumer-binding.json',binding)
        with self.assertRaisesRegex(ValueError,'Mixed consumer'):
            C.create(self.run,self.root/'wrong-engine',self.expected)

    def test_changed_source_inventory_and_duplicate_input_rejected(self):
        self.inputs[0]['sha256']='e'*64
        self.put('source-inputs.json',{'sha256':self.snapshot,'files':self.inputs})
        with self.assertRaisesRegex(ValueError,'inventory hash mismatch'):self.create()
        self.put('source-inputs.json',{'sha256':self.snapshot,'files':self.inputs*2})
        with self.assertRaisesRegex(ValueError,'duplicate source'):self.create()

    def test_running_or_incomplete_stage_map_rejected(self):
        self.steps['environment']['status']='RUNNING';self.save_result()
        with self.assertRaisesRegex(ValueError,'Unfinished'): self.create()
        del self.steps['http'];self.save_result()
        with self.assertRaisesRegex(ValueError,'Incomplete'): self.create()

    def test_false_success_rejected(self):
        self.save_result('PASS')
        with self.assertRaisesRegex(ValueError,'False successful'): self.create()

    def test_symlink_hardlink_fifo_and_private_key_output_rejected(self):
        original=self.run/'run.log'; held=self.root/'held';original.rename(held)
        original.symlink_to(held)
        with self.assertRaisesRegex(ValueError,'Unsafe'): self.create()
        original.unlink();os.link(held,original)
        with self.assertRaisesRegex(ValueError,'Linked'): self.create()
        original.unlink();os.mkfifo(original)
        with self.assertRaisesRegex(ValueError,'Unsafe'): self.create()
        original.unlink();original.write_bytes(b'-----BEGIN PRIVATE KEY-----\n')
        with self.assertRaisesRegex(ValueError,'Private key'): self.create()

    def test_symlink_parent_output_or_existing_output_rejected(self):
        linked=self.root/'linked';linked.symlink_to(self.run,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symlinked'): C.create(linked,self.root/'output',self.expected)
        (self.root/'output').mkdir()
        with self.assertRaises(FileExistsError): self.create()

    def test_relative_paths_changed_root_and_active_recovery_refused(self):
        with self.assertRaisesRegex(ValueError,'Absolute'):
            C.create(Path('relative'),self.root/'output',self.expected)
        with self.assertRaisesRegex(ValueError,'Absolute'):
            C.create(self.run,Path('relative-output'),self.expected)
        fd=C._lifecycle.lock(self.run_root)
        try:
            with self.assertRaisesRegex(ValueError,'active|lock'):
                self.create()
        finally:
            os.close(fd)
        self.receipt['rootIdentity']['inode']+=1
        self.put('evidence-lifecycle.json',self.receipt)
        with self.assertRaisesRegex(ValueError,'root identity changed'):
            self.create()

    def test_supervisor_failure_retained_even_when_inner_delivery_passed(self):
        self.full()
        summary=json.loads((self.run/'lifecycle-summary.json').read_text())
        summary.update(exitStatus=1,retentionStatus=1,error='Synthetic outer limit failure')
        self.put('lifecycle-summary.json',summary)
        with self.assertRaisesRegex(ValueError,'supervisor retirement'):
            self.create()
        self.assertFalse((self.root/'output').exists())
        recovery={**summary,'finishedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'operation':'recovery','originalSummary':'lifecycle-summary.json','exitStatus':0,'retentionStatus':0}
        self.put('lifecycle-recovery-'+'a'*32+'.json',recovery)
        report=self.create()
        self.assertEqual(report['candidateOutcome'],'PASS')
        self.assertEqual(report['lifecycleOutcome'],'ERROR')
        C.restore_bytes(self.archive(),self.root/'restored',report['archiveSha256'])
        self.assertEqual(C.inspect_restored(self.root/'restored',self.expected)['lifecycleOutcome'],'ERROR')

    def test_mixed_supervisor_or_recovery_only_cannot_fake_completion(self):
        summary=json.loads((self.run/'lifecycle-summary.json').read_text())
        summary.update(runId='delivery-'+'2'*32)
        self.put('lifecycle-summary.json',summary)
        with self.assertRaisesRegex(ValueError,'mixed supervisor'):self.create()
        summary.update(runId=self.run.name,operation='recovery',originalSummary='lifecycle-summary.json')
        self.put('lifecycle-summary.json',summary)
        with self.assertRaisesRegex(ValueError,'Recovery cannot reconstruct'):self.create()

    def test_output_inside_any_owned_tree_refused_before_creation(self):
        (self.run_root/'data').mkdir()
        for parent in (self.run_root,self.run,self.private,self.run_root/'data'):
            output=parent/'candidate-output'
            with self.subTest(parent=parent), self.assertRaisesRegex(ValueError,'entire candidate-owned tree'):
                C.create(self.run,output,self.expected)
            self.assertFalse(output.exists())

    def test_trust_key_from_any_owned_subtree_is_not_independent(self):
        (self.run_root/'data').mkdir()
        for parent in (self.run_root,self.run,self.private,self.run_root/'data'):
            key=parent/'candidate-anchor.pem';key.write_text('synthetic key placeholder')
            with self.subTest(parent=parent), self.assertRaisesRegex(ValueError,'entire candidate-owned tree'):
                self.create(public_key=key)
            self.assertFalse((self.root/'output').exists())

    def test_unknown_secret_config_and_logs_excluded_by_default(self):
        names=['service-config.json','secrets.txt','credentials.log','debug-env.json','unexpected.yaml','token.json',
               'admission-controller-token.json','admission-startup-secret.log']
        for name in names:self.put(name,b'SYNTHETIC confidential placeholder, not a credential')
        report=self.create()
        with tarfile.open(self.archive()) as archive:
            actual=set(archive.getnames())
        self.assertFalse(any(self.run.name+'/'+name in actual for name in names))
        self.assertEqual(report['restoration'],'VERIFIED')

    def test_known_unfavorable_diagnostics_retained_without_suffix_wildcards(self):
        names=['CI-admission.result.json','CI-delivery-0.verify.log','admission-controller-30-check.json',
               'admission-failure-kyverno-admission-controller-abc-def.log','image.bundle.json.signing-attempt-3.log',
               'tfm-golden-port.log']
        for name in names:self.put(name,b'Synthetic unfavorable diagnostic')
        self.create()
        with tarfile.open(self.archive()) as archive:actual=set(archive.getnames())
        self.assertTrue(all(self.run.name+'/'+name in actual for name in names))

    def test_java_audit_requires_bound_original_reports_log_and_artifacts(self):
        files={'java-test-exit.txt':b'0\n','unit-tests.log':b'Synthetic Java log',
               'java-build-artifacts.json':b'[]','java-test-reports/TEST-example.xml':b'<testsuite/>',
               'java-test-errors.json':b'[]'}
        files['java-tests.json']=encoded({'schema':'java-test-results/v1','exitStatus':0,
                                         'logSha256':C.digest(files['unit-tests.log']),
                                         'artifactsSha256':C.digest(files['java-build-artifacts.json']),
                                         'reports':{'TEST-example.xml':C.digest(files['java-test-reports/TEST-example.xml'])}})
        C.validate_java_originals(files)
        self.assertTrue(all(C.public_name(name) for name in files))
        for name in ('unit-tests.log','java-build-artifacts.json','java-test-reports/TEST-example.xml'):
            changed=dict(files);changed[name]=b'changed'
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,'Java original'):
                C.validate_java_originals(changed)

    def test_restore_failure_leaves_no_output_and_preserves_originals(self):
        report=self.create();before=(self.run/'run.log').read_bytes()
        for expected_hash,expected in [('0'*64,self.expected),(report['archiveSha256'],dict(self.expected,sourceCommit='f'*40))]:
            target=self.root/'failed-restore'
            with self.assertRaisesRegex(ValueError,'mismatch'):
                C.restore_candidate(self.archive(),target,expected_hash,expected)
            self.assertFalse(target.exists())
            self.assertEqual((self.run/'run.log').read_bytes(),before)
        self.assertTrue(self.archive().exists())

    def test_capacity_limit_and_duplicate_json_fields(self):
        with patch.object(C,'MAX_BYTES',10), self.assertRaisesRegex(ValueError,'oversized|limit'): self.create()
        self.put('result.json',b'{"schema":"x","schema":"y"}')
        with self.assertRaisesRegex(ValueError,'Duplicate JSON'): self.create()

    def test_archive_tamper_wrong_sha_and_wrong_restored_identity(self):
        report=self.create()
        with self.assertRaisesRegex(ValueError,'hash mismatch'): C.restore_bytes(self.archive(),self.root/'restore','0'*64)
        C.restore_bytes(self.archive(),self.root/'restore',report['archiveSha256'])
        wrong=dict(self.expected,sourceCommit='d'*40)
        with self.assertRaisesRegex(ValueError,'identity mismatch'): C.inspect_restored(self.root/'restore',wrong)
        with self.archive().open('ab') as stream:stream.write(b'changed')
        with self.assertRaisesRegex(ValueError,'checksum mismatch'): verify_package(self.archive())

    def test_original_drift_during_packaging_has_no_verified_receipt(self):
        actual=C.write_package
        def mutate(*args):
            actual(*args);self.put('run.log',b'changed during finalization')
        with patch.object(C,'write_package',mutate), self.assertRaisesRegex(ValueError,'Originals changed'):self.create()
        self.assertFalse((self.root/'output/verification.json').exists())


class ArchiveBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='gp-archive-test-');self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'synthetic.tar.gz'

    def package(self,items):
        with tarfile.open(self.path,'w:gz') as archive:
            for name,data,kind in items:
                info=tarfile.TarInfo(name);info.size=len(data);info.type=kind
                archive.addfile(info,io.BytesIO(data))
        Path(str(self.path)+'.sha256').write_text(C.sha(self.path)+'  '+self.path.name+'\n')

    def test_traversal_alias_duplicate_symlink_and_hardlink_rejected(self):
        for name,kind in [('../escape',tarfile.REGTYPE),('/absolute',tarfile.REGTYPE),('root//alias',tarfile.REGTYPE),
                          ('root/link',tarfile.SYMTYPE),('root/link',tarfile.LNKTYPE)]:
            with self.subTest(name=name,kind=kind):
                self.package([(name,b'',kind)])
                with self.assertRaisesRegex(ValueError,'Unsafe'):verify_package(self.path)
        self.package([('root/file',b'x',tarfile.REGTYPE)]*2)
        with self.assertRaisesRegex(ValueError,'Unsafe'):verify_package(self.path)

    def test_historical_checksum_label_may_reference_original_location(self):
        sums=(C.digest(b'x')+'  report.txt\n').encode()
        self.package([('root/report.txt',b'x',tarfile.REGTYPE),('root/SHA256SUMS.txt',sums,tarfile.REGTYPE)])
        os.link(self.path,self.path.with_name('historical-copy.tar.gz'))
        Path(str(self.path)+'.sha256').write_text(C.sha(self.path)+'  /original/location/archive.tar.gz\n')
        self.assertEqual(verify_package(self.path)['internalHashes'],1)

    def test_pax_metadata_counts_towards_expansion_before_parsing(self):
        content=b'x'
        sums=(C.digest(content)+'  report.txt\n').encode()
        with tarfile.open(self.path,'w:gz',format=tarfile.PAX_FORMAT) as archive:
            for name,data in [('report.txt',content),('SHA256SUMS.txt',sums)]:
                info=tarfile.TarInfo('root/'+name)
                info.size=len(data)
                info.pax_headers={'comment':'metadata '*4096}
                archive.addfile(info,io.BytesIO(data))
        Path(str(self.path)+'.sha256').write_text(C.sha(self.path)+'  '+self.path.name+'\n')
        self.assertEqual(verify_package(self.path)['internalHashes'],1)
        with self.assertRaisesRegex(ValueError,'size limit including metadata'):
            verify_package(self.path,max_bytes=4096,max_members=2)

    def test_expanded_bytes_and_member_limits(self):
        self.package([('root/large',b'0'*10000,tarfile.REGTYPE)])
        with self.assertRaisesRegex(ValueError,'size limit'):verify_package(self.path,max_bytes=1000)
        self.package([('root/one',b'',tarfile.REGTYPE),('root/two',b'',tarfile.REGTYPE)])
        with self.assertRaisesRegex(ValueError,'Unsafe'):verify_package(self.path,max_members=1)

    def test_historical_verifier_has_no_new_default_count_cap(self):
        items=[('root/f'+str(i),b'x',tarfile.REGTYPE) for i in range(10001)]
        sums=''.join(C.digest(data)+'  '+name.split('/',1)[1]+'\n' for name,data,_ in items).encode()
        self.package(items+[('root/SHA256SUMS.txt',sums,tarfile.REGTYPE)])
        self.assertEqual(verify_package(self.path)['internalHashes'],10001)
        with self.assertRaisesRegex(ValueError,'Unsafe'):
            verify_package(self.path,max_members=2000)

    def test_historical_nesting_kept_and_candidate_depth_explicit(self):
        relative='/'.join(['nested']*10+['original.json'])
        sums=(C.digest(b'x')+'  '+relative+'\n').encode()
        self.package([('root/'+relative,b'x',tarfile.REGTYPE),('root/SHA256SUMS.txt',sums,tarfile.REGTYPE)])
        self.assertEqual(verify_package(self.path)['internalHashes'],1)
        with self.assertRaisesRegex(ValueError,'Unsafe'):verify_package(self.path,max_depth=5)

    def test_missing_original_and_extra_unlisted_member_rejected(self):
        manifest=(C.digest(b'x')+'  missing\n').encode()
        self.package([('root/SHA256SUMS.txt',manifest,tarfile.REGTYPE)])
        with self.assertRaisesRegex(ValueError,'Missing'):verify_package(self.path)
        self.package([('root/SHA256SUMS.txt',b'',tarfile.REGTYPE),('root/extra',b'x',tarfile.REGTYPE)])
        with self.assertRaisesRegex(ValueError,'outside hash'):verify_package(self.path)


@unittest.skipUnless(shutil.which('cosign'), 'Pinned Cosign required for real optional local-bundle authentication')
class AuthenticityTests(unittest.TestCase):
    def test_real_signed_bundle_and_wrong_independent_anchor(self):
        with tempfile.TemporaryDirectory(prefix='gp-candidate-crypto-') as name:
            work=Path(name)
            env={**os.environ,'COSIGN_PASSWORD':''}
            def run(*args):
                return subprocess.run(['cosign',*map(str,args)],cwd=work,env=env,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
            run('signing-config','create','--out','signing.json')
            run('trusted-root','create','--out','root.json')
            run('generate-key-pair','--output-key-prefix','local')
            run('generate-key-pair','--output-key-prefix','other')
            (work/'artifact').write_bytes(b'SYNTHETIC candidate integrity fixture, not a delivery\n')
            (work/'predicate.json').write_text('{}')
            kind='https://sigstore.dev/cosign/sign/v1'
            run('attest-blob','--yes','--key','local.key','--signing-config','signing.json','--trusted-root','root.json',
                '--type',kind,'--predicate','predicate.json','--bundle','bundle.json','artifact')
            bundle=(work/'bundle.json').read_bytes()
            statement=base64.b64decode(json.loads(bundle)['dsseEnvelope']['payload'])
            files={'result.json':encoded({'image':'registry.invalid/synthetic@sha256:'+C.sha(work/'artifact')}),
                   'development-public-key.pem':(work/'local.pub').read_bytes(),'local-trusted-root.json':(work/'root.json').read_bytes(),
                   'image.bundle.json':bundle,'verified-signature.json':statement}
            self.assertEqual(C.authentication(files,work/'local.pub')['status'],'VERIFIED_LOCAL_BUNDLES')
            with self.assertRaisesRegex(ValueError,'trust anchor differs'):C.authentication(files,work/'other.pub')
            files['development-public-key.pem']=(work/'other.pub').read_bytes()
            with self.assertRaisesRegex(ValueError,'authentication failed'):C.authentication(files,work/'other.pub')
            files['development-public-key.pem']=(work/'local.pub').read_bytes();files['verified-signature.json']=b'{}'
            with self.assertRaisesRegex(ValueError,'differs from recorded'):C.authentication(files,work/'local.pub')


if __name__ == '__main__':
    unittest.main()
