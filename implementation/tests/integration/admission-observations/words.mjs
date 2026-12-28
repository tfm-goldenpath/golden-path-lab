// Present only steps that the reader could attribute to the declared job.
export const words = {
  es:{
    title:'Admisión', source:'admission · fuente declarada · solo lectura', navigate:'Recorridos',
    annotationSource:'Anotaciones · fuente declarada · solo lectura',
    annotationWarning:'Solo se leen anotaciones sin autenticar. No confirman el cierre del job, su resultado ni que estén todos los avisos.',
    run:'Ejecución', attempt:'Intento', unspecified:'Referencia sin indicar',
    job:'Job', what:'Qué ocurrió', protected:'Qué se protegió', limit:'Qué falta', next:'Recomendación',
    detail:'Referencias y retirada', codes:'Observaciones por control', control:'Control', expected:'Esperado',
    result:'Observado', engine:'Checkout de integración', image:'Imagen', delivery:'Entrega',
    checks:'Productor', integrity:'Integridad', functional:'Función', cleanup:'Limpieza', retention:'Retención',
    unmatched:'Sin confirmar', incomplete:'Los datos no permiten confirmar el recorrido completo.',
    partial:'Lectura parcial', read:'F13 y L01 leídos', unknown:'Sin datos suficientes para atribuir este paso.',
    cleanupPending:'Los controles coincidieron con lo esperado. La retirada aún requiere revisión.',
    verify:'Consulta el aviso original y la retirada del perfil antes de sacar conclusiones.',
    scope:'Solo se leen avisos del job indicado. La entrada no autentica el origen, no verifica firmas ni autoriza entregas.',
    f13:{
      tab:'Resultados ausentes', question:'¿Llegó la imagen sin resultados al clúster?',
      answer:'La preparación impidió enviar la solicitud. La misma imagen se admitió después con las cuatro evidencias.',
      protected:'CI detectó la ausencia de resultados antes de autorizar la entrega.',
      limit:'El ensayo no midió cómo habría respondido Kubernetes a la solicitud incompleta.',
      next:'Mantén la admisión previa a la emisión como no ejecutada al revisar la cobertura.'
    },
    pair:{
      tab:'Cambio de imagen', question:'¿Se admitió I2 y se bloqueó la imagen sin preparar?',
      answer:'I2 sustituyó a I1 y ambas respondieron por HTTP. Los intentos con I3 dejaron intacta la revisión activa.',
      protected:'Los controles de Deployment y Pod rechazaron la imagen sin preparar en ambas revisiones.',
      limit:'Los casos se asocian al bloque pair. Cada fila solo aporta decisión y control. Los avisos no indican el digest de I3.',
      next:'Contrasta los dos digest preparados con la entrega que querías revisar.'
    },
    events:{
      ci:['Resultados en CI','El inventario estable contiene tres predicados autenticados. Falta la declaración de resultados.','Detectado'],
      admission:['Admisión antes de emitir','La preparación falló por configuración. No se envió ninguna petición a Kubernetes.','Sin ejecutar'],
      recovery:['Recuperación','Con cuatro evidencias autenticadas pasaron la admisión, el despliegue, la comprobación del digest y HTTP.','Admitida'],
      initial:['Despliegue de I1','El actor restringido desplegó la primera imagen. Se comprobó el digest activo.','Admitida'],
      probe:['Pruebas con I3 sobre','Se rechazaron el UPDATE real del Deployment y la creación simulada del Pod (dry-run). La revisión siguió intacta.','Rechazos esperados'],
      replace:['Sustitución por I2','Cambió el digest. Se comprobaron generación, ReplicaSet y Pods de la nueva revisión.','Admitida'],
      http:['Comprobación HTTP','Las respuestas HTTP coincidieron con los commits esperados del consumidor.','Comprobada']
    }
  },
  en:{
    title:'Admission', source:'admission · declared source · read only', navigate:'Journeys',
    annotationSource:'Annotations · declared source · read only',
    annotationWarning:'Only unauthenticated check annotations are available. They cannot establish job completion, the overall result or whether all notices are present.',
    run:'Run', attempt:'Attempt', unspecified:'Reference not provided',
    job:'Job', what:'What happened', protected:'What was protected', limit:'What is missing', next:'Recommendation',
    detail:'References and cleanup', codes:'Observations by control', control:'Control', expected:'Expected',
    result:'Observed', engine:'Integration checkout', image:'Image', delivery:'Delivery',
    checks:'Producer', integrity:'Integrity', functional:'Function', cleanup:'Cleanup', retention:'Retention',
    unmatched:'Unconfirmed', incomplete:'The observations cannot establish the full sequence.',
    partial:'Partial reading', read:'F13 and L01 read', unknown:'Insufficient information to attribute this step.',
    cleanupPending:'The observed controls matched expectations. Cleanup still needs review.',
    verify:'Review the original notice and profile cleanup before drawing conclusions.',
    scope:'Only notices from the stated job are read. Input cannot authenticate origin, verify signatures or grant delivery permission.',
    f13:{
      tab:'Missing results', question:'Did the image reach the cluster without results?',
      answer:'Preparation prevented the request. The same image was later admitted with all four pieces of evidence.',
      protected:'CI detected the missing results before authorizing delivery.',
      limit:'The trial did not measure how Kubernetes would have responded to the incomplete request.',
      next:'Keep pre-issuance admission marked as unexecuted when reviewing coverage.'
    },
    pair:{
      tab:'Image replacement', question:'Was I2 admitted and the unprepared image blocked?',
      answer:'I2 replaced I1 and both responded over HTTP. Attempts with I3 left the active revision intact.',
      protected:'Deployment and Pod controls rejected the unprepared image on both revisions.',
      limit:'Cases are associated through the pair block. Each row gives only a decision and control. Notices give no I3 digest.',
      next:'Compare both prepared digests with the delivery you intended to review.'
    },
    events:{
      ci:['Results in CI','The stable inventory contains three authenticated predicates. The results statement is absent.','Detected'],
      admission:['Admission before issuance','Preparation hit a configuration error. The Kubernetes request was never sent.','Not executed'],
      recovery:['Recovery','With four authenticated statements, admission, rollout, deployed digest and HTTP passed.','Admitted'],
      initial:['I1 deployment','The restricted actor deployed the first image. The live digest was checked.','Admitted'],
      probe:['I3 probes against','The live Deployment UPDATE and the separate Pod CREATE dry-run were rejected. The live revision stayed intact.','Expected denials'],
      replace:['Replacement with I2','The digest changed. Generation, ReplicaSet and Pods were checked on the new revision.','Admitted'],
      http:['HTTP check','The HTTP responses matched the intended consumer commits.','Checked']
    }
  }
};

export function warning(data,lang) {
  const t = words[lang];
  if (data.annotations) {
    const other = data.gaps.filter(code=>code !== 'ANNOTATIONS_ONLY' && code !== 'NO_JOB_END');
    return ['PARTIAL',t.annotationWarning,...other].join(' · ');
  }
  return data.state === 'READ' ? '' : t.partial+' · '+data.gaps.join(' · ');
}

export function story(data, key, lang) {
  const t = words[lang], profile = data[key];
  const items = new Map(profile.steps.map(step=>[step.id,step]));
  function event(kind, ids, suffix='') {
    const steps = ids.map(id=>items.get(id));
    const [title,detail,label] = t.events[kind];
    const matched = steps.every(step=>step.matched);
    return {title:title+suffix,steps,kind,matched,detail:matched ? detail : t.unknown,
      label:matched ? label : t.unmatched};
  }
  const probe = (stage,image) => event('probe',['i3-update','i3-pod-dry-run','intact']
    .map(end=>'l01-'+stage+'-'+end),' '+image);
  const events = key === 'f13' ? [
    event('ci',['f13-ci']),event('admission',['f13-admission']),event('recovery',['f13-recovery'])
  ] : [
    event('initial',['l01-initial-rollout']),probe('initial','I1'),event('replace',['l01-update']),
    probe('replacement','I2'),event('http',['l01-http-both'])
  ];
  const view = {...t[key],events};
  if (!profile.complete) {
    if (events.every(x=>x.matched)) Object.assign(view,{answer:t.cleanupPending,next:t.verify});
    else Object.assign(view,{answer:t.incomplete,protected:t.unknown,limit:t.unknown,next:t.verify});
  }
  return view;
}
