const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const auth = fs.readFileSync("pages_auth.js", "utf8");
const nodes = {};
const doc = {
  getElementById: (id) =>
    (nodes[id] ??= { textContent: "", disabled: false, hidden: false }),
  querySelector: () => (nodes.shell ??= { hidden: true }),
};
let tokenConfig,
  calls = 0,
  reloads = 0;
const profile = {};
const world = {
  document: doc,
  profile,
  signedIn: false,
  window: { GIVE_JOB_GOOGLE_CLIENT_ID: "123-test.apps.googleusercontent.com" },
  location: {
    reload() {
      reloads++;
    },
  },
  fetch: async (url, opts) => {
    assert.equal(url, "https://openidconnect.googleapis.com/v1/userinfo");
    assert.equal(opts.headers.Authorization, "Bearer sample-token");
    return {
      ok: true,
      json: async () => ({
        sub: "sample",
        email: "guest@example.com",
        email_verified: true,
        name: "Sample User",
      }),
    };
  },
  refresh: async () => {
    calls++;
  },
  setTimeout: () => 1,
  clearTimeout: () => {},
};
world.google = world.window.google = {
  accounts: {
    oauth2: {
      initTokenClient(c) {
        tokenConfig = c;
        return { requestAccessToken() {} };
      },
    },
  },
};
vm.createContext(world);
vm.runInContext(auth, world);
(async () => {
  nodes.googleLogin.onclick();
  assert.equal(tokenConfig.scope, "openid email profile");
  assert.equal(tokenConfig.include_granted_scopes, false);
  await tokenConfig.callback({
    access_token: "sample-token",
    expires_in: 3600,
  });
  assert.equal(world.signedIn, true);
  assert.equal(profile.name, "Sample User");
  assert.equal(nodes.signedInEmail.textContent, "guest@example.com");
  assert.equal(nodes.shell.hidden, false);
  assert.equal(calls, 1);
  nodes.signOut.onclick();
  assert.equal(reloads, 1);
  console.log(
    "Google sign-in UI and session tests passed (mock Google provider).",
  );
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
