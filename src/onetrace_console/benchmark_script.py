"""The one script a run's "Mark as benchmark" and its undo need on a local console, apart so the
content policy can name it without loading the page.

The button sends `POST /benchmark?run=<key>&mark=yes|no` to this console with the session's CSRF
token from its cookie, and the note, where one is typed, as the JSON body `{"note": ...}`; the same
guards as Compare (`_enforce_role`, `_check_action_csrf`). On success only the page's Benchmark section is
replaced, with the same section of the page the console has drawn again: the page doesn't move,
and the section's status line says what happened ("Marked as benchmark.", "The benchmark mark is removed."),
announced to a screen reader; where the section can't be read, the page is loaded again. On the run's sealed What
changed page, which is never drawn again (`sealed`), a press opens the run's unsealed page at its Benchmark section. A refusal is said beside
the button, in the console's words. Named by hash in the
local console's Content-Security-Policy only; no public page carries it. Without the script the
button and the note stay hidden.
"""

#: What the section's status line says after a press, in place.
MARKED = "Marked as benchmark."
UNMARKED = "The benchmark mark is removed."

BENCHMARK_SCRIPT = (
    "<script>(function(){function bind(root){root.querySelectorAll('button[data-benchmark-post]').forEach(function(b){"
    "b.hidden=false;var p=b.parentNode,s=p.querySelector('[data-benchmark-said]'),"
    "l=p.querySelector('[data-benchmark-note]'),n=p.querySelector('[data-benchmark-note-input]');"
    "if(l){l.hidden=false}"
    "b.addEventListener('click',function(){var yes=/mark=yes/.test(b.getAttribute('data-benchmark-post'));"
    "var m=document.cookie.match(/(?:^|; )onetrace_csrf=([^;]*)/),h={'Content-Type':'application/json'};"
    "if(m){h['X-CSRF-Token']=decodeURIComponent(m[1])}b.disabled=true;"
    "fetch(b.getAttribute('data-benchmark-post'),{method:'POST',credentials:'same-origin',headers:h,"
    "body:JSON.stringify({note:n?n.value:''})})"
    ".then(function(r){return r.json().then(function(j){return{ok:r.ok,j:j}},"
    "function(){return{ok:false,j:{error:'the console answered '+r.status}}})})"
    ".then(function(x){if(x.ok){swap(b,yes);return}"
    "b.disabled=false;if(s){s.textContent=String(x.j.error||'Not marked')}},"
    "function(){b.disabled=false;if(s){s.textContent='The console could not be reached.'}})})})}"
    "function swap(b,yes){if(/\\/case\\.html$/.test(location.pathname)){location.href='compared.html#as-at-benchmark';return}"
    "var sec=b.closest('section[data-section=benchmark]'),y=window.scrollY;"
    "fetch(location.href,{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.text()})"
    ".then(function(t){var n=new DOMParser().parseFromString(t,'text/html')"
    ".querySelector('section[data-section=benchmark]');if(!n||!sec){location.reload();return}"
    "n=document.importNode(n,true);sec.replaceWith(n);bind(n);window.scrollTo(0,y);"
    "var st=n.querySelector('[data-benchmark-said]');if(st){setTimeout(function(){st.textContent=yes?"
    "'" + MARKED + "':'" + UNMARKED + "'},50)}},function(){location.reload()})}"
    "bind(document)})()</script>"
)
