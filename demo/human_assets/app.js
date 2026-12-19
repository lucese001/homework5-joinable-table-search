/* All corpus strings enter the DOM as text, never HTML. */
const $ = id => document.getElementById(id);
let pair = null, annotator = '', busy = false, failed = false, page = null, side = null, navigation = null;
let selectedJoin = null, selectedSemantic = null;
function node(tag, text, cls) { const n=document.createElement(tag); if(text!==undefined)n.textContent=text; if(cls)n.className=cls; return n; }
function controls(){
  $('yes').disabled=$('no').disabled=busy||failed||!pair;
  for(const id of ['semantic-yes','semantic-no'])$(id).disabled=busy||failed||!pair;
  $('save').disabled=busy||failed||!pair||selectedJoin===null||selectedSemantic===null;
  for(const [id,value,selected] of [['yes',1,selectedJoin],['no',0,selectedJoin],['semantic-yes',1,selectedSemantic],['semantic-no',0,selectedSemantic]]){
    $(id).setAttribute('aria-pressed',String(selected===value));
  }
  $('annotator').disabled=busy;
  $('previous-pair').disabled=busy||failed||!navigation?.previous;
  $('next-pair').disabled=busy||failed||!navigation?.next;
  $('resume').disabled=busy||!annotator||!navigation;
}
function error(e){failed=true; $('status').textContent=e.message; $('retry').hidden=false; controls();}
async function api(path, body){const r=await fetch(path,{cache:'no-store',...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});const data=await r.json();if(!r.ok)throw Error(data.message||'Operazione non riuscita');return data;}
function grid(data){const wrap=node('div',undefined,'scroll'), table=node('table'), head=node('tr'); data.headers.forEach(h=>head.append(node('th',h.header||'(senza intestazione)',h.column_index===data.key_index?'key':'')));const thead=node('thead');thead.append(head);table.append(thead);const body=node('tbody');data.rows.forEach(row=>{const tr=node('tr');row.forEach((v,i)=>tr.append(node('td',v===null?'∅':v,data.headers[i].column_index===data.key_index?'key':'')));body.append(tr);});table.append(body);wrap.append(table);return wrap;}
function card(data,label,which){const a=node('article');a.append(node('p',label,'meta'),node('h2',data.title),node('p',`Chiave: ${data.header||'(senza intestazione)'} · ${data.distinct_count} valori distinti · ${data.total_rows} righe`,'meta'),node('p',data.source||'','meta'),grid(data),node('p',`Prime ${data.rows.length} righe originali; chiave evidenziata. La tabella interna permette di scorrere tutte le righe e colonne.`,'meta'));const b=node('button','Apri tabella');b.onclick=()=>openTable(which);a.append(b);return a;}
async function load(path='/api/next?'+new URLSearchParams({annotator})){
  busy=true;failed=false;pair=null;navigation=null;controls();
  selectedJoin=selectedSemantic=null;
  $('pair').replaceChildren();$('decision').textContent='';$('retry').hidden=true;$('status').textContent='Caricamento…';
  try{
    const d=await api(path);pair=d.pair;navigation=d.navigation||null;
    $('semantic-controls').hidden=!navigation?.dual_labels;
    $('save-help').textContent=navigation?.dual_labels?'Seleziona un voto per ciascuna dimensione, poi salva entrambi. Puoi tornare indietro e correggere le decisioni.':'Il voto viene salvato automaticamente.';
    $('progress').textContent=`${d.progress.done} / ${d.progress.total} completati`;
    $('status').textContent=pair?'Confronta le due chiavi e scegli un giudizio.':'Tutte le coppie assegnate sono state valutate.';
    if(pair){
      $('pair').append(card(pair.source,'Sorgente','source'),card(pair.candidate,'Candidata','candidate'));
      if(navigation?.label!==null && navigation?.label!==undefined){
        selectedJoin=navigation.label;selectedSemantic=navigation.semantic_label??null;
        $('decision').textContent=`Decisione salvata: ${navigation.label===1?'1 · Rilevante':'0 · Non rilevante'}. Puoi correggerla scegliendo l’altro voto.`;
        $('status').textContent=d.progress.done===d.progress.total?'Tutte le coppie completate. Puoi rivedere le tue decisioni.':'Stai rivedendo una coppia già valutata.';
        if(navigation.dual_labels)$('decision').textContent=`Voti salvati: joinabilità ${selectedJoin}; rilevanza semantica ${selectedSemantic}.`;
      }
    }
  }catch(e){error(e);}finally{busy=false;controls();}
}
async function vote(label, semantic_label=null){
  if(busy||failed||!pair)return;
  busy=true;controls();
  try{
    const correction=navigation?.label!==null && navigation?.label!==undefined;
    await api(correction?'/api/revise':'/api/vote',{
      annotator,task_id:pair.task_id,label,receipt:pair.receipt,semantic_label,
      ...(correction?{revision:navigation.revision,event_id:crypto.randomUUID()}: {})
    });
    if(correction)await load('/api/history?'+new URLSearchParams({annotator,task_id:pair.task_id}));
    else await load();
  }catch(e){error(e);}finally{busy=false;controls();}
}
function movePair(direction){if(!busy&&!failed&&pair)load('/api/history?'+new URLSearchParams({annotator,task_id:pair.task_id,direction}));}
$('previous-pair').onclick=()=>movePair('previous');
$('next-pair').onclick=()=>movePair('next');
$('resume').onclick=()=>load();
async function tablePage(offset,start){busy=true;controls();for(const id of ['prev','next','left','right'])$(id).disabled=true;try{page=await api('/api/table?'+new URLSearchParams({annotator,task_id:pair.task_id,side,offset,start}));$('table-page').replaceChildren(grid(page));$('table-count').textContent=`Righe ${page.total_rows?page.offset+1:0}–${page.offset+page.rows.length} / ${page.total_rows}; colonne ${page.start+1}–${page.start+page.headers.length} / ${page.total_columns}`;$('prev').disabled=page.offset===0;$('next').disabled=page.offset+page.rows.length>=page.total_rows;$('left').disabled=page.start===0;$('right').disabled=page.start+page.headers.length>=page.total_columns;}catch(e){$('table-page').replaceChildren(node('p','Caricamento fallito. Chiudi e ricarica la coppia.'));error(e);}finally{busy=false;controls();}}
function openTable(which){side=which;$('table-title').textContent=pair[which].title;$('table-page').replaceChildren();$('table').showModal();tablePage(0,Math.max(0,pair[which].key_index-2));}
$('annotator').onchange=()=>{annotator=$('annotator').value;localStorage.setItem('join-annotator',annotator);if(annotator)load();else{pair=null;navigation=null;$('decision').textContent='';$('pair').replaceChildren();controls();}};
$('retry').onclick=()=>load();
function chooseJoin(value){if(navigation?.dual_labels){selectedJoin=value;controls();}else vote(value);}
$('yes').onclick=()=>chooseJoin(1);$('no').onclick=()=>chooseJoin(0);
$('semantic-yes').onclick=()=>{selectedSemantic=1;controls();};$('semantic-no').onclick=()=>{selectedSemantic=0;controls();};
$('save').onclick=()=>{if(selectedJoin!==null&&selectedSemantic!==null)vote(selectedJoin,selectedSemantic);};
$('close').onclick=()=>$('table').close();$('prev').onclick=()=>tablePage(Math.max(0,page.offset-40),page.start);$('next').onclick=()=>tablePage(page.offset+40,page.start);$('left').onclick=()=>tablePage(page.offset,Math.max(0,page.start-10));$('right').onclick=()=>tablePage(page.offset,page.start+10);
const saved=localStorage.getItem('join-annotator');if(['Luca','Forest','Dragos'].includes(saved)){$('annotator').value=annotator=saved;load();}
