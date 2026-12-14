"""The one script the explain panel's buttons need, apart so the content policy can name it
without loading the panel.

Each button sends its own request to this console, with the session's CSRF token from its cookie.
Explain and Send answer at once (202) and the work goes on: the script then reads the press's state
from the console each second (`GET /explain/state`), says it in the panel's running line, and
reloads the page when the press has ended. While it runs, Explain stays disabled: the shared busy state gives a
pressed button back 3 s after an answer, and the panel takes it again at once (`hold`), never a moment pressable. Show the packet and Run answer when done, and the page
is reloaded. A refusal (a press while one runs, or any other) is said in the panel, in the console's
words. "Copy the command" puts a check's command on this browser's clipboard, and sends nothing. Named by hash in the local console's Content-Security-Policy only
(`public.content_security_policy`); no public page carries it.
"""

EXPLAIN_SCRIPT = (
    "<script>(function(){var s=document.querySelector('section[data-section=explain]');if(!s)return;"
    "var c=s.getAttribute('data-c');"
    "function line(n){var p=s.querySelector('[data-explain='+n+']');if(!p){p=document.createElement('p');"
    "p.setAttribute('data-explain',n);var at=s.querySelector('[data-explain=buttons]');"
    "if(at){s.insertBefore(p,at)}else{s.appendChild(p)}}return p}"
    "var held=false;function hold(){busy();if(held)return;held=true;new MutationObserver(function(){busy()})"
    ".observe(s,{subtree:true,attributes:true,attributeFilter:['disabled']})}"
    "function started(){s.querySelectorAll('[data-explain=failed],[data-explain=unreached],[data-explain=refused],"
    "[data-explain=asks],[data-explain=refused-press]').forEach(function(e){e.remove()});poll()}"
    "var steps={preparing:'prepare',waiting:'send',checking:'read',verifying:'read',finishing:'read'},fails=0;"
    "function mark(t){var at=steps[t.step];if(!at)return;s.querySelectorAll('ol[data-explain=flow] li').forEach("
    "function(li){if(li.getAttribute('data-step')===at){li.setAttribute('aria-current','step')}"
    "else{li.removeAttribute('aria-current')}})}"
    "function csrf(){var m=document.cookie.match(/(?:^|; )onetrace_csrf=([^;]*)/);"
    "return m?{'X-CSRF-Token':decodeURIComponent(m[1])}:{}}"
    "function busy(){var cancel=null;s.querySelectorAll('button[data-explain-post]').forEach(function(b){"
    "if(b.getAttribute('data-explain-post').indexOf('/explain/cancel')<0){if(!b.disabled)b.disabled=true}else{cancel=b}});"
    "if(cancel||!s.getAttribute('data-cancel'))return;var at=s.querySelector('[data-explain=buttons]');if(!at)return;"
    "var x=document.createElement('button');x.type='button';x.className='btn-secondary';"
    "x.setAttribute('data-explain-post','/explain/cancel?c='+encodeURIComponent(c));"
    "x.textContent=s.getAttribute('data-cancel');at.appendChild(document.createTextNode(' '));at.appendChild(x);"
    "x.addEventListener('click',function(){x.disabled=true;fetch(x.getAttribute('data-explain-post'),"
    "{method:'POST',credentials:'same-origin',headers:csrf()}).then(function(r){if(!r.ok)x.disabled=false},"
    "function(){x.disabled=false})})}"
    "function poll(){fetch('/explain/state?c='+encodeURIComponent(c),{credentials:'same-origin'})"
    ".then(function(r){return r.json()}).then(function(t){fails=0;if(!t.running){location.reload();return}"
    "hold();mark(t);var p=line('running');p.textContent='';var w=document.createElement('span');"
    "w.className='working';w.setAttribute('aria-hidden','true');p.appendChild(w);"
    "p.appendChild(document.createTextNode(t.words+' ('+t.elapsed+' s so far).'));"
    "setTimeout(poll,1000)},function(){fails+=1;if(fails>=5){line('running').textContent="
    "'The console did not answer for about ten seconds: load the page again to see how the press ended.';return}"
    "setTimeout(poll,2000)})}"
    "s.querySelectorAll('button[data-explain-post]').forEach(function(b){"
    "b.hidden=false;b.addEventListener('click',function(){"
    "var m=document.cookie.match(/(?:^|; )onetrace_csrf=([^;]*)/);b.disabled=true;"
    "fetch(b.getAttribute('data-explain-post'),{method:'POST',credentials:'same-origin',"
    "headers:m?{'X-CSRF-Token':decodeURIComponent(m[1])}:{}})"
    ".then(function(r){if(r.status===202){started();return}if(r.ok){location.reload();return}"
    "return r.json().then(function(j){b.disabled=false;line('refused-press').textContent=j.error},"
    "function(){b.disabled=false;line('refused-press').textContent='The console answered '+r.status+'.'})},"
    "function(){b.disabled=false})})});"
    "s.querySelectorAll('button[data-copy]').forEach(function(b){if(!navigator.clipboard)return;"
    "b.hidden=false;b.addEventListener('click',function(){navigator.clipboard.writeText(b.getAttribute('data-copy'))"
    ".then(function(){b.textContent='Copied'},function(){b.textContent='Not copied'})})});"
    "s.querySelectorAll('input[data-explain-text]').forEach(function(x){x.disabled=false;"
    "x.addEventListener('change',function(){var m=document.cookie.match(/(?:^|; )onetrace_csrf=([^;]*)/);"
    "x.disabled=true;fetch(x.getAttribute('data-explain-text')+(x.checked?'yes':'no'),{method:'POST',"
    "credentials:'same-origin',headers:m?{'X-CSRF-Token':decodeURIComponent(m[1])}:{}})"
    ".then(function(){location.reload()},function(){x.disabled=false})})});"
    "if(s.querySelector('[data-explain=running]'))poll()})()</script>"
)
