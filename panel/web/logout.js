// the "no access" page's logout button
document.getElementById("logout").onclick = async () => {
  const r = await fetch("/auth/logout", { method: "POST", headers: { "X-Panel": "1" }, credentials: "same-origin" });
  location.href = (await r.json()).redirect || "/";
};
