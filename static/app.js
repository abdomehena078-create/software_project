'use strict';
(() => {
  const qtype = document.querySelector('#qtype');
  if (qtype) {
    const refresh = () => document.querySelectorAll('[data-type]').forEach(el => {
      el.hidden = !el.dataset.type.split(' ').includes(qtype.value);
    });
    qtype.addEventListener('change', refresh); refresh();
  }
  const app = document.querySelector('#quiz-app');
  if (!app) return;
  const token = app.dataset.csrf;
  const deadline = Date.parse(app.dataset.deadline);
  const global = document.querySelector('#global-state');
  const cards = [...document.querySelectorAll('.answer-card')];
  const cardTimers = new Map();
  const dirty = new Set();
  const saving = new Set();
  const clock = document.querySelector('#clock');
  function setStatus(card, message, type='') {
    const el = card.querySelector('.savestate');
    el.textContent = message; el.className = 'savestate ' + type;
    const nav=document.querySelector('#nav-'+card.dataset.qid);
    if(nav){nav.classList.remove('pending','saved');if(type)nav.classList.add(type);}
  }
  function responseFrom(card) {
    if (card.dataset.type==='written') return {text:card.querySelector('textarea').value};
    return {selected:[...card.querySelectorAll('input:checked')].map(el=>Number(el.value))};
  }
  function hasAnswer(ans) {return 'text' in ans ? Boolean(ans.text.trim()) : ans.selected.length>0;}
  async function save(card) {
    const qid=card.dataset.qid;
    if (saving.has(qid)) return false;
    clearTimeout(cardTimers.get(qid));
    const answer=responseFrom(card); const generation=Number(card.dataset.generation||0); saving.add(qid);setStatus(card,'Saving…','pending');
    try {
      const resp=await fetch(`/attempt/${app.dataset.id}/save`,{
        method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':token},
        body:JSON.stringify({quiz_question_id:Number(qid),revision:Number(card.dataset.revision),answer})
      });
      const data=await resp.json();
      if(!resp.ok) throw new Error(data.error||'Server rejected the response.');
      card.dataset.revision=data.revision;
      if(Number(card.dataset.generation||0)===generation){
        dirty.delete(qid);setStatus(card,hasAnswer(answer)?`Saved · ${data.saved_at.slice(11,19)} UTC`:'Saved blank','saved');
        global.textContent='Most recent save acknowledged by the server.';
      } else {
        dirty.add(qid);setStatus(card,'New changes pending','pending');
        cardTimers.set(qid,setTimeout(()=>save(card),250));
      }
      return true;
    } catch(err){setStatus(card,'Not saved — retry','pending');global.textContent=err.message;dirty.add(qid);return false;}
    finally {saving.delete(qid);}
  }
  for (const card of cards) {
    card.querySelectorAll('input, textarea').forEach(field => field.addEventListener('input', () => {
      card.dataset.generation=String(Number(card.dataset.generation||0)+1);
      dirty.add(card.dataset.qid);setStatus(card,'Pending save','pending');
      clearTimeout(cardTimers.get(card.dataset.qid));cardTimers.set(card.dataset.qid,setTimeout(()=>save(card),850));
    }));
    card.querySelector('.save-button').addEventListener('click',()=>save(card));
    if(card.dataset.revision>0)setStatus(card,'Saved','saved');
  }
  setInterval(()=>{for(const c of cards){if(dirty.has(c.dataset.qid) && !saving.has(c.dataset.qid))save(c);}},15000);
  function tick(){
    const secs=Math.max(0,Math.floor((deadline-Date.now())/1000));
    clock.textContent=`${String(Math.floor(secs/60)).padStart(2,'0')}:${String(secs%60).padStart(2,'0')}`;
    if(secs<60)clock.classList.add('urgent');
    if(secs<=0){global.textContent='Time elapsed. The server will finalize the last saved responses.';
      document.querySelectorAll('.answer-card input,.answer-card textarea,.save-button').forEach(el=>el.disabled=true);}
  }
  tick();setInterval(tick,1000);
  document.querySelector('#submit-attempt').addEventListener('submit',async evt=>{
    evt.preventDefault();
    const count=cards.filter(c=>!hasAnswer(responseFrom(c))).length;
    if(count>0&&!confirm(`${count} questions have no answer. Submit anyway?`))return;
    const notSaved=[];
    for(const c of cards){if(dirty.has(c.dataset.qid)||saving.has(c.dataset.qid)){
      while(saving.has(c.dataset.qid)) await new Promise(r=>setTimeout(r,50));
      if(dirty.has(c.dataset.qid) && !(await save(c))) notSaved.push(c);
    }}
    if(notSaved.length){alert('Some answers could not be saved. Review your connection before submitting.');return;}
    evt.target.submit();
  });
  window.addEventListener('beforeunload',e=>{if(dirty.size){e.preventDefault();e.returnValue='';}});
})();
