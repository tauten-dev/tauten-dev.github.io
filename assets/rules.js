/* Filters for the rules index. The table is complete without this script. */
(function(){var f=document.getElementById("rule-filters");if(!f)return;f.hidden=false;
var rows=[].slice.call(document.querySelectorAll("#rules tbody tr[data-id]")),fams=[].slice.call(document.querySelectorAll("#rules tbody tr.fam")),n=document.getElementById("rule-count");
var q=f.querySelector("[name=q]"),basis=f.querySelector("[name=basis]"),sev=f.querySelector("[name=sev]");
function run(){var s=q.value.trim().toLowerCase(),shown=0;
rows.forEach(function(r){var ok=(!s||r.textContent.toLowerCase().indexOf(s)>=0)&&(!basis.value||r.getAttribute("data-basis")===basis.value)&&(!sev.value||r.getAttribute("data-sev")===sev.value);r.hidden=!ok;if(ok)shown++;});
fams.forEach(function(h){var fam=h.getAttribute("data-fam");h.hidden=!rows.some(function(r){return!r.hidden&&r.getAttribute("data-fam")===fam})});
if(n)n.textContent=shown+" of "+rows.length+" rules shown";}
[q,basis,sev].forEach(function(e){if(e){e.addEventListener("input",run);e.addEventListener("change",run)}});})();
