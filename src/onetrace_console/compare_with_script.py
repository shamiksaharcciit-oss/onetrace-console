"""The one script "Choose another run" needs on a local console to open the run's baseline list in place, apart so the
content policy can name it without loading the page.

On Comparisons, run B picked in the row's form opens its list under the row the same way.

A run's What changed page is sealed: written once, it can't hold a list of runs that changes. Its "Choose another run"
link names the list's address (`data-compare-with`, the console's `runs/<key>/compare-with.part`); a press fetches
it and opens it in the empty place beside the link. Where the fetch fails, or the script doesn't run (a static
export, a public console, whose policy doesn't name it), the link opens the run's compared page at its list, as
before. Named by hash in the local console's Content-Security-Policy only.
"""

COMPARE_WITH_SCRIPT = (
    "<script>(function(){function said(t){t=String(t).trim();return /[.!?\\u2026]$/.test(t)?t:t+'.'}"
    #: The list's Compare buttons arrive after the page's own Compare script ran: each gets the same press here, the
    #: same request with the session's CSRF token, refused or answered as that script does (`compare_script`).
    "function bind(root){root.querySelectorAll('button[data-compare-post]').forEach(function(b){"
    "b.hidden=false;var s=b.parentNode.querySelector('[data-compare-said]');"
    "b.addEventListener('click',function(){"
    "var m=document.cookie.match(/(?:^|; )onetrace_csrf=([^;]*)/);b.disabled=true;"
    "if(s){s.textContent='Comparing\\u2026'}"
    "fetch(b.getAttribute('data-compare-post'),{method:'POST',credentials:'same-origin',"
    "headers:m?{'X-CSRF-Token':decodeURIComponent(m[1])}:{}})"
    ".then(function(r){return r.json().then(function(j){return{ok:r.ok,j:j}},"
    "function(){return{ok:false,j:{error:'the console answered '+r.status}}})})"
    ".then(function(x){if(x.ok&&x.j.pages&&x.j.pages.diff){location.href=x.j.pages.diff;return}"
    "b.disabled=false;if(s){s.textContent=said(x.j.error||x.j.answer||'Not compared')}},"
    "function(){b.disabled=false;if(s){s.textContent='The console could not be reached.'}})})})}"
    "document.querySelectorAll('a[data-compare-with]').forEach(function(a){"
    "var box=a.parentNode.parentNode.querySelector('[data-compare-with-list]');if(!box){return}"
    "a.addEventListener('click',function(e){e.preventDefault();if(!box.hidden){box.hidden=true;return}"
    "fetch(a.getAttribute('data-compare-with'),{credentials:'same-origin',cache:'no-store'})"
    ".then(function(r){if(!r.ok){throw r.status}return r.text()})"
    ".then(function(t){box.innerHTML=t;bind(box);box.hidden=false;var h=box.querySelector('h2');"
    "if(h){h.tabIndex=-1;h.focus()}},"
    "function(){location.href=a.getAttribute('href')})})});"
    #: On Comparisons: run B picked in the row's form, its list opens under the row; where it can't be fetched, the
    #: form stays as it is.
    "document.querySelectorAll('.compare-row').forEach(function(row){"
    "var box=row.querySelector('[data-compare-with-row-list]');if(!box){return}"
    "row.querySelectorAll('form[data-local-compare] select[name=b]').forEach(function(sel){"
    "sel.addEventListener('change',function(){"
    "fetch('/runs/'+encodeURIComponent(sel.value)+'/compare-with.part',{credentials:'same-origin',cache:'no-store'})"
    ".then(function(r){if(!r.ok){throw r.status}return r.text()})"
    ".then(function(t){box.innerHTML=t;bind(box);box.hidden=false},function(){box.hidden=true})})})})"
    "})()</script>"
)
