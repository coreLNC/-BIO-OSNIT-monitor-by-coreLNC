BOOT_HTML = """<style>
.boot{display:flex;gap:28px;align-items:center;background:#05080f;border:1px solid #00ffc8;border-radius:12px;padding:28px;max-width:680px;font-family:monospace;color:#00ffc8;box-shadow:0 0 28px #00ffc855}
.radar{flex:none;width:120px;height:120px;border-radius:50%;border:2px solid #00ffc8;position:relative;overflow:hidden;background:repeating-radial-gradient(circle,transparent 0 18px,#00ffc844 19px 20px)}
.radar::after{content:"";position:absolute;inset:0;border-radius:50%;background:conic-gradient(from 0deg,#00ffc8bb,transparent 25%);animation:sweep 2s linear infinite}
@keyframes sweep{to{transform:rotate(360deg)}}
.title{font-size:18px;font-weight:bold;letter-spacing:2px;margin-bottom:10px;text-shadow:0 0 8px #00ffc8}
.line{font-size:13px;opacity:0;animation:show .1s forwards}
.l1{animation-delay:.3s}.l2{animation-delay:1s}.l3{animation-delay:1.7s}.l4{animation-delay:2.4s}
@keyframes show{to{opacity:1}}
.cur{animation:blink 1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
</style>
<div class="boot">
<div class="radar"></div>
<div>
<div class="title">BIO-OSINT MONITOR by coreLNC // EARLY WARNING SYSTEM</div>
<div class="line l1">&gt; initializing surveillance core</div>
<div class="line l2">&gt; linking WHO AFRO / CIDRAP / news feeds</div>
<div class="line l3">&gt; scanning for pathogens and locations</div>
<div class="line l4">&gt; standby<span class="cur">_</span></div>
</div>
</div>"""
