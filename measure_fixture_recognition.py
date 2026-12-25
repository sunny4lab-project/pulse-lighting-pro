"""How often the recogniser and the chart reader are right, on the bundled library (real profiles, made-up labels). No light, no network."""
import sys,re,random,collections,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import fixture_catalog as K, fixture_recognition as R, dmx_chart as C, fixture_pixels as P
from fixture_formats import STANDARD
e=K.bundled_entries(); random.seed(1); S=random.sample(e,400); lab=collections.Counter()
for x in S:
    f=R.identify(e,{"text":f"{x.profile['manufacturer']} {x.profile['model']} AC100-240V 50/60Hz","footprint":x.footprint})
    same=lambda y:(y.profile["manufacturer"],y.profile["model"],y.footprint)==(x.profile["manufacturer"],x.profile["model"],x.footprint)
    lab["nothing" if not f else "right first" if same(f[0]["entry"]) else "right in list" if any(map(same,(y["entry"] for y in f))) else "only others"]+=1
print("label text with maker, model, channels:",dict(lab))
# lights whose model was taken out of the library: must not come back as 'strong'
wrong=collections.Counter(); ex=[]
for x in S[:200]:
    rest=[y for y in e if y.profile["model"]!=x.profile["model"]]
    f=R.identify(rest,{"text":f"{x.profile['manufacturer']} {x.profile['model']}","footprint":x.footprint}); w=f[0]["level"] if f else "unknown"; wrong[w]+=1
    if w=="strong": ex.append((x.title,f[0]["entry"].title))
print("model not in the library:",dict(wrong),ex[:6])
over=collections.Counter(); n=0; svc=re.compile(r"reset|lamp|service|maint",re.I); led=[]
for x in e:
    for name in x.profile["channels"]:
        if name in STANDARD or P.PIXEL.match(name): continue
        n+=1; w=re.sub(r" \(ch \d+\)$","",name); seg=C._segment(w); fn,sure,why,prot=(None,0,0,0) if seg else C.function_of(w)
        if fn: over[(fn,re.sub(r" \(ch \d+\)$","",name))]+=1
        if svc.search(name) and fn: led.append(name)
print("channel names their authors left without a function:",n,"named by the reader:",sum(over.values())); print(over.most_common(45)); print("service names driven:",led[:5])
