# OPTIONAL. Needs a running Athena. Audio clips are not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
import json, time, urllib.request, sys
SYS = """You route requests for Athena, a voice assistant on a Mac mini. Pick ONE route:
LOCAL = quick or simple: chit-chat, greetings, time/date, weather, simple facts, short definitions, one-line answers, unit conversions, jokes, short stories or poems, controlling or doing simple things on the Mac (open an app, set volume, list or move a few files, run a simple command).
GX10 = heavy thinking or writing with NO action needed on the Mac: write or review code, debug, multi-step plans or itineraries, detailed analysis or comparisons, long explanations, reports, essays, research-style answers, math proofs.
MAC_GX10 = the request EXPLICITLY asks to save, create a file, install, schedule, set up, or change things on the Mac AND needs heavy thinking or writing first (e.g. write a full script and save it or set it up, draft a long document into a file, plan and then reorganise files). Writing code without being asked to save or run it is GX10, not MAC_GX10.
Explaining how everyday things work in a few sentences is LOCAL; only long or deep explanations are GX10.
Answer with JSON only: {"route": "...", "reason": "<max 6 words>"}"""
def judge(text, model="qwen3.5:4b-q8_0", to=5):
    body = json.dumps({"model": model, "think": False, "stream": False, "keep_alive": -1,
        "format": {"type":"object","properties":{"route":{"type":"string","enum":["LOCAL","GX10","MAC_GX10"]},"reason":{"type":"string"}},"required":["route","reason"]},
        "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 40},
        "messages": [{"role":"system","content":SYS},{"role":"user","content":"Request: "+text}]}).encode()
    t=time.time()
    r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", data=body, headers={"Content-Type":"application/json"}), timeout=to)
    d=json.load(r); return json.loads(d["message"]["content"]), time.time()-t
TESTS=[("What time is it?","LOCAL"),("Hi Athena, how are you doing tonight?","LOCAL"),("What's the capital of Australia?","LOCAL"),
("Tell me a joke","LOCAL"),("Open Safari","LOCAL"),("Turn the volume down a bit","LOCAL"),
("Write a Python script that finds duplicate photos by hash","GX10"),("Plan a 5 day family trip with a budget and a day-by-day list","GX10"),
("Compare the pros and cons of solar panels versus a heat pump for my house in detail","GX10"),("Why does my Python code throw KeyError when I loop over a dict and delete keys?","GX10"),
("Write a bash script that backs up my Documents folder to an external drive every night and set it up","MAC_GX10"),
("Draft a two page cover letter for a senior engineer role and save it as a text file in my home folder","MAC_GX10"),
("How does a refrigerator work?","LOCAL"),("Explain quantum entanglement","GX10"),("What should I cook for dinner tonight?","LOCAL"),("Summarise the history of the Roman empire","GX10")]
model = sys.argv[1] if len(sys.argv)>1 else "qwen3.5:4b-q8_0"
judge("hello", model, 60)
ok=0; lat=[]
for q,exp in TESTS:
    try: j,dt=judge(q, model)
    except Exception as e: print("ERR",e,q); continue
    lat.append(dt); ok+= j["route"]==exp
    print(f'{dt:5.2f}s {j["route"]:9} (exp {exp:9}) {"OK " if j["route"]==exp else "XX "} {q[:60]} | {j["reason"]}')
print(f"accuracy {ok}/{len(TESTS)}  avg {sum(lat)/len(lat):.2f}s  max {max(lat):.2f}s")
