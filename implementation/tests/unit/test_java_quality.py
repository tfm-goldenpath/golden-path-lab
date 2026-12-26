"""Synthetic Java quality contracts; these fixtures do not establish integration."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('java_quality_contract', ROOT/'src/java-quality-contract.py')
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)

CONFIG = {'schema':'java-quality-gate/v1','include':['src/main/java/'],'exclude':[],
          'thresholds':{'lines':80,'methods':80,'branches':70},
          'limits':{'timeoutSeconds':300,'maxOutputBytes':16777216}}

class Configuration(unittest.TestCase):
    def test_strict_activation_and_scope(self):
        self.assertEqual(C.validate_config(CONFIG), CONFIG)
        for patch in ({'schema':'node-quality-gate/v1'}, {'command':'true'},
                      {'include':['../escape']}, {'exclude':['src/test/']},
                      {'limits':{'timeoutSeconds':301,'maxOutputBytes':16777216}}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                C.validate_config({**CONFIG, **patch})
        files=[{'path':'service/src/main/java/trial/Server.java'}]
        self.assertEqual(C.expected_files(CONFIG,files),['src/main/java/trial/Server.java'])
        with self.assertRaises(ValueError): C.expected_files(CONFIG,[])


# Deterministic synthetic XML, never presented as real JaCoCo evidence.
import copy
import json
import os
import tempfile
from unittest.mock import patch
import xml.etree.ElementTree as ET
R = C.__dict__  # module remains import-only
RUN='11111111-1111-1111-1111-111111111111'
FORK=f'{RUN} 2 134217728\n'

def report(covered=True):
    r=ET.Element('report',name='synthetic')
    ET.SubElement(r,'sessioninfo',id=RUN,start='1000',dump='1001')
    p=ET.SubElement(r,'package',name='trial'); c=ET.SubElement(p,'class',name='trial/A',sourcefilename='A.java')
    m=ET.SubElement(c,'method',name='m',desc='()V',line='1')
    source=ET.SubElement(p,'sourcefile',name='A.java')
    ET.SubElement(source,'line',nr='1',mi='0' if covered else '1',ci='1' if covered else '0',mb='0' if covered else '2',cb='2' if covered else '0')
    for node in (r,p,c,m,source):
        for k in C.COUNTERS:
            if k=='CLASS' and node is m: continue
            total=2 if k=='BRANCH' else 1
            ET.SubElement(node,'counter',type=k,missed='0' if covered else str(total),covered=str(total) if covered else '0')
    return ET.tostring(r)

class Reports(unittest.TestCase):
    def evaluate(self,data=None,**kwargs):
        args=dict(expected=['src/main/java/trial/A.java'],source_lines={'src/main/java/trial/A.java':1},
                  thresholds={'lines':100,'methods':100,'branches':100},
                  production={'trial/A':{'id':'a'*16,'INSTRUCTION':1,'BRANCH':2,'LINE':1,'METHOD':1,'COMPLEXITY':1}},
                  execution={'trial/A':{}},run_id=RUN,started_ns=1000000000,finished_ns=1002000000)
        args.update(kwargs);return C.evaluate_report(report() if data is None else data,**args)
    def test_real_doctype_recognized_without_resolving_it(self):
        self.assertEqual(self.evaluate(C.DOCTYPE.encode()+report())['failures'],[])
        for data in [b'<report>',b'<!DOCTYPE report SYSTEM "file:///sentinel">'+report(),b'<!DOCTYPE report [<!ENTITY x SYSTEM "file:///sentinel">]>'+report(),report().replace(b'<report',b'<wrong',1)]:
            with self.subTest(data=data[:50]),self.assertRaises(Exception): self.evaluate(data)
    def test_unexecuted_class_included_as_zero_not_unknown(self):
        r=self.evaluate(report(False),execution={})
        self.assertEqual(r['metrics']['methods']['percent'],0);self.assertEqual(len(r['failures']),3)
        with self.assertRaisesRegex(ValueError,'Unexecuted'): self.evaluate(execution={})
    def test_missing_stale_foreign_inconsistent_report(self):
        for data in [report().replace(RUN.encode(),b'foreign'),report().replace(b'start="1000"',b'start="1"'),
                     report().replace(b'covered="2"',b'covered="3"',1),report().replace(b'nr="1"',b'nr="2"'),
                     report().replace(b'sourcefilename="A.java"',b'sourcefilename="B.java"')]:
            with self.subTest(data=data[:100]),self.assertRaises(ValueError): self.evaluate(data)
        with self.assertRaises(ValueError): self.evaluate(production={})
        with self.assertRaises(ValueError): self.evaluate(expected=['src/main/java/trial/Never.java'])
    def test_exact_threshold_and_not_applicable(self):
        # Two files, one covered: aggregate 50%, comparison before presentation rounding.
        root=ET.fromstring(report());p=root.find('package');c=copy.deepcopy(p.find('class'));c.set('name','trial/B');c.set('sourcefilename','B.java')
        s=copy.deepcopy(p.find('sourcefile'));s.set('name','B.java')
        for n in (c,s):
            for counter in n.iter('counter'): counter.set('missed',counter.get('covered'));counter.set('covered','0')
        s.find('line').attrib.update(mi='1',ci='0',mb='2',cb='0');p.append(c);p.append(s)
        for n in (root,p):
            for counter in n.findall('counter'): counter.set('missed',counter.get('covered'))
        production={n:{'id':'a'*16,'INSTRUCTION':1,'BRANCH':2,'LINE':1,'METHOD':1,'COMPLEXITY':1} for n in ['trial/A','trial/B']}
        opts=dict(expected=['src/main/java/trial/A.java','src/main/java/trial/B.java'],source_lines={'src/main/java/trial/A.java':1,'src/main/java/trial/B.java':1},production=production)
        self.assertEqual(self.evaluate(ET.tostring(root),thresholds=dict(lines=50,methods=50,branches=50),**opts)['failures'],[])
        self.assertIn('lines threshold unmet',self.evaluate(ET.tostring(root),thresholds=dict(lines=50.00000000000001,methods=50,branches=50),**opts)['failures'])
        zero=ET.fromstring(report())
        for n in zero.iter('counter'):
            if n.get('type')=='BRANCH': n.set('covered','0')
        zero.find('package/sourcefile/line').set('cb','0')
        production={'trial/A':{**production['trial/A'],'BRANCH':0}}
        with self.assertRaisesRegex(ValueError,'NOT_APPLICABLE'): self.evaluate(ET.tostring(zero),production=production)
    def test_class_ids_agent_and_sessions(self):
        classes=C.class_info('  INST   BRAN   LINE   METH   CXTY   ELEMENT\n 1 2 1 1 1 class 0xaaaaaaaaaaaaaaaa trial/A\n')
        data='Session "'+RUN+'": start - end\naaaaaaaaaaaaaaaa 1 of 2 trial/A\n'
        self.assertIn('trial/A',C.execution_info(data,RUN,classes,['trial/A']))
        for changed in ['',data.replace(RUN,'old'),data.replace('aaaaaaaaaaaaaaaa','bbbbbbbbbbbbbbbb'),data.replace('1 of','0 of')]:
            with self.assertRaises(ValueError): C.execution_info(changed,RUN,classes,['trial/A'])
    def test_surefire_assertion_vs_infrastructure(self):
        base=b'<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="x" classname="trial.ATest"/></testsuite>'
        self.assertEqual(C.surefire([base])['passed'],1)
        failure=base.replace(b'failures="0"',b'failures="1"').replace(b'/>',b'><failure type="org.opentest4j.AssertionFailedError"/></testcase>')
        self.assertEqual(C.surefire([failure])['failures'],1)
        for data in [[],[b'<testsuite/>'],[base.replace(b'tests="1"',b'tests="0"')],[failure.replace(b'org.opentest4j.AssertionFailedError',b'java.io.IOException')],[base.replace(b'skipped="0"',b'skipped="1"').replace(b'/>',b'><skipped/></testcase>')]]:
            with self.assertRaises(ValueError): C.surefire(data)
    def test_structured_pom_keeps_limits_original_and_single_fork(self):
        original=(ROOT/'templates/java-http/service/pom.xml').read_bytes();effective=C.derive_pom(original,RUN)
        self.assertEqual(original,(ROOT/'templates/java-http/service/pom.xml').read_bytes())
        self.assertIn(b'-Xmx128m -XX:ActiveProcessorCount=2 -javaagent:',effective)
        self.assertIn(b'<forkCount>1</forkCount>',effective);self.assertIn(RUN.encode(),effective)
        self.assertEqual(effective,C.derive_pom(original,RUN))

spec = importlib.util.spec_from_file_location('java_quality_runner', ROOT/'src/java-quality-runner.py')
Q = importlib.util.module_from_spec(spec);spec.loader.exec_module(Q)

class Lifecycle(unittest.TestCase):
    def test_quality_create_failure_never_exports_daemon_text_or_discards_recovery(self):
        private = 'SYNTHETIC_SECRET\n::error::not-an-instruction'
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            work = root/'work'
            work.mkdir()
            out = root/'compile'
            failure = Q.J.DockerFailure('http-401', 'image-acquisition', receipt_only=True)
            def client(args):
                if args[0] == 'create':
                    (out/'java-test-container.id').write_text('a'*64)
                    raise failure
                raise Q.subprocess.CalledProcessError(1, [private], stderr=private.encode())
            with patch.object(Q.J, 'capacity'), patch.object(Q, 'recheck'), \
                    patch.object(Q.J, 'client_output', side_effect=client), \
                    patch.object(Q.J, 'collect') as collect, self.assertRaises(Q.PhaseError) as caught:
                Q.phase(work, out, ['mvn'], {'config':CONFIG}, root)
            self.assertIs(caught.exception.primary, failure)
            self.assertFalse(caught.exception.retired or caught.exception.collected)
            collect.assert_not_called()
            errors = (out/'errors.json').read_text()
            first, secondary = json.loads(errors)
            self.assertEqual(first['container'], {'operation':'image-acquisition', 'symptom':'http-401'})
            self.assertEqual(secondary['stage'], 'cleanup')
            self.assertNotRegex(errors+str(caught.exception)+repr(failure.__notes__), 'SYNTHETIC_SECRET|::error::')
            self.assertTrue(work.exists())

    def test_formatter_failure_preserves_quality_primary_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            work = root/'work'
            work.mkdir()
            failure = Q.J.DockerFailure('invalid-response')
            errors = [('execution', failure), ('cleanup', RuntimeError('SYNTHETIC_SECRET'))]
            with patch.object(Q.J, 'capacity'), patch.object(Q, 'recheck'), \
                    patch.object(Q.J, 'execute', return_value=(1,1,2,False,errors)), \
                    patch.object(Q.J, 'error_message', side_effect=ValueError('SYNTHETIC_SECRET')), \
                    self.assertRaises(Q.PhaseError) as caught:
                Q.phase(work, root/'compile', ['mvn'], {'config':CONFIG}, root)
            self.assertIs(caught.exception.primary, failure)
            self.assertFalse(caught.exception.retired or caught.exception.collected)
            self.assertNotIn('SYNTHETIC_SECRET', (root/'compile/errors.json').read_text()+str(caught.exception)+repr(failure.__notes__))

    def test_state_receipt_failure_is_secondary_to_verified_process_exit(self):
        for code in (0, 7):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as d:
                work = Path(d)
                out = work/'compile'
                out.mkdir()
                def client(args):
                    if args[0] == 'create':
                        (out/'java-test-container.id').write_text('a'*64)
                        return 'a'*64
                    if args[0] == 'ps':
                        return ''
                    if '--format' in args:
                        return json.dumps(dict(ExitCode=code, OOMKilled=False, Running=False, Status='exited',
                                               StartedAt='2026-01-01T00:00:00Z', Error='', other='SYNTHETIC_SECRET'))
                    return container_info(out)
                (out/'process-state.json').mkdir()
                observed = {}
                with patch.object(Q.J, 'client_output', side_effect=client), patch.object(Q.J, 'bounded_client', return_value=code):
                    status, _, _, retired, errors = Q.J.execute(work, out, ['mvn'], CONFIG['limits'], observation=observed)
                os.close(observed['logFd'])
                self.assertTrue(retired)
                self.assertEqual((status, observed['processExitCode']), (code, code))
                self.assertEqual([s for s,_ in errors], (['execution'] if code else [])+['exit receipt'])

    def test_quality_maven_resolution_preserves_primary_error_and_retires_log(self):
        with tempfile.TemporaryDirectory() as d:
            parent=Path(d); work=parent/'work'; work.mkdir()
            opened=[]
            def execute(work, out, *args, observation):
                with (out/'unit-tests.log').open('w+b') as log:
                    log.write(b'[ERROR] Could not transfer artifact org.junit.jupiter:junit-jupiter:jar:1 '
                              b'from/to central (https://PRIVATE/): HTTP Status: 502\n')
                    opened.append(os.dup(log.fileno()))
                observation.update(logFd=opened[-1], category='unknown', allowProcessDiagnostic=True)
                return 1,1,2,True,[('execution',ValueError('primary failure'))]
            with patch.object(Q.J,'capacity'),patch.object(Q,'recheck'),patch.object(Q.J,'execute',side_effect=execute), \
                    patch.object(Q.J,'collect'),self.assertRaises(Q.PhaseError) as caught:
                Q.phase(work,parent/'compile',['mvn',*Q.J.MAVEN_ARGS,'test-compile'],{'config':CONFIG},parent)
            self.assertEqual(str(caught.exception.primary),'primary failure')
            note,=caught.exception.primary.__notes__
            self.assertIn('"httpStatus": 502',note)
            self.assertNotIn('PRIVATE',note)
            with self.assertRaises(OSError):
                os.fstat(opened[-1])

    def test_exit_collection_cleanup_errors_never_pass(self):
        with tempfile.TemporaryDirectory() as d:
            parent=Path(d);work=parent/'work';work.mkdir()
            request={'config':CONFIG}
            for index,(retired,errors) in enumerate([(True,[('execution',TimeoutError('primary timeout'))]),(False,[('cleanup',ValueError('retirement failed'))])]):
                with patch.object(Q.J,'capacity'),patch.object(Q,'recheck'),patch.object(Q.J,'execute',return_value=(1,1,2,retired,errors)),patch.object(Q.J,'collect',side_effect=OSError('ENOSPC')) as collect:
                    with self.assertRaises(Q.PhaseError) as caught: Q.phase(work,parent/str(index),['mvn'],request,parent)
                    self.assertIn('primary timeout' if retired else 'retirement failed',str(caught.exception))
                    self.assertEqual(collect.call_count,1 if retired else 0)
    def test_quality_collector_rejects_links_fifos_and_limits(self):
        for kind in ('link','fifo','bytes','count'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as d:
                root=Path(d);work=root/'work';out=root/'out';work.mkdir();out.mkdir();(work/'service').mkdir()
                target=work/'service/pom.xml';sentinel=root/'sentinel';sentinel.write_text('harmless external sentinel')
                if kind=='link':target.symlink_to(sentinel)
                elif kind=='fifo':os.mkfifo(target)
                else:target.write_text('safe original bytes')
                with patch.object(Q.J,'MAX_ENTRIES',0 if kind=='count' else 10000):
                    with self.assertRaises(ValueError):Q.J.collect(work,out,quality_limit=1 if kind=='bytes' else 4096)
                self.assertFalse(any(b'harmless external sentinel' in p.read_bytes() for p in out.rglob('*') if p.is_file()))
    def test_quality_collector_preserves_original_bytes_and_hashes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);work=root/'work';out=root/'out';(work/'service/target/classes').mkdir(parents=True);out.mkdir()
            data=b'\xca\xfe\xba\xbe\xff';(work/'service/target/classes/A.class').write_bytes(data)
            rows=Q.J.collect(work,out,quality_limit=4096)
            self.assertEqual(rows[0]['sha256'],Q.digest(data));self.assertEqual((out/'java-quality-files/service/target/classes/A.class').read_bytes(),data)

def container_info(out):
    return json.dumps([dict(Id='a'*64, Image='sha256:'+'b'*64,
                            Config=dict(Image=Q.J.PIN['builderImage'], Labels={'goldenpath.java-test':str(out)}))])


class Faults(unittest.TestCase):
    def test_all_maven_failures_and_oom_stay_errors_and_retire(self):
        for status,oom in [(1,False),(0,True)]:
            with self.subTest(status=status,oom=oom),tempfile.TemporaryDirectory() as d:
                work=Path(d)/'work';out=Path(d)/'out';work.mkdir();out.mkdir()
                def docker(*args):
                    if args[0]=='create':
                        self.assertIn('2',args);self.assertIn('1g',args);self.assertIn('--read-only',args)
                        (out/'java-test-container.id').write_text('a'*64)
                        return 'a'*64
                    if args[:2]==('inspect','--format'):return json.dumps(dict(ExitCode=status,OOMKilled=oom,Running=False,Error='', Status='exited', StartedAt='2026-01-01T00:00:00Z'))
                    return container_info(out)
                with patch.object(Q.J,'docker',side_effect=docker),patch.object(Q.J,'bounded_client',return_value=status),patch.object(Q.J,'cleanup') as cleanup:
                    code,_,_,retired,errors=Q.J.execute(work,out,['mvn'],CONFIG['limits'])
                    self.assertNotEqual(code,0);self.assertTrue(retired);self.assertEqual(errors[0][0],'execution');cleanup.assert_called_once()
    def test_timeout_interruption_and_receipt_failure_retire_independently(self):
        for failure in [TimeoutError('original timeout'),InterruptedError('original SIGTERM'),OSError('original ENOSPC')]:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as d:
                work=Path(d)/'work';out=Path(d)/'out';work.mkdir();out.mkdir()
                def docker(*args):
                    if args[0]=='create':
                        (out/'java-test-container.id').write_text('a'*64)
                        return 'a'*64
                    return container_info(out)
                with patch.object(Q.J,'docker',side_effect=docker),patch.object(Q.J,'bounded_client',side_effect=failure),patch.object(Q.J,'cleanup',side_effect=ValueError('cleanup failed')) as cleanup:
                    _,_,_,retired,errors=Q.J.execute(work,out,['mvn'],CONFIG['limits'])
                    self.assertFalse(retired);self.assertIs(errors[0][1],failure);self.assertEqual(errors[1][0],'cleanup');cleanup.assert_called_once()
    def test_stale_and_nonmatching_execution_data(self):
        compiled={'trial/A':{'id':'a'*16}}
        for data in ['Session "'+RUN+'": start - end\n', 'Session "'+RUN+'": start - end\nbbbbbbbbbbbbbbbb 1 of 2 trial/A\n',
                     'Session "'+RUN+'": start - end\naaaaaaaaaaaaaaaa 3 of 2 trial/A\n']:
            with self.assertRaises(ValueError): C.execution_info(data,RUN,compiled,['trial/A'])
    def test_config_unknown_nan_bool_and_unmatched_exclusions(self):
        for c in [{**CONFIG,'thresholds':dict(lines=float('nan'),methods=80,branches=70)},
                  {**CONFIG,'thresholds':dict(lines=True,methods=80,branches=70)},
                  {**CONFIG,'limits':dict(timeoutSeconds=300,maxOutputBytes=4095)},
                  {**CONFIG,'include':['src/main/java/../../sentinel']},
                  {**CONFIG,'include':['src/main/java/*.java']}]:
            with self.assertRaises(ValueError):C.validate_config(c)
        with self.assertRaises(ValueError):C.expected_files({**CONFIG,'exclude':['src/main/java/Absent.java']},[{'path':'service/src/main/java/A.java'}])
    def test_missing_inconsistent_or_malformed_surefire(self):
        for data in [b'<testsuite',b'<!DOCTYPE testsuite SYSTEM "file:///sentinel"><testsuite/>',
                     b'<testsuite tests="1" failures="0" errors="1" skipped="0"><testcase name="x" classname="A"><error/></testcase></testsuite>',
                     b'<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase name="x" classname="A"/></testsuite>']:
            with self.assertRaises(Exception): C.surefire([data])
    def test_phase_evidence_failure_preserves_primary_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            work=Path(d)/'work';work.mkdir();primary=TimeoutError('original timeout')
            with patch.object(Q.J,'capacity'),patch.object(Q,'recheck'),patch.object(Q.J,'execute',return_value=(1,1,2,True,[('execution',primary)])),patch.object(Q.J,'collect',side_effect=OSError('artifact hash failure')):
                with self.assertRaises(Q.PhaseError) as caught:Q.phase(work,Path(d)/'out',['mvn'],{'config':CONFIG},Path(d))
                self.assertIs(caught.exception.primary,primary);self.assertFalse(caught.exception.collected)
                self.assertIn('artifact hash failure',' '.join(primary.__notes__));self.assertTrue(work.exists())

class InputBinding(unittest.TestCase):
    def test_recheck_rejects_changed_source_engine_or_configuration(self):
        request={'node':'node','engine':'/engine','consumer':'/consumer','receipt':{'source':'committed','engine':'pinned','config':'original'}}
        with patch.object(Q.subprocess,'check_output',return_value=json.dumps(request['receipt'])): Q.recheck(request)
        for key in request['receipt']:
            with self.subTest(key=key),patch.object(Q.subprocess,'check_output',return_value=json.dumps({**request['receipt'],key:'changed'})):
                with self.assertRaisesRegex(ValueError,'inputs changed'):Q.recheck(request)
    def test_no_follow_input_reads_reject_special_and_linked_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);sentinel=root/'sentinel';sentinel.write_bytes(b'harmless sentinel')
            (root/'link').symlink_to(sentinel);os.mkfifo(root/'fifo')
            for name in ('link','fifo'):
                with self.assertRaises((OSError,ValueError)):Q.safe_read(root/name)
            with self.assertRaises(ValueError):Q.safe_read(sentinel,2)


class FixtureAcceptance(unittest.TestCase):
    """Synthetic producers, real collection, contracts, hash verifier and fixture entry point."""

    def make_case(self, name):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        parent = Path(tmp.name)
        out = parent/name
        out.mkdir()
        config = copy.deepcopy(CONFIG)
        config['thresholds'] = dict(lines=80, methods=40, branches=70)
        if name == 'threshold':
            config['thresholds'] = dict.fromkeys(C.METRICS, 100)
        consumer = parent/'consumer'
        sources = {'service/pom.xml':(ROOT/'templates/java-http/service/pom.xml').read_bytes(),
                   'service/src/main/java/trial/A.java':b'class A {}',
                   'service/quality-gate.json':json.dumps(config,indent=2).encode()+b'\n'}
        if name == 'unexercised':
            sources['service/src/main/java/trial/Never.java'] = b'class Never {}'
        for file, data in sources.items():
            (consumer/file).parent.mkdir(parents=True, exist_ok=True)
            (consumer/file).write_bytes(data)
        inputs = dict(commit='a'*40, binding={'engineCommit':'b'*40}, source={'files':[
            {'path':k,'sha256':Q.digest(v),'mode':'644'} for k,v in sources.items()]})
        methods = [('ServerTest','realHttpReadinessIdentityAndGreeting'),('ServerTest','rejectsMissingBuildIdentity'),
                   ('AgentTest','actualAgentAndLimits')]
        negative = {'assertion':'controlledAssertion','unsafe-output':'createReportLink',
                    'evidence-error':'replaceExecutionData'}
        if name in negative:
            methods.append(('NegativeTest',negative[name]))
        sentinel = parent/'sentinel'
        sentinel.write_text('HARMLESS_EXTERNAL_JAVA_QUALITY_SENTINEL')

        def producer(work, directory, *args, **kwargs):
            cid = 'c'*64
            (directory/'java-test-container.id').write_text(cid)
            Q.write(directory/'java-test-container.json',dict(id=cid,owner=str(directory),reference=Q.J.PIN['builderImage']))
            halted = name == 'premature-exit' and directory.name == 'tests'
            Q.write(directory/'process-state.json',dict(ExitCode=int(halted),Running=False,OOMKilled=False,Error=''))
            target = work/'service/target'
            if directory.name == 'compile':
                for kind in ('classes','test-classes'):
                    (target/kind).mkdir(parents=True)
                    (target/kind/'A.class').write_bytes(b'synthetic')
            elif directory.name == 'tests':
                reports = target/'surefire-reports'
                reports.mkdir()
                proof = reports/'fork-proof'
                proof.write_text(FORK)
                os.utime(proof, ns=(1000000000,1000000000))
                if halted:
                    (directory/'unit-tests.log').write_text(
                        '[ERROR] The forked VM terminated without properly saying goodbye.\n'
                        '[ERROR] Process Exit Code: 73\n')
                    return 1,1000000000,1002000000,True,[
                        ('execution',ValueError('Java test process failed with exit status 1'))]
                if name == 'unsafe-output':
                    (reports/'external-link').symlink_to(sentinel)
                suite = ET.Element('testsuite',tests=str(len(methods)),failures=str(int(name=='assertion')),errors='0',skipped='0')
                for cls, method in methods:
                    case = ET.SubElement(suite,'testcase',classname='trial.'+cls,name=method)
                    if method == 'controlledAssertion':
                        ET.SubElement(case,'failure',type='org.opentest4j.AssertionFailedError',message='HTTP 429')
                xml = reports/'TEST-trial.xml'
                xml.write_bytes(ET.tostring(suite))
                os.utime(xml, ns=(1000000000,1000000000))
                data = target/'jacoco.exec'
                if name == 'evidence-error':
                    data.mkdir()
                else:
                    data.write_bytes(b'synthetic')
            else:
                d = work/'report'
                classes = sorted(set('trial/'+c for c,_ in methods))
                line = '1 2 1 1 1 class 0xaaaaaaaaaaaaaaaa '
                production = ['trial/A']
                root = ET.fromstring(report(name!='threshold'))
                if name == 'unexercised':
                    production.append('trial/Never')
                    missed = ET.fromstring(report(False).replace(b'trial/A',b'trial/Never').replace(b'A.java',b'Never.java'))
                    package = root.find('package')
                    package.extend(missed.find('package').findall('class')+missed.find('package').findall('sourcefile'))
                    for node in (root,package):
                        for c in node.findall('counter'):
                            c.set('missed',c.get('covered'))
                (d/'jacoco.xml').write_bytes(ET.tostring(root))
                (d/'classes.txt').write_text(''.join(line+c+'\n' for c in production))
                (d/'test-classes.txt').write_text(''.join(line+c+'\n' for c in classes))
                (d/'execution.txt').write_text(f'Session "{RUN}": start - end\n'+''.join(
                    'aaaaaaaaaaaaaaaa 1 of 2 '+c+'\n' for c in classes+['trial/A']))
            start = {'compile':998000000,'tests':1000000000,'report':1002000000}[directory.name]
            return 0,start,start+2000000,True,[]

        Q.write(out/'inputs.json',inputs)
        Q.write(out/'quality-gate.json',config)
        Q.write(out/'effective-config.json',config)
        with patch.object(Q,'tools'),patch.object(Q,'recheck'),patch.object(Q.J,'capacity'), \
                patch.object(Q.J,'execute',side_effect=producer):
            execution=Q.run(dict(output=str(out),receipt=inputs,consumer=str(consumer),config=config,runId=RUN))
        Q.write(out/'execution-result.json',execution)
        digest=Q.digest((out/'quality-gate.json').read_bytes())
        binding=dict(inputs['binding'],consumerCommit=inputs['commit'],runId=RUN,
                     qualityConfigurationSha256=digest,effectiveConfigurationSha256=digest)
        Q.write(out/'result.json',dict(execution,schema='java-quality-result/v1',binding=binding,
                output=str(out),runId=RUN,startedAt='start',finishedAt='end'))
        self.assertFalse(Path(json.loads((out/'work.json').read_text())['path']).exists())
        return dict(output=str(out),name=name,inputs=inputs,consumerCommit=inputs['commit'],
                    engineCommit=inputs['binding']['engineCommit'],config=config,started=0,exitCode=execution['exitCode'])

    def check(self, request, *, seal=True):
        out = Path(request['output'])
        if seal:
            files = sorted(p for p in out.rglob('*') if p.is_file() and p.name!='checksums.json')
            manifest = dict(schema='java-quality-hashes/v1',runId=RUN,artifacts=[
                dict(path=str(p.relative_to(out)),sha256=Q.digest(p.read_bytes())) for p in files])
            (out/'checksums.json').write_text(json.dumps(manifest))
        script = """import {verifyFixture} from './implementation/tests/integration/java-quality.mjs';
                    import fs from 'node:fs';
                    console.log(JSON.stringify(verifyFixture(JSON.parse(fs.readFileSync(0)))));"""
        raw=Q.subprocess.check_output(['node','--input-type=module','-e',script],cwd=ROOT,input=json.dumps(request).encode())
        self.assertLess(len(raw),1024)
        self.assertNotRegex(raw.decode(),r'PRIVATE|SECRET|::|\\n|https:|HARMLESS|/tmp|arbitrary')
        return json.loads(raw)

    def test_controlled_cases(self):
        for name,code,cause in [('pass',0,'quality-satisfied'),('threshold',1,'coverage-threshold'),
                ('assertion',1,'junit-assertion'),('evidence-error',2,'execution-data-directory'),
                ('unexercised',1,'uncovered-class'),('unsafe-output',2,'report-symlink'),
                ('premature-exit',2,'fork-terminated')]:
            with self.subTest(name=name):
                result=self.check(self.make_case(name))
                self.assertTrue(result['fixtureAccepted'],result)
                self.assertEqual((result['exitCode'],result['observedCause'],result['cleanup']),(code,cause,'complete'))
                self.assertEqual(result['fork'], dict(activeProcessors=2,maxHeapBytes=134217728,jacocoSessionVerified=True))
                self.assertTrue(result['producerRetired'] and result['integrityVerified'] and result['attributionVerified'])

    def test_single_current_fork_and_attributed_premature_exit(self):
        for name in ('pass','assertion','premature-exit'):
            req = self.make_case(name)
            tests = Path(req['output'])/'tests'
            proof = tests/'java-test-reports/fork-proof'
            for content, timestamp in [(FORK,1), (FORK.replace(RUN,'foreign'),1000000000), (FORK*2,1000000000),
                                       (FORK.replace(' 2 ',' 4 '),1000000000), (FORK.replace('134217728','0'),1000000000)]:
                proof.write_text(content)
                os.utime(proof, ns=(timestamp,timestamp))
                self.reject(req)
            proof.unlink()
            self.reject(req)
        req = self.make_case('premature-exit')
        tests = Path(req['output'])/'tests'
        log = tests/'unit-tests.log'
        original = log.read_text()
        for text in ('HTTP 429', 'Process Exit Code: 73', original.replace('73','730'),
                     original + '[ERROR] Process Exit Code: 137\n'):
            log.write_text(text)
            self.reject(req)
        log.write_text(original)
        state = tests/'process-state.json'
        state.write_text(json.dumps(dict(json.loads(state.read_text()),OOMKilled=True)))
        self.reject(req)

    def test_assertion_fixture_contains_the_simulated_rate_limit(self):
        req = self.make_case('assertion')
        xml = Path(req['output'])/'tests/java-test-reports/TEST-trial.xml'
        xml.write_bytes(xml.read_bytes().replace(b'HTTP 429',b'arbitrary'))
        os.utime(xml, ns=(1000000000,1000000000))
        self.reject(req)


    def reject(self, request, *, sealed=True):
        result = self.check(request, seal=sealed)
        self.assertFalse(result['fixtureAccepted'] or result['attributionVerified'],result)
        self.assertEqual(result['integrityVerified'],sealed,result)
        return result

    def test_sealed_operational_errors_are_not_negative_success(self):
        for name in ('evidence-error','unsafe-output'):
            request = self.make_case(name)
            out = Path(request['output'])
            for stage, causes in {
                'preparation':['JavaCapacityError: Docker','JavaCapacityError: workspace','JaCoCo download',
                               'JaCoCo checksum mismatch','Invalid configuration'],
                'compile':['Maven resolution unknown','Unclassified Maven','DNS','TLS','Process exit 1',
                           'Compilation failure','Docker start','Timeout','Resource exhaustion'],
                'collection':['Missing evidence','Unexpected collection failure','Cleanup failed']
            }.items():
                for reason in causes:
                    with self.subTest(name=name,reason=reason):
                        # Seal the actual abbreviated shape of an earlier ERROR.
                        with tempfile.TemporaryDirectory() as d:
                            early=Path(d)
                            result=json.loads((out/'result.json').read_text())
                            execution=dict(status='ERROR',exitCode=2,metrics=None,diagnostics=[reason],cleanup='complete')
                            Q.write(early/'result.json',dict(result,**execution,output=d))
                            Q.write(early/'execution-result.json',execution)
                            for filename in ['inputs.json','quality-gate.json','effective-config.json','scope.json','toolchain.json']:
                                Q.shutil.copyfile(out/filename,early/filename)
                            if stage!='preparation':
                                for filename in ['transformation.json','original-pom.xml','effective-pom.xml','work.json']:
                                    Q.shutil.copyfile(out/filename,early/filename)
                            if stage=='collection':
                                Q.shutil.copytree(out/'compile',early/'compile')
                                c=early/'compile/java-test-container.json'
                                c.write_text(json.dumps(dict(json.loads(c.read_text()),owner=str(early/'compile'))))
                            self.reject(dict(request,output=d))

    def test_container_error_is_projected_only_as_a_failed_quality_fixture(self):
        request = self.make_case('unsafe-output')
        path = Path(request['output'])/'compile/errors.json'
        fields = {'operation':'image-acquisition','symptom':'http-403'}
        for detail in (fields, dict(fields, symptom='::error::SYNTHETIC_SECRET')):
            path.write_text(json.dumps([dict(stage='execution', container=detail, message='SYNTHETIC_SECRET')]))
            result = self.reject(request)
            self.assertEqual(result.get('container'), fields if detail == fields else None)
            self.assertNotIn('SYNTHETIC_SECRET', json.dumps(result))

    def test_resealed_wrong_receipts_and_untrusted_output(self):
        hostile='org.PRIVATE:artifact:2 https://user:SECRET@host/arbitrary\n::error::\x1b'+('X'*10000)
        for name in ('evidence-error','unsafe-output'):
            req=self.make_case(name)
            out=Path(req['output'])
            errors='tests/errors.json'
            for file,mutate in [
                (errors,lambda v:v[0].update(stage='execution')),
                (errors,lambda v:v[0]['rejection'].update(phase='compile')),
                (errors,lambda v:v[0]['rejection'].update(kind='unknown')),
                (errors,lambda v:v[0]['rejection'].update(kind=hostile)),
                (errors,lambda v:v[0]['rejection'].update(pathSha256='0'*64)),
                (errors,lambda v:v[0]['rejection'].update(runId='old')),
                (errors,lambda v:v[0].pop('rejection')),
                (errors,lambda v:v.append(dict(stage='cleanup',message=hostile))),
                ('tests/exit.json',lambda v:v.update(producerRetired=False)),
                ('tests/exit.json',lambda v:v.update(runId='stale')),
                ('tests/exit.json',lambda v:v.update(exitCode=1)),
                ('tests/process-state.json',lambda v:v.update(OOMKilled=True)),
                ('tests/command.json',lambda v:v.update(argv=['mvn','verify'])),
                ('compile/process-state.json',lambda v:v.update(ExitCode=1)),
                ('result.json',lambda v:v.update(recoveryWork=hostile)),
                ('result.json',lambda v:v['diagnostics'].append(hostile)),
                ('result.json',lambda v:v['binding'].update(consumerCommit='f'*40)),
                ('result.json',lambda v:v['binding'].update(engineCommit='f'*40)),
                ('result.json',lambda v:v.update(observedCause=hostile)),
                ('effective-config.json',lambda v:v['thresholds'].update(methods=1)),
            ]:
                with self.subTest(name=name,file=file,mutation=mutate.__code__.co_firstlineno):
                    p=out/file
                    original=p.read_bytes()
                    data=json.loads(original)
                    mutate(data)
                    p.write_text(json.dumps(data))
                    self.reject(req)
                    p.write_bytes(original)
            p=out/errors
            original=p.read_bytes()
            p.write_bytes(original.replace(b'"kind":',b'"kind":"unknown","kind":'))
            self.reject(req)
            p.unlink()
            self.reject(req)
            p.write_bytes(original)
            contradictory=out/('tests/java-test-reports/external-link' if name=='unsafe-output'
                               else 'tests/java-quality-files/service/target/jacoco.exec')
            contradictory.write_bytes(b'wrong result')
            self.reject(req)
            contradictory.unlink()
            xml=out/'tests/java-test-reports/TEST-trial.xml'
            xml.write_bytes(xml.read_bytes().replace(b'trial.NegativeTest',b'trial.OtherTest'))
            os.utime(xml,ns=(1000000000,1000000000))
            self.reject(req)

    def test_hash_verification_and_sentinel_are_mandatory(self):
        req=self.make_case('unsafe-output')
        out=Path(req['output'])
        self.reject(req,sealed=False)
        self.assertTrue(self.check(req)['fixtureAccepted'])
        (out/'leak').write_bytes(b'HARMLESS_EXTERNAL_JAVA_QUALITY_SENTINEL')
        self.reject(req,sealed=False)
        self.assertEqual(self.reject(req)['rejectedAt'],'sentinel')

    def test_incomplete_or_misattributed_failures(self):
        for actual,wrong in [('threshold','assertion'),('assertion','threshold'),
                             ('threshold','unexercised'),('unexercised','threshold')]:
            with self.subTest(actual=actual,wrong=wrong):
                req=self.make_case(actual)
                self.reject(dict(req,name=wrong))
        for name in ('pass','threshold','assertion','unexercised'):
            req=self.make_case(name)
            out=Path(req['output'])
            for rel in ('tests/java-test-reports/TEST-trial.xml','compile/exit.json','tests/exit.json','report/command.json',
                        'tests/java-quality-files/service/target/jacoco.exec','report/java-quality-files/report/jacoco.xml'):
                with self.subTest(name=name,missing=rel):
                    p=out/rel
                    original=p.read_bytes()
                    p.unlink()
                    self.reject(req)
                    p.write_bytes(original)
                    os.utime(p,ns=(1000000000,1000000000))
            for filename in ('execution-result.json','result.json'):
                p=out/filename
                value=json.loads(p.read_bytes())
                value.update(status='FAIL',exitCode=1,diagnostics=[],metrics=None)
                p.write_text(json.dumps(value))
            self.reject(dict(req,name='threshold',exitCode=1))

    def test_multiple_unsafe_objects_never_establish_a_single_cause(self):
        with tempfile.TemporaryDirectory() as d:
            work=Path(d)/'work'
            reports=work/'service/target/surefire-reports'
            reports.mkdir(parents=True)
            (reports/'link').symlink_to('/nonexistent')
            (reports.parent/'jacoco.exec').mkdir()
            with self.assertRaises(Q.J.UnsafeJavaOutput) as error:
                Q.J.collect(work,Path(d),quality_limit=4096)
            self.assertNotIsInstance(error.exception,Q.J.RejectedQualityEntry)


if __name__ == '__main__': unittest.main()
