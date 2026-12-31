import test from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { createRequire } from "node:module";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";

// Render the actual JSX without requiring a browser or a running API.
const bundled = await build({
  stdin: {
    contents: ["LoginPage", "ChatView", "AdminPanel", "Answer"].map(name =>
      "export {default as " + name + "} from './src/components/" + name + ".jsx';").join("\n"),
    resolveDir: process.cwd()
  },
  jsx: "automatic", write: false, format: "cjs", platform: "node", packages: "external", bundle: true,
  define: { "import.meta.env": "{}" }
});
const mod = { exports: {} };
new Function("module", "exports", "require", bundled.outputFiles[0].text)(mod, mod.exports, createRequire(import.meta.url));
const render = (component, props) => renderToStaticMarkup(createElement(mod.exports[component], props));

test("sign-in form contains labelled password and submit controls", () => {
  const html = render("LoginPage", {});
  assert.match(html, /current-password/);
  assert.match(html, /Sign in/);
});
test("assistant renders document scope and both modes", () => {
  const html = render("ChatView", { dept: "finance", status: {}, admin: true });
  for (const value of ["Ask AI", "Search", "All documents", "Send question"]) assert.ok(html.includes(value));
});
test("both admin views render their distinct actions", () => {
  const base = { dept: "finance", departments: ["finance"], user: { id: 1 }, limit: 12 };
  assert.match(render("AdminPanel", {...base, page: "users"}), /Create user/);
  assert.match(render("AdminPanel", {...base, page: "documents"}), /Upload &amp; index/);
});
test("admin passages start collapsed with an available citation control", () => {
  const html = render("Answer", {admin: true, message: {
    text: "See [1]", mode: "search",
    evidence: [{number: 1, filename: "demo.md", location: "Section 1", excerpt: "<b>Sample</b>"}]
  }});
  assert.match(html, /Show passage 1/);
  assert.match(html, /aria-expanded="false"/);
  assert.doesNotMatch(html, /Sample/);
});

test("admin metrics distinguish files and access counts", () => {
  const base = { dept: "finance", departments: ["finance"], user: { id: 1 }, limit: 12 };
  assert.match(render("AdminPanel", {...base, page: "users"}), /Administrators/);
  assert.match(render("AdminPanel", {...base, page: "documents"}), /Indexed passages/);
});

test("employee sees only answer and filename even with old evidence data", () => {
  for (const mode of ["answer", "search", "fallback"]) {
    const html = render("Answer", {admin: false, message: {text: "Desk B14 [1]", mode,
      sources: ["demo.md"], evidence: [{number:1,filename:"demo.md",location:"Section 1",excerpt:"Private passage"}]}});
    assert.match(html, /Desk B14/);
    assert.match(html, /demo.md/);
    assert.doesNotMatch(html, /Private passage|Section 1|Show passage|Matching passages|Retrieved passages|\[1\]/);
  }
});
