"""The one script a local console's notice needs on the Overview, apart so the content policy can name it without loading
the page: "Dismiss" hides the notice in this browser, remembered by the notice's own words, so another notice still shows.
Nothing is sent and nothing is stored on the console. Named by hash in the local console's Content-Security-Policy only.
Without the script the button stays hidden and the notice shows.
"""

DISMISS = "Dismiss"

NOTICE_SCRIPT = (
    "<script>(function(){var s=document.querySelector('section[data-section=local-notice]');if(!s)return;"
    "var b=s.querySelector('button[data-dismiss]'),k='onetrace-notice',t=s.querySelector('[data-notice]').textContent;"
    "try{if(localStorage.getItem(k)===t){s.hidden=true;return}}catch(e){return}"
    "b.hidden=false;b.addEventListener('click',function(){try{localStorage.setItem(k,t)}catch(e){}s.hidden=true})})()"
    "</script>"
)
