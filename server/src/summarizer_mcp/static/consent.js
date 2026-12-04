// Consent page for the sign-in flow. Supabase Auth sends the browser here with
// ?authorization_id=…; this page signs the user in, shows which app is asking,
// and reports Allow or Deny back to Supabase Auth, which redirects to the app.
// Everything about the app (its name, its return address) is supplied by the
// app itself, so it is only ever written with textContent.
(function () {
  "use strict";
  var cfg = document.body.dataset;
  var $ = function (id) { return document.getElementById(id); };
  var sections = ["loading", "problem", "login", "consent"];
  function show(id) { sections.forEach(function (s) { $(s).hidden = s !== id; }); }
  function problem(text) { $("problem-text").textContent = text; show("problem"); }
  function busy(on) {
    Array.prototype.forEach.call(document.querySelectorAll("button"), function (b) { b.disabled = on; });
  }

  var authorizationId = new URLSearchParams(location.search).get("authorization_id") || "";
  if (!/^[A-Za-z0-9_-]{8,128}$/.test(authorizationId)) {
    return problem("It is missing the request it should carry. This page only works when an app sends you here.");
  }
  if (!window.supabase || !window.supabase.createClient) {
    return problem("The page did not load completely. Reload and try again.");
  }
  // A failed Google sign-in comes back with the reason in the fragment or query.
  // Read it before the client starts, since the client clears the fragment.
  var failed = new URLSearchParams(location.hash.slice(1)).get("error_description") ||
    new URLSearchParams(location.search).get("error_description");
  var sb = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseKey);

  function leave(url) {
    if (typeof url !== "string" || !url) return problem("The sign-in service did not say where to go next.");
    location.assign(url);
  }

  function describeReturn(uri) {
    try {
      var u = new URL(uri);
      var local = u.hostname === "localhost" || u.hostname === "127.0.0.1" || u.hostname === "[::1]";
      if (local) return "An app on this computer (" + u.host + ")";
      if (u.protocol !== "https:" && u.protocol !== "http:") return "The app registered for " + u.protocol + " links on this device";
      return u.origin;
    } catch (e) { return uri || "(unknown)"; }
  }

  async function showConsent() {
    show("loading");
    var session = (await sb.auth.getSession()).data.session;
    if (!session) { $("login-msg").textContent = ""; return show("login"); }
    var res = await sb.auth.oauth.getAuthorizationDetails(authorizationId);
    if (res.error) {
      if (res.error.status === 401 || res.error.status === 403) { await sb.auth.signOut({ scope: "local" }); return show("login"); }
      return problem("This request has expired or was already answered.");
    }
    var d = res.data || {};
    // Supabase skips the question when this account already allowed this app.
    if (!d.client && (d.redirect_url || d.redirect_to)) return leave(d.redirect_url || d.redirect_to);
    $("client").textContent = (d.client && (d.client.name || d.client.id)) || "an unnamed app";
    $("redirect").textContent = describeReturn(d.redirect_uri || (d.client && d.client.redirect_uri) || "");
    $("who").textContent = (d.user && d.user.email) || session.user.email || "";
    $("consent-msg").textContent = "";
    show("consent");
  }

  async function decide(method) {
    busy(true);
    $("consent-msg").textContent = "";
    var res;
    try {
      res = await sb.auth.oauth[method](authorizationId);
    } catch (e) {
      busy(false);
      $("consent-msg").textContent = "That did not go through. Check your connection and try again.";
      return;
    }
    if (res.error) { busy(false); $("consent-msg").textContent = "That did not go through: " + res.error.message; return; }
    leave(res.data && (res.data.redirect_url || res.data.redirect_to));
  }

  function loadFailed() { problem("Something went wrong while loading this request. Reload and try again."); }

  $("login").addEventListener("submit", async function (e) {
    e.preventDefault();
    var creating = e.submitter && e.submitter.dataset.mode === "up";
    var email = $("email").value.trim(), password = $("password").value, msg = $("login-msg");
    msg.textContent = "";
    if (!email || !password) { msg.textContent = "Enter your email and password."; return; }
    if (creating && password.length < 8) { msg.textContent = "Choose a password of at least 8 characters."; return; }
    busy(true);
    var res;
    try {
      res = creating
        ? await sb.auth.signUp({ email: email, password: password, options: { emailRedirectTo: location.href } })
        : await sb.auth.signInWithPassword({ email: email, password: password });
    } catch (err) {
      msg.textContent = "Could not reach the sign-in service. Check your connection and try again.";
      return;
    } finally {
      busy(false);
    }
    if (res.error) { msg.textContent = res.error.message; return; }
    if (!res.data.session) { msg.textContent = "Account created. Open the confirmation link we emailed you, then sign in here."; return; }
    $("password").value = "";
    showConsent().catch(loadFailed);
  });
  $("google").addEventListener("click", async function () {
    var msg = $("login-msg");
    msg.textContent = "";
    busy(true);
    var res;
    try {
      // Supabase Auth sends the browser to Google and back to this same page,
      // authorization_id included; the session arrives in the URL fragment.
      res = await sb.auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: location.origin + location.pathname + location.search },
      });
    } catch (err) {
      res = { error: err };
    }
    if (res.error) { busy(false); msg.textContent = "Could not start Google sign-in. Try again or use email."; }
  });
  $("approve").addEventListener("click", function () { decide("approveAuthorization"); });
  $("deny").addEventListener("click", function () { decide("denyAuthorization"); });
  $("signout").addEventListener("click", function () {
    sb.auth.signOut({ scope: "local" }).then(showConsent).catch(loadFailed);
  });

  showConsent().then(function () {
    if (failed && !$("login").hidden) $("login-msg").textContent = "Google sign-in did not finish: " + failed;
  }).catch(loadFailed);
})();
