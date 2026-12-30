"""Generate the GitHub Pages demo from the real dashboard; no backend or secrets."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
html = (ROOT / "static/index.html").read_text(encoding="utf-8")
css = (ROOT / "static/style.css").read_text(encoding="utf-8")
app = (ROOT / "static/app.js").read_text(encoding="utf-8")
mock = r"""
let signedIn=false;
const profile={name:'',intro:'',github:'',portfolio:''};
const resumes=[
 {id:1,label:'AI / ML',filename:'sample-ai.pdf',text_length:1500,skills:['python','rag','pytorch','fastapi','embeddings','sql']},
 {id:2,label:'Software Engineering',filename:'sample-sde.pdf',text_length:1320,skills:['javascript','react','typescript','sql','fastapi','testing']}
];
let nextId=1;
const jobs=[];
function addDemo(data){
 if(!/^https?:\/\//i.test(data.url)||!/^\S+@\S+\.\S+$/.test(data.email))throw Error('Enter an HTTP(S) URL and a valid email.');
 if(jobs.some(x=>x.url===data.url&&x.email===data.email))return false;
 jobs.unshift({id:nextId++,url:data.url,email:data.email,title:data.title||'',company:data.company||'',description:data.description||'',status:data.description?'ready':'new',subject:'',body:'',resume_id:null,match_score:null,error:''});return true;
}
const samples=[
 {url:'https://example.com/careers/ai',email:'ai@example.com',company:'Example Research',title:'AI Engineering Intern',description:'Build Python RAG systems with embeddings, PyTorch and FastAPI. Evaluate model quality.'},
 {url:'https://example.com/careers/sde',email:'engineering@example.com',company:'Example Software',title:'Software Engineering Intern',description:'Build React and TypeScript interfaces, SQL APIs and automated testing.'},
 {url:'https://example.com/careers/data',email:'data@example.com',company:'Example Data',title:'Data Engineering Intern',description:'Develop Python and SQL pipelines with automated testing.'}
];

function rankDemo(j){
 const words=j.description.toLowerCase().match(/[a-z]+/g)||[];
 const keywords=[...new Set(resumes.flatMap(r=>r.skills))].filter(s=>words.includes(s));
 return resumes.map(r=>{const matched=keywords.filter(s=>r.skills.includes(s));return {id:r.id,label:r.label,matched,missing:keywords.filter(s=>!r.skills.includes(s)),score:keywords.length?Math.round(100*matched.length/keywords.length):0}}).sort((a,b)=>b.score-a.score);
}
const clone=x=>JSON.parse(JSON.stringify(x));
async function demoApi(path,method='GET',data={}){
 if(!signedIn)throw Error('Sign in with Google first.');
 if(path==='/api/state')return clone({profile,resumes,jobs,templates:[{name:'Sample introduction',body:'Hi {{company}} team'}],gmail_connected:false,gmail_configured:false,ai_provider:'semantic',ai_configured:false});
 if(path==='/api/profile'&&method==='PUT'){Object.assign(profile,data);return {ok:true};}
 if(path==='/api/jobs'&&method==='POST')return {added:addDemo(data)?1:0};
 if(/^\/api\/resumes\/\d+$/.test(path)&&method==='DELETE'){const id=Number(path.split('/').pop());if(jobs.some(j=>j.resume_id===id))throw Error('This sample resume is used in a draft.');const i=resumes.findIndex(r=>r.id===id);if(i>=0)resumes.splice(i,1);return {ok:true};}
 const m=path.match(/^\/api\/jobs\/(\d+)(?:\/([\w-]+))?$/);
 const j=m&&jobs.find(x=>x.id===+m[1]);
 if(!j)throw Error('This feature requires the local version of Give Job.');
 if(m[2]==='company-research')return method==='POST'?{queued:false}:{points:['JD: Build and evaluate the sample technical project.'],pending:false,needs_url:false};
 if(m[2]==='match')return rankDemo(j);
 if(m[2]==='fetch')throw Error('Live job fetching requires the local backend. Paste a sample description instead.');
 if(m[2]==='status'){j.status=data.status;return {ok:true};}
 if(!m[2]&&method==='PUT'){Object.assign(j,data,{status:data.description?'ready':'new',body:'',subject:'',resume_id:null,match_score:null});return {ok:true};}
 if(m[2]==='draft'&&method==='POST'){
  if(!j.description||!profile.name||!resumes.length)throw Error('Add a description, profile and sample resume first.');
  const ranked=rankDemo(j), match=ranked.find(r=>r.id===Number(data.resume_id))||ranked[0];
  Object.assign(j,{status:'draft',resume_id:match.id,match_score:match.score,subject:'Application for '+(j.title||'the opportunity')+' – '+profile.name,body:'Hello '+(j.company||'hiring')+' team,\n\n'+(profile.intro||'I am interested in this opportunity.')+'\n\nI am writing to express interest in '+(j.title||'your opportunity')+'. '+(match.matched.length?'My sample resume includes '+match.matched.join(', ')+'.':'I would welcome the chance to discuss my background.')+'\n\nThank you for your consideration.\n\nBest regards,\n'+profile.name});
  return clone(j);
 }
 if(m[2]==='draft'&&method==='PUT'){Object.assign(j,{subject:data.subject,body:data.body,resume_id:data.resume_id});return {ok:true};}
 throw Error('The public demo cannot send email. Run Give Job locally for Gmail integration.');
}
function demoImport(){
 let added=0;for(const s of samples){if(addDemo(s))added++;}
 refresh();notify(added+' sample jobs imported. No files or Google Sheets were accessed.');
}
function demoExport(){
 const csv=[['Role','Company','URL','Email','Status','Match'],...jobs.map(j=>[j.title,j.company,j.url,j.email,j.status,j.match_score??''])].map(r=>r.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(',')).join('\n');
 const url=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));const a=document.createElement('a');a.href=url;a.download='give-job-demo.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
"""
start = app.index("async function api(")
end = app.index("function notify(", start)
app = (
    app[:start]
    + "async function api(path,method='GET',data={}){return demoApi(path,method,data);}\n"
    + app[end:]
)
app = app.replace(
    "$('#exportBtn').onclick=()=>location.href='/api/export'",
    "$('#exportBtn').onclick=demoExport",
)
app = app.replace(
    "$('#importBtn').onclick=openImport", "$('#importBtn').onclick=demoImport"
).replace(
    "$('#emptyImport').onclick=openImport", "$('#emptyImport').onclick=demoImport"
)
app = app.replace(
    "$('#uploadResume').onclick=uploadResume",
    "$('#uploadResume').onclick=()=>notify('PDF upload and parsing require the local app. This demo uses fictional sample resumes.',true)",
)
start = app.index("function connectGmail(")
end = app.index("function uploadResume(", start)
app = (
    app[:start]
    + "function connectGmail(){notify('Gmail OAuth and real email delivery require the local app. No email can be sent here.',true);}"
    + app[end:]
)
app = app.replace(
    "Draft saved. Connect Gmail in Settings before sending.",
    "Demo draft saved. Real sending is disabled on GitHub Pages.",
)
app = app.replace(
    "Your PDFs stay on this computer.",
    "These are fictional sample resumes; upload real PDFs in the local app.",
)
app = app.replace(
    "Add your own Google OAuth credentials to .env and restart the app. See README for setup.",
    "Real Gmail delivery is available only when running the local app. This hosted demo cannot connect to Gmail.",
)
app = app.replace(
    "Install the optional local AI dependencies to enable MiniLM.",
    "This demo uses simple keyword matching. The local app supports offline MiniLM.",
)
app = app.replace("Gmail disconnected", "Demo mode").replace(
    "Connect Gmail", "Gmail (local only)"
)
app = app.replace("Import jobs", "Import samples")
app = app.replace("refresh().catch((e) => notify(e.message, true));", "")
app = app.replace(
    '$("#importBtn").onclick = openImport;', '$("#importBtn").onclick = demoImport;'
)
app = app.replace(
    '$("#emptyImport").onclick = openImport;', '$("#emptyImport").onclick = demoImport;'
)
app = app.replace(
    '$("#exportBtn").onclick = () => (location.href = "/api/export");',
    '$("#exportBtn").onclick = demoExport;',
)
app = app.replace("Your next opportunity starts here", "Start your job search").replace(
    "Import a spreadsheet of job links and recruiter emails, or add your first application manually.",
    "Import fictional samples or add a job manually to explore the workflow.",
)
app = app.replace("+ Import job list", "+ Import samples")
app = app.replace("Demo mode", "Signed in with Google")
auth = (ROOT / "pages_auth.js").read_text(encoding="utf-8-sig")
login_css = "\n[hidden]{display:none!important}.login-gate{min-height:100vh;display:grid;place-items:center;padding:24px;background:#f4f7f2}.login-card{width:min(100%,430px);background:white;border:1px solid #dce5dc;border-radius:20px;padding:44px 36px;box-shadow:0 12px 48px #174b3010}.login-card h1{font-size:32px;margin:30px 0 10px;line-height:1.15}.login-card p{color:#64736a;line-height:1.65;font-size:14px}.login-card button{margin:24px 0 4px;width:100%;display:flex;justify-content:center;align-items:center;gap:12px;font-size:15px;padding:14px}.google-mark{font-weight:800;font-size:19px;color:#4285f4}.login-error{min-height:22px;font-size:13px!important;color:#8e3930!important}.login-help{border-top:1px solid #e2e9e4;padding-top:17px;margin-top:24px}.login-help a{font-weight:700;color:#245c47;text-decoration:underline}.account-actions{display:flex;align-items:center;gap:10px}.account-email{font-size:12px;color:#64736a;max-width:210px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}@media(max-width:600px){.account-email{display:none}.login-card{padding:32px 24px}}"
login_body = """<section id="loginGate" class="login-gate"><div class="login-card"><div class="brand"><span class="brand-mark">↗</span><div>Give Job<small>JOB OUTREACH</small></div></div><h1>Welcome to Give Job</h1><p>Sign in with your Google account to open your job outreach workspace.</p><button class="secondary" id="googleLogin" type="button"><span class="google-mark">G</span> Continue with Google</button><p id="loginMessage" role="status" class="login-error" aria-live="polite"></p><div class="login-help"><p>We only request basic Google profile information. Your Gmail inbox and sending permissions are not requested.</p><p>Try the hosted workspace, or <a href="./">run the full app locally</a>.</p></div></div></section>"""
html = re.sub(
    r'<body>\s*<div class="shell">',
    lambda _: "<body>" + login_body + '<div class="shell" hidden>',
    html,
)
html = html.replace(
    '</header><section id="mainContent">', '</header><section id="mainContent">'
)
html = re.sub(
    r'<button class="secondary connect" id="topConnect">[\s\S]*?</button>',
    lambda _: (
        '<div class="account-actions"><span id="signedInEmail"></span><button class="secondary" id="topConnect">Gmail (local only)</button><button class="secondary" id="signOut">Sign out</button></div>'
    ),
    html,
)

html = re.sub(
    r'<link[^>]+href="/static/style.css"[^>]*>',
    lambda _: (
        f"<style>{css}\n.demo-banner{{background:#e8f1e8;border:1px solid #b9d3bf;color:#174b30;padding:12px 18px;border-radius:10px;margin:16px 24px 0;font-size:13px;line-height:1.5}}.demo-banner a{{color:#174b30;font-weight:700;text-decoration:underline}}@media(max-width:640px){{.demo-banner{{margin:12px}}}}{login_css}</style>"
    ),
    html,
)
html = html.replace(
    '<section id="mainContent">',
    '<div class="demo-banner"><strong>Interactive demo</strong> · Your Google identity is used for this browser session. Sample resumes and local template drafting; no real Gmail delivery, PDF parsing, scraping or MiniLM. Changes reset when you sign out or reload. <a href="./">Run the full app locally</a>.</div><section id="mainContent">',
)
html = re.sub(
    r'<script[^>]+src="/static/app[.]js[^"]*"[^>]*></script>',
    lambda _: (
        f'<script src="./auth-config.js"></script><script src="https://accounts.google.com/gsi/client" async defer></script><script>{mock}\n{app}\n{auth}</script>'
    ),
    html,
)
output = ROOT / "docs/index.html"
output.parent.mkdir(exist_ok=True)
output.write_text(
    "\n".join(line.rstrip() for line in html.splitlines()) + "\n", encoding="utf-8"
)
(output.parent / ".nojekyll").write_text("", encoding="utf-8")
print(output)
