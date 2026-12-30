"""Generate an offline browser check using the actual UI and synthetic data."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/browser-smoke.html"
html = (ROOT / "static/index.html").read_text()
css = (ROOT / "static/style.css").read_text()
app = (ROOT / "static/app.js").read_text()
mock = r"""
const fixture={profile:{name:'Sample Candidate'},resumes:[{id:1,label:'Engineering',filename:'sample.pdf'}],templates:[{name:'Introduction',body:'Hi {{company}} team'}],jobs:[{id:1,title:'AI Intern',company:'Example Research',url:'https://example.com/job',email:'hr@example.com',status:'ready',description:'Build and evaluate retrieval systems.',body:'',subject:''}],gmail_connected:false,gmail_configured:false};
window.fetch=async(url,options={})=>{
 const method=options.method||'GET',job=fixture.jobs[0];
 let value;
 if(url==='/api/state')value=fixture;
 else if(url.endsWith('/match'))value=[{id:1,label:'Engineering',score:80,matched:['python'],missing:[]}];
 else if(url.endsWith('/company-research'))value=method==='POST'?{queued:true}:{points:['Company site: Builds retrieval software.','JD: Own model evaluation.'],pending:false,needs_url:false};
 else if(url.endsWith('/draft')&&method==='POST'){Object.assign(job,{body:'Hi Hiring team,\\n[write your alignment here]\\n- Built a production pipeline.',subject:'A potential addition to your AI Team.',resume_id:1,status:'draft'});value=job;}
 else if(url.endsWith('/draft')&&method==='PUT'){Object.assign(job,JSON.parse(options.body));value={ok:true};}
 else throw Error('Unexpected request: '+url);
 return new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}});
};
"""
checks = r"""
(async()=>{
 const log=document.createElement('pre');log.id='test-results';document.body.append(log);
 const wait=async(fn)=>{for(let i=0;i<100;i++){if(fn())return;await new Promise(r=>setTimeout(r,20));}throw Error('UI did not reach expected state');};
 const check=(ok,message)=>{if(!ok)throw Error(message);log.textContent+='PASS: '+message+'\\n';};
 try{
  await wait(()=>document.querySelector('[data-job]'));
  document.querySelector('[data-job]').click();
  await wait(()=>document.querySelector('#jobForm'));
  check(!document.querySelector('#generateForm'),'Job details has its own form');
  document.querySelector('#draftTab').click();
  await wait(()=>document.querySelector('#generateForm'));
  check(!document.querySelector('#jobForm'),'Email draft has its own form');
  await wait(()=>document.querySelector('#companyNotes').textContent.includes('Own model evaluation'));
  check(!document.querySelector('[name=alignment]'),'No separate alignment input');
  check(document.querySelector('#companyNotes').textContent.includes('retrieval software'),'Technical notes appear beside email editor');
  document.querySelector('#generateForm button').click();
  await wait(()=>document.querySelector('#body'));
  check(document.querySelector('#body').value.includes('[write your alignment here]'),'Company alignment stays editable in email');
  check(document.querySelector('#body').value.includes('- Built a production pipeline.'),'Literal project bullet preserved');
  document.querySelector('#body').value='Complete reviewed message.';
  document.querySelector('#draftForm button').click();
  await wait(()=>fixture.jobs[0].body==='Complete reviewed message.');
  check(true,'Edited email saves');
  document.body.dataset.testStatus='passed';
 }catch(error){log.textContent+='FAIL: '+error.message;document.body.dataset.testStatus='failed';}
})();
"""
html = re.sub(
    r'<link[^>]+href="/static/style.css"[^>]*>', lambda _: f"<style>{css}</style>", html
)
html = re.sub(
    r'<script[^>]+src="/static/app[.]js[^"]*"[^>]*></script>',
    lambda _: f"<script>{mock}\n{app}\n{checks}</script>",
    html,
)
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(html)
print(output)
