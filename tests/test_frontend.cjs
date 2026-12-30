/* Dependency-free UI logic tests. Run: node --test tests/test_frontend.cjs */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(
  path.join(__dirname, "../static/app.js"),
  "utf8",
);
const boot = source.lastIndexOf("\ninitializeApp();");
if (boot < 0) throw Error("UI startup section not found");
function setup() {
  const nodes = new Map();
  const get = (s) => {
    if (!nodes.has(s))
      nodes.set(s, {
        innerHTML: "",
        textContent: "",
        className: "",
        disabled: false,
        dataset: {},
        classList: { toggle() {} },
        showModal() {
          this.open = true;
        },
        close() {
          this.open = false;
        },
      });
    return nodes.get(s);
  };
  const ctx = vm.createContext({
    document: { querySelector: get, querySelectorAll: () => [] },
    URL,
    FormData,
    console,
    setTimeout: () => 1,
    clearTimeout: () => {},
    fetch: async () => {
      throw Error("Unexpected fetch");
    },
  });
  vm.runInContext(source.slice(0, boot), ctx);
  return { ctx, get, run: (code) => vm.runInContext(code, ctx) };
}
test("untrusted job titles and email fields are escaped", () => {
  const { run } = setup();
  assert.equal(
    run(`esc('<img src=x onerror="alert(1)">')`),
    "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;",
  );
  assert.match(
    run(`field('Company','company','" onfocus="bad')`),
    /&quot; onfocus=&quot;bad/,
  );
});
test("pipeline metrics count drafts, awaiting review and replies correctly", () => {
  const { run } = setup();
  const html = run(
    `state.jobs=[{status:'new'},{status:'ready'},{status:'draft'},{status:'sent'},{status:'replied'}];stats()`,
  );
  assert.match(html, /Applications[\s\S]*?<strong>5<\/strong>/);
  assert.match(html, /Awaiting review[\s\S]*?<strong>2<\/strong>/);
  assert.match(html, /Drafts ready[\s\S]*?<strong>1<\/strong>/);
  assert.match(html, /Sent[\s\S]*?<strong>2<\/strong>/);
  assert.match(html, /1 replies recorded/);
});
test("job table renders search and status filters, escaped rows and match score", () => {
  const { run, get } = setup();
  run(
    `state.jobs=[{id:1,title:'AI Intern',email:'ai@example.com',company:'Example AI',url:'https://example.com/ai',status:'draft',match_score:84},{id:2,title:'Software Intern',email:'dev@example.com',company:'Example SDE',url:'https://example.com/sde',status:'new',match_score:null}];renderRows()`,
  );
  assert.match(get("#jobTable").innerHTML, /AI Intern/);
  assert.match(get("#jobTable").innerHTML, /84%/);
  assert.match(get("#jobTable").innerHTML, /Software Intern/);
  run(`search='ai intern';renderRows()`);
  assert.match(get("#jobTable").innerHTML, /Showing 1 of 2/);
  assert.doesNotMatch(get("#jobTable").innerHTML, /Software Intern/);
  run(`search='';filter='new';renderRows()`);
  assert.match(get("#jobTable").innerHTML, /Software Intern/);
  assert.doesNotMatch(get("#jobTable").innerHTML, /AI Intern/);
  run(`filter='replied';renderRows()`);
  assert.match(get("#jobTable").innerHTML, /No matching applications/);
});
test("resume comparison displays correct candidate score and relevant skills", () => {
  const { run } = setup();
  const html = run(
    `matchCards([{id:1,label:'AI/ML',score:84,matched:['python','rag'],missing:['sql'],improvement_points:['Add a concrete example of SQL experience if you have it.']},{id:2,label:'SDE',score:20,matched:['python'],missing:['rag']}])`,
  );
  assert.match(html, /AI\/ML · Best match/);
  assert.match(html, /84%/);
  assert.match(html, /python/);
  assert.match(html, /chip miss/);
  assert.match(html, /sql/);
  assert.match(html, /Add a concrete example of SQL experience/);
});
test("API wrapper sends the required local security header and JSON body", async () => {
  const { ctx, run } = setup();
  let seen;
  ctx.fetch = async (url, options) => {
    seen = { url, options };
    return { ok: true, json: async () => ({ added: 1 }) };
  };
  const result = await run(
    `api('/api/jobs','POST',{email:'test@example.com'})`,
  );
  assert.equal(seen.url, "/api/jobs");
  assert.equal(seen.options.method, "POST");
  assert.equal(seen.options.headers["X-Give-Job"], "local");
  assert.equal(seen.options.headers["Content-Type"], "application/json");
  assert.equal(JSON.parse(seen.options.body).email, "test@example.com");
  assert.equal(result.added, 1);
});
test("API failure is reported; an action always restores its button", async () => {
  const { ctx, run, get } = setup();
  ctx.fetch = async () => ({
    ok: false,
    json: async () => ({ detail: "Mock failure" }),
  });
  await assert.rejects(run(`api('/api/jobs')`), /Mock failure/);
  ctx.testBtn = { disabled: false, textContent: "Save" };
  await run(`act(testBtn,async()=>{throw Error('Could not save')})`);
  assert.equal(ctx.testBtn.disabled, false);
  assert.equal(ctx.testBtn.textContent, "Save");
  assert.equal(get("#toast").textContent, "Could not save");
  assert.match(get("#toast").className, /error/);
});
test("status names and host parsing have stable fallbacks", () => {
  const { run } = setup();
  assert.equal(run(`statusName('uncertain')`), "Check Gmail");
  assert.equal(run(`host('https://www.example.com/careers')`), "example.com");
  assert.equal(run(`displayTitle({title:''})`), "Untitled job");
});
test("semantic settings explain local mode and first-load delay", () => {
  const { run, get } = setup();
  run(
    "state.ai_provider='semantic';state.ai_configured=true;state.profile={name:'Demo'};renderSettings()",
  );
  assert.match(
    get("#mainContent").innerHTML,
    /Local semantic matching \(MiniLM\)/,
  );
  assert.match(get("#mainContent").innerHTML, /No API key or Ollama required/);
  assert.match(get("#mainContent").innerHTML, /First use loads the model/);
  assert.doesNotMatch(get("#mainContent").innerHTML, /Cloud AI mode sends/);
  assert.match(get("#mainContent").innerHTML, /LinkedIn URL/);
  assert.match(get("#mainContent").innerHTML, /Templates/);
});
test("draft chooser shows saved templates", async () => {
  const { run, get, ctx } = setup();
  ctx.fetch = async () => ({
    ok: true,
    json: async () => [
      { id: 1, label: "AI/ML", score: 80, matched: [], missing: [] },
    ],
  });
  await run(
    "state.profile={name:'Demo'};state.resumes=[{id:1,label:'AI/ML',filename:'demo.pdf'}];state.templates=[{name:'Short intro',body:'Hello {{recipient_name}}'}];renderDraft({id:1,title:'Intern',company:'Example',email:'hr@example.com',description:'Python role',status:'ready'})",
  );
  assert.match(get("#jobContent").innerHTML, /templateChoice/);
  assert.match(get("#jobContent").innerHTML, /Short intro/);
  assert.doesNotMatch(get("#jobContent").innerHTML, /name="alignment"|use_ai/);
});
test("editing template allows rename and sends an update", () => {
  const { run, get, ctx } = setup();
  let request;
  ctx.fetch = async (url, options) => {
    request = { url, options };
    return { ok: true, json: async () => ({ ok: true }) };
  };
  run(
    "state.templates=[{name:'Old',body:'Hi {{name}}',custom_fields:{}}];editTemplate(state.templates[0]);formData=()=>({templateName:'New',templateBody:'Hello {{name}}',custom_1:'',custom_2:'',custom_3:''})",
  );
  assert.match(get("#modalContent").innerHTML, /value="Old"/);
  assert.doesNotMatch(get("#modalContent").innerHTML, /readonly/);
  get("#templateForm").onsubmit({
    preventDefault() {},
    submitter: { disabled: false, textContent: "Save" },
  });
  assert.equal(request.url, "/api/templates/Old");
  assert.equal(request.options.method, "PUT");
  assert.equal(JSON.parse(request.options.body).name, "New");
});
