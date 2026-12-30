const fs = require("fs"),
  vm = require("vm"),
  assert = require("node:assert/strict");
const source = fs
  .readFileSync("static/app.js", "utf8")
  .replace(/\ninitializeApp\(\);\s*$/, "");
const nodes = new Map();
const get = (s) => {
  if (!nodes.has(s))
    nodes.set(s, {
      innerHTML: "",
      textContent: "",
      classList: { toggle() {} },
      disabled: false,
      showModal() {
        this.open = true;
      },
    });
  return nodes.get(s);
};
const calls = [];
const ctx = vm.createContext({
  document: { querySelector: get, querySelectorAll: () => [] },
  URL,
  FormData,
  setTimeout: () => 1,
  clearTimeout() {},
  console,
  fetch: async (url, options) => {
    calls.push([url, options.method]);
    return {
      ok: true,
      json: async () =>
        url.endsWith("/match")
          ? []
          : options.method === "POST"
            ? { queued: true }
            : {
                points: ["Builds an image generation platform."],
                pending: false,
                needs_url: false,
              },
    };
  },
});
vm.runInContext(source, ctx);
(async () => {
  for (const company of ["GoStudio.ai", "Outmarket", "Soket AI"]) {
    await vm.runInContext(
      `state.profile={name:'Sample'};state.resumes=[{id:1,label:'Resume',filename:'resume.pdf'}];state.templates=[{name:'Referral',body:'{{alignment}}'}];renderDraft({id:1,company:${JSON.stringify(company)},title:'Intern',description:'Python',status:'ready',body:'Hi Hiring team, [write your alignment here]',resume_id:1})`,
      ctx,
    );
    await new Promise((resolve) => setImmediate(resolve));
    const html = get("#jobContent").innerHTML;
    assert.match(html, /companyNotes/);
    assert.match(html, /write your alignment here/);
    assert.doesNotMatch(
      html,
      /name="alignment"|name="specific_product"|use_ai|Default draft/,
    );
    assert.match(get("#companyNotes").innerHTML, /image generation platform/);
  }
  assert(
    calls.some(
      ([url, method]) => url.endsWith("/company-research") && method === "POST",
    ),
  );
  await vm.runInContext(
    "state.jobs=[{id:1,title:'Intern',company:'Example',email:'hr@example.com',url:'https://example.com',description:'Python',status:'ready'}];openJob(1,'details')",
    ctx,
  );
  assert.match(get("#jobContent").innerHTML, /id="jobForm"/);
  assert.doesNotMatch(get("#jobContent").innerHTML, /id="generateForm"/);
  await vm.runInContext("openJob(1,'draft')", ctx);
  assert.match(get("#jobContent").innerHTML, /id="generateForm"/);
  assert.doesNotMatch(get("#jobContent").innerHTML, /id="jobForm"/);
  console.log(
    "Three listing editor flows passed: inline notes, editable email, no alignment inputs or AI checkbox.",
  );
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
