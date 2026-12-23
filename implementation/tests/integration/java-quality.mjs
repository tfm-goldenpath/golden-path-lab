// Real, sequential Java quality evaluations in an independent committed repository.
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync,spawnSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import {initialize,captureConsumer} from '../../../src/consumer.mjs';
import {safeRead} from '../../../src/quality-gate.mjs';
const engine=path.resolve(import.meta.dirname,'../../..');
const fixtures={pass:'PASS',threshold:'FAIL',assertion:'FAIL','evidence-error':'ERROR',unexercised:'FAIL',
 'unsafe-output':'ERROR','premature-exit':'ERROR'};
const sentinelText='HARMLESS_EXTERNAL_JAVA_QUALITY_SENTINEL';

export function verifyFixture(request) {
 const {name,output,exitCode}=request;
 if(!Object.hasOwn(fixtures,name)) throw new Error('Unknown Java quality fixture');
 const summary={name,expected:fixtures[name],observed:'unknown',exitCode:[0,1,2].includes(exitCode)?exitCode:null,
  integrityVerified:false,attributionVerified:false,fixtureAccepted:false};
 let stage='integrity';
 try {
  const verification=JSON.parse(execFileSync('bash',[path.join(engine,'bin/deliver'),'quality','--verify',output],
   {stdio:'pipe',timeout:30000,maxBuffer:16384}));
  if(verification.status!=='HASHES_VERIFIED') throw new Error();
  summary.integrityVerified=true;
  if(['PASS','FAIL','ERROR','NOT_EXECUTED'].includes(verification.result)) summary.observed=verification.result;
  if(name==='unsafe-output') {
   stage='sentinel';
   // Inspect only the exact, verified regular files. Never follow generated links.
   const manifest=JSON.parse(safeRead(path.join(output,'checksums.json')));
   for(const item of manifest.artifacts) {
    if(safeRead(path.join(output,item.path),64*1024**2).includes(sentinelText)) throw new Error();
   }
  }
  stage='attribution';
  const observation=JSON.parse(execFileSync('python3',['-I','-S','-B',path.join(import.meta.dirname,'java-quality-fixtures.py')],
   {input:JSON.stringify({...request,verification}),stdio:'pipe',timeout:30000,maxBuffer:16384}));
  if(observation.rejectedAt) return {...summary,...observation};
  if(!observation.observedCause||!observation.observedPhase||observation.producerRetired!==true||
     observation.cleanup!=='complete'||summary.observed!==summary.expected) throw new Error();
  return {...summary,...observation,attributionVerified:true,fixtureAccepted:true};
 } catch {
  return {...summary,rejectedAt:stage};
 }
}

function run(parent) {
 fs.mkdirSync(parent,{mode:0o700});
 const consumer=path.join(parent,'independent Java consumer');
 const git=(...args)=>execFileSync('git',['-C',consumer,...args],{encoding:'utf8',stdio:'pipe'}).trim();
 const engineCommit=execFileSync('git',['-C',engine,'rev-parse','HEAD'],{encoding:'utf8',stdio:'pipe'}).trim();
 initialize(engine,consumer,'https://example.invalid/local-java-quality-validation',engineCommit,'java-http-consumer/v1');
 git('init','-q');
 const write=(name,value)=>fs.writeFileSync(path.join(consumer,'service',name),typeof value==='string'?value:JSON.stringify(value,null,2)+'\n');
 // Fixture thresholds chosen before execution. The starter does not exercise main,
 // the private constructor or the shutdown hook; this is not a recommended standard.
 const config={schema:'java-quality-gate/v1',include:['src/main/java/'],exclude:[],thresholds:{lines:80,methods:40,branches:70},limits:{timeoutSeconds:300,maxOutputBytes:16777216}};
 for(const name of Object.keys(fixtures)) {
  write('src/test/java/trial/AgentTest.java',`package trial;
import com.sun.management.HotSpotDiagnosticMXBean;
import java.lang.management.ManagementFactory;
import java.nio.file.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class AgentTest {
 @Test void actualAgentAndLimits() throws Exception {
  var args = ManagementFactory.getRuntimeMXBean().getInputArguments();
  assertTrue(args.contains("-Xmx128m"));
  assertTrue(args.contains("-XX:ActiveProcessorCount=2"));
  int processors = Runtime.getRuntime().availableProcessors();
  var vm = ManagementFactory.getPlatformMXBean(HotSpotDiagnosticMXBean.class);
  long heap = Long.parseLong(vm.getVMOption("MaxHeapSize").getValue());
  assertEquals(2, processors);
  assertEquals(128L * 1024 * 1024, heap);
  assertEquals(1L, args.stream().filter(a -> a.startsWith("-javaagent:/quality-tools/jacocoagent.jar=")).count());
  var agent = Class.forName("org.jacoco.agent.rt.RT").getMethod("getAgent").invoke(null);
  var session = Class.forName("org.jacoco.agent.rt.IAgent").getMethod("getSessionId").invoke(agent);
  // Appending makes a second execution visible even if Surefire overwrites its XML.
  var reports = Files.createDirectories(Path.of("target/surefire-reports"));
  Files.writeString(reports.resolve("fork-proof"), session + " " + processors + " " + heap + "\\n",
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
  ${name==='premature-exit'?'Runtime.getRuntime().halt(73);':''}
 }
}
`);
  const selected=name==='threshold'?{...config,thresholds:{lines:100,methods:100,branches:100}}:config;
  write('quality-gate.json',selected);
  for(const file of ['src/test/java/trial/NegativeTest.java','src/main/java/trial/Never.java']) fs.rmSync(path.join(consumer,'service',file),{force:true});
  let method;
  if(name==='assertion') method='controlledAssertion() { org.junit.jupiter.api.Assertions.assertEquals(1,2,"HTTP 429"); }';
  if(name==='evidence-error') method=`replaceExecutionData() throws Exception {
  Path data=Path.of("target/jacoco.exec");
  Files.deleteIfExists(data);
  Files.createDirectory(data);
  org.junit.jupiter.api.Assertions.assertTrue(Files.isDirectory(data,LinkOption.NOFOLLOW_LINKS));
 }`;
  if(name==='unsafe-output') {
   const sentinel=path.join(parent,'harmless-sentinel.txt');
   fs.writeFileSync(sentinel,sentinelText,{flag:'wx'});
   method=`createReportLink() throws Exception {
   Path link=Path.of("target/surefire-reports/external-link");
   Files.createDirectories(link.getParent());
   Files.createSymbolicLink(link,Path.of(${JSON.stringify(sentinel)}));
   org.junit.jupiter.api.Assertions.assertTrue(Files.isSymbolicLink(link));
  }`;
  }
  if(method) write('src/test/java/trial/NegativeTest.java',
   `package trial; import java.nio.file.*; class NegativeTest { @org.junit.jupiter.api.Test void ${method} }\n`);
  if(name==='unexercised') write('src/main/java/trial/Never.java','package trial; public class Never { public int unused(int n) { if(n>0) return 1; return 0; } }\n');
  git('add','.');git('-c','user.name=Local validation','-c','user.email=local@example.invalid','commit','-qm','Committed Java quality case: '+name);
  const inputs=captureConsumer(engine,consumer);
  const consumerCommit=git('rev-parse','HEAD'),output=path.join(parent,name),started=Date.now();
  const command=spawnSync('bash',[path.join(engine,'bin/deliver'),'quality','--consumer',consumer,'--output',output],{cwd:name==='pass'?consumer:'/tmp',encoding:'utf8',timeout:1100000});
  const record=verifyFixture({name,output,config:selected,inputs,engineCommit,consumerCommit,started,exitCode:command.error||command.signal?null:command.status});
  const level=record.fixtureAccepted?'notice':'error';
  console.log(`::${level} title=Java quality::${JSON.stringify(record)}`);
  if(!record.fixtureAccepted) return 1;
 }
 return 0;
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
 try {process.exitCode=run(path.resolve(process.argv[2]));}
 catch {
  console.error('::error title=Java quality::Fixture preparation or execution failed');
  process.exitCode=1;
 }
}
